using System;
using System.Collections.Generic;
using System.Globalization;
using System.Text;
using System.Text.Json;

namespace IronSkies.FlightModel.Net;

/// <summary>One curated public server published in the website managed server list (Spec 0142).</summary>
public sealed record ManagedServerEntry(string Name, string Address, int Port)
{
    public string EndpointDisplay => FormatEndpoint(Address, Port);
    public string DropdownLabel => $"{Name} — {EndpointDisplay}";
    public string BrowserLine => $"[OFFICIAL] {Name}   {EndpointDisplay}";

    public static string FormatEndpoint(string host, int port)
    {
        string h = (host ?? string.Empty).Trim();
        string formattedHost = h.IndexOf(':') >= 0 && !h.StartsWith('[') ? $"[{h}]" : h;
        return string.Create(CultureInfo.InvariantCulture, $"{formattedHost}:{port}");
    }
}

/// <summary>
/// Engine-free parser, validator, and endpoint helper for the published managed server list
/// (<c>https://www.iron-skies.net/servers.json</c>) used by the Online Direct Connect selector
/// and server browser (Spec 0142).
/// </summary>
public static class ManagedServerListModel
{
    public const int SupportedVersion = 1;
    public const int DefaultPort = 7777;
    public const int MaxManagedServers = 64;
    public const int MaxPayloadBytes = 65_536;
    public const string DefaultManagedServersUrl = "https://www.iron-skies.net/servers.json";
    public const string EnvManagedServersUrlVar = "IRON_SKIES_MANAGED_SERVERS_URL";

    /// <summary>
    /// Splits an optional <c>host:port</c> or <c>[ipv6]:port</c> string entered in Direct Connect
    /// into normalized host and validated UDP port, falling back to <paramref name="fallbackPort"/>
    /// when no explicit port suffix is present.
    /// </summary>
    public static bool TrySplitHostAndPort(
        string? rawInput, int fallbackPort, out string host, out int port)
    {
        host = string.Empty;
        port = fallbackPort is >= 1 and <= 65535 ? fallbackPort : DefaultPort;
        if (string.IsNullOrWhiteSpace(rawInput))
        {
            return false;
        }

        string trimmed = rawInput.Trim();
        if (trimmed.StartsWith('['))
        {
            int close = trimmed.IndexOf(']');
            if (close <= 1)
            {
                return false;
            }

            string innerHost = trimmed[1..close];
            string tail = trimmed[(close + 1)..];
            if (tail.Length > 0)
            {
                if (tail[0] != ':' || !TryParsePort(tail[1..], out int bracketPort))
                {
                    return false;
                }

                port = bracketPort;
            }

            string normBracket = ServerRegistryModel.NormalizeHost(innerHost);
            if (!ServerRegistryModel.IsValidHost(normBracket))
            {
                return false;
            }

            host = normBracket;
            return true;
        }

        int firstColon = trimmed.IndexOf(':');
        if (firstColon > 0 && trimmed.IndexOf(':', firstColon + 1) < 0)
        {
            string candidateHost = trimmed[..firstColon].Trim();
            string candidatePort = trimmed[(firstColon + 1)..].Trim();
            if (!TryParsePort(candidatePort, out int parsedPort))
            {
                return false;
            }

            string normSplit = ServerRegistryModel.NormalizeHost(candidateHost);
            if (!ServerRegistryModel.IsValidHost(normSplit))
            {
                return false;
            }

            host = normSplit;
            port = parsedPort;
            return true;
        }

        string normalized = ServerRegistryModel.NormalizeHost(trimmed);
        if (!ServerRegistryModel.IsValidHost(normalized))
        {
            return false;
        }

        host = normalized;
        return true;
    }

    /// <summary>
    /// Parses a managed server list JSON payload (<c>{ "version": 1, "servers": [...] }</c> or a
    /// bare JSON array of server objects). Invalid individual entries are skipped cleanly while
    /// malformed JSON, unsupported schema versions, or non-array containers fail closed.
    /// </summary>
    public static bool TryParseJson(
        string? json,
        out IReadOnlyList<ManagedServerEntry> servers,
        out string error)
    {
        servers = Array.Empty<ManagedServerEntry>();
        error = string.Empty;
        if (string.IsNullOrWhiteSpace(json))
        {
            error = "Empty managed server list response.";
            return false;
        }

        if (Encoding.UTF8.GetByteCount(json) > MaxPayloadBytes)
        {
            error = $"Managed server list exceeds {MaxPayloadBytes} bytes.";
            return false;
        }

        try
        {
            using JsonDocument doc = JsonDocument.Parse(json);
            JsonElement root = doc.RootElement;
            JsonElement arrayEl;

            if (root.ValueKind == JsonValueKind.Array)
            {
                arrayEl = root;
            }
            else if (root.ValueKind == JsonValueKind.Object)
            {
                if (root.TryGetProperty("version", out JsonElement verEl))
                {
                    if (verEl.ValueKind != JsonValueKind.Number
                        || !verEl.TryGetInt32(out int version)
                        || version != SupportedVersion)
                    {
                        error = "Unsupported managed server list schema version.";
                        return false;
                    }
                }

                if (!root.TryGetProperty("servers", out arrayEl) || arrayEl.ValueKind != JsonValueKind.Array)
                {
                    error = "Managed server list is missing a 'servers' array.";
                    return false;
                }
            }
            else
            {
                error = "Managed server list JSON root must be an object or array.";
                return false;
            }

            var parsed = new List<ManagedServerEntry>();
            var seen = new HashSet<string>(StringComparer.OrdinalIgnoreCase);

            foreach (JsonElement item in arrayEl.EnumerateArray())
            {
                if (parsed.Count >= MaxManagedServers)
                {
                    break;
                }

                if (!TryParseEntry(item, out ManagedServerEntry? entry) || entry is null)
                {
                    continue;
                }

                string dedupKey = string.Create(CultureInfo.InvariantCulture, $"{entry.Address}|{entry.Port}");
                if (seen.Add(dedupKey))
                {
                    parsed.Add(entry);
                }
            }

            servers = parsed;
            return true;
        }
        catch (JsonException ex)
        {
            error = $"Malformed managed server list JSON: {ex.Message}";
            return false;
        }
    }

    public static bool EndpointsMatch(string? hostA, int portA, string? hostB, int portB)
    {
        if (portA != portB || portA is < 1 or > 65535)
        {
            return false;
        }

        string normA = ServerRegistryModel.NormalizeHost(hostA);
        string normB = ServerRegistryModel.NormalizeHost(hostB);
        return normA.Length > 0 && string.Equals(normA, normB, StringComparison.OrdinalIgnoreCase);
    }

    private static bool TryParseEntry(JsonElement item, out ManagedServerEntry? entry)
    {
        entry = null;
        if (item.ValueKind != JsonValueKind.Object)
        {
            return false;
        }

        string? rawName = GetOptionalString(item, "name");
        if (string.IsNullOrWhiteSpace(rawName))
        {
            return false;
        }

        string name = ServerRegistryModel.SanitizeField(rawName, ServerRegistryModel.MaxNameLength, string.Empty);
        if (string.IsNullOrEmpty(name))
        {
            return false;
        }

        string? rawAddress = GetOptionalString(item, "address") ?? GetOptionalString(item, "host");
        if (string.IsNullOrWhiteSpace(rawAddress))
        {
            return false;
        }

        int fallbackPort = DefaultPort;
        bool hasExplicitPort = false;
        if (item.TryGetProperty("port", out JsonElement portEl))
        {
            if (portEl.ValueKind == JsonValueKind.Number && portEl.TryGetInt32(out int p) && p is >= 1 and <= 65535)
            {
                fallbackPort = p;
                hasExplicitPort = true;
            }
            else if (portEl.ValueKind == JsonValueKind.String && TryParsePort(portEl.GetString(), out int ps))
            {
                fallbackPort = ps;
                hasExplicitPort = true;
            }
            else if (portEl.ValueKind != JsonValueKind.Null)
            {
                return false;
            }
        }

        if (!TrySplitHostAndPort(rawAddress, fallbackPort, out string host, out int port))
        {
            return false;
        }

        if (hasExplicitPort)
        {
            // Explicit JSON "port" field takes precedence if address did not embed a conflicting one.
            bool addressHadPort = rawAddress.Trim().StartsWith('[')
                ? rawAddress.Contains("]:", StringComparison.Ordinal)
                : (rawAddress.IndexOf(':') > 0 && rawAddress.IndexOf(':', rawAddress.IndexOf(':') + 1) < 0);
            if (!addressHadPort)
            {
                port = fallbackPort;
            }
        }

        entry = new ManagedServerEntry(name, host, port);
        return true;
    }

    private static bool TryParsePort(string? raw, out int port)
    {
        port = 0;
        return !string.IsNullOrWhiteSpace(raw)
            && int.TryParse(raw.Trim(), NumberStyles.None, CultureInfo.InvariantCulture, out int parsed)
            && parsed is >= 1 and <= 65535
            && (port = parsed) > 0;
    }

    private static string? GetOptionalString(JsonElement obj, string name) =>
        obj.TryGetProperty(name, out JsonElement el) && el.ValueKind == JsonValueKind.String
            ? el.GetString()
            : null;
}
