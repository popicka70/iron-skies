using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Tests;

public sealed class BombBayStateTests
{
    private const double Dt = 1.0 / 240.0;

    private sealed class FlatGround : IGroundSurface
    {
        public double HeightAt(double eastMeters, double northMeters) => 0.0;
    }

    private static AircraftDefinition LoadAircraft(string id) =>
        AircraftLoader.LoadFromDirectory(Path.Combine(AppContext.BaseDirectory, "aircraft", id));

    private static Dictionary<string, StoreDefinition> LoadStores() =>
        StoreLoader.LoadFromDirectory(Path.Combine(AppContext.BaseDirectory, "stores"))
            .ToDictionary(s => s.Id, StringComparer.Ordinal);

    private static BombBaySpec B17BaySpec() => new()
    {
        Style = BombBayStyle.Clamshell,
        ZMin = -1.55,
        ZMax = 2.55,
        HalfWidth = 0.72,
        BottomY = -2.18,
        TopY = -0.60,
        TransitSeconds = 10.0,
        OpenDragAreaM2 = 1.45,
        PitchMomentCue = -0.008,
    };

    [Fact]
    public void BombBayState_TransitAndDragScaleLinearly()
    {
        var bay = new BombBayState();
        bay.Configure(B17BaySpec());
        Assert.True(bay.HasBay);
        Assert.False(bay.IsOpenForRelease);
        Assert.Equal(0.0, bay.CurrentDragAreaM2, 9);

        bay.SetTargetOpen(true);
        for (int i = 0; i < 240 * 5; i++) bay.Step(Dt);
        Assert.Equal(0.5, bay.OpenFraction, 3);
        Assert.Equal(0.725, bay.CurrentDragAreaM2, 3);
        Assert.False(bay.IsOpenForRelease);

        for (int i = 0; i < 240 * 4; i++) bay.Step(Dt);
        Assert.Equal(0.90, bay.OpenFraction, 3);
        bay.Step(Dt); // avoid 2160 * (1/2400) = 0.8999999999999996 IEEE rounding just below 0.90
        Assert.True(bay.IsOpenForRelease);

        for (int i = 0; i < 240 * 2; i++) bay.Step(Dt);
        Assert.Equal(1.0, bay.OpenFraction, 6);
        Assert.Equal(1.45, bay.CurrentDragAreaM2, 6);
    }

    [Fact]
    public void OpenBombBay_AddsCruiseDragPenaltyOnB17G()
    {
        AircraftDefinition def = LoadAircraft("b17g");
        var closedSim = new AircraftSimulator(def, AircraftState.CreateAirborne(def, 5000.0, 105.0));
        var openSim = new AircraftSimulator(def, AircraftState.CreateAirborne(def, 5000.0, 105.0));
        var spec = new BombingSpec
        {
            BombBay = new BombBaySpec
            {
                Style = BombBayStyle.Clamshell,
                ZMin = -1.55,
                ZMax = 2.55,
                HalfWidth = 0.72,
                BottomY = -2.18,
                TopY = -0.60,
                TransitSeconds = 10.0,
                OpenDragAreaM2 = 1.45,
                PitchMomentCue = 0.0, // isolate pure open-bay parasite drag delta
            },
        };
        closedSim.ConfigureBombing(spec);
        openSim.ConfigureBombing(spec);
        openSim.BombBay.SetOpenImmediate(1.0);

        var controls = new Controls(Throttle: 0.70, GearDown: 0.0, Radiator: 0.4, Mixture: 0.85);
        for (int i = 0; i < 240 * 10; i++)
        {
            closedSim.Step(controls, Dt);
            openSim.Step(controls, Dt);
        }

        Assert.True(openSim.Telemetry.SpeedMs < closedSim.Telemetry.SpeedMs - 1.0,
            $"Open bay should slow B-17G: closed={closedSim.Telemetry.SpeedMs:F2} open={openSim.Telemetry.SpeedMs:F2}");
    }

    [Fact]
    public void ReleaseInterlock_BlocksInternalBelow90AndAllowsExternal()
    {
        var loadout = new LoadoutDefinition
        {
            Name = "mixed",
            ReleaseMode = ReleaseMode.Salvo,
            Stations =
            [
                new StoreStation { StoreId = "an-m64-500", Count = 2, PositionBody = new Vec3(0.0, 0.0, 0.8), Internal = true },
                new StoreStation { StoreId = "an-m64-500", Count = 1, PositionBody = new Vec3(0.0, 2.0, 0.8), Internal = false },
            ],
        };
        var sys = new StoreSystem(loadout, LoadStores());
        sys.ConfigureBombBay(true);
        sys.SetBayOpenFraction(0.89);
        var ground = new FlatGround();

        sys.Step(true, false, Quat.Identity, new Vec3(0, 0, 1000), new Vec3(0, 90, 0), ground, Dt);
        Assert.Equal(2, sys.StationRemainingAt(0)); // internal blocked at 0.89
        Assert.Equal(0, sys.StationRemainingAt(1)); // external dropped independently

        sys.Step(false, false, Quat.Identity, new Vec3(0, 0, 1000), new Vec3(0, 90, 0), ground, Dt);
        sys.SetBayOpenFraction(0.90);
        sys.Step(true, false, Quat.Identity, new Vec3(0, 0, 1000), new Vec3(0, 90, 0), ground, Dt);
        Assert.Equal(0, sys.StationRemainingAt(0)); // internal drops at >= 0.90
    }

    [Fact]
    public void JettisonWithClosedBay_DropsExternalImmediatelyAndAutoOpensBayForInternal()
    {
        AircraftDefinition def = LoadAircraft("b17g");
        var loadout = new LoadoutDefinition
        {
            Name = "mixed-jettison",
            Stations =
            [
                new StoreStation { StoreId = "an-m64-500", Count = 2, PositionBody = new Vec3(0.0, 0.0, 0.8), Internal = true },
                new StoreStation { StoreId = "an-m64-500", Count = 1, PositionBody = new Vec3(0.0, 2.0, 0.8), Internal = false },
            ],
        };
        var sim = new AircraftSimulator(def, AircraftState.CreateAirborne(def, 3000.0, 100.0), loadout: loadout, storeCatalogue: LoadStores());
        sim.ConfigureBombing(new BombingSpec
        {
            BombBay = new BombBaySpec
            {
                Style = BombBayStyle.Clamshell,
                ZMin = -1.5, ZMax = 2.5, HalfWidth = 0.7, BottomY = -2.0, TopY = -0.5,
                TransitSeconds = 2.0, OpenDragAreaM2 = 1.45,
            },
        });

        sim.Step(new Controls(Jettison: true, GearDown: 0.0, Throttle: 0.7), Dt);
        Assert.Equal(0, sim.Stores.StationRemainingAt(1));
        Assert.Equal(2, sim.Stores.StationRemainingAt(0));
        Assert.True(sim.Stores.HasPendingInternalJettison);

        for (int i = 0; i < 240 * 3; i++)
        {
            sim.Step(new Controls(GearDown: 0.0, Throttle: 0.7), Dt);
        }

        Assert.Equal(0, sim.Stores.RemainingStores);
        Assert.False(sim.Stores.HasPendingInternalJettison);
        Assert.True(sim.BombBay.OpenFraction >= BombBayState.ReleaseInterlockThreshold);
    }

    [Fact]
    public void RuntimeSelectors_CycleAndClampCorrectly()
    {
        var loadout = new LoadoutDefinition
        {
            Name = "sel-test",
            ReleaseMode = ReleaseMode.Single,
            ReleaseIntervalSeconds = 0.50,
            Stations =
            [
                new StoreStation { StoreId = "an-m64-500", Count = 1, PositionBody = Vec3.Zero, Internal = true },
                new StoreStation { StoreId = "an-m64-500", Count = 1, PositionBody = new Vec3(0, 2, 0), Internal = false },
            ],
        };
        var sys = new StoreSystem(loadout, LoadStores());

        Assert.Equal(ReleaseMode.Pairs, sys.CycleReleaseMode());
        Assert.Equal(ReleaseMode.Train, sys.CycleReleaseMode());
        Assert.Equal(ReleaseMode.Salvo, sys.CycleReleaseMode());
        Assert.Equal(ReleaseMode.Single, sys.CycleReleaseMode());

        Assert.Equal(0.10, sys.AdjustTrainInterval(-5.0), 9);
        Assert.Equal(2.50, sys.AdjustTrainInterval(+5.0), 9);

        Assert.Equal(BombFuzeMode.Safe, sys.CycleFuzeMode());
        Assert.Equal(BombFuzeMode.Instant, sys.CycleFuzeMode());
        Assert.Equal(BombFuzeMode.ShortDelay, sys.CycleFuzeMode());
        Assert.Equal(BombFuzeMode.LowLevel, sys.CycleFuzeMode());
        Assert.Equal(BombFuzeMode.Skip, sys.CycleFuzeMode());
        Assert.Equal(BombFuzeMode.Auto, sys.CycleFuzeMode());

        Assert.Equal(StationGroupFilter.InternalBay, sys.CycleStationGroup());
        Assert.Equal(StationGroupFilter.ExternalRacks, sys.CycleStationGroup());
        Assert.Equal(StationGroupFilter.All, sys.CycleStationGroup());

        // Legacy: without ConfigureBombBay(true), interlock is disabled.
        Assert.False(sys.BayInterlockEnabled);
        Assert.False(sys.IsBayInterlockActive);
        sys.Step(true, false, Quat.Identity, new Vec3(0, 0, 1000), new Vec3(0, 80, 0), new FlatGround(), Dt);
        Assert.Equal(1, sys.RemainingStores);
    }
}
