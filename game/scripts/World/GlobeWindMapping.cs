using IronSkies.FlightModel.Math;
using static IronSkies.Game.World.GlobeGeodesy;

namespace IronSkies.Game.World;

/// <summary>
/// Pure-C# deterministic wind and gust frame mapping for round-Earth flight (spec 0021).
/// Transforms meteorological true-E-N-U vectors (clockwise from true north, local
/// ellipsoid up) into <c>GlobeFlight</c>'s per-tick local-level tangent integration
/// frame (<c>Axes</c>), accounting for UTM grid convergence and curved-Earth tangent
/// orientation. Zero Godot dependencies and zero heap allocations.
/// </summary>
internal static class GlobeWindMapping
{
    /// <summary>
    /// Transforms a vector from the true local-level E-N-U tangent frame at
    /// <paramref name="geodetic"/> (<c>X = true east</c>, <c>Y = true north</c>,
    /// <c>Z = ellipsoid up</c>) into <paramref name="localFrame"/>.
    /// </summary>
    internal static Vec3 TrueEnuToFrame(Vec3 trueEnu, Geodetic geodetic, Frame localFrame)
    {
        if (trueEnu == Vec3.Zero)
        {
            return Vec3.Zero;
        }

        Frame trueFrame = Tangent(geodetic, 0.0);
        return localFrame.ToLocalVector(trueFrame.ToEcefVector(trueEnu));
    }

    /// <summary>
    /// Rotates a true-E-N-U vector into UTM grid E-N-U using local grid convergence
    /// <paramref name="convergenceRad"/> (identical to <see cref="TrueEnuToFrame"/> when
    /// <c>localFrame = Tangent(geodetic, convergenceRad)</c>).
    /// </summary>
    internal static Vec3 TrueEnuToGridEnu(Vec3 trueEnu, double convergenceRad)
    {
        if (trueEnu == Vec3.Zero || convergenceRad == 0.0)
        {
            return trueEnu;
        }

        var (sin, cos) = SinCos(convergenceRad);
        return new Vec3(
            trueEnu.X * cos - trueEnu.Y * sin,
            trueEnu.X * sin + trueEnu.Y * cos,
            trueEnu.Z);
    }
}
