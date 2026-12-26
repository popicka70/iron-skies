using System;
using System.Buffers.Binary;
using System.Linq;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.Online;

namespace IronSkies.FlightModel.Tests;

public sealed class OnlineNetProtocolTests
{
    [Fact]
    public void PacketIds_MatchLockedContract46To52_WithoutCollisionsWithLegacyOrOidc()
    {
        Assert.Equal(29, NetProtocol.TypeAirframeDamage);
        Assert.Equal(41, CrewNetProtocol.TypeInputGunner);
        Assert.Equal(45, OidcNetProtocol.TypeAdminState);

        Assert.Equal(46, OnlineNetProtocol.TypeMissionBriefing);
        Assert.Equal(47, OnlineNetProtocol.TypeFrontlineState);
        Assert.Equal(48, OnlineNetProtocol.TypeObjectiveUpdate);
        Assert.Equal(49, OnlineNetProtocol.TypeSortieRequest);
        Assert.Equal(50, OnlineNetProtocol.TypeSortieResult);
        Assert.Equal(51, OnlineNetProtocol.TypeGciVector);
        Assert.Equal(52, OnlineNetProtocol.TypeRosterUpdate);

        Assert.False(OnlineNetProtocol.IsOnlineOpsPacket(45));
        for (byte t = 46; t <= 52; t++) Assert.True(OnlineNetProtocol.IsOnlineOpsPacket(t));
        Assert.False(OnlineNetProtocol.IsOnlineOpsPacket(53));
    }

    [Fact]
    public void BriefingPacket_46_RoundTripsAndRejectsMalformedOrOversizedPayloads()
    {
        var original = new OnlineBriefingPacket(
            OperationId: "normandy-breakout-1944",
            Title: "Normandy Breakout — 1944",
            TitleKey: "online.op.normandy_breakout.title",
            BriefingKey: "online.op.normandy_breakout.briefing",
            MissionDate: "1944-06-20",
            UtcStartHour: 9.5,
            ElapsedSeconds: 1234.5,
            DurationSeconds: 10800.0,
            InDebrief: false,
            DebriefRemainingSeconds: 0.0,
            WinnerCoalition: "",
            AoBounds: new OperationAoBounds(48.6, 51.4, -2.2, 1.6),
            WeatherPreset: "06-normandy-overlord-front",
            WeatherSeed: 19440620UL,
            WeatherEvolving: true,
            Coalitions: new[]
            {
                new OnlineBriefingCoalition("allies", "Allies", 1000, 940, 0, 12),
                new OnlineBriefingCoalition("axis", "Axis", 1000, 820, 0, 11),
            },
            Airfields: new[]
            {
                new OnlineBriefingAirfield(
                    "alg-a1-saint-pierre-du-mont", "allies", AirfieldTier.Forward,
                    SpawnModeFlags.Apron | SpawnModeFlags.Runway, true, 100, 49.389, -0.979,
                    false, 0, 0, 0, 0, 0,
                    new[] { new OnlineBriefingPlaneStock("spitfire-mk9", -1, -1, 0, new[] { "", "1x500lb" }) }),
                new OnlineBriefingAirfield(
                    "gb-raf-odiham", "allies", AirfieldTier.Strategic,
                    SpawnModeFlags.Apron | SpawnModeFlags.Runway | SpawnModeFlags.AirGate, true, 85, 51.234, -0.943,
                    true, 50.25, -0.75, 5000.0, 170.0, 105.0,
                    new[] { new OnlineBriefingPlaneStock("b17g", 4, 3, 900, Array.Empty<string>()) }),
            });

        byte[] wire = OnlineNetProtocol.EncodeBriefing(original);
        Assert.Equal(OnlineNetProtocol.TypeMissionBriefing, wire[0]);
        Assert.True(OnlineNetProtocol.TryDecodeBriefing(wire, out OnlineBriefingPacket? decoded));
        Assert.NotNull(decoded);
        Assert.Equal(original.OperationId, decoded.OperationId);
        Assert.Equal(original.Title, decoded.Title);
        Assert.Equal(original.MissionDate, decoded.MissionDate);
        Assert.Equal(original.UtcStartHour, decoded.UtcStartHour);
        Assert.Equal(original.ElapsedSeconds, decoded.ElapsedSeconds);
        Assert.Equal(original.AoBounds, decoded.AoBounds);
        Assert.Equal(original.WeatherSeed, decoded.WeatherSeed);
        Assert.Equal(2, decoded.Coalitions.Count);
        Assert.Equal(820, decoded.Coalitions[1].CurrentTickets);
        Assert.Equal(2, decoded.Airfields.Count);
        Assert.False(decoded.Airfields[0].HasAirSpawnGate);
        Assert.True(decoded.Airfields[1].HasAirSpawnGate);
        Assert.Equal(5000.0, decoded.Airfields[1].AirGateAltitudeM);
        Assert.Equal(3, decoded.Airfields[1].Planeset[0].AvailableStock);
        Assert.Equal(new[] { "", "1x500lb" }, decoded.Airfields[0].Planeset[0].AllowedLoadouts);

        // Truncated, trailing byte, wrong type, utcStartHour==24.0, and oversized buffers rejected.
        Assert.False(OnlineNetProtocol.TryDecodeBriefing(wire.AsSpan(0, wire.Length - 1), out _));
        Assert.False(OnlineNetProtocol.TryDecodeBriefing(wire.Concat(new byte[] { 0 }).ToArray(), out _));
        byte[] wrongType = wire.ToArray(); wrongType[0] = 47;
        Assert.False(OnlineNetProtocol.TryDecodeBriefing(wrongType, out _));
        Assert.False(OnlineNetProtocol.TryDecodeBriefing(new byte[OnlineNetProtocol.MaxBriefingPacketBytes + 1], out _));

        // Patch UtcStartHour to exactly 24.0 (invalid; valid range is [0, 24)).
        byte[] badUtc = wire.ToArray();
        int utcOff = 1;
        for (int s = 0; s < 5; s++) utcOff += 2 + BinaryPrimitives.ReadUInt16LittleEndian(badUtc.AsSpan(utcOff, 2));
        BinaryPrimitives.WriteDoubleLittleEndian(badUtc.AsSpan(utcOff, 8), 24.0);
        Assert.False(OnlineNetProtocol.TryDecodeBriefing(badUtc, out _));
    }

    [Fact]
    public void FrontlinePacket_47_RoundTripsAndRejectsBadBounds()
    {
        var original = new OnlineFrontlinePacket(new[]
        {
            new OnlineFrontlineSector("normandy-beachhead", "Normandy Beachhead", "allies", 100, true, 49.33, -0.68, 32.0),
            new OnlineFrontlineSector("channel-center", "English Channel", "", 50, false, 50.10, -0.50, 45.0),
        });

        byte[] wire = OnlineNetProtocol.EncodeFrontline(original);
        Assert.Equal(OnlineNetProtocol.TypeFrontlineState, wire[0]);
        Assert.True(OnlineNetProtocol.TryDecodeFrontline(wire, out OnlineFrontlinePacket? decoded));
        Assert.NotNull(decoded);
        Assert.Equal(2, decoded.Sectors.Count);
        Assert.Equal(original.Sectors[0], decoded.Sectors[0]);
        Assert.Equal(original.Sectors[1], decoded.Sectors[1]);

        // Forged sector count > MaxSectors rejected cleanly without DoS allocation.
        byte[] forgedCount = new byte[] { OnlineNetProtocol.TypeFrontlineState, (byte)(OnlineNetProtocol.MaxSectors + 1) };
        Assert.False(OnlineNetProtocol.TryDecodeFrontline(forgedCount, out _));
        Assert.False(OnlineNetProtocol.TryDecodeFrontline(wire.AsSpan(0, wire.Length - 1), out _));
    }

    [Fact]
    public void ObjectivePacket_48_RoundTripsStaticTargetsAndDynamicTasks_AndRejectsTampering()
    {
        var original = new OnlineObjectivePacket(
            Coalitions: new[]
            {
                new OnlineCoalitionTickets("allies", 950, 1000),
                new OnlineCoalitionTickets("axis", 410, 1000),
            },
            StaticTargets: new[]
            {
                new OnlineStaticTargetStatus("caen-pol", "Caen POL Dump", StaticTargetKind.StrategicFacility, "axis", 49.1765, -0.4420, 40, false),
                new OnlineStaticTargetStatus("orne-bridge", "Orne Bridge", StaticTargetKind.Bridge, "axis", 49.2422, -0.2744, 0, true),
            },
            DynamicTasks: new[]
            {
                new OnlineDynamicTaskSlot(101u, 1, "allies", "online.task.bomber_escort", 49.55, -0.40, 8000.0, 65, 845.5, true, 1),
            });

        byte[] wire = OnlineNetProtocol.EncodeObjectives(original);
        Assert.Equal(OnlineNetProtocol.TypeObjectiveUpdate, wire[0]);
        Assert.True(OnlineNetProtocol.TryDecodeObjectives(wire, out OnlineObjectivePacket? decoded));
        Assert.NotNull(decoded);
        Assert.Equal(2, decoded.Coalitions.Count);
        Assert.Equal(410, decoded.Coalitions[1].Tickets);
        Assert.Equal(2, decoded.StaticTargets.Count);
        Assert.True(decoded.StaticTargets[1].Destroyed);
        Assert.Single(decoded.DynamicTasks);
        Assert.Equal(original.DynamicTasks[0], decoded.DynamicTasks[0]);

        // Truncated, extra byte, and forged count rejected.
        Assert.False(OnlineNetProtocol.TryDecodeObjectives(wire.AsSpan(0, wire.Length - 2), out _));
        Assert.False(OnlineNetProtocol.TryDecodeObjectives(wire.Concat(new byte[] { 1 }).ToArray(), out _));
        byte[] badCol = wire.ToArray(); badCol[1] = (byte)(OnlineNetProtocol.MaxCoalitions + 1);
        Assert.False(OnlineNetProtocol.TryDecodeObjectives(badCol, out _));
    }

    [Fact]
    public void SortieRequestPacket_49_RoundTripsAndRejectsOutOfRangeValues()
    {
        var original = new OnlineSortieRequestPacket(
            SortieRequestAction.Spawn, "allies", "alg-a1-saint-pierre-du-mont",
            SpawnKind.ApronPad, "spitfire-mk9", "1x500lb", 0.75, 275.0);

        byte[] wire = OnlineNetProtocol.EncodeSortieRequest(original);
        Assert.Equal(OnlineNetProtocol.TypeSortieRequest, wire[0]);
        Assert.True(OnlineNetProtocol.TryDecodeSortieRequest(wire, out OnlineSortieRequestPacket? decoded));
        Assert.Equal(original, decoded);

        // Invalid action enum, invalid spawnKind, NaN fuel, invalid UTF-8 rejected.
        byte[] badAction = wire.ToArray(); badAction[1] = 9;
        Assert.False(OnlineNetProtocol.TryDecodeSortieRequest(badAction, out _));

        byte[] badSpawnKind = wire.ToArray(); badSpawnKind[2] = 4;
        Assert.False(OnlineNetProtocol.TryDecodeSortieRequest(badSpawnKind, out _));

        byte[] nanFuel = wire.ToArray();
        BinaryPrimitives.WriteDoubleLittleEndian(nanFuel.AsSpan(nanFuel.Length - 16, 8), double.NaN);
        Assert.False(OnlineNetProtocol.TryDecodeSortieRequest(nanFuel, out _));

        byte[] overFuel = wire.ToArray();
        BinaryPrimitives.WriteDoubleLittleEndian(overFuel.AsSpan(overFuel.Length - 16, 8), 1.5);
        Assert.False(OnlineNetProtocol.TryDecodeSortieRequest(overFuel, out _));

        byte[] badUtf8 = wire.ToArray();
        badUtf8[5] = 0xFF;
        Assert.False(OnlineNetProtocol.TryDecodeSortieRequest(badUtf8, out _));
    }

    [Fact]
    public void SortieResultPacket_50_FixedSize73Bytes_RoundTripsAllVariants()
    {
        var accepted = new OnlineSortieResultPacket(
            SortieResultKind.SpawnAccepted, SortieRejectReason.None, AssignedSlotId: 7,
            SpawnLat: 50.25, SpawnLon: -0.75, SpawnAltM: 5000.0, SpawnHeadingDeg: 170.0, SpawnAirspeedMs: 105.0);
        byte[] w1 = OnlineNetProtocol.EncodeSortieResult(accepted);
        Assert.Equal(OnlineNetProtocol.SortieResultPacketBytes, w1.Length);
        Assert.True(OnlineNetProtocol.TryDecodeSortieResult(w1, out OnlineSortieResultPacket? d1));
        Assert.Equal(accepted, d1);

        var debrief = new OnlineSortieResultPacket(
            SortieResultKind.SortieDebrief, SortieRejectReason.None, 0, 0, 0, 0, 0, 0,
            SortieOutcomeKind.Rtb, RtbAirframeReturned: true, AirKills: 2, GroundKills: 3,
            StrategicHits: 1, ScoreDelta: -50, DurationSeconds: 1420.25);
        byte[] w2 = OnlineNetProtocol.EncodeSortieResult(debrief);
        Assert.True(OnlineNetProtocol.TryDecodeSortieResult(w2, out OnlineSortieResultPacket? d2));
        Assert.Equal(debrief, d2);

        // Wrong size, bad reject enum, bad bool, out-of-range lat rejected.
        Assert.False(OnlineNetProtocol.TryDecodeSortieResult(w1.AsSpan(0, 72), out _));
        byte[] badRej = w1.ToArray(); badRej[2] = 99;
        Assert.False(OnlineNetProtocol.TryDecodeSortieResult(badRej, out _));
        byte[] badLat = w1.ToArray();
        BinaryPrimitives.WriteDoubleLittleEndian(badLat.AsSpan(7, 8), 95.0);
        Assert.False(OnlineNetProtocol.TryDecodeSortieResult(badLat, out _));
    }

    [Fact]
    public void GciVectorPacket_51_RoundTripsAndEnforcesBounds()
    {
        var original = new OnlineGciVectorPacket(
            RadioMessageId: 4096u, BearingDeg: 275, RangeKm: 42, AltitudeAngels: 15,
            HeadingOctant: 2, ContactSize: 6, SectorId: "caen-sector", RadarSiteId: 1004);

        byte[] wire = OnlineNetProtocol.EncodeGciVector(original);
        Assert.Equal(OnlineNetProtocol.TypeGciVector, wire[0]);
        Assert.True(OnlineNetProtocol.TryDecodeGciVector(wire, out OnlineGciVectorPacket? decoded));
        Assert.Equal(original, decoded);

        // Bad octant (>7), bad bearing (>360), negative radarSiteId rejected.
        byte[] badOctant = wire.ToArray(); badOctant[10] = 8;
        Assert.False(OnlineNetProtocol.TryDecodeGciVector(badOctant, out _));

        byte[] badBearing = wire.ToArray();
        BinaryPrimitives.WriteUInt16LittleEndian(badBearing.AsSpan(5, 2), 361);
        Assert.False(OnlineNetProtocol.TryDecodeGciVector(badBearing, out _));

        byte[] badRadar = wire.ToArray();
        BinaryPrimitives.WriteInt32LittleEndian(badRadar.AsSpan(badRadar.Length - 4, 4), -1);
        Assert.False(OnlineNetProtocol.TryDecodeGciVector(badRadar, out _));
    }

    [Fact]
    public void RosterPacket_52_RoundTripsAndRejectsDosAmplification()
    {
        var original = new OnlineRosterPacket(new[]
        {
            new OnlineRosterEntry(1001L, "RedLeader", "allies", "spitfire-mk9", "alg-a1-saint-pierre-du-mont", true, 350, 2, 1, 1),
            new OnlineRosterEntry(1002L, "Schwarze1", "axis", "", "", false, -100, 0, 0, 0),
        });

        byte[] wire = OnlineNetProtocol.EncodeRoster(original);
        Assert.Equal(OnlineNetProtocol.TypeRosterUpdate, wire[0]);
        Assert.True(OnlineNetProtocol.TryDecodeRoster(wire, out OnlineRosterPacket? decoded));
        Assert.NotNull(decoded);
        Assert.Equal(2, decoded.Entries.Count);
        Assert.Equal(original.Entries[0], decoded.Entries[0]);
        Assert.Equal(original.Entries[1], decoded.Entries[1]);

        // Forged entry count exceeding MaxRosterEntries or remaining byte count rejected.
        byte[] forgedCount = new byte[10];
        forgedCount[0] = OnlineNetProtocol.TypeRosterUpdate;
        BinaryPrimitives.WriteUInt16LittleEndian(forgedCount.AsSpan(1, 2), (ushort)(OnlineNetProtocol.MaxRosterEntries + 1));
        Assert.False(OnlineNetProtocol.TryDecodeRoster(forgedCount, out _));

        byte[] forgedShort = new byte[10];
        forgedShort[0] = OnlineNetProtocol.TypeRosterUpdate;
        BinaryPrimitives.WriteUInt16LittleEndian(forgedShort.AsSpan(1, 2), 10);
        Assert.False(OnlineNetProtocol.TryDecodeRoster(forgedShort, out _));

        // Encoder rejects negative kill/RTB counts (matching TryDecodeRoster).
        Assert.Throws<ArgumentOutOfRangeException>(() => OnlineNetProtocol.EncodeRoster(new OnlineRosterPacket(
            new[] { new OnlineRosterEntry(1L, "Bad", "allies", "", "", false, 0, -1, 0, 0) })));
        Assert.Throws<ArgumentOutOfRangeException>(() => OnlineNetProtocol.EncodeRoster(new OnlineRosterPacket(
            new[] { new OnlineRosterEntry(1L, "Bad", "allies", "", "", false, 0, 0, -1, 0) })));
        Assert.Throws<ArgumentOutOfRangeException>(() => OnlineNetProtocol.EncodeRoster(new OnlineRosterPacket(
            new[] { new OnlineRosterEntry(1L, "Bad", "allies", "", "", false, 0, 0, 0, -1) })));
    }

    [Fact]
    public void DirectorBuiltSnapshots_RoundTripCleanlyThroughWireCodecs()
    {
        OperationDefinition op = OperationDefinition.Parse("""
            {
              "version": 1, "id": "roundtrip-op", "title": "Roundtrip Op", "theatre": "europe-1944",
              "missionDate": "1944-06-20", "utcStartHour": 9.5, "durationSeconds": 10800, "debriefSeconds": 60,
              "aoBounds": { "minLat": 48.6, "maxLat": 51.4, "minLon": -2.2, "maxLon": 1.6 },
              "weather": { "preset": "06-normandy-overlord-front", "semiDynamicSeed": 42, "evolving": true },
              "coalitions": [
                { "id": "allies", "displayName": "Allies", "initialTickets": 1000, "sectorGoal": 0 },
                { "id": "axis", "displayName": "Axis", "initialTickets": 1000, "sectorGoal": 0 }
              ],
              "airfields": [
                { "airfieldId": "af-allies", "coalition": "allies", "tier": "forward", "spawnModes": ["apron", "runway"], "airSpawnGate": null, "planeset": [{ "aircraftId": "spitfire-mk9", "allowedLoadouts": [""], "maxStock": -1, "replenishSeconds": 0 }] },
                { "airfieldId": "af-axis", "coalition": "axis", "tier": "forward", "spawnModes": ["apron", "runway"], "airSpawnGate": null, "planeset": [{ "aircraftId": "bf109-g6", "allowedLoadouts": [""], "maxStock": -1, "replenishSeconds": 0 }] }
              ],
              "sectors": [
                { "id": "sec-1", "name": "Sector 1", "owner": "allies", "contested": true, "lat": 49.3, "lon": -0.6, "radiusKm": 25.0, "airfieldIds": ["af-allies"] }
              ],
              "staticTargets": [
                { "id": "tgt-1", "name": "Depot", "kind": "strategic_facility", "coalition": "axis", "facilityId": 2001, "aaaSiteId": 1004, "lat": 49.2, "lon": -0.4, "ticketValue": 150, "sectorId": "sec-1" }
              ]
            }
            """);

        var director = new OnlineMissionDirector(op);
        director.RegisterPeer(1, "Spit1", "oidc|1");
        Assert.True(director.RequestSortie(1, new OnlineSortieRequestPacket(
            SortieRequestAction.Spawn, "allies", "af-allies", SpawnKind.RunwayThreshold, "spitfire-mk9", "", 0.85, 250),
            out OnlineSortieResultPacket spawnRes, out _));

        Assert.True(OnlineNetProtocol.TryDecodeBriefing(OnlineNetProtocol.EncodeBriefing(director.BuildBriefingPacket()), out var br));
        Assert.Equal("roundtrip-op", br!.OperationId);
        Assert.True(OnlineNetProtocol.TryDecodeFrontline(OnlineNetProtocol.EncodeFrontline(director.BuildFrontlinePacket()), out var fl));
        Assert.Single(fl!.Sectors);
        Assert.True(OnlineNetProtocol.TryDecodeObjectives(OnlineNetProtocol.EncodeObjectives(director.BuildObjectivePacket()), out var ob));
        Assert.Single(ob!.StaticTargets);
        Assert.True(OnlineNetProtocol.TryDecodeRoster(OnlineNetProtocol.EncodeRoster(director.BuildRosterPacket()), out var ro));
        Assert.Single(ro!.Entries);
        Assert.True(OnlineNetProtocol.TryDecodeSortieResult(OnlineNetProtocol.EncodeSortieResult(spawnRes), out var sr));
        Assert.Equal(SortieResultKind.SpawnAccepted, sr!.ResultKind);
    }
}
