using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Aircraft;

public sealed partial class AircraftSimulator
{
    // Authentic WW2 aerodynamically balanced control-surface hinge-moment derivatives
    // (docs/research/combat-damage-flight-and-fire.md §3.2, Spec 0157).
    private const double Ch0Elevator = 0.006;
    private const double ChAlphaElevator = -0.155;
    private const double ChDeltaElevator = -0.45;
    private const double ChDeltaTabElevator = -0.34;
    private const double TauElevator = 0.45;
    private const double DeltaMaxElevatorRad = 0.44;     // ~25 deg
    private const double DeltaTabMaxElevatorRad = 0.175; // ~10 deg

    private const double Ch0Rudder = 0.0;
    private const double ChAlphaRudder = -0.18;
    private const double ChDeltaRudder = -0.45;
    private const double ChDeltaTabRudder = -0.34;
    private const double TauRudder = 0.45;
    private const double DeltaMaxRudderRad = 0.48;       // ~27.5 deg
    private const double DeltaTabMaxRudderRad = 0.175;   // ~10 deg

    private const double Ch0Aileron = -0.008;
    private const double ChAlphaAileron = -0.16;
    private const double ChDeltaAileron = -0.45;
    private const double ChDeltaTabAileron = -0.34;
    private const double DeltaMaxAileronRad = 0.40;      // ~23 deg
    private const double DeltaTabMaxAileronRad = 0.14;   // ~8 deg

    private const double GravityDroopHalfQPa = 180.0;
    private const double FlapBlowbackHalfQPa = 250.0;
    private const double HealthyControlSlewRatePerSec = 5.0;
    private const double WoundedSlewRateScale = 0.60;    // -40% slew rate when wounded
    private const double WoundedForceScale = 0.55;       // -45% H_pilot_max when wounded
    private const double HydraulicsLossForceScale = 0.55;

    /// <summary>Stick-free longitudinal stability factor <c>F_free,e = 1 - tau * C_h_alpha / C_h_delta</c> (~0.845).</summary>
    public const double StickFreeElevatorFactor = 1.0 - TauElevator * (ChAlphaElevator / ChDeltaElevator);

    /// <summary>Stick-free directional stability factor <c>F_free,r = 1 - tau * C_h_alpha / C_h_delta</c> (~0.820).</summary>
    public const double StickFreeRudderFactor = 1.0 - TauRudder * (ChAlphaRudder / ChDeltaRudder);

    private readonly double[] _latchedEngineThrottle = new double[AirframeDamageState.MaxEngines];
    private readonly double[] _latchedEngineMixture = { 0.8, 0.8, 0.8, 0.8 };
    private readonly double[] _latchedEngineRadiator = { 0.5, 0.5, 0.5, 0.5 };

    private double _woundedElevatorSlew;
    private double _woundedAileronSlew;
    private double _woundedRudderSlew;
    private double _lastAileronLeftDeflection;
    private double _lastAileronRightDeflection;

    /// <summary>Last aerodynamic deflection (-1..+1) of the left aileron (for asymmetric torsion/load).</summary>
    public double LastAileronLeftDeflection => _lastAileronLeftDeflection;

    /// <summary>Last aerodynamic deflection (-1..+1) of the right aileron (for asymmetric torsion/load).</summary>
    public double LastAileronRightDeflection => _lastAileronRightDeflection;

    /// <summary>
    /// Computes high-<c>qbar</c> pilot hinge-moment blowback deflection limit
    /// <c>|delta_max_pilot(qbar)| = clamp(H_pilot_max / (qbar * S_c * c_bar_c * |C_h_delta|), 0.08, 1.0)</c>
    /// when hydraulics/boost fail or pilot is <see cref="PilotCondition.Wounded"/> (Spec 0157).
    /// Returns 1.0 when neither fault is active so intact Spec 0023 stiffening stays bit-identical.
    /// </summary>
    public static double ComputePilotBlowbackFactor(
        AircraftDefinition d,
        double qbar,
        int axisGroup,
        bool hydraulicsFailed,
        bool pilotWounded) =>
        ComputePilotBlowbackFactor(d, qbar, axisGroup, hydraulicsFailed, pilotWounded, WoundedForceScale);

    /// <summary>
    /// Overload taking graded wounded <paramref name="pilotForceScale"/> (0.22..0.80) from
    /// <see cref="AirframeDamageState.PilotForceScale"/>.
    /// </summary>
    public static double ComputePilotBlowbackFactor(
        AircraftDefinition d,
        double qbar,
        int axisGroup,
        bool hydraulicsFailed,
        bool pilotWounded,
        double pilotForceScale)
    {
        if (qbar <= 1.0 || (!hydraulicsFailed && !pilotWounded))
        {
            return 1.0;
        }

        double sRef = DeterministicMath.Max(4.0, d.WingAreaM2);
        double cRef = DeterministicMath.Max(0.8, d.MeanChordM);
        double sizeScale = DeterministicMath.Clamp(
            DeterministicMath.Pow((sRef * cRef) / 45.0, 0.65), 0.70, 5.5);

        double sC;
        double cC;
        double absChDelta;
        double hMaxBase;
        if (axisGroup == 0)
        {
            sC = 0.085 * sRef;
            cC = 0.22 * cRef;
            absChDelta = DeterministicMath.Abs(ChDeltaElevator);
            hMaxBase = 4200.0 * sizeScale;
        }
        else if (axisGroup == 1)
        {
            sC = 0.075 * sRef;
            cC = 0.20 * cRef;
            absChDelta = DeterministicMath.Abs(ChDeltaAileron);
            hMaxBase = 3400.0 * sizeScale;
        }
        else
        {
            sC = 0.055 * sRef;
            cC = 0.28 * cRef;
            absChDelta = DeterministicMath.Abs(ChDeltaRudder);
            hMaxBase = 4800.0 * sizeScale;
        }

        double forceScale = 1.0;
        if (pilotWounded)
        {
            forceScale *= DeterministicMath.Clamp(pilotForceScale, 0.20, 1.0);
        }
        if (hydraulicsFailed)
        {
            forceScale *= HydraulicsLossForceScale;
        }

        double hingeDenom = qbar * sC * cC * absChDelta;
        if (hingeDenom <= 1e-6)
        {
            return 1.0;
        }

        return DeterministicMath.Clamp((hMaxBase * forceScale) / hingeDenom, 0.08, 1.0);
    }

    private void ApplyDamageEquipmentControls(ref Controls c, out bool hydraulicsFailed)
    {
        int engCount = _engineModels.Length;
        if (AirframeDamage.IsIntact)
        {
            for (int i = 0; i < engCount && i < AirframeDamageState.MaxEngines; i++)
            {
                _latchedEngineThrottle[i] = _engineThrottleOverride[i] >= 0.0 ? _engineThrottleOverride[i] : c.Throttle;
                _latchedEngineMixture[i] = _engineMixtureOverride[i] >= 0.0 ? _engineMixtureOverride[i] : c.Mixture;
                _latchedEngineRadiator[i] = c.Radiator;
            }
            hydraulicsFailed = false;
            return;
        }

        if (AirframeDamage.IsPilotKilled)
        {
            c = c with
            {
                Elevator = 0.0,
                Aileron = 0.0,
                Rudder = 0.0,
                Throttle = 0.0,
                Fire = false,
                FireRockets = false,
                Release = false,
                Jettison = false,
                BlipSwitch = false,
                Extinguish = false,
                EngineExtinguishMask = 0,
            };
        }

        hydraulicsFailed = AirframeDamage.IsEquipmentFailed(EquipmentFailureFlags.Hydraulics);
        if (hydraulicsFailed)
        {
            SetGearHydraulicsIntegrity(0.0);
        }

        for (int i = 0; i < engCount && i < AirframeDamageState.MaxEngines; i++)
        {
            if (!AirframeDamage.IsEngineControlsStuck(i))
            {
                _latchedEngineThrottle[i] = _engineThrottleOverride[i] >= 0.0 ? _engineThrottleOverride[i] : c.Throttle;
                _latchedEngineMixture[i] = _engineMixtureOverride[i] >= 0.0 ? _engineMixtureOverride[i] : c.Mixture;
                _latchedEngineRadiator[i] = c.Radiator;
            }
        }

        // Legacy compatibility: if a caller sets ControlCables directly without per-axis run damage,
        // sever elevator & rudder runs (while per-axis hits keep unaffected axes independent).
        if (AllowIrreversibleStructuralFailure
            && AirframeDamage.IsEquipmentFailed(EquipmentFailureFlags.ControlCables)
            && !AirframeDamage.HasAnyExplicitControlRunDamage())
        {
            AirframeDamage.SeverControlRun(ControlRunAxis.Elevator, bypassRedundancy: true);
            AirframeDamage.SeverControlRun(ControlRunAxis.Rudder, bypassRedundancy: true);
        }
    }

    private void ResolveEngineStepControls(
        int engineIndex, in Controls c, out double throttle, out double mixture, out double radiator)
    {
        _engineModels[engineIndex].BlipCut = _engineConfigs[engineIndex].IsRotary && c.BlipSwitch;
        if (!AirframeDamage.IsIntact && AirframeDamage.IsEngineControlsStuck(engineIndex))
        {
            throttle = _latchedEngineThrottle[engineIndex];
            mixture = _latchedEngineMixture[engineIndex];
            radiator = _latchedEngineRadiator[engineIndex];
            return;
        }

        throttle = _engineThrottleOverride[engineIndex] >= 0.0 ? _engineThrottleOverride[engineIndex] : c.Throttle;
        mixture = _engineMixtureOverride[engineIndex] >= 0.0 ? _engineMixtureOverride[engineIndex] : c.Mixture;
        radiator = c.Radiator;
    }

    private void ApplyWoundedPilotSlewLimit(
        double dt, ref double elevatorInput, ref double aileronInput, ref double rudderInput)
    {
        if (AirframeDamage.IsIntact || AirframeDamage.Pilot != PilotCondition.Wounded)
        {
            _woundedElevatorSlew = elevatorInput;
            _woundedAileronSlew = aileronInput;
            _woundedRudderSlew = rudderInput;
            return;
        }

        double authority = AirframeDamage.PilotControlAuthorityScale;
        double slewScale = AirframeDamage.PilotControlSlewScale;
        double maxDelta = HealthyControlSlewRatePerSec * slewScale * dt;
        _woundedElevatorSlew = MoveTowardStep(_woundedElevatorSlew, elevatorInput * authority, maxDelta);
        _woundedAileronSlew = MoveTowardStep(_woundedAileronSlew, aileronInput * authority, maxDelta);
        _woundedRudderSlew = MoveTowardStep(_woundedRudderSlew, rudderInput * authority, maxDelta);

        double tremor = AirframeDamage.PilotTremorAmplitude;
        if (tremor > 0.0)
        {
            double phase = AirframeDamage.PilotTremorPhase;
            elevatorInput = DeterministicMath.Clamp(_woundedElevatorSlew + tremor * DeterministicMath.Sin(phase), -1.0, 1.0);
            aileronInput = DeterministicMath.Clamp(_woundedAileronSlew + tremor * DeterministicMath.Cos(phase * 1.3), -1.0, 1.0);
            rudderInput = _woundedRudderSlew;
            return;
        }

        elevatorInput = _woundedElevatorSlew;
        aileronInput = _woundedAileronSlew;
        rudderInput = _woundedRudderSlew;
    }

    private void ApplyDamagedBlowbackCaps(
        AircraftDefinition d,
        double qbar,
        bool hydraulicsFailed,
        ref double elevStiff,
        ref double ailStiff,
        ref double rudStiff)
    {
        if (AirframeDamage.IsIntact)
        {
            return;
        }

        bool wounded = AirframeDamage.Pilot == PilotCondition.Wounded;
        if (!hydraulicsFailed && !wounded)
        {
            return;
        }

        double forceScale = wounded ? AirframeDamage.PilotForceScale : 1.0;
        elevStiff = DeterministicMath.Min(elevStiff, ComputePilotBlowbackFactor(d, qbar, 0, hydraulicsFailed, wounded, forceScale));
        ailStiff = DeterministicMath.Min(ailStiff, ComputePilotBlowbackFactor(d, qbar, 1, hydraulicsFailed, wounded, forceScale));
        rudStiff = DeterministicMath.Min(rudStiff, ComputePilotBlowbackFactor(d, qbar, 2, hydraulicsFailed, wounded, forceScale));
    }

    private void UpdateComputedStickFreeStabilityFactors()
    {
        bool elevLFree = IsSurfaceFreeFloatingEffective(AirframePartId.ElevatorL, ControlRunAxis.Elevator);
        bool elevRFree = IsSurfaceFreeFloatingEffective(AirframePartId.ElevatorR, ControlRunAxis.Elevator);
        if (elevLFree && elevRFree)
        {
            double target = DeterministicMath.Min(AirframeDamage.ElevatorStickFreeFactor, StickFreeElevatorFactor);
            AirframeDamage.ElevatorStickFreeFactor = target;
        }
        else if (elevLFree || elevRFree)
        {
            double halfFree = 0.5 * (1.0 + StickFreeElevatorFactor);
            double target = DeterministicMath.Min(AirframeDamage.ElevatorStickFreeFactor, halfFree);
            AirframeDamage.ElevatorStickFreeFactor = target;
        }

        bool rudFree = IsSurfaceFreeFloatingEffective(AirframePartId.Rudder, ControlRunAxis.Rudder);
        if (rudFree)
        {
            double target = DeterministicMath.Min(AirframeDamage.RudderStickFreeFactor, StickFreeRudderFactor);
            AirframeDamage.RudderStickFreeFactor = target;
        }
    }

    private bool IsSurfaceFreeFloatingEffective(AirframePartId part, ControlRunAxis runAxis)
    {
        if (AirframeDamage.IsDetached(part) || AirframeDamage.IsJammed(part))
        {
            return false;
        }
        return AirframeDamage.IsFreeFloating(part)
            || AirframeDamage.GetControlRunState(runAxis) == ControlLinkageState.Severed;
    }

    private void EvaluateControlSurfacePhysical(
        AirframePartId part,
        ControlRunAxis? runAxis,
        double command,
        double trimTabCommand,
        double alpha,
        double beta,
        double qbar,
        double rollRateRadS,
        double airspeedMs,
        double gDownBody,
        out double aeroDeflection,
        out double physicalDeflection,
        out double extraDragCd)
    {
        if (AirframeDamage.IsDetached(part))
        {
            aeroDeflection = 0.0;
            physicalDeflection = 0.0;
            extraDragCd = 0.0025;
            AirframeDamage.RecordSurfaceDeflection(part, 0.0);
            return;
        }

        double integrity = AirframeDamage.GetIntegrity(part);
        bool runJammed = runAxis is { } raJ && AirframeDamage.GetControlRunState(raJ) == ControlLinkageState.Jammed;
        if (AirframeDamage.IsJammed(part) || runJammed)
        {
            double jamVal = AirframeDamage.IsJammed(part)
                ? AirframeDamage.JammedDeflection(part)
                : AirframeDamage.GetControlRunJammedDeflection(runAxis!.Value);
            double jammed = jamVal * integrity;
            aeroDeflection = jammed;
            physicalDeflection = jammed;
            extraDragCd = 0.0015 * DeterministicMath.Abs(jammed);
            AirframeDamage.RecordSurfaceDeflection(part, jammed);
            return;
        }

        bool runSevered = runAxis is { } raS && AirframeDamage.GetControlRunState(raS) == ControlLinkageState.Severed;
        if (AirframeDamage.IsFreeFloating(part) || runSevered)
        {
            EvaluateStickFreeEquilibrium(
                part, trimTabCommand, alpha, beta, qbar, rollRateRadS, airspeedMs, gDownBody, integrity,
                out aeroDeflection, out physicalDeflection);
            extraDragCd = 0.0012;
            AirframeDamage.RecordSurfaceDeflection(part, physicalDeflection);
            return;
        }

        double cap = AirframeDamage.GetSurfaceRestrictedCap(part);
        if (runAxis is { } raR && AirframeDamage.GetControlRunState(raR) == ControlLinkageState.Restricted)
        {
            cap = DeterministicMath.Min(cap, AirframeDamage.GetControlRunTravelCap(raR));
        }

        bool isFlap = part is AirframePartId.FlapL or AirframePartId.FlapR;
        double bounded = isFlap
            ? DeterministicMath.Clamp(command, 0.0, cap)
            : DeterministicMath.Clamp(command, -cap, cap);
        double defl = bounded * integrity;
        aeroDeflection = defl;
        physicalDeflection = defl;
        extraDragCd = cap < 1.0 ? 0.0004 * (1.0 - cap) : 0.0;
        AirframeDamage.RecordSurfaceDeflection(part, defl);
    }

    /// <summary>
    /// Solves stick-free aerodynamic hinge-moment equilibrium
    /// <c>C_h = C_h0 + C_h_alpha * alpha_local + C_h_delta * delta + C_h_delta_t * delta_tab = 0</c>
    /// blended with low-<c>qbar</c> gravity droop (Spec 0157).
    /// <paramref name="aeroDeflection"/> excludes the linear alpha/beta slope term on elevator/rudder
    /// because <see cref="AirframeDamageState.ElevatorStickFreeFactor"/> /
    /// <see cref="AirframeDamageState.RudderStickFreeFactor"/> already apply it in <c>DamageAero.cs</c>.
    /// </summary>
    private void EvaluateStickFreeEquilibrium(
        AirframePartId part,
        double trimTabCommand,
        double alpha,
        double beta,
        double qbar,
        double rollRateRadS,
        double airspeedMs,
        double gDownBody,
        double integrity,
        out double aeroDeflection,
        out double physicalDeflection)
    {
        double qBlend = qbar > 0.0 ? qbar / (qbar + GravityDroopHalfQPa) : 0.0;

        switch (part)
        {
            case AirframePartId.ElevatorL:
            case AirframePartId.ElevatorR:
            {
                // Downwash factor (1 - dEps/dAlpha ~ 0.55) at horizontal tail.
                double alphaLocal = alpha * 0.55;
                double deltaTabRad = trimTabCommand * DeltaTabMaxElevatorRad;
                double denom = -ChDeltaElevator * DeltaMaxElevatorRad; // positive
                // In Iron Skies (+elevator = TE up = nose up), delta_sim = -delta_aero / delta_max
                // = (Ch0 + Ch_alpha * alpha_local + Ch_delta_t * delta_tab) / (Ch_delta * delta_max).
                double deltaAeroFull = DeterministicMath.Clamp(
                    (Ch0Elevator + ChAlphaElevator * alphaLocal + ChDeltaTabElevator * deltaTabRad)
                    / (ChDeltaElevator * DeltaMaxElevatorRad),
                    -1.0, 1.0);
                double deltaAeroNoAlpha = DeterministicMath.Clamp(
                    (Ch0Elevator + ChDeltaTabElevator * deltaTabRad) / (-denom),
                    -1.0, 1.0);
                double droop = DeterministicMath.Clamp(-0.35 * gDownBody, -0.45, 0.45);
                physicalDeflection = DeterministicMath.Lerp(droop, deltaAeroFull, qBlend) * integrity;
                aeroDeflection = DeterministicMath.Lerp(droop, deltaAeroNoAlpha, qBlend) * integrity;
                return;
            }
            case AirframePartId.Rudder:
            {
                // Positive beta (wind from right) pushes rudder TE left -> nose-left (-rudder in sim).
                double betaLocal = -beta;
                double deltaTabRad = trimTabCommand * DeltaTabMaxRudderRad;
                double deltaAeroFull = DeterministicMath.Clamp(
                    (Ch0Rudder + ChAlphaRudder * betaLocal + ChDeltaTabRudder * deltaTabRad)
                    / (ChDeltaRudder * DeltaMaxRudderRad),
                    -1.0, 1.0);
                double deltaAeroNoBeta = DeterministicMath.Clamp(
                    (Ch0Rudder + ChDeltaTabRudder * deltaTabRad) / (ChDeltaRudder * DeltaMaxRudderRad),
                    -1.0, 1.0);
                // Vertical hinge -> zero gravity droop.
                physicalDeflection = (deltaAeroFull * qBlend) * integrity;
                aeroDeflection = (deltaAeroNoBeta * qBlend) * integrity;
                return;
            }
            case AirframePartId.AileronL:
            case AirframePartId.AileronR:
            {
                bool isLeft = part == AirframePartId.AileronL;
                double yArm = isLeft ? _damageAeroGeom.OuterCentroidYL : _damageAeroGeom.OuterCentroidYR;
                double dAlphaRoll = airspeedMs > MinSpeedForAero
                    ? DeterministicMath.Clamp(rollRateRadS * yArm / airspeedMs, -0.35, 0.35)
                    : 0.0;
                double alphaLocal = isLeft ? alpha - dAlphaRoll : alpha + dAlphaRoll;
                double sideSign = isLeft ? -1.0 : 1.0; // TE-up on L wing rolls left (-), on R wing rolls right (+).
                double deltaTabRad = sideSign * trimTabCommand * DeltaTabMaxAileronRad;
                double teUpNorm = DeterministicMath.Clamp(
                    (Ch0Aileron + ChAlphaAileron * alphaLocal + ChDeltaTabAileron * deltaTabRad)
                    / (ChDeltaAileron * DeltaMaxAileronRad),
                    -1.0, 1.0);
                double droopTeUp = DeterministicMath.Clamp(-0.18 * gDownBody, -0.25, 0.25);
                double simDefl = sideSign * DeterministicMath.Lerp(droopTeUp, teUpNorm, qBlend) * integrity;
                physicalDeflection = simDefl;
                aeroDeflection = simDefl;
                return;
            }
            case AirframePartId.FlapL:
            case AirframePartId.FlapR:
            {
                double qFlap = qbar > 0.0 ? qbar / (qbar + FlapBlowbackHalfQPa) : 0.0;
                double droopFlap = DeterministicMath.Clamp(0.18 * gDownBody, 0.0, 0.25);
                double blown = DeterministicMath.Lerp(droopFlap, 0.0, qFlap) * integrity;
                physicalDeflection = blown;
                aeroDeflection = blown;
                return;
            }
            default:
                aeroDeflection = 0.0;
                physicalDeflection = 0.0;
                return;
        }
    }

    /// <summary>Computes per-side torsional-stiffness-coupled high-speed aileron reversal factor (Spec 0157).</summary>
    private double ComputeAileronReversalFactor(AircraftDefinition d, double easMs, int side)
    {
        if (!StructuralEnvelopeEnabled || d.VneIasMs <= 0.0 || easMs <= 0.0)
        {
            return 1.0;
        }

        double vneEff = d.VneIasMs;
        if (!AirframeDamage.IsIntact)
        {
            AirframePartId inner = side == 0 ? AirframePartId.WingInnerL : AirframePartId.WingInnerR;
            double kGj = StructuralArchetypeCurves.TorsionalStiffnessFactor(
                AirframeDamage.StructuralArchetype, AirframeDamage.GetIntegrity(inner));
            double kT = AirframeDamage.SparThermalStrengthFactor(side);
            vneEff = d.VneIasMs * DeterministicMath.Sqrt(DeterministicMath.Max(0.15, kGj * kT));
        }

        double vneFrac = easMs / vneEff;
        if (vneFrac <= 1.05)
        {
            return 1.0;
        }

        return DeterministicMath.Clamp(1.0 - (vneFrac - 1.05) * 6.0, -0.35, 1.0);
    }

    private static double MoveTowardStep(double current, double target, double maxStep)
    {
        double delta = target - current;
        if (delta > maxStep)
        {
            return current + maxStep;
        }
        if (delta < -maxStep)
        {
            return current - maxStep;
        }
        return target;
    }
}
