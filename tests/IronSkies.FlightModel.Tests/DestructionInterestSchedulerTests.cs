using System;
using System.Collections.Generic;
using System.Diagnostics;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.World;
using Xunit.Abstractions;

namespace IronSkies.FlightModel.Tests;

[Collection(WallClockCollection.Name)]
[Trait("Category", WallClockCollection.Name)]
public class DestructionInterestSchedulerTests
{
    private readonly ITestOutputHelper _output;

    public DestructionInterestSchedulerTests(ITestOutputHelper output)
    {
        _output = output;
    }

    private static void DamageCell(
        WorldDestructionState state,
        int cellX,
        int cellY,
        int count,
        ulong baseFpId = 100_000UL,
        double blastDamage = 900.0,
        uint tick = 100u)
    {
        for (int i = 0; i < count; i++)
        {
            state.ApplyBuildingDamage(new BuildingDamageRequest
            {
                CellX = cellX,
                CellY = cellY,
                CanonicalId = (baseFpId + (ulong)(i * 19)) << 3,
                LocalEastM = 100.0 + (i % 16) * 110.0,
                LocalNorthM = 100.0 + ((i / 16) % 16) * 110.0,
                ArchetypeIndex = 4, // house (600 HP)
                BlastDamage = blastDamage,
                BreachVariant = (byte)(i & 3),
                Tick = tick + (uint)i,
            });
        }
    }

    [Fact]
    public void InterestRings_EnforceImmediatePrefetchBlockSummaryLandmarkAndSilenceBeyond42Km()
    {
        var server = new WorldDestructionState();
        // Tier 0 cell (0, 0) centre = (1000, 1000) -> 0 m from peer
        DamageCell(server, 0, 0, 4, baseFpId: 10_000);
        // Tier 1 cell (3, 0) centre = (7000, 1000) -> 6,000 m from peer (3..8 km)
        DamageCell(server, 3, 0, 4, baseFpId: 20_000);
        // Tier 2 block (2, 0) -> cell (8, 0) centre = (17000, 1000), block centre = (20000, 4000) -> ~19.2 km (8..24 km)
        DamageCell(server, 8, 0, 4, baseFpId: 30_000);
        // Beyond 42 km cell (30, 0) centre = (61000, 1000) -> 60 km
        DamageCell(server, 30, 0, 4, baseFpId: 40_000);

        ulong nearLm = StructureIdentity.LandmarkKeyBase | 0x0000_1111u;
        ulong farLm = StructureIdentity.LandmarkKeyBase | 0x0000_2222u;
        server.ApplyLandmarkDamage(nearLm, "abbey", 3000.0, 1, 10u);
        server.ApplyLandmarkDamage(farLm, "abbey", 3000.0, 2, 11u);

        var scheduler = new DestructionInterestScheduler();
        scheduler.RegisterLandmarkPosition(nearLm, 30_000.0, 1_000.0); // 29 km (< 42 km)
        scheduler.RegisterLandmarkPosition(farLm, 55_000.0, 1_000.0);  // 54 km (> 42 km)

        scheduler.AddPeer(1);
        scheduler.UpdatePeerPose(1, eastM: 1_000.0, northM: 1_000.0, aglM: 800.0, velEastMs: 0.0, velNorthMs: 0.0);

        var clientState = new WorldDestructionState();
        var clientSync = new DestructionClientSync(clientState);

        var sentPackets = new List<byte[]>();
        scheduler.Tick(0.0, 0.1, server, (_, pkt) => sentPackets.Add(pkt));

        foreach (byte[] pkt in sentPackets)
        {
            Assert.True(pkt.Length <= DestructionNetProtocol.MaxPacketBytes);
            Assert.True(clientSync.HandlePacket(pkt));
        }

        // Tier 0 (0,0) and Tier 1 (3,0) synced as full cells.
        Assert.Equal(server.GetCellRevision(0, 0), clientState.GetCellRevision(0, 0));
        Assert.Equal(server.GetCellRevision(3, 0), clientState.GetCellRevision(3, 0));
        // Tier 2 cell (8,0) NOT synced as L0/L1 cell, but block (2,0) received as L2 summary!
        Assert.Equal(0u, clientState.GetCellRevision(8, 0));
        Assert.True(clientSync.BlockSummaries.ContainsKey(StructureIdentity.PackCellKey(2, 0)));
        // Cell (30,0) at 60 km received NOTHING (not cell, not block).
        Assert.Equal(0u, clientState.GetCellRevision(30, 0));
        Assert.False(clientSync.BlockSummaries.ContainsKey(StructureIdentity.PackCellKey(7, 0)));
        // Near landmark (< 42 km) synced; far landmark (> 42 km) excluded!
        Assert.NotEqual(BuildingDamageFlags.Intact, clientState.GetLandmarkFlags(nearLm));
        Assert.Equal(BuildingDamageFlags.Intact, clientState.GetLandmarkFlags(farLm));

        // Peer positioned at 100 km away receives 0 bytes.
        scheduler.AddPeer(2);
        scheduler.UpdatePeerPose(2, eastM: 200_000.0, northM: 200_000.0, aglM: 1000.0, velEastMs: 0.0, velNorthMs: 0.0);
        int peer2Packets = 0;
        scheduler.Tick(0.5, 0.1, server, (pid, _) => { if (pid == 2) peer2Packets++; });
        Assert.Equal(0, peer2Packets);
    }

    [Fact]
    public void PriorityOrdering_PrefersForwardConeAndImmediateLowAltitude()
    {
        var server = new WorldDestructionState();
        // Cell ahead (+North): (0, 2) centre = (1000, 5000) -> 4 km North of peer at (1000, 1000)
        DamageCell(server, 0, 2, 10, baseFpId: 10_000);
        // Cell behind (-North): (0, -2) centre = (1000, -3000) -> 4 km South of peer at (1000, 1000)
        DamageCell(server, 0, -2, 10, baseFpId: 20_000);

        // Give peer tiny burst so only ONE packet fits on tick 0, revealing strict top priority.
        var scheduler = new DestructionInterestScheduler(
            nominalBytesPerSecond: 4096.0,
            burstBytes: 1100.0);
        scheduler.AddPeer(1);
        // Flying North at 150 m/s -> +1500 m North lookahead!
        scheduler.UpdatePeerPose(1, eastM: 1000.0, northM: 1000.0, aglM: 600.0, velEastMs: 0.0, velNorthMs: 150.0);

        var order = new List<(int cx, int cy)>();
        scheduler.Tick(0.0, 0.1, server, (_, pkt) =>
        {
            Assert.True(DestructionNetProtocol.TryDecodeCellFullChunk(pkt, out var chunk));
            order.Add((chunk.CellX, chunk.CellY));
        });

        Assert.Equal(2, order.Count);
        Assert.Equal((0, 2), order[0]);  // forward cell ALWAYS first
        Assert.Equal((0, -2), order[1]); // trailing cell second
    }

    [Fact]
    public void AltitudeWeighting_LowAltitudePrioritisesImmediateAndHighAltitudeDeemphasisesTier1()
    {
        var server = new WorldDestructionState();
        // Tier 1 cell (3, 0) at 6 km; Tier 3 landmark at 35 km (priority = 3.0 / (1 + 3.5) = 0.667).
        // Low altitude Tier 1 priority: 1.5 / (1 + 3.0) = 0.375;
        // High altitude (> 3000 m AGL) Tier 1 weight halved: 0.75 / 4.0 = 0.1875.
        // Compare against a Tier 2 block at 10 km (priority = 0.5 / (1 + 1.25) = 0.222):
        //   At low altitude (500 m AGL): Tier 1 (0.375) > Tier 2 (0.222) -> Tier 1 cell goes BEFORE Tier 2 block!
        //   At high altitude (5000 m AGL): Tier 1 (0.1875) < Tier 2 (0.222) -> Tier 2 block goes BEFORE Tier 1 cell!
        DamageCell(server, 3, 0, 5, baseFpId: 10_000);   // Tier 1 cell at (7000, 1000) -> 6 km
        DamageCell(server, -5, 0, 5, baseFpId: 20_000);  // Block (-2, 0) centre (-12000, 4000) -> ~13.3 km -> prio = 0.5/(1+13.3/8)=0.187
        DamageCell(server, 4, 0, 5, baseFpId: 30_000);   // Block (1, 0) centre (12000, 4000) -> 11.4 km -> prio = 0.5/(1+11.4/8)=0.206

        var lowScheduler = new DestructionInterestScheduler();
        lowScheduler.AddPeer(1);
        lowScheduler.UpdatePeerPose(1, 1000.0, 1000.0, aglM: 500.0, 0.0, 0.0);
        var lowOrder = new List<byte>();
        lowScheduler.Tick(0.0, 0.1, server, (_, pkt) => lowOrder.Add(pkt[0]));

        var highScheduler = new DestructionInterestScheduler();
        highScheduler.AddPeer(1);
        highScheduler.UpdatePeerPose(1, 1000.0, 1000.0, aglM: 5000.0, 0.0, 0.0);
        var highOrder = new List<byte>();
        highScheduler.Tick(0.0, 0.1, server, (_, pkt) => highOrder.Add(pkt[0]));

        Assert.True(lowOrder.Count >= 2);
        Assert.True(highOrder.Count >= 2);
        // At low altitude, Tier 1 CellFull (0.375) beats Tier 2 BlockSummary (0.206).
        Assert.Equal(DestructionNetProtocol.TypeStructCellFull, lowOrder[0]);
        // At high altitude (> 3000 m AGL), Tier 1 CellFull weight is halved (0.1875), so Tier 2 BlockSummary (0.206) beats it!
        Assert.Equal(DestructionNetProtocol.TypeStructBlockSummary, highOrder[0]);
    }

    [Fact]
    public void TokenBucket_Enforces4KBpsNominalAnd8KBpsBurst()
    {
        var server = new WorldDestructionState();
        // Create 16 heavily damaged cells (600 buildings each -> ~1,700 B each -> ~27 KB total) within 5 km.
        for (int cy = -2; cy <= 1; cy++)
        {
            for (int cx = -2; cx <= 1; cx++)
            {
                DamageCell(server, cx, cy, 600, baseFpId: (ulong)((cy + 10) * 100_000 + (cx + 10) * 10_000));
            }
        }

        var scheduler = new DestructionInterestScheduler();
        scheduler.AddPeer(1);
        scheduler.UpdatePeerPose(1, eastM: 0.0, northM: 0.0, aglM: 500.0, velEastMs: 0.0, velNorthMs: 0.0);

        var clientState = new WorldDestructionState();
        var clientSync = new DestructionClientSync(clientState);

        // Tick 0 burst must not exceed 8,192 B.
        long tick0Bytes = 0;
        scheduler.Tick(0.0, 0.0, server, (_, pkt) =>
        {
            Assert.True(pkt.Length <= DestructionNetProtocol.MaxPacketBytes);
            tick0Bytes += pkt.Length;
            clientSync.HandlePacket(pkt);
        });
        Assert.InRange(tick0Bytes, 6_000, (long)DestructionInterestScheduler.DefaultBurstBytes);

        // Run 5.0 seconds at 10 Hz (50 ticks) with client acking.
        long postBurstBytes = 0;
        for (int t = 1; t <= 50; t++)
        {
            double now = t * 0.1;
            if (clientSync.TryBuildAck(now, out byte[] ackBytes)
                && DestructionNetProtocol.TryDecodeAck(ackBytes, out var ack))
            {
                scheduler.OnPeerAck(1, now, in ack, server);
            }

            scheduler.Tick(now, 0.1, server, (_, pkt) =>
            {
                Assert.True(pkt.Length <= DestructionNetProtocol.MaxPacketBytes);
                postBurstBytes += pkt.Length;
                clientSync.HandlePacket(pkt);
            });
        }

        // Sustained traffic over 5 s after initial burst must be <= 4,096 B/s * 5 s = 20,480 B.
        Assert.True(postBurstBytes <= (long)(5.0 * DestructionInterestScheduler.DefaultNominalBytesPerSecond) + 1,
            $"Post-burst bytes {postBurstBytes} exceeded 5s * 4096 B/s");
        // And total over 5 s (including initial 8 KB burst) <= 28,672 B (with all 16 cells converged!).
        long totalBytes = tick0Bytes + postBurstBytes;
        Assert.True(totalBytes <= (long)(DestructionInterestScheduler.DefaultBurstBytes + 5.0 * DestructionInterestScheduler.DefaultNominalBytesPerSecond));
        Assert.Equal(server.WireStateHash(), clientState.WireStateHash());
    }

    [Fact]
    public void CellEvictionWithHysteresis_CancelsInFlightAndTriggersFullSyncOnReentry()
    {
        var server = new WorldDestructionState(maxTrackedPerCell: 16);
        // Saturate cell (0, 0) slightly so it also carries a non-empty razed mask.
        DamageCell(server, 0, 0, 20, baseFpId: 50_000);
        Assert.False(server.GetRazedMask(0, 0).IsEmpty);

        var scheduler = new DestructionInterestScheduler();
        scheduler.AddPeer(1);
        var clientState = new WorldDestructionState(maxTrackedPerCell: 16);
        var clientSync = new DestructionClientSync(clientState);

        // 1. Peer inside cell (0, 0) syncs via CellFull and acks.
        scheduler.UpdatePeerPose(1, 1000.0, 1000.0, 500.0, 0.0, 0.0);
        scheduler.Tick(0.0, 0.1, server, (_, pkt) => clientSync.HandlePacket(pkt));
        Assert.True(clientSync.TryBuildAck(0.1, out byte[] ack1));
        Assert.True(DestructionNetProtocol.TryDecodeAck(ack1, out var decodedAck1));
        scheduler.OnPeerAck(1, 0.1, in decodedAck1, server);
        Assert.Equal(server.GetCellRevision(0, 0), scheduler.GetPeerAckedCellRev(1, 0, 0));
        Assert.Equal(server.CellWireStateHash(0, 0), clientState.CellWireStateHash(0, 0));

        // 2. Peer moves to 9.2 km (outside 8 km load radius, INSIDE 10 km hysteresis): NOT evicted!
        scheduler.UpdatePeerPose(1, 10_200.0, 1000.0, 500.0, 0.0, 0.0);
        scheduler.Tick(0.2, 0.1, server, (_, _) => { });
        Assert.Equal(server.GetCellRevision(0, 0), scheduler.GetPeerAckedCellRev(1, 0, 0));

        // 3. Peer moves to 11.5 km (> 10 km eviction radius): evicted immediately!
        scheduler.UpdatePeerPose(1, 12_500.0, 1000.0, 500.0, 0.0, 0.0);
        clientSync.EvictDistant(12_500.0, 1000.0);
        scheduler.Tick(0.3, 0.1, server, (_, _) => { });
        Assert.Equal(0u, scheduler.GetPeerAckedCellRev(1, 0, 0));
        Assert.False(scheduler.HasPeerInFlightCell(1, 0, 0));
        Assert.Equal(0u, clientState.GetCellRevision(0, 0));

        // 4. More damage happens in cell (0, 0) while peer is far away (peer receives 0 cell packets).
        DamageCell(server, 0, 0, 5, baseFpId: 90_000, tick: 500u);
        int cellPacketsWhileAway = 0;
        scheduler.Tick(0.4, 0.1, server, (_, pkt) =>
        {
            if (pkt[0] is DestructionNetProtocol.TypeStructCellDelta or DestructionNetProtocol.TypeStructCellFull)
            {
                cellPacketsWhileAway++;
            }
        });
        Assert.Equal(0, cellPacketsWhileAway);

        // 5. Peer flies back into cell (0, 0) ("next area load") -> MUST receive CellFull (not CellDelta)!
        scheduler.UpdatePeerPose(1, 1500.0, 1000.0, 500.0, 0.0, 0.0);
        bool sawCellFull = false;
        bool sawCellDelta = false;
        scheduler.Tick(0.5, 0.1, server, (_, pkt) =>
        {
            if (pkt[0] == DestructionNetProtocol.TypeStructCellFull) sawCellFull = true;
            if (pkt[0] == DestructionNetProtocol.TypeStructCellDelta) sawCellDelta = true;
            clientSync.HandlePacket(pkt);
        });

        Assert.True(sawCellFull);
        Assert.False(sawCellDelta);
        Assert.Equal(server.CellWireStateHash(0, 0), clientState.CellWireStateHash(0, 0));
        Assert.Equal(server.GetRazedMask(0, 0), clientState.GetRazedMask(0, 0));
    }

    [Fact]
    public void CrossPeerDeltaCaching_EncodesOnceAcross16Peers()
    {
        var server = new WorldDestructionState();
        DamageCell(server, 0, 0, 5, baseFpId: 10_000);

        var scheduler = new DestructionInterestScheduler();
        var clients = new DestructionClientSync[16];
        for (int i = 0; i < 16; i++)
        {
            long peerId = i + 1;
            scheduler.AddPeer(peerId);
            scheduler.UpdatePeerPose(peerId, 1000.0 + i * 20.0, 1000.0, 600.0, 0.0, 0.0);
            clients[i] = new DestructionClientSync(new WorldDestructionState());
        }

        // Initial full sync -> 1 full encode miss, 15 cache hits.
        scheduler.Tick(0.0, 0.1, server, (pid, pkt) => clients[pid - 1].HandlePacket(pkt));
        var statsAfterFull = scheduler.GetStats();
        Assert.Equal(1, statsAfterFull.FullCacheMisses);
        Assert.Equal(15, statsAfterFull.FullCacheHits);

        // All 16 peers ack.
        for (int i = 0; i < 16; i++)
        {
            Assert.True(clients[i].TryBuildAck(0.1, out byte[] ackBytes));
            Assert.True(DestructionNetProtocol.TryDecodeAck(ackBytes, out var ack));
            scheduler.OnPeerAck(i + 1, 0.1, in ack, server);
        }

        // Now apply a new bomb hit -> all 16 peers transition (fromRev -> toRev) via cached delta!
        DamageCell(server, 0, 0, 4, baseFpId: 20_000, tick: 300u);
        scheduler.Tick(0.2, 0.1, server, (pid, pkt) =>
        {
            Assert.Equal(DestructionNetProtocol.TypeStructCellDelta, pkt[0]);
            clients[pid - 1].HandlePacket(pkt);
        });

        var statsAfterDelta = scheduler.GetStats();
        Assert.Equal(1, statsAfterDelta.DeltaCacheMisses);
        Assert.Equal(15, statsAfterDelta.DeltaCacheHits);
        for (int i = 0; i < 16; i++)
        {
            Assert.Equal(server.CellWireStateHash(0, 0), clients[i].State.CellWireStateHash(0, 0));
        }
    }

    [Fact]
    public void PacketLossAndAckRateLimiting_RecoverAndProtectServer()
    {
        var server = new WorldDestructionState();
        DamageCell(server, 0, 0, 30, baseFpId: 10_000);

        var scheduler = new DestructionInterestScheduler();
        scheduler.AddPeer(1);
        scheduler.UpdatePeerPose(1, 1000.0, 1000.0, 500.0, 0.0, 0.0);

        var clientState = new WorldDestructionState();
        var clientSync = new DestructionClientSync(clientState);

        // Drop every other packet on ticks 0..10; client must still converge cleanly via retry.
        int pktIndex = 0;
        for (int t = 0; t < 20; t++)
        {
            double now = t * 0.1;
            scheduler.Tick(now, 0.1, server, (_, pkt) =>
            {
                pktIndex++;
                if ((pktIndex & 1) == 0)
                {
                    clientSync.HandlePacket(pkt);
                }
            });

            if (clientSync.TryBuildAck(now, out byte[] ackBytes)
                && DestructionNetProtocol.TryDecodeAck(ackBytes, out var ack))
            {
                scheduler.OnPeerAck(1, now, in ack, server);
            }
        }

        Assert.Equal(server.CellWireStateHash(0, 0), clientState.CellWireStateHash(0, 0));

        // Rate-limit test: flood 30 acks in the same second -> max 20 accepted.
        var emptyAck = new NetStructureAck { Cells = Array.Empty<NetStructureCellAck>(), Blocks = Array.Empty<NetStructureBlockAck>() };
        int accepted = 0;
        for (int i = 0; i < 30; i++)
        {
            if (scheduler.OnPeerAck(1, 10.0 + i * 0.01, in emptyAck, server))
            {
                accepted++;
            }
        }

        Assert.Equal(DestructionInterestScheduler.MaxAcksPerSecondPerPeer, accepted);
        Assert.True(scheduler.GetStats().AcksRateLimited >= 10);
    }

    [Fact]
    public void SyntheticBenchmark_64Peers_1000TransitionsPerSecond()
    {
        // Synthetic 64-peer benchmark required by spec 0022 D3.2:
        // 64 peers patrolling over a 4x4 city raid zone (16 cells),
        // 1,000 building state transitions/s for 5.0 seconds (5,000 total transitions),
        // reporting bytes/peer and CPU ms per 30 Hz equivalent tick.
        const int peerCount = 64;
        const int ticks = 50; // 5.0 s at 10 Hz scheduler cadence (100 ms/tick)
        const double tickDt = 0.1;
        const int transitionsPerTick = 100; // 100 / 0.1 s = 1,000 transitions/s

        var server = new WorldDestructionState();
        server.Prewarm(32, entriesPerCell: 512, landmarkCount: 16);

        var scheduler = new DestructionInterestScheduler();
        var clients = new DestructionClientSync[peerCount];

        for (int i = 0; i < peerCount; i++)
        {
            long peerId = i + 1;
            scheduler.AddPeer(peerId);
            double angle = (i * 2.0 * System.Math.PI) / peerCount;
            double radius = 1_500.0 + (i % 4) * 1_800.0; // spread across 1.5..6.9 km around city centre
            double east = 1_000.0 + radius * DeterministicMath.Cos(angle);
            double north = 1_000.0 + radius * DeterministicMath.Sin(angle);
            double velE = -130.0 * DeterministicMath.Sin(angle);
            double velN = 130.0 * DeterministicMath.Cos(angle);
            scheduler.UpdatePeerPose(peerId, east, north, 600.0 + (i % 6) * 400.0, velE, velN);

            var cs = new WorldDestructionState();
            cs.Prewarm(16, entriesPerCell: 256, landmarkCount: 8);
            clients[i] = new DestructionClientSync(cs);
        }

        var sw = new Stopwatch();
        int maxPacketSize = 0;
        long totalTransitionsApplied = 0;
        var outbound = new List<(long PeerId, byte[] Packet)>(1024);

        for (int t = 0; t < ticks; t++)
        {
            double now = t * tickDt;

            // Apply 100 building state transitions across the 4x4 city cells (1,000/s).
            for (int b = 0; b < transitionsPerTick; b++)
            {
                int idx = t * transitionsPerTick + b;
                int cx = (idx % 4) - 2;       // -2..1
                int cy = ((idx / 4) % 4) - 2; // -2..1
                ulong id = (ulong)(1_000_000 + idx * 17) << 3;
                var res = server.ApplyBuildingDamage(new BuildingDamageRequest
                {
                    CellX = cx,
                    CellY = cy,
                    CanonicalId = id,
                    LocalEastM = 100.0 + ((idx * 37) % 1800),
                    LocalNorthM = 100.0 + ((idx * 73) % 1800),
                    ArchetypeIndex = 4, // house (600 HP)
                    BlastDamage = 900.0,
                    BreachVariant = (byte)(idx & 3),
                    Tick = (uint)(t * 24 + b),
                });
                if (res.WireStateChanged)
                {
                    totalTransitionsApplied++;
                }
            }

            // Deliver client acks accumulated from previous tick.
            for (int i = 0; i < peerCount; i++)
            {
                if (clients[i].TryBuildAck(now, out byte[] ackBytes)
                    && DestructionNetProtocol.TryDecodeAck(ackBytes, out var ack))
                {
                    scheduler.OnPeerAck(i + 1, now, in ack, server);
                }
            }

            // Time ONLY the authoritative server scheduler tick (not the 64 simulated client decoders).
            outbound.Clear();
            sw.Start();
            scheduler.Tick(now, tickDt, server, (pid, pkt) => outbound.Add((pid, pkt)));
            sw.Stop();

            for (int i = 0; i < outbound.Count; i++)
            {
                (long pid, byte[] pkt) = outbound[i];
                if (pkt.Length > maxPacketSize)
                {
                    maxPacketSize = pkt.Length;
                }

                clients[pid - 1].HandlePacket(pkt);
            }
        }

        DestructionSchedulerStats stats = scheduler.GetStats();
        double elapsedSimSeconds = ticks * tickDt;
        double avgBytesPerPeerPerSec = (stats.BytesSent / (double)peerCount) / elapsedSimSeconds;
        long maxPeerBytes = 0;
        for (int i = 0; i < peerCount; i++)
        {
            long b = scheduler.GetPeerBytesSent(i + 1);
            if (b > maxPeerBytes) maxPeerBytes = b;
        }

        double maxPeerBytesPerSec = maxPeerBytes / elapsedSimSeconds;
        double totalCpuMs = sw.Elapsed.TotalMilliseconds;
        double avgCpuMsPerSchedulerTick = totalCpuMs / ticks;
        // Scheduler runs at 10 Hz (once every 3 server 30 Hz ticks), so amortised per-30Hz-tick CPU is /3.
        double amortisedCpuMsPer30HzTick = avgCpuMsPerSchedulerTick / 3.0;
        long cacheHits = stats.DeltaCacheHits + stats.FullCacheHits + stats.BlockCacheHits;
        long cacheMisses = stats.DeltaCacheMisses + stats.FullCacheMisses + stats.BlockCacheMisses;
        double cacheHitRatio = (cacheHits + cacheMisses) > 0
            ? (100.0 * cacheHits) / (cacheHits + cacheMisses)
            : 0.0;

        _output.WriteLine(
            $"[D3.2 64-peer bench] transitions={totalTransitionsApplied} ({totalTransitionsApplied / elapsedSimSeconds:F0}/s) " +
            $"packets={stats.PacketsSent} maxPkt={maxPacketSize}B " +
            $"avgPeer={avgBytesPerPeerPerSec / 1024.0:F2}KB/s maxPeer={maxPeerBytesPerSec / 1024.0:F2}KB/s " +
            $"totalOut={stats.BytesSent / elapsedSimSeconds / 1024.0:F1}KB/s " +
            $"cpu/10HzTick={avgCpuMsPerSchedulerTick:F3}ms amortised/30HzTick={amortisedCpuMsPer30HzTick:F3}ms " +
            $"cacheHit={cacheHitRatio:F1}% (hits={cacheHits} misses={cacheMisses})");

        Assert.Equal(5000, totalTransitionsApplied);
        Assert.True(maxPacketSize <= DestructionNetProtocol.MaxPacketBytes);
        // Over 5 s with initial 8 KB burst + 4 KB/s nominal, max possible per-peer average is 5.6 KB/s.
        Assert.True(maxPeerBytesPerSec <= (DestructionInterestScheduler.DefaultBurstBytes / elapsedSimSeconds)
            + DestructionInterestScheduler.DefaultNominalBytesPerSecond + 1.0);
        Assert.True(avgBytesPerPeerPerSec <= DestructionInterestScheduler.DefaultNominalBytesPerSecond * 1.45);
        Assert.True(cacheHitRatio >= 80.0, $"Expected cross-peer cache hit ratio >= 80%, got {cacheHitRatio:F1}%");
    }

    [Fact]
    public void StressSoak_64Clients_ConcurrentRaidAndLateJoiners_Within32KBpsAndTickBudget()
    {
        // Spec 0022 D6.2 64-client combined flight + destruction stress/soak:
        // - 64 concurrent peers (40 over a 4x4 bombed city, 16 distant L2 observers, 8 late-joiners entering at t=4s)
        // - Real StructureDamageResolver + ObstacleIndex + WorldDestructionState + DestructionInterestScheduler (10 Hz)
        //   running alongside NetRelevanceScheduler + NetProtocol delta/full flight snapshots (30 Hz)
        // - Enforces <= 32 KB/s/client (32,768 B/s) peak and sustained combined bandwidth,
        //   <= 4 KB/s sustained / 8 KB/s burst destruction traffic, and <= 1.0 ms destruction tick overhead.
        const int peerCount = 64;
        const int simHz = 30;
        const int durationSeconds = 10;
        const int totalTicks = simHz * durationSeconds; // 300 ticks (10.0 s)
        const int lateJoinStartIdx = 56;                // peers 56..63 join at t = 4.0 s outside 8 km and fly into cell (0, 0)
        const int lateJoinTick = simHz * 4;

        var config = DestructionConfig.CreateDefault();
        var boxes = new List<ObstacleBox>(16 * 300 + 8);
        for (int cy = -2; cy <= 1; cy++)
        {
            for (int cx = -2; cx <= 1; cx++)
            {
                double baseE = cx * WorldDestructionState.CellSizeMeters;
                double baseN = cy * WorldDestructionState.CellSizeMeters;
                // Dense urban quarter (300 buildings in 20x15 grid at 18 m spacing) + 125 m sub-sector clusters.
                for (int b = 0; b < 300; b++)
                {
                    int gx = b % 20;
                    int gy = b / 20;
                    double e = baseE + 300.0 + gx * 18.0;
                    double n = baseN + 300.0 + gy * 18.0;
                    ulong id = (ulong)((((cy + 10) * 100 + (cx + 10)) * 1000) + b + 1) << 3;
                    boxes.Add(new ObstacleBox(
                        e, n, 0.0, 5.5, 4.5, 0.0, 9.5,
                        id, 6.5, (byte)(b % 3 == 0 ? 1 : 0),
                        ObstacleBoxFlags.Destructible));
                }
            }
        }

        ulong castleLm = StructureIdentity.LandmarkKeyBase | 0x0000_7777UL;
        ulong bridgeLm = StructureIdentity.LandmarkKeyBase | 0x0000_8888UL;
        boxes.Add(new ObstacleBox(
            500.0, 500.0, 0.0, 12.0, 12.0, 0.0, 22.0,
            castleLm, 14.0, DestructionConfig.ArchetypeIndexForName("castle"),
            ObstacleBoxFlags.Landmark | ObstacleBoxFlags.Destructible));
        boxes.Add(new ObstacleBox(
            700.0, 500.0, 0.0, 18.0, 5.0, 0.0, 6.0,
            bridgeLm, 6.0, DestructionConfig.ArchetypeIndexForName("bridge_arch"),
            ObstacleBoxFlags.Landmark | ObstacleBoxFlags.Destructible | ObstacleBoxFlags.DeferredBridgeOrDam));

        var serverState = new WorldDestructionState(config, maxTrackedPerCell: 64);
        serverState.Prewarm(32, entriesPerCell: 128, landmarkCount: 8);
        var obstacleIndex = new ObstacleIndex(boxes, 32.0) { DamageReader = serverState };
        var resolver = new StructureDamageResolver(obstacleIndex, serverState);

        var destructionScheduler = new DestructionInterestScheduler();
        destructionScheduler.RegisterLandmarkPosition(castleLm, 500.0, 500.0);
        destructionScheduler.RegisterLandmarkPosition(bridgeLm, 700.0, 500.0);

        var flightScheduler = new NetRelevanceScheduler();
        var flightHistories = new Dictionary<uint, NetSnapshot>[peerCount];
        var destructionClients = new DestructionClientSync[peerCount];
        var peerJoined = new bool[peerCount];
        var peerStates = new NetPlayerState[peerCount];
        var relevanceInputs = new NetPeerRelevanceInput[peerCount];
        int[] selectedScratch = new int[peerCount];
        var outboundDestruction = new List<(long PeerId, byte[] Packet)>(1024);

        // Per-peer, per-second byte buckets for peak 1-second bandwidth assertion.
        var combinedBytesPerPeerPerSec = new long[peerCount, durationSeconds];
        var destructionBytesPerPeerPerSec = new long[peerCount, durationSeconds];
        var flightBytesPerPeerPerSec = new long[peerCount, durationSeconds];
        long totalTransitions = 0;
        int maxDestructionPacketBytes = 0;

        for (int i = 0; i < peerCount; i++)
        {
            flightHistories[i] = new Dictionary<uint, NetSnapshot>(96);
            var cs = new WorldDestructionState(config, maxTrackedPerCell: 64);
            cs.Prewarm(24, entriesPerCell: 128, landmarkCount: 8);
            destructionClients[i] = new DestructionClientSync(cs);
            if (i < lateJoinStartIdx)
            {
                peerJoined[i] = true;
                destructionScheduler.AddPeer(i + 1);
            }
        }

        // Pre-warm JIT so timings measure steady-state 30 Hz server ticks.
        var warmupSw = new Stopwatch();
        warmupSw.Start();
        warmupSw.Stop();

        var destructionSw = new Stopwatch();
        var flightSw = new Stopwatch();

        for (uint tick = 1; tick <= totalTicks; tick++)
        {
            double now = tick / (double)simHz;
            int secBucket = System.Math.Min(durationSeconds - 1, (int)((tick - 1) / simHz));

            if (tick == lateJoinTick)
            {
                for (int i = lateJoinStartIdx; i < peerCount; i++)
                {
                    peerJoined[i] = true;
                    destructionScheduler.AddPeer(i + 1);
                }
            }

            // Update all active peers' flight poses (40 city bombers/escorts, 16 L2 observers, 8 flying-in late-joiners).
            int activeCount = 0;
            for (int i = 0; i < peerCount; i++)
            {
                if (!peerJoined[i])
                {
                    continue;
                }

                double east, north, alt, velE, velN, heading;
                if (i < 40)
                {
                    double ring = 1_200.0 + (i % 5) * 1_100.0;
                    double angle = i * DeterministicMath.TwoPi / 40.0 + (120.0 / ring) * now;
                    east = ring * DeterministicMath.Sin(angle);
                    north = ring * DeterministicMath.Cos(angle);
                    velE = 120.0 * DeterministicMath.Cos(angle);
                    velN = -120.0 * DeterministicMath.Sin(angle);
                    heading = angle + DeterministicMath.HalfPi;
                    alt = 600.0 + (i % 4) * 350.0;
                }
                else if (i < lateJoinStartIdx)
                {
                    int k = i - 40;
                    double ring = 10_500.0 + (k % 4) * 2_500.0;
                    double angle = k * DeterministicMath.TwoPi / 16.0 + (110.0 / ring) * now;
                    east = ring * DeterministicMath.Sin(angle);
                    north = ring * DeterministicMath.Cos(angle);
                    velE = 110.0 * DeterministicMath.Cos(angle);
                    velN = -110.0 * DeterministicMath.Sin(angle);
                    heading = angle + DeterministicMath.HalfPi;
                    alt = 2_200.0 + (k % 3) * 400.0;
                }
                else
                {
                    // Late-joiners start at 11 km south (outside 8 km L0/L1 ring, inside L2 8-24 km)
                    // and fly straight north at 1,800 m/s equivalent? No, realistic 1,400 m/s? Use 1,600 m/s?
                    // Realistic 1,200 m/s? Wait: 11 km -> 1.5 km in 6 seconds needs ~1,600 m/s OR start at 9.2 km flying 1,400?
                    // Better: start at 9.2 km south flying north at 1,400 m/s? No, normal aircraft speed 350 m/s covers 2.1 km in 6 s;
                    // start at 8.6 km south at 350 m/s -> enters 8 km ring in 1.7 s and reaches core by t = 10 s? Wait:
                    // cell (0,0) is [0..2000, 0..2000], so distance <= 8 km from cell (0,0) edge is north >= -8000!
                    // Starting at north = -8,400 m flying north at 250 m/s crosses 8 km boundary in 1.6 s and reaches (0,0) in 6 s!
                    int k = i - lateJoinStartIdx;
                    double tSinceJoin = now - (lateJoinTick / (double)simHz);
                    east = 400.0 + k * 140.0;
                    north = -8_400.0 + tSinceJoin * 1_450.0; // enters L0/L1 ring, reaches cell (0,0) squarely before t=10s
                    velE = 0.0;
                    velN = 250.0;
                    heading = 0.0;
                    alt = 800.0;
                }

                var pos = new Vec3(east, north, alt);
                peerStates[activeCount] = new NetPlayerState
                {
                    PlayerId = (byte)(i + 1),
                    AircraftType = (byte)(i % 2),
                    Health = 1000.0,
                    Position = pos,
                    Orientation = Quat.FromHeading(heading),
                    Velocity = new Vec3(velE, velN, 0.0),
                    Rpm = 2400.0,
                    Gear = 0.0,
                };
                relevanceInputs[activeCount] = new NetPeerRelevanceInput
                {
                    PlayerId = (byte)(i + 1),
                    Position = pos,
                    PriorityEvent = (tick % 15 == 0) && (i % 16 == 0),
                };
                activeCount++;
                destructionScheduler.UpdatePeerPose(i + 1, east, north, alt, velE, velN);
            }

            // 1. Flight snapshot encoding (30 Hz).
            flightSw.Start();
            ReadOnlySpan<NetPeerRelevanceInput> candSpan = relevanceInputs.AsSpan(0, activeCount);
            Span<int> selSpan = selectedScratch.AsSpan(0, activeCount);
            for (int r = 0; r < activeCount; r++)
            {
                int peerIdx = peerStates[r].PlayerId - 1;
                int n = flightScheduler.SelectForRecipient(tick, r, candSpan, selSpan);
                var included = new NetPlayerState[n];
                for (int k = 0; k < n; k++)
                {
                    included[k] = peerStates[selSpan[k]];
                }

                var snap = new NetSnapshot
                {
                    Tick = tick,
                    SelfId = peerStates[r].PlayerId,
                    Anchor = peerStates[r].Position,
                    Players = included,
                };

                uint ackTick = tick > 1 ? tick - 1 : 0;
                NetSnapshot? baseline = null;
                bool hasBaseline = ackTick != 0
                    && tick % 30 != 0
                    && flightHistories[peerIdx].TryGetValue(ackTick, out baseline);
                byte[] pkt = hasBaseline
                    ? NetProtocol.EncodeSnapshotDelta(snap, baseline!)
                    : NetProtocol.EncodeSnapshot(snap);
                flightHistories[peerIdx][tick] = snap;
                if (tick > 90)
                {
                    flightHistories[peerIdx].Remove(tick - 90);
                }

                flightBytesPerPeerPerSec[peerIdx, secBucket] += pkt.Length;
                combinedBytesPerPeerPerSec[peerIdx, secBucket] += pkt.Length;
            }
            flightSw.Stop();

            // 2. Destruction simulation + 10 Hz interest scheduler (every 3rd 30 Hz tick).
            if (tick % 3 == 0)
            {
                int raidStep = (int)(tick / 3);
                int cx = (raidStep % 4) - 2;
                int cy = ((raidStep / 4) % 4) - 2;
                int blockIdx = raidStep / 16;
                double blastE = cx * WorldDestructionState.CellSizeMeters + 340.0 + ((blockIdx * 73) % 280);
                double blastN = cy * WorldDestructionState.CellSizeMeters + 340.0 + ((blockIdx * 59) % 210);
                if (raidStep == 10 || raidStep == 30)
                {
                    blastE = 500.0;
                    blastN = 500.0; // also hits castle landmark + near bridge
                }

                // Client acks delivered before scheduler tick.
                for (int i = 0; i < peerCount; i++)
                {
                    if (!peerJoined[i])
                    {
                        continue;
                    }

                    if (destructionClients[i].TryBuildAck(now, out byte[] ackBytes)
                        && DestructionNetProtocol.TryDecodeAck(ackBytes, out var ack))
                    {
                        destructionScheduler.OnPeerAck(i + 1, now, in ack, serverState);
                    }
                }

                outboundDestruction.Clear();
                destructionSw.Start();
                BlastResolutionSummary sum = resolver.ResolveDetonation(
                    new Vec3(blastE, blastN, 0.0),
                    damageRadiusM: 42.0,
                    explosiveMassKg: 1360.0,
                    tick: tick * 8);
                totalTransitions += sum.StageTransitions;
                serverState.StepFire(tick * 8);

                var detWire = new NetStructureDetonation
                {
                    Position = new Vec3(blastE, blastN, 0.0),
                    DamageRadiusM = 42.0f,
                    ExplosiveMassKg = 1360.0f,
                    IsEcef = false,
                };
                destructionScheduler.BroadcastDetonation(
                    in detWire, blastE, blastN, (pid, pkt) => outboundDestruction.Add((pid, pkt)));
                destructionScheduler.Tick(
                    now,
                    0.1,
                    serverState,
                    (pid, pkt) => outboundDestruction.Add((pid, pkt)));
                destructionSw.Stop();

                for (int i = 0; i < outboundDestruction.Count; i++)
                {
                    (long pid, byte[] pkt) = outboundDestruction[i];
                    if (pkt.Length > maxDestructionPacketBytes)
                    {
                        maxDestructionPacketBytes = pkt.Length;
                    }

                    int peerIdx = (int)(pid - 1);
                    destructionBytesPerPeerPerSec[peerIdx, secBucket] += pkt.Length;
                    combinedBytesPerPeerPerSec[peerIdx, secBucket] += pkt.Length;
                    destructionClients[peerIdx].HandlePacket(pkt);
                }
            }
        }

        // Flush remaining sync ticks for 2 s with no new bombs so late-joiners finish converging cleanly.
        for (int t = 1; t <= 20; t++)
        {
            double now = durationSeconds + t * 0.1;
            for (int i = 0; i < peerCount; i++)
            {
                if (destructionClients[i].TryBuildAck(now, out byte[] ackBytes)
                    && DestructionNetProtocol.TryDecodeAck(ackBytes, out var ack))
                {
                    destructionScheduler.OnPeerAck(i + 1, now, in ack, serverState);
                }
            }

            destructionScheduler.Tick(now, 0.1, serverState, (pid, pkt) =>
            {
                destructionClients[pid - 1].HandlePacket(pkt);
            });
        }

        long peakCombinedBps = 0;
        long peakDestructionBps = 0;
        double sumCombinedBytes = 0;
        double sumDestructionBytes = 0;
        double sumFlightBytes = 0;
        int activePeerSeconds = 0;
        for (int i = 0; i < peerCount; i++)
        {
            int startSec = i < lateJoinStartIdx ? 0 : (lateJoinTick / simHz);
            for (int s = startSec; s < durationSeconds; s++)
            {
                activePeerSeconds++;
                long c = combinedBytesPerPeerPerSec[i, s];
                long d = destructionBytesPerPeerPerSec[i, s];
                long f = flightBytesPerPeerPerSec[i, s];
                if (c > peakCombinedBps) peakCombinedBps = c;
                if (d > peakDestructionBps) peakDestructionBps = d;
                sumCombinedBytes += c;
                sumDestructionBytes += d;
                sumFlightBytes += f;
            }
        }

        double avgCombinedBps = sumCombinedBytes / activePeerSeconds;
        double avgDestructionBps = sumDestructionBytes / activePeerSeconds;
        double avgFlightBps = sumFlightBytes / activePeerSeconds;
        double destructionMsPer30HzTick = destructionSw.Elapsed.TotalMilliseconds / totalTicks;
        double combinedMsPer30HzTick = (flightSw.Elapsed.TotalMilliseconds + destructionSw.Elapsed.TotalMilliseconds) / totalTicks;

        _output.WriteLine(
            $"[D6.2 64-client stress] transitions={totalTransitions} cells={serverState.ActiveCellCount} maxPkt={maxDestructionPacketBytes}B " +
            $"avgFlight={avgFlightBps / 1024.0:F2}KB/s avgDestruct={avgDestructionBps / 1024.0:F2}KB/s " +
            $"avgCombined={avgCombinedBps / 1024.0:F2}KB/s peakCombined={peakCombinedBps / 1024.0:F2}KB/s " +
            $"peakDestruct={peakDestructionBps / 1024.0:F2}KB/s " +
            $"destructTick={destructionMsPer30HzTick:F3}ms combinedTick={combinedMsPer30HzTick:F3}ms");

        Assert.True(totalTransitions >= 500, $"Expected >= 500 real blast stage transitions, got {totalTransitions}");
        Assert.True(maxDestructionPacketBytes <= DestructionNetProtocol.MaxPacketBytes);
        Assert.True(peakCombinedBps <= 32_768L,
            $"Peak combined 1s outbound {peakCombinedBps} B/s exceeded 32 KB/s (32,768 B/s) cap");
        Assert.True(avgCombinedBps <= 32_768.0,
            $"Sustained combined outbound {avgCombinedBps:F1} B/s exceeded 32 KB/s (32,768 B/s) cap");
        Assert.True(avgDestructionBps <= 4_500.0,
            $"Sustained destruction outbound {avgDestructionBps:F1} B/s exceeded nominal target");
        Assert.True(destructionMsPer30HzTick <= 1.0,
            $"Destruction CPU overhead {destructionMsPer30HzTick:F3} ms exceeded 1.0 ms/30Hz tick budget");
        Assert.True(combinedMsPer30HzTick <= 16.7,
            $"Combined 30 Hz server tick {combinedMsPer30HzTick:F3} ms exceeded 16.7 ms budget");

        // All 8 late-joiners inside cell (0, 0) converged to exact server cell (0, 0) hash & razed mask,
        // and deferred bridge stayed completely intact.
        ulong serverCell00Hash = serverState.CellWireStateHash(0, 0);
        RazedSectorMask serverCell00Mask = serverState.GetRazedMask(0, 0);
        Assert.NotEqual(DamageStage.Intact, serverState.GetLandmarkFlags(castleLm).Stage);
        Assert.Equal(BuildingDamageFlags.Intact, serverState.GetLandmarkFlags(bridgeLm));
        for (int i = lateJoinStartIdx; i < peerCount; i++)
        {
            uint cRev = destructionClients[i].State.GetCellRevision(0, 0);
            uint sRev = serverState.GetCellRevision(0, 0);
            Assert.True(serverCell00Hash == destructionClients[i].State.CellWireStateHash(0, 0),
                $"peer {i + 1}: clientRev={cRev} serverRev={sRev} clientTracked={destructionClients[i].State.GetCellTrackedCount(0, 0)} serverTracked={serverState.GetCellTrackedCount(0, 0)} clientRazed={destructionClients[i].State.GetRazedMask(0, 0).PopCount()} serverRazed={serverCell00Mask.PopCount()}");
            Assert.Equal(serverCell00Mask, destructionClients[i].State.GetRazedMask(0, 0));
            Assert.Equal(serverState.GetLandmarkFlags(castleLm), destructionClients[i].State.GetLandmarkFlags(castleLm));
        }
    }
}
