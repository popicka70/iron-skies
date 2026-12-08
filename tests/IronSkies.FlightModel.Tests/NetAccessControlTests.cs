using System.Text.Json;
using IronSkies.FlightModel.Net;

namespace IronSkies.FlightModel.Tests;

public sealed class NetAccessControlTests
{
    private sealed class FakeAdminHost : IServerAdminHost
    {
        public NetAccessControl AccessControl { get; } = new();
        public int ServerTick { get; set; } = 120;
        public int MaxPlayers { get; set; } = 64;
        public List<ConnectedPeerInfo> Peers { get; } = new();
        public List<(long PeerId, string Reason)> Kicked { get; } = new();
        public List<string> Notices { get; } = new();

        public IReadOnlyList<ConnectedPeerInfo> GetConnectedPeers() => Peers;

        public bool KickPeer(long peerId, string reason)
        {
            int idx = Peers.FindIndex(p => p.PeerId == peerId);
            if (idx < 0)
            {
                return false;
            }

            Peers.RemoveAt(idx);
            Kicked.Add((peerId, reason));
            return true;
        }

        public void BroadcastNotice(string message) => Notices.Add(message);
    }

    [Fact]
    public void Unconfigured_AllowsAllWithZeroImpact()
    {
        var ac = new NetAccessControl();
        Assert.False(ac.IsConfigured);
        Assert.False(ac.WhitelistEnabled);
        Assert.Equal(0, ac.WhitelistCount);
        Assert.Equal(0, ac.BanCount);

        Assert.Equal(AccessDecisionKind.Allowed, ac.Evaluate(null, null).Kind);
        Assert.Equal(AccessDecisionKind.Allowed, ac.Evaluate("", "127.0.0.1").Kind);
        Assert.Equal(AccessDecisionKind.Allowed, ac.Evaluate("PilotOne", "::1").Kind);
    }

    [Fact]
    public void Whitelist_CaseInsensitiveCallsignAndIpCidr()
    {
        var ac = new NetAccessControl { WhitelistEnabled = true };
        Assert.True(ac.AddWhitelist("  RedLeader  "));
        Assert.False(ac.AddWhitelist("redleader")); // case-insensitive duplicate
        Assert.True(ac.AddWhitelist("10.24.0.0/16"));
        Assert.True(ac.AddWhitelist("fe80::/10"));

        Assert.Equal(AccessDecisionKind.Allowed, ac.Evaluate("redleader", "198.51.100.5").Kind);
        Assert.Equal(AccessDecisionKind.Allowed, ac.Evaluate("REDLEADER", "198.51.100.5").Kind);
        Assert.Equal(AccessDecisionKind.Allowed, ac.Evaluate("", "10.24.99.1").Kind);
        Assert.Equal(AccessDecisionKind.Allowed, ac.Evaluate(null, "::ffff:10.24.1.2").Kind);
        Assert.Equal(AccessDecisionKind.Allowed, ac.Evaluate(null, "fe80::1").Kind);

        Assert.Equal(AccessDecisionKind.NotWhitelisted, ac.Evaluate("BlueTwo", "198.51.100.5").Kind);
        Assert.Equal(AccessDecisionKind.NotWhitelisted, ac.Evaluate("", "198.51.100.5").Kind);
        Assert.Equal(AccessDecisionKind.NotWhitelisted, ac.Evaluate(null, null).Kind);

        Assert.True(ac.RemoveWhitelist("REDLEADER"));
        Assert.False(ac.RemoveWhitelist("redleader"));
        Assert.Equal(AccessDecisionKind.NotWhitelisted, ac.Evaluate("RedLeader", "198.51.100.5").Kind);

        ac.WhitelistEnabled = false;
        Assert.Equal(AccessDecisionKind.Allowed, ac.Evaluate("BlueTwo", "198.51.100.5").Kind);
    }

    [Fact]
    public void Ban_OverridesWhitelist_AndSupportsExpiryAndUnban()
    {
        var ac = new NetAccessControl { WhitelistEnabled = true };
        ac.AddWhitelist("AcePilot");
        ac.AddWhitelist("192.168.10.5");

        ac.AddBan("acepilot", "ramming", expiresAtUnixSeconds: 2000);
        ac.AddBan("192.168.10.0/24", "subnet ban");

        AccessDecision callsignBan = ac.Evaluate("AcePilot", "203.0.113.1", nowUnixSeconds: 1500);
        Assert.Equal(AccessDecisionKind.Banned, callsignBan.Kind);
        Assert.Equal("ramming", callsignBan.Reason);

        AccessDecision ipBan = ac.Evaluate("SomeoneElse", "::ffff:192.168.10.5", nowUnixSeconds: 1500);
        Assert.Equal(AccessDecisionKind.Banned, ipBan.Kind);
        Assert.Equal("subnet ban", ipBan.Reason);

        // Once the temporary callsign ban expires, the whitelisted callsign is allowed again.
        Assert.Equal(
            AccessDecisionKind.Allowed,
            ac.Evaluate("AcePilot", "203.0.113.1", nowUnixSeconds: 2000).Kind);
        Assert.Equal(1, ac.PruneExpiredBans(2000));
        Assert.Equal(1, ac.BanCount);

        Assert.True(ac.RemoveBan("192.168.10.99/24")); // normalized network address 192.168.10.0/24
        Assert.False(ac.RemoveBan("192.168.10.0/24"));
        Assert.Equal(0, ac.BanCount);
        Assert.Equal(AccessDecisionKind.Allowed, ac.Evaluate("Someone", "192.168.10.5", 2000).Kind);
    }

    [Fact]
    public void AtomicJsonPersistence_RoundTripsWhitelistAndBanlist()
    {
        string tempDir = Path.Combine(Path.GetTempPath(), $"ironskies_ac_{Guid.NewGuid():N}");
        Directory.CreateDirectory(tempDir);
        try
        {
            string wlPath = Path.Combine(tempDir, "nested", "whitelist.json");
            string blPath = Path.Combine(tempDir, "nested", "banlist.json");

            var original = new NetAccessControl
            {
                WhitelistEnabled = true,
                WhitelistPath = wlPath,
                BanlistPath = blPath,
            };
            original.AddWhitelist("SpitfireOne");
            original.AddWhitelist("10.0.0.0/8");
            original.AddBan("Griefer", "teamkill", expiresAtUnixSeconds: 5000);
            original.AddBan("203.0.113.44", "abuse");

            original.SaveWhitelist();
            original.SaveBanlist(nowUnixSeconds: 1000);

            Assert.True(File.Exists(wlPath));
            Assert.True(File.Exists(blPath));
            Assert.Empty(Directory.GetFiles(Path.GetDirectoryName(wlPath)!, "*.tmp.*"));

            var reloaded = new NetAccessControl();
            reloaded.LoadWhitelist(wlPath);
            reloaded.LoadBanlist(blPath);

            Assert.True(reloaded.WhitelistEnabled);
            Assert.Equal(2, reloaded.WhitelistCount);
            Assert.Equal(2, reloaded.BanCount);
            Assert.Equal(AccessDecisionKind.Allowed, reloaded.Evaluate("spitfireone", "198.51.100.1", 1000).Kind);
            Assert.Equal(AccessDecisionKind.Allowed, reloaded.Evaluate("", "10.99.1.2", 1000).Kind);
            Assert.Equal(AccessDecisionKind.Banned, reloaded.Evaluate("GRIEFER", "10.99.1.2", 1000).Kind);
            Assert.Equal(AccessDecisionKind.Banned, reloaded.Evaluate("SpitfireOne", "203.0.113.44", 1000).Kind);

            // Also verify simple array JSON compatibility.
            var arrayLoaded = new NetAccessControl();
            arrayLoaded.ParseWhitelistJson("""["Alpha", "172.16.0.0/12"]""");
            Assert.True(arrayLoaded.WhitelistEnabled);
            Assert.Equal(AccessDecisionKind.Allowed, arrayLoaded.Evaluate("alpha", "1.1.1.1").Kind);
            arrayLoaded.ParseBanlistJson("""["BadActor", "198.51.100.77"]""");
            Assert.Equal(AccessDecisionKind.Banned, arrayLoaded.Evaluate("badactor", "1.1.1.1").Kind);
            Assert.Equal(AccessDecisionKind.Banned, arrayLoaded.Evaluate("Alpha", "198.51.100.77").Kind);
        }
        finally
        {
            if (Directory.Exists(tempDir))
            {
                Directory.Delete(tempDir, recursive: true);
            }
        }
    }

    [Fact]
    public void MalformedInputGuards_RejectInvalidEntriesAndJson()
    {
        var ac = new NetAccessControl();
        Assert.False(ac.AddWhitelist(null));
        Assert.False(ac.AddWhitelist("   "));
        Assert.False(ac.AddWhitelist("bad\ncallsign"));
        Assert.False(ac.AddWhitelist(new string('a', 65)));
        Assert.False(ac.AddBan(""));
        Assert.False(ac.AddBan("\t"));

        // Bare integers or partial octets must NOT be treated as IPv4 rules.
        Assert.False(NetAccessControl.IsValidIpOrCidr("42"));
        Assert.False(NetAccessControl.IsValidIpOrCidr("10.0"));
        Assert.False(NetAccessControl.IsValidIpOrCidr("192.168.1.1/33"));
        Assert.False(NetAccessControl.IsValidIpOrCidr("192.168.1.1/-1"));
        Assert.False(NetAccessControl.IsValidIpOrCidr("192.168.1.1/1/2"));
        Assert.True(NetAccessControl.IsValidIpOrCidr("192.168.1.0/24"));
        Assert.True(NetAccessControl.IsValidIpOrCidr("::1"));

        Assert.ThrowsAny<Exception>(() => ac.ParseWhitelistJson("not json"));
        Assert.Throws<FormatException>(() => ac.ParseWhitelistJson("123"));
        Assert.Throws<FormatException>(() => ac.ParseWhitelistJson("""{"enabled": "yes", "entries": []}"""));
        Assert.Throws<FormatException>(() => ac.ParseWhitelistJson("""[123]"""));
        Assert.Throws<FormatException>(() => ac.ParseBanlistJson("""[{"reason": "missing entry"}]"""));
    }

    [Fact]
    public void AdminCommands_ExecuteAllOperationsAndPersist()
    {
        string tempDir = Path.Combine(Path.GetTempPath(), $"ironskies_cmd_{Guid.NewGuid():N}");
        Directory.CreateDirectory(tempDir);
        try
        {
            var host = new FakeAdminHost();
            host.AccessControl.WhitelistPath = Path.Combine(tempDir, "whitelist.json");
            host.AccessControl.BanlistPath = Path.Combine(tempDir, "banlist.json");
            host.Peers.Add(new ConnectedPeerInfo(101, 1, "Red One", "10.0.0.10", "spitfire-mk9"));
            host.Peers.Add(new ConnectedPeerInfo(102, 2, "BlueTwo", "10.0.0.11", "bf109-g6"));

            AdminCommandResult help = ServerAdminCommands.Execute("help", host);
            Assert.True(help.Ok);
            Assert.Contains("whitelist", help.Output);

            AdminCommandResult status = ServerAdminCommands.Execute("status", host);
            Assert.True(status.Ok);
            Assert.Contains("players=2/64", status.Output);
            Assert.Contains("Red One", status.Output);
            Assert.Contains("BlueTwo", status.Output);

            AdminCommandResult say = ServerAdminCommands.Execute("say Mission starts in 60s", host);
            Assert.True(say.Ok);
            Assert.Equal(["Mission starts in 60s"], host.Notices);

            AdminCommandResult kick = ServerAdminCommands.Execute("kick \"Red One\" AFK on runway", host);
            Assert.True(kick.Ok);
            Assert.Single(host.Kicked);
            Assert.Equal((101L, "AFK on runway"), host.Kicked[0]);

            AdminCommandResult ban = ServerAdminCommands.Execute("ban 102 griefing", host, nowUnixSeconds: 100);
            Assert.True(ban.Ok);
            Assert.True(ban.ModifiedAccessControl);
            Assert.Empty(host.Peers);
            Assert.Equal(AccessDecisionKind.Banned, host.AccessControl.Evaluate("bluetwo", "10.0.0.11", 100).Kind);
            Assert.True(File.Exists(host.AccessControl.BanlistPath));

            AdminCommandResult banlist = ServerAdminCommands.Execute("banlist", host, nowUnixSeconds: 100);
            Assert.True(banlist.Ok);
            Assert.Contains("BlueTwo (griefing)", banlist.Output);

            AdminCommandResult unban = ServerAdminCommands.Execute("unban bluetwo", host, nowUnixSeconds: 100);
            Assert.True(unban.Ok);
            Assert.Equal(0, host.AccessControl.BanCount);

            Assert.True(ServerAdminCommands.Execute("whitelist on", host).Ok);
            Assert.True(ServerAdminCommands.Execute("whitelist add \"Red One\"", host).Ok);
            Assert.True(ServerAdminCommands.Execute("whitelist add 10.0.0.0/24", host).Ok);
            AdminCommandResult wlList = ServerAdminCommands.Execute("whitelist list", host);
            Assert.True(wlList.Ok);
            Assert.Contains("Whitelist on (2):", wlList.Output);
            Assert.Contains("Red One", wlList.Output);
            Assert.Contains("10.0.0.0/24", wlList.Output);
            Assert.True(File.Exists(host.AccessControl.WhitelistPath));

            Assert.True(ServerAdminCommands.Execute("whitelist remove \"red one\"", host).Ok);
            Assert.True(ServerAdminCommands.Execute("whitelist off", host).Ok);
            Assert.False(host.AccessControl.WhitelistEnabled);
        }
        finally
        {
            if (Directory.Exists(tempDir))
            {
                Directory.Delete(tempDir, recursive: true);
            }
        }
    }

    [Fact]
    public void AdminCommands_RejectMalformedOrInvalidCommands()
    {
        var host = new FakeAdminHost();
        host.Peers.Add(new ConnectedPeerInfo(10, 1, "Dup", "127.0.0.1", "spitfire-mk9"));
        host.Peers.Add(new ConnectedPeerInfo(11, 2, "Dup", "127.0.0.1", "bf109-g6"));

        Assert.False(ServerAdminCommands.Execute("", host).Ok);
        Assert.False(ServerAdminCommands.Execute("   ", host).Ok);
        Assert.False(ServerAdminCommands.Execute(new string('x', 5000), host).Ok);
        Assert.False(ServerAdminCommands.Execute("kick \"unclosed", host).Ok);
        Assert.False(ServerAdminCommands.Execute("unknowncmd", host).Ok);
        Assert.False(ServerAdminCommands.Execute("kick", host).Ok);
        Assert.False(ServerAdminCommands.Execute("kick Dup", host).Ok); // ambiguous without peerId
        Assert.False(ServerAdminCommands.Execute("kick Nobody", host).Ok);
        Assert.False(ServerAdminCommands.Execute("unban Nobody", host).Ok);
        Assert.False(ServerAdminCommands.Execute("whitelist badsub", host).Ok);
        Assert.False(ServerAdminCommands.Execute("say", host).Ok);
    }

    [Fact]
    public void WireMessages_CallsignAndServerNoticeRoundTrip_LegacyIdsUnchanged()
    {
        Assert.Equal(25, NetProtocol.TypeWeatherMap);
        Assert.Equal(26, NetProtocol.TypeCallsign);
        Assert.Equal(27, NetProtocol.TypeServerNotice);

        byte[] callsignPacket = NetProtocol.EncodeCallsign("  WingLeader 1 ");
        Assert.True(NetProtocol.TryDecodeCallsign(callsignPacket, out string decodedCallsign));
        Assert.Equal("WingLeader 1", decodedCallsign);
        Assert.False(NetProtocol.TryDecodeJoinRequest(callsignPacket, out _));

        // Multi-byte UTF-8 notice truncation preserves valid UTF-8 characters.
        string longNotice = new string('é', 200);
        byte[] noticePacket = NetProtocol.EncodeServerNotice(longNotice);
        Assert.True(noticePacket.Length <= 2 + NetProtocol.MaxServerNoticeUtf8Bytes);
        Assert.True(NetProtocol.TryDecodeServerNotice(noticePacket, out string decodedNotice));
        Assert.DoesNotContain('\uFFFD', decodedNotice);
        Assert.True(decodedNotice.Length > 100);
    }
}
