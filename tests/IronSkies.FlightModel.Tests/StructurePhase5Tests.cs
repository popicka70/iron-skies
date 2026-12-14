using System;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.World;
using Xunit;

namespace IronSkies.FlightModel.Tests;

public sealed class StructurePhase5Tests
{
    [Fact]
    public void CellToBlock_HandlesPositiveAndNegativeCoordinatesWithEuclideanFloor()
    {
        StructureBlockDamageMask.CellToBlock(0, -3, out int bx, out int by, out int lx, out int ly);
        Assert.Equal(0, bx);
        Assert.Equal(-1, by);
        Assert.Equal(0, lx);
        Assert.Equal(1, ly);

        StructureBlockDamageMask.CellToBlock(-1, -4, out bx, out by, out lx, out ly);
        Assert.Equal(-1, bx);
        Assert.Equal(-1, by);
        Assert.Equal(3, lx);
        Assert.Equal(0, ly);

        StructureBlockDamageMask.CellToBlock(7, 9, out bx, out by, out lx, out ly);
        Assert.Equal(1, bx);
        Assert.Equal(2, by);
        Assert.Equal(3, lx);
        Assert.Equal(1, ly);
    }

    [Fact]
    public void RasterizeBlockMask_IntactReturnsFalse_RazedAndSummaryPopulateExpectedTexels()
    {
        var state = new WorldDestructionState();
        byte[] mask = new byte[StructureBlockDamageMask.MaskByteCount];
        CellBuildingDamageSample[] scratch = new CellBuildingDamageSample[256];
        NetStructureBlockSummary emptySummary = default;

        // Completely intact block -> false, zeroed mask.
        Assert.False(StructureBlockDamageMask.RasterizeBlockMask(
            0, -1, state, in emptySummary, hasSummary: false,
            ReadOnlySpan<ResidentBlockBuildingDamage>.Empty, mask, scratch));
        Assert.All(mask, b => Assert.Equal(0, b));

        // Wire-synced cell without local sub-sector (MaxHp == 0) must NOT stamp (0, 0).
        var wireEntries = new[]
        {
            new BuildingWireEntry(800UL, new BuildingDamageFlags(DamageStage.Rubble)),
        };
        var razedMask = default(RazedSectorMask);
        razedMask.Set(10, 13); // inside cell (0, -3): lx=0, ly=1 -> tx0=40, ty0=116
        state.ApplyWireCellFull(0, -3, 1U, in razedMask, wireEntries);

        Assert.True(StructureBlockDamageMask.RasterizeBlockMask(
            0, -1, state, in emptySummary, hasSummary: false,
            ReadOnlySpan<ResidentBlockBuildingDamage>.Empty, mask, scratch));

        // SW corner texel (0,0) stayed 0 because wire-only entry had no local sub-sector.
        Assert.Equal(0, mask[0]);
        // Razed 125 m sub-sector (10,13) in cell (0,-3) -> block texel (40..43, 116..119) == 255.
        int tx = 10 * 4;
        int ty = ((1 << 4) | 13) * 4;
        Assert.Equal(255, mask[ty * StructureBlockDamageMask.MaskSize + tx]);
        Assert.Equal(255, mask[(ty + 3) * StructureBlockDamageMask.MaskSize + (tx + 3)]);
    }

    [Fact]
    public void RasterizeBlockMask_SummaryAndResidentBuildingsSplatCorrectly()
    {
        byte[] grid = new byte[16 * 16];
        grid[10 * 16 + 12] = 200; // coarse cell (12, 10) -> east ~6250 m, north ~5250 m
        var summary = new NetStructureBlockSummary
        {
            BlockX = 0,
            BlockY = -1,
            BlockRev = 5,
            GridSize = 16,
            DamageGrid = grid,
            DestroyedTowers = Array.Empty<BuildingWireEntry>(),
        };

        var resident = new[]
        {
            new ResidentBlockBuildingDamage(1000.0f, 3000.0f, 12.0f, DamageStage.Rubble),
        };

        byte[] mask = new byte[StructureBlockDamageMask.MaskByteCount];
        CellBuildingDamageSample[] scratch = new CellBuildingDamageSample[16];
        Assert.True(StructureBlockDamageMask.RasterizeBlockMask(
            0, -1, state: null, in summary, hasSummary: true, resident, mask, scratch));

        // Coarse cell (12, 10) centre -> texel (200, 168) > 150.
        Assert.True(mask[168 * StructureBlockDamageMask.MaskSize + 200] >= 180);
        // Resident building at (1000, 3000) -> texel (32, 96) == 250.
        Assert.Equal(250, mask[96 * StructureBlockDamageMask.MaskSize + 32]);
        // Far corner (0, 0) remains 0.
        Assert.Equal(0, mask[0]);
    }

    [Fact]
    public void IsL2ChurchTowerDestroyed_DetectsTowerFromSummaryLocalStateAndRazedMask()
    {
        ulong towerId = (500UL << 3) | 7UL;
        ulong naveId = (500UL << 3);
        ulong procWithLow7 = (1UL << 63) | 7UL;

        var summary = new NetStructureBlockSummary
        {
            BlockX = 0,
            BlockY = -1,
            BlockRev = 1,
            GridSize = 16,
            DamageGrid = new byte[256],
            DestroyedTowers = new[] { new BuildingWireEntry(towerId, new BuildingDamageFlags(DamageStage.Gutted)) },
        };

        Assert.True(StructureBlockDamageMask.IsL2ChurchTowerDestroyed(
            0, -1, towerId, 1064.0f, 3658.0f, state: null, in summary, hasSummary: true));
        Assert.False(StructureBlockDamageMask.IsL2ChurchTowerDestroyed(
            0, -1, naveId, 1064.0f, 3658.0f, state: null, in summary, hasSummary: true));
        Assert.False(StructureBlockDamageMask.IsL2ChurchTowerDestroyed(
            0, -1, procWithLow7, 1064.0f, 3658.0f, state: null, in summary, hasSummary: true));

        // Local razed mask in cell (0, -3) [ly=1 -> northInBlock 2000..4000] hides tower in that sub-sector.
        var state = new WorldDestructionState();
        var razed = default(RazedSectorMask);
        razed.Set(8, 13); // localE 1000..1125, localN 1625..1750
        state.ApplyWireCellFull(0, -3, 1U, in razed, Array.Empty<BuildingWireEntry>());
        NetStructureBlockSummary empty = default;
        Assert.True(StructureBlockDamageMask.IsL2ChurchTowerDestroyed(
            0, -1, towerId, 1064.0f, 2000.0f + 1658.0f, state, in empty, hasSummary: false));
    }

    [Fact]
    public void LandmarkDamageSelector_SelectsSegmentedBridgeDamAndAuthoredFallbacks()
    {
        // Spec 0040: bridges & dams transition through Intact -> Light (scorched) -> ProceduralGutted (segmented breach).
        Assert.Equal(LandmarkVisualMode.ProceduralIntact,
            LandmarkDamageSelector.SelectVisualMode("bridge_arch", hasAuthoredModel: false, hasRuinGlb: false, DamageStage.Intact));
        Assert.Equal(LandmarkVisualMode.AuthoredScorched,
            LandmarkDamageSelector.SelectVisualMode("bridge_bascule", hasAuthoredModel: true, hasRuinGlb: false, DamageStage.Light));
        Assert.Equal(LandmarkVisualMode.ProceduralGutted,
            LandmarkDamageSelector.SelectVisualMode("bridge_bascule", hasAuthoredModel: true, hasRuinGlb: false, DamageStage.Gutted));
        Assert.Equal(LandmarkVisualMode.ProceduralGutted,
            LandmarkDamageSelector.SelectVisualMode("dam", hasAuthoredModel: false, hasRuinGlb: false, DamageStage.Rubble));

        // Procedural landmark stages.
        Assert.Equal(LandmarkVisualMode.ProceduralIntact,
            LandmarkDamageSelector.SelectVisualMode("castle", false, false, DamageStage.Intact));
        Assert.Equal(LandmarkVisualMode.ProceduralLight,
            LandmarkDamageSelector.SelectVisualMode("castle", false, false, DamageStage.Light));
        Assert.Equal(LandmarkVisualMode.ProceduralGutted,
            LandmarkDamageSelector.SelectVisualMode("castle", false, false, DamageStage.Gutted));
        Assert.Equal(LandmarkVisualMode.ProceduralRubble,
            LandmarkDamageSelector.SelectVisualMode("castle", false, false, DamageStage.Rubble));

        // Authored GLB landmark with and without optional <id>_ruin.glb override.
        Assert.Equal(LandmarkVisualMode.AuthoredIntact,
            LandmarkDamageSelector.SelectVisualMode("abbey", hasAuthoredModel: true, hasRuinGlb: false, DamageStage.Intact));
        Assert.Equal(LandmarkVisualMode.AuthoredScorched,
            LandmarkDamageSelector.SelectVisualMode("abbey", hasAuthoredModel: true, hasRuinGlb: false, DamageStage.Light));
        Assert.Equal(LandmarkVisualMode.ProceduralGutted,
            LandmarkDamageSelector.SelectVisualMode("abbey", hasAuthoredModel: true, hasRuinGlb: false, DamageStage.Gutted));
        Assert.Equal(LandmarkVisualMode.AuthoredRuinGlb,
            LandmarkDamageSelector.SelectVisualMode("abbey", hasAuthoredModel: true, hasRuinGlb: true, DamageStage.Gutted));
        Assert.Equal(LandmarkVisualMode.ProceduralRubble,
            LandmarkDamageSelector.SelectVisualMode("abbey", hasAuthoredModel: true, hasRuinGlb: true, DamageStage.Rubble));
    }

    [Fact]
    public void SmokePlanner_CoalescesDenseSubSectorsAndCapsAt24PerCell()
    {
        var planner = new StructureDamageFxPlanner();
        var candidates = new SmokeCandidate[120];
        int idx = 0;

        // Sub-sector 10: 6 ActiveFire buildings -> must coalesce into 1 block plume at weighted centroid.
        for (int i = 0; i < 6; i++)
        {
            candidates[idx++] = new SmokeCandidate(
                0, -3, SubSector: 10,
                EastM: 500.0 + i * 10.0, NorthM: -4500.0, GroundYM: 12.0, TopHeightM: 10.0f,
                DamageStage.Gutted, FireState.ActiveFire, (ulong)(100 + i) << 3, IsLandmark: false);
        }

        // 40 more distinct sub-sectors in cell (0, -3) with 1 burning/smouldering building each.
        for (int s = 20; s < 60; s++)
        {
            FireState fire = (s % 2 == 0) ? FireState.ActiveFire : FireState.Smouldering;
            candidates[idx++] = new SmokeCandidate(
                0, -3, SubSector: (byte)s,
                EastM: 100.0 + s * 20.0, NorthM: -4300.0, GroundYM: 12.0, TopHeightM: 8.0f,
                DamageStage.Light, fire, (ulong)(2000 + s) << 3, IsLandmark: false);
        }

        // BurnedOut and FireState.None must emit nothing.
        candidates[idx++] = new SmokeCandidate(
            0, -3, SubSector: 5, EastM: 400.0, NorthM: -4400.0, GroundYM: 12.0, TopHeightM: 8.0f,
            DamageStage.Rubble, FireState.BurnedOut, 999000UL, IsLandmark: false);
        candidates[idx++] = new SmokeCandidate(
            0, -3, SubSector: 6, EastM: 420.0, NorthM: -4400.0, GroundYM: 12.0, TopHeightM: 8.0f,
            DamageStage.Gutted, FireState.None, 999008UL, IsLandmark: false);

        // 1 burning landmark (exempt from 24/cell cap).
        candidates[idx++] = new SmokeCandidate(
            0, -3, SubSector: 0, EastM: 654.0, NorthM: -3725.0, GroundYM: 25.0, TopHeightM: 18.0f,
            DamageStage.Gutted, FireState.ActiveFire, 0xF000_0000_1234_5678UL, IsLandmark: true);

        Span<PlannedSmokeEmitter> outEmitters = new PlannedSmokeEmitter[128];
        planner.Plan(candidates.AsSpan(0, idx), focusEastM: 600.0, focusNorthM: -4300.0, maxRangeM: 14000.0,
            outEmitters, out int count);

        int cellEmitters = 0;
        int coalescedCount = 0;
        int landmarkCount = 0;
        double coalescedEast = 0.0;
        for (int i = 0; i < count; i++)
        {
            if (outEmitters[i].IsLandmark)
            {
                landmarkCount++;
                continue;
            }

            cellEmitters++;
            if (outEmitters[i].IsCoalesced)
            {
                coalescedCount++;
                coalescedEast = outEmitters[i].EastM;
                Assert.Equal(6, outEmitters[i].MemberCount);
            }
        }

        Assert.Equal(StructureDamageFxPlanner.MaxEmittersPerCell, cellEmitters);
        Assert.Equal(1, coalescedCount);
        Assert.InRange(coalescedEast, 524.99, 525.01);
        Assert.Equal(1, landmarkCount);
    }

    [Fact]
    public void HotPaths_ZeroManagedHeapAllocations()
    {
        var state = new WorldDestructionState();
        var config = DestructionConfig.CreateDefault();
        state.Prewarm(4, entriesPerCell: 64, landmarkCount: 8);
        for (int i = 0; i < 40; i++)
        {
            state.ApplyBuildingDamage(new BuildingDamageRequest
            {
                CellX = 0,
                CellY = -3,
                CanonicalId = (ulong)(i + 1) << 3,
                LocalEastM = 500.0 + (i % 10) * 15.0,
                LocalNorthM = 1200.0 + (i / 10) * 15.0,
                ArchetypeIndex = 0,
                BlastDamage = 550.0,
                BreachVariant = 1,
                Tick = (uint)(i + 1),
            });
        }

        byte[] mask = new byte[StructureBlockDamageMask.MaskByteCount];
        CellBuildingDamageSample[] sampleScratch = new CellBuildingDamageSample[128];
        ResidentBlockBuildingDamage[] res = { new(1000f, 3000f, 12f, DamageStage.Rubble) };
        NetStructureBlockSummary summary = new()
        {
            BlockX = 0,
            BlockY = -1,
            BlockRev = 1,
            GridSize = 16,
            DamageGrid = new byte[256],
            DestroyedTowers = Array.Empty<BuildingWireEntry>(),
        };

        var planner = new StructureDamageFxPlanner();
        var candidates = new SmokeCandidate[64];
        for (int i = 0; i < candidates.Length; i++)
        {
            candidates[i] = new SmokeCandidate(
                0, -3, (byte)(i % 16), 500.0 + i * 5.0, -4500.0, 12.0, 10.0f,
                DamageStage.Gutted, FireState.ActiveFire, (ulong)(i + 1) << 3, IsLandmark: false);
        }

        var outEmitters = new PlannedSmokeEmitter[128];

        // Warm JIT.
        StructureBlockDamageMask.RasterizeBlockMask(0, -1, state, in summary, true, res, mask, sampleScratch);
        planner.Plan(candidates, 600.0, -4500.0, 14000.0, outEmitters, out _);

        long allocated = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int iter = 0; iter < 20; iter++)
            {
                StructureBlockDamageMask.RasterizeBlockMask(0, -1, state, in summary, true, res, mask, sampleScratch);
                StructureBlockDamageMask.IsL2ChurchTowerDestroyed(0, -1, (500UL << 3) | 7UL, 1064f, 3658f, state, in summary, true);
                planner.Plan(candidates, 600.0, -4500.0, 14000.0, outEmitters, out _);
            }
        });

        Assert.Equal(0L, allocated);
    }
}
