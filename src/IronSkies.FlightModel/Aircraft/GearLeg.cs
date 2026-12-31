using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Aircraft;

/// <summary>
/// Structural role of a landing-gear leg (ADR-0072 / Spec 0175).
/// <see cref="Auto"/> preserves pre-WW1 inference from <see cref="GearLeg.Braked"/> bit-identically;
/// explicit <see cref="Main"/>/<see cref="Tail"/>/<see cref="Nose"/> decouples brakeless WW1
/// main wheels and wooden tail skids from braking capability.
/// </summary>
public enum GearLegRole : byte
{
    Auto = 0,
    Main = 1,
    Tail = 2,
    Nose = 3,
}

/// <summary>
/// One landing-gear leg. <see cref="ContactBody"/> is the wheel contact point in body
/// coordinates at full extension (+X forward, +Y right, +Z down, origin at the CoG).
/// The extended wheel's signed depth into the local terrain plane determines
/// compression along the plane's normal.
/// </summary>
public sealed class GearLeg
{
    public required Vec3 ContactBody { get; init; }

    public double SpringNPerMeter { get; init; } = 85_000.0;
    public double DampingNsPerMeter { get; init; } = 8_000.0;
    public double MaxCompressionMeters { get; init; } = 0.30;

    /// <summary>Coulomb coefficient along the wheel's rolling direction.</summary>
    public double RollingFriction { get; init; } = 0.03;

    /// <summary>Coulomb coefficient across the wheel (prevents sideways sliding).</summary>
    public double LateralFriction { get; init; } = 0.90;

    public bool Braked { get; init; } = true;

    /// <summary>Structural role decoupling main-gear classification from wheel brakes (ADR-0072).</summary>
    public GearLegRole Role { get; init; } = GearLegRole.Auto;

    /// <summary>True when this leg is a main load-bearing wheel leg (preserves legacy <see cref="Braked"/> when <see cref="GearLegRole.Auto"/>).</summary>
    public bool IsMainLeg => Role == GearLegRole.Main || (Role == GearLegRole.Auto && Braked);

    /// <summary>True for a non-rolling wooden/steel WW1 tail skid whose sliding friction is preserved across surface materials.</summary>
    public bool IsTailSkid { get; init; }

    /// <summary>Rudder input steers this nose or tail wheel while it is loaded.</summary>
    public bool Steerable { get; init; }

    /// <summary>
    /// Whether this leg retracts with the landing-gear actuator (default <c>true</c>,
    /// matching JSBSim's <c>retractable</c>). A fixed leg (<c>false</c>) carries load
    /// at any gear position.
    /// </summary>
    public bool Retractable { get; init; } = true;

    /// <summary>
    /// Multiplier applied to <see cref="DampingNsPerMeter"/> during oleo extension
    /// (<c>compressionRate &lt; 0</c>), modeling check-valve rebound restriction.
    /// Default 1.0 preserves symmetric legacy behavior.
    /// </summary>
    public double ReboundDampingMultiplier { get; init; } = 1.0;

    /// <summary>
    /// Optional strut vertical limit load factor (multiples of static leg weight).
    /// 0 (default) derives a calibrated limit from the leg's oleo/spring geometry.
    /// </summary>
    public double LimitLoadFactor { get; init; }

    /// <summary>
    /// Optional strut vertical ultimate load factor above which the leg collapses
    /// (multiples of static leg weight). 0 (default) derives 1.5x limit / calibrated ultimate.
    /// </summary>
    public double UltimateLoadFactor { get; init; }

    /// <summary>
    /// Optional maximum lateral side-load factor before strut collapse
    /// (multiples of static leg weight). 0 (default) derives 0.65x ultimate vertical load.
    /// </summary>
    public double MaxSideLoadFactor { get; init; }

    /// <summary>
    /// Optional maximum gear-extended landing speed VLE (m/s) before touchdown overload collapse.
    /// 0 (default) derives VLE from the aircraft's flapped stall speed.
    /// </summary>
    public double MaxLandingSpeedMs { get; init; }

    /// <summary>Swivel and steering mode (Spec 0027 Phase 3; <c>Legacy</c> keeps 0.6 rad rudder steering).</summary>
    public WheelMode WheelMode { get; init; } = WheelMode.Legacy;

    /// <summary>Maximum steering deflection (deg) for <see cref="WheelMode.Steered"/> or <see cref="WheelMode.Lockable"/> (0 defaults to 6°).</summary>
    public double MaxSteerDeg { get; init; }

    /// <summary>Lateral Coulomb resistance while castering freely (default 0.03).</summary>
    public double CasterSwivelFriction { get; init; } = 0.03;

    /// <summary>Optional nonlinear polytropic oleo + orifice shock law (null keeps legacy linear spring-dashpot).</summary>
    public GearOleoSpec? Oleo { get; init; }

    public void Validate(string aircraftId, int index)
    {
        if (ContactBody.Z <= 0.0)
        {
            throw new InvalidOperationException(
                $"{aircraftId}: gear leg {index} contact must be below the CoG (+Z).");
        }

        if (!double.IsFinite(SpringNPerMeter) || SpringNPerMeter <= 0.0
            || !double.IsFinite(DampingNsPerMeter) || DampingNsPerMeter < 0.0
            || !double.IsFinite(MaxCompressionMeters) || MaxCompressionMeters <= 0.0)
        {
            throw new InvalidOperationException($"{aircraftId}: gear leg {index} has invalid spring data.");
        }

        if (!double.IsFinite(ReboundDampingMultiplier)
            || ReboundDampingMultiplier < 0.0
            || ReboundDampingMultiplier > 10.0)
        {
            throw new InvalidOperationException(
                $"{aircraftId}: gear leg {index} reboundDampingMultiplier must be finite and in [0, 10].");
        }

        if (!double.IsFinite(LimitLoadFactor) || LimitLoadFactor < 0.0
            || !double.IsFinite(UltimateLoadFactor) || UltimateLoadFactor < 0.0
            || !double.IsFinite(MaxSideLoadFactor) || MaxSideLoadFactor < 0.0
            || !double.IsFinite(MaxLandingSpeedMs) || MaxLandingSpeedMs < 0.0
            || !double.IsFinite(MaxSteerDeg) || MaxSteerDeg < 0.0 || MaxSteerDeg > 85.0
            || !double.IsFinite(CasterSwivelFriction) || CasterSwivelFriction < 0.0 || CasterSwivelFriction > 1.0)
        {
            throw new InvalidOperationException(
                $"{aircraftId}: gear leg {index} structural load/speed/steer limits must be finite and in valid range.");
        }

        Oleo?.Validate(aircraftId, index);
    }
}
