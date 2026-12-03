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

    public void Validate(string aircraftId, int index)
    {
        if (ContactBody.Z <= 0.0)
        {
            throw new InvalidOperationException(
                $"{aircraftId}: gear leg {index} contact must be below the CoG (+Z).");
        }

        if (SpringNPerMeter <= 0.0 || DampingNsPerMeter < 0.0 || MaxCompressionMeters <= 0.0)
        {
            throw new InvalidOperationException($"{aircraftId}: gear leg {index} has invalid spring data.");
        }
    }
}
