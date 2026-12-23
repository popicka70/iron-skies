using System;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.Threading;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.World;

public sealed partial class StructureObstacleField
{
    private const double LandmarkGridCellMeters = 4000.0;
    private const double LandmarkBoundsMarginMeters = 96.0;

    private sealed class LazyLandmarkEntry
    {
        public required LandmarkDefinition Definition { get; init; }
        public required double MinEast { get; init; }
        public required double MaxEast { get; init; }
        public required double MinNorth { get; init; }
        public required double MaxNorth { get; init; }
        public ObstacleIndex? Index;
        public int PrewarmQueued;
    }

    private readonly LazyLandmarkEntry[] _lazyLandmarks = Array.Empty<LazyLandmarkEntry>();
    private readonly Dictionary<long, int[]> _landmarkGrid = new();
    private readonly object _landmarkBuildLock = new();
    private readonly ConcurrentQueue<int> _landmarkPrewarmQueue = new();

    private void InitializeLazyLandmarks(List<LandmarkDefinition> definitions, out LazyLandmarkEntry[] entries)
    {
        entries = new LazyLandmarkEntry[definitions.Count];
        var cellLists = new Dictionary<long, List<int>>();
        for (int i = 0; i < definitions.Count; i++)
        {
            LandmarkDefinition lm = definitions[i];
            double minE = lm.CentreEast;
            double maxE = lm.CentreEast;
            double minN = lm.CentreNorth;
            double maxN = lm.CentreNorth;
            double[] ring = lm.Ring;
            for (int p = 0; p + 1 < ring.Length; p += 2)
            {
                double e = lm.CentreEast + ring[p];
                double n = lm.CentreNorth + ring[p + 1];
                if (e < minE) minE = e;
                if (e > maxE) maxE = e;
                if (n < minN) minN = n;
                if (n > maxN) maxN = n;
            }

            minE -= LandmarkBoundsMarginMeters;
            maxE += LandmarkBoundsMarginMeters;
            minN -= LandmarkBoundsMarginMeters;
            maxN += LandmarkBoundsMarginMeters;

            entries[i] = new LazyLandmarkEntry
            {
                Definition = lm,
                MinEast = minE,
                MaxEast = maxE,
                MinNorth = minN,
                MaxNorth = maxN,
            };

            int x0 = LandmarkGridCoord(minE);
            int x1 = LandmarkGridCoord(maxE);
            int y0 = LandmarkGridCoord(minN);
            int y1 = LandmarkGridCoord(maxN);
            for (int gy = y0; gy <= y1; gy++)
            {
                for (int gx = x0; gx <= x1; gx++)
                {
                    long gKey = Key(gx, gy);
                    if (!cellLists.TryGetValue(gKey, out List<int>? list))
                    {
                        list = new List<int>(2);
                        cellLists[gKey] = list;
                    }
                    list.Add(i);
                }
            }
        }

        foreach (KeyValuePair<long, List<int>> kv in cellLists)
        {
            _landmarkGrid[kv.Key] = kv.Value.ToArray();
        }
    }

    private static int LandmarkGridCoord(double metres) =>
        (int)System.Math.Floor(metres / LandmarkGridCellMeters);

    private ObstacleIndex GetOrBuildLandmarkIndex(LazyLandmarkEntry entry)
    {
        ObstacleIndex? existing = Volatile.Read(ref entry.Index);
        if (existing is not null)
        {
            return existing;
        }

        lock (_landmarkBuildLock)
        {
            if (entry.Index is not null)
            {
                return entry.Index;
            }

            ObstacleBox[] boxes = LandmarkObstacles.Build(entry.Definition, _ground);
            ObstacleIndex built = boxes.Length == 0
                ? ObstacleIndex.Empty
                : new ObstacleIndex(boxes, 256.0);
            Volatile.Write(ref entry.Index, built);
            return built;
        }
    }

    private double ComputeLandmarkMaxTopZ()
    {
        double maxTop = double.NegativeInfinity;
        for (int i = 0; i < _lazyLandmarks.Length; i++)
        {
            ObstacleIndex index = GetOrBuildLandmarkIndex(_lazyLandmarks[i]);
            if (index.MaxTopZ > maxTop)
            {
                maxTop = index.MaxTopZ;
            }
        }
        return maxTop;
    }

    private void PrewarmLandmarksSync(double east, double north, double radius)
    {
        if (_lazyLandmarks.Length == 0)
        {
            return;
        }

        double minE = east - radius;
        double maxE = east + radius;
        double minN = north - radius;
        double maxN = north + radius;
        int x0 = LandmarkGridCoord(minE);
        int x1 = LandmarkGridCoord(maxE);
        int y0 = LandmarkGridCoord(minN);
        int y1 = LandmarkGridCoord(maxN);
        for (int gy = y0; gy <= y1; gy++)
        {
            for (int gx = x0; gx <= x1; gx++)
            {
                if (!_landmarkGrid.TryGetValue(Key(gx, gy), out int[]? indices))
                {
                    continue;
                }

                for (int i = 0; i < indices.Length; i++)
                {
                    LazyLandmarkEntry entry = _lazyLandmarks[indices[i]];
                    if (Volatile.Read(ref entry.Index) is not null)
                    {
                        continue;
                    }

                    if (entry.MaxEast >= minE && entry.MinEast <= maxE
                        && entry.MaxNorth >= minN && entry.MinNorth <= maxN)
                    {
                        _ = GetOrBuildLandmarkIndex(entry);
                    }
                }
            }
        }
    }

    private void QueueLandmarkPrewarm(double east, double north, double radius)
    {
        if (_lazyLandmarks.Length == 0)
        {
            return;
        }

        double r = radius + LandmarkGridCellMeters;
        double minE = east - r;
        double maxE = east + r;
        double minN = north - r;
        double maxN = north + r;
        int x0 = LandmarkGridCoord(minE);
        int x1 = LandmarkGridCoord(maxE);
        int y0 = LandmarkGridCoord(minN);
        int y1 = LandmarkGridCoord(maxN);
        for (int gy = y0; gy <= y1; gy++)
        {
            for (int gx = x0; gx <= x1; gx++)
            {
                if (!_landmarkGrid.TryGetValue(Key(gx, gy), out int[]? indices))
                {
                    continue;
                }

                for (int i = 0; i < indices.Length; i++)
                {
                    int idx = indices[i];
                    LazyLandmarkEntry entry = _lazyLandmarks[idx];
                    if (Volatile.Read(ref entry.Index) is not null)
                    {
                        continue;
                    }

                    if (entry.MaxEast >= minE && entry.MinEast <= maxE
                        && entry.MaxNorth >= minN && entry.MinNorth <= maxN
                        && Interlocked.CompareExchange(ref entry.PrewarmQueued, 1, 0) == 0)
                    {
                        _landmarkPrewarmQueue.Enqueue(idx);
                    }
                }
            }
        }
    }

    private void DrainLandmarkPrewarmOnWorker()
    {
        while (!_disposed && _landmarkPrewarmQueue.TryDequeue(out int idx))
        {
            if ((uint)idx < (uint)_lazyLandmarks.Length)
            {
                _ = GetOrBuildLandmarkIndex(_lazyLandmarks[idx]);
            }
        }
    }

    private bool LandmarksIntersect(Vec3 point, IBuildingDamageReader? reader)
    {
        if (_landmarkGrid.Count == 0
            || !_landmarkGrid.TryGetValue(
                Key(LandmarkGridCoord(point.X), LandmarkGridCoord(point.Y)), out int[]? indices))
        {
            return false;
        }

        for (int i = 0; i < indices.Length; i++)
        {
            LazyLandmarkEntry entry = _lazyLandmarks[indices[i]];
            if (point.X < entry.MinEast || point.X > entry.MaxEast
                || point.Y < entry.MinNorth || point.Y > entry.MaxNorth)
            {
                continue;
            }

            ObstacleIndex index = GetOrBuildLandmarkIndex(entry);
            bool hit = reader is null
                ? index.Intersects(point)
                : index.Intersects(point.X, point.Y, point.Z, reader);
            if (hit)
            {
                return true;
            }
        }

        return false;
    }

    private bool LandmarksSegmentHits(Vec3 from, Vec3 to, IBuildingDamageReader? reader, out double best)
    {
        best = 0.0;
        if (_landmarkGrid.Count == 0)
        {
            return false;
        }

        double minE = DeterministicMath.Min(from.X, to.X);
        double maxE = DeterministicMath.Max(from.X, to.X);
        double minN = DeterministicMath.Min(from.Y, to.Y);
        double maxN = DeterministicMath.Max(from.Y, to.Y);
        int x0 = LandmarkGridCoord(minE);
        int x1 = LandmarkGridCoord(maxE);
        int y0 = LandmarkGridCoord(minN);
        int y1 = LandmarkGridCoord(maxN);

        bool hit = false;
        for (int gy = y0; gy <= y1; gy++)
        {
            for (int gx = x0; gx <= x1; gx++)
            {
                if (!_landmarkGrid.TryGetValue(Key(gx, gy), out int[]? indices))
                {
                    continue;
                }

                for (int i = 0; i < indices.Length; i++)
                {
                    LazyLandmarkEntry entry = _lazyLandmarks[indices[i]];
                    if (entry.MaxEast < minE || entry.MinEast > maxE
                        || entry.MaxNorth < minN || entry.MinNorth > maxN)
                    {
                        continue;
                    }

                    ObstacleIndex index = GetOrBuildLandmarkIndex(entry);
                    bool candHit = reader is null
                        ? index.SegmentHits(from, to, out double candidate)
                        : index.SegmentHits(from, to, reader, out candidate);
                    if (candHit && (!hit || candidate < best))
                    {
                        best = candidate;
                        hit = true;
                    }
                }
            }
        }

        return hit;
    }

    private bool LandmarksSegmentHitsBox(
        Vec3 from, Vec3 to, IBuildingDamageReader? reader, out double best, out ObstacleBox bestBox)
    {
        best = 0.0;
        bestBox = default;
        if (_landmarkGrid.Count == 0)
        {
            return false;
        }

        double minE = DeterministicMath.Min(from.X, to.X);
        double maxE = DeterministicMath.Max(from.X, to.X);
        double minN = DeterministicMath.Min(from.Y, to.Y);
        double maxN = DeterministicMath.Max(from.Y, to.Y);
        int x0 = LandmarkGridCoord(minE);
        int x1 = LandmarkGridCoord(maxE);
        int y0 = LandmarkGridCoord(minN);
        int y1 = LandmarkGridCoord(maxN);

        bool hit = false;
        for (int gy = y0; gy <= y1; gy++)
        {
            for (int gx = x0; gx <= x1; gx++)
            {
                if (!_landmarkGrid.TryGetValue(Key(gx, gy), out int[]? indices))
                {
                    continue;
                }

                for (int i = 0; i < indices.Length; i++)
                {
                    LazyLandmarkEntry entry = _lazyLandmarks[indices[i]];
                    if (entry.MaxEast < minE || entry.MinEast > maxE
                        || entry.MaxNorth < minN || entry.MinNorth > maxN)
                    {
                        continue;
                    }

                    ObstacleIndex index = GetOrBuildLandmarkIndex(entry);
                    if (index.SegmentHitsBox(from, to, reader, out double candidate, out ObstacleBox box)
                        && (!hit || candidate < best))
                    {
                        best = candidate;
                        bestBox = box;
                        hit = true;
                    }
                }
            }
        }

        return hit;
    }

    private int LandmarksQueryRadius(
        Vec3 centre,
        double maxRadius,
        double horizontalScale,
        Span<ObstacleRadiusHit> results,
        IBuildingDamageReader? reader)
    {
        if (_landmarkGrid.Count == 0 || results.Length == 0)
        {
            return 0;
        }

        double searchRadius = horizontalScale > 1.0 ? maxRadius * horizontalScale : maxRadius;
        double minE = centre.X - searchRadius;
        double maxE = centre.X + searchRadius;
        double minN = centre.Y - searchRadius;
        double maxN = centre.Y + searchRadius;
        int x0 = LandmarkGridCoord(minE);
        int x1 = LandmarkGridCoord(maxE);
        int y0 = LandmarkGridCoord(minN);
        int y1 = LandmarkGridCoord(maxN);

        int written = 0;
        Span<int> visited = stackalloc int[32];
        int visitedCount = 0;

        for (int gy = y0; gy <= y1; gy++)
        {
            for (int gx = x0; gx <= x1; gx++)
            {
                if (!_landmarkGrid.TryGetValue(Key(gx, gy), out int[]? indices))
                {
                    continue;
                }

                for (int i = 0; i < indices.Length; i++)
                {
                    int idx = indices[i];
                    bool alreadyVisited = false;
                    for (int v = 0; v < visitedCount; v++)
                    {
                        if (visited[v] == idx)
                        {
                            alreadyVisited = true;
                            break;
                        }
                    }
                    if (alreadyVisited)
                    {
                        continue;
                    }

                    LazyLandmarkEntry entry = _lazyLandmarks[idx];
                    if (entry.MaxEast < minE || entry.MinEast > maxE
                        || entry.MaxNorth < minN || entry.MinNorth > maxN)
                    {
                        continue;
                    }

                    if (visitedCount < visited.Length)
                    {
                        visited[visitedCount++] = idx;
                    }

                    ObstacleIndex index = GetOrBuildLandmarkIndex(entry);
                    written += index.QueryRadius(centre, maxRadius, horizontalScale, results[written..], reader);
                    if (written >= results.Length)
                    {
                        return written;
                    }
                }
            }
        }

        return written;
    }
}
