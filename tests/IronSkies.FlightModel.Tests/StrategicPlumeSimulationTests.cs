using System;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Tests;

public sealed class StrategicPlumeSimulationTests
{
    private static StrategicPlumeAnchor MakeAnchor(
        uint facilityId = 2004,
        ushort compIndex = 1,
        HazardPlumeKind kind = HazardPlumeKind.OilyBlack,
        double targetHeightM = 2400.0,
        double remainingSec = 600.0,
        double elapsedSec = 0.0,
        double fireRadiusM = 16.0) =>
        new(
            facilityId,
            compIndex,
            kind,
            new Vec3(10_000.0, 20_000.0, 45.0),
            targetHeightM,
            remainingSec,
            1.0,
            Seed: 0x1944_0801u,
            ElapsedSeconds: elapsedSec,
            FireRadiusM: fireRadiusM);

    [Fact]
    public void PlumeDevelopsFromZeroHeightAndRisesMonotonicallyOverTime()
    {
        var sim = new StrategicPlumeSimulation();
        StrategicPlumeAnchor[] anchors = [MakeAnchor(targetHeightM: 2200.0, elapsedSec: 0.0)];

        sim.SyncAnchors(anchors, windEastMs: 8.0, windNorthMs: 2.0);
        Assert.Equal(1, sim.ActivePlumeCount);

        double altAtStart = sim.GetPlume(0).PeakPlumeAltM;
        Assert.InRange(altAtStart, 0.0, 40.0);

        for (int i = 0; i < 20; i++)
        {
            sim.Step(0.5, windEastMs: 8.0, windNorthMs: 2.0); // t = 10 s
        }
        double altAt10s = sim.GetPlume(0).PeakPlumeAltM;

        for (int i = 0; i < 100; i++)
        {
            sim.Step(0.5, windEastMs: 8.0, windNorthMs: 2.0); // t = 60 s
        }
        double altAt60s = sim.GetPlume(0).PeakPlumeAltM;

        for (int i = 0; i < 240; i++)
        {
            sim.Step(0.5, windEastMs: 8.0, windNorthMs: 2.0); // t = 180 s
        }
        double altAt180s = sim.GetPlume(0).PeakPlumeAltM;

        Assert.True(altAt10s > altAtStart + 60.0, $"Expected visible rise at 10s (start={altAtStart:F1}, 10s={altAt10s:F1})");
        Assert.True(altAt60s > altAt10s + 300.0, $"Expected strong thermal rise at 60s (10s={altAt10s:F1}, 60s={altAt60s:F1})");
        Assert.True(altAt180s > altAt60s + 200.0, $"Expected continuing climb by 180s (60s={altAt60s:F1}, 180s={altAt180s:F1})");
        Assert.True(altAt180s <= 2650.0, $"Plume should cap near equilibrium inversion (got {altAt180s:F1} m)");
    }

    [Fact]
    public void WindCarriesSmokeKilometersDownwindWithEkmanVeeringWhileCalmStaysNearVertical()
    {
        var windy = new StrategicPlumeSimulation();
        var calm = new StrategicPlumeSimulation();
        StrategicPlumeAnchor[] anchors = [MakeAnchor(targetHeightM: 2200.0, elapsedSec: 0.0)];

        windy.SyncAnchors(anchors, windEastMs: 12.0, windNorthMs: 0.0);
        calm.SyncAnchors(anchors, windEastMs: 0.0, windNorthMs: 0.0);

        for (int i = 0; i < 240; i++)
        {
            windy.Step(0.5, windEastMs: 12.0, windNorthMs: 0.0); // 120 s
            calm.Step(0.5, windEastMs: 0.0, windNorthMs: 0.0);
        }

        ref readonly StrategicPlumeState wState = ref windy.GetPlume(0);
        ref readonly StrategicPlumeState cState = ref calm.GetPlume(0);

        Assert.True(wState.MaxDownwindDriftM > 1400.0, $"Expected > 1.4 km downwind drift at 12 m/s wind, got {wState.MaxDownwindDriftM:F1} m");
        Assert.True(cState.MaxDownwindDriftM < 360.0, $"Expected calm plume to stay mostly vertical, got {cState.MaxDownwindDriftM:F1} m");

        // Verify downwind parcels carry predominantly east (+E) and slightly south (-N) due to Northern-Hemisphere Ekman veering.
        ReadOnlySpan<StrategicSmokeParcel> parcels = windy.GetParcels(0);
        double maxEast = double.MinValue;
        double southAtMaxEast = 0.0;
        for (int i = 0; i < parcels.Length; i++)
        {
            if (parcels[i].Active && parcels[i].OffsetEastM > maxEast)
            {
                maxEast = parcels[i].OffsetEastM;
                southAtMaxEast = parcels[i].OffsetNorthM;
            }
        }
        Assert.True(maxEast > 1400.0, $"Expected easternmost parcel > 1400 m, got {maxEast:F1} m");
        Assert.True(southAtMaxEast < 0.0, $"Expected clockwise Ekman veering (-N for +E wind), got N={southAtMaxEast:F1} m");
    }

    [Fact]
    public void WarmStartReproducesDevelopedCloudForLateJoiningMultiplayerPeers()
    {
        var lateJoin = new StrategicPlumeSimulation();
        StrategicPlumeAnchor[] anchors = [MakeAnchor(targetHeightM: 2200.0, remainingSec: 420.0, elapsedSec: 180.0)];

        lateJoin.SyncAnchors(anchors, windEastMs: 10.0, windNorthMs: 4.0);
        ref readonly StrategicPlumeState st = ref lateJoin.GetPlume(0);

        Assert.True(st.LiveParcelCount >= 24, $"Expected warm-started cloud to populate many parcels, got {st.LiveParcelCount}");
        Assert.True(st.PeakPlumeAltM > 850.0, $"Expected warm-started peak height > 850 m, got {st.PeakPlumeAltM:F1} m");
        Assert.True(st.MaxDownwindDriftM > 900.0, $"Expected warm-started downwind trail > 900 m, got {st.MaxDownwindDriftM:F1} m");
    }

    [Fact]
    public void FireSurgeBoostsFlameIntensityAndExtinguishedSourcePreservesDriftingSmoke()
    {
        var sim = new StrategicPlumeSimulation();
        ulong key = StrategicPlumeSimulation.MakeDynamicSourceKey(1u, 777UL);
        int slot = sim.UpsertDynamicSource(
            key,
            HazardPlumeKind.OilyBlack,
            new Vec3(1000.0, 2000.0, 30.0),
            targetHeightM: 1900.0,
            fireRadiusM: 14.0,
            durationSec: 12.0,
            intensity01: 0.7,
            seed: 42u,
            windEastMs: 9.0,
            windNorthMs: 0.0);
        Assert.True(slot >= 0);

        sim.Step(5.0, 9.0, 0.0);
        double fireBefore = sim.GetPlume(slot).FireIntensity01;
        sim.NotifyFireSurge(key, 9.0, 0.0, strength01: 1.4);
        sim.Step(0.1, 9.0, 0.0);
        double fireAfter = sim.GetPlume(slot).FireIntensity01;
        Assert.True(fireAfter >= fireBefore, $"Expected fire surge to sustain or increase intensity ({fireBefore:F3} -> {fireAfter:F3})");

        // Advance past the 12 s burn duration: fire extinguishes, but existing airborne parcels continue drifting downwind.
        for (int i = 0; i < 20; i++)
        {
            sim.Step(0.5, 9.0, 0.0); // total ~15 s
        }
        Assert.Equal(0.0, sim.GetPlume(slot).FireIntensity01);
        Assert.True(sim.GetPlume(slot).Active, "Airborne smoke parcels must remain visible while drifting out.");
        Assert.True(sim.GetPlume(slot).LiveParcelCount > 0);
    }

    [Fact]
    public void Simulation_IsBitDeterministicAndAllocatesZeroBytesPerTick()
    {
        var a = new StrategicPlumeSimulation();
        var b = new StrategicPlumeSimulation();
        StrategicPlumeAnchor[] anchors =
        [
            MakeAnchor(facilityId: 2004, compIndex: 1, targetHeightM: 2600.0),
            MakeAnchor(facilityId: 2002, compIndex: 0, kind: HazardPlumeKind.GreyCordite, targetHeightM: 1850.0),
        ];

        a.SyncAnchors(anchors, 7.5, -3.2);
        b.SyncAnchors(anchors, 7.5, -3.2);

        // Warm up JIT and ring buffers.
        for (int i = 0; i < 30; i++)
        {
            a.Step(0.05, 7.5, -3.2);
            b.Step(0.05, 7.5, -3.2);
        }

        long allocated = AllocationProbe.MinAllocatedBytes(() =>
        {
            a.SyncAnchors(anchors, 7.5, -3.2);
            for (int i = 0; i < 40; i++)
            {
                a.Step(0.05, 7.5, -3.2);
            }
        });
        Assert.Equal(0L, allocated);

        // Verify bit-for-bit determinism between identical fresh runs.
        var c = new StrategicPlumeSimulation();
        var d = new StrategicPlumeSimulation();
        c.SyncAnchors(anchors, 7.5, -3.2);
        d.SyncAnchors(anchors, 7.5, -3.2);
        for (int i = 0; i < 120; i++)
        {
            c.Step(0.1, 7.5, -3.2);
            d.Step(0.1, 7.5, -3.2);
        }

        for (int s = 0; s < 2; s++)
        {
            Assert.Equal(c.GetPlume(s).PeakPlumeAltM, d.GetPlume(s).PeakPlumeAltM);
            Assert.Equal(c.GetPlume(s).MaxDownwindDriftM, d.GetPlume(s).MaxDownwindDriftM);
            ReadOnlySpan<StrategicSmokeParcel> pc = c.GetParcels(s);
            ReadOnlySpan<StrategicSmokeParcel> pd = d.GetParcels(s);
            for (int p = 0; p < pc.Length; p++)
            {
                Assert.Equal(pc[p].Active, pd[p].Active);
                Assert.Equal(pc[p].OffsetEastM, pd[p].OffsetEastM);
                Assert.Equal(pc[p].OffsetNorthM, pd[p].OffsetNorthM);
                Assert.Equal(pc[p].OffsetAltM, pd[p].OffsetAltM);
                Assert.Equal(pc[p].CurrentRadiusM, pd[p].CurrentRadiusM);
            }
        }
    }
}
