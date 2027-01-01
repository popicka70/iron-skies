using System;
using System.Collections.Generic;
using System.Diagnostics;
using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Traffic;
using IronSkies.FlightModel.World;
using IronSkies.Game.World;

namespace IronSkies.Game;

public partial class Main : Node3D
{
    private const double AirBubblePromoteRadiusM = WorldTrafficDirector.Tier0AirRadiusMeters;
    private const double AirBubbleDemoteRadiusM = WorldTrafficDirector.Tier0AirRadiusMeters + WorldTrafficDirector.HysteresisMeters;
    private const double AirBubbleAsyncPrewarmRadiusM = 65_000.0;
    private const double AirBubbleCombatHoldSec = WorldTrafficDirector.MinDemotionCombatFreeSeconds;
    private const double AirBubbleSyncIntervalSec = 0.5;
    private const double AirReseedJumpMeters = 150_000.0;
    private const double AirWreckMaxFallSec = 45.0;

    private sealed class AirTrafficSlot
    {
        public bool Active;
        public int PlanIndex = -1;
        public ulong ActorId;
        public int DirectorIndex = -1;
        public string AircraftId = "";
        public TrafficFaction Faction;
        public AircraftSimulator Sim = null!;
        public AirTrafficPilot Pilot = null!;
        public DamageTarget Target = null!;
        public AircraftVisual Visual = null!;
        public DamageSmoke Smoke = null!;
        public GlobeFlight? Globe;
        public RenderPoseTrack Pose;
        public double LastCombatSimTimeSec = -1000.0;
        public double WreckElapsedSec;
        public bool MarkedDeadInDirector;
        public bool WeatherInitialized;
        public double PreviousHealth;
    }

    private readonly AirTrafficPlanner _airTrafficPlanner = new();
    private readonly Dictionary<string, AircraftDefinition> _airTrafficDefs = new(StringComparer.Ordinal);
    private readonly Dictionary<string, Stack<(AircraftVisual Visual, DamageSmoke Smoke)>> _airVisualPool = new(StringComparer.Ordinal);
    private readonly AirTrafficSlot[] _airTrafficSlots = new AirTrafficSlot[24];
    private readonly int[] _airCandPlanIndices = new int[AirTrafficPlanner.MaxPlans];
    private readonly double[] _airCandDistSq = new double[AirTrafficPlanner.MaxPlans];
    private readonly List<string> _airAsyncPreloadPending = new(16);
    private bool _airSlotsInitialized;
    private bool _airTrafficSeeded;
    private double _airSeedFocusE;
    private double _airSeedFocusN;
    private double _airBubbleSyncAccumSec;
    private int _airActiveSlotCount;

    internal int LivingWorldAirPlanCount => _airTrafficPlanner.PlanCount;
    internal int LivingWorldAirActiveTier0Count => _airActiveSlotCount;
    internal AirTrafficPlanner LivingWorldAirPlanner => _airTrafficPlanner;

    private void EnsureAirTrafficSlotsInitialized()
    {
        if (_airSlotsInitialized)
        {
            return;
        }

        for (int i = 0; i < _airTrafficSlots.Length; i++)
        {
            _airTrafficSlots[i] = new AirTrafficSlot();
        }

        _airSlotsInitialized = true;
    }

    private AircraftDefinition GetOrLoadAirTrafficDef(string aircraftId)
    {
        if (_airTrafficDefs.TryGetValue(aircraftId, out AircraftDefinition? cached))
        {
            return cached;
        }

        AircraftDefinition loaded = LoadAircraft(aircraftId);
        _airTrafficDefs[aircraftId] = loaded;
        return loaded;
    }

    private (AircraftVisual Visual, DamageSmoke Smoke) AcquireAirTrafficVisual(string aircraftId, TrafficFaction faction)
    {
        if (_airVisualPool.TryGetValue(aircraftId, out Stack<(AircraftVisual Visual, DamageSmoke Smoke)>? stack)
            && stack.Count > 0)
        {
            (AircraftVisual reusedVisual, DamageSmoke reusedSmoke) = stack.Pop();
            reusedVisual.Visible = true;
            reusedSmoke.Update(0.0, 0.0);
            return (reusedVisual, reusedSmoke);
        }

        var visual = new AircraftVisual();
        visual.Build(aircraftId, AirTrafficTint(faction));
        return (visual, AttachAirTrafficVisual(visual));
    }

    /// <summary>Colour of the primitive shape that stands in for a type without a model.</summary>
    private static Color AirTrafficTint(TrafficFaction faction) => faction == TrafficFaction.Axis
        ? new Color(0.42f, 0.44f, 0.42f)
        : new Color(0.24f, 0.29f, 0.20f);

    private DamageSmoke AttachAirTrafficVisual(AircraftVisual visual)
    {
        visual.SetHumidityOverride(_humidityOverride);
        visual.SetContrailsEnabled(!_noContrails);
        AddChild(visual);

        var smoke = new DamageSmoke();
        visual.GetSmokeAnchor().AddChild(smoke);
        smoke.Build();
        return smoke;
    }

    private void ReleaseAirTrafficVisual(string aircraftId, AircraftVisual? visual, DamageSmoke? smoke)
    {
        if (visual is null || smoke is null || string.IsNullOrEmpty(aircraftId))
        {
            return;
        }

        visual.Visible = false;
        smoke.Update(0.0, 0.0);
        if (!_airVisualPool.TryGetValue(aircraftId, out Stack<(AircraftVisual Visual, DamageSmoke Smoke)>? stack))
        {
            stack = new Stack<(AircraftVisual Visual, DamageSmoke Smoke)>(4);
            _airVisualPool[aircraftId] = stack;
        }

        stack.Push((visual, smoke));
    }

    /// <summary>
    /// Loads the aircraft types that fly within 65 km. Behind the loading screen it finishes them, so that the
    /// first seconds of flight build none (spec 0109). In flight they come over the next frames.
    /// </summary>
    internal void WarmLivingWorldAirTrafficVisuals(bool loading)
    {
        EnsureAirTrafficSlotsInitialized();
        if (!_livingWorldEnabled
            || GameSettings.TrafficDensity == TrafficDensityPreset.Off
            || _noWarmup
            || _isHeadlessDisplay)
        {
            return;
        }

        RequestAirTypesNear(_airSeedFocusE, _airSeedFocusN);
        if (loading)
        {
            var sw = Stopwatch.StartNew();
            int count = _airAsyncPreloadPending.Count;
            AircraftVisual.FinishAsyncPreloads(PoolPreloadedAircraft);
            GD.Print($"[warmup] air traffic: {count} type(s) in {sw.Elapsed.TotalMilliseconds:F1} ms");
        }
    }

    private sealed class CoarseGeodeticGroundSurface(GeodeticTerrain geo) : IGroundSurface
    {
        public double HeightAt(double eastMeters, double northMeters) =>
            geo.HeightAt(eastMeters, northMeters, GeodeticTerrain.Mid, includeInset30: false);
    }

    private IGroundSurface ResolveAirTrafficSeedGround()
    {
        ITerrainSource src = _heightmap;
        while (true)
        {
            if (src is CarvedTerrain carved)
            {
                src = carved.UncarvedBase;
                continue;
            }

            if (src is MountainPatchManager patches)
            {
                src = patches.BaseSource;
                continue;
            }

            break;
        }

        return src is GeodeticTerrain geo ? new CoarseGeodeticGroundSurface(geo) : _ground;
    }

    /// <summary>Starts loading every aircraft type that flies within 65 km and is not loaded yet.</summary>
    private void RequestAirTypesNear(double focusE, double focusN)
    {
        if (_noWarmup || _isHeadlessDisplay)
        {
            return;
        }

        double prewarmRSq = AirBubbleAsyncPrewarmRadiusM * AirBubbleAsyncPrewarmRadiusM;
        int planCount = _airTrafficPlanner.PlanCount;
        for (int i = 0; i < planCount; i++)
        {
            ref readonly AirTrafficPlanRecord plan = ref _airTrafficPlanner.GetPlanReadOnly(i);
            if (plan.IsTier0Controlled)
            {
                continue;
            }

            double dx = plan.EastM - focusE;
            double dy = plan.NorthM - focusN;
            if (dx * dx + dy * dy > prewarmRSq)
            {
                continue;
            }

            if (!AirTrafficPlanner.TryGetArchetype(plan.ArchetypeId, out AirTrafficArchetype arch))
            {
                continue;
            }

            string id = arch.AircraftId;
            if (AircraftVisual.IsWarmed(id) || _airAsyncPreloadPending.Contains(id))
            {
                continue;
            }

            _ = GetOrLoadAirTrafficDef(id);
            AircraftVisual.RequestAsyncPreload(id);
            _airAsyncPreloadPending.Add(id);
        }
    }

    /// <summary>Releases all active Tier-0 air traffic back to the visual pool and resets planner state.</summary>
    internal void ResetLivingWorldAirTraffic()
    {
        EnsureAirTrafficSlotsInitialized();
        for (int i = 0; i < _airTrafficSlots.Length; i++)
        {
            AirTrafficSlot slot = _airTrafficSlots[i];
            if (!slot.Active)
            {
                continue;
            }

            ReleaseAirTrafficVisual(slot.AircraftId, slot.Visual, slot.Smoke);
            ClearAirTrafficSlot(slot);
        }

        _airPromotion = null;
        _airActiveSlotCount = 0;
        _airTrafficSeeded = false;
        _airBubbleSyncAccumSec = 0.0;
        _airTrafficPlanner.Reset();
    }

    /// <summary>
    /// Seeds 300 km singleplayer ambient air traffic around the resolved player spawn (flat UTM
    /// or <c>--globe</c>), registers <see cref="TrafficActorFlags.ExternalMacro"/> Air actors in
    /// <see cref="_trafficDirector"/>, and reserves the player's spawn runway if starting on ground.
    /// </summary>
    internal void SeedLivingWorldAirTrafficAfterSpawn(
        double spawnEastM,
        double spawnNorthM,
        bool playerStartedOnGround,
        int playerAirfieldIndex,
        bool loading = true)
    {
        EnsureAirTrafficSlotsInitialized();
        ResetLivingWorldAirTraffic();

        if (!_livingWorldEnabled
            || _trafficDirector is null
            || _lwCatalogs is null
            || GameSettings.TrafficDensity == TrafficDensityPreset.Off)
        {
            return;
        }

        AirfieldPlacementSpec[] airfields = Airfield.RegisteredAirfields;
        AirfieldSpatialIndex spatialIndex = Airfield.RegisteredSpatialIndex;
        if (airfields.Length == 0)
        {
            return;
        }

        MissionDate date = ResolveMissionDate() ?? new MissionDate(1944, 6, 20);
        double spawnLatDeg = 0.0;
        double spawnLonDeg = 0.0;
        if (_globe)
        {
            var nav = new GlobeNavigation(_heightmap.Meta.Origin);
            GlobeGeodesy.Geodetic geo = nav.FromGrid(new Vec3(spawnEastM, spawnNorthM, 0.0));
            spawnLatDeg = geo.Latitude / GlobeGeodesy.Degrees;
            spawnLonDeg = geo.Longitude / GlobeGeodesy.Degrees;
        }

        int resolvedPlayerAf = playerAirfieldIndex;
        if (playerStartedOnGround && resolvedPlayerAf < 0)
        {
            resolvedPlayerAf = spatialIndex.ClosestAirfieldIndexFlat(spawnEastM, spawnNorthM);
        }

        ulong seed = _trafficDirector.SessionSeed ^ 0xA120_0072UL;
        int seeded = _airTrafficPlanner.SeedAroundSpawn(
            _trafficDirector,
            airfields,
            spatialIndex,
            _lwCatalogs.Frontlines,
            ResolveAirTrafficSeedGround(),
            date,
            GameSettings.TrafficDensity,
            seed,
            spawnEastM,
            spawnNorthM,
            playerStartedOnGround,
            resolvedPlayerAf,
            AirTrafficPlanner.PlanningRadiusMeters,
            useGeodeticQuery: _globe,
            spawnLatDeg: spawnLatDeg,
            spawnLonDeg: spawnLonDeg);

        _airSeedFocusE = spawnEastM;
        _airSeedFocusN = spawnNorthM;
        _airTrafficSeeded = seeded > 0;

        if (_airTrafficSeeded)
        {
            WarmLivingWorldAirTrafficVisuals(loading);
            if (loading)
            {
                // Promote everything in range during the spawn hand-off, before CompactHeapForFlight().
                SyncLivingWorldAirBubble(spawnEastM, spawnNorthM, maxPromotionsPerCall: _airTrafficSlots.Length);
                WireLivingWorldAirDamageTargets();
            }

            GD.Print($"[living-world-air] seeded plans={seeded} tier0={_airActiveSlotCount} " +
                     $"focus=({spawnEastM:F0},{spawnNorthM:F0}) playerGround={playerStartedOnGround} afIdx={resolvedPlayerAf}");
        }
    }

    /// <summary>
    /// Steps macro 300 km flight plans (<c>0 B/tick</c>, safe inside fixed physics loop).
    /// </summary>
    internal void StepLivingWorldAirMacro(double dt)
    {
        if (!_livingWorldEnabled || !_airTrafficSeeded || _trafficDirector is null)
        {
            return;
        }

        _airTrafficPlanner.StepMacro(dt, _trafficDirector);
    }

    /// <summary>
    /// Runs periodic Tier-0 air bubble promotion/demotion (max 1 promotion per sync interval)
    /// and &gt; 150 km re-scoping outside the 240 Hz hot physics loop.
    /// </summary>
    internal void SyncLivingWorldAirBubblePeriodic(double dt, double focusEastM, double focusNorthM)
    {
        if (!_livingWorldEnabled || !_airTrafficSeeded || _trafficDirector is null)
        {
            return;
        }

        // Re-scope 300 km air traffic if player travelled > 150 km from initial seed centre.
        double dxSeed = focusEastM - _airSeedFocusE;
        double dySeed = focusNorthM - _airSeedFocusN;
        if (dxSeed * dxSeed + dySeed * dySeed > AirReseedJumpMeters * AirReseedJumpMeters)
        {
            SeedLivingWorldAirTrafficAfterSpawn(focusEastM, focusNorthM, playerStartedOnGround: false, playerAirfieldIndex: -1, loading: false);
            return;
        }

        _airBubbleSyncAccumSec += dt;
        if (_airBubbleSyncAccumSec >= AirBubbleSyncIntervalSec)
        {
            _airBubbleSyncAccumSec = 0.0;
            RequestAirTypesNear(focusEastM, focusNorthM);
            SyncLivingWorldAirBubble(focusEastM, focusNorthM, maxPromotionsPerCall: 1, inBackground: true);
        }
        else
        {
            TickAirPromotion();
        }
    }

    /// <summary>
    /// Steps macro 300 km flight plans (<c>0 B/tick</c>) and runs Tier-0 bubble promotion/demotion
    /// (max 1 promotion per sync interval in flight to avoid frame spikes).
    /// </summary>
    internal void StepLivingWorldAirMacroAndBubble(double dt, double focusEastM, double focusNorthM)
    {
        StepLivingWorldAirMacro(dt);
        SyncLivingWorldAirBubblePeriodic(dt, focusEastM, focusNorthM);
    }

    /// <summary>
    /// Steps all active Tier-0 ambient AI aircraft on the exact 240 Hz 6-DOF
    /// <see cref="AircraftSimulator"/> + <see cref="AirTrafficPilot"/> loop. Zero allocations.
    /// </summary>
    private double _airPlayerGroundCacheZ;
    private double _airPlayerGroundCacheE = double.NaN;
    private double _airPlayerGroundCacheN = double.NaN;
    private int _airPlayerGroundCacheTick = -1000;

    internal void StepLivingWorldAirFixedTick()
    {
        if (!_livingWorldEnabled || _airActiveSlotCount == 0 || _sim is null)
        {
            return;
        }

        AirfieldPlacementSpec[] airfields = _airTrafficPlanner.Airfields;
        if (airfields.Length == 0)
        {
            return;
        }

        Vec3 playerLocal = ResolveLivingWorldPlayerFocusLocal();
        double pdx = playerLocal.X - _airPlayerGroundCacheE;
        double pdy = playerLocal.Y - _airPlayerGroundCacheN;
        if (_tick - _airPlayerGroundCacheTick >= 24 || double.IsNaN(_airPlayerGroundCacheE) || pdx * pdx + pdy * pdy > 100.0)
        {
            _airPlayerGroundCacheZ = _ground.HeightAt(playerLocal.X, playerLocal.Y);
            _airPlayerGroundCacheE = playerLocal.X;
            _airPlayerGroundCacheN = playerLocal.Y;
            _airPlayerGroundCacheTick = _tick;
        }
        double playerAgl = playerLocal.Z - _airPlayerGroundCacheZ;
        double nowSec = _airTrafficPlanner.SimTimeSeconds;

        for (int i = 0; i < _airTrafficSlots.Length; i++)
        {
            AirTrafficSlot slot = _airTrafficSlots[i];
            if (!slot.Active)
            {
                continue;
            }

            if (_globe && (!slot.WeatherInitialized || ((_tick + i) % 24) == 0))
            {
                ApplyWeather(slot.Sim, slot.Globe);
                slot.WeatherInitialized = true;
            }

            slot.Sim.Damage.SetComponents(
                slot.Target.EngineDamage,
                slot.Target.ControlDamage,
                slot.Target.FuelDamage);
            slot.Sim.Damage.SetEngineComponents(slot.Target.EngineDamageByEngine);

            ref AirTrafficPlanRecord plan = ref _airTrafficPlanner.GetPlan(slot.PlanIndex);
            Controls aiControls;
            if (slot.Sim.Destroyed)
            {
                aiControls = new Controls(GearDown: slot.Sim.GearPosition, Mixture: 0.9);
                slot.WreckElapsedSec += PhysicsDt;
                if (!slot.MarkedDeadInDirector && _trafficDirector is not null)
                {
                    _trafficDirector.MarkActorDead(slot.ActorId, (uint)_tick);
                    slot.MarkedDeadInDirector = true;
                }
            }
            else
            {
                AirfieldRunwayPlacement depRwy = airfields[plan.Departure.AirfieldIndex].GetRunway(plan.Departure.RunwayIndex);
                AirfieldRunwayPlacement arrRwy = airfields[plan.Arrival.AirfieldIndex].GetRunway(plan.Arrival.RunwayIndex);

                bool arrOccupied = _airTrafficPlanner.IsRunwayOccupied(
                    plan.Arrival.AirfieldIndex, plan.Arrival.RunwayIndex, slot.ActorId, nowSec)
                    || AirTrafficPlanner.IsPointInRunwaySafetyZone(in arrRwy, playerLocal.X, playerLocal.Y, playerAgl);
                bool depOccupied = _airTrafficPlanner.IsRunwayOccupied(
                    plan.Departure.AirfieldIndex, plan.Departure.RunwayIndex, slot.ActorId, nowSec)
                    || AirTrafficPlanner.IsPointInRunwaySafetyZone(in depRwy, playerLocal.X, playerLocal.Y, playerAgl);

                // GlobeFlight.Publish already stores theatre-local UTM+MSL in slot.Sim.State.Position,
                // avoiding 240 Hz ECEF->geodetic->UTM projections per ambient aircraft.
                Vec3? localOverride = slot.Globe is not null ? slot.Sim.State.Position : null;

                aiControls = slot.Pilot.Compute(
                    slot.Sim.State,
                    slot.Sim.Telemetry,
                    in depRwy,
                    in arrRwy,
                    ref plan,
                    _ground,
                    PhysicsDt,
                    arrivalRunwayOccupied: arrOccupied,
                    departureRunwayOccupied: depOccupied,
                    localPositionOverrideEnu: localOverride);

                // Reserve runway while actively taking off or on short final/rollout.
                if (plan.Phase == AirTrafficPhase.TakeoffRoll)
                {
                    _airTrafficPlanner.TryReserveRunway(
                        plan.Departure.AirfieldIndex, plan.Departure.RunwayIndex, slot.ActorId, nowSec, 25.0);
                }
                else if (plan.Phase is AirTrafficPhase.FinalApproach or AirTrafficPhase.Flare or AirTrafficPhase.Rollout)
                {
                    _airTrafficPlanner.TryReserveRunway(
                        plan.Arrival.AirfieldIndex, plan.Arrival.RunwayIndex, slot.ActorId, nowSec, 20.0);
                }
                else if (plan.Phase is AirTrafficPhase.InitialClimb or AirTrafficPhase.Turnaround)
                {
                    _airTrafficPlanner.ReleaseRunway(plan.Departure.AirfieldIndex, plan.Departure.RunwayIndex, slot.ActorId);
                    _airTrafficPlanner.ReleaseRunway(plan.Arrival.AirfieldIndex, plan.Arrival.RunwayIndex, slot.ActorId);
                }
            }

            double healthBefore = slot.Sim.Health;
            if (slot.Globe is { } flight)
            {
                flight.Step(slot.Sim, aiControls, PhysicsDt);
            }
            else
            {
                slot.Sim.Step(aiControls, PhysicsDt);
            }

            SyncTargetHealthAfterStep(slot.Sim, slot.Target, healthBefore);
            PublishCombatTarget(slot.Target, slot.Sim.State, slot.Globe);

            // Detect new combat/weapon damage so director enforces >= 30 s combat-free demotion hold.
            if (slot.Sim.Health < slot.PreviousHealth - 0.1)
            {
                slot.LastCombatSimTimeSec = nowSec;
                slot.PreviousHealth = slot.Sim.Health;
                if (_trafficDirector is not null && !slot.MarkedDeadInDirector)
                {
                    ushort dmg = ComputeDamageSummary(slot.Sim);
                    _trafficDirector.TrySyncActorDamage(slot.DirectorIndex, 1, dmg, inCombat: true, (uint)_tick);
                }
            }

            if (slot.Sim.Destroyed && !slot.MarkedDeadInDirector && _trafficDirector is not null)
            {
                _trafficDirector.MarkActorDead(slot.ActorId, (uint)_tick);
                slot.MarkedDeadInDirector = true;
            }
            else if (_trafficDirector is not null && !slot.MarkedDeadInDirector)
            {
                _trafficDirector.TrySetActorPose(
                    slot.DirectorIndex,
                    plan.EastM,
                    plan.NorthM,
                    (int)DeterministicMath.Floor(plan.AltitudeM + 0.5),
                    plan.HeadingRad,
                    (int)DeterministicMath.Clamp(DeterministicMath.Floor(plan.SpeedMs * 100.0 + 0.5), 0.0, 40_000.0));
            }
        }
    }

    private void SyncLivingWorldAirBubble(double focusE, double focusN, int maxPromotionsPerCall, bool inBackground = false)
    {
        if (_trafficDirector is null)
        {
            return;
        }

        int tier0Cap = System.Math.Min(
            _airTrafficSlots.Length,
            AirTrafficPlanner.GetDensityTargets(GameSettings.TrafficDensity).MaxTier0Air);
        double promoteRSq = AirBubblePromoteRadiusM * AirBubblePromoteRadiusM;
        double demoteRSq = AirBubbleDemoteRadiusM * AirBubbleDemoteRadiusM;
        double nowSec = _airTrafficPlanner.SimTimeSeconds;

        // 1. Demote completed wrecks (only after reaching ground!) or distant combat-free Tier-0 aircraft.
        for (int i = 0; i < _airTrafficSlots.Length; i++)
        {
            AirTrafficSlot slot = _airTrafficSlots[i];
            if (!slot.Active)
            {
                continue;
            }

            if (slot.Sim.Destroyed)
            {
                double groundZ = _ground.HeightAt(slot.Sim.State.Position.X, slot.Sim.State.Position.Y);
                double agl = slot.Sim.State.Position.Z - groundZ;
                if (slot.Sim.Crashed || agl <= 2.5 || slot.WreckElapsedSec >= AirWreckMaxFallSec)
                {
                    DemoteAirTrafficSlot(slot, isDead: true);
                }
                continue;
            }

            ref readonly AirTrafficPlanRecord plan = ref _airTrafficPlanner.GetPlanReadOnly(slot.PlanIndex);
            double dx = plan.EastM - focusE;
            double dy = plan.NorthM - focusN;
            double distSq = dx * dx + dy * dy;
            bool combatFree = (nowSec - slot.LastCombatSimTimeSec) >= AirBubbleCombatHoldSec;
            if (distSq > demoteRSq && combatFree)
            {
                DemoteAirTrafficSlot(slot, isDead: false);
            }
        }

        if (_airActiveSlotCount >= tier0Cap || maxPromotionsPerCall <= 0 || _airPromotion is not null)
        {
            return;
        }

        // 2. Collect unpromoted live air plans within 25 km (zero alloc).
        int candCount = 0;
        int planCount = _airTrafficPlanner.PlanCount;
        for (int i = 0; i < planCount; i++)
        {
            ref readonly AirTrafficPlanRecord plan = ref _airTrafficPlanner.GetPlanReadOnly(i);
            if (plan.IsTier0Controlled || plan.DirectorIndex < 0 || plan.DirectorIndex >= _trafficDirector.ActorCount)
            {
                continue;
            }

            ref readonly TrafficActorRecord rec = ref _trafficDirector.GetActor(plan.DirectorIndex);
            if (rec.IsDead)
            {
                continue;
            }

            double dx = plan.EastM - focusE;
            double dy = plan.NorthM - focusN;
            double distSq = dx * dx + dy * dy;
            if (distSq > promoteRSq || (inBackground && !IsAirTypeReady(plan.ArchetypeId)))
            {
                continue;
            }

            _airCandPlanIndices[candCount] = i;
            _airCandDistSq[candCount] = distSq;
            candCount++;
        }

        // 3. Promote closest eligible candidates up to maxPromotionsPerCall.
        int promoted = 0;
        while (candCount > 0 && _airActiveSlotCount < tier0Cap && promoted < maxPromotionsPerCall)
        {
            int bestPos = 0;
            double bestDistSq = _airCandDistSq[0];
            for (int c = 1; c < candCount; c++)
            {
                if (_airCandDistSq[c] < bestDistSq)
                {
                    bestDistSq = _airCandDistSq[c];
                    bestPos = c;
                }
            }

            int planIdx = _airCandPlanIndices[bestPos];
            candCount--;
            _airCandPlanIndices[bestPos] = _airCandPlanIndices[candCount];
            _airCandDistSq[bestPos] = _airCandDistSq[candCount];

            if (TryPromoteAirTrafficPlan(planIdx, inBackground))
            {
                promoted++;
            }
        }

        if (promoted > 0 && !inBackground)
        {
            WireLivingWorldAirDamageTargets();
        }
    }

    private void DemoteAirTrafficSlot(AirTrafficSlot slot, bool isDead)
    {
        if (!slot.Active)
        {
            return;
        }

        ref AirTrafficPlanRecord plan = ref _airTrafficPlanner.GetPlan(slot.PlanIndex);
        _airTrafficPlanner.ReleaseRunway(plan.Departure.AirfieldIndex, plan.Departure.RunwayIndex, slot.ActorId);
        _airTrafficPlanner.ReleaseRunway(plan.Arrival.AirfieldIndex, plan.Arrival.RunwayIndex, slot.ActorId);

        if (isDead)
        {
            if (!slot.MarkedDeadInDirector && _trafficDirector is not null)
            {
                _trafficDirector.MarkActorDead(slot.ActorId, (uint)_tick);
            }
            plan.IsTier0Controlled = false;
        }
        else
        {
            _airTrafficPlanner.WriteBackFromTier0(
                slot.PlanIndex,
                plan.Phase,
                plan.EastM,
                plan.NorthM,
                plan.AltitudeM,
                plan.HeadingRad,
                plan.SpeedMs);
            if (_trafficDirector is not null)
            {
                _trafficDirector.TrySetActorPose(
                    slot.DirectorIndex,
                    plan.EastM,
                    plan.NorthM,
                    (int)DeterministicMath.Floor(plan.AltitudeM + 0.5),
                    plan.HeadingRad,
                    (int)DeterministicMath.Clamp(DeterministicMath.Floor(plan.SpeedMs * 100.0 + 0.5), 0.0, 40_000.0));
                _trafficDirector.TrySyncActorDamage(
                    slot.DirectorIndex,
                    aliveMask: 1,
                    ComputeDamageSummary(slot.Sim),
                    inCombat: false,
                    (uint)_tick);
            }
        }

        ReleaseAirTrafficVisual(slot.AircraftId, slot.Visual, slot.Smoke);
        ClearAirTrafficSlot(slot);
        if (_airActiveSlotCount > 0)
        {
            _airActiveSlotCount--;
        }
    }

    private static void ClearAirTrafficSlot(AirTrafficSlot slot)
    {
        slot.Active = false;
        slot.PlanIndex = -1;
        slot.ActorId = 0UL;
        slot.DirectorIndex = -1;
        slot.AircraftId = "";
        slot.Sim = null!;
        slot.Pilot = null!;
        slot.Target = null!;
        slot.Visual = null!;
        slot.Smoke = null!;
        slot.Globe = null;
        slot.Pose = default;
        slot.WreckElapsedSec = 0.0;
        slot.MarkedDeadInDirector = false;
        slot.WeatherInitialized = false;
    }

    private static ushort ComputeDamageSummary(AircraftSimulator sim)
    {
        double maxHp = DeterministicMath.Max(1.0, sim.Definition.StructuralHealth);
        double lost = DeterministicMath.Clamp(1.0 - sim.Health / maxHp, 0.0, 1.0);
        return (ushort)DeterministicMath.Clamp(DeterministicMath.Floor(lost * 65535.0 + 0.5), 0.0, 65535.0);
    }
}
