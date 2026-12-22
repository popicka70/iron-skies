using System;
using System.Collections.Generic;
using Godot;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Traffic;
using IronSkies.FlightModel.Vehicles;
using IronSkies.FlightModel.World;
using IronSkies.Game.World;

namespace IronSkies.Game;

public partial class Main : Node3D
{
    private const int MaxDestinationHubs = 1024;
    private const double NearRoadHubRadiusM = 28_000.0;
    private const double NearRoadSpawnRadiusM = 7_200.0;

    private void BuildDestinationHubIndex(double focusE, double focusN, MissionDate date, GlobeNavigation nav)
    {
        if (_groundRailRouteTable is null || _lwCatalogs is null)
        {
            return;
        }

        double rSq = GroundTrafficZoneRadiusM * GroundTrafficZoneRadiusM;
        uint nextHubId = 1u;
        double portDeltaE = SharedMaritimeOriginEastM - _heightmap.Meta.Origin.Easting;
        double portDeltaN = SharedMaritimeOriginNorthM - _heightmap.Meta.Origin.Northing;

        void TryAddHub(TrafficHubKind kind, double eM, double nM, string name, int railNodeOverride = -1)
        {
            if (_groundRailRouteTable.HubCount >= MaxDestinationHubs)
            {
                return;
            }

            double de = eM - focusE;
            double dn = nM - focusN;
            if (de * de + dn * dn > rSq)
            {
                return;
            }

            GlobeGeodesy.Geodetic geo = nav.FromGrid(new Vec3(eM, nM, 0.0));
            double latDeg = geo.Latitude * (180.0 / Math.PI);
            double lonDeg = geo.Longitude * (180.0 / Math.PI);
            TrafficFaction fac = _lwCatalogs.Frontlines.ResolveFaction(date, lonDeg, latDeg);
            int roadNode = _roadPlanner is not null ? _roadPlanner.FindNearestNode(eM, nM, 4_500.0) : -1;
            int railNode = railNodeOverride >= 0
                ? railNodeOverride
                : (_railGraph is not null && _railGraph.NodeCount > 0
                    ? _railGraph.FindNearestNode(eM, nM, 1435, 3_500.0)
                    : -1);
            _groundRailRouteTable.AddHub(new TrafficHub(nextHubId++, kind, fac, eM, nM, roadNode, railNode, name));
        }

        // 1. Active WW2 airfields (closest first so local aprons & road networks always get hubs).
        AirfieldPlacementSpec[] airfields = Airfield.RegisteredAirfields;
        var nearAirfields = new List<(int Index, double DistSq)>(128);
        for (int i = 0; i < airfields.Length; i++)
        {
            double de = airfields[i].CenterEast - focusE;
            double dn = airfields[i].CenterNorth - focusN;
            double dSq = de * de + dn * dn;
            if (dSq <= rSq)
            {
                nearAirfields.Add((i, dSq));
            }
        }
        nearAirfields.Sort((a, b) => a.DistSq.CompareTo(b.DistSq));
        for (int i = 0; i < nearAirfields.Count && _groundRailRouteTable.HubCount < MaxDestinationHubs; i++)
        {
            AirfieldPlacementSpec af = airfields[nearAirfields[i].Index];
            TryAddHub(TrafficHubKind.Airfield, af.CenterEast, af.CenterNorth, af.Id);
        }

        // 2. Cities/towns from start_locations.json.
        IReadOnlyList<StartLocationEntry> starts = TheatreCatalog.StartLocations;
        for (int i = 0; i < starts.Count && _groundRailRouteTable.HubCount < MaxDestinationHubs; i++)
        {
            if (starts[i].Kind != StartLocationKind.City) continue;
            Vec3 p = nav.ToGrid(GlobeGeodesy.Geodetic.FromDegrees(starts[i].Latitude, starts[i].Longitude));
            TryAddHub(TrafficHubKind.Town, p.X, p.Y, starts[i].Label);
        }

        // 3. Maritime ports (rebased from shared UTM 30N origin to active theatre origin).
        var seenHarbours = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        for (int i = 0; i < _lwCatalogs.Ports.Count && _groundRailRouteTable.HubCount < MaxDestinationHubs; i++)
        {
            ref readonly MaritimePort port = ref _lwCatalogs.Ports.GetPort(i);
            if (!_lwCatalogs.Ports.IsPortActive(i, date) || !seenHarbours.Add(port.Name)) continue;
            TryAddHub(TrafficHubKind.Port, port.EastMeters + portDeltaE, port.NorthMeters + portDeltaN, port.Name);
        }
        for (int i = 0; i < _lwCatalogs.MaritimeBerths.Count && _groundRailRouteTable.HubCount < MaxDestinationHubs; i++)
        {
            ref readonly MaritimeBerth b = ref _lwCatalogs.MaritimeBerths.GetBerth(i);
            if (!seenHarbours.Add(b.Harbour)) continue;
            TryAddHub(TrafficHubKind.Port, b.EastMeters + portDeltaE, b.NorthMeters + portDeltaN, b.Harbour);
        }

        // 4. Strategic depots/facilities.
        ReadOnlySpan<StrategicFacilitySpec> facs = _lwCatalogs.StrategicFacilities.Facilities;
        for (int i = 0; i < facs.Length && _groundRailRouteTable.HubCount < MaxDestinationHubs; i++)
        {
            Vec3 p = nav.ToGrid(GlobeGeodesy.Geodetic.FromDegrees(facs[i].Latitude, facs[i].Longitude));
            TryAddHub(TrafficHubKind.Depot, p.X, p.Y, facs[i].Slug);
        }

        // 5. Railway stations & yards from ISRN (near-spawn first, then evenly strided across 300 km).
        if (_railGraph is not null && _groundRailRouteTable.HubCount < MaxDestinationHubs)
        {
            ReadOnlySpan<RailYardRecord> yards = _railGraph.Yards;
            var candYards = new List<(int Index, double DistSq)>(Math.Min(yards.Length, 1024));
            for (int i = 0; i < yards.Length; i++)
            {
                double de = yards[i].EastM - focusE;
                double dn = yards[i].NorthM - focusN;
                double dSq = de * de + dn * dn;
                if (dSq <= rSq)
                {
                    candYards.Add((i, dSq));
                }
            }
            candYards.Sort((a, b) => a.DistSq.CompareTo(b.DistSq));

            int remaining = MaxDestinationHubs - _groundRailRouteTable.HubCount;
            int nearCap = Math.Min(candYards.Count, Math.Min(remaining, 128));
            for (int i = 0; i < nearCap && _groundRailRouteTable.HubCount < MaxDestinationHubs; i++)
            {
                ref readonly RailYardRecord y = ref yards[candYards[i].Index];
                TrafficHubKind k = y.Kind == RailYardKind.PortTerminal
                    ? TrafficHubKind.Port
                    : (y.Kind == RailYardKind.Depot ? TrafficHubKind.Depot : TrafficHubKind.Station);
                TryAddHub(k, y.EastM, y.NorthM, y.Name, (int)y.AnchorNodeIndex);
            }

            int restCount = candYards.Count - nearCap;
            int slotsLeft = MaxDestinationHubs - _groundRailRouteTable.HubCount;
            if (restCount > 0 && slotsLeft > 0)
            {
                int stride = Math.Max(1, restCount / slotsLeft);
                for (int i = nearCap; i < candYards.Count && _groundRailRouteTable.HubCount < MaxDestinationHubs; i += stride)
                {
                    ref readonly RailYardRecord y = ref yards[candYards[i].Index];
                    TrafficHubKind k = y.Kind == RailYardKind.PortTerminal
                        ? TrafficHubKind.Port
                        : (y.Kind == RailYardKind.Depot ? TrafficHubKind.Depot : TrafficHubKind.Station);
                    TryAddHub(k, y.EastM, y.NorthM, y.Name, (int)y.AnchorNodeIndex);
                }
            }
        }
    }

    private void SeedMovingRoadTraffic(
        double focusE,
        double focusN,
        MissionDate date,
        GlobeNavigation nav,
        out int spawnedCount)
    {
        spawnedCount = 0;
        if (_trafficDirector is null || _groundRailRouteTable is null || _roadGraph is null || _roadPlanner is null || _lwCatalogs is null)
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
        int targetRoutes = (int)Math.Round(72 * densityScale);
        if (targetRoutes <= 0)
        {
            return;
        }

        var rng = new DeterministicRandom(0x524F_4144_3030_0072UL ^ (ulong)(uint)date.Packed);
        var roadHubs = new List<int>(_groundRailRouteTable.HubCount);
        var nearHubs = new List<(int HubIdx, double DistSq)>(64);
        double nearHubRSq = NearRoadHubRadiusM * NearRoadHubRadiusM;
        for (int i = 0; i < _groundRailRouteTable.HubCount; i++)
        {
            ref readonly TrafficHub hub = ref _groundRailRouteTable.GetHub(i);
            if (hub.RoadNodeIndex < 0) continue;
            roadHubs.Add(i);
            double de = hub.EastM - focusE;
            double dn = hub.NorthM - focusN;
            double dSq = de * de + dn * dn;
            if (dSq <= nearHubRSq)
            {
                nearHubs.Add((i, dSq));
            }
        }
        nearHubs.Sort((a, b) => a.DistSq.CompareTo(b.DistSq));

        ulong nextActorId = 200_000UL;
        int routesCreated = 0;
        int nearMovingRoutes = 0;
        int nearTargetRoutes = Math.Max(8, targetRoutes / 4);

        // 1. Plan hub-to-hub routes (biasing ~25% near player spawn so live Tier-0 convoys appear immediately).
        for (int attempt = 0; attempt < targetRoutes * 5 && routesCreated < targetRoutes && roadHubs.Count >= 2; attempt++)
        {
            if (_roadActorCount >= MaxRoadMeta - 4 || _trafficDirector.ActorCount >= _trafficDirector.MaxActors - 4)
            {
                break;
            }

            bool wantNear = nearMovingRoutes < nearTargetRoutes && nearHubs.Count >= 1;
            int hA = wantNear
                ? nearHubs[(int)(rng.NextUInt64() % (ulong)Math.Min(nearHubs.Count, 24))].HubIdx
                : roadHubs[(int)(rng.NextUInt64() % (ulong)roadHubs.Count)];
            int hB = roadHubs[(int)(rng.NextUInt64() % (ulong)roadHubs.Count)];
            if (hA == hB) continue;

            ref readonly TrafficHub hubA = ref _groundRailRouteTable.GetHub(hA);
            ref readonly TrafficHub hubB = ref _groundRailRouteTable.GetHub(hB);
            if (hubA.RoadNodeIndex == hubB.RoadNodeIndex) continue;
            if (hubA.Faction != hubB.Faction && hubA.Faction != TrafficFaction.Neutral && hubB.Faction != TrafficFaction.Neutral)
            {
                continue;
            }

            double dSq = (hubA.EastM - hubB.EastM) * (hubA.EastM - hubB.EastM)
                + (hubA.NorthM - hubB.NorthM) * (hubA.NorthM - hubB.NorthM);
            double maxPairDist = wantNear ? 65_000.0 : 160_000.0;
            if (dSq < 3_500.0 * 3_500.0 || dSq > maxPairDist * maxPairDist)
            {
                continue;
            }

            if (!_roadPlanner.TryFindRoute(
                    hubA.RoadNodeIndex, hubB.RoadNodeIndex, _sessionDestructionState, allowDisused: false,
                    _roadAStarEdgesScratch, _roadAStarFwdScratch, out int edgeCnt, out double totalLen, maxExpansions: 24_000)
                || edgeCnt < 1 || totalLen < 1_500.0)
            {
                continue;
            }

            int routeIdx = _groundRailRouteTable.RegisterRoadRoute(
                _roadGraph,
                _roadAStarEdgesScratch.AsSpan(0, edgeCnt),
                _roadAStarFwdScratch.AsSpan(0, edgeCnt),
                hA,
                hB,
                loopShuttle: true);
            if (routeIdx < 0)
            {
                break;
            }

            TrafficFaction fac = hubA.Faction != TrafficFaction.Neutral ? hubA.Faction : hubB.Faction;
            int convoySize = (routesCreated % 3 == 0) ? 3 : ((routesCreated % 3 == 1) ? 2 : 1);
            double baseProg = totalLen * (0.15 + 0.70 * rng.NextDouble());
            bool landedNear = false;
            if (wantNear)
            {
                double closestProg = FindClosestRoadRouteProgress(
                    _roadGraph, _roadAStarEdgesScratch, edgeCnt, focusE, focusN, out double closestDistSq);
                if (closestDistSq <= NearRoadSpawnRadiusM * NearRoadSpawnRadiusM)
                {
                    double jitter = (rng.NextDouble() - 0.5) * 1_600.0;
                    baseProg = DeterministicMath.Clamp(closestProg + jitter, 140.0, totalLen - 140.0);
                    landedNear = true;
                }
            }

            bool rev = (routesCreated & 1) == 1;
            double speedMs = convoySize == 1 ? 13.5 : 10.5;
            double dwellSec = 45.0 + (routesCreated % 4) * 20.0;

            for (int v = 0; v < convoySize; v++)
            {
                if (_roadActorCount >= MaxRoadMeta || _trafficDirector.ActorCount >= _trafficDirector.MaxActors) break;
                string archId = PickRoadArchetype(_lwCatalogs.Vehicles, fac, date, convoySize == 1, v, routesCreated);
                if (string.IsNullOrEmpty(archId)) continue;

                double prog = DeterministicMath.Clamp(baseProg + (rev ? v * 35.0 : -v * 35.0), 10.0, totalLen - 10.0);
                if (RegisterMovingRoadActor(nextActorId++, routeIdx, archId, fac, prog, speedMs, dwellSec, rev, rng.NextUInt64()))
                {
                    spawnedCount++;
                }
            }

            if (landedNear)
            {
                nearMovingRoutes++;
            }
            routesCreated++;
        }

        // 2. Guaranteed near-spawn local road convoy pass if hub-to-hub routes did not place enough moving traffic within 7 km.
        if (nearMovingRoutes < 6 && _roadGraph.EdgeCount > 0)
        {
            SeedNearSpawnRoadCorridors(
                focusE, focusN, date, nav, ref rng, ref nextActorId, ref routesCreated, ref nearMovingRoutes, ref spawnedCount);
        }

        // 3. Fallback corridor seeding across 300 km if hub-to-hub routes were sparse.
        if (routesCreated < targetRoutes / 2 && _roadGraph.EdgeCount > 0)
        {
            int stride = Math.Max(1, _roadGraph.EdgeCount / Math.Max(1, targetRoutes * 2));
            for (int e = 0; e < _roadGraph.EdgeCount && routesCreated < targetRoutes; e += stride)
            {
                if (_roadActorCount >= MaxRoadMeta - 2 || _trafficDirector.ActorCount >= _trafficDirector.MaxActors - 2) break;
                ref readonly RoadEdge edge = ref _roadGraph.GetEdge(e);
                if (edge.LengthMeters < 400.0 || (edge.Flags & RoadEdgeFlags.Disused) != 0) continue;

                _roadGraph.SampleEdge(e, edge.LengthMeters * 0.5, out double me, out double mn, out _);
                double dSq = (me - focusE) * (me - focusE) + (mn - focusN) * (mn - focusN);
                if (dSq > GroundTrafficZoneRadiusM * GroundTrafficZoneRadiusM) continue;

                _roadAStarEdgesScratch[0] = e;
                _roadAStarFwdScratch[0] = true;
                int routeIdx = _groundRailRouteTable.RegisterRoadRoute(
                    _roadGraph, _roadAStarEdgesScratch.AsSpan(0, 1), _roadAStarFwdScratch.AsSpan(0, 1), -1, -1, loopShuttle: true);
                if (routeIdx < 0) break;

                GlobeGeodesy.Geodetic geo = nav.FromGrid(new Vec3(me, mn, 0.0));
                TrafficFaction fac = _lwCatalogs.Frontlines.ResolveFaction(
                    date, geo.Longitude * (180.0 / Math.PI), geo.Latitude * (180.0 / Math.PI));
                string archId = PickRoadArchetype(_lwCatalogs.Vehicles, fac, date, civilianSingle: (routesCreated & 1) == 0, 0, routesCreated);
                if (RegisterMovingRoadActor(nextActorId++, routeIdx, archId, fac, edge.LengthMeters * 0.4, 11.0, 35.0, false, rng.NextUInt64()))
                {
                    spawnedCount++;
                    routesCreated++;
                }
            }
        }
    }

    private void SeedNearSpawnRoadCorridors(
        double focusE,
        double focusN,
        MissionDate date,
        GlobeNavigation nav,
        ref DeterministicRandom rng,
        ref ulong nextActorId,
        ref int routesCreated,
        ref int nearMovingRoutes,
        ref int spawnedCount)
    {
        if (_roadGraph is null || _roadPlanner is null || _groundRailRouteTable is null || _trafficDirector is null || _lwCatalogs is null)
        {
            return;
        }

        double nearRSq = NearRoadSpawnRadiusM * NearRoadSpawnRadiusM;
        var nearNodes = new List<(int NodeIdx, double DistSq)>(32);
        // Probe radial rings 0.5..6.5 km around focus using the O(1) spatial grid.
        for (int ring = 0; ring < 16; ring++)
        {
            double ang = ring * (2.0 * Math.PI / 16.0);
            double rad = 1_200.0 + (ring % 4) * 1_600.0;
            double qe = focusE + Math.Cos(ang) * rad;
            double qn = focusN + Math.Sin(ang) * rad;
            int nIdx = _roadPlanner.FindNearestNode(qe, qn, 2_500.0);
            if (nIdx < 0) continue;

            ref readonly RoadNode rn = ref _roadGraph.GetNode(nIdx);
            double de = rn.EastMeters - focusE;
            double dn = rn.NorthMeters - focusN;
            double dSq = de * de + dn * dn;
            if (dSq > nearRSq) continue;

            bool dup = false;
            for (int k = 0; k < nearNodes.Count; k++)
            {
                if (nearNodes[k].NodeIdx == nIdx) { dup = true; break; }
            }
            if (!dup)
            {
                nearNodes.Add((nIdx, dSq));
            }
        }

        nearNodes.Sort((a, b) => a.DistSq.CompareTo(b.DistSq));
        for (int i = 0; i < nearNodes.Count && nearMovingRoutes < 6; i++)
        {
            if (_roadActorCount >= MaxRoadMeta - 4 || _trafficDirector.ActorCount >= _trafficDirector.MaxActors - 4) break;
            int startNode = nearNodes[i].NodeIdx;
            ref readonly RoadNode sn = ref _roadGraph.GetNode(startNode);
            double goalAng = i * 1.15 + 0.4;
            int goalNode = _roadPlanner.FindNearestNode(
                sn.EastMeters + Math.Cos(goalAng) * 9_500.0,
                sn.NorthMeters + Math.Sin(goalAng) * 9_500.0,
                4_500.0);
            if (goalNode < 0 || goalNode == startNode) continue;

            if (!_roadPlanner.TryFindRoute(
                    startNode, goalNode, _sessionDestructionState, allowDisused: false,
                    _roadAStarEdgesScratch, _roadAStarFwdScratch, out int edgeCnt, out double totalLen, maxExpansions: 16_000)
                || edgeCnt < 1 || totalLen < 1_000.0)
            {
                continue;
            }

            int routeIdx = _groundRailRouteTable.RegisterRoadRoute(
                _roadGraph,
                _roadAStarEdgesScratch.AsSpan(0, edgeCnt),
                _roadAStarFwdScratch.AsSpan(0, edgeCnt),
                -1,
                -1,
                loopShuttle: true);
            if (routeIdx < 0) break;

            double closestProg = FindClosestRoadRouteProgress(
                _roadGraph, _roadAStarEdgesScratch, edgeCnt, focusE, focusN, out _);
            double baseProg = DeterministicMath.Clamp(closestProg, 120.0, totalLen - 120.0);
            GlobeGeodesy.Geodetic geo = nav.FromGrid(new Vec3(sn.EastMeters, sn.NorthMeters, 0.0));
            TrafficFaction fac = _lwCatalogs.Frontlines.ResolveFaction(
                date, geo.Longitude * (180.0 / Math.PI), geo.Latitude * (180.0 / Math.PI));

            int convoySize = (nearMovingRoutes % 2 == 0) ? 3 : 2;
            bool rev = (nearMovingRoutes & 1) == 1;
            for (int v = 0; v < convoySize; v++)
            {
                if (_roadActorCount >= MaxRoadMeta || _trafficDirector.ActorCount >= _trafficDirector.MaxActors) break;
                string archId = PickRoadArchetype(_lwCatalogs.Vehicles, fac, date, civilianSingle: false, v, routesCreated);
                if (string.IsNullOrEmpty(archId)) continue;
                double prog = DeterministicMath.Clamp(baseProg + (rev ? v * 32.0 : -v * 32.0), 10.0, totalLen - 10.0);
                if (RegisterMovingRoadActor(nextActorId++, routeIdx, archId, fac, prog, 10.5, 45.0, rev, rng.NextUInt64()))
                {
                    spawnedCount++;
                }
            }

            nearMovingRoutes++;
            routesCreated++;
        }
    }

    private static double FindClosestRoadRouteProgress(
        RoadNetworkGraph graph,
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
            ref readonly RoadEdge e = ref graph.GetEdge(eIdx);
            double len = e.LengthMeters;
            graph.SampleEdge(eIdx, len * 0.5, out double me, out double mn, out _);
            double de = me - focusE;
            double dn = mn - focusN;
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

    private int BuildDrapedSimRoute(
        int macroRouteIdx,
        double focusProgressM,
        bool reverse,
        out double windowStartM,
        out double windowEndM)
    {
        windowStartM = 0.0;
        windowEndM = 0.0;
        if (_groundVehicles is null || _groundRailRouteTable is null || _roadGraph is null)
        {
            return -1;
        }

        int edgeCnt = _groundRailRouteTable.CopyRouteEdges(macroRouteIdx, _roadAStarEdgesScratch, _roadAStarFwdScratch);
        if (edgeCnt <= 0)
        {
            return -1;
        }

        // Identify the contiguous forward-order edge slice overlapping [focusProgressM - 14 km, focusProgressM + 14 km].
        double minS = Math.Max(0.0, focusProgressM - RoadTier0WindowHalfM);
        double maxS = focusProgressM + RoadTier0WindowHalfM;
        int firstEdge = -1;
        int lastEdge = -1;
        double cumS = 0.0;
        for (int i = 0; i < edgeCnt; i++)
        {
            double edgeLen = _roadGraph.GetEdge(_roadAStarEdgesScratch[i]).LengthMeters;
            bool inWindow = (cumS + edgeLen >= minS && cumS <= maxS) || edgeCnt <= 4;
            if (inWindow)
            {
                if (firstEdge < 0)
                {
                    firstEdge = i;
                    windowStartM = cumS;
                }
                lastEdge = i;
                windowEndM = cumS + edgeLen;
            }
            cumS += edgeLen;
        }

        if (firstEdge < 0 || lastEdge < firstEdge)
        {
            firstEdge = 0;
            lastEdge = edgeCnt - 1;
            windowStartM = 0.0;
            windowEndM = cumS;
        }

        _roadDrapeScratch.Clear();
        int step = reverse ? -1 : 1;
        int startIdx = reverse ? lastEdge : firstEdge;
        int endIdx = reverse ? firstEdge - 1 : lastEdge + 1;

        for (int i = startIdx; i != endIdx; i += step)
        {
            int eIdx = _roadAStarEdgesScratch[i];
            bool fwd = _roadAStarFwdScratch[i] ^ reverse;
            ref readonly RoadEdge edge = ref _roadGraph.GetEdge(eIdx);
            int vStart = (int)edge.VertexStart;
            int vCount = edge.VertexCount;
            if (vCount < 2) continue;

            double widthM = Math.Max(4.0, edge.WidthCm * 0.01);
            double speedLimit = RoadRoutePlanner.SpeedLimitForClass(edge.RoadClass);
            if (edge.BridgeStructureId != 0UL)
            {
                RoadVertex a = _roadGraph.GetVertex(fwd ? vStart : vStart + vCount - 1);
                RoadVertex b = _roadGraph.GetVertex(fwd ? vStart + vCount - 1 : vStart);
                _roadDrapeScratch.Add(new RoadEdgeSpan(
                    edge.EdgeId, a.EastMeters, a.NorthMeters, b.EastMeters, b.NorthMeters, speedLimit, edge.BridgeStructureId));
                continue;
            }

            var relPts = new float[vCount * 2];
            RoadVertex originV = _roadGraph.GetVertex(fwd ? vStart : vStart + vCount - 1);
            for (int k = 0; k < vCount; k++)
            {
                RoadVertex rv = _roadGraph.GetVertex(fwd ? vStart + k : vStart + vCount - 1 - k);
                relPts[k * 2] = (float)(rv.EastMeters - originV.EastMeters);
                relPts[k * 2 + 1] = (float)(rv.NorthMeters - originV.NorthMeters);
            }

            StructureCell.LineKind lk = edge.RoadClass switch
            {
                RoadClass.Primary => StructureCell.LineKind.Primary,
                RoadClass.Secondary => StructureCell.LineKind.Secondary,
                _ => StructureCell.LineKind.Tertiary,
            };
            RoadRoute.Append(
                _roadDrapeScratch, _heightmap, relPts, originV.EastMeters, originV.NorthMeters,
                widthM, StructureNetwork.Lift(lk), speedLimit);
        }

        if (_roadDrapeScratch.Count == 0)
        {
            return -1;
        }

        return _groundVehicles.RegisterRoute(_roadDrapeScratch.ToArray(), loopShuttle: true);
    }
}
