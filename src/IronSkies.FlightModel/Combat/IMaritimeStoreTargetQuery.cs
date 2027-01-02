using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Vehicles;

namespace IronSkies.FlightModel.Combat;

/// <summary>
/// Engine-free, zero-allocation maritime target and water-depth query injected into
/// <see cref="StoreSystem"/> for direct 3D bomb/rocket/torpedo hull hits and underwater
/// torpedo running checks (ADR-0075).
/// </summary>
public interface IMaritimeStoreTargetQuery
{
    /// <summary>
    /// Intersects a theatre-local ENU segment against active surface/submerged vessels.
    /// Returns false when no vessel is hit.
    /// </summary>
    bool TryIntersectVesselSegment(
        in Vec3 enuP0,
        in Vec3 enuP1,
        out uint vesselId,
        out MaritimeSegmentHit hit);

    /// <summary>
    /// Samples water surface elevation and depth at theatre-local ENU horizontal metres.
    /// </summary>
    bool TrySampleWaterDepth(
        double eastM,
        double northM,
        out double surfaceElevM,
        out double waterDepthM,
        out bool isWater);
}
