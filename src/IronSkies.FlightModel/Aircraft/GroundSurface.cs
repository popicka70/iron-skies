using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Aircraft;

/// <summary>
/// Terrain height provider used for ground contact. The server and every client must be
/// fed the same surface (same theatre hash) for deterministic gear behaviour.
/// </summary>
public interface IGroundSurface
{
    /// <summary>Height above the theatre datum at an east/north position, in metres.</summary>
    double HeightAt(double eastMeters, double northMeters);
}

/// <summary>
/// Optional conservative upper bound on <see cref="IGroundSurface.HeightAt"/> allowing high-rate
/// projectile integration to skip fine terrain/waterway/airfield queries whenever a projectile is
/// strictly above the maximum possible surface height in its cell (0 B alloc, mathematically exact).
/// </summary>
public interface IGroundSurfaceBounds
{
    /// <summary>
    /// Fast upper bound that is guaranteed <c>&gt;= HeightAt(eastMeters, northMeters)</c>.
    /// Returning <see cref="double.PositiveInfinity"/> falls back to exact <see cref="IGroundSurface.HeightAt"/>.
    /// </summary>
    double UpperBoundHeightAt(double eastMeters, double northMeters);
}

/// <summary>A point and outward unit normal in the physics integration frame.</summary>
public readonly record struct GroundContact(Vec3 Point, Vec3 Normal)
{
    public double DepthAt(Vec3 point) => (Point - point).Dot(Normal);
}

/// <summary>Authoritative curved surface in the current physics frame.</summary>
public interface ICurvedGroundSurface : IGroundSurface
{
    GroundContact ContactAt(Vec3 point);
}

/// <summary>Sea-level flat ground; used by tests and the training scenario.</summary>
public sealed class FlatGround : IGroundSurface
{
    public static readonly FlatGround Instance = new();

    public double HeightAt(double eastMeters, double northMeters) => 0.0;
}
