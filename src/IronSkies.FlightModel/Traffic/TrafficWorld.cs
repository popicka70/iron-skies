using System;
using System.Collections.Generic;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.Online;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Traffic;

/// <summary>Live survival, lead position, and arrival status of a task-bound traffic convoy.</summary>
public readonly record struct TaskConvoyStatus(
    int Total, int Alive, double DestroyedFraction, double LeadLat, double LeadLon, bool ArrivedAtDestination);

/// <summary>
/// Engine-free shared multi-domain online traffic world coordinating with
/// <see cref="WorldTrafficDirector"/>, <see cref="TrafficSpatialGrid"/>, and
/// <see cref="EntityInterestScheduler"/> (ADR-0039 / Spec 0073 steps 2–4 / Spec 0128).
/// </summary>
public sealed class TrafficWorld
{
    public const int DefaultMaxActors = 4096;
    public const int DefaultMaxPeers = 64;
    public const double DefaultRepeatIntervalSeconds = 0.25;
    public const double ConvoyArrivalToleranceMeters = 150.0;

    private const int MaxTaskConvoys = 128, MaxUnitsPerConvoy = 32, MaxKnownPerPeer = 512;
    private const int MaxGlobalEvents = 512, MaxPendingEventsPerPeer = 64, Tier2StaggerBuckets = 16;
    private const double DespawnHysteresisMeters = 2_000.0, RecentEventWindowSeconds = 5.0;
    private const byte RoutePingPong = 0, RouteOneWayTask = 1, RouteRoadGraph = 2, RouteMaritimeLane = 3;
    private const byte PeerUnknown = 0, PeerSpawnPending = 1, PeerKnown = 2, PeerDespawnPending = 3;
    private static readonly int[] ShellGaps = [701, 301, 132, 57, 23, 10, 4, 1];

    private struct ActorMeta
    {
        public double StartE, StartN, EndE, EndN, LengthM, FwdHdg, RevHdg, HeadingRad, Health, LastStepTime, LastCombatTime, NearestPlayerDistSq;
        public long LastAttackerPeer;
        public uint VisitStamp, PeerPresentStamp;
        public ushort InitialAliveMask, HeadingRev;
        public short TaskConvoyIndex;
        public byte Mode, CarCount;
        public bool Reversing, Arrived, OnFire, InTier1List;
    }

    private struct TaskConvoyRecord { public bool Active, Arrived; public uint TaskId; public TrafficDomain Domain; public TrafficFaction Faction; public int FirstSlotIndex, UnitCount, AliveCount; }
    private struct GlobalEventRecord { public ulong EventId, ActorId; public double EastM, NorthM, SimTime; public int Slot; public uint Param0; public ushort Param1; public EntityEventKind Kind; }
    private struct PeerPendingEvent { public ulong ActorId; public double LastSentAt; public uint Param0, SentSequence; public ushort Param1; public EntityEventKind Kind; }
    private struct PeerSlotState { public bool Active; public long PeerId, BytesSent, PacketsSent; public double Tokens; public ulong LastGlobalEventId; public uint NextRelSeq, HighestAckedSeq; public int KnownCount, PendingEventCount; }
    private readonly record struct AnchorPoint(double EastM, double NorthM, TrafficFaction Faction, byte Kind);

    private readonly int _maxActors, _maxPeers;
    private readonly double _originEasting, _originNorthing, _nominalBytesPerSecond, _burstBytes, _repeatIntervalSeconds;
    private readonly string? _crs;
    private readonly RoadNetworkGraph? _roadGraph;
    private readonly MaritimeLaneCatalog? _maritimeLanes;
    private readonly TrafficSpatialGrid _grid;
    private WorldTrafficDirector _director;
    private TrafficDensityPreset _density = TrafficDensityPreset.Medium;
    private ulong _seed = 1UL, _tickCount, _nextGlobalEventId;
    private double _simTime;
    private uint _nextActorId = 1u, _visitStamp, _peerPresentStampCounter;
    private int _actorCount, _aliveActorCount, _promotedCount, _tier1Count, _nearCount, _convoyCount, _convoySlotCursor, _globalEventWrite, _globalEventCount;

    private readonly TrafficActorRecord[] _actors;
    private readonly ActorMeta[] _meta;
    private readonly int[] _tier0Caps = new int[4], _activeTier0 = new int[4], _convoySlots = new int[MaxTaskConvoys * MaxUnitsPerConvoy];
    private readonly int[] _promotedSlots, _tier1Slots, _nearSlots, _queryScratch, _peerKnownList, _candSpawnSlots, _candDeltaSlots, _candDespawnSlots;
    private readonly double[] _peerLastSentAt, _candSpawnDistSq, _candDeltaDistSq;
    private readonly TaskConvoyRecord[] _convoys = new TaskConvoyRecord[MaxTaskConvoys];
    private readonly GlobalEventRecord[] _globalEvents = new GlobalEventRecord[MaxGlobalEvents];
    private readonly PeerSlotState[] _peers;
    private readonly byte[] _peerKnownState, _packetScratch = new byte[EntityNetProtocol.MaxPacketBytes];
    private readonly uint[] _peerRelSeq, _despawnBatchScratch = new uint[(EntityNetProtocol.MaxPacketBytes - EntityNetProtocol.BatchHeaderSize) / EntityNetProtocol.DespawnEntrySize];
    private readonly ushort[] _peerActorHeadingRev;
    private readonly PeerPendingEvent[] _peerPendingEvents;
    private readonly EntitySpawnEntry[] _spawnBatchScratch = new EntitySpawnEntry[(EntityNetProtocol.MaxPacketBytes - EntityNetProtocol.BatchHeaderSize) / EntityNetProtocol.SpawnEntrySize];
    private List<byte[]>? _activeOutPacketList;
    private readonly EntityPacketSink _listAppendSink;

    public TrafficWorld(
        int maxActors = DefaultMaxActors, int maxPeers = DefaultMaxPeers,
        double originEasting = AirfieldCatalog.DefaultEuropeOriginEasting,
        double originNorthing = AirfieldCatalog.DefaultEuropeOriginNorthing,
        RoadNetworkGraph? roadGraph = null, MaritimeLaneCatalog? maritimeLanes = null,
        double nominalBytesPerSecond = EntityInterestScheduler.DefaultNominalBytesPerSecond,
        double burstBytes = EntityInterestScheduler.DefaultBurstBytes,
        double repeatIntervalSeconds = DefaultRepeatIntervalSeconds,
        string? crs = null)
    {
        if (maxActors < 1) throw new ArgumentOutOfRangeException(nameof(maxActors));
        if (maxPeers < 1) throw new ArgumentOutOfRangeException(nameof(maxPeers));
        if (!double.IsFinite(nominalBytesPerSecond) || nominalBytesPerSecond <= 0.0) throw new ArgumentOutOfRangeException(nameof(nominalBytesPerSecond));
        if (!double.IsFinite(burstBytes) || burstBytes < EntityNetProtocol.MaxPacketBytes) throw new ArgumentOutOfRangeException(nameof(burstBytes));
        if (!double.IsFinite(repeatIntervalSeconds) || repeatIntervalSeconds <= 0.0) throw new ArgumentOutOfRangeException(nameof(repeatIntervalSeconds));

        _maxActors = maxActors; _maxPeers = maxPeers;
        _originEasting = originEasting; _originNorthing = originNorthing;
        _crs = string.IsNullOrWhiteSpace(crs) ? null : crs.Trim();
        _roadGraph = roadGraph; _maritimeLanes = maritimeLanes;
        _nominalBytesPerSecond = nominalBytesPerSecond; _burstBytes = burstBytes; _repeatIntervalSeconds = repeatIntervalSeconds;

        _grid = new TrafficSpatialGrid(maxActors, TrafficSpatialGrid.DefaultCellSizeMeters);
        _director = new WorldTrafficDirector(_seed, new MissionDate(1944, 6, 6), _density, maxActors, 10u, roadGraph, maritimeLanes);
        ApplyDensityCaps(_density);

        _actors = new TrafficActorRecord[maxActors]; _meta = new ActorMeta[maxActors];
        _promotedSlots = new int[maxActors]; _tier1Slots = new int[maxActors]; _nearSlots = new int[maxActors]; _queryScratch = new int[maxActors];
        _peers = new PeerSlotState[maxPeers]; _peerKnownState = new byte[maxPeers * maxActors]; _peerRelSeq = new uint[maxPeers * maxActors];
        _peerActorHeadingRev = new ushort[maxPeers * maxActors]; _peerLastSentAt = new double[maxPeers * maxActors];
        Array.Fill(_peerLastSentAt, double.NegativeInfinity);
        _peerKnownList = new int[maxPeers * MaxKnownPerPeer]; _peerPendingEvents = new PeerPendingEvent[maxPeers * MaxPendingEventsPerPeer];
        _candSpawnSlots = new int[maxActors]; _candSpawnDistSq = new double[maxActors];
        _candDeltaSlots = new int[maxActors]; _candDeltaDistSq = new double[maxActors];
        _candDespawnSlots = new int[maxActors]; _listAppendSink = AppendPacketToActiveList;
    }

    public WorldTrafficDirector Director => _director;
    public TrafficSpatialGrid SpatialGrid => _grid;
    public int ActorCount => _actorCount;
    public int AliveActorCount => _aliveActorCount;
    public int MaxActors => _maxActors;
    public int ActiveTier0Air => _activeTier0[(int)TrafficDomain.Air];
    public int ActiveTier0Road => _activeTier0[(int)TrafficDomain.Road];
    public int ActiveTier0Rail => _activeTier0[(int)TrafficDomain.Rail];
    public int ActiveTier0Sea => _activeTier0[(int)TrafficDomain.Sea];
    public int TotalActiveTier0 => _promotedCount;
    public int ActiveTier1Count => _tier1Count;
    public int ActiveTier2Count => _aliveActorCount - _promotedCount - _tier1Count is int r && r > 0 ? r : 0;
    public int TaskConvoyCount => _convoyCount;
    public TrafficDensityPreset Density => _density;
    public double SimTimeSeconds => _simTime;
    public ulong TickCount => _tickCount;
    public ulong Seed => _seed;

    public ref readonly TrafficActorRecord GetActor(int slot) => ref _actors[slot];
    public double GetActorHeadingRad(int slot) => _meta[slot].HeadingRad;
    public double GetActorHealth(int slot) => _meta[slot].Health;
    public int FindActorSlot(uint actorId) => actorId == 0u ? -1 : _director.FindActorIndex(actorId);

    public bool TryGetActorById(uint actorId, out TrafficActorRecord record, out double headingRad)
    {
        int slot = FindActorSlot(actorId);
        if (slot < 0) { record = default; headingRad = 0.0; return false; }
        CatchUpActorIfNeeded(slot);
        record = _actors[slot]; headingRad = _meta[slot].HeadingRad;
        return true;
    }

    public bool TryGetTaskIdForActor(uint actorId, out uint taskId)
    {
        int slot = FindActorSlot(actorId);
        if (slot >= 0 && _meta[slot].TaskConvoyIndex >= 0) { taskId = _convoys[_meta[slot].TaskConvoyIndex].TaskId; return true; }
        taskId = 0u; return false;
    }

    public void LatLonToLocalEnu(double latDeg, double lonDeg, out double eastM, out double northM)
    {
        (double east, double north, _) = AirfieldCatalog.ProjectToCrs(latDeg, lonDeg, _crs);
        eastM = east - _originEasting; northM = north - _originNorthing;
    }

    public void LocalEnuToLatLon(double eastM, double northM, out double latDeg, out double lonDeg) =>
        (latDeg, lonDeg) = AirfieldCatalog.LocalGridToGeodeticDegreesForCrs(eastM, northM, _originEasting, _originNorthing, _crs);

    public static TrafficFaction ParseCoalitionFaction(string? coalition)
    {
        if (string.IsNullOrWhiteSpace(coalition)) return TrafficFaction.Neutral;
        string c = coalition.Trim().ToLowerInvariant();
        if (c.Contains("axis") || c.Contains("germ") || c.Contains("luft") || c.Contains("wehr")
            || c.Contains("ital") || c.Contains("japan") || c.Contains("ijn") || c.Contains("imperial"))
            return TrafficFaction.Axis;
        if (c.Contains("soviet") || c.Contains("ussr") || c.Contains("vvs") || c.Contains("red")) return TrafficFaction.Soviet;
        if (c.Contains("allie") || c.Contains("allied") || c.Contains("raf") || c.Contains("usaf") || c.Contains("usaaf") || c.Contains("uk") || c.Contains("brit") || c.Contains("blue")) return TrafficFaction.Allies;
        return TrafficFaction.Neutral;
    }

    private static TrafficFaction ResolveOperationCoalitionFaction(OperationDefinition op, string? coalitionId)
    {
        TrafficFaction direct = ParseCoalitionFaction(coalitionId);
        if (direct != TrafficFaction.Allies) return direct;
        int colIdx = op.FindCoalitionIndex(coalitionId ?? string.Empty);
        if (colIdx >= 0 && ParseCoalitionFaction(op.Coalitions[colIdx].DisplayName) == TrafficFaction.Soviet)
        {
            return TrafficFaction.Soviet;
        }
        return direct;
    }

    public static short EncodeHeadingCdeg(double h) => (short)ClampInt((int)DeterministicMath.Floor(WrapSignedRadians(h) * (18000.0 / DeterministicMath.Pi) + 0.5), -18000, 18000);
    public static double DecodeHeadingCdeg(short cdeg) => NormalizeHeadingRad(cdeg * (DeterministicMath.Pi / 18000.0));
    public static ushort EncodeCourseCdeg(double h) { int c = (int)DeterministicMath.Floor(NormalizeHeadingRad(h) * (18000.0 / DeterministicMath.Pi) + 0.5) % 36000; return (ushort)(c < 0 ? c + 36000 : c); }
    public static double DecodeCourseCdeg(ushort cdeg) => NormalizeHeadingRad((cdeg % 36000) * (DeterministicMath.Pi / 18000.0));
    public static byte EncodeHeadingByte(double h) => (byte)((int)DeterministicMath.Floor(NormalizeHeadingRad(h) * (256.0 / DeterministicMath.TwoPi) + 0.5) & 255);
    public static double DecodeHeadingByte(byte b) => b * (DeterministicMath.TwoPi / 256.0);

    /// <summary>Deterministically seeds road, rail, coastal sea, and rear liaison air traffic across the operation AO box.</summary>
    public int SeedOperationAo(OperationDefinition op, AirfieldCatalog? airfields, TrafficDensityPreset density, ulong seed)
    {
        ArgumentNullException.ThrowIfNull(op);
        ResetWorldState(op.MissionDate, density, seed);
        if (density == TrafficDensityPreset.Off) return 0;

        int reserve = _maxActors >= 512 ? (_maxActors / 8 < 256 ? _maxActors / 8 : 256) : 0;
        int ambientCap = _maxActors - reserve;
        if (ambientCap <= 0) return 0;

        (int tRoad, int tRail, int tSea, int tAir) = density switch
        {
            TrafficDensityPreset.Low => (240, 24, 48, 32),
            TrafficDensityPreset.High => (1400, 120, 280, 200),
            _ => (640, 56, 120, 84),
        };
        int tTotal = tRoad + tRail + tSea + tAir;
        if (tTotal > ambientCap)
        {
            double sc = (double)ambientCap / tTotal;
            tRoad = (int)DeterministicMath.Floor(tRoad * sc); tRail = (int)DeterministicMath.Floor(tRail * sc);
            tSea = (int)DeterministicMath.Floor(tSea * sc); tAir = ambientCap - tRoad - tRail - tSea;
        }

        LatLonToLocalEnu(op.AoBounds.MinLat, op.AoBounds.MinLon, out double swE, out double swN);
        LatLonToLocalEnu(op.AoBounds.MaxLat, op.AoBounds.MaxLon, out double neE, out double neN);
        double minE = DeterministicMath.Min(swE, neE), maxE = DeterministicMath.Max(swE, neE);
        double minN = DeterministicMath.Min(swN, neN), maxN = DeterministicMath.Max(swN, neN);
        double spanE = DeterministicMath.Max(20_000.0, maxE - minE), spanN = DeterministicMath.Max(20_000.0, maxN - minN);

        var anchors = new List<AnchorPoint>(op.Airfields.Length + op.Sectors.Length + op.StaticTargets.Length);
        for (int i = 0; i < op.Airfields.Length; i++)
        {
            ResolveOperationAirfield(op, op.Airfields[i], airfields, minE, maxE, minN, maxN, i, out double ae, out double an);
            anchors.Add(new AnchorPoint(ae, an, ResolveOperationCoalitionFaction(op, op.Airfields[i].Coalition), 0));
        }
        for (int i = 0; i < op.Sectors.Length; i++)
        {
            if (string.IsNullOrWhiteSpace(op.Sectors[i].Owner)) continue;
            LatLonToLocalEnu(op.Sectors[i].Lat, op.Sectors[i].Lon, out double se, out double sn);
            anchors.Add(new AnchorPoint(se, sn, ResolveOperationCoalitionFaction(op, op.Sectors[i].Owner), 1));
        }
        for (int i = 0; i < op.StaticTargets.Length; i++)
        {
            LatLonToLocalEnu(op.StaticTargets[i].Lat, op.StaticTargets[i].Lon, out double te, out double tn);
            anchors.Add(new AnchorPoint(te, tn, ResolveOperationCoalitionFaction(op, op.StaticTargets[i].Coalition), 2));
        }
        if (anchors.Count == 0) { anchors.Add(new AnchorPoint(minE + 0.3 * spanE, minN + 0.5 * spanN, TrafficFaction.Allies, 1)); anchors.Add(new AnchorPoint(minE + 0.7 * spanE, minN + 0.5 * spanN, TrafficFaction.Axis, 1)); }

        var rng = new DeterministicRandom(seed ^ HashString64(op.Id) ^ ((ulong)(uint)op.MissionDate.Packed << 17));
        if (op.MissionProfile == OnlineMissionProfile.BlitzWaveDefense)
        {
            SeedDefendedBlitzGroundColumns(ref rng, op);
        }
        SeedDomainActors(ref rng, TrafficDomain.Road, op.MissionDate, anchors, minE, maxE, minN, maxN, tRoad);
        SeedDomainActors(ref rng, TrafficDomain.Rail, op.MissionDate, anchors, minE, maxE, minN, maxN, tRail);
        SeedDomainActors(ref rng, TrafficDomain.Sea, op.MissionDate, anchors, minE, maxE, minN, maxN, tSea);
        SeedDomainActors(ref rng, TrafficDomain.Air, op.MissionDate, anchors, minE, maxE, minN, maxN, tAir);
        return _actorCount;
    }

    private void SeedDefendedBlitzGroundColumns(ref DeterministicRandom rng, OperationDefinition op)
    {
        string defenderCol = op.ResolveEffectiveCoopCoalition();
        for (int i = 0; i < op.StaticTargets.Length; i++)
        {
            OperationStaticTargetDef st = op.StaticTargets[i];
            if (!string.Equals(st.Coalition, defenderCol, StringComparison.OrdinalIgnoreCase)) continue;
            TrafficFaction fac = ResolveOperationCoalitionFaction(op, st.Coalition);
            LatLonToLocalEnu(st.Lat, st.Lon, out double te, out double tn);

            // Stage two visible friendly armored/truck columns right around each defended Blitz ground objective.
            for (int col = 0; col < 2 && _actorCount + 4 <= _maxActors; col++)
            {
                double ang = (col * 1.9 + i * 0.85) + rng.NextDouble() * 0.4;
                double sE = te + DeterministicMath.Sin(ang) * 320.0;
                double sN = tn + DeterministicMath.Cos(ang) * 320.0;
                double eE = te - DeterministicMath.Sin(ang) * 320.0;
                double eN = tn - DeterministicMath.Cos(ang) * 320.0;
                double len = DeterministicMath.Sqrt((eE - sE) * (eE - sE) + (eN - sN) * (eN - sN));
                double fwdHdg = NormalizeHeadingRad(DeterministicMath.Atan2(eE - sE, eN - sN));
                double revHdg = NormalizeHeadingRad(fwdHdg + DeterministicMath.Pi);
                for (int u = 0; u < 4 && _actorCount < _maxActors; u++)
                {
                    double prog = 80.0 + u * 45.0;
                    double frac = len > 1.0 ? prog / len : 0.0;
                    double ae = sE + (eE - sE) * frac, an = sN + (eN - sN) * frac;
                    uint arch = u < 2 ? 2u : 1u; // armor + trucks
                    AddActorInternal(TrafficDomain.Road, fac, arch, (uint)(0x7000_0000 + i * 8 + col),
                        sE, sN, eE, eN, len, prog, ae, an, 0, 550, fwdHdg, revHdg,
                        RoutePingPong, false, 0x000F, TrafficCargoKind.Supply, 0, -1);
                }
            }
        }
    }

    /// <summary>Registers a trackable mission convoy bound to <paramref name="taskId"/>, returning its actor IDs.</summary>
    public uint[] SpawnTaskConvoy(
        uint taskId, TrafficDomain domain, string coalition,
        double startLat, double startLon, double destLat, double destLon, int unitCount, double speedMs)
    {
        if (unitCount < 1) throw new ArgumentOutOfRangeException(nameof(unitCount));
        if (!double.IsFinite(speedMs) || speedMs <= 0.0) throw new ArgumentOutOfRangeException(nameof(speedMs));
        if (_convoyCount >= MaxTaskConvoys) throw new InvalidOperationException("Maximum active task convoy capacity reached.");
        for (int i = 0; i < _convoyCount; i++)
            if (_convoys[i].Active && _convoys[i].TaskId == taskId) throw new ArgumentException($"Task convoy {taskId} already registered.", nameof(taskId));

        int clamped = unitCount > MaxUnitsPerConvoy ? MaxUnitsPerConvoy : unitCount;
        if (_actorCount + clamped > _maxActors || _convoySlotCursor + clamped > _convoySlots.Length)
            throw new InvalidOperationException("Insufficient actor pool capacity for task convoy.");

        LatLonToLocalEnu(startLat, startLon, out double startE, out double startN);
        LatLonToLocalEnu(destLat, destLon, out double destE, out double destN);
        double dE = destE - startE, dN = destN - startN, routeLen = DeterministicMath.Sqrt(dE * dE + dN * dN);
        double headingRad = routeLen > 1.0 ? NormalizeHeadingRad(DeterministicMath.Atan2(dE, dN)) : 0.5;
        double revHeadingRad = NormalizeHeadingRad(headingRad + DeterministicMath.Pi);
        TrafficFaction faction = ParseCoalitionFaction(coalition);
        double defSpacing = domain switch { TrafficDomain.Sea => 620.0, TrafficDomain.Air => 180.0, TrafficDomain.Rail => 22.0, _ => 45.0 };
        double spacing = clamped > 1 && routeLen > 10.0 ? DeterministicMath.Min(defSpacing, (routeLen * 0.15) / (clamped - 1)) : 0.0;

        int convoyIdx = _convoyCount++;
        _convoys[convoyIdx] = new TaskConvoyRecord
        {
            Active = true, TaskId = taskId, Domain = domain, Faction = faction,
            FirstSlotIndex = _convoySlotCursor, UnitCount = clamped, AliveCount = clamped,
            Arrived = routeLen <= ConvoyArrivalToleranceMeters,
        };

        var actorIds = new uint[clamped];
        int altM = domain == TrafficDomain.Air ? 1200 : 0;
        ushort aliveMask = domain switch { TrafficDomain.Sea => 0x00FF, TrafficDomain.Rail => (ushort)((1 << ClampInt(clamped, 1, 15)) - 1), TrafficDomain.Road => 0x000F, _ => 0x0001 };
        uint archId = PickArchetypeId(domain, faction, (int)(taskId & 7u)), routeId = 0x8000_0000u | (taskId & 0x7FFF_FFFFu);
        int speedCmS = ClampInt((int)DeterministicMath.Floor(speedMs * 100.0 + 0.5), 1, short.MaxValue);

        for (int i = 0; i < clamped; i++)
        {
            double prog = (clamped - 1 - i) * spacing, frac = routeLen > 1e-3 ? DeterministicMath.Clamp(prog / routeLen, 0.0, 1.0) : 0.0;
            TrafficCargoKind cargo = domain == TrafficDomain.Sea && (i & 1) == 1 ? TrafficCargoKind.Fuel : (i == 0 ? TrafficCargoKind.Supply : TrafficCargoKind.Ammunition);
            int slot = AddActorInternal(domain, faction, archId, routeId, startE, startN, destE, destN, routeLen,
                prog, startE + dE * frac, startN + dN * frac, altM, speedCmS, headingRad, revHeadingRad,
                RouteOneWayTask, false, aliveMask, cargo, domain == TrafficDomain.Rail ? (byte)ClampInt(clamped, 1, 24) : (byte)0, (short)convoyIdx);
            _convoySlots[_convoySlotCursor++] = slot;
            actorIds[i] = (uint)_actors[slot].ActorId;
        }
        return actorIds;
    }

    /// <summary>Returns live survival, lead WGS84 position, and destination arrival status for a task convoy. Zero alloc.</summary>
    public TaskConvoyStatus GetTaskConvoyStatus(uint taskId)
    {
        for (int c = 0; c < _convoyCount; c++)
        {
            ref TaskConvoyRecord convoy = ref _convoys[c];
            if (!convoy.Active || convoy.TaskId != taskId) continue;
            int leadSlot = -1; double bestProg = double.NegativeInfinity;
            for (int i = 0; i < convoy.UnitCount; i++)
            {
                int slot = _convoySlots[convoy.FirstSlotIndex + i];
                if (_actors[slot].IsDead) continue;
                CatchUpActorIfNeeded(slot);
                if (_actors[slot].ProgressMeters > bestProg) { bestProg = _actors[slot].ProgressMeters; leadSlot = slot; }
                if (_meta[slot].Arrived) convoy.Arrived = true;
            }
            if (leadSlot < 0 && convoy.UnitCount > 0) leadSlot = _convoySlots[convoy.FirstSlotIndex];
            double leadLat = 0.0, leadLon = 0.0;
            if (leadSlot >= 0) LocalEnuToLatLon(_actors[leadSlot].EastMeters, _actors[leadSlot].NorthMeters, out leadLat, out leadLon);
            double frac = convoy.UnitCount > 0 ? (double)(convoy.UnitCount - convoy.AliveCount) / convoy.UnitCount : 0.0;
            return new TaskConvoyStatus(convoy.UnitCount, convoy.AliveCount, frac, leadLat, leadLon, convoy.Arrived);
        }
        return default;
    }

    /// <summary>Applies normalized damage (<c>0..1</c>) to an actor, queuing Channel 3 events and updating convoys. Zero alloc.</summary>
    public bool ApplyDamageToActor(uint actorId, double damage01, long attackerPeerId) =>
        ApplyDamageToActor(actorId, damage01, attackerPeerId, out _, out _);

    public bool ApplyDamageToActor(uint actorId, double damage01, long attackerPeerId, out bool destroyed, out uint taskId)
    {
        destroyed = false; taskId = 0u;
        if (!double.IsFinite(damage01) || damage01 <= 0.0) return false;
        int slot = FindActorSlot(actorId);
        if (slot < 0 || _actors[slot].IsDead) return false;

        CatchUpActorIfNeeded(slot);
        ref TrafficActorRecord rec = ref _actors[slot];
        ref ActorMeta m = ref _meta[slot];
        if (m.TaskConvoyIndex >= 0) taskId = _convoys[m.TaskConvoyIndex].TaskId;

        double dmg = DeterministicMath.Clamp(damage01, 0.0, 1.0), newHealth = DeterministicMath.Max(0.0, m.Health - dmg);
        m.Health = newHealth; m.LastAttackerPeer = attackerPeerId; m.LastCombatTime = _simTime;
        rec.LastCombatTick = (uint)_tickCount; rec.SetFlag(TrafficActorFlags.InCombat, true);
        rec.DamageSummary = (ushort)ClampInt((int)DeterministicMath.Floor((1.0 - newHealth) * 255.0 + 0.5), 0, 255);
        rec.AliveMask = ScaleAliveMask(m.InitialAliveMask, newHealth);

        uint atk = unchecked((uint)attackerPeerId);
        ushort dmgP = (ushort)ClampInt((int)DeterministicMath.Floor(dmg * 1000.0 + 0.5), 0, 1000);
        if (newHealth <= 1e-6) { destroyed = true; KillActorInternal(slot, atk); return true; }

        _director.TrySyncActorDamage(slot, rec.AliveMask, rec.DamageSummary, true, (uint)_tickCount);
        if (newHealth <= 0.5 && !m.OnFire) { m.OnFire = true; RecordGlobalEvent(slot, rec.ActorId, EntityEventKind.FireStart, rec.EastMeters, rec.NorthMeters, atk, dmgP); }
        else RecordGlobalEvent(slot, rec.ActorId, EntityEventKind.Hit, rec.EastMeters, rec.NorthMeters, atk, dmgP);
        return true;
    }

    /// <summary>Applies area damage at WGS84 (<paramref name="lat"/>, <paramref name="lon"/>) within <paramref name="radiusM"/>. Zero alloc.</summary>
    public int ApplyAreaDamage(double lat, double lon, double radiusM, double damage01, long attackerPeerId)
    {
        if (!double.IsFinite(lat) || !double.IsFinite(lon)) return 0;
        LatLonToLocalEnu(lat, lon, out double eastM, out double northM);
        return ApplyAreaDamageLocal(eastM, northM, radiusM, damage01, attackerPeerId);
    }

    /// <summary>Applies area damage in local ENU metres using <see cref="TrafficSpatialGrid"/>. Zero alloc.</summary>
    public int ApplyAreaDamageLocal(double eastM, double northM, double radiusM, double damage01, long attackerPeerId)
    {
        if (!double.IsFinite(eastM) || !double.IsFinite(northM) || !double.IsFinite(radiusM) || radiusM <= 0.0 || !double.IsFinite(damage01) || damage01 <= 0.0) return 0;
        int hits = _grid.QueryRadius(eastM, northM, radiusM + 2_000.0, _queryScratch), damaged = 0;
        double rSq = radiusM * radiusM;
        for (int i = 0; i < hits; i++)
        {
            int slot = _queryScratch[i];
            if (_actors[slot].IsDead) continue;
            CatchUpActorIfNeeded(slot);
            ref readonly TrafficActorRecord rec = ref _actors[slot];
            if (rec.Domain == TrafficDomain.Air && rec.AltitudeMeters > radiusM) continue;
            double dx = rec.EastMeters - eastM, dy = rec.NorthMeters - northM;
            if (dx * dx + dy * dy <= rSq && ApplyDamageToActor((uint)rec.ActorId, damage01, attackerPeerId)) damaged++;
        }
        return damaged;
    }

    /// <summary>
    /// Advances active actors along deterministic routes, updates <see cref="TrafficSpatialGrid"/>,
    /// promotes/demotes Tier-0/1/2 in O(k) (keeping real heading at all tiers), and refills peer token buckets.
    /// Strictly <c>0 B/tick</c> steady-state allocation.
    /// </summary>
    public void Tick(double dt, ReadOnlySpan<(double EastM, double NorthM)> playerPositions)
    {
        if (dt <= 0.0 || !double.IsFinite(dt)) return;
        _simTime += dt; _tickCount++;

        double refill = _nominalBytesPerSecond * dt;
        for (int p = 0; p < _maxPeers; p++) if (_peers[p].Active) _peers[p].Tokens = DeterministicMath.Min(_burstBytes, _peers[p].Tokens + refill);
        if (_actorCount == 0) return;

        // 1. O(players * k) spatial-grid near discovery (zero Sqrt).
        AdvanceVisitStamp(); _nearCount = 0;
        const double nearQueryR = WorldTrafficDirector.Tier1OuterRadiusMeters + WorldTrafficDirector.HysteresisMeters;
        const double tier1OuterSq = WorldTrafficDirector.Tier1OuterRadiusMeters * WorldTrafficDirector.Tier1OuterRadiusMeters;
        for (int p = 0; p < playerPositions.Length; p++)
        {
            double pe = playerPositions[p].EastM, pn = playerPositions[p].NorthM;
            if (!double.IsFinite(pe) || !double.IsFinite(pn)) continue;
            int hitCount = _grid.QueryRadius(pe, pn, nearQueryR, _queryScratch);
            for (int h = 0; h < hitCount; h++)
            {
                int slot = _queryScratch[h]; if (_actors[slot].IsDead) continue;
                double dx = _actors[slot].EastMeters - pe, dy = _actors[slot].NorthMeters - pn, dSq = dx * dx + dy * dy;
                if (_meta[slot].VisitStamp != _visitStamp) { _meta[slot].VisitStamp = _visitStamp; _meta[slot].NearestPlayerDistSq = dSq; _nearSlots[_nearCount++] = slot; }
                else if (dSq < _meta[slot].NearestPlayerDistSq) _meta[slot].NearestPlayerDistSq = dSq;
            }
        }

        // 2. Demote Tier-0 outside bubble+hysteresis after >= 30 s combat-free, and Tier-1 outside 45 km.
        for (int i = _promotedCount - 1; i >= 0; i--)
        {
            int slot = _promotedSlots[i]; ref TrafficActorRecord rec = ref _actors[slot];
            if (rec.IsDead) { RemovePromotedAt(i); continue; }
            ref ActorMeta m = ref _meta[slot];
            if (rec.IsInCombat && (_simTime - m.LastCombatTime) >= WorldTrafficDirector.MinDemotionCombatFreeSeconds) rec.SetFlag(TrafficActorFlags.InCombat, false);
            double dSq = m.VisitStamp == _visitStamp ? m.NearestPlayerDistSq : double.PositiveInfinity, demoteR = Tier0RadiusFor(rec.Domain) + WorldTrafficDirector.HysteresisMeters;
            if (dSq > demoteR * demoteR && !rec.IsInCombat && (double.IsNegativeInfinity(m.LastCombatTime) || (_simTime - m.LastCombatTime) >= WorldTrafficDirector.MinDemotionCombatFreeSeconds))
            {
                RemovePromotedAt(i); rec.SetFlag(TrafficActorFlags.Promoted, false);
                if (dSq <= tier1OuterSq) { rec.Tier = TrafficTier.Tier1; AddTier1Slot(slot); } else rec.Tier = TrafficTier.Tier2;
            }
        }
        for (int i = _tier1Count - 1; i >= 0; i--)
        {
            int slot = _tier1Slots[i]; ref TrafficActorRecord rec = ref _actors[slot];
            if (rec.IsDead || rec.IsPromoted || _meta[slot].VisitStamp != _visitStamp || _meta[slot].NearestPlayerDistSq > tier1OuterSq)
            { RemoveTier1At(i); if (!rec.IsDead && !rec.IsPromoted) rec.Tier = TrafficTier.Tier2; }
        }

        // 3. Promote near candidates into Tier 0 (O(1) cached eviction ceiling) or Tier 1.
        Span<int> worstPos = stackalloc int[4]; Span<double> worstDistSq = stackalloc double[4]; Span<bool> worstKnown = stackalloc bool[4];
        worstPos.Fill(-1); worstDistSq.Fill(0.0); worstKnown.Fill(false);
        for (int i = 0; i < _nearCount; i++)
        {
            int slot = _nearSlots[i]; ref TrafficActorRecord rec = ref _actors[slot];
            if (rec.IsDead || rec.IsPromoted) continue;
            double dSq = _meta[slot].NearestPlayerDistSq, promoteR = Tier0RadiusFor(rec.Domain);
            int domIdx = (int)rec.Domain, cap = _tier0Caps[domIdx];
            if (dSq <= promoteR * promoteR && cap > 0)
            {
                if (_activeTier0[domIdx] >= cap)
                {
                    if (!worstKnown[domIdx]) { worstPos[domIdx] = FindFarthestEvictablePos(rec.Domain, out worstDistSq[domIdx]); worstKnown[domIdx] = true; }
                    if (worstPos[domIdx] >= 0 && dSq < worstDistSq[domIdx])
                    {
                        int vp = worstPos[domIdx], vs = _promotedSlots[vp]; RemovePromotedAt(vp); _actors[vs].SetFlag(TrafficActorFlags.Promoted, false);
                        double vdSq = _meta[vs].VisitStamp == _visitStamp ? _meta[vs].NearestPlayerDistSq : double.PositiveInfinity;
                        if (vdSq <= tier1OuterSq) { _actors[vs].Tier = TrafficTier.Tier1; AddTier1Slot(vs); } else _actors[vs].Tier = TrafficTier.Tier2;
                        worstKnown[domIdx] = false;
                    }
                }
                if (_activeTier0[domIdx] < cap)
                { CatchUpActorToTime(slot, _simTime - dt); _promotedSlots[_promotedCount++] = slot; _activeTier0[domIdx]++; rec.SetFlag(TrafficActorFlags.Promoted, true); rec.Tier = TrafficTier.Tier0; continue; }
            }
            if (dSq <= tier1OuterSq) { if (rec.Tier == TrafficTier.Tier2) CatchUpActorToTime(slot, _simTime - dt); rec.Tier = TrafficTier.Tier1; AddTier1Slot(slot); }
            else rec.Tier = TrafficTier.Tier2;
        }

        // 4. Step Tier-0 every tick, Tier-1 at 0.5 s, task convoys every tick, and Tier-2 in 1/16 staggered batches.
        for (int i = 0; i < _promotedCount; i++) if (!_actors[_promotedSlots[i]].IsDead) AdvanceActorToTime(_promotedSlots[i], _simTime);
        for (int i = 0; i < _tier1Count; i++) { int s = _tier1Slots[i]; if (!_actors[s].IsDead && (_simTime - _meta[s].LastStepTime) >= WorldTrafficDirector.Tier1StepSeconds - 1e-6) AdvanceActorToTime(s, _simTime); }
        for (int c = 0; c < _convoyCount; c++)
        {
            ref TaskConvoyRecord cv = ref _convoys[c]; if (!cv.Active || cv.AliveCount == 0) continue;
            for (int u = 0; u < cv.UnitCount; u++) { int s = _convoySlots[cv.FirstSlotIndex + u]; if (_actors[s].IsDead) continue; if (_meta[s].LastStepTime < _simTime) AdvanceActorToTime(s, _simTime); if (_meta[s].Arrived) cv.Arrived = true; }
        }
        for (int s = (int)(_tickCount & (Tier2StaggerBuckets - 1)); s < _actorCount; s += Tier2StaggerBuckets)
            if (!_actors[s].IsDead && _actors[s].Tier == TrafficTier.Tier2 && _meta[s].LastStepTime < _simTime) AdvanceActorToTime(s, _simTime);
    }

    /// <summary>Emits bandwidth-capped Channel 3 packets (<c>34..37</c>) for one peer with ack/repeat until acknowledged.</summary>
    public int BuildPeerChannel3Packets(long peerId, double peerEastM, double peerNorthM, double maxBytesPerTick, List<byte[]> outPackets)
    {
        ArgumentNullException.ThrowIfNull(outPackets);
        _activeOutPacketList = outPackets;
        try { return EmitPeerChannel3Packets(peerId, peerEastM, peerNorthM, maxBytesPerTick, _listAppendSink); }
        finally { _activeOutPacketList = null; }
    }

    /// <summary>Zero-allocation Channel 3 packet emitter invoking <paramref name="sink"/> per MTU-safe packet.</summary>
    public int EmitPeerChannel3Packets(long peerId, double peerEastM, double peerNorthM, double maxBytesPerTick, EntityPacketSink sink)
    {
        ArgumentNullException.ThrowIfNull(sink);
        if (!double.IsFinite(peerEastM) || !double.IsFinite(peerNorthM) || !double.IsFinite(maxBytesPerTick) || maxBytesPerTick <= 0.0) return 0;
        int p = EnsurePeerSlot(peerId);
        if (p < 0) return 0;
        double budget = DeterministicMath.Min(_peers[p].Tokens, maxBytesPerTick);
        if (budget < EntityNetProtocol.EventPacketSize) return 0;

        int peerBase = p * _maxActors, knownBase = p * MaxKnownPerPeer, spawnCand = 0, deltaCand = 0, despawnCand = 0;
        AdvancePeerPresentStamp();

        int hits = _grid.QueryRadius(peerEastM, peerNorthM, EntityInterestScheduler.FarAirRadiusMeters, _queryScratch);
        for (int h = 0; h < hits; h++)
        {
            int slot = _queryScratch[h]; if (_actors[slot].IsDead) continue;
            CatchUpActorIfNeeded(slot);
            ref readonly TrafficActorRecord rec = ref _actors[slot];
            double dx = rec.EastMeters - peerEastM, dy = rec.NorthMeters - peerNorthM, dSq = dx * dx + dy * dy;
            double maxR = rec.Domain == TrafficDomain.Air ? EntityInterestScheduler.FarAirRadiusMeters : EntityInterestScheduler.MidRadiusMeters;
            if (dSq > maxR * maxR) continue;
            _meta[slot].PeerPresentStamp = _peerPresentStampCounter;
            byte state = _peerKnownState[peerBase + slot];
            if (state == PeerUnknown || (state == PeerSpawnPending && _simTime - _peerLastSentAt[peerBase + slot] >= _repeatIntervalSeconds - 1e-6)
                || (state == PeerKnown && _peerActorHeadingRev[peerBase + slot] != _meta[slot].HeadingRev))
            { _candSpawnSlots[spawnCand] = slot; _candSpawnDistSq[spawnCand++] = dSq; }
            else if (state == PeerKnown)
            {
                double iv = EntityInterestScheduler.IntervalFor(DeterministicMath.Sqrt(dSq), rec.Domain);
                if (!double.IsPositiveInfinity(iv) && _simTime - _peerLastSentAt[peerBase + slot] >= iv - 1e-6) { _candDeltaSlots[deltaCand] = slot; _candDeltaDistSq[deltaCand++] = dSq; }
            }
        }

        for (int i = 0; i < _peers[p].KnownCount; i++)
        {
            int slot = _peerKnownList[knownBase + i]; byte state = _peerKnownState[peerBase + slot];
            if (state == PeerDespawnPending) { if (_peerRelSeq[peerBase + slot] == 0u || _simTime - _peerLastSentAt[peerBase + slot] >= _repeatIntervalSeconds - 1e-6) _candDespawnSlots[despawnCand++] = slot; }
            else if (_actors[slot].IsDead || (_meta[slot].PeerPresentStamp != _peerPresentStampCounter && IsOutsideDespawnRadius(slot, peerEastM, peerNorthM)))
            { _peerKnownState[peerBase + slot] = PeerDespawnPending; _peerRelSeq[peerBase + slot] = 0u; _candDespawnSlots[despawnCand++] = slot; }
        }

        SweepGlobalEventsForPeer(p, peerBase, peerEastM, peerNorthM);
        int totalBytes = 0, evtBase = p * MaxPendingEventsPerPeer;

        // Priority 1: EntityEvents (37), 2: DespawnBatch (36), 3: SpawnBatch (34), 4: StateDelta (35).
        for (int i = 0; i < _peers[p].PendingEventCount && budget >= EntityNetProtocol.EventPacketSize; i++)
        {
            ref PeerPendingEvent pe = ref _peerPendingEvents[evtBase + i];
            if (pe.SentSequence != 0u && _simTime - pe.LastSentAt < _repeatIntervalSeconds - 1e-6) continue;
            uint seq = _peers[p].NextRelSeq++;
            var msg = new EntityEventMessage(seq, pe.ActorId, pe.Kind, pe.Param0, pe.Param1);
            int len = EntityNetProtocol.WriteEvent(in msg, _packetScratch);
            if (len <= 0 || len > budget) break;
            pe.SentSequence = seq; pe.LastSentAt = _simTime; ConsumePeerBudget(p, len, ref budget, ref totalBytes); sink(p, _packetScratch.AsSpan(0, len));
        }
        for (int dc = 0; dc < despawnCand;)
        {
            int maxPkt = (int)DeterministicMath.Floor(DeterministicMath.Min(budget, EntityNetProtocol.MaxPacketBytes));
            int avail = (maxPkt - EntityNetProtocol.BatchHeaderSize) / EntityNetProtocol.DespawnEntrySize; if (avail <= 0) break;
            int batch = ClampInt(despawnCand - dc, 0, avail < _despawnBatchScratch.Length ? avail : _despawnBatchScratch.Length);
            for (int i = 0; i < batch; i++) _despawnBatchScratch[i] = unchecked((uint)_actors[_candDespawnSlots[dc + i]].ActorId);
            uint seq = _peers[p].NextRelSeq++;
            int len = EntityNetProtocol.WriteDespawnBatch(seq, _despawnBatchScratch.AsSpan(0, batch), _packetScratch.AsSpan(0, maxPkt), out int wrote);
            if (wrote <= 0 || len <= 0) break;
            for (int i = 0; i < wrote; i++) { int s = _candDespawnSlots[dc + i]; _peerRelSeq[peerBase + s] = seq; _peerLastSentAt[peerBase + s] = _simTime; }
            dc += wrote; ConsumePeerBudget(p, len, ref budget, ref totalBytes); sink(p, _packetScratch.AsSpan(0, len));
        }
        if (spawnCand > 1) SortByDistSq(_candSpawnSlots, _candSpawnDistSq, spawnCand);
        for (int sc = 0; sc < spawnCand;)
        {
            int maxPkt = (int)DeterministicMath.Floor(DeterministicMath.Min(budget, EntityNetProtocol.MaxPacketBytes));
            int avail = (maxPkt - EntityNetProtocol.BatchHeaderSize) / EntityNetProtocol.SpawnEntrySize; if (avail <= 0) break;
            int built = 0, newSlotsInBatch = 0, limit = avail < _spawnBatchScratch.Length ? avail : _spawnBatchScratch.Length;
            while (sc < spawnCand && built < limit)
            {
                int s = _candSpawnSlots[sc++];
                bool isNew = _peerKnownState[peerBase + s] == PeerUnknown;
                if (isNew && _peers[p].KnownCount + newSlotsInBatch >= MaxKnownPerPeer) continue;
                if (isNew) newSlotsInBatch++;
                _spawnBatchScratch[built++] = BuildSpawnEntry(s);
            }
            if (built == 0) break;
            uint seq = _peers[p].NextRelSeq++;
            int len = EntityNetProtocol.WriteSpawnBatch(seq, _spawnBatchScratch.AsSpan(0, built), _packetScratch.AsSpan(0, maxPkt), out int wrote);
            if (wrote <= 0 || len <= 0) break;
            for (int i = 0; i < wrote; i++)
            {
                int s = FindActorSlot(_spawnBatchScratch[i].ActorId32); if (s < 0) continue;
                if (_peerKnownState[peerBase + s] == PeerUnknown) _peerKnownList[knownBase + _peers[p].KnownCount++] = s;
                _peerKnownState[peerBase + s] = PeerSpawnPending; _peerRelSeq[peerBase + s] = seq; _peerLastSentAt[peerBase + s] = _simTime; _peerActorHeadingRev[peerBase + s] = _meta[s].HeadingRev;
            }
            ConsumePeerBudget(p, len, ref budget, ref totalBytes); sink(p, _packetScratch.AsSpan(0, len));
        }
        if (deltaCand > 1) SortByDistSq(_candDeltaSlots, _candDeltaDistSq, deltaCand);
        bool relInFlight = HasUnackedReliable(p, peerBase, knownBase);
        for (int dc = 0; dc < deltaCand;)
        {
            int maxPkt = (int)DeterministicMath.Floor(DeterministicMath.Min(budget, EntityNetProtocol.MaxPacketBytes));
            if (maxPkt < EntityNetProtocol.BatchHeaderSize + EntityNetProtocol.AirProxyDeltaSize) break;
            Span<byte> buf = _packetScratch.AsSpan(0, maxPkt);
            EntityNetProtocol.BeginDeltaBatch(relInFlight ? _peers[p].HighestAckedSeq : _peers[p].NextRelSeq++, buf);
            int offset = EntityNetProtocol.BatchHeaderSize; ushort count = 0;
            while (dc < deltaCand && AppendActorDelta(_candDeltaSlots[dc], buf, ref offset)) { _peerLastSentAt[peerBase + _candDeltaSlots[dc++]] = _simTime; count++; }
            if (count == 0) break;
            EntityNetProtocol.FinalizeDeltaBatch(buf, count); ConsumePeerBudget(p, offset, ref budget, ref totalBytes); sink(p, buf.Slice(0, offset));
        }
        return totalBytes;
    }

    /// <summary>Processes a client Channel 3 acknowledgement (<see cref="EntityNetProtocol.TypeEntityAck"/> = 38).</summary>
    public void HandlePeerAck(long peerId, in EntityAckMessage ack)
    {
        int p = FindPeerSlot(peerId);
        if (p < 0 || ack.HighestAppliedSequence <= _peers[p].HighestAckedSeq) return;
        uint ackSeq = ack.HighestAppliedSequence; _peers[p].HighestAckedSeq = ackSeq;
        int evtBase = p * MaxPendingEventsPerPeer, w = 0, peerBase = p * _maxActors, knownBase = p * MaxKnownPerPeer;
        for (int i = 0; i < _peers[p].PendingEventCount; i++)
            if (_peerPendingEvents[evtBase + i].SentSequence == 0u || _peerPendingEvents[evtBase + i].SentSequence > ackSeq)
                _peerPendingEvents[evtBase + w++] = _peerPendingEvents[evtBase + i];
        _peers[p].PendingEventCount = w;
        for (int i = _peers[p].KnownCount - 1; i >= 0; i--)
        {
            int slot = _peerKnownList[knownBase + i]; uint relSeq = _peerRelSeq[peerBase + slot];
            if (relSeq == 0u || relSeq > ackSeq) continue;
            byte st = _peerKnownState[peerBase + slot];
            if (st == PeerSpawnPending) { _peerKnownState[peerBase + slot] = PeerKnown; _peerRelSeq[peerBase + slot] = 0u; }
            else if (st == PeerDespawnPending) { _peerKnownState[peerBase + slot] = PeerUnknown; _peerRelSeq[peerBase + slot] = 0u; _peerKnownList[knownBase + i] = _peerKnownList[knownBase + --_peers[p].KnownCount]; }
        }
    }

    public bool TryHandlePeerAckPacket(long peerId, ReadOnlySpan<byte> packet) { if (!EntityNetProtocol.TryDecodeAck(packet, out EntityAckMessage ack)) return false; HandlePeerAck(peerId, in ack); return true; }

    public void RemovePeer(long peerId)
    {
        int p = FindPeerSlot(peerId); if (p < 0) return;
        int peerBase = p * _maxActors, knownBase = p * MaxKnownPerPeer;
        for (int i = 0; i < _peers[p].KnownCount; i++) { int s = _peerKnownList[knownBase + i]; _peerKnownState[peerBase + s] = PeerUnknown; _peerRelSeq[peerBase + s] = 0u; _peerActorHeadingRev[peerBase + s] = 0; _peerLastSentAt[peerBase + s] = double.NegativeInfinity; }
        _peers[p] = default;
    }

    public long GetPeerBytesSent(long peerId) => FindPeerSlot(peerId) is int p and >= 0 ? _peers[p].BytesSent : 0L;
    public long GetPeerPacketsSent(long peerId) => FindPeerSlot(peerId) is int p and >= 0 ? _peers[p].PacketsSent : 0L;
    public int GetPeerKnownActorCount(long peerId) => FindPeerSlot(peerId) is int p and >= 0 ? _peers[p].KnownCount : 0;

    /// <summary>Computes a deterministic 64-bit state hash across all actors and sim clock. Zero alloc.</summary>
    public ulong ComputeStateHash()
    {
        ulong h = MixHash(MixHash(MixHash(MixHash(14695981039346656037UL, (ulong)_actorCount), (ulong)_aliveActorCount), _tickCount), (ulong)BitConverter.DoubleToInt64Bits(_simTime));
        for (int i = 0; i < _actorCount; i++)
        {
            ref readonly TrafficActorRecord r = ref _actors[i];
            h = MixHash(MixHash(MixHash(h, r.ActorId), ((ulong)r.RouteId << 32) | r.ArchetypeId), ((ulong)(byte)r.Domain << 24) | ((ulong)(byte)r.Faction << 16) | ((ulong)(byte)r.Tier << 8) | (byte)r.Flags);
            h = MixHash(MixHash(MixHash(h, ((ulong)r.AliveMask << 16) | r.DamageSummary), (ulong)BitConverter.DoubleToInt64Bits(r.EastMeters)), (ulong)BitConverter.DoubleToInt64Bits(r.NorthMeters));
            h = MixHash(MixHash(MixHash(h, ((ulong)(uint)r.AltitudeMeters << 32) | (uint)r.SpeedCmS), (ulong)BitConverter.DoubleToInt64Bits(_meta[i].HeadingRad)), (ulong)BitConverter.DoubleToInt64Bits(_meta[i].Health));
        }
        return h;
    }

    private void ResetWorldState(MissionDate missionDate, TrafficDensityPreset density, ulong seed)
    {
        _density = density; _seed = seed; _simTime = 0.0; _tickCount = 0UL; _nextActorId = 1u;
        _actorCount = _aliveActorCount = _promotedCount = _tier1Count = _nearCount = 0;
        _convoyCount = _convoySlotCursor = _globalEventWrite = _globalEventCount = 0; _nextGlobalEventId = 0UL;
        Array.Clear(_activeTier0); Array.Clear(_peers); Array.Clear(_peerKnownState);
        Array.Clear(_peerRelSeq); Array.Clear(_peerActorHeadingRev); Array.Fill(_peerLastSentAt, double.NegativeInfinity);
        _grid.Clear(); ApplyDensityCaps(density);
        _director = new WorldTrafficDirector(seed, missionDate, density, _maxActors, 10u, _roadGraph, _maritimeLanes);
    }

    private void ApplyDensityCaps(TrafficDensityPreset density)
    {
        TrafficPoolBudget b = TrafficPoolBudget.ForPreset(density);
        _tier0Caps[(int)TrafficDomain.Air] = b.AirCap; _tier0Caps[(int)TrafficDomain.Road] = b.RoadCap;
        _tier0Caps[(int)TrafficDomain.Rail] = b.TrainCap; _tier0Caps[(int)TrafficDomain.Sea] = b.SeaCap;
    }

    private void ResolveOperationAirfield(
        OperationDefinition op, OperationAirfieldDef af, AirfieldCatalog? catalog,
        double minE, double maxE, double minN, double maxN, int index, out double eastM, out double northM)
    {
        if (catalog?.FindById(af.AirfieldId) is { } spec) { AirfieldPlacementSpec r = AirfieldCatalog.Resolve(spec, _originEasting, _originNorthing); eastM = r.CenterEast; northM = r.CenterNorth; return; }
        for (int s = 0; s < op.Sectors.Length; s++)
            for (int a = 0; a < op.Sectors[s].AirfieldIds.Length; a++)
                if (string.Equals(op.Sectors[s].AirfieldIds[a], af.AirfieldId, StringComparison.OrdinalIgnoreCase))
                {
                    LatLonToLocalEnu(op.Sectors[s].Lat, op.Sectors[s].Lon, out double se, out double sn);
                    double ang = (index * 1.17 + a * 2.09) % DeterministicMath.TwoPi, rad = DeterministicMath.Min(op.Sectors[s].RadiusKm * 350.0, 12_000.0);
                    eastM = se + DeterministicMath.Sin(ang) * rad; northM = sn + DeterministicMath.Cos(ang) * rad; return;
                }
        if (af.AirSpawnGate is { } gate) { LatLonToLocalEnu(gate.Lat, gate.Lon, out eastM, out northM); return; }
        eastM = minE + (maxE - minE) * ((index + 1.0) / (op.Airfields.Length + 1.0));
        northM = minN + (maxN - minN) * (af.Coalition.Equals("axis", StringComparison.OrdinalIgnoreCase) ? 0.25 : 0.75);
    }

    private void SeedDomainActors(
        ref DeterministicRandom rng, TrafficDomain domain, MissionDate date, List<AnchorPoint> anchors,
        double minE, double maxE, double minN, double maxN, int target)
    {
        double spanE = maxE - minE, spanN = maxN - minN;
        int seeded = 0; uint routeSeq = (uint)domain * 10_000u + 1u;
        while (seeded < target && _actorCount < _maxActors)
        {
            int rem = target - seeded < _maxActors - _actorCount ? target - seeded : _maxActors - _actorCount;
            int group = domain switch { TrafficDomain.Road => 4 + (int)(rng.NextUInt64() % 3UL), TrafficDomain.Sea => 2 + (int)(rng.NextUInt64() % 4UL), _ => 1 };
            if (group > rem) group = rem;
            if (group <= 0) break;

            double sE, sN, eE, eN, len; TrafficFaction fac; uint routeId = routeSeq++; byte mode = RoutePingPong;
            if (domain == TrafficDomain.Road && _roadGraph is { EdgeCount: > 0 } && TryPickRoadGraphEdge(ref rng, minE, maxE, minN, maxN, out int ei))
            {
                RoadEdge edge = _roadGraph.GetEdge(ei);
                _roadGraph.SampleEdge(ei, 0.0, out sE, out sN, out _); _roadGraph.SampleEdge(ei, edge.LengthMeters, out eE, out eN, out _);
                len = DeterministicMath.Max(100.0, edge.LengthMeters); routeId = (uint)ei; mode = RouteRoadGraph; fac = PickNearestAnchorFaction(anchors, sE, sN);
            }
            else if (domain == TrafficDomain.Sea && _maritimeLanes is { LaneCount: > 0 } && TryPickMaritimeLane(ref rng, date, minE, maxE, minN, maxN, out int li))
            {
                len = DeterministicMath.Max(500.0, _maritimeLanes.LaneLengthMeters(li));
                _maritimeLanes.SampleLanePosition(li, 0.0, false, out sE, out sN, out _, out _); _maritimeLanes.SampleLanePosition(li, len, false, out eE, out eN, out _, out _);
                fac = _maritimeLanes.GetLane(li).DefaultFaction; routeId = (uint)li; mode = RouteMaritimeLane;
            }
            else if (domain == TrafficDomain.Sea)
            {
                double bandN = minN + spanN * (0.45 + 0.35 * rng.NextDouble()), lSpan = spanE * (0.25 + 0.45 * rng.NextDouble());
                sE = minE + (spanE - lSpan) * rng.NextDouble(); eE = sE + lSpan;
                sN = bandN + (rng.NextDouble() - 0.5) * spanN * 0.14; eN = bandN + (rng.NextDouble() - 0.5) * spanN * 0.14;
                EnsureNonNorthCorridor(sE, sN, ref eE, ref eN, out len); fac = PickNearestAnchorFaction(anchors, 0.5 * (sE + eE), 0.5 * (sN + eN));
            }
            else
            {
                (double mn, double mx) = domain switch { TrafficDomain.Rail => (25_000.0, 95_000.0), TrafficDomain.Air => (35_000.0, 180_000.0), _ => (8_000.0, 55_000.0) };
                PickCorridor(ref rng, anchors, minE, maxE, minN, maxN, mn, mx, out sE, out sN, out eE, out eN, out len, out fac, domain == TrafficDomain.Air);
            }

            double fwdHdg = NormalizeHeadingRad(DeterministicMath.Atan2(eE - sE, eN - sN)), revHdg = NormalizeHeadingRad(fwdHdg + DeterministicMath.Pi);
            bool rev = (rng.NextUInt64() & 1UL) != 0UL;
            int speed = domain switch { TrafficDomain.Air => 6200 + (int)(rng.NextUInt64() % 3200UL), TrafficDomain.Rail => 1200 + (int)(rng.NextUInt64() % 600UL), TrafficDomain.Sea => 550 + (int)(rng.NextUInt64() % 450UL), _ => 900 + (int)(rng.NextUInt64() % 500UL) };
            double spacing = domain == TrafficDomain.Sea ? 650.0 : 48.0;
            bool twoColSea = domain == TrafficDomain.Sea && group >= 4;
            int rows = twoColSea ? (group + 1) / 2 : group;
            double baseProg = rng.NextDouble() * DeterministicMath.Max(100.0, len - rows * spacing);

            for (int u = 0; u < group; u++)
            {
                int row = twoColSea ? u / 2 : u;
                double latOff = twoColSea ? (((u & 1) == 0 ? -1.0 : 1.0) * 260.0) : 0.0;
                double prog = DeterministicMath.Clamp(baseProg + row * spacing, 0.0, len), frac = len > 1e-3 ? prog / len : 0.0;
                double e = sE + (eE - sE) * frac, n = sN + (eN - sN) * frac, hdg = rev ? revHdg : fwdHdg;
                if (mode == RouteRoadGraph && _roadGraph is not null) { _roadGraph.SampleEdge((int)routeId, prog, out e, out n, out double eh); hdg = NormalizeHeadingRad(rev ? eh + DeterministicMath.Pi : eh); }
                else if (mode == RouteMaritimeLane && _maritimeLanes is not null) { _maritimeLanes.SampleLanePosition((int)routeId, prog, rev, out e, out n, out double lh, out _); hdg = NormalizeHeadingRad(lh); }
                if (twoColSea) { e += DeterministicMath.Cos(hdg) * latOff; n -= DeterministicMath.Sin(hdg) * latOff; }
                byte cars = domain == TrafficDomain.Rail ? (byte)(6 + (int)(rng.NextUInt64() % 7UL)) : (byte)0;
                ushort mask = domain switch { TrafficDomain.Air => 0x0001, TrafficDomain.Sea => 0x00FF, TrafficDomain.Rail => (ushort)((1 << cars) - 1), _ => 0x000F };
                int alt = domain == TrafficDomain.Air ? 800 + (int)(rng.NextUInt64() % 1100UL) : 0;
                TrafficCargoKind cargo = domain switch { TrafficDomain.Air => TrafficCargoKind.None, TrafficDomain.Sea => (u & 3) == 1 ? TrafficCargoKind.Fuel : TrafficCargoKind.Supply, TrafficDomain.Rail => TrafficCargoKind.Supply, _ => (u % 3) switch { 0 => TrafficCargoKind.Supply, 1 => TrafficCargoKind.Fuel, _ => TrafficCargoKind.Ammunition } };
                uint arch = domain == TrafficDomain.Air ? PickArchetypeId(domain, fac, seeded) : (domain == TrafficDomain.Rail ? ((seeded & 3) == 0 ? 4u : 3u) : (u == 0 ? 2u : 1u));
                int slot = AddActorInternal(domain, fac, arch, routeId, sE, sN, eE, eN, len, prog, e, n, alt, speed, fwdHdg, revHdg, mode, rev, mask, cargo, cars, -1);
                _meta[slot].HeadingRad = hdg; seeded++;
            }
        }
    }

    private int AddActorInternal(
        TrafficDomain domain, TrafficFaction faction, uint archetypeId, uint routeId,
        double startE, double startN, double endE, double endN, double lengthM, double progressM,
        double eastM, double northM, int altM, int speedCmS, double fwdHdg, double revHdg,
        byte routeMode, bool reversing, ushort aliveMask, TrafficCargoKind cargo, byte carCount, short taskConvoyIndex)
    {
        int slot = _actorCount++; uint actorId = _nextActorId++;
        var rec = new TrafficActorRecord { ActorId = actorId, RouteId = routeId, ArchetypeId = archetypeId, ProgressMeters = progressM, EastMeters = eastM, NorthMeters = northM, AltitudeMeters = altM, SpeedCmS = speedCmS, DepartureTick = (uint)_tickCount, AliveMask = aliveMask, Domain = domain, Faction = faction, Tier = TrafficTier.Tier2 };
        rec.SetCargoKind(cargo); rec.SetFlag(TrafficActorFlags.ExternalMacro, true);
        _actors[slot] = rec;
        _meta[slot] = new ActorMeta { StartE = startE, StartN = startN, EndE = endE, EndN = endN, LengthM = lengthM > 1.0 ? lengthM : 1.0, FwdHdg = fwdHdg, RevHdg = revHdg, HeadingRad = reversing ? revHdg : fwdHdg, Health = 1.0, LastStepTime = _simTime, LastCombatTime = double.NegativeInfinity, InitialAliveMask = aliveMask, HeadingRev = 1, TaskConvoyIndex = taskConvoyIndex, Mode = routeMode, CarCount = carCount, Reversing = reversing, Arrived = routeMode == RouteOneWayTask && progressM >= lengthM - ConvoyArrivalToleranceMeters };
        _aliveActorCount++; _grid.UpdateCell(slot, eastM, northM);
        _director.RegisterActor(in rec, lengthM, _meta[slot].HeadingRad, externalMacro: true);
        return slot;
    }

    private void KillActorInternal(int slot, uint attackerParam)
    {
        ref TrafficActorRecord rec = ref _actors[slot];
        ref ActorMeta m = ref _meta[slot];
        if (rec.IsPromoted) { for (int i = _promotedCount - 1; i >= 0; i--) if (_promotedSlots[i] == slot) { RemovePromotedAt(i); break; } rec.SetFlag(TrafficActorFlags.Promoted, false); }
        if (m.InTier1List) for (int i = _tier1Count - 1; i >= 0; i--) if (_tier1Slots[i] == slot) { RemoveTier1At(i); break; }
        rec.SetFlag(TrafficActorFlags.Dead, true); rec.SetFlag(TrafficActorFlags.InCombat, false);
        rec.AliveMask = 0; rec.DamageSummary = 255; rec.SpeedCmS = 0; rec.Tier = TrafficTier.Tier2;
        _aliveActorCount--; _grid.Remove(slot); _director.MarkActorDead(rec.ActorId, (uint)_tickCount);
        if (m.TaskConvoyIndex >= 0 && _convoys[m.TaskConvoyIndex].AliveCount > 0) _convoys[m.TaskConvoyIndex].AliveCount--;

        if (rec.Domain == TrafficDomain.Sea) RecordGlobalEvent(slot, rec.ActorId, EntityEventKind.HullBreak, rec.EastMeters, rec.NorthMeters, attackerParam, rec.CargoKind == TrafficCargoKind.Fuel ? (ushort)1 : (ushort)0);
        else if (rec.Domain == TrafficDomain.Rail) RecordGlobalEvent(slot, rec.ActorId, EntityEventKind.Derail, rec.EastMeters, rec.NorthMeters, attackerParam, 0);
        RecordGlobalEvent(slot, rec.ActorId, EntityEventKind.Kill, rec.EastMeters, rec.NorthMeters, attackerParam, (ushort)rec.Domain);
    }

    private void CatchUpActorIfNeeded(int slot) { if (!_actors[slot].IsDead && _meta[slot].LastStepTime < _simTime) AdvanceActorToTime(slot, _simTime); }
    private void CatchUpActorToTime(int slot, double t) { if (!_actors[slot].IsDead && _meta[slot].LastStepTime < t) AdvanceActorToTime(slot, t); }

    private void AdvanceActorToTime(int slot, double targetTime)
    {
        ref ActorMeta m = ref _meta[slot]; double dt = targetTime - m.LastStepTime; if (dt <= 0.0) return;
        m.LastStepTime = targetTime; ref TrafficActorRecord rec = ref _actors[slot]; if (rec.IsDead || rec.SpeedCmS == 0) return;
        double step = rec.SpeedMs * dt, len = m.LengthM; bool oldRev = m.Reversing;
        if (m.Mode == RouteOneWayTask)
        {
            double p = rec.ProgressMeters + step; if (p >= len) { p = len; m.Arrived = true; rec.SpeedCmS = 0; } else if (p >= len - ConvoyArrivalToleranceMeters) m.Arrived = true;
            double frac = len > 1e-3 ? p / len : 1.0; rec.ProgressMeters = p; rec.EastMeters = m.StartE + (m.EndE - m.StartE) * frac; rec.NorthMeters = m.StartN + (m.EndN - m.StartN) * frac; m.HeadingRad = m.FwdHdg;
        }
        else if (m.Mode == RouteRoadGraph && _roadGraph is not null && rec.RouteId < (uint)_roadGraph.EdgeCount)
        {
            if (!_roadGraph.IsEdgePassable((int)rec.RouteId)) return;
            rec.ProgressMeters = AdvancePingPong(rec.ProgressMeters, step, len, ref m.Reversing);
            _roadGraph.SampleEdge((int)rec.RouteId, rec.ProgressMeters, out rec.EastMeters, out rec.NorthMeters, out double eh);
            m.HeadingRad = NormalizeHeadingRad(m.Reversing ? eh + DeterministicMath.Pi : eh);
        }
        else if (m.Mode == RouteMaritimeLane && _maritimeLanes is not null && rec.RouteId < (uint)_maritimeLanes.LaneCount)
        {
            int li = (int)rec.RouteId;
            rec.ProgressMeters = _maritimeLanes.IsLaneLooping(li) ? WrapLoop(rec.ProgressMeters + (m.Reversing ? -step : step), len) : AdvancePingPong(rec.ProgressMeters, step, len, ref m.Reversing);
            _maritimeLanes.SampleLanePosition(li, rec.ProgressMeters, m.Reversing, out rec.EastMeters, out rec.NorthMeters, out double lh, out _); m.HeadingRad = NormalizeHeadingRad(lh);
        }
        else
        {
            double p = AdvancePingPong(rec.ProgressMeters, step, len, ref m.Reversing), frac = len > 1e-3 ? p / len : 0.0;
            rec.ProgressMeters = p; rec.EastMeters = m.StartE + (m.EndE - m.StartE) * frac; rec.NorthMeters = m.StartN + (m.EndN - m.StartN) * frac; m.HeadingRad = m.Reversing ? m.RevHdg : m.FwdHdg;
        }
        if (m.Reversing != oldRev) m.HeadingRev++;
        _grid.UpdateCell(slot, rec.EastMeters, rec.NorthMeters);
        if (rec.Tier != TrafficTier.Tier2) _director.TrySetActorPose(slot, rec.EastMeters, rec.NorthMeters, rec.AltitudeMeters, m.HeadingRad, rec.SpeedCmS);
    }

    private EntitySpawnEntry BuildSpawnEntry(int slot)
    {
        ref readonly TrafficActorRecord r = ref _actors[slot];
        return new EntitySpawnEntry(r.ActorId, unchecked((uint)r.ActorId), r.ArchetypeId, r.RouteId, r.Domain, r.Faction,
            (byte)r.Flags, r.AliveMask, r.DamageSummary, (int)DeterministicMath.Floor(r.EastMeters + 0.5),
            (int)DeterministicMath.Floor(r.NorthMeters + 0.5), r.AltitudeMeters, EncodeHeadingCdeg(_meta[slot].HeadingRad), (short)ClampInt(r.SpeedCmS, short.MinValue, short.MaxValue));
    }

    private bool AppendActorDelta(int slot, Span<byte> buf, ref int offset)
    {
        ref readonly TrafficActorRecord r = ref _actors[slot];
        uint id32 = unchecked((uint)r.ActorId), progDm = (uint)DeterministicMath.Clamp(r.ProgressMeters * 10.0, 0.0, uint.MaxValue);
        int east = (int)DeterministicMath.Floor(r.EastMeters + 0.5), north = (int)DeterministicMath.Floor(r.NorthMeters + 0.5);
        short speed = (short)ClampInt(r.SpeedCmS, short.MinValue, short.MaxValue);
        double hdg = _meta[slot].HeadingRad;
        return r.Domain switch
        {
            TrafficDomain.Air => EntityNetProtocol.TryAppendAirProxyDelta(buf, ref offset, new AirProxyDelta(id32, east, north, (ushort)ClampInt(r.AltitudeMeters, 0, ushort.MaxValue), EncodeHeadingByte(hdg), (byte)DeterministicMath.Clamp(r.SpeedMs * 0.5, 0.0, 255.0), (byte)r.Flags)),
            TrafficDomain.Road => EntityNetProtocol.TryAppendRoadDelta(buf, ref offset, new RoadVehicleDelta(id32, r.RouteId, progDm, speed, 0, (byte)r.Flags, (byte)(r.DamageSummary & 0xFF))),
            TrafficDomain.Rail => EntityNetProtocol.TryAppendTrainDelta(buf, ref offset, new TrainConsistDelta { ActorId32 = id32, EdgeId = r.RouteId, ProgressDm = progDm, SpeedCmS = speed, Flags = (byte)r.Flags, CarCount = _meta[slot].CarCount, DamageMask48 = r.DamageSummary }),
            TrafficDomain.Sea => EntityNetProtocol.TryAppendVesselDelta(buf, ref offset, new VesselDelta(id32, east, north, EncodeCourseCdeg(hdg), speed, (ushort)ClampInt(-r.AltitudeMeters * 10, 0, ushort.MaxValue), r.AliveMask, (byte)r.Flags, 0, (byte)(r.DamageSummary & 0xFF))),
            _ => false,
        };
    }

    private void RecordGlobalEvent(int slot, ulong actorId, EntityEventKind kind, double eastM, double northM, uint param0, ushort param1)
    {
        _globalEvents[_globalEventWrite] = new GlobalEventRecord { EventId = ++_nextGlobalEventId, Slot = slot, ActorId = actorId, Kind = kind, EastM = eastM, NorthM = northM, SimTime = _simTime, Param0 = param0, Param1 = param1 };
        _globalEventWrite = (_globalEventWrite + 1) % MaxGlobalEvents;
        if (_globalEventCount < MaxGlobalEvents) _globalEventCount++;
    }

    private void SweepGlobalEventsForPeer(int p, int peerBase, double peerEastM, double peerNorthM)
    {
        ulong lastSeen = _peers[p].LastGlobalEventId;
        if (lastSeen >= _nextGlobalEventId || _globalEventCount == 0) return;
        const double maxEvtDistSq = EntityInterestScheduler.FarAirRadiusMeters * EntityInterestScheduler.FarAirRadiusMeters;
        int start = (_globalEventWrite - _globalEventCount + MaxGlobalEvents) % MaxGlobalEvents, evtBase = p * MaxPendingEventsPerPeer;
        double minTime = lastSeen == 0UL ? _simTime - RecentEventWindowSeconds : double.NegativeInfinity;
        for (int i = 0; i < _globalEventCount; i++)
        {
            ref readonly GlobalEventRecord g = ref _globalEvents[(start + i) % MaxGlobalEvents];
            if (g.EventId <= lastSeen || g.SimTime < minTime) continue;
            if (_peerKnownState[peerBase + g.Slot] == PeerUnknown && (g.EastM - peerEastM) * (g.EastM - peerEastM) + (g.NorthM - peerNorthM) * (g.NorthM - peerNorthM) > maxEvtDistSq) continue;
            int count = _peers[p].PendingEventCount;
            if (count >= MaxPendingEventsPerPeer) { for (int k = 1; k < MaxPendingEventsPerPeer; k++) _peerPendingEvents[evtBase + k - 1] = _peerPendingEvents[evtBase + k]; count = MaxPendingEventsPerPeer - 1; }
            _peerPendingEvents[evtBase + count] = new PeerPendingEvent { ActorId = g.ActorId, Kind = g.Kind, Param0 = g.Param0, Param1 = g.Param1, LastSentAt = double.NegativeInfinity };
            _peers[p].PendingEventCount = count + 1;
        }
        _peers[p].LastGlobalEventId = _nextGlobalEventId;
    }

    private bool HasUnackedReliable(int p, int peerBase, int knownBase)
    {
        if (_peers[p].PendingEventCount > 0) return true;
        for (int i = 0; i < _peers[p].KnownCount; i++) { byte st = _peerKnownState[peerBase + _peerKnownList[knownBase + i]]; if (st == PeerSpawnPending || st == PeerDespawnPending) return true; }
        return false;
    }

    private bool IsOutsideDespawnRadius(int slot, double pe, double pn)
    {
        double r = (_actors[slot].Domain == TrafficDomain.Air ? EntityInterestScheduler.FarAirRadiusMeters : EntityInterestScheduler.MidRadiusMeters) + DespawnHysteresisMeters;
        double dx = _actors[slot].EastMeters - pe, dy = _actors[slot].NorthMeters - pn;
        return dx * dx + dy * dy > r * r;
    }

    private void ConsumePeerBudget(int p, int bytes, ref double budget, ref int totalBytes) { budget -= bytes; _peers[p].Tokens = DeterministicMath.Max(0.0, _peers[p].Tokens - bytes); _peers[p].BytesSent += bytes; _peers[p].PacketsSent++; totalBytes += bytes; }
    private int FindPeerSlot(long peerId) { for (int p = 0; p < _maxPeers; p++) if (_peers[p].Active && _peers[p].PeerId == peerId) return p; return -1; }
    private int EnsurePeerSlot(long peerId) { int e = FindPeerSlot(peerId); if (e >= 0) return e; for (int p = 0; p < _maxPeers; p++) if (!_peers[p].Active) { _peers[p] = new PeerSlotState { Active = true, PeerId = peerId, Tokens = _burstBytes, NextRelSeq = 1u }; return p; } return -1; }
    private void AppendPacketToActiveList(int _, ReadOnlySpan<byte> packet) => _activeOutPacketList?.Add(packet.ToArray());
    private void RemovePromotedAt(int pos) { _activeTier0[(int)_actors[_promotedSlots[pos]].Domain]--; _promotedSlots[pos] = _promotedSlots[--_promotedCount]; }
    private void AddTier1Slot(int slot) { if (!_meta[slot].InTier1List) { _meta[slot].InTier1List = true; _tier1Slots[_tier1Count++] = slot; } }
    private void RemoveTier1At(int pos) { _meta[_tier1Slots[pos]].InTier1List = false; _tier1Slots[pos] = _tier1Slots[--_tier1Count]; }
    private void AdvanceVisitStamp() { if (++_visitStamp == 0u) { for (int i = 0; i < _actorCount; i++) _meta[i].VisitStamp = 0u; _visitStamp = 1u; } }
    private void AdvancePeerPresentStamp() { if (++_peerPresentStampCounter == 0u) { for (int i = 0; i < _actorCount; i++) _meta[i].PeerPresentStamp = 0u; _peerPresentStampCounter = 1u; } }

    private int FindFarthestEvictablePos(TrafficDomain domain, out double bestDistSq)
    {
        int bestPos = -1; bestDistSq = 0.0;
        for (int i = 0; i < _promotedCount; i++)
        {
            int s = _promotedSlots[i];
            if (_actors[s].IsDead || _actors[s].Domain != domain || _actors[s].IsInCombat) continue;
            if (!double.IsNegativeInfinity(_meta[s].LastCombatTime) && (_simTime - _meta[s].LastCombatTime) < WorldTrafficDirector.MinDemotionCombatFreeSeconds) continue;
            double dSq = _meta[s].VisitStamp == _visitStamp ? _meta[s].NearestPlayerDistSq : double.PositiveInfinity;
            if (dSq > bestDistSq) { bestDistSq = dSq; bestPos = i; }
        }
        return bestPos;
    }

    private bool TryPickRoadGraphEdge(ref DeterministicRandom rng, double minE, double maxE, double minN, double maxN, out int edgeIdx)
    {
        for (int a = 0; a < 16; a++) { int c = (int)(rng.NextUInt64() % (ulong)_roadGraph!.EdgeCount); RoadEdge e = _roadGraph.GetEdge(c); if (e.LengthMeters < 150.0) continue; _roadGraph.SampleEdge(c, e.LengthMeters * 0.5, out double x, out double y, out _); if (x >= minE && x <= maxE && y >= minN && y <= maxN) { edgeIdx = c; return true; } }
        edgeIdx = -1; return false;
    }

    private bool TryPickMaritimeLane(ref DeterministicRandom rng, MissionDate date, double minE, double maxE, double minN, double maxN, out int laneIdx)
    {
        for (int a = 0; a < 16; a++) { int c = (int)(rng.NextUInt64() % (ulong)_maritimeLanes!.LaneCount); if (!_maritimeLanes.IsLaneActive(c, date)) continue; double l = _maritimeLanes.LaneLengthMeters(c); if (l < 500.0) continue; _maritimeLanes.SampleLanePosition(c, l * 0.5, false, out double x, out double y, out _, out _); if (x >= minE && x <= maxE && y >= minN && y <= maxN) { laneIdx = c; return true; } }
        laneIdx = -1; return false;
    }

    private static void PickCorridor(
        ref DeterministicRandom rng, List<AnchorPoint> anchors, double minE, double maxE, double minN, double maxN,
        double minLenM, double maxLenM, out double startE, out double startN, out double endE, out double endN,
        out double lengthM, out TrafficFaction faction, bool preferAirfields = false)
    {
        AnchorPoint a = anchors[(int)(rng.NextUInt64() % (ulong)anchors.Count)];
        if (preferAirfields) for (int t = 0; t < 6 && a.Kind != 0; t++) a = anchors[(int)(rng.NextUInt64() % (ulong)anchors.Count)];
        faction = a.Faction;
        double jr = 4_000.0 + rng.NextDouble() * 16_000.0, ja = rng.NextDouble() * DeterministicMath.TwoPi;
        startE = DeterministicMath.Clamp(a.EastM + DeterministicMath.Sin(ja) * jr, minE, maxE);
        startN = DeterministicMath.Clamp(a.NorthM + DeterministicMath.Cos(ja) * jr, minN, maxN);
        for (int t = 0; t < 8; t++)
        {
            AnchorPoint b = anchors[(int)(rng.NextUInt64() % (ulong)anchors.Count)];
            if (b.Faction != faction) continue;
            double be = DeterministicMath.Clamp(b.EastM + (rng.NextDouble() - 0.5) * 6_000.0, minE, maxE);
            double bn = DeterministicMath.Clamp(b.NorthM + (rng.NextDouble() - 0.5) * 6_000.0, minN, maxN);
            double dist = DeterministicMath.Sqrt((be - startE) * (be - startE) + (bn - startN) * (bn - startN));
            if (dist >= minLenM && dist <= maxLenM) { endE = be; endN = bn; EnsureNonNorthCorridor(startE, startN, ref endE, ref endN, out lengthM); return; }
        }
        double len = minLenM + rng.NextDouble() * (maxLenM - minLenM), dir = 0.12 + rng.NextDouble() * (DeterministicMath.TwoPi - 0.24);
        endE = DeterministicMath.Clamp(startE + DeterministicMath.Sin(dir) * len, minE, maxE);
        endN = DeterministicMath.Clamp(startN + DeterministicMath.Cos(dir) * len, minN, maxN);
        EnsureNonNorthCorridor(startE, startN, ref endE, ref endN, out lengthM);
    }

    private static void EnsureNonNorthCorridor(double sE, double sN, ref double eE, ref double eN, out double len)
    {
        double dE = eE - sE, dN = eN - sN; len = DeterministicMath.Sqrt(dE * dE + dN * dN);
        if (len < 2_000.0) { eE = sE + 8_000.0; eN = sN + 6_000.0; dE = 8_000.0; dN = 6_000.0; len = 10_000.0; }
        double absN = DeterministicMath.Abs(dN);
        if (absN > 0.0 && DeterministicMath.Abs(dE) < absN * 0.05)
        { eE = sE + (dE >= 0.0 ? 1.0 : -1.0) * DeterministicMath.Max(600.0, absN * 0.065); dE = eE - sE; len = DeterministicMath.Sqrt(dE * dE + dN * dN); }
    }

    private static TrafficFaction PickNearestAnchorFaction(List<AnchorPoint> anchors, double e, double n)
    {
        double bestSq = double.PositiveInfinity; TrafficFaction fac = TrafficFaction.Neutral;
        for (int i = 0; i < anchors.Count; i++) { double dx = anchors[i].EastM - e, dy = anchors[i].NorthM - n, d = dx * dx + dy * dy; if (d < bestSq) { bestSq = d; fac = anchors[i].Faction; } }
        return fac;
    }

    private static uint PickArchetypeId(TrafficDomain domain, TrafficFaction faction, int variant) => domain switch
    {
        TrafficDomain.Air => faction switch
        {
            TrafficFaction.Axis => (uint)(200 + (variant & 1)),
            TrafficFaction.Soviet => (variant & 1) == 0 ? 314u : 310u, // Il-4 / Pe-2 (authentic VVS)
            TrafficFaction.Neutral => 400u,
            _ => (uint)(100 + (variant & 1)),
        },
        TrafficDomain.Rail => (variant & 3) == 0 ? 4u : 3u,
        _ => (variant & 3) == 0 ? 2u : 1u,
    };

    private static double AdvancePingPong(double progress, double step, double len, ref bool reversing)
    {
        if (len <= 0.0) return 0.0;
        double p = progress + (reversing ? -step : step);
        if (p >= len) { double o = p - len; int b = 1 + (int)DeterministicMath.Floor(o / len); double r = o - (b - 1) * len; if ((b & 1) == 1) { p = len - r; reversing = !reversing; } else p = r; }
        else if (p <= 0.0) { double u = -p; int b = 1 + (int)DeterministicMath.Floor(u / len); double r = u - (b - 1) * len; if ((b & 1) == 1) { p = r; reversing = !reversing; } else p = len - r; }
        return DeterministicMath.Clamp(p, 0.0, len);
    }

    private static double WrapLoop(double p, double len) => len > 0.0 ? p - len * DeterministicMath.Floor(p / len) : 0.0;
    private static double Tier0RadiusFor(TrafficDomain d) => d == TrafficDomain.Air ? WorldTrafficDirector.Tier0AirRadiusMeters : WorldTrafficDirector.Tier0GroundSeaRadiusMeters;
    private static double NormalizeHeadingRad(double r) { double n = r - DeterministicMath.TwoPi * DeterministicMath.Floor(r / DeterministicMath.TwoPi); return n < 0.0 ? n + DeterministicMath.TwoPi : (n >= DeterministicMath.TwoPi ? 0.0 : n); }
    private static double WrapSignedRadians(double r) { double w = r - DeterministicMath.TwoPi * DeterministicMath.Floor((r + DeterministicMath.Pi) / DeterministicMath.TwoPi); return w <= -DeterministicMath.Pi ? w + DeterministicMath.TwoPi : w; }
    private static int ClampInt(int v, int min, int max) => v < min ? min : (v > max ? max : v);
    private static ulong HashString64(string text) { ulong h = 14695981039346656037UL; for (int i = 0; i < text.Length; i++) h = (h ^ text[i]) * 1099511628211UL; return h; }
    private static ulong MixHash(ulong h, ulong value) => (h ^ value) * 1099511628211UL;

    private static ushort ScaleAliveMask(ushort mask, double health01)
    {
        if (health01 <= 1e-6 || mask == 0) return 0;
        if (health01 >= 1.0 - 1e-6) return mask;
        int total = 0; for (int b = 0; b < 16; b++) if (((mask >> b) & 1) != 0) total++;
        int keep = (int)DeterministicMath.Floor(total * health01 + 0.999999); if (keep < 1) keep = 1;
        ushort res = 0; for (int b = 0; b < 16 && keep > 0; b++) if (((mask >> b) & 1) != 0) { res |= (ushort)(1 << b); keep--; }
        return res;
    }

    private static void SortByDistSq(int[] slots, double[] distSq, int count)
    {
        for (int g = 0; g < ShellGaps.Length; g++)
        {
            int gap = ShellGaps[g]; if (gap >= count) continue;
            for (int i = gap; i < count; i++) { int s = slots[i], j = i; double d = distSq[i]; while (j >= gap && distSq[j - gap] > d) { slots[j] = slots[j - gap]; distSq[j] = distSq[j - gap]; j -= gap; } slots[j] = s; distSq[j] = d; }
        }
    }
}
