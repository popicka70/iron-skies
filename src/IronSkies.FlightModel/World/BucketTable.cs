using System;
using System.Collections.Generic;

namespace IronSkies.FlightModel.World;

/// <summary>
/// Items sorted into the buckets of a square grid, in three flat arrays. One list per bucket cost thousands
/// of small objects for each tile, and every garbage collection in flight had to walk through them.
/// </summary>
public readonly struct BucketTable<T>
    where T : struct
{
    private readonly int[] _start; // of each bucket in _members, and the end of the last one
    private readonly int[] _members;

    private BucketTable(T[] items, int[] start, int[] members)
    {
        Items = items;
        _start = start;
        _members = members;
    }

    public T[] Items { get; }

    /// <summary>
    /// Indexes into <see cref="Items"/>, in the order in which they were added. Empty for a negative bucket.
    /// </summary>
    public ReadOnlySpan<int> ItemsIn(int bucket) =>
        bucket < 0 || _members.Length == 0
            ? default
            : _members.AsSpan(_start[bucket].._start[bucket + 1]);

    public sealed class Builder
    {
        [ThreadStatic]
        private static Builder?[]? t_builders;

        private readonly List<T> _items = [];
        private readonly List<(int X0, int X1, int Y0, int Y1)> _ranges = [];

        /// <summary>
        /// An empty builder that keeps its memory for the next tile. Tables of the same type that are filled
        /// at the same time need different slots.
        /// </summary>
        public static Builder ForThisThread(int slot)
        {
            Builder builder = (t_builders ??= new Builder?[2])[slot] ??= new Builder();
            builder._items.Clear();
            builder._ranges.Clear();
            return builder;
        }

        /// <summary>Adds an item to all buckets from column x0 to x1 and row y0 to y1.</summary>
        public void Add(in T item, int x0, int x1, int y0, int y1)
        {
            _items.Add(item);
            _ranges.Add((x0, x1, y0, y1));
        }

        public BucketTable<T> Build(int columns)
        {
            if (_items.Count == 0)
            {
                return new BucketTable<T>([], [], []);
            }

            // Count one place further on, so that filling a bucket moves its start to where it belongs.
            var start = new int[columns * columns + 2];
            foreach ((int x0, int x1, int y0, int y1) in _ranges)
            {
                for (int y = y0; y <= y1; y++)
                {
                    for (int x = x0; x <= x1; x++)
                    {
                        start[y * columns + x + 2]++;
                    }
                }
            }

            for (int i = 2; i < start.Length; i++)
            {
                start[i] += start[i - 1];
            }

            var members = new int[start[^1]];
            for (int item = 0; item < _ranges.Count; item++)
            {
                (int x0, int x1, int y0, int y1) = _ranges[item];
                for (int y = y0; y <= y1; y++)
                {
                    for (int x = x0; x <= x1; x++)
                    {
                        members[start[y * columns + x + 1]++] = item;
                    }
                }
            }

            return new BucketTable<T>(_items.ToArray(), start, members);
        }
    }
}
