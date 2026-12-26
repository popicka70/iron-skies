using System.Diagnostics;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.Online;
using IronSkies.FlightModel.Traffic;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Tests;

public sealed class TrafficWorldTests
{
    private static string RepoRoot()
    {
        var dir = new DirectoryInfo(AppContext.BaseDirectory);
        while (dir is not null && !File.Exists(Path.Combine(dir.FullName, "AGENTS.md")))
        {
            dir = dir.Parent;
        }

        Assert.NotNull(dir);
        return dir!.FullName;
    }

    private static OperationDefinition LoadNormandyOperation()
    {
        string path = Path.Combine(RepoRoot(), "game", "assets", "online_operations", "normandy-breakout-1944.json");
        return OperationDefinition.Parse(File.ReadAllText(path));
    }

    private static AirfieldCatalog LoadAirfields()
    {
        string path = Path.Combine(RepoRoot(), "game", "assets", "airfields", "airfields.json");
        return AirfieldCatalog.Load(File.ReadAllText(path));
    }

    [Fact]
    public void TrafficSpatialGrid_InsertMoveRemoveQuery_HandlesBoundariesAndZeroAlloc()
    {
        var grid = new TrafficSpatialGrid(capacity: 256);
        Assert.Equal(50_000.0, grid.CellSizeMeters);
        Assert.Equal(0, grid.Count);

        // Insert across positive, negative, and cell-boundary coordinates.
        Assert.True(grid.UpdateCell(0, -10.0, -10.0));
        Assert.True(grid.UpdateCell(1, 10.0, 10.0));
        Assert.True(grid.UpdateCell(2, 49_999.0, 0.0));
        Assert.True(grid.UpdateCell(3, 50_001.0, 0.0));
        Assert.True(grid.UpdateCell(4, 150_000.0, -120_000.0));
        Assert.Equal(5, grid.Count);
        Assert.True(grid.Contains(0));
        Assert.False(grid.Contains(99));

        // Same-cell update returns false while updating exact coordinates.
        Assert.False(grid.UpdateCell(1, 25.0, 25.0));

        // Radius query across cell 0 / cell -1 boundary finds slots 0 and 1 only.
        Span<int> hits = stackalloc int[64];
        int n = grid.QueryRadius(0.0, 0.0, 100.0, hits);
        Assert.Equal(2, n);
        Assert.Contains(0, hits.Slice(0, n).ToArray());
        Assert.Contains(1, hits.Slice(0, n).ToArray());

        // Radius query across 50 km cell boundary finds slots 2 and 3.
        n = grid.QueryRadius(50_000.0, 0.0, 50.0, hits);
        Assert.Equal(2, n);
        Assert.Contains(2, hits.Slice(0, n).ToArray());
        Assert.Contains(3, hits.Slice(0, n).ToArray());

        // Move slot 4 into origin neighborhood -> returns true (cell changed) and appears in origin query.
        Assert.True(grid.UpdateCell(4, 5.0, -5.0));
        n = grid.QueryRadius(0.0, 0.0, 100.0, hits);
        Assert.Equal(3, n);
        Assert.Contains(4, hits.Slice(0, n).ToArray());

        // Remove slot 0 -> count decrements and slot disappears from queries.
        Assert.True(grid.Remove(0));
        Assert.False(grid.Remove(0));
        Assert.False(grid.Contains(0));
        Assert.Equal(4, grid.Count);
        n = grid.QueryRadius(0.0, 0.0, 100.0, hits);
        Assert.Equal(2, n);
        Assert.DoesNotContain(0, hits.Slice(0, n).ToArray());

        // Huge query exceeding toroidal wrap span (including 1e20) returns every slot at most once (zero duplicates / overflow).
        int all = grid.QueryRadius(0.0, 0.0, 10_000_000.0, hits);
        Assert.Equal(4, all);
        Assert.Equal(4, hits.Slice(0, all).ToArray().Distinct().Count());
        Assert.Equal(4, grid.QueryRadius(0.0, 0.0, 1e20, hits));

        // Zero-allocation verification across insert, move, query, and remove.
        int[] queryBuf = new int[64];
        for (int i = 0; i < 10; i++)
        {
            grid.UpdateCell(10, i * 1000.0, -i * 500.0);
            _ = grid.QueryRadius(0.0, 0.0, 60_000.0, queryBuf);
            grid.Remove(10);
        }

        long alloc = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 2_000; i++)
            {
                grid.UpdateCell(10, (i & 3) * 60_000.0 - 30_000.0, (i & 1) * 55_000.0);
                _ = grid.QueryRadius(0.0, 0.0, 75_000.0, queryBuf);
                grid.Remove(10);
            }
        });
        Assert.Equal(0L, alloc);
    }

    [Fact]
    public void TrafficWorld_SeedOperationAo_IsDeterministicAcrossRunsAndWorksBare()
    {
        OperationDefinition op = LoadNormandyOperation();
        AirfieldCatalog airfields = LoadAirfields();

        var w1 = new TrafficWorld(maxActors: 4096);
        var w2 = new TrafficWorld(maxActors: 4096);
        int c1 = w1.SeedOperationAo(op, airfields, TrafficDensityPreset.High, seed: 19440620UL);
        int c2 = w2.SeedOperationAo(op, airfields, TrafficDensityPreset.High, seed: 19440620UL);

        Assert.Equal(2000, c1);
        Assert.Equal(c1, c2);
        Assert.Equal(w1.ComputeStateHash(), w2.ComputeStateHash());

        // All 4 domains are populated and every actor has a real non-zero heading.
        int road = 0, rail = 0, sea = 0, air = 0;
        for (int i = 0; i < w1.ActorCount; i++)
        {
            ref readonly TrafficActorRecord r = ref w1.GetActor(i);
            switch (r.Domain)
            {
                case TrafficDomain.Road: road++; break;
                case TrafficDomain.Rail: rail++; break;
                case TrafficDomain.Sea: sea++; break;
                case TrafficDomain.Air: air++; break;
            }

            double hdg = w1.GetActorHeadingRad(i);
            Assert.True(double.IsFinite(hdg) && hdg > 0.0 && hdg < DeterministicMath.TwoPi, $"Bad heading {hdg} on slot {i}");
            Assert.NotEqual((short)0, TrafficWorld.EncodeHeadingCdeg(hdg));
            Assert.NotEqual((ushort)0, TrafficWorld.EncodeCourseCdeg(hdg));
            Assert.NotEqual((byte)0, TrafficWorld.EncodeHeadingByte(hdg));
        }

        Assert.True(road > 0 && rail > 0 && sea > 0 && air > 0);

        // Multi-tick stepping stays bit-identical across both instances.
        (double EastM, double NorthM)[] players = [(0.0, 0.0), (45_000.0, 20_000.0), (-30_000.0, 80_000.0)];
        for (int t = 0; t < 25; t++)
        {
            w1.Tick(0.1, players);
            w2.Tick(0.1, players);
        }
        Assert.Equal(w1.ComputeStateHash(), w2.ComputeStateHash());

        // Different seed produces a distinct world hash.
        var w3 = new TrafficWorld(maxActors: 4096);
        w3.SeedOperationAo(op, airfields, TrafficDensityPreset.High, seed: 999999UL);
        Assert.NotEqual(w1.ComputeStateHash(), w3.ComputeStateHash());

        // Bare server without AirfieldCatalog or ISRD/ISML files still seeds all 4 domains deterministically.
        var bareA = new TrafficWorld(maxActors: 2048);
        var bareB = new TrafficWorld(maxActors: 2048);
        int bareCount = bareA.SeedOperationAo(op, airfields: null, TrafficDensityPreset.Medium, seed: 42UL);
        Assert.Equal(bareCount, bareB.SeedOperationAo(op, airfields: null, TrafficDensityPreset.Medium, seed: 42UL));
        Assert.True(bareCount >= 800);
        Assert.Equal(bareA.ComputeStateHash(), bareB.ComputeStateHash());

        // Off density seeds 0 ambient actors.
        var offWorld = new TrafficWorld(maxActors: 512);
        Assert.Equal(0, offWorld.SeedOperationAo(op, airfields, TrafficDensityPreset.Off, seed: 1UL));
    }

    [Fact]
    public void TrafficWorld_TierPromotionAndDemotion_PreservesHeadingsAndCombatHold()
    {
        OperationDefinition op = LoadNormandyOperation();
        var world = new TrafficWorld(maxActors: 2048);
        world.SeedOperationAo(op, airfields: null, TrafficDensityPreset.Medium, seed: 77UL);

        // Pick one actor to track through Tier 2 -> Tier 0 -> hysteresis -> Tier 2.
        int trackedSlot = 0;
        ref readonly TrafficActorRecord initial = ref world.GetActor(trackedSlot);
        uint trackedId = (uint)initial.ActorId;
        double e0 = initial.EastMeters, n0 = initial.NorthMeters;

        // Place player right over the actor -> promotes to Tier 0.
        (double EastM, double NorthM)[] nearPlayer = [(e0, n0)];
        world.Tick(0.1, nearPlayer);
        Assert.Equal(TrafficTier.Tier0, world.GetActor(trackedSlot).Tier);
        Assert.True(world.TotalActiveTier0 > 0);
        Assert.NotEqual(0.0, world.GetActorHeadingRad(trackedSlot));

        // Partial damage stamps combat hold (must stay Tier 0 when player jumps away < 30 s).
        Assert.True(world.ApplyDamageToActor(trackedId, 0.25, attackerPeerId: 5L));
        (double EastM, double NorthM)[] farPlayer = [(e0 + 250_000.0, n0 + 250_000.0)];
        world.Tick(5.0, farPlayer);
        Assert.Equal(TrafficTier.Tier0, world.GetActor(trackedSlot).Tier);

        // After >= 30 s combat-free, demotes cleanly to Tier 2 with real non-zero heading preserved!
        world.Tick(31.0, farPlayer);
        Assert.Equal(TrafficTier.Tier2, world.GetActor(trackedSlot).Tier);
        double demotedHdg = world.GetActorHeadingRad(trackedSlot);
        Assert.True(demotedHdg > 0.0 && demotedHdg < DeterministicMath.TwoPi);
    }

    [Fact]
    public void TrafficWorld_TaskConvoy_TracksInterdictionThresholdAndArrival()
    {
        var world = new TrafficWorld(maxActors: 512);

        // 1. Road convoy: 10 trucks along a ~20 km eastbound Normandy corridor.
        uint[] roadIds = world.SpawnTaskConvoy(
            taskId: 101u, TrafficDomain.Road, "axis",
            startLat: 49.15, startLon: -0.60,
            destLat: 49.17, destLon: -0.32,
            unitCount: 10, speedMs: 12.0);
        Assert.Equal(10, roadIds.Length);
        Assert.True(world.TryGetTaskIdForActor(roadIds[0], out uint mappedTask) && mappedTask == 101u);

        TaskConvoyStatus st0 = world.GetTaskConvoyStatus(101u);
        Assert.Equal(10, st0.Total);
        Assert.Equal(10, st0.Alive);
        Assert.Equal(0.0, st0.DestroyedFraction, 1e-9);
        Assert.False(st0.ArrivedAtDestination);
        Assert.InRange(st0.LeadLat, 49.14, 49.18);
        Assert.InRange(st0.LeadLon, -0.61, -0.31);

        // Destroy 6 of 10 trucks directly -> 60% destroyed (< 70%).
        for (int i = 0; i < 6; i++)
        {
            Assert.True(world.ApplyDamageToActor(roadIds[i], 1.0, attackerPeerId: 10L, out bool destroyed, out uint tid));
            Assert.True(destroyed);
            Assert.Equal(101u, tid);
        }
        TaskConvoyStatus st60 = world.GetTaskConvoyStatus(101u);
        Assert.Equal(4, st60.Alive);
        Assert.Equal(0.6, st60.DestroyedFraction, 1e-9);

        // Destroy 7th truck via WGS84 ApplyAreaDamage -> immediately reaches >= 70% interdiction!
        Assert.True(world.TryGetActorById(roadIds[6], out TrafficActorRecord unit7, out _));
        world.LocalEnuToLatLon(unit7.EastMeters, unit7.NorthMeters, out double u7Lat, out double u7Lon);
        int areaHits = world.ApplyAreaDamage(u7Lat, u7Lon, radiusM: 12.0, damage01: 1.0, attackerPeerId: 10L);
        Assert.True(areaHits >= 1);

        TaskConvoyStatus st70 = world.GetTaskConvoyStatus(101u);
        Assert.True(st70.DestroyedFraction >= 0.70, $"Expected >= 70% destroyed, got {st70.DestroyedFraction:P1}");
        Assert.False(st70.ArrivedAtDestination);

        // 2. Short maritime convoy (~2 km) reaches destination after sufficient simulated ticks.
        uint[] seaIds = world.SpawnTaskConvoy(
            taskId: 202u, TrafficDomain.Sea, "allies",
            startLat: 49.50, startLon: -0.90,
            destLat: 49.50, destLon: -0.87,
            unitCount: 3, speedMs: 10.0);
        Assert.Equal(3, seaIds.Length);
        double startLon = world.GetTaskConvoyStatus(202u).LeadLon;

        // Tick 260 s (~2.6 km > ~2.17 km leg).
        for (int t = 0; t < 260; t++)
        {
            world.Tick(1.0, ReadOnlySpan<(double, double)>.Empty);
        }

        TaskConvoyStatus seaDone = world.GetTaskConvoyStatus(202u);
        Assert.Equal(3, seaDone.Alive);
        Assert.True(seaDone.LeadLon > startLon + 0.015);
        Assert.True(seaDone.ArrivedAtDestination);

        // 3. Fully destroyed convoy never marks ArrivedAtDestination.
        uint[] doomed = world.SpawnTaskConvoy(
            taskId: 303u, TrafficDomain.Rail, "axis",
            startLat: 49.10, startLon: -0.50,
            destLat: 49.10, destLon: -0.48,
            unitCount: 2, speedMs: 15.0);
        Assert.True(world.ApplyDamageToActor(doomed[0], 1.0, 20L));
        Assert.True(world.ApplyDamageToActor(doomed[1], 1.0, 20L));
        for (int t = 0; t < 200; t++) world.Tick(1.0, ReadOnlySpan<(double, double)>.Empty);
        TaskConvoyStatus doomedStatus = world.GetTaskConvoyStatus(303u);
        Assert.Equal(0, doomedStatus.Alive);
        Assert.Equal(1.0, doomedStatus.DestroyedFraction, 1e-9);
        Assert.False(doomedStatus.ArrivedAtDestination);
    }

    [Fact]
    public void TrafficWorld_Channel3_EmitsSpawnDeltaHeadingDespawnEventAckRepeatAndCapsBandwidth()
    {
        var world = new TrafficWorld(maxActors: 512, repeatIntervalSeconds: 0.25);

        // Spawn 4 distinct domains near Carpiquet heading east-northeast (~65 deg).
        uint[] airIds = world.SpawnTaskConvoy(1u, TrafficDomain.Air, "allies", 49.27, -0.36, 49.36, -0.10, 1, 75.0);
        uint[] seaIds = world.SpawnTaskConvoy(2u, TrafficDomain.Sea, "allies", 49.275, -0.35, 49.30, -0.25, 2, 9.0);
        uint[] roadIds = world.SpawnTaskConvoy(3u, TrafficDomain.Road, "axis", 49.265, -0.35, 49.28, -0.26, 2, 11.0);
        uint[] railIds = world.SpawnTaskConvoy(4u, TrafficDomain.Rail, "axis", 49.26, -0.35, 49.29, -0.24, 3, 14.0);

        world.LatLonToLocalEnu(49.27, -0.35, out double pe, out double pn);
        const long peerId = 42L;
        var packets = new List<byte[]>();

        // 1. Initial call emits TypeEntitySpawnBatch (34) with real non-zero headings.
        int bytes1 = world.BuildPeerChannel3Packets(peerId, pe, pn, 10_240.0, packets);
        Assert.True(bytes1 > 0 && packets.Count > 0);
        Assert.Equal(EntityNetProtocol.TypeEntitySpawnBatch, packets[0][0]);

        Span<EntitySpawnEntry> spawnOut = stackalloc EntitySpawnEntry[32];
        Assert.True(EntityNetProtocol.TryDecodeSpawnBatch(packets[0], spawnOut, out uint spawnSeq, out int spawnCnt));
        Assert.Equal(8, spawnCnt); // 1 air + 2 sea + 2 road + 3 rail
        for (int i = 0; i < spawnCnt; i++)
        {
            Assert.NotEqual((short)0, spawnOut[i].HeadingCdeg);
        }

        // 2. Without ACK, advancing >= 0.25 s repeats the unacked SpawnBatch!
        packets.Clear();
        world.Tick(0.30, [(pe, pn)]);
        world.BuildPeerChannel3Packets(peerId, pe, pn, 10_240.0, packets);
        Assert.Contains(packets, p => p[0] == EntityNetProtocol.TypeEntitySpawnBatch);
        uint repeatSpawnSeq = 0;
        foreach (byte[] p in packets)
            if (EntityNetProtocol.TryReadBatchHeader(p, EntityNetProtocol.TypeEntitySpawnBatch, out uint s, out _))
                repeatSpawnSeq = s;
        Assert.True(repeatSpawnSeq > spawnSeq);

        // 3. ACK spawn -> next cadence step emits TypeEntityStateDelta (35) with accurate non-zero headings & rail CarCount!
        Span<byte> ackBuf = stackalloc byte[EntityNetProtocol.AckPacketSize];
        var ackMsg = new EntityAckMessage(repeatSpawnSeq, 1u);
        int ackLen = EntityNetProtocol.WriteAck(in ackMsg, ackBuf);
        Assert.True(world.TryHandlePeerAckPacket(peerId, ackBuf.Slice(0, ackLen)));

        packets.Clear();
        world.Tick(0.25, [(pe, pn)]);
        world.BuildPeerChannel3Packets(peerId, pe, pn, 10_240.0, packets);
        Assert.DoesNotContain(packets, p => p[0] == EntityNetProtocol.TypeEntitySpawnBatch);
        byte[]? deltaPkt = packets.Find(p => p[0] == EntityNetProtocol.TypeEntityStateDelta);
        Assert.NotNull(deltaPkt);

        Assert.True(EntityNetProtocol.TryReadBatchHeader(deltaPkt!, EntityNetProtocol.TypeEntityStateDelta, out _, out ushort dCount));
        Assert.Equal(8, dCount);
        int off = EntityNetProtocol.BatchHeaderSize;
        bool sawAir = false, sawSea = false, sawRoad = false, sawRail = false;
        for (int i = 0; i < dCount; i++)
        {
            Assert.True(EntityNetProtocol.TryDecodeDeltaEntry(deltaPkt!, ref off, out byte dom, out AirProxyDelta a, out RoadVehicleDelta r, out TrainConsistDelta tr, out VesselDelta v));
            if (dom == EntityNetProtocol.DomainAir)
            {
                sawAir = true;
                Assert.Equal(airIds[0], a.ActorId32);
                Assert.NotEqual((byte)0, a.HeadingByte);
            }
            else if (dom == EntityNetProtocol.DomainSea)
            {
                sawSea = true;
                Assert.True(v.CourseCdeg > 0 && v.CourseCdeg < 36000, $"Expected non-zero vessel course, got {v.CourseCdeg}");
            }
            else if (dom == EntityNetProtocol.DomainRoad)
            {
                sawRoad = true;
                Assert.True(r.ProgressDm > 0u);
            }
            else if (dom == EntityNetProtocol.DomainTrain)
            {
                sawRail = true;
                Assert.Equal(3, tr.CarCount);
            }
        }
        Assert.True(sawAir && sawSea && sawRoad && sawRail);

        // 4. Destroy sea tanker (seaIds[1] has Fuel cargo) -> emits HullBreak (Param1=1), Kill, and DespawnBatch!
        Assert.True(world.ApplyDamageToActor(seaIds[1], 1.0, attackerPeerId: 77L));
        packets.Clear();
        world.Tick(0.10, [(pe, pn)]);
        world.BuildPeerChannel3Packets(peerId, pe, pn, 10_240.0, packets);

        bool sawHullBreak = false, sawKill = false, sawDespawn = false;
        uint highestSeq = 0;
        Span<uint> despawnOut = stackalloc uint[16];
        foreach (byte[] pkt in packets)
        {
            if (pkt[0] == EntityNetProtocol.TypeEntityEvent && EntityNetProtocol.TryDecodeEvent(pkt, out EntityEventMessage ev))
            {
                if (ev.Sequence > highestSeq) highestSeq = ev.Sequence;
                if (ev.ActorId == seaIds[1] && ev.Kind == EntityEventKind.HullBreak)
                {
                    sawHullBreak = true;
                    Assert.Equal((ushort)1, ev.Param1); // Fuel tanker BLEVE flag
                }
                if (ev.ActorId == seaIds[1] && ev.Kind == EntityEventKind.Kill) sawKill = true;
            }
            else if (pkt[0] == EntityNetProtocol.TypeEntityDespawnBatch
                && EntityNetProtocol.TryDecodeDespawnBatch(pkt, despawnOut, out uint dsSeq, out int dsCnt))
            {
                if (dsSeq > highestSeq) highestSeq = dsSeq;
                for (int i = 0; i < dsCnt; i++)
                    if (despawnOut[i] == seaIds[1]) sawDespawn = true;
            }
        }
        Assert.True(sawHullBreak && sawKill && sawDespawn);

        // 5. Without ACK, event + despawn repeat after >= 0.25 s; after ACK, they stop repeating!
        packets.Clear();
        world.Tick(0.30, [(pe, pn)]);
        world.BuildPeerChannel3Packets(peerId, pe, pn, 10_240.0, packets);
        Assert.Contains(packets, p => p[0] == EntityNetProtocol.TypeEntityEvent);
        Assert.Contains(packets, p => p[0] == EntityNetProtocol.TypeEntityDespawnBatch);

        uint latestSeq = highestSeq;
        foreach (byte[] pkt in packets)
        {
            if (pkt[0] == EntityNetProtocol.TypeEntityEvent && EntityNetProtocol.TryDecodeEvent(pkt, out EntityEventMessage ev) && ev.Sequence > latestSeq) latestSeq = ev.Sequence;
            else if (EntityNetProtocol.TryReadBatchHeader(pkt, EntityNetProtocol.TypeEntityDespawnBatch, out uint s, out _) && s > latestSeq) latestSeq = s;
        }
        world.HandlePeerAck(peerId, new EntityAckMessage(latestSeq, 1u));

        packets.Clear();
        world.Tick(0.30, [(pe, pn)]);
        world.BuildPeerChannel3Packets(peerId, pe, pn, 10_240.0, packets);
        Assert.DoesNotContain(packets, p => p[0] == EntityNetProtocol.TypeEntityEvent);
        Assert.DoesNotContain(packets, p => p[0] == EntityNetProtocol.TypeEntityDespawnBatch);

        // 6. Late joiner never receives the already-destroyed ship in its spawn batch.
        var latePackets = new List<byte[]>();
        world.BuildPeerChannel3Packets(peerId: 999L, pe, pn, 10_240.0, latePackets);
        foreach (byte[] pkt in latePackets)
        {
            if (pkt[0] == EntityNetProtocol.TypeEntitySpawnBatch
                && EntityNetProtocol.TryDecodeSpawnBatch(pkt, spawnOut, out _, out int sc))
            {
                for (int i = 0; i < sc; i++) Assert.NotEqual(seaIds[1], spawnOut[i].ActorId32);
            }
        }
        Assert.Equal(2, roadIds.Length);
        Assert.Equal(3, railIds.Length);
    }

    [Fact]
    public void TrafficWorld_Channel3_EnforcesNominal6KBsAndBurst10KBsBandwidthCap()
    {
        var world = new TrafficWorld(maxActors: 1024);
        // Cluster 300 moving actors directly around the peer at (0, 0) to saturate Channel 3.
        for (uint t = 1; t <= 30; t++)
        {
            world.SpawnTaskConvoy(t, TrafficDomain.Road, "axis", 49.27, -0.36 + t * 0.001, 49.30, -0.20, 10, 10.0);
        }

        world.LatLonToLocalEnu(49.27, -0.35, out double pe, out double pn);
        const long peerId = 7L;
        int maxPktSeen = 0;
        long burstBytes = 0;
        uint highestSeq = 0;

        EntityPacketSink sink = (peerSlot, pkt) =>
        {
            _ = peerSlot;
            if (pkt.Length > maxPktSeen) maxPktSeen = pkt.Length;
            burstBytes += pkt.Length;
            if (EntityNetProtocol.TryReadBatchHeader(pkt, pkt[0], out uint s, out _) && s > highestSeq) highestSeq = s;
        };

        // Initial burst at dt = 0 must stay <= 10 KB/s burst cap and <= 1,100 B/packet.
        for (int i = 0; i < 10; i++)
        {
            world.EmitPeerChannel3Packets(peerId, pe, pn, EntityInterestScheduler.DefaultBurstBytes, sink);
            if (highestSeq > 0) world.HandlePeerAck(peerId, new EntityAckMessage(highestSeq, 1u));
        }
        Assert.True(maxPktSeen <= EntityNetProtocol.MaxPacketBytes);
        Assert.True(burstBytes <= EntityInterestScheduler.DefaultBurstBytes, $"Burst {burstBytes} exceeded 10 KB cap");

        // Sustained 10 seconds at 10 Hz under full saturation must stay <= 6 KB/s nominal!
        long bytesBefore = world.GetPeerBytesSent(peerId);
        (double EastM, double NorthM)[] players = [(pe, pn)];
        for (int step = 0; step < 100; step++)
        {
            world.Tick(0.1, players);
            world.EmitPeerChannel3Packets(peerId, pe, pn, 4_096.0, sink);
            if (highestSeq > 0) world.HandlePeerAck(peerId, new EntityAckMessage(highestSeq, 1u));
        }

        double sustainedBytesPerSec = (world.GetPeerBytesSent(peerId) - bytesBefore) / 10.0;
        Assert.True(sustainedBytesPerSec > 1_000.0, $"Expected active traffic flow, got {sustainedBytesPerSec:F1} B/s");
        Assert.True(sustainedBytesPerSec <= EntityInterestScheduler.DefaultNominalBytesPerSecond + 1.0,
            $"Sustained rate {sustainedBytesPerSec:F1} B/s exceeded 6 KB/s nominal cap");
    }

    [Fact]
    public void TrafficWorld_SteadyStateTickAndEmit_AllocatesZeroBytes()
    {
        OperationDefinition op = LoadNormandyOperation();
        var world = new TrafficWorld(maxActors: 4096);
        Assert.Equal(2000, world.SeedOperationAo(op, airfields: null, TrafficDensityPreset.High, seed: 2026UL));
        world.SpawnTaskConvoy(55u, TrafficDomain.Road, "axis", 49.15, -0.50, 49.20, -0.30, 6, 10.0);

        (double EastM, double NorthM)[] players =
        [
            (-40_000.0, 20_000.0), (10_000.0, 5_000.0), (50_000.0, -10_000.0), (-15_000.0, 90_000.0),
        ];
        uint[] highestAck = new uint[players.Length];
        int currentPeerIdx = 0;
        EntityPacketSink sink = (peerSlot, pkt) =>
        {
            _ = peerSlot;
            if (EntityNetProtocol.TryReadBatchHeader(pkt, pkt[0], out uint s, out _) && s > highestAck[currentPeerIdx])
                highestAck[currentPeerIdx] = s;
        };

        // Warm up JIT and stabilize peer known-actor sets.
        for (int t = 0; t < 30; t++)
        {
            world.Tick(0.1, players);
            for (int p = 0; p < players.Length; p++)
            {
                currentPeerIdx = p;
                world.EmitPeerChannel3Packets(p + 1L, players[p].EastM, players[p].NorthM, 2048.0, sink);
                if (highestAck[p] > 0) world.HandlePeerAck(p + 1L, new EntityAckMessage(highestAck[p], 1u));
            }
            _ = world.GetTaskConvoyStatus(55u);
        }

        long allocated = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int t = 0; t < 60; t++)
            {
                world.Tick(0.1, players);
                for (int p = 0; p < players.Length; p++)
                {
                    currentPeerIdx = p;
                    world.EmitPeerChannel3Packets(p + 1L, players[p].EastM, players[p].NorthM, 2048.0, sink);
                    if (highestAck[p] > 0) world.HandlePeerAck(p + 1L, new EntityAckMessage(highestAck[p], 1u));
                }
                _ = world.GetTaskConvoyStatus(55u);
            }
        });
        Assert.Equal(0L, allocated);
    }

    [Fact]
    public void TrafficWorld_PeerMovesOutOfRange_DespawnsAndCleansUpOnRemovePeer()
    {
        var world = new TrafficWorld(maxActors: 128, repeatIntervalSeconds: 0.25);
        uint[] ids = world.SpawnTaskConvoy(77u, TrafficDomain.Road, "axis", 49.27, -0.35, 49.30, -0.25, 2, 10.0);
        world.LatLonToLocalEnu(49.27, -0.35, out double pe, out double pn);

        var pkts = new List<byte[]>();
        world.BuildPeerChannel3Packets(100L, pe, pn, 10_240.0, pkts);
        Assert.Equal(2, world.GetPeerKnownActorCount(100L));
        Assert.True(EntityNetProtocol.TryReadBatchHeader(pkts[0], EntityNetProtocol.TypeEntitySpawnBatch, out uint s1, out _));
        world.HandlePeerAck(100L, new EntityAckMessage(s1, 1u));

        // Move peer 40 km away (outside 15 km + 2 km despawn hysteresis) -> emits TypeEntityDespawnBatch.
        pkts.Clear();
        world.Tick(0.30, [(pe + 40_000.0, pn)]);
        world.BuildPeerChannel3Packets(100L, pe + 40_000.0, pn, 10_240.0, pkts);
        byte[]? despawn = pkts.Find(p => p[0] == EntityNetProtocol.TypeEntityDespawnBatch);
        Assert.NotNull(despawn);
        Span<uint> outIds = stackalloc uint[8];
        Assert.True(EntityNetProtocol.TryDecodeDespawnBatch(despawn!, outIds, out uint dSeq, out int dCnt));
        Assert.Equal(2, dCnt);
        Assert.Contains(ids[0], outIds.Slice(0, dCnt).ToArray());

        // ACK despawn -> known actor count drops to 0.
        world.HandlePeerAck(100L, new EntityAckMessage(dSeq, 1u));
        Assert.Equal(0, world.GetPeerKnownActorCount(100L));

        // RemovePeer releases slot cleanly.
        world.RemovePeer(100L);
        Assert.Equal(0L, world.GetPeerBytesSent(100L));
    }

    [Fact]
    public void TrafficWorld_OptionalRoadGraphAndMaritimeCatalog_SeedAndStepCleanly()
    {
        OperationDefinition op = LoadNormandyOperation();
        string lanesPath = Path.Combine(RepoRoot(), "game", "assets", "traffic", "maritime_lanes.json");
        MaritimeLaneCatalog maritime = MaritimeLaneCatalog.LoadJson(lanesPath);

        RoadNode[] nodes = [new(1UL, 0.0, 0.0, 0), new(2UL, 6_000.0, 4_000.0, 1)];
        RoadEdge[] edges = [new(10UL, 0, 1, 7_211_102, 0, 2, 750, RoadClass.Primary, RoadEdgeFlags.Bridge, 4242UL)];
        RoadVertex[] verts = [new(0.0, 0.0), new(6_000.0, 4_000.0)];
        var roadGraph = new RoadNetworkGraph(nodes, edges, verts);

        var world = new TrafficWorld(maxActors: 1024, roadGraph: roadGraph, maritimeLanes: maritime);
        int count = world.SeedOperationAo(op, airfields: null, TrafficDensityPreset.Low, seed: 314159UL);
        Assert.True(count > 200);

        // Collapsing bridge 4242 halts road actors assigned to that bridge edge without crashing.
        Assert.Equal(1, roadGraph.SetBridgeCollapsed(4242UL, true));
        world.Tick(1.0, [(1000.0, 1000.0)]);
        Assert.Equal(count, world.AliveActorCount);
    }

    [Fact]
    public void TrafficWorld_DenseClusterOverMaxKnownPerPeer_NeverOverflowsPeerTracking()
    {
        var world = new TrafficWorld(maxActors: 700, maxPeers: 4, nominalBytesPerSecond: 100_000.0, burstBytes: 100_000.0);
        for (uint t = 1; t <= 30; t++)
        {
            world.SpawnTaskConvoy(t, TrafficDomain.Road, "axis", 49.27, -0.35 + t * 0.0002, 49.29, -0.30, 20, 8.0);
        }
        Assert.Equal(600, world.ActorCount);

        world.LatLonToLocalEnu(49.27, -0.35, out double pe, out double pn);
        var p1Packets = new List<byte[]>();
        var p2Packets = new List<byte[]>();
        for (int step = 0; step < 5; step++)
        {
            world.Tick(0.1, [(pe, pn)]);
            world.BuildPeerChannel3Packets(1L, pe, pn, 50_000.0, p1Packets);
            world.BuildPeerChannel3Packets(2L, pe, pn, 50_000.0, p2Packets);
        }

        Assert.Equal(512, world.GetPeerKnownActorCount(1L));
        Assert.Equal(512, world.GetPeerKnownActorCount(2L));
    }
}

[Collection(WallClockCollection.Name)]
[Trait("Category", WallClockCollection.Name)]
public sealed class TrafficWorldTimingTests
{
    private readonly Xunit.Abstractions.ITestOutputHelper _output;

    public TrafficWorldTimingTests(Xunit.Abstractions.ITestOutputHelper output) => _output = output;

    private static string RepoRoot()
    {
        var dir = new DirectoryInfo(AppContext.BaseDirectory);
        while (dir is not null && !File.Exists(Path.Combine(dir.FullName, "AGENTS.md"))) dir = dir.Parent;
        Assert.NotNull(dir);
        return dir!.FullName;
    }

    [Fact]
    public void TrafficWorld_2000Actors_64SpreadOutPlayers_TicksUnder5MsMedian()
    {
        string opPath = Path.Combine(RepoRoot(), "game", "assets", "online_operations", "normandy-breakout-1944.json");
        OperationDefinition op = OperationDefinition.Parse(File.ReadAllText(opPath));

        var world = new TrafficWorld(maxActors: 4096, maxPeers: 64);
        int seeded = world.SeedOperationAo(op, airfields: null, TrafficDensityPreset.High, seed: 642000UL);
        Assert.True(seeded >= 2000, $"Expected >= 2000 seeded actors, got {seeded}");

        // Spread 64 players uniformly across the 200-350 km operation AO box (8 x 8 grid).
        world.LatLonToLocalEnu(op.AoBounds.MinLat, op.AoBounds.MinLon, out double swE, out double swN);
        world.LatLonToLocalEnu(op.AoBounds.MaxLat, op.AoBounds.MaxLon, out double neE, out double neN);
        double minE = DeterministicMath.Min(swE, neE), maxE = DeterministicMath.Max(swE, neE);
        double minN = DeterministicMath.Min(swN, neN), maxN = DeterministicMath.Max(swN, neN);

        var players = new (double EastM, double NorthM)[64];
        for (int gy = 0; gy < 8; gy++)
        {
            for (int gx = 0; gx < 8; gx++)
            {
                double fx = (gx + 0.5) / 8.0;
                double fy = (gy + 0.5) / 8.0;
                players[gy * 8 + gx] = (minE + (maxE - minE) * fx, minN + (maxN - minN) * fy);
            }
        }

        // Warm up tiered JIT completely before measuring.
        for (int i = 0; i < 40; i++)
        {
            world.Tick(0.1, players);
        }

        const int samples = 100;
        double[] tickMs = new double[samples];
        double freqToMs = 1000.0 / Stopwatch.Frequency;
        for (int i = 0; i < samples; i++)
        {
            long t0 = Stopwatch.GetTimestamp();
            world.Tick(0.1, players);
            long t1 = Stopwatch.GetTimestamp();
            tickMs[i] = (t1 - t0) * freqToMs;
        }

        Array.Sort(tickMs);
        double medianMs = tickMs[samples / 2];
        double p95Ms = tickMs[(int)(samples * 0.95)];
        _output.WriteLine($"TrafficWorld 2,000 actors x 64 players: median={medianMs:F3} ms, p95={p95Ms:F3} ms (Tier0={world.TotalActiveTier0}, Tier1={world.ActiveTier1Count}, Tier2={world.ActiveTier2Count})");

        // Spec 0073 target <= 2.0 ms median; CI assertion < 5.0 ms for headroom across Debug/Release hosts.
        Assert.True(medianMs < 5.0,
            $"2,000 actors x 64 players median tick {medianMs:F3} ms (p95={p95Ms:F3} ms) exceeded 5.0 ms CI ceiling.");
    }
}
