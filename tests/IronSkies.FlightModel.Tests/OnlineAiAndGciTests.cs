using System;
using System.IO;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.Online;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Tests;

public sealed class OnlineAiAndGciTests
{
    private const string TestOperationJson = """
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
                { "aircraftId": "p47d-25", "allowedLoadouts": ["", "2x500lb+108gal"], "maxStock": -1, "replenishSeconds": 0 }
              ]
            },
            {
              "airfieldId": "gb-goodwood-aerodrome",
              "coalition": "allies",
              "tier": "tactical",
              "spawnModes": ["apron", "runway"],
              "airSpawnGate": null,
              "planeset": [
                { "aircraftId": "p51d-25", "allowedLoadouts": ["", "2x75gal"], "maxStock": -1, "replenishSeconds": 0 },
                { "aircraftId": "mosquito-fb6", "allowedLoadouts": ["", "4x500lb-bay-and-wings"], "maxStock": 6, "replenishSeconds": 600 },
                { "aircraftId": "c47", "allowedLoadouts": [], "maxStock": -1, "replenishSeconds": 0 }
              ]
            },
            {
              "airfieldId": "gb-raf-odiham",
              "coalition": "allies",
              "tier": "strategic",
              "spawnModes": ["apron", "runway", "air_gate"],
              "airSpawnGate": { "lat": 50.25, "lon": -0.75, "altitudeM": 5000.0, "headingDeg": 170.0, "speedMs": 105.0 },
              "planeset": [
                { "aircraftId": "b17g", "allowedLoadouts": ["", "12x500lb"], "maxStock": 4, "replenishSeconds": 900 },
                { "aircraftId": "b24j", "allowedLoadouts": ["", "12x500lb"], "maxStock": 4, "replenishSeconds": 900 }
              ]
            },
            {
              "airfieldId": "caen-carpiquet",
              "coalition": "axis",
              "tier": "forward",
              "spawnModes": ["apron", "runway"],
              "airSpawnGate": null,
              "planeset": [
                { "aircraftId": "bf109-g6", "allowedLoadouts": ["", "1xsc250"], "maxStock": -1, "replenishSeconds": 0 },
                { "aircraftId": "fw190-a8", "allowedLoadouts": ["", "1xsc500"], "maxStock": -1, "replenishSeconds": 0 }
              ]
            },
            {
              "airfieldId": "evreux-fauville",
              "coalition": "axis",
              "tier": "tactical",
              "spawnModes": ["apron", "runway"],
              "airSpawnGate": null,
              "planeset": [
                { "aircraftId": "bf110-g4", "allowedLoadouts": ["", "2xsc250"], "maxStock": 6, "replenishSeconds": 600 },
                { "aircraftId": "ju88-a4", "allowedLoadouts": ["", "2xsc500"], "maxStock": -1, "replenishSeconds": 0 },
                { "aircraftId": "ju52-3m", "allowedLoadouts": [""], "maxStock": -1, "replenishSeconds": 0 }
              ]
            },
            {
              "airfieldId": "fr-les-mureaux-airfield",
              "coalition": "axis",
              "tier": "strategic",
              "spawnModes": ["apron", "runway", "air_gate"],
              "airSpawnGate": { "lat": 49.05, "lon": 1.45, "altitudeM": 4500.0, "headingDeg": 285.0, "speedMs": 105.0 },
              "planeset": [
                { "aircraftId": "he111-h16", "allowedLoadouts": ["", "8xsc250"], "maxStock": 6, "replenishSeconds": 900 },
                { "aircraftId": "ju88-a4", "allowedLoadouts": ["", "2xsc1000"], "maxStock": -1, "replenishSeconds": 0 }
              ]
            }
          ],
          "sectors": [
            { "id": "normandy-beachhead", "name": "Normandy Beachhead", "owner": "allies", "contested": true, "lat": 49.36, "lon": -0.82, "radiusKm": 32.0, "airfieldIds": ["alg-a1-saint-pierre-du-mont"] },
            { "id": "caen-sector", "name": "Caen Sector", "owner": "axis", "contested": true, "lat": 49.17, "lon": -0.40, "radiusKm": 26.0, "airfieldIds": ["caen-carpiquet"] }
          ],
          "staticTargets": [
            { "id": "caen-pol", "name": "Caen-Carpiquet POL Dump", "kind": "strategic_facility", "coalition": "axis", "facilityId": 2001, "aaaSiteId": 1004, "lat": 49.1765, "lon": -0.4420, "ticketValue": 120, "sectorId": "caen-sector" },
            { "id": "caen-bridge", "name": "Caen Orne Bridge", "kind": "bridge", "coalition": "axis", "facilityId": 0, "aaaSiteId": 0, "lat": 49.1778, "lon": -0.3545, "ticketValue": 90, "sectorId": "caen-sector" },
            { "id": "omaha-aaa", "name": "Omaha Beachhead AAA", "kind": "aaa_radar", "coalition": "allies", "facilityId": 0, "aaaSiteId": 1012, "lat": 49.3690, "lon": -0.8710, "ticketValue": 120, "sectorId": "normandy-beachhead" },
            { "id": "pegasus-bridge", "name": "Orne Canal Bridge", "kind": "bridge", "coalition": "allies", "facilityId": 0, "aaaSiteId": 0, "lat": 49.2199, "lon": -0.2742, "ticketValue": 100, "sectorId": "normandy-beachhead" }
          ]
        }
        """;

    private static OperationDefinition ParseOp() => OperationDefinition.Parse(TestOperationJson);

    private static OnlineDynamicTaskSlot FindTaskByKind(OnlineTaskGenerator gen, string coalition, OnlineTaskKind kind)
    {
        var buf = new OnlineDynamicTaskSlot[OnlineNetProtocol.MaxDynamicTasks];
        int n = gen.CopyCoalitionDynamicTasks(coalition, buf);
        for (int i = 0; i < n; i++)
        {
            if (buf[i].Kind == (byte)kind && buf[i].Status == (byte)OnlineTaskStatus.Active)
                return buf[i];
        }

        throw new InvalidOperationException($"No active {kind} task found for '{coalition}'.");
    }

    private static bool TryFindTaskByKind(
        OnlineTaskGenerator gen, string coalition, OnlineTaskKind kind, out OnlineDynamicTaskSlot slot)
    {
        var buf = new OnlineDynamicTaskSlot[OnlineNetProtocol.MaxDynamicTasks];
        int n = gen.CopyCoalitionDynamicTasks(coalition, buf);
        for (int i = 0; i < n; i++)
        {
            if (buf[i].Kind == (byte)kind && buf[i].Status == (byte)OnlineTaskStatus.Active)
            {
                slot = buf[i];
                return true;
            }
        }

        slot = default;
        return false;
    }

    // -------------------------------------------------------------------------
    // 1. OnlineTaskGenerator tests
    // -------------------------------------------------------------------------

    [Fact]
    public void OnlineTaskGenerator_Seeds3To5SimultaneousTasksPerCoalitionDeterministically()
    {
        OperationDefinition op = ParseOp();
        var g1 = new OnlineTaskGenerator(op);
        var g2 = new OnlineTaskGenerator(op);

        Assert.InRange(g1.GetActiveTaskCount("allies"), 3, 5);
        Assert.InRange(g1.GetActiveTaskCount("axis"), 3, 5);

        var a1 = new OnlineDynamicTaskSlot[16];
        var a2 = new OnlineDynamicTaskSlot[16];
        int n1 = g1.CopyCoalitionDynamicTasks("allies", a1);
        int n2 = g2.CopyCoalitionDynamicTasks("allies", a2);
        Assert.Equal(n1, n2);
        for (int i = 0; i < n1; i++)
        {
            Assert.Equal(a1[i], a2[i]);
            Assert.Equal("allies", a1[i].Coalition);
            Assert.Equal((byte)OnlineTaskStatus.Active, a1[i].Status);
        }

        // Shipped normandy-breakout-1944.json also seeds 3..5 tasks per side cleanly.
        string shippedPath = Path.GetFullPath(Path.Combine(
            AppContext.BaseDirectory, "..", "..", "..", "..", "..",
            "game", "assets", "online_operations", "normandy-breakout-1944.json"));
        if (File.Exists(shippedPath))
        {
            OperationDefinition shipped = OperationDefinition.Parse(File.ReadAllText(shippedPath));
            var gs = new OnlineTaskGenerator(shipped);
            Assert.InRange(gs.GetActiveTaskCount("allies"), 3, 5);
            Assert.InRange(gs.GetActiveTaskCount("axis"), 3, 5);
        }
    }

    [Fact]
    public void OnlineTaskGenerator_PairsBomberEscortAndIntercept_AndResolvesBothOutcomes()
    {
        OperationDefinition op = ParseOp();

        // Outcome A: Bombers survive and deliver bombs -> Escort succeeds, Intercept fails, defender loses tickets.
        var directorA = new OnlineMissionDirector(op);
        var genA = new OnlineTaskGenerator(op, seedOverride: 1001UL);
        string escortSide = TryFindTaskByKind(genA, "allies", OnlineTaskKind.BomberStreamEscort, out OnlineDynamicTaskSlot escortA)
            ? "allies"
            : "axis";
        if (escortSide == "axis") escortA = FindTaskByKind(genA, "axis", OnlineTaskKind.BomberStreamEscort);
        string interceptSide = escortSide == "allies" ? "axis" : "allies";
        OnlineDynamicTaskSlot interceptA = FindTaskByKind(genA, interceptSide, OnlineTaskKind.BomberStreamIntercept);

        Assert.True(genA.TryGetTaskMetadata(escortA.TaskId, out OnlineTaskMetadata escortMetaA));
        Assert.Equal(interceptA.TaskId, escortMetaA.PairedTaskId);

        Assert.True(genA.ReportBomberRaidProgress(escortA.TaskId, totalBombers: 4, survivingBombers: 3, routeProgress01: 1.0, bombsDelivered: true));
        Assert.True(genA.TryGetTaskMetadata(escortA.TaskId, out OnlineTaskMetadata escortDone));
        Assert.True(genA.TryGetTaskMetadata(interceptA.TaskId, out OnlineTaskMetadata interceptDone));
        Assert.Equal(OnlineTaskStatus.Succeeded, escortDone.Status);
        Assert.Equal(OnlineTaskStatus.Failed, interceptDone.Status);

        double drainedA = genA.ApplyPendingTicketDrains(directorA);
        Assert.True(drainedA > 0.0);
        Assert.True(directorA.GetCoalitionTickets(interceptSide) < 1000.0);
        Assert.Equal(1000.0, directorA.GetCoalitionTickets(escortSide));

        // Outcome B: Defenders shoot down >= 70% (3/4 = 75%) before drop -> Intercept succeeds, Escort fails!
        var directorB = new OnlineMissionDirector(op);
        var genB = new OnlineTaskGenerator(op, seedOverride: 1001UL);
        OnlineDynamicTaskSlot escortB = FindTaskByKind(genB, escortSide, OnlineTaskKind.BomberStreamEscort);
        OnlineDynamicTaskSlot interceptB = FindTaskByKind(genB, interceptSide, OnlineTaskKind.BomberStreamIntercept);

        Assert.True(genB.ReportBomberRaidProgress(interceptB.TaskId, totalBombers: 4, survivingBombers: 1, routeProgress01: 0.6, bombsDelivered: false));
        Assert.True(genB.TryGetTaskMetadata(interceptB.TaskId, out OnlineTaskMetadata intWin));
        Assert.True(genB.TryGetTaskMetadata(escortB.TaskId, out OnlineTaskMetadata escLose));
        Assert.Equal(OnlineTaskStatus.Succeeded, intWin.Status);
        Assert.Equal(OnlineTaskStatus.Failed, escLose.Status);

        double drainedB = genB.ApplyPendingTicketDrains(directorB);
        Assert.True(drainedB > 0.0);
        Assert.True(directorB.GetCoalitionTickets(escortSide) < 1000.0);
    }

    [Fact]
    public void OnlineTaskGenerator_LogisticsInterdiction_Requires70PercentDestruction()
    {
        OperationDefinition op = ParseOp();
        var director = new OnlineMissionDirector(op);
        var gen = new OnlineTaskGenerator(op, seedOverride: 2026UL);

        OnlineDynamicTaskSlot convoy = FindTaskByKind(gen, "allies", OnlineTaskKind.LogisticsInterdiction);
        Assert.True(gen.BindTrafficGroup(convoy.TaskId, trafficGroupId: 501u, totalUnits: 10));

        // 6/10 = 60% (< 70%): stays Active, no ticket reward yet.
        Assert.True(gen.ReportConvoyDamage(convoy.TaskId, destroyedUnits: 6, totalUnits: 10));
        Assert.True(gen.TryGetTaskMetadata(convoy.TaskId, out OnlineTaskMetadata mid));
        Assert.Equal(OnlineTaskStatus.Active, mid.Status);
        Assert.Equal((byte)60, mid.ProgressPercent);
        Assert.Equal(0, gen.PendingTicketDrainCount);

        // 7/10 = 70% (>= 70%): succeeds immediately and awards Axis ticket drain!
        Assert.True(gen.RecordConvoyUnitDestroyed(convoy.TaskId, 1));
        Assert.True(gen.TryGetTaskMetadata(convoy.TaskId, out OnlineTaskMetadata done));
        Assert.Equal(OnlineTaskStatus.Succeeded, done.Status);
        Assert.Equal((byte)70, done.ProgressPercent);

        double drained = gen.ApplyPendingTicketDrains(director);
        Assert.True(drained > 0.0);
        Assert.True(director.GetCoalitionTickets("axis") < 1000.0);

        // Axis convoy reaching destination with < 70% destroyed -> Failed.
        OnlineDynamicTaskSlot axisConvoy = FindTaskByKind(gen, "axis", OnlineTaskKind.LogisticsInterdiction);
        Assert.True(gen.ReportConvoyDamage(axisConvoy.TaskId, destroyedUnits: 2, totalUnits: 8));
        Assert.True(gen.ReportConvoyArrived(axisConvoy.TaskId));
        Assert.True(gen.TryGetTaskMetadata(axisConvoy.TaskId, out OnlineTaskMetadata failedConvoy));
        Assert.Equal(OnlineTaskStatus.Failed, failedConvoy.Status);
    }

    [Fact]
    public void OnlineTaskGenerator_FrontlineCasAndCap_ShiftSectorsAndReplenishOnExpiry()
    {
        OperationDefinition op = ParseOp();
        var director = new OnlineMissionDirector(op);
        var gen = new OnlineTaskGenerator(op, seedOverride: 3030UL, defaultTaskDurationSeconds: 120.0);

        // Frontline CAS shifts contested sector progress and completes after 6 kills.
        OnlineDynamicTaskSlot cas = FindTaskByKind(gen, "allies", OnlineTaskKind.FrontlineCas);
        Assert.True(gen.TryGetTaskMetadata(cas.TaskId, out OnlineTaskMetadata casMeta));
        Assert.True(gen.RecordFrontlineCasKill("allies", casMeta.SectorId, kills: 6, director: director));
        Assert.True(gen.TryGetTaskMetadata(cas.TaskId, out OnlineTaskMetadata casDone));
        Assert.Equal(OnlineTaskStatus.Succeeded, casDone.Status);
        Assert.True(gen.PendingSectorShiftCount >= 1);

        // Air Superiority CAP progresses via presence + air kills.
        OnlineDynamicTaskSlot cap = FindTaskByKind(gen, "allies", OnlineTaskKind.AirSuperiorityCap);
        Assert.True(gen.TryGetTaskMetadata(cap.TaskId, out OnlineTaskMetadata capMeta));
        gen.UpdatePeerTelemetry(peerId: 7, "allies", capMeta.ExactLat, capMeta.ExactLon, altitudeAglM: 2500.0);
        gen.Tick(30.0); // 30 s presence -> 25%
        Assert.True(gen.RecordCapAirKill("allies", capMeta.ExactLat, capMeta.ExactLon)); // +25%
        Assert.True(gen.RecordCapAirKill("allies", capMeta.ExactLat, capMeta.ExactLon)); // +25%
        Assert.True(gen.RecordCapAirKill("allies", capMeta.ExactLat, capMeta.ExactLon)); // +25% -> 100%
        Assert.True(gen.TryGetTaskMetadata(cap.TaskId, out OnlineTaskMetadata capDone));
        Assert.Equal(OnlineTaskStatus.Succeeded, capDone.Status);

        // Expire remaining tasks and confirm automatic deterministic replenishment keeps 3..5 active per side.
        OnlineTaskTickResult res = gen.Tick(130.0);
        Assert.True(res.FailedOrExpiredCount > 0);
        Assert.InRange(gen.GetActiveTaskCount("allies"), 3, 5);
        Assert.InRange(gen.GetActiveTaskCount("axis"), 3, 5);
    }

    [Fact]
    public void OnlineTaskGenerator_AerialReconOverflyAndRtb_EnforcesStrictCoalitionIsolation()
    {
        OperationDefinition op = ParseOp();
        var director = new OnlineMissionDirector(op);
        var gen = new OnlineTaskGenerator(op, seedOverride: 4040UL);

        OnlineDynamicTaskSlot recon = FindTaskByKind(gen, "allies", OnlineTaskKind.AerialRecon);
        Assert.False(recon.RevealedByRecon);
        Assert.True(gen.TryGetTaskMetadata(recon.TaskId, out OnlineTaskMetadata meta));

        // Before RTB, Allies only receive coarse search coords (not exact target coords!).
        OnlineObjectivePacket alliesBefore = gen.BuildCoalitionObjectivePacket(director, "allies");
        OnlineDynamicTaskSlot beforeSlot = Assert.Single(alliesBefore.DynamicTasks, t => t.TaskId == recon.TaskId);
        Assert.False(beforeSlot.RevealedByRecon);
        Assert.Equal(meta.CoarseLat, beforeSlot.Lat, precision: 6);
        Assert.Equal(meta.CoarseLon, beforeSlot.Lon, precision: 6);

        // Outside radius (> 2500 m) or outside altitude window (< 800 m or > 6500 m) MUST NOT capture film.
        Assert.False(gen.UpdatePeerTelemetry(11, "allies", meta.ExactLat + 0.05, meta.ExactLon, 2500.0));
        Assert.False(gen.UpdatePeerTelemetry(11, "allies", meta.ExactLat, meta.ExactLon, 500.0));
        Assert.False(gen.UpdatePeerTelemetry(11, "allies", meta.ExactLat, meta.ExactLon, 7000.0));
        Assert.False(gen.IsPeerCarryingReconFilm(11, out _));

        // Valid camera pass (<= 2500 m horizontal, 800..6500 m AGL) marks peer carrying film, NOT yet revealed!
        Assert.True(gen.UpdatePeerTelemetry(11, "allies", meta.ExactLat + 0.005, meta.ExactLon, 3000.0));
        Assert.True(gen.IsPeerCarryingReconFilm(11, out uint carriedTask));
        Assert.Equal(recon.TaskId, carriedTask);
        Assert.False(gen.IsTaskRevealedForCoalition(recon.TaskId, "allies"));

        // Shot down or unverified landing loses recon film and does NOT reveal target!
        Assert.False(gen.NotifyPeerSortieEnded(11, "allies", SortieOutcomeKind.ShotDown, verifiedFriendlyLanding: false));
        Assert.False(gen.IsPeerCarryingReconFilm(11, out _));
        Assert.False(gen.IsTaskRevealedForCoalition(recon.TaskId, "allies"));

        // Second pass + unverified RTB still blocked!
        Assert.True(gen.UpdatePeerTelemetry(12, "allies", meta.ExactLat, meta.ExactLon, 2200.0));
        Assert.False(gen.NotifyPeerSortieEnded(12, "allies", SortieOutcomeKind.Rtb, verifiedFriendlyLanding: false));
        Assert.False(gen.IsTaskRevealedForCoalition(recon.TaskId, "allies"));

        // Third pass + VERIFIED friendly landing unlocks RevealedByRecon for Allies ONLY!
        Assert.True(gen.UpdatePeerTelemetry(13, "allies", meta.ExactLat, meta.ExactLon, 2400.0));
        Assert.True(gen.NotifyPeerSortieEnded(13, "allies", SortieOutcomeKind.Rtb, verifiedFriendlyLanding: true));
        Assert.True(gen.IsTaskRevealedForCoalition(recon.TaskId, "allies"));
        Assert.False(gen.IsTaskRevealedForCoalition(recon.TaskId, "axis"));
        Assert.True(gen.IsTargetRevealedForCoalition(meta.TargetId, "allies"));
        Assert.False(gen.IsTargetRevealedForCoalition(meta.TargetId, "axis"));

        // Strict coalition filtering (zero spy leaks!):
        OnlineObjectivePacket alliesAfter = gen.BuildCoalitionObjectivePacket(director, "allies");
        OnlineObjectivePacket axisAfter = gen.BuildCoalitionObjectivePacket(director, "axis");
        OnlineObjectivePacket spectatorAfter = gen.BuildCoalitionObjectivePacket(director, "");

        Assert.Empty(spectatorAfter.DynamicTasks);
        Assert.All(alliesAfter.DynamicTasks, t => Assert.Equal("allies", t.Coalition));
        Assert.All(axisAfter.DynamicTasks, t => Assert.Equal("axis", t.Coalition));
        Assert.DoesNotContain(axisAfter.DynamicTasks, t => t.TaskId == recon.TaskId || t.RevealedByRecon);

        OnlineDynamicTaskSlot revealedSlot = Assert.Single(alliesAfter.DynamicTasks, t => t.TaskId == recon.TaskId);
        Assert.True(revealedSlot.RevealedByRecon);
        Assert.Equal(meta.ExactLat, revealedSlot.Lat, precision: 6);
        Assert.Equal(meta.ExactLon, revealedSlot.Lon, precision: 6);
        Assert.Equal((byte)OnlineTaskStatus.Succeeded, revealedSlot.Status);

        // Coalition-filtered objective packet round-trips cleanly on wire (TypeObjectiveUpdate = 48).
        byte[] wire = OnlineNetProtocol.EncodeObjectives(alliesAfter);
        Assert.True(OnlineNetProtocol.TryDecodeObjectives(wire, out OnlineObjectivePacket? decoded));
        Assert.NotNull(decoded);
        Assert.Equal(alliesAfter.DynamicTasks.Count, decoded!.DynamicTasks.Count);
        Assert.Contains(decoded.DynamicTasks, t => t.TaskId == recon.TaskId && t.RevealedByRecon);
    }

    [Fact]
    public void OnlineTaskGenerator_SteadyStateTickAndTelemetry_AllocateZeroBytes()
    {
        OperationDefinition op = ParseOp();
        var gen = new OnlineTaskGenerator(op, seedOverride: 5050UL);

        // Warm up JIT.
        for (int i = 0; i < 60; i++)
        {
            gen.UpdatePeerTelemetry(1, "allies", 49.36, -0.82, 2500.0);
            gen.UpdatePeerTelemetry(2, "axis", 49.17, -0.40, 2500.0);
            gen.Tick(1.0 / 30.0);
        }

        long allocated = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 300; i++)
            {
                gen.UpdatePeerTelemetry(1, "allies", 49.36, -0.82, 2500.0);
                gen.UpdatePeerTelemetry(2, "axis", 49.17, -0.40, 2500.0);
                gen.Tick(1.0 / 30.0);
            }
        });
        Assert.Equal(0L, allocated);
    }

    // -------------------------------------------------------------------------
    // 2. OnlineAiScaler tests
    // -------------------------------------------------------------------------

    [Fact]
    public void OnlineAiScaler_BudgetScalingCurve_MatchesSpecAt1_12_18_24_64Humans()
    {
        OnlineAiBudget b0 = OnlineAiScaler.ComputeBudget(0);
        Assert.Equal(0, b0.TotalCombatCap);

        OnlineAiBudget b1 = OnlineAiScaler.ComputeBudget(1);
        OnlineAiBudget b12 = OnlineAiScaler.ComputeBudget(12);
        OnlineAiBudget b18 = OnlineAiScaler.ComputeBudget(18);
        OnlineAiBudget b24 = OnlineAiScaler.ComputeBudget(24);
        OnlineAiBudget b64 = OnlineAiScaler.ComputeBudget(64);

        // 1..12 humans -> 16..24 total (8..12 CAP + 4..6 bombers + 2..4 escorts + 2 recon).
        foreach (OnlineAiBudget b in new[] { b1, b12 })
        {
            Assert.InRange(b.TotalCombatCap, 16, 24);
            Assert.InRange(b.MaxCapFighters, 8, 12);
            Assert.InRange(b.MaxBomberRaidAircraft, 4, 6);
            Assert.InRange(b.MaxEscortFighters, 2, 4);
            Assert.Equal(2, b.MaxReconAircraft);
            Assert.Equal(b.MaxCapFighters + b.MaxBomberRaidAircraft + b.MaxEscortFighters + b.MaxReconAircraft, b.TotalCombatCap);
        }

        // 13..23 humans -> smooth monotonic linear taper of CAP down toward 4.
        Assert.InRange(b18.MaxCapFighters, 5, 11);
        Assert.True(b12.MaxCapFighters > b18.MaxCapFighters && b18.MaxCapFighters > b24.MaxCapFighters);

        // 24..64 humans -> 0..4 CAP while bomber/escort/recon stay active within <= 12 ms budget.
        Assert.InRange(b24.MaxCapFighters, 0, 4);
        Assert.Equal(4, b24.MaxCapFighters);
        Assert.Equal(0, b64.MaxCapFighters);
        Assert.InRange(b64.MaxBomberRaidAircraft, 1, 6);
        Assert.InRange(b64.MaxEscortFighters, 1, 4);
        Assert.InRange(b64.MaxReconAircraft, 1, 2);

        // Monotonic across the entire 1..64 population range.
        OnlineAiBudget prev = OnlineAiScaler.ComputeBudget(1);
        for (int h = 2; h <= 64; h++)
        {
            OnlineAiBudget cur = OnlineAiScaler.ComputeBudget(h);
            Assert.True(cur.MaxCapFighters <= prev.MaxCapFighters, $"CAP increased at h={h}");
            Assert.True(cur.TotalCombatCap <= prev.TotalCombatCap, $"Total increased at h={h}");
            prev = cur;
        }

        // Tick-pressure shedding trims CAP fighters smoothly when tick approaches 12 ms.
        OnlineAiBudget throttled = OnlineAiScaler.ComputeBudget(8, serverTickMs: 12.0);
        Assert.Equal(0, throttled.MaxCapFighters);
        Assert.True(throttled.MaxBomberRaidAircraft >= 4);
    }

    [Fact]
    public void OnlineAiScaler_BuildsHistoricalPlanesetFlightPlans_AndAllocatesZeroBytesInHotPath()
    {
        OperationDefinition op = ParseOp();
        var planeset = new CoalitionPlaneset(op);
        var scaler = new OnlineAiScaler(op, seedOverride: 777UL);

        // Allied CAP selects fighter (never C-47 or B-17).
        Assert.True(scaler.TryBuildFlightPlan(OnlineAiRole.CapFighter, "allies", 49.25, -0.55, 4, taskId: 1u, out OnlineAiFlightPlan? capPlan, planeset));
        Assert.NotNull(capPlan);
        Assert.Equal(OnlineAiAircraftClass.Fighter, OnlineAiScaler.ClassifyAircraft(capPlan!.AircraftId));
        Assert.Equal(4, capPlan.Waypoints.Count);
        Assert.Equal(OnlineAiWaypointKind.Ingress, capPlan.Waypoints[0].Kind);
        Assert.Equal(OnlineAiWaypointKind.Patrol, capPlan.Waypoints[1].Kind);
        Assert.Equal(OnlineAiWaypointKind.Egress, capPlan.Waypoints[2].Kind);
        Assert.Equal(OnlineAiWaypointKind.Rtb, capPlan.Waypoints[3].Kind);

        // Allied BomberRaid selects heavy bomber from strategic base with air-spawn gate & bomb loadout.
        Assert.True(scaler.TryBuildFlightPlan(OnlineAiRole.BomberRaid, "allies", 49.1765, -0.4420, 6, taskId: 2u, out OnlineAiFlightPlan? alliedBomber, planeset));
        Assert.NotNull(alliedBomber);
        Assert.Equal(OnlineAiAircraftClass.HeavyBomber, OnlineAiScaler.ClassifyAircraft(alliedBomber!.AircraftId));
        Assert.True(alliedBomber.UsesAirSpawnGate);
        Assert.NotEmpty(alliedBomber.LoadoutName);

        // Axis BomberRaid selects medium bomber (Ju 88 / He 111), never Ju 52 transport.
        Assert.True(scaler.TryBuildFlightPlan(OnlineAiRole.BomberRaid, "axis", 49.3690, -0.8710, 4, taskId: 3u, out OnlineAiFlightPlan? axisBomber, planeset));
        Assert.NotNull(axisBomber);
        Assert.Equal(OnlineAiAircraftClass.MediumBomber, OnlineAiScaler.ClassifyAircraft(axisBomber!.AircraftId));
        Assert.NotEqual("ju52-3m", axisBomber.AircraftId);

        // Recon selects fast twin/fighter (Mosquito for Allies, Bf 110 for Axis) at camera-valid altitude (800..6500 m).
        Assert.True(scaler.TryBuildFlightPlan(OnlineAiRole.Recon, "allies", 49.1765, -0.4420, 1, taskId: 4u, out OnlineAiFlightPlan? reconPlan, planeset));
        Assert.NotNull(reconPlan);
        Assert.Equal("mosquito-fb6", reconPlan!.AircraftId);
        Assert.InRange(reconPlan.Waypoints[1].AltitudeM, OnlineTaskGenerator.ReconMinAltitudeAglMeters, OnlineTaskGenerator.ReconMaxAltitudeAglMeters);

        // Zero-allocation probe for Tick + TryBuildFlightPlanInto.
        OnlineAiWaypoint[] wpBuf = new OnlineAiWaypoint[OnlineAiScaler.MaxWaypointsPerPlan];
        for (int i = 0; i < 30; i++)
        {
            scaler.Tick(1.0 / 30.0, 16);
            scaler.TryBuildFlightPlanInto(OnlineAiRole.CapFighter, "axis", 49.30, -0.60, 2, 10u, wpBuf, out _, out _, planeset);
        }

        long allocated = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 300; i++)
            {
                scaler.Tick(1.0 / 30.0, 16);
                scaler.TryBuildFlightPlanInto(OnlineAiRole.CapFighter, "axis", 49.30, -0.60, 2, 10u, wpBuf, out _, out _, planeset);
            }
        });
        Assert.Equal(0L, allocated);
    }

    // -------------------------------------------------------------------------
    // 3. OnlineGciDirector tests
    // -------------------------------------------------------------------------

    [Fact]
    public void OnlineGciDirector_RecognizesEwrEquipment_AndEnforcesRadioHorizonAndRange()
    {
        Assert.True(OnlineGciDirector.IsEwrEquipmentId("chain-home"));
        Assert.True(OnlineGciDirector.IsEwrEquipmentId("chain-home-low"));
        Assert.True(OnlineGciDirector.IsEwrEquipmentId("freya"));
        Assert.True(OnlineGciDirector.IsEwrEquipmentId("wurzburg"));
        Assert.True(OnlineGciDirector.IsEwrEquipmentId("wurzburg-riese"));
        Assert.True(OnlineGciDirector.IsEwrEquipmentId("scr-584"));
        Assert.False(OnlineGciDirector.IsEwrEquipmentId("flak-88-36"));
        Assert.False(OnlineGciDirector.IsEwrEquipmentId("kommandogeraet-40"));
        Assert.False(OnlineGciDirector.IsEwrEquipmentId("barrage-balloon"));

        Assert.Equal(160.0, OnlineGciDirector.GetDefaultRadarRangeKm("chain-home"));
        Assert.Equal(120.0, OnlineGciDirector.GetDefaultRadarRangeKm("freya"));
        Assert.Equal(70.0, OnlineGciDirector.GetDefaultRadarRangeKm("wurzburg-riese"));
        Assert.Equal(50.0, OnlineGciDirector.GetDefaultRadarRangeKm("wurzburg"));
        Assert.Equal(50.0, OnlineGciDirector.GetDefaultRadarRangeKm("scr-584"));

        // Radio horizon formula: 4.12 * (sqrt(100) + sqrt(50)) ~= 70.33 km.
        double horizonKm = OnlineGciDirector.ComputeRadioHorizonKm(100.0, 50.0);
        Assert.InRange(horizonKm, 70.0, 70.7);

        // Freya at 100 m elevation, 120 km max range at (49.0, 0.0).
        var freya = new AaaRadarSiteState(1003, "axis", 49.0, 0.0, 100.0, 120.0, Alive: true, "caen-sector");

        // ~85 km north (0.764 deg lat): low-flying aircraft at 50 m AGL is BELOW 70.3 km horizon -> UNDETECTED!
        var lowSkimmer = new GciAircraftContact(1, "allies", 49.764, 0.0, 50.0, 50.0, 180.0, 130.0, IsBomber: false);
        Assert.False(OnlineGciDirector.CanRadarDetect(in freya, in lowSkimmer, out _, out _));

        // Same horizontal position climbing to 3,000 m AGL -> horizon ~267 km, inside 120 km max range -> DETECTED!
        var highContact = lowSkimmer with { AltitudeMslM = 3000.0, AltitudeAglM = 3000.0 };
        Assert.True(OnlineGciDirector.CanRadarDetect(in freya, in highContact, out double distKm, out double brgDeg));
        Assert.InRange(distKm, 83.0, 87.0);
        Assert.Equal((ushort)0, OnlineGciDirector.RoundBearingToNearestTenDegrees(brgDeg));

        // Beyond 120 km radar range (~135 km north) even at 6,000 m -> UNDETECTED!
        var tooFar = highContact with { Lat = 50.215, AltitudeMslM = 6000.0, AltitudeAglM = 6000.0 };
        Assert.False(OnlineGciDirector.CanRadarDetect(in freya, in tooFar, out _, out _));

        // Friendly aircraft NEVER triggers detection on own coalition radar.
        var friendly = highContact with { Coalition = "axis" };
        Assert.False(OnlineGciDirector.CanRadarDetect(in freya, in friendly, out _, out _));
    }

    [Fact]
    public void OnlineGciDirector_ClustersRaidsWithin8Km_RateLimits_AndRoundTripsWirePacket()
    {
        OperationDefinition op = ParseOp();
        var gci = new OnlineGciDirector(op, minBroadcastIntervalSeconds: 30.0, maxBroadcastIntervalSeconds: 30.0);

        AaaRadarSiteState[] radars =
        {
            new AaaRadarSiteState(1003, "axis", 49.00, 0.00, 120.0, 120.0, Alive: true, "caen-sector"),
            new AaaRadarSiteState(1001, "allies", 50.80, -0.50, 150.0, 160.0, Alive: true, "southern-england"),
        };

        // 5 Allied bombers clustered within ~4 km east of Axis Freya + 1 lone Axis fighter north of Allied Chain Home.
        GciAircraftContact[] contacts =
        {
            new GciAircraftContact(101, "allies", 49.00, 0.55, 4572.0, 4500.0, 270.0, 100.0, IsBomber: true),
            new GciAircraftContact(102, "allies", 49.01, 0.56, 4572.0, 4500.0, 270.0, 100.0, IsBomber: true),
            new GciAircraftContact(103, "allies", 48.99, 0.56, 4572.0, 4500.0, 270.0, 100.0, IsBomber: true),
            new GciAircraftContact(104, "allies", 49.00, 0.58, 4572.0, 4500.0, 270.0, 100.0, IsBomber: true),
            new GciAircraftContact(105, "allies", 49.02, 0.57, 4572.0, 4500.0, 270.0, 100.0, IsBomber: true),
            // Separate 2-plane fighter flight 35 km north of the bomber raid (distinct cluster!).
            new GciAircraftContact(106, "allies", 49.35, 0.00, 3048.0, 3000.0, 180.0, 140.0, IsBomber: false),
            new GciAircraftContact(107, "allies", 49.36, 0.01, 3048.0, 3000.0, 180.0, 140.0, IsBomber: false),
            // Lone Axis scout south of Allied radar.
            new GciAircraftContact(201, "axis", 50.30, -0.50, 3048.0, 3000.0, 0.0, 130.0, IsBomber: false),
        };

        var broadcasts = new OnlineGciBroadcast[8];
        int emitted = gci.Step(0.1, radars, contacts, broadcasts);

        // Exactly 1 broadcast per coalition (2 total); Axis sees 2 clustered raids (5-bomber LargeFormation + 2-fighter Flight).
        Assert.Equal(2, emitted);
        Assert.Equal(2, gci.GetLastDetectedRaidCount("axis"));
        Assert.Equal(1, gci.GetLastDetectedRaidCount("allies"));

        OnlineGciBroadcast axisMsg = broadcasts[0].RecipientCoalition == "axis" ? broadcasts[0] : broadcasts[1];
        OnlineGciBroadcast alliesMsg = broadcasts[0].RecipientCoalition == "allies" ? broadcasts[0] : broadcasts[1];

        // Axis receives the prioritized bomber raid: east (~90 deg), ~41 km, angels 15 (4572 m), heading west (octant 6), size 5.
        Assert.Equal(OnlineGciCalloutKind.BomberRaid, axisMsg.CalloutKind);
        Assert.Equal((byte)5, axisMsg.ContactSize);
        Assert.Equal(GciRaidSize.LargeFormation, axisMsg.RaidSize);
        Assert.Equal((ushort)90, axisMsg.BearingDeg);
        Assert.InRange(axisMsg.RangeKm, (ushort)38, (ushort)44);
        Assert.Equal((byte)15, axisMsg.AltitudeAngels);
        Assert.Equal((byte)6, axisMsg.HeadingOctant);
        Assert.Equal("caen-sector", axisMsg.SectorId);
        Assert.Equal(1003, axisMsg.RadarSiteId);

        // Allies receive the single Axis scout: south (180 deg), angels 10, heading north (octant 0), Single.
        Assert.Equal(OnlineGciCalloutKind.BanditVector, alliesMsg.CalloutKind);
        Assert.Equal((byte)1, alliesMsg.ContactSize);
        Assert.Equal(GciRaidSize.Single, alliesMsg.RaidSize);
        Assert.Equal((ushort)180, alliesMsg.BearingDeg);
        Assert.Equal((byte)10, alliesMsg.AltitudeAngels);
        Assert.Equal((byte)0, alliesMsg.HeadingOctant);

        // Wire round-trip via OnlineNetProtocol (TypeGciVector = 51) encodes (byte)CalloutKind in RadioMessageId!
        OnlineGciVectorPacket pkt = axisMsg.ToPacket();
        Assert.Equal((uint)OnlineGciCalloutKind.BomberRaid, pkt.RadioMessageId);
        byte[] wire = OnlineNetProtocol.EncodeGciVector(pkt);
        Assert.True(OnlineNetProtocol.TryDecodeGciVector(wire, out OnlineGciVectorPacket? decoded));
        Assert.Equal(pkt, decoded);

        // Rate limiting: 15 s later -> 0 broadcasts; after 30 s total -> next broadcast fires!
        Assert.Equal(0, gci.Step(15.0, radars, contacts, broadcasts));
        Assert.Equal(2, gci.Step(16.0, radars, contacts, broadcasts));
    }

    [Fact]
    public void OnlineGciDirector_SeadRadarDestruction_CreatesImmediateBlindZoneAndEmitsRadarLost()
    {
        OperationDefinition op = ParseOp();
        var gci = new OnlineGciDirector(op, minBroadcastIntervalSeconds: 30.0, maxBroadcastIntervalSeconds: 30.0);

        AaaRadarSiteState[] radars =
        {
            new AaaRadarSiteState(1004, "axis", 49.18, -0.45, 80.0, 50.0, Alive: true, "caen-sector"),
            new AaaRadarSiteState(1005, "axis", 49.65, -1.62, 80.0, 50.0, Alive: true, "cotentin-cherbourg"),
        };

        // Allied contact ONLY inside radar 1004's coverage cone (~15 km from Caen, >90 km from Cherbourg).
        GciAircraftContact[] contacts =
        {
            new GciAircraftContact(50, "allies", 49.25, -0.35, 3048.0, 3000.0, 180.0, 130.0, IsBomber: false),
        };

        var outBuf = new OnlineGciBroadcast[8];
        int firstEmit = gci.Step(0.1, radars, contacts, outBuf);
        Assert.Equal(1, firstEmit);
        Assert.Equal(OnlineGciCalloutKind.BanditVector, outBuf[0].CalloutKind);
        Assert.Equal(1, gci.GetLastDetectedRaidCount("axis"));

        // SEAD destroys radar 1004 (Alive: true -> false) while radar 1005 remains alive far away.
        radars[0] = radars[0] with { Alive = false };
        int seadEmit = gci.Step(1.0, radars, contacts, outBuf);

        // Immediately emits RadarLost to defending coalition ("axis") ONLY, bypassing 30 s cooldown!
        Assert.Equal(1, seadEmit);
        Assert.Equal("axis", outBuf[0].RecipientCoalition);
        Assert.Equal(OnlineGciCalloutKind.RadarLost, outBuf[0].CalloutKind);
        Assert.Equal(1004, outBuf[0].RadarSiteId);
        Assert.Equal("caen-sector", outBuf[0].SectorId);
        Assert.False(gci.IsRadarKnownAlive(1004));
        Assert.True(gci.IsRadarKnownAlive(1005));

        // Immediate blind zone: enemy aircraft inside radar 1004's cone drops completely off GCI!
        Assert.Equal(0, gci.GetLastDetectedRaidCount("axis"));
        Assert.Equal(0, gci.Step(35.0, radars, contacts, outBuf));

        // Surviving radar 1005 in Cherbourg still detects contacts in ITS cone!
        GciAircraftContact[] cherbourgContact =
        {
            new GciAircraftContact(51, "allies", 49.72, -1.62, 3048.0, 3000.0, 180.0, 130.0, IsBomber: false),
        };
        int survivingEmit = gci.Step(1.0, radars, cherbourgContact, outBuf);
        Assert.Equal(1, survivingEmit);
        Assert.Equal(OnlineGciCalloutKind.BanditVector, outBuf[0].CalloutKind);
        Assert.Equal(1005, outBuf[0].RadarSiteId);
    }

    [Fact]
    public void OnlineGciDirector_SteadyStateStep_AllocatesZeroBytes()
    {
        OperationDefinition op = ParseOp();
        var gci = new OnlineGciDirector(op, minBroadcastIntervalSeconds: 25.0, maxBroadcastIntervalSeconds: 40.0);

        AaaRadarSiteState[] radars =
        {
            new AaaRadarSiteState(1003, "axis", 49.00, 0.00, 120.0, 120.0, Alive: true, "caen-sector"),
            new AaaRadarSiteState(1001, "allies", 50.80, -0.50, 150.0, 160.0, Alive: true, "southern-england"),
        };
        GciAircraftContact[] contacts =
        {
            new GciAircraftContact(1, "allies", 49.20, 0.25, 3500.0, 3450.0, 140.0, 130.0, IsBomber: false),
            new GciAircraftContact(2, "allies", 49.21, 0.26, 3500.0, 3450.0, 140.0, 130.0, IsBomber: true),
            new GciAircraftContact(3, "axis", 50.20, -0.40, 3200.0, 3150.0, 330.0, 135.0, IsBomber: false),
        };
        OnlineGciBroadcast[] outBuf = new OnlineGciBroadcast[8];

        for (int i = 0; i < 60; i++)
            gci.Step(1.0 / 30.0, radars, contacts, outBuf);

        long allocated = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 300; i++)
                gci.Step(1.0 / 30.0, radars, contacts, outBuf);
        });
        Assert.Equal(0L, allocated);
    }

    [Fact]
    public void OnlineGciCalloutKind_ValuesAndEnglishFallbacks_AreStableAndNonEmpty()
    {
        Assert.Equal((byte)0, (byte)OnlineGciCalloutKind.None);
        Assert.Equal((byte)1, (byte)OnlineGciCalloutKind.BanditVector);
        Assert.Equal((byte)2, (byte)OnlineGciCalloutKind.BomberRaid);
        Assert.Equal((byte)3, (byte)OnlineGciCalloutKind.RadarLost);
        Assert.Equal((byte)4, (byte)OnlineGciCalloutKind.TaskAssigned);

        OnlineGciBroadcast bandit = new("allies", OnlineGciCalloutKind.BanditVector, 270, 40, 15, 6, 3, GciRaidSize.Flight, "caen-sector", 1001);
        OnlineGciBroadcast bomber = new("axis", OnlineGciCalloutKind.BomberRaid, 90, 60, 18, 2, 6, GciRaidSize.LargeFormation, "caen-sector", 1003);
        OnlineGciBroadcast lost = new("axis", OnlineGciCalloutKind.RadarLost, 0, 0, 0, 0, 0, GciRaidSize.Unknown, "caen-sector", 1004);
        OnlineGciBroadcast task = OnlineGciDirector.CreateTaskAssignedBroadcast("allies", "normandy-beachhead");

        Assert.Contains("270", OnlineGciDirector.FormatEnglishFallback(in bandit));
        Assert.Contains("bomber", OnlineGciDirector.FormatEnglishFallback(in bomber), StringComparison.OrdinalIgnoreCase);
        Assert.Contains("caen-sector", OnlineGciDirector.FormatEnglishFallback(in lost));
        Assert.Contains("normandy-beachhead", OnlineGciDirector.FormatEnglishFallback(in task));
        Assert.Equal((uint)4u, task.ToPacket().RadioMessageId);
    }

    [Fact]
    public void OnlineGciDirector_ExtractsLiveEwrStatesFromAaaBatteryModel_AndDetectsUnitKill()
    {
        OperationDefinition op = ParseOp();
        var freyaSpec = new AaaEquipmentSpec
        {
            Id = "freya", DisplayName = "FuMG 80 Freya", Category = AaaEquipmentCategory.EarlyWarningRadar,
            Faction = AaaFaction.Axis, MaxHp = 180.0, DetectRangeM = 120_000.0,
        };
        var siteSpec = new AaaSiteSpec
        {
            Id = 1003, Slug = "calais-freya", Name = "Calais Freya", Theatre = "europe-1944",
            Faction = AaaFaction.Axis, Latitude = 49.18, Longitude = -0.45, SectorId = "caen-sector",
            Units = new[] { new AaaSiteUnitPlacement { EquipmentId = "freya" } },
        };
        var catalog = new AaaCatalog(new[] { freyaSpec }, new[] { siteSpec });
        var battery = new AaaBatteryModel(new[] { siteSpec }, new[] { Vec3.Zero }, catalog);
        var gci = new OnlineGciDirector(op, 30.0, 30.0);

        var radars = new AaaRadarSiteState[4];
        var sites = new[] { siteSpec };
        double[] elevs = { 100.0 };
        var contacts = new[]
        {
            new GciAircraftContact(1, "allies", 49.40, -0.45, 3048.0, 3000.0, 180.0, 130.0, IsBomber: false),
        };
        var outBuf = new OnlineGciBroadcast[4];

        int rCount = OnlineGciDirector.ExtractRadarStatesFromBattery(catalog, battery, sites, elevs, op, radars);
        Assert.Equal(1, rCount);
        Assert.True(radars[0].Alive);
        Assert.Equal(120.0, radars[0].MaxRangeKm);
        Assert.Equal("axis", radars[0].Coalition);
        Assert.Equal(1, gci.Step(0.1, radars.AsSpan(0, rCount), contacts, outBuf));
        Assert.Equal(OnlineGciCalloutKind.BanditVector, outBuf[0].CalloutKind);

        // Destroy the Freya unit inside AaaBatteryModel -> extracted radar turns Dead -> RadarLost + blind zone!
        Assert.True(battery.ApplyUnitDamage(1003, 0, rawDamage: 500.0, caliberMm: 100.0, penetrationMmRha: 40.0, isDirectHit: true, out AaaUnitState newState));
        Assert.Equal(AaaUnitState.Destroyed, newState);

        rCount = OnlineGciDirector.ExtractRadarStatesFromBattery(catalog, battery, sites, elevs, op, radars);
        Assert.Equal(1, rCount);
        Assert.False(radars[0].Alive);
        Assert.Equal(1, gci.Step(1.0, radars.AsSpan(0, rCount), contacts, outBuf));
        Assert.Equal(OnlineGciCalloutKind.RadarLost, outBuf[0].CalloutKind);
        Assert.Equal(0, gci.GetLastDetectedRaidCount("axis"));

        // Unloaded battery site (absent from AaaBatteryModel) MUST fail closed with Alive == false!
        var unloadedSite = new AaaSiteSpec
        {
            Id = 1099, Slug = "unloaded-freya", Name = "Unloaded Freya", Theatre = "europe-1944",
            Faction = AaaFaction.Axis, Latitude = 49.40, Longitude = -0.45, SectorId = "caen-sector",
            Units = new[] { new AaaSiteUnitPlacement { EquipmentId = "freya" } },
        };
        int unloadedCount = OnlineGciDirector.ExtractRadarStatesFromBattery(
            catalog, battery, new[] { unloadedSite }, elevs, op, radars);
        Assert.Equal(1, unloadedCount);
        Assert.False(radars[0].Alive);
        Assert.Equal(0, gci.Step(35.0, radars.AsSpan(0, unloadedCount), contacts, outBuf));
        Assert.Equal(0, gci.GetLastDetectedRaidCount("axis"));
    }

    [Fact]
    public void OnlineTaskGenerator_PartialDrainRetainsRemainingEvents_AndConvoySpawnTargetsDestination()
    {
        OperationDefinition op = ParseOp();
        var gen = new OnlineTaskGenerator(op, seedOverride: 9090UL);

        int initialPending = gen.PendingSpawnRequestCount;
        Assert.True(initialPending >= 5, $"Expected >= 5 initial spawn requests, got {initialPending}");

        // Drain in small 2-item chunks and verify zero events are dropped.
        var collected = new System.Collections.Generic.List<OnlineTaskSpawnRequest>();
        var chunk = new OnlineTaskSpawnRequest[2];
        while (gen.PendingSpawnRequestCount > 0)
        {
            int expectedBefore = gen.PendingSpawnRequestCount;
            int got = gen.DrainSpawnRequests(chunk);
            Assert.Equal(System.Math.Min(2, expectedBefore), got);
            Assert.Equal(expectedBefore - got, gen.PendingSpawnRequestCount);
            for (int i = 0; i < got; i++) collected.Add(chunk[i]);
        }

        Assert.Equal(initialPending, collected.Count);

        // Verify LogisticsConvoy spawn request preserves actual enemy target destination (distinct from origin & midpoint!).
        OnlineTaskSpawnRequest convoyReq = Assert.Single(
            collected, r => r.SpawnKind == OnlineTaskSpawnKind.LogisticsConvoy && r.TargetCoalitionId == "allies");
        Assert.True(gen.TryGetTaskMetadata(convoyReq.TaskId, out OnlineTaskMetadata convoyMeta));
        Assert.NotEmpty(convoyReq.TargetId);

        OperationStaticTargetDef destTarget = Assert.Single(op.StaticTargets, t => t.Id == convoyReq.TargetId);
        Assert.Equal(destTarget.Lat, convoyReq.TargetLat, precision: 6);
        Assert.Equal(destTarget.Lon, convoyReq.TargetLon, precision: 6);

        double routeDistM = SpawnSlotManager.HorizontalDistanceMeters(
            convoyReq.OriginLat, convoyReq.OriginLon, convoyReq.TargetLat, convoyReq.TargetLon);
        Assert.True(routeDistM > 500.0, $"Expected convoy origin != destination, got {routeDistM:F1} m");
        Assert.Equal(0.5 * (convoyReq.OriginLat + convoyReq.TargetLat), convoyMeta.CoarseLat, precision: 6);
        Assert.Equal(0.5 * (convoyReq.OriginLon + convoyReq.TargetLon), convoyMeta.CoarseLon, precision: 6);
    }
}
