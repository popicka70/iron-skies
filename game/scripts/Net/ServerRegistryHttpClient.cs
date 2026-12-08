using System;
using System.Collections.Generic;
using System.Globalization;
using System.Net.Http;
using System.Net.Http.Headers;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using Godot;
using IronSkies.FlightModel.Net;
using HttpClient = System.Net.Http.HttpClient;

namespace IronSkies.Game.Net;

public readonly record struct RegistryFetchResult(
    bool Ok,
    IReadOnlyList<ServerRegistryEntry> Servers,
    int StatusCode,
    string ErrorMessage);

public readonly record struct RegistryPostResult(
    bool Ok,
    int StatusCode,
    string ErrorMessage);

public sealed record ServerRegistryConfig
{
    public required Uri BaseUri { get; init; }
    public required string ServerName { get; init; }
    public required int Port { get; init; }
    public string? PublicHost { get; init; }
    public string Theatre { get; init; } = "normandy-1944";
    public string WeatherPreset { get; init; } = "calm";
    public int MaxPlayers { get; init; } = 64;
    public bool HasPassword { get; init; }
    public bool InitialWhitelist { get; init; }
    public string ServerVersion { get; init; } = ServerRegistryModel.CurrentServerVersion;
    public string? BearerToken { get; init; }
    public int IntervalSeconds { get; init; } = ServerRegistryModel.DefaultHeartbeatIntervalSeconds;
}

/// <summary>
/// Non-sim HTTP/1.1 JSON client for querying and registering with an Iron Skies
/// Internet server registry. All calls use bounded timeouts and never throw.
/// </summary>
public static class ServerRegistryHttpClient
{
    private const string UserAgent = "IronSkies-ServerRegistry/1.0 (open-source flight sim; contact via repo)";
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
        return client;
    }

    public static bool TryNormalizeRegistryBaseUrl(string? rawUrl, out Uri? baseUri)
    {
        baseUri = null;
        if (string.IsNullOrWhiteSpace(rawUrl))
        {
            return false;
        }

        string trimmed = rawUrl.Trim();
        if (!Uri.TryCreate(trimmed, UriKind.Absolute, out Uri? parsed))
        {
            return false;
        }

        if (parsed.Scheme != Uri.UriSchemeHttp && parsed.Scheme != Uri.UriSchemeHttps)
        {
            return false;
        }

        if (string.IsNullOrWhiteSpace(parsed.Host))
        {
            return false;
        }

        string path = parsed.AbsolutePath.TrimEnd('/');
        string normalized = parsed.GetLeftPart(UriPartial.Authority) + path;
        return Uri.TryCreate(normalized, UriKind.Absolute, out baseUri);
    }

    public static Uri BuildEndpointUri(Uri baseUri, string endpointPath, string? queryString = null)
    {
        string combined = baseUri.AbsoluteUri.TrimEnd('/') + endpointPath + (queryString ?? "");
        return new Uri(combined, UriKind.Absolute);
    }

    public static async Task<RegistryFetchResult> FetchServersAsync(
        Uri baseUri,
        ServerRegistryQuery? query = null,
        CancellationToken ct = default)
    {
        try
        {
            string qs = ServerRegistryModel.BuildQueryString(query);
            Uri uri = BuildEndpointUri(baseUri, ServerRegistryModel.ApiServersPath, qs);
            using var request = new HttpRequestMessage(HttpMethod.Get, uri);
            using HttpResponseMessage response = await Http.SendAsync(request, ct).ConfigureAwait(false);
            string body = await response.Content.ReadAsStringAsync(ct).ConfigureAwait(false);
            if (!response.IsSuccessStatusCode)
            {
                return new RegistryFetchResult(
                    false, Array.Empty<ServerRegistryEntry>(), (int)response.StatusCode,
                    $"HTTP {(int)response.StatusCode}");
            }

            if (!ServerRegistryModel.TryParseListResponse(body, out ServerListResponse? parsed) || parsed is null)
            {
                return new RegistryFetchResult(
                    false, Array.Empty<ServerRegistryEntry>(), (int)response.StatusCode,
                    "Invalid registry JSON response");
            }

            return new RegistryFetchResult(true, parsed.Servers, (int)response.StatusCode, "");
        }
        catch (OperationCanceledException)
        {
            return new RegistryFetchResult(false, Array.Empty<ServerRegistryEntry>(), 0, "Cancelled");
        }
        catch (Exception ex)
        {
            return new RegistryFetchResult(false, Array.Empty<ServerRegistryEntry>(), 0, ex.Message);
        }
    }

    public static async Task<RegistryPostResult> PostHeartbeatAsync(
        Uri baseUri,
        ServerHeartbeatRequest payload,
        string? bearerToken = null,
        CancellationToken ct = default)
    {
        try
        {
            Uri uri = BuildEndpointUri(baseUri, ServerRegistryModel.ApiHeartbeatPath);
            string json = ServerRegistryModel.SerializeHeartbeatRequest(payload);
            using var request = new HttpRequestMessage(HttpMethod.Post, uri)
            {
                Content = new StringContent(json, Encoding.UTF8, "application/json"),
            };
            if (!string.IsNullOrWhiteSpace(bearerToken))
            {
                request.Headers.Authorization = new AuthenticationHeaderValue("Bearer", bearerToken.Trim());
            }

            using HttpResponseMessage response = await Http.SendAsync(request, ct).ConfigureAwait(false);
            if (!response.IsSuccessStatusCode)
            {
                return new RegistryPostResult(false, (int)response.StatusCode, $"HTTP {(int)response.StatusCode}");
            }

            return new RegistryPostResult(true, (int)response.StatusCode, "");
        }
        catch (OperationCanceledException)
        {
            return new RegistryPostResult(false, 0, "Cancelled");
        }
        catch (Exception ex)
        {
            return new RegistryPostResult(false, 0, ex.Message);
        }
    }

    public static async Task<bool> DeleteHeartbeatAsync(
        Uri baseUri,
        string? publicHost,
        int port,
        string? secret = null,
        string? bearerToken = null,
        CancellationToken ct = default)
    {
        try
        {
            var queryParts = new List<string>
            {
                "port=" + port.ToString(CultureInfo.InvariantCulture),
            };
            if (!string.IsNullOrWhiteSpace(publicHost))
            {
                queryParts.Add("host=" + Uri.EscapeDataString(publicHost.Trim()));
            }

            Uri uri = BuildEndpointUri(
                baseUri,
                ServerRegistryModel.ApiHeartbeatPath,
                "?" + string.Join("&", queryParts));
            using var request = new HttpRequestMessage(HttpMethod.Delete, uri);
            if (!string.IsNullOrWhiteSpace(bearerToken))
            {
                request.Headers.Authorization = new AuthenticationHeaderValue("Bearer", bearerToken.Trim());
            }

            if (!string.IsNullOrWhiteSpace(secret))
            {
                request.Headers.TryAddWithoutValidation("X-Registry-Secret", secret);
            }

            using HttpResponseMessage response = await Http.SendAsync(request, ct).ConfigureAwait(false);
            return response.IsSuccessStatusCode;
        }
        catch
        {
            return false;
        }
    }
}

/// <summary>
/// Background heartbeat publisher for a dedicated server. Reads volatile player/whitelist
/// counters without blocking or allocating on the 30 Hz server simulation thread.
/// </summary>
public sealed class ServerRegistryReporter : IDisposable
{
    private readonly ServerRegistryConfig _config;
    private readonly string _secret;
    private readonly CancellationTokenSource _cts = new();
    private readonly PosixSignalRegistration? _sigTermReg;
    private int _playerCount;
    private int _whitelistEnabled;
    private int _stopped;
    private Task? _worker;

    public ServerRegistryReporter(ServerRegistryConfig config)
    {
        _config = config;
        _whitelistEnabled = config.InitialWhitelist ? 1 : 0;
        _secret = !string.IsNullOrWhiteSpace(config.BearerToken)
            ? config.BearerToken.Trim()
            : Convert.ToHexString(System.Security.Cryptography.RandomNumberGenerator.GetBytes(16));

        AppDomain.CurrentDomain.ProcessExit += OnProcessExit;
        if (!OperatingSystem.IsWindows())
        {
            try
            {
                _sigTermReg = PosixSignalRegistration.Create(PosixSignal.SIGTERM, OnSigTerm);
            }
            catch
            {
                // Platform/sandbox may disallow POSIX signal hooks; ProcessExit + _ExitTree still run.
            }
        }
    }

    public void Start()
    {
        if (_worker is not null || Volatile.Read(ref _stopped) != 0)
        {
            return;
        }

        _worker = Task.Run(() => RunLoopAsync(_cts.Token));
    }

    /// <summary>Zero-allocation state update safe to call from the server main thread.</summary>
    public void UpdateState(int playerCount, bool whitelistEnabled)
    {
        Volatile.Write(ref _playerCount, playerCount);
        Volatile.Write(ref _whitelistEnabled, whitelistEnabled ? 1 : 0);
    }

    public void Stop()
    {
        if (Interlocked.Exchange(ref _stopped, 1) != 0)
        {
            return;
        }

        AppDomain.CurrentDomain.ProcessExit -= OnProcessExit;
        _sigTermReg?.Dispose();

        _cts.Cancel();
        try
        {
            _worker?.Wait(250);
        }
        catch
        {
            // Ignore cancellation/timeout during shutdown.
        }

        try
        {
            using var deleteCts = new CancellationTokenSource(TimeSpan.FromMilliseconds(1500));
            ServerRegistryHttpClient.DeleteHeartbeatAsync(
                _config.BaseUri,
                _config.PublicHost,
                _config.Port,
                _secret,
                _config.BearerToken,
                deleteCts.Token).GetAwaiter().GetResult();
        }
        catch
        {
            // Best-effort unregister on exit; TTL expires stale entries otherwise.
        }
    }

    public void Dispose()
    {
        Stop();
        _cts.Dispose();
    }

    private void OnProcessExit(object? sender, EventArgs e) => Stop();

    private void OnSigTerm(PosixSignalContext context)
    {
        Stop();
        context.Cancel = false;
    }

    private async Task RunLoopAsync(CancellationToken ct)
    {
        int intervalSec = ServerRegistryModel.ClampHeartbeatIntervalSeconds(_config.IntervalSeconds);
        int failures = 0;
        bool registeredOnce = false;

        string cleanName = ServerRegistryModel.SanitizeField(
            _config.ServerName, ServerRegistryModel.MaxNameLength, "Iron Skies Server");
        string cleanTheatre = ServerRegistryModel.SanitizeIdentifier(
            _config.Theatre, ServerRegistryModel.MaxTheatreLength, "normandy-1944");
        string cleanWeather = ServerRegistryModel.SanitizeIdentifier(
            _config.WeatherPreset, ServerRegistryModel.MaxWeatherPresetLength, "calm");
        string cleanVersion = ServerRegistryModel.SanitizeIdentifier(
            _config.ServerVersion, ServerRegistryModel.MaxVersionLength, ServerRegistryModel.CurrentServerVersion);

        while (!ct.IsCancellationRequested)
        {
            var payload = new ServerHeartbeatRequest
            {
                Name = cleanName,
                Port = _config.Port,
                Host = string.IsNullOrWhiteSpace(_config.PublicHost) ? null : _config.PublicHost.Trim(),
                Theatre = cleanTheatre,
                WeatherPreset = cleanWeather,
                Players = System.Math.Clamp(Volatile.Read(ref _playerCount), 0, _config.MaxPlayers),
                MaxPlayers = _config.MaxPlayers,
                HasPassword = _config.HasPassword,
                Whitelist = Volatile.Read(ref _whitelistEnabled) != 0,
                Version = cleanVersion,
                Secret = _secret,
            };

            RegistryPostResult result = await ServerRegistryHttpClient.PostHeartbeatAsync(
                _config.BaseUri, payload, _config.BearerToken, ct).ConfigureAwait(false);

            int delaySec = intervalSec;
            if (result.Ok)
            {
                if (!registeredOnce || failures > 0)
                {
                    registeredOnce = true;
                    GD.Print($"[registry] registered with {_config.BaseUri} (name=\"{cleanName}\", port={_config.Port}, interval={intervalSec}s)");
                }
                failures = 0;
            }
            else if (!ct.IsCancellationRequested)
            {
                failures++;
                if (failures == 1 || failures % 10 == 0)
                {
                    GD.PushWarning($"[registry] heartbeat to {_config.BaseUri} failed ({result.ErrorMessage}); continuing offline");
                }

                int shift = System.Math.Min(failures - 1, 3);
                delaySec = System.Math.Min(60, intervalSec * (1 << shift));
            }

            try
            {
                await Task.Delay(TimeSpan.FromSeconds(delaySec), ct).ConfigureAwait(false);
            }
            catch (OperationCanceledException)
            {
                break;
            }
        }
    }
}
