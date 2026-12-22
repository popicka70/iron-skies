using System;
using System.Buffers.Binary;
using System.IO;
using System.Text.Json;
using System.Text.Json.Serialization;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Traffic;

public enum MaritimeLaneKind : byte
{
    CoastalConvoy = 0,
    UBoatPatrol = 1,
    RiverBarge = 2,
    NavalPatrol = 3,
}

/// <summary>Operational mission profile for a maritime lane (Spec 0072).</summary>
public enum MaritimePatrolKind : byte
{
    Transit = 0,
    Convoy = 1,
    PicketLoop = 2,
    CoastalSweep = 3,
    SubmarineZone = 4,
    FishingCircuit = 5,
    RiverBarge = 6,
}

public readonly record struct MaritimeLane(
    uint LaneId,
    uint WaypointStart,
    ushort WaypointCount,
    ushort MinDepthMeters,
    MaritimeLaneKind Kind,
    TrafficFaction DefaultFaction,
    int ActiveFromPacked,
    int ActiveToPacked,
    ulong NameHash);

public readonly record struct MaritimeWaypoint(
    double EastMeters,
    double NorthMeters,
    int MaxSpeedCmS,
    int ChannelWidthMeters)
{
    public double MaxSpeedMs => MaxSpeedCmS * 0.01;
}

/// <summary>
/// Engine-free <c>ISML</c> v1 maritime &amp; inland-waterway lane catalog (ADR-0036 / Spec 0068).
/// Supports binary round-trip (<c>ISML</c> v1, zero <c>float</c>) and source-generated JSON loading
/// with <see cref="MissionDate"/> filtering.
/// </summary>
public sealed class MaritimeLaneCatalog
{
    public const uint Magic = 0x4C4D5349u; // "ISML" little-endian
    public const ushort FormatVersion = 1;
    public const int HeaderSize = 24;
    public const int LaneRecordSize = 32;
    public const int WaypointRecordSize = 24;

    private readonly MaritimeLane[] _lanes;
    private readonly MaritimeWaypoint[] _waypoints;
    private readonly double[] _laneLengths;
    private readonly int[] _laneVesselCounts;
    private readonly string[][] _laneVesselIds;
    private readonly bool[] _laneLoops;
    private readonly uint[] _laneOriginPortIds;
    private readonly uint[] _laneDestPortIds;
    private readonly MaritimePatrolKind[] _lanePatrolKinds;
    private readonly double[] _laneTurnaroundSeconds;
    private readonly bool[] _laneFactionOverrides;
    private readonly double[] _waypointLats;
    private readonly double[] _waypointLons;
    private readonly bool[] _waypointHasLatLon;

    public MaritimeLaneCatalog(MaritimeLane[] lanes, MaritimeWaypoint[] waypoints)
        : this(lanes, waypoints, null, null, null, null, null, null, null, null, null, null, null)
    {
    }

    public MaritimeLaneCatalog(
        MaritimeLane[] lanes,
        MaritimeWaypoint[] waypoints,
        int[]? laneVesselCounts,
        string[][]? laneVesselIds,
        bool[]? laneLoops)
        : this(lanes, waypoints, laneVesselCounts, laneVesselIds, laneLoops, null, null, null, null, null, null, null, null)
    {
    }

    public MaritimeLaneCatalog(
        MaritimeLane[] lanes,
        MaritimeWaypoint[] waypoints,
        int[]? laneVesselCounts,
        string[][]? laneVesselIds,
        bool[]? laneLoops,
        uint[]? laneOriginPortIds,
        uint[]? laneDestPortIds,
        MaritimePatrolKind[]? lanePatrolKinds,
        double[]? laneTurnaroundSeconds,
        bool[]? laneFactionOverrides = null,
        double[]? waypointLats = null,
        double[]? waypointLons = null,
        bool[]? waypointHasLatLon = null)
    {
        _lanes = lanes ?? throw new ArgumentNullException(nameof(lanes));
        _waypoints = waypoints ?? throw new ArgumentNullException(nameof(waypoints));
        _laneLengths = new double[_lanes.Length];
        _laneVesselCounts = new int[_lanes.Length];
        _laneVesselIds = new string[_lanes.Length][];
        _laneLoops = new bool[_lanes.Length];
        _laneOriginPortIds = new uint[_lanes.Length];
        _laneDestPortIds = new uint[_lanes.Length];
        _lanePatrolKinds = new MaritimePatrolKind[_lanes.Length];
        _laneTurnaroundSeconds = new double[_lanes.Length];
        _laneFactionOverrides = new bool[_lanes.Length];
        _waypointLats = waypointLats is not null && waypointLats.Length == _waypoints.Length
            ? waypointLats
            : new double[_waypoints.Length];
        _waypointLons = waypointLons is not null && waypointLons.Length == _waypoints.Length
            ? waypointLons
            : new double[_waypoints.Length];
        _waypointHasLatLon = waypointHasLatLon is not null && waypointHasLatLon.Length == _waypoints.Length
            ? waypointHasLatLon
            : new bool[_waypoints.Length];

        for (int i = 0; i < _lanes.Length; i++)
        {
            MaritimeLane lane = _lanes[i];
            if (lane.WaypointCount < 2 || (uint)lane.WaypointStart + lane.WaypointCount > (uint)_waypoints.Length)
            {
                throw new InvalidDataException($"Maritime lane {lane.LaneId} has invalid waypoint range.");
            }

            bool isLoop = laneLoops is not null && i < laneLoops.Length && laneLoops[i] && lane.WaypointCount > 2;
            _laneLoops[i] = isLoop;
            _laneVesselCounts[i] = laneVesselCounts is not null && i < laneVesselCounts.Length && laneVesselCounts[i] > 0
                ? laneVesselCounts[i]
                : 1;
            _laneVesselIds[i] = laneVesselIds is not null && i < laneVesselIds.Length && laneVesselIds[i] is { Length: > 0 } ids
                ? ids
                : Array.Empty<string>();
            _laneOriginPortIds[i] = laneOriginPortIds is not null && i < laneOriginPortIds.Length ? laneOriginPortIds[i] : 0u;
            _laneDestPortIds[i] = laneDestPortIds is not null && i < laneDestPortIds.Length ? laneDestPortIds[i] : 0u;
            _lanePatrolKinds[i] = lanePatrolKinds is not null && i < lanePatrolKinds.Length
                ? lanePatrolKinds[i]
                : DefaultPatrolKind(lane.Kind, isLoop);
            double turnSec = laneTurnaroundSeconds is not null && i < laneTurnaroundSeconds.Length
                ? laneTurnaroundSeconds[i]
                : 0.0;
            _laneTurnaroundSeconds[i] = !isLoop && double.IsFinite(turnSec) && turnSec > 0.0 ? turnSec : 0.0;
            _laneFactionOverrides[i] = laneFactionOverrides is not null && i < laneFactionOverrides.Length && laneFactionOverrides[i];

            double len = 0.0;
            int start = (int)lane.WaypointStart;
            int end = start + lane.WaypointCount - 1;
            for (int w = start; w < end; w++)
            {
                double dx = _waypoints[w + 1].EastMeters - _waypoints[w].EastMeters;
                double dy = _waypoints[w + 1].NorthMeters - _waypoints[w].NorthMeters;
                len += DeterministicMath.Sqrt(dx * dx + dy * dy);
            }

            if (isLoop)
            {
                double dx = _waypoints[start].EastMeters - _waypoints[end].EastMeters;
                double dy = _waypoints[start].NorthMeters - _waypoints[end].NorthMeters;
                len += DeterministicMath.Sqrt(dx * dx + dy * dy);
            }

            _laneLengths[i] = len;
        }
    }

    public int LaneCount => _lanes.Length;
    public int WaypointCount => _waypoints.Length;
    public ref readonly MaritimeLane GetLane(int index) => ref _lanes[index];
    public ref readonly MaritimeWaypoint GetWaypoint(int index) => ref _waypoints[index];
    public double LaneLengthMeters(int index) => _laneLengths[index];
    public int GetLaneVesselCount(int laneIndex) => _laneVesselCounts[laneIndex];
    public string[] GetLaneVesselIds(int laneIndex) => _laneVesselIds[laneIndex];
    public bool IsLaneLooping(int laneIndex) => _laneLoops[laneIndex];
    public uint GetLaneOriginPortId(int laneIndex) => _laneOriginPortIds[laneIndex];
    public uint GetLaneDestPortId(int laneIndex) => _laneDestPortIds[laneIndex];
    public MaritimePatrolKind GetLanePatrolKind(int laneIndex) => _lanePatrolKinds[laneIndex];
    public double GetLaneTurnaroundSeconds(int laneIndex) => _laneTurnaroundSeconds[laneIndex];
    public bool IsLaneFactionOverride(int laneIndex) => _laneFactionOverrides[laneIndex];

    public bool TryGetWaypointLatLon(int waypointIndex, out double latDeg, out double lonDeg)
    {
        if ((uint)waypointIndex < (uint)_waypointHasLatLon.Length && _waypointHasLatLon[waypointIndex])
        {
            latDeg = _waypointLats[waypointIndex];
            lonDeg = _waypointLons[waypointIndex];
            return true;
        }

        latDeg = 0.0;
        lonDeg = 0.0;
        return false;
    }

    /// <summary>Returns the minimum squared horizontal distance from a point to any segment of <paramref name="laneIndex"/>. Zero alloc.</summary>
    public double MinDistanceSqToPoint(int laneIndex, double eastMeters, double northMeters)
    {
        MaritimeLane lane = _lanes[laneIndex];
        int start = (int)lane.WaypointStart;
        int count = lane.WaypointCount;
        bool isLoop = _laneLoops[laneIndex];
        int segCount = isLoop ? count : count - 1;
        double bestSq = double.PositiveInfinity;

        for (int s = 0; s < segCount; s++)
        {
            MaritimeWaypoint a = _waypoints[start + s];
            MaritimeWaypoint b = _waypoints[isLoop && s == count - 1 ? start : start + s + 1];
            double abx = b.EastMeters - a.EastMeters;
            double aby = b.NorthMeters - a.NorthMeters;
            double lenSq = abx * abx + aby * aby;
            double t = lenSq > 1e-6
                ? DeterministicMath.Clamp(((eastMeters - a.EastMeters) * abx + (northMeters - a.NorthMeters) * aby) / lenSq, 0.0, 1.0)
                : 0.0;
            double px = a.EastMeters + abx * t;
            double py = a.NorthMeters + aby * t;
            double dx = eastMeters - px;
            double dy = northMeters - py;
            double dSq = dx * dx + dy * dy;
            if (dSq < bestSq)
            {
                bestSq = dSq;
            }
        }

        return bestSq;
    }

    public bool IsLaneActive(int index, MissionDate date)
    {
        int packed = date.Packed;
        MaritimeLane lane = _lanes[index];
        return (lane.ActiveFromPacked == 0 || packed >= lane.ActiveFromPacked)
            && (lane.ActiveToPacked == 0 || packed <= lane.ActiveToPacked);
    }

    public void SampleLane(
        int laneIndex,
        double progressMeters,
        out double eastMeters,
        out double northMeters,
        out double courseRad,
        out double maxSpeedMs)
        => SampleLanePosition(laneIndex, progressMeters, reverse: false, out eastMeters, out northMeters, out courseRad, out maxSpeedMs);

    /// <summary>
    /// Samples position, travel course (<c>0</c> = North, clockwise <c>+</c>), and waypoint speed limit
    /// along <paramref name="laneIndex"/> at arc-length <paramref name="progressMeters"/> from waypoint 0.
    /// Zero heap allocations.
    /// </summary>
    public void SampleLanePosition(
        int laneIndex,
        double progressMeters,
        bool reverse,
        out double eastMeters,
        out double northMeters,
        out double courseRad,
        out double maxSpeedMs)
    {
        MaritimeLane lane = _lanes[laneIndex];
        double total = _laneLengths[laneIndex];
        bool isLoop = _laneLoops[laneIndex];
        double remaining;
        if (total <= 0.0)
        {
            remaining = 0.0;
        }
        else if (isLoop)
        {
            remaining = progressMeters - total * DeterministicMath.Floor(progressMeters / total);
        }
        else
        {
            remaining = DeterministicMath.Clamp(progressMeters, 0.0, total);
        }

        int start = (int)lane.WaypointStart;
        int count = lane.WaypointCount;
        int segCount = isLoop ? count : count - 1;

        for (int s = 0; s < segCount; s++)
        {
            int idxA = start + s;
            int idxB = isLoop && s == count - 1 ? start : start + s + 1;
            MaritimeWaypoint a = _waypoints[idxA];
            MaritimeWaypoint b = _waypoints[idxB];
            double dx = b.EastMeters - a.EastMeters;
            double dy = b.NorthMeters - a.NorthMeters;
            double seg = DeterministicMath.Sqrt(dx * dx + dy * dy);
            if (seg <= 1e-6)
            {
                continue;
            }

            if (remaining <= seg || s == segCount - 1)
            {
                double t = DeterministicMath.Clamp(remaining / seg, 0.0, 1.0);
                eastMeters = a.EastMeters + dx * t;
                northMeters = a.NorthMeters + dy * t;
                courseRad = reverse ? DeterministicMath.Atan2(-dx, -dy) : DeterministicMath.Atan2(dx, dy);
                maxSpeedMs = DeterministicMath.Lerp(a.MaxSpeedMs, b.MaxSpeedMs, t);
                return;
            }

            remaining -= seg;
        }

        MaritimeWaypoint last = _waypoints[start + count - 1];
        eastMeters = last.EastMeters;
        northMeters = last.NorthMeters;
        courseRad = reverse ? DeterministicMath.Pi : 0.0;
        maxSpeedMs = last.MaxSpeedMs;
    }

    public byte[] ToBinary()
    {
        int payloadSize = _lanes.Length * LaneRecordSize + _waypoints.Length * WaypointRecordSize;
        var output = new byte[HeaderSize + payloadSize];
        Span<byte> payload = output.AsSpan(HeaderSize, payloadSize);
        int pos = 0;

        for (int i = 0; i < _lanes.Length; i++)
        {
            MaritimeLane l = _lanes[i];
            BinaryPrimitives.WriteUInt32LittleEndian(payload.Slice(pos, 4), l.LaneId);
            BinaryPrimitives.WriteUInt32LittleEndian(payload.Slice(pos + 4, 4), l.WaypointStart);
            BinaryPrimitives.WriteUInt16LittleEndian(payload.Slice(pos + 8, 2), l.WaypointCount);
            BinaryPrimitives.WriteUInt16LittleEndian(payload.Slice(pos + 10, 2), l.MinDepthMeters);
            payload[pos + 12] = (byte)l.Kind;
            payload[pos + 13] = (byte)l.DefaultFaction;
            BinaryPrimitives.WriteUInt16LittleEndian(payload.Slice(pos + 14, 2), 0);
            BinaryPrimitives.WriteUInt32LittleEndian(payload.Slice(pos + 16, 4), (uint)l.ActiveFromPacked);
            BinaryPrimitives.WriteUInt32LittleEndian(payload.Slice(pos + 20, 4), (uint)l.ActiveToPacked);
            BinaryPrimitives.WriteUInt64LittleEndian(payload.Slice(pos + 24, 8), l.NameHash);
            pos += LaneRecordSize;
        }

        for (int i = 0; i < _waypoints.Length; i++)
        {
            MaritimeWaypoint w = _waypoints[i];
            BinaryPrimitives.WriteDoubleLittleEndian(payload.Slice(pos, 8), w.EastMeters);
            BinaryPrimitives.WriteDoubleLittleEndian(payload.Slice(pos + 8, 8), w.NorthMeters);
            BinaryPrimitives.WriteInt32LittleEndian(payload.Slice(pos + 16, 4), w.MaxSpeedCmS);
            BinaryPrimitives.WriteInt32LittleEndian(payload.Slice(pos + 20, 4), w.ChannelWidthMeters);
            pos += WaypointRecordSize;
        }

        uint crc = RoadNetworkGraph.ComputeCrc32(payload);
        Span<byte> h = output.AsSpan(0, HeaderSize);
        BinaryPrimitives.WriteUInt32LittleEndian(h.Slice(0, 4), Magic);
        BinaryPrimitives.WriteUInt16LittleEndian(h.Slice(4, 2), FormatVersion);
        BinaryPrimitives.WriteUInt16LittleEndian(h.Slice(6, 2), 0);
        BinaryPrimitives.WriteUInt32LittleEndian(h.Slice(8, 4), (uint)_lanes.Length);
        BinaryPrimitives.WriteUInt32LittleEndian(h.Slice(12, 4), (uint)_waypoints.Length);
        BinaryPrimitives.WriteUInt32LittleEndian(h.Slice(16, 4), 0u);
        BinaryPrimitives.WriteUInt32LittleEndian(h.Slice(20, 4), crc);
        return output;
    }

    public static MaritimeLaneCatalog FromBinary(ReadOnlySpan<byte> data)
    {
        if (data.Length < HeaderSize)
        {
            throw new InvalidDataException("ISML buffer smaller than 24-byte header.");
        }

        uint magic = BinaryPrimitives.ReadUInt32LittleEndian(data.Slice(0, 4));
        if (magic != Magic)
        {
            throw new InvalidDataException($"Invalid ISML magic 0x{magic:X8}.");
        }

        ushort version = BinaryPrimitives.ReadUInt16LittleEndian(data.Slice(4, 2));
        if (version != FormatVersion)
        {
            throw new InvalidDataException($"Unsupported ISML version {version}.");
        }

        int laneCount = checked((int)BinaryPrimitives.ReadUInt32LittleEndian(data.Slice(8, 4)));
        int waypointCount = checked((int)BinaryPrimitives.ReadUInt32LittleEndian(data.Slice(12, 4)));
        uint expectedCrc = BinaryPrimitives.ReadUInt32LittleEndian(data.Slice(20, 4));

        int payloadSize = checked(laneCount * LaneRecordSize + waypointCount * WaypointRecordSize);
        if (data.Length != HeaderSize + payloadSize)
        {
            throw new InvalidDataException("ISML payload length mismatch.");
        }

        ReadOnlySpan<byte> payload = data.Slice(HeaderSize, payloadSize);
        uint actualCrc = RoadNetworkGraph.ComputeCrc32(payload);
        if (actualCrc != expectedCrc)
        {
            throw new InvalidDataException($"ISML CRC32 mismatch: expected 0x{expectedCrc:X8}, got 0x{actualCrc:X8}.");
        }

        int pos = 0;
        var lanes = new MaritimeLane[laneCount];
        for (int i = 0; i < laneCount; i++)
        {
            lanes[i] = new MaritimeLane(
                LaneId: BinaryPrimitives.ReadUInt32LittleEndian(payload.Slice(pos, 4)),
                WaypointStart: BinaryPrimitives.ReadUInt32LittleEndian(payload.Slice(pos + 4, 4)),
                WaypointCount: BinaryPrimitives.ReadUInt16LittleEndian(payload.Slice(pos + 8, 2)),
                MinDepthMeters: BinaryPrimitives.ReadUInt16LittleEndian(payload.Slice(pos + 10, 2)),
                Kind: (MaritimeLaneKind)payload[pos + 12],
                DefaultFaction: (TrafficFaction)payload[pos + 13],
                ActiveFromPacked: (int)BinaryPrimitives.ReadUInt32LittleEndian(payload.Slice(pos + 16, 4)),
                ActiveToPacked: (int)BinaryPrimitives.ReadUInt32LittleEndian(payload.Slice(pos + 20, 4)),
                NameHash: BinaryPrimitives.ReadUInt64LittleEndian(payload.Slice(pos + 24, 8)));
            pos += LaneRecordSize;
        }

        var waypoints = new MaritimeWaypoint[waypointCount];
        for (int i = 0; i < waypointCount; i++)
        {
            waypoints[i] = new MaritimeWaypoint(
                EastMeters: BinaryPrimitives.ReadDoubleLittleEndian(payload.Slice(pos, 8)),
                NorthMeters: BinaryPrimitives.ReadDoubleLittleEndian(payload.Slice(pos + 8, 8)),
                MaxSpeedCmS: BinaryPrimitives.ReadInt32LittleEndian(payload.Slice(pos + 16, 4)),
                ChannelWidthMeters: BinaryPrimitives.ReadInt32LittleEndian(payload.Slice(pos + 20, 4)));
            pos += WaypointRecordSize;
        }

        return new MaritimeLaneCatalog(lanes, waypoints);
    }

    public static MaritimeLaneCatalog LoadJson(string path) => ParseJson(File.ReadAllText(path));

    public static MaritimeLaneCatalog ParseJson(string json)
    {
        MaritimeLaneFile? file = JsonSerializer.Deserialize(json, MaritimeJsonContext.Default.MaritimeLaneFile);
        if (file is null || file.Version != 1 || file.Lanes is not { Length: > 0 })
        {
            throw new InvalidDataException("Invalid maritime_lanes.json catalog.");
        }

        int totalWaypoints = 0;
        for (int i = 0; i < file.Lanes.Length; i++)
        {
            if (file.Lanes[i].Waypoints is not { Length: >= 2 })
            {
                throw new InvalidDataException($"Lane '{file.Lanes[i].Id}' needs >= 2 waypoints.");
            }

            totalWaypoints += file.Lanes[i].Waypoints!.Length;
        }

        var lanes = new MaritimeLane[file.Lanes.Length];
        var waypoints = new MaritimeWaypoint[totalWaypoints];
        var vesselCounts = new int[file.Lanes.Length];
        var vesselIds = new string[file.Lanes.Length][];
        var loops = new bool[file.Lanes.Length];
        var originPortIds = new uint[file.Lanes.Length];
        var destPortIds = new uint[file.Lanes.Length];
        var patrolKinds = new MaritimePatrolKind[file.Lanes.Length];
        var turnaroundSeconds = new double[file.Lanes.Length];
        var factionOverrides = new bool[file.Lanes.Length];
        var wpLats = new double[totalWaypoints];
        var wpLons = new double[totalWaypoints];
        var wpHasLatLon = new bool[totalWaypoints];
        uint wpCursor = 0;
        for (int i = 0; i < file.Lanes.Length; i++)
        {
            MaritimeLaneDto dto = file.Lanes[i];
            int fromPacked = MissionDate.TryParseRangeBound(dto.ActiveFrom, false, out MissionDate fromDate) ? fromDate.Packed : 0;
            int toPacked = MissionDate.TryParseRangeBound(dto.ActiveTo, true, out MissionDate toDate) ? toDate.Packed : 0;
            MaritimeLaneKind laneKind = ParseKind(dto.Kind);
            lanes[i] = new MaritimeLane(
                LaneId: dto.LaneId,
                WaypointStart: wpCursor,
                WaypointCount: (ushort)dto.Waypoints!.Length,
                MinDepthMeters: dto.MinDepthM,
                Kind: laneKind,
                DefaultFaction: ParseFaction(dto.Faction),
                ActiveFromPacked: fromPacked,
                ActiveToPacked: toPacked,
                NameHash: Fnv1a64(dto.Id ?? string.Empty));
            vesselCounts[i] = dto.VesselCount > 0 ? dto.VesselCount : 1;
            loops[i] = dto.Loop;
            originPortIds[i] = dto.OriginPortId;
            destPortIds[i] = dto.DestPortId;
            patrolKinds[i] = string.IsNullOrWhiteSpace(dto.PatrolKind)
                ? DefaultPatrolKind(laneKind, dto.Loop && dto.Waypoints.Length > 2)
                : ParsePatrolKind(dto.PatrolKind);
            turnaroundSeconds[i] = dto.TurnaroundSec > 0.0 && double.IsFinite(dto.TurnaroundSec) ? dto.TurnaroundSec : 0.0;
            factionOverrides[i] = dto.FactionOverride;
            if (dto.VesselIds is { Length: > 0 } rawIds)
            {
                var cleaned = new string[rawIds.Length];
                for (int k = 0; k < rawIds.Length; k++)
                {
                    cleaned[k] = rawIds[k]?.Trim() ?? string.Empty;
                }

                vesselIds[i] = cleaned;
            }
            else
            {
                vesselIds[i] = Array.Empty<string>();
            }

            for (int w = 0; w < dto.Waypoints.Length; w++)
            {
                MaritimeWaypointDto wp = dto.Waypoints[w];
                if (wp.Lat is double lat && wp.Lon is double lon && double.IsFinite(lat) && double.IsFinite(lon))
                {
                    wpLats[wpCursor] = lat;
                    wpLons[wpCursor] = lon;
                    wpHasLatLon[wpCursor] = true;
                }

                waypoints[wpCursor++] = new MaritimeWaypoint(
                    wp.EastM,
                    wp.NorthM,
                    (int)DeterministicMath.Floor(wp.MaxSpeedMs * 100.0 + 0.5),
                    wp.ChannelWidthM);
            }
        }

        return new MaritimeLaneCatalog(
            lanes,
            waypoints,
            vesselCounts,
            vesselIds,
            loops,
            originPortIds,
            destPortIds,
            patrolKinds,
            turnaroundSeconds,
            factionOverrides,
            wpLats,
            wpLons,
            wpHasLatLon);
    }

    private static MaritimeLaneKind ParseKind(string? kind) =>
        (kind ?? string.Empty).Trim().ToLowerInvariant() switch
        {
            "coastalconvoy" => MaritimeLaneKind.CoastalConvoy,
            "uboatpatrol" => MaritimeLaneKind.UBoatPatrol,
            "riverbarge" => MaritimeLaneKind.RiverBarge,
            "navalpatrol" => MaritimeLaneKind.NavalPatrol,
            _ => throw new InvalidDataException($"Unknown maritime lane kind '{kind}'."),
        };

    private static MaritimePatrolKind DefaultPatrolKind(MaritimeLaneKind kind, bool isLoop) => kind switch
    {
        MaritimeLaneKind.CoastalConvoy => MaritimePatrolKind.Convoy,
        MaritimeLaneKind.UBoatPatrol => MaritimePatrolKind.SubmarineZone,
        MaritimeLaneKind.RiverBarge => MaritimePatrolKind.RiverBarge,
        MaritimeLaneKind.NavalPatrol => isLoop ? MaritimePatrolKind.PicketLoop : MaritimePatrolKind.Transit,
        _ => MaritimePatrolKind.Transit,
    };

    private static MaritimePatrolKind ParsePatrolKind(string? kind) =>
        (kind ?? string.Empty).Trim().ToLowerInvariant() switch
        {
            "transit" => MaritimePatrolKind.Transit,
            "convoy" => MaritimePatrolKind.Convoy,
            "picketloop" => MaritimePatrolKind.PicketLoop,
            "coastalsweep" => MaritimePatrolKind.CoastalSweep,
            "submarinezone" => MaritimePatrolKind.SubmarineZone,
            "fishingcircuit" => MaritimePatrolKind.FishingCircuit,
            "riverbarge" => MaritimePatrolKind.RiverBarge,
            _ => throw new InvalidDataException($"Unknown maritime patrolKind '{kind}'."),
        };

    internal static TrafficFaction ParseFaction(string? faction) =>
        (faction ?? string.Empty).Trim().ToLowerInvariant() switch
        {
            "neutral" or "" => TrafficFaction.Neutral,
            "allies" => TrafficFaction.Allies,
            "axis" => TrafficFaction.Axis,
            "soviet" => TrafficFaction.Soviet,
            _ => throw new InvalidDataException($"Unknown faction '{faction}'."),
        };

    private static ulong Fnv1a64(string text)
    {
        ulong h = 14695981039346656037UL;
        for (int i = 0; i < text.Length; i++)
        {
            h ^= text[i];
            h *= 1099511628211UL;
        }

        return h;
    }
}

internal sealed class MaritimeLaneFile
{
    public int Version { get; init; }
    public MaritimeLaneDto[]? Lanes { get; init; }
}

internal sealed class MaritimeLaneDto
{
    public uint LaneId { get; init; }
    public string? Id { get; init; }
    public string? Kind { get; init; }
    public string? Faction { get; init; }
    public ushort MinDepthM { get; init; }
    public string? ActiveFrom { get; init; }
    public string? ActiveTo { get; init; }
    public int VesselCount { get; init; } = 1;
    public string[]? VesselIds { get; init; }
    public bool Loop { get; init; }
    public uint OriginPortId { get; init; }
    public uint DestPortId { get; init; }
    public string? PatrolKind { get; init; }
    public double TurnaroundSec { get; init; }
    public bool FactionOverride { get; init; }
    public MaritimeWaypointDto[]? Waypoints { get; init; }
}

internal sealed class MaritimeWaypointDto
{
    public double EastM { get; init; }
    public double NorthM { get; init; }
    public double? Lat { get; init; }
    public double? Lon { get; init; }
    public double MaxSpeedMs { get; init; }
    public int ChannelWidthM { get; init; }
}

[JsonSerializable(typeof(MaritimeLaneFile))]
[JsonSourceGenerationOptions(PropertyNameCaseInsensitive = true)]
internal partial class MaritimeJsonContext : JsonSerializerContext;
