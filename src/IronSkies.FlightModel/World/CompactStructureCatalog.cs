using System;
using System.Collections.Generic;
using System.Globalization;

namespace IronSkies.FlightModel.World;

/// <summary>
/// Reference-free, flat sorted catalog for world structure cells and blocks (Spec 0010 P7
/// order-preserving multi-region ownership without per-key heap <see cref="List{T}"/> or
/// string allocations).
/// </summary>
public sealed class CompactStructureCatalog
{
    public static readonly CompactStructureCatalog Empty = new(
        Array.Empty<long>(),
        new[] { 0 },
        Array.Empty<EntryRef>(),
        Array.Empty<string>(),
        sharedKeyCount: 0);

    public readonly struct EntryRef
    {
        public readonly int X;
        public readonly int Y;
        public readonly ushort RegionIndex;
        public readonly int CustomFileIndex;

        public EntryRef(int x, int y, ushort regionIndex, int customFileIndex)
        {
            X = x;
            Y = y;
            RegionIndex = regionIndex;
            CustomFileIndex = customFileIndex;
        }
    }

    private readonly long[] _keys;
    private readonly int[] _entryStarts;
    private readonly EntryRef[] _entries;
    private readonly string[] _customFiles;

    private CompactStructureCatalog(
        long[] keys,
        int[] entryStarts,
        EntryRef[] entries,
        string[] customFiles,
        int sharedKeyCount)
    {
        _keys = keys;
        _entryStarts = entryStarts;
        _entries = entries;
        _customFiles = customFiles;
        SharedKeyCount = sharedKeyCount;
    }

    public int KeyCount => _keys.Length;

    public int EntryCount => _entries.Length;

    public int SharedKeyCount { get; }

    public int CustomFileCount => _customFiles.Length;

    public bool ContainsKey(long key) => Array.BinarySearch(_keys, key) >= 0;

    public bool TryGetEntries(long key, out ReadOnlySpan<EntryRef> entries)
    {
        int idx = Array.BinarySearch(_keys, key);
        if (idx < 0)
        {
            entries = default;
            return false;
        }

        int start = _entryStarts[idx];
        int count = _entryStarts[idx + 1] - start;
        entries = _entries.AsSpan(start, count);
        return true;
    }

    public string ResolveRelativePath(in EntryRef entry, bool isBlock)
    {
        if ((uint)entry.CustomFileIndex < (uint)_customFiles.Length)
        {
            return _customFiles[entry.CustomFileIndex];
        }

        string prefix = isBlock ? "blocks/b_" : "cells/c_";
        return string.Create(
            CultureInfo.InvariantCulture,
            $"{prefix}{entry.X}_{entry.Y}.bin");
    }

    public void ForEachSharedKey(Action<long, ReadOnlySpan<EntryRef>> callback)
    {
        if (SharedKeyCount == 0)
        {
            return;
        }

        for (int i = 0; i < _keys.Length; i++)
        {
            int start = _entryStarts[i];
            int count = _entryStarts[i + 1] - start;
            if (count > 1)
            {
                callback(_keys[i], _entries.AsSpan(start, count));
            }
        }
    }

    public sealed class Builder
    {
        private readonly bool _isBlock;
        private readonly List<BuildRecord> _records;
        private readonly List<string> _customFiles = new();
        private readonly Dictionary<string, int> _customFileMap = new(StringComparer.Ordinal);

        private readonly struct BuildRecord : IComparable<BuildRecord>
        {
            public readonly long Key;
            public readonly int Order;
            public readonly EntryRef Entry;

            public BuildRecord(long key, int order, EntryRef entry)
            {
                Key = key;
                Order = order;
                Entry = entry;
            }

            public int CompareTo(BuildRecord other)
            {
                int cmp = Key.CompareTo(other.Key);
                return cmp != 0 ? cmp : Order.CompareTo(other.Order);
            }
        }

        public Builder(bool isBlock, int capacity = 0)
        {
            _isBlock = isBlock;
            _records = capacity > 0 ? new List<BuildRecord>(capacity) : new List<BuildRecord>();
        }

        public void Add(long key, int x, int y, ushort regionIndex, string file)
        {
            int customIndex = -1;
            if (!IsStandardFile(file, _isBlock, x, y))
            {
                if (!_customFileMap.TryGetValue(file, out customIndex))
                {
                    customIndex = _customFiles.Count;
                    _customFiles.Add(file);
                    _customFileMap.Add(file, customIndex);
                }
            }

            int order = _records.Count;
            _records.Add(new BuildRecord(key, order, new EntryRef(x, y, regionIndex, customIndex)));
        }

        public CompactStructureCatalog Build()
        {
            int total = _records.Count;
            if (total == 0)
            {
                return Empty;
            }

            _records.Sort();

            int uniqueKeys = 1;
            long prevKey = _records[0].Key;
            for (int i = 1; i < total; i++)
            {
                long k = _records[i].Key;
                if (k != prevKey)
                {
                    uniqueKeys++;
                    prevKey = k;
                }
            }

            var keys = new long[uniqueKeys];
            var entryStarts = new int[uniqueKeys + 1];
            var entries = new EntryRef[total];

            int keyIdx = 0;
            int sharedCount = 0;
            prevKey = _records[0].Key;
            keys[0] = prevKey;
            entryStarts[0] = 0;
            entries[0] = _records[0].Entry;
            int runLen = 1;

            for (int i = 1; i < total; i++)
            {
                BuildRecord rec = _records[i];
                entries[i] = rec.Entry;
                if (rec.Key == prevKey)
                {
                    runLen++;
                }
                else
                {
                    if (runLen > 1)
                    {
                        sharedCount++;
                    }

                    keyIdx++;
                    keys[keyIdx] = rec.Key;
                    entryStarts[keyIdx] = i;
                    prevKey = rec.Key;
                    runLen = 1;
                }
            }

            if (runLen > 1)
            {
                sharedCount++;
            }

            entryStarts[uniqueKeys] = total;

            return new CompactStructureCatalog(
                keys,
                entryStarts,
                entries,
                _customFiles.Count == 0 ? Array.Empty<string>() : _customFiles.ToArray(),
                sharedCount);
        }

        private static bool IsStandardFile(string? file, bool isBlock, int x, int y)
        {
            if (string.IsNullOrEmpty(file))
            {
                return false;
            }

            string prefix = isBlock ? "blocks/b_" : "cells/c_";
            if (!file.StartsWith(prefix, StringComparison.Ordinal)
                || !file.EndsWith(".bin", StringComparison.Ordinal))
            {
                return false;
            }

            Span<char> buf = stackalloc char[48];
            prefix.AsSpan().CopyTo(buf);
            int pos = prefix.Length;
            if (!x.TryFormat(buf.Slice(pos), out int xLen, provider: CultureInfo.InvariantCulture))
            {
                return false;
            }

            pos += xLen;
            buf[pos++] = '_';
            if (!y.TryFormat(buf.Slice(pos), out int yLen, provider: CultureInfo.InvariantCulture))
            {
                return false;
            }

            pos += yLen;
            ".bin".AsSpan().CopyTo(buf.Slice(pos));
            pos += 4;
            return file.AsSpan().SequenceEqual(buf.Slice(0, pos));
        }
    }
}
