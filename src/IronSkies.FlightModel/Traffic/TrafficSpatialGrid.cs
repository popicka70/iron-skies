using System;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Traffic;

/// <summary>
/// Zero-allocation 50 km spatial cell grid mapping traffic actor slot indices to cells via
/// preallocated intrusive linked lists (<c>head</c>/<c>next</c>/<c>prev</c>). Uses a 128×128
/// toroidal cell table (6,400 km wrap period, 64 KB) so queries within any continental region
/// examine only overlapping cells in O(k) with zero hash collisions and zero per-tick allocations.
/// </summary>
public sealed class TrafficSpatialGrid
{
    public const double DefaultCellSizeMeters = 50_000.0;
    public const int GridDimension = 128;
    public const int GridMask = GridDimension - 1;
    public const int BucketCount = GridDimension * GridDimension;

    private readonly double _cellSizeMeters;
    private readonly double _invCellSizeMeters;
    private readonly int _capacity;

    private readonly int[] _head;
    private readonly int[] _next;
    private readonly int[] _prev;
    private readonly int[] _slotBucket;
    private readonly double[] _slotEast;
    private readonly double[] _slotNorth;
    private int _count;

    public TrafficSpatialGrid(int capacity, double cellSizeMeters = DefaultCellSizeMeters)
    {
        if (capacity < 1)
        {
            throw new ArgumentOutOfRangeException(nameof(capacity), "Capacity must be at least 1.");
        }

        if (!double.IsFinite(cellSizeMeters) || cellSizeMeters <= 0.0)
        {
            throw new ArgumentOutOfRangeException(nameof(cellSizeMeters), "Cell size must be positive and finite.");
        }

        _capacity = capacity;
        _cellSizeMeters = cellSizeMeters;
        _invCellSizeMeters = 1.0 / cellSizeMeters;

        _head = new int[BucketCount];
        _next = new int[capacity];
        _prev = new int[capacity];
        _slotBucket = new int[capacity];
        _slotEast = new double[capacity];
        _slotNorth = new double[capacity];

        Clear();
    }

    public int Capacity => _capacity;
    public double CellSizeMeters => _cellSizeMeters;
    public int Count => _count;

    /// <summary>Resets every bucket and slot link in place with zero allocations.</summary>
    public void Clear()
    {
        Array.Fill(_head, -1);
        Array.Fill(_next, -1);
        Array.Fill(_prev, -1);
        Array.Fill(_slotBucket, -1);
        Array.Clear(_slotEast);
        Array.Clear(_slotNorth);
        _count = 0;
    }

    /// <summary>Returns true if <paramref name="slot"/> is currently indexed in the grid.</summary>
    public bool Contains(int slot) =>
        (uint)slot < (uint)_capacity && _slotBucket[slot] >= 0;

    /// <summary>Computes deterministic integer cell coordinates for a local ENU position.</summary>
    public void GetCellCoords(double eastM, double northM, out int cellX, out int cellY)
    {
        cellX = (int)DeterministicMath.Floor(eastM * _invCellSizeMeters);
        cellY = (int)DeterministicMath.Floor(northM * _invCellSizeMeters);
    }

    /// <summary>
    /// Inserts or updates <paramref name="slot"/> at (<paramref name="eastM"/>, <paramref name="northM"/>).
    /// Returns true if the slot was newly inserted or moved to a different cell, false if it stayed in
    /// the same cell (or inputs were non-finite). Strictly O(1) and 0 B allocated.
    /// </summary>
    public bool UpdateCell(int slot, double eastM, double northM)
    {
        ValidateSlot(slot);
        if (!double.IsFinite(eastM) || !double.IsFinite(northM))
        {
            return false;
        }

        _slotEast[slot] = eastM;
        _slotNorth[slot] = northM;

        long cx = (long)DeterministicMath.Floor(eastM * _invCellSizeMeters);
        long cy = (long)DeterministicMath.Floor(northM * _invCellSizeMeters);
        int newBucket = BucketIndex(cx, cy);
        int oldBucket = _slotBucket[slot];

        if (oldBucket == newBucket)
        {
            return false;
        }

        if (oldBucket >= 0)
        {
            UnlinkSlot(slot, oldBucket);
        }
        else
        {
            _count++;
        }

        LinkSlot(slot, newBucket);
        return true;
    }

    /// <summary>
    /// Removes <paramref name="slot"/> from its current cell in strictly O(1) time and 0 B allocated.
    /// Returns true if the slot was present.
    /// </summary>
    public bool Remove(int slot)
    {
        ValidateSlot(slot);
        int oldBucket = _slotBucket[slot];
        if (oldBucket < 0)
        {
            return false;
        }

        UnlinkSlot(slot, oldBucket);
        _slotBucket[slot] = -1;
        _count--;
        return true;
    }

    /// <summary>
    /// Writes all slot indices within <paramref name="radiusM"/> metres of
    /// (<paramref name="eastM"/>, <paramref name="northM"/>) into <paramref name="outSlots"/>.
    /// Strictly 0 B allocated and O(k) in the number of actors inside overlapping cells.
    /// </summary>
    public int QueryRadius(double eastM, double northM, double radiusM, Span<int> outSlots)
    {
        if (outSlots.IsEmpty
            || _count == 0
            || !double.IsFinite(eastM)
            || !double.IsFinite(northM)
            || !double.IsFinite(radiusM)
            || radiusM < 0.0)
        {
            return 0;
        }

        double rSq = radiusM * radiusM;
        int written = 0;
        int limit = outSlots.Length;

        if (radiusM >= GridDimension * _cellSizeMeters * 0.5)
        {
            for (int b = 0; b < BucketCount; b++)
            {
                int slot = _head[b];
                while (slot >= 0)
                {
                    double dx = _slotEast[slot] - eastM;
                    double dy = _slotNorth[slot] - northM;
                    if (dx * dx + dy * dy <= rSq)
                    {
                        outSlots[written++] = slot;
                        if (written >= limit)
                        {
                            return written;
                        }
                    }

                    slot = _next[slot];
                }
            }

            return written;
        }

        double padR = radiusM + 1.0;
        long minCx = (long)DeterministicMath.Floor((eastM - padR) * _invCellSizeMeters);
        long maxCx = (long)DeterministicMath.Floor((eastM + padR) * _invCellSizeMeters);
        long minCy = (long)DeterministicMath.Floor((northM - padR) * _invCellSizeMeters);
        long maxCy = (long)DeterministicMath.Floor((northM + padR) * _invCellSizeMeters);

        for (long cy = minCy; cy <= maxCy; cy++)
        {
            int rowBase = (int)(cy & GridMask) << 7;
            for (long cx = minCx; cx <= maxCx; cx++)
            {
                int bucket = rowBase | (int)(cx & GridMask);
                int slot = _head[bucket];
                while (slot >= 0)
                {
                    double dx = _slotEast[slot] - eastM;
                    double dy = _slotNorth[slot] - northM;
                    if (dx * dx + dy * dy <= rSq)
                    {
                        outSlots[written++] = slot;
                        if (written >= limit)
                        {
                            return written;
                        }
                    }

                    slot = _next[slot];
                }
            }
        }

        return written;
    }

    /// <summary>
    /// Writes every slot index currently stored in the bucket for (<paramref name="cellX"/>, <paramref name="cellY"/>).
    /// Zero allocations.
    /// </summary>
    public int QueryCell(int cellX, int cellY, Span<int> outSlots)
    {
        if (outSlots.IsEmpty || _count == 0)
        {
            return 0;
        }

        int bucket = BucketIndex(cellX, cellY);
        int written = 0;
        int limit = outSlots.Length;
        int slot = _head[bucket];
        while (slot >= 0 && written < limit)
        {
            outSlots[written++] = slot;
            slot = _next[slot];
        }

        return written;
    }

    private static int BucketIndex(long cx, long cy) =>
        ((int)(cy & GridMask) << 7) | (int)(cx & GridMask);

    private void LinkSlot(int slot, int bucket)
    {
        int oldHead = _head[bucket];
        _prev[slot] = -1;
        _next[slot] = oldHead;
        if (oldHead >= 0)
        {
            _prev[oldHead] = slot;
        }

        _head[bucket] = slot;
        _slotBucket[slot] = bucket;
    }

    private void UnlinkSlot(int slot, int bucket)
    {
        int prev = _prev[slot];
        int next = _next[slot];
        if (prev >= 0)
        {
            _next[prev] = next;
        }
        else
        {
            _head[bucket] = next;
        }

        if (next >= 0)
        {
            _prev[next] = prev;
        }

        _prev[slot] = -1;
        _next[slot] = -1;
    }

    private void ValidateSlot(int slot)
    {
        if ((uint)slot >= (uint)_capacity)
        {
            throw new ArgumentOutOfRangeException(nameof(slot), $"Slot {slot} is outside [0, {_capacity}).");
        }
    }
}
