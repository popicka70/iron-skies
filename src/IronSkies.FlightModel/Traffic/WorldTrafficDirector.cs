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
    private int _actorCount;

    private int _activeAir;
    private int _activeRoad;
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
    }

    public ulong SessionSeed => _sessionSeed;
    public MissionDate MissionDate => _missionDate;
    public TrafficDensityPreset Density => _density;
    public TrafficPoolBudget Budget => _budget;
    public int ActorCount => _actorCount;
    public int MaxActors => _actors.Length;
    public int ActiveTier0Air => _activeAir;
    public int ActiveTier0Road => _activeRoad;
    public int ActiveTier0Rail => _activeRail;
    public int ActiveTier0Sea => _activeSea;

    public int RegisterActor(in TrafficActorRecord record, double routeLengthMeters = 100_000.0, double headingRad = 0.0)
    {
        if (_actorCount >= _actors.Length)
        {
            throw new InvalidOperationException("Traffic director actor pool exhausted.");
        }

        int index = _actorCount++;
        TrafficActorRecord normalized = record;
        normalized.Tier = TrafficTier.Tier2;
        normalized.SetFlag(TrafficActorFlags.Promoted, false);
        _actors[index] = normalized;
        _routeLengths[index] = routeLengthMeters > 0.0 ? routeLengthMeters : 100_000.0;
        _actorHeadingRad[index] = headingRad;
        _actorReverse[index] = false;
        _nearestPlayerDist[index] = double.PositiveInfinity;
        return index;
    }

    public ref readonly TrafficActorRecord GetActor(int index) => ref _actors[index];
    public double GetActorHeadingRad(int index) => _actorHeadingRad[index];
    public bool IsActorReversing(int index) => _actorReverse[index];
    public void SetActorReverse(int index, bool reverse) => _actorReverse[index] = reverse;

    public int FindActorIndex(ulong actorId)
    {
        for (int i = 0; i < _actorCount; i++)
        {
            if (_actors[i].ActorId == actorId)
            {
                return i;
            }
        }

        return -1;
    }

    /// <summary>Updates surviving masks/damage on a live actor and stamps combat tick if damaged.</summary>
    public bool WriteBackActorState(
        ulong actorId,
        ushort aliveMask,
        ushort damageSummary,
        uint simTick,
        bool inCombat)
    {
        int idx = FindActorIndex(actorId);
        if (idx < 0 || _actors[idx].IsDead)
        {
            return false;
        }

        _actors[idx].AliveMask = aliveMask;
        _actors[idx].DamageSummary = damageSummary;
        _actors[idx].SetFlag(TrafficActorFlags.InCombat, inCombat);
        if (inCombat)
        {
            _actors[idx].LastCombatTick = simTick;
        }

        return true;
    }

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
            DecrementActivePool(_actors[idx].Domain);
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

            double nearest = double.PositiveInfinity;
            double ax = _actors[i].EastMeters;
            double ay = _actors[i].NorthMeters;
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

            _nearestPlayerDist[i] = nearest;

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
                DecrementActivePool(_actors[i].Domain);
                _actors[i].SetFlag(TrafficActorFlags.Promoted, false);
                _actors[i].Tier = dist <= Tier1OuterRadiusMeters ? TrafficTier.Tier1 : TrafficTier.Tier2;
            }
        }

        // 3. Assign Tier 1 / Tier 2 for non-promoted live actors and promote Tier 0 candidates.
        for (int i = 0; i < _actorCount; i++)
        {
            if (_actors[i].IsDead || _actors[i].IsPromoted)
            {
                continue;
            }

            double dist = _nearestPlayerDist[i];
            double promoteRadius = Tier0RadiusFor(_actors[i].Domain);
            if (dist <= promoteRadius && PoolCapacityFor(_actors[i].Domain) > 0)
            {
                if (ActiveCountFor(_actors[i].Domain) >= PoolCapacityFor(_actors[i].Domain))
                {
                    int victim = FindEvictionVictim(_actors[i].Domain, dist, simTick);
                    if (victim >= 0)
                    {
                        DecrementActivePool(_actors[victim].Domain);
                        _actors[victim].SetFlag(TrafficActorFlags.Promoted, false);
                        _actors[victim].Tier = _nearestPlayerDist[victim] <= Tier1OuterRadiusMeters
                            ? TrafficTier.Tier1
                            : TrafficTier.Tier2;
                    }
                }

                if (ActiveCountFor(_actors[i].Domain) < PoolCapacityFor(_actors[i].Domain))
                {
                    IncrementActivePool(_actors[i].Domain);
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

    private int FindEvictionVictim(TrafficDomain domain, double challengerDistance, uint simTick)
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

    private void IncrementActivePool(TrafficDomain domain)
    {
        switch (domain)
        {
            case TrafficDomain.Air: _activeAir++; break;
            case TrafficDomain.Road: _activeRoad++; break;
            case TrafficDomain.Rail: _activeRail++; break;
            case TrafficDomain.Sea: _activeSea++; break;
        }
    }

    private void DecrementActivePool(TrafficDomain domain)
    {
        switch (domain)
        {
            case TrafficDomain.Air: if (_activeAir > 0) _activeAir--; break;
            case TrafficDomain.Road: if (_activeRoad > 0) _activeRoad--; break;
            case TrafficDomain.Rail: if (_activeRail > 0) _activeRail--; break;
            case TrafficDomain.Sea: if (_activeSea > 0) _activeSea--; break;
        }
    }
}
