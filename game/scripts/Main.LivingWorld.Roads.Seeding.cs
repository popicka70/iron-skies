using System;
using System.Collections.Generic;
using System.Threading.Tasks;
using Godot;
using IronSkies.FlightModel.Aircraft;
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
    private const double NearRoadHubRadiusM = 24_000.0;
    private const double MidRoadHubRadiusM = 85_000.0;
    private const double NearRoadSpawnRadiusM = 13_500.0;
    private const int RoadCorridorMaxEdges = 128;
    private readonly List<int> _roadDestCandScratch = new(128);
    private readonly List<(int MetaIdx, double DistSq)> _topUpRecycleScratch = new(64);
    private readonly List<(double EastM, double NorthM)> _convoyAnchorScratch = new(64);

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
            if (!GlobeGeodesy.IsWithinProjection(starts[i].Latitude, starts[i].Longitude)) continue;
            Vec3 p = nav.ToGrid(GlobeGeodesy.Geodetic.FromDegrees(starts[i].Latitude, starts[i].Longitude));
            TryAddHub(TrafficHubKind.Town, p.X, p.Y, starts[i].Label);
        }

        // 3. Maritime ports (rebased from shared UTM 30N origin to active theatre origin).
        if (!TheatreCatalog.IsGlobeNativeTheatre(TheatreCatalog.Resolve(_theatreRequest)))
        {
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
        }

        // 4. Strategic depots/facilities.
        ReadOnlySpan<StrategicFacilitySpec> facs = _lwCatalogs.StrategicFacilities.Facilities;
        for (int i = 0; i < facs.Length && _groundRailRouteTable.HubCount < MaxDestinationHubs; i++)
        {
            if (!GlobeGeodesy.IsWithinProjection(facs[i].Latitude, facs[i].Longitude)) continue;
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
        if (densityScale <= 0.0)
        {
            return;
        }

        int nearTargetVehicles = Math.Max(20, (int)Math.Round(52 * densityScale));
        int midTargetVehicles = Math.Max(30, (int)Math.Round(84 * densityScale));
        int farTargetVehicles = Math.Max(30, (int)Math.Round(84 * densityScale));

        var rng = new DeterministicRandom(0x524F_4144_3030_0072UL ^ (ulong)(uint)date.Packed);
        var allRoadHubs = new List<int>(_groundRailRouteTable.HubCount);
        var nearHubs = new List<int>(64);
        var midHubs = new List<int>(192);
        var farHubs = new List<int>(256);
        double nearHubRSq = NearRoadHubRadiusM * NearRoadHubRadiusM;
        double midHubRSq = MidRoadHubRadiusM * MidRoadHubRadiusM;

        for (int i = 0; i < _groundRailRouteTable.HubCount; i++)
        {
            ref readonly TrafficHub hub = ref _groundRailRouteTable.GetHub(i);
            if (hub.RoadNodeIndex < 0) continue;
            allRoadHubs.Add(i);
            double de = hub.EastM - focusE;
            double dn = hub.NorthM - focusN;
            double dSq = de * de + dn * dn;
            if (dSq <= nearHubRSq) nearHubs.Add(i);
            else if (dSq <= midHubRSq) midHubs.Add(i);
            else farHubs.Add(i);
        }

        ulong nextActorId = 200_000UL;
        int routesCreated = 0;
        var claimedNearEdges = new HashSet<int>(512);
        _convoyAnchorScratch.Clear();

        // Ring 1 (<= 18 km): dense local convoys around player spawn (hub-to-hub first, then guaranteed multi-edge corridors).
        int nearVehicles = 0;
        SeedHubRingRoutes(
            nearHubs, allRoadHubs, focusE, focusN, date, ref rng, ref nextActorId, ref routesCreated,
            minPairDistM: 3_000.0, maxPairDistM: 48_000.0, anchorNearFocus: true,
            targetVehicles: Math.Max(12, nearTargetVehicles / 2), maxAttempts: 24,
            claimedNearEdges, ref nearVehicles, ref spawnedCount);
        if (nearVehicles < nearTargetVehicles && _roadGraph.EdgeCount > 0)
        {
            SeedRoadCorridorsInRing(
                focusE, focusN, 900.0, NearRoadSpawnRadiusM, probeCount: 36,
                minCorridorM: 2_200.0, targetCorridorM: 8_500.0,
                date, nav, ref rng, ref nextActorId, ref routesCreated,
                targetVehicles: nearTargetVehicles, claimedNearEdges, ref nearVehicles, ref spawnedCount);
        }

        // Ring 2 (18..80 km): regional mid-ring convoys along flight corridors out from spawn.
        int midVehicles = 0;
        SeedHubRingRoutes(
            midHubs.Count > 0 ? midHubs : allRoadHubs, allRoadHubs, focusE, focusN, date, ref rng, ref nextActorId, ref routesCreated,
            minPairDistM: 5_000.0, maxPairDistM: 85_000.0, anchorNearFocus: false,
            targetVehicles: midTargetVehicles, maxAttempts: 44,
            claimedEdges: null, ref midVehicles, ref spawnedCount);
        if (midVehicles < midTargetVehicles && _roadGraph.EdgeCount > 0)
        {
            SeedRoadCorridorsInRing(
                focusE, focusN, 17_500.0, 78_000.0, probeCount: 36,
                minCorridorM: 2_800.0, targetCorridorM: 10_500.0,
                date, nav, ref rng, ref nextActorId, ref routesCreated,
                targetVehicles: midTargetVehicles, claimedEdges: null, ref midVehicles, ref spawnedCount);
        }

        // Ring 3 (80..300 km): continental background convoys across the full 300 km zone.
        int farVehicles = 0;
        SeedHubRingRoutes(
            farHubs.Count > 0 ? farHubs : allRoadHubs, allRoadHubs, focusE, focusN, date, ref rng, ref nextActorId, ref routesCreated,
            minPairDistM: 8_000.0, maxPairDistM: 160_000.0, anchorNearFocus: false,
            targetVehicles: farTargetVehicles, maxAttempts: 44,
            claimedEdges: null, ref farVehicles, ref spawnedCount);
        if (farVehicles < farTargetVehicles && _roadGraph.EdgeCount > 0)
        {
            SeedGraphStridedCorridors(
                focusE, focusN, 78_000.0, GroundTrafficZoneRadiusM - 10_000.0,
                date, nav, ref rng, ref nextActorId, ref routesCreated,
                targetVehicles: farTargetVehicles, ref farVehicles, ref spawnedCount);
        }
    }

    private void SeedHubRingRoutes(
        List<int> originHubs,
        List<int> allRoadHubs,
        double focusE,
        double focusN,
        MissionDate date,
        ref DeterministicRandom rng,
        ref ulong nextActorId,
        ref int routesCreated,
        double minPairDistM,
        double maxPairDistM,
        bool anchorNearFocus,
        int targetVehicles,
        int maxAttempts,
        HashSet<int>? claimedEdges,
        ref int ringVehicles,
        ref int spawnedCount)
    {
        if (_roadPlanner is null || _roadGraph is null || _groundRailRouteTable is null || _trafficDirector is null || _lwCatalogs is null
            || originHubs.Count == 0 || allRoadHubs.Count < 2)
        {
            return;
        }

        double minDSq = minPairDistM * minPairDistM;
        double maxDSq = maxPairDistM * maxPairDistM;

        for (int attempt = 0; attempt < maxAttempts && ringVehicles < targetVehicles; attempt++)
        {
            if (_roadActorCount >= MaxRoadMeta - 6
                || (_recyclableMovingRoadSlots.Count == 0 && _trafficDirector.ActorCount >= _trafficDirector.MaxActors - 6))
            {
                break;
            }

            int hA = originHubs[(int)(rng.NextUInt64() % (ulong)originHubs.Count)];
            ref readonly TrafficHub hubA = ref _groundRailRouteTable.GetHub(hA);
            int hB = PickCompatibleDestHub(hA, in hubA, allRoadHubs, minDSq, maxDSq, ref rng, out bool civilianFallback);
            if (hB < 0)
            {
                continue;
            }

            ref readonly TrafficHub hubB = ref _groundRailRouteTable.GetHub(hB);
            if (!_roadPlanner.TryFindRoute(
                    hubA.RoadNodeIndex, hubB.RoadNodeIndex, _sessionDestructionState, allowDisused: false,
                    _roadAStarEdgesScratch, _roadAStarFwdScratch, out int edgeCnt, out double totalLen, maxExpansions: 12_000)
                || edgeCnt < 1 || totalLen < 1_800.0)
            {
                continue;
            }

            int routeIdx = _groundRailRouteTable.RegisterOrReuseRoadRoute(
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

            TrafficFaction fac = civilianFallback
                ? TrafficFaction.Neutral
                : (hubA.Faction != TrafficFaction.Neutral ? hubA.Faction : hubB.Faction);
            int convoySize = civilianFallback ? ((routesCreated & 1) == 0 ? 2 : 1) : PickConvoySize(routesCreated);
            double baseProg = totalLen * (0.15 + 0.70 * rng.NextDouble());
            if (anchorNearFocus)
            {
                double closestProg = FindClosestRoadRouteProgress(
                    _roadGraph, _roadAStarEdgesScratch, edgeCnt, focusE, focusN, out double closestDistSq);
                if (closestDistSq <= NearRoadSpawnRadiusM * NearRoadSpawnRadiusM)
                {
                    double jitter = (rng.NextDouble() - 0.5) * 3_600.0;
                    baseProg = DeterministicMath.Clamp(closestProg + jitter, 180.0, Math.Max(180.0, totalLen - 180.0));
                }
            }

            int added = SpawnRoadConvoyOnRoute(
                routeIdx, totalLen, baseProg, fac, convoySize, date,
                routesCreated, ref rng, ref nextActorId);
            if (added > 0)
            {
                if (claimedEdges is not null)
                {
                    for (int e = 0; e < edgeCnt; e++) claimedEdges.Add(_roadAStarEdgesScratch[e]);
                    _groundRailRouteTable.SampleRoutePose(routeIdx, baseProg, false, _roadGraph, null, out double ae, out double an, out _, out _);
                    _convoyAnchorScratch.Add((ae, an));
                }
                ringVehicles += added;
                spawnedCount += added;
                routesCreated++;
            }
        }
    }

    private int PickCompatibleDestHub(
        int hA,
        in TrafficHub hubA,
        List<int> allRoadHubs,
        double minDSq,
        double maxDSq,
        ref DeterministicRandom rng,
        out bool civilianFallback)
    {
        civilianFallback = false;
        if (_groundRailRouteTable is null)
        {
            return -1;
        }

        // First pass: pre-filter strictly faction-compatible hubs in [minPairDist, maxPairDist].
        _roadDestCandScratch.Clear();
        for (int i = 0; i < allRoadHubs.Count; i++)
        {
            int hB = allRoadHubs[i];
            if (hB == hA) continue;
            ref readonly TrafficHub hubB = ref _groundRailRouteTable.GetHub(hB);
            if (hubB.RoadNodeIndex == hubA.RoadNodeIndex) continue;
            if (hubA.Faction != hubB.Faction && hubA.Faction != TrafficFaction.Neutral && hubB.Faction != TrafficFaction.Neutral)
            {
                continue;
            }

            double de = hubB.EastM - hubA.EastM;
            double dn = hubB.NorthM - hubA.NorthM;
            double dSq = de * de + dn * dn;
            if (dSq >= minDSq && dSq <= maxDSq)
            {
                _roadDestCandScratch.Add(hB);
            }
        }

        if (_roadDestCandScratch.Count > 0)
        {
            return _roadDestCandScratch[(int)(rng.NextUInt64() % (ulong)_roadDestCandScratch.Count)];
        }

        // Frontline/coastal fallback: allow neutral/civilian local traffic if no same-faction hub sits in range.
        for (int i = 0; i < allRoadHubs.Count; i++)
        {
            int hB = allRoadHubs[i];
            if (hB == hA) continue;
            ref readonly TrafficHub hubB = ref _groundRailRouteTable.GetHub(hB);
            if (hubB.RoadNodeIndex == hubA.RoadNodeIndex) continue;
            double de = hubB.EastM - hubA.EastM;
            double dn = hubB.NorthM - hubA.NorthM;
            double dSq = de * de + dn * dn;
            if (dSq >= minDSq && dSq <= maxDSq)
            {
                _roadDestCandScratch.Add(hB);
            }
        }

        if (_roadDestCandScratch.Count == 0)
        {
            return -1;
        }

        civilianFallback = true;
        return _roadDestCandScratch[(int)(rng.NextUInt64() % (ulong)_roadDestCandScratch.Count)];
    }

    private void SeedRoadCorridorsInRing(
        double focusE,
        double focusN,
        double minRadiusM,
        double maxRadiusM,
        int probeCount,
        double minCorridorM,
        double targetCorridorM,
        MissionDate date,
        GlobeNavigation nav,
        ref DeterministicRandom rng,
        ref ulong nextActorId,
        ref int routesCreated,
        int targetVehicles,
        HashSet<int>? claimedEdges,
        ref int ringVehicles,
        ref int spawnedCount)
    {
        if (_roadGraph is null || _roadPlanner is null || _groundRailRouteTable is null || _trafficDirector is null || _lwCatalogs is null)
        {
            return;
        }

        double maxRSq = maxRadiusM * maxRadiusM;
        double minRSq = minRadiusM * minRadiusM;
        var usedStartNodes = new HashSet<int>(probeCount);
        double searchR = Math.Clamp((maxRadiusM - minRadiusM) * 0.35, 2_500.0, 12_000.0);

        for (int p = 0; p < probeCount && ringVehicles < targetVehicles; p++)
        {
            if (_roadActorCount >= MaxRoadMeta - 6
                || (_recyclableMovingRoadSlots.Count == 0 && _trafficDirector.ActorCount >= _trafficDirector.MaxActors - 6))
            {
                break;
            }

            double ang = (p * 2.399963229728653) + (routesCreated * 0.17); // golden-angle radial coverage
            double frac = (p + 0.5) / probeCount;
            double rad = minRadiusM + (maxRadiusM - minRadiusM) * Math.Sqrt(frac);
            double qe = focusE + DeterministicMath.Cos(ang) * rad;
            double qn = focusN + DeterministicMath.Sin(ang) * rad;
            int startNode = _roadPlanner.FindNearestNode(qe, qn, searchR);
            if (startNode < 0 || !usedStartNodes.Add(startNode))
            {
                continue;
            }

            ref readonly RoadNode sn = ref _roadGraph.GetNode(startNode);
            double de = sn.EastMeters - focusE;
            double dn = sn.NorthMeters - focusN;
            double dSq = de * de + dn * dn;
            if (dSq > maxRSq || (minRadiusM > 1_500.0 && dSq < minRSq * 0.5))
            {
                continue;
            }

            double walkAng = ang + 1.25 + (p % 3) * 0.7;
            if (!_roadPlanner.TryWalkCorridor(
                    startNode,
                    DeterministicMath.Cos(walkAng),
                    DeterministicMath.Sin(walkAng),
                    minCorridorM,
                    targetCorridorM,
                    _sessionDestructionState,
                    allowDisused: false,
                    _roadAStarEdgesScratch.AsSpan(0, RoadCorridorMaxEdges),
                    _roadAStarFwdScratch.AsSpan(0, RoadCorridorMaxEdges),
                    out int edgeCnt,
                    out double totalLen))
            {
                continue;
            }

            if (claimedEdges is not null)
            {
                int overlap = 0;
                for (int e = 0; e < edgeCnt; e++)
                {
                    if (claimedEdges.Contains(_roadAStarEdgesScratch[e])) overlap++;
                }
                if (overlap * 5 > edgeCnt * 2) // > 40% overlap with an already-seeded local corridor
                {
                    continue;
                }
            }

            double baseProg;
            if (maxRadiusM <= NearRoadSpawnRadiusM + 500.0)
            {
                double closestProg = FindClosestRoadRouteProgress(_roadGraph, _roadAStarEdgesScratch, edgeCnt, focusE, focusN, out _);
                double jitterSpan = Math.Min(3_400.0, totalLen * 0.48);
                double jitter = (rng.NextDouble() - 0.5) * jitterSpan;
                baseProg = DeterministicMath.Clamp(closestProg + jitter, 220.0, Math.Max(220.0, totalLen - 220.0));
            }
            else
            {
                baseProg = totalLen * (0.20 + 0.60 * rng.NextDouble());
            }

            int routeIdx = _groundRailRouteTable.RegisterOrReuseRoadRoute(
                _roadGraph,
                _roadAStarEdgesScratch.AsSpan(0, edgeCnt),
                _roadAStarFwdScratch.AsSpan(0, edgeCnt),
                -1,
                -1,
                loopShuttle: true);
            if (routeIdx < 0)
            {
                break;
            }

            if (claimedEdges is not null)
            {
                _groundRailRouteTable.SampleRoutePose(routeIdx, baseProg, false, _roadGraph, null, out double candE, out double candN, out _, out _);
                if (IsTooCloseToExistingAnchor(candE, candN, minSeparationM: 450.0))
                {
                    // Shift along the corridor to keep convoys cleanly separated at spawn.
                    baseProg = totalLen * (0.20 + 0.60 * rng.NextDouble());
                    _groundRailRouteTable.SampleRoutePose(routeIdx, baseProg, false, _roadGraph, null, out candE, out candN, out _, out _);
                    if (IsTooCloseToExistingAnchor(candE, candN, minSeparationM: 450.0))
                    {
                        continue;
                    }
                }
                _convoyAnchorScratch.Add((candE, candN));
                for (int e = 0; e < edgeCnt; e++) claimedEdges.Add(_roadAStarEdgesScratch[e]);
            }

            GlobeGeodesy.Geodetic geo = nav.FromGrid(new Vec3(sn.EastMeters, sn.NorthMeters, 0.0));
            TrafficFaction fac = _lwCatalogs.Frontlines.ResolveFaction(
                date, geo.Longitude * (180.0 / Math.PI), geo.Latitude * (180.0 / Math.PI));
            int convoySize = PickConvoySize(routesCreated);
            int added = SpawnRoadConvoyOnRoute(
                routeIdx, totalLen, baseProg, fac, convoySize, date,
                routesCreated, ref rng, ref nextActorId);
            if (added > 0)
            {
                if (claimedEdges is not null)
                {
                    for (int e = 0; e < edgeCnt; e++) claimedEdges.Add(_roadAStarEdgesScratch[e]);
                    _groundRailRouteTable.SampleRoutePose(routeIdx, baseProg, false, _roadGraph, null, out double ae, out double an, out _, out _);
                    _convoyAnchorScratch.Add((ae, an));
                }
                ringVehicles += added;
                spawnedCount += added;
                routesCreated++;
            }
        }
    }

    private void SeedGraphStridedCorridors(
        double focusE,
        double focusN,
        double minRadiusM,
        double maxRadiusM,
        MissionDate date,
        GlobeNavigation nav,
        ref DeterministicRandom rng,
        ref ulong nextActorId,
        ref int routesCreated,
        int targetVehicles,
        ref int ringVehicles,
        ref int spawnedCount)
    {
        if (_roadGraph is null || _roadPlanner is null || _groundRailRouteTable is null || _trafficDirector is null || _lwCatalogs is null
            || _roadGraph.NodeCount == 0)
        {
            return;
        }

        double minRSq = minRadiusM * minRadiusM;
        double maxRSq = maxRadiusM * maxRadiusM;
        int stride = Math.Max(1, _roadGraph.NodeCount / 96);

        for (int nIdx = (int)(rng.NextUInt64() % (ulong)stride); nIdx < _roadGraph.NodeCount && ringVehicles < targetVehicles; nIdx += stride)
        {
            if (_roadActorCount >= MaxRoadMeta - 6
                || (_recyclableMovingRoadSlots.Count == 0 && _trafficDirector.ActorCount >= _trafficDirector.MaxActors - 6))
            {
                break;
            }

            ref readonly RoadNode rn = ref _roadGraph.GetNode(nIdx);
            double de = rn.EastMeters - focusE;
            double dn = rn.NorthMeters - focusN;
            double dSq = de * de + dn * dn;
            if (dSq < minRSq || dSq > maxRSq)
            {
                continue;
            }

            double walkAng = (routesCreated * 1.6180339887) % DeterministicMath.TwoPi;
            if (!_roadPlanner.TryWalkCorridor(
                    nIdx,
                    DeterministicMath.Cos(walkAng),
                    DeterministicMath.Sin(walkAng),
                    minLengthM: 2_500.0,
                    targetLengthM: 11_000.0,
                    _sessionDestructionState,
                    allowDisused: false,
                    _roadAStarEdgesScratch.AsSpan(0, RoadCorridorMaxEdges),
                    _roadAStarFwdScratch.AsSpan(0, RoadCorridorMaxEdges),
                    out int edgeCnt,
                    out double totalLen))
            {
                continue;
            }

            int routeIdx = _groundRailRouteTable.RegisterOrReuseRoadRoute(
                _roadGraph,
                _roadAStarEdgesScratch.AsSpan(0, edgeCnt),
                _roadAStarFwdScratch.AsSpan(0, edgeCnt),
                -1,
                -1,
                loopShuttle: true);
            if (routeIdx < 0)
            {
                break;
            }

            GlobeGeodesy.Geodetic geo = nav.FromGrid(new Vec3(rn.EastMeters, rn.NorthMeters, 0.0));
            TrafficFaction fac = _lwCatalogs.Frontlines.ResolveFaction(
                date, geo.Longitude * (180.0 / Math.PI), geo.Latitude * (180.0 / Math.PI));
            int convoySize = PickConvoySize(routesCreated);
            double baseProg = totalLen * (0.20 + 0.60 * rng.NextDouble());
            int added = SpawnRoadConvoyOnRoute(
                routeIdx, totalLen, baseProg, fac, convoySize, date,
                routesCreated, ref rng, ref nextActorId);
            if (added > 0)
            {
                ringVehicles += added;
                spawnedCount += added;
                routesCreated++;
            }
        }
    }

    private int SpawnRoadConvoyOnRoute(
        int routeIdx,
        double totalLen,
        double baseProg,
        TrafficFaction fac,
        int convoySize,
        MissionDate date,
        int routeOrdinal,
        ref DeterministicRandom rng,
        ref ulong nextActorId)
    {
        if (_lwCatalogs is null || _trafficDirector is null)
        {
            return 0;
        }

        bool rev = (routeOrdinal & 1) == 1;
        double speedMs = convoySize <= 1 ? 14.0 : (convoySize == 2 ? 12.5 : 10.8);
        double dwellSec = 15.0 + (routeOrdinal % 5) * 5.0; // 15..35 s short turnaround dwell
        double spacingM = convoySize >= 4 ? 32.0 : 36.0;
        int added = 0;

        for (int v = 0; v < convoySize; v++)
        {
            if (_roadActorCount >= MaxRoadMeta
                || (_recyclableMovingRoadSlots.Count == 0 && _trafficDirector.ActorCount >= _trafficDirector.MaxActors))
            {
                break;
            }

            string archId = PickRoadArchetype(_lwCatalogs.Vehicles, fac, date, civilianSingle: convoySize == 1, v, routeOrdinal);
            if (string.IsNullOrEmpty(archId)) continue;

            double prog = DeterministicMath.Clamp(
                baseProg + (rev ? v * spacingM : -v * spacingM),
                12.0,
                Math.Max(12.0, totalLen - 12.0));
            if (RegisterMovingRoadActor(nextActorId++, routeIdx, archId, fac, prog, speedMs, dwellSec, rev, rng.NextUInt64()))
            {
                added++;
            }
        }

        return added;
    }

    private bool IsTooCloseToExistingAnchor(double eastM, double northM, double minSeparationM)
    {
        double minSq = minSeparationM * minSeparationM;
        for (int i = 0; i < _convoyAnchorScratch.Count; i++)
        {
            double de = _convoyAnchorScratch[i].EastM - eastM;
            double dn = _convoyAnchorScratch[i].NorthM - northM;
            if (de * de + dn * dn < minSq)
            {
                return true;
            }
        }

        return false;
    }

    private static int PickConvoySize(int routeOrdinal) => (routeOrdinal % 6) switch
    {
        0 => 5,
        1 => 4,
        2 => 2,
        3 => 6,
        4 => 3,
        _ => 1,
    };

    /// <summary>
    /// Dynamically recycles distant non-combat Tier-2 road actors onto fresh multi-edge road
    /// corridors around the player's current position as they fly across the 300 km zone.
    /// Zero director pool growth, bounded per-sync work (&lt; 0.5 ms).
    /// </summary>
    internal int TopUpLocalRoadTraffic(double focusE, double focusN, int vehiclesNeeded)
    {
        if (_trafficDirector is null || _groundRailRouteTable is null || _roadGraph is null
            || _roadPlanner is null || _lwCatalogs is null || vehiclesNeeded <= 0)
        {
            return 0;
        }

        _roadTopUpCenterE = focusE;
        _roadTopUpCenterN = focusN;
        _roadTopUpSerial++;

        double minRecycleDSq = RoadTopUpRecycleMinDistM * RoadTopUpRecycleMinDistM;
        _topUpRecycleScratch.Clear();
        for (int i = 0; i < _roadActorCount; i++)
        {
            ref readonly RoadActorMeta m = ref _roadActors[i];
            if (m.IsParked || m.Promoted || m.MacroSlot < 0 || (uint)m.DirectorIndex >= (uint)_trafficDirector.ActorCount)
            {
                continue;
            }

            ref readonly TrafficActorRecord rec = ref _trafficDirector.GetActor(m.DirectorIndex);
            if (rec.IsDead || rec.IsPromoted || rec.IsInCombat)
            {
                continue;
            }

            double de = rec.EastMeters - focusE;
            double dn = rec.NorthMeters - focusN;
            double dSq = de * de + dn * dn;
            if (dSq >= minRecycleDSq)
            {
                _topUpRecycleScratch.Add((i, dSq));
            }
        }

        if (_topUpRecycleScratch.Count == 0)
        {
            return 0;
        }

        _roadDrapeJobs.Clear(); // a recycled route index gets other roads

        // Recycle the farthest Tier-2 actors first so near/mid traffic stays untouched.
        _topUpRecycleScratch.Sort((a, b) => b.DistSq.CompareTo(a.DistSq));

        MissionDate date = ResolveMissionDate() ?? new MissionDate(1944, 6, 20);
        var nav = new GlobeNavigation(_heightmap.Meta.Origin);
        int cursor = 0;
        int recycledTotal = 0;
        int convoysBuilt = 0;

        for (int probe = 0; probe < 16 && convoysBuilt < RoadTopUpMaxConvoysPerSync
            && recycledTotal < vehiclesNeeded && cursor < _topUpRecycleScratch.Count; probe++)
        {
            double ang = (probe * 2.399963229728653) + (_roadTopUpSerial * 0.73);
            double rad = 2_800.0 + (probe % 4) * 2_800.0; // 2.8..11.2 km around current flight position
            double qe = focusE + DeterministicMath.Cos(ang) * rad;
            double qn = focusN + DeterministicMath.Sin(ang) * rad;
            int startNode = _roadPlanner.FindNearestNode(qe, qn, 3_500.0);
            if (startNode < 0)
            {
                continue;
            }

            ref readonly RoadNode sn = ref _roadGraph.GetNode(startNode);
            double sde = sn.EastMeters - focusE;
            double sdn = sn.NorthMeters - focusN;
            if (sde * sde + sdn * sdn > NearRoadSpawnRadiusM * NearRoadSpawnRadiusM)
            {
                continue;
            }

            double walkAng = ang + 1.15;
            if (!_roadPlanner.TryWalkCorridor(
                    startNode,
                    DeterministicMath.Cos(walkAng),
                    DeterministicMath.Sin(walkAng),
                    minLengthM: 2_500.0,
                    targetLengthM: 9_000.0,
                    _sessionDestructionState,
                    allowDisused: false,
                    _roadAStarEdgesScratch.AsSpan(0, RoadCorridorMaxEdges),
                    _roadAStarFwdScratch.AsSpan(0, RoadCorridorMaxEdges),
                    out int edgeCnt,
                    out double totalLen))
            {
                continue;
            }

            int routeIdx = _groundRailRouteTable.RegisterOrReuseRoadRoute(
                _roadGraph,
                _roadAStarEdgesScratch.AsSpan(0, edgeCnt),
                _roadAStarFwdScratch.AsSpan(0, edgeCnt),
                -1,
                -1,
                loopShuttle: true);
            if (routeIdx < 0)
            {
                break;
            }

            double closestProg = FindClosestRoadRouteProgress(
                _roadGraph, _roadAStarEdgesScratch, edgeCnt, focusE, focusN, out _);
            double baseProg = DeterministicMath.Clamp(closestProg, 200.0, Math.Max(200.0, totalLen - 200.0));

            GlobeGeodesy.Geodetic geo = nav.FromGrid(new Vec3(sn.EastMeters, sn.NorthMeters, 0.0));
            TrafficFaction fac = _lwCatalogs.Frontlines.ResolveFaction(
                date, geo.Longitude * (180.0 / Math.PI), geo.Latitude * (180.0 / Math.PI));
            int convoySize = Math.Min(4, Math.Min(vehiclesNeeded - recycledTotal, _topUpRecycleScratch.Count - cursor));
            bool rev = ((_roadTopUpSerial + convoysBuilt) & 1) == 1;
            double speedMs = convoySize <= 1 ? 13.5 : 10.8;
            int speedCmS = (int)DeterministicMath.Floor(speedMs * 100.0 + 0.5);
            double dwellSec = 20.0 + (convoysBuilt % 3) * 5.0;

            int convoyRecycled = 0;
            for (int v = 0; v < convoySize && cursor < _topUpRecycleScratch.Count; v++)
            {
                int metaIdx = _topUpRecycleScratch[cursor++].MetaIdx;
                ref RoadActorMeta m = ref _roadActors[metaIdx];
                double prog = DeterministicMath.Clamp(
                    baseProg + (rev ? v * 34.0 : -v * 34.0),
                    12.0,
                    Math.Max(12.0, totalLen - 12.0));
                _groundRailRouteTable.SampleRoutePose(
                    routeIdx, prog, rev, _roadGraph, null,
                    out double eM, out double nM, out double hdg, out _);
                if (!_trafficDirector.TryReassignActor(
                        m.DirectorIndex, (uint)routeIdx, totalLen, prog, rev, eM, nM, 0, hdg, speedCmS, fac)
                    || !_groundRailRouteTable.TryReassignActor(m.MacroSlot, routeIdx, prog, speedMs, dwellSec, rev))
                {
                    continue;
                }

                string archId = PickRoadArchetype(_lwCatalogs.Vehicles, fac, date, convoySize == 1, v, _roadTopUpSerial + convoysBuilt);
                if (!string.IsNullOrEmpty(archId))
                {
                    m.ArchetypeId = archId;
                }

                m.RouteIndex = routeIdx;
                m.EastM = eM;
                m.NorthM = nM;
                m.YawRad = CompassToEnuYaw(hdg);
                m.CruiseSpeedMs = speedMs;
                m.DwellDurationSec = dwellSec;
                m.SimRouteIndex = -1;
                convoyRecycled++;
                recycledTotal++;
            }

            if (convoyRecycled > 0)
            {
                convoysBuilt++;
            }
        }

        if (recycledTotal > 0)
        {
            GD.Print($"[living-world] road local top-up focus=({focusE:F0},{focusN:F0}) " +
                     $"recycled={recycledTotal} convoys={convoysBuilt} " +
                     $"tier0Moving={_trafficDirector.ActiveTier0MovingRoad} directorActors={_trafficDirector.ActorCount}");
        }

        return recycledTotal;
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

    /// <summary>
    /// The route window around an actor, laid on the ground and registered with the vehicle simulation.
    /// Returns -1 when there is none, and also (with <paramref name="wait"/> false) while a worker still
    /// lays it: a window of 28 km reads several water tiles and samples thousands of heights.
    /// </summary>
    private int TryGetDrapedSimRoute(
        int macroRouteIdx,
        double focusProgressM,
        bool reverse,
        bool wait,
        out double windowStartM,
        out double windowEndM)
    {
        windowStartM = 0.0;
        windowEndM = 0.0;
        if (_groundVehicles is null || _groundRailRouteTable is null || _roadGraph is null)
        {
            return -1;
        }

        if (_roadDrapeJobs.TryGetValue((macroRouteIdx, reverse), out RoadDrapeJob? job))
        {
            if (!job.Work.IsCompleted)
            {
                return -1;
            }

            _roadDrapeJobs.Remove((macroRouteIdx, reverse));
            if (job.Work.IsFaulted)
            {
                GD.PushError($"[living-world] road route {macroRouteIdx}: {job.Work.Exception?.GetBaseException()}");
                return -1;
            }

            windowStartM = job.WindowStartM;
            windowEndM = job.WindowEndM;
            if (focusProgressM >= windowStartM && focusProgressM <= windowEndM && job.Work.Result.Length > 0)
            {
                return _groundVehicles.RegisterRoute(job.Work.Result, loopShuttle: true);
            }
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

        int count = lastEdge - firstEdge + 1;
        int[] edges = _roadAStarEdgesScratch.AsSpan(firstEdge, count).ToArray();
        bool[] forward = _roadAStarFwdScratch.AsSpan(firstEdge, count).ToArray();
        RoadNetworkGraph graph = _roadGraph;
        IGroundSurface ground = _heightmap;
        if (!wait)
        {
            if (_roadDrapeJobs.Count >= MaxRoadDrapeJobs)
            {
                DropFinishedRoadDrapeJobs();
            }

            if (_roadDrapeJobs.Count < MaxRoadDrapeJobs)
            {
                _roadDrapeJobs[(macroRouteIdx, reverse)] = new RoadDrapeJob(
                    Task.Run(() => DrapeRoadRoute(graph, ground, edges, forward, reverse)), windowStartM, windowEndM);
            }

            return -1;
        }

        RoadEdgeSpan[] spans = DrapeRoadRoute(graph, ground, edges, forward, reverse);
        return spans.Length == 0 ? -1 : _groundVehicles.RegisterRoute(spans, loopShuttle: true);
    }

    /// <summary>Frees the places of finished routes whose vehicle has left the bubble meanwhile.</summary>
    private void DropFinishedRoadDrapeJobs()
    {
        foreach ((int, bool) key in _roadDrapeJobs.Keys) // removing while enumerating is allowed
        {
            if (_roadDrapeJobs[key].Work.IsCompleted)
            {
                _roadDrapeJobs.Remove(key);
            }
        }
    }

    /// <summary>Lays the given edges on the ground. Reads shared data only, so it may run on a worker.</summary>
    private static RoadEdgeSpan[] DrapeRoadRoute(
        RoadNetworkGraph graph, IGroundSurface ground, int[] edges, bool[] forward, bool reverse)
    {
        var spans = new List<RoadEdgeSpan>(512);
        for (int n = 0; n < edges.Length; n++)
        {
            int i = reverse ? edges.Length - 1 - n : n;
            bool fwd = forward[i] ^ reverse;
            ref readonly RoadEdge edge = ref graph.GetEdge(edges[i]);
            int vStart = (int)edge.VertexStart;
            int vCount = edge.VertexCount;
            if (vCount < 2) continue;

            double widthM = Math.Max(4.0, edge.WidthCm * 0.01);
            double speedLimit = RoadRoutePlanner.SpeedLimitForClass(edge.RoadClass);
            if (edge.BridgeStructureId != 0UL)
            {
                RoadVertex a = graph.GetVertex(fwd ? vStart : vStart + vCount - 1);
                RoadVertex b = graph.GetVertex(fwd ? vStart + vCount - 1 : vStart);
                spans.Add(new RoadEdgeSpan(
                    edge.EdgeId, a.EastMeters, a.NorthMeters, b.EastMeters, b.NorthMeters, speedLimit, edge.BridgeStructureId));
                continue;
            }

            var relPts = new float[vCount * 2];
            RoadVertex originV = graph.GetVertex(fwd ? vStart : vStart + vCount - 1);
            for (int k = 0; k < vCount; k++)
            {
                RoadVertex rv = graph.GetVertex(fwd ? vStart + k : vStart + vCount - 1 - k);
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
                spans, ground, relPts, originV.EastMeters, originV.NorthMeters,
                widthM, StructureNetwork.Lift(lk), speedLimit);
        }

        return spans.ToArray();
    }
}
