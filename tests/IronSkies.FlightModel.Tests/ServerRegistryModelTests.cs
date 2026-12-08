using IronSkies.FlightModel.Net;

namespace IronSkies.FlightModel.Tests;

public sealed class ServerRegistryModelTests
{
    [Fact]
    public void Upsert_DerivesHostFromPeerIpAndNormalizesIpv4Mapped()
    {
        var catalog = new ServerRegistryCatalog();
        var req = new ServerHeartbeatRequest
        {
            Name = "Normandy Patrol",
            Port = 7777,
            Theatre = "normandy-1944",
            WeatherPreset = "overcast",
            Players = 3,
            MaxPlayers = 64,
            HasPassword = true,
            Whitelist = true,
            Version = "1",
            Secret = "srv-secret",
        };

        bool ok = catalog.TryUpsert(
            req, "::ffff:198.51.100.42", nowUtcMs: 1_000_000L, bearerToken: null,
            out ServerRegistryEntry? entry, out RegistryErrorCode error, out string msg);

        Assert.True(ok, msg);
        Assert.Equal(RegistryErrorCode.None, error);
        Assert.NotNull(entry);
        Assert.Equal("198.51.100.42", entry!.Host);
        Assert.Equal(7777, entry.Port);
        Assert.Equal("Normandy Patrol", entry.Name);
        Assert.Equal("normandy-1944", entry.Theatre);
        Assert.Equal("overcast", entry.WeatherPreset);
        Assert.Equal(3, entry.Players);
        Assert.True(entry.HasPassword);
        Assert.True(entry.Whitelist);
        Assert.Equal(1_000_000L, entry.LastSeenUtcMs);
    }

    [Fact]
    public void HeartbeatRenewal_UpdatesExistingEntryWithoutDuplication()
    {
        var catalog = new ServerRegistryCatalog();
        var req1 = new ServerHeartbeatRequest
        {
            Name = "Channel Front",
            Host = "203.0.113.10",
            Port = 7777,
            Players = 2,
            MaxPlayers = 32,
            Secret = "secret-a",
        };

        Assert.True(catalog.TryUpsert(req1, "10.0.0.5", 10_000L, null, out _, out _, out _));

        var req2 = req1 with { Players = 9, Whitelist = true };
        Assert.True(catalog.TryUpsert(req2, "10.0.0.5", 40_000L, null, out ServerRegistryEntry? updated, out _, out _));

        Assert.Equal(1, catalog.Count);
        Assert.Equal(9, updated!.Players);
        Assert.True(updated.Whitelist);
        Assert.Equal(40_000L, updated.LastSeenUtcMs);
    }

    [Fact]
    public void OwnerSecret_PreventsSpoofedOverwriteAndDelete()
    {
        var catalog = new ServerRegistryCatalog(ttlMs: 90_000L);
        var original = new ServerHeartbeatRequest
        {
            Name = "Official Server",
            Host = "203.0.113.25",
            Port = 7777,
            Players = 5,
            MaxPlayers = 64,
            Secret = "correct-horse",
        };

        Assert.True(catalog.TryUpsert(original, "203.0.113.25", 1_000L, null, out _, out _, out _));

        // Wrong secret overwrite fails.
        var spoof = original with { Name = "Hijacked", Secret = "wrong-secret" };
        Assert.False(catalog.TryUpsert(spoof, "198.51.100.99", 5_000L, null, out _, out RegistryErrorCode err1, out _));
        Assert.Equal(RegistryErrorCode.Forbidden, err1);

        // Missing secret overwrite fails.
        var noSecret = original with { Name = "Hijacked", Secret = null };
        Assert.False(catalog.TryUpsert(noSecret, "198.51.100.99", 5_000L, null, out _, out RegistryErrorCode err2, out _));
        Assert.Equal(RegistryErrorCode.Forbidden, err2);

        // Wrong secret delete fails.
        Assert.False(catalog.TryRemove("203.0.113.25", 7777, "198.51.100.99", "wrong-secret", null, 5_000L, out bool removed1, out RegistryErrorCode err3, out _));
        Assert.False(removed1);
        Assert.Equal(RegistryErrorCode.Forbidden, err3);

        // Matching secret delete succeeds.
        Assert.True(catalog.TryRemove("203.0.113.25", 7777, "203.0.113.25", "correct-horse", null, 5_000L, out bool removed2, out RegistryErrorCode err4, out _));
        Assert.True(removed2);
        Assert.Equal(RegistryErrorCode.None, err4);
        Assert.Equal(0, catalog.Count);
    }

    [Fact]
    public void SharedBearerToken_IsEnforcedWhenConfigured()
    {
        var catalog = new ServerRegistryCatalog(sharedBearerToken: "top-secret-token");
        var req = new ServerHeartbeatRequest
        {
            Name = "Private Wing",
            Host = "198.51.100.12",
            Port = 7777,
        };

        Assert.False(catalog.TryUpsert(req, "198.51.100.12", 1_000L, null, out _, out RegistryErrorCode err1, out _));
        Assert.Equal(RegistryErrorCode.Unauthorized, err1);

        Assert.False(catalog.TryUpsert(req, "198.51.100.12", 1_000L, "wrong-token", out _, out RegistryErrorCode err2, out _));
        Assert.Equal(RegistryErrorCode.Unauthorized, err2);

        Assert.True(catalog.TryUpsert(req, "198.51.100.12", 1_000L, "top-secret-token", out _, out _, out _));

        Assert.False(catalog.TryRemove("198.51.100.12", 7777, "198.51.100.12", null, "wrong", 2_000L, out _, out RegistryErrorCode err3, out _));
        Assert.Equal(RegistryErrorCode.Unauthorized, err3);

        Assert.True(catalog.TryRemove("198.51.100.12", 7777, "198.51.100.12", null, "top-secret-token", 2_000L, out bool removed, out _, out _));
        Assert.True(removed);
    }

    [Fact]
    public void TtlExpiry_PrunesStaleServersDeterministically()
    {
        var catalog = new ServerRegistryCatalog(ttlMs: 90_000L);
        Assert.True(catalog.TryUpsert(
            new ServerHeartbeatRequest { Name = "Old Server", Host = "198.51.100.1", Port = 7777, Secret = "s1" },
            "198.51.100.1", 10_000L, null, out _, out _, out _));
        Assert.True(catalog.TryUpsert(
            new ServerHeartbeatRequest { Name = "Fresh Server", Host = "198.51.100.2", Port = 7777, Secret = "s2" },
            "198.51.100.2", 50_000L, null, out _, out _, out _));

        // At 100_000 ms, Old Server delta = 90_000 (not > 90_000), still alive.
        ServerListResponse atBoundary = catalog.Query(null, 100_000L);
        Assert.Equal(2, atBoundary.Servers.Count);

        // At 100_001 ms, Old Server delta = 90_001 > 90_000 -> pruned.
        ServerListResponse afterExpiry = catalog.Query(null, 100_001L);
        Assert.Single(afterExpiry.Servers);
        Assert.Equal("Fresh Server", afterExpiry.Servers[0].Name);

        // After expiry, a new instance can reclaim the old host:port without the old secret.
        Assert.True(catalog.TryUpsert(
            new ServerHeartbeatRequest { Name = "Reclaimed", Host = "198.51.100.1", Port = 7777, Secret = "s3" },
            "198.51.100.1", 100_001L, null, out _, out _, out _));
    }

    [Fact]
    public void CapacityCap_EnforcesLimitAndFreesAfterExpiry()
    {
        var catalog = new ServerRegistryCatalog(maxServers: 2, ttlMs: 1_000L);
        Assert.True(catalog.TryUpsert(new ServerHeartbeatRequest { Name = "S1", Host = "198.51.100.1", Port = 7777 }, "198.51.100.1", 100L, null, out _, out _, out _));
        Assert.True(catalog.TryUpsert(new ServerHeartbeatRequest { Name = "S2", Host = "198.51.100.2", Port = 7777 }, "198.51.100.2", 200L, null, out _, out _, out _));

        // Updating S1 still succeeds at cap.
        Assert.True(catalog.TryUpsert(new ServerHeartbeatRequest { Name = "S1", Host = "198.51.100.1", Port = 7777, Players = 1 }, "198.51.100.1", 300L, null, out _, out _, out _));

        // New S3 rejected at cap.
        Assert.False(catalog.TryUpsert(new ServerHeartbeatRequest { Name = "S3", Host = "198.51.100.3", Port = 7777 }, "198.51.100.3", 300L, null, out _, out RegistryErrorCode capErr, out _));
        Assert.Equal(RegistryErrorCode.CapacityReached, capErr);

        // After S2 expires at 1_201, S3 is accepted.
        Assert.True(catalog.TryUpsert(new ServerHeartbeatRequest { Name = "S3", Host = "198.51.100.3", Port = 7777 }, "198.51.100.3", 1_201L, null, out _, out _, out _));
    }

    [Theory]
    [InlineData("", "198.51.100.1", 7777, "normandy-1944", "calm", 0, 64, "1")] // empty name
    [InlineData("1234567890123456789012345678901234567890123456789", "198.51.100.1", 7777, "normandy-1944", "calm", 0, 64, "1")] // name > 48
    [InlineData("Bad\nName", "198.51.100.1", 7777, "normandy-1944", "calm", 0, 64, "1")] // control char
    [InlineData("Valid", "198.51.100.1", 0, "normandy-1944", "calm", 0, 64, "1")] // port 0
    [InlineData("Valid", "198.51.100.1", 65536, "normandy-1944", "calm", 0, 64, "1")] // port > 65535
    [InlineData("Valid", "0.0.0.0", 7777, "normandy-1944", "calm", 0, 64, "1")] // unspecified IPv4
    [InlineData("Valid", "host.example.com:7777", 7777, "normandy-1944", "calm", 0, 64, "1")] // host:port smuggling
    [InlineData("Valid", "http://bad.example.com", 7777, "normandy-1944", "calm", 0, 64, "1")] // scheme/slash
    [InlineData("Valid", "198.51.100.1", 7777, "normandy-1944-very-long-theatre-id", "calm", 0, 64, "1")] // theatre > 32
    [InlineData("Valid", "198.51.100.1", 7777, "normandy-1944", "weather-preset-longer-than-32-chars", 0, 64, "1")] // weather > 32
    [InlineData("Valid", "198.51.100.1", 7777, "normandy-1944", "calm", -1, 64, "1")] // negative players
    [InlineData("Valid", "198.51.100.1", 7777, "normandy-1944", "calm", 65, 64, "1")] // players > maxPlayers
    [InlineData("Valid", "198.51.100.1", 7777, "normandy-1944", "calm", 1, 256, "1")] // maxPlayers > 255
    [InlineData("Valid", "198.51.100.1", 7777, "normandy-1944", "calm", 0, 64, "bad version")] // space in version
    public void Validation_RejectsOutOfBoundsOrMalformedFields(
        string name, string host, int port, string theatre, string weather,
        int players, int maxPlayers, string version)
    {
        var req = new ServerHeartbeatRequest
        {
            Name = name,
            Host = host,
            Port = port,
            Theatre = theatre,
            WeatherPreset = weather,
            Players = players,
            MaxPlayers = maxPlayers,
            Version = version,
        };

        bool ok = ServerRegistryModel.TryValidateAndNormalizeHeartbeat(
            req, host, 1_000L, out ServerRegistryEntry? entry, out string error);

        Assert.False(ok);
        Assert.Null(entry);
        Assert.False(string.IsNullOrEmpty(error));
    }

    [Fact]
    public void Query_FiltersAndSortsDeterministically()
    {
        var catalog = new ServerRegistryCatalog();
        catalog.TryUpsert(new ServerHeartbeatRequest
        {
            Name = "Beta Squad",
            Host = "198.51.100.2",
            Port = 7777,
            Theatre = "europe-1944",
            Players = 8,
            MaxPlayers = 64,
            HasPassword = false,
            Whitelist = true,
            Version = "1-globe",
        }, "198.51.100.2", 1_000L, null, out _, out _, out _);

        catalog.TryUpsert(new ServerHeartbeatRequest
        {
            Name = "Alpha Wing",
            Host = "198.51.100.1",
            Port = 7778,
            Theatre = "normandy-1944",
            Players = 8,
            MaxPlayers = 8,
            HasPassword = true,
            Whitelist = false,
            Version = "1",
        }, "198.51.100.1", 2_000L, null, out _, out _, out _);

        catalog.TryUpsert(new ServerHeartbeatRequest
        {
            Name = "Charlie Training",
            Host = "198.51.100.3",
            Port = 7779,
            Theatre = "normandy-1944",
            Players = 12,
            MaxPlayers = 64,
            HasPassword = false,
            Whitelist = false,
            Version = "1",
        }, "198.51.100.3", 3_000L, null, out _, out _, out _);

        // Default sort: PlayersDesc, tie-broken by NameAsc.
        ServerListResponse all = catalog.Query(null, 4_000L);
        Assert.Equal(new[] { "Charlie Training", "Alpha Wing", "Beta Squad" },
            all.Servers.Select(s => s.Name).ToArray());

        // Filter by version + hideFull.
        ServerListResponse filtered = catalog.Query(new ServerRegistryQuery
        {
            Version = "1",
            HideFull = true,
        }, 4_000L);
        Assert.Single(filtered.Servers);
        Assert.Equal("Charlie Training", filtered.Servers[0].Name);

        // Filter by IP + port.
        ServerListResponse byIpPort = catalog.Query(new ServerRegistryQuery
        {
            HostFilter = "100.2",
            Port = 7777,
        }, 4_000L);
        Assert.Single(byIpPort.Servers);
        Assert.Equal("Beta Squad", byIpPort.Servers[0].Name);

        // Filter by SearchText + Whitelist.
        ServerListResponse bySearch = catalog.Query(new ServerRegistryQuery
        {
            SearchText = "squad",
            Whitelist = true,
        }, 4_000L);
        Assert.Single(bySearch.Servers);
        Assert.Equal("Beta Squad", bySearch.Servers[0].Name);
    }

    [Fact]
    public void JsonRoundTrip_IsDeterministicAndNeverLeaksSecret()
    {
        var req = new ServerHeartbeatRequest
        {
            Name = "Normandy Ace",
            Host = "203.0.113.5",
            Port = 7777,
            Theatre = "normandy-1944",
            WeatherPreset = "storm",
            Players = 6,
            MaxPlayers = 64,
            HasPassword = true,
            Whitelist = true,
            Version = "1",
            Secret = "do-not-expose-me",
        };

        string reqJson = ServerRegistryModel.SerializeHeartbeatRequest(req);
        Assert.True(ServerRegistryModel.TryParseHeartbeatRequest(reqJson, out ServerHeartbeatRequest? parsedReq, out string parseErr), parseErr);
        Assert.Equal(req, parsedReq);

        var catalog = new ServerRegistryCatalog();
        Assert.True(catalog.TryUpsert(parsedReq!, "203.0.113.5", 123_456L, null, out _, out _, out _));

        ServerListResponse list = catalog.Query(null, 123_456L);
        string listJson = ServerRegistryModel.SerializeListResponse(list);
        Assert.DoesNotContain("do-not-expose-me", listJson, StringComparison.Ordinal);

        Assert.True(ServerRegistryModel.TryParseListResponse(listJson, out ServerListResponse? parsedList));
        Assert.NotNull(parsedList);
        Assert.Single(parsedList!.Servers);
        Assert.Equal("Normandy Ace", parsedList.Servers[0].Name);
        Assert.Equal("203.0.113.5", parsedList.Servers[0].Host);
        Assert.Equal(7777, parsedList.Servers[0].Port);
        Assert.True(parsedList.Servers[0].HasPassword);
        Assert.True(parsedList.Servers[0].Whitelist);
        Assert.Equal("storm", parsedList.Servers[0].WeatherPreset);
    }

    [Fact]
    public void FormatBrowserEntry_FormatsLanAndInternetWithMarkers()
    {
        string lan = ServerRegistryModel.FormatBrowserEntry(
            ServerSource.Lan, "Local Server", "192.168.1.10", 7777, 1, 64,
            hasPassword: true, whitelist: false);
        Assert.Equal("[LAN] [PW] Local Server   1/64   192.168.1.10:7777", lan);

        string inet = ServerRegistryModel.FormatBrowserEntry(
            ServerSource.Internet, "Europe Realism", "2001:db8::1", 7778, 12, 64,
            hasPassword: true, whitelist: true, theatre: "europe-1944");
        Assert.Equal("[INET] [PW] [WL] Europe Realism   12/64   europe-1944   [2001:db8::1]:7778", inet);
    }
}
