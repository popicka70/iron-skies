using System;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.IO.Compression;
using System.Runtime.InteropServices;
using System.Text.Json;
using System.Threading;
using System.Threading.Tasks;
using Godot;
using IronSkies.FlightModel.World;
using FileAccess = Godot.FileAccess;

namespace IronSkies.Game.World;

/// <summary>One 713² tile from a streamed height-tile catalog.</summary>
public sealed class HeightTileEntry
{
    public int X { get; set; }
    public int Y { get; set; }
    public string File { get; set; } = "";
    public bool Compressed { get; set; }
    public int MinHeight { get; set; }
    public int MaxHeight { get; set; }
}

/// <summary>Catalog written by tools/build_height_tiles.py.</summary>
public sealed class HeightTileCatalog
{
    public string Id { get; set; } = "";
    public string Name { get; set; } = "";
    public string Crs { get; set; } = "";
    public TerrainOrigin Origin { get; set; } = new();
    public double Spacing { get; set; }
    public double HalfExtent { get; set; }
    public int TileSize { get; set; }
    public int TileStride { get; set; }
    public int TilesPerAxis { get; set; }
    public double TileExtentMeters { get; set; }
    public int[] HeightRangeMeters { get; set; } = Array.Empty<int>();
    public HeightTileEntry[] Tiles { get; set; } = Array.Empty<HeightTileEntry>();
}

public readonly record struct DetailTileChange(int X, int Y, bool Loaded);

/// <summary>
/// Streams Copernicus height tiles (90 m GLO-90 or 30 m GLO-30) over a base terrain
/// source. The
/// client keeps a 3×3 ring around the focus (at most nine 713² int16 tiles,
/// ≈0.97 MB each) and fades the outer ring back to the base, so the 90 m/base
/// seam stays far outside the 10 km near mesh.
///
/// Tile priority is below the streamed 50 m mountain patches
/// (<see cref="MountainPatchManager"/> wraps this source) and above the 250 m /
/// 500 m / 2 km continental layers. The 40 km Normandy and 400 km France layers
/// are finer than the streamed tiles and keep winning where they cover the point,
/// which keeps
/// the airfield and its 25 m ground.
///
/// In <c>full</c> mode (authoritative multiplayer server) a queried tile is
/// loaded lazily into a bounded 128-tile LRU, so ground queries match the client's
/// centre-tile sample without unbounded growth as players spread out.
///
/// On the client, height and ortho work runs on one background thread; finished
/// tiles are handed to the main thread by <see cref="SetFocus"/>. The last ortho
/// texture stays bound until its replacement is decoded, so a 64 km transition
/// never blocks the frame that crosses the boundary.
/// </summary>
public sealed partial class TiledDetailTerrain : ITerrainSource, IronSkies.FlightModel.Aircraft.IGroundSurfaceBounds, IDisposable
{
    public const int MaxResidentTiles = 9;
    public const int MaxResidentTilesFull = 128;

    /// <summary>
    /// Start reading the tiles that the next focus ring will need while still this
    /// close to a tile boundary, so crossing it is a no-op for the loader.
    /// </summary>
    public const double PreloadMarginMeters = DetailPreloadPolicy.DefaultPreloadMarginMeters;

    private const int MaxPreloadTiles = DetailPreloadPolicy.DefaultMaxRetainedPreloadTiles;
    private const double MinOrthoRingSpacingMeters = 60.0;

    private static readonly JsonSerializerOptions Options = new()
    {
        PropertyNameCaseInsensitive = true,
    };

    private sealed class Tile
    {
        public required short[] Samples { get; init; }
        public required HeightTileEntry Entry { get; init; }
        public long LastUsed { get; set; }
    }

    private abstract class WorkItem
    {
    }

    private sealed class HeightWork : WorkItem
    {
        public required HeightTileEntry Entry { get; init; }
        public long QueuedTimestamp { get; init; }
    }

    private sealed class OrthoWork : WorkItem
    {
        public required int TileX { get; init; }
        public required int TileY { get; init; }
        public required long Version { get; init; }
        public long QueuedTimestamp { get; init; }
    }

    private sealed class HeightResult
    {
        public required HeightTileEntry Entry { get; init; }
        public short[]? Samples { get; init; }
        public string? Error { get; init; }
        public long QueuedTimestamp { get; init; }
    }

    private sealed class OrthoResult
    {
        public required int TileX { get; init; }
        public required int TileY { get; init; }
        public required long Version { get; init; }
        public Texture2D? Texture { get; init; }
        public string? Error { get; init; }
        public int TargetSize { get; init; }
        public int Size { get; init; }
        public int Coverage { get; init; }
        public int CoarseCoverage { get; init; }
        public long ImageBytes { get; init; }
        public double PrepareMilliseconds { get; init; }
        public long QueuedTimestamp { get; init; }
    }

    private readonly ITerrainSource _base;
    private readonly string _directory;
    private readonly HeightTileCatalog _catalog;
    private readonly Dictionary<int, HeightTileEntry> _catalogByKey = new();
    private readonly Dictionary<int, Tile> _tiles = new();
    private readonly HashSet<int> _failed = new();
    private readonly List<int> _desired = new(MaxResidentTiles);
    private readonly HashSet<int> _desiredSet = new();
    private readonly HashSet<int> _preload = new();
    private readonly HashSet<int> _pendingHeight = new();
    private readonly List<int> _unload = new();
    private readonly List<DetailTileChange> _changes = new();
    private readonly TerrainLayer[] _finestBaseLayers;
    private readonly double _strideMeters;
    private readonly bool _full;

    private readonly BlockingCollection<WorkItem> _work = new();
    private readonly ConcurrentQueue<HeightResult> _heightResults = new();
    private readonly ConcurrentQueue<OrthoResult> _orthoResults = new();
    private readonly ConcurrentBag<short[]> _samplePool = new();
    private readonly ReaderWriterLockSlim _fullLock = new();
    private const int MaxPooledSampleArrays = 12;
    private readonly Thread? _worker;
    private volatile bool _stopping;
    private long _workerFocusPacked = -1L;

    private double _focusEast;
    private double _focusNorth;
    private double _lastFocusEast;
    private double _lastFocusNorth;
    private double _motionEast;
    private double _motionNorth;
    private bool _hasFocusHistory;
    private bool _hasMotion;
    private int _focusTileX = -1;
    private int _focusTileY = -1;
    private int _orthoRequestedX = -1;
    private int _orthoRequestedY = -1;
    private int _orthoAppliedX = -1;
    private int _orthoAppliedY = -1;
    private long _orthoVersion;
    private long _clock;

    public TiledDetailTerrain(
        ITerrainSource baseTerrain, string directory, bool full = false)
        : this(baseTerrain, directory, full, MaxResidentTilesFull)
    {
    }

    internal TiledDetailTerrain(ITerrainSource baseTerrain, string directory, bool full, int capacity)
    {
        _base = baseTerrain;
        _directory = directory.TrimEnd('/');
        _full = full;
        _fullCapacity = capacity;

        string catalogPath = $"{_directory}/catalog.json";
        string catalogText = FileAccess.GetFileAsString(catalogPath);
        if (string.IsNullOrEmpty(catalogText))
        {
            throw new InvalidOperationException(
                $"Missing height-tile catalog: {catalogPath}");
        }

        _catalog = JsonSerializer.Deserialize<HeightTileCatalog>(catalogText, Options)
            ?? throw new InvalidOperationException(
                $"Invalid height-tile catalog: {catalogPath}");
        if (_catalog.TileSize <= 0 || _catalog.TileStride <= 0
            || _catalog.TilesPerAxis <= 0 || _catalog.Spacing <= 0.0)
        {
            throw new InvalidOperationException(
                $"Height-tile catalog has invalid geometry: {catalogPath}");
        }

        foreach (HeightTileEntry entry in _catalog.Tiles)
        {
            if (entry.X < 0 || entry.X >= _catalog.TilesPerAxis
                || entry.Y < 0 || entry.Y >= _catalog.TilesPerAxis)
            {
                continue;
            }

            _catalogByKey[Key(entry.X, entry.Y)] = entry;
        }

        _strideMeters = _catalog.TileStride * _catalog.Spacing;

        // Keep layers that are already finer than the 90 m tiles. CompositeTerrain
        // folds the 50 m France and 25 m Normandy insets into the base, and they
        // should not be replaced by the coarser tile data (especially at the airfield).
        var finest = new List<TerrainLayer>();
        foreach (TerrainLayer layer in baseTerrain.Layers)
        {
            if (layer.Map.Spacing < _catalog.Spacing - 1e-6)
            {
                finest.Add(layer);
            }
        }

        _finestBaseLayers = finest.ToArray();

        if (!_full)
        {
            _worker = new Thread(WorkerLoop)
            {
                IsBackground = true,
                Name = $"Terrain tile I/O ({_catalog.Id})",
            };
            _worker.Start();
        }

        GD.Print($"{_catalog.Spacing:0} m detail: {_catalog.Id}, "
                 + $"{_catalogByKey.Count} land tiles, "
                 + $"{_catalog.TileSize}² @ {_catalog.Spacing:0} m, "
                 + (_full
                     ? $"full mode (max {_fullCapacity} cached tiles)"
                     : $"max {MaxResidentTiles} resident, streamed 3×3, "
                       + "async decode"));
    }

    public int ChangesCount => _changes.Count;

    /// <summary>Changes produced by the most recent <see cref="SetFocus"/> call.</summary>
    public IReadOnlyList<DetailTileChange> Changes => _changes;

    /// <summary>True when the last <see cref="SetFocus"/> moved into another tile.</summary>
    public bool FocusTileChanged { get; private set; }

    public int FocusTileX => _focusTileX;
    public int FocusTileY => _focusTileY;
    public double FocusEast => _focusEast;
    public double FocusNorth => _focusNorth;
    public int ResidentTileCount => _tiles.Count;
    public int PendingTileCount => _pendingHeight.Count;
    public bool HasPendingOrtho => _orthoRequestedX != _orthoAppliedX || _orthoRequestedY != _orthoAppliedY;
    public double ResidentMegabytes =>
        _tiles.Count * (double)(_catalog.TileSize * _catalog.TileSize * sizeof(short))
        / (1024.0 * 1024.0);
    public bool IsFullMode => _full;
    public Texture2D? DetailOrthoTexture { get; private set; }
    public Vector4 DetailOrthoRect { get; private set; }
    public int DetailOrthoCoverage { get; private set; }
    public int DetailOrthoCoarseCoverage { get; private set; }
    public bool DetailOrthoChanged { get; private set; }
    public int LandTileCount => _catalogByKey.Count;
    public HeightTileCatalog Catalog => _catalog;

    public TerrainMeta Meta => _base.Meta;
    public int Width => _base.Width;
    public int Height => _base.Height;
    public double Spacing => _base.Spacing;
    public double HalfExtent => _base.HalfExtent;
    public IReadOnlyList<TerrainLayer> Layers => _base.Layers;
    private readonly int _fullCapacity;

    // Unlike the render ring, this feather depends only on catalog coverage.
    internal (double Height, double Weight) SampleGlobeInset(double east, double north)
    {
        double border = _catalog.HalfExtent - Math.Max(Math.Abs(east), Math.Abs(north));
        if (border <= 0)
            return default;
        int x = TileIndexEast(east), y = TileIndexNorth(north);
        int key = Key(x, y);
        if (!_catalogByKey.TryGetValue(key, out var entry))
            return default;
        const double feather = 3_000;
        double localX = east + _catalog.HalfExtent - x * _strideMeters;
        double localY = _catalog.HalfExtent - north - y * _strideMeters;
        int minX = localX < feather ? -1 : 0, maxX = _strideMeters - localX < feather ? 1 : 0;
        int minY = localY < feather ? -1 : 0, maxY = _strideMeters - localY < feather ? 1 : 0;
        double distance = border;
        for (int dy = minY; dy <= maxY; dy++)
        for (int dx = minX; dx <= maxX; dx++)
        {
            if (x + dx >= 0 && x + dx < _catalog.TilesPerAxis &&
                _catalogByKey.ContainsKey(Key(x + dx, y + dy)))
                continue;
            double a = dx < 0 ? localX : dx > 0 ? _strideMeters - localX : 0;
            double b = dy < 0 ? localY : dy > 0 ? _strideMeters - localY : 0;
            distance = Math.Min(distance, Math.Sqrt(a * a + b * b));
        }
        double t = Math.Clamp(distance / feather, 0, 1);
        if (t <= 0)
            return default;
        bool found = false;
        double sampledHeight = 0.0;
        _fullLock.EnterReadLock();
        try
        {
            if (_tiles.TryGetValue(key, out Tile? tile))
            {
                long now = Volatile.Read(ref _clock);
                if (tile.LastUsed != now) tile.LastUsed = now;
                sampledHeight = SampleTile(tile, x, y, east, north);
                found = true;
            }
        }
        finally
        {
            _fullLock.ExitReadLock();
        }

        if (!found)
        {
            short[] samples = ReadTileSamples(entry);
            _fullLock.EnterWriteLock();
            try
            {
                if (!_tiles.TryGetValue(key, out Tile? tile))
                {
                    tile = new Tile { Samples = samples, Entry = entry, LastUsed = Interlocked.Increment(ref _clock) };
                    _tiles.Add(key, tile);
                    EvictFull();
                }
                else
                {
                    ReturnSamples(samples);
                }

                sampledHeight = SampleTile(tile, x, y, east, north);
            }
            finally
            {
                _fullLock.ExitWriteLock();
            }
        }
        return (sampledHeight, t * t * (3 - 2 * t));
    }

    internal bool HasUncachedGlobeInsetTiles(double east, double north, double radiusMeters, int maxTiles)
    {
        if (!_full || _stopping || maxTiles <= 0 || _fullCapacity <= 0)
            return false;

        var candidates = GetGlobeInsetCandidates(east, north, radiusMeters, maxTiles);
        if (candidates.Count == 0)
            return false;

        _fullLock.EnterReadLock();
        try
        {
            for (int i = 0; i < candidates.Count; i++)
            {
                int key = candidates[i].Key;
                if (!_tiles.ContainsKey(key) && !_failed.Contains(key))
                    return true;
            }
            return false;
        }
        finally
        {
            _fullLock.ExitReadLock();
        }
    }

    internal void PrefetchGlobeInset(
        double east, double north, double radiusMeters, int maxTiles, CancellationToken stop)
    {
        if (!_full || _stopping || stop.IsCancellationRequested || maxTiles <= 0 || _fullCapacity <= 0)
            return;

        var candidates = GetGlobeInsetCandidates(east, north, radiusMeters, maxTiles);
        if (candidates.Count == 0)
            return;

        var toLoad = new List<(int Key, HeightTileEntry Entry)>(candidates.Count);
        _fullLock.EnterReadLock();
        try
        {
            for (int i = 0; i < candidates.Count; i++)
            {
                (int key, HeightTileEntry entry, _) = candidates[i];
                if (_tiles.TryGetValue(key, out Tile? existing))
                {
                    existing.LastUsed = Interlocked.Increment(ref _clock);
                }
                else if (!_failed.Contains(key))
                {
                    toLoad.Add((key, entry));
                }
            }
        }
        finally
        {
            _fullLock.ExitReadLock();
        }

        for (int i = 0; i < toLoad.Count; i++)
        {
            if (_stopping || stop.IsCancellationRequested)
                return;

            (int key, HeightTileEntry entry) = toLoad[i];
            short[] samples;
            try
            {
                samples = ReadTileSamples(entry);
            }
            catch (Exception error) when (error is IOException or InvalidDataException or UnauthorizedAccessException or InvalidOperationException)
            {
                _fullLock.EnterWriteLock();
                try
                {
                    _failed.Add(key);
                }
                finally
                {
                    _fullLock.ExitWriteLock();
                }
                continue;
            }

            if (_stopping || stop.IsCancellationRequested)
                return;

            _fullLock.EnterWriteLock();
            try
            {
                if (!_tiles.ContainsKey(key))
                {
                    _tiles.Add(key, new Tile
                    {
                        Samples = samples,
                        Entry = entry,
                        LastUsed = Interlocked.Increment(ref _clock),
                    });
                    EvictFull();
                }
            }
            finally
            {
                _fullLock.ExitWriteLock();
            }
        }
    }

    private List<(int Key, HeightTileEntry Entry, double DistSq)> GetGlobeInsetCandidates(
        double east, double north, double radiusMeters, int maxTiles)
    {
        var result = new List<(int Key, HeightTileEntry Entry, double DistSq)>(9);
        if (!double.IsFinite(east) || !double.IsFinite(north)
            || !double.IsFinite(radiusMeters) || radiusMeters < 0.0
            || Math.Abs(east) >= _catalog.HalfExtent + radiusMeters
            || Math.Abs(north) >= _catalog.HalfExtent + radiusMeters)
        {
            return result;
        }

        int cap = Math.Min(maxTiles, _fullCapacity);
        if (cap <= 0)
            return result;

        int minX = TileIndexEast(east - radiusMeters);
        int maxX = TileIndexEast(east + radiusMeters);
        int minY = TileIndexNorth(north + radiusMeters);
        int maxY = TileIndexNorth(north - radiusMeters);
        double maxDistSq = radiusMeters * radiusMeters;

        for (int ty = minY; ty <= maxY; ty++)
        {
            double tileNorth = _catalog.HalfExtent - ty * _strideMeters;
            double tileSouth = tileNorth - _strideMeters;
            double dy = north < tileSouth ? tileSouth - north
                : north > tileNorth ? north - tileNorth
                : 0.0;

            for (int tx = minX; tx <= maxX; tx++)
            {
                int key = Key(tx, ty);
                if (!_catalogByKey.TryGetValue(key, out HeightTileEntry? entry))
                    continue;

                double tileWest = -_catalog.HalfExtent + tx * _strideMeters;
                double tileEast = tileWest + _strideMeters;
                double dx = east < tileWest ? tileWest - east
                    : east > tileEast ? east - tileEast
                    : 0.0;
                double distSq = dx * dx + dy * dy;
                if (distSq <= maxDistSq)
                    result.Add((key, entry, distSq));
            }
        }

        if (result.Count > 1)
        {
            result.Sort(static (a, b) =>
            {
                int cmp = a.DistSq.CompareTo(b.DistSq);
                return cmp != 0 ? cmp : a.Key.CompareTo(b.Key);
            });
        }

        if (result.Count > cap)
            result.RemoveRange(cap, result.Count - cap);

        return result;
    }

    public double HeightAt(double eastMeters, double northMeters)
    {
        if (HasFinerBaseCover(eastMeters, northMeters))
        {
            return _base.HeightAt(eastMeters, northMeters);
        }

        int tileX = TileIndexEast(eastMeters);
        int tileY = TileIndexNorth(northMeters);
        double weight;
        int key = Key(tileX, tileY);
        bool sampled = false;
        double tileHeight = 0.0;
        if (_full)
        {
            weight = 1.0;
            bool failed = false;
            _fullLock.EnterReadLock();
            try
            {
                if (_tiles.TryGetValue(key, out Tile? tile))
                {
                    long now = Volatile.Read(ref _clock);
                    // Once per load, so that a far query for a dozen tiles cannot evict the one below the aircraft.
                    if (tile.LastUsed != now) tile.LastUsed = now;
                    tileHeight = SampleTile(tile, tileX, tileY, eastMeters, northMeters);
                    sampled = true;
                }
                else
                {
                    failed = _failed.Contains(key);
                }
            }
            finally
            {
                _fullLock.ExitReadLock();
            }

            if (failed)
            {
                return _base.HeightAt(eastMeters, northMeters);
            }

            if (!sampled)
            {
                if (!_catalogByKey.TryGetValue(key, out HeightTileEntry? entry))
                {
                    return _base.HeightAt(eastMeters, northMeters);
                }

                // Read and decompress outside _fullLock so worker threads never stall the main
                // thread or other readers behind disk I/O.
                short[] samples;
                try
                {
                    samples = ReadTileSamples(entry);
                }
                catch (Exception error)
                {
                    _fullLock.EnterWriteLock();
                    try
                    {
                        _failed.Add(key);
                    }
                    finally
                    {
                        _fullLock.ExitWriteLock();
                    }

                    GD.PushError($"Could not load {_catalog.Spacing:0} m tile "
                                 + $"{entry.X},{entry.Y}: {error.Message}");
                    return _base.HeightAt(eastMeters, northMeters);
                }

                _fullLock.EnterWriteLock();
                try
                {
                    if (!_tiles.TryGetValue(key, out Tile? tile))
                    {
                        tile = new Tile
                        {
                            Samples = samples,
                            Entry = entry,
                            LastUsed = Interlocked.Increment(ref _clock),
                        };
                        _tiles.Add(key, tile);
                        EvictFull();
                        if (_tiles.Count == 1 || _tiles.Count % 64 == 0)
                        {
                            GD.Print($"{_catalog.Spacing:0} m tiles (full): resident {_tiles.Count}, "
                                     + $"{ResidentMegabytes:0.0} MB");
                        }
                    }
                    else
                    {
                        ReturnSamples(samples);
                        tile.LastUsed = Interlocked.Increment(ref _clock);
                    }

                    tileHeight = SampleTile(tile, tileX, tileY, eastMeters, northMeters);
                }
                finally
                {
                    _fullLock.ExitWriteLock();
                }
            }
        }
        else
        {
            _fullLock.EnterReadLock();
            try
            {
                if (_focusTileX < 0)
                {
                    return _base.HeightAt(eastMeters, northMeters);
                }

                weight = RingWeight(eastMeters, northMeters);
                if (weight <= 0.0 || !_tiles.TryGetValue(key, out Tile? tile))
                {
                    return _base.HeightAt(eastMeters, northMeters);
                }

                tileHeight = SampleTile(tile, tileX, tileY, eastMeters, northMeters);
            }
            finally
            {
                _fullLock.ExitReadLock();
            }
        }

        if (weight >= 1.0)
        {
            return tileHeight;
        }

        double baseHeight = _base.HeightAt(eastMeters, northMeters);
        return baseHeight + (tileHeight - baseHeight) * weight;
    }

    /// <summary>
    /// Updates the resident 3×3 ring and collects any finished background work.
    /// Returns true when the resident set or the ortho inset changed. A normal call
    /// starts the missing tiles on the loader thread; <paramref name="immediate"/>
    /// decodes the whole height ring synchronously, used at spawn where ground
    /// queries must be exact before the first frame.
    /// </summary>
    public bool SetFocus(double eastMeters, double northMeters, bool immediate = false)
    {
        _changes.Clear();
        FocusTileChanged = false;
        DetailOrthoChanged = false;
        _focusEast = eastMeters;
        _focusNorth = northMeters;

        TrackMotion(eastMeters, northMeters);

        if (_full)
        {
            return false;
        }

        _clock++;
        int tileX = TileIndexEast(eastMeters);
        int tileY = TileIndexNorth(northMeters);
        if (tileX != _focusTileX || tileY != _focusTileY)
        {
            _fullLock.EnterWriteLock();
            try
            {
                _focusTileX = tileX;
                _focusTileY = tileY;
            }
            finally
            {
                _fullLock.ExitWriteLock();
            }

            Interlocked.Exchange(ref _workerFocusPacked, ((long)tileX << 32) | (uint)tileY);
            FocusTileChanged = true;
            RebuildDesired();
            RequestOrtho(tileX, tileY);
        }

        ComputePreload(eastMeters, northMeters, tileX, tileY);
        UnloadOutsideDesired();

        // Hand finished tiles and textures to the main thread before reporting the
        // frame's changes, so a load that completes this frame rebuilds the mesh now.
        ApplyCompletedWork();

        foreach (int key in _desired)
        {
            if (_tiles.TryGetValue(key, out Tile? resident))
            {
                resident.LastUsed = _clock;
            }
        }

        if (immediate)
        {
            var missing = new List<HeightTileEntry>(_desired.Count);
            foreach (int key in _desired)
            {
                if (!_tiles.ContainsKey(key) && !_failed.Contains(key)
                    && _catalogByKey.TryGetValue(key, out HeightTileEntry? entry))
                {
                    missing.Add(entry);
                }
            }

            if (missing.Count > 1)
            {
                var decoded = new short[]?[missing.Count];
                var errors = new string?[missing.Count];
                Parallel.For(0, missing.Count, idx =>
                {
                    try
                    {
                        decoded[idx] = ReadTileSamples(missing[idx]);
                    }
                    catch (Exception error)
                    {
                        errors[idx] = error.Message;
                    }
                });

                for (int idx = 0; idx < missing.Count; idx++)
                {
                    HeightTileEntry entry = missing[idx];
                    int key = Key(entry.X, entry.Y);
                    if (errors[idx] is { } err)
                    {
                        _failed.Add(key);
                        GD.PushError($"Could not load {_catalog.Spacing:0} m tile "
                                     + $"{entry.X},{entry.Y}: {err}");
                        continue;
                    }

                    _fullLock.EnterWriteLock();
                    try
                    {
                        _tiles[key] = new Tile
                        {
                            Samples = decoded[idx]!,
                            Entry = entry,
                            LastUsed = _clock,
                        };
                    }
                    finally
                    {
                        _fullLock.ExitWriteLock();
                    }
                    _pendingHeight.Remove(key);
                    _changes.Add(new DetailTileChange(entry.X, entry.Y, true));
                }
            }
            else if (missing.Count == 1)
            {
                _fullLock.EnterWriteLock();
                try
                {
                    LoadTile(missing[0]);
                }
                finally
                {
                    _fullLock.ExitWriteLock();
                }
            }

            return _changes.Count > 0 || FocusTileChanged || DetailOrthoChanged;
        }

        EnqueueMissingTiles();

        if (_changes.Count > 0)
        {
            int ringTiles = 0;
            foreach (int key in _tiles.Keys)
            {
                if (_desiredSet.Contains(key))
                {
                    ringTiles++;
                }
            }

            GD.Print($"{_catalog.Spacing:0} m tiles: resident "
                     + $"{ringTiles}/{MaxResidentTiles} ring, "
                     + $"{_tiles.Count} total, {ResidentMegabytes:0.0} MB");
        }

        return _changes.Count > 0 || FocusTileChanged || DetailOrthoChanged;
    }

    /// <summary>
    /// Starts the background read for tiles that are missing from the resident ring
    /// and from the next ring. The focus tile is enqueued first because
    /// <see cref="RebuildDesired"/> adds it first.
    /// </summary>
    private void EnqueueMissingTiles()
    {
        foreach (int key in _desired)
        {
            EnqueueHeight(key);
        }

        foreach (int key in _preload)
        {
            EnqueueHeight(key);
        }
    }

    private void EnqueueHeight(int key)
    {
        if (_stopping || _tiles.ContainsKey(key) || _failed.Contains(key)
            || !_pendingHeight.Add(key))
        {
            return;
        }

        if (!_catalogByKey.TryGetValue(key, out HeightTileEntry? entry))
        {
            _pendingHeight.Remove(key);
            return;
        }

        _work.Add(new HeightWork
        {
            Entry = entry,
            QueuedTimestamp = Stopwatch.GetTimestamp(),
        });
    }

    /// <summary>
    /// Keeps the direction of travel so the prefetch never reloads the ring the
    /// aircraft has just left. Without history (spawn) every near edge is eligible.
    /// </summary>
    private void TrackMotion(double eastMeters, double northMeters)
    {
        if (_hasFocusHistory)
        {
            double dx = eastMeters - _lastFocusEast;
            double dn = northMeters - _lastFocusNorth;
            if (dx * dx + dn * dn > 1e-8)
            {
                _motionEast = dx;
                _motionNorth = dn;
                _hasMotion = true;
            }
        }

        _lastFocusEast = eastMeters;
        _lastFocusNorth = northMeters;
        _hasFocusHistory = true;
    }

    private void ComputePreload(
        double eastMeters, double northMeters, int tileX, int tileY)
    {
        _preload.Clear();
        double west = -_catalog.HalfExtent + tileX * _strideMeters;
        double north = _catalog.HalfExtent - tileY * _strideMeters;
        double east = west + _strideMeters;
        double south = north - _strideMeters;

        bool movingEast = !_hasMotion || _motionEast > 0.0;
        bool movingWest = !_hasMotion || _motionEast < 0.0;
        bool movingNorth = !_hasMotion || _motionNorth > 0.0;
        bool movingSouth = !_hasMotion || _motionNorth < 0.0;

        bool nearEast = movingEast && east - eastMeters <= PreloadMarginMeters;
        bool nearWest = movingWest && eastMeters - west <= PreloadMarginMeters;
        bool nearNorth = movingNorth && north - northMeters <= PreloadMarginMeters;
        bool nearSouth = movingSouth && northMeters - south <= PreloadMarginMeters;

        if (nearEast)
        {
            AddPreloadColumn(tileX + 2, tileY);
        }

        if (nearWest)
        {
            AddPreloadColumn(tileX - 2, tileY);
        }

        if (nearNorth)
        {
            AddPreloadRow(tileX, tileY - 2);
        }

        if (nearSouth)
        {
            AddPreloadRow(tileX, tileY + 2);
        }

        // Prefetch the next ortho ring only for the dominant direction, so a diagonal
        // crossing does not decode two whole 192 km insets. Wait for the current ring
        // to land first: the first frames after spawn are already busy decoding it.
        if (_orthoAppliedX >= 0 && _preload.Count > 0
            && _preload.Count <= MaxPreloadTiles)
        {
            int nextX = tileX;
            int nextY = tileY;
            if (nearEast && !nearWest)
            {
                nextX = tileX + 1;
            }
            else if (nearWest && !nearEast)
            {
                nextX = tileX - 1;
            }
            else if (nearEast && nearWest)
            {
                // Exactly centred on the tile: stay with the current ring.
                nextX = tileX;
            }

            if (nearNorth && !nearSouth)
            {
                nextY = tileY - 1;
            }
            else if (nearSouth && !nearNorth)
            {
                nextY = tileY + 1;
            }

            if (nextX != tileX || nextY != tileY)
            {
                RequestOrtho(nextX, nextY);
            }
        }
    }

    private void AddPreloadColumn(int x, int centreY)
    {
        if (x < 0 || x >= _catalog.TilesPerAxis)
        {
            return;
        }

        for (int y = centreY - 1; y <= centreY + 1; y++)
        {
            AddPreload(x, y);
        }
    }

    private void AddPreloadRow(int centreX, int y)
    {
        if (y < 0 || y >= _catalog.TilesPerAxis)
        {
            return;
        }

        for (int x = centreX - 1; x <= centreX + 1; x++)
        {
            AddPreload(x, y);
        }
    }

    private void AddPreload(int x, int y)
    {
        if (x < 0 || x >= _catalog.TilesPerAxis
            || y < 0 || y >= _catalog.TilesPerAxis)
        {
            return;
        }

        int key = Key(x, y);
        if (_catalogByKey.ContainsKey(key) && !_desiredSet.Contains(key))
        {
            _preload.Add(key);
        }
    }

    /// <summary>
    /// Stitches the 3×3 Sentinel-2 ortho ring into one 192 km texture on the
    /// background thread. The player is always inside the centre tile, so the
    /// detailed/base seam stays at least 64 km away and outside the 10 km near mesh.
    /// Missing ortho tiles fall back to the continental/regional imagery rather than
    /// showing holes.
    /// </summary>
    private void RequestOrtho(int tileX, int tileY)
    {
        if (tileX == _orthoRequestedX && tileY == _orthoRequestedY)
        {
            return;
        }

        // The ring already on screen wins; do not rebuild a ring that is still valid.
        if (tileX == _orthoAppliedX && tileY == _orthoAppliedY
            && DetailOrthoTexture is not null)
        {
            _orthoRequestedX = tileX;
            _orthoRequestedY = tileY;
            _orthoVersion++;
            return;
        }

        _orthoRequestedX = tileX;
        _orthoRequestedY = tileY;
        _work.Add(new OrthoWork
        {
            TileX = tileX,
            TileY = tileY,
            Version = ++_orthoVersion,
            QueuedTimestamp = Stopwatch.GetTimestamp(),
        });
    }

    private bool TryDecodeOrtho(
        int tileX, int tileY, out Image? stitched, out int target, out int size,
        out int coverage, out int coarseCoverage)
    {
        stitched = null;
        target = 0;
        size = 0;
        coverage = 0;
        coarseCoverage = 0;

        var images = new Image?[9];
        var errors = new string?[9];
        Parallel.For(0, 9, index =>
        {
            int ox = (index % 3) - 1;
            int oy = (index / 3) - 1;
            string path = $"{_directory}/ortho/tile_{tileX + ox:00}_"
                + $"{tileY + oy:00}.jpg.bin";
            if (!FileAccess.FileExists(path))
            {
                return;
            }

            byte[] bytes = ReadFileBytes(path);
            var tile = new Image();
            if (bytes.Length == 0
                || tile.LoadJpgFromBuffer(bytes) != Error.Ok
                || tile.GetWidth() < 2 || tile.GetWidth() != tile.GetHeight())
            {
                errors[index] = path;
                tile.Dispose();
                return;
            }

            images[index] = tile;
        });

        for (int index = 0; index < 9; index++)
        {
            if (errors[index] is { } errPath)
            {
                GD.PushError($"Terrain ortho tile could not be decoded: {errPath}");
                continue;
            }

            if (images[index] is { } tile)
            {
                coverage |= 1 << index;
                target = Math.Max(target, tile.GetWidth());
            }
        }

        if (coverage == 0)
            return false;

        // Use the finer source without promoting all nine tiles to 30 m. Keep
        // the common border sample and leave all-coarse rings at native size.
        target = Math.Min(target, (int)Math.Round(_strideMeters / MinOrthoRingSpacingMeters) + 1);
        int stride = target - 1;
        size = stride * 2 + target;
        var result = Image.CreateEmpty(size, size, false, Image.Format.Rgb8);
        result.Fill(new Color(0.18f, 0.22f, 0.14f));
        for (int i = 0; i < images.Length; i++)
        {
            if (images[i] is not { } tile)
                continue;
            int nativeSize = tile.GetWidth();
            if (nativeSize < target)
            {
                coarseCoverage |= 1 << i;
            }
            if (nativeSize != target)
            {
                tile.Resize(target, target, Image.Interpolation.Bilinear);
            }

            int ox = i % 3;
            int oy = i / 3;
            result.BlitRect(
                tile, new Rect2I(0, 0, target, target),
                new Vector2I(ox * stride, oy * stride));
        }

        result.GenerateMipmaps();
        stitched = result;
        return true;
    }

    private void ApplyOrtho(OrthoResult result)
    {
        long applyStart = Stopwatch.GetTimestamp();
        DetailOrthoTexture = result.Texture;
        DetailOrthoCoverage = result.Coverage;
        DetailOrthoCoarseCoverage = result.CoarseCoverage;
        _orthoAppliedX = result.TileX;
        _orthoAppliedY = result.TileY;

        double centerEast = -_catalog.HalfExtent + result.TileX * _strideMeters
            + _strideMeters * 0.5;
        double centerNorth = _catalog.HalfExtent - result.TileY * _strideMeters
            - _strideMeters * 0.5;
        float half = (float)(_strideMeters * 1.5);
        DetailOrthoRect = new Vector4(
            (float)centerEast - half, (float)(-centerNorth) - half,
            half * 2.0f, half * 2.0f);
        DetailOrthoChanged = true;

        GD.Print($"ortho 3×3: {result.TileX},{result.TileY} ({result.TargetSize} px/tile, {result.Size}², "
                 + $"{result.Size * (double)result.Size * 3.0 / (1024.0 * 1024.0):0.0} MB, "
                 + $"{result.ImageBytes / (1024.0 * 1024.0):0.0} MiB RGB with mips, "
                 + $"coverage 0x{result.Coverage:X3}, coarse 0x{result.CoarseCoverage:X3}) "
                 + $"prepare {result.PrepareMilliseconds:0} ms, "
                 + $"apply {ElapsedMilliseconds(applyStart):0} ms, "
                 + $"latency {ElapsedMilliseconds(result.QueuedTimestamp):0} ms");
    }

    /// <summary>
    /// Creates the texture for a decoded inset on the loader thread. Upload
    /// stays out of the main thread between simulation frames; the
    /// main thread only binds the finished texture. Measured apply time is logged
    /// on every ring so a renderer that uploads synchronously is visible.
    /// </summary>
    private static Texture2D CreateOrthoTexture(Image image) =>
        ImageTexture.CreateFromImage(image);

    /// <summary>
    /// Applies any completed background ortho/height results without changing focus.
    /// Used at the end of spawn prewarm so an already-decoded ortho ring binds immediately.
    /// </summary>
    internal bool CollectCompleted()
    {
        if (_full)
        {
            return false;
        }

        _changes.Clear();
        FocusTileChanged = false;
        DetailOrthoChanged = false;
        ApplyCompletedWork();
        return DetailOrthoChanged || _changes.Count > 0;
    }

    private void ApplyCompletedWork()
    {
        while (_heightResults.TryDequeue(out HeightResult? result))
        {
            int key = Key(result.Entry.X, result.Entry.Y);
            _pendingHeight.Remove(key);

            if (result.Error is not null)
            {
                _failed.Add(key);
                GD.PushError($"Could not load {_catalog.Spacing:0} m tile "
                             + $"{result.Entry.X},{result.Entry.Y}: {result.Error}");
                continue;
            }

            if (result.Samples is null)
            {
                continue;
            }

            bool needed = _desiredSet.Contains(key);
            bool preload = _preload.Contains(key);
            if (!needed && !preload && !ShouldKeepPreload(result.Entry))
            {
                // The focus moved away before the read finished.
                ReturnSamples(result.Samples);
                continue;
            }

            if (_tiles.ContainsKey(key))
            {
                ReturnSamples(result.Samples);
                continue;
            }

            var tile = new Tile
            {
                Samples = result.Samples!,
                Entry = result.Entry,
                LastUsed = _clock,
            };
            _fullLock.EnterWriteLock();
            try
            {
                _tiles[key] = tile;
            }
            finally
            {
                _fullLock.ExitWriteLock();
            }

            double latency = ElapsedMilliseconds(result.QueuedTimestamp);
            if (needed)
            {
                _changes.Add(new DetailTileChange(
                    result.Entry.X, result.Entry.Y, true));
                GD.Print($"{_catalog.Spacing:0} m tile {result.Entry.X},"
                         + $"{result.Entry.Y} ready in {latency:0} ms");
            }
            else
            {
                // Only the next ring will use this tile; do not invalidate the near
                // mesh for a load the player cannot see yet.
                GD.Print($"{_catalog.Spacing:0} m tile {result.Entry.X},"
                         + $"{result.Entry.Y} preloaded in {latency:0} ms");
            }
        }

        OrthoResult? applied = null;
        while (_orthoResults.TryDequeue(out OrthoResult? result))
        {
            if (result.Version == _orthoVersion)
            {
                applied = result;
            }
        }

        if (applied is null)
        {
            return;
        }

        if (applied.Texture is null)
        {
            // Keep the last ready ring wherever its rect still covers ground.
            GD.Print($"ortho 3×3: {applied.TileX},{applied.TileY} unavailable "
                + $"({applied.Error ?? "no ortho coverage"})");
            return;
        }

        ApplyOrtho(applied);
    }

    private void WorkerLoop()
    {
        while (!_stopping)
        {
            WorkItem item;
            try
            {
                item = _work.Take();
            }
            catch (ObjectDisposedException)
            {
                break;
            }
            catch (InvalidOperationException)
            {
                break;
            }

            switch (item)
            {
                case HeightWork height:
                    DecodeHeight(height);
                    break;
                case OrthoWork ortho:
                    // A newer focus has already requested a different ring; skip the
                    // obsolete stitch instead of decoding it.
                    if (ortho.Version == Volatile.Read(ref _orthoVersion))
                    {
                        DecodeOrtho(ortho);
                    }

                    break;
            }
        }
    }

    private void DecodeHeight(HeightWork work)
    {
        long packed = Interlocked.Read(ref _workerFocusPacked);
        if (packed != -1L)
        {
            int fx = (int)(packed >> 32);
            int fy = (int)packed;
            if (Math.Abs(work.Entry.X - fx) > 2 || Math.Abs(work.Entry.Y - fy) > 2)
            {
                _heightResults.Enqueue(new HeightResult
                {
                    Entry = work.Entry,
                    QueuedTimestamp = work.QueuedTimestamp,
                });
                return;
            }
        }

        try
        {
            short[] samples = ReadTileSamples(work.Entry);
            _heightResults.Enqueue(new HeightResult
            {
                Entry = work.Entry,
                Samples = samples,
                QueuedTimestamp = work.QueuedTimestamp,
            });
        }
        catch (Exception error)
        {
            _heightResults.Enqueue(new HeightResult
            {
                Entry = work.Entry,
                Error = error.Message,
                QueuedTimestamp = work.QueuedTimestamp,
            });
        }
    }

    private void DecodeOrtho(OrthoWork work)
    {
        long start = Stopwatch.GetTimestamp();
        try
        {
            if (TryDecodeOrtho(work.TileX, work.TileY, out Image? image,
                    out int target, out int size, out int coverage, out int coarseCoverage))
            {
                long imageBytes = image!.GetDataSize();
                Texture2D texture = CreateOrthoTexture(image);
                _orthoResults.Enqueue(new OrthoResult
                {
                    TileX = work.TileX,
                    TileY = work.TileY,
                    Version = work.Version,
                    Texture = texture,
                    TargetSize = target,
                    Size = size,
                    ImageBytes = imageBytes,
                    Coverage = coverage,
                    CoarseCoverage = coarseCoverage,
                    PrepareMilliseconds = ElapsedMilliseconds(start),
                    QueuedTimestamp = work.QueuedTimestamp,
                });
            }
            else
            {
                _orthoResults.Enqueue(new OrthoResult
                {
                    TileX = work.TileX,
                    TileY = work.TileY,
                    Version = work.Version,
                    PrepareMilliseconds = ElapsedMilliseconds(start),
                    QueuedTimestamp = work.QueuedTimestamp,
                });
            }
        }
        catch (Exception error)
        {
            _orthoResults.Enqueue(new OrthoResult
            {
                TileX = work.TileX,
                TileY = work.TileY,
                Version = work.Version,
                Error = error.Message,
                PrepareMilliseconds = ElapsedMilliseconds(start),
                QueuedTimestamp = work.QueuedTimestamp,
            });
        }
    }

    /// <summary>
    /// Bounds the server's lazy cache so player spread cannot grow it without limit.
    /// The least-recently-used tile is reloaded on demand if a query returns to it.
    /// </summary>
    private void EvictFull()
    {
        while (_tiles.Count > _fullCapacity)
        {
            int victim = -1;
            long oldest = long.MaxValue;
            foreach ((int key, Tile resident) in _tiles)
            {
                if (resident.LastUsed < oldest)
                {
                    oldest = resident.LastUsed;
                    victim = key;
                }
            }

            if (victim < 0)
            {
                return;
            }

            if (_tiles.Remove(victim, out Tile? evicted))
            {
                ReturnSamples(evicted.Samples);
            }
        }
    }

    private void RebuildDesired()
    {
        _desired.Clear();
        _desiredSet.Clear();
        int x = _focusTileX;
        int y = _focusTileY;
        AddDesired(x, y);
        AddDesired(x, y - 1);
        AddDesired(x, y + 1);
        AddDesired(x - 1, y);
        AddDesired(x + 1, y);
        AddDesired(x - 1, y - 1);
        AddDesired(x + 1, y - 1);
        AddDesired(x - 1, y + 1);
        AddDesired(x + 1, y + 1);
    }

    private void AddDesired(int x, int y)
    {
        if (x < 0 || x >= _catalog.TilesPerAxis
            || y < 0 || y >= _catalog.TilesPerAxis)
        {
            return;
        }

        int key = Key(x, y);
        if (_catalogByKey.ContainsKey(key) && _desiredSet.Add(key))
        {
            _desired.Add(key);
        }
    }

    private void UnloadOutsideDesired() => UnloadOutsideDesiredCore();

    private Tile? LoadTile(HeightTileEntry entry)
    {
        if (_failed.Contains(Key(entry.X, entry.Y)))
        {
            return null;
        }

        try
        {
            short[] samples = ReadTileSamples(entry);
            var tile = new Tile
            {
                Samples = samples,
                Entry = entry,
                LastUsed = _clock,
            };
            _tiles[Key(entry.X, entry.Y)] = tile;
            _pendingHeight.Remove(Key(entry.X, entry.Y));
            _changes.Add(new DetailTileChange(entry.X, entry.Y, true));
            if (_full && (_tiles.Count == 1 || _tiles.Count % 64 == 0))
            {
                GD.Print($"{_catalog.Spacing:0} m tiles (full): resident {_tiles.Count}, "
                         + $"{ResidentMegabytes:0.0} MB");
            }

            return tile;
        }
        catch (Exception error)
        {
            _failed.Add(Key(entry.X, entry.Y));
            GD.PushError($"Could not load {_catalog.Spacing:0} m tile "
                         + $"{entry.X},{entry.Y}: {error.Message}");
            return null;
        }
    }

    private short[] RentSamples(int sampleCount)
    {
        while (_samplePool.TryTake(out short[]? pooled))
        {
            if (pooled.Length == sampleCount)
            {
                return pooled;
            }
        }

        return GC.AllocateUninitializedArray<short>(sampleCount);
    }

    private void ReturnSamples(short[] samples)
    {
        if (samples.Length > 0 && _samplePool.Count < MaxPooledSampleArrays)
        {
            _samplePool.Add(samples);
        }
    }

    private short[] ReadTileSamples(HeightTileEntry entry)
    {
        using PerfTrace.MainSpan span = PerfTrace.LoadSpan("height-tile-load");
        string path = $"{_directory}/{entry.File}";
        int sampleCount = _catalog.TileSize * _catalog.TileSize;
        int expected = sampleCount * sizeof(short);
        short[] samples = RentSamples(sampleCount);
        try
        {
            string global = ProjectSettings.GlobalizePath(path);
            bool useLooseFile = !string.IsNullOrEmpty(global)
                && !global.StartsWith("res://", StringComparison.Ordinal)
                && File.Exists(global);

            if (entry.Compressed)
            {
                if (useLooseFile)
                {
                    using var fs = new FileStream(
                        global,
                        FileMode.Open,
                        System.IO.FileAccess.Read,
                        FileShare.Read,
                        bufferSize: 16384);
                    using var zlib = new ZLibStream(fs, CompressionMode.Decompress);
                    zlib.ReadExactly(MemoryMarshal.AsBytes(samples.AsSpan()));
                    if (zlib.ReadByte() != -1)
                    {
                        throw new InvalidOperationException($"oversized compressed tile {entry.File}");
                    }

                    return samples;
                }

                byte[] compressedBytes = FileAccess.GetFileAsBytes(path);
                using var input = new MemoryStream(compressedBytes, writable: false);
                using var memZlib = new ZLibStream(input, CompressionMode.Decompress);
                memZlib.ReadExactly(MemoryMarshal.AsBytes(samples.AsSpan()));
                if (memZlib.ReadByte() != -1)
                {
                    throw new InvalidOperationException($"oversized compressed tile {entry.File}");
                }

                return samples;
            }

            if (useLooseFile)
            {
                using var fs = new FileStream(
                    global,
                    FileMode.Open,
                    System.IO.FileAccess.Read,
                    FileShare.Read,
                    bufferSize: 16384);
                if (fs.Length != expected)
                {
                    throw new InvalidOperationException(
                        $"got {fs.Length} bytes, expected {expected}");
                }

                fs.ReadExactly(MemoryMarshal.AsBytes(samples.AsSpan()));
                return samples;
            }

            byte[] bytes = FileAccess.GetFileAsBytes(path);
            if (bytes.Length != expected)
            {
                throw new InvalidOperationException(
                    $"got {bytes.Length} bytes, expected {expected}");
            }

            Buffer.BlockCopy(bytes, 0, samples, 0, bytes.Length);
            return samples;
        }
        catch
        {
            ReturnSamples(samples);
            throw;
        }
    }

    private static byte[] ReadFileBytes(string path)
    {
        string global = ProjectSettings.GlobalizePath(path);
        if (!string.IsNullOrEmpty(global)
            && !global.StartsWith("res://", StringComparison.Ordinal)
            && File.Exists(global))
        {
            return File.ReadAllBytes(global);
        }

        return FileAccess.GetFileAsBytes(path);
    }

    private static double ElapsedMilliseconds(long startTimestamp) =>
        (Stopwatch.GetTimestamp() - startTimestamp) * 1000.0 / Stopwatch.Frequency;

    /// <summary>
    /// Weight of the tile over the base: 1 inside the focus tile, falling linearly
    /// to 0 at the far edge of the surrounding ring.
    /// </summary>
    private double RingWeight(double eastMeters, double northMeters)
    {
        double west = -_catalog.HalfExtent + _focusTileX * _strideMeters;
        double north = _catalog.HalfExtent - _focusTileY * _strideMeters;
        double east = west + _strideMeters;
        double south = north - _strideMeters;

        double fadeEast = eastMeters > east
            ? (eastMeters - east) / _strideMeters
            : eastMeters < west ? (west - eastMeters) / _strideMeters : 0.0;
        double fadeNorth = northMeters > north
            ? (northMeters - north) / _strideMeters
            : northMeters < south ? (south - northMeters) / _strideMeters : 0.0;
        return Math.Clamp(1.0 - Math.Max(fadeEast, fadeNorth), 0.0, 1.0);
    }

    private double SampleTile(
        Tile tile, int tileX, int tileY, double eastMeters, double northMeters)
    {
        double west = -_catalog.HalfExtent + tileX * _strideMeters;
        double north = _catalog.HalfExtent - tileY * _strideMeters;
        double fx = (eastMeters - west) / _catalog.Spacing;
        double fy = (north - northMeters) / _catalog.Spacing;
        int last = _catalog.TileSize - 1;
        fx = Math.Clamp(fx, 0.0, last);
        fy = Math.Clamp(fy, 0.0, last);

        int x0 = (int)fx;
        int y0 = (int)fy;
        int x1 = Math.Min(x0 + 1, last);
        int y1 = Math.Min(y0 + 1, last);
        double tx = fx - x0;
        double ty = fy - y0;

        short[] samples = tile.Samples;
        int size = _catalog.TileSize;
        double h00 = samples[y0 * size + x0];
        double h10 = samples[y0 * size + x1];
        double h01 = samples[y1 * size + x0];
        double h11 = samples[y1 * size + x1];

        double bottom = h00 + (h10 - h00) * tx;
        double top = h01 + (h11 - h01) * tx;
        return bottom + (top - bottom) * ty;
    }

    private bool HasFinerBaseCover(double eastMeters, double northMeters)
    {
        foreach (TerrainLayer layer in _finestBaseLayers)
        {
            if (Math.Abs(eastMeters - layer.OffsetEast) < layer.Map.HalfExtent
                && Math.Abs(northMeters - layer.OffsetNorth) < layer.Map.HalfExtent)
            {
                return true;
            }
        }

        return false;
    }

    private int TileIndexEast(double eastMeters)
    {
        int index = (int)Math.Floor(
            (eastMeters + _catalog.HalfExtent) / _strideMeters);
        return Math.Clamp(index, 0, _catalog.TilesPerAxis - 1);
    }

    private int TileIndexNorth(double northMeters)
    {
        int index = (int)Math.Floor(
            (_catalog.HalfExtent - northMeters) / _strideMeters);
        return Math.Clamp(index, 0, _catalog.TilesPerAxis - 1);
    }

    private int Key(int x, int y) => y * _catalog.TilesPerAxis + x;

    /// <summary>
    /// Stops the loader. The worker is a background thread and is not joined: the
    /// process must not wait for a 117 MB ortho stitch during shutdown.
    /// </summary>
    public void Dispose()
    {
        if (_stopping)
        {
            return;
        }

        _stopping = true;
        try
        {
            _work.CompleteAdding();
        }
        catch (ObjectDisposedException)
        {
        }

        _work.Dispose();
        _fullLock.Dispose();
        _samplePool.Clear();
    }
}
