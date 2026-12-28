using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text.Json;
using System.Text.RegularExpressions;
using IronSkies.FlightModel.Net;
using Xunit;

namespace IronSkies.FlightModel.Tests;

public sealed class ServerSecurityAndRollingLogTests
{
    [Fact]
    public void IpNormalization_LoopbackExemption_AndTrustedCidrs()
    {
        Assert.Equal("203.0.113.42", ServerIngressGuard.NormalizeIp("::ffff:203.0.113.42"));
        Assert.Equal("127.0.0.1", ServerIngressGuard.NormalizeIp(" 127.0.0.1 "));
        Assert.Equal(string.Empty, ServerIngressGuard.NormalizeIp("not-an-ip\n{\"fake\":1}"));

        Assert.True(ServerIngressGuard.TryValidateIpOrCidr("198.51.100.7"));
        Assert.True(ServerIngressGuard.TryValidateIpOrCidr("10.20.0.0/16"));
        Assert.True(ServerIngressGuard.TryValidateIpOrCidr("2001:db8::/32"));
        Assert.False(ServerIngressGuard.TryValidateIpOrCidr("10.0.0.0/0"));
        Assert.False(ServerIngressGuard.TryValidateIpOrCidr("10.0.0.0/33"));
        Assert.False(ServerIngressGuard.TryValidateIpOrCidr("bad-host"));

        var invalid = new List<string>();
        var guard = new ServerIngressGuard(
            new ServerIngressConfig
            {
                RateLimitLoopback = false,
                TrustedIps = new[] { "10.20.0.0/16", "2001:db8::/32", "garbage" },
            },
            invalid);

        Assert.Single(invalid);
        Assert.Equal("garbage", invalid[0]);
        Assert.True(guard.IsTrustedIp("127.0.0.1"));
        Assert.True(guard.IsTrustedIp("::1"));
        Assert.True(guard.IsTrustedIp("::ffff:127.0.0.1"));
        Assert.True(guard.IsTrustedIp("10.20.99.5"));
        Assert.True(guard.IsTrustedIp("::ffff:10.20.99.5"));
        Assert.True(guard.IsTrustedIp("2001:db8:abcd::1"));
        Assert.False(guard.IsTrustedIp("10.21.0.1"));
        Assert.False(guard.IsTrustedIp("203.0.113.5"));

        var strictLoopback = new ServerIngressGuard(new ServerIngressConfig { RateLimitLoopback = true });
        Assert.False(strictLoopback.IsTrustedIp("127.0.0.1"));
    }

    [Fact]
    public void ConnectRateLimit_PendingCaps_AndGlobalPendingProtection()
    {
        var guard = new ServerIngressGuard(new ServerIngressConfig
        {
            MaxConnectsPer10Seconds = 4,
            MaxConnectsPer60Seconds = 10,
            MaxPendingPerIp = 2,
            MaxActivePerIp = 3,
            MaxGlobalPending = 5,
            StrikesToAutoBan = 3,
            FirstBanSeconds = 900,
        });

        long now = 1_700_000_000;

        // Global pending cap rejects innocent IP cleanly without auto-banning it.
        IngressDecision globalCap = guard.EvaluateConnect(1, "198.51.100.10", currentGlobalPending: 5, now);
        Assert.Equal(IngressVerdictKind.RejectConnection, globalCap.Verdict);
        Assert.Equal(IngressViolationReason.GlobalPendingLimit, globalCap.Reason);
        Assert.False(guard.IsIpAutoBanned("198.51.100.10", now, out _));

        // Single IP can hold up to 2 pending; 3rd concurrent pending rejected.
        Assert.True(guard.EvaluateConnect(10, "203.0.113.1", currentGlobalPending: 0, now).IsAllowed);
        Assert.True(guard.EvaluateConnect(11, "203.0.113.1", currentGlobalPending: 1, now).IsAllowed);
        IngressDecision thirdPending = guard.EvaluateConnect(12, "203.0.113.1", currentGlobalPending: 2, now);
        Assert.Equal(IngressVerdictKind.RejectConnection, thirdPending.Verdict);
        Assert.Equal(IngressViolationReason.PendingPerIpLimit, thirdPending.Reason);

        // Promote both to active lobby/flight -> frees pending slots, up to MaxActivePerIp = 3.
        guard.PromotePeerStage(10, IngressPeerStage.Lobby);
        guard.PromotePeerStage(11, IngressPeerStage.InFlight);
        Assert.True(guard.EvaluateConnect(13, "203.0.113.1", currentGlobalPending: 0, now + 11).IsAllowed);
        guard.PromotePeerStage(13, IngressPeerStage.InFlight);
        IngressDecision fourthActive = guard.EvaluateConnect(14, "203.0.113.1", currentGlobalPending: 0, now + 11);
        Assert.Equal(IngressVerdictKind.RejectConnection, fourthActive.Verdict);
        Assert.Equal(IngressViolationReason.ActivePerIpLimit, fourthActive.Reason);

        // Severe rapid reconnect flood triggers immediate auto-ban.
        string floodIp = "203.0.113.99";
        IngressDecision last = default;
        for (int i = 0; i < 10; i++)
        {
            long pid = 100 + i;
            last = guard.EvaluateConnect(pid, floodIp, currentGlobalPending: 0, now);
            if (last.IsAllowed)
            {
                guard.OnPeerDisconnected(pid);
            }
            else if (last.IssuedAutoBan)
            {
                break;
            }
        }

        Assert.True(last.IssuedAutoBan);
        Assert.Equal(IngressViolationReason.ConnectRateLimit, last.Reason);
        Assert.Equal(1, last.OffenseCount);
        Assert.Equal(900, last.BanDurationSeconds);
        Assert.True(guard.IsIpAutoBanned(floodIp, now + 100, out ActiveAutoBanInfo ban));
        Assert.Equal("connect_rate_limit", ban.Reason);

        // Subsequent attempts while banned are rejected with log deduplication.
        IngressDecision dup1 = guard.EvaluateConnect(201, floodIp, 0, now + 1);
        IngressDecision dup2 = guard.EvaluateConnect(202, floodIp, 0, now + 2);
        Assert.Equal(IngressVerdictKind.RejectConnection, dup1.Verdict);
        Assert.Equal(IngressViolationReason.AutoBanned, dup1.Reason);
        Assert.False(dup1.ShouldLog);
        Assert.False(dup2.ShouldLog);

        // After LogDedupeSeconds (30s), next rejected attempt logs with SuppressedSinceLastLog == 2.
        IngressDecision dupAfter = guard.EvaluateConnect(203, floodIp, 0, now + 35);
        Assert.True(dupAfter.ShouldLog);
        Assert.Equal(2, dupAfter.SuppressedSinceLastLog);
    }

    [Fact]
    public void PacketSizeCaps_PerStagePacketFlood_AndCommandFlood()
    {
        var guard = new ServerIngressGuard(new ServerIngressConfig
        {
            MaxPacketBytes = 2048,
            MaxOidcTokenPacketBytes = 8192,
            MaxPendingPacketsPerSecond = 10,
            MaxLobbyPacketsPerSecond = 20,
            MaxFlightPacketsPerSecond = 100,
            MaxBytesPerSecond = 32_000,
            MaxSortieRequestsPer10Seconds = 4,
            StrikesToAutoBan = 3,
        });

        long now = 1_700_000_000;
        Assert.True(guard.EvaluateConnect(1, "198.51.100.5", 0, now).IsAllowed);

        // OIDC token packet up to 8192 B is allowed; regular packet > 2048 B is dropped.
        byte[] oidcToken = new byte[4096];
        oidcToken[0] = OidcNetProtocol.TypeAuthOidcToken;
        Assert.True(guard.EvaluatePacket(1, oidcToken, now).IsAllowed);

        byte[] regularTooBig = new byte[2049];
        regularTooBig[0] = NetProtocol.TypeInput;
        IngressDecision bigDrop = guard.EvaluatePacket(1, regularTooBig, now);
        Assert.Equal(IngressVerdictKind.DropPacket, bigDrop.Verdict);
        Assert.Equal(IngressViolationReason.OversizedPacket, bigDrop.Reason);

        // Promote to Lobby; verify command flood limits SortieRequest.
        guard.PromotePeerStage(1, IngressPeerStage.Lobby);
        for (int i = 0; i < 4; i++)
        {
            Assert.True(guard.EvaluateCommand(1, IngressCommandKind.SortieRequest, now + 2).IsAllowed);
        }

        IngressDecision cmdDrop = guard.EvaluateCommand(1, IngressCommandKind.SortieRequest, now + 2);
        Assert.Equal(IngressVerdictKind.DropPacket, cmdDrop.Verdict);
        Assert.Equal(IngressViolationReason.CommandFlood, cmdDrop.Reason);

        // Severe packet flood (2x stage limit in 1 second) triggers immediate AutoBanAndDisconnect.
        Assert.True(guard.EvaluateConnect(2, "198.51.100.6", 0, now).IsAllowed);
        byte[] smallPkt = new byte[64];
        smallPkt[0] = NetProtocol.TypeInput;
        IngressDecision floodDecision = default;
        for (int i = 0; i < 25; i++)
        {
            floodDecision = guard.EvaluatePacket(2, smallPkt, now);
            if (floodDecision.IssuedAutoBan) break;
        }

        Assert.True(floodDecision.IssuedAutoBan);
        Assert.Equal(IngressViolationReason.PacketRateFlood, floodDecision.Reason);
    }

    [Fact]
    public void AuthFailureEscalation_ProgressiveBanLadder_Unban_AndPersistence()
    {
        string tmpDir = Path.Combine(Path.GetTempPath(), $"iron-skies-sec-test-{Guid.NewGuid():N}");
        Directory.CreateDirectory(tmpDir);
        try
        {
            string banFile = Path.Combine(tmpDir, "active-autobans.json");
            var cfg = new ServerIngressConfig
            {
                MaxAuthFailuresPer60Seconds = 3,
                FirstBanSeconds = 900,
                SecondBanSeconds = 3_600,
                ThirdBanSeconds = 86_400,
                EscalationMemorySeconds = 86_400,
                AutoBanPersistencePath = banFile,
            };
            var guard = new ServerIngressGuard(cfg);
            long now = 1_700_000_000;
            string attacker = "203.0.113.77";

            // Normal silent-refresh expired tokens (1-2 attempts) do not auto-ban.
            Assert.False(guard.RecordAuthFailure(1, attacker, isTokenExpired: true, now).IssuedAutoBan);
            Assert.False(guard.RecordAuthFailure(2, attacker, isTokenExpired: true, now + 1).IssuedAutoBan);

            // 3 bad passwords -> Offense #1 (900 s = 15 min).
            Assert.False(guard.RecordAuthFailure(3, attacker, isTokenExpired: false, now + 2).IssuedAutoBan);
            Assert.False(guard.RecordAuthFailure(4, attacker, isTokenExpired: false, now + 3).IssuedAutoBan);
            IngressDecision ban1 = guard.RecordAuthFailure(5, attacker, isTokenExpired: false, now + 4);
            Assert.True(ban1.IssuedAutoBan);
            Assert.Equal(1, ban1.OffenseCount);
            Assert.Equal(900, ban1.BanDurationSeconds);

            // Save & restore across restart verifies active ban persists.
            Assert.True(guard.SavePersistedAutoBansIfDirty(banFile, now + 4));
            var reloaded = new ServerIngressGuard(cfg);
            Assert.True(reloaded.LoadPersistedAutoBans(banFile, now + 100));
            Assert.True(reloaded.IsIpAutoBanned(attacker, now + 100, out ActiveAutoBanInfo restored));
            Assert.Equal(1, restored.OffenseCount);
            Assert.Equal("auth_failure_flood", restored.Reason);

            // Offense #2 after ban #1 expires -> 3,600 s (1 hr).
            long t2 = now + 1000;
            reloaded.PruneExpired(t2);
            Assert.False(reloaded.IsIpAutoBanned(attacker, t2, out _));
            reloaded.RecordAuthFailure(10, attacker, false, t2);
            reloaded.RecordAuthFailure(11, attacker, false, t2 + 1);
            IngressDecision ban2 = reloaded.RecordAuthFailure(12, attacker, false, t2 + 2);
            Assert.True(ban2.IssuedAutoBan);
            Assert.Equal(2, ban2.OffenseCount);
            Assert.Equal(3_600, ban2.BanDurationSeconds);

            // Offense #3 -> 86,400 s (24 hr).
            long t3 = t2 + 4000;
            reloaded.RecordAuthFailure(20, attacker, false, t3);
            reloaded.RecordAuthFailure(21, attacker, false, t3 + 1);
            IngressDecision ban3 = reloaded.RecordAuthFailure(22, attacker, false, t3 + 2);
            Assert.True(ban3.IssuedAutoBan);
            Assert.Equal(3, ban3.OffenseCount);
            Assert.Equal(86_400, ban3.BanDurationSeconds);

            // Unban clears immediately.
            Assert.True(reloaded.UnbanAutoIp(attacker));
            Assert.False(reloaded.IsIpAutoBanned(attacker, t3 + 10, out _));
        }
        finally
        {
            if (Directory.Exists(tmpDir)) Directory.Delete(tmpDir, recursive: true);
        }
    }

    [Fact]
    public void BoundedIpTable_EvictsStaleIdleEntriesUnderDistributedSpoofedIpStorm()
    {
        var guard = new ServerIngressGuard(new ServerIngressConfig
        {
            MaxTrackedIps = 64,
            MaxGlobalPending = 128,
        });

        long now = 1_700_000_000;
        for (int i = 0; i < 200; i++)
        {
            string ip = $"198.51.{(i / 250) % 255}.{(i % 250) + 1}";
            Assert.True(guard.EvaluateConnect(i + 1, ip, currentGlobalPending: 0, now + i).IsAllowed);
            guard.OnPeerDisconnected(i + 1);
        }

        Assert.True(guard.TrackedIpCount <= 64, $"Expected TrackedIpCount <= 64, got {guard.TrackedIpCount}");
    }

    [Fact]
    public void RollingLogger_RotatesBySize_PrunesByCountAndAge_SanitizesAndMatchesFail2banRegex()
    {
        string tmpDir = Path.Combine(Path.GetTempPath(), $"iron-skies-log-test-{Guid.NewGuid():N}");
        Directory.CreateDirectory(tmpDir);
        try
        {
            DateTimeOffset clock = new(2026, 12, 28, 18, 0, 0, TimeSpan.Zero);

            // Seed an old archive (45 days old) that must be pruned on startup (MaxAgeDays = 30).
            string ancientArchive = Path.Combine(tmpDir, "security.20261101-000000-001.jsonl");
            File.WriteAllText(ancientArchive, "{\"ts\":\"2026-11-01T00:00:00.000Z\",\"event\":\"old\"}\n");
            File.SetLastWriteTimeUtc(ancientArchive, clock.UtcDateTime.AddDays(-45));

            var cfg = new ServerRollingLogConfig
            {
                LogDirectory = tmpDir,
                MaxFileSizeBytesOverride = 350,
                MaxFilesPerStream = 4, // 1 active + up to 3 archives
                MaxAgeDays = 30,
            };

            using (var logger = new ServerRollingLogger(cfg, () => clock))
            {
                Assert.False(File.Exists(ancientArchive), "Archive older than MaxAgeDays must be pruned on startup.");

                for (int i = 0; i < 24; i++)
                {
                    clock = clock.AddSeconds(1);
                    Assert.True(logger.LogSecurity(
                        "auto_ban",
                        $"203.0.113.{10 + i}",
                        LogField.Str("reason", "packet_flood\r\n{\"injected\":true}"),
                        LogField.Int("offense", 1),
                        LogField.Int("duration_s", 900)));
                    Assert.True(logger.LogEvent(
                        "player_joined",
                        LogField.Int("peer", i + 1),
                        LogField.Str("callsign", $"Pilot{i}")));
                }

                logger.Flush(3000);
            }

            string[] secFiles = Directory.GetFiles(tmpDir, "security*.jsonl");
            string[] evtFiles = Directory.GetFiles(tmpDir, "events*.jsonl");
            Assert.True(secFiles.Length >= 2 && secFiles.Length <= 4,
                $"Expected 2..4 security files after rotation & pruning, got {secFiles.Length}");
            Assert.True(evtFiles.Length >= 2 && evtFiles.Length <= 4,
                $"Expected 2..4 event files after rotation & pruning, got {evtFiles.Length}");

            // Every line across all security files must be valid single-line JSON matching fail2ban regex.
            var fail2banRegex = new Regex(
                @"^\{\""ts\"":\""[^\""]+\"",\""event\"":\""auto_ban\"",\""ip\"":\""(?<host>[0-9a-fA-F.:]+)\""",
                RegexOptions.CultureInvariant);
            int matchedAutoBans = 0;
            foreach (string path in secFiles)
            {
                foreach (string line in File.ReadAllLines(path))
                {
                    using JsonDocument doc = JsonDocument.Parse(line);
                    Assert.DoesNotContain("\n", line);
                    Assert.DoesNotContain("\r", line);
                    Match m = fail2banRegex.Match(line);
                    Assert.True(m.Success, $"Line did not match fail2ban failregex: {line}");
                    matchedAutoBans++;
                }
            }

            Assert.True(matchedAutoBans > 0);
        }
        finally
        {
            if (Directory.Exists(tmpDir)) Directory.Delete(tmpDir, recursive: true);
        }
    }
}
