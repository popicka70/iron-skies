using System.Collections.Generic;
using System.Text.Json;
using Godot;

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
    public const string DetailId = "europe-500m-1944";
    public const string Detail250Id = "europe-250m-1944";
    public const string Tiles90Id = "europe-90m-tiles-1944";
    public const string Tiles30Id = "europe-30m-tiles-1944";
    public const string AlpsId = "alps-1944";
    public const string PyreneesId = "pyrenees-1944";

    public static readonly Entry[] All =
    {
        new(EuropeId, "Europe — 4,000 km (coarse)"),
        new(LargeId, "North-west France — 400 km"),
        new(DefaultId, "Normandy — 40 km detail"),
    };

    /// <summary>
    /// A single-player start. <see cref="LayerId"/> names the terrain layer that must be
    /// installed (empty = the selected theatre's airfield). Capital starts carry a fixed
    /// point (<see cref="East"/>/<see cref="North"/>, metres in the Europe theatre's
    /// EPSG:32630 frame relative to its origin) instead of a mountain patch.
    /// </summary>
    public sealed record StartLocation(
        string Id, string Label, string LayerId, double? East = null, double? North = null);

    /// <summary>
    /// Airborne starts over European capitals that have world structures (spec 0010),
    /// for testing regions and authored landmarks. Coordinates are the city centres
    /// transformed from WGS84 to EPSG:32630 minus the Europe origin (691506.364,
    /// 5455241.9) with rasterio, the same transform the structures pipeline uses.
    /// </summary>
    public static readonly StartLocation[] CapitalStarts =
    {
        new("capital-london", "London — start airborne over the city", EuropeId, 7810, 254922),
        new("capital-paris", "Paris — start airborne over the city", EuropeId, 201013, -29902),
        new("capital-berlin", "Berlin — start airborne over the city", EuropeId, 917480, 491144),
        new("capital-brussels", "Brussels — start airborne over the city", EuropeId, 325824, 203340),
        new("capital-amsterdam", "Amsterdam — start airborne over the city", EuropeId, 345444, 376637),
        new("capital-luxembourg", "Luxembourg — start airborne over the city", EuropeId, 467752, 80379),
        new("capital-vienna", "Vienna — start airborne over the city", EuropeId, 1244330, 68519),
        new("capital-prague", "Prague — start airborne over the city", EuropeId, 1051102, 240090),
        new("capital-edinburgh", "Edinburgh — start airborne over the city", EuropeId, -203264, 745656),
        new("capital-cardiff", "Cardiff — start airborne over the city", EuropeId, -203943, 248156),
    };

    public static readonly StartLocation[] MountainPatches =
    {
        new("alps", "Alps — start airborne over the range", AlpsId),
        new("pyrenees", "Pyrenees — start airborne over the range", PyreneesId),
        new("scandes-south", "Scandes (south) — start airborne", "scandes-south-1944"),
        new("scandes-north", "Scandes (north) — start airborne", "scandes-north-1944"),
        new("carpathians-west", "Carpathians (west) — start airborne", "carpathians-west-1944"),
        new("carpathians-east", "Carpathians (east) — start airborne", "carpathians-east-1944"),
        new("apennines-north", "Apennines (north) — start airborne", "apennines-north-1944"),
        new("apennines-south", "Apennines (south) — start airborne", "apennines-south-1944"),
        new("dinarides", "Dinarides — start airborne", "dinarides-1944"),
        new("pindus", "Pindus and Greece — start airborne", "pindus-1944"),
        new("iberia-central", "Iberia (central) — start airborne", "iberia-central-1944"),
        new("cantabrian", "Cantabrian Mountains — start airborne", "cantabrian-1944"),
        new("sierra-nevada", "Sierra Nevada — start airborne", "sierra-nevada-1944"),
        new("massif-central", "Massif Central and Vosges — start airborne", "massif-central-1944"),
        new("uk-highlands", "Scottish Highlands — start airborne", "uk-highlands-1944"),
        new("wales-lake-district", "Wales and the Lake District — start airborne", "wales-lake-district-1944"),
        new("iceland", "Iceland — start airborne", "iceland-1944"),
    };

    public static readonly StartLocation[] StartLocations = BuildStartLocations();

    private static StartLocation[] BuildStartLocations()
    {
        var list = new System.Collections.Generic.List<StartLocation>
        {
            new("airfield", "Airfield — take off from the runway", ""),
        };
        list.AddRange(CapitalStarts);
        list.AddRange(MountainPatches);
        return list.ToArray();
    }

    public static StartLocation? FindStartLocation(string id)
    {
        foreach (StartLocation location in StartLocations)
        {
            if (location.Id == id)
            {
                return location;
            }
        }

        return null;
    }

    public static bool IsInstalled(string id) =>
        FileAccess.FileExists($"res://assets/terrain/{id}/meta.json")
        && FileAccess.FileExists($"res://assets/terrain/{id}/heightmap.r16");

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
        out GeodeticTerrain collision, out string directory, out string osmPath)
    {
        directory = Directory(EuropeId);
        osmPath = ResolveOsmPath(directory, EuropeId);
        var meta = Heightmap.ReadMeta(directory);
        var normandy = Heightmap.Load(Directory(DefaultId));
        collision = new GeodeticTerrain(meta, catalog, normandy, authoritative: true);
        GD.Print($"[geodetic] WGS84 bounds: {catalog.Extent}; EGM2008; Sentinel-2 {catalog.Quarter}");
        return new GeodeticTerrain(meta, catalog, normandy, authoritative: false);
    }

    public static ITerrainSource LoadTerrain(string id, out string directory, out string osmPath)
    {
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
            string? tilesId = PreferredHeightTiles();
            if (tilesId is not null)
            {
                baseTerrain = new TiledDetailTerrain(
                    baseTerrain, Directory(tilesId));
            }

            osmPath = ResolveOsmPath(directory, id);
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
    /// The 90 m tile source is wrapped in full mode so any queried tile is loaded
    /// lazily and retained, but the 50 m mountain patches still win on top.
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

        LogDetails(details);
        ITerrainSource composed = details.Count == 0
            ? baseMap
            : new CompositeTerrain(baseMap, details.ToArray());

        string? tilesId = id == EuropeId ? PreferredHeightTiles() : null;
        if (tilesId is not null)
        {
            composed = new TiledDetailTerrain(
                composed, Directory(tilesId), full: true);
        }

        // Patches are separate from the composed base so they keep winning over
        // the 90 m tiles, matching the streamed client exactly.
        var patches = new List<Heightmap>();
        if (id == EuropeId)
        {
            foreach (StartLocation patch in MountainPatches)
            {
                if (IsInstalled(patch.LayerId))
                {
                    patches.Add(Heightmap.Load(Directory(patch.LayerId)));
                }
            }
        }

        osmPath = ResolveOsmPath(directory, id);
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
