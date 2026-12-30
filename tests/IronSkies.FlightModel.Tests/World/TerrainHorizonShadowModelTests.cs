using System;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;
using Xunit;

namespace IronSkies.FlightModel.Tests.World;

public sealed class TerrainHorizonShadowModelTests
{
    [Fact]
    public void FlatLowlands_DisableShadowsAndStayFullySunlit()
    {
        var ws = new TerrainHorizonShadowModel.Workspace();
        TerrainHorizonShadowModel.UpdateHeights(ws, 0.0, 0.0, generation: 1, (_, _) => 45.0);
        Assert.False(ws.HasRelief);

        // 20-degree sun from East
        double elev = 20.0 * System.Math.PI / 180.0;
        bool active = TerrainHorizonShadowModel.ComputeShadows(
            ws, DeterministicMath.Cos(elev), 0.0, DeterministicMath.Sin(elev));
        Assert.False(active);
        for (int i = 0; i < ws.ShadowBytes.Length; i++)
            Assert.Equal(255, ws.ShadowBytes[i]);
    }

    [Fact]
    public void RidgeCastsShadowOnLeeSideWhileWindwardFaceStaysSunlit()
    {
        // Tall N-S ridge centered at East = 0, rising to 2,800 m over a 600 m plain.
        static double Ridge(double east, double _) =>
            600.0 + 2200.0 * System.Math.Max(0.0, 1.0 - DeterministicMath.Abs(east) / 2500.0);

        var ws = new TerrainHorizonShadowModel.Workspace();
        TerrainHorizonShadowModel.UpdateHeights(ws, 0.0, 0.0, generation: 1, Ridge);
        Assert.True(ws.HasRelief);

        // Morning sun from East (+E) at 20 degrees elevation:
        //   - East side (east = +4 km) is sunlit -> 255
        //   - West side (east = -4 km, behind 2,800 m ridge) is in deep shadow -> 0
        double elev = 20.0 * System.Math.PI / 180.0;
        double sunE = DeterministicMath.Cos(elev);
        double sunN = 0.0;
        double sunU = DeterministicMath.Sin(elev);
        Assert.True(TerrainHorizonShadowModel.ComputeShadows(ws, sunE, sunN, sunU));

        int midRow = TerrainHorizonShadowModel.MapSize / 2;
        int colSunlit = TerrainHorizonShadowModel.MapSize / 2 + 8;   // +4 km East of ridge
        int colShadowed = TerrainHorizonShadowModel.MapSize / 2 - 8; // -4 km West of ridge
        int colCrest = TerrainHorizonShadowModel.MapSize / 2;

        Assert.Equal(255, ws.ShadowBytes[midRow * TerrainHorizonShadowModel.MapSize + colSunlit]);
        Assert.True(ws.ShadowBytes[midRow * TerrainHorizonShadowModel.MapSize + colCrest] >= 250);
        Assert.True(ws.ShadowBytes[midRow * TerrainHorizonShadowModel.MapSize + colShadowed] <= 10,
            $"Expected lee valley in full shadow, got {ws.ShadowBytes[midRow * TerrainHorizonShadowModel.MapSize + colShadowed]}");
    }

    [Fact]
    public void NorthSouthSignConvention_MatchesNorthUpImageAndShaderRect()
    {
        // E-W ridge at North = 0, rising to 2,600 m over a 400 m plain.
        static double EastWestRidge(double _, double north) =>
            400.0 + 2200.0 * System.Math.Max(0.0, 1.0 - DeterministicMath.Abs(north) / 2500.0);

        var ws = new TerrainHorizonShadowModel.Workspace();
        double centerE = 100_000.0;
        double centerN = 200_000.0;
        TerrainHorizonShadowModel.UpdateHeights(
            ws, centerE, centerN, generation: 1,
            (e, n) => EastWestRidge(e - centerE, n - centerN));

        // Sun from the South (sunNorth < 0) at 20 deg: ridge casts shadow to the NORTH (smaller row index!).
        double elev = 20.0 * System.Math.PI / 180.0;
        Assert.True(TerrainHorizonShadowModel.ComputeShadows(
            ws, 0.0, -DeterministicMath.Cos(elev), DeterministicMath.Sin(elev)));

        // Verify exact shader UV mapping with non-zero RenderOrigin.
        double originE = 96_000.0;
        double originN = 192_000.0;
        var rect = TerrainHorizonShadowModel.ComputeRenderRect(centerE, centerN, originE, originN);

        byte SampleShader(double worldE, double worldN)
        {
            double srcX = worldE - originE;
            double srcZ = -worldN + originN;
            double u = (srcX - rect.X) / rect.Width;
            double v = (srcZ - rect.Y) / rect.Height;
            Assert.InRange(u, 0.0, 1.0);
            Assert.InRange(v, 0.0, 1.0);
            int col = System.Math.Clamp((int)DeterministicMath.Floor(u * TerrainHorizonShadowModel.MapSize), 0, TerrainHorizonShadowModel.MapSize - 1);
            int row = System.Math.Clamp((int)DeterministicMath.Floor(v * TerrainHorizonShadowModel.MapSize), 0, TerrainHorizonShadowModel.MapSize - 1);
            return ws.ShadowBytes[row * TerrainHorizonShadowModel.MapSize + col];
        }

        // Point 3.5 km NORTH of ridge must be shadowed; 3.5 km SOUTH of ridge must be sunlit.
        Assert.True(SampleShader(centerE, centerN + 3_500.0) <= 15);
        Assert.Equal(255, SampleShader(centerE, centerN - 3_500.0));
    }

    [Fact]
    public void HighSunAndNight_DisableShadowsCleanly()
    {
        static double Mountain(double e, double n) =>
            500.0 + 2000.0 * System.Math.Max(0.0, 1.0 - System.Math.Sqrt(e * e + n * n) / 4000.0);

        var ws = new TerrainHorizonShadowModel.Workspace();
        TerrainHorizonShadowModel.UpdateHeights(ws, 0.0, 0.0, generation: 1, Mountain);
        Assert.True(ws.HasRelief);

        // 50 deg midday sun -> disabled
        double high = 50.0 * System.Math.PI / 180.0;
        Assert.False(TerrainHorizonShadowModel.ComputeShadows(
            ws, DeterministicMath.Cos(high), 0.0, DeterministicMath.Sin(high)));

        // Below horizon -> disabled
        Assert.False(TerrainHorizonShadowModel.ComputeShadows(ws, 1.0, 0.0, -0.05));
    }

    [Fact]
    public void WindowShift_ReusesOverlapAndMatchesFreshSampleBitIdentically()
    {
        static double Terrain(double e, double n) =>
            800.0 + 900.0 * DeterministicMath.Sin(e * 0.00017) * DeterministicMath.Cos(n * 0.00013);

        var wsShifted = new TerrainHorizonShadowModel.Workspace();
        int sampleCount = 0;
        double Counted(double e, double n)
        {
            sampleCount++;
            return Terrain(e, n);
        }

        TerrainHorizonShadowModel.UpdateHeights(wsShifted, 0.0, 0.0, generation: 1, Counted);
        int fullSamples = sampleCount;
        Assert.Equal(TerrainHorizonShadowModel.PaddedSize * TerrainHorizonShadowModel.PaddedSize, fullSamples);

        // Shift by (+2 km East, +4 km North) = (+4, -8) texels: ~96% overlap should be reused!
        sampleCount = 0;
        TerrainHorizonShadowModel.UpdateHeights(wsShifted, 2_000.0, 4_000.0, generation: 1, Counted);
        Assert.True(sampleCount < fullSamples / 10, $"Expected >90% overlap reuse, sampled {sampleCount}/{fullSamples}");

        // Compare bit-for-bit against a fresh workspace sampled directly at (2000, 4000).
        var wsFresh = new TerrainHorizonShadowModel.Workspace();
        TerrainHorizonShadowModel.UpdateHeights(wsFresh, 2_000.0, 4_000.0, generation: 1, Terrain);
        Assert.Equal(wsFresh.Heights, wsShifted.Heights);
    }

    [Fact]
    public void SteadyStateRaymarch_ZeroManagedAllocations()
    {
        static double Mountain(double e, double n) =>
            600.0 + 1800.0 * System.Math.Max(0.0, 1.0 - DeterministicMath.Abs(e) / 3000.0);

        var ws = new TerrainHorizonShadowModel.Workspace();
        TerrainHorizonShadowModel.UpdateHeights(ws, 0.0, 0.0, generation: 1, Mountain);
        double elev = 22.0 * System.Math.PI / 180.0;
        double se = DeterministicMath.Cos(elev);
        double su = DeterministicMath.Sin(elev);

        long allocated = AllocationProbe.MinAllocatedBytes(() =>
        {
            bool active = TerrainHorizonShadowModel.ComputeShadows(ws, se, 0.0, su);
            var rect = TerrainHorizonShadowModel.ComputeRenderRect(0.0, 0.0, 0.0, 0.0);
            bool need = TerrainHorizonShadowModel.NeedsUpdate(
                true, 500.0, -500.0, 0.0, 0.0, se, 0.0, su, se, 0.0, su);
            Assert.True(active && !need && rect.Width == TerrainHorizonShadowModel.ExtentMeters);
        });
        Assert.Equal(0L, allocated);
    }
}
