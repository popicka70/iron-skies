using System;
using System.Collections.Generic;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Net;

/// <summary>
/// Engine-free client-side receiver for Channel 2 destruction traffic (spec 0022 D3.2/D3.3).
/// Decodes incoming <c>TypeStruct*</c> packets, reassembles chunked snapshots, mutates the
/// client's <see cref="WorldDestructionState"/>, stores received 8 km L2 block summaries
/// (consumed by Phase 5), evicts distant cells with hysteresis, and builds rate-limited
/// <see cref="DestructionNetProtocol.TypeStructAck"/> packets.
/// </summary>
public sealed class DestructionClientSync
{
    public const double MinAckIntervalSeconds = 0.05;

    private readonly WorldDestructionState _state;
    private readonly CellFullReassembler _cellReassembler = new();
    private readonly LandmarkFullReassembler _landmarkReassembler = new();
    private readonly SegmentedFullReassembler _segmentedReassembler = new();
    private readonly Dictionary<long, NetStructureBlockSummary> _blockSummaries = new();
    private readonly Dictionary<long, uint> _pendingCellAcks = new();
    private readonly Dictionary<long, uint> _pendingBlockAcks = new();
    private readonly List<long> _evictScratch = new();

    private bool _pendingLandmarkAck;
    private uint _pendingLandmarkAckRev;
    private bool _pendingSegmentedAck;
    private uint _pendingSegmentedAckRev;
    private double _lastAckSentAt = double.NegativeInfinity;

    public DestructionClientSync(WorldDestructionState state)
    {
        ArgumentNullException.ThrowIfNull(state);
        _state = state;
    }

    public WorldDestructionState State => _state;
    public IReadOnlyDictionary<long, NetStructureBlockSummary> BlockSummaries => _blockSummaries;

    public long PacketsReceived { get; private set; }
    public long BytesReceived { get; private set; }
    public long DeltasApplied { get; private set; }
    public long FullCellsApplied { get; private set; }
    public long BlockSummariesApplied { get; private set; }
    public long LandmarksApplied { get; private set; }
    public long SegmentedApplied { get; private set; }
    public long DetonationsReceived { get; private set; }
    public long InvalidPacketsIgnored { get; private set; }
    public long AcksSent { get; private set; }

    /// <summary>Raised when a cosmetic <see cref="DestructionNetProtocol.TypeStructDetonation"/> arrives.</summary>
    public event Action<NetStructureDetonation>? DetonationReceived;

    /// <summary>Raised when a 2 km cell is applied via delta or full snapshot.</summary>
    public event Action<int, int, uint>? CellSynced;

    /// <summary>Raised when an 8 km L2 block summary is updated (consumed by Phase 5).</summary>
    public event Action<NetStructureBlockSummary>? BlockSummarySynced;

    /// <summary>Handles one raw Channel 2 packet received from the server.</summary>
    public bool HandlePacket(ReadOnlySpan<byte> packet)
    {
        if (packet.Length == 0)
        {
            InvalidPacketsIgnored++;
            return false;
        }

        PacketsReceived++;
        BytesReceived += packet.Length;

        switch (packet[0])
        {
            case DestructionNetProtocol.TypeStructCellDelta:
                if (!DestructionNetProtocol.TryDecodeCellDelta(packet, out NetStructureCellDelta delta))
                {
                    InvalidPacketsIgnored++;
                    return false;
                }

                RazedSectorMask deltaMask = delta.RazedMask;
                if (_state.ApplyWireCellDelta(
                        delta.CellX, delta.CellY, delta.FromRev, delta.ToRev,
                        delta.HasRazedMask, in deltaMask, delta.Entries))
                {
                    DeltasApplied++;
                    QueueCellAck(delta.CellX, delta.CellY, delta.ToRev);
                    CellSynced?.Invoke(delta.CellX, delta.CellY, delta.ToRev);
                }
                else
                {
                    // Even on duplicate/already-applied revision, re-ack our current rev so the
                    // server stops retransmitting if our previous unreliable ack was lost.
                    uint localRev = _state.GetCellRevision(delta.CellX, delta.CellY);
                    if (localRev >= delta.ToRev)
                    {
                        QueueCellAck(delta.CellX, delta.CellY, localRev);
                    }
                }

                return true;

            case DestructionNetProtocol.TypeStructCellFull:
                if (!DestructionNetProtocol.TryDecodeCellFullChunk(packet, out NetStructureCellFullChunk chunk))
                {
                    InvalidPacketsIgnored++;
                    return false;
                }

                uint currentRev = _state.GetCellRevision(chunk.CellX, chunk.CellY);
                if (chunk.ToRev <= currentRev)
                {
                    QueueCellAck(chunk.CellX, chunk.CellY, currentRev);
                    return true;
                }

                if (_cellReassembler.TryAddChunk(
                        in chunk, out uint fullRev, out RazedSectorMask fullMask, out BuildingWireEntry[] fullEntries))
                {
                    if (_state.ApplyWireCellFull(chunk.CellX, chunk.CellY, fullRev, in fullMask, fullEntries))
                    {
                        FullCellsApplied++;
                        QueueCellAck(chunk.CellX, chunk.CellY, fullRev);
                        CellSynced?.Invoke(chunk.CellX, chunk.CellY, fullRev);
                    }
                }

                return true;

            case DestructionNetProtocol.TypeStructBlockSummary:
                if (!DestructionNetProtocol.TryDecodeBlockSummary(packet, out NetStructureBlockSummary summary))
                {
                    InvalidPacketsIgnored++;
                    return false;
                }

                long bKey = StructureIdentity.PackCellKey(summary.BlockX, summary.BlockY);
                if (!_blockSummaries.TryGetValue(bKey, out NetStructureBlockSummary existing)
                    || summary.BlockRev > existing.BlockRev)
                {
                    _blockSummaries[bKey] = summary;
                    BlockSummariesApplied++;
                    QueueBlockAck(summary.BlockX, summary.BlockY, summary.BlockRev);
                    BlockSummarySynced?.Invoke(summary);
                }
                else
                {
                    QueueBlockAck(summary.BlockX, summary.BlockY, existing.BlockRev);
                }

                return true;

            case DestructionNetProtocol.TypeStructLandmarks:
                if (!DestructionNetProtocol.TryDecodeLandmarkChunk(packet, out NetStructureLandmarksChunk lmChunk))
                {
                    InvalidPacketsIgnored++;
                    return false;
                }

                if (lmChunk.LandmarkRev <= _state.LandmarkRevision)
                {
                    QueueLandmarkAck(_state.LandmarkRevision);
                    return true;
                }

                if (_landmarkReassembler.TryAddChunk(
                        in lmChunk, out uint lmRev, out bool isFull, out BuildingWireEntry[] lmEntries))
                {
                    if (_state.ApplyWireLandmarks(lmRev, isFull, lmEntries))
                    {
                        LandmarksApplied++;
                        QueueLandmarkAck(lmRev);
                    }
                }

                return true;

            case DestructionNetProtocol.TypeStructDetonation:
                if (!DestructionNetProtocol.TryDecodeDetonation(packet, out NetStructureDetonation det))
                {
                    InvalidPacketsIgnored++;
                    return false;
                }

                DetonationsReceived++;
                DetonationReceived?.Invoke(det);
                return true;

            case DestructionNetProtocol.TypeStructSegmented:
                if (!DestructionNetProtocol.TryDecodeSegmentedChunk(packet, out NetStructureSegmentedChunk segChunk))
                {
                    InvalidPacketsIgnored++;
                    return false;
                }

                if (segChunk.SegmentedRev <= _state.SegmentedRevision)
                {
                    QueueSegmentedAck(_state.SegmentedRevision);
                    return true;
                }

                if (_segmentedReassembler.TryAddChunk(
                        in segChunk, out uint segRev, out bool segIsFull, out SegmentedStructureSnapshot[] segEntries))
                {
                    if (_state.ApplySegmentedWireChunk(segRev, segIsFull, segEntries))
                    {
                        SegmentedApplied++;
                        QueueSegmentedAck(segRev);
                    }
                }

                return true;

            default:
                InvalidPacketsIgnored++;
                return false;
        }
    }

    /// <summary>
    /// Evicts cells outside <see cref="DestructionInterestScheduler.CellEvictRadiusM"/> (10 km)
    /// and blocks outside <see cref="DestructionInterestScheduler.BlockEvictRadiusM"/> (27 km),
    /// matching server hysteresis so re-entering a cell accepts a fresh full-cell snapshot.
    /// </summary>
    public void EvictDistant(double eastM, double northM)
    {
        double cellR2 = DestructionInterestScheduler.CellEvictRadiusM * DestructionInterestScheduler.CellEvictRadiusM;
        _evictScratch.Clear();
        int count = _state.ActiveCellCount;
        for (int i = 0; i < count; i++)
        {
            ActiveCellSnapshotInfo info = _state.GetActiveCellInfo(i);
            double cx = info.CellX * WorldDestructionState.CellSizeMeters + 1000.0;
            double cy = info.CellY * WorldDestructionState.CellSizeMeters + 1000.0;
            double dx = cx - eastM;
            double dy = cy - northM;
            if (dx * dx + dy * dy > cellR2)
            {
                _evictScratch.Add(info.CellKey);
            }
        }

        for (int i = 0; i < _evictScratch.Count; i++)
        {
            long key = _evictScratch[i];
            StructureIdentity.UnpackCellKey(key, out int cx, out int cy);
            _state.EvictCell(cx, cy);
            _cellReassembler.CancelCell(cx, cy);
            _pendingCellAcks.Remove(key);
        }

        double blockR2 = DestructionInterestScheduler.BlockEvictRadiusM * DestructionInterestScheduler.BlockEvictRadiusM;
        _evictScratch.Clear();
        foreach (long bKey in _blockSummaries.Keys)
        {
            StructureIdentity.UnpackCellKey(bKey, out int bx, out int by);
            double cx = bx * 8000.0 + 4000.0;
            double cy = by * 8000.0 + 4000.0;
            double dx = cx - eastM;
            double dy = cy - northM;
            if (dx * dx + dy * dy > blockR2)
            {
                _evictScratch.Add(bKey);
            }
        }

        for (int i = 0; i < _evictScratch.Count; i++)
        {
            long key = _evictScratch[i];
            _blockSummaries.Remove(key);
            _pendingBlockAcks.Remove(key);
        }
    }

    public bool HasPendingAcks =>
        _pendingLandmarkAck || _pendingSegmentedAck || _pendingCellAcks.Count > 0 || _pendingBlockAcks.Count > 0;

    /// <summary>
    /// Builds a <see cref="DestructionNetProtocol.TypeStructAck"/> packet when pending acks exist
    /// and at least <see cref="MinAckIntervalSeconds"/> have elapsed since the previous ack.
    /// </summary>
    public bool TryBuildAck(double nowSeconds, out byte[] packet)
    {
        packet = Array.Empty<byte>();
        if (!HasPendingAcks || nowSeconds - _lastAckSentAt < MinAckIntervalSeconds)
        {
            return false;
        }

        int cellCount = System.Math.Min(_pendingCellAcks.Count, DestructionNetProtocol.MaxAckCells);
        var cells = cellCount == 0 ? Array.Empty<NetStructureCellAck>() : new NetStructureCellAck[cellCount];
        int ci = 0;
        var flushedCells = cellCount > 0 ? new List<long>(cellCount) : null;
        foreach (KeyValuePair<long, uint> kvp in _pendingCellAcks)
        {
            if (ci >= cellCount)
            {
                break;
            }

            StructureIdentity.UnpackCellKey(kvp.Key, out int cx, out int cy);
            cells[ci++] = new NetStructureCellAck(cx, cy, kvp.Value);
            flushedCells!.Add(kvp.Key);
        }

        if (flushedCells is not null)
        {
            for (int i = 0; i < flushedCells.Count; i++)
            {
                _pendingCellAcks.Remove(flushedCells[i]);
            }
        }

        int blockCount = System.Math.Min(_pendingBlockAcks.Count, DestructionNetProtocol.MaxAckBlocks);
        var blocks = blockCount == 0 ? Array.Empty<NetStructureBlockAck>() : new NetStructureBlockAck[blockCount];
        int bi = 0;
        var flushedBlocks = blockCount > 0 ? new List<long>(blockCount) : null;
        foreach (KeyValuePair<long, uint> kvp in _pendingBlockAcks)
        {
            if (bi >= blockCount)
            {
                break;
            }

            StructureIdentity.UnpackCellKey(kvp.Key, out int bx, out int by);
            blocks[bi++] = new NetStructureBlockAck(bx, by, kvp.Value);
            flushedBlocks!.Add(kvp.Key);
        }

        if (flushedBlocks is not null)
        {
            for (int i = 0; i < flushedBlocks.Count; i++)
            {
                _pendingBlockAcks.Remove(flushedBlocks[i]);
            }
        }

        bool hasLm = _pendingLandmarkAck;
        uint lmRev = _pendingLandmarkAckRev;
        _pendingLandmarkAck = false;
        bool hasSeg = _pendingSegmentedAck;
        uint segRev = _pendingSegmentedAckRev;
        _pendingSegmentedAck = false;

        packet = DestructionNetProtocol.EncodeAck(hasLm, lmRev, hasSeg, segRev, cells, blocks);
        _lastAckSentAt = nowSeconds;
        AcksSent++;
        return true;
    }

    private void QueueCellAck(int cellX, int cellY, uint rev)
    {
        long key = StructureIdentity.PackCellKey(cellX, cellY);
        if (!_pendingCellAcks.TryGetValue(key, out uint existing) || rev > existing)
        {
            _pendingCellAcks[key] = rev;
        }
    }

    private void QueueBlockAck(int blockX, int blockY, uint rev)
    {
        long key = StructureIdentity.PackCellKey(blockX, blockY);
        if (!_pendingBlockAcks.TryGetValue(key, out uint existing) || rev > existing)
        {
            _pendingBlockAcks[key] = rev;
        }
    }

    private void QueueLandmarkAck(uint rev)
    {
        if (rev > _pendingLandmarkAckRev)
        {
            _pendingLandmarkAckRev = rev;
        }

        _pendingLandmarkAck = true;
    }

    private void QueueSegmentedAck(uint rev)
    {
        if (rev > _pendingSegmentedAckRev)
        {
            _pendingSegmentedAckRev = rev;
        }

        _pendingSegmentedAck = true;
    }
}
