using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.Reflection;
using System.Runtime;
using System.Runtime.CompilerServices;
using System.Text;
using System.Text.Json;
using Godot;
using IronSkies.FlightModel.Ai;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Input;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Mission;
using IronSkies.FlightModel.Replay;
using IronSkies.FlightModel.World;
using IronSkies.Game.Audio;
using IronSkies.Game.Combat;
using IronSkies.Game.World;

namespace IronSkies.Game;

public partial class Main : Node3D
{
    private bool _combatAndVisualJitWarmed;

    private static void WarmUp(AircraftDefinition definition)
    {
        var sim = new AircraftSimulator(definition, AircraftState.CreateAirborne(definition));
        var pursuit = new PursuitPilot();
        var bomberPilot = new BomberPilot();
        AircraftState target = AircraftState.CreateAirborne(definition);
        target.Position = new Vec3(0.0, 400.0, target.Position.Z);
        Vec3 waypoint = new(0.0, 10_000.0, target.Position.Z);
        for (int i = 0; i < 2_000; i++)
        {
            sim.Step(new Controls(
                Elevator: 0.10 * Mathf.Sin(i * 0.01f),
                Aileron: 0.05 * Mathf.Cos(i * 0.013f),
                Rudder: 0.02 * Mathf.Sin(i * 0.007f),
                Throttle: 0.8,
                Fire: i < 12), PhysicsDt);
            _ = SimBridge.ToGodot(sim.State.Orientation, sim.State.Position);
            if (i < 8)
            {
                _ = pursuit.Compute(sim.State, target, PhysicsDt);
                _ = bomberPilot.Compute(sim.State, waypoint, PhysicsDt);
            }
        }
    }

    private void WarmCombatAndVisualJit()
    {
        if (_combatAndVisualJitWarmed
            || _noWarmup
            || _headlessFastForward
            || _replayPath is not null
            || _frameDumpDir is not null
            || DisplayServer.GetName() == "headless")
        {
            return;
        }

        _combatAndVisualJitWarmed = true;
        // Compile cockpit/visual/camera/contrail/visibility/audio render paths during
        // loading right before MarkHandoff() and CompactHeapForFlight() (spec 0042).
        SyncVisualsAndCameraForFrame(PhysicsDt);
        _weatherVisual?.ResetCameraVelocity();
        _fleetContrails?.ResetState();
        WarmDetonationAndDestructionJit();
        if (AircraftVisual.CreateDamagePipelinePrewarmNode() is { } dmgPrewarm)
        {
            AddChild(dmgPrewarm);
        }
    }

    private static bool s_detonationJitWarmed;

    internal static void WarmDetonationAndDestructionJit()
    {
        if (s_detonationJitWarmed)
        {
            return;
        }

        s_detonationJitWarmed = true;
        // Pre-JIT cold combat, detonation, and destruction paths during loading so the first live
        // gunfire/turret burst or bomb impact does not stall 20-35 ms compiling methods on the main thread.
        ReadOnlySpan<Type> types =
        [
            typeof(WorldDestructionState),
            typeof(StructureDamageResolver),
            typeof(StructureDestructionMapping),
            typeof(StructureBlockDamageMask),
            typeof(StructureCellDamageIndex),
            typeof(RailNetworkState),
            typeof(IronSkies.FlightModel.Combat.WeaponSystem),
            typeof(IronSkies.FlightModel.Combat.GunnerSystem),
            typeof(IronSkies.FlightModel.Combat.BallisticHitResolver),
            typeof(AaaBatteryModel),
            typeof(AaaProjectilePool),
            typeof(AaaBallisticsTable),
            typeof(AaaLightGunnerModel),
            typeof(AaaMobileMountManager),
            typeof(AaaBatteryDirector),
            typeof(AaaTurretKinematics),
            typeof(AaaSensorTracker),
            typeof(AaaFragmentationModel),
            typeof(AaaFuzePolicy),
            typeof(IronSkies.FlightModel.Vehicles.GroundVehicleDamage),
            typeof(IronSkies.FlightModel.Vehicles.AnalyticTumbleSolver),
            typeof(IronSkies.FlightModel.Vehicles.DerailmentSolver),
            typeof(CombatVisual),
            typeof(GunnerVisual),
            typeof(DamageDecals),
            typeof(DamageSmoke),
            typeof(DetonationFxSystem),
            typeof(DetonationSurfaceClassifier),
            typeof(ShockwaveRefractionCompositorEffect),
            typeof(StoreSystem),
            typeof(StoreVisual),
            typeof(TargetDestructionAnimator),
            typeof(EntityDestructionFx),
            typeof(StructureDamageFx),
            typeof(DetonationAudio),
            typeof(AaaBallisticVisuals),
            typeof(FlakBurstPoolFx),
            typeof(AaaSiteRenderer),
            typeof(AaaAudio),
            typeof(AaaAudioSynth),
            typeof(LivingWorldCatalogs),
            typeof(AirframeDamageState),
            typeof(AirframeDamageVisualModel),
        ];

        const BindingFlags Flags = BindingFlags.DeclaredOnly
            | BindingFlags.Instance
            | BindingFlags.Static
            | BindingFlags.Public
            | BindingFlags.NonPublic;

        for (int t = 0; t < types.Length; t++)
        {
            MethodInfo[] methods = types[t].GetMethods(Flags);
            for (int m = 0; m < methods.Length; m++)
            {
                MethodInfo mi = methods[m];
                if (mi.IsAbstract || mi.ContainsGenericParameters)
                {
                    continue;
                }

                try
                {
                    RuntimeHelpers.PrepareMethod(mi.MethodHandle);
                }
                catch
                {
                    // Skip any runtime-special or unsupported signature cleanly.
                }
            }
        }
    }

    /// <summary>
    /// Pre-builds every aircraft type this sortie can show so the GLB load, the LOD build
    /// and the static-surface merge run at load, not on the frame the first real instance
    /// appears (a one-off 10-60 ms hitch per type). The player's own type is already built
    /// by <see cref="BuildAircraft"/>, so only the opponent, the bomber/formation type and
    /// the perf-box escort are warmed. <c>--no-warmup</c> skips it (the pre-warm baseline);
    /// <c>--warmup-test</c> warms the five probe types instead. The hidden build is freed
    /// immediately; the merged meshes and LOD material copies are static and stay cached.
    /// </summary>
    private void WarmAircraftVisuals()
    {
        if (_noWarmup || (_headlessFastForward && !_warmupTest))
        {
            return;
        }

        var types = new List<string>();
        if (_warmupTest)
        {
            types.AddRange(WarmupProbeTypes);
        }
        else
        {
            // The bandits (CreateEnemies) use the AI opponent type.
            if (_banditCount > 0)
            {
                types.Add(_aiDefinition.Id);
            }

            // The bomber/formation (CreateBombers) uses the bomber definition's type.
            if (_bomberStart && _bomberDefinition is not null)
            {
                types.Add(_bomberDefinition.Id);
            }

            // The perf-box escorts (CreatePerfEscorts) are always P-51D.
            if (_perfBox)
            {
                types.Add("p51d-25");
            }
        }

        var sw = Stopwatch.StartNew();
        int warmed = 0;
        foreach (string type in types)
        {
            if (AircraftVisual.IsWarmed(type))
            {
                continue;
            }

            long start = Stopwatch.GetTimestamp();
            AircraftVisual.Warm(type);
            double ms = (Stopwatch.GetTimestamp() - start) * 1000.0 / Stopwatch.Frequency;
            warmed++;
            GD.Print($"[warmup] type={type} buildMs={ms:F2}");
        }

        GD.Print($"[warmup] warmed {warmed} type(s) in {sw.Elapsed.TotalMilliseconds:F1} ms");
    }

    private double _elevator;
    private double _aileron;
    private double _rudder;

    private struct ResetStartContext
    {
        public double East;
        public double North;
        public StartLocationEntry? StartLocation;
        public bool DataStartApplied;
        public double StartHeadingRad;
        public double StartAltitudeAgl;
        public bool StartAirborne;
        public bool StructuresStart;
        public ResolvedStartAltitude? LauncherStartAltitude;
        public FinalApproachSpawn? ScenarioApproach;
        public bool Airborne;
        public double InitFlapTarget;
        public double InitGearTarget;
        public double SetFocusMs;
        public StartLocationResolver.CoordinateSource SpawnSource;
        public AirborneTrimResult? AutoTrimResult;
    }

    private void ResetFlight()
    {
        long handoffStart = Stopwatch.GetTimestamp();
        _structureCrashLogged = false;
        _flightAssist.Reset();
        _prevPlayerHitTotal = 0;
        _prevPlayerHealth = double.NaN;
        _captionDeltaAccum = 0.0;
        _visualCaptionsPanel?.Reset();
        _pilotGVisionOverlay?.Reset();
        _cockpitImpulseModel.Reset();
        _cockpitViewStabilizer.Reset();
        _cockpitImpulseWeaponInit = false;
        Array.Clear(_cockpitImpulseLastSlotFired);
        _demoCockpitImpulseElapsed = 0.0;
        _demoCockpitImpulseTouchdownFired = false;
        _cachedImpulseAirfieldIndex = int.MinValue;
        _sortieDebriefModel.Reset();
        _debriefPrevWeaponImpactSeq = 0;
        _debriefWeaponHits = 0;
        if (_sortieDebriefPanel is not null && _demoDebriefMode == SortieDebriefDemoMode.None)
        {
            _sortieDebriefPanel.Close(notify: false);
        }
        _aircraft?.ResetCombatFx();
        _fleetContrails?.ResetState();
        _aircraftVisibility?.ResetState();
        ResetLivingWorldTrafficForFlight();
        if (_replaying && _replayData is not null)
        {
            ResetReplayFlight();
            return;
        }

        var ctx = default(ResetStartContext);
        ResolveResetFlightSpawn(ref ctx);
        BuildResetFlightPlayerSim(ref ctx);
        SpawnResetFlightMissionAndEntities(in ctx);
        PrewarmAndFinishResetFlight(handoffStart, in ctx);
    }

    private void ResetReplayFlight()
    {
        AircraftState initial = _replayData!.InitialState.Clone();
        if (_replayData.Globe is { } frame)
        {
            _globeFlight = new GlobeFlight(_heightmap.Meta.Origin, _ground, initial, _definition,
                airborne: true, radialGravity: frame.RadialGravity);
            _globeFlight.RestoreReplayPose(initial, frame);
        }
        _sim = new AircraftSimulator(
            _definition, initial, _globeFlight ?? _ground,
            obstacles: SimBridge.ObstaclesFor(_obstacles, _globeFlight),
            loadout: _globeFlight is null && _replayData.Start is null ? null : _loadout,
            storeCatalogue: StoreCatalog.Catalogue,
            ammoCatalogue: AmmoCatalog.Catalogue);
        if (_replayData.Start is { } start)
        {
            _sim.State.MassKg = _replayData.InitialState.MassKg;
            _sim.SetGearAndFlaps(start.Gear, start.Flap);
        }
        if (_replayData.Globe is { } globeFrame)
        {
            _sim.State.MassKg = _replayData.InitialState.MassKg;
            _sim.SetGearAndFlaps(globeFrame.Gear, globeFrame.Flap);
            _globeReplayRolling = 1469598103934665603UL;
            UpdateRenderOrigin(force: true);
            _renderOrigin.Epoch = globeFrame.OriginEpoch;
            BuildStoreHud();
            _debriefInitialStores = _sim.Stores.RemainingStores;
        }
        _sim.Health = _replayData.InitialHealth;
        _cockpitPanel.Bind(_sim);
        _mission = null;
        _missionTargets.Clear();
        _replayIndex = 0;
        _throttle = 0.0;
        _groundThrottleLatch.Disarm();
        _brake = 0.0;
        _brakeLeft = 0.0;
        _brakeRight = 0.0;
        _fire = false;
        _tick = 0;
        _lastFocusUpdateTick = -1;
        _stepClock.Reset();
        _playerDown = false;
        _allBanditsDownElapsedSeconds = -1.0;
        _terrain.Prewarm(SimBridge.ToGodot(_sim.State.Position));
        _osm.SetFocus(
            _sim.State.Position.X, _sim.State.Position.Y, immediate: true);
        _forests.Prewarm(_sim.State.Position.X, _sim.State.Position.Y,
            _sim.State.Position.Z);
        bool interactiveSpawn = !IsAutomatedOrHeadlessRun()
            && _screenshotPath is null
            && _pacing is null
            && _frameDumpDir is null
            && ReadUserOption("--terrain-lod-capture") is null
            && ReadUserOption("--ortho-capture") is null;
        _structures.SetFocus(
            _sim.State.Position.X, _sim.State.Position.Y, immediate: true,
            immediateBlockRadius: interactiveSpawn ? 10_500.0 : double.PositiveInfinity);
        PrewarmObstaclesAtSpawn();
        _airfields.SetFocus(
            _sim.State.Position.X, _sim.State.Position.Y, immediate: true);
        _combat.Globe = _renderOrigin.Globe;
        _combat.RenderOrigin = _renderOrigin;
        _combat.Bind(_sim);
        CompactHeapForFlight();
        GD.Print($"[replay] {_replayData.AircraftId}, " +
                 $"{_replayData.Frames.Length} frames");
    }

    private void ResolveResetFlightSpawn(ref ResetStartContext ctx)
    {

        // _startLocationId was resolved in _Ready: --start-location > launcher
        // selection > saved default (StartLocationResolver.SelectStartId).
        StartLocationEntry? startLocation =
            TheatreCatalog.FindStartLocation(_startLocationId);
        bool normalStartEligible = !_spawnSet && _geodeticSpawn is null
            && (_missionKind == MissionKind.None || _hasScenarioOverride)
            && !_takeoffTest && !_missionTest && !_damageTest
            && !_structuresTest && !_forestsTest
            && !_formationTest && !_gunnerTest && !_warmupTest
            && ((!_strikeStart && !_huntStart && !_bomberStart && !_duel) || _hasScenarioOverride)
            && !_milanRoute && !_destructionTest;

        bool dataStartApplied = false;
        double startEast = 0.0;
        double startNorth = 0.0;
        double startHeadingRad = _spawnHeadingRad;
        double startAltitudeAgl = 0.0;
        bool startAirborne = false;
        string? startSkipReason = null;

        if (_universalGlobe && normalStartEligible)
        {
            (double anchorLatDeg, double anchorLonDeg) = ResolveUniversalAnchorDegrees();
            RebaseUniversalAnchorForSpawn(anchorLatDeg, anchorLonDeg);
            dataStartApplied = _geodeticSpawn is null && startLocation is not null;
            startEast = 0.0;
            startNorth = 0.0;
            if (dataStartApplied && startLocation is not null)
            {
                startAirborne = startLocation.Airborne;
                startAltitudeAgl = startLocation.AltitudeMeters;
                if (!_spawnHeadingSet)
                {
                    startHeadingRad = Mathf.DegToRad(startLocation.HeadingDegrees);
                    _spawnHeadingRad = startHeadingRad;
                }
            }
        }
        else if (startLocation is { RequiresEurope: true } && normalStartEligible)
        {
            string requiredTheatre = startLocation.RequiredTheatre;
            bool theatreLoaded = string.Equals(_theatreRequest, requiredTheatre, StringComparison.OrdinalIgnoreCase)
                && (_patchManager is not null || _globe);
            bool patchOk = startLocation.LayerId.Length == 0
                || string.Equals(startLocation.LayerId, requiredTheatre, StringComparison.OrdinalIgnoreCase)
                || _globe
                || (_patchManager is not null && _patchManager.TryGetPatch(startLocation.LayerId, out _));
            if (!theatreLoaded)
            {
                startSkipReason = $"requires the {requiredTheatre} theatre";
            }
            else if (startLocation.GlobeOnly && !_globe)
            {
                startSkipReason = "requires round-Earth (--globe) mode";
            }
            else if (!patchOk)
            {
                startSkipReason = $"terrain layer '{startLocation.LayerId}' is not installed";
            }
            else
            {
                var startGeodetic = GlobeGeodesy.Geodetic.FromDegrees(
                    startLocation.Latitude, startLocation.Longitude);
                Vec3 grid = new GlobeNavigation(_heightmap.Meta.Origin).ToGrid(startGeodetic);
                if (Math.Abs(grid.X) <= _heightmap.HalfExtent && Math.Abs(grid.Y) <= _heightmap.HalfExtent)
                {
                    dataStartApplied = true;
                    startEast = grid.X;
                    startNorth = grid.Y;
                    startAirborne = startLocation.Airborne;
                    startAltitudeAgl = startLocation.AltitudeMeters;
                    if (!_spawnHeadingSet)
                    {
                        startHeadingRad = GlobeNavigation.TrueToGrid(
                            Mathf.DegToRad(startLocation.HeadingDegrees), startGeodetic);
                        _spawnHeadingRad = startHeadingRad;
                    }
                }
                else
                {
                    startSkipReason = "lies outside the loaded terrain extent";
                }
            }
        }

        if (_universalGlobe && startLocation is { RequiresEurope: true } && normalStartEligible && !dataStartApplied)
        {
            // Geodetic spawn overrides startLocation silently in universal globe mode.
        }
        else if (startLocation is { RequiresEurope: true } && normalStartEligible && !dataStartApplied)
        {
            GD.PushWarning(
                $"[start] {startLocation.Id} ignored: {startSkipReason ?? "unavailable"}; spawning at the airfield");
        }

        // Precedence: --spawn-* > an applicable data start > the sortie
        // fallback (StartLocationResolver.SelectCoordinates).
        StartLocationResolver.CoordinateSelection spawn =
            StartLocationResolver.SelectCoordinates(
                _spawnSet, _spawnEast, _spawnNorth,
                dataStartApplied,
                startEast,
                startNorth,
                _strikeTest ? StrikeEast
                    : _destructionTest ? DestructionTestStartEast
                    : _strikeStart ? 900.0 : Airfield.East,
                _strikeTest ? StrikeStartNorth
                    : _destructionTest ? DestructionTestStartNorth
                    : _strikeStart ? 7000.0 : Airfield.SouthThreshold + 120.0);
        double east = _universalGlobe && !_spawnSet ? 0.0 : spawn.East;
        double north = _universalGlobe && !_spawnSet ? 0.0 : spawn.North;
        bool structuresStart = _structuresTest && _structuresPaths.Count > 0;
        _traversalModel.Reset();
        _traversalLastTimestamp = 0;
        _traversalWarmupFrames = 0;
        _traversalDistanceMeters = 0.0;
        _traversalRecordedDistance = 0.0;
        _traversalReported = false;
        if (structuresStart)
        {
            (double East, double North) first = _structuresPaths[0].Points[0];
            east = first.East;
            north = first.North;
        }
        _resolvedStartEast = east;
        _resolvedStartNorth = north;
        _resolvedStartHeadingRad = _geodeticSpawn is null && !dataStartApplied ? 0.0 : startHeadingRad;

        bool isAutomatedOrScriptedRun = _takeoffTest || _missionTest || _strikeTest
            || _formationTest || _gunnerTest || _warmupTest || _benchmarkMode
            || _replaying || _perfBox || _structuresTest || _forestsTest
            || _traversalTest || _destructionTest || _bridgeDamTest || _bridgeDamVisualProof
            || _damageTest || _milanRoute || _scriptedMission is not null || _mapEditorMode;
        bool hasCliAltOrAirStart = _airStart || _spawnAltitude > 0.0 || _spawnAltitudeAgl > 0.0;
        ResolvedStartAltitude? launcherStartAlt = SinglePlayerMissionSettingsModel.ResolveLauncherStartAltitude(
            LaunchConfig.StartAltitudeAglMeters,
            hasCliAltOrAirStart,
            isAutomatedOrScriptedRun,
            dataStartApplied,
            startAirborne,
            startAltitudeAgl,
            _hasScenarioOverride,
            _scenario);

        bool useApproachGeometry = launcherStartAlt?.UseApproachGeometry
            ?? (_hasScenarioOverride && _scenario.UseApproachGeometry);
        FinalApproachSpawn? scenarioApproach = null;
        if (useApproachGeometry && !_spawnSet && _geodeticSpawn is null)
        {
            SingleMissionScenarioModel.TryResolveApproachAirfield(
                Airfield.RegisteredAirfields,
                _startLocationId,
                east,
                north,
                out AirfieldPlacementSpec approachAirfield);

            double halfLen = approachAirfield.LengthMeters * 0.5;
            double threshE = approachAirfield.CenterEast - halfLen * approachAirfield.FwdE;
            double threshN = approachAirfield.CenterNorth - halfLen * approachAirfield.FwdN;
            double prelimE = threshE - SingleMissionScenarioModel.ApproachDistanceMeters * approachAirfield.FwdE;
            double prelimN = threshN - SingleMissionScenarioModel.ApproachDistanceMeters * approachAirfield.FwdN;

            // Focus terrain at the approach point first so fine tiles/patches load before sampling ground.
            _terrain.SetFocus(new Vector3((float)prelimE, 0.0f, (float)-prelimN), immediatePatches: true);
            for (double d = -SingleMissionScenarioModel.ApproachDistanceMeters; d <= approachAirfield.LengthMeters; d += 500.0)
            {
                _ = _ground.HeightAt(threshE + approachAirfield.FwdE * d, threshN + approachAirfield.FwdN * d);
            }

            double thresholdGround = _ground.HeightAt(threshE, threshN);
            double approachGround = _ground.HeightAt(prelimE, prelimN);
            double refGround = System.Math.Max(thresholdGround, approachGround);
            double approachAglMeters = launcherStartAlt?.AltitudeAglMeters
                ?? SingleMissionScenarioModel.ApproachAltitudeAglMeters;

            FinalApproachSpawn approach = SingleMissionScenarioModel.ComputeFinalApproachSpawn(
                in approachAirfield,
                refGround,
                _definition,
                aglMeters: approachAglMeters);
            scenarioApproach = approach;
            east = approach.EastMeters;
            north = approach.NorthMeters;
            startHeadingRad = approach.HeadingRad;
            _resolvedStartEast = east;
            _resolvedStartNorth = north;
            _resolvedStartHeadingRad = approach.HeadingRad;
            GD.Print(FormattableString.Invariant(
                $"[scenario] approach airfield={approachAirfield.Id} dist={approach.DistanceToThresholdMeters:F0}m altMsl={approach.AltitudeMeters:F1}m speed={approach.ApproachSpeedMs:F1}m/s hdg={approach.HeadingRad / GlobeGeodesy.Degrees:F1}° gear={approach.GearDown:F1} flaps={approach.Flaps:F1}"));
        }

        // Load the patch under the spawn before sampling the ground and before
        // Prewarm builds the nearby chunk meshes.
        long setFocusStart = Stopwatch.GetTimestamp();
        _terrain.SetFocus(
            new Vector3((float)east, 0.0f, (float)-north), immediatePatches: true);
        double setFocusMs = (Stopwatch.GetTimestamp() - setFocusStart) * 1000.0 / Stopwatch.Frequency;
        if (dataStartApplied && startLocation?.Kind == StartLocationKind.Airfield)
        {
            double fwdE = Math.Sin(startHeadingRad);
            double fwdN = Math.Cos(startHeadingRad);
            for (double d = -100.0; d <= 1600.0; d += 200.0)
            {
                _ = _ground.HeightAt(east + fwdE * d, north + fwdN * d);
            }
        }
        if (_takeoffTest)
        {
            if (_obstacles is StructureObstacleField obstacleField)
            {
                obstacleField.Prewarm(
                    Airfield.East, Airfield.North,
                    Airfield.LengthMeters + Airfield.ClearCorridorEnds);
            }

            // Touch every terrain source needed by the completed takeoff corridor while
            // the spawn focus is in immediate mode, so lazy tile completion cannot
            // alter contact later in the run.
            for (double routeNorth = Airfield.SouthThreshold - 50.0;
                 routeNorth <= Airfield.SouthThreshold + Airfield.LengthMeters + 500.0;
                 routeNorth += 50.0)
            {
                _ = _ground.HeightAt(Airfield.East - 25.0, routeNorth);
                _ = _ground.HeightAt(Airfield.East + 25.0, routeNorth);
            }
        }

        ctx.StartLocation = startLocation;
        ctx.DataStartApplied = dataStartApplied;
        ctx.StartHeadingRad = startHeadingRad;
        ctx.StartAltitudeAgl = startAltitudeAgl;
        ctx.StartAirborne = startAirborne;
        ctx.StructuresStart = structuresStart;
        ctx.LauncherStartAltitude = launcherStartAlt;
        ctx.ScenarioApproach = scenarioApproach;
        ctx.East = east;
        ctx.North = north;
        ctx.SetFocusMs = setFocusMs;
        ctx.SpawnSource = spawn.Source;
    }

    private void BuildResetFlightPlayerSim(ref ResetStartContext ctx)
    {
        double east = ctx.East;
        double north = ctx.North;
        StartLocationEntry? startLocation = ctx.StartLocation;
        bool dataStartApplied = ctx.DataStartApplied;
        double startHeadingRad = ctx.StartHeadingRad;
        double startAltitudeAgl = ctx.StartAltitudeAgl;
        bool startAirborne = ctx.StartAirborne;
        bool structuresStart = ctx.StructuresStart;
        FinalApproachSpawn? scenarioApproach = ctx.ScenarioApproach;

        double ground = _ground.HeightAt(east, north);
        bool scenarioForcesGround = _hasScenarioOverride && _scenario.ForceOnGround && !_airStart;
        bool airborne = ctx.LauncherStartAltitude is { } resolvedLauncherAlt
            ? resolvedLauncherAlt.Airborne
            : !scenarioForcesGround && (
                _airStart || scenarioApproach.HasValue
                || (_hasScenarioOverride && _scenario.AirborneOverride)
                || (dataStartApplied && startAirborne) || structuresStart
                || _strikeStart || _huntStart || _bomberStart || _duel || _destructionTest
                || (_scriptedMission is { AltitudeM: > 0.5 }));
        double structuresHeading = structuresStart
            ? _structuresPaths[0].Sample(0.0).HeadingRad : 0.0;
        double spawnAltitude = _spawnAltitude > 0.0
            ? _spawnAltitude
            : _spawnAltitudeAgl > 0.0
                ? ground + Math.Max(20.0, _spawnAltitudeAgl)
                : scenarioApproach is { } appAlt ? appAlt.AltitudeMeters
            : ctx.LauncherStartAltitude is { Airborne: true } launcherAlt
                ? ground + launcherAlt.AltitudeAglMeters
            : _milanRoute ? GlobeNavigation.Milan.Height - 500
            : ground + (structuresStart ? _structuresAgl
                : _scriptedMission is not null ? _scriptedMission.AltitudeM
                : _hasScenarioOverride && _scenario.AirborneOverride ? _scenario.AltitudeAglMeters
                : dataStartApplied ? startAltitudeAgl
                : _strikeStart ? 250.0
                : _destructionTest ? DestructionTestAgl
                : _benchmarkMode ? 800.0
                : _huntStart || _bomberStart || _duel ? 1500.0
                : 2000.0);
        double spawnSpeed = structuresStart ? _structuresSpeed
            : scenarioApproach is { } appSpd ? appSpd.ApproachSpeedMs
            : ctx.LauncherStartAltitude is { Airborne: true }
                ? SingleMissionScenarioModel.ComputeAirborneSpawnSpeedMs(_scenario, _definition, spawnAltitude)
            : _hasScenarioOverride && _scenario.AirborneOverride
                ? SingleMissionScenarioModel.ComputeAirborneSpawnSpeedMs(_scenario, _definition, spawnAltitude)
            : _strikeStart ? (_definition.VneIasMs > 0.0 && _definition.VneIasMs * 0.80 < 90.0 && !_strikeTest
                ? SingleMissionScenarioModel.ComputeAirborneSpawnSpeedMs(_scenario, _definition, spawnAltitude)
                : 90.0)
            : _destructionTest ? DestructionTestSpeed
            : ((_definition.EngineUnits.Length > 0 && _definition.EngineUnits[0].IsDirectThrust)
                || (_definition.VneIasMs > 0.0 && _definition.VneIasMs * 0.80 < 120.0))
                && !_takeoffTest && !_missionTest && !_strikeTest && !_formationTest && !_gunnerTest && !_warmupTest
                ? SingleMissionScenarioModel.ComputeAirborneSpawnSpeedMs(_scenario, _definition, spawnAltitude)
            : 120.0;
        double spawnHeading = structuresStart ? structuresHeading
            : scenarioApproach is { } appHdg ? appHdg.HeadingRad
            : dataStartApplied ? startHeadingRad : _spawnHeadingRad;
        AircraftState state = airborne
            ? AircraftState.CreateAirborne(
                _definition,
                altitudeMeters: spawnAltitude,
                speedMs: spawnSpeed,
                headingRad: spawnHeading,
                eastMeters: east, northMeters: north)
            : AircraftState.CreateOnGround(
                _definition, ground,
                headingRad: _geodeticSpawn is null && !dataStartApplied ? 0 : startHeadingRad,
                eastMeters: east, northMeters: north);
        _globeFlight = _globe
            ? (_universalGlobe
                ? CreateUniversalGlobeFlight(state, airborne)
                : new GlobeFlight(_heightmap.Meta.Origin, _ground, state, _definition, airborne,
                    HasUserFlag("--globe-radial-gravity"), _globeCombatDiagnostics))
            : null;
        IObstacleField playerObstacles = SimBridge.ObstaclesFor(_obstacles, _globeFlight);
        if (_takeoffTrace)
        {
            _takeoffObstacles = new CountingObstacleField(playerObstacles);
            playerObstacles = _takeoffObstacles;
        }

        _autopilotTrueHeading = _globeFlight?.TrueHeading ?? 0;
        AircraftSimulator NewPlayerSim(AircraftState start)
        {
            var sim = new AircraftSimulator(
                _definition, start, _globeFlight ?? _ground,
                obstacles: playerObstacles,
                loadout: _loadout, storeCatalogue: StoreCatalog.Catalogue,
                forestCanopy: _traversalTest ? null : SimBridge.ForestCanopyFor(_forests, _globeFlight),
                ammoCatalogue: AmmoCatalog.Catalogue);
            if (_sessionDamageResolver is not null)
            {
                sim.Stores.StructureImpactHandler = _sessionDamageResolver;
            }
            if (_releaseModeOverride.HasValue || _releaseIntervalOverride.HasValue)
            {
                sim.Stores.ConfigureReleaseOverride(_releaseModeOverride, _releaseIntervalOverride);
            }

            return sim;
        }

        _sim = NewPlayerSim(state);
        _takeoffPilot = _takeoffTest ? new TakeoffPilot(_definition) : null;
        if (_seedGearFlaps && _demoControls is { } seeded)
        {
            _sim.SetGearAndFlaps(seeded.GearDown, seeded.Flaps);
        }
        else if (string.Equals(_demoAudioSequence, "approach", StringComparison.OrdinalIgnoreCase))
        {
            // Seed mid-retract gear/flaps so the 8.5 s approach recording captures both
            // hydraulic gear transit + staggered downlock clunk-thunk AND pneumatic flap hiss + stop.
            _sim.SetGearAndFlaps(0.55, 0.55);
        }
        else if (scenarioApproach is { } approachSetup)
        {
            _sim.SetGearAndFlaps(approachSetup.GearDown, approachSetup.Flaps);
        }
        else if (airborne)
        {
            _sim.SetGearAndFlaps(0.0, 0.0);
        }

        double initFlapTarget = scenarioApproach is { } approachFlapInit ? approachFlapInit.Flaps : 0.0;
        double initGearTarget = scenarioApproach is { } approachGearInit
            ? approachGearInit.GearDown
            : airborne ? 0.0 : 1.0;
        const double initRadiator = 0.5;
        const double initMixture = 0.85;
        bool autoTrimEligible = airborne
            && !_takeoffTest && !_missionTest && !_strikeTest && !_formationTest
            && !_gunnerTest && !_destructionTest && !_damageTest && !_warmupTest
            && !_structuresTest && !_forestsTest && !_traversalTest
            && !_benchmarkMode && !_replaying && !_perfBox && !_mapEditorSmoke
            && !_milanRoute && _globeProfileFrames is null
            && _demoControls is null
            && string.IsNullOrEmpty(_demoAudioSequence)
            && !HasUserFlag("--trim-test");
        AirborneTrimResult? autoTrimResult = null;
        if (autoTrimEligible)
        {
            double glideslopeRad = scenarioApproach.HasValue
                ? SingleMissionScenarioModel.ComputeApproachGlideslopeRad(
                    ctx.LauncherStartAltitude?.AltitudeAglMeters
                    ?? SingleMissionScenarioModel.ApproachAltitudeAglMeters)
                : 0.0;
            Vec3 savedGlobeGridPos = _sim.State.Position;
            if (_globeFlight is not null)
            {
                // GlobeFlight.ContactAt expects local integration-frame offsets; keep Z = MSL
                // so ISA density matches spawn altitude while horizontal offset stays at origin.
                _sim.State.Position = new Vec3(0.0, 0.0, savedGlobeGridPos.Z);
            }
            AirborneTrimResult settled = AirborneSpawnTrimmer.SolveAndSettle(
                _sim,
                spawnHeading,
                spawnSpeed,
                glideslopeRad,
                initGearTarget,
                initFlapTarget,
                initMixture,
                initRadiator);
            if (_globeFlight is not null)
            {
                _sim.State.Position = savedGlobeGridPos;
            }
            if (_recordPath is not null)
            {
                // A replay starts with a new simulator, so the recording must not keep the settled engine.
                _sim = NewPlayerSim(_sim.State);
                _sim.SetGearAndFlaps(initGearTarget, initFlapTarget);
            }
            autoTrimResult = settled;
            _globeFlight?.ResetPoseFromGrid(_sim.State);
            _autopilotTrueHeading = _globeFlight?.TrueHeading ?? 0.0;
            GD.Print(FormattableString.Invariant(
                $"[auto-trim] thr={settled.Throttle:F3} elevTrim={settled.TrimElevator:F3} ailTrim={settled.TrimAileron:F3} rudTrim={settled.TrimRudder:F3} alpha={settled.AlphaRad / DeterministicMath.DegToRad:F2}deg"));
        }
        ctx.Airborne = airborne;
        ctx.InitFlapTarget = initFlapTarget;
        ctx.InitGearTarget = initGearTarget;
        ctx.AutoTrimResult = autoTrimResult;

        _demoAudioElapsed = 0.0;
        _demoAudioStarted = false;
        _demoAudioShutdownFired = false;
        _demoAudioHitsTriggered = 0;
        _audioFlybyCamEnu = null;
        _hasPrevListenerPos = false;
        _flybyState.Reset();
        _hasCinemaSmoothedUp = false;
        _hasLastFlybyPose = false;
        _flybyManualPositioned = false;
        _flybyYawRad = 0.0f;
        _flybyPitchDeg = 0.0f;
        _flybyDistance = 28.0f;
        _flybyFovOffsetDeg = 0.0f;
        _trackState.Reset();
        ResetTrackCinemaTargetHysteresis();
        _hasCinemaSmoothedUp = false;
        _camFixedAnchorInitialized = false;
        _camFixedSpawnRight = Vec3.UnitX;
        _camFixedSpawnFwd = Vec3.UnitY;
        _camFixedSpawnUp = Vec3.UnitZ;
        _camFixedState.Reset();
        _camFixedImpactSum = Vec3.Zero;
        _camFixedImpactCount = 0;
        _camFixedFirstImpactTick = -1;
        _levelPilot.Reset();
        _autopilotAltitude = 0.0;
        _lastTrackTargetKind = CinemaTargetKind.None;

        // The strike test holds the release altitude for the whole level pass.
        _strikeHoldAltitude = _strikeTest ? state.Position.Z : 0.0;
        _destructionTestHoldAltitude = _destructionTest ? state.Position.Z : 0.0;
        _destructionTestGunChecked = false;
        _destructionTestReleased = false;
        _destructionTestDetonated = false;
        _destructionTestDone = false;
        _destructionTestPostDetTicks = 0;
        _destructionTestDetonations.Clear();
        _destructionTestTrackIntegral = 0.0;
        _destructionTestAileronTrim = 0.0;
        _strikeReleaseTick = -1;
        _strikeReleased = false;
        _strikeTrackIntegral = 0.0;
        _strikeAileronTrim = 0.0;
        _strikeAfterCaptured = false;
        _strikeStoresBefore = "";
        _strikeStoresAfter = "";
        _strikeDetonations.Clear();
        _strikeDetonationTick = -1;
        _strikeReportTick = -1;
        _strikeShots.Clear();
        _camPosOverride = null;
        _camTargetOverride = null;
        _cockpitFixateTargetInitialized = false;
        ResetBombingState();
        ResetPlayerGunnerState();
        ResetExplosionsAndDestruction();
        _detonationAudio?.ResetAll();

        BuildStoreHud();
        _debriefInitialStores = _sim.Stores.RemainingStores;

        _traversalModel.Reset();
        _traversalLastTimestamp = 0;
        _traversalWarmupFrames = 0;
        _traversalDistanceMeters = 0.0;
        _traversalRecordedDistance = 0.0;
        _traversalReported = false;
        if (structuresStart)
        {
            _structuresPathIndex = 0;
            _structuresPathDistance = 0.0;
            _structuresAltitude = state.Position.Z;
            GD.Print($"[structures-test] path {_structuresPaths[0].Name} start "
                + $"length={_structuresPaths[0].Length:F0} m");
        }

        // Place the world in the new origin cell before the initial enemies and
        // wingmen are created, so their first transforms are already relative.
        UpdateRenderOrigin(force: true);

        // Report the location actually applied, not the requested id: a dropped
        // start spawns at the airfield (with a warning above).
        string appliedStartId = dataStartApplied
            ? startLocation!.Id
            : ctx.SpawnSource == StartLocationResolver.CoordinateSource.Spawn
                ? "spawn"
                : "airfield";
        GD.Print($"[start] {appliedStartId} east={east:0} north={north:0} "
                 + $"airborne={airborne} gear={_sim.GearPosition:0.00}");
        if ((_geodeticSpawn is not null || dataStartApplied) && _globeFlight is { } geodeticFlight)
        {
            var p = geodeticFlight.PositionMsl;
            GD.Print(FormattableString.Invariant(
                $"[geodetic-start] lat={p.Latitude / GlobeGeodesy.Degrees:F8} lon={p.Longitude / GlobeGeodesy.Degrees:F8} hMsl={p.Height:F2}m heading={geodeticFlight.TrueHeading / GlobeGeodesy.Degrees:F6}°T"));
        }
    }

    private void SpawnResetFlightMissionAndEntities(in ResetStartContext ctx)
    {
        double east = ctx.East;
        double north = ctx.North;
        bool airborne = ctx.Airborne;
        bool structuresStart = ctx.StructuresStart;
        FinalApproachSpawn? scenarioApproach = ctx.ScenarioApproach;
        AirborneTrimResult? autoTrimResult = ctx.AutoTrimResult;
        const double initRadiator = 0.5;
        const double initMixture = 0.85;
        double initFlapTarget = ctx.InitFlapTarget;
        double initGearTarget = ctx.InitGearTarget;

        _cockpitPanel.Bind(_sim);
        _missionTargets.Clear();
        _scriptedSession = null;
        _scriptedResultRecorded = false;
        if (_scriptedMission is not null)
        {
            _scriptedSession = new ScriptedMissionSession(_scriptedMission);
            var objectives = new MissionObjective[_scriptedSession.ObjectivesCount];
            for (int i = 0; i < objectives.Length; i++)
            {
                ScriptedObjectiveProgress slot = _scriptedSession.GetObjective(i);
                objectives[i] = new MissionObjective
                {
                    Label = slot.Label,
                    Required = slot.Required,
                };
            }

            _mission = new MissionState
            {
                Name = _scriptedMission.Title,
                Brief = _scriptedMission.Briefing,
                Objectives = objectives,
            };
        }
        else
        {
            _mission = _milanRoute ? new MissionState
            {
                Name = "Normandy–Milan",
                Brief = "Follow the formation on its geodesic transit to Milan.",
                Objectives = [new MissionObjective { Label = "Formation reaches Milan" }],
            } : _missionKind switch
            {
                MissionKind.Strike => CreateStrikeMission(),
                MissionKind.Hunt => _banditCount > 0 ? CreateHuntMission() : null,
                MissionKind.Bomber => CreateBomberMission(
                    _formationId is null ? 3 : _formationSize),
                _ => null,
            };
        }
        AddTargets(_sim);
        CreateEnemies(east, north, _sim.State.Position.Z, airborne);
        CreateBombers(east, north, _sim.State.Position.Z, airborne);
        CreateWingmen();
        GD.Print(FormattableString.Invariant(
            $"[forces] bandits={_enemies.Count} allies={_wingmen.Count} bombers={_bombers.Count} altAgl={_sim.State.Position.Z - _ground.HeightAt(east, north):F1}m airborne={airborne}"));
        if (_perfBox)
        {
            CreatePerfEscorts();
        }
        _throttle = autoTrimResult is { } autoTrimSolved
            ? autoTrimSolved.Throttle
            : scenarioApproach is { } approachControls
                ? approachControls.Throttle
                : airborne ? 0.75 : 0.0;
        _traversalModel.Reset();
        _traversalLastTimestamp = 0;
        _traversalWarmupFrames = 0;
        _traversalDistanceMeters = 0.0;
        _traversalRecordedDistance = 0.0;
        _traversalReported = false;
        if (structuresStart)
        {
            _throttle = 1.0;
        }
        if (!airborne && !structuresStart)
        {
            _throttle = 0.0;
            _groundThrottleLatch.Arm();
        }
        else
        {
            _groundThrottleLatch.Disarm();
        }
        _brake = 0.0;
        _brakeLeft = 0.0;
        _brakeRight = 0.0;
        _radiator = initRadiator;
        _mixture = initMixture;
        _fire = false;
        _fireMask = WeaponFireMask.All;
        _fireRockets = false;
        _prevSuperchargerKey = false;
        _prevEngineStartStopKey = false;
        _prevCanopyToggleKey = false;
        _manualCanopyOpen = false;
        _flapOverspeedWarnCooldown = 0.0;
        _aircraft?.SetCanopyOverride(_canopyOverrideMode, _canopyOverrideFraction);
        _flapTarget = initFlapTarget;
        _gearTarget = initGearTarget;
        _trimElevator = autoTrimResult?.TrimElevator ?? 0.0;
        _trimAileron = autoTrimResult?.TrimAileron ?? 0.0;
        _trimRudder = autoTrimResult?.TrimRudder ?? 0.0;
        _elevator = 0.0;
        _aileron = 0.0;
        _rudder = 0.0;
    }

    private void PrewarmAndFinishResetFlight(long handoffStart, in ResetStartContext ctx)
    {
        _lastPlayerControls = new Controls(
            Throttle: _throttle,
            Flaps: _flapTarget,
            GearDown: _gearTarget,
            Radiator: _radiator,
            Mixture: _mixture,
            TrimElevator: _trimElevator,
            TrimAileron: _trimAileron,
            TrimRudder: _trimRudder);
        _enginePanel.Bind(_definition);
        _enginePanel.SyncFrom(
            _sim, in _lastPlayerControls, GameSettings.HudScale, GetViewport().GetVisibleRect().Size);
        _aircraft?.UpdateFrom(_sim, 0.0, _lastPlayerControls);
        _telemetryGraphPanel.Reset();
        _graphMaxFrameMs = 0.0;
        _graphLastFrameMs = 0.0;
        _graphPrevGcPause = GC.GetTotalPauseDuration();
        _tick = 0;
        _lastFocusUpdateTick = -1;
        _stepClock.Reset();
        // Set the far range and local weather visuals before prewarm builds the first far mesh.
        _weatherVisual?.ResetCameraVelocity();
        _weatherVisual?.Update(
            _weatherPreset, _sim, _ground, _heightmap.Meta.Origin, _globeFlight,
            _weatherSessionSeed, 0.0, 0.0, _camera,
            _cameraMode == CameraMode.Cockpit && _audioFlybyCamEnu is null,
            _aircraft?.CanopyOpenFraction ?? 0.0, force: true);
        _viewRange.UpdateViewRange(force: true);
        _weatherVisual?.Update(
            _weatherPreset, _sim, _ground, _heightmap.Meta.Origin, _globeFlight,
            _weatherSessionSeed, 0.0, 0.0, _camera,
            _cameraMode == CameraMode.Cockpit && _audioFlybyCamEnu is null,
            _aircraft?.CanopyOpenFraction ?? 0.0, force: true);
        if (_renderOrigin.Globe is { } resetGlobe)
        {
            _clouds?.UpdateGlobe(
                resetGlobe, _renderOrigin.East, _renderOrigin.North, _viewRange.OuterMeters);
        }
        long prewarmStart = Stopwatch.GetTimestamp();
        _terrain.Prewarm(SimBridge.ToGodot(_sim.State.Position));
        double terrainPrewarmMs = (Stopwatch.GetTimestamp() - prewarmStart) * 1000.0 / Stopwatch.Frequency;
        long streamersStart = Stopwatch.GetTimestamp();
        _osm.SetFocus(
            _sim.State.Position.X, _sim.State.Position.Y, immediate: true);
        _forests.Prewarm(_sim.State.Position.X, _sim.State.Position.Y,
            _sim.State.Position.Z);
        bool interactiveSpawn = !IsAutomatedOrHeadlessRun()
            && _screenshotPath is null
            && _pacing is null
            && _frameDumpDir is null
            && ReadUserOption("--terrain-lod-capture") is null
            && ReadUserOption("--ortho-capture") is null;
        _structures.SetFocus(
            _sim.State.Position.X, _sim.State.Position.Y, immediate: true,
            immediateBlockRadius: interactiveSpawn ? 10_500.0 : double.PositiveInfinity);
        PrewarmObstaclesAtSpawn();
        _structureDamageFx?.SetFocus(_sim.State.Position.X, _sim.State.Position.Y);
        _damHydrologyRenderer?.EnsureNear(_sim.State.Position.X, _sim.State.Position.Y);
        _airfields.SetFocus(
            _sim.State.Position.X, _sim.State.Position.Y, immediate: true,
            immediateRadius: interactiveSpawn ? 10_000.0 : double.PositiveInfinity);
        _terrain.CollectCompletedDetail();
        double streamersMs = (Stopwatch.GetTimestamp() - streamersStart) * 1000.0 / Stopwatch.Frequency;
        var fighters = new AircraftSimulator[
            _enemies.Count + _bombers.Count + _wingmen.Count];
        int fighterIndex = 0;
        foreach (Enemy enemy in _enemies)
        {
            fighters[fighterIndex++] = enemy.Sim;
        }

        foreach (Bomber bomber in _bombers)
        {
            fighters[fighterIndex++] = bomber.Sim;
        }

        foreach (Wingman wingman in _wingmen)
        {
            fighters[fighterIndex++] = wingman.Sim;
        }

        _combat.Globe = _renderOrigin.Globe;
        _combat.RenderOrigin = _renderOrigin;
        _combat.Bind(_sim, fighters);
        BindGunners();
        SeedLivingWorldTrafficForFlight(ctx.East, ctx.North, ctx.Airborne);
        if (_gunnerTest)
        {
            // The scripted fighter attack starts 6 o'clock high on the box (spec 0011 S2b
            // goal 5); the mounts fire as the player closes. Deterministic (pure state).
            SetupGunnerTest();
        }

        if (_recordPath is not null)
        {
            BeginRecording();
        }
        WarmCombatAndVisualJit();
        double handoffMs = (Stopwatch.GetTimestamp() - handoffStart) * 1000.0 / Stopwatch.Frequency;
        GD.Print($"[spawn] handoff={handoffMs:0.0} ms (terrainFocus={ctx.SetFocusMs:0.0} ms terrainPrewarm={terrainPrewarmMs:0.0} ms streamers={streamersMs:0.0} ms)");
        _pacing?.MarkHandoff();
        GpuBudgetDiagnostics.MarkHandoff();
        CompactHeapForFlight();
    }

    /// <summary>Counts every renderable surface in an aircraft visual subtree (perf-box debug).</summary>
    private static int CountSurfaces(AircraftVisual visual)
    {
        int count = 0;
        CountSurfacesNode(visual, ref count);
        return count;
    }

    private static void CountSurfacesNode(Node node, ref int count)
    {
        if (node is MeshInstance3D mesh && mesh.Mesh is Mesh m)
        {
            count += m.GetSurfaceCount();
        }

        foreach (Node child in node.GetChildren())
        {
            CountSurfacesNode(child, ref count);
        }
    }

    /// <summary>
    /// Spawns the --perf-box escort flight (spec 0011 W2-09 follow-up): a row of
    /// kinematic fighter visuals near the box leader, so the measurement scene has the
    /// 36 + 16 mix without running extra sims. They follow the leader each frame (no AI).
    /// </summary>
    private void CreatePerfEscorts()
    {
        foreach (AircraftVisual visual in _perfEscortVisuals)
        {
            visual.QueueFree();
        }

        _perfEscortVisuals.Clear();
        _perfEscortOffsets.Clear();
        if (_perfEscorts <= 0 || _bombers.Count == 0)
        {
            return;
        }

        for (int i = 0; i < _perfEscorts; i++)
        {
            var visual = new AircraftVisual();
            visual.Build("p51d-25", new Color(0.20f, 0.27f, 0.17f));
            AddChild(visual);
            _perfEscortVisuals.Add(visual);

            // Four abreast, 60 m apart, in two rows just ahead of the leader so the
            // escorts sit in the same LOD band as the box (a worst case for draw calls).
            double lateral = ((i % 4) - 1.5) * 60.0;
            double back = -40.0 - (i / 4) * 90.0;
            _perfEscortOffsets.Add(new Vector3((float)lateral, 0.0f, (float)back));
        }

        UpdatePerfEscorts();
    }

    /// <summary>Places the --perf-box escorts relative to the current box leader (no sim).</summary>
    private void UpdatePerfEscorts()
    {
        if (_perfEscortVisuals.Count == 0 || _bombers.Count == 0)
        {
            return;
        }

        int leader = _bomberFormation?.LeaderIndex is int index
            && index >= 0 && index < _bombers.Count
            ? index
            : 0;
        Bomber lead = _bombers[leader];
        Basis basis = SimBridge.ToGodot(lead.Sim.State.Orientation);
        Vector3 position = SimBridge.ToGodot(lead.Sim.State.Position, _renderOrigin);
        for (int i = 0; i < _perfEscortVisuals.Count; i++)
        {
            Vector3 offset = _perfEscortOffsets[i];
            Vector3 world = position
                + basis.X * offset.X
                + basis.Y * offset.Y
                + basis.Z * offset.Z;
            _perfEscortVisuals[i].GlobalTransform = new Transform3D(basis, world);
        }
    }

}
