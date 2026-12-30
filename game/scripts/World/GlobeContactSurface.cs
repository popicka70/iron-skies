using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;
using static IronSkies.Game.World.GlobeGeodesy;

namespace IronSkies.Game.World;

/// <summary>One-metre source patches with shared ECEF corners, independent of mesh LOD.</summary>
internal sealed class GlobeContactSurface(double easting, double northing, IGroundSurface ground, GlobeDatum datum)
{
    // The last patch of every cell of a 16 m x 16 m square: all wheels and hull points of an aircraft
    // on the ground. A patch depends only on its cell, so dropping one never changes a result. Every
    // aircraft has a surface of its own and reads new cells for as long as it flies: a growing cache
    // cost half a megabyte for each.
    private const int CacheSide = 16;
    private const double MaxGeoidUndulationMarginMeters = 120.0;
    private readonly Slot[] _slots = new Slot[CacheSide * CacheSide];
    private readonly IAltitudeAwareGroundSurface? _altitudeAware = ground as IAltitudeAwareGroundSurface;
    private readonly IGeodeticHeightBounds? _geodeticBounds = ground as IGeodeticHeightBounds;
    private readonly bool _isFlatGround = ReferenceEquals(ground, FlatGround.Instance) || ground is FlatGround;

    internal double ComputeLocalEllipsoidalUpperBound(Geodetic anchor, out double safeRadiusMeters)
    {
        if (_isFlatGround)
        {
            safeRadiusMeters = 50_000.0;
            return MaxGeoidUndulationMarginMeters + 30.0;
        }

        if (_geodeticBounds is not null)
        {
            double mslUpper = _geodeticBounds.ComputeLocalMslUpperBound(
                anchor.Latitude, anchor.Longitude, out safeRadiusMeters);
            return double.IsFinite(mslUpper) ? mslUpper + MaxGeoidUndulationMarginMeters : double.PositiveInfinity;
        }

        safeRadiusMeters = 0.0;
        return double.PositiveInfinity;
    }

    private struct Slot
    {
        internal int East, North;
        internal bool Filled;
        internal Patch Patch;
    }

    private readonly record struct Patch(Vec3 SouthWest, Vec3 SouthEast, Vec3 NorthWest, Vec3 NorthEast)
    {
        internal GroundContact At(double u, double v)
        {
            Vec3 south = SouthEast - SouthWest, north = NorthEast - NorthWest;
            Vec3 west = NorthWest - SouthWest, east = NorthEast - SouthEast;
            Vec3 point = SouthWest + west * v + (south + (north - south) * v) * u;
            Vec3 normal = Vec3.Cross(south + (north - south) * v, west + (east - west) * u);
            return new(point, normal.NormalizedOrZero());
        }
    }

    internal GroundContact AtGrid(double east, double north)
    {
        int x = (int)DeterministicMath.Floor(east), y = (int)DeterministicMath.Floor(north);
        ref Slot slot = ref _slots[(y & (CacheSide - 1)) * CacheSide + (x & (CacheSide - 1))];
        if (!slot.Filled || slot.East != x || slot.North != y)
        {
            slot.Patch = new Patch(Node(x, y), Node(x + 1, y), Node(x, y + 1), Node(x + 1, y + 1));
            (slot.East, slot.North, slot.Filled) = (x, y, true);
        }
        return slot.Patch.At(east - x, north - y);
    }

    internal GroundContact AtEcef(Vec3 wheel)
    {
        Geodetic geo = FromEcef(wheel);
        Utm p = Project(geo);
        double east = p.East - easting;
        double north = p.North - northing;
        if (_altitudeAware is not null)
        {
            double altMsl = datum.OrthometricHeight(geo);
            if (_altitudeAware.TryGetCoarseHeightIfAboveThreshold(east, north, altMsl, out double coarseHeight))
            {
                Vec3 point = ToEcef(datum.ToEllipsoidal(Unproject(p.East, p.North, coarseHeight)));
                var (sLat, cLat) = SinCos(geo.Latitude);
                var (sLon, cLon) = SinCos(geo.Longitude);
                return new GroundContact(point, new Vec3(cLat * cLon, cLat * sLon, sLat));
            }
        }

        return AtGrid(east, north);
    }

    /// <summary>
    /// Fast ground-contact test for projectiles and stores: when <see cref="_altitudeAware"/>
    /// confirms <paramref name="world"/> is strictly above the coarse-detail AGL threshold, returns
    /// <see langword="false"/> immediately without running inverse UTM unprojection or ECEF rebuilds.
    /// Ground hits are 100% bit-identical to <see cref="AtEcef"/>.
    /// </summary>
    internal bool TryGroundContact(Vec3 world, out Vec3 contact)
    {
        Geodetic geo = FromEcef(world);
        Utm p = Project(geo);
        double east = p.East - easting;
        double north = p.North - northing;
        if (_altitudeAware is not null)
        {
            double altMsl = datum.OrthometricHeight(geo);
            if (_altitudeAware.TryGetCoarseHeightIfAboveThreshold(east, north, altMsl, out _))
            {
                contact = default;
                return false;
            }
        }

        GroundContact surface = AtGrid(east, north);
        contact = surface.Point;
        return surface.DepthAt(world) >= 0;
    }

    internal void EcefToGridHorizontal(Vec3 ecef, out double east, out double north)
    {
        Utm p = Project(FromEcef(ecef));
        east = p.East - easting;
        north = p.North - northing;
    }

    private Vec3 Node(int east, int north) => ToEcef(datum.ToEllipsoidal(
        Unproject(easting + east, northing + north, ground.HeightAt(east, north))));
}
