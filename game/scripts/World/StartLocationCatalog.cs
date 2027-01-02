using System;
using System.Collections.Generic;
using System.IO;
using System.Text.Json;
using IronSkies.FlightModel.World;

namespace IronSkies.Game.World;

public enum StartLocationKind
{
    Airfield = 0,
    City = 1,
    Landmark = 2,
    Mountain = 3,
}

/// <summary>
/// Data-driven single-player start location (hand-authored airfields/cities/mountains
/// or generated from <c>theatres/*/landmarks.toml</c>).
/// Coordinates are WGS84 decimal degrees; <see cref="AltitudeMeters"/> is AGL metres
/// (0 on the runway); <see cref="HeadingDegrees"/> is true heading (0 = North, 90 = East).
/// </summary>
public sealed record StartLocationEntry(
    string Id,
    string Label,
    string Country,
    StartLocationKind Kind,
    double Latitude,
    double Longitude,
    double AltitudeMeters,
    double HeadingDegrees,
    bool Airborne,
    string LayerId,
    string RegionId,
    bool GlobeOnly,
    int Tier = 1,
    string AirfieldRegion = "",
    MissionDate? ActiveFrom = null,
    MissionDate? ActiveTo = null)
{
    public bool RequiresEurope => LayerId.Length > 0 || GlobeOnly;

    public string RequiredTheatre =>
        string.Equals(LayerId, StartLocationCatalog.SolomonsLayerId, StringComparison.OrdinalIgnoreCase)
            ? StartLocationCatalog.SolomonsLayerId
            : string.Equals(LayerId, StartLocationCatalog.EarthGlobeLayerId, StringComparison.OrdinalIgnoreCase)
                ? StartLocationCatalog.EarthGlobeLayerId
                : (RequiresEurope ? StartLocationCatalog.EuropeLayerId : "");

    public (double East, double North) ToLocalMeters(
        double originEasting = StartLocationCatalog.EuropeOriginEasting,
        double originNorthing = StartLocationCatalog.EuropeOriginNorthing)
    {
        GlobeGeodesy.Projection projection = string.Equals(LayerId, StartLocationCatalog.SolomonsLayerId, StringComparison.OrdinalIgnoreCase)
            ? GlobeGeodesy.SolomonsUtm57S
            : GlobeGeodesy.EuropeUtm30N;
        if (GlobeGeodesy.TryProject(
            GlobeGeodesy.Geodetic.FromDegrees(Latitude, Longitude), projection, out GlobeGeodesy.Utm utm))
        {
            return (utm.East - originEasting, utm.North - originNorthing);
        }

        // Global/out-of-zone fallback approximate local metres so universal-globe
        // entries (e.g. Pacific) never throw in legacy flat-grid callers.
        double dLat = Latitude - 49.2;
        double dLon = Longitude + 0.36;
        return (
            dLon * 111_132.92 * Math.Cos(Latitude * Math.PI / 180.0),
            dLat * 111_132.92);
    }
}

public readonly record struct StartLocationAvailability(bool Available, string? DisabledReason);

/// <summary>
/// Pure (engine-free) parser, query engine and availability checker for start-location
/// JSON data files (<c>game/assets/starts/start_locations.json</c> and
/// <c>game/assets/starts/start_locations_landmarks.json</c>).
/// </summary>
public static class StartLocationCatalog
{
    public const string EuropeLayerId = "europe-1944";
    public const string SolomonsLayerId = "solomons-1942";
    public const string EarthGlobeLayerId = "earth-globe";
    public const double EuropeOriginEasting = 691506.364;
    public const double EuropeOriginNorthing = 5455241.9;
    public const double FlatSquareHalfExtentMeters = 2_000_000.0;

    public static string KindGroupLabel(StartLocationKind kind) => kind switch
    {
        StartLocationKind.Airfield => "Airfield",
        StartLocationKind.City => "Cities",
        StartLocationKind.Landmark => "Landmarks",
        StartLocationKind.Mountain => "Mountains",
        _ => kind.ToString(),
    };

    public static string KindSingularLabel(StartLocationKind kind) => kind switch
    {
        StartLocationKind.Airfield => "Airfield",
        StartLocationKind.City => "City",
        StartLocationKind.Landmark => "Landmark",
        StartLocationKind.Mountain => "Mountain",
        _ => kind.ToString(),
    };

    public static StartLocationKind ParseKind(string value) => value.ToLowerInvariant() switch
    {
        "airfield" => StartLocationKind.Airfield,
        "city" => StartLocationKind.City,
        "landmark" => StartLocationKind.Landmark,
        "mountain" => StartLocationKind.Mountain,
        _ => throw new InvalidDataException($"Unknown start location kind '{value}'."),
    };

    public static StartLocationEntry[] ParseFile(string json)
    {
        using JsonDocument doc = JsonDocument.Parse(json);
        JsonElement root = doc.RootElement;
        if (!root.TryGetProperty("version", out JsonElement ver) || ver.GetInt32() != 1)
        {
            throw new InvalidDataException("Start locations JSON must declare version = 1.");
        }

        if (!root.TryGetProperty("altitude_reference", out JsonElement altRef)
            || !string.Equals(altRef.GetString(), "agl", StringComparison.OrdinalIgnoreCase))
        {
            throw new InvalidDataException("Start locations JSON must declare altitude_reference = 'agl'.");
        }

        if (!root.TryGetProperty("locations", out JsonElement locationsEl)
            || locationsEl.ValueKind != JsonValueKind.Array)
        {
            throw new InvalidDataException("Start locations JSON is missing a 'locations' array.");
        }

        var result = new List<StartLocationEntry>(locationsEl.GetArrayLength());
        foreach (JsonElement item in locationsEl.EnumerateArray())
        {
            string id = RequireString(item, "id");
            string label = RequireString(item, "label");
            string country = RequireString(item, "country");
            StartLocationKind kind = ParseKind(RequireString(item, "kind"));
            double lat = RequireDouble(item, "lat");
            double lon = RequireDouble(item, "lon");
            if (lat is < -90.0 or > 90.0 || lon is < -180.0 or > 180.0
                || !double.IsFinite(lat) || !double.IsFinite(lon))
            {
                throw new InvalidDataException($"Start location '{id}' has invalid WGS84 coordinates ({lat}, {lon}).");
            }

            double altitude = RequireDouble(item, "altitude_m");
            double heading = RequireDouble(item, "heading_deg");
            bool airborne = item.TryGetProperty("airborne", out JsonElement airEl)
                ? airEl.GetBoolean()
                : kind != StartLocationKind.Airfield;
            string layerId = item.TryGetProperty("layer_id", out JsonElement layerEl)
                ? layerEl.GetString() ?? ""
                : "";
            string regionId = item.TryGetProperty("region_id", out JsonElement regionEl)
                ? regionEl.GetString() ?? ""
                : "";
            bool globeOnly = item.TryGetProperty("globe_only", out JsonElement globeEl)
                && globeEl.GetBoolean();

            result.Add(new StartLocationEntry(
                id, label, country, kind, lat, lon, altitude, heading,
                airborne, layerId, regionId, globeOnly));
        }

        return result.ToArray();
    }

    public static StartLocationEntry[] Merge(params IEnumerable<StartLocationEntry>[] sources)
    {
        var merged = new List<StartLocationEntry>();
        var seen = new HashSet<string>(StringComparer.Ordinal);
        foreach (IEnumerable<StartLocationEntry> source in sources)
        {
            foreach (StartLocationEntry entry in source)
            {
                if (!seen.Add(entry.Id))
                {
                    throw new InvalidDataException($"Duplicate start location id '{entry.Id}'.");
                }

                merged.Add(entry);
            }
        }

        return merged.ToArray();
    }

    public static StartLocationEntry[] FromAirfieldCatalog(
        AirfieldCatalog catalog,
        MissionDate? missionDate = null)
    {
        AirfieldCatalog active = missionDate.HasValue ? catalog.FilterForDate(missionDate.Value) : catalog;
        var entries = new StartLocationEntry[active.Specs.Count];
        for (int i = 0; i < active.Specs.Count; i++)
        {
            AirfieldSpec spec = active.Specs[i];
            if (spec.IsDefault && string.Equals(spec.Id, "airfield", StringComparison.Ordinal))
            {
                entries[i] = new StartLocationEntry(
                    spec.Id,
                    "Normandy — Carpiquet Airfield (runway)",
                    spec.Country,
                    StartLocationKind.Airfield,
                    49.268483,
                    -0.357798,
                    0.0,
                    0.0,
                    Airborne: false,
                    LayerId: "",
                    RegionId: "",
                    GlobeOnly: false,
                    Tier: spec.Tier,
                    AirfieldRegion: spec.Region,
                    ActiveFrom: spec.ActiveFrom,
                    ActiveTo: spec.ActiveTo);
                continue;
            }

            if (AirfieldCatalog.IsSolomonsRegion(spec.Region))
            {
                AirfieldPlacementSpec solomonsResolved = AirfieldCatalog.ResolveForSolomons(spec);
                (double solSpawnLat, double solSpawnLon) = AirfieldCatalog.LocalGridToGeodeticDegreesForCrs(
                    solomonsResolved.SpawnEast,
                    solomonsResolved.SpawnNorth,
                    AirfieldCatalog.DefaultSolomonsOriginEasting,
                    AirfieldCatalog.DefaultSolomonsOriginNorthing,
                    AirfieldCatalog.SolomonsCrs);
                entries[i] = new StartLocationEntry(
                    spec.Id,
                    spec.Name,
                    spec.Country,
                    StartLocationKind.Airfield,
                    solSpawnLat,
                    solSpawnLon,
                    0.0,
                    solomonsResolved.TrueHeadingDeg,
                    Airborne: false,
                    LayerId: SolomonsLayerId,
                    RegionId: "",
                    GlobeOnly: true,
                    Tier: spec.Tier,
                    AirfieldRegion: spec.Region,
                    ActiveFrom: spec.ActiveFrom,
                    ActiveTo: spec.ActiveTo);
                continue;
            }

            if (AirfieldCatalog.IsPacificRegion(spec.Region))
            {
                (double pacSpawnLat, double pacSpawnLon) = AirfieldCatalog.ComputeRunwayThresholdGeodetic(spec);
                entries[i] = new StartLocationEntry(
                    spec.Id,
                    spec.Name,
                    spec.Country,
                    StartLocationKind.Airfield,
                    pacSpawnLat,
                    pacSpawnLon,
                    0.0,
                    spec.HeadingDeg,
                    Airborne: false,
                    LayerId: EarthGlobeLayerId,
                    RegionId: "",
                    GlobeOnly: true,
                    Tier: spec.Tier,
                    AirfieldRegion: spec.Region,
                    ActiveFrom: spec.ActiveFrom,
                    ActiveTo: spec.ActiveTo);
                continue;
            }

            AirfieldPlacementSpec resolved = AirfieldCatalog.Resolve(spec);
            (double spawnLat, double spawnLon) = AirfieldCatalog.LocalGridToGeodeticDegrees(
                resolved.SpawnEast, resolved.SpawnNorth);
            bool globeOnly = Math.Abs(resolved.SpawnEast) > FlatSquareHalfExtentMeters
                || Math.Abs(resolved.SpawnNorth) > FlatSquareHalfExtentMeters
                || string.Equals(spec.Region, "north-africa", StringComparison.OrdinalIgnoreCase);
            entries[i] = new StartLocationEntry(
                spec.Id,
                spec.Name,
                spec.Country,
                StartLocationKind.Airfield,
                spawnLat,
                spawnLon,
                0.0,
                resolved.TrueHeadingDeg,
                Airborne: false,
                LayerId: EuropeLayerId,
                RegionId: "",
                GlobeOnly: globeOnly,
                Tier: spec.Tier,
                AirfieldRegion: spec.Region,
                ActiveFrom: spec.ActiveFrom,
                ActiveTo: spec.ActiveTo);
        }

        return entries;
    }

    public static StartLocationEntry? FindById(
        IReadOnlyList<StartLocationEntry> entries, string? id)
    {
        if (string.IsNullOrWhiteSpace(id))
        {
            return null;
        }

        for (int i = 0; i < entries.Count; i++)
        {
            if (string.Equals(entries[i].Id, id, StringComparison.Ordinal))
            {
                return entries[i];
            }
        }

        return null;
    }

    public static string[] Countries(IReadOnlyList<StartLocationEntry> entries)
    {
        var set = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        var list = new List<string>();
        for (int i = 0; i < entries.Count; i++)
        {
            if (set.Add(entries[i].Country))
            {
                list.Add(entries[i].Country);
            }
        }

        list.Sort(StringComparer.OrdinalIgnoreCase);
        return list.ToArray();
    }

    public static StartLocationEntry[] ForCountry(
        IReadOnlyList<StartLocationEntry> entries, string country)
    {
        var list = new List<StartLocationEntry>();
        for (int i = 0; i < entries.Count; i++)
        {
            if (string.Equals(entries[i].Country, country, StringComparison.OrdinalIgnoreCase))
            {
                list.Add(entries[i]);
            }
        }

        SortByKindThenLabel(list);
        return list.ToArray();
    }

    public static StartLocationEntry[] Search(
        IReadOnlyList<StartLocationEntry> entries, string? query)
    {
        if (string.IsNullOrWhiteSpace(query))
        {
            return Array.Empty<StartLocationEntry>();
        }

        string[] tokens = query.Trim().Split(
            (char[]?)null, StringSplitOptions.RemoveEmptyEntries);
        var list = new List<StartLocationEntry>();
        for (int i = 0; i < entries.Count; i++)
        {
            StartLocationEntry entry = entries[i];
            bool allMatch = true;
            for (int t = 0; t < tokens.Length; t++)
            {
                string token = tokens[t];
                if (!ContainsIgnoreCase(entry.Label, token)
                    && !ContainsIgnoreCase(entry.Country, token)
                    && !ContainsIgnoreCase(entry.Id, token)
                    && !ContainsIgnoreCase(KindGroupLabel(entry.Kind), token)
                    && !ContainsIgnoreCase(KindSingularLabel(entry.Kind), token)
                    && !(entry.Kind == StartLocationKind.Airfield
                        && ((entry.Tier == 1 && token.Equals("t1", StringComparison.OrdinalIgnoreCase))
                            || (entry.Tier == 2 && token.Equals("t2", StringComparison.OrdinalIgnoreCase))
                            || (entry.Tier == 3 && token.Equals("t3", StringComparison.OrdinalIgnoreCase))))
                    && !(entry.GlobeOnly && ContainsIgnoreCase("globe", token)))
                {
                    allMatch = false;
                    break;
                }
            }

            if (allMatch)
            {
                list.Add(entry);
            }
        }

        list.Sort(static (a, b) =>
        {
            int cmp = StringComparer.OrdinalIgnoreCase.Compare(a.Country, b.Country);
            if (cmp != 0)
            {
                return cmp;
            }

            cmp = a.Kind.CompareTo(b.Kind);
            if (cmp != 0)
            {
                return cmp;
            }

            cmp = StringComparer.OrdinalIgnoreCase.Compare(a.Label, b.Label);
            return cmp != 0 ? cmp : StringComparer.Ordinal.Compare(a.Id, b.Id);
        });
        return list.ToArray();
    }

    public static StartLocationAvailability CheckAvailability(
        StartLocationEntry entry,
        Func<string, bool> isTerrainLayerInstalled,
        Func<string, bool> isRegionInstalled,
        bool isGeodeticInstalled)
    {
        if (entry.Kind == StartLocationKind.Airfield
            && entry.LayerId.Length == 0
            && !entry.GlobeOnly)
        {
            return new StartLocationAvailability(true, null);
        }

        if (string.Equals(entry.LayerId, SolomonsLayerId, StringComparison.OrdinalIgnoreCase))
        {
            if (!isTerrainLayerInstalled(SolomonsLayerId))
            {
                return new StartLocationAvailability(false, "Solomon Islands terrain pack not installed");
            }

            if (entry.GlobeOnly && !isGeodeticInstalled)
            {
                return new StartLocationAvailability(false, "Solomon Islands geodetic terrain not installed");
            }

            return new StartLocationAvailability(true, null);
        }

        if (string.Equals(entry.LayerId, EarthGlobeLayerId, StringComparison.OrdinalIgnoreCase))
        {
            if (!isTerrainLayerInstalled(EarthGlobeLayerId))
            {
                return new StartLocationAvailability(false, "Universal Globe base data not installed");
            }

            return new StartLocationAvailability(true, null);
        }

        if (!isTerrainLayerInstalled(EuropeLayerId))
        {
            return new StartLocationAvailability(false, "Europe terrain not installed");
        }

        if (entry.GlobeOnly && !isGeodeticInstalled)
        {
            return new StartLocationAvailability(false, "Geodetic globe terrain not installed");
        }

        if (entry.LayerId.Length > 0
            && !string.Equals(entry.LayerId, EuropeLayerId, StringComparison.Ordinal)
            && !isTerrainLayerInstalled(entry.LayerId))
        {
            return new StartLocationAvailability(false, $"Terrain layer '{entry.LayerId}' not installed");
        }

        if (entry.RegionId.Length > 0 && !isRegionInstalled(entry.RegionId))
        {
            return new StartLocationAvailability(false, $"Region '{entry.RegionId}' not installed");
        }

        return new StartLocationAvailability(true, null);
    }

    public static string[] DistinctMountainPatchLayers(IReadOnlyList<StartLocationEntry> entries)
    {
        var seen = new HashSet<string>(StringComparer.Ordinal);
        var layers = new List<string>();
        for (int i = 0; i < entries.Count; i++)
        {
            StartLocationEntry entry = entries[i];
            if (entry.Kind == StartLocationKind.Mountain
                && entry.LayerId.Length > 0
                && !string.Equals(entry.LayerId, EuropeLayerId, StringComparison.Ordinal)
                && !string.Equals(entry.LayerId, SolomonsLayerId, StringComparison.Ordinal)
                && !string.Equals(entry.LayerId, EarthGlobeLayerId, StringComparison.Ordinal)
                && seen.Add(entry.LayerId))
            {
                layers.Add(entry.LayerId);
            }
        }

        return layers.ToArray();
    }

    private static void SortByKindThenLabel(List<StartLocationEntry> list)
    {
        list.Sort(static (a, b) =>
        {
            int cmp = a.Kind.CompareTo(b.Kind);
            if (cmp != 0)
            {
                return cmp;
            }

            cmp = StringComparer.OrdinalIgnoreCase.Compare(a.Label, b.Label);
            return cmp != 0 ? cmp : StringComparer.Ordinal.Compare(a.Id, b.Id);
        });
    }

    private static bool ContainsIgnoreCase(string haystack, string needle) =>
        haystack.IndexOf(needle, StringComparison.OrdinalIgnoreCase) >= 0;

    private static string RequireString(JsonElement obj, string name)
    {
        if (!obj.TryGetProperty(name, out JsonElement el) || el.ValueKind != JsonValueKind.String)
        {
            throw new InvalidDataException($"Start location entry is missing string field '{name}'.");
        }

        string value = el.GetString() ?? "";
        if (string.IsNullOrWhiteSpace(value))
        {
            throw new InvalidDataException($"Start location field '{name}' must not be empty.");
        }

        return value;
    }

    private static double RequireDouble(JsonElement obj, string name)
    {
        if (!obj.TryGetProperty(name, out JsonElement el) || el.ValueKind != JsonValueKind.Number)
        {
            throw new InvalidDataException($"Start location entry is missing numeric field '{name}'.");
        }

        return el.GetDouble();
    }
}
