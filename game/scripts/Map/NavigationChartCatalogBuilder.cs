using System;
using System.Collections.Generic;
using System.Text.Json;
using Godot;
using IronSkies.FlightModel.Online;
using IronSkies.FlightModel.World;
using IronSkies.Game.World;
using FileAccess = Godot.FileAccess;

namespace IronSkies.Game.Map;

/// <summary>
/// Builds a unified <see cref="NavigationChartCatalog"/> once per mission/session from
/// <c>start_locations.json</c>, <c>start_locations_landmarks.json</c>,
/// <c>nav_gazetteer.json</c>, <c>maritime_ports.json</c>, <c>dams.json</c>,
/// <c>strategic_facilities.json</c>, and <c>europe-rivers.json</c> (ADR-0071 / Spec 0171).
/// Works identically in editor, exported <c>.pck</c>, flat, and <c>--globe</c> modes.
/// </summary>
internal static class NavigationChartCatalogBuilder
{
    private const string NavGazetteerPath = "res://assets/starts/nav_gazetteer.json";
    private const string MaritimePortsPath = "res://assets/traffic/maritime_ports.json";
    private const string DamsPath = "res://assets/structures/dams.json";
    private const string StrategicFacilitiesPath = "res://assets/structures/strategic_facilities.json";
    private const string EuropeRiversPath = "res://assets/water/europe-rivers.json";

    private static readonly JsonSerializerOptions JsonOpts = new()
    {
        PropertyNameCaseInsensitive = true,
    };

    private static NavPlaceEntry[]? _cachedBasePlaces;
    private static double _cachedOriginE = double.NaN;
    private static double _cachedOriginN = double.NaN;
    private static NavRiverEntry[]? _cachedRivers;

    public static NavigationChartCatalog Build(TerrainOrigin origin, RiverData? localRivers = null)
    {
        var catalog = new NavigationChartCatalog();
        NavPlaceEntry[] places = GetOrBuildBasePlaces(origin);
        NavRiverEntry[] rivers = GetOrBuildRivers(origin, localRivers);
        catalog.SetBaseData(places, rivers);
        return catalog;
    }

    private static NavPlaceEntry[] GetOrBuildBasePlaces(TerrainOrigin origin)
    {
        if (_cachedBasePlaces is not null
            && Math.Abs(_cachedOriginE - origin.Easting) < 0.01
            && Math.Abs(_cachedOriginN - origin.Northing) < 0.01)
        {
            return _cachedBasePlaces;
        }

        var list = new List<NavPlaceEntry>(1024);

        // 1. Hand-authored cities, mountains, and landmarks from StartLocationCatalog.
        IReadOnlyList<StartLocationEntry> starts = TheatreCatalog.StartLocations;
        for (int i = 0; i < starts.Count; i++)
        {
            StartLocationEntry s = starts[i];
            if (s.Kind == StartLocationKind.Airfield) continue;

            NavPlaceKind kind;
            byte prio;
            if (s.Kind == StartLocationKind.City)
            {
                bool isCap = s.Id.StartsWith("capital-", StringComparison.OrdinalIgnoreCase);
                kind = isCap ? NavPlaceKind.Capital : NavPlaceKind.MajorCity;
                prio = isCap ? (byte)9 : (byte)8;
            }
            else if (s.Kind == StartLocationKind.Mountain)
            {
                kind = NavPlaceKind.Peak;
                prio = 5;
            }
            else
            {
                kind = NavPlaceKind.Landmark;
                prio = 3;
            }

            SafeProjectToLocal(s.Latitude, s.Longitude, origin, out double e, out double n);
            list.Add(new NavPlaceEntry(
                s.Label, s.Country, kind, e, n, s.Latitude, s.Longitude, s.AltitudeMeters, prio));
        }

        // 2. WW2 regional military navigation gazetteer (towns, crossroads, battlefields).
        string gazText = ReadResText(NavGazetteerPath);
        if (!string.IsNullOrWhiteSpace(gazText))
        {
            try
            {
                NavGazetteerRecord[] records = NavGazetteerParser.Parse(gazText);
                for (int i = 0; i < records.Length; i++)
                {
                    NavGazetteerRecord r = records[i];
                    SafeProjectToLocal(r.LatDeg, r.LonDeg, origin, out double e, out double n);
                    list.Add(new NavPlaceEntry(
                        r.Name, r.Region, r.Kind, e, n, r.LatDeg, r.LonDeg, r.ElevationM, r.Priority));
                }
            }
            catch (Exception ex)
            {
                GD.PushWarning($"[navmap] failed to parse {NavGazetteerPath}: {ex.Message}");
            }
        }

        // 3. Maritime ports & naval bases.
        string portsText = ReadResText(MaritimePortsPath);
        if (!string.IsNullOrWhiteSpace(portsText))
        {
            try
            {
                using JsonDocument doc = JsonDocument.Parse(portsText);
                if (doc.RootElement.TryGetProperty("ports", out JsonElement portsEl) && portsEl.ValueKind == JsonValueKind.Array)
                {
                    foreach (JsonElement p in portsEl.EnumerateArray())
                    {
                        string name = p.TryGetProperty("name", out JsonElement nEl) ? (nEl.GetString() ?? "") : "";
                        if (string.IsNullOrWhiteSpace(name)) continue;
                        double lat = p.GetProperty("lat").GetDouble();
                        double lon = p.GetProperty("lon").GetDouble();
                        string kindStr = p.TryGetProperty("kind", out JsonElement kEl) ? (kEl.GetString() ?? "Port") : "Port";
                        SafeProjectToLocal(lat, lon, origin, out double e, out double n);
                        list.Add(new NavPlaceEntry(name, kindStr, NavPlaceKind.Port, e, n, lat, lon, 0.0, 6));
                    }
                }
            }
            catch (Exception ex)
            {
                GD.PushWarning($"[navmap] failed to parse {MaritimePortsPath}: {ex.Message}");
            }
        }

        // 4. Strategic industrial/fuel/ammo facilities.
        string facText = ReadResText(StrategicFacilitiesPath);
        if (!string.IsNullOrWhiteSpace(facText))
        {
            try
            {
                using JsonDocument doc = JsonDocument.Parse(facText);
                if (doc.RootElement.TryGetProperty("facilities", out JsonElement fEl) && fEl.ValueKind == JsonValueKind.Array)
                {
                    foreach (JsonElement f in fEl.EnumerateArray())
                    {
                        string name = f.TryGetProperty("name", out JsonElement nEl) ? (nEl.GetString() ?? "") : "";
                        if (string.IsNullOrWhiteSpace(name)) continue;
                        if (!f.TryGetProperty("latitude", out JsonElement latEl) || !f.TryGetProperty("longitude", out JsonElement lonEl))
                            continue;
                        double lat = latEl.GetDouble();
                        double lon = lonEl.GetDouble();
                        string cat = f.TryGetProperty("category", out JsonElement cEl) ? (cEl.GetString() ?? "") : "";
                        SafeProjectToLocal(lat, lon, origin, out double e, out double n);
                        list.Add(new NavPlaceEntry(name, cat, NavPlaceKind.StrategicFacility, e, n, lat, lon, 0.0, 6));
                    }
                }
            }
            catch (Exception ex)
            {
                GD.PushWarning($"[navmap] failed to parse {StrategicFacilitiesPath}: {ex.Message}");
            }
        }

        // 5. Major dams (dams.json).
        string damsText = ReadResText(DamsPath);
        if (!string.IsNullOrWhiteSpace(damsText))
        {
            try
            {
                using JsonDocument doc = JsonDocument.Parse(damsText);
                if (doc.RootElement.TryGetProperty("dams", out JsonElement dEl) && dEl.ValueKind == JsonValueKind.Array)
                {
                    foreach (JsonElement d in dEl.EnumerateArray())
                    {
                        string id = d.TryGetProperty("id", out JsonElement idEl) ? (idEl.GetString() ?? "") : "";
                        string name = d.TryGetProperty("name", out JsonElement nEl) ? (nEl.GetString() ?? "") : "";
                        if (string.IsNullOrWhiteSpace(name)) name = FormatSlugName(id);
                        if (string.IsNullOrWhiteSpace(name)) continue;
                        if (!d.TryGetProperty("latitude", out JsonElement latEl) || !d.TryGetProperty("longitude", out JsonElement lonEl))
                            continue;
                        double lat = latEl.GetDouble();
                        double lon = lonEl.GetDouble();
                        double elev = d.TryGetProperty("crestAltitudeM", out JsonElement cEl) && cEl.TryGetDouble(out double ce) ? ce : 0.0;
                        SafeProjectToLocal(lat, lon, origin, out double e, out double n);
                        list.Add(new NavPlaceEntry(name, "Dam", NavPlaceKind.Dam, e, n, lat, lon, elev, 6));
                    }
                }
            }
            catch (Exception ex)
            {
                GD.PushWarning($"[navmap] failed to parse {DamsPath}: {ex.Message}");
            }
        }

        _cachedBasePlaces = NavigationChartCatalog.DeduplicateAndSortPlaces(list.ToArray());
        _cachedOriginE = origin.Easting;
        _cachedOriginN = origin.Northing;
        return _cachedBasePlaces;
    }

    private static NavRiverEntry[] GetOrBuildRivers(TerrainOrigin origin, RiverData? localRivers)
    {
        if (localRivers is null && _cachedRivers is not null
            && Math.Abs(_cachedOriginE - origin.Easting) < 0.01
            && Math.Abs(_cachedOriginN - origin.Northing) < 0.01)
        {
            return _cachedRivers;
        }

        var result = new List<NavRiverEntry>(256);

        // 1. Continental named rivers (Natural Earth 1:10m, PD).
        string rivText = ReadResText(EuropeRiversPath);
        if (!string.IsNullOrWhiteSpace(rivText))
        {
            try
            {
                using JsonDocument doc = JsonDocument.Parse(rivText);
                double fileOriginE = origin.Easting;
                double fileOriginN = origin.Northing;
                if (doc.RootElement.TryGetProperty("origin", out JsonElement origEl))
                {
                    if (origEl.TryGetProperty("easting", out JsonElement oe)) fileOriginE = oe.GetDouble();
                    if (origEl.TryGetProperty("northing", out JsonElement on)) fileOriginN = on.GetDouble();
                }

                if (doc.RootElement.TryGetProperty("rivers", out JsonElement arr) && arr.ValueKind == JsonValueKind.Array)
                {
                    foreach (JsonElement r in arr.EnumerateArray())
                    {
                        string name = r.TryGetProperty("name", out JsonElement nEl) ? (nEl.GetString() ?? "") : "";
                        float width = r.TryGetProperty("width", out JsonElement wEl) ? (float)wEl.GetDouble() : 40.0f;
                        if (!r.TryGetProperty("points", out JsonElement ptsEl) || ptsEl.ValueKind != JsonValueKind.Array)
                            continue;
                        int count = ptsEl.GetArrayLength();
                        if (count < 2) continue;

                        var eArr = new double[count];
                        var nArr = new double[count];
                        var latArr = new double[count];
                        var lonArr = new double[count];
                        int valid = 0;
                        bool allGeoValid = true;

                        foreach (JsonElement pt in ptsEl.EnumerateArray())
                        {
                            if (pt.GetArrayLength() < 2) continue;
                            double le = pt[0].GetDouble();
                            double ln = pt[1].GetDouble();
                            double eastLocal = le + (fileOriginE - origin.Easting);
                            double northLocal = ln + (fileOriginN - origin.Northing);
                            eArr[valid] = eastLocal;
                            nArr[valid] = northLocal;
                            if (TryUnprojectToLatLon(fileOriginE + le, fileOriginN + ln, out double la, out double lo))
                            {
                                latArr[valid] = la;
                                lonArr[valid] = lo;
                            }
                            else
                            {
                                allGeoValid = false;
                            }
                            valid++;
                        }

                        if (valid < 2) continue;
                        if (valid != count)
                        {
                            Array.Resize(ref eArr, valid);
                            Array.Resize(ref nArr, valid);
                            Array.Resize(ref latArr, valid);
                            Array.Resize(ref lonArr, valid);
                        }

                        result.Add(new NavRiverEntry(
                            name, width, eArr, nArr,
                            allGeoValid ? latArr : Array.Empty<double>(),
                            allGeoValid ? lonArr : Array.Empty<double>()));
                    }
                }
            }
            catch (Exception ex)
            {
                GD.PushWarning($"[navmap] failed to parse {EuropeRiversPath}: {ex.Message}");
            }
        }

        // 2. Append regional OSM waterways from RiverData (e.g. Normandy Orne/Seulles/Vire) when present.
        if (localRivers is not null)
        {
            for (int i = 0; i < localRivers.Lines.Count; i++)
            {
                RiverData.Line line = localRivers.Lines[i];
                if (line.Points.Length < 2) continue;
                if (!line.Name.StartsWith("OSM", StringComparison.OrdinalIgnoreCase)) continue;

                int count = line.Points.Length;
                var eArr = new double[count];
                var nArr = new double[count];
                var latArr = new double[count];
                var lonArr = new double[count];
                bool allGeo = true;
                for (int k = 0; k < count; k++)
                {
                    eArr[k] = line.Points[k].X;
                    nArr[k] = line.Points[k].Y;
                    if (TryUnprojectToLatLon(origin.Easting + eArr[k], origin.Northing + nArr[k], out double la, out double lo))
                    {
                        latArr[k] = la;
                        lonArr[k] = lo;
                    }
                    else
                    {
                        allGeo = false;
                    }
                }

                result.Add(new NavRiverEntry(
                    string.Empty, line.Width, eArr, nArr,
                    allGeo ? latArr : Array.Empty<double>(),
                    allGeo ? lonArr : Array.Empty<double>()));
            }
        }

        NavRiverEntry[] built = result.ToArray();
        if (localRivers is null)
        {
            _cachedRivers = built;
        }
        return built;
    }

    internal static void SafeProjectToLocal(double latDeg, double lonDeg, TerrainOrigin origin, out double eastM, out double northM)
    {
        if (GlobeGeodesy.TryProject(GlobeGeodesy.Geodetic.FromDegrees(latDeg, lonDeg), out GlobeGeodesy.Utm utm))
        {
            eastM = utm.East - origin.Easting;
            northM = utm.North - origin.Northing;
            return;
        }

        // Far-eastern fallback approximate local metres (for display when flat UTM30 domain is exceeded).
        double dLat = latDeg - 49.2;
        double dLon = lonDeg + 0.36;
        eastM = dLon * 111_132.92 * Math.Cos(latDeg * Math.PI / 180.0);
        northM = dLat * 111_132.92;
    }

    internal static bool TryUnprojectToLatLon(double utmEast, double utmNorth, out double latDeg, out double lonDeg)
    {
        try
        {
            GlobeGeodesy.Geodetic g = GlobeGeodesy.Unproject(utmEast, utmNorth);
            latDeg = g.Latitude / GlobeGeodesy.Degrees;
            lonDeg = g.Longitude / GlobeGeodesy.Degrees;
            return double.IsFinite(latDeg) && double.IsFinite(lonDeg);
        }
        catch
        {
            latDeg = 0.0;
            lonDeg = 0.0;
            return false;
        }
    }

    private static string ReadResText(string resPath)
    {
        if (!FileAccess.FileExists(resPath))
            return string.Empty;
        return FileAccess.GetFileAsString(resPath);
    }

    private static string FormatSlugName(string slug)
    {
        if (string.IsNullOrWhiteSpace(slug)) return string.Empty;
        string[] parts = slug.Split('-', StringSplitOptions.RemoveEmptyEntries);
        for (int i = 0; i < parts.Length; i++)
        {
            if (parts[i].Length > 0)
                parts[i] = char.ToUpperInvariant(parts[i][0]) + parts[i].Substring(1);
        }
        return string.Join(' ', parts);
    }
}
