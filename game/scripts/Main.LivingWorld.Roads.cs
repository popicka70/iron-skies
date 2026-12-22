using System;
using System.Collections.Generic;
using Godot;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Traffic;
using IronSkies.FlightModel.Vehicles;
using IronSkies.FlightModel.World;
using IronSkies.Game.World;
using FileAccess = Godot.FileAccess;

namespace IronSkies.Game;

public partial class Main : Node3D
{
    private const double GroundTrafficZoneRadiusM = 300_000.0;
    private const double GroundTrafficRescopeDistM = 150_000.0;
    private const double RoadBubbleSyncIntervalSec = 1.0;
    private const string DefaultRoadNetworkPath = "res://assets/traffic/road_france_england.isrd";
    private const int MaxRoadMeta = 1024;
    private const int MaxAStarRoadEdges = 4096;
    private const double RoadTier0WindowHalfM = 14_000.0;

    private struct RoadActorMeta
    {
        public ulong ActorId;
        public int DirectorIndex;
        public int MacroSlot; // index in _groundRailRouteTable, or -1 if parked
        public int RouteIndex;
        public string ArchetypeId;
        public double EastM;
        public double NorthM;
        public double YawRad;
        public double CruiseSpeedMs;
        public double DwellDurationSec;
        public bool IsParked;
        public bool Promoted;
        public int SimRouteIndex; // route index in _groundVehicles, or -1
        public ulong Seed;
    }

    private RoadNetworkGraph? _roadGraph;
    private RoadRoutePlanner? _roadPlanner;
    private TrafficRouteTable? _groundRailRouteTable;
    private readonly RoadActorMeta[] _roadActors = new RoadActorMeta[MaxRoadMeta];
    private int _roadActorCount;
    private bool _roadZoneSeeded;
    private double _roadZoneCenterE;
    private double _roadZoneCenterN;
    private double _roadBubbleSyncAccumSec;
    private readonly int[] _roadAStarEdgesScratch = new int[MaxAStarRoadEdges];
    private readonly bool[] _roadAStarFwdScratch = new bool[MaxAStarRoadEdges];
    private readonly List<RoadEdgeSpan> _roadDrapeScratch = new(512);

    private bool IsStagedRoadShowcase() =>
        _lwShowcaseScenario is "convoy-strike" or "convoy-interdiction";

    /// <summary>Wave 3 hook: resets 300 km road &amp; shared route-table state on flight reset.</summary>
    internal void ResetLivingWorldRoadZone()
    {
        _roadActorCount = 0;
        _roadZoneSeeded = false;
        _roadBubbleSyncAccumSec = 0.0;
        _groundRailRouteTable?.Clear();
        if (!IsStagedRoadShowcase())
        {
            _groundVehicles?.ClearRoutes();
        }
        if (!IsStagedTrainShowcase())
        {
            ResetLivingWorldTrainBubbleState();
        }
    }

    /// <summary>Wave 3 hook: lazily seeds both 300 km road and rail zones around resolved spawn.</summary>
    internal void EnsureLivingWorldRoadAndRailSeeded(double focusEastM, double focusNorthM)
    {
        EnsureLivingWorldRoadsSeeded(focusEastM, focusNorthM);
        EnsureLivingWorldTrainsSeeded(focusEastM, focusNorthM);
    }

    /// <summary>
    /// Wave 3 hook: loads overlapping regional <c>roads.isrd</c> (or extracts from structures),
    /// builds the unified 300 km Destination Hub Index, and seeds moving convoys + parked ground assets.
    /// </summary>
    internal void EnsureLivingWorldRoadsSeeded(double focusEastM, double focusNorthM)
    {
        if (IsStagedRoadShowcase() || _trafficDirector is null || _lwCatalogs is null || _groundVehicles is null)
        {
            return;
        }

        if (GameSettings.TrafficDensity == TrafficDensityPreset.Off)
        {
            return;
        }

        if (_roadZoneSeeded)
        {
            double de = focusEastM - _roadZoneCenterE;
            double dn = focusNorthM - _roadZoneCenterN;
            if (de * de + dn * dn < GroundTrafficRescopeDistM * GroundTrafficRescopeDistM)
            {
                return;
            }
        }

        _roadZoneSeeded = true;
        _roadZoneCenterE = focusEastM;
        _roadZoneCenterN = focusNorthM;
        _roadActorCount = 0;
        _groundVehicles.ClearRoutes();
        _groundRailRouteTable ??= new TrafficRouteTable(maxHubs: 1024, maxRoutes: 512, maxRouteEdges: 65_536, maxActors: 1536);

        _roadGraph = LoadOrExtractRoadGraph(focusEastM, focusNorthM);
        _roadPlanner = _roadGraph is not null && _roadGraph.EdgeCount > 0
            ? new RoadRoutePlanner(_roadGraph)
            : null;

        MissionDate date = ResolveMissionDate() ?? new MissionDate(1944, 6, 20);
        var nav = new GlobeNavigation(_heightmap.Meta.Origin);

        BuildDestinationHubIndex(focusEastM, focusNorthM, date, nav);
        SeedMovingRoadTraffic(focusEastM, focusNorthM, date, nav, out int movingCount);
        SeedParkedGroundVehicles(focusEastM, focusNorthM, date, nav, out int parkedCount);

        GD.Print($"[living-world] road 300km zone seeded focus=({focusEastM:F0},{focusNorthM:F0}) " +
                 $"edges={_roadGraph?.EdgeCount ?? 0} hubs={_groundRailRouteTable.HubCount} " +
                 $"moving={movingCount} parked={parkedCount}");
    }

    /// <summary>Wave 3 hook: advances non-promoted Road &amp; Rail multi-edge macro actors (0 B/tick).</summary>
    internal void StepLivingWorldRoadMacro(double dtSeconds)
    {
        if (_trafficDirector is null || _groundRailRouteTable is null)
        {
            return;
        }

        _groundRailRouteTable.StepAll(
            _trafficDirector,
            dtSeconds,
            _roadGraph,
            _railGraph,
            _railState,
            _sessionDestructionState);
    }

    /// <summary>
    /// Wave 3 hook: synchronizes Tier-0 road vehicle promotion/demotion and damage write-back
    /// against <see cref="WorldTrafficDirector"/>.
    /// </summary>
    internal void SyncLivingWorldRoadBubble(double focusEastM, double focusNorthM, bool force = false)
    {
        if (IsStagedRoadShowcase() || _trafficDirector is null || _groundVehicles is null || _lwCatalogs is null)
        {
            return;
        }

        EnsureLivingWorldRoadsSeeded(focusEastM, focusNorthM);

        if (!force)
        {
            _roadBubbleSyncAccumSec += LivingWorldSubStepSec;
            if (_roadBubbleSyncAccumSec < RoadBubbleSyncIntervalSec)
            {
                return;
            }

            _roadBubbleSyncAccumSec = 0.0;
        }

        for (int i = 0; i < _roadActorCount; i++)
        {
            ref RoadActorMeta m = ref _roadActors[i];
            if ((uint)m.DirectorIndex >= (uint)_trafficDirector.ActorCount)
            {
                continue;
            }

            ref readonly TrafficActorRecord rec = ref _trafficDirector.GetActor(m.DirectorIndex);
            if (rec.IsDead)
            {
                if (m.Promoted)
                {
                    _groundVehicles.RemoveVehicle(m.ActorId);
                    m.Promoted = false;
                }
                continue;
            }

            if (rec.IsPromoted && !m.Promoted)
            {
                PromoteRoadActorToTier0(ref m, in rec);
            }
            else if (!rec.IsPromoted && m.Promoted)
            {
                DemoteRoadActorFromTier0(ref m);
            }
            else if (m.Promoted)
            {
                SyncPromotedRoadActorToDirector(ref m);
            }
        }
    }

    /// <summary>
    /// Wave 3 hook: forwards gun/cannon projectile segment hits to promoted Tier-0 road vehicles
    /// and articulated train cars (physical friendly fire, Spec 0071, 0 B/tick).
    /// </summary>
    internal int ForwardProjectileHitsToGroundAndRail(
        Vec3 worldSegStart,
        Vec3 worldSegEnd,
        double caliberMm,
        double penetrationMmRha,
        AmmunitionKind ammoKind,
        double kineticDamage,
        double explosiveMassKg,
        bool incendiary)
    {
        if (!_livingWorldEnabled)
        {
            return 0;
        }

        Vec3 segStart = worldSegStart;
        Vec3 segEnd = worldSegEnd;
        if (_globe)
        {
            if (!GlobeStructureImpactAdapter.TryEcefToTheatreLocal(
                    worldSegStart, _heightmap.Meta.Origin, GlobeRender.Datum, out segStart)
                || !GlobeStructureImpactAdapter.TryEcefToTheatreLocal(
                    worldSegEnd, _heightmap.Meta.Origin, GlobeRender.Datum, out segEnd))
            {
                return 0;
            }
        }

        double minX = DeterministicMath.Min(segStart.X, segEnd.X) - 18.0;
        double maxX = DeterministicMath.Max(segStart.X, segEnd.X) + 18.0;
        double minY = DeterministicMath.Min(segStart.Y, segEnd.Y) - 18.0;
        double maxY = DeterministicMath.Max(segStart.Y, segEnd.Y) + 18.0;
        int hits = 0;

        if (_groundVehicles is not null)
        {
            ReadOnlySpan<GroundVehicleInstance> vehicles = _groundVehicles.Vehicles;
            for (int i = 0; i < vehicles.Length; i++)
            {
                ref readonly GroundVehicleInstance v = ref vehicles[i];
                if (!v.Active || v.Damage.IsDestroyed) continue;
                Vec3 p = v.WorldPosition;
                if (p.X < minX || p.X > maxX || p.Y < minY || p.Y > maxY) continue;

                if (_groundVehicles.ApplyProjectileHit(
                        i, segStart, segEnd, caliberMm, penetrationMmRha, ammoKind,
                        kineticDamage, explosiveMassKg, incendiary, out _))
                {
                    hits++;
                    SyncVehicleDamageNow(v.ActorId, in _groundVehicles.GetVehicleRef(i));
                }
            }
        }

        if (_trains is not null)
        {
            for (int c = 0; c < _trains.Count; c++)
            {
                TrainConsist consist = _trains.GetConsist(c);
                for (int k = 0; k < consist.CarCount; k++)
                {
                    ref readonly RailCarInstance car = ref consist.Cars[k];
                    if (car.InTunnel || car.Damage.IsDestroyed) continue;
                    Vec3 p = car.WorldPosition;
                    if (p.X < minX || p.X > maxX || p.Y < minY || p.Y > maxY) continue;

                    if (_trains.ApplyProjectileHit(
                            c, k, segStart, segEnd, caliberMm, penetrationMmRha, ammoKind,
                            kineticDamage, explosiveMassKg, incendiary, out _))
                    {
                        hits++;
                        if (_trafficDirector is not null)
                        {
                            int dIdx = _trafficDirector.GetActorIndexById(consist.ActorId);
                            if (dIdx >= 0)
                            {
                                ushort alive = consist.ComputeAliveCarMask();
                                if (alive == 0)
                                {
                                    _trafficDirector.MarkActorDead(consist.ActorId, (uint)_tick);
                                }
                                else
                                {
                                    _trafficDirector.TrySyncActorDamage(
                                        dIdx, alive, consist.ComputeDamageSummary(), inCombat: true, (uint)_tick);
                                }
                            }
                        }
                    }
                }
            }
        }

        return hits;
    }

    private void SyncVehicleDamageNow(ulong actorId, in GroundVehicleInstance v)
    {
        if (_trafficDirector is null)
        {
            return;
        }

        int dIdx = _trafficDirector.GetActorIndexById(actorId);
        if (dIdx < 0)
        {
            return;
        }

        if (v.Damage.IsDestroyed)
        {
            _trafficDirector.MarkActorDead(actorId, (uint)_tick);
            return;
        }

        ushort dmgSummary = (ushort)(((int)v.Damage.Stage & 0x3) << 12);
        _trafficDirector.TrySyncActorDamage(dIdx, aliveMask: 1, dmgSummary, inCombat: true, (uint)_tick);
    }

    private RoadNetworkGraph? LoadOrExtractRoadGraph(double focusE, double focusN)
    {
        if (_structures is not null)
        {
            List<string> sidecars = _structures.FindOverlappingTrafficSidecars(
                "roads.isrd", focusE, focusN, GroundTrafficZoneRadiusM);
            if (sidecars.Count == 1)
            {
                RoadNetworkGraph? g = StructureStreamer.TryLoadRoadGraphFile(sidecars[0]);
                if (g is not null) return g;
            }
            else if (sidecars.Count > 1)
            {
                RoadNetworkGraph? merged = StructureStreamer.TryLoadAndMergeRoadGraphs(sidecars);
                if (merged is not null) return merged;
            }
        }

        if (FileAccess.FileExists(DefaultRoadNetworkPath))
        {
            RoadNetworkGraph? def = StructureStreamer.TryLoadRoadGraphFile(DefaultRoadNetworkPath);
            if (def is not null && StructureStreamer.HasRoadNodeWithin(def, focusE, focusN, GroundTrafficZoneRadiusM))
            {
                return def;
            }
        }

        return _structures?.ExtractLocalRoadGraph(focusE, focusN, 65_000.0, includeTertiary: true);
    }

    private void BuildDestinationHubIndex(double focusE, double focusN, MissionDate date, GlobeNavigation nav)
    {
        if (_groundRailRouteTable is null || _lwCatalogs is null)
        {
            return;
        }

        double rSq = GroundTrafficZoneRadiusM * GroundTrafficZoneRadiusM;
        uint nextHubId = 1u;

        void TryAddHub(TrafficHubKind kind, double eM, double nM, string name, int railNodeOverride = -1)
        {
            double de = eM - focusE;
            double dn = nM - focusN;
            if (de * de + dn * dn > rSq) return;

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

        // 1. Railway stations & yards from ISRN.
        if (_railGraph is not null)
        {
            ReadOnlySpan<RailYardRecord> yards = _railGraph.Yards;
            for (int i = 0; i < yards.Length; i++)
            {
                TrafficHubKind k = yards[i].Kind == RailYardKind.PortTerminal
                    ? TrafficHubKind.Port
                    : (yards[i].Kind == RailYardKind.Depot ? TrafficHubKind.Depot : TrafficHubKind.Station);
                TryAddHub(k, yards[i].EastM, yards[i].NorthM, yards[i].Name, (int)yards[i].AnchorNodeIndex);
            }
        }

        // 2. Active WW2 airfields.
        AirfieldPlacementSpec[] airfields = Airfield.RegisteredAirfields;
        for (int i = 0; i < airfields.Length; i++)
        {
            TryAddHub(TrafficHubKind.Airfield, airfields[i].CenterEast, airfields[i].CenterNorth, airfields[i].Id);
        }

        // 3. Cities/towns from start_locations.json.
        IReadOnlyList<StartLocationEntry> starts = TheatreCatalog.StartLocations;
        for (int i = 0; i < starts.Count; i++)
        {
            if (starts[i].Kind != StartLocationKind.City) continue;
            Vec3 p = nav.ToGrid(GlobeGeodesy.Geodetic.FromDegrees(starts[i].Latitude, starts[i].Longitude));
            TryAddHub(TrafficHubKind.Town, p.X, p.Y, starts[i].Label);
        }

        // 4. Maritime ports from berth clusters.
        var seenHarbours = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        for (int i = 0; i < _lwCatalogs.MaritimeBerths.Count; i++)
        {
            ref readonly MaritimeBerth b = ref _lwCatalogs.MaritimeBerths.GetBerth(i);
            if (!seenHarbours.Add(b.Harbour)) continue;
            TryAddHub(TrafficHubKind.Port, b.EastMeters, b.NorthMeters, b.Harbour);
        }

        // 5. Strategic depots/facilities.
        ReadOnlySpan<StrategicFacilitySpec> facs = _lwCatalogs.StrategicFacilities.Facilities;
        for (int i = 0; i < facs.Length; i++)
        {
            Vec3 p = nav.ToGrid(GlobeGeodesy.Geodetic.FromDegrees(facs[i].Latitude, facs[i].Longitude));
            TryAddHub(TrafficHubKind.Depot, p.X, p.Y, facs[i].Slug);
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
        for (int i = 0; i < _groundRailRouteTable.HubCount; i++)
        {
            if (_groundRailRouteTable.GetHub(i).RoadNodeIndex >= 0)
            {
                roadHubs.Add(i);
            }
        }

        ulong nextActorId = 200_000UL;
        int routesCreated = 0;

        // 1. Plan hub-to-hub routes between same-faction hubs (stations/towns/ports/airfields/depots).
        for (int attempt = 0; attempt < targetRoutes * 5 && routesCreated < targetRoutes && roadHubs.Count >= 2; attempt++)
        {
            if (_roadActorCount >= MaxRoadMeta - 4 || _trafficDirector.ActorCount >= _trafficDirector.MaxActors - 4)
            {
                break;
            }

            int hA = roadHubs[(int)(rng.NextUInt64() % (ulong)roadHubs.Count)];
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
            if (dSq < 4_000.0 * 4_000.0 || dSq > 160_000.0 * 160_000.0)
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
            bool rev = (routesCreated & 1) == 1;
            double speedMs = convoySize == 1 ? 13.5 : 10.5;
            double dwellSec = 45.0 + (routesCreated % 4) * 20.0;

            for (int v = 0; v < convoySize; v++)
            {
                if (_roadActorCount >= MaxRoadMeta || _trafficDirector.ActorCount >= _trafficDirector.MaxActors) break;
                string archId = PickRoadArchetype(_lwCatalogs.Vehicles, fac, date, convoySize == 1, v, routesCreated);
                if (string.IsNullOrEmpty(archId)) continue;

                double prog = DeterministicMath.Clamp(baseProg - v * 35.0, 10.0, totalLen - 10.0);
                if (RegisterMovingRoadActor(nextActorId++, routeIdx, archId, fac, prog, speedMs, dwellSec, rev, rng.NextUInt64()))
                {
                    spawnedCount++;
                }
            }

            routesCreated++;
        }

        // 2. Fallback corridor seeding directly from road graph edges if hub-to-hub routes were sparse.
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

    private bool RegisterMovingRoadActor(
        ulong actorId,
        int routeIdx,
        string archetypeId,
        TrafficFaction faction,
        double progressM,
        double speedMs,
        double dwellSec,
        bool reverse,
        ulong seed)
    {
        if (_trafficDirector is null || _groundRailRouteTable is null || _roadGraph is null || string.IsNullOrEmpty(archetypeId))
        {
            return false;
        }

        _groundRailRouteTable.SampleRoutePose(
            routeIdx, progressM, reverse, _roadGraph, null,
            out double eastM, out double northM, out double headingRad, out _);
        double routeLen = _groundRailRouteTable.GetRoute(routeIdx).TotalLengthM;

        var rec = new TrafficActorRecord
        {
            ActorId = actorId,
            RouteId = (uint)routeIdx,
            ArchetypeId = 1u,
            ProgressMeters = progressM,
            EastMeters = eastM,
            NorthMeters = northM,
            AltitudeMeters = 0,
            SpeedCmS = (int)DeterministicMath.Floor(speedMs * 100.0 + 0.5),
            Domain = TrafficDomain.Road,
            Faction = faction,
            AliveMask = 1,
            Flags = TrafficActorFlags.ExternalMacro,
        };
        int dirIdx = _trafficDirector.RegisterActor(in rec, routeLen, headingRad, externalMacro: true);
        int macroSlot = _groundRailRouteTable.RegisterActor(
            actorId, dirIdx, routeIdx, TrafficDomain.Road, progressM, speedMs, dwellSec, reverse, isParked: false);
        if (macroSlot < 0)
        {
            return false;
        }

        _roadActors[_roadActorCount++] = new RoadActorMeta
        {
            ActorId = actorId,
            DirectorIndex = dirIdx,
            MacroSlot = macroSlot,
            RouteIndex = routeIdx,
            ArchetypeId = archetypeId,
            EastM = eastM,
            NorthM = northM,
            YawRad = CompassToEnuYaw(headingRad),
            CruiseSpeedMs = speedMs,
            DwellDurationSec = dwellSec,
            IsParked = false,
            Promoted = false,
            SimRouteIndex = -1,
            Seed = seed,
        };
        return true;
    }

    private void SeedParkedGroundVehicles(
        double focusE,
        double focusN,
        MissionDate date,
        GlobeNavigation nav,
        out int parkedCount)
    {
        parkedCount = 0;
        if (_trafficDirector is null || _groundRailRouteTable is null || _lwCatalogs is null)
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
        int maxParked = (int)Math.Round(240 * densityScale);
        if (maxParked <= 0)
        {
            return;
        }

        var rng = new DeterministicRandom(0x5041_524B_3030_0072UL ^ (ulong)(uint)date.Packed);
        ulong nextActorId = 300_000UL;
        double rSq = GroundTrafficZoneRadiusM * GroundTrafficZoneRadiusM;

        // 1. Airfield aprons/dispersals (strictly outside runway clear zones, dry, obstacle-free).
        AirfieldPlacementSpec[] airfields = Airfield.RegisteredAirfields;
        for (int a = 0; a < airfields.Length && parkedCount < maxParked / 2; a++)
        {
            AirfieldPlacementSpec af = airfields[a];
            double dSq = (af.CenterEast - focusE) * (af.CenterEast - focusE) + (af.CenterNorth - focusN) * (af.CenterNorth - focusN);
            if (dSq > rSq) continue;

            GlobeGeodesy.Geodetic geo = nav.FromGrid(new Vec3(af.CenterEast, af.CenterNorth, 0.0));
            TrafficFaction fac = _lwCatalogs.Frontlines.ResolveFaction(
                date, geo.Longitude * (180.0 / Math.PI), geo.Latitude * (180.0 / Math.PI));
            double apronYaw = DeterministicMath.Atan2(af.FwdN, af.FwdE);

            for (int slot = 0; slot < 4 && parkedCount < maxParked / 2; slot++)
            {
                double side = (slot & 1) == 0 ? 1.0 : -1.0;
                double lateral = af.HalfWidthMeters + 85.0 + (slot / 2) * 28.0;
                double along = (slot - 1.5) * 45.0;
                double pe = af.CenterEast + af.FwdE * along + af.RightE * (side * lateral);
                double pn = af.CenterNorth + af.FwdN * along + af.RightN * (side * lateral);

                if (!IsSafeParkedGroundSpot(pe, pn, checkAirfieldClearZone: true)) continue;
                string archId = PickParkedArchetype(_lwCatalogs.Vehicles, fac, date, TrafficHubKind.Airfield, slot);
                if (RegisterParkedRoadActor(nextActorId++, archId, fac, pe, pn, apronYaw, rng.NextUInt64()))
                {
                    parkedCount++;
                }
            }
        }

        // 2. Railway stations, ports, depots, and town road pull-offs.
        for (int h = 0; h < _groundRailRouteTable.HubCount && parkedCount < maxParked; h++)
        {
            ref readonly TrafficHub hub = ref _groundRailRouteTable.GetHub(h);
            if (hub.Kind == TrafficHubKind.Airfield) continue;

            int perHub = hub.Kind is TrafficHubKind.Station or TrafficHubKind.Port ? 3 : 2;
            for (int k = 0; k < perHub && parkedCount < maxParked; k++)
            {
                if (_roadActorCount >= MaxRoadMeta || _trafficDirector.ActorCount >= _trafficDirector.MaxActors) return;
                double ang = (k * 2.09439510239) + (h * 0.37);
                double dist = hub.Kind == TrafficHubKind.Port ? 90.0 + k * 24.0 : 45.0 + k * 22.0;
                double pe = hub.EastM + DeterministicMath.Cos(ang) * dist;
                double pn = hub.NorthM + DeterministicMath.Sin(ang) * dist;
                double yaw = ang + DeterministicMath.Pi * 0.5;

                // Prefer snapping close to a real road edge shoulder when available.
                if (_roadGraph is not null && hub.RoadNodeIndex >= 0 && _roadGraph.OutgoingEdgeCount(hub.RoadNodeIndex) > 0)
                {
                    int edgeIdx = _roadGraph.OutgoingEdgeAt(hub.RoadNodeIndex, k % _roadGraph.OutgoingEdgeCount(hub.RoadNodeIndex));
                    double len = _roadGraph.GetEdge(edgeIdx).LengthMeters;
                    _roadGraph.SampleEdge(edgeIdx, DeterministicMath.Clamp(30.0 + k * 16.0, 0.0, len),
                        out double re, out double rn, out double hdg);
                    double enuYaw = CompassToEnuYaw(hdg);
                    double rightE = DeterministicMath.Sin(enuYaw);
                    double rightN = -DeterministicMath.Cos(enuYaw);
                    pe = re + rightE * 5.2;
                    pn = rn + rightN * 5.2;
                    yaw = enuYaw;
                }

                if (!IsSafeParkedGroundSpot(pe, pn, checkAirfieldClearZone: true)) continue;
                string archId = PickParkedArchetype(_lwCatalogs.Vehicles, hub.Faction, date, hub.Kind, k);
                if (RegisterParkedRoadActor(nextActorId++, archId, hub.Faction, pe, pn, yaw, rng.NextUInt64()))
                {
                    parkedCount++;
                }
            }
        }
    }

    private bool IsSafeParkedGroundSpot(double eastM, double northM, bool checkAirfieldClearZone)
    {
        if (checkAirfieldClearZone && Airfield.IsInClearZone(eastM, northM, margin: 28.0))
        {
            return false;
        }

        if (_navWaterQuery is not null)
        {
            _navWaterQuery.SampleWater(eastM, northM, out WaterSample ws);
            if (ws.IsWater)
            {
                return false;
            }
        }

        double h = _heightmap.HeightAt(eastM, northM);
        if (!double.IsFinite(h) || h < 0.2)
        {
            return false;
        }

        if (_obstacles is not null && _obstacles.Intersects(new Vec3(eastM, northM, h + 1.5)))
        {
            return false;
        }

        return true;
    }

    private bool RegisterParkedRoadActor(
        ulong actorId,
        string archetypeId,
        TrafficFaction faction,
        double eastM,
        double northM,
        double enuYawRad,
        ulong seed)
    {
        if (_trafficDirector is null || _roadActorCount >= MaxRoadMeta
            || _trafficDirector.ActorCount >= _trafficDirector.MaxActors || string.IsNullOrEmpty(archetypeId))
        {
            return false;
        }

        double compassHdg = EnuYawToCompass(enuYawRad);
        var rec = new TrafficActorRecord
        {
            ActorId = actorId,
            RouteId = uint.MaxValue,
            ArchetypeId = 2u,
            EastMeters = eastM,
            NorthMeters = northM,
            AltitudeMeters = 0,
            SpeedCmS = 0,
            Domain = TrafficDomain.Road,
            Faction = faction,
            AliveMask = 1,
            Flags = TrafficActorFlags.ExternalMacro,
        };
        int dirIdx = _trafficDirector.RegisterActor(in rec, routeLengthMeters: 0.0, headingRad: compassHdg, externalMacro: true);
        _roadActors[_roadActorCount++] = new RoadActorMeta
        {
            ActorId = actorId,
            DirectorIndex = dirIdx,
            MacroSlot = -1,
            RouteIndex = -1,
            ArchetypeId = archetypeId,
            EastM = eastM,
            NorthM = northM,
            YawRad = enuYawRad,
            CruiseSpeedMs = 0.0,
            DwellDurationSec = 0.0,
            IsParked = true,
            Promoted = false,
            SimRouteIndex = -1,
            Seed = seed,
        };
        return true;
    }

    private void PromoteRoadActorToTier0(ref RoadActorMeta m, in TrafficActorRecord rec)
    {
        if (_groundVehicles is null || _groundVehicles.Count >= _groundVehicles.Capacity)
        {
            return;
        }

        if (m.IsParked)
        {
            int idx = _groundVehicles.SpawnParked(
                m.ActorId, m.ArchetypeId, m.EastM, m.NorthM, m.YawRad, _heightmap, _heightmap as IWaterSurfaceProvider, m.Seed);
            ApplyPersistedRoadDamage(idx, in rec);
            m.Promoted = true;
            return;
        }

        if (_groundRailRouteTable is null || _roadGraph is null || m.RouteIndex < 0)
        {
            return;
        }

        if (m.SimRouteIndex < 0)
        {
            m.SimRouteIndex = BuildDrapedSimRoute(m.RouteIndex, rec.ProgressMeters, m.MacroSlot >= 0 && _groundRailRouteTable.GetActor(m.MacroSlot).Reverse);
            if (m.SimRouteIndex < 0)
            {
                return;
            }
        }

        double localProg = DeterministicMath.Clamp(
            rec.ProgressMeters, 0.0, _groundVehicles.GetRoute(m.SimRouteIndex).TotalLengthM);
        int vIdx = _groundVehicles.SpawnOnRoute(
            m.ActorId, m.ArchetypeId, m.SimRouteIndex, localProg, m.CruiseSpeedMs,
            leaderIndex: -1, desiredSpacingM: 28.0, dwellDurationSec: m.DwellDurationSec,
            seed: m.Seed, ground: _heightmap, water: _heightmap as IWaterSurfaceProvider);
        ApplyPersistedRoadDamage(vIdx, in rec);
        m.Promoted = true;
    }

    private void DemoteRoadActorFromTier0(ref RoadActorMeta m)
    {
        if (_groundVehicles is null || _trafficDirector is null)
        {
            return;
        }

        int vIdx = _groundVehicles.FindVehicleIndex(m.ActorId);
        if (vIdx >= 0)
        {
            SyncPromotedRoadActorToDirector(ref m);
            _groundVehicles.RemoveVehicle(m.ActorId);
        }

        m.Promoted = false;
    }

    private void SyncPromotedRoadActorToDirector(ref RoadActorMeta m)
    {
        if (_groundVehicles is null || _trafficDirector is null)
        {
            return;
        }

        int vIdx = _groundVehicles.FindVehicleIndex(m.ActorId);
        if (vIdx < 0)
        {
            m.Promoted = false;
            return;
        }

        ref readonly GroundVehicleInstance v = ref _groundVehicles.GetVehicleRef(vIdx);
        if (v.Damage.IsDestroyed)
        {
            _trafficDirector.MarkActorDead(m.ActorId, (uint)_tick);
            return;
        }

        double compassHdg = EnuYawToCompass(v.YawRad);
        int speedCmS = m.IsParked ? 0 : (int)DeterministicMath.Floor(v.SpeedMs * 100.0 + 0.5);
        if (m.MacroSlot >= 0 && _groundRailRouteTable is not null)
        {
            double prog = _groundVehicles.GetVehicleRouteProgressM(vIdx);
            bool rev = _groundRailRouteTable.GetActor(m.MacroSlot).Reverse;
            _groundRailRouteTable.SyncFromTier0(
                m.MacroSlot, _trafficDirector, prog, rev, v.EastM, v.NorthM, compassHdg, speedCmS, v.DwellRemainingSec);
        }
        else
        {
            _trafficDirector.TrySetActorPose(m.DirectorIndex, v.EastM, v.NorthM, 0, compassHdg, speedCmS);
        }

        bool inCombat = v.ActiveCombatTimerS > 0.0;
        ushort dmg = (ushort)(((int)v.Damage.Stage & 0x3) << 12);
        _trafficDirector.TrySyncActorDamage(m.DirectorIndex, aliveMask: 1, dmg, inCombat, (uint)_tick);
    }

    private void ApplyPersistedRoadDamage(int vehicleIndex, in TrafficActorRecord rec)
    {
        if (_groundVehicles is null) return;
        var stage = (VehicleDamageStage)((rec.DamageSummary >> 12) & 0x3);
        if (stage > VehicleDamageStage.Intact)
        {
            double hpFrac = stage == VehicleDamageStage.Immobilized ? 0.45 : (stage == VehicleDamageStage.Burning ? 0.2 : 0.0);
            _groundVehicles.ApplyDamageSummary(vehicleIndex, stage, hpFrac);
        }
    }

    private int BuildDrapedSimRoute(int macroRouteIdx, double focusProgressM, bool reverse)
    {
        if (_groundVehicles is null || _groundRailRouteTable is null || _roadGraph is null)
        {
            return -1;
        }

        int edgeCnt = _groundRailRouteTable.CopyRouteEdges(macroRouteIdx, _roadAStarEdgesScratch, _roadAStarFwdScratch);
        if (edgeCnt <= 0)
        {
            return -1;
        }

        _roadDrapeScratch.Clear();
        double minS = Math.Max(0.0, focusProgressM - RoadTier0WindowHalfM);
        double maxS = focusProgressM + RoadTier0WindowHalfM;
        double cumS = 0.0;

        for (int i = 0; i < edgeCnt; i++)
        {
            int eIdx = _roadAStarEdgesScratch[i];
            bool fwd = _roadAStarFwdScratch[i] ^ reverse;
            ref readonly RoadEdge edge = ref _roadGraph.GetEdge(eIdx);
            double edgeLen = edge.LengthMeters;
            bool inWindow = (cumS + edgeLen >= minS && cumS <= maxS) || edgeCnt <= 4;
            cumS += edgeLen;
            if (!inWindow) continue;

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

    private static string PickRoadArchetype(
        GroundVehicleCatalog catalog,
        TrafficFaction faction,
        MissionDate date,
        bool civilianSingle,
        int slotInConvoy,
        int variant)
    {
        if (civilianSingle)
        {
            return PickActiveVehicle(catalog, date, "civ_sedan_1939",
                faction == TrafficFaction.Axis ? "kubelwagen_82" : "willys_mb");
        }

        if (faction == TrafficFaction.Axis)
        {
            return (slotInConvoy, variant % 4) switch
            {
                (0, 0) => PickActiveVehicle(catalog, date, "kubelwagen_82", "opel_blitz_36"),
                (0, 1) => PickActiveVehicle(catalog, date, "sdkfz_251", "opel_blitz_36"),
                (0, 2) => PickActiveVehicle(catalog, date, "panzer_iv_h", "sdkfz_234", "opel_blitz_36"),
                (1, 0) => PickActiveVehicle(catalog, date, "opel_blitz_36"),
                (1, 1) => PickActiveVehicle(catalog, date, "opel_blitz_tanker", "opel_blitz_36"),
                (1, 2) => PickActiveVehicle(catalog, date, "sdkfz_7", "opel_blitz_36"),
                (2, _) => PickActiveVehicle(catalog, date, "wirbelwind", "opel_blitz_tanker", "opel_blitz_36"),
                _ => PickActiveVehicle(catalog, date, "opel_blitz_36", "civ_sedan_1939"),
            };
        }

        if (faction == TrafficFaction.Neutral)
        {
            return PickActiveVehicle(catalog, date, "civ_sedan_1939", "cckw_353", "opel_blitz_36");
        }

        return (slotInConvoy, variant % 4) switch
        {
            (0, 0) => PickActiveVehicle(catalog, date, "willys_mb", "cckw_353"),
            (0, 1) => PickActiveVehicle(catalog, date, "m3_halftrack", "cckw_353"),
            (0, 2) => PickActiveVehicle(catalog, date, "sherman_m4", "m3_halftrack", "cckw_353"),
            (1, 0) => PickActiveVehicle(catalog, date, "cckw_353"),
            (1, 1) => PickActiveVehicle(catalog, date, "bedford_bowser", "cckw_353"),
            (2, _) => PickActiveVehicle(catalog, date, "m16_mgmc", "bedford_bowser", "cckw_353"),
            _ => PickActiveVehicle(catalog, date, "cckw_353", "civ_sedan_1939"),
        };
    }

    private static string PickParkedArchetype(
        GroundVehicleCatalog catalog,
        TrafficFaction faction,
        MissionDate date,
        TrafficHubKind kind,
        int slot)
    {
        if (faction == TrafficFaction.Neutral)
        {
            return PickActiveVehicle(catalog, date, "civ_sedan_1939", "cckw_353", "opel_blitz_36");
        }

        bool isAxis = faction == TrafficFaction.Axis;
        if (kind == TrafficHubKind.Airfield)
        {
            return (slot % 4) switch
            {
                0 => PickActiveVehicle(catalog, date, isAxis ? "opel_blitz_tanker" : "bedford_bowser", isAxis ? "opel_blitz_36" : "cckw_353"),
                1 => PickActiveVehicle(catalog, date, isAxis ? "opel_blitz_36" : "cckw_353"),
                2 => PickActiveVehicle(catalog, date, isAxis ? "kubelwagen_82" : "willys_mb", isAxis ? "opel_blitz_36" : "cckw_353"),
                _ => PickActiveVehicle(catalog, date, isAxis ? "wirbelwind" : "m16_mgmc", isAxis ? "sdkfz_251" : "m3_halftrack", isAxis ? "opel_blitz_36" : "cckw_353"),
            };
        }

        if (kind is TrafficHubKind.Station or TrafficHubKind.Port or TrafficHubKind.Depot)
        {
            return (slot % 3) switch
            {
                0 => PickActiveVehicle(catalog, date, isAxis ? "opel_blitz_36" : "cckw_353"),
                1 => PickActiveVehicle(catalog, date, isAxis ? "opel_blitz_tanker" : "bedford_bowser", isAxis ? "opel_blitz_36" : "cckw_353"),
                _ => PickActiveVehicle(catalog, date, isAxis ? "sdkfz_7" : "m3_halftrack", isAxis ? "opel_blitz_36" : "cckw_353"),
            };
        }

        return (slot % 2 == 0)
            ? PickActiveVehicle(catalog, date, "civ_sedan_1939", isAxis ? "kubelwagen_82" : "willys_mb")
            : PickActiveVehicle(catalog, date, isAxis ? "opel_blitz_36" : "cckw_353", "civ_sedan_1939");
    }

    private static string PickActiveVehicle(GroundVehicleCatalog catalog, MissionDate date, params string[] ids)
    {
        for (int i = 0; i < ids.Length; i++)
        {
            if (catalog.TryGetById(ids[i], out VehicleArchetype arch) && arch.IsActiveOn(date))
            {
                return ids[i];
            }
        }

        for (int i = 0; i < ids.Length; i++)
        {
            if (catalog.TryGetIndex(ids[i], out _))
            {
                return ids[i];
            }
        }

        return string.Empty;
    }

    private static double CompassToEnuYaw(double compassRad) =>
        DeterministicMath.Atan2(DeterministicMath.Cos(compassRad), DeterministicMath.Sin(compassRad));

    private static double EnuYawToCompass(double enuYawRad) =>
        DeterministicMath.Atan2(DeterministicMath.Cos(enuYawRad), DeterministicMath.Sin(enuYawRad));
}
