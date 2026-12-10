using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Aircraft;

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
    }
}
