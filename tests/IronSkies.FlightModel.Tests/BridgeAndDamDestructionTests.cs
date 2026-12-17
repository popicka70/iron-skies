using System;
using IronSkies.FlightModel.World;
using Xunit;

namespace IronSkies.FlightModel.Tests;

public sealed class BridgeAndDamDestructionTests
{
    [Fact]
    public void PartialSpanCollapse_LeavesNeighborSpansIntact()
    {
        var state = new WorldDestructionState(DestructionConfig.CreateDefault());
        ulong bridgeId = BridgeGeometry.CellBridgeKeyBase | 0x1234UL;

        bool hit = state.ApplySegmentedSectionDamage(
            bridgeId,
            SegmentedKind.Bridge,
            sectionCount: 5,
            sectionIndex: 2,
            damage: 2500,
            defaultSectionMaxHp: 1800,
            currentTick: 100,
            out bool collapsed,
            out SegmentedStructureSnapshot snap);

        Assert.True(hit);
        Assert.True(collapsed);
        Assert.Equal(SectionStage.Intact, snap.StageAt(0));
        Assert.Equal(SectionStage.Intact, snap.StageAt(1));
        Assert.Equal(SectionStage.Collapsed, snap.StageAt(2));
        Assert.Equal(SectionStage.Intact, snap.StageAt(3));
        Assert.Equal(SectionStage.Intact, snap.StageAt(4));
        Assert.False(snap.IsDam);
        Assert.Equal(0.0f, snap.BreachFraction);
    }

    [Fact]
    public void SubThresholdLightOrdnanceDamage_IsIgnored()
    {
        var state = new WorldDestructionState(DestructionConfig.CreateDefault());
        ulong bridgeId = BridgeGeometry.CellBridgeKeyBase | 0x55UL;

        bool mutated = state.ApplySegmentedSectionDamage(
            bridgeId,
            SegmentedKind.Bridge,
            sectionCount: 3,
            sectionIndex: 1,
            damage: 35,
            defaultSectionMaxHp: 1800,
            currentTick: 10,
            out bool collapsed,
            out _);

        Assert.False(mutated);
        Assert.False(collapsed);
        Assert.Equal(SectionStage.Intact, state.GetSectionStage(bridgeId, 1));
    }

    [Fact]
    public void PierCollapse_CascadesCollapseToAdjacentSpans()
    {
        var state = new WorldDestructionState(DestructionConfig.CreateDefault());
        ulong bridgeId = BridgeGeometry.CellBridgeKeyBase | 0x777UL;

        bool mutated = state.ApplySegmentedPierDamage(
            bridgeId,
            sectionCount: 4,
            pierIndex: 2,
            damage: 2000,
            defaultSectionMaxHp: 1800,
            defaultPierMaxHp: 1600,
            currentTick: 50,
            out bool pierCollapsed,
            out SegmentedStructureSnapshot snap);

        Assert.True(mutated);
        Assert.True(pierCollapsed);
        Assert.True(snap.IsPierCollapsed(2));
        Assert.Equal(SectionStage.Intact, snap.StageAt(0));
        Assert.Equal(SectionStage.Collapsed, snap.StageAt(1));
        Assert.Equal(SectionStage.Collapsed, snap.StageAt(2));
        Assert.Equal(SectionStage.Intact, snap.StageAt(3));
    }

    [Fact]
    public void ArchDamInteriorBreach_TransfersFlankThrustToAdjacentBays()
    {
        var state = new WorldDestructionState(DestructionConfig.CreateDefault());
        ulong damId = 0xDEAD_BEEFUL;

        state.ApplySegmentedSectionDamage(
            damId,
            SegmentedKind.DamArch,
            sectionCount: 6,
            sectionIndex: 3,
            damage: 6000,
            defaultSectionMaxHp: 5000,
            currentTick: 120,
            out bool collapsed,
            out SegmentedStructureSnapshot snap);

        Assert.True(collapsed);
        Assert.Equal(SectionStage.Collapsed, snap.StageAt(3));
        // Adjacent bays 2 and 4 received 40% cascade damage (down to 60% HP <= 65% Damaged threshold).
        Assert.Equal(SectionStage.Damaged, snap.StageAt(2));
        Assert.Equal(SectionStage.Damaged, snap.StageAt(4));
        Assert.Equal(SectionStage.Intact, snap.StageAt(0));
        Assert.True(snap.BreachFraction > 0.15f);
    }

    [Fact]
    public void DamBreachAdvancesFloodAgeAndReservoirDrawdown()
    {
        var state = new WorldDestructionState(DestructionConfig.CreateDefault());
        ulong damId = 0xCAFE_0001UL;

        state.ApplySegmentedSectionDamage(
            damId,
            SegmentedKind.DamGravity,
            sectionCount: 6,
            sectionIndex: 2,
            damage: 9000,
            defaultSectionMaxHp: 7500,
            currentTick: 1,
            out _,
            out _);

        state.StepSegmentedAndFloods(dtSeconds: 20.0, currentTick: 4800);

        Assert.True(state.IsDamBreached(damId, out double breachFrac, out double ageSec, out double drawdown));
        Assert.True(breachFrac > 0.1);
        Assert.Equal(20.0, ageSec, 3);
        Assert.True(drawdown > 1.5);

        Span<ActiveDamFlood> active = stackalloc ActiveDamFlood[4];
        state.CopyActiveDamFloods(active, out int count);
        Assert.Equal(1, count);
        Assert.Equal(damId, active[0].CanonicalId);
    }

    [Fact]
    public void HydrostaticAmplification_BoostsDeepWaterDamHits()
    {
        SegmentedDestructionConfig cfg = SegmentedDestructionConfig.Default;
        Assert.Equal(1.0, cfg.ComputeHydrostaticAmplification(0.0), 6);
        Assert.Equal(1.33, cfg.ComputeHydrostaticAmplification(10.0), 6);
        Assert.Equal(cfg.HydrostaticMaxBoost, cfg.ComputeHydrostaticAmplification(40.0), 6);
    }

    [Fact]
    public void RuntimeSegmentedDamageAndStep_ZeroHeapAllocationsAfterWarmup()
    {
        var state = new WorldDestructionState(DestructionConfig.CreateDefault());
        for (int i = 0; i < 4; i++)
        {
            ulong warmId = 0x1000UL + (ulong)i;
            state.ApplySegmentedSectionDamage(warmId, SegmentedKind.DamGravity, 6, 1, 8000, 7500, 1, out _, out _);
        }

        // Warm up hashes.
        _ = state.StateHash();
        _ = state.WireStateHash();
        Span<ActiveDamFlood> floods = stackalloc ActiveDamFlood[8];

        long before = GC.GetAllocatedBytesForCurrentThread();
        for (int t = 0; t < 20; t++)
        {
            state.ApplySegmentedSectionDamage(0x1000UL, SegmentedKind.DamGravity, 6, 2, 100, 7500, (uint)(10 + t), out _, out _);
            state.StepSegmentedAndFloods(0.016, (uint)(10 + t));
            state.CopyActiveDamFloods(floods, out _);
            _ = state.WireStateHash();
            _ = state.StateHash();
        }
        long after = GC.GetAllocatedBytesForCurrentThread();

        Assert.Equal(0L, after - before);
    }

    [Fact]
    public void ArchDamBreach_TriggersDelayedFollowupPartialCollapseOfDamagedFlanksOnly()
    {
        var state = new WorldDestructionState(DestructionConfig.CreateDefault());
        ulong damId = 0xBEEF_4040UL;

        state.ApplySegmentedSectionDamage(
            damId,
            SegmentedKind.DamArch,
            sectionCount: 6,
            sectionIndex: 3,
            damage: 6000,
            defaultSectionMaxHp: 5000,
            currentTick: 10,
            out bool initialCollapsed,
            out SegmentedStructureSnapshot snap0);

        Assert.True(initialCollapsed);
        Assert.Equal(SectionStage.Intact, snap0.StageAt(0));
        Assert.Equal(SectionStage.Intact, snap0.StageAt(1));
        Assert.Equal(SectionStage.Damaged, snap0.StageAt(2));
        Assert.Equal(SectionStage.Collapsed, snap0.StageAt(3));
        Assert.Equal(SectionStage.Damaged, snap0.StageAt(4));
        Assert.Equal(SectionStage.Intact, snap0.StageAt(5));

        uint rev0 = state.SegmentedRevision;
        const double dt = 1.0 / 240.0;
        uint tick = 11;

        // 1.0 s after breach: flanking damaged bays should still be standing (not instant).
        for (int i = 0; i < 240; i++)
        {
            state.StepSegmentedAndFloods(dt, tick++);
        }

        Assert.True(state.TryGetSegmentedState(damId, out SegmentedStructureSnapshot snap1s));
        Assert.Equal(SectionStage.Damaged, snap1s.StageAt(2));
        Assert.Equal(SectionStage.Damaged, snap1s.StageAt(4));

        // Continue to 6.0 s total: hydrostatic erosion collapses damaged flanking bays while outer intact bays stay standing.
        for (int i = 0; i < 1200; i++)
        {
            state.StepSegmentedAndFloods(dt, tick++);
        }

        Assert.True(state.TryGetSegmentedState(damId, out SegmentedStructureSnapshot snap6s));
        Assert.Equal(SectionStage.Intact, snap6s.StageAt(0));
        Assert.Equal(SectionStage.Intact, snap6s.StageAt(1));
        Assert.Equal(SectionStage.Collapsed, snap6s.StageAt(2));
        Assert.Equal(SectionStage.Collapsed, snap6s.StageAt(3));
        Assert.Equal(SectionStage.Collapsed, snap6s.StageAt(4));
        Assert.Equal(SectionStage.Intact, snap6s.StageAt(5));
        Assert.True(snap6s.BreachFraction > snap0.BreachFraction);
        Assert.True(state.SegmentedRevision > rev0);
    }
}
