using System.Collections.Generic;
using System.Text.Json;
using Godot;
using IronSkies.FlightModel.World;

namespace IronSkies.Game.World;

/// <summary>
/// Knows which terrain bundles ship with (or were generated for) the local install.
/// A missing regional bundle falls back to the committed Normandy sample so CI and a
/// clean clone still boot.
/// </summary>
public static class TheatreCatalog
{
    public sealed record Entry(string Id, string Name);

    public const string DefaultId = "normandy-1944";
    public const string LargeId = "france-northwest-1944";
    public const string EuropeId = "europe-1944";
    public const string SolomonsId = "solomons-1942";
    public const string PacificId = "pacific-1942";
    public const string EarthGlobeId = "earth-globe";
    public const string DetailId = "europe-500m-1944";
    public const string Detail250Id = "europe-250m-1944";
    public const string Tiles90Id = "europe-90m-tiles-1944";
    public const string Tiles30Id = "europe-30m-tiles-1944";
    public const string AlpsId = "alps-1944";
    public const string PyreneesId = "pyrenees-1944";

    public static readonly Entry[] All =
    {
        new(EarthGlobeId, "Earth — Universal Globe (all theatres)"),
        new(EuropeId, "Europe — 4,000 km (coarse)"),
        new(LargeId, "North-west France — 400 km"),
        new(DefaultId, "Normandy — 40 km detail"),
        new(SolomonsId, "Solomon Islands — 1942 (South Pacific)"),
    };

    public static bool IsUniversalGlobe(string? id) =>
        string.Equals(id, EarthGlobeId, System.StringComparison.OrdinalIgnoreCase);

    public static bool IsGlobeNativeTheatre(string? id) =>
        string.Equals(id, SolomonsId, System.StringComparison.OrdinalIgnoreCase);

    public static bool SupportsGlobe(string? id) =>
        string.Equals(id, EuropeId, System.StringComparison.OrdinalIgnoreCase)
        || IsGlobeNativeTheatre(id)
        || IsUniversalGlobe(id);

    public static IReadOnlyList<RegionalZoneDescriptor> InstalledRegionalZones() =>
        RegionalZoneManager.DetectInstalledZones();

    public static string FormatUniversalGlobeCoverageSuffix()
    {
        IReadOnlyList<RegionalZoneDescriptor> zones = InstalledRegionalZones();
        if (zones.Count == 0)
        {
            return "0";
        }

        var names = new string[zones.Count];
        for (int i = 0; i < zones.Count; i++)
        {
            string packKey = $"theatre.pack.{zones[i].Id}";
            names[i] = LocalizationService.Catalog.ContainsKey(packKey)
                ? LocalizationService.Tr(packKey)
                : zones[i].DisplayName;
        }

        return $"{zones.Count}: {string.Join(", ", names)}";
    }

    private const string StartLocationsPath = "res://assets/starts/start_locations.json";
    private const string LandmarkStartLocationsPath = "res://assets/starts/start_locations_landmarks.json";

    private static StartLocationEntry[]? _startLocations;
    private static StartLocationEntry[]? _nonAirfieldStartLocations;
    private static string[]? _mountainPatchLayerIds;

    public static IReadOnlyList<StartLocationEntry> StartLocations =>
        _startLocations ??= LoadStartLocations();

    public static IReadOnlyList<StartLocationEntry> StartLocationsForDate(MissionDate? missionDate)
    {
        if (!missionDate.HasValue)
        {
            return StartLocations;
        }

        _nonAirfieldStartLocations ??= LoadNonAirfieldStartLocations();
        StartLocationEntry[] airfields = StartLocationCatalog.FromAirfieldCatalog(
            Airfield.LoadCatalog(), missionDate);
        return StartLocationCatalog.Merge(airfields, _nonAirfieldStartLocations);
    }

    /// <summary>
    /// Distinct 50 m mountain-patch terrain layer ids declared by the start-location
    /// catalog (used by <see cref="MountainPatchManager"/> and <see cref="LoadTerrainFull"/>).
    /// </summary>
    public static string[] MountainPatchLayerIds =>
        _mountainPatchLayerIds ??= StartLocationCatalog.DistinctMountainPatchLayers(StartLocations);

    public static StartLocationEntry? FindStartLocation(string? id) =>
        StartLocationCatalog.FindById(StartLocations, id);

    public static bool IsRegionInstalled(string regionId) =>
        !string.IsNullOrEmpty(regionId)
        && FileAccess.FileExists($"res://assets/terrain/{regionId}/structures/manifest.json");

    public static bool IsGeodeticInstalled(string theatreId = EuropeId)
    {
        if (IsUniversalGlobe(theatreId))
        {
            return IsInstalled(EarthGlobeId);
        }

        if (string.Equals(theatreId, SolomonsId, System.StringComparison.OrdinalIgnoreCase))
        {
            return FileAccess.FileExists("user://terrain/solomons-geodetic-1942/catalog.json")
                || FileAccess.FileExists("res://assets/terrain/solomons-geodetic-1942/catalog.json");
        }

        if (string.Equals(theatreId, PacificId, System.StringComparison.OrdinalIgnoreCase))
        {
            return FileAccess.FileExists("user://terrain/pacific-geodetic-1942/catalog.json")
                || FileAccess.FileExists("res://assets/terrain/pacific-geodetic-1942/catalog.json");
        }

        return FileAccess.FileExists("user://terrain/europe-geodetic-1944/catalog.json")
            || FileAccess.FileExists("res://assets/terrain/europe-geodetic-1944/catalog.json");
    }

    public static StartLocationAvailability CheckStartAvailability(StartLocationEntry entry) =>
        StartLocationCatalog.CheckAvailability(
            entry, IsInstalled, IsRegionInstalled, IsGeodeticInstalled(entry.RequiredTheatre.Length > 0 ? entry.RequiredTheatre : EuropeId));

    private static StartLocationEntry[] LoadNonAirfieldStartLocations()
    {
        var sources = new List<StartLocationEntry[]>();
        if (FileAccess.FileExists(StartLocationsPath))
        {
            sources.Add(StartLocationCatalog.ParseFile(
                FileAccess.GetFileAsString(StartLocationsPath)));
        }
        else
        {
            GD.PushError($"Missing start locations catalog: {StartLocationsPath}");
        }

        if (FileAccess.FileExists(LandmarkStartLocationsPath))
        {
            sources.Add(StartLocationCatalog.ParseFile(
                FileAccess.GetFileAsString(LandmarkStartLocationsPath)));
        }

        return StartLocationCatalog.Merge(sources.ToArray());
    }

    private static StartLocationEntry[] LoadStartLocations()
    {
        _nonAirfieldStartLocations ??= LoadNonAirfieldStartLocations();
        StartLocationEntry[] airfields = StartLocationCatalog.FromAirfieldCatalog(Airfield.LoadCatalog());
        return StartLocationCatalog.Merge(airfields, _nonAirfieldStartLocations);
    }

    public static bool IsInstalled(string id)
    {
        if (IsUniversalGlobe(id))
        {
            return FileAccess.FileExists($"res://assets/terrain/{EarthGlobeId}/meta.json")
                && FileAccess.FileExists("res://assets/geodesy/egm2008-global.gz")
                && FileAccess.FileExists("res://assets/geodesy/etopo1-global-coarse.gz");
        }

        if (IsGlobeNativeTheatre(id))
        {
            return FileAccess.FileExists($"res://assets/terrain/{id}/meta.json")
                && IsGeodeticInstalled(id);
        }

        return FileAccess.FileExists($"res://assets/terrain/{id}/meta.json")
            && FileAccess.FileExists($"res://assets/terrain/{id}/heightmap.r16");
    }

    public static bool AreHeightTilesInstalled(string id)
    {
        string catalogPath = $"res://assets/terrain/{id}/catalog.json";
        if (!FileAccess.FileExists(catalogPath))
        {
            return false;
        }

        try
        {
            HeightTileCatalog? catalog = JsonSerializer.Deserialize<HeightTileCatalog>(
                FileAccess.GetFileAsString(catalogPath),
                new JsonSerializerOptions { PropertyNameCaseInsensitive = true });
            return catalog is not null && catalog.Tiles.Length > 0
                && FileAccess.FileExists(
                    $"res://assets/terrain/{id}/{catalog.Tiles[0].File}");
        }
        catch (JsonException)
        {
            return false;
        }
    }

    /// <summary>Finer streamed height tiles win when more than one bundle is installed.</summary>
    public static string? PreferredHeightTiles()
    {
        if (AreHeightTilesInstalled(Tiles30Id))
        {
            return Tiles30Id;
        }

        return AreHeightTilesInstalled(Tiles90Id) ? Tiles90Id : null;
    }

    public static string Resolve(string? requested)
    {
        string id = string.IsNullOrWhiteSpace(requested) ? DefaultId : requested;
        if (IsInstalled(id))
        {
            return id;
        }

        GD.Print($"Theatre '{id}' is not installed; using {DefaultId}");
        return DefaultId;
    }

    public static string Directory(string id) => $"res://assets/terrain/{id}";

    public static string Name(string id)
    {
        foreach (Entry entry in All)
        {
            if (entry.Id == id)
            {
                return entry.Name;
            }
        }

        return id;
    }

    public static string FormatMissingPackMessage(string? theatreId)
    {
        string id = string.IsNullOrWhiteSpace(theatreId) ? EuropeId : theatreId.Trim();
        string packKey = $"theatre.pack.{id}";
        string displayName = LocalizationService.Catalog.ContainsKey(packKey)
            ? LocalizationService.Tr(packKey)
            : LocalizationService.Catalog.ContainsKey($"theatre.{id}")
                ? LocalizationService.Tr($"theatre.{id}")
                : Name(id);
        return LocalizationService.Tr("mp.theatre_pack_not_installed", displayName);
    }

    public static bool TryGetLayer(
        ITerrainSource source, string id, out TerrainLayer layer)
    {
        foreach (TerrainLayer candidate in source.Layers)
        {
            if (candidate.Map.Meta.Id == id)
            {
                layer = candidate;
                return true;
            }
        }

        layer = default;
        return false;
    }

    /// <summary>
    /// Loads a theatre plus any available finer layers: the 40 km Normandy field always
    /// sits under the 400 km/Europe maps, and the generated 400 km field sits under
    /// Europe when it is installed.
    ///
    /// On the Europe theatre the 17 mountain patches are streamed by
    /// <see cref="MountainPatchManager"/> instead of being loaded up front.
    /// </summary>
    internal static GeodeticTerrain LoadGlobeTerrain(GeodeticTerrain.Catalog catalog,
        out GeodeticTerrain collision, out string directory, out string osmPath) =>
        LoadGlobeTerrain(catalog, catalog.TheatreId, out collision, out directory, out osmPath);

    internal static GeodeticTerrain LoadGlobeTerrain(GeodeticTerrain.Catalog catalog,
        string theatreId, out GeodeticTerrain collision, out string directory, out string osmPath)
    {
        string resolvedId = SupportsGlobe(theatreId) ? theatreId : EuropeId;
        directory = Directory(resolvedId);
        osmPath = ResolveOsmPath(directory, resolvedId);
        var meta = Heightmap.ReadMeta(directory);
        GlobeGeodesy.SetActiveCrs(meta.Crs);
        GlobeRender.SetActiveTheatre(resolvedId);
        Heightmap? normandy = string.Equals(resolvedId, EuropeId, System.StringComparison.OrdinalIgnoreCase)
            ? Heightmap.Load(Directory(DefaultId))
            : null;
        collision = new GeodeticTerrain(meta, catalog, normandy, authoritative: true);
        GD.Print($"[geodetic] {resolvedId} ({meta.Crs}) WGS84 bounds: {catalog.Extent}; EGM2008; Sentinel-2 {catalog.Quarter}");
        return new GeodeticTerrain(meta, catalog, normandy, authoritative: false);
    }

    public static ITerrainSource LoadTerrain(string id, out string directory, out string osmPath)
    {
        GlobeGeodesy.SetActiveCrs("EPSG:32630");
        GlobeRender.SetActiveTheatre(EuropeId);
        directory = Directory(id);
        Heightmap baseMap = Heightmap.Load(directory);

        if (id == EuropeId)
        {
            var details = new List<Heightmap>();
            if (IsInstalled(DetailId))
            {
                details.Add(Heightmap.Load(Directory(DetailId)));
            }

            if (IsInstalled(Detail250Id))
            {
                details.Add(Heightmap.Load(Directory(Detail250Id)));
            }

            if (IsInstalled(LargeId))
            {
                details.Add(Heightmap.Load(Directory(LargeId)));
            }

            if (IsInstalled(DefaultId))
            {
                details.Add(Heightmap.Load(Directory(DefaultId)));
            }

            LogDetails(details);
            ITerrainSource baseTerrain = details.Count == 0
                ? baseMap
                : new CompositeTerrain(baseMap, details.ToArray());
            osmPath = ResolveOsmPath(directory, id);
            string? tilesId = PreferredHeightTiles();
            if (tilesId == Tiles30Id)
            {
                // 30 m GLO-30 tiles are finer than the 50 m mountain patches; prioritize
                // resident 30 m tiles above the 50 m patches while keeping patches as fallback.
                return MountainPatchManager.CreateForEuropeWithFinerDetail(
                    baseTerrain, Directory(tilesId));
            }

            if (tilesId is not null)
            {
                baseTerrain = new TiledDetailTerrain(
                    baseTerrain, Directory(tilesId));
            }

            return MountainPatchManager.CreateForEurope(baseTerrain);
        }

        var extra = new List<Heightmap>();
        if (id != DefaultId && IsInstalled(DefaultId))
        {
            extra.Add(Heightmap.Load(Directory(DefaultId)));
        }

        osmPath = ResolveOsmPath(directory, id);
        return extra.Count == 0
            ? baseMap
            : new CompositeTerrain(baseMap, extra.ToArray());
    }

    /// <summary>
    /// Loads every installed mountain patch up front. Used by the authoritative
    /// multiplayer server, which must answer ground queries for any player position.
    /// Finer 30 m GLO-30 tiles win above the 50 m mountain patches (patches remain as
    /// fallback); coarser 90 m tiles sit underneath the 50 m patches, matching the
    /// streamed client (<see cref="MountainPatchManager"/>) exactly.
    /// </summary>
    public static ITerrainSource LoadTerrainFull(string id, out string directory, out string osmPath)
    {
        directory = Directory(id);
        Heightmap baseMap = Heightmap.Load(directory);
        var details = new List<Heightmap>();

        if (id == EuropeId && IsInstalled(DetailId))
        {
            details.Add(Heightmap.Load(Directory(DetailId)));
        }

        if (id == EuropeId && IsInstalled(Detail250Id))
        {
            details.Add(Heightmap.Load(Directory(Detail250Id)));
        }

        if (id == EuropeId && IsInstalled(LargeId))
        {
            details.Add(Heightmap.Load(Directory(LargeId)));
        }

        if (id != DefaultId && IsInstalled(DefaultId))
        {
            details.Add(Heightmap.Load(Directory(DefaultId)));
        }

        var patches = new List<Heightmap>();
        if (id == EuropeId)
        {
            foreach (string layerId in MountainPatchLayerIds)
            {
                if (IsInstalled(layerId))
                {
                    patches.Add(Heightmap.Load(Directory(layerId)));
                }
            }
        }

        string? tilesId = id == EuropeId ? PreferredHeightTiles() : null;
        osmPath = ResolveOsmPath(directory, id);

        if (tilesId == Tiles30Id)
        {
            // 30 m GLO-30 tiles are finer than 50 m patches: keep patches underneath
            // TiledDetailTerrain so 30 m wins wherever covered and 50 m acts as fallback.
            details.AddRange(patches);
            LogDetails(details);
            ITerrainSource composedWithPatches = details.Count == 0
                ? baseMap
                : new CompositeTerrain(baseMap, details.ToArray());
            return new TiledDetailTerrain(
                composedWithPatches, Directory(tilesId), full: true);
        }

        LogDetails(details);
        ITerrainSource composed = details.Count == 0
            ? baseMap
            : new CompositeTerrain(baseMap, details.ToArray());

        if (tilesId is not null)
        {
            composed = new TiledDetailTerrain(
                composed, Directory(tilesId), full: true);
        }

        return patches.Count == 0
            ? composed
            : new CompositeTerrain(composed, patches.ToArray());
    }

    private static void LogDetails(List<Heightmap> details)
    {
        if (details.Count == 0)
        {
            return;
        }

        var ids = new List<string>(details.Count);
        foreach (Heightmap detail in details)
        {
            ids.Add(detail.Meta.Id);
        }

        GD.Print($"Terrain detail layers: {string.Join(", ", ids)}");
    }

    private static string ResolveOsmPath(string directory, string id)
    {
        string osmPath = $"{directory}/osm.json";
        if (!FileAccess.FileExists(osmPath) && id != DefaultId)
        {
            string fallback = $"{Directory(DefaultId)}/osm.json";
            if (FileAccess.FileExists(fallback))
            {
                osmPath = fallback;
            }
        }

        return osmPath;
    }
}
