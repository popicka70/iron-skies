using System;
using System.IO;
using System.Text.Json;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.Online;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Tests;

public sealed class OnlineOperationsTests
{
    private const string SampleOperationJson = """
        {
          "version": 1,
          "id": "normandy-breakout-1944",
          "title": "Normandy Breakout",
          "titleKey": "online.op.normandy_breakout.title",
          "briefingKey": "online.op.normandy_breakout.briefing",
          "theatre": "europe-1944",
          "missionDate": "1944-06-20",
          "utcStartHour": 9.5,
          "durationSeconds": 10800,
          "debriefSeconds": 60,
          "aoBounds": { "minLat": 48.6, "maxLat": 51.4, "minLon": -2.2, "maxLon": 1.6 },
          "weather": { "preset": "06-normandy-overlord-front", "semiDynamicSeed": 19440620, "evolving": true },
          "coalitions": [
            { "id": "allies", "displayName": "Allies", "initialTickets": 1000, "sectorGoal": 0 },
            { "id": "axis", "displayName": "Axis", "initialTickets": 1000, "sectorGoal": 0 }
          ],
          "airfields": [
            {
              "airfieldId": "alg-a1-saint-pierre-du-mont",
              "coalition": "allies",
              "tier": "forward",
              "spawnModes": ["apron", "runway"],
              "airSpawnGate": null,
              "planeset": [
                { "aircraftId": "spitfire-mk9", "allowedLoadouts": ["", "1x500lb"], "maxStock": -1, "replenishSeconds": 0 },
                { "aircraftId": "p47d-25", "allowedLoadouts": [], "maxStock": -1, "replenishSeconds": 0 }
              ]
            },
            {
              "airfieldId": "gb-raf-odiham",
              "coalition": "allies",
              "tier": "strategic",
              "spawnModes": ["apron", "runway", "air_gate"],
              "airSpawnGate": { "lat": 50.25, "lon": -0.75, "altitudeM": 5000.0, "headingDeg": 170.0, "speedMs": 105.0 },
              "planeset": [
                { "aircraftId": "b17g", "allowedLoadouts": ["", "8x500lb"], "maxStock": 2, "replenishSeconds": 300 },
                { "aircraftId": "c47", "allowedLoadouts": [], "maxStock": -1, "replenishSeconds": 0 }
              ]
            },
            {
              "airfieldId": "caen-carpiquet",
              "coalition": "axis",
              "tier": "forward",
              "spawnModes": ["apron", "runway"],
              "airSpawnGate": null,
              "planeset": [
                { "aircraftId": "bf109-g6", "allowedLoadouts": ["", "1x250kg"], "maxStock": -1, "replenishSeconds": 0 },
                { "aircraftId": "fw190-a8", "allowedLoadouts": [""], "maxStock": 3, "replenishSeconds": 600 }
              ]
            }
          ],
          "sectors": [
            { "id": "normandy-beachhead", "name": "Normandy Beachhead", "owner": "allies", "contested": true, "lat": 49.33, "lon": -0.68, "radiusKm": 32.0, "airfieldIds": ["alg-a1-saint-pierre-du-mont"] },
            { "id": "caen-sector", "name": "Caen Sector", "owner": "axis", "contested": true, "lat": 49.18, "lon": -0.37, "radiusKm": 28.0, "airfieldIds": ["caen-carpiquet"] }
          ],
          "staticTargets": [
            { "id": "caen-pol", "name": "Caen-Carpiquet POL Dump", "kind": "strategic_facility", "coalition": "axis", "facilityId": 2001, "aaaSiteId": 1004, "lat": 49.1765, "lon": -0.4420, "ticketValue": 600, "sectorId": "caen-sector" },
            { "id": "caen-hangars", "name": "Carpiquet Hangars", "kind": "airfield_infra", "coalition": "axis", "facilityId": 0, "aaaSiteId": 0, "lat": 49.1733, "lon": -0.4500, "ticketValue": 400, "sectorId": "caen-sector", "airfieldId": "caen-carpiquet", "radiusMeters": 300.0 }
          ]
        }
        """;

    private static OperationDefinition BuildSecondOperation()
    {
        string json = SampleOperationJson
            .Replace("\"normandy-breakout-1944\"", "\"battle-of-britain-1940\"")
            .Replace("\"Normandy Breakout\"", "\"Battle of Britain\"")
            .Replace("\"1944-06-20\"", "\"1940-08-15\"");
        return OperationDefinition.Parse(json);
    }

    private static AirfieldCatalog LoadShippedAirfieldCatalog()
    {
        string path = Path.Combine(AppContext.BaseDirectory, "airfields", "airfields.json");
        Assert.True(File.Exists(path), $"Expected test asset at {path}");
        return AirfieldCatalog.Load(File.ReadAllText(path));
    }

    [Fact]
    public void OperationDefinition_ParsesLockedSchema_AndValidatesAllFields()
    {
        OperationDefinition op = OperationDefinition.Parse(SampleOperationJson);

        Assert.Equal(1, op.Version);
        Assert.Equal("normandy-breakout-1944", op.Id);
        Assert.Equal("Normandy Breakout", op.Title);
        Assert.Equal("online.op.normandy_breakout.title", op.TitleKey);
        Assert.Equal("online.op.normandy_breakout.briefing", op.BriefingKey);
        Assert.Equal("europe-1944", op.Theatre);
        Assert.Equal(new MissionDate(1944, 6, 20), op.MissionDate);
        Assert.Equal(9.5, op.UtcStartHour);
        Assert.Equal(10800.0, op.DurationSeconds);
        Assert.Equal(60.0, op.DebriefSeconds);
        Assert.True(op.AoBounds.Contains(49.2, -0.4));
        Assert.False(op.AoBounds.Contains(52.0, 0.0));
        Assert.Equal("06-normandy-overlord-front", op.Weather.Preset);
        Assert.Equal(19440620UL, op.Weather.SemiDynamicSeed);
        Assert.True(op.Weather.Evolving);
        Assert.Equal(2, op.Coalitions.Length);
        Assert.Equal(3, op.Airfields.Length);
        Assert.Equal(AirfieldTier.Strategic, op.Airfields[1].Tier);
        Assert.Equal(SpawnModeFlags.Apron | SpawnModeFlags.Runway | SpawnModeFlags.AirGate, op.Airfields[1].SpawnModes);
        Assert.NotNull(op.Airfields[1].AirSpawnGate);
        Assert.Equal(5000.0, op.Airfields[1].AirSpawnGate!.AltitudeM);
        Assert.Equal(2, op.Sectors.Length);
        Assert.Equal(2, op.StaticTargets.Length);
        Assert.Equal(StaticTargetKind.StrategicFacility, op.StaticTargets[0].Kind);
        Assert.Equal(2001, op.StaticTargets[0].FacilityId);
        Assert.Equal(1004, op.StaticTargets[0].AaaSiteId);
        Assert.Equal("caen-carpiquet", op.StaticTargets[1].AirfieldId);
    }

    [Theory]
    [InlineData("\"version\": 1", "\"version\": 2")]
    [InlineData("\"1944-06-20\"", "\"1944-02-30\"")]
    [InlineData("\"1944-06-20\"", "\"1944-06\"")]
    [InlineData("\"minLat\": 48.6, \"maxLat\": 51.4", "\"minLat\": 52.0, \"maxLat\": 51.4")]
    [InlineData("\"utcStartHour\": 9.5", "\"utcStartHour\": 24.0")]
    [InlineData("\"maxStock\": 2", "\"maxStock\": 0")]
    [InlineData("\"spawnModes\": [\"apron\", \"runway\"]", "\"spawnModes\": [\"air_gate\"]")]
    [InlineData("\"tier\": \"forward\"", "\"tier\": \"orbital\"")]
    [InlineData("\"kind\": \"strategic_facility\"", "\"kind\": \"unknown_kind\"")]
    [InlineData("\"sectorGoal\": 0", "\"sectorGoal\": 9")]
    [InlineData("\"sectorId\": \"caen-sector\"", "\"sectorId\": \"nonexistent-sector\"")]
    [InlineData("\"airfieldId\": \"caen-carpiquet\", \"radiusMeters\"", "\"airfieldId\": \"bad-field\", \"radiusMeters\"")]
    [InlineData("\"id\": \"normandy-breakout-1944\"", "\"id\": \"bad id/slash\"")]
    public void OperationDefinition_RejectsInvalidSchemaVariants(string find, string replace)
    {
        string mutated = SampleOperationJson.Replace(find, replace);
        Assert.NotEqual(SampleOperationJson, mutated);
        Assert.False(OperationDefinition.TryParse(mutated, out OperationDefinition? parsed, out string error));
        Assert.Null(parsed);
        Assert.NotEmpty(error);
    }

    [Fact]
    public void OperationDefinition_RejectsCoalitionWithoutUnlimitedAircraft()
    {
        string noUnlimitedAxis = SampleOperationJson.Replace(
            "\"bf109-g6\", \"allowedLoadouts\": [\"\", \"1x250kg\"], \"maxStock\": -1",
            "\"bf109-g6\", \"allowedLoadouts\": [\"\", \"1x250kg\"], \"maxStock\": 4");
        Assert.Throws<JsonException>(() => OperationDefinition.Parse(noUnlimitedAxis));
    }

    [Fact]
    public void OperationCatalog_LoadsDirectoriesWithDropInOverride_AndResolvesPlaylist()
    {
        string tempRoot = Path.Combine(Path.GetTempPath(), $"is-ops-test-{Guid.NewGuid():N}");
        string builtInDir = Path.Combine(tempRoot, "builtin");
        string overlayDir = Path.Combine(tempRoot, "overlay");
        Directory.CreateDirectory(builtInDir);
        Directory.CreateDirectory(overlayDir);
        try
        {
            File.WriteAllText(Path.Combine(builtInDir, "normandy.json"), SampleOperationJson);
            string overridden = SampleOperationJson.Replace("\"Normandy Breakout\"", "\"Normandy Breakout Custom\"");
            File.WriteAllText(Path.Combine(overlayDir, "normandy-override.json"), overridden);
            string second = SampleOperationJson
                .Replace("\"normandy-breakout-1944\"", "\"el-alamein-1942\"")
                .Replace("\"Normandy Breakout\"", "\"El Alamein\"");
            File.WriteAllText(Path.Combine(overlayDir, "alamein.json"), second);

            OperationCatalog catalog = OperationCatalog.LoadFromDirectories(builtInDir, overlayDir);
            Assert.Equal(2, catalog.Operations.Count);
            Assert.Equal("Normandy Breakout Custom", catalog.FindById("normandy-breakout-1944")?.Title);

            OperationPlaylist playlist = OperationPlaylist.Parse(
                """{ "version": 1, "id": "main", "loop": true, "operations": ["normandy-breakout-1944", "el-alamein-1942"] }""");
            var resolved = catalog.ResolvePlaylist(playlist);
            Assert.Equal(2, resolved.Count);
            Assert.Equal("normandy-breakout-1944", resolved[0].Id);
            Assert.Equal("el-alamein-1942", resolved[1].Id);
        }
        finally
        {
            if (Directory.Exists(tempRoot)) Directory.Delete(tempRoot, recursive: true);
        }
    }

    [Fact]
    public void CoalitionPlaneset_EnforcesTierLoadoutsStockReplenishAndRtbCredit()
    {
        OperationDefinition op = OperationDefinition.Parse(SampleOperationJson);
        var director = new OnlineMissionDirector(op);
        director.RegisterPeer(10, "Red1", "https://idp.example|red1");
        director.RegisterPeer(11, "Red2", "https://idp.example|red2");
        director.RegisterPeer(12, "Red3", "https://idp.example|red3");

        Assert.True(director.SelectCoalition(10, "allies", out _, out _));
        Assert.True(director.SelectCoalition(11, "allies", out _, out _));
        Assert.True(director.SelectCoalition(12, "allies", out _, out _));

        // Disallowed aircraft at forward ALG.
        Assert.False(director.RequestSortie(10, new OnlineSortieRequestPacket(
            SortieRequestAction.Spawn, "allies", "alg-a1-saint-pierre-du-mont", SpawnKind.RunwayThreshold, "b17g", "", 0.8, 250),
            out OnlineSortieResultPacket badPlane, out _));
        Assert.Equal(SortieRejectReason.AircraftNotInPlaneset, badPlane.RejectReason);

        // Disallowed air-gate at forward ALG.
        Assert.False(director.RequestSortie(10, new OnlineSortieRequestPacket(
            SortieRequestAction.Spawn, "allies", "alg-a1-saint-pierre-du-mont", SpawnKind.AirSpawnGate, "spitfire-mk9", "", 0.8, 250),
            out OnlineSortieResultPacket badMode, out _));
        Assert.Equal(SortieRejectReason.SpawnModeNotAllowed, badMode.RejectReason);

        // Disallowed loadout on Spitfire Mk IX.
        Assert.False(director.RequestSortie(10, new OnlineSortieRequestPacket(
            SortieRequestAction.Spawn, "allies", "alg-a1-saint-pierre-du-mont", SpawnKind.RunwayThreshold, "spitfire-mk9", "2x1000lb", 0.8, 250),
            out OnlineSortieResultPacket badLoadout, out _));
        Assert.Equal(SortieRejectReason.LoadoutNotAllowed, badLoadout.RejectReason);

        // Empty allowedLoadouts on P-47D permits arbitrary loadout name.
        Assert.True(director.RequestSortie(12, new OnlineSortieRequestPacket(
            SortieRequestAction.Spawn, "allies", "alg-a1-saint-pierre-du-mont", SpawnKind.ApronPad, "p47d-25", "10xHVAR", 0.75, 300),
            out OnlineSortieResultPacket p47Ok, out _));
        Assert.Equal(SortieResultKind.SpawnAccepted, p47Ok.ResultKind);
        director.FinishSortie(12, SortieOutcomeKind.Aborted, null, out _);

        // Finite B-17G stock (maxStock = 2, replenish = 300 s) at strategic rear base via AirSpawnGate.
        Assert.True(director.RequestSortie(10, new OnlineSortieRequestPacket(
            SortieRequestAction.Spawn, "allies", "gb-raf-odiham", SpawnKind.AirSpawnGate, "b17g", "8x500lb", 0.8, 400),
            out OnlineSortieResultPacket b17One, out _));
        Assert.Equal(SortieResultKind.SpawnAccepted, b17One.ResultKind);
        Assert.True(director.RequestSortie(11, new OnlineSortieRequestPacket(
            SortieRequestAction.Spawn, "allies", "gb-raf-odiham", SpawnKind.AirSpawnGate, "b17g", "", 0.8, 400),
            out OnlineSortieResultPacket b17Two, out _));
        Assert.Equal(SortieResultKind.SpawnAccepted, b17Two.ResultKind);
        Assert.NotEqual(b17One.AssignedSlotId, b17Two.AssignedSlotId);
        Assert.NotEqual(b17One.SpawnAltM, b17Two.SpawnAltM);

        // 3rd B-17G rejected out of stock.
        Assert.False(director.RequestSortie(12, new OnlineSortieRequestPacket(
            SortieRequestAction.Spawn, "allies", "gb-raf-odiham", SpawnKind.AirSpawnGate, "b17g", "", 0.8, 400),
            out OnlineSortieResultPacket b17Out, out _));
        Assert.Equal(SortieRejectReason.OutOfStock, b17Out.RejectReason);

        // Safe RTB immediately credits +1 airframe back!
        director.FinishSortie(10, SortieOutcomeKind.Rtb, "gb-raf-odiham", out OnlineSortieResultPacket rtbDebrief);
        Assert.True(rtbDebrief.RtbAirframeReturned);
        Assert.True(director.Planeset.TryGetAvailableStock("gb-raf-odiham", "b17g", out int stockAfterRtb));
        Assert.Equal(1, stockAfterRtb);

        // Crash does NOT return airframe, but ticking 300 s replenishes +1 back to maxStock = 2.
        director.FinishSortie(11, SortieOutcomeKind.Crashed, null, out OnlineSortieResultPacket crashDebrief);
        Assert.False(crashDebrief.RtbAirframeReturned);
        Assert.True(director.Planeset.TryGetAvailableStock("gb-raf-odiham", "b17g", out int stockAfterCrash));
        Assert.Equal(1, stockAfterCrash);

        director.Tick(300.0);
        Assert.True(director.Planeset.TryGetAvailableStock("gb-raf-odiham", "b17g", out int stockAfterReplenish));
        Assert.Equal(2, stockAfterReplenish);
    }

    [Fact]
    public void CoalitionPlaneset_EnforcesBalanceCapAndReconnectProofCooldown()
    {
        OperationDefinition op = OperationDefinition.Parse(SampleOperationJson);
        var director = new OnlineMissionDirector(op, maxCoalitionImbalance: 3, sideSwitchCooldownSeconds: 900.0);

        // 3 Allies vs 0 Axis allowed.
        for (int i = 1; i <= 3; i++)
        {
            director.RegisterPeer(i, $"Allied{i}", $"https://idp.example|u{i}");
            Assert.True(director.SelectCoalition(i, "allies", out _, out _));
        }

        // 4th Allied player blocked by +-3 balance cap.
        director.RegisterPeer(4, "Allied4", "https://idp.example|u4");
        Assert.False(director.SelectCoalition(4, "allies", out SortieRejectReason balReject, out _));
        Assert.Equal(SortieRejectReason.CoalitionImbalanced, balReject);

        // Joining Axis is allowed (now 3 vs 1) and unlocks 5th player on Allies (4 vs 1 = diff 3).
        Assert.True(director.SelectCoalition(4, "axis", out _, out _));
        director.RegisterPeer(5, "Allied5", "https://idp.example|u5");
        Assert.True(director.SelectCoalition(5, "allies", out _, out _));

        // Side-switch cooldown: Peer 1 cannot switch to Axis before 900 s.
        Assert.False(director.SelectCoalition(1, "axis", out SortieRejectReason cdReject, out double rem));
        Assert.Equal(SortieRejectReason.SideSwitchCooldown, cdReject);
        Assert.InRange(rem, 899.0, 900.0);

        // Reconnecting with a new peerId but SAME canonical OIDC identityKey STILL blocks side-switch!
        director.UnregisterPeer(1);
        director.Tick(120.0);
        director.RegisterPeer(99, "Allied1Rejoined", "https://idp.example|u1");
        Assert.False(director.SelectCoalition(99, "axis", out SortieRejectReason reconnReject, out double rem2));
        Assert.Equal(SortieRejectReason.SideSwitchCooldown, reconnReject);
        Assert.InRange(rem2, 779.0, 781.0);
        // Re-joining original coalition (Allies) IS allowed immediately.
        Assert.True(director.SelectCoalition(99, "allies", out _, out _));

        // After 900 s total, switching to Axis succeeds.
        director.Tick(780.0);
        Assert.True(director.SelectCoalition(99, "axis", out _, out _));
        Assert.Equal("axis", director.Planeset.GetPeerCoalitionId(99));
    }

    [Fact]
    public void SpawnSlotManager_DeconflictsRunwayAndApron_ReleasesOnClearanceAndTimeout()
    {
        OperationDefinition op = OperationDefinition.Parse(SampleOperationJson);
        AirfieldCatalog catalog = LoadShippedAirfieldCatalog();
        var director = new OnlineMissionDirector(op, catalog, maxCoalitionImbalance: 10);

        for (int p = 1; p <= 9; p++)
        {
            director.RegisterPeer(p, $"Pilot{p}", $"id-{p}");
            Assert.True(director.SelectCoalition(p, "allies", out _, out _));
        }

        // Two simultaneous runway spawns get distinct non-overlapping centerline slots (>= 60 m apart).
        var rwyReq = new OnlineSortieRequestPacket(
            SortieRequestAction.Spawn, "allies", "alg-a1-saint-pierre-du-mont", SpawnKind.RunwayThreshold, "spitfire-mk9", "", 0.8, 250);
        Assert.True(director.RequestSortie(1, rwyReq, out OnlineSortieResultPacket r1, out SpawnSlotAssignment a1));
        Assert.True(director.RequestSortie(2, rwyReq, out OnlineSortieResultPacket r2, out SpawnSlotAssignment a2));
        Assert.NotEqual(r1.AssignedSlotId, r2.AssignedSlotId);
        double separationM = SpawnSlotManager.HorizontalDistanceMeters(a1.Lat, a1.Lon, a2.Lat, a2.Lon);
        Assert.InRange(separationM, 60.0, 70.0);

        // 3rd simultaneous runway request is rejected until clearance or timeout (and never leaks stock!).
        Assert.False(director.RequestSortie(3, rwyReq, out OnlineSortieResultPacket r3, out _));
        Assert.Equal(SortieRejectReason.NoSpawnSlotAvailable, r3.RejectReason);

        // Rolling peer 1 >120 m away clears slot 1 immediately so peer 3 spawns.
        Assert.Equal(0, director.UpdatePeerPosition(1, a1.Lat, a1.Lon));
        Assert.Equal(1, director.UpdatePeerPosition(1, a1.Lat + 0.002, a1.Lon)); // ~222 m north
        Assert.True(director.RequestSortie(3, rwyReq, out OnlineSortieResultPacket r3Ok, out _));
        Assert.Equal(r1.AssignedSlotId, r3Ok.AssignedSlotId);

        // Advancing 45 s expires peer 2 & 3's ground holds automatically.
        director.Tick(SpawnSlotManager.DefaultGroundTimeoutSeconds);
        Assert.False(director.SpawnSlots.IsSlotReserved(r2.AssignedSlotId));
        Assert.False(director.SpawnSlots.IsSlotReserved(r3Ok.AssignedSlotId));

        // 6 distinct apron pads sit on the west graded dispersal bays (-36 m lateral, Bay 0 & Bay 1) spaced >= 35 m apart.
        var apronReq = rwyReq with { SpawnKind = SpawnKind.ApronPad };
        var apronSlots = new SpawnSlotAssignment[6];
        for (int i = 0; i < 6; i++)
        {
            Assert.True(director.RequestSortie(4 + i, apronReq, out _, out apronSlots[i]));
            Assert.True(apronSlots[i].LocalLateralMeters < -30.0, $"Expected west apron pad, got lateral {apronSlots[i].LocalLateralMeters:F1} m");
        }

        Assert.InRange(apronSlots[0].LocalAlongMeters, 76.0, 154.0);
        Assert.InRange(apronSlots[3].LocalAlongMeters, 490.0, 570.0);
        double padDist = SpawnSlotManager.HorizontalDistanceMeters(apronSlots[0].Lat, apronSlots[0].Lon, apronSlots[1].Lat, apronSlots[1].Lon);
        Assert.True(padDist >= 35.0, $"Expected apron pads >= 35 m apart, got {padDist:F1} m");
    }

    [Fact]
    public void StaticTargets_DrainTickets_ThrottleAirfield_AndRejectFriendlyFireScore()
    {
        OperationDefinition op = OperationDefinition.Parse(SampleOperationJson);
        var director = new OnlineMissionDirector(op);
        director.RegisterPeer(1, "Allied1", "oidc|a1@private.example");
        director.RegisterPeer(2, "Allied2", "oidc|a2@private.example");
        director.RegisterPeer(3, "Axis1", "oidc|x1@private.example");
        Assert.True(director.SelectCoalition(1, "allies", out _, out _));
        Assert.True(director.SelectCoalition(2, "allies", out _, out _));
        Assert.True(director.SelectCoalition(3, "axis", out _, out _));

        // Friendly fire air kill MUST NOT award positive score.
        int ffDelta = director.RecordAirKill(1, 2);
        Assert.True(ffDelta <= 0);
        Assert.True(director.Scoreboard.TryGetPeerStats(1, out OnlinePeerStats ffStats));
        Assert.Equal(0, ffStats.AirKills);
        Assert.Equal(1, ffStats.FriendlyFireKills);
        Assert.True(ffStats.Score < 0);

        // Enemy air kill awards positive score.
        int enemyDelta = director.RecordAirKill(1, 3);
        Assert.Equal(OnlineScoreboard.AirKillPoints, enemyDelta);

        // Public roster never exposes OIDC identityKey or raw emails.
        OnlineRosterPacket roster = director.BuildRosterPacket();
        Assert.Equal(3, roster.Entries.Count);
        foreach (OnlineRosterEntry entry in roster.Entries)
        {
            Assert.DoesNotContain("@", entry.Callsign, StringComparison.Ordinal);
            Assert.DoesNotContain("oidc|", entry.Callsign, StringComparison.Ordinal);
        }

        // Damaging strategic facility 2001 by 50% drains 300 Axis tickets (600 * 0.5).
        Assert.True(director.ApplyFacilityHealth(2001, 0.5, attackerPeerId: 1));
        Assert.Equal(700.0, director.GetCoalitionTickets("axis"), precision: 6);
        // Repeating same health does not double-drain.
        Assert.False(director.ApplyFacilityHealth(2001, 0.5, attackerPeerId: 1));
        Assert.Equal(700.0, director.GetCoalitionTickets("axis"), precision: 6);

        // Damaging airfield_infra target drains tickets AND lowers airfield readiness.
        Assert.True(director.ApplyAreaTargetDamage(49.1733, -0.4500, 0.5, attackerPeerId: 1));
        Assert.Equal(500.0, director.GetCoalitionTickets("axis"), precision: 6);
        int caenIdx = op.FindAirfieldIndex("caen-carpiquet");
        Assert.Equal((byte)50, director.Planeset.GetAirfieldReadinessPercent(caenIdx));
    }

    [Fact]
    public void VictoryDebriefAndPlaylistRotation_WorkForTicketsSectorsAndTimer()
    {
        OperationDefinition op1 = OperationDefinition.Parse(SampleOperationJson);
        OperationDefinition op2 = BuildSecondOperation();
        var director = new OnlineMissionDirector(new[] { op1, op2 }, loopPlaylist: true);
        director.RegisterPeer(1, "Pilot1", "id-1");
        Assert.True(director.SelectCoalition(1, "allies", out _, out _));

        // Destroying both Axis static targets (600 + 400 = 1000 tickets) triggers TicketsDepleted victory.
        Assert.True(director.ApplyFacilityHealth(2001, 0.0, attackerPeerId: 1));
        Assert.True(director.ApplyStaticTargetHealth("caen-hangars", 0.0, attackerPeerId: 1));
        Assert.True(director.InDebrief);
        Assert.Equal(VictoryReason.TicketsDepleted, director.VictoryReason);
        Assert.Equal("allies", director.WinnerCoalitionId);
        Assert.Equal(60.0, director.DebriefRemainingSeconds);

        // Spawns rejected during debrief.
        Assert.False(director.RequestSortie(1, new OnlineSortieRequestPacket(
            SortieRequestAction.Spawn, "allies", "alg-a1-saint-pierre-du-mont", SpawnKind.RunwayThreshold, "spitfire-mk9", "", 0.8, 250),
            out OnlineSortieResultPacket rejected, out _));
        Assert.Equal(SortieRejectReason.MissionInDebrief, rejected.RejectReason);

        // Tick 60 s debrief -> RotationPending becomes true -> RotateToNextOperation advances to op2.
        director.Tick(59.0);
        Assert.False(director.RotationPending);
        director.Tick(1.0);
        Assert.True(director.RotationPending);

        OperationDefinition next = director.RotateToNextOperation();
        Assert.Equal("battle-of-britain-1940", next.Id);
        Assert.Equal(1, director.PlaylistIndex);
        Assert.Equal(1, director.RotationCount);
        Assert.False(director.InDebrief);
        Assert.False(director.RotationPending);
        Assert.Equal(1000.0, director.GetCoalitionTickets("axis"));
        Assert.True(director.Scoreboard.TryGetPeerStats(1, out _)); // connected peer preserved in Ready Room

        // Timer expiry victory (3 h): drain 50 Axis tickets so Allies leads at expiry.
        director.DrainCoalitionTickets(op2.FindCoalitionIndex("axis"), 50.0);
        director.Tick(10_800.0);
        Assert.True(director.InDebrief);
        Assert.Equal(VictoryReason.TimeExpired, director.VictoryReason);
        Assert.Equal("allies", director.WinnerCoalitionId);

        // SectorGoal victory check.
        string sectorGoalJson = SampleOperationJson.Replace("\"sectorGoal\": 0", "\"sectorGoal\": 2");
        var sectorDirector = new OnlineMissionDirector(OperationDefinition.Parse(sectorGoalJson));
        Assert.True(sectorDirector.SetSectorState("caen-sector", "allies", 100.0, contested: false));
        Assert.True(sectorDirector.InDebrief);
        Assert.Equal(VictoryReason.SectorGoal, sectorDirector.VictoryReason);
        Assert.Equal("allies", sectorDirector.WinnerCoalitionId);
    }

    [Fact]
    public void OnlineMissionDirector_TickAndPositionUpdate_AllocateZeroBytesInSteadyState()
    {
        OperationDefinition op = OperationDefinition.Parse(SampleOperationJson);
        var director = new OnlineMissionDirector(op);
        director.RegisterPeer(1, "Allied1", "id-1");
        director.RegisterPeer(2, "Axis1", "id-2");
        Assert.True(director.SelectCoalition(1, "allies", out _, out _));
        Assert.True(director.SelectCoalition(2, "axis", out _, out _));
        Assert.True(director.RequestSortie(1, new OnlineSortieRequestPacket(
            SortieRequestAction.Spawn, "allies", "gb-raf-odiham", SpawnKind.AirSpawnGate, "b17g", "", 0.8, 300),
            out _, out SpawnSlotAssignment a1));
        Assert.True(director.RequestSortie(2, new OnlineSortieRequestPacket(
            SortieRequestAction.Spawn, "axis", "caen-carpiquet", SpawnKind.RunwayThreshold, "fw190-a8", "", 0.8, 300),
            out _, out SpawnSlotAssignment a2));

        // Warm up JIT before measuring.
        for (int i = 0; i < 60; i++)
        {
            director.Tick(1.0 / 30.0);
            director.UpdatePeerPosition(1, a1.Lat, a1.Lon);
            director.UpdatePeerPosition(2, a2.Lat, a2.Lon);
        }

        long activeAllocated = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 300; i++)
            {
                director.Tick(1.0 / 30.0);
                director.UpdatePeerPosition(1, a1.Lat, a1.Lon);
                director.UpdatePeerPosition(2, a2.Lat, a2.Lon);
            }
        });
        Assert.Equal(0L, activeAllocated);

        // Also verify 0 B/tick during debrief countdown.
        director.DrainCoalitionTickets(op.FindCoalitionIndex("axis"), 1000.0);
        Assert.True(director.InDebrief);
        director.Tick(1.0 / 30.0);
        long debriefAllocated = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 300; i++)
            {
                director.Tick(1.0 / 30.0);
            }
        });
        Assert.Equal(0L, debriefAllocated);
    }

    [Fact]
    public void ApplyAaaSiteHealth_OnlyDamagesAaaRadarTargets_NotDefendedFacilities()
    {
        string withRadarJson = SampleOperationJson.Replace(
            "\"radiusMeters\": 300.0 }",
            "\"radiusMeters\": 300.0 },\n    { \"id\": \"beachhead-radar\", \"name\": \"Beachhead AAA\", \"kind\": \"aaa_radar\", \"coalition\": \"allies\", \"facilityId\": 0, \"aaaSiteId\": 1012, \"lat\": 49.35, \"lon\": -0.70, \"ticketValue\": 90, \"sectorId\": \"normandy-beachhead\" }");
        var director = new OnlineMissionDirector(OperationDefinition.Parse(withRadarJson));

        // caen-pol (StrategicFacility) lists defending aaaSiteId=1004; destroying AAA 1004 must NOT destroy caen-pol!
        Assert.False(director.ApplyAaaSiteHealth(1004, 0.0));
        Assert.Equal(1000.0, director.GetCoalitionTickets("axis"), precision: 6);
        Assert.Equal(1.0, director.StaticTargets[0].Health, precision: 6);
        Assert.False(director.StaticTargets[0].Destroyed);

        // Dedicated AaaRadar target (aaaSiteId=1012) IS damaged and drains coalition tickets.
        Assert.True(director.ApplyAaaSiteHealth(1012, 0.0));
        Assert.Equal(910.0, director.GetCoalitionTickets("allies"), precision: 6);
        Assert.True(director.StaticTargets[2].Destroyed);
    }

    [Fact]
    public void RequestSortie_FinishSortie_RequiresServerVerifiedRtbForRefundAndBonus()
    {
        OperationDefinition op = OperationDefinition.Parse(SampleOperationJson);
        var director = new OnlineMissionDirector(op);
        director.RegisterPeer(1, "Bomber1", "id-b1");
        Assert.True(director.SelectCoalition(1, "allies", out _, out _));

        var spawnReq = new OnlineSortieRequestPacket(
            SortieRequestAction.Spawn, "allies", "gb-raf-odiham", SpawnKind.AirSpawnGate, "b17g", "", 0.8, 300);

        // Sortie 1: untrusted client sends FinishSortie claiming gb-raf-odiham without server verification -> Aborted, no refund/bonus!
        Assert.True(director.RequestSortie(1, spawnReq, out _, out _));
        Assert.True(director.Planeset.TryGetAvailableStock("gb-raf-odiham", "b17g", out int stockAfterSpawn1));
        Assert.Equal(1, stockAfterSpawn1);

        var finishReq = new OnlineSortieRequestPacket(SortieRequestAction.FinishSortie, AirfieldId: "gb-raf-odiham");
        Assert.True(director.RequestSortie(1, finishReq, out OnlineSortieResultPacket spoofDebrief, out _));
        Assert.Equal(SortieOutcomeKind.Aborted, spoofDebrief.OutcomeKind);
        Assert.False(spoofDebrief.RtbAirframeReturned);
        Assert.Equal(0, spoofDebrief.ScoreDelta);
        Assert.True(director.Planeset.TryGetAvailableStock("gb-raf-odiham", "b17g", out int stockAfterSpoof));
        Assert.Equal(1, stockAfterSpoof);

        // Sortie 2: server verifies friendly landing -> Rtb, +1 stock refund, +50 RTB bonus!
        Assert.True(director.RequestSortie(1, spawnReq, out _, out _));
        Assert.True(director.RequestSortie(1, finishReq, out OnlineSortieResultPacket verifiedDebrief, out _,
            verifiedFriendlyRtb: true, verifiedLandingAirfieldId: "gb-raf-odiham"));
        Assert.Equal(SortieOutcomeKind.Rtb, verifiedDebrief.OutcomeKind);
        Assert.True(verifiedDebrief.RtbAirframeReturned);
        Assert.Equal(OnlineScoreboard.RtbBonusPoints, verifiedDebrief.ScoreDelta);
        Assert.True(director.Planeset.TryGetAvailableStock("gb-raf-odiham", "b17g", out int stockAfterVerified));
        Assert.Equal(1, stockAfterVerified);
    }

    [Fact]
    public void OperationDefinition_RejectsDanglingTargetSectorIdWhenSectorsEmpty()
    {
        string noSectorsJson = SampleOperationJson.Replace(
            """
            "sectors": [
                { "id": "normandy-beachhead", "name": "Normandy Beachhead", "owner": "allies", "contested": true, "lat": 49.33, "lon": -0.68, "radiusKm": 32.0, "airfieldIds": ["alg-a1-saint-pierre-du-mont"] },
                { "id": "caen-sector", "name": "Caen Sector", "owner": "axis", "contested": true, "lat": 49.18, "lon": -0.37, "radiusKm": 28.0, "airfieldIds": ["caen-carpiquet"] }
              ],
            """,
            "\"sectors\": [],");
        Assert.NotEqual(SampleOperationJson, noSectorsJson);
        Assert.False(OperationDefinition.TryParse(noSectorsJson, out _, out string err));
        Assert.Contains("sectorId", err, StringComparison.Ordinal);
    }
}
