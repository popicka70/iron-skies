using System;
using System.IO;
using IronSkies.FlightModel.World;
using Xunit;

namespace IronSkies.FlightModel.Tests;

public sealed class DamHydrologyTests
{
    private static double SlopingVValleyHeight(double east, double north)
    {
        // River flows toward north < 0 (downstream is -north), valley bed drops 1 m per 100 m downstream,
        // steep walls climb laterally with |east|.
        double thalweg = 45.0 + north * 0.01;
        return thalweg + System.Math.Abs(east) * 0.14;
    }

    [Fact]
    public void DamsJson_ParsesAndMatchesAllSevenCalibratedDams()
    {
        string path = Path.Combine(AppContext.BaseDirectory, "..", "..", "..", "..", "..",
            "game", "assets", "structures", "dams.json");
        var loaded = DamConfigCatalog.LoadFromFile(path);

        Assert.Equal(7, loaded.Count);
        Assert.True(DamConfigCatalog.TryGet("barrage-de-vezins", out DamConfig vezins));
        Assert.True(vezins.NeedsSyntheticReservoir);
        Assert.Equal(DamStructureType.Arch, vezins.DamType);
        Assert.Equal(58.5, vezins.ReservoirWaterLevelM, 3);
        Assert.Equal(61.0, vezins.CrestAltitudeM, 3);

        Assert.True(DamConfigCatalog.TryGet("ennepe-dam", out DamConfig ennepe));
        Assert.False(ennepe.NeedsSyntheticReservoir);
        Assert.True(ennepe.CrestAltitudeM < 320.0);

        Assert.True(DamConfigCatalog.TryGet("lister-dam", out DamConfig lister));
        Assert.True(lister.CrestAltitudeM < 320.0);
    }

    [Fact]
    public void ReservoirGrid_FloodsUpstreamBehindDamAndNeverLeaksDownstream()
    {
        var cfg = new DamConfig
        {
            Id = "test-vezins",
            DamType = DamStructureType.Arch,
            ReservoirWaterLevelM = 58.5,
            CrestAltitudeM = 61.0,
            NeedsSyntheticReservoir = true,
            UpstreamGapSealM = 40.0,
            ReservoirMaxRadiusM = 1200.0,
            FloodMaxLengthM = 2000.0,
            FloodPeakSpeedMps = 18.0,
            BayCount = 6,
        };

        // Upstream is +north (0, +1), wall centered at (0, 0).
        var grid = ReservoirGrid.BuildContour(
            cfg, SlopingVValleyHeight, wallEastM: 0.0, wallNorthM: 0.0,
            upstreamDirEast: 0.0, upstreamDirNorth: 1.0);

        Assert.True(grid.WetCellCount > 50);
        // 200 m upstream on centerline is submerged at 58.5 m.
        Assert.True(grid.TryGetWaterLevel(0.0, 200.0, drawdownMeters: 0.0, out double upZ));
        Assert.Equal(58.5, upZ, 3);

        // With 10 m drawdown, surface drops accordingly.
        Assert.True(grid.TryGetWaterLevel(0.0, 200.0, drawdownMeters: 10.0, out double drawnZ));
        Assert.Equal(48.5, drawnZ, 3);

        // Downstream (-north) of the wall never fills.
        Assert.False(grid.TryGetWaterLevel(0.0, -100.0, drawdownMeters: 0.0, out _));

        // Zero allocation query check.
        long b = GC.GetAllocatedBytesForCurrentThread();
        for (int i = 0; i < 100; i++)
        {
            grid.TryGetWaterLevel(0.0, 200.0, 2.0, out _);
        }
        long a = GC.GetAllocatedBytesForCurrentThread();
        Assert.Equal(0L, a - b);
    }

    [Fact]
    public void FloodChannel_TracesDownstreamValleyAndPropagatesWaveFront()
    {
        var cfg = new DamConfig
        {
            Id = "test-flood",
            DamType = DamStructureType.Gravity,
            ReservoirWaterLevelM = 62.0,
            CrestAltitudeM = 64.0,
            ReservoirVolumeM3 = 10_000_000.0,
            FloodMaxLengthM = 2000.0,
            FloodPeakSpeedMps = 20.0,
            BayCount = 6,
        };

        var channel = FloodChannel.TraceValley(
            cfg, SlopingVValleyHeight, wallEastM: 0.0, wallNorthM: 0.0,
            downstreamDirEast: 0.0, downstreamDirNorth: -1.0);

        Assert.True(channel.Sections.Count >= 40);

        // After 30 s at 50% breach, speed ~ 0.45 + 0.55*0.5 = 0.725 * 20 = 14.5 m/s -> front ~ 435 m.
        Assert.True(channel.TryEvaluateAt(0.0, -200.0, breachFraction: 0.5, floodAgeSeconds: 30.0,
            out double z200, out double depth200, out double speed200));
        Assert.True(depth200 >= 2.0);
        Assert.True(speed200 >= 4.0);
        Assert.True(z200 > SlopingVValleyHeight(0.0, -200.0));

        // Ahead of flood front at -1200 m is still dry at t=30 s.
        Assert.False(channel.TryEvaluateAt(0.0, -1200.0, breachFraction: 0.5, floodAgeSeconds: 30.0,
            out _, out _, out _));

        // At t=120 s the bore reaches -1200 m.
        Assert.True(channel.TryEvaluateAt(0.0, -1200.0, breachFraction: 0.5, floodAgeSeconds: 120.0,
            out _, out double depth1200, out _));
        Assert.True(depth1200 > 0.5);

        // Zero allocation evaluation check.
        long b = GC.GetAllocatedBytesForCurrentThread();
        for (int i = 0; i < 50; i++)
        {
            channel.TryEvaluateAt(0.0, -200.0, 0.5, 30.0, out _, out _, out _);
        }
        long a = GC.GetAllocatedBytesForCurrentThread();
        Assert.Equal(0L, a - b);
    }
}
