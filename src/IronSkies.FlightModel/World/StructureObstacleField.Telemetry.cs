using System.Diagnostics;

namespace IronSkies.FlightModel.World;

public sealed partial class StructureObstacleField
{
    private long _syncCellLoads;
    private long _syncCellLoadTicks;

    /// <summary>Total synchronous obstacle-cell decodes executed on cache misses.</summary>
    public long SyncCellLoadCount => _syncCellLoads;

    /// <summary>Cumulative wall-clock milliseconds spent inside synchronous cell decodes.</summary>
    public double SyncCellLoadTotalMs => _syncCellLoadTicks * 1000.0 / Stopwatch.Frequency;

    private ObstacleIndex BuildAndRecordSyncCell(long key)
    {
        long start = Stopwatch.GetTimestamp();
        ObstacleIndex built = BuildCell(key);
        Remember(key, built);
        _syncCellLoadTicks += Stopwatch.GetTimestamp() - start;
        _syncCellLoads++;
        return built;
    }
}
