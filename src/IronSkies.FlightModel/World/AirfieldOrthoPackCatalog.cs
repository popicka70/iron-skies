using System;
using System.Collections.Generic;
using System.Text.Json;

namespace IronSkies.FlightModel.World;

public readonly record struct AirfieldOrthoEntry(
    string Id,
    string FileName,
    double CenterEast,
    double CenterNorth,
    double ExtentMeters,
    double ResolutionMeters,
    string SourceId,
    string Licence,
    string Attribution,
    string Sha256);

/// <summary>
/// Pure, engine-free manifest parser and shader-rect calculator for optional 2-4 m/px
/// open-portal airfield ortho packs (Spec 0047 C2-W2). Returns an empty catalog safely when
/// no pack manifest is installed.
/// </summary>
public sealed class AirfieldOrthoPackCatalog
{
    private readonly Dictionary<string, AirfieldOrthoEntry> _entries;
    private readonly AirfieldOrthoEntry[] _entryList;

    public static AirfieldOrthoPackCatalog Empty { get; } =
        new(new Dictionary<string, AirfieldOrthoEntry>(StringComparer.OrdinalIgnoreCase), Array.Empty<AirfieldOrthoEntry>());

    public int Count => _entries.Count;

    private AirfieldOrthoPackCatalog(
        Dictionary<string, AirfieldOrthoEntry> entries,
        AirfieldOrthoEntry[] entryList)
    {
        _entries = entries;
        _entryList = entryList;
    }

    public bool TryGet(string airfieldId, out AirfieldOrthoEntry entry)
    {
        if (string.IsNullOrWhiteSpace(airfieldId))
        {
            entry = default;
            return false;
        }

        return _entries.TryGetValue(airfieldId.Trim(), out entry);
    }

    /// <summary>
    /// Finds the nearest packed airfield whose centre lies within <paramref name="maxDistanceMeters"/>
    /// of (<paramref name="east"/>, <paramref name="north"/>). Zero steady-state allocations.
    /// </summary>
    public bool FindNearestWithin(
        double east, double north, double maxDistanceMeters, out AirfieldOrthoEntry entry)
    {
        double bestDist2 = maxDistanceMeters * maxDistanceMeters;
        int bestIdx = -1;
        for (int i = 0; i < _entryList.Length; i++)
        {
            ref readonly AirfieldOrthoEntry candidate = ref _entryList[i];
            double de = east - candidate.CenterEast;
            double dn = north - candidate.CenterNorth;
            double d2 = de * de + dn * dn;
            if (d2 <= bestDist2)
            {
                bestDist2 = d2;
                bestIdx = i;
            }
        }

        if (bestIdx >= 0)
        {
            entry = _entryList[bestIdx];
            return true;
        }

        entry = default;
        return false;
    }

    /// <summary>
    /// Computes the shader <c>ortho_rect = (minEast, minSouthGodotZ, extent, extent)</c>
    /// matching <see cref="Airfield"/> UV2 <c>(east, -north)</c> sampling coordinates.
    /// </summary>
    public static (float MinX, float MinZ, float Width, float Height) ComputeRect(in AirfieldOrthoEntry entry)
    {
        double half = entry.ExtentMeters * 0.5;
        return (
            (float)(entry.CenterEast - half),
            (float)(-entry.CenterNorth - half),
            (float)entry.ExtentMeters,
            (float)entry.ExtentMeters);
    }

    public static AirfieldOrthoPackCatalog ParseJson(string json)
    {
        if (string.IsNullOrWhiteSpace(json))
        {
            return Empty;
        }

        using JsonDocument doc = JsonDocument.Parse(json);
        if (doc.RootElement.ValueKind != JsonValueKind.Object
            || !doc.RootElement.TryGetProperty("airfields", out JsonElement listEl)
            || listEl.ValueKind != JsonValueKind.Array)
        {
            return Empty;
        }

        var entries = new Dictionary<string, AirfieldOrthoEntry>(StringComparer.OrdinalIgnoreCase);
        foreach (JsonElement item in listEl.EnumerateArray())
        {
            if (item.ValueKind != JsonValueKind.Object)
            {
                continue;
            }

            string? id = ReadString(item, "id");
            string? file = ReadString(item, "file");
            if (string.IsNullOrWhiteSpace(id) || string.IsNullOrWhiteSpace(file))
            {
                continue;
            }

            if (!TryReadFiniteDouble(item, "centerEast", out double centerEast)
                || !TryReadFiniteDouble(item, "centerNorth", out double centerNorth)
                || !TryReadFiniteDouble(item, "extentMeters", out double extentMeters)
                || extentMeters <= 0.0)
            {
                continue;
            }

            double resolutionMeters = TryReadFiniteDouble(item, "resolutionMeters", out double res) && res > 0.0
                ? res
                : 4.0;

            entries[id.Trim()] = new AirfieldOrthoEntry(
                Id: id.Trim(),
                FileName: file.Trim(),
                CenterEast: centerEast,
                CenterNorth: centerNorth,
                ExtentMeters: extentMeters,
                ResolutionMeters: resolutionMeters,
                SourceId: ReadString(item, "sourceId") ?? string.Empty,
                Licence: ReadString(item, "licence") ?? string.Empty,
                Attribution: ReadString(item, "attribution") ?? string.Empty,
                Sha256: ReadString(item, "sha256") ?? string.Empty);
        }

        if (entries.Count == 0)
        {
            return Empty;
        }

        var list = new AirfieldOrthoEntry[entries.Count];
        int idx = 0;
        foreach (AirfieldOrthoEntry e in entries.Values)
        {
            list[idx++] = e;
        }

        return new AirfieldOrthoPackCatalog(entries, list);
    }

    private static string? ReadString(JsonElement obj, string name) =>
        obj.TryGetProperty(name, out JsonElement el) && el.ValueKind == JsonValueKind.String
            ? el.GetString()
            : null;

    private static bool TryReadFiniteDouble(JsonElement obj, string name, out double value)
    {
        if (obj.TryGetProperty(name, out JsonElement el)
            && el.ValueKind == JsonValueKind.Number
            && el.TryGetDouble(out value)
            && double.IsFinite(value))
        {
            return true;
        }

        value = 0.0;
        return false;
    }
}
