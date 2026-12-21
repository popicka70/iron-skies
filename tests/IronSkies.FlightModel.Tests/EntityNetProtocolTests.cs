using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.Traffic;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Tests;

public sealed class EntityNetProtocolTests
{
    [Fact]
    public void WireConstants_MatchAdr0036Contract()
    {
        Assert.Equal(3, EntityNetProtocol.EntityChannel);
        Assert.Equal(34, EntityNetProtocol.TypeEntitySpawnBatch);
        Assert.Equal(35, EntityNetProtocol.TypeEntityStateDelta);
        Assert.Equal(36, EntityNetProtocol.TypeEntityDespawnBatch);
        Assert.Equal(37, EntityNetProtocol.TypeEntityEvent);
        Assert.Equal(38, EntityNetProtocol.TypeEntityAck);
        Assert.Equal(1100, EntityNetProtocol.MaxPacketBytes);

        // ADR-0036 exact payload budgets:
        Assert.Equal(18, EntityNetProtocol.AirProxyDeltaSize);
        Assert.InRange(EntityNetProtocol.RoadDeltaSize, 14, 22);
        Assert.True(EntityNetProtocol.TrainDeltaSize < 36, $"Train delta {EntityNetProtocol.TrainDeltaSize} B >= 36 B");
        Assert.InRange(EntityNetProtocol.VesselDeltaSize, 20, 28);
    }

    [Fact]
    public void SpawnDeltaDespawnEventAck_RoundTripExactly()
    {
        Span<byte> buf = stackalloc byte[EntityNetProtocol.MaxPacketBytes];

        // Spawn batch
        EntitySpawnEntry[] spawns =
        [
            new(10001UL, 10001u, 5u, 12u, TrafficDomain.Road, TrafficFaction.Axis, 0, 0xFF, 2, 1234, -5678, 120, 4500, 1100),
        ];
        int spawnLen = EntityNetProtocol.WriteSpawnBatch(7u, spawns, buf, out int written);
        Assert.Equal(1, written);
        Assert.True(spawnLen <= EntityNetProtocol.MaxPacketBytes);
        Span<EntitySpawnEntry> decodedSpawns = stackalloc EntitySpawnEntry[4];
        Assert.True(EntityNetProtocol.TryDecodeSpawnBatch(buf.Slice(0, spawnLen), decodedSpawns, out uint sSeq, out int sCnt));
        Assert.Equal(7u, sSeq);
        Assert.Equal(1, sCnt);
        Assert.Equal(spawns[0], decodedSpawns[0]);

        // Mixed domain state deltas
        EntityNetProtocol.BeginDeltaBatch(9u, buf);
        int off = EntityNetProtocol.BatchHeaderSize;
        var air = new AirProxyDelta(1u, 1000, 2000, 3500, 128, 90, 1);
        var road = new RoadVehicleDelta(2u, 44u, 12345u, 1400, -3, 2, 5);
        ulong mask20Cars = 0x1555_AAAA_0033UL;
        var train = new TrainConsistDelta
        {
            ActorId32 = 3u,
            EdgeId = 88u,
            ProgressDm = 54321u,
            SpeedCmS = 1800,
            Flags = 4,
            CarCount = 20,
            DamageMask48 = mask20Cars,
            CouplerAndBrake = 0x0201,
            PitchCdeg = -12,
        };
        var vessel = new VesselDelta(4u, -9000, 4500, 18500, 650, 140, 0x0F, 8, -3, 2);

        Assert.True(EntityNetProtocol.TryAppendAirProxyDelta(buf, ref off, in air));
        Assert.True(EntityNetProtocol.TryAppendRoadDelta(buf, ref off, in road));
        Assert.True(EntityNetProtocol.TryAppendTrainDelta(buf, ref off, in train));
        Assert.True(EntityNetProtocol.TryAppendVesselDelta(buf, ref off, in vessel));
        Assert.Equal(8 + 18 + 18 + 27 + 24, off);
        EntityNetProtocol.FinalizeDeltaBatch(buf, 4);

        ReadOnlySpan<byte> readBuf = buf.Slice(0, off);
        Assert.True(EntityNetProtocol.TryReadBatchHeader(readBuf, EntityNetProtocol.TypeEntityStateDelta, out uint dSeq, out ushort dCnt));
        Assert.Equal(9u, dSeq);
        Assert.Equal(4, dCnt);

        int rOff = EntityNetProtocol.BatchHeaderSize;
        Assert.True(EntityNetProtocol.TryDecodeDeltaEntry(readBuf, ref rOff, out byte dom, out AirProxyDelta aOut, out _, out _, out _));
        Assert.Equal(EntityNetProtocol.DomainAir, dom);
        Assert.Equal(air, aOut);
        Assert.True(EntityNetProtocol.TryDecodeDeltaEntry(readBuf, ref rOff, out dom, out _, out RoadVehicleDelta rOut, out _, out _));
        Assert.Equal(EntityNetProtocol.DomainRoad, dom);
        Assert.Equal(road, rOut);
        Assert.True(EntityNetProtocol.TryDecodeDeltaEntry(readBuf, ref rOff, out dom, out _, out _, out TrainConsistDelta tOut, out _));
        Assert.Equal(EntityNetProtocol.DomainTrain, dom);
        Assert.Equal(train.DamageMask48, tOut.DamageMask48);
        Assert.Equal(20, tOut.CarCount);
        Assert.True(EntityNetProtocol.TryDecodeDeltaEntry(readBuf, ref rOff, out dom, out _, out _, out _, out VesselDelta vOut));
        Assert.Equal(EntityNetProtocol.DomainSea, dom);
        Assert.Equal(vessel, vOut);

        // Despawn batch
        uint[] despawns = [10u, 20u, 30u];
        int despawnLen = EntityNetProtocol.WriteDespawnBatch(11u, despawns, buf, out int dw);
        Assert.Equal(3, dw);
        Span<uint> despawnOut = stackalloc uint[4];
        Assert.True(EntityNetProtocol.TryDecodeDespawnBatch(buf.Slice(0, despawnLen), despawnOut, out uint dsSeq, out int dsCnt));
        Assert.Equal(11u, dsSeq);
        Assert.Equal(3, dsCnt);
        Assert.Equal(20u, despawnOut[1]);

        // Event & Ack
        var evt = new EntityEventMessage(12u, 999UL, EntityEventKind.BoilerBurst, 55u, 7);
        Assert.Equal(EntityNetProtocol.EventPacketSize, EntityNetProtocol.WriteEvent(in evt, buf));
        Assert.True(EntityNetProtocol.TryDecodeEvent(buf.Slice(0, EntityNetProtocol.EventPacketSize), out EntityEventMessage evtOut));
        Assert.Equal(evt, evtOut);

        var ack = new EntityAckMessage(12u, 3u);
        Assert.Equal(EntityNetProtocol.AckPacketSize, EntityNetProtocol.WriteAck(in ack, buf));
        Assert.True(EntityNetProtocol.TryDecodeAck(buf.Slice(0, EntityNetProtocol.AckPacketSize), out EntityAckMessage ackOut));
        Assert.Equal(ack, ackOut);
    }

    [Fact]
    public void InterestScheduler_RespectsDistanceTiersTokenBucketAndZeroAlloc()
    {
        Assert.Equal(0.20, EntityInterestScheduler.IntervalFor(4_000, TrafficDomain.Road), 6);
        Assert.InRange(EntityInterestScheduler.IntervalFor(10_000, TrafficDomain.Sea), 0.5, 1.0);
        Assert.Equal(2.0, EntityInterestScheduler.IntervalFor(30_000, TrafficDomain.Air), 6);
        Assert.True(double.IsPositiveInfinity(EntityInterestScheduler.IntervalFor(30_000, TrafficDomain.Road)));
        Assert.True(double.IsPositiveInfinity(EntityInterestScheduler.IntervalFor(50_000, TrafficDomain.Air)));

        var director = new WorldTrafficDirector(77UL, new MissionDate(1944, 6, 6), TrafficDensityPreset.High, maxActors: 512);
        for (int i = 0; i < 400; i++)
        {
            director.RegisterActor(new TrafficActorRecord
            {
                ActorId = (ulong)(i + 1),
                EastMeters = (i % 20) * 100.0,
                NorthMeters = (i / 20) * 100.0,
                SpeedCmS = 1000,
                Domain = TrafficDomain.Road,
                AliveMask = 1,
            });
        }

        var scheduler = new EntityInterestScheduler(maxPeers: 4, maxActors: 512);
        scheduler.RegisterPeer(0, 1001L);
        scheduler.UpdatePeerPose(0, 0.0, 0.0);

        int maxPacketSeen = 0;
        long bytesSecond1 = 0;
        void Sink(int slot, ReadOnlySpan<byte> pkt)
        {
            if (pkt.Length > maxPacketSeen) maxPacketSeen = pkt.Length;
            bytesSecond1 += pkt.Length;
        }

        // Cache delegate outside loop (callers cache the sink; Tick itself allocates 0 B).
        EntityPacketSink sink = Sink;

        // First burst cannot exceed BurstBytes (10 KB/s).
        for (int i = 0; i < 10; i++)
        {
            scheduler.Tick(i * 0.1, 0.0, director, sink);
        }

        Assert.True(maxPacketSeen <= EntityNetProtocol.MaxPacketBytes);
        Assert.True(bytesSecond1 <= EntityInterestScheduler.DefaultBurstBytes, $"Burst exceeded: {bytesSecond1}");

        // Over 10 subsequent seconds under saturated load, average rate <= nominal 6 KB/s (+ tiny slack <= burst).
        long bytesBefore = scheduler.GetPeerBytesSent(0);
        for (int step = 1; step <= 100; step++)
        {
            scheduler.Tick(1.0 + step * 0.1, 0.1, director, sink);
        }

        long bytesIn10s = scheduler.GetPeerBytesSent(0) - bytesBefore;
        double avgPerSec = bytesIn10s / 10.0;
        Assert.True(avgPerSec <= EntityInterestScheduler.DefaultNominalBytesPerSecond + 1.0,
            $"Sustained rate {avgPerSec:F1} B/s exceeded 6 KB/s nominal");

        // Zero alloc steady-state check
        long alloc = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int step = 101; step <= 200; step++)
            {
                scheduler.Tick(1.0 + step * 0.1, 0.1, director, sink);
            }
        });
        Assert.Equal(0, alloc);
    }

    [Fact]
    public void InterestScheduler_UsesLiveTrainCarCountLookup()
    {
        var director = new WorldTrafficDirector(11UL, new MissionDate(1944, 6, 6), TrafficDensityPreset.Medium, maxActors: 8);
        director.RegisterActor(new TrafficActorRecord
        {
            ActorId = 501UL,
            RouteId = 7u,
            EastMeters = 100.0,
            NorthMeters = 0.0,
            SpeedCmS = 900,
            Domain = TrafficDomain.Rail,
            AliveMask = 1,
        });
        director.RegisterActor(new TrafficActorRecord
        {
            ActorId = 502UL,
            RouteId = 8u,
            EastMeters = 200.0,
            NorthMeters = 0.0,
            SpeedCmS = 900,
            Domain = TrafficDomain.Rail,
            AliveMask = 1,
        });

        var scheduler = new EntityInterestScheduler(maxPeers: 2, maxActors: 8);
        scheduler.RegisterPeer(0, 1L);
        scheduler.UpdatePeerPose(0, 0.0, 0.0);
        scheduler.SetTrainCarCountLookup(id => id == 501UL ? (byte)11 : (byte)0);

        byte[] captured = new byte[EntityNetProtocol.MaxPacketBytes];
        int capturedLen = 0;
        scheduler.Tick(1.0, 0.1, director, (_, pkt) =>
        {
            pkt.CopyTo(captured);
            capturedLen = pkt.Length;
        });

        Assert.True(capturedLen > EntityNetProtocol.BatchHeaderSize);
        ReadOnlySpan<byte> readBuf = captured.AsSpan(0, capturedLen);
        Assert.True(EntityNetProtocol.TryReadBatchHeader(readBuf, EntityNetProtocol.TypeEntityStateDelta, out _, out ushort count));
        Assert.Equal(2, count);

        int off = EntityNetProtocol.BatchHeaderSize;
        Assert.True(EntityNetProtocol.TryDecodeDeltaEntry(readBuf, ref off, out byte dom1, out _, out _, out TrainConsistDelta t1, out _));
        Assert.Equal(EntityNetProtocol.DomainTrain, dom1);
        Assert.Equal(501u, t1.ActorId32);
        Assert.Equal(11, t1.CarCount);

        Assert.True(EntityNetProtocol.TryDecodeDeltaEntry(readBuf, ref off, out byte dom2, out _, out _, out TrainConsistDelta t2, out _));
        Assert.Equal(EntityNetProtocol.DomainTrain, dom2);
        Assert.Equal(502u, t2.ActorId32);
        Assert.Equal(0, t2.CarCount);
    }
}
