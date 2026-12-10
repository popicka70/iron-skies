using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Spec 0022 D2.2: deterministic OBB blast falloff, archetype hardness stage transitions
/// for real stores in <c>stores.json</c>, multi-part buildings, landmarks, deferred
/// bridges/dams skipped entirely, razed-sector interaction, <see cref="StoreSystem"/>
/// optional hook (direct hit + ground impact + null bit-identity), determinism, zero-alloc
/// step after <c>Prewarm</c>, and an engine-free scripted bomb-stick scenario.
/// </summary>
public sealed class StructureDamageResolverTests
{
    private const double Dt = 1.0 / 240.0;

    private static Dictionary<string, StoreDefinition> LoadStores() =>
        StoreLoader.LoadFromDirectory(Path.Combine(AppContext.BaseDirectory, "stores"))
            .ToDictionary(s => s.Id);

    private static DestructionConfig LoadDestructionConfig() =>
        DestructionConfigLoader.LoadFromDirectory(
            Path.Combine(AppContext.BaseDirectory, "structures"));

    private static AircraftDefinition LoadAircraft(string id) =>
        AircraftLoader.LoadFromDirectory(
            Path.Combine(AppContext.BaseDirectory, "aircraft", id));

    private static ObstacleBox MakeBuildingBox(
        ulong canonicalId,
        double east,
        double north,
        double halfLength,
        double halfWidth,
        double baseZ,
        double eaveZ,
        double topZ,
        string archetypeName,
        double yaw = 0.0) =>
        new(east, north, yaw, halfLength, halfWidth, baseZ, topZ,
            canonicalId, eaveZ, DestructionConfig.ArchetypeIndexForName(archetypeName),
            ObstacleBoxFlags.Destructible);

    private static LoadoutDefinition MakeLoadout(string storeId, int count, ReleaseMode mode = ReleaseMode.Single) =>
        new()
        {
            Name = $"test-{storeId}x{count}",
            ReleaseMode = mode,
            Stations = new[]
            {
                new StoreStation
                {
                    StoreId = storeId,
                    Count = count,
                    PositionBody = Vec3.Zero,
                },
            },
        };

    // ------------------------------------------------------------------ falloff & transitions

    [Fact]
    public void BlastFalloff_MatchesResearchPiecewiseFormulaAndBoundaries()
    {
        const double explosiveKg = 68.0; // an-m64-500 -> maxDamage = 816
        const double radius = 15.0;
        double maxDmg = explosiveKg * StoreSystem.DamagePerKgExplosive;
        Assert.Equal(816.0, maxDmg, 12);

        // d = 0 -> 100%
        Assert.Equal(maxDmg, StructureDamageResolver.ComputeBlastDamage(0.0, radius, explosiveKg), 12);
        // d = R/2 -> 1 - 0.325 = 0.675
        Assert.Equal(maxDmg * 0.675, StructureDamageResolver.ComputeBlastDamage(7.5, radius, explosiveKg), 12);
        // d = R -> 35% (continuous boundary)
        Assert.Equal(maxDmg * 0.35, StructureDamageResolver.ComputeBlastDamage(15.0, radius, explosiveKg), 12);
        // d = 1.5 R -> 17.5%
        Assert.Equal(maxDmg * 0.175, StructureDamageResolver.ComputeBlastDamage(22.5, radius, explosiveKg), 12);
        // d = 2 R -> 0
        Assert.Equal(0.0, StructureDamageResolver.ComputeBlastDamage(30.0, radius, explosiveKg), 12);
        // d > 2 R -> 0
        Assert.Equal(0.0, StructureDamageResolver.ComputeBlastDamage(30.01, radius, explosiveKg), 12);
        // invalid inputs -> 0
        Assert.Equal(0.0, StructureDamageResolver.ComputeBlastDamage(0.0, 0.0, explosiveKg), 12);
        Assert.Equal(0.0, StructureDamageResolver.ComputeBlastDamage(0.0, radius, 0.0), 12);
    }

    [Fact]
    public void AnM64_500LbBomb_AgainstHouseTownhouseChurch_MatchesHardnessTransitions()
    {
        StoreDefinition bomb = LoadStores()["an-m64-500"]; // 68 kg HE, R = 15 m, 816 max dmg
        DestructionConfig config = LoadDestructionConfig();

        // Test house (600 HP) at several distances from the box face.
        (double dist, DamageStage expected)[] houseCases =
        {
            (0.0, DamageStage.Rubble),   // 816 dmg -> 0 HP
            (7.0, DamageStage.Rubble),   // 569 dmg -> 31 HP (5.2% <= 15%)
            (10.0, DamageStage.Gutted),  // 462 dmg -> 138 HP (23% <= 60%)
            (15.0, DamageStage.Gutted),  // 286 dmg -> 314 HP (52.3% <= 60%)
            (20.0, DamageStage.Light),   // 190 dmg -> 410 HP (68.3% <= 90%)
            (25.0, DamageStage.Light),   // 95 dmg -> 505 HP (84.2% <= 90%)
            (28.0, DamageStage.Intact),  // 38 dmg -> 562 HP (93.7% > 90%, sub-threshold)
            (31.0, DamageStage.Intact),  // outside 2 R -> untouched
        };

        foreach ((double dist, DamageStage expected) in houseCases)
        {
            var state = new WorldDestructionState(config);
            ulong id = 100UL << 3;
            var box = MakeBuildingBox(id, 100.0, 100.0, 5.0, 5.0, 0.0, 6.0, 9.0, "house");
            var index = new ObstacleIndex(new[] { box }, 32.0, 0, 0, 0.0, 0.0) { DamageReader = state };
            var resolver = new StructureDamageResolver(index, state);

            // Detonate east of the box face (box east face is at 105.0).
            resolver.ResolveDetonation(new Vec3(105.0 + dist, 100.0, 0.0),
                bomb.DamageRadiusM, bomb.ExplosiveMassKg, tick: 10);

            BuildingDamageFlags flags = state.GetBuildingFlags(0, 0, id, 100.0, 100.0);
            Assert.Equal(expected, flags.Stage);
            if (expected >= DamageStage.Light)
            {
                Assert.Equal((byte)1, flags.BreachVariant); // East side hit
            }
        }

        // Townhouse (1000 HP): 1 direct 500 lb -> Gutted (184 HP); 2nd -> Rubble (0 HP).
        {
            var state = new WorldDestructionState(config);
            ulong id = 200UL << 3;
            var box = MakeBuildingBox(id, 200.0, 200.0, 8.0, 5.0, 0.0, 10.0, 13.0, "townhouse");
            var index = new ObstacleIndex(new[] { box }, 32.0, 0, 0, 0.0, 0.0) { DamageReader = state };
            var resolver = new StructureDamageResolver(index, state);

            resolver.ResolveDetonation(new Vec3(200.0, 205.0, 0.0), bomb.DamageRadiusM, bomb.ExplosiveMassKg, 1);
            Assert.Equal(DamageStage.Gutted, state.GetBuildingFlags(0, 0, id, 200.0, 200.0).Stage);
            Assert.True(state.TryGetBuildingHp(0, 0, id, out ushort hp1, out _));
            Assert.Equal((ushort)184, hp1);

            resolver.ResolveDetonation(new Vec3(200.0, 205.0, 0.0), bomb.DamageRadiusM, bomb.ExplosiveMassKg, 2);
            Assert.Equal(DamageStage.Rubble, state.GetBuildingFlags(0, 0, id, 200.0, 200.0).Stage);
        }

        // Church (2400 HP): 1 direct 500 lb -> Light (1584); 2nd -> Gutted (768); 3rd -> Rubble (0).
        {
            var state = new WorldDestructionState(config);
            ulong id = 300UL << 3;
            var box = MakeBuildingBox(id, 300.0, 300.0, 15.0, 7.0, 0.0, 12.0, 18.0, "church");
            var index = new ObstacleIndex(new[] { box }, 32.0, 0, 0, 0.0, 0.0) { DamageReader = state };
            var resolver = new StructureDamageResolver(index, state);

            resolver.ResolveDetonation(new Vec3(300.0, 293.0, 0.0), bomb.DamageRadiusM, bomb.ExplosiveMassKg, 1);
            Assert.Equal(DamageStage.Light, state.GetBuildingFlags(0, 0, id, 300.0, 300.0).Stage);

            resolver.ResolveDetonation(new Vec3(300.0, 293.0, 0.0), bomb.DamageRadiusM, bomb.ExplosiveMassKg, 2);
            Assert.Equal(DamageStage.Gutted, state.GetBuildingFlags(0, 0, id, 300.0, 300.0).Stage);

            resolver.ResolveDetonation(new Vec3(300.0, 293.0, 0.0), bomb.DamageRadiusM, bomb.ExplosiveMassKg, 3);
            Assert.Equal(DamageStage.Rubble, state.GetBuildingFlags(0, 0, id, 300.0, 300.0).Stage);
        }

        // Verify all 4 breach quadrants: N=0, E=1, S=2, W=3.
        Assert.Equal((byte)0, StructureDamageResolver.ComputeBreachVariant(100.0, 110.0, 100.0, 100.0));
        Assert.Equal((byte)1, StructureDamageResolver.ComputeBreachVariant(110.0, 100.0, 100.0, 100.0));
        Assert.Equal((byte)2, StructureDamageResolver.ComputeBreachVariant(100.0, 90.0, 100.0, 100.0));
        Assert.Equal((byte)3, StructureDamageResolver.ComputeBreachVariant(90.0, 100.0, 100.0, 100.0));
    }

    [Fact]
    public void Cookie4000Lb_LevelsCityBlock_AndRocketsDamageLightStructures()
    {
        Dictionary<string, StoreDefinition> stores = LoadStores();
        DestructionConfig config = LoadDestructionConfig();
        StoreDefinition cookie = stores["uk-hc-4000"]; // 1360 kg HE, R = 42 m, 16,320 max dmg
        StoreDefinition rp3 = stores["rp3-60"];        // 12 kg HE, R = 8.5 m, 144 max dmg
        StoreDefinition hvar = stores["hvar-5in"];     // 3.4 kg HE, R = 5.6 m, 40.8 max dmg

        // Synthetic city block around (500, 500) + a hardened U-boat pen landmark at centre.
        var state = new WorldDestructionState(config);
        ulong penKey = StructureIdentity.LandmarkKeyBase | 0x0000_BEEFUL;
        var boxes = new List<ObstacleBox>
        {
            MakeBuildingBox(1UL << 3, 470.0, 500.0, 6.0, 5.0, 0.0, 6.0, 9.0, "house"),       // d = 24 m
            MakeBuildingBox(2UL << 3, 535.0, 500.0, 8.0, 5.0, 0.0, 10.0, 13.0, "townhouse"), // d = 27 m
            MakeBuildingBox(3UL << 3, 500.0, 540.0, 20.0, 10.0, 0.0, 12.0, 14.0, "industrial"), // d = 30 m
            MakeBuildingBox(4UL << 3, 500.0, 455.0, 12.0, 6.0, 0.0, 12.0, 18.0, "church"),   // d = 39 m
            MakeBuildingBox(5UL << 3, 500.0, 500.0, 10.0, 10.0, 0.0, 20.0, 30.0, "fort"),    // d = 0 m
            MakeBuildingBox(6UL << 3, 620.0, 500.0, 5.0, 5.0, 0.0, 6.0, 9.0, "house"),       // d = 115 m (> 2R = 84 m)
            new ObstacleBox(500.0, 500.0, 0.0, 20.0, 10.0, 0.0, 20.0,
                penKey, 20.0, DestructionConfig.ArchetypeIndexForName("pen"),
                ObstacleBoxFlags.Landmark | ObstacleBoxFlags.Destructible),
        };
        var index = new ObstacleIndex(boxes, 32.0, 0, 0, 0.0, 0.0) { DamageReader = state };
        var resolver = new StructureDamageResolver(index, state);

        BlastResolutionSummary s1 = resolver.ResolveDetonation(
            new Vec3(500.0, 500.0, 0.0), cookie.DamageRadiusM, cookie.ExplosiveMassKg, tick: 100);

        Assert.Equal(5, s1.BuildingsDamaged);
        Assert.Equal(1, s1.LandmarksDamaged);
        Assert.Equal(DamageStage.Rubble, state.GetBuildingFlags(0, 0, 1UL << 3, 470.0, 500.0).Stage);
        Assert.Equal(DamageStage.Rubble, state.GetBuildingFlags(0, 0, 2UL << 3, 535.0, 500.0).Stage);
        Assert.Equal(DamageStage.Rubble, state.GetBuildingFlags(0, 0, 3UL << 3, 500.0, 540.0).Stage);
        Assert.Equal(DamageStage.Rubble, state.GetBuildingFlags(0, 0, 4UL << 3, 500.0, 455.0).Stage);
        Assert.Equal(DamageStage.Rubble, state.GetBuildingFlags(0, 0, 5UL << 3, 500.0, 500.0).Stage);
        Assert.Equal(DamageStage.Intact, state.GetBuildingFlags(0, 0, 6UL << 3, 620.0, 500.0).Stage);

        // U-boat pen (25,000 HP) survives 1 Cookie as Gutted (8,680 HP), collapses on 2nd Cookie.
        Assert.Equal(DamageStage.Gutted, state.GetLandmarkFlags(penKey).Stage);
        resolver.ResolveDetonation(new Vec3(500.0, 500.0, 0.0), cookie.DamageRadiusM, cookie.ExplosiveMassKg, tick: 200);
        Assert.Equal(DamageStage.Rubble, state.GetLandmarkFlags(penKey).Stage);

        // RP-3 rocket vs shed (300 HP): 1 direct hit (144 dmg -> 156 HP = 52%) -> Gutted; 2nd -> Rubble.
        var rocketState = new WorldDestructionState(config);
        ulong shedId = 50UL << 3;
        ulong shed2Id = 51UL << 3;
        var rocketIndex = new ObstacleIndex(new[]
        {
            MakeBuildingBox(shedId, 100.0, 100.0, 4.0, 3.0, 0.0, 4.0, 5.0, "shed"),
            MakeBuildingBox(shed2Id, 300.0, 100.0, 4.0, 3.0, 0.0, 4.0, 5.0, "shed"),
        }, 32.0, 0, 0, 0.0, 0.0);
        var rocketResolver = new StructureDamageResolver(rocketIndex, rocketState);

        rocketResolver.ResolveDetonation(new Vec3(100.0, 100.0, 2.0), rp3.DamageRadiusM, rp3.ExplosiveMassKg, 1);
        Assert.Equal(DamageStage.Gutted, rocketState.GetBuildingFlags(0, 0, shedId, 100.0, 100.0).Stage);
        rocketResolver.ResolveDetonation(new Vec3(100.0, 100.0, 2.0), rp3.DamageRadiusM, rp3.ExplosiveMassKg, 2);
        Assert.Equal(DamageStage.Rubble, rocketState.GetBuildingFlags(0, 0, shedId, 100.0, 100.0).Stage);

        // HVAR rocket vs shed (300 HP): 1 direct hit (41 dmg -> 259 HP = 86.3%) -> Light.
        rocketResolver.ResolveDetonation(new Vec3(300.0, 100.0, 2.0), hvar.DamageRadiusM, hvar.ExplosiveMassKg, 3);
        Assert.Equal(DamageStage.Light, rocketState.GetBuildingFlags(0, 0, shed2Id, 300.0, 100.0).Stage);
    }

    // ------------------------------------------------------------------ multi-part, landmarks, bridges

    [Fact]
    public void MultiPartBuildingAndLongHall_UseClosestPartOnceAndObbNotCentre()
    {
        StoreDefinition bomb = LoadStores()["an-m64-500"]; // 68 kg HE, R = 15 m, 2R = 30 m
        DestructionConfig config = LoadDestructionConfig();
        var state = new WorldDestructionState(config);

        // L-shaped townhouse: two boxes sharing canonical ID (10 << 3).
        // Part A centred at (100, 100) [95..105], Part B centred at (110, 100) [105..115].
        // Bomb at (120, 100, 0) is 5 m from Part B and 15 m from Part A.
        ulong lShapeId = 10UL << 3;
        var partA = MakeBuildingBox(lShapeId, 100.0, 100.0, 5.0, 5.0, 0.0, 10.0, 12.0, "townhouse");
        var partB = MakeBuildingBox(lShapeId, 110.0, 100.0, 5.0, 5.0, 0.0, 10.0, 12.0, "townhouse");

        // 200 m industrial hall centred at (200, 200), halfLength = 100, halfWidth = 10.
        // Bomb at (290, 215, 0) is 91.2 m from the hall centre (> 2R = 30 m!) but only 5 m from the north wall!
        ulong hallId = 20UL << 3;
        var hall = MakeBuildingBox(hallId, 200.0, 200.0, 100.0, 10.0, 0.0, 12.0, 14.0, "industrial");

        var index = new ObstacleIndex(new[] { partA, partB, hall }, 32.0, 0, 0, 0.0, 0.0);
        var resolver = new StructureDamageResolver(index, state);

        // Hit near Part B: applied ONCE using d = 5 m -> 816 * (1 - 0.65 * 5 / 15) = 639.2 -> 639 dmg -> 361 HP.
        BlastResolutionSummary s1 = resolver.ResolveDetonation(
            new Vec3(120.0, 100.0, 0.0), bomb.DamageRadiusM, bomb.ExplosiveMassKg, 1);
        Assert.Equal(2, s1.BoxesQueried);
        Assert.Equal(1, s1.BuildingsDamaged);
        Assert.True(state.TryGetBuildingHp(0, 0, lShapeId, out ushort hp, out _));
        Assert.Equal((ushort)(1000 - 639), hp);

        // Hit near end of 200 m hall wall: d = 5 m -> 639 dmg -> 1800 - 639 = 1161 HP (Light).
        BlastResolutionSummary s2 = resolver.ResolveDetonation(
            new Vec3(290.0, 215.0, 0.0), bomb.DamageRadiusM, bomb.ExplosiveMassKg, 2);
        Assert.Equal(1, s2.BuildingsDamaged);
        Assert.True(state.TryGetBuildingHp(0, 0, hallId, out ushort hallHp, out _));
        Assert.Equal((ushort)(1800 - 639), hallHp);
        Assert.Equal(DamageStage.Light, state.GetBuildingFlags(0, 0, hallId, 200.0, 200.0).Stage);
    }

    [Fact]
    public void Landmark_MultiBoxCathedral_DamagedOnceViaLandmarkKey_AndRuinClearsSpire()
    {
        StoreDefinition mc1000 = LoadStores()["uk-mc-1000"]; // 204 kg HE, R = 22 m, 2,448 max dmg
        DestructionConfig config = LoadDestructionConfig();
        var state = new WorldDestructionState(config);

        var cathedral = new LandmarkDefinition
        {
            Key = StructureIdentity.LandmarkKeyBase | 0x0000_4444UL,
            Id = "test-rouen",
            Kind = "cathedral",
            Style = "gothic",
            HeightMeters = 30.0,
            WestTowersMeters = 75.0,
            CrossingMeters = 151.0,
            CrossingSpire = true,
            CentreEast = 0.0,
            CentreNorth = 0.0,
            Ring = new[] { -60.0, -20.0, 60.0, -20.0, 60.0, 20.0, -60.0, 20.0 },
        };
        ObstacleBox[] boxes = LandmarkObstacles.Build(cathedral, FlatGround.Instance);
        Assert.True(boxes.Length >= 4);

        var index = new ObstacleIndex(boxes, 64.0) { DamageReader = state };
        var resolver = new StructureDamageResolver(index, state);

        // Spire intact at 148 m.
        Assert.True(index.Intersects(new Vec3(7.68, 0.0, 148.0)));

        // Direct 1,000 lb MC hit at crossing: applied ONCE (4500 - 2448 = 2052 HP = 45.6% -> Gutted).
        BlastResolutionSummary s1 = resolver.ResolveDetonation(
            new Vec3(7.68, 0.0, 0.0), mc1000.DamageRadiusM, mc1000.ExplosiveMassKg, 1);
        Assert.Equal(0, s1.BuildingsDamaged);
        Assert.Equal(1, s1.LandmarksDamaged);
        Assert.Equal(0, state.TotalTrackedBuildings);
        Assert.Equal(1, state.TrackedLandmarkCount);
        Assert.Equal(DamageStage.Gutted, state.GetLandmarkFlags(cathedral.Key).Stage);
        Assert.True(state.TryGetLandmarkHp(cathedral.Key, out ushort hp, out _));
        Assert.Equal((ushort)(4500 - 2448), hp);

        // Gutted: 148 m spire is cleared!
        Assert.False(index.Intersects(new Vec3(7.68, 0.0, 148.0)));

        // 2nd 1,000 lb MC hit -> Rubble (0 HP): 10 m height clear, ground rubble still solid.
        resolver.ResolveDetonation(new Vec3(7.68, 0.0, 0.0), mc1000.DamageRadiusM, mc1000.ExplosiveMassKg, 2);
        Assert.Equal(DamageStage.Rubble, state.GetLandmarkFlags(cathedral.Key).Stage);
        Assert.False(index.Intersects(new Vec3(7.68, 0.0, 10.0)));
        Assert.True(index.Intersects(new Vec3(7.68, 0.0, 1.0)));
    }

    [Fact]
    public void BridgesAndDams_SkippedEntirely_ZeroDamageZeroScorch_WhileNearbyHouseDestroyed()
    {
        StoreDefinition cookie = LoadStores()["uk-hc-4000"]; // 1,360 kg HE, R = 42 m
        DestructionConfig config = LoadDestructionConfig();
        var state = new WorldDestructionState(config);

        var archLm = new LandmarkDefinition
        {
            Key = StructureIdentity.LandmarkKeyBase | 0x0001_0001UL,
            Id = "test-remagen",
            Kind = "bridge_arch",
            Style = "through",
            HeightMeters = 25.0,
            Spans = 2,
            CentreEast = 100.0,
            CentreNorth = 100.0,
            Ring = new[] { 60.0, 94.0, 140.0, 94.0, 140.0, 106.0, 60.0, 106.0 },
        };
        var basculeLm = new LandmarkDefinition
        {
            Key = StructureIdentity.LandmarkKeyBase | 0x0001_0002UL,
            Id = "test-pegasus",
            Kind = "bridge_bascule",
            HeightMeters = 6.0,
            CentreEast = 100.0,
            CentreNorth = 120.0,
            Ring = new[] { 80.0, 116.0, 120.0, 116.0, 120.0, 124.0, 80.0, 124.0 },
        };
        var damLm = new LandmarkDefinition
        {
            Key = StructureIdentity.LandmarkKeyBase | 0x0001_0003UL,
            Id = "test-mohne",
            Kind = "dam",
            Style = "gravity",
            HeightMeters = 40.0,
            CentreEast = 100.0,
            CentreNorth = 80.0,
            Ring = new[] { 70.0, 76.0, 130.0, 76.0, 130.0, 84.0, 70.0, 84.0 },
        };
        var cellBridge = new StructureCell.Line
        {
            Kind = StructureCell.LineKind.Primary,
            Flags = StructureCell.LineBridge,
            Bridge = StructureCell.Bridge.StoneArch,
            Width = 8.0f,
            Points = new[] { 80.0f, 100.0f, 120.0f, 100.0f },
        };
        ulong houseId = 777UL << 3;

        var boxes = new List<ObstacleBox>();
        boxes.AddRange(LandmarkObstacles.Build(archLm, FlatGround.Instance));
        boxes.AddRange(LandmarkObstacles.Build(basculeLm, FlatGround.Instance));
        boxes.AddRange(LandmarkObstacles.Build(damLm, FlatGround.Instance));
        boxes.AddRange(StructureObstacles.FromCell(
            new StructureCell.Data { Lines = new[] { cellBridge } }, 0.0, 0.0, FlatGround.Instance));
        boxes.Add(MakeBuildingBox(houseId, 100.0, 132.0, 5.0, 5.0, 0.0, 6.0, 9.0, "house"));

        var index = new ObstacleIndex(boxes, 32.0, 0, 0, 0.0, 0.0) { DamageReader = state };
        var resolver = new StructureDamageResolver(index, state);

        BlastResolutionSummary summary = resolver.ResolveDetonation(
            new Vec3(100.0, 100.0, 0.0), cookie.DamageRadiusM, cookie.ExplosiveMassKg, tick: 42);

        // Bridges & dam skipped completely: no landmarks tracked, no scorch, no HP change.
        Assert.True(summary.SkippedDeferred > 0);
        Assert.Equal(0, summary.LandmarksDamaged);
        Assert.Equal(0, state.TrackedLandmarkCount);
        Assert.Equal(0u, state.LandmarkRevision);
        Assert.Equal(BuildingDamageFlags.Intact, state.GetLandmarkFlags(archLm.Key));
        Assert.Equal(BuildingDamageFlags.Intact, state.GetLandmarkFlags(basculeLm.Key));
        Assert.Equal(BuildingDamageFlags.Intact, state.GetLandmarkFlags(damLm.Key));
        Assert.False(state.TryGetLandmarkHp(archLm.Key, out _, out _));
        Assert.False(state.TryGetLandmarkHp(damLm.Key, out _, out _));

        // Regular house beside the bridgehead IS destroyed.
        Assert.Equal(1, summary.BuildingsDamaged);
        Assert.Equal(1, state.TotalTrackedBuildings);
        Assert.Equal(DamageStage.Rubble, state.GetBuildingFlags(0, 0, houseId, 100.0, 132.0).Stage);
    }

    [Fact]
    public void RazedSubSector_BlastInsidePromotedSector_CountsAlreadyRazedWithoutReTracking()
    {
        StoreDefinition bomb = LoadStores()["an-m64-500"];
        var state = new WorldDestructionState(LoadDestructionConfig(), maxTrackedPerCell: 4, maxTrackedGlobal: 16);

        // Fill sub-sector (0, 0) and promote it to razed.
        for (ulong i = 1; i <= 4; i++)
        {
            state.ApplyBuildingDamage(new BuildingDamageRequest
            {
                CellX = 0, CellY = 0, CanonicalId = i << 3,
                LocalEastM = 40.0 + i * 5.0, LocalNorthM = 40.0,
                ArchetypeIndex = 0, BlastDamage = 1000.0,
            });
        }

        DamageApplyResult promo = state.ApplyBuildingDamage(new BuildingDamageRequest
        {
            CellX = 0, CellY = 0, CanonicalId = 5UL << 3,
            LocalEastM = 500.0, LocalNorthM = 500.0,
            ArchetypeIndex = 0, BlastDamage = 1000.0,
        });
        Assert.True(promo.SectorPromoted);
        uint revBefore = state.GetCellRevision(0, 0);
        int trackedBefore = state.TotalTrackedBuildings;

        // Bombing an un-hit house inside razed sub-sector (0, 0) neither re-tracks nor bumps rev.
        var razedHouse = MakeBuildingBox(99UL << 3, 50.0, 50.0, 5.0, 5.0, 0.0, 6.0, 9.0, "house");
        var index = new ObstacleIndex(new[] { razedHouse }, 32.0, 0, 0, 0.0, 0.0) { DamageReader = state };
        var resolver = new StructureDamageResolver(index, state);

        BlastResolutionSummary summary = resolver.ResolveDetonation(
            new Vec3(50.0, 50.0, 0.0), bomb.DamageRadiusM, bomb.ExplosiveMassKg, tick: 50);

        Assert.Equal(1, summary.AlreadyRazed);
        Assert.Equal(0, summary.BuildingsDamaged);
        Assert.Equal(revBefore, state.GetCellRevision(0, 0));
        Assert.Equal(trackedBefore, state.TotalTrackedBuildings);
    }

    // ------------------------------------------------------------------ StoreSystem hook & bit-identity

    [Fact]
    public void StoreSystem_DirectBuildingHitDetonatesAtRoof_GroundHitDamagesNeighbour_DropTankInert()
    {
        Dictionary<string, StoreDefinition> stores = LoadStores();
        DestructionConfig config = LoadDestructionConfig();
        var state = new WorldDestructionState(config);

        ulong targetId = 10UL << 3;
        ulong neighbourId = 11UL << 3;
        var tallHouse = MakeBuildingBox(targetId, 0.0, 0.0, 10.0, 10.0, 0.0, 26.0, 30.0, "house");
        var neighbour = MakeBuildingBox(neighbourId, 45.0, 0.0, 5.0, 5.0, 0.0, 6.0, 9.0, "house");
        var index = new ObstacleIndex(new[] { tallHouse, neighbour }, 32.0, 0, 0, 0.0, 0.0)
        {
            DamageReader = state,
        };
        var resolver = new StructureDamageResolver(index, state);

        // 1. Direct roof hit on 30 m tall building -> detonates at z == 30 m (NOT ground z == 0).
        var directStores = new StoreSystem(MakeLoadout("an-m64-500", 1), stores, resolver);
        directStores.Step(true, false, Quat.Identity, new Vec3(0.0, 0.0, 80.0), Vec3.Zero, FlatGround.Instance, Dt);
        DetonationEvent? roofBlast = null;
        for (int t = 0; t < 240 * 10 && directStores.FallingCount > 0; t++)
        {
            resolver.CurrentTick = (uint)t;
            directStores.Step(false, false, Quat.Identity, new Vec3(0.0, 0.0, 80.0), Vec3.Zero, FlatGround.Instance, Dt);
            if (directStores.DetonationCount > 0)
            {
                roofBlast = directStores.DetonationAt(0);
            }
        }

        Assert.NotNull(roofBlast);
        Assert.InRange(roofBlast!.Value.Position.Z, 29.9, 30.1);
        Assert.Equal(DamageStage.Rubble, state.GetBuildingFlags(0, 0, targetId, 0.0, 0.0).Stage);
        Assert.Equal(DamageStage.Intact, state.GetBuildingFlags(0, 0, neighbourId, 45.0, 0.0).Stage);

        // 2. Ground impact 10 m beside neighbour (at x = 30, box face at x = 40) -> misses roof,
        // hits ground z <= 0, and blast falloff (d = 10 m) guts the neighbour house.
        var groundStores = new StoreSystem(MakeLoadout("an-m64-500", 1), stores, resolver);
        groundStores.Step(true, false, Quat.Identity, new Vec3(30.0, 0.0, 60.0), Vec3.Zero, FlatGround.Instance, Dt);
        DetonationEvent? groundBlast = null;
        for (int t = 0; t < 240 * 10 && groundStores.FallingCount > 0; t++)
        {
            resolver.CurrentTick = (uint)(1000 + t);
            groundStores.Step(false, false, Quat.Identity, new Vec3(30.0, 0.0, 60.0), Vec3.Zero, FlatGround.Instance, Dt);
            if (groundStores.DetonationCount > 0)
            {
                groundBlast = groundStores.DetonationAt(0);
            }
        }

        Assert.NotNull(groundBlast);
        Assert.True(groundBlast!.Value.Position.Z <= 0.0);
        Assert.Equal(DamageStage.Gutted, state.GetBuildingFlags(0, 0, neighbourId, 45.0, 0.0).Stage);

        // 3. Inert drop tank dropped onto a fresh building roof: stops with 0 detonations and 0 damage.
        var tankState = new WorldDestructionState(config);
        var tankIndex = new ObstacleIndex(new[] { tallHouse }, 32.0, 0, 0, 0.0, 0.0) { DamageReader = tankState };
        var tankResolver = new StructureDamageResolver(tankIndex, tankState);
        var tankStores = new StoreSystem(MakeLoadout("tank-108us", 1), stores, tankResolver);
        tankStores.Step(false, true, Quat.Identity, new Vec3(0.0, 0.0, 50.0), Vec3.Zero, FlatGround.Instance, Dt);
        int tankDetonations = 0;
        for (int t = 0; t < 240 * 10 && tankStores.FallingCount > 0; t++)
        {
            tankStores.Step(false, false, Quat.Identity, new Vec3(0.0, 0.0, 50.0), Vec3.Zero, FlatGround.Instance, Dt);
            tankDetonations += tankStores.DetonationCount;
        }

        Assert.Equal(0, tankStores.FallingCount);
        Assert.Equal(0, tankDetonations);
        Assert.Equal(0, tankState.TotalTrackedBuildings);

        // 4. Delayed-fuze bomb hitting a 30 m roof waits for FuzeDelaySeconds on the roof before detonating.
        StoreDefinition delayedDef = new()
        {
            Id = "test-delayed-500",
            DisplayName = "Delayed 500 lb",
            Kind = StoreKind.Bomb,
            MassKg = 227.0,
            ReferenceAreaM2 = 0.0995,
            LengthM = 0.93,
            DiameterM = 0.356,
            ExplosiveMassKg = 68.0,
            DamageRadiusM = 15.0,
            Fuze = "impact+delay",
            FuzeDelaySeconds = 0.25,
        };
        var delayedCat = new Dictionary<string, StoreDefinition> { [delayedDef.Id] = delayedDef };
        var delayedState = new WorldDestructionState(config);
        var delayedIndex = new ObstacleIndex(new[] { tallHouse }, 32.0, 0, 0, 0.0, 0.0) { DamageReader = delayedState };
        var delayedResolver = new StructureDamageResolver(delayedIndex, delayedState);
        var delayedStores = new StoreSystem(MakeLoadout(delayedDef.Id, 1), delayedCat, delayedResolver);
        delayedStores.Step(true, false, Quat.Identity, new Vec3(0.0, 0.0, 40.0), Vec3.Zero, FlatGround.Instance, Dt);
        DetonationEvent? delayedBlast = null;
        int ticksUntilDetonation = 0;
        for (int t = 0; t < 240 * 5 && delayedStores.FallingCount > 0; t++)
        {
            delayedStores.Step(false, false, Quat.Identity, new Vec3(0.0, 0.0, 40.0), Vec3.Zero, FlatGround.Instance, Dt);
            ticksUntilDetonation++;
            if (delayedStores.DetonationCount > 0)
            {
                delayedBlast = delayedStores.DetonationAt(0);
            }
        }

        Assert.NotNull(delayedBlast);
        Assert.InRange(delayedBlast!.Value.Position.Z, 29.9, 30.1);
        // Free-fall 10 m takes ~1.43 s + 0.25 s delay = ~1.68 s (~403 ticks).
        Assert.True(ticksUntilDetonation > 390);
        Assert.Equal(DamageStage.Rubble, delayedState.GetBuildingFlags(0, 0, targetId, 0.0, 0.0).Stage);
    }

    [Fact]
    public void StoreSystem_RocketDirectWallImpact_StopsAtWallAndDamagesBuilding()
    {
        Dictionary<string, StoreDefinition> stores = LoadStores();
        DestructionConfig config = LoadDestructionConfig();
        var state = new WorldDestructionState(config);

        // A 12 m tall barn sitting at north = 120 m (south face at north = 114 m).
        ulong barnId = 88UL << 3;
        var barn = MakeBuildingBox(barnId, 0.0, 120.0, 8.0, 6.0, 0.0, 9.0, 12.0, "barn");
        var index = new ObstacleIndex(new[] { barn }, 32.0, 0, 0, 0.0, 0.0) { DamageReader = state };
        var resolver = new StructureDamageResolver(index, state);

        // Launch 2x RP-3 60 lb rockets level heading north (+Y) at z = 6 m from (0, 20, 6).
        // Quat.FromHeading(0.0) rotates body +X onto world +Y (north).
        Quat headingNorth = Quat.FromHeading(0.0);
        var rocketSys = new StoreSystem(MakeLoadout("rp3-60", 2, ReleaseMode.Single), stores, resolver);
        DetonationEvent? firstHit = null;
        int detonations = 0;
        for (int tick = 0; tick < 240 * 3; tick++)
        {
            resolver.CurrentTick = (uint)tick;
            bool fire = tick == 0 || tick == 60;
            rocketSys.Step(fire, false, headingNorth, new Vec3(0.0, 20.0, 6.0),
                new Vec3(0.0, 100.0, 0.0), FlatGround.Instance, Dt);
            if (rocketSys.DetonationCount > 0)
            {
                firstHit ??= rocketSys.DetonationAt(0);
                detonations += rocketSys.DetonationCount;
            }
        }

        Assert.Equal(2, detonations);
        Assert.NotNull(firstHit);
        // Stopped at the south wall face (north == 114 m, well above ground z > 1 m).
        Assert.InRange(firstHit!.Value.Position.Y, 113.9, 114.1);
        Assert.True(firstHit.Value.Position.Z > 1.0);
        // 2x RP-3 (144 dmg each = 288 / 300 HP -> 12 HP = 4% <= 15%) reduces barn to Rubble.
        Assert.Equal(DamageStage.Rubble, state.GetBuildingFlags(0, 0, barnId, 0.0, 120.0).Stage);
    }

    [Fact]
    public void StoreSystem_NullHook_IsBitIdenticalToBaseline()
    {
        Dictionary<string, StoreDefinition> stores = LoadStores();
        LoadoutDefinition loadout = MakeLoadout("an-m64-500", 1);

        (DetonationEvent evt, double targetHp) Run(StoreSystem system)
        {
            var target = new DamageTarget
            {
                Position = new Vec3(5.0, 0.0, 0.0),
                Radius = 4.0,
                MaxHealth = 1000.0,
                Health = 1000.0,
            };
            system.AddTarget(target);
            system.Step(true, false, Quat.Identity, new Vec3(0.0, 0.0, 200.0),
                new Vec3(80.0, 0.0, 0.0), FlatGround.Instance, Dt);
            DetonationEvent last = default;
            for (int t = 0; t < 240 * 20 && system.FallingCount > 0; t++)
            {
                system.Step(false, false, Quat.Identity, new Vec3(0.0, 0.0, 200.0),
                    new Vec3(80.0, 0.0, 0.0), FlatGround.Instance, Dt);
                if (system.DetonationCount > 0)
                {
                    last = system.DetonationAt(0);
                }
            }

            return (last, target.Health);
        }

        (DetonationEvent aEvt, double aHp) = Run(new StoreSystem(loadout, stores));
        (DetonationEvent bEvt, double bHp) = Run(new StoreSystem(loadout, stores, structureImpactHandler: null));

        Assert.Equal(BitConverter.DoubleToInt64Bits(aEvt.Position.X), BitConverter.DoubleToInt64Bits(bEvt.Position.X));
        Assert.Equal(BitConverter.DoubleToInt64Bits(aEvt.Position.Y), BitConverter.DoubleToInt64Bits(bEvt.Position.Y));
        Assert.Equal(BitConverter.DoubleToInt64Bits(aEvt.Position.Z), BitConverter.DoubleToInt64Bits(bEvt.Position.Z));
        Assert.Equal(BitConverter.DoubleToInt64Bits(aHp), BitConverter.DoubleToInt64Bits(bHp));
    }

    // ------------------------------------------------------------------ determinism & zero allocations

    [Fact]
    public void Determinism_BoxOrderIndependent_SameInputsProduceIdenticalStateHash()
    {
        StoreDefinition bomb = LoadStores()["uk-mc-1000"];
        DestructionConfig config = LoadDestructionConfig();

        var boxes = new List<ObstacleBox>();
        for (int i = 0; i < 16; i++)
        {
            boxes.Add(MakeBuildingBox((ulong)(i + 1) << 3,
                100.0 + (i % 4) * 14.0, 100.0 + (i / 4) * 14.0,
                5.0, 4.0, 0.0, 7.0, 10.0, i % 3 == 0 ? "townhouse" : "house"));
        }

        ulong RunWithOrder(ObstacleBox[] orderedBoxes)
        {
            var state = new WorldDestructionState(config);
            var index = new ObstacleIndex(orderedBoxes, 32.0, 0, 0, 0.0, 0.0) { DamageReader = state };
            var resolver = new StructureDamageResolver(index, state);

            resolver.ResolveDetonation(new Vec3(114.0, 114.0, 0.0), bomb.DamageRadiusM, bomb.ExplosiveMassKg, 100);
            resolver.ResolveDetonation(new Vec3(130.0, 125.0, 0.0), bomb.DamageRadiusM, bomb.ExplosiveMassKg, 340);
            state.StepFire(50_000);
            return state.StateHash();
        }

        ObstacleBox[] forward = boxes.ToArray();
        ObstacleBox[] reversed = boxes.AsEnumerable().Reverse().ToArray();
        ulong hashForward = RunWithOrder(forward);
        ulong hashReversed = RunWithOrder(reversed);
        Assert.Equal(hashForward, hashReversed);
    }

    [Fact]
    public void StoreSystemStep_WithResolverAfterPrewarm_AllocatesZeroBytes()
    {
        Dictionary<string, StoreDefinition> stores = LoadStores();
        DestructionConfig config = LoadDestructionConfig();

        var boxes = new List<ObstacleBox>();
        for (int gx = 0; gx < 5; gx++)
        {
            for (int gy = 0; gy < 5; gy++)
            {
                ulong id = (ulong)(gx * 5 + gy + 1) << 3;
                boxes.Add(MakeBuildingBox(id,
                    80.0 + gx * 12.0, 80.0 + gy * 12.0,
                    4.5, 4.0, 0.0, 8.0, 11.0, (gx + gy) % 2 == 0 ? "house" : "townhouse"));
            }
        }

        // Also include a landmark and a deferred bridge box in the blast zone.
        boxes.Add(new ObstacleBox(104.0, 104.0, 0.0, 6.0, 6.0, 0.0, 20.0,
            StructureIdentity.LandmarkKeyBase | 0x0000_9999UL, 16.0,
            DestructionConfig.ArchetypeIndexForName("church"),
            ObstacleBoxFlags.Landmark | ObstacleBoxFlags.Destructible));
        boxes.Add(new ObstacleBox(100.0, 100.0, 0.0, 10.0, 4.0, 0.0, 3.0,
            0UL, 3.0, DestructionConfig.UnknownArchetypeIndex,
            ObstacleBoxFlags.DeferredBridgeOrDam));

        var state = new WorldDestructionState(config);
        state.Prewarm(cellCount: 4, entriesPerCell: 64, landmarkCount: 8);
        var index = new ObstacleIndex(boxes, 32.0, 0, 0, 0.0, 0.0) { DamageReader = state };
        var resolver = new StructureDamageResolver(index, state);
        LoadoutDefinition loadout = MakeLoadout("an-m64-500", 4, ReleaseMode.Single);

        // Warm up JIT and all code paths (release, free fall, direct roof hit, ground hit, blast, fire).
        var warmupStores = new StoreSystem(loadout, stores, resolver);
        RunStick(warmupStores, resolver, state);
        Assert.True(state.TotalTrackedBuildings > 0);
        Assert.Equal(1, state.TrackedLandmarkCount);

        // Reset state (keeps pooled cell containers) and allocate a fresh StoreSystem before each attempt.
        StoreSystem? probeStores = null;
        long allocated = AllocationProbe.MinAllocatedBytes(
            beforeAttempt: () =>
            {
                state.Reset();
                probeStores = new StoreSystem(loadout, stores, resolver);
            },
            body: () => RunStick(probeStores!, resolver, state));

        Assert.True(state.TotalTrackedBuildings > 0);
        Assert.Equal(1, state.TrackedLandmarkCount);
        Assert.Equal(0L, allocated);

        static void RunStick(StoreSystem sys, StructureDamageResolver res, WorldDestructionState st)
        {
            for (int tick = 0; tick < 240 * 8; tick++)
            {
                res.CurrentTick = (uint)tick;
                bool release = tick == 10 || tick == 40 || tick == 70 || tick == 100;
                double east = 90.0 + tick * 0.15;
                sys.Step(release, false, Quat.Identity, new Vec3(east, 104.0, 50.0),
                    Vec3.Zero, FlatGround.Instance, Dt);
                st.StepFire((uint)tick);
            }
        }
    }

    // ------------------------------------------------------------------ engine-free headless scenario

    [Fact]
    public void HeadlessScenario_BombStickOverSyntheticBlock_ReproducibleHashAndRuinFlyThrough()
    {
        Dictionary<string, StoreDefinition> stores = LoadStores();
        DestructionConfig config = LoadDestructionConfig();
        AircraftDefinition p47 = LoadAircraft("p47d-25");

        // Build a synthetic Normandy street block along north = 0..400 m (aircraft flies north at east = 0):
        // - 50 m church spire at (0, 260) (archetype church_tower, 2400 HP)
        // - Houses & townhouses lining the street
        // - A stone bridge at (0, 280) that must stay completely untouched
        const ulong spireId = (500UL << 3) | 7UL;
        const ulong bridgeLmKey = StructureIdentity.LandmarkKeyBase | 0x0000_5555UL;

        ObstacleBox[] BuildStreet()
        {
            var list = new List<ObstacleBox>
            {
                MakeBuildingBox(spireId, 0.0, 260.0, 6.0, 6.0, -0.4, 20.0, 50.0, "church_tower"),
                MakeBuildingBox(501UL << 3, -14.0, 255.0, 6.0, 5.0, -0.4, 6.0, 9.0, "house"),
                MakeBuildingBox(502UL << 3, 14.0, 265.0, 8.0, 5.0, -0.4, 9.0, 12.0, "townhouse"),
                MakeBuildingBox(503UL << 3, -12.0, 285.0, 6.0, 5.0, -0.4, 6.0, 9.0, "house"),
                MakeBuildingBox(504UL << 3, 12.0, 295.0, 8.0, 5.0, -0.4, 9.0, 12.0, "townhouse"),
                MakeBuildingBox(505UL << 3, 0.0, 320.0, 12.0, 8.0, -0.4, 12.0, 14.0, "industrial"),
            };
            list.AddRange(LandmarkObstacles.Build(new LandmarkDefinition
            {
                Key = bridgeLmKey,
                Id = "street-bridge",
                Kind = "bridge_arch",
                Style = "through",
                HeightMeters = 10.0,
                Spans = 1,
                CentreEast = 0.0,
                CentreNorth = 278.0,
                Ring = new[] { -20.0, 274.0, 20.0, 274.0, 20.0, 282.0, -20.0, 282.0 },
            }, FlatGround.Instance));
            return list.ToArray();
        }

        (ulong hash, WorldDestructionState state, ObstacleIndex index) RunRaid()
        {
            var state = new WorldDestructionState(config);
            var index = new ObstacleIndex(BuildStreet(), 32.0, 0, 0, 0.0, 0.0) { DamageReader = state };
            var resolver = new StructureDamageResolver(index, state);

            // Bomber with 4x 1,000 lb MC bombs released in a stick from 220 m altitude heading north.
            LoadoutDefinition stick = MakeLoadout("uk-mc-1000", 4, ReleaseMode.Single);
            var bomber = new AircraftSimulator(p47,
                AircraftState.CreateAirborne(p47, 220.0, 100.0, 0.0, 0.0, -480.0),
                FlatGround.Instance, obstacles: index, loadout: stick, storeCatalogue: stores);
            bomber.Stores.StructureImpactHandler = resolver;
            // Level-trimmed bomb run (ADR-0018: the untrimmed spawn's pitch transient no longer
            // gets the spurious -omega x v lift, so it would move the stick off the target).
            AirborneTrimResult trim = AirborneSpawnTrimmer.SolveAndSettle(
                bomber, headingRad: 0.0, speedMs: 100.0, flightPathAngleRad: 0.0, gearDown: 0.0, flaps: 0.0);

            // Drop 4 bombs spaced 0.25 s apart so the stick brackets y = 240..320 m.
            int detonations = 0;
            for (int tick = 0; tick < 240 * 14; tick++)
            {
                resolver.CurrentTick = (uint)tick;
                bool release = tick == 100 || tick == 160 || tick == 220 || tick == 280;
                bomber.Step(new Controls(
                    Throttle: trim.Throttle, TrimElevator: trim.TrimElevator, TrimAileron: trim.TrimAileron,
                    TrimRudder: trim.TrimRudder, GearDown: 0.0, Release: release), Dt);
                detonations += bomber.Stores.DetonationCount;
                state.StepFire((uint)tick);
            }

            Assert.Equal(4, detonations);
            Assert.False(bomber.Crashed);
            return (state.StateHash(), state, index);
        }

        (ulong hashA, WorldDestructionState stateA, ObstacleIndex indexA) = RunRaid();
        (ulong hashB, _, _) = RunRaid();

        // Bit-identical deterministic state across two runs.
        Assert.Equal(hashA, hashB);

        // Spire and street buildings collapsed; bridge stayed completely untouched.
        Assert.Equal(DamageStage.Rubble, stateA.GetBuildingFlags(0, 0, spireId, 0.0, 260.0).Stage);
        Assert.Equal(BuildingDamageFlags.Intact, stateA.GetLandmarkFlags(bridgeLmKey));
        Assert.Equal(0, stateA.TrackedLandmarkCount);
        Assert.True(stateA.TotalTrackedBuildings >= 4);

        // Second aircraft flies at 30 m altitude right through where the 50 m spire stood -> passes cleanly!
        AircraftDefinition trainer = AircraftDefinition.TrainingAircraft;
        var flyThrough = new AircraftSimulator(trainer,
            AircraftState.CreateAirborne(trainer, 30.0, 120.0, 0.0, 0.0, 0.0),
            FlatGround.Instance, obstacles: indexA);
        AirborneTrimResult level = AirborneSpawnTrimmer.SolveAndSettle(
            flyThrough, headingRad: 0.0, speedMs: 120.0, flightPathAngleRad: 0.0, gearDown: 0.0, flaps: 0.0);
        for (int i = 0; i < 4 * 240; i++)
        {
            flyThrough.Step(new Controls(
                Throttle: level.Throttle, TrimElevator: level.TrimElevator, TrimAileron: level.TrimAileron,
                TrimRudder: level.TrimRudder, GearDown: 0.0), Dt);
        }

        Assert.False(flyThrough.Crashed);
        Assert.True(flyThrough.State.Position.Y > 300.0);
    }
}
