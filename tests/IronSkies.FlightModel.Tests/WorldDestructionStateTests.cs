using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Spec 0022 D1.2: <see cref="WorldDestructionState"/> sparse per-cell storage,
/// monotonic revisions, 64-entry delta ring, 1,024/cell cap + 16x16 razed-sector
/// promotion, 65,536 server-wide soft cap, uncapped landmarks, deterministic fire
/// burn-down, stable state hash, and zero-allocation hot paths.
/// </summary>
public sealed class WorldDestructionStateTests
{
    private const byte HouseArchetype = 0;      // maxHp = 600
    private const byte TownhouseArchetype = 1;  // maxHp = 1000
    private const byte BarnArchetype = 4;       // maxHp = 300
    private const byte FortArchetype = 14;      // maxHp = 15000

    private static DestructionConfig MakeConfigWithFixedFireChance(double fireChance,
        int activeFireSeconds = 180, int smoulderingSeconds = 300)
    {
        DestructionConfig baseCfg = DestructionConfig.CreateDefault();
        var map = new Dictionary<string, BuildingArchetypeHardness>(StringComparer.OrdinalIgnoreCase);
        for (int i = 0; i < StructureCell.Archetypes.Length; i++)
        {
            string name = StructureCell.Archetypes[i];
            BuildingArchetypeHardness h = baseCfg.GetHardness(name);
            map[name] = new BuildingArchetypeHardness(h.MaxHp, fireChance, h.RubbleHeightM);
        }

        foreach (string kind in DestructionConfig.RequiredLandmarkKinds)
        {
            BuildingArchetypeHardness h = baseCfg.GetHardness(kind);
            map[kind] = new BuildingArchetypeHardness(h.MaxHp, fireChance, h.RubbleHeightM);
        }

        return new DestructionConfig(
            baseCfg.LightThresholdPercent,
            baseCfg.GuttedThresholdPercent,
            baseCfg.RubbleThresholdPercent,
            activeFireSeconds,
            smoulderingSeconds,
            new BuildingArchetypeHardness(1000, fireChance, 2.2),
            map);
    }

    private static BuildingDamageRequest MakeRequest(
        int cellX,
        int cellY,
        ulong canonicalId,
        double localEastM,
        double localNorthM,
        byte archetype,
        double blastDamage,
        byte breach = 0,
        uint tick = 0) =>
        new()
        {
            CellX = cellX,
            CellY = cellY,
            CanonicalId = canonicalId,
            LocalEastM = localEastM,
            LocalNorthM = localNorthM,
            ArchetypeIndex = archetype,
            BlastDamage = blastDamage,
            BreachVariant = breach,
            Tick = tick,
        };

    // ------------------------------------------------------------------ defaults & transitions

    [Fact]
    public void FreshState_HasExpectedDefaultsAndEmptyQueries()
    {
        var state = new WorldDestructionState();
        Assert.Equal(1024, state.MaxTrackedPerCell);
        Assert.Equal(65536, state.MaxTrackedGlobal);
        Assert.Equal(240, state.TicksPerSecond);
        Assert.Equal(0, state.ActiveCellCount);
        Assert.Equal(0, state.TotalTrackedBuildings);
        Assert.Equal(0, state.TrackedLandmarkCount);
        Assert.Equal(0u, state.LandmarkRevision);
        Assert.Equal(0u, state.GetCellRevision(7, 131));
        Assert.Equal(BuildingDamageFlags.Intact, state.GetBuildingFlags(7, 131, 1000UL << 3, 500, 500));
        Assert.Equal(BuildingDamageFlags.Intact, state.GetLandmarkFlags(StructureIdentity.LandmarkKeyBase | 1UL));
        Assert.True(state.GetRazedMask(7, 131).IsEmpty);
    }

    [Fact]
    public void DamageStages_SubThresholdDoesNotBumpRevision_StageTransitionsDo()
    {
        var state = new WorldDestructionState(MakeConfigWithFixedFireChance(0.0));
        ulong id = 100UL << 3;

        // Townhouse maxHp = 1000. 50 dmg -> 950 HP (> 90%) -> still Intact, 0 revision bump!
        DamageApplyResult r0 = state.ApplyBuildingDamage(
            MakeRequest(0, 0, id, 100, 100, TownhouseArchetype, 50.0, breach: 1, tick: 10));
        Assert.Equal(DamageStage.Intact, r0.CurrentFlags.Stage);
        Assert.Equal((ushort)950, r0.RemainingHp);
        Assert.False(r0.WireStateChanged);
        Assert.Equal(0u, state.GetCellRevision(0, 0));

        // Another 50 dmg -> 900 HP (== 90%) -> Light! Revision bumps to 1.
        DamageApplyResult r1 = state.ApplyBuildingDamage(
            MakeRequest(0, 0, id, 100, 100, TownhouseArchetype, 50.0, breach: 2, tick: 11));
        Assert.Equal(DamageStage.Light, r1.CurrentFlags.Stage);
        Assert.Equal((byte)2, r1.CurrentFlags.BreachVariant);
        Assert.True(r1.StageChanged);
        Assert.True(r1.WireStateChanged);
        Assert.Equal(1u, state.GetCellRevision(0, 0));

        // 100 dmg -> 800 HP (still Light) -> no revision bump!
        DamageApplyResult r2 = state.ApplyBuildingDamage(
            MakeRequest(0, 0, id, 100, 100, TownhouseArchetype, 100.0, breach: 3, tick: 12));
        Assert.Equal(DamageStage.Light, r2.CurrentFlags.Stage);
        Assert.Equal((byte)2, r2.CurrentFlags.BreachVariant); // breach quadrant kept until stage changes
        Assert.False(r2.WireStateChanged);
        Assert.Equal(1u, state.GetCellRevision(0, 0));

        // 200 dmg -> 600 HP (== 60%) -> Gutted! Revision bumps to 2.
        DamageApplyResult r3 = state.ApplyBuildingDamage(
            MakeRequest(0, 0, id, 100, 100, TownhouseArchetype, 200.0, breach: 3, tick: 13));
        Assert.Equal(DamageStage.Gutted, r3.CurrentFlags.Stage);
        Assert.Equal((byte)3, r3.CurrentFlags.BreachVariant);
        Assert.True(r3.StageChanged);
        Assert.Equal(2u, state.GetCellRevision(0, 0));

        // 450 dmg -> 150 HP (== 15%) -> Rubble! Revision bumps to 3.
        DamageApplyResult r4 = state.ApplyBuildingDamage(
            MakeRequest(0, 0, id, 100, 100, TownhouseArchetype, 450.0, breach: 0, tick: 14));
        Assert.Equal(DamageStage.Rubble, r4.CurrentFlags.Stage);
        Assert.Equal((ushort)150, r4.RemainingHp);
        Assert.Equal(3u, state.GetCellRevision(0, 0));

        // Overkill 5000 dmg clamps HP to 0 and stays Rubble without bumping revision.
        DamageApplyResult r5 = state.ApplyBuildingDamage(
            MakeRequest(0, 0, id, 100, 100, TownhouseArchetype, 5000.0, breach: 1, tick: 15));
        Assert.Equal(DamageStage.Rubble, r5.CurrentFlags.Stage);
        Assert.Equal((ushort)0, r5.RemainingHp);
        Assert.False(r5.WireStateChanged);
        Assert.Equal(3u, state.GetCellRevision(0, 0));

        // Non-positive or NaN blast is a safe no-op.
        DamageApplyResult noop = state.ApplyBuildingDamage(
            MakeRequest(0, 0, id, 100, 100, TownhouseArchetype, 0.0));
        Assert.False(noop.WireStateChanged);
        Assert.Equal((ushort)0, noop.RemainingHp);
    }

    // ------------------------------------------------------------------ 1,024 per-cell cap, eviction & razed-sector promotion

    [Fact]
    public void PerCellCap_EvictsOldestLightBeforePromotingRazedSector()
    {
        var state = new WorldDestructionState(MakeConfigWithFixedFireChance(0.0), maxTrackedPerCell: 4, maxTrackedGlobal: 16);

        // Fill cell (1,1) with 2 Light entries (oldest first) + 2 Rubble entries.
        ulong lightOldest = 1UL << 3;
        ulong lightNewer = 2UL << 3;
        ulong rubbleA = 3UL << 3;
        ulong rubbleB = 4UL << 3;
        ulong incoming = 5UL << 3;

        state.ApplyBuildingDamage(MakeRequest(1, 1, lightOldest, 10, 10, TownhouseArchetype, 150.0, tick: 1));
        state.ApplyBuildingDamage(MakeRequest(1, 1, lightNewer, 10, 10, TownhouseArchetype, 150.0, tick: 2));
        state.ApplyBuildingDamage(MakeRequest(1, 1, rubbleA, 300, 300, TownhouseArchetype, 1000.0, tick: 3));
        state.ApplyBuildingDamage(MakeRequest(1, 1, rubbleB, 310, 310, TownhouseArchetype, 1000.0, tick: 4));

        Assert.Equal(4, state.GetCellTrackedCount(1, 1));
        Assert.True(state.GetRazedMask(1, 1).IsEmpty);

        // 5th building arrives: oldest Light entry must be evicted; no razed-sector promotion yet!
        DamageApplyResult res = state.ApplyBuildingDamage(
            MakeRequest(1, 1, incoming, 600, 600, TownhouseArchetype, 1000.0, tick: 5));

        Assert.False(res.SectorPromoted);
        Assert.Equal(4, state.GetCellTrackedCount(1, 1));
        Assert.True(state.GetRazedMask(1, 1).IsEmpty);
        Assert.Equal(DamageStage.Intact, state.GetBuildingFlags(1, 1, lightOldest, 10, 10).Stage);
        Assert.Equal(DamageStage.Light, state.GetBuildingFlags(1, 1, lightNewer, 10, 10).Stage);
        Assert.Equal(DamageStage.Rubble, state.GetBuildingFlags(1, 1, rubbleA, 300, 300).Stage);
        Assert.Equal(DamageStage.Rubble, state.GetBuildingFlags(1, 1, rubbleB, 310, 310).Stage);
        Assert.Equal(DamageStage.Rubble, state.GetBuildingFlags(1, 1, incoming, 600, 600).Stage);
    }

    [Fact]
    public void PerCellCap_1024Ruins_PromotesMostDestroyedSubSectorAndNeverRepairsARuin()
    {
        // Use the exact owner-approved 1,024 per-cell cap.
        var state = new WorldDestructionState(MakeConfigWithFixedFireChance(0.0));
        Assert.Equal(1024, state.MaxTrackedPerCell);

        // Put 200 Rubble buildings in sub-sector (sx=5, sy=3) -> east=650, north=400,
        // and 824 Gutted/Rubble buildings scattered across other sub-sectors.
        int hotSector = WorldDestructionState.ComputeSubSector(650.0, 400.0);
        var allRuins = new List<(ulong Id, double East, double North)>(1025);

        for (int i = 0; i < 200; i++)
        {
            ulong id = (ulong)(i + 1) << 3;
            double e = 625.0 + (i % 100);
            double n = 375.0 + (i / 100) * 10.0;
            state.ApplyBuildingDamage(MakeRequest(7, 131, id, e, n, HouseArchetype, 600.0, tick: (uint)i));
            allRuins.Add((id, e, n));
        }

        for (int i = 200; i < 1024; i++)
        {
            ulong id = (ulong)(i + 1) << 3;
            int sx = (i - 200) % 16;
            int sy = ((i - 200) / 16) % 16;
            if ((sy << 4 | sx) == hotSector)
            {
                sx = (sx + 1) & 15;
            }

            double e = sx * 125.0 + 10.0;
            double n = sy * 125.0 + 10.0;
            // Half Gutted (300 dmg on 600 HP), half Rubble (600 dmg).
            double dmg = (i % 2 == 0) ? 300.0 : 600.0;
            state.ApplyBuildingDamage(MakeRequest(7, 131, id, e, n, HouseArchetype, dmg, tick: (uint)i));
            allRuins.Add((id, e, n));
        }

        Assert.Equal(1024, state.GetCellTrackedCount(7, 131));
        Assert.True(state.GetRazedMask(7, 131).IsEmpty);

        // 1,025th building in an untouched sub-sector (sx=0, sy=0) forces razed-sector promotion.
        ulong id1025 = 5000UL << 3;
        DamageApplyResult promoted = state.ApplyBuildingDamage(
            MakeRequest(7, 131, id1025, 10.0, 10.0, HouseArchetype, 600.0, tick: 2000));
        allRuins.Add((id1025, 10.0, 10.0));

        Assert.True(promoted.SectorPromoted);
        Assert.Equal(hotSector, promoted.PromotedSubSector);
        Assert.True(state.GetRazedMask(7, 131).IsSet(hotSector));
        Assert.Equal(1, state.GetRazedMask(7, 131).PopCount());
        // 200 entries in hotSector freed, 1 new entry added -> 825 tracked!
        Assert.Equal(825, state.GetCellTrackedCount(7, 131));
        Assert.Equal(825, state.TotalTrackedBuildings);

        // CRITICAL INVARIANT: not a single one of the 1,025 ruins was repaired!
        foreach ((ulong id, double e, double n) in allRuins)
        {
            BuildingDamageFlags f = state.GetBuildingFlags(7, 131, id, e, n);
            Assert.True(f.IsStructurallyCollapsed,
                $"Building {id:X} at ({e},{n}) regressed to {f} after saturation!");
        }

        // Damaging an untouched building inside the newly razed sub-sector is a no-op
        // (AlreadyRazed = true, does not consume an individual slot).
        int countBefore = state.GetCellTrackedCount(7, 131);
        DamageApplyResult insideRazed = state.ApplyBuildingDamage(
            MakeRequest(7, 131, 99999UL << 3, 650.0, 400.0, HouseArchetype, 600.0, tick: 2001));
        Assert.True(insideRazed.AlreadyRazed);
        Assert.True(insideRazed.CurrentFlags.IsStructurallyCollapsed);
        Assert.Equal(countBefore, state.GetCellTrackedCount(7, 131));
    }

    [Fact]
    public void RazedBuildingFlags_ProducesRealisticMixOfRubbleAndGutted()
    {
        int gutted = 0;
        int rubble = 0;
        for (ulong i = 1; i <= 1000; i++)
        {
            BuildingDamageFlags f = WorldDestructionState.RazedBuildingFlags(i << 3);
            Assert.Equal(FireState.BurnedOut, f.Fire);
            if (f.Stage == DamageStage.Gutted) gutted++;
            else if (f.Stage == DamageStage.Rubble) rubble++;
            else Assert.Fail($"Unexpected razed stage {f.Stage}");
        }

        // Expect ~15% Gutted, ~85% Rubble.
        Assert.InRange(gutted, 100, 210);
        Assert.Equal(1000, gutted + rubble);
    }

    [Fact]
    public void RazedSectorMask_RoundTrips32BytesAndClampsSubSectorCoordinates()
    {
        RazedSectorMask mask = default;
        Assert.True(mask.IsEmpty);

        Assert.True(mask.Set(0, 0));
        Assert.False(mask.Set(0, 0)); // idempotent
        Assert.True(mask.Set(15, 0));
        Assert.True(mask.Set(7, 8));
        Assert.True(mask.Set(15, 15));
        Assert.Equal(4, mask.PopCount());

        Span<byte> buf = stackalloc byte[RazedSectorMask.ByteSize];
        mask.WriteTo(buf);
        RazedSectorMask decoded = RazedSectorMask.ReadFrom(buf);
        Assert.Equal(mask, decoded);
        Assert.True(decoded.IsSet(0, 0));
        Assert.True(decoded.IsSet(15, 0));
        Assert.True(decoded.IsSet(7, 8));
        Assert.True(decoded.IsSet(15, 15));
        Assert.False(decoded.IsSet(1, 0));

        // Clamping for cell-edge overhangs (< 0 or >= 2000 m).
        Assert.Equal(0, WorldDestructionState.ComputeSubSector(-50.0, -10.0));
        Assert.Equal(0, WorldDestructionState.ComputeSubSector(0.0, 0.0));
        Assert.Equal(1, WorldDestructionState.ComputeSubSector(125.0, 0.0));
        Assert.Equal(16, WorldDestructionState.ComputeSubSector(0.0, 125.0));
        Assert.Equal(255, WorldDestructionState.ComputeSubSector(1999.9, 1999.9));
        Assert.Equal(255, WorldDestructionState.ComputeSubSector(2050.0, 2100.0));
    }

    // ------------------------------------------------------------------ global soft cap & uncapped landmarks

    [Fact]
    public void GlobalSoftCap_EvictsLightFirstThenPromotesDensestCell_NeverTouchesLandmarks()
    {
        var state = new WorldDestructionState(
            MakeConfigWithFixedFireChance(0.0),
            maxTrackedPerCell: 6,
            maxTrackedGlobal: 8);

        // Damage 3 landmarks — must never count toward TotalTrackedBuildings or be evicted.
        ulong lm1 = StructureIdentity.LandmarkKeyBase | 0x1111UL;
        ulong lm2 = StructureIdentity.LandmarkKeyBase | 0x2222UL;
        ulong lm3 = StructureIdentity.LandmarkKeyBase | 0x3333UL;
        state.ApplyLandmarkDamage(lm1, "cathedral", 5000.0, 1, 1);
        state.ApplyLandmarkDamage(lm2, "castle", 5000.0, 2, 2);
        state.ApplyLandmarkDamage(lm3, "works", 2000.0, 3, 3);
        Assert.Equal(3, state.TrackedLandmarkCount);
        Assert.Equal(0, state.TotalTrackedBuildings);

        // Cell (0,0): 1 Light (oldest) + 4 Rubble in sector (0,0) = 5 buildings.
        ulong cell0Light = 10UL << 3;
        state.ApplyBuildingDamage(MakeRequest(0, 0, cell0Light, 500, 500, TownhouseArchetype, 150.0, tick: 10));
        for (int i = 0; i < 4; i++)
        {
            state.ApplyBuildingDamage(MakeRequest(0, 0, (ulong)(20 + i) << 3, 10 + i, 10, HouseArchetype, 600.0, tick: (uint)(11 + i)));
        }

        // Cell (1,0): 3 Rubble = 3 buildings. Total globally = 8 (at global cap!).
        for (int i = 0; i < 3; i++)
        {
            state.ApplyBuildingDamage(MakeRequest(1, 0, (ulong)(100 + i) << 3, 10 + i, 10, HouseArchetype, 600.0, tick: (uint)(20 + i)));
        }

        Assert.Equal(8, state.TotalTrackedBuildings);

        // 9th building in cell (2,0) -> global cap evicts oldest Light in cell (0,0)!
        state.ApplyBuildingDamage(MakeRequest(2, 0, 200UL << 3, 10, 10, HouseArchetype, 600.0, tick: 30));
        Assert.Equal(8, state.TotalTrackedBuildings);
        Assert.Equal(DamageStage.Intact, state.GetBuildingFlags(0, 0, cell0Light, 500, 500).Stage);
        Assert.True(state.GetRazedMask(0, 0).IsEmpty);

        // Now all 8 globally tracked buildings are Rubble (cell (0,0) has 4, cell (1,0) has 3, cell (2,0) has 1).
        // 10th building in cell (2,0) -> must promote densest cell (0,0)'s destroyed sub-sector (0,0)!
        state.ApplyBuildingDamage(MakeRequest(2, 0, 201UL << 3, 200, 200, HouseArchetype, 600.0, tick: 31));
        Assert.True(state.GetRazedMask(0, 0).IsSet(0, 0));
        Assert.Equal(0, state.GetCellTrackedCount(0, 0));
        Assert.Equal(5, state.TotalTrackedBuildings); // 3 in (1,0) + 2 in (2,0)

        // All 4 ruins in (0,0) remain collapsed via razed mask, and all 3 landmarks are intact in the landmark store.
        for (int i = 0; i < 4; i++)
        {
            Assert.True(state.GetBuildingFlags(0, 0, (ulong)(20 + i) << 3, 10 + i, 10).IsStructurallyCollapsed);
        }

        Assert.Equal(DamageStage.Rubble, state.GetLandmarkFlags(lm1).Stage);
        Assert.Equal(DamageStage.Rubble, state.GetLandmarkFlags(lm2).Stage);
        Assert.Equal(DamageStage.Rubble, state.GetLandmarkFlags(lm3).Stage);
        Assert.Equal(3, state.TrackedLandmarkCount);
    }

    // ------------------------------------------------------------------ monotonic revisions & 64-entry delta ring

    [Fact]
    public void DeltaRing_RetainsLatest64ChangesAndSignalsWrapForOlderRevisions()
    {
        var state = new WorldDestructionState(MakeConfigWithFixedFireChance(0.0));
        Span<CellDeltaEntry> buf = stackalloc CellDeltaEntry[WorldDestructionState.DeltaRingCapacity];

        // Apply 80 distinct wire-visible changes in cell (5, -2).
        for (uint i = 1; i <= 80; i++)
        {
            state.ApplyBuildingDamage(
                MakeRequest(5, -2, (ulong)i << 3, 100, 100, HouseArchetype, 600.0, tick: i));
        }

        Assert.Equal(80u, state.GetCellRevision(5, -2));

        // Asking from current revision returns 0 entries, true.
        Assert.True(state.TryGetCellDeltasSince(5, -2, 80u, buf, out int written0));
        Assert.Equal(0, written0);

        // Asking for more than 64 revisions ago fails (wrapped -> Phase 3 sends full snapshot).
        Assert.False(state.TryGetCellDeltasSince(5, -2, 15u, buf, out int writtenWrap));
        Assert.Equal(0, writtenWrap);

        // Asking from rev 16 (exactly 64 changes behind 80) succeeds with revisions 17..80!
        Assert.True(state.TryGetCellDeltasSince(5, -2, 16u, buf, out int written64));
        Assert.Equal(64, written64);
        for (int i = 0; i < 64; i++)
        {
            uint expectedRev = 17u + (uint)i;
            Assert.Equal(expectedRev, buf[i].Revision);
            Assert.Equal((ulong)expectedRev << 3, buf[i].CanonicalId);
            Assert.Equal(DamageStage.Rubble, buf[i].Flags.Stage);
            Assert.False(buf[i].IsRazedSector);
        }

        // Asking from rev 75 returns exactly the last 5 changes (76..80).
        Assert.True(state.TryGetCellDeltasSince(5, -2, 75u, buf, out int written5));
        Assert.Equal(5, written5);
        Assert.Equal(76u, buf[0].Revision);
        Assert.Equal(80u, buf[4].Revision);
    }

    [Fact]
    public void RazedSectorPromotion_RecordsDeltaEntryClearsActiveFiresAndHandlesIncomingInSameSector()
    {
        DestructionConfig cfg = MakeConfigWithFixedFireChance(1.0);
        var state = new WorldDestructionState(cfg, maxTrackedPerCell: 4, maxTrackedGlobal: 16);

        // Fill sub-sector (2, 1) with 4 burning Rubble buildings (at cap=4).
        int targetSector = WorldDestructionState.ComputeSubSector(260.0, 140.0);
        for (int i = 0; i < 4; i++)
        {
            state.ApplyBuildingDamage(MakeRequest(3, 4, (ulong)(i + 1) << 3, 260.0 + i, 140.0, HouseArchetype, 600.0, tick: (uint)(10 + i)));
        }

        Assert.Equal(4, state.ActiveFireCount);
        uint revBefore = state.GetCellRevision(3, 4);

        // Sub-threshold scratch (Intact stage, 10 dmg on 15000 HP fort) must NOT trigger razed promotion!
        DamageApplyResult scratch = state.ApplyBuildingDamage(
            MakeRequest(3, 4, 99UL << 3, 10.0, 10.0, FortArchetype, 10.0, tick: 20));
        Assert.False(scratch.SectorPromoted);
        Assert.True(state.GetRazedMask(3, 4).IsEmpty);
        Assert.Equal(revBefore, state.GetCellRevision(3, 4));

        // 5th Rubble building inside the SAME sub-sector (2, 1) promotes (2, 1), clears all 4 entries
        // and their 4 active fires, records a razed-sector delta, and leaves 0 tracked entries!
        DamageApplyResult promoted = state.ApplyBuildingDamage(
            MakeRequest(3, 4, 50UL << 3, 270.0, 145.0, HouseArchetype, 600.0, tick: 21));
        Assert.True(promoted.SectorPromoted);
        Assert.Equal(targetSector, promoted.PromotedSubSector);
        Assert.True(promoted.CurrentFlags.IsStructurallyCollapsed);
        Assert.Equal(0, state.GetCellTrackedCount(3, 4));
        Assert.Equal(0, state.ActiveFireCount);

        Span<CellDeltaEntry> deltas = stackalloc CellDeltaEntry[8];
        Assert.True(state.TryGetCellDeltasSince(3, 4, revBefore, deltas, out int written));
        Assert.Equal(1, written);
        Assert.True(deltas[0].IsRazedSector);
        Assert.Equal((short)targetSector, deltas[0].RazedSubSector);
    }

    [Fact]
    public void ProceduralTopNibbleF_AndLandmarkKeys_AreStrictlyIsolated()
    {
        var state = new WorldDestructionState(MakeConfigWithFixedFireChance(0.0));
        ulong sharedNumericKey = StructureIdentity.LandmarkKeyBase | 0x1234_5678UL;

        // Damage a procedural building with that exact 64-bit value in cell (0,0).
        state.ApplyBuildingDamage(MakeRequest(0, 0, sharedNumericKey, 100, 100, HouseArchetype, 600.0, tick: 1));
        Assert.Equal(DamageStage.Rubble, state.GetBuildingFlags(0, 0, sharedNumericKey, 100, 100).Stage);
        Assert.Equal(BuildingDamageFlags.Intact, state.GetLandmarkFlags(sharedNumericKey));

        // Now lightly damage the landmark with the same key: building stays Rubble, landmark is Light.
        state.ApplyLandmarkDamage(sharedNumericKey, "cathedral", 600.0, 1, 2);
        Assert.Equal(DamageStage.Light, state.GetLandmarkFlags(sharedNumericKey).Stage);
        Assert.Equal(DamageStage.Rubble, state.GetBuildingFlags(0, 0, sharedNumericKey, 100, 100).Stage);

        // CopyCellWireEntries / CopyLandmarkWireEntries exclude Intact sub-threshold entries.
        state.ApplyBuildingDamage(MakeRequest(0, 0, 500UL << 3, 200, 200, FortArchetype, 50.0, tick: 3));
        Span<BuildingWireEntry> cellEntries = stackalloc BuildingWireEntry[8];
        Span<BuildingWireEntry> lmEntries = stackalloc BuildingWireEntry[8];
        Assert.Equal(1, state.CopyCellWireEntries(0, 0, cellEntries));
        Assert.Equal(sharedNumericKey, cellEntries[0].Id);
        Assert.Equal(1, state.CopyLandmarkWireEntries(lmEntries));
        Assert.Equal(sharedNumericKey, lmEntries[0].Id);
    }

    // ------------------------------------------------------------------ deterministic fire burn-down

    [Fact]
    public void FireBurnDown_FollowsExactIntegerTickScheduleForBuildingsAndLandmarks()
    {
        // fireChance = 1.0 guarantees ignition; 10 ticks/sec makes tick arithmetic transparent.
        DestructionConfig cfg = MakeConfigWithFixedFireChance(1.0, activeFireSeconds: 180, smoulderingSeconds: 300);
        var state = new WorldDestructionState(cfg, ticksPerSecond: 10);

        ulong bId = 55UL << 3;
        ulong lmKey = StructureIdentity.LandmarkKeyBase | 0xABCDUL;
        const uint igniteTick = 1000;

        DamageApplyResult bRes = state.ApplyBuildingDamage(
            MakeRequest(0, 0, bId, 200, 200, HouseArchetype, 350.0, tick: igniteTick));
        DamageApplyResult lmRes = state.ApplyLandmarkDamage(lmKey, "church", 1500.0, 1, igniteTick);

        Assert.Equal(FireState.ActiveFire, bRes.CurrentFlags.Fire);
        Assert.Equal(FireState.ActiveFire, lmRes.CurrentFlags.Fire);
        Assert.Equal(2, state.ActiveFireCount);

        // 1 tick before ActiveFire ends (180 * 10 = 1800 ticks elapsed): still ActiveFire.
        Assert.Equal(0, state.StepFire(igniteTick + 1799));
        Assert.Equal(FireState.ActiveFire, state.GetBuildingFlags(0, 0, bId, 200, 200).Fire);
        Assert.Equal(FireState.ActiveFire, state.GetLandmarkFlags(lmKey).Fire);

        // At exactly 1800 ticks elapsed: both transition to Smouldering and bump revisions.
        uint revBefore = state.GetCellRevision(0, 0);
        uint lmRevBefore = state.LandmarkRevision;
        Assert.Equal(2, state.StepFire(igniteTick + 1800));
        Assert.Equal(FireState.Smouldering, state.GetBuildingFlags(0, 0, bId, 200, 200).Fire);
        Assert.Equal(FireState.Smouldering, state.GetLandmarkFlags(lmKey).Fire);
        Assert.Equal(revBefore + 1, state.GetCellRevision(0, 0));
        Assert.Equal(lmRevBefore + 1, state.LandmarkRevision);
        Assert.Equal(2, state.ActiveFireCount);

        // 1 tick before Smouldering ends ((180 + 300) * 10 = 4800 ticks elapsed): still Smouldering.
        Assert.Equal(0, state.StepFire(igniteTick + 4799));
        Assert.Equal(FireState.Smouldering, state.GetBuildingFlags(0, 0, bId, 200, 200).Fire);

        // At exactly 4800 ticks elapsed: both transition to BurnedOut; ActiveFireCount drops to 0.
        Assert.Equal(2, state.StepFire(igniteTick + 4800));
        Assert.Equal(FireState.BurnedOut, state.GetBuildingFlags(0, 0, bId, 200, 200).Fire);
        Assert.Equal(FireState.BurnedOut, state.GetLandmarkFlags(lmKey).Fire);
        Assert.Equal(0, state.ActiveFireCount);

        // Further ticks do nothing.
        Assert.Equal(0, state.StepFire(igniteTick + 10000));
    }

    [Fact]
    public void FireBurnDown_LargeTickJumpTransitionsDirectlyToBurnedOut()
    {
        DestructionConfig cfg = MakeConfigWithFixedFireChance(1.0, activeFireSeconds: 180, smoulderingSeconds: 300);
        var state = new WorldDestructionState(cfg, ticksPerSecond: 240);
        ulong id = 77UL << 3;

        state.ApplyBuildingDamage(MakeRequest(2, 3, id, 100, 100, BarnArchetype, 200.0, tick: 500));
        Assert.Equal(FireState.ActiveFire, state.GetBuildingFlags(2, 3, id, 100, 100).Fire);

        // Jump past 480 s * 240 Hz = 115,200 ticks in one call.
        Assert.Equal(1, state.StepFire(500u + 115_200u));
        Assert.Equal(FireState.BurnedOut, state.GetBuildingFlags(2, 3, id, 100, 100).Fire);
        Assert.Equal(0, state.ActiveFireCount);
    }

    // ------------------------------------------------------------------ deterministic StateHash & Reset

    [Fact]
    public void StateHash_IsDeterministicAndOrderIndependentAcrossCellsBuildingsAndLandmarks()
    {
        var a = new WorldDestructionState();
        var b = new WorldDestructionState();

        ulong emptyHash = a.StateHash();
        Assert.Equal(emptyHash, b.StateHash());

        var req1 = MakeRequest(10, -5, 1001UL << 3, 100, 200, HouseArchetype, 400.0, breach: 1, tick: 50);
        var req2 = MakeRequest(10, -5, 2002UL << 3, 500, 600, TownhouseArchetype, 750.0, breach: 2, tick: 50);
        var req3 = MakeRequest(-3, 42, 3003UL << 3, 1200, 800, BarnArchetype, 300.0, breach: 3, tick: 50);
        ulong lm1 = StructureIdentity.LandmarkKeyBase | 0x1010UL;
        ulong lm2 = StructureIdentity.LandmarkKeyBase | 0x2020UL;

        // Apply in order 1, 2, 3, lm1, lm2 in A; reversed order in B.
        a.ApplyBuildingDamage(in req1);
        a.ApplyBuildingDamage(in req2);
        a.ApplyBuildingDamage(in req3);
        a.ApplyLandmarkDamage(lm1, "cathedral", 2000.0, 1, 50);
        a.ApplyLandmarkDamage(lm2, "castle", 3000.0, 2, 50);

        b.ApplyBuildingDamage(in req3);
        b.ApplyBuildingDamage(in req2);
        b.ApplyBuildingDamage(in req1);
        b.ApplyLandmarkDamage(lm2, "castle", 3000.0, 2, 50);
        b.ApplyLandmarkDamage(lm1, "cathedral", 2000.0, 1, 50);

        ulong hashA = a.StateHash();
        ulong hashB = b.StateHash();
        Assert.NotEqual(emptyHash, hashA);
        Assert.Equal(hashA, hashB);

        // Advancing fire deterministically preserves parity.
        a.StepFire(50u + 180u * 240u);
        b.StepFire(50u + 180u * 240u);
        Assert.Equal(a.StateHash(), b.StateHash());

        // Session Reset returns cleanly to empty hash.
        a.Reset();
        Assert.Equal(emptyHash, a.StateHash());
        Assert.Equal(0, a.ActiveCellCount);
        Assert.Equal(0, a.TotalTrackedBuildings);
        Assert.Equal(0, a.TrackedLandmarkCount);
    }

    // ------------------------------------------------------------------ open-addressing swap-remove integrity

    [Fact]
    public void OpenAddressingTable_HeavyEvictionChurnMaintainsExactLookupIntegrity()
    {
        // Cap 16 per cell, insert 500 Light buildings in sequence so 484 evictions exercise
        // Knuth Algorithm R backward-shift deletion and swap-remove across full wrap-around.
        var state = new WorldDestructionState(
            MakeConfigWithFixedFireChance(0.0),
            maxTrackedPerCell: 16,
            maxTrackedGlobal: 64);

        for (ulong i = 1; i <= 500; i++)
        {
            ulong id = (i * 2654435761UL) << 3; // pseudo-random canonical IDs
            state.ApplyBuildingDamage(
                MakeRequest(0, 0, id, 100, 100, TownhouseArchetype, 150.0, tick: (uint)i));
        }

        Assert.Equal(16, state.GetCellTrackedCount(0, 0));

        // Exactly the newest 16 (485..500) must still be Light; all older 1..484 must be Intact.
        for (ulong i = 1; i <= 484; i++)
        {
            ulong id = (i * 2654435761UL) << 3;
            Assert.Equal(DamageStage.Intact, state.GetBuildingFlags(0, 0, id, 100, 100).Stage);
        }

        for (ulong i = 485; i <= 500; i++)
        {
            ulong id = (i * 2654435761UL) << 3;
            Assert.Equal(DamageStage.Light, state.GetBuildingFlags(0, 0, id, 100, 100).Stage);
        }
    }

    // ------------------------------------------------------------------ allocation-free hot paths (ADR-0007)

    [Fact]
    public void ApplyFireQueryAndHash_DoNotAllocateAfterWarmup()
    {
        DestructionConfig cfg = MakeConfigWithFixedFireChance(1.0, activeFireSeconds: 10, smoulderingSeconds: 20);
        var state = new WorldDestructionState(cfg, maxTrackedPerCell: 64, maxTrackedGlobal: 256, ticksPerSecond: 10);
        state.Prewarm(cellCount: 8, entriesPerCell: 64, landmarkCount: 16);

        BuildingArchetypeHardness cathedralHardness = cfg.GetHardness("cathedral");
        ulong lmKey = StructureIdentity.LandmarkKeyBase | 0xCAFEUL;
        CellDeltaEntry[] deltaBuf = new CellDeltaEntry[WorldDestructionState.DeltaRingCapacity];
        BuildingWireEntry[] wireBuf = new BuildingWireEntry[64];

        void RunHotCycle()
        {
            state.Reset();

            // Saturate cell (0,0) past cap=64 with Light evictions AND razed-sector promotion.
            for (int i = 0; i < 80; i++)
            {
                double e = (i % 4) * 125.0 + 10.0;
                double n = ((i / 4) % 4) * 125.0 + 10.0;
                double dmg = i < 10 ? 150.0 : 1000.0; // first 10 Light (evicted), rest Rubble (triggers promotion)
                var req = MakeRequest(0, 0, (ulong)(i + 1) << 3, e, n, TownhouseArchetype, dmg, (byte)(i & 3), (uint)i);
                _ = state.ApplyBuildingDamage(in req);
            }

            // Re-hit existing entries + landmark + fire burn-down + queries + StateHash.
            var rehit = MakeRequest(0, 0, 75UL << 3, 260.0, 260.0, TownhouseArchetype, 250.0, 2, 100);
            _ = state.ApplyBuildingDamage(in rehit);
            _ = state.ApplyLandmarkDamage(lmKey, cathedralHardness, 2500.0, 1, 100);
            _ = state.StepFire(200);
            _ = state.StepFire(450);
            _ = state.GetBuildingFlags(0, 0, 1UL << 3, 10.0, 10.0);
            _ = state.GetLandmarkFlags(lmKey);
            _ = state.TryGetCellDeltasSince(0, 0, state.GetCellRevision(0, 0) - 4, deltaBuf, out _);
            _ = state.CopyCellWireEntries(0, 0, wireBuf);
            _ = state.StateHash();
        }

        // Warm up JIT and internal pools.
        for (int i = 0; i < 20; i++)
        {
            RunHotCycle();
        }

        long allocated = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 50; i++)
            {
                RunHotCycle();
            }
        });

        Assert.True(allocated == 0,
            $"WorldDestructionState hot cycle allocated {allocated} bytes across 50 full saturation/fire/hash cycles.");
    }

    [Fact]
    public void CellUpdatedAndLandmarksUpdated_FireOnLocalApplyAndFireTransitions_ZeroAlloc()
    {
        DestructionConfig cfg = MakeConfigWithFixedFireChance(1.0, activeFireSeconds: 10, smoulderingSeconds: 20);
        var state = new WorldDestructionState(cfg, maxTrackedPerCell: 8, maxTrackedGlobal: 64, ticksPerSecond: 10);
        state.Prewarm(cellCount: 4, entriesPerCell: 16, landmarkCount: 8);

        int cellEvents = 0;
        uint lastCellRev = 0;
        int lmEvents = 0;
        uint lastLmRev = 0;
        state.CellUpdated += (cx, cy, rev) =>
        {
            if (cx == 0 && cy == 0)
            {
                cellEvents++;
                lastCellRev = rev;
            }
        };
        state.LandmarksUpdated += rev =>
        {
            lmEvents++;
            lastLmRev = rev;
        };

        var req1 = MakeRequest(0, 0, 10UL << 3, 200.0, 200.0, TownhouseArchetype, 250.0, 1, 1);
        DamageApplyResult r1 = state.ApplyBuildingDamage(in req1);
        Assert.True(r1.WireStateChanged);
        Assert.Equal(1, cellEvents);
        Assert.Equal(state.GetCellRevision(0, 0), lastCellRev);

        // Burn-down triggers StepFire notification.
        int fireTransitions = state.StepFire(150); // 15s > 10s ActiveFire -> Smouldering
        Assert.True(fireTransitions >= 1);
        Assert.Equal(2, cellEvents);
        Assert.Equal(state.GetCellRevision(0, 0), lastCellRev);

        // Landmark create + burn-down trigger LandmarksUpdated.
        ulong lmKey = StructureIdentity.LandmarkKeyBase | 0xBEEFUL;
        BuildingArchetypeHardness cathedralHardness = cfg.GetHardness("cathedral");
        _ = state.ApplyLandmarkDamage(lmKey, cathedralHardness, 2500.0, 2, 10);
        Assert.Equal(1, lmEvents);
        Assert.Equal(state.LandmarkRevision, lastLmRev);

        _ = state.StepFire(160);
        Assert.Equal(2, lmEvents);
        Assert.Equal(state.LandmarkRevision, lastLmRev);

        // Allocation-free when events are subscribed.
        var reqHot = MakeRequest(0, 0, 11UL << 3, 220.0, 220.0, TownhouseArchetype, 250.0, 0, 200);
        for (int i = 0; i < 10; i++)
        {
            state.Reset();
            _ = state.ApplyBuildingDamage(in reqHot);
            _ = state.ApplyLandmarkDamage(lmKey, cathedralHardness, 2500.0, 1, 200);
            _ = state.StepFire(400);
        }

        long allocated = AllocationProbe.MinAllocatedBytes(() =>
        {
            state.Reset();
            _ = state.ApplyBuildingDamage(in reqHot);
            _ = state.ApplyLandmarkDamage(lmKey, cathedralHardness, 2500.0, 1, 200);
            _ = state.StepFire(400);
        });
        Assert.Equal(0L, allocated);
    }
}
