using System.Runtime.CompilerServices;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.World;

/// <summary>
/// Permanent water as it is drawn (rivers, canals, lakes). Unlike <see cref="IWaterSurfaceProvider"/>
/// it leaves out floods, so roads and rails do not move when a dam breaks.
/// </summary>
public interface IMappedWater
{
    bool TryGetMappedWater(double eastMeters, double northMeters, out double surfaceMeters);

    /// <summary>Quick test for a rectangle; false only when it holds no mapped water at all.</summary>
    bool MayHoldMappedWater(double minEast, double minNorth, double maxEast, double maxNorth);
}

/// <summary>
/// The ground as it is drawn nearby: flat triangles between 25 m lattice points, which can stand
/// metres above or below <see cref="IGroundSurface.HeightAt"/> (spec 0069). Anything laid on the
/// ground must follow this surface. Holds a small lattice cache; keep one instance per line or per
/// call. Never allocates.
/// </summary>
public struct DrawnTerrain
{
    /// <summary>Lattice of the finest drawn terrain mesh (LOD 0), aligned to the world origin.</summary>
    public const double LatticeM = 25.0;

    /// <summary>The terrain mesh is drawn this far above the height data.</summary>
    public const double MeshLiftM = 0.35;

    private const int CacheSide = 4;

    /// <summary>
    /// When set, lattice points in water count as the water surface, not the stream bed. Roads and
    /// rails use this; otherwise one point in a stream pulls 25 m of road down to the bed.
    /// </summary>
    public IMappedWater? Water;

    private CornerCache _cache;

    [InlineArray(CacheSide * CacheSide)]
    private struct CornerCache
    {
        private Corner _first;
    }

    private struct Corner
    {
        public long X;
        public long Y;
        public double Height;
        public bool Valid;
    }

    /// <summary>Height of the drawn triangle at a point (without any mesh lift).</summary>
    public double HeightAt(IGroundSurface ground, double east, double north)
    {
        double gx = DeterministicMath.Floor(east / LatticeM);
        double gy = DeterministicMath.Floor(north / LatticeM);
        double fx = east / LatticeM - gx;
        double fy = north / LatticeM - gy;
        long x = (long)gx, y = (long)gy;
        // Same split as the terrain mesh: the shared edge runs south-east to north-west.
        double b = CornerHeight(ground, x + 1, y);
        double c = CornerHeight(ground, x, y + 1);
        if (fx + fy <= 1.0)
        {
            double a = CornerHeight(ground, x, y);
            return a + (b - a) * fx + (c - a) * fy;
        }

        double d = CornerHeight(ground, x + 1, y + 1);
        return d + (c - d) * (1.0 - fx) + (b - d) * (1.0 - fy);
    }

    private double CornerHeight(IGroundSurface ground, long x, long y)
    {
        ref Corner corner = ref _cache[(int)(((y & (CacheSide - 1)) * CacheSide) + (x & (CacheSide - 1)))];
        if (!corner.Valid || corner.X != x || corner.Y != y)
        {
            corner.X = x;
            corner.Y = y;
            corner.Height = ground.HeightAt(x * LatticeM, y * LatticeM);
            if (Water is not null && Water.TryGetMappedWater(x * LatticeM, y * LatticeM, out double water))
            {
                corner.Height = DeterministicMath.Max(corner.Height, water);
            }

            corner.Valid = true;
        }

        return corner.Height;
    }
}
