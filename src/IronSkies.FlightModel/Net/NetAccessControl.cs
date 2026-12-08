using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Net;
using System.Net.Sockets;
using System.Text;
using System.Text.Json;

namespace IronSkies.FlightModel.Net;

public enum AccessDecisionKind
{
    Allowed = 0,
    Banned = 1,
    NotWhitelisted = 2,
}

public readonly record struct AccessDecision(AccessDecisionKind Kind, string Reason);

public sealed class BanEntry
{
    public required string Entry { get; init; }
    public bool IsIpRule { get; init; }
    public string Reason { get; init; } = "";
    public long? ExpiresAtUnixSeconds { get; init; }

    public bool IsExpired(long nowUnixSeconds) =>
        ExpiresAtUnixSeconds is { } exp && nowUnixSeconds >= exp;
}

public readonly record struct ConnectedPeerInfo(
    long PeerId,
    byte PlayerId,
    string Callsign,
    string RemoteIp,
    string AircraftId);

public interface IServerAdminHost
{
    NetAccessControl AccessControl { get; }
    int ServerTick { get; }
    int MaxPlayers { get; }
    IReadOnlyList<ConnectedPeerInfo> GetConnectedPeers();
    bool KickPeer(long peerId, string reason);
    void BroadcastNotice(string message);
}

public readonly record struct AdminCommandResult(
    bool Ok,
    string Output,
    bool ModifiedAccessControl = false);

/// <summary>
/// Engine-free, deterministic server access control policy (banlist + optional whitelist)
/// with case-normalized callsign matching, IPv4/IPv6 CIDR matching, and atomic JSON
/// persistence. When unconfigured (default), <see cref="Evaluate"/> is a zero-allocation
/// allow-all fast path.
/// </summary>
public sealed class NetAccessControl
{
    public const int MaxCallsignUtf8Bytes = 64;
    private const string DefaultBanReason = "Banned by administrator";
    private const string DefaultNotWhitelistedReason = "Not on server whitelist";

    private readonly struct IpCidrRule : IEquatable<IpCidrRule>
    {
        public readonly byte[] NetworkBytes;
        public readonly int PrefixLength;
        public readonly AddressFamily Family;
        public readonly string Canonical;

        public IpCidrRule(byte[] networkBytes, int prefixLength, AddressFamily family, string canonical)
        {
            NetworkBytes = networkBytes;
            PrefixLength = prefixLength;
            Family = family;
            Canonical = canonical;
        }

        public bool Matches(IPAddress address)
        {
            IPAddress normalized = NormalizeIp(address);
            if (normalized.AddressFamily != Family)
            {
                return false;
            }

            byte[] candidate = normalized.GetAddressBytes();
            if (candidate.Length != NetworkBytes.Length)
            {
                return false;
            }

            int fullBytes = PrefixLength / 8;
            for (int i = 0; i < fullBytes; i++)
            {
                if (candidate[i] != NetworkBytes[i])
                {
                    return false;
                }
            }

            int remBits = PrefixLength % 8;
            if (remBits > 0)
            {
                byte mask = (byte)(0xFF << (8 - remBits));
                if ((candidate[fullBytes] & mask) != (NetworkBytes[fullBytes] & mask))
                {
                    return false;
                }
            }

            return true;
        }

        public bool Equals(IpCidrRule other) =>
            string.Equals(Canonical, other.Canonical, StringComparison.Ordinal);

        public override bool Equals(object? obj) => obj is IpCidrRule other && Equals(other);
        public override int GetHashCode() => StringComparer.Ordinal.GetHashCode(Canonical);
    }

    private sealed class StoredBan
    {
        public required string Entry;
        public IpCidrRule? IpRule;
        public string Reason = "";
        public long? ExpiresAtUnixSeconds;
    }

    private readonly Dictionary<string, string> _whitelistCallsigns =
        new(StringComparer.OrdinalIgnoreCase);
    private readonly Dictionary<string, IpCidrRule> _whitelistIps =
        new(StringComparer.Ordinal);
    private readonly Dictionary<string, StoredBan> _banCallsigns =
        new(StringComparer.OrdinalIgnoreCase);
    private readonly Dictionary<string, StoredBan> _banIps =
        new(StringComparer.Ordinal);

    public bool WhitelistEnabled { get; set; }
    public string? WhitelistPath { get; set; }
    public string? BanlistPath { get; set; }

    public int WhitelistCount => _whitelistCallsigns.Count + _whitelistIps.Count;
    public int BanCount => _banCallsigns.Count + _banIps.Count;

    public bool IsConfigured =>
        WhitelistEnabled
        || WhitelistCount > 0
        || BanCount > 0
        || !string.IsNullOrEmpty(WhitelistPath)
        || !string.IsNullOrEmpty(BanlistPath);

    public static bool TryNormalizeCallsign(string? raw, out string normalized)
    {
        normalized = string.Empty;
        if (string.IsNullOrWhiteSpace(raw))
        {
            return false;
        }

        string trimmed = raw.Trim();
        foreach (char ch in trimmed)
        {
            if (char.IsControl(ch))
            {
                return false;
            }
        }

        if (Encoding.UTF8.GetByteCount(trimmed) > MaxCallsignUtf8Bytes)
        {
            return false;
        }

        normalized = trimmed;
        return true;
    }

    public static bool TryNormalizeIpAddress(string? raw, out IPAddress address)
    {
        address = IPAddress.None;
        if (string.IsNullOrWhiteSpace(raw))
        {
            return false;
        }

        string trimmed = raw.Trim();
        if (trimmed.Contains('/', StringComparison.Ordinal))
        {
            return false;
        }

        if (!IsStrictIpLiteral(trimmed))
        {
            return false;
        }

        if (!IPAddress.TryParse(trimmed, out IPAddress? parsed))
        {
            return false;
        }

        address = NormalizeIp(parsed);
        return true;
    }

    public static bool IsValidIpOrCidr(string? raw) => TryParseIpOrCidr(raw, out _);

    public AccessDecision Evaluate(
        string? callsign, string? remoteIp, long? nowUnixSeconds = null)
    {
        if (!WhitelistEnabled && _banCallsigns.Count == 0 && _banIps.Count == 0)
        {
            return new AccessDecision(AccessDecisionKind.Allowed, string.Empty);
        }

        long now = nowUnixSeconds ?? DateTimeOffset.UtcNow.ToUnixTimeSeconds();
        bool hasIp = TryNormalizeIpAddress(remoteIp, out IPAddress ip);
        bool hasCallsign = TryNormalizeCallsign(callsign, out string normCallsign);

        if (_banIps.Count > 0 && hasIp)
        {
            foreach (StoredBan ban in _banIps.Values)
            {
                if (ban.ExpiresAtUnixSeconds is { } exp && now >= exp)
                {
                    continue;
                }

                if (ban.IpRule is { } rule && rule.Matches(ip))
                {
                    string reason = string.IsNullOrEmpty(ban.Reason) ? DefaultBanReason : ban.Reason;
                    return new AccessDecision(AccessDecisionKind.Banned, reason);
                }
            }
        }

        if (_banCallsigns.Count > 0 && hasCallsign
            && _banCallsigns.TryGetValue(normCallsign, out StoredBan? callsignBan))
        {
            if (callsignBan.ExpiresAtUnixSeconds is not { } exp || now < exp)
            {
                string reason = string.IsNullOrEmpty(callsignBan.Reason)
                    ? DefaultBanReason
                    : callsignBan.Reason;
                return new AccessDecision(AccessDecisionKind.Banned, reason);
            }
        }

        if (!WhitelistEnabled)
        {
            return new AccessDecision(AccessDecisionKind.Allowed, string.Empty);
        }

        if (hasIp)
        {
            foreach (IpCidrRule rule in _whitelistIps.Values)
            {
                if (rule.Matches(ip))
                {
                    return new AccessDecision(AccessDecisionKind.Allowed, string.Empty);
                }
            }
        }

        if (hasCallsign && _whitelistCallsigns.ContainsKey(normCallsign))
        {
            return new AccessDecision(AccessDecisionKind.Allowed, string.Empty);
        }

        return new AccessDecision(AccessDecisionKind.NotWhitelisted, DefaultNotWhitelistedReason);
    }

    public bool IsIpBanned(string? remoteIp, long? nowUnixSeconds = null)
    {
        if (_banIps.Count == 0 || !TryNormalizeIpAddress(remoteIp, out IPAddress ip))
        {
            return false;
        }

        long now = nowUnixSeconds ?? DateTimeOffset.UtcNow.ToUnixTimeSeconds();
        foreach (StoredBan ban in _banIps.Values)
        {
            if (ban.ExpiresAtUnixSeconds is { } exp && now >= exp)
            {
                continue;
            }

            if (ban.IpRule is { } rule && rule.Matches(ip))
            {
                return true;
            }
        }

        return false;
    }

    public bool IsIpMatchedByRule(string? remoteIp, string? ipOrCidrRule)
    {
        if (!TryNormalizeIpAddress(remoteIp, out IPAddress ip)
            || !TryParseIpOrCidr(ipOrCidrRule, out IpCidrRule rule))
        {
            return false;
        }

        return rule.Matches(ip);
    }

    public bool AddWhitelist(string? entry)
    {
        if (TryParseIpOrCidr(entry, out IpCidrRule rule))
        {
            return _whitelistIps.TryAdd(rule.Canonical, rule);
        }

        if (TryNormalizeCallsign(entry, out string callsign))
        {
            return _whitelistCallsigns.TryAdd(callsign, callsign);
        }

        return false;
    }

    public bool RemoveWhitelist(string? entry)
    {
        if (TryParseIpOrCidr(entry, out IpCidrRule rule))
        {
            return _whitelistIps.Remove(rule.Canonical);
        }

        if (TryNormalizeCallsign(entry, out string callsign))
        {
            return _whitelistCallsigns.Remove(callsign);
        }

        return false;
    }

    public void ClearWhitelist()
    {
        _whitelistCallsigns.Clear();
        _whitelistIps.Clear();
    }

    public IReadOnlyList<string> GetWhitelistEntries()
    {
        var entries = new List<string>(_whitelistCallsigns.Count + _whitelistIps.Count);
        entries.AddRange(_whitelistCallsigns.Values);
        entries.AddRange(_whitelistIps.Keys);
        entries.Sort(StringComparer.OrdinalIgnoreCase);
        return entries;
    }

    public bool AddBan(
        string? entry, string? reason = null, long? expiresAtUnixSeconds = null)
    {
        string cleanReason = SanitizeReason(reason);
        if (TryParseIpOrCidr(entry, out IpCidrRule rule))
        {
            _banIps[rule.Canonical] = new StoredBan
            {
                Entry = rule.Canonical,
                IpRule = rule,
                Reason = cleanReason,
                ExpiresAtUnixSeconds = expiresAtUnixSeconds,
            };
            return true;
        }

        if (TryNormalizeCallsign(entry, out string callsign))
        {
            _banCallsigns[callsign] = new StoredBan
            {
                Entry = callsign,
                IpRule = null,
                Reason = cleanReason,
                ExpiresAtUnixSeconds = expiresAtUnixSeconds,
            };
            return true;
        }

        return false;
    }

    public bool RemoveBan(string? entry)
    {
        if (TryParseIpOrCidr(entry, out IpCidrRule rule))
        {
            return _banIps.Remove(rule.Canonical);
        }

        if (TryNormalizeCallsign(entry, out string callsign))
        {
            return _banCallsigns.Remove(callsign);
        }

        return false;
    }

    public void ClearBans()
    {
        _banCallsigns.Clear();
        _banIps.Clear();
    }

    public int PruneExpiredBans(long? nowUnixSeconds = null)
    {
        long now = nowUnixSeconds ?? DateTimeOffset.UtcNow.ToUnixTimeSeconds();
        int removed = 0;

        if (_banCallsigns.Count > 0)
        {
            var expiredKeys = new List<string>();
            foreach ((string key, StoredBan ban) in _banCallsigns)
            {
                if (ban.ExpiresAtUnixSeconds is { } exp && now >= exp)
                {
                    expiredKeys.Add(key);
                }
            }

            foreach (string key in expiredKeys)
            {
                _banCallsigns.Remove(key);
                removed++;
            }
        }

        if (_banIps.Count > 0)
        {
            var expiredKeys = new List<string>();
            foreach ((string key, StoredBan ban) in _banIps)
            {
                if (ban.ExpiresAtUnixSeconds is { } exp && now >= exp)
                {
                    expiredKeys.Add(key);
                }
            }

            foreach (string key in expiredKeys)
            {
                _banIps.Remove(key);
                removed++;
            }
        }

        return removed;
    }

    public IReadOnlyList<BanEntry> GetBanEntries(long? nowUnixSeconds = null)
    {
        long now = nowUnixSeconds ?? DateTimeOffset.UtcNow.ToUnixTimeSeconds();
        var list = new List<BanEntry>(_banCallsigns.Count + _banIps.Count);
        foreach (StoredBan ban in _banCallsigns.Values)
        {
            if (ban.ExpiresAtUnixSeconds is { } exp && now >= exp)
            {
                continue;
            }

            list.Add(new BanEntry
            {
                Entry = ban.Entry,
                IsIpRule = false,
                Reason = ban.Reason,
                ExpiresAtUnixSeconds = ban.ExpiresAtUnixSeconds,
            });
        }

        foreach (StoredBan ban in _banIps.Values)
        {
            if (ban.ExpiresAtUnixSeconds is { } exp && now >= exp)
            {
                continue;
            }

            list.Add(new BanEntry
            {
                Entry = ban.Entry,
                IsIpRule = true,
                Reason = ban.Reason,
                ExpiresAtUnixSeconds = ban.ExpiresAtUnixSeconds,
            });
        }

        list.Sort((a, b) => StringComparer.OrdinalIgnoreCase.Compare(a.Entry, b.Entry));
        return list;
    }

    public void LoadWhitelist(string path, bool? forceEnabled = null)
    {
        ArgumentException.ThrowIfNullOrWhiteSpace(path);
        string json = File.ReadAllText(path, Encoding.UTF8);
        ParseWhitelistJson(json, forceEnabled);
        WhitelistPath = path;
    }

    public void ParseWhitelistJson(string json, bool? forceEnabled = null)
    {
        ArgumentNullException.ThrowIfNull(json);
        using JsonDocument doc = JsonDocument.Parse(json, new JsonDocumentOptions
        {
            AllowTrailingCommas = true,
            CommentHandling = JsonCommentHandling.Skip,
        });

        var callsigns = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
        var ips = new Dictionary<string, IpCidrRule>(StringComparer.Ordinal);
        bool enabled = forceEnabled ?? true;

        JsonElement root = doc.RootElement;
        JsonElement entriesElement;
        if (root.ValueKind == JsonValueKind.Array)
        {
            entriesElement = root;
        }
        else if (root.ValueKind == JsonValueKind.Object)
        {
            if (forceEnabled is null && root.TryGetProperty("enabled", out JsonElement enabledProp))
            {
                if (enabledProp.ValueKind is not (JsonValueKind.True or JsonValueKind.False))
                {
                    throw new FormatException("Whitelist 'enabled' property must be a boolean.");
                }

                enabled = enabledProp.GetBoolean();
            }

            if (!root.TryGetProperty("entries", out entriesElement))
            {
                entriesElement = default;
            }
            else if (entriesElement.ValueKind != JsonValueKind.Array)
            {
                throw new FormatException("Whitelist 'entries' property must be an array.");
            }
        }
        else
        {
            throw new FormatException("Whitelist JSON root must be an object or array.");
        }

        if (entriesElement.ValueKind == JsonValueKind.Array)
        {
            foreach (JsonElement item in entriesElement.EnumerateArray())
            {
                if (item.ValueKind != JsonValueKind.String)
                {
                    throw new FormatException("Whitelist entries must be strings.");
                }

                string? raw = item.GetString();
                if (TryParseIpOrCidr(raw, out IpCidrRule rule))
                {
                    ips[rule.Canonical] = rule;
                }
                else if (TryNormalizeCallsign(raw, out string callsign))
                {
                    callsigns[callsign] = callsign;
                }
                else
                {
                    throw new FormatException($"Invalid whitelist entry '{raw}'.");
                }
            }
        }

        _whitelistCallsigns.Clear();
        foreach ((string k, string v) in callsigns)
        {
            _whitelistCallsigns[k] = v;
        }

        _whitelistIps.Clear();
        foreach ((string k, IpCidrRule v) in ips)
        {
            _whitelistIps[k] = v;
        }

        WhitelistEnabled = enabled;
    }

    public string SerializeWhitelistJson()
    {
        using var stream = new MemoryStream();
        using (var writer = new Utf8JsonWriter(stream, new JsonWriterOptions { Indented = true }))
        {
            writer.WriteStartObject();
            writer.WriteBoolean("enabled", WhitelistEnabled);
            writer.WriteStartArray("entries");
            foreach (string entry in GetWhitelistEntries())
            {
                writer.WriteStringValue(entry);
            }

            writer.WriteEndArray();
            writer.WriteEndObject();
        }

        return Encoding.UTF8.GetString(stream.ToArray()) + "\n";
    }

    public void SaveWhitelist(string? path = null)
    {
        string target = path ?? WhitelistPath
            ?? throw new InvalidOperationException("No whitelist path configured.");
        WhitelistPath = target;
        WriteAtomicUtf8(target, SerializeWhitelistJson());
    }

    public void LoadBanlist(string path)
    {
        ArgumentException.ThrowIfNullOrWhiteSpace(path);
        string json = File.ReadAllText(path, Encoding.UTF8);
        ParseBanlistJson(json);
        BanlistPath = path;
    }

    public void ParseBanlistJson(string json)
    {
        ArgumentNullException.ThrowIfNull(json);
        using JsonDocument doc = JsonDocument.Parse(json, new JsonDocumentOptions
        {
            AllowTrailingCommas = true,
            CommentHandling = JsonCommentHandling.Skip,
        });

        JsonElement root = doc.RootElement;
        JsonElement bansElement;
        if (root.ValueKind == JsonValueKind.Array)
        {
            bansElement = root;
        }
        else if (root.ValueKind == JsonValueKind.Object)
        {
            if (!root.TryGetProperty("bans", out bansElement))
            {
                bansElement = default;
            }
            else if (bansElement.ValueKind != JsonValueKind.Array)
            {
                throw new FormatException("Banlist 'bans' property must be an array.");
            }
        }
        else
        {
            throw new FormatException("Banlist JSON root must be an object or array.");
        }

        var callsigns = new Dictionary<string, StoredBan>(StringComparer.OrdinalIgnoreCase);
        var ips = new Dictionary<string, StoredBan>(StringComparer.Ordinal);

        if (bansElement.ValueKind == JsonValueKind.Array)
        {
            foreach (JsonElement item in bansElement.EnumerateArray())
            {
                string? rawEntry;
                string reason = string.Empty;
                long? expires = null;

                if (item.ValueKind == JsonValueKind.String)
                {
                    rawEntry = item.GetString();
                }
                else if (item.ValueKind == JsonValueKind.Object)
                {
                    if (!item.TryGetProperty("entry", out JsonElement entryProp)
                        || entryProp.ValueKind != JsonValueKind.String)
                    {
                        throw new FormatException("Banlist object must contain a string 'entry' field.");
                    }

                    rawEntry = entryProp.GetString();
                    if (item.TryGetProperty("reason", out JsonElement reasonProp))
                    {
                        if (reasonProp.ValueKind == JsonValueKind.String)
                        {
                            reason = SanitizeReason(reasonProp.GetString());
                        }
                        else if (reasonProp.ValueKind != JsonValueKind.Null)
                        {
                            throw new FormatException("Banlist 'reason' must be a string or null.");
                        }
                    }

                    if (item.TryGetProperty("expiresAtUnixSeconds", out JsonElement expProp)
                        && expProp.ValueKind != JsonValueKind.Null)
                    {
                        if (expProp.ValueKind != JsonValueKind.Number || !expProp.TryGetInt64(out long expVal))
                        {
                            throw new FormatException("Banlist 'expiresAtUnixSeconds' must be an integer or null.");
                        }

                        expires = expVal;
                    }
                }
                else
                {
                    throw new FormatException("Banlist items must be strings or objects.");
                }

                if (TryParseIpOrCidr(rawEntry, out IpCidrRule rule))
                {
                    ips[rule.Canonical] = new StoredBan
                    {
                        Entry = rule.Canonical,
                        IpRule = rule,
                        Reason = reason,
                        ExpiresAtUnixSeconds = expires,
                    };
                }
                else if (TryNormalizeCallsign(rawEntry, out string callsign))
                {
                    callsigns[callsign] = new StoredBan
                    {
                        Entry = callsign,
                        IpRule = null,
                        Reason = reason,
                        ExpiresAtUnixSeconds = expires,
                    };
                }
                else
                {
                    throw new FormatException($"Invalid banlist entry '{rawEntry}'.");
                }
            }
        }

        _banCallsigns.Clear();
        foreach ((string k, StoredBan v) in callsigns)
        {
            _banCallsigns[k] = v;
        }

        _banIps.Clear();
        foreach ((string k, StoredBan v) in ips)
        {
            _banIps[k] = v;
        }
    }

    public string SerializeBanlistJson(long? nowUnixSeconds = null)
    {
        using var stream = new MemoryStream();
        using (var writer = new Utf8JsonWriter(stream, new JsonWriterOptions { Indented = true }))
        {
            writer.WriteStartObject();
            writer.WriteStartArray("bans");
            foreach (BanEntry ban in GetBanEntries(nowUnixSeconds))
            {
                writer.WriteStartObject();
                writer.WriteString("entry", ban.Entry);
                writer.WriteString("reason", ban.Reason);
                if (ban.ExpiresAtUnixSeconds is { } exp)
                {
                    writer.WriteNumber("expiresAtUnixSeconds", exp);
                }
                else
                {
                    writer.WriteNull("expiresAtUnixSeconds");
                }

                writer.WriteEndObject();
            }

            writer.WriteEndArray();
            writer.WriteEndObject();
        }

        return Encoding.UTF8.GetString(stream.ToArray()) + "\n";
    }

    public void SaveBanlist(string? path = null, long? nowUnixSeconds = null)
    {
        string target = path ?? BanlistPath
            ?? throw new InvalidOperationException("No banlist path configured.");
        BanlistPath = target;
        WriteAtomicUtf8(target, SerializeBanlistJson(nowUnixSeconds));
    }

    private static void WriteAtomicUtf8(string path, string content)
    {
        string fullPath = Path.GetFullPath(path);
        string? directory = Path.GetDirectoryName(fullPath);
        if (!string.IsNullOrEmpty(directory))
        {
            Directory.CreateDirectory(directory);
        }

        string tmpPath = $"{fullPath}.tmp.{Guid.NewGuid():N}";
        try
        {
            using (var fs = new FileStream(tmpPath, FileMode.CreateNew, FileAccess.Write, FileShare.None))
            using (var writer = new StreamWriter(fs, new UTF8Encoding(encoderShouldEmitUTF8Identifier: false)))
            {
                writer.Write(content);
                writer.Flush();
                fs.Flush(flushToDisk: true);
            }

            File.Move(tmpPath, fullPath, overwrite: true);
        }
        finally
        {
            try
            {
                if (File.Exists(tmpPath))
                {
                    File.Delete(tmpPath);
                }
            }
            catch
            {
                // Best-effort temp cleanup only.
            }
        }
    }

    private static string SanitizeReason(string? reason)
    {
        if (string.IsNullOrWhiteSpace(reason))
        {
            return string.Empty;
        }

        string trimmed = reason.Trim();
        var sb = new StringBuilder(trimmed.Length);
        foreach (char ch in trimmed)
        {
            if (!char.IsControl(ch))
            {
                sb.Append(ch);
            }
        }

        string cleaned = sb.ToString().Trim();
        return cleaned.Length > 200 ? cleaned[..200] : cleaned;
    }

    private static bool TryParseIpOrCidr(string? raw, out IpCidrRule rule)
    {
        rule = default;
        if (string.IsNullOrWhiteSpace(raw))
        {
            return false;
        }

        string trimmed = raw.Trim();
        int slash = trimmed.IndexOf('/');
        if (slash >= 0)
        {
            if (trimmed.IndexOf('/', slash + 1) >= 0)
            {
                return false;
            }

            string addrPart = trimmed[..slash];
            string prefixPart = trimmed[(slash + 1)..];
            if (!IsStrictIpLiteral(addrPart)
                || !IPAddress.TryParse(addrPart, out IPAddress? parsed))
            {
                return false;
            }

            IPAddress normalized = NormalizeIp(parsed);
            int maxBits = normalized.AddressFamily == AddressFamily.InterNetwork ? 32 : 128;
            if (!int.TryParse(prefixPart, NumberStyles.None, CultureInfo.InvariantCulture, out int prefix)
                || prefix < 0 || prefix > maxBits)
            {
                return false;
            }

            byte[] bytes = normalized.GetAddressBytes();
            MaskInPlace(bytes, prefix);
            var networkAddr = new IPAddress(bytes);
            string canonical = string.Create(
                CultureInfo.InvariantCulture, $"{networkAddr}/{prefix}");
            rule = new IpCidrRule(bytes, prefix, normalized.AddressFamily, canonical);
            return true;
        }

        if (!IsStrictIpLiteral(trimmed) || !IPAddress.TryParse(trimmed, out IPAddress? single))
        {
            return false;
        }

        IPAddress normSingle = NormalizeIp(single);
        byte[] singleBytes = normSingle.GetAddressBytes();
        int singlePrefix = normSingle.AddressFamily == AddressFamily.InterNetwork ? 32 : 128;
        rule = new IpCidrRule(singleBytes, singlePrefix, normSingle.AddressFamily, normSingle.ToString());
        return true;
    }

    private static bool IsStrictIpLiteral(string s)
    {
        if (string.IsNullOrEmpty(s))
        {
            return false;
        }

        if (s.Contains(':', StringComparison.Ordinal))
        {
            return true;
        }

        // Reject bare integers or partial dotted forms (e.g. "1" or "10.0") that
        // IPAddress.TryParse would otherwise interpret as an IPv4 address.
        int dots = 0;
        int segmentStart = 0;
        for (int i = 0; i <= s.Length; i++)
        {
            if (i == s.Length || s[i] == '.')
            {
                int len = i - segmentStart;
                if (len is < 1 or > 3)
                {
                    return false;
                }

                if (!byte.TryParse(
                        s.AsSpan(segmentStart, len),
                        NumberStyles.None,
                        CultureInfo.InvariantCulture,
                        out _))
                {
                    return false;
                }

                if (i < s.Length)
                {
                    dots++;
                    segmentStart = i + 1;
                }
            }
            else if (s[i] is < '0' or > '9')
            {
                return false;
            }
        }

        return dots == 3;
    }

    private static IPAddress NormalizeIp(IPAddress address) =>
        address.IsIPv4MappedToIPv6 ? address.MapToIPv4() : address;

    private static void MaskInPlace(byte[] bytes, int prefixLength)
    {
        int fullBytes = prefixLength / 8;
        int remBits = prefixLength % 8;
        if (fullBytes < bytes.Length && remBits > 0)
        {
            byte mask = (byte)(0xFF << (8 - remBits));
            bytes[fullBytes] &= mask;
            fullBytes++;
        }

        for (int i = fullBytes; i < bytes.Length; i++)
        {
            bytes[i] = 0;
        }
    }
}

/// <summary>
/// Deterministic server operator command parser and dispatcher. Engine-free so all
/// commands can be unit-tested directly without Godot.
/// </summary>
public static class ServerAdminCommands
{
    public const int MaxCommandLength = 4096;

    public const string HelpText =
        "Commands: status | kick <peerId|name> [reason] | ban <peerId|name|ip> [reason] | " +
        "unban <name|ip> | banlist | whitelist <on|off|add <name|ip>|remove <name|ip>|list> | " +
        "say <message> | help";

    public static AdminCommandResult Execute(
        string? commandLine, IServerAdminHost host, long? nowUnixSeconds = null)
    {
        ArgumentNullException.ThrowIfNull(host);
        if (string.IsNullOrWhiteSpace(commandLine))
        {
            return new AdminCommandResult(false, "Empty command. Type 'help' for commands.");
        }

        if (commandLine.Length > MaxCommandLength)
        {
            return new AdminCommandResult(false, "Command exceeds maximum length.");
        }

        if (!TryTokenize(commandLine, out List<string> tokens, out string parseError))
        {
            return new AdminCommandResult(false, parseError);
        }

        if (tokens.Count == 0)
        {
            return new AdminCommandResult(false, "Empty command. Type 'help' for commands.");
        }

        string cmd = tokens[0].ToLowerInvariant();
        return cmd switch
        {
            "help" or "?" => new AdminCommandResult(true, HelpText),
            "status" => ExecuteStatus(host, nowUnixSeconds),
            "kick" => ExecuteKick(tokens, host),
            "ban" => ExecuteBan(tokens, host, nowUnixSeconds),
            "unban" => ExecuteUnban(tokens, host, nowUnixSeconds),
            "banlist" => ExecuteBanlist(host, nowUnixSeconds),
            "whitelist" => ExecuteWhitelist(tokens, host),
            "say" => ExecuteSay(tokens, host),
            _ => new AdminCommandResult(false, $"Unknown command '{tokens[0]}'. {HelpText}"),
        };
    }

    private static AdminCommandResult ExecuteStatus(IServerAdminHost host, long? nowUnixSeconds)
    {
        IReadOnlyList<ConnectedPeerInfo> peers = host.GetConnectedPeers();
        IReadOnlyList<BanEntry> bans = host.AccessControl.GetBanEntries(nowUnixSeconds);
        var sb = new StringBuilder();
        sb.Append(string.Create(
            CultureInfo.InvariantCulture,
            $"players={peers.Count}/{host.MaxPlayers} tick={host.ServerTick} " +
            $"whitelist={(host.AccessControl.WhitelistEnabled ? "on" : "off")} " +
            $"whitelistEntries={host.AccessControl.WhitelistCount} bans={bans.Count}"));

        var sortedPeers = new List<ConnectedPeerInfo>(peers);
        sortedPeers.Sort((a, b) => a.PeerId.CompareTo(b.PeerId));
        foreach (ConnectedPeerInfo peer in sortedPeers)
        {
            sb.Append('\n');
            string callsign = string.IsNullOrEmpty(peer.Callsign) ? "-" : peer.Callsign;
            string ip = string.IsNullOrEmpty(peer.RemoteIp) ? "-" : peer.RemoteIp;
            sb.Append(string.Create(
                CultureInfo.InvariantCulture,
                $"  peer={peer.PeerId} player={peer.PlayerId} callsign={callsign} " +
                $"ip={ip} aircraft={peer.AircraftId}"));
        }

        return new AdminCommandResult(true, sb.ToString());
    }

    private static AdminCommandResult ExecuteKick(List<string> tokens, IServerAdminHost host)
    {
        if (tokens.Count < 2)
        {
            return new AdminCommandResult(false, "Usage: kick <peerId|name> [reason]");
        }

        string target = tokens[1];
        string reason = tokens.Count > 2
            ? string.Join(' ', tokens.GetRange(2, tokens.Count - 2))
            : "Kicked by administrator";

        if (!TryResolveConnectedPeer(target, host.GetConnectedPeers(), out ConnectedPeerInfo matched, out string err))
        {
            return new AdminCommandResult(false, err);
        }

        if (!host.KickPeer(matched.PeerId, reason))
        {
            return new AdminCommandResult(false, $"Failed to kick peer {matched.PeerId}.");
        }

        string label = string.IsNullOrEmpty(matched.Callsign)
            ? $"peer {matched.PeerId}"
            : $"{matched.Callsign} (peer {matched.PeerId})";
        return new AdminCommandResult(true, $"Kicked {label}: {reason}");
    }

    private static AdminCommandResult ExecuteBan(
        List<string> tokens, IServerAdminHost host, long? nowUnixSeconds)
    {
        if (tokens.Count < 2)
        {
            return new AdminCommandResult(false, "Usage: ban <peerId|name|ip> [reason]");
        }

        string target = tokens[1];
        string reason = tokens.Count > 2
            ? string.Join(' ', tokens.GetRange(2, tokens.Count - 2))
            : "Banned by administrator";

        IReadOnlyList<ConnectedPeerInfo> peers = host.GetConnectedPeers();
        NetAccessControl ac = host.AccessControl;

        if (NetAccessControl.IsValidIpOrCidr(target))
        {
            if (!ac.AddBan(target, reason))
            {
                return new AdminCommandResult(false, $"Invalid IP/CIDR '{target}'.");
            }

            TrySaveBanlist(ac, nowUnixSeconds);
            int kickedCount = 0;
            foreach (ConnectedPeerInfo peer in peers)
            {
                if (ac.IsIpMatchedByRule(peer.RemoteIp, target) && host.KickPeer(peer.PeerId, reason))
                {
                    kickedCount++;
                }
            }

            return new AdminCommandResult(
                true,
                string.Create(CultureInfo.InvariantCulture,
                    $"Banned {target} ({reason}); kicked={kickedCount}"),
                ModifiedAccessControl: true);
        }

        if (long.TryParse(target, NumberStyles.Integer, CultureInfo.InvariantCulture, out long peerId))
        {
            bool foundPeer = false;
            ConnectedPeerInfo peerMatch = default;
            foreach (ConnectedPeerInfo peer in peers)
            {
                if (peer.PeerId == peerId)
                {
                    peerMatch = peer;
                    foundPeer = true;
                    break;
                }
            }

            if (foundPeer)
            {
                string banKey = !string.IsNullOrEmpty(peerMatch.Callsign)
                    ? peerMatch.Callsign
                    : peerMatch.RemoteIp;
                if (!ac.AddBan(banKey, reason))
                {
                    return new AdminCommandResult(
                        false, $"Peer {peerId} has no bannable callsign or IP.");
                }

                TrySaveBanlist(ac, nowUnixSeconds);
                host.KickPeer(peerMatch.PeerId, reason);
                return new AdminCommandResult(
                    true,
                    string.Create(CultureInfo.InvariantCulture,
                        $"Banned {banKey} (peer {peerMatch.PeerId}): {reason}"),
                    ModifiedAccessControl: true);
            }
        }

        if (!ac.AddBan(target, reason))
        {
            return new AdminCommandResult(false, $"Invalid ban target '{target}'.");
        }

        TrySaveBanlist(ac, nowUnixSeconds);
        int kickedByCallsign = 0;
        foreach (ConnectedPeerInfo peer in peers)
        {
            if (string.Equals(peer.Callsign, target.Trim(), StringComparison.OrdinalIgnoreCase)
                && host.KickPeer(peer.PeerId, reason))
            {
                kickedByCallsign++;
            }
        }

        return new AdminCommandResult(
            true,
            string.Create(CultureInfo.InvariantCulture,
                $"Banned {target.Trim()} ({reason}); kicked={kickedByCallsign}"),
            ModifiedAccessControl: true);
    }

    private static AdminCommandResult ExecuteUnban(
        List<string> tokens, IServerAdminHost host, long? nowUnixSeconds)
    {
        if (tokens.Count != 2)
        {
            return new AdminCommandResult(false, "Usage: unban <name|ip>");
        }

        string target = tokens[1];
        if (!host.AccessControl.RemoveBan(target))
        {
            return new AdminCommandResult(false, $"No ban entry matching '{target}'.");
        }

        TrySaveBanlist(host.AccessControl, nowUnixSeconds);
        return new AdminCommandResult(true, $"Unbanned '{target.Trim()}'.", ModifiedAccessControl: true);
    }

    private static AdminCommandResult ExecuteBanlist(IServerAdminHost host, long? nowUnixSeconds)
    {
        IReadOnlyList<BanEntry> bans = host.AccessControl.GetBanEntries(nowUnixSeconds);
        if (bans.Count == 0)
        {
            return new AdminCommandResult(true, "Banlist is empty.");
        }

        var sb = new StringBuilder();
        sb.Append(string.Create(CultureInfo.InvariantCulture, $"Banlist ({bans.Count}):"));
        foreach (BanEntry ban in bans)
        {
            sb.Append('\n');
            string reason = string.IsNullOrEmpty(ban.Reason) ? "-" : ban.Reason;
            string expiry = ban.ExpiresAtUnixSeconds is { } exp
                ? string.Create(CultureInfo.InvariantCulture, $" expires={exp}")
                : string.Empty;
            sb.Append($"  {ban.Entry} ({reason}){expiry}");
        }

        return new AdminCommandResult(true, sb.ToString());
    }

    private static AdminCommandResult ExecuteWhitelist(List<string> tokens, IServerAdminHost host)
    {
        if (tokens.Count < 2)
        {
            return new AdminCommandResult(
                false, "Usage: whitelist <on|off|add <name|ip>|remove <name|ip>|list>");
        }

        string sub = tokens[1].ToLowerInvariant();
        NetAccessControl ac = host.AccessControl;

        switch (sub)
        {
            case "on":
                if (tokens.Count != 2)
                {
                    return new AdminCommandResult(false, "Usage: whitelist on");
                }

                ac.WhitelistEnabled = true;
                TrySaveWhitelist(ac);
                return new AdminCommandResult(
                    true,
                    string.Create(CultureInfo.InvariantCulture,
                        $"Whitelist enabled ({ac.WhitelistCount} entries)."),
                    ModifiedAccessControl: true);

            case "off":
                if (tokens.Count != 2)
                {
                    return new AdminCommandResult(false, "Usage: whitelist off");
                }

                ac.WhitelistEnabled = false;
                TrySaveWhitelist(ac);
                return new AdminCommandResult(true, "Whitelist disabled.", ModifiedAccessControl: true);

            case "add":
                if (tokens.Count != 3)
                {
                    return new AdminCommandResult(false, "Usage: whitelist add <name|ip>");
                }

                string addTarget = tokens[2];
                if (!NetAccessControl.IsValidIpOrCidr(addTarget)
                    && !NetAccessControl.TryNormalizeCallsign(addTarget, out _))
                {
                    return new AdminCommandResult(false, $"Invalid whitelist entry '{addTarget}'.");
                }

                bool added = ac.AddWhitelist(addTarget);
                if (added)
                {
                    TrySaveWhitelist(ac);
                }

                return new AdminCommandResult(
                    true,
                    added
                        ? $"Added '{addTarget.Trim()}' to whitelist."
                        : $"'{addTarget.Trim()}' is already on the whitelist.",
                    ModifiedAccessControl: added);

            case "remove":
                if (tokens.Count != 3)
                {
                    return new AdminCommandResult(false, "Usage: whitelist remove <name|ip>");
                }

                string removeTarget = tokens[2];
                if (!ac.RemoveWhitelist(removeTarget))
                {
                    return new AdminCommandResult(
                        false, $"No whitelist entry matching '{removeTarget}'.");
                }

                TrySaveWhitelist(ac);
                return new AdminCommandResult(
                    true,
                    $"Removed '{removeTarget.Trim()}' from whitelist.",
                    ModifiedAccessControl: true);

            case "list":
                if (tokens.Count != 2)
                {
                    return new AdminCommandResult(false, "Usage: whitelist list");
                }

                IReadOnlyList<string> entries = ac.GetWhitelistEntries();
                var sb = new StringBuilder();
                sb.Append(string.Create(
                    CultureInfo.InvariantCulture,
                    $"Whitelist {(ac.WhitelistEnabled ? "on" : "off")} ({entries.Count}):"));
                foreach (string entry in entries)
                {
                    sb.Append('\n').Append("  ").Append(entry);
                }

                return new AdminCommandResult(true, sb.ToString());

            default:
                return new AdminCommandResult(
                    false,
                    $"Unknown whitelist subcommand '{tokens[1]}'. Usage: whitelist <on|off|add|remove|list>");
        }
    }

    private static AdminCommandResult ExecuteSay(List<string> tokens, IServerAdminHost host)
    {
        if (tokens.Count < 2)
        {
            return new AdminCommandResult(false, "Usage: say <message>");
        }

        string message = string.Join(' ', tokens.GetRange(1, tokens.Count - 1)).Trim();
        if (string.IsNullOrEmpty(message))
        {
            return new AdminCommandResult(false, "Usage: say <message>");
        }

        host.BroadcastNotice(message);
        return new AdminCommandResult(true, $"Broadcast: {message}");
    }

    private static bool TryResolveConnectedPeer(
        string target,
        IReadOnlyList<ConnectedPeerInfo> peers,
        out ConnectedPeerInfo matched,
        out string error)
    {
        matched = default;
        error = string.Empty;

        if (long.TryParse(target, NumberStyles.Integer, CultureInfo.InvariantCulture, out long peerId))
        {
            foreach (ConnectedPeerInfo peer in peers)
            {
                if (peer.PeerId == peerId)
                {
                    matched = peer;
                    return true;
                }
            }
        }

        string normalized = target.Trim();
        var matches = new List<ConnectedPeerInfo>();
        foreach (ConnectedPeerInfo peer in peers)
        {
            if (string.Equals(peer.Callsign, normalized, StringComparison.OrdinalIgnoreCase))
            {
                matches.Add(peer);
            }
        }

        if (matches.Count == 1)
        {
            matched = matches[0];
            return true;
        }

        if (matches.Count > 1)
        {
            error = $"Multiple peers match '{normalized}' (use peerId).";
            return false;
        }

        error = $"No connected peer matching '{target}'.";
        return false;
    }

    private static void TrySaveWhitelist(NetAccessControl ac)
    {
        if (!string.IsNullOrEmpty(ac.WhitelistPath))
        {
            ac.SaveWhitelist();
        }
    }

    private static void TrySaveBanlist(NetAccessControl ac, long? nowUnixSeconds)
    {
        if (!string.IsNullOrEmpty(ac.BanlistPath))
        {
            ac.SaveBanlist(nowUnixSeconds: nowUnixSeconds);
        }
    }

    private static bool TryTokenize(
        string input, out List<string> tokens, out string error)
    {
        tokens = new List<string>();
        error = string.Empty;
        var current = new StringBuilder();
        bool inToken = false;
        char quote = '\0';

        for (int i = 0; i < input.Length; i++)
        {
            char ch = input[i];
            if (quote != '\0')
            {
                if (ch == '\\' && i + 1 < input.Length && (input[i + 1] == quote || input[i + 1] == '\\'))
                {
                    current.Append(input[++i]);
                }
                else if (ch == quote)
                {
                    quote = '\0';
                }
                else
                {
                    current.Append(ch);
                }

                continue;
            }

            if (char.IsWhiteSpace(ch))
            {
                if (inToken)
                {
                    tokens.Add(current.ToString());
                    current.Clear();
                    inToken = false;
                }

                continue;
            }

            inToken = true;
            if (ch is '"' or '\'')
            {
                quote = ch;
            }
            else
            {
                current.Append(ch);
            }
        }

        if (quote != '\0')
        {
            error = "Malformed command: unclosed quote.";
            return false;
        }

        if (inToken)
        {
            tokens.Add(current.ToString());
        }

        return true;
    }
}
