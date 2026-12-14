using System;
using System.Collections.Generic;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;
using Xunit;

namespace IronSkies.FlightModel.Tests;

public sealed class BridgeAndDamObstacleTests
{
    private sealed class GorgeRiverGround(double centerEast = 0.0) : IGroundSurface, IWaterSurfaceProvider
    {
        public double HeightAt(double eastMeters, double northMeters) =>
            System.Math.Abs(eastMeters - centerEast) <= 60.0 ? 8.0 : 18.0;

        public bool TryGetWaterSurface(double eastMeters, double northMeters, out double waterSurfaceMeters)
        {
            if (System.Math.Abs(eastMeters - centerEast) <= 60.0)
            {
                waterSurfaceMeters = 10.0;
                return true;
            }

            waterSurfaceMeters = 0.0;
            return false;
        }
    }

    private sealed class VValleyDamGround : IGroundSurface, IWaterSurfaceProvider
    {
        public double HeightAt(double eastMeters, double northMeters)
        {
            double thalweg = 40.0 + northMeters * 0.01;
            return thalweg + System.Math.Abs(eastMeters) * 0.14;
        }

        public bool TryGetWaterSurface(double eastMeters, double northMeters, out double waterSurfaceMeters)
        {
            if (northMeters >= 0.0 && System.Math.Abs(eastMeters) <= 100.0)
            {
                waterSurfaceMeters = 58.5;
                return true;
            }

            waterSurfaceMeters = 0.0;
            return false;
        }
    }

    [Fact]
    public void CellBridgeBlast_CollapsesStruckSpanToFlyThroughGapLeavingNeighborsSolid()
    {
        var ground = new GorgeRiverGround(centerEast: 225.0);
        var cell = new StructureCell.Data
        {
            X = 0,
            Y = 0,
            Lines =
            [
                new StructureCell.Line
                {
                    Kind = StructureCell.LineKind.Primary,
                    Flags = StructureCell.LineBridge,
                    Bridge = StructureCell.Bridge.Truss,
                    Width = 8.0f,
                    Points = [100f, 100f, 350f, 100f], // 250 m bridge centered over river at east=225
                },
            ],
        };

        ObstacleBox[] boxes = StructureObstacles.FromCell(cell, 0.0, 0.0, ground);
        Assert.Contains(boxes, b => b.IsSegmentedStructure && !b.IsBridgePier);
        Assert.Contains(boxes, b => b.IsBridgePier);

        var state = new WorldDestructionState(DestructionConfig.CreateDefault());
        var index = new ObstacleIndex(boxes, 32.0, 0, 0, 0.0, 0.0) { DamageReader = state };
        var resolver = new StructureDamageResolver(index, state);

        // Deck altitude near x = 225 (middle span 2).
        ObstacleBox midDeck = default;
        foreach (ObstacleBox b in boxes)
        {
            if (!b.IsBridgePier && System.Math.Abs(b.CentreEast - 225.0) < 10.0)
            {
                midDeck = b;
                break;
            }
        }
        Assert.True(midDeck.TopZ > 11.0);

        double probeY = (midDeck.BaseZ + midDeck.TopZ) * 0.5;
        // Solid before strike.
        Assert.True(index.SegmentHits(new Vec3(225.0, 80.0, probeY), new Vec3(225.0, 120.0, probeY), out _));

        // Heavy HC blast centered on mid span 2.
        resolver.ResolveDetonation(new Vec3(225.0, 100.0, midDeck.TopZ), 15.0, 450.0, tick: 10);

        Assert.Equal(SectionStage.Collapsed, state.GetSectionStage(midDeck.BuildingId, midDeck.SectionIndex));
        Assert.Equal(SectionStage.Intact, state.GetSectionStage(midDeck.BuildingId, 0));
        Assert.Equal(SectionStage.Intact, state.GetSectionStage(midDeck.BuildingId, 4));

        // Fly-through gap opens cleanly across collapsed span 2, while end spans remain solid.
        Assert.False(index.SegmentHits(new Vec3(225.0, 80.0, probeY), new Vec3(225.0, 120.0, probeY), out _));
        Assert.True(index.SegmentHits(new Vec3(120.0, 80.0, probeY), new Vec3(120.0, 120.0, probeY), out _));
        Assert.True(index.SegmentHits(new Vec3(330.0, 80.0, probeY), new Vec3(330.0, 120.0, probeY), out _));
    }

    [Fact]
    public void BridgePierDestruction_DropsBothSupportedSpansInObstacles()
    {
        var ground = new GorgeRiverGround(centerEast: 2200.0);
        var cell = new StructureCell.Data
        {
            X = 1,
            Y = 2,
            Lines =
            [
                new StructureCell.Line
                {
                    Kind = StructureCell.LineKind.Primary,
                    Flags = StructureCell.LineBridge,
                    Bridge = StructureCell.Bridge.Truss,
                    Width = 8.0f,
                    Points = [100f, 100f, 300f, 100f], // 200 m -> 4 spans, pier 2 at center (~2200)
                },
            ],
        };

        ObstacleBox[] boxes = StructureObstacles.FromCell(cell, 2000.0, 4000.0, ground);
        ObstacleBox centerPier = default;
        foreach (ObstacleBox b in boxes)
        {
            if (b.IsBridgePier && b.SectionIndex == 2)
            {
                centerPier = b;
                break;
            }
        }
        Assert.True(centerPier.SectionCount == 4);

        var state = new WorldDestructionState(DestructionConfig.CreateDefault());
        var index = new ObstacleIndex(boxes, 32.0, 1, 2, 2000.0, 4000.0) { DamageReader = state };
        var resolver = new StructureDamageResolver(index, state);

        resolver.ResolveDetonation(
            new Vec3(centerPier.CentreEast, centerPier.CentreNorth, centerPier.TopZ - 1.0),
            12.0, 350.0, tick: 20);

        Assert.True(state.IsPierCollapsed(centerPier.BuildingId, 2));
        Assert.Equal(SectionStage.Collapsed, state.GetSectionStage(centerPier.BuildingId, 1));
        Assert.Equal(SectionStage.Collapsed, state.GetSectionStage(centerPier.BuildingId, 2));
        Assert.Equal(SectionStage.Intact, state.GetSectionStage(centerPier.BuildingId, 0));
        Assert.Equal(SectionStage.Intact, state.GetSectionStage(centerPier.BuildingId, 3));
    }

    [Fact]
    public void DamBayBlast_LowersCollisionToBreachSill_AndHydrostaticSamplerAmplifiesDeepHits()
    {
        var ground = new VValleyDamGround();
        var dam = new LandmarkDefinition
        {
            Key = StructureIdentity.LandmarkKeyBase | 0x9999UL,
            Id = "barrage-de-vezins",
            Kind = "dam",
            Style = "arch",
            HeightMeters = 36.0,
            UpstreamDegrees = 0.0,
            CentreEast = 0.0,
            CentreNorth = 0.0,
            Ring = new[] { -80.0, -8.0, 80.0, -8.0, 80.0, 8.0, -80.0, 8.0 },
        };

        ObstacleBox[] boxes = LandmarkObstacles.Build(dam, ground);
        Assert.Contains(boxes, b => b.IsDamStructure && b.IsDamArch);

        // Compare underwater upstream blast (depth ~ 15 m) vs dry blast of identical explosive mass.
        var dryState = new WorldDestructionState(DestructionConfig.CreateDefault());
        var dryIndex = new ObstacleIndex(boxes, 32.0) { DamageReader = dryState };
        var dryResolver = new StructureDamageResolver(dryIndex, dryState);

        var wetState = new WorldDestructionState(DestructionConfig.CreateDefault());
        var wetIndex = new ObstacleIndex(boxes, 32.0) { DamageReader = wetState };
        var wetResolver = new StructureDamageResolver(wetIndex, wetState)
        {
            WaterLevelSampler = (e, n) => ground.TryGetWaterSurface(e, n, out double wz) ? wz : null,
        };

        // 500 kg explosive mass -> 6000 max damage; with deep hydrostatic boost it exceeds 5000 even slightly offset.
        var blastPos = new Vec3(0.0, 2.0, 44.0);
        dryResolver.ResolveDetonation(blastPos, 20.0, 350.0, tick: 1);
        wetResolver.ResolveDetonation(blastPos, 20.0, 350.0, tick: 1);

        Assert.True(wetState.TryGetSegmentedState(dam.Key, out SegmentedStructureSnapshot wetSnap));
        Assert.True(dryState.TryGetSegmentedState(dam.Key, out SegmentedStructureSnapshot drySnap));
        Assert.True(wetSnap.BreachFraction >= drySnap.BreachFraction);

        // Full breach on center bay lowers obstacle top to sill while flanking bays keep crest height.
        wetResolver.ResolveDetonation(blastPos, 15.0, 700.0, tick: 2);
        Assert.True(wetState.IsDamBreached(dam.Key, out _, out _, out _));

        // Ray across breached bay center near crest (Z=56 m) passes through breach, while outer bay at x=65 blocks.
        Assert.False(wetIndex.SegmentHits(new Vec3(0.0, -25.0, 56.0), new Vec3(0.0, 25.0, 56.0), out _));
        Assert.True(wetIndex.SegmentHits(new Vec3(65.0, -25.0, 56.0), new Vec3(65.0, 25.0, 56.0), out _));
    }

    [Fact]
    public void StepDamFloodDestruction_CollapsesBuildingsInWaveButNotHighOrDryOnes()
    {
        var ground = new VValleyDamGround();
        var cfg = DamConfigCatalog.Active["barrage-de-vezins"];
        var channel = FloodChannel.TraceValley(cfg, ground.HeightAt, 0.0, 0.0, 0.0, -1.0);

        ulong victimId = 0x5001UL;
        ulong highId = 0x5002UL;
        var boxes = new List<ObstacleBox>
        {
            // Valley floor building at y = -200 m (thalweg = 38 m)
            new ObstacleBox(0.0, -200.0, 0.0, 5.0, 5.0, 38.0, 44.0,
                victimId, 44.0, DestructionConfig.ArchetypeIndexForName("shed"), ObstacleBoxFlags.Destructible),
            // Hillside building high on east slope at x = 250 m (elev ~ 73 m)
            new ObstacleBox(250.0, -200.0, 0.0, 5.0, 5.0, 73.0, 80.0,
                highId, 80.0, DestructionConfig.ArchetypeIndexForName("shed"), ObstacleBoxFlags.Destructible),
        };

        var state = new WorldDestructionState(DestructionConfig.CreateDefault());
        var index = new ObstacleIndex(boxes, 32.0, 0, -1, 0.0, -2000.0) { DamageReader = state };
        var resolver = new StructureDamageResolver(index, state);

        ulong damId = StructureIdentity.LandmarkKeyBase | 0xA1A1UL;
        state.ApplySegmentedSectionDamage(damId, SegmentedKind.DamArch, 6, 2, 6000, 5000, 1, out _, out _);
        state.ApplySegmentedSectionDamage(damId, SegmentedKind.DamArch, 6, 3, 6000, 5000, 2, out _, out _);
        state.StepSegmentedAndFloods(dtSeconds: 25.0, currentTick: 6000);

        Span<ActiveDamFlood> floods = stackalloc ActiveDamFlood[4];
        state.CopyActiveDamFloods(floods, out int fCount);
        Assert.Equal(1, fCount);

        int transitions = resolver.StepDamFloodDestruction(
            floods[..fCount], _ => channel, dtSeconds: 1.0, tick: 6001);

        Assert.True(transitions >= 1);
        Assert.Equal(DamageStage.Rubble,
            state.GetBuildingFlags(0, -1, victimId, 0.0, 1800.0).Stage);
        Assert.Equal(DamageStage.Intact,
            state.GetBuildingFlags(0, -1, highId, 250.0, 1800.0).Stage);
    }
}
