using System;
using System.Collections.Generic;
using System.Threading.Tasks;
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
    private const double RoadTopUpMoveDistM = 12_000.0;
    private const double RoadTopUpEmergencyMoveDistM = 6_000.0;
    private const double RoadTopUpRecycleMinDistM = 35_000.0;
    private const int RoadTopUpMaxConvoysPerSync = 4;
    private const string DefaultRoadNetworkPath = "res://assets/traffic/road_france_england.isrd";
    private const int MaxRoadMeta = 1024;
    private const int MaxAStarRoadEdges = 4096;
    private const double RoadTier0WindowHalfM = 14_000.0;
    private const int MaxRoadDrapeJobs = 6;
    private const double VehicleGroundReachM = 100.0;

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
        public double SimRouteWindowStartM;
        public double SimRouteWindowEndM;
        public bool SimRouteReversed;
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
    private double _roadTopUpCenterE;
    private double _roadTopUpCenterN;
    private bool _roadTopUpInitialized;
    private int _roadTopUpSerial;
    private double _roadBubbleSyncAccumSec;
    private readonly int[] _roadAStarEdgesScratch = new int[MaxAStarRoadEdges];
    private readonly bool[] _roadAStarFwdScratch = new bool[MaxAStarRoadEdges];
    private readonly List<(ulong ActorId, int DirectorIndex, int MacroSlot)> _recyclableMovingRoadSlots = new(256);
    private readonly List<(ulong ActorId, int DirectorIndex)> _recyclableParkedRoadSlots = new(256);

    /// <summary>A road route being laid on the ground by a worker, see <see cref="TryGetDrapedSimRoute"/>.</summary>
    private sealed record RoadDrapeJob(Task<RoadEdgeSpan[]> Work, double WindowStartM, double WindowEndM);

    private readonly Dictionary<(int Route, bool Reverse), RoadDrapeJob> _roadDrapeJobs = new();

    private bool IsStagedRoadShowcase() =>
        _lwShowcaseScenario is "convoy-strike" or "convoy-interdiction";

    /// <summary>Wave 3 hook: resets 300 km road &amp; shared route-table state on flight reset.</summary>
    internal void ResetLivingWorldRoadZone()
    {
        _roadActorCount = 0;
        _roadZoneSeeded = false;
        _roadTopUpInitialized = false;
        _roadTopUpSerial = 0;
        _roadBubbleSyncAccumSec = 0.0;
        _recyclableMovingRoadSlots.Clear();
        _recyclableParkedRoadSlots.Clear();
        _roadDrapeJobs.Clear();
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

    /// <summary>Wave 3 hook: lazily seeds both 300 km rail and road zones around resolved spawn.</summary>
    internal void EnsureLivingWorldRoadAndRailSeeded(double focusEastM, double focusNorthM)
    {
        // Load regional ISRN rail graph first so BuildDestinationHubIndex sees local railway stations across all of Europe.
        EnsureLivingWorldTrainsSeeded(focusEastM, focusNorthM);
        EnsureLivingWorldRoadsSeeded(focusEastM, focusNorthM);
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

            // Rescope cleanly without leaking actor slots in WorldTrafficDirector or TrafficRouteTable.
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
                    continue;
                }

                if (rec.IsPromoted)
                {
                    _trafficDirector.ForceDemoteActor(m.DirectorIndex);
                }

                if (m.IsParked)
                {
                    _recyclableParkedRoadSlots.Add((m.ActorId, m.DirectorIndex));
                }
                else if (m.MacroSlot >= 0)
                {
                    _recyclableMovingRoadSlots.Add((m.ActorId, m.DirectorIndex, m.MacroSlot));
                }
            }
        }

        _roadZoneSeeded = true;
        _roadZoneCenterE = focusEastM;
        _roadZoneCenterN = focusNorthM;
        _roadTopUpCenterE = focusEastM;
        _roadTopUpCenterN = focusNorthM;
        _roadTopUpInitialized = true;
        _roadActorCount = 0;
        _roadDrapeJobs.Clear();
        _groundVehicles.ClearRoutes();
        _groundRailRouteTable ??= new TrafficRouteTable(maxHubs: 1024, maxRoutes: 1024, maxRouteEdges: 131_072, maxActors: 2048);
        _groundRailRouteTable.ClearHubs();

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

        int activeMovingTier0 = 0;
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
                PromoteRoadActorToTier0(ref m, in rec, wait: force);
            }
            else if (!rec.IsPromoted && m.Promoted)
            {
                DemoteRoadActorFromTier0(ref m);
            }
            else if (m.Promoted)
            {
                SyncPromotedRoadActorToDirector(ref m);
            }

            if (m.Promoted && !m.IsParked)
            {
                activeMovingTier0++;
            }
        }

        if (!force && _roadTopUpInitialized && _roadGraph is not null && _roadPlanner is not null)
        {
            int targetMoving = TargetMovingTier0Road(GameSettings.TrafficDensity);
            if (targetMoving > 0 && activeMovingTier0 < targetMoving)
            {
                double tde = focusEastM - _roadTopUpCenterE;
                double tdn = focusNorthM - _roadTopUpCenterN;
                double moveDistSq = tde * tde + tdn * tdn;
                bool normalShift = moveDistSq >= RoadTopUpMoveDistM * RoadTopUpMoveDistM;
                bool lowShift = activeMovingTier0 < targetMoving / 2
                    && moveDistSq >= RoadTopUpEmergencyMoveDistM * RoadTopUpEmergencyMoveDistM;
                if (normalShift || lowShift)
                {
                    TopUpLocalRoadTraffic(focusEastM, focusNorthM, targetMoving - activeMovingTier0);
                }
            }
        }
    }

    private static int TargetMovingTier0Road(TrafficDensityPreset density) => density switch
    {
        TrafficDensityPreset.Off => 0,
        TrafficDensityPreset.Low => 18,
        TrafficDensityPreset.High => 54,
        _ => 36,
    };

    private void ForwardLivingWorldGunProjectiles()
    {
        if (!_livingWorldEnabled || _sim is null)
        {
            return;
        }

        bool hasTargets = (_groundVehicles is { Count: > 0 }) || (_trains is { Count: > 0 }) || _vessels.Count > 0 || HasStrategicGunTargets();
        if (!hasTargets)
        {
            _lwPlayerForwardedImpactSeq = _sim.Weapons.ImpactEventTotal;
            return;
        }

        bool anyActiveProj = _sim.Weapons.Projectiles.Count > 0;
        if (!anyActiveProj)
        {
            for (int i = 0; i < _enemies.Count; i++)
            {
                if (_enemies[i].Sim.Weapons.Projectiles.Count > 0) { anyActiveProj = true; break; }
            }
        }
        if (!anyActiveProj)
        {
            for (int i = 0; i < _wingmen.Count; i++)
            {
                if (_wingmen[i].Sim.Weapons.Projectiles.Count > 0) { anyActiveProj = true; break; }
            }
        }

        bool hasPlayerImpacts = _lwPlayerForwardedImpactSeq != _sim.Weapons.ImpactEventTotal;
        if (!anyActiveProj && !hasPlayerImpacts)
        {
            return;
        }

        if (!TryComputeGroundAndRailTargetBounds(
                out double tMinX, out double tMaxX, out double tMinY, out double tMaxY, out double tMaxZ))
        {
            _lwPlayerForwardedImpactSeq = _sim.Weapons.ImpactEventTotal;
            return;
        }

        bool hasGlobeAltGate = false;
        Vec3 globeOriginEcef = default;
        Vec3 globeUpEcef = default;
        double globeMaxUp = double.PositiveInfinity;
        if (_globe && _renderOrigin.Globe is { } globe)
        {
            double cx = 0.5 * (tMinX + tMaxX);
            double cy = 0.5 * (tMinY + tMaxY);
            GlobeGeodesy.Frame f = globe.SurfaceAt(cx, cy);
            globeOriginEcef = f.Origin;
            globeUpEcef = f.Up;
            globeMaxUp = tMaxZ + 40.0;
            hasGlobeAltGate = true;
        }

        ForwardSimWeaponsToGroundAndRail(
            _sim.Weapons, ref _lwPlayerForwardedImpactSeq, includeImpacts: true,
            tMinX, tMaxX, tMinY, tMaxY, tMaxZ, hasGlobeAltGate, globeOriginEcef, globeUpEcef, globeMaxUp);
        for (int i = 0; i < _enemies.Count; i++)
        {
            WeaponSystem ew = _enemies[i].Sim.Weapons;
            if (ew.Projectiles.Count > 0)
            {
                long unused = ew.ImpactEventTotal;
                ForwardSimWeaponsToGroundAndRail(
                    ew, ref unused, includeImpacts: false,
                    tMinX, tMaxX, tMinY, tMaxY, tMaxZ, hasGlobeAltGate, globeOriginEcef, globeUpEcef, globeMaxUp);
            }
        }
        for (int i = 0; i < _wingmen.Count; i++)
        {
            WeaponSystem ww = _wingmen[i].Sim.Weapons;
            if (ww.Projectiles.Count > 0)
            {
                long unused = ww.ImpactEventTotal;
                ForwardSimWeaponsToGroundAndRail(
                    ww, ref unused, includeImpacts: false,
                    tMinX, tMaxX, tMinY, tMaxY, tMaxZ, hasGlobeAltGate, globeOriginEcef, globeUpEcef, globeMaxUp);
            }
        }
    }

    private bool TryComputeGroundAndRailTargetBounds(
        out double minX, out double maxX, out double minY, out double maxY, out double maxZ)
    {
        minX = double.PositiveInfinity;
        maxX = double.NegativeInfinity;
        minY = double.PositiveInfinity;
        maxY = double.NegativeInfinity;
        maxZ = double.NegativeInfinity;
        bool any = false;

        if (_groundVehicles is not null)
        {
            ReadOnlySpan<GroundVehicleInstance> vehicles = _groundVehicles.Vehicles;
            for (int i = 0; i < vehicles.Length; i++)
            {
                ref readonly GroundVehicleInstance v = ref vehicles[i];
                if (!v.Active || v.Damage.IsDestroyed) continue;
                Vec3 p = v.WorldPosition;
                if (p.X < minX) minX = p.X;
                if (p.X > maxX) maxX = p.X;
                if (p.Y < minY) minY = p.Y;
                if (p.Y > maxY) maxY = p.Y;
                if (p.Z > maxZ) maxZ = p.Z;
                any = true;
            }
        }

        if (_trains is not null)
        {
            for (int c = 0; c < _trains.Count; c++)
            {
                TrainConsist consist = _trains.GetConsist(c);
                if (consist.BoundsValid)
                {
                    if (consist.BoundsMinX < minX) minX = consist.BoundsMinX;
                    if (consist.BoundsMaxX > maxX) maxX = consist.BoundsMaxX;
                    if (consist.BoundsMinY < minY) minY = consist.BoundsMinY;
                    if (consist.BoundsMaxY > maxY) maxY = consist.BoundsMaxY;
                    if (consist.BoundsMaxZ > maxZ) maxZ = consist.BoundsMaxZ;
                    any = true;
                    continue;
                }

                for (int k = 0; k < consist.CarCount; k++)
                {
                    ref readonly RailCarInstance car = ref consist.Cars[k];
                    if (car.InTunnel || car.Damage.IsDestroyed) continue;
                    Vec3 p = car.WorldPosition;
                    if (p.X < minX) minX = p.X;
                    if (p.X > maxX) maxX = p.X;
                    if (p.Y < minY) minY = p.Y;
                    if (p.Y > maxY) maxY = p.Y;
                    if (p.Z > maxZ) maxZ = p.Z;
                    any = true;
                }
            }
        }

        IncludeMaritimeVesselBounds(ref minX, ref maxX, ref minY, ref maxY, ref maxZ, ref any);
        IncludeStrategicFacilityBounds(ref minX, ref maxX, ref minY, ref maxY, ref maxZ, ref any);
        return any;
    }

    private void ForwardSimWeaponsToGroundAndRail(
        WeaponSystem weapons, ref long lastImpactSeq, bool includeImpacts,
        double tMinX, double tMaxX, double tMinY, double tMaxY, double tMaxZ,
        bool hasGlobeAltGate, Vec3 globeOriginEcef, Vec3 globeUpEcef, double globeMaxUp)
    {
        double padMinX = tMinX - 18.0, padMaxX = tMaxX + 18.0;
        double padMinY = tMinY - 18.0, padMaxY = tMaxY + 18.0, padMaxZ = tMaxZ + 18.0;

        IReadOnlyList<Projectile> projectiles = weapons.Projectiles;
        for (int i = 0; i < projectiles.Count; i++)
        {
            Projectile p = projectiles[i];
            if (!p.Alive) continue;

            Vec3 segEnd = p.Position;
            Vec3 segStart = segEnd - p.Velocity * PhysicsDt;
            if (hasGlobeAltGate)
            {
                if ((segStart - globeOriginEcef).Dot(globeUpEcef) > globeMaxUp
                    && (segEnd - globeOriginEcef).Dot(globeUpEcef) > globeMaxUp)
                {
                    continue;
                }
            }
            else
            {
                if (segStart.Z > padMaxZ && segEnd.Z > padMaxZ) continue;
                if ((segStart.X < padMinX && segEnd.X < padMinX) || (segStart.X > padMaxX && segEnd.X > padMaxX)) continue;
                if ((segStart.Y < padMinY && segEnd.Y < padMinY) || (segStart.Y > padMaxY && segEnd.Y > padMaxY)) continue;
            }

            if (ForwardProjectileHitsToGroundAndRail(
                    segStart, segEnd, p.CaliberMm, p.PenetrationMmRha, p.Kind,
                    p.Damage, p.ExplosiveMassKg, p.Incendiary) > 0)
            {
                p.Alive = false;
            }
        }

        if (!includeImpacts) return;

        long total = weapons.ImpactEventTotal;
        if (lastImpactSeq > total) lastImpactSeq = total;
        long oldest = total - weapons.ImpactEventCount;
        if (lastImpactSeq < oldest) lastImpactSeq = oldest;
        while (lastImpactSeq < total)
        {
            if (weapons.TryGetImpactEvent(lastImpactSeq, out ProjectileImpactEvent imp)
                && imp.Kind == ProjectileImpactKind.Ground)
            {
                Vec3 segEnd = imp.Position;
                Vec3 segStart = segEnd - imp.Velocity * PhysicsDt;
                double pen = imp.CaliberMm >= 20.0 ? 15.0 : (imp.CaliberMm >= 12.7 ? 18.0 : 8.0);
                AmmunitionKind kind = imp.Explosive ? AmmunitionKind.HighExplosive : AmmunitionKind.Ball;
                double dmg = imp.CaliberMm >= 30.0 ? 22.0 : (imp.CaliberMm >= 20.0 ? 12.0 : (imp.CaliberMm >= 12.7 ? 5.0 : 2.0));
                double heKg = imp.Explosive ? (imp.CaliberMm >= 30.0 ? 0.075 : 0.012) : 0.0;
                ForwardProjectileHitsToGroundAndRail(
                    segStart, segEnd, imp.CaliberMm, pen, kind, dmg, heKg, imp.Explosive);
            }
            lastImpactSeq++;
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
        double minZ = DeterministicMath.Min(segStart.Z, segEnd.Z) - 18.0;
        int hits = 0;

        if (_groundVehicles is not null)
        {
            ReadOnlySpan<GroundVehicleInstance> vehicles = _groundVehicles.Vehicles;
            for (int i = 0; i < vehicles.Length; i++)
            {
                ref readonly GroundVehicleInstance v = ref vehicles[i];
                if (!v.Active || v.Damage.IsDestroyed) continue;
                Vec3 p = v.WorldPosition;
                if (p.Z < minZ || p.X < minX || p.X > maxX || p.Y < minY || p.Y > maxY) continue;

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
                if (consist.BoundsValid
                    && (consist.BoundsMaxZ < minZ
                        || consist.BoundsMaxX < minX || consist.BoundsMinX > maxX
                        || consist.BoundsMaxY < minY || consist.BoundsMinY > maxY))
                {
                    continue;
                }

                for (int k = 0; k < consist.CarCount; k++)
                {
                    ref readonly RailCarInstance car = ref consist.Cars[k];
                    if (car.InTunnel || car.Damage.IsDestroyed) continue;
                    Vec3 p = car.WorldPosition;
                    if (p.Z < minZ || p.X < minX || p.X > maxX || p.Y < minY || p.Y > maxY) continue;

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

        hits += ForwardWeaponSegmentToMaritimeVessels(segStart, segEnd, caliberMm, penetrationMmRha, kineticDamage, explosiveMassKg, incendiary);
        hits += ForwardWeaponSegmentToStrategicFacilities(segStart, segEnd, caliberMm, penetrationMmRha, kineticDamage, incendiary);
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

        if (!TheatreCatalog.IsGlobeNativeTheatre(TheatreCatalog.Resolve(_theatreRequest)) && FileAccess.FileExists(DefaultRoadNetworkPath))
        {
            RoadNetworkGraph? def = StructureStreamer.TryLoadRoadGraphFile(DefaultRoadNetworkPath);
            if (def is not null && StructureStreamer.HasRoadNodeWithin(def, focusE, focusN, GroundTrafficZoneRadiusM)) return def;
        }

        return _structures?.ExtractLocalRoadGraph(focusE, focusN, 65_000.0, includeTertiary: true);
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
        if (_trafficDirector is null || _groundRailRouteTable is null || _roadGraph is null
            || _roadActorCount >= MaxRoadMeta || string.IsNullOrEmpty(archetypeId))
        {
            return false;
        }

        _groundRailRouteTable.SampleRoutePose(
            routeIdx, progressM, reverse, _roadGraph, null,
            out double eastM, out double northM, out double headingRad, out _);
        double routeLen = _groundRailRouteTable.GetRoute(routeIdx).TotalLengthM;
        int speedCmS = (int)DeterministicMath.Floor(speedMs * 100.0 + 0.5);

        ulong assignedId = actorId;
        int dirIdx;
        int macroSlot;
        if (_recyclableMovingRoadSlots.Count > 0)
        {
            int last = _recyclableMovingRoadSlots.Count - 1;
            (assignedId, dirIdx, macroSlot) = _recyclableMovingRoadSlots[last];
            _recyclableMovingRoadSlots.RemoveAt(last);
            if (!_trafficDirector.TryReassignActor(
                    dirIdx, (uint)routeIdx, routeLen, progressM, reverse, eastM, northM, 0, headingRad, speedCmS, faction)
                || !_groundRailRouteTable.TryReassignActor(macroSlot, routeIdx, progressM, speedMs, dwellSec, reverse))
            {
                return false;
            }
        }
        else
        {
            if (_trafficDirector.ActorCount >= _trafficDirector.MaxActors)
            {
                return false;
            }

            var rec = new TrafficActorRecord
            {
                ActorId = assignedId,
                RouteId = (uint)routeIdx,
                ArchetypeId = 1u,
                ProgressMeters = progressM,
                EastMeters = eastM,
                NorthMeters = northM,
                AltitudeMeters = 0,
                SpeedCmS = speedCmS,
                Domain = TrafficDomain.Road,
                Faction = faction,
                AliveMask = 1,
                Flags = TrafficActorFlags.ExternalMacro,
            };
            dirIdx = _trafficDirector.RegisterActor(in rec, routeLen, headingRad, externalMacro: true);
            macroSlot = _groundRailRouteTable.RegisterActor(
                assignedId, dirIdx, routeIdx, TrafficDomain.Road, progressM, speedMs, dwellSec, reverse, isParked: false);
            if (macroSlot < 0)
            {
                return false;
            }
        }

        _roadActors[_roadActorCount++] = new RoadActorMeta
        {
            ActorId = assignedId,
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

        // 1. Airfield aprons/dispersals sorted nearest-first so local airfields always populate first.
        AirfieldPlacementSpec[] airfields = Airfield.RegisteredAirfields;
        var sortedAirfields = new List<(int Index, double DistSq)>(128);
        for (int a = 0; a < airfields.Length; a++)
        {
            double de = airfields[a].CenterEast - focusE;
            double dn = airfields[a].CenterNorth - focusN;
            double dSq = de * de + dn * dn;
            if (dSq <= rSq)
            {
                sortedAirfields.Add((a, dSq));
            }
        }
        sortedAirfields.Sort((a, b) => a.DistSq.CompareTo(b.DistSq));

        int localParkedCap = Math.Max(8, (int)Math.Round(40 * densityScale));
        int localParkedCount = 0;
        const double localBubbleRSq = 15_000.0 * 15_000.0;

        for (int a = 0; a < sortedAirfields.Count && parkedCount < maxParked / 2; a++)
        {
            AirfieldPlacementSpec af = airfields[sortedAirfields[a].Index];
            bool isLocal = sortedAirfields[a].DistSq <= localBubbleRSq;
            if (isLocal && localParkedCount >= localParkedCap) continue;

            GlobeGeodesy.Geodetic geo = nav.FromGrid(new Vec3(af.CenterEast, af.CenterNorth, 0.0));
            TrafficFaction fac = _lwCatalogs.Frontlines.ResolveFaction(
                date, geo.Longitude * (180.0 / Math.PI), geo.Latitude * (180.0 / Math.PI));
            double apronYaw = DeterministicMath.Atan2(af.FwdN, af.FwdE);

            for (int slot = 0; slot < 4 && parkedCount < maxParked / 2; slot++)
            {
                if (isLocal && localParkedCount >= localParkedCap) break;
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
                    if (isLocal) localParkedCount++;
                }
            }
        }

        // 2. Railway stations, ports, depots, and town road pull-offs sorted nearest-first.
        var sortedHubs = new List<(int HubIdx, double DistSq)>(_groundRailRouteTable.HubCount);
        for (int h = 0; h < _groundRailRouteTable.HubCount; h++)
        {
            ref readonly TrafficHub hub = ref _groundRailRouteTable.GetHub(h);
            if (hub.Kind == TrafficHubKind.Airfield) continue;
            double de = hub.EastM - focusE;
            double dn = hub.NorthM - focusN;
            sortedHubs.Add((h, de * de + dn * dn));
        }
        sortedHubs.Sort((a, b) => a.DistSq.CompareTo(b.DistSq));

        for (int idx = 0; idx < sortedHubs.Count && parkedCount < maxParked; idx++)
        {
            int h = sortedHubs[idx].HubIdx;
            bool isLocal = sortedHubs[idx].DistSq <= localBubbleRSq;
            if (isLocal && localParkedCount >= localParkedCap) continue;

            ref readonly TrafficHub hub = ref _groundRailRouteTable.GetHub(h);
            int perHub = hub.Kind is TrafficHubKind.Station or TrafficHubKind.Port ? 3 : 2;
            for (int k = 0; k < perHub && parkedCount < maxParked; k++)
            {
                if (isLocal && localParkedCount >= localParkedCap) break;
                if (_roadActorCount >= MaxRoadMeta
                    || (_recyclableParkedRoadSlots.Count == 0 && _trafficDirector.ActorCount >= _trafficDirector.MaxActors))
                {
                    return;
                }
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
                    if (isLocal) localParkedCount++;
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
        if (_trafficDirector is null || _roadActorCount >= MaxRoadMeta || string.IsNullOrEmpty(archetypeId))
        {
            return false;
        }

        double compassHdg = EnuYawToCompass(enuYawRad);
        ulong assignedId = actorId;
        int dirIdx;
        if (_recyclableParkedRoadSlots.Count > 0)
        {
            int last = _recyclableParkedRoadSlots.Count - 1;
            (assignedId, dirIdx) = _recyclableParkedRoadSlots[last];
            _recyclableParkedRoadSlots.RemoveAt(last);
            if (!_trafficDirector.TryReassignActor(
                    dirIdx, uint.MaxValue, 0.0, 0.0, false, eastM, northM, 0, compassHdg, 0, faction))
            {
                return false;
            }
        }
        else
        {
            if (_trafficDirector.ActorCount >= _trafficDirector.MaxActors)
            {
                return false;
            }

            var rec = new TrafficActorRecord
            {
                ActorId = assignedId,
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
            dirIdx = _trafficDirector.RegisterActor(in rec, routeLengthMeters: 0.0, headingRad: compassHdg, externalMacro: true);
        }

        _roadActors[_roadActorCount++] = new RoadActorMeta
        {
            ActorId = assignedId,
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

    /// <summary>
    /// Turns a distant record into a simulated vehicle. In flight (<paramref name="wait"/> false) it stays a
    /// record until workers have loaded the ground there and laid its route, usually one sync later: doing
    /// both here was a frame of 10-20 ms.
    /// </summary>
    private void PromoteRoadActorToTier0(ref RoadActorMeta m, in TrafficActorRecord rec, bool wait)
    {
        if (_groundVehicles is null || _groundVehicles.Count >= _groundVehicles.Capacity)
        {
            return;
        }

        double east = m.IsParked ? m.EastM : rec.EastMeters;
        double north = m.IsParked ? m.NorthM : rec.NorthMeters;
        if (!wait && !GroundReadyNear(east, north, VehicleGroundReachM))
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

        bool actorReverse = m.MacroSlot >= 0 && _groundRailRouteTable.GetActor(m.MacroSlot).Reverse;
        bool needBuild = m.SimRouteIndex < 0
            || m.SimRouteReversed != actorReverse
            || rec.ProgressMeters < m.SimRouteWindowStartM
            || rec.ProgressMeters > m.SimRouteWindowEndM;
        if (needBuild)
        {
            // Reuse an already-draped Tier-0 route window from a convoy sibling on the same macro route.
            int sharedSimRoute = -1;
            double sharedStart = 0.0;
            double sharedEnd = 0.0;
            for (int k = 0; k < _roadActorCount; k++)
            {
                ref readonly RoadActorMeta other = ref _roadActors[k];
                if (other.IsParked || other.RouteIndex != m.RouteIndex || other.SimRouteIndex < 0
                    || other.SimRouteReversed != actorReverse)
                {
                    continue;
                }

                if (rec.ProgressMeters >= other.SimRouteWindowStartM && rec.ProgressMeters <= other.SimRouteWindowEndM)
                {
                    sharedSimRoute = other.SimRouteIndex;
                    sharedStart = other.SimRouteWindowStartM;
                    sharedEnd = other.SimRouteWindowEndM;
                    break;
                }
            }

            if (sharedSimRoute >= 0)
            {
                m.SimRouteIndex = sharedSimRoute;
                m.SimRouteWindowStartM = sharedStart;
                m.SimRouteWindowEndM = sharedEnd;
                m.SimRouteReversed = actorReverse;
            }
            else
            {
                m.SimRouteIndex = TryGetDrapedSimRoute(
                    m.RouteIndex,
                    rec.ProgressMeters,
                    actorReverse,
                    wait,
                    out m.SimRouteWindowStartM,
                    out m.SimRouteWindowEndM);
                m.SimRouteReversed = actorReverse;
                if (m.SimRouteIndex < 0)
                {
                    return;
                }
            }
        }

        double windowLen = DeterministicMath.Max(1.0, m.SimRouteWindowEndM - m.SimRouteWindowStartM);
        double simLen = DeterministicMath.Max(1.0, _groundVehicles.GetRoute(m.SimRouteIndex).TotalLengthM);
        double frac = m.SimRouteReversed
            ? (m.SimRouteWindowEndM - rec.ProgressMeters) / windowLen
            : (rec.ProgressMeters - m.SimRouteWindowStartM) / windowLen;
        double localProg = DeterministicMath.Clamp(frac, 0.0, 1.0) * simLen;
        int vIdx = _groundVehicles.SpawnOnRoute(
            m.ActorId, m.ArchetypeId, m.SimRouteIndex, localProg, m.CruiseSpeedMs,
            leaderIndex: -1, desiredSpacingM: 32.0, dwellDurationSec: m.DwellDurationSec,
            seed: m.Seed, ground: _heightmap, water: _heightmap as IWaterSurfaceProvider,
            laneOffsetM: 1.65);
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
        if (m.MacroSlot >= 0 && _groundRailRouteTable is not null && m.SimRouteIndex >= 0)
        {
            double windowLen = DeterministicMath.Max(1.0, m.SimRouteWindowEndM - m.SimRouteWindowStartM);
            double simLen = DeterministicMath.Max(1.0, _groundVehicles.GetRoute(m.SimRouteIndex).TotalLengthM);
            double simProg = _groundVehicles.GetVehicleRouteProgressM(vIdx);
            double frac = DeterministicMath.Clamp(simProg / simLen, 0.0, 1.0);
            double macroProg = m.SimRouteReversed
                ? (m.SimRouteWindowEndM - frac * windowLen)
                : (m.SimRouteWindowStartM + frac * windowLen);
            _groundRailRouteTable.SyncFromTier0(
                m.MacroSlot, _trafficDirector, macroProg, m.SimRouteReversed, v.EastM, v.NorthM, compassHdg, speedCmS, v.DwellRemainingSec);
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

    private static string PickRoadArchetype(
        GroundVehicleCatalog catalog,
        TrafficFaction faction,
        MissionDate date,
        bool civilianSingle,
        int slotInConvoy,
        int variant) =>
        RoadVehicleRoster.PickRoadArchetype(catalog, faction, date, civilianSingle, slotInConvoy, variant);

    private static string PickParkedArchetype(
        GroundVehicleCatalog catalog,
        TrafficFaction faction,
        MissionDate date,
        TrafficHubKind kind,
        int slot) =>
        RoadVehicleRoster.PickParkedArchetype(catalog, faction, date, kind, slot);

    private static double CompassToEnuYaw(double compassRad) =>
        DeterministicMath.Atan2(DeterministicMath.Cos(compassRad), DeterministicMath.Sin(compassRad));

    private static double EnuYawToCompass(double enuYawRad) =>
        DeterministicMath.Atan2(DeterministicMath.Cos(enuYawRad), DeterministicMath.Sin(enuYawRad));
}
