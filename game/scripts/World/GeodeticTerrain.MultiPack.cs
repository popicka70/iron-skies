using System;
using System.Collections.Generic;
using System.IO;
using Godot;
using IronSkies.FlightModel.World;
using FileAccess = Godot.FileAccess;

namespace IronSkies.Game.World;

internal sealed partial class GeodeticTerrain
{
    private const string DefaultUserTerrainRoot = "user://terrain";
    private const string DefaultResTerrainRoot = "res://assets/terrain";
    private const string BundledBaseDemResourcePath = "res://assets/geodesy/etopo1-global-coarse.gz";
    internal const string PacificTheatreId = "pacific-1942";

    internal static string ResolvePackTheatreId(string packName)
    {
        if (packName.Contains("solomons", StringComparison.OrdinalIgnoreCase))
            return TheatreCatalog.SolomonsId;
        if (packName.Contains("pacific", StringComparison.OrdinalIgnoreCase))
            return PacificTheatreId;
        return TheatreCatalog.EuropeId;
    }

    internal sealed record PackMount(
        string PackId,
        string Directory,
        Catalog Catalog,
        int Priority,
        string? DetailDirectory = null);

    private static readonly Lazy<GlobalBaseDem?> SharedBaseDem = new(TryLoadBundledBaseDem);

    private static GlobalBaseDem? TryLoadBundledBaseDem()
    {
        if (!FileAccess.FileExists(BundledBaseDemResourcePath))
            return null;
        try
        {
            byte[] compressed = FileAccess.GetFileAsBytes(BundledBaseDemResourcePath);
            return compressed.Length == 0 ? null : new GlobalBaseDem(compressed);
        }
        catch (Exception error) when (error is IOException or InvalidDataException)
        {
            GD.PushWarning($"[geodetic] failed to load bundled ETOPO1 coarse base DEM: {error.Message}");
            return null;
        }
    }

    private static string? ResolvePackDetailDirectory(string packId, string packDirectory)
    {
        string detailId = packId.Replace("-geodetic-", "-geodetic-detail-", StringComparison.OrdinalIgnoreCase);
        string[] candidates = string.Equals(detailId, packId, StringComparison.OrdinalIgnoreCase)
            ? [$"{packDirectory}/rgb3600"]
            : [
                $"{DefaultUserTerrainRoot}/{detailId}/rgb3600",
                $"{DefaultResTerrainRoot}/{detailId}/rgb3600",
                $"{packDirectory}/rgb3600",
            ];
        foreach (string dir in candidates)
        {
            if (DirAccess.DirExistsAbsolute(dir))
                return dir;
        }
        return null;
    }

    /// <summary>
    /// Discovers all installed <c>*-geodetic-*</c> terrain packs (excluding <c>*-detail-*</c>)
    /// across <paramref name="userTerrainRoot"/> and <paramref name="resTerrainRoot"/> in
    /// deterministic priority order (<c>user://</c> overrides <c>res://</c> for identical pack ids).
    /// </summary>
    internal static IReadOnlyList<PackMount> DiscoverInstalledPacks(
        string userTerrainRoot = DefaultUserTerrainRoot,
        string resTerrainRoot = DefaultResTerrainRoot)
    {
        var byId = new Dictionary<string, PackMount>(StringComparer.OrdinalIgnoreCase);
        ScanRoot(resTerrainRoot, isUserRoot: false, byId);
        ScanRoot(userTerrainRoot, isUserRoot: true, byId);

        var mounts = new List<PackMount>(byId.Values);
        mounts.Sort(static (a, b) =>
        {
            int cmp = b.Priority.CompareTo(a.Priority);
            return cmp != 0 ? cmp : StringComparer.OrdinalIgnoreCase.Compare(a.PackId, b.PackId);
        });
        return mounts;
    }

    private static void ScanRoot(string root, bool isUserRoot, Dictionary<string, PackMount> byId)
    {
        if (!DirAccess.DirExistsAbsolute(root))
            return;

        string[]? entries = DirAccess.GetDirectoriesAt(root);
        if (entries is null || entries.Length == 0)
            return;

        Array.Sort(entries, StringComparer.OrdinalIgnoreCase);
        foreach (string name in entries)
        {
            if (!name.Contains("-geodetic-", StringComparison.OrdinalIgnoreCase)
                || name.Contains("-detail-", StringComparison.OrdinalIgnoreCase))
                continue;

            string dir = $"{root}/{name}";
            string catalogPath = $"{dir}/catalog.json";
            if (!FileAccess.FileExists(catalogPath))
                continue;

            try
            {
                string theatreId = ResolvePackTheatreId(name);
                Catalog catalog = Catalog.ParseJson(FileAccess.GetFileAsString(catalogPath), dir, theatreId, catalogPath);
                int priority = (isUserRoot ? 1000 : 0) + (catalog.Version == 2 ? 100 : 0);
                string? detailDir = ResolvePackDetailDirectory(name, dir);
                if (!byId.TryGetValue(name, out PackMount? existing) || priority >= existing.Priority)
                {
                    byId[name] = new PackMount(name, dir, catalog, priority, detailDir);
                }
            }
            catch (Exception error) when (error is IOException or InvalidDataException or System.Text.Json.JsonException)
            {
                GD.PushWarning($"[geodetic] skipping invalid pack catalog {catalogPath}: {error.Message}");
            }
        }
    }

    /// <summary>
    /// Creates a global multi-pack <see cref="GeodeticTerrain"/> uniting all mounted regional
    /// <c>*-geodetic-*</c> directories behind a single 1°×1° lookup with optional ETOPO1 coarse
    /// fallback (or flat -10 m ocean when <paramref name="allowBaseDemFallback"/> is <see langword="false"/>).
    /// </summary>
    internal static GeodeticTerrain CreateMultiPack(
        TerrainMeta meta,
        IReadOnlyList<PackMount>? packs = null,
        Heightmap? normandy = null,
        bool authoritative = false,
        GlobalBaseDem? baseDem = null,
        bool allowBaseDemFallback = true,
        int fineCapacity = 0,
        int midCapacity = 64,
        int inset30Capacity = 0)
    {
        IReadOnlyList<PackMount> mounted = packs ?? DiscoverInstalledPacks();
        var globalCatalog = new Catalog(
            Version: 2,
            Bounds: [-180, -90, 180, 90],
            Quarter: mounted.Count > 0 ? mounted[0].Catalog.Quarter : "2024/Q3",
            Dem: "copernicus-glo90");
        int resolvedFine = fineCapacity > 0 ? fineCapacity : (authoritative ? 4 : 32);
        int resolvedInset = inset30Capacity > 0 ? inset30Capacity : (authoritative ? 4 : 12);
        return new GeodeticTerrain(
            meta,
            globalCatalog,
            normandy,
            authoritative,
            resolvedFine,
            Math.Max(1, midCapacity),
            resolvedInset,
            mounted,
            baseDem,
            allowBaseDemFallback);
    }

    internal static bool HasEmptyGlobeOceanFlag(IReadOnlyList<string> args)
    {
        for (int i = 0; i < args.Count; i++)
        {
            if (string.Equals(args[i], EmptyGlobeOceanFlag, StringComparison.Ordinal))
                return true;
        }
        return false;
    }

    internal IReadOnlyList<PackMount> MountedPacks => _packs;

    internal bool HasPage(Key key)
    {
        var canonical = new Key(WrapLonDeg(key.West), key.South);
        if (_packs.Count == 0)
            return _primaryCatalog.HasPage(canonical);
        for (int i = 0; i < _packs.Count; i++)
        {
            if (_packs[i].Catalog.HasPage(canonical))
                return true;
        }
        return false;
    }

    internal string? ResolveDirectoryForPage(Key key)
    {
        var canonical = new Key(WrapLonDeg(key.West), key.South);
        if (_packs.Count == 0)
            return _primaryCatalog.HasPage(canonical) ? Directory : null;
        for (int i = 0; i < _packs.Count; i++)
        {
            if (_packs[i].Catalog.HasPage(canonical))
                return _packs[i].Directory;
        }
        return null;
    }

    internal string? ResolveDetailPath(GeodeticDetailGrid.Cell cell)
    {
        string fileName = cell.FileName;
        for (int i = 0; i < _packs.Count; i++)
        {
            string? detailDir = _packs[i].DetailDirectory;
            if (string.IsNullOrEmpty(detailDir))
                continue;
            string candidate = $"{detailDir}/{fileName}";
            if (FileAccess.FileExists(candidate))
                return candidate;
        }
        return null;
    }

    private double SampleFallbackMsl(double latDeg, double lonDeg)
    {
        if (!_allowBaseDemFallback)
            return FallbackHeightMeters;
        GlobalBaseDem? dem = _baseDem ?? SharedBaseDem.Value;
        if (dem is null)
            return FallbackHeightMeters;
        double sample = dem.SampleMsl(latDeg, lonDeg);
        return sample < FallbackHeightMeters ? FallbackHeightMeters : sample;
    }

    private readonly struct TerrainBoundaryQuery(GeodeticTerrain terrain) : IGeodeticBoundaryQuery
    {
        public bool HasPage(int west, int south) => terrain.HasPage(new Key(west, south));

        public double SamplePageEdgeMsl(int pageWest, int pageSouth, double edgeFx, double edgeFy) =>
            terrain.SampleCoarsePageMsl(new Key(pageWest, pageSouth), edgeFx, edgeFy);

        public double SampleFallbackMsl(double latDeg, double lonDeg) =>
            terrain.SampleFallbackMsl(latDeg, lonDeg);
    }

    private double SampleCoarsePageMsl(Key key, double fx, double fy)
    {
        short[] page = _coarse.Get(key, Coarse);
        return GeodeticBoundaryFeather.SampleGridBilinear(page, Coarse, fx, fy);
    }

    private double FeatherTowardFallback(Key key, double latDeg, double lonDeg, double height)
    {
        var query = new TerrainBoundaryQuery(this);
        return GeodeticBoundaryFeather.Apply(
            in query, key.West, key.South, latDeg, lonDeg, height, BoundaryFeatherDeg);
    }
}
