using System;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Traffic;

namespace IronSkies.FlightModel.Net;

/// <summary>Callback receiving an MTU-safe encoded ENet Channel 3 payload slice (zero alloc).</summary>
public delegate void EntityPacketSink(int peerSlot, ReadOnlySpan<byte> packet);

/// <summary>
/// Per-peer interest-paced Channel 3 entity scheduler (ADR-0036 / Spec 0068).
/// Enforces distance-tiered cadence (<c>0–5 km: 5 Hz</c>, <c>5–15 km: 1.5 Hz</c>,
/// <c>15–45 km air-only: 0.5 Hz</c>) and a hard per-peer token bucket
/// (<c>&lt;= 6 KB/s</c> nominal, <c>10 KB/s</c> burst) with zero per-tick allocations.
/// </summary>
public sealed class EntityInterestScheduler
{
    public const double NearRadiusMeters = 5_000.0;
    public const double MidRadiusMeters = 15_000.0;
    public const double FarAirRadiusMeters = 45_000.0;

    public const double NearIntervalSeconds = 0.20;        // 5 Hz
    public const double MidIntervalSeconds = 2.0 / 3.0;    // 1.5 Hz (within 1-2 Hz)
    public const double FarAirIntervalSeconds = 2.00;      // 0.5 Hz

    public const double DefaultNominalBytesPerSecond = 6_144.0; // 6 KB/s
    public const double DefaultBurstBytes = 10_240.0;           // 10 KB/s

    private struct PeerState
    {
        public bool Active;
        public long PeerId;
        public double EastMeters;
        public double NorthMeters;
        public double TokensBytes;
        public uint NextSequence;
        public uint HighestAckedSequence;
        public uint AckEpoch;
        public long TotalBytesSent;
        public long TotalPacketsSent;
    }

    private readonly double _nominalBytesPerSecond;
    private readonly double _burstBytes;
    private readonly int _maxPeers;
    private readonly int _maxActors;
    private readonly PeerState[] _peers;
    private readonly double[] _lastSentAt;
    private readonly byte[] _packetScratch = new byte[EntityNetProtocol.MaxPacketBytes];
    private readonly int[] _candidateIndices;
    private readonly double[] _candidateDistSq;
    private Func<ulong, byte>? _trainCarCountLookup;

    public EntityInterestScheduler(
        int maxPeers = 64,
        int maxActors = 2048,
        double nominalBytesPerSecond = DefaultNominalBytesPerSecond,
        double burstBytes = DefaultBurstBytes)
    {
        if (maxPeers < 1) throw new ArgumentOutOfRangeException(nameof(maxPeers));
        if (maxActors < 1) throw new ArgumentOutOfRangeException(nameof(maxActors));
        if (!double.IsFinite(nominalBytesPerSecond) || nominalBytesPerSecond <= 0.0)
            throw new ArgumentOutOfRangeException(nameof(nominalBytesPerSecond));
        if (!double.IsFinite(burstBytes) || burstBytes < EntityNetProtocol.MaxPacketBytes)
            throw new ArgumentOutOfRangeException(nameof(burstBytes));

        _maxPeers = maxPeers;
        _maxActors = maxActors;
        _nominalBytesPerSecond = nominalBytesPerSecond;
        _burstBytes = burstBytes;
        _peers = new PeerState[maxPeers];
        _lastSentAt = new double[maxPeers * maxActors];
        _candidateIndices = new int[maxActors];
        _candidateDistSq = new double[maxActors];
        Array.Fill(_lastSentAt, double.NegativeInfinity);
    }

    public double NominalBytesPerSecond => _nominalBytesPerSecond;
    public double BurstBytes => _burstBytes;
    public int MaxPeers => _maxPeers;

    /// <summary>
    /// Registers a zero-alloc cached delegate resolving live <c>TrainConsist.CarCount</c> by actor ID
    /// for Channel 3 train delta encoding (defaults to 0 when unset or unattached).
    /// </summary>
    public void SetTrainCarCountLookup(Func<ulong, byte>? lookup) => _trainCarCountLookup = lookup;

    public void RegisterPeer(int peerSlot, long peerId)
    {
        ValidatePeerSlot(peerSlot);
        _peers[peerSlot] = new PeerState
        {
            Active = true,
            PeerId = peerId,
            TokensBytes = _burstBytes,
            NextSequence = 1u,
        };
        int baseIdx = peerSlot * _maxActors;
        for (int i = 0; i < _maxActors; i++)
        {
            _lastSentAt[baseIdx + i] = double.NegativeInfinity;
        }
    }

    public void RemovePeer(int peerSlot)
    {
        ValidatePeerSlot(peerSlot);
        _peers[peerSlot] = default;
    }

    public void UpdatePeerPose(int peerSlot, double eastMeters, double northMeters)
    {
        ValidatePeerSlot(peerSlot);
        _peers[peerSlot].EastMeters = eastMeters;
        _peers[peerSlot].NorthMeters = northMeters;
    }

    public void OnAck(int peerSlot, in EntityAckMessage ack)
    {
        ValidatePeerSlot(peerSlot);
        if (ack.HighestAppliedSequence > _peers[peerSlot].HighestAckedSequence)
        {
            _peers[peerSlot].HighestAckedSequence = ack.HighestAppliedSequence;
            _peers[peerSlot].AckEpoch = ack.Epoch;
        }
    }

    public long GetPeerBytesSent(int peerSlot) => _peers[peerSlot].TotalBytesSent;
    public long GetPeerPacketsSent(int peerSlot) => _peers[peerSlot].TotalPacketsSent;
    public double GetPeerTokensBytes(int peerSlot) => _peers[peerSlot].TokensBytes;
    public uint GetPeerHighestAckedSequence(int peerSlot) => _peers[peerSlot].HighestAckedSequence;

    /// <summary>Returns the required update cadence interval (seconds) for distance and domain, or +Infinity if culled.</summary>
    public static double IntervalFor(double distanceMeters, TrafficDomain domain)
    {
        if (distanceMeters <= NearRadiusMeters)
        {
            return NearIntervalSeconds;
        }

        if (distanceMeters <= MidRadiusMeters)
        {
            return MidIntervalSeconds;
        }

        if (distanceMeters <= FarAirRadiusMeters && domain == TrafficDomain.Air)
        {
            return FarAirIntervalSeconds;
        }

        return double.PositiveInfinity;
    }

    /// <summary>
    /// Refills peer token buckets and emits MTU-safe (<c>&lt;= 1,100 B</c>) Channel 3
    /// <see cref="EntityNetProtocol.TypeEntityStateDelta"/> packets respecting cadence and
    /// hard token-bucket limits. Zero heap allocations per tick.
    /// </summary>
    public int Tick(
        double nowSeconds,
        double dtSeconds,
        WorldTrafficDirector director,
        EntityPacketSink sink)
    {
        if (dtSeconds < 0.0 || !double.IsFinite(dtSeconds))
        {
            return 0;
        }

        int actorLimit = director.ActorCount < _maxActors ? director.ActorCount : _maxActors;
        int totalPackets = 0;

        for (int p = 0; p < _maxPeers; p++)
        {
            if (!_peers[p].Active)
            {
                continue;
            }

            _peers[p].TokensBytes = DeterministicMath.Min(
                _burstBytes,
                _peers[p].TokensBytes + _nominalBytesPerSecond * dtSeconds);

            if (_peers[p].TokensBytes < EntityNetProtocol.BatchHeaderSize + EntityNetProtocol.AirProxyDeltaSize)
            {
                continue;
            }

            double pe = _peers[p].EastMeters;
            double pn = _peers[p].NorthMeters;
            int sentBase = p * _maxActors;
            int candidateCount = 0;

            for (int a = 0; a < actorLimit; a++)
            {
                ref readonly TrafficActorRecord rec = ref director.GetActor(a);
                if (rec.IsDead)
                {
                    continue;
                }

                double dx = rec.EastMeters - pe;
                double dy = rec.NorthMeters - pn;
                double distSq = dx * dx + dy * dy;
                double dist = DeterministicMath.Sqrt(distSq);
                double interval = IntervalFor(dist, rec.Domain);
                if (double.IsPositiveInfinity(interval))
                {
                    continue;
                }

                if (nowSeconds - _lastSentAt[sentBase + a] < interval - 1e-6)
                {
                    continue;
                }

                _candidateIndices[candidateCount] = a;
                _candidateDistSq[candidateCount] = distSq;
                candidateCount++;
            }

            if (candidateCount == 0)
            {
                continue;
            }

            // Nearest-first insertion sort (zero alloc).
            for (int i = 1; i < candidateCount; i++)
            {
                int idx = _candidateIndices[i];
                double dSq = _candidateDistSq[i];
                int j = i - 1;
                while (j >= 0 && _candidateDistSq[j] > dSq)
                {
                    _candidateIndices[j + 1] = _candidateIndices[j];
                    _candidateDistSq[j + 1] = _candidateDistSq[j];
                    j--;
                }

                _candidateIndices[j + 1] = idx;
                _candidateDistSq[j + 1] = dSq;
            }

            int cursor = 0;
            while (cursor < candidateCount)
            {
                int allowedBytes = (int)DeterministicMath.Floor(
                    DeterministicMath.Min(_peers[p].TokensBytes, EntityNetProtocol.MaxPacketBytes));
                if (allowedBytes < EntityNetProtocol.BatchHeaderSize + EntityNetProtocol.AirProxyDeltaSize)
                {
                    break;
                }

                Span<byte> buf = _packetScratch.AsSpan(0, allowedBytes);
                uint seq = _peers[p].NextSequence;
                EntityNetProtocol.BeginDeltaBatch(seq, buf);
                int offset = EntityNetProtocol.BatchHeaderSize;
                ushort entryCount = 0;

                while (cursor < candidateCount)
                {
                    int actorIndex = _candidateIndices[cursor];
                    ref readonly TrafficActorRecord rec = ref director.GetActor(actorIndex);
                    bool appended = AppendRecordDelta(in rec, _trainCarCountLookup, buf, ref offset);
                    if (!appended)
                    {
                        break;
                    }

                    _lastSentAt[sentBase + actorIndex] = nowSeconds;
                    entryCount++;
                    cursor++;
                }

                if (entryCount == 0)
                {
                    break;
                }

                EntityNetProtocol.FinalizeDeltaBatch(buf, entryCount);
                _peers[p].NextSequence++;
                _peers[p].TokensBytes -= offset;
                _peers[p].TotalBytesSent += offset;
                _peers[p].TotalPacketsSent++;
                totalPackets++;
                sink(p, buf.Slice(0, offset));
            }
        }

        return totalPackets;
    }

    private static bool AppendRecordDelta(
        in TrafficActorRecord rec,
        Func<ulong, byte>? trainCarCountLookup,
        Span<byte> buf,
        ref int offset)
    {
        uint id32 = unchecked((uint)rec.ActorId);
        int east = (int)DeterministicMath.Floor(rec.EastMeters + 0.5);
        int north = (int)DeterministicMath.Floor(rec.NorthMeters + 0.5);
        short speed = (short)ClampInt(rec.SpeedCmS, short.MinValue, short.MaxValue);
        uint progDm = (uint)DeterministicMath.Clamp(rec.ProgressMeters * 10.0, 0.0, uint.MaxValue);

        switch (rec.Domain)
        {
            case TrafficDomain.Air:
            {
                var d = new AirProxyDelta(
                    id32,
                    east,
                    north,
                    (ushort)ClampInt(rec.AltitudeMeters, 0, ushort.MaxValue),
                    0,
                    (byte)DeterministicMath.Clamp(rec.SpeedMs * 0.5, 0.0, 255.0),
                    (byte)rec.Flags);
                return EntityNetProtocol.TryAppendAirProxyDelta(buf, ref offset, in d);
            }

            case TrafficDomain.Road:
            {
                var d = new RoadVehicleDelta(
                    id32,
                    rec.RouteId,
                    progDm,
                    speed,
                    0,
                    (byte)rec.Flags,
                    (byte)(rec.DamageSummary & 0xFF));
                return EntityNetProtocol.TryAppendRoadDelta(buf, ref offset, in d);
            }

            case TrafficDomain.Rail:
            {
                byte carCount = trainCarCountLookup is not null ? trainCarCountLookup(rec.ActorId) : (byte)0;
                var d = new TrainConsistDelta
                {
                    ActorId32 = id32,
                    EdgeId = rec.RouteId,
                    ProgressDm = progDm,
                    SpeedCmS = speed,
                    Flags = (byte)rec.Flags,
                    CarCount = carCount,
                    DamageMask48 = rec.DamageSummary,
                    CouplerAndBrake = 0,
                    PitchCdeg = 0,
                };
                return EntityNetProtocol.TryAppendTrainDelta(buf, ref offset, in d);
            }

            case TrafficDomain.Sea:
            {
                var d = new VesselDelta(
                    id32,
                    east,
                    north,
                    0,
                    speed,
                    (ushort)ClampInt(-rec.AltitudeMeters * 10, 0, ushort.MaxValue),
                    rec.AliveMask,
                    (byte)rec.Flags,
                    0,
                    (byte)(rec.DamageSummary & 0xFF));
                return EntityNetProtocol.TryAppendVesselDelta(buf, ref offset, in d);
            }

            default:
                return false;
        }
    }

    private static int ClampInt(int value, int min, int max) =>
        value < min ? min : (value > max ? max : value);

    private void ValidatePeerSlot(int peerSlot)
    {
        if ((uint)peerSlot >= (uint)_maxPeers)
        {
            throw new ArgumentOutOfRangeException(nameof(peerSlot));
        }
    }
}
