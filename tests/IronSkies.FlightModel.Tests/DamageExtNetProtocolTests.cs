using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.Replay;
using Xunit.Abstractions;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Verification suite for Spec 0160 §1 / ADR-0068 Pillar 5:
/// TypeAirframeDamageExt (56, &lt;= 28 B), TypeInputSystems (57, 10 B), quantized fluid-nibble dirty
/// tracking, off-Channel-0 DamageSyncScheduler relevance/coalescing/64-player bandwidth soak (&lt;= 1.5 KB/s),
/// ReplayData v9 systems recording, and strict 0 B allocation checks.
/// </summary>
public sealed class DamageExtNetProtocolTests
{
    private const double Dt = 1.0 / 240.0;
    private readonly ITestOutputHelper _output;

    public DamageExtNetProtocolTests(ITestOutputHelper output) => _output = output;

    private static AircraftDefinition Load(string id) =>
        AircraftLoader.LoadFromDirectory(Path.Combine(AppContext.BaseDirectory, "aircraft", id));

    [Fact]
    public void TypeAirframeDamage_Remains44BytesUnchanged()
    {
        Assert.Equal(29, NetProtocol.TypeAirframeDamage);
        Assert.Equal(44, NetProtocol.AirframeDamageSize);
        Assert.Equal(56, DamageExtNetProtocol.TypeAirframeDamageExt);
        Assert.Equal(28, DamageExtNetProtocol.AirframeDamageExtMaxSize);
        Assert.Equal(57, DamageExtNetProtocol.TypeInputSystems);
        Assert.Equal(10, DamageExtNetProtocol.InputSystemsSize);
        Assert.Equal(2, DamageExtNetProtocol.CoreDamageChannel);
        Assert.Equal(1, DamageExtNetProtocol.ExtDamageChannel);
    }

    [Fact]
    public void AirframeDamageExt_RoundTripsAllFiveSectionsWithin28Bytes()
    {
        AircraftDefinition b17 = Load("b17g");
        var state = AircraftState.CreateAirborne(b17, 3000.0, 95.0);
        var sim = new AircraftSimulator(b17, state);
        AirframeDamageState src = sim.AirframeDamage;

        // Populate every single section with non-trivial values.
        src.JamPart(AirframePartId.AileronL, -0.60);
        src.JamPart(AirframePartId.AileronR, 0.40);
        src.JamPart(AirframePartId.ElevatorL, -0.80);
        src.JamPart(AirframePartId.ElevatorR, 0.20);
        src.JamPart(AirframePartId.Rudder, -0.33);
        src.JamPart(AirframePartId.FlapL, 0.73);
        src.JamPart(AirframePartId.FlapR, 0.53);
        src.DamageTrimTab(0, 0.95);
        src.DamageTrimTab(2, 0.95);

        src.SetEngineThermalWear(0, 0.47);
        src.SetEngineThermalWear(1, 0.87);
        src.DamageEngineOilSite(0, pressurizedCooler: true, 0.045);
        src.DamageEngineOilSite(1, pressurizedCooler: false, 0.014);
        var rng = new DeterministicRandom(0x160_0001UL);
        src.PunctureTank(0, 4.8, selfSealing: false, incendiary: false, ref rng);
        src.PunctureTank(1, 12.0, selfSealing: false, incendiary: false, ref rng);
        src.SetZoneFuelFraction(0, 0.73);
        src.SetZoneFuelFraction(1, 0.40);
        src.SetZoneFuelFraction(2, 0.87);

        src.IgniteEngine(0, 0.27, FireClass.EngineOilFuel);
        src.IgniteEngine(1, 0.80, FireClass.PressurizedFuelLine);
        src.IgniteEngine(2, 0.47, FireClass.Tailpipe);
        src.IgniteZone(1, 0.60, FireClass.FuelTank);
        Assert.True(src.TriggerEngineExtinguisher(0)); // 2 -> 1 charge + discharging active!
        src.KnockOutCylinder(2, 3);
        src.AddWingFatigue(0, 0.39);
        src.AddWingFatigue(1, 0.17);
        src.AddFlutterFatigue(0.53);
        src.FailEquipment(EquipmentFailureFlags.CockpitSmoke);

        // Step briefly so spar/cockpit thermals warm up cleanly.
        for (int i = 0; i < 600; i++)
        {
            src.TickSystems(Dt, extinguish: false, remainingFuelKg: 1000.0);
        }

        NetAirframeDamageExt ext = NetAirframeDamageExt.PopulateFrom(7, src, sim, DamageExtNetProtocol.AllSectionsMask);
        Span<byte> wire = stackalloc byte[DamageExtNetProtocol.AirframeDamageExtMaxSize];
        int written = DamageExtNetProtocol.EncodeAirframeDamageExt(in ext, wire);
        Assert.Equal(28, written);
        Assert.True(written <= DamageExtNetProtocol.AirframeDamageExtMaxSize);

        Assert.True(DamageExtNetProtocol.TryDecodeAirframeDamageExt(wire.Slice(0, written), out NetAirframeDamageExt decoded));
        Assert.Equal((byte)7, decoded.PlayerId);
        Assert.Equal(DamageExtNetProtocol.AllSectionsMask, decoded.SectionMask);

        // Verify quantized round-trip tolerances across all 5 sections.
        Assert.InRange(decoded.GetJammedDeflection(0), -0.60 - 0.07, -0.60 + 0.07);
        Assert.InRange(decoded.GetJammedDeflection(2), -0.80 - 0.07, -0.80 + 0.07);
        Assert.True((decoded.TrimAndCableFlags & NetAirframeDamageExt.FlagTrimElevLost) != 0);
        Assert.True((decoded.TrimAndCableFlags & NetAirframeDamageExt.FlagTrimRudLost) != 0);
        Assert.Equal(0, decoded.TrimAndCableFlags & NetAirframeDamageExt.FlagTrimAilLost);

        Assert.InRange(decoded.GetTankLeakAreaCm2(1), 12.0 - 1.3, 12.0 + 1.3);
        Assert.Equal(FireClass.EngineOilFuel, decoded.GetFireClass(0));
        Assert.Equal(FireClass.PressurizedFuelLine, decoded.GetFireClass(1));
        Assert.Equal(FireClass.Tailpipe, decoded.GetFireClass(2));
        Assert.Equal(FireClass.FuelTank, decoded.GetFireClass(5)); // slot 4+1 = WingL zone
        Assert.True((decoded.ExtinguisherDischargingMask & 0x01) != 0);
        Assert.Equal((byte)1, decoded.GetExtinguisherCharges(0));
        Assert.Equal((byte)2, decoded.GetExtinguisherCharges(1));
        Assert.Equal((byte)3, decoded.GetDeadCylinders(2));
        Assert.InRange(decoded.GetWingFatigue(0), 0.39 - 0.05, 0.39 + 0.05);
        Assert.InRange(decoded.FlutterFatigue, 0.53 - 0.07, 0.53 + 0.07);

        // Apply to a remote AirframeDamageState and verify remote fields + non-clobbering by core Type 29.
        var remote = new AirframeDamageState(b17.EngineCount);
        remote.ConfigureAircraftTopology(b17, sim.HitboxLayout);
        var coreFrame = NetProtocol.NetAirframeDamage.PopulateFrom(7, src);
        coreFrame.ApplyTo(remote);
        decoded.ApplyTo(remote);

        Assert.InRange(remote.JammedDeflection(AirframePartId.AileronL), -0.67, -0.53);
        Assert.InRange(remote.JammedDeflection(AirframePartId.ElevatorL), -0.87, -0.73);
        Assert.Equal(FireClass.PressurizedFuelLine, remote.EngineFireClassAt(1));
        Assert.Equal(FireClass.Tailpipe, remote.EngineFireClassAt(2));
        Assert.Equal((byte)1, remote.EngineExtinguisherChargesAt(0));
        Assert.True((remote.EngineExtinguisherActiveMask & 0x01) != 0);
        Assert.Equal(3, remote.EngineDeadCylindersAt(2));
        Assert.InRange(remote.WingFatigue(0), 0.34, 0.44);

        // Low continuous fire intensity (0.27) replicated via Ext must NOT be clobbered to 0.65 by a subsequent core frame.
        NetAirframeDamageExt lowFireExt = decoded;
        lowFireExt.SectionMask = DamageExtNetProtocol.SectionFireAndAgent;
        lowFireExt.SetFireSlotPacked(0, DamageExtNetProtocol.PackFireSlot(FireClass.EngineOilFuel, 0.27));
        lowFireExt.ApplyTo(remote);
        double continuousBeforeCore = remote.EngineFireIntensity(0);
        Assert.InRange(continuousBeforeCore, 0.20, 0.34);
        coreFrame.ApplyTo(remote);
        Assert.Equal(continuousBeforeCore, remote.EngineFireIntensity(0), 6);
    }

    [Fact]
    public void AirframeDamageExt_SectionLengthsAndValidationRejectCorruptPackets()
    {
        Assert.Equal(4, DamageExtNetProtocol.MeasureAirframeDamageExtSize(0x00));
        Assert.Equal(9, DamageExtNetProtocol.MeasureAirframeDamageExtSize(DamageExtNetProtocol.SectionJammedControls));
        Assert.Equal(10, DamageExtNetProtocol.MeasureAirframeDamageExtSize(DamageExtNetProtocol.SectionWearAndLeaks));
        Assert.Equal(10, DamageExtNetProtocol.MeasureAirframeDamageExtSize(DamageExtNetProtocol.SectionFireAndAgent));
        Assert.Equal(7, DamageExtNetProtocol.MeasureAirframeDamageExtSize(DamageExtNetProtocol.SectionSparAndCabin));
        Assert.Equal(8, DamageExtNetProtocol.MeasureAirframeDamageExtSize(DamageExtNetProtocol.SectionTanksCylsExt));
        Assert.Equal(28, DamageExtNetProtocol.MeasureAirframeDamageExtSize(DamageExtNetProtocol.AllSectionsMask));

        Span<byte> buf = stackalloc byte[28];
        var ext = new NetAirframeDamageExt { PlayerId = 3, RevisionLo = 9, SectionMask = DamageExtNetProtocol.AllSectionsMask };
        int n = DamageExtNetProtocol.EncodeAirframeDamageExt(in ext, buf);
        Assert.Equal(28, n);

        // Truncated packet fails.
        Assert.False(DamageExtNetProtocol.TryDecodeAirframeDamageExt(buf.Slice(0, 27), out _));
        // Wrong type byte fails.
        buf[0] = 55;
        Assert.False(DamageExtNetProtocol.TryDecodeAirframeDamageExt(buf, out _));
        buf[0] = DamageExtNetProtocol.TypeAirframeDamageExt;
        // Reserved mask bit fails.
        buf[3] = 0x20 | DamageExtNetProtocol.AllSectionsMask;
        Assert.False(DamageExtNetProtocol.TryDecodeAirframeDamageExt(buf, out _));
    }

    [Fact]
    public void TypeInputSystems_RoundTrips10BytesAndRejectsBitFlips()
    {
        var input = new SystemsInputFrame(
            Sequence: 42_199u,
            FuelSelector: FuelSelectorMode.WingL,
            Crossfeed: false,
            BoostPumpMask: 0x05,
            EngineFuelShutoffMask: 0x0A,
            EngineFeatherMask: 0x03,
            EngineExtinguishMask: 0x04,
            Flags: SystemsInputFrame.FlagFeatherMaskValid | SystemsInputFrame.FlagExtinguishGeneral);

        Span<byte> wire = stackalloc byte[DamageExtNetProtocol.InputSystemsSize];
        int written = DamageExtNetProtocol.EncodeInputSystems(in input, wire);
        Assert.Equal(10, written);

        Assert.True(DamageExtNetProtocol.TryDecodeInputSystems(wire, out SystemsInputFrame decoded));
        Assert.Equal(input, decoded);

        Controls mapped = decoded.ApplyToControls(Controls.Neutral);
        Assert.Equal(FuelSelectorMode.WingL, mapped.FuelSelector);
        Assert.Equal((byte)0x05, mapped.BoostPumpMask);
        Assert.Equal((byte)0x0A, mapped.FuelShutoffMask);
        Assert.Equal((byte)0x04, mapped.EngineExtinguishMask);
        Assert.True(mapped.Extinguish);

        // Flip every byte one by one and confirm CRC-8 / validation rejects every mutation.
        Span<byte> mutated = stackalloc byte[10];
        for (int b = 0; b < 10; b++)
        {
            wire.CopyTo(mutated);
            mutated[b] ^= 0x01;
            Assert.False(DamageExtNetProtocol.TryDecodeInputSystems(mutated, out _));
        }
    }

    [Fact]
    public void ReplayData_RoundTripsSystemsControls_WithoutBreakingLegacyVersions()
    {
        AircraftDefinition def = AircraftDefinition.TrainingAircraft;
        var sysReplay = new ReplayData
        {
            AircraftId = def.Id,
            InitialState = AircraftState.CreateAirborne(def, 1200.0, 110.0),
            Frames =
            [
                new Controls(Throttle: 0.7, FuelSelector: FuelSelectorMode.WingL, FuelShutoffMask: 0x02, BoostPumpMask: 0x05, EngineExtinguishMask: 0x01),
                new Controls(Throttle: 0.5, FuelSelector: FuelSelectorMode.Crossfeed, FuelShutoffMask: 0x00, BoostPumpMask: 0x07, EngineExtinguishMask: 0x00),
            ],
        };

        byte[] encoded = ReplayCodec.Encode(sysReplay);
        Assert.Equal(9, encoded[4]);
        Assert.True(ReplayCodec.TryDecode(encoded, out ReplayData? decoded));
        Assert.NotNull(decoded);
        Assert.Equal(2, decoded!.Frames.Length);
        Assert.Equal(FuelSelectorMode.WingL, decoded.Frames[0].FuelSelector);
        Assert.Equal((byte)0x02, decoded.Frames[0].FuelShutoffMask);
        Assert.Equal((byte)0x05, decoded.Frames[0].BoostPumpMask);
        Assert.Equal((byte)0x01, decoded.Frames[0].EngineExtinguishMask);
        Assert.Equal(FuelSelectorMode.Crossfeed, decoded.Frames[1].FuelSelector);
        Assert.False(ReplayCodec.TryDecode(encoded[..^1], out _));

        // Legacy default systems controls keep exact v3 encoding.
        var legacyReplay = new ReplayData
        {
            AircraftId = def.Id,
            InitialState = AircraftState.CreateAirborne(def, 1200.0, 110.0),
            Frames = [new Controls(Throttle: 0.7)],
        };
        byte[] legacyBytes = ReplayCodec.Encode(legacyReplay);
        Assert.Equal(3, legacyBytes[4]);
    }

    [Fact]
    public void FluidNibbleDirtyTracking_BumpsRevisionAndArrivesOnRemoteWithin2Seconds()
    {
        AircraftDefinition spit = Load("spitfire-mk9");
        var sim = new AircraftSimulator(spit, AircraftState.CreateAirborne(spit, 1500.0, 115.0));
        AirframeDamageState serverAf = sim.AirframeDamage;
        serverAf.DamageEngineCoolantSite(0, CoolantBreachType.Radiator, 0.045); // drops 1/15 every ~1.48 s
        serverAf.DamageEngineOilSite(0, pressurizedCooler: true, 0.035);

        var remoteAf = new AirframeDamageState(spit.EngineCount);
        remoteAf.ConfigureAircraftTopology(spit, sim.HitboxLayout);

        var scheduler = new DamageSyncScheduler();
        var sources = new DamageSyncSource[1];
        var recipients = new DamageSyncRecipient[]
        {
            new() { PeerId = 200L, PlayerId = 2, Position = new Vec3(4_500.0, 0.0, 1500.0) },
        };

        var coreDecode = new NetProtocol.NetAirframeDamage();
        int ch0Count = 0;
        double lastNibbleDropTime = -1.0;
        double maxSyncLatencySec = 0.0;
        int nibbleDropsObserved = 0;
        int prevServerCoolantNibble = (int)(serverAf.EngineCoolantAt(0) * 15.0 + 0.5);

        DamageSyncPacketSink sink = (_, channel, reliable, payload) =>
        {
            if (channel == 0) ch0Count++;
            if (payload[0] == NetProtocol.TypeAirframeDamage)
            {
                Assert.Equal(DamageExtNetProtocol.CoreDamageChannel, channel);
                Assert.True(reliable);
                Assert.True(NetProtocol.TryDecodeAirframeDamage(payload, coreDecode));
                coreDecode.ApplyTo(remoteAf);
            }
            else if (payload[0] == DamageExtNetProtocol.TypeAirframeDamageExt)
            {
                Assert.Equal(DamageExtNetProtocol.ExtDamageChannel, channel);
                Assert.False(reliable);
                Assert.True(DamageExtNetProtocol.TryDecodeAirframeDamageExt(payload, out NetAirframeDamageExt ext));
                ext.ApplyTo(remoteAf);
            }
        };

        // Simulate 10 seconds at 30 Hz server ticks (8 x 240 Hz substeps per tick).
        for (int tick = 0; tick < 300; tick++)
        {
            double nowSec = tick / 30.0;
            for (int sub = 0; sub < 8; sub++)
            {
                serverAf.TickSystems(Dt, extinguish: false, remainingFuelKg: 300.0);
            }

            int curNibble = (int)(serverAf.EngineCoolantAt(0) * 15.0 + 0.5);
            if (curNibble < prevServerCoolantNibble)
            {
                prevServerCoolantNibble = curNibble;
                lastNibbleDropTime = nowSec;
                nibbleDropsObserved++;
            }

            sources[0] = new DamageSyncSource
            {
                PlayerId = 1,
                Position = new Vec3(0.0, 0.0, 1500.0),
                State = serverAf,
                Simulator = sim,
            };
            scheduler.Tick(nowSec, sources, recipients, sink);

            int remoteNibble = (int)(remoteAf.EngineCoolantAt(0) * 15.0 + 0.5);
            if (lastNibbleDropTime >= 0.0 && remoteNibble == curNibble)
            {
                double latency = nowSec - lastNibbleDropTime;
                if (latency > maxSyncLatencySec) maxSyncLatencySec = latency;
                lastNibbleDropTime = -1.0;
            }
        }

        _output.WriteLine(
            $"Fluid-nibble sync: drops={nibbleDropsObserved}, maxLatency={maxSyncLatencySec:F3}s, " +
            $"serverCoolant={serverAf.EngineCoolantAt(0):F3}, remoteCoolant={remoteAf.EngineCoolantAt(0):F3}");
        Assert.Equal(0, ch0Count);
        Assert.True(nibbleDropsObserved >= 5, $"Expected >= 5 coolant nibble drops over 10s, got {nibbleDropsObserved}");
        Assert.True(maxSyncLatencySec <= 2.0, $"Fluid nibble sync exceeded 2.0 s ({maxSyncLatencySec:F3}s)");
        Assert.True(System.Math.Abs(serverAf.EngineCoolantAt(0) - remoteAf.EngineCoolantAt(0)) <= 1.0 / 15.0 + 1e-6);
    }

    [Fact]
    public void DamageSyncScheduler_64PlayerCombatSoak_ZeroCh0AndWithin1500BytesPerSecond()
    {
        const int playerCount = 64;
        const int totalTicks = 300; // 10 s at 30 Hz
        var scheduler = new DamageSyncScheduler();
        var states = new AirframeDamageState[playerCount];
        var positions = new Vec3[playerCount];
        var sources = new DamageSyncSource[playerCount];
        var recipients = new DamageSyncRecipient[playerCount];

        // Arrange 64 players:
        // - Player 1 (index 0): recipient at origin, actively damaged.
        // - Players 2..7 (6 peers): intense dogfight < 3 km, burning + leaking + jammed.
        // - Players 8..13 (6 peers): combat 3-8 km, leaking + burning.
        // - Players 14..23 (10 peers): damaged 8-15 km (core only, 0 Hz ext).
        // - Players 24..64 (41 peers): > 16 km (culled completely for player 1).
        for (int i = 0; i < playerCount; i++)
        {
            states[i] = new AirframeDamageState(1);
            byte id = (byte)(i + 1);
            if (i == 0)
            {
                positions[i] = new Vec3(0.0, 0.0, 2000.0);
            }
            else if (i <= 6)
            {
                double ang = (i - 1) * DeterministicMath.TwoPi / 6.0;
                positions[i] = new Vec3(1_500.0 * DeterministicMath.Cos(ang), 1_500.0 * DeterministicMath.Sin(ang), 2000.0);
            }
            else if (i <= 12)
            {
                double ang = (i - 7) * DeterministicMath.TwoPi / 6.0;
                positions[i] = new Vec3(5_500.0 * DeterministicMath.Cos(ang), 5_500.0 * DeterministicMath.Sin(ang), 2000.0);
            }
            else if (i <= 22)
            {
                double ang = (i - 13) * DeterministicMath.TwoPi / 10.0;
                positions[i] = new Vec3(11_500.0 * DeterministicMath.Cos(ang), 11_500.0 * DeterministicMath.Sin(ang), 2000.0);
            }
            else
            {
                // Spread distant clusters well beyond 15 km from origin and from each other.
                int cluster = (i - 23) / 4;
                positions[i] = new Vec3(30_000.0 + cluster * 20_000.0, (i % 4) * 5_000.0, 2000.0);
            }

            if (i <= 22)
            {
                states[i].DamageEngineCoolantSite(0, CoolantBreachType.Radiator, 0.030);
                states[i].DamageEngineOilSite(0, pressurizedCooler: true, 0.025);
                states[i].IgniteEngine(0, 0.55, FireClass.EngineOilFuel);
                states[i].JamPart(AirframePartId.AileronL, 0.45);
            }

            recipients[i] = new DamageSyncRecipient { PeerId = 1000L + i, PlayerId = id, Position = positions[i] };
        }

        long ch0Packets = 0;
        long coreWrongChannel = 0;
        long extWrongChannel = 0;
        long peer1OutOfRangeExt = 0;
        long peer1OutOfRangeCore = 0;
        var bytesByPeer = new long[playerCount];
        var extCountForPeer1BySource = new int[playerCount + 1];

        DamageSyncPacketSink sink = (peerId, channel, reliable, payload) =>
        {
            int idx = (int)(peerId - 1000L);
            bytesByPeer[idx] += payload.Length;
            if (channel == 0) ch0Packets++;
            if (payload[0] == NetProtocol.TypeAirframeDamage)
            {
                if (channel != DamageExtNetProtocol.CoreDamageChannel || !reliable) coreWrongChannel++;
                if (idx == 0 && payload[1] > 23) peer1OutOfRangeCore++;
            }
            else if (payload[0] == DamageExtNetProtocol.TypeAirframeDamageExt)
            {
                if (channel != DamageExtNetProtocol.ExtDamageChannel || reliable) extWrongChannel++;
                if (idx == 0)
                {
                    byte srcId = payload[1];
                    extCountForPeer1BySource[srcId]++;
                    if (srcId > 13) peer1OutOfRangeExt++;
                }
            }
        };

        for (int tick = 0; tick < totalTicks; tick++)
        {
            double nowSec = tick / 30.0;
            for (int i = 0; i < playerCount; i++)
            {
                if (i <= 22)
                {
                    states[i].TickSystems(1.0 / 30.0, extinguish: false, remainingFuelKg: 300.0);
                    states[i].SetEngineThermalWear(0, DeterministicMath.Clamp(nowSec / 12.0, 0.0, 1.0));
                }
                sources[i] = new DamageSyncSource
                {
                    PlayerId = (byte)(i + 1),
                    Position = positions[i],
                    State = states[i],
                };
            }
            scheduler.Tick(nowSec, sources, recipients, sink);
        }

        double peer1Bps = bytesByPeer[0] / 10.0;
        double maxPeerBps = 0.0;
        for (int i = 0; i < playerCount; i++)
        {
            double bps = bytesByPeer[i] / 10.0;
            if (bps > maxPeerBps) maxPeerBps = bps;
        }

        _output.WriteLine(
            $"64-player combat soak (10 s): peer1={peer1Bps:F1} B/s, maxPeer={maxPeerBps:F1} B/s, " +
            $"ch0={ch0Packets}, selfExt={extCountForPeer1BySource[1]}/10s, nearExt={extCountForPeer1BySource[2]}/10s, farExt={extCountForPeer1BySource[8]}/10s");

        Assert.Equal(0L, ch0Packets);
        Assert.Equal(0L, coreWrongChannel);
        Assert.Equal(0L, extWrongChannel);
        Assert.Equal(0L, peer1OutOfRangeCore);
        Assert.Equal(0L, peer1OutOfRangeExt);
        Assert.True(peer1Bps <= 1500.0, $"Peer 1 bandwidth {peer1Bps:F1} B/s exceeded 1500 B/s budget");
        Assert.True(maxPeerBps <= 1500.0, $"Max peer bandwidth {maxPeerBps:F1} B/s exceeded 1500 B/s budget");
        Assert.True(extCountForPeer1BySource[1] <= 41, $"Self ext rate exceeded 4 Hz ({extCountForPeer1BySource[1]}/10s)");
        Assert.True(extCountForPeer1BySource[2] <= 21, $"<3 km ext rate exceeded 2 Hz ({extCountForPeer1BySource[2]}/10s)");
        Assert.True(extCountForPeer1BySource[8] <= 11, $"3-8 km ext rate exceeded 1 Hz ({extCountForPeer1BySource[8]}/10s)");
    }

    [Fact]
    public void DamageSyncScheduler_JoinAndRadiusEntryTriggerCatchUp()
    {
        var scheduler = new DamageSyncScheduler();
        var srcAf = new AirframeDamageState(1);
        srcAf.DetachPart(AirframePartId.WingOuterL);
        srcAf.JamPart(AirframePartId.AileronR, 0.60);

        var sources = new DamageSyncSource[]
        {
            new() { PlayerId = 1, Position = new Vec3(20_000.0, 0.0, 2000.0), State = srcAf },
        };
        var recipients = new DamageSyncRecipient[]
        {
            new() { PeerId = 500L, PlayerId = 2, Position = new Vec3(0.0, 0.0, 2000.0) },
        };

        int coreSent = 0;
        int extSent = 0;
        DamageSyncPacketSink sink = (_, channel, _, payload) =>
        {
            Assert.NotEqual(0, channel);
            if (payload[0] == NetProtocol.TypeAirframeDamage) coreSent++;
            if (payload[0] == DamageExtNetProtocol.TypeAirframeDamageExt) extSent++;
        };

        // Outside 15 km -> nothing sent.
        scheduler.Tick(0.0, sources, recipients, sink);
        Assert.Equal(0, coreSent);
        Assert.Equal(0, extSent);

        // Fly into 5 km -> immediate catch-up of core (Ch2) + ext (Ch1)!
        sources[0] = new DamageSyncSource { PlayerId = 1, Position = new Vec3(5_000.0, 0.0, 2000.0), State = srcAf };
        scheduler.Tick(0.1, sources, recipients, sink);
        Assert.Equal(1, coreSent);
        Assert.Equal(1, extSent);

        // Newly joined peer at 4 km gets immediate catch-up via SendJoinCatchUp.
        int joinCore = 0, joinExt = 0;
        scheduler.SendJoinCatchUp(999L, 3, new Vec3(1_000.0, 0.0, 2000.0), 0.2, sources, (_, channel, _, payload) =>
        {
            Assert.NotEqual(0, channel);
            if (payload[0] == NetProtocol.TypeAirframeDamage) joinCore++;
            if (payload[0] == DamageExtNetProtocol.TypeAirframeDamageExt) joinExt++;
        });
        Assert.Equal(1, joinCore);
        Assert.Equal(1, joinExt);
    }

    [Fact]
    public void DamageExtNetProtocol_AndScheduler_AllocateZeroBytes()
    {
        var af = new AirframeDamageState(2);
        af.JamPart(AirframePartId.AileronL, 0.50);
        af.DamageEngineCoolantSite(0, CoolantBreachType.Radiator, 0.03);
        af.IgniteEngine(0, 0.45, FireClass.EngineOilFuel);
        var remote = new AirframeDamageState(2);

        byte[] extBuf = new byte[DamageExtNetProtocol.AirframeDamageExtMaxSize];
        byte[] sysBuf = new byte[DamageExtNetProtocol.InputSystemsSize];
        var sysFrame = new SystemsInputFrame(10u, FuelSelectorMode.Main, false, 0x05, 0x01, 0x02, 0x01, 0);

        var scheduler = new DamageSyncScheduler();
        var sources = new DamageSyncSource[]
        {
            new() { PlayerId = 1, Position = Vec3.Zero, State = af },
        };
        var recipients = new DamageSyncRecipient[]
        {
            new() { PeerId = 1L, PlayerId = 1, Position = Vec3.Zero },
            new() { PeerId = 2L, PlayerId = 2, Position = new Vec3(1_200.0, 0.0, 0.0) },
        };
        int sinkCount = 0;
        DamageSyncPacketSink sink = (_, _, _, _) => sinkCount++;

        double t = 1.0;
        long bytes = AllocationProbe.MinAllocatedBytes(() =>
        {
            NetAirframeDamageExt ext = NetAirframeDamageExt.PopulateFrom(1, af);
            int n = DamageExtNetProtocol.EncodeAirframeDamageExt(in ext, extBuf);
            DamageExtNetProtocol.TryDecodeAirframeDamageExt(extBuf.AsSpan(0, n), out NetAirframeDamageExt dec);
            dec.ApplyTo(remote);

            DamageExtNetProtocol.EncodeInputSystems(in sysFrame, sysBuf);
            DamageExtNetProtocol.TryDecodeInputSystems(sysBuf, out _);

            af.TickSystems(Dt, extinguish: false, remainingFuelKg: 300.0);
            t += 0.30;
            scheduler.Tick(t, sources, recipients, sink);
        });

        Assert.Equal(0L, bytes);
        Assert.True(sinkCount >= 0);
    }

    [Fact]
    public void ApplyExtWireState_CoolsRemoteCockpitTempBackToAmbientWhenNibbleClears()
    {
        var remote = new AirframeDamageState(1) { AmbientTempC = 14.0 };
        var hot = new NetAirframeDamageExt
        {
            PlayerId = 2,
            RevisionLo = 1,
            SectionMask = DamageExtNetProtocol.SectionSparAndCabin,
            CockpitSmokeHeatNibble = 10,
        };
        Span<byte> wire = stackalloc byte[DamageExtNetProtocol.AirframeDamageExtMaxSize];
        int nHot = DamageExtNetProtocol.EncodeAirframeDamageExt(in hot, wire);
        Assert.True(DamageExtNetProtocol.TryDecodeAirframeDamageExt(wire[..nHot], out NetAirframeDamageExt decHot));
        decHot.ApplyTo(remote);
        Assert.True(remote.CockpitTemperatureC > 100.0, $"Expected heated remote cockpit, got {remote.CockpitTemperatureC:F1} C");

        var cooled = new NetAirframeDamageExt
        {
            PlayerId = 2,
            RevisionLo = 2,
            SectionMask = DamageExtNetProtocol.SectionSparAndCabin,
            CockpitSmokeHeatNibble = 0,
        };
        int nCool = DamageExtNetProtocol.EncodeAirframeDamageExt(in cooled, wire);
        Assert.True(DamageExtNetProtocol.TryDecodeAirframeDamageExt(wire[..nCool], out NetAirframeDamageExt decCool));
        decCool.ApplyTo(remote);
        Assert.Equal(14.0, remote.CockpitTemperatureC, 6);
    }
}
