using System;
using System.Collections.Generic;
using System.IO;
using System.Net;
using System.Net.Http;
using System.Net.Http.Headers;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using IronSkies.FlightModel.Net;
using HttpClient = System.Net.Http.HttpClient;

namespace IronSkies.Game.Net;

public readonly record struct ManagedServerFetchResult(
    bool Ok,
    IReadOnlyList<ManagedServerEntry> Servers,
    int StatusCode,
    string ErrorMessage);

/// <summary>
/// Non-sim HTTPS JSON client fetching the published managed Iron Skies server list
/// (<c>https://www.iron-skies.net/servers.json</c>) for the Online Direct Connect selector
/// and server browser (Spec 0142). Bounded timeouts and payload size; never throws.
/// </summary>
public static class ManagedServerHttpClient
{
    private const string UserAgent = "IronSkies-ManagedServers/1.0 (open-source flight sim; contact via repo)";
    private static readonly HttpClient Http = CreateClient();

    private static HttpClient CreateClient()
    {
        var handler = new SocketsHttpHandler
        {
            PooledConnectionLifetime = TimeSpan.FromMinutes(2),
            ConnectTimeout = TimeSpan.FromSeconds(3),
        };
        var client = new HttpClient(handler)
        {
            Timeout = TimeSpan.FromSeconds(5),
        };
        client.DefaultRequestHeaders.UserAgent.ParseAdd(UserAgent);
        client.DefaultRequestHeaders.Accept.Add(new MediaTypeWithQualityHeaderValue("application/json"));
        client.DefaultRequestHeaders.CacheControl = new CacheControlHeaderValue { NoCache = true };
        return client;
    }

    /// <summary>
    /// Resolves the managed server list URI from <c>IRON_SKIES_MANAGED_SERVERS_URL</c> or the
    /// default public endpoint. Returns <c>null</c> when disabled (<c>off</c>/<c>none</c>) or when
    /// <paramref name="requireExplicitEnv"/> is true (headless hermetic scans) without an override.
    /// </summary>
    public static Uri? ResolveManagedServersUri(bool requireExplicitEnv = false)
    {
        string raw = (Environment.GetEnvironmentVariable(ManagedServerListModel.EnvManagedServersUrlVar) ?? string.Empty).Trim();
        if (string.IsNullOrEmpty(raw))
        {
            return requireExplicitEnv ? null : new Uri(ManagedServerListModel.DefaultManagedServersUrl, UriKind.Absolute);
        }

        if (raw.Equals("off", StringComparison.OrdinalIgnoreCase)
            || raw.Equals("none", StringComparison.OrdinalIgnoreCase)
            || raw.Equals("false", StringComparison.OrdinalIgnoreCase)
            || raw.Equals("0", StringComparison.Ordinal))
        {
            return null;
        }

        if (!Uri.TryCreate(raw, UriKind.Absolute, out Uri? parsed) || !IsAllowedUri(parsed))
        {
            return null;
        }

        return parsed;
    }

    public static async Task<ManagedServerFetchResult> FetchAsync(Uri uri, CancellationToken ct = default)
    {
        try
        {
            using var request = new HttpRequestMessage(HttpMethod.Get, uri);
            using HttpResponseMessage response = await Http.SendAsync(
                request, HttpCompletionOption.ResponseHeadersRead, ct).ConfigureAwait(false);
            if (!response.IsSuccessStatusCode)
            {
                return new ManagedServerFetchResult(
                    false, Array.Empty<ManagedServerEntry>(), (int)response.StatusCode,
                    $"HTTP {(int)response.StatusCode}");
            }

            string body = await ReadBoundedUtf8Async(
                response.Content, ManagedServerListModel.MaxPayloadBytes, ct).ConfigureAwait(false);
            if (!ManagedServerListModel.TryParseJson(body, out IReadOnlyList<ManagedServerEntry> servers, out string err))
            {
                return new ManagedServerFetchResult(
                    false, Array.Empty<ManagedServerEntry>(), (int)response.StatusCode, err);
            }

            return new ManagedServerFetchResult(true, servers, (int)response.StatusCode, string.Empty);
        }
        catch (OperationCanceledException)
        {
            return new ManagedServerFetchResult(false, Array.Empty<ManagedServerEntry>(), 0, "Cancelled");
        }
        catch (Exception ex)
        {
            return new ManagedServerFetchResult(false, Array.Empty<ManagedServerEntry>(), 0, ex.Message);
        }
    }

    private static bool IsAllowedUri(Uri uri)
    {
        if (string.Equals(uri.Scheme, Uri.UriSchemeHttps, StringComparison.OrdinalIgnoreCase))
        {
            return true;
        }

        if (!string.Equals(uri.Scheme, Uri.UriSchemeHttp, StringComparison.OrdinalIgnoreCase))
        {
            return false;
        }

        return uri.IsLoopback
            || string.Equals(uri.Host, "localhost", StringComparison.OrdinalIgnoreCase)
            || (IPAddress.TryParse(uri.Host, out IPAddress? ip) && IPAddress.IsLoopback(ip));
    }

    private static async Task<string> ReadBoundedUtf8Async(HttpContent content, int maxBytes, CancellationToken ct)
    {
        await using Stream stream = await content.ReadAsStreamAsync(ct).ConfigureAwait(false);
        using var ms = new MemoryStream();
        byte[] buf = new byte[4096];
        int total = 0;
        while (true)
        {
            int read = await stream.ReadAsync(buf, ct).ConfigureAwait(false);
            if (read == 0)
            {
                break;
            }

            total += read;
            if (total > maxBytes)
            {
                throw new FormatException($"Managed server list exceeded {maxBytes} bytes.");
            }

            ms.Write(buf, 0, read);
        }

        return Encoding.UTF8.GetString(ms.ToArray());
    }
}
