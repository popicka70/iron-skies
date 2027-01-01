using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.Online;
using Xunit;

namespace IronSkies.FlightModel.Tests;

public sealed class OnlineActionRadioAndPaceTests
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
    public void MissionPaceHelpers_ParseFormatDefaultAndCadenceAreMonotonic()
    {
        Assert.True(OnlineMissionModeHelpers.TryParseMissionPace("blitz", out OnlineMissionPace blitz));
        Assert.Equal(OnlineMissionPace.Blitz, blitz);
        Assert.Equal("blitz", OnlineMissionModeHelpers.FormatMissionPace(blitz));

        Assert.True(OnlineMissionModeHelpers.TryParseMissionPace("fast", out OnlineMissionPace fast));
        Assert.Equal(OnlineMissionPace.Fast, fast);
        Assert.Equal("fast", OnlineMissionModeHelpers.FormatMissionPace(fast));

        Assert.True(OnlineMissionModeHelpers.TryParseMissionPace("middle", out OnlineMissionPace med));
        Assert.Equal(OnlineMissionPace.Medium, med);
        Assert.Equal("medium", OnlineMissionModeHelpers.FormatMissionPace(med));

        Assert.True(OnlineMissionModeHelpers.TryParseMissionPace("long-term", out OnlineMissionPace lng));
        Assert.Equal(OnlineMissionPace.LongTerm, lng);
        Assert.Equal("long_term", OnlineMissionModeHelpers.FormatMissionPace(lng));

        Assert.False(OnlineMissionModeHelpers.TryParseMissionPace("hyper-turbo", out _));

        Assert.Equal(OnlineMissionPace.Blitz, OnlineMissionModeHelpers.DefaultPaceFor(OnlineMissionProfile.BlitzWaveDefense, 300));
        Assert.Equal(OnlineMissionPace.Fast, OnlineMissionModeHelpers.DefaultPaceFor(OnlineMissionProfile.FastAirCombat, 3600));
        Assert.Equal(OnlineMissionPace.Fast, OnlineMissionModeHelpers.DefaultPaceFor(OnlineMissionProfile.BomberSwarmDefense, 2700));
        Assert.Equal(OnlineMissionPace.Medium, OnlineMissionModeHelpers.DefaultPaceFor(OnlineMissionProfile.BomberSwarmDefense, 4500));
        Assert.Equal(OnlineMissionPace.Medium, OnlineMissionModeHelpers.DefaultPaceFor(OnlineMissionProfile.TheatreOps, 4500));
        Assert.Equal(OnlineMissionPace.LongTerm, OnlineMissionModeHelpers.DefaultPaceFor(OnlineMissionProfile.TheatreOps, 10800));
        Assert.Equal(OnlineMissionPace.LongTerm, OnlineMissionModeHelpers.DefaultPaceFor(OnlineMissionProfile.LongRangeBomber, 10800));

        ActionRadioCadence cBlitz = OnlineMissionModeHelpers.GetActionRadioCadence(OnlineMissionPace.Blitz);
        ActionRadioCadence cFast = OnlineMissionModeHelpers.GetActionRadioCadence(OnlineMissionPace.Fast);
        ActionRadioCadence cMed = OnlineMissionModeHelpers.GetActionRadioCadence(OnlineMissionPace.Medium);
        ActionRadioCadence cLong = OnlineMissionModeHelpers.GetActionRadioCadence(OnlineMissionPace.LongTerm);

        Assert.True(cBlitz.WelcomeDelaySeconds < cFast.WelcomeDelaySeconds && cFast.WelcomeDelaySeconds < cMed.WelcomeDelaySeconds && cMed.WelcomeDelaySeconds < cLong.WelcomeDelaySeconds);
        Assert.True(cBlitz.PeriodicIntervalSeconds < cFast.PeriodicIntervalSeconds && cFast.PeriodicIntervalSeconds < cMed.PeriodicIntervalSeconds && cMed.PeriodicIntervalSeconds < cLong.PeriodicIntervalSeconds);
        Assert.True(cBlitz.AiEngageRadiusMeters >= cFast.AiEngageRadiusMeters && cFast.AiEngageRadiusMeters > cMed.AiEngageRadiusMeters && cMed.AiEngageRadiusMeters > cLong.AiEngageRadiusMeters);
    }

    [Fact]
    public void BriefingWireCodec_RoundTripsPaceOverrideV2_AndRequestVectorAction4()
    {
        OperationDefinition normandy = LoadOp("normandy-breakout-1944");
        OnlineBriefingPacket basePkt = new OnlineMissionDirector(normandy).BuildBriefingPacket();
        Assert.Equal(OnlineMissionPace.LongTerm, basePkt.EffectiveMissionPace);

        // Explicit pace override differing from default uses trailer v2 (0xB4, 0x02) and round-trips cleanly.
        OnlineBriefingPacket overridePkt = basePkt with { MissionPace = OnlineMissionPace.Fast };
        byte[] v2Bytes = OnlineNetProtocol.EncodeBriefing(overridePkt);
        Assert.True(OnlineNetProtocol.TryDecodeBriefing(v2Bytes, out OnlineBriefingPacket? decV2));
        Assert.NotNull(decV2);
        Assert.Equal(OnlineMissionPace.Fast, decV2!.MissionPace);
        Assert.Equal(OnlineMissionPace.Fast, decV2.EffectiveMissionPace);

        // RequestVector action (4) round-trips over TypeSortieRequest (49).
        var req = new OnlineSortieRequestPacket(SortieRequestAction.RequestVector);
        byte[] reqBytes = OnlineNetProtocol.EncodeSortieRequest(req);
        Assert.True(OnlineNetProtocol.TryDecodeSortieRequest(reqBytes, out OnlineSortieRequestPacket? decReq));
        Assert.Equal(SortieRequestAction.RequestVector, decReq!.Action);
    }

    [Fact]
    public void GciBroadcast_ForPlayerPosition_RecomputesBearingAndRangePerPilot()
    {
        // Enemy raid over Caen (49.20, -0.35), detected by a radar in Dover (51.13, 1.32).
        var radarBroadcast = new OnlineGciBroadcast(
            RecipientCoalition: "allies",
            CalloutKind: OnlineGciCalloutKind.BanditVector,
            BearingDeg: 210,
            RangeKm: 245,
            AltitudeAngels: 10,
            HeadingOctant: 6,
            ContactSize: 3,
            GciRaidSize.Flight,
            SectorId: "caen-orne-corridor",
            RadarSiteId: 1001,
            CentroidLat: 49.20,
            CentroidLon: -0.35,
            HasCentroid: true);

        // Pilot A is directly west of Caen (49.20, -0.75) -> raid is ~29 km due East (~090°).
        OnlineGciBroadcast pilotA = radarBroadcast.ForPlayerPosition(49.20, -0.75, bearingStepDeg: 5, rangeStepKm: 1);
        Assert.InRange(pilotA.BearingDeg, 85, 95);
        Assert.InRange(pilotA.RangeKm, 25, 35);

        // Pilot B is directly south of Caen (49.00, -0.35) -> raid is ~22 km due North (~000°).
        OnlineGciBroadcast pilotB = radarBroadcast.ForPlayerPosition(49.00, -0.35, bearingStepDeg: 5, rangeStepKm: 1);
        Assert.True(pilotB.BearingDeg <= 5 || pilotB.BearingDeg >= 355, $"Expected ~000°, got {pilotB.BearingDeg}");
        Assert.InRange(pilotB.RangeKm, 19, 25);
    }

    [Fact]
    public void ActionRadioDirector_GuidesAirbornePilots_SuppressesInDogfight_AndThrottlesManualRequests()
    {
        OperationDefinition op = LoadOp("caen-scramble-1944");
        var gci = new OnlineGciDirector(op, minBroadcastIntervalSeconds: 20.0, maxBroadcastIntervalSeconds: 25.0);
        var director = new OnlineActionRadioDirector(
            op,
            welcomeDelayOverrideSeconds: 5.0,
            periodicIntervalOverrideSeconds: 30.0,
            manualCooldownOverrideSeconds: 8.0);

        // Intact Allied EWR at Omaha (49.365, -0.785).
        AaaRadarSiteState[] radars =
        [
            new(1012, "allies", 49.365, -0.785, 60.0, 50.0, Alive: true, SectorId: "bayeux-beachhead"),
        ];

        // Hostile Axis flight over Caen (49.20, -0.35), ~36 km SE of Omaha radar.
        GciAircraftContact[] contacts =
        [
            new(-65, "axis", 49.20, -0.35, 3050.0, 2950.0, 270.0, 130.0, IsBomber: false),
            new(-66, "axis", 49.21, -0.34, 3050.0, 2950.0, 270.0, 130.0, IsBomber: false),
        ];

        var gciOut = new OnlineGciBroadcast[4];
        gci.Step(1.0, radars, contacts, gciOut);
        Assert.Equal(1, gci.GetLastDetectedRaidCount("allies"));

        // 1. Grounded pilot parked on runway receives ZERO automatic vectors.
        ActionRadioPilotState[] grounded =
        [
            new(10, "allies", 49.32, -0.52, 50.0, 2.0, 0.0, OnlineAiAircraftClass.Fighter, AirborneSpawn: false),
        ];
        ActionRadioPeerVector[] vecOut = new ActionRadioPeerVector[4];
        Assert.Equal(0, director.Step(10.0, grounded, contacts, ReadOnlySpan<ActionRadioObjectiveCandidate>.Empty, gci, vecOut));

        // 2. Airborne pilot west of Caen receives ONE welcome vector after 5 s with player-relative bearing (~120-130°, ~18 km).
        ActionRadioPilotState[] airborne =
        [
            new(10, "allies", 49.32, -0.58, 1500.0, 1450.0, 135.0, OnlineAiAircraftClass.Fighter, AirborneSpawn: true),
        ];
        Assert.Equal(0, director.Step(3.0, airborne, contacts, ReadOnlySpan<ActionRadioObjectiveCandidate>.Empty, gci, vecOut));
        int count = director.Step(2.5, airborne, contacts, ReadOnlySpan<ActionRadioObjectiveCandidate>.Empty, gci, vecOut);
        Assert.Equal(1, count);
        Assert.Equal(10, vecOut[0].PeerId);
        Assert.Equal(OnlineGciCalloutKind.ActionVector, vecOut[0].Broadcast.CalloutKind);
        Assert.InRange(vecOut[0].Broadcast.BearingDeg, 115, 145);
        Assert.InRange(vecOut[0].Broadcast.RangeKm, 16, 26);
        Assert.Equal(2, vecOut[0].Broadcast.ContactSize);

        // 3. If the pilot merges into a dogfight (< 4.5 km from bandit), periodic guidance stays silent!
        ActionRadioPilotState[] dogfighting =
        [
            new(10, "allies", 49.20, -0.37, 3000.0, 2900.0, 140.0, OnlineAiAircraftClass.Fighter, AirborneSpawn: true),
        ];
        Assert.Equal(0, director.Step(35.0, dogfighting, contacts, ReadOnlySpan<ActionRadioObjectiveCandidate>.Empty, gci, vecOut));

        // 4. Manual on-demand RequestVector succeeds immediately and then throttles for 8 s.
        Assert.True(director.TryRequestImmediateVector(
            in airborne[0], contacts, ReadOnlySpan<ActionRadioObjectiveCandidate>.Empty, gci,
            out ActionRadioPeerVector manualVec, out double cd));
        Assert.True(manualVec.IsManualResponse);
        Assert.Equal(0.0, cd);

        Assert.False(director.TryRequestImmediateVector(
            in airborne[0], contacts, ReadOnlySpan<ActionRadioObjectiveCandidate>.Empty, gci,
            out _, out double cd2));
        Assert.True(cd2 > 7.0);
    }

    [Fact]
    public void ActionRadioDirector_GuidesBombersToStrikeTargets_AndTransportsToSupply_WithZeroEwrRadars()
    {
        OperationDefinition bigWeek = LoadOp("big-week-strategic-raids-1944");
        var director = new OnlineActionRadioDirector(bigWeek, welcomeDelayOverrideSeconds: 1.0);

        ActionRadioObjectiveCandidate[] objectives =
        [
            new("allies", OnlineGciCalloutKind.StrikeVector, "ruhr-industrial-belt", 51.50, 7.20, Priority: 5),
            new("allies", OnlineGciCalloutKind.SupplyVector, "usaaf-bassingbourn", 52.09, -0.05, Priority: 4),
            // Foreign coalition objective must NEVER be given to Allied pilots.
            new("axis", OnlineGciCalloutKind.StrikeVector, "east-anglia-airfields", 52.10, 0.20, Priority: 10),
        ];

        var b17Pilot = new ActionRadioPilotState(
            21, "allies", 52.0, 3.0, 6200.0, 6200.0, 115.0, OnlineAiAircraftClass.HeavyBomber, AirborneSpawn: true);
        Assert.True(director.TryRequestImmediateVector(
            in b17Pilot, ReadOnlySpan<GciAircraftContact>.Empty, objectives, gciDirector: null,
            out ActionRadioPeerVector strikeVec, out _));
        Assert.Equal(OnlineGciCalloutKind.StrikeVector, strikeVec.Broadcast.CalloutKind);
        Assert.Equal("ruhr-industrial-belt", strikeVec.Broadcast.SectorId);
        Assert.InRange(strikeVec.Broadcast.BearingDeg, 90, 115);

        var c47Pilot = new ActionRadioPilotState(
            22, "allies", 52.0, 1.0, 1500.0, 1500.0, 85.0, OnlineAiAircraftClass.Transport, AirborneSpawn: true);
        Assert.True(director.TryRequestImmediateVector(
            in c47Pilot, ReadOnlySpan<GciAircraftContact>.Empty, objectives, gciDirector: null,
            out ActionRadioPeerVector supplyVec, out _));
        Assert.Equal(OnlineGciCalloutKind.SupplyVector, supplyVec.Broadcast.CalloutKind);
        Assert.Equal("usaaf-bassingbourn", supplyVec.Broadcast.SectorId);
        Assert.InRange(supplyVec.Broadcast.BearingDeg, 265, 290);
    }

    [Fact]
    public void ShippedOperationsCoverAllFourMissionPaceTiers()
    {
        OperationCatalog catalog = OperationCatalog.LoadFromDirectories(OperationsDir());
        Assert.Equal(19, catalog.Operations.Count);

        int blitz = catalog.Operations.Count(op => op.EffectiveMissionPace == OnlineMissionPace.Blitz);
        int fast = catalog.Operations.Count(op => op.EffectiveMissionPace == OnlineMissionPace.Fast);
        int medium = catalog.Operations.Count(op => op.EffectiveMissionPace == OnlineMissionPace.Medium);
        int longTerm = catalog.Operations.Count(op => op.EffectiveMissionPace == OnlineMissionPace.LongTerm);
        Assert.Equal(7, blitz);
        Assert.Equal(4, fast);
        Assert.Equal(4, medium);
        Assert.Equal(4, longTerm);

        // Verify the dedicated pace playlists contain strictly matching-pace operations.
        VerifyPacePlaylist(catalog, "blitz-action-playlist.json", OnlineMissionPace.Blitz, 7);
        VerifyPacePlaylist(catalog, "blitz-solomons-playlist.json", OnlineMissionPace.Blitz, 3);
        VerifyPacePlaylist(catalog, "blitz-europe-playlist.json", OnlineMissionPace.Blitz, 4);
        VerifyPacePlaylist(catalog, "fast-paced-playlist.json", OnlineMissionPace.Fast, 4);
        VerifyPacePlaylist(catalog, "medium-paced-playlist.json", OnlineMissionPace.Medium, 4);
        VerifyPacePlaylist(catalog, "long-term-playlist.json", OnlineMissionPace.LongTerm, 4);
    }

    private static void VerifyPacePlaylist(
        OperationCatalog catalog, string fileName, OnlineMissionPace expectedPace, int expectedCount)
    {
        string path = Path.Combine(OperationsDir(), fileName);
        Assert.True(OperationPlaylist.TryLoadFromFile(path, out OperationPlaylist? pl, out string err), err);
        IReadOnlyList<OperationDefinition> ops = catalog.ResolvePlaylist(pl!);
        Assert.Equal(expectedCount, ops.Count);
        foreach (OperationDefinition op in ops)
            Assert.Equal(expectedPace, op.EffectiveMissionPace);
    }
}
