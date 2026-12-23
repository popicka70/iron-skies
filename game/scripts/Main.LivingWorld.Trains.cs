using System;
using System.Collections.Generic;
using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Traffic;
using IronSkies.FlightModel.Vehicles;
using IronSkies.FlightModel.World;
using IronSkies.Game.World;
using FileAccess = Godot.FileAccess;

namespace IronSkies.Game;

public partial class Main : Node3D
{
    private const double TrainTrackRebuildDistM = 4_000.0;
    private const double TrainCorridorSearchRadiusM = 45_000.0;
    private const double TrainStationSearchRadiusM = 40_000.0;
    private const double TrainMinCorridorLenM = 2_500.0;
    private const double TrainMaxCorridorLenM = 25_000.0;
    private const double TrainMinStationEdgeLenM = 180.0;
    private const double TrainMaxStationSegLenM = 450.0;
    private const double TrainMaxForwardTurnCos = 0.7071067811865476; // cos(45 deg)
    private const double TrainTrackVisibleRadiusM = 12_000.0;
    private const int TrainTargetMovingCount = 8;
    private const int TrainTargetParkedCount = 6;
    private const int TrainWarmupSteps = 10;
    private const double TrainBubbleSyncIntervalSec = 1.5;
    private const int MaxTrainMeta = 192;
    private const int MaxRailAStarEdges = 4096;

    private struct TrainActorMeta
    {
        public ulong ActorId;
        public int DirectorIndex;
        public int MacroSlot; // -1 for parked consists
        public int RouteIndex;
        public int[] ParkedRouteEdges;
        public string[] CarIds;
        public double CruiseSpeedMs;
        public double DwellDurationSec;
        public double ParkedLeadM;
        public bool IsParked;
        public bool Promoted;
        public ulong Seed;
    }

    private RailRoutePlanner? _railPlanner;
    private readonly TrainActorMeta[] _trainActors = new TrainActorMeta[MaxTrainMeta];
    private int _trainActorCount;
    private bool _trainZoneSeeded;
    private double _trainZoneCenterE;
    private double _trainZoneCenterN;
    private double _trainBubbleSyncAccumSec;
    private double _trainLastTrackE;
    private double _trainLastTrackN;
    private bool _trainTrackCenterInitialized;
    private readonly int[] _railAStarEdgesScratch = new int[MaxRailAStarEdges];
    private readonly bool[] _railAStarFwdScratch = new bool[MaxRailAStarEdges];

    private bool IsStagedTrainShowcase() => _lwShowcaseScenario == "train-busting";

    private void ResetLivingWorldTrainBubbleState()
    {
        _trainBubbleSyncAccumSec = 0.0;
        _trainZoneSeeded = false;
        _trainActorCount = 0;
        _trainTrackCenterInitialized = false;
    }

    private void BuildLivingWorldTrains()
    {
        ResetLivingWorldTrainBubbleState();
        if (!IsStagedTrainShowcase() && _sim is not null)
        {
            Vec3 focus = ResolveLivingWorldPlayerFocusLocal();
            SyncLivingWorldTrainBubble(focus.X, focus.Y, force: true);
        }
    }

    /// <summary>
    /// Wave 3 hook: loads overlapping regional <c>rail.isrn</c> (or fallback FR/EN / runtime structure
    /// extraction) and seeds 300 km moving station-to-station trains + parked station consists under
    /// <see cref="WorldTrafficDirector"/>.
    /// </summary>
    internal void EnsureLivingWorldTrainsSeeded(double focusE, double focusN)
    {
        if (IsStagedTrainShowcase() || _trafficDirector is null || _lwCatalogs is null || _trains is null)
        {
            return;
        }

        if (GameSettings.TrafficDensity == TrafficDensityPreset.Off)
        {
            return;
        }

        if (_trainZoneSeeded)
        {
            double de = focusE - _trainZoneCenterE;
            double dn = focusN - _trainZoneCenterN;
            if (de * de + dn * dn < GroundTrafficRescopeDistM * GroundTrafficRescopeDistM)
            {
                return;
            }
        }

        _trainZoneSeeded = true;
        _trainZoneCenterE = focusE;
        _trainZoneCenterN = focusN;
        _trainActorCount = 0;
        _trains.Clear();
        _groundRailRouteTable ??= new TrafficRouteTable(maxHubs: 1024, maxRoutes: 1024, maxRouteEdges: 131_072, maxActors: 2048);

        RailNetworkGraph? loaded = LoadOrExtractRailGraph(focusE, focusN);
        if (loaded is not null && loaded.EdgeCount > 0)
        {
            if (!ReferenceEquals(loaded, _railGraph))
            {
                _railGraph = loaded;
                _trains = new TrainConsistSim(_lwCatalogs.Vehicles, _railGraph, maxConsists: 32);
            }
        }

        if (_railGraph is null || _railGraph.EdgeCount == 0)
        {
            return;
        }

        _railPlanner = new RailRoutePlanner(_railGraph);
        MissionDate date = ResolveMissionDate() ?? new MissionDate(1944, 6, 20);
        var nav = new GlobeNavigation(_heightmap.Meta.Origin);

        SeedMovingAndParkedTrains300Km(focusE, focusN, date, nav, out int movingCount, out int parkedCount);
        _railDamageVisual?.RebuildAroundFocus(focusE, focusN, _railGraph, _heightmap, TrainTrackVisibleRadiusM);
        _trainLastTrackE = focusE;
        _trainLastTrackN = focusN;
        _trainTrackCenterInitialized = true;

        GD.Print($"[living-world] rail 300km zone seeded focus=({focusE:F0},{focusN:F0}) " +
                 $"edges={_railGraph.EdgeCount} yards={_railGraph.YardCount} " +
                 $"moving={movingCount} parked={parkedCount}");
    }

    internal void SyncLivingWorldTrainBubble(double focusE, double focusN, bool force)
    {
        if (_trains is null || _lwCatalogs is null || _trafficDirector is null || IsStagedTrainShowcase())
        {
            return;
        }

        EnsureLivingWorldTrainsSeeded(focusE, focusN);
        if (_railGraph is null || _railGraph.EdgeCount == 0)
        {
            return;
        }

        for (int i = 0; i < _trainActorCount; i++)
        {
            ref TrainActorMeta m = ref _trainActors[i];
            if ((uint)m.DirectorIndex >= (uint)_trafficDirector.ActorCount)
            {
                continue;
            }

            ref readonly TrafficActorRecord rec = ref _trafficDirector.GetActor(m.DirectorIndex);
            if (rec.IsDead)
            {
                if (m.Promoted)
                {
                    _trains.RemoveConsist(m.ActorId);
                    m.Promoted = false;
                }
                continue;
            }

            if (rec.IsPromoted && !m.Promoted)
            {
                PromoteTrainActorToTier0(ref m, in rec);
            }
            else if (!rec.IsPromoted && m.Promoted)
            {
                DemoteTrainActorFromTier0(ref m);
            }
            else if (m.Promoted)
            {
                SyncPromotedTrainActorToDirector(ref m);
            }
        }

        double trackJumpSq = (focusE - _trainLastTrackE) * (focusE - _trainLastTrackE)
            + (focusN - _trainLastTrackN) * (focusN - _trainLastTrackN);
        if (force || !_trainTrackCenterInitialized || trackJumpSq >= TrainTrackRebuildDistM * TrainTrackRebuildDistM)
        {
            _trainLastTrackE = focusE;
            _trainLastTrackN = focusN;
            _trainTrackCenterInitialized = true;
            _railDamageVisual?.RebuildAroundFocus(focusE, focusN, _railGraph, _heightmap, TrainTrackVisibleRadiusM);
        }
    }

    private RailNetworkGraph? LoadOrExtractRailGraph(double focusE, double focusN)
    {
        if (_structures is not null)
        {
            List<string> sidecars = _structures.FindOverlappingTrafficSidecars(
                "rail.isrn", focusE, focusN, GroundTrafficZoneRadiusM);
            if (sidecars.Count == 1)
            {
                RailNetworkGraph? g = StructureStreamer.TryLoadRailGraphFile(sidecars[0]);
                if (g is not null && StructureStreamer.HasRailNodeWithin(g, focusE, focusN, GroundTrafficZoneRadiusM))
                {
                    return g;
                }
            }
            else if (sidecars.Count > 1)
            {
                RailNetworkGraph? merged = StructureStreamer.TryLoadAndMergeRailGraphs(sidecars);
                if (merged is not null && StructureStreamer.HasRailNodeWithin(merged, focusE, focusN, GroundTrafficZoneRadiusM))
                {
                    return merged;
                }
            }
        }

        if (_railGraph is not null && _railGraph.EdgeCount > 0
            && StructureStreamer.HasRailNodeWithin(_railGraph, focusE, focusN, GroundTrafficZoneRadiusM))
        {
            return _railGraph;
        }

        return _structures?.ExtractLocalRailGraph(focusE, focusN, 65_000.0);
    }

    private void SeedMovingAndParkedTrains300Km(
        double focusE,
        double focusN,
        MissionDate date,
        GlobeNavigation nav,
        out int movingCount,
        out int parkedCount)
    {
        movingCount = 0;
        parkedCount = 0;
        if (_railGraph is null || _railPlanner is null || _trafficDirector is null
            || _groundRailRouteTable is null || _lwCatalogs is null)
        {
            return;
        }

        double densityScale = GameSettings.TrafficDensity switch
        {
            TrafficDensityPreset.Low => 0.5,
            TrafficDensityPreset.High => 1.5,
            TrafficDensityPreset.Off => 0.0,
            _ => 1.0,
        };
        int targetMoving = (int)Math.Round(36 * densityScale);
        int targetParked = (int)Math.Round(48 * densityScale);
        if (targetMoving <= 0 && targetParked <= 0)
        {
            return;
        }

        var rng = new DeterministicRandom(0x5241_494C_3030_0072UL ^ (ulong)(uint)date.Packed);
        var zoneYards = CollectCandidateYards(_railGraph, focusE, focusN, GroundTrafficZoneRadiusM);
        zoneYards.Sort((a, b) => a.DistSq.CompareTo(b.DistSq));
        int nearYardCount = 0;
        const double nearYardRSq = 28_000.0 * 28_000.0;
        while (nearYardCount < zoneYards.Count && zoneYards[nearYardCount].DistSq <= nearYardRSq)
        {
            nearYardCount++;
        }

        var usedMovingEdges = new HashSet<int>();
        ulong nextActorId = 400_000UL;
        int nearMovingCount = 0;
        int nearTargetMoving = Math.Max(5, targetMoving / 4);
        const double nearTrainBubbleRSq = 10_800.0 * 10_800.0;

        // 1. Plan station/yard-to-station/yard A* routes with pre-filtered destination candidates
        //    and separate near/regional passes so coastal/frontline areas never starve Loop 1.
        var yardFactions = new TrafficFaction[zoneYards.Count];
        for (int i = 0; i < zoneYards.Count; i++)
        {
            RailYardRecord y = _railGraph.Yards[zoneYards[i].YardIndex];
            yardFactions[i] = ResolveRailFaction(y.EastM, y.NorthM, date, nav);
        }
        var destCands = new List<int>(64);
        int nearBudget = nearTargetMoving * 4;
        int totalAttempts = nearBudget + targetMoving * 4;
        for (int attempt = 0; attempt < totalAttempts && movingCount < targetMoving && zoneYards.Count >= 2; attempt++)
        {
            if (_trainActorCount >= MaxTrainMeta - 1 || _trafficDirector.ActorCount >= _trafficDirector.MaxActors - 1) break;

            bool wantNear = attempt < nearBudget && nearMovingCount < nearTargetMoving && nearYardCount >= 1;
            int idxA = wantNear
                ? (int)(rng.NextUInt64() % (ulong)Math.Min(nearYardCount, 24))
                : (int)(rng.NextUInt64() % (ulong)zoneYards.Count);
            RailYardRecord yA = _railGraph.Yards[zoneYards[idxA].YardIndex];
            TrafficFaction facA = yardFactions[idxA];
            double maxPairDistSq = (wantNear ? 95_000.0 : 220_000.0);
            maxPairDistSq *= maxPairDistSq;
            destCands.Clear();
            for (int b = 0; b < zoneYards.Count; b++)
            {
                if (b == idxA) continue;
                RailYardRecord cand = _railGraph.Yards[zoneYards[b].YardIndex];
                if (cand.AnchorNodeIndex == yA.AnchorNodeIndex) continue;
                TrafficFaction facB = yardFactions[b];
                if (facA != facB && facA != TrafficFaction.Neutral && facB != TrafficFaction.Neutral) continue;
                double dSq = (yA.EastM - cand.EastM) * (yA.EastM - cand.EastM) + (yA.NorthM - cand.NorthM) * (yA.NorthM - cand.NorthM);
                if (dSq >= 5_000.0 * 5_000.0 && dSq <= maxPairDistSq) destCands.Add(b);
            }
            if (destCands.Count == 0) continue;
            int idxB = destCands[(int)(rng.NextUInt64() % (ulong)destCands.Count)];
            RailYardRecord yB = _railGraph.Yards[zoneYards[idxB].YardIndex];

            if (!_railPlanner.TryFindRoute(
                    (int)yA.AnchorNodeIndex, (int)yB.AnchorNodeIndex, 1435, _railState, _sessionDestructionState,
                    date, allowDisused: false, _railAStarEdgesScratch, out int edgeCnt, out double totalLen)
                || edgeCnt < 2 || totalLen < 2_500.0)
            {
                continue;
            }

            ComputeRailRouteDirections(_railGraph, _railAStarEdgesScratch, edgeCnt, (int)yA.AnchorNodeIndex, _railAStarFwdScratch);
            int routeIdx = _groundRailRouteTable.RegisterRailRoute(
                _railGraph,
                _railAStarEdgesScratch.AsSpan(0, edgeCnt),
                _railAStarFwdScratch.AsSpan(0, edgeCnt),
                -1,
                -1,
                loopShuttle: true);
            if (routeIdx < 0) break;

            string[] cars = BuildMovingConsistCars(_lwCatalogs.Vehicles, facA != TrafficFaction.Axis, movingCount);
            if (cars.Length < 2) continue;

            double consistLen = EstimateConsistLengthM(_lwCatalogs.Vehicles, cars);
            if (totalLen < consistLen + 400.0) continue;

            double prog = DeterministicMath.Clamp(totalLen * (0.20 + 0.60 * rng.NextDouble()), consistLen + 120.0, totalLen - 200.0);
            bool landedNear = false;
            if (wantNear)
            {
                double closestProg = FindClosestRailRouteProgress(
                    _railGraph, _railAStarEdgesScratch, edgeCnt, focusE, focusN, out double closestDistSq);
                if (closestDistSq <= nearTrainBubbleRSq)
                {
                    prog = DeterministicMath.Clamp(closestProg, consistLen + 120.0, totalLen - 200.0);
                    landedNear = true;
                }
            }
            double speedMs = 11.0 + (movingCount % 4) * 2.2;
            double dwellSec = 75.0 + (movingCount % 4) * 25.0;
            bool rev = (movingCount & 1) == 1;

            _groundRailRouteTable.SampleRoutePose(routeIdx, prog, rev, null, _railGraph, out double eM, out double nM, out double hdg, out _);
            ulong actorId = nextActorId++;
            var rec = new TrafficActorRecord
            {
                ActorId = actorId,
                RouteId = (uint)routeIdx,
                ArchetypeId = 3u,
                ProgressMeters = prog,
                EastMeters = eM,
                NorthMeters = nM,
                AltitudeMeters = 0,
                SpeedCmS = (int)DeterministicMath.Floor(speedMs * 100.0 + 0.5),
                Domain = TrafficDomain.Rail,
                Faction = facA,
                AliveMask = BuildFullAliveMask(cars.Length),
                Flags = TrafficActorFlags.ExternalMacro,
            };
            int dirIdx = _trafficDirector.RegisterActor(in rec, totalLen, hdg, externalMacro: true);
            int macroSlot = _groundRailRouteTable.RegisterActor(
                actorId, dirIdx, routeIdx, TrafficDomain.Rail, prog, speedMs, dwellSec, rev, isParked: false);
            if (macroSlot < 0) break;

            _trainActors[_trainActorCount++] = new TrainActorMeta
            {
                ActorId = actorId,
                DirectorIndex = dirIdx,
                MacroSlot = macroSlot,
                RouteIndex = routeIdx,
                ParkedRouteEdges = Array.Empty<int>(),
                CarIds = cars,
                CruiseSpeedMs = speedMs,
                DwellDurationSec = dwellSec,
                IsParked = false,
                Promoted = false,
                Seed = rng.NextUInt64(),
            };

            for (int r = 0; r < edgeCnt; r++) usedMovingEdges.Add(_railAStarEdgesScratch[r]);
            if (landedNear) nearMovingCount++;
            movingCount++;
        }

        // 2. Guaranteed near-spawn local mainline corridor pass + 300 km fallback corridor seeding.
        for (int pass = 0; pass < 2; pass++)
        {
            bool nearPass = pass == 0;
            if (nearPass && nearMovingCount >= 3) continue;
            if (!nearPass && movingCount >= (targetMoving * 3) / 4) continue;

            var cands = CollectCandidateEdges(
                _railGraph,
                focusE,
                focusN,
                nearPass ? 11_000.0 : GroundTrafficZoneRadiusM,
                minEdgeLenM: 80.0);
            int stride = nearPass ? 1 : Math.Max(1, cands.Count / 96);
            int maxTarget = nearPass ? Math.Min(targetMoving, movingCount + (3 - nearMovingCount)) : targetMoving;
            for (int i = 0; i < cands.Count && movingCount < maxTarget; i += stride)
            {
                if (_trainActorCount >= MaxTrainMeta || _trafficDirector.ActorCount >= _trafficDirector.MaxActors) break;
                int seedEdge = cands[i].EdgeIndex;
                if (usedMovingEdges.Contains(seedEdge)) continue;
                if (!TryDiscoverCorridor(_railGraph, seedEdge, usedMovingEdges, TrainMinCorridorLenM, TrainMaxCorridorLenM, out int[] route, out double totalLen))
                {
                    continue;
                }

                for (int r = 0; r < route.Length; r++) _railAStarEdgesScratch[r] = route[r];
                ComputeRailRouteDirectionsFromChain(_railGraph, route, _railAStarFwdScratch);
                int routeIdx = _groundRailRouteTable.RegisterRailRoute(
                    _railGraph, _railAStarEdgesScratch.AsSpan(0, route.Length), _railAStarFwdScratch.AsSpan(0, route.Length), -1, -1, loopShuttle: true);
                if (routeIdx < 0) break;

                SampleRoutePoint(_railGraph, route, totalLen * 0.5, out double midE, out double midN);
                TrafficFaction fac = ResolveRailFaction(midE, midN, date, nav);
                string[] cars = BuildMovingConsistCars(_lwCatalogs.Vehicles, fac != TrafficFaction.Axis, movingCount);
                if (cars.Length < 2) continue;

                double consistLen = EstimateConsistLengthM(_lwCatalogs.Vehicles, cars);
                double prog = nearPass
                    ? DeterministicMath.Clamp(
                        FindClosestRailRouteProgress(_railGraph, _railAStarEdgesScratch, route.Length, focusE, focusN, out _),
                        consistLen + 120.0,
                        Math.Max(consistLen + 130.0, totalLen - 200.0))
                    : totalLen * 0.45;
                double speedMs = 12.0;
                _groundRailRouteTable.SampleRoutePose(routeIdx, prog, false, null, _railGraph, out double eM, out double nM, out double hdg, out _);
                ulong actorId = nextActorId++;
                var rec = new TrafficActorRecord
                {
                    ActorId = actorId,
                    RouteId = (uint)routeIdx,
                    ArchetypeId = 3u,
                    ProgressMeters = prog,
                    EastMeters = eM,
                    NorthMeters = nM,
                    SpeedCmS = (int)(speedMs * 100.0),
                    Domain = TrafficDomain.Rail,
                    Faction = fac,
                    AliveMask = BuildFullAliveMask(cars.Length),
                    Flags = TrafficActorFlags.ExternalMacro,
                };
                int dirIdx = _trafficDirector.RegisterActor(in rec, totalLen, hdg, externalMacro: true);
                int macroSlot = _groundRailRouteTable.RegisterActor(actorId, dirIdx, routeIdx, TrafficDomain.Rail, prog, speedMs, 90.0, false, false);
                if (macroSlot < 0) break;

                _trainActors[_trainActorCount++] = new TrainActorMeta
                {
                    ActorId = actorId,
                    DirectorIndex = dirIdx,
                    MacroSlot = macroSlot,
                    RouteIndex = routeIdx,
                    ParkedRouteEdges = Array.Empty<int>(),
                    CarIds = cars,
                    CruiseSpeedMs = speedMs,
                    DwellDurationSec = 90.0,
                    IsParked = false,
                    Promoted = false,
                    Seed = rng.NextUInt64(),
                };
                for (int r = 0; r < route.Length; r++) usedMovingEdges.Add(route[r]);
                if (nearPass) nearMovingCount++;
                movingCount++;
            }
        }

        // 3. Seed parked idling consists at stations/yards within 300 km without blocking moving mainlines.
        for (int i = 0; i < zoneYards.Count && parkedCount < targetParked; i++)
        {
            if (_trainActorCount >= MaxTrainMeta || _trafficDirector.ActorCount >= _trafficDirector.MaxActors) break;
            RailYardRecord yard = _railGraph.Yards[zoneYards[i].YardIndex];
            int seedEdge = FindBestYardEdge(_railGraph, yard, usedMovingEdges);
            if (seedEdge < 0) continue;
            if (!TryDiscoverCorridor(_railGraph, seedEdge, usedMovingEdges, TrainMinStationEdgeLenM, TrainMaxStationSegLenM, out int[] route, out double totalLen))
            {
                continue;
            }

            SampleRoutePoint(_railGraph, route, totalLen * 0.5, out double midE, out double midN);
            TrafficFaction fac = ResolveRailFaction(midE, midN, date, nav);
            string[] cars = BuildParkedConsistCars(_lwCatalogs.Vehicles, fac != TrafficFaction.Axis, parkedCount, totalLen);
            if (cars.Length < 2) continue;

            double consistLen = EstimateConsistLengthM(_lwCatalogs.Vehicles, cars);
            if (totalLen < consistLen + 16.0) continue;

            double leadM = Math.Clamp((totalLen + consistLen) * 0.5, consistLen + 6.0, totalLen - 6.0);
            ulong actorId = nextActorId++;
            var rec = new TrafficActorRecord
            {
                ActorId = actorId,
                RouteId = uint.MaxValue,
                ArchetypeId = 4u,
                EastMeters = midE,
                NorthMeters = midN,
                SpeedCmS = 0,
                Domain = TrafficDomain.Rail,
                Faction = fac,
                AliveMask = BuildFullAliveMask(cars.Length),
                Flags = TrafficActorFlags.ExternalMacro,
            };
            int dirIdx = _trafficDirector.RegisterActor(in rec, routeLengthMeters: 0.0, headingRad: 0.0, externalMacro: true);
            _trainActors[_trainActorCount++] = new TrainActorMeta
            {
                ActorId = actorId,
                DirectorIndex = dirIdx,
                MacroSlot = -1,
                RouteIndex = -1,
                ParkedRouteEdges = route,
                CarIds = cars,
                CruiseSpeedMs = 0.0,
                DwellDurationSec = 0.0,
                ParkedLeadM = leadM,
                IsParked = true,
                Promoted = false,
                Seed = rng.NextUInt64(),
            };
            for (int r = 0; r < route.Length; r++) usedMovingEdges.Add(route[r]);
            parkedCount++;
        }
    }

    private void PromoteTrainActorToTier0(ref TrainActorMeta m, in TrafficActorRecord rec)
    {
        if (_trains is null || _railGraph is null || _lwCatalogs is null || _trains.Count >= 32)
        {
            return;
        }

        if (m.IsParked)
        {
            if (m.ParkedRouteEdges.Length == 0) return;
            int idx = _trains.SpawnConsist(
                unchecked((uint)m.ActorId), m.ParkedRouteEdges, m.CarIds, m.ParkedLeadM, 0.0,
                _heightmap, _heightmap as IWaterSurfaceProvider, m.Seed);
            TrainConsist c = _trains.GetConsist(idx);
            c.ActorId = m.ActorId;
            _trains.SetConsistParked(idx, true);
            _trains.SetConsistLoopShuttle(idx, false);
            _trains.ApplyAliveCarMask(idx, rec.AliveMask);
            m.Promoted = true;
            return;
        }

        if (_groundRailRouteTable is null || m.RouteIndex < 0) return;
        int edgeCnt = _groundRailRouteTable.CopyRouteEdges(m.RouteIndex, _railAStarEdgesScratch, _railAStarFwdScratch);
        if (edgeCnt <= 0) return;

        bool rev = m.MacroSlot >= 0 && _groundRailRouteTable.GetActor(m.MacroSlot).Reverse;
        var simEdges = new int[edgeCnt];
        for (int i = 0; i < edgeCnt; i++)
        {
            simEdges[i] = rev ? _railAStarEdgesScratch[edgeCnt - 1 - i] : _railAStarEdgesScratch[i];
        }

        double totalLen = _groundRailRouteTable.GetRoute(m.RouteIndex).TotalLengthM;
        double leadM = rev ? (totalLen - rec.ProgressMeters) : rec.ProgressMeters;
        double dwellRem = m.MacroSlot >= 0 ? _groundRailRouteTable.GetActor(m.MacroSlot).DwellRemainingSec : 0.0;
        double initSpeed = dwellRem > 0.0 ? 0.0 : m.CruiseSpeedMs;

        int cIdx = _trains.SpawnConsist(
            unchecked((uint)m.ActorId), simEdges, m.CarIds, leadM, initSpeed,
            _heightmap, _heightmap as IWaterSurfaceProvider, m.Seed);
        TrainConsist consist = _trains.GetConsist(cIdx);
        consist.ActorId = m.ActorId;
        _trains.SetConsistParked(cIdx, false);
        _trains.SetConsistLoopShuttle(cIdx, true);
        _trains.SetConsistDwell(cIdx, m.DwellDurationSec, dwellRem);
        _trains.ApplyAliveCarMask(cIdx, rec.AliveMask);
        m.Promoted = true;
    }

    private void DemoteTrainActorFromTier0(ref TrainActorMeta m)
    {
        if (_trains is null) return;
        SyncPromotedTrainActorToDirector(ref m);
        _trains.RemoveConsist(m.ActorId);
        m.Promoted = false;
    }

    private void SyncPromotedTrainActorToDirector(ref TrainActorMeta m)
    {
        if (_trains is null || _trafficDirector is null) return;
        int cIdx = _trains.FindConsistIndex(m.ActorId);
        if (cIdx < 0)
        {
            m.Promoted = false;
            return;
        }

        TrainConsist c = _trains.GetConsist(cIdx);
        ushort aliveMask = c.ComputeAliveCarMask();
        if (aliveMask == 0)
        {
            _trafficDirector.MarkActorDead(m.ActorId, (uint)_tick);
            return;
        }

        Vec3 locoPos = c.Cars[0].WorldPosition;
        double compassHdg = EnuYawToCompass(c.Cars[0].YawRad);
        int speedCmS = c.IsIdlingAtStation ? 0 : (int)DeterministicMath.Floor(c.SpeedMs * 100.0 + 0.5);
        if (m.MacroSlot >= 0 && _groundRailRouteTable is not null)
        {
            bool rev = _groundRailRouteTable.GetActor(m.MacroSlot).Reverse;
            double routeLen = _groundRailRouteTable.GetRoute(m.RouteIndex).TotalLengthM;
            double macroProg = rev ? (routeLen - c.LeadDistanceAlongRouteM) : c.LeadDistanceAlongRouteM;
            _groundRailRouteTable.SyncFromTier0(
                m.MacroSlot, _trafficDirector, macroProg, rev, locoPos.X, locoPos.Y, compassHdg, speedCmS, c.DwellRemainingSec);
        }
        else
        {
            _trafficDirector.TrySetActorPose(m.DirectorIndex, locoPos.X, locoPos.Y, 0, compassHdg, speedCmS);
        }

        bool inCombat = c.ActiveCombatTimerS > 0.0 || c.HasDerailed;
        _trafficDirector.TrySyncActorDamage(m.DirectorIndex, aliveMask, c.ComputeDamageSummary(), inCombat, (uint)_tick);
    }

    private TrafficFaction ResolveRailFaction(double eastM, double northM, MissionDate date, GlobeNavigation nav)
    {
        if (_lwCatalogs is null) return TrafficFaction.Axis;
        GlobeGeodesy.Geodetic geo = nav.FromGrid(new Vec3(eastM, northM, 0.0));
        return _lwCatalogs.Frontlines.ResolveFaction(
            date, geo.Longitude * (180.0 / Math.PI), geo.Latitude * (180.0 / Math.PI));
    }

    private static ushort BuildFullAliveMask(int carCount)
    {
        int n = Math.Clamp(carCount, 1, 16);
        return n >= 16 ? (ushort)0xFFFF : (ushort)((1 << n) - 1);
    }

    private static void ComputeRailRouteDirections(
        RailNetworkGraph graph, int[] edges, int count, int startNode, bool[] fwdOut)
    {
        int curNode = startNode;
        for (int i = 0; i < count; i++)
        {
            ref readonly RailEdge e = ref graph.GetEdge(edges[i]);
            bool fwd = (int)e.StartNodeIndex == curNode;
            fwdOut[i] = fwd;
            curNode = fwd ? (int)e.EndNodeIndex : (int)e.StartNodeIndex;
        }
    }

    private static void ComputeRailRouteDirectionsFromChain(RailNetworkGraph graph, int[] route, bool[] fwdOut)
    {
        int prevEnd = -1;
        for (int i = 0; i < route.Length; i++)
        {
            ref readonly RailEdge e = ref graph.GetEdge(route[i]);
            if (i == 0)
            {
                if (route.Length > 1)
                {
                    ref readonly RailEdge nxt = ref graph.GetEdge(route[1]);
                    fwdOut[0] = e.EndNodeIndex == nxt.StartNodeIndex || e.EndNodeIndex == nxt.EndNodeIndex;
                }
                else
                {
                    fwdOut[0] = true;
                }
            }
            else
            {
                fwdOut[i] = (int)e.StartNodeIndex == prevEnd;
            }

            prevEnd = fwdOut[i] ? (int)e.EndNodeIndex : (int)e.StartNodeIndex;
        }
    }

    /// <summary>
    /// Legacy static helper retained for existing <c>--living-world-test</c> and rail showcases.
    /// </summary>
    internal static void PopulateRealTrainBubble(
        TrainConsistSim trains,
        GroundVehicleCatalog catalog,
        RailNetworkGraph graph,
        IGroundSurface ground,
        IWaterSurfaceProvider? water,
        RailNetworkState? railState,
        ISegmentedDamageReader? segmentedDamage,
        GlobeNavigation nav,
        double focusE,
        double focusN,
        out int movingSpawned,
        out int parkedSpawned,
        FrontlineCatalog? frontlines = null,
        MissionDate? missionDate = null)
    {
        trains.Clear();
        movingSpawned = 0;
        parkedSpawned = 0;

        if (graph.EdgeCount == 0) return;

        var usedEdges = new HashSet<int>();
        var corridorCandidates = CollectCandidateEdges(graph, focusE, focusN, TrainCorridorSearchRadiusM, minEdgeLenM: 60.0);
        var movingStarts = new List<(double E, double N)>(TrainTargetMovingCount);
        uint nextConsistId = 2001u;
        MissionDate effDate = missionDate ?? new MissionDate(1944, 6, 20);

        for (int i = 0; i < corridorCandidates.Count && movingSpawned < TrainTargetMovingCount; i++)
        {
            int seedEdge = corridorCandidates[i].EdgeIndex;
            if (usedEdges.Contains(seedEdge)) continue;
            if (!TryDiscoverCorridor(graph, seedEdge, usedEdges, TrainMinCorridorLenM, TrainMaxCorridorLenM, out int[] route, out double totalLen))
            {
                continue;
            }

            SampleRoutePoint(graph, route, totalLen * 0.5, out double midE, out double midN);
            bool tooClose = false;
            for (int s = 0; s < movingStarts.Count; s++)
            {
                double dx = movingStarts[s].E - midE;
                double dy = movingStarts[s].N - midN;
                if (dx * dx + dy * dy < 180.0 * 180.0) { tooClose = true; break; }
            }
            if (tooClose) continue;

            bool isAllied = ResolveLegacyAllied(midE, midN, nav, frontlines, effDate);
            string[] cars = BuildMovingConsistCars(catalog, isAllied, movingSpawned);
            if (cars.Length == 0) continue;

            double consistLen = EstimateConsistLengthM(catalog, cars);
            if (totalLen < consistLen + 380.0) continue;

            double minLead = consistLen + 120.0;
            double maxLead = totalLen - 220.0;
            double frac = 0.34 + 0.12 * (movingSpawned % 3);
            double leadDist = Math.Clamp(totalLen * frac, minLead, Math.Max(minLead, maxLead));
            double speedMs = 10.0 + (movingSpawned % 4) * 2.5;

            int idx = trains.SpawnConsist(
                nextConsistId++, route, cars, leadDist, speedMs, ground, water,
                seed: 0x7472_6169_0000UL + (ulong)movingSpawned);
            trains.SetConsistParked(idx, false);
            trains.SetConsistLoopShuttle(idx, true);

            for (int r = 0; r < route.Length; r++) usedEdges.Add(route[r]);
            movingStarts.Add((midE, midN));
            movingSpawned++;
        }

        var yardCandidates = CollectCandidateYards(graph, focusE, focusN, TrainStationSearchRadiusM);
        for (int i = 0; i < yardCandidates.Count && parkedSpawned < TrainTargetParkedCount; i++)
        {
            RailYardRecord yard = graph.Yards[yardCandidates[i].YardIndex];
            int seedEdge = FindBestYardEdge(graph, yard, usedEdges);
            if (seedEdge < 0) continue;
            if (!TryDiscoverCorridor(graph, seedEdge, usedEdges, TrainMinStationEdgeLenM, TrainMaxStationSegLenM, out int[] route, out double totalLen))
            {
                continue;
            }

            SampleRoutePoint(graph, route, totalLen * 0.5, out double midE, out double midN);
            bool isAllied = ResolveLegacyAllied(midE, midN, nav, frontlines, effDate);
            string[] cars = BuildParkedConsistCars(catalog, isAllied, parkedSpawned, totalLen);
            if (cars.Length < 2) continue;

            double consistLen = EstimateConsistLengthM(catalog, cars);
            if (totalLen < consistLen + 16.0) continue;

            double leadDist = Math.Clamp((totalLen + consistLen) * 0.5, consistLen + 6.0, totalLen - 6.0);
            int idx = trains.SpawnConsist(
                nextConsistId++, route, cars, leadDist, initialSpeedMs: 0.0, ground, water,
                seed: 0x7374_6174_0000UL + (ulong)parkedSpawned);
            trains.SetConsistParked(idx, true);
            trains.SetConsistLoopShuttle(idx, false);

            for (int r = 0; r < route.Length; r++) usedEdges.Add(route[r]);
            parkedSpawned++;
        }

        for (int w = 0; w < TrainWarmupSteps; w++)
        {
            trains.StepFixed(0.1, ground, water, railState, segmentedDamage);
        }
    }

    private static bool ResolveLegacyAllied(
        double eastM, double northM, GlobeNavigation nav, FrontlineCatalog? frontlines, MissionDate date)
    {
        GlobeGeodesy.Geodetic geo = nav.FromGrid(new Vec3(eastM, northM, 0.0));
        double latDeg = geo.Latitude * (180.0 / Math.PI);
        double lonDeg = geo.Longitude * (180.0 / Math.PI);
        if (frontlines is not null)
        {
            return frontlines.ResolveFaction(date, lonDeg, latDeg) != TrafficFaction.Axis;
        }

        return latDeg >= 49.8;
    }

    private static List<(double DistSq, int EdgeIndex)> CollectCandidateEdges(
        RailNetworkGraph graph, double focusE, double focusN, double radiusM, double minEdgeLenM)
    {
        double maxSq = radiusM * radiusM;
        var list = new List<(double DistSq, int EdgeIndex)>();
        for (int e = 0; e < graph.EdgeCount; e++)
        {
            ref readonly RailEdge edge = ref graph.GetEdge(e);
            if (!IsEligibleRailEdge(in edge) || edge.LengthM < minEdgeLenM) continue;
            graph.SampleEdge(e, edge.LengthM * 0.5, out RailEdgeSample sample);
            double de = sample.EastM - focusE;
            double dn = sample.NorthM - focusN;
            double dSq = de * de + dn * dn;
            if (dSq <= maxSq) list.Add((dSq, e));
        }

        list.Sort(static (a, b) =>
        {
            int cmp = a.DistSq.CompareTo(b.DistSq);
            return cmp != 0 ? cmp : a.EdgeIndex.CompareTo(b.EdgeIndex);
        });
        return list;
    }

    private static List<(double DistSq, int YardIndex)> CollectCandidateYards(
        RailNetworkGraph graph, double focusE, double focusN, double radiusM)
    {
        double maxSq = radiusM * radiusM;
        var list = new List<(double DistSq, int YardIndex)>();
        ReadOnlySpan<RailYardRecord> yards = graph.Yards;
        for (int i = 0; i < yards.Length; i++)
        {
            double de = yards[i].EastM - focusE;
            double dn = yards[i].NorthM - focusN;
            double dSq = de * de + dn * dn;
            if (dSq <= maxSq) list.Add((dSq, i));
        }

        list.Sort(static (a, b) =>
        {
            int cmp = a.DistSq.CompareTo(b.DistSq);
            return cmp != 0 ? cmp : a.YardIndex.CompareTo(b.YardIndex);
        });
        return list;
    }

    private static int FindBestYardEdge(RailNetworkGraph graph, RailYardRecord yard, HashSet<int> usedEdges)
    {
        int bestEdge = -1;
        double bestLen = -1.0;
        int anchorNode = (int)yard.AnchorNodeIndex;
        if (anchorNode >= 0 && anchorNode < graph.NodeCount)
        {
            ReadOnlySpan<RailCsrEdgeRef> adj = graph.GetAdjacentEdges(anchorNode);
            for (int k = 0; k < adj.Length; k++)
            {
                int eIdx = (int)adj[k].EdgeIndex;
                if (usedEdges.Contains(eIdx)) continue;
                ref readonly RailEdge edge = ref graph.GetEdge(eIdx);
                if (!IsEligibleRailEdge(in edge)) continue;
                if (edge.LengthM > bestLen) { bestLen = edge.LengthM; bestEdge = eIdx; }
            }
        }

        if (bestEdge >= 0) return bestEdge;

        double bestDistSq = 650.0 * 650.0;
        for (int e = 0; e < graph.EdgeCount; e++)
        {
            if (usedEdges.Contains(e)) continue;
            ref readonly RailEdge edge = ref graph.GetEdge(e);
            if (!IsEligibleRailEdge(in edge) || edge.LengthM < 25.0) continue;
            double d = graph.DistanceToEdgeMeters(e, yard.EastM, yard.NorthM, out _);
            double dSq = d * d;
            if (dSq < bestDistSq) { bestDistSq = dSq; bestEdge = e; }
        }

        return bestEdge;
    }

    private static bool TryDiscoverCorridor(
        RailNetworkGraph graph,
        int seedEdge,
        HashSet<int> usedEdges,
        double minLenM,
        double maxLenM,
        out int[] routeEdges,
        out double totalLenM)
    {
        routeEdges = Array.Empty<int>();
        totalLenM = 0.0;

        ref readonly RailEdge seed = ref graph.GetEdge(seedEdge);
        if (!IsEligibleRailEdge(in seed)) return false;

        var localVisited = new HashSet<int> { seedEdge };
        double halfCap = maxLenM * 0.5;
        var fwdEdges = new List<int>(16);
        var backEdges = new List<int>(16);

        double fwdLen = WalkDirection(graph, seedEdge, (int)seed.EndNodeIndex, usedEdges, localVisited, halfCap, fwdEdges);
        double backLen = WalkDirection(graph, seedEdge, (int)seed.StartNodeIndex, usedEdges, localVisited, halfCap, backEdges);

        totalLenM = seed.LengthM + fwdLen + backLen;
        if (totalLenM < minLenM) return false;

        routeEdges = new int[backEdges.Count + 1 + fwdEdges.Count];
        int cursor = 0;
        for (int i = backEdges.Count - 1; i >= 0; i--) routeEdges[cursor++] = backEdges[i];
        routeEdges[cursor++] = seedEdge;
        for (int i = 0; i < fwdEdges.Count; i++) routeEdges[cursor++] = fwdEdges[i];
        return true;
    }

    private static double WalkDirection(
        RailNetworkGraph graph,
        int currentEdgeIdx,
        int exitNodeIdx,
        HashSet<int> usedEdges,
        HashSet<int> localVisited,
        double maxAddLenM,
        List<int> outEdges)
    {
        double added = 0.0;
        GetEdgeOutTangent(graph, currentEdgeIdx, exitNodeIdx, out double dirE, out double dirN);

        int curNode = exitNodeIdx;
        while (added < maxAddLenM && curNode >= 0 && curNode < graph.NodeCount)
        {
            ReadOnlySpan<RailCsrEdgeRef> adj = graph.GetAdjacentEdges(curNode);
            int bestNext = -1;
            double bestScore = TrainMaxForwardTurnCos;
            double bestOutE = 0.0;
            double bestOutN = 0.0;

            for (int k = 0; k < adj.Length; k++)
            {
                int candIdx = (int)adj[k].EdgeIndex;
                if (localVisited.Contains(candIdx) || usedEdges.Contains(candIdx)) continue;
                ref readonly RailEdge cand = ref graph.GetEdge(candIdx);
                if (!IsEligibleRailEdge(in cand) || cand.LengthM < 2.0 || cand.StartNodeIndex == cand.EndNodeIndex) continue;

                bool entersAtStart = (int)cand.StartNodeIndex == curNode;
                graph.SampleEdge(candIdx, entersAtStart ? 0.0 : cand.LengthM, out RailEdgeSample s);
                double outE = entersAtStart ? s.TangentEast : -s.TangentEast;
                double outN = entersAtStart ? s.TangentNorth : -s.TangentNorth;
                double dot = dirE * outE + dirN * outN;
                if (dot < TrainMaxForwardTurnCos) continue;

                double bias = cand.TrackClass is RailTrackClass.MainlineDouble or RailTrackClass.MainlineSingle ? 0.08 : 0.0;
                double score = dot + bias;
                if (score > bestScore || (Math.Abs(score - bestScore) < 1e-6 && (bestNext < 0 || candIdx < bestNext)))
                {
                    bestScore = score;
                    bestNext = candIdx;
                    bestOutE = outE;
                    bestOutN = outN;
                }
            }

            if (bestNext < 0) break;

            ref readonly RailEdge nextEdge = ref graph.GetEdge(bestNext);
            localVisited.Add(bestNext);
            outEdges.Add(bestNext);
            added += nextEdge.LengthM;

            bool nextFromStart = (int)nextEdge.StartNodeIndex == curNode;
            int nextExitNode = nextFromStart ? (int)nextEdge.EndNodeIndex : (int)nextEdge.StartNodeIndex;
            graph.SampleEdge(bestNext, nextFromStart ? nextEdge.LengthM : 0.0, out RailEdgeSample endS);
            dirE = nextFromStart ? endS.TangentEast : -endS.TangentEast;
            dirN = nextFromStart ? endS.TangentNorth : -endS.TangentNorth;
            if (dirE * dirE + dirN * dirN < 1e-6) { dirE = bestOutE; dirN = bestOutN; }
            curNode = nextExitNode;
        }

        return added;
    }

    private static void GetEdgeOutTangent(RailNetworkGraph graph, int edgeIdx, int nodeIdx, out double outE, out double outN)
    {
        ref readonly RailEdge edge = ref graph.GetEdge(edgeIdx);
        bool atStart = (int)edge.StartNodeIndex == nodeIdx;
        graph.SampleEdge(edgeIdx, atStart ? 0.0 : edge.LengthM, out RailEdgeSample s);
        outE = atStart ? -s.TangentEast : s.TangentEast;
        outN = atStart ? -s.TangentNorth : s.TangentNorth;
    }

    private static bool IsEligibleRailEdge(in RailEdge edge) =>
        edge.GaugeMm == 1435 && !edge.IsTunnel && !edge.IsDisused;

    private static void SampleRoutePoint(RailNetworkGraph graph, int[] routeEdges, double distanceM, out double eastM, out double northM)
    {
        double cursor = 0.0;
        for (int i = 0; i < routeEdges.Length; i++)
        {
            int eIdx = routeEdges[i];
            double len = graph.GetEdge(eIdx).LengthM;
            if (distanceM <= cursor + len || i == routeEdges.Length - 1)
            {
                bool fwd = true;
                if (i + 1 < routeEdges.Length)
                {
                    ref readonly RailEdge cur = ref graph.GetEdge(eIdx);
                    ref readonly RailEdge nxt = ref graph.GetEdge(routeEdges[i + 1]);
                    fwd = cur.EndNodeIndex == nxt.StartNodeIndex || cur.EndNodeIndex == nxt.EndNodeIndex;
                }
                else if (i > 0)
                {
                    ref readonly RailEdge cur = ref graph.GetEdge(eIdx);
                    ref readonly RailEdge prev = ref graph.GetEdge(routeEdges[i - 1]);
                    fwd = cur.StartNodeIndex == prev.StartNodeIndex || cur.StartNodeIndex == prev.EndNodeIndex;
                }

                double local = Math.Clamp(distanceM - cursor, 0.0, len);
                graph.SampleEdge(eIdx, fwd ? local : len - local, out RailEdgeSample s);
                eastM = s.EastM;
                northM = s.NorthM;
                return;
            }

            cursor += len;
        }

        eastM = 0.0;
        northM = 0.0;
    }

    private static string[] BuildMovingConsistCars(GroundVehicleCatalog catalog, bool isAllied, int variant)
    {
        string? tender = PickFirst(catalog, "tender_br52", "drg_tender_2_2_t26");
        string? box = PickFirst(catalog, "boxcar_g10");
        string? tank = PickFirst(catalog, "tanker_zas", "tankcar_zas");
        string? flat = PickFirst(catalog, "flatbed_ssys");
        string? flak = PickFirst(catalog, "flak_flatcar_20mm", "flak_flatcar");
        string? coach = PickFirst(catalog, "coach_drg");
        string? ammo = PickFirst(catalog, "ammo_wagon_de", "boxcar_g10");
        string? gun = PickFirst(catalog, "armoured_gun_car_bp42", "armored_gun_car");

        string?[] raw;
        if (isAllied)
        {
            raw = (variant % 4) switch
            {
                0 => new[] { PickFirst(catalog, "usatc_s160", "shunter_steam", "br52_kriegslok"), tender, box, flat, tank, box, flat, box },
                1 => new[] { PickFirst(catalog, "usatc_s160", "br01_express", "br52_kriegslok"), tender, coach, coach, coach, coach, box },
                2 => new[] { PickFirst(catalog, "shunter_steam", "usatc_s160", "br52_kriegslok"), box, flat, tank, box, flat, box },
                _ => new[] { PickFirst(catalog, "usatc_s160", "shunter_steam", "br52_kriegslok"), tender, tank, tank, box, flat, tank },
            };
        }
        else
        {
            raw = (variant % 4) switch
            {
                0 => new[] { PickFirst(catalog, "br52_kriegslok", "br01_express"), tender, box, tank, flat, box, flak, tank, box },
                1 => new[] { PickFirst(catalog, "br01_express", "br52_kriegslok"), tender, coach, coach, coach, coach, flak },
                2 => new[] { PickFirst(catalog, "armoured_loco_bp42", "br52_kriegslok"), tender, gun, flat, ammo, tank, box, gun },
                _ => new[] { PickFirst(catalog, "br52_kriegslok", "br01_express"), tender, tank, tank, ammo, flak, box, flat },
            };
        }

        return CompactIds(raw);
    }

    private static string[] BuildParkedConsistCars(GroundVehicleCatalog catalog, bool isAllied, int variant, double maxTrackLenM)
    {
        string? tender = PickFirst(catalog, "tender_br52", "drg_tender_2_2_t26");
        string? box = PickFirst(catalog, "boxcar_g10");
        string? tank = PickFirst(catalog, "tanker_zas", "tankcar_zas");
        string? flat = PickFirst(catalog, "flatbed_ssys");
        string? coach = PickFirst(catalog, "coach_drg");

        string?[] raw = isAllied
            ? (variant % 2 == 0
                ? new[] { PickFirst(catalog, "shunter_steam", "usatc_s160"), box, flat, tank, box }
                : new[] { PickFirst(catalog, "usatc_s160", "shunter_steam"), tender, coach, coach, box })
            : (variant % 2 == 0
                ? new[] { PickFirst(catalog, "br52_kriegslok", "br01_express"), tender, box, tank, flat }
                : new[] { PickFirst(catalog, "br01_express", "br52_kriegslok"), tender, coach, coach, box });

        var cars = new List<string>(CompactIds(raw));
        while (cars.Count > 2 && EstimateConsistLengthM(catalog, cars) + 20.0 > maxTrackLenM)
        {
            cars.RemoveAt(cars.Count - 1);
        }

        return cars.ToArray();
    }

    private static string? PickFirst(GroundVehicleCatalog catalog, params string[] ids)
    {
        for (int i = 0; i < ids.Length; i++)
        {
            if (catalog.TryGetIndex(ids[i], out _)) return ids[i];
        }

        return null;
    }

    private static string[] CompactIds(string?[] ids)
    {
        var list = new List<string>(ids.Length);
        for (int i = 0; i < ids.Length; i++)
        {
            if (!string.IsNullOrEmpty(ids[i])) list.Add(ids[i]!);
        }

        return list.ToArray();
    }

    private static double EstimateConsistLengthM(GroundVehicleCatalog catalog, IReadOnlyList<string> carIds)
    {
        double total = 0.0;
        for (int i = 0; i < carIds.Count; i++)
        {
            if (catalog.TryGetById(carIds[i], out VehicleArchetype arch))
            {
                total += arch.LengthM + (i < carIds.Count - 1 ? arch.CouplerGapM : 0.0);
            }
        }

        return total;
    }

    private static double FindClosestRailRouteProgress(
        RailNetworkGraph graph,
        int[] edgeIndices,
        int edgeCount,
        double focusE,
        double focusN,
        out double bestDistSq)
    {
        bestDistSq = double.PositiveInfinity;
        double bestProg = 0.0;
        double cum = 0.0;
        for (int i = 0; i < edgeCount; i++)
        {
            int eIdx = edgeIndices[i];
            ref readonly RailEdge e = ref graph.GetEdge(eIdx);
            double len = e.LengthM;
            graph.SampleEdge(eIdx, len * 0.5, out RailEdgeSample s);
            double de = s.EastM - focusE;
            double dn = s.NorthM - focusN;
            double dSq = de * de + dn * dn;
            if (dSq < bestDistSq)
            {
                bestDistSq = dSq;
                bestProg = cum + len * 0.5;
            }
            cum += len;
        }

        return bestProg;
    }
}
