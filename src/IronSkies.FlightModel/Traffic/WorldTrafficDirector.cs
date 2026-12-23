using System;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Traffic;

/// <summary>
/// Engine-free deterministic three-tier continental AI traffic director (ADR-0036 / Spec 0068).
/// Manages preallocated pools across <c>Off/Low/Medium/High</c>, promotes/demotes actors with
/// <c>+3 km</c> hysteresis and <c>&gt;= 30 s</c> combat-free hold, preserves surviving damage masks,
/// enforces permanent death, and allocates <c>0 B/tick</c>.
/// </summary>
public sealed class WorldTrafficDirector
{
    public const double Tier1OuterRadiusMeters = 45_000.0;
    public const double Tier0GroundSeaRadiusMeters = 15_000.0;
    public const double Tier0AirRadiusMeters = 25_000.0;
    public const double HysteresisMeters = 3_000.0;
    public const double MinDemotionCombatFreeSeconds = 30.0;
    public const double Tier2StepSeconds = 10.0;
    public const double Tier1StepSeconds = 0.5;

    private readonly ulong _sessionSeed;
    private readonly MissionDate _missionDate;
    private readonly TrafficDensityPreset _density;
    private readonly TrafficPoolBudget _budget;
    private readonly uint _tickRateHz;
    private readonly uint _combatFreeDemotionTicks;
    private readonly RoadNetworkGraph? _roadGraph;
    private readonly MaritimeLaneCatalog? _maritimeLanes;

    private readonly TrafficActorRecord[] _actors;
    private readonly double[] _routeLengths;
    private readonly double[] _actorHeadingRad;
    private readonly bool[] _actorReverse;
    private readonly double[] _nearestPlayerDist;
    private readonly ulong[] _idTableKeys;
    private readonly int[] _idTableIndices;
    private readonly int _idHashMask;
    private int _zeroIdIndex = -1;
    private int _actorCount;

    private int _activeAir;
    private int _activeRoad;
    private int _activeParkedRoad;
    private int _activeRail;
    private int _activeSea;

    private double _tier1Accum;
    private double _tier2Accum;

    public WorldTrafficDirector(
        ulong sessionSeed,
        MissionDate missionDate,
        TrafficDensityPreset density,
        int maxActors = 2048,
        uint tickRateHz = 240,
        RoadNetworkGraph? roadGraph = null,
        MaritimeLaneCatalog? maritimeLanes = null)
    {
        if (maxActors < 1)
        {
            throw new ArgumentOutOfRangeException(nameof(maxActors));
        }

        if (tickRateHz == 0)
        {
            throw new ArgumentOutOfRangeException(nameof(tickRateHz));
        }

        _sessionSeed = sessionSeed;
        _missionDate = missionDate;
        _density = density;
        _budget = TrafficPoolBudget.ForPreset(density);
        _tickRateHz = tickRateHz;
        _combatFreeDemotionTicks = (uint)(MinDemotionCombatFreeSeconds * tickRateHz);
        _roadGraph = roadGraph;
        _maritimeLanes = maritimeLanes;

        _actors = new TrafficActorRecord[maxActors];
        _routeLengths = new double[maxActors];
        _actorHeadingRad = new double[maxActors];
        _actorReverse = new bool[maxActors];
        _nearestPlayerDist = new double[maxActors];

        int tableSize = 1;
        int minTableSize = maxActors <= (int.MaxValue / 2) ? maxActors * 2 : maxActors;
        while (tableSize < minTableSize && tableSize < (1 << 30))
        {
            tableSize <<= 1;
        }

        _idTableKeys = new ulong[tableSize];
        _idTableIndices = new int[tableSize];
        _idHashMask = tableSize - 1;
    }

    public ulong SessionSeed => _sessionSeed;
    public MissionDate MissionDate => _missionDate;
    public TrafficDensityPreset Density => _density;
    public TrafficPoolBudget Budget => _budget;
    public int ActorCount => _actorCount;
    public int MaxActors => _actors.Length;
    public int ActiveTier0Air => _activeAir;
    public int ActiveTier0Road => _activeRoad;
    public int ActiveTier0ParkedRoad => _activeParkedRoad;
    public int ActiveTier0MovingRoad => _activeRoad - _activeParkedRoad;
    public int ActiveTier0Rail => _activeRail;
    public int ActiveTier0Sea => _activeSea;

    private int ParkedRoadCap => (_budget.RoadCap * 2) / 5;

    private static bool IsParkedRoadActor(in TrafficActorRecord record) =>
        record.Domain == TrafficDomain.Road && record.RouteId == uint.MaxValue;

    public int RegisterActor(
        in TrafficActorRecord record,
        double routeLengthMeters = 100_000.0,
        double headingRad = 0.0,
        bool externalMacro = false)
    {
        if (_actorCount >= _actors.Length)
        {
            throw new InvalidOperationException("Traffic director actor pool exhausted.");
        }

        int index = _actorCount++;
        TrafficActorRecord normalized = record;
        normalized.Tier = TrafficTier.Tier2;
        normalized.SetFlag(TrafficActorFlags.Promoted, false);
        if (externalMacro)
        {
            normalized.SetFlag(TrafficActorFlags.ExternalMacro, true);
        }

        _actors[index] = normalized;
        _routeLengths[index] = routeLengthMeters > 0.0 ? routeLengthMeters : 100_000.0;
        _actorHeadingRad[index] = headingRad;
        _actorReverse[index] = false;
        _nearestPlayerDist[index] = double.PositiveInfinity;
        IndexActorId(normalized.ActorId, index);
        return index;
    }

    public ref readonly TrafficActorRecord GetActor(int index) => ref _actors[index];
    public double GetActorHeadingRad(int index) => _actorHeadingRad[index];
    public bool IsActorReversing(int index) => _actorReverse[index];
    public void SetActorReverse(int index, bool reverse) => _actorReverse[index] = reverse;

    public bool TryGetActorHeadingRad(int actorIndex, out double headingRad)
    {
        if ((uint)actorIndex >= (uint)_actorCount)
        {
            headingRad = 0.0;
            return false;
        }

        headingRad = _actorHeadingRad[actorIndex];
        return true;
    }

    public bool TryGetActorReverse(int actorIndex, out bool reverse)
    {
        if ((uint)actorIndex >= (uint)_actorCount)
        {
            reverse = false;
            return false;
        }

        reverse = _actorReverse[actorIndex];
        return true;
    }

    public int GetActorIndexById(ulong actorId) => FindActorIndex(actorId);

    public int FindActorIndex(ulong actorId)
    {
        if (actorId == 0UL)
        {
            return _zeroIdIndex;
        }

        int slot = HashActorId(actorId) & _idHashMask;
        for (int probe = 0; probe <= _idHashMask; probe++)
        {
            ulong key = _idTableKeys[slot];
            if (key == 0UL)
            {
                return -1;
            }

            if (key == actorId)
            {
                return _idTableIndices[slot];
            }

            slot = (slot + 1) & _idHashMask;
        }

        return -1;
    }

    /// <summary>Toggles external macro ownership for a live actor so <see cref="Tick"/> skips straight-line drift.</summary>
    public bool TrySetExternalMacro(int actorIndex, bool enabled)
    {
        if ((uint)actorIndex >= (uint)_actorCount || _actors[actorIndex].IsDead)
        {
            return false;
        }

        _actors[actorIndex].SetFlag(TrafficActorFlags.ExternalMacro, enabled);
        return true;
    }

    /// <summary>Updates a live actor's pose and speed without allocating.</summary>
    public bool TrySetActorPose(
        int actorIndex,
        double eastM,
        double northM,
        int altitudeM,
        double headingRad,
        int speedCmS)
    {
        if ((uint)actorIndex >= (uint)_actorCount
            || _actors[actorIndex].IsDead
            || !double.IsFinite(eastM)
            || !double.IsFinite(northM)
            || !double.IsFinite(headingRad))
        {
            return false;
        }

        _actors[actorIndex].EastMeters = eastM;
        _actors[actorIndex].NorthMeters = northM;
        _actors[actorIndex].AltitudeMeters = altitudeM;
        _actors[actorIndex].SpeedCmS = speedCmS;
        _actorHeadingRad[actorIndex] = headingRad;
        return true;
    }

    /// <summary>
    /// Updates a live actor's route cursor, travel direction, pose, and speed for multi-edge
    /// macro progression or lossless Tier-0 demotion write-back. Zero allocations.
    /// </summary>
    public bool TrySetActorRouteState(
        int actorIndex,
        uint routeId,
        double progressM,
        bool reverse,
        double eastM,
        double northM,
        int altitudeM,
        double headingRad,
        int speedCmS)
    {
        if ((uint)actorIndex >= (uint)_actorCount
            || _actors[actorIndex].IsDead
            || !double.IsFinite(progressM)
            || !double.IsFinite(eastM)
            || !double.IsFinite(northM)
            || !double.IsFinite(headingRad))
        {
            return false;
        }

        _actors[actorIndex].RouteId = routeId;
        _actors[actorIndex].ProgressMeters = progressM;
        _actors[actorIndex].EastMeters = eastM;
        _actors[actorIndex].NorthMeters = northM;
        _actors[actorIndex].AltitudeMeters = altitudeM;
        _actors[actorIndex].SpeedCmS = speedCmS;
        _actorReverse[actorIndex] = reverse;
        _actorHeadingRad[actorIndex] = headingRad;
        return true;
    }

    /// <summary>
    /// Reassigns a live, non-promoted, non-combat actor onto a fresh route/pose without growing the
    /// director pool (used by rolling local-bubble top-up and 150 km zone rescope). Zero allocations.
    /// </summary>
    public bool TryReassignActor(
        int actorIndex,
        uint routeId,
        double routeLengthMeters,
        double progressM,
        bool reverse,
        double eastM,
        double northM,
        int altitudeM,
        double headingRad,
        int speedCmS,
        TrafficFaction faction)
    {
        if ((uint)actorIndex >= (uint)_actorCount
            || _actors[actorIndex].IsDead
            || _actors[actorIndex].IsPromoted
            || _actors[actorIndex].IsInCombat
            || !double.IsFinite(progressM)
            || !double.IsFinite(eastM)
            || !double.IsFinite(northM)
            || !double.IsFinite(headingRad))
        {
            return false;
        }

        _actors[actorIndex].RouteId = routeId;
        _actors[actorIndex].ProgressMeters = progressM;
        _actors[actorIndex].EastMeters = eastM;
        _actors[actorIndex].NorthMeters = northM;
        _actors[actorIndex].AltitudeMeters = altitudeM;
        _actors[actorIndex].SpeedCmS = speedCmS;
        _actors[actorIndex].Faction = faction;
        _actors[actorIndex].Tier = TrafficTier.Tier2;
        _routeLengths[actorIndex] = routeLengthMeters > 0.0 ? routeLengthMeters : 100_000.0;
        _actorReverse[actorIndex] = reverse;
        _actorHeadingRad[actorIndex] = headingRad;
        _nearestPlayerDist[actorIndex] = double.PositiveInfinity;
        return true;
    }

    /// <summary>Forces immediate demotion of a promoted actor before zone rescope. Zero allocations.</summary>
    public bool ForceDemoteActor(int actorIndex)
    {
        if ((uint)actorIndex >= (uint)_actorCount || _actors[actorIndex].IsDead || !_actors[actorIndex].IsPromoted)
        {
            return false;
        }

        DecrementActivePool(in _actors[actorIndex]);
        _actors[actorIndex].SetFlag(TrafficActorFlags.Promoted, false);
        _actors[actorIndex].Tier = TrafficTier.Tier2;
        return true;
    }

    /// <summary>Persists surviving masks/damage on a live actor by index and stamps combat tick if in combat.</summary>
    public bool TrySyncActorDamage(
        int actorIndex,
        ushort aliveMask,
        ushort damageSummary,
        bool inCombat,
        uint simTick)
    {
        if ((uint)actorIndex >= (uint)_actorCount || _actors[actorIndex].IsDead)
        {
            return false;
        }

        _actors[actorIndex].AliveMask = aliveMask;
        _actors[actorIndex].DamageSummary = damageSummary;
        _actors[actorIndex].SetFlag(TrafficActorFlags.InCombat, inCombat);
        if (inCombat)
        {
            _actors[actorIndex].LastCombatTick = simTick;
        }

        return true;
    }

    /// <summary>Updates surviving masks/damage on a live actor and stamps combat tick if damaged.</summary>
    public bool WriteBackActorState(
        ulong actorId,
        ushort aliveMask,
        ushort damageSummary,
        uint simTick,
        bool inCombat) =>
        TrySyncActorDamage(FindActorIndex(actorId), aliveMask, damageSummary, inCombat, simTick);

    /// <summary>Marks an actor permanently dead for the session and releases its Tier-0 slot.</summary>
    public bool MarkActorDead(ulong actorId, uint simTick)
    {
        int idx = FindActorIndex(actorId);
        if (idx < 0)
        {
            return false;
        }

        if (_actors[idx].IsPromoted)
        {
            DecrementActivePool(in _actors[idx]);
            _actors[idx].SetFlag(TrafficActorFlags.Promoted, false);
        }

        _actors[idx].AliveMask = 0;
        _actors[idx].Tier = TrafficTier.Tier2;
        _actors[idx].LastCombatTick = simTick;
        _actors[idx].SetFlag(TrafficActorFlags.Dead, true);
        _actors[idx].SetFlag(TrafficActorFlags.InCombat, false);
        return true;
    }

    /// <summary>
    /// Evaluates player distances and promotes/demotes Tier-0 actors immediately without advancing
    /// motion (used during initial spawn handoff so nearby traffic is ready on frame 1). Zero alloc.
    /// </summary>
    public void EvaluateTiersNow(uint simTick, ReadOnlySpan<TrafficPlayerFocus> players)
    {
        for (int i = 0; i < _actorCount; i++)
        {
            if (_actors[i].IsDead)
            {
                _nearestPlayerDist[i] = double.PositiveInfinity;
                continue;
            }

            _nearestPlayerDist[i] = ComputeNearestPlayerDistance(_actors[i].EastMeters, _actors[i].NorthMeters, players);
        }

        EvaluatePromotionAndDemotion(simTick);
    }

    /// <summary>
    /// Advances tier evaluation, promotion/demotion with +3 km hysteresis and >= 30 s combat-free
    /// hold, deterministic eviction, and analytic/proxy motion. Zero heap allocations per tick.
    /// </summary>
    public void Tick(uint simTick, double dtSeconds, ReadOnlySpan<TrafficPlayerFocus> players)
    {
        if (dtSeconds <= 0.0 || !double.IsFinite(dtSeconds))
        {
            return;
        }

        _tier1Accum += dtSeconds;
        _tier2Accum += dtSeconds;
        bool stepTier1 = _tier1Accum >= Tier1StepSeconds;
        bool stepTier2 = _tier2Accum >= Tier2StepSeconds;
        double tier1Dt = stepTier1 ? _tier1Accum : 0.0;
        double tier2Dt = stepTier2 ? _tier2Accum : 0.0;
        if (stepTier1) _tier1Accum = 0.0;
        if (stepTier2) _tier2Accum = 0.0;

        // 1. Compute nearest player distance and advance Tier 2 / Tier 1 positions.
        for (int i = 0; i < _actorCount; i++)
        {
            if (_actors[i].IsDead)
            {
                _nearestPlayerDist[i] = double.PositiveInfinity;
                continue;
            }

            _nearestPlayerDist[i] = ComputeNearestPlayerDistance(_actors[i].EastMeters, _actors[i].NorthMeters, players);

            if (_actors[i].IsExternalMacro)
            {
                continue;
            }

            if (_actors[i].Tier == TrafficTier.Tier2 && stepTier2)
            {
                AdvanceAlongHeading(i, tier2Dt);
            }
            else if (_actors[i].Tier == TrafficTier.Tier1 && stepTier1)
            {
                AdvanceAlongHeading(i, tier1Dt);
            }
            else if (_actors[i].Tier == TrafficTier.Tier0)
            {
                AdvanceAlongHeading(i, dtSeconds);
            }
        }

        EvaluatePromotionAndDemotion(simTick);
    }

    private static double ComputeNearestPlayerDistance(double ax, double ay, ReadOnlySpan<TrafficPlayerFocus> players)
    {
        double nearest = double.PositiveInfinity;
        for (int p = 0; p < players.Length; p++)
        {
            double dx = ax - players[p].EastMeters;
            double dy = ay - players[p].NorthMeters;
            double dist = DeterministicMath.Sqrt(dx * dx + dy * dy);
            if (dist < nearest)
            {
                nearest = dist;
            }
        }

        return nearest;
    }

    private void EvaluatePromotionAndDemotion(uint simTick)
    {
        // 2. Demote actors that left bubble+hysteresis and stayed combat-free >= 30 s.
        for (int i = 0; i < _actorCount; i++)
        {
            if (_actors[i].IsDead || !_actors[i].IsPromoted)
            {
                continue;
            }

            double dist = _nearestPlayerDist[i];
            double demoteRadius = Tier0RadiusFor(_actors[i].Domain) + HysteresisMeters;
            bool outsideBubble = dist > demoteRadius;
            bool combatFreeLongEnough = _actors[i].LastCombatTick == 0
                || simTick - _actors[i].LastCombatTick >= _combatFreeDemotionTicks;

            if (outsideBubble && combatFreeLongEnough && !_actors[i].IsInCombat)
            {
                DecrementActivePool(in _actors[i]);
                _actors[i].SetFlag(TrafficActorFlags.Promoted, false);
                _actors[i].Tier = dist <= Tier1OuterRadiusMeters ? TrafficTier.Tier1 : TrafficTier.Tier2;
            }
        }

        // 3. Assign Tier 1 / Tier 2 for non-promoted live actors and promote Tier 0 candidates.
        int parkedRoadCap = ParkedRoadCap;
        for (int i = 0; i < _actorCount; i++)
        {
            if (_actors[i].IsDead || _actors[i].IsPromoted)
            {
                continue;
            }

            double dist = _nearestPlayerDist[i];
            TrafficDomain domain = _actors[i].Domain;
            double promoteRadius = Tier0RadiusFor(domain);
            int domainCap = PoolCapacityFor(domain);
            if (dist <= promoteRadius && domainCap > 0)
            {
                bool parkedRoad = IsParkedRoadActor(in _actors[i]);
                if (parkedRoad)
                {
                    if (parkedRoadCap <= 0)
                    {
                        _actors[i].Tier = dist <= Tier1OuterRadiusMeters ? TrafficTier.Tier1 : TrafficTier.Tier2;
                        continue;
                    }

                    if (_activeParkedRoad >= parkedRoadCap)
                    {
                        int parkedVictim = FindEvictionVictim(TrafficDomain.Road, dist, simTick, parkedRoadOnly: true);
                        if (parkedVictim >= 0)
                        {
                            DecrementActivePool(in _actors[parkedVictim]);
                            _actors[parkedVictim].SetFlag(TrafficActorFlags.Promoted, false);
                            _actors[parkedVictim].Tier = _nearestPlayerDist[parkedVictim] <= Tier1OuterRadiusMeters
                                ? TrafficTier.Tier1
                                : TrafficTier.Tier2;
                        }
                    }

                    if (_activeParkedRoad >= parkedRoadCap)
                    {
                        _actors[i].Tier = dist <= Tier1OuterRadiusMeters ? TrafficTier.Tier1 : TrafficTier.Tier2;
                        continue;
                    }
                }

                if (ActiveCountFor(domain) >= domainCap)
                {
                    int victim = FindEvictionVictim(domain, dist, simTick, parkedRoadOnly: false);
                    if (victim >= 0)
                    {
                        DecrementActivePool(in _actors[victim]);
                        _actors[victim].SetFlag(TrafficActorFlags.Promoted, false);
                        _actors[victim].Tier = _nearestPlayerDist[victim] <= Tier1OuterRadiusMeters
                            ? TrafficTier.Tier1
                            : TrafficTier.Tier2;
                    }
                }

                if (ActiveCountFor(domain) < domainCap && (!parkedRoad || _activeParkedRoad < parkedRoadCap))
                {
                    IncrementActivePool(in _actors[i]);
                    _actors[i].SetFlag(TrafficActorFlags.Promoted, true);
                    _actors[i].Tier = TrafficTier.Tier0;
                    continue;
                }
            }

            _actors[i].Tier = dist <= Tier1OuterRadiusMeters ? TrafficTier.Tier1 : TrafficTier.Tier2;
        }
    }

    /// <summary>
    /// Early-warning radar / recon query spanning Tier 2, Tier 1, and Tier 0 actors alike.
    /// Zero heap allocations.
    /// </summary>
    public int QueryActorsWithinRadius(
        double eastMeters,
        double northMeters,
        double radiusMeters,
        Span<int> indicesOut)
    {
        double rSq = radiusMeters * radiusMeters;
        int written = 0;
        for (int i = 0; i < _actorCount && written < indicesOut.Length; i++)
        {
            if (_actors[i].IsDead)
            {
                continue;
            }

            double dx = _actors[i].EastMeters - eastMeters;
            double dy = _actors[i].NorthMeters - northMeters;
            if (dx * dx + dy * dy <= rSq)
            {
                indicesOut[written++] = i;
            }
        }

        return written;
    }

    private void AdvanceAlongHeading(int index, double dt)
    {
        TrafficActorRecord a = _actors[index];
        if (a.IsExternalMacro || a.SpeedCmS == 0)
        {
            return;
        }

        if (a.Domain == TrafficDomain.Road
            && _roadGraph is not null
            && a.RouteId < (uint)_roadGraph.EdgeCount)
        {
            if (!_roadGraph.IsEdgePassable((int)a.RouteId))
            {
                // Halt cleanly in front of collapsed bridges.
                return;
            }

            a.ProgressMeters = DeterministicMath.Clamp(
                a.ProgressMeters + a.SpeedMs * dt,
                0.0,
                _roadGraph.GetEdge((int)a.RouteId).LengthMeters);
            _roadGraph.SampleEdge((int)a.RouteId, a.ProgressMeters, out a.EastMeters, out a.NorthMeters, out _actorHeadingRad[index]);
            _actors[index] = a;
            return;
        }

        if (a.Domain == TrafficDomain.Sea
            && _maritimeLanes is not null
            && a.RouteId < (uint)_maritimeLanes.LaneCount)
        {
            if (a.SpeedCmS == 0)
            {
                // Docked/moored berth stays fixed in place.
                return;
            }

            int laneIdx = (int)a.RouteId;
            double laneLen = _maritimeLanes.LaneLengthMeters(laneIdx);
            if (laneLen <= 0.0)
            {
                return;
            }

            bool rev = _actorReverse[index];
            double step = a.SpeedMs * dt;
            double p = a.ProgressMeters + (rev ? -step : step);

            if (_maritimeLanes.IsLaneLooping(laneIdx))
            {
                p -= laneLen * DeterministicMath.Floor(p / laneLen);
            }
            else if (p >= laneLen)
            {
                double overflow = p - laneLen;
                int bounces = 1 + (int)DeterministicMath.Floor(overflow / laneLen);
                double rem = overflow - (bounces - 1) * laneLen;
                if ((bounces & 1) == 1)
                {
                    p = laneLen - rem;
                    rev = !rev;
                }
                else
                {
                    p = rem;
                }
            }
            else if (p <= 0.0)
            {
                double underflow = -p;
                int bounces = 1 + (int)DeterministicMath.Floor(underflow / laneLen);
                double rem = underflow - (bounces - 1) * laneLen;
                if ((bounces & 1) == 1)
                {
                    p = rem;
                    rev = !rev;
                }
                else
                {
                    p = laneLen - rem;
                }
            }

            a.ProgressMeters = p;
            _actorReverse[index] = rev;
            _maritimeLanes.SampleLanePosition(
                laneIdx,
                p,
                rev,
                out a.EastMeters,
                out a.NorthMeters,
                out _actorHeadingRad[index],
                out _);
            _actors[index] = a;
            return;
        }

        double delta = a.SpeedMs * dt;
        double heading = _actorHeadingRad[index];
        a.ProgressMeters += delta;
        double routeLen = _routeLengths[index];
        if (a.ProgressMeters > routeLen && routeLen > 0.0)
        {
            a.ProgressMeters -= routeLen;
        }

        a.EastMeters += DeterministicMath.Sin(heading) * delta;
        a.NorthMeters += DeterministicMath.Cos(heading) * delta;
        _actors[index] = a;
    }

    private int FindEvictionVictim(TrafficDomain domain, double challengerDistance, uint simTick, bool parkedRoadOnly = false)
    {
        int bestVictim = -1;
        double bestDist = challengerDistance;
        uint oldestCombatTick = uint.MaxValue;

        for (int i = 0; i < _actorCount; i++)
        {
            TrafficActorRecord candidate = _actors[i];
            if (candidate.IsDead || !candidate.IsPromoted || candidate.Domain != domain || candidate.IsInCombat)
            {
                continue;
            }

            if (parkedRoadOnly && !IsParkedRoadActor(in candidate))
            {
                continue;
            }

            if (candidate.LastCombatTick != 0 && simTick - candidate.LastCombatTick < _combatFreeDemotionTicks)
            {
                continue;
            }

            double d = _nearestPlayerDist[i];
            if (d > bestDist || (DeterministicMath.Abs(d - bestDist) <= 1e-3 && candidate.LastCombatTick < oldestCombatTick))
            {
                bestDist = d;
                oldestCombatTick = candidate.LastCombatTick;
                bestVictim = i;
            }
        }

        return bestVictim;
    }

    private static double Tier0RadiusFor(TrafficDomain domain) =>
        domain == TrafficDomain.Air ? Tier0AirRadiusMeters : Tier0GroundSeaRadiusMeters;

    private int PoolCapacityFor(TrafficDomain domain) => domain switch
    {
        TrafficDomain.Air => _budget.AirCap,
        TrafficDomain.Road => _budget.RoadCap,
        TrafficDomain.Rail => _budget.TrainCap,
        TrafficDomain.Sea => _budget.SeaCap,
        _ => 0,
    };

    private int ActiveCountFor(TrafficDomain domain) => domain switch
    {
        TrafficDomain.Air => _activeAir,
        TrafficDomain.Road => _activeRoad,
        TrafficDomain.Rail => _activeRail,
        TrafficDomain.Sea => _activeSea,
        _ => 0,
    };

    private void IncrementActivePool(in TrafficActorRecord record)
    {
        switch (record.Domain)
        {
            case TrafficDomain.Air: _activeAir++; break;
            case TrafficDomain.Road:
                _activeRoad++;
                if (IsParkedRoadActor(in record)) _activeParkedRoad++;
                break;
            case TrafficDomain.Rail: _activeRail++; break;
            case TrafficDomain.Sea: _activeSea++; break;
        }
    }

    private void IndexActorId(ulong actorId, int index)
    {
        if (actorId == 0UL)
        {
            if (_zeroIdIndex < 0)
            {
                _zeroIdIndex = index;
            }

            return;
        }

        int slot = HashActorId(actorId) & _idHashMask;
        for (int probe = 0; probe <= _idHashMask; probe++)
        {
            ulong existing = _idTableKeys[slot];
            if (existing == 0UL)
            {
                _idTableKeys[slot] = actorId;
                _idTableIndices[slot] = index;
                return;
            }

            if (existing == actorId)
            {
                // Preserve first-registered semantics matching legacy linear scan.
                return;
            }

            slot = (slot + 1) & _idHashMask;
        }
    }

    private static int HashActorId(ulong actorId)
    {
        ulong h = (actorId ^ (actorId >> 33)) * 0xff51afd7ed558ccdUL;
        h = (h ^ (h >> 33)) * 0xc4ceb9fe1a85ec53UL;
        return (int)(h ^ (h >> 33));
    }

    private void DecrementActivePool(in TrafficActorRecord record)
    {
        switch (record.Domain)
        {
            case TrafficDomain.Air: if (_activeAir > 0) _activeAir--; break;
            case TrafficDomain.Road:
                if (_activeRoad > 0) _activeRoad--;
                if (IsParkedRoadActor(in record) && _activeParkedRoad > 0) _activeParkedRoad--;
                break;
            case TrafficDomain.Rail: if (_activeRail > 0) _activeRail--; break;
            case TrafficDomain.Sea: if (_activeSea > 0) _activeSea--; break;
        }
    }
}
