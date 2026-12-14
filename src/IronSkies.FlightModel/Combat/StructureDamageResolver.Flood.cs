using System;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Combat;

public sealed partial class StructureDamageResolver
{
    private void ResolveSegmentedHit(
        in ObstacleBox box,
        Vec3 blastPosition,
        double blastDamage,
        uint tick,
        ref int buildingsDamaged,
        ref int landmarksDamaged,
        ref int stageTransitions)
    {
        double scaledDamage = blastDamage;
        if (box.IsDamStructure && WaterLevelSampler is not null)
        {
            double? waterZ = WaterLevelSampler(blastPosition.X, blastPosition.Y);
            if (waterZ is double wz && double.IsFinite(wz))
            {
                double depth = wz - blastPosition.Z;
                if (depth > 0.0)
                {
                    scaledDamage *= _state.Config.Segmented.ComputeHydrostaticAmplification(depth);
                }
            }
        }

        int intDamage = (int)DeterministicMath.Floor(scaledDamage + 0.5);
        if (intDamage <= 0)
        {
            return;
        }

        ushort defaultSectionMaxHp = BridgeObstacles.GetDefaultSectionMaxHp(in box, _state.Config.Segmented);
        bool mutated;
        bool collapsed;

        if (box.IsBridgePier)
        {
            ushort defaultPierMaxHp = (ushort)System.Math.Clamp(
                _state.Config.Segmented.BridgePierHp, 1, ushort.MaxValue);
            mutated = _state.ApplySegmentedPierDamage(
                box.BuildingId,
                box.SectionCount,
                box.SectionIndex,
                intDamage,
                defaultSectionMaxHp,
                defaultPierMaxHp,
                tick,
                out collapsed,
                out _);
        }
        else
        {
            SegmentedKind kind = BridgeObstacles.GetSegmentedKind(in box);
            mutated = _state.ApplySegmentedSectionDamage(
                box.BuildingId,
                kind,
                box.SectionCount,
                box.SectionIndex,
                intDamage,
                defaultSectionMaxHp,
                tick,
                out collapsed,
                out _);
        }

        if (!mutated)
        {
            return;
        }

        if (box.IsLandmark)
        {
            landmarksDamaged++;
        }
        else
        {
            buildingsDamaged++;
        }

        if (collapsed)
        {
            stageTransitions++;
        }
    }

    /// <summary>
    /// Progressively damages and collapses non-segmented buildings immersed in active
    /// dam-breach floodwaters above depth/speed thresholds (zero allocations, bounded work/tick).
    /// </summary>
    public int StepDamFloodDestruction(
        ReadOnlySpan<ActiveDamFlood> activeFloods,
        Func<ulong, FloodChannel?> channelLookup,
        double dtSeconds,
        uint tick,
        int maxBuildingsPerTick = 48)
    {
        if (activeFloods.Length == 0 || dtSeconds <= 0.0 || maxBuildingsPerTick <= 0)
        {
            return 0;
        }

        SegmentedDestructionConfig segCfg = _state.Config.Segmented;
        double minDepth = segCfg.FloodDestroyMinDepthM;
        double minSpeed = segCfg.FloodDestroyMinSpeedMps;
        double floodDmg = segCfg.FloodDamagePerSecond * dtSeconds;
        if (floodDmg <= 0.0)
        {
            return 0;
        }

        int processed = 0;
        int stageTransitions = 0;

        for (int f = 0; f < activeFloods.Length && processed < maxBuildingsPerTick; f++)
        {
            ActiveDamFlood flood = activeFloods[f];
            if (flood.BreachFraction <= 0.01f || flood.FloodAgeSeconds <= 0.0f)
            {
                continue;
            }

            FloodChannel? channel = channelLookup(flood.CanonicalId);
            if (channel is null || channel.Sections.Count == 0)
            {
                continue;
            }

            double propSpeed = channel.PeakSpeedMps * (0.45 + 0.55 * flood.BreachFraction);
            double frontDist = DeterministicMath.Min(channel.MaxLengthM, flood.FloodAgeSeconds * propSpeed);
            int activeSections = System.Math.Clamp(
                (int)(frontDist / FloodChannel.StepMeters) + 2, 1, channel.Sections.Count);
            int stepStride = System.Math.Max(1, activeSections / 24);
            // Rotate start stride deterministically by tick so long valleys sweep smoothly in O(1)/tick.
            int offset = (int)(tick % (uint)stepStride);

            for (int s = offset; s < activeSections && processed < maxBuildingsPerTick; s += stepStride)
            {
                FloodCrossSection sec = channel.Sections[s];
                if (sec.DistanceAlongM > frontDist)
                {
                    break;
                }

                double queryRadius = System.Math.Max(
                    System.Math.Max(sec.LeftHalfWidthM, sec.RightHalfWidthM),
                    FloodChannel.StepMeters * stepStride * 0.6);
                int hitCount = _obstacles.QueryRadius(
                    new Vec3(sec.CenterEast, sec.CenterNorth, sec.ThalwegElevationM),
                    queryRadius,
                    _queryBuffer);

                for (int i = 0; i < hitCount && processed < maxBuildingsPerTick; i++)
                {
                    ref readonly ObstacleRadiusHit hit = ref _queryBuffer[i];
                    if (hit.Box.IsSegmentedStructure || !hit.Box.IsDestructible)
                    {
                        continue;
                    }

                    if (!channel.TryEvaluateAt(
                        hit.Box.CentreEast,
                        hit.Box.CentreNorth,
                        flood.BreachFraction,
                        flood.FloodAgeSeconds,
                        out double floodZ,
                        out double depthM,
                        out double speedMps))
                    {
                        continue;
                    }

                    if (depthM < minDepth || speedMps < minSpeed || hit.Box.BaseZ >= floodZ)
                    {
                        continue;
                    }

                    processed++;
                    if (hit.Box.IsLandmark)
                    {
                        BuildingArchetypeHardness hardness = _state.Config.GetHardness(hit.Box.Archetype);
                        DamageApplyResult res = _state.ApplyLandmarkDamage(
                            hit.Box.BuildingId, hardness, floodDmg, breachVariant: 0, tick);
                        if (res.StageChanged)
                        {
                            stageTransitions++;
                        }
                    }
                    else
                    {
                        DamageApplyResult res = _state.ApplyBuildingDamage(new BuildingDamageRequest
                        {
                            CellX = hit.CellX,
                            CellY = hit.CellY,
                            CanonicalId = hit.Box.BuildingId,
                            LocalEastM = hit.LocalEastM,
                            LocalNorthM = hit.LocalNorthM,
                            ArchetypeIndex = hit.Box.Archetype,
                            BlastDamage = floodDmg,
                            BreachVariant = 0,
                            Tick = tick,
                        });
                        if (res.StageChanged)
                        {
                            stageTransitions++;
                        }
                    }
                }
            }
        }

        return stageTransitions;
    }
}
