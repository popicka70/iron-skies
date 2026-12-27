using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Net;
using System.Net.Http;
using System.Net.Sockets;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using System.Threading;
using System.Threading.Tasks;
using IronSkies.FlightModel.Net;

namespace IronSkies.FlightModel.Tests;

public sealed class OidcClientAuthTests
{
    private const string ClientId = "iron-skies-client-test";

    /// <summary>In-process local HTTP OIDC IdP implementing discovery, PKCE auth, refresh, and RFC 8628.</summary>
    private sealed class MockOidcServer : IDisposable
    {
        private readonly HttpListener _listener;
        private readonly CancellationTokenSource _cts = new();
        private readonly Task _loop;
        private readonly OidcTestHelper _keys;
        private readonly Dictionary<string, (string Challenge, string Nonce, string RedirectUri)> _codes = new();
        private int _devicePollCount;
        public string BaseUrl { get; }
        public string? LastUserAgent { get; private set; }
        public string? RequireClientSecret { get; set; }
        public int TokenExchangeCount { get; private set; }
        public DateTimeOffset Clock { get; set; } = new(2026, 12, 26, 12, 0, 0, TimeSpan.Zero);

        public MockOidcServer(OidcTestHelper keys)
        {
            _keys = keys;
            int port = GetFreePort();
            BaseUrl = string.Create(CultureInfo.InvariantCulture, $"http://127.0.0.1:{port}");
            _listener = new HttpListener();
            _listener.Prefixes.Add(BaseUrl + "/");
            _listener.Start();
            _loop = Task.Run(() => ServeAsync(_cts.Token));
        }

        private async Task ServeAsync(CancellationToken ct)
        {
            while (!ct.IsCancellationRequested)
            {
                HttpListenerContext ctx;
                try { ctx = await _listener.GetContextAsync().ConfigureAwait(false); }
                catch { break; }

                try { await HandleAsync(ctx).ConfigureAwait(false); }
                catch { try { ctx.Response.StatusCode = 500; ctx.Response.Close(); } catch { } }
            }
        }

        private async Task HandleAsync(HttpListenerContext ctx)
        {
            LastUserAgent = ctx.Request.UserAgent;
            string path = ctx.Request.Url?.AbsolutePath ?? "/";

            if (path == "/.well-known/openid-configuration")
            {
                await WriteJsonAsync(ctx.Response, 200, new Dictionary<string, object>
                {
                    ["issuer"] = BaseUrl,
                    ["authorization_endpoint"] = BaseUrl + "/authorize",
                    ["token_endpoint"] = BaseUrl + "/token",
                    ["device_authorization_endpoint"] = BaseUrl + "/device/code",
                    ["jwks_uri"] = BaseUrl + "/jwks",
                }).ConfigureAwait(false);
                return;
            }

            if (path == "/jwks")
            {
                await WriteRawJsonAsync(ctx.Response, 200, _keys.BuildCombinedJwksJson()).ConfigureAwait(false);
                return;
            }

            if (path == "/authorize")
            {
                Dictionary<string, string> q = ParseForm(ctx.Request.Url?.Query?.TrimStart('?') ?? "");
                string code = "code-" + Guid.NewGuid().ToString("N");
                _codes[code] = (q["code_challenge"], q["nonce"], q["redirect_uri"]);
                string target = $"{q["redirect_uri"]}?code={Uri.EscapeDataString(code)}&state={Uri.EscapeDataString(q["state"])}";
                ctx.Response.StatusCode = 302;
                ctx.Response.Headers["Location"] = target;
                ctx.Response.Close();
                return;
            }

            if (path == "/device/code")
            {
                _devicePollCount = 0;
                await WriteJsonAsync(ctx.Response, 200, new Dictionary<string, object>
                {
                    ["device_code"] = "dev-code-123",
                    ["user_code"] = "ABCD-EFGH",
                    ["verification_uri"] = BaseUrl + "/verify",
                    ["verification_uri_complete"] = BaseUrl + "/verify?code=ABCD-EFGH",
                    ["expires_in"] = 60,
                    ["interval"] = 1,
                }).ConfigureAwait(false);
                return;
            }

            if (path == "/token")
            {
                using var sr = new StreamReader(ctx.Request.InputStream, Encoding.UTF8);
                Dictionary<string, string> form = ParseForm(await sr.ReadToEndAsync().ConfigureAwait(false));
                string grant = form.GetValueOrDefault("grant_type", "");

                if (grant == "authorization_code")
                {
                    if (!string.IsNullOrEmpty(RequireClientSecret)
                        && !string.Equals(form.GetValueOrDefault("client_secret", ""), RequireClientSecret, StringComparison.Ordinal))
                    {
                        await WriteJsonAsync(ctx.Response, 400, new
                        {
                            error = "invalid_request",
                            error_description = "client_secret is missing.",
                        }).ConfigureAwait(false);
                        return;
                    }

                    if (!_codes.TryGetValue(form.GetValueOrDefault("code", ""), out var entry))
                    {
                        await WriteJsonAsync(ctx.Response, 400, new { error = "invalid_grant" }).ConfigureAwait(false);
                        return;
                    }

                    string verifier = form.GetValueOrDefault("code_verifier", "");
                    string computed = OidcTestHelper.Base64UrlEncode(SHA256.HashData(Encoding.ASCII.GetBytes(verifier)));
                    if (!string.Equals(computed, entry.Challenge, StringComparison.Ordinal))
                    {
                        await WriteJsonAsync(ctx.Response, 400, new { error = "invalid_grant" }).ConfigureAwait(false);
                        return;
                    }

                    TokenExchangeCount++;
                    string jwt = _keys.SignRs256(OidcTestHelper.CreateStandardClaims(
                        BaseUrl, "pilot-sub-1", ClientId, Clock,
                        email: "pilot@example.com", emailVerified: true, givenName: "Ace", nonce: entry.Nonce));
                    await WriteJsonAsync(ctx.Response, 200, new
                    {
                        id_token = jwt,
                        refresh_token = "rt-initial-secret",
                        expires_in = 3600,
                        token_type = "Bearer",
                    }).ConfigureAwait(false);
                    return;
                }

                if (grant == "refresh_token")
                {
                    if (form.GetValueOrDefault("refresh_token", "") != "rt-initial-secret")
                    {
                        await WriteJsonAsync(ctx.Response, 400, new { error = "invalid_grant" }).ConfigureAwait(false);
                        return;
                    }

                    string jwt = _keys.SignRs256(OidcTestHelper.CreateStandardClaims(
                        BaseUrl, "pilot-sub-1", ClientId, Clock,
                        email: "pilot@example.com", emailVerified: true, givenName: "Ace"));
                    await WriteJsonAsync(ctx.Response, 200, new
                    {
                        id_token = jwt,
                        expires_in = 3600,
                        token_type = "Bearer",
                    }).ConfigureAwait(false);
                    return;
                }

                if (grant == "urn:ietf:params:oauth:grant-type:device_code")
                {
                    int step = Interlocked.Increment(ref _devicePollCount);
                    if (step == 1)
                    {
                        await WriteJsonAsync(ctx.Response, 400, new { error = "authorization_pending" }).ConfigureAwait(false);
                        return;
                    }

                    if (step == 2)
                    {
                        await WriteJsonAsync(ctx.Response, 400, new { error = "slow_down" }).ConfigureAwait(false);
                        return;
                    }

                    string jwt = _keys.SignRs256(OidcTestHelper.CreateStandardClaims(
                        BaseUrl, "device-pilot-9", ClientId, Clock,
                        email: "headless@example.com", emailVerified: true, givenName: "Wingman"));
                    await WriteJsonAsync(ctx.Response, 200, new
                    {
                        id_token = jwt,
                        refresh_token = "rt-device-secret",
                        expires_in = 3600,
                    }).ConfigureAwait(false);
                    return;
                }
            }

            ctx.Response.StatusCode = 404;
            ctx.Response.Close();
        }

        private static Task WriteJsonAsync(HttpListenerResponse resp, int status, object value) =>
            WriteRawJsonAsync(resp, status, JsonSerializer.Serialize(value));

        private static async Task WriteRawJsonAsync(HttpListenerResponse resp, int status, string json)
        {
            byte[] bytes = Encoding.UTF8.GetBytes(json);
            resp.StatusCode = status;
            resp.ContentType = "application/json";
            resp.ContentLength64 = bytes.Length;
            await resp.OutputStream.WriteAsync(bytes).ConfigureAwait(false);
            resp.Close();
        }

        private static Dictionary<string, string> ParseForm(string raw)
        {
            var dict = new Dictionary<string, string>(StringComparer.Ordinal);
            foreach (string part in raw.Split('&', StringSplitOptions.RemoveEmptyEntries))
            {
                int eq = part.IndexOf('=');
                if (eq < 0) dict[Uri.UnescapeDataString(part.Replace('+', ' '))] = string.Empty;
                else dict[Uri.UnescapeDataString(part[..eq].Replace('+', ' '))] =
                    Uri.UnescapeDataString(part[(eq + 1)..].Replace('+', ' '));
            }

            return dict;
        }

        private static int GetFreePort()
        {
            using var tcp = new TcpListener(IPAddress.Loopback, 0);
            tcp.Start();
            int port = ((IPEndPoint)tcp.LocalEndpoint).Port;
            tcp.Stop();
            return port;
        }

        public void Dispose()
        {
            _cts.Cancel();
            try { _listener.Stop(); _listener.Close(); } catch { }
            try { _loop.Wait(TimeSpan.FromSeconds(2)); } catch { }
            _cts.Dispose();
        }
    }

    [Fact]
    public void PkcePair_GeneratesValidS256ChallengeAndRedactsToString()
    {
        OidcPkcePair pair = OidcPkcePair.Generate();
        Assert.Equal(43, pair.CodeVerifier.Length);
        Assert.Equal(
            OidcTestHelper.Base64UrlEncode(SHA256.HashData(Encoding.ASCII.GetBytes(pair.CodeVerifier))),
            pair.CodeChallenge);
        Assert.True(pair.State.Length >= 32);
        Assert.True(pair.Nonce.Length >= 32);
        Assert.DoesNotContain(pair.CodeVerifier, pair.ToString(), StringComparison.Ordinal);

        OidcClientProviderConfig google = OidcClientProviderConfig.GoogleDefault("google-id");
        Assert.Equal("google", google.ProviderId);
        Assert.Equal("https://accounts.google.com", google.Issuer);
        Assert.Equal(OidcClientProviderConfig.GoogleTokenEndpointUrl, google.TokenEndpoint);
        Assert.Contains("access_type=offline",
            OidcLoopbackLogin.BuildAuthorizationUrl(google, "http://127.0.0.1:9999/callback", pair));

        OidcClientProviderConfig brokeredGoogle = OidcClientProviderConfig.GoogleDefault(
            "google-id", clientSecret: null, tokenEndpoint: OidcClientProviderConfig.OfficialGoogleTokenBrokerUrl);
        Assert.Equal(OidcClientProviderConfig.OfficialGoogleTokenBrokerUrl, brokeredGoogle.TokenEndpoint);
        Assert.Equal(string.Empty, brokeredGoogle.ClientSecret);
    }

    [Fact]
    public async Task LoopbackPkceLogin_DiscoveryCallbackExchangeRefreshAndValidatorRoundTrip()
    {
        using var keys = new OidcTestHelper();
        using var idp = new MockOidcServer(keys);
        OidcClientProviderConfig config = OidcClientProviderConfig.Custom(idp.BaseUrl, ClientId, "Mock IdP");

        string? callbackHtml = null;
        string? callbackCsp = null;
        HttpStatusCode callbackStatus = default;
        using var browserHttp = new HttpClient(new HttpClientHandler { AllowAutoRedirect = false });
        Task browserTask = Task.CompletedTask;

        OidcStoredTokens tokens = await OidcLoopbackLogin.LoginAsync(
            config,
            openBrowser: authUrl =>
            {
                browserTask = Task.Run(async () =>
                {
                    using HttpResponseMessage authResp = await browserHttp.GetAsync(authUrl);
                    Uri redirect = authResp.Headers.Location!;
                    using HttpResponseMessage cbResp = await browserHttp.GetAsync(redirect);
                    callbackStatus = cbResp.StatusCode;
                    callbackHtml = await cbResp.Content.ReadAsStringAsync();
                    callbackCsp = cbResp.Headers.TryGetValues("Content-Security-Policy", out var vals)
                        ? string.Join(";", vals) : null;
                });
            },
            timeout: TimeSpan.FromSeconds(15),
            utcNow: () => idp.Clock);

        await browserTask;
        Assert.Equal(HttpStatusCode.OK, callbackStatus);
        Assert.Contains("Signed in to Iron Skies", callbackHtml);
        Assert.Equal("default-src 'none'", callbackCsp);
        Assert.Contains(OidcTokenValidator.UserAgent, idp.LastUserAgent);

        Assert.Equal("pilot-sub-1", tokens.Subject);
        Assert.Equal("pilot@example.com", tokens.Email);
        Assert.Equal("Ace", tokens.DisplayName);
        Assert.Equal("rt-initial-secret", tokens.RefreshToken);
        Assert.DoesNotContain(tokens.IdToken, tokens.ToString(), StringComparison.Ordinal);
        Assert.DoesNotContain(tokens.RefreshToken!, tokens.ToString(), StringComparison.Ordinal);

        // Server-side OidcTokenValidator validates the token minted by the mock IdP via HTTP discovery + JWKS.
        var serverProvider = new OidcProviderConfig(idp.BaseUrl, ClientId, "Mock IdP");
        using var validator = new OidcTokenValidator(new[] { serverProvider }, utcNow: () => idp.Clock);
        OidcValidationResult val = await validator.ValidateAsync(tokens.IdToken);
        Assert.True(val.IsValid, val.Detail);
        Assert.Equal($"{idp.BaseUrl}|pilot-sub-1", val.Identity!.CanonicalId);

        // Refresh advances expiry and preserves the existing refresh token when provider omits rotation.
        idp.Clock += TimeSpan.FromMinutes(50);
        OidcStoredTokens refreshed = await OidcLoopbackLogin.RefreshTokensAsync(
            config, tokens, utcNow: () => idp.Clock);
        Assert.NotEqual(tokens.IdToken, refreshed.IdToken);
        Assert.Equal("rt-initial-secret", refreshed.RefreshToken);
        Assert.True(refreshed.ExpiresAtUtc > tokens.ExpiresAtUtc);
    }

    [Fact]
    public async Task LoopbackLogin_RejectsStateMismatch()
    {
        using var keys = new OidcTestHelper();
        using var idp = new MockOidcServer(keys);
        OidcClientProviderConfig config = OidcClientProviderConfig.Custom(idp.BaseUrl, ClientId, "Mock IdP");
        using var browserHttp = new HttpClient(new HttpClientHandler { AllowAutoRedirect = false });
        Task browserTask = Task.CompletedTask;

        OidcAuthException ex = await Assert.ThrowsAsync<OidcAuthException>(() =>
            OidcLoopbackLogin.LoginAsync(
                config,
                openBrowser: authUrl =>
                {
                    browserTask = Task.Run(async () =>
                    {
                        using HttpResponseMessage authResp = await browserHttp.GetAsync(authUrl);
                        string tampered = authResp.Headers.Location!.ToString().Replace("state=", "state=tampered");
                        using HttpResponseMessage cbResp = await browserHttp.GetAsync(tampered);
                        Assert.Equal(HttpStatusCode.BadRequest, cbResp.StatusCode);
                    });
                },
                timeout: TimeSpan.FromSeconds(10),
                utcNow: () => idp.Clock));

        await browserTask;
        Assert.Equal("state_mismatch", ex.ErrorCode);
    }

    [Fact]
    public async Task DeviceCodeAndManualRedirectFallbacks_SucceedAgainstMockIdp()
    {
        using var keys = new OidcTestHelper();
        using var idp = new MockOidcServer(keys);
        OidcClientProviderConfig config = OidcClientProviderConfig.Custom(idp.BaseUrl, ClientId, "Mock IdP");

        // RFC 8628 Device Authorization Grant (pending -> slow_down -> approved)
        OidcDeviceCodeResponse device = await OidcLoopbackLogin.StartDeviceAuthorizationAsync(config);
        Assert.Equal("ABCD-EFGH", device.UserCode);
        Assert.DoesNotContain(device.DeviceCode, device.ToString(), StringComparison.Ordinal);

        OidcStoredTokens deviceTokens = await OidcLoopbackLogin.PollDeviceTokenAsync(
            config, device, pollIntervalOverride: TimeSpan.FromMilliseconds(20), utcNow: () => idp.Clock);
        Assert.Equal("device-pilot-9", deviceTokens.Subject);
        Assert.Equal("rt-device-secret", deviceTokens.RefreshToken);

        // Manual redirect URL fallback
        OidcClientProviderConfig resolved = await OidcLoopbackLogin.ResolveEndpointsAsync(config);
        OidcPkcePair pkce = OidcPkcePair.Generate();
        const string manualRedirect = "http://127.0.0.1:1/callback";
        string authUrl = OidcLoopbackLogin.BuildAuthorizationUrl(resolved, manualRedirect, pkce);
        using var http = new HttpClient(new HttpClientHandler { AllowAutoRedirect = false });
        using HttpResponseMessage authResp = await http.GetAsync(authUrl);
        string pastedRedirectUrl = authResp.Headers.Location!.ToString();

        OidcStoredTokens manualTokens = await OidcLoopbackLogin.ExchangeManualRedirectCodeAsync(
            config, pastedRedirectUrl, pkce, manualRedirect, utcNow: () => idp.Clock);
        Assert.Equal("pilot-sub-1", manualTokens.Subject);

        // Tampered state in pasted URL is rejected.
        string badUrl = pastedRedirectUrl.Replace("state=", "state=evil");
        OidcAuthException stateEx = await Assert.ThrowsAsync<OidcAuthException>(() =>
            OidcLoopbackLogin.ExchangeManualRedirectCodeAsync(config, badUrl, pkce, manualRedirect));
        Assert.Equal("state_mismatch", stateEx.ErrorCode);
    }

    [Fact]
    public void TokenStore_EnforcesUnix0600And0700_AndWipesOnSignOut()
    {
        string tempRoot = Path.Combine(Path.GetTempPath(), $"ironskies_tok_{Guid.NewGuid():N}");
        string authDir = Path.Combine(tempRoot, "auth");
        string filePath = Path.Combine(authDir, "oidc.json");
        try
        {
            var exp = new DateTimeOffset(2026, 12, 26, 13, 0, 0, TimeSpan.Zero);
            var original = new OidcStoredTokens(
                "google", "https://accounts.google.com", "cid-1",
                "hdr.pay.sig", "refresh-secret", exp, "sub-77", "pilot@example.com", "Ace");

            Assert.Null(OidcTokenStore.Load(filePath));
            OidcTokenStore.Save(filePath, original);
            Assert.True(File.Exists(filePath));
            Assert.Empty(Directory.GetFiles(authDir, "*.tmp.*"));

            if (!OperatingSystem.IsWindows())
            {
                Assert.Equal(UnixFileMode.UserRead | UnixFileMode.UserWrite, File.GetUnixFileMode(filePath));
                Assert.Equal(
                    UnixFileMode.UserRead | UnixFileMode.UserWrite | UnixFileMode.UserExecute,
                    File.GetUnixFileMode(authDir));
            }

            OidcStoredTokens? loaded = OidcTokenStore.Load(filePath);
            Assert.Equal(original, loaded);
            Assert.False(loaded!.IsExpiredOrExpiringSoon(exp - TimeSpan.FromMinutes(5)));
            Assert.True(loaded.IsExpiredOrExpiringSoon(exp - TimeSpan.FromSeconds(30)));

            Assert.True(OidcTokenStore.Delete(filePath));
            Assert.False(File.Exists(filePath));
            Assert.False(OidcTokenStore.Delete(filePath));
            Assert.Null(OidcTokenStore.Load(filePath));
        }
        finally
        {
            if (Directory.Exists(tempRoot)) Directory.Delete(tempRoot, recursive: true);
        }
    }

    private sealed class StubHttpHandler : HttpMessageHandler
    {
        private readonly Func<HttpRequestMessage, HttpResponseMessage> _fn;
        public StubHttpHandler(Func<HttpRequestMessage, HttpResponseMessage> fn) => _fn = fn;
        protected override Task<HttpResponseMessage> SendAsync(HttpRequestMessage req, CancellationToken ct) =>
            Task.FromResult(_fn(req));
    }

    [Fact]
    public async Task SecurityHardening_RejectsUnsafeSchemesMissingNonceMalformedJsonAndBadPercentEscapes()
    {
        OidcPkcePair pkce = OidcPkcePair.Generate();

        // Unsafe authorization endpoint schemes rejected before OS.ShellOpen can ever be invoked.
        foreach (string badAuth in new[] { "file:///etc/passwd", "javascript:alert(1)", "http://evil.example/auth" })
        {
            var badCfg = new OidcClientProviderConfig("custom", "Bad", "https://idp.example", ClientId,
                AuthorizationEndpoint: badAuth, TokenEndpoint: "https://idp.example/token");
            OidcAuthException ex = Assert.Throws<OidcAuthException>(() =>
                OidcLoopbackLogin.BuildAuthorizationUrl(badCfg, "http://127.0.0.1:12345/callback", pkce));
            Assert.Equal("invalid_endpoint", ex.ErrorCode);
        }

        // Unsafe verification_uri / verification_uri_complete rejected in StartDeviceAuthorizationAsync.
        var devCfg = new OidcClientProviderConfig("custom", "Dev", "https://idp.example", ClientId,
            AuthorizationEndpoint: "https://idp.example/auth",
            TokenEndpoint: "https://idp.example/token",
            DeviceAuthorizationEndpoint: "https://idp.example/device");
        using (var badVerifyHttp = new HttpClient(new StubHttpHandler(_ => new HttpResponseMessage(HttpStatusCode.OK)
        {
            Content = new StringContent(
                """{"device_code":"d1","user_code":"U1","verification_uri":"file:///tmp/evil"}""",
                Encoding.UTF8, "application/json"),
        })))
        {
            OidcAuthException ex = await Assert.ThrowsAsync<OidcAuthException>(() =>
                OidcLoopbackLogin.StartDeviceAuthorizationAsync(devCfg, badVerifyHttp));
            Assert.Equal("device_auth_invalid", ex.ErrorCode);
        }

        using (var badCompleteHttp = new HttpClient(new StubHttpHandler(_ => new HttpResponseMessage(HttpStatusCode.OK)
        {
            Content = new StringContent(
                """{"device_code":"d1","user_code":"U1","verification_uri":"https://idp.example/v","verification_uri_complete":"cmd://evil"}""",
                Encoding.UTF8, "application/json"),
        })))
        {
            OidcAuthException ex = await Assert.ThrowsAsync<OidcAuthException>(() =>
                OidcLoopbackLogin.StartDeviceAuthorizationAsync(devCfg, badCompleteHttp));
            Assert.Equal("device_auth_invalid", ex.ErrorCode);
        }

        // Missing nonce in ID token during auth-code exchange must fail with nonce_mismatch (OIDC Core §3.1.3.7).
        using var keys = new OidcTestHelper();
        string jwtWithoutNonce = keys.SignRs256(OidcTestHelper.CreateStandardClaims(
            "https://idp.example", "u-1", ClientId, new DateTimeOffset(2026, 12, 26, 12, 0, 0, TimeSpan.Zero)));
        using (var noNonceHttp = new HttpClient(new StubHttpHandler(_ => new HttpResponseMessage(HttpStatusCode.OK)
        {
            Content = new StringContent(
                JsonSerializer.Serialize(new { id_token = jwtWithoutNonce, expires_in = 3600 }),
                Encoding.UTF8, "application/json"),
        })))
        {
            OidcAuthException ex = await Assert.ThrowsAsync<OidcAuthException>(() =>
                OidcLoopbackLogin.ExchangeManualRedirectCodeAsync(
                    devCfg, "auth-code-1", pkce, "http://127.0.0.1:1/callback", noNonceHttp));
            Assert.Equal("nonce_mismatch", ex.ErrorCode);
        }

        // Malformed JSON and non-object JSON in discovery/token responses wrap cleanly into OidcAuthException.
        var discCfg = OidcClientProviderConfig.Custom("https://idp.example", ClientId);
        using (var badJsonHttp = new HttpClient(new StubHttpHandler(_ => new HttpResponseMessage(HttpStatusCode.OK)
        {
            Content = new StringContent("not-json", Encoding.UTF8, "application/json"),
        })))
        {
            OidcAuthException discEx = await Assert.ThrowsAsync<OidcAuthException>(() =>
                OidcLoopbackLogin.ResolveEndpointsAsync(discCfg, badJsonHttp));
            Assert.Equal("discovery_invalid", discEx.ErrorCode);

            OidcAuthException tokEx = await Assert.ThrowsAsync<OidcAuthException>(() =>
                OidcLoopbackLogin.ExchangeManualRedirectCodeAsync(
                    devCfg, "auth-code-1", pkce, "http://127.0.0.1:1/callback", badJsonHttp));
            Assert.Equal("invalid_token_response", tokEx.ErrorCode);
        }

        // Malformed % escape in manual redirect query string throws OidcAuthException (not UriFormatException).
        OidcAuthException pctEx = await Assert.ThrowsAsync<OidcAuthException>(() =>
            OidcLoopbackLogin.ExchangeManualRedirectCodeAsync(
                devCfg, "http://127.0.0.1:1/callback?code=%ZZ&state=abc", pkce, "http://127.0.0.1:1/callback"));
        Assert.Equal("malformed_redirect", pctEx.ErrorCode);

        // Raw malformed % escape sent over TCP to loopback LoginAsync responds HTTP 400 cleanly and throws malformed_callback.
        using var idp = new MockOidcServer(keys);
        OidcClientProviderConfig loopCfg = OidcClientProviderConfig.Custom(idp.BaseUrl, ClientId, "Mock IdP");
        using var browserHttp = new HttpClient(new HttpClientHandler { AllowAutoRedirect = false });
        Task<string> rawStatusTask = Task.FromResult(string.Empty);
        OidcAuthException cbEx = await Assert.ThrowsAsync<OidcAuthException>(() =>
            OidcLoopbackLogin.LoginAsync(
                loopCfg,
                openBrowser: authUrl =>
                {
                    rawStatusTask = Task.Run(async () =>
                    {
                        using HttpResponseMessage authResp = await browserHttp.GetAsync(authUrl);
                        Uri redirect = authResp.Headers.Location!;
                        using var tcp = new TcpClient();
                        await tcp.ConnectAsync(IPAddress.Loopback, redirect.Port);
                        using NetworkStream ns = tcp.GetStream();
                        byte[] rawReq = Encoding.ASCII.GetBytes(
                            $"GET /callback?code=%ZZ&state=abc HTTP/1.1\r\nHost: 127.0.0.1:{redirect.Port}\r\nConnection: close\r\n\r\n");
                        await ns.WriteAsync(rawReq);
                        using var reader = new StreamReader(ns, Encoding.ASCII);
                        return await reader.ReadLineAsync() ?? string.Empty;
                    });
                },
                timeout: TimeSpan.FromSeconds(10),
                utcNow: () => idp.Clock));
        Assert.Equal("malformed_callback", cbEx.ErrorCode);
        string rawStatusLine = await rawStatusTask;
        Assert.Contains("400", rawStatusLine);
    }

    [Fact]
    public void LocalClientConfig_LoadsFlatAndGoogleInstalledJson_AndGatesSecretByClientId()
    {
        string tempDir = Path.Combine(Path.GetTempPath(), $"ironskies-oidc-cfg-{Guid.NewGuid():N}");
        Directory.CreateDirectory(tempDir);
        try
        {
            string flatPath = Path.Combine(tempDir, "flat.json");
            File.WriteAllText(flatPath, "{\"client_id\":\"cid-1\",\"client_secret\":\"sec-1\"}");
            Assert.True(OidcLocalClientConfig.TryLoad(flatPath, out OidcLocalClientConfig? flat));
            Assert.NotNull(flat);
            Assert.Equal("cid-1", flat!.ClientId);
            Assert.Equal("sec-1", flat.ClientSecret);
            Assert.DoesNotContain("sec-1", flat.ToString(), StringComparison.Ordinal);

            Assert.Equal("sec-1", OidcLocalClientConfig.ResolveClientSecretForId("cid-1", null, flat));
            Assert.Equal(string.Empty, OidcLocalClientConfig.ResolveClientSecretForId("other-cid", null, flat));
            Assert.Equal("env-sec", OidcLocalClientConfig.ResolveClientSecretForId("other-cid", "env-sec", flat));

            string googlePath = Path.Combine(tempDir, "google.json");
            File.WriteAllText(
                googlePath,
                "{\"installed\":{\"client_id\":\"123.apps.googleusercontent.com\",\"client_secret\":\"test-secret-val\"}}");
            Assert.True(OidcLocalClientConfig.TryLoad(googlePath, out OidcLocalClientConfig? google));
            Assert.NotNull(google);
            Assert.Equal("123.apps.googleusercontent.com", google!.ClientId);
            Assert.Equal("test-secret-val", google.ClientSecret);

            string badPath = Path.Combine(tempDir, "bad.json");
            File.WriteAllText(badPath, "{invalid");
            Assert.False(OidcLocalClientConfig.TryLoad(badPath, out _));
            Assert.False(OidcLocalClientConfig.TryLoad(Path.Combine(tempDir, "missing.json"), out _));
        }
        finally
        {
            try { Directory.Delete(tempDir, recursive: true); } catch { }
        }
    }

    [Fact]
    public async Task LoopbackLogin_DefersBrowserResponseUntilTokenExchange_AndPreservesErrorDescription()
    {
        using var keys = new OidcTestHelper();
        using var idp = new MockOidcServer(keys) { RequireClientSecret = "desktop-secret-ok" };
        using var browserHttp = new HttpClient(new HttpClientHandler { AllowAutoRedirect = false });

        // Missing client_secret causes /token to reject with invalid_request + error_description.
        // The browser must receive an error page (NOT "Signed in to Iron Skies").
        OidcClientProviderConfig missingSecretCfg = OidcClientProviderConfig.Custom(idp.BaseUrl, ClientId, "Mock IdP");
        HttpStatusCode failStatus = default;
        string? failHtml = null;
        Task failBrowserTask = Task.CompletedTask;

        OidcAuthException failEx = await Assert.ThrowsAsync<OidcAuthException>(() =>
            OidcLoopbackLogin.LoginAsync(
                missingSecretCfg,
                openBrowser: authUrl =>
                {
                    failBrowserTask = Task.Run(async () =>
                    {
                        using HttpResponseMessage authResp = await browserHttp.GetAsync(authUrl);
                        using HttpResponseMessage cbResp = await browserHttp.GetAsync(authResp.Headers.Location!);
                        failStatus = cbResp.StatusCode;
                        failHtml = await cbResp.Content.ReadAsStringAsync();
                    });
                },
                timeout: TimeSpan.FromSeconds(10),
                utcNow: () => idp.Clock));

        await failBrowserTask;
        Assert.Equal(HttpStatusCode.InternalServerError, failStatus);
        Assert.Contains("Sign-in did not complete", failHtml);
        Assert.DoesNotContain("Signed in to Iron Skies", failHtml);
        Assert.Equal("invalid_request", failEx.ErrorCode);
        Assert.Equal("client_secret is missing.", failEx.ErrorDescription);
        Assert.Contains("client_secret is missing.", failEx.Message, StringComparison.Ordinal);

        // With the required client_secret, /token completes BEFORE the browser receives 200 OK.
        OidcClientProviderConfig validCfg = OidcClientProviderConfig.Custom(
            idp.BaseUrl, ClientId, "Mock IdP", clientSecret: "desktop-secret-ok");
        int exchangesObservedAtBrowserReply = 0;
        HttpStatusCode okStatus = default;
        string? okHtml = null;
        Task okBrowserTask = Task.CompletedTask;

        OidcStoredTokens tokens = await OidcLoopbackLogin.LoginAsync(
            validCfg,
            openBrowser: authUrl =>
            {
                okBrowserTask = Task.Run(async () =>
                {
                    using HttpResponseMessage authResp = await browserHttp.GetAsync(authUrl);
                    using HttpResponseMessage cbResp = await browserHttp.GetAsync(authResp.Headers.Location!);
                    exchangesObservedAtBrowserReply = idp.TokenExchangeCount;
                    okStatus = cbResp.StatusCode;
                    okHtml = await cbResp.Content.ReadAsStringAsync();
                });
            },
            timeout: TimeSpan.FromSeconds(10),
            utcNow: () => idp.Clock);

        await okBrowserTask;
        Assert.Equal(1, exchangesObservedAtBrowserReply);
        Assert.Equal(HttpStatusCode.OK, okStatus);
        Assert.Contains("Signed in to Iron Skies", okHtml);
        Assert.Equal("pilot-sub-1", tokens.Subject);
    }

    [Fact]
    public async Task OAuthErrorDescription_SanitizesControlCharsAndCapsLength()
    {
        OidcPkcePair pkce = OidcPkcePair.Generate();
        var cfg = new OidcClientProviderConfig("custom", "Dev", "https://idp.example", ClientId,
            AuthorizationEndpoint: "https://idp.example/auth",
            TokenEndpoint: "https://idp.example/token");

        string longRaw = "line1\r\nline2\t" + new string('x', 260);
        using var errHttp = new HttpClient(new StubHttpHandler(_ => new HttpResponseMessage(HttpStatusCode.BadRequest)
        {
            Content = new StringContent(
                JsonSerializer.Serialize(new { error = "invalid_client", error_description = longRaw }),
                Encoding.UTF8, "application/json"),
        }));

        OidcAuthException tokEx = await Assert.ThrowsAsync<OidcAuthException>(() =>
            OidcLoopbackLogin.ExchangeManualRedirectCodeAsync(
                cfg, "code-1", pkce, "http://127.0.0.1:1/callback", errHttp));
        Assert.Equal("invalid_client", tokEx.ErrorCode);
        Assert.NotNull(tokEx.ErrorDescription);
        Assert.DoesNotContain("\r", tokEx.ErrorDescription, StringComparison.Ordinal);
        Assert.DoesNotContain("\n", tokEx.ErrorDescription, StringComparison.Ordinal);
        Assert.StartsWith("line1 line2 ", tokEx.ErrorDescription, StringComparison.Ordinal);
        Assert.EndsWith("...", tokEx.ErrorDescription, StringComparison.Ordinal);
        Assert.True(tokEx.ErrorDescription!.Length <= 203);

        // Callback / manual redirect query error_description is also preserved.
        OidcAuthException manualEx = await Assert.ThrowsAsync<OidcAuthException>(() =>
            OidcLoopbackLogin.ExchangeManualRedirectCodeAsync(
                cfg,
                "http://127.0.0.1:1/callback?error=access_denied&error_description=User+declined+consent",
                pkce,
                "http://127.0.0.1:1/callback"));
        Assert.Equal("access_denied", manualEx.ErrorCode);
        Assert.Equal("User declined consent", manualEx.ErrorDescription);
    }

    [Fact]
    public async Task StatelessTokenBroker_AllowsSecretlessClientLoginAndRefresh()
    {
        using var keys = new OidcTestHelper();
        using var idp = new MockOidcServer(keys) { RequireClientSecret = "server-side-broker-secret" };
        using var forwardHttp = new HttpClient();

        // Simulate stateless broker: client sends no client_secret; broker injects it server-side and forwards to IdP.
        bool sawSecretFromClient = false;
        using var brokerHttp = new HttpClient(new StubHttpHandler(req =>
        {
            string raw = req.Content!.ReadAsStringAsync().GetAwaiter().GetResult();
            if (raw.Contains("client_secret=", StringComparison.Ordinal)) sawSecretFromClient = true;
            string injected = raw + "&client_secret=server-side-broker-secret";
            using var upstream = new HttpRequestMessage(HttpMethod.Post, idp.BaseUrl + "/token")
            {
                Content = new StringContent(injected, Encoding.UTF8, "application/x-www-form-urlencoded"),
            };
            return forwardHttp.Send(upstream);
        }));

        var cfg = new OidcClientProviderConfig(
            ProviderId: "google",
            DisplayName: "Google",
            Issuer: idp.BaseUrl,
            ClientId: ClientId,
            ClientSecret: string.Empty,
            AuthorizationEndpoint: idp.BaseUrl + "/authorize",
            TokenEndpoint: "https://www.iron-skies.net/oidc-token.php");

        using var browserHttp = new HttpClient(new HttpClientHandler { AllowAutoRedirect = false });
        Task browserTask = Task.CompletedTask;

        OidcStoredTokens tokens = await OidcLoopbackLogin.LoginAsync(
            cfg,
            openBrowser: authUrl =>
            {
                browserTask = Task.Run(async () =>
                {
                    using HttpResponseMessage authResp = await browserHttp.GetAsync(authUrl);
                    using HttpResponseMessage cbResp = await browserHttp.GetAsync(authResp.Headers.Location!);
                    Assert.Equal(HttpStatusCode.OK, cbResp.StatusCode);
                });
            },
            httpClient: brokerHttp,
            timeout: TimeSpan.FromSeconds(10),
            utcNow: () => idp.Clock);

        await browserTask;
        Assert.False(sawSecretFromClient);
        Assert.Equal("pilot-sub-1", tokens.Subject);
        Assert.Equal("rt-initial-secret", tokens.RefreshToken);

        // Silent refresh also succeeds through the broker with no client_secret on the client.
        idp.Clock += TimeSpan.FromMinutes(45);
        OidcStoredTokens refreshed = await OidcLoopbackLogin.RefreshTokensAsync(
            cfg, tokens, httpClient: brokerHttp, utcNow: () => idp.Clock);
        Assert.False(sawSecretFromClient);
        Assert.NotEqual(tokens.IdToken, refreshed.IdToken);
        Assert.Equal("rt-initial-secret", refreshed.RefreshToken);
    }
}
