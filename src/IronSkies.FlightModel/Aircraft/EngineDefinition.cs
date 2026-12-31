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
/// Explicit engine cooling &amp; propulsion class (ADR-0012 addendum, ADR-0068, Spec 0158).
/// Replaces the legacy <c>CoolantMaxC &gt;= 180</c> heuristic that misclassified 10/47 fleet aircraft.
/// </summary>
public enum CoolingType : byte
{
    /// <summary>Liquid-cooled inline/V/H engine with pressurized 70/30 water-glycol loop (<c>"liquid"</c>).</summary>
    Liquid = 0,

    /// <summary>Air-cooled radial piston engine with zero liquid coolant loop (<c>"air"</c>).</summary>
    AirRadial = 1,

    /// <summary>Axial-flow turbojet such as Jumo 004B (<c>"jet"</c>).</summary>
    AxialJet = 2,

    /// <summary>Liquid-bipropellant rocket motor such as HWK 109-509A-2 (<c>"rocket"</c>).</summary>
    Rocket = 3,
}

/// <summary>
/// Propeller pitch-governor architecture governing oil-pressure loss and electrical failure response (Spec 0158).
/// </summary>
public enum PropGovernorType : byte
{
    /// <summary>Counterweight hydraulic CSU: oil loss drives blades to full coarse (safe RPM drop).</summary>
    CounterweightHydraulic = 0,

    /// <summary>Double-acting Hydromatic: oil loss drifts blades fine (overspeed runaway) until electric feather.</summary>
    HydromaticDoubleActing = 1,

    /// <summary>Electric VDM or Curtiss Electric: immune to oil loss; electrical loss locks blade angle.</summary>
    ElectricVdmOrCurtiss = 2,

    /// <summary>Fixed-pitch wooden/metal propeller: unaffected by oil or electrical failure.</summary>
    FixedPitch = 3,

    /// <summary>Non-propeller direct thrust (turbojet or rocket).</summary>
    None = 4,
}

/// <summary>Primary fuel chemistry governing orifice density and flammability (Spec 0158 / Spec 0159).</summary>
public enum FuelType : byte
{
    /// <summary>100/130 aviation gasoline (<c>rho = 720 kg/m³</c>, <c>"avgas100"</c>).</summary>
    Avgas100 = 0,

    /// <summary>J2 diesel/kerosene turbojet fuel (<c>rho = 815 kg/m³</c>, <c>"j2_kerosene"</c>).</summary>
    J2Kerosene = 1,

    /// <summary>Hypergolic T-Stoff / C-Stoff rocket propellants (<c>"hypergolic_rocket"</c>).</summary>
    HypergolicRocket = 2,
}

/// <summary>Liquid-cooling loop breach location governing depressurization and survival timeline (Spec 0158).</summary>
public enum CoolantBreachType : byte
{
    None = 0,
    Radiator = 1,
    Header = 2,
    Jacket = 3,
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

    /// <summary>
    /// True for WW1 air-cooled rotary engines (Le Rhône, Oberursel, Clerget, Bentley) whose entire
    /// crankcase and cylinders spin with the propeller, enabling momentary blip-switch ignition cuts
    /// with instant windmilling refire and total-loss castor-oil consumption (ADR-0072).
    /// </summary>
    public bool IsRotary { get; init; }

    private readonly CoolingType? _coolingType;
    private readonly PropGovernorType? _propGovernorType;
    private readonly int? _cylinderCount;
    private readonly FuelType? _fuelType;

    /// <summary>
    /// Explicit cooling/propulsion class (Spec 0158). Defaults cleanly from <see cref="Type"/>
    /// when omitted on synthetic fixtures so legacy callers stay backward-compatible.
    /// </summary>
    public CoolingType CoolingType
    {
        get => _coolingType ?? (IsJet ? CoolingType.AxialJet : IsRocket ? CoolingType.Rocket : CoolingType.Liquid);
        init => _coolingType = value;
    }

    /// <summary>True when <see cref="CoolingType"/> was explicitly supplied.</summary>
    public bool HasExplicitCoolingType => _coolingType.HasValue;

    /// <summary>Propeller governor failure class (Spec 0158).</summary>
    public PropGovernorType PropGovernorType
    {
        get => _propGovernorType ?? (IsDirectThrust ? PropGovernorType.None : PropGovernorType.CounterweightHydraulic);
        init => _propGovernorType = value;
    }

    /// <summary>True when <see cref="PropGovernorType"/> was explicitly supplied.</summary>
    public bool HasExplicitPropGovernorType => _propGovernorType.HasValue;

    /// <summary>
    /// Pressurized glycol relief-cap gauge pressure in kPa (e.g. Merlin 175-205 kPa, DB 605 85-110 kPa;
    /// 0 for non-liquid engines). Liquid engines with 0 default to 135 kPa via <see cref="EffectiveCoolantCapPressureKpa"/>.
    /// </summary>
    public double CoolantCapPressureKpa { get; init; }

    /// <summary>Effective relief-cap gauge pressure (kPa) used for pressurized glycol boiling calculations.</summary>
    public double EffectiveCoolantCapPressureKpa =>
        CoolingType == CoolingType.Liquid
            ? (CoolantCapPressureKpa > 0.0 ? CoolantCapPressureKpa : 135.0)
            : 0.0;

    /// <summary>Cylinder count for piston engines (0 for jets/rockets).</summary>
    public int CylinderCount
    {
        get => _cylinderCount ?? (IsDirectThrust ? 0 : 12);
        init => _cylinderCount = value;
    }

    /// <summary>Effective piston cylinder count (guaranteed positive for piston engines).</summary>
    public int EffectiveCylinderCount => CoolingType switch
    {
        CoolingType.AirRadial => CylinderCount > 0 ? CylinderCount : 14,
        CoolingType.Liquid => CylinderCount > 0 ? CylinderCount : 12,
        _ => 0,
    };

    /// <summary>Fuel chemistry governing orifice leak density and flammability (Spec 0158 / Spec 0159).</summary>
    public FuelType FuelType
    {
        get => _fuelType ?? (IsJet ? FuelType.J2Kerosene : IsRocket ? FuelType.HypergolicRocket : FuelType.Avgas100);
        init => _fuelType = value;
    }

    /// <summary>True when this engine sits in the nose ahead of the windscreen and sprays oil onto the canopy on oil leaks.</summary>
    public bool TractorNoseEngine { get; init; }

    public static CoolingType ParseCoolingType(string value, string field) =>
        value.Trim().ToLowerInvariant() switch
        {
            "liquid" => CoolingType.Liquid,
            "air" or "air_radial" or "airradial" => CoolingType.AirRadial,
            "jet" or "axial_jet" or "axialjet" => CoolingType.AxialJet,
            "rocket" => CoolingType.Rocket,
            _ => throw new InvalidDataException(
                $"{field} must be 'liquid', 'air', 'jet', or 'rocket' (got '{value}')."),
        };

    public static PropGovernorType ParsePropGovernorType(string value, string field) =>
        value.Trim().ToLowerInvariant() switch
        {
            "counterweight_hydraulic" or "counterweighthydraulic" => PropGovernorType.CounterweightHydraulic,
            "hydromatic_double_acting" or "hydromaticdoubleacting" => PropGovernorType.HydromaticDoubleActing,
            "electric" or "electric_vdm_or_curtiss" or "electricvdmorcurtiss" => PropGovernorType.ElectricVdmOrCurtiss,
            "fixed" or "fixed_pitch" or "fixedpitch" => PropGovernorType.FixedPitch,
            "none" => PropGovernorType.None,
            _ => throw new InvalidDataException(
                $"{field} must be 'counterweight_hydraulic', 'hydromatic_double_acting', 'electric', 'fixed', or 'none' (got '{value}')."),
        };

    public static FuelType ParseFuelType(string value, string field) =>
        value.Trim().ToLowerInvariant() switch
        {
            "avgas100" => FuelType.Avgas100,
            "j2_kerosene" or "j2kerosene" => FuelType.J2Kerosene,
            "hypergolic_rocket" or "hypergolicrocket" => FuelType.HypergolicRocket,
            _ => throw new InvalidDataException(
                $"{field} must be 'avgas100', 'j2_kerosene', or 'hypergolic_rocket' (got '{value}')."),
        };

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

        if (!double.IsFinite(CoolantCapPressureKpa) || CoolantCapPressureKpa < 0.0 || CoolantCapPressureKpa > 400.0)
        {
            throw new InvalidOperationException(
                $"{aircraftId}: engine '{Id}' coolantCapPressureKpa must be finite and in [0, 400].");
        }

        if (CylinderCount < 0 || CylinderCount > 36)
        {
            throw new InvalidOperationException(
                $"{aircraftId}: engine '{Id}' cylinderCount must be in [0, 36].");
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
