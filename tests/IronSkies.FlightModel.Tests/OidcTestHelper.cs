using System;
using System.Collections.Generic;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Synthetic RSA-2048 and ECDSA P-256 keypair, JWKS, and signed JWT helper for hermetic
/// OIDC unit tests (zero external network calls, zero personal data).
/// </summary>
internal sealed class OidcTestHelper : IDisposable
{
    public RSA RsaKey { get; }
    public ECDsa EcKey { get; }
    public string RsaKid { get; }
    public string EcKid { get; }

    public OidcTestHelper(string rsaKid = "test-rsa-1", string ecKid = "test-ec-1")
    {
        RsaKey = RSA.Create(2048);
        EcKey = ECDsa.Create(ECCurve.NamedCurves.nistP256);
        RsaKid = rsaKid;
        EcKid = ecKid;
    }

    public string BuildRsaJwkJson(string? kid = null, string? alg = "RS256", string use = "sig")
    {
        RSAParameters p = RsaKey.ExportParameters(includePrivateParameters: false);
        var map = new Dictionary<string, object?>
        {
            ["kty"] = "RSA",
            ["use"] = use,
            ["kid"] = kid ?? RsaKid,
            ["n"] = Base64UrlEncode(p.Modulus!),
            ["e"] = Base64UrlEncode(p.Exponent!),
        };
        if (alg is not null) map["alg"] = alg;
        return JsonSerializer.Serialize(map);
    }

    public string BuildEcJwkJson(string? kid = null, string? alg = "ES256", string use = "sig")
    {
        ECParameters p = EcKey.ExportParameters(includePrivateParameters: false);
        var map = new Dictionary<string, object?>
        {
            ["kty"] = "EC",
            ["crv"] = "P-256",
            ["use"] = use,
            ["kid"] = kid ?? EcKid,
            ["x"] = Base64UrlEncode(Pad32(p.Q.X!)),
            ["y"] = Base64UrlEncode(Pad32(p.Q.Y!)),
        };
        if (alg is not null) map["alg"] = alg;
        return JsonSerializer.Serialize(map);
    }

    public string BuildCombinedJwksJson() =>
        BuildJwksJson(BuildRsaJwkJson(), BuildEcJwkJson());

    public static string BuildJwksJson(params string[] jwkObjects) =>
        $"{{\"keys\":[{string.Join(",", jwkObjects)}]}}";

    public static Dictionary<string, object?> CreateStandardClaims(
        string issuer,
        string subject,
        object audience,
        DateTimeOffset nowUtc,
        int lifetimeSeconds = 3600,
        string? email = null,
        object? emailVerified = null,
        string? givenName = null,
        string? name = null,
        string? nonce = null,
        string? azp = null,
        long? nbfUnix = null)
    {
        var claims = new Dictionary<string, object?>
        {
            ["iss"] = issuer,
            ["sub"] = subject,
            ["aud"] = audience,
            ["iat"] = nowUtc.ToUnixTimeSeconds(),
            ["exp"] = (nowUtc + TimeSpan.FromSeconds(lifetimeSeconds)).ToUnixTimeSeconds(),
        };
        if (email is not null) claims["email"] = email;
        if (emailVerified is not null) claims["email_verified"] = emailVerified;
        if (givenName is not null) claims["given_name"] = givenName;
        if (name is not null) claims["name"] = name;
        if (nonce is not null) claims["nonce"] = nonce;
        if (azp is not null) claims["azp"] = azp;
        if (nbfUnix is { } nbf) claims["nbf"] = nbf;
        return claims;
    }

    public string SignRs256(
        Dictionary<string, object?> payload,
        string? kid = null,
        bool omitKid = false,
        Dictionary<string, object?>? extraHeaders = null)
    {
        var header = new Dictionary<string, object?> { ["typ"] = "JWT", ["alg"] = "RS256" };
        if (!omitKid) header["kid"] = kid ?? RsaKid;
        if (extraHeaders is not null)
        {
            foreach ((string k, object? v) in extraHeaders) header[k] = v;
        }

        return SignRaw(header, payload, input =>
            RsaKey.SignData(input, HashAlgorithmName.SHA256, RSASignaturePadding.Pkcs1));
    }

    public string SignEs256(
        Dictionary<string, object?> payload,
        string? kid = null,
        bool omitKid = false)
    {
        var header = new Dictionary<string, object?> { ["typ"] = "JWT", ["alg"] = "ES256" };
        if (!omitKid) header["kid"] = kid ?? EcKid;
        return SignRaw(header, payload, input =>
            EcKey.SignData(input, HashAlgorithmName.SHA256, DSASignatureFormat.IeeeP1363FixedFieldConcatenation));
    }

    public static string SignAlgNone(Dictionary<string, object?> payload)
    {
        var header = new Dictionary<string, object?> { ["typ"] = "JWT", ["alg"] = "none" };
        string h = Base64UrlEncode(Encoding.UTF8.GetBytes(JsonSerializer.Serialize(header)));
        string p = Base64UrlEncode(Encoding.UTF8.GetBytes(JsonSerializer.Serialize(payload)));
        return $"{h}.{p}.";
    }

    public static string SignHs256(Dictionary<string, object?> payload, string secret, string kid = "hs-1")
    {
        var header = new Dictionary<string, object?> { ["typ"] = "JWT", ["alg"] = "HS256", ["kid"] = kid };
        return SignRaw(header, payload, input =>
            HMACSHA256.HashData(Encoding.UTF8.GetBytes(secret), input));
    }

    public static string SignRaw(
        Dictionary<string, object?> header,
        Dictionary<string, object?> payload,
        Func<byte[], byte[]> signFn)
    {
        string h = Base64UrlEncode(Encoding.UTF8.GetBytes(JsonSerializer.Serialize(header)));
        string p = Base64UrlEncode(Encoding.UTF8.GetBytes(JsonSerializer.Serialize(payload)));
        string signingInput = $"{h}.{p}";
        byte[] sig = signFn(Encoding.ASCII.GetBytes(signingInput));
        return $"{signingInput}.{Base64UrlEncode(sig)}";
    }

    public static string Base64UrlEncode(ReadOnlySpan<byte> bytes) =>
        Convert.ToBase64String(bytes).TrimEnd('=').Replace('+', '-').Replace('/', '_');

    private static byte[] Pad32(byte[] raw)
    {
        if (raw.Length == 32) return raw;
        byte[] padded = new byte[32];
        raw.CopyTo(padded, 32 - raw.Length);
        return padded;
    }

    public void Dispose()
    {
        RsaKey.Dispose();
        EcKey.Dispose();
    }
}
