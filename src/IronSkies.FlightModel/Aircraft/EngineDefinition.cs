using IronSkies.FlightModel.Aero;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Aircraft;

/// <summary>Propeller rotation seen from behind (the pilot's view looking forward).</summary>
public enum EngineRotation
{
    /// <summary>No declared rotation: no propeller torque reaction (the single-engine default).</summary>
    None = 0,

    /// <summary>Clockwise from behind: positive roll rate about body +X.</summary>
    Clockwise = 1,

    /// <summary>Counter-clockwise from behind: negative roll rate about body +X.</summary>
    CounterClockwise = -1,
}

/// <summary>
/// One engine/propeller installation. Values are inherited from the aircraft-level
/// propulsion keys when the aircraft does not declare an <c>engines</c> array; the
/// loader fills every inherited key so the simulator never needs the aircraft fallback.
/// </summary>
public sealed class EngineDefinition
{
    public required string Id { get; init; }

    /// <summary>
    /// Engine type: <c>"piston"</c> (default, the pre-S3 model), <c>"jet"</c> (turbojet,
    /// spec 0011 S3), or <c>"rocket"</c> (liquid-fuel bipropellant rocket, HWK 109-509 class).
    /// </summary>
    public string Type { get; init; } = "piston";

    /// <summary>True when this is a turbojet (selects <see cref="JetEngineModel"/>).</summary>
    public bool IsJet => string.Equals(Type, "jet", StringComparison.OrdinalIgnoreCase);

    /// <summary>True when this is a liquid-fuel rocket engine (selects <see cref="RocketEngineModel"/>).</summary>
    public bool IsRocket => string.Equals(Type, "rocket", StringComparison.OrdinalIgnoreCase);

    /// <summary>True for direct-thrust non-propeller engines (turbojet or rocket).</summary>
    public bool IsDirectThrust => IsJet || IsRocket;

    /// <summary>Engine/propeller position in body axes (+X forward, +Y right, +Z down), metres from the CoG.</summary>
    public Vec3 PositionBody { get; init; }

    /// <summary>Unit thrust direction in body axes. Default +X (forward).</summary>
    public Vec3 ThrustAxisBody { get; init; } = Vec3.UnitX;

    public EngineRotation Rotation { get; init; } = EngineRotation.None;

    /// <summary>Propeller diameter used for windmilling/feather drag. 0 disables the drag term.</summary>
    public double PropellerDiameterM { get; init; }

    /// <summary>
    /// Propeller + spinner moment of inertia about the spin axis (kg·m²). 0 (default)
    /// disables the gyroscopic precession moment. A WW2 fighter prop is ~15–30 kg·m² and
    /// a large four-blade bomber prop ~40–55 kg·m² (spec 0012 data pass).
    /// </summary>
    public double PropellerInertiaKgM2 { get; init; }

    /// <summary>
    /// Reduction gear ratio (propeller shaft RPM / engine crankshaft RPM). Default 1.0
    /// keeps the pre-spec 0023 engine-RPM torque and gyroscopic momentum bit-identical;
    /// real geared WW2 engines use ~0.27–0.65 (spec 0023 phase 1).
    /// </summary>
    public double PropellerGearRatio { get; init; } = 1.0;

    /// <summary>
    /// Dimensionless P-factor multiplier on asymmetric blade-AoA yaw/pitch moments
    /// proportional to thrust, propeller radius, rotation sign, and α/β. Default 0.0
    /// disables P-factor for backward bit-identity (spec 0023 phase 1).
    /// </summary>
    public double PFactorStrength { get; init; }

    /// <summary>
    /// Dimensionless helical slipstream swirl multiplier for centreline engines whose
    /// wake washes the vertical fin. Default 0.0 disables swirl for backward
    /// bit-identity (spec 0023 phase 1).
    /// </summary>
    public double SlipstreamSwirlFactor { get; init; }

    /// <summary>
    /// Fraction of propeller shaft reaction torque recovered aerodynamically by the
    /// airframe (wing roots, fuselage, nacelles, empennage) acting as a stator in the
    /// swirling slipstream, in [0, 0.85]. Default 0.0 keeps legacy 100% raw shaft
    /// reaction torque bit-identical.
    /// </summary>
    public double SlipstreamTorqueRecovery { get; init; }

    public double MaxStaticThrustN { get; init; } = 8000.0;
    public double FuelBurnKgPerSecondAtFullThrottle { get; init; } = 0.05;
    public double PropellerEfficiency { get; init; } = 0.85;

    /// <summary>
    /// Turbojet thrust altitude exponent k in <c>T ∝ σ^k</c> (spec 0011 S3). The
    /// pre-S3 model uses k = 1 (mass flow ∝ density); real single-spool turbojets
    /// measured nearer σ^0.7–0.8, so a data set may override it. Default 1.0 keeps
    /// the original jet behaviour byte-identical.
    /// </summary>
    public double JetThrustAltitudeExponent { get; init; } = 1.0;

    /// <summary>
    /// Optional second altitude-lapse parameter c: the exponent becomes
    /// <c>k + c·(1 − σ)</c>, so the curve is the measured ~σ^0.7 near 6 km but
    /// steepens towards the tropopause (<c>T ∝ σ^(k+c(1−σ))</c>). Default 0 is
    /// the single-exponent model, byte-identical for an absent key.
    /// </summary>
    public double JetThrustAltitudeCurvature { get; init; } = 0.0;

    /// <summary>
    /// Turbojet ram-thrust slope: <c>g(M) = 1 − slope·M</c> (spec 0011 S3). Default
    /// 0.5 is the original first-order estimate, so an absent key is unchanged.
    /// </summary>
    public double JetRamThrustSlope { get; init; } = 0.5;

    /// <summary>Minimum throttled rocket chamber fraction (default 0.09 ~ HWK 109-509 cruise idle).</summary>
    public double RocketMinThrustFraction { get; init; } = 0.09;

    /// <summary>Throttle fraction below which the rocket shuts off cleanly for unpowered gliding.</summary>
    public double RocketCutoffThrottle { get; init; } = 0.04;

    /// <summary>Fractional nozzle thrust rise from sea level to vacuum (default 0.08 = +8%).</summary>
    public double RocketVacuumThrustGain { get; init; } = 0.08;

    /// <summary>Turbopump first-order thrust response time constant in seconds (default 0.5 s).</summary>
    public double RocketLagSeconds { get; init; } = 0.5;

    /// <summary>
    /// Fastest throttle advance (fraction/second) a turbojet accepts below the stall
    /// rpm before it flames out. Default 0.1 is the original S3 handling limit; a
    /// data set raises it for an aircraft whose normal keyboard/HOTAS ramp would
    /// otherwise flame the engine out (a normal player input must not).
    /// </summary>
    public double JetFlameoutThrottleRatePerSec { get; init; } = 0.1;

    /// <summary>
    /// Optional propeller efficiency schedule <c>η(J)</c> over the advance ratio
    /// <c>J = V/(n·D)</c> (constant-speed propeller). When present it replaces the constant
    /// <see cref="PropellerEfficiency"/> in <see cref="Propulsion.EngineModel.ThrustN"/>,
    /// with a smooth blend into the static-thrust cap at low speed. Absent (null) the
    /// constant efficiency is used, byte-identical (spec 0012).
    /// </summary>
    public PropellerEfficiencySchedule? PropellerEfficiencySchedule { get; init; }

    public double IdleRpm { get; init; } = 700.0;
    public double MaxRpm { get; init; } = 3000.0;
    public double RpmLagSeconds { get; init; } = 1.0;
    public double MaxManifoldPressureInHg { get; init; } = 67.0;
    public double BoostLimitSeconds { get; init; } = 300.0;
    public double CoolantMaxC { get; init; } = 135.0;
    public double OilMaxC { get; init; } = 95.0;

    public EnginePowerTable? EnginePower { get; init; }

    /// <summary>
    /// Optional ordered list of supercharger gears (lowest full-throttle height first). When
    /// present the engine's full-throttle power comes from the <see cref="SuperchargerGearbox"/>
    /// (each gear's rated power + full-throttle height + density-ratio decay, with an automatic
    /// change at the crossover) instead of the single <see cref="EnginePower"/> curve. Absent
    /// (null/empty) the single <see cref="EnginePower"/> curve is used, byte-identical.
    /// </summary>
    public SuperchargerGear[]? SuperchargerGears { get; init; }

    /// <summary>
    /// The built <see cref="SuperchargerGearbox"/> when <see cref="SuperchargerGears"/> is set,
    /// else null. Built once and cached; the hot path only reads it.
    /// </summary>
    public SuperchargerGearbox? Gearbox => _gearbox ??= BuildGearbox();

    private SuperchargerGearbox? _gearbox;

    private SuperchargerGearbox? BuildGearbox() =>
        SuperchargerGears is { Length: > 0 } gears ? new SuperchargerGearbox(gears) : null;

    /// <summary>Optional full-throttle take-off shaft power. 0 disables the rating.</summary>
    public double TakeoffPowerW { get; init; }

    /// <summary>Optional take-off RPM override. 0 keeps <see cref="MaxRpm"/>.</summary>
    public double TakeoffRpm { get; init; }

    /// <summary>Optional take-off manifold pressure override in inHg. 0 keeps the normal value.</summary>
    public double TakeoffManifoldPressureInHg { get; init; }

    /// <summary>Altitude in metres below which the take-off rating is available.</summary>
    public double TakeoffAltitudeLimitM { get; init; }

    /// <summary>Accumulated full-throttle seconds for which the take-off rating is available.</summary>
    public double TakeoffTimeLimitS { get; init; }

    /// <summary>
    /// Enables altitude-dependent fuel-air mixture leaning and fuel-flow scaling.
    /// Default <c>false</c> keeps the legacy binary cutoff (<c>mixtureInput &gt; 0.1 ? 1 : 0</c>)
    /// bit-identical.
    /// </summary>
    public bool MixtureLeaningEnabled { get; init; }

    /// <summary>
    /// True for automatic mixture control (Bendix-Stromberg/SU pressure carburetors and
    /// German direct fuel injection) which compensates for air density automatically;
    /// false for manual mixture quadrants that require leaning with altitude.
    /// </summary>
    public bool AutoMixtureControl { get; init; }

    /// <summary>Normalized best-power mixture lever ratio at sea level (default 0.85).</summary>
    public double BestPowerMixture { get; init; } = 0.85;

    /// <summary>Normalized best-economy mixture lever ratio at sea level (default 0.65).</summary>
    public double BestEconomyMixture { get; init; } = 0.65;

    /// <summary>Fuel-air equivalence ratio above which over-rich combustion cuts out (default 2.4).</summary>
    public double RichCutoutRatio { get; init; } = 2.4;

    /// <summary>Fuel-air equivalence ratio below which over-lean combustion cuts out (default 0.45).</summary>
    public double LeanCutoutRatio { get; init; } = 0.45;

    public double RotationSign => Rotation switch
    {
        EngineRotation.Clockwise => 1.0,
        EngineRotation.CounterClockwise => -1.0,
        _ => 0.0,
    };

    public void Validate(string aircraftId, int index)
    {
        if (string.IsNullOrWhiteSpace(Id))
        {
            throw new InvalidOperationException($"{aircraftId}: engine {index} needs an id.");
        }

        if (!PositionBody.IsFinite
            || DeterministicMath.Abs(PositionBody.X) > 30.0
            || DeterministicMath.Abs(PositionBody.Y) > 30.0
            || DeterministicMath.Abs(PositionBody.Z) > 30.0)
        {
            throw new InvalidOperationException(
                $"{aircraftId}: engine '{Id}' positionM must be finite and within ±30 m.");
        }

        if (!ThrustAxisBody.IsFinite || ThrustAxisBody.LengthSquared < 0.5)
        {
            throw new InvalidOperationException(
                $"{aircraftId}: engine '{Id}' thrustAxis must be a non-zero vector.");
        }

        if (MaxStaticThrustN <= 0.0 || PropellerEfficiency <= 0.0
            || PropellerEfficiency > 1.0 || FuelBurnKgPerSecondAtFullThrottle < 0.0)
        {
            throw new InvalidOperationException(
                $"{aircraftId}: engine '{Id}' has invalid power/thrust/fuel values.");
        }

        if (IdleRpm < 0.0 || MaxRpm <= 0.0 || MaxRpm <= IdleRpm || RpmLagSeconds < 0.0
            || MaxManifoldPressureInHg <= 0.0 || BoostLimitSeconds < 0.0
            || CoolantMaxC <= 0.0 || OilMaxC <= 0.0)
        {
            throw new InvalidOperationException(
                $"{aircraftId}: engine '{Id}' has invalid RPM/thermal limits.");
        }

        if (TakeoffPowerW > 0.0)
        {
            if (TakeoffAltitudeLimitM <= 0.0 || TakeoffTimeLimitS <= 0.0)
            {
                throw new InvalidOperationException(
                    $"{aircraftId}: engine '{Id}' takeoffPowerW needs positive "
                    + "takeoffAltitudeLimitM and takeoffTimeLimitS.");
            }

            if (TakeoffRpm < 0.0 || TakeoffManifoldPressureInHg < 0.0)
            {
                throw new InvalidOperationException(
                    $"{aircraftId}: engine '{Id}' has negative take-off RPM/manifold data.");
            }
        }
        else if (TakeoffRpm > 0.0 || TakeoffManifoldPressureInHg > 0.0
            || TakeoffAltitudeLimitM > 0.0 || TakeoffTimeLimitS > 0.0)
        {
            throw new InvalidOperationException(
                $"{aircraftId}: engine '{Id}' take-off options require takeoffPowerW.");
        }

        if (PropellerDiameterM < 0.0 || PropellerDiameterM > 10.0)
        {
            throw new InvalidOperationException(
                $"{aircraftId}: engine '{Id}' propellerDiameterM must be 0…10 m.");
        }

        if (PropellerInertiaKgM2 < 0.0 || PropellerInertiaKgM2 > 100.0)
        {
            throw new InvalidOperationException(
                $"{aircraftId}: engine '{Id}' propellerInertiaKgM2 must be 0…100.");
        }

        if (!double.IsFinite(PropellerGearRatio)
            || PropellerGearRatio <= 0.0 || PropellerGearRatio > 2.0)
        {
            throw new InvalidOperationException(
                $"{aircraftId}: engine '{Id}' propellerGearRatio must be finite and in (0, 2].");
        }

        if (!double.IsFinite(PFactorStrength) || PFactorStrength < 0.0 || PFactorStrength > 5.0)
        {
            throw new InvalidOperationException(
                $"{aircraftId}: engine '{Id}' pFactorStrength must be finite and in [0, 5].");
        }

        if (!double.IsFinite(SlipstreamSwirlFactor)
            || SlipstreamSwirlFactor < 0.0 || SlipstreamSwirlFactor > 5.0)
        {
            throw new InvalidOperationException(
                $"{aircraftId}: engine '{Id}' slipstreamSwirlFactor must be finite and in [0, 5].");
        }

        if (!double.IsFinite(SlipstreamTorqueRecovery)
            || SlipstreamTorqueRecovery < 0.0 || SlipstreamTorqueRecovery > 0.85)
        {
            throw new InvalidOperationException(
                $"{aircraftId}: engine '{Id}' slipstreamTorqueRecovery must be finite and in [0, 0.85].");
        }

        if (!string.Equals(Type, "piston", StringComparison.OrdinalIgnoreCase)
            && !string.Equals(Type, "jet", StringComparison.OrdinalIgnoreCase)
            && !string.Equals(Type, "rocket", StringComparison.OrdinalIgnoreCase))
        {
            throw new InvalidOperationException(
                $"{aircraftId}: engine '{Id}' type must be 'piston', 'jet', or 'rocket'.");
        }

        if (!double.IsFinite(RocketMinThrustFraction) || RocketMinThrustFraction < 0.0 || RocketMinThrustFraction > 1.0
            || !double.IsFinite(RocketCutoffThrottle) || RocketCutoffThrottle < 0.0 || RocketCutoffThrottle >= 0.5
            || !double.IsFinite(RocketVacuumThrustGain) || RocketVacuumThrustGain < 0.0 || RocketVacuumThrustGain > 0.5
            || !double.IsFinite(RocketLagSeconds) || RocketLagSeconds < 0.0 || RocketLagSeconds > 10.0)
        {
            throw new InvalidOperationException(
                $"{aircraftId}: engine '{Id}' has invalid rocket propulsion parameters.");
        }

        if (JetThrustAltitudeExponent <= 0.0 || JetThrustAltitudeExponent > 2.0
            || JetThrustAltitudeCurvature < 0.0 || JetThrustAltitudeCurvature > 2.0
            || JetRamThrustSlope < 0.0 || JetRamThrustSlope > 1.0
            || JetFlameoutThrottleRatePerSec < 0.0)
        {
            throw new InvalidOperationException(
                $"{aircraftId}: engine '{Id}' has invalid jet thrust-lapse/ram/flame-out data.");
        }

        if (SuperchargerGears is { Length: > 0 } gears)
        {
            for (int i = 0; i < gears.Length; i++)
            {
                SuperchargerGear gear = gears[i];
                bool hasTable = gear.PowerTable is not null;
                if ((!hasTable && (!double.IsFinite(gear.RatedPowerW) || gear.RatedPowerW <= 0.0))
                    || !double.IsFinite(gear.FullThrottleHeightM) || gear.FullThrottleHeightM < 0.0
                    || !double.IsFinite(gear.DecayExponent) || gear.DecayExponent <= 0.0 || gear.DecayExponent > 5.0
                    || !double.IsFinite(gear.ChangeoverAltitudeM) || gear.ChangeoverAltitudeM < 0.0
                    || (i > 0 && gear.FullThrottleHeightM < gears[i - 1].FullThrottleHeightM))
                {
                    throw new InvalidOperationException(
                        $"{aircraftId}: engine '{Id}' supercharger gear {i} has invalid "
                        + "ratedPowerW/fullThrottleHeightM/decayExponent/changeoverAltitudeM.");
                }
            }
        }

        if (!double.IsFinite(BestPowerMixture) || BestPowerMixture <= 0.0 || BestPowerMixture > 1.0
            || !double.IsFinite(BestEconomyMixture) || BestEconomyMixture <= 0.0 || BestEconomyMixture > BestPowerMixture
            || !double.IsFinite(RichCutoutRatio) || RichCutoutRatio <= 1.25 || RichCutoutRatio > 10.0
            || !double.IsFinite(LeanCutoutRatio) || LeanCutoutRatio <= 0.0 || LeanCutoutRatio >= 0.90
            || LeanCutoutRatio >= RichCutoutRatio)
        {
            throw new InvalidOperationException(
                $"{aircraftId}: engine '{Id}' has invalid mixture leaning bounds.");
        }
    }
}
