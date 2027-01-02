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
}
