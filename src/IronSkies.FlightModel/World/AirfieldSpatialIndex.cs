using System;
using System.Collections.Generic;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.World;

/// <summary>
/// Deterministic, immutable Compressed Sparse Row (CSR) spatial bucket index over an
/// <see cref="AirfieldPlacementSpec"/> array (ADR-0022).
/// Supports O(1), zero-allocation queries in both flat UTM Zone 30N metres
/// (<c>32 km</c> cells) and <c>--globe</c> WGS84 degrees (<c>0.5°</c> cells).
/// </summary>
public sealed class AirfieldSpatialIndex
{
    public const double FlatCellSizeMeters = 32_000.0;
    public const double GeodeticCellSizeDeg = 0.5;
    public const double MaxFastClearMarginMeters = 2_000.0;

    private readonly AirfieldPlacementSpec[] _airfields;
    private readonly double _maxClearHalfExtent;
    private readonly double _maxStripHalfExtent;

    // Flat UTM CSR open-addressed hash table (key = packed (cx, cy)).
    private readonly long[] _flatKeys;
    private readonly int[] _flatStart;
    private readonly int[] _flatEnd;
    private readonly int[] _flatItems;
    private readonly int _flatMask;

    // Geodetic 0.5° CSR open-addressed hash table (key = packed (latIdx, lonIdx)).
    private readonly long[] _geoKeys;
    private readonly int[] _geoStart;
    private readonly int[] _geoEnd;
    private readonly int[] _geoItems;
    private readonly int _geoMask;

    public AirfieldSpatialIndex(AirfieldPlacementSpec[] airfields)
    {
        _airfields = airfields ?? Array.Empty<AirfieldPlacementSpec>();
        double maxClear = 0.0;
        double maxStrip = 0.0;

        var flatBuckets = new Dictionary<long, List<int>>(_airfields.Length * 2);
        var geoBuckets = new Dictionary<long, List<int>>(_airfields.Length);

        for (int i = 0; i < _airfields.Length; i++)
        {
            ref readonly AirfieldPlacementSpec a = ref _airfields[i];
            double cHalf = DeterministicMath.Max(a.ClearBoundingHalfEast, a.ClearBoundingHalfNorth);
            double sHalf = DeterministicMath.Max(a.StripBoundingHalfEast, a.StripBoundingHalfNorth);
            if (cHalf > maxClear) maxClear = cHalf;
            if (sHalf > maxStrip) maxStrip = sHalf;

            double padClearE = a.ClearBoundingHalfEast + MaxFastClearMarginMeters;
            double padClearN = a.ClearBoundingHalfNorth + MaxFastClearMarginMeters;
            int minCx = CellCoord(a.CenterEast - padClearE, FlatCellSizeMeters);
            int maxCx = CellCoord(a.CenterEast + padClearE, FlatCellSizeMeters);
            int minCy = CellCoord(a.CenterNorth - padClearN, FlatCellSizeMeters);
            int maxCy = CellCoord(a.CenterNorth + padClearN, FlatCellSizeMeters);

            for (int cy = minCy; cy <= maxCy; cy++)
            {
                for (int cx = minCx; cx <= maxCx; cx++)
                {
                    AddToBucket(flatBuckets, PackCell(cx, cy), i);
                }
            }

            int gx = WrapGeoLonCell(CellCoord(a.Longitude, GeodeticCellSizeDeg));
            int gy = CellCoord(a.Latitude, GeodeticCellSizeDeg);
            AddToBucket(geoBuckets, PackCell(gx, gy), i);
        }

        _maxClearHalfExtent = maxClear;
        _maxStripHalfExtent = maxStrip;

        (_flatKeys, _flatStart, _flatEnd, _flatItems, _flatMask) = BuildCsrTable(flatBuckets);
        (_geoKeys, _geoStart, _geoEnd, _geoItems, _geoMask) = BuildCsrTable(geoBuckets);
    }

    public int Count => _airfields.Length;

    /// <summary>
    /// Zero-allocation O(1) check whether (<paramref name="east"/>, <paramref name="north"/>)
    /// lies inside any airfield's active clear zone (primary + secondary runways).
    /// </summary>
    public bool IsInAnyClearZone(double east, double north, double margin = 0.0) =>
        TryFindClearZoneAirfieldIndex(east, north, margin, out _);

    /// <summary>
    /// Zero-allocation O(1) lookup returning the index of the first airfield whose clear zone
    /// contains (<paramref name="east"/>, <paramref name="north"/>) (ADR-0022 / ADR-0066 Pillar 3).
    /// </summary>
    public bool TryFindClearZoneAirfieldIndex(
        double east, double north, double margin, out int airfieldIndex)
    {
        airfieldIndex = -1;
        if (_airfields.Length == 0)
        {
            return false;
        }

        if (margin <= MaxFastClearMarginMeters && margin >= 0.0)
        {
            int cx = CellCoord(east, FlatCellSizeMeters);
            int cy = CellCoord(north, FlatCellSizeMeters);
            if (!TryGetFlatRange(cx, cy, out int start, out int end))
            {
                return false;
            }

            for (int k = start; k < end; k++)
            {
                int idx = _flatItems[k];
                if (AirfieldCatalog.IsInAirfieldClearZone(in _airfields[idx], east, north, margin))
                {
                    airfieldIndex = idx;
                    return true;
                }
            }

            return false;
        }

        // Large custom margin (> 2 km): walk only the cells within extra margin reach.
        double extra = DeterministicMath.Max(0.0, margin - MaxFastClearMarginMeters);
        int minCx = CellCoord(east - extra, FlatCellSizeMeters);
        int maxCx = CellCoord(east + extra, FlatCellSizeMeters);
        int minCy = CellCoord(north - extra, FlatCellSizeMeters);
        int maxCy = CellCoord(north + extra, FlatCellSizeMeters);
        for (int cy = minCy; cy <= maxCy; cy++)
        {
            for (int cx = minCx; cx <= maxCx; cx++)
            {
                if (!TryGetFlatRange(cx, cy, out int start, out int end))
                {
                    continue;
                }

                for (int k = start; k < end; k++)
                {
                    int idx = _flatItems[k];
                    if (AirfieldCatalog.IsInAirfieldClearZone(in _airfields[idx], east, north, margin))
                    {
                        airfieldIndex = idx;
                        return true;
                    }
                }
            }
        }

        return false;
    }

    /// <summary>
    /// Zero-allocation O(1) spatial-index check whether (<paramref name="east"/>, <paramref name="north"/>)
    /// lies on any airfield's paved/graded runway deck, shoulder, west dispersal apron, or perimeter track
    /// (replaces O(N) linear scan over 1,036 airfields; ADR-0066 Pillar 3).
    /// </summary>
    public bool IsOnAnyAirfieldHardSurface(
        double east, double north, double runwayShoulderMarginM = 13.0)
    {
        if (_airfields.Length == 0)
        {
            return false;
        }

        int cx = CellCoord(east, FlatCellSizeMeters);
        int cy = CellCoord(north, FlatCellSizeMeters);
        if (!TryGetFlatRange(cx, cy, out int start, out int end))
        {
            return false;
        }

        for (int k = start; k < end; k++)
        {
            int idx = _flatItems[k];
            ref readonly AirfieldPlacementSpec af = ref _airfields[idx];
            if (System.Math.Abs(east - af.CenterEast) > af.ClearBoundingHalfEast + 24.0
                || System.Math.Abs(north - af.CenterNorth) > af.ClearBoundingHalfNorth + 24.0)
            {
                continue;
            }

            if (GroundClutterModel.IsOnAirfieldHardSurface(in af, east, north, runwayShoulderMarginM))
            {
                return true;
            }
        }

        return false;
    }

    /// <summary>
    /// Zero-allocation O(1) strongest strip blend query across all runways (primary + secondary)
    /// at (<paramref name="east"/>, <paramref name="north"/>).
    /// </summary>
    public double StripBlendAt(
        double east,
        double north,
        double shoulderMeters,
        out int airfieldIndex,
        out int runwayIndex,
        out double alongCentered)
    {
        double maxBlend = 0.0;
        airfieldIndex = -1;
        runwayIndex = -1;
        alongCentered = 0.0;

        if (_airfields.Length == 0)
        {
            return 0.0;
        }

        // If shoulderMeters exceeds MaxFastClearMarginMeters, fall back to padded cell sweep.
        if (shoulderMeters <= MaxFastClearMarginMeters)
        {
            int cx = CellCoord(east, FlatCellSizeMeters);
            int cy = CellCoord(north, FlatCellSizeMeters);
            if (!TryGetFlatRange(cx, cy, out int start, out int end))
            {
                return 0.0;
            }

            for (int k = start; k < end; k++)
            {
                int idx = _flatItems[k];
                double blend = AirfieldCatalog.EvaluateAirfieldStripBlend(
                    in _airfields[idx], east, north, shoulderMeters,
                    out int rwyIdx, out double along);
                if (blend > maxBlend)
                {
                    maxBlend = blend;
                    airfieldIndex = idx;
                    runwayIndex = rwyIdx;
                    alongCentered = along;
                    if (maxBlend >= 1.0)
                    {
                        break;
                    }
                }
            }

            return maxBlend;
        }

        double extra = shoulderMeters - MaxFastClearMarginMeters + _maxStripHalfExtent;
        int minCx = CellCoord(east - extra, FlatCellSizeMeters);
        int maxCx = CellCoord(east + extra, FlatCellSizeMeters);
        int minCy = CellCoord(north - extra, FlatCellSizeMeters);
        int maxCy = CellCoord(north + extra, FlatCellSizeMeters);
        for (int cy = minCy; cy <= maxCy; cy++)
        {
            for (int cx = minCx; cx <= maxCx; cx++)
            {
                if (!TryGetFlatRange(cx, cy, out int start, out int end))
                {
                    continue;
                }

                for (int k = start; k < end; k++)
                {
                    int idx = _flatItems[k];
                    double blend = AirfieldCatalog.EvaluateAirfieldStripBlend(
                        in _airfields[idx], east, north, shoulderMeters,
                        out int rwyIdx, out double along);
                    if (blend > maxBlend || (blend > 0.0 && blend == maxBlend && idx < airfieldIndex))
                    {
                        maxBlend = blend;
                        airfieldIndex = idx;
                        runwayIndex = rwyIdx;
                        alongCentered = along;
                    }
                }
            }
        }

        return maxBlend;
    }

    /// <summary>
    /// Collects deduplicated airfield indices whose centres or clear boxes may lie within
    /// <paramref name="radiusMeters"/> of (<paramref name="east"/>, <paramref name="north"/>).
    /// Zero heap allocations.
    /// </summary>
    public void QueryFlatRadius(
        double east,
        double north,
        double radiusMeters,
        List<int> results,
        int[] dedupEpoch,
        ref int epoch)
    {
        results.Clear();
        if (_airfields.Length == 0)
        {
            return;
        }

        epoch = AdvanceEpoch(dedupEpoch, epoch);
        double reach = DeterministicMath.Max(0.0, radiusMeters) + _maxClearHalfExtent + MaxFastClearMarginMeters;
        int minCx = CellCoord(east - reach, FlatCellSizeMeters);
        int maxCx = CellCoord(east + reach, FlatCellSizeMeters);
        int minCy = CellCoord(north - reach, FlatCellSizeMeters);
        int maxCy = CellCoord(north + reach, FlatCellSizeMeters);

        for (int cy = minCy; cy <= maxCy; cy++)
        {
            for (int cx = minCx; cx <= maxCx; cx++)
            {
                if (!TryGetFlatRange(cx, cy, out int start, out int end))
                {
                    continue;
                }

                for (int k = start; k < end; k++)
                {
                    int idx = _flatItems[k];
                    if (dedupEpoch[idx] != epoch)
                    {
                        dedupEpoch[idx] = epoch;
                        results.Add(idx);
                    }
                }
            }
        }
    }

    /// <summary>
    /// Collects deduplicated airfield indices within approximately <paramref name="radiusMeters"/>
    /// of WGS84 (<paramref name="latDeg"/>, <paramref name="lonDeg"/>) using the 0.5° geodetic CSR grid.
    /// Zero heap allocations.
    /// </summary>
    public void QueryGeodeticRadius(
        double latDeg,
        double lonDeg,
        double radiusMeters,
        List<int> results,
        int[] dedupEpoch,
        ref int epoch)
    {
        results.Clear();
        if (_airfields.Length == 0)
        {
            return;
        }

        epoch = AdvanceEpoch(dedupEpoch, epoch);
        double safeRadius = DeterministicMath.Max(0.0, radiusMeters);
        double dLatDeg = safeRadius / 110_574.0 + GeodeticCellSizeDeg;
        double cosLat = DeterministicMath.Max(0.15, DeterministicMath.Cos(latDeg * DeterministicMath.DegToRad));
        double dLonDeg = safeRadius / (111_320.0 * cosLat) + GeodeticCellSizeDeg;

        int minGy = CellCoord(latDeg - dLatDeg, GeodeticCellSizeDeg);
        int maxGy = CellCoord(latDeg + dLatDeg, GeodeticCellSizeDeg);
        int minGx = CellCoord(lonDeg - dLonDeg, GeodeticCellSizeDeg);
        int maxGx = CellCoord(lonDeg + dLonDeg, GeodeticCellSizeDeg);

        for (int gy = minGy; gy <= maxGy; gy++)
        {
            for (int gx = minGx; gx <= maxGx; gx++)
            {
                if (!TryGetGeoRange(WrapGeoLonCell(gx), gy, out int start, out int end))
                {
                    continue;
                }

                for (int k = start; k < end; k++)
                {
                    int idx = _geoItems[k];
                    if (dedupEpoch[idx] != epoch)
                    {
                        dedupEpoch[idx] = epoch;
                        results.Add(idx);
                    }
                }
            }
        }
    }

    private static int WrapGeoLonCell(int gx)
    {
        const int cellsPerWorld = 720; // 360 deg / 0.5 deg
        const int halfCells = 360;
        int offset = (gx + halfCells) % cellsPerWorld;
        if (offset < 0)
        {
            offset += cellsPerWorld;
        }

        return offset - halfCells;
    }

    /// <summary>
    /// Zero-allocation O(1) average lookup of the closest airfield index in flat grid space.
    /// </summary>
    public int ClosestAirfieldIndexFlat(double east, double north)
    {
        if (_airfields.Length == 0)
        {
            return -1;
        }

        int cx0 = CellCoord(east, FlatCellSizeMeters);
        int cy0 = CellCoord(north, FlatCellSizeMeters);
        int bestIdx = -1;
        double bestDistSq = double.PositiveInfinity;

        const int maxFastRings = 4;
        for (int ring = 0; ring <= maxFastRings; ring++)
        {
            for (int dy = -ring; dy <= ring; dy++)
            {
                for (int dx = -ring; dx <= ring; dx++)
                {
                    if (ring > 0 && System.Math.Abs(dx) != ring && System.Math.Abs(dy) != ring)
                    {
                        continue;
                    }

                    if (!TryGetFlatRange(cx0 + dx, cy0 + dy, out int start, out int end))
                    {
                        continue;
                    }

                    for (int k = start; k < end; k++)
                    {
                        int idx = _flatItems[k];
                        double dSq = AirfieldCatalog.DistanceSquaredFlat(in _airfields[idx], east, north);
                        if (dSq < bestDistSq || (dSq == bestDistSq && idx < bestIdx))
                        {
                            bestDistSq = dSq;
                            bestIdx = idx;
                        }
                    }
                }
            }

            if (bestIdx >= 0)
            {
                // Guaranteed closest once any center in ring (ring + 1) is strictly farther than bestDist.
                double minNextCenterDist = ring * FlatCellSizeMeters;
                if (minNextCenterDist > 0.0 && minNextCenterDist * minNextCenterDist > bestDistSq)
                {
                    return bestIdx;
                }
            }
        }

        // Sparse fallback when no airfield lies within ~128 km.
        for (int i = 0; i < _airfields.Length; i++)
        {
            double dSq = AirfieldCatalog.DistanceSquaredFlat(in _airfields[i], east, north);
            if (dSq < bestDistSq)
            {
                bestDistSq = dSq;
                bestIdx = i;
            }
        }

        return bestIdx;
    }

    private bool TryGetFlatRange(int cx, int cy, out int start, out int end) =>
        TryProbeTable(_flatKeys, _flatStart, _flatEnd, _flatMask, PackCell(cx, cy), out start, out end);

    private bool TryGetGeoRange(int gx, int gy, out int start, out int end) =>
        TryProbeTable(_geoKeys, _geoStart, _geoEnd, _geoMask, PackCell(gx, gy), out start, out end);

    private static bool TryProbeTable(
        long[] keys,
        int[] starts,
        int[] ends,
        int mask,
        long key,
        out int start,
        out int end)
    {
        int slot = (int)(Mix64(key) & (uint)mask);
        while (ends[slot] > 0)
        {
            if (keys[slot] == key)
            {
                start = starts[slot];
                end = ends[slot];
                return true;
            }

            slot = (slot + 1) & mask;
        }

        start = 0;
        end = 0;
        return false;
    }

    private static (long[] Keys, int[] Starts, int[] Ends, int[] Items, int Mask) BuildCsrTable(
        Dictionary<long, List<int>> buckets)
    {
        int count = buckets.Count;
        int cap = 16;
        while (cap < count * 2)
        {
            cap <<= 1;
        }

        int mask = cap - 1;
        var keys = new long[cap];
        var starts = new int[cap];
        var ends = new int[cap];

        int totalItems = 0;
        foreach (List<int> list in buckets.Values)
        {
            totalItems += list.Count;
        }

        var items = new int[totalItems];
        int cursor = 0;

        foreach (KeyValuePair<long, List<int>> pair in buckets)
        {
            List<int> list = pair.Value;
            // Airfields are iterated in ascending index order, so list is already sorted.
            int start = cursor;
            for (int i = 0; i < list.Count; i++)
            {
                items[cursor++] = list[i];
            }

            int slot = (int)(Mix64(pair.Key) & (uint)mask);
            while (ends[slot] > 0)
            {
                slot = (slot + 1) & mask;
            }

            keys[slot] = pair.Key;
            starts[slot] = start;
            ends[slot] = cursor;
        }

        return (keys, starts, ends, items, mask);
    }

    private static void AddToBucket(Dictionary<long, List<int>> buckets, long key, int airfieldIndex)
    {
        if (!buckets.TryGetValue(key, out List<int>? list))
        {
            list = new List<int>(4);
            buckets[key] = list;
        }

        // Preserve ascending airfieldIndex without duplicates.
        if (list.Count == 0 || list[^1] != airfieldIndex)
        {
            list.Add(airfieldIndex);
        }
    }

    private static int CellCoord(double value, double cellSize) =>
        (int)DeterministicMath.Floor(value / cellSize);

    private static long PackCell(int cx, int cy) =>
        ((long)cx << 32) | (uint)cy;

    private static ulong Mix64(long key)
    {
        ulong z = (ulong)key;
        z = (z ^ (z >> 30)) * 0xbf58476d1ce4e5b9UL;
        z = (z ^ (z >> 27)) * 0x94d049bb133111ebUL;
        return z ^ (z >> 31);
    }

    private static int AdvanceEpoch(int[] dedupEpoch, int epoch)
    {
        if (epoch == int.MaxValue)
        {
            Array.Clear(dedupEpoch, 0, dedupEpoch.Length);
            return 1;
        }

        return epoch + 1;
    }
}
