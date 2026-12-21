using System;
using System.IO;
using System.Text.Json;
using System.Text.Json.Serialization;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Traffic;

/// <summary>
/// Zero-allocation quarterly 1940–1945 historical faction-control polygon catalog
/// (ADR-0036 / Spec 0068). Resolves owning faction at any <c>(MissionDate, lonDeg, latDeg)</c>
/// for mission-aware traffic dispatch across Europe and North Africa.
/// </summary>
public sealed class FrontlineCatalog
{
    private readonly struct PolygonRecord
    {
        public readonly TrafficFaction Faction;
        public readonly int VertexStart;
        public readonly int VertexCount;
        public readonly double MinLon;
        public readonly double MaxLon;
        public readonly double MinLat;
        public readonly double MaxLat;

        public PolygonRecord(
            TrafficFaction faction,
            int vertexStart,
            int vertexCount,
            double minLon,
            double maxLon,
            double minLat,
            double maxLat)
        {
            Faction = faction;
            VertexStart = vertexStart;
            VertexCount = vertexCount;
            MinLon = minLon;
            MaxLon = maxLon;
            MinLat = minLat;
            MaxLat = maxLat;
        }
    }

    private readonly struct SnapshotRecord
    {
        public readonly int FromPacked;
        public readonly int ToPacked;
        public readonly int PolyStart;
        public readonly int PolyCount;

        public SnapshotRecord(int fromPacked, int toPacked, int polyStart, int polyCount)
        {
            FromPacked = fromPacked;
            ToPacked = toPacked;
            PolyStart = polyStart;
            PolyCount = polyCount;
        }
    }

    private readonly SnapshotRecord[] _snapshots;
    private readonly PolygonRecord[] _polygons;
    private readonly double[] _lons;
    private readonly double[] _lats;

    private FrontlineCatalog(
        SnapshotRecord[] snapshots,
        PolygonRecord[] polygons,
        double[] lons,
        double[] lats)
    {
        _snapshots = snapshots;
        _polygons = polygons;
        _lons = lons;
        _lats = lats;
    }

    public int SnapshotCount => _snapshots.Length;
    public int PolygonCount => _polygons.Length;

    public static FrontlineCatalog Load(string path) => Parse(File.ReadAllText(path));

    public static FrontlineCatalog Parse(string json)
    {
        FrontlineFile? file = JsonSerializer.Deserialize(json, FrontlineJsonContext.Default.FrontlineFile);
        if (file is null || file.Version != 1 || file.Snapshots is not { Length: > 0 })
        {
            throw new InvalidDataException("Invalid frontlines.json catalog.");
        }

        int totalPolys = 0;
        int totalVerts = 0;
        for (int s = 0; s < file.Snapshots.Length; s++)
        {
            FrontlineSnapshotDto snap = file.Snapshots[s];
            if (snap.Polygons is null)
            {
                continue;
            }

            totalPolys += snap.Polygons.Length;
            for (int p = 0; p < snap.Polygons.Length; p++)
            {
                if (snap.Polygons[p].Ring is not { Length: >= 3 })
                {
                    throw new InvalidDataException($"Snapshot '{snap.Id}' polygon {p} needs >= 3 vertices.");
                }

                totalVerts += snap.Polygons[p].Ring!.Length;
            }
        }

        var snapshots = new SnapshotRecord[file.Snapshots.Length];
        var polygons = new PolygonRecord[totalPolys];
        var lons = new double[totalVerts];
        var lats = new double[totalVerts];

        int polyCursor = 0;
        int vertCursor = 0;
        for (int s = 0; s < file.Snapshots.Length; s++)
        {
            FrontlineSnapshotDto snap = file.Snapshots[s];
            if (!MissionDate.TryParseRangeBound(snap.EffectiveFrom, false, out MissionDate fromDate)
                || !MissionDate.TryParseRangeBound(snap.EffectiveTo, true, out MissionDate toDate)
                || fromDate > toDate)
            {
                throw new InvalidDataException($"Snapshot '{snap.Id}' has invalid date range.");
            }

            int snapPolyStart = polyCursor;
            int snapPolyCount = snap.Polygons?.Length ?? 0;
            for (int p = 0; p < snapPolyCount; p++)
            {
                FrontlinePolygonDto poly = snap.Polygons![p];
                TrafficFaction faction = MaritimeLaneCatalog.ParseFaction(poly.Faction);
                int vStart = vertCursor;
                double minLon = double.PositiveInfinity;
                double maxLon = double.NegativeInfinity;
                double minLat = double.PositiveInfinity;
                double maxLat = double.NegativeInfinity;

                for (int v = 0; v < poly.Ring!.Length; v++)
                {
                    double[] pt = poly.Ring[v];
                    if (pt is not { Length: 2 } || !double.IsFinite(pt[0]) || !double.IsFinite(pt[1]))
                    {
                        throw new InvalidDataException($"Invalid vertex in snapshot '{snap.Id}' polygon {p}.");
                    }

                    lons[vertCursor] = pt[0];
                    lats[vertCursor] = pt[1];
                    vertCursor++;
                    if (pt[0] < minLon) minLon = pt[0];
                    if (pt[0] > maxLon) maxLon = pt[0];
                    if (pt[1] < minLat) minLat = pt[1];
                    if (pt[1] > maxLat) maxLat = pt[1];
                }

                polygons[polyCursor++] = new PolygonRecord(
                    faction, vStart, poly.Ring.Length, minLon, maxLon, minLat, maxLat);
            }

            snapshots[s] = new SnapshotRecord(fromDate.Packed, toDate.Packed, snapPolyStart, snapPolyCount);
        }

        return new FrontlineCatalog(snapshots, polygons, lons, lats);
    }

    /// <summary>
    /// Resolves owning faction at <paramref name="lonDeg"/>, <paramref name="latDeg"/> on
    /// <paramref name="date"/>. Last matching polygon wins (allowing overlays); zero allocations.
    /// </summary>
    public TrafficFaction ResolveFaction(MissionDate date, double lonDeg, double latDeg)
    {
        int packed = date.Packed;
        int snapIndex = FindSnapshotIndex(packed);
        if (snapIndex < 0)
        {
            return TrafficFaction.Neutral;
        }

        SnapshotRecord snap = _snapshots[snapIndex];
        TrafficFaction result = TrafficFaction.Neutral;
        int end = snap.PolyStart + snap.PolyCount;
        for (int p = snap.PolyStart; p < end; p++)
        {
            PolygonRecord poly = _polygons[p];
            if (lonDeg < poly.MinLon || lonDeg > poly.MaxLon || latDeg < poly.MinLat || latDeg > poly.MaxLat)
            {
                continue;
            }

            if (PointInRing(poly.VertexStart, poly.VertexCount, lonDeg, latDeg))
            {
                result = poly.Faction;
            }
        }

        return result;
    }

    private int FindSnapshotIndex(int packedDate)
    {
        for (int i = 0; i < _snapshots.Length; i++)
        {
            if (packedDate >= _snapshots[i].FromPacked && packedDate <= _snapshots[i].ToPacked)
            {
                return i;
            }
        }

        return -1;
    }

    private bool PointInRing(int start, int count, double lon, double lat)
    {
        bool inside = false;
        int j = start + count - 1;
        for (int i = start; i < start + count; i++)
        {
            double xi = _lons[i];
            double yi = _lats[i];
            double xj = _lons[j];
            double yj = _lats[j];
            bool intersects = (yi > lat) != (yj > lat)
                && lon < (xj - xi) * (lat - yi) / (yj - yi) + xi;
            if (intersects)
            {
                inside = !inside;
            }

            j = i;
        }

        return inside;
    }
}

internal sealed class FrontlineFile
{
    public int Version { get; init; }
    public FrontlineSnapshotDto[]? Snapshots { get; init; }
}

internal sealed class FrontlineSnapshotDto
{
    public string? Id { get; init; }
    public string? EffectiveFrom { get; init; }
    public string? EffectiveTo { get; init; }
    public FrontlinePolygonDto[]? Polygons { get; init; }
}

internal sealed class FrontlinePolygonDto
{
    public string? Faction { get; init; }
    public double[][]? Ring { get; init; }
}

[JsonSerializable(typeof(FrontlineFile))]
[JsonSourceGenerationOptions(PropertyNameCaseInsensitive = true)]
internal partial class FrontlineJsonContext : JsonSerializerContext;
