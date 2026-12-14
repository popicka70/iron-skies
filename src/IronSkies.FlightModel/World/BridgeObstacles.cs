using System;
using System.Collections.Generic;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.World;

/// <summary>
/// Per-section cell bridge obstacle generation and dynamic collision-height resolution
/// shared cleanly with <see cref="StructureObstacles"/> and <see cref="BridgeGeometry"/> (spec 0040).
/// </summary>
public static class BridgeObstacles
{
    public const byte SubtypeBridgeOffset = 0;
    public const byte SubtypeDamOffset = 16;

    public static SegmentedKind GetSegmentedKind(in ObstacleBox box)
    {
        if (!box.IsDamStructure)
        {
            return SegmentedKind.Bridge;
        }

        int raw = box.SegmentedSubtype - SubtypeDamOffset;
        return raw switch
        {
            (int)DamStructureType.Arch => SegmentedKind.DamArch,
            (int)DamStructureType.Earth => SegmentedKind.DamEarth,
            _ => SegmentedKind.DamGravity,
        };
    }

    public static ushort GetDefaultSectionMaxHp(in ObstacleBox box, SegmentedDestructionConfig cfg)
    {
        if (box.IsBridgePier)
        {
            return (ushort)System.Math.Clamp(cfg.BridgePierHp, 1, ushort.MaxValue);
        }

        if (box.IsDamStructure)
        {
            return cfg.DefaultSectionMaxHp(GetSegmentedKind(in box), StructureCell.Bridge.None);
        }

        var bridgeType = box.SegmentedSubtype < 16
            ? (StructureCell.Bridge)box.SegmentedSubtype
            : StructureCell.Bridge.Girder;
        return cfg.DefaultSectionMaxHp(SegmentedKind.Bridge, bridgeType);
    }

    /// <summary>
    /// Computes effective collision top for a segmented bridge or dam box:
    /// collapsed bridge spans open into fly-through gaps (<c>BaseZ</c>); collapsed piers drop to bed;
    /// collapsed dam bays drop to their spill sill (<c>BaseZ + 3.0 m</c>).
    /// </summary>
    public static double ResolveSegmentedEffectiveTopZ(in ObstacleBox box, ISegmentedDamageReader reader)
    {
        if (box.IsBridgePier)
        {
            return reader.IsPierCollapsed(box.BuildingId, box.SectionIndex)
                ? box.BaseZ
                : box.TopZ;
        }

        SectionStage stage = reader.GetSectionStage(box.BuildingId, box.SectionIndex);
        if (stage != SectionStage.Collapsed)
        {
            return box.TopZ;
        }

        if (box.IsDamStructure)
        {
            if (box.IsUpperPart)
            {
                return box.BaseZ;
            }

            double sill = box.BaseZ + 3.0;
            return sill < box.TopZ ? sill : box.TopZ;
        }

        return box.BaseZ;
    }

    internal static void AddCellBridge(
        List<ObstacleBox> boxes,
        int cellX,
        int cellY,
        StructureCell.Line line,
        double originEast,
        double originNorth,
        IGroundSurface ground,
        Func<double, double, bool>? excluded)
    {
        if ((line.Flags & StructureCell.LineBridge) == 0
            || line.Bridge == StructureCell.Bridge.None || line.Points.Length < 4)
        {
            return;
        }

        if (excluded is not null)
        {
            for (int i = 0; i < line.Points.Length; i += 2)
            {
                if (excluded(originEast + line.Points[i], originNorth + line.Points[i + 1]))
                {
                    return;
                }
            }
        }

        List<DrapedSample> samples = StructureObstacles.DensifySamples(line, originEast, originNorth, 8.0);
        if (samples.Count < 2)
        {
            return;
        }

        double length = samples[^1].Along;
        if (length < 0.1)
        {
            return;
        }

        double lift = StructureObstacles.NetworkLift(line.Kind);
        double rendererThickness = BridgeGeometry.RendererThicknessMeters(line.Bridge);
        BridgeGeometry.ComputeDeckProfile(
            samples, lift, rendererThickness, ground, ground as IWaterSurfaceProvider, Span<double>.Empty);

        ulong bridgeId = BridgeGeometry.ComputeCellBridgeId(cellX, cellY, line);
        int sectionCount = BridgeGeometry.ComputeBridgeSectionCount(length, line.Bridge);
        byte subtype = (byte)(SubtypeBridgeOffset + (byte)line.Bridge);
        const ObstacleBoxFlags deckFlags = ObstacleBoxFlags.Destructible | ObstacleBoxFlags.SegmentedStructure;
        const ObstacleBoxFlags pierFlags = deckFlags | ObstacleBoxFlags.BridgePier;

        double half = line.Width * 0.5 + (line.IsRail ? 0.8 : 0.7);
        double obstacleThickness = DeterministicMath.Max(1.5, rendererThickness);

        for (int i = 0; i < samples.Count - 1; i++)
        {
            DrapedSample a = samples[i], b = samples[i + 1];
            double dx = b.East - a.East, dy = b.North - a.North;
            double segment = DeterministicMath.Sqrt(dx * dx + dy * dy);
            if (segment < 0.05)
            {
                continue;
            }

            double midFrac = ((a.Along + b.Along) * 0.5) / length;
            byte secIdx = (byte)BridgeGeometry.SectionIndexForFraction(midFrac, sectionCount);
            double yaw = DeterministicMath.Atan2(dy, dx);
            double top = DeterministicMath.Max(a.Y, b.Y);
            boxes.Add(new ObstacleBox(
                (a.East + b.East) * 0.5,
                (a.North + b.North) * 0.5,
                yaw,
                segment * 0.5,
                half,
                top - obstacleThickness,
                top,
                bridgeId,
                top,
                DestructionConfig.UnknownArchetypeIndex,
                deckFlags,
                secIdx,
                (byte)sectionCount,
                subtype));
        }

        int visualSpans = BridgeGeometry.ComputeVisualSpanCount(length, line.Bridge);
        double pierAlong = line.Bridge switch
        {
            StructureCell.Bridge.Viaduct => 3.0,
            StructureCell.Bridge.StoneArch => 2.4,
            _ => 2.2,
        };

        for (int j = 0; j <= visualSpans; j++)
        {
            double at = length >= 3.0
                ? DeterministicMath.Clamp(length * j / visualSpans, 1.5, length - 1.5)
                : length * 0.5;
            DrapedSample p = StructureObstacles.AtSample(samples, at);
            double groundY = ground.HeightAt(p.East, p.North);
            double top = p.Y - rendererThickness;
            if (top - groundY < 0.4)
            {
                continue;
            }

            int pierIdx = visualSpans == sectionCount
                ? j
                : (int)DeterministicMath.Floor((double)j * sectionCount / System.Math.Max(visualSpans, 1) + 0.5);
            pierIdx = System.Math.Clamp(pierIdx, 0, sectionCount);

            (double dx, double dy) = StructureObstacles.SampleDirection(samples, at);
            double alongSize = j == 0 || j == visualSpans ? 3.0 : pierAlong;
            boxes.Add(new ObstacleBox(
                p.East,
                p.North,
                DeterministicMath.Atan2(dy, dx),
                alongSize * 0.5,
                half + 0.4,
                groundY - 2.0,
                top,
                bridgeId,
                top,
                DestructionConfig.UnknownArchetypeIndex,
                pierFlags,
                (byte)pierIdx,
                (byte)sectionCount,
                subtype));
        }
    }
}
