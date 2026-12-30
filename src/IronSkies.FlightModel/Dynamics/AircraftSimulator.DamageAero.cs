using IronSkies.FlightModel.Aero;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Aircraft;

/// <summary>
/// Read-only diagnostic snapshot of the active damaged aerodynamic &amp; stability derivatives
/// evaluated on the most recent step when <c>!AirframeDamage.IsIntact</c> (Spec 0156).
/// Value type; zero heap allocations.
/// </summary>
public readonly record struct DamageAeroDiagnostics(
    double EffectiveCmAlphaPerRad,
    double EffectiveCmQ,
    double EffectiveCnBetaPerRad,
    double EffectiveCnR,
    double EffectiveClP,
    double EffectiveClBetaPerRad,
    double LeftWingStallRad,
    double RightWingStallRad,
    double LeftWingCl,
    double RightWingCl,
    double DeltaClWing,
    double DeltaCnWing,
    double TailEffectivenessFH,
    double FinEffectivenessFV,
    double EffectiveAspectRatio,
    double EffectiveOswaldEfficiency);

public sealed partial class AircraftSimulator
{
    private const double DefaultCmaWingBody = 0.38;
    private const double DefaultCnbFuselage = -0.055;
    private const double JetInCrossflowDragK = 0.60;
    private const double WingOuterEllipticalTipFactor = 0.48;
    private const double OuterDetachedTipSpilloverLoss = 0.04;
    private const double SkinLiftSlopeLossFactor = 0.48;
    private const double SkinStallDropFactor = 0.34;
    private const double OuterDetachedStallDropFactor = 0.12;
    private const double ChordwiseSuctionCm0Factor = -0.025;

    private readonly struct DamageAeroGeometry
    {
        public readonly double InnerCentroidYL;
        public readonly double OuterCentroidYL;
        public readonly double InnerCentroidYR;
        public readonly double OuterCentroidYR;
        public readonly double StubArmYL;
        public readonly double StubArmYR;
        public readonly double InnerLiftWeightL;
        public readonly double OuterLiftWeightL;
        public readonly double InnerLiftWeightR;
        public readonly double OuterLiftWeightR;
        public readonly double TailShareL;
        public readonly double TailShareR;
        public readonly double FinShare;

        public DamageAeroGeometry(AircraftDefinition definition, AirframeHitboxLayout layout)
        {
            double halfSpan = DeterministicMath.Max(2.0, definition.WingSpanM * 0.5);
            InnerCentroidYL = ResolvePartAbsCentroidY(layout.Volumes, AirframePartId.WingInnerL, halfSpan * 0.28);
            OuterCentroidYL = ResolvePartAbsCentroidY(layout.Volumes, AirframePartId.WingOuterL, halfSpan * 0.72);
            InnerCentroidYR = ResolvePartAbsCentroidY(layout.Volumes, AirframePartId.WingInnerR, halfSpan * 0.28);
            OuterCentroidYR = ResolvePartAbsCentroidY(layout.Volumes, AirframePartId.WingOuterR, halfSpan * 0.72);

            StubArmYL = ResolveWingStubArmY(layout.Volumes, AirframePartId.WingInnerL, halfSpan * 0.50);
            StubArmYR = ResolveWingStubArmY(layout.Volumes, AirframePartId.WingInnerR, halfSpan * 0.50);

            double rawInL = ResolveLiftShare(layout.MassParts, AirframePartId.WingInnerL, 0.30);
            double rawOutL = ResolveLiftShare(layout.MassParts, AirframePartId.WingOuterL, 0.20) * WingOuterEllipticalTipFactor;
            double sumL = DeterministicMath.Max(1e-6, rawInL + rawOutL);
            InnerLiftWeightL = rawInL / sumL;
            OuterLiftWeightL = rawOutL / sumL;

            double rawInR = ResolveLiftShare(layout.MassParts, AirframePartId.WingInnerR, 0.30);
            double rawOutR = ResolveLiftShare(layout.MassParts, AirframePartId.WingOuterR, 0.20) * WingOuterEllipticalTipFactor;
            double sumR = DeterministicMath.Max(1e-6, rawInR + rawOutR);
            InnerLiftWeightR = rawInR / sumR;
            OuterLiftWeightR = rawOutR / sumR;

            double stL = ResolveStabilityShare(layout.MassParts, AirframePartId.TailplaneL, 0.5);
            double stR = ResolveStabilityShare(layout.MassParts, AirframePartId.TailplaneR, 0.5);
            double stSum = DeterministicMath.Max(1e-6, stL + stR);
            TailShareL = stL / stSum;
            TailShareR = stR / stSum;
            FinShare = DeterministicMath.Max(0.1, ResolveStabilityShare(layout.MassParts, AirframePartId.Fin, 1.0));
        }

        private static double ResolvePartAbsCentroidY(DamagePartVolume[] volumes, AirframePartId part, double fallback)
        {
            double weighted = 0.0;
            double totalWeight = 0.0;
            for (int i = 0; i < volumes.Length; i++)
            {
                if (volumes[i].PartId != part)
                {
                    continue;
                }
                Vec3 he = volumes[i].HalfExtentsBody;
                double w = he.X * he.Y * he.Z;
                if (!double.IsFinite(w) || w <= 0.0)
                {
                    w = 1.0;
                }
                weighted += DeterministicMath.Abs(volumes[i].CenterBody.Y) * w;
                totalWeight += w;
            }
            return totalWeight > 0.0 ? weighted / totalWeight : fallback;
        }

        private static double ResolveWingStubArmY(DamagePartVolume[] volumes, AirframePartId innerWingPart, double fallback)
        {
            double maxEdge = 0.0;
            for (int i = 0; i < volumes.Length; i++)
            {
                if (volumes[i].PartId != innerWingPart)
                {
                    continue;
                }
                double edge = DeterministicMath.Abs(volumes[i].CenterBody.Y) + volumes[i].HalfExtentsBody.Y;
                if (edge > maxEdge)
                {
                    maxEdge = edge;
                }
            }
            return maxEdge > 0.0 ? maxEdge : fallback;
        }

        private static double ResolveLiftShare(DamagePartVolume[] massParts, AirframePartId part, double fallback)
        {
            for (int i = 0; i < massParts.Length; i++)
            {
                if (massParts[i].PartId == part && massParts[i].LiftShare > 0.0)
                {
                    return massParts[i].LiftShare;
                }
            }
            return fallback;
        }

        private static double ResolveStabilityShare(DamagePartVolume[] massParts, AirframePartId part, double fallback)
        {
            for (int i = 0; i < massParts.Length; i++)
            {
                if (massParts[i].PartId == part && massParts[i].StabilityShare > 0.0)
                {
                    return massParts[i].StabilityShare;
                }
            }
            return fallback;
        }
    }

    private struct DamageAeroState
    {
        public double LeftAreaFraction;
        public double RightAreaFraction;
        public double LeftSkinDamage;
        public double RightSkinDamage;
        public double LeftLiftSlopeFactor;
        public double RightLiftSlopeFactor;
        public double LeftStallRad;
        public double RightStallRad;
        public double LeftCentroidY;
        public double RightCentroidY;
        public bool LeftInnerDetached;
        public bool RightInnerDetached;
        public bool LeftOuterDetached;
        public bool RightOuterDetached;

        public double TailEffectivenessFH;
        public double FinEffectivenessFV;
        public double RollDampingScale;
        public double ClBetaScale;
        public double ClRScale;
        public double CnPScale;
        public double CyRScale;
        public double HingeDragCd;
        public double LeftHingeDragCd;
        public double RightHingeDragCd;
        public double FlapLeft;
        public double FlapRight;
        public double ElevLeft;
        public double ElevRight;
        public double WingSkinDamageAvg;
        public double SurfaceDamageFraction;

        // Populated during force evaluation and consumed during moment evaluation.
        public double LeftWingCl;
        public double RightWingCl;
        public double LeftWingClNoRoll;
        public double RightWingClNoRoll;
        public double LeftDeltaAlphaRoll;
        public double RightDeltaAlphaRoll;
        public double LeftStallExcess;
        public double RightStallExcess;
        public double LeftWingDragCd;
        public double RightWingDragCd;
        public double LeftStubDragCd;
        public double RightStubDragCd;
        public double EffectiveAr;
        public double EffectiveOswald;
    }

    private DamageAeroGeometry _damageAeroGeom;

    /// <summary>Last evaluated damaged aerodynamic &amp; stability derivatives (valid when <c>!AirframeDamage.IsIntact</c>).</summary>
    public DamageAeroDiagnostics LastDamageAero { get; private set; }

    private void InitializeDamageAeroGeometry(AircraftDefinition definition, AirframeHitboxLayout layout)
    {
        _damageAeroGeom = new DamageAeroGeometry(definition, layout);
    }

    private void BuildDamagedControlAndPanelState(
        double elevatorRaw,
        double aileronRaw,
        double rudderRaw,
        double trimElevator,
        double trimAileron,
        double trimRudder,
        double alpha,
        double beta,
        double qbar,
        double easMs,
        double rollRateRadS,
        double airspeedMs,
        double gDownBody,
        out double elevator,
        out double aileron,
        out double rudder,
        out double physicalElevator,
        out double physicalRudder,
        out double effectiveFlapPos,
        out DamageAeroState s)
    {
        AircraftDefinition d = Definition;
        s = default;

        UpdateComputedStickFreeStabilityFactors();

        EvaluateControlSurfacePhysical(
            AirframePartId.AileronL, ControlRunAxis.AileronL, aileronRaw, trimAileron,
            alpha, beta, qbar, rollRateRadS, airspeedMs, gDownBody,
            out double ailL, out _, out double dAilL);
        EvaluateControlSurfacePhysical(
            AirframePartId.AileronR, ControlRunAxis.AileronR, aileronRaw, trimAileron,
            alpha, beta, qbar, rollRateRadS, airspeedMs, gDownBody,
            out double ailR, out _, out double dAilR);
        EvaluateControlSurfacePhysical(
            AirframePartId.ElevatorL, ControlRunAxis.Elevator, elevatorRaw, trimElevator,
            alpha, beta, qbar, rollRateRadS, airspeedMs, gDownBody,
            out double elevL, out double physElevL, out double dElevL);
        EvaluateControlSurfacePhysical(
            AirframePartId.ElevatorR, ControlRunAxis.Elevator, elevatorRaw, trimElevator,
            alpha, beta, qbar, rollRateRadS, airspeedMs, gDownBody,
            out double elevR, out double physElevR, out double dElevR);
        EvaluateControlSurfacePhysical(
            AirframePartId.Rudder, ControlRunAxis.Rudder, rudderRaw, trimRudder,
            alpha, beta, qbar, rollRateRadS, airspeedMs, gDownBody,
            out double rudDef, out double physRudDef, out double dRud);
        EvaluateControlSurfacePhysical(
            AirframePartId.FlapL, null, _flapPosition, 0.0,
            alpha, beta, qbar, rollRateRadS, airspeedMs, gDownBody,
            out double flapL, out _, out double dFlapL);
        EvaluateControlSurfacePhysical(
            AirframePartId.FlapR, null, _flapPosition, 0.0,
            alpha, beta, qbar, rollRateRadS, airspeedMs, gDownBody,
            out double flapR, out _, out double dFlapR);

        // Couple high-speed aeroelastic aileron reversal to per-wing torsional stiffness k_GJ(I) * k_T(T) (Spec 0157).
        ailL *= ComputeAileronReversalFactor(d, easMs, side: 0);
        ailR *= ComputeAileronReversalFactor(d, easMs, side: 1);
        _lastAileronLeftDeflection = ailL;
        _lastAileronRightDeflection = ailR;

        double hingeDrag = dAilL + dAilR + dElevL + dElevR + dRud + dFlapL + dFlapR;

        double tailL = AirframeDamage.SurfaceEffectiveness(AirframePartId.TailplaneL);
        double tailR = AirframeDamage.SurfaceEffectiveness(AirframePartId.TailplaneR);
        double finEff = AirframeDamage.SurfaceEffectiveness(AirframePartId.Fin);

        elevL *= tailL;
        elevR *= tailR;
        elevator = DeterministicMath.Clamp(0.5 * (elevL + elevR), -1.0, 1.0);
        physicalElevator = DeterministicMath.Clamp(0.5 * (physElevL * tailL + physElevR * tailR), -1.0, 1.0);
        aileron = DeterministicMath.Clamp(0.5 * (ailL + ailR), -1.0, 1.0);
        ControlLinkageState rudRunState = AirframeDamage.GetControlRunState(ControlRunAxis.Rudder);
        if (AirframeDamage.FinCount >= 2
            && !AirframeDamage.IsDetached(AirframePartId.Rudder)
            && !AirframeDamage.IsJammed(AirframePartId.Rudder)
            && !AirframeDamage.IsFreeFloating(AirframePartId.Rudder)
            && (rudRunState == ControlLinkageState.Intact || rudRunState == ControlLinkageState.Restricted))
        {
            double twinCap = DeterministicMath.Min(
                AirframeDamage.GetSurfaceRestrictedCap(AirframePartId.Rudder),
                AirframeDamage.GetControlRunTravelCap(ControlRunAxis.Rudder));
            double clampedRud = DeterministicMath.Clamp(rudderRaw, -twinCap, twinCap);
            rudder = DeterministicMath.Clamp(clampedRud * AirframeDamage.EffectiveTwinRudderScale(), -1.0, 1.0);
            physicalRudder = rudder;
        }
        else
        {
            rudder = DeterministicMath.Clamp(rudDef * finEff, -1.0, 1.0);
            physicalRudder = DeterministicMath.Clamp(physRudDef * finEff, -1.0, 1.0);
        }
        effectiveFlapPos = DeterministicMath.Clamp(0.5 * (flapL + flapR), 0.0, 1.0);

        // Per-wing strip parameters reading geometric centroids and lift shares from HitboxLayout.
        ComputeWingHalfParams(
            AirframePartId.WingInnerL, AirframePartId.WingOuterL,
            _damageAeroGeom.InnerCentroidYL, _damageAeroGeom.OuterCentroidYL,
            _damageAeroGeom.InnerLiftWeightL, _damageAeroGeom.OuterLiftWeightL,
            d.AlphaStallRad,
            out s.LeftInnerDetached, out s.LeftOuterDetached,
            out s.LeftAreaFraction, out s.LeftSkinDamage,
            out s.LeftLiftSlopeFactor, out s.LeftStallRad, out s.LeftCentroidY,
            out double kDampL, out double kDihL);

        ComputeWingHalfParams(
            AirframePartId.WingInnerR, AirframePartId.WingOuterR,
            _damageAeroGeom.InnerCentroidYR, _damageAeroGeom.OuterCentroidYR,
            _damageAeroGeom.InnerLiftWeightR, _damageAeroGeom.OuterLiftWeightR,
            d.AlphaStallRad,
            out s.RightInnerDetached, out s.RightOuterDetached,
            out s.RightAreaFraction, out s.RightSkinDamage,
            out s.RightLiftSlopeFactor, out s.RightStallRad, out s.RightCentroidY,
            out double kDampR, out double kDihR);

        s.TailEffectivenessFH = DeterministicMath.Clamp(
            tailL * _damageAeroGeom.TailShareL + tailR * _damageAeroGeom.TailShareR, 0.0, 1.0);
        s.FinEffectivenessFV = DeterministicMath.Clamp(finEff, 0.0, 1.0);

        // y^2-weighted roll damping (0.22 inner / 0.78 outer per half-wing),
        // retaining a small fuselage bluff-body floor (0.08) if both wings are lost.
        s.RollDampingScale = DeterministicMath.Max(0.08, 0.5 * (kDampL + kDampR));
        // Dihedral Cl_beta combines wing dihedral (~85%, outer-span weighted) and vertical fin height (~15%).
        s.ClBetaScale = 0.85 * (0.5 * (kDihL + kDihR)) + 0.15 * s.FinEffectivenessFV;
        s.ClRScale = 0.85 * s.RollDampingScale + 0.15 * s.FinEffectivenessFV;
        s.CnPScale = s.RollDampingScale;
        s.CyRScale = 0.18 + 0.82 * s.FinEffectivenessFV;

        s.HingeDragCd = hingeDrag;
        s.LeftHingeDragCd = dAilL + dFlapL;
        s.RightHingeDragCd = dAilR + dFlapR;
        s.FlapLeft = flapL;
        s.FlapRight = flapR;
        s.ElevLeft = elevL;
        s.ElevRight = elevR;

        double wingAvgLift = 0.5 * (s.LeftLiftSlopeFactor + s.RightLiftSlopeFactor);
        s.WingSkinDamageAvg = 0.5 * (s.LeftSkinDamage + s.RightSkinDamage);
        double ctrlLoss = hingeDrag > 0.0 ? DeterministicMath.Clamp(hingeDrag * 40.0, 0.0, 0.35) : 0.0;
        s.SurfaceDamageFraction = DeterministicMath.Clamp(
            (1.0 - wingAvgLift) + 0.5 * (1.0 - s.TailEffectivenessFH)
            + 0.35 * (1.0 - s.FinEffectivenessFV) + ctrlLoss,
            0.0, 1.0);
    }

    private void ComputeWingHalfParams(
        AirframePartId innerPart,
        AirframePartId outerPart,
        double yIn,
        double yOut,
        double wIn,
        double wOut,
        double alphaStallBaseRad,
        out bool innerDetached,
        out bool outerDetached,
        out double fArea,
        out double dSkin,
        out double kA,
        out double alphaStallRad,
        out double yCp,
        out double kDamp,
        out double kDih)
    {
        innerDetached = AirframeDamage.IsDetached(innerPart);
        outerDetached = innerDetached || AirframeDamage.IsDetached(outerPart);

        if (innerDetached)
        {
            fArea = 0.0;
            dSkin = 1.0;
            kA = 0.0;
            alphaStallRad = DeterministicMath.Max(0.45 * alphaStallBaseRad, alphaStallBaseRad * 0.55);
            yCp = 0.0;
            kDamp = 0.0;
            kDih = 0.0;
            return;
        }

        double iIn = AirframeDamage.GetIntegrity(innerPart);
        double iOut = outerDetached ? 0.0 : AirframeDamage.GetIntegrity(outerPart);
        kDamp = 0.22 * iIn + 0.78 * iOut;
        kDih = 0.28 * iIn + 0.72 * iOut;

        if (outerDetached)
        {
            fArea = wIn * (1.0 - OuterDetachedTipSpilloverLoss);
            dSkin = 1.0 - iIn;
            yCp = yIn;
        }
        else
        {
            fArea = 1.0;
            dSkin = wIn * (1.0 - iIn) + wOut * (1.0 - iOut);
            double effIn = wIn * (1.0 - SkinLiftSlopeLossFactor * (1.0 - iIn));
            double effOut = wOut * (1.0 - SkinLiftSlopeLossFactor * (1.0 - iOut));
            double effSum = DeterministicMath.Max(1e-6, effIn + effOut);
            yCp = (effIn * yIn + effOut * yOut) / effSum;
        }

        // Burned-off fabric skin on GeodeticFabric airframes degrades airfoil lift & stall margin without weakening metal lattice (Spec 0159).
        int fabricSide = innerPart == AirframePartId.WingInnerL ? 0 : 1;
        double fabricBurn = AirframeDamage.FabricBurnFraction(fabricSide);
        if (fabricBurn > 0.0)
        {
            dSkin = DeterministicMath.Clamp(dSkin + 0.55 * fabricBurn, 0.0, 1.0);
        }

        kA = fArea * (1.0 - SkinLiftSlopeLossFactor * dSkin);
        double stallScale = 1.0 - SkinStallDropFactor * dSkin
            - (outerDetached ? OuterDetachedStallDropFactor : 0.0);
        alphaStallRad = alphaStallBaseRad * DeterministicMath.Clamp(stallScale, 0.45, 1.0);
    }

    private void ApplyStripDeltaAeroForces(
        AircraftDefinition d,
        double alpha,
        double beta,
        double elevatorAero,
        double rudder,
        double phat,
        double rhat,
        double rollRateRadS,
        double airspeedMs,
        double heightOverSpan,
        double mach,
        ref double cl,
        ref double cd,
        ref double cy,
        ref DamageAeroState s)
    {
        // Preserve any ice lift scaling already baked into intact cl.
        double intactRefCl = AeroModel.LiftCoefficient(
            d, alpha, elevatorAero, 0.5 * (s.FlapLeft + s.FlapRight), heightOverSpan, mach);
        double iceLiftRatio = !Ice.None && DeterministicMath.Abs(intactRefCl) > 1e-4
            ? DeterministicMath.Clamp(cl / intactRefCl, 0.4, 1.2)
            : 1.0;

        double deltaAlphaL = airspeedMs > MinSpeedForAero && !s.LeftInnerDetached
            ? DeterministicMath.Clamp(rollRateRadS * s.LeftCentroidY / airspeedMs, -0.35, 0.35)
            : 0.0;
        double deltaAlphaR = airspeedMs > MinSpeedForAero && !s.RightInnerDetached
            ? DeterministicMath.Clamp(rollRateRadS * s.RightCentroidY / airspeedMs, -0.35, 0.35)
            : 0.0;

        // Body axes (+p = right-wing-down): left wing rises (alpha - p*y/V), right wing drops (alpha + p*y/V).
        double alphaEffL = alpha - deltaAlphaL;
        double alphaEffR = alpha + deltaAlphaR;

        double clL0 = EvaluateHalfWingCl(
            d, alpha, s.LeftStallRad, s.LeftLiftSlopeFactor, s.FlapLeft, heightOverSpan, mach, out _) * iceLiftRatio;
        double clR0 = EvaluateHalfWingCl(
            d, alpha, s.RightStallRad, s.RightLiftSlopeFactor, s.FlapRight, heightOverSpan, mach, out _) * iceLiftRatio;

        double clL = EvaluateHalfWingCl(
            d, alphaEffL, s.LeftStallRad, s.LeftLiftSlopeFactor, s.FlapLeft, heightOverSpan, mach,
            out double stallExcessL) * iceLiftRatio;
        double clR = EvaluateHalfWingCl(
            d, alphaEffR, s.RightStallRad, s.RightLiftSlopeFactor, s.FlapRight, heightOverSpan, mach,
            out double stallExcessR) * iceLiftRatio;

        double clWing = 0.5 * (clL + clR);
        double elevLift = d.ClElevatorPerRad * elevatorAero;
        cl = clWing + elevLift;

        // Induced drag computed on true post-damage wing lift with degraded Oswald efficiency and effective AR.
        double spanFracL = s.LeftInnerDetached ? 0.0 : (s.LeftOuterDetached ? 0.60 : 1.0);
        double spanFracR = s.RightInnerDetached ? 0.0 : (s.RightOuterDetached ? 0.60 : 1.0);
        double bEffFrac = DeterministicMath.Clamp(0.5 * (spanFracL + spanFracR), 0.30, 1.0);
        double sEffFrac = DeterministicMath.Clamp(0.5 * (s.LeftAreaFraction + s.RightAreaFraction), 0.30, 1.0);
        double arEff = d.AspectRatio * (bEffFrac * bEffFrac) / sEffFrac;

        int outerDetCount = (s.LeftOuterDetached ? 1 : 0) + (s.RightOuterDetached ? 1 : 0);
        double eEff = DeterministicMath.Max(
            0.20, d.OswaldEfficiency * (1.0 - 0.35 * s.WingSkinDamageAvg - 0.25 * (outerDetCount * 0.5)));

        double baseDenom = DeterministicMath.Max(0.1, DeterministicMath.Pi * d.OswaldEfficiency * d.AspectRatio);
        double damagedDenom = DeterministicMath.Max(0.1, DeterministicMath.Pi * eEff * arEff);
        // Replace intact attached induced drag (already inside AeroModel.DragCoefficient at this alpha)
        // with true post-damage wing induced drag clWing^2 / (pi * e_eff * AR_eff), smoothly blended out
        // past intact stall so post-stall flat-plate table drag is never distorted.
        double intactWingCl = (intactRefCl - elevLift) * iceLiftRatio;
        double stallBlendW = DeterministicMath.Max(0.035, d.StallBlendRad);
        double attachedFactor = DeterministicMath.Clamp(
            1.0 - (DeterministicMath.Abs(alpha) - d.AlphaStallRad) / stallBlendW, 0.0, 1.0);
        double cdiDelta = attachedFactor * ((clWing * clWing) / damagedDenom - (intactWingCl * intactWingCl) / baseDenom);

        // Jet-in-crossflow incidence-coupled drag and local early-stall separation drag.
        double cdJetL = s.LeftInnerDetached ? 0.0 : 0.5 * JetInCrossflowDragK * s.LeftSkinDamage * alphaEffL * alphaEffL;
        double cdJetR = s.RightInnerDetached ? 0.0 : 0.5 * JetInCrossflowDragK * s.RightSkinDamage * alphaEffR * alphaEffR;
        double cdStallL = 0.14 * stallExcessL * (s.LeftSkinDamage + (s.LeftOuterDetached ? 0.35 : 0.0));
        double cdStallR = 0.14 * stallExcessR * (s.RightSkinDamage + (s.RightOuterDetached ? 0.35 : 0.0));

        double totalBattleDrag = AirframeDamage.ParasiteDragIncrement(d.WingAreaM2) + s.HingeDragCd;
        cd = DeterministicMath.Max(d.Cd0, cd + cdiDelta)
            + cdJetL + cdJetR + 0.5 * (cdStallL + cdStallR) + totalBattleDrag;

        // Per-wing full-S drag breakdown for differential-drag yawing moment ΔCn_wing.
        // Full-S terms (cdSkin, cdJet, cdStub) contribute directly; half-wing terms (cdStall, cdi) carry 0.5 (S/2).
        double sRef = DeterministicMath.Max(4.0, d.WingAreaM2);
        double cdSkinL = (!s.LeftInnerDetached ? AirframeDamage.PartBattleDragCd(AirframePartId.WingInnerL, sRef) : 0.0)
            + (!s.LeftOuterDetached ? AirframeDamage.PartBattleDragCd(AirframePartId.WingOuterL, sRef) : 0.0)
            + s.LeftHingeDragCd;
        double cdSkinR = (!s.RightInnerDetached ? AirframeDamage.PartBattleDragCd(AirframePartId.WingInnerR, sRef) : 0.0)
            + (!s.RightOuterDetached ? AirframeDamage.PartBattleDragCd(AirframePartId.WingOuterR, sRef) : 0.0)
            + s.RightHingeDragCd;

        double cdStubL = s.LeftInnerDetached
            ? AirframeDamage.PartBattleDragCd(AirframePartId.WingInnerL, sRef)
            : (s.LeftOuterDetached ? AirframeDamage.PartBattleDragCd(AirframePartId.WingOuterL, sRef) : 0.0);
        double cdStubR = s.RightInnerDetached
            ? AirframeDamage.PartBattleDragCd(AirframePartId.WingInnerR, sRef)
            : (s.RightOuterDetached ? AirframeDamage.PartBattleDragCd(AirframePartId.WingOuterR, sRef) : 0.0);

        double cdiL = (clL * clL) / damagedDenom;
        double cdiR = (clR * clR) / damagedDenom;

        s.LeftWingCl = clL;
        s.RightWingCl = clR;
        s.LeftWingClNoRoll = clL0;
        s.RightWingClNoRoll = clR0;
        s.LeftDeltaAlphaRoll = deltaAlphaL;
        s.RightDeltaAlphaRoll = deltaAlphaR;
        s.LeftStallExcess = stallExcessL;
        s.RightStallExcess = stallExcessR;
        s.LeftWingDragCd = cdSkinL + cdJetL + 0.5 * (cdStallL + cdiL);
        s.RightWingDragCd = cdSkinR + cdJetR + 0.5 * (cdStallR + cdiR);
        s.LeftStubDragCd = cdStubL;
        s.RightStubDragCd = cdStubR;
        s.EffectiveAr = arEff;
        s.EffectiveOswald = eEff;

        // Decomposed side force: fuselage retains ~35% of CyBeta; fin carries 65%, CyR scales with fin damping.
        double fV = s.FinEffectivenessFV;
        double cyNew = -d.CyBetaPerRad * beta * (0.35 + 0.65 * fV);
        if (d.CyRudderPerRad != 0.0)
        {
            cyNew -= d.CyRudderPerRad * rudder;
        }
        if (d.CyR != 0.0)
        {
            cyNew += d.CyR * rhat * s.CyRScale;
        }
        if (d.CyP != 0.0)
        {
            cyNew += d.CyP * phat * s.RollDampingScale;
        }
        if (d.FinOffsetDeg != 0.0)
        {
            cyNew -= d.CyBetaPerRad * fV * (d.FinOffsetDeg * DeterministicMath.DegToRad);
        }
        cy = cyNew;
    }

    private static double EvaluateHalfWingCl(
        AircraftDefinition d,
        double alphaEff,
        double alphaStallRad,
        double kA,
        double flapPos,
        double heightOverSpan,
        double mach,
        out double stallExcess)
    {
        if (kA <= 0.0)
        {
            stallExcess = 0.0;
            return 0.0;
        }

        double absAlpha = DeterministicMath.Abs(alphaEff);
        double clBase = AeroModel.LiftCoefficient(d, alphaEff, 0.0, flapPos, heightOverSpan, mach);
        double clScaled = clBase * kA;

        if (absAlpha <= alphaStallRad)
        {
            stallExcess = 0.0;
            return clScaled;
        }

        double blendWidth = DeterministicMath.Max(0.035, d.StallBlendRad);
        double excess = DeterministicMath.Clamp((absAlpha - alphaStallRad) / blendWidth, 0.0, 1.0);
        stallExcess = excess;

        double alphaEdge = alphaEff >= 0.0 ? alphaStallRad : -alphaStallRad;
        double clEdge = AeroModel.LiftCoefficient(d, alphaEdge, 0.0, flapPos, heightOverSpan, mach) * kA;
        double clSeparated = 0.50 * clEdge;
        double clFlatPlate = 2.0 * DeterministicMath.Sin(alphaEff) * DeterministicMath.Cos(alphaEff) * kA;
        double postStall = DeterministicMath.Lerp(clEdge, DeterministicMath.Lerp(clSeparated, clFlatPlate, excess), excess);

        // If the intact polar already drops steeper beyond intact stall, take the lower magnitude.
        return DeterministicMath.Abs(postStall) < DeterministicMath.Abs(clScaled) ? postStall : clScaled;
    }

    private void ApplyStripDeltaAeroMoments(
        AircraftDefinition d,
        double alpha,
        double beta,
        double cl,
        double qbar,
        double qhat,
        double phat,
        double rhat,
        double alphaDotHat,
        double aileronRollAero,
        double aileron,
        double rudder,
        double mach,
        double stallBlend,
        ref double cm,
        out double rollCoef,
        out double yawCoef,
        ref double buffetIntensity,
        in DamageAeroState s)
    {
        double fH = s.TailEffectivenessFH;
        double fV = s.FinEffectivenessFV;
        double fFreeE = AirframeDamage.ElevatorStickFreeFactor;
        double fFreeR = AirframeDamage.RudderStickFreeFactor;

        // 1. Decomposed longitudinal stability (keeps wing Cm0, CmFlaps, CmGear, and Mach tuck intact; no 0.15 floor).
        double wingAvgArea = 0.5 * (s.LeftAreaFraction + s.RightAreaFraction);
        double cmaWbRaw = ResolveCmaWingBody(d);
        bool isTailless = cmaWbRaw < 0.0;
        // Wing-body instability exists only while lifting wing area remains attached.
        double cmaWb = isTailless ? cmaWbRaw : cmaWbRaw * wingAvgArea;
        double cmAlphaIntactTerm;
        double intactCmaSlope;
        if (d.Table is { } table)
        {
            double clampedAlpha = DeterministicMath.Clamp(alpha, table.MinAlphaRad, table.MaxAlphaRad);
            cmAlphaIntactTerm = table.CmAt(clampedAlpha, mach) - table.CmAt(0.0, mach);
            const double probeRad = 0.08726646259971647; // 5 deg
            intactCmaSlope = (table.CmAt(probeRad, mach) - table.CmAt(-probeRad, mach)) / (2.0 * probeRad);
        }
        else
        {
            cmAlphaIntactTerm = d.CmAlphaPerRad * alpha;
            intactCmaSlope = d.CmAlphaPerRad;
        }

        double alphaTailFactor = fH * fFreeE;
        double effectiveCmAlpha = cmaWb + alphaTailFactor * (intactCmaSlope - cmaWb);
        // Smooth attached-flow angle sin(a)*cos(a) has exact unit slope at alpha=0 while
        // vanishing cleanly at 90 deg so tumbling wrecks never diverge numerically.
        double alphaWingBody = DeterministicMath.Sin(alpha) * DeterministicMath.Cos(alpha);
        double deltaCmAlpha = (1.0 - alphaTailFactor) * (cmaWb * alphaWingBody - cmAlphaIntactTerm);

        double cmQScale = isTailless ? (0.12 + 0.88 * wingAvgArea) : (0.12 + 0.88 * fH);
        double cmAlphaDotScale = isTailless ? wingAvgArea : fH;
        double effectiveCmQ = d.CmQ * cmQScale;

        cm += deltaCmAlpha
            + d.CmQ * (cmQScale - 1.0) * qhat
            + d.CmAlphaDot * (cmAlphaDotScale - 1.0) * alphaDotHat
            + ChordwiseSuctionCm0Factor * s.WingSkinDamageAvg;

        // 2. Roll moment: y^2-weighted Cl_p, degraded Cl_beta & Cl_r, panel-centroid ΔCl_wing, and stall autorotation.
        double effectiveClP = d.ClP * s.RollDampingScale;
        double effectiveClBeta = d.ClBetaPerRad * s.ClBetaScale;
        // Windward missing-wing asymmetry reduces dihedral roll when sideslip arrives from the damaged side.
        bool windFromDamagedSide = (s.LeftAreaFraction < s.RightAreaFraction && beta < 0.0)
            || (s.RightAreaFraction < s.LeftAreaFraction && beta > 0.0);
        double asymBetaFactor = windFromDamagedSide
            ? 1.0 - 0.30 * DeterministicMath.Abs(s.LeftAreaFraction - s.RightAreaFraction)
            : 1.0;
        rollCoef = effectiveClBeta * asymBetaFactor * beta
            + d.ClAileronPerRad * aileronRollAero
            + d.ClRudderPerRad * rudder
            + effectiveClP * phat;

        double clR = (d.ClR + d.ClRPerCl * cl) * s.ClRScale;
        if (clR != 0.0)
        {
            rollCoef += clR * rhat;
        }
        if (d.WingWashInDiffDeg != 0.0)
        {
            rollCoef += 0.125 * d.ClAlphaPerRad
                * (d.WingWashInDiffDeg * DeterministicMath.DegToRad)
                * wingAvgArea;
        }

        double b = DeterministicMath.Max(1.0, d.WingSpanM);
        double yNormL = s.LeftCentroidY / b;
        double yNormR = s.RightCentroidY / b;
        // If an entire inner wing is severed, root vortex formation shifts the surviving isolated
        // half-wing's spanwise center of pressure outboard toward mid-half-span (~0.30 b -> ΔCl0 ≈ 0.30 CL > 0.25 CL).
        if (s.LeftInnerDetached && !s.RightInnerDetached)
        {
            yNormR = DeterministicMath.Max(yNormR, 0.30);
        }
        else if (s.RightInnerDetached && !s.LeftInnerDetached)
        {
            yNormL = DeterministicMath.Max(yNormL, 0.30);
        }

        // Half-wing lift asymmetry (each half-wing carries area S/2 -> 0.5 factor).
        double deltaClWing = 0.5 * (yNormL * s.LeftWingClNoRoll - yNormR * s.RightWingClNoRoll);
        if (s.LeftStallExcess > 0.0 || s.RightStallExcess > 0.0)
        {
            // Nonlinear post-stall roll-rate delta produces emergent wing-drop & incipient autorotation
            // without double-counting attached linear Cl_p roll damping.
            double nonlinL = (s.LeftWingCl - s.LeftWingClNoRoll)
                - s.LeftLiftSlopeFactor * d.ClAlphaPerRad * (-s.LeftDeltaAlphaRoll);
            double nonlinR = (s.RightWingCl - s.RightWingClNoRoll)
                - s.RightLiftSlopeFactor * d.ClAlphaPerRad * s.RightDeltaAlphaRoll;
            deltaClWing += 0.5 * (yNormL * nonlinL - yNormR * nonlinR);
        }
        rollCoef += deltaClWing;
        // Positive elevator (nose-up) produces downward (+Z) tail force: right tailplane (+Y) gives +Mx, left (-Y) gives -Mx.
        rollCoef += (s.ElevRight - s.ElevLeft) * 0.025;

        // 3. Decomposed directional stability (no 0.15 floor; twin-fin 1-of-2 survival) + differential-drag yaw.
        double cnbFus = ResolveCnbFuselage(d);
        bool isFinless = cnbFus > 0.0;
        double effectiveCnBeta = cnbFus + fV * fFreeR * (d.CnBetaPerRad - cnbFus);
        double effectiveCnR = isFinless
            ? d.CnR * (0.18 + 0.82 * wingAvgArea)
            : d.CnR * (0.18 + 0.82 * fV);
        double betaStab = DeterministicMath.Sin(beta) * DeterministicMath.Cos(beta);

        yawCoef = effectiveCnBeta * betaStab
            + d.CnRudderPerRad * rudder
            + d.CnAileronPerRad * aileron
            + effectiveCnR * rhat;

        double cnP = (d.CnP + d.CnPPerCl * cl) * s.CnPScale;
        if (cnP != 0.0)
        {
            yawCoef += cnP * phat;
        }
        if (d.CnAlphaSpin != 0.0 && stallBlend > 0.0)
        {
            yawCoef += d.CnAlphaSpin * stallBlend * phat;
        }
        if (d.FinOffsetDeg != 0.0)
        {
            yawCoef += d.CnBetaPerRad * fV * (d.FinOffsetDeg * DeterministicMath.DegToRad);
        }

        double stubArmNormL = (s.LeftInnerDetached ? _fuselageHalfWidthY : _damageAeroGeom.StubArmYL) / b;
        double stubArmNormR = (s.RightInnerDetached ? _fuselageHalfWidthY : _damageAeroGeom.StubArmYR) / b;
        // LeftWingDragCd, RightWingDragCd, and Left/RightStubDragCd are all normalized by full wing area S.
        double deltaCnWing = (yNormR * s.RightWingDragCd - yNormL * s.LeftWingDragCd)
            + (stubArmNormR * s.RightStubDragCd - stubArmNormL * s.LeftStubDragCd);
        yawCoef += deltaCnWing;
        yawCoef += (s.FlapLeft - s.FlapRight) * -0.015;

        // 4. Airframe shudder proportional to dynamic pressure * surface damage.
        if (s.SurfaceDamageFraction > 0.01 && qbar > 100.0)
        {
            double qScale = DeterministicMath.Clamp(qbar / 15000.0, 0.0, 1.0);
            double shudder = s.SurfaceDamageFraction * qScale * 0.025;
            double oscPitch = 0.6 * DeterministicMath.Sin(_simTime * 41.0 + 0.4)
                + 0.4 * DeterministicMath.Sin(_simTime * 67.0 + 1.9);
            double oscRoll = 0.6 * DeterministicMath.Sin(_simTime * 47.0 + 1.1)
                + 0.4 * DeterministicMath.Sin(_simTime * 73.0 + 2.5);
            cm += shudder * oscPitch;
            rollCoef += shudder * oscRoll;
            double shudderBuffet = DeterministicMath.Clamp(s.SurfaceDamageFraction * qScale * 0.45, 0.0, 1.0);
            if (shudderBuffet > buffetIntensity)
            {
                buffetIntensity = shudderBuffet;
            }
        }

        LastDamageAero = new DamageAeroDiagnostics(
            EffectiveCmAlphaPerRad: effectiveCmAlpha,
            EffectiveCmQ: effectiveCmQ,
            EffectiveCnBetaPerRad: effectiveCnBeta,
            EffectiveCnR: effectiveCnR,
            EffectiveClP: effectiveClP,
            EffectiveClBetaPerRad: effectiveClBeta,
            LeftWingStallRad: s.LeftStallRad,
            RightWingStallRad: s.RightStallRad,
            LeftWingCl: s.LeftWingCl,
            RightWingCl: s.RightWingCl,
            DeltaClWing: deltaClWing,
            DeltaCnWing: deltaCnWing,
            TailEffectivenessFH: fH,
            FinEffectivenessFV: fV,
            EffectiveAspectRatio: s.EffectiveAr,
            EffectiveOswaldEfficiency: s.EffectiveOswald);
    }

    private static double ResolveCmaWingBody(AircraftDefinition d) => d.EffectiveCmaWingBody;

    private static double ResolveCnbFuselage(AircraftDefinition d) => d.EffectiveCnbFuselage;
}
