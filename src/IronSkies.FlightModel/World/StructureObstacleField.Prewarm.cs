using System.Collections.Concurrent;

namespace IronSkies.FlightModel.World;

// The background worker that decodes cells ahead of the aircraft.
public sealed partial class StructureObstacleField
{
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

                DrainLandmarkPrewarmOnWorker();
                try
                {
                    ObstacleIndex built = BuildCell(key);
                    _completedPrewarm.Enqueue((key, built));
                }
                catch
                {
                    _completedPrewarm.Enqueue((key, null));
                }
            }
        }
        catch (ObjectDisposedException)
        {
        }
    }
}
