using System;
using System.Buffers.Binary;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Text;
using System.Text.Json;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.Online;
using IronSkies.FlightModel.World;
using Xunit;

namespace IronSkies.FlightModel.Tests;

[Collection(WallClockCollection.Name)]
[Trait("Category", WallClockCollection.Name)]
public sealed class OnlineLogbookAndPlaylistTests
{
    private const string SamplePlaylistJson = """
        {
          "version": 1,
          "id": "default-playlist",
          "title": "WW2 Europe & North Africa Campaign Playlist (1940-1945)",
          "loop": true,
          "operations": [
            "battle-of-britain-1940",
            "el-alamein-1942",
            "kursk-belgorod-1943",
            "normandy-breakout-1944",
            "ardennes-winter-1944",
            "defense-of-the-reich-1945"
          ]
        }
        """;

    private const string MinimalOperationJson = """
        {
          "version": 1,
          "id": "bob-test-1940",
          "title": "Battle of Britain Test",
          "theatre": "europe-1944",
          "missionDate": "1940-08-15",
          "utcStartHour": 10.0,
          "durationSeconds": 7200,
          "aoBounds": { "minLat": 50.5, "maxLat": 52.0, "minLon": -1.0, "maxLon": 2.5 },
          "weather": { "preset": "clear-summer", "semiDynamicSeed": 19400815, "evolving": false },
          "coalitions": [
            { "id": "allies", "displayName": "RAF", "initialTickets": 1000 },
            { "id": "axis", "displayName": "Luftwaffe", "initialTickets": 1000 }
          ],
          "airfields": [
            {
              "airfieldId": "raf-biggin-hill",
              "coalition": "allies",
              "tier": "forward",
              "spawnModes": ["apron", "runway"],
              "planeset": [{ "aircraftId": "spitfire-mk2a", "allowedLoadouts": [], "maxStock": -1 }]
            },
            {
              "airfieldId": "abbeville-drucat",
              "coalition": "axis",
              "tier": "forward",
              "spawnModes": ["apron", "runway"],
              "planeset": [{ "aircraftId": "bf109-f2", "allowedLoadouts": [""], "maxStock": -1 }]
            }
          ],
          "sectors": [
            { "id": "kent", "name": "Kent", "owner": "allies", "contested": true, "lat": 51.3, "lon": 0.1, "radiusKm": 30, "airfieldIds": ["raf-biggin-hill"] }
          ],
          "staticTargets": []
        }
        """;

    [Fact]
    public void OperationPlaylist_ParsesSchema_RotatesWithWrapAndClamping_AndSelectsBySlug()
    {
        OperationPlaylist playlist = OperationPlaylist.ParseJson(SamplePlaylistJson);
        Assert.Equal(1, playlist.Version);
        Assert.Equal("default-playlist", playlist.Id);
        Assert.Equal("WW2 Europe & North Africa Campaign Playlist (1940-1945)", playlist.Title);
        Assert.True(playlist.Loop);
        Assert.Equal(6, playlist.Count);
        Assert.Equal(6, playlist.OperationIds.Count);
        Assert.Equal("battle-of-britain-1940", playlist.GetCurrentOperationId());
        Assert.Equal(0, playlist.CurrentIndex);
        Assert.True(playlist.HasNext);

        // Advance through all 6 operations and verify clean wrap-around to index 0.
        Assert.Equal("el-alamein-1942", playlist.AdvanceNext());
        Assert.Equal("kursk-belgorod-1943", playlist.AdvanceNext());
        Assert.Equal("normandy-breakout-1944", playlist.AdvanceNext());
        Assert.Equal("ardennes-winter-1944", playlist.AdvanceNext());
        Assert.Equal("defense-of-the-reich-1945", playlist.AdvanceNext());
        Assert.Equal(5, playlist.CurrentIndex);
        Assert.Equal("battle-of-britain-1940", playlist.AdvanceNext());
        Assert.Equal(0, playlist.CurrentIndex);

        // Case-insensitive selection & unknown rejection leaving cursor untouched.
        Assert.True(playlist.TrySelectOperation("KURSK-BELGOROD-1943", out int idx));
        Assert.Equal(2, idx);
        Assert.Equal("kursk-belgorod-1943", playlist.GetCurrentOperationId());

        Assert.False(playlist.TrySelectOperation("unknown-theatre", out int badIdx));
        Assert.Equal(-1, badIdx);
        Assert.Equal(2, playlist.CurrentIndex);

        // Non-looping playlist clamps at the final entry.
        OperationPlaylist linear = OperationPlaylist.ParseJson(
            """{ "version": 1, "id": "linear-run", "loop": false, "operations": ["op-a", "op-b"] }""");
        Assert.False(linear.Loop);
        Assert.True(linear.HasNext);
        Assert.Equal("op-b", linear.AdvanceNext());
        Assert.False(linear.HasNext);
        Assert.Equal("op-b", linear.AdvanceNext());
        Assert.Equal(1, linear.CurrentIndex);
    }

    [Fact]
    public void OperationPlaylist_TryLoadFromFile_Fallback_AndValidationRejectsMalformed()
    {
        string tempDir = Path.Combine(Path.GetTempPath(), $"is-playlist-test-{Guid.NewGuid():N}");
        Directory.CreateDirectory(tempDir);
        try
        {
            string playlistPath = Path.Combine(tempDir, "default-playlist.json");
            File.WriteAllText(playlistPath, SamplePlaylistJson, Encoding.UTF8);
            File.WriteAllText(Path.Combine(tempDir, "bob-test-1940.json"), MinimalOperationJson, Encoding.UTF8);

            Assert.True(OperationPlaylist.TryLoadFromFile(playlistPath, out OperationPlaylist? loaded, out string err));
            Assert.Equal(string.Empty, err);
            Assert.NotNull(loaded);
            Assert.Equal(6, loaded.OperationIds.Count);

            // OperationCatalog.LoadFromDirectories MUST skip *-playlist.json cleanly!
            OperationCatalog catalog = OperationCatalog.LoadFromDirectories(tempDir);
            Assert.Single(catalog.Operations);
            Assert.Equal("bob-test-1940", catalog.Operations[0].Id);
            Assert.True(OperationPlaylist.IsPlaylistFileName(playlistPath));
            Assert.False(OperationPlaylist.IsPlaylistFileName("normandy-breakout-1944.json"));

            // Missing file & empty path fail cleanly without throwing.
            Assert.False(OperationPlaylist.TryLoadFromFile(Path.Combine(tempDir, "missing-playlist.json"), out _, out _));
            Assert.False(OperationPlaylist.TryLoadFromFile("  ", out _, out _));

            // Single-operation fallback for --operation <id> servers.
            OperationPlaylist single = OperationPlaylist.CreateSingleOperationFallback("normandy-breakout-1944");
            Assert.Equal(1, single.Count);
            Assert.Equal("normandy-breakout-1944", single.GetCurrentOperationId());
            Assert.Equal("normandy-breakout-1944", single.AdvanceNext());
            Assert.True(single.TrySelectOperation("normandy-breakout-1944", out int singleIdx));
            Assert.Equal(0, singleIdx);
            Assert.Throws<ArgumentException>(() => OperationPlaylist.CreateSingleOperationFallback("../escape"));
        }
        finally
        {
            if (Directory.Exists(tempDir)) Directory.Delete(tempDir, recursive: true);
        }

        // Duplicate slugs (even case-variant), empty array, bad version, illegal slug chars, > 64 entries.
        Assert.False(OperationPlaylist.TryParseJson("""{ "version": 1, "id": "dup", "operations": ["op-a", "OP-A"] }""", out _, out _));
        Assert.False(OperationPlaylist.TryParseJson("""{ "version": 1, "id": "empty", "operations": [] }""", out _, out _));
        Assert.False(OperationPlaylist.TryParseJson("""{ "version": 2, "id": "v2", "operations": ["op-a"] }""", out _, out _));
        Assert.False(OperationPlaylist.TryParseJson("""{ "version": 1, "id": "bad", "operations": ["bad slug!"] }""", out _, out _));
        Assert.False(OperationPlaylist.TryParseJson("""{ "version": 1, "id": "bad", "loop": "yes", "operations": ["op-a"] }""", out _, out _));
        Assert.False(OperationPlaylist.TryParseJson("""{ "version": 1, "id": "bad", "title": "Line\nBreak", "operations": ["op-a"] }""", out _, out _));

        string[] tooMany = Enumerable.Range(0, OperationPlaylist.MaxPlaylistOperations + 1).Select(i => $"op-{i}").ToArray();
        Assert.Throws<ArgumentException>(() => OperationPlaylist.FromIds(tooMany));
    }

    [Fact]
    public void PilotLogbook_IdentityClassification_SquadronTagSanitization_AndAnonymousIsolation()
    {
        // Canonical OIDC identity validation.
        Assert.True(OnlinePilotLogbook.IsPersistentIdentity("https://accounts.google.com|sub-1001"));
        Assert.True(OnlinePilotLogbook.IsPersistentIdentity("https://idp.squadron.org|pilot_42"));
        Assert.False(OnlinePilotLogbook.IsPersistentIdentity(null));
        Assert.False(OnlinePilotLogbook.IsPersistentIdentity(""));
        Assert.False(OnlinePilotLogbook.IsPersistentIdentity("pilot@example.com"));
        Assert.False(OnlinePilotLogbook.IsPersistentIdentity("anon:42"));
        Assert.False(OnlinePilotLogbook.IsPersistentIdentity("peer:42"));
        Assert.False(OnlinePilotLogbook.IsPersistentIdentity("anon:42|spoof"));
        Assert.False(OnlinePilotLogbook.IsPersistentIdentity("|missing-iss"));
        Assert.False(OnlinePilotLogbook.IsPersistentIdentity("missing-sub|"));
        Assert.False(OnlinePilotLogbook.IsPersistentIdentity("https://idp.example|bad space"));
        Assert.False(OnlinePilotLogbook.IsPersistentIdentity("https://idp.example|bad\nctrl"));

        // Strict squadron tag sanitization: 0..6 uppercase ASCII [A-Z0-9].
        Assert.True(OnlinePilotLogbook.TrySanitizeSquadronTag("", out string emptyTag));
        Assert.Equal(string.Empty, emptyTag);
        Assert.True(OnlinePilotLogbook.TrySanitizeSquadronTag("   ", out string wsTag));
        Assert.Equal(string.Empty, wsTag);
        Assert.True(OnlinePilotLogbook.TrySanitizeSquadronTag(" raf303 ", out string cleanTag));
        Assert.Equal("RAF303", cleanTag);
        Assert.Equal("JG26", OnlinePilotLogbook.SanitizeSquadronTag("jg26"));

        string[] badTags = { "ABCDEFG", "<script>", "<b>A</b>", "A-1", "A_1", "AB CD", "A\nB", "A\0B", "Ü12", "RAF!", "A&B" };
        foreach (string bad in badTags)
        {
            Assert.False(OnlinePilotLogbook.TrySanitizeSquadronTag(bad, out string rejected));
            Assert.Equal(string.Empty, rejected);
            Assert.Equal(string.Empty, OnlinePilotLogbook.SanitizeSquadronTag(bad));
        }

        string tempDir = Path.Combine(Path.GetTempPath(), $"is-logbook-anon-{Guid.NewGuid():N}");
        Directory.CreateDirectory(tempDir);
        string logbookPath = OnlinePilotLogbook.DeriveDefaultPath(Path.Combine(tempDir, "campaign.db"));
        try
        {
            const string oidcKey = "https://accounts.google.com|secret-sub-888";
            string anonKey = OnlinePilotLogbook.MakeAnonymousSessionKey(77);

            using (var lb = new OnlinePilotLogbook(logbookPath, startBackgroundWriter: false))
            {
                lb.EnsurePilot(oidcKey, "RedLeader");
                Assert.True(lb.SetSquadronTag(oidcKey, "raf303", out string applied));
                Assert.Equal("RAF303", applied);
                // Invalid tag MUST be rejected without overwriting existing valid tag!
                Assert.False(lb.SetSquadronTag(oidcKey, "<img/>", out _, out string tagErr));
                Assert.NotEmpty(tagErr);
                Assert.Equal("RAF303", lb.BuildPilotView(oidcKey).SquadronTag);

                lb.RecordSortie(oidcKey, "RedLeader", "normandy-breakout-1944", "spitfire-mk9", rtb: true, flightSeconds: 900.0);
                lb.RecordKill(oidcKey, "RedLeader", "normandy-breakout-1944", "spitfire-mk9", PilotKillKind.Air, isFriendlyFire: false);

                // Anonymous pilot tracked strictly in memory!
                lb.RecordSortie(anonKey, "GuestPilot", "normandy-breakout-1944", "hurricane-mk2b", rtb: true, flightSeconds: 420.0);
                lb.RecordKill(anonKey, "GuestPilot", "normandy-breakout-1944", "hurricane-mk2b", PilotKillKind.Air, isFriendlyFire: false);
                Assert.Equal(1, lb.PersistentPilotCount);
                Assert.Equal(1, lb.SessionPilotCount);
                Assert.False(lb.AppendPilotWalDeltaSync(anonKey)); // NEVER writes anonymous pilot to WAL

                PilotLogbookView anonView = lb.BuildPilotView(anonKey);
                Assert.True(anonView.HasRecord);
                Assert.False(anonView.IsPersistent);
                Assert.Equal(1, anonView.AirKills);

                // Leaderboard includes anonymous pilot while connected, excludes when includeSessionPilots == false.
                Assert.Equal(2, lb.BuildLeaderboard(32, includeSessionPilots: true).Length);
                Assert.Single(lb.BuildLeaderboard(32, includeSessionPilots: false));

                lb.SaveSnapshotSync();

                // Disconnect removes session pilot only, leaving OIDC pilot untouched.
                Assert.False(lb.RemoveSessionPilot(oidcKey));
                Assert.True(lb.RemoveSessionPilot(anonKey));
                Assert.Equal(0, lb.SessionPilotCount);
                Assert.Equal(1, lb.PersistentPilotCount);
            }

            // On-disk snapshot must contain OIDC pilot ONLY and zero trace of GuestPilot or anon:77.
            byte[] diskBytes = File.ReadAllBytes(logbookPath);
            string diskLatin = Encoding.Latin1.GetString(diskBytes);
            Assert.DoesNotContain("GuestPilot", diskLatin, StringComparison.Ordinal);
            Assert.DoesNotContain("anon:77", diskLatin, StringComparison.Ordinal);

            // Reload into fresh instance: OIDC pilot persists, anonymous pilot is gone.
            using var reloaded = OnlinePilotLogbook.LoadOrCreate(logbookPath, out OnlinePilotLogbookLoadReport report, startBackgroundWriter: false);
            Assert.True(report.LoadedSnapshot);
            Assert.Equal(1, report.PilotsLoaded);
            Assert.Equal(0, reloaded.SessionPilotCount);
            PilotLogbookView pView = reloaded.BuildPilotView(oidcKey);
            Assert.True(pView.HasRecord);
            Assert.True(pView.IsPersistent);
            Assert.Equal("RedLeader", pView.DisplayCallsign);
            Assert.Equal("RAF303", pView.SquadronTag);
            Assert.Equal(1, pView.AirKills);
            Assert.False(reloaded.BuildPilotView(anonKey).HasRecord);
        }
        finally
        {
            if (Directory.Exists(tempDir)) Directory.Delete(tempDir, recursive: true);
        }
    }

    [Fact]
    public void PilotLogbook_TracksPerOperationPerAircraft_AndEnforcesAntiPaddingFriendlyFire()
    {
        using var lb = new OnlinePilotLogbook();
        const string ace = "https://accounts.google.com|sub-ace";
        const string tkiller = "https://accounts.google.com|sub-tk";

        // Ace flies two operations with multiple aircraft & logistics roles.
        lb.SetSquadronTag(ace, "303SQN", out _);
        lb.RecordSortie(ace, "WingCo", "battle-of-britain-1940", "spitfire-mk2a", rtb: true, flightSeconds: 1200.0);
        lb.RecordKill(ace, "WingCo", "battle-of-britain-1940", "spitfire-mk2a", PilotKillKind.Air, isFriendlyFire: false);
        lb.RecordKill(ace, "WingCo", "battle-of-britain-1940", "spitfire-mk2a", PilotKillKind.Air, isFriendlyFire: false);

        lb.RecordSortie(ace, "WingCo", "normandy-breakout-1944", "c47", rtb: false, flightSeconds: 600.0);
        lb.RecordSupplyDelivery(ace, "WingCo", "normandy-breakout-1944", "c47", supplyKg: 2000.0);
        lb.RecordSectorCapture(ace, "WingCo", "normandy-breakout-1944");
        lb.RecordKill(ace, "WingCo", "normandy-breakout-1944", "p47d-25", PilotKillKind.Ground, isFriendlyFire: false);
        lb.RecordKill(ace, "WingCo", "normandy-breakout-1944", "mosquito-fb6", PilotKillKind.Maritime, isFriendlyFire: false);
        lb.RecordStrategicHit(ace, "WingCo", "normandy-breakout-1944", destroyed: true, isFriendlyFire: false);

        PilotLogbookView career = lb.BuildPilotView(ace);
        Assert.Equal(2, career.Sorties);
        Assert.Equal(1, career.RtbCount);
        Assert.Equal(50.0, career.RtbRatePercent, 3);
        Assert.Equal(1800.0, career.FlightSeconds, 3);
        Assert.Equal(2, career.AirKills);
        Assert.Equal(1, career.GroundKills);
        Assert.Equal(1, career.MaritimeKills);
        Assert.Equal(1, career.StrategicHits);
        Assert.Equal(2000.0, career.SupplyKgDelivered, 3);
        Assert.Equal(1, career.SectorsCaptured);
        Assert.Equal(0, career.FriendlyFireKills);
        // Score: RTB(50) + 2*Air(200) + Supply2t(100) + Sector(150) + Ground(50) + Maritime(75) + StratDestroy(225) = 850
        Assert.Equal(850, career.Score);
        Assert.Equal(2, career.Operations.Count);
        Assert.Equal(3, career.Aircraft.Count); // spitfire-mk2a, c47, p47d-25 (mosquito had maritime kill only)

        // Per-operation filter isolates Battle of Britain vs Normandy cleanly.
        PilotLogbookView bobView = lb.BuildPilotView(ace, "battle-of-britain-1940");
        Assert.Equal("battle-of-britain-1940", bobView.OperationFilter);
        Assert.Equal(1, bobView.Sorties);
        Assert.Equal(100.0, bobView.RtbRatePercent, 3);
        Assert.Equal(2, bobView.AirKills);
        Assert.Equal(0, bobView.GroundKills);
        Assert.Equal(250, bobView.Score);
        Assert.Single(bobView.Aircraft);
        Assert.Equal("spitfire-mk2a", bobView.Aircraft[0].AircraftId);

        // Friendly fire anti-padding: NEVER increments kill counters or positive score; deducts -250 penalty!
        int ffAirDelta = lb.RecordKill(tkiller, "BlueOnBlue", "normandy-breakout-1944", "bf109-g6", PilotKillKind.Air, isFriendlyFire: true);
        int ffGndDelta = lb.RecordKill(tkiller, "BlueOnBlue", "normandy-breakout-1944", "bf109-g6", PilotKillKind.Ground, isFriendlyFire: true);
        int ffStratDelta = lb.RecordStrategicHit(tkiller, "BlueOnBlue", "normandy-breakout-1944", destroyed: true, isFriendlyFire: true);
        Assert.Equal(OnlinePilotLogbook.FriendlyFirePenalty, ffAirDelta);
        Assert.Equal(OnlinePilotLogbook.FriendlyFirePenalty, ffGndDelta);
        Assert.Equal(OnlinePilotLogbook.FriendlyFirePenalty, ffStratDelta);

        PilotLogbookView tkView = lb.BuildPilotView(tkiller);
        Assert.Equal(0, tkView.AirKills);
        Assert.Equal(0, tkView.GroundKills);
        Assert.Equal(0, tkView.MaritimeKills);
        Assert.Equal(0, tkView.StrategicHits);
        Assert.Equal(3, tkView.FriendlyFireKills);
        Assert.Equal(3 * OnlinePilotLogbook.FriendlyFirePenalty, tkView.Score);
        Assert.Empty(tkView.Aircraft); // friendly fire must not credit kills to aircraft stats
    }

    [Fact]
    public void PilotLogbook_LeaderboardRanking_FollowsExactDeterministicTieBreakers()
    {
        using var lb = new OnlinePilotLogbook();
        // Create pilots colliding at each tie-breaker tier (Score -> AirKills -> SupplyKg -> RtbCount -> Callsign ordinal).
        // P1: highest score (500)
        lb.RecordKill("https://idp|p1", "Zulu", "op-1", "spitfire-mk9", PilotKillKind.Air, false, pointsOverride: 500);

        // P2 & P3 tie on score (300); P2 has more AirKills (2 vs 1).
        lb.RecordKill("https://idp|p2", "Bravo", "op-1", "spitfire-mk9", PilotKillKind.Air, false, pointsOverride: 150);
        lb.RecordKill("https://idp|p2", "Bravo", "op-1", "spitfire-mk9", PilotKillKind.Air, false, pointsOverride: 150);
        lb.RecordKill("https://idp|p3", "Alpha", "op-1", "c47", PilotKillKind.Air, false, pointsOverride: 100);
        lb.RecordSupplyDelivery("https://idp|p3", "Alpha", "op-1", "c47", 4000.0, pointsOverride: 200);

        // P4 & P5 tie on score (300) and AirKills (1); P4 has higher SupplyKg (3000 vs 1500).
        lb.RecordKill("https://idp|p4", "Delta", "op-1", "c47", PilotKillKind.Air, false, pointsOverride: 100);
        lb.RecordSupplyDelivery("https://idp|p4", "Delta", "op-1", "c47", 3000.0, pointsOverride: 200);
        lb.RecordKill("https://idp|p5", "Charlie", "op-1", "c47", PilotKillKind.Air, false, pointsOverride: 100);
        lb.RecordSupplyDelivery("https://idp|p5", "Charlie", "op-1", "c47", 1500.0, pointsOverride: 200);

        // P6 & P7 tie on score (100), AirKills (0), SupplyKg (0); P6 has more RtbCount (2 vs 1).
        lb.RecordSortie("https://idp|p6", "Victor", "op-1", "spitfire-mk9", rtb: true, 300.0, awardRtbBonus: true);
        lb.RecordSortie("https://idp|p6", "Victor", "op-1", "spitfire-mk9", rtb: true, 300.0, awardRtbBonus: true);
        lb.RecordSortie("https://idp|p7", "Echo", "op-1", "spitfire-mk9", rtb: true, 300.0, awardRtbBonus: true, extraScore: 50);

        // P8 & P9 tie on everything; ordered by Callsign ordinal ("Foxtrot" < "Hotel").
        lb.RecordSortie("https://idp|p9", "Hotel", "op-1", "spitfire-mk9", rtb: true, 200.0, awardRtbBonus: true);
        lb.RecordSortie("https://idp|p8", "Foxtrot", "op-1", "spitfire-mk9", rtb: true, 200.0, awardRtbBonus: true);

        // P10: team-killer with negative score (-250) ranks dead last.
        lb.RecordKill("https://idp|p10", "Aardvark", "op-1", "bf109-g6", PilotKillKind.Air, isFriendlyFire: true);

        PilotLeaderboardEntry[] board = lb.BuildLeaderboard(maxEntries: 32, operationFilter: "op-1");
        string[] actualOrder = board.Select(e => e.Callsign).ToArray();
        string[] expectedOrder = { "Zulu", "Bravo", "Alpha", "Delta", "Charlie", "Victor", "Echo", "Foxtrot", "Hotel", "Aardvark" };
        Assert.Equal(expectedOrder, actualOrder);

        // Max entries cap works cleanly.
        Assert.Equal(3, lb.BuildLeaderboard(maxEntries: 3, operationFilter: "op-1").Length);
    }

    [Fact]
    public void PilotLogbook_Persistence_AtomicSnapshot_WalCorruptTailTruncation_Migration_AndAsyncWriter()
    {
        string tempDir = Path.Combine(Path.GetTempPath(), $"is-logbook-io-{Guid.NewGuid():N}");
        Directory.CreateDirectory(tempDir);
        string dbPath = Path.Combine(tempDir, "campaign.db.logbook");
        const string pilotA = "https://accounts.google.com|sub-a";
        const string pilotB = "https://idp.example|sub-b";
        try
        {
            // 1. Background writer thread: enqueue latency + coalescing + flush/dispose.
            using (var lb = new OnlinePilotLogbook(dbPath, startBackgroundWriter: true))
            {
                lb.SetSquadronTag(pilotA, "JG26", out _);
                lb.RecordSortie(pilotA, "Erich", "kursk-belgorod-1943", "fw190-a8", rtb: true, flightSeconds: 1500.0);
                lb.RecordKill(pilotA, "Erich", "kursk-belgorod-1943", "fw190-a8", PilotKillKind.Air, false);

                var sw = Stopwatch.StartNew();
                lb.EnqueueCheckpoint();
                lb.EnqueueCheckpoint();
                sw.Stop();
                Assert.True(sw.Elapsed.TotalMilliseconds < 25.0, $"Enqueue took {sw.Elapsed.TotalMilliseconds:F2} ms");
                Assert.True(lb.WaitForIdle(5000));
                Assert.Null(lb.LastBackgroundError);
                Assert.True(lb.CompletedBackgroundWrites >= 1);

                // Append 2 WAL deltas after the snapshot, then simulate a torn crash tail in .wal.
                lb.RecordKill(pilotA, "Erich", "kursk-belgorod-1943", "fw190-a8", PilotKillKind.Ground, false);
                Assert.True(lb.AppendPilotWalDeltaSync(pilotA));

                lb.SetSquadronTag(pilotB, "VVS", out _);
                lb.RecordSortie(pilotB, "Ivan", "kursk-belgorod-1943", "il2m3", rtb: true, flightSeconds: 800.0);
                lb.RecordKill(pilotB, "Ivan", "kursk-belgorod-1943", "il2m3", PilotKillKind.Ground, false);
                Assert.True(lb.AppendPilotWalDeltaSync(pilotB));

                lb.FlushAndDispose();
            }

            // Append 19 bytes of corrupted crash tail to .wal.
            string walPath = dbPath + ".wal";
            byte[] junkTail = new byte[] { 0x4C, 0x57, 0x41, 0x4C, 1, 0, 2, 99, 0, 0, 0, 0xDE, 0xAD, 0xBE, 0xEF, 1, 2, 3, 4 };
            using (var fs = new FileStream(walPath, FileMode.Append, FileAccess.Write, FileShare.None))
            {
                fs.Write(junkTail, 0, junkTail.Length);
                fs.Flush(flushToDisk: true);
            }

            long beforeTruncLen = new FileInfo(walPath).Length;
            using (var recovered = new OnlinePilotLogbook(dbPath, startBackgroundWriter: false))
            {
                Assert.True(recovered.TryLoad(out OnlinePilotLogbookLoadReport rep));
                Assert.True(rep.LoadedSnapshot);
                Assert.Equal(OnlinePilotLogbook.CurrentSchemaVersion, rep.SchemaVersionRead);
                Assert.Equal(2, rep.PilotsLoaded);
                Assert.Equal(2, rep.WalFramesApplied);
                Assert.True(rep.RecoveredFromCorruptWal);
                Assert.Equal(junkTail.Length, rep.TruncatedWalTailBytes);
                Assert.Equal(beforeTruncLen - junkTail.Length, new FileInfo(walPath).Length);

                PilotLogbookView viewA = recovered.BuildPilotView(pilotA);
                Assert.Equal("Erich", viewA.DisplayCallsign);
                Assert.Equal("JG26", viewA.SquadronTag);
                Assert.Equal(1, viewA.AirKills);
                Assert.Equal(1, viewA.GroundKills);
                Assert.Equal(200, viewA.Score);

                PilotLogbookView viewB = recovered.BuildPilotView(pilotB);
                Assert.Equal("Ivan", viewB.DisplayCallsign);
                Assert.Equal("VVS", viewB.SquadronTag);
                Assert.Equal(1, viewB.GroundKills);
                Assert.Equal(100, viewB.Score);
            }

            // Second load sees already-healed WAL with zero corruption.
            using (var cleanReload = new OnlinePilotLogbook(dbPath, startBackgroundWriter: false))
            {
                Assert.True(cleanReload.TryLoad(out OnlinePilotLogbookLoadReport rep2));
                Assert.False(rep2.RecoveredFromCorruptWal);
                Assert.Equal(0, rep2.TruncatedWalTailBytes);
                Assert.Equal(2, rep2.WalFramesApplied);
            }

            // Forward migration hook: rewrite snapshot header version to 0 with valid CRC and migrate to v1.
            byte[] snapBytes = File.ReadAllBytes(dbPath);
            BinaryPrimitives.WriteUInt16LittleEndian(snapBytes.AsSpan(4, 2), 0);
            uint newCrc = Crc32.Compute(snapBytes.AsSpan(0, snapBytes.Length - 4));
            BinaryPrimitives.WriteUInt32LittleEndian(snapBytes.AsSpan(snapBytes.Length - 4, 4), newCrc);
            File.WriteAllBytes(dbPath, snapBytes);
            File.Delete(walPath);

            using (var migratedStore = new OnlinePilotLogbook(dbPath, startBackgroundWriter: false))
            {
                migratedStore.ForwardMigrationHook = (ver, oldPayload) => ver == 0 ? oldPayload : null;
                Assert.True(migratedStore.TryLoad(out OnlinePilotLogbookLoadReport migRep));
                Assert.True(migRep.Migrated);
                Assert.Equal(0, migRep.SchemaVersionRead);
                Assert.Equal(1, migRep.PilotsLoaded);
            }

            // Corrupted snapshot CRC fails cleanly.
            snapBytes[12] ^= 0xFF;
            File.WriteAllBytes(dbPath, snapBytes);
            using var corruptStore = new OnlinePilotLogbook(dbPath, startBackgroundWriter: false);
            Assert.False(corruptStore.TryLoad(out OnlinePilotLogbookLoadReport corruptRep));
            Assert.False(corruptRep.LoadedSnapshot);
        }
        finally
        {
            if (Directory.Exists(tempDir)) Directory.Delete(tempDir, recursive: true);
        }
    }

    [Fact]
    public void LogbookWireProtocol_54And55_RoundTrips_ZeroIdentityLeak_AndRejectsDoSFuzz()
    {
        // Packet IDs 54 and 55 do not collide with any existing protocol range.
        Assert.Equal(52, OnlineNetProtocol.TypeRosterUpdate);
        Assert.Equal(53, OnlineLogisticsNetProtocol.TypeLogisticsState);
        Assert.Equal(54, OnlineLogbookNetProtocol.TypeLogbookSnapshot);
        Assert.Equal(55, OnlineLogbookNetProtocol.TypeLogbookAction);
        Assert.False(OnlineLogbookNetProtocol.IsLogbookPacket(53));
        Assert.True(OnlineLogbookNetProtocol.IsLogbookPacket(54));
        Assert.True(OnlineLogbookNetProtocol.IsLogbookPacket(55));
        Assert.False(OnlineLogbookNetProtocol.IsLogbookPacket(56));

        // Build snapshot via logbook + playlist and verify round-trip + zero private sub/email on wire.
        using var lb = new OnlinePilotLogbook();
        const string secretSub = "https://accounts.google.com|never-leak-this-sub-999";
        lb.SetSquadronTag(secretSub, "RAF303", out _);
        lb.RecordSortie(secretSub, "SpitfireOne", "normandy-breakout-1944", "spitfire-mk9", rtb: true, flightSeconds: 1020.5);
        lb.RecordKill(secretSub, "SpitfireOne", "normandy-breakout-1944", "spitfire-mk9", PilotKillKind.Air, false);
        lb.RecordKill(secretSub, "SpitfireOne", "normandy-breakout-1944", "spitfire-mk9", PilotKillKind.Air, isFriendlyFire: true);

        OperationPlaylist playlist = OperationPlaylist.ParseJson(SamplePlaylistJson);
        Assert.True(playlist.TrySelectOperation("normandy-breakout-1944"));

        OnlineLogbookSnapshotPacket snap = OnlineLogbookNetProtocol.BuildSnapshotPacket(
            lb.BuildPilotView(secretSub),
            lb.BuildLeaderboard(32),
            playlist.OperationIds,
            playlist.CurrentIndex);

        byte[] snapWire = OnlineLogbookNetProtocol.EncodeLogbookSnapshot(snap);
        Assert.Equal(OnlineLogbookNetProtocol.TypeLogbookSnapshot, snapWire[0]);
        string snapAscii = Encoding.Latin1.GetString(snapWire);
        Assert.DoesNotContain("never-leak-this-sub-999", snapAscii, StringComparison.Ordinal);
        Assert.DoesNotContain("accounts.google.com", snapAscii, StringComparison.Ordinal);

        Assert.True(OnlineLogbookNetProtocol.TryDecodeLogbookSnapshot(snapWire, out OnlineLogbookSnapshotPacket? decSnap));
        Assert.NotNull(decSnap);
        Assert.True(decSnap.IsPersistent);
        Assert.Equal("SpitfireOne", decSnap.DisplayCallsign);
        Assert.Equal("RAF303", decSnap.SquadronTag);
        Assert.Equal(1, decSnap.Sorties);
        Assert.Equal(1, decSnap.RtbCount);
        Assert.Equal(100.0, decSnap.RtbRatePercent, 3);
        Assert.Equal(1020.5, decSnap.FlightSeconds, 3);
        Assert.Equal(1, decSnap.AirKills);
        Assert.Equal(1, decSnap.FriendlyFireKills);
        Assert.Equal(-100, decSnap.Score); // 50 (RTB) + 100 (air kill) - 250 (FF) = -100!
        Assert.Single(decSnap.AircraftRows);
        Assert.Equal("spitfire-mk9", decSnap.AircraftRows[0].AircraftId);
        Assert.Single(decSnap.LeaderboardRows);
        Assert.Equal(-100, decSnap.LeaderboardRows[0].Score);
        Assert.Equal(6, decSnap.PlaylistOperationIds.Count);
        Assert.Equal(3, decSnap.ActiveOperationIndex);

        // Snapshot DoS & tampering checks: truncation, trailing byte, wrong type, oversized, forged counts, bad NaN.
        Assert.False(OnlineLogbookNetProtocol.TryDecodeLogbookSnapshot(snapWire.AsSpan(0, snapWire.Length - 1), out _));
        Assert.False(OnlineLogbookNetProtocol.TryDecodeLogbookSnapshot(snapWire.Concat(new byte[] { 0 }).ToArray(), out _));
        byte[] wrongType = snapWire.ToArray(); wrongType[0] = 53;
        Assert.False(OnlineLogbookNetProtocol.TryDecodeLogbookSnapshot(wrongType, out _));
        Assert.False(OnlineLogbookNetProtocol.TryDecodeLogbookSnapshot(new byte[OnlineLogbookNetProtocol.MaxLogbookSnapshotBytes + 1], out _));

        // Patch ActiveOperationIndex to out-of-range value (6 when count is 6) -> rejected.
        byte[] badActive = snapWire.ToArray();
        BinaryPrimitives.WriteInt16LittleEndian(badActive.AsSpan(badActive.Length - 2, 2), 6);
        Assert.False(OnlineLogbookNetProtocol.TryDecodeLogbookSnapshot(badActive, out _));

        // Forged aircraft count larger than remaining buffer rejected without OOM.
        var emptySnap = new OnlineLogbookSnapshotPacket(
            false, "", "", "", 0, 0, 0.0, 0, 0, 0, 0, 0.0, 0, 0, 0,
            Array.Empty<OnlineLogbookAircraftRow>(), Array.Empty<OnlineLogbookLeaderboardRow>(), Array.Empty<string>(), -1);
        byte[] minWire = OnlineLogbookNetProtocol.EncodeLogbookSnapshot(emptySnap);
        Assert.Equal(65, minWire.Length);
        byte[] forgedAcCount = minWire.ToArray();
        forgedAcCount[60] = 50; // claims 50 aircraft rows in a 65-byte packet
        Assert.False(OnlineLogbookNetProtocol.TryDecodeLogbookSnapshot(forgedAcCount, out _));

        // NaN FlightSeconds rejected on both encode & decode.
        Assert.Throws<ArgumentOutOfRangeException>(() => OnlineLogbookNetProtocol.EncodeLogbookSnapshot(
            emptySnap with { FlightSeconds = double.NaN }));
        byte[] nanWire = minWire.ToArray();
        BinaryPrimitives.WriteDoubleLittleEndian(nanWire.AsSpan(16, 8), double.NaN);
        Assert.False(OnlineLogbookNetProtocol.TryDecodeLogbookSnapshot(nanWire, out _));

        // Packet 55 (TypeLogbookAction) round-trip & fuzzing.
        var reqAction = new OnlineLogbookActionPacket(LogbookActionKind.RequestSnapshot, "", "el-alamein-1942");
        byte[] reqWire = OnlineLogbookNetProtocol.EncodeLogbookAction(reqAction);
        Assert.Equal(OnlineLogbookNetProtocol.TypeLogbookAction, reqWire[0]);
        Assert.True(OnlineLogbookNetProtocol.TryDecodeLogbookAction(reqWire, out OnlineLogbookActionPacket? decReq));
        Assert.Equal(reqAction, decReq);

        var tagAction = new OnlineLogbookActionPacket(LogbookActionKind.SetSquadronTag, "jg52", "");
        byte[] tagWire = OnlineLogbookNetProtocol.EncodeLogbookAction(tagAction);
        Assert.True(OnlineLogbookNetProtocol.TryDecodeLogbookAction(tagWire, out OnlineLogbookActionPacket? decTag));
        Assert.Equal("JG52", decTag!.SquadronTag);

        // Reject invalid action kind, bad squadron tag, bad UTF-8, oversized action packet, trailing bytes.
        Assert.Throws<ArgumentException>(() => OnlineLogbookNetProtocol.EncodeLogbookAction(
            new OnlineLogbookActionPacket(LogbookActionKind.SetSquadronTag, "<xss>")));
        Assert.Throws<ArgumentException>(() => OnlineLogbookNetProtocol.EncodeLogbookAction(
            new OnlineLogbookActionPacket(LogbookActionKind.SetSquadronTag, "TOOLONG")));
        Assert.Throws<ArgumentException>(() => OnlineLogbookNetProtocol.EncodeLogbookAction(
            new OnlineLogbookActionPacket(LogbookActionKind.RequestSnapshot, "", "../bad")));

        byte[] badActionKind = tagWire.ToArray(); badActionKind[1] = 2;
        Assert.False(OnlineLogbookNetProtocol.TryDecodeLogbookAction(badActionKind, out _));
        byte[] lowercaseTagWire = tagWire.ToArray(); lowercaseTagWire[4] = (byte)'j';
        Assert.False(OnlineLogbookNetProtocol.TryDecodeLogbookAction(lowercaseTagWire, out _));
        byte[] badUtf8Tag = tagWire.ToArray(); badUtf8Tag[4] = 0xFF;
        Assert.False(OnlineLogbookNetProtocol.TryDecodeLogbookAction(badUtf8Tag, out _));
        Assert.False(OnlineLogbookNetProtocol.TryDecodeLogbookAction(tagWire.Concat(new byte[] { 0 }).ToArray(), out _));
        Assert.False(OnlineLogbookNetProtocol.TryDecodeLogbookAction(new byte[OnlineLogbookNetProtocol.MaxLogbookActionBytes + 1], out _));
    }

    [Fact]
    public void OidcAdminRotationOpcodes_NextOperation9_AndSwitchOperation10_RoundTripAndRejectMalformed()
    {
        Assert.Equal((byte)9, (byte)OidcAdminOp.NextOperation);
        Assert.Equal((byte)10, (byte)OidcAdminOp.SwitchOperation);

        OidcAdminCommandPacket nextCmd = OidcAdminCommandPacket.CreateNextOperation("Rotate to next theatre");
        byte[] nextWire = OidcNetProtocol.EncodeAdminCommand(nextCmd);
        Assert.Equal(OidcNetProtocol.TypeAdminCommand, nextWire[0]);
        Assert.Equal((byte)9, nextWire[1]);
        Assert.True(OidcNetProtocol.TryDecodeAdminCommand(nextWire, out OidcAdminCommandPacket? decNext));
        Assert.Equal(nextCmd, decNext);
        Assert.Equal(OidcAdminOp.NextOperation, decNext!.Op);

        OidcAdminCommandPacket switchCmd = OidcAdminCommandPacket.CreateSwitchOperation(
            "el-alamein-1942", "Operator switching theatre");
        Assert.Equal("el-alamein-1942", switchCmd.TargetOperationId);
        byte[] switchWire = OidcNetProtocol.EncodeAdminCommand(switchCmd);
        Assert.Equal((byte)10, switchWire[1]);
        Assert.True(OidcNetProtocol.TryDecodeAdminCommand(switchWire, out OidcAdminCommandPacket? decSwitch));
        Assert.Equal(switchCmd, decSwitch);
        Assert.Equal("el-alamein-1942", decSwitch!.TargetOperationId);

        // Fuzzing: op 11 & 255, bad bool/role, truncated, trailing byte, invalid UTF-8 target.
        byte[] op11 = switchWire.ToArray(); op11[1] = 11;
        Assert.False(OidcNetProtocol.TryDecodeAdminCommand(op11, out _));
        Assert.Throws<ArgumentOutOfRangeException>(() =>
            OidcNetProtocol.EncodeAdminCommand(new OidcAdminCommandPacket((OidcAdminOp)11)));

        byte[] op255 = switchWire.ToArray(); op255[1] = 255;
        Assert.False(OidcNetProtocol.TryDecodeAdminCommand(op255, out _));
        Assert.False(OidcNetProtocol.TryDecodeAdminCommand(switchWire.AsSpan(0, switchWire.Length - 1), out _));
        Assert.False(OidcNetProtocol.TryDecodeAdminCommand(switchWire.Concat(new byte[] { 0 }).ToArray(), out _));

        byte[] badUtf8 = switchWire.ToArray(); badUtf8[6] = 0xFE;
        Assert.False(OidcNetProtocol.TryDecodeAdminCommand(badUtf8, out _));
    }
}
