using System;
using System.IO;
using IronSkies.FlightModel.World;
using IronSkies.Game.World;
using Xunit;

namespace IronSkies.FlightModel.Tests;

public sealed class UniversalGlobeDatumTests
{
    private static string FindRepoRoot()
    {
        string? dir = AppContext.BaseDirectory;
        while (!string.IsNullOrEmpty(dir))
        {
            if (File.Exists(Path.Combine(dir, "game", "assets", "geodesy", "egm2008-global.gz")))
            {
                return dir;
            }
            dir = Directory.GetParent(dir)?.FullName;
        }
        throw new DirectoryNotFoundException("Could not locate Iron Skies repository root with egm2008-global.gz.");
    }

    [Fact]
    public void GlobalBaseDem_Synthetic_BilinearWrapAndPoleClamping()
    {
        // Periodic 4x3 grid: lon = -180, -90, 0, +90; lat = +90, 0, -90.
        short[] heights =
        [
            100, 100, 100, 100, // North Pole
            10,  20,  30,  40,  // Equator
            -50, -50, -50, -50, // South Pole
        ];
        GlobalBaseDem dem = GlobalBaseDem.FromHeights(heights, 4, 3);

        Assert.Equal(100.0, dem.SampleMsl(90.0, 0.0), precision: 9);
        Assert.Equal(100.0, dem.SampleMsl(95.0, 123.0), precision: 9);
        Assert.Equal(-50.0, dem.SampleMsl(-90.0, -45.0), precision: 9);
        Assert.Equal(-50.0, dem.SampleMsl(-110.0, 270.0), precision: 9);

        // Seam midpoint between lon +90 (40 m) and lon -180/+180 (10 m) -> +135° gives 25 m.
        Assert.Equal(25.0, dem.SampleMsl(0.0, 135.0), precision: 9);
        Assert.Equal(25.0, dem.SampleMsl(0.0, -225.0), precision: 9);
        Assert.Equal(10.0, dem.SampleMsl(0.0, 180.0), precision: 9);
        Assert.Equal(10.0, dem.SampleMsl(0.0, -180.0), precision: 9);
        Assert.Equal(GlobalBaseDem.OceanFloorDefaultMeters, dem.SampleMsl(double.NaN, 0.0));
        Assert.Equal(GlobalBaseDem.OceanFloorDefaultMeters, dem.SampleMsl(0.0, double.PositiveInfinity));
    }

    [Fact]
    public void GlobalBaseDem_RealAsset_HasExpectedBoundsLandmarksAndZeroAlloc()
    {
        string root = FindRepoRoot();
        byte[] gz = File.ReadAllBytes(Path.Combine(root, "game", "assets", "geodesy", "etopo1-global-coarse.gz"));
        var dem = new GlobalBaseDem(gz);

        Assert.Equal(GlobalBaseDem.GridWidth, dem.Width);
        Assert.Equal(GlobalBaseDem.GridHeight, dem.Height);
        Assert.Equal(GlobalBaseDem.PayloadHash, dem.DemHash);

        // Himalaya / Everest coarse cell is well above 4,000 m; deep Pacific is clamped at -100 m.
        Assert.True(dem.SampleMsl(27.988, 86.925) > 4000.0);
        Assert.Equal(-100.0, dem.SampleMsl(0.0, -160.0), precision: 9);
        Assert.InRange(dem.SampleMsl(51.5, -0.1), -20.0, 250.0);
        Assert.Equal(dem.SampleMsl(10.0, 180.0), dem.SampleMsl(10.0, -180.0), precision: 9);
        Assert.InRange(System.Math.Abs(dem.SampleMsl(10.0, 179.99) - dem.SampleMsl(10.0, -179.99)), 0.0, 20.0);

        double sink = 0.0;
        long alloc = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 1000; i++)
            {
                sink += dem.SampleMsl((i % 180) - 90.0, (i % 360) - 180.0 + 0.123);
            }
        });
        Assert.Equal(0L, alloc);
        Assert.True(double.IsFinite(sink));
    }

    [Fact]
    public void GeodeticDetailGrid_WrapsCleanlyAcrossAntimeridian()
    {
        Assert.Equal(359, GeodeticDetailGrid.WrapHalfDeg(359));
        Assert.Equal(-360, GeodeticDetailGrid.WrapHalfDeg(360));
        Assert.Equal(-360, GeodeticDetailGrid.WrapHalfDeg(-360));
        Assert.Equal(359, GeodeticDetailGrid.WrapHalfDeg(-361));
        Assert.Equal(0, GeodeticDetailGrid.WrapHalfDeg(720));
        Assert.Equal(-1, GeodeticDetailGrid.WrapHalfDeg(-721));

        GeodeticDetailGrid.Corner eastSide = GeodeticDetailGrid.NearestCorner(179.9, -9.1);
        GeodeticDetailGrid.Corner westSide = GeodeticDetailGrid.NearestCorner(-179.9, -9.1);
        Assert.Equal(eastSide, westSide);
        Assert.Equal(-360, eastSide.EastHalfDeg);

        Assert.Equal(new GeodeticDetailGrid.Cell(359, -18), GeodeticDetailGrid.WindowCell(eastSide, 0, 0));
        Assert.Equal(new GeodeticDetailGrid.Cell(-360, -18), GeodeticDetailGrid.WindowCell(eastSide, 1, 0));

        // Shader rect unwraps to sit beside either +179.9° or -179.9°.
        var rectEast = GeodeticDetailGrid.WindowShaderRect(eastSide, 179.9);
        var rectWest = GeodeticDetailGrid.WindowShaderRect(eastSide, -179.9);
        Assert.Equal(179.5f, rectEast.West, precision: 4);
        Assert.Equal(-180.5f, rectWest.West, precision: 4);

        Assert.True(GeodeticDetailGrid.TrySampleCell(eastSide, 0xF, 179.9, -9.1, out double uE, out _, out int colE, out int rowE));
        Assert.Equal(0, colE);
        Assert.InRange(uE, 0.0, 0.5);
        Assert.True(GeodeticDetailGrid.TrySampleCell(eastSide, 0xF, -179.9, -9.1, out double uW, out _, out int colW, out int rowW));
        Assert.Equal(1, colW);
        Assert.Equal(rowE, rowW);
        Assert.InRange(uW, 0.5, 1.0);
        Assert.False(GeodeticDetailGrid.TrySampleCell(eastSide, 0xF, 0.0, -9.1, out _, out _, out _, out _));
    }

    [Fact]
    public void GlobalEgm2008_MatchesEuropeAndSolomonsCropsBitForBit_AndWrapsGlobally()
    {
        string root = FindRepoRoot();
        string geodesy = Path.Combine(root, "game", "assets", "geodesy");
        GlobeDatum global = GlobeDatum.LoadGlobal(File.ReadAllBytes(Path.Combine(geodesy, "egm2008-global.gz")));
        GlobeDatum europe = new(File.ReadAllBytes(Path.Combine(geodesy, "egm2008-europe.gz")));
        GlobeDatum solomons = GlobeDatum.LoadSolomons(File.ReadAllBytes(Path.Combine(geodesy, "egm2008-solomons.gz")));

        Assert.Equal(GlobeDatum.GlobalPayloadHash, global.DatumHash);

        // Verify every single integer cm node (including the 1-node border) matches bit-for-bit.
        for (int r = 0; r < 1131; r++)
        {
            int gr = (90 - 72) * 24 - 1 + r;
            for (int c = 0; c < 2403; c++)
            {
                int gc = ((-50 + 180) * 24 - 1 + c) % GlobeDatum.GlobalWidth;
                Assert.Equal(europe.NodeCmAt(r, c), global.NodeCmAt(gr, gc));
            }
        }
        for (int r = 0; r < 315; r++)
        {
            int gr = (90 - (-2)) * 24 - 1 + r;
            for (int c = 0; c < 387; c++)
            {
                int gc = ((150 + 180) * 24 - 1 + c) % GlobeDatum.GlobalWidth;
                Assert.Equal(solomons.NodeCmAt(r, c), global.NodeCmAt(gr, gc));
            }
        }

        // Verify evaluated Undulation agrees to sub-picometre/10 pm IEEE-754 offset rounding everywhere.
        int europeNodes = 0;
        double maxEuropeDiff = 0.0;
        for (int latIdx = 25 * 24; latIdx <= 72 * 24; latIdx++)
        {
            double latRad = (latIdx / 24.0) * GlobeGeodesy.Degrees;
            for (int lonIdx = -50 * 24; lonIdx <= 50 * 24; lonIdx++)
            {
                double lonRad = (lonIdx / 24.0) * GlobeGeodesy.Degrees;
                double expected = europe.Undulation(latRad, lonRad);
                double actual = global.Undulation(latRad, lonRad);
                double diff = System.Math.Abs(actual - expected);
                if (diff > maxEuropeDiff) maxEuropeDiff = diff;
                Assert.True(diff <= 1e-11,
                    $"Europe mismatch at ({latIdx / 24.0:F4}, {lonIdx / 24.0:F4}): expected {expected}, got {actual} (diff {diff:E3})");
                europeNodes++;
            }
        }
        Assert.Equal(2401 * 1129, europeNodes);
        Assert.True(maxEuropeDiff <= 1e-11);

        int solomonsNodes = 0;
        double maxSolomonsDiff = 0.0;
        for (int latIdx = -15 * 24; latIdx <= -2 * 24; latIdx++)
        {
            double latRad = (latIdx / 24.0) * GlobeGeodesy.Degrees;
            for (int lonIdx = 150 * 24; lonIdx <= 166 * 24; lonIdx++)
            {
                double lonRad = (lonIdx / 24.0) * GlobeGeodesy.Degrees;
                double expected = solomons.Undulation(latRad, lonRad);
                double actual = global.Undulation(latRad, lonRad);
                double diff = System.Math.Abs(actual - expected);
                if (diff > maxSolomonsDiff) maxSolomonsDiff = diff;
                Assert.True(diff <= 1e-11,
                    $"Solomons mismatch at ({latIdx / 24.0:F4}, {lonIdx / 24.0:F4}): expected {expected}, got {actual} (diff {diff:E3})");
                solomonsNodes++;
            }
        }
        Assert.Equal(385 * 313, solomonsNodes);
        Assert.True(maxSolomonsDiff <= 1e-11);

        // Verify Date Line wrap and polar clamping.
        double d180Neg = global.Undulation(0.0, -180.0 * GlobeGeodesy.Degrees);
        double d180Pos = global.Undulation(0.0, 180.0 * GlobeGeodesy.Degrees);
        double d540 = global.Undulation(0.0, 540.0 * GlobeGeodesy.Degrees);
        Assert.Equal(d180Neg, d180Pos);
        Assert.Equal(d180Neg, d540);
        Assert.True(double.IsFinite(d180Neg));
        Assert.Equal(global.Undulation(90.0 * GlobeGeodesy.Degrees, 0.0), global.Undulation(95.0 * GlobeGeodesy.Degrees, 0.0));
        Assert.Equal(global.Undulation(-90.0 * GlobeGeodesy.Degrees, 0.0), global.Undulation(-95.0 * GlobeGeodesy.Degrees, 0.0));
        Assert.True(System.Math.Abs(
            global.Undulation(0.0, 179.999 * GlobeGeodesy.Degrees)
            - global.Undulation(0.0, -179.999 * GlobeGeodesy.Degrees)) < 0.05);
    }

    private readonly struct SyntheticBoundaryQuery(
        Func<int, int, bool> hasPage,
        Func<int, int, double, double, double> sampleEdge,
        Func<double, double, double> sampleFallback) : IGeodeticBoundaryQuery
    {
        public bool HasPage(int west, int south) => hasPage(west, south);
        public double SamplePageEdgeMsl(int pageWest, int pageSouth, double edgeFx, double edgeFy) =>
            sampleEdge(pageWest, pageSouth, edgeFx, edgeFy);
        public double SampleFallbackMsl(double latDeg, double lonDeg) =>
            sampleFallback(latDeg, lonDeg);
    }

    private readonly struct ZeroAllocBoundaryQuery(
        int onlyWest, int onlySouth, double edgePageMsl, double edgeFallbackMsl, double fallbackMsl)
        : IGeodeticBoundaryQuery
    {
        public bool HasPage(int west, int south) => west == onlyWest && south == onlySouth;
        public double SamplePageEdgeMsl(int pageWest, int pageSouth, double edgeFx, double edgeFy) => edgePageMsl;
        public double SampleFallbackMsl(double latDeg, double lonDeg) =>
            latDeg == onlySouth || latDeg == onlySouth + 1 || lonDeg == onlyWest || lonDeg == onlyWest + 1
                ? edgeFallbackMsl
                : fallbackMsl;
    }

    [Fact]
    public void GeodeticBoundaryFeather_PreservesSparseIslandCoastlines_AndFeathersInlandCuts()
    {
        // Case 1: Ocean-surrounded sparse Pacific island (e.g. Midway [-178, 28] or Kauai/Oahu)
        // near a 1° cell border (0.04° from missing south ocean cell): sea on both sides of the
        // boundary edge (-10 m GLO-90 edge, -10 m ETOPO1 edge) -> ZERO coastal erosion, even when
        // coarse ETOPO1 smears positive land (+70 m) at the interior query point (Oahu case) or
        // reports deep ocean (-10 m, Midway/Wake/Iwo Jima case).
        var midwayQuery = new SyntheticBoundaryQuery(
            hasPage: (w, s) => w == -178 && s == 28,
            sampleEdge: (_, _, _, _) => -10.0,
            sampleFallback: (_, _) => -10.0);
        double midwayPeak = GeodeticBoundaryFeather.Apply(
            in midwayQuery, pageWest: -178, pageSouth: 28,
            latDeg: 28.04, lonDeg: -177.95, height: 14.0);
        Assert.Equal(14.0, midwayPeak, precision: 12);

        // Oahu case: West Oahu (-159, 21) is mounted; south boundary edge (21.00°) is open sea
        // (-10 m on both GLO-90 and ETOPO1), while coarse ETOPO1 smears +70 m at the interior
        // query point (21.06°) — boundary check must still skip feathering completely.
        var oahuQuery = new SyntheticBoundaryQuery(
            hasPage: (w, s) => (w == -158 || w == -159) && s == 21,
            sampleEdge: (_, _, _, _) => -10.0,
            sampleFallback: (lat, _) => lat <= 21.001 ? -10.0 : 70.0);
        double oahuCoast = GeodeticBoundaryFeather.Apply(
            in oahuQuery, pageWest: -158, pageSouth: 21,
            latDeg: 21.06, lonDeg: -157.95, height: 232.0);
        Assert.Equal(232.0, oahuCoast, precision: 12);

        // Case 2: Antimeridian wrap — island on page (179, -10) whose eastern neighbor (-180, -10)
        // is missing ocean stays un-eroded, while an inland cut across 179 -> -180 feathers cleanly.
        var dlOceanQuery = new SyntheticBoundaryQuery(
            hasPage: (w, s) => w == 179 && s == -10,
            sampleEdge: (_, _, _, _) => 0.0,
            sampleFallback: (_, _) => -10.0);
        Assert.Equal(
            180.0,
            GeodeticBoundaryFeather.Apply(in dlOceanQuery, 179, -10, -9.5, 179.96, 180.0),
            precision: 12);

        // Case 3: Inland pack cut (Europe 42° E in Russia, page (41, 55), missing east neighbor (42, 55)):
        // Both page edge (+140 m) and ETOPO1 fallback (+100 m) are land -> smoothstep feathers
        // continuously to exact fallback height at 42.0° E and preserves interior height >= 0.15° away.
        var europeCutQuery = new SyntheticBoundaryQuery(
            hasPage: (w, s) => w <= 41 && s >= 54 && s <= 56,
            sampleEdge: (_, _, _, _) => 140.0,
            sampleFallback: (_, _) => 100.0);

        double atCutBoundary = GeodeticBoundaryFeather.Apply(
            in europeCutQuery, pageWest: 41, pageSouth: 55,
            latDeg: 55.5, lonDeg: 41.999999, height: 140.0);
        Assert.InRange(atCutBoundary, 99.9, 100.1);

        double midFeather = GeodeticBoundaryFeather.Apply(
            in europeCutQuery, pageWest: 41, pageSouth: 55,
            latDeg: 55.5, lonDeg: 41.925, height: 140.0); // dist = 0.075 = half of 0.15 -> smooth = 0.5
        Assert.Equal(120.0, midFeather, precision: 9);

        double wellInterior = GeodeticBoundaryFeather.Apply(
            in europeCutQuery, pageWest: 41, pageSouth: 55,
            latDeg: 55.5, lonDeg: 41.80, height: 140.0);
        Assert.Equal(140.0, wellInterior, precision: 12);

        // Case 4: Grid bilinear edge sampler checks exact north/south/west/east posts.
        short[] grid = new short[4 * 4]; // density = 3 (4x4 posts)
        // North row (j=0) = 100, South row (j=3) = -10, East col (i=3, j=1..2) = 50.
        for (int j = 0; j < 4; j++)
        for (int i = 0; i < 4; i++)
        {
            grid[j * 4 + i] = j == 0 ? (short)100 : j == 3 ? (short)-10 : i == 3 ? (short)50 : (short)20;
        }
        Assert.Equal(100.0, GeodeticBoundaryFeather.SampleGridBilinear(grid, 3, 0.5, 1.0), precision: 9);
        Assert.Equal(-10.0, GeodeticBoundaryFeather.SampleGridBilinear(grid, 3, 0.5, 0.0), precision: 9);
        Assert.Equal(50.0, GeodeticBoundaryFeather.SampleGridBilinear(grid, 3, 1.0, 0.5), precision: 9);

        // Case 5: Steady-state zero heap allocation for both sparse-island and inland-cut paths.
        var allocOcean = new ZeroAllocBoundaryQuery(-178, 28, -10.0, -10.0, -10.0);
        var allocInland = new ZeroAllocBoundaryQuery(41, 55, 140.0, 100.0, 100.0);
        double sink = 0.0;
        long alloc = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 1000; i++)
            {
                sink += GeodeticBoundaryFeather.Apply(in allocOcean, -178, 28, 28.04, -177.95, 15.0);
                sink += GeodeticBoundaryFeather.Apply(in allocInland, 41, 55, 55.5, 41.93, 140.0);
            }
        });
        Assert.Equal(0L, alloc);
        Assert.True(double.IsFinite(sink));
    }

    [Fact]
    public void GeodeticBoundaryFeather_SinkOceanSurfaceForMesh_MatchesNearChunkWaterCutoff()
    {
        // Copernicus GLO-90 stores open ocean at 0.0 m MSL; Universal Globe far clipmap rings
        // must sink <= 0.5 m to -10.0 m (matching near-chunk MeshWaterHeight) so 1°×1° sparse
        // island page boundaries never show a 10 m vertical ocean cliff trench.
        Assert.Equal(-10.0, GeodeticBoundaryFeather.SinkOceanSurfaceForMesh(0.0), precision: 12);
        Assert.Equal(-10.0, GeodeticBoundaryFeather.SinkOceanSurfaceForMesh(0.5), precision: 12);
        Assert.Equal(-10.0, GeodeticBoundaryFeather.SinkOceanSurfaceForMesh(-0.4), precision: 12);
        Assert.Equal(-10.0, GeodeticBoundaryFeather.SinkOceanSurfaceForMesh(-0.5), precision: 12);
        Assert.Equal(-10.0, GeodeticBoundaryFeather.SinkOceanSurfaceForMesh(-10.0), precision: 12);

        // Low coral atolls and island coastlines (> 0.5 m) stay strictly un-eroded.
        Assert.Equal(0.51, GeodeticBoundaryFeather.SinkOceanSurfaceForMesh(0.51), precision: 12);
        Assert.Equal(4.0, GeodeticBoundaryFeather.SinkOceanSurfaceForMesh(4.0), precision: 12);
        Assert.Equal(232.0, GeodeticBoundaryFeather.SinkOceanSurfaceForMesh(232.0), precision: 12);
    }
}
