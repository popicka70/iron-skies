using System;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.IO;
using System.Text.Json;
using System.Text.Json.Serialization;
using System.Threading;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.World;

/// <summary>
/// Engine-free obstacle field over the installed world-structure bundles
/// (spec 0009 step 15). Discovery and ownership order follow the renderer
/// (spec 0010 P7): every <c>&lt;terrain&gt;/&lt;id&gt;/structures/manifest.json</c> with a
/// valid v2 manifest is ordered by the registry lists, and the first region that
/// claims a cell owns it. Cells are decoded lazily around query points into a small
/// LRU; landmark hulls are loaded once per region.
/// </summary>
public sealed class StructureObstacleField : IScaledDestructibleObstacleField, IDisposable
{
    public const int DefaultMaxCells = 48;
    private const int MaxQueuedPrewarmCells = 128;

    private readonly CompactStructureCatalog _catalog;
    private readonly string[] _regionDirectories;
    private readonly Dictionary<string, Region> _regions;
    private readonly Dictionary<long, ObstacleIndex> _loaded = new();
    private readonly LinkedList<long> _lru = new();
    private readonly Dictionary<long, LinkedListNode<long>> _lruNodes = new();
    private readonly HashSet<long> _queuedOrInFlight = new();
    private readonly ConcurrentQueue<(long Key, ObstacleIndex? Index)> _completedPrewarm = new();
    private BlockingCollection<long>? _prewarmQueue;
    private Thread? _prewarmWorker;
    private volatile bool _disposed;
    private readonly IGroundSurface _ground;
    private readonly Func<double, double, bool>? _excluded;
    private readonly IStructureBuildingFilter? _buildingFilter;
    private readonly ObstacleIndex _landmarks;
    private readonly List<string> _regionOrder;
    private readonly Dictionary<ulong, (double East, double North)> _landmarkPositions = new();
    private readonly ulong _sourcePinFingerprint;
    private readonly int _landmarkCount;
    private int _maxLoadedCells;

    private sealed class Region
    {
        public required string Id { get; init; }
        public required string Directory { get; init; }
        public required Manifest Manifest { get; init; }
    }

    private sealed class Manifest
    {
        [JsonPropertyName("version")]
        public int Version { get; set; }

        [JsonPropertyName("cellSizeMeters")]
        public double CellSizeMeters { get; set; }

        [JsonPropertyName("registry")]
        public List<string> Registry { get; set; } = new();

        [JsonPropertyName("era")]
        public string? Era { get; set; }

        [JsonPropertyName("year")]
        public int Year { get; set; }

        [JsonPropertyName("sources")]
        public ManifestSources? Sources { get; set; }

        [JsonPropertyName("cells")]
        public List<ManifestCell> Cells { get; set; } = new();
    }

    private sealed class ManifestSources
    {
        [JsonPropertyName("osm")]
        public List<ManifestOsmSource>? Osm { get; set; }

        [JsonPropertyName("ghsl")]
        public ManifestGhslSource? Ghsl { get; set; }
    }

    private sealed class ManifestOsmSource
    {
        [JsonPropertyName("region")]
        public string? Region { get; set; }

        [JsonPropertyName("sha256")]
        public string? Sha256 { get; set; }
    }

    private sealed class ManifestGhslSource
    {
        [JsonPropertyName("product")]
        public string? Product { get; set; }

        [JsonPropertyName("version")]
        public string? Version { get; set; }

        [JsonPropertyName("sha256")]
        public Dictionary<string, string>? Sha256 { get; set; }
    }

    private sealed class ManifestCell
    {
        [JsonPropertyName("x")]
        public int X { get; set; }

        [JsonPropertyName("y")]
        public int Y { get; set; }

        [JsonPropertyName("file")]
        public string File { get; set; } = "";
    }

    private sealed class LandmarkFile
    {
        [JsonPropertyName("version")]
        public int Version { get; set; }

        [JsonPropertyName("landmarks")]
        public List<LandmarkEntry> Landmarks { get; set; } = new();
    }

    private sealed class LandmarkEntry
    {
        [JsonPropertyName("key")]
        public ulong Key { get; set; }

        [JsonPropertyName("id")]
        public string Id { get; set; } = "";

        [JsonPropertyName("kind")]
        public string Kind { get; set; } = "";

        [JsonPropertyName("style")]
        public string Style { get; set; } = "";

        [JsonPropertyName("height_m")]
        public double HeightMeters { get; set; }

        [JsonPropertyName("west_towers_m")]
        public double? WestTowersMeters { get; set; }

        [JsonPropertyName("crossing_m")]
        public double? CrossingMeters { get; set; }

        [JsonPropertyName("crossing_spire")]
        public bool? CrossingSpire { get; set; }

        [JsonPropertyName("west_spire")]
        public bool? WestSpire { get; set; }

        [JsonPropertyName("west_tower_side")]
        public string? WestTowerSide { get; set; }

        [JsonPropertyName("crossing_dome")]
        public bool? CrossingDome { get; set; }

        [JsonPropertyName("keep_m")]
        public double? KeepMeters { get; set; }

        [JsonPropertyName("chimney_m")]
        public double? ChimneyMeters { get; set; }

        [JsonPropertyName("width_m")]
        public double? WidthMeters { get; set; }

        [JsonPropertyName("shaft_m")]
        public double? ShaftMeters { get; set; }

        [JsonPropertyName("top")]
        public string? Top { get; set; }

        [JsonPropertyName("ring")]
        public List<double[]> Ring { get; set; } = new();

        [JsonPropertyName("centre")]
        public List<double> Centre { get; set; } = new();

        [JsonPropertyName("params")]
        public LandmarkParams? Params { get; set; }

        [JsonPropertyName("towers_m")]
        public double? TowersMeters { get; set; }
    }

    private sealed class LandmarkParams
    {
        [JsonPropertyName("chimneys")]
        public int? Chimneys { get; set; }

        [JsonPropertyName("upstream_deg")]
        public double? UpstreamDeg { get; set; }

        [JsonPropertyName("spans")]
        public int? Spans { get; set; }

        [JsonPropertyName("towers")]
        public int? Towers { get; set; }

        [JsonPropertyName("roof_m")]
        public double? RoofMeters { get; set; }

        [JsonPropertyName("bays")]
        public int? Bays { get; set; }

        [JsonPropertyName("water_deg")]
        public double? WaterDeg { get; set; }
    }

    private StructureObstacleField(Dictionary<string, Region> regions, List<string> order,
        string[] regionDirectories, CompactStructureCatalog catalog, IGroundSurface ground,
        Func<double, double, bool>? excluded, IStructureBuildingFilter? buildingFilter,
        IBuildingDamageReader? damageReader, int maxLoadedCells)
    {
        if (maxLoadedCells < 1)
        {
            throw new ArgumentOutOfRangeException(nameof(maxLoadedCells), "Must be >= 1.");
        }

        _regions = regions;
        _regionOrder = order;
        _regionDirectories = regionDirectories;
        _catalog = catalog;
        _ground = ground;
        _excluded = excluded;
        _buildingFilter = buildingFilter;
        DamageReader = damageReader;
        _maxLoadedCells = maxLoadedCells;
        CellSize = 2000.0;
        if (order.Count > 0)
        {
            CellSize = regions[order[0]].Manifest.CellSizeMeters;
        }

        var landmarkBoxes = new List<ObstacleBox>();
        var seen = new HashSet<ulong>();
        var regionLandmarkKeys = new Dictionary<string, List<ulong>>(StringComparer.Ordinal);
        foreach (string id in order)
        {
            var keys = new List<ulong>();
            foreach (LandmarkDefinition landmark in LoadLandmarks(regions[id]))
            {
                keys.Add(landmark.Key);
                if (!seen.Add(landmark.Key))
                {
                    continue;
                }

                landmarkBoxes.AddRange(LandmarkObstacles.Build(landmark, ground));
                _landmarkPositions[landmark.Key] = (landmark.CentreEast, landmark.CentreNorth);
                _landmarkCount++;
            }

            keys.Sort();
            regionLandmarkKeys[id] = keys;
        }

        _landmarks = new ObstacleIndex(landmarkBoxes, 256.0);
        _sourcePinFingerprint = ComputeSourcePinFingerprint(regions, regionLandmarkKeys);
    }

    public double CellSize { get; }

    public int RegionCount => _regionOrder.Count;

    public IReadOnlyList<string> Regions => _regionOrder;

    public int CatalogCells => _catalog.KeyCount;

    public int LoadedCells => _loaded.Count;

    public int MaxLoadedCells => _maxLoadedCells;

    public int LandmarkCount => _landmarkCount;

    /// <summary>
    /// Pop9-tolerant 64-bit FNV-1a fingerprint computed exclusively from installed regions'
    /// source pins (<c>era</c>, <c>year</c>, OSM PBF / GHSL SHA-256s) and sorted landmark
    /// keys — never from binary cell/block files (spec 0022 D3.3, ADR-0016).
    /// </summary>
    public ulong SourcePinFingerprint => _sourcePinFingerprint;

    /// <summary>Loaded landmark centres in theatre-local metres, keyed by <c>landmarks.json</c> key.</summary>
    public IReadOnlyDictionary<ulong, (double East, double North)> LandmarkPositions => _landmarkPositions;

    /// <summary>Highest intact landmark obstacle top elevation (<see cref="double.NegativeInfinity"/> when none).</summary>
    public double LandmarkMaxTopZ => _landmarks.MaxTopZ;

    /// <summary>
    /// Optional read-only building/landmark damage view (spec 0022 D2.1).
    /// When null, every collision query uses intact heights bit-identically to pre-0022 behaviour.
    /// </summary>
    public IBuildingDamageReader? DamageReader { get; set; }

    /// <summary>
    /// Configures the decoded-cell LRU capacity (default <see cref="DefaultMaxCells"/> = 48;
    /// dedicated servers with spread players raise this to 256+ per research §4 risk 1).
    /// </summary>
    public void SetMaxLoadedCells(int maxLoadedCells)
    {
        if (maxLoadedCells < 1)
        {
            throw new ArgumentOutOfRangeException(nameof(maxLoadedCells), "Must be >= 1.");
        }

        _maxLoadedCells = maxLoadedCells;
        TrimLru();
    }

    /// <summary>
    /// Discovers the structure bundles under <paramref name="terrainRoot"/> (the
    /// directory holding one folder per theatre). Returns null when none is
    /// installed, so callers fall back to <see cref="NoObstacles"/>.
    /// </summary>
    public static StructureObstacleField? Discover(string terrainRoot, IGroundSurface ground,
        Func<double, double, bool>? excluded = null) =>
        Discover(terrainRoot, ground, excluded, null, null, DefaultMaxCells);

    public static StructureObstacleField? Discover(string terrainRoot, IGroundSurface ground,
        Func<double, double, bool>? excluded, IStructureBuildingFilter? buildingFilter) =>
        Discover(terrainRoot, ground, excluded, buildingFilter, null, DefaultMaxCells);

    public static StructureObstacleField? Discover(string terrainRoot, IGroundSurface ground,
        Func<double, double, bool>? excluded, IStructureBuildingFilter? buildingFilter,
        IBuildingDamageReader? damageReader, int maxLoadedCells = DefaultMaxCells)
    {
        if (!Directory.Exists(terrainRoot))
        {
            return null;
        }

        var discovered = new List<Region>();
        string[] directories;
        try
        {
            directories = Directory.GetDirectories(terrainRoot);
        }
        catch (IOException)
        {
            return null;
        }
        catch (UnauthorizedAccessException)
        {
            return null;
        }

        Array.Sort(directories, StringComparer.Ordinal);
        var options = new JsonSerializerOptions { PropertyNameCaseInsensitive = true };
        foreach (string directory in directories)
        {
            string bundle = Path.Combine(directory, "structures");
            string manifestPath = Path.Combine(bundle, "manifest.json");
            if (!File.Exists(manifestPath))
            {
                continue;
            }

            Manifest? manifest;
            try
            {
                manifest = JsonSerializer.Deserialize<Manifest>(
                    File.ReadAllText(manifestPath), options);
            }
            catch (JsonException)
            {
                continue;
            }
            catch (IOException)
            {
                continue;
            }
            catch (UnauthorizedAccessException)
            {
                continue;
            }

            if (manifest is null || manifest.Version != StructureCell.FormatVersion
                || manifest.CellSizeMeters <= 0.0)
            {
                continue;
            }

            string id = Path.GetFileName(directory);
            discovered.Add(new Region { Id = id, Directory = bundle, Manifest = manifest });
        }

        if (discovered.Count == 0)
        {
            return null;
        }

        List<Region> ordered = OrderRegions(discovered);
        var byId = new Dictionary<string, Region>(StringComparer.Ordinal);
        foreach (Region region in ordered)
        {
            byId[region.Id] = region;
        }

        // Ownership is per object since spec 0010 P7 follow-up: two regions may
        // list the same cell key with disjoint contents, so keep every file.
        var catalogBuilder = new CompactStructureCatalog.Builder(isBlock: false);
        var regionDirectories = new string[ordered.Count];
        var order = new List<string>(ordered.Count);
        for (int regionIdx = 0; regionIdx < ordered.Count; regionIdx++)
        {
            Region region = ordered[regionIdx];
            regionDirectories[regionIdx] = region.Directory;
            order.Add(region.Id);
            foreach (ManifestCell cell in region.Manifest.Cells)
            {
                catalogBuilder.Add(
                    Key(cell.X, cell.Y),
                    cell.X,
                    cell.Y,
                    (ushort)regionIdx,
                    cell.File);
            }

            // Free the parsed manifest cell/string heap objects immediately now that the
            // catalog is packed into reference-free flat arrays.
            region.Manifest.Cells.Clear();
            region.Manifest.Cells.TrimExcess();
        }

        CompactStructureCatalog catalog = catalogBuilder.Build();

        return new StructureObstacleField(byId, order, regionDirectories, catalog, ground, excluded, buildingFilter,
            damageReader, maxLoadedCells);
    }

    /// <summary>Loads the cells within <paramref name="radius"/> metres so the tick does no I/O.</summary>
    public void Prewarm(double east, double north, double radius)
    {
        if (!double.IsFinite(east) || !double.IsFinite(north)
            || !double.IsFinite(radius) || radius < 0.0)
        {
            return;
        }

        int minX = CellX(east - radius), maxX = CellX(east + radius);
        int minY = CellY(north - radius), maxY = CellY(north + radius);
        for (int y = minY; y <= maxY; y++)
        {
            for (int x = minX; x <= maxX; x++)
            {
                long key = Key(x, y);
                if (_catalog.ContainsKey(key))
                {
                    _ = Cell(key);
                }
            }
        }
    }

    /// <summary>
    /// Enqueues uncached catalog cells within <paramref name="radius"/> metres for
    /// background decode on a single worker thread so the simulation tick never stalls
    /// on cell I/O. Call <see cref="DrainPrewarmed"/> on the simulation thread to adopt
    /// finished cells into the LRU.
    /// </summary>
    public void QueuePrewarm(double east, double north, double radius)
    {
        if (_disposed || !double.IsFinite(east) || !double.IsFinite(north)
            || !double.IsFinite(radius) || radius < 0.0)
        {
            return;
        }

        DrainPrewarmed();
        EnsurePrewarmWorker();
        BlockingCollection<long>? queue = _prewarmQueue;
        if (queue is null)
        {
            return;
        }

        int minX = CellX(east - radius), maxX = CellX(east + radius);
        int minY = CellY(north - radius), maxY = CellY(north + radius);
        for (int y = minY; y <= maxY; y++)
        {
            for (int x = minX; x <= maxX; x++)
            {
                long key = Key(x, y);
                if (!_catalog.ContainsKey(key))
                {
                    continue;
                }

                if (_loaded.ContainsKey(key))
                {
                    TouchLru(key);
                    continue;
                }

                if (!_queuedOrInFlight.Add(key))
                {
                    continue;
                }

                try
                {
                    if (!queue.TryAdd(key))
                    {
                        _queuedOrInFlight.Remove(key);
                    }
                }
                catch (Exception error) when (error is InvalidOperationException or ObjectDisposedException)
                {
                    _queuedOrInFlight.Remove(key);
                    return;
                }
            }
        }
    }

    /// <summary>
    /// Adopts completed background-prewarmed cells into the main-thread LRU in O(1)
    /// per cell. Safe to call every physics tick (zero allocations when empty).
    /// </summary>
    public void DrainPrewarmed()
    {
        if (_completedPrewarm.IsEmpty)
        {
            return;
        }

        while (_completedPrewarm.TryDequeue(out (long Key, ObstacleIndex? Index) item))
        {
            _queuedOrInFlight.Remove(item.Key);
            if (item.Index is not null && !_loaded.ContainsKey(item.Key))
            {
                Remember(item.Key, item.Index);
            }
        }
    }

    public void Dispose()
    {
        if (_disposed)
        {
            return;
        }

        _disposed = true;
        BlockingCollection<long>? queue = _prewarmQueue;
        Thread? worker = _prewarmWorker;
        _prewarmQueue = null;
        _prewarmWorker = null;

        if (queue is not null)
        {
            try
            {
                queue.CompleteAdding();
            }
            catch (ObjectDisposedException)
            {
            }
        }

        worker?.Join(TimeSpan.FromSeconds(2));
        queue?.Dispose();
    }

    public bool Intersects(Vec3 point)
    {
        IBuildingDamageReader? reader = DamageReader;
        if (reader is null)
        {
            if (_landmarks.Intersects(point))
            {
                return true;
            }

            int x = CellX(point.X), y = CellY(point.Y);
            long key = Key(x, y);
            if (!_catalog.ContainsKey(key))
            {
                return false;
            }

            return Cell(key).Intersects(point);
        }

        if (_landmarks.Intersects(point.X, point.Y, point.Z, reader))
        {
            return true;
        }

        int cx = CellX(point.X), cy = CellY(point.Y);
        long cellKey = Key(cx, cy);
        if (!_catalog.ContainsKey(cellKey))
        {
            return false;
        }

        return Cell(cellKey).Intersects(point.X, point.Y, point.Z, reader);
    }

    public bool SegmentHits(Vec3 from, Vec3 to, out double t)
    {
        IBuildingDamageReader? reader = DamageReader;
        bool hit = reader is null
            ? _landmarks.SegmentHits(from, to, out double best)
            : _landmarks.SegmentHits(from, to, reader, out best);

        int minX = CellX(DeterministicMath.Min(from.X, to.X));
        int maxX = CellX(DeterministicMath.Max(from.X, to.X));
        int minY = CellY(DeterministicMath.Min(from.Y, to.Y));
        int maxY = CellY(DeterministicMath.Max(from.Y, to.Y));
        for (int y = minY; y <= maxY; y++)
        {
            for (int x = minX; x <= maxX; x++)
            {
                long key = Key(x, y);
                if (!_catalog.ContainsKey(key))
                {
                    continue;
                }

                bool cellHit = reader is null
                    ? Cell(key).SegmentHits(from, to, out double candidate)
                    : Cell(key).SegmentHits(from, to, reader, out candidate);
                if (cellHit && (!hit || candidate < best))
                {
                    best = candidate;
                    hit = true;
                }
            }
        }

        t = hit ? best : 0.0;
        return hit;
    }

    public bool SegmentHitsBox(Vec3 from, Vec3 to, out double t, out ObstacleBox hitBox)
    {
        IBuildingDamageReader? reader = DamageReader;
        bool hit = _landmarks.SegmentHitsBox(from, to, reader, out double best, out ObstacleBox bestBox);

        int minX = CellX(DeterministicMath.Min(from.X, to.X));
        int maxX = CellX(DeterministicMath.Max(from.X, to.X));
        int minY = CellY(DeterministicMath.Min(from.Y, to.Y));
        int maxY = CellY(DeterministicMath.Max(from.Y, to.Y));
        for (int y = minY; y <= maxY; y++)
        {
            for (int x = minX; x <= maxX; x++)
            {
                long key = Key(x, y);
                if (!_catalog.ContainsKey(key))
                {
                    continue;
                }

                if (Cell(key).SegmentHitsBox(from, to, reader, out double candidate, out ObstacleBox box)
                    && (!hit || candidate < best))
                {
                    best = candidate;
                    bestBox = box;
                    hit = true;
                }
            }
        }

        t = hit ? best : 0.0;
        hitBox = hit ? bestBox : default;
        return hit;
    }

    /// <summary>
    /// Zero-allocation radius/OBB query across landmarks and all structure cells within
    /// <paramref name="maxRadius"/> metres of <paramref name="centre"/> (spec 0022 D2.1/D2.2).
    /// Call <see cref="Prewarm"/> around active combat zones to keep the simulation tick free of I/O.
    /// </summary>
    public int QueryRadius(Vec3 centre, double maxRadius, Span<ObstacleRadiusHit> results) =>
        QueryRadius(centre, maxRadius, 1.0, results);

    public int QueryRadius(
        Vec3 centre,
        double maxRadius,
        double horizontalScale,
        Span<ObstacleRadiusHit> results)
    {
        if (results.Length == 0 || !double.IsFinite(maxRadius) || maxRadius < 0.0
            || !double.IsFinite(horizontalScale) || !(horizontalScale > 0.0))
        {
            return 0;
        }

        IBuildingDamageReader? reader = DamageReader;
        int written = _landmarks.QueryRadius(centre, maxRadius, horizontalScale, results, reader);
        if (written >= results.Length)
        {
            return written;
        }

        double searchRadius = horizontalScale > 1.0 ? maxRadius * horizontalScale : maxRadius;
        int minX = CellX(centre.X - searchRadius);
        int maxX = CellX(centre.X + searchRadius);
        int minY = CellY(centre.Y - searchRadius);
        int maxY = CellY(centre.Y + searchRadius);
        for (int y = minY; y <= maxY; y++)
        {
            for (int x = minX; x <= maxX; x++)
            {
                long key = Key(x, y);
                if (!_catalog.ContainsKey(key))
                {
                    continue;
                }

                written += Cell(key).QueryRadius(
                    centre, maxRadius, horizontalScale, results[written..], reader);
                if (written >= results.Length)
                {
                    return written;
                }
            }
        }

        return written;
    }

    /// <summary>One line for the game/server log.</summary>
    public string Describe() =>
        $"Obstacles: {RegionCount} region(s) [{string.Join(", ", _regionOrder)}], "
        + $"{CatalogCells} cells indexed lazily, {_landmarkCount} landmark(s)";

    private ObstacleIndex Cell(long key)
    {
        DrainPrewarmed();
        if (_loaded.TryGetValue(key, out ObstacleIndex? index))
        {
            TouchLru(key);
            return index;
        }

        if (!_catalog.ContainsKey(key))
        {
            return ObstacleIndex.Empty;
        }

        ObstacleIndex built = BuildCell(key);
        Remember(key, built);
        return built;
    }

    private ObstacleIndex BuildCell(long key)
    {
        if (!_catalog.TryGetEntries(key, out ReadOnlySpan<CompactStructureCatalog.EntryRef> entries))
        {
            return ObstacleIndex.Empty;
        }

        int cellX = entries[0].X;
        int cellY = entries[0].Y;
        double originEast = cellX * CellSize;
        double originNorth = cellY * CellSize;
        var boxes = new List<ObstacleBox>();
        for (int i = 0; i < entries.Length; i++)
        {
            ref readonly CompactStructureCatalog.EntryRef entry = ref entries[i];
            string filePath = Path.Combine(
                _regionDirectories[entry.RegionIndex],
                _catalog.ResolveRelativePath(in entry, isBlock: false));
            StructureCell.Data data;
            try
            {
                data = StructureCell.Decode(File.ReadAllBytes(filePath));
            }
            catch (Exception error) when (error is IOException or InvalidDataException
                or UnauthorizedAccessException)
            {
                continue;
            }

            boxes.AddRange(StructureObstacles.FromCell(data, originEast, originNorth,
                _ground, _excluded, _buildingFilter));
        }

        return new ObstacleIndex(boxes.ToArray(), 32.0, cellX, cellY, originEast, originNorth, CellSize);
    }

    private void EnsurePrewarmWorker()
    {
        if (_prewarmQueue is not null || _disposed)
        {
            return;
        }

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

    private void TouchLru(long key)
    {
        if (_lruNodes.TryGetValue(key, out LinkedListNode<long>? node))
        {
            _lru.Remove(node);
            _lru.AddLast(node);
        }
    }

    private void Remember(long key, ObstacleIndex index)
    {
        _loaded[key] = index;
        LinkedListNode<long> node = _lru.AddLast(key);
        _lruNodes[key] = node;
        TrimLru();
    }

    private void TrimLru()
    {
        while (_lru.Count > _maxLoadedCells)
        {
            LinkedListNode<long>? first = _lru.First;
            if (first is null)
            {
                break;
            }

            _lru.RemoveFirst();
            _lruNodes.Remove(first.Value);
            _loaded.Remove(first.Value);
        }
    }

    private int CellX(double east) => (int)System.Math.Floor(east / CellSize);

    private int CellY(double north) => (int)System.Math.Floor(north / CellSize);

    private static long Key(int x, int y) => ((long)x << 32) ^ (uint)y;

    private static List<LandmarkDefinition> LoadLandmarks(Region region)
    {
        string path = Path.Combine(region.Directory, "landmarks.json");
        var list = new List<LandmarkDefinition>();
        if (!File.Exists(path))
        {
            return list;
        }

        LandmarkFile? file;
        try
        {
            file = JsonSerializer.Deserialize<LandmarkFile>(File.ReadAllText(path),
                new JsonSerializerOptions { PropertyNameCaseInsensitive = true });
        }
        catch (JsonException)
        {
            return list;
        }
        catch (IOException)
        {
            return list;
        }
        catch (UnauthorizedAccessException)
        {
            return list;
        }

        if (file is null)
        {
            return list;
        }

        foreach (LandmarkEntry entry in file.Landmarks)
        {
            if (entry.Ring.Count < 3 || entry.Centre.Count < 2)
            {
                continue;
            }

            var ring = new double[entry.Ring.Count * 2];
            bool valid = true;
            for (int i = 0; i < entry.Ring.Count; i++)
            {
                if (entry.Ring[i].Length < 2)
                {
                    valid = false;
                    break;
                }

                ring[i * 2] = entry.Ring[i][0];
                ring[i * 2 + 1] = entry.Ring[i][1];
            }

            if (!valid)
            {
                continue;
            }

            list.Add(new LandmarkDefinition
            {
                Key = entry.Key,
                Id = entry.Id,
                Kind = entry.Kind,
                Style = entry.Style,
                HeightMeters = entry.HeightMeters,
                WestTowersMeters = entry.WestTowersMeters,
                CrossingMeters = entry.CrossingMeters,
                CrossingSpire = entry.CrossingSpire ?? true,
                WestSpire = entry.WestSpire ?? true,
                WestTowerSide = entry.WestTowerSide ?? "both",
                CrossingDome = entry.CrossingDome ?? false,
                KeepMeters = entry.KeepMeters,
                ChimneyMeters = entry.ChimneyMeters,
                WidthMeters = entry.WidthMeters,
                ShaftMeters = entry.ShaftMeters,
                Top = entry.Top ?? "spire",
                Chimneys = entry.Params?.Chimneys ?? 2,
                UpstreamDegrees = entry.Params?.UpstreamDeg,
                Spans = entry.Params?.Spans ?? 1,
                Towers = entry.Params?.Towers ?? 0,
                TowerMeters = entry.TowersMeters,
                RoofMeters = entry.Params?.RoofMeters,
                Bays = entry.Params?.Bays ?? 0,
                WaterDegrees = entry.Params?.WaterDeg,
                CentreEast = entry.Centre[0],
                CentreNorth = entry.Centre[1],
                Ring = ring,
            });
        }

        return list;
    }

    /// <summary>Registry ordering: every registry entry precedes the regions after it.</summary>
    private static List<Region> OrderRegions(List<Region> regions)
    {
        var byId = new Dictionary<string, Region>(StringComparer.Ordinal);
        foreach (Region region in regions)
        {
            byId[region.Id] = region;
        }

        var predecessors = new Dictionary<string, HashSet<string>>(StringComparer.Ordinal);
        foreach (Region region in regions)
        {
            predecessors[region.Id] = new HashSet<string>(StringComparer.Ordinal);
        }

        foreach (Region region in regions)
        {
            List<string> registry = region.Manifest.Registry;
            for (int i = 0; i < registry.Count; i++)
            {
                if (!byId.ContainsKey(registry[i]))
                {
                    continue;
                }

                for (int j = i + 1; j < registry.Count; j++)
                {
                    if (byId.ContainsKey(registry[j]))
                    {
                        predecessors[registry[j]].Add(registry[i]);
                    }
                }
            }
        }

        var ready = new SortedSet<string>(StringComparer.Ordinal);
        foreach (Region region in regions)
        {
            if (predecessors[region.Id].Count == 0)
            {
                ready.Add(region.Id);
            }
        }

        var ordered = new List<Region>(regions.Count);
        var done = new HashSet<string>(StringComparer.Ordinal);
        while (done.Count < regions.Count)
        {
            if (ready.Count == 0)
            {
                var remaining = new SortedSet<string>(StringComparer.Ordinal);
                foreach (Region region in regions)
                {
                    if (!done.Contains(region.Id))
                    {
                        remaining.Add(region.Id);
                    }
                }

                foreach (string id in remaining)
                {
                    done.Add(id);
                    ordered.Add(byId[id]);
                }

                break;
            }

            string next = ready.Min!;
            ready.Remove(next);
            done.Add(next);
            ordered.Add(byId[next]);
            foreach (Region region in regions)
            {
                if (!done.Contains(region.Id) && predecessors[region.Id].Remove(next)
                    && predecessors[region.Id].Count == 0)
                {
                    ready.Add(region.Id);
                }
            }
        }

        return ordered;
    }

    private static ulong ComputeSourcePinFingerprint(
        Dictionary<string, Region> regions,
        Dictionary<string, List<ulong>> regionLandmarkKeys)
    {
        const ulong fnvOffset = 1469598103934665603UL;
        const ulong fnvPrime = 1099511628211UL;

        static ulong MixU64(ulong h, ulong v) => (h ^ v) * fnvPrime;
        static ulong MixStr(ulong h, string? s)
        {
            h = MixU64(h, 0xFFUL);
            if (string.IsNullOrEmpty(s))
            {
                return h;
            }

            for (int i = 0; i < s.Length; i++)
            {
                h = (h ^ s[i]) * fnvPrime;
            }

            return h;
        }

        var ids = new List<string>(regions.Keys);
        ids.Sort(StringComparer.Ordinal);

        ulong hash = fnvOffset;
        hash = MixU64(hash, (ulong)ids.Count);

        for (int i = 0; i < ids.Count; i++)
        {
            string id = ids[i];
            Region region = regions[id];
            Manifest m = region.Manifest;

            hash = MixStr(hash, id);
            hash = MixStr(hash, m.Era);
            hash = MixU64(hash, (ulong)(uint)m.Year);

            if (m.Sources?.Osm is { Count: > 0 } osmList)
            {
                var osmPairs = new List<(string Region, string Sha)>(osmList.Count);
                for (int j = 0; j < osmList.Count; j++)
                {
                    osmPairs.Add((osmList[j].Region ?? "", osmList[j].Sha256 ?? ""));
                }

                osmPairs.Sort(static (a, b) =>
                {
                    int cmp = StringComparer.Ordinal.Compare(a.Region, b.Region);
                    return cmp != 0 ? cmp : StringComparer.Ordinal.Compare(a.Sha, b.Sha);
                });

                hash = MixU64(hash, (ulong)osmPairs.Count);
                for (int j = 0; j < osmPairs.Count; j++)
                {
                    hash = MixStr(hash, osmPairs[j].Region);
                    hash = MixStr(hash, osmPairs[j].Sha);
                }
            }
            else
            {
                hash = MixU64(hash, 0UL);
            }

            if (m.Sources?.Ghsl is { } ghsl)
            {
                hash = MixStr(hash, ghsl.Product);
                hash = MixStr(hash, ghsl.Version);
                if (ghsl.Sha256 is { Count: > 0 } tiles)
                {
                    var tileKeys = new List<string>(tiles.Keys);
                    tileKeys.Sort(StringComparer.Ordinal);
                    hash = MixU64(hash, (ulong)tileKeys.Count);
                    for (int j = 0; j < tileKeys.Count; j++)
                    {
                        hash = MixStr(hash, tileKeys[j]);
                        hash = MixStr(hash, tiles[tileKeys[j]]);
                    }
                }
                else
                {
                    hash = MixU64(hash, 0UL);
                }
            }
            else
            {
                hash = MixU64(hash, 0UL);
            }

            if (regionLandmarkKeys.TryGetValue(id, out List<ulong>? lmKeys))
            {
                hash = MixU64(hash, (ulong)lmKeys.Count);
                for (int j = 0; j < lmKeys.Count; j++)
                {
                    hash = MixU64(hash, lmKeys[j]);
                }
            }
            else
            {
                hash = MixU64(hash, 0UL);
            }
        }

        return hash;
    }
}
