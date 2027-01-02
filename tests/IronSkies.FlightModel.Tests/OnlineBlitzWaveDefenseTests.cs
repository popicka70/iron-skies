using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.Online;
using IronSkies.FlightModel.Traffic;
using Xunit;

namespace IronSkies.FlightModel.Tests;

public sealed class OnlineBlitzWaveDefenseTests
{
    private static string OperationsDir()
    {
        string? dir = AppContext.BaseDirectory;
        while (!string.IsNullOrEmpty(dir))
        {
            string candidate = Path.Combine(dir, "game", "assets", "online_operations");
            if (Directory.Exists(candidate)) return candidate;
            dir = Path.GetDirectoryName(dir);
        }

        throw new DirectoryNotFoundException("Could not locate game/assets/online_operations.");
    }

    private static OperationDefinition LoadOp(string slug) =>
        OperationDefinition.Parse(File.ReadAllText(Path.Combine(OperationsDir(), $"{slug}.json")));

    [Fact]
    public void AllSevenShippedBlitzOperations_SatisfyDurationProximityAltitudeWeatherAndAssignedAircraftInvariants()
    {
        (string Slug, string Theatre, string Defender, string AssignedAc)[] expected =
        {
            ("blitz-munda-lagoon-1943", "solomons-1942", "axis", "a6m2"),
            ("blitz-guadalcanal-henderson-1942", "solomons-1942", "allies", "p38j"),
            ("blitz-vila-kolombangara-1943", "solomons-1942", "axis", "a6m2"),
            ("blitz-normandy-beachhead-1944", "europe-1944", "allies", "spitfire-mk9"),
            ("blitz-kursk-prokhorovka-1943", "europe-1944", "allies", "la5fn"),
            ("blitz-dover-convoy-1940", "europe-1944", "allies", "hurricane-mk2b"),
            ("blitz-ruhr-jabo-defense-1944", "europe-1944", "axis", "fw190-a8"),
        };

        foreach (var (slug, theatre, defender, assignedAc) in expected)
        {
            OperationDefinition op = LoadOp(slug);
            Assert.Equal(theatre, op.Theatre);
            Assert.Equal(OnlineMissionProfile.BlitzWaveDefense, op.MissionProfile);
            Assert.Equal(OnlineMissionPace.Blitz, op.EffectiveMissionPace);
            Assert.Equal(OnlinePlayMode.Coop, op.DefaultPlayMode);
            Assert.Equal(defender, op.ResolveEffectiveCoopCoalition());
            Assert.InRange(op.DurationSeconds, 300.0, 360.0);
            Assert.InRange(op.DebriefSeconds, 5.0, 20.0);

            OperationAiTuning tuning = op.EffectiveAiTuning;
            Assert.Equal(OnlineAaaIntensity.Light, tuning.AaaIntensity);
            Assert.True(tuning.AutoRespawn);
            Assert.InRange(tuning.AutoRespawnDelaySeconds, 2.0, 8.0);
            Assert.True(tuning.MissionAssignedAircraft);
            Assert.True(tuning.AutoDeployOnJoin);
            Assert.Equal(SpawnKind.AirSpawnGate, tuning.PreferredDefaultSpawn);

            Assert.True(op.TryComputeMinSpawnToTargetSeconds(defender, out double minSec), $"{slug}: no spawn-to-target");
            Assert.True(minSec <= 40.0, $"{slug}: min spawn-to-target {minSec:F1}s > 40s");

            Assert.True(
                op.TryResolveAssignedSortie(defender, out string afId, out string acId, out string loadout, out SpawnKind spawnKind),
                $"{slug}: TryResolveAssignedSortie failed");
            Assert.False(string.IsNullOrWhiteSpace(afId));
            Assert.Equal(assignedAc, acId);
            Assert.Equal(string.Empty, loadout);
            Assert.Equal(SpawnKind.AirSpawnGate, spawnKind);
        }
    }

    [Fact]
    public void OnlineMissionDirector_BlitzTimeExpiry_AwardsVictoryToDefenders_AndTicketDrainAwardsAttacker()
    {
        OperationDefinition munda = LoadOp("blitz-munda-lagoon-1943");
        var dirHold = new OnlineMissionDirector(munda);
        Assert.True(dirHold.IsBlitzWaveDefense);
        Assert.Equal("axis", munda.Coalitions[dirHold.ResolveBlitzDefenderCoalitionIndex()].Id);
        Assert.True(dirHold.TryResolveMissionAssignedSortie(
            peerId: 101L, preferredCoalitionId: "axis",
            out string colId, out string afId, out string acId, out string lo, out SpawnKind kind));
        Assert.Equal("axis", colId);
        Assert.Equal("airfield-munda-point", afId);
        Assert.Equal("a6m2", acId);
        Assert.Equal(string.Empty, lo);
        Assert.Equal(SpawnKind.AirSpawnGate, kind);

        // Even if defender took moderate ticket damage (still > 0), surviving to 300 s wins the Blitz defense!
        int defenderIdx = dirHold.ResolveBlitzDefenderCoalitionIndex();
        dirHold.DrainCoalitionTickets(defenderIdx, 180.0);
        dirHold.Tick(301.0);
        Assert.True(dirHold.InDebrief);
        Assert.Equal(VictoryReason.TimeExpired, dirHold.VictoryReason);
        Assert.Equal("axis", dirHold.WinnerCoalitionId);

        // After debriefSeconds (10 s), rotation becomes pending automatically.
        dirHold.Tick(10.5);
        Assert.True(dirHold.RotationPending);

        // Conversely, if AI attackers wipe out all friendly ground forces (defender tickets == 0), attackers win!
        var dirFail = new OnlineMissionDirector(munda);
        dirFail.DrainCoalitionTickets(defenderIdx, 600.0);
        dirFail.Tick(0.5);
        Assert.True(dirFail.InDebrief);
        Assert.Equal(VictoryReason.TicketsDepleted, dirFail.VictoryReason);
        Assert.Equal("allies", dirFail.WinnerCoalitionId);
    }

    [Fact]
    public void OnlineTaskGenerator_BlitzEmitsAlternatingGroundAttackAndBomberWaves_WithFastTurnoverAndZeroAlloc()
    {
        OperationDefinition munda = LoadOp("blitz-munda-lagoon-1943");
        var dir = new OnlineMissionDirector(munda);
        var gen = new OnlineTaskGenerator(
            munda,
            playModeOverride: dir.PlayMode,
            coopPlayerCoalitionIndex: dir.CoopPlayerCoalitionIndex);

        var initialSpawns = new OnlineTaskSpawnRequest[8];
        int n = gen.DrainSpawnRequests(initialSpawns);
        Assert.Equal(2, n);
        bool sawGroundAttack = false, sawBomber = false;
        for (int i = 0; i < n; i++)
        {
            Assert.Equal("allies", initialSpawns[i].CoalitionId);
            Assert.Equal("axis", initialSpawns[i].TargetCoalitionId);
            if (initialSpawns[i].SpawnKind == OnlineTaskSpawnKind.GroundAttackRaid) sawGroundAttack = true;
            if (initialSpawns[i].SpawnKind == OnlineTaskSpawnKind.BomberRaid) sawBomber = true;
        }
        Assert.True(sawGroundAttack, "Blitz wave 1 should spawn GroundAttackRaid");
        Assert.True(sawBomber, "Blitz wave 2 should spawn BomberRaid");

        OnlineObjectivePacket defObj = gen.BuildCoalitionObjectivePacket(dir, "axis");
        Assert.Equal(2, defObj.DynamicTasks.Count);
        Assert.All(defObj.DynamicTasks, t => Assert.Equal("online.task.blitz_wave_defense", t.TitleKey));

        // Destroying wave 1 turns over and queues a replacement wave within <= 5 s (BlitzRetainFinishedSeconds = 4 s)!
        Assert.True(gen.ReportBomberRaidProgress(initialSpawns[0].TaskId, totalBombers: 5, survivingBombers: 0, routeProgress01: 0.4, bombsDelivered: false));
        gen.Tick(5.0);
        var refill = new OnlineTaskSpawnRequest[4];
        int refilled = gen.DrainSpawnRequests(refill);
        Assert.True(refilled >= 1, "Destroyed Blitz wave did not trigger rapid replacement wave");

        // Steady-state tick must stay zero-allocation.
        long alloc = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int k = 0; k < 20; k++)
                gen.Tick(0.1);
        });
        Assert.Equal(0L, alloc);
    }

    [Fact]
    public void OnlineAiScaler_BlitzPlansLowToMidAltitudeMixedGroundAttackAndBomberWaves_WithCloseIngressAndZeroAlloc()
    {
        (string Slug, string Attacker, string ExpectedGroundAc, string ExpectedBomberAc)[] cases =
        {
            ("blitz-munda-lagoon-1943", "allies", "a20g", "b25j"),
            ("blitz-vila-kolombangara-1943", "allies", "a20g", "b26b"),
            ("blitz-normandy-beachhead-1944", "axis", "ju87d", "ju88-a4"),
            ("blitz-kursk-prokhorovka-1943", "axis", "ju87d", "he111-h16"),
            ("blitz-ruhr-jabo-defense-1944", "allies", "typhoon-1b", "b26b"),
            ("blitz-guadalcanal-henderson-1942", "axis", "d3a1", "g4m1"),
        };

        Span<OnlineAiWaypoint> wps = stackalloc OnlineAiWaypoint[OnlineAiScaler.MaxWaypointsPerPlan];
        foreach (var (slug, attacker, expGa, expBmb) in cases)
        {
            OperationDefinition op = LoadOp(slug);
            var scaler = new OnlineAiScaler(op);
            scaler.Tick(1.0, humanPlayers: 2, serverTickMs: 4.0, op.DefaultPlayMode, op.MissionProfile, op.EffectiveAiTuning);
            OperationStaticTargetDef tgt = op.StaticTargets[0];

            Assert.True(scaler.TryBuildFlightPlanInto(
                OnlineAiRole.GroundAttack, attacker, tgt.Lat, tgt.Lon, requestedFlightSize: 4, taskId: 101u,
                wps, out OnlineAiFlightPlanHeader gaHdr, out int gaWpCount), $"{slug}: GA plan failed");
            Assert.Equal(expGa, gaHdr.AircraftId);
            Assert.False(string.IsNullOrWhiteSpace(gaHdr.LoadoutName), $"{slug}: GA missing ordnance");
            Assert.InRange(gaHdr.SpawnAltitudeM, 650.0, 1400.0);
            Assert.True(gaWpCount >= 2);
            double gaDistM = SpawnSlotManager.HorizontalDistanceMeters(gaHdr.SpawnLat, gaHdr.SpawnLon, tgt.Lat, tgt.Lon);
            Assert.True(gaDistM <= 10_500.0, $"{slug}: GA ingress {gaDistM:F0} m > 10.5 km");

            Assert.True(scaler.TryBuildFlightPlanInto(
                OnlineAiRole.BomberRaid, attacker, tgt.Lat, tgt.Lon, requestedFlightSize: 4, taskId: 102u,
                wps, out OnlineAiFlightPlanHeader bmbHdr, out int bmbWpCount), $"{slug}: Bomber plan failed");
            Assert.Equal(expBmb, bmbHdr.AircraftId);
            Assert.False(string.IsNullOrWhiteSpace(bmbHdr.LoadoutName), $"{slug}: Bomber missing ordnance");
            Assert.InRange(bmbHdr.SpawnAltitudeM, 1100.0, 2100.0);
            Assert.True(bmbWpCount >= 2);
            double bmbDistM = SpawnSlotManager.HorizontalDistanceMeters(bmbHdr.SpawnLat, bmbHdr.SpawnLon, tgt.Lat, tgt.Lon);
            Assert.True(bmbDistM <= 12_000.0, $"{slug}: Bomber ingress {bmbDistM:F0} m > 12 km");
        }

        OperationDefinition munda = LoadOp("blitz-munda-lagoon-1943");
        var zeroScaler = new OnlineAiScaler(munda);
        long alloc = AllocationProbe.MinAllocatedBytes(() =>
        {
            Span<OnlineAiWaypoint> wp = stackalloc OnlineAiWaypoint[OnlineAiScaler.MaxWaypointsPerPlan];
            for (int i = 0; i < 10; i++)
            {
                zeroScaler.Tick(0.1, 2, 4.0, munda.DefaultPlayMode, munda.MissionProfile, munda.EffectiveAiTuning);
                zeroScaler.TryBuildFlightPlanInto(
                    OnlineAiRole.GroundAttack, "allies", -8.326, 157.268, 4, 1u, wp, out _, out _);
            }
        });
        Assert.Equal(0L, alloc);
    }

    [Fact]
    public void OnlineBriefingCodecV3_RoundTripsBlitzAndTheatreFields_WhileKeepingLegacyEuropePacketsCompact()
    {
        OperationDefinition munda = LoadOp("blitz-munda-lagoon-1943");
        OnlineBriefingPacket mundaPkt = new OnlineMissionDirector(munda).BuildBriefingPacket();
        Assert.Equal("solomons-1942", mundaPkt.EffectiveTheatreId);
        Assert.True(mundaPkt.AutoRespawn);
        Assert.True(mundaPkt.MissionAssignedAircraft);
        Assert.True(mundaPkt.AutoDeployOnJoin);
        Assert.Equal("a6m2", mundaPkt.AssignedAircraftId);
        Assert.Equal(OnlineAaaIntensity.Light, mundaPkt.AaaIntensity);

        byte[] wire = OnlineNetProtocol.EncodeBriefing(mundaPkt);
        Assert.True(OnlineNetProtocol.TryDecodeBriefing(wire, out OnlineBriefingPacket? dec));
        Assert.NotNull(dec);
        Assert.Equal("solomons-1942", dec!.EffectiveTheatreId);
        Assert.Equal(OnlineMissionProfile.BlitzWaveDefense, dec.MissionProfile);
        Assert.Equal(OnlineMissionPace.Blitz, dec.EffectiveMissionPace);
        Assert.True(dec.AutoRespawn);
        Assert.InRange(dec.AutoRespawnDelaySeconds, 4.0, 5.0);
        Assert.True(dec.MissionAssignedAircraft);
        Assert.True(dec.AutoDeployOnJoin);
        Assert.Equal("a6m2", dec.AssignedAircraftId);
        Assert.Equal(OnlineAaaIntensity.Light, dec.AaaIntensity);

        // Legacy Europe op with default fields MUST NOT emit v3 trailer (keeps backward compatibility).
        OperationDefinition normandy = LoadOp("normandy-breakout-1944");
        OnlineBriefingPacket normPkt = new OnlineMissionDirector(normandy).BuildBriefingPacket();
        byte[] normWire = OnlineNetProtocol.EncodeBriefing(normPkt);
        Assert.True(OnlineNetProtocol.TryDecodeBriefing(normWire, out OnlineBriefingPacket? normDec));
        Assert.Equal("europe-1944", normDec!.EffectiveTheatreId);
        Assert.False(normDec.AutoRespawn);
        Assert.False(normDec.MissionAssignedAircraft);
        Assert.Equal(OnlineAaaIntensity.Moderate, normDec.AaaIntensity);
    }

    [Fact]
    public void GlobeNetProtocol_TryReadServerMode_DistinguishesSolomonsEuropeAndFlat()
    {
        Assert.True(GlobeNetProtocol.TryReadServerMode(GlobeNetProtocol.GlobeSolomonsMode, out bool gSol, out string tSol));
        Assert.True(gSol);
        Assert.Equal("solomons-1942", tSol);

        Assert.True(GlobeNetProtocol.TryReadServerMode(GlobeNetProtocol.WrongVersion, out bool gEur, out string tEur));
        Assert.True(gEur);
        Assert.Equal("europe-1944", tEur);

        Assert.True(GlobeNetProtocol.TryReadServerMode(GlobeNetProtocol.RequiresFlat, out bool gFlat, out string tFlat));
        Assert.False(gFlat);
        Assert.Equal(string.Empty, tFlat);
    }

    [Fact]
    public void TrafficWorld_SolomonsCrsRoundTripAndBlitzDefendedGroundColumnSeeding()
    {
        OperationDefinition munda = LoadOp("blitz-munda-lagoon-1943");
        var world = new TrafficWorld(
            maxActors: 512,
            originEasting: 500_000.0,
            originNorthing: 9_000_000.0,
            crs: "EPSG:32757");

        world.LatLonToLocalEnu(-8.328, 157.263, out double e, out double n);
        world.LocalEnuToLatLon(e, n, out double lat, out double lon);
        double errM = SpawnSlotManager.HorizontalDistanceMeters(-8.328, 157.263, lat, lon);
        Assert.True(errM < 1.0, $"Solomons CRS round-trip error {errM:F3} m");

        int total = world.SeedOperationAo(munda, airfields: null, TrafficDensityPreset.Low, seed: 4242UL);
        Assert.True(total > 24);

        // Verify visible friendly ground vehicles are staged right around every defended Munda target (< 500 m).
        foreach (OperationStaticTargetDef st in munda.StaticTargets.Where(t => t.Coalition == "axis"))
        {
            world.LatLonToLocalEnu(st.Lat, st.Lon, out double te, out double tn);
            int nearbyFriendly = 0;
            for (int i = 0; i < world.ActorCount; i++)
            {
                ref readonly TrafficActorRecord a = ref world.GetActor(i);
                if (a.Domain != TrafficDomain.Road || a.Faction != TrafficFaction.Axis) continue;
                double dE = a.EastMeters - te, dN = a.NorthMeters - tn;
                if (dE * dE + dN * dN <= 500.0 * 500.0) nearbyFriendly++;
            }
            Assert.True(nearbyFriendly >= 6, $"Expected >= 6 defended friendly ground units near '{st.Id}', found {nearbyFriendly}");
        }
    }

    [Fact]
    public void SolomonsCoastlinesData_CoversTheatreAndLeavesEuropeCoastlinesUntouched()
    {
        Assert.True(SolomonsCoastlinesData.Polygons.Length >= 10);
        int verts = 0;
        foreach (WeatherMapPolyline poly in SolomonsCoastlinesData.Polygons)
        {
            Assert.True(poly.LatLonPairs.Length >= 8 && (poly.LatLonPairs.Length % 2) == 0);
            for (int i = 0; i < poly.LatLonPairs.Length; i += 2)
            {
                Assert.InRange(poly.LatLonPairs[i], -12.0, -4.0);
                Assert.InRange(poly.LatLonPairs[i + 1], 153.0, 163.0);
                verts++;
            }
        }
        Assert.True(verts >= 80);
        Assert.Equal(454, EuropeanCoastlinesData.TotalVertexCount);
    }
}
