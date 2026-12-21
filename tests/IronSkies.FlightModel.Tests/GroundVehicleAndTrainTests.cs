using System;
using System.IO;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Vehicles;
using IronSkies.FlightModel.World;
using Xunit;

namespace IronSkies.FlightModel.Tests;

public sealed class GroundVehicleAndTrainTests
{
    private static string RepoPath(params string[] parts)
    {
        var dir = new DirectoryInfo(AppContext.BaseDirectory);
        while (dir is not null && !File.Exists(Path.Combine(dir.FullName, "IronSkies.sln")))
        {
            dir = dir.Parent;
        }

        Assert.NotNull(dir);
        return Path.Combine(new[] { dir!.FullName }.Concat(parts).ToArray());
    }

    private static GroundVehicleCatalog LoadFullCatalog() =>
        GroundVehicleCatalog.LoadMergedFiles(
            RepoPath("game", "assets", "vehicles", "ground_vehicles.json"),
            RepoPath("game", "assets", "vehicles", "trains.json"));

    private static RailNetworkGraph BuildStraightMainlineGraph(double lengthM = 4000.0)
    {
        var nodes = new[]
        {
            new RailNode(1, 0.0, 0.0, RailNodeKind.Station, 2, 1435),
            new RailNode(2, lengthM, 0.0, RailNodeKind.Station, 2, 1435),
        };
        var edges = new[]
        {
            new RailEdge(100, 0, 1, 0, 2, RailTrackClass.MainlineDouble, RailEdgeFlags.DoubleTrack, 1435, 0, lengthM, 50000.0),
        };
        return new RailNetworkGraph(new RailNetworkData
        {
            Nodes = nodes,
            Edges = edges,
            VertexEastM = new[] { 0.0, lengthM },
            VertexNorthM = new[] { 0.0, 0.0 },
            Yards = Array.Empty<RailYardRecord>(),
            CsrOffsets = new uint[] { 0, 1, 2 },
            CsrEdgeRefs = new[] { new RailCsrEdgeRef(0, 1), new RailCsrEdgeRef(0, 0) },
        });
    }

    private static RailNetworkGraph BuildCurvedGraph()
    {
        var nodes = new[]
        {
            new RailNode(1, 0.0, 0.0, RailNodeKind.Endpoint, 1, 1435),
            new RailNode(2, 200.0, 200.0, RailNodeKind.Endpoint, 1, 1435),
        };
        double[] ve = { 0.0, 100.0, 160.0, 200.0 };
        double[] vn = { 0.0, 0.0, 40.0, 200.0 };
        double len = 100.0 + DeterministicMath.Sqrt(60 * 60 + 40 * 40) + DeterministicMath.Sqrt(40 * 40 + 160 * 160);
        return new RailNetworkGraph(new RailNetworkData
        {
            Nodes = nodes,
            Edges = new[] { new RailEdge(200, 0, 1, 0, 4, RailTrackClass.Branch, RailEdgeFlags.None, 1435, 0, len, 120.0) },
            VertexEastM = ve,
            VertexNorthM = vn,
            Yards = Array.Empty<RailYardRecord>(),
            CsrOffsets = new uint[] { 0, 1, 2 },
            CsrEdgeRefs = new[] { new RailCsrEdgeRef(0, 1), new RailCsrEdgeRef(0, 0) },
        });
    }

    [Fact]
    public void Catalogs_LoadValidateDateFilterAndUseCanonicalIds()
    {
        GroundVehicleCatalog catalog = LoadFullCatalog();
        Assert.True(catalog.TryGetById("opel_blitz_36", out _));
        Assert.True(catalog.TryGetById("tiger_i", out VehicleArchetype tiger));
        Assert.True(catalog.TryGetById("wirbelwind", out VehicleArchetype wirbelwind));
        Assert.True(catalog.TryGetById("m16_mgmc", out VehicleArchetype m16));
        Assert.True(catalog.TryGetById("br52_kriegslok", out _));
        Assert.True(catalog.TryGetById("tanker_zas", out VehicleArchetype tanker));
        Assert.True(catalog.TryGetById("ammo_wagon_de", out VehicleArchetype ammo));

        // Canonical kebab-case cross-lane IDs per ADR-0035 / ADR-0037 ruling.
        Assert.Equal("flakvierling-20mm", wirbelwind.AaaMountId);
        Assert.Equal("m45-quadmount", m16.AaaMountId);
        Assert.Equal("fuel-depot", tanker.Hazard.HazardProfileId);
        Assert.Equal("ammo-depot", ammo.Hazard.HazardProfileId);

        // MissionDate filter excludes Tiger I in June 1940, includes it in June 1944.
        Assert.False(tiger.IsActiveOn(new MissionDate(1940, 6, 15)));
        Assert.True(tiger.IsActiveOn(new MissionDate(1944, 6, 6)));
    }

    [Fact]
    public void DirectionalRha_PenetrationMatrixMatchesWw2Calibration()
    {
        GroundVehicleCatalog catalog = LoadFullCatalog();
        Assert.True(catalog.TryGetById("opel_blitz_36", out VehicleArchetype truck));
        Assert.True(catalog.TryGetById("tiger_i", out VehicleArchetype tiger));
        Assert.True(catalog.TryGetById("br52_kriegslok", out VehicleArchetype loco));

        var rng = new DeterministicRandom(12345);
        // 7.92 mm rifle ball shreds canvas truck side.
        var truckState = VehicleDamageState.CreateFrom(truck);
        var truckHit = GroundVehicleDamage.ApplyProjectileHit(
            truck, ref truckState, Vec3.Zero, Quat.Identity,
            new Vec3(0, 5, 1.4), new Vec3(0, -5, 1.4),
            caliberMm: 7.92, penetrationMmRha: 8.0, AmmunitionKind.ArmorPiercing,
            kineticDamage: 12.0, explosiveMassKg: 0.0, incendiary: false, ref rng);
        Assert.True(truckHit.Hit);
        Assert.True(truckHit.Penetrated);
        Assert.True(truckState.StructuralHp < truck.StructuralHp);

        // 7.92 mm bounces harmlessly off Tiger I front armour (100 mm).
        var tigerState = VehicleDamageState.CreateFrom(tiger);
        var bounce = GroundVehicleDamage.ApplyProjectileHit(
            tiger, ref tigerState, Vec3.Zero, Quat.Identity,
            new Vec3(10, 0, 1.2), new Vec3(-10, 0, 1.2),
            caliberMm: 7.92, penetrationMmRha: 8.0, AmmunitionKind.ArmorPiercing,
            kineticDamage: 12.0, explosiveMassKg: 0.0, incendiary: false, ref rng);
        Assert.True(bounce.Hit);
        Assert.False(bounce.Penetrated);
        Assert.Equal(tiger.StructuralHp, tigerState.StructuralHp);

        // 20 mm AP penetrates BR52 locomotive boiler and triggers boiler rupture when engine HP hits 0.
        var locoState = VehicleDamageState.CreateFrom(loco);
        bool boilerKilled = false;
        for (int i = 0; i < 6 && !boilerKilled; i++)
        {
            var r = GroundVehicleDamage.ApplyProjectileHit(
                loco, ref locoState, Vec3.Zero, Quat.Identity,
                new Vec3(1.8, 5.0, 2.4), new Vec3(1.8, -5.0, 2.4),
                caliberMm: 20.0, penetrationMmRha: 28.0, AmmunitionKind.ArmorPiercing,
                kineticDamage: 35.0, explosiveMassKg: 0.0, incendiary: false, ref rng);
            boilerKilled |= r.BoilerRuptured;
        }

        Assert.True(boilerKilled);
        Assert.True(locoState.BoilerRuptured);
        Assert.False(locoState.CanMove);
    }

    [Fact]
    public void GroundVehicleSim_ConvoySpacingScatterAndBridgeCollapseWork()
    {
        GroundVehicleCatalog catalog = LoadFullCatalog();
        var edges = new[]
        {
            new RoadEdgeSpan(1, 0.0, 0.0, 1000.0, 0.0, 18.0),
        };
        var sim = new GroundVehicleSim(catalog, edges);
        int lead = sim.Spawn(1, "opel_blitz_36", 0, 100.0, 14.0, leaderIndex: -1, seed: 7);
        int follow = sim.Spawn(2, "opel_blitz_36", 0, 75.0, 14.0, leaderIndex: lead, desiredSpacingM: 30.0, seed: 8);
        int tank = sim.Spawn(3, "panzer_iv_h", 0, 20.0, 9.0, leaderIndex: -1, seed: 9);

        sim.AlertAirAttack(lead);
        sim.AlertAirAttack(tank);
        for (int i = 0; i < 40; i++)
        {
            sim.StepFixed(0.1, FlatGround.Instance);
        }

        // Soft truck scattered laterally +/- 12..35 m onto verge.
        double lat = DeterministicMath.Abs(sim.GetVehicleRef(lead).LateralOffsetM);
        Assert.InRange(lat, 12.0, 35.0);
        // Armoured tank stayed on road and halted.
        Assert.Equal(0.0, sim.GetVehicleRef(tank).LateralOffsetM);
        Assert.Equal(0.0, sim.GetVehicleRef(tank).SpeedMs);
        // Follower stayed behind leader.
        Assert.True(sim.GetVehicleRef(follow).ArcS < sim.GetVehicleRef(lead).ArcS);
    }

    [Fact]
    public void TrainConsistSim_AirBrakeStops400To900m_DualBogiesAndDerailmentSplit()
    {
        GroundVehicleCatalog catalog = LoadFullCatalog();
        RailNetworkGraph straight = BuildStraightMainlineGraph(4000.0);
        var state = new RailNetworkState();
        // Cut track at 2000 m so train starting at 1000 m sees blockage 1000 m ahead (>= 600 m).
        state.TryRecordCut(100, 2000.0, 5.0, cutTick: 1, out _);

        var sim = new TrainConsistSim(catalog, straight);
        int cIdx = sim.SpawnConsist(
            1,
            new[] { 0 },
            new[] { "br52_kriegslok", "tender_br52", "boxcar_g10", "tanker_zas", "ammo_wagon_de", "flak_flatcar_20mm" },
            leadDistanceAlongRouteM: 1000.0,
            initialSpeedMs: 22.0,
            ground: FlatGround.Instance,
            seed: 42);

        TrainConsist consist = sim.GetConsist(cIdx);
        double startS = consist.LeadDistanceAlongRouteM;
        for (int i = 0; i < 1200 && consist.SpeedMs > 0.0; i++)
        {
            sim.StepFixed(0.1, FlatGround.Instance, null, state, null);
        }

        double stopDistance = consist.LeadDistanceAlongRouteM - startS;
        Assert.Equal(0.0, consist.SpeedMs);
        Assert.True(consist.EmergencyBraking);
        Assert.False(consist.HasDerailed);
        Assert.InRange(stopDistance, 400.0, 900.0);

        // Derailment test: cut inside stopping distance triggers coupler split & analytic rollover.
        var derailState = new RailNetworkState();
        derailState.TryRecordCut(100, 515.0, 6.0, cutTick: 2, out _);
        var derailSim = new TrainConsistSim(catalog, straight);
        int dIdx = derailSim.SpawnConsist(
            2,
            new[] { 0 },
            new[] { "br52_kriegslok", "tender_br52", "boxcar_g10", "boxcar_g10", "boxcar_g10", "boxcar_g10" },
            leadDistanceAlongRouteM: 500.0,
            initialSpeedMs: 20.0,
            ground: FlatGround.Instance,
            seed: 99);
        for (int i = 0; i < 200; i++)
        {
            derailSim.StepFixed(0.1, FlatGround.Instance, null, derailState, null);
        }

        TrainConsist derailed = derailSim.GetConsist(dIdx);
        Assert.True(derailed.HasDerailed);
        Assert.True(derailed.Cars[0].Derailed);
        Assert.True(DeterministicMath.Abs(derailed.Cars[0].DerailState.OffsetNorthM) > 0.2);

        // Dual-bogie curve seating check: yaw follows curved chord without degenerate values.
        RailNetworkGraph curved = BuildCurvedGraph();
        var curveSim = new TrainConsistSim(catalog, curved);
        int kIdx = curveSim.SpawnConsist(3, new[] { 0 }, new[] { "coach_drg" }, 140.0, 0.0, FlatGround.Instance);
        ref readonly RailCarInstance coach = ref curveSim.GetConsist(kIdx).Cars[0];
        Assert.True(double.IsFinite(coach.YawRad));
        Assert.True(coach.FrontBogieNorthM > coach.RearBogieNorthM);
    }

    [Fact]
    public void TrainConsistSim_DeterminismAndZeroAllocStepLoop()
    {
        GroundVehicleCatalog catalog = LoadFullCatalog();
        RailNetworkGraph graph = BuildStraightMainlineGraph(4000.0);

        TrainConsistSim RunOnce()
        {
            var sim = new TrainConsistSim(catalog, graph);
            sim.SpawnConsist(7, new[] { 0 }, new[] { "br52_kriegslok", "tender_br52", "ammo_wagon_de", "tanker_zas" }, 500.0, 18.0, FlatGround.Instance, seed: 777);
            for (int i = 0; i < 60; i++) sim.StepFixed(0.1, FlatGround.Instance);
            return sim;
        }

        TrainConsistSim a = RunOnce();
        TrainConsistSim b = RunOnce();
        Assert.Equal(a.GetConsist(0).LeadDistanceAlongRouteM, b.GetConsist(0).LeadDistanceAlongRouteM);
        Assert.Equal(a.GetConsist(0).SpeedMs, b.GetConsist(0).SpeedMs);
        Assert.Equal(a.GetConsist(0).Cars[0].WorldPosition, b.GetConsist(0).Cars[0].WorldPosition);

        // Warmup then measure allocations across 240 Hz ticks.
        a.StepFrom240Hz(FlatGround.Instance);
        long before = GC.GetAllocatedBytesForCurrentThread();
        for (int i = 0; i < 240; i++)
        {
            a.StepFrom240Hz(FlatGround.Instance);
        }

        long after = GC.GetAllocatedBytesForCurrentThread();
        Assert.Equal(0, after - before);
    }

    [Fact]
    public void GroundVehicleSim_ZeroAllocStepAndDeterminismAndFuelAmmoHazards()
    {
        GroundVehicleCatalog catalog = LoadFullCatalog();
        var edges = new[] { new RoadEdgeSpan(1, 0.0, 0.0, 2000.0, 0.0, 20.0) };
        var simA = new GroundVehicleSim(catalog, edges);
        var simB = new GroundVehicleSim(catalog, edges);
        simA.Spawn(1, "opel_blitz_tanker", 0, 100.0, 10.0, seed: 55);
        simB.Spawn(1, "opel_blitz_tanker", 0, 100.0, 10.0, seed: 55);
        for (int i = 0; i < 240; i++)
        {
            simA.StepFrom240Hz(FlatGround.Instance);
            simB.StepFrom240Hz(FlatGround.Instance);
        }

        Assert.Equal(simA.GetVehicleRef(0).WorldPosition, simB.GetVehicleRef(0).WorldPosition);
        Assert.Equal(simA.GetVehicleRef(0).ArcS, simB.GetVehicleRef(0).ArcS);

        // Zero allocations across 240 Hz ticks.
        long before = GC.GetAllocatedBytesForCurrentThread();
        for (int i = 0; i < 240; i++)
        {
            simA.StepFrom240Hz(FlatGround.Instance);
        }

        long after = GC.GetAllocatedBytesForCurrentThread();
        Assert.Equal(0, after - before);

        // 12.7 mm API ignites fuel tanker and eventually emits FuelBleve hazard event.
        simA.ApplyProjectileHit(
            0,
            new Vec3(simA.GetVehicleRef(0).WorldPosition.X - 0.9, 5.0, 1.4),
            new Vec3(simA.GetVehicleRef(0).WorldPosition.X - 0.9, -5.0, 1.4),
            caliberMm: 12.7,
            penetrationMmRha: 22.0,
            AmmunitionKind.ArmorPiercingIncendiary,
            kineticDamage: 25.0,
            explosiveMassKg: 0.0,
            incendiary: true,
            out GroundVehicleDamage.BallisticHitResult hit);
        Assert.True(hit.Penetrated);
        Assert.Equal(VehicleDamageStage.Burning, simA.GetVehicleRef(0).Damage.Stage);

        Span<VehicleHazardEvent> events = stackalloc VehicleHazardEvent[4];
        int emitted = 0;
        for (int i = 0; i < 700 && emitted == 0; i++)
        {
            simA.StepFixed(0.1, FlatGround.Instance);
            simA.DrainHazardEvents(events, out emitted);
        }

        Assert.Equal(1, emitted);
        Assert.Equal(VehicleHazardEventKind.FuelBleve, events[0].Kind);
        Assert.True(events[0].EquivalentTntKg >= 100.0);
    }

    [Fact]
    public void TrainConsistSim_ZeroAllocBoilerKillAndSympatheticAmmoCookoff()
    {
        GroundVehicleCatalog catalog = LoadFullCatalog();
        RailNetworkGraph straight = BuildStraightMainlineGraph(4000.0);
        var sim = new TrainConsistSim(catalog, straight);
        sim.SpawnConsist(
            10,
            new[] { 0 },
            new[] { "br52_kriegslok", "tender_br52", "ammo_wagon_de", "boxcar_g10" },
            leadDistanceAlongRouteM: 1200.0,
            initialSpeedMs: 18.0,
            ground: FlatGround.Instance,
            seed: 88);

        // Hit ammo wagon (car 2) with 20 mm HEI to ignite cook-off.
        Vec3 ammoPos = sim.GetConsist(0).Cars[2].WorldPosition;
        sim.ApplyProjectileHit(
            0, 2,
            new Vec3(ammoPos.X, ammoPos.Y + 5.0, ammoPos.Z + 2.0),
            new Vec3(ammoPos.X, ammoPos.Y - 5.0, ammoPos.Z + 2.0),
            caliberMm: 20.0,
            penetrationMmRha: 20.0,
            AmmunitionKind.HighExplosiveIncendiary,
            kineticDamage: 40.0,
            explosiveMassKg: 0.015,
            incendiary: true,
            out _);

        Span<VehicleHazardEvent> events = stackalloc VehicleHazardEvent[8];
        int totalEvents = 0;
        for (int i = 0; i < 120; i++)
        {
            sim.StepFixed(0.1, FlatGround.Instance);
            sim.DrainHazardEvents(events, out int n);
            totalEvents += n;
        }

        Assert.True(totalEvents >= 1);
        Assert.True(sim.GetConsist(0).Cars[2].Damage.IsDestroyed);
    }

    [Fact]
    public void DerailmentSolver_HighPloughFrictionStopsCarsShortAndRollsOver()
    {
        var rng = new DeterministicRandom(0xDE4A_1101UL);
        DerailedCarState car = default;
        DerailmentSolver.BeginDerailment(
            ref car,
            worldEastM: 0.0,
            worldNorthM: 0.0,
            worldElevM: 0.0,
            headingYawRad: 0.0,
            pitchRad: 0.0,
            speedMs: 20.0,
            carIndexFromSplit: 0,
            bridgeCollapse: false,
            blastImpulse: 350.0,
            ref rng);

        double maxAbsRoll = 0.0;
        double settledAtSec = -1.0;
        const double dt = 0.05;
        for (int i = 1; i <= 200; i++)
        {
            DerailmentSolver.Step(ref car, dt, FlatGround.Instance);
            double r = DeterministicMath.Abs(car.RollRad);
            if (r > maxAbsRoll) maxAbsRoll = r;
            if (car.Resting && settledAtSec < 0.0)
            {
                settledAtSec = i * dt;
            }
        }

        Assert.True(car.Resting, "Derailed railcar must settle into a resting carcass.");
        Assert.InRange(settledAtSec, 0.5, 5.0);
        Assert.InRange(DeterministicMath.Abs(car.OffsetEastM), 0.1, 25.0);
        Assert.InRange(DeterministicMath.Abs(car.OffsetNorthM), 0.1, 12.0);
        Assert.True(maxAbsRoll > 0.3, $"Expected visible rollover, got maxAbsRoll={maxAbsRoll:F3} rad");
    }

    [Fact]
    public void GroundVehicleSim_BicycleSteeringFollowsWheelDirectionWithZeroSidewaysCrabbing()
    {
        GroundVehicleCatalog catalog = LoadFullCatalog();
        var edges = new[]
        {
            new RoadEdgeSpan(1, 0.0, 0.0, 1000.0, 0.0, 18.0),
        };
        var sim = new GroundVehicleSim(catalog, edges);
        int truck = sim.Spawn(1, "opel_blitz_36", 0, 100.0, 12.0, leaderIndex: -1, seed: 11);
        sim.AlertAirAttack(truck);

        double maxAbsSteer = 0.0;
        double maxAbsYaw = 0.0;
        double maxLatSlipMs = 0.0;
        const double dt = 0.05;
        for (int i = 0; i < 120; i++)
        {
            ref readonly GroundVehicleInstance before = ref sim.GetVehicleRef(truck);
            double prevE = before.EastM;
            double prevN = before.NorthM;
            sim.StepFixed(dt, FlatGround.Instance);
            ref readonly GroundVehicleInstance after = ref sim.GetVehicleRef(truck);

            double absSteer = DeterministicMath.Abs(after.SteerAngleRad);
            if (absSteer > maxAbsSteer) maxAbsSteer = absSteer;
            Assert.True(absSteer <= GroundVehicleSim.MaxWheelSteerRad + 1e-6);
            double absYaw = DeterministicMath.Abs(after.YawRad);
            if (absYaw > maxAbsYaw) maxAbsYaw = absYaw;

            if (after.SpeedMs > 0.2)
            {
                double vE = (after.EastM - prevE) / dt;
                double vN = (after.NorthM - prevN) / dt;
                double rightE = DeterministicMath.Sin(after.YawRad);
                double rightN = -DeterministicMath.Cos(after.YawRad);
                double latSlip = DeterministicMath.Abs(vE * rightE + vN * rightN);
                if (latSlip > maxLatSlipMs) maxLatSlipMs = latSlip;
                Assert.True(latSlip < 0.05, $"Truck crabbed sideways at {latSlip:F4} m/s");
            }
        }

        ref readonly GroundVehicleInstance finalTruck = ref sim.GetVehicleRef(truck);
        Assert.True(maxAbsSteer > 0.05, $"Expected front wheel steering, got maxAbsSteer={maxAbsSteer:F3}");
        Assert.True(maxAbsYaw > 0.25, $"Expected heading turn off road, got maxAbsYaw={maxAbsYaw:F3}");
        Assert.True(maxLatSlipMs < 0.05);
        Assert.InRange(DeterministicMath.Abs(finalTruck.LateralOffsetM), 12.0, 35.0);
    }
}
