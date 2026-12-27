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

namespace IronSkies.FlightModel.Net;

/// <summary>Client-side OIDC provider configuration (RFC 8252 PKCE native desktop app).</summary>
public sealed record OidcClientProviderConfig(
    string ProviderId,
    string DisplayName,
    string Issuer,
    string ClientId,
    string ClientSecret = "",
    string AuthorizationEndpoint = "",
    string TokenEndpoint = "",
    string DeviceAuthorizationEndpoint = "",
    string DiscoveryUrl = "",
    string Scopes = "openid email profile")
{
    public const string DefaultScopes = "openid email profile";
    public const string GoogleTokenEndpointUrl = "https://oauth2.googleapis.com/token";
    public const string OfficialGoogleTokenBrokerUrl = "https://www.iron-skies.net/oidc-token.php";

    public static OidcClientProviderConfig GoogleDefault(
        string clientId, string? clientSecret = null, string? tokenEndpoint = null) =>
        new(
            ProviderId: "google",
            DisplayName: "Google",
            Issuer: OidcProviderConfig.GoogleIssuer,
            ClientId: clientId,
            ClientSecret: clientSecret ?? string.Empty,
            AuthorizationEndpoint: "https://accounts.google.com/o/oauth2/v2/auth",
            TokenEndpoint: string.IsNullOrWhiteSpace(tokenEndpoint)
                ? GoogleTokenEndpointUrl
                : tokenEndpoint.Trim(),
            DeviceAuthorizationEndpoint: "https://oauth2.googleapis.com/device/code",
            DiscoveryUrl: OidcProviderConfig.GoogleDiscoveryUrl,
            Scopes: DefaultScopes);

    public static OidcClientProviderConfig Custom(
        string issuer, string clientId, string displayName = "Custom OIDC",
        string? clientSecret = null, string scopes = DefaultScopes) =>
        new(
            ProviderId: "custom",
            DisplayName: displayName,
            Issuer: issuer,
            ClientId: clientId,
            ClientSecret: clientSecret ?? string.Empty,
            DiscoveryUrl: OidcTokenValidator.NormalizeIssuer(issuer) + "/.well-known/openid-configuration",
            Scopes: scopes);
}

/// <summary>RFC 7636 PKCE (S256) challenge pair plus random OIDC state and nonce.</summary>
public sealed record OidcPkcePair(string CodeVerifier, string CodeChallenge, string State, string Nonce)
{
    public static OidcPkcePair Generate()
    {
        string verifier = OidcBase64Url.Encode(RandomNumberGenerator.GetBytes(32));
        string challenge = OidcBase64Url.Encode(SHA256.HashData(Encoding.ASCII.GetBytes(verifier)));
        string state = OidcBase64Url.Encode(RandomNumberGenerator.GetBytes(24));
        string nonce = OidcBase64Url.Encode(RandomNumberGenerator.GetBytes(24));
        return new OidcPkcePair(verifier, challenge, state, nonce);
    }

    public override string ToString() => "OidcPkcePair([REDACTED])";
}

/// <summary>Locally persisted client OIDC tokens. RefreshToken never crosses the game wire.</summary>
public sealed record OidcStoredTokens(
    string ProviderId,
    string Issuer,
    string ClientId,
    string IdToken,
    string? RefreshToken,
    DateTimeOffset ExpiresAtUtc,
    string Subject,
    string? Email,
    string? DisplayName)
{
    public bool IsExpiredOrExpiringSoon(DateTimeOffset utcNow, TimeSpan? margin = null) =>
        utcNow >= ExpiresAtUtc - (margin ?? TimeSpan.FromSeconds(60));

    public override string ToString() =>
        $"OidcStoredTokens(ProviderId={ProviderId}, Issuer={Issuer}, Subject={Subject}, IdToken=[REDACTED], RefreshToken=[REDACTED], ExpiresAtUtc={ExpiresAtUtc:O})";
}

/// <summary>RFC 8628 Device Authorization Grant start response.</summary>
public sealed record OidcDeviceCodeResponse(
    string DeviceCode,
    string UserCode,
    string VerificationUri,
    string? VerificationUriComplete,
    int ExpiresInSeconds,
    int IntervalSeconds)
{
    public override string ToString() =>
        $"OidcDeviceCodeResponse(UserCode={UserCode}, VerificationUri={VerificationUri}, DeviceCode=[REDACTED])";
}

/// <summary>Exception thrown on OIDC client sign-in, refresh, or device-code failure (never embeds secrets).</summary>
public sealed class OidcAuthException : Exception
{
    public string ErrorCode { get; }
    public string? ErrorDescription { get; }
    public OidcAuthException(string errorCode, string message, string? errorDescription = null) : base(message)
    {
        ErrorCode = errorCode;
        ErrorDescription = string.IsNullOrWhiteSpace(errorDescription) ? null : errorDescription;
    }
}

/// <summary>
/// Engine-free RFC 8252 loopback PKCE login, token refresh, RFC 8628 device-code flow,
/// and manual redirect-code fallback (ADR-0062 / Spec 0126).
/// </summary>
public static class OidcLoopbackLogin
{
    private const int MaxHttpResponseBytes = 256 * 1024;
    private const string SuccessHtml =
        "<!DOCTYPE html><html lang=\"en\"><head><meta charset=\"utf-8\"><title>Iron Skies</title></head>"
        + "<body><p>Signed in to Iron Skies &#8212; you may close this tab.</p></body></html>";
    private const string ErrorHtml =
        "<!DOCTYPE html><html lang=\"en\"><head><meta charset=\"utf-8\"><title>Iron Skies</title></head>"
        + "<body><p>Sign-in did not complete &#8212; you may close this tab and try again.</p></body></html>";

    public static async Task<OidcClientProviderConfig> ResolveEndpointsAsync(
        OidcClientProviderConfig config,
        HttpClient? httpClient = null,
        CancellationToken ct = default,
        bool requireDeviceEndpoint = false)
    {
        ArgumentNullException.ThrowIfNull(config);
        bool hasBase = !string.IsNullOrWhiteSpace(config.AuthorizationEndpoint)
            && !string.IsNullOrWhiteSpace(config.TokenEndpoint);
        if (hasBase && (!requireDeviceEndpoint || !string.IsNullOrWhiteSpace(config.DeviceAuthorizationEndpoint)))
            return config;

        string discoveryUrl = !string.IsNullOrWhiteSpace(config.DiscoveryUrl)
            ? config.DiscoveryUrl
            : OidcTokenValidator.NormalizeIssuer(config.Issuer) + "/.well-known/openid-configuration";
        if (!Uri.TryCreate(discoveryUrl, UriKind.Absolute, out Uri? uri) || !OidcTokenValidator.IsAllowedHttpUri(uri))
            throw new OidcAuthException("invalid_discovery_url", "Invalid OIDC discovery URL.");

        using HttpClient? owned = httpClient is null ? CreateDefaultHttpClient() : null;
        using var req = new HttpRequestMessage(HttpMethod.Get, uri);
        req.Headers.UserAgent.TryParseAdd(OidcTokenValidator.UserAgent);
        using HttpResponseMessage resp = await (httpClient ?? owned!)
            .SendAsync(req, HttpCompletionOption.ResponseHeadersRead, ct).ConfigureAwait(false);
        if (!resp.IsSuccessStatusCode)
            throw new OidcAuthException("discovery_failed", $"OIDC discovery failed (HTTP {(int)resp.StatusCode}).");

        string body = await OidcJwksCache.ReadBoundedUtf8Async(resp.Content, MaxHttpResponseBytes, ct).ConfigureAwait(false);
        using JsonDocument doc = ParseJsonObject(body, "discovery_invalid", "OIDC discovery document must be a JSON object.");
        JsonElement root = doc.RootElement;
        if (root.TryGetProperty("issuer", out JsonElement issEl) && issEl.ValueKind == JsonValueKind.String
            && !OidcTokenValidator.IssuerMatches(config.Issuer, issEl.GetString()))
            throw new OidcAuthException("issuer_mismatch", "OIDC discovery issuer does not match configuration.");

        return config with
        {
            AuthorizationEndpoint = NonEmptyOr(config.AuthorizationEndpoint, GetStr(root, "authorization_endpoint")),
            TokenEndpoint = NonEmptyOr(config.TokenEndpoint, GetStr(root, "token_endpoint")),
            DeviceAuthorizationEndpoint = NonEmptyOr(
                config.DeviceAuthorizationEndpoint, GetStr(root, "device_authorization_endpoint")),
        };
    }

    public static string BuildAuthorizationUrl(OidcClientProviderConfig config, string redirectUri, OidcPkcePair pkce)
    {
        ArgumentNullException.ThrowIfNull(config);
        ArgumentNullException.ThrowIfNull(pkce);
        if (string.IsNullOrWhiteSpace(config.AuthorizationEndpoint))
            throw new OidcAuthException("missing_endpoint", "AuthorizationEndpoint is not configured.");
        if (!Uri.TryCreate(config.AuthorizationEndpoint, UriKind.Absolute, out Uri? authUri)
            || !OidcTokenValidator.IsAllowedHttpUri(authUri))
            throw new OidcAuthException("invalid_endpoint", "AuthorizationEndpoint must use HTTPS or loopback HTTP.");

        string scopes = NonEmptyOr(config.Scopes, OidcClientProviderConfig.DefaultScopes);
        var pairs = new List<(string K, string V)>
        {
            ("response_type", "code"), ("client_id", config.ClientId), ("redirect_uri", redirectUri),
            ("scope", scopes), ("code_challenge", pkce.CodeChallenge), ("code_challenge_method", "S256"),
            ("state", pkce.State), ("nonce", pkce.Nonce),
        };
        if (OidcTokenValidator.IssuerMatches(OidcProviderConfig.GoogleIssuer, config.Issuer))
            pairs.Add(("access_type", "offline"));

        var sb = new StringBuilder(config.AuthorizationEndpoint);
        sb.Append(config.AuthorizationEndpoint.Contains('?', StringComparison.Ordinal) ? '&' : '?');
        for (int i = 0; i < pairs.Count; i++)
        {
            if (i > 0) sb.Append('&');
            sb.Append(Uri.EscapeDataString(pairs[i].K)).Append('=').Append(Uri.EscapeDataString(pairs[i].V));
        }

        return sb.ToString();
    }

    public static async Task<OidcStoredTokens> LoginAsync(
        OidcClientProviderConfig config,
        Action<string> openBrowser,
        HttpClient? httpClient = null,
        TimeSpan? timeout = null,
        Func<DateTimeOffset>? utcNow = null,
        CancellationToken ct = default)
    {
        ArgumentNullException.ThrowIfNull(config);
        ArgumentNullException.ThrowIfNull(openBrowser);
        OidcClientProviderConfig resolved = await ResolveEndpointsAsync(config, httpClient, ct).ConfigureAwait(false);
        OidcPkcePair pkce = OidcPkcePair.Generate();

        using HttpListener listener = StartLoopbackListener(out string redirectUri);
        openBrowser(BuildAuthorizationUrl(resolved, redirectUri, pkce));

        using var timeoutCts = CancellationTokenSource.CreateLinkedTokenSource(ct);
        timeoutCts.CancelAfter(timeout ?? TimeSpan.FromMinutes(5));
        using CancellationTokenRegistration _ = timeoutCts.Token.Register(() =>
        {
            try { listener.Stop(); } catch { }
        });

        HttpListenerContext callbackContext;
        string code;
        while (true)
        {
            HttpListenerContext context;
            try { context = await listener.GetContextAsync().ConfigureAwait(false); }
            catch (Exception ex) when (ex is HttpListenerException or ObjectDisposedException)
            {
                if (ct.IsCancellationRequested) throw new OperationCanceledException("OIDC login cancelled.", ct);
                throw new OidcAuthException("login_timeout", "Timed out waiting for browser sign-in callback.");
            }

            string path = context.Request.Url?.AbsolutePath ?? string.Empty;
            if (!string.Equals(path, "/callback", StringComparison.Ordinal)
                && !string.Equals(path, "/callback/", StringComparison.Ordinal))
            {
                await WriteStaticHtmlAsync(context.Response, 404, ErrorHtml).ConfigureAwait(false);
                continue;
            }

            string? rawQuery = ExtractRawQuery(context.Request.RawUrl) ?? context.Request.Url?.Query;
            if (!TryParseQueryString(rawQuery, out Dictionary<string, string> query))
            {
                await WriteStaticHtmlAsync(context.Response, 400, ErrorHtml).ConfigureAwait(false);
                throw new OidcAuthException("malformed_callback", "Malformed query string in OIDC callback.");
            }
            if (query.TryGetValue("error", out string? oauthErr) && !string.IsNullOrEmpty(oauthErr))
            {
                await WriteStaticHtmlAsync(context.Response, 400, ErrorHtml).ConfigureAwait(false);
                query.TryGetValue("error_description", out string? rawErrDesc);
                string? errDesc = SanitizeErrorDescription(rawErrDesc);
                string msg = errDesc is not null
                    ? $"OIDC provider returned error '{oauthErr}' ({errDesc})."
                    : $"OIDC provider returned error '{oauthErr}'.";
                throw new OidcAuthException(oauthErr, msg, errDesc);
            }

            if (!query.TryGetValue("state", out string? returnedState) || !FixedTimeEqualsUtf8(returnedState, pkce.State))
            {
                await WriteStaticHtmlAsync(context.Response, 400, ErrorHtml).ConfigureAwait(false);
                throw new OidcAuthException("state_mismatch", "OIDC callback state mismatch.");
            }

            if (!query.TryGetValue("code", out string? authCode) || string.IsNullOrWhiteSpace(authCode))
            {
                await WriteStaticHtmlAsync(context.Response, 400, ErrorHtml).ConfigureAwait(false);
                throw new OidcAuthException("missing_code", "OIDC callback missing authorization code.");
            }

            callbackContext = context;
            code = authCode;
            break;
        }

        try
        {
            OidcStoredTokens tokens = await ExchangeCodeAsync(
                resolved, code, pkce, redirectUri, httpClient, utcNow, ct).ConfigureAwait(false);
            await TryWriteStaticHtmlAsync(callbackContext.Response, 200, SuccessHtml).ConfigureAwait(false);
            return tokens;
        }
        catch
        {
            await TryWriteStaticHtmlAsync(callbackContext.Response, 500, ErrorHtml).ConfigureAwait(false);
            throw;
        }
    }

    public static async Task<OidcStoredTokens> ExchangeManualRedirectCodeAsync(
        OidcClientProviderConfig config,
        string codeOrRedirectUrl,
        OidcPkcePair pkce,
        string redirectUri,
        HttpClient? httpClient = null,
        Func<DateTimeOffset>? utcNow = null,
        CancellationToken ct = default)
    {
        ArgumentNullException.ThrowIfNull(config);
        ArgumentNullException.ThrowIfNull(pkce);
        if (string.IsNullOrWhiteSpace(codeOrRedirectUrl))
            throw new OidcAuthException("missing_code", "Authorization code is required.");

        string code = codeOrRedirectUrl.Trim();
        if (Uri.TryCreate(code, UriKind.Absolute, out Uri? parsedUri) && !string.IsNullOrEmpty(parsedUri.Query))
        {
            string? rawQuery = ExtractRawQuery(code) ?? parsedUri.Query;
            if (!TryParseQueryString(rawQuery, out Dictionary<string, string> query))
                throw new OidcAuthException("malformed_redirect", "Malformed query string in redirect URL.");
            if (query.TryGetValue("error", out string? oauthErr) && !string.IsNullOrEmpty(oauthErr))
            {
                query.TryGetValue("error_description", out string? rawErrDesc);
                string? errDesc = SanitizeErrorDescription(rawErrDesc);
                string msg = errDesc is not null
                    ? $"OIDC redirect contained error '{oauthErr}' ({errDesc})."
                    : $"OIDC redirect contained error '{oauthErr}'.";
                throw new OidcAuthException(oauthErr, msg, errDesc);
            }
            if (query.TryGetValue("state", out string? state) && !FixedTimeEqualsUtf8(state, pkce.State))
                throw new OidcAuthException("state_mismatch", "Manual redirect state mismatch.");
            if (!query.TryGetValue("code", out string? extracted) || string.IsNullOrWhiteSpace(extracted))
                throw new OidcAuthException("missing_code", "Redirect URL does not contain a code parameter.");
            code = extracted;
        }

        OidcClientProviderConfig resolved = await ResolveEndpointsAsync(config, httpClient, ct).ConfigureAwait(false);
        return await ExchangeCodeAsync(resolved, code, pkce, redirectUri, httpClient, utcNow, ct).ConfigureAwait(false);
    }

    public static async Task<OidcStoredTokens> RefreshTokensAsync(
        OidcClientProviderConfig config,
        OidcStoredTokens existing,
        HttpClient? httpClient = null,
        Func<DateTimeOffset>? utcNow = null,
        CancellationToken ct = default)
    {
        ArgumentNullException.ThrowIfNull(config);
        ArgumentNullException.ThrowIfNull(existing);
        if (string.IsNullOrWhiteSpace(existing.RefreshToken))
            throw new OidcAuthException("missing_refresh_token", "No refresh token available.");

        OidcClientProviderConfig resolved = await ResolveEndpointsAsync(config, httpClient, ct).ConfigureAwait(false);
        var form = new List<KeyValuePair<string, string>>
        {
            new("grant_type", "refresh_token"),
            new("client_id", resolved.ClientId),
            new("refresh_token", existing.RefreshToken),
        };
        AddOptionalSecret(form, resolved);
        return await PostTokenEndpointAsync(
            resolved, form, expectedNonce: null, existingRefreshToken: existing.RefreshToken, httpClient, utcNow, ct)
            .ConfigureAwait(false);
    }

    public static async Task<OidcDeviceCodeResponse> StartDeviceAuthorizationAsync(
        OidcClientProviderConfig config, HttpClient? httpClient = null, CancellationToken ct = default)
    {
        ArgumentNullException.ThrowIfNull(config);
        OidcClientProviderConfig resolved = await ResolveEndpointsAsync(
            config, httpClient, ct, requireDeviceEndpoint: true).ConfigureAwait(false);

        var form = new List<KeyValuePair<string, string>>
        {
            new("client_id", resolved.ClientId),
            new("scope", NonEmptyOr(resolved.Scopes, OidcClientProviderConfig.DefaultScopes)),
        };
        AddOptionalSecret(form, resolved);

        (HttpStatusCode status, string body) = await SendFormPostAsync(
            resolved.DeviceAuthorizationEndpoint, "missing_device_endpoint", form, httpClient, ct).ConfigureAwait(false);
        if ((int)status is < 200 or >= 300)
        {
            (string? oauthErr, string? errDesc) = ExtractOAuthErrorDetails(body);
            string errCode = oauthErr ?? "device_auth_failed";
            string msg = errDesc is not null
                ? $"Device authorization failed ({errCode}: {errDesc}, HTTP {(int)status})."
                : $"Device authorization failed (HTTP {(int)status}).";
            throw new OidcAuthException(errCode, msg, errDesc);
        }

        using JsonDocument doc = ParseJsonObject(body, "device_auth_invalid", "Device authorization response must be a JSON object.");
        JsonElement root = doc.RootElement;
        string? deviceCode = GetStr(root, "device_code");
        string? userCode = GetStr(root, "user_code");
        string? verificationUri = GetStr(root, "verification_uri") ?? GetStr(root, "verification_url");
        if (string.IsNullOrWhiteSpace(deviceCode) || string.IsNullOrWhiteSpace(userCode)
            || string.IsNullOrWhiteSpace(verificationUri)
            || !Uri.TryCreate(verificationUri, UriKind.Absolute, out Uri? verifyUri)
            || !OidcTokenValidator.IsAllowedHttpUri(verifyUri))
            throw new OidcAuthException("device_auth_invalid", "Incomplete or invalid device authorization response.");

        string? verificationComplete = GetStr(root, "verification_uri_complete");
        if (!string.IsNullOrEmpty(verificationComplete)
            && (!Uri.TryCreate(verificationComplete, UriKind.Absolute, out Uri? completeUri)
                || !OidcTokenValidator.IsAllowedHttpUri(completeUri)))
            throw new OidcAuthException("device_auth_invalid", "Invalid verification_uri_complete scheme.");

        int expiresIn = root.TryGetProperty("expires_in", out JsonElement eEl) && eEl.TryGetInt32(out int e) && e > 0 ? e : 600;
        int interval = root.TryGetProperty("interval", out JsonElement iEl) && iEl.TryGetInt32(out int iv) && iv > 0 ? iv : 5;
        return new OidcDeviceCodeResponse(
            deviceCode, userCode, verificationUri, verificationComplete, expiresIn, interval);
    }

    public static async Task<OidcStoredTokens> PollDeviceTokenAsync(
        OidcClientProviderConfig config,
        OidcDeviceCodeResponse deviceCode,
        HttpClient? httpClient = null,
        TimeSpan? pollIntervalOverride = null,
        Func<DateTimeOffset>? utcNow = null,
        CancellationToken ct = default)
    {
        ArgumentNullException.ThrowIfNull(config);
        ArgumentNullException.ThrowIfNull(deviceCode);
        OidcClientProviderConfig resolved = await ResolveEndpointsAsync(config, httpClient, ct).ConfigureAwait(false);
        Func<DateTimeOffset> clock = utcNow ?? (() => DateTimeOffset.UtcNow);
        DateTimeOffset deadline = clock() + TimeSpan.FromSeconds(System.Math.Max(1, deviceCode.ExpiresInSeconds));
        TimeSpan interval = pollIntervalOverride ?? TimeSpan.FromSeconds(System.Math.Max(1, deviceCode.IntervalSeconds));

        while (true)
        {
            ct.ThrowIfCancellationRequested();
            if (clock() >= deadline)
                throw new OidcAuthException("expired_token", "Device authorization expired.");

            var form = new List<KeyValuePair<string, string>>
            {
                new("grant_type", "urn:ietf:params:oauth:grant-type:device_code"),
                new("client_id", resolved.ClientId),
                new("device_code", deviceCode.DeviceCode),
            };
            AddOptionalSecret(form, resolved);

            (HttpStatusCode status, string body) = await SendFormPostAsync(
                resolved.TokenEndpoint, "missing_token_endpoint", form, httpClient, ct).ConfigureAwait(false);
            if ((int)status is >= 200 and < 300)
                return ParseTokenResponse(resolved, body, expectedNonce: null, existingRefreshToken: null, clock());

            (string? oauthErr, string? errDesc) = ExtractOAuthErrorDetails(body);
            string errCode = oauthErr ?? "token_error";
            if (string.Equals(errCode, "authorization_pending", StringComparison.Ordinal))
            {
                await Task.Delay(interval, ct).ConfigureAwait(false);
                continue;
            }

            if (string.Equals(errCode, "slow_down", StringComparison.Ordinal))
            {
                interval += pollIntervalOverride ?? TimeSpan.FromSeconds(5);
                await Task.Delay(interval, ct).ConfigureAwait(false);
                continue;
            }

            string msg = errDesc is not null
                ? $"Device token exchange failed ({errCode}: {errDesc})."
                : $"Device token exchange failed ({errCode}).";
            throw new OidcAuthException(errCode, msg, errDesc);
        }
    }

    private static Task<OidcStoredTokens> ExchangeCodeAsync(
        OidcClientProviderConfig resolved, string code, OidcPkcePair pkce, string redirectUri,
        HttpClient? httpClient, Func<DateTimeOffset>? utcNow, CancellationToken ct)
    {
        var form = new List<KeyValuePair<string, string>>
        {
            new("grant_type", "authorization_code"),
            new("client_id", resolved.ClientId),
            new("code", code),
            new("redirect_uri", redirectUri),
            new("code_verifier", pkce.CodeVerifier),
        };
        AddOptionalSecret(form, resolved);
        return PostTokenEndpointAsync(resolved, form, pkce.Nonce, existingRefreshToken: null, httpClient, utcNow, ct);
    }

    private static async Task<OidcStoredTokens> PostTokenEndpointAsync(
        OidcClientProviderConfig resolved, List<KeyValuePair<string, string>> form,
        string? expectedNonce, string? existingRefreshToken,
        HttpClient? httpClient, Func<DateTimeOffset>? utcNow, CancellationToken ct)
    {
        (HttpStatusCode status, string body) = await SendFormPostAsync(
            resolved.TokenEndpoint, "missing_token_endpoint", form, httpClient, ct).ConfigureAwait(false);
        if ((int)status is < 200 or >= 300)
        {
            (string? oauthErr, string? errDesc) = ExtractOAuthErrorDetails(body);
            string errCode = oauthErr ?? $"http_{(int)status}";
            string msg = errDesc is not null
                ? $"Token endpoint error ({errCode}: {errDesc})."
                : $"Token endpoint error ({errCode}).";
            throw new OidcAuthException(errCode, msg, errDesc);
        }

        DateTimeOffset now = (utcNow ?? (() => DateTimeOffset.UtcNow))();
        return ParseTokenResponse(resolved, body, expectedNonce, existingRefreshToken, now);
    }

    private static async Task<(HttpStatusCode Status, string Body)> SendFormPostAsync(
        string endpoint, string missingCode, List<KeyValuePair<string, string>> form,
        HttpClient? httpClient, CancellationToken ct)
    {
        if (string.IsNullOrWhiteSpace(endpoint) || !Uri.TryCreate(endpoint, UriKind.Absolute, out Uri? uri)
            || !OidcTokenValidator.IsAllowedHttpUri(uri))
            throw new OidcAuthException(missingCode, $"Invalid OIDC endpoint ({missingCode}).");

        using HttpClient? owned = httpClient is null ? CreateDefaultHttpClient() : null;
        using var req = new HttpRequestMessage(HttpMethod.Post, uri) { Content = new FormUrlEncodedContent(form) };
        req.Headers.UserAgent.TryParseAdd(OidcTokenValidator.UserAgent);
        using HttpResponseMessage resp = await (httpClient ?? owned!)
            .SendAsync(req, HttpCompletionOption.ResponseHeadersRead, ct).ConfigureAwait(false);
        string body = await OidcJwksCache.ReadBoundedUtf8Async(resp.Content, MaxHttpResponseBytes, ct).ConfigureAwait(false);
        return (resp.StatusCode, body);
    }

    private static OidcStoredTokens ParseTokenResponse(
        OidcClientProviderConfig config, string json, string? expectedNonce,
        string? existingRefreshToken, DateTimeOffset now)
    {
        using JsonDocument doc = ParseJsonObject(json, "invalid_token_response", "Token response must be a JSON object.");
        JsonElement root = doc.RootElement;
        string? idToken = GetStr(root, "id_token");
        if (string.IsNullOrWhiteSpace(idToken))
            throw new OidcAuthException("missing_id_token", "Token response did not include an id_token.");

        string? refreshToken = GetStr(root, "refresh_token");
        if (string.IsNullOrWhiteSpace(refreshToken)) refreshToken = existingRefreshToken;
        int expiresIn = root.TryGetProperty("expires_in", out JsonElement expEl) && expEl.TryGetInt32(out int s) && s > 0
            ? s : 3600;

        (string sub, string? email, string? displayName, DateTimeOffset? jwtExp, string? jwtNonce) =
            ExtractIdTokenMetadata(idToken);
        if (!string.IsNullOrEmpty(expectedNonce) && !FixedTimeEqualsUtf8(jwtNonce, expectedNonce))
            throw new OidcAuthException("nonce_mismatch", "ID token nonce mismatch.");

        return new OidcStoredTokens(
            config.ProviderId, OidcTokenValidator.NormalizeIssuer(config.Issuer), config.ClientId,
            idToken, refreshToken, jwtExp ?? (now + TimeSpan.FromSeconds(expiresIn)), sub, email, displayName);
    }

    private static (string Sub, string? Email, string? DisplayName, DateTimeOffset? Exp, string? Nonce)
        ExtractIdTokenMetadata(string idToken)
    {
        int dot1 = idToken.IndexOf('.');
        int dot2 = dot1 > 0 ? idToken.IndexOf('.', dot1 + 1) : -1;
        if (dot1 <= 0 || dot2 <= dot1 + 1 || dot2 >= idToken.Length - 1 || idToken.IndexOf('.', dot2 + 1) >= 0
            || !OidcBase64Url.TryDecode(idToken[(dot1 + 1)..dot2], out byte[] payloadBytes))
            throw new OidcAuthException("malformed_id_token", "Provider returned a malformed ID token.");

        using JsonDocument doc = ParseJsonObject(payloadBytes, "malformed_id_token", "ID token payload must be a JSON object.");
        JsonElement claims = doc.RootElement;
        DateTimeOffset? exp = null;
        if (claims.TryGetProperty("exp", out JsonElement expEl) && expEl.TryGetInt64(out long expUnix))
        {
            try { exp = DateTimeOffset.FromUnixTimeSeconds(expUnix); } catch (ArgumentOutOfRangeException) { }
        }

        return (
            GetStr(claims, "sub") ?? string.Empty,
            GetStr(claims, "email"),
            GetStr(claims, "given_name") ?? GetStr(claims, "name") ?? GetStr(claims, "preferred_username"),
            exp,
            GetStr(claims, "nonce"));
    }

    private static HttpListener StartLoopbackListener(out string redirectUri)
    {
        for (int attempt = 0; attempt < 5; attempt++)
        {
            int port = PickFreeLoopbackPort();
            var listener = new HttpListener();
            listener.Prefixes.Add(string.Create(CultureInfo.InvariantCulture, $"http://127.0.0.1:{port}/callback/"));
            try
            {
                listener.Start();
                redirectUri = string.Create(CultureInfo.InvariantCulture, $"http://127.0.0.1:{port}/callback");
                return listener;
            }
            catch (HttpListenerException) { listener.Close(); }
        }

        throw new OidcAuthException("loopback_bind_failed", "Could not bind an ephemeral loopback port.");
    }

    private static int PickFreeLoopbackPort()
    {
        using var tcp = new TcpListener(IPAddress.Loopback, 0);
        tcp.Start();
        int port = ((IPEndPoint)tcp.LocalEndpoint).Port;
        tcp.Stop();
        return port;
    }

    private static async Task TryWriteStaticHtmlAsync(HttpListenerResponse response, int statusCode, string html)
    {
        try
        {
            await WriteStaticHtmlAsync(response, statusCode, html).ConfigureAwait(false);
        }
        catch (Exception ex) when (ex is HttpListenerException or IOException or ObjectDisposedException or InvalidOperationException)
        {
            // Browser tab closed or listener stopped before response could be delivered.
        }
    }

    private static async Task WriteStaticHtmlAsync(HttpListenerResponse response, int statusCode, string html)
    {
        byte[] body = Encoding.UTF8.GetBytes(html);
        response.StatusCode = statusCode;
        response.ContentType = "text/html; charset=utf-8";
        response.Headers["Content-Security-Policy"] = "default-src 'none'";
        response.Headers["X-Content-Type-Options"] = "nosniff";
        response.Headers["Cache-Control"] = "no-store";
        response.ContentLength64 = body.Length;
        await response.OutputStream.WriteAsync(body).ConfigureAwait(false);
        response.Close();
    }

    private static string? ExtractRawQuery(string? rawUrl)
    {
        if (string.IsNullOrEmpty(rawUrl)) return null;
        int q = rawUrl.IndexOf('?');
        if (q < 0) return null;
        int hash = rawUrl.IndexOf('#', q + 1);
        return hash >= 0 ? rawUrl[q..hash] : rawUrl[q..];
    }

    private static bool TryParseQueryString(string? query, out Dictionary<string, string> result)
    {
        result = new Dictionary<string, string>(StringComparer.Ordinal);
        if (string.IsNullOrEmpty(query)) return true;
        string trimmed = query[0] == '?' ? query[1..] : query;
        try
        {
            foreach (string part in trimmed.Split('&', StringSplitOptions.RemoveEmptyEntries))
            {
                if (HasMalformedPercentEscape(part))
                {
                    result.Clear();
                    return false;
                }

                int eq = part.IndexOf('=');
                if (eq < 0) result[Uri.UnescapeDataString(part.Replace('+', ' '))] = string.Empty;
                else result[Uri.UnescapeDataString(part[..eq].Replace('+', ' '))] =
                    Uri.UnescapeDataString(part[(eq + 1)..].Replace('+', ' '));
            }

            return true;
        }
        catch (UriFormatException)
        {
            result.Clear();
            return false;
        }
    }

    private static bool HasMalformedPercentEscape(string s)
    {
        for (int i = 0; i < s.Length; i++)
        {
            if (s[i] == '%')
            {
                if (i + 2 >= s.Length || !Uri.IsHexDigit(s[i + 1]) || !Uri.IsHexDigit(s[i + 2]))
                    return true;
                i += 2;
            }
        }

        return false;
    }

    private static JsonDocument ParseJsonObject(string json, string errorCode, string message)
    {
        try
        {
            JsonDocument doc = JsonDocument.Parse(json);
            if (doc.RootElement.ValueKind != JsonValueKind.Object)
            {
                doc.Dispose();
                throw new OidcAuthException(errorCode, message);
            }

            return doc;
        }
        catch (JsonException)
        {
            throw new OidcAuthException(errorCode, message);
        }
    }

    private static JsonDocument ParseJsonObject(byte[] utf8, string errorCode, string message)
    {
        try
        {
            JsonDocument doc = JsonDocument.Parse(utf8);
            if (doc.RootElement.ValueKind != JsonValueKind.Object)
            {
                doc.Dispose();
                throw new OidcAuthException(errorCode, message);
            }

            return doc;
        }
        catch (JsonException)
        {
            throw new OidcAuthException(errorCode, message);
        }
    }

    private static void AddOptionalSecret(List<KeyValuePair<string, string>> form, OidcClientProviderConfig cfg)
    {
        if (!string.IsNullOrEmpty(cfg.ClientSecret)) form.Add(new("client_secret", cfg.ClientSecret));
    }

    private static (string? Error, string? Description) ExtractOAuthErrorDetails(string json)
    {
        try
        {
            using JsonDocument doc = JsonDocument.Parse(json);
            if (doc.RootElement.ValueKind != JsonValueKind.Object) return (null, null);
            return (
                GetStr(doc.RootElement, "error"),
                SanitizeErrorDescription(GetStr(doc.RootElement, "error_description")));
        }
        catch (JsonException) { return (null, null); }
    }

    private static string? SanitizeErrorDescription(string? raw)
    {
        if (string.IsNullOrWhiteSpace(raw)) return null;
        const int MaxLen = 200;
        var sb = new StringBuilder(System.Math.Min(raw.Length, MaxLen + 3));
        bool lastSpace = false;
        foreach (char c in raw.Trim())
        {
            char mapped = c < 0x20 || c == 0x7F ? ' ' : c;
            if (mapped == ' ')
            {
                if (lastSpace) continue;
                lastSpace = true;
            }
            else
            {
                lastSpace = false;
            }

            if (sb.Length >= MaxLen)
            {
                sb.Append("...");
                break;
            }

            sb.Append(mapped);
        }

        string cleaned = sb.ToString().Trim();
        return cleaned.Length == 0 ? null : cleaned;
    }

    private static bool FixedTimeEqualsUtf8(string? a, string? b) =>
        a is not null && b is not null
        && CryptographicOperations.FixedTimeEquals(Encoding.UTF8.GetBytes(a), Encoding.UTF8.GetBytes(b));

    private static HttpClient CreateDefaultHttpClient()
    {
        var client = new HttpClient { Timeout = TimeSpan.FromSeconds(15) };
        client.DefaultRequestHeaders.UserAgent.ParseAdd(OidcTokenValidator.UserAgent);
        return client;
    }

    private static string NonEmptyOr(string? preferred, string? fallback) =>
        !string.IsNullOrWhiteSpace(preferred) ? preferred : (fallback ?? string.Empty);

    private static string? GetStr(JsonElement obj, string name) =>
        obj.TryGetProperty(name, out JsonElement el) && el.ValueKind == JsonValueKind.String ? el.GetString() : null;
}

/// <summary>
/// Atomic local persistence for <see cref="OidcStoredTokens"/> enforcing Unix 0600 file mode
/// and 0700 parent directory mode, with wipe-on-delete sign-out (ADR-0062).
/// </summary>
public static class OidcTokenStore
{
    public static void Save(string path, OidcStoredTokens tokens)
    {
        ArgumentException.ThrowIfNullOrWhiteSpace(path);
        ArgumentNullException.ThrowIfNull(tokens);
        using var ms = new MemoryStream();
        using (var w = new Utf8JsonWriter(ms, new JsonWriterOptions { Indented = true }))
        {
            w.WriteStartObject();
            w.WriteNumber("version", 1);
            w.WriteString("providerId", tokens.ProviderId);
            w.WriteString("issuer", tokens.Issuer);
            w.WriteString("clientId", tokens.ClientId);
            w.WriteString("idToken", tokens.IdToken);
            if (!string.IsNullOrEmpty(tokens.RefreshToken)) w.WriteString("refreshToken", tokens.RefreshToken);
            w.WriteNumber("expiresAtUnixSeconds", tokens.ExpiresAtUtc.ToUnixTimeSeconds());
            w.WriteString("subject", tokens.Subject);
            if (!string.IsNullOrEmpty(tokens.Email)) w.WriteString("email", tokens.Email);
            if (!string.IsNullOrEmpty(tokens.DisplayName)) w.WriteString("displayName", tokens.DisplayName);
            w.WriteEndObject();
        }

        OidcAccessStore.WriteAtomicSecretFile(path, Encoding.UTF8.GetString(ms.ToArray()) + "\n", restrictParentDir: true);
    }

    public static OidcStoredTokens? Load(string path) => TryLoad(path, out OidcStoredTokens? tokens) ? tokens : null;

    public static bool TryLoad(string path, out OidcStoredTokens? tokens)
    {
        tokens = null;
        if (string.IsNullOrWhiteSpace(path) || !File.Exists(path)) return false;
        try
        {
            using JsonDocument doc = JsonDocument.Parse(File.ReadAllText(path, Encoding.UTF8));
            JsonElement root = doc.RootElement;
            if (root.ValueKind != JsonValueKind.Object) return false;
            string? providerId = GetStr(root, "providerId");
            string? issuer = GetStr(root, "issuer");
            string? clientId = GetStr(root, "clientId");
            string? idToken = GetStr(root, "idToken");
            string? subject = GetStr(root, "subject");
            if (string.IsNullOrWhiteSpace(providerId) || string.IsNullOrWhiteSpace(issuer)
                || string.IsNullOrWhiteSpace(clientId) || string.IsNullOrWhiteSpace(idToken)
                || string.IsNullOrWhiteSpace(subject))
                return false;

            long expUnix = root.TryGetProperty("expiresAtUnixSeconds", out JsonElement eEl) && eEl.TryGetInt64(out long e)
                ? e : 0;
            tokens = new OidcStoredTokens(
                providerId, issuer, clientId, idToken, GetStr(root, "refreshToken"),
                DateTimeOffset.FromUnixTimeSeconds(expUnix), subject, GetStr(root, "email"), GetStr(root, "displayName"));
            return true;
        }
        catch (Exception ex) when (ex is IOException or JsonException or ArgumentOutOfRangeException) { return false; }
    }

    public static bool Delete(string path)
    {
        if (string.IsNullOrWhiteSpace(path) || !File.Exists(path)) return false;
        try
        {
            long len = new FileInfo(path).Length;
            if (len > 0 && len <= 1024 * 1024)
            {
                using var fs = new FileStream(path, FileMode.Open, FileAccess.Write, FileShare.None);
                fs.Write(new byte[(int)len]);
                fs.Flush(flushToDisk: true);
            }
        }
        catch { }

        File.Delete(path);
        return true;
    }

    private static string? GetStr(JsonElement obj, string name) =>
        obj.TryGetProperty(name, out JsonElement el) && el.ValueKind == JsonValueKind.String ? el.GetString() : null;
}

/// <summary>
/// Optional local non-committed OAuth 2.0 native client configuration (e.g. Google Desktop
/// client JSON) loaded from <c>oidc-client.json</c>. Supports both flat
/// <c>{"client_id","client_secret"}</c> and Google Cloud Console's downloaded
/// <c>{"installed":{"client_id","client_secret"}}</c> format. Never logs secret values.
/// </summary>
public sealed record OidcLocalClientConfig(string ClientId, string ClientSecret)
{
    public override string ToString() =>
        $"OidcLocalClientConfig(ClientId={ClientId}, ClientSecret=[REDACTED])";

    public static bool TryLoad(string? path, out OidcLocalClientConfig? config)
    {
        config = null;
        if (string.IsNullOrWhiteSpace(path) || !File.Exists(path)) return false;
        try
        {
            using JsonDocument doc = JsonDocument.Parse(File.ReadAllText(path, Encoding.UTF8));
            JsonElement root = doc.RootElement;
            if (root.ValueKind != JsonValueKind.Object) return false;
            JsonElement source = root.TryGetProperty("installed", out JsonElement installed)
                && installed.ValueKind == JsonValueKind.Object
                ? installed
                : root;

            string clientId = (GetStr(source, "client_id") ?? GetStr(source, "clientId") ?? string.Empty).Trim();
            string clientSecret = (GetStr(source, "client_secret") ?? GetStr(source, "clientSecret") ?? string.Empty).Trim();
            if (string.IsNullOrEmpty(clientId) && string.IsNullOrEmpty(clientSecret)) return false;

            config = new OidcLocalClientConfig(clientId, clientSecret);
            return true;
        }
        catch (Exception ex) when (ex is IOException or UnauthorizedAccessException or JsonException)
        {
            return false;
        }
    }

    public static string ResolveClientSecretForId(
        string? targetClientId, string? envClientSecret, OidcLocalClientConfig? localConfig)
    {
        string fromEnv = (envClientSecret ?? string.Empty).Trim();
        if (!string.IsNullOrEmpty(fromEnv)) return fromEnv;

        if (localConfig is null || string.IsNullOrEmpty(localConfig.ClientSecret))
            return string.Empty;

        string target = (targetClientId ?? string.Empty).Trim();
        if (string.IsNullOrEmpty(localConfig.ClientId)
            || string.Equals(localConfig.ClientId, target, StringComparison.Ordinal))
        {
            return localConfig.ClientSecret;
        }

        return string.Empty;
    }

    private static string? GetStr(JsonElement obj, string name) =>
        obj.TryGetProperty(name, out JsonElement el) && el.ValueKind == JsonValueKind.String ? el.GetString() : null;
}
