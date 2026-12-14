using System;
using System.Collections.Generic;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Net;

public sealed partial class DestructionInterestScheduler
{
    private readonly record struct SegmentedDeltaCacheKey(uint FromRev, uint ToRev);

    private readonly SegmentedStructureSnapshot[] _segmentedScratch = new SegmentedStructureSnapshot[64];
    private SegmentedStructureSnapshot[] _segmentedFullScratch = new SegmentedStructureSnapshot[128];
    private readonly Dictionary<SegmentedDeltaCacheKey, byte[][]> _segDeltaCache = new(32);
    private uint _cachedAllSegmentedRev;
    private byte[][]? _cachedAllSegmentedPackets;
    private long _segmentedPacketsSent;

    public long SegmentedPacketsSent => _segmentedPacketsSent;

    public uint GetPeerAckedSegmentedRev(long peerId) =>
        _peers.TryGetValue(peerId, out PeerState? peer) ? peer.AckedSegmentedRev : 0u;

    private partial class PeerState
    {
        public uint AckedSegmentedRev;
        public InFlightState SegmentedInFlight;
    }

    private static void ProcessSegmentedAck(
        PeerState peer,
        in NetStructureAck ack,
        WorldDestructionState state)
    {
        if (ack.HasSegmentedRev
            && ack.SegmentedRev > peer.AckedSegmentedRev
            && ack.SegmentedRev <= state.SegmentedRevision)
        {
            peer.AckedSegmentedRev = ack.SegmentedRev;
            if (peer.SegmentedInFlight.TargetRev <= ack.SegmentedRev)
            {
                peer.SegmentedInFlight = default;
            }
        }
    }

    private int GatherAndDispatchSegmented(
        PeerState peer,
        double nowSeconds,
        WorldDestructionState state,
        bool runCadence,
        Action<long, byte[]> sendPacket)
    {
        uint targetRev = state.SegmentedRevision;
        if (targetRev == 0 || peer.AckedSegmentedRev >= targetRev || peer.TokensBytes < 16.0)
        {
            return 0;
        }

        bool continuing = peer.SegmentedInFlight.TargetRev == targetRev
            && peer.SegmentedInFlight.NextChunkIndex < peer.SegmentedInFlight.ChunkCount;
        if (!runCadence && !continuing)
        {
            return 0;
        }

        bool ready = continuing
            || peer.SegmentedInFlight.TargetRev != targetRev
            || nowSeconds - peer.SegmentedInFlight.LastSentAt >= LandmarkRetrySeconds;
        if (!ready)
        {
            return 0;
        }

        byte[][] chunks = GetOrEncodeSegmentedForPeer(peer.AckedSegmentedRev, targetRev, state);
        if (chunks.Length == 0)
        {
            return 0;
        }

        int startChunk = 0;
        if (peer.SegmentedInFlight.TargetRev == targetRev
            && peer.SegmentedInFlight.ChunkCount == chunks.Length
            && peer.SegmentedInFlight.NextChunkIndex < chunks.Length)
        {
            startChunk = peer.SegmentedInFlight.NextChunkIndex;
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
            _segmentedPacketsSent++;
            sent++;
            idx++;
        }

        if (sent > 0)
        {
            peer.SegmentedInFlight = new InFlightState
            {
                TargetRev = targetRev,
                NextChunkIndex = idx,
                ChunkCount = chunks.Length,
                LastSentAt = nowSeconds,
                IsFull = peer.AckedSegmentedRev == 0,
            };
        }

        return sent;
    }

    private byte[][] GetOrEncodeSegmentedForPeer(uint fromRev, uint toRev, WorldDestructionState state)
    {
        if (fromRev > 0)
        {
            if (_segDeltaCache.Count > MaxCacheEntries)
            {
                _segDeltaCache.Clear();
            }

            var key = new SegmentedDeltaCacheKey(fromRev, toRev);
            if (_segDeltaCache.TryGetValue(key, out byte[][]? cachedDelta))
            {
                return cachedDelta;
            }

            if (state.TryGetSegmentedDeltasSince(fromRev, _segmentedScratch, out int deltaCount))
            {
                byte[][] deltaPackets = DestructionNetProtocol.EncodeSegmentedChunks(
                    toRev, isFullSnapshot: false, _segmentedScratch.AsSpan(0, deltaCount));
                _segDeltaCache[key] = deltaPackets;
                return deltaPackets;
            }
        }

        if (_cachedAllSegmentedRev == toRev && _cachedAllSegmentedPackets is not null)
        {
            return _cachedAllSegmentedPackets;
        }

        int total = state.SegmentedEntryCount;
        if (_segmentedFullScratch.Length < total)
        {
            _segmentedFullScratch = new SegmentedStructureSnapshot[System.Math.Max(total, _segmentedFullScratch.Length * 2)];
        }

        int copied = state.CopySegmentedSnapshots(_segmentedFullScratch, 0);
        byte[][] fullPackets = DestructionNetProtocol.EncodeSegmentedChunks(
            toRev, isFullSnapshot: true, _segmentedFullScratch.AsSpan(0, copied));
        _cachedAllSegmentedRev = toRev;
        _cachedAllSegmentedPackets = fullPackets;
        return fullPackets;
    }
}
