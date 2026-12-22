using System.Runtime.CompilerServices;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.World;

/// <summary>
/// Formation level of a railway (spec 0069). The terrain is drawn as triangles between 25 m
/// lattice points, so the height at the track centre says nothing about the triangle edge two
/// metres beside it. This samples that same triangle surface and takes the highest point under
/// the whole track width. Tracks, embankments, level crossings and trains all use it, so rails
/// stay above the ground and wheels stay on the rails.
/// Depends on position only: neighbouring cells and joined lines always meet at one height.
/// Holds a small lattice cache; keep one instance per line or per call. Never allocates.
/// </summary>
public struct RailBed
{
    /// <summary>Lattice of the finest drawn terrain mesh (LOD 0), aligned to the world origin.</summary>
    public const double TerrainLatticeM = 25.0;

    /// <summary>Along-track sampling: short enough that no triangle edge hides between samples.</summary>
    public const double SampleStepM = 6.25;

    /// <summary>Half the ballast width that must clear the ground.</summary>
    public const double HalfWidthM = 2.6;

    /// <summary>A simplified track chord may cut at most this far into the sampled bed.</summary>
    public const double MaxChordCutM = 0.05;

    private const double DiagonalM = HalfWidthM * 0.70710678118654752;
    private const int CacheSide = 4;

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

    /// <summary>Highest drawn ground under the track at a point (without any mesh lift).</summary>
    public double HeightAt(IGroundSurface ground, double east, double north)
    {
        double h = TriangleHeight(ground, east, north);
        h = DeterministicMath.Max(h, TriangleHeight(ground, east + HalfWidthM, north));
        h = DeterministicMath.Max(h, TriangleHeight(ground, east - HalfWidthM, north));
        h = DeterministicMath.Max(h, TriangleHeight(ground, east, north + HalfWidthM));
        h = DeterministicMath.Max(h, TriangleHeight(ground, east, north - HalfWidthM));
        h = DeterministicMath.Max(h, TriangleHeight(ground, east + DiagonalM, north + DiagonalM));
        h = DeterministicMath.Max(h, TriangleHeight(ground, east + DiagonalM, north - DiagonalM));
        h = DeterministicMath.Max(h, TriangleHeight(ground, east - DiagonalM, north + DiagonalM));
        return DeterministicMath.Max(h, TriangleHeight(ground, east - DiagonalM, north - DiagonalM));
    }

    private double TriangleHeight(IGroundSurface ground, double east, double north)
    {
        double gx = DeterministicMath.Floor(east / TerrainLatticeM);
        double gy = DeterministicMath.Floor(north / TerrainLatticeM);
        double fx = east / TerrainLatticeM - gx;
        double fy = north / TerrainLatticeM - gy;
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
            corner.Height = ground.HeightAt(x * TerrainLatticeM, y * TerrainLatticeM);
            corner.Valid = true;
        }

        return corner.Height;
    }
}
