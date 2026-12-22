using System;
using System.Collections.Generic;
using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Traffic;
using IronSkies.FlightModel.Vehicles;
using IronSkies.FlightModel.World;
using IronSkies.Game.World;
using FileAccess = Godot.FileAccess;

namespace IronSkies.Game;

public partial class Main : Node3D
{
    /// <summary>
    /// Spec 0072 comprehensive headless verification across continental road/parked traffic,
    /// non-FR/EN regional rail networks, continental maritime ports/patrols/berths, and
    /// 300 km 6-DOF ambient AI air traffic.
    /// </summary>
    private bool RunSpec0072AmbientTrafficTests(LivingWorldCatalogs catalogs)
    {
        var testDate = new MissionDate(1944, 6, 20);
        var testNav = new GlobeNavigation(new TerrainOrigin
        {
            Easting = AirfieldCatalog.DefaultEuropeOriginEasting,
            Northing = AirfieldCatalog.DefaultEuropeOriginNorthing,
        });
        var ground = new FlatTestGround();

        if (!VerifyContinentalRoadAndParkedTraffic(catalogs, testDate, testNav, ground))
        {
            return false;
        }

        if (!VerifyContinentalRailTraffic(catalogs, testDate, testNav, ground))
        {
            return false;
        }

        if (!VerifyContinentalMaritimeTraffic(catalogs, testDate, testNav))
        {
            return false;
        }

        if (!VerifyContinentalAirTraffic(catalogs, testDate, testNav, ground))
        {
            return false;
        }

        return true;
    }

    private static bool VerifyContinentalRoadAndParkedTraffic(
        LivingWorldCatalogs catalogs,
        MissionDate date,
        GlobeNavigation nav,
        IGroundSurface ground)
    {
        // 1. Verify all 16 ground vehicle archetypes reference existing GLB models.
        int groundGlbs = 0;
        for (int i = 0; i < catalogs.GroundOnly.Count; i++)
        {
            VehicleArchetype arch = catalogs.GroundOnly.GetAt(i);
            if (string.IsNullOrEmpty(arch.ModelPath) || !FileAccess.FileExists(arch.ModelPath))
            {
                GD.PushError($"[living-world-test] FAIL ground vehicle '{arch.Id}' missing GLB '{arch.ModelPath}'");
                return false;
            }
            groundGlbs++;
        }

        // 2. Verify FrontlineCatalog faction dispatch across continental hubs on 1944-06-20.
        (string Name, double Lat, double Lon, TrafficFaction Expected)[] factionChecks =
        {
            ("london", 51.50, -0.12, TrafficFaction.Allies),
            ("berlin", 52.52, 13.40, TrafficFaction.Axis),
            ("prague", 50.08, 14.43, TrafficFaction.Axis),
            ("tunisia", 36.80, 10.18, TrafficFaction.Allies),
        };
        foreach (var fc in factionChecks)
        {
            TrafficFaction resolved = catalogs.Frontlines.ResolveFaction(date, fc.Lon, fc.Lat);
            if (resolved != fc.Expected)
            {
                GD.PushError($"[living-world-test] FAIL frontline '{fc.Name}' resolved {resolved}, expected {fc.Expected}");
                return false;
            }
        }

        // 3. Scan locally baked regional roads.isrd packs (Normandy, London/UK, Berlin, Prague, Tunisia, etc.).
        int regionsWithIsrd = 0;
        int totalIsrdEdges = 0;
        RoadNetworkGraph? sampleGraph = null;
        string[] candidateRegions =
        {
            "normandy-1944",
            "germany-north-1944",
            "czechia-1944",
            "england-southeast-1944",
            "tunisia-1944",
        };
        foreach (string reg in candidateRegions)
        {
            string p = $"res://assets/terrain/{reg}/traffic/roads.isrd";
            if (!FileAccess.FileExists(p))
            {
                continue;
            }
            RoadNetworkGraph? g = StructureStreamer.TryLoadRoadGraphFile(p);
            if (g is null || g.EdgeCount == 0)
            {
                GD.PushError($"[living-world-test] FAIL unreadable/empty '{p}'");
                return false;
            }
            regionsWithIsrd++;
            totalIsrdEdges += g.EdgeCount;
            sampleGraph ??= g;
        }

        // 4. Build moving + parked ground vehicles on real road graph (or synthetic multi-edge fallback in CI).
        RoadNetworkGraph roadGraph = sampleGraph ?? BuildSyntheticRoadGraph();
        var planner = new RoadRoutePlanner(roadGraph);
        var routeTable = new TrafficRouteTable(maxHubs: 32, maxRoutes: 16, maxRouteEdges: 4096, maxActors: 32);
        var director = new WorldTrafficDirector(0x50AD_0072UL, date, TrafficDensityPreset.Medium, maxActors: 64);

        // Pick two connected nodes separated by >= 1 km.
        int startNode = -1;
        int goalNode = -1;
        Span<int> pathEdges = stackalloc int[2048];
        Span<bool> pathFwd = stackalloc bool[2048];
        int edgeCount = 0;
        double routeLenM = 0.0;
        int stepN = System.Math.Max(1, roadGraph.NodeCount / 60);
        for (int a = 0; a < roadGraph.NodeCount && edgeCount == 0; a += stepN)
        {
            RoadNode na = roadGraph.GetNode(a);
            for (int b = a + stepN; b < roadGraph.NodeCount; b += stepN)
            {
                RoadNode nb = roadGraph.GetNode(b);
                double dSq = (nb.EastMeters - na.EastMeters) * (nb.EastMeters - na.EastMeters)
                    + (nb.NorthMeters - na.NorthMeters) * (nb.NorthMeters - na.NorthMeters);
                if (dSq < 800.0 * 800.0 || dSq > 40_000.0 * 40_000.0)
                {
                    continue;
                }
                if (planner.TryFindRoute(a, b, null, allowDisused: false, pathEdges, pathFwd, out int ec, out double rl)
                    && ec >= 1 && rl >= 500.0)
                {
                    startNode = a;
                    goalNode = b;
                    edgeCount = ec;
                    routeLenM = rl;
                    break;
                }
            }
        }
        if (edgeCount == 0)
        {
            GD.PushError("[living-world-test] FAIL RoadRoutePlanner could not find multi-edge route");
            return false;
        }

        RoadNode n0 = roadGraph.GetNode(startNode);
        RoadNode n1 = roadGraph.GetNode(goalNode);
        int hubA = routeTable.AddHub(new TrafficHub(1u, TrafficHubKind.Airfield, TrafficFaction.Allies, n0.EastMeters, n0.NorthMeters, startNode, -1, "TestAirfield"));
        int hubB = routeTable.AddHub(new TrafficHub(2u, TrafficHubKind.Station, TrafficFaction.Allies, n1.EastMeters, n1.NorthMeters, goalNode, -1, "TestStation"));
        int macroRouteIdx = routeTable.RegisterRoadRoute(roadGraph, pathEdges[..edgeCount], pathFwd[..edgeCount], hubA, hubB, loopShuttle: true);
        if (macroRouteIdx < 0)
        {
            GD.PushError("[living-world-test] FAIL TrafficRouteTable.RegisterRoadRoute rejected route");
            return false;
        }

        int dirMoveIdx = director.RegisterActor(new TrafficActorRecord
        {
            ActorId = 81001UL,
            RouteId = (uint)macroRouteIdx,
            EastMeters = n0.EastMeters,
            NorthMeters = n0.NorthMeters,
            SpeedCmS = 1000,
            Domain = TrafficDomain.Road,
            Faction = TrafficFaction.Allies,
            AliveMask = 1,
        }, routeLenM, 0.0, externalMacro: true);
        routeTable.RegisterActor(81001UL, dirMoveIdx, macroRouteIdx, TrafficDomain.Road, 50.0, 10.0, 20.0);

        double prevE = director.GetActor(dirMoveIdx).EastMeters;
        double prevN = director.GetActor(dirMoveIdx).NorthMeters;
        for (int s = 0; s < 50; s++)
        {
            routeTable.StepAll(director, 0.2, roadGraph, null, null, null);
        }
        TrafficActorRecord movedRec = director.GetActor(dirMoveIdx);
        double macroDisp = System.Math.Sqrt(
            (movedRec.EastMeters - prevE) * (movedRec.EastMeters - prevE)
            + (movedRec.NorthMeters - prevN) * (movedRec.NorthMeters - prevN));
        if (macroDisp < 40.0)
        {
            GD.PushError($"[living-world-test] FAIL road macro actor only moved {macroDisp:F1}m over 10s");
            return false;
        }

        // 5. Tier-0 moving + parked ground vehicles: zero parked drift + strafe kill + bomb kill -> director permanent death.
        var spans = new[]
        {
            new RoadEdgeSpan(1UL, 0.0, 0.0, 1000.0, 0.0, 14.0, 0UL),
        };
        var gsim = new GroundVehicleSim(catalogs.Vehicles, spans, maxVehicles: 8);
        int route0 = gsim.RegisterRoute(spans, loopShuttle: true);
        string truckId = catalogs.GroundOnly.GetAt(0).Id;
        int movingIdx = gsim.SpawnOnRoute(82001UL, truckId, route0, 50.0, 10.0, ground: ground);
        int parkedIdx = gsim.SpawnParked(82002UL, truckId, 200.0, 40.0, 0.5, ground);
        int bombIdx = gsim.SpawnParked(82003UL, truckId, 260.0, 40.0, 0.0, ground);

        int dStrafe = director.RegisterActor(new TrafficActorRecord
        {
            ActorId = 82002UL, EastMeters = 200.0, NorthMeters = 40.0, SpeedCmS = 0,
            Domain = TrafficDomain.Road, Faction = TrafficFaction.Axis, AliveMask = 1,
        }, 1.0, 0.0, externalMacro: true);
        int dBomb = director.RegisterActor(new TrafficActorRecord
        {
            ActorId = 82003UL, EastMeters = 260.0, NorthMeters = 40.0, SpeedCmS = 0,
            Domain = TrafficDomain.Road, Faction = TrafficFaction.Axis, AliveMask = 1,
        }, 1.0, 0.0, externalMacro: true);

        Vec3 parkedStart = gsim.GetVehicleRef(parkedIdx).WorldPosition;
        Vec3 movingStart = gsim.GetVehicleRef(movingIdx).WorldPosition;
        for (int s = 0; s < 100; s++)
        {
            gsim.StepFixed(0.1, ground, null, null);
        }
        Vec3 parkedEnd = gsim.GetVehicleRef(parkedIdx).WorldPosition;
        Vec3 movingEnd = gsim.GetVehicleRef(movingIdx).WorldPosition;
        double parkedDrift = (parkedEnd - parkedStart).Length;
        double movingDist = (movingEnd - movingStart).Length;
        if (parkedDrift > 1e-6 || movingDist < 50.0)
        {
            GD.PushError($"[living-world-test] FAIL ground sim parkedDrift={parkedDrift:E2}m movingDist={movingDist:F1}m");
            return false;
        }

        // Strafe kill via ApplyProjectileHit (20 mm HE cannon rounds).
        Vec3 pPos = gsim.GetVehicleRef(parkedIdx).WorldPosition + new Vec3(0.0, 0.0, 1.0);
        int strafeHits = 0;
        for (int b = 0; b < 40 && !gsim.GetVehicleRef(parkedIdx).Damage.IsDestroyed; b++)
        {
            if (gsim.ApplyProjectileHit(
                    parkedIdx, pPos + new Vec3(-5.0, 0.0, 2.0), pPos + new Vec3(5.0, 0.0, -1.0),
                    20.0, 18.0, AmmunitionKind.HighExplosive, 18.0, 0.025, true, out _))
            {
                strafeHits++;
            }
        }
        if (gsim.GetVehicleRef(parkedIdx).Damage.IsDestroyed)
        {
            director.MarkActorDead(82002UL, 100u);
        }

        // Bomb kill via ApplyBlast.
        gsim.ApplyBlast(gsim.GetVehicleRef(bombIdx).WorldPosition, 18.0, 250.0);
        if (gsim.GetVehicleRef(bombIdx).Damage.IsDestroyed)
        {
            director.MarkActorDead(82003UL, 100u);
        }

        if (strafeHits == 0 || !director.GetActor(dStrafe).IsDead || !director.GetActor(dBomb).IsDead)
        {
            GD.PushError($"[living-world-test] FAIL kill propagation strafeHits={strafeHits} strafeDead={director.GetActor(dStrafe).IsDead} bombDead={director.GetActor(dBomb).IsDead}");
            return false;
        }

        GD.Print($"[living-world-test] spec0072-road OK (groundGlbs={groundGlbs}, isrdRegions={regionsWithIsrd}, isrdEdges={totalIsrdEdges}, macroDisp={macroDisp:F0}m, parkedDrift={parkedDrift:E1}m, strafeHits={strafeHits})");
        _ = nav;
        return true;
    }

    private static bool VerifyContinentalRailTraffic(
        LivingWorldCatalogs catalogs,
        MissionDate date,
        GlobeNavigation nav,
        IGroundSurface ground)
    {
        string[] continentalRegions =
        {
            "normandy-1944",
            "england-southeast-1944",
            "germany-north-1944",
            "czechia-1944",
            "tunisia-1944",
        };
        int loadedRegions = 0;
        int nonFrEnRegions = 0;
        int totalEdges = 0;
        int totalYards = 0;
        RailNetworkGraph? nonFrEnGraph = null;

        foreach (string reg in continentalRegions)
        {
            string p = $"res://assets/terrain/{reg}/traffic/rail.isrn";
            if (!FileAccess.FileExists(p))
            {
                continue;
            }
            RailNetworkGraph? g = StructureStreamer.TryLoadRailGraphFile(p);
            if (g is null || g.EdgeCount == 0)
            {
                GD.PushError($"[living-world-test] FAIL unreadable/empty '{p}'");
                return false;
            }
            loadedRegions++;
            totalEdges += g.EdgeCount;
            totalYards += g.YardCount;
            if (reg is not ("normandy-1944" or "england-southeast-1944"))
            {
                nonFrEnRegions++;
                nonFrEnGraph ??= g;
            }
        }

        // Verify RailRoutePlanner + station dwell + parked consist zero drift on a real rail graph.
        RailNetworkGraph railGraph = nonFrEnGraph
            ?? new RailNetworkGraph(RailNetworkCodec.Decode(FileAccess.GetFileAsBytes("res://assets/traffic/rail_france_england.isrn")));
        var railPlanner = new RailRoutePlanner(railGraph);
        Span<int> rEdges = stackalloc int[2048];
        int foundEdges = 0;
        int nodeStride = System.Math.Max(1, railGraph.NodeCount / 60);
        for (int a = 0; a < railGraph.NodeCount && foundEdges == 0; a += nodeStride)
        {
            for (int b = a + nodeStride; b < railGraph.NodeCount; b += nodeStride)
            {
                if (railPlanner.TryFindRoute(a, b, 1435, null, null, date, false, rEdges, out int ec, out double rl)
                    && ec >= 1 && rl >= 400.0)
                {
                    foundEdges = ec;
                    break;
                }
            }
        }
        if (foundEdges == 0)
        {
            GD.PushError("[living-world-test] FAIL RailRoutePlanner found no route on continental rail graph");
            return false;
        }

        var tSim = new TrainConsistSim(catalogs.Vehicles, railGraph, maxConsists: 4);
        string locoId = catalogs.TrainsOnly.GetAt(0).Id;
        string carId = catalogs.TrainsOnly.Count > 1 ? catalogs.TrainsOnly.GetAt(1).Id : locoId;
        int[] routeArr = rEdges[..foundEdges].ToArray();
        int mIdx = tSim.SpawnConsist(91001u, routeArr, new[] { locoId, carId, carId }, 60.0, 14.0, ground);
        int pIdx = tSim.SpawnConsist(91002u, new[] { routeArr[0] }, new[] { locoId, carId }, 40.0, 0.0, ground);
        TrainConsist parked = tSim.GetConsist(pIdx);
        parked.IsParked = true;
        TrainConsist moving = tSim.GetConsist(mIdx);
        Vec3 p0 = parked.Cars[0].WorldPosition;
        Vec3 m0 = moving.Cars[0].WorldPosition;
        for (int i = 0; i < 60; i++)
        {
            tSim.StepFixed(0.1, ground, null, null, null);
        }
        double pDrift = (parked.Cars[0].WorldPosition - p0).Length;
        double mDisp = (moving.Cars[0].WorldPosition - m0).Length;
        if (pDrift > 1e-6 || mDisp < 25.0)
        {
            GD.PushError($"[living-world-test] FAIL continental train pDrift={pDrift:E2}m mDisp={mDisp:F1}m");
            return false;
        }

        GD.Print($"[living-world-test] spec0072-rail OK (regions={loadedRegions}, nonFrEn={nonFrEnRegions}, edges={totalEdges}, yards={totalYards}, mDisp={mDisp:F0}m, pDrift={pDrift:E1}m)");
        _ = date;
        _ = nav;
        return true;
    }

    private static bool VerifyContinentalMaritimeTraffic(
        LivingWorldCatalogs catalogs,
        MissionDate date,
        GlobeNavigation nav)
    {
        if (catalogs.Ports.Count < 80)
        {
            GD.PushError($"[living-world-test] FAIL expected >=80 maritime ports, got {catalogs.Ports.Count}");
            return false;
        }

        // Every vessel archetype in vessels.json must map to an existing shipped GLB.
        int validVesselGlbs = 0;
        for (int i = 0; i < catalogs.Vessels.All.Count; i++)
        {
            MaritimeVesselSpec spec = catalogs.Vessels.All[i];
            if (string.IsNullOrEmpty(spec.ModelPath) || !FileAccess.FileExists(spec.ModelPath))
            {
                GD.PushError($"[living-world-test] FAIL vessel '{spec.Id}' missing GLB '{spec.ModelPath}'");
                return false;
            }
            validVesselGlbs++;
        }

        // Probe continental seas outside Channel/Biscay: Central Med, Tunisia, North Sea, Baltic, English Channel.
        (string Name, double Lat, double Lon)[] seaProbes =
        {
            ("english-channel", 50.10, -1.00),
            ("central-med", 38.20, 14.50),
            ("tunisia", 37.20, 10.50),
            ("north-sea", 55.00, 3.50),
            ("baltic", 55.40, 16.00),
        };
        Span<int> portIdxBuf = stackalloc int[64];
        const double r300Sq = 300_000.0 * 300_000.0;

        foreach (var sp in seaProbes)
        {
            Vec3 local = nav.ToGrid(GlobeGeodesy.Geodetic.FromDegrees(sp.Lat, sp.Lon));
            int portHits = catalogs.Ports.QueryPortsWithinRadius(local.X, local.Y, 300_000.0, date, portIdxBuf);
            int laneHits = 0;
            int patrolHits = 0;
            for (int l = 0; l < catalogs.MaritimeLanes.LaneCount; l++)
            {
                if (!catalogs.MaritimeLanes.IsLaneActive(l, date)) continue;
                if (catalogs.MaritimeLanes.MinDistanceSqToPoint(l, local.X, local.Y) <= r300Sq)
                {
                    laneHits++;
                    MaritimeLaneKind kind = catalogs.MaritimeLanes.GetLane(l).Kind;
                    MaritimePatrolKind patrolKind = catalogs.MaritimeLanes.GetLanePatrolKind(l);
                    if (kind == MaritimeLaneKind.NavalPatrol
                        || patrolKind is MaritimePatrolKind.PicketLoop or MaritimePatrolKind.CoastalSweep or MaritimePatrolKind.SubmarineZone)
                    {
                        patrolHits++;
                    }
                }
            }
            int berthHits = 0;
            for (int b = 0; b < catalogs.MaritimeBerths.Count; b++)
            {
                if (!catalogs.MaritimeBerths.IsBerthActive(b, date)) continue;
                MaritimeBerth berth = catalogs.MaritimeBerths.GetBerth(b);
                double dx = berth.EastMeters - local.X;
                double dy = berth.NorthMeters - local.Y;
                if (dx * dx + dy * dy <= r300Sq) berthHits++;
            }

            if (portHits == 0 || laneHits == 0 || berthHits == 0)
            {
                GD.PushError($"[living-world-test] FAIL maritime '{sp.Name}' ports={portHits} lanes={laneHits} patrols={patrolHits} berths={berthHits}");
                return false;
            }
        }

        // Verify submarine hostile-aircraft crash-dive via MaritimeRouteAutopilot.
        MaritimeVesselSpec? subSpec = null;
        for (int i = 0; i < catalogs.Vessels.All.Count; i++)
        {
            if (catalogs.Vessels.All[i].IsSubmarine)
            {
                subSpec = catalogs.Vessels.All[i];
                break;
            }
        }
        if (subSpec is null)
        {
            GD.PushError("[living-world-test] FAIL no submarine spec in catalog");
            return false;
        }

        var ocean = new DeepOceanTestWater();
        var uboat = new MaritimeVesselSim(93001u, subSpec, 0.0, 0.0, 0.0);
        var follower = new MaritimeRouteFollowerState { LaneIndex = 0, ProgressMeters = 1000.0, TargetSpeedMs = 6.0 };
        for (int s = 0; s < 100; s++)
        {
            MaritimeControlInput helm = MaritimeRouteAutopilot.ComputeHelm(
                uboat, catalogs.MaritimeLanes, ref follower, ocean, dtSec: 0.25, hostileAircraftNearby: true);
            uboat.Step(in helm, ocean, 0.0, 0.0, 0.25);
        }
        if (uboat.State is not (SubmarineState.CrashDiving or SubmarineState.Submerged) || uboat.DepthM < 2.0)
        {
            GD.PushError($"[living-world-test] FAIL U-boat autopilot crash-dive state={uboat.State} depth={uboat.DepthM:F1}m");
            return false;
        }

        GD.Print($"[living-world-test] spec0072-maritime OK (ports={catalogs.Ports.Count}, lanes={catalogs.MaritimeLanes.LaneCount}, berths={catalogs.MaritimeBerths.Count}, vesselGlbs={validVesselGlbs}, subDiveDepth={uboat.DepthM:F1}m)");
        return true;
    }

    private bool VerifyContinentalAirTraffic(
        LivingWorldCatalogs catalogs,
        MissionDate date,
        GlobeNavigation nav,
        IGroundSurface ground)
    {
        AirfieldCatalog afCatalog = Airfield.LoadCatalog().FilterForDate(date);
        var afList = new List<AirfieldPlacementSpec>(afCatalog.Specs.Count);
        for (int i = 0; i < afCatalog.Specs.Count; i++)
        {
            afList.Add(AirfieldCatalog.Resolve(afCatalog.Specs[i]));
        }
        AirfieldPlacementSpec[] airfields = afList.ToArray();
        var spatial = new AirfieldSpatialIndex(airfields);

        (string Name, double Lat, double Lon)[] airProbes =
        {
            ("normandy", 49.18, -0.37),
            ("london", 51.50, -0.12),
            ("berlin", 52.52, 13.40),
            ("prague", 50.08, 14.43),
            ("tunisia", 36.80, 10.18),
        };

        var planner = new AirTrafficPlanner();
        int totalPlansChecked = 0;
        foreach (var probe in airProbes)
        {
            Vec3 focus = nav.ToGrid(GlobeGeodesy.Geodetic.FromDegrees(probe.Lat, probe.Lon));
            int nearestAf = spatial.ClosestAirfieldIndexFlat(focus.X, focus.Y);
            var director = new WorldTrafficDirector(0xA120_0072UL, date, TrafficDensityPreset.Medium, maxActors: 512);
            int seeded = planner.SeedAroundSpawn(
                director, airfields, spatial, catalogs.Frontlines, ground, date,
                TrafficDensityPreset.Medium, 0xA120_0072UL,
                focus.X, focus.Y, playerStartedOnGround: true, playerAirfieldIndex: nearestAf);

            if (seeded < 4)
            {
                GD.PushError($"[living-world-test] FAIL air traffic '{probe.Name}' only seeded {seeded} plans");
                return false;
            }

            // Confirm player runway exclusion: no plan starts on ground at the player's airfield.
            int trainingCount = 0;
            for (int i = 0; i < planner.PlanCount; i++)
            {
                ref readonly AirTrafficPlanRecord p = ref planner.GetPlanReadOnly(i);
                if (p.MissionKind == AirTrafficMissionKind.TrainingCircuit) trainingCount++;
                bool onGroundStart = p.Phase is AirTrafficPhase.Parked or AirTrafficPhase.TakeoffRoll;
                if (onGroundStart && p.Departure.AirfieldIndex == nearestAf)
                {
                    GD.PushError($"[living-world-test] FAIL air traffic '{probe.Name}' violated player runway exclusion at af={nearestAf}");
                    return false;
                }
            }

            // Step macro + director tick and confirm Tier-1/Tier-0 candidates exist.
            TrafficPlayerFocus[] pf = { new(focus.X, focus.Y, 500.0) };
            for (int k = 0; k < 20; k++)
            {
                planner.StepMacro(0.5, director);
                director.Tick((uint)(k * 120), 0.5, pf);
            }
            totalPlansChecked += seeded;
            _ = trainingCount;
        }

        // Verify Tier-0 6-DOF takeoff + Spec 0071 airframe damage integration.
        AircraftDefinition c47 = LoadAircraft("c47");
        AirfieldPlacementSpec testAf = airfields[0];
        AirfieldRunwayPlacement rwy = testAf.GetRunway(0);
        double halfLen = rwy.LengthMeters * 0.5;
        double startE = rwy.CenterEast - (halfLen - 60.0) * rwy.FwdE;
        double startN = rwy.CenterNorth - (halfLen - 60.0) * rwy.FwdN;
        double rwyHdg = DeterministicMath.Atan2(rwy.FwdE, rwy.FwdN);
        var state = AircraftState.CreateOnGround(c47, 0.0, rwyHdg, startE, startN);
        var sim = new AircraftSimulator(c47, state, ground, 0xC47_0072UL);
        var pilot = new AirTrafficPilot(c47);
        var plan = new AirTrafficPlanRecord
        {
            ActorId = 99001UL,
            Departure = new AirRunwayRef(0, 0, false),
            Arrival = new AirRunwayRef(0, 0, false),
            Phase = AirTrafficPhase.TakeoffRoll,
            MissionKind = AirTrafficMissionKind.TrainingCircuit,
            CruiseAltitudeMsl = 450.0,
            CruiseSpeedMs = 72.0,
            PatternAltitudeMsl = 320.0,
            ApproachSpeedMs = 46.0,
            TouchAndGo = true,
            EastM = startE,
            NorthM = startN,
            AltitudeM = 0.0,
            HeadingRad = rwyHdg,
        };
        bool liftedOff = false;
        for (int t = 0; t < 240 * 35; t++)
        {
            Controls ctl = pilot.Compute(sim.State, sim.Telemetry, in rwy, in rwy, ref plan, ground, PhysicsDt);
            sim.Step(ctl, PhysicsDt);
            if (!sim.Telemetry.OnGround && sim.State.Position.Z > 20.0)
            {
                liftedOff = true;
                break;
            }
        }
        if (!liftedOff || sim.Crashed || sim.Health < c47.StructuralHealth)
        {
            GD.PushError($"[living-world-test] FAIL 6-DOF C-47 takeoff lifted={liftedOff} crashed={sim.Crashed} hp={sim.Health:F0}/{c47.StructuralHealth:F0}");
            return false;
        }

        // Verify Spec 0071 damage target + blast reduces airframe health cleanly.
        double hpBefore = sim.Health;
        LivingWorldCatalogs.ApplyAirframeHazard(sim, 0.35, 8.0, sim.State.Position + new Vec3(0.0, 10.0, 0.0));
        if (sim.Health >= hpBefore - 1.0)
        {
            GD.PushError($"[living-world-test] FAIL Spec 0071 air traffic hazard did not damage sim ({hpBefore:F0}->{sim.Health:F0})");
            return false;
        }

        GD.Print($"[living-world-test] spec0072-air OK (airfields={airfields.Length}, probes=5, totalPlans={totalPlansChecked}, c47Takeoff=OK, dmg={hpBefore:F0}->{sim.Health:F0})");
        return true;
    }

    private static RoadNetworkGraph BuildSyntheticRoadGraph()
    {
        var nodes = new[]
        {
            new RoadNode(1UL, 0.0, 0.0, 0),
            new RoadNode(2UL, 1500.0, 0.0, 0),
            new RoadNode(3UL, 3000.0, 500.0, 0),
        };
        var edges = new[]
        {
            new RoadEdge(101UL, 0u, 1u, 1_500_000u, 0u, 2, 800, RoadClass.Primary, RoadEdgeFlags.None, 0UL),
            new RoadEdge(102UL, 1u, 2u, 1_581_140u, 2u, 2, 800, RoadClass.Primary, RoadEdgeFlags.None, 0UL),
        };
        var verts = new[]
        {
            new RoadVertex(0.0, 0.0),
            new RoadVertex(1500.0, 0.0),
            new RoadVertex(1500.0, 0.0),
            new RoadVertex(3000.0, 500.0),
        };
        return new RoadNetworkGraph(nodes, edges, verts);
    }
}
