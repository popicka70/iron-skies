using System;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Traffic;

/// <summary>Category of a continental ground/rail destination hub (Spec 0072).</summary>
public enum TrafficHubKind : byte
{
    Station = 0,
    Town = 1,
    Port = 2,
    Airfield = 3,
    Depot = 4,
}

/// <summary>Destination anchor shared by road convoys, trains, and parked-asset seeding.</summary>
public readonly record struct TrafficHub(
    uint HubId,
    TrafficHubKind Kind,
    TrafficFaction Faction,
    double EastM,
    double NorthM,
    int RoadNodeIndex,
    int RailNodeIndex,
    string Name);

/// <summary>Header describing one multi-edge road or rail route stored in flat pools.</summary>
public readonly record struct TrafficRouteHeader(
    TrafficDomain Domain,
    int FirstEdgeOffset,
    int EdgeCount,
    double TotalLengthM,
    int OriginHubIndex,
    int DestHubIndex,
    bool LoopShuttle);

/// <summary>Per-actor macro progression and hub-dwell state driven at <c>0 B/tick</c>.</summary>
public struct MacroRouteActorState
{
    public bool Active;
    public ulong ActorId;
    public int DirectorIndex;
    public int RouteIndex;
    public TrafficDomain Domain;
    public double ProgressM;
    public double CruiseSpeedMs;
    public double DwellRemainingSec;
    public double DwellDurationSec;
    public bool Reverse;
    public bool IsParked;
    public bool HaltedOnBlockage;
    public int TripsCompleted;
}

/// <summary>
/// Engine-free flat value-struct multi-edge route store, destination hub index, and
/// arrival-dwell / turnaround state machine for Road and Rail <c>ExternalMacro</c> actors
/// under <see cref="WorldTrafficDirector"/> (Spec 0072). Strictly <c>double</c> +
/// <see cref="DeterministicMath"/>; allocates <c>0 B/tick</c> in steady state.
/// </summary>
public sealed class TrafficRouteTable
{
    private readonly TrafficHub[] _hubs;
    private readonly TrafficRouteHeader[] _routes;
    private readonly int[] _edgeIndices;
    private readonly bool[] _edgeForward;
    private readonly double[] _edgeCumStartM;
    private readonly MacroRouteActorState[] _actors;

    private int _hubCount;
    private int _routeCount;
    private int _edgePoolCount;
    private int _actorCount;

    public TrafficRouteTable(
        int maxHubs = 1024,
        int maxRoutes = 512,
        int maxRouteEdges = 65_536,
        int maxActors = 1536)
    {
        if (maxHubs < 1 || maxRoutes < 1 || maxRouteEdges < 1 || maxActors < 1)
        {
            throw new ArgumentOutOfRangeException(nameof(maxRoutes));
        }

        _hubs = new TrafficHub[maxHubs];
        _routes = new TrafficRouteHeader[maxRoutes];
        _edgeIndices = new int[maxRouteEdges];
        _edgeForward = new bool[maxRouteEdges];
        _edgeCumStartM = new double[maxRouteEdges];
        _actors = new MacroRouteActorState[maxActors];
    }

    public int HubCount => _hubCount;
    public int RouteCount => _routeCount;
    public int ActorCount => _actorCount;
    public int EdgePoolUsed => _edgePoolCount;

    public ref readonly TrafficHub GetHub(int index) => ref _hubs[index];
    public ref readonly TrafficRouteHeader GetRoute(int index) => ref _routes[index];
    public ref readonly MacroRouteActorState GetActor(int index) => ref _actors[index];

    public void Clear()
    {
        _hubCount = 0;
        _routeCount = 0;
        _edgePoolCount = 0;
        _actorCount = 0;
    }

    public int AddHub(in TrafficHub hub)
    {
        if (_hubCount >= _hubs.Length)
        {
            return -1;
        }

        int idx = _hubCount++;
        _hubs[idx] = hub;
        return idx;
    }

    public int RegisterRoadRoute(
        RoadNetworkGraph graph,
        ReadOnlySpan<int> edgeIndices,
        ReadOnlySpan<bool> edgeForward,
        int originHubIndex,
        int destHubIndex,
        bool loopShuttle = true)
    {
        ArgumentNullException.ThrowIfNull(graph);
        int count = edgeIndices.Length;
        if (count < 1 || edgeForward.Length < count)
        {
            return -1;
        }

        if (_routeCount >= _routes.Length || _edgePoolCount + count > _edgeIndices.Length)
        {
            return -1;
        }

        int firstOffset = _edgePoolCount;
        double cum = 0.0;
        for (int i = 0; i < count; i++)
        {
            int eIdx = edgeIndices[i];
            if ((uint)eIdx >= (uint)graph.EdgeCount)
            {
                return -1;
            }

            _edgeIndices[firstOffset + i] = eIdx;
            _edgeForward[firstOffset + i] = edgeForward[i];
            _edgeCumStartM[firstOffset + i] = cum;
            cum += graph.GetEdge(eIdx).LengthMeters;
        }

        if (cum <= 1.0)
        {
            return -1;
        }

        _edgePoolCount += count;
        int routeIdx = _routeCount++;
        _routes[routeIdx] = new TrafficRouteHeader(
            TrafficDomain.Road, firstOffset, count, cum, originHubIndex, destHubIndex, loopShuttle);
        return routeIdx;
    }

    /// <summary>
    /// Registers a new road route, or reuses the edge slice of an unreferenced existing road route
    /// when the route/edge pool is full (prevents unbounded growth during rolling bubble top-ups).
    /// </summary>
    public int RegisterOrReuseRoadRoute(
        RoadNetworkGraph graph,
        ReadOnlySpan<int> edgeIndices,
        ReadOnlySpan<bool> edgeForward,
        int originHubIndex,
        int destHubIndex,
        bool loopShuttle = true)
    {
        int direct = RegisterRoadRoute(graph, edgeIndices, edgeForward, originHubIndex, destHubIndex, loopShuttle);
        if (direct >= 0)
        {
            return direct;
        }

        ArgumentNullException.ThrowIfNull(graph);
        int count = edgeIndices.Length;
        if (count < 1 || edgeForward.Length < count)
        {
            return -1;
        }

        // Find an unreferenced road route whose allocated edge slice is >= count.
        for (int r = 0; r < _routeCount; r++)
        {
            ref readonly TrafficRouteHeader h = ref _routes[r];
            if (h.Domain != TrafficDomain.Road || h.EdgeCount < count)
            {
                continue;
            }

            bool inUse = false;
            for (int a = 0; a < _actorCount; a++)
            {
                if (_actors[a].Active && _actors[a].RouteIndex == r)
                {
                    inUse = true;
                    break;
                }
            }

            if (inUse)
            {
                continue;
            }

            int firstOffset = h.FirstEdgeOffset;
            double cum = 0.0;
            for (int i = 0; i < count; i++)
            {
                int eIdx = edgeIndices[i];
                if ((uint)eIdx >= (uint)graph.EdgeCount)
                {
                    return -1;
                }

                _edgeIndices[firstOffset + i] = eIdx;
                _edgeForward[firstOffset + i] = edgeForward[i];
                _edgeCumStartM[firstOffset + i] = cum;
                cum += graph.GetEdge(eIdx).LengthMeters;
            }

            if (cum <= 1.0)
            {
                return -1;
            }

            _routes[r] = new TrafficRouteHeader(
                TrafficDomain.Road, firstOffset, count, cum, originHubIndex, destHubIndex, loopShuttle);
            return r;
        }

        return -1;
    }

    /// <summary>Clears only the hub index so road zone rescoping preserves active rail routes.</summary>
    public void ClearHubs() => _hubCount = 0;

    /// <summary>
    /// Reassigns an existing macro actor slot to a new route/progress/speed without growing the
    /// macro actor pool (used by rolling local-bubble top-up and 150 km zone rescope). Zero alloc.
    /// </summary>
    public bool TryReassignActor(
        int actorSlot,
        int routeIndex,
        double initialProgressM,
        double cruiseSpeedMs,
        double dwellDurationSec,
        bool reverse = false)
    {
        if ((uint)actorSlot >= (uint)_actorCount || (uint)routeIndex >= (uint)_routeCount)
        {
            return false;
        }

        ref MacroRouteActorState a = ref _actors[actorSlot];
        a.Active = true;
        a.RouteIndex = routeIndex;
        a.ProgressM = DeterministicMath.Clamp(initialProgressM, 0.0, _routes[routeIndex].TotalLengthM);
        a.CruiseSpeedMs = DeterministicMath.Max(0.0, cruiseSpeedMs);
        a.DwellRemainingSec = 0.0;
        a.DwellDurationSec = DeterministicMath.Max(0.0, dwellDurationSec);
        a.Reverse = reverse;
        a.IsParked = false;
        a.HaltedOnBlockage = false;
        return true;
    }

    public int RegisterRailRoute(
        RailNetworkGraph graph,
        ReadOnlySpan<int> edgeIndices,
        ReadOnlySpan<bool> edgeForward,
        int originHubIndex,
        int destHubIndex,
        bool loopShuttle = true)
    {
        ArgumentNullException.ThrowIfNull(graph);
        int count = edgeIndices.Length;
        if (count < 1 || edgeForward.Length < count)
        {
            return -1;
        }

        if (_routeCount >= _routes.Length || _edgePoolCount + count > _edgeIndices.Length)
        {
            return -1;
        }

        int firstOffset = _edgePoolCount;
        double cum = 0.0;
        for (int i = 0; i < count; i++)
        {
            int eIdx = edgeIndices[i];
            if ((uint)eIdx >= (uint)graph.EdgeCount)
            {
                return -1;
            }

            _edgeIndices[firstOffset + i] = eIdx;
            _edgeForward[firstOffset + i] = edgeForward[i];
            _edgeCumStartM[firstOffset + i] = cum;
            cum += graph.GetEdge(eIdx).LengthM;
        }

        if (cum <= 1.0)
        {
            return -1;
        }

        _edgePoolCount += count;
        int routeIdx = _routeCount++;
        _routes[routeIdx] = new TrafficRouteHeader(
            TrafficDomain.Rail, firstOffset, count, cum, originHubIndex, destHubIndex, loopShuttle);
        return routeIdx;
    }

    public int RegisterActor(
        ulong actorId,
        int directorIndex,
        int routeIndex,
        TrafficDomain domain,
        double initialProgressM,
        double cruiseSpeedMs,
        double dwellDurationSec,
        bool reverse = false,
        bool isParked = false)
    {
        if (_actorCount >= _actors.Length)
        {
            return -1;
        }

        int slot = _actorCount++;
        double clampedProg = initialProgressM;
        if (routeIndex >= 0 && routeIndex < _routeCount)
        {
            clampedProg = DeterministicMath.Clamp(initialProgressM, 0.0, _routes[routeIndex].TotalLengthM);
        }

        _actors[slot] = new MacroRouteActorState
        {
            Active = true,
            ActorId = actorId,
            DirectorIndex = directorIndex,
            RouteIndex = routeIndex,
            Domain = domain,
            ProgressM = clampedProg,
            CruiseSpeedMs = isParked ? 0.0 : DeterministicMath.Max(0.0, cruiseSpeedMs),
            DwellRemainingSec = 0.0,
            DwellDurationSec = DeterministicMath.Max(0.0, dwellDurationSec),
            Reverse = reverse,
            IsParked = isParked,
            HaltedOnBlockage = false,
            TripsCompleted = 0,
        };
        return slot;
    }

    public int CopyRouteEdges(int routeIndex, Span<int> edgesOut, Span<bool> forwardOut)
    {
        if ((uint)routeIndex >= (uint)_routeCount)
        {
            return 0;
        }

        ref readonly TrafficRouteHeader h = ref _routes[routeIndex];
        int n = h.EdgeCount;
        if (n > edgesOut.Length || n > forwardOut.Length)
        {
            return 0;
        }

        for (int i = 0; i < n; i++)
        {
            edgesOut[i] = _edgeIndices[h.FirstEdgeOffset + i];
            forwardOut[i] = _edgeForward[h.FirstEdgeOffset + i];
        }

        return n;
    }

    /// <summary>
    /// Lossless write-back from a promoted Tier-0 simulator back into macro state (zero alloc).
    /// </summary>
    public bool SyncFromTier0(
        int actorSlot,
        WorldTrafficDirector director,
        double progressM,
        bool reverse,
        double eastM,
        double northM,
        double headingRad,
        int speedCmS,
        double dwellRemainingSec)
    {
        if ((uint)actorSlot >= (uint)_actorCount || !_actors[actorSlot].Active)
        {
            return false;
        }

        ref MacroRouteActorState a = ref _actors[actorSlot];
        if (a.RouteIndex >= 0 && a.RouteIndex < _routeCount)
        {
            a.ProgressM = DeterministicMath.Clamp(progressM, 0.0, _routes[a.RouteIndex].TotalLengthM);
        }
        else
        {
            a.ProgressM = progressM;
        }

        a.Reverse = reverse;
        a.DwellRemainingSec = DeterministicMath.Max(0.0, dwellRemainingSec);
        return director.TrySetActorRouteState(
            a.DirectorIndex,
            a.RouteIndex >= 0 ? (uint)a.RouteIndex : uint.MaxValue,
            a.ProgressM,
            a.Reverse,
            eastM,
            northM,
            altitudeM: 0,
            headingRad,
            speedCmS);
    }

    /// <summary>
    /// Advances all non-promoted, non-parked macro road/rail actors along multi-edge routes,
    /// halting on collapsed bridges or cut rails and dwelling at destination hubs. Zero alloc.
    /// </summary>
    public void StepAll(
        WorldTrafficDirector director,
        double dtSeconds,
        RoadNetworkGraph? roadGraph,
        RailNetworkGraph? railGraph,
        RailNetworkState? railState,
        ISegmentedDamageReader? segmentedDamage)
    {
        if (dtSeconds <= 0.0 || !double.IsFinite(dtSeconds))
        {
            return;
        }

        for (int i = 0; i < _actorCount; i++)
        {
            ref MacroRouteActorState a = ref _actors[i];
            if (!a.Active || a.IsParked || a.RouteIndex < 0 || a.RouteIndex >= _routeCount)
            {
                continue;
            }

            if ((uint)a.DirectorIndex >= (uint)director.ActorCount)
            {
                continue;
            }

            ref readonly TrafficActorRecord rec = ref director.GetActor(a.DirectorIndex);
            if (rec.IsDead || rec.IsPromoted)
            {
                continue;
            }

            ref readonly TrafficRouteHeader route = ref _routes[a.RouteIndex];
            if (a.DwellRemainingSec > 0.0)
            {
                a.DwellRemainingSec = DeterministicMath.Max(0.0, a.DwellRemainingSec - dtSeconds);
                if (a.DwellRemainingSec <= 0.0 && route.LoopShuttle)
                {
                    a.Reverse = !a.Reverse;
                }

                SampleRoutePose(
                    a.RouteIndex, a.ProgressM, a.Reverse, roadGraph, railGraph,
                    out double dE, out double dN, out double dH, out _);
                director.TrySetActorRouteState(
                    a.DirectorIndex, (uint)a.RouteIndex, a.ProgressM, a.Reverse,
                    dE, dN, 0, dH, speedCmS: 0);
                continue;
            }

            // Locate current edge and verify passability before stepping.
            int localEdgeIdx = LocateLocalEdge(in route, a.ProgressM);
            int graphEdgeIdx = _edgeIndices[route.FirstEdgeOffset + localEdgeIdx];
            bool blocked = IsEdgeBlocked(a.Domain, graphEdgeIdx, roadGraph, railGraph, railState, segmentedDamage);
            a.HaltedOnBlockage = blocked;
            if (blocked)
            {
                SampleRoutePose(
                    a.RouteIndex, a.ProgressM, a.Reverse, roadGraph, railGraph,
                    out double bE, out double bN, out double bH, out _);
                director.TrySetActorRouteState(
                    a.DirectorIndex, (uint)a.RouteIndex, a.ProgressM, a.Reverse,
                    bE, bN, 0, bH, speedCmS: 0);
                continue;
            }

            double step = a.CruiseSpeedMs * dtSeconds;
            double nextProg = a.ProgressM + (a.Reverse ? -step : step);
            int speedCmS = (int)DeterministicMath.Floor(a.CruiseSpeedMs * 100.0 + 0.5);

            if (!a.Reverse && nextProg >= route.TotalLengthM)
            {
                nextProg = route.TotalLengthM;
                a.TripsCompleted++;
                if (a.DwellDurationSec > 0.0)
                {
                    a.DwellRemainingSec = a.DwellDurationSec;
                    speedCmS = 0;
                }
                else if (route.LoopShuttle)
                {
                    a.Reverse = true;
                }
            }
            else if (a.Reverse && nextProg <= 0.0)
            {
                nextProg = 0.0;
                a.TripsCompleted++;
                if (a.DwellDurationSec > 0.0)
                {
                    a.DwellRemainingSec = a.DwellDurationSec;
                    speedCmS = 0;
                }
                else if (route.LoopShuttle)
                {
                    a.Reverse = false;
                }
            }

            a.ProgressM = nextProg;
            SampleRoutePose(
                a.RouteIndex, a.ProgressM, a.Reverse, roadGraph, railGraph,
                out double eastM, out double northM, out double headingRad, out _);
            director.TrySetActorRouteState(
                a.DirectorIndex, (uint)a.RouteIndex, a.ProgressM, a.Reverse,
                eastM, northM, 0, headingRad, speedCmS);
        }
    }

    /// <summary>
    /// Samples world ENU position and compass heading (<c>Atan2(tangentE, tangentN)</c>, matching
    /// <see cref="WorldTrafficDirector"/>) along a multi-edge road or rail route. Zero alloc.
    /// </summary>
    public bool SampleRoutePose(
        int routeIndex,
        double progressM,
        bool reverse,
        RoadNetworkGraph? roadGraph,
        RailNetworkGraph? railGraph,
        out double eastM,
        out double northM,
        out double compassHeadingRad,
        out int graphEdgeIndex)
    {
        eastM = 0.0;
        northM = 0.0;
        compassHeadingRad = 0.0;
        graphEdgeIndex = -1;
        if ((uint)routeIndex >= (uint)_routeCount)
        {
            return false;
        }

        ref readonly TrafficRouteHeader route = ref _routes[routeIndex];
        double clamped = DeterministicMath.Clamp(progressM, 0.0, route.TotalLengthM);
        int localIdx = LocateLocalEdge(in route, clamped);
        int poolIdx = route.FirstEdgeOffset + localIdx;
        int eIdx = _edgeIndices[poolIdx];
        bool edgeFwd = _edgeForward[poolIdx];
        double localS = clamped - _edgeCumStartM[poolIdx];
        graphEdgeIndex = eIdx;

        if (route.Domain == TrafficDomain.Road && roadGraph is not null && (uint)eIdx < (uint)roadGraph.EdgeCount)
        {
            double edgeLen = roadGraph.GetEdge(eIdx).LengthMeters;
            double sampleS = edgeFwd ? localS : (edgeLen - localS);
            roadGraph.SampleEdge(eIdx, sampleS, out eastM, out northM, out double hdg);
            bool flip = edgeFwd == reverse;
            compassHeadingRad = flip ? WrapCompass(hdg + DeterministicMath.Pi) : hdg;
            return true;
        }

        if (route.Domain == TrafficDomain.Rail && railGraph is not null && (uint)eIdx < (uint)railGraph.EdgeCount)
        {
            double edgeLen = railGraph.GetEdge(eIdx).LengthM;
            double sampleS = edgeFwd ? localS : (edgeLen - localS);
            railGraph.SampleEdge(eIdx, sampleS, out RailEdgeSample s);
            eastM = s.EastM;
            northM = s.NorthM;
            bool flip = edgeFwd == reverse;
            double te = flip ? -s.TangentEast : s.TangentEast;
            double tn = flip ? -s.TangentNorth : s.TangentNorth;
            compassHeadingRad = DeterministicMath.Atan2(te, tn);
            return true;
        }

        return false;
    }

    private int LocateLocalEdge(in TrafficRouteHeader route, double progressM)
    {
        int lo = 0;
        int hi = route.EdgeCount - 1;
        int baseOff = route.FirstEdgeOffset;
        while (lo < hi)
        {
            int mid = (lo + hi + 1) >> 1;
            if (_edgeCumStartM[baseOff + mid] <= progressM)
            {
                lo = mid;
            }
            else
            {
                hi = mid - 1;
            }
        }

        return lo;
    }

    private static bool IsEdgeBlocked(
        TrafficDomain domain,
        int edgeIdx,
        RoadNetworkGraph? roadGraph,
        RailNetworkGraph? railGraph,
        RailNetworkState? railState,
        ISegmentedDamageReader? segmentedDamage)
    {
        if (domain == TrafficDomain.Road && roadGraph is not null && (uint)edgeIdx < (uint)roadGraph.EdgeCount)
        {
            if (!roadGraph.IsEdgePassable(edgeIdx))
            {
                return true;
            }

            ulong bid = roadGraph.GetEdge(edgeIdx).BridgeStructureId;
            if (bid != 0UL
                && segmentedDamage is not null
                && segmentedDamage.TryGetSegmentedState(bid, out SegmentedStructureSnapshot snap)
                && snap.HasAnyCollapsedSection)
            {
                return true;
            }

            return false;
        }

        if (domain == TrafficDomain.Rail && railGraph is not null && (uint)edgeIdx < (uint)railGraph.EdgeCount)
        {
            if (railState is not null && !railState.IsEdgePassable(railGraph, edgeIdx, segmentedDamage))
            {
                return true;
            }

            ulong bid = railGraph.GetEdge(edgeIdx).BridgeStructureId;
            if (bid != 0UL
                && segmentedDamage is not null
                && segmentedDamage.TryGetSegmentedState(bid, out SegmentedStructureSnapshot snap)
                && snap.HasAnyCollapsedSection)
            {
                return true;
            }
        }

        return false;
    }

    private static double WrapCompass(double rad)
    {
        double twoPi = DeterministicMath.TwoPi;
        while (rad > DeterministicMath.Pi) rad -= twoPi;
        while (rad < -DeterministicMath.Pi) rad += twoPi;
        return rad;
    }
}
