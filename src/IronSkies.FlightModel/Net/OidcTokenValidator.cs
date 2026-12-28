using System;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.IO;
using System.Net;
using System.Net.Http;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using System.Threading;
using System.Threading.Tasks;

namespace IronSkies.FlightModel.Net;

/// <summary>Server-side configuration for one trusted OIDC identity provider (ADR-0062).</summary>
public sealed record OidcProviderConfig(
    string Issuer,
    string ClientId,
    string DisplayName = "OIDC",
    string? DiscoveryUrl = null,
    string? JwksUri = null,
    string? StaticJwksJson = null,
    string? StaticJwksFilePath = null,
    string? AdminRoleClaim = null,
    IReadOnlyList<string>? AdminRoleValues = null)
{
    public const string GoogleIssuer = "https://accounts.google.com";
    public const string GoogleDiscoveryUrl = "https://accounts.google.com/.well-known/openid-configuration";
    public const string GoogleJwksUri = "https://www.googleapis.com/oauth2/v3/certs";

    public static OidcProviderConfig CreateGoogleDefault(
        string clientId,
        string? adminRoleClaim = null,
        IReadOnlyList<string>? adminRoleValues = null) =>
        new(
            GoogleIssuer,
            clientId,
            "Google",
            GoogleDiscoveryUrl,
            GoogleJwksUri,
            AdminRoleClaim: adminRoleClaim,
            AdminRoleValues: adminRoleValues);

    public OidcProviderHint ToHint() => new(Issuer, ClientId, DisplayName);
}

/// <summary>Verified OIDC player identity extracted from a cryptographically valid ID token.</summary>
public sealed record OidcValidatedIdentity(
    string Issuer,
    string Subject,
    string CanonicalId,
    string? Email,
    bool EmailVerified,
    string SuggestedCallsign,
    DateTimeOffset ExpiresAtUtc,
    bool HasAdminClaim = false);

/// <summary>Machine-readable JWT/JWKS validation error codes.</summary>
public enum OidcValidationError
{
    None = 0,
    MalformedToken = 1,
    UnsupportedAlgorithm = 2,
    UnknownKeyId = 3,
    InvalidSignature = 4,
    InvalidIssuer = 5,
    InvalidAudience = 6,
    TokenExpired = 7,
    TokenNotYetValid = 8,
    MissingSubject = 9,
    ProviderUnavailable = 10,
}

/// <summary>Result of validating an OIDC ID token.</summary>
public readonly record struct OidcValidationResult(
    bool IsValid,
    OidcValidationError Error,
    string Detail,
    OidcValidatedIdentity? Identity = null)
{
    public static OidcValidationResult Success(OidcValidatedIdentity identity) =>
        new(true, OidcValidationError.None, string.Empty, identity);

    public static OidcValidationResult Fail(OidcValidationError error, string detail) =>
        new(false, error, detail, null);
}

/// <summary>
/// Thread-safe JWKS cache keyed by issuer supporting offline static JSON/file JWKS,
/// standard OIDC discovery, HTTP <c>Cache-Control: max-age</c>, and rate-limited
/// unknown-<c>kid</c> refresh to prevent JWKS flood DoS.
/// </summary>
public sealed class OidcJwksCache : IDisposable
{
    public static readonly TimeSpan DefaultCacheDuration = TimeSpan.FromHours(1);
    public static readonly TimeSpan DefaultRefreshCooldown = TimeSpan.FromSeconds(30);
    private const int MaxResponseBytes = 512 * 1024;
    private const int MinRsaModulusBytes = 256;
    private const int P256CoordinateBytes = 32;

    /// <summary>Immutable thread-safe JWK parameters (creates ephemeral verifier per call).</summary>
    internal sealed class JwkVerificationKey
    {
        public string Kid { get; }
        public string? Algorithm { get; }
        private readonly RSAParameters? _rsaParams;
        private readonly ECParameters? _ecParams;

        public JwkVerificationKey(string kid, string? alg, RSAParameters? rsaParams, ECParameters? ecParams)
        {
            Kid = kid;
            Algorithm = alg;
            _rsaParams = rsaParams;
            _ecParams = ecParams;
        }

        public bool Verify(string jwtAlg, ReadOnlySpan<byte> signingInput, ReadOnlySpan<byte> signature)
        {
            if (!string.IsNullOrEmpty(Algorithm) && !string.Equals(Algorithm, jwtAlg, StringComparison.Ordinal))
                return false;

            if (string.Equals(jwtAlg, "RS256", StringComparison.Ordinal) && _rsaParams is { } rp)
            {
                using RSA rsa = RSA.Create();
                rsa.ImportParameters(rp);
                return rsa.VerifyData(signingInput, signature, HashAlgorithmName.SHA256, RSASignaturePadding.Pkcs1);
            }

            if (string.Equals(jwtAlg, "ES256", StringComparison.Ordinal) && _ecParams is { } ep)
            {
                if (signature.Length != P256CoordinateBytes * 2) return false;
                using ECDsa ecdsa = ECDsa.Create(ep);
                return ecdsa.VerifyData(
                    signingInput, signature, HashAlgorithmName.SHA256,
                    DSASignatureFormat.IeeeP1363FixedFieldConcatenation);
            }

            return false;
        }
    }

    private sealed class KeySetSnapshot
    {
        public Dictionary<string, JwkVerificationKey> ByKid { get; }
        public List<JwkVerificationKey> AllKeys { get; }
        public DateTimeOffset ExpiresAtUtc { get; }

        public KeySetSnapshot(
            Dictionary<string, JwkVerificationKey> byKid, List<JwkVerificationKey> allKeys, DateTimeOffset expiresAtUtc)
        {
            ByKid = byKid;
            AllKeys = allKeys;
            ExpiresAtUtc = expiresAtUtc;
        }

        public JwkVerificationKey? FindKey(string? kid) =>
            !string.IsNullOrEmpty(kid)
                ? (ByKid.TryGetValue(kid, out JwkVerificationKey? match) ? match : null)
                : (AllKeys.Count == 1 ? AllKeys[0] : null);
    }

    private sealed class IssuerEntry : IDisposable
    {
        public readonly SemaphoreSlim Gate = new(1, 1);
        public volatile KeySetSnapshot? Snapshot;
        public string? DiscoveredJwksUri;
        public DateTimeOffset LastRefreshAttemptUtc = DateTimeOffset.MinValue;
        public void Dispose() => Gate.Dispose();
    }

    private readonly ConcurrentDictionary<string, IssuerEntry> _entries = new(StringComparer.Ordinal);
    private readonly HttpClient _httpClient;
    private readonly bool _ownsHttpClient;
    private readonly Func<DateTimeOffset> _utcNow;
    private readonly TimeSpan _refreshCooldown;
    private int _disposed;

    public OidcJwksCache(
        HttpClient? httpClient = null, Func<DateTimeOffset>? utcNow = null, TimeSpan? refreshCooldown = null)
    {
        if (httpClient is null)
        {
            _httpClient = new HttpClient { Timeout = TimeSpan.FromSeconds(10) };
            _httpClient.DefaultRequestHeaders.UserAgent.ParseAdd(OidcTokenValidator.UserAgent);
            _ownsHttpClient = true;
        }
        else
        {
            _httpClient = httpClient;
            _ownsHttpClient = false;
        }

        _utcNow = utcNow ?? (() => DateTimeOffset.UtcNow);
        _refreshCooldown = refreshCooldown ?? DefaultRefreshCooldown;
    }

    internal async Task<(JwkVerificationKey? Key, OidcValidationError Error, string Detail)> ResolveKeyAsync(
        OidcProviderConfig provider, string? kid, CancellationToken ct = default)
    {
        ObjectDisposedException.ThrowIf(Volatile.Read(ref _disposed) != 0, this);
        IssuerEntry entry = _entries.GetOrAdd(
            OidcTokenValidator.NormalizeIssuer(provider.Issuer), static _ => new IssuerEntry());
        DateTimeOffset now = _utcNow();

        KeySetSnapshot? snap = entry.Snapshot;
        if (snap is not null && now < snap.ExpiresAtUtc)
        {
            JwkVerificationKey? cached = snap.FindKey(kid);
            if (cached is not null) return (cached, OidcValidationError.None, string.Empty);
        }

        await entry.Gate.WaitAsync(ct).ConfigureAwait(false);
        try
        {
            now = _utcNow();
            snap = entry.Snapshot;
            if (snap is not null && now < snap.ExpiresAtUtc)
            {
                JwkVerificationKey? cached = snap.FindKey(kid);
                if (cached is not null) return (cached, OidcValidationError.None, string.Empty);
                if (IsStaticProvider(provider))
                    return (null, OidcValidationError.UnknownKeyId, $"Unknown JWKS kid '{kid ?? ""}'.");
                if (now - entry.LastRefreshAttemptUtc < _refreshCooldown)
                    return (null, OidcValidationError.UnknownKeyId, $"Unknown JWKS kid '{kid ?? ""}' (cooldown).");
            }

            if (!IsStaticProvider(provider) && snap is null
                && entry.LastRefreshAttemptUtc != DateTimeOffset.MinValue
                && now - entry.LastRefreshAttemptUtc < TimeSpan.FromSeconds(1))
                return (null, OidcValidationError.ProviderUnavailable, "OIDC provider JWKS unavailable.");

            entry.LastRefreshAttemptUtc = now;
            (KeySetSnapshot? refreshed, string? errDetail) = await LoadSnapshotAsync(provider, entry, now, ct)
                .ConfigureAwait(false);
            if (refreshed is null)
            {
                JwkVerificationKey? fallback = snap?.FindKey(kid);
                return fallback is not null
                    ? (fallback, OidcValidationError.None, string.Empty)
                    : (null, OidcValidationError.ProviderUnavailable, errDetail ?? "Failed to fetch OIDC JWKS.");
            }

            entry.Snapshot = refreshed;
            JwkVerificationKey? found = refreshed.FindKey(kid);
            return found is not null
                ? (found, OidcValidationError.None, string.Empty)
                : (null, OidcValidationError.UnknownKeyId, $"Unknown JWKS kid '{kid ?? ""}'.");
        }
        finally { entry.Gate.Release(); }
    }

    public async Task<bool> PreloadAsync(OidcProviderConfig provider, CancellationToken ct = default)
    {
        ArgumentNullException.ThrowIfNull(provider);
        (_, OidcValidationError err, _) = await ResolveKeyAsync(provider, kid: null, ct).ConfigureAwait(false);
        return err is OidcValidationError.None or OidcValidationError.UnknownKeyId;
    }

    private static bool IsStaticProvider(OidcProviderConfig provider) =>
        !string.IsNullOrWhiteSpace(provider.StaticJwksJson)
        || !string.IsNullOrWhiteSpace(provider.StaticJwksFilePath);

    private async Task<(KeySetSnapshot? Snapshot, string? Error)> LoadSnapshotAsync(
        OidcProviderConfig provider, IssuerEntry entry, DateTimeOffset now, CancellationToken ct)
    {
        try
        {
            if (!string.IsNullOrWhiteSpace(provider.StaticJwksJson))
                return (ParseJwks(provider.StaticJwksJson, DateTimeOffset.MaxValue), null);
            if (!string.IsNullOrWhiteSpace(provider.StaticJwksFilePath))
            {
                string json = await File.ReadAllTextAsync(provider.StaticJwksFilePath, Encoding.UTF8, ct)
                    .ConfigureAwait(false);
                return (ParseJwks(json, DateTimeOffset.MaxValue), null);
            }

            string? jwksUri = !string.IsNullOrWhiteSpace(provider.JwksUri)
                ? provider.JwksUri
                : entry.DiscoveredJwksUri;
            if (string.IsNullOrWhiteSpace(jwksUri))
            {
                string discoveryUrl = !string.IsNullOrWhiteSpace(provider.DiscoveryUrl)
                    ? provider.DiscoveryUrl
                    : OidcTokenValidator.NormalizeIssuer(provider.Issuer) + "/.well-known/openid-configuration";
                (string? discovered, string? discErr) = await DiscoverJwksUriAsync(provider.Issuer, discoveryUrl, ct)
                    .ConfigureAwait(false);
                if (string.IsNullOrWhiteSpace(discovered)) return (null, discErr ?? "Failed to discover jwks_uri.");
                entry.DiscoveredJwksUri = jwksUri = discovered;
            }

            if (!Uri.TryCreate(jwksUri, UriKind.Absolute, out Uri? jwksEndpoint)
                || !OidcTokenValidator.IsAllowedHttpUri(jwksEndpoint))
                return (null, "Invalid JWKS URI scheme.");

            using var req = new HttpRequestMessage(HttpMethod.Get, jwksEndpoint);
            req.Headers.UserAgent.TryParseAdd(OidcTokenValidator.UserAgent);
            using HttpResponseMessage resp = await _httpClient.SendAsync(
                req, HttpCompletionOption.ResponseHeadersRead, ct).ConfigureAwait(false);
            if (!resp.IsSuccessStatusCode) return (null, $"JWKS HTTP {(int)resp.StatusCode}.");

            string body = await ReadBoundedUtf8Async(resp.Content, MaxResponseBytes, ct).ConfigureAwait(false);
            TimeSpan ttl = DefaultCacheDuration;
            if (resp.Headers.CacheControl?.MaxAge is { } maxAge && maxAge > TimeSpan.Zero)
                ttl = maxAge > TimeSpan.FromDays(1) ? TimeSpan.FromDays(1) : maxAge;
            return (ParseJwks(body, now + ttl), null);
        }
        catch (Exception ex) when (ex is HttpRequestException or TaskCanceledException or IOException
            or JsonException or FormatException or CryptographicException)
        {
            return (null, $"JWKS fetch/parse error: {ex.GetType().Name}.");
        }
    }

    private async Task<(string? JwksUri, string? Error)> DiscoverJwksUriAsync(
        string expectedIssuer, string discoveryUrl, CancellationToken ct)
    {
        if (!Uri.TryCreate(discoveryUrl, UriKind.Absolute, out Uri? uri)
            || !OidcTokenValidator.IsAllowedHttpUri(uri))
            return (null, "Invalid OIDC discovery URL.");

        using var req = new HttpRequestMessage(HttpMethod.Get, uri);
        req.Headers.UserAgent.TryParseAdd(OidcTokenValidator.UserAgent);
        using HttpResponseMessage resp = await _httpClient.SendAsync(
            req, HttpCompletionOption.ResponseHeadersRead, ct).ConfigureAwait(false);
        if (!resp.IsSuccessStatusCode) return (null, $"OIDC discovery HTTP {(int)resp.StatusCode}.");

        string body = await ReadBoundedUtf8Async(resp.Content, MaxResponseBytes, ct).ConfigureAwait(false);
        using JsonDocument doc = JsonDocument.Parse(body);
        JsonElement root = doc.RootElement;
        if (root.ValueKind != JsonValueKind.Object) return (null, "OIDC discovery root must be object.");
        if (root.TryGetProperty("issuer", out JsonElement issEl) && issEl.ValueKind == JsonValueKind.String
            && !OidcTokenValidator.IssuerMatches(expectedIssuer, issEl.GetString()))
            return (null, "OIDC discovery issuer mismatch.");

        string? jwksUri = GetOptionalString(root, "jwks_uri");
        return string.IsNullOrWhiteSpace(jwksUri) ? (null, "OIDC discovery missing jwks_uri.") : (jwksUri, null);
    }

    private static KeySetSnapshot ParseJwks(string json, DateTimeOffset expiresAtUtc)
    {
        using JsonDocument doc = JsonDocument.Parse(json);
        if (doc.RootElement.ValueKind != JsonValueKind.Object
            || !doc.RootElement.TryGetProperty("keys", out JsonElement keysEl)
            || keysEl.ValueKind != JsonValueKind.Array)
            throw new FormatException("JWKS document must contain a 'keys' array.");

        var byKid = new Dictionary<string, JwkVerificationKey>(StringComparer.Ordinal);
        var all = new List<JwkVerificationKey>();
        foreach (JsonElement keyEl in keysEl.EnumerateArray())
        {
            if (keyEl.ValueKind != JsonValueKind.Object) continue;
            string? use = GetOptionalString(keyEl, "use");
            if (!string.IsNullOrEmpty(use) && !string.Equals(use, "sig", StringComparison.Ordinal)) continue;

            string kty = GetOptionalString(keyEl, "kty") ?? string.Empty;
            string kid = GetOptionalString(keyEl, "kid") ?? string.Empty;
            string? alg = GetOptionalString(keyEl, "alg");
            JwkVerificationKey? parsed = kty switch
            {
                "RSA" => TryParseRsaKey(keyEl, kid, alg),
                "EC" => TryParseEcKey(keyEl, kid, alg),
                _ => null,
            };
            if (parsed is null) continue;
            all.Add(parsed);
            if (!string.IsNullOrEmpty(kid)) byKid[kid] = parsed;
        }

        return new KeySetSnapshot(byKid, all, expiresAtUtc);
    }

    private static JwkVerificationKey? TryParseRsaKey(JsonElement keyEl, string kid, string? alg)
    {
        if (!string.IsNullOrEmpty(alg) && !string.Equals(alg, "RS256", StringComparison.Ordinal)) return null;
        if (!OidcBase64Url.TryDecode(GetOptionalString(keyEl, "n"), out byte[] modulus)
            || !OidcBase64Url.TryDecode(GetOptionalString(keyEl, "e"), out byte[] exponent)
            || modulus.Length < MinRsaModulusBytes || exponent.Length == 0)
            return null;

        try
        {
            var rp = new RSAParameters { Modulus = modulus, Exponent = exponent };
            using RSA check = RSA.Create();
            check.ImportParameters(rp);
            return new JwkVerificationKey(kid, alg, rp, ecParams: null);
        }
        catch (CryptographicException) { return null; }
    }

    private static JwkVerificationKey? TryParseEcKey(JsonElement keyEl, string kid, string? alg)
    {
        if (!string.IsNullOrEmpty(alg) && !string.Equals(alg, "ES256", StringComparison.Ordinal)) return null;
        if (!string.Equals(GetOptionalString(keyEl, "crv"), "P-256", StringComparison.Ordinal)) return null;
        if (!OidcBase64Url.TryDecode(GetOptionalString(keyEl, "x"), out byte[] x)
            || !OidcBase64Url.TryDecode(GetOptionalString(keyEl, "y"), out byte[] y)
            || x.Length != P256CoordinateBytes || y.Length != P256CoordinateBytes)
            return null;

        try
        {
            var ep = new ECParameters { Curve = ECCurve.NamedCurves.nistP256, Q = new ECPoint { X = x, Y = y } };
            using ECDsa check = ECDsa.Create(ep);
            return new JwkVerificationKey(kid, alg, rsaParams: null, ep);
        }
        catch (CryptographicException) { return null; }
    }

    internal static async Task<string> ReadBoundedUtf8Async(HttpContent content, int maxBytes, CancellationToken ct)
    {
        await using Stream stream = await content.ReadAsStreamAsync(ct).ConfigureAwait(false);
        using var ms = new MemoryStream();
        byte[] buf = new byte[4096];
        int total = 0;
        while (true)
        {
            int read = await stream.ReadAsync(buf, ct).ConfigureAwait(false);
            if (read == 0) break;
            total += read;
            if (total > maxBytes) throw new FormatException($"HTTP response exceeded {maxBytes} bytes.");
            ms.Write(buf, 0, read);
        }

        return Encoding.UTF8.GetString(ms.ToArray());
    }

    private static string? GetOptionalString(JsonElement obj, string name) =>
        obj.TryGetProperty(name, out JsonElement el) && el.ValueKind == JsonValueKind.String ? el.GetString() : null;

    public void Dispose()
    {
        if (Interlocked.Exchange(ref _disposed, 1) != 0) return;
        foreach (IssuerEntry entry in _entries.Values) entry.Dispose();
        _entries.Clear();
        if (_ownsHttpClient) _httpClient.Dispose();
    }
}

/// <summary>
/// Stateless OpenID Connect ID token validator (ADR-0062). Verifies RS256/ES256 signatures
/// against cached JWKS keys, issuer, audience, timestamps (±60 s clock skew), and subject.
/// </summary>
public sealed class OidcTokenValidator : IDisposable
{
    public const string UserAgent = "IronSkies-OIDC/1.0";
    public const int MaxSanitizedCallsignLength = 32;
    public static readonly TimeSpan DefaultClockSkew = TimeSpan.FromSeconds(60);

    private readonly IReadOnlyList<OidcProviderConfig> _providers;
    private readonly OidcJwksCache _jwksCache;
    private readonly bool _ownsCache;
    private readonly Func<DateTimeOffset> _utcNow;
    private readonly TimeSpan _clockSkew;

    public OidcTokenValidator(
        IReadOnlyList<OidcProviderConfig> providers,
        OidcJwksCache? jwksCache = null,
        Func<DateTimeOffset>? utcNow = null,
        TimeSpan? clockSkew = null)
    {
        ArgumentNullException.ThrowIfNull(providers);
        if (providers.Count == 0)
            throw new ArgumentException("At least one OIDC provider config is required.", nameof(providers));

        _providers = providers;
        _utcNow = utcNow ?? (() => DateTimeOffset.UtcNow);
        _clockSkew = clockSkew ?? DefaultClockSkew;
        if (jwksCache is null)
        {
            _jwksCache = new OidcJwksCache(utcNow: _utcNow);
            _ownsCache = true;
        }
        else
        {
            _jwksCache = jwksCache;
            _ownsCache = false;
        }
    }

    public IReadOnlyList<OidcProviderConfig> Providers => _providers;

    public async Task<OidcValidationResult> ValidateAsync(string? idToken, CancellationToken ct = default)
    {
        if (string.IsNullOrWhiteSpace(idToken) || idToken.Length > OidcNetProtocol.MaxIdTokenUtf8Bytes)
            return OidcValidationResult.Fail(OidcValidationError.MalformedToken, "Missing or oversized JWT.");

        int dot1 = idToken.IndexOf('.');
        int dot2 = dot1 > 0 ? idToken.IndexOf('.', dot1 + 1) : -1;
        if (dot1 <= 0 || dot2 <= dot1 + 1 || idToken.IndexOf('.', dot2 + 1) >= 0)
            return OidcValidationResult.Fail(OidcValidationError.MalformedToken, "JWT must have 3 segments.");

        if (!OidcBase64Url.TryDecode(idToken[..dot1], out byte[] headerBytes)
            || !OidcBase64Url.TryDecode(idToken[(dot1 + 1)..dot2], out byte[] payloadBytes))
            return OidcValidationResult.Fail(OidcValidationError.MalformedToken, "Invalid Base64Url in JWT.");

        if (!TryParseHeader(headerBytes, out string alg, out string? kid, out OidcValidationResult hdrFail))
            return hdrFail;

        if (dot2 >= idToken.Length - 1 || !OidcBase64Url.TryDecode(idToken[(dot2 + 1)..], out byte[] sigBytes))
            return OidcValidationResult.Fail(OidcValidationError.MalformedToken, "Missing or invalid JWT signature.");

        JsonDocument payloadDoc;
        try { payloadDoc = JsonDocument.Parse(payloadBytes); }
        catch (JsonException) { return OidcValidationResult.Fail(OidcValidationError.MalformedToken, "Bad JWT payload JSON."); }

        using (payloadDoc)
        {
            JsonElement claims = payloadDoc.RootElement;
            if (claims.ValueKind != JsonValueKind.Object)
                return OidcValidationResult.Fail(OidcValidationError.MalformedToken, "JWT payload not an object.");

            OidcProviderConfig? provider = MatchProvider(TryGetString(claims, "iss"));
            if (provider is null)
                return OidcValidationResult.Fail(OidcValidationError.InvalidIssuer, "Untrusted JWT issuer.");

            (OidcJwksCache.JwkVerificationKey? key, OidcValidationError keyErr, string keyDetail) =
                await _jwksCache.ResolveKeyAsync(provider, kid, ct).ConfigureAwait(false);
            if (key is null) return OidcValidationResult.Fail(keyErr, keyDetail);

            byte[] signingInput = Encoding.ASCII.GetBytes(idToken[..dot2]);
            if (!key.Verify(alg, signingInput, sigBytes))
                return OidcValidationResult.Fail(OidcValidationError.InvalidSignature, "JWT signature check failed.");

            string? sub = TryGetString(claims, "sub");
            string canonicalIssuer = NormalizeIssuer(provider.Issuer);
            if (!IsValidSubject(sub)
                || Encoding.UTF8.GetByteCount($"{canonicalIssuer}|{sub}") > OidcNetProtocol.MaxCanonicalIdUtf8Bytes)
                return OidcValidationResult.Fail(OidcValidationError.MissingSubject, "JWT missing valid sub claim.");
            if (!MatchesAudience(claims, provider.ClientId))
                return OidcValidationResult.Fail(OidcValidationError.InvalidAudience, "JWT audience mismatch.");

            DateTimeOffset now = _utcNow();
            if (!TryGetTimestampUtc(claims, "exp", out DateTimeOffset expUtc))
                return OidcValidationResult.Fail(OidcValidationError.MalformedToken, "JWT missing/invalid exp claim.");
            if (now > expUtc + _clockSkew)
                return OidcValidationResult.Fail(OidcValidationError.TokenExpired, "JWT has expired.");

            if (!TryGetTimestampUtc(claims, "iat", out DateTimeOffset iatUtc))
                return OidcValidationResult.Fail(OidcValidationError.MalformedToken, "JWT missing/invalid iat claim.");
            if (iatUtc > now + _clockSkew)
                return OidcValidationResult.Fail(OidcValidationError.TokenNotYetValid, "JWT iat is in the future.");

            if (claims.TryGetProperty("nbf", out JsonElement nbfEl))
            {
                if (!TryReadTimestampUtc(nbfEl, out DateTimeOffset nbfUtc))
                    return OidcValidationResult.Fail(OidcValidationError.MalformedToken, "Invalid JWT nbf claim.");
                if (nbfUtc > now + _clockSkew)
                    return OidcValidationResult.Fail(OidcValidationError.TokenNotYetValid, "JWT not valid yet (nbf).");
            }

            string? email = TryGetString(claims, "email")?.Trim();
            if (string.IsNullOrEmpty(email)) email = null;
            bool emailVerified = claims.TryGetProperty("email_verified", out JsonElement evEl)
                && evEl.ValueKind == JsonValueKind.True;

            string rawName = TryGetString(claims, "given_name")
                ?? TryGetString(claims, "name")
                ?? TryGetString(claims, "preferred_username")
                ?? string.Empty;
            bool hasAdminClaim = MatchesAdminRoleClaim(claims, provider.AdminRoleClaim, provider.AdminRoleValues);
            return OidcValidationResult.Success(new OidcValidatedIdentity(
                canonicalIssuer, sub!, $"{canonicalIssuer}|{sub}", email, emailVerified,
                SanitizeCallsign(rawName, "Pilot"), expUtc, hasAdminClaim));
        }
    }

    public static string SanitizeCallsign(string? raw, string fallback = "Pilot")
    {
        string cleaned = CleanCallsignCore(raw);
        if (cleaned.Length > 0) return cleaned;
        string cleanFallback = CleanCallsignCore(fallback);
        return cleanFallback.Length > 0 ? cleanFallback : "Pilot";
    }

    internal static string NormalizeIssuer(string issuer) => (issuer ?? string.Empty).Trim().TrimEnd('/');

    internal static bool IssuerMatches(string configuredIssuer, string? tokenIssuer)
    {
        if (string.IsNullOrWhiteSpace(tokenIssuer)) return false;
        string normConfigured = NormalizeIssuer(configuredIssuer);
        string normToken = NormalizeIssuer(tokenIssuer);
        if (string.Equals(normConfigured, normToken, StringComparison.Ordinal)) return true;
        return string.Equals(normConfigured, OidcProviderConfig.GoogleIssuer, StringComparison.Ordinal)
            && string.Equals(normToken, "accounts.google.com", StringComparison.Ordinal);
    }

    internal static bool IsAllowedHttpUri(Uri uri)
    {
        if (string.Equals(uri.Scheme, Uri.UriSchemeHttps, StringComparison.OrdinalIgnoreCase)) return true;
        if (!string.Equals(uri.Scheme, Uri.UriSchemeHttp, StringComparison.OrdinalIgnoreCase)) return false;
        return uri.IsLoopback
            || string.Equals(uri.Host, "localhost", StringComparison.OrdinalIgnoreCase)
            || (IPAddress.TryParse(uri.Host, out IPAddress? ip) && IPAddress.IsLoopback(ip));
    }

    private static bool TryParseHeader(
        byte[] headerBytes, out string alg, out string? kid, out OidcValidationResult failure)
    {
        alg = string.Empty;
        kid = null;
        failure = default;
        try
        {
            using JsonDocument doc = JsonDocument.Parse(headerBytes);
            JsonElement hdr = doc.RootElement;
            if (hdr.ValueKind != JsonValueKind.Object)
            {
                failure = OidcValidationResult.Fail(OidcValidationError.MalformedToken, "JWT header not an object.");
                return false;
            }

            if (hdr.TryGetProperty("crit", out JsonElement critEl) && critEl.ValueKind != JsonValueKind.Null)
            {
                failure = OidcValidationResult.Fail(OidcValidationError.UnsupportedAlgorithm, "Unsupported crit header.");
                return false;
            }

            if (!hdr.TryGetProperty("alg", out JsonElement algEl) || algEl.ValueKind != JsonValueKind.String)
            {
                failure = OidcValidationResult.Fail(OidcValidationError.UnsupportedAlgorithm, "Missing JWT alg.");
                return false;
            }

            alg = algEl.GetString() ?? string.Empty;
            if (alg is not ("RS256" or "ES256"))
            {
                failure = OidcValidationResult.Fail(OidcValidationError.UnsupportedAlgorithm, $"Unsupported alg '{alg}'.");
                return false;
            }

            if (hdr.TryGetProperty("kid", out JsonElement kidEl))
            {
                if (kidEl.ValueKind != JsonValueKind.String)
                {
                    failure = OidcValidationResult.Fail(OidcValidationError.MalformedToken, "JWT kid must be string.");
                    return false;
                }

                kid = kidEl.GetString();
            }

            return true;
        }
        catch (JsonException)
        {
            failure = OidcValidationResult.Fail(OidcValidationError.MalformedToken, "Malformed JWT header JSON.");
            return false;
        }
    }

    private OidcProviderConfig? MatchProvider(string? tokenIssuer)
    {
        for (int i = 0; i < _providers.Count; i++)
            if (IssuerMatches(_providers[i].Issuer, tokenIssuer)) return _providers[i];
        return null;
    }

    private static bool IsValidSubject(string? sub)
    {
        if (string.IsNullOrWhiteSpace(sub) || sub.Length > 255) return false;
        foreach (char ch in sub)
            if (ch == '|' || char.IsWhiteSpace(ch) || char.IsControl(ch)) return false;
        return true;
    }

    private static bool MatchesAudience(JsonElement claims, string expectedClientId)
    {
        if (string.IsNullOrEmpty(expectedClientId) || !claims.TryGetProperty("aud", out JsonElement audEl))
            return false;
        if (audEl.ValueKind == JsonValueKind.String)
        {
            if (!string.Equals(audEl.GetString(), expectedClientId, StringComparison.Ordinal)) return false;
            if (claims.TryGetProperty("azp", out JsonElement singleAzpEl) && singleAzpEl.ValueKind != JsonValueKind.Null)
                return singleAzpEl.ValueKind == JsonValueKind.String
                    && string.Equals(singleAzpEl.GetString(), expectedClientId, StringComparison.Ordinal);
            return true;
        }

        if (audEl.ValueKind != JsonValueKind.Array) return false;

        bool matched = false;
        int count = 0;
        foreach (JsonElement item in audEl.EnumerateArray())
        {
            if (item.ValueKind != JsonValueKind.String) return false;
            count++;
            if (string.Equals(item.GetString(), expectedClientId, StringComparison.Ordinal)) matched = true;
        }

        if (!matched) return false;
        if (claims.TryGetProperty("azp", out JsonElement azpEl) && azpEl.ValueKind != JsonValueKind.Null)
            return azpEl.ValueKind == JsonValueKind.String
                && string.Equals(azpEl.GetString(), expectedClientId, StringComparison.Ordinal);
        return count == 1;
    }

    private static string CleanCallsignCore(string? raw)
    {
        if (string.IsNullOrWhiteSpace(raw)) return string.Empty;
        var sb = new StringBuilder(MaxSanitizedCallsignLength);
        bool prevSpace = false;
        int utf8Bytes = 0;
        foreach (char ch in raw.Trim())
        {
            if (char.IsControl(ch) || char.IsSurrogate(ch)) continue;
            char normalized = char.IsWhiteSpace(ch) ? ' ' : ch;
            if (normalized == ' ')
            {
                if (sb.Length == 0 || prevSpace) continue;
                prevSpace = true;
            }
            else prevSpace = false;

            int chBytes = Encoding.UTF8.GetByteCount(new ReadOnlySpan<char>(in normalized));
            if (sb.Length >= MaxSanitizedCallsignLength || utf8Bytes + chBytes > OidcNetProtocol.MaxCallsignUtf8Bytes)
                break;
            sb.Append(normalized);
            utf8Bytes += chBytes;
        }

        return sb.ToString().Trim();
    }

    private static string? TryGetString(JsonElement obj, string name) =>
        obj.TryGetProperty(name, out JsonElement el) && el.ValueKind == JsonValueKind.String ? el.GetString() : null;

    internal static bool MatchesAdminRoleClaim(
        JsonElement claims, string? claimPath, IReadOnlyList<string>? roleValues)
    {
        if (string.IsNullOrWhiteSpace(claimPath) || claims.ValueKind != JsonValueKind.Object)
            return false;

        string[] segments = claimPath.Trim().Split('.');
        if (segments.Length == 0 || segments.Length > 6) return false;

        JsonElement current = claims;
        for (int i = 0; i < segments.Length; i++)
        {
            string seg = segments[i].Trim();
            if (seg.Length == 0 || current.ValueKind != JsonValueKind.Object || !current.TryGetProperty(seg, out current))
                return false;
        }

        if (current.ValueKind == JsonValueKind.True)
        {
            if (roleValues is null || roleValues.Count == 0) return true;
            for (int i = 0; i < roleValues.Count; i++)
                if (string.Equals(roleValues[i]?.Trim(), "true", StringComparison.OrdinalIgnoreCase)) return true;
            return false;
        }

        if (roleValues is null || roleValues.Count == 0) return false;

        if (current.ValueKind == JsonValueKind.String)
            return MatchesAnyRoleValue(current.GetString(), roleValues);

        if (current.ValueKind == JsonValueKind.Array)
        {
            foreach (JsonElement item in current.EnumerateArray())
                if (item.ValueKind == JsonValueKind.String && MatchesAnyRoleValue(item.GetString(), roleValues))
                    return true;
        }

        return false;
    }

    private static bool MatchesAnyRoleValue(string? candidate, IReadOnlyList<string> expected)
    {
        if (string.IsNullOrWhiteSpace(candidate)) return false;
        string trimmed = candidate.Trim();
        for (int i = 0; i < expected.Count; i++)
        {
            string? want = expected[i];
            if (!string.IsNullOrWhiteSpace(want)
                && string.Equals(trimmed, want.Trim(), StringComparison.OrdinalIgnoreCase))
                return true;
        }

        return false;
    }

    private static bool TryGetTimestampUtc(JsonElement obj, string name, out DateTimeOffset utc)
    {
        utc = default;
        return obj.TryGetProperty(name, out JsonElement el) && TryReadTimestampUtc(el, out utc);
    }

    private static bool TryReadTimestampUtc(JsonElement el, out DateTimeOffset utc)
    {
        utc = default;
        if (el.ValueKind != JsonValueKind.Number) return false;
        long unix;
        if (el.TryGetInt64(out long i64)) unix = i64;
        else if (el.TryGetDouble(out double d) && double.IsFinite(d)
            && d >= long.MinValue / 2.0 && d <= long.MaxValue / 2.0) unix = (long)System.Math.Floor(d);
        else return false;

        try { utc = DateTimeOffset.FromUnixTimeSeconds(unix); return true; }
        catch (ArgumentOutOfRangeException) { return false; }
    }

    public void Dispose()
    {
        if (_ownsCache) _jwksCache.Dispose();
    }
}
