using System;
using System.Collections.Generic;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Net;

/// <summary>Snapshot of scheduler telemetry and cross-peer cache statistics.</summary>
public readonly struct DestructionSchedulerStats
{
    public long PacketsSent { get; init; }
    public long BytesSent { get; init; }
    public long DeltaPacketsSent { get; init; }
    public long FullChunkPacketsSent { get; init; }
    public long BlockSummaryPacketsSent { get; init; }
    public long LandmarkPacketsSent { get; init; }
    public long DetonationPacketsSent { get; init; }
    public long DeltaCacheHits { get; init; }
    public long DeltaCacheMisses { get; init; }
    public long FullCacheHits { get; init; }
    public long FullCacheMisses { get; init; }
    public long BlockCacheHits { get; init; }
    public long BlockCacheMisses { get; init; }
    public long AcksAccepted { get; init; }
    public long AcksRateLimited { get; init; }
}

/// <summary>
/// Engine-free interest-prioritised destruction sync scheduler (spec 0022 D3.2, ADR-0016,
/// research §3.3). Tracks per-peer cell/block/landmark acknowledgements, enforces a
/// 4 KB/s nominal / 8 KB/s burst token bucket per peer, prioritises by distance + velocity
/// look-ahead + altitude, evicts exited cells with hysteresis (cancelling in-flight sync),
/// and caches encoded deltas/chunks across peers sharing the same revision pair.
/// </summary>
public sealed partial class DestructionInterestScheduler
{
    public const double ImmediateCellRadiusM = 3_000.0;
    public const double PrefetchCellRadiusM = 8_000.0;
    public const double CellEvictRadiusM = 10_000.0; // 8 km + 2 km hysteresis
    public const double BlockMinRadiusM = 8_000.0;
    public const double BlockMaxRadiusM = 24_000.0;
    public const double BlockEvictRadiusM = 27_000.0; // 24 km + 3 km hysteresis
    public const double LandmarkRadiusM = 42_000.0;
    public const double DetonationRadiusM = 15_000.0;

    public const double LookaheadSeconds = 10.0;
    public const double MaxLookaheadM = 2_000.0;
    public const double LowAltitudeBoostAglM = 1_500.0;
    public const double HighAltitudeReduceAglM = 3_000.0;

    public const double DefaultNominalBytesPerSecond = 4_096.0;
    public const double DefaultBurstBytes = 8_192.0;

    public const int MaxTrackedCellsPerPeer = 96;
    public const int MaxTrackedBlocksPerPeer = 48;
    public const int MaxAcksPerSecondPerPeer = 20;
    public const byte DefaultBlockGridSize = 16;

    private const double Tier0RetrySeconds = 0.20;
    private const double Tier1CadenceSeconds = 0.20;
    private const double Tier1RetrySeconds = 0.45;
    private const double Tier2CadenceSeconds = 0.50;
    private const double Tier2RetrySeconds = 1.00;
    private const double LandmarkCadenceSeconds = 0.20;
    private const double LandmarkRetrySeconds = 0.35;
    private const int MaxCacheEntries = 512;

    private enum WorkKind : byte
    {
        CellImmediate = 0,
        Landmark = 1,
        CellPrefetch = 2,
        BlockSummary = 3,
    }

    private struct WorkItem
    {
        public WorkKind Kind;
        public long Key;
        public int X;
        public int Y;
        public uint TargetRev;
        public double Priority;
    }

    private struct InFlightState
    {
        public uint TargetRev;
        public int NextChunkIndex;
        public int ChunkCount;
        public double LastSentAt;
        public bool IsFull;
    }

    private sealed partial class PeerState
    {
        public long PeerId;
        public double EastM;
        public double NorthM;
        public double AglM;
        public double VelEastMs;
        public double VelNorthMs;
        public double FocusEastM;
        public double FocusNorthM;
        public double DirEast;
        public double DirNorth;
        public bool HasVelocityDir;
        public bool HasPose;

        public double TokensBytes;
        public double LastTier1PassAt = double.NegativeInfinity;
        public double LastTier2PassAt = double.NegativeInfinity;
        public double LastLandmarkPassAt = double.NegativeInfinity;

        public readonly Dictionary<long, uint> AckedCellRev = new(32);
        public readonly Dictionary<long, uint> AckedBlockRev = new(16);
        public uint AckedLandmarkRev;

        public readonly Dictionary<long, InFlightState> CellInFlight = new(16);
        public readonly Dictionary<long, InFlightState> BlockInFlight = new(8);
        public InFlightState LandmarkInFlight;

        public double AckWindowStart = double.NegativeInfinity;
        public int AcksInWindow;

        public long BytesSent;
        public long PacketsSent;
    }

    private readonly record struct DeltaCacheKey(long CellKey, uint FromRev, uint ToRev);
    private readonly record struct FullCacheKey(long CellKey, uint ToRev);
    private readonly record struct BlockCacheKey(long BlockKey, uint BlockRev);

    private readonly double _nominalBytesPerSecond;
    private readonly double _burstBytes;
    private readonly byte _blockGridSize;
    private readonly Dictionary<long, PeerState> _peers = new();
    private readonly List<long> _peerOrder = new();
    private readonly Dictionary<ulong, (double East, double North)> _landmarkPositions = new();

    // Cross-peer packet caches keyed by revision.
    private readonly Dictionary<DeltaCacheKey, byte[]?> _deltaCache = new(128);
    private readonly Dictionary<FullCacheKey, byte[][]> _fullCache = new(64);
    private readonly Dictionary<BlockCacheKey, byte[]> _blockCache = new(64);
    private uint _cachedAllLandmarksRev;
    private byte[][]? _cachedAllLandmarksPackets;

    // Reusable per-tick scratch buffers to keep steady-state allocations minimal.
    private readonly List<WorkItem> _workScratch = new(128);
    private readonly List<long> _evictScratch = new(32);
    private readonly Dictionary<long, (int BlockX, int BlockY, uint BlockRev)> _activeBlocksScratch = new(64);
    private readonly CellDeltaEntry[] _deltaRingScratch = new CellDeltaEntry[WorldDestructionState.DeltaRingCapacity];
    private readonly BuildingWireEntry[] _wireEntryScratch = new BuildingWireEntry[WorldDestructionState.DefaultMaxTrackedPerCell];
    private readonly BuildingWireEntry[] _landmarkScratch = new BuildingWireEntry[512];
    private readonly BuildingWireEntry[] _towerScratch = new BuildingWireEntry[256];
    private readonly byte[] _blockGridScratch = new byte[16 * 16];

    private long _packetsSent;
    private long _bytesSent;
    private long _deltaPacketsSent;
    private long _fullChunkPacketsSent;
    private long _blockSummaryPacketsSent;
    private long _landmarkPacketsSent;
    private long _detonationPacketsSent;
    private long _deltaCacheHits;
    private long _deltaCacheMisses;
    private long _fullCacheHits;
    private long _fullCacheMisses;
    private long _blockCacheHits;
    private long _blockCacheMisses;
    private long _acksAccepted;
    private long _acksRateLimited;

    public DestructionInterestScheduler(
        double nominalBytesPerSecond = DefaultNominalBytesPerSecond,
        double burstBytes = DefaultBurstBytes,
        byte blockGridSize = DefaultBlockGridSize)
    {
        if (nominalBytesPerSecond <= 0.0 || !double.IsFinite(nominalBytesPerSecond))
        {
            throw new ArgumentOutOfRangeException(nameof(nominalBytesPerSecond));
        }

        if (burstBytes < DestructionNetProtocol.MaxPacketBytes || !double.IsFinite(burstBytes))
        {
            throw new ArgumentOutOfRangeException(nameof(burstBytes),
                $"Burst must be >= {DestructionNetProtocol.MaxPacketBytes} bytes.");
        }

        if (blockGridSize != 8 && blockGridSize != 16)
        {
            throw new ArgumentOutOfRangeException(nameof(blockGridSize), "GridSize must be 8 or 16.");
        }

        _nominalBytesPerSecond = nominalBytesPerSecond;
        _burstBytes = burstBytes;
        _blockGridSize = blockGridSize;
    }

    public int PeerCount => _peers.Count;
    public double NominalBytesPerSecond => _nominalBytesPerSecond;
    public double BurstBytes => _burstBytes;

    public DestructionSchedulerStats GetStats() => new()
    {
        PacketsSent = _packetsSent,
        BytesSent = _bytesSent,
        DeltaPacketsSent = _deltaPacketsSent,
        FullChunkPacketsSent = _fullChunkPacketsSent,
        BlockSummaryPacketsSent = _blockSummaryPacketsSent,
        LandmarkPacketsSent = _landmarkPacketsSent,
        DetonationPacketsSent = _detonationPacketsSent,
        DeltaCacheHits = _deltaCacheHits,
        DeltaCacheMisses = _deltaCacheMisses,
        FullCacheHits = _fullCacheHits,
        FullCacheMisses = _fullCacheMisses,
        BlockCacheHits = _blockCacheHits,
        BlockCacheMisses = _blockCacheMisses,
        AcksAccepted = _acksAccepted,
        AcksRateLimited = _acksRateLimited,
    };

    /// <summary>Registers known landmark positions (theatre-local metres) for 0–42 km filtering.</summary>
    public void RegisterLandmarkPositions(IEnumerable<KeyValuePair<ulong, (double East, double North)>> positions)
    {
        _landmarkPositions.Clear();
        foreach (KeyValuePair<ulong, (double East, double North)> kvp in positions)
        {
            _landmarkPositions[kvp.Key] = kvp.Value;
        }
    }

    public void RegisterLandmarkPosition(ulong landmarkKey, double eastM, double northM) =>
        _landmarkPositions[landmarkKey] = (eastM, northM);

    public void AddPeer(long peerId)
    {
        if (_peers.ContainsKey(peerId))
        {
            return;
        }

        _peers.Add(peerId, new PeerState
        {
            PeerId = peerId,
            TokensBytes = _burstBytes,
        });
        _peerOrder.Add(peerId);
    }

    public bool RemovePeer(long peerId)
    {
        if (!_peers.Remove(peerId))
        {
            return false;
        }

        _peerOrder.Remove(peerId);
        return true;
    }

    public void UpdatePeerPose(
        long peerId,
        double eastM,
        double northM,
        double aglM,
        double velEastMs,
        double velNorthMs)
    {
        if (!_peers.TryGetValue(peerId, out PeerState? peer))
        {
            return;
        }

        peer.EastM = eastM;
        peer.NorthM = northM;
        peer.AglM = aglM;
        peer.VelEastMs = velEastMs;
        peer.VelNorthMs = velNorthMs;
        peer.HasPose = true;

        double lookE = velEastMs * LookaheadSeconds;
        double lookN = velNorthMs * LookaheadSeconds;
        double lookLen = DeterministicMath.Sqrt(lookE * lookE + lookN * lookN);
        if (lookLen > MaxLookaheadM)
        {
            double scale = MaxLookaheadM / lookLen;
            lookE *= scale;
            lookN *= scale;
        }

        peer.FocusEastM = eastM + lookE;
        peer.FocusNorthM = northM + lookN;

        double speed = DeterministicMath.Sqrt(velEastMs * velEastMs + velNorthMs * velNorthMs);
        if (speed > 10.0)
        {
            peer.DirEast = velEastMs / speed;
            peer.DirNorth = velNorthMs / speed;
            peer.HasVelocityDir = true;
        }
        else
        {
            peer.DirEast = 0.0;
            peer.DirNorth = 0.0;
            peer.HasVelocityDir = false;
        }
    }

    public uint GetPeerAckedCellRev(long peerId, int cellX, int cellY) =>
        _peers.TryGetValue(peerId, out PeerState? peer)
        && peer.AckedCellRev.TryGetValue(StructureIdentity.PackCellKey(cellX, cellY), out uint rev)
            ? rev
            : 0u;

    public uint GetPeerAckedBlockRev(long peerId, int blockX, int blockY) =>
        _peers.TryGetValue(peerId, out PeerState? peer)
        && peer.AckedBlockRev.TryGetValue(StructureIdentity.PackCellKey(blockX, blockY), out uint rev)
            ? rev
            : 0u;

    public uint GetPeerAckedLandmarkRev(long peerId) =>
        _peers.TryGetValue(peerId, out PeerState? peer) ? peer.AckedLandmarkRev : 0u;

    public int GetPeerTrackedCellCount(long peerId) =>
        _peers.TryGetValue(peerId, out PeerState? peer) ? peer.AckedCellRev.Count : 0;

    public bool HasPeerInFlightCell(long peerId, int cellX, int cellY) =>
        _peers.TryGetValue(peerId, out PeerState? peer)
        && peer.CellInFlight.ContainsKey(StructureIdentity.PackCellKey(cellX, cellY));

    public long GetPeerBytesSent(long peerId) =>
        _peers.TryGetValue(peerId, out PeerState? peer) ? peer.BytesSent : 0L;

    public double GetPeerTokensBytes(long peerId) =>
        _peers.TryGetValue(peerId, out PeerState? peer) ? peer.TokensBytes : 0.0;

    /// <summary>
    /// Processes a client <see cref="DestructionNetProtocol.TypeStructAck"/> packet,
    /// rate-limited and validated against the peer's active interest radius and authoritative revisions.
    /// </summary>
    public bool OnPeerAck(
        long peerId,
        double nowSeconds,
        in NetStructureAck ack,
        WorldDestructionState state)
    {
        if (!_peers.TryGetValue(peerId, out PeerState? peer))
        {
            return false;
        }

        if (nowSeconds - peer.AckWindowStart >= 1.0)
        {
            peer.AckWindowStart = nowSeconds;
            peer.AcksInWindow = 0;
        }

        if (peer.AcksInWindow >= MaxAcksPerSecondPerPeer)
        {
            _acksRateLimited++;
            return false;
        }

        peer.AcksInWindow++;
        _acksAccepted++;

        if (ack.HasLandmarkRev
            && ack.LandmarkRev > peer.AckedLandmarkRev
            && ack.LandmarkRev <= state.LandmarkRevision)
        {
            peer.AckedLandmarkRev = ack.LandmarkRev;
            if (peer.LandmarkInFlight.TargetRev <= ack.LandmarkRev)
            {
                peer.LandmarkInFlight = default;
            }
        }

        if (ack.Cells is not null)
        {
            for (int i = 0; i < ack.Cells.Length; i++)
            {
                NetStructureCellAck cellAck = ack.Cells[i];
                uint authRev = state.GetCellRevision(cellAck.CellX, cellAck.CellY);
                if (cellAck.AckedRev == 0 || cellAck.AckedRev > authRev)
                {
                    continue;
                }

                if (peer.HasPose && !IsCellWithinRadius(peer, cellAck.CellX, cellAck.CellY, CellEvictRadiusM))
                {
                    continue;
                }

                long key = StructureIdentity.PackCellKey(cellAck.CellX, cellAck.CellY);
                if (peer.AckedCellRev.TryGetValue(key, out uint existing))
                {
                    if (cellAck.AckedRev > existing)
                    {
                        peer.AckedCellRev[key] = cellAck.AckedRev;
                    }
                }
                else if (peer.AckedCellRev.Count < MaxTrackedCellsPerPeer)
                {
                    peer.AckedCellRev.Add(key, cellAck.AckedRev);
                }

                if (peer.CellInFlight.TryGetValue(key, out InFlightState inFlight)
                    && inFlight.TargetRev <= cellAck.AckedRev)
                {
                    peer.CellInFlight.Remove(key);
                }
            }
        }

        if (ack.Blocks is not null)
        {
            for (int i = 0; i < ack.Blocks.Length; i++)
            {
                NetStructureBlockAck blockAck = ack.Blocks[i];
                if (blockAck.AckedRev == 0)
                {
                    continue;
                }

                if (peer.HasPose && !IsBlockWithinRadius(peer, blockAck.BlockX, blockAck.BlockY, BlockEvictRadiusM))
                {
                    continue;
                }

                long key = StructureIdentity.PackCellKey(blockAck.BlockX, blockAck.BlockY);
                if (peer.AckedBlockRev.TryGetValue(key, out uint existing))
                {
                    if (blockAck.AckedRev > existing)
                    {
                        peer.AckedBlockRev[key] = blockAck.AckedRev;
                    }
                }
                else if (peer.AckedBlockRev.Count < MaxTrackedBlocksPerPeer)
                {
                    peer.AckedBlockRev.Add(key, blockAck.AckedRev);
                }

                if (peer.BlockInFlight.TryGetValue(key, out InFlightState inFlight)
                    && inFlight.TargetRev <= blockAck.AckedRev)
                {
                    peer.BlockInFlight.Remove(key);
                }
            }
        }

        ProcessSegmentedAck(peer, in ack, state);
        return true;
    }

    /// <summary>
    /// Broadcasts a 35-byte cosmetic <see cref="DestructionNetProtocol.TypeStructDetonation"/>
    /// to every peer within <see cref="DetonationRadiusM"/> (15 km). Never mutates building state.
    /// </summary>
    public int BroadcastDetonation(
        in NetStructureDetonation detonation,
        double localEastM,
        double localNorthM,
        Action<long, byte[]> sendPacket)
    {
        if (_peers.Count == 0)
        {
            return 0;
        }

        byte[]? encoded = null;
        int sent = 0;
        double maxDistSq = DetonationRadiusM * DetonationRadiusM;

        for (int i = 0; i < _peerOrder.Count; i++)
        {
            long peerId = _peerOrder[i];
            PeerState peer = _peers[peerId];
            if (!peer.HasPose)
            {
                continue;
            }

            double dx = localEastM - peer.EastM;
            double dy = localNorthM - peer.NorthM;
            if (dx * dx + dy * dy > maxDistSq)
            {
                continue;
            }

            encoded ??= DestructionNetProtocol.EncodeDetonation(in detonation);
            sendPacket(peerId, encoded);
            peer.BytesSent += encoded.Length;
            peer.PacketsSent++;
            _bytesSent += encoded.Length;
            _packetsSent++;
            _detonationPacketsSent++;
            sent++;
        }

        return sent;
    }

    /// <summary>
    /// Runs one scheduler pass (typically called at 10 Hz / 100 ms intervals).
    /// Refills peer token buckets, evicts distant cells/blocks with hysteresis, scores dirty
    /// interest work items, and emits MTU-safe packets via <paramref name="sendPacket"/>.
    /// </summary>
    public int Tick(
        double nowSeconds,
        double dtSeconds,
        WorldDestructionState state,
        Action<long, byte[]> sendPacket)
    {
        if (_peers.Count == 0)
        {
            return 0;
        }

        if (dtSeconds < 0.0) dtSeconds = 0.0;
        if (_deltaCache.Count > MaxCacheEntries) _deltaCache.Clear();
        if (_fullCache.Count > MaxCacheEntries) _fullCache.Clear();
        if (_blockCache.Count > MaxCacheEntries) _blockCache.Clear();

        // Build active 8 km L2 block list once per tick across all dirty 2 km cells.
        _activeBlocksScratch.Clear();
        int activeCells = state.ActiveCellCount;
        for (int i = 0; i < activeCells; i++)
        {
            ActiveCellSnapshotInfo info = state.GetActiveCellInfo(i);
            if (info.Revision == 0)
            {
                continue;
            }

            int bx = FloorDiv(info.CellX, 4);
            int by = FloorDiv(info.CellY, 4);
            long bKey = StructureIdentity.PackCellKey(bx, by);
            if (_activeBlocksScratch.TryGetValue(bKey, out var existing))
            {
                _activeBlocksScratch[bKey] = (bx, by, unchecked(existing.BlockRev + info.Revision));
            }
            else
            {
                _activeBlocksScratch.Add(bKey, (bx, by, info.Revision));
            }
        }

        int totalPacketsThisTick = 0;
        for (int p = 0; p < _peerOrder.Count; p++)
        {
            long peerId = _peerOrder[p];
            PeerState peer = _peers[peerId];
            peer.TokensBytes = System.Math.Min(_burstBytes, peer.TokensBytes + _nominalBytesPerSecond * dtSeconds);
            if (!peer.HasPose)
            {
                continue;
            }

            EvictOutOfRange(peer);

            if (activeCells == 0 && state.LandmarkRevision == 0 && state.SegmentedRevision == 0)
            {
                continue;
            }

            bool runTier1 = nowSeconds - peer.LastTier1PassAt >= Tier1CadenceSeconds - 1e-6;
            bool runTier2 = nowSeconds - peer.LastTier2PassAt >= Tier2CadenceSeconds - 1e-6;
            bool runLandmarks = nowSeconds - peer.LastLandmarkPassAt >= LandmarkCadenceSeconds - 1e-6;
            if (runTier1) peer.LastTier1PassAt = nowSeconds;
            if (runTier2) peer.LastTier2PassAt = nowSeconds;
            if (runLandmarks) peer.LastLandmarkPassAt = nowSeconds;

            totalPacketsThisTick += GatherAndDispatchSegmented(peer, nowSeconds, state, runLandmarks, sendPacket);

            _workScratch.Clear();
            GatherPeerWork(peer, nowSeconds, state, runTier1, runTier2, runLandmarks);
            if (_workScratch.Count == 0)
            {
                continue;
            }

            if (_workScratch.Count > 1)
            {
                _workScratch.Sort(CompareWorkDescending);
            }

            for (int w = 0; w < _workScratch.Count; w++)
            {
                if (peer.TokensBytes < 16.0)
                {
                    break;
                }

                WorkItem item = _workScratch[w];
                int sent = item.Kind switch
                {
                    WorkKind.CellImmediate or WorkKind.CellPrefetch =>
                        DispatchCell(peer, in item, nowSeconds, state, sendPacket),
                    WorkKind.BlockSummary =>
                        DispatchBlock(peer, in item, nowSeconds, state, sendPacket),
                    WorkKind.Landmark =>
                        DispatchLandmarks(peer, in item, nowSeconds, state, sendPacket),
                    _ => 0,
                };
                totalPacketsThisTick += sent;
            }
        }

        return totalPacketsThisTick;
    }

    private void EvictOutOfRange(PeerState peer)
    {
        if (peer.AckedCellRev.Count > 0)
        {
            _evictScratch.Clear();
            foreach (long key in peer.AckedCellRev.Keys)
            {
                StructureIdentity.UnpackCellKey(key, out int cx, out int cy);
                if (!IsCellWithinRadius(peer, cx, cy, CellEvictRadiusM))
                {
                    _evictScratch.Add(key);
                }
            }

            for (int i = 0; i < _evictScratch.Count; i++)
            {
                long key = _evictScratch[i];
                peer.AckedCellRev.Remove(key);
                peer.CellInFlight.Remove(key);
            }
        }

        if (peer.CellInFlight.Count > 0)
        {
            _evictScratch.Clear();
            foreach (long key in peer.CellInFlight.Keys)
            {
                StructureIdentity.UnpackCellKey(key, out int cx, out int cy);
                if (!IsCellWithinRadius(peer, cx, cy, CellEvictRadiusM))
                {
                    _evictScratch.Add(key);
                }
            }

            for (int i = 0; i < _evictScratch.Count; i++)
            {
                peer.CellInFlight.Remove(_evictScratch[i]);
            }
        }

        if (peer.AckedBlockRev.Count > 0)
        {
            _evictScratch.Clear();
            foreach (long key in peer.AckedBlockRev.Keys)
            {
                StructureIdentity.UnpackCellKey(key, out int bx, out int by);
                if (!IsBlockWithinRadius(peer, bx, by, BlockEvictRadiusM))
                {
                    _evictScratch.Add(key);
                }
            }

            for (int i = 0; i < _evictScratch.Count; i++)
            {
                long key = _evictScratch[i];
                peer.AckedBlockRev.Remove(key);
                peer.BlockInFlight.Remove(key);
            }
        }

        if (peer.BlockInFlight.Count > 0)
        {
            _evictScratch.Clear();
            foreach (long key in peer.BlockInFlight.Keys)
            {
                StructureIdentity.UnpackCellKey(key, out int bx, out int by);
                if (!IsBlockWithinRadius(peer, bx, by, BlockEvictRadiusM))
                {
                    _evictScratch.Add(key);
                }
            }

            for (int i = 0; i < _evictScratch.Count; i++)
            {
                peer.BlockInFlight.Remove(_evictScratch[i]);
            }
        }
    }

    private void GatherPeerWork(
        PeerState peer,
        double nowSeconds,
        WorldDestructionState state,
        bool runTier1,
        bool runTier2,
        bool runLandmarks)
    {
        // 1. 2 km cells (Tier 0: 0..3 km immediate; Tier 1: 3..8 km prefetch)
        int activeCells = state.ActiveCellCount;
        double prefetchR2 = PrefetchCellRadiusM * PrefetchCellRadiusM;
        for (int i = 0; i < activeCells; i++)
        {
            ActiveCellSnapshotInfo info = state.GetActiveCellInfo(i);
            if (info.Revision == 0)
            {
                continue;
            }

            double cx = info.CellX * WorldDestructionState.CellSizeMeters + 1000.0;
            double cy = info.CellY * WorldDestructionState.CellSizeMeters + 1000.0;
            double dxA = cx - peer.EastM;
            double dyA = cy - peer.NorthM;
            double d2A = dxA * dxA + dyA * dyA;
            double dxF = cx - peer.FocusEastM;
            double dyF = cy - peer.FocusNorthM;
            double d2F = dxF * dxF + dyF * dyF;
            if (d2A > prefetchR2 && d2F > prefetchR2)
            {
                continue;
            }

            double effDist = EffectiveDistance(peer, cx, cy, out double forwardDot);
            if (effDist > PrefetchCellRadiusM)
            {
                continue;
            }

            bool isTier0 = effDist <= ImmediateCellRadiusM;
            if (!isTier0 && !runTier1)
            {
                // Still allow continuing an already-started multi-chunk transfer on Tier 1.
                if (!peer.CellInFlight.TryGetValue(info.CellKey, out InFlightState mid)
                    || !mid.IsFull
                    || mid.NextChunkIndex >= mid.ChunkCount)
                {
                    continue;
                }
            }

            uint ackedRev = peer.AckedCellRev.TryGetValue(info.CellKey, out uint r) ? r : 0u;
            if (ackedRev >= info.Revision)
            {
                continue;
            }

            double retryInterval = isTier0 ? Tier0RetrySeconds : Tier1RetrySeconds;
            bool continuingChunks = false;
            if (peer.CellInFlight.TryGetValue(info.CellKey, out InFlightState inFlight)
                && inFlight.TargetRev == info.Revision)
            {
                bool hasMoreChunks = inFlight.IsFull && inFlight.NextChunkIndex < inFlight.ChunkCount;
                if (hasMoreChunks)
                {
                    continuingChunks = true;
                }
                else if (nowSeconds - inFlight.LastSentAt < retryInterval)
                {
                    continue;
                }
            }

            double weight;
            if (isTier0)
            {
                weight = 4.0;
                if (peer.HasVelocityDir && forwardDot > 0.0)
                {
                    weight += 1.5 * forwardDot;
                }

                if (peer.AglM < LowAltitudeBoostAglM)
                {
                    weight += 1.0;
                }
            }
            else
            {
                weight = 1.5;
                if (peer.HasVelocityDir && forwardDot >= 0.70710678)
                {
                    weight += 0.75;
                }

                if (peer.AglM > HighAltitudeReduceAglM)
                {
                    weight *= 0.5;
                }
            }

            double priority = weight / (1.0 + effDist / 2000.0) + (continuingChunks ? 0.25 : 0.0);
            _workScratch.Add(new WorkItem
            {
                Kind = isTier0 ? WorkKind.CellImmediate : WorkKind.CellPrefetch,
                Key = info.CellKey,
                X = info.CellX,
                Y = info.CellY,
                TargetRev = info.Revision,
                Priority = priority,
            });
        }

        // 2. 8 km L2 blocks (Tier 2: 8..24 km)
        if (runTier2 && _activeBlocksScratch.Count > 0)
        {
            foreach (KeyValuePair<long, (int BlockX, int BlockY, uint BlockRev)> kvp in _activeBlocksScratch)
            {
                long bKey = kvp.Key;
                (int bx, int by, uint bRev) = kvp.Value;
                double blockCentreE = bx * 8000.0 + 4000.0;
                double blockCentreN = by * 8000.0 + 4000.0;
                double dist = EffectiveDistance(peer, blockCentreE, blockCentreN, out _);
                if (dist <= BlockMinRadiusM || dist > BlockMaxRadiusM)
                {
                    continue;
                }

                uint ackedRev = peer.AckedBlockRev.TryGetValue(bKey, out uint br) ? br : 0u;
                if (ackedRev >= bRev)
                {
                    continue;
                }

                if (peer.BlockInFlight.TryGetValue(bKey, out InFlightState inFlight)
                    && inFlight.TargetRev == bRev
                    && nowSeconds - inFlight.LastSentAt < Tier2RetrySeconds)
                {
                    continue;
                }

                double priority = 0.5 / (1.0 + dist / 8000.0);
                _workScratch.Add(new WorkItem
                {
                    Kind = WorkKind.BlockSummary,
                    Key = bKey,
                    X = bx,
                    Y = by,
                    TargetRev = bRev,
                    Priority = priority,
                });
            }
        }

        // 3. Landmarks (Tier 3: 0..42 km)
        if (state.LandmarkRevision > 0 && peer.AckedLandmarkRev < state.LandmarkRevision)
        {
            bool continuingLm = peer.LandmarkInFlight.TargetRev == state.LandmarkRevision
                && peer.LandmarkInFlight.NextChunkIndex < peer.LandmarkInFlight.ChunkCount;
            if (runLandmarks || continuingLm)
            {
                bool ready = continuingLm
                    || peer.LandmarkInFlight.TargetRev != state.LandmarkRevision
                    || nowSeconds - peer.LandmarkInFlight.LastSentAt >= LandmarkRetrySeconds;
                if (ready && HasAnyLandmarkInRange(peer, state, out double nearestDist))
                {
                    double priority = 3.0 / (1.0 + nearestDist / 10_000.0) + (continuingLm ? 0.25 : 0.0);
                    _workScratch.Add(new WorkItem
                    {
                        Kind = WorkKind.Landmark,
                        Key = 0,
                        X = 0,
                        Y = 0,
                        TargetRev = state.LandmarkRevision,
                        Priority = priority,
                    });
                }
            }
        }
    }

    private int DispatchCell(
        PeerState peer,
        in WorkItem item,
        double nowSeconds,
        WorldDestructionState state,
        Action<long, byte[]> sendPacket)
    {
        uint ackedRev = peer.AckedCellRev.TryGetValue(item.Key, out uint r) ? r : 0u;

        // Try incremental delta when the peer already holds an earlier revision of this cell.
        if (ackedRev > 0 && ackedRev < item.TargetRev)
        {
            byte[]? deltaPacket = GetOrEncodeCellDelta(item.Key, item.X, item.Y, ackedRev, item.TargetRev, state);
            if (deltaPacket is not null)
            {
                if (peer.TokensBytes < deltaPacket.Length)
                {
                    return 0;
                }

                peer.TokensBytes -= deltaPacket.Length;
                sendPacket(peer.PeerId, deltaPacket);
                peer.BytesSent += deltaPacket.Length;
                peer.PacketsSent++;
                _bytesSent += deltaPacket.Length;
                _packetsSent++;
                _deltaPacketsSent++;
                peer.CellInFlight[item.Key] = new InFlightState
                {
                    TargetRev = item.TargetRev,
                    NextChunkIndex = 1,
                    ChunkCount = 1,
                    LastSentAt = nowSeconds,
                    IsFull = false,
                };
                return 1;
            }
        }

        // First area entry, late join, ring wraparound, or oversized delta -> chunked CellFull.
        byte[][] chunks = GetOrEncodeCellFull(item.Key, item.X, item.Y, item.TargetRev, state);
        int startChunk = 0;
        if (peer.CellInFlight.TryGetValue(item.Key, out InFlightState prev)
            && prev.IsFull
            && prev.TargetRev == item.TargetRev
            && prev.ChunkCount == chunks.Length
            && prev.NextChunkIndex < chunks.Length)
        {
            startChunk = prev.NextChunkIndex;
        }

        int sent = 0;
        int idx = startChunk;
        while (idx < chunks.Length)
        {
            byte[] chunk = chunks[idx];
            if (peer.TokensBytes < chunk.Length)
            {
                break;
            }

            peer.TokensBytes -= chunk.Length;
            sendPacket(peer.PeerId, chunk);
            peer.BytesSent += chunk.Length;
            peer.PacketsSent++;
            _bytesSent += chunk.Length;
            _packetsSent++;
            _fullChunkPacketsSent++;
            sent++;
            idx++;
        }

        if (sent > 0)
        {
            peer.CellInFlight[item.Key] = new InFlightState
            {
                TargetRev = item.TargetRev,
                NextChunkIndex = idx,
                ChunkCount = chunks.Length,
                LastSentAt = nowSeconds,
                IsFull = true,
            };
        }

        return sent;
    }

    private int DispatchBlock(
        PeerState peer,
        in WorkItem item,
        double nowSeconds,
        WorldDestructionState state,
        Action<long, byte[]> sendPacket)
    {
        byte[]? packet = GetOrEncodeBlockSummary(item.Key, item.X, item.Y, item.TargetRev, state);
        if (packet is null || peer.TokensBytes < packet.Length)
        {
            return 0;
        }

        peer.TokensBytes -= packet.Length;
        sendPacket(peer.PeerId, packet);
        peer.BytesSent += packet.Length;
        peer.PacketsSent++;
        _bytesSent += packet.Length;
        _packetsSent++;
        _blockSummaryPacketsSent++;
        peer.BlockInFlight[item.Key] = new InFlightState
        {
            TargetRev = item.TargetRev,
            NextChunkIndex = 1,
            ChunkCount = 1,
            LastSentAt = nowSeconds,
            IsFull = false,
        };
        return 1;
    }

    private int DispatchLandmarks(
        PeerState peer,
        in WorkItem item,
        double nowSeconds,
        WorldDestructionState state,
        Action<long, byte[]> sendPacket)
    {
        byte[][] chunks = GetOrEncodeLandmarksForPeer(peer, item.TargetRev, state);
        if (chunks.Length == 0)
        {
            return 0;
        }

        int startChunk = 0;
        if (peer.LandmarkInFlight.TargetRev == item.TargetRev
            && peer.LandmarkInFlight.ChunkCount == chunks.Length
            && peer.LandmarkInFlight.NextChunkIndex < chunks.Length)
        {
            startChunk = peer.LandmarkInFlight.NextChunkIndex;
        }

        int sent = 0;
        int idx = startChunk;
        while (idx < chunks.Length)
        {
            byte[] chunk = chunks[idx];
            if (peer.TokensBytes < chunk.Length)
            {
                break;
            }

            peer.TokensBytes -= chunk.Length;
            sendPacket(peer.PeerId, chunk);
            peer.BytesSent += chunk.Length;
            peer.PacketsSent++;
            _bytesSent += chunk.Length;
            _packetsSent++;
            _landmarkPacketsSent++;
            sent++;
            idx++;
        }

        if (sent > 0)
        {
            peer.LandmarkInFlight = new InFlightState
            {
                TargetRev = item.TargetRev,
                NextChunkIndex = idx,
                ChunkCount = chunks.Length,
                LastSentAt = nowSeconds,
                IsFull = true,
            };
        }

        return sent;
    }

    // ------------------------------------------------------------------ cross-peer packet cache

    private byte[]? GetOrEncodeCellDelta(
        long cellKey,
        int cellX,
        int cellY,
        uint fromRev,
        uint toRev,
        WorldDestructionState state)
    {
        var cacheKey = new DeltaCacheKey(cellKey, fromRev, toRev);
        if (_deltaCache.TryGetValue(cacheKey, out byte[]? cached))
        {
            _deltaCacheHits++;
            return cached;
        }

        _deltaCacheMisses++;
        if (!state.TryGetCellDeltasSince(cellX, cellY, fromRev, _deltaRingScratch, out int deltaCount))
        {
            _deltaCache[cacheKey] = null;
            return null;
        }

        int entryCount = 0;
        for (int i = 0; i < deltaCount; i++)
        {
            CellDeltaEntry d = _deltaRingScratch[i];
            if (d.IsRazedSector)
            {
                // Razed-sector promotion purges the promoted 125 m sub-sector's entries
                // server-side; fall back to CellFull so clients drop the purged IDs cleanly.
                _deltaCache[cacheKey] = null;
                return null;
            }
            else
            {
                _wireEntryScratch[entryCount++] = new BuildingWireEntry(d.CanonicalId, d.Flags);
            }
        }

        RazedSectorMask mask = default;
        if (DestructionNetProtocol.TryEncodeCellDelta(
                cellX, cellY, fromRev, toRev, hasRazedMask: false, in mask,
                _wireEntryScratch.AsSpan(0, entryCount), out byte[] encoded))
        {
            _deltaCache[cacheKey] = encoded;
            return encoded;
        }

        _deltaCache[cacheKey] = null;
        return null;
    }

    private byte[][] GetOrEncodeCellFull(
        long cellKey,
        int cellX,
        int cellY,
        uint toRev,
        WorldDestructionState state)
    {
        var cacheKey = new FullCacheKey(cellKey, toRev);
        if (_fullCache.TryGetValue(cacheKey, out byte[][]? cached))
        {
            _fullCacheHits++;
            return cached;
        }

        _fullCacheMisses++;
        int count = state.CopyCellWireEntries(cellX, cellY, _wireEntryScratch);
        RazedSectorMask mask = state.GetRazedMask(cellX, cellY);
        byte[][] chunks = DestructionNetProtocol.EncodeCellFullChunks(
            cellX, cellY, toRev, in mask, _wireEntryScratch.AsSpan(0, count));
        _fullCache[cacheKey] = chunks;
        return chunks;
    }

    private byte[]? GetOrEncodeBlockSummary(
        long blockKey,
        int blockX,
        int blockY,
        uint expectedRev,
        WorldDestructionState state)
    {
        var cacheKey = new BlockCacheKey(blockKey, expectedRev);
        if (_blockCache.TryGetValue(cacheKey, out byte[]? cached))
        {
            _blockCacheHits++;
            return cached;
        }

        _blockCacheMisses++;
        int gridLen = _blockGridSize * _blockGridSize;
        if (!state.TryComputeBlockSummary(
                blockX, blockY, _blockGridSize,
                _blockGridScratch.AsSpan(0, gridLen),
                _towerScratch,
                out int towerCount,
                out uint blockRev))
        {
            return null;
        }

        byte[] encoded = DestructionNetProtocol.EncodeBlockSummary(
            blockX, blockY, blockRev, _blockGridSize,
            _blockGridScratch.AsSpan(0, gridLen),
            _towerScratch.AsSpan(0, towerCount));
        _blockCache[new BlockCacheKey(blockKey, blockRev)] = encoded;
        return encoded;
    }

    private byte[][] GetOrEncodeLandmarksForPeer(PeerState peer, uint landmarkRev, WorldDestructionState state)
    {
        int total = state.CopyLandmarkWireEntries(_landmarkScratch);
        if (total == 0)
        {
            return Array.Empty<byte[]>();
        }

        // Fast path: if no landmark positions are registered, or all damaged landmarks are within 42 km,
        // share the cached global snapshot across all peers.
        bool allInRange = true;
        int filtered = 0;
        double maxDistSq = LandmarkRadiusM * LandmarkRadiusM;
        if (_landmarkPositions.Count > 0)
        {
            for (int i = 0; i < total; i++)
            {
                BuildingWireEntry e = _landmarkScratch[i];
                if (_landmarkPositions.TryGetValue(e.Id, out (double East, double North) pos))
                {
                    double dx = pos.East - peer.EastM;
                    double dy = pos.North - peer.NorthM;
                    if (dx * dx + dy * dy <= maxDistSq)
                    {
                        _wireEntryScratch[filtered++] = e;
                    }
                    else
                    {
                        allInRange = false;
                    }
                }
                else
                {
                    _wireEntryScratch[filtered++] = e;
                }
            }
        }
        else
        {
            filtered = total;
        }

        if (filtered == 0)
        {
            return Array.Empty<byte[]>();
        }

        if (allInRange)
        {
            if (_cachedAllLandmarksRev == landmarkRev && _cachedAllLandmarksPackets is not null)
            {
                return _cachedAllLandmarksPackets;
            }

            _cachedAllLandmarksRev = landmarkRev;
            _cachedAllLandmarksPackets = DestructionNetProtocol.EncodeLandmarkChunks(
                landmarkRev, isFullSnapshot: true, _landmarkScratch.AsSpan(0, total));
            return _cachedAllLandmarksPackets;
        }

        return DestructionNetProtocol.EncodeLandmarkChunks(
            landmarkRev, isFullSnapshot: false, _wireEntryScratch.AsSpan(0, filtered));
    }

    private bool HasAnyLandmarkInRange(PeerState peer, WorldDestructionState state, out double nearestDist)
    {
        nearestDist = double.PositiveInfinity;
        int total = state.CopyLandmarkWireEntries(_landmarkScratch);
        if (total == 0)
        {
            return false;
        }

        if (_landmarkPositions.Count == 0)
        {
            nearestDist = 0.0;
            return true;
        }

        double maxDistSq = LandmarkRadiusM * LandmarkRadiusM;
        bool any = false;
        for (int i = 0; i < total; i++)
        {
            if (_landmarkPositions.TryGetValue(_landmarkScratch[i].Id, out (double East, double North) pos))
            {
                double dx = pos.East - peer.EastM;
                double dy = pos.North - peer.NorthM;
                double d2 = dx * dx + dy * dy;
                if (d2 <= maxDistSq)
                {
                    any = true;
                    double d = DeterministicMath.Sqrt(d2);
                    if (d < nearestDist)
                    {
                        nearestDist = d;
                    }
                }
            }
            else
            {
                any = true;
                nearestDist = 0.0;
            }
        }

        return any;
    }

    // ------------------------------------------------------------------ geometry helpers

    private static double EffectiveDistance(PeerState peer, double targetE, double targetN, out double forwardDot)
    {
        double dxActual = targetE - peer.EastM;
        double dyActual = targetN - peer.NorthM;
        double distActual = DeterministicMath.Sqrt(dxActual * dxActual + dyActual * dyActual);

        double dxFocus = targetE - peer.FocusEastM;
        double dyFocus = targetN - peer.FocusNorthM;
        double distFocus = DeterministicMath.Sqrt(dxFocus * dxFocus + dyFocus * dyFocus);

        if (peer.HasVelocityDir && distActual > 1e-6)
        {
            forwardDot = (dxActual * peer.DirEast + dyActual * peer.DirNorth) / distActual;
        }
        else
        {
            forwardDot = 0.0;
        }

        return distFocus < distActual ? distFocus : distActual;
    }

    private static bool IsCellWithinRadius(PeerState peer, int cellX, int cellY, double radiusM)
    {
        double cx = cellX * WorldDestructionState.CellSizeMeters + 1000.0;
        double cy = cellY * WorldDestructionState.CellSizeMeters + 1000.0;
        double r2 = radiusM * radiusM;
        double dx1 = cx - peer.EastM;
        double dy1 = cy - peer.NorthM;
        if (dx1 * dx1 + dy1 * dy1 <= r2)
        {
            return true;
        }

        double dx2 = cx - peer.FocusEastM;
        double dy2 = cy - peer.FocusNorthM;
        return dx2 * dx2 + dy2 * dy2 <= r2;
    }

    private static bool IsBlockWithinRadius(PeerState peer, int blockX, int blockY, double radiusM)
    {
        double bx = blockX * 8000.0 + 4000.0;
        double by = blockY * 8000.0 + 4000.0;
        double r2 = radiusM * radiusM;
        double dx1 = bx - peer.EastM;
        double dy1 = by - peer.NorthM;
        if (dx1 * dx1 + dy1 * dy1 <= r2)
        {
            return true;
        }

        double dx2 = bx - peer.FocusEastM;
        double dy2 = by - peer.FocusNorthM;
        return dx2 * dx2 + dy2 * dy2 <= r2;
    }

    private static int FloorDiv(int value, int divisor)
    {
        int q = value / divisor;
        int r = value % divisor;
        if (r != 0 && ((value < 0) ^ (divisor < 0)))
        {
            q--;
        }

        return q;
    }

    private static int CompareWorkDescending(WorkItem a, WorkItem b)
    {
        int cmp = b.Priority.CompareTo(a.Priority);
        if (cmp != 0) return cmp;
        cmp = ((byte)a.Kind).CompareTo((byte)b.Kind); // Enum.CompareTo boxes both sides
        if (cmp != 0) return cmp;
        return a.Key.CompareTo(b.Key);
    }
}
