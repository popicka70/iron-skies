using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Net;
using System.Net.Sockets;
using System.Text.Json;

namespace IronSkies.FlightModel.Net;

public enum IngressPeerStage : byte
{
    Pending = 0,
    Lobby = 1,
    InFlight = 2,
}

public enum IngressCommandKind : byte
{
    SortieRequest = 0,
    LogbookAction = 1,
    AdminCommand = 2,
}

public enum IngressVerdictKind : byte
{
    Allow = 0,
    DropPacket = 1,
    RejectConnection = 2,
    AutoBanAndDisconnect = 3,
}

public enum IngressViolationReason : byte
{
    None = 0,
    AutoBanned = 1,
    ConnectRateLimit = 2,
    PendingPerIpLimit = 3,
    ActivePerIpLimit = 4,
    GlobalPendingLimit = 5,
    OversizedPacket = 6,
    PacketRateFlood = 7,
    ByteRateFlood = 8,
    CommandFlood = 9,
    AuthFailureFlood = 10,
}

public readonly record struct IngressDecision(
    IngressVerdictKind Verdict,
    IngressViolationReason Reason,
    string NormalizedIp,
    int OffenseCount = 0,
    long BanDurationSeconds = 0,
    long BanExpiresUnixSeconds = 0,
    int StrikeCount = 0,
    bool ShouldLog = false,
    int SuppressedSinceLastLog = 0)
{
    public bool IsAllowed => Verdict == IngressVerdictKind.Allow;
    public bool ShouldDisconnect => Verdict is IngressVerdictKind.RejectConnection or IngressVerdictKind.AutoBanAndDisconnect;
    public bool IssuedAutoBan => Verdict == IngressVerdictKind.AutoBanAndDisconnect;
}

public readonly record struct ActiveAutoBanInfo(
    string Ip,
    string Reason,
    int OffenseCount,
    long BannedAtUnixSeconds,
    long ExpiresUnixSeconds);

public readonly record struct IngressMetricsSnapshot(
    int TrackedIps,
    int ActiveAutoBans,
    int GlobalPendingPeers,
    long TotalConnectsRejected,
    long TotalPacketsDropped,
    long TotalAutoBansIssued);

/// <summary>
/// Configuration for <see cref="ServerIngressGuard"/>. Defaults accommodate NAT households
/// (multiple players behind one public IP) while defending against single-IP and multi-IP
/// connection, slot, ECDH/auth, and packet floods.
/// </summary>
public sealed record ServerIngressConfig
{
    public bool Enabled { get; init; } = true;
    public bool RateLimitLoopback { get; init; }
    public int MaxConnectsPer10Seconds { get; init; } = 8;
    public int MaxConnectsPer60Seconds { get; init; } = 24;
    public int MaxPendingPerIp { get; init; } = 4;
    public int MaxActivePerIp { get; init; } = 6;
    public int MaxGlobalPending { get; init; } = 16;
    public int MaxPacketBytes { get; init; } = 2048;
    public int MaxOidcTokenPacketBytes { get; init; } = 8192;
    public int MaxPendingPacketsPerSecond { get; init; } = 20;
    public int MaxLobbyPacketsPerSecond { get; init; } = 40;
    public int MaxFlightPacketsPerSecond { get; init; } = 260;
    public int MaxBytesPerSecond { get; init; } = 96_000;
    public int MaxAuthFailuresPer60Seconds { get; init; } = 5;
    public int MaxSortieRequestsPer10Seconds { get; init; } = 12;
    public int MaxLogbookActionsPer10Seconds { get; init; } = 15;
    public int MaxAdminCommandsPer10Seconds { get; init; } = 15;
    public int StrikesToAutoBan { get; init; } = 3;
    public long StrikeWindowSeconds { get; init; } = 30;
    public long FirstBanSeconds { get; init; } = 900;
    public long SecondBanSeconds { get; init; } = 3_600;
    public long ThirdBanSeconds { get; init; } = 86_400;
    public long EscalationMemorySeconds { get; init; } = 86_400;
    public long LogDedupeSeconds { get; init; } = 30;
    public int MaxTrackedIps { get; init; } = 16_384;
    public int MaxConcurrentOidcValidations { get; init; } = 6;
    public IReadOnlyList<string> TrustedIps { get; init; } = Array.Empty<string>();
    public string? AutoBanPersistencePath { get; init; }
}

/// <summary>
/// Engine-free server ingress protection (Spec 0144): enforces per-IP connection rate limits,
/// concurrent pending/active caps, global handshake cap, pre-parse packet size caps, per-state
/// packet/byte/command limits, auth-failure flood detection, and progressive timed auto-bans
/// (<c>15m -&gt; 1h -&gt; 24h</c>) with bounded memory and optional atomic JSON persistence.
/// </summary>
public sealed class ServerIngressGuard
{
    private readonly struct TrustedNetwork
    {
        public readonly byte[] NetworkBytes;
        public readonly int PrefixLength;
        public readonly AddressFamily Family;

        public TrustedNetwork(byte[] networkBytes, int prefixLength, AddressFamily family)
        {
            NetworkBytes = networkBytes;
            PrefixLength = prefixLength;
            Family = family;
        }

        public bool Contains(IPAddress address)
        {
            if (address.AddressFamily != Family) return false;
            Span<byte> addrBytes = stackalloc byte[16];
            if (!address.TryWriteBytes(addrBytes, out int written) || written != NetworkBytes.Length)
            {
                return false;
            }

            int fullBytes = PrefixLength / 8;
            for (int i = 0; i < fullBytes; i++)
            {
                if (addrBytes[i] != NetworkBytes[i]) return false;
            }

            int remBits = PrefixLength % 8;
            if (remBits > 0)
            {
                byte mask = (byte)(0xFF << (8 - remBits));
                if ((addrBytes[fullBytes] & mask) != (NetworkBytes[fullBytes] & mask)) return false;
            }

            return true;
        }
    }

    private sealed class IpBucket
    {
        public string Ip = string.Empty;
        public long LastSeenUnix;

        // Sliding 10s and 60s connection attempt windows.
        public long Connect10Start;
        public int Connect10Count;
        public long Connect60Start;
        public int Connect60Count;

        // Live concurrent peer counts.
        public int PendingCount;
        public int ActiveCount;

        // Auth failure window (60s).
        public long AuthFailWindowStart;
        public int AuthFailCount;
        public int ExpiredTokenCount;

        // Progressive strike & auto-ban state.
        public long StrikeWindowStart;
        public int Strikes;
        public int OffenseCount;
        public long LastOffenseUnix;
        public long BannedAtUnix;
        public long BanExpiresUnix;
        public IngressViolationReason BanReason;

        // Log deduplication so floods do not spam stdout or rolling log files.
        public long LastSecurityLogUnix;
        public int SuppressedSinceLastLog;
    }

    private sealed class PeerState
    {
        public string Ip = string.Empty;
        public bool Trusted;
        public IngressPeerStage Stage;

        public long PacketSecondUnix;
        public int PacketsThisSecond;
        public int BytesThisSecond;
        public long LastViolationSecondUnix;

        public long Cmd10WindowStart;
        public int SortieCmdCount;
        public int LogbookCmdCount;
        public int AdminCmdCount;
    }

    private readonly ServerIngressConfig _config;
    private readonly List<TrustedNetwork> _trustedNetworks = new();
    private readonly Dictionary<string, IpBucket> _ips = new(StringComparer.Ordinal);
    private readonly Dictionary<long, PeerState> _peers = new();
    private readonly List<string> _evictScratch = new(64);
    private bool _autoBansDirty;

    public long TotalConnectsRejected { get; private set; }
    public long TotalPacketsDropped { get; private set; }
    public long TotalAutoBansIssued { get; private set; }

    public ServerIngressConfig Config => _config;
    public int TrackedIpCount => _ips.Count;

    public ServerIngressGuard(ServerIngressConfig? config = null, IList<string>? invalidTrustedEntries = null)
    {
        _config = config ?? new ServerIngressConfig();
        if (_config.TrustedIps is { Count: > 0 })
        {
            for (int i = 0; i < _config.TrustedIps.Count; i++)
            {
                string raw = (_config.TrustedIps[i] ?? string.Empty).Trim();
                if (raw.Length == 0) continue;
                if (TryParseNetwork(raw, out TrustedNetwork net))
                {
                    _trustedNetworks.Add(net);
                }
                else
                {
                    invalidTrustedEntries?.Add(raw);
                }
            }
        }
    }

    public static string NormalizeIp(string? rawIp)
    {
        if (string.IsNullOrWhiteSpace(rawIp)) return string.Empty;
        string trimmed = rawIp.Trim();
        if (!IPAddress.TryParse(trimmed, out IPAddress? parsed))
        {
            return string.Empty;
        }

        if (parsed.IsIPv4MappedToIPv6)
        {
            parsed = parsed.MapToIPv4();
        }

        return parsed.ToString();
    }

    public static bool TryValidateIpOrCidr(string? raw) =>
        !string.IsNullOrWhiteSpace(raw) && TryParseNetwork(raw.Trim(), out _);

    public bool IsTrustedIp(string? rawIp)
    {
        string normalized = NormalizeIp(rawIp);
        if (normalized.Length == 0 || !IPAddress.TryParse(normalized, out IPAddress? ip))
        {
            return false;
        }

        if (!_config.RateLimitLoopback && IPAddress.IsLoopback(ip))
        {
            return true;
        }

        for (int i = 0; i < _trustedNetworks.Count; i++)
        {
            if (_trustedNetworks[i].Contains(ip))
            {
                return true;
            }
        }

        return false;
    }

    public bool IsIpAutoBanned(string? rawIp, long nowUnixSeconds, out ActiveAutoBanInfo ban)
    {
        ban = default;
        if (!_config.Enabled) return false;
        string normalized = NormalizeIp(rawIp);
        if (normalized.Length == 0 || IsTrustedIp(normalized)) return false;
        if (!_ips.TryGetValue(normalized, out IpBucket? bucket)) return false;
        if (bucket.BanExpiresUnix <= nowUnixSeconds) return false;

        ban = new ActiveAutoBanInfo(
            bucket.Ip,
            FormatReason(bucket.BanReason),
            bucket.OffenseCount,
            bucket.BannedAtUnix,
            bucket.BanExpiresUnix);
        return true;
    }

    public IngressDecision EvaluateConnect(
        long peerId,
        string? remoteIp,
        int currentGlobalPending,
        long nowUnixSeconds)
    {
        string normalized = NormalizeIp(remoteIp);
        if (!_config.Enabled || normalized.Length == 0 || IsTrustedIp(normalized))
        {
            RegisterPeer(peerId, normalized, trusted: true);
            return new IngressDecision(IngressVerdictKind.Allow, IngressViolationReason.None, normalized);
        }

        IpBucket bucket = GetOrCreateBucket(normalized, nowUnixSeconds);

        // Already auto-banned: immediate silent drop (zero ECDH keygen, zero reply packets).
        if (bucket.BanExpiresUnix > nowUnixSeconds)
        {
            TotalConnectsRejected++;
            bool shouldLog = ConsumeLogBudget(bucket, nowUnixSeconds, out int suppressed);
            return new IngressDecision(
                IngressVerdictKind.RejectConnection,
                IngressViolationReason.AutoBanned,
                normalized,
                OffenseCount: bucket.OffenseCount,
                BanDurationSeconds: bucket.BanExpiresUnix - nowUnixSeconds,
                BanExpiresUnixSeconds: bucket.BanExpiresUnix,
                StrikeCount: bucket.Strikes,
                ShouldLog: shouldLog,
                SuppressedSinceLastLog: suppressed);
        }

        // Sliding 10 s & 60 s connect counters.
        if (nowUnixSeconds - bucket.Connect10Start >= 10)
        {
            bucket.Connect10Start = nowUnixSeconds;
            bucket.Connect10Count = 0;
        }

        if (nowUnixSeconds - bucket.Connect60Start >= 60)
        {
            bucket.Connect60Start = nowUnixSeconds;
            bucket.Connect60Count = 0;
        }

        bucket.Connect10Count++;
        bucket.Connect60Count++;

        int max10 = System.Math.Max(1, _config.MaxConnectsPer10Seconds);
        int max60 = System.Math.Max(max10, _config.MaxConnectsPer60Seconds);
        if (bucket.Connect10Count > max10 || bucket.Connect60Count > max60)
        {
            TotalConnectsRejected++;
            bool severe = bucket.Connect10Count >= max10 * 2 || bucket.Connect60Count >= max60 * 2;
            return ApplyStrikeOrBan(bucket, IngressViolationReason.ConnectRateLimit, nowUnixSeconds, forceBan: severe, isConnection: true);
        }

        // Global pending handshake cap protects slots without auto-banning innocent joining players.
        if (currentGlobalPending >= System.Math.Max(1, _config.MaxGlobalPending))
        {
            TotalConnectsRejected++;
            bool shouldLog = ConsumeLogBudget(bucket, nowUnixSeconds, out int suppressed);
            return new IngressDecision(
                IngressVerdictKind.RejectConnection,
                IngressViolationReason.GlobalPendingLimit,
                normalized,
                ShouldLog: shouldLog,
                SuppressedSinceLastLog: suppressed);
        }

        if (bucket.PendingCount >= System.Math.Max(1, _config.MaxPendingPerIp))
        {
            TotalConnectsRejected++;
            return ApplyStrikeOrBan(bucket, IngressViolationReason.PendingPerIpLimit, nowUnixSeconds, forceBan: false, isConnection: true);
        }

        if (bucket.ActiveCount >= System.Math.Max(1, _config.MaxActivePerIp))
        {
            TotalConnectsRejected++;
            bool shouldLog = ConsumeLogBudget(bucket, nowUnixSeconds, out int suppressed);
            return new IngressDecision(
                IngressVerdictKind.RejectConnection,
                IngressViolationReason.ActivePerIpLimit,
                normalized,
                ShouldLog: shouldLog,
                SuppressedSinceLastLog: suppressed);
        }

        RegisterPeer(peerId, normalized, trusted: false);
        bucket.PendingCount++;
        return new IngressDecision(IngressVerdictKind.Allow, IngressViolationReason.None, normalized);
    }

    public void PromotePeerStage(long peerId, IngressPeerStage newStage)
    {
        if (!_peers.TryGetValue(peerId, out PeerState? peer)) return;
        if (peer.Stage == newStage) return;

        IngressPeerStage oldStage = peer.Stage;
        peer.Stage = newStage;

        if (!peer.Trusted && peer.Ip.Length > 0 && _ips.TryGetValue(peer.Ip, out IpBucket? bucket))
        {
            if (oldStage == IngressPeerStage.Pending && newStage != IngressPeerStage.Pending)
            {
                if (bucket.PendingCount > 0) bucket.PendingCount--;
                bucket.ActiveCount++;
            }
            else if (oldStage != IngressPeerStage.Pending && newStage == IngressPeerStage.Pending)
            {
                if (bucket.ActiveCount > 0) bucket.ActiveCount--;
                bucket.PendingCount++;
            }
        }
    }

    public void OnPeerDisconnected(long peerId)
    {
        if (!_peers.Remove(peerId, out PeerState? peer)) return;
        if (!peer.Trusted && peer.Ip.Length > 0 && _ips.TryGetValue(peer.Ip, out IpBucket? bucket))
        {
            if (peer.Stage == IngressPeerStage.Pending)
            {
                if (bucket.PendingCount > 0) bucket.PendingCount--;
            }
            else
            {
                if (bucket.ActiveCount > 0) bucket.ActiveCount--;
            }
        }
    }

    public IngressDecision EvaluatePacket(long peerId, ReadOnlySpan<byte> packet, long nowUnixSeconds)
    {
        if (!_config.Enabled)
        {
            return new IngressDecision(IngressVerdictKind.Allow, IngressViolationReason.None, string.Empty);
        }

        if (!_peers.TryGetValue(peerId, out PeerState? peer))
        {
            // Untracked peer (e.g., race right after disconnect); apply size cap only.
            int cap = packet.Length > 0 && packet[0] == OidcNetProtocol.TypeAuthOidcToken
                ? _config.MaxOidcTokenPacketBytes
                : _config.MaxPacketBytes;
            if (packet.Length > cap)
            {
                TotalPacketsDropped++;
                return new IngressDecision(IngressVerdictKind.DropPacket, IngressViolationReason.OversizedPacket, string.Empty);
            }

            return new IngressDecision(IngressVerdictKind.Allow, IngressViolationReason.None, string.Empty);
        }

        if (peer.Trusted)
        {
            return new IngressDecision(IngressVerdictKind.Allow, IngressViolationReason.None, peer.Ip);
        }

        IpBucket bucket = GetOrCreateBucket(peer.Ip, nowUnixSeconds);
        if (bucket.BanExpiresUnix > nowUnixSeconds)
        {
            TotalPacketsDropped++;
            return new IngressDecision(
                IngressVerdictKind.AutoBanAndDisconnect,
                IngressViolationReason.AutoBanned,
                peer.Ip,
                OffenseCount: bucket.OffenseCount,
                BanDurationSeconds: bucket.BanExpiresUnix - nowUnixSeconds,
                BanExpiresUnixSeconds: bucket.BanExpiresUnix,
                ShouldLog: false);
        }

        int maxBytes = packet.Length > 0 && packet[0] == OidcNetProtocol.TypeAuthOidcToken
            ? _config.MaxOidcTokenPacketBytes
            : _config.MaxPacketBytes;
        if (packet.Length > maxBytes)
        {
            TotalPacketsDropped++;
            bool extreme = packet.Length > maxBytes * 4;
            return ApplyStrikeOrBan(bucket, IngressViolationReason.OversizedPacket, nowUnixSeconds, forceBan: extreme, isConnection: false);
        }

        if (peer.PacketSecondUnix != nowUnixSeconds)
        {
            peer.PacketSecondUnix = nowUnixSeconds;
            peer.PacketsThisSecond = 0;
            peer.BytesThisSecond = 0;
        }

        peer.PacketsThisSecond++;
        peer.BytesThisSecond += packet.Length;

        int maxPps = peer.Stage switch
        {
            IngressPeerStage.Pending => System.Math.Max(1, _config.MaxPendingPacketsPerSecond),
            IngressPeerStage.Lobby => System.Math.Max(1, _config.MaxLobbyPacketsPerSecond),
            _ => System.Math.Max(1, _config.MaxFlightPacketsPerSecond),
        };
        int maxBps = System.Math.Max(1024, _config.MaxBytesPerSecond);

        if (peer.PacketsThisSecond > maxPps || peer.BytesThisSecond > maxBps)
        {
            TotalPacketsDropped++;
            IngressViolationReason reason = peer.BytesThisSecond > maxBps
                ? IngressViolationReason.ByteRateFlood
                : IngressViolationReason.PacketRateFlood;
            bool severe = peer.PacketsThisSecond >= maxPps * 2 || peer.BytesThisSecond >= maxBps * 2;

            // Count at most one strike per second unless severe flood hits 2x ceiling immediately.
            if (!severe && peer.LastViolationSecondUnix == nowUnixSeconds)
            {
                return new IngressDecision(IngressVerdictKind.DropPacket, reason, peer.Ip, StrikeCount: bucket.Strikes, ShouldLog: false);
            }

            peer.LastViolationSecondUnix = nowUnixSeconds;
            return ApplyStrikeOrBan(bucket, reason, nowUnixSeconds, forceBan: severe, isConnection: false);
        }

        return new IngressDecision(IngressVerdictKind.Allow, IngressViolationReason.None, peer.Ip);
    }

    public IngressDecision EvaluateCommand(long peerId, IngressCommandKind kind, long nowUnixSeconds)
    {
        if (!_config.Enabled || !_peers.TryGetValue(peerId, out PeerState? peer) || peer.Trusted)
        {
            return new IngressDecision(IngressVerdictKind.Allow, IngressViolationReason.None, string.Empty);
        }

        if (nowUnixSeconds - peer.Cmd10WindowStart >= 10)
        {
            peer.Cmd10WindowStart = nowUnixSeconds;
            peer.SortieCmdCount = 0;
            peer.LogbookCmdCount = 0;
            peer.AdminCmdCount = 0;
        }

        int count;
        int limit;
        switch (kind)
        {
            case IngressCommandKind.SortieRequest:
                count = ++peer.SortieCmdCount;
                limit = System.Math.Max(1, _config.MaxSortieRequestsPer10Seconds);
                break;
            case IngressCommandKind.LogbookAction:
                count = ++peer.LogbookCmdCount;
                limit = System.Math.Max(1, _config.MaxLogbookActionsPer10Seconds);
                break;
            default:
                count = ++peer.AdminCmdCount;
                limit = System.Math.Max(1, _config.MaxAdminCommandsPer10Seconds);
                break;
        }

        if (count <= limit)
        {
            return new IngressDecision(IngressVerdictKind.Allow, IngressViolationReason.None, peer.Ip);
        }

        TotalPacketsDropped++;
        IpBucket bucket = GetOrCreateBucket(peer.Ip, nowUnixSeconds);
        bool severe = count >= limit * 3;
        return ApplyStrikeOrBan(bucket, IngressViolationReason.CommandFlood, nowUnixSeconds, forceBan: severe, isConnection: false);
    }

    public IngressDecision RecordAuthFailure(
        long peerId,
        string? remoteIp,
        bool isTokenExpired,
        long nowUnixSeconds)
    {
        string normalized = NormalizeIp(remoteIp);
        if (normalized.Length == 0 && _peers.TryGetValue(peerId, out PeerState? p))
        {
            normalized = p.Ip;
        }

        if (!_config.Enabled || normalized.Length == 0 || IsTrustedIp(normalized))
        {
            return new IngressDecision(IngressVerdictKind.Allow, IngressViolationReason.None, normalized);
        }

        IpBucket bucket = GetOrCreateBucket(normalized, nowUnixSeconds);
        if (nowUnixSeconds - bucket.AuthFailWindowStart >= 60)
        {
            bucket.AuthFailWindowStart = nowUnixSeconds;
            bucket.AuthFailCount = 0;
            bucket.ExpiredTokenCount = 0;
        }

        // Normal OIDC silent-refresh can produce 1-2 expired token attempts; only penalize sustained storms.
        if (isTokenExpired)
        {
            bucket.ExpiredTokenCount++;
            if (bucket.ExpiredTokenCount <= System.Math.Max(3, _config.MaxAuthFailuresPer60Seconds * 2))
            {
                return new IngressDecision(IngressVerdictKind.Allow, IngressViolationReason.None, normalized);
            }
        }
        else
        {
            bucket.AuthFailCount++;
        }

        int threshold = System.Math.Max(1, _config.MaxAuthFailuresPer60Seconds);
        if (bucket.AuthFailCount >= threshold || bucket.ExpiredTokenCount > threshold * 2)
        {
            return IssueAutoBan(bucket, IngressViolationReason.AuthFailureFlood, nowUnixSeconds);
        }

        return new IngressDecision(
            IngressVerdictKind.Allow,
            IngressViolationReason.None,
            normalized,
            StrikeCount: bucket.AuthFailCount);
    }

    public bool UnbanAutoIp(string? ipOrAll)
    {
        if (string.IsNullOrWhiteSpace(ipOrAll)) return false;
        string trimmed = ipOrAll.Trim();
        if (string.Equals(trimmed, "all", StringComparison.OrdinalIgnoreCase))
        {
            bool changed = false;
            foreach (IpBucket b in _ips.Values)
            {
                if (b.BanExpiresUnix > 0 || b.OffenseCount > 0)
                {
                    b.BanExpiresUnix = 0;
                    b.BannedAtUnix = 0;
                    b.OffenseCount = 0;
                    b.Strikes = 0;
                    b.AuthFailCount = 0;
                    changed = true;
                }
            }

            if (changed) _autoBansDirty = true;
            return changed;
        }

        string normalized = NormalizeIp(trimmed);
        if (normalized.Length == 0 || !_ips.TryGetValue(normalized, out IpBucket? bucket))
        {
            return false;
        }

        bool wasBanned = bucket.BanExpiresUnix > 0 || bucket.OffenseCount > 0;
        bucket.BanExpiresUnix = 0;
        bucket.BannedAtUnix = 0;
        bucket.OffenseCount = 0;
        bucket.Strikes = 0;
        bucket.AuthFailCount = 0;
        if (wasBanned) _autoBansDirty = true;
        return wasBanned;
    }

    public IReadOnlyList<ActiveAutoBanInfo> GetActiveAutoBans(long nowUnixSeconds)
    {
        var list = new List<ActiveAutoBanInfo>();
        foreach (IpBucket b in _ips.Values)
        {
            if (b.BanExpiresUnix > nowUnixSeconds)
            {
                list.Add(new ActiveAutoBanInfo(
                    b.Ip,
                    FormatReason(b.BanReason),
                    b.OffenseCount,
                    b.BannedAtUnix,
                    b.BanExpiresUnix));
            }
        }

        list.Sort((a, c) => string.CompareOrdinal(a.Ip, c.Ip));
        return list;
    }

    public IngressMetricsSnapshot GetMetrics(long nowUnixSeconds)
    {
        int activeBans = 0;
        int pendingPeers = 0;
        foreach (IpBucket b in _ips.Values)
        {
            if (b.BanExpiresUnix > nowUnixSeconds) activeBans++;
            pendingPeers += b.PendingCount;
        }

        return new IngressMetricsSnapshot(
            _ips.Count,
            activeBans,
            pendingPeers,
            TotalConnectsRejected,
            TotalPacketsDropped,
            TotalAutoBansIssued);
    }

    public int PruneExpired(long nowUnixSeconds)
    {
        _evictScratch.Clear();
        long staleHorizon = System.Math.Max(300L, _config.EscalationMemorySeconds);
        foreach ((string key, IpBucket b) in _ips)
        {
            if (b.BanExpiresUnix > 0 && b.BanExpiresUnix <= nowUnixSeconds)
            {
                b.BanExpiresUnix = 0;
                _autoBansDirty = true;
            }

            if (b.PendingCount == 0
                && b.ActiveCount == 0
                && b.BanExpiresUnix <= nowUnixSeconds
                && nowUnixSeconds - b.LastSeenUnix > staleHorizon)
            {
                _evictScratch.Add(key);
            }
        }

        for (int i = 0; i < _evictScratch.Count; i++)
        {
            _ips.Remove(_evictScratch[i]);
        }

        return _evictScratch.Count;
    }

    public bool LoadPersistedAutoBans(string? path, long nowUnixSeconds)
    {
        string target = string.IsNullOrWhiteSpace(path) ? (_config.AutoBanPersistencePath ?? string.Empty) : path;
        if (string.IsNullOrWhiteSpace(target) || !File.Exists(target)) return false;

        string json = File.ReadAllText(target);
        using JsonDocument doc = JsonDocument.Parse(json);
        if (!doc.RootElement.TryGetProperty("bans", out JsonElement bansEl) || bansEl.ValueKind != JsonValueKind.Array)
        {
            return false;
        }

        bool loadedAny = false;
        foreach (JsonElement item in bansEl.EnumerateArray())
        {
            string ip = item.TryGetProperty("ip", out JsonElement ipEl) ? NormalizeIp(ipEl.GetString()) : string.Empty;
            if (ip.Length == 0 || IsTrustedIp(ip)) continue;
            long expires = item.TryGetProperty("expiresUnix", out JsonElement expEl) && expEl.TryGetInt64(out long e) ? e : 0;
            if (expires <= nowUnixSeconds) continue;
            long bannedAt = item.TryGetProperty("bannedAtUnix", out JsonElement baEl) && baEl.TryGetInt64(out long ba) ? ba : nowUnixSeconds;
            int offenses = item.TryGetProperty("offenseCount", out JsonElement offEl) && offEl.TryGetInt32(out int oc) ? System.Math.Clamp(oc, 1, 100) : 1;
            string reasonStr = item.TryGetProperty("reason", out JsonElement rEl) ? (rEl.GetString() ?? string.Empty) : string.Empty;

            IpBucket bucket = GetOrCreateBucket(ip, nowUnixSeconds);
            bucket.BannedAtUnix = bannedAt;
            bucket.BanExpiresUnix = expires;
            bucket.OffenseCount = offenses;
            bucket.LastOffenseUnix = bannedAt;
            bucket.BanReason = ParseReason(reasonStr);
            loadedAny = true;
        }

        _autoBansDirty = false;
        return loadedAny;
    }

    public bool SavePersistedAutoBansIfDirty(string? path, long nowUnixSeconds, bool force = false)
    {
        if (!force && !_autoBansDirty) return false;
        string target = string.IsNullOrWhiteSpace(path) ? (_config.AutoBanPersistencePath ?? string.Empty) : path;
        if (string.IsNullOrWhiteSpace(target)) return false;

        IReadOnlyList<ActiveAutoBanInfo> active = GetActiveAutoBans(nowUnixSeconds);
        string full = Path.GetFullPath(target);
        string? dir = Path.GetDirectoryName(full);
        if (!string.IsNullOrEmpty(dir)) Directory.CreateDirectory(dir);

        string tmp = $"{full}.{Guid.NewGuid():N}.tmp";
        using (var fs = new FileStream(tmp, FileMode.Create, FileAccess.Write, FileShare.None))
        using (var writer = new Utf8JsonWriter(fs, new JsonWriterOptions { Indented = true }))
        {
            writer.WriteStartObject();
            writer.WriteNumber("schemaVersion", 1);
            writer.WriteNumber("savedAtUnix", nowUnixSeconds);
            writer.WriteStartArray("bans");
            for (int i = 0; i < active.Count; i++)
            {
                ActiveAutoBanInfo b = active[i];
                writer.WriteStartObject();
                writer.WriteString("ip", b.Ip);
                writer.WriteString("reason", b.Reason);
                writer.WriteNumber("offenseCount", b.OffenseCount);
                writer.WriteNumber("bannedAtUnix", b.BannedAtUnixSeconds);
                writer.WriteNumber("expiresUnix", b.ExpiresUnixSeconds);
                writer.WriteEndObject();
            }

            writer.WriteEndArray();
            writer.WriteEndObject();
            writer.Flush();
        }

        TrySetMode0600(tmp);
        File.Move(tmp, full, overwrite: true);
        TrySetMode0600(full);
        _autoBansDirty = false;
        return true;
    }

    public static string FormatReason(IngressViolationReason reason) => reason switch
    {
        IngressViolationReason.AutoBanned => "auto_banned",
        IngressViolationReason.ConnectRateLimit => "connect_rate_limit",
        IngressViolationReason.PendingPerIpLimit => "pending_per_ip_limit",
        IngressViolationReason.ActivePerIpLimit => "active_per_ip_limit",
        IngressViolationReason.GlobalPendingLimit => "global_pending_limit",
        IngressViolationReason.OversizedPacket => "oversized_packet",
        IngressViolationReason.PacketRateFlood => "packet_flood",
        IngressViolationReason.ByteRateFlood => "byte_flood",
        IngressViolationReason.CommandFlood => "command_flood",
        IngressViolationReason.AuthFailureFlood => "auth_failure_flood",
        _ => "none",
    };

    private static IngressViolationReason ParseReason(string raw) => raw switch
    {
        "connect_rate_limit" => IngressViolationReason.ConnectRateLimit,
        "pending_per_ip_limit" => IngressViolationReason.PendingPerIpLimit,
        "active_per_ip_limit" => IngressViolationReason.ActivePerIpLimit,
        "global_pending_limit" => IngressViolationReason.GlobalPendingLimit,
        "oversized_packet" => IngressViolationReason.OversizedPacket,
        "packet_flood" => IngressViolationReason.PacketRateFlood,
        "byte_flood" => IngressViolationReason.ByteRateFlood,
        "command_flood" => IngressViolationReason.CommandFlood,
        "auth_failure_flood" => IngressViolationReason.AuthFailureFlood,
        _ => IngressViolationReason.AutoBanned,
    };

    private void RegisterPeer(long peerId, string normalizedIp, bool trusted)
    {
        if (_peers.ContainsKey(peerId))
        {
            OnPeerDisconnected(peerId);
        }

        _peers[peerId] = new PeerState
        {
            Ip = normalizedIp,
            Trusted = trusted,
            Stage = IngressPeerStage.Pending,
        };
    }

    private IpBucket GetOrCreateBucket(string normalizedIp, long nowUnixSeconds)
    {
        if (_ips.TryGetValue(normalizedIp, out IpBucket? existing))
        {
            existing.LastSeenUnix = nowUnixSeconds;
            return existing;
        }

        int cap = System.Math.Max(64, _config.MaxTrackedIps);
        if (_ips.Count >= cap)
        {
            EvictForCapacity(nowUnixSeconds, cap);
        }

        var bucket = new IpBucket
        {
            Ip = normalizedIp,
            LastSeenUnix = nowUnixSeconds,
            Connect10Start = nowUnixSeconds,
            Connect60Start = nowUnixSeconds,
            AuthFailWindowStart = nowUnixSeconds,
            StrikeWindowStart = nowUnixSeconds,
        };
        _ips[normalizedIp] = bucket;
        return bucket;
    }

    private void EvictForCapacity(long nowUnixSeconds, int cap)
    {
        PruneExpired(nowUnixSeconds);
        if (_ips.Count < cap) return;

        // Evict the oldest idle non-banned IP first; fall back to oldest IP overall.
        string? oldestIdle = null;
        long oldestIdleTs = long.MaxValue;
        string? oldestAny = null;
        long oldestAnyTs = long.MaxValue;

        foreach ((string key, IpBucket b) in _ips)
        {
            if (b.LastSeenUnix < oldestAnyTs)
            {
                oldestAnyTs = b.LastSeenUnix;
                oldestAny = key;
            }

            if (b.PendingCount == 0 && b.ActiveCount == 0 && b.BanExpiresUnix <= nowUnixSeconds
                && b.LastSeenUnix < oldestIdleTs)
            {
                oldestIdleTs = b.LastSeenUnix;
                oldestIdle = key;
            }
        }

        string? victim = oldestIdle ?? oldestAny;
        if (victim is not null)
        {
            _ips.Remove(victim);
        }
    }

    private IngressDecision ApplyStrikeOrBan(
        IpBucket bucket,
        IngressViolationReason reason,
        long nowUnixSeconds,
        bool forceBan,
        bool isConnection)
    {
        long strikeWindow = System.Math.Max(1L, _config.StrikeWindowSeconds);
        if (nowUnixSeconds - bucket.StrikeWindowStart > strikeWindow)
        {
            bucket.StrikeWindowStart = nowUnixSeconds;
            bucket.Strikes = 0;
        }

        bucket.Strikes++;
        int threshold = System.Math.Max(1, _config.StrikesToAutoBan);
        if (forceBan || bucket.Strikes >= threshold)
        {
            return IssueAutoBan(bucket, reason, nowUnixSeconds);
        }

        bool shouldLog = ConsumeLogBudget(bucket, nowUnixSeconds, out int suppressed);
        return new IngressDecision(
            isConnection ? IngressVerdictKind.RejectConnection : IngressVerdictKind.DropPacket,
            reason,
            bucket.Ip,
            OffenseCount: bucket.OffenseCount,
            StrikeCount: bucket.Strikes,
            ShouldLog: shouldLog,
            SuppressedSinceLastLog: suppressed);
    }

    private IngressDecision IssueAutoBan(IpBucket bucket, IngressViolationReason reason, long nowUnixSeconds)
    {
        if (bucket.LastOffenseUnix > 0 && nowUnixSeconds - bucket.LastOffenseUnix > _config.EscalationMemorySeconds)
        {
            bucket.OffenseCount = 0;
        }

        bucket.OffenseCount++;
        bucket.LastOffenseUnix = nowUnixSeconds;
        bucket.BannedAtUnix = nowUnixSeconds;
        bucket.BanReason = reason;
        bucket.Strikes = 0;
        bucket.AuthFailCount = 0;

        long duration = bucket.OffenseCount switch
        {
            1 => System.Math.Max(10L, _config.FirstBanSeconds),
            2 => System.Math.Max(10L, _config.SecondBanSeconds),
            _ => System.Math.Max(10L, _config.ThirdBanSeconds),
        };
        bucket.BanExpiresUnix = nowUnixSeconds + duration;
        bucket.LastSecurityLogUnix = nowUnixSeconds;
        int suppressed = bucket.SuppressedSinceLastLog;
        bucket.SuppressedSinceLastLog = 0;

        TotalAutoBansIssued++;
        _autoBansDirty = true;

        return new IngressDecision(
            IngressVerdictKind.AutoBanAndDisconnect,
            reason,
            bucket.Ip,
            OffenseCount: bucket.OffenseCount,
            BanDurationSeconds: duration,
            BanExpiresUnixSeconds: bucket.BanExpiresUnix,
            StrikeCount: _config.StrikesToAutoBan,
            ShouldLog: true,
            SuppressedSinceLastLog: suppressed);
    }

    private bool ConsumeLogBudget(IpBucket bucket, long nowUnixSeconds, out int suppressed)
    {
        long dedupe = System.Math.Max(0L, _config.LogDedupeSeconds);
        if (bucket.LastSecurityLogUnix == 0 || nowUnixSeconds - bucket.LastSecurityLogUnix >= dedupe)
        {
            bucket.LastSecurityLogUnix = nowUnixSeconds;
            suppressed = bucket.SuppressedSinceLastLog;
            bucket.SuppressedSinceLastLog = 0;
            return true;
        }

        bucket.SuppressedSinceLastLog++;
        suppressed = 0;
        return false;
    }

    private static bool TryParseNetwork(string raw, out TrustedNetwork network)
    {
        network = default;
        int slash = raw.IndexOf('/');
        string ipPart = slash >= 0 ? raw[..slash].Trim() : raw;
        if (!IPAddress.TryParse(ipPart, out IPAddress? parsed))
        {
            return false;
        }

        if (parsed.IsIPv4MappedToIPv6)
        {
            parsed = parsed.MapToIPv4();
        }

        int maxBits = parsed.AddressFamily == AddressFamily.InterNetwork ? 32 : 128;
        int prefix = maxBits;
        if (slash >= 0)
        {
            string prefixStr = raw[(slash + 1)..].Trim();
            if (!int.TryParse(prefixStr, NumberStyles.None, CultureInfo.InvariantCulture, out prefix)
                || prefix < 1 || prefix > maxBits)
            {
                return false;
            }
        }

        byte[] bytes = parsed.GetAddressBytes();
        int fullBytes = prefix / 8;
        int remBits = prefix % 8;
        if (remBits > 0 && fullBytes < bytes.Length)
        {
            bytes[fullBytes] = (byte)(bytes[fullBytes] & (0xFF << (8 - remBits)));
            for (int i = fullBytes + 1; i < bytes.Length; i++) bytes[i] = 0;
        }
        else
        {
            for (int i = fullBytes; i < bytes.Length; i++) bytes[i] = 0;
        }

        network = new TrustedNetwork(bytes, prefix, parsed.AddressFamily);
        return true;
    }

    private static void TrySetMode0600(string filePath)
    {
        if (!OperatingSystem.IsLinux() && !OperatingSystem.IsMacOS()) return;
        try
        {
            File.SetUnixFileMode(filePath, UnixFileMode.UserRead | UnixFileMode.UserWrite);
        }
        catch
        {
            // Ignore on filesystems that do not support POSIX chmod.
        }
    }
}
