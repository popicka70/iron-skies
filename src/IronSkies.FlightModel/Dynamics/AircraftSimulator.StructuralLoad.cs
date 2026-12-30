using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Aircraft;

/// <summary>
/// Read-only diagnostic snapshot of the coupled half-wing structural load, bending relief,
/// torsion interaction, irreversible fatigue, and aeroelastic flutter speeds (Spec 0157).
/// Value type; zero heap allocations.
/// </summary>
public readonly record struct StructuralLoadDiagnostics(
    double LeftRootBendingNm,
    double RightRootBendingNm,
    double LeftRootReliefNm,
    double RightRootReliefNm,
    double LeftTorsionNm,
    double RightTorsionNm,
    double LeftInnerRatioRComb,
    double RightInnerRatioRComb,
    double LeftOuterRatioRComb,
    double RightOuterRatioRComb,
    double LeftWingFatigue,
    double RightWingFatigue,
    double MinControlFlutterSpeedMs,
    double MinWingFlutterSpeedMs,
    double StructuralWarningIntensity);

public sealed partial class AircraftSimulator
{
    private const double YieldRatioThreshold = 0.667; // 1 / 1.5 limit-to-ultimate yield onset
    private const double WarningBandThreshold = 0.75; // creak/buffet warning before snap
    private const double CrackGrowthBaseRate = 0.22;
    private const double SustainedSnapSeconds = 0.08;
    private const double InstantSnapRatio = 1.15;

    // Wing section torsion parameters (docs/research/combat-damage-flight-and-fire.md §3.3).
    private const double WingTorsionCmAc = -0.04;
    private const double WingTorsionCmDeltaA = -0.18;
    private const double WingTorsionCpEaChordFrac = 0.12;
    private const double WingTorsionRefCoeff = 0.16;

    // Quadratic-in-qbar flutter tear-off rates calibrated to Spec 0157 windows:
    // - Control surface above 1.15 * V_f_ctrl: (1.15^2 - 1)^2 = 0.1040 -> 1 / (2.75 * 0.1040) = 3.50 s (in 2-6 s).
    // - Outer wing / tailplane above 1.15 * V_f_wing: 1 / (1.65 * 0.1040) = 5.83 s (in 4-10 s).
    private const double ControlFlutterFatigueRate = 2.75;
    private const double WingFlutterFatigueRate = 1.65;
    private const double TailFlutterFatigueRate = 1.45;
    private const double SupercriticalOverspeedRatio = 1.185;
    private const double TailSupercriticalRatio = 1.28;

    private struct StructuralLoadGeometry
    {
        public double YRoot;
        public double YOuter;
        public double YCpIntactL;
        public double YCpIntactR;
        public double InnerWingMassL;
        public double InnerWingMassR;
        public double OuterWingMassL;
        public double OuterWingMassR;
        public double WingFuelCapKgL;
        public double WingFuelCapKgR;
        public double WingFuelArmFromRootL;
        public double WingFuelArmFromRootR;
        public double WingFuelOuterMassArmRatioL;
        public double WingFuelOuterMassArmRatioR;
        public bool HasExplicitFuelTanks;
        public double MbUltPos0;
        public double MbUltNeg0;
        public double MbOutUltPos0;
        public double MbOutUltNeg0;
        public double MtUlt0;
    }

    private StructuralLoadGeometry _structGeom;
    private readonly double[] _stationOverloadSeconds = new double[4]; // 0=InL, 1=InR, 2=OutL, 3=OutR
    private readonly double[] _engineMassKg = new double[AirframeDamageState.MaxEngines];
    private double _flutterOscAmplitude;
    private double _flutterRollWeight;
    private double _flutterPitchWeight;
    private double _flutterYawWeight;
    private double _lastStructuralWarningBuffet;

    /// <summary>Last evaluated structural bending/torsion/fatigue/flutter diagnostics (Spec 0157).</summary>
    public StructuralLoadDiagnostics LastStructuralLoad { get; private set; }

    private void InitializeStructuralLoadGeometry(AircraftDefinition d, AirframeHitboxLayout layout)
    {
        double yRoot = DeterministicMath.Max(0.35, _fuselageHalfWidthY);
        double yOuter = DeterministicMath.Max(yRoot + 0.4, _wingOuterStartY);

        double yInL = DeterministicMath.Max(yRoot + 0.25, _damageAeroGeom.InnerCentroidYL);
        double yInR = DeterministicMath.Max(yRoot + 0.25, _damageAeroGeom.InnerCentroidYR);
        double yOutL = DeterministicMath.Max(yOuter + 0.25, _damageAeroGeom.OuterCentroidYL);
        double yOutR = DeterministicMath.Max(yOuter + 0.25, _damageAeroGeom.OuterCentroidYR);

        double yCp0L = _damageAeroGeom.InnerLiftWeightL * yInL + _damageAeroGeom.OuterLiftWeightL * yOutL;
        double yCp0R = _damageAeroGeom.InnerLiftWeightR * yInR + _damageAeroGeom.OuterLiftWeightR * yOutR;

        double mEmpty = DeterministicMath.Max(100.0, d.EmptyMassKg);
        double innerMassL = (ResolveMassFraction(layout.MassParts, AirframePartId.WingInnerL, 0.10)
            + ResolveMassFraction(layout.MassParts, AirframePartId.FlapL, 0.01)) * mEmpty;
        double innerMassR = (ResolveMassFraction(layout.MassParts, AirframePartId.WingInnerR, 0.10)
            + ResolveMassFraction(layout.MassParts, AirframePartId.FlapR, 0.01)) * mEmpty;
        double outerMassL = (ResolveMassFraction(layout.MassParts, AirframePartId.WingOuterL, 0.06)
            + ResolveMassFraction(layout.MassParts, AirframePartId.AileronL, 0.01)) * mEmpty;
        double outerMassR = (ResolveMassFraction(layout.MassParts, AirframePartId.WingOuterR, 0.06)
            + ResolveMassFraction(layout.MassParts, AirframePartId.AileronR, 0.01)) * mEmpty;

        int engCount = System.Math.Min(_engineConfigs.Length, AirframeDamageState.MaxEngines);
        double engReliefRootL = 0.0;
        double engReliefRootR = 0.0;
        for (int e = 0; e < AirframeDamageState.MaxEngines; e++)
        {
            if (e >= engCount)
            {
                _engineMassKg[e] = 0.0;
                continue;
            }
            AirframePartId engPart = (AirframePartId)((int)AirframePartId.Engine0 + e);
            double em = ResolveMassFraction(layout.MassParts, engPart, 0.12 / System.Math.Max(1, engCount)) * mEmpty;
            _engineMassKg[e] = em;
            double ey = _engineConfigs[e].PositionBody.Y;
            double absEy = DeterministicMath.Abs(ey);
            if (absEy > yRoot)
            {
                if (ey < 0.0)
                {
                    engReliefRootL += em * (absEy - yRoot);
                }
                else
                {
                    engReliefRootR += em * (absEy - yRoot);
                }
            }
        }

        // Precompute wing fuel mass-moment arms from aircraft.json fuelTanks[] or HitboxLayout wing tank volumes.
        double fuelCapL = 0.0;
        double fuelCapR = 0.0;
        double fuelRootMomL = 0.0;
        double fuelRootMomR = 0.0;
        double fuelOutMomL = 0.0;
        double fuelOutMomR = 0.0;
        bool hasExplicitTanks = d.FuelTanks is { Length: > 0 };
        if (hasExplicitTanks)
        {
            FuelTank[] tanks = d.FuelTanks!;
            for (int i = 0; i < tanks.Length; i++)
            {
                double ty = tanks[i].ArmBody.Y;
                double absTy = DeterministicMath.Abs(ty);
                if (absTy <= yRoot || tanks[i].InitialKg <= 0.0)
                {
                    continue;
                }
                double kg = tanks[i].InitialKg;
                if (ty < 0.0)
                {
                    fuelCapL += kg;
                    fuelRootMomL += kg * (absTy - yRoot);
                    if (absTy > yOuter)
                    {
                        fuelOutMomL += kg * (absTy - yOuter);
                    }
                }
                else
                {
                    fuelCapR += kg;
                    fuelRootMomR += kg * (absTy - yRoot);
                    if (absTy > yOuter)
                    {
                        fuelOutMomR += kg * (absTy - yOuter);
                    }
                }
            }
        }
        else
        {
            double tankYL = ResolveVolumeAbsCentroidY(layout.Volumes, AirframePartId.FuelTankWingL, yInL);
            double tankYR = ResolveVolumeAbsCentroidY(layout.Volumes, AirframePartId.FuelTankWingR, yInR);
            fuelCapL = d.FuelMassKg * AirframeDamage.TankCapacityShare(1);
            fuelCapR = d.FuelMassKg * AirframeDamage.TankCapacityShare(2);
            if (tankYL > yRoot)
            {
                fuelRootMomL = fuelCapL * (tankYL - yRoot);
            }
            if (tankYR > yRoot)
            {
                fuelRootMomR = fuelCapR * (tankYR - yRoot);
            }
        }

        double fuelArmL = fuelCapL > 1e-6 ? fuelRootMomL / fuelCapL : 0.0;
        double fuelArmR = fuelCapR > 1e-6 ? fuelRootMomR / fuelCapR : 0.0;
        double fuelOutRatioL = fuelCapL > 1e-6 ? fuelOutMomL / fuelCapL : 0.0;
        double fuelOutRatioR = fuelCapR > 1e-6 ? fuelOutMomR / fuelCapR : 0.0;

        // Calibrate intact ultimate bending capacity M_b,ult,0 at 1.5 * LimitLoadG and reference clean weight.
        double mRef = DeterministicMath.Max(100.0, d.MassKg);
        double yCpAvg = 0.5 * (yCp0L + yCp0R);
        double armRef = DeterministicMath.Max(0.4, yCpAvg - yRoot);
        double grossHalfMassArm = 0.5 * mRef * armRef;

        double structReliefAvg = 0.5 * (
            innerMassL * DeterministicMath.Max(0.0, yInL - yRoot) + outerMassL * DeterministicMath.Max(0.0, yOutL - yRoot)
            + innerMassR * DeterministicMath.Max(0.0, yInR - yRoot) + outerMassR * DeterministicMath.Max(0.0, yOutR - yRoot));
        double engReliefAvg = 0.5 * (engReliefRootL + engReliefRootR);
        double nomFuelReliefAvg = 0.5 * (fuelRootMomL + fuelRootMomR) * 0.5;
        double netRefMassArm = DeterministicMath.Max(
            0.35 * grossHalfMassArm,
            grossHalfMassArm - structReliefAvg - engReliefAvg - nomFuelReliefAvg);

        double nLimPos = d.LimitLoadPositiveG > 0.0 ? d.LimitLoadPositiveG : 8.0;
        double nLimNeg = d.LimitLoadNegativeG < 0.0 ? -d.LimitLoadNegativeG : 4.0;
        double mbUltPos0 = 1.5 * nLimPos * Isa.Gravity * netRefMassArm;
        double mbUltNeg0 = 1.5 * nLimNeg * Isa.Gravity * netRefMassArm;

        // Calibrate intact outer-wing mid-span bending capacity (slight 1.04 margin so intact root/outer share cleanly).
        double wOutAvg = 0.5 * (_damageAeroGeom.OuterLiftWeightL + _damageAeroGeom.OuterLiftWeightR);
        double outArmRef = DeterministicMath.Max(0.3, 0.5 * (yOutL + yOutR) - yOuter);
        double outGrossArm = 0.5 * mRef * wOutAvg * outArmRef;
        double outStructRelief = 0.5 * (outerMassL + outerMassR) * outArmRef;
        double outNetRefArm = DeterministicMath.Max(0.35 * outGrossArm, outGrossArm - outStructRelief);
        double mbOutUltPos0 = 1.5 * nLimPos * 1.04 * Isa.Gravity * outNetRefArm;
        double mbOutUltNeg0 = 1.5 * nLimNeg * 1.04 * Isa.Gravity * outNetRefArm;

        // Ultimate torsion M_t,ult,0 calibrated at 1.25 * V_NE (docs/research/combat-damage-flight-and-fire.md §3.3).
        double vneRef = d.VneIasMs > 0.0 ? d.VneIasMs : 200.0;
        double qUltTorsion = 0.5 * Isa.SeaLevelDensityKgM3 * (1.25 * vneRef) * (1.25 * vneRef);
        double mtUlt0 = DeterministicMath.Max(
            500.0, qUltTorsion * (0.5 * d.WingAreaM2) * d.MeanChordM * WingTorsionRefCoeff);

        _structGeom = new StructuralLoadGeometry
        {
            YRoot = yRoot,
            YOuter = yOuter,
            YCpIntactL = yCp0L,
            YCpIntactR = yCp0R,
            InnerWingMassL = innerMassL,
            InnerWingMassR = innerMassR,
            OuterWingMassL = outerMassL,
            OuterWingMassR = outerMassR,
            WingFuelCapKgL = fuelCapL,
            WingFuelCapKgR = fuelCapR,
            WingFuelArmFromRootL = fuelArmL,
            WingFuelArmFromRootR = fuelArmR,
            WingFuelOuterMassArmRatioL = fuelOutRatioL,
            WingFuelOuterMassArmRatioR = fuelOutRatioR,
            HasExplicitFuelTanks = hasExplicitTanks,
            MbUltPos0 = mbUltPos0,
            MbUltNeg0 = mbUltNeg0,
            MbOutUltPos0 = mbOutUltPos0,
            MbOutUltNeg0 = mbOutUltNeg0,
            MtUlt0 = mtUlt0,
        };
    }

    /// <summary>
    /// Computes effective wing aeroelastic flutter speed
    /// <c>V_f_wing,s = V_f,0 * sqrt(k_GJ(I_in,s) * k_T(T_spar,s))</c> for side <paramref name="side"/> (0=L, 1=R).
    /// </summary>
    public double ComputeWingFlutterSpeedMs(int side)
    {
        double vf0 = Definition.VneIasMs;
        if (vf0 <= 0.0)
        {
            return double.PositiveInfinity;
        }
        if (AirframeDamage.IsIntact)
        {
            return vf0;
        }

        AirframePartId inner = side == 0 ? AirframePartId.WingInnerL : AirframePartId.WingInnerR;
        AirframePartId outer = side == 0 ? AirframePartId.WingOuterL : AirframePartId.WingOuterR;
        double iIn = AirframeDamage.GetIntegrity(inner);
        double iEff = AirframeDamage.IsDetached(outer)
            ? iIn
            : DeterministicMath.Min(iIn, 0.30 + 0.70 * AirframeDamage.GetIntegrity(outer));
        double kGj = StructuralArchetypeCurves.TorsionalStiffnessFactor(AirframeDamage.StructuralArchetype, iEff);
        double kT = AirframeDamage.SparThermalStrengthFactor(side);
        return vf0 * DeterministicMath.Sqrt(DeterministicMath.Max(0.12, kGj * kT));
    }

    /// <summary>
    /// Computes effective movable control-surface flutter speed
    /// <c>V_f_ctrl,p = V_f,0 * (0.48 + 0.52 * I_mb,p) * (1 - 0.18 * isFreeFloat)</c> (Spec 0157).
    /// </summary>
    public double ComputeControlSurfaceFlutterSpeedMs(AirframePartId part)
    {
        double vf0 = Definition.VneIasMs;
        if (vf0 <= 0.0 || !AirframePartHierarchy.IsControlSurface(part))
        {
            return double.PositiveInfinity;
        }
        if (AirframeDamage.IsIntact)
        {
            return vf0;
        }

        double iMb = AirframeDamage.GetMassBalanceIntegrity(part);
        bool isFree = IsPartEffectivelyFreeFloating(part);
        double freeScale = isFree ? (1.0 - 0.18) : 1.0;
        return vf0 * (0.48 + 0.52 * iMb) * freeScale;
    }

    /// <summary>Computes effective tailplane flutter speed for side <paramref name="side"/> (0=L, 1=R).</summary>
    public double ComputeTailplaneFlutterSpeedMs(int side)
    {
        double vf0 = Definition.VneIasMs;
        if (vf0 <= 0.0)
        {
            return double.PositiveInfinity;
        }

        AirframePartId tail = side == 0 ? AirframePartId.TailplaneL : AirframePartId.TailplaneR;
        if (AirframeDamage.IsIntact)
        {
            return vf0 * 1.04;
        }

        double kGj = StructuralArchetypeCurves.TorsionalStiffnessFactor(
            AirframeDamage.StructuralArchetype, AirframeDamage.GetIntegrity(tail));
        return vf0 * 1.04 * DeterministicMath.Sqrt(DeterministicMath.Max(0.15, kGj));
    }

    private bool IsPartEffectivelyFreeFloating(AirframePartId part)
    {
        if (AirframeDamage.IsDetached(part) || AirframeDamage.IsJammed(part))
        {
            return false;
        }
        if (AirframeDamage.IsFreeFloating(part))
        {
            return true;
        }
        return part switch
        {
            AirframePartId.AileronL => AirframeDamage.GetControlRunState(ControlRunAxis.AileronL) == ControlLinkageState.Severed,
            AirframePartId.AileronR => AirframeDamage.GetControlRunState(ControlRunAxis.AileronR) == ControlLinkageState.Severed,
            AirframePartId.ElevatorL or AirframePartId.ElevatorR => AirframeDamage.GetControlRunState(ControlRunAxis.Elevator) == ControlLinkageState.Severed,
            AirframePartId.Rudder => AirframeDamage.GetControlRunState(ControlRunAxis.Rudder) == ControlLinkageState.Severed,
            _ => false,
        };
    }

    private double EvaluateHighSpeedFlutter(
        AircraftDefinition d,
        double dt,
        double easMs,
        double mach,
        ref double cm,
        ref double rollCoef,
        ref double yawCoef)
    {
        if (d.VneIasMs <= 0.0)
        {
            return 0.0;
        }

        double machRatio = d.CriticalMachLimit > 0.0 ? mach / d.CriticalMachLimit : 0.0;
        double maxRatio = machRatio;
        double rollW = 0.0;
        double pitchW = 0.0;
        double yawW = 0.0;

        // Wing flutter ratios (L and R).
        for (int s = 0; s < 2; s++)
        {
            AirframePartId inner = s == 0 ? AirframePartId.WingInnerL : AirframePartId.WingInnerR;
            if (AirframeDamage.IsDetached(inner))
            {
                continue;
            }
            double vf = ComputeWingFlutterSpeedMs(s);
            double ratio = vf > 1.0 ? easMs / vf : 0.0;
            if (ratio > 1.0)
            {
                rollW = DeterministicMath.Max(rollW, ratio - 1.0);
                pitchW = DeterministicMath.Max(pitchW, 0.7 * (ratio - 1.0));
                if (ratio > maxRatio)
                {
                    maxRatio = ratio;
                }
            }
        }

        // Damaged tailplane flutter ratios (L and R) when !AirframeDamage.IsIntact
        // (intact path stays 0-ULP unchanged since intact tailplane V_f = 1.04 * V_ne).
        if (!AirframeDamage.IsIntact)
        {
            for (int s = 0; s < 2; s++)
            {
                AirframePartId tail = s == 0 ? AirframePartId.TailplaneL : AirframePartId.TailplaneR;
                if (AirframeDamage.IsDetached(tail))
                {
                    continue;
                }
                double vfTail = ComputeTailplaneFlutterSpeedMs(s);
                double ratio = vfTail > 1.0 ? easMs / vfTail : 0.0;
                if (ratio > 1.0)
                {
                    pitchW = DeterministicMath.Max(pitchW, ratio - 1.0);
                    if (ratio > maxRatio)
                    {
                        maxRatio = ratio;
                    }
                }
            }
        }

        // Control-surface mass-balance & free-float flutter ratios (0..6).
        if (!AirframeDamage.IsIntact)
        {
            for (int idx = 0; idx < AirframeDamageState.MovableSurfaceCount; idx++)
            {
                AirframePartId part = AirframePartHierarchy.MovableSurfacePart(idx);
                if (AirframeDamage.IsDetached(part))
                {
                    continue;
                }
                if (part is AirframePartId.FlapL or AirframePartId.FlapR
                    && _flapPosition <= 0.15
                    && AirframeDamage.GetMassBalanceIntegrity(part) >= 0.999
                    && !AirframeDamage.IsFreeFloating(part))
                {
                    continue;
                }

                double vf = ComputeControlSurfaceFlutterSpeedMs(part);
                double ratio = vf > 1.0 ? easMs / vf : 0.0;
                if (ratio > 1.0)
                {
                    double ex = ratio - 1.0;
                    if (part is AirframePartId.AileronL or AirframePartId.AileronR or AirframePartId.FlapL or AirframePartId.FlapR)
                    {
                        rollW = DeterministicMath.Max(rollW, ex);
                    }
                    else if (part is AirframePartId.ElevatorL or AirframePartId.ElevatorR)
                    {
                        pitchW = DeterministicMath.Max(pitchW, ex);
                    }
                    else if (part == AirframePartId.Rudder)
                    {
                        yawW = DeterministicMath.Max(yawW, ex);
                    }
                    if (ratio > maxRatio)
                    {
                        maxRatio = ratio;
                    }
                }
            }
        }

        if (maxRatio <= 1.0)
        {
            // Intact fast-path: zero torque and zero mutation when idle.
            if (_flutterOscAmplitude <= 1e-6)
            {
                _flutterOscAmplitude = 0.0;
                return _lastStructuralWarningBuffet;
            }

            // Smooth aerodynamic damping once the pilot slows below V_f.
            _flutterOscAmplitude = DeterministicMath.Max(0.0, _flutterOscAmplitude - 2.5 * dt);
            if (_flutterOscAmplitude <= 1e-6)
            {
                _flutterOscAmplitude = 0.0;
                return _lastStructuralWarningBuffet;
            }
        }
        else
        {
            AirframeDamage.RaiseEvent(AirframeDamageEventFlags.FlutterOnset);
            double excess = DeterministicMath.Clamp(maxRatio - 1.0, 0.0, 0.45);
            double targetAmp = DeterministicMath.Clamp(excess * 3.5, 0.05, 0.85);
            double blend = DeterministicMath.Clamp(dt * 12.0, 0.0, 1.0);
            _flutterOscAmplitude += (targetAmp - _flutterOscAmplitude) * blend;

            double wSum = DeterministicMath.Max(1e-6, rollW + pitchW + yawW);
            _flutterRollWeight = rollW > 0.0 ? DeterministicMath.Clamp(0.45 + 0.55 * (rollW / wSum), 0.35, 1.0) : 0.65;
            _flutterPitchWeight = pitchW > 0.0 ? DeterministicMath.Clamp(0.45 + 0.55 * (pitchW / wSum), 0.35, 1.0) : 0.85;
            _flutterYawWeight = yawW > 0.0 ? DeterministicMath.Clamp(0.35 + 0.65 * (yawW / wSum), 0.0, 0.85) : 0.0;
        }

        // Bounded damped harmonic flutter torque (deterministic incommensurate modes, never diverges).
        double t = _simTime;
        double oscPitch = 0.65 * DeterministicMath.Sin(t * 53.0)
            + 0.35 * DeterministicMath.Sin(t * 89.0 + 0.9);
        double oscRoll = 0.65 * DeterministicMath.Sin(t * 67.0 + 1.7)
            + 0.35 * DeterministicMath.Sin(t * 101.0 + 2.3);
        double oscYaw = 0.65 * DeterministicMath.Sin(t * 59.0 + 1.1)
            + 0.35 * DeterministicMath.Sin(t * 97.0 + 0.4);

        cm += _flutterOscAmplitude * _flutterPitchWeight * 0.14 * oscPitch;
        rollCoef += _flutterOscAmplitude * _flutterRollWeight * 0.09 * oscRoll;
        if (_flutterYawWeight > 0.0)
        {
            yawCoef += _flutterOscAmplitude * _flutterYawWeight * 0.06 * oscYaw;
        }
        if (machRatio > 1.0)
        {
            cm -= DeterministicMath.Clamp((machRatio - 1.0) * 0.45, 0.0, 0.15);
        }

        return DeterministicMath.Max(_flutterOscAmplitude, _lastStructuralWarningBuffet);
    }

    private void StepStructuralLimits(
        AircraftDefinition d,
        double dt,
        bool onGround,
        double easMs,
        double airspeed,
        double mach,
        double loadG,
        double qbar,
        double qbarWing,
        double clTotal,
        double elevatorAero,
        double rollRateRadS,
        double gravityMagnitude,
        bool useAeroDamage,
        in DamageAeroState damageAero)
    {
        if (Crashed || airspeed < 20.0)
        {
            _lastStructuralWarningBuffet = 0.0;
            return;
        }

        // 1. V_FE: Flap overspeed jams / tears extended flaps.
        if (AllowIrreversibleStructuralFailure && d.VfeFlapsMs > 0.0 && _flapPosition > 0.15)
        {
            double vfeRatio = easMs / d.VfeFlapsMs;
            if (vfeRatio > 1.12)
            {
                double rate = 0.65 * (vfeRatio - 1.10) * dt;
                AirframeDamage.DamagePart(AirframePartId.FlapL, rate * 1.05);
                AirframeDamage.DamagePart(AirframePartId.FlapR, rate);
            }
        }

        // 2. V_LE: Gear overspeed in flight tears/collapses extended landing gear.
        if (AllowIrreversibleStructuralFailure && d.VleGearMs > 0.0
            && _hasRetractableGear && _gearPosition > 0.25 && !onGround)
        {
            double vleRatio = easMs / d.VleGearMs;
            if (vleRatio > 1.18)
            {
                double rate = 0.60 * (vleRatio - 1.15) * dt;
                AirframeDamage.DamagePart(AirframePartId.GearMainL, rate * 1.05);
                AirframeDamage.DamagePart(AirframePartId.GearMainR, rate);
                AirframeDamage.DamagePart(AirframePartId.GearTailOrNose, rate * 0.85);
                if (AirframeDamage.IsDetached(AirframePartId.GearMainL)
                    || AirframeDamage.IsDetached(AirframePartId.GearMainR))
                {
                    for (int i = 0; i < _gearLegCollapsed.Length; i++)
                    {
                        if (!_gearLegCollapsed[i])
                        {
                            CollapseGearLeg(i);
                        }
                    }
                }
            }
        }

        // 3. Damage- & mass-balance-coupled aeroelastic flutter fatigue (quadratic in qbar/q_f - 1, irreversible).
        StepFlutterFatigueAndTearOff(
            d, dt, onGround, easMs, mach, out double minCtrlVf, out double minWingVf);

        // 4. Coupled half-wing bending (with wing-fuel/engine/store relief & rolling-G) + torsion + irreversible fatigue.
        StepCoupledWingBendingTorsionAndFatigue(
            d, dt, onGround, airspeed, loadG, qbar, qbarWing, clTotal, elevatorAero,
            rollRateRadS, gravityMagnitude, useAeroDamage, in damageAero, minCtrlVf, minWingVf);
    }

    private void StepFlutterFatigueAndTearOff(
        AircraftDefinition d,
        double dt,
        bool onGround,
        double easMs,
        double mach,
        out double minCtrlVf,
        out double minWingVf)
    {
        minCtrlVf = d.VneIasMs > 0.0 ? d.VneIasMs : double.PositiveInfinity;
        minWingVf = d.VneIasMs > 0.0 ? d.VneIasMs : double.PositiveInfinity;
        if (d.VneIasMs <= 0.0 || onGround)
        {
            return;
        }

        double machRatio = d.CriticalMachLimit > 0.0 ? mach / d.CriticalMachLimit : 0.0;

        // 3a. Control-surface flutter fatigue and targeted weakest-surface tear-off (2-6 s above 1.15 V_f_ctrl).
        for (int idx = 0; idx < AirframeDamageState.MovableSurfaceCount; idx++)
        {
            AirframePartId part = AirframePartHierarchy.MovableSurfacePart(idx);
            if (AirframeDamage.IsDetached(part))
            {
                continue;
            }
            if (part is AirframePartId.FlapL or AirframePartId.FlapR
                && _flapPosition <= 0.15
                && AirframeDamage.GetMassBalanceIntegrity(part) >= 0.999
                && !AirframeDamage.IsFreeFloating(part))
            {
                continue;
            }

            double vf = ComputeControlSurfaceFlutterSpeedMs(part);
            if (vf < minCtrlVf)
            {
                minCtrlVf = vf;
            }

            double vRatio = vf > 1.0 ? easMs / vf : 0.0;
            if (vRatio > 1.0)
            {
                double qExcess = vRatio * vRatio - 1.0;
                double dFat = ControlFlutterFatigueRate * qExcess * qExcess * dt;
                AirframeDamage.AddPartFlutterFatigue(part, dFat);
                AirframeDamage.RaiseEvent(AirframeDamageEventFlags.FlutterOnset);
                if (AllowIrreversibleStructuralFailure && AirframeDamage.PartFlutterFatigue(part) >= 1.0)
                {
                    AirframeDamage.DetachPart(part);
                }
            }
        }

        // 3b. Half-wing flutter fatigue and weakest outer-wing tear-off (L or R — never hardcoded left).
        // Accumulate both L and R fatigue for the current tick first so tie-break compares updated fL(t) vs fR(t).
        for (int s = 0; s < 2; s++)
        {
            AirframePartId inner = s == 0 ? AirframePartId.WingInnerL : AirframePartId.WingInnerR;
            if (AirframeDamage.IsDetached(inner))
            {
                continue;
            }

            double vfWing = ComputeWingFlutterSpeedMs(s);
            if (vfWing < minWingVf)
            {
                minWingVf = vfWing;
            }

            double vRatio = DeterministicMath.Max(vfWing > 1.0 ? easMs / vfWing : 0.0, machRatio);
            if (vRatio > 1.0)
            {
                double qExcess = vRatio * vRatio - 1.0;
                double rateScale = vRatio >= SupercriticalOverspeedRatio ? 10.0 : 1.0;
                double dFat = WingFlutterFatigueRate * rateScale * qExcess * qExcess * dt;
                AirframeDamage.AddWingFlutterFatigue(s, dFat);
                AirframeDamage.RaiseEvent(AirframeDamageEventFlags.FlutterOnset);
                AirframeDamage.AddOverstress(0.15 * qExcess * dt);
            }
        }

        if (AllowIrreversibleStructuralFailure)
        {
            bool failL = !AirframeDamage.IsDetached(AirframePartId.WingInnerL)
                && !AirframeDamage.IsDetached(AirframePartId.WingOuterL)
                && AirframeDamage.WingFlutterFatigue(0) >= 1.0;
            bool failR = !AirframeDamage.IsDetached(AirframePartId.WingInnerR)
                && !AirframeDamage.IsDetached(AirframePartId.WingOuterR)
                && AirframeDamage.WingFlutterFatigue(1) >= 1.0;
            if (failL && failR)
            {
                double fL = AirframeDamage.WingFlutterFatigue(0);
                double fR = AirframeDamage.WingFlutterFatigue(1);
                AirframeDamage.DetachPart(fR > fL + 1e-12 ? AirframePartId.WingOuterR : AirframePartId.WingOuterL);
            }
            else if (failR)
            {
                AirframeDamage.DetachPart(AirframePartId.WingOuterR);
            }
            else if (failL)
            {
                AirframeDamage.DetachPart(AirframePartId.WingOuterL);
            }
        }

        // 3c. Tailplane flutter fatigue and weakest tailplane tear-off (L or R).
        for (int s = 0; s < 2; s++)
        {
            AirframePartId tail = s == 0 ? AirframePartId.TailplaneL : AirframePartId.TailplaneR;
            if (AirframeDamage.IsDetached(tail))
            {
                continue;
            }
            double vfTail = ComputeTailplaneFlutterSpeedMs(s);
            double vRatio = DeterministicMath.Max(vfTail > 1.0 ? easMs / vfTail : 0.0, machRatio);
            if (vRatio > 1.0)
            {
                double qExcess = vRatio * vRatio - 1.0;
                double rateScale = vRatio >= TailSupercriticalRatio ? 8.0 : 1.0;
                double dFat = TailFlutterFatigueRate * rateScale * qExcess * qExcess * dt;
                AirframeDamage.AddTailFlutterFatigue(s, dFat);
                AirframeDamage.RaiseEvent(AirframeDamageEventFlags.FlutterOnset);
            }
        }

        if (AllowIrreversibleStructuralFailure)
        {
            bool tailFailL = !AirframeDamage.IsDetached(AirframePartId.TailplaneL)
                && AirframeDamage.TailFlutterFatigue(0) >= 1.0;
            bool tailFailR = !AirframeDamage.IsDetached(AirframePartId.TailplaneR)
                && AirframeDamage.TailFlutterFatigue(1) >= 1.0;
            if (tailFailL && tailFailR)
            {
                double tfL = AirframeDamage.TailFlutterFatigue(0);
                double tfR = AirframeDamage.TailFlutterFatigue(1);
                AirframeDamage.DetachPart(tfR > tfL + 1e-12 ? AirframePartId.TailplaneR : AirframePartId.TailplaneL);
            }
            else if (tailFailR)
            {
                AirframeDamage.DetachPart(AirframePartId.TailplaneR);
            }
            else if (tailFailL)
            {
                AirframeDamage.DetachPart(AirframePartId.TailplaneL);
            }
        }
    }

    private void StepCoupledWingBendingTorsionAndFatigue(
        AircraftDefinition d,
        double dt,
        bool onGround,
        double airspeed,
        double loadG,
        double qbar,
        double qbarWing,
        double clTotal,
        double elevatorAero,
        double rollRateRadS,
        double gravityMagnitude,
        bool useAeroDamage,
        in DamageAeroState damageAero,
        double minCtrlVf,
        double minWingVf)
    {
        if (onGround || d.LimitLoadPositiveG <= 0.0 || airspeed < 20.0)
        {
            _lastStructuralWarningBuffet = 0.0;
            return;
        }

        StructuralLoadGeometry g = _structGeom;
        bool inDetL = AirframeDamage.IsDetached(AirframePartId.WingInnerL);
        bool inDetR = AirframeDamage.IsDetached(AirframePartId.WingInnerR);
        bool outDetL = inDetL || AirframeDamage.IsDetached(AirframePartId.WingOuterL);
        bool outDetR = inDetR || AirframeDamage.IsDetached(AirframePartId.WingOuterR);

        // 1. Per-half-wing lift L_s (from Spec 0156 strip aero when damaged, or rolling-G split when intact).
        double clWingL;
        double clWingR;
        double yCpL;
        double yCpR;
        if (useAeroDamage)
        {
            clWingL = damageAero.LeftWingCl;
            clWingR = damageAero.RightWingCl;
            yCpL = damageAero.LeftCentroidY;
            yCpR = damageAero.RightCentroidY;
        }
        else
        {
            double clWingBase = clTotal - d.ClElevatorPerRad * elevatorAero;
            double dAlphaL = airspeed > MinSpeedForAero
                ? DeterministicMath.Clamp(rollRateRadS * g.YCpIntactL / airspeed, -0.35, 0.35)
                : 0.0;
            double dAlphaR = airspeed > MinSpeedForAero
                ? DeterministicMath.Clamp(rollRateRadS * g.YCpIntactR / airspeed, -0.35, 0.35)
                : 0.0;
            // Body +p = right-wing-down -> left rises (-dAlpha), right drops (+dAlpha).
            clWingL = clWingBase - d.ClAlphaPerRad * dAlphaL;
            clWingR = clWingBase + d.ClAlphaPerRad * dAlphaR;
            yCpL = g.YCpIntactL;
            yCpR = g.YCpIntactR;
        }

        double halfWingLiftL = inDetL ? 0.0 : qbarWing * (0.5 * d.WingAreaM2) * clWingL;
        double halfWingLiftR = inDetR ? 0.0 : qbarWing * (0.5 * d.WingAreaM2) * clWingR;

        // 2. Wing inertial bending relief M_relief,s = n_z * g * [m_ws*(y_ws-y0) + m_eng*(y_eng-y0) + m_wf*(y_wf-y0) + m_ord*(y_ord-y0)].
        ComputeCurrentWingFuelMasses(out double fuelKgL, out double fuelKgR);
        _stores.ComputeWingStoreBendingRelief(
            g.YRoot, g.YOuter,
            out double storeRootL, out double storeRootR,
            out double storeOutL, out double storeOutR);
        ComputeWingEngineRelief(g.YRoot, g.YOuter, out double engRootL, out double engRootR, out double engOutL, out double engOutR);

        double yInL = DeterministicMath.Max(g.YRoot + 0.1, _damageAeroGeom.InnerCentroidYL);
        double yInR = DeterministicMath.Max(g.YRoot + 0.1, _damageAeroGeom.InnerCentroidYR);
        double yOutL = DeterministicMath.Max(g.YOuter + 0.1, _damageAeroGeom.OuterCentroidYL);
        double yOutR = DeterministicMath.Max(g.YOuter + 0.1, _damageAeroGeom.OuterCentroidYR);

        double structRootMassArmL = (inDetL ? 0.0 : g.InnerWingMassL * (yInL - g.YRoot))
            + (outDetL ? 0.0 : g.OuterWingMassL * (yOutL - g.YRoot));
        double structRootMassArmR = (inDetR ? 0.0 : g.InnerWingMassR * (yInR - g.YRoot))
            + (outDetR ? 0.0 : g.OuterWingMassR * (yOutR - g.YRoot));

        double fuelRootMassArmL = inDetL ? 0.0 : fuelKgL * g.WingFuelArmFromRootL;
        double fuelRootMassArmR = inDetR ? 0.0 : fuelKgR * g.WingFuelArmFromRootR;

        double nzG = loadG * gravityMagnitude;
        double reliefRootL = nzG * (structRootMassArmL + engRootL + fuelRootMassArmL + storeRootL);
        double reliefRootR = nzG * (structRootMassArmR + engRootR + fuelRootMassArmR + storeRootR);

        double mbRootL = inDetL ? 0.0 : halfWingLiftL * DeterministicMath.Max(0.1, yCpL - g.YRoot) - reliefRootL;
        double mbRootR = inDetR ? 0.0 : halfWingLiftR * DeterministicMath.Max(0.1, yCpR - g.YRoot) - reliefRootR;

        // Outer-wing mid-span bending at y_out.
        double outLiftL = outDetL ? 0.0 : halfWingLiftL * _damageAeroGeom.OuterLiftWeightL;
        double outLiftR = outDetR ? 0.0 : halfWingLiftR * _damageAeroGeom.OuterLiftWeightR;
        double reliefOutL = outDetL ? 0.0 : nzG * (g.OuterWingMassL * (yOutL - g.YOuter) + engOutL + fuelKgL * g.WingFuelOuterMassArmRatioL + storeOutL);
        double reliefOutR = outDetR ? 0.0 : nzG * (g.OuterWingMassR * (yOutR - g.YOuter) + engOutR + fuelKgR * g.WingFuelOuterMassArmRatioR + storeOutR);
        double mbOutL = outDetL ? 0.0 : outLiftL * (yOutL - g.YOuter) - reliefOutL;
        double mbOutR = outDetR ? 0.0 : outLiftR * (yOutR - g.YOuter) - reliefOutR;

        // 3. Dynamic-pressure torsion M_t,s = qbar * (S/2) * c_bar * |C_m,ac + C_m,delta_a * delta_a,s + (x_cp-x_ea)/c * C_L,s|.
        // +aileron = roll right = LEFT aileron TE down (+delta_a -> nose-down torsion reinforcing CmAc), RIGHT aileron TE up (-delta_a).
        double halfSC = qbar * (0.5 * d.WingAreaM2) * d.MeanChordM;
        double mtL = inDetL ? 0.0 : halfSC * DeterministicMath.Abs(
            WingTorsionCmAc + WingTorsionCmDeltaA * _lastAileronLeftDeflection + WingTorsionCpEaChordFrac * clWingL);
        double mtR = inDetR ? 0.0 : halfSC * DeterministicMath.Abs(
            WingTorsionCmAc + WingTorsionCmDeltaA * (-_lastAileronRightDeflection) + WingTorsionCpEaChordFrac * clWingR);

        // 4. Interaction ratios R_comb,s scaled by k_arch(I) * k_T(T_spar,s) * (1 - D_fat,s).
        StructuralArchetype arch = AirframeDamage.StructuralArchetype;
        bool davis = AirframeDamage.DavisWingOverride;
        double cFat = StructuralArchetypeCurves.FatigueRateMultiplier(arch);

        double iInL = AirframeDamage.GetIntegrity(AirframePartId.WingInnerL);
        double iInR = AirframeDamage.GetIntegrity(AirframePartId.WingInnerR);
        double iOutL = AirframeDamage.GetIntegrity(AirframePartId.WingOuterL);
        double iOutR = AirframeDamage.GetIntegrity(AirframePartId.WingOuterR);

        double kTL = AirframeDamage.SparThermalStrengthFactor(0);
        double kTR = AirframeDamage.SparThermalStrengthFactor(1);
        double fatScaleL = 1.0 - AirframeDamage.WingFatigue(0);
        double fatScaleR = 1.0 - AirframeDamage.WingFatigue(1);

        double rCombInL = inDetL ? 0.0 : ComputeInteractionRatio(
            mbRootL, mtL, g.MbUltPos0, g.MbUltNeg0, g.MtUlt0,
            StructuralArchetypeCurves.ResidualBendingFactor(arch, iInL, davis),
            StructuralArchetypeCurves.TorsionalStiffnessFactor(arch, iInL),
            kTL, fatScaleL);
        double rCombInR = inDetR ? 0.0 : ComputeInteractionRatio(
            mbRootR, mtR, g.MbUltPos0, g.MbUltNeg0, g.MtUlt0,
            StructuralArchetypeCurves.ResidualBendingFactor(arch, iInR, davis),
            StructuralArchetypeCurves.TorsionalStiffnessFactor(arch, iInR),
            kTR, fatScaleR);

        double rCombOutL = outDetL ? 0.0 : ComputeInteractionRatio(
            mbOutL, mtL * 0.45, g.MbOutUltPos0, g.MbOutUltNeg0, g.MtUlt0 * 0.60,
            StructuralArchetypeCurves.ResidualBendingFactor(arch, iOutL, davis),
            StructuralArchetypeCurves.TorsionalStiffnessFactor(arch, iOutL),
            kTL, fatScaleL);
        double rCombOutR = outDetR ? 0.0 : ComputeInteractionRatio(
            mbOutR, mtR * 0.45, g.MbOutUltPos0, g.MbOutUltNeg0, g.MtUlt0 * 0.60,
            StructuralArchetypeCurves.ResidualBendingFactor(arch, iOutR, davis),
            StructuralArchetypeCurves.TorsionalStiffnessFactor(arch, iOutR),
            kTR, fatScaleR);

        // 5. Irreversible low-cycle crack-growth fatigue (NEVER decays) above yield R_comb > 0.667.
        double sidePeakL = DeterministicMath.Max(rCombInL, rCombOutL);
        double sidePeakR = DeterministicMath.Max(rCombInR, rCombOutR);
        if (sidePeakL > YieldRatioThreshold)
        {
            double iMinL = outDetL ? iInL : DeterministicMath.Min(iInL, iOutL);
            double dFatL = cFat * CrackGrowthBaseRate
                * DeterministicMath.Pow(sidePeakL - YieldRatioThreshold, 2.5)
                * (1.0 + 2.5 * (1.0 - iMinL)) * dt;
            AirframeDamage.AddWingFatigue(0, dFatL);
        }
        if (sidePeakR > YieldRatioThreshold)
        {
            double iMinR = outDetR ? iInR : DeterministicMath.Min(iInR, iOutR);
            double dFatR = cFat * CrackGrowthBaseRate
                * DeterministicMath.Pow(sidePeakR - YieldRatioThreshold, 2.5)
                * (1.0 + 2.5 * (1.0 - iMinR)) * dt;
            AirframeDamage.AddWingFatigue(1, dFatR);
        }

        double maxRComb = DeterministicMath.Max(sidePeakL, sidePeakR);
        double warningIntensity = maxRComb > WarningBandThreshold
            ? DeterministicMath.Clamp((maxRComb - WarningBandThreshold) / (1.0 - WarningBandThreshold), 0.0, 1.0)
            : 0.0;
        if (warningIntensity > 0.0)
        {
            AirframeDamage.RaiseEvent(AirframeDamageEventFlags.SparYieldCrack);
            _lastStructuralWarningBuffet = warningIntensity * 0.35;
        }
        else
        {
            _lastStructuralWarningBuffet = 0.0;
        }

        // 6. Weakest-station snap at R_comb >= 1.0 (>= 0.08 s sustained) or > 1.15 instantaneous (NEVER hardcoded left).
        UpdateStationOverload(0, rCombInL, dt);
        UpdateStationOverload(1, rCombInR, dt);
        UpdateStationOverload(2, rCombOutL, dt);
        UpdateStationOverload(3, rCombOutR, dt);

        if (AllowIrreversibleStructuralFailure && airspeed > 35.0)
        {
            int failStation = -1;
            double bestRatio = 0.0;
            CheckSnapCandidate(0, rCombInL, !inDetL, ref failStation, ref bestRatio);
            CheckSnapCandidate(1, rCombInR, !inDetR, ref failStation, ref bestRatio);
            CheckSnapCandidate(2, rCombOutL, !outDetL, ref failStation, ref bestRatio);
            CheckSnapCandidate(3, rCombOutR, !outDetR, ref failStation, ref bestRatio);

            if (failStation >= 0)
            {
                AirframePartId failPart = failStation switch
                {
                    0 => AirframePartId.WingInnerL,
                    1 => AirframePartId.WingInnerR,
                    2 => AirframePartId.WingOuterL,
                    _ => AirframePartId.WingOuterR,
                };
                AirframeDamage.DetachPart(failPart);
                AirframeDamage.RaiseEvent(AirframeDamageEventFlags.SparYieldCrack);
                _stationOverloadSeconds[failStation] = 0.0;
            }
        }

        LastStructuralLoad = new StructuralLoadDiagnostics(
            LeftRootBendingNm: mbRootL,
            RightRootBendingNm: mbRootR,
            LeftRootReliefNm: reliefRootL,
            RightRootReliefNm: reliefRootR,
            LeftTorsionNm: mtL,
            RightTorsionNm: mtR,
            LeftInnerRatioRComb: rCombInL,
            RightInnerRatioRComb: rCombInR,
            LeftOuterRatioRComb: rCombOutL,
            RightOuterRatioRComb: rCombOutR,
            LeftWingFatigue: AirframeDamage.WingFatigue(0),
            RightWingFatigue: AirframeDamage.WingFatigue(1),
            MinControlFlutterSpeedMs: minCtrlVf,
            MinWingFlutterSpeedMs: minWingVf,
            StructuralWarningIntensity: warningIntensity);
    }

    private static double ComputeInteractionRatio(
        double mbNm,
        double mtNm,
        double mbUltPos0,
        double mbUltNeg0,
        double mtUlt0,
        double kArch,
        double kGj,
        double kT,
        double fatScale)
    {
        double mbCap0 = mbNm >= 0.0 ? mbUltPos0 : mbUltNeg0;
        double mbCap = DeterministicMath.Max(100.0, mbCap0 * kArch * kT * fatScale);
        double mtCap = DeterministicMath.Max(100.0, mtUlt0 * kGj * kT * fatScale);
        double rb = DeterministicMath.Abs(mbNm) / mbCap;
        double rt = mtNm / mtCap;
        return DeterministicMath.Sqrt(rb * rb + rt * rt);
    }

    private void UpdateStationOverload(int stationIdx, double rComb, double dt)
    {
        if (rComb >= 1.0)
        {
            _stationOverloadSeconds[stationIdx] += dt;
        }
        else if (rComb < 0.95)
        {
            _stationOverloadSeconds[stationIdx] = 0.0;
        }
    }

    private void CheckSnapCandidate(int idx, double rComb, bool attached, ref int failStation, ref double bestRatio)
    {
        if (!attached)
        {
            return;
        }
        bool triggered = rComb > InstantSnapRatio || (rComb >= 1.0 && _stationOverloadSeconds[idx] >= SustainedSnapSeconds);
        if (triggered && rComb > bestRatio + 1e-12)
        {
            bestRatio = rComb;
            failStation = idx;
        }
    }

    private void ComputeCurrentWingFuelMasses(out double leftFuelKg, out double rightFuelKg)
    {
        if (State.FuelKg <= 0.0 || Definition.FuelMassKg <= 1e-6)
        {
            leftFuelKg = 0.0;
            rightFuelKg = 0.0;
            return;
        }

        if (AirframeDamage.IsIntact)
        {
            double frac = DeterministicMath.Clamp(State.FuelKg / Definition.FuelMassKg, 0.0, 1.0);
            leftFuelKg = _structGeom.WingFuelCapKgL * frac;
            rightFuelKg = _structGeom.WingFuelCapKgR * frac;
            return;
        }

        double w0 = AirframeDamage.TankCapacityShare(0) * AirframeDamage.TankFuelFraction(0);
        double w1 = AirframeDamage.TankCapacityShare(1) * AirframeDamage.TankFuelFraction(1);
        double w2 = AirframeDamage.TankCapacityShare(2) * AirframeDamage.TankFuelFraction(2);
        double wSum = w0 + w1 + w2;
        if (wSum <= 1e-9)
        {
            leftFuelKg = 0.0;
            rightFuelKg = 0.0;
            return;
        }

        leftFuelKg = State.FuelKg * (w1 / wSum);
        rightFuelKg = State.FuelKg * (w2 / wSum);
    }

    private void ComputeWingEngineRelief(
        double yRoot,
        double yOuter,
        out double leftRootKgM,
        out double rightRootKgM,
        out double leftOuterKgM,
        out double rightOuterKgM)
    {
        leftRootKgM = 0.0;
        rightRootKgM = 0.0;
        leftOuterKgM = 0.0;
        rightOuterKgM = 0.0;

        int engCount = System.Math.Min(_engineConfigs.Length, AirframeDamageState.MaxEngines);
        for (int e = 0; e < engCount; e++)
        {
            if (IsEngineDetached(e))
            {
                continue;
            }
            double y = _engineConfigs[e].PositionBody.Y;
            double absY = DeterministicMath.Abs(y);
            if (absY <= yRoot)
            {
                continue;
            }
            double m = _engineMassKg[e];
            double rootArm = absY - yRoot;
            double outArm = absY > yOuter ? absY - yOuter : 0.0;
            if (y < 0.0)
            {
                leftRootKgM += m * rootArm;
                leftOuterKgM += m * outArm;
            }
            else
            {
                rightRootKgM += m * rootArm;
                rightOuterKgM += m * outArm;
            }
        }
    }

    private static double ResolveMassFraction(DamagePartVolume[] massParts, AirframePartId part, double fallback)
    {
        for (int i = 0; i < massParts.Length; i++)
        {
            if (massParts[i].PartId == part && massParts[i].MassFraction > 0.0)
            {
                return massParts[i].MassFraction;
            }
        }
        return fallback;
    }

    private static double ResolveVolumeAbsCentroidY(DamagePartVolume[] volumes, AirframePartId part, double fallback)
    {
        for (int i = 0; i < volumes.Length; i++)
        {
            if (volumes[i].PartId == part)
            {
                return DeterministicMath.Abs(volumes[i].CenterBody.Y);
            }
        }
        return fallback;
    }
}
