using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Threading.Tasks;
using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Traffic;
using IronSkies.FlightModel.World;
using IronSkies.Game.World;

namespace IronSkies.Game;

// Turning a macro traffic plan into a fully simulated aircraft (spec 0072, spec 0109).
//
// Grading the runways, paging in the terrain under the aircraft and trimming it cost 10-60 ms, so in flight a
// worker prepares the simulator and the main thread only attaches it a few frames later. The aircraft starts
// where its plan was when the work began. Promotion runs on the frame clock, not in the 240 Hz step.
public partial class Main : Node3D
{
    private sealed class AirPromotion
    {
        public required int PlanIndex { get; init; }
        public required AirTrafficPlanRecord Plan { get; init; }
        public required AircraftDefinition Definition { get; init; }
        public required string AircraftId { get; init; }
        public required bool OnGround { get; init; }
        public required IGroundSurface Ground { get; init; }
        public required Func<AircraftState, GlobeFlight>? CreateFlight { get; init; }
        public required IObstacleField Obstacles { get; init; }
        public required ForestStreamer? Forests { get; init; }

        public AircraftSimulator Sim { get; private set; } = null!;
        public GlobeFlight? Flight { get; private set; }
        public Task? Work { get; private set; }
        public int ObstacleWaitTicks { get; set; }

        public void Start() => Work = Task.Run(Prepare);

        /// <summary>Everything that needs no node. Terrain and runway grades are safe to read from a worker.</summary>
        public void Prepare()
        {
            // Grade the runway decks before any wheel touches the ground.
            if (Ground is AirfieldSurface airfields)
            {
                airfields.WarmAirfield(Plan.Departure.AirfieldIndex);
                airfields.WarmAirfield(Plan.Arrival.AirfieldIndex);
            }

            AircraftDefinition def = Definition;
            AircraftState state;
            double gearInit = 0.0;
            double flapInit = 0.0;
            double groundZ = Ground.HeightAt(Plan.EastM, Plan.NorthM);
            if (OnGround)
            {
                state = AircraftState.CreateOnGround(def, groundZ, Plan.HeadingRad, Plan.EastM, Plan.NorthM, speedMs: 0.0);
                gearInit = 1.0;
                flapInit = Plan.Phase == AirTrafficPhase.TakeoffRoll ? def.Takeoff.Flaps : 0.0;
            }
            else
            {
                double safeAlt = DeterministicMath.Max(Plan.AltitudeM, groundZ + 120.0);
                double spawnSpeed = DeterministicMath.Clamp(
                    Plan.SpeedMs, def.Takeoff.RotateSpeedMs * 1.10, Plan.CruiseSpeedMs);
                state = AircraftState.CreateAirborne(def, safeAlt, spawnSpeed, Plan.HeadingRad, Plan.EastM, Plan.NorthM);
                if (Plan.Phase is AirTrafficPhase.FinalApproach or AirTrafficPhase.Flare)
                {
                    gearInit = 1.0;
                    flapInit = 0.5;
                }
            }

            GlobeFlight? flight = CreateFlight?.Invoke(state);
            var sim = new AircraftSimulator(
                def,
                state,
                flight ?? Ground,
                0xA127_0000UL ^ Plan.ActorId,
                obstacles: SimBridge.ObstaclesFor(Obstacles, flight),
                forestCanopy: SimBridge.ForestCanopyFor(Forests, flight),
                ammoCatalogue: AmmoCatalog.Catalogue);
            sim.SetGearAndFlaps(gearInit, flapInit);
            if (!OnGround)
            {
                Trim(sim, flight, gearInit, flapInit);
            }

            Sim = sim;
            Flight = flight;
        }

        /// <summary>Trims at 120 m above ground or higher, so without the obstacle field, which is not thread-safe.</summary>
        private void Trim(AircraftSimulator sim, GlobeFlight? flight, double gear, double flaps)
        {
            double glideslope = Plan.Phase == AirTrafficPhase.FinalApproach ? -3.0 * DeterministicMath.DegToRad : 0.0;
            Vec3 savedGridPos = sim.State.Position;
            if (flight is not null)
            {
                sim.State.Position = new Vec3(0.0, 0.0, savedGridPos.Z);
            }

            sim.ObstacleCheckSuspended = true;
            _ = AirborneSpawnTrimmer.SolveAndSettle(
                sim, Plan.HeadingRad, sim.State.VelocityEnu.Length, glideslope, gear, flaps);
            sim.ObstacleCheckSuspended = false;
            if (flight is not null)
            {
                sim.State.Position = savedGridPos;
                flight.ResetPoseFromGrid(sim.State);
            }
        }
    }

    // 2 s of the 20 Hz visual tick. Reached only when a cell file cannot be read.
    private const int MaxPromotionObstacleWaitTicks = 40;

    /// <summary>The promotion that a worker is preparing. At most one.</summary>
    private AirPromotion? _airPromotion;

    /// <summary>True when an aircraft of this archetype can be shown without loading its model in this frame.</summary>
    private bool IsAirTypeReady(uint archetypeId) =>
        _noWarmup
        || _isHeadlessDisplay
        || !AirTrafficPlanner.TryGetArchetype(archetypeId, out AirTrafficArchetype arch)
        || AircraftVisual.IsWarmed(arch.AircraftId);

    private int _airVisualBuildDeferFrames;

    /// <summary>Every frame: moves the type preload on by a small step.</summary>
    private void StepAirTypePreload()
    {
        bool preloadWorked = AircraftVisual.StepAsyncPreload(out string id, out AircraftVisual? built, out bool finished);
        if (finished)
        {
            PoolPreloadedAircraft(id, built);
        }

        if (!preloadWorked)
        {
            StepAirVisualBuild();
        }
    }

    private AircraftVisual? _airVisualBuild;
    private string _airVisualBuildId = "";
    private int _airVisualBuildStage;

    private bool HasPooledAirVisual(string aircraftId) =>
        _airVisualPool.TryGetValue(aircraftId, out Stack<(AircraftVisual Visual, DamageSmoke Smoke)>? stack)
        && stack.Count > 0;

    /// <summary>
    /// Builds the aircraft for the pending promotion, one stage a frame, and puts it into the pool. All
    /// stages in one frame took 7 ms even with the meshes in memory.
    /// </summary>
    private void StepAirVisualBuild()
    {
        if (_airVisualBuild is null
            && (_airPromotion is null || _isHeadlessDisplay || HasPooledAirVisual(_airPromotion.AircraftId)))
        {
            _airVisualBuildDeferFrames = 0;
            return;
        }

        if (StreamBudget.IsRebaseSuppressed
            || (StreamBudget.RemainingMilliseconds < 0.75 && _airVisualBuildDeferFrames < 4))
        {
            _airVisualBuildDeferFrames++;
            return;
        }

        _airVisualBuildDeferFrames = 0;
        long start = Stopwatch.GetTimestamp();
        if (_airVisualBuild is { } visual)
        {
            if (visual.StepStagedBuild(_airVisualBuildStage++))
            {
                _airVisualBuild = null;
                ReleaseAirTrafficVisual(_airVisualBuildId, visual, AttachAirTrafficVisual(visual));
            }
        }
        else if (_airPromotion is { } promotion && !_isHeadlessDisplay && !HasPooledAirVisual(promotion.AircraftId))
        {
            visual = new AircraftVisual();
            bool staged = visual.BeginStagedBuild(promotion.AircraftId, AirTrafficTint(promotion.Plan.Faction));
            if (staged)
            {
                _airVisualBuild = visual;
                _airVisualBuildId = promotion.AircraftId;
                _airVisualBuildStage = 0;
            }
            else
            {
                ReleaseAirTrafficVisual(promotion.AircraftId, visual, AttachAirTrafficVisual(visual));
            }
        }
        else
        {
            return;
        }

        double spent = Stopwatch.GetElapsedTime(start).TotalMilliseconds;
        StreamBudget.Consume(spent);
        PerfTrace.AddAircraftMerge(spent);
    }

    /// <summary>Keeps the aircraft that the preload built, for the first promotion of its type.</summary>
    private void PoolPreloadedAircraft(string aircraftId, AircraftVisual? built)
    {
        _airAsyncPreloadPending.Remove(aircraftId);
        if (built is not null)
        {
            ReleaseAirTrafficVisual(aircraftId, built, AttachAirTrafficVisual(built));
        }
    }

    /// <summary>
    /// Promotes a plan now (<paramref name="inBackground"/> false: while loading) or hands it to a worker.
    /// False when it cannot be promoted.
    /// </summary>
    private bool TryPromoteAirTrafficPlan(int planIndex, bool inBackground)
    {
        ref readonly AirTrafficPlanRecord plan = ref _airTrafficPlanner.GetPlanReadOnly(planIndex);
        if (FindFreeAirSlot() is null
            || !AirTrafficPlanner.TryGetArchetype(plan.ArchetypeId, out AirTrafficArchetype arch)
            || IsAirPromotionBlocked(in plan))
        {
            return false;
        }

        AirPromotion promotion = CreateAirPromotion(planIndex, plan, GetOrLoadAirTrafficDef(arch.AircraftId), arch.AircraftId);
        if (inBackground)
        {
            _airPromotion = promotion;
            promotion.Start();
            return true;
        }

        promotion.Prepare();
        AttachPromotedAircraft(promotion);
        return true;
    }

    private AirPromotion CreateAirPromotion(
        int planIndex, AirTrafficPlanRecord plan, AircraftDefinition def, string aircraftId)
    {
        Func<AircraftState, GlobeFlight>? createFlight = null;
        bool onGround = IsAirGroundPhase(plan.Phase);
        if (_globe)
        {
            TerrainOrigin origin = _heightmap.Meta.Origin;
            IGroundSurface ground = _ground;
            bool radialGravity = HasUserFlag("--globe-radial-gravity");
            GlobeFlightDiagnostics diagnostics = _globeCombatDiagnostics;
            createFlight = state => new GlobeFlight(
                origin, ground, state, def, airborne: !onGround, radialGravity, diagnostics);
        }

        return new AirPromotion
        {
            PlanIndex = planIndex,
            Plan = plan,
            Definition = def,
            AircraftId = aircraftId,
            OnGround = onGround,
            Ground = _ground,
            CreateFlight = createFlight,
            Obstacles = _obstacles,
            Forests = _forests,
        };
    }

    /// <summary>Attaches the prepared aircraft once the worker is done, unless its plan changed meanwhile.</summary>
    private void TickAirPromotion()
    {
        if (_airPromotion is not { Work.IsCompleted: true } promotion)
        {
            return;
        }

        if (promotion.Work.Exception is { } failure)
        {
            _airPromotion = null;
            GD.PushError($"[living-world-air] promotion of {promotion.AircraftId} failed: {failure.GetBaseException()}");
            return;
        }

        if (!_isHeadlessDisplay && !HasPooledAirVisual(promotion.AircraftId))
        {
            return; // StepAirVisualBuild still builds it
        }

        if (!AreObstaclesReady(promotion) && promotion.ObstacleWaitTicks++ < MaxPromotionObstacleWaitTicks)
        {
            return;
        }

        _airPromotion = null;
        if (promotion.PlanIndex >= _airTrafficPlanner.PlanCount || FindFreeAirSlot() is null || _trafficDirector is null)
        {
            return;
        }

        ref readonly AirTrafficPlanRecord plan = ref _airTrafficPlanner.GetPlanReadOnly(promotion.PlanIndex);
        if (plan.ActorId != promotion.Plan.ActorId
            || plan.IsTier0Controlled
            || IsAirGroundPhase(plan.Phase) != promotion.OnGround
            || _trafficDirector.GetActor(plan.DirectorIndex).IsDead
            || IsAirPromotionBlocked(in plan))
        {
            return;
        }

        AttachPromotedAircraft(promotion);
        WireLivingWorldAirDamageTargets();
    }

    /// <summary>
    /// The first step of an aircraft in a new area would read its obstacle cells from disk (40-50 ms over a
    /// city), so the obstacle worker gets them first.
    /// </summary>
    private bool AreObstaclesReady(AirPromotion promotion)
    {
        if (_obstacles is not StructureObstacleField field)
        {
            return true;
        }

        Vec3 position = promotion.Sim.State.Position;
        if (promotion.Flight is { } flight
            && !flight.TryIntegrationLocalToObstacleSpace(Vec3.Zero, out position, out _))
        {
            return true;
        }

        QueueAircraftObstaclePrewarm(field, promotion.Sim, promotion.Flight, 2_000.0, leadSeconds: 2.0, firingLead: false);
        return field.IsPrewarmed(position.X, position.Y, 300.0, position.Z - PrewarmDescentM);
    }

    private AirTrafficSlot? FindFreeAirSlot()
    {
        foreach (AirTrafficSlot slot in _airTrafficSlots)
        {
            if (!slot.Active)
            {
                return slot;
            }
        }

        return null;
    }

    private static bool IsAirGroundPhase(AirTrafficPhase phase) =>
        phase is AirTrafficPhase.Parked or AirTrafficPhase.Turnaround
            or AirTrafficPhase.TakeoffRoll or AirTrafficPhase.Rollout or AirTrafficPhase.VacateRunway;

    /// <summary>No aircraft may appear on a runway that is in use or that the player is on.</summary>
    private bool IsAirPromotionBlocked(in AirTrafficPlanRecord plan)
    {
        if (!IsAirGroundPhase(plan.Phase) || _sim is null)
        {
            return false;
        }

        AirfieldRunwayPlacement depRwy = _airTrafficPlanner.Airfields[plan.Departure.AirfieldIndex]
            .GetRunway(plan.Departure.RunwayIndex);
        Vec3 playerLocal = ResolveLivingWorldPlayerFocusLocal();
        double playerAgl = playerLocal.Z - _ground.HeightAt(playerLocal.X, playerLocal.Y);
        return _airTrafficPlanner.IsRunwayOccupied(
                plan.Departure.AirfieldIndex, plan.Departure.RunwayIndex, plan.ActorId, _airTrafficPlanner.SimTimeSeconds)
            || AirTrafficPlanner.IsPointInRunwaySafetyZone(in depRwy, playerLocal.X, playerLocal.Y, playerAgl);
    }

    private void AttachPromotedAircraft(AirPromotion promotion)
    {
        AircraftDefinition def = promotion.Definition;
        AircraftSimulator sim = promotion.Sim;
        AirTrafficSlot slot = FindFreeAirSlot()!;
        ref AirTrafficPlanRecord plan = ref _airTrafficPlanner.GetPlan(promotion.PlanIndex);

        var target = new DamageTarget
        {
            Position = sim.State.Position,
            Orientation = sim.State.Orientation,
            Radius = DeterministicMath.Clamp(def.WingSpanM * 0.45, 5.5, 13.0),
            MaxHealth = def.StructuralHealth,
            Health = def.StructuralHealth,
            Static = false,
            AirframeDamage = sim.AirframeDamage,
            HitboxLayout = sim.HitboxLayout,
            Stores = sim.Stores,
        };
        if (def.EngineCount > 1)
        {
            target.ConfigureEngines(def.EngineUnits);
        }

        (AircraftVisual visual, DamageSmoke smoke) = AcquireAirTrafficVisual(promotion.AircraftId, plan.Faction);
        visual.GlobalTransform = SimBridge.ToGodot(sim.State.Orientation, sim.State.Position, _renderOrigin);
        visual.UpdateFrom(sim, 0.0);

        slot.Active = true;
        slot.PlanIndex = promotion.PlanIndex;
        slot.ActorId = plan.ActorId;
        slot.DirectorIndex = plan.DirectorIndex;
        slot.AircraftId = promotion.AircraftId;
        slot.Faction = plan.Faction;
        slot.Sim = sim;
        slot.Pilot = new AirTrafficPilot(def);
        slot.Target = target;
        slot.Visual = visual;
        slot.Smoke = smoke;
        slot.Globe = promotion.Flight;
        slot.Pose = default;
        slot.LastCombatSimTimeSec = -1000.0;
        slot.WreckElapsedSec = 0.0;
        slot.MarkedDeadInDirector = false;
        slot.PreviousHealth = sim.Health;

        plan.IsTier0Controlled = true;
        _airActiveSlotCount++;
    }
}
