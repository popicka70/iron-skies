using System;
using System.Net;
using System.Threading;
using System.Threading.Tasks;
using Godot;
using IronSkies.FlightModel.Net;

namespace IronSkies.Game;

/// <summary>Prepared manual browser authorization context for headless/remote fallback (ADR-0062).</summary>
public sealed record OidcManualLoginSession(
    OidcClientProviderConfig ResolvedConfig,
    OidcPkcePair Pkce,
    string RedirectUri,
    string AuthorizationUrl);

/// <summary>
/// Manages local client OIDC authentication sessions backed by <see cref="OidcTokenStore"/> at
/// <c>user://auth/oidc.json</c> (Unix 0600, atomic write). Never writes tokens to
/// <c>settings.cfg</c> and never logs raw ID/refresh tokens or PKCE secrets (ADR-0062 / Spec 0126).
/// </summary>
public static class OidcSessionService
{
    public const string TokenStoreResPath = "user://auth/oidc.json";
    public const string ClientConfigUserResPath = "user://auth/oidc-client.json";
    public const string LocalDevClientConfigFileName = "oidc-client.local.json";
    public const string OfficialGoogleClientId =
        "1057245101389-3p8tj5u0jcvjr6f38qir0li69452qmot.apps.googleusercontent.com";
    public const string EnvClientIdVar = "IRON_SKIES_OIDC_CLIENT_ID";
    public const string EnvClientSecretVar = "IRON_SKIES_OIDC_CLIENT_SECRET";
    public const string EnvTokenEndpointVar = "IRON_SKIES_OIDC_TOKEN_ENDPOINT";
    public const string ManualRedirectUri = "http://127.0.0.1/callback";

    private static readonly object Sync = new();
    private static string? _resolvedTokenStorePath;
    private static string[] _resolvedClientConfigPaths = Array.Empty<string>();
    private static OidcStoredTokens? _cachedTokens;
    private static bool _loaded;

    /// <summary>
    /// Resolves <c>user://auth/oidc.json</c> and local client config paths on Godot's main thread
    /// so background refresh/login tasks never touch <see cref="ProjectSettings"/> off-thread.
    /// </summary>
    public static string EnsureInitializedOnMainThread()
    {
        string path = ProjectSettings.GlobalizePath(TokenStoreResPath);
        string userClientCfg = ProjectSettings.GlobalizePath(ClientConfigUserResPath);
        string exeDir = System.IO.Path.GetDirectoryName(OS.GetExecutablePath()) ?? string.Empty;
        string exeClientCfg = string.IsNullOrEmpty(exeDir)
            ? string.Empty
            : System.IO.Path.Combine(exeDir, "oidc-client.json");
        string resDir = ProjectSettings.GlobalizePath("res://").TrimEnd('/', '\\');
        string repoRoot = string.IsNullOrEmpty(resDir)
            ? string.Empty
            : (System.IO.Path.GetDirectoryName(resDir) ?? string.Empty);
        string devClientCfg = string.IsNullOrEmpty(repoRoot)
            ? string.Empty
            : System.IO.Path.Combine(repoRoot, LocalDevClientConfigFileName);
        lock (Sync)
        {
            if (!string.Equals(_resolvedTokenStorePath, path, StringComparison.Ordinal))
            {
                _resolvedTokenStorePath = path;
                _loaded = false;
                _cachedTokens = null;
            }

            _resolvedClientConfigPaths = new[] { userClientCfg, exeClientCfg, devClientCfg };
        }

        return path;
    }

    public static string GetTokenStorePath()
    {
        lock (Sync)
        {
            if (!string.IsNullOrWhiteSpace(_resolvedTokenStorePath))
            {
                return _resolvedTokenStorePath;
            }
        }

        return EnsureInitializedOnMainThread();
    }

    public static OidcStoredTokens? GetCachedTokens(bool forceReload = false)
    {
        string path = GetTokenStorePath();
        lock (Sync)
        {
            if (!_loaded || forceReload)
            {
                _cachedTokens = OidcTokenStore.TryLoad(path, out OidcStoredTokens? loaded)
                    ? loaded
                    : null;
                _loaded = true;
            }

            return _cachedTokens;
        }
    }

    public static bool IsSignedIn
    {
        get
        {
            OidcStoredTokens? tokens = GetCachedTokens();
            return tokens is not null && !string.IsNullOrWhiteSpace(tokens.IdToken);
        }
    }

    public static bool CanSilentRefresh()
    {
        OidcStoredTokens? tokens = GetCachedTokens();
        return tokens is not null && !string.IsNullOrWhiteSpace(tokens.RefreshToken);
    }

    public static string GetSignedInDisplayName()
    {
        OidcStoredTokens? tokens = GetCachedTokens();
        if (tokens is null)
        {
            return string.Empty;
        }

        string candidate = GameSettings.SanitizeOptionalCallsign(tokens.DisplayName);
        if (!string.IsNullOrEmpty(candidate))
        {
            return candidate;
        }

        string saved = GameSettings.SanitizeOptionalCallsign(GameSettings.OidcDisplayName);
        if (!string.IsNullOrEmpty(saved))
        {
            return saved;
        }

        return ShortSubject(tokens.Subject);
    }

    public static string ResolveCallsign(string? cliCallsign = null)
    {
        string fromCli = GameSettings.SanitizeOptionalCallsign(cliCallsign);
        if (!string.IsNullOrEmpty(fromCli))
        {
            return fromCli;
        }

        string fromSettings = GameSettings.SanitizeOptionalCallsign(GameSettings.PlayerCallsign);
        if (!string.IsNullOrEmpty(fromSettings))
        {
            return fromSettings;
        }

        string fromAccount = GameSettings.SanitizeOptionalCallsign(GetSignedInDisplayName());
        if (!string.IsNullOrEmpty(fromAccount))
        {
            return fromAccount;
        }

        return "Pilot";
    }

    public static string ActiveProviderDisplayName()
    {
        if (string.Equals(GameSettings.NormalizeOidcProvider(GameSettings.OidcProvider), "custom", StringComparison.Ordinal))
        {
            return BuildCustomProviderDisplayName(GameSettings.OidcIssuer);
        }

        return "Google";
    }

    public static OidcClientProviderConfig ResolveActiveProviderConfig(OidcChallengePacket? challenge = null)
    {
        string providerMode = GameSettings.NormalizeOidcProvider(GameSettings.OidcProvider);
        string envClientId = (System.Environment.GetEnvironmentVariable(EnvClientIdVar) ?? string.Empty).Trim();
        string envClientSecret = (System.Environment.GetEnvironmentVariable(EnvClientSecretVar) ?? string.Empty).Trim();
        OidcLocalClientConfig? localConfig = LoadLocalClientConfig();

        if (string.Equals(providerMode, "custom", StringComparison.Ordinal))
        {
            string issuer = (GameSettings.OidcIssuer ?? string.Empty).Trim().TrimEnd('/');
            string clientId = (GameSettings.OidcClientId ?? string.Empty).Trim();
            if (string.IsNullOrEmpty(clientId))
            {
                clientId = FindMatchingChallengeClientId(challenge, issuer) ?? envClientId;
            }

            string customSecret = OidcLocalClientConfig.ResolveClientSecretForId(clientId, envClientSecret, localConfig);
            return OidcClientProviderConfig.Custom(
                issuer,
                clientId,
                BuildCustomProviderDisplayName(issuer),
                customSecret);
        }

        string googleClientId = (GameSettings.OidcClientId ?? string.Empty).Trim();
        if (string.IsNullOrEmpty(googleClientId))
        {
            googleClientId = envClientId;
        }

        if (string.IsNullOrEmpty(googleClientId) && localConfig is not null && !string.IsNullOrEmpty(localConfig.ClientId))
        {
            googleClientId = localConfig.ClientId;
        }

        if (string.IsNullOrEmpty(googleClientId))
        {
            googleClientId = FindMatchingChallengeClientId(challenge, OidcProviderConfig.GoogleIssuer) ?? string.Empty;
        }

        if (string.IsNullOrEmpty(googleClientId))
        {
            googleClientId = OfficialGoogleClientId;
        }

        string googleSecret = OidcLocalClientConfig.ResolveClientSecretForId(
            googleClientId, envClientSecret, localConfig);
        string googleTokenEndpoint = ResolveGoogleTokenEndpoint(googleClientId, googleSecret);
        return OidcClientProviderConfig.GoogleDefault(googleClientId, googleSecret, googleTokenEndpoint);
    }

    public static Task<OidcStoredTokens> LoginInteractiveAsync(
        OidcClientProviderConfig config, CancellationToken ct = default)
    {
        string storePath = EnsureInitializedOnMainThread();
        ValidateProviderConfig(config);
        WarnIfGoogleClientSecretMissing(config);
        return Task.Run(async () =>
        {
            OidcStoredTokens tokens = await OidcLoopbackLogin.LoginAsync(
                config,
                openBrowser: OpenBrowserOnMainThread,
                ct: ct).ConfigureAwait(false);
            SaveTokensInternal(storePath, tokens);
            return tokens;
        }, ct);
    }

    public static Task<OidcDeviceCodeResponse> StartDeviceAuthorizationAsync(
        OidcClientProviderConfig config, CancellationToken ct = default)
    {
        EnsureInitializedOnMainThread();
        ValidateProviderConfig(config);
        WarnIfGoogleClientSecretMissing(config);
        return Task.Run(
            () => OidcLoopbackLogin.StartDeviceAuthorizationAsync(config, ct: ct),
            ct);
    }

    public static Task<OidcStoredTokens> PollDeviceTokenAsync(
        OidcClientProviderConfig config, OidcDeviceCodeResponse deviceCode, CancellationToken ct = default)
    {
        string storePath = EnsureInitializedOnMainThread();
        ValidateProviderConfig(config);
        return Task.Run(async () =>
        {
            OidcStoredTokens tokens = await OidcLoopbackLogin.PollDeviceTokenAsync(
                config, deviceCode, ct: ct).ConfigureAwait(false);
            SaveTokensInternal(storePath, tokens);
            return tokens;
        }, ct);
    }

    public static Task<OidcManualLoginSession> PrepareManualLoginAsync(
        OidcClientProviderConfig config, CancellationToken ct = default)
    {
        EnsureInitializedOnMainThread();
        ValidateProviderConfig(config);
        WarnIfGoogleClientSecretMissing(config);
        return Task.Run(async () =>
        {
            OidcClientProviderConfig resolved = await OidcLoopbackLogin.ResolveEndpointsAsync(
                config, ct: ct).ConfigureAwait(false);
            OidcPkcePair pkce = OidcPkcePair.Generate();
            string authUrl = OidcLoopbackLogin.BuildAuthorizationUrl(resolved, ManualRedirectUri, pkce);
            return new OidcManualLoginSession(resolved, pkce, ManualRedirectUri, authUrl);
        }, ct);
    }

    public static Task<OidcStoredTokens> CompleteManualLoginAsync(
        OidcManualLoginSession session, string codeOrRedirectUrl, CancellationToken ct = default)
    {
        ArgumentNullException.ThrowIfNull(session);
        string storePath = EnsureInitializedOnMainThread();
        return Task.Run(async () =>
        {
            OidcStoredTokens tokens = await OidcLoopbackLogin.ExchangeManualRedirectCodeAsync(
                session.ResolvedConfig,
                codeOrRedirectUrl,
                session.Pkce,
                session.RedirectUri,
                ct: ct).ConfigureAwait(false);
            SaveTokensInternal(storePath, tokens);
            return tokens;
        }, ct);
    }

    public static Task<OidcStoredTokens> RefreshCachedTokensAsync(
        OidcChallengePacket? challenge = null, CancellationToken ct = default)
    {
        string storePath = EnsureInitializedOnMainThread();
        OidcStoredTokens? existing = GetCachedTokens();
        if (existing is null || string.IsNullOrWhiteSpace(existing.RefreshToken))
        {
            return Task.FromException<OidcStoredTokens>(
                new OidcAuthException("missing_refresh_token", "No refresh token available."));
        }

        OidcClientProviderConfig config = ResolveConfigForStoredTokens(existing, challenge);
        WarnIfGoogleClientSecretMissing(config);
        return Task.Run(async () =>
        {
            OidcStoredTokens refreshed = await OidcLoopbackLogin.RefreshTokensAsync(
                config, existing, ct: ct).ConfigureAwait(false);
            SaveTokensInternal(storePath, refreshed);
            return refreshed;
        }, ct);
    }

    /// <summary>Persists non-secret display name in <c>settings.cfg</c> (call on main thread only).</summary>
    public static void SyncDisplayNameToSettings(OidcStoredTokens tokens, bool saveSettings = true)
    {
        ArgumentNullException.ThrowIfNull(tokens);
        string display = GameSettings.SanitizeOptionalCallsign(tokens.DisplayName);
        if (string.IsNullOrEmpty(display))
        {
            display = ShortSubject(tokens.Subject);
        }

        GameSettings.OidcDisplayName = display;
        if (saveSettings)
        {
            GameSettings.Save();
        }
    }

    public static void SignOut(bool saveSettings = true)
    {
        string path = EnsureInitializedOnMainThread();
        try
        {
            OidcTokenStore.Delete(path);
        }
        catch (Exception ex)
        {
            GD.PushWarning($"[oidc-client] failed to wipe token store: {ex.GetType().Name}");
        }

        lock (Sync)
        {
            _cachedTokens = null;
            _loaded = true;
        }

        GameSettings.OidcDisplayName = string.Empty;
        if (saveSettings)
        {
            GameSettings.Save();
        }

        GD.Print("[oidc-client] signed_out");
    }

    public static void OpenBrowserOnMainThread(string url)
    {
        if (!IsAllowedHttpUri(url))
        {
            throw new OidcAuthException("invalid_endpoint", "Refused to open disallowed authorization URL scheme.");
        }

        Callable.From(() => OS.ShellOpen(url)).CallDeferred();
    }

    public static bool IsAllowedHttpUri(string? rawUrl)
    {
        if (string.IsNullOrWhiteSpace(rawUrl)
            || !Uri.TryCreate(rawUrl.Trim(), UriKind.Absolute, out Uri? uri))
        {
            return false;
        }

        if (string.Equals(uri.Scheme, Uri.UriSchemeHttps, StringComparison.OrdinalIgnoreCase))
        {
            return true;
        }

        if (!string.Equals(uri.Scheme, Uri.UriSchemeHttp, StringComparison.OrdinalIgnoreCase))
        {
            return false;
        }

        if (uri.IsLoopback)
        {
            return true;
        }

        return IPAddress.TryParse(uri.Host, out IPAddress? ip) && IPAddress.IsLoopback(ip);
    }

    private static void SaveTokensInternal(string storePath, OidcStoredTokens tokens)
    {
        OidcTokenStore.Save(storePath, tokens);
        lock (Sync)
        {
            _cachedTokens = tokens;
            _loaded = true;
        }
    }

    private static void ValidateProviderConfig(OidcClientProviderConfig config)
    {
        if (string.IsNullOrWhiteSpace(config.Issuer) || !IsAllowedHttpUri(config.Issuer))
        {
            throw new OidcAuthException("invalid_issuer", "OIDC issuer must be a valid HTTPS URL.");
        }

        if (string.IsNullOrWhiteSpace(config.ClientId))
        {
            throw new OidcAuthException("missing_client_id", "OIDC client ID is required.");
        }
    }

    private static void WarnIfGoogleClientSecretMissing(OidcClientProviderConfig config)
    {
        if (IsGoogleIssuer(config.Issuer)
            && string.IsNullOrEmpty(config.ClientSecret)
            && string.Equals(
                config.TokenEndpoint,
                OidcClientProviderConfig.GoogleTokenEndpointUrl,
                StringComparison.OrdinalIgnoreCase))
        {
            GD.PushWarning(
                "[oidc-client] Custom Google Desktop client_secret not found (checked IRON_SKIES_OIDC_CLIENT_SECRET, "
                + "user://auth/oidc-client.json, <exe-dir>/oidc-client.json, and repo oidc-client.local.json); "
                + "direct Google /token exchange will fail with invalid_request.");
        }
    }

    private static string ResolveGoogleTokenEndpoint(string clientId, string clientSecret)
    {
        string envEndpoint = (System.Environment.GetEnvironmentVariable(EnvTokenEndpointVar) ?? string.Empty).Trim();
        if (!string.IsNullOrEmpty(envEndpoint) && IsAllowedHttpUri(envEndpoint))
        {
            return envEndpoint;
        }

        if (string.IsNullOrEmpty(clientSecret)
            && string.Equals(clientId, OfficialGoogleClientId, StringComparison.Ordinal))
        {
            return OidcClientProviderConfig.OfficialGoogleTokenBrokerUrl;
        }

        return OidcClientProviderConfig.GoogleTokenEndpointUrl;
    }

    private static OidcClientProviderConfig ResolveConfigForStoredTokens(
        OidcStoredTokens existing, OidcChallengePacket? challenge)
    {
        string envClientSecret = (System.Environment.GetEnvironmentVariable(EnvClientSecretVar) ?? string.Empty).Trim();
        OidcLocalClientConfig? localConfig = LoadLocalClientConfig();

        if (IsGoogleIssuer(existing.Issuer))
        {
            string clientId = !string.IsNullOrWhiteSpace(existing.ClientId)
                ? existing.ClientId
                : ResolveActiveProviderConfig(challenge).ClientId;
            string clientSecret = OidcLocalClientConfig.ResolveClientSecretForId(
                clientId, envClientSecret, localConfig);
            string tokenEndpoint = ResolveGoogleTokenEndpoint(clientId, clientSecret);
            return OidcClientProviderConfig.GoogleDefault(clientId, clientSecret, tokenEndpoint);
        }

        string customSecret = OidcLocalClientConfig.ResolveClientSecretForId(
            existing.ClientId, envClientSecret, localConfig);
        return OidcClientProviderConfig.Custom(
            existing.Issuer,
            existing.ClientId,
            BuildCustomProviderDisplayName(existing.Issuer),
            customSecret);
    }

    private static OidcLocalClientConfig? LoadLocalClientConfig()
    {
        string[] paths;
        lock (Sync)
        {
            paths = _resolvedClientConfigPaths;
        }

        for (int i = 0; i < paths.Length; i++)
        {
            if (OidcLocalClientConfig.TryLoad(paths[i], out OidcLocalClientConfig? loaded) && loaded is not null)
            {
                return loaded;
            }
        }

        return null;
    }

    private static string? FindMatchingChallengeClientId(OidcChallengePacket? challenge, string targetIssuer)
    {
        if (challenge is null || challenge.Providers.Count == 0 || string.IsNullOrWhiteSpace(targetIssuer))
        {
            return null;
        }

        string normTarget = NormalizeIssuer(targetIssuer);
        for (int i = 0; i < challenge.Providers.Count; i++)
        {
            OidcProviderHint hint = challenge.Providers[i];
            if (IssuersMatch(normTarget, hint.Issuer) && !string.IsNullOrWhiteSpace(hint.ClientId))
            {
                return hint.ClientId.Trim();
            }
        }

        return null;
    }

    private static bool IsGoogleIssuer(string? issuer) =>
        IssuersMatch(OidcProviderConfig.GoogleIssuer, issuer);

    private static bool IssuersMatch(string? a, string? b)
    {
        if (string.IsNullOrWhiteSpace(a) || string.IsNullOrWhiteSpace(b))
        {
            return false;
        }

        string na = NormalizeIssuer(a);
        string nb = NormalizeIssuer(b);
        if (string.Equals(na, nb, StringComparison.Ordinal))
        {
            return true;
        }

        return (string.Equals(na, OidcProviderConfig.GoogleIssuer, StringComparison.Ordinal)
                && string.Equals(nb, "accounts.google.com", StringComparison.Ordinal))
            || (string.Equals(nb, OidcProviderConfig.GoogleIssuer, StringComparison.Ordinal)
                && string.Equals(na, "accounts.google.com", StringComparison.Ordinal));
    }

    private static string NormalizeIssuer(string issuer) => issuer.Trim().TrimEnd('/');

    private static string BuildCustomProviderDisplayName(string? issuer)
    {
        if (!string.IsNullOrWhiteSpace(issuer)
            && Uri.TryCreate(issuer.Trim(), UriKind.Absolute, out Uri? uri)
            && !string.IsNullOrWhiteSpace(uri.Host))
        {
            return uri.Host;
        }

        return "OIDC";
    }

    private static string ShortSubject(string? sub)
    {
        if (string.IsNullOrWhiteSpace(sub))
        {
            return "Pilot";
        }

        string trimmed = sub.Trim();
        return trimmed.Length <= 10 ? trimmed : $"{trimmed[..6]}..{trimmed[^4..]}";
    }
}
