using System;
using System.Buffers.Binary;
using System.Collections.Generic;
using System.Text;
using IronSkies.FlightModel.Online;

namespace IronSkies.FlightModel.Net;

/// <summary>Client action in <see cref="OnlineLogbookActionPacket"/> (<see cref="OnlineLogbookNetProtocol.TypeLogbookAction"/> = 55).</summary>
public enum LogbookActionKind : byte { RequestSnapshot = 0, SetSquadronTag = 1 }

/// <summary>Client → server logbook query or squadron tag mutation (packet 55, Channel 0 reliable).</summary>
public sealed record OnlineLogbookActionPacket(LogbookActionKind Action, string SquadronTag = "", string OperationFilter = "");

/// <summary>Per-aircraft pilot stat row in <see cref="OnlineLogbookSnapshotPacket"/> (packet 54).</summary>
public readonly record struct OnlineLogbookAircraftRow(
    string AircraftId, int Sorties, int RtbCount, double FlightSeconds,
    int AirKills, int GroundKills, double SupplyKgDelivered)
{
    public double RtbRatePercent => Sorties > 0 ? (100.0 * RtbCount) / Sorties : 0.0;
}

/// <summary>Public leaderboard row in <see cref="OnlineLogbookSnapshotPacket"/> (zero email or OIDC sub fields).</summary>
public readonly record struct OnlineLogbookLeaderboardRow(
    string Callsign, string SquadronTag, int Sorties, int RtbCount,
    int AirKills, int GroundKills, double SupplyKgDelivered, int SectorsCaptured, int Score)
{
    public double RtbRatePercent => Sorties > 0 ? (100.0 * RtbCount) / Sorties : 0.0;
}

/// <summary>
/// Server → client personal career summary, per-aircraft table, top leaderboard, and active operation playlist
/// (<see cref="OnlineLogbookNetProtocol.TypeLogbookSnapshot"/> = 54, Channel 0 reliable). Zero raw <c>sub</c>/email fields.
/// </summary>
public sealed record OnlineLogbookSnapshotPacket(
    bool IsPersistent, string DisplayCallsign, string SquadronTag, string OperationFilter,
    int Sorties, int RtbCount, double FlightSeconds, int AirKills, int GroundKills,
    int MaritimeKills, int StrategicHits, double SupplyKgDelivered, int SectorsCaptured,
    int FriendlyFireKills, int Score,
    IReadOnlyList<OnlineLogbookAircraftRow> AircraftRows,
    IReadOnlyList<OnlineLogbookLeaderboardRow> LeaderboardRows,
    IReadOnlyList<string> PlaylistOperationIds,
    int ActiveOperationIndex)
{
    public double RtbRatePercent => Sorties > 0 ? (100.0 * RtbCount) / Sorties : 0.0;
}

/// <summary>
/// Additive Channel 0 reliable binary codec for Logbook packets 54 (<see cref="TypeLogbookSnapshot"/>)
/// and 55 (<see cref="TypeLogbookAction"/>) (ADR-0063 Phase 4 / Spec 0130).
/// </summary>
public static class OnlineLogbookNetProtocol
{
    public const byte TypeLogbookSnapshot = 54;
    public const byte TypeLogbookAction = 55;

    public const int MaxLogbookSnapshotBytes = 32_768;
    public const int MaxLogbookActionBytes = 128;
    public const int MaxAircraftRows = 64;
    public const int MaxLeaderboardRows = 32;
    public const int MaxPlaylistOps = 32;
    public const int MaxCallsignBytes = OnlineNetProtocol.MaxCallsignUtf8Bytes;
    public const int MaxIdBytes = OnlineNetProtocol.MaxIdUtf8Bytes;
    public const int MaxSquadronTagBytes = OnlinePilotLogbook.MaxSquadronTagLength;
    public const double MaxFlightSeconds = 1_000_000_000.0;
    public const double MaxSupplyKg = 1_000_000_000.0;

    private const int MinSnapshotHeaderBytes = 65; // type(1)+persist(1)+3*strLen(6)+9*i32(36)+2*f64(16)+3*count(3)+activeIdx(2)
    private const int MinAircraftRowBytes = 34;    // idLen(2)+4*i32(16)+2*f64(16)
    private const int MinLeaderboardRowBytes = 36; // csLen(2)+tagLen(2)+6*i32(24)+1*f64(8)

    private static readonly UTF8Encoding StrictUtf8 = new(encoderShouldEmitUTF8Identifier: false, throwOnInvalidBytes: true);

    public static bool IsLogbookPacket(byte packetType) => packetType is TypeLogbookSnapshot or TypeLogbookAction;

    /// <summary>Converts a <see cref="PilotLogbookView"/>, ranked leaderboard, and active playlist IDs into a wire-clamped packet.</summary>
    public static OnlineLogbookSnapshotPacket BuildSnapshotPacket(
        PilotLogbookView pilotView,
        IReadOnlyList<PilotLeaderboardEntry> leaderboard,
        IReadOnlyList<string>? playlistOperationIds = null,
        int activeOperationIndex = -1)
    {
        ArgumentNullException.ThrowIfNull(pilotView);
        leaderboard ??= Array.Empty<PilotLeaderboardEntry>();

        int acCount = System.Math.Min(pilotView.Aircraft.Count, MaxAircraftRows);
        var acRows = acCount == 0 ? Array.Empty<OnlineLogbookAircraftRow>() : new OnlineLogbookAircraftRow[acCount];
        for (int i = 0; i < acCount; i++)
        {
            PilotAircraftStats s = pilotView.Aircraft[i];
            acRows[i] = new OnlineLogbookAircraftRow(
                s.AircraftId, s.Sorties, s.RtbCount, s.FlightSeconds, s.AirKills, s.GroundKills, s.SupplyKgDelivered);
        }

        int lbCount = System.Math.Min(leaderboard.Count, MaxLeaderboardRows);
        var lbRows = lbCount == 0 ? Array.Empty<OnlineLogbookLeaderboardRow>() : new OnlineLogbookLeaderboardRow[lbCount];
        for (int i = 0; i < lbCount; i++)
        {
            PilotLeaderboardEntry e = leaderboard[i];
            lbRows[i] = new OnlineLogbookLeaderboardRow(
                e.Callsign, e.SquadronTag, e.Sorties, e.RtbCount,
                e.AirKills, e.GroundKills, e.SupplyKgDelivered, e.SectorsCaptured, e.Score);
        }

        int opCount = playlistOperationIds is null ? 0 : System.Math.Min(playlistOperationIds.Count, MaxPlaylistOps);
        var opIds = opCount == 0 ? Array.Empty<string>() : new string[opCount];
        for (int i = 0; i < opCount; i++) opIds[i] = playlistOperationIds![i];

        int clampedActiveIdx = activeOperationIndex >= 0 && activeOperationIndex < opCount ? activeOperationIndex : -1;
        string safeFilter = OperationPlaylist.IsValidSlug(pilotView.OperationFilter) ? pilotView.OperationFilter : string.Empty;

        return new OnlineLogbookSnapshotPacket(
            pilotView.IsPersistent, pilotView.DisplayCallsign, OnlinePilotLogbook.SanitizeSquadronTag(pilotView.SquadronTag), safeFilter,
            pilotView.Sorties, pilotView.RtbCount, pilotView.FlightSeconds,
            pilotView.AirKills, pilotView.GroundKills, pilotView.MaritimeKills, pilotView.StrategicHits,
            pilotView.SupplyKgDelivered, pilotView.SectorsCaptured, pilotView.FriendlyFireKills, pilotView.Score,
            acRows, lbRows, opIds, clampedActiveIdx);
    }

    public static byte[] EncodeLogbookSnapshot(OnlineLogbookSnapshotPacket packet)
    {
        ArgumentNullException.ThrowIfNull(packet);
        ValidateNonNeg(packet.Sorties, nameof(packet.Sorties));
        ValidateNonNeg(packet.RtbCount, nameof(packet.RtbCount));
        if (packet.RtbCount > packet.Sorties) throw new ArgumentOutOfRangeException(nameof(packet), "RtbCount > Sorties.");
        ValidateRange(packet.FlightSeconds, 0.0, MaxFlightSeconds, nameof(packet.FlightSeconds));
        ValidateNonNeg(packet.AirKills, nameof(packet.AirKills));
        ValidateNonNeg(packet.GroundKills, nameof(packet.GroundKills));
        ValidateNonNeg(packet.MaritimeKills, nameof(packet.MaritimeKills));
        ValidateNonNeg(packet.StrategicHits, nameof(packet.StrategicHits));
        ValidateRange(packet.SupplyKgDelivered, 0.0, MaxSupplyKg, nameof(packet.SupplyKgDelivered));
        ValidateNonNeg(packet.SectorsCaptured, nameof(packet.SectorsCaptured));
        ValidateNonNeg(packet.FriendlyFireKills, nameof(packet.FriendlyFireKills));

        string cleanTag = ValidateWireSquadronTag(packet.SquadronTag, nameof(packet));
        string filter = ValidateOptionalSlug(packet.OperationFilter, nameof(packet));

        IReadOnlyList<OnlineLogbookAircraftRow> acRows = packet.AircraftRows ?? Array.Empty<OnlineLogbookAircraftRow>();
        IReadOnlyList<OnlineLogbookLeaderboardRow> lbRows = packet.LeaderboardRows ?? Array.Empty<OnlineLogbookLeaderboardRow>();
        IReadOnlyList<string> opIds = packet.PlaylistOperationIds ?? Array.Empty<string>();
        if (acRows.Count > MaxAircraftRows) throw new ArgumentException($"AircraftRows exceeds {MaxAircraftRows}.", nameof(packet));
        if (lbRows.Count > MaxLeaderboardRows) throw new ArgumentException($"LeaderboardRows exceeds {MaxLeaderboardRows}.", nameof(packet));
        if (opIds.Count > MaxPlaylistOps) throw new ArgumentException($"PlaylistOperationIds exceeds {MaxPlaylistOps}.", nameof(packet));
        if (packet.ActiveOperationIndex < -1 || packet.ActiveOperationIndex >= opIds.Count)
            throw new ArgumentOutOfRangeException(nameof(packet), "ActiveOperationIndex out of range.");

        var buf = new List<byte>(256 + acRows.Count * 48 + lbRows.Count * 56 + opIds.Count * 28)
        { TypeLogbookSnapshot, packet.IsPersistent ? (byte)1 : (byte)0 };
        WriteString(buf, packet.DisplayCallsign, MaxCallsignBytes, nameof(packet));
        WriteString(buf, cleanTag, MaxSquadronTagBytes, nameof(packet));
        WriteString(buf, filter, MaxIdBytes, nameof(packet));
        WriteInt32(buf, packet.Sorties); WriteInt32(buf, packet.RtbCount); WriteDouble(buf, packet.FlightSeconds);
        WriteInt32(buf, packet.AirKills); WriteInt32(buf, packet.GroundKills); WriteInt32(buf, packet.MaritimeKills);
        WriteInt32(buf, packet.StrategicHits); WriteDouble(buf, packet.SupplyKgDelivered);
        WriteInt32(buf, packet.SectorsCaptured); WriteInt32(buf, packet.FriendlyFireKills); WriteInt32(buf, packet.Score);

        buf.Add((byte)acRows.Count);
        for (int i = 0; i < acRows.Count; i++)
        {
            OnlineLogbookAircraftRow r = acRows[i];
            if (string.IsNullOrWhiteSpace(r.AircraftId)) throw new ArgumentException("AircraftId empty.", nameof(packet));
            ValidateNonNeg(r.Sorties, nameof(packet)); ValidateNonNeg(r.RtbCount, nameof(packet));
            if (r.RtbCount > r.Sorties) throw new ArgumentOutOfRangeException(nameof(packet), "Aircraft RtbCount > Sorties.");
            ValidateRange(r.FlightSeconds, 0.0, MaxFlightSeconds, nameof(packet));
            ValidateNonNeg(r.AirKills, nameof(packet)); ValidateNonNeg(r.GroundKills, nameof(packet));
            ValidateRange(r.SupplyKgDelivered, 0.0, MaxSupplyKg, nameof(packet));
            WriteString(buf, r.AircraftId.Trim(), MaxIdBytes, nameof(packet));
            WriteInt32(buf, r.Sorties); WriteInt32(buf, r.RtbCount); WriteDouble(buf, r.FlightSeconds);
            WriteInt32(buf, r.AirKills); WriteInt32(buf, r.GroundKills); WriteDouble(buf, r.SupplyKgDelivered);
        }

        buf.Add((byte)lbRows.Count);
        for (int i = 0; i < lbRows.Count; i++)
        {
            OnlineLogbookLeaderboardRow r = lbRows[i];
            string rowTag = ValidateWireSquadronTag(r.SquadronTag, nameof(packet));
            ValidateNonNeg(r.Sorties, nameof(packet)); ValidateNonNeg(r.RtbCount, nameof(packet));
            if (r.RtbCount > r.Sorties) throw new ArgumentOutOfRangeException(nameof(packet), "Leaderboard RtbCount > Sorties.");
            ValidateNonNeg(r.AirKills, nameof(packet)); ValidateNonNeg(r.GroundKills, nameof(packet));
            ValidateRange(r.SupplyKgDelivered, 0.0, MaxSupplyKg, nameof(packet));
            ValidateNonNeg(r.SectorsCaptured, nameof(packet));
            WriteString(buf, r.Callsign, MaxCallsignBytes, nameof(packet));
            WriteString(buf, rowTag, MaxSquadronTagBytes, nameof(packet));
            WriteInt32(buf, r.Sorties); WriteInt32(buf, r.RtbCount); WriteInt32(buf, r.AirKills); WriteInt32(buf, r.GroundKills);
            WriteDouble(buf, r.SupplyKgDelivered); WriteInt32(buf, r.SectorsCaptured); WriteInt32(buf, r.Score);
        }

        buf.Add((byte)opIds.Count);
        for (int i = 0; i < opIds.Count; i++)
        {
            string opId = (opIds[i] ?? string.Empty).Trim();
            if (!OperationPlaylist.IsValidSlug(opId)) throw new ArgumentException($"Invalid op id '{opIds[i]}'.", nameof(packet));
            WriteString(buf, opId, MaxIdBytes, nameof(packet));
        }

        WriteInt16(buf, (short)packet.ActiveOperationIndex);
        if (buf.Count > MaxLogbookSnapshotBytes)
            throw new ArgumentException($"Logbook snapshot exceeds {MaxLogbookSnapshotBytes} B.", nameof(packet));
        return buf.ToArray();
    }

    public static bool TryDecodeLogbookSnapshot(ReadOnlySpan<byte> data, out OnlineLogbookSnapshotPacket? packet)
    {
        packet = null;
        if (data.Length < MinSnapshotHeaderBytes || data.Length > MaxLogbookSnapshotBytes || data[0] != TypeLogbookSnapshot)
            return false;

        int off = 1;
        if (!TryReadBool(data, ref off, out bool isPersistent)
            || !TryReadString(data, ref off, MaxCallsignBytes, out string displayCallsign)
            || !TryReadString(data, ref off, MaxSquadronTagBytes, out string rawTag) || !TryValidateWireTag(rawTag, out string cleanTag)
            || !TryReadString(data, ref off, MaxIdBytes, out string opFilter) || (opFilter.Length > 0 && !OperationPlaylist.IsValidSlug(opFilter))
            || !TryReadNonNegInt32(data, ref off, out int sorties) || !TryReadNonNegInt32(data, ref off, out int rtbCount) || rtbCount > sorties
            || !TryReadDouble(data, ref off, 0.0, MaxFlightSeconds, out double flightSeconds)
            || !TryReadNonNegInt32(data, ref off, out int airKills) || !TryReadNonNegInt32(data, ref off, out int groundKills)
            || !TryReadNonNegInt32(data, ref off, out int maritimeKills) || !TryReadNonNegInt32(data, ref off, out int strategicHits)
            || !TryReadDouble(data, ref off, 0.0, MaxSupplyKg, out double supplyKg)
            || !TryReadNonNegInt32(data, ref off, out int sectorsCaptured) || !TryReadNonNegInt32(data, ref off, out int friendlyFireKills)
            || !TryReadInt32(data, ref off, out int score))
            return false;

        if (!TryReadByte(data, ref off, out byte acCount) || acCount > MaxAircraftRows || data.Length - off < acCount * MinAircraftRowBytes)
            return false;
        var acRows = acCount == 0 ? Array.Empty<OnlineLogbookAircraftRow>() : new OnlineLogbookAircraftRow[acCount];
        for (int i = 0; i < acCount; i++)
        {
            if (!TryReadString(data, ref off, MaxIdBytes, out string acId) || acId.Length == 0
                || !TryReadNonNegInt32(data, ref off, out int acSorties) || !TryReadNonNegInt32(data, ref off, out int acRtb) || acRtb > acSorties
                || !TryReadDouble(data, ref off, 0.0, MaxFlightSeconds, out double acFlight)
                || !TryReadNonNegInt32(data, ref off, out int acAir) || !TryReadNonNegInt32(data, ref off, out int acGnd)
                || !TryReadDouble(data, ref off, 0.0, MaxSupplyKg, out double acSupply))
                return false;
            acRows[i] = new OnlineLogbookAircraftRow(acId, acSorties, acRtb, acFlight, acAir, acGnd, acSupply);
        }

        if (!TryReadByte(data, ref off, out byte lbCount) || lbCount > MaxLeaderboardRows || data.Length - off < lbCount * MinLeaderboardRowBytes)
            return false;
        var lbRows = lbCount == 0 ? Array.Empty<OnlineLogbookLeaderboardRow>() : new OnlineLogbookLeaderboardRow[lbCount];
        for (int i = 0; i < lbCount; i++)
        {
            if (!TryReadString(data, ref off, MaxCallsignBytes, out string cs)
                || !TryReadString(data, ref off, MaxSquadronTagBytes, out string rowTagRaw) || !TryValidateWireTag(rowTagRaw, out string rowTag)
                || !TryReadNonNegInt32(data, ref off, out int lbSorties) || !TryReadNonNegInt32(data, ref off, out int lbRtb) || lbRtb > lbSorties
                || !TryReadNonNegInt32(data, ref off, out int lbAir) || !TryReadNonNegInt32(data, ref off, out int lbGnd)
                || !TryReadDouble(data, ref off, 0.0, MaxSupplyKg, out double lbSupply)
                || !TryReadNonNegInt32(data, ref off, out int lbSectors) || !TryReadInt32(data, ref off, out int lbScore))
                return false;
            lbRows[i] = new OnlineLogbookLeaderboardRow(cs, rowTag, lbSorties, lbRtb, lbAir, lbGnd, lbSupply, lbSectors, lbScore);
        }

        if (!TryReadByte(data, ref off, out byte opCount) || opCount > MaxPlaylistOps || data.Length - off < opCount * 2 + 2)
            return false;
        var opIds = opCount == 0 ? Array.Empty<string>() : new string[opCount];
        for (int i = 0; i < opCount; i++)
        {
            if (!TryReadString(data, ref off, MaxIdBytes, out string opId) || !OperationPlaylist.IsValidSlug(opId)) return false;
            opIds[i] = opId;
        }

        if (!TryReadInt16(data, ref off, out short activeIdx) || activeIdx < -1 || activeIdx >= opCount || off != data.Length)
            return false;

        packet = new OnlineLogbookSnapshotPacket(
            isPersistent, displayCallsign, cleanTag, opFilter,
            sorties, rtbCount, flightSeconds, airKills, groundKills, maritimeKills, strategicHits,
            supplyKg, sectorsCaptured, friendlyFireKills, score, acRows, lbRows, opIds, activeIdx);
        return true;
    }

    public static byte[] EncodeLogbookAction(OnlineLogbookActionPacket action)
    {
        ArgumentNullException.ThrowIfNull(action);
        if ((byte)action.Action > (byte)LogbookActionKind.SetSquadronTag)
            throw new ArgumentOutOfRangeException(nameof(action), "Unknown LogbookActionKind.");
        string cleanTag = ValidateWireSquadronTag(action.SquadronTag, nameof(action));
        string filter = ValidateOptionalSlug(action.OperationFilter, nameof(action));

        var buf = new List<byte>(32) { TypeLogbookAction, (byte)action.Action };
        WriteString(buf, cleanTag, MaxSquadronTagBytes, nameof(action));
        WriteString(buf, filter, MaxIdBytes, nameof(action));
        if (buf.Count > MaxLogbookActionBytes)
            throw new ArgumentException($"Logbook action exceeds {MaxLogbookActionBytes} B.", nameof(action));
        return buf.ToArray();
    }

    public static bool TryDecodeLogbookAction(ReadOnlySpan<byte> data, out OnlineLogbookActionPacket? action)
    {
        action = null;
        if (data.Length < 6 || data.Length > MaxLogbookActionBytes || data[0] != TypeLogbookAction) return false;
        byte kindRaw = data[1];
        if (kindRaw > (byte)LogbookActionKind.SetSquadronTag) return false;
        int off = 2;
        if (!TryReadString(data, ref off, MaxSquadronTagBytes, out string rawTag) || !TryValidateWireTag(rawTag, out string cleanTag)
            || !TryReadString(data, ref off, MaxIdBytes, out string filter) || (filter.Length > 0 && !OperationPlaylist.IsValidSlug(filter))
            || off != data.Length)
            return false;
        action = new OnlineLogbookActionPacket((LogbookActionKind)kindRaw, cleanTag, filter);
        return true;
    }

    private static string ValidateWireSquadronTag(string? raw, string paramName) =>
        OnlinePilotLogbook.TrySanitizeSquadronTag(raw, out string clean)
            ? clean : throw new ArgumentException($"Invalid squadron tag '{raw}'.", paramName);

    private static bool TryValidateWireTag(string raw, out string clean)
    {
        clean = string.Empty;
        if (raw.Length == 0) return true;
        return OnlinePilotLogbook.TrySanitizeSquadronTag(raw, out clean) && string.Equals(raw, clean, StringComparison.Ordinal);
    }

    private static string ValidateOptionalSlug(string? raw, string paramName)
    {
        if (string.IsNullOrWhiteSpace(raw)) return string.Empty;
        string trimmed = raw.Trim();
        return OperationPlaylist.IsValidSlug(trimmed) ? trimmed : throw new ArgumentException($"Invalid slug '{raw}'.", paramName);
    }

    private static void ValidateNonNeg(int v, string p) { if (v < 0) throw new ArgumentOutOfRangeException(p, "Must be >= 0."); }

    private static void ValidateRange(double v, double min, double max, string p)
    { if (!double.IsFinite(v) || v < min || v > max) throw new ArgumentOutOfRangeException(p, $"Out of range [{min}, {max}]."); }

    private static void WriteString(List<byte> buf, string? value, int maxUtf8Bytes, string paramName)
    {
        byte[] utf8 = StrictUtf8.GetBytes(value ?? string.Empty);
        if (utf8.Length > maxUtf8Bytes) throw new ArgumentException($"String exceeds {maxUtf8Bytes} B.", paramName);
        WriteUInt16(buf, (ushort)utf8.Length);
        if (utf8.Length > 0) buf.AddRange(utf8);
    }

    private static void WriteUInt16(List<byte> buf, ushort v) { buf.Add((byte)(v & 0xFF)); buf.Add((byte)((v >> 8) & 0xFF)); }

    private static void WriteInt16(List<byte> buf, short v)
    { Span<byte> t = stackalloc byte[2]; BinaryPrimitives.WriteInt16LittleEndian(t, v); buf.Add(t[0]); buf.Add(t[1]); }

    private static void WriteInt32(List<byte> buf, int v)
    { Span<byte> t = stackalloc byte[4]; BinaryPrimitives.WriteInt32LittleEndian(t, v); for (int i = 0; i < 4; i++) buf.Add(t[i]); }

    private static void WriteDouble(List<byte> buf, double v)
    { Span<byte> t = stackalloc byte[8]; BinaryPrimitives.WriteDoubleLittleEndian(t, v); for (int i = 0; i < 8; i++) buf.Add(t[i]); }

    private static bool TryReadByte(ReadOnlySpan<byte> d, ref int o, out byte v) { v = 0; if (o >= d.Length) return false; v = d[o++]; return true; }
    private static bool TryReadBool(ReadOnlySpan<byte> d, ref int o, out bool v) { v = false; if (o >= d.Length || d[o] > 1) return false; v = d[o++] == 1; return true; }
    private static bool TryReadUInt16(ReadOnlySpan<byte> d, ref int o, out ushort v) { v = 0; if (d.Length - o < 2) return false; v = BinaryPrimitives.ReadUInt16LittleEndian(d.Slice(o, 2)); o += 2; return true; }
    private static bool TryReadInt16(ReadOnlySpan<byte> d, ref int o, out short v) { v = 0; if (d.Length - o < 2) return false; v = BinaryPrimitives.ReadInt16LittleEndian(d.Slice(o, 2)); o += 2; return true; }
    private static bool TryReadInt32(ReadOnlySpan<byte> d, ref int o, out int v) { v = 0; if (d.Length - o < 4) return false; v = BinaryPrimitives.ReadInt32LittleEndian(d.Slice(o, 4)); o += 4; return true; }
    private static bool TryReadNonNegInt32(ReadOnlySpan<byte> d, ref int o, out int v) => TryReadInt32(d, ref o, out v) && v >= 0;

    private static bool TryReadDouble(ReadOnlySpan<byte> d, ref int o, double min, double max, out double v)
    {
        v = 0.0;
        if (d.Length - o < 8) return false;
        double raw = BinaryPrimitives.ReadDoubleLittleEndian(d.Slice(o, 8));
        if (!double.IsFinite(raw) || raw < min || raw > max) return false;
        v = raw; o += 8;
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
