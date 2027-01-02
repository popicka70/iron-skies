using System;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;
using static IronSkies.Game.World.GlobeGeodesy;

namespace IronSkies.Game.World;

/// <summary>One-metre source patches with shared ECEF corners, independent of mesh LOD.</summary>
internal sealed class GlobeContactSurface
{
    // The last patch of every cell of a 16 m x 16 m square: all wheels and hull points of an aircraft
    // on the ground. A patch depends only on its cell, so dropping one never changes a result. Every
    // aircraft has a surface of its own and reads new cells for as long as it flies: a growing cache
    // cost half a megabyte for each.
    private const int CacheSide = 16;
    private const double MaxGeoidUndulationMarginMeters = 120.0;
    private const double AirborneSingleSampleMarginMeters = 80.0;
    private const double UniversalLocalAnchorRecenterMeters = 100_000.0;
    private readonly double _easting;
    private readonly double _northing;
    private readonly IGroundSurface _ground;
    private readonly GlobeDatum _datum;
    private readonly GlobeCoordinateMode _mode;
    private readonly Func<double, double, double>? _universalLatLonHeightAt;
    private readonly Func<GlobeTangentAnchor>? _anchorProvider;
    private GlobeTangentAnchor _localPatchAnchor;
    private bool _hasLocalPatchAnchor;
    private readonly Slot[] _slots = new Slot[CacheSide * CacheSide];
    private readonly NodeSlot[] _nodeSlots = new NodeSlot[CacheSide * CacheSide];
    private readonly IAltitudeAwareGroundSurface? _altitudeAware;
    private readonly IGeodeticHeightBounds? _geodeticBounds;
    private readonly bool _isFlatGround;

    internal GlobeContactSurface(double easting, double northing, IGroundSurface ground, GlobeDatum datum)
    {
        _easting = easting;
        _northing = northing;
        _ground = ground;
        _datum = datum;
        _mode = GlobeCoordinateMode.RegionalUtm;
        _altitudeAware = ground as IAltitudeAwareGroundSurface;
        _geodeticBounds = ground as IGeodeticHeightBounds;
        _isFlatGround = ReferenceEquals(ground, FlatGround.Instance) || ground is FlatGround;
    }

    internal GlobeContactSurface(
        Func<double, double, double>? universalLatLonHeightAt,
        IGeodeticHeightBounds? geodeticBounds,
        IGroundSurface ground,
        GlobeDatum datum,
        Func<GlobeTangentAnchor>? anchorProvider = null)
    {
        _easting = 0.0;
        _northing = 0.0;
        _ground = ground;
        _datum = datum;
        _mode = GlobeCoordinateMode.UniversalTangent;
        _universalLatLonHeightAt = universalLatLonHeightAt;
        _anchorProvider = anchorProvider;
        _altitudeAware = null;
        _geodeticBounds = geodeticBounds;
        _isFlatGround = universalLatLonHeightAt is null && (ReferenceEquals(ground, FlatGround.Instance) || ground is FlatGround);
    }

    private struct NodeSlot
    {
        internal int East, North;
        internal bool HasHeight;
        internal bool HasPoint;
        internal Vec3 Point;
        internal double Height;
    }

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

    private double SampleUniversalMsl(double latDeg, double lonDeg)
    {
        if (_universalLatLonHeightAt is not null)
        {
            return _universalLatLonHeightAt(latDeg, lonDeg);
        }

        if (_isFlatGround)
        {
            return 0.0;
        }

        return _ground.HeightAt(0.0, 0.0);
    }

    private void EnsureUniversalPatchAnchor(double latRad, double lonRad, out double x, out double y)
    {
        if (_hasLocalPatchAnchor
            && _localPatchAnchor.TryProjectGeodetic(latRad, lonRad, out x, out y)
            && Math.Abs(x) < UniversalLocalAnchorRecenterMeters
            && Math.Abs(y) < UniversalLocalAnchorRecenterMeters)
        {
            return;
        }

        _localPatchAnchor = GlobeTangentAnchor.FromGeodetic(latRad, lonRad);
        _hasLocalPatchAnchor = true;
        Array.Clear(_slots, 0, _slots.Length);
        Array.Clear(_nodeSlots, 0, _nodeSlots.Length);
        _localPatchAnchor.TryProjectGeodetic(latRad, lonRad, out x, out y);
    }

    private double UniversalNodeHeight(int ix, int iy)
    {
        ref NodeSlot slot = ref _nodeSlots[(iy & (CacheSide - 1)) * CacheSide + (ix & (CacheSide - 1))];
        if (!slot.HasHeight || slot.East != ix || slot.North != iy)
        {
            _localPatchAnchor.TryUnproject(ix, iy, out _, out double latRad, out double lonRad);
            slot.Height = SampleUniversalMsl(latRad * GlobeTangentAnchor.RadToDeg, lonRad * GlobeTangentAnchor.RadToDeg);
            slot.East = ix;
            slot.North = iy;
            slot.HasHeight = true;
            slot.HasPoint = false;
        }
        return slot.Height;
    }

    private Vec3 UniversalNode(int ix, int iy)
    {
        ref NodeSlot slot = ref _nodeSlots[(iy & (CacheSide - 1)) * CacheSide + (ix & (CacheSide - 1))];
        if (!slot.HasHeight || slot.East != ix || slot.North != iy)
        {
            _localPatchAnchor.TryUnproject(ix, iy, out _, out double latRad, out double lonRad);
            slot.Height = SampleUniversalMsl(latRad * GlobeTangentAnchor.RadToDeg, lonRad * GlobeTangentAnchor.RadToDeg);
            slot.East = ix;
            slot.North = iy;
            slot.HasHeight = true;
            slot.HasPoint = false;
        }
        if (!slot.HasPoint)
        {
            _localPatchAnchor.TryUnproject(ix, iy, out _, out double latRad, out double lonRad);
            double ellipH = slot.Height + _datum.Undulation(latRad, lonRad);
            slot.Point = GlobeTangentAnchor.ToEcef(latRad, lonRad, ellipH);
            slot.HasPoint = true;
        }
        return slot.Point;
    }

    private GroundContact AtEcefUniversal(Vec3 wheel, out double clearanceMeters)
    {
        GlobeTangentAnchor.FromEcefGeodetic(wheel, out double latRad, out double lonRad, out double ellipH);
        double altMsl = ellipH - _datum.Undulation(latRad, lonRad);
        EnsureUniversalPatchAnchor(latRad, lonRad, out double east, out double north);

        int x = (int)DeterministicMath.Floor(east), y = (int)DeterministicMath.Floor(north);
        ref Slot patchSlot = ref _slots[(y & (CacheSide - 1)) * CacheSide + (x & (CacheSide - 1))];
        if (patchSlot.Filled && patchSlot.East == x && patchSlot.North == y)
        {
            clearanceMeters = altMsl - UniversalNodeHeight(x, y);
            return patchSlot.Patch.At(east - x, north - y);
        }

        double hSw = UniversalNodeHeight(x, y);
        clearanceMeters = altMsl - hSw;
        if (double.IsFinite(altMsl) && double.IsFinite(hSw) && clearanceMeters > AirborneSingleSampleMarginMeters)
        {
            GlobeTangentAnchor.TrueEnuFrame(
                latRad, lonRad, hSw + _datum.Undulation(latRad, lonRad),
                out Vec3 approxPoint, out _, out _, out Vec3 normal, out _);
            return new GroundContact(approxPoint, normal);
        }

        patchSlot.Patch = new Patch(
            UniversalNode(x, y), UniversalNode(x + 1, y), UniversalNode(x, y + 1), UniversalNode(x + 1, y + 1));
        (patchSlot.East, patchSlot.North, patchSlot.Filled) = (x, y, true);
        return patchSlot.Patch.At(east - x, north - y);
    }

    private double NodeHeight(int east, int north)
    {
        ref NodeSlot slot = ref _nodeSlots[(north & (CacheSide - 1)) * CacheSide + (east & (CacheSide - 1))];
        if (!slot.HasHeight || slot.East != east || slot.North != north)
        {
            slot.Height = _ground.HeightAt(east, north);
            slot.East = east;
            slot.North = north;
            slot.HasHeight = true;
            slot.HasPoint = false;
        }
        return slot.Height;
    }

    private Vec3 Node(int east, int north)
    {
        ref NodeSlot slot = ref _nodeSlots[(north & (CacheSide - 1)) * CacheSide + (east & (CacheSide - 1))];
        if (!slot.HasHeight || slot.East != east || slot.North != north)
        {
            slot.Height = _ground.HeightAt(east, north);
            slot.East = east;
            slot.North = north;
            slot.HasHeight = true;
            slot.HasPoint = false;
        }
        if (!slot.HasPoint)
        {
            slot.Point = ToEcef(_datum.ToEllipsoidal(Unproject(_easting + east, _northing + north, slot.Height)));
            slot.HasPoint = true;
        }
        return slot.Point;
    }

    internal GroundContact AtGrid(double east, double north)
    {
        if (_mode == GlobeCoordinateMode.UniversalTangent)
        {
            GlobeTangentAnchor anchor = _anchorProvider?.Invoke() ?? _localPatchAnchor;
            if (!anchor.TryUnproject(east, north, out _, out double latRad, out double lonRad))
            {
                return AtEcefUniversal(anchor.Origin, out _);
            }
            double hMsl = SampleUniversalMsl(latRad * GlobeTangentAnchor.RadToDeg, lonRad * GlobeTangentAnchor.RadToDeg);
            Vec3 ecef = GlobeTangentAnchor.ToEcef(latRad, lonRad, hMsl + _datum.Undulation(latRad, lonRad));
            return AtEcefUniversal(ecef, out _);
        }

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
        if (_mode == GlobeCoordinateMode.UniversalTangent)
        {
            return AtEcefUniversal(wheel, out _);
        }

        Geodetic geo = FromEcef(wheel);
        Utm p = Project(geo);
        return AtPrecomputed(geo, p.East - _easting, p.North - _northing, _datum.OrthometricHeight(geo), out _);
    }

    internal GroundContact AtPrecomputed(
        Geodetic geo, double east, double north, double altMsl, out double clearanceMeters)
    {
        if (_mode == GlobeCoordinateMode.UniversalTangent)
        {
            Vec3 wheel = GlobeTangentAnchor.ToEcef(geo.Latitude, geo.Longitude, geo.Height);
            return AtEcefUniversal(wheel, out clearanceMeters);
        }

        if (_altitudeAware is not null)
        {
            if (_altitudeAware.TryGetCoarseHeightIfAboveThreshold(east, north, altMsl, out double coarseHeight))
            {
                clearanceMeters = altMsl - coarseHeight;
                Vec3 point = ToEcef(_datum.ToEllipsoidal(geo with { Height = coarseHeight }));
                var (sLat, cLat) = SinCos(geo.Latitude);
                var (sLon, cLon) = SinCos(geo.Longitude);
                return new GroundContact(point, new Vec3(cLat * cLon, cLat * sLon, sLat));
            }
        }

        // Reuse the corner height cache so airborne points safely above ground (> 80 m AGL, above
        // canopy/gear/ground-effect reach) skip Unproject, ToEcef corners, and 4-corner patch builds.
        int x = (int)DeterministicMath.Floor(east), y = (int)DeterministicMath.Floor(north);
        ref Slot patchSlot = ref _slots[(y & (CacheSide - 1)) * CacheSide + (x & (CacheSide - 1))];
        if (patchSlot.Filled && patchSlot.East == x && patchSlot.North == y)
        {
            double hCached = NodeHeight(x, y);
            clearanceMeters = altMsl - hCached;
            return patchSlot.Patch.At(east - x, north - y);
        }

        double hSw = NodeHeight(x, y);
        clearanceMeters = altMsl - hSw;
        if (double.IsFinite(altMsl) && double.IsFinite(hSw) && clearanceMeters > AirborneSingleSampleMarginMeters)
        {
            var (sLat, cLat) = SinCos(geo.Latitude);
            var (sLon, cLon) = SinCos(geo.Longitude);
            Vec3 normal = new(cLat * cLon, cLat * sLon, sLat);
            Vec3 approxPoint = ToEcef(_datum.ToEllipsoidal(geo with { Height = hSw }));
            return new GroundContact(approxPoint, normal);
        }

        patchSlot.Patch = new Patch(Node(x, y), Node(x + 1, y), Node(x, y + 1), Node(x + 1, y + 1));
        (patchSlot.East, patchSlot.North, patchSlot.Filled) = (x, y, true);
        return patchSlot.Patch.At(east - x, north - y);
    }

    /// <summary>
    /// Fast ground-contact test for projectiles and stores: when <see cref="_altitudeAware"/>
    /// confirms <paramref name="world"/> is strictly above the coarse-detail AGL threshold, returns
    /// <see langword="false"/> immediately without running inverse UTM unprojection or ECEF rebuilds.
    /// Ground hits are 100% bit-identical to <see cref="AtEcef"/>.
    /// </summary>
    internal bool TryGroundContact(Vec3 world, out Vec3 contact)
    {
        if (_mode == GlobeCoordinateMode.UniversalTangent)
        {
            GroundContact universalSurface = AtEcefUniversal(world, out double clearance);
            if (clearance > AirborneSingleSampleMarginMeters)
            {
                contact = default;
                return false;
            }
            contact = universalSurface.Point;
            return universalSurface.DepthAt(world) >= 0.0;
        }

        Geodetic geo = FromEcef(world);
        Utm p = Project(geo);
        double east = p.East - _easting;
        double north = p.North - _northing;
        if (_altitudeAware is not null)
        {
            double altMsl = _datum.OrthometricHeight(geo);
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
        if (_mode == GlobeCoordinateMode.UniversalTangent)
        {
            GlobeTangentAnchor anchor = _anchorProvider?.Invoke() ?? _localPatchAnchor;
            if (!_hasLocalPatchAnchor && _anchorProvider is null)
            {
                anchor = GlobeTangentAnchor.FromEcef(ecef);
            }
            anchor.TryProject(ecef, out east, out north);
            return;
        }

        Utm p = Project(FromEcef(ecef));
        east = p.East - _easting;
        north = p.North - _northing;
    }

    internal bool TrySampleSurfaceMaterial(Vec3 ecef, out IronSkies.FlightModel.Aircraft.GroundSurfaceKind kind)
    {
        if (_mode == GlobeCoordinateMode.UniversalTangent)
        {
            GlobeTangentAnchor.FromEcefGeodetic(ecef, out double latRad, out double lonRad, out _);
            double hMsl = SampleUniversalMsl(latRad * GlobeTangentAnchor.RadToDeg, lonRad * GlobeTangentAnchor.RadToDeg);
            kind = hMsl <= -0.5
                ? IronSkies.FlightModel.Aircraft.GroundSurfaceKind.Water
                : IronSkies.FlightModel.Aircraft.GroundSurfaceKind.Default;
            return true;
        }

        if (_ground is not ISurfaceMaterialQuery matQuery)
        {
            kind = default;
            return false;
        }

        EcefToGridHorizontal(ecef, out double east, out double north);
        kind = matQuery.SurfaceAt(east, north).Kind;
        return true;
    }

    internal bool TryEcefToLocalEnu(Vec3 ecef, out Vec3 enuPos)
    {
        if (_mode == GlobeCoordinateMode.UniversalTangent)
        {
            GlobeTangentAnchor.FromEcefGeodetic(ecef, out double latRad, out double lonRad, out double ellipH);
            GlobeTangentAnchor anchor = _anchorProvider?.Invoke() ?? _localPatchAnchor;
            if (!anchor.TryProjectGeodetic(latRad, lonRad, out double tx, out double ty))
            {
                enuPos = default;
                return false;
            }
            enuPos = new Vec3(tx, ty, ellipH - _datum.Undulation(latRad, lonRad));
            return true;
        }

        Geodetic geo = FromEcef(ecef);
        Utm p = Project(geo);
        enuPos = new Vec3(p.East - _easting, p.North - _northing, _datum.OrthometricHeight(geo));
        return true;
    }

    internal bool TryLocalEnuToEcef(Vec3 enuPos, out Vec3 ecef)
    {
        if (_mode == GlobeCoordinateMode.UniversalTangent)
        {
            GlobeTangentAnchor anchor = _anchorProvider?.Invoke() ?? _localPatchAnchor;
            if (!anchor.TryUnproject(enuPos.X, enuPos.Y, out _, out double latRad, out double lonRad))
            {
                ecef = default;
                return false;
            }
            ecef = GlobeTangentAnchor.ToEcef(latRad, lonRad, enuPos.Z + _datum.Undulation(latRad, lonRad));
            return true;
        }

        ecef = ToEcef(_datum.ToEllipsoidal(Unproject(_easting + enuPos.X, _northing + enuPos.Y, enuPos.Z)));
        return true;
    }
}
