using System.Collections.Concurrent;

namespace IronSkies.FlightModel.World;

// The background worker that decodes cells ahead of the aircraft.
public sealed partial class StructureObstacleField
{
    private int _cacheGeneration;

    /// <summary>
    /// Drops all cached obstacle cells and invalidates any in-flight background prewarm work so
    /// subsequent queries re-evaluate the airfield clear-zone predicate and ground elevation
    /// (for example after an online operation rotation updates <see cref="AirfieldCatalog"/>).
    /// Call from the simulation/main thread.
    /// </summary>
    public void InvalidateLoadedCells()
    {
        Interlocked.Increment(ref _cacheGeneration);
        _loaded.Clear();
        _lru.Clear();
        _lruNodes.Clear();
        _queuedOrInFlight.Clear();
        while (_completedPrewarm.TryDequeue(out _))
        {
        }
    }
    /// <summary>
    /// True when a query at or above <paramref name="lowestZ"/> in this square reads no file: every cell that
    /// it could touch is loaded. Ask <see cref="QueuePrewarm"/> for the cells first.
    /// </summary>
    public bool IsPrewarmed(double east, double north, double radius, double lowestZ = double.MinValue)
    {
        DrainPrewarmed();
        for (int y = CellY(north - radius); y <= CellY(north + radius); y++)
        {
            for (int x = CellX(east - radius); x <= CellX(east + radius); x++)
            {
                long key = Key(x, y);
                if (CanReachRoofs(key, lowestZ) && !_loaded.ContainsKey(key))
                {
                    return false;
                }
            }
        }

        return true;
    }

    private void EnsurePrewarmWorker()
    {
        if (_prewarmQueue is not null || _disposed)
        {
            return;
        }

        StartPrewarmWorker();
    }

    // Separate from EnsurePrewarmWorker, which runs for every aircraft on every tick: a lambda that
    // captures a local allocates its closure on entry to the method, before any early return.
    private void StartPrewarmWorker()
    {
        var queue = new BlockingCollection<long>(MaxQueuedPrewarmCells);
        var worker = new Thread(() => PrewarmWorkerLoop(queue))
        {
            IsBackground = true,
            Name = "ObstaclePrewarm",
        };
        _prewarmQueue = queue;
        _prewarmWorker = worker;
        worker.Start();
    }

    private void PrewarmWorkerLoop(BlockingCollection<long> queue)
    {
        try
        {
            foreach (long key in queue.GetConsumingEnumerable())
            {
                if (_disposed)
                {
                    break;
                }

                int gen = Volatile.Read(ref _cacheGeneration);
                DrainLandmarkPrewarmOnWorker();
                try
                {
                    ObstacleIndex built = BuildCell(key);
                    _completedPrewarm.Enqueue((key, built, gen));
                }
                catch
                {
                    _completedPrewarm.Enqueue((key, null, gen));
                }
            }
        }
        catch (ObjectDisposedException)
        {
        }
    }
}
