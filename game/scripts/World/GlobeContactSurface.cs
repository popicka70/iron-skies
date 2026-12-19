using System.Collections.Generic;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;
using static IronSkies.Game.World.GlobeGeodesy;

namespace IronSkies.Game.World;

/// <summary>One-metre source patches with shared ECEF corners, independent of mesh LOD.</summary>
internal sealed class GlobeContactSurface(double easting, double northing, IGroundSurface ground, GlobeDatum datum)
{
    private readonly Dictionary<(int East, int North), Patch> _patches = new(256);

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
        if (!_patches.TryGetValue((x, y), out Patch patch))
        {
            if (_patches.Count >= 4096)
                _patches.Clear();
            patch = new Patch(Node(x, y), Node(x + 1, y), Node(x, y + 1), Node(x + 1, y + 1));
            _patches.Add((x, y), patch);
        }
        return patch.At(east - x, north - y);
    }

    internal GroundContact AtEcef(Vec3 wheel)
    {
        Utm p = Project(FromEcef(wheel));
        return AtGrid(p.East - easting, p.North - northing);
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
