using System;
using System.Collections.Generic;
using System.IO;
using System.IO.Compression;
using System.Text.Json;
using System.Threading;
using System.Threading.Tasks;
using Godot;
using IronSkies.FlightModel.World;
using static IronSkies.Game.World.GlobeGeodesy;
using FileAccess = Godot.FileAccess;

namespace IronSkies.Game.World;

internal sealed partial class GeodeticTerrain : ITerrainSource, IGeodeticHeightBounds
{
    private const string EuropeResourceDirectory = "res://assets/terrain/europe-geodetic-1944";
    private const string EuropeUserDirectory = "user://terrain/europe-geodetic-1944";
    private const string SolomonsResourceDirectory = "res://assets/terrain/solomons-geodetic-1942";
    private const string SolomonsUserDirectory = "user://terrain/solomons-geodetic-1942";
    internal const double FallbackHeightMeters = -10.0;
    internal const double BoundaryFeatherDeg = 0.15;
    internal const string EmptyGlobeOceanFlag = "--empty-globe-ocean";
    internal const int Fine = 1200, Mid = 300, Coarse = 75;
    internal const int ServerSharedFineCapacity = 24;
    internal const int ServerSharedMidCapacity = 64;
    internal const int ServerSharedInset30Capacity = 16;

    /// <summary>Wraps an integer degree longitude into <c>[-180, 179]</c>.</summary>
    internal static int WrapLonDeg(int w) => ((w + 180) % 360 + 360) % 360 - 180;

    internal readonly record struct Key(int West, int South);
    internal readonly record struct Bounds(int West, int South, int East, int North)
    {
        internal bool WrapsAntimeridian => West > East;
        internal int SpanLonDeg => West < East ? East - West : East - West + 360;

        internal bool Contains(Key key)
        {
            if (key.South < South || key.South >= North)
                return false;
            int w = WrapLonDeg(key.West);
            return West < East ? w >= West && w < East : w >= West || w < East;
        }
    }

    internal sealed record Catalog(int Version, int[] Bounds, string Quarter, string Dem, int[][]? Pages = null)
    {
        internal string Directory { get; private init; } = "";
        internal string TheatreId { get; private init; } = TheatreCatalog.EuropeId;
        internal IReadOnlySet<Key>? PageSet { get; private init; }

        internal static Catalog ParseJson(string json, string directory, string theatreId, string pathLabel)
        {
            var manifest = JsonSerializer.Deserialize<Catalog>(json,
                new JsonSerializerOptions { PropertyNameCaseInsensitive = true });
            if (manifest is null || manifest.Bounds is not { Length: 4 })
                throw new InvalidDataException($"Invalid geodetic terrain catalog: {pathLabel}");

            int w = manifest.Bounds[0], s = manifest.Bounds[1], e = manifest.Bounds[2], n = manifest.Bounds[3];
            if (manifest.Version == 1)
            {
                if (w < -180 || s < -80 || e > 180 || n > 84 || w >= e || s >= n
                    || !string.Equals(manifest.Quarter, "2024/Q3", StringComparison.Ordinal)
                    || !string.Equals(manifest.Dem, "copernicus-glo90", StringComparison.Ordinal))
                    throw new InvalidDataException($"Invalid geodetic terrain catalog: {pathLabel}");
                return manifest with { Directory = directory, TheatreId = theatreId, PageSet = null };
            }

            if (manifest.Version == 2)
            {
                if (w < -180 || w > 180 || e < -180 || e > 180 || w == e
                    || s < -90 || n > 90 || s >= n
                    || string.IsNullOrWhiteSpace(manifest.Quarter)
                    || !string.Equals(manifest.Dem, "copernicus-glo90", StringComparison.Ordinal))
                    throw new InvalidDataException($"Invalid geodetic terrain catalog v2: {pathLabel}");

                HashSet<Key>? pageSet = null;
                if (manifest.Pages is not null)
                {
                    pageSet = new HashSet<Key>(manifest.Pages.Length);
                    foreach (int[] entry in manifest.Pages)
                    {
                        if (entry is not { Length: 2 } || entry[1] < -90 || entry[1] >= 90)
                            throw new InvalidDataException($"Invalid sparse page entry in catalog: {pathLabel}");
                        pageSet.Add(new Key(WrapLonDeg(entry[0]), entry[1]));
                    }
                }
                return manifest with { Directory = directory, TheatreId = theatreId, PageSet = pageSet };
            }

            throw new InvalidDataException($"Unsupported geodetic terrain catalog version {manifest.Version}: {pathLabel}");
        }

        internal static Catalog? Load(string theatreId = TheatreCatalog.EuropeId)
        {
            bool isSolomons = string.Equals(theatreId, TheatreCatalog.SolomonsId, StringComparison.OrdinalIgnoreCase);
            string userDir = isSolomons ? SolomonsUserDirectory : EuropeUserDirectory;
            string resDir = isSolomons ? SolomonsResourceDirectory : EuropeResourceDirectory;
            string directory = FileAccess.FileExists($"{userDir}/catalog.json") ? userDir : resDir;
            string path = $"{directory}/catalog.json";
            if (!FileAccess.FileExists(path))
                return null;
            return ParseJson(
                FileAccess.GetFileAsString(path),
                directory,
                isSolomons ? TheatreCatalog.SolomonsId : TheatreCatalog.EuropeId,
                path);
        }

        internal Bounds Extent => new(Bounds[0], Bounds[1], Bounds[2], Bounds[3]);

        internal bool HasPage(Key key)
        {
            var canonical = new Key(WrapLonDeg(key.West), key.South);
            return Extent.Contains(canonical) && (PageSet is null || PageSet.Contains(canonical));
        }
    }

    private sealed class Cache(string directory, int capacity, Func<Key, string>? directoryResolver = null)
    {
        private sealed class Entry(short[] data, long lastUsed, short maxHeight)
        {
            public readonly short[] Data = data;
            public readonly short MaxHeight = maxHeight;
            public long LastUsed = lastUsed;
        }

        private readonly Dictionary<Key, Entry> _entries = new();
        private readonly ReaderWriterLockSlim _lock = new();
        private long _clock;

        internal bool TryGetCachedMaxHeight(Key key, out short maxHeight)
        {
            _lock.EnterReadLock();
            try
            {
                if (_entries.TryGetValue(key, out Entry? cached))
                {
                    maxHeight = cached.MaxHeight;
                    return true;
                }
            }
            finally
            {
                _lock.ExitReadLock();
            }

            maxHeight = 0;
            return false;
        }

        internal int Count
        {
            get
            {
                _lock.EnterReadLock();
                try { return _entries.Count; }
                finally { _lock.ExitReadLock(); }
            }
        }

        internal short[] Get(Key key, int density)
        {
            _lock.EnterReadLock();
            try
            {
                if (_entries.TryGetValue(key, out Entry? cached))
                {
                    long now = Volatile.Read(ref _clock);
                    if (Volatile.Read(ref cached.LastUsed) != now)
                        Volatile.Write(ref cached.LastUsed, now);
                    return cached.Data;
                }
            }
            finally
            {
                _lock.ExitReadLock();
            }

            using PerfTrace.MainSpan span = PerfTrace.LoadSpan("height-page-load");
            var data = GC.AllocateUninitializedArray<short>((density + 1) * (density + 1));
            string pageDir = directoryResolver is not null ? directoryResolver(key) : directory;
            string path = $"{pageDir}/h{density}/{key.West}_{key.South}.bin";
            string global = ProjectSettings.GlobalizePath(path);
            byte[] compressed = !string.IsNullOrEmpty(global)
                && !global.StartsWith("res://", StringComparison.Ordinal)
                && File.Exists(global)
                ? File.ReadAllBytes(global)
                : FileAccess.GetFileAsBytes(path);
            if (compressed.Length == 0)
                throw new InvalidDataException($"Missing geodetic height page: {path}");
            using var stream = new ZLibStream(new MemoryStream(compressed, writable: false), CompressionMode.Decompress);
            stream.ReadExactly(System.Runtime.InteropServices.MemoryMarshal.AsBytes(data.AsSpan()));
            if (stream.ReadByte() != -1)
                throw new InvalidDataException($"Oversized geodetic height page: {path}");

            short maxHeight = short.MinValue;
            for (int i = 0; i < data.Length; i++)
            {
                if (data[i] > maxHeight)
                    maxHeight = data[i];
            }

            _lock.EnterWriteLock();
            try
            {
                if (_entries.TryGetValue(key, out Entry? duplicate))
                    return duplicate.Data;
                while (_entries.Count >= capacity)
                {
                    Key victim = default;
                    long oldest = long.MaxValue;
                    bool found = false;
                    foreach ((Key k, Entry e) in _entries)
                    {
                        long used = Volatile.Read(ref e.LastUsed);
                        if (used < oldest)
                        {
                            oldest = used;
                            victim = k;
                            found = true;
                        }
                    }
                    if (!found)
                        break;
                    _entries.Remove(victim);
                }
                _entries.Add(key, new Entry(data, Interlocked.Increment(ref _clock), maxHeight));
                return data;
            }
            finally
            {
                _lock.ExitWriteLock();
            }
        }
    }

    private readonly Cache _fine, _mid, _coarse;
    private readonly Heightmap? _normandy;
    private readonly Catalog _primaryCatalog;
    private readonly IReadOnlyList<PackMount> _packs;
    private readonly Bounds _extent;
    private readonly GlobalBaseDem? _baseDem;
    private readonly bool _allowBaseDemFallback;
    internal string Directory { get; }
    private readonly TiledDetailTerrain? _inset30;
    private readonly bool _authoritative;
    private double _lastInsetPrefetchEast = double.NaN;
    private double _lastInsetPrefetchNorth = double.NaN;
    private int _insetPrefetchBusy;

    internal GeodeticTerrain(TerrainMeta meta, Catalog catalog, Heightmap? normandy, bool authoritative)
        : this(meta, catalog, normandy, authoritative,
            fineCapacity: authoritative ? 4 : 32,
            midCapacity: 64,
            inset30Capacity: authoritative ? 4 : 12)
    {
    }

    internal GeodeticTerrain(
        TerrainMeta meta,
        Catalog catalog,
        Heightmap? normandy,
        bool authoritative,
        int fineCapacity,
        int midCapacity,
        int inset30Capacity,
        IReadOnlyList<PackMount>? packs = null,
        GlobalBaseDem? baseDem = null,
        bool allowBaseDemFallback = true)
    {
        if (!BitConverter.IsLittleEndian)
            throw new PlatformNotSupportedException("Geodetic terrain requires a little-endian host.");
        Meta = meta;
        _primaryCatalog = catalog;
        _packs = packs ?? Array.Empty<PackMount>();
        _extent = catalog.Extent;
        _normandy = normandy;
        _authoritative = authoritative;
        _baseDem = baseDem;
        _allowBaseDemFallback = allowBaseDemFallback;
        Directory = !string.IsNullOrEmpty(catalog.Directory)
            ? catalog.Directory
            : (_packs.Count > 0 ? _packs[0].Directory : "");
        Func<Key, string>? resolver = _packs.Count > 0
            ? key => ResolveDirectoryForPage(key) ?? Directory
            : null;
        _fine = new(Directory, Math.Max(1, fineCapacity), resolver);
        _mid = new(Directory, Math.Max(1, midCapacity), resolver);
        _coarse = new(Directory, 240, resolver);
        if (normandy is not null)
        {
            string tiles = TheatreCatalog.Directory(TheatreCatalog.Tiles30Id);
            if (FileAccess.FileExists($"{tiles}/catalog.json"))
                _inset30 = new TiledDetailTerrain(this, tiles, full: true, capacity: Math.Max(1, inset30Capacity));
        }
    }

    /// <summary>
    /// Creates one shared, thread-safe dedicated-server <see cref="GeodeticTerrain"/> with
    /// AO-sized bounded caches (mid=64 ~11.5 MiB, fine=24 ~69 MiB, inset30=16 ~144 MiB,
    /// total decoded terrain RAM strictly &lt;= 250 MiB regardless of player count; ADR-0066 Pillar 1).
    /// </summary>
    internal static GeodeticTerrain CreateServerShared(
        TerrainMeta meta,
        Catalog catalog,
        Heightmap? normandy,
        GlobalBaseDem? baseDem = null,
        bool allowBaseDemFallback = true) =>
        new(meta, catalog, normandy, authoritative: true,
            fineCapacity: ServerSharedFineCapacity,
            midCapacity: ServerSharedMidCapacity,
            inset30Capacity: ServerSharedInset30Capacity,
            packs: null,
            baseDem: baseDem,
            allowBaseDemFallback: allowBaseDemFallback);

    public TerrainMeta Meta { get; }
    // The projected mesh lattice is independent of the catalog footprint.
    public double HalfExtent => 5_000_000;
    public int Width => _extent.SpanLonDeg * Fine + 1;
    public int Height => (_extent.North - _extent.South) * Fine + 1;
    public double Spacing => 90;
    public IReadOnlyList<TerrainLayer> Layers => Array.Empty<TerrainLayer>();
    internal Bounds Extent => _extent;
    internal string Residency => FormattableString.Invariant(
        $"height pages fine/mid/coarse={_fine.Count}/{_mid.Count}/{_coarse.Count} decodedMiB={(
            Bytes(_fine, Fine) + Bytes(_mid, Mid) + Bytes(_coarse, Coarse)) / 1048576d:F2} UTM30={_inset30?.ResidentTileCount ?? 0}/{_inset30?.ResidentMegabytes ?? 0:F2}MiB");

    private static long Bytes(Cache cache, int density) => cache.Count * (density + 1L) * (density + 1) * 2;
    private Cache Level(int density) => density == Fine ? _fine : density == Mid ? _mid : _coarse;
    internal Geodetic AtGrid(double east, double north) =>
        Unproject(Meta.Origin.Easting + east, Meta.Origin.Northing + north);

    internal static Key PageAt(Geodetic p) =>
        new(WrapLonDeg((int)Math.Floor(p.Longitude / Degrees)), Math.Clamp((int)Math.Floor(p.Latitude / Degrees), -90, 89));

    public double HeightAt(double east, double north) => HeightAt(east, north, Fine, includeInset30: true);

    internal double HeightAtMid(double east, double north) => HeightAt(east, north, Mid, includeInset30: false);

    internal double HeightAt(double east, double north, int density) =>
        HeightAt(east, north, density, includeInset30: density == Fine);

    /// <summary>
    /// Fast direct WGS84 (lat/lon degrees) elevation sample bypassing UTM30 projection,
    /// used off-thread by the military navigation chart rasterizer across Europe &amp; North Africa.
    /// </summary>
    internal double HeightAtLatLon(double latDeg, double lonDeg, int density = Coarse)
    {
        if (!double.IsFinite(latDeg) || !double.IsFinite(lonDeg))
            return FallbackHeightMeters;

        double lat = Math.Clamp(latDeg, -90.0, 90.0);
        double wrappedLon = (((lonDeg + 180.0) % 360.0) + 360.0) % 360.0 - 180.0;
        if (wrappedLon >= 180.0)
            wrappedLon -= 360.0;

        int keyWest = WrapLonDeg((int)Math.Floor(wrappedLon));
        int keySouth = Math.Clamp((int)Math.Floor(lat), -90, 89);
        if (_packs.Count == 0 && _primaryCatalog.Version == 1 && !_extent.WrapsAntimeridian
            && wrappedLon == _extent.East)
        {
            keyWest = _extent.East - 1;
        }
        if (_packs.Count == 0 && lat == _extent.North && lat < 90.0)
        {
            keySouth = _extent.North - 1;
        }

        var key = new Key(keyWest, keySouth);
        if (!HasPage(key))
            return SampleFallbackMsl(lat, wrappedLon);

        short[] page = Level(density).Get(key, density);
        double lonOffset = wrappedLon - key.West;
        if (lonOffset < 0.0) lonOffset += 360.0;
        if (lonOffset > 1.0 && lonOffset >= 359.0) lonOffset -= 360.0;
        double x = Math.Clamp(lonOffset * density, 0.0, density - 1e-6);
        double y = Math.Clamp((key.South + 1 - lat) * density, 0.0, density - 1e-6);
        int i = Math.Min((int)x, density - 1);
        int j = Math.Min((int)y, density - 1);
        int k = j * (density + 1) + i;
        double top = page[k] + (page[k + 1] - page[k]) * (x - i);
        k += density + 1;
        double bottom = page[k] + (page[k + 1] - page[k]) * (x - i);
        double height = top + (bottom - top) * (y - j);
        return FeatherTowardFallback(key, lat, wrappedLon, height);
    }

    /// <summary>
    /// Returns a conservative MSL elevation upper bound (metres) covering the 3x3 1-degree
    /// neighborhood (&gt;= 70 km radius) around <paramref name="anchor"/> using only already-cached
    /// pages (zero disk I/O). Falls back to a safe continental Europe ceiling (5,800 m MSL) if any
    /// in-extent neighbor page is not resident yet.
    /// </summary>
    private bool TryGetPageMslUpperBound(Key key, out double mslUpper)
    {
        var canonical = new Key(WrapLonDeg(key.West), key.South);
        if (!HasPage(canonical))
        {
            mslUpper = 0.0;
            return true;
        }

        if (_mid.TryGetCachedMaxHeight(canonical, out short midMax))
        {
            mslUpper = midMax + 450.0;
            return true;
        }

        if (_fine.TryGetCachedMaxHeight(canonical, out short fineMax))
        {
            mslUpper = fineMax + 250.0;
            return true;
        }

        if (_coarse.TryGetCachedMaxHeight(canonical, out short coarseMax))
        {
            mslUpper = coarseMax + 1100.0;
            return true;
        }

        mslUpper = 0.0;
        return false;
    }

    public double ComputeNeighborhoodMslUpperBound(double latitudeRad, double longitudeRad)
    {
        var center = new Key((int)Math.Floor(longitudeRad / Degrees), (int)Math.Floor(latitudeRad / Degrees));
        double maxMsl = 0.0;
        for (int dy = -1; dy <= 1; dy++)
        {
            for (int dx = -1; dx <= 1; dx++)
            {
                var key = new Key(center.West + dx, center.South + dy);
                if (!TryGetPageMslUpperBound(key, out double pageMax))
                {
                    return 5800.0;
                }

                maxMsl = Math.Max(maxMsl, pageMax);
            }
        }

        // Cover Normandy heightmap inlay peak (~417 m) plus margin when within inlay neighborhood.
        if (_normandy is not null && center.West >= -3 && center.West <= 2 && center.South >= 47 && center.South <= 51)
        {
            maxMsl = Math.Max(maxMsl, 550.0);
        }

        return maxMsl;
    }

    /// <summary>
    /// Computes a tight conservative MSL upper bound valid within <paramref name="safeRadiusMeters"/>
    /// around (<paramref name="latitudeRad"/>, <paramref name="longitudeRad"/>) using only already
    /// cached pages (zero disk I/O). Unlike the 3x3-all-or-nothing bound, this stays tight even when
    /// only the aircraft's current 1-degree page is resident (e.g. non-ops globe flights), shrinking
    /// <paramref name="safeRadiusMeters"/> to the distance to the nearest unloaded neighbor boundary.
    /// </summary>
    public double ComputeLocalMslUpperBound(
        double latitudeRad, double longitudeRad, out double safeRadiusMeters)
    {
        double latDeg = latitudeRad / Degrees;
        double lonDeg = longitudeRad / Degrees;
        int west = (int)Math.Floor(lonDeg);
        int south = (int)Math.Floor(latDeg);
        var center = new Key(west, south);

        if (!TryGetPageMslUpperBound(center, out double maxMsl))
        {
            safeRadiusMeters = 50_000.0;
            return 5800.0;
        }

        double safeRadius = 50_000.0;
        double cosLat = Math.Max(0.1, Math.Cos(latitudeRad));
        double distSouth = (latDeg - south) * 110_500.0;
        double distNorth = (south + 1.0 - latDeg) * 110_500.0;
        double distWest = (lonDeg - west) * 111_000.0 * cosLat;
        double distEast = (west + 1.0 - lonDeg) * 111_000.0 * cosLat;

        for (int dy = -1; dy <= 1; dy++)
        {
            for (int dx = -1; dx <= 1; dx++)
            {
                if (dx == 0 && dy == 0)
                {
                    continue;
                }

                var key = new Key(west + dx, south + dy);
                if (TryGetPageMslUpperBound(key, out double pageMax))
                {
                    maxMsl = Math.Max(maxMsl, pageMax);
                }
                else
                {
                    double ex = dx < 0 ? distWest : dx > 0 ? distEast : 0.0;
                    double ey = dy < 0 ? distSouth : dy > 0 ? distNorth : 0.0;
                    double dist = Math.Sqrt(ex * ex + ey * ey) - 1000.0;
                    if (dist < safeRadius)
                    {
                        safeRadius = dist;
                    }
                }
            }
        }

        if (_normandy is not null && west >= -3 && west <= 2 && south >= 47 && south <= 51)
        {
            maxMsl = Math.Max(maxMsl, 550.0);
        }

        if (safeRadius < 500.0)
        {
            safeRadiusMeters = 50_000.0;
            return 5800.0;
        }

        safeRadiusMeters = safeRadius;
        return maxMsl;
    }

    /// <summary>
    /// Warms uncarved <see cref="Mid"/> (300x300) pages covering a theatre operation's AO bounds
    /// once at startup or rotation (~2-5 MiB for a 200-350 km box, strictly capped to cache capacity).
    /// </summary>
    internal int WarmMidBounds(double minLatDeg, double maxLatDeg, double minLonDeg, double maxLonDeg)
    {
        if (!double.IsFinite(minLatDeg) || !double.IsFinite(maxLatDeg)
            || !double.IsFinite(minLonDeg) || !double.IsFinite(maxLonDeg))
        {
            return 0;
        }

        int lat0 = Math.Max(-90, (int)Math.Floor(Math.Min(minLatDeg, maxLatDeg)));
        int lat1 = Math.Min(89, (int)Math.Floor(Math.Max(minLatDeg, maxLatDeg)));
        int lon0 = WrapLonDeg((int)Math.Floor(minLonDeg));
        int lon1 = WrapLonDeg((int)Math.Floor(maxLonDeg));
        int span = ((lon1 - lon0) % 360 + 360) % 360;
        int warmed = 0;
        for (int lat = lat0; lat <= lat1 && warmed < ServerSharedMidCapacity; lat++)
        {
            for (int step = 0; step <= span && warmed < ServerSharedMidCapacity; step++)
            {
                var key = new Key(WrapLonDeg(lon0 + step), lat);
                if (HasPage(key))
                {
                    _mid.Get(key, Mid);
                    warmed++;
                }
            }
        }
        return warmed;
    }

    internal double HeightAt(double east, double north, int density, bool includeInset30)
    {
        double inset = _normandy is not null
            ? _normandy.HalfExtent - Math.Max(Math.Abs(east), Math.Abs(north))
            : -1.0;
        const double feather = 2_000;
        if (_normandy is not null && inset >= feather)
            return _normandy.HeightAt(east, north);
        if (!TryUnproject(Meta.Origin.Easting + east, Meta.Origin.Northing + north, out Geodetic p))
            return FallbackHeightMeters;
        double lon = p.Longitude / Degrees, lat = p.Latitude / Degrees;
        double wrappedLon = (((lon + 180.0) % 360.0) + 360.0) % 360.0 - 180.0;
        if (wrappedLon >= 180.0)
            wrappedLon -= 360.0;
        int keyWest = WrapLonDeg((int)Math.Floor(wrappedLon));
        int keySouth = Math.Clamp((int)Math.Floor(lat), -90, 89);
        if (_packs.Count == 0 && _primaryCatalog.Version == 1 && !_extent.WrapsAntimeridian
            && wrappedLon == _extent.East)
        {
            keyWest = _extent.East - 1;
        }
        if (_packs.Count == 0 && lat == _extent.North && lat < 90.0)
        {
            keySouth = _extent.North - 1;
        }
        var key = new Key(keyWest, keySouth);
        if (!HasPage(key))
            return SampleFallbackMsl(lat, wrappedLon);
        var (detail, weight) = includeInset30 && density == Fine && _inset30 is not null
            ? _inset30.SampleGlobeInset(east, north) : default;
        if (weight == 1 && inset <= 0)
            return detail;
        short[] page = Level(density).Get(key, density);
        double lonOffset = wrappedLon - key.West;
        if (lonOffset < 0.0) lonOffset += 360.0;
        if (lonOffset > 1.0 && lonOffset >= 359.0) lonOffset -= 360.0;
        double x = Math.Clamp(lonOffset * density, 0.0, density);
        double y = Math.Clamp((key.South + 1 - lat) * density, 0.0, density);
        int i = Math.Min((int)x, density - 1), j = Math.Min((int)y, density - 1);
        int k = j * (density + 1) + i;
        double top = page[k] + (page[k + 1] - page[k]) * (x - i);
        k += density + 1;
        double bottom = page[k] + (page[k + 1] - page[k]) * (x - i);
        double height = top + (bottom - top) * (y - j);
        height = FeatherTowardFallback(key, lat, wrappedLon, height);
        height += (detail - height) * weight;
        if (_normandy is null || inset <= 0)
            return height;
        double t = inset / feather;
        return height + (_normandy.HeightAt(east, north) - height) * (t * t * (3 - 2 * t));
    }

    internal void Prefetch(Key center, CancellationToken stop)
    {
        foreach (var (density, halfX, halfY) in new[] { (Fine, 1, 1), (Mid, 3, 2), (Coarse, 9, 5) })
        {
            for (int dy = -halfY; dy <= halfY; dy++)
            for (int dx = -halfX; dx <= halfX; dx++)
            {
                if (stop.IsCancellationRequested)
                    return;
                var key = new Key(WrapLonDeg(center.West + dx), center.South + dy);
                if (key.South >= -90 && key.South < 90 && HasPage(key))
                    Level(density).Get(key, density);
            }
        }

        if (_inset30 is not null && !stop.IsCancellationRequested
            && TryProject(Geodetic.FromDegrees(center.South + 0.5, center.West + 0.5), out Utm centerUtm))
        {
            _inset30.PrefetchGlobeInset(
                centerUtm.East - Meta.Origin.Easting,
                centerUtm.North - Meta.Origin.Northing,
                12_000.0,
                _authoritative ? 4 : 6,
                stop);
        }
    }

    internal void QueueInset30Prefetch(double east, double north, CancellationToken stop)
    {
        if (_inset30 is null || stop.IsCancellationRequested)
            return;

        double dx = east - _lastInsetPrefetchEast;
        double dy = north - _lastInsetPrefetchNorth;
        if (double.IsFinite(_lastInsetPrefetchEast) && dx * dx + dy * dy < 500.0 * 500.0)
            return;

        if (Volatile.Read(ref _insetPrefetchBusy) != 0)
            return;

        _lastInsetPrefetchEast = east;
        _lastInsetPrefetchNorth = north;

        int maxTiles = _authoritative ? 4 : 6;
        if (!_inset30.HasUncachedGlobeInsetTiles(east, north, InsetPrefetchRadiusM, maxTiles))
            return;

        if (Interlocked.CompareExchange(ref _insetPrefetchBusy, 1, 0) != 0)
            return;

        StartInsetPrefetch(_inset30, east, north, InsetPrefetchRadiusM, maxTiles, stop);
    }

    private const double InsetPrefetchRadiusM = 12_000.0;

    /// <summary>
    /// True when a ground query within <paramref name="reach"/> of the point needs no 30 m tile from disk.
    /// Otherwise a worker starts to load the missing tiles and the caller tries again later.
    /// </summary>
    internal bool PrepareNear(double east, double north, double reach)
    {
        const int maxTiles = 4;
        if (_inset30 is null || !_inset30.HasUncachedGlobeInsetTiles(east, north, reach, maxTiles))
            return true;

        if (Interlocked.CompareExchange(ref _insetPrefetchBusy, 1, 0) == 0)
            StartInsetPrefetch(_inset30, east, north, reach, maxTiles, CancellationToken.None);
        return false;
    }

    // Keeps the closure out of QueueInset30Prefetch, which runs on every focus update.
    private void StartInsetPrefetch(
        TiledDetailTerrain inset, double east, double north, double radius, int maxTiles, CancellationToken stop)
    {
        _ = Task.Run(() =>
        {
            try
            {
                inset.PrefetchGlobeInset(east, north, radius, maxTiles, stop);
            }
            catch (Exception error)
            {
                GD.PushWarning($"[geodetic] 30m inset prefetch failed: {error.Message}");
            }
            finally
            {
                Volatile.Write(ref _insetPrefetchBusy, 0);
            }
        });
    }
}
