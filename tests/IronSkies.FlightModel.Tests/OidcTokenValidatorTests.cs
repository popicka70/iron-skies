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

namespace IronSkies.FlightModel.Tests;

public sealed class OidcTokenValidatorTests
{
    private const string TestIssuer = "https://idp.example.test";
    private const string TestClientId = "iron-skies-desktop-test";
    private static readonly DateTimeOffset BaseNow = new(2026, 12, 26, 12, 0, 0, TimeSpan.Zero);

    private sealed class MockJwksHandler : HttpMessageHandler
    {
        private readonly Func<HttpRequestMessage, HttpResponseMessage> _responder;
        public int RequestCount { get; private set; }
        public List<string> RequestedUrls { get; } = new();
        public List<string> UserAgents { get; } = new();

        public MockJwksHandler(Func<HttpRequestMessage, HttpResponseMessage> responder) => _responder = responder;

        protected override Task<HttpResponseMessage> SendAsync(HttpRequestMessage request, CancellationToken ct)
        {
            RequestCount++;
            RequestedUrls.Add(request.RequestUri?.ToString() ?? string.Empty);
            UserAgents.Add(request.Headers.UserAgent.ToString());
            return Task.FromResult(_responder(request));
        }
    }

    [Fact]
    public async Task ValidateAsync_AcceptsValidRs256AndEs256Tokens()
    {
        using var helper = new OidcTestHelper();
        var provider = new OidcProviderConfig(
            TestIssuer, TestClientId, "Test IdP", StaticJwksJson: helper.BuildCombinedJwksJson());
        using var validator = new OidcTokenValidator(new[] { provider }, utcNow: () => BaseNow);

        Dictionary<string, object?> rsaClaims = OidcTestHelper.CreateStandardClaims(
            TestIssuer, "user-101", TestClientId, BaseNow,
            email: "PilotOne@Example.com", emailVerified: true, givenName: "Spitfire Ace");
        string rsaJwt = helper.SignRs256(rsaClaims);

        OidcValidationResult rsaRes = await validator.ValidateAsync(rsaJwt);
        Assert.True(rsaRes.IsValid, rsaRes.Detail);
        Assert.NotNull(rsaRes.Identity);
        Assert.Equal($"{TestIssuer}|user-101", rsaRes.Identity.CanonicalId);
        Assert.Equal("PilotOne@Example.com", rsaRes.Identity.Email);
        Assert.True(rsaRes.Identity.EmailVerified);
        Assert.Equal("Spitfire Ace", rsaRes.Identity.SuggestedCallsign);
        Assert.Equal(BaseNow + TimeSpan.FromHours(1), rsaRes.Identity.ExpiresAtUtc);

        Dictionary<string, object?> ecClaims = OidcTestHelper.CreateStandardClaims(
            TestIssuer, "user-202", TestClientId, BaseNow,
            email: "unverified@example.com", emailVerified: "true", name: "Wingman\t\nTwo");
        string ecJwt = helper.SignEs256(ecClaims);

        OidcValidationResult ecRes = await validator.ValidateAsync(ecJwt);
        Assert.True(ecRes.IsValid, ecRes.Detail);
        Assert.NotNull(ecRes.Identity);
        Assert.Equal($"{TestIssuer}|user-202", ecRes.Identity.CanonicalId);
        // String "true" must NOT satisfy strict boolean email_verified == true.
        Assert.False(ecRes.Identity.EmailVerified);
        Assert.Equal("WingmanTwo", ecRes.Identity.SuggestedCallsign);
    }

    [Fact]
    public async Task ValidateAsync_LoadsStaticJwksFromFileOffline()
    {
        using var helper = new OidcTestHelper();
        string tmpFile = Path.Combine(Path.GetTempPath(), $"ironskies_jwks_{Guid.NewGuid():N}.json");
        try
        {
            await File.WriteAllTextAsync(tmpFile, helper.BuildCombinedJwksJson(), Encoding.UTF8);
            var provider = new OidcProviderConfig(
                TestIssuer, TestClientId, "Offline File", StaticJwksFilePath: tmpFile);
            using var validator = new OidcTokenValidator(new[] { provider }, utcNow: () => BaseNow);

            string jwt = helper.SignRs256(OidcTestHelper.CreateStandardClaims(
                TestIssuer, "offline-pilot", TestClientId, BaseNow));
            OidcValidationResult res = await validator.ValidateAsync(jwt);
            Assert.True(res.IsValid, res.Detail);
            Assert.Equal($"{TestIssuer}|offline-pilot", res.Identity!.CanonicalId);
        }
        finally
        {
            if (File.Exists(tmpFile)) File.Delete(tmpFile);
        }
    }

    [Fact]
    public async Task ValidateAsync_GoogleIssuerAcceptsHttpsAndLegacyForm_RejectsLookalikes()
    {
        using var helper = new OidcTestHelper();
        OidcProviderConfig google = OidcProviderConfig.CreateGoogleDefault("google-client.apps")
            with { StaticJwksJson = helper.BuildCombinedJwksJson() };
        using var validator = new OidcTokenValidator(new[] { google }, utcNow: () => BaseNow);

        string httpsTok = helper.SignRs256(OidcTestHelper.CreateStandardClaims(
            "https://accounts.google.com", "g-1", "google-client.apps", BaseNow));
        string legacyTok = helper.SignRs256(OidcTestHelper.CreateStandardClaims(
            "accounts.google.com", "g-1", "google-client.apps", BaseNow));
        string evilTok = helper.SignRs256(OidcTestHelper.CreateStandardClaims(
            "https://accounts.google.com.evil.example", "g-1", "google-client.apps", BaseNow));

        OidcValidationResult r1 = await validator.ValidateAsync(httpsTok);
        OidcValidationResult r2 = await validator.ValidateAsync(legacyTok);
        OidcValidationResult r3 = await validator.ValidateAsync(evilTok);

        Assert.True(r1.IsValid);
        Assert.True(r2.IsValid);
        Assert.Equal("https://accounts.google.com|g-1", r1.Identity!.CanonicalId);
        Assert.Equal(r1.Identity.CanonicalId, r2.Identity!.CanonicalId);
        Assert.False(r3.IsValid);
        Assert.Equal(OidcValidationError.InvalidIssuer, r3.Error);
    }

    [Fact]
    public async Task ValidateAsync_RejectsInsecureAlgorithmsAndTampering()
    {
        using var helper = new OidcTestHelper();
        using var attacker = new OidcTestHelper();
        var provider = new OidcProviderConfig(
            TestIssuer, TestClientId, "Test", StaticJwksJson: helper.BuildCombinedJwksJson());
        using var validator = new OidcTokenValidator(new[] { provider }, utcNow: () => BaseNow);

        Dictionary<string, object?> claims = OidcTestHelper.CreateStandardClaims(
            TestIssuer, "u-1", TestClientId, BaseNow);

        // alg=none rejected
        OidcValidationResult noneRes = await validator.ValidateAsync(OidcTestHelper.SignAlgNone(claims));
        Assert.Equal(OidcValidationError.UnsupportedAlgorithm, noneRes.Error);

        // alg=HS256 rejected
        OidcValidationResult hsRes = await validator.ValidateAsync(OidcTestHelper.SignHs256(claims, "secret"));
        Assert.Equal(OidcValidationError.UnsupportedAlgorithm, hsRes.Error);

        // Unsupported crit header rejected
        string critJwt = helper.SignRs256(claims, extraHeaders: new() { ["crit"] = new[] { "exp" } });
        Assert.Equal(OidcValidationError.UnsupportedAlgorithm, (await validator.ValidateAsync(critJwt)).Error);

        // Signed with wrong RSA key (same kid) -> InvalidSignature
        string wrongKeyJwt = attacker.SignRs256(claims, kid: helper.RsaKid);
        Assert.Equal(OidcValidationError.InvalidSignature, (await validator.ValidateAsync(wrongKeyJwt)).Error);

        // Forged signature on an expired token must still return InvalidSignature, not TokenExpired
        Dictionary<string, object?> expiredClaims = OidcTestHelper.CreateStandardClaims(
            TestIssuer, "u-1", TestClientId, BaseNow - TimeSpan.FromHours(2), lifetimeSeconds: 60);
        string forgedExpired = attacker.SignRs256(expiredClaims, kid: helper.RsaKid);
        Assert.Equal(OidcValidationError.InvalidSignature, (await validator.ValidateAsync(forgedExpired)).Error);

        // Cross-key-type mismatch: RS256 header pointing to EC kid -> InvalidSignature
        string crossTypeJwt = helper.SignRs256(claims, kid: helper.EcKid);
        Assert.Equal(OidcValidationError.InvalidSignature, (await validator.ValidateAsync(crossTypeJwt)).Error);

        // Unknown kid -> UnknownKeyId
        string unknownKidJwt = helper.SignRs256(claims, kid: "missing-kid");
        Assert.Equal(OidcValidationError.UnknownKeyId, (await validator.ValidateAsync(unknownKidJwt)).Error);
    }

    [Fact]
    public async Task ValidateAsync_EnforcesAudienceClockSkewAndSubject()
    {
        using var helper = new OidcTestHelper();
        var provider = new OidcProviderConfig(
            TestIssuer, TestClientId, "Test", StaticJwksJson: helper.BuildCombinedJwksJson());
        using var validator = new OidcTokenValidator(new[] { provider }, utcNow: () => BaseNow);

        // Wrong audience string
        string badAud = helper.SignRs256(OidcTestHelper.CreateStandardClaims(
            TestIssuer, "u1", "other-client", BaseNow));
        Assert.Equal(OidcValidationError.InvalidAudience, (await validator.ValidateAsync(badAud)).Error);

        // Audience array with multiple entries requires matching azp
        string multiAudNoAzp = helper.SignRs256(OidcTestHelper.CreateStandardClaims(
            TestIssuer, "u1", new[] { TestClientId, "other-aud" }, BaseNow));
        Assert.Equal(OidcValidationError.InvalidAudience, (await validator.ValidateAsync(multiAudNoAzp)).Error);

        string multiAudGoodAzp = helper.SignRs256(OidcTestHelper.CreateStandardClaims(
            TestIssuer, "u1", new[] { TestClientId, "other-aud" }, BaseNow, azp: TestClientId));
        Assert.True((await validator.ValidateAsync(multiAudGoodAzp)).IsValid);

        // Expired by 55 s (within 60 s clock skew) -> accepted
        string withinSkewExp = helper.SignRs256(OidcTestHelper.CreateStandardClaims(
            TestIssuer, "u1", TestClientId, BaseNow - TimeSpan.FromSeconds(100), lifetimeSeconds: 45));
        Assert.True((await validator.ValidateAsync(withinSkewExp)).IsValid);

        // Expired by 65 s (beyond 60 s clock skew) -> TokenExpired
        string pastSkewExp = helper.SignRs256(OidcTestHelper.CreateStandardClaims(
            TestIssuer, "u1", TestClientId, BaseNow - TimeSpan.FromSeconds(120), lifetimeSeconds: 55));
        Assert.Equal(OidcValidationError.TokenExpired, (await validator.ValidateAsync(pastSkewExp)).Error);

        // Future iat beyond +60 s -> TokenNotYetValid
        string futureIat = helper.SignRs256(OidcTestHelper.CreateStandardClaims(
            TestIssuer, "u1", TestClientId, BaseNow + TimeSpan.FromSeconds(90)));
        Assert.Equal(OidcValidationError.TokenNotYetValid, (await validator.ValidateAsync(futureIat)).Error);

        // Future nbf beyond +60 s -> TokenNotYetValid
        string futureNbf = helper.SignRs256(OidcTestHelper.CreateStandardClaims(
            TestIssuer, "u1", TestClientId, BaseNow, nbfUnix: (BaseNow + TimeSpan.FromSeconds(120)).ToUnixTimeSeconds()));
        Assert.Equal(OidcValidationError.TokenNotYetValid, (await validator.ValidateAsync(futureNbf)).Error);

        // Empty sub -> MissingSubject
        string emptySub = helper.SignRs256(OidcTestHelper.CreateStandardClaims(
            TestIssuer, "   ", TestClientId, BaseNow));
        Assert.Equal(OidcValidationError.MissingSubject, (await validator.ValidateAsync(emptySub)).Error);

        // Subject containing '|', whitespace, control chars, or canonicalId > 320 UTF-8 bytes -> MissingSubject
        string pipeSub = helper.SignRs256(OidcTestHelper.CreateStandardClaims(
            TestIssuer, "bad|sub", TestClientId, BaseNow));
        Assert.Equal(OidcValidationError.MissingSubject, (await validator.ValidateAsync(pipeSub)).Error);

        string spaceSub = helper.SignRs256(OidcTestHelper.CreateStandardClaims(
            TestIssuer, "bad sub", TestClientId, BaseNow));
        Assert.Equal(OidcValidationError.MissingSubject, (await validator.ValidateAsync(spaceSub)).Error);

        string ctrlSub = helper.SignRs256(OidcTestHelper.CreateStandardClaims(
            TestIssuer, "bad\nsub", TestClientId, BaseNow));
        Assert.Equal(OidcValidationError.MissingSubject, (await validator.ValidateAsync(ctrlSub)).Error);

        string longIssuer = "https://idp.example.test/" + new string('a', 120);
        var longProvider = new OidcProviderConfig(longIssuer, TestClientId, "Long", StaticJwksJson: helper.BuildCombinedJwksJson());
        using var longValidator = new OidcTokenValidator(new[] { longProvider }, utcNow: () => BaseNow);
        string tooLongCanon = helper.SignRs256(OidcTestHelper.CreateStandardClaims(
            longIssuer, new string('s', 200), TestClientId, BaseNow));
        Assert.Equal(OidcValidationError.MissingSubject, (await longValidator.ValidateAsync(tooLongCanon)).Error);

        // Single-string aud with mismatched azp -> InvalidAudience; matching azp -> valid (OIDC Core §3.1.3.7 Rule 5)
        string singleAudBadAzp = helper.SignRs256(OidcTestHelper.CreateStandardClaims(
            TestIssuer, "u1", TestClientId, BaseNow, azp: "other-client"));
        Assert.Equal(OidcValidationError.InvalidAudience, (await validator.ValidateAsync(singleAudBadAzp)).Error);

        string singleAudGoodAzp = helper.SignRs256(OidcTestHelper.CreateStandardClaims(
            TestIssuer, "u1", TestClientId, BaseNow, azp: TestClientId));
        Assert.True((await validator.ValidateAsync(singleAudGoodAzp)).IsValid);

        // Malformed tokens
        Assert.Equal(OidcValidationError.MalformedToken, (await validator.ValidateAsync("")).Error);
        Assert.Equal(OidcValidationError.MalformedToken, (await validator.ValidateAsync("a.b")).Error);
        Assert.Equal(OidcValidationError.MalformedToken, (await validator.ValidateAsync("a.b.c.d")).Error);
    }

    [Fact]
    public async Task JwksCache_DiscoversCachesRotatesOnUnknownKid_AndRateLimitsFlood()
    {
        using var key1 = new OidcTestHelper(rsaKid: "k1", ecKid: "e1");
        using var key2 = new OidcTestHelper(rsaKid: "k2", ecKid: "e2");
        DateTimeOffset clock = BaseNow;
        string currentJwks = OidcTestHelper.BuildJwksJson(key1.BuildRsaJwkJson());

        const string issuer = "https://idp.rotation.test";
        const string jwksUrl = "https://idp.rotation.test/jwks.json";
        using var handler = new MockJwksHandler(req =>
        {
            string url = req.RequestUri!.ToString();
            if (url.EndsWith("/.well-known/openid-configuration", StringComparison.Ordinal))
            {
                string disc = $"{{\"issuer\":\"{issuer}\",\"jwks_uri\":\"{jwksUrl}\"}}";
                return new HttpResponseMessage(HttpStatusCode.OK)
                {
                    Content = new StringContent(disc, Encoding.UTF8, "application/json"),
                };
            }

            var resp = new HttpResponseMessage(HttpStatusCode.OK)
            {
                Content = new StringContent(currentJwks, Encoding.UTF8, "application/json"),
            };
            resp.Headers.CacheControl = new CacheControlHeaderValue { MaxAge = TimeSpan.FromMinutes(10) };
            return resp;
        });

        using var http = new HttpClient(handler);
        using var cache = new OidcJwksCache(http, () => clock, refreshCooldown: TimeSpan.FromSeconds(30));
        var provider = new OidcProviderConfig(issuer, TestClientId, "Rotation IdP");
        using var validator = new OidcTokenValidator(new[] { provider }, cache, () => clock);

        string tok1 = key1.SignRs256(OidcTestHelper.CreateStandardClaims(issuer, "u1", TestClientId, clock));
        Assert.True((await validator.ValidateAsync(tok1)).IsValid);
        Assert.Equal(2, handler.RequestCount); // 1 discovery + 1 jwks
        Assert.All(handler.UserAgents, ua => Assert.Contains(OidcTokenValidator.UserAgent, ua));

        // Second call uses cache (zero additional HTTP requests)
        Assert.True((await validator.ValidateAsync(tok1)).IsValid);
        Assert.Equal(2, handler.RequestCount);

        // Unknown kid flood within 30 s cooldown must NOT hit JWKS endpoint
        string bogusKidTok = key2.SignRs256(OidcTestHelper.CreateStandardClaims(issuer, "u2", TestClientId, clock));
        Assert.Equal(OidcValidationError.UnknownKeyId, (await validator.ValidateAsync(bogusKidTok)).Error);
        Assert.Equal(2, handler.RequestCount);

        // Rotate JWKS and advance clock past 30 s cooldown -> single refresh resolves k2!
        currentJwks = OidcTestHelper.BuildJwksJson(key1.BuildRsaJwkJson(), key2.BuildRsaJwkJson());
        clock += TimeSpan.FromSeconds(31);
        string tok2 = key2.SignRs256(OidcTestHelper.CreateStandardClaims(issuer, "u2", TestClientId, clock));
        Assert.True((await validator.ValidateAsync(tok2)).IsValid);
        Assert.Equal(3, handler.RequestCount); // only 1 JWKS fetch, discovery stayed cached
    }

    [Fact]
    public async Task JwksCache_ReturnsProviderUnavailable_WhenHttpFailsWithoutCache()
    {
        using var key = new OidcTestHelper();
        using var handler = new MockJwksHandler(_ => new HttpResponseMessage(HttpStatusCode.ServiceUnavailable));
        using var http = new HttpClient(handler);
        using var cache = new OidcJwksCache(http, () => BaseNow);
        var provider = new OidcProviderConfig(TestIssuer, TestClientId, "Down IdP");
        using var validator = new OidcTokenValidator(new[] { provider }, cache, () => BaseNow);

        string tok = key.SignRs256(OidcTestHelper.CreateStandardClaims(TestIssuer, "u1", TestClientId, BaseNow));
        OidcValidationResult res = await validator.ValidateAsync(tok);
        Assert.False(res.IsValid);
        Assert.Equal(OidcValidationError.ProviderUnavailable, res.Error);
    }

    [Fact]
    public void SanitizeCallsign_EnforcesPrintableLengthAndFallback()
    {
        Assert.Equal("Ace Pilot", OidcTokenValidator.SanitizeCallsign("  Ace\t\n  Pilot\x07  ", "Pilot"));
        Assert.Equal("Fallback", OidcTokenValidator.SanitizeCallsign("\r\n\t\x00", "Fallback"));
        Assert.Equal("Pilot", OidcTokenValidator.SanitizeCallsign(null, ""));
        string longName = new('A', 60);
        string sanitized = OidcTokenValidator.SanitizeCallsign(longName, "Pilot");
        Assert.Equal(32, sanitized.Length);
        Assert.True(NetAccessControl.TryNormalizeCallsign(sanitized, out _));
    }

    [Fact]
    public async Task ValidateAsync_ExtractsAdminClaimForBooleanStringArrayAndNestedPaths()
    {
        using var helper = new OidcTestHelper();
        string jwks = helper.BuildCombinedJwksJson();

        // 1. Boolean claim (e.g. Firebase Auth / Google Identity Platform custom claim { "admin": true })
        var boolProvider = new OidcProviderConfig(
            TestIssuer, TestClientId, "Firebase", StaticJwksJson: jwks, AdminRoleClaim: "admin");
        using (var v = new OidcTokenValidator(new[] { boolProvider }, utcNow: () => BaseNow))
        {
            Dictionary<string, object?> yes = OidcTestHelper.CreateStandardClaims(TestIssuer, "u1", TestClientId, BaseNow);
            yes["admin"] = true;
            OidcValidationResult resYes = await v.ValidateAsync(helper.SignRs256(yes));
            Assert.True(resYes.IsValid);
            Assert.True(resYes.Identity!.HasAdminClaim);

            Dictionary<string, object?> no = OidcTestHelper.CreateStandardClaims(TestIssuer, "u2", TestClientId, BaseNow);
            no["admin"] = false;
            OidcValidationResult resNo = await v.ValidateAsync(helper.SignRs256(no));
            Assert.True(resNo.IsValid);
            Assert.False(resNo.Identity!.HasAdminClaim);

            // String "true" without explicit AdminRoleValues must NOT satisfy boolean-only mode.
            Dictionary<string, object?> strSpoof = OidcTestHelper.CreateStandardClaims(TestIssuer, "u3", TestClientId, BaseNow);
            strSpoof["admin"] = "true";
            Assert.False((await v.ValidateAsync(helper.SignRs256(strSpoof))).Identity!.HasAdminClaim);
        }

        // 2. Nested array path (e.g. Keycloak realm_access.roles) with case-insensitive exact match.
        var nestedProvider = new OidcProviderConfig(
            TestIssuer, TestClientId, "Keycloak", StaticJwksJson: jwks,
            AdminRoleClaim: "realm_access.roles", AdminRoleValues: new[] { "iron-skies-admin", "moderator" });
        using (var v = new OidcTokenValidator(new[] { nestedProvider }, utcNow: () => BaseNow))
        {
            Dictionary<string, object?> kcAdmin = OidcTestHelper.CreateStandardClaims(TestIssuer, "kc1", TestClientId, BaseNow);
            kcAdmin["realm_access"] = new Dictionary<string, object?> { ["roles"] = new[] { "pilot", "Iron-Skies-Admin" } };
            Assert.True((await v.ValidateAsync(helper.SignRs256(kcAdmin))).Identity!.HasAdminClaim);

            Dictionary<string, object?> kcPlayer = OidcTestHelper.CreateStandardClaims(TestIssuer, "kc2", TestClientId, BaseNow);
            kcPlayer["realm_access"] = new Dictionary<string, object?> { ["roles"] = new[] { "pilot", "not-iron-skies-admin" } };
            Assert.False((await v.ValidateAsync(helper.SignRs256(kcPlayer))).Identity!.HasAdminClaim);
        }

        // 3. Top-level string role claim; unconfigured provider ignores claims completely.
        var strProvider = new OidcProviderConfig(
            TestIssuer, TestClientId, "Custom", StaticJwksJson: jwks,
            AdminRoleClaim: "role", AdminRoleValues: new[] { "admin" });
        using (var v = new OidcTokenValidator(new[] { strProvider }, utcNow: () => BaseNow))
        {
            Dictionary<string, object?> ok = OidcTestHelper.CreateStandardClaims(TestIssuer, "s1", TestClientId, BaseNow);
            ok["role"] = "ADMIN";
            Assert.True((await v.ValidateAsync(helper.SignRs256(ok))).Identity!.HasAdminClaim);
        }

        var unconfigured = new OidcProviderConfig(TestIssuer, TestClientId, "Default", StaticJwksJson: jwks);
        using (var v = new OidcTokenValidator(new[] { unconfigured }, utcNow: () => BaseNow))
        {
            Dictionary<string, object?> claims = OidcTestHelper.CreateStandardClaims(TestIssuer, "s2", TestClientId, BaseNow);
            claims["admin"] = true;
            claims["roles"] = new[] { "admin" };
            Assert.False((await v.ValidateAsync(helper.SignRs256(claims))).Identity!.HasAdminClaim);
        }
    }
}
