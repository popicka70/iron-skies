using System;
using System.Collections.Generic;
using System.IO;
using System.Text.Json;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.Online;
using Xunit;

namespace IronSkies.FlightModel.Tests;

public sealed class OnlineMissionVarietyAndCoopTests
{
    private static string RepoRoot() =>
        Path.GetFullPath(Path.Combine(AppContext.BaseDirectory, "..", "..", "..", "..", ".."));

    private static string OperationsDir() =>
        Path.Combine(RepoRoot(), "game", "assets", "online_operations");

    private static OperationDefinition LoadShippedOp(string slug) =>
        OperationDefinition.Parse(File.ReadAllText(Path.Combine(OperationsDir(), $"{slug}.json")));

    [Fact]
    public void Helpers_ParseAndFormatPlayModesProfilesAndSpawnKinds()
    {
        Assert.True(OnlineMissionModeHelpers.TryParsePlayMode("pvp", out OnlinePlayMode pvp));
        Assert.Equal(OnlinePlayMode.Competitive, pvp);
        Assert.Equal("pvp", OnlineMissionModeHelpers.FormatPlayMode(pvp));

        Assert.True(OnlineMissionModeHelpers.TryParsePlayMode("Co-Op", out OnlinePlayMode coop));
        Assert.Equal(OnlinePlayMode.Coop, coop);
        Assert.Equal("coop", OnlineMissionModeHelpers.FormatPlayMode(coop));
        Assert.False(OnlineMissionModeHelpers.TryParsePlayMode("arcade", out _));

        Assert.True(OnlineMissionModeHelpers.TryParseMissionProfile("fast_air_combat", out OnlineMissionProfile fast));
        Assert.Equal(OnlineMissionProfile.FastAirCombat, fast);
        Assert.Equal("fast_air_combat", OnlineMissionModeHelpers.FormatMissionProfile(fast));

        Assert.True(OnlineMissionModeHelpers.TryParseMissionProfile("long_range_bomber", out OnlineMissionProfile bomber));
        Assert.Equal(OnlineMissionProfile.LongRangeBomber, bomber);
        Assert.Equal("long_range_bomber", OnlineMissionModeHelpers.FormatMissionProfile(bomber));

        Assert.True(OnlineMissionModeHelpers.TryParseMissionProfile("bomber_swarm_defense", out OnlineMissionProfile swarm));
        Assert.Equal(OnlineMissionProfile.BomberSwarmDefense, swarm);
        Assert.Equal("bomber_swarm_defense", OnlineMissionModeHelpers.FormatMissionProfile(swarm));
        Assert.False(OnlineMissionModeHelpers.TryParseMissionProfile("unknown", out _));

        Assert.True(OnlineMissionModeHelpers.TryParseSpawnKind("air_gate", out SpawnKind gate));
        Assert.Equal(SpawnKind.AirSpawnGate, gate);
        Assert.Equal("air_gate", OnlineMissionModeHelpers.FormatSpawnKind(gate));
    }

    [Fact]
    public void ResolveSafeAirborneSpeedMs_ClampsHeavyBombersFightersJetsAndBiplanesIntoSafeIsaEnvelope()
    {
        string acDir = Path.Combine(RepoRoot(), "game", "assets", "aircraft");
        foreach ((string id, double altM, double requestedMs) in new[]
        {
            ("b17g", 6500.0, 105.0),
            ("b17g", 6500.0, 240.0), // overly fast gate request must clamp safely below V_NE
            ("spitfire-mk9", 3200.0, 140.0),
            ("me262-a1a", 7200.0, 158.0),
            ("po2", 1800.0, 160.0),  // slow biplane must clamp safely below structural limit
        })
        {
            string dirPath = Path.Combine(acDir, id);
            Assert.True(Directory.Exists(dirPath), $"Missing {dirPath}");
            AircraftDefinition def = AircraftLoader.LoadFromDirectory(dirPath);

            double safeTas = OnlineMissionModeHelpers.ResolveSafeAirborneSpeedMs(def, requestedMs, altM);
            AtmosphereSample atmo = Isa.Sample(altM);
            double sqrtRhoRatio = System.Math.Sqrt(Isa.SeaLevelDensityKgM3 / atmo.DensityKgM3);
            double ias = safeTas / sqrtRhoRatio;

            Assert.True(double.IsFinite(safeTas) && safeTas >= 55.0, $"{id}: safeTas={safeTas}");
            Assert.True(ias >= def.Takeoff.RotateSpeedMs * 1.35, $"{id}: ias={ias:F1} below safe stall margin");
            if (def.VneIasMs > 40.0)
            {
                Assert.True(ias <= def.VneIasMs * 0.80 + 1e-6 || safeTas <= 70.0, $"{id}: ias={ias:F1} near Vne={def.VneIasMs:F1}");
            }
        }
    }

    [Fact]
    public void OperationDefinition_ParsesNewFields_AndRejectsInvalidMissionProfileOrCoopSide()
    {
        OperationDefinition legacy = LoadShippedOp("normandy-breakout-1944");
        Assert.Equal(OnlineMissionProfile.TheatreOps, legacy.MissionProfile);
        Assert.Equal(OnlinePlayMode.Competitive, legacy.DefaultPlayMode);
        Assert.Equal(SpawnKind.RunwayThreshold, legacy.EffectiveAiTuning.PreferredDefaultSpawn);

        OperationDefinition swarm = LoadShippedOp("blitz-london-swarm-defense-1940");
        Assert.Equal(OnlineMissionProfile.BomberSwarmDefense, swarm.MissionProfile);
        Assert.Equal(OnlinePlayMode.Coop, swarm.DefaultPlayMode);
        Assert.Equal("allies", swarm.DefaultCoopCoalition);
        Assert.Equal(8, swarm.EffectiveAiTuning.BomberWaveSize);
        Assert.Equal(2, swarm.EffectiveAiTuning.MaxConcurrentBomberWaves);
        Assert.Equal("axis", swarm.EffectiveAiTuning.BomberAttackerCoalition);
        Assert.Equal(SpawnKind.AirSpawnGate, swarm.EffectiveAiTuning.PreferredDefaultSpawn);

        string baseJson = File.ReadAllText(Path.Combine(OperationsDir(), "channel-fighter-sweep-1944.json"));
        Assert.Throws<JsonException>(() => OperationDefinition.Parse(baseJson.Replace("fast_air_combat", "arcade_deathmatch")));
        Assert.Throws<JsonException>(() => OperationDefinition.Parse(baseJson.Replace("\"defaultPlayMode\": \"pvp\"", "\"defaultPlayMode\": \"ffa\"")));
        Assert.Throws<JsonException>(() => OperationDefinition.Parse(baseJson.Replace("\"defaultCoopCoalition\": \"allies\"", "\"defaultCoopCoalition\": \"neutral\"")));
        Assert.Throws<JsonException>(() => OperationDefinition.Parse(baseJson.Replace("\"airKillTicketDrain\": 20", "\"airKillTicketDrain\": 999")));
    }

    [Fact]
    public void CoalitionPlaneset_CoopModeBlocksAiCoalition_BypassesImbalance_AndSwitchesLive()
    {
        OperationDefinition op = LoadShippedOp("blitz-london-swarm-defense-1940");
        var planeset = new CoalitionPlaneset(op, maxImbalance: 2, sideSwitchCooldownSeconds: 900.0);
        Assert.Equal(OnlinePlayMode.Coop, planeset.PlayMode);
        Assert.Equal("allies", planeset.CoopPlayerCoalitionId);
        Assert.True(planeset.IsCoalitionAiOnly("axis"));
        Assert.False(planeset.IsCoalitionAiOnly("allies"));

        // AI-only side is rejected with CoalitionAiOnly.
        Assert.False(planeset.SelectCoalition(1, "id:1", "axis", out SortieRejectReason rej, out _));
        Assert.Equal(SortieRejectReason.CoalitionAiOnly, rej);

        // 6 human players all join the Co-op side without hitting MaxImbalance = 2!
        for (int p = 1; p <= 6; p++)
        {
            Assert.True(planeset.SelectCoalition(p, $"id:{p}", "allies", out SortieRejectReason ok, out _));
            Assert.Equal(SortieRejectReason.None, ok);
        }
        Assert.Equal(6, planeset.GetCoalitionPlayerCount("allies"));

        // Switching Co-op side to Axis evicts Allies peers and clears their side-switch cooldown.
        Assert.True(planeset.SetPlayMode(OnlinePlayMode.Coop, "axis"));
        Assert.Equal("axis", planeset.CoopPlayerCoalitionId);
        Assert.Equal(0, planeset.GetCoalitionPlayerCount("allies"));
        Assert.True(planeset.SelectCoalition(1, "id:1", "axis", out SortieRejectReason axisOk, out _));
        Assert.Equal(SortieRejectReason.None, axisOk);

        // Switching to Competitive (PvP) unlocks both sides and restores MaxImbalance enforcement.
        Assert.True(planeset.SetPlayMode(OnlinePlayMode.Competitive));
        Assert.Equal(OnlinePlayMode.Competitive, planeset.PlayMode);
        Assert.False(planeset.IsCoalitionAiOnly("allies"));
        Assert.False(planeset.IsCoalitionAiOnly("axis"));
        Assert.True(planeset.SelectCoalition(2, "id:2", "allies", out _, out _));
        Assert.True(planeset.SelectCoalition(3, "id:3", "allies", out _, out _));
        Assert.True(planeset.SelectCoalition(4, "id:4", "allies", out _, out _));
        // Now allies=3, axis=1 (diff=2). One more on allies would make diff=3 > MaxImbalance(2) -> rejected.
        Assert.False(planeset.SelectCoalition(5, "id:5", "allies", out SortieRejectReason imbRej, out _));
        Assert.Equal(SortieRejectReason.CoalitionImbalanced, imbRej);
    }

    [Fact]
    public void OnlineMissionDirector_LiveModeSwitch_AbortsAiSidePeers_AndAirKillDrainsTickets()
    {
        OperationDefinition fastOp = LoadShippedOp("channel-fighter-sweep-1944");
        var director = new OnlineMissionDirector(fastOp);
        Assert.Equal(OnlinePlayMode.Competitive, director.PlayMode);
        Assert.Equal(OnlineMissionProfile.FastAirCombat, director.MissionProfile);

        director.RegisterPeer(1, "Alpha", "id:1");
        director.RegisterPeer(2, "Bravo", "id:2");
        Assert.True(director.SelectCoalition(1, "allies", out _, out _));
        Assert.True(director.SelectCoalition(2, "axis", out _, out _));

        // Airborne gate spawn on fast_air_combat succeeds for both sides.
        Assert.True(director.RequestSortie(1, new OnlineSortieRequestPacket(
            SortieRequestAction.Spawn, "allies", "raf-manston", SpawnKind.AirSpawnGate, "spitfire-mk9", "", 0.7, 250.0),
            out OnlineSortieResultPacket res1, out _));
        Assert.Equal(SortieResultKind.SpawnAccepted, res1.ResultKind);
        Assert.True(director.RequestSortie(2, new OnlineSortieRequestPacket(
            SortieRequestAction.Spawn, "axis", "saint-omer-longuenesse", SpawnKind.AirSpawnGate, "bf109-g6", "", 0.7, 250.0),
            out OnlineSortieResultPacket res2, out _));
        Assert.Equal(SortieResultKind.SpawnAccepted, res2.ResultKind);

        // PvP air kill drains enemy tickets by AirKillTicketDrain (20).
        double axisBefore = director.GetCoalitionTickets("axis");
        director.RecordAirKill(1, 2);
        Assert.Equal(axisBefore - 20.0, director.GetCoalitionTickets("axis"), 3);

        // AI air kill also drains enemy tickets by 20; friendly-fire AI kill drains 0 tickets!
        director.RecordAiAirKill(1, victimCoalitionIndex: 1, syntheticVictimId: -65);
        Assert.Equal(axisBefore - 40.0, director.GetCoalitionTickets("axis"), 3);
        double alliesBefore = director.GetCoalitionTickets("allies");
        director.RecordAiAirKill(1, victimCoalitionIndex: 0, syntheticVictimId: -66);
        Assert.Equal(alliesBefore, director.GetCoalitionTickets("allies"), 3);

        // Live switch to Co-op (Allies vs AI) aborts Axis peer 2 and keeps Allies peer 1 flying.
        Assert.True(director.SetPlayMode(OnlinePlayMode.Coop, "allies"));
        Assert.Equal(OnlinePlayMode.Coop, director.PlayMode);
        Assert.Equal("allies", director.CoopPlayerCoalition);
        Assert.True(director.Scoreboard.IsPeerInFlight(1));
        Assert.False(director.Scoreboard.IsPeerInFlight(2));
        Assert.Equal(-1, director.Planeset.GetPeerCoalitionIndex(2));

        OnlineBriefingPacket pkt = director.BuildBriefingPacket();
        Assert.Equal(OnlinePlayMode.Coop, pkt.PlayMode);
        Assert.Equal(OnlineMissionProfile.FastAirCombat, pkt.MissionProfile);
        Assert.Equal("allies", pkt.CoopPlayerCoalition);
        Assert.Equal(SpawnKind.AirSpawnGate, pkt.PreferredDefaultSpawn);

        // Switching back from Co-op to Competitive clears stale side-switch locks so formerly Co-op-locked
        // pilots can immediately join the newly unlocked coalition without a 15-minute cooldown.
        director.UnregisterPeer(1);
        Assert.True(director.SetPlayMode(OnlinePlayMode.Competitive));
        director.RegisterPeer(3, "P1Rejoin", "oidc:p1");
        Assert.True(director.SelectCoalition(3, "axis", out SortieRejectReason rejoinReject, out _),
            $"Expected no cooldown after Coop->PvP switch, got {rejoinReject}");
    }

    [Fact]
    public void WireCodecs_BriefingTrailer_CoalitionAiOnly_AndSetPlayMode11_RoundTripAndPreserveLegacyBytes()
    {
        // Legacy TheatreOps + Competitive briefing must NOT append trailer (100% legacy wire compat).
        OperationDefinition normandy = LoadShippedOp("normandy-breakout-1944");
        OnlineBriefingPacket legacyPkt = new OnlineMissionDirector(normandy).BuildBriefingPacket();
        byte[] legacyBytes = OnlineNetProtocol.EncodeBriefing(legacyPkt);
        Assert.True(OnlineNetProtocol.TryDecodeBriefing(legacyBytes, out OnlineBriefingPacket? decLegacy));
        Assert.Equal(OnlinePlayMode.Competitive, decLegacy!.PlayMode);
        Assert.Equal(OnlineMissionProfile.TheatreOps, decLegacy.MissionProfile);
        Assert.Equal(string.Empty, decLegacy.CoopPlayerCoalition);
        Assert.Equal(SpawnKind.RunwayThreshold, decLegacy.PreferredDefaultSpawn);

        // Extended Co-op BomberSwarmDefense briefing round-trips all 4 new fields.
        OperationDefinition swarm = LoadShippedOp("ruhr-bomber-swarm-defense-1945");
        OnlineBriefingPacket extPkt = new OnlineMissionDirector(swarm).BuildBriefingPacket();
        byte[] extBytes = OnlineNetProtocol.EncodeBriefing(extPkt);
        Assert.True(OnlineNetProtocol.TryDecodeBriefing(extBytes, out OnlineBriefingPacket? decExt));
        Assert.Equal(OnlinePlayMode.Coop, decExt!.PlayMode);
        Assert.Equal(OnlineMissionProfile.BomberSwarmDefense, decExt.MissionProfile);
        Assert.Equal("axis", decExt.CoopPlayerCoalition);
        Assert.Equal(SpawnKind.AirSpawnGate, decExt.PreferredDefaultSpawn);

        // Corrupted trailer magic fails closed.
        byte[] badTrailer = extBytes.AsSpan().ToArray();
        badTrailer[badTrailer.Length - 1] ^= 0xFF;
        // Corrupt magic bytes directly by truncating and appending wrong magic
        byte[] badMagic = new byte[legacyBytes.Length + 7];
        legacyBytes.CopyTo(badMagic, 0);
        badMagic[legacyBytes.Length] = 0xAA;
        badMagic[legacyBytes.Length + 1] = 0x01;
        Assert.False(OnlineNetProtocol.TryDecodeBriefing(badMagic, out _));

        // SortieRejectReason.CoalitionAiOnly (17) round-trips, byte 18 rejected.
        var aiRej = new OnlineSortieResultPacket(SortieResultKind.SpawnRejected, SortieRejectReason.CoalitionAiOnly);
        byte[] rejWire = OnlineNetProtocol.EncodeSortieResult(aiRej);
        Assert.True(OnlineNetProtocol.TryDecodeSortieResult(rejWire, out OnlineSortieResultPacket? decRej));
        Assert.Equal(SortieRejectReason.CoalitionAiOnly, decRej!.RejectReason);
        byte[] badRej = rejWire.AsSpan().ToArray();
        badRej[2] = 18;
        Assert.False(OnlineNetProtocol.TryDecodeSortieResult(badRej, out _));

        // OidcAdminOp.SetPlayMode (11) round-trips and parses targets strictly.
        Assert.Equal((byte)11, (byte)OidcAdminOp.SetPlayMode);
        OidcAdminCommandPacket cmdCoop = OidcAdminCommandPacket.CreateSetPlayMode(OnlinePlayMode.Coop, "axis", "Switch to Reich defense Co-op");
        byte[] wireCoop = OidcNetProtocol.EncodeAdminCommand(cmdCoop);
        Assert.True(OidcNetProtocol.TryDecodeAdminCommand(wireCoop, out OidcAdminCommandPacket? decCoop));
        Assert.Equal(cmdCoop, decCoop);
        Assert.True(OidcAdminCommandPacket.TryParsePlayModeTarget(decCoop!.Target, out OnlinePlayMode parsedMode, out string parsedSide));
        Assert.Equal(OnlinePlayMode.Coop, parsedMode);
        Assert.Equal("axis", parsedSide);

        Assert.True(OidcAdminCommandPacket.TryParsePlayModeTarget("pvp", out OnlinePlayMode parsedPvp, out string emptySide));
        Assert.Equal(OnlinePlayMode.Competitive, parsedPvp);
        Assert.Equal(string.Empty, emptySide);
        Assert.False(OidcAdminCommandPacket.TryParsePlayModeTarget("coop:", out _, out _));
        Assert.False(OidcAdminCommandPacket.TryParsePlayModeTarget("pvp:allies", out _, out _));
        Assert.False(OidcAdminCommandPacket.TryParsePlayModeTarget("invalid", out _, out _));
    }

    [Fact]
    public void OnlineAiScaler_ModeAndProfileBudgets_Quotas_AndTickShedding()
    {
        // Legacy TheatreOps + Competitive is bit-identical to 2-arg ComputeBudget.
        for (int h = 0; h <= 64; h += 4)
        {
            Assert.Equal(
                OnlineAiScaler.ComputeBudget(h, 5.0),
                OnlineAiScaler.ComputeBudget(h, 5.0, OnlinePlayMode.Competitive, OnlineMissionProfile.TheatreOps));
        }

        // Co-op scales enemy pressure UP with humans and puts 100% of CAP on AI side, 0 on human side.
        OnlineAiBudget coop1 = OnlineAiScaler.ComputeBudget(1, 5.0, OnlinePlayMode.Coop, OnlineMissionProfile.TheatreOps);
        OnlineAiBudget coop8 = OnlineAiScaler.ComputeBudget(8, 5.0, OnlinePlayMode.Coop, OnlineMissionProfile.TheatreOps);
        Assert.True(coop8.MaxCapFighters > coop1.MaxCapFighters);
        Assert.Equal(0, OnlineAiScaler.GetCoalitionCapQuota(in coop8, 0, 2, 8, 8, OnlinePlayMode.Coop, coopPlayerCoalitionIndex: 0));
        Assert.Equal(coop8.MaxCapFighters, OnlineAiScaler.GetCoalitionCapQuota(in coop8, 1, 2, 0, 8, OnlinePlayMode.Coop, coopPlayerCoalitionIndex: 0));

        // FastAirCombat has 0 bombers/escorts/recon even under soft tick throttling!
        OnlineAiBudget fastHealthy = OnlineAiScaler.ComputeBudget(4, 6.0, OnlinePlayMode.Competitive, OnlineMissionProfile.FastAirCombat);
        Assert.Equal(0, fastHealthy.MaxBomberRaidAircraft);
        Assert.Equal(0, fastHealthy.MaxEscortFighters);
        Assert.Equal(0, fastHealthy.MaxReconAircraft);
        Assert.True(fastHealthy.MaxCapFighters >= 16);

        OnlineAiBudget fastThrottled = OnlineAiScaler.ComputeBudget(4, 15.0, OnlinePlayMode.Competitive, OnlineMissionProfile.FastAirCombat);
        Assert.Equal(0, fastThrottled.MaxBomberRaidAircraft);
        Assert.Equal(0, fastThrottled.MaxEscortFighters);

        // BomberSwarmDefense allocates 12..18 bombers and sheds cleanly to 0 above SevereOverloadTickMs (28 ms).
        OperationDefinition swarmOp = LoadShippedOp("ruhr-bomber-swarm-defense-1945");
        OnlineAiBudget swarm2 = OnlineAiScaler.ComputeBudget(2, 6.0, OnlinePlayMode.Coop, OnlineMissionProfile.BomberSwarmDefense, swarmOp.EffectiveAiTuning);
        OnlineAiBudget swarm6 = OnlineAiScaler.ComputeBudget(6, 6.0, OnlinePlayMode.Coop, OnlineMissionProfile.BomberSwarmDefense, swarmOp.EffectiveAiTuning);
        Assert.InRange(swarm2.MaxBomberRaidAircraft, 12, 18);
        Assert.True(swarm6.MaxBomberRaidAircraft >= swarm2.MaxBomberRaidAircraft);
        Assert.True(swarm6.TotalCombatCap <= 32);

        OnlineAiBudget severe = OnlineAiScaler.ComputeBudget(6, 30.0, OnlinePlayMode.Coop, OnlineMissionProfile.BomberSwarmDefense, swarmOp.EffectiveAiTuning);
        Assert.Equal(0, severe.TotalCombatCap);

        // FastAirCombat CAP flights use AirSpawnGate when present!
        OperationDefinition fastOp = LoadShippedOp("channel-fighter-sweep-1944");
        var fastScaler = new OnlineAiScaler(fastOp);
        Assert.True(fastScaler.TryBuildFlightPlan(OnlineAiRole.CapFighter, "allies", 51.0, 1.65, 2, 0u, out OnlineAiFlightPlan? capPlan));
        Assert.True(capPlan!.UsesAirSpawnGate);
        Assert.True(capPlan.SpawnAltitudeM >= 1500.0);
    }

    [Fact]
    public void OnlineTaskGenerator_FastAirCombat_AndMultiWaveCoopBomberSwarms()
    {
        // FastAirCombat: zero bomber waves, zero CAS/convoys, faster 60 s CAP hold.
        OperationDefinition fastOp = LoadShippedOp("channel-fighter-sweep-1944");
        var fastGen = new OnlineTaskGenerator(fastOp, seedOverride: 42UL);
        OnlineTaskSpawnRequest[] fastSpawns = new OnlineTaskSpawnRequest[16];
        int fastSpawnCount = fastGen.DrainSpawnRequests(fastSpawns);
        for (int i = 0; i < fastSpawnCount; i++)
        {
            Assert.NotEqual(OnlineTaskSpawnKind.BomberRaid, fastSpawns[i].SpawnKind);
            Assert.NotEqual(OnlineTaskSpawnKind.LogisticsConvoy, fastSpawns[i].SpawnKind);
            Assert.NotEqual(OnlineTaskSpawnKind.FrontlineGroundBattle, fastSpawns[i].SpawnKind);
        }

        // BomberSwarmDefense (Co-op Allies defending): 2 concurrent 8-bomber Axis waves against distinct targets!
        OperationDefinition blitz = LoadShippedOp("blitz-london-swarm-defense-1940");
        var swarmGen = new OnlineTaskGenerator(blitz, seedOverride: 1940UL);
        OnlineTaskSpawnRequest[] swarmSpawns = new OnlineTaskSpawnRequest[16];
        int swarmCount = swarmGen.DrainSpawnRequests(swarmSpawns);
        var bomberWaves = new List<OnlineTaskSpawnRequest>();
        for (int i = 0; i < swarmCount; i++)
        {
            if (swarmSpawns[i].SpawnKind == OnlineTaskSpawnKind.BomberRaid)
                bomberWaves.Add(swarmSpawns[i]);
        }

        Assert.Equal(2, bomberWaves.Count);
        Assert.All(bomberWaves, w =>
        {
            Assert.Equal("axis", w.CoalitionId);
            Assert.Equal("allies", w.TargetCoalitionId);
            Assert.Equal(8, w.UnitCount);
        });
        Assert.NotEqual(bomberWaves[0].TargetId, bomberWaves[1].TargetId);

        // Allies viewer sees swarm defense title key and zero foreign tasks.
        OnlineDynamicTaskSlot[] alliesTasks = new OnlineDynamicTaskSlot[16];
        int alliesCount = swarmGen.CopyCoalitionDynamicTasks("allies", alliesTasks);
        int swarmCards = 0;
        for (int i = 0; i < alliesCount; i++)
        {
            Assert.Equal("allies", alliesTasks[i].Coalition);
            if (alliesTasks[i].TitleKey == "online.task.bomber_swarm_defense") swarmCards++;
        }
        Assert.Equal(2, swarmCards);

        // Swapping Co-op player coalition to Axis flips AI bomber swarms to come from Allies!
        var flippedGen = new OnlineTaskGenerator(
            blitz, seedOverride: 1940UL,
            playModeOverride: OnlinePlayMode.Coop,
            coopPlayerCoalitionIndex: blitz.FindCoalitionIndex("axis"));
        int flippedCount = flippedGen.DrainSpawnRequests(swarmSpawns);
        int alliesAttackerWaves = 0;
        for (int i = 0; i < flippedCount; i++)
        {
            if (swarmSpawns[i].SpawnKind == OnlineTaskSpawnKind.BomberRaid)
            {
                Assert.Equal("allies", swarmSpawns[i].CoalitionId);
                Assert.Equal("axis", swarmSpawns[i].TargetCoalitionId);
                alliesAttackerWaves++;
            }
        }
        Assert.Equal(2, alliesAttackerWaves);
    }

    [Fact]
    public void AllNineteenShippedOperationsAndElevenPlaylists_LoadValidateAndEncodeCleanly()
    {
        string dir = OperationsDir();
        OperationCatalog catalog = OperationCatalog.LoadFromDirectories(dir);
        Assert.Equal(19, catalog.Operations.Count);

        string[] expectedPlaylists =
        {
            "default-playlist.json",
            "fast-paced-playlist.json",
            "medium-paced-playlist.json",
            "long-term-playlist.json",
            "fast-combat-playlist.json",
            "bomber-ops-playlist.json",
            "coop-bomber-defense-playlist.json",
            "all-coop-playlist.json",
            "blitz-action-playlist.json",
            "blitz-solomons-playlist.json",
            "blitz-europe-playlist.json",
        };
        foreach (string plFile in expectedPlaylists)
        {
            string plPath = Path.Combine(dir, plFile);
            Assert.True(File.Exists(plPath), $"Missing playlist {plPath}");
            Assert.True(OperationPlaylist.TryLoadFromFile(plPath, out OperationPlaylist? pl, out string err), err);
            IReadOnlyList<OperationDefinition> resolved = catalog.ResolvePlaylist(pl!);
            Assert.NotEmpty(resolved);
        }

        foreach (OperationDefinition op in catalog.Operations)
        {
            var director = new OnlineMissionDirector(op);
            var tasks = new OnlineTaskGenerator(op, playModeOverride: director.PlayMode, coopPlayerCoalitionIndex: director.CoopPlayerCoalitionIndex);
            var scaler = new OnlineAiScaler(op);
            OnlineAiBudget budget = scaler.Tick(1.0, 4, 5.0, director.PlayMode, director.MissionProfile, op.EffectiveAiTuning);
            Assert.True(budget.TotalCombatCap > 0, $"{op.Id}: empty AI budget");

            OnlineBriefingPacket pkt = director.BuildBriefingPacket();
            byte[] wire = OnlineNetProtocol.EncodeBriefing(pkt);
            Assert.True(OnlineNetProtocol.TryDecodeBriefing(wire, out OnlineBriefingPacket? dec));
            Assert.Equal(op.Id, dec!.OperationId);
            Assert.Equal(op.MissionProfile, dec.MissionProfile);
            Assert.Equal(op.DefaultPlayMode, dec.PlayMode);
            int minTasks = op.MissionProfile == OnlineMissionProfile.BlitzWaveDefense ? 2 : 3;
            Assert.InRange(tasks.GetActiveTaskCount(op.Coalitions[0].Id), minTasks, 5);
        }
    }
}
