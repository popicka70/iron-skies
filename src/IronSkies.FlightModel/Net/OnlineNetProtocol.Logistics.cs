using System;
using System.Buffers.Binary;
using System.Collections.Generic;
using System.Text;
using IronSkies.FlightModel.Online;

namespace IronSkies.FlightModel.Net;

/// <summary>Per-airfield readiness, damaged pad, and supply-rate summary in packet 53 (Spec 0129).</summary>
public readonly record struct OnlineLogisticsAirfield(
    string AirfieldId,
    byte ReadinessPercent,
    byte ClosedPadCount,
    byte TotalPadCount,
    double SupplyRatePerMin,
    bool NeedsResupply);

/// <summary>Directed supply corridor status and map polyline endpoints in packet 53 (Spec 0129).</summary>
public readonly record struct OnlineLogisticsLinkState(
    string Id,
    string Coalition,
    LogisticsCorridorKind CorridorKind,
    LogisticsLinkStatus Status,
    byte ThroughputPercent,
    double RepairRemainingS,
    double FromLat,
    double FromLon,
    double ToLat,
    double ToLon);

/// <summary>Per-sector garrison strength and paratroop drop status in packet 53 (Spec 0129).</summary>
public readonly record struct OnlineLogisticsSectorState(
    string SectorId,
    byte GarrisonPercent,
    bool ParatroopDroppable,
    byte ActiveChuteCount);

/// <summary>
/// Server → client logistics, supply-line, airfield-pad, and paratroop drop-zone snapshot
/// (<see cref="OnlineLogisticsNetProtocol.TypeLogisticsState"/> = 53, Channel 0 reliable).
/// </summary>
public sealed record OnlineLogisticsStatePacket(
    OnlineCampaignMode CampaignMode,
    int CycleNumber,
    string MissionDate,
    IReadOnlyList<OnlineLogisticsAirfield> Airfields,
    IReadOnlyList<OnlineLogisticsLinkState> Links,
    IReadOnlyList<OnlineLogisticsSectorState> Sectors);

/// <summary>
/// Additive Channel 0 reliable wire codec for packet 53 (<see cref="TypeLogisticsState"/>).
/// Leaves <c>OnlineNetProtocol.cs</c>, <c>NetProtocol.cs</c>, and <c>OidcNetProtocol.cs</c> byte-identical.
/// </summary>
public static class OnlineLogisticsNetProtocol
{
    public const byte TypeLogisticsState = 53;
    public const int MaxLogisticsPacketBytes = 32_768;
    public const int MaxAirfields = OperationDefinition.MaxAirfields;
    public const int MaxLinks = OperationDefinition.MaxLogisticsLinks;
    public const int MaxSectors = OperationDefinition.MaxSectors;

    private const int MaxIdBytes = OnlineNetProtocol.MaxIdUtf8Bytes;
    private const int MaxCoalitionBytes = OnlineNetProtocol.MaxCoalitionIdUtf8Bytes;
    private const int MaxDateBytes = OnlineNetProtocol.MaxDateUtf8Bytes;
    private const double MaxSupplyRatePerMin = 10_000.0;
    private const double MaxRepairSeconds = 86_400.0;

    private static readonly UTF8Encoding StrictUtf8 = new(encoderShouldEmitUTF8Identifier: false, throwOnInvalidBytes: true);

    public static bool IsLogisticsPacket(byte packetType) => packetType == TypeLogisticsState;

    public static byte[] EncodeLogisticsState(OnlineLogisticsStatePacket packet)
    {
        ArgumentNullException.ThrowIfNull(packet);
        if ((byte)packet.CampaignMode > (byte)OnlineCampaignMode.Dynamic)
            throw new ArgumentOutOfRangeException(nameof(packet), "Invalid campaign mode.");
        if (packet.CycleNumber < 1)
            throw new ArgumentOutOfRangeException(nameof(packet), "CycleNumber must be >= 1.");

        IReadOnlyList<OnlineLogisticsAirfield> airfields = packet.Airfields ?? Array.Empty<OnlineLogisticsAirfield>();
        IReadOnlyList<OnlineLogisticsLinkState> links = packet.Links ?? Array.Empty<OnlineLogisticsLinkState>();
        IReadOnlyList<OnlineLogisticsSectorState> sectors = packet.Sectors ?? Array.Empty<OnlineLogisticsSectorState>();
        if (airfields.Count > MaxAirfields) throw new ArgumentException($"Airfield count exceeds {MaxAirfields}.", nameof(packet));
        if (links.Count > MaxLinks) throw new ArgumentException($"Link count exceeds {MaxLinks}.", nameof(packet));
        if (sectors.Count > MaxSectors) throw new ArgumentException($"Sector count exceeds {MaxSectors}.", nameof(packet));

        var buf = new List<byte>(256 + airfields.Count * 32 + links.Count * 72 + sectors.Count * 24)
        {
            TypeLogisticsState,
            (byte)packet.CampaignMode,
        };
        WriteInt32(buf, packet.CycleNumber);
        WriteString(buf, packet.MissionDate, MaxDateBytes, nameof(packet));

        buf.Add((byte)airfields.Count);
        for (int i = 0; i < airfields.Count; i++)
        {
            OnlineLogisticsAirfield af = airfields[i];
            if (af.ReadinessPercent > 100 || af.ClosedPadCount > af.TotalPadCount
                || !double.IsFinite(af.SupplyRatePerMin) || af.SupplyRatePerMin < 0.0 || af.SupplyRatePerMin > MaxSupplyRatePerMin)
                throw new ArgumentOutOfRangeException(nameof(packet), $"Invalid logistics airfield '{af.AirfieldId}'.");
            WriteString(buf, af.AirfieldId, MaxIdBytes, nameof(packet));
            buf.Add(af.ReadinessPercent);
            buf.Add(af.ClosedPadCount);
            buf.Add(af.TotalPadCount);
            WriteDouble(buf, af.SupplyRatePerMin);
            buf.Add(af.NeedsResupply ? (byte)1 : (byte)0);
        }

        buf.Add((byte)links.Count);
        for (int i = 0; i < links.Count; i++)
        {
            OnlineLogisticsLinkState l = links[i];
            if ((byte)l.CorridorKind > (byte)LogisticsCorridorKind.Sea
                || (byte)l.Status > (byte)LogisticsLinkStatus.ConvoyEnRoute
                || l.ThroughputPercent > 100
                || !double.IsFinite(l.RepairRemainingS) || l.RepairRemainingS < 0.0 || l.RepairRemainingS > MaxRepairSeconds)
                throw new ArgumentOutOfRangeException(nameof(packet), $"Invalid logistics link '{l.Id}'.");
            ValidateLatLon(l.FromLat, l.FromLon, nameof(packet));
            ValidateLatLon(l.ToLat, l.ToLon, nameof(packet));
            WriteString(buf, l.Id, MaxIdBytes, nameof(packet));
            WriteString(buf, l.Coalition, MaxCoalitionBytes, nameof(packet));
            buf.Add((byte)l.CorridorKind);
            buf.Add((byte)l.Status);
            buf.Add(l.ThroughputPercent);
            WriteDouble(buf, l.RepairRemainingS);
            WriteDouble(buf, l.FromLat);
            WriteDouble(buf, l.FromLon);
            WriteDouble(buf, l.ToLat);
            WriteDouble(buf, l.ToLon);
        }

        buf.Add((byte)sectors.Count);
        for (int i = 0; i < sectors.Count; i++)
        {
            OnlineLogisticsSectorState s = sectors[i];
            if (s.GarrisonPercent > 100)
                throw new ArgumentOutOfRangeException(nameof(packet), $"Invalid sector garrison '{s.SectorId}'.");
            WriteString(buf, s.SectorId, MaxIdBytes, nameof(packet));
            buf.Add(s.GarrisonPercent);
            buf.Add(s.ParatroopDroppable ? (byte)1 : (byte)0);
            buf.Add(s.ActiveChuteCount);
        }

        if (buf.Count > MaxLogisticsPacketBytes)
            throw new ArgumentException($"Logistics packet exceeds {MaxLogisticsPacketBytes} B.", nameof(packet));
        return buf.ToArray();
    }

    public static bool TryDecodeLogisticsState(ReadOnlySpan<byte> data, out OnlineLogisticsStatePacket? packet)
    {
        packet = null;
        if (data.Length < 11 || data.Length > MaxLogisticsPacketBytes || data[0] != TypeLogisticsState) return false;
        int off = 1;
        if (!TryReadByte(data, ref off, out byte modeRaw) || modeRaw > (byte)OnlineCampaignMode.Dynamic
            || !TryReadInt32(data, ref off, out int cycleNumber) || cycleNumber < 1
            || !TryReadString(data, ref off, MaxDateBytes, out string missionDate)
            || !TryReadByte(data, ref off, out byte afCount) || afCount > MaxAirfields
            || data.Length - off < afCount * 14)
            return false;

        var airfields = afCount == 0 ? Array.Empty<OnlineLogisticsAirfield>() : new OnlineLogisticsAirfield[afCount];
        for (int i = 0; i < afCount; i++)
        {
            if (!TryReadString(data, ref off, MaxIdBytes, out string afId)
                || !TryReadByte(data, ref off, out byte readiness) || readiness > 100
                || !TryReadByte(data, ref off, out byte closedPads)
                || !TryReadByte(data, ref off, out byte totalPads) || closedPads > totalPads
                || !TryReadDouble(data, ref off, 0.0, MaxSupplyRatePerMin, out double rate)
                || !TryReadBool(data, ref off, out bool needsResupply))
                return false;
            airfields[i] = new OnlineLogisticsAirfield(afId, readiness, closedPads, totalPads, rate, needsResupply);
        }

        if (!TryReadByte(data, ref off, out byte linkCount) || linkCount > MaxLinks
            || data.Length - off < linkCount * 47)
            return false;

        var links = linkCount == 0 ? Array.Empty<OnlineLogisticsLinkState>() : new OnlineLogisticsLinkState[linkCount];
        for (int i = 0; i < linkCount; i++)
        {
            if (!TryReadString(data, ref off, MaxIdBytes, out string linkId)
                || !TryReadString(data, ref off, MaxCoalitionBytes, out string coalition)
                || !TryReadByte(data, ref off, out byte corridorRaw) || corridorRaw > (byte)LogisticsCorridorKind.Sea
                || !TryReadByte(data, ref off, out byte statusRaw) || statusRaw > (byte)LogisticsLinkStatus.ConvoyEnRoute
                || !TryReadByte(data, ref off, out byte tpPct) || tpPct > 100
                || !TryReadDouble(data, ref off, 0.0, MaxRepairSeconds, out double repairS)
                || !TryReadDouble(data, ref off, -90.0, 90.0, out double fromLat)
                || !TryReadDouble(data, ref off, -180.0, 180.0, out double fromLon)
                || !TryReadDouble(data, ref off, -90.0, 90.0, out double toLat)
                || !TryReadDouble(data, ref off, -180.0, 180.0, out double toLon))
                return false;
            links[i] = new OnlineLogisticsLinkState(
                linkId, coalition, (LogisticsCorridorKind)corridorRaw, (LogisticsLinkStatus)statusRaw,
                tpPct, repairS, fromLat, fromLon, toLat, toLon);
        }

        if (!TryReadByte(data, ref off, out byte secCount) || secCount > MaxSectors
            || data.Length - off < secCount * 5)
            return false;

        var sectors = secCount == 0 ? Array.Empty<OnlineLogisticsSectorState>() : new OnlineLogisticsSectorState[secCount];
        for (int i = 0; i < secCount; i++)
        {
            if (!TryReadString(data, ref off, MaxIdBytes, out string secId)
                || !TryReadByte(data, ref off, out byte garrison) || garrison > 100
                || !TryReadBool(data, ref off, out bool droppable)
                || !TryReadByte(data, ref off, out byte chutes))
                return false;
            sectors[i] = new OnlineLogisticsSectorState(secId, garrison, droppable, chutes);
        }

        if (off != data.Length) return false;
        packet = new OnlineLogisticsStatePacket(
            (OnlineCampaignMode)modeRaw, cycleNumber, missionDate, airfields, links, sectors);
        return true;
    }

    private static void ValidateLatLon(double lat, double lon, string paramName)
    {
        if (!double.IsFinite(lat) || !double.IsFinite(lon) || lat < -90.0 || lat > 90.0 || lon < -180.0 || lon > 180.0)
            throw new ArgumentOutOfRangeException(paramName, "Coordinates out of WGS84 range.");
    }

    private static void WriteString(List<byte> buf, string? value, int maxUtf8Bytes, string paramName)
    {
        byte[] utf8 = StrictUtf8.GetBytes(value ?? string.Empty);
        if (utf8.Length > maxUtf8Bytes) throw new ArgumentException($"String exceeds {maxUtf8Bytes} UTF-8 bytes.", paramName);
        WriteUInt16(buf, (ushort)utf8.Length);
        if (utf8.Length > 0) buf.AddRange(utf8);
    }

    private static void WriteUInt16(List<byte> buf, ushort v) { buf.Add((byte)(v & 0xFF)); buf.Add((byte)((v >> 8) & 0xFF)); }

    private static void WriteInt32(List<byte> buf, int v)
    {
        Span<byte> t = stackalloc byte[4];
        BinaryPrimitives.WriteInt32LittleEndian(t, v);
        for (int i = 0; i < 4; i++) buf.Add(t[i]);
    }

    private static void WriteDouble(List<byte> buf, double v)
    {
        Span<byte> t = stackalloc byte[8];
        BinaryPrimitives.WriteDoubleLittleEndian(t, v);
        for (int i = 0; i < 8; i++) buf.Add(t[i]);
    }

    private static bool TryReadByte(ReadOnlySpan<byte> d, ref int o, out byte v)
    { v = 0; if (o >= d.Length) return false; v = d[o++]; return true; }

    private static bool TryReadBool(ReadOnlySpan<byte> d, ref int o, out bool v)
    { v = false; if (o >= d.Length || d[o] > 1) return false; v = d[o++] == 1; return true; }

    private static bool TryReadUInt16(ReadOnlySpan<byte> d, ref int o, out ushort v)
    { v = 0; if (d.Length - o < 2) return false; v = BinaryPrimitives.ReadUInt16LittleEndian(d.Slice(o, 2)); o += 2; return true; }

    private static bool TryReadInt32(ReadOnlySpan<byte> d, ref int o, out int v)
    { v = 0; if (d.Length - o < 4) return false; v = BinaryPrimitives.ReadInt32LittleEndian(d.Slice(o, 4)); o += 4; return true; }

    private static bool TryReadDouble(ReadOnlySpan<byte> d, ref int o, double min, double max, out double v)
    {
        v = 0.0;
        if (d.Length - o < 8) return false;
        double raw = BinaryPrimitives.ReadDoubleLittleEndian(d.Slice(o, 8));
        if (!double.IsFinite(raw) || raw < min || raw > max) return false;
        v = raw;
        o += 8;
        return true;
    }

    private static bool TryReadString(ReadOnlySpan<byte> d, ref int o, int maxUtf8Bytes, out string v)
    {
        v = string.Empty;
        if (!TryReadUInt16(d, ref o, out ushort len) || len > maxUtf8Bytes || d.Length - o < len) return false;
        if (len == 0) return true;
        try { v = StrictUtf8.GetString(d.Slice(o, len)); o += len; return true; }
        catch (DecoderFallbackException) { return false; }
    }
}
