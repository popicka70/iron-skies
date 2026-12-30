using System;
using System.Collections.Generic;
using System.IO;
using System.Text.Json;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.World;

/// <summary>Cartographic feature classification for the military navigation chart (ADR-0071 / Spec 0171).</summary>
public enum NavPlaceKind : byte
{
    Capital = 0,
    MajorCity = 1,
    Town = 2,
    StrategicTown = 3,
    Landmark = 4,
    Port = 5,
    Dam = 6,
    Peak = 7,
    StrategicFacility = 8,
    OperationSector = 9,
}

/// <summary>Immutable geographic place entry rendered on both Compact and Large navigation charts.</summary>
public readonly record struct NavPlaceEntry(
    string Name,
    string Subtitle,
    NavPlaceKind Kind,
    double EastM,
    double NorthM,
    double LatDeg,
    double LonDeg,
    double ElevationM,
    byte Priority,
    string Tag = "");

/// <summary>Immutable named river polyline with precomputed ENU and WGS84 bounds for O(1) culling.</summary>
public sealed class NavRiverEntry
{
    public string Name { get; }
    public float WidthMeters { get; }
    public double[] EastM { get; }
    public double[] NorthM { get; }
    public double[] LatDeg { get; }
    public double[] LonDeg { get; }
    public double MinEastM { get; }
    public double MaxEastM { get; }
    public double MinNorthM { get; }
    public double MaxNorthM { get; }
    public double MinLatDeg { get; }
    public double MaxLatDeg { get; }
    public double MinLonDeg { get; }
    public double MaxLonDeg { get; }

    public NavRiverEntry(
        string name,
        float widthMeters,
        double[] eastM,
        double[] northM,
        double[] latDeg,
        double[] lonDeg)
    {
        Name = name ?? string.Empty;
        WidthMeters = widthMeters;
        EastM = eastM ?? Array.Empty<double>();
        NorthM = northM ?? Array.Empty<double>();
        LatDeg = latDeg ?? Array.Empty<double>();
        LonDeg = lonDeg ?? Array.Empty<double>();

        double minE = double.MaxValue, maxE = double.MinValue;
        double minN = double.MaxValue, maxN = double.MinValue;
        double minLat = double.MaxValue, maxLat = double.MinValue;
        double minLon = double.MaxValue, maxLon = double.MinValue;

        int n = EastM.Length;
        for (int i = 0; i < n; i++)
        {
            double e = EastM[i], no = NorthM[i];
            if (e < minE) minE = e;
            if (e > maxE) maxE = e;
            if (no < minN) minN = no;
            if (no > maxN) maxN = no;
        }

        int gn = LatDeg.Length;
        for (int i = 0; i < gn; i++)
        {
            double la = LatDeg[i], lo = LonDeg[i];
            if (la < minLat) minLat = la;
            if (la > maxLat) maxLat = la;
            if (lo < minLon) minLon = lo;
            if (lo > maxLon) maxLon = lo;
        }

        MinEastM = n > 0 ? minE : 0.0;
        MaxEastM = n > 0 ? maxE : 0.0;
        MinNorthM = n > 0 ? minN : 0.0;
        MaxNorthM = n > 0 ? maxN : 0.0;
        MinLatDeg = gn > 0 ? minLat : 0.0;
        MaxLatDeg = gn > 0 ? maxLat : 0.0;
        MinLonDeg = gn > 0 ? minLon : 0.0;
        MaxLonDeg = gn > 0 ? maxLon : 0.0;
    }

    public int PointCount => EastM.Length;

    public bool IntersectsEnu(double minE, double maxE, double minN, double maxN) =>
        MaxEastM >= minE && MinEastM <= maxE && MaxNorthM >= minN && MinNorthM <= maxN;

    public bool IntersectsGeo(double minLat, double maxLat, double minLon, double maxLon) =>
        LatDeg.Length >= 2 && MaxLatDeg >= minLat && MinLatDeg <= maxLat && MaxLonDeg >= minLon && MinLonDeg <= maxLon;
}

/// <summary>Compact pre-projected railway or road polyline segment for fast chart rendering.</summary>
public readonly record struct NavCorridorSegment(
    double East0,
    double North0,
    double East1,
    double North1,
    double Lat0,
    double Lon0,
    double Lat1,
    double Lon1,
    byte ClassKind,
    bool IsRail);

/// <summary>Raw entry parsed from <c>game/assets/starts/nav_gazetteer.json</c>.</summary>
public readonly record struct NavGazetteerRecord(
    string Id,
    string Name,
    string Region,
    NavPlaceKind Kind,
    double LatDeg,
    double LonDeg,
    double ElevationM,
    byte Priority);

/// <summary>Pure engine-free parser for <c>game/assets/starts/nav_gazetteer.json</c>.</summary>
public static class NavGazetteerParser
{
    public static NavGazetteerRecord[] Parse(string json)
    {
        if (string.IsNullOrWhiteSpace(json))
            return Array.Empty<NavGazetteerRecord>();

        using JsonDocument doc = JsonDocument.Parse(json);
        JsonElement root = doc.RootElement;
        if (!root.TryGetProperty("version", out JsonElement verEl) || verEl.GetInt32() != 1)
            throw new InvalidDataException("nav_gazetteer.json must declare version = 1.");
        if (!root.TryGetProperty("places", out JsonElement placesEl) || placesEl.ValueKind != JsonValueKind.Array)
            throw new InvalidDataException("nav_gazetteer.json missing 'places' array.");

        var list = new List<NavGazetteerRecord>(placesEl.GetArrayLength());
        var seen = new HashSet<string>(StringComparer.OrdinalIgnoreCase);

        foreach (JsonElement item in placesEl.EnumerateArray())
        {
            string id = item.TryGetProperty("id", out JsonElement idEl) ? (idEl.GetString() ?? string.Empty).Trim() : string.Empty;
            string name = item.TryGetProperty("name", out JsonElement nEl) ? (nEl.GetString() ?? string.Empty).Trim() : string.Empty;
            if (id.Length == 0 || name.Length == 0)
                throw new InvalidDataException("nav_gazetteer.json entry requires non-empty id and name.");
            if (!seen.Add(id))
                throw new InvalidDataException($"Duplicate nav_gazetteer.json id '{id}'.");

            string region = item.TryGetProperty("region", out JsonElement rEl) ? (rEl.GetString() ?? string.Empty).Trim() : string.Empty;
            string kindStr = item.TryGetProperty("kind", out JsonElement kEl) ? (kEl.GetString() ?? "town").Trim() : "town";
            NavPlaceKind kind = ParseKind(kindStr);

            double lat = item.GetProperty("lat").GetDouble();
            double lon = item.GetProperty("lon").GetDouble();
            if (!double.IsFinite(lat) || !double.IsFinite(lon) || lat < -89.9 || lat > 89.9 || lon < -180.0 || lon > 180.0)
                throw new InvalidDataException($"Invalid coordinates for nav_gazetteer entry '{id}'.");

            double elev = item.TryGetProperty("elevM", out JsonElement eEl) && eEl.TryGetDouble(out double ev) && double.IsFinite(ev)
                ? ev : 0.0;
            byte prio = item.TryGetProperty("priority", out JsonElement pEl) && pEl.TryGetInt32(out int pv)
                ? (byte)System.Math.Clamp(pv, 1, 10)
                : DefaultPriorityFor(kind);

            list.Add(new NavGazetteerRecord(id, name, region, kind, lat, lon, elev, prio));
        }

        return list.ToArray();
    }

    public static NavPlaceKind ParseKind(string raw) => raw.ToLowerInvariant() switch
    {
        "capital" => NavPlaceKind.Capital,
        "city" or "major_city" => NavPlaceKind.MajorCity,
        "strategic" or "strategic_town" or "battlefield" => NavPlaceKind.StrategicTown,
        "landmark" => NavPlaceKind.Landmark,
        "port" => NavPlaceKind.Port,
        "dam" => NavPlaceKind.Dam,
        "peak" or "mountain" => NavPlaceKind.Peak,
        "facility" or "strategic_facility" => NavPlaceKind.StrategicFacility,
        _ => NavPlaceKind.Town,
    };

    public static byte DefaultPriorityFor(NavPlaceKind kind) => kind switch
    {
        NavPlaceKind.OperationSector => 10,
        NavPlaceKind.Capital => 9,
        NavPlaceKind.MajorCity => 8,
        NavPlaceKind.StrategicTown => 7,
        NavPlaceKind.Port => 6,
        NavPlaceKind.Dam => 6,
        NavPlaceKind.StrategicFacility => 6,
        NavPlaceKind.Town => 5,
        NavPlaceKind.Peak => 4,
        NavPlaceKind.Landmark => 3,
        _ => 4,
    };
}

/// <summary>
/// Unified immutable navigation catalog holding places, rivers, and lazily streamed rail/road
/// corridors for both Compact and Large military navigation charts (ADR-0071 / Spec 0171).
/// Deduplicates nearby same-name places so capitals, regional towns, landmarks, ports, dams,
/// and active Online Operation sectors never double-label.
/// </summary>
public sealed class NavigationChartCatalog
{
    public NavPlaceEntry[] Places { get; private set; } = Array.Empty<NavPlaceEntry>();
    public NavRiverEntry[] Rivers { get; private set; } = Array.Empty<NavRiverEntry>();
    public NavCorridorSegment[] RailSegments { get; private set; } = Array.Empty<NavCorridorSegment>();
    public NavCorridorSegment[] RoadSegments { get; private set; } = Array.Empty<NavCorridorSegment>();

    public void SetBaseData(NavPlaceEntry[]? places, NavRiverEntry[]? rivers)
    {
        Places = DeduplicateAndSortPlaces(places);
        Rivers = rivers ?? Array.Empty<NavRiverEntry>();
    }

    public void SetCorridors(NavCorridorSegment[]? railSegments, NavCorridorSegment[]? roadSegments)
    {
        RailSegments = railSegments ?? Array.Empty<NavCorridorSegment>();
        RoadSegments = roadSegments ?? Array.Empty<NavCorridorSegment>();
    }

    /// <summary>
    /// Deduplicates entries with identical normalized names within ~12 km (keeping the higher
    /// priority entry) and sorts descending by priority so zoom decluttering picks the most
    /// navigationally important settlements and features first.
    /// </summary>
    public static NavPlaceEntry[] DeduplicateAndSortPlaces(NavPlaceEntry[]? raw)
    {
        if (raw is null || raw.Length == 0)
            return Array.Empty<NavPlaceEntry>();

        var sorted = new NavPlaceEntry[raw.Length];
        Array.Copy(raw, sorted, raw.Length);
        Array.Sort(sorted, static (a, b) =>
        {
            int p = b.Priority.CompareTo(a.Priority);
            if (p != 0) return p;
            int k = ((int)a.Kind).CompareTo((int)b.Kind);
            if (k != 0) return k;
            return string.Compare(a.Name, b.Name, StringComparison.OrdinalIgnoreCase);
        });

        var kept = new List<NavPlaceEntry>(sorted.Length);
        for (int i = 0; i < sorted.Length; i++)
        {
            NavPlaceEntry candidate = sorted[i];
            if (string.IsNullOrWhiteSpace(candidate.Name)) continue;
            if (!double.IsFinite(candidate.LatDeg) || !double.IsFinite(candidate.LonDeg)) continue;

            bool duplicate = false;
            for (int j = 0; j < kept.Count; j++)
            {
                NavPlaceEntry existing = kept[j];
                if (!string.Equals(existing.Name, candidate.Name, StringComparison.OrdinalIgnoreCase))
                    continue;
                double dLat = DeterministicMath.Abs(existing.LatDeg - candidate.LatDeg);
                double dLon = DeterministicMath.Abs(existing.LonDeg - candidate.LonDeg);
                if (dLat < 0.14 && dLon < 0.22)
                {
                    duplicate = true;
                    break;
                }
            }

            if (!duplicate) kept.Add(candidate);
        }

        return kept.ToArray();
    }

    /// <summary>
    /// Returns whether a place kind should be considered visible at the given chart half-extent
    /// so wide continental views stay crisp while tactical/sector views reveal every town, peak,
    /// dam, port, and landmark.
    /// </summary>
    public static bool IsPlaceVisibleAtExtent(NavPlaceKind kind, double halfExtentMeters, bool largeMap) => kind switch
    {
        NavPlaceKind.OperationSector => true,
        NavPlaceKind.Capital => true,
        NavPlaceKind.MajorCity => halfExtentMeters <= (largeMap ? 450_000.0 : 320_000.0),
        NavPlaceKind.StrategicTown => halfExtentMeters <= (largeMap ? 260_000.0 : 180_000.0),
        NavPlaceKind.Port => halfExtentMeters <= (largeMap ? 200_000.0 : 100_000.0),
        NavPlaceKind.Dam => halfExtentMeters <= (largeMap ? 180_000.0 : 80_000.0),
        NavPlaceKind.StrategicFacility => halfExtentMeters <= (largeMap ? 160_000.0 : 75_000.0),
        NavPlaceKind.Town => halfExtentMeters <= (largeMap ? 170_000.0 : 85_000.0),
        NavPlaceKind.Peak => halfExtentMeters <= (largeMap ? 240_000.0 : 95_000.0),
        NavPlaceKind.Landmark => halfExtentMeters <= (largeMap ? 75_000.0 : 32_000.0),
        _ => halfExtentMeters <= 80_000.0,
    };
}
