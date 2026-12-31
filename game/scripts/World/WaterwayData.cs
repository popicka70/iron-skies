using System;
using System.Buffers;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.IO;
using System.Text.Json;
using System.Threading;
using System.Threading.Tasks;
using Godot;
using FileAccess = Godot.FileAccess;

namespace IronSkies.Game.World;

/// <summary>Optional local hydrography; one immutable tile is shared by the mesh and bed.</summary>
internal sealed class WaterwayData
{
    internal const int TileSize = 8000;
    internal const double MaxBankShoulder = 36;
    private const int CacheSize = 64;

    internal sealed class Tile
    {
        private const int BinSize = 250;
        private const int BinsPerSide = TileSize / BinSize;
        private readonly List<int>?[] _bins = new List<int>?[BinsPerSide * BinsPerSide];
        /// <summary>Bounds per triangle, a hair wide, to skip most of a bin without touching vertices.</summary>
        private readonly Bounds[] _bounds;

        private readonly record struct Bounds(float West, float East, float South, float North)
        {
            /// <summary>Squared distance from a point; zero inside.</summary>
            public double DistanceSquared(double east, double north)
            {
                double x = Math.Max(Math.Max(West - east, east - East), 0.0);
                double y = Math.Max(Math.Max(South - north, north - North), 0.0);
                return x * x + y * y;
            }
        }

        internal Vector3[] Vertices { get; }
        internal int[] Indices { get; }

        internal Tile(Vector3[] vertices, int[] indices)
        {
            Vertices = vertices;
            Indices = indices;
            _bounds = new Bounds[indices.Length / 3];
            for (int i = 0; i < indices.Length; i += 3)
            {
                Vector3 a = vertices[indices[i]], b = vertices[indices[i + 1]],
                    c = vertices[indices[i + 2]];
                const float slack = 0.01f;
                _bounds[i / 3] = new Bounds(
                    Math.Min(a.X, Math.Min(b.X, c.X)) - slack, Math.Max(a.X, Math.Max(b.X, c.X)) + slack,
                    -Math.Max(a.Z, Math.Max(b.Z, c.Z)) - slack, -Math.Min(a.Z, Math.Min(b.Z, c.Z)) + slack);
                int minX = Bin(Math.Min(a.X, Math.Min(b.X, c.X)) - MaxBankShoulder);
                int maxX = Bin(Math.Max(a.X, Math.Max(b.X, c.X)) + MaxBankShoulder);
                int minY = Bin(-Math.Max(a.Z, Math.Max(b.Z, c.Z)) - MaxBankShoulder);
                int maxY = Bin(-Math.Min(a.Z, Math.Min(b.Z, c.Z)) + MaxBankShoulder);
                for (int y = minY; y <= maxY; y++)
                for (int x = minX; x <= maxX; x++)
                    (_bins[y * BinsPerSide + x] ??= new List<int>()).Add(i);
            }
        }

        private static int Bin(double metres) =>
            Math.Clamp((int)(metres / BinSize), 0, BinsPerSide - 1);

        internal double SurfaceAt(double east, double north, ref double nearest)
        {
            List<int>? list = _bins[Bin(north) * BinsPerSide + Bin(east)];
            if (list is null)
                return double.NaN;
            double height = double.NaN;
            double best = nearest;
            foreach (int i in list)
            {
                if (_bounds[i / 3].DistanceSquared(east, north) > best)
                    continue;
                Vector3 a = Vertices[Indices[i]], b = Vertices[Indices[i + 1]],
                    c = Vertices[Indices[i + 2]];
                double dx = east - a.X, dn = north + a.Z;
                double bx = b.X - a.X, bn = a.Z - b.Z;
                double cx = c.X - a.X, cn = a.Z - c.Z;
                double determinant = bx * cn - bn * cx;
                if (determinant <= 0)
                    continue;
                double u = (dx * cn - dn * cx) / determinant;
                double v = (bx * dn - bn * dx) / determinant;
                if (u >= 0 && v >= 0 && u + v <= 1)
                {
                    nearest = 0;
                    return a.Y + u * (b.Y - a.Y) + v * (c.Y - a.Y);
                }
                if (best > 0)
                {
                    TestEdge(a, b);
                    TestEdge(b, c);
                    TestEdge(c, a);
                }
            }
            nearest = best;
            return height;

            void TestEdge(Vector3 a, Vector3 b)
            {
                double dx = east - a.X, dn = north + a.Z;
                double de = b.X - a.X, db = a.Z - b.Z;
                double t = Math.Clamp((dx * de + dn * db) / (de * de + db * db), 0, 1);
                double x = dx - t * de, y = dn - t * db;
                double distance = x * x + y * y;
                if (distance < best)
                {
                    best = distance;
                    height = a.Y + t * (b.Y - a.Y);
                }
            }
        }

        /// <summary>True when a water triangle's bounds meet the rectangle (tile coordinates).</summary>
        internal bool MayTouch(double minEast, double minNorth, double maxEast, double maxNorth)
        {
            for (int y = Bin(minNorth); y <= Bin(maxNorth); y++)
            for (int x = Bin(minEast); x <= Bin(maxEast); x++)
            {
                if (_bins[y * BinsPerSide + x] is not { } list)
                    continue;
                foreach (int i in list)
                {
                    Bounds b = _bounds[i / 3];
                    if (b.West <= maxEast && b.East >= minEast && b.South <= maxNorth && b.North >= minNorth)
                        return true;
                }
            }
            return false;
        }

        internal bool ContainsPoint(double east, double north)
        {
            if (east < 0.0 || east >= TileSize || north < 0.0 || north >= TileSize)
                return false;
            List<int>? list = _bins[Bin(north) * BinsPerSide + Bin(east)];
            if (list is null)
                return false;
            foreach (int i in list)
            {
                Vector3 a = Vertices[Indices[i]], b = Vertices[Indices[i + 1]],
                    c = Vertices[Indices[i + 2]];
                double dx = east - a.X, dn = north + a.Z;
                double bx = b.X - a.X, bn = a.Z - b.Z;
                double cx = c.X - a.X, cn = a.Z - c.Z;
                double determinant = bx * cn - bn * cx;
                if (determinant <= 0)
                    continue;
                double u = (dx * cn - dn * cx) / determinant;
                double v = (bx * dn - bn * dx) / determinant;
                if (u >= 0 && v >= 0 && u + v <= 1)
                    return true;
            }
            return false;
        }
    }

    private readonly Dictionary<Vector2I, string> _paths = new();
    private readonly HashSet<Vector2I> _inland = new();
    private readonly ConcurrentDictionary<Vector2I, CachedTile> _cache = new(); // read without a lock on every ground query
    private readonly ConcurrentDictionary<Vector2I, bool> _preparing = new();
    private readonly object _gate = new();
    private long _loads; // the clock of the cache: it advances with every loaded tile

    private sealed class CachedTile(Tile? tile, long lastUsed)
    {
        internal readonly Tile? Tile = tile;
        internal long LastUsed = lastUsed;
    }

    private sealed class ParsedWaterPack
    {
        public required string Id { get; init; }
        public required string Directory { get; init; }
        public required List<Vector2I> Tiles { get; init; }
        public required HashSet<Vector2I> Inland { get; init; }
        public required HashSet<Vector2I> Owned { get; init; }
        public HashSet<string>? ExistingFiles { get; init; }
        public int Outside { get; init; }
        public string? Error { get; init; }
    }

    internal static WaterwayData? Discover(ITerrainSource terrain)
    {
        TerrainMeta meta = terrain.Meta;
        if (meta.Id != TheatreCatalog.EuropeId)
            return null;
        var result = new WaterwayData();
        const string root = "res://assets/terrain";
        string[] directories = DirAccess.GetDirectoriesAt(root);
        Array.Sort(directories, StringComparer.Ordinal);

        var candidates = new List<(string Id, string Directory, string ManifestPath, string? GlobalDir, string? GlobalManifest, string? PckJson)>();
        foreach (string id in directories)
        {
            if (!id.StartsWith("water-", StringComparison.Ordinal))
                continue;
            string directory = $"{root}/{id}/water";
            string path = $"{directory}/manifest.json";
            if (!FileAccess.FileExists(path))
                continue;

            string globalManifest = ProjectSettings.GlobalizePath(path);
            if (!string.IsNullOrEmpty(globalManifest)
                && !globalManifest.StartsWith("res://", StringComparison.Ordinal)
                && File.Exists(globalManifest))
            {
                candidates.Add((id, directory, path, Path.GetDirectoryName(globalManifest), globalManifest, null));
            }
            else
            {
                candidates.Add((id, directory, path, null, null, FileAccess.GetFileAsString(path)));
            }
        }

        if (candidates.Count == 0)
            return null;

        double limit = Math.Ceiling(terrain.HalfExtent / TileSize);
        var parsed = new ParsedWaterPack?[candidates.Count];
        Parallel.For(0, candidates.Count, idx =>
        {
            (string id, string directory, string manifestPath, string? globalDir, string? globalManifest, string? pckJson) = candidates[idx];
            try
            {
                string json = globalManifest is not null ? File.ReadAllText(globalManifest) : pckJson!;
                using var doc = JsonDocument.Parse(json);
                JsonElement manifest = doc.RootElement;
                JsonElement origin = manifest.GetProperty("origin");
                if (manifest.GetProperty("version").GetInt32() != 1
                    || manifest.GetProperty("tileSize").GetInt32() != TileSize
                    || manifest.GetProperty("crs").GetString() != meta.Crs
                    || origin[0].GetDouble() != meta.Origin.Easting
                    || origin[1].GetDouble() != meta.Origin.Northing)
                {
                    parsed[idx] = new ParsedWaterPack
                    {
                        Id = id, Directory = directory,
                        Tiles = new(), Inland = new(), Owned = new(),
                        Error = $"Water: incompatible pack {manifestPath}",
                    };
                    return;
                }

                var tiles = new List<Vector2I>();
                int outside = 0;
                foreach (JsonElement tile in manifest.GetProperty("tiles").EnumerateArray())
                {
                    Vector2I key = new(tile[0].GetInt32(), tile[1].GetInt32());
                    if (key.X < -limit || key.X >= limit || key.Y < -limit || key.Y >= limit)
                    {
                        outside++;
                        continue;
                    }
                    tiles.Add(key);
                }

                var inland = new HashSet<Vector2I>();
                if (manifest.TryGetProperty("inlandTiles", out JsonElement noSea))
                    foreach (JsonElement tile in noSea.EnumerateArray())
                        inland.Add(new Vector2I(tile[0].GetInt32(), tile[1].GetInt32()));
                var owned = new HashSet<Vector2I>();
                if (manifest.TryGetProperty("ownedTiles", out JsonElement ownedTiles))
                    foreach (JsonElement tile in ownedTiles.EnumerateArray())
                        owned.Add(new Vector2I(tile[0].GetInt32(), tile[1].GetInt32()));

                HashSet<string>? existingFiles = null;
                if (globalDir is not null && Directory.Exists(globalDir))
                {
                    existingFiles = new HashSet<string>(StringComparer.Ordinal);
                    foreach (string fullFile in Directory.EnumerateFiles(globalDir, "*.water"))
                    {
                        existingFiles.Add(Path.GetFileName(fullFile));
                    }
                }

                parsed[idx] = new ParsedWaterPack
                {
                    Id = id,
                    Directory = directory,
                    Tiles = tiles,
                    Inland = inland,
                    Owned = owned,
                    ExistingFiles = existingFiles,
                    Outside = outside,
                };
            }
            catch (Exception error) when (error is JsonException or InvalidOperationException
                or KeyNotFoundException or FormatException or IndexOutOfRangeException or IOException)
            {
                parsed[idx] = new ParsedWaterPack
                {
                    Id = id, Directory = directory,
                    Tiles = new(), Inland = new(), Owned = new(),
                    Error = $"Water: invalid manifest {manifestPath}: {error.Message}",
                };
            }
        });

        var priorities = new Dictionary<Vector2I, int>();
        for (int i = 0; i < parsed.Length; i++)
        {
            ParsedWaterPack? pack = parsed[i];
            if (pack is null)
                continue;
            if (pack.Error is not null)
            {
                GD.PushError(pack.Error);
                continue;
            }
            if (pack.Outside > 0)
                GD.Print($"Water: {pack.Id} has {pack.Outside} tile(s) beyond this theatre's extent (globe only); skipped");

            foreach (Vector2I key in pack.Tiles)
            {
                string fileName = $"{key.X}_{key.Y}.water";
                string tilePath = $"{pack.Directory}/{fileName}";
                if (pack.ExistingFiles is not null && !pack.ExistingFiles.Contains(fileName))
                {
                    GD.PushError($"Water: missing tile {tilePath}");
                    continue;
                }
                int priority = pack.Owned.Contains(key) ? 1 : 0;
                if (!priorities.TryGetValue(key, out int current) || priority > current)
                {
                    priorities[key] = priority;
                    result._paths[key] = tilePath;
                    if (pack.Inland.Contains(key))
                        result._inland.Add(key);
                    else
                        result._inland.Remove(key);
                }
            }
        }
        if (result._paths.Count == 0)
            return null;
        GD.Print($"Water: {result._paths.Count} optional hydrography tiles");
        return result;
    }

    internal static Vector2I Key(double east, double north) =>
        new((int)Math.Floor(east / TileSize), (int)Math.Floor(north / TileSize));

    internal bool Covers(double east, double north) => Contains(Key(east, north));
    internal bool Contains(Vector2I key) => _paths.ContainsKey(key);
    internal bool IsInland(double east, double north) => _inland.Contains(Key(east, north));

    internal bool ClipLegacyRibbon(Vector3 a, Vector3 b, Vector3 c, Vector3 d,
        Action<Vector3, Vector3, Vector3> emit)
    {
        return LegacyRibbonClip.EmitIfClipped(Convert(a), Convert(b), Convert(c), Convert(d),
            TileSize, (x, y) => Contains(new Vector2I(x, y)),
            (p, q, r) => emit(new Vector3(p.X, p.Y, p.Z), new Vector3(q.X, q.Y, q.Z),
                new Vector3(r.X, r.Y, r.Z)));

        static System.Numerics.Vector3 Convert(Vector3 v) => new(v.X, v.Y, v.Z);
    }

    internal (ImageTexture Texture, Vector4 Rect)? CreateInlandMask()
    {
        if (_inland.Count == 0)
            return null;
        Vector2I min = new(int.MaxValue, int.MaxValue), max = new(int.MinValue, int.MinValue);
        foreach (Vector2I key in _inland)
        {
            min = new Vector2I(Math.Min(min.X, key.X), Math.Min(min.Y, key.Y));
            max = new Vector2I(Math.Max(max.X, key.X), Math.Max(max.Y, key.Y));
        }
        int width = max.X - min.X + 1, height = max.Y - min.Y + 1;
        var pixels = new byte[width * height];
        foreach (Vector2I key in _inland)
            pixels[(max.Y - key.Y) * width + key.X - min.X] = 255;
        var image = Image.CreateFromData(width, height, false, Image.Format.R8, pixels);
        return (ImageTexture.CreateFromImage(image),
            new Vector4(min.X * TileSize, -(max.Y + 1) * TileSize, width * TileSize, height * TileSize));
    }

    internal IEnumerable<(double Start, double End)> LegacyIntervals(
        double east, double north, double de, double dn)
    {
        double start = 0;
        double x = NextBoundary(east, de), y = NextBoundary(north, dn);
        double stepX = TileSize / Math.Abs(de), stepY = TileSize / Math.Abs(dn);
        while (start < 1)
        {
            double end = Math.Min(1, Math.Min(x, y));
            double mid = (start + end) / 2;
            if (end > start && !Covers(east + mid * de, north + mid * dn))
                yield return (start, end);
            if (x == end)
                x += stepX;
            if (y == end)
                y += stepY;
            start = end;
        }
    }

    private static double NextBoundary(double value, double delta)
    {
        if (delta == 0)
            return double.PositiveInfinity;
        double cell = value / TileSize;
        double boundary = delta > 0 ? Math.Floor(cell) + 1 : Math.Ceiling(cell) - 1;
        return (boundary * TileSize - value) / delta;
    }

    internal bool MayTouch(double minEast, double minNorth, double maxEast, double maxNorth)
    {
        Vector2I low = Key(minEast, minNorth), high = Key(maxEast, maxNorth);
        for (int y = low.Y; y <= high.Y; y++)
        for (int x = low.X; x <= high.X; x++)
        {
            double e = x * (double)TileSize, n = y * (double)TileSize;
            if (Get(new Vector2I(x, y))?.MayTouch(
                    Math.Max(minEast - e, 0.0), Math.Max(minNorth - n, 0.0),
                    Math.Min(maxEast - e, TileSize), Math.Min(maxNorth - n, TileSize)) == true)
                return true;
        }
        return false;
    }

    internal double SurfaceAt(double east, double north) =>
        SurfaceAt(east, north, 0, out _);

    internal bool IsWater(double east, double north)
    {
        if (Airfield.IsInClearZone(east, north, 40))
            return false;
        Vector2I key = Key(east, north);
        double x = east - key.X * (double)TileSize, y = north - key.Y * (double)TileSize;
        return Get(key)?.ContainsPoint(x, y) ?? false;
    }

    internal double SurfaceAt(double east, double north, double shoulder, out double distance)
    {
        distance = 0;
        if (Airfield.IsInClearZone(east, north, 40))
            return double.NaN;
        Vector2I key = Key(east, north);
        double closest = shoulder * shoulder;
        double x = east - key.X * (double)TileSize, y = north - key.Y * (double)TileSize;
        double height = Get(key)?.SurfaceAt(x, y, ref closest) ?? double.NaN;
        if (shoulder > 0 && closest > 0)
        {
            int dx = x < shoulder ? -1 : TileSize - x < shoulder ? 1 : 0;
            int dy = y < shoulder ? -1 : TileSize - y < shoulder ? 1 : 0;
            if (dx != 0)
                UseNeighbour(dx, 0);
            if (dy != 0)
                UseNeighbour(0, dy);
            if (dx != 0 && dy != 0)
                UseNeighbour(dx, dy);
        }
        distance = Math.Sqrt(closest);
        return height;

        void UseNeighbour(int dx, int dy)
        {
            double candidate = Get(key + new Vector2I(dx, dy))?.SurfaceAt(
                x - dx * TileSize, y - dy * TileSize, ref closest) ?? double.NaN;
            if (double.IsFinite(candidate))
                height = candidate;
        }
    }

    /// <summary>
    /// The tile, read from disk when it is not in memory. The read takes 1-10 ms, so code on the main
    /// thread asks <see cref="Prepare"/> first when the place may be far from the aircraft.
    /// </summary>
    internal Tile? Get(Vector2I key)
    {
        if (!_paths.TryGetValue(key, out string? path))
            return null;
        if (_cache.TryGetValue(key, out CachedTile? cached))
        {
            long now = Volatile.Read(ref _loads);
            if (Volatile.Read(ref cached.LastUsed) != now)
                Volatile.Write(ref cached.LastUsed, now);
            return cached.Tile;
        }
        using PerfTrace.MainSpan span = PerfTrace.LoadSpan("water-tile-load");
        var geometry = ReadGeometryFile(path);
        Tile? decoded = geometry is { } mesh ? new Tile(mesh.Vertices, mesh.Indices) : null;
        lock (_gate)
        {
            if (_cache.TryGetValue(key, out CachedTile? other))
                return other.Tile;
            // Drop the tile that nobody asked for the longest. In plain load order, a burst of far queries
            // pushed out the tiles under the aircraft, and the next frames read them again.
            if (_cache.Count >= CacheSize)
                _cache.TryRemove(LeastRecentlyUsed(), out _);
            _cache[key] = new CachedTile(decoded, Interlocked.Increment(ref _loads));
            return decoded;
        }
    }

    private Vector2I LeastRecentlyUsed()
    {
        Vector2I oldest = default;
        long used = long.MaxValue;
        foreach ((Vector2I key, CachedTile tile) in _cache)
        {
            long last = Volatile.Read(ref tile.LastUsed);
            if (last < used)
            {
                used = last;
                oldest = key;
            }
        }
        return oldest;
    }

    /// <summary>
    /// True when a ground query within <paramref name="reach"/> of the point needs no disk read.
    /// Otherwise a worker starts to load the missing tiles and the caller tries again later.
    /// </summary>
    internal bool Prepare(double east, double north, double reach)
    {
        bool ready = true;
        Vector2I low = Key(east - reach, north - reach), high = Key(east + reach, north + reach);
        for (int y = low.Y; y <= high.Y; y++)
        for (int x = low.X; x <= high.X; x++)
        {
            var key = new Vector2I(x, y);
            if (!_paths.ContainsKey(key) || _cache.ContainsKey(key))
                continue;
            ready = false;
            if (_preparing.TryAdd(key, true))
            {
                Task.Run(() =>
                {
                    try
                    {
                        Get(key);
                    }
                    finally
                    {
                        _preparing.TryRemove(key, out _);
                    }
                });
            }
        }
        return ready;
    }

    // The render-only far mask must not churn the ground-query tile cache.
    internal (Vector3[] Vertices, int[] Indices)? ReadGeometry(Vector2I key) =>
        _paths.TryGetValue(key, out string? path) ? ReadGeometryFile(path) : null;

    private static (byte[] Buffer, int Length, bool Pooled) ReadFileBytesPooled(string path)
    {
        string global = ProjectSettings.GlobalizePath(path);
        if (!string.IsNullOrEmpty(global)
            && !global.StartsWith("res://", StringComparison.Ordinal)
            && File.Exists(global))
        {
            using var fs = new FileStream(
                global,
                FileMode.Open,
                System.IO.FileAccess.Read,
                FileShare.Read,
                bufferSize: 16384);
            int length = checked((int)fs.Length);
            if (length == 0)
            {
                return (Array.Empty<byte>(), 0, false);
            }

            byte[] buffer = ArrayPool<byte>.Shared.Rent(length);
            try
            {
                fs.ReadExactly(buffer.AsSpan(0, length));
                return (buffer, length, true);
            }
            catch
            {
                ArrayPool<byte>.Shared.Return(buffer);
                throw;
            }
        }

        byte[] bytes = FileAccess.GetFileAsBytes(path);
        return (bytes, bytes.Length, false);
    }

    // Optional visual-only edges; don't load them in the ground or far-mask path.
    internal int[] ReadQuays(Vector2I key, int vertexCount)
    {
        if (!_paths.TryGetValue(key, out string? path))
            return [];
        path = Path.ChangeExtension(path, ".quays");
        if (!FileAccess.FileExists(path))
            return [];
        (byte[] bytes, int length, bool pooled) = ReadFileBytesPooled(path);
        try
        {
            using var reader = new BinaryReader(new MemoryStream(bytes, 0, length, writable: false));
            if (length >= 8 && reader.ReadUInt32() == 0x31305157)
            {
                uint count = reader.ReadUInt32();
                if (count > 0 && count % 2 == 0 && count <= 6L * vertexCount
                    && length == 8L + 4L * count)
                {
                    var indices = new int[count];
                    for (int i = 0; i < indices.Length; i++)
                    {
                        uint index = reader.ReadUInt32();
                        if (index >= vertexCount)
                        {
                            GD.PushError($"Water: invalid quay vertex index in {path}");
                            return [];
                        }
                        indices[i] = (int)index;
                    }
                    return indices;
                }
            }
            GD.PushError($"Water: invalid quay edges {path}");
            return [];
        }
        finally
        {
            if (pooled)
            {
                ArrayPool<byte>.Shared.Return(bytes);
            }
        }
    }

    private static (Vector3[] Vertices, int[] Indices)? ReadGeometryFile(string path)
    {
        (byte[] bytes, int length, bool pooled) = ReadFileBytesPooled(path);
        try
        {
            if (length < 12)
            {
                GD.PushError($"Water: missing or invalid tile {path}");
                return null;
            }
            using var reader = new BinaryReader(new MemoryStream(bytes, 0, length, writable: false));
            uint magic = reader.ReadUInt32(), count = reader.ReadUInt32(), numIndices = reader.ReadUInt32();
            if (magic != 0x31305357 || count == 0 || count > 1_000_000 || numIndices == 0
                || numIndices > 6_000_000 || numIndices % 3 != 0
                || length != 12L + 12L * count + 4L * numIndices)
            {
                GD.PushError($"Water: invalid tile length {path}");
                return null;
            }
            var vertices = new Vector3[count];
            for (int i = 0; i < vertices.Length; i++)
            {
                float east = reader.ReadSingle(), north = reader.ReadSingle(), altitude = reader.ReadSingle();
                if (!(east >= 0 && east <= TileSize && north >= 0 && north <= TileSize)
                    || !float.IsFinite(altitude))
                {
                    GD.PushError($"Water: invalid vertex in {path}");
                    return null;
                }
                vertices[i] = new Vector3(east, altitude, -north);
            }
            var indices = new int[numIndices];
            for (int i = 0; i < indices.Length; i++)
            {
                uint index = reader.ReadUInt32();
                if (index >= count)
                {
                    GD.PushError($"Water: invalid vertex index in {path}");
                    return null;
                }
                indices[i] = (int)index;
            }
            return (vertices, indices);
        }
        finally
        {
            if (pooled)
            {
                ArrayPool<byte>.Shared.Return(bytes);
            }
        }
    }
}
