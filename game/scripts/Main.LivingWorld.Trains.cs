using System;
using System.Collections.Generic;
using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Vehicles;
using IronSkies.FlightModel.World;
using IronSkies.Game.World;

namespace IronSkies.Game;

public partial class Main : Node3D
{
    private const double TrainBubbleResyncDistM = 15_000.0;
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

    private double _trainBubbleSyncAccumSec;
    private double _trainLastFocusE;
    private double _trainLastFocusN;
    private double _trainLastTrackE;
    private double _trainLastTrackN;
    private bool _trainBubbleInitialized;
    private bool _trainTrackCenterInitialized;

    private bool IsStagedTrainShowcase() => _lwShowcaseScenario == "train-busting";

    private void ResetLivingWorldTrainBubbleState()
    {
        _trainBubbleSyncAccumSec = 0.0;
        _trainBubbleInitialized = false;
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

    private void SyncLivingWorldTrainBubble(double focusE, double focusN, bool force)
    {
        if (_trains is null || _railGraph is null || _lwCatalogs is null || IsStagedTrainShowcase())
        {
            return;
        }

        if (_railGraph.EdgeCount == 0)
        {
            return;
        }

        double jumpSq = (focusE - _trainLastFocusE) * (focusE - _trainLastFocusE)
            + (focusN - _trainLastFocusN) * (focusN - _trainLastFocusN);
        bool needBubble = force || !_trainBubbleInitialized || jumpSq >= TrainBubbleResyncDistM * TrainBubbleResyncDistM;

        if (needBubble)
        {
            _trainBubbleSyncAccumSec = 0.0;
            _trainLastFocusE = focusE;
            _trainLastFocusN = focusN;
            _trainBubbleInitialized = true;
            ResetShowcaseTrainCameraLock();

            var nav = new GlobeNavigation(_heightmap.Meta.Origin);
            PopulateRealTrainBubble(
                _trains,
                _lwCatalogs.Vehicles,
                _railGraph,
                _heightmap,
                _heightmap as IWaterSurfaceProvider,
                _railState,
                _sessionDestructionState,
                nav,
                focusE,
                focusN,
                out int movingSpawned,
                out int parkedSpawned);

            _trainLastTrackE = focusE;
            _trainLastTrackN = focusN;
            _trainTrackCenterInitialized = true;
            _railDamageVisual?.RebuildAroundFocus(focusE, focusN, _railGraph, _heightmap, TrainTrackVisibleRadiusM);

            GD.Print($"[living-world] train bubble synced focus=({focusE:F0},{focusN:F0}) " +
                     $"moving={movingSpawned} parked={parkedSpawned} total={_trains.Count}");
            return;
        }

        double trackJumpSq = (focusE - _trainLastTrackE) * (focusE - _trainLastTrackE)
            + (focusN - _trainLastTrackN) * (focusN - _trainLastTrackN);
        if (!_trainTrackCenterInitialized || trackJumpSq >= TrainTrackRebuildDistM * TrainTrackRebuildDistM)
        {
            _trainLastTrackE = focusE;
            _trainLastTrackN = focusN;
            _trainTrackCenterInitialized = true;
            _railDamageVisual?.RebuildAroundFocus(focusE, focusN, _railGraph, _heightmap, TrainTrackVisibleRadiusM);
        }
    }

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
        out int parkedSpawned)
    {
        trains.Clear();
        movingSpawned = 0;
        parkedSpawned = 0;

        if (graph.EdgeCount == 0)
        {
            return;
        }

        var usedEdges = new HashSet<int>();
        var corridorCandidates = CollectCandidateEdges(graph, focusE, focusN, TrainCorridorSearchRadiusM, minEdgeLenM: 60.0);
        var movingStarts = new List<(double E, double N)>(TrainTargetMovingCount);
        uint nextConsistId = 2001u;

        // 1. Discover distinct standard-gauge non-tunnel mainline corridors (2.5–25 km) and spawn 4–8 moving shuttles.
        for (int i = 0; i < corridorCandidates.Count && movingSpawned < TrainTargetMovingCount; i++)
        {
            int seedEdge = corridorCandidates[i].EdgeIndex;
            if (usedEdges.Contains(seedEdge))
            {
                continue;
            }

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
                if (dx * dx + dy * dy < 180.0 * 180.0)
                {
                    tooClose = true;
                    break;
                }
            }
            if (tooClose)
            {
                continue;
            }

            double latDeg = nav.FromGrid(new Vec3(midE, midN, 0.0)).Latitude * (180.0 / Math.PI);
            string[] cars = BuildMovingConsistCars(catalog, latDeg >= 49.8, movingSpawned);
            if (cars.Length == 0)
            {
                continue;
            }

            double consistLen = EstimateConsistLengthM(catalog, cars);
            if (totalLen < consistLen + 380.0)
            {
                continue;
            }

            double minLead = consistLen + 120.0;
            double maxLead = totalLen - 220.0;
            double frac = 0.34 + 0.12 * (movingSpawned % 3);
            double leadDist = Math.Clamp(totalLen * frac, minLead, Math.Max(minLead, maxLead));
            double speedMs = 10.0 + (movingSpawned % 4) * 2.5; // 10.0..17.5 m/s

            int idx = trains.SpawnConsist(
                nextConsistId++,
                route,
                cars,
                leadDist,
                speedMs,
                ground,
                water,
                seed: 0x7472_6169_0000UL + (ulong)movingSpawned);
            trains.SetConsistParked(idx, false);
            trains.SetConsistLoopShuttle(idx, true);

            for (int r = 0; r < route.Length; r++)
            {
                usedEdges.Add(route[r]);
            }

            movingStarts.Add((midE, midN));
            movingSpawned++;
        }

        // 2. Snap 3–6 parked idling station trains onto real yard edges without overlapping moving corridors.
        var yardCandidates = CollectCandidateYards(graph, focusE, focusN, TrainStationSearchRadiusM);
        for (int i = 0; i < yardCandidates.Count && parkedSpawned < TrainTargetParkedCount; i++)
        {
            RailYardRecord yard = graph.Yards[yardCandidates[i].YardIndex];
            int seedEdge = FindBestYardEdge(graph, yard, usedEdges);
            if (seedEdge < 0)
            {
                continue;
            }

            if (!TryDiscoverCorridor(graph, seedEdge, usedEdges, TrainMinStationEdgeLenM, TrainMaxStationSegLenM, out int[] route, out double totalLen))
            {
                continue;
            }

            SampleRoutePoint(graph, route, totalLen * 0.5, out double midE, out double midN);
            double latDeg = nav.FromGrid(new Vec3(midE, midN, 0.0)).Latitude * (180.0 / Math.PI);
            string[] cars = BuildParkedConsistCars(catalog, latDeg >= 49.8, parkedSpawned, totalLen);
            if (cars.Length < 2)
            {
                continue;
            }

            double consistLen = EstimateConsistLengthM(catalog, cars);
            if (totalLen < consistLen + 16.0)
            {
                continue;
            }

            double leadDist = Math.Clamp((totalLen + consistLen) * 0.5, consistLen + 6.0, totalLen - 6.0);
            int idx = trains.SpawnConsist(
                nextConsistId++,
                route,
                cars,
                leadDist,
                initialSpeedMs: 0.0,
                ground,
                water,
                seed: 0x7374_6174_0000UL + (ulong)parkedSpawned);
            trains.SetConsistParked(idx, true);
            trains.SetConsistLoopShuttle(idx, false);

            for (int r = 0; r < route.Length; r++)
            {
                usedEdges.Add(route[r]);
            }

            parkedSpawned++;
        }

        // 3. Warm up moving trains so bogies, grades, and steam/chuff phase are settled on frame 1.
        for (int w = 0; w < TrainWarmupSteps; w++)
        {
            trains.StepFixed(0.1, ground, water, railState, segmentedDamage);
        }
    }

    private static List<(double DistSq, int EdgeIndex)> CollectCandidateEdges(
        RailNetworkGraph graph, double focusE, double focusN, double radiusM, double minEdgeLenM)
    {
        double maxSq = radiusM * radiusM;
        var list = new List<(double DistSq, int EdgeIndex)>();
        for (int e = 0; e < graph.EdgeCount; e++)
        {
            ref readonly RailEdge edge = ref graph.GetEdge(e);
            if (!IsEligibleRailEdge(in edge) || edge.LengthM < minEdgeLenM)
            {
                continue;
            }

            graph.SampleEdge(e, edge.LengthM * 0.5, out RailEdgeSample sample);
            double de = sample.EastM - focusE;
            double dn = sample.NorthM - focusN;
            double dSq = de * de + dn * dn;
            if (dSq <= maxSq)
            {
                list.Add((dSq, e));
            }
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
            if (dSq <= maxSq)
            {
                list.Add((dSq, i));
            }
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
                if (usedEdges.Contains(eIdx))
                {
                    continue;
                }

                ref readonly RailEdge edge = ref graph.GetEdge(eIdx);
                if (!IsEligibleRailEdge(in edge))
                {
                    continue;
                }

                if (edge.LengthM > bestLen)
                {
                    bestLen = edge.LengthM;
                    bestEdge = eIdx;
                }
            }
        }

        if (bestEdge >= 0)
        {
            return bestEdge;
        }

        double bestDistSq = 650.0 * 650.0;
        for (int e = 0; e < graph.EdgeCount; e++)
        {
            if (usedEdges.Contains(e))
            {
                continue;
            }

            ref readonly RailEdge edge = ref graph.GetEdge(e);
            if (!IsEligibleRailEdge(in edge) || edge.LengthM < 25.0)
            {
                continue;
            }

            double d = graph.DistanceToEdgeMeters(e, yard.EastM, yard.NorthM, out _);
            double dSq = d * d;
            if (dSq < bestDistSq)
            {
                bestDistSq = dSq;
                bestEdge = e;
            }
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
        if (!IsEligibleRailEdge(in seed))
        {
            return false;
        }

        var localVisited = new HashSet<int> { seedEdge };
        double halfCap = maxLenM * 0.5;
        var fwdEdges = new List<int>(16);
        var backEdges = new List<int>(16);

        double fwdLen = WalkDirection(
            graph, seedEdge, (int)seed.EndNodeIndex, fromStartOfSeed: false, usedEdges, localVisited, halfCap, fwdEdges);
        double backLen = WalkDirection(
            graph, seedEdge, (int)seed.StartNodeIndex, fromStartOfSeed: true, usedEdges, localVisited, halfCap, backEdges);

        totalLenM = seed.LengthM + fwdLen + backLen;
        if (totalLenM < minLenM)
        {
            return false;
        }

        routeEdges = new int[backEdges.Count + 1 + fwdEdges.Count];
        int cursor = 0;
        for (int i = backEdges.Count - 1; i >= 0; i--)
        {
            routeEdges[cursor++] = backEdges[i];
        }
        routeEdges[cursor++] = seedEdge;
        for (int i = 0; i < fwdEdges.Count; i++)
        {
            routeEdges[cursor++] = fwdEdges[i];
        }

        return true;
    }

    private static double WalkDirection(
        RailNetworkGraph graph,
        int currentEdgeIdx,
        int exitNodeIdx,
        bool fromStartOfSeed,
        HashSet<int> usedEdges,
        HashSet<int> localVisited,
        double maxAddLenM,
        List<int> outEdges)
    {
        double added = 0.0;
        ref readonly RailEdge startEdge = ref graph.GetEdge(currentEdgeIdx);
        GetEdgeOutTangent(graph, currentEdgeIdx, exitNodeIdx, fromStartOfSeed, out double dirE, out double dirN);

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
                if (localVisited.Contains(candIdx) || usedEdges.Contains(candIdx))
                {
                    continue;
                }

                ref readonly RailEdge cand = ref graph.GetEdge(candIdx);
                if (!IsEligibleRailEdge(in cand) || cand.LengthM < 2.0 || cand.StartNodeIndex == cand.EndNodeIndex)
                {
                    continue;
                }

                bool entersAtStart = (int)cand.StartNodeIndex == curNode;
                graph.SampleEdge(candIdx, entersAtStart ? 0.0 : cand.LengthM, out RailEdgeSample s);
                double outE = entersAtStart ? s.TangentEast : -s.TangentEast;
                double outN = entersAtStart ? s.TangentNorth : -s.TangentNorth;
                double dot = dirE * outE + dirN * outN;
                if (dot < TrainMaxForwardTurnCos)
                {
                    continue;
                }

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

            if (bestNext < 0)
            {
                break;
            }

            ref readonly RailEdge nextEdge = ref graph.GetEdge(bestNext);
            localVisited.Add(bestNext);
            outEdges.Add(bestNext);
            added += nextEdge.LengthM;

            bool nextFromStart = (int)nextEdge.StartNodeIndex == curNode;
            int nextExitNode = nextFromStart ? (int)nextEdge.EndNodeIndex : (int)nextEdge.StartNodeIndex;
            graph.SampleEdge(bestNext, nextFromStart ? nextEdge.LengthM : 0.0, out RailEdgeSample endS);
            dirE = nextFromStart ? endS.TangentEast : -endS.TangentEast;
            dirN = nextFromStart ? endS.TangentNorth : -endS.TangentNorth;
            if (dirE * dirE + dirN * dirN < 1e-6)
            {
                dirE = bestOutE;
                dirN = bestOutN;
            }

            curNode = nextExitNode;
        }

        _ = startEdge;
        return added;
    }

    private static void GetEdgeOutTangent(
        RailNetworkGraph graph, int edgeIdx, int nodeIdx, bool isBackwardWalk, out double outE, out double outN)
    {
        ref readonly RailEdge edge = ref graph.GetEdge(edgeIdx);
        bool atStart = (int)edge.StartNodeIndex == nodeIdx;
        graph.SampleEdge(edgeIdx, atStart ? 0.0 : edge.LengthM, out RailEdgeSample s);
        outE = atStart ? -s.TangentEast : s.TangentEast;
        outN = atStart ? -s.TangentNorth : s.TangentNorth;
        _ = isBackwardWalk;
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
                bool fwd;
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
                else
                {
                    fwd = true;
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

    private static string[] BuildMovingConsistCars(GroundVehicleCatalog catalog, bool isEngland, int variant)
    {
        string? loco;
        string? tender = PickFirst(catalog, "tender_br52", "drg_tender_2_2_t26");
        string? box = PickFirst(catalog, "boxcar_g10");
        string? tank = PickFirst(catalog, "tanker_zas", "tankcar_zas");
        string? flat = PickFirst(catalog, "flatbed_ssys");
        string? flak = PickFirst(catalog, "flak_flatcar_20mm", "flak_flatcar");
        string? coach = PickFirst(catalog, "coach_drg");
        string? ammo = PickFirst(catalog, "ammo_wagon_de", "boxcar_g10");
        string? gun = PickFirst(catalog, "armoured_gun_car_bp42", "armored_gun_car");

        string?[] raw;
        if (isEngland)
        {
            switch (variant % 4)
            {
                case 0:
                    loco = PickFirst(catalog, "usatc_s160", "shunter_steam", "br52_kriegslok");
                    raw = new[] { loco, tender, box, flat, tank, box, flat, box };
                    break;
                case 1:
                    loco = PickFirst(catalog, "usatc_s160", "br01_express", "br52_kriegslok");
                    raw = new[] { loco, tender, coach, coach, coach, coach, box };
                    break;
                case 2:
                    loco = PickFirst(catalog, "shunter_steam", "usatc_s160", "br52_kriegslok");
                    raw = new[] { loco, box, flat, tank, box, flat, box };
                    break;
                default:
                    loco = PickFirst(catalog, "usatc_s160", "shunter_steam", "br52_kriegslok");
                    raw = new[] { loco, tender, tank, tank, box, flat, tank };
                    break;
            }
        }
        else
        {
            switch (variant % 4)
            {
                case 0:
                    loco = PickFirst(catalog, "br52_kriegslok", "br01_express");
                    raw = new[] { loco, tender, box, tank, flat, box, flak, tank, box };
                    break;
                case 1:
                    loco = PickFirst(catalog, "br01_express", "br52_kriegslok");
                    raw = new[] { loco, tender, coach, coach, coach, coach, flak };
                    break;
                case 2:
                    loco = PickFirst(catalog, "armoured_loco_bp42", "br52_kriegslok");
                    raw = new[] { loco, tender, gun, flat, ammo, tank, box, gun };
                    break;
                default:
                    loco = PickFirst(catalog, "br52_kriegslok", "br01_express");
                    raw = new[] { loco, tender, tank, tank, ammo, flak, box, flat };
                    break;
            }
        }

        return CompactIds(raw);
    }

    private static string[] BuildParkedConsistCars(GroundVehicleCatalog catalog, bool isEngland, int variant, double maxTrackLenM)
    {
        string? tender = PickFirst(catalog, "tender_br52", "drg_tender_2_2_t26");
        string? box = PickFirst(catalog, "boxcar_g10");
        string? tank = PickFirst(catalog, "tanker_zas", "tankcar_zas");
        string? flat = PickFirst(catalog, "flatbed_ssys");
        string? coach = PickFirst(catalog, "coach_drg");

        string?[] raw = isEngland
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
            if (catalog.TryGetIndex(ids[i], out _))
            {
                return ids[i];
            }
        }

        return null;
    }

    private static string[] CompactIds(string?[] ids)
    {
        var list = new List<string>(ids.Length);
        for (int i = 0; i < ids.Length; i++)
        {
            if (!string.IsNullOrEmpty(ids[i]))
            {
                list.Add(ids[i]!);
            }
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
}
