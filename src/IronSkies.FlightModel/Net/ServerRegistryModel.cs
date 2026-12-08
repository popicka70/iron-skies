using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Net;
using System.Net.Sockets;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;

namespace IronSkies.FlightModel.Net;

public enum ServerSource
{
    Lan = 0,
    Internet = 1,
}

public enum ServerSourceFilter
{
    All = 0,
    Lan = 1,
    Internet = 2,
}

public enum ServerSortMode
{
    PlayersDesc = 0,
    NameAsc = 1,
    LastSeenDesc = 2,
}

public enum RegistryErrorCode
{
    None = 0,
    Unauthorized = 1,
    Forbidden = 2,
    ValidationFailed = 3,
    CapacityReached = 4,
    MalformedJson = 5,
}

public sealed record ServerHeartbeatRequest
{
    public string Name { get; init; } = "";
    public int Port { get; init; }
    public string? Host { get; init; }
    public string Theatre { get; init; } = "normandy-1944";
    public string WeatherPreset { get; init; } = "calm";
    public int Players { get; init; }
    public int MaxPlayers { get; init; } = 64;
    public bool HasPassword { get; init; }
    public bool Whitelist { get; init; }
    public string Version { get; init; } = ServerRegistryModel.CurrentServerVersion;
    public string? Secret { get; init; }
}

public sealed record ServerRegistryEntry
{
    public required string Name { get; init; }
    public required string Host { get; init; }
    public required int Port { get; init; }
    public required string Theatre { get; init; }
    public required string WeatherPreset { get; init; }
    public required int Players { get; init; }
    public required int MaxPlayers { get; init; }
    public required bool HasPassword { get; init; }
    public required bool Whitelist { get; init; }
    public required string Version { get; init; }
    public required long LastSeenUtcMs { get; init; }
}

public sealed record ServerHeartbeatResponse(
    bool Ok,
    string Host,
    int Port,
    long TtlMs,
    long LastSeenUtcMs);

public sealed record ServerDeleteResponse(bool Ok, bool Removed);

public sealed record ServerListResponse(
    int ProtocolVersion,
    long ServerTimeUtcMs,
    long TtlMs,
    IReadOnlyList<ServerRegistryEntry> Servers);

public sealed class ServerRegistryQuery
{
    public string? SearchText { get; init; }
    public string? HostFilter { get; init; }
    public int? Port { get; init; }
    public string? Theatre { get; init; }
    public string? Version { get; init; }
    public bool? HasPassword { get; init; }
    public bool? Whitelist { get; init; }
    public bool HideFull { get; init; }
    public bool HideEmpty { get; init; }
    public ServerSortMode SortMode { get; init; } = ServerSortMode.PlayersDesc;
}

/// <summary>
/// Engine-free, deterministic Internet server registry protocol schema, validation,
/// query filtering/sorting, browser entry formatting, and JSON serialization.
/// </summary>
public static class ServerRegistryModel
{
    public const int ProtocolVersion = 1;
    public const string CurrentServerVersion = "1";
    public const int MaxRegisteredServers = 512;
    public const long DefaultTtlMs = 90_000L;
    public const int DefaultHeartbeatIntervalSeconds = 30;
    public const int MinHeartbeatIntervalSeconds = 5;
    public const int MaxHeartbeatIntervalSeconds = 300;

    public const int MaxNameLength = 48;
    public const int MaxHostLength = 253;
    public const int MaxTheatreLength = 32;
    public const int MaxWeatherPresetLength = 32;
    public const int MaxVersionLength = 32;
    public const int MaxSecretLength = 128;
    public const int MaxPlayersLimit = 255;

    public const string ApiHeartbeatPath = "/api/v1/servers/heartbeat";
    public const string ApiServersPath = "/api/v1/servers";

    public static int ClampHeartbeatIntervalSeconds(int seconds)
    {
        if (seconds < MinHeartbeatIntervalSeconds)
        {
            return MinHeartbeatIntervalSeconds;
        }

        if (seconds > MaxHeartbeatIntervalSeconds)
        {
            return MaxHeartbeatIntervalSeconds;
        }

        return seconds;
    }

    public static string SanitizeField(string? value, int maxLength, string fallback)
    {
        if (string.IsNullOrWhiteSpace(value))
        {
            return fallback;
        }

        var sb = new StringBuilder(value.Length);
        foreach (char c in value.Trim())
        {
            if (c >= 0x20 && c != 0x7F)
            {
                sb.Append(c);
                if (sb.Length >= maxLength)
                {
                    break;
                }
            }
        }

        string cleaned = sb.ToString().Trim();
        return cleaned.Length == 0 ? fallback : cleaned;
    }

    public static string SanitizeIdentifier(string? value, int maxLength, string fallback)
    {
        if (string.IsNullOrWhiteSpace(value))
        {
            return fallback;
        }

        var sb = new StringBuilder(value.Length);
        foreach (char c in value.Trim())
        {
            if (IsIdentifierChar(c))
            {
                sb.Append(c);
                if (sb.Length >= maxLength)
                {
                    break;
                }
            }
        }

        return sb.Length == 0 ? fallback : sb.ToString();
    }

    public static string NormalizeHost(string? rawHost)
    {
        if (string.IsNullOrWhiteSpace(rawHost))
        {
            return "";
        }

        string trimmed = rawHost.Trim();
        if (trimmed.StartsWith('[') && trimmed.EndsWith(']') && trimmed.Length > 2)
        {
            trimmed = trimmed[1..^1];
        }

        if (IPAddress.TryParse(trimmed, out IPAddress? ip))
        {
            if (ip.IsIPv4MappedToIPv6)
            {
                ip = ip.MapToIPv4();
            }

            return ip.ToString();
        }

        return trimmed.ToLowerInvariant();
    }

    public static bool IsValidHost(string? host)
    {
        if (string.IsNullOrWhiteSpace(host) || host.Length > MaxHostLength)
        {
            return false;
        }

        for (int i = 0; i < host.Length; i++)
        {
            char c = host[i];
            if (c <= 0x20 || c >= 0x7F || c is '/' or '\\' or '?' or '#' or '@')
            {
                return false;
            }
        }

        if (IPAddress.TryParse(host, out IPAddress? ip))
        {
            if (ip.IsIPv4MappedToIPv6)
            {
                ip = ip.MapToIPv4();
            }

            if (ip.Equals(IPAddress.Any) || ip.Equals(IPAddress.IPv6Any)
                || ip.Equals(IPAddress.None) || ip.Equals(IPAddress.IPv6None))
            {
                return false;
            }

            return ip.AddressFamily is AddressFamily.InterNetwork or AddressFamily.InterNetworkV6;
        }

        if (host.IndexOf(':') >= 0)
        {
            return false;
        }

        if (host.StartsWith('.') || host.EndsWith('.'))
        {
            return false;
        }

        string[] labels = host.Split('.');
        for (int i = 0; i < labels.Length; i++)
        {
            string label = labels[i];
            if (label.Length == 0 || label.Length > 63)
            {
                return false;
            }

            if (label[0] == '-' || label[^1] == '-')
            {
                return false;
            }

            for (int j = 0; j < label.Length; j++)
            {
                char ch = label[j];
                bool valid = (ch >= 'a' && ch <= 'z')
                    || (ch >= 'A' && ch <= 'Z')
                    || (ch >= '0' && ch <= '9')
                    || ch == '-';
                if (!valid)
                {
                    return false;
                }
            }
        }

        return true;
    }

    public static bool TryValidateAndNormalizeHeartbeat(
        ServerHeartbeatRequest request,
        string? peerIp,
        long nowUtcMs,
        out ServerRegistryEntry? entry,
        out string errorMessage)
    {
        entry = null;
        if (request is null)
        {
            errorMessage = "Request body is required.";
            return false;
        }

        string rawHost = !string.IsNullOrWhiteSpace(request.Host)
            ? request.Host
            : (peerIp ?? "");
        string host = NormalizeHost(rawHost);
        if (!IsValidHost(host))
        {
            errorMessage = "Invalid or missing server host.";
            return false;
        }

        if (request.Port is < 1 or > 65535)
        {
            errorMessage = "Port must be between 1 and 65535.";
            return false;
        }

        string name = (request.Name ?? "").Trim();
        if (name.Length == 0 || name.Length > MaxNameLength || HasControlChars(name))
        {
            errorMessage = $"Server name must be 1..{MaxNameLength} printable characters.";
            return false;
        }

        string theatre = (request.Theatre ?? "").Trim();
        if (theatre.Length == 0 || theatre.Length > MaxTheatreLength || !AreAllIdentifierChars(theatre))
        {
            errorMessage = $"Theatre must be 1..{MaxTheatreLength} identifier characters.";
            return false;
        }

        string weather = (request.WeatherPreset ?? "").Trim();
        if (weather.Length == 0 || weather.Length > MaxWeatherPresetLength || !AreAllIdentifierChars(weather))
        {
            errorMessage = $"Weather preset must be 1..{MaxWeatherPresetLength} identifier characters.";
            return false;
        }

        string version = (request.Version ?? "").Trim();
        if (version.Length == 0 || version.Length > MaxVersionLength || !AreAllPrintableNoSpaceAscii(version))
        {
            errorMessage = $"Server version must be 1..{MaxVersionLength} non-whitespace ASCII characters.";
            return false;
        }

        if (request.MaxPlayers is < 1 or > MaxPlayersLimit)
        {
            errorMessage = $"maxPlayers must be between 1 and {MaxPlayersLimit}.";
            return false;
        }

        if (request.Players < 0 || request.Players > request.MaxPlayers)
        {
            errorMessage = "players must be between 0 and maxPlayers.";
            return false;
        }

        if (request.Secret is not null
            && (request.Secret.Length > MaxSecretLength || HasControlChars(request.Secret)))
        {
            errorMessage = $"Secret must be at most {MaxSecretLength} printable characters.";
            return false;
        }

        entry = new ServerRegistryEntry
        {
            Name = name,
            Host = host,
            Port = request.Port,
            Theatre = theatre,
            WeatherPreset = weather,
            Players = request.Players,
            MaxPlayers = request.MaxPlayers,
            HasPassword = request.HasPassword,
            Whitelist = request.Whitelist,
            Version = version,
            LastSeenUtcMs = nowUtcMs,
        };
        errorMessage = "";
        return true;
    }

    public static bool MatchesQuery(ServerRegistryEntry entry, ServerRegistryQuery? query)
    {
        if (query is null)
        {
            return true;
        }

        if (!string.IsNullOrWhiteSpace(query.SearchText))
        {
            string q = query.SearchText.Trim();
            bool match = entry.Name.Contains(q, StringComparison.OrdinalIgnoreCase)
                || entry.Host.Contains(q, StringComparison.OrdinalIgnoreCase)
                || entry.Theatre.Contains(q, StringComparison.OrdinalIgnoreCase);
            if (!match)
            {
                return false;
            }
        }

        if (!string.IsNullOrWhiteSpace(query.HostFilter))
        {
            string hf = query.HostFilter.Trim();
            if (!entry.Host.Contains(hf, StringComparison.OrdinalIgnoreCase))
            {
                return false;
            }
        }

        if (query.Port is { } port && entry.Port != port)
        {
            return false;
        }

        if (!string.IsNullOrWhiteSpace(query.Theatre)
            && !string.Equals(entry.Theatre, query.Theatre.Trim(), StringComparison.OrdinalIgnoreCase))
        {
            return false;
        }

        if (!string.IsNullOrWhiteSpace(query.Version)
            && !string.Equals(entry.Version, query.Version.Trim(), StringComparison.Ordinal))
        {
            return false;
        }

        if (query.HasPassword is { } pw && entry.HasPassword != pw)
        {
            return false;
        }

        if (query.Whitelist is { } wl && entry.Whitelist != wl)
        {
            return false;
        }

        if (query.HideFull && entry.Players >= entry.MaxPlayers)
        {
            return false;
        }

        if (query.HideEmpty && entry.Players <= 0)
        {
            return false;
        }

        return true;
    }

    public static List<ServerRegistryEntry> FilterAndSort(
        IEnumerable<ServerRegistryEntry> entries,
        ServerRegistryQuery? query = null)
    {
        var list = new List<ServerRegistryEntry>();
        foreach (ServerRegistryEntry entry in entries)
        {
            if (MatchesQuery(entry, query))
            {
                list.Add(entry);
            }
        }

        ServerSortMode sortMode = query?.SortMode ?? ServerSortMode.PlayersDesc;
        list.Sort((a, b) => CompareEntries(a, b, sortMode));
        return list;
    }

    public static int CompareEntries(
        ServerRegistryEntry a,
        ServerRegistryEntry b,
        ServerSortMode sortMode = ServerSortMode.PlayersDesc)
    {
        int cmp = sortMode switch
        {
            ServerSortMode.NameAsc => string.Compare(a.Name, b.Name, StringComparison.OrdinalIgnoreCase),
            ServerSortMode.LastSeenDesc => b.LastSeenUtcMs.CompareTo(a.LastSeenUtcMs),
            _ => b.Players.CompareTo(a.Players),
        };
        if (cmp != 0)
        {
            return cmp;
        }

        cmp = string.Compare(a.Name, b.Name, StringComparison.OrdinalIgnoreCase);
        if (cmp != 0)
        {
            return cmp;
        }

        cmp = string.Compare(a.Name, b.Name, StringComparison.Ordinal);
        if (cmp != 0)
        {
            return cmp;
        }

        cmp = string.Compare(a.Host, b.Host, StringComparison.OrdinalIgnoreCase);
        if (cmp != 0)
        {
            return cmp;
        }

        cmp = string.Compare(a.Host, b.Host, StringComparison.Ordinal);
        if (cmp != 0)
        {
            return cmp;
        }

        return a.Port.CompareTo(b.Port);
    }

    public static string FormatBrowserEntry(
        ServerSource source,
        string name,
        string host,
        int port,
        int players,
        int maxPlayers,
        bool hasPassword,
        bool whitelist,
        string? theatre = null)
    {
        var sb = new StringBuilder(96);
        sb.Append(source == ServerSource.Lan ? "[LAN] " : "[INET] ");
        if (hasPassword)
        {
            sb.Append("[PW] ");
        }

        if (whitelist)
        {
            sb.Append("[WL] ");
        }

        sb.Append(string.IsNullOrWhiteSpace(name) ? "Iron Skies Server" : name.Trim());
        sb.Append("   ");
        sb.Append(players.ToString(CultureInfo.InvariantCulture));
        sb.Append('/');
        sb.Append(maxPlayers.ToString(CultureInfo.InvariantCulture));

        if (!string.IsNullOrWhiteSpace(theatre))
        {
            sb.Append("   ");
            sb.Append(theatre.Trim());
        }

        sb.Append("   ");
        if (host.IndexOf(':') >= 0 && !host.StartsWith('['))
        {
            sb.Append('[').Append(host).Append(']');
        }
        else
        {
            sb.Append(host);
        }

        sb.Append(':');
        sb.Append(port.ToString(CultureInfo.InvariantCulture));
        return sb.ToString();
    }

    public static string BuildQueryString(ServerRegistryQuery? query)
    {
        if (query is null)
        {
            return "";
        }

        var parts = new List<string>();
        if (!string.IsNullOrWhiteSpace(query.SearchText))
        {
            parts.Add("q=" + Uri.EscapeDataString(query.SearchText.Trim()));
        }

        if (!string.IsNullOrWhiteSpace(query.HostFilter))
        {
            parts.Add("host=" + Uri.EscapeDataString(query.HostFilter.Trim()));
        }

        if (query.Port is { } port)
        {
            parts.Add("port=" + port.ToString(CultureInfo.InvariantCulture));
        }

        if (!string.IsNullOrWhiteSpace(query.Theatre))
        {
            parts.Add("theatre=" + Uri.EscapeDataString(query.Theatre.Trim()));
        }

        if (!string.IsNullOrWhiteSpace(query.Version))
        {
            parts.Add("version=" + Uri.EscapeDataString(query.Version.Trim()));
        }

        if (query.HasPassword is { } pw)
        {
            parts.Add("hasPassword=" + (pw ? "true" : "false"));
        }

        if (query.Whitelist is { } wl)
        {
            parts.Add("whitelist=" + (wl ? "true" : "false"));
        }

        if (query.HideFull)
        {
            parts.Add("hideFull=true");
        }

        if (query.HideEmpty)
        {
            parts.Add("hideEmpty=true");
        }

        if (query.SortMode != ServerSortMode.PlayersDesc)
        {
            parts.Add("sort=" + query.SortMode switch
            {
                ServerSortMode.NameAsc => "name",
                ServerSortMode.LastSeenDesc => "recent",
                _ => "players",
            });
        }

        return parts.Count == 0 ? "" : "?" + string.Join("&", parts);
    }

    public static string SerializeHeartbeatRequest(ServerHeartbeatRequest request)
    {
        using var stream = new MemoryStream();
        using (var writer = new Utf8JsonWriter(stream))
        {
            writer.WriteStartObject();
            writer.WriteString("name", request.Name);
            writer.WriteNumber("port", request.Port);
            if (!string.IsNullOrWhiteSpace(request.Host))
            {
                writer.WriteString("host", request.Host);
            }

            writer.WriteString("theatre", request.Theatre);
            writer.WriteString("weatherPreset", request.WeatherPreset);
            writer.WriteNumber("players", request.Players);
            writer.WriteNumber("maxPlayers", request.MaxPlayers);
            writer.WriteBoolean("hasPassword", request.HasPassword);
            writer.WriteBoolean("whitelist", request.Whitelist);
            writer.WriteString("version", request.Version);
            if (!string.IsNullOrEmpty(request.Secret))
            {
                writer.WriteString("secret", request.Secret);
            }

            writer.WriteEndObject();
        }

        return Encoding.UTF8.GetString(stream.ToArray());
    }

    public static bool TryParseHeartbeatRequest(
        string json,
        out ServerHeartbeatRequest? request,
        out string error)
    {
        request = null;
        if (string.IsNullOrWhiteSpace(json))
        {
            error = "Empty JSON body.";
            return false;
        }

        try
        {
            using JsonDocument doc = JsonDocument.Parse(json);
            if (doc.RootElement.ValueKind != JsonValueKind.Object)
            {
                error = "Expected JSON object.";
                return false;
            }

            JsonElement root = doc.RootElement;
            if (!TryGetRequiredString(root, "name", out string name)
                || !TryGetRequiredInt(root, "port", out int port))
            {
                error = "Missing required 'name' or 'port' field.";
                return false;
            }

            request = new ServerHeartbeatRequest
            {
                Name = name,
                Port = port,
                Host = GetOptionalString(root, "host"),
                Theatre = GetOptionalString(root, "theatre") ?? "normandy-1944",
                WeatherPreset = GetOptionalString(root, "weatherPreset") ?? "calm",
                Players = GetOptionalInt(root, "players", 0),
                MaxPlayers = GetOptionalInt(root, "maxPlayers", 64),
                HasPassword = GetOptionalBool(root, "hasPassword", false),
                Whitelist = GetOptionalBool(root, "whitelist", false),
                Version = GetOptionalString(root, "version") ?? CurrentServerVersion,
                Secret = GetOptionalString(root, "secret"),
            };
            error = "";
            return true;
        }
        catch (JsonException ex)
        {
            error = ex.Message;
            return false;
        }
    }

    public static string SerializeHeartbeatResponse(ServerHeartbeatResponse response)
    {
        using var stream = new MemoryStream();
        using (var writer = new Utf8JsonWriter(stream))
        {
            writer.WriteStartObject();
            writer.WriteBoolean("ok", response.Ok);
            writer.WriteString("host", response.Host);
            writer.WriteNumber("port", response.Port);
            writer.WriteNumber("ttlMs", response.TtlMs);
            writer.WriteNumber("lastSeenUtcMs", response.LastSeenUtcMs);
            writer.WriteEndObject();
        }

        return Encoding.UTF8.GetString(stream.ToArray());
    }

    public static bool TryParseHeartbeatResponse(string json, out ServerHeartbeatResponse? response)
    {
        response = null;
        if (string.IsNullOrWhiteSpace(json))
        {
            return false;
        }

        try
        {
            using JsonDocument doc = JsonDocument.Parse(json);
            JsonElement root = doc.RootElement;
            if (root.ValueKind != JsonValueKind.Object)
            {
                return false;
            }

            bool ok = GetOptionalBool(root, "ok", false);
            string host = GetOptionalString(root, "host") ?? "";
            int port = GetOptionalInt(root, "port", 0);
            long ttlMs = GetOptionalLong(root, "ttlMs", DefaultTtlMs);
            long lastSeen = GetOptionalLong(root, "lastSeenUtcMs", 0);
            if (!ok || string.IsNullOrEmpty(host) || port <= 0)
            {
                return false;
            }

            response = new ServerHeartbeatResponse(ok, host, port, ttlMs, lastSeen);
            return true;
        }
        catch (JsonException)
        {
            return false;
        }
    }

    public static string SerializeDeleteResponse(ServerDeleteResponse response)
    {
        using var stream = new MemoryStream();
        using (var writer = new Utf8JsonWriter(stream))
        {
            writer.WriteStartObject();
            writer.WriteBoolean("ok", response.Ok);
            writer.WriteBoolean("removed", response.Removed);
            writer.WriteEndObject();
        }

        return Encoding.UTF8.GetString(stream.ToArray());
    }

    public static string SerializeListResponse(ServerListResponse response)
    {
        using var stream = new MemoryStream();
        using (var writer = new Utf8JsonWriter(stream))
        {
            writer.WriteStartObject();
            writer.WriteNumber("protocolVersion", response.ProtocolVersion);
            writer.WriteNumber("serverTimeUtcMs", response.ServerTimeUtcMs);
            writer.WriteNumber("ttlMs", response.TtlMs);
            writer.WriteStartArray("servers");
            for (int i = 0; i < response.Servers.Count; i++)
            {
                ServerRegistryEntry s = response.Servers[i];
                writer.WriteStartObject();
                writer.WriteString("name", s.Name);
                writer.WriteString("host", s.Host);
                writer.WriteNumber("port", s.Port);
                writer.WriteString("theatre", s.Theatre);
                writer.WriteString("weatherPreset", s.WeatherPreset);
                writer.WriteNumber("players", s.Players);
                writer.WriteNumber("maxPlayers", s.MaxPlayers);
                writer.WriteBoolean("hasPassword", s.HasPassword);
                writer.WriteBoolean("whitelist", s.Whitelist);
                writer.WriteString("version", s.Version);
                writer.WriteNumber("lastSeenUtcMs", s.LastSeenUtcMs);
                writer.WriteEndObject();
            }

            writer.WriteEndArray();
            writer.WriteEndObject();
        }

        return Encoding.UTF8.GetString(stream.ToArray());
    }

    public static bool TryParseListResponse(string json, out ServerListResponse? response)
    {
        response = null;
        if (string.IsNullOrWhiteSpace(json))
        {
            return false;
        }

        try
        {
            using JsonDocument doc = JsonDocument.Parse(json);
            JsonElement root = doc.RootElement;
            if (root.ValueKind != JsonValueKind.Object)
            {
                return false;
            }

            int protocolVersion = GetOptionalInt(root, "protocolVersion", 0);
            if (protocolVersion != ProtocolVersion)
            {
                return false;
            }

            long serverTime = GetOptionalLong(root, "serverTimeUtcMs", 0);
            long ttlMs = GetOptionalLong(root, "ttlMs", DefaultTtlMs);
            if (!root.TryGetProperty("servers", out JsonElement serversElem)
                || serversElem.ValueKind != JsonValueKind.Array)
            {
                return false;
            }

            var servers = new List<ServerRegistryEntry>();
            foreach (JsonElement item in serversElem.EnumerateArray())
            {
                if (item.ValueKind != JsonValueKind.Object)
                {
                    continue;
                }

                if (!TryGetRequiredString(item, "name", out string name)
                    || !TryGetRequiredString(item, "host", out string host)
                    || !TryGetRequiredInt(item, "port", out int port))
                {
                    continue;
                }

                var candidate = new ServerHeartbeatRequest
                {
                    Name = name,
                    Host = host,
                    Port = port,
                    Theatre = GetOptionalString(item, "theatre") ?? "normandy-1944",
                    WeatherPreset = GetOptionalString(item, "weatherPreset") ?? "calm",
                    Players = GetOptionalInt(item, "players", 0),
                    MaxPlayers = GetOptionalInt(item, "maxPlayers", 64),
                    HasPassword = GetOptionalBool(item, "hasPassword", false),
                    Whitelist = GetOptionalBool(item, "whitelist", false),
                    Version = GetOptionalString(item, "version") ?? CurrentServerVersion,
                };
                long lastSeen = GetOptionalLong(item, "lastSeenUtcMs", serverTime);
                if (TryValidateAndNormalizeHeartbeat(candidate, host, lastSeen, out ServerRegistryEntry? valid, out _))
                {
                    servers.Add(valid!);
                }
            }

            response = new ServerListResponse(protocolVersion, serverTime, ttlMs, servers);
            return true;
        }
        catch (JsonException)
        {
            return false;
        }
    }

    public static bool FixedTimeEquals(string? a, string? b)
    {
        if (a is null || b is null)
        {
            return a is null && b is null;
        }

        byte[] bytesA = Encoding.UTF8.GetBytes(a);
        byte[] bytesB = Encoding.UTF8.GetBytes(b);
        return CryptographicOperations.FixedTimeEquals(bytesA, bytesB);
    }

    private static bool HasControlChars(string value)
    {
        for (int i = 0; i < value.Length; i++)
        {
            char c = value[i];
            if (c < 0x20 || c == 0x7F)
            {
                return true;
            }
        }

        return false;
    }

    private static bool IsIdentifierChar(char c) =>
        (c >= 'a' && c <= 'z')
        || (c >= 'A' && c <= 'Z')
        || (c >= '0' && c <= '9')
        || c is '-' or '_' or '.';

    private static bool AreAllIdentifierChars(string value)
    {
        for (int i = 0; i < value.Length; i++)
        {
            if (!IsIdentifierChar(value[i]))
            {
                return false;
            }
        }

        return true;
    }

    private static bool AreAllPrintableNoSpaceAscii(string value)
    {
        for (int i = 0; i < value.Length; i++)
        {
            char c = value[i];
            if (c < 0x21 || c > 0x7E)
            {
                return false;
            }
        }

        return true;
    }

    private static bool TryGetRequiredString(JsonElement obj, string prop, out string value)
    {
        if (obj.TryGetProperty(prop, out JsonElement elem) && elem.ValueKind == JsonValueKind.String)
        {
            value = elem.GetString() ?? "";
            return true;
        }

        value = "";
        return false;
    }

    private static string? GetOptionalString(JsonElement obj, string prop)
    {
        if (obj.TryGetProperty(prop, out JsonElement elem) && elem.ValueKind == JsonValueKind.String)
        {
            return elem.GetString();
        }

        return null;
    }

    private static bool TryGetRequiredInt(JsonElement obj, string prop, out int value)
    {
        if (obj.TryGetProperty(prop, out JsonElement elem) && elem.ValueKind == JsonValueKind.Number
            && elem.TryGetInt32(out value))
        {
            return true;
        }

        value = 0;
        return false;
    }

    private static int GetOptionalInt(JsonElement obj, string prop, int fallback)
    {
        if (obj.TryGetProperty(prop, out JsonElement elem) && elem.ValueKind == JsonValueKind.Number
            && elem.TryGetInt32(out int v))
        {
            return v;
        }

        return fallback;
    }

    private static long GetOptionalLong(JsonElement obj, string prop, long fallback)
    {
        if (obj.TryGetProperty(prop, out JsonElement elem) && elem.ValueKind == JsonValueKind.Number
            && elem.TryGetInt64(out long v))
        {
            return v;
        }

        return fallback;
    }

    private static bool GetOptionalBool(JsonElement obj, string prop, bool fallback)
    {
        if (obj.TryGetProperty(prop, out JsonElement elem))
        {
            if (elem.ValueKind == JsonValueKind.True)
            {
                return true;
            }

            if (elem.ValueKind == JsonValueKind.False)
            {
                return false;
            }
        }

        return fallback;
    }
}

/// <summary>
/// Pure deterministic in-memory state machine for an Iron Skies Internet server registry.
/// Handles capacity limits, TTL expiration, optional shared bearer token authentication,
/// per-server secret ownership protection, and deterministic filtering/sorting.
/// </summary>
public sealed class ServerRegistryCatalog
{
    private readonly record struct ServerKey(string Host, int Port);

    private sealed record StoredEntry(ServerRegistryEntry Entry, string? Secret);

    private readonly Dictionary<ServerKey, StoredEntry> _entries = new();
    private readonly int _maxServers;
    private readonly long _ttlMs;
    private readonly string? _sharedBearerToken;

    public ServerRegistryCatalog(
        int maxServers = ServerRegistryModel.MaxRegisteredServers,
        long ttlMs = ServerRegistryModel.DefaultTtlMs,
        string? sharedBearerToken = null)
    {
        _maxServers = maxServers > 0 ? maxServers : ServerRegistryModel.MaxRegisteredServers;
        _ttlMs = ttlMs > 0 ? ttlMs : ServerRegistryModel.DefaultTtlMs;
        _sharedBearerToken = string.IsNullOrEmpty(sharedBearerToken) ? null : sharedBearerToken;
    }

    public int MaxServers => _maxServers;
    public long TtlMs => _ttlMs;
    public int Count => _entries.Count;

    public int PruneExpired(long nowUtcMs)
    {
        List<ServerKey>? expired = null;
        foreach ((ServerKey key, StoredEntry stored) in _entries)
        {
            if (nowUtcMs - stored.Entry.LastSeenUtcMs > _ttlMs)
            {
                expired ??= new List<ServerKey>();
                expired.Add(key);
            }
        }

        if (expired is null)
        {
            return 0;
        }

        for (int i = 0; i < expired.Count; i++)
        {
            _entries.Remove(expired[i]);
        }

        return expired.Count;
    }

    public bool TryUpsert(
        ServerHeartbeatRequest request,
        string? peerIp,
        long nowUtcMs,
        string? bearerToken,
        out ServerRegistryEntry? entry,
        out RegistryErrorCode error,
        out string errorMessage)
    {
        entry = null;
        if (!IsAuthorized(bearerToken))
        {
            error = RegistryErrorCode.Unauthorized;
            errorMessage = "Missing or invalid registry bearer token.";
            return false;
        }

        if (!ServerRegistryModel.TryValidateAndNormalizeHeartbeat(
                request, peerIp, nowUtcMs, out ServerRegistryEntry? validated, out errorMessage))
        {
            error = RegistryErrorCode.ValidationFailed;
            return false;
        }

        PruneExpired(nowUtcMs);

        var key = new ServerKey(validated!.Host.ToLowerInvariant(), validated.Port);
        string? incomingSecret = string.IsNullOrEmpty(request.Secret) ? null : request.Secret;

        if (_entries.TryGetValue(key, out StoredEntry? existing))
        {
            if (existing.Secret is not null
                && !ServerRegistryModel.FixedTimeEquals(existing.Secret, incomingSecret))
            {
                error = RegistryErrorCode.Forbidden;
                errorMessage = "Server secret does not match existing registration.";
                return false;
            }

            string? retainedSecret = existing.Secret ?? incomingSecret;
            _entries[key] = new StoredEntry(validated, retainedSecret);
            entry = validated;
            error = RegistryErrorCode.None;
            errorMessage = "";
            return true;
        }

        if (_entries.Count >= _maxServers)
        {
            error = RegistryErrorCode.CapacityReached;
            errorMessage = $"Registry server capacity ({_maxServers}) reached.";
            return false;
        }

        _entries[key] = new StoredEntry(validated, incomingSecret);
        entry = validated;
        error = RegistryErrorCode.None;
        errorMessage = "";
        return true;
    }

    public bool TryRemove(
        string? hostOverride,
        int port,
        string? peerIp,
        string? secret,
        string? bearerToken,
        long nowUtcMs,
        out bool removed,
        out RegistryErrorCode error,
        out string errorMessage)
    {
        removed = false;
        if (!IsAuthorized(bearerToken))
        {
            error = RegistryErrorCode.Unauthorized;
            errorMessage = "Missing or invalid registry bearer token.";
            return false;
        }

        string host = ServerRegistryModel.NormalizeHost(
            !string.IsNullOrWhiteSpace(hostOverride) ? hostOverride : peerIp);
        if (!ServerRegistryModel.IsValidHost(host) || port is < 1 or > 65535)
        {
            error = RegistryErrorCode.ValidationFailed;
            errorMessage = "Invalid host or port.";
            return false;
        }

        PruneExpired(nowUtcMs);

        var key = new ServerKey(host.ToLowerInvariant(), port);
        if (!_entries.TryGetValue(key, out StoredEntry? existing))
        {
            error = RegistryErrorCode.None;
            errorMessage = "";
            return true;
        }

        string? incomingSecret = string.IsNullOrEmpty(secret) ? null : secret;
        if (existing.Secret is not null
            && !ServerRegistryModel.FixedTimeEquals(existing.Secret, incomingSecret))
        {
            error = RegistryErrorCode.Forbidden;
            errorMessage = "Server secret does not match existing registration.";
            return false;
        }

        _entries.Remove(key);
        removed = true;
        error = RegistryErrorCode.None;
        errorMessage = "";
        return true;
    }

    public ServerListResponse Query(ServerRegistryQuery? query, long nowUtcMs)
    {
        PruneExpired(nowUtcMs);
        var active = new List<ServerRegistryEntry>(_entries.Count);
        foreach (StoredEntry stored in _entries.Values)
        {
            active.Add(stored.Entry);
        }

        List<ServerRegistryEntry> filtered = ServerRegistryModel.FilterAndSort(active, query);
        return new ServerListResponse(
            ServerRegistryModel.ProtocolVersion,
            nowUtcMs,
            _ttlMs,
            filtered);
    }

    private bool IsAuthorized(string? bearerToken)
    {
        if (_sharedBearerToken is null)
        {
            return true;
        }

        return ServerRegistryModel.FixedTimeEquals(_sharedBearerToken, bearerToken);
    }
}
