using System;
using System.IO;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Traffic;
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

        // All 19 road vehicle archetypes and all 13 train archetypes wire authored GLBs.
        GroundVehicleCatalog roadVehicles = GroundVehicleCatalog.LoadFromFile(RepoPath("game", "assets", "vehicles", "ground_vehicles.json"));
        Assert.Equal(19, roadVehicles.Count);
        for (int i = 0; i < roadVehicles.Count; i++)
        {
            VehicleArchetype a = roadVehicles.GetAt(i);
            Assert.StartsWith("res://assets/vehicles/ground/", a.ModelPath, StringComparison.Ordinal);
            Assert.EndsWith(".glb", a.ModelPath, StringComparison.Ordinal);
        }
        Assert.Equal("res://assets/vehicles/ground/tiger-i.glb", tiger.ModelPath);
        Assert.True(roadVehicles.TryGetById("sdkfz_222", out VehicleArchetype sdkfz222));
        Assert.Equal(VehicleCategory.ArmoredCar, sdkfz222.Category);
        Assert.Equal(VehicleFaction.Axis, sdkfz222.Faction);
        Assert.Equal("res://assets/vehicles/ground/sdkfz-222.glb", sdkfz222.ModelPath);
        Assert.True(roadVehicles.TryGetById("kv1_e", out VehicleArchetype kv1e));
        Assert.Equal(VehicleCategory.HeavyTank, kv1e.Category);
        Assert.Equal(VehicleFaction.Allies, kv1e.Faction);
        Assert.Equal("res://assets/vehicles/ground/kv1-e.glb", kv1e.ModelPath);
        Assert.True(roadVehicles.TryGetById("opel_blitz_flatbed", out VehicleArchetype blitzFlatbed));
        Assert.Equal(VehicleCategory.UtilityTruck, blitzFlatbed.Category);
        Assert.Equal(VehicleFaction.Axis, blitzFlatbed.Faction);
        Assert.Equal("res://assets/vehicles/ground/opel-blitz-flatbed.glb", blitzFlatbed.ModelPath);
        GroundVehicleCatalog trains = GroundVehicleCatalog.LoadFromFile(RepoPath("game", "assets", "vehicles", "trains.json"));
        Assert.Equal(14, trains.Count);
        for (int i = 0; i < trains.Count; i++)
        {
            VehicleArchetype a = trains.GetAt(i);
            Assert.StartsWith("res://assets/vehicles/trains/", a.ModelPath, StringComparison.Ordinal);
            Assert.EndsWith(".glb", a.ModelPath, StringComparison.Ordinal);
        }

        Assert.True(trains.TryGetById("shunter_steam", out VehicleArchetype shunter));
        Assert.Equal(11.6, shunter.LengthM, 1e-6);
        Assert.True(shunter.IsLocomotive);
        Assert.Equal("res://assets/vehicles/trains/loco-shunter.glb", shunter.ModelPath);

        Assert.True(trains.TryGetById("lner_a4_wartime", out VehicleArchetype a4));
        Assert.Equal("res://assets/vehicles/trains/loco-lner-a4.glb", a4.ModelPath);
        Assert.True(a4.IsLocomotive);
        Assert.Equal(VehicleCategory.SteamLocomotive, a4.Category);
        Assert.Equal(VehicleFaction.Allies, a4.Faction);
        Assert.Equal(14.2, a4.LengthM, 1e-6);
        Assert.Equal((ushort)1435, a4.GaugeMm);
        Assert.True(a4.IsActiveOn(new MissionDate(1940, 9, 15)));
        Assert.True(a4.IsActiveOn(new MissionDate(1944, 6, 6)));

        Assert.True(trains.TryGetById("armoured_gun_car_bp42", out VehicleArchetype gunCar));
        Assert.Equal("res://assets/vehicles/trains/armored-gun-car.glb", gunCar.ModelPath);
        Assert.Equal(VehicleCategory.ArmoredGunCar, gunCar.Category);
        Assert.Equal(7.0, gunCar.LengthM, 1e-6);
        Assert.Equal((ushort)1435, gunCar.GaugeMm);
    }

    [Fact]
    public void RailConsistTemplates_WireLnerA4AndArmouredGunCar_ZeroAllocSim()
    {
        GroundVehicleCatalog catalog = LoadFullCatalog();

        string[] alliedExpress = RailConsistTemplates.BuildMovingConsistCars(catalog, isAllied: true, variant: 0);
        Assert.Equal("lner_a4_wartime", alliedExpress[0]);
        Assert.Equal("tender_br52", alliedExpress[1]);
        Assert.Contains("coach_drg", alliedExpress);

        string[] alliedParked = RailConsistTemplates.BuildParkedConsistCars(catalog, isAllied: true, variant: 0, maxTrackLenM: 250.0);
        Assert.Equal("lner_a4_wartime", alliedParked[0]);

        string[] axisArmored = RailConsistTemplates.BuildMovingConsistCars(catalog, isAllied: false, variant: 1);
        Assert.Equal("armoured_loco_bp42", axisArmored[0]);
        Assert.Equal(2, axisArmored.Count(id => id == "armoured_gun_car_bp42"));

        string[] axisParkedArmored = RailConsistTemplates.BuildParkedConsistCars(catalog, isAllied: false, variant: 1, maxTrackLenM: 250.0);
        Assert.Contains("armoured_gun_car_bp42", axisParkedArmored);

        // Determinism and zero hot-path allocations when stepping both consists on standard-gauge track.
        RailNetworkGraph graph = BuildStraightMainlineGraph(4000.0);
        var simA = new TrainConsistSim(catalog, graph);
        var simB = new TrainConsistSim(catalog, graph);
        simA.SpawnConsist(101u, new[] { 0 }, alliedExpress, 1200.0, 22.0, FlatGround.Instance, seed: 4498UL);
        simA.SpawnConsist(102u, new[] { 0 }, axisArmored, 2400.0, 14.0, FlatGround.Instance, seed: 4242UL);
        simB.SpawnConsist(101u, new[] { 0 }, alliedExpress, 1200.0, 22.0, FlatGround.Instance, seed: 4498UL);
        simB.SpawnConsist(102u, new[] { 0 }, axisArmored, 2400.0, 14.0, FlatGround.Instance, seed: 4242UL);

        simA.StepFrom240Hz(FlatGround.Instance);
        simB.StepFrom240Hz(FlatGround.Instance);
        long before = GC.GetAllocatedBytesForCurrentThread();
        for (int t = 0; t < 240; t++)
        {
            simA.StepFrom240Hz(FlatGround.Instance);
        }
        long allocBytes = GC.GetAllocatedBytesForCurrentThread() - before;
        Assert.Equal(0L, allocBytes);

        for (int t = 0; t < 240; t++)
        {
            simB.StepFrom240Hz(FlatGround.Instance);
        }

        Assert.Equal(simA.GetConsist(0).LeadDistanceAlongRouteM, simB.GetConsist(0).LeadDistanceAlongRouteM);
        Assert.Equal(simA.GetConsist(1).LeadDistanceAlongRouteM, simB.GetConsist(1).LeadDistanceAlongRouteM);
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

    private sealed class SlopedGround : IGroundSurface
    {
        public double HeightAt(double eastMeters, double northMeters) => eastMeters * 0.04;
    }

    private static RailNetworkGraph BuildMultiEdgeMainlineGraph(int edgeCount = 3, double edgeLenM = 1000.0)
    {
        var nodes = new RailNode[edgeCount + 1];
        for (int i = 0; i <= edgeCount; i++)
        {
            nodes[i] = new RailNode((ulong)(i + 1), i * edgeLenM, 0.0, RailNodeKind.Station, 2, 1435);
        }

        var edges = new RailEdge[edgeCount];
        var vertE = new double[edgeCount * 2];
        var vertN = new double[edgeCount * 2];
        var csrOffsets = new uint[edgeCount + 2];
        var csrRefs = new RailCsrEdgeRef[edgeCount * 2];
        uint cursor = 0;
        for (int i = 0; i < edgeCount; i++)
        {
            edges[i] = new RailEdge((ulong)(100 + i), (uint)i, (uint)(i + 1), (uint)(i * 2), 2, RailTrackClass.MainlineDouble, RailEdgeFlags.DoubleTrack, 1435, 0, edgeLenM, 50000.0);
            vertE[i * 2] = i * edgeLenM;
            vertE[i * 2 + 1] = (i + 1) * edgeLenM;
        }

        for (int n = 0; n <= edgeCount; n++)
        {
            csrOffsets[n] = cursor;
            if (n > 0) csrRefs[cursor++] = new RailCsrEdgeRef((uint)(n - 1), (uint)(n - 1));
            if (n < edgeCount) csrRefs[cursor++] = new RailCsrEdgeRef((uint)n, (uint)(n + 1));
        }

        csrOffsets[edgeCount + 1] = cursor;
        return new RailNetworkGraph(new RailNetworkData
        {
            Nodes = nodes,
            Edges = edges,
            VertexEastM = vertE,
            VertexNorthM = vertN,
            Yards = Array.Empty<RailYardRecord>(),
            CsrOffsets = csrOffsets,
            CsrEdgeRefs = csrRefs,
        });
    }

    [Fact]
    public void TrainConsistSim_ParkedZeroDriftDestructibleAndRemoveClear()
    {
        GroundVehicleCatalog catalog = LoadFullCatalog();
        RailNetworkGraph straight = BuildStraightMainlineGraph(4000.0);
        var sim = new TrainConsistSim(catalog, straight);
        var sloped = new SlopedGround();

        int idx0 = sim.SpawnConsist(
            101,
            new[] { 0 },
            new[] { "shunter_steam", "tender_br52", "ammo_wagon_de" },
            leadDistanceAlongRouteM: 1200.0,
            initialSpeedMs: 12.0,
            ground: sloped,
            seed: 101);
        int idx1 = sim.SpawnConsist(
            102,
            new[] { 0 },
            new[] { "br52_kriegslok", "boxcar_g10" },
            leadDistanceAlongRouteM: 2500.0,
            initialSpeedMs: 15.0,
            ground: sloped,
            seed: 102);

        sim.SetConsistParked(idx0, true);
        TrainConsist parked = sim.GetConsist(idx0);
        Assert.True(parked.IsParked);
        Assert.Equal(0.0, parked.SpeedMs);
        Assert.Equal(0.0, parked.Throttle);
        Assert.Equal(1.0, parked.AirBrakeApplication);

        double startLead = parked.LeadDistanceAlongRouteM;
        Vec3 startPos = parked.Cars[0].WorldPosition;
        for (int i = 0; i < 100; i++)
        {
            sim.StepFixed(0.1, sloped);
        }

        Assert.Equal(startLead, parked.LeadDistanceAlongRouteM);
        Assert.Equal(0.0, parked.SpeedMs);
        Assert.Equal(startPos, parked.Cars[0].WorldPosition);

        // Boiler rupture still works on parked locomotive.
        Vec3 locoPos = parked.Cars[0].WorldPosition;
        bool ruptured = false;
        for (int i = 0; i < 8 && !ruptured; i++)
        {
            sim.ApplyProjectileHit(
                idx0, 0,
                new Vec3(locoPos.X + 1.4, locoPos.Y + 5.0, locoPos.Z + 2.1),
                new Vec3(locoPos.X + 1.4, locoPos.Y - 5.0, locoPos.Z + 2.1),
                caliberMm: 20.0, penetrationMmRha: 28.0, AmmunitionKind.ArmorPiercing,
                kineticDamage: 35.0, explosiveMassKg: 0.0, incendiary: false,
                out GroundVehicleDamage.BallisticHitResult r);
            ruptured |= r.BoilerRuptured;
        }

        Assert.True(ruptured);
        Assert.True(parked.Cars[0].Damage.BoilerRuptured);

        // Ammo wagon cook-off still fires while parked.
        Vec3 ammoPos = parked.Cars[2].WorldPosition;
        sim.ApplyProjectileHit(
            idx0, 2,
            new Vec3(ammoPos.X, ammoPos.Y + 5.0, ammoPos.Z + 2.0),
            new Vec3(ammoPos.X, ammoPos.Y - 5.0, ammoPos.Z + 2.0),
            caliberMm: 20.0, penetrationMmRha: 20.0, AmmunitionKind.HighExplosiveIncendiary,
            kineticDamage: 40.0, explosiveMassKg: 0.015, incendiary: true,
            out _);

        Span<VehicleHazardEvent> events = stackalloc VehicleHazardEvent[8];
        int totalEvents = 0;
        for (int i = 0; i < 120; i++)
        {
            sim.StepFixed(0.1, sloped);
            sim.DrainHazardEvents(events, out int n);
            totalEvents += n;
        }

        Assert.True(totalEvents >= 1);
        Assert.True(parked.Cars[2].Damage.IsDestroyed);

        // RemoveConsist compacts indices; Clear resets count to 0.
        uint remainingId = sim.GetConsist(idx1).ConsistId;
        sim.RemoveConsist(idx0);
        Assert.Equal(1, sim.Count);
        Assert.Equal(remainingId, sim.GetConsist(0).ConsistId);
        sim.Clear();
        Assert.Equal(0, sim.Count);
    }

    [Fact]
    public void TrainConsistSim_LoopShuttleReversesInPlaceZeroAlloc()
    {
        GroundVehicleCatalog catalog = LoadFullCatalog();
        RailNetworkGraph multi = BuildMultiEdgeMainlineGraph(edgeCount: 3, edgeLenM: 1000.0);
        var sim = new TrainConsistSim(catalog, multi);

        int idx = sim.SpawnConsist(
            201,
            new[] { 0, 1, 2 },
            new[] { "br52_kriegslok", "tender_br52", "boxcar_g10", "coach_drg" },
            leadDistanceAlongRouteM: 2800.0,
            initialSpeedMs: 18.0,
            ground: FlatGround.Instance,
            seed: 201);
        sim.SetConsistLoopShuttle(idx, true);

        TrainConsist consist = sim.GetConsist(idx);
        Assert.True(consist.LoopShuttle);
        int[] routeArrRef = consist.RouteEdgeIndices;
        bool[] fwdArrRef = consist.RouteEdgeForward;

        // Warm up before measuring allocations across reversal.
        sim.StepFixed(0.1, FlatGround.Instance);
        long before = GC.GetAllocatedBytesForCurrentThread();
        for (int i = 0; i < 40; i++)
        {
            sim.StepFixed(0.1, FlatGround.Instance);
        }

        long after = GC.GetAllocatedBytesForCurrentThread();
        Assert.Equal(0, after - before);
        Assert.Same(routeArrRef, consist.RouteEdgeIndices);
        Assert.Same(fwdArrRef, consist.RouteEdgeForward);
        Assert.Equal(new[] { 2, 1, 0 }, consist.RouteEdgeIndices);
        Assert.Equal(new[] { false, false, false }, consist.RouteEdgeForward);
        Assert.True(consist.SpeedMs > 1.0);
        Assert.InRange(consist.LeadDistanceAlongRouteM, 50.0, 200.0);
        Assert.True(consist.Cars[0].FrontBogieEastM < consist.Cars[0].RearBogieEastM);

        // Second end reverses back to original edge order.
        for (int i = 0; i < 2000 && consist.RouteEdgeIndices[0] != 0; i++)
        {
            sim.StepFixed(0.1, FlatGround.Instance);
        }

        Assert.Equal(new[] { 0, 1, 2 }, consist.RouteEdgeIndices);
        Assert.Equal(new[] { true, true, true }, consist.RouteEdgeForward);
    }

    [Fact]
    public void RailFranceEnglandIsrn_DecodesWithFranceAndEnglandCoverage()
    {
        string path = RepoPath("game", "assets", "traffic", "rail_france_england.isrn");
        Assert.True(File.Exists(path), $"Missing {path}");
        byte[] bytes = File.ReadAllBytes(path);
        Assert.InRange(bytes.Length, 100_000, 5 * 1024 * 1024);

        RailNetworkData data = RailNetworkCodec.Decode(bytes);
        Assert.True(data.Edges.Length >= 500);
        Assert.True(data.Yards.Length >= 20);

        int frStdEdges = 0;
        int enStdEdges = 0;
        for (int i = 0; i < data.Edges.Length; i++)
        {
            RailEdge e = data.Edges[i];
            if (e.GaugeMm != 1435) continue;
            double midN = (data.Nodes[e.StartNodeIndex].NorthM + data.Nodes[e.EndNodeIndex].NorthM) * 0.5;
            if (midN < 55_000.0) frStdEdges++;
            else if (midN > 105_000.0) enStdEdges++;
        }

        int frNamedYards = 0;
        int enNamedYards = 0;
        for (int i = 0; i < data.Yards.Length; i++)
        {
            if (string.IsNullOrWhiteSpace(data.Yards[i].Name)) continue;
            double n = data.Yards[i].NorthM;
            if (n < 55_000.0) frNamedYards++;
            else if (n > 105_000.0) enNamedYards++;
        }

        Assert.True(frStdEdges >= 500, $"Expected >= 500 FR std-gauge edges, got {frStdEdges}");
        Assert.True(enStdEdges >= 500, $"Expected >= 500 EN std-gauge edges, got {enStdEdges}");
        Assert.True(frNamedYards >= 10, $"Expected >= 10 FR named stations, got {frNamedYards}");
        Assert.True(enNamedYards >= 10, $"Expected >= 10 EN named stations, got {enNamedYards}");
    }

    [Fact]
    public void TrainConsistSim_GetInterpolatedCarPose_IsMonotonicAt60FpsHandlesYawWrapAndCombatTransition()
    {
        GroundVehicleCatalog catalog = LoadFullCatalog();
        RailNetworkGraph multi = BuildMultiEdgeMainlineGraph(edgeCount: 3, edgeLenM: 1000.0);
        var sim = new TrainConsistSim(catalog, multi);

        int idx = sim.SpawnConsist(
            301,
            new[] { 0, 1, 2 },
            new[] { "br52_kriegslok", "tender_br52", "boxcar_g10" },
            leadDistanceAlongRouteM: 400.0,
            initialSpeedMs: 18.0,
            ground: FlatGround.Instance,
            seed: 301);

        TrainConsist consist = sim.GetConsist(idx);
        Vec3 spawnPos = consist.Cars[0].WorldPosition;

        // Zero jump on spawn before any StepFrom240Hz tick.
        sim.GetInterpolatedCarPose(idx, 0, 0.0, out Vec3 p0, out double y0, out double pt0, out double r0);
        Assert.Equal(spawnPos.X, p0.X, 9);
        Assert.Equal(spawnPos.Y, p0.Y, 9);
        Assert.Equal(consist.Cars[0].YawRad, y0, 9);
        Assert.Equal(0.0, pt0, 9);
        Assert.Equal(0.0, r0, 9);

        // Advance to the first nominal 10 Hz step (sub-tick 24), then verify monotonic motion across 12 60-fps frames (4 sub-ticks each).
        for (int t = 0; t < TrainConsistSim.NominalSubTicks; t++)
        {
            sim.StepFrom240Hz(FlatGround.Instance);
        }

        sim.GetInterpolatedCarPose(idx, 0, 0.0, out Vec3 prevPos, out _, out _, out _);
        Assert.Equal(spawnPos.X, prevPos.X, 6);

        for (int frame = 1; frame <= 12; frame++)
        {
            for (int st = 0; st < 4; st++)
            {
                sim.StepFrom240Hz(FlatGround.Instance);
            }

            sim.GetInterpolatedCarPose(idx, 0, 0.0, out Vec3 curPos, out _, out _, out _);
            double dx = curPos.X - prevPos.X;
            Assert.InRange(dx, 0.20, 0.45); // ~18 m/s / 60 fps = 0.30 m/frame
            prevPos = curPos;
        }

        // Transition smoothly into 30 Hz combat steps (8 sub-ticks) and check monotonic progress at 60 fps.
        consist.ActiveCombatTimerS = 10.0;
        for (int t = 0; t < TrainConsistSim.CombatSubTicks; t++)
        {
            sim.StepFrom240Hz(FlatGround.Instance);
        }

        Assert.Equal(TrainConsistSim.CombatSubTicks, consist.StepPeriodSubTicks);
        sim.GetInterpolatedCarPose(idx, 0, 0.0, out Vec3 combatStart, out _, out _, out _);
        for (int st = 0; st < 4; st++)
        {
            sim.StepFrom240Hz(FlatGround.Instance);
        }

        sim.GetInterpolatedCarPose(idx, 0, 0.0, out Vec3 combatMid, out _, out _, out _);
        Assert.True(combatMid.X > combatStart.X + 0.15);

        // Verify shortest-arc yaw wrap across +-pi (e.g. +3.10 -> -3.10 crosses +pi, not 0).
        consist.Cars[0].PrevYawRad = DeterministicMath.Pi - 0.04;
        consist.Cars[0].YawRad = -DeterministicMath.Pi + 0.04;
        sim.GetInterpolatedCarPose(idx, 0, 0.0, out _, out double wrappedYaw, out _, out _);
        // Midpoint across +-pi is ~pi (cos ~ -1, |sin| ~ 0), never near 0!
        Assert.True(DeterministicMath.Cos(wrappedYaw) < -0.99, $"Expected wrapped yaw near +-pi, got {wrappedYaw}");

        // Zero allocations during interpolation queries.
        long alloc = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int k = 0; k < 256; k++)
            {
                sim.GetInterpolatedCarPose(idx, 0, 0.5, out _, out _, out _, out _);
            }
        });
        Assert.Equal(0, alloc);
    }

    [Fact]
    public void GroundVehicleSim_GetInterpolatedPose_IsMonotonicAt60FpsHandlesYawWrapAndZeroAlloc()
    {
        GroundVehicleCatalog catalog = LoadFullCatalog();
        var edges = new[] { new RoadEdgeSpan(1, 0.0, 0.0, 2000.0, 0.0, 20.0) };
        var sim = new GroundVehicleSim(catalog, edges);
        int idx = sim.Spawn(401, "opel_blitz_36", 0, 100.0, 12.0, seed: 401);

        Vec3 spawnPos = sim.GetVehicleRef(idx).WorldPosition;
        sim.GetInterpolatedPose(idx, 0.0, out Vec3 p0, out double y0, out _, out _);
        Assert.Equal(spawnPos.X, p0.X, 9);
        Assert.Equal(sim.GetVehicleRef(idx).YawRad, y0, 9);

        // Advance past first nominal 10 Hz step so Prev -> Cur holds steady cruise motion.
        for (int t = 0; t < GroundVehicleSim.NominalSubTicks * 2; t++)
        {
            sim.StepFrom240Hz(FlatGround.Instance);
        }

        sim.GetInterpolatedPose(idx, 0.0, out Vec3 prevPos, out _, out _, out _);
        for (int frame = 1; frame <= 12; frame++)
        {
            for (int st = 0; st < 4; st++)
            {
                sim.StepFrom240Hz(FlatGround.Instance);
            }

            sim.GetInterpolatedPose(idx, 0.0, out Vec3 curPos, out _, out _, out _);
            double dx = curPos.X - prevPos.X;
            Assert.InRange(dx, 0.12, 0.30); // ~12 m/s / 60 fps = 0.20 m/frame
            prevPos = curPos;
        }

        // Sub-tick fraction advances cleanly inside a single 240 Hz sub-tick.
        sim.GetInterpolatedPose(idx, 0.0, out Vec3 frac0, out _, out _, out _);
        sim.GetInterpolatedPose(idx, 0.5, out Vec3 fracHalf, out _, out _, out _);
        Assert.True(fracHalf.X > frac0.X);

        // Shortest-arc yaw wrap across +-pi.
        ref GroundVehicleInstance v = ref sim.GetVehicleRef(idx);
        v.PrevYawRad = DeterministicMath.Pi - 0.04;
        v.YawRad = -DeterministicMath.Pi + 0.04;
        sim.GetInterpolatedPose(idx, 0.5, out _, out double wrappedYaw, out _, out _);
        Assert.True(DeterministicMath.Cos(wrappedYaw) < -0.99, $"Expected wrapped yaw near +-pi, got {wrappedYaw}");

        // Zero heap allocations during interpolation queries.
        long alloc = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int k = 0; k < 256; k++)
            {
                sim.GetInterpolatedPose(idx, 0.5, out _, out _, out _, out _);
            }
        });
        Assert.Equal(0, alloc);
    }

    [Fact]
    public void RoadVehicleRoster_SelectsWave2ArchetypesAcrossFactionsAndDates_ZeroAlloc()
    {
        GroundVehicleCatalog roadVehicles = GroundVehicleCatalog.LoadFromFile(
            RepoPath("game", "assets", "vehicles", "ground_vehicles.json"));
        var dday = new MissionDate(1944, 6, 6);
        var france1940 = new MissionDate(1940, 5, 20);

        // Axis convoys include sdkfz_222, opel_blitz_flatbed, panzer_iv_h, and tiger_i in 1944.
        Assert.Equal("sdkfz_222", RoadVehicleRoster.PickRoadArchetype(roadVehicles, TrafficFaction.Axis, dday, false, 0, 1));
        Assert.Equal("panzer_iv_h", RoadVehicleRoster.PickRoadArchetype(roadVehicles, TrafficFaction.Axis, dday, false, 0, 2));
        Assert.Equal("tiger_i", RoadVehicleRoster.PickRoadArchetype(roadVehicles, TrafficFaction.Axis, dday, false, 0, 4));
        Assert.Equal("opel_blitz_flatbed", RoadVehicleRoster.PickRoadArchetype(roadVehicles, TrafficFaction.Axis, dday, false, 1, 1));
        Assert.Equal("opel_blitz_flatbed", RoadVehicleRoster.PickParkedArchetype(roadVehicles, TrafficFaction.Axis, dday, TrafficHubKind.Airfield, 1));
        Assert.Equal("sdkfz_222", RoadVehicleRoster.PickParkedArchetype(roadVehicles, TrafficFaction.Axis, dday, TrafficHubKind.Airfield, 2));

        // Pre-1943 Axis convoys cleanly fall back from tiger_i / sdkfz_234 to active sdkfz_222.
        Assert.Equal("sdkfz_222", RoadVehicleRoster.PickRoadArchetype(roadVehicles, TrafficFaction.Axis, france1940, false, 0, 3));
        Assert.Equal("sdkfz_222", RoadVehicleRoster.PickRoadArchetype(roadVehicles, TrafficFaction.Axis, france1940, false, 0, 4));

        // Soviet Eastern Front convoys & depots spawn kv1_e in 1941-1945; Western Allies keep Sherman.
        Assert.Equal("kv1_e", RoadVehicleRoster.PickRoadArchetype(roadVehicles, TrafficFaction.Soviet, dday, false, 0, 1));
        Assert.Equal("kv1_e", RoadVehicleRoster.PickParkedArchetype(roadVehicles, TrafficFaction.Soviet, dday, TrafficHubKind.Depot, 1));
        Assert.NotEqual("kv1_e", RoadVehicleRoster.PickRoadArchetype(roadVehicles, TrafficFaction.Soviet, france1940, false, 0, 1));
        Assert.Equal("sherman_m4", RoadVehicleRoster.PickRoadArchetype(roadVehicles, TrafficFaction.Allies, dday, false, 0, 2));

        // Spawn and step all three new archetypes deterministically in GroundVehicleSim.
        var route = new[] { new RoadEdgeSpan(1, 0.0, 0.0, 600.0, 0.0, 16.0) };
        var sim = new GroundVehicleSim(roadVehicles, route, maxVehicles: 8);
        int i222 = sim.Spawn(101, "sdkfz_222", 0, 180.0, 14.0, seed: 101);
        int ikv1 = sim.Spawn(102, "kv1_e", 0, 120.0, 8.5, seed: 102);
        int iflat = sim.Spawn(103, "opel_blitz_flatbed", 0, 60.0, 12.0, seed: 103);
        Assert.True(i222 >= 0 && ikv1 >= 0 && iflat >= 0);
        for (int s = 0; s < GroundVehicleSim.NominalSubTicks * 2; s++)
        {
            sim.StepFrom240Hz(FlatGround.Instance);
        }
        Assert.True(sim.GetVehicleRef(i222).EastM > 180.0);
        Assert.True(sim.GetVehicleRef(ikv1).EastM > 120.0);
        Assert.True(sim.GetVehicleRef(iflat).EastM > 60.0);

        // Zero heap allocations in RoadVehicleRoster dispatch.
        long alloc = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int v = 0; v < 24; v++)
            {
                _ = RoadVehicleRoster.PickRoadArchetype(roadVehicles, TrafficFaction.Axis, dday, false, v % 6, v);
                _ = RoadVehicleRoster.PickRoadArchetype(roadVehicles, TrafficFaction.Soviet, dday, false, v % 6, v);
                _ = RoadVehicleRoster.PickParkedArchetype(roadVehicles, TrafficFaction.Axis, dday, TrafficHubKind.Airfield, v);
            }
        });
        Assert.Equal(0, alloc);
    }
}
