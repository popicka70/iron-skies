using System;
using System.Collections.Generic;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.World;

/// <summary>
/// A single deterministic roadside vegetation placement (poplar, broadleaf tree, or
/// bocage hedgerow segment) emitted by <see cref="RoadsideAvenuePlanner"/> in UTM30 world metres.
/// </summary>
public readonly record struct RoadsideTreeCandidate(
    double East,
    double North,
    float Scale,
    float Yaw,
    float Phase,
    byte Kind = 0);

/// <summary>
/// Spatial exclusion index for a single structure block or cell (buildings,
/// urban districts, bridges and intersecting roads/railways). Built on a
/// worker thread from decoded <see cref="StructureCell.Data"/>.
/// </summary>
public sealed class RoadsideExclusionIndex
{
    public const double BucketSizeMeters = 64.0;
    public const double UrbanGridMeters = 200.0;

    private readonly struct Aabb
    {
        public readonly float MinE;
        public readonly float MinN;
        public readonly float MaxE;
        public readonly float MaxN;

        public Aabb(float minE, float minN, float maxE, float maxN)
        {
            MinE = minE;
            MinN = minN;
            MaxE = maxE;
            MaxN = maxN;
        }

        public bool Contains(double east, double north) =>
            east >= MinE && east <= MaxE && north >= MinN && north <= MaxN;
    }

    private readonly struct LineSeg
    {
        public readonly double Ax;
        public readonly double Ay;
        public readonly double Bx;
        public readonly double By;
        public readonly double ClearanceSq;
        public readonly int LineIndex;

        public LineSeg(double ax, double ay, double bx, double by, double clearance, int lineIndex)
        {
            Ax = ax;
            Ay = ay;
            Bx = bx;
            By = by;
            ClearanceSq = clearance * clearance;
            LineIndex = lineIndex;
        }
    }

    private readonly double _originEast;
    private readonly double _originNorth;
    private readonly double _tileSize;
    private readonly int _urbanCols;
    private readonly int _bucketCols;
    private readonly bool[] _urbanCells;
    private readonly List<Aabb>?[] _buildingBuckets;
    private readonly List<LineSeg>?[] _roadBuckets;
    private readonly List<LineSeg>?[] _bridgeBuckets;

    private RoadsideExclusionIndex(
        double originEast,
        double originNorth,
        double tileSize,
        int urbanCols,
        int bucketCols,
        bool[] urbanCells,
        List<Aabb>?[] buildingBuckets,
        List<LineSeg>?[] roadBuckets,
        List<LineSeg>?[] bridgeBuckets)
    {
        _originEast = originEast;
        _originNorth = originNorth;
        _tileSize = tileSize;
        _urbanCols = urbanCols;
        _bucketCols = bucketCols;
        _urbanCells = urbanCells;
        _buildingBuckets = buildingBuckets;
        _roadBuckets = roadBuckets;
        _bridgeBuckets = bridgeBuckets;
    }

    public bool Contains(double east, double north) =>
        east >= _originEast && east < _originEast + _tileSize
        && north >= _originNorth && north < _originNorth + _tileSize;

    public bool IsUrban(double east, double north)
    {
        int ux = (int)System.Math.Floor((east - _originEast) / UrbanGridMeters);
        int uy = (int)System.Math.Floor((north - _originNorth) / UrbanGridMeters);
        if ((uint)ux >= (uint)_urbanCols || (uint)uy >= (uint)_urbanCols)
        {
            return false;
        }

        return _urbanCells[uy * _urbanCols + ux];
    }

    public bool IsNearBuilding(double east, double north)
    {
        int idx = BucketIndex(east, north);
        if (idx < 0 || _buildingBuckets[idx] is not { } list)
        {
            return false;
        }

        for (int i = 0; i < list.Count; i++)
        {
            if (list[i].Contains(east, north))
            {
                return true;
            }
        }

        return false;
    }

    public bool IsNearBridge(double east, double north)
    {
        int idx = BucketIndex(east, north);
        if (idx < 0 || _bridgeBuckets[idx] is not { } list)
        {
            return false;
        }

        for (int i = 0; i < list.Count; i++)
        {
            LineSeg s = list[i];
            if (DistanceSquaredToSegment(east, north, s.Ax, s.Ay, s.Bx, s.By) <= s.ClearanceSq)
            {
                return true;
            }
        }

        return false;
    }

    public bool IsOnRoadOrRail(double east, double north, int excludedLineIndex = -1)
    {
        int idx = BucketIndex(east, north);
        if (idx < 0 || _roadBuckets[idx] is not { } list)
        {
            return false;
        }

        for (int i = 0; i < list.Count; i++)
        {
            LineSeg s = list[i];
            if (s.LineIndex == excludedLineIndex)
            {
                continue;
            }

            if (DistanceSquaredToSegment(east, north, s.Ax, s.Ay, s.Bx, s.By) <= s.ClearanceSq)
            {
                return true;
            }
        }

        return false;
    }

    public bool IsBlocked(double east, double north) =>
        IsUrban(east, north)
        || IsNearBuilding(east, north)
        || IsNearBridge(east, north)
        || IsOnRoadOrRail(east, north);

    private int BucketIndex(double east, double north)
    {
        int bx = (int)System.Math.Floor((east - _originEast) / BucketSizeMeters);
        int by = (int)System.Math.Floor((north - _originNorth) / BucketSizeMeters);
        if ((uint)bx >= (uint)_bucketCols || (uint)by >= (uint)_bucketCols)
        {
            return -1;
        }

        return by * _bucketCols + bx;
    }

    public static RoadsideExclusionIndex Build(
        double originEast,
        double originNorth,
        double tileSize,
        StructureCell.Data data,
        double buildingClearanceMeters,
        double bridgeClearanceMeters,
        double roadEdgeClearanceMeters,
        int urbanCellThreshold,
        int urbanNeighborhoodThreshold)
    {
        int urbanCols = System.Math.Max(1, (int)System.Math.Ceiling(tileSize / UrbanGridMeters));
        int bucketCols = System.Math.Max(1, (int)System.Math.Ceiling(tileSize / BucketSizeMeters));
        var urbanCounts = new int[urbanCols * urbanCols];
        var urbanCells = new bool[urbanCols * urbanCols];
        var buildingBuckets = new List<Aabb>?[bucketCols * bucketCols];
        var roadBuckets = new List<LineSeg>?[bucketCols * bucketCols];
        var bridgeBuckets = new List<LineSeg>?[bucketCols * bucketCols];

        foreach (StructureCell.Record rec in data.Records)
        {
            double e = originEast + rec.East;
            double n = originNorth + rec.North;
            float halfSpan = (float)(0.5 * System.Math.Sqrt(rec.Length * rec.Length + rec.Width * rec.Width)
                + buildingClearanceMeters);
            var box = new Aabb(
                (float)(e - halfSpan), (float)(n - halfSpan),
                (float)(e + halfSpan), (float)(n + halfSpan));
            AddAabb(buildingBuckets, originEast, originNorth, bucketCols, box);
            CountUrban(urbanCounts, originEast, originNorth, urbanCols, e, n);
        }

        foreach (StructureCell.Mesh mesh in data.Meshes)
        {
            int pts = mesh.Points.Length / 2;
            int outer = mesh.RingSizes.Length > 0 ? System.Math.Min(mesh.RingSizes[0], pts) : pts;
            if (outer < 3)
            {
                continue;
            }

            double minE = double.PositiveInfinity, minN = double.PositiveInfinity;
            double maxE = double.NegativeInfinity, maxN = double.NegativeInfinity;
            for (int i = 0; i < outer; i++)
            {
                double pe = originEast + mesh.Points[i * 2];
                double pn = originNorth + mesh.Points[i * 2 + 1];
                if (pe < minE) minE = pe;
                if (pe > maxE) maxE = pe;
                if (pn < minN) minN = pn;
                if (pn > maxN) maxN = pn;
            }

            var box = new Aabb(
                (float)(minE - buildingClearanceMeters), (float)(minN - buildingClearanceMeters),
                (float)(maxE + buildingClearanceMeters), (float)(maxN + buildingClearanceMeters));
            AddAabb(buildingBuckets, originEast, originNorth, bucketCols, box);
            CountUrban(urbanCounts, originEast, originNorth, urbanCols,
                0.5 * (minE + maxE), 0.5 * (minN + maxN));
        }

        for (int uy = 0; uy < urbanCols; uy++)
        {
            for (int ux = 0; ux < urbanCols; ux++)
            {
                int cellCount = urbanCounts[uy * urbanCols + ux];
                if (cellCount >= urbanCellThreshold)
                {
                    urbanCells[uy * urbanCols + ux] = true;
                    continue;
                }

                int sum = 0;
                for (int dy = -1; dy <= 1; dy++)
                {
                    int ny = uy + dy;
                    if ((uint)ny >= (uint)urbanCols) continue;
                    for (int dx = -1; dx <= 1; dx++)
                    {
                        int nx = ux + dx;
                        if ((uint)nx >= (uint)urbanCols) continue;
                        sum += urbanCounts[ny * urbanCols + nx];
                    }
                }

                if (sum >= urbanNeighborhoodThreshold)
                {
                    urbanCells[uy * urbanCols + ux] = true;
                }
            }
        }

        for (int lineIdx = 0; lineIdx < data.Lines.Length; lineIdx++)
        {
            StructureCell.Line line = data.Lines[lineIdx];
            int count = line.Points.Length / 2;
            if (count < 2)
            {
                continue;
            }

            bool isBridge = (line.Flags & StructureCell.LineBridge) != 0
                || line.Bridge != StructureCell.Bridge.None;
            double roadClearance = line.Width * 0.5 + roadEdgeClearanceMeters;

            for (int i = 0; i < count - 1; i++)
            {
                double ax = originEast + line.Points[i * 2];
                double ay = originNorth + line.Points[i * 2 + 1];
                double bx = originEast + line.Points[i * 2 + 2];
                double by = originNorth + line.Points[i * 2 + 3];
                if ((bx - ax) * (bx - ax) + (by - ay) * (by - ay) < 1e-4)
                {
                    continue;
                }

                AddSegment(roadBuckets, originEast, originNorth, bucketCols,
                    new LineSeg(ax, ay, bx, by, roadClearance, lineIdx), roadClearance);
                if (isBridge)
                {
                    AddSegment(bridgeBuckets, originEast, originNorth, bucketCols,
                        new LineSeg(ax, ay, bx, by, bridgeClearanceMeters, lineIdx), bridgeClearanceMeters);
                }
            }
        }

        return new RoadsideExclusionIndex(
            originEast, originNorth, tileSize, urbanCols, bucketCols,
            urbanCells, buildingBuckets, roadBuckets, bridgeBuckets);
    }

    private static void CountUrban(
        int[] urbanCounts, double originEast, double originNorth, int urbanCols, double east, double north)
    {
        int ux = (int)System.Math.Floor((east - originEast) / UrbanGridMeters);
        int uy = (int)System.Math.Floor((north - originNorth) / UrbanGridMeters);
        if ((uint)ux < (uint)urbanCols && (uint)uy < (uint)urbanCols)
        {
            urbanCounts[uy * urbanCols + ux]++;
        }
    }

    private static void AddAabb(
        List<Aabb>?[] buckets, double originEast, double originNorth, int bucketCols, in Aabb box)
    {
        int x0 = System.Math.Clamp((int)System.Math.Floor((box.MinE - originEast) / BucketSizeMeters), 0, bucketCols - 1);
        int x1 = System.Math.Clamp((int)System.Math.Floor((box.MaxE - originEast) / BucketSizeMeters), 0, bucketCols - 1);
        int y0 = System.Math.Clamp((int)System.Math.Floor((box.MinN - originNorth) / BucketSizeMeters), 0, bucketCols - 1);
        int y1 = System.Math.Clamp((int)System.Math.Floor((box.MaxN - originNorth) / BucketSizeMeters), 0, bucketCols - 1);
        for (int y = y0; y <= y1; y++)
        {
            for (int x = x0; x <= x1; x++)
            {
                int idx = y * bucketCols + x;
                (buckets[idx] ??= new List<Aabb>(4)).Add(box);
            }
        }
    }

    private static void AddSegment(
        List<LineSeg>?[] buckets, double originEast, double originNorth, int bucketCols,
        in LineSeg seg, double pad)
    {
        double minE = System.Math.Min(seg.Ax, seg.Bx) - pad;
        double maxE = System.Math.Max(seg.Ax, seg.Bx) + pad;
        double minN = System.Math.Min(seg.Ay, seg.By) - pad;
        double maxN = System.Math.Max(seg.Ay, seg.By) + pad;
        int x0 = System.Math.Clamp((int)System.Math.Floor((minE - originEast) / BucketSizeMeters), 0, bucketCols - 1);
        int x1 = System.Math.Clamp((int)System.Math.Floor((maxE - originEast) / BucketSizeMeters), 0, bucketCols - 1);
        int y0 = System.Math.Clamp((int)System.Math.Floor((minN - originNorth) / BucketSizeMeters), 0, bucketCols - 1);
        int y1 = System.Math.Clamp((int)System.Math.Floor((maxN - originNorth) / BucketSizeMeters), 0, bucketCols - 1);
        for (int y = y0; y <= y1; y++)
        {
            for (int x = x0; x <= x1; x++)
            {
                int idx = y * bucketCols + x;
                (buckets[idx] ??= new List<LineSeg>(4)).Add(seg);
            }
        }
    }

    internal static double DistanceSquaredToSegment(
        double px, double py, double ax, double ay, double bx, double by)
    {
        double dx = bx - ax;
        double dy = by - ay;
        double lenSq = dx * dx + dy * dy;
        if (lenSq < 1e-9)
        {
            double ox = px - ax, oy = py - ay;
            return ox * ox + oy * oy;
        }

        double t = System.Math.Clamp(((px - ax) * dx + (py - ay) * dy) / lenSq, 0.0, 1.0);
        double cx = ax + t * dx;
        double cy = ay + t * dy;
        double rx = px - cx, ry = py - cy;
        return rx * rx + ry * ry;
    }
}

/// <summary>
/// Precomputed roadside poplar candidates + exclusion index for one 8 km structure block.
/// </summary>
public sealed class RoadsideBlockData
{
    public required int BlockX { get; init; }
    public required int BlockY { get; init; }
    public required double BlockSize { get; init; }
    public required RoadsideTreeCandidate[] Candidates { get; init; }
    public required RoadsideExclusionIndex Exclusion { get; init; }
}

/// <summary>
/// Deterministic, engine-free planner that samples rural Primary/Secondary/Tertiary
/// road polylines from decoded structure blocks into Lombardy poplar avenue rows
/// (spec 0017), filtering out urban districts, building footprints, bridges,
/// intersecting roads/railways, and optional landmark/airfield clear zones.
/// </summary>
public static class RoadsideAvenuePlanner
{
    public const double MinAvenueLengthMeters = 80.0;
    public const double MinStraightnessRatio = 0.45;
    public const double CorridorGridMeters = 600.0;
    public const double VergeClearanceMeters = 3.8;
    public const double BlockBuildingClearanceMeters = 10.0;
    public const double CellBuildingClearanceMeters = 10.0;
    public const double BridgeClearanceMeters = 22.0;
    public const double RoadEdgeClearanceMeters = 1.8;

    public const byte KindPoplar = 0;
    public const byte KindBroadleaf = 1;
    public const byte KindHedgerow = 2;

    private enum AvenueMode : byte
    {
        None = 0,
        Both = 1,
        SinglePositive = 2,
        SingleNegative = 3,
    }

    public static RoadsideExclusionIndex BuildCellExclusion(
        int cellX, int cellY, double cellSize, StructureCell.Data data)
    {
        return RoadsideExclusionIndex.Build(
            cellX * cellSize,
            cellY * cellSize,
            cellSize,
            data,
            CellBuildingClearanceMeters,
            BridgeClearanceMeters,
            RoadEdgeClearanceMeters,
            urbanCellThreshold: 14,
            urbanNeighborhoodThreshold: 45);
    }

    public static RoadsideBlockData PlanBlock(
        int blockX,
        int blockY,
        double blockSize,
        StructureCell.Data data,
        IStructureBuildingFilter? precinctFilter = null,
        Func<double, double, bool>? extraExcluded = null)
    {
        double originEast = blockX * blockSize;
        double originNorth = blockY * blockSize;
        RoadsideExclusionIndex exclusion = RoadsideExclusionIndex.Build(
            originEast,
            originNorth,
            blockSize,
            data,
            BlockBuildingClearanceMeters,
            BridgeClearanceMeters,
            RoadEdgeClearanceMeters,
            urbanCellThreshold: 6,
            urbanNeighborhoodThreshold: 22);

        var candidates = new List<RoadsideTreeCandidate>(256);
        var segments = new List<(double Ax, double Ay, double Bx, double By, double StartAlong, double Length)>(32);

        for (int lineIdx = 0; lineIdx < data.Lines.Length; lineIdx++)
        {
            StructureCell.Line line = data.Lines[lineIdx];
            if (!IsEligibleRoad(line))
            {
                continue;
            }

            int count = line.Points.Length / 2;
            if (count < 2)
            {
                continue;
            }

            // Canonicalize polyline vertex direction once from overall chord so
            // opposite OSM way digitizations traverse identical coordinates & sides.
            double origStartE = originEast + line.Points[0];
            double origStartN = originNorth + line.Points[1];
            double origEndE = originEast + line.Points[(count - 1) * 2];
            double origEndN = originNorth + line.Points[(count - 1) * 2 + 1];
            double rawChordDx = origEndE - origStartE;
            double rawChordDy = origEndN - origStartN;
            bool reverseOrder = rawChordDx < -1e-4 || (System.Math.Abs(rawChordDx) <= 1e-4 && rawChordDy < 0.0);

            segments.Clear();
            double totalLength = 0.0;
            for (int i = 0; i < count - 1; i++)
            {
                int i0 = reverseOrder ? (count - 1 - i) : i;
                int i1 = reverseOrder ? (count - 2 - i) : (i + 1);
                double ax = originEast + line.Points[i0 * 2];
                double ay = originNorth + line.Points[i0 * 2 + 1];
                double bx = originEast + line.Points[i1 * 2];
                double by = originNorth + line.Points[i1 * 2 + 1];
                double len = System.Math.Sqrt((bx - ax) * (bx - ax) + (by - ay) * (by - ay));
                if (len < 0.5)
                {
                    continue;
                }

                segments.Add((ax, ay, bx, by, totalLength, len));
                totalLength += len;
            }

            if (segments.Count == 0 || totalLength < MinAvenueLengthMeters)
            {
                continue;
            }

            double startE = segments[0].Ax;
            double startN = segments[0].Ay;
            double endE = segments[^1].Bx;
            double endN = segments[^1].By;
            double chord = System.Math.Sqrt((endE - startE) * (endE - startE) + (endN - startN) * (endN - startN));
            if (chord < totalLength * MinStraightnessRatio)
            {
                continue;
            }

            double midE = 0.5 * (startE + endE);
            double midN = 0.5 * (startN + endN);
            AvenueMode mode = SelectAvenueMode(line.Kind, midE, midN, endE - startE, endN - startN, out bool isBocageHedge);
            if (mode == AvenueMode.None)
            {
                continue;
            }

            double spacing = isBocageHedge ? 8.5 : SpacingForKind(line.Kind);
            double lateralOffset = line.Width * 0.5 + VergeClearanceMeters + (isBocageHedge ? 0.35 : 0.0);
            double selfMinDistSq = (line.Width * 0.5 + RoadEdgeClearanceMeters)
                * (line.Width * 0.5 + RoadEdgeClearanceMeters);
            int segCursor = 0;
            int stepIndex = 0;

            for (double along = spacing * 0.5; along <= totalLength - spacing * 0.5; along += spacing, stepIndex++)
            {
                while (segCursor < segments.Count - 1
                    && along > segments[segCursor].StartAlong + segments[segCursor].Length)
                {
                    segCursor++;
                }

                var seg = segments[segCursor];
                double t = seg.Length > 1e-6 ? System.Math.Clamp((along - seg.StartAlong) / seg.Length, 0.0, 1.0) : 0.0;
                double baseE = seg.Ax + (seg.Bx - seg.Ax) * t;
                double baseN = seg.Ay + (seg.By - seg.Ay) * t;
                double tx = (seg.Bx - seg.Ax) / seg.Length;
                double ty = (seg.By - seg.Ay) / seg.Length;
                double nx = -ty;
                double ny = tx;
                double tangentYaw = System.Math.Atan2(ty, tx);

                for (int side = 0; side < 2; side++)
                {
                    double sign = side == 0 ? 1.0 : -1.0;
                    if (mode == AvenueMode.SinglePositive && sign < 0.0) continue;
                    if (mode == AvenueMode.SingleNegative && sign > 0.0) continue;

                    double rawE = baseE + nx * (lateralOffset * sign);
                    double rawN = baseN + ny * (lateralOffset * sign);
                    int qx = (int)System.Math.Round(rawE * 2.0);
                    int qy = (int)System.Math.Round(rawN * 2.0);

                    if (isBocageHedge)
                    {
                        // Natural farm-gate / lane field openings (~14%) in bocage hedge banks.
                        if ((Hash(qx, qy, 11) % 7u) == 0u)
                        {
                            continue;
                        }

                        double alongJitter = (HashRange(qx, qy, 2) - 0.5) * 2.2;
                        double latJitter = (HashRange(qx, qy, 3) - 0.5) * 1.1;
                        double east = rawE + tx * alongJitter + nx * latJitter;
                        double north = rawN + ty * alongJitter + ny * latJitter;

                        if (exclusion.IsUrban(east, north)
                            || exclusion.IsNearBuilding(east, north)
                            || exclusion.IsNearBridge(east, north)
                            || exclusion.IsOnRoadOrRail(east, north, lineIdx)
                            || IsTooCloseToPolyline(east, north, segments, selfMinDistSq)
                            || precinctFilter?.Contains(east, north) == true
                            || extraExcluded?.Invoke(east, north) == true)
                        {
                            continue;
                        }

                        uint hKind = Hash(qx, qy, 12);
                        float phase = HashRange(qx, qy, 6);
                        if ((hKind % 5u) == 0u)
                        {
                            // Hedgerow emergent oak/beech (80%) or lone poplar (20%).
                            byte treeKind = (hKind & 31u) == 0u ? KindPoplar : KindBroadleaf;
                            float treeScale = 0.78f + 0.44f * HashRange(qx, qy, 14);
                            float treeYaw = (float)(2.0 * System.Math.PI * HashRange(qx, qy, 5));
                            candidates.Add(new RoadsideTreeCandidate(east, north, treeScale, treeYaw, phase, treeKind));
                        }
                        else
                        {
                            float hedgeScale = 0.84f + 0.46f * HashRange(qx, qy, 13);
                            float hedgeYaw = (float)(tangentYaw + (HashRange(qx, qy, 5) - 0.5) * 0.34);
                            candidates.Add(new RoadsideTreeCandidate(east, north, hedgeScale, hedgeYaw, phase, KindHedgerow));
                        }
                    }
                    else
                    {
                        // Formal tree avenue with natural ~9% gaps, multi-height crowns, and under-shrub clusters.
                        if ((Hash(qx, qy, 1) % 11u) == 0u)
                        {
                            continue;
                        }

                        double alongJitter = (HashRange(qx, qy, 2) - 0.5) * 2.4;
                        double latJitter = (HashRange(qx, qy, 3) - 0.5) * 0.9;
                        double east = rawE + tx * alongJitter + nx * latJitter;
                        double north = rawN + ty * alongJitter + ny * latJitter;

                        if (exclusion.IsUrban(east, north)
                            || exclusion.IsNearBuilding(east, north)
                            || exclusion.IsNearBridge(east, north)
                            || exclusion.IsOnRoadOrRail(east, north, lineIdx)
                            || IsTooCloseToPolyline(east, north, segments, selfMinDistSq)
                            || precinctFilter?.Contains(east, north) == true
                            || extraExcluded?.Invoke(east, north) == true)
                        {
                            continue;
                        }

                        uint hScale = Hash(qx, qy, 4);
                        float scale = 0.78f + 0.46f * ((hScale & 0xFFFFFFu) / 16777216.0f);
                        if ((hScale & 15u) == 0u)
                        {
                            scale *= 0.80f;
                        }

                        byte kind = (line.Kind == StructureCell.LineKind.Primary && (hScale & 7u) != 0u)
                            ? KindPoplar
                            : ((hScale & 3u) == 0u ? KindBroadleaf : KindPoplar);
                        float yaw = (float)(2.0 * System.Math.PI * HashRange(qx, qy, 5));
                        float phase = HashRange(qx, qy, 6);
                        candidates.Add(new RoadsideTreeCandidate(east, north, scale, yaw, phase, kind));

                        // Add intermittent low hedgerow shrub between avenue trunks on rural stretches.
                        if ((stepIndex & 1) == 0 && (hScale & 3u) < 2u)
                        {
                            double hAlong = along + spacing * 0.5;
                            if (hAlong <= totalLength - spacing * 0.5)
                            {
                                double shrubE = east + tx * (spacing * 0.5) + nx * 0.45 * sign;
                                double shrubN = north + ty * (spacing * 0.5) + ny * 0.45 * sign;
                                if (!exclusion.IsUrban(shrubE, shrubN)
                                    && !exclusion.IsNearBuilding(shrubE, shrubN)
                                    && !exclusion.IsNearBridge(shrubE, shrubN)
                                    && !exclusion.IsOnRoadOrRail(shrubE, shrubN, lineIdx)
                                    && !IsTooCloseToPolyline(shrubE, shrubN, segments, selfMinDistSq)
                                    && precinctFilter?.Contains(shrubE, shrubN) != true
                                    && extraExcluded?.Invoke(shrubE, shrubN) != true)
                                {
                                    float sScale = 0.78f + 0.36f * HashRange(qx, qy, 15);
                                    float sYaw = (float)(tangentYaw + (HashRange(qx, qy, 16) - 0.5) * 0.36);
                                    candidates.Add(new RoadsideTreeCandidate(shrubE, shrubN, sScale, sYaw, phase, KindHedgerow));
                                }
                            }
                        }
                    }
                }
            }
        }

        return new RoadsideBlockData
        {
            BlockX = blockX,
            BlockY = blockY,
            BlockSize = blockSize,
            Candidates = candidates.ToArray(),
            Exclusion = exclusion,
        };
    }

    public static bool IsEligibleRoad(StructureCell.Line line) =>
        line.Kind is StructureCell.LineKind.Primary
            or StructureCell.LineKind.Secondary
            or StructureCell.LineKind.Tertiary
        && (line.Flags & (StructureCell.LineBridge | StructureCell.LineDisused)) == 0
        && line.Bridge == StructureCell.Bridge.None;

    private static double SpacingForKind(StructureCell.LineKind kind) => kind switch
    {
        StructureCell.LineKind.Primary => 18.0,
        StructureCell.LineKind.Secondary => 19.0,
        _ => 21.0,
    };

    private static AvenueMode SelectAvenueMode(
        StructureCell.LineKind kind, double midE, double midN, double de, double dn, out bool isBocageHedge)
    {
        int gridE = (int)System.Math.Floor(midE / CorridorGridMeters);
        int gridN = (int)System.Math.Floor(midN / CorridorGridMeters);
        double ang = System.Math.Atan2(dn, de);
        if (ang < 0.0) ang += System.Math.PI;
        int angBin = (int)System.Math.Floor(ang / (System.Math.PI / 6.0)) % 6;
        uint h = Hash(gridE, gridN, (angBin << 4) | (int)kind);
        uint roll = h % 100u;

        uint threshold = kind switch
        {
            StructureCell.LineKind.Primary => 55u,
            StructureCell.LineKind.Secondary => 54u,
            _ => 48u,
        };
        if (roll >= threshold)
        {
            isBocageHedge = false;
            return AvenueMode.None;
        }

        uint styleRoll = (h >> 20) % 100u;
        isBocageHedge = kind switch
        {
            StructureCell.LineKind.Primary => false,
            StructureCell.LineKind.Secondary => styleRoll < 38u,
            _ => styleRoll < 72u,
        };

        uint sideRoll = (h >> 8) % 100u;
        uint bothThreshold = kind switch
        {
            StructureCell.LineKind.Primary => 68u,
            StructureCell.LineKind.Secondary => 58u,
            _ => isBocageHedge ? 52u : 36u,
        };
        if (sideRoll < bothThreshold)
        {
            return AvenueMode.Both;
        }

        return ((h >> 16) & 1u) == 0u ? AvenueMode.SinglePositive : AvenueMode.SingleNegative;
    }

    private static bool IsTooCloseToPolyline(
        double east,
        double north,
        List<(double Ax, double Ay, double Bx, double By, double StartAlong, double Length)> segments,
        double minDistSq)
    {
        for (int i = 0; i < segments.Count; i++)
        {
            var s = segments[i];
            if (RoadsideExclusionIndex.DistanceSquaredToSegment(east, north, s.Ax, s.Ay, s.Bx, s.By) < minDistSq)
            {
                return true;
            }
        }

        return false;
    }

    private static uint Hash(int a, int b, int c)
    {
        uint hash = 2166136261u;
        hash = Mix(hash, (uint)a);
        hash = Mix(hash, (uint)b);
        hash = Mix(hash, (uint)c);
        hash ^= hash >> 16;
        hash *= 0x85EBCA6Bu;
        hash ^= hash >> 13;
        return hash;
    }

    private static uint Mix(uint hash, uint value)
    {
        hash ^= value;
        hash *= 16777619u;
        hash ^= hash >> 13;
        return hash;
    }

    private static float HashRange(int a, int b, int c) =>
        (Hash(a, b, c) & 0xFFFFFFu) / 16777216.0f;
}
