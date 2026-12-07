using System;
using System.Collections.Generic;
using System.Diagnostics;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.World;
using Xunit.Abstractions;

namespace IronSkies.FlightModel.Tests;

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
}
