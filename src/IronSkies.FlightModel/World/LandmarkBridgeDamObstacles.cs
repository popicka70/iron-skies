using System;
using System.Collections.Generic;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.World;

public static partial class LandmarkObstacles
{
    private static void Dam(List<ObstacleBox> boxes, LandmarkDefinition landmark,
        IGroundSurface ground, Vector2D[] ring)
    {
        var ringEastNorth = new double[ring.Length * 2];
        for (int i = 0; i < ring.Length; i++)
        {
            ringEastNorth[i * 2] = ring[i].X;
            ringEastNorth[i * 2 + 1] = ring[i].Y;
        }

        DamConfigCatalog.TryGet(landmark.Id, out DamConfig? cfg);
        DamGeometry.Plan plan = DamGeometry.Compute(
            ringEastNorth,
            ground.HeightAt,
            landmark.HeightMeters,
            landmark.Style == "arch",
            landmark.UpstreamDegrees,
            cfg?.ReservoirWaterLevelM,
            cfg?.CrestAltitudeM);

        int bayCount = cfg is not null
            ? System.Math.Clamp(cfg.BayCount, 1, BridgeGeometry.MaxSections)
            : System.Math.Clamp(plan.Segments.Count / 3, 4, BridgeGeometry.MaxSections);

        DamStructureType damType = cfg?.DamType
            ?? (landmark.Style == "arch" ? DamStructureType.Arch : DamStructureType.Gravity);
        byte subtype = (byte)(BridgeObstacles.SubtypeDamOffset + (byte)damType);
        ObstacleBoxFlags damFlags = ObstacleBoxFlags.DamStructure
            | (damType == DamStructureType.Arch ? ObstacleBoxFlags.DamArch : ObstacleBoxFlags.None);

        int segCount = plan.Segments.Count;
        for (int sIdx = 0; sIdx < segCount; sIdx++)
        {
            DamGeometry.Segment segment = plan.Segments[sIdx];
            byte sectionIdx = (byte)BridgeGeometry.SectionIndexForFraction(
                (sIdx + 0.5) / System.Math.Max(segCount, 1), bayCount);
            double yaw = DeterministicMath.Atan2(segment.DirectionNorth, segment.DirectionEast);
            if (segment.TopY > segment.BaseY)
            {
                boxes.Add(new ObstacleBox(
                    segment.CentreEast, segment.CentreNorth, yaw,
                    segment.HalfLength + 0.05, segment.BaseHalfWidth + 0.05,
                    segment.BaseY, segment.TopY,
                    0UL, segment.TopY, DestructionConfig.UnknownArchetypeIndex,
                    damFlags, sectionIdx, (byte)bayCount, subtype));
            }
        }

        // Valve house on crest belongs to the same bay as its host segment (collapses when breached).
        for (int sIdx = 0; sIdx < segCount; sIdx++)
        {
            DamGeometry.Segment segment = plan.Segments[sIdx];
            if (segment.Notched)
            {
                continue;
            }

            byte sectionIdx = (byte)BridgeGeometry.SectionIndexForFraction(
                (sIdx + 0.5) / System.Math.Max(segCount, 1), bayCount);
            var up = new Vector2D(segment.UpstreamEast, segment.UpstreamNorth);
            var centre = new Vector2D(
                (segment.StartEast + segment.EndEast) * 0.5 - up.X * segment.CrestHalfWidth * 0.25,
                (segment.StartNorth + segment.EndNorth) * 0.5 - up.Y * segment.CrestHalfWidth * 0.25);
            double yaw = DeterministicMath.Atan2(segment.DirectionNorth, segment.DirectionEast);
            boxes.Add(new ObstacleBox(
                centre.X, centre.Y, yaw, 2.3, 1.6, segment.TopY, segment.TopY + 4.5,
                0UL, segment.TopY, DestructionConfig.UnknownArchetypeIndex,
                damFlags | ObstacleBoxFlags.UpperPart, sectionIdx, (byte)bayCount, subtype));
            break;
        }

        if (landmark.Towers > 0 && segCount > 0)
        {
            double towerMeters = landmark.TowerMeters ?? 8.0;
            foreach (DamGeometry.CrestTower tower in DamGeometry.CrestTowers(
                plan, landmark.Towers, towerMeters))
            {
                byte nearestSection = NearestSegmentSection(in plan, tower.East, tower.North, bayCount);
                double yaw = DeterministicMath.Atan2(tower.DirectionNorth, tower.DirectionEast);
                boxes.Add(new ObstacleBox(
                    tower.East, tower.North, yaw,
                    tower.HalfSide + 0.2, tower.HalfSide + 0.2,
                    tower.BaseY - 0.5, tower.TopY,
                    0UL, tower.TopY, DestructionConfig.UnknownArchetypeIndex,
                    damFlags | ObstacleBoxFlags.UpperPart, nearestSection, (byte)bayCount, subtype));
            }
        }
    }

    private static byte NearestSegmentSection(in DamGeometry.Plan plan, double east, double north, int bayCount)
    {
        double bestDistSq = double.MaxValue;
        int bestIdx = 0;
        for (int i = 0; i < plan.Segments.Count; i++)
        {
            DamGeometry.Segment seg = plan.Segments[i];
            double de = seg.CentreEast - east;
            double dn = seg.CentreNorth - north;
            double dSq = de * de + dn * dn;
            if (dSq < bestDistSq)
            {
                bestDistSq = dSq;
                bestIdx = i;
            }
        }

        return (byte)BridgeGeometry.SectionIndexForFraction(
            (bestIdx + 0.5) / System.Math.Max(plan.Segments.Count, 1), bayCount);
    }

    private static void ArchBridge(List<ObstacleBox> boxes, LandmarkDefinition landmark,
        IGroundSurface ground, Obb obb)
    {
        Vector2D u = obb.U;
        double halfLength = obb.Length * 0.5;
        double halfWidth = obb.Width * 0.5;
        double westSign = u.X >= 0.0 ? -1.0 : 1.0;
        Vector2D westEnd = obb.Centre + u * (westSign * halfLength);
        Vector2D eastEnd = obb.Centre - u * (westSign * halfLength);
        Vector2D dir = Normalize(eastEnd - westEnd);
        Vector2D across = new(-dir.Y, dir.X);
        double along = obb.Length;
        const double roadLift = 0.55;
        const double deckDepth = 1.25;
        var water = ground as IWaterSurfaceProvider;
        BridgeGeometry.ComputeStraightDeckParameters(
            westEnd.X, westEnd.Y, eastEnd.X, eastEnd.Y,
            roadLift, deckDepth,
            ground.HeightAt,
            water is not null
                ? (e, n) => water.TryGetWaterSurface(e, n, out double wz) ? wz : null
                : null,
            out double deckWest, out double deckEast, out double raise);

        double DeckAt(double t) => deckWest + (deckEast - deckWest) * t
            + raise * DeterministicMath.Sin(DeterministicMath.Pi * t);
        Vector2D PointAt(double s) => westEnd + dir * s;

        int sectionCount = BridgeGeometry.ComputeLandmarkBridgeSectionCount(along, landmark.Spans);
        byte subtype = (byte)(BridgeObstacles.SubtypeBridgeOffset + (byte)StructureCell.Bridge.StoneArch);
        double yaw = DeterministicMath.Atan2(dir.Y, dir.X);

        const int deckSteps = 12;
        for (int i = 0; i < deckSteps; i++)
        {
            double t0 = (double)i / deckSteps, t1 = (double)(i + 1) / deckSteps;
            Vector2D p0 = Lerp(westEnd, eastEnd, t0), p1 = Lerp(westEnd, eastEnd, t1);
            double y0 = DeckAt(t0), y1 = DeckAt(t1);
            double top = System.Math.Max(y0, y1);
            byte secIdx = (byte)BridgeGeometry.SectionIndexForFraction((t0 + t1) * 0.5, sectionCount);
            Vector2D c = (p0 + p1) * 0.5;
            boxes.Add(new ObstacleBox(
                c.X, c.Y, yaw, Distance(p0, p1) * 0.5 + 0.2, halfWidth,
                top - 1.5, top, 0UL, top, DestructionConfig.UnknownArchetypeIndex,
                ObstacleBoxFlags.None, secIdx, (byte)sectionCount, subtype));
        }

        bool through = landmark.Style != "deck";
        int spans = System.Math.Max(landmark.Spans, 1);
        double ribInset = System.Math.Max(halfWidth - 0.55, halfWidth * 0.5);
        const double ribHalf = 1.0;
        int totalSteps = System.Math.Clamp(spans * 4, 8, 12);
        double valleyFloor = double.MaxValue;
        for (int i = 0; i <= 20; i++)
        {
            Vector2D point = PointAt(along * i / 20.0);
            valleyFloor = System.Math.Min(valleyFloor, ground.HeightAt(point.X, point.Y));
        }

        double springY = System.Math.Max(DeckAt(0.5) - landmark.HeightMeters, valleyFloor - 2.0);
        double ArchY(int span, double at)
        {
            double inset = !through && spans == 1 ? 0.32 : 0.0;
            double s0 = (span + inset) / spans;
            double s1 = (span + 1.0 - inset) / spans;
            double s = s0 + (s1 - s0) * at;
            if (through)
            {
                return DeckAt(s) + landmark.HeightMeters * DeterministicMath.Sin(DeterministicMath.Pi * at);
            }

            double crown = DeckAt((s0 + s1) * 0.5) - deckDepth - 0.2;
            double spring = System.Math.Min(springY, crown - 2.0);
            return spring + (crown - spring) * DeterministicMath.Sin(DeterministicMath.Pi * at);
        }

        for (int span = 0; span < spans; span++)
        {
            int count = System.Math.Max(1, totalSteps / spans + (span < totalSteps % spans ? 1 : 0));
            double inset = !through && spans == 1 ? 0.32 : 0.0;
            for (int side = -1; side <= 1; side += 2)
            {
                Vector2D offset = across * (side * ribInset);
                double previousY = ArchY(span, 0.0);
                double prevS = (span + inset) / spans;
                Vector2D previous = PointAt(prevS * along) + offset;
                for (int k = 1; k <= count; k++)
                {
                    double at = (double)k / count;
                    double s = (span + inset + (1.0 - 2.0 * inset) * at) / spans;
                    Vector2D point = PointAt(s * along) + offset;
                    double y = ArchY(span, at);
                    byte secIdx = (byte)BridgeGeometry.SectionIndexForFraction((prevS + s) * 0.5, sectionCount);
                    Vector2D c = (previous + point) * 0.5;
                    double minY = System.Math.Min(previousY, y) - 0.9;
                    double maxY = System.Math.Max(previousY, y) + 0.9;
                    boxes.Add(new ObstacleBox(
                        c.X, c.Y, yaw, Distance(previous, point) * 0.5 + 0.8, ribHalf + 0.35,
                        minY, maxY, 0UL, maxY, DestructionConfig.UnknownArchetypeIndex,
                        ObstacleBoxFlags.None, secIdx, (byte)sectionCount, subtype));
                    previous = point;
                    previousY = y;
                    prevS = s;
                }
            }
        }

        if (landmark.TowerMeters is double towerMeters)
        {
            double side = System.Math.Clamp(8.0 + halfWidth * 0.4, 8.0, 16.0);
            for (int end = 0; end <= 1; end++)
            {
                Vector2D endPoint = end == 0 ? westEnd : eastEnd;
                double deckY = end == 0 ? DeckAt(0.0) : DeckAt(1.0);
                byte pierIdx = end == 0 ? (byte)0 : (byte)sectionCount;
                for (int towerSide = -1; towerSide <= 1; towerSide += 2)
                {
                    Vector2D centre = endPoint
                        + across * (towerSide * (halfWidth + side * 0.5))
                        + dir * ((end == 0 ? 1.0 : -1.0) * side * 0.5);
                    double localGround = ground.HeightAt(centre.X, centre.Y);
                    boxes.Add(new ObstacleBox(
                        centre.X, centre.Y, yaw, side * 0.5 + 0.2, side * 0.5 + 0.2,
                        localGround - 1.0, deckY + towerMeters + 0.5,
                        0UL, deckY + towerMeters + 0.5, DestructionConfig.UnknownArchetypeIndex,
                        ObstacleBoxFlags.BridgePier, pierIdx, (byte)sectionCount, subtype));
                }
            }
        }

        for (int end = 0; end <= 1; end++)
        {
            Vector2D at = end == 0 ? westEnd : eastEnd;
            double localGround = ground.HeightAt(at.X, at.Y);
            double deckY = end == 0 ? DeckAt(0.0) : DeckAt(1.0);
            byte pierIdx = end == 0 ? (byte)0 : (byte)sectionCount;
            boxes.Add(new ObstacleBox(
                at.X, at.Y, yaw, 2.6, halfWidth + 0.7, localGround - 2.0, deckY + 0.5,
                0UL, deckY + 0.5, DestructionConfig.UnknownArchetypeIndex,
                ObstacleBoxFlags.BridgePier, pierIdx, (byte)sectionCount, subtype));
        }
    }

    private static void Bascule(List<ObstacleBox> boxes, LandmarkDefinition landmark,
        IGroundSurface ground, Obb obb)
    {
        double height = landmark.HeightMeters;
        string style = landmark.Style;
        Vector2D u = obb.U;
        double halfLength = obb.Length * 0.5;
        double halfWidth = obb.Width * 0.5;
        double westSign = u.X >= 0.0 ? -1.0 : 1.0;
        Vector2D westEnd = obb.Centre + u * (westSign * halfLength);
        Vector2D eastEnd = obb.Centre - u * (westSign * halfLength);
        Vector2D dir = Normalize(eastEnd - westEnd);
        Vector2D across = new(-dir.Y, dir.X);
        const double roadLift = 0.55;
        const double depth = 1.3;
        var water = ground as IWaterSurfaceProvider;
        BridgeGeometry.ComputeStraightDeckParameters(
            westEnd.X, westEnd.Y, eastEnd.X, eastEnd.Y,
            roadLift, depth,
            ground.HeightAt,
            water is not null
                ? (e, n) => water.TryGetWaterSurface(e, n, out double wz) ? wz : null
                : null,
            out double deckWest, out double deckEast, out double raise);

        double DeckAt(double t) => deckWest + (deckEast - deckWest) * t
            + raise * DeterministicMath.Sin(DeterministicMath.Pi * t);

        double along = obb.Length;
        int sectionCount = BridgeGeometry.ComputeLandmarkBridgeSectionCount(along, landmark.Spans);
        byte subtype = (byte)(BridgeObstacles.SubtypeBridgeOffset + (byte)StructureCell.Bridge.Bascule);
        double yaw = DeterministicMath.Atan2(dir.Y, dir.X);

        int steps = System.Math.Clamp((int)(along / 4.0), 8, 40);
        for (int i = 0; i < steps; i++)
        {
            double t0 = (double)i / steps, t1 = (double)(i + 1) / steps;
            Vector2D p0 = Lerp(westEnd, eastEnd, t0), p1 = Lerp(westEnd, eastEnd, t1);
            double y0 = DeckAt(t0), y1 = DeckAt(t1);
            double top = System.Math.Max(y0, y1);
            byte secIdx = (byte)BridgeGeometry.SectionIndexForFraction((t0 + t1) * 0.5, sectionCount);
            Vector2D c = (p0 + p1) * 0.5;
            boxes.Add(new ObstacleBox(
                c.X, c.Y, yaw, Distance(p0, p1) * 0.5, halfWidth, top - 1.5, top,
                0UL, top, DestructionConfig.UnknownArchetypeIndex,
                ObstacleBoxFlags.None, secIdx, (byte)sectionCount, subtype));
        }

        if (style != "tower_bridge")
        {
            double frameRise = System.Math.Clamp(height + 3.0, 6.0, 8.0);
            double toeAt = along * 0.55;
            double frameTop = 0.0;
            for (int i = 0; i <= 8; i++)
            {
                double s = 1.5 + (toeAt - 1.5) * i / 8.0;
                frameTop = System.Math.Max(frameTop, DeckAt(s / System.Math.Max(along, 0.01)));
            }

            Vector2D frameCentre = westEnd + dir * ((1.5 + toeAt) * 0.5);
            boxes.Add(new ObstacleBox(
                frameCentre.X, frameCentre.Y, yaw, (toeAt - 1.5) * 0.5, halfWidth + 2.6,
                frameTop - 2.6, frameTop + frameRise + 0.5,
                0UL, frameTop + frameRise + 0.5, DestructionConfig.UnknownArchetypeIndex,
                ObstacleBoxFlags.UpperPart, 0, (byte)sectionCount, subtype));

            Vector2D cabin = westEnd + dir * (along * 0.10) + across * (halfWidth + 3.0);
            double cabinGround = ground.HeightAt(cabin.X, cabin.Y);
            double deck = DeckAt(0.10);
            double cabinTop = System.Math.Max(cabinGround, deckWest) + 3.2;
            boxes.Add(new ObstacleBox(
                cabin.X, cabin.Y, yaw, 2.2, 1.9,
                System.Math.Min(cabinGround - ElementFooting, deck - 1.0), cabinTop + 1.1,
                0UL, cabinTop + 1.1, DestructionConfig.UnknownArchetypeIndex,
                ObstacleBoxFlags.None, 0, (byte)sectionCount, subtype));
        }
        else
        {
            double baseElevation = water is not null && water.TryGetWaterSurface(obb.Centre.X, obb.Centre.Y, out double wz)
                ? System.Math.Max(ground.HeightAt(obb.Centre.X, obb.Centre.Y), wz)
                : ground.HeightAt(obb.Centre.X, obb.Centre.Y);
            double apex = System.Math.Max(height, 24.0);
            double towerSide = System.Math.Clamp(halfWidth * 1.15, 9.0, 18.0);
            double separation = System.Math.Min(30.0, along * 0.22);
            double walkY = baseElevation + apex * 0.86;
            for (int side = -1; side <= 1; side += 2)
            {
                Vector2D centre = obb.Centre + dir * (side * separation);
                double localGround = water is not null && water.TryGetWaterSurface(centre.X, centre.Y, out double tWz)
                    ? System.Math.Max(ground.HeightAt(centre.X, centre.Y), tWz)
                    : ground.HeightAt(centre.X, centre.Y);
                byte pierIdx = side < 0 ? (byte)1 : (byte)System.Math.Max(1, sectionCount - 1);
                boxes.Add(new ObstacleBox(
                    centre.X, centre.Y, yaw, towerSide * 0.5, towerSide * 0.5,
                    localGround - ElementFooting, localGround + apex,
                    0UL, localGround + apex, DestructionConfig.UnknownArchetypeIndex,
                    ObstacleBoxFlags.BridgePier, pierIdx, (byte)sectionCount, subtype));
            }

            byte midSec = (byte)(sectionCount / 2);
            boxes.Add(new ObstacleBox(
                obb.Centre.X, obb.Centre.Y, yaw, separation, halfWidth, walkY - 1.0, walkY + 1.0,
                0UL, walkY + 1.0, DestructionConfig.UnknownArchetypeIndex,
                ObstacleBoxFlags.UpperPart, midSec, (byte)sectionCount, subtype));
        }

        for (int end = 0; end <= 1; end++)
        {
            Vector2D at = end == 0 ? westEnd : eastEnd;
            double localGround = ground.HeightAt(at.X, at.Y);
            double deckY = end == 0 ? DeckAt(0.0) : DeckAt(1.0);
            byte pierIdx = end == 0 ? (byte)0 : (byte)sectionCount;
            boxes.Add(new ObstacleBox(
                at.X, at.Y, yaw, 2.6, halfWidth + 0.7, localGround - 2.0, deckY,
                0UL, deckY, DestructionConfig.UnknownArchetypeIndex,
                ObstacleBoxFlags.BridgePier, pierIdx, (byte)sectionCount, subtype));
        }
    }
}
