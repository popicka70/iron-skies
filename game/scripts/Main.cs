using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.Runtime;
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
using IronSkies.Game.World;

namespace IronSkies.Game;

/// <summary>
/// Sandbox demo: flies the Spitfire data set over the 40 × 40 km Normandy heightmap.
/// Proves the engine/simulation boundary, the coordinate mapping, the 240 Hz fixed
/// step, terrain rendering and terrain-aware ground contact. Art lands in M2.
/// </summary>
public partial class Main : Node3D
{
    private const double PhysicsDt = 1.0 / 240.0;

    // Scripted strike-test geometry (spec 0011 S5b rework goal 1). The P-47 starts at
    // StrikeStartNorth on the StrikeEast line at StrikeAltitudeAgl, flies level north, and
    // releases the 2x500lb pair when the predicted impact reaches the target cluster at
    // StrikeTargetNorth. The 500 lb bomb falls ~617 m forward from 250 m AGL at 90 m/s
    // (measured with the StoreSystem free-fall model) against 642.6 m in vacuum, so the
    // predictor uses the vacuum fall time and StrikeBombRangeFactor = 0.96. (A fixed release
    // northing only worked for one exact release speed; ADR-0018 changed the P-47's level-off
    // transient and the fixed point threw the stick 22 m long.)
    private const double StrikeStartNorth = 6000.0;
    private const double StrikeTargetNorth = 7150.0;
    private const double StrikeTargetEast = 906.0;
    private const double StrikeBombRangeFactor = 0.96;
    // Run in on the cluster centre (trucks at east ~898/906/914) so the 4 m stick pair
    // brackets all three inside the 15 m blast radius.
    private const double StrikeEast = StrikeTargetEast;
    private const double StrikeAltitudeAgl = 250.0;
    private const double StrikeSpeed = 90.0;
    private const int StrikeReportDelayTicks = 2200;
    private const int GunnerFirstPassTick = 2640;

    private sealed class Enemy
    {
        public required AircraftSimulator Sim { get; init; }
        public required DamageTarget Target { get; init; }
        public required AircraftVisual Visual { get; init; }
        public required DamageSmoke Smoke { get; init; }
        public GlobeFlight? Globe { get; init; }
        public PursuitPilot Pilot { get; init; } = new();
        public bool Down;
        public RenderPoseTrack Pose;
    }

    private AircraftSimulator _sim = null!;
    private AircraftDefinition _definition = null!;
    private AircraftDefinition _aiDefinition = null!;
    private LoadoutDefinition? _loadout;
    private string _loadoutName = "";
    private readonly StoreHudState _storeHud = new();
    private bool _prevReleaseKey;
    private bool _prevJettisonKey;
    private ITerrainSource _heightmap = null!;
    private IGroundSurface _ground = null!;
    private IObstacleField _obstacles = NoObstacles.Instance;
    private CountingObstacleField? _takeoffObstacles;
    private bool _structureCrashLogged;
    private TerrainWorld _terrain = null!;
    private OsmDetail _osm = null!;
    private ForestStreamer _forests = null!;
    private StructureStreamer _structures = null!;
    private StructureDamageFx? _structureDamageFx;
    private FlakAndSearchlightFx? _flakFx;
    private bool _flakFlag;
    private bool _searchlightsFlag;
    private AirfieldStreamer _airfields = null!;
    private Cloudscape? _clouds;
    private VolumetricCloudsCompositorEffect? _volumetricClouds;
    private PrecipitationController? _precipitation;
    private PrecipitationAudio? _precipAudio;
    private WeatherVisualController? _weatherVisual;
    private Node3D _worldRoot = null!;
    private readonly RenderOrigin _renderOrigin = new();
    private MountainPatchManager? _patchManager;
    private AircraftVisual _aircraft = null!;
    private DamageSmoke _playerSmoke = null!;
    private EngineAudio _audio = null!;
    private CombatVisual _combat = null!;
    private StoreVisual _storeVisual = null!;
    private CockpitPanel _cockpitPanel = null!;
    private HudCompassPanel _compassPanel = null!;
    private HudEnginePanel _enginePanel = null!;
    private HudTelemetryGraphPanel _telemetryGraphPanel = null!;
    private HudVisualCaptionsPanel _visualCaptionsPanel = null!;
    private KneeboardMapPanel? _kneeboardPanel;
    private bool _kneeboardOpen;
    private bool _prevKneeboardKey;
    private bool _prevKneeboardZoomInKey;
    private bool _prevKneeboardZoomOutKey;
    private int _kneeboardInitialZoom = -1;
    private readonly SortieDebriefModel _sortieDebriefModel = new();
    private SortieDebriefPanel? _sortieDebriefPanel;
    private SortieDebriefDemoMode _demoDebriefMode = SortieDebriefDemoMode.None;
    private long _debriefPrevWeaponImpactSeq;
    private int _debriefWeaponHits;
    private int _debriefInitialStores;
    private Label _crosshair = null!;
    private Label _message = null!;
    private Camera3D _camera = null!;
    private Label _hud = null!;
    private Label _keyLegend = null!;
    private int _prevPlayerHitTotal;
    private double _prevPlayerHealth = double.NaN;
    private double _captionDeltaAccum;

    // Cockpit eye point, adjustable with PageUp/PageDown (metres above the CoG).
    private float _seatHeight = 0.72f;
    private bool _prevSeatUp;
    private bool _prevSeatDown;
    private OmniLight3D? _cockpitLight;

    // 120 km is beyond the fog horizon and keeps the far/near ratio at ~2.4e6
    // with the 0.05 m cockpit near plane. A 6,000 km far plane (the old
    // heightmap half-extent times three) gave a 1.2e8 ratio, which degenerated
    // the light culler's float frustum planes (`create_frustum_points`) and
    // blanked the cockpit view.
    private const float MaxViewDistance = 120_000.0f;

    private sealed class Bomber
    {
        public required AircraftSimulator Sim { get; init; }
        public required DamageTarget Target { get; init; }
        public required AircraftVisual Visual { get; init; }
        public required DamageSmoke Smoke { get; init; }
        public required BomberPilot Pilot { get; init; }
        public GlobeFlight? Globe { get; init; }

        /// <summary>Defensive gunner (spec 0011 S2b); null when the type has no gunners.json.</summary>
        public GunnerSystem? Gunner;
        public Vec3 Waypoint;
        public bool Down;
        public RenderPoseTrack Pose;
    }

    private sealed class Wingman
    {
        public required AircraftSimulator Sim { get; init; }
        public required AircraftVisual Visual { get; init; }
        public required DamageSmoke Smoke { get; init; }
        public GlobeFlight? Globe { get; init; }
        public PursuitPilot Pilot { get; } = new();
        public int Side;
        public RenderPoseTrack Pose;
    }

    private sealed class CountingObstacleField : IObstacleField
    {
        private readonly IObstacleField _inner;

        public CountingObstacleField(IObstacleField inner)
        {
            _inner = inner;
        }

        public int Queries { get; private set; }
        public int Hits { get; private set; }

        public void Reset()
        {
            Queries = 0;
            Hits = 0;
        }

        public bool Intersects(Vec3 point)
        {
            Queries++;
            bool hit = _inner.Intersects(point);
            Hits += hit ? 1 : 0;
            return hit;
        }

        public bool SegmentHits(Vec3 from, Vec3 to, out double t)
        {
            Queries++;
            bool hit = _inner.SegmentHits(from, to, out t);
            Hits += hit ? 1 : 0;
            return hit;
        }
    }

    private readonly StringBuilder _hudText = new(512);
    private readonly List<Enemy> _enemies = new();
    private readonly List<Bomber> _bombers = new();
    private readonly List<Wingman> _wingmen = new();

    private DamageTarget _playerTarget = null!;
    private MissionState? _mission;
    private ScriptedMissionDefinition? _scriptedMission;
    private ScriptedMissionSession? _scriptedSession;
    private bool _scriptedResultRecorded;
    private readonly List<DamageTarget> _missionTargets = new();
    private bool _playerDown;
    private int _banditCount = 1;
    private int _wingmanCount;
    private AircraftDefinition? _bomberDefinition;
    private bool _bomberStart;
    private string? _formationId;
    private string _formationTypeId = "b26b";
    private int _formationSize = 18;
    private bool _formationTest;
    private Formation? _bomberFormation;
    private AircraftState[] _bomberStates = Array.Empty<AircraftState>();
    private bool[] _bomberDestroyed = Array.Empty<bool>();
    private Controls[] _bomberControls = Array.Empty<Controls>();
    private double[] _formationLevelErrors = Array.Empty<double>();
    private double[] _formationTurnErrors = Array.Empty<double>();
    private int _formationLevelErrorCount;
    private int _formationTurnErrorCount;
    private double _formationMinimumSeparation = double.MaxValue;
    private double _formationMinimumSeparationSeconds;
    private int _formationMinimumSeparationFirst = -1;
    private int _formationMinimumSeparationSecond = -1;
    private double _formationFrameMsTotal;
    private double _formationMinimumAgl = double.MaxValue;
    private double _formationMaximumAlphaDeg;
    private int _formationFrameCount;
    private int _formationInitialLeader = -1;
    private double _formationSuccessionSeconds = -1.0;
    private double _formationReformedSeconds = -1.0;
    private double _formationReformedMeanError = -1.0;
    private int _formationReformedStableSamples;
    private bool _formationSafe = true;
    private bool _formationTrace;
    private bool _formationTestFinished;
    private double _downTimer;

    // --perf-box (spec 0011 W2-09 follow-up): a fixed-camera measurement scene that
    // spawns a combat box of _perfSize bombers of _perfType plus _perfEscorts kinematic
    // escorts and logs draw calls / frame ms / sim ms once a second for _perfSeconds,
    // then quits. It reuses the formation bomber path but never runs the verdict, so
    // the standard --formation-test numbers are untouched. Draw calls need a real GPU
    // (run windowed via the GPU lock); the sim ms is the accumulated fixed-step cost.
    private bool _perfBox;
    private int _perfSize = 36;
    private int _perfEscorts = 16;
    private double _perfSeconds = 10.0;
    private string _perfType = "b24j";
    private readonly List<AircraftVisual> _perfEscortVisuals = new();
    private readonly List<Vector3> _perfEscortOffsets = new();
    private double _perfBoxTimer;
    private double _perfBoxFrameSumMs;
    private int _perfBoxFrameCount;
    private double _perfBoxSimSumMs;
    private int _perfBoxSimSteps;
    private double _perfBoxElapsed;
    private bool _perfBoxQuit;
    private bool _perfBoxSurfacesLogged;
    private long _perfBoxSimStart;

    // --warmup-test (this branch): a scripted measurement scene (no enemies) that spawns
    // each of the five probe types ~20 s into a straight flight and logs the
    // first-appearance frame time (build ms + the frame ms that paid the build), then
    // quits. --no-warmup disables the load-time warm-up so the same scene measures the
    // pre-warm (cold) first-appearance cost. The warm-up itself (WarmAircraftVisuals)
    // pre-builds the sortie's types at load so the first real instance is a cache hit.
    private bool _warmupTest;
    private bool _noWarmup;
    private double _warmupTimer;
    private int _warmupSpawnIndex;
    private readonly List<AircraftVisual> _warmupProbes = new();
    private static readonly string[] WarmupProbeTypes =
        { "b24j", "b17g", "lancaster-b1", "spitfire-mk9", "p51d-25" };
    private const double WarmupSpawnStartSeconds = 20.0;
    private const double WarmupSpawnIntervalSeconds = 1.5;

    private bool _quitAfterInit;
    private double _quitAfterSeconds;
    private double _quitAfterElapsed;
    private bool _benchmarkMode;
    private bool _diagNoSsao;
    private bool _diagNoVolFog;
    private bool _diagNoMsaa;
    // Spec 0037 experiment: --aa-mode / --aa-scale / --aa-keep-ssao override the preset's
    // anti-aliasing so identical camera paths can be captured per AA technique.
    private string? _diagAaMode;
    private float _diagAaScale = 1.0f;
    private bool _diagAaKeepSsao;
    private bool _diagAaLogged;
    // Spec 0037 experiment: --frame-dump <dir> writes consecutive lossless frames after a
    // warm-up, for use with Godot's --fixed-fps so every AA variant sees the same camera path.
    private string? _frameDumpDir;
    private int _frameDumpStart = 600;
    private int _frameDumpCount = 120;
    private int _frameDumpIndex;
    private int _frameDumpFirstTick;
    private long _frameDumpOriginEpoch;
    private bool _diagShadowMedium;
    private GCLatencyMode? _savedGcLatencyMode;
    private bool _gcLatencySet;
    private bool _lastUhdHighActive;
    private bool _viewportSizeHooked;
    private double _benchmarkSeconds = 4.0;
    private double _benchmarkWarmupSeconds = 1.5;
    private double _benchmarkWarmupElapsed;
    private double _benchmarkMeasureElapsed;
    private long _benchmarkLastTimestamp;
    private readonly BenchmarkWindow _benchmarkWindow = new(BenchmarkWindow.DefaultCapacity);
    private string _startLocationId = "airfield";
    private string _theatreRequest = "";
    private bool _telemetryEnabled;
    private WeatherLibrary _weatherLibrary = null!;
    private WeatherPreset _weatherPreset = null!;
    private ForestSeason _season = ForestSeason.Summer;
    private TimeSpan _telemetryGcPause;
    private long _telemetryAllocatedBytes;
    private int _telemetryGen0;
    private int _telemetryGen1;
    private int _telemetryGen2;
    private double _telemetryTimer;
    private double _throttle = 0.75;
    private double _brake;
    private double _brakeLeft;
    private double _brakeRight;
    private double _radiator = 0.5;
    private double _mixture = 0.85;
    private double _flapTarget;
    private double _gearTarget = 1.0;
    private double _trimElevator;
    private double _trimAileron;
    private double _trimRudder;
    private bool _fire;
    private bool _release;
    private bool _jettison;
    private bool _prevFlapKey;
    private bool _prevGearKey;
    private bool _prevFeatherKey;
    private bool _prevSuperchargerKey;
    private bool _airStart;
    private MissionKind _missionKind;
    private SingleMissionScenarioSpec _scenario = SingleMissionScenarioModel.Default;
    private bool _hasScenarioOverride;
    private bool _strikeStart;
    private bool _huntStart;
    private bool _autoFire;
    private bool _duel;
    private bool _missionTest;
    private bool _strikeTest;
    private int _strikeTestTick;
    private double _strikeReleaseEast = -1.0;
    private double _strikeTrackIntegral;
    private double _strikeAileronTrim;
    private bool _strikeReleased;
    private int _strikeHits;
    private bool _strikeReported;
    private readonly List<Vec3> _strikeDetonations = new();
    // Strike-test scripted level pass (spec 0011 S5b rework goal 1): the P-47 flies the
    // real simulator (scripted controls through the normal _sim.Step path) from a start
    // well south of the target, holds the release altitude and a north heading, and
    // releases the 2x500lb pair with Controls.Release. The state is a pure function of
    // the fixed-step tick, so two runs are identical.
    private double _strikeHoldAltitude;
    private int _strikeReleaseTick = -1;
    private string _strikeStoresBefore = "";
    private string _strikeStoresAfter = "";
    private bool _strikeAfterCaptured;
    // Procedural supply-truck visuals at the strike targets (spec 0011 S5b rework goal 2):
    // a 1944 6.0 x 2.3 x 2.7 m truck (Opel Blitz class) so the ground cluster reads at the
    // detonation/aftermath camera range. Static world objects, repositioned with the origin.
    private readonly List<StrikeTruck> _strikeTrucks = new();
    // Strike-test screenshot sequence (spec 0011 S5b rework goal 2): four framed captures
    // (release / falling / detonation / aftermath) at scripted ticks with scripted cameras.
    private string? _strikeShotsDir;
    private bool _strikeSmokeShots;
    private readonly List<StrikeShot> _strikeShots = new();
    private int _strikeDetonationTick = -1;
    private int _strikeReportTick = -1;
    private Vector3? _camPosOverride;
    private Vector3? _camTargetOverride;
    private float? _camFovOverride;

    // Defensive gunners (spec 0011 S2b): the AI bombers' and the player's own gunner
    // systems are stepped every fixed step (server-owned in multiplayer); the visuals
    // (tracer streaks in CombatVisual, muzzle flashes in GunnerVisual) only read them.
    // An aircraft with no gunners.json has no gunner, so the pre-S2b behaviour is
    // byte-identical. --gunner-skill sets the default skill (novice|average|veteran).
    private GunnerVisual _gunnerVisual = null!;
    private GunnerSystem? _playerGunner;
    private GunnerSkill _gunnerSkill = GunnerSkill.Average;
    private int _gunnerTotalHits;
    private double _gunnerPlayerHealthStart;
    private int[] _gunnerMountHits = System.Array.Empty<int>();
    private bool _gunnerTest;
    private bool _gunnerGlobeGate;
    private bool _gunnerParityTrace;
    private bool _gunnerFineTrace;
    private bool _gunnerGlobeFlatPhysics;
    private double _gunnerStartPerturbEast;
    private GlobeFlightDiagnostics _globeCombatDiagnostics;
    private string? _gunnerShotsDir;
    private readonly List<GunnerShot> _gunnerShots = new();
    private bool _gunnerReported;
    private int _gunnerReportTick = -1;
    private int _gunnerFirstHitTick = -1;
    private bool _gunnerBoxShotScheduled;
    private bool _gunnerTailShotScheduled;
    private MeshInstance3D _playerHitFlash = null!;
    private double _playerHitFlashTimer;

    // Rework goal 1: --gunner-no-visuals isolates the gunner visuals' frame cost (the
    // same scripted scene with the tracers/flashes bound or not), and the [perf] line
    // logs the steady-state frame time, tracer/flash counts and draw calls once a second.
    private bool _gunnerNoVisuals;
    private bool _noContrails;
    private FleetContrailFx? _fleetContrails;
    private double _perfTimer;
    private double _perfFrameSumMs;
    private int _perfFrameCount;

    // Render-stall: per-second pipeline-compilation monitor sampling (see PerfTrace).
    // The five Performance.Monitor.PipelineCompilations* counters are read every frame
    // and summarised once a second next to the frame time, so a 33 ms frame can be
    // tied to a first-use pipeline compile. Zero cost when --perf-trace is off.
    private double _pipeTimer;
    private int _pipeFrameCount;
    private double _pipeFrameSumMs;
    private double _pipePrevRaw;

    // Render-stall: --perf-respawn <seconds> triggers one extra ResetFlight() (a second
    // spawn at the same point) after the given seconds, so the same spawn can be run
    // twice in one process: the second spawn is clean if the 33 ms frames are first-use
    // pipeline compilation (the pipelines stay compiled). 0 disables it.
    private double _perfRespawnAt;
    private bool _perfRespawnDone;
    private double _perfRespawnTimer;

    private enum GunnerShotKind { TailFire, BoxFire, Hit }

    /// <summary>
    /// Stream-stall diagnostic: runs last each frame (process_priority 1000) and logs
    /// the true main-thread time (Main + every streamer _Process) next to the frame
    /// delta, so a 33 ms frame with a small main-thread time is provably render-bound.
    /// Only active with --perf-trace.
    /// </summary>
    private sealed partial class FrameTimer : Node
    {
        public override void _Process(double delta)
        {
            if (!PerfTrace.Enabled)
                return;
            double frameMs = delta * 1000.0;
            if (frameMs < 16.7)
                return;
            // Render-stall: on a slow frame, log the render-side monitors so the stall
            // can be tied to a change (texture/VRAM upload, draw-call or primitive spike)
            // rather than guessed. The main-thread time alone does not explain a 33 ms
            // frame; these show what the GPU/renderer was doing.
            double videoMemMb = Performance.GetMonitor(
                Performance.Monitor.RenderVideoMemUsed) / (1024.0 * 1024.0);
            double textureMemMb = Performance.GetMonitor(
                Performance.Monitor.RenderTextureMemUsed) / (1024.0 * 1024.0);
            int drawCalls = (int)Performance.GetMonitor(
                Performance.Monitor.RenderTotalDrawCallsInFrame);
            int primitives = (int)Performance.GetMonitor(
                Performance.Monitor.RenderTotalPrimitivesInFrame);
            double processMs = Performance.GetMonitor(
                Performance.Monitor.TimeProcess) * 1000.0;
            GD.Print($"[frame] t={PerfTrace.TotalSeconds:F1}s main={PerfTrace.FrameElapsedMs:F2} ms frame={frameMs:F2} ms"
                + $" processMs={processMs:F2} vram={videoMemMb:F0} tex={textureMemMb:F0} draws={drawCalls} prims={primitives}");
        }
    }

    private sealed class GunnerShot
    {
        public required GunnerShotKind Kind;
        public required string File;
        public int Tick;
        public bool Captured;
    }

    private enum StrikeShotKind { Release, Falling, Detonation, Aftermath, Closeup, Fading }

    private sealed class StrikeShot
    {
        public required StrikeShotKind Kind;
        public required string File;
        public int Tick;
        public bool Captured;
    }

    /// <summary>
    /// A supply truck at a strike target. The body/canvas materials and the smoke emitter
    /// let the wreck read (darkened, tilted, burning) once the sim target is destroyed.
    /// </summary>
    private sealed class StrikeTruck
    {
        public required Node3D Node;
        public required Vec3 Position;
        public required DamageTarget Target;
        public required StandardMaterial3D Body;
        public required StandardMaterial3D Canvas;
        public DamageSmoke? Smoke;
        public MeshInstance3D? Fire;
        public bool Wrecked;
        public float Yaw;
    }
    private bool _damageTest;
    // --ai-senses (spec 0036 step 2): bandits act only on what their pilots perceive.
    private bool _aiSenses;
    private bool _takeoffTest;
    private bool _takeoffTrace;
    private int _takeoffTraceEvery = 1;
    private TakeoffPilot? _takeoffPilot;
    private (int Tick, double DistanceM, double SpeedMs)? _takeoffLiftOffCandidate;
    private bool _takeoffLiftOffReported;
    private bool _traversalTest;
    private double _traversalKm = 40.0;
    private double _traversalSpeed = 220.0;
    private double _traversalAgl = 250.0;
    private long _traversalLastTimestamp;
    private int _traversalWarmupFrames;
    private double _traversalDistanceMeters;
    private double _traversalRecordedDistance;
    private bool _traversalReported;
    private readonly StreamingBudgetModel _traversalModel = new();
    private string? _structuresTestPath;
    private bool _structuresTest;
    // --autopilot: scripted captures fly wings-level at the spawn heading and altitude
    // (SteadyCruiseAutopilot). Off by default; never used by the gated tests.
    private bool _autopilot;
    private double _autopilotAltitude;
    private double _autopilotTrueHeading;
    private readonly IronSkies.FlightModel.Combat.SteadyCruiseAutopilot _levelPilot = new();
    private bool _forestsTest;
    private double _structuresAgl = 150.0;
    private double _structuresSpeed = 120.0;
    private int _structuresPathIndex;
    private double _structuresPathDistance;
    private double _structuresAltitude;
    private bool _structuresFinished;
    private double _structuresDrainSeconds;
    private readonly List<StructuresFlightPath> _structuresPaths = new();
    private bool _spawnSet;
    private double _spawnEast;
    private double _spawnNorth;
    private GlobeGeodesy.Geodetic? _geodeticSpawn;
    private double _spawnAltitude = -1.0;
    private double _spawnHeadingRad;
    private bool _spawnHeadingSet;
    private bool _legacyFar;
    private bool _globe;
    private GlobeFlight? _globeFlight;
    private GlobeNavigation? _globeNavigation;
    private GlobeGeodesy.Geodetic _globeHome;
    private readonly AircraftState _globePlayerNavigationState = new();
    private bool _milanRoute;
    private GlobeNavigationMap? _navigationMap;
    private bool _navigationMapOpen, _prevNavigationMapKey;
    private List<double>? _globeProfileFrames;
    private long _globeProfileTimestamp;
    // Spec 0038 diagnostic: per-frame pacing trace (--pacing-trace); null when off.
    private PacingTrace? _pacing;
    private Godot.Environment _environment = null!;
    private DirectionalLight3D? _sun;
    private DirectionalLight3D? _moon;
    private SkyAtmosphereState _atmosphere = SkyAtmosphereModel.Evaluate(SkyAtmosphereModel.DefaultMiddayElevationDeg);
    private float _sunElevationDeg = SkyAtmosphereModel.DefaultMiddayElevationDeg;
    private double? _timeOfDayUtcHours;
    private int _monthDay = CelestialEphemeris.DefaultSolsticeDayOfYear;
    private double _ephemerisLatitudeDeg = CelestialEphemeris.DefaultNormandyLatitudeDeg;
    private double _ephemerisLongitudeDeg = CelestialEphemeris.DefaultNormandyLongitudeDeg;
    private ulong _weatherSessionSeed = WeatherSeed.DefaultSessionSeed;
    private SessionPersistenceHost? _sessionPersistence;
    private string? _backupSessionDest;
    private WorldDestructionState? _sessionDestructionState;
    private StructureDamageResolver? _sessionDamageResolver;
    private const double DestructionTestStartEast = 385.0;
    private const double DestructionTestStartNorth = -4900.0;
    private const double DestructionTestAgl = 150.0;
    private const double DestructionTestSpeed = 120.0;
    private bool _destructionTest;
    private bool _destructionTestGunChecked;
    private readonly List<(Vec3 Pos, double Radius, double ExplosiveKg, uint Tick)> _destructionTestDetonations = new();
    private bool _destructionTestReleased;
    private bool _destructionTestDetonated;
    private bool _destructionTestDone;
    private int _destructionTestPostDetTicks;
    private double _destructionTestHoldAltitude;
    private double _destructionTestTrackIntegral;
    private double _destructionTestAileronTrim;
    private bool _headlessFastForward;
    private ulong _destructionEmptyHash;
    private MapEditorController? _mapEditor;
    private bool _mapEditorMode;
    private bool _mapEditorSmoke;
    private bool _mapEditorShowcase;
    private string? _editorDeltasPath;
    private double _editorScreenshotDelay = 1.5;
    private double _editorScreenshotElapsed;
    private Color _skyTop = new(0.15f, 0.32f, 0.62f);
    private Color _skyHorizon = new(0.68f, 0.76f, 0.84f);
    private ViewRangeController _viewRange = null!;
    private int _missionTestTick;
    private int _lastFocusUpdateTick = -1;
    private readonly FixedStepClock _stepClock = new();
    private PilotGVisionOverlay? _pilotGVisionOverlay;
    private InGameMenu _inGameMenu = null!;

    private enum MissionKind
    {
        None,
        Strike,
        Hunt,
        Bomber,
    }

    private enum CameraMode
    {
        Chase,
        Cockpit,
        Top,
        Flyby,
        Track,
    }

    private CameraMode _cameraMode = CameraMode.Chase;
    private CameraMode _lastCameraMode = CameraMode.Chase;
    private readonly CockpitViewStabilizer _cockpitViewStabilizer = new();
    private bool _prevCameraKey;
    private bool _prevCamF1Key;
    private bool _prevCamF2Key;
    private bool _prevCamF3Key;
    private bool _prevCamF4Key;
    private bool _prevCamF5Key;
    private FlybyState _flybyState;
    private TrackState _trackState;
    private CinemaTargetKind _lastTrackTargetKind;
    private CameraCinemaPose _lastFlybyPose;
    private bool _hasLastFlybyPose;
    private Label? _cinemaCameraBadge;
    private string _lastCinemaBadgeText = "";
    private readonly CockpitLookModel _cockpitLook = new();
    private readonly ArmoredWindscreenView _armoredWindscreenView = new();
    private bool _lockCockpitLook;
    private readonly OpenTrackUdpReceiver _headTrackingReceiver = new();
    private readonly HeadTrackingModel _headTrackingModel = new();
    private bool _prevHeadTrackToggleKey;
    private Label? _headTrackStatusLabel;
    private double _headTrackStatusRemaining;
    private readonly CockpitFovModel _cockpitFovModel = new();
    private bool _prevFovWideKey;
    private bool _prevFovNormalKey;
    private bool _prevFovZoomKey;
    private float _chaseYaw;
    private float _chasePitch = 15.0f;
    private float _chaseDistance = 26.0f;
    private bool _chaseSwayEnabled;
    private float _chaseSwayYawAmpDeg;
    private float _chaseSwayPitchAmpDeg;
    private float _chaseSwayPeriodSec = 12.0f;
    private float _chaseOrbitRateDegPerSec;
    private (double RightM, double FwdM, double UpOffsetM, float FovDeg)? _camFixedOffset;
    private bool _camFixedTrackBombs;
    private bool _camFixedAnchorInitialized;
    private Vec3 _camFixedAnchorPos;
    private FixedVantageState _camFixedState;
    private Vec3 _camFixedImpactSum;
    private int _camFixedImpactCount;
    private int[] _scriptedReleaseTicks = Array.Empty<int>();
    private bool _flybyManualPositioned;
    private float _flybyYawRad;
    private float _flybyPitchDeg;
    private float _flybyDistance = 28.0f;
    private float _flybyFovOffsetDeg;
    private bool _prevHudKey;
    private bool _hudVisible = true;
    private bool _debugHudTextVisible;
    private bool _prevDebugHudTextKey;
    private bool _prevEnginePanelKey;
    private bool _enginePanelVisible = true;
    private bool _prevTelemetryGraphsKey;
    private bool _telemetryGraphsVisible;
    private TimeSpan _graphPrevGcPause;
    private double _graphMaxFrameMs;
    private double _graphLastFrameMs;
    private Controls _lastPlayerControls = Controls.Neutral;
    private bool _forceCockpitOverlay;
    private bool _useHeroCockpit = true;
    // Spitfire pilot-eye life (engine-RPM vibration + G-induced head offset):
    // opt-out via --no-cockpit-life, and automatically off in fixed-camera capture/gate runs.
    private bool _cockpitLifeOptOut;
    private SpitfireCockpitMotionModel.PilotLifeState _cockpitLifeState;
    private readonly CockpitCameraImpulseModel _cockpitImpulseModel = new();
    private bool _cockpitImpulseSuppressed;
    private CockpitCameraImpulseDemoMode _demoCockpitImpulseMode = CockpitCameraImpulseDemoMode.None;
    private double _demoCockpitImpulseElapsed;
    private bool _demoCockpitImpulseTouchdownFired;
    private readonly int[] _cockpitImpulseLastSlotFired = new int[16];
    private bool _cockpitImpulseWeaponInit;
    private AirfieldProfileLibrary? _impulseAirfieldProfileLibrary;
    private string? _impulseAirfieldProfileOverride;
    private string? _impulseAirfieldSurfaceOverride;
    private int _cachedImpulseAirfieldIndex = int.MinValue;
    private GroundSurfaceKind _cachedImpulseGroundSurface = GroundSurfaceKind.UnpavedPsp;
    // Optional opt-in demo/capture flags (defaults-off; never affect normal flight or gates).
    private Controls? _demoControls;
    private bool _seedGearFlaps;
    private bool _wingmenTrail;
    private SpitfireExteriorMotionModel.CanopyOverrideMode _canopyOverrideMode =
        SpitfireExteriorMotionModel.CanopyOverrideMode.Auto;
    private float _canopyOverrideFraction;
    private double _humidityOverride = -1.0;
    private (double StructuralLoss, double Engine, double Fuel, double Fire)? _demoDamage;
    private double? _demoGLoadOverride;
    private string? _demoStrafeImpactsMode;
    private readonly DemoStrafeImpactSpec[] _demoStrafeScratch = new DemoStrafeImpactSpec[16];
    private WaterMask? _waterMask;
    private string? _recordAudioPath;
    private double _recordAudioSeconds = 7.0;
    private string? _demoAudioSequence;
    private double _demoAudioElapsed;
    private bool _demoAudioStarted;
    private bool _demoAudioShutdownFired;
    private int _demoAudioHitsTriggered;
    private Vec3? _audioFlybyCamEnu;
    private Vec3 _audioFlybyLookEnu;
    private bool _hasPrevListenerPos;
    private Vec3 _prevListenerPosEnu;
    private readonly RemoteAircraftAudioState[] _remoteAudioScratch =
        new RemoteAircraftAudioState[SpitfireSoundscapeSynth.MaxRemoteVoices];
    private readonly double[] _remoteAudioDistSq =
        new double[SpitfireSoundscapeSynth.MaxRemoteVoices];
    private readonly AircraftState _wingmanTrailTarget = new();
    private double _hudTimer;
    private int _tick;

    private string? _screenshotPath;
    private Vec3? _screenshotTarget;
    private (double East, double North, double Up, float Fov)? _screenshotOffsetCam;
    private Vec3? _screenshotOffsetTarget;
    private double _resolvedStartEast;
    private double _resolvedStartNorth;
    private double _resolvedStartHeadingRad;
    // --screenshot-look heading_deg,distance_m: fixed camera at the spawn point aimed at the
    // ground that far ahead (tools/check_lod_continuity.py frames the LOD handover band).
    private (double Heading, double Distance)? _screenshotLook;
    private bool _screenshotStarted;
    private int _screenshotTicks = 480;

    private string? _recordPath;
    private string? _replayPath;
    private ReplayData? _replayData;
    private readonly List<Controls> _recordFrames = new();
    private readonly List<EngineControlFrame[]> _recordEngineFrames = new();
    private readonly List<GlobeReplayInput> _recordGlobeInputs = new();
    private GlobeReplayFrame? _recordGlobe;
    private int _globeReplayCheckTicks;
    private bool _verifyGlobeReplay;
    private ulong _globeReplayRolling;
    private string _replayTerrainIdentity = "";
    private AircraftState? _recordInitial;
    private double _recordInitialHealth;
    private bool _replaying;
    private int _replayIndex;

    public override void _Ready()
    {
        // Fewer full blocking collections while flying; the hot path allocates nothing.
        GCSettings.LatencyMode = GCLatencyMode.SustainedLowLatency;
        GameSettings.Load();
        GameSettings.ApplyCommandLineOverrides(OS.GetCmdlineUserArgs());
        LocalizationService.ApplyFromSettings();
        GameSettings.ApplyAudio();
        // Evidence captures run windowed even when the user normally plays fullscreen;
        // --resolution then decides the render size instead of the monitor. The flag
        // is read before ApplyDisplay and never saved back to settings.cfg.
        if (HasUserFlag("--no-fullscreen"))
        {
            GameSettings.Fullscreen = false;
        }

        GameSettings.ApplyDisplay();
        if (HasUserFlag("--fixed-window"))
            GetWindow().Unresizable = true;
        if (HasUserFlag("--precision-test"))
        {
            GD.Print(RenderOrigin.PrecisionReport());
            _quitAfterInit = true;
            GetTree().Quit();
            return;
        }

        if (HasUserFlag("--globe-check"))
        {
            _quitAfterInit = true;
            bool pass = false;
            try
            {
                pass = GlobeCheck.Run();
            }
            finally
            {
                GetTree().Quit(pass ? 0 : 1);
            }
            return;
        }

        if (HasUserFlag("--globe-phase2-check") || HasUserFlag("--globe-replay-hash")
            || HasUserFlag("--globe-takeoff-golden") || HasUserFlag("--globe-takeoff-gap"))
        {
            _quitAfterInit = true;
            bool pass = false;
            try
            {
                pass = HasUserFlag("--globe-phase2-check") ? GlobePhase2.Check()
                    : HasUserFlag("--globe-replay-hash") ? GlobePhase2.Replay()
                    : HasUserFlag("--globe-takeoff-golden")
                        ? GlobePhase2.Golden(ReadUserOption("--aircraft") ?? "spitfire-mk9")
                        : GlobePhase2.TakeoffGap();
            }
            finally
            {
                GetTree().Quit(pass ? 0 : 1);
            }
            return;
        }

        bool formationReplay = HasUserFlag("--globe-formation-replay-hash");
        bool strikeRoute = HasUserFlag("--globe-strike-route-test");
        if (formationReplay || strikeRoute || HasUserFlag("--globe-formation-route-test"))
        {
            _quitAfterInit = true;
            bool pass = false;
            try
            {
                pass = GlobeFormationCheck.Run(formationReplay, strikeRoute);
            }
            finally
            {
                GetTree().Quit(pass ? 0 : 1);
            }
            return;
        }

        if (HasUserFlag("--dive-strike-test"))
        {
            _quitAfterInit = true;
            bool pass = false;
            try
            {
                pass = GlobeCombatCheck.Dive(HasUserFlag("--globe"));
            }
            finally
            {
                GetTree().Quit(pass ? 0 : 1);
            }
            return;
        }

        _screenshotPath = ReadUserOption("--screenshot");
        if (_screenshotPath is not null && ReadUserOption("--screenshot-target") is { } framing)
        {
            string[] coordinates = framing.Split(',');
            if (coordinates.Length != 3
                || !double.TryParse(coordinates[0], System.Globalization.CultureInfo.InvariantCulture, out double e)
                || !double.TryParse(coordinates[1], System.Globalization.CultureInfo.InvariantCulture, out double n)
                || !double.TryParse(coordinates[2], System.Globalization.CultureInfo.InvariantCulture, out double h)
                || !double.IsFinite(e) || !double.IsFinite(n) || !double.IsFinite(h))
            {
                GD.PushError("--screenshot-target requires east,north,altitude (metres MSL)");
                _quitAfterInit = true;
                GetTree().Quit(2);
                return;
            }
            _screenshotTarget = new Vec3(e, n, h);
        }
        if (_screenshotPath is not null && ReadUserOption("--screenshot-look") is { } look)
        {
            string[] parts = look.Split(',');
            if (parts.Length == 2
                && double.TryParse(parts[0], System.Globalization.CultureInfo.InvariantCulture, out double lookHeading)
                && double.TryParse(parts[1], System.Globalization.CultureInfo.InvariantCulture, out double lookDistance)
                && double.IsFinite(lookHeading) && lookDistance > 0.0)
                _screenshotLook = (lookHeading, lookDistance);
            else
                GD.PushError("--screenshot-look requires heading_deg,distance_m");
        }
        if (_screenshotPath is not null && ReadUserOption("--screenshot-offset-cam") is { } offCam)
        {
            string[] parts = offCam.Split(',');
            if ((parts.Length == 3 || parts.Length == 4)
                && double.TryParse(parts[0], NumberStyles.Float, CultureInfo.InvariantCulture, out double ce)
                && double.TryParse(parts[1], NumberStyles.Float, CultureInfo.InvariantCulture, out double cn)
                && double.TryParse(parts[2], NumberStyles.Float, CultureInfo.InvariantCulture, out double cu)
                && double.IsFinite(ce) && double.IsFinite(cn) && double.IsFinite(cu))
            {
                float fov = 56.0f;
                if (parts.Length == 4 && float.TryParse(parts[3], NumberStyles.Float, CultureInfo.InvariantCulture, out float parsedFov) && float.IsFinite(parsedFov))
                    fov = Mathf.Clamp(parsedFov, 25.0f, 95.0f);
                _screenshotOffsetCam = (ce, cn, cu, fov);
            }
        }
        if (_screenshotPath is not null && ReadUserOption("--screenshot-offset-target") is { } offTgt)
        {
            string[] parts = offTgt.Split(',');
            if (parts.Length == 3
                && double.TryParse(parts[0], NumberStyles.Float, CultureInfo.InvariantCulture, out double te)
                && double.TryParse(parts[1], NumberStyles.Float, CultureInfo.InvariantCulture, out double tn)
                && double.TryParse(parts[2], NumberStyles.Float, CultureInfo.InvariantCulture, out double tu)
                && double.IsFinite(te) && double.IsFinite(tn) && double.IsFinite(tu))
            {
                _screenshotOffsetTarget = new Vec3(te, tn, tu);
            }
        }
        _recordPath = ReadUserOption("--record");
        _replayPath = ReadUserOption("--replay");
        _verifyGlobeReplay = HasUserFlag("--globe-replay-verify");
        int.TryParse(ReadUserOption("--globe-replay-check-ticks"), out _globeReplayCheckTicks);
        if (_replayPath is not null)
        {
            try
            {
                byte[] bytes = FileAccess.GetFileAsBytes(_replayPath);
                if (ReplayCodec.TryDecode(bytes, out ReplayData? replay))
                {
                    _replayData = replay;
                    _replaying = true;
                    _recordPath = null;
                }
                else
                {
                    GD.PushError($"Could not decode replay {_replayPath}");
                }
            }
            catch (Exception error)
            {
                GD.PushError($"Could not read replay {_replayPath}: {error.Message}");
            }
        }

        _airStart = HasUserFlag("--air-start");
        _telemetryEnabled = HasUserFlag("--telemetry");
        _telemetryGraphsVisible = HasUserFlag("--telemetry-graphs");
        _kneeboardOpen = HasUserFlag("--kneeboard");
        if (int.TryParse(
            ReadUserOption("--kneeboard-zoom"),
            NumberStyles.Integer,
            CultureInfo.InvariantCulture,
            out int kneeboardZoom))
        {
            _kneeboardInitialZoom = Math.Clamp(kneeboardZoom, 0, KneeboardMapModel.ZoomScaleCount - 1);
        }
        _missionTest = HasUserFlag("--mission-test") || HasUserFlag("--hunt-test");
        _strikeShotsDir = ReadUserOption("--strike-shots");
        _strikeSmokeShots = HasUserFlag("--strike-smoke-shots");
        if (_strikeShotsDir is not null)
        {
            string shotsDir = ProjectSettings.GlobalizePath(_strikeShotsDir);
            System.IO.Directory.CreateDirectory(shotsDir);
        }

        _strikeTest = HasUserFlag("--strike-test") || _strikeShotsDir is not null;
        _destructionTest = HasUserFlag("--destruction-test");
        _damageTest = HasUserFlag("--damage-test");
        _aiSenses = HasUserFlag("--ai-senses");
        _takeoffTest = HasUserFlag("--takeoff-test");

        // Defensive gunners (spec 0011 S2b): --gunner-skill sets the default skill for
        // every gunner; --gunner-test flies a scripted fighter attack on a B-17G box so
        // the mounts fire, hit and damage the player (deterministic, two runs identical);
        // --gunner-shots <dir> captures the three framed screenshots.
        string? gunnerSkill = ReadUserOption("--gunner-skill");
        if (gunnerSkill is not null)
        {
            _gunnerSkill = gunnerSkill.ToLowerInvariant() switch
            {
                "novice" => GunnerSkill.Novice,
                "veteran" => GunnerSkill.Veteran,
                _ => GunnerSkill.Average,
            };
        }

        _gunnerShotsDir = ReadUserOption("--gunner-shots");
        if (_gunnerShotsDir is not null)
        {
            string shotsDir = ProjectSettings.GlobalizePath(_gunnerShotsDir);
            System.IO.Directory.CreateDirectory(shotsDir);
        }

        // Rework goal 1: --gunner-no-visuals runs the same scripted scene without binding
        // the gunner tracers/flashes, so the frame cost of the visuals is measurable.
        _gunnerNoVisuals = HasUserFlag("--gunner-no-visuals");

        // Stream-stall: --perf-trace logs the per-subsystem main-thread breakdown of any
        // frame longer than 16.7 ms (zero cost when off). See PerfTrace.
        PerfTrace.Enabled = HasUserFlag("--perf-trace");

        // Render-stall: --perf-respawn <seconds> runs the same spawn a second time in the
        // same process (one extra ResetFlight after the delay), so a first-use pipeline
        // compile (which stays compiled) can be told apart from a per-spawn cost.
        if (double.TryParse(ReadUserOption("--perf-respawn"), out double perfRespawn))
        {
            _perfRespawnAt = perfRespawn;
        }

        _gunnerGlobeGate = HasUserFlag("--gunner-globe-gate");
        _gunnerTest = HasUserFlag("--gunner-test")
            || _gunnerGlobeGate
            || _gunnerShotsDir is not null;
        _gunnerParityTrace = _gunnerTest && HasUserFlag("--gunner-parity-trace");
        _gunnerFineTrace = _gunnerTest && HasUserFlag("--gunner-fine-trace");
        _gunnerGlobeFlatPhysics = _gunnerTest
            && HasUserFlag("--globe-gunner-flat-physics");
        if (double.TryParse(ReadUserOption("--gunner-start-perturb-east"),
                NumberStyles.Float, CultureInfo.InvariantCulture, out double perturb))
        {
            _gunnerStartPerturbEast = perturb;
        }
        _globeCombatDiagnostics = _gunnerGlobeFlatPhysics
            ? new GlobeFlightDiagnostics(
                FlatGravity: true,
                NoCoriolis: true,
                FlatAtmosphere: true,
                FlatContact: true)
            : default;

        _formationTest = HasUserFlag("--formation-test");
        _formationTrace = _formationTest && HasUserFlag("--formation-trace");
        _formationId = ReadUserOption("--formation");
        if (_formationTest && _formationId is null)
        {
            _formationId = "combat-box";
        }

        // --perf-box measurement scene (spec 0011 W2-09 follow-up): parse the box size,
        // escort count, duration and bomber type up front so the mission setup below can
        // use them. The draw-call measurement needs a real GPU (windowed run).
        _perfBox = HasUserFlag("--perf-box");
        // --no-merge disables the AircraftVisual static-surface merge (spec 0011 W2-09
        // follow-up) so the pre-merge draw-call baseline can be measured on this branch.
        AircraftVisual.MergeEnabled = !HasUserFlag("--no-merge");

        // --warmup-test / --no-warmup: the first-appearance measurement scene and the
        // switch that disables the load-time warm-up (the pre-warm baseline).
        _warmupTest = HasUserFlag("--warmup-test");
        _noWarmup = HasUserFlag("--no-warmup");
        if (_perfBox)
        {
            if (int.TryParse(ReadUserOption("--perf-size"), out int perfSize))
            {
                _perfSize = System.Math.Clamp(perfSize, 1, 54);
            }

            if (int.TryParse(ReadUserOption("--perf-escorts"), out int perfEscorts))
            {
                _perfEscorts = System.Math.Clamp(perfEscorts, 0, 32);
            }

            if (double.TryParse(ReadUserOption("--perf-seconds"), out double perfSeconds))
            {
                _perfSeconds = System.Math.Clamp(perfSeconds, 1.0, 120.0);
            }

            string? perfType = ReadUserOption("--perf-type");
            if (!string.IsNullOrWhiteSpace(perfType))
            {
                _perfType = perfType;
            }
        }

        if (_formationId is not null)
        {
            if (int.TryParse(ReadUserOption("--formation-size"), out int formationSize))
            {
                _formationSize = System.Math.Clamp(formationSize, 1, 54);
            }

            string? formationType = ReadUserOption("--formation-type");
            if (!string.IsNullOrWhiteSpace(formationType))
            {
                _formationTypeId = formationType;
            }
        }

        _takeoffTrace = _takeoffTest && HasUserFlag("--takeoff-trace");
        if (_takeoffTrace
            && int.TryParse(ReadUserOption("--takeoff-trace-every"),
                out int takeoffTraceEvery)
            && takeoffTraceEvery > 0)
        {
            _takeoffTraceEvery = takeoffTraceEvery;
        }
        if (double.TryParse(ReadUserOption("--spawn-east"), out double spawnEast)
            && double.TryParse(ReadUserOption("--spawn-north"), out double spawnNorth))
        {
            _spawnSet = true;
            _spawnEast = spawnEast;
            _spawnNorth = spawnNorth;
        }
        if (HasUserFlag("--spawn-lat") || HasUserFlag("--spawn-lon"))
        {
            if (HasUserFlag("--spawn-east") || HasUserFlag("--spawn-north")
                || !LauncherCommandLine.TryGeodeticCoordinates(
                    ReadUserOption("--spawn-lat"), ReadUserOption("--spawn-lon"),
                    out double latitude, out double longitude))
            {
                GD.PushError("Use paired decimal WGS84 --spawn-lat/--spawn-lon, without --spawn-east/--spawn-north.");
                _quitAfterInit = true;
                GetTree().Quit(2);
                return;
            }
            _geodeticSpawn = GlobeGeodesy.Geodetic.FromDegrees(latitude, longitude);
        }

        // --quit-after <seconds>: wall-clock quit for headless probes of a normal
        // sortie (the test flags quit on their own verdict). Default off.
        if (double.TryParse(ReadUserOption("--quit-after"), out double quitAfter)
            && quitAfter > 0.0)
        {
            _quitAfterSeconds = quitAfter;
        }
        else if (ReadUserOption("--quit-after") is not null)
        {
            GD.PushError("--quit-after requires seconds > 0");
        }

        if (double.TryParse(ReadUserOption("--altitude"), out double altitude))
        {
            _spawnAltitude = altitude;
        }

        if (double.TryParse(ReadUserOption("--heading"), out double headingDegrees))
        {
            _spawnHeadingRad = Mathf.DegToRad(headingDegrees);
            _spawnHeadingSet = true;
        }

        _autopilot = HasUserFlag("--autopilot");
        _benchmarkMode = HasUserFlag("--benchmark");
        _frameDumpDir = ReadUserOption("--frame-dump");
        if (_frameDumpDir is not null && DisplayServer.GetName() != "headless")
        {
            if (int.TryParse(ReadUserOption("--frame-dump-start"), out int dumpStart) && dumpStart >= 0)
            {
                _frameDumpStart = dumpStart;
            }
            if (int.TryParse(ReadUserOption("--frame-dump-count"), out int dumpCount) && dumpCount > 0)
            {
                _frameDumpCount = Math.Min(dumpCount, 2000);
            }
            System.IO.Directory.CreateDirectory(_frameDumpDir);
            RenderingServer.Singleton.Connect(
                RenderingServer.SignalName.FramePostDraw, Callable.From(OnFrameDumpPostDraw));
        }
        else
        {
            _frameDumpDir = null;
        }
        if (double.TryParse(
                ReadUserOption("--benchmark-seconds"),
                NumberStyles.Float,
                CultureInfo.InvariantCulture,
                out double benchmarkSeconds)
            && double.IsFinite(benchmarkSeconds) && benchmarkSeconds > 0.0)
        {
            _benchmarkSeconds = System.Math.Clamp(benchmarkSeconds, 0.5, 60.0);
        }
        if (double.TryParse(
                ReadUserOption("--benchmark-warmup"),
                NumberStyles.Float,
                CultureInfo.InvariantCulture,
                out double benchmarkWarmup)
            && double.IsFinite(benchmarkWarmup) && benchmarkWarmup >= 0.0)
        {
            _benchmarkWarmupSeconds = System.Math.Clamp(benchmarkWarmup, 0.0, 30.0);
        }

        // Diagnostic baseline for spec 0015 captures: the pre-0015 base mesh and
        // exponential fog, without the far LOD. Off by default.
        _legacyFar = HasUserFlag("--legacy-far");
        _noContrails = HasUserFlag("--no-contrails");
        _globe = HasUserFlag("--globe") || _replayData?.Globe is not null;
        if ((_globe && _replayPath is not null && _replayData?.Globe is null)
            || (_replayData?.Globe is { } replayFrame
                && (replayFrame.GeoidSha256 != GlobeDatum.PayloadHash || _replayData.Dt != PhysicsDt)))
        {
            GD.PushError("Replay world frame, EGM2008 grid or simulation timestep does not match.");
            _quitAfterInit = true;
            GetTree().Quit(2);
            return;
        }
        if (HasUserFlag("--globe-route"))
        {
            if (!_globe || ReadUserOption("--globe-route") != "milan" || _formationId is null || _formationTest)
            {
                GD.PushError("--globe-route milan requires --globe and --formation, without --formation-test.");
                _quitAfterInit = true;
                GetTree().Quit(2);
                return;
            }
            _milanRoute = true;
            if (string.IsNullOrWhiteSpace(ReadUserOption("--formation-type")))
                _formationTypeId = GlobeNavigation.MilanAircraft;
        }
        bool globeTerrainCheck = HasUserFlag("--globe-terrain-check");
        if ((globeTerrainCheck || HasUserFlag("--globe-horizon")) && !_globe)
        {
            GD.PushError("--globe-terrain-check and --globe-horizon require --globe.");
            _quitAfterInit = true;
            GetTree().Quit(2);
            return;
        }
        if (HasUserFlag("--globe-profile"))
        {
            if (DisplayServer.GetName() != "headless")
                DisplayServer.WindowSetVsyncMode(DisplayServer.VSyncMode.Disabled);
            Engine.MaxFps = 0;
            _globeProfileFrames = new List<double>(2048);
            PerfTrace.GlobeStages = HasUserFlag("--globe-profile-stages");
            if (PerfTrace.GlobeStages)
                RenderingServer.ViewportSetMeasureRenderTime(GetViewport().GetViewportRid(), true);
        }
        // Spec 0038: --pacing-trace <csv> records one row per presented frame after a warm-up
        // from the spawn hand-off, writes the CSV and a [pacing] summary, then quits.
        _pacing = PacingTrace.FromCommandLine(this, ReadUserOption, FillPacingSample, OnPacingTraceFinished);
        ConfigureRenderPose();

        string? cliScenario = SingleMissionScenarioModel.ParseCliScenario(OS.GetCmdlineUserArgs());
        string? requestedScenario = cliScenario
            ?? (string.IsNullOrWhiteSpace(LaunchConfig.Scenario) ? null : LaunchConfig.Scenario);
        if (requestedScenario is not null)
        {
            if (SingleMissionScenarioModel.TryParse(requestedScenario, out SingleMissionScenarioSpec parsedScenario))
            {
                _scenario = parsedScenario;
                _hasScenarioOverride = parsedScenario.Id != SingleMissionScenarioId.FreeFlight;
                LaunchConfig.Scenario = parsedScenario.Key;
            }
            else
            {
                GD.PushWarning(
                    $"[scenario] unknown scenario '{requestedScenario}'; using '{SingleMissionScenarioModel.DefaultKey}'");
                _scenario = SingleMissionScenarioModel.Default;
                _hasScenarioOverride = false;
            }
        }

        if (HasUserFlag("--strike") || LaunchConfig.Mission == "strike")
        {
            _missionKind = MissionKind.Strike;
        }
        else if (HasUserFlag("--hunt") || LaunchConfig.Mission == "hunt")
        {
            _missionKind = MissionKind.Hunt;
        }
        else if (HasUserFlag("--bombers") || HasUserFlag("--bomber-test")
            || _formationId is not null
            || LaunchConfig.Mission == "bombers")
        {
            _missionKind = MissionKind.Bomber;
        }
        else if (_hasScenarioOverride && !HasUserFlag("--duel"))
        {
            _missionKind = _scenario.LaunchMission switch
            {
                "strike" => MissionKind.Strike,
                "hunt" => MissionKind.Hunt,
                "bombers" => MissionKind.Bomber,
                _ => MissionKind.None,
            };
        }

        if (HasUserFlag("--hunt-test"))
        {
            _missionKind = MissionKind.Hunt;
        }
        else if (HasUserFlag("--mission-test"))
        {
            _missionKind = MissionKind.Strike;
        }
        else if (HasUserFlag("--bomber-test"))
        {
            _missionKind = MissionKind.Bomber;
        }

        _strikeStart = _missionKind == MissionKind.Strike;
        _huntStart = _missionKind == MissionKind.Hunt;
        _bomberStart = _missionKind == MissionKind.Bomber;
        _missionTest = _missionTest || HasUserFlag("--bomber-test");

        _traversalTest = HasUserFlag("--traversal-test");
        if (double.TryParse(
                ReadUserOption("--traversal-km"),
                NumberStyles.Float,
                CultureInfo.InvariantCulture,
                out double traversalKm)
            && double.IsFinite(traversalKm) && traversalKm > 0.0)
        {
            _traversalKm = System.Math.Clamp(traversalKm, 1.0, 1000.0);
        }

        if (double.TryParse(
                ReadUserOption("--traversal-speed"),
                NumberStyles.Float,
                CultureInfo.InvariantCulture,
                out double traversalSpeed)
            && double.IsFinite(traversalSpeed) && traversalSpeed > 0.0)
        {
            _traversalSpeed = System.Math.Clamp(traversalSpeed, 50.0, 400.0);
        }

        if (double.TryParse(
                ReadUserOption("--traversal-agl"),
                NumberStyles.Float,
                CultureInfo.InvariantCulture,
                out double traversalAgl)
            && double.IsFinite(traversalAgl) && traversalAgl > 0.0)
        {
            _traversalAgl = System.Math.Clamp(traversalAgl, 30.0, 8000.0);
        }

        if (_traversalTest)
        {
            if (DisplayServer.GetName() != "headless")
            {
                DisplayServer.WindowSetVsyncMode(DisplayServer.VSyncMode.Disabled);
            }

            Engine.MaxFps = 0;
        }

        string? requestedMissionId = ReadUserOption("--mission-id")
            ?? (string.IsNullOrWhiteSpace(LaunchConfig.MissionId) ? null : LaunchConfig.MissionId);
        bool allowScriptedMission = requestedMissionId is not null
            && !_takeoffTest && !_missionTest && !_strikeTest && !_gunnerTest
            && !_formationTest && !_warmupTest && !_benchmarkMode && !_perfBox
            && !_replaying && !_structuresTest && !_forestsTest && !_traversalTest
            && !_destructionTest;
        if (allowScriptedMission)
        {
            ScriptedMissionEntry? scriptedEntry = MissionCatalogLoader.FindById(requestedMissionId);
            if (scriptedEntry is null)
            {
                GD.PushError($"Unknown or invalid scripted mission '{requestedMissionId}'.");
                _quitAfterInit = true;
                GetTree().Quit(2);
                return;
            }

            _scriptedMission = scriptedEntry.Definition;
            LaunchConfig.MissionId = _scriptedMission.Id;
            _scenario = SingleMissionScenarioModel.Default;
            _hasScenarioOverride = false;
            _strikeStart = _scriptedMission.StrikeTargets > 0;
            _bomberStart = _scriptedMission.BomberCount > 0;
            _huntStart = !_strikeStart && !_bomberStart && _scriptedMission.Bandits > 0;
            _missionKind = _strikeStart ? MissionKind.Strike
                : _bomberStart ? MissionKind.Bomber
                : _huntStart ? MissionKind.Hunt
                : MissionKind.None;
            if (!_spawnSet && _geodeticSpawn is null)
            {
                _geodeticSpawn = GlobeGeodesy.Geodetic.FromDegrees(
                    _scriptedMission.SpawnLat, _scriptedMission.SpawnLon);
            }

            if (!_spawnHeadingSet)
            {
                _spawnHeadingRad = Mathf.DegToRad(_scriptedMission.HeadingDeg);
                _spawnHeadingSet = true;
            }
        }

        if (_bomberStart)
        {
            string bomberType = _formationId is not null
                ? _formationTypeId
                : (_scriptedMission is not null && IsAxisAircraft(_scriptedMission.Aircraft)
                    ? "b17g"
                    : _hasScenarioOverride
                        && _scenario.Id == SingleMissionScenarioId.BomberIntercept
                        && IsAxisAircraft(ReadUserOption("--aircraft") ?? LaunchConfig.CurrentAircraft)
                        ? "b17g"
                        : "ju88-a4");
            _bomberDefinition = LoadAircraft(bomberType);
        }

        // The strike test is a clean, scripted pass: strike mission, no bandits or
        // wingmen to interfere with the release (spec 0011 S5b goal 5).
        if (_strikeTest)
        {
            _missionKind = MissionKind.Strike;
            _strikeStart = true;
            _huntStart = false;
            _bomberStart = false;
            _missionTest = false;
        }

        // The gunner test (spec 0011 S2b goal 5) is a clean, scripted fighter attack on a
        // B-17G box: bomber mission, no bandits or wingmen, the player in a Bf 109 G-6.
        if (_gunnerTest)
        {
            _missionKind = MissionKind.Bomber;
            _strikeStart = false;
            _huntStart = false;
            _bomberStart = true;
            _missionTest = false;
            _formationId ??= "combat-box";
            _formationTypeId = "b17g";
            _formationSize = 6;
            _bomberDefinition = LoadAircraft("b17g");
            _airStart = true;
        }

        // --perf-box measurement scene (spec 0011 W2-09 follow-up): a combat box of
        // _perfSize bombers of _perfType plus kinematic escorts, flown straight so the
        // box stays in front of the fixed camera. No verdict, no mission test.
        if (_perfBox)
        {
            _missionKind = MissionKind.Bomber;
            _strikeStart = false;
            _huntStart = false;
            _bomberStart = true;
            _missionTest = false;
            _formationId = "combat-box";
            _formationTypeId = _perfType;
            _formationSize = _perfSize;
            _bomberDefinition = LoadAircraft(_perfType);
            _airStart = true;
        }

        if (_replaying)
        {
            _missionKind = MissionKind.None;
            _strikeStart = false;
            _huntStart = false;
            _bomberStart = false;
            _missionTest = false;
            _banditCount = 0;
            _wingmanCount = 0;
        }

        // --warmup-test: a clean straight flight (no enemies/bombers/wingmen) so the only
        // aircraft builds are the five scripted probes; the load-time warm-up (or its
        // absence with --no-warmup) is the only difference between the before/after runs.
        if (_warmupTest)
        {
            _missionKind = MissionKind.None;
            _strikeStart = false;
            _huntStart = false;
            _bomberStart = false;
            _missionTest = false;
            _airStart = true;
        }

        if (_benchmarkMode)
        {
            _missionKind = MissionKind.None;
            _strikeStart = false;
            _huntStart = false;
            _bomberStart = false;
            _missionTest = false;
            _duel = false;
            _airStart = true;
            _autopilot = true;
        }

        if (_strikeTest || _gunnerTest || _perfBox || _replaying || _warmupTest
            || _benchmarkMode || _destructionTest || _takeoffTest || _formationTest
            || _missionTest || _milanRoute || _damageTest)
        {
            _scenario = SingleMissionScenarioModel.Default;
            _hasScenarioOverride = false;
        }

        _banditCount = _replaying ? 0 : int.TryParse(
            ReadUserOption("--bandits"), out int bandits)
            ? System.Math.Clamp(bandits, 0, 6)
            : _strikeTest || _gunnerTest || _warmupTest || _benchmarkMode || _destructionTest ? 0
            : _scriptedMission is not null ? System.Math.Clamp(_scriptedMission.Bandits, 0, ScriptedMissionCatalog.MaxBandits)
            : _hasScenarioOverride ? _scenario.DefaultBandits
            : _strikeStart || _huntStart ? 2 : 1;
        if (_huntStart && _scriptedMission is null && _banditCount < 1)
        {
            _banditCount = 1;
        }

        _autoFire = HasUserFlag("--autofire");
        _duel = HasUserFlag("--duel") || LaunchConfig.Mission == "duel"
            || (_hasScenarioOverride && _scenario.Id == SingleMissionScenarioId.Duel);
        if (!_replaying)
        {
            _wingmanCount = int.TryParse(ReadUserOption("--wingmen"), out int wingmen)
                ? System.Math.Clamp(wingmen, 0, 3)
                : _duel || _strikeTest || _gunnerTest || _warmupTest || _benchmarkMode || _destructionTest ? 0
                : _scriptedMission is not null ? System.Math.Clamp(_scriptedMission.Escorts, 0, ScriptedMissionCatalog.MaxEscorts)
                : _hasScenarioOverride ? _scenario.DefaultWingmen
                : 2;
        }

        if (_destructionTest)
        {
            _missionKind = MissionKind.None;
            _strikeStart = false;
            _huntStart = false;
            _bomberStart = false;
            _missionTest = false;
            _airStart = true;
            _duel = false;
        }

        if (_takeoffTest)
        {
            _missionKind = MissionKind.None;
            _strikeStart = false;
            _huntStart = false;
            _bomberStart = false;
            _missionTest = false;
            _airStart = false;
            _duel = false;
            _banditCount = 0;
            _wingmanCount = 0;
        }

        if (_formationTest)
        {
            _missionTest = false;
            _banditCount = 0;
            _wingmanCount = 0;
            _airStart = true;
        }

        string? cameraOption = ReadUserOption("--camera");
        if (string.Equals(cameraOption, "cockpit", StringComparison.OrdinalIgnoreCase))
        {
            _cameraMode = CameraMode.Cockpit;
        }
        else if (string.Equals(cameraOption, "top", StringComparison.OrdinalIgnoreCase))
        {
            _cameraMode = CameraMode.Top;
        }
        else if (string.Equals(cameraOption, "flyby", StringComparison.OrdinalIgnoreCase))
        {
            _cameraMode = CameraMode.Flyby;
        }
        else if (string.Equals(cameraOption, "track", StringComparison.OrdinalIgnoreCase))
        {
            _cameraMode = CameraMode.Track;
        }
        _forceCockpitOverlay = HasUserFlag("--cockpit-overlay");
        _useHeroCockpit = !HasUserFlag("--legacy-cockpit");
        _lockCockpitLook = HasUserFlag("--lock-cockpit-look");
        _cockpitLifeOptOut = HasUserFlag("--no-cockpit-life");
        SpitfireCockpit.MirrorDisabledForDiagnostics = HasUserFlag("--no-cockpit-mirror");
        _wingmenTrail = HasUserFlag("--wingmen-trail");
        _seedGearFlaps = HasUserFlag("--seed-gear-flaps");
        _flakFlag = HasUserFlag("--flak");
        _searchlightsFlag = HasUserFlag("--searchlights");
        if (ReadUserOption("--canopy") is { } canopyOpt)
        {
            if (string.Equals(canopyOpt, "open", StringComparison.OrdinalIgnoreCase))
            {
                _canopyOverrideMode = SpitfireExteriorMotionModel.CanopyOverrideMode.ForceOpen;
            }
            else if (string.Equals(canopyOpt, "closed", StringComparison.OrdinalIgnoreCase))
            {
                _canopyOverrideMode = SpitfireExteriorMotionModel.CanopyOverrideMode.ForceClosed;
            }
            else if (float.TryParse(
                         canopyOpt, System.Globalization.NumberStyles.Float,
                         System.Globalization.CultureInfo.InvariantCulture, out float frac)
                     && float.IsFinite(frac))
            {
                _canopyOverrideMode = SpitfireExteriorMotionModel.CanopyOverrideMode.FixedFraction;
                _canopyOverrideFraction = Mathf.Clamp(frac, 0.0f, 1.0f);
            }
        }
        if (ReadUserOption("--demo-controls") is { } demoSpec)
        {
            string[] parts = demoSpec.Split(',');
            double ParsePart(int index, double fallback) =>
                index < parts.Length && double.TryParse(
                    parts[index], System.Globalization.NumberStyles.Float,
                    System.Globalization.CultureInfo.InvariantCulture, out double v) && double.IsFinite(v)
                    ? v : fallback;
            _demoControls = new Controls(
                Elevator: ParsePart(0, 0.0),
                Aileron: ParsePart(1, 0.0),
                Rudder: ParsePart(2, 0.0),
                Throttle: ParsePart(3, 0.85),
                Flaps: ParsePart(4, 0.0),
                GearDown: ParsePart(5, 0.0),
                Radiator: ParsePart(8, 0.5),
                Brake: 0.0,
                TrimElevator: ParsePart(6, 0.0),
                TrimAileron: 0.0,
                TrimRudder: ParsePart(7, 0.0),
                Mixture: 0.85).Clamped();
        }
        if (ReadUserOption("--humidity") is { } humOpt
            && double.TryParse(humOpt, System.Globalization.NumberStyles.Float,
                System.Globalization.CultureInfo.InvariantCulture, out double humVal)
            && double.IsFinite(humVal))
        {
            _humidityOverride = System.Math.Clamp(humVal, 0.0, 1.0);
        }
        if (ReadUserOption("--demo-damage") is { } dmgOpt)
        {
            string[] parts = dmgOpt.Split(',');
            double ParseDmg(int index, double fallback) =>
                index < parts.Length && double.TryParse(
                    parts[index], System.Globalization.NumberStyles.Float,
                    System.Globalization.CultureInfo.InvariantCulture, out double v) && double.IsFinite(v)
                    ? System.Math.Clamp(v, 0.0, 1.0) : fallback;
            _demoDamage = (
                StructuralLoss: ParseDmg(0, 0.35),
                Engine: ParseDmg(1, 0.45),
                Fuel: ParseDmg(2, 0.0),
                Fire: ParseDmg(3, 0.0));
        }
        if (ReadUserOption("--demo-g-load") is { } demoGOpt
            && double.TryParse(
                demoGOpt,
                NumberStyles.Float,
                CultureInfo.InvariantCulture,
                out double demoG)
            && double.IsFinite(demoG))
        {
            _demoGLoadOverride = System.Math.Clamp(
                demoG, PilotGVisionModel.MinSafeG, PilotGVisionModel.MaxSafeG);
        }
        _demoStrafeImpactsMode = ReadUserOption("--demo-strafe-impacts");
        _demoDebriefMode = SortieDebriefModel.ParseDemoMode(ReadUserOption("--demo-debrief"));
        _demoCockpitImpulseMode = CockpitCameraImpulseModel.ParseDemoMode(
            ReadUserOption("--demo-cockpit-impulse"));
        if (SortieDebriefModel.DemoLocaleOverride(_demoDebriefMode) is { } demoDebriefLocale)
        {
            LocalizationService.SetLanguage(demoDebriefLocale);
        }
        _recordAudioPath = ReadUserOption("--record-audio");
        if (ReadUserOption("--record-audio-seconds") is { } recSecOpt
            && double.TryParse(recSecOpt, System.Globalization.NumberStyles.Float,
                System.Globalization.CultureInfo.InvariantCulture, out double recSec)
            && double.IsFinite(recSec) && recSec > 0.1)
        {
            _recordAudioSeconds = System.Math.Clamp(recSec, 0.5, 30.0);
        }
        _demoAudioSequence = ReadUserOption("--demo-audio-sequence");

        if (double.TryParse(
                ReadUserOption("--look-yaw"),
                System.Globalization.NumberStyles.Float,
                System.Globalization.CultureInfo.InvariantCulture,
                out double lookYaw))
        {
            _cockpitLook.SetImmediate(lookYaw, _cockpitLook.PitchRadians);
        }

        if (double.TryParse(
                ReadUserOption("--look-pitch"),
                System.Globalization.NumberStyles.Float,
                System.Globalization.CultureInfo.InvariantCulture,
                out double lookPitch))
        {
            _cockpitLook.SetImmediate(_cockpitLook.YawRadians, lookPitch);
        }

        if (float.TryParse(ReadUserOption("--cockpit-fov"), out float cockpitFov) && float.IsFinite(cockpitFov))
        {
            _cockpitFovModel.SetImmediate(Mathf.Clamp(cockpitFov, 30.0f, 90.0f));
        }
        if (HasUserFlag("--debug-hud-text"))
        {
            _debugHudTextVisible = true;
        }

        if (float.TryParse(ReadUserOption("--seat-height"), out float seatHeight))
        {
            _seatHeight = Mathf.Clamp(seatHeight, 0.58f, 0.86f);
        }

        if (HasUserFlag("--no-hud"))
        {
            _hudVisible = false;
        }

        if (float.TryParse(ReadUserOption("--chase-yaw"), out float chaseYaw))
        {
            _chaseYaw = Mathf.DegToRad(chaseYaw);
        }

        if (float.TryParse(ReadUserOption("--chase-pitch"), out float chasePitch))
        {
            _chasePitch = Mathf.Clamp(chasePitch, -12.0f, 85.0f);
        }

        if (float.TryParse(ReadUserOption("--chase-distance"), out float chaseDistance))
        {
            _chaseDistance = Mathf.Clamp(chaseDistance, 8.0f, 2_000.0f);
        }

        if (ReadUserOption("--chase-sway") is { } chaseSwayOpt)
        {
            string[] parts = chaseSwayOpt.Split(',');
            if (parts.Length >= 3
                && float.TryParse(parts[0], NumberStyles.Float, CultureInfo.InvariantCulture, out float yawAmp)
                && float.TryParse(parts[1], NumberStyles.Float, CultureInfo.InvariantCulture, out float pitchAmp)
                && float.TryParse(parts[2], NumberStyles.Float, CultureInfo.InvariantCulture, out float period)
                && float.IsFinite(yawAmp) && float.IsFinite(pitchAmp) && float.IsFinite(period)
                && period > 0.1f)
            {
                _chaseSwayEnabled = true;
                _chaseSwayYawAmpDeg = yawAmp;
                _chaseSwayPitchAmpDeg = pitchAmp;
                _chaseSwayPeriodSec = period;
            }
            else
            {
                GD.PushError("--chase-sway requires yawAmpDeg,pitchAmpDeg,periodSec (periodSec > 0.1).");
            }
        }

        if (float.TryParse(ReadUserOption("--chase-orbit-rate"), NumberStyles.Float, CultureInfo.InvariantCulture, out float chaseOrbitRate)
            && float.IsFinite(chaseOrbitRate))
        {
            _chaseOrbitRateDegPerSec = chaseOrbitRate;
        }

        if (ReadUserOption("--cam-fixed-offset") is { } camFixedOpt)
        {
            string[] parts = camFixedOpt.Split(',');
            if (parts.Length >= 3
                && double.TryParse(parts[0], NumberStyles.Float, CultureInfo.InvariantCulture, out double rightM)
                && double.TryParse(parts[1], NumberStyles.Float, CultureInfo.InvariantCulture, out double fwdM)
                && double.TryParse(parts[2], NumberStyles.Float, CultureInfo.InvariantCulture, out double upM)
                && double.IsFinite(rightM) && double.IsFinite(fwdM) && double.IsFinite(upM))
            {
                float fovDeg = 44.0f;
                if (parts.Length >= 4
                    && float.TryParse(parts[3], NumberStyles.Float, CultureInfo.InvariantCulture, out float parsedFov)
                    && float.IsFinite(parsedFov))
                {
                    fovDeg = Mathf.Clamp(parsedFov, 18.0f, 80.0f);
                }
                _camFixedOffset = (rightM, fwdM, upM, fovDeg);
            }
            else
            {
                GD.PushError("--cam-fixed-offset requires rightM,fwdM,upFromAircraftM[,fovDeg].");
            }
        }

        if (string.Equals(ReadUserOption("--cam-fixed-target"), "bombs", StringComparison.OrdinalIgnoreCase))
        {
            _camFixedTrackBombs = true;
        }

        if (ReadUserOption("--release-at") is { } releaseAtOpt)
        {
            string[] parts = releaseAtOpt.Split(',', StringSplitOptions.RemoveEmptyEntries | StringSplitOptions.TrimEntries);
            var ticks = new List<int>(parts.Length);
            foreach (string part in parts)
            {
                if (double.TryParse(part, NumberStyles.Float, CultureInfo.InvariantCulture, out double sec)
                    && double.IsFinite(sec) && sec >= 0.0)
                {
                    ticks.Add((int)System.Math.Round(sec * 240.0));
                }
            }
            ticks.Sort();
            _scriptedReleaseTicks = ticks.ToArray();
        }

        if (int.TryParse(ReadUserOption("--screenshot-delay"), out int delaySeconds))
        {
            _screenshotTicks = delaySeconds * 240;
            _editorScreenshotDelay = System.Math.Max(0.25, delaySeconds);
        }

        _mapEditorShowcase = HasUserFlag("--map-editor-showcase");
        _mapEditorSmoke = HasUserFlag("--map-editor-smoke");
        _mapEditorMode = HasUserFlag("--map-editor") || LaunchConfig.MapEditor || _mapEditorShowcase;
        _editorDeltasPath = ReadUserOption("--editor-deltas");
        LaunchConfig.MapEditor = false;

        _forestsTest = HasUserFlag("--forests-test");
        _structuresTestPath = ReadUserOption("--structures-test")
            ?? (_forestsTest ? ReadUserOption("--forests-test") : null);
        if (_structuresTestPath is not null)
        {
            if (!TryLoadStructuresPaths(_structuresTestPath, out string error))
            {
                GD.PushError($"[structures-test] {error}");
                _quitAfterInit = true;
                GetTree().Quit();
                return;
            }

            _structuresTest = true;
            if (_forestsTest)
            {
                GD.Print("[forests-test] fixed-altitude forest flight");
            }

            // A scripted performance run is meaningless without telemetry.
            _telemetryEnabled = true;
            _missionKind = MissionKind.None;
            _strikeStart = false;
            _huntStart = false;
            _bomberStart = false;
            _missionTest = false;
            _duel = false;
            _airStart = true;
            _banditCount = 0;
            _wingmanCount = 0;
        }
        else if (_traversalTest)
        {
            _missionKind = MissionKind.None;
            _strikeStart = false;
            _huntStart = false;
            _bomberStart = false;
            _missionTest = false;
            _duel = false;
            _airStart = true;
            _banditCount = 0;
            _wingmanCount = 0;
        }

        if (_structuresTest || _forestsTest || _traversalTest)
        {
            _scenario = SingleMissionScenarioModel.Default;
            _hasScenarioOverride = false;
        }

        if (_scriptedMission is not null && ReadUserOption("--weather") is null)
        {
            LaunchConfig.Weather = _scriptedMission.Weather;
        }

        if (ReadUserOption("--session-db") is { } sessionDbDir && !string.IsNullOrWhiteSpace(sessionDbDir))
        {
            string sessionId = ReadUserOption("--session-id") ?? "default";
            string theatreHint = TheatreCatalog.Resolve(
                ReadUserOption("--theatre") ?? _scriptedMission?.Theatre ?? LaunchConfig.CurrentTheatre);
            _backupSessionDest = ReadUserOption("--backup-session");
            _sessionPersistence = SessionPersistenceHost.Open(
                sessionDbDir,
                sessionId,
                theatreHint,
                restoreFromDir: ReadUserOption("--restore-session"));
        }

        LoadWeather();

        // Spawn location and theatre, resolved once so BuildTerrain and ResetFlight
        // agree: --spawn-* > --start-location > launcher selection > saved default.
        // A capital/mountain start (a location with a layer id) carries coordinates
        // in the Europe theatre frame, so it raises the default theatre to Europe —
        // the launcher's single-player flow does the same — unless --theatre is
        // explicit, in which case the explicit theatre wins and the start is
        // dropped with a note instead of silently spawning at the airfield.
        _startLocationId = StartLocationResolver.SelectStartId(
            ReadUserOption("--start-location"),
            LaunchConfig.StartLocation,
            GameSettings.StartLocation,
            "airfield").Id;
        StartLocationEntry? resolvedStart = TheatreCatalog.FindStartLocation(_startLocationId);
        if (resolvedStart is null)
        {
            GD.PushWarning(
                $"[start] unknown start location '{_startLocationId}'; "
                + "spawning at the airfield");
        }

        bool startLocationEligible = !_spawnSet && _geodeticSpawn is null
            && (_missionKind == MissionKind.None || _hasScenarioOverride)
            && !_takeoffTest && !_missionTest && !_damageTest
            && !_structuresTest && !_forestsTest && !_traversalTest
            && !_formationTest && !_gunnerTest && !_warmupTest && !_benchmarkMode
            && ((!_strikeStart && !_huntStart && !_bomberStart && !_duel) || _hasScenarioOverride)
            && !_milanRoute && !_destructionTest && _replayData is null;

        string? requestedTheatre = ReadUserOption("--theatre") ?? _scriptedMission?.Theatre;
        StartLocationResolver.TheatreSelection theatreSelection =
            StartLocationResolver.SelectTheatre(
                requestedTheatre,
                (_globe || (startLocationEligible && LaunchConfig.Globe))
                    ? TheatreCatalog.EuropeId
                    : LaunchConfig.CurrentTheatre,
                startLocationEligible && resolvedStart is { RequiresEurope: true },
                TheatreCatalog.EuropeId);
        _theatreRequest = theatreSelection.Theatre;

        StartLocationResolver.GlobeSelection globeSelection =
            StartLocationResolver.SelectGlobeMode(
                HasUserFlag("--globe"),
                startLocationEligible && LaunchConfig.Globe,
                _replayData?.Globe is not null,
                startLocationEligible && resolvedStart is { GlobeOnly: true },
                theatreSelection.StartDropped);
        if (globeSelection.Globe && !_globe)
        {
            _globe = true;
        }
        if (globeSelection.Note is { } globeNote)
        {
            GD.Print($"[start] {_startLocationId}: {globeNote}");
        }
        if (_globe && (_legacyFar || _theatreRequest != TheatreCatalog.EuropeId
            || !TheatreCatalog.IsInstalled(TheatreCatalog.EuropeId)))
        {
            GD.PushError("--globe requires a European solo sortie without legacy terrain.");
            _quitAfterInit = true;
            GetTree().Quit(2);
            return;
        }
        if (_globe && (_milanRoute || (_missionKind == MissionKind.None && !_duel)))
        {
            if (_milanRoute || ReadUserOption("--bandits") is null)
                _banditCount = 0;
            if (_milanRoute || ReadUserOption("--wingmen") is null)
                _wingmanCount = 0;
        }
        if (_globe && _recordPath is not null && (_missionKind != MissionKind.None || _duel
            || _banditCount > 0 || _wingmanCount > 0))
        {
            GD.PushError("Globe recording supports a solo aircraft without AI, wingmen or a mission.");
            _quitAfterInit = true;
            GetTree().Quit(2);
            return;
        }
        if (theatreSelection.Note is { } theatreNote)
        {
            GD.Print($"[start] {_startLocationId}: {theatreNote}");
        }
        if (_globe && ReadUserOption("--globe-probe-spawn") is { } probeCoordinates)
        {
            if (probeCoordinates.Split(',') is not [var lat, var lon] ||
                !double.TryParse(lat, NumberStyles.Float, CultureInfo.InvariantCulture, out double latitude) ||
                !double.TryParse(lon, NumberStyles.Float, CultureInfo.InvariantCulture, out double longitude) ||
                latitude is < 26 or > 71 || longitude is < -50 or > 50 ||
                !double.IsFinite(latitude) || !double.IsFinite(longitude))
            {
                GD.PushError("--globe-probe-spawn requires a latitude,longitude pair in the Europe datum crop.");
                _quitAfterInit = true;
                GetTree().Quit(2);
                return;
            }
            var origin = Heightmap.ReadMeta(TheatreCatalog.Directory(TheatreCatalog.EuropeId)).Origin;
            var p = GlobeGeodesy.Project(GlobeGeodesy.Geodetic.FromDegrees(latitude, longitude));
            _spawnSet = true;
            _spawnEast = p.East - origin.Easting;
            _spawnNorth = p.North - origin.Northing;
        }

        BuildEnvironment();
        BuildTerrain();
        if (_traversalTest && _structuresTestPath is null)
        {
            ConfigureTraversalPath();
        }
        if (_structures.IsEnabled || _obstacles is StructureObstacleField || _sessionPersistence is not null || _destructionTest)
        {
            DestructionConfig destructionConfig = StructureObstacleBootstrap.LoadDestructionConfig();
            _sessionDestructionState = new WorldDestructionState(destructionConfig);
            _sessionDestructionState.Prewarm(32, entriesPerCell: 128, landmarkCount: 16);
            _destructionEmptyHash = _sessionDestructionState.StateHash();

            if (_sessionPersistence is not null)
            {
                _sessionPersistence.World.Metadata.TheatreId = _theatreRequest;
                _sessionPersistence.AttachDestructionState(_sessionDestructionState, () => (uint)_tick);
                if (HasUserFlag("--session-smoke-mutate"))
                {
                    _sessionPersistence.ApplySmokeMutations(_sessionDestructionState, tick: 1u);
                }
            }

            if (_obstacles is StructureObstacleField field)
            {
                field.DamageReader = _sessionDestructionState;
                if (_globe)
                {
                    var globeEcefObstacles = new FrameProjectedObstacleField(
                        field,
                        new GlobeEcefObstacleMapper(
                            _heightmap.Meta.Origin.Easting,
                            _heightmap.Meta.Origin.Northing,
                            GlobeRender.Datum));
                    _sessionDamageResolver = new StructureDamageResolver(
                        globeEcefObstacles, _sessionDestructionState);
                }
                else
                {
                    _sessionDamageResolver = new StructureDamageResolver(
                        field, _sessionDestructionState);
                }
            }

            _structures.SetDestructionState(_sessionDestructionState);
            _structureDamageFx?.Bind(
                _structures, _sessionDestructionState, sync: null, _heightmap, _renderOrigin);
            _structureDamageFx?.SetWind(
                _weatherPreset.SurfaceWindSpeedMs, _weatherPreset.SurfaceWindDirectionDeg);
        }
        ApplyGraphicsQuality();
        if (GetViewport() is { } mainViewport && !_viewportSizeHooked)
        {
            _lastUhdHighActive = GraphicsQualityApplier.IsUhdBudgetViewport(
                GameSettings.GraphicsQuality, mainViewport);
            mainViewport.SizeChanged += OnViewportSizeChanged;
            _viewportSizeHooked = true;
        }
        if (_replayData?.Globe is { } recordedFrame && recordedFrame.TerrainIdentity != _replayTerrainIdentity)
        {
            GD.PushError("The installed terrain catalogs do not match this globe replay.");
            _quitAfterInit = true;
            GetTree().Quit(2);
            return;
        }
        var navigation = new GlobeNavigation(_heightmap.Meta.Origin);
        if (_globe)
        {
            _globeNavigation = navigation;
            Vec3 homePos = new(Airfield.East, Airfield.North, 0.0);
            if (startLocationEligible && resolvedStart is { Kind: StartLocationKind.Airfield, RequiresEurope: true })
            {
                homePos = navigation.ToGrid(GlobeGeodesy.Geodetic.FromDegrees(
                    resolvedStart.Latitude, resolvedStart.Longitude));
            }
            _globeHome = navigation.ResolveHome(
                _ground.HeightAt(homePos.X, homePos.Y), homePos.X, homePos.Y);
        }
        if (_geodeticSpawn is { } geodetic)
        {
            try
            {
                Vec3 source = navigation.ToGrid(geodetic);
                if (_heightmap.Meta.Crs != "EPSG:32630"
                    || Math.Abs(source.X) > _heightmap.HalfExtent || Math.Abs(source.Y) > _heightmap.HalfExtent)
                    throw new ArgumentOutOfRangeException(nameof(geodetic), "Outside the selected EPSG:32630 theatre.");
                _spawnSet = true;
                _spawnEast = source.X;
                _spawnNorth = source.Y;
                _spawnHeadingRad = GlobeNavigation.TrueToGrid(_spawnHeadingRad, geodetic);
            }
            catch (ArgumentOutOfRangeException error)
            {
                GD.PushError($"Invalid geodetic spawn: {error.Message}");
                _quitAfterInit = true;
                GetTree().Quit(2);
                return;
            }
        }
        string playerAircraft = _replayData?.AircraftId
            ?? ReadUserOption("--aircraft")
            ?? _scriptedMission?.Aircraft
            ?? LaunchConfig.CurrentAircraft;
        if (playerAircraft == "bf109")
        {
            playerAircraft = "bf109-g6";
        }

        // The strike test is a scripted P-47 fighter-bomber pass: force the airframe
        // and the 2x500lb+108gal fit so the release is deterministic (spec 0011 S5b).
        if (_strikeTest)
        {
            playerAircraft = "p47d-25";
        }

        // The gunner test is a scripted Bf 109 G-6 fighter attack on the B-17G box, so
        // the player is the target the bombers' gunners engage (spec 0011 S2b goal 5).
        if (_gunnerTest)
        {
            playerAircraft = "bf109-g6";
        }

        // --warmup-test flies a type that is NOT one of the five probed types, so every
        // probe is a first build of its type (the player's own type is already cached by
        // BuildAircraft and would otherwise make one probe a free cache hit).
        if (_warmupTest)
        {
            playerAircraft = "bf109-g6";
        }

        if (_destructionTest)
        {
            playerAircraft = "typhoon-1b";
        }

        // Any data bundle under game/assets/aircraft/<id>/ is loadable; the
        // mission only needs to know which id to spawn.
        LoadingScreen.Step("Fuelling and arming aircraft");
        _definition = LoadAircraft(playerAircraft);
        _loadoutName = _replayData?.Globe?.Loadout ?? (_strikeTest
            ? "2x500lb+108gal"
            : _destructionTest ? "2x1000lb"
            : ReadUserOption("--loadout") ?? LaunchConfig.CurrentLoadout);
        if (_scriptedMission is { StrikeTargets: > 0 }
            && string.IsNullOrWhiteSpace(_loadoutName)
            && ReadUserOption("--loadout") is null)
        {
            LoadoutDefinition[] availableLoadouts = StoreCatalog.LoadFor(playerAircraft);
            if (availableLoadouts.Length > 0)
            {
                _loadoutName = availableLoadouts[0].Name;
            }
        }
        LaunchConfig.Aircraft = playerAircraft;
        LaunchConfig.Loadout = _loadoutName;
        _loadout = StoreCatalog.Find(playerAircraft, _loadoutName);
        if (_replayData?.Globe is { Loadout.Length: > 0 } && _loadout is null)
        {
            GD.PushError($"Replay loadout '{_loadoutName}' is not installed for {playerAircraft}.");
            _quitAfterInit = true;
            GetTree().Quit(2);
            return;
        }
        if (_loadout is not null)
        {
            GD.Print($"Loadout: {_loadout.Name} ({_loadout.Stations.Length} stations)");
        }
        string enemyAircraft = EnemyAircraftFor(playerAircraft);
        _aiDefinition = LoadAircraft(enemyAircraft);
        BuildAircraft();
        _combat = new CombatVisual { RenderOrigin = _renderOrigin };
        _combat.Build();
        _combat.SetSurfaceQueries(IsImpactOverWater, ImpactGroundHeightAt);
        _worldRoot.AddChild(_combat);
        _gunnerVisual = new GunnerVisual();
        _gunnerVisual.Build();
        AddChild(_gunnerVisual);
        BuildPlayerHitFlash();
        BuildCamera();
        _precipitation = new PrecipitationController { Name = "Precipitation" };
        AddChild(_precipitation);
        _precipitation.Build();
        _precipAudio = new PrecipitationAudio { Name = "PrecipitationAudio" };
        AddChild(_precipAudio);
        _precipAudio.Build();
        _weatherVisual = new WeatherVisualController(
            _environment, _sun, _terrain, _forests, _clouds,
            _precipitation, _precipAudio, _globe, _sunElevationDeg,
            moon: _moon,
            timeOfDayUtcHours: _timeOfDayUtcHours,
            dayOfYear: _monthDay,
            latitudeDeg: _ephemerisLatitudeDeg,
            longitudeDeg: _ephemerisLongitudeDeg,
            volumetricClouds: _volumetricClouds,
            renderOrigin: _renderOrigin,
            outerRangeProvider: () => _viewRange?.OuterMeters ?? TerrainWorld.DefaultViewRangeMeters,
            structures: _structures,
            airfields: _airfields)
        {
            ForceDisableVolumetricFog = _diagNoVolFog,
        };
        _viewRange = new ViewRangeController(
            _environment, _camera, _terrain,
            () => _sim is null
                ? double.NaN
                : _sim.State.Position.Z
                    - _ground.HeightAt(_sim.State.Position.X, _sim.State.Position.Y),
            () => _weatherPreset,
            _legacyFar,
            () => _weatherVisual?.LatestSample);
        BuildHud();
        _hud.Scale = new Vector2(GameSettings.HudScale, GameSettings.HudScale);
        _hud.Visible = HudMessagePolicy.ShouldShowLegacyTelemetryText(_hudVisible, _debugHudTextVisible);
        ApplyHudAccessibilityStyle();
        if (!ShouldSuppressPilotGVision())
        {
            _pilotGVisionOverlay = new PilotGVisionOverlay();
            AddChild(_pilotGVisionOverlay);
            _pilotGVisionOverlay.Build();
        }
        if (!ShouldSuppressSortieDebrief())
        {
            _sortieDebriefPanel = new SortieDebriefPanel();
            AddChild(_sortieDebriefPanel);
            _sortieDebriefPanel.Build(_definition.DisplayName);
            _sortieDebriefPanel.Closed += OnSortieDebriefClosed;
            if (_demoDebriefMode != SortieDebriefDemoMode.None)
            {
                _sortieDebriefPanel.SetDemoSnapshot(
                    SortieDebriefModel.CreateDemoSnapshot(_demoDebriefMode));
                _sortieDebriefPanel.Open();
            }
        }
        BuildInGameMenu();
        SyncHeadTrackingConfig();
        _cockpitImpulseSuppressed = _lockCockpitLook
            || DisplayServer.GetName() == "headless"
            || _takeoffTest || _missionTest || _strikeTest || _formationTest
            || _gunnerTest || _destructionTest || _damageTest
            || _structuresTest || _forestsTest || _traversalTest
            || _warmupTest || _benchmarkMode || _perfBox
            || _mapEditorSmoke
            || _globeProfileFrames is not null
            || HasUserFlag("--trim-test")
            || ReadUserOption("--terrain-lod-capture") is not null
            || ReadUserOption("--menu-shot") is not null;
        _headlessFastForward = DisplayServer.GetName() == "headless"
            && !HasUserFlag("--telemetry")
            && !HasUserFlag("--no-fast-forward")
            && (_takeoffTest || _formationTest
                || (_strikeTest && _strikeShotsDir is null)
                || (_gunnerTest && _gunnerShotsDir is null)
                || _missionTest || _destructionTest);
        if (_headlessFastForward)
        {
            Engine.MaxFps = 0;
        }
        // Pre-build the types this sortie can show (opponents, bomber/formation, perf-box
        // escort) so the first real instance is a cache hit, not a mid-flight hitch. The
        // player's own type is already built by BuildAircraft. --no-warmup skips it.
        WarmAircraftVisuals();
        ResetFlight();
        if (globeTerrainCheck)
        {
            bool pass = _terrain.ReportGlobeChunkPlacement();
            _quitAfterInit = true;
            GetTree().Quit(pass ? 0 : 1);
            return;
        }
        WarmUp(_definition);
        ResetTelemetryCounters();
        InitializeMapEditor();
        if (_mapEditorSmoke)
        {
            _quitAfterInit = true;
            bool ok = _mapEditor!.RunSmokeVerification(_editorDeltasPath, ReadUserOption("--session-db"));
            _sessionPersistence?.FlushAndClose(_tick * PhysicsDt, (uint)_tick, _backupSessionDest);
            GetTree().Quit(ok ? 0 : 1);
            return;
        }

        GD.Print($"Iron Skies — {_definition.DisplayName} over {_heightmap.Meta.Name}");
        GD.Print("WASD throttle/rudder, arrows pitch/roll, R to reset.");
        if (HasUserFlag("--trim-test"))
        {
            RunTrimProbe();
            return;
        }

        if (ReadUserOption("--menu-shot") is { } menuShot)
        {
            CaptureInGameMenu(menuShot, HasUserFlag("--menu-confirm"));
        }

        if (ReadUserOption("--terrain-lod-capture") is { } terrainLodPlan)
        {
            SetPhysicsProcess(false);
            SetProcess(false);
            _aircraft.Visible = false;
            _hud.Visible = false;
            _keyLegend.Visible = false;
            _message.Visible = false;
            _crosshair.Visible = false;
            _cockpitPanel.Visible = false;
            _compassPanel.Visible = false;
            _enginePanel.Visible = false;
            _telemetryGraphPanel.Visible = false;
            _visualCaptionsPanel.Visible = false;
            if (_kneeboardPanel is not null)
            {
                _kneeboardPanel.Visible = false;
            }
            TerrainLodCapture.Run(
                this, terrainLodPlan, _terrain, _heightmap, _renderOrigin, _worldRoot, _camera,
                (east, north) =>
                {
                    if (_renderOrigin.Update(east, north))
                    {
                        if (_worldRoot is not null)
                            _worldRoot.Position = _renderOrigin.WorldNodePosition;
                        _renderOrigin.Globe?.Rebase(_renderOrigin.East, _renderOrigin.North);
                        _terrain.SetRenderOrigin(_renderOrigin);
                    }
                });
        }
    }

    private void RunTrimProbe()
    {
        static AircraftSimulator Run(
            AircraftDefinition definition, Controls controls)
        {
            var sim = new AircraftSimulator(
                definition,
                AircraftState.CreateAirborne(definition, 2000.0, 120.0));
            for (int step = 0; step < 480; step++)
            {
                sim.Step(controls, 1.0 / 240.0);
            }

            return sim;
        }

        AircraftSimulator neutral = Run(
            _definition, new Controls(Throttle: 0.7, GearDown: 0.0));
        AircraftSimulator roll = Run(
            _definition,
            new Controls(Throttle: 0.7, GearDown: 0.0, TrimAileron: 1.0));
        AircraftSimulator yaw = Run(
            _definition,
            new Controls(Throttle: 0.7, GearDown: 0.0, TrimRudder: 1.0));
        double rollDelta =
            roll.State.AngularVelocityBody.X
            - neutral.State.AngularVelocityBody.X;
        double yawDelta =
            yaw.State.AngularVelocityBody.Z
            - neutral.State.AngularVelocityBody.Z;
        bool pass =
            System.Math.Abs(rollDelta) > 0.001
            && System.Math.Abs(yawDelta) > 0.001;
        GD.Print(
            $"TRIM_PROBE aircraft={_definition.Id} " +
            $"roll_neutral={neutral.State.AngularVelocityBody.X:F9} " +
            $"roll_trim={roll.State.AngularVelocityBody.X:F9} " +
            $"roll_delta={rollDelta:F9} " +
            $"yaw_neutral={neutral.State.AngularVelocityBody.Z:F9} " +
            $"yaw_trim={yaw.State.AngularVelocityBody.Z:F9} " +
            $"yaw_delta={yawDelta:F9} {(pass ? "PASS" : "FAIL")}");
        _quitAfterInit = true;
        GetTree().Quit(pass ? 0 : 1);
    }

    public override void _PhysicsProcess(double delta)
    {
        if (_quitAfterInit)
        {
            return;
        }

        if (_headlessFastForward)
        {
            int burst = _destructionTest ? (_destructionTestDetonated ? 1 : 32) : 64;
            for (int i = 0; i < burst && !_quitAfterInit; i++)
            {
                StepPhysicsTick(PhysicsDt, updateVisuals: i == burst - 1);
            }

            return;
        }

        StepPhysicsTick(delta, updateVisuals: true);
    }

    private void StepPhysicsTick(double delta, bool updateVisuals)
    {
        if (_quitAfterInit)
        {
            return;
        }

        if (_mapEditor is { IsEditing: true })
        {
            StepMapEditor(delta);
            return;
        }

        if (_formationTest)
        {
            _formationFrameMsTotal += delta * 1000.0;
            _formationFrameCount++;
        }

        HotasInput.Update();

        if (_replaying)
        {
            if (FlightInput.Pressed(FlightAction.Reset)
                || HotasInput.JustPressed(HotasButton.Reset))
            {
                ResetFlight();
            }
        }
        else
        {
            ReadControls();
        }

        if (_strikeTest)
        {
            RunStrikeTest();
        }

        if (_gunnerTest)
        {
            RunGunnerTest();
        }

        if (_destructionTest)
        {
            RunDestructionTestControls();
        }

        var playerControls = new Controls(
            Elevator: _elevator,
            Aileron: _aileron,
            Rudder: _rudder,
            Throttle: _throttle,
            Brake: _brake,
            BrakeLeft: _brakeLeft,
            BrakeRight: _brakeRight,
            Radiator: _radiator,
            Mixture: HotasInput.IsAxisAvailable(HotasAxis.Mixture)
                ? HotasInput.GetAxis(HotasAxis.Mixture) : _mixture,
            Flaps: _flapTarget,
            GearDown: _gearTarget,
            TrimElevator: _trimElevator,
            TrimAileron: _trimAileron,
            TrimRudder: _trimRudder,
            Fire: _fire,
            Extinguish: FlightInput.Pressed(FlightAction.Extinguish)
                || HotasInput.Pressed(HotasButton.Extinguish),
            Release: _release,
            Jettison: _jettison);

        if (_structuresTest)
        {
            // Level cruise controls only keep the engine, fuel and derived
            // telemetry alive; the kinematic path below replaces the integrated
            // state every step, so the autopilot cannot change the altitude.
            playerControls = new Controls(
                Throttle: 1.0,
                GearDown: 0.0,
                Flaps: 0.0,
                Radiator: 0.5,
                Mixture: 0.9);
        }

        if (_demoControls is { } demoControls && !_structuresTest)
        {
            playerControls = demoControls with { Fire = _autoFire || demoControls.Fire };
        }
        else if (_autopilot && !_structuresTest)
        {
            // Hold the spawn heading and the altitude at the first autopilot tick with
            // the gentle bomber autopilot, so screenshots see a level aircraft.
            if (_autopilotAltitude <= 0.0)
            {
                _autopilotAltitude = _sim.State.Position.Z;
            }

            Vec3 ahead;
            AircraftState autopilotState = _sim.State;
            if (_globeFlight is { } globe)
            {
                globe.CopyNavigationState(_sim.State, _globePlayerNavigationState);
                // BomberPilot's simple heading hold takes a local Cartesian target.
                // Preserve the original spawn course, expressed in true bearings.
                double course = _autopilotTrueHeading;
                var (sin, cos) = GlobeGeodesy.SinCos(course);
                _globePlayerNavigationState.Position = new(0, 0, globe.PositionMsl.Height);
                ahead = new Vec3(50_000 * sin, 50_000 * cos, _autopilotAltitude);
                autopilotState = _globePlayerNavigationState;
            }
            else
            {
                double autopilotHeading = _hasScenarioOverride ? _resolvedStartHeadingRad : _spawnHeadingRad;
                ahead = new Vec3(
                    _sim.State.Position.X + 50_000.0 * System.Math.Sin(autopilotHeading),
                    _sim.State.Position.Y + 50_000.0 * System.Math.Cos(autopilotHeading),
                    _autopilotAltitude);
            }
            bool approachAutopilot = _hasScenarioOverride && _scenario.UseApproachGeometry;
            if (approachAutopilot)
            {
                Vec3 fwd = _sim.State.Orientation.Rotate(Vec3.UnitX);
                Vec3 right = _sim.State.Orientation.Rotate(Vec3.UnitY);
                Vec3 omega = _sim.State.AngularVelocityBody;
                double bank = System.Math.Asin(System.Math.Clamp(-right.Z, -1.0, 1.0));
                double pitch = System.Math.Asin(System.Math.Clamp(fwd.Z, -1.0, 1.0));
                double runFwdE = System.Math.Sin(_resolvedStartHeadingRad);
                double runFwdN = System.Math.Cos(_resolvedStartHeadingRad);
                double de = _sim.State.Position.X - _resolvedStartEast;
                double dn = _sim.State.Position.Y - _resolvedStartNorth;
                double along = de * runFwdE + dn * runFwdN;
                double crossTrack = de * runFwdN - dn * runFwdE;
                double desiredHeading = _resolvedStartHeadingRad - System.Math.Clamp(crossTrack * 0.0025, -0.18, 0.18);
                double hdgErr = desiredHeading - System.Math.Atan2(fwd.X, fwd.Y);
                while (hdgErr > System.Math.PI) hdgErr -= 2.0 * System.Math.PI;
                while (hdgErr < -System.Math.PI) hdgErr += 2.0 * System.Math.PI;
                double glideslopeSlope = SingleMissionScenarioModel.ApproachAltitudeAglMeters
                    / SingleMissionScenarioModel.ApproachDistanceMeters;
                double targetAlt = _autopilotAltitude - System.Math.Max(0.0, along) * glideslopeSlope;
                double altErr = targetAlt - _sim.State.Position.Z;
                double targetPitchRad = System.Math.Clamp(-0.045 + altErr * 0.0025, -0.12, 0.06);
                double targetBankRad = System.Math.Clamp(hdgErr * 1.8, -0.18, 0.18);
                playerControls = playerControls with
                {
                    Elevator = System.Math.Clamp((targetPitchRad - pitch) * 3.5 - omega.Y * 0.9, -1.0, 1.0),
                    Aileron = System.Math.Clamp((targetBankRad - bank) * 5.0 - omega.X * 0.9, -1.0, 1.0),
                    Rudder = System.Math.Clamp(hdgErr * 3.0 - omega.Z * 0.6, -1.0, 1.0),
                    Throttle = System.Math.Clamp(_throttle + (50.0 - _sim.Telemetry.SpeedMs) * 0.03, 0.20, 0.75),
                    GearDown = _gearTarget,
                    Flaps = _flapTarget,
                    Fire = false,
                };
            }
            else
            {
                Controls level = _levelPilot.Compute(autopilotState, ahead, _throttle, PhysicsDt);
                playerControls = playerControls with
                {
                    Elevator = level.Elevator,
                    Aileron = level.Aileron,
                    Rudder = level.Rudder,
                    Throttle = level.Throttle,
                    GearDown = 0.0,
                    Flaps = 0.0,
                    Fire = false,
                };
            }
        }

        if (_demoAudioSequence is { } audioSeq && !_structuresTest)
        {
            playerControls = ApplyDemoAudioSequenceControls(audioSeq, playerControls, delta);
        }

        if (!_cockpitImpulseSuppressed
            && _demoCockpitImpulseMode == CockpitCameraImpulseDemoMode.Recoil
            && _tick >= 120)
        {
            playerControls = playerControls with { Fire = true };
        }

        if (_obstacles is StructureObstacleField obstacleField)
        {
            obstacleField.DrainPrewarmed();
            if (_globeFlight is { } globeFlight
                && globeFlight.TryIntegrationLocalToObstacleSpace(
                    Vec3.Zero, out Vec3 obsPos, out double scale))
            {
                double radius = scale > 1.0 ? Math.Min(3000.0 * scale, 5000.0) : 3000.0;
                obstacleField.QueuePrewarm(obsPos.X, obsPos.Y, radius);
            }
            else
            {
                obstacleField.QueuePrewarm(_sim.State.Position.X, _sim.State.Position.Y, 3000.0);
            }
        }
        else if (_obstacles is FrameProjectedObstacleField projectedField)
        {
            projectedField.DrainPrewarmed();
            projectedField.QueuePrewarm(
                _globeFlight is not null ? Vec3.Zero : _sim.State.Position,
                3000.0);
        }

        // The takeoff golden is a fixed input trace, not a frame-time test.
        // Godot normally calls _PhysicsProcess once per fixed tick, but feeding the
        // variable callback delta through an accumulator also permits stale controls
        // when it catches up more than one step. Keep the test at exactly one step.
        bool forceSingleStep = _headlessFastForward || _takeoffTest || _strikeTest || _gunnerTest || _destructionTest;
        _stepClock.BeginFrame(delta, PhysicsDt, forceSingleStep);
        int steps = 0;

        // Weather (spec 0012 step 7): sample the preset wind/turbulence at each
        // aircraft's height above the terrain once per frame (the field varies over
        // minutes, so per-frame is ample) and feed the air-relative airflow. Calm (the
        // default) leaves wind and turbulence at zero, so the pre-spec path is
        // byte-identical. In --globe mode, weather is sampled per tick inside the step
        // loop in each aircraft's local-level tangent frame (GlobeFlight.Axes).
        if (!_globe)
        {
            ApplyWeather(_sim);
            foreach (Enemy enemy in _enemies)
            {
                ApplyWeather(enemy.Sim);
            }

            foreach (Bomber bomber in _bombers)
            {
                ApplyWeather(bomber.Sim);
            }

            foreach (Wingman wingman in _wingmen)
            {
                ApplyWeather(wingman.Sim);
            }
        }

        if (_perfBox)
        {
            _perfBoxSimStart = Stopwatch.GetTimestamp();
        }

        BeginRenderPoseTick();
        while (steps < 8 && _stepClock.TryTakeStep(PhysicsDt))
        {
            if (_sessionDestructionState is not null)
            {
                if (_sessionDamageResolver is not null)
                {
                    _sessionDamageResolver.CurrentTick = (uint)_tick;
                }
                _sessionDestructionState.StepFire((uint)_tick);
            }

            if (_structuresTest)
            {
                AdvanceStructuresTest(PhysicsDt);
                _tick++;
                steps++;
                continue;
            }

            if (_replaying && _replayData is not null)
            {
                int frameIndex = _replayIndex;
                Controls frame = frameIndex < _replayData.Frames.Length
                    ? _replayData.Frames[frameIndex]
                    : Controls.Neutral;
                _replayIndex++;
                if (_replayData.EngineFrames is { } engineFrames
                    && frameIndex < engineFrames.Length)
                {
                    EngineControlFrame[] engines = engineFrames[frameIndex];
                    for (int e = 0; e < engines.Length; e++)
                    {
                        _sim.SetEngineThrottle(e, engines[e].Throttle);
                        _sim.SetEngineMixture(e, engines[e].Mixture);
                        _sim.SetEngineFeathered(e, engines[e].Feathered);
                        _sim.SetEngineFailed(e, engines[e].Failed);
                    }
                }
                else
                {
                    _sim.ClearEngineControls();
                }

                _throttle = frame.Throttle;
                _brake = frame.Brake;
                _brakeLeft = frame.BrakeLeft;
                _brakeRight = frame.BrakeRight;
                _fire = frame.Fire;
                playerControls = frame;
                if (_globeFlight is { } replayFlight && _replayData.GlobeInputs is { } inputs)
                {
                    if (frameIndex >= inputs.Length)
                        break;
                    _sim.WindVelocityEnu = inputs[frameIndex].Wind;
                    _sim.TurbulenceIntensity = inputs[frameIndex].Turbulence;
                    replayFlight.Step(_sim, frame, PhysicsDt);
                    _storeVisual.CaptureGlobeDetonations(_sim, _renderOrigin);
                    if (_verifyGlobeReplay)
                        AccumulateReplayHash(replayFlight, frameIndex + 1, inputs.Length);
                }
                else
                    _sim.Step(frame, PhysicsDt);
                _tick++;
                steps++;
                continue;
            }

            if (_takeoffPilot is not null)
            {
                playerControls = _takeoffPilot.Compute(
                    _sim.State, _sim.Telemetry, PhysicsDt);
            }

            if (_globe)
            {
                ApplyWeather(_sim, _globeFlight);
            }

            if (_recordPath is not null && _recordInitial is not null)
            {
                _recordFrames.Add(playerControls);
                if (_recordGlobe is not null)
                    _recordGlobeInputs.Add(new(_sim.WindVelocityEnu, _sim.TurbulenceIntensity));
                else if (_sim.EngineCount > 1)
                {
                    var engineFrame = new EngineControlFrame[_sim.EngineCount];
                    for (int e = 0; e < engineFrame.Length; e++)
                    {
                        engineFrame[e] = new EngineControlFrame(
                            playerControls.Throttle,
                            playerControls.Mixture,
                            _sim.EngineFeatheredAt(e),
                            _sim.EngineFailedAt(e));
                    }

                    _recordEngineFrames.Add(engineFrame);
                }
            }

            PublishCombatTarget(_playerTarget, _sim.State, _globeFlight);
            foreach (Enemy enemy in _enemies)
            {
                PublishCombatTarget(enemy.Target, enemy.Sim.State, enemy.Globe);
            }

            bool flatFormationTick = !_globe || _gunnerGlobeFlatPhysics;
            if (_bomberFormation is not null
                && (flatFormationTick || _tick % GlobeNavigation.FormationControlTicks == 0))
            {
                if (_formationTest && _tick == 120 * 240)
                {
                    DestroyFormationLeader();
                }

                for (int i = 0; i < _bombers.Count; i++)
                {
                    Bomber bomber = _bombers[i];
                    if (bomber.Globe is { } bomberFlight && !_gunnerGlobeFlatPhysics)
                        bomberFlight.CopyNavigationState(bomber.Sim.State, _bomberStates[i]);
                    else
                        _bomberStates[i] = bomber.Sim.State;
                    _bomberDestroyed[i] = _bombers[i].Sim.Destroyed;
                }

                _bomberFormation.Compute(
                    _bomberStates,
                    _bomberDestroyed,
                    _bomberControls,
                    flatFormationTick
                        ? PhysicsDt
                        : PhysicsDt * GlobeNavigation.FormationControlTicks);
            }

            int bomberIndex = 0;
            foreach (Bomber bomber in _bombers)
            {
                PublishCombatTarget(bomber.Target, bomber.Sim.State, bomber.Globe);
            }

            foreach (Enemy enemy in _enemies)
            {
                if (_globe)
                {
                    ApplyWeather(enemy.Sim, enemy.Globe);
                }

                enemy.Sim.Damage.SetComponents(
                    enemy.Target.EngineDamage,
                    enemy.Target.ControlDamage,
                    enemy.Target.FuelDamage);
                enemy.Sim.Damage.SetEngineComponents(enemy.Target.EngineDamageByEngine);
                Controls aiControls = enemy.Sim.Destroyed
                    ? new Controls(GearDown: 0.0, Mixture: 0.9)
                    : enemy.Pilot.Compute(enemy.Sim.State, _sim.State, PhysicsDt,
                        enemy.Globe?.GridDirectionTo(_playerTarget.Position),
                        enemy.Sim.Telemetry.LoadFactorG);
                double enemyHealthBefore = enemy.Sim.Health;
                if (enemy.Globe is { } enemyFlight)
                    enemyFlight.Step(enemy.Sim, aiControls, PhysicsDt);
                else
                    enemy.Sim.Step(aiControls, PhysicsDt);
                SyncTargetHealthAfterStep(enemy.Sim, enemy.Target, enemyHealthBefore);
                if (enemy.Globe is { } movedEnemy)
                    movedEnemy.PublishTarget(enemy.Target);
                else
                    enemy.Target.Position = enemy.Sim.State.Position;
            }

            foreach (Bomber bomber in _bombers)
            {
                if (_globe)
                {
                    ApplyWeather(bomber.Sim, bomber.Globe);
                }

                bomber.Sim.Damage.SetComponents(
                    bomber.Target.EngineDamage,
                    bomber.Target.ControlDamage,
                    bomber.Target.FuelDamage);
                bomber.Sim.Damage.SetEngineComponents(bomber.Target.EngineDamageByEngine);
                Controls bomberControls = bomber.Sim.Destroyed
                    ? new Controls(GearDown: 0.0, Mixture: 0.9)
                    : _bomberFormation is not null
                        ? _bomberControls[bomberIndex]
                        : bomber.Pilot.Compute(
                            bomber.Sim.State, bomber.Waypoint, PhysicsDt,
                            bomber.Globe?.GridNavigationTo(GlobeNavigation.Decode(bomber.Waypoint)));
                double bomberHealthBefore = bomber.Sim.Health;
                if (bomber.Globe is { } bomberFlight)
                    bomberFlight.Step(bomber.Sim, bomberControls, PhysicsDt);
                else
                    bomber.Sim.Step(bomberControls, PhysicsDt);
                SyncTargetHealthAfterStep(bomber.Sim, bomber.Target, bomberHealthBefore);
                PublishCombatTarget(bomber.Target, bomber.Sim.State, bomber.Globe);
                bomberIndex++;
            }

            foreach (Wingman wingman in _wingmen)
            {
                if (_globe)
                {
                    ApplyWeather(wingman.Sim, wingman.Globe);
                }

                Controls wingControls;
                if (wingman.Sim.Destroyed)
                {
                    wingControls = new Controls(GearDown: 0.0, Mixture: 0.9);
                }
                else if (_wingmenTrail && _enemies.Count == 0 && _bombers.Count == 0)
                {
                    Vec3 playerFwd = _sim.State.Orientation.Rotate(Vec3.UnitX);
                    Vec3 playerRight = _sim.State.Orientation.Rotate(Vec3.UnitY);
                    _wingmanTrailTarget.Position = _sim.State.Position
                        - playerFwd * 24.0
                        + playerRight * (wingman.Side * 6.5)
                        + new Vec3(0.0, 0.0, 2.2);
                    _wingmanTrailTarget.VelocityEnu = _sim.State.VelocityEnu;
                    _wingmanTrailTarget.Orientation = _sim.State.Orientation;
                    wingControls = wingman.Pilot.Compute(wingman.Sim.State, _wingmanTrailTarget, PhysicsDt);
                    wingControls = wingControls with { Fire = false, GearDown = 0.0, Flaps = 0.0 };
                }
                else
                {
                    var (target, targetEcef) = NearestEnemyState(wingman);
                    wingControls = wingman.Pilot.Compute(wingman.Sim.State, target, PhysicsDt,
                        wingman.Globe?.GridDirectionTo(targetEcef));
                }
                if (wingman.Globe is { } wingmanFlight)
                    wingmanFlight.Step(wingman.Sim, wingControls, PhysicsDt);
                else
                    wingman.Sim.Step(wingControls, PhysicsDt);
            }

            _sim.Damage.SetComponents(
                _playerTarget.EngineDamage,
                _playerTarget.ControlDamage,
                _playerTarget.FuelDamage);
            _sim.Damage.SetEngineComponents(_playerTarget.EngineDamageByEngine);
            _takeoffObstacles?.Reset();
            if (_scriptedReleaseTicks.Length > 0)
            {
                bool triggerRelease = false;
                for (int r = 0; r < _scriptedReleaseTicks.Length; r++)
                {
                    int releaseTick = _scriptedReleaseTicks[r];
                    if (_tick >= releaseTick && _tick < releaseTick + 2)
                    {
                        triggerRelease = true;
                        break;
                    }
                }
                _release = triggerRelease;
                playerControls = playerControls with { Release = triggerRelease };
            }
            // Store HUD remaining: apply the release/jettison edges once per press so the
            // per-kind counts stay in step with the StoreSystem (which edge-triggers too).
            // This runs here (not in ReadControls) so a scripted release (strike test) and a
            // keyboard release both update the HUD in lockstep with the sim step.
            if (_release && !_prevReleaseKey)
            {
                _storeHud.ApplyRelease();
            }

            if (_jettison && !_prevJettisonKey)
            {
                _storeHud.Clear();
            }

            _prevReleaseKey = _release;
            _prevJettisonKey = _jettison;
            double playerHealthBefore = _sim.Health;
            if (_globeFlight is { } globeFlight)
            {
                globeFlight.Step(_sim, playerControls, PhysicsDt);
                if (_recordGlobe is not null && _globeReplayCheckTicks > 0)
                    AccumulateReplayHash(globeFlight, _recordFrames.Count, _globeReplayCheckTicks);
            }
            else
                _sim.Step(playerControls, PhysicsDt);
            if (_strikeTest)
            {
                // Detonation events are per-step; accumulate them for the report.
                int detonations = _sim.Stores.DetonationCount;
                for (int i = 0; i < detonations; i++)
                {
                    _strikeDetonations.Add(CombatGridPosition(_sim.Stores.DetonationAt(i).Position));
                }

                // Schedule the detonation/aftermath shots off the first detonation tick.
                if (detonations > 0 && _strikeDetonationTick < 0)
                {
                    _strikeDetonationTick = _tick;
                    if (_strikeShotsDir is not null)
                    {
                        // detonation.jpg 0.1 s after impact, while the 0.15 s flash is
                        // still bright and the dust fountain has started; aftermath.jpg
                        // 5 s later (smoke column, wrecks).
                        ScheduleStrikeShot(StrikeShotKind.Detonation, _strikeDetonationTick + 24);
                        int aftermath = _strikeDetonationTick + 1200;
                        ScheduleStrikeShot(StrikeShotKind.Aftermath, aftermath);
                        int lastShot = aftermath;
                        if (_strikeSmokeShots)
                        {
                            // closeup.jpg 4.5 s after impact (~58 m from cluster); fading.jpg 11.5 s
                            // after impact once emission has ended and the column is dissipating.
                            int closeup = _strikeDetonationTick + 1080;
                            int fading = _strikeDetonationTick + 2760;
                            ScheduleStrikeShot(StrikeShotKind.Closeup, closeup);
                            ScheduleStrikeShot(StrikeShotKind.Fading, fading);
                            lastShot = fading;
                        }
                        if (lastShot + 60 > _strikeReportTick)
                        {
                            _strikeReportTick = lastShot + 60;
                        }
                    }
                }
            }
            if (_globe)
                _storeVisual.CaptureGlobeDetonations(_sim, _renderOrigin);
            if (_camFixedTrackBombs && _sim.Stores.DetonationCount > 0)
            {
                for (int i = 0; i < _sim.Stores.DetonationCount; i++)
                {
                    _camFixedImpactSum += _sim.Stores.DetonationAt(i).Position;
                    _camFixedImpactCount++;
                }
            }
            if (_destructionTest && _sim.Stores.DetonationCount > 0)
            {
                for (int i = 0; i < _sim.Stores.DetonationCount; i++)
                {
                    DetonationEvent det = _sim.Stores.DetonationAt(i);
                    _destructionTestDetonations.Add((det.Position, det.Radius, det.ExplosiveKg, (uint)_tick));
                }
                if (!_destructionTestDetonated)
                {
                    _destructionTestDetonated = true;
                    _destructionTestPostDetTicks = 0;
                }
            }
            SyncTargetHealthAfterStep(_sim, _playerTarget, playerHealthBefore);

            // Defensive gunners (spec 0011 S2b): step every mount after all aircraft have
            // moved, using the same target-snapshot timing in both worlds. The player's
            // target pose stays at the start of the tick even though its aircraft has moved.
            StepGunners(PhysicsDt);

            _tick++;
            if (_gunnerParityTrace && _tick % 240 == 0)
                TraceGunnerEncounter();
            if (_gunnerGlobeGate && _tick == GunnerFirstPassTick)
                ReportGunnerGlobeGate();
            if (_gunnerFineTrace)
                TraceGunnerFine(_tick);
            if (_formationTest)
            {
                UpdateFormationTestMetrics();
            }

            if (_takeoffTrace && (_tick % _takeoffTraceEvery) == 0)
            {
                TraceTakeoffTick(playerControls, delta, steps);
            }
            steps++;
            if (_recordGlobe is not null && _globeReplayCheckTicks > 0
                && _recordFrames.Count >= _globeReplayCheckTicks)
                return;
        }

        if (_perfBox)
        {
            // Accumulate the fixed-step cost for the per-second [perf-box] line. The
            // stopwatch is only read in the measurement scene, so the normal path is
            // untouched (no extra timestamp calls).
            double simMs = (Stopwatch.GetTimestamp() - _perfBoxSimStart) * 1000.0 / Stopwatch.Frequency;
            _perfBoxSimSumMs += simMs;
            _perfBoxSimSteps += steps;
        }

        long poseStart = PerfTrace.GlobeStages ? Stopwatch.GetTimestamp() : 0;
        if (updateVisuals || _globe)
        {
            UpdateRenderOrigin();
        }
        _lastPlayerControls = playerControls;

        if (updateVisuals)
        {
            EndRenderPoseTick();
            Transform3D playerXform = SimBridge.ToGodot(
                _viewOrientation, _viewPosition, _renderOrigin);
            _aircraft.GlobalTransform = playerXform;
            if (PerfTrace.GlobeStages)
                PerfTrace.AddPose(Stopwatch.GetElapsedTime(poseStart).TotalMilliseconds);
            double relHumidity;
            double? ambientTempK = null;
            double tempOffsetC = _weatherPreset?.SurfaceTemperatureOffsetC ?? 0.0;
            if (_weatherPreset is not null && _weatherPreset.HasRegions)
            {
                WeatherSample wxSample = WeatherPresetDiscovery.SampleAtObserver(
                    _weatherPreset, _sim, _ground, _heightmap.Meta.Origin, _tick * PhysicsDt, _globeFlight);
                relHumidity = _humidityOverride >= 0.0
                    ? _humidityOverride
                    : FleetContrailModel.EstimateHumidity(in wxSample, _weatherPreset.Name);
                ambientTempK = wxSample.TemperatureK;
            }
            else
            {
                relHumidity = _humidityOverride >= 0.0
                    ? _humidityOverride
                    : FleetContrailModel.EstimateHumidity(_weatherPreset);
            }
            _fleetContrails?.BeginFrame(
                delta, _renderOrigin, relHumidity, ambientTempK, tempOffsetC, _sun);
            _aircraft.UpdateFrom(_sim, delta, playerControls,
                _globeFlight is { } navigationFlight ? navigationFlight.TrueHeading / GlobeGeodesy.Degrees : null,
                _playerTarget,
                relHumidity);
            _fleetContrails?.UpdateAircraft(_sim, _aircraft, _renderOrigin, playerXform);
            _aircraft.UpdateGroundContact(_ground, _renderOrigin, _sim.State.Position, _sim.GearPosition);
            UpdateStrikeTrucks();
            _storeVisual.Update(
                _sim, _aircraft.GlobalTransform, _renderOrigin, delta,
                _storeHud.StationRemaining);
            if (AircraftVisual.UsesShowcaseCombatFx(_definition.Id))
            {
                _playerSmoke.Update(0.0, 0.0);
            }
            else
            {
                _playerSmoke.Update(_sim.Damage.Smoke, _sim.Damage.Fire);
            }
            foreach (Enemy enemy in _enemies)
            {
                if (AircraftVisual.UsesShowcaseCombatFx(enemy.Sim.Definition.Id))
                {
                    enemy.Smoke.Update(0.0, 0.0);
                }
                else
                {
                    enemy.Smoke.Update(enemy.Sim.Damage.Smoke, enemy.Sim.Damage.Fire);
                }
                Transform3D enemyXform = AiRenderTransform(enemy.Sim, ref enemy.Pose);
                enemy.Visual.GlobalTransform = enemyXform;
                enemy.Visual.UpdateFrom(enemy.Sim, delta, damageTarget: enemy.Target, relativeHumidity: relHumidity);
                _fleetContrails?.UpdateAircraft(enemy.Sim, enemy.Visual, _renderOrigin, enemyXform);
                enemy.Visual.Visible = !enemy.Sim.Destroyed
                    || enemy.Sim.State.Position.Z > _heightmap.HeightAt(
                        enemy.Sim.State.Position.X, enemy.Sim.State.Position.Y) + 2.0;
                enemy.Visual.UpdateGroundContact(
                    _ground, _renderOrigin, enemy.Sim.State.Position, enemy.Sim.GearPosition);
                if (enemy.Sim.Destroyed)
                {
                    enemy.Down = true;
                }
            }

            foreach (Bomber bomber in _bombers)
            {
                if (AircraftVisual.UsesShowcaseCombatFx(bomber.Sim.Definition.Id))
                {
                    bomber.Smoke.Update(0.0, 0.0);
                }
                else
                {
                    bomber.Smoke.Update(bomber.Sim.Damage.Smoke, bomber.Sim.Damage.Fire);
                }
                Transform3D bomberXform = AiRenderTransform(bomber.Sim, ref bomber.Pose);
                bomber.Visual.GlobalTransform = bomberXform;
                bomber.Visual.UpdateFrom(bomber.Sim, delta, damageTarget: bomber.Target, relativeHumidity: relHumidity);
                _fleetContrails?.UpdateAircraft(bomber.Sim, bomber.Visual, _renderOrigin, bomberXform);
                bomber.Visual.Visible = !bomber.Sim.Destroyed
                    || bomber.Sim.State.Position.Z > _heightmap.HeightAt(
                        bomber.Sim.State.Position.X, bomber.Sim.State.Position.Y) + 2.0;
                bomber.Visual.UpdateGroundContact(
                    _ground, _renderOrigin, bomber.Sim.State.Position, bomber.Sim.GearPosition);
                if (bomber.Sim.Destroyed)
                {
                    bomber.Down = true;
                }
            }

            foreach (Wingman wingman in _wingmen)
            {
                if (AircraftVisual.UsesShowcaseCombatFx(wingman.Sim.Definition.Id))
                {
                    wingman.Smoke.Update(0.0, 0.0);
                }
                else
                {
                    wingman.Smoke.Update(wingman.Sim.Damage.Smoke, wingman.Sim.Damage.Fire);
                }
                Transform3D wingmanXform = AiRenderTransform(wingman.Sim, ref wingman.Pose);
                wingman.Visual.GlobalTransform = wingmanXform;
                wingman.Visual.UpdateFrom(wingman.Sim, delta, relativeHumidity: relHumidity);
                _fleetContrails?.UpdateAircraft(wingman.Sim, wingman.Visual, _renderOrigin, wingmanXform);
                wingman.Visual.Visible = !wingman.Sim.Destroyed
                    || wingman.Sim.State.Position.Z > _heightmap.HeightAt(
                        wingman.Sim.State.Position.X, wingman.Sim.State.Position.Y) + 2.0;
                wingman.Visual.UpdateGroundContact(
                    _ground, _renderOrigin, wingman.Sim.State.Position, wingman.Sim.GearPosition);
            }
            _fleetContrails?.EndFrame();
        }
        else
        {
            foreach (Enemy enemy in _enemies)
            {
                if (enemy.Sim.Destroyed)
                {
                    enemy.Down = true;
                }
            }

            foreach (Bomber bomber in _bombers)
            {
                if (bomber.Sim.Destroyed)
                {
                    bomber.Down = true;
                }
            }
        }
        if (_sim.Crashed && !_structureCrashLogged)
        {
            _structureCrashLogged = true;
            double ground = _ground.HeightAt(_sim.State.Position.X, _sim.State.Position.Y);
            string cause = AircraftSimulator.CrashCauseLabel(_sim.CrashCause);
            GD.Print($"[crash] {cause} impact east={_sim.State.Position.X:F1} "
                     + $"north={_sim.State.Position.Y:F1} "
                     + $"altitude={_sim.State.Position.Z:F1} "
                     + $"agl={_sim.State.Position.Z - ground:F1} "
                     + $"speed={_sim.Telemetry.SpeedMs:F1}");
        }

        if (updateVisuals)
        {
            _hud.Visible = HudMessagePolicy.ShouldShowLegacyTelemetryText(_hudVisible, _debugHudTextVisible);
            _keyLegend.Visible = _hudVisible;
            if (!_hudVisible)
            {
                _message.Visible = false;
                _compassPanel.Visible = false;
                _enginePanel.Visible = false;
                _telemetryGraphPanel.Visible = false;
                _visualCaptionsPanel.Visible = false;
                if (_kneeboardPanel is not null)
                {
                    _kneeboardPanel.Visible = false;
                }
                if (_cinemaCameraBadge is not null)
                {
                    _cinemaCameraBadge.Visible = false;
                }
            }
            _viewRange.Tick(delta);
            if (_renderOrigin.Globe is { } rangeGlobe)
            {
                _clouds?.SetOuterRange(
                    rangeGlobe, _renderOrigin.East, _renderOrigin.North, _viewRange.OuterMeters);
            }

            if (_headlessFastForward)
            {
                UpdateWorldStreamerFocus();
            }

            UpdateFlakAndSearchlightFx(delta);

            poseStart = PerfTrace.GlobeStages ? Stopwatch.GetTimestamp() : 0;
            UpdateCamera(delta);
            if (PerfTrace.GlobeStages)
                PerfTrace.AddPose(Stopwatch.GetElapsedTime(poseStart).TotalMilliseconds);

            _weatherVisual?.Update(
                _weatherPreset, _sim, _ground, _heightmap.Meta.Origin, _globeFlight,
                _weatherSessionSeed, _tick * PhysicsDt, delta, _camera,
                _cameraMode == CameraMode.Cockpit && _audioFlybyCamEnu is null,
                _aircraft.CanopyOpenFraction);

            if (_pilotGVisionOverlay is not null)
            {
                double normalG = _demoGLoadOverride ?? _sim.Telemetry.LoadFactorG;
                bool inCockpit = _cameraMode == CameraMode.Cockpit && _audioFlybyCamEnu is null;
                _pilotGVisionOverlay.Step(normalG, delta, inCockpit);
            }

            if (_sortieDebriefPanel is not null && !GetTree().Paused && !_replaying)
            {
                UpdateSortieDebrief(delta);
            }

            if (_demoStrafeImpactsMode is not null && !ShouldSuppressDemoStrafeImpacts())
            {
                UpdateDemoStrafeImpacts();
            }

            UpdateAudioFromScene(delta);
        }
        _sessionPersistence?.Tick(delta, (uint)_tick, _tick * PhysicsDt);

        if (_audio.RecordingCompleted)
        {
            GetTree().Quit(0);
            return;
        }

        if (_takeoffTest)
        {
            double agl = _globeFlight?.HeightAboveGround ?? (_sim.State.Position.Z
                - _ground.HeightAt(_sim.State.Position.X, _sim.State.Position.Y));
            int seconds = _tick / 240;
            if (!_takeoffLiftOffReported && _takeoffPilot is { } pilot)
            {
                TrackTakeoffLiftOff(pilot.RotateSpeedMs);
            }

            if (_tick % 240 == 0)
            {
                GD.Print($"[takeoff] t={seconds}s speed={_sim.Telemetry.SpeedMs:F1} " +
                         $"east={_sim.State.Position.X:F0} north={_sim.State.Position.Y:F0} " +
                         $"agl={agl:F1} health={_sim.Health:F0} " +
                         $"ground={_sim.Telemetry.OnGround}");
            }

            // A terrain step can toss a slow aircraft above 15 m without a takeoff.
            if (!_sim.Telemetry.OnGround && agl > 15.0
                && _sim.Telemetry.SpeedMs >= _takeoffPilot!.RotateSpeedMs
                && _sim.State.VelocityEnu.Z > 0.0)
            {
                GD.Print($"[takeoff] success at {_sim.State.Position.Y - (Airfield.SouthThreshold + 120.0):F0} m " +
                         $"({seconds}s, {_sim.Telemetry.SpeedMs:F1} m/s)");
                GD.Print($"[takeoff] control max-bank={_takeoffPilot.MaximumBankRad / DeterministicMath.DegToRad:F2} deg "
                    + $"max-heading-error={_takeoffPilot.MaximumHeadingErrorRad / DeterministicMath.DegToRad:F2} deg");
                GD.Print($"[takeoff] finish tick={_tick} hash={_sim.State.StateHash():X16}");
                if (_globeFlight is { } flight)
                    GD.Print(FormattableString.Invariant(
                        $"[globe-takeoff] runway={GlobePhase2.NormandyRunway} datum={GlobeDatum.PayloadHash} distance={flight.GroundTrackMetres:F3}m tick={_tick} hash={flight.StateHash(_sim.State):X16} reanchors={flight.Reanchors} maxRoundTrip={flight.MaxRebaseError * 1000:F6}mm"));
                _quitAfterInit = true;
                GetTree().Quit();
            }
            else if (_sim.Crashed)
            {
                GD.Print($"[takeoff] fail: crashed ({AircraftSimulator.CrashCauseLabel(_sim.CrashCause)}) at {seconds}s");
                _quitAfterInit = true;
                GetTree().Quit();
            }
            else if (_sim.Telemetry.OnGround
                && _sim.State.Position.Y > Airfield.SouthThreshold + Airfield.LengthMeters + 150.0)
            {
                GD.Print("[takeoff] fail: overran the runway");
                _quitAfterInit = true;
                GetTree().Quit();
            }
            else if (seconds > 45)
            {
                GD.Print($"[takeoff] fail: still on the ground after 45 s; "
                    + $"max-bank={_takeoffPilot!.MaximumBankRad / DeterministicMath.DegToRad:F2} deg "
                    + $"max-heading-error={_takeoffPilot.MaximumHeadingErrorRad / DeterministicMath.DegToRad:F2} deg");
                _quitAfterInit = true;
                GetTree().Quit();
            }
        }

        if (_sim.Destroyed && !_playerDown && !_traversalTest)
        {
            _playerDown = true;
            _downTimer = 0.0;
        }

        if (_mission is not null)
        {
            UpdateMission(delta);
        }

        if (_missionTest)
        {
            RunMissionTest();
        }

        if (_destructionTest && !_destructionTestDone)
        {
            if (_destructionTestDetonated && _sim.Stores.FallingCount == 0)
            {
                _destructionTestPostDetTicks++;
                StructureStreamer.DestructionRenderDiagnostics diag = _structures.GetDestructionDiagnostics();
                if ((_destructionTestPostDetTicks >= 60
                     && diag.DirtyCellQueue == 0
                     && diag.DirtyBlockQueue == 0
                     && diag.ResidentCellsWithOverlays > 0
                     && diag.ResidentBlocksWithMask > 0)
                    || _tick >= 240 * 15)
                {
                    VerifyAndQuitDestructionTest();
                }
            }
            else if (_tick >= 240 * 15)
            {
                _destructionTestDone = true;
                GD.PushError("[destruction-test] FAIL: timed out waiting for bomb detonation over Caen.");
                _quitAfterInit = true;
                GetTree().Quit(1);
                return;
            }
        }

        if (_playerDown)
        {
            _downTimer += delta;
            if (_downTimer > 5.0 && _mission is null)
            {
                ResetFlight();
                return;
            }
        }

        if (!_sim.State.IsFinite)
        {
            GD.PushError("Simulation diverged; resetting.");
            ResetFlight();
        }
    }

    /// <summary>
    /// One JSONL sample per second when <c>--telemetry</c> is set. The fields are the
    /// numbers the CI budget checker and nightly runs care about: frame time, hitches,
    /// resident terrain/OSM memory and the current flight state.
    /// </summary>
    private double GcPauseSinceLastSample()
    {
        TimeSpan total = GC.GetTotalPauseDuration();
        double pause = (total - _telemetryGcPause).TotalMilliseconds;
        _telemetryGcPause = total;
        return pause;
    }

    /// <summary>
    /// Starts the per-sample deltas at the end of loading, so the first sample does
    /// not report JIT/startup allocations and collections as if they happened in the
    /// first second of flight.
    /// </summary>
    private void ResetTelemetryCounters()
    {
        _telemetryGcPause = GC.GetTotalPauseDuration();
        _telemetryAllocatedBytes = GC.GetTotalAllocatedBytes(true);
        _telemetryGen0 = GC.CollectionCount(0);
        _telemetryGen1 = GC.CollectionCount(1);
        _telemetryGen2 = GC.CollectionCount(2);
        _telemetryTimer = 0.0;
    }

    /// <summary>
    /// Process-wide managed allocation and collection counts since the previous
    /// sample. The allocation rate is what drives the gen0/gen1 pauses that
    /// <c>gcPauseMs</c> records; keeping both in one place makes the audit
    /// self-checking (spec 0009 remaining work 8).
    /// </summary>
    private (double AllocMb, int Gen0, int Gen1, int Gen2) AllocationSinceLastSample()
    {
        long allocated = GC.GetTotalAllocatedBytes(true);
        double megabytes = (allocated - _telemetryAllocatedBytes) / 1048576.0;
        _telemetryAllocatedBytes = allocated;
        int gen0 = GC.CollectionCount(0);
        int gen1 = GC.CollectionCount(1);
        int gen2 = GC.CollectionCount(2);
        int delta0 = gen0 - _telemetryGen0;
        int delta1 = gen1 - _telemetryGen1;
        int delta2 = gen2 - _telemetryGen2;
        _telemetryGen0 = gen0;
        _telemetryGen1 = gen1;
        _telemetryGen2 = gen2;
        return (megabytes, delta0, delta1, delta2);
    }

    private void EmitTelemetry(double delta)
    {
        if (!_telemetryEnabled)
        {
            return;
        }

        _telemetryTimer += delta;
        if (_telemetryTimer < 1.0)
        {
            return;
        }

        _telemetryTimer = 0.0;
        (double allocMb, int gen0, int gen1, int gen2) = AllocationSinceLastSample();
        double gcPauseMs = GcPauseSinceLastSample();
        double detailMb = _patchManager?.ResidentDetailMegabytes ?? 0.0;
        double patchMb = _patchManager?.ResidentHeightmapMegabytes ?? 0.0;
        double osmMb = _osm?.ResidentMegabytes ?? 0.0;
        double ground = _ground.HeightAt(_sim.State.Position.X, _sim.State.Position.Y);
        var sample = new Dictionary<string, object>
        {
            ["tick"] = _tick,
            ["fps"] = Math.Round(Engine.GetFramesPerSecond(), 1),
            ["frameMs"] = Math.Round(delta * 1000.0, 2),
            ["hitches"] = _terrain.HitchCount,
            ["worstFrameMs"] = Math.Round(_terrain.WorstFrameMilliseconds, 1),
            ["focusWorstMs"] = Math.Round(
                _terrain.WorstFocusUpdateMilliseconds, 1),
            ["detailTiles"] = _patchManager?.ResidentDetailTileCount ?? 0,
            ["detailMb"] = Math.Round(detailMb, 1),
            ["patches"] = _patchManager?.ResidentPatchCount ?? 0,
            ["patchMb"] = Math.Round(patchMb, 1),
            ["osmTiles"] = _osm?.ResidentTiles ?? 0,
            ["osmMb"] = Math.Round(osmMb, 1),
            ["forestTiles"] = _forests?.ResidentTiles ?? 0,
            ["forestNear"] = _forests?.NearInstances ?? 0,
            ["forestMid"] = _forests?.MidInstances ?? 0,
            ["forestPending"] = _forests?.PendingCount ?? 0,
            ["forestMb"] = Math.Round(_forests?.ResidentMegabytes ?? 0.0, 1),
            ["forestBuildWorstMs"] = Math.Round(
                _forests?.WorstBuildMilliseconds ?? 0.0, 2),
            ["forestBuildAvgMs"] = Math.Round(
                _forests?.AverageBuildMilliseconds ?? 0.0, 2),
            ["forestWorkFrames"] = _forests?.WorkFrames ?? 0,
            ["structCells"] = _structures?.ResidentCells ?? 0,
            ["structBlocks"] = _structures?.ResidentBlocks ?? 0,
            ["structInstances"] = _structures?.ResidentInstances ?? 0,
            ["structGeoms"] = _structures?.ResidentGeometryInstances ?? 0,
            ["structTris"] = (_structures?.ResidentTrianglesInstanced ?? 0)
                + (_structures?.ResidentTrianglesBaked ?? 0)
                + (_structures?.ResidentTrianglesNetwork ?? 0),
            ["structTrisInstanced"] = _structures?.ResidentTrianglesInstanced ?? 0,
            ["structTrisBaked"] = _structures?.ResidentTrianglesBaked ?? 0,
            ["structTrisNetwork"] = _structures?.ResidentTrianglesNetwork ?? 0,
            ["structPending"] = _structures?.PendingCount ?? 0,
            ["structMb"] = Math.Round(_structures?.ResidentMegabytes ?? 0.0, 1),
            ["structCommitWorstMs"] = Math.Round(_structures?.WorstCommitMilliseconds ?? 0.0, 2),
            ["structCommitAvgMs"] = Math.Round(
                _structures?.AverageCommitMilliseconds ?? 0.0, 2),
            ["structWorkFrames"] = _structures?.WorkFrames ?? 0,
            // Runtime GC pause time during this sample (all threads stop). Global
            // pauses of 12-25 ms exist even with --no-structures (spec 0009 16c).
            ["gcPauseMs"] = Math.Round(gcPauseMs, 1),
            // Managed allocation rate and collection counts since the previous
            // sample; gc0/gc1/gc2 are deltas, not cumulative counts.
            ["allocMB"] = Math.Round(allocMb, 2),
            ["gc0"] = gen0,
            ["gc1"] = gen1,
            ["gc2"] = gen2,
            ["totalMb"] = Math.Round(detailMb + patchMb + osmMb, 1),
            // Renderer cost, for the aircraft LOD/perf pass (spec 0002 step 5).
            ["drawCalls"] = RenderingServer.GetRenderingInfo(
                RenderingServer.RenderingInfo.TotalDrawCallsInFrame),
            ["primitives"] = RenderingServer.GetRenderingInfo(
                RenderingServer.RenderingInfo.TotalPrimitivesInFrame),
            ["objects"] = RenderingServer.GetRenderingInfo(
                RenderingServer.RenderingInfo.TotalObjectsInFrame),
            ["videoMemMb"] = Math.Round(
                RenderingServer.GetRenderingInfo(
                    RenderingServer.RenderingInfo.VideoMemUsed) / 1048576.0, 1),
            ["textureMemMb"] = Math.Round(
                RenderingServer.GetRenderingInfo(
                    RenderingServer.RenderingInfo.TextureMemUsed) / 1048576.0, 1),
            ["east"] = Math.Round(_sim.State.Position.X, 1),
            ["north"] = Math.Round(_sim.State.Position.Y, 1),
            ["altitude"] = Math.Round(_sim.State.AltitudeMeters, 1),
            ["agl"] = Math.Round(_sim.State.AltitudeMeters - ground, 1),
            // Far terrain / view range (spec 0015).
            ["viewOuterKm"] = Math.Round(_terrain.OuterViewMeters / 1000.0, 1),
            ["farPlaneKm"] = Math.Round(_camera.Far / 1000.0, 1),
            ["farVerts"] = _terrain.FarTerrain?.VertexCount ?? 0,
            ["farTris"] = _terrain.FarTerrain?.TriangleCount ?? 0,
            ["farSampleMs"] = Math.Round(
                _terrain.FarTerrain?.LastSampleMilliseconds ?? 0.0, 1),
            ["farBuildMs"] = Math.Round(
                _terrain.FarTerrain?.LastBuildMilliseconds ?? 0.0, 1),
            ["farMb"] = Math.Round(_terrain.FarTerrain?.ResidentMegabytes ?? 0.0, 2),
            ["farRebuilds"] = _terrain.FarTerrain?.RebuildCount ?? 0,
            ["speedMs"] = Math.Round(_sim.Telemetry.SpeedMs, 1),
        };
        if (_globeFlight is { } flight)
            GlobeTelemetrySample.AddTo(sample, flight, _renderOrigin.Epoch);
        GD.Print("[telemetry] " + JsonSerializer.Serialize(sample));
    }

    private void UpdateWorldStreamerFocus()
    {
        if (_sim is null || _lastFocusUpdateTick == _tick)
        {
            return;
        }

        _lastFocusUpdateTick = _tick;
        _terrain.SetFocus(SimBridge.ToGodot(_sim.State.Position));
        long osmStart = Stopwatch.GetTimestamp();
        _osm.SetFocus(_sim.State.Position.X, _sim.State.Position.Y);
        _forests.SetFocus(_sim.State.Position.X, _sim.State.Position.Y,
            _sim.State.Position.Z);
        _structures.SetFocus(_sim.State.Position.X, _sim.State.Position.Y);
        _structureDamageFx?.SetFocus(_sim.State.Position.X, _sim.State.Position.Y);
        _airfields.SetFocus(_sim.State.Position.X, _sim.State.Position.Y);
        double osmMilliseconds =
            (Stopwatch.GetTimestamp() - osmStart) * 1000.0 / Stopwatch.Frequency;
        if (osmMilliseconds > 16.0)
        {
            GD.Print($"[stream] OSM focus update {osmMilliseconds:0.0} ms");
        }
    }

    public override void _Process(double delta)
    {
        if (_quitAfterInit)
        {
            return;
        }

        RenderPoseWithoutTick();

        // --quit-after <s>: wall-clock quit so a headless probe of a normal sortie
        // ends cleanly (the test flags quit on their own verdict). Default off.
        if (_quitAfterSeconds > 0.0 || _globeProfileFrames is not null)
        {
            double elapsed = delta;
            if (_globeProfileFrames is not null)
            {
                long now = Stopwatch.GetTimestamp();
                elapsed = _globeProfileTimestamp == 0 ? 0 :
                    Stopwatch.GetElapsedTime(_globeProfileTimestamp, now).TotalSeconds;
                _globeProfileTimestamp = now;
            }
            _quitAfterElapsed += elapsed;
            if (_quitAfterElapsed >= 1.0)
            {
                _globeProfileFrames?.Add(elapsed * 1000);
                if (PerfTrace.GlobeStages)
                    PerfTrace.SampleGlobeStages(GetViewport().GetViewportRid());
            }
            if (_quitAfterSeconds > 0 && _quitAfterElapsed >= _quitAfterSeconds)
            {
                PrintGlobeProfile();
                GD.Print($"[quit-after] {_quitAfterElapsed:F1} s elapsed; quitting");
                _mapEditor?.FlushOnExit();
                if (_mapEditorShowcase)
                {
                    _mapEditor?.Model.MarkSaved();
                }
                _sessionPersistence?.FlushAndClose(_tick * PhysicsDt, (uint)_tick, _backupSessionDest);
                _quitAfterInit = true;
                GetTree().Quit();
                return;
            }
        }

        if (_benchmarkMode)
        {
            long now = Stopwatch.GetTimestamp();
            double frameMs = _benchmarkLastTimestamp == 0
                ? delta * 1000.0
                : Stopwatch.GetElapsedTime(_benchmarkLastTimestamp, now).TotalMilliseconds;
            _benchmarkLastTimestamp = now;
            double dtSec = frameMs / 1000.0;
            if (_benchmarkWarmupElapsed < _benchmarkWarmupSeconds)
            {
                _benchmarkWarmupElapsed += dtSec;
            }
            else
            {
                _benchmarkMeasureElapsed += dtSec;
                _benchmarkWindow.RecordFrame(frameMs);
                if (_benchmarkMeasureElapsed >= _benchmarkSeconds || _benchmarkWindow.IsFull)
                {
                    BenchmarkSummary summary = _benchmarkWindow.ComputeSummary();
                    GD.Print(string.Format(
                        CultureInfo.InvariantCulture,
                        "[benchmark] preset={0} frames={1} min_ms={2:F2} mean_ms={3:F2} p50_ms={4:F2} p95_ms={5:F2} p99_ms={6:F2} max_ms={7:F2} fps={8:F1}",
                        GraphicsQualityModel.ToConfigString(GameSettings.GraphicsQuality),
                        summary.FrameCount,
                        summary.MinMs,
                        summary.MeanMs,
                        summary.P50Ms,
                        summary.P95Ms,
                        summary.P99Ms,
                        summary.MaxMs,
                        summary.EffectiveFps));
                    _quitAfterInit = true;
                    GetTree().Quit(0);
                    return;
                }
            }
        }

        if (_traversalTest)
        {
            long now = Stopwatch.GetTimestamp();
            if (_traversalWarmupFrames < 3)
            {
                _traversalWarmupFrames++;
                _traversalLastTimestamp = now;
                _traversalRecordedDistance = _traversalDistanceMeters;
            }
            else if (_traversalLastTimestamp == 0)
            {
                _traversalLastTimestamp = now;
                _traversalRecordedDistance = _traversalDistanceMeters;
            }
            else
            {
                double frameMs = Stopwatch.GetElapsedTime(_traversalLastTimestamp, now).TotalMilliseconds;
                _traversalLastTimestamp = now;
                double distDelta = Math.Max(0.0, _traversalDistanceMeters - _traversalRecordedDistance);
                _traversalRecordedDistance = _traversalDistanceMeters;
                var queues = new StreamingQueueDepths(
                    _terrain.PendingChunkCount,
                    _structures.PendingCount,
                    _forests.PendingCount,
                    _terrain.PendingWaterCount,
                    _terrain.PendingOrthoCount);
                _traversalModel.RecordSample(frameMs, distDelta, frameMs * 0.001, in queues);
                if (_traversalModel.TotalDistanceMeters >= _traversalKm * 1000.0)
                {
                    _structuresFinished = true;
                }
            }

            if (_structuresFinished && !_traversalReported)
            {
                _traversalReported = true;
                TraversalSummary summary = _traversalModel.ComputeSummary(
                    targetDistanceMeters: _traversalKm * 1000.0);
                GD.Print(string.Format(
                    CultureInfo.InvariantCulture,
                    "[traversal] theatre={0} globe={1} dist_km={2:F2} duration_s={3:F1} frames={4} fps={5:F1} min_ms={6:F2} mean_ms={7:F2} p50_ms={8:F2} p95_ms={9:F2} p99_ms={10:F2} max_ms={11:F2} hitches_16ms={12} hitches_33ms={13} hitches_50ms={14} peak_chunks={15} peak_struct={16} peak_forest={17} peak_water={18} peak_ortho={19} pass={20}",
                    _heightmap.Meta.Id,
                    _globe,
                    summary.TotalDistanceKm,
                    summary.DurationSeconds,
                    summary.FrameCount,
                    summary.EffectiveFps,
                    summary.MinMs,
                    summary.MeanMs,
                    summary.P50Ms,
                    summary.P95Ms,
                    summary.P99Ms,
                    summary.MaxMs,
                    summary.Hitches16Ms,
                    summary.Hitches33Ms,
                    summary.Hitches50Ms,
                    summary.PeakPendingChunks,
                    summary.PeakPendingStructures,
                    summary.PeakPendingForests,
                    summary.PeakPendingWater,
                    summary.PeakPendingOrtho,
                    summary.Passed));
                _quitAfterInit = true;
                GetTree().Quit(summary.Passed ? 0 : 1);
                return;
            }
        }

        // Stream-stall: reset the shared per-frame streaming budget and log the
        // per-subsystem breakdown of the frame that just ended (one frame of lag: the
        // streamers run after Main in the same idle frame). Both are no-ops when
        // --perf-trace is off, except the budget reset which is always needed.
        PerfTrace.MarkFrameStart(delta);
        PerfTrace.LogSlowFrame(delta * 1000.0);
        StreamBudget.BeginFrame();
        PerfTrace.BeginFrame();
        if (!_headlessFastForward && _mapEditor is not { IsEditing: true })
        {
            UpdateWorldStreamerFocus();
        }

        // Strike-test shots must be checked every frame, before the 10 Hz HUD early-return.
        if (_strikeShotsDir is not null)
        {
            UpdateStrikeShots();
        }

        // Gunner-test shots (spec 0011 S2b) are checked every frame too.
        if (_gunnerShotsDir is not null)
        {
            UpdateGunnerShots();
        }

        // The player hit flash (a gunner round hit the player) fades over a few frames.
        // Guarded: it is not built with --gunner-no-visuals.
        if (_playerHitFlash is not null)
        {
            if (_playerHitFlashTimer > 0.0)
            {
                _playerHitFlashTimer -= delta;
                _playerHitFlash.Visible = _playerHitFlashTimer > 0.0;
            }
            else if (_playerHitFlash.Visible)
            {
                _playerHitFlash.Visible = false;
            }
        }

        // Rework goal 1: [perf] once a second in the gunner test — the steady-state frame
        // time, the tracer/flash counts and the draw calls, so the gunner visuals' cost is
        // measurable (run with and without --gunner-no-visuals for the comparison).
        if (_gunnerTest)
        {
            _perfFrameSumMs += delta * 1000.0;
            _perfFrameCount++;
            _perfTimer += delta;
            if (_perfTimer >= 1.0)
            {
                double avg = _perfFrameSumMs / _perfFrameCount;
                int drawCalls = (int)Performance.GetMonitor(
                    Performance.Monitor.RenderTotalDrawCallsInFrame);
                // Stream-stall diagnostic: main-thread process time (all _Process
                // callbacks) vs the frame delta. When frameMs is 33 but processMs is
                // ~6 the frame is GPU/vsync-bound, not main-thread streaming.
                double processMs = Performance.GetMonitor(
                    Performance.Monitor.TimeProcess) * 1000.0;
                GD.Print($"[perf] frameMs={avg:F2} processMs={processMs:F2} "
                    + $"tracers={_combat.TracerCount} "
                    + $"flashes={_gunnerVisual.ActiveFlashCount} drawCalls={drawCalls}");
                _perfTimer = 0.0;
                _perfFrameSumMs = 0.0;
                _perfFrameCount = 0;
            }
        }

        // Render-stall: sample the five pipeline-compilation monitors every frame and
        // log the per-second sum/max next to the frame time. A 33 ms frame that lines up
        // with a non-zero pipeline count is a first-use pipeline compile (the orchestrator
        // hypothesis); a zero count with the stall still present rules it out. The
        // monitors are RenderingServer-wide, so this also covers the second spawn.
        if (PerfTrace.Enabled)
        {
            SamplePipelineMonitors(delta);
        }

        // Render-stall: one extra ResetFlight (a second spawn at the same point) after
        // --perf-respawn seconds, so the same spawn runs twice in one process.
        if (_perfRespawnAt > 0.0 && !_perfRespawnDone)
        {
            _perfRespawnTimer += delta;
            if (_perfRespawnTimer >= _perfRespawnAt)
            {
                _perfRespawnDone = true;
                GD.Print($"[perf-respawn] second spawn at {_perfRespawnTimer:F1} s");
                ResetFlight();
            }
        }

        // --perf-box measurement scene (spec 0011 W2-09 follow-up): once a second log the
        // draw calls, the mean frame time and the mean fixed-step sim cost, then quit after
        // the requested duration. The escorts follow the leader so the 36 + 16 mix stays in
        // the same LOD band. Draw calls are read from the previous frame (the same monitor
        // the gunner [perf] line uses), so a real GPU window is required.
        if (_perfBox)
        {
            UpdatePerfEscorts();
            _perfBoxFrameSumMs += delta * 1000.0;
            _perfBoxFrameCount++;
            _perfBoxTimer += delta;
            _perfBoxElapsed += delta;
            if (_perfBoxTimer >= 1.0)
            {
                if (!_perfBoxSurfacesLogged)
                {
                    _perfBoxSurfacesLogged = true;
                    // Match the terrain-free gallery the 2,877 figure was measured in: hide
                    // the streamed terrain/forest/OSM meshes (the sim keeps _ground) so the
                    // draw-call count is the aircraft cost, not the ~1,000-call terrain base.
                    if (_worldRoot is not null)
                    {
                        _worldRoot.Visible = false;
                    }
                    if (_bombers.Count > 0)
                    {
                        GD.Print($"[perf-box] surfaces bomber0={CountSurfaces(_bombers[0].Visual)}");
                    }
                    if (_perfEscortVisuals.Count > 0)
                    {
                        GD.Print($"[perf-box] surfaces escort0={CountSurfaces(_perfEscortVisuals[0])}");
                    }
                }
                double avgFrame = _perfBoxFrameSumMs / _perfBoxFrameCount;
                double avgSim = _perfBoxSimSteps > 0 ? _perfBoxSimSumMs / _perfBoxSimSteps : 0.0;
                int drawCalls = (int)Performance.GetMonitor(
                    Performance.Monitor.RenderTotalDrawCallsInFrame);
                // VRAM for the merge-on vs --no-merge comparison (rework defect 2:
                // per-instance merged meshes would multiply the buffer memory).
                long videoMem = (long)Performance.GetMonitor(
                    Performance.Monitor.RenderVideoMemUsed);
                long textureMem = (long)Performance.GetMonitor(
                    Performance.Monitor.RenderTextureMemUsed);
                long bufferMem = (long)Performance.GetMonitor(
                    Performance.Monitor.RenderBufferMemUsed);
                GD.Print($"[perf-box] t={_perfBoxElapsed:F1} size={_bombers.Count} "
                    + $"escorts={_perfEscortVisuals.Count} drawCalls={drawCalls} "
                    + $"frameMs={avgFrame:F2} simMs={avgSim:F3} simSteps={_perfBoxSimSteps} "
                    + $"vram={videoMem / 1048576.0:F1}MiB tex={textureMem / 1048576.0:F1}MiB "
                    + $"buf={bufferMem / 1048576.0:F1}MiB");
                _perfBoxTimer = 0.0;
                _perfBoxFrameSumMs = 0.0;
                _perfBoxFrameCount = 0;
                _perfBoxSimSumMs = 0.0;
                _perfBoxSimSteps = 0;
            }

            if (_perfBoxElapsed >= _perfSeconds && !_perfBoxQuit)
            {
                _perfBoxQuit = true;
                GD.Print($"[perf-box] done t={_perfBoxElapsed:F1} size={_bombers.Count} "
                    + $"escorts={_perfEscortVisuals.Count}");
                PrintGlobeProfile();
                GetTree().Quit();
            }
        }

        // --warmup-test: spawn the five probe types ~20 s in and log each first-appearance
        // frame (the frame that paid the build). Runs before the HUD early-return so it
        // sees every frame.
        if (_warmupTest)
        {
            RunWarmupTest(delta);
        }

        _graphLastFrameMs = delta * 1000.0;
        if (_graphLastFrameMs > _graphMaxFrameMs)
        {
            _graphMaxFrameMs = _graphLastFrameMs;
        }

        EmitTelemetry(delta);

        // The HUD is not a hot path: update it at 10 Hz and reuse one builder.
        _captionDeltaAccum += delta;
        _hudTimer += delta;
        if (_hudTimer < 0.1)
        {
            return;
        }

        _hudTimer = 0.0;
        Vector2 viewport = GetViewport().GetVisibleRect().Size;
        _crosshair.Position = new Vector2(viewport.X * 0.5f - 16.0f, viewport.Y * 0.5f - 18.0f);
        _message.Position = new Vector2(viewport.X * 0.5f - 210.0f, viewport.Y * 0.5f + 48.0f);
        bool allBanditsDown = EnemiesDown() == _enemies.Count && _enemies.Count > 0;
        bool allBombersDown = _bombers.Count > 0 && BombersDown() == _bombers.Count;
        bool missionOver = _mission is { Active: false };
        bool showCrashBanner = _sim.Crashed && !IsAutomatedOrHeadlessRun();
        bool takeoffPrompt = HudMessagePolicy.ShouldShowTakeoffPrompt(
            _hudVisible, _replaying, _sim.Telemetry.OnGround, _tick);
        _message.Visible = HudMessagePolicy.ShouldShowBanner(
            _hudVisible, _playerDown || showCrashBanner, allBanditsDown, allBombersDown, missionOver,
            _replaying, _sim.Telemetry.OnGround, _tick);
        AccessibilityPalette palette = GameSettings.CurrentPalette;
        if (showCrashBanner)
        {
            _message.Size = new Vector2(560.0f, 84.0f);
            _message.Position = new Vector2(viewport.X * 0.5f - 280.0f, viewport.Y * 0.34f);
            _message.Text = FormatCrashBanner(_sim.CrashCause);
            _message.AddThemeColorOverride("font_color", UiAccessibility.ToColor(palette.Danger));
        }
        else if (_mission is { Failed: true })
        {
            _message.Size = new Vector2(420.0f, 44.0f);
            _message.Text = LocalizationService.Tr("hud.banner.mission_failed");
            _message.AddThemeColorOverride("font_color", UiAccessibility.ToColor(palette.Danger));
        }
        else if (_mission is { Complete: true })
        {
            _message.Size = new Vector2(420.0f, 44.0f);
            _message.Text = LocalizationService.Tr("hud.banner.mission_complete", _mission.ElapsedText());
            _message.AddThemeColorOverride("font_color", UiAccessibility.ToColor(palette.Friendly));
        }
        else if (_playerDown)
        {
            _message.Size = new Vector2(420.0f, 44.0f);
            _message.Text = LocalizationService.Tr("hud.banner.shot_down_resetting");
            _message.AddThemeColorOverride("font_color", UiAccessibility.ToColor(palette.Danger));
        }
        else if (!_replaying && _sim.Telemetry.OnGround && _tick > 30)
        {
            _message.Size = new Vector2(420.0f, 44.0f);
            _message.Text = LocalizationService.Tr("hud.banner.takeoff_prompt");
            _message.AddThemeColorOverride("font_color", UiAccessibility.ToColor(palette.Caution));
        }
        else if (allBombersDown)
        {
            _message.Size = new Vector2(420.0f, 44.0f);
            _message.Text = LocalizationService.Tr("hud.banner.bombers_down");
            _message.AddThemeColorOverride("font_color", UiAccessibility.ToColor(palette.Friendly));
        }
        else if (allBanditsDown)
        {
            _message.Size = new Vector2(420.0f, 44.0f);
            _message.Text = LocalizationService.Tr("hud.banner.all_bandits_down");
            _message.AddThemeColorOverride("font_color", UiAccessibility.ToColor(palette.Friendly));
        }

        UpdateHud();

        if (_screenshotPath is not null && !_screenshotStarted && _tick >= _screenshotTicks)
        {
            _screenshotStarted = true;
            if (HasUserFlag("--lod-pair"))
                CaptureLodPair(_screenshotPath, forest: false);
            else if (HasUserFlag("--forest-lod-pair"))
                CaptureLodPair(_screenshotPath, forest: true);
            else
                CaptureScreenshot(_screenshotPath, quit: !_traversalTest);
        }
    }

    private bool IsAutomatedOrHeadlessRun() =>
        DisplayServer.GetName() == "headless"
        || _takeoffTest || _missionTest || _strikeTest || _formationTest
        || _gunnerTest || _destructionTest || _damageTest || _warmupTest
        || _structuresTest || _forestsTest || _traversalTest
        || _benchmarkMode || _replaying || _perfBox || _mapEditorSmoke
        || _milanRoute || _globeProfileFrames is not null
        || HasUserFlag("--trim-test");

    private static string FormatCrashBanner(CrashCause cause)
    {
        string title = cause switch
        {
            CrashCause.Terrain => "TERRAIN IMPACT",
            CrashCause.GearCollapse => "GEAR COLLAPSE",
            CrashCause.Water => "WATER IMPACT",
            CrashCause.Structure => "STRUCTURE IMPACT",
            CrashCause.ForestCanopy => "FOREST IMPACT",
            _ => "AIRCRAFT CRASHED",
        };
        return $"{title}\n[R] Restart   [TAB] Debrief";
    }

    private static bool HasUserFlag(string name)
    {
        string[] args = OS.GetCmdlineUserArgs();
        for (int i = 0; i < args.Length; i++)
        {
            if (args[i] == name)
            {
                return true;
            }
        }

        return false;
    }

    private static string? ReadUserOption(string name)
    {
        string[] args = OS.GetCmdlineUserArgs();
        for (int i = 0; i < args.Length - 1; i++)
        {
            if (args[i] == name)
            {
                return args[i + 1];
            }
        }

        return null;
    }

    /// <summary>
    /// Loads the path file written by <c>tools/structures_flight_paths.py</c>.
    /// The format is <c>{theatre, agl_m, speed_ms, paths: [{name, points}]}</c>
    /// with points in local east/north metres.
    /// </summary>
    private bool TryLoadStructuresPaths(string path, out string error)
    {
        try
        {
            string resolved = path;
            if (!System.IO.File.Exists(resolved))
            {
                // Godot may run with the project directory as CWD; the gate writes
                // paths.json in the repository root next to game/.
                string projectRoot = System.IO.Path.GetFullPath(
                    System.IO.Path.Combine(ProjectSettings.GlobalizePath("res://"), ".."));
                string candidate = System.IO.Path.GetFullPath(
                    System.IO.Path.Combine(projectRoot, path));
                if (System.IO.File.Exists(candidate))
                {
                    resolved = candidate;
                }
            }

            string text = System.IO.File.ReadAllText(resolved);
            using JsonDocument document = JsonDocument.Parse(text);
            JsonElement root = document.RootElement;
            string theatre = root.TryGetProperty("theatre", out JsonElement theatreElement)
                ? theatreElement.GetString() ?? "" : "";
            double agl = root.TryGetProperty("agl_m", out JsonElement aglElement)
                ? aglElement.GetDouble() : 150.0;
            double speed = root.TryGetProperty("speed_ms", out JsonElement speedElement)
                ? speedElement.GetDouble() : 120.0;
            if (agl <= 5.0 || speed <= 10.0)
            {
                error = $"invalid agl/speed ({agl}, {speed})";
                return false;
            }

            var paths = new List<StructuresFlightPath>();
            foreach (JsonElement entry in root.GetProperty("paths").EnumerateArray())
            {
                string name = entry.GetProperty("name").GetString() ?? "path";
                var points = new List<(double East, double North)>();
                foreach (JsonElement point in entry.GetProperty("points").EnumerateArray())
                {
                    if (point.GetArrayLength() < 2)
                    {
                        error = $"{name}: point needs [east, north]";
                        return false;
                    }

                    points.Add((point[0].GetDouble(), point[1].GetDouble()));
                }

                try
                {
                    paths.Add(StructuresFlightPath.Create(name, points));
                }
                catch (ArgumentException argumentError)
                {
                    error = argumentError.Message;
                    return false;
                }
            }

            if (paths.Count == 0)
            {
                error = "path file has no paths";
                return false;
            }

            _structuresPaths.Clear();
            _structuresPaths.AddRange(paths);
            _structuresAgl = agl;
            _structuresSpeed = speed;
            GD.Print($"[structures-test] loaded {paths.Count} paths "
                + $"theatre={theatre} agl={agl:F0} m speed={speed:F0} m/s");
            error = "";
            return true;
        }
        catch (Exception exception)
        {
            error = $"could not read {path}: {exception.Message}";
            return false;
        }
    }

    private void ConfigureTraversalPath()
    {
        double targetMeters = _traversalKm * 1000.0;
        var points = new List<(double East, double North)>();
        if (_globe || _heightmap.HalfExtent >= 100_000.0)
        {
            const double startEast = -20_000.0;
            const double startNorth = -8_000.0;
            points.Add((startEast, startNorth));
            points.Add((startEast + targetMeters + 1_500.0, startNorth));
        }
        else
        {
            double maxCoord = System.Math.Max(2_000.0, _heightmap.HalfExtent - 3_000.0);
            double southNorth = -System.Math.Min(14_000.0, maxCoord);
            double midNorth = -System.Math.Min(2_000.0, maxCoord * 0.25);
            double westEast = -maxCoord;
            double eastEast = maxCoord;
            (double East, double North)[] loop =
            {
                (westEast, southNorth),
                (eastEast, southNorth),
                (eastEast, midNorth),
                (westEast, midNorth),
            };
            points.Add(loop[0]);
            double accumulated = 0.0;
            int idx = 1;
            while (accumulated < targetMeters + 1_500.0)
            {
                (double East, double North) prev = points[^1];
                (double East, double North) next = loop[idx % loop.Length];
                double dx = next.East - prev.East;
                double dy = next.North - prev.North;
                accumulated += System.Math.Sqrt(dx * dx + dy * dy);
                points.Add(next);
                idx++;
            }
        }

        _structuresPaths.Clear();
        _structuresPaths.Add(StructuresFlightPath.Create("traversal-corridor", points));
        _structuresTest = true;
        _structuresAgl = _traversalAgl;
        _structuresSpeed = _traversalSpeed;
        GD.Print($"[traversal] configured {_traversalKm:F1} km corridor "
            + $"theatre={_heightmap.Meta.Id} globe={_globe} agl={_traversalAgl:F0} m speed={_traversalSpeed:F0} m/s");
    }

    /// <summary>
    /// Spec 0037 diagnostic: saves <c>--frame-dump-count</c> consecutive frames as PNG after
    /// <c>--frame-dump-start</c> flight frames. The warm-up frames sleep so asynchronous
    /// streaming settles in wall time while the fixed-step camera path stays identical.
    /// </summary>
    private void OnFrameDumpPostDraw()
    {
        if (_frameDumpDir is null || _tick <= 0 || _quitAfterInit)
        {
            return;
        }

        _frameDumpIndex++;
        if (_frameDumpIndex <= _frameDumpStart)
        {
            OS.DelayMsec(20);
            return;
        }

        int n = _frameDumpIndex - _frameDumpStart;
        if (n == 1)
        {
            _frameDumpFirstTick = _tick;
        }
        if (_renderOrigin.Epoch != _frameDumpOriginEpoch)
        {
            if (n > 1)
            {
                GD.Print(FormattableString.Invariant(
                    $"[frame-dump] render-origin rebase before frame {n} (epoch {_renderOrigin.Epoch})"));
            }
            _frameDumpOriginEpoch = _renderOrigin.Epoch;
        }
        Image image = GetViewport().GetTexture().GetImage();
        Error error = image.SavePng(System.IO.Path.Combine(
            _frameDumpDir, string.Format(CultureInfo.InvariantCulture, "f{0:D4}.png", n)));
        if (error != Error.Ok)
        {
            GD.PushError($"Frame dump failed: {error}");
        }
        if (n >= _frameDumpCount || error != Error.Ok)
        {
            GD.Print(FormattableString.Invariant(
                $"[frame-dump] frames={n} size={image.GetWidth()}x{image.GetHeight()} firstTick={_frameDumpFirstTick} lastTick={_tick} dir={_frameDumpDir}"));
            _quitAfterInit = true;
            GetTree().Quit(error == Error.Ok ? 0 : 1);
        }
    }

    private async void CaptureScreenshot(string path, bool quit = true)
    {
        await ToSignal(RenderingServer.Singleton, RenderingServer.SignalName.FramePostDraw);
        Image image = GetViewport().GetTexture().GetImage();
        Error error = (path.EndsWith(".jpg", StringComparison.OrdinalIgnoreCase)
            || path.EndsWith(".jpeg", StringComparison.OrdinalIgnoreCase))
            ? image.SaveJpg(path, 0.90f)
            : image.SavePng(path);
        if (error != Error.Ok)
        {
            GD.PushError($"Screenshot failed: {error}");
        }
        else
        {
            if (_demoCockpitImpulseMode != CockpitCameraImpulseDemoMode.None)
            {
                CockpitCameraImpulseSample s = _cockpitImpulseModel.Current;
                GD.Print(string.Create(
                    CultureInfo.InvariantCulture,
                    $"[cockpit-impulse-demo] mode={_demoCockpitImpulseMode} active={s.Active} eye=({s.EyeOffsetRightM * 1000.0f:F2},{s.EyeOffsetUpM * 1000.0f:F2},{s.EyeOffsetFwdM * 1000.0f:F2})mm rot=({s.PitchOffsetDeg:F3},{s.RollOffsetDeg:F3},{s.YawOffsetDeg:F3})deg"));
            }
            GD.Print($"Screenshot written to {path}");
        }

        if (quit)
        {
            PrintGlobeProfile();
            GetTree().Quit();
        }
    }

    /// <summary>
    /// --lod-pair: the normal frame, then the same frozen frame with the structure LOD
    /// debug tint (<c>&lt;name&gt;-lod.png</c>), for tools/check_lod_continuity.py. The tree is
    /// paused between the two so camera and dither are pixel-identical.
    /// </summary>
    private async void CaptureLodPair(string path, bool forest = false)
    {
        await ToSignal(RenderingServer.Singleton, RenderingServer.SignalName.FramePostDraw);
        Image normal = GetViewport().GetTexture().GetImage();
        GetTree().Paused = true;
        if (forest)
            _forests.SetLodDebug(true);
        else
            _structures.SetLodDebug(true);
        for (int i = 0; i < 3; i++)
            await ToSignal(RenderingServer.Singleton, RenderingServer.SignalName.FramePostDraw);
        Image tinted = GetViewport().GetTexture().GetImage();
        string debugPath = System.IO.Path.ChangeExtension(path, null) + "-lod.png";
        Error a = normal.SavePng(path);
        Error b = tinted.SavePng(debugPath);
        if (a != Error.Ok || b != Error.Ok)
            GD.PushError($"LOD pair screenshot failed: {a} / {b}");
        else
            GD.Print($"LOD pair written to {path} and {debugPath}");
        GetTree().Quit();
    }

    private void PrintGlobeProfile()
    {
        PerfTrace.PrintGlobeStages();
        if (_globeProfileFrames is not { Count: > 0 } frames)
            return;
        int cells = _structures.CellLoadSamples.Count;
        string cellTimes = cells > 0 ?
            $"load={Percentiles(_structures.CellLoadSamples)} commit={Percentiles(_structures.CellCommitSamples)}"
            : "no completed cell jobs";
        GD.Print(FormattableString.Invariant(
            $"[globe-profile] elapsed={_quitAfterElapsed:F3}s vsync={DisplayServer.WindowGetVsyncMode()} maxFps={Engine.MaxFps} frame samples={frames.Count} frame={Percentiles(frames)} cell jobs={cells} {cellTimes}"));

        static string Percentiles(List<double> samples)
        {
            samples.Sort();
            double At(double p) => samples[(int)Math.Ceiling(p * samples.Count) - 1];
            return FormattableString.Invariant($"{At(0.50):F3}/{At(0.95):F3}/{At(0.99):F3}ms");
        }
    }

    /// <summary>
    /// Spec 0038 pacing trace: the drawn player-aircraft and camera poses (absolute, so render
    /// origin rebases cancel), the view direction relative to the airframe, head-tracking
    /// packets and streaming queue depths. Called once per frame at the end of the idle pass.
    /// </summary>
    private void FillPacingSample(ref PacingWorldSample sample)
    {
        Transform3D aircraft = _aircraft.GlobalTransform;
        Transform3D camera = _camera.GlobalTransform;
        sample.Tick = _tick;
        sample.AircraftAbs = SimBridge.ToSim(aircraft.Origin, _renderOrigin);
        sample.CameraAbs = SimBridge.ToSim(camera.Origin, _renderOrigin);
        sample.Velocity = _sim.State.VelocityEnu;
        Vector3 look = aircraft.Basis.Orthonormalized().Transposed() * -camera.Basis.Z;
        sample.ViewYawDeg = Mathf.RadToDeg(Math.Atan2(-look.X, -look.Z));
        sample.ViewPitchDeg = Mathf.RadToDeg(Math.Asin(Math.Clamp(look.Y, -1.0f, 1.0f)));
        sample.HtPacketsTotal = _headTrackingReceiver.PacketsReceived;
        sample.HtAgeMs = _headTrackingReceiver.TryCopyLatestSample(out HeadTrackingRawSample head)
            ? (OpenTrackUdpReceiver.GetTimestampSeconds() - head.TimestampSeconds) * 1000.0
            : -1.0;
        sample.PendChunks = _terrain.PendingChunkCount;
        sample.PendStruct = _structures.PendingCount;
        sample.PendForest = _forests.PendingCount;
        sample.PendWater = _terrain.PendingWaterCount;
        sample.OriginEpoch = _renderOrigin.Epoch;
    }

    private void OnPacingTraceFinished()
    {
        PrintGlobeProfile();
        _quitAfterInit = true;
        GetTree().Quit();
    }

    private void UpdateHud()
    {
        Vector2 hudViewport = GetViewport().GetVisibleRect().Size;
        bool paused = GetTree().Paused || (_inGameMenu is { IsOpen: true });

        double compassHeadingDeg;
        double? compassHomeBearingDeg = null;
        GlobeGeodesic.Leg? globeHomeLeg = null;
        GlobeGeodesic.Leg? globeDestLeg = null;
        if (_globeFlight is { } flight)
        {
            GlobeGeodesic.Leg home = GlobeGeodesic.Inverse(flight.PositionMsl, _globeHome);
            globeHomeLeg = home;
            globeDestLeg = _milanRoute
                ? GlobeGeodesic.Inverse(flight.PositionMsl, GlobeNavigation.Milan)
                : null;
            double heading = flight.TrueHeading;
            compassHeadingDeg = HudCompassModel.WrapDegrees(heading / GlobeGeodesy.Degrees);
            if (home.Metres >= 1.0)
            {
                compassHomeBearingDeg = HudCompassModel.WrapDegrees(home.InitialAzimuth / GlobeGeodesy.Degrees);
            }

            if (_navigationMap is { } map)
            {
                map.Visible = _hudVisible && _navigationMapOpen && !_kneeboardOpen;
                if (map.Visible)
                {
                    map.UpdatePlot(heading, home, globeDestLeg);
                }
            }
        }
        else
        {
            compassHeadingDeg = HudCompassModel.HeadingDegreesFromEnuOrientation(_sim.State.Orientation);
            compassHomeBearingDeg = HudCompassModel.HomeBearingDegreesFromEnu(
                _sim.State.Position, _resolvedStartEast, _resolvedStartNorth);
        }

        _compassPanel.SyncFrom(
            compassHeadingDeg,
            compassHomeBearingDeg,
            GameSettings.HudScale,
            hudViewport,
            GameSettings.ColorVision,
            GameSettings.HudHighContrast);
        _compassPanel.Visible = HudMessagePolicy.ShouldShowCompassPanel(_hudVisible, paused);

        if (_hud.Visible)
        {
            FlightTelemetry t = _sim.Telemetry;
            double ground = _ground.HeightAt(_sim.State.Position.X, _sim.State.Position.Y);
            double agl = _sim.State.AltitudeMeters - ground;
            _hudText.Clear();
            _hudText.Append("Iron Skies — ").Append(_definition.DisplayName);
            if (_replaying && _replayData is not null)
            {
                _hudText.Append("   REPLAY ")
                    .Append(Math.Min(_replayIndex, _replayData.Frames.Length))
                    .Append('/').Append(_replayData.Frames.Length);
                if (_replayIndex >= _replayData.Frames.Length)
                {
                    _hudText.Append(" ENDED");
                }
            }

            _hudText.Append('\n');
            _hudText.Append("Theatre   ").Append(_heightmap.Meta.Name).Append('\n');
            if (_globeFlight is { } textFlight && globeHomeLeg is { } home)
            {
                double heading = textFlight.TrueHeading;
                _hudText.Append("Heading   ");
                AppendNumber(_hudText, NavigationDegrees(heading), "000");
                _hudText.Append("°T   Home ");
                AppendNumber(_hudText, home.Metres / 1000, "F1");
                _hudText.Append(" km");
                if (home.Metres >= 1)
                {
                    _hudText.Append(" / ");
                    AppendNumber(_hudText, NavigationDegrees(home.InitialAzimuth), "000");
                    _hudText.Append("°T");
                }
                _hudText.Append('\n');
                if (globeDestLeg is { } leg)
                {
                    _hudText.Append("Milan     ");
                    AppendNumber(_hudText, leg.Metres / 1000, "F1");
                    _hudText.Append(" km / ");
                    AppendNumber(_hudText, NavigationDegrees(leg.InitialAzimuth), "000");
                    _hudText.Append("°T\n");
                }
            }
            if (_mission is not null)
            {
                _hudText.Append(_mission.Name).Append("   ")
                    .Append(_mission.ElapsedText()).Append('\n');
                foreach (MissionObjective objective in _mission.Objectives)
                {
                    _hudText.Append(objective.Complete ? "[x] " : "[ ] ")
                        .Append(objective.Label).Append("  ")
                        .Append(objective.Progress).Append('/').Append(objective.Required)
                        .Append('\n');
                }
            }
            AppendNumber(_hudText, t.SpeedMs * 1.94384, "F1");
            _hudText.Append(" kt   (");
            AppendNumber(_hudText, t.SpeedMs, "F1");
            _hudText.Append(" m/s)\n");
            _hudText.Append("Altitude  ");
            AppendNumber(_hudText, _sim.State.AltitudeMeters * 3.28084, "F0");
            _hudText.Append(" ft MSL   ");
            AppendNumber(_hudText, agl * 3.28084, "F0");
            _hudText.Append(" ft AGL\n");
            _hudText.Append("AoA       ");
            AppendNumber(_hudText, t.AlphaRad * 57.2958, "F1");
            _hudText.Append("°")
                .Append(!t.OnGround && t.AlphaRad > _definition.AlphaStallRad ? "   ** STALL **" : "")
                .Append('\n');
            _hudText.Append("V/S       ");
            AppendNumber(_hudText, _sim.State.VelocityEnu.Z * 196.85, "+0;-0;0");
            _hudText.Append(" ft/min\n");
            _hudText.Append("Mach      ");
            AppendNumber(_hudText, t.Mach, "F3");
            _hudText.Append('\n');
            _hudText.Append("Load      ");
            AppendNumber(_hudText, t.LoadFactorG, "F2");
            _hudText.Append(" g\n");
            _hudText.Append("Throttle  ");
            AppendNumber(_hudText, _throttle * 100.0, "F0");
            _hudText.Append(" %\n");
            _hudText.Append("Brake     ");
            AppendNumber(_hudText, System.Math.Max(_brake, 0.5 * (_brakeLeft + _brakeRight)) * 100.0, "F0");
            _hudText.Append(" %   ")
                .Append(_sim.Telemetry.OnGround ? "ON GROUND" : "AIRBORNE").Append('\n');
            _hudText.Append("Engine    ");
            if (_sim.EngineCount > 1)
            {
                _hudText.Append("RPM ");
                for (int i = 0; i < _sim.EngineCount; i++)
                {
                    if (i > 0)
                    {
                        _hudText.Append(" / ");
                    }

                    AppendNumber(_hudText, _sim.EngineRpmAt(i), "F0");
                }

                _hudText.Append("   ");
            }
            else
            {
                AppendNumber(_hudText, _sim.EngineRpm, "F0");
                _hudText.Append(" RPM   ");
            }
            AppendNumber(_hudText, _sim.ManifoldPressureInHg, "F1");
            _hudText.Append(" inHg   ");
            AppendNumber(_hudText, _sim.CoolantC, "F0");
            _hudText.Append("°C   Fuel ");
            AppendNumber(_hudText, _sim.State.FuelKg, "F0");
            _hudText.Append(" kg\n");
            _hudText.Append("Trim      E ");
            AppendTrimAxis(_hudText, _definition.Trim.Elevator, _trimElevator);
            _hudText.Append("  A ");
            AppendTrimAxis(_hudText, _definition.Trim.Aileron, _trimAileron);
            _hudText.Append("  R ");
            AppendTrimAxis(_hudText, _definition.Trim.Rudder, _trimRudder);
            _hudText.Append("   Flaps ");
            AppendNumber(_hudText, _sim.FlapPosition * 100.0, "F0");
            _hudText.Append("%   Gear ")
                .Append(_sim.GearPosition > 0.95 ? "DOWN" : _sim.GearPosition < 0.05 ? "UP" : "MOVING")
                .Append('\n');
            int rangeTotal = 0;
            int rangeAlive = 0;
            IReadOnlyList<DamageTarget> targets = _sim.Weapons.Targets;
            for (int i = 0; i < targets.Count; i++)
            {
                DamageTarget target = targets[i];
                if (!target.Static)
                {
                    continue;
                }

                rangeTotal++;
                if (target.Alive)
                {
                    rangeAlive++;
                }
            }

            _hudText.Append("Guns      ").Append(_sim.Weapons.TotalAmmo).Append(" rds   Range ")
                .Append(rangeAlive).Append('/').Append(rangeTotal)
                .Append("   Health ");
            AppendNumber(_hudText, _sim.Health / _definition.StructuralHealth * 100.0, "F0");
            _hudText.Append("%   Bandits ").Append(_enemies.Count - EnemiesDown())
                .Append('/').Append(_enemies.Count);
            foreach (Enemy enemy in _enemies)
            {
                _hudText.Append(' ');
                AppendNumber(_hudText,
                    enemy.Target.Health / _aiDefinition.StructuralHealth * 100.0, "F0");
                _hudText.Append('%');
            }

            _hudText.Append("   Wingmen ").Append(_wingmen.Count).Append('\n');
            _storeHud.AppendTo(_hudText);

            if (_bombers.Count > 0)
            {
                _hudText.Append("Bombers   ").Append(_bombers.Count - BombersDown())
                    .Append('/').Append(_bombers.Count);
                foreach (Bomber bomber in _bombers)
                {
                    _hudText.Append(' ');
                    AppendNumber(_hudText,
                        bomber.Target.Health / _bomberDefinition!.StructuralHealth * 100.0, "F0");
                    _hudText.Append('%');
                }

                _hudText.Append('\n');
            }

            DamageModel damage = _sim.Damage;
            if (damage.EnginePowerScale < 0.99 || damage.ControlScale < 0.99
                || damage.FuelLeakKgPerSecond > 0.0)
            {
                _hudText.Append("Damage    Engine ");
                AppendNumber(_hudText, damage.EnginePowerScale * 100.0, "F0");
                _hudText.Append("%   Controls ");
                AppendNumber(_hudText, damage.ControlScale * 100.0, "F0");
                _hudText.Append('%');
                if (damage.FuelLeakKgPerSecond > 0.0)
                {
                    _hudText.Append("   Fuel leak ");
                    AppendNumber(_hudText, damage.FuelLeakKgPerSecond, "F1");
                    _hudText.Append(" kg/s");
                }

                _hudText.Append('\n');
            }

            if (damage.EngineSeized || damage.Fire > 0.15 || damage.TrimJammed
                || damage.RudderJammed || damage.AileronJammed || damage.ElevatorJammed)
            {
                _hudText.Append("Status    ");
                if (damage.EngineSeized)
                {
                    _hudText.Append("ENGINE SEIZED   ");
                }

                if (damage.Fire > 0.15)
                {
                    _hudText.Append("FIRE   ");
                }

                if (damage.TrimJammed) _hudText.Append("TRIM JAM   ");
                if (damage.RudderJammed) _hudText.Append("RUDDER JAM   ");
                if (damage.AileronJammed) _hudText.Append("AILERON JAM   ");
                if (damage.ElevatorJammed) _hudText.Append("ELEVATOR JAM");
                _hudText.Append('\n');
            }

            if (_sim.Telemetry.OnGround && _sim.Telemetry.SpeedMs < 35.0 && !_replaying)
            {
                _hudText.Append("Takeoff   hold W for full throttle; ease back at 90-100 mph\n");
            }

            _hudText.Append("Camera    ")
                .Append(_cameraMode switch
                {
                    CameraMode.Chase => "Chase",
                    CameraMode.Cockpit => "Cockpit",
                    CameraMode.Flyby => "Fly-By",
                    CameraMode.Track => "Target Track",
                    _ => "Top",
                })
                .Append("   C cockpit/chase  F1-F4 cam  F5 top  RMB look  wheel zoom  Home reset  H HUD  F9 eng  F10 graphs  F11 debug")
                .Append("   Stick ").Append(HotasInput.Summary()).Append('\n');
            _hudText.Append("Chunks    ").Append(_terrain.ResidentChunks).Append("   FPS ")
                .Append(Engine.GetFramesPerSecond()).Append('\n');
            _hudText.Append("Tick      ").Append(_tick);
            _hud.Text = _hudText.ToString();
        }
        if (_keyLegend is not null)
        {
            float legendScale = Mathf.Clamp(GameSettings.HudScale, 0.8f, 1.3f);
            _keyLegend.Scale = new Vector2(legendScale, legendScale);
            _keyLegend.Position = new Vector2(
                18.0f,
                Mathf.Max(12.0f, hudViewport.Y - 24.0f * legendScale));
        }
        _enginePanel.SyncFrom(
            _sim,
            in _lastPlayerControls,
            GameSettings.HudScale,
            hudViewport,
            GameSettings.ColorVision,
            GameSettings.HudHighContrast);
        double frameMs = _graphMaxFrameMs > 0.0 ? _graphMaxFrameMs : _graphLastFrameMs;
        _graphMaxFrameMs = 0.0;
        TimeSpan gcTotal = GC.GetTotalPauseDuration();
        double gcPauseMs = (gcTotal - _graphPrevGcPause).TotalMilliseconds;
        _graphPrevGcPause = gcTotal;
        _telemetryGraphPanel.SyncFrom(
            _sim.State,
            _sim.Telemetry,
            new FrameTimingSample(frameMs, _terrain.ResidentChunks, gcPauseMs),
            GameSettings.HudScale,
            hudViewport,
            GameSettings.ColorVision,
            GameSettings.HudHighContrast);

        int currentHits = _playerTarget?.HitPointTotal ?? 0;
        bool healthDropped = !double.IsNaN(_prevPlayerHealth) && _sim.Health < _prevPlayerHealth - 0.5;
        bool damageHitTriggered = currentHits > _prevPlayerHitTotal || healthDropped;
        _prevPlayerHitTotal = currentHits;
        _prevPlayerHealth = _sim.Health;

        double captionDt = _captionDeltaAccum;
        _captionDeltaAccum = 0.0;
        _visualCaptionsPanel.SyncFrom(
            _sim,
            _enginePanel.GaugeModel,
            damageHitTriggered,
            captionDt,
            GameSettings.HudScale,
            GameSettings.UiTextScale,
            hudViewport,
            GameSettings.ColorVision,
            GameSettings.HudHighContrast);
        _visualCaptionsPanel.Visible = HudMessagePolicy.ShouldShowVisualCaptions(
            _hudVisible, GameSettings.VisualCaptionsEnabled, paused, _visualCaptionsPanel.ActiveCount);
        SyncKneeboardPanel(compassHeadingDeg, hudViewport, paused);
    }

    private bool ShouldSuppressKneeboard() =>
        DisplayServer.GetName() == "headless"
        || _takeoffTest || _missionTest || _strikeTest || _formationTest
        || _gunnerTest || _destructionTest || _damageTest
        || _warmupTest || _benchmarkMode || _perfBox
        || _mapEditorSmoke || HasUserFlag("--trim-test")
        || ReadUserOption("--terrain-lod-capture") is not null;

    private bool ShouldSuppressPilotGVision() =>
        DisplayServer.GetName() == "headless"
        || _takeoffTest || _missionTest || _strikeTest || _formationTest
        || _gunnerTest || _destructionTest || _damageTest
        || _structuresTest || _forestsTest || _traversalTest
        || _warmupTest || _benchmarkMode || _perfBox
        || _replaying || _mapEditorSmoke
        || HasUserFlag("--trim-test")
        || HasUserFlag("--globe-profile")
        || ReadUserOption("--terrain-lod-capture") is not null
        || ReadUserOption("--menu-shot") is not null;

    private bool ShouldSuppressDemoStrafeImpacts() => ShouldSuppressPilotGVision();

    private bool ShouldSuppressSortieDebrief() => ShouldSuppressPilotGVision();

    private void UpdateSortieDebrief(double delta)
    {
        if (_sim is null)
        {
            return;
        }

        // Drain observational weapon target hits (0 B allocation).
        long impactTotal = _sim.Weapons.ImpactEventTotal;
        if (impactTotal < _debriefPrevWeaponImpactSeq)
        {
            _debriefPrevWeaponImpactSeq = 0;
            _debriefWeaponHits = 0;
        }

        long oldest = impactTotal - _sim.Weapons.ImpactEventCount;
        if (_debriefPrevWeaponImpactSeq < oldest)
        {
            _debriefPrevWeaponImpactSeq = oldest;
        }

        while (_debriefPrevWeaponImpactSeq < impactTotal)
        {
            if (_sim.Weapons.TryGetImpactEvent(_debriefPrevWeaponImpactSeq, out ProjectileImpactEvent ev)
                && ev.Kind == ProjectileImpactKind.Target)
            {
                _debriefWeaponHits++;
            }

            _debriefPrevWeaponImpactSeq++;
        }

        int roundsFired = 0;
        int slotCount = _sim.Weapons.SlotCount;
        for (int i = 0; i < slotCount; i++)
        {
            roundsFired += _sim.Weapons.SlotFiredCount(i);
        }

        int strikeTargetsDestroyed = 0;
        for (int i = 0; i < _missionTargets.Count; i++)
        {
            if (!_missionTargets[i].Alive)
            {
                strikeTargetsDestroyed++;
            }
        }

        int ordnanceReleased = System.Math.Max(0, _debriefInitialStores - _sim.Stores.RemainingStores);
        double vx = _sim.State.VelocityEnu.X;
        double vy = _sim.State.VelocityEnu.Y;
        double groundSpeedMs = DeterministicMath.Sqrt(vx * vx + vy * vy);
        double iasMs = DeterministicMath.Sqrt(
            System.Math.Max(0.0, 2.0 * _sim.Telemetry.DynamicPressurePa / Isa.SeaLevelDensityKgM3));

        var frame = new SortieFrameInput(
            DeltaSeconds: delta,
            GroundSpeedMs: groundSpeedMs,
            IndicatedAirspeedMs: iasMs,
            AltitudeMeters: _sim.State.AltitudeMeters,
            LoadFactorG: _sim.Telemetry.LoadFactorG,
            VerticalSpeedMs: _sim.State.VelocityEnu.Z,
            OnGround: _sim.Telemetry.OnGround,
            AirframeLost: _sim.Destroyed || _sim.Crashed,
            MissionComplete: _mission?.Complete == true,
            EnemyFightersDowned: EnemiesDown(),
            BombersDowned: BombersDown(),
            StrikeTargetsDestroyed: strikeTargetsDestroyed,
            RoundsFired: roundsFired,
            RoundsHit: _debriefWeaponHits,
            OrdnanceReleased: ordnanceReleased);

        _sortieDebriefModel.Step(in frame);

        if (_sortieDebriefPanel is { IsOpen: true } && _demoDebriefMode == SortieDebriefDemoMode.None)
        {
            _sortieDebriefPanel.SyncLiveSnapshot(_sortieDebriefModel.Evaluate());
        }
    }

    private void ToggleSortieDebrief()
    {
        if (_sortieDebriefPanel is null)
        {
            return;
        }

        if (_sortieDebriefPanel.IsOpen)
        {
            _sortieDebriefPanel.Close();
        }
        else
        {
            OpenSortieDebriefOverlay();
        }
    }

    private void OpenSortieDebriefFromMenu()
    {
        OpenSortieDebriefOverlay();
    }

    private void OpenSortieDebriefOverlay()
    {
        if (_sortieDebriefPanel is null)
        {
            return;
        }

        if (_demoDebriefMode == SortieDebriefDemoMode.None)
        {
            _sortieDebriefPanel.SyncLiveSnapshot(_sortieDebriefModel.Evaluate());
        }

        Input.MouseMode = Input.MouseModeEnum.Visible;
        _sortieDebriefPanel.Open();
    }

    private void OnSortieDebriefClosed()
    {
        if (!_inGameMenu.IsOpen && _mapEditor is not { IsEditing: true })
        {
            Input.MouseMode = Input.MouseModeEnum.Captured;
        }
    }

    private bool IsImpactOverWater(Vec3 combatPosition)
    {
        double east, north, impactHeight;
        if (_renderOrigin.Globe is { } globe)
        {
            Vec3 grid = globe.GridAt(GlobeGeodesy.FromEcef(combatPosition));
            east = grid.X;
            north = grid.Y;
            impactHeight = grid.Z;
        }
        else
        {
            east = combatPosition.X;
            north = combatPosition.Y;
            impactHeight = combatPosition.Z;
        }

        if (_heightmap is CarvedTerrain carved)
        {
            if (carved.Waterways is { } waterways && waterways.Covers(east, north))
            {
                double riverSurface = waterways.SurfaceAt(east, north);
                if (double.IsFinite(riverSurface))
                {
                    return true;
                }

                return waterways.IsInland(east, north)
                    ? _waterMask?.ClassAt(east, north) == WaterClass.Water
                    : _waterMask?.IsWater(east, north, carved.UncarvedHeightAt(east, north)) ?? impactHeight <= 0.5;
            }

            if (carved.IsNearRiver(east, north, 0.0))
            {
                return true;
            }
        }

        double surfaceH = _heightmap is not null ? _heightmap.HeightAt(east, north) : impactHeight;
        return _waterMask?.IsWater(east, north, surfaceH) ?? surfaceH <= 0.5;
    }

    private double ImpactGroundHeightAt(Vec3 combatPosition) =>
        _ground is not null ? _ground.HeightAt(combatPosition.X, combatPosition.Y) : 0.0;

    private void UpdateDemoStrafeImpacts()
    {
        int count = BallisticImpactFxModel.FillDemoPattern(_demoStrafeImpactsMode, _demoStrafeScratch);
        _combat.ClearImpacts();
        if (count <= 0)
        {
            return;
        }

        if (string.Equals(_demoStrafeImpactsMode, "armor", StringComparison.OrdinalIgnoreCase))
        {
            Vec3 anchorGridPos = _sim.State.Position;
            Quat anchorOri = _sim.State.Orientation;
            if (_enemies.Count > 0
                && (_enemies[0].Sim.State.Position - _sim.State.Position).Length <= 250.0)
            {
                Enemy e = _enemies[0];
                anchorGridPos = e.Sim.State.Position;
                anchorOri = e.Sim.State.Orientation;
            }

            for (int i = 0; i < count; i++)
            {
                DemoStrafeImpactSpec spec = _demoStrafeScratch[i];
                Vec3 localOffset = new(spec.ForwardMeters, spec.LateralMeters, -spec.VerticalOffsetMeters);
                Vec3 gridOffset = anchorOri.Rotate(localOffset);
                Vec3 gridImpact = anchorGridPos + gridOffset;
                Vec3 pos = _renderOrigin.Globe is { } g
                    ? g.SurfaceAt(gridImpact.X, gridImpact.Y).ToEcef(new Vec3(0.0, 0.0, gridImpact.Z))
                    : gridImpact;
                _combat.SpawnDemoImpact(pos, spec.Kind, spec.AgeSeconds, spec.CaliberMm, spec.Explosive, spec.Seed);
            }
            return;
        }

        bool waterMode = string.Equals(_demoStrafeImpactsMode, "water", StringComparison.OrdinalIgnoreCase);
        Vec3 gridPos = _sim.State.Position;
        Vec3 noseEnu = _sim.State.Orientation.Rotate(Vec3.UnitX);
        double horizLen = System.Math.Sqrt(noseEnu.X * noseEnu.X + noseEnu.Y * noseEnu.Y);
        double fwdE = horizLen > 1e-4 ? noseEnu.X / horizLen : 0.0;
        double fwdN = horizLen > 1e-4 ? noseEnu.Y / horizLen : 1.0;
        double rightE = fwdN;
        double rightN = -fwdE;

        for (int i = 0; i < count; i++)
        {
            DemoStrafeImpactSpec spec = _demoStrafeScratch[i];
            double east = gridPos.X + fwdE * spec.ForwardMeters + rightE * spec.LateralMeters;
            double north = gridPos.Y + fwdN * spec.ForwardMeters + rightN * spec.LateralMeters;
            double surfaceZ = waterMode
                ? 0.0
                : (_ground is not null ? _ground.HeightAt(east, north) : 0.0);
            Vec3 simPos = _renderOrigin.Globe is { } globe
                ? globe.SurfaceAt(east, north).ToEcef(new Vec3(0.0, 0.0, surfaceZ))
                : new Vec3(east, north, surfaceZ);
            _combat.SpawnDemoImpact(simPos, spec.Kind, spec.AgeSeconds, spec.CaliberMm, spec.Explosive, spec.Seed);
        }
    }

    private void InitializeKneeboardCatalog(KneeboardMapPanel panel)
    {
        TerrainOrigin origin = _heightmap.Meta.Origin;
        AirfieldCatalog airfieldCatalog = Airfield.RegisteredCatalog;
        AirfieldPlacementSpec[] specs = Airfield.RegisteredAirfields;
        var airfields = new KneeboardAirfieldEntry[specs.Length];
        for (int i = 0; i < specs.Length; i++)
        {
            AirfieldPlacementSpec resolved = specs[i];
            AirfieldSpec? afSpec = airfieldCatalog.FindById(resolved.Id);
            string displayName = afSpec?.Name ?? resolved.Id;
            airfields[i] = new KneeboardAirfieldEntry(
                KneeboardMapModel.ShortenAirfieldName(displayName),
                resolved.CenterEast,
                resolved.CenterNorth,
                resolved.Latitude,
                resolved.Longitude,
                resolved.TrueHeadingDeg,
                resolved.LengthMeters,
                resolved.IsDefault,
                afSpec?.Tier ?? 1);
        }

        IReadOnlyList<StartLocationEntry> starts = TheatreCatalog.StartLocations;
        int cityCount = 0;
        for (int i = 0; i < starts.Count; i++)
        {
            if (starts[i].Kind == StartLocationKind.City)
            {
                cityCount++;
            }
        }

        var cities = new KneeboardCityEntry[cityCount];
        int cIdx = 0;
        for (int i = 0; i < starts.Count; i++)
        {
            StartLocationEntry entry = starts[i];
            if (entry.Kind != StartLocationKind.City)
            {
                continue;
            }

            var (east, north) = entry.ToLocalMeters(origin.Easting, origin.Northing);
            bool isCapital = entry.Id.StartsWith("capital-", StringComparison.OrdinalIgnoreCase);
            cities[cIdx++] = new KneeboardCityEntry(
                entry.Label,
                east,
                north,
                entry.Latitude,
                entry.Longitude,
                isCapital);
        }

        panel.Configure(_definition.DisplayName, airfields, cities);

        KneeboardZoomScale initialZoom = _kneeboardInitialZoom >= 0
            ? (KneeboardZoomScale)_kneeboardInitialZoom
            : (_hasScenarioOverride && _scenario.UseApproachGeometry
                ? KneeboardZoomScale.Approach
                : KneeboardZoomScale.Sector);
        panel.SetZoomScale(initialZoom);
    }

    private void SyncKneeboardPanel(double headingDeg, Vector2 hudViewport, bool paused)
    {
        if (_kneeboardPanel is null)
        {
            return;
        }

        bool show = _hudVisible && _kneeboardOpen && !paused;
        _kneeboardPanel.Visible = show;
        if (!show)
        {
            return;
        }

        double eastM = _sim.State.Position.X;
        double northM = _sim.State.Position.Y;
        bool useGlobe = _globeFlight is not null;
        double latDeg = 0.0;
        double lonDeg = 0.0;
        if (_globeFlight is { } gf)
        {
            latDeg = gf.PositionMsl.Latitude / GlobeGeodesy.Degrees;
            lonDeg = gf.PositionMsl.Longitude / GlobeGeodesy.Degrees;
        }

        double agl = _globeFlight?.HeightAboveGround
            ?? (_sim.State.AltitudeMeters - _ground.HeightAt(eastM, northM));

        double windFromDeg;
        double windSpeedMs;
        if (_weatherVisual?.LatestSample is { } wxSample)
        {
            windFromDeg = wxSample.WindDirectionDeg;
            windSpeedMs = wxSample.WindSpeedMs;
        }
        else if (!useGlobe)
        {
            KneeboardMapModel.ComputeWindFromEnu(
                _sim.WindVelocityEnu.X,
                _sim.WindVelocityEnu.Y,
                out windFromDeg,
                out windSpeedMs);
            if (windSpeedMs < 0.05 && _weatherPreset is not null)
            {
                windFromDeg = _weatherPreset.SurfaceWindDirectionDeg;
                windSpeedMs = _weatherPreset.SurfaceWindSpeedMs;
            }
        }
        else
        {
            windFromDeg = _weatherPreset?.SurfaceWindDirectionDeg ?? 0.0;
            windSpeedMs = _weatherPreset?.SurfaceWindSpeedMs ?? 0.0;
        }

        _kneeboardPanel.BeginEntities();

        for (int i = 0; i < _wingmen.Count; i++)
        {
            Wingman w = _wingmen[i];
            Vec3 wp = w.Sim.State.Position;
            double wLat = 0.0;
            double wLon = 0.0;
            double wHdg;
            if (w.Globe is { } wg)
            {
                wLat = wg.PositionMsl.Latitude / GlobeGeodesy.Degrees;
                wLon = wg.PositionMsl.Longitude / GlobeGeodesy.Degrees;
                wHdg = wg.TrueHeading / GlobeGeodesy.Degrees;
            }
            else
            {
                wHdg = HudCompassModel.HeadingDegreesFromEnuOrientation(w.Sim.State.Orientation);
            }

            _kneeboardPanel.AddEntity(new KneeboardEntityInput(
                KneeboardEntityKind.FriendlyWingman,
                wp.X, wp.Y, wLat, wLon, wHdg, Alive: true));
        }

        for (int i = 0; i < _enemies.Count; i++)
        {
            Enemy e = _enemies[i];
            if (e.Down)
            {
                continue;
            }

            Vec3 ep = e.Sim.State.Position;
            double eLat = 0.0;
            double eLon = 0.0;
            double eHdg;
            if (e.Globe is { } eg)
            {
                eLat = eg.PositionMsl.Latitude / GlobeGeodesy.Degrees;
                eLon = eg.PositionMsl.Longitude / GlobeGeodesy.Degrees;
                eHdg = eg.TrueHeading / GlobeGeodesy.Degrees;
            }
            else
            {
                eHdg = HudCompassModel.HeadingDegreesFromEnuOrientation(e.Sim.State.Orientation);
            }

            _kneeboardPanel.AddEntity(new KneeboardEntityInput(
                KneeboardEntityKind.EnemyFighter,
                ep.X, ep.Y, eLat, eLon, eHdg, Alive: true));
        }

        for (int i = 0; i < _bombers.Count; i++)
        {
            Bomber b = _bombers[i];
            if (b.Down)
            {
                continue;
            }

            Vec3 bp = b.Sim.State.Position;
            double bLat = 0.0;
            double bLon = 0.0;
            double bHdg;
            if (b.Globe is { } bg)
            {
                bLat = bg.PositionMsl.Latitude / GlobeGeodesy.Degrees;
                bLon = bg.PositionMsl.Longitude / GlobeGeodesy.Degrees;
                bHdg = bg.TrueHeading / GlobeGeodesy.Degrees;
            }
            else
            {
                bHdg = HudCompassModel.HeadingDegreesFromEnuOrientation(b.Sim.State.Orientation);
            }

            _kneeboardPanel.AddEntity(new KneeboardEntityInput(
                KneeboardEntityKind.Bomber,
                bp.X, bp.Y, bLat, bLon, bHdg, Alive: true));
        }

        for (int i = 0; i < _missionTargets.Count; i++)
        {
            DamageTarget t = _missionTargets[i];
            if (!t.Alive)
            {
                continue;
            }

            Vec3 tp = CombatGridPosition(t.Position);
            double tLat = 0.0;
            double tLon = 0.0;
            if (useGlobe)
            {
                GlobeGeodesy.Geodetic tg = GlobeGeodesy.FromEcef(t.Position);
                tLat = tg.Latitude / GlobeGeodesy.Degrees;
                tLon = tg.Longitude / GlobeGeodesy.Degrees;
            }

            _kneeboardPanel.AddEntity(new KneeboardEntityInput(
                KneeboardEntityKind.StrikeTarget,
                tp.X, tp.Y, tLat, tLon, 0.0, Alive: true));
        }

        float bottomReserve = _enginePanel.Visible
            ? _enginePanel.Size.Y * Mathf.Clamp(GameSettings.HudScale, 0.8f, 1.6f) + 30.0f
            : 0.0f;

        var snapshot = new KneeboardPlayerSnapshot(
            eastM,
            northM,
            latDeg,
            lonDeg,
            useGlobe,
            headingDeg,
            _sim.Telemetry.SpeedMs,
            _sim.State.AltitudeMeters,
            agl,
            windFromDeg,
            windSpeedMs,
            _atmosphere.SunElevationDegrees);

        _kneeboardPanel.SyncFrom(in snapshot, GameSettings.HudScale, hudViewport, bottomReserve);
    }

    private static void AppendTrimAxis(
        StringBuilder text, bool fitted, double value)
    {
        if (fitted)
        {
            AppendNumber(text, value, "+0.00;-0.00;0.00");
        }
        else
        {
            text.Append('—');
        }
    }

    /// <summary>
    /// Formats into the HUD builder without the intermediate string that
    /// <c>double.ToString(format)</c> would allocate (10 updates a second; spec 0009
    /// item 8). Keeps the current culture like ToString so the displayed digits do
    /// not change.
    /// </summary>
    private static void AppendNumber(StringBuilder text, double value,
        ReadOnlySpan<char> format)
    {
        Span<char> buffer = stackalloc char[32];
        if (value.TryFormat(buffer, out int written, format, CultureInfo.CurrentCulture))
        {
            text.Append(buffer[..written]);
        }
        else
        {
            text.Append(value.ToString(format.ToString(), CultureInfo.CurrentCulture));
        }
    }

    /// <summary>
    /// Rebuilds the per-kind HUD remaining counts from the loadout (spec 0011 S5b
    /// goal 4). The shared <see cref="StoreHudState"/> mirrors the
    /// <see cref="StoreSystem"/> release order so the counts stay in step.
    /// </summary>
    private void BuildStoreHud() => _storeHud.Build(_loadout);

    private static double NavigationDegrees(double radians)
    {
        double degrees = Math.Round(radians / GlobeGeodesy.Degrees);
        return degrees < 0 ? degrees + 360 : degrees;
    }

    private static MissionState CreateStrikeMission() => new()
    {
        Name = "Supply Dump Strike",
        Brief = "Destroy the three supply trucks east of the airfield, then land safely.",
        Objectives = new[]
        {
            new MissionObjective { Label = "Destroy the supply dump", Required = 3 },
            new MissionObjective { Label = "Land safely" },
        },
    };

    private void RunMissionTest()
    {
        _missionTestTick++;
        if (_missionTestTick == 30)
        {
            foreach (DamageTarget target in _missionTargets)
            {
                target.Health = 0.0;
            }

            foreach (Enemy enemy in _enemies)
            {
                enemy.Target.Health = 0.0;
            }

            foreach (Bomber bomber in _bombers)
            {
                bomber.Target.Health = 0.0;
            }
        }
        else if (_missionTestTick == 90)
        {
            double ground = _ground.HeightAt(Airfield.East, Airfield.North);
            _sim.State.Position = new Vec3(Airfield.East, Airfield.North, ground + 0.05);
            _sim.State.VelocityEnu = Vec3.Zero;
            _sim.State.AngularVelocityBody = Vec3.Zero;
            _sim.State.Orientation = Quat.FromHeading(0.0);
            _globeFlight?.ResetPoseFromGrid(_sim.State, _definition);
            _throttle = 0.0;
            _brake = 1.0;
            _brakeLeft = 0.0;
            _brakeRight = 0.0;
            _gearTarget = 1.0;
            _flapTarget = 1.0;
            // Airborne starts begin gear-up now; seed a landing configuration for
            // the forced mission-test touchdown.
            _sim.SetGearAndFlaps(1.0, 1.0);
        }
        else if (_missionTestTick >= 600)
        {
            GD.Print($"[mission-test] complete={_mission?.Complete} " +
                     $"failed={_mission?.Failed} " +
                     $"objective0={_mission?.Objectives[0].Progress}/{_mission?.Objectives[0].Required} " +
                     $"landed={_mission?.Objectives[1].Progress} " +
                     $"bombers={_bombers.Count} " +
                     $"elapsed={_mission?.ElapsedText()}");
            _quitAfterInit = true;
            GetTree().Quit(_globe && _mission?.Complete != true ? 1 : 0);
        }
    }

    /// <summary>Predicted forward travel of a bomb released now (vacuum fall time from the
    /// current height above the target and vertical speed, scaled by the measured drag factor).</summary>
    private double StrikePredictedBombRange()
    {
        double ground = _globe
            ? _ground.HeightAt(StrikeTargetEast, StrikeTargetNorth)
            : _heightmap.HeightAt(StrikeTargetEast, StrikeTargetNorth);
        double agl = DeterministicMath.Max(1.0, _sim.State.Position.Z - ground);
        double vz = _sim.State.VelocityEnu.Z;
        double fallSeconds = (vz + DeterministicMath.Sqrt(vz * vz + 2.0 * Isa.Gravity * agl)) / Isa.Gravity;
        return StrikeBombRangeFactor * _sim.State.VelocityEnu.Y * fallSeconds;
    }

    /// <summary>
    /// Scripted strike-test pass (spec 0011 S5b rework goal 1): the P-47 flies the real
    /// simulator with a level-flight autopilot (scripted controls through the normal
    /// <see cref="AircraftSimulator.Step"/> path, exactly like <c>--takeoff-test</c> — not a
    /// kinematic pose). It holds the release altitude and a north heading, releases the
    /// 2x500lb pair with <c>Controls.Release</c> on the predicted impact (<see cref="StrikePredictedBombRange"/>), and the
    /// report logs the stores before/after, each detonation position and the hits. The state
    /// is a pure function of the fixed-step tick, so two runs are identical.
    /// </summary>
    private void RunStrikeTest()
    {
        _strikeTestTick++;

        // Level-flight autopilot (the BomberPilot law without its low-altitude pitch-up):
        // hold the release altitude and a north heading with shallow corrections. It is a
        // pure function of the current state, so the pass is deterministic.
        Vec3 forward = _sim.State.Orientation.Rotate(Vec3.UnitX);
        Vec3 right = _sim.State.Orientation.Rotate(Vec3.UnitY);
        Vec3 up = -_sim.State.Orientation.Rotate(Vec3.UnitZ);
        double heading = DeterministicMath.Atan2(forward.X, forward.Y);
        double pitch = DeterministicMath.Atan2(forward.Z, DeterministicMath.Sqrt(
            forward.X * forward.X + forward.Y * forward.Y));
        double bank = DeterministicMath.Atan2(-right.Z, up.Z);
        // Hold the ground track on the StrikeEast line, not only a north heading: with the
        // spec 0012 adverse-yaw/torque data the P-47 drifts sideways on a heading hold, which
        // moved the bombs ~9 m off the target line (1/3 hits). Steer back onto the line with a
        // bounded cross-track course correction (400 m look-ahead, at most ~6 deg).
        double crossTrack = StrikeEast - _sim.State.Position.X;
        // A constant torque/yaw disturbance leaves a proportional law banked off the line, so
        // integrate the cross-track error (bounded) into the desired course.
        _strikeTrackIntegral = DeterministicMath.Clamp(
            _strikeTrackIntegral + crossTrack * (1.0 / 240.0), -400.0, 400.0);
        double desiredHeading = DeterministicMath.Clamp(
            crossTrack / 400.0 + _strikeTrackIntegral * 0.0004, -0.15, 0.15);
        // Steer the ground track (velocity direction), not the nose: with sideslip the nose
        // can point north while the aircraft (and the released bombs) move west.
        double course = DeterministicMath.Atan2(
            _sim.State.VelocityEnu.X, _sim.State.VelocityEnu.Y);
        double headingError = NormalizeAngle(desiredHeading - course);
        double altitudeError = _strikeHoldAltitude - _sim.State.Position.Z;
        double desiredPitch = DeterministicMath.Clamp(altitudeError * 0.008, -0.11, 0.11);
        double bankError = headingError * 1.1 - bank;
        // Integral aileron trim holds off the steady propeller-torque roll.
        _strikeAileronTrim = DeterministicMath.Clamp(
            _strikeAileronTrim + bankError * 3.0 * (1.0 / 240.0), -0.3, 0.3);
        _aileron = DeterministicMath.Clamp(
            bankError * 1.4 + _strikeAileronTrim - _sim.State.AngularVelocityBody.X * 0.30,
            -1.0, 1.0);
        _elevator = DeterministicMath.Clamp(
            (desiredPitch - pitch) * 2.2 - _sim.State.AngularVelocityBody.Y * 0.45,
            -1.0, 1.0);
        _rudder = DeterministicMath.Clamp(
            headingError * 0.12 - _sim.State.AngularVelocityBody.Z * 0.30, -0.5, 0.5);
        _throttle = 0.70;

        double north = _sim.State.Position.Y;
        if (!_strikeReleased && north + StrikePredictedBombRange() >= StrikeTargetNorth)
        {
            // Capture the HUD line before the release step (full loadout) and release the
            // pair through the normal Controls.Release path into _sim.Step.
            _strikeStoresBefore = StoreLine();
            _release = true;
            _strikeReleased = true;
            _strikeReleaseTick = _tick;
            _strikeReleaseEast = _sim.State.Position.X;
            _strikeReportTick = _strikeReleaseTick + StrikeReportDelayTicks;
            if (_strikeShotsDir is not null)
            {
                // release.jpg 0.3 s after release; falling.jpg halfway down the ~7.3 s fall.
                ScheduleStrikeShot(StrikeShotKind.Release, _strikeReleaseTick + 72);
                ScheduleStrikeShot(StrikeShotKind.Falling, _strikeReleaseTick + 876);
            }

            GD.Print($"[strike-test] release tick={_tick} east={_sim.State.Position.X:F1} north={north:F1} "
                + $"veast={_sim.State.VelocityEnu.X:F2} "
                + $"alt={_sim.State.Position.Z:F1} speed={_sim.Telemetry.SpeedMs:F1} "
                + $"stores_before='{_strikeStoresBefore}'");
        }
        else if (_strikeReleased && !_strikeAfterCaptured)
        {
            // The next tick the HUD mirror has applied the release: capture the after line.
            _strikeStoresAfter = StoreLine();
            _strikeAfterCaptured = true;
            GD.Print($"[strike-test] stores_after='{_strikeStoresAfter}'");
        }

        if (!_strikeReported && _strikeReportTick >= 0 && _tick >= _strikeReportTick)
        {
            _strikeReported = true;
            int hits = 0;
            foreach (DamageTarget target in _missionTargets)
            {
                if (!target.Alive)
                {
                    hits++;
                }
            }

            _strikeHits = hits;
            var text = new System.Text.StringBuilder();
            text.Append($"[strike-test] hits={hits}/{_missionTargets.Count} " +
                        $"detonations={_strikeDetonations.Count} " +
                        $"remaining={_sim.Stores.RemainingStores} " +
                        $"stores_before='{_strikeStoresBefore}' " +
                        $"stores_after='{_strikeStoresAfter}'");
            for (int i = 0; i < _strikeDetonations.Count; i++)
            {
                Vec3 p = _strikeDetonations[i];
                text.Append($" d{i}=({p.X:F0},{p.Y:F0})");
            }

            GD.Print(text.ToString());
            _quitAfterInit = true;
            GetTree().Quit(_globe && (hits != _missionTargets.Count || _strikeDetonations.Count != 2) ? 1 : 0);
        }
    }

    private static double NormalizeAngle(double angle)
    {
        while (angle > DeterministicMath.Pi)
        {
            angle -= DeterministicMath.TwoPi;
        }

        while (angle < -DeterministicMath.Pi)
        {
            angle += DeterministicMath.TwoPi;
        }

        return angle;
    }

    private void RunDestructionTestControls()
    {
        Vec3 forward = _sim.State.Orientation.Rotate(Vec3.UnitX);
        Vec3 right = _sim.State.Orientation.Rotate(Vec3.UnitY);
        Vec3 up = -_sim.State.Orientation.Rotate(Vec3.UnitZ);
        double pitch = DeterministicMath.Atan2(forward.Z, DeterministicMath.Sqrt(
            forward.X * forward.X + forward.Y * forward.Y));
        double bank = DeterministicMath.Atan2(-right.Z, up.Z);
        double crossTrack = DestructionTestStartEast - _sim.State.Position.X;
        _destructionTestTrackIntegral = DeterministicMath.Clamp(
            _destructionTestTrackIntegral + crossTrack * (1.0 / 240.0), -400.0, 400.0);
        double desiredHeading = DeterministicMath.Clamp(
            crossTrack / 400.0 + _destructionTestTrackIntegral * 0.0004, -0.15, 0.15);
        double course = DeterministicMath.Atan2(
            _sim.State.VelocityEnu.X, _sim.State.VelocityEnu.Y);
        double headingError = NormalizeAngle(desiredHeading - course);
        double altitudeError = _destructionTestHoldAltitude - _sim.State.Position.Z;
        double desiredPitch = DeterministicMath.Clamp(altitudeError * 0.008, -0.11, 0.11);
        double bankError = headingError * 1.1 - bank;
        _destructionTestAileronTrim = DeterministicMath.Clamp(
            _destructionTestAileronTrim + bankError * 3.0 * (1.0 / 240.0), -0.3, 0.3);
        _aileron = DeterministicMath.Clamp(
            bankError * 1.4 + _destructionTestAileronTrim - _sim.State.AngularVelocityBody.X * 0.30,
            -1.0, 1.0);
        _elevator = DeterministicMath.Clamp(
            (desiredPitch - pitch) * 2.2 - _sim.State.AngularVelocityBody.Y * 0.45,
            -1.0, 1.0);
        _rudder = DeterministicMath.Clamp(
            headingError * 0.12 - _sim.State.AngularVelocityBody.Z * 0.30, -0.5, 0.5);
        _throttle = 0.75;
        _gearTarget = 0.0;
        _flapTarget = 0.0;

        // Ticks 10..69: fire 20mm cannons over Caen and assert zero building damage.
        _fire = _tick is >= 10 and < 70;
        if (!_destructionTestGunChecked && _tick >= 75 && _sessionDestructionState is not null)
        {
            _destructionTestGunChecked = true;
            if (_sessionDestructionState.TotalTrackedBuildings != 0
                || _sessionDestructionState.StateHash() != _destructionEmptyHash)
            {
                _destructionTestDone = true;
                GD.PushError("[destruction-test] FAIL: gun/cannon fire damaged buildings (must be bombs/rockets only).");
                _quitAfterInit = true;
                GetTree().Quit(1);
                return;
            }
        }

        if (!_destructionTestReleased && _tick >= 80)
        {
            _release = true;
            _destructionTestReleased = true;
        }
        else if (_destructionTestReleased && _tick > 82)
        {
            _release = false;
        }
    }

    private void VerifyAndQuitDestructionTest()
    {
        _destructionTestDone = true;
        _quitAfterInit = true;

        bool Fail(string msg)
        {
            GD.PushError($"[destruction-test] FAIL: {msg}");
            _quitAfterInit = true;
            GetTree().Quit(1);
            return false;
        }

        if (_obstacles is not StructureObstacleField field)
        {
            Fail("StructureObstacleField not loaded (normandy-1944 bundle required).");
            return;
        }

        if (_sessionDestructionState is null || _sessionDamageResolver is null)
        {
            Fail("Single-player destruction state/resolver was not initialized.");
            return;
        }

        if (!_structures.IsEnabled)
        {
            Fail("StructureStreamer is disabled.");
            return;
        }

        if (!_destructionTestGunChecked || _destructionTestDetonations.Count == 0)
        {
            Fail("Missing gun-immunity check or bomb detonation.");
            return;
        }

        (Vec3 rawDetPos, double detRadius, double detExplosiveKg, uint detTick) = _destructionTestDetonations[0];
        Vec3 localDetPos = rawDetPos;
        if (_globe && !GlobeStructureImpactAdapter.TryEcefToTheatreLocal(
                rawDetPos, _heightmap.Meta.Origin, GlobeRender.Datum, out localDetPos))
        {
            Fail("Could not map --globe detonation back to theatre-local coordinates.");
            return;
        }

        int detCellX = (int)System.Math.Floor(localDetPos.X / WorldDestructionState.CellSizeMeters);
        int detCellY = (int)System.Math.Floor(localDetPos.Y / WorldDestructionState.CellSizeMeters);
        if (detCellX != 0 || detCellY != -3)
        {
            Fail($"Expected Caen detonation in cell (0,-3), got ({detCellX},{detCellY}) at ({localDetPos.X:F1},{localDetPos.Y:F1}).");
            return;
        }

        uint cellRev = _sessionDestructionState.GetCellRevision(detCellX, detCellY);
        int tracked = _sessionDestructionState.GetCellTrackedCount(detCellX, detCellY);
        if (cellRev < 1 || tracked < 3)
        {
            Fail($"Expected cell (0,-3) rev>=1 and tracked>=3, got rev={cellRev} tracked={tracked}.");
            return;
        }

        Span<CellBuildingDamageSample> samples = stackalloc CellBuildingDamageSample[WorldDestructionState.DefaultMaxTrackedPerCell];
        int sampleCount = _sessionDestructionState.CopyCellBuildingDamageSamples(detCellX, detCellY, samples);
        int lightCount = 0;
        int guttedCount = 0;
        int rubbleCount = 0;
        int fireCount = 0;
        for (int i = 0; i < sampleCount; i++)
        {
            switch (samples[i].Flags.Stage)
            {
                case DamageStage.Light: lightCount++; break;
                case DamageStage.Gutted: guttedCount++; break;
                case DamageStage.Rubble: rubbleCount++; break;
            }
            if (samples[i].Flags.Fire is FireState.ActiveFire or FireState.Smouldering)
            {
                fireCount++;
            }
        }

        if (lightCount < 1 || guttedCount < 1 || rubbleCount < 1)
        {
            Fail($"Expected Light>=1, Gutted>=1, Rubble>=1 in Caen cell (0,-3), got Light={lightCount} Gutted={guttedCount} Rubble={rubbleCount}.");
            return;
        }

        // Verify StructureStreamer L0/L1 overlay + L2 block mask rendering hooks updated.
        StructureStreamer.DestructionRenderDiagnostics renderDiag = _structures.GetDestructionDiagnostics();
        if (_structures.ResidentCells < 1 || renderDiag.ResidentCellsWithOverlays < 1 || renderDiag.OverlayInstanceCount < 1)
        {
            Fail($"Expected StructureStreamer L0/L1 overlays committed, got tick={_tick} postDet={_destructionTestPostDetTicks} det=({detCellX},{detCellY}) rev={cellRev} tracked={tracked} light={lightCount} gutted={guttedCount} rubble={rubbleCount} cells={_structures.ResidentCells} blocks={_structures.ResidentBlocks} pending={_structures.PendingCount} dirtyCell={renderDiag.DirtyCellQueue} dirtyBlock={renderDiag.DirtyBlockQueue} overlayCells={renderDiag.ResidentCellsWithOverlays} overlays={renderDiag.OverlayInstanceCount} blocksWithMask={renderDiag.ResidentBlocksWithMask}.");
            return;
        }
        if (renderDiag.ResidentBlocksWithMask < 1)
        {
            Fail($"Expected L2 block damage mask applied, got blocksWithMask={renderDiag.ResidentBlocksWithMask}.");
            return;
        }

        // Find a Rubble building in the blast radius to verify swept fly-through above 2.2 m passes & below 2.2 m crashes.
        ObstacleRadiusHit[] hitScratch = new ObstacleRadiusHit[256];
        field.DamageReader = null;
        int nearBoxes = field.QueryRadius(localDetPos, detRadius * 2.2, hitScratch);
        field.DamageReader = _sessionDestructionState;

        bool foundFlyThroughBox = false;
        ObstacleBox targetBox = default;
        for (int i = 0; i < nearBoxes; i++)
        {
            ref readonly ObstacleBox candidate = ref hitScratch[i].Box;
            if (candidate.IsLandmark || candidate.IsDeferredBridgeOrDam || !candidate.IsDestructible)
            {
                continue;
            }
            if (candidate.TopZ - candidate.BaseZ < 7.0)
            {
                continue;
            }

            BuildingDamageFlags f = _sessionDestructionState.GetBuildingFlags(
                hitScratch[i].CellX, hitScratch[i].CellY, candidate.BuildingId,
                hitScratch[i].LocalEastM, hitScratch[i].LocalNorthM);
            if (f.Stage != DamageStage.Rubble)
            {
                continue;
            }

            double cClearAlt = candidate.BaseZ + 4.5;
            double cImpactAlt = candidate.BaseZ + 1.0;
            double halfSpan = System.Math.Max(candidate.HalfLength, candidate.HalfWidth) + 2.0;
            var cFrom = new Vec3(candidate.CentreEast, candidate.CentreNorth - halfSpan, cClearAlt);
            var cTo = new Vec3(candidate.CentreEast, candidate.CentreNorth + halfSpan, cClearAlt);
            var cLowFrom = new Vec3(candidate.CentreEast, candidate.CentreNorth - halfSpan, cImpactAlt);
            var cLowTo = new Vec3(candidate.CentreEast, candidate.CentreNorth + halfSpan, cImpactAlt);
            field.DamageReader = null;
            bool intactHit = field.SegmentHits(cFrom, cTo, out _);
            field.DamageReader = _sessionDestructionState;
            bool ruinClear = !field.SegmentHits(cFrom, cTo, out _);
            bool ruinLowHit = field.SegmentHits(cLowFrom, cLowTo, out _);
            if (intactHit && ruinClear && ruinLowHit)
            {
                targetBox = candidate;
                foundFlyThroughBox = true;
                break;
            }
        }

        if (!foundFlyThroughBox)
        {
            Fail("Could not find a Rubble building >= 7 m tall in Caen blast zone passing intact/ruin segment checks.");
            return;
        }

        double clearAlt = targetBox.BaseZ + 4.5;
        double impactAlt = targetBox.BaseZ + 1.0;
        var ruinIndex = new ObstacleIndex(new[] { targetBox }, 32.0)
        {
            DamageReader = _sessionDestructionState,
        };
        var levelGround = new ConstantGroundSurface(targetBox.BaseZ - 5.0);
        AircraftDefinition trainer = AircraftDefinition.TrainingAircraft;
        var flyHigh = new AircraftSimulator(
            trainer,
            AircraftState.CreateAirborne(trainer, clearAlt, 120.0, 0.0, targetBox.CentreEast, targetBox.CentreNorth - 30.0),
            levelGround,
            obstacles: ruinIndex);
        var flyLow = new AircraftSimulator(
            trainer,
            AircraftState.CreateAirborne(trainer, impactAlt, 120.0, 0.0, targetBox.CentreEast, targetBox.CentreNorth - 30.0),
            levelGround,
            obstacles: ruinIndex);
        for (int s = 0; s < 120; s++)
        {
            flyHigh.Step(new Controls(Throttle: 0.8, GearDown: 0.0), PhysicsDt);
            flyLow.Step(new Controls(Throttle: 0.8, GearDown: 0.0), PhysicsDt);
        }

        if (flyHigh.Crashed)
        {
            Fail($"Fly-through above 2.2 m rubble crashed unexpectedly at agl={clearAlt - targetBox.BaseZ:F1}m.");
            return;
        }
        if (!flyLow.Crashed)
        {
            Fail($"Fly-through below 2.2 m rubble did not crash at agl={impactAlt - targetBox.BaseZ:F1}m.");
            return;
        }

        // Verify deterministic StateHash & CellWireStateHash across independent replay of all recorded detonations.
        ulong liveStateHash = _sessionDestructionState.StateHash();
        ulong liveCellHash = _sessionDestructionState.CellWireStateHash(detCellX, detCellY);
        DestructionConfig cfg = StructureObstacleBootstrap.LoadDestructionConfig();
        var replayState = new WorldDestructionState(cfg);
        replayState.Prewarm(16, entriesPerCell: 128, landmarkCount: 16);
        field.DamageReader = replayState;
        IDestructibleObstacleField replayField = _globe
            ? new FrameProjectedObstacleField(
                field,
                new GlobeEcefObstacleMapper(
                    _heightmap.Meta.Origin.Easting,
                    _heightmap.Meta.Origin.Northing,
                    GlobeRender.Datum))
            : field;
        var replayResolver = new StructureDamageResolver(replayField, replayState);
        foreach ((Vec3 pos, double rad, double expKg, uint t) in _destructionTestDetonations)
        {
            replayResolver.ResolveDetonation(pos, rad, expKg, t);
        }
        replayState.StepFire((uint)_tick);
        ulong replayStateHash = replayState.StateHash();
        ulong replayCellHash = replayState.CellWireStateHash(detCellX, detCellY);
        if (replayStateHash != liveStateHash || replayCellHash != liveCellHash)
        {
            field.DamageReader = _sessionDestructionState;
            Fail($"Hash mismatch: live={liveStateHash:X16}/{liveCellHash:X16} vs replay={replayStateHash:X16}/{replayCellHash:X16}.");
            return;
        }

        // Verify landmark progression (caen-castle Intact -> Light -> Gutted -> Rubble while pegasus-bridge stays Intact).
        ulong castleKey = 0;
        (double East, double North) castlePos = default;
        ulong bridgeKey = 0;
        (double East, double North) bridgePos = default;
        foreach ((ulong key, (double East, double North) pos) in field.LandmarkPositions)
        {
            if (castleKey == 0 && pos.East is > 650 and < 850 && pos.North is > -3750 and < -3550)
            {
                castleKey = key;
                castlePos = pos;
            }
            if (bridgeKey == 0 && pos.East is > 6800 and < 7000 && pos.North is > 2650 and < 2850)
            {
                bridgeKey = key;
                bridgePos = pos;
            }
        }

        if (castleKey == 0 || bridgeKey == 0)
        {
            field.DamageReader = _sessionDestructionState;
            Fail($"Missing normandy landmark positions (castle={castleKey:X16}, bridge={bridgeKey:X16}).");
            return;
        }

        var lmState = new WorldDestructionState(cfg);
        field.DamageReader = lmState;
        var lmResolver = new StructureDamageResolver(field, lmState);
        double castleGround = _ground.HeightAt(castlePos.East, castlePos.North);
        double bridgeGround = _ground.HeightAt(bridgePos.East, bridgePos.North);

        // Multiple 500 lb hits on caen-castle advance Intact -> Light -> Gutted -> Rubble; pegasus-bridge stays Intact.
        bool sawLmLight = false, sawLmGutted = false, sawLmRubble = false;
        for (int hit = 1; hit <= 8; hit++)
        {
            lmResolver.ResolveDetonation(new Vec3(castlePos.East, castlePos.North, castleGround), 17.0, 102.0, (uint)hit);
            DamageStage st = lmState.GetLandmarkFlags(castleKey).Stage;
            if (st == DamageStage.Light) sawLmLight = true;
            if (st == DamageStage.Gutted) sawLmGutted = true;
            if (st == DamageStage.Rubble) { sawLmRubble = true; break; }
        }
        lmResolver.ResolveDetonation(new Vec3(bridgePos.East, bridgePos.North, bridgeGround), 42.0, 1360.0, 20u);
        if (!sawLmLight || !sawLmGutted || !sawLmRubble || lmState.GetLandmarkFlags(bridgeKey) != BuildingDamageFlags.Intact)
        {
            field.DamageReader = _sessionDestructionState;
            Fail($"Landmark progression/bridge check failed: light={sawLmLight} gutted={sawLmGutted} rubble={sawLmRubble} bridge={lmState.GetLandmarkFlags(bridgeKey)}.");
            return;
        }

        // Verify --globe ECEF impact adapter parity against the real StructureObstacleField.
        var globeState = new WorldDestructionState(cfg);
        field.DamageReader = globeState;
        var globeField = new FrameProjectedObstacleField(
            field,
            new GlobeEcefObstacleMapper(
                _heightmap.Meta.Origin.Easting,
                _heightmap.Meta.Origin.Northing,
                GlobeRender.Datum));
        var globeResolver = new StructureDamageResolver(globeField, globeState);
        GlobeGeodesy.Geodetic detGeo = GlobeRender.Datum.ToEllipsoidal(
            GlobeGeodesy.Unproject(
                _heightmap.Meta.Origin.Easting + localDetPos.X,
                _heightmap.Meta.Origin.Northing + localDetPos.Y,
                localDetPos.Z));
        Vec3 detEcef = GlobeGeodesy.ToEcef(detGeo);
        globeResolver.ResolveDetonation(detEcef, detRadius, detExplosiveKg, detTick);
        if (globeState.GetCellTrackedCount(detCellX, detCellY) < 1)
        {
            field.DamageReader = _sessionDestructionState;
            Fail("Globe ECEF impact bridge produced zero damaged buildings.");
            return;
        }

        // Verify Reset() cleanup restores empty state & hash.
        lmState.Reset();
        if (lmState.ActiveCellCount != 0 || lmState.TotalTrackedBuildings != 0
            || lmState.TrackedLandmarkCount != 0 || lmState.StateHash() != _destructionEmptyHash)
        {
            field.DamageReader = _sessionDestructionState;
            Fail("WorldDestructionState.Reset() did not restore clean empty state.");
            return;
        }

        field.DamageReader = _sessionDestructionState;
        GD.Print(FormattableString.Invariant(
            $"[destruction-test] PASS cell=({detCellX},{detCellY}) rev={cellRev} tracked={tracked} light={lightCount} gutted={guttedCount} rubble={rubbleCount} fires={fireCount} overlays={renderDiag.OverlayInstanceCount} blocksWithMask={renderDiag.ResidentBlocksWithMask} fxEmitters={_structureDamageFx?.ActiveEmitterCount ?? 0} flyHighCrashed={flyHigh.Crashed} flyLowCrashed={flyLow.Crashed} hash={liveStateHash:X16} cellHash={liveCellHash:X16}"));
        _quitAfterInit = true;
        GetTree().Quit(0);
    }

    private sealed class ConstantGroundSurface(double heightM) : IGroundSurface
    {
        public double HeightAt(double eastMeters, double northMeters) => heightM;
    }

    /// <summary>The current "STORES ..." HUD line (or a placeholder when there is none).</summary>
    private string StoreLine()
    {
        var sb = new System.Text.StringBuilder();
        _storeHud.AppendTo(sb);
        string line = sb.ToString();
        return line.Length > 0 ? line.TrimEnd('\n') : "(no stores)";
    }

    private void ScheduleStrikeShot(StrikeShotKind kind, int tick)
    {
        string file = kind switch
        {
            StrikeShotKind.Release => "release.jpg",
            StrikeShotKind.Falling => "falling.jpg",
            StrikeShotKind.Detonation => "detonation.jpg",
            StrikeShotKind.Closeup => "closeup.jpg",
            StrikeShotKind.Fading => "fading.jpg",
            _ => "aftermath.jpg",
        };
        _strikeShots.Add(new StrikeShot { Kind = kind, File = file, Tick = tick });
        GD.Print($"[strike-shots] scheduled {file} tick={tick}");
    }

    /// <summary>
    /// Sets the scripted camera for the next strike-test shot (spec 0011 S5b rework goal 2)
    /// in the half second before its tick, so the capture at the tick uses the framed view.
    /// </summary>
    private void UpdateStrikeShotCamera()
    {
        _camPosOverride = null;
        _camTargetOverride = null;
        _camFovOverride = null;
        if (_strikeShotsDir is null || _strikeShots.Count == 0)
        {
            return;
        }

        StrikeShot? next = null;
        for (int i = 0; i < _strikeShots.Count; i++)
        {
            StrikeShot s = _strikeShots[i];
            if (s.Captured)
            {
                continue;
            }

            if (next is null || s.Tick < next.Tick)
            {
                next = s;
            }
        }

        if (next is null || _tick < next.Tick - 120 || _tick > next.Tick + 20)
        {
            return;
        }

        switch (next.Kind)
        {
            case StrikeShotKind.Release:
                ComputeReleaseCamera();
                break;
            case StrikeShotKind.Falling:
                ComputeFallingCamera();
                break;
            case StrikeShotKind.Closeup:
                ComputeCloseupCamera();
                break;
            default:
                ComputeGroundCamera();
                break;
        }
    }

    private void ComputeReleaseCamera()
    {
        Vector3 planePos = SimBridge.ToGodot(_sim.State.Position, _renderOrigin);
        Basis basis = SimBridge.ToGodot(_sim.State.Orientation);
        // 13 m behind, 6 m below and 8 m to the right of the P-47, looking at the bomb
        // pair just after release so both 500 lb bombs read against the sky (a camera
        // directly on the tail axis sees them end-on and they disappear into the fuselage).
        Vector3 bombMid = planePos - Vector3.Up * 1.5f;
        if (_sim.Stores.FallingCount > 0)
        {
            Vec3 b0 = _sim.Stores.FallingPositionAt(0);
            Vec3 b1 = _sim.Stores.FallingCount > 1
                ? _sim.Stores.FallingPositionAt(1) : b0;
            bombMid = CombatRenderPosition((b0 + b1) * 0.5);
        }

        _camPosOverride = planePos + basis.Z * 13.0f + basis.X * 8.0f
            - Vector3.Up * 6.0f;
        _camTargetOverride = bombMid;
        _camFovOverride = 55.0f;
    }

    private void ComputeFallingCamera()
    {
        Vec3 b0 = _sim.Stores.FallingPositionAt(0);
        Vec3 b1 = _sim.Stores.FallingCount > 1 ? _sim.Stores.FallingPositionAt(1) : b0;
        Vec3 bombMid = new Vec3(
            (b0.X + b1.X) * 0.5, (b0.Y + b1.Y) * 0.5, (b0.Z + b1.Z) * 0.5);
        Vector3 bombG = CombatRenderPosition(bombMid);
        Vector3 clusterG = SimBridge.ToGodot(ClusterCenter(), _renderOrigin);
        // 17 m from the bomb pair (10 m abeam, 13 m astern, 5 m above), seen ~37 deg
        // off the tail so the AN-M64s are side-on (~23 px) with the ground cluster still
        // in the same frame. A 60 m abeam camera puts the cluster ~90 deg off the eye line.
        _camPosOverride = bombG + new Vector3(-10.0f, 5.0f, 13.0f);
        _camTargetOverride = clusterG + new Vector3(0.0f, 8.0f, 0.0f);
        _camFovOverride = 72.0f;
    }

    private void ComputeGroundCamera()
    {
        Vector3 clusterG = SimBridge.ToGodot(ClusterCenter(), _renderOrigin);
        // ~150 m from the cluster, 40 m up, from the south-east so the trucks are seen
        // three-quarter (length and width) rather than end-on. A 42 deg lens (screenshot
        // only) makes the 6 m trucks, the 13 m flash and the smoke column dominate.
        _camPosOverride = clusterG + new Vector3(70.0f, 40.0f, 140.0f);
        _camTargetOverride = clusterG + new Vector3(0.0f, 6.0f, 0.0f);
        _camFovOverride = 42.0f;
    }

    private void ComputeCloseupCamera()
    {
        Vector3 clusterG = SimBridge.ToGodot(ClusterCenter(), _renderOrigin);
        // ~60 m from the cluster, 22 m up, aimed at the lower-mid smoke column so both the
        // ground blast/dust base and the rising billowing plume fill the frame.
        _camPosOverride = clusterG + new Vector3(26.0f, 22.0f, 52.0f);
        _camTargetOverride = clusterG + new Vector3(0.0f, 18.0f, 0.0f);
        _camFovOverride = 46.0f;
    }

    private Vec3 ClusterCenter()
    {
        if (_missionTargets.Count == 0)
        {
            return new Vec3(906.0, 7150.0, 0.0);
        }

        double x = 0.0;
        double y = 0.0;
        double z = 0.0;
        for (int i = 0; i < _missionTargets.Count; i++)
        {
            Vec3 p = CombatGridPosition(_missionTargets[i].Position);
            x += p.X;
            y += p.Y;
            z += p.Z;
        }

        int n = _missionTargets.Count;
        return new Vec3(x / n, y / n, z / n);
    }

    private void UpdateStrikeShots()
    {
        for (int i = 0; i < _strikeShots.Count; i++)
        {
            StrikeShot s = _strikeShots[i];
            // Capture on the first frame at or after the shot tick (a frame hitch can make
            // the fixed step jump by two, so an exact-equality test would miss the shot).
            if (s.Captured || s.Tick > _tick)
            {
                continue;
            }

            s.Captured = true;
            string path = System.IO.Path.Combine(_strikeShotsDir!, s.File);
            Vector3 cam = _camera.GlobalPosition;
            string target = _camTargetOverride is { } t
                ? $"({t.X:F1},{t.Y:F1},{t.Z:F1})" : "(chase)";
            GD.Print($"[strike-shots] capture {s.File} tick={_tick} "
                + $"cam=({cam.X:F1},{cam.Y:F1},{cam.Z:F1}) target={target}");
            CaptureScreenshot(path, quit: false);
        }
    }

    // --- Defensive gunners: scripted fighter attack + framed captures (spec 0011 S2b) ---

    /// <summary>
    /// Flies the scripted curve-of-pursuit attack on the B-17G box (spec 0011 S2b goal 5).
    /// The controls are a pure function of the current state (like <see cref="RunStrikeTest"/>),
    /// so two runs are bit-identical. It also schedules the three framed captures (when
    /// <c>--gunner-shots</c> is set) and prints the per-mount report at the report tick.
    /// </summary>
    private void RunGunnerTest()
    {
        if (_bombers.Count == 0)
        {
            return;
        }

        Bomber lead = _bombers[0];
        Vec3 toTarget = lead.Sim.State.Position - _sim.State.Position;
        Vec3 forward = _sim.State.Orientation.Rotate(Vec3.UnitX);
        Vec3 right = _sim.State.Orientation.Rotate(Vec3.UnitY);
        Vec3 up = -_sim.State.Orientation.Rotate(Vec3.UnitZ);
        double desiredHeading = DeterministicMath.Atan2(toTarget.X, toTarget.Y);
        double currentHeading = DeterministicMath.Atan2(forward.X, forward.Y);
        double headingError = NormalizeAngle(desiredHeading - currentHeading);
        double horizontal = DeterministicMath.Sqrt(
            toTarget.X * toTarget.X + toTarget.Y * toTarget.Y);
        double desiredPitch = DeterministicMath.Atan2(toTarget.Z, horizontal);
        double currentPitch = DeterministicMath.Atan2(
            forward.Z, DeterministicMath.Sqrt(forward.X * forward.X + forward.Y * forward.Y));
        double pitchError = desiredPitch - currentPitch;
        double bank = DeterministicMath.Atan2(-right.Z, up.Z);

        _aileron = DeterministicMath.Clamp(
            (headingError * 1.2 - bank) * 1.4 - _sim.State.AngularVelocityBody.X * 0.30,
            -1.0, 1.0);
        _elevator = DeterministicMath.Clamp(
            pitchError * 2.5 - _sim.State.AngularVelocityBody.Y * 0.5, -1.0, 1.0);
        _rudder = DeterministicMath.Clamp(
            headingError * 0.12 - _sim.State.AngularVelocityBody.Z * 0.30, -0.5, 0.5);
        _throttle = 1.0;

        if (_gunnerShotsDir is not null)
        {
            double range = toTarget.Length;
            if (!_gunnerBoxShotScheduled && range <= 900.0)
            {
                _gunnerBoxShotScheduled = true;
                ScheduleGunnerShot(GunnerShotKind.BoxFire, _tick + 30);
            }

            if (!_gunnerTailShotScheduled && range <= 350.0)
            {
                // 30 ticks (0.5 s) before the shot the fighter is ~350 m astern; the
                // scripted 150 m/s closure puts it 250-300 m astern at the shot tick.
                _gunnerTailShotScheduled = true;
                ScheduleGunnerShot(GunnerShotKind.TailFire, _tick + 30);
            }
        }

        if (!_gunnerReported && _gunnerReportTick >= 0 && _tick >= _gunnerReportTick)
        {
            ReportGunnerTest();
        }
    }

    private void ReportGunnerTest()
    {
        _gunnerReported = true;
        int mountCount = _gunnerMountHits.Length;
        int totalRounds = 0;
        var sb = new System.Text.StringBuilder();
        sb.Append("[gunner-test] per-mount rounds/hits (aggregate over the box):");
        for (int m = 0; m < mountCount; m++)
        {
            int rounds = 0;
            for (int i = 0; i < _bombers.Count; i++)
            {
                if (_bombers[i].Gunner is { } gunner)
                {
                    rounds += (gunner.MountInitialAmmo(m) - gunner.MountAmmo(m))
                        * gunner.MountGunCount(m);
                }
            }

            totalRounds += rounds;
            string name = _bombers[0].Gunner is { } g0 ? g0.MountName(m) : m.ToString();
            sb.Append($"\n  {name,-10} rounds={rounds,5} hits={_gunnerMountHits[m],4}");
        }

        double health = _playerTarget.Health;
        sb.Append($"\n[gunner-test] rounds={totalRounds} hits={_gunnerTotalHits} "
            + $"playerHealth={health:F1} deterministic");
        GD.Print(sb.ToString());
        _quitAfterInit = true;
        GetTree().Quit(_globe && _gunnerTotalHits == 0 ? 1 : 0);
    }

    private void TraceGunnerEncounter()
    {
        if (_bombers.Count == 0)
            return;

        Bomber lead = _bombers[0];
        int rounds = GunnerRoundsFired();
        Vec3 separation = lead.Sim.State.Position - _sim.State.Position;
        GD.Print(FormattableString.Invariant(
            $"[gunner-parity] tick={_tick} separation={separation} rounds={rounds} hits={_gunnerTotalHits} playerHealth={_playerTarget.Health:F1}"));
    }

    private void ReportGunnerGlobeGate()
    {
        Vec3 expectedSeparation = new(-32.857, -509.465, -34.386);
        const int expectedRounds = 3256;
        const int expectedHits = 15;
        int rounds = GunnerRoundsFired();
        Vec3 separation = _bombers[0].Sim.State.Position - _sim.State.Position;
        double separationError = (separation - expectedSeparation).Length;
        int roundDelta = System.Math.Abs(rounds - expectedRounds);
        bool pass = _globe
            && _gunnerTotalHits == expectedHits
            && roundDelta <= expectedRounds / 100
            && separationError <= 2.0;
        GD.Print(FormattableString.Invariant(
            $"[gunner-globe-gate] tick={_tick} rounds={rounds}/{expectedRounds} roundDelta={roundDelta} hits={_gunnerTotalHits}/{expectedHits} separationError={separationError:F3}m {(pass ? "PASS" : "FAIL")}"));
        _quitAfterInit = true;
        GetTree().Quit(pass ? 0 : 1);
    }

    private int GunnerRoundsFired()
    {
        int rounds = 0;
        foreach (Bomber bomber in _bombers)
        {
            if (bomber.Gunner is not { } gunner)
                continue;
            for (int mount = 0; mount < gunner.MountCount; mount++)
                rounds += (gunner.MountInitialAmmo(mount) - gunner.MountAmmo(mount))
                    * gunner.MountGunCount(mount);
        }
        return rounds;
    }

    private void TraceGunnerFine(int tick)
    {
        TraceGunnerFineState(tick, "player", _sim.State,
            new Vec3(_elevator, _aileron, _rudder));
        for (int i = 0; i < _bombers.Count; i++)
            TraceGunnerFineState(tick, $"bomber-{i}", _bombers[i].Sim.State, Vec3.Zero);
    }

    private static void TraceGunnerFineState(
        int tick, string entity, AircraftState state, Vec3 controls)
    {
        Vec3 p = state.Position;
        Vec3 v = state.VelocityEnu;
        Vec3 w = state.AngularVelocityBody;
        Quat q = state.Orientation;
        GD.Print(FormattableString.Invariant(
            $"[gunner-fine] tick={tick} entity={entity} p=({p.X:F15},{p.Y:F15},{p.Z:F15}) v=({v.X:F15},{v.Y:F15},{v.Z:F15}) q=({q.X:F15},{q.Y:F15},{q.Z:F15},{q.W:F15}) w=({w.X:F15},{w.Y:F15},{w.Z:F15}) control=({controls.X:F15},{controls.Y:F15},{controls.Z:F15})"));
    }

    private void ScheduleGunnerShot(GunnerShotKind kind, int tick)
    {
        string file = kind switch
        {
            GunnerShotKind.BoxFire => "box-fire.jpg",
            GunnerShotKind.TailFire => "tail-fire.jpg",
            _ => "hit.jpg",
        };
        _gunnerShots.Add(new GunnerShot { Kind = kind, File = file, Tick = tick });
        GD.Print($"[gunner-shots] scheduled {file} tick={tick}");
    }

    /// <summary>
    /// Sets the scripted camera for the next gunner shot in the half second before its tick
    /// (spec 0011 S2b goal 4), so the capture uses the framed view. The hit shot uses the
    /// chase camera (no override).
    /// </summary>
    private void UpdateGunnerShotCamera()
    {
        if (_gunnerShotsDir is null || _gunnerShots.Count == 0)
        {
            return;
        }
        _camPosOverride = null;
        _camTargetOverride = null;
        _camFovOverride = null;

        GunnerShot? next = null;
        for (int i = 0; i < _gunnerShots.Count; i++)
        {
            GunnerShot s = _gunnerShots[i];
            if (s.Captured)
            {
                continue;
            }

            if (next is null || s.Tick < next.Tick)
            {
                next = s;
            }
        }

        if (next is null || _tick < next.Tick - 120 || _tick > next.Tick + 20)
        {
            return;
        }

        switch (next.Kind)
        {
            case GunnerShotKind.TailFire:
                ComputeGunnerTailCamera();
                break;
            case GunnerShotKind.BoxFire:
                ComputeGunnerBoxCamera();
                break;
        }
    }

    private void ComputeGunnerTailCamera()
    {
        if (_bombers.Count == 0)
        {
            return;
        }

        Vec3 lead = _bombers[0].Sim.State.Position;
        Vec3 forward = _sim.State.Orientation.Rotate(Vec3.UnitX);
        // 30 m astern and 5 m above the attacking fighter, looking at the lead B-17G, so
        // the bomber fills a good part of the frame and the tail/top-turret tracers come
        // toward the eye (the fighter is 250-300 m astern at the shot tick). A 30 deg
        // vertical FOV (~51 deg horizontal at 16:9) makes the 31.6 m lead read at 250-300 m.
        Vec3 camSim = _sim.State.Position - forward * 30.0 + new Vec3(0.0, 0.0, 5.0);
        _camPosOverride = SimBridge.ToGodot(camSim, _renderOrigin);
        _camTargetOverride = SimBridge.ToGodot(lead, _renderOrigin);
        _camFovOverride = 30.0f;
    }

    private void ComputeGunnerBoxCamera()
    {
        if (_bombers.Count == 0)
        {
            return;
        }

        Bomber lead = _bombers[0];
        Vec3 right = lead.Sim.State.Orientation.Rotate(Vec3.UnitY);
        Vec3 forward = lead.Sim.State.Orientation.Rotate(Vec3.UnitX);
        Vec3 centroid = _bombers[0].Sim.State.Position;
        for (int i = 1; i < _bombers.Count; i++)
        {
            centroid += _bombers[i].Sim.State.Position;
        }

        centroid /= _bombers.Count;
        // 200 m to the box's right, 300 m forward and 60 m above it, looking at the box:
        // the 120 m x 170 m box fills the foreground (all six bombers) and the aft fighter
        // comes into the lower frame. The forward offset aligns the view with the
        // box-to-fighter line (a pure abeam camera puts the fighter ~64 deg off the eye
        // line) and the 60 m height brings the below-and-aft fighter up into the frame.
        Vec3 camSim = centroid + right * 200.0 + forward * 300.0 + new Vec3(0.0, 0.0, 60.0);
        _camPosOverride = SimBridge.ToGodot(camSim, _renderOrigin);
        _camTargetOverride = SimBridge.ToGodot(centroid, _renderOrigin);
        _camFovOverride = 82.0f;
    }

    private void UpdateGunnerShots()
    {
        for (int i = 0; i < _gunnerShots.Count; i++)
        {
            GunnerShot s = _gunnerShots[i];
            if (s.Captured || s.Tick > _tick)
            {
                continue;
            }

            s.Captured = true;
            string path = System.IO.Path.Combine(_gunnerShotsDir!, s.File);
            Vector3 cam = _camera.GlobalPosition;
            string target = _camTargetOverride is { } t
                ? $"({t.X:F1},{t.Y:F1},{t.Z:F1})" : "(chase)";
            GD.Print($"[gunner-shots] capture {s.File} tick={_tick} "
                + $"cam=({cam.X:F1},{cam.Y:F1},{cam.Z:F1}) target={target}");
            LogShotRects(s.Kind);
            CaptureScreenshot(path, quit: false);
        }
    }

    /// <summary>
    /// Logs the projected screen rectangle of every bomber (and the player) for a shot, so
    /// the framing is verifiable without image input (spec 0011 S2b rework goal 3): the
    /// centre, the pixel width/height from the type's span/height, and whether the centre
    /// is inside the camera frustum. <c>tail-fire</c> wants the lead large and centred;
    /// <c>box-fire</c> wants at least three bombers in frame.
    /// </summary>
    private void LogShotRects(GunnerShotKind kind)
    {
        Vector2 viewport = GetViewport().GetVisibleRect().Size;
        GD.Print($"[gunner-shots] rect viewport={viewport.X:F0}x{viewport.Y:F0} kind={kind}");
        for (int i = 0; i < _bombers.Count; i++)
        {
            Vector3 world = _bombers[i].Visual.GlobalTransform.Origin;
            LogProjectedRect($"bomber{i}", world, 31.6f, 5.0f, viewport);
        }

        LogProjectedRect("fighter", _aircraft.GlobalTransform.Origin, 9.9f, 3.0f, viewport);
    }

    private void LogProjectedRect(string tag, Vector3 world, float spanM, float heightM, Vector2 viewport)
    {
        Vector3 cam = _camera.GlobalPosition;
        Vector3 forward = -_camera.GlobalTransform.Basis.Z;
        bool inFront = (world - cam).Dot(forward) > 0.0f;
        Vector3 right = _camera.GlobalTransform.Basis.X;
        Vector3 up = _camera.GlobalTransform.Basis.Y;
        Vector2 centre = _camera.UnprojectPosition(world);
        Vector2 left = _camera.UnprojectPosition(world - right * (spanM * 0.5f));
        Vector2 rightP = _camera.UnprojectPosition(world + right * (spanM * 0.5f));
        Vector2 top = _camera.UnprojectPosition(world + up * (heightM * 0.5f));
        Vector2 bottom = _camera.UnprojectPosition(world - up * (heightM * 0.5f));
        float w = Mathf.Abs(rightP.X - left.X);
        float h = Mathf.Abs(top.Y - bottom.Y);
        bool inFrustum = inFront && _camera.IsPositionInFrustum(world);
        bool onScreen = inFrustum
            && centre.X >= 0.0f && centre.X <= viewport.X
            && centre.Y >= 0.0f && centre.Y <= viewport.Y;
        GD.Print($"[gunner-shots] rect {tag} centre=({centre.X:F0},{centre.Y:F0}) "
            + $"size=({w:F0}x{h:F0}) inFront={inFront} inFrustum={inFrustum} onScreen={onScreen}");
    }

    private MissionState CreateHuntMission() => new()
    {
        Name = "Free Hunt",
        Brief = "Shoot down the enemy fighters, then land at the airfield.",
        Objectives = new[]
        {
            new MissionObjective
            {
                Label = "Destroy the bandits",
                Required = System.Math.Max(1, _banditCount),
            },
            new MissionObjective { Label = "Land safely" },
        },
    };

    private static MissionState CreateBomberMission(int bomberCount) => new()
    {
        Name = "Bomber Intercept",
        Brief = "Shoot down the bomber formation, then land at the airfield.",
        Objectives = new[]
        {
            new MissionObjective { Label = "Destroy the bombers", Required = bomberCount },
            new MissionObjective { Label = "Land safely" },
        },
    };

    private void UpdateMission(double delta)
    {
        if (_mission is null || (_globe && !_mission.Active))
        {
            return;
        }

        if (_scriptedSession is not null && _scriptedMission is not null)
        {
            int targetsDestroyed = 0;
            for (int i = 0; i < _missionTargets.Count; i++)
            {
                if (!_missionTargets[i].Alive)
                {
                    targetsDestroyed++;
                }
            }

            int bombersDown = BombersDown();
            int banditsDown = EnemiesDown();
            double startEastDelta = _sim.State.Position.X - _resolvedStartEast;
            double startNorthDelta = _sim.State.Position.Y - _resolvedStartNorth;
            double carpiquetEastDelta = _sim.State.Position.X - Airfield.East;
            double carpiquetNorthDelta = _sim.State.Position.Y - Airfield.North;
            bool nearSafeBase =
                Airfield.IsInClearZone(_sim.State.Position.X, _sim.State.Position.Y, 2_000.0)
                || startEastDelta * startEastDelta + startNorthDelta * startNorthDelta < 3_000.0 * 3_000.0
                || carpiquetEastDelta * carpiquetEastDelta + carpiquetNorthDelta * carpiquetNorthDelta < 2_000.0 * 2_000.0;
            bool returnedToBase = !_sim.Destroyed
                && _sim.Telemetry.OnGround
                && _sim.Telemetry.SpeedMs < 8.0
                && nearSafeBase;

            _scriptedSession.Update(
                delta,
                banditsDown,
                bombersDown,
                targetsDestroyed,
                returnedToBase,
                _sim.Destroyed);

            _mission.Tick(delta);
            int objCount = System.Math.Min(_mission.Objectives.Count, _scriptedSession.ObjectivesCount);
            for (int i = 0; i < objCount; i++)
            {
                _mission.Objectives[i].SetProgress(_scriptedSession.GetObjective(i).Progress);
            }

            if (_scriptedSession.Complete)
            {
                _mission.Evaluate();
            }
            else if (_scriptedSession.Failed)
            {
                _mission.Fail();
            }

            if (!_scriptedSession.Active && !_scriptedResultRecorded)
            {
                _scriptedResultRecorded = true;
                double healthFraction = _definition.StructuralHealth > 0.0
                    ? _sim.Health / _definition.StructuralHealth
                    : 0.0;
                CampaignAttemptOutcome outcome = MissionCatalogLoader.RecordCampaignResult(
                    _scriptedMission,
                    _scriptedSession.Complete,
                    _scriptedSession.ElapsedSeconds,
                    healthFraction,
                    banditsDown,
                    bombersDown,
                    targetsDestroyed);
                GD.Print($"[mission-id] {_scriptedMission.Id} completed={outcome.Completed} "
                    + $"grade={outcome.Grade} score={outcome.Score} time={outcome.ElapsedSeconds:F1}s");
            }

            return;
        }

        _mission.Tick(delta);
        if (_milanRoute)
        {
            _mission.Objectives[0].SetProgress(_bomberFormation?.RouteComplete == true ? 1 : 0);
            _mission.Evaluate();
            if (_bomberFormation?.LeaderIndex == -1)
                _mission.Fail();
            return;
        }

        if (_mission.Objectives.Count != 2)
        {
            return;
        }

        int progress;
        if (_missionKind == MissionKind.Strike)
        {
            progress = 0;
            foreach (DamageTarget target in _missionTargets)
            {
                if (!target.Alive)
                {
                    progress++;
                }
            }
        }
        else if (_missionKind == MissionKind.Bomber)
        {
            progress = BombersDown();
        }
        else
        {
            progress = EnemiesDown();
        }

        _mission.Objectives[0].SetProgress(progress);
        double airfieldEast = _sim.State.Position.X - Airfield.East;
        double airfieldNorth = _sim.State.Position.Y - Airfield.North;
        bool nearAirfield = airfieldEast * airfieldEast + airfieldNorth * airfieldNorth
            < 2_000.0 * 2_000.0;
        bool landed = _mission.Objectives[0].Complete
            && !_sim.Destroyed
            && _sim.Telemetry.OnGround
            && _sim.Telemetry.SpeedMs < 8.0
            && nearAirfield;
        _mission.Objectives[1].SetProgress(landed ? 1 : 0);
        _mission.Evaluate();

        if (_sim.Destroyed)
        {
            _mission.Fail();
        }
    }

    /// <summary>
    /// Runs the simulation and the transform conversion once at load so the first
    /// minute of flight does not pay JIT compilation costs.
    /// </summary>
    private static void WarmUp(AircraftDefinition definition)
    {
        var sim = new AircraftSimulator(definition, AircraftState.CreateAirborne(definition));
        for (int i = 0; i < 2_000; i++)
        {
            sim.Step(new Controls(
                Elevator: 0.10 * Mathf.Sin(i * 0.01f),
                Aileron: 0.05 * Mathf.Cos(i * 0.013f),
                Rudder: 0.02 * Mathf.Sin(i * 0.007f),
                Throttle: 0.8), PhysicsDt);
            _ = SimBridge.ToGodot(sim.State.Orientation, sim.State.Position);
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

    /// <summary>
    /// <c>--warmup-test</c>: once the flight is ~20 s in, spawn each of the five probe
    /// types in turn (one every <see cref="WarmupSpawnIntervalSeconds"/>) and log the
    /// first-appearance cost: the build time (stopwatch) and the main-thread time of the
    /// spawn frame (PerfTrace.FrameElapsedMs, which includes the build). The scene then
    /// quits. Run with <c>--no-warmup</c> for the cold (pre-warm) baseline.
    /// </summary>
    private void RunWarmupTest(double delta)
    {
        _warmupTimer += delta;
        if (_warmupSpawnIndex < WarmupProbeTypes.Length)
        {
            double next = WarmupSpawnStartSeconds
                + _warmupSpawnIndex * WarmupSpawnIntervalSeconds;
            if (_warmupTimer >= next)
            {
                SpawnWarmupProbe(WarmupProbeTypes[_warmupSpawnIndex]);
                _warmupSpawnIndex++;
            }

            return;
        }

        double done = WarmupSpawnStartSeconds
            + WarmupProbeTypes.Length * WarmupSpawnIntervalSeconds + 2.0;
        if (_warmupTimer >= done)
        {
            GD.Print("[warmup-test] done");
            GetTree().Quit();
        }
    }

    /// <summary>Builds one probe visual of <paramref name="type"/> in front of the player
    /// and logs the build time and the spawn frame's main-thread time (which includes the
    /// build).</summary>
    private void SpawnWarmupProbe(string type)
    {
        var visual = new AircraftVisual();
        long start = Stopwatch.GetTimestamp();
        visual.Build(type);
        double buildMs =
            (Stopwatch.GetTimestamp() - start) * 1000.0 / Stopwatch.Frequency;
        AddChild(visual);
        _warmupProbes.Add(visual);

        // Show it in front of the player so the type is actually rendered.
        Vec3 forward = _sim.State.Orientation.Rotate(Vec3.UnitX);
        Vec3 position = _sim.State.Position + forward * 150.0;
        visual.GlobalTransform = SimBridge.ToGodot(
            _sim.State.Orientation, position, _renderOrigin);

        GD.Print($"[warmup-test] type={type} buildMs={buildMs:F2} "
            + $"frameMs={PerfTrace.FrameElapsedMs:F2}");
    }

    /// <summary>
    /// Render-stall: reads the five <c>Performance.Monitor.PipelineCompilations*</c>
    /// counters every frame and, once a second, logs the per-second delta of each
    /// (new pipeline compilations that second) next to the frame time and the elapsed
    /// time. A 33 ms frame whose second has a non-zero delta is a first-use pipeline
    /// compile; a stall with all-zero deltas rules the hypothesis out. The counters are
    /// RenderingServer-wide (not per-node), so they also cover the second spawn from
    /// <c>--perf-respawn</c>. Only called when <c>--perf-trace</c> is on.
    /// </summary>
    private void SamplePipelineMonitors(double delta)
    {
        double raw = 0.0;
        for (int i = 0; i < 5; i++)
        {
            raw += PipelineMonitor(i);
        }

        _pipeFrameCount++;
        _pipeFrameSumMs += delta * 1000.0;
        _pipeTimer += delta;
        if (_pipeTimer < 1.0)
        {
            return;
        }

        double frameMs = _pipeFrameSumMs / _pipeFrameCount;
        // The counters are cumulative totals; the per-second delta is the number of new
        // pipeline compilations in that second (the value that ties a stall to a compile).
        double newPipelines = raw - _pipePrevRaw;
        _pipePrevRaw = raw;
        GD.Print($"[pipe] t={PerfTrace.TotalSeconds:F1}s frameMs={frameMs:F2}"
            + $" new={newPipelines:F0} total={raw:F0}");
        _pipeTimer = 0.0;
        _pipeFrameCount = 0;
        _pipeFrameSumMs = 0.0;
    }

    private static double PipelineMonitor(int index) => index switch
    {
        0 => Performance.GetMonitor(Performance.Monitor.PipelineCompilationsMesh),
        1 => Performance.GetMonitor(Performance.Monitor.PipelineCompilationsSurface),
        2 => Performance.GetMonitor(Performance.Monitor.PipelineCompilationsDraw),
        3 => Performance.GetMonitor(Performance.Monitor.PipelineCompilationsCanvas),
        4 => Performance.GetMonitor(Performance.Monitor.PipelineCompilationsSpecialization),
        _ => 0.0,
    };

    private double _elevator;
    private double _aileron;
    private double _rudder;

    private void ReadControls()
    {
        if (FlightInput.Pressed(FlightAction.Reset)
            || (!FlightInput.ConflictsWithFlightAction(FlightAction.LookCenter)
                && FlightInput.Pressed(FlightAction.LookCenter))
            || Input.IsPhysicalKeyPressed(Key.Home)
            || HotasInput.JustPressed(HotasButton.CameraCenter))
        {
            ResetView();
        }

        double pitch = (FlightInput.Pressed(FlightAction.PitchUp) ? 1.0 : 0.0)
            - (FlightInput.Pressed(FlightAction.PitchDown) ? 1.0 : 0.0);
        double roll = (FlightInput.Pressed(FlightAction.RollRight) ? 1.0 : 0.0)
            - (FlightInput.Pressed(FlightAction.RollLeft) ? 1.0 : 0.0);
        double yaw = (FlightInput.Pressed(FlightAction.RudderRight) ? 1.0 : 0.0)
            - (FlightInput.Pressed(FlightAction.RudderLeft) ? 1.0 : 0.0);

        if (HotasInput.HasAxis(HotasAxis.Pitch))
        {
            double value = HotasInput.GetAxis(HotasAxis.Pitch);
            if (System.Math.Abs(value) > 0.001) pitch = value;
        }

        if (HotasInput.HasAxis(HotasAxis.Roll))
        {
            double value = HotasInput.GetAxis(HotasAxis.Roll);
            if (System.Math.Abs(value) > 0.001) roll = value;
        }

        if (HotasInput.HasAxis(HotasAxis.Yaw))
        {
            double value = HotasInput.GetAxis(HotasAxis.Yaw);
            if (System.Math.Abs(value) > 0.001) yaw = value;
        }

        if (GameSettings.InvertPitch)
        {
            pitch = -pitch;
        }

        bool headTrackKey = FlightInput.Pressed(FlightAction.HeadTrackToggle);
        if ((headTrackKey && !_prevHeadTrackToggleKey)
            || HotasInput.JustPressed(HotasButton.HeadTrackToggle))
        {
            if (GameSettings.HeadTrackingEnabled && !IsHeadTrackingBypassed())
            {
                bool paused = _headTrackingModel.TogglePaused();
                ShowHeadTrackStatus(LocalizationService.Tr(
                    paused ? "hud.head_tracking_paused" : "hud.head_tracking_resumed"));
            }
        }
        _prevHeadTrackToggleKey = headTrackKey;

        bool cameraKey = FlightInput.Pressed(FlightAction.Camera)
            || HotasInput.Pressed(HotasButton.Camera);
        if (cameraKey && !_prevCameraKey)
        {
            _cameraMode = _cameraMode switch
            {
                CameraMode.Chase => CameraMode.Cockpit,
                _ => CameraMode.Chase,
            };
        }

        _prevCameraKey = cameraKey;

        bool camF1Key = Input.IsPhysicalKeyPressed(Key.F1);
        if (camF1Key && !_prevCamF1Key)
        {
            _cameraMode = CameraMode.Cockpit;
        }
        _prevCamF1Key = camF1Key;

        bool camF2Key = Input.IsPhysicalKeyPressed(Key.F2);
        if (camF2Key && !_prevCamF2Key)
        {
            _cameraMode = CameraMode.Chase;
        }
        _prevCamF2Key = camF2Key;

        bool camF3Key = Input.IsPhysicalKeyPressed(Key.F3);
        if (camF3Key && !_prevCamF3Key)
        {
            _cameraMode = CameraMode.Flyby;
            _flybyState.Reset();
            _hasLastFlybyPose = false;
            _flybyManualPositioned = false;
            _flybyYawRad = 0.0f;
            _flybyPitchDeg = 0.0f;
            _flybyDistance = 28.0f;
            _flybyFovOffsetDeg = 0.0f;
        }
        _prevCamF3Key = camF3Key;

        bool camF4Key = Input.IsPhysicalKeyPressed(Key.F4);
        if (camF4Key && !_prevCamF4Key)
        {
            if (_cameraMode == CameraMode.Track)
            {
                _trackState.SideSign = _trackState.SideSign >= 0.0 ? -1.0 : 1.0;
            }
            else
            {
                _cameraMode = CameraMode.Track;
                _trackState.Reset();
            }
        }
        _prevCamF4Key = camF4Key;

        bool camF5Key = Input.IsPhysicalKeyPressed(Key.F5);
        if (camF5Key && !_prevCamF5Key)
        {
            _cameraMode = CameraMode.Top;
        }
        _prevCamF5Key = camF5Key;

        bool hudKey = Input.IsPhysicalKeyPressed(Key.H);
        if (hudKey && !_prevHudKey)
        {
            _hudVisible = !_hudVisible;
        }

        _prevHudKey = hudKey;

        bool engineHudKey = Input.IsPhysicalKeyPressed(Key.F9);
        if (engineHudKey && !_prevEnginePanelKey)
        {
            _enginePanelVisible = !_enginePanelVisible;
        }

        _prevEnginePanelKey = engineHudKey;

        bool telemetryGraphsKey = Input.IsPhysicalKeyPressed(Key.F10);
        if (telemetryGraphsKey && !_prevTelemetryGraphsKey)
        {
            _telemetryGraphsVisible = !_telemetryGraphsVisible;
        }

        _prevTelemetryGraphsKey = telemetryGraphsKey;
        bool debugHudTextKey = Input.IsPhysicalKeyPressed(Key.F11);
        if (debugHudTextKey && !_prevDebugHudTextKey)
        {
            _debugHudTextVisible = !_debugHudTextVisible;
        }

        _prevDebugHudTextKey = debugHudTextKey;
        bool mapKey = Input.IsPhysicalKeyPressed(Key.M);
        if (mapKey && !_prevKneeboardKey)
        {
            if (_kneeboardPanel is not null)
            {
                _kneeboardOpen = !_kneeboardOpen;
            }
            else if (_navigationMap is not null)
            {
                _navigationMapOpen = !_navigationMapOpen;
            }
        }
        _prevKneeboardKey = mapKey;
        _prevNavigationMapKey = mapKey;

        if (_kneeboardPanel is not null && _kneeboardOpen && _hudVisible)
        {
            bool zoomInKey = Input.IsPhysicalKeyPressed(Key.Equal) || Input.IsPhysicalKeyPressed(Key.KpAdd);
            if (zoomInKey && !_prevKneeboardZoomInKey)
            {
                _kneeboardPanel.ZoomIn();
            }
            _prevKneeboardZoomInKey = zoomInKey;

            bool zoomOutKey = Input.IsPhysicalKeyPressed(Key.Minus) || Input.IsPhysicalKeyPressed(Key.KpSubtract);
            if (zoomOutKey && !_prevKneeboardZoomOutKey)
            {
                _kneeboardPanel.ZoomOut();
            }
            _prevKneeboardZoomOutKey = zoomOutKey;
        }
        else
        {
            _prevKneeboardZoomInKey = false;
            _prevKneeboardZoomOutKey = false;
        }

        bool seatUp = Input.IsPhysicalKeyPressed(Key.Pageup);
        bool seatDown = Input.IsPhysicalKeyPressed(Key.Pagedown);
        if (seatUp && !_prevSeatUp)
        {
            _seatHeight = Mathf.Clamp(_seatHeight + 0.03f, 0.58f, 0.86f);
        }
        if (seatDown && !_prevSeatDown)
        {
            _seatHeight = Mathf.Clamp(_seatHeight - 0.03f, 0.58f, 0.86f);
        }
        _prevSeatUp = seatUp;
        _prevSeatDown = seatDown;

        double cameraYaw = HotasInput.IsAxisAvailable(HotasAxis.CameraYaw)
            ? HotasInput.GetAxis(HotasAxis.CameraYaw) : 0.0;
        double cameraPitch = HotasInput.IsAxisAvailable(HotasAxis.CameraPitch)
            ? HotasInput.GetAxis(HotasAxis.CameraPitch) : 0.0;
        bool allowKeyLookLeft = !FlightInput.ConflictsWithFlightAction(FlightAction.LookLeft);
        bool allowKeyLookRight = !FlightInput.ConflictsWithFlightAction(FlightAction.LookRight);
        bool allowKeyLookUp = !FlightInput.ConflictsWithFlightAction(FlightAction.LookUp);
        bool allowKeyLookDown = !FlightInput.ConflictsWithFlightAction(FlightAction.LookDown);
        cameraYaw += (HotasInput.Pressed(HotasButton.CameraLeft) ? 1.0 : 0.0)
            - (HotasInput.Pressed(HotasButton.CameraRight) ? 1.0 : 0.0)
            + (allowKeyLookLeft && FlightInput.Pressed(FlightAction.LookLeft) ? 1.0 : 0.0)
            - (allowKeyLookRight && FlightInput.Pressed(FlightAction.LookRight) ? 1.0 : 0.0);
        cameraPitch += (HotasInput.Pressed(HotasButton.CameraUp) ? 1.0 : 0.0)
            - (HotasInput.Pressed(HotasButton.CameraDown) ? 1.0 : 0.0)
            + (allowKeyLookUp && FlightInput.Pressed(FlightAction.LookUp) ? 1.0 : 0.0)
            - (allowKeyLookDown && FlightInput.Pressed(FlightAction.LookDown) ? 1.0 : 0.0);
        ApplyCameraLook(cameraYaw, cameraPitch);
        double throttleDelta = (FlightInput.Pressed(FlightAction.ThrottleUp) ? 1.0 : 0.0)
            - (FlightInput.Pressed(FlightAction.ThrottleDown) ? 1.0 : 0.0)
            + (HotasInput.Pressed(HotasButton.ThrottleUp) ? 1.0 : 0.0)
            - (HotasInput.Pressed(HotasButton.ThrottleDown) ? 1.0 : 0.0);
        if (HotasInput.IsAxisAvailable(HotasAxis.Throttle))
        {
            _throttle = HotasInput.GetAxis(HotasAxis.Throttle);
        }
        else
        {
            _throttle = Mathf.Clamp(_throttle + throttleDelta * 0.35 * PhysicsDt, 0.0, 1.0);
        }

        double brake = FlightInput.Pressed(FlightAction.Brake) ? 1.0 : 0.0;
        if (HotasInput.Pressed(HotasButton.Brake))
        {
            brake = 1.0;
        }

        if (HotasInput.IsAxisAvailable(HotasAxis.Brake))
        {
            brake = System.Math.Max(brake, HotasInput.GetAxis(HotasAxis.Brake));
        }

        double brakeLeft = FlightInput.Pressed(FlightAction.BrakeLeft) ? 1.0 : 0.0;
        if (HotasInput.Pressed(HotasButton.BrakeLeft))
        {
            brakeLeft = 1.0;
        }

        if (HotasInput.IsAxisAvailable(HotasAxis.BrakeLeft))
        {
            brakeLeft = System.Math.Max(brakeLeft, HotasInput.GetAxis(HotasAxis.BrakeLeft));
        }

        double brakeRight = FlightInput.Pressed(FlightAction.BrakeRight) ? 1.0 : 0.0;
        if (HotasInput.Pressed(HotasButton.BrakeRight))
        {
            brakeRight = 1.0;
        }

        if (HotasInput.IsAxisAvailable(HotasAxis.BrakeRight))
        {
            brakeRight = System.Math.Max(brakeRight, HotasInput.GetAxis(HotasAxis.BrakeRight));
        }

        _brake = brake;
        _brakeLeft = brakeLeft;
        _brakeRight = brakeRight;
        _fire = _autoFire || FlightInput.Pressed(FlightAction.Fire)
            || HotasInput.Pressed(HotasButton.Fire)
            || Input.IsMouseButtonPressed(MouseButton.Left);

        // Store release/jettison (spec 0011 S5b). Held state; StoreSystem edge-triggers
        // so holding the key does not empty the aircraft in one tick.
        _release = FlightInput.Pressed(FlightAction.Release)
            || HotasInput.Pressed(HotasButton.Release);
        _jettison = FlightInput.Pressed(FlightAction.Jettison)
            || HotasInput.Pressed(HotasButton.Jettison);

        double radiatorDelta = (FlightInput.Pressed(FlightAction.RadiatorUp) ? 1.0 : 0.0)
            - (FlightInput.Pressed(FlightAction.RadiatorDown) ? 1.0 : 0.0)
            + (HotasInput.Pressed(HotasButton.RadiatorUp) ? 1.0 : 0.0)
            - (HotasInput.Pressed(HotasButton.RadiatorDown) ? 1.0 : 0.0);
        _radiator = HotasInput.IsAxisAvailable(HotasAxis.Radiator)
            ? HotasInput.GetAxis(HotasAxis.Radiator)
            : Mathf.Clamp(_radiator + radiatorDelta * 0.4 * PhysicsDt, 0.0, 1.0);

        double mixtureDelta = (FlightInput.Pressed(FlightAction.MixtureRich) ? 1.0 : 0.0)
            - (FlightInput.Pressed(FlightAction.MixtureLean) ? 1.0 : 0.0)
            + (HotasInput.Pressed(HotasButton.MixtureRich) ? 1.0 : 0.0)
            - (HotasInput.Pressed(HotasButton.MixtureLean) ? 1.0 : 0.0);
        _mixture = HotasInput.IsAxisAvailable(HotasAxis.Mixture)
            ? HotasInput.GetAxis(HotasAxis.Mixture)
            : Mathf.Clamp(_mixture + mixtureDelta * 0.4 * PhysicsDt, 0.0, 1.0);

        bool superchargerKey = FlightInput.Pressed(FlightAction.SuperchargerToggle)
            || HotasInput.Pressed(HotasButton.SuperchargerToggle);
        if (superchargerKey && !_prevSuperchargerKey)
        {
            _sim.CycleSuperchargerMode();
        }

        _prevSuperchargerKey = superchargerKey;

        bool flapKey = FlightInput.Pressed(FlightAction.Flaps)
            || HotasInput.Pressed(HotasButton.Flaps);
        if (flapKey && !_prevFlapKey)
        {
            _flapTarget = _flapTarget > 0.5 ? 0.0 : 1.0;
        }

        _prevFlapKey = flapKey;

        bool gearKey = FlightInput.Pressed(FlightAction.Gear)
            || HotasInput.Pressed(HotasButton.Gear);
        if (gearKey && !_prevGearKey && !_sim.Telemetry.OnGround)
        {
            _gearTarget = _gearTarget > 0.5 ? 0.0 : 1.0;
        }

        _prevGearKey = gearKey;

        bool featherKey = FlightInput.Pressed(FlightAction.Feather);
        if (featherKey && !_prevFeatherKey && _sim.EngineCount > 1)
        {
            _sim.FeatherMostDamagedEngine();
        }

        _prevFeatherKey = featherKey;

        bool trimReset = FlightInput.Pressed(FlightAction.TrimReset)
            || HotasInput.JustPressed(HotasButton.TrimReset);
        double trimElevatorDelta = (FlightInput.Pressed(FlightAction.TrimUp) ? 1.0 : 0.0)
            - (FlightInput.Pressed(FlightAction.TrimDown) ? 1.0 : 0.0)
            + (HotasInput.Pressed(HotasButton.TrimUp) ? 1.0 : 0.0)
            - (HotasInput.Pressed(HotasButton.TrimDown) ? 1.0 : 0.0);
        double trimAileronDelta =
            (FlightInput.Pressed(FlightAction.TrimAileronRight) ? 1.0 : 0.0)
            - (FlightInput.Pressed(FlightAction.TrimAileronLeft) ? 1.0 : 0.0)
            + (HotasInput.Pressed(HotasButton.TrimAileronRight) ? 1.0 : 0.0)
            - (HotasInput.Pressed(HotasButton.TrimAileronLeft) ? 1.0 : 0.0);
        double trimRudderDelta =
            (FlightInput.Pressed(FlightAction.TrimRudderRight) ? 1.0 : 0.0)
            - (FlightInput.Pressed(FlightAction.TrimRudderLeft) ? 1.0 : 0.0)
            + (HotasInput.Pressed(HotasButton.TrimRudderRight) ? 1.0 : 0.0)
            - (HotasInput.Pressed(HotasButton.TrimRudderLeft) ? 1.0 : 0.0);
        _trimElevator = trimReset ? 0.0
            : HotasInput.IsAxisAvailable(HotasAxis.TrimElevator)
            ? HotasInput.GetAxis(HotasAxis.TrimElevator)
            : Mathf.Clamp(
                _trimElevator + trimElevatorDelta * 0.6 * PhysicsDt, -1.0, 1.0);
        _trimAileron = trimReset ? 0.0
            : HotasInput.IsAxisAvailable(HotasAxis.TrimAileron)
            ? HotasInput.GetAxis(HotasAxis.TrimAileron)
            : Mathf.Clamp(
                _trimAileron + trimAileronDelta * 0.6 * PhysicsDt, -1.0, 1.0);
        _trimRudder = trimReset ? 0.0
            : HotasInput.IsAxisAvailable(HotasAxis.TrimRudder)
            ? HotasInput.GetAxis(HotasAxis.TrimRudder)
            : Mathf.Clamp(
                _trimRudder + trimRudderDelta * 0.6 * PhysicsDt, -1.0, 1.0);

        // Axis-calibrated stick shaping (cubic expo for center precision) and 1-pole
        // smoothing (spec 0023 phase 5); AI pilots bypass ReadControls completely.
        double targetPitch = StickResponse.ApplyExpo(pitch, GameSettings.StickExpo);
        double targetRoll = StickResponse.ApplyExpo(roll, GameSettings.StickExpo);
        double targetYaw = StickResponse.ApplyExpo(yaw, GameSettings.StickExpo);
        _elevator = StickResponse.FilterAxis(
            _elevator, targetPitch, PhysicsDt, StickResponse.DefaultElevatorTauSeconds);
        _aileron = StickResponse.FilterAxis(
            _aileron, targetRoll, PhysicsDt, StickResponse.DefaultAileronTauSeconds);
        _rudder = StickResponse.FilterAxis(
            _rudder, targetYaw, PhysicsDt, StickResponse.DefaultRudderTauSeconds);
        // Store HUD remaining is applied in the fixed step loop (below), not here, so a
        // scripted release (strike test) and a keyboard release both update the per-kind
        // counts in lockstep with the StoreSystem release that happens inside _sim.Step.

        if (FlightInput.Pressed(FlightAction.Reset)
            || HotasInput.JustPressed(HotasButton.Reset))
        {
            ResetFlight();
        }
    }

    private void BeginRecording()
    {
        _recordGlobe = _globeFlight?.CaptureReplay(_renderOrigin.Epoch, _replayTerrainIdentity,
            _sim.GearPosition, _sim.FlapPosition, _loadout?.Name ?? "");
        _recordGlobeInputs.Clear();
        _globeReplayRolling = 1469598103934665603UL;
        _recordInitial = _sim.State.Clone();
        _recordInitialHealth = _sim.Health;
        _recordFrames.Clear();
        _recordEngineFrames.Clear();
    }

    private void AccumulateReplayHash(GlobeFlight flight, int tick, int end)
    {
        ulong hash = flight.StateHash(_sim.State);
        _globeReplayRolling = unchecked((_globeReplayRolling ^ hash) * 1099511628211UL);
        if (tick != end)
            return;
        GD.Print($"[globe-replay-file] ticks={tick} final={hash:X16} rolling={_globeReplayRolling:X16}");
        if (!_replaying)
            WriteRecording();
        _quitAfterInit = true;
        GetTree().Quit();
    }

    private void WriteRecording()
    {
        if (_recordPath is null || _recordInitial is null || _recordFrames.Count == 0)
        {
            return;
        }

        try
        {
            var replay = new ReplayData
            {
                AircraftId = _definition.Id,
                InitialState = _recordInitial,
                InitialHealth = _recordInitialHealth,
                Dt = PhysicsDt,
                Frames = _recordFrames.ToArray(),
                Globe = _recordGlobe,
                GlobeInputs = _recordGlobe is null ? null : _recordGlobeInputs.ToArray(),
                EngineFrames = _recordEngineFrames.Count == _recordFrames.Count
                    ? _recordEngineFrames.ToArray()
                    : null,
            };
            string path = ProjectSettings.GlobalizePath(_recordPath);
            string? directory = System.IO.Path.GetDirectoryName(path);
            if (!string.IsNullOrEmpty(directory))
            {
                System.IO.Directory.CreateDirectory(directory);
            }

            System.IO.File.WriteAllBytes(path, ReplayCodec.Encode(replay));
            GD.Print($"[replay] wrote {_recordFrames.Count} frames to {path}");
            _recordPath = null;
        }
        catch (Exception error)
        {
            GD.PushError($"Could not write replay: {error.Message}");
        }
    }

    public override void _ExitTree()
    {
        if (_viewportSizeHooked && GetViewport() is { } mainViewport)
        {
            mainViewport.SizeChanged -= OnViewportSizeChanged;
            _viewportSizeHooked = false;
        }
        if (_gcLatencySet && _savedGcLatencyMode is { } prevGc)
        {
            GCSettings.LatencyMode = prevGc;
            _gcLatencySet = false;
        }
        (_obstacles as IDisposable)?.Dispose();
        _headTrackingReceiver.Dispose();
        _terrain?.SetVolumetricCloudBuffer(null, false);
        _terrain?.SetVolumetricCloudShadowMap(default, force: true);
        _volumetricClouds?.DisposeGpuResources();
        if (!_mapEditorShowcase)
        {
            _mapEditor?.FlushOnExit();
        }
        _sessionPersistence?.FlushAndClose(_tick * PhysicsDt, (uint)_tick, _backupSessionDest);
        WriteRecording();
    }

    /// <summary>
    /// One fixed-step advance of the scripted structures flight (spec 0010 P12,
    /// spec 0009 step 16b). The 6-DOF integrator runs one step so the engine, fuel
    /// burn and derived telemetry stay live, then the integrated pose is replaced
    /// by the kinematic pose on the path. Physics constants and
    /// <see cref="AircraftSimulator.Step"/> are untouched; this mode only exists
    /// outside the simulation step.
    /// </summary>
    private void AdvanceStructuresTest(double dt)
    {
        if (_quitAfterInit)
        {
            return;
        }

        // After the last path, hold the final focus until streaming has drained,
        // long enough for a telemetry sample to record pending 0 (spec 0009 16c
        // requires the budget sample to drain; a path can end on a live prefetch).
        if (_structuresFinished)
        {
            if (_traversalTest)
            {
                return;
            }

            _structuresDrainSeconds += dt;
            if ((_structures.PendingCount == 0
                && (!_forestsTest || _forests.PendingCount == 0)
                && _structuresDrainSeconds >= 1.25)
                || _structuresDrainSeconds >= 5.0)
            {
                GD.Print("[structures-test] complete");
                _quitAfterInit = true;
                GetTree().Quit();
            }

            return;
        }

        StructuresFlightPath path = _structuresPaths[_structuresPathIndex];
        Controls levelControls = new Controls(
            Throttle: 1.0,
            GearDown: 0.0,
            Flaps: 0.0,
            Radiator: 0.5,
            Mixture: 0.9);
        if (_globeFlight is { } globeFlight)
        {
            globeFlight.Step(_sim, levelControls, dt);
        }
        else
        {
            _sim.Step(levelControls, dt);
        }

        double gridScale = 1.0;
        if (_globeFlight is not null)
        {
            StructuresFlightPath.SamplePoint current = path.Sample(_structuresPathDistance);
            GlobeGeodesy.Geodetic geo = GlobeGeodesy.Unproject(
                _heightmap.Meta.Origin.Easting + current.East,
                _heightmap.Meta.Origin.Northing + current.North);
            gridScale = GlobeGeodesy.Project(geo).Scale;
        }

        StructuresFlightPath.FixedAglStep step = StructuresFlightPath.StepFixedAgl(
            path,
            _structuresPathDistance,
            _structuresAltitude,
            _structuresSpeed,
            _structuresAgl,
            dt,
            gridScale,
            _ground.HeightAt);

        _structuresPathDistance = step.Distance;
        _structuresAltitude = step.Altitude;
        if (_traversalTest)
        {
            _traversalDistanceMeters += _structuresSpeed * dt;
        }
        _sim.State.Position = new Vec3(step.East, step.North, step.Altitude);
        _sim.State.VelocityEnu = step.VelocityEnu;
        _sim.State.Orientation = step.Orientation;
        _sim.State.AngularVelocityBody = Vec3.Zero;
        _globeFlight?.ResetPoseFromGrid(_sim.State);

        if (!step.Finished)
        {
            return;
        }

        GD.Print($"[structures-test] path {path.Name} done");
        _structuresPathIndex++;
        if (_structuresPathIndex >= _structuresPaths.Count)
        {
            _structuresFinished = true;
            _structuresDrainSeconds = 0.0;
            return;
        }

        BeginStructuresPath(_structuresPathIndex);
    }

    /// <summary>Teleports the scripted flight to the start of the next path.</summary>
    private void BeginStructuresPath(int index)
    {
        StructuresFlightPath path = _structuresPaths[index];
        _structuresPathIndex = index;
        _structuresPathDistance = 0.0;
        _structuresFinished = false;
        _structuresDrainSeconds = 0.0;
        double ground = _ground.HeightAt(path.Points[0].East, path.Points[0].North);
        StructuresFlightPath.FixedAglPose start = StructuresFlightPath.StartFixedAgl(
            path, _structuresSpeed, _structuresAgl, ground);
        _structuresAltitude = start.Altitude;
        _sim.State.Position = new Vec3(start.East, start.North, start.Altitude);
        _sim.State.VelocityEnu = start.VelocityEnu;
        _sim.State.Orientation = start.Orientation;
        _sim.State.AngularVelocityBody = Vec3.Zero;
        _globeFlight?.ResetPoseFromGrid(_sim.State);
        GD.Print($"[structures-test] path {path.Name} start length={path.Length:F0} m");
    }

    private double TakeoffGearClearance()
    {
        double clearance = double.PositiveInfinity;
        foreach (GearLeg leg in _definition.GearLegs)
        {
            Vec3 point = _sim.State.Position + _sim.State.Orientation.Rotate(leg.ContactBody);
            clearance = System.Math.Min(clearance,
                point.Z - _ground.HeightAt(point.X, point.Y));
        }

        return clearance;
    }

    private void TrackTakeoffLiftOff(double rotateSpeedMs)
    {
        double clearance = _sim.Telemetry.OnGround ? 0.0 : TakeoffGearClearance();
        if (clearance <= 0.0)
        {
            _takeoffLiftOffCandidate = null;
        }
        else if (_takeoffLiftOffCandidate is { } candidate)
        {
            // Report the departure, not a hop over a runway height discontinuity.
            if ((_tick - candidate.Tick) * PhysicsDt >= 1.0)
            {
                GD.Print($"[takeoff] lift-off at {candidate.DistanceM:F0} m ({candidate.SpeedMs:F1} m/s)");
                _takeoffLiftOffReported = true;
            }
        }
        else if (_sim.Telemetry.SpeedMs >= rotateSpeedMs * 0.8
                 && _sim.State.VelocityEnu.Z > 0.0
                 && clearance > 0.05)
        {
            double distance = _sim.State.Position.Y - (Airfield.SouthThreshold + 120.0);
            _takeoffLiftOffCandidate = (_tick, distance, _sim.Telemetry.SpeedMs);
        }
    }

    private void TraceTakeoffTick(Controls controls, double frameDt, int stepInFrame)
    {
        var gear = new StringBuilder();
        for (int i = 0; i < _definition.GearLegs.Length; i++)
        {
            Vec3 point = _sim.State.Position
                + _sim.State.Orientation.Rotate(_definition.GearLegs[i].ContactBody);
            double ground = _ground.HeightAt(point.X, point.Y);
            if (i > 0)
            {
                gear.Append(',');
            }

            gear.Append(i.ToString(CultureInfo.InvariantCulture));
            gear.Append(':');
            gear.Append(point.Z.ToString("R", CultureInfo.InvariantCulture));
            gear.Append('/');
            gear.Append(ground.ToString("R", CultureInfo.InvariantCulture));
        }

        GD.Print(
            $"[takeoff-trace] tick={_tick} step={stepInFrame} "
            + $"frameDt={frameDt.ToString("R", CultureInfo.InvariantCulture)} "
            + $"simDt={PhysicsDt.ToString("R", CultureInfo.InvariantCulture)} "
            + $"controls={controls.Elevator.ToString("R", CultureInfo.InvariantCulture)},"
            + $"{controls.Aileron.ToString("R", CultureInfo.InvariantCulture)},"
            + $"{controls.Rudder.ToString("R", CultureInfo.InvariantCulture)},"
            + $"{controls.Throttle.ToString("R", CultureInfo.InvariantCulture)},"
            + $"{controls.Flaps.ToString("R", CultureInfo.InvariantCulture)},"
            + $"{controls.GearDown.ToString("R", CultureInfo.InvariantCulture)},"
            + $"{controls.Radiator.ToString("R", CultureInfo.InvariantCulture)},"
            + $"{controls.Brake.ToString("R", CultureInfo.InvariantCulture)},"
            + $"{controls.Mixture.ToString("R", CultureInfo.InvariantCulture)} "
            + $"vel={_sim.State.VelocityEnu.X.ToString("R", CultureInfo.InvariantCulture)},"
            + $"{_sim.State.VelocityEnu.Y.ToString("R", CultureInfo.InvariantCulture)},"
            + $"{_sim.State.VelocityEnu.Z.ToString("R", CultureInfo.InvariantCulture)} "
            + $"att={_sim.State.Orientation.X.ToString("R", CultureInfo.InvariantCulture)},"
            + $"{_sim.State.Orientation.Y.ToString("R", CultureInfo.InvariantCulture)},"
            + $"{_sim.State.Orientation.Z.ToString("R", CultureInfo.InvariantCulture)},"
            + $"{_sim.State.Orientation.W.ToString("R", CultureInfo.InvariantCulture)} "
            + $"omega={_sim.State.AngularVelocityBody.X.ToString("R", CultureInfo.InvariantCulture)},"
            + $"{_sim.State.AngularVelocityBody.Y.ToString("R", CultureInfo.InvariantCulture)},"
            + $"{_sim.State.AngularVelocityBody.Z.ToString("R", CultureInfo.InvariantCulture)} "
            + $"moments={_sim.LastEngineRollMoment.ToString("R", CultureInfo.InvariantCulture)},"
            + $"{_sim.LastGearRollMoment.ToString("R", CultureInfo.InvariantCulture)},"
            + $"{_sim.LastAeroRollMoment.ToString("R", CultureInfo.InvariantCulture)},"
            + $"{_sim.LastGyroRollMoment.ToString("R", CultureInfo.InvariantCulture)} "
            + $"gearMoments={_sim.LastGearVerticalRollMoment.ToString(
                "R", CultureInfo.InvariantCulture)},"
            + $"{_sim.LastGearLateralRollMoment.ToString("R", CultureInfo.InvariantCulture)},"
            + $"{_sim.LastGearSteeringRollMoment.ToString("R", CultureInfo.InvariantCulture)} "
            + $"tunnel={_sim.LastTunnelCorrectionMeters.ToString("R", CultureInfo.InvariantCulture)} "
            + $"gear={gear} obstacleQueries={_takeoffObstacles?.Queries ?? 0} "
            + $"obstacleHits={_takeoffObstacles?.Hits ?? 0} "
            + $"crashed={_sim.Crashed} hash={_sim.State.StateHash():X16}");
    }

    private void ResetFlight()
    {
        long handoffStart = Stopwatch.GetTimestamp();
        _structureCrashLogged = false;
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
        if (_replaying && _replayData is not null)
        {
            AircraftState initial = _replayData.InitialState.Clone();
            if (_replayData.Globe is { } frame)
            {
                _globeFlight = new GlobeFlight(_heightmap.Meta.Origin, _ground, initial, _definition,
                    airborne: true, radialGravity: frame.RadialGravity);
                _globeFlight.RestoreReplayPose(initial, frame);
            }
            _sim = new AircraftSimulator(
                _definition, initial, _globeFlight ?? _ground,
                obstacles: SimBridge.ObstaclesFor(_obstacles, _globeFlight),
                loadout: _globeFlight is null ? null : _loadout, storeCatalogue: StoreCatalog.Catalogue);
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
            _brake = 0.0;
            _brakeLeft = 0.0;
            _brakeRight = 0.0;
            _fire = false;
            _tick = 0;
            _lastFocusUpdateTick = -1;
            _stepClock.Reset();
            _playerDown = false;
            _terrain.Prewarm(SimBridge.ToGodot(_sim.State.Position));
            _osm.SetFocus(
                _sim.State.Position.X, _sim.State.Position.Y, immediate: true);
            _forests.Prewarm(_sim.State.Position.X, _sim.State.Position.Y,
                _sim.State.Position.Z);
            _structures.SetFocus(
                _sim.State.Position.X, _sim.State.Position.Y, immediate: true);
            PrewarmObstaclesAtSpawn();
            _airfields.SetFocus(
                _sim.State.Position.X, _sim.State.Position.Y, immediate: true);
            _combat.Globe = _renderOrigin.Globe;
            _combat.RenderOrigin = _renderOrigin;
            _combat.Bind(_sim);
            CompactHeapForFlight();
            GD.Print($"[replay] {_replayData.AircraftId}, " +
                     $"{_replayData.Frames.Length} frames");
            return;
        }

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

        if (startLocation is { RequiresEurope: true } && normalStartEligible)
        {
            bool europeLoaded = _theatreRequest == TheatreCatalog.EuropeId
                && (_patchManager is not null || _globe);
            bool patchOk = startLocation.LayerId.Length == 0
                || startLocation.LayerId == TheatreCatalog.EuropeId
                || _globe
                || (_patchManager is not null && _patchManager.TryGetPatch(startLocation.LayerId, out _));
            if (!europeLoaded)
            {
                startSkipReason = $"requires the {TheatreCatalog.EuropeId} theatre";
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

        if (startLocation is { RequiresEurope: true } && normalStartEligible && !dataStartApplied)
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
        double east = spawn.East;
        double north = spawn.North;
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

        FinalApproachSpawn? scenarioApproach = null;
        if (_hasScenarioOverride && _scenario.UseApproachGeometry && !_spawnSet && _geodeticSpawn is null)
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

            FinalApproachSpawn approach = SingleMissionScenarioModel.ComputeFinalApproachSpawn(
                in approachAirfield,
                refGround,
                _definition);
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

        double ground = _ground.HeightAt(east, north);
        bool scenarioForcesGround = _hasScenarioOverride && _scenario.ForceOnGround && !_airStart;
        bool airborne = !scenarioForcesGround && (
            _airStart || scenarioApproach.HasValue
            || (_hasScenarioOverride && _scenario.AirborneOverride)
            || (dataStartApplied && startAirborne) || structuresStart
            || _strikeStart || _huntStart || _bomberStart || _duel || _destructionTest
            || (_scriptedMission is { AltitudeM: > 0.5 }));
        double structuresHeading = structuresStart
            ? _structuresPaths[0].Sample(0.0).HeadingRad : 0.0;
        double spawnAltitude = _spawnAltitude > 0.0
            ? _spawnAltitude
            : scenarioApproach is { } appAlt ? appAlt.AltitudeMeters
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
            : _hasScenarioOverride && _scenario.AirborneOverride ? _scenario.CruiseSpeedMs
            : _strikeStart ? 90.0
            : _destructionTest ? DestructionTestSpeed : 120.0;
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
            ? new GlobeFlight(_heightmap.Meta.Origin, _ground, state, _definition, airborne,
                HasUserFlag("--globe-radial-gravity"), _globeCombatDiagnostics) : null;
        IObstacleField playerObstacles = SimBridge.ObstaclesFor(_obstacles, _globeFlight);
        if (_takeoffTrace)
        {
            _takeoffObstacles = new CountingObstacleField(playerObstacles);
            playerObstacles = _takeoffObstacles;
        }

        _autopilotTrueHeading = _globeFlight?.TrueHeading ?? 0;
        _sim = new AircraftSimulator(
            _definition, state, _globeFlight ?? _ground,
            obstacles: playerObstacles,
            loadout: _loadout, storeCatalogue: StoreCatalog.Catalogue,
            forestCanopy: _traversalTest ? null : SimBridge.ForestCanopyFor(_forests, _globeFlight),
            ammoCatalogue: AmmoCatalog.Catalogue);
        if (_sessionDamageResolver is not null)
        {
            _sim.Stores.StructureImpactHandler = _sessionDamageResolver;
        }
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
                ? SingleMissionScenarioModel.ApproachGlideslopeRad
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
            autoTrimResult = settled;
            _globeFlight?.ResetPoseFromGrid(_sim.State);
            _autopilotTrueHeading = _globeFlight?.TrueHeading ?? 0.0;
            GD.Print(FormattableString.Invariant(
                $"[auto-trim] thr={settled.Throttle:F3} elevTrim={settled.TrimElevator:F3} ailTrim={settled.TrimAileron:F3} rudTrim={settled.TrimRudder:F3} alpha={settled.AlphaRad / DeterministicMath.DegToRad:F2}deg"));
        }
        _demoAudioElapsed = 0.0;
        _demoAudioStarted = false;
        _demoAudioShutdownFired = false;
        _demoAudioHitsTriggered = 0;
        _audioFlybyCamEnu = null;
        _hasPrevListenerPos = false;
        _flybyState.Reset();
        _hasLastFlybyPose = false;
        _flybyManualPositioned = false;
        _flybyYawRad = 0.0f;
        _flybyPitchDeg = 0.0f;
        _flybyDistance = 28.0f;
        _flybyFovOffsetDeg = 0.0f;
        _trackState.Reset();
        _camFixedAnchorInitialized = false;
        _camFixedState.Reset();
        _camFixedImpactSum = Vec3.Zero;
        _camFixedImpactCount = 0;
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
            : spawn.Source == StartLocationResolver.CoordinateSource.Spawn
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
                MissionKind.Hunt => CreateHuntMission(),
                MissionKind.Bomber => CreateBomberMission(
                    _formationId is null ? 3 : _formationSize),
                _ => null,
            };
        }
        AddTargets(_sim);
        CreateEnemies(east, north, _sim.State.Position.Z);
        CreateBombers(east, north, _sim.State.Position.Z);
        CreateWingmen();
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
        _brake = 0.0;
        _brakeLeft = 0.0;
        _brakeRight = 0.0;
        _radiator = initRadiator;
        _mixture = initMixture;
        _prevSuperchargerKey = false;
        _flapTarget = initFlapTarget;
        _gearTarget = initGearTarget;
        _trimElevator = autoTrimResult?.TrimElevator ?? 0.0;
        _trimAileron = autoTrimResult?.TrimAileron ?? 0.0;
        _trimRudder = autoTrimResult?.TrimRudder ?? 0.0;
        _elevator = 0.0;
        _aileron = 0.0;
        _rudder = 0.0;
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
        _structures.SetFocus(
            _sim.State.Position.X, _sim.State.Position.Y, immediate: true);
        PrewarmObstaclesAtSpawn();
        _structureDamageFx?.SetFocus(_sim.State.Position.X, _sim.State.Position.Y);
        _airfields.SetFocus(
            _sim.State.Position.X, _sim.State.Position.Y, immediate: true);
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
        double handoffMs = (Stopwatch.GetTimestamp() - handoffStart) * 1000.0 / Stopwatch.Frequency;
        GD.Print($"[spawn] handoff={handoffMs:0.0} ms (terrainFocus={setFocusMs:0.0} ms terrainPrewarm={terrainPrewarmMs:0.0} ms streamers={streamersMs:0.0} ms)");
        _pacing?.MarkHandoff();
        GpuBudgetDiagnostics.MarkHandoff();
        CompactHeapForFlight();
    }

    private void CompactHeapForFlight()
    {
        // Compact startup allocations across terrain, forests, structures, obstacles,
        // and airfields after all spawn streamers finish, then switch GC into low-latency mode.
        if (_gcLatencySet && _savedGcLatencyMode is { } restoreMode)
        {
            GCSettings.LatencyMode = restoreMode;
        }

        GC.Collect(2, GCCollectionMode.Forced, blocking: true, compacting: true);
        GC.WaitForPendingFinalizers();
        if (!_gcLatencySet)
        {
            _savedGcLatencyMode = GCSettings.LatencyMode;
            _gcLatencySet = true;
        }

        GCSettings.LatencyMode = GCLatencyMode.SustainedLowLatency;
        ResetTelemetryCounters();
    }

    private void PrewarmObstaclesAtSpawn()
    {
        if (_obstacles is StructureObstacleField obstacleField)
        {
            if (_globeFlight is { } globeFlight
                && globeFlight.TryIntegrationLocalToObstacleSpace(
                    Vec3.Zero, out Vec3 obsPos, out double scale))
            {
                double radius = scale > 1.0 ? Math.Min(2000.0 * scale, 5000.0) : 2000.0;
                obstacleField.Prewarm(obsPos.X, obsPos.Y, radius);
            }
            else
            {
                obstacleField.Prewarm(_sim.State.Position.X, _sim.State.Position.Y, 2000.0);
            }
        }
        else if (_obstacles is FrameProjectedObstacleField projectedField)
        {
            projectedField.Prewarm(
                _globeFlight is not null ? Vec3.Zero : _sim.State.Position,
                2000.0);
        }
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

    private void CreateBombers(double playerEast, double playerNorth, double playerAltitude)
    {
        foreach (Bomber existing in _bombers)
        {
            existing.Visual.QueueFree();
        }

        _bombers.Clear();
        _bomberFormation = null;
        if (!_bomberStart || _bomberDefinition is null)
        {
            return;
        }

        if (_formationId is not null)
        {
            CreateFormationBombers(playerEast, playerNorth, playerAltitude);
            return;
        }

        Vec3 waypoint = _sim.State.Position;
        int bomberCount = _scriptedMission is { BomberCount: > 0 }
            ? _scriptedMission.BomberCount
            : 3;
        bool useScenarioHeading = _scriptedMission is not null || _hasScenarioOverride;
        double fwdE = useScenarioHeading ? Math.Sin(_resolvedStartHeadingRad) : 0.0;
        double fwdN = useScenarioHeading ? Math.Cos(_resolvedStartHeadingRad) : 1.0;
        double rightE = fwdN;
        double rightN = -fwdE;
        double bomberHeading = useScenarioHeading
            ? _resolvedStartHeadingRad + System.Math.PI
            : System.Math.PI;
        bool bomberScenario = _hasScenarioOverride && _scenario.Id == SingleMissionScenarioId.BomberIntercept;
        double standOff = _scriptedMission is not null ? 3200.0
            : bomberScenario ? 2200.0
            : 4200.0;
        double lateralSpacing = bomberScenario ? 180.0 : 280.0;

        for (int i = 0; i < bomberCount; i++)
        {
            double lateral = (i - (bomberCount - 1) * 0.5) * lateralSpacing;
            double ahead = standOff + (i == 1 ? 220.0 : 0.0);
            double east = playerEast + fwdE * ahead + rightE * lateral;
            double north = playerNorth + fwdN * ahead + rightN * lateral;
            AircraftState state = AircraftState.CreateAirborne(
                _bomberDefinition, playerAltitude + 120.0, 95.0,
                bomberHeading, east, north);
            GlobeFlight? flight = CreateCombatFlight(state, _bomberDefinition);
            var sim = new AircraftSimulator(
                _bomberDefinition, state, flight ?? _ground,
                0xB0B0C0DE12345678UL + (ulong)i * 0x9E3779B9UL, SimBridge.ObstaclesFor(_obstacles, flight),
                forestCanopy: SimBridge.ForestCanopyFor(_forests, flight),
                ammoCatalogue: AmmoCatalog.Catalogue);
            var target = new DamageTarget
            {
                Position = state.Position,
                Orientation = state.Orientation,
                Radius = 10.0,
                MaxHealth = _bomberDefinition.StructuralHealth,
                Health = _bomberDefinition.StructuralHealth,
                Static = false,
                AirframeDamage = sim.AirframeDamage,
                HitboxLayout = sim.HitboxLayout,
            };
            target.ConfigureEngines(_bomberDefinition.EngineUnits);
            if (flight is null)
                sim.AddTarget(target);
            _sim.AddTarget(target);

            var visual = new AircraftVisual();
            visual.Build(_bomberDefinition.Id, new Color(0.32f, 0.34f, 0.31f));
            visual.SetHumidityOverride(_humidityOverride);
            visual.SetContrailsEnabled(!_noContrails);
            AddChild(visual);
            var smoke = new DamageSmoke();
            visual.GetSmokeAnchor().AddChild(smoke);
            smoke.Build();
            visual.GlobalTransform = SimBridge.ToGodot(
                state.Orientation, state.Position, _renderOrigin);

            _bombers.Add(new Bomber
            {
                Sim = sim,
                Target = target,
                Visual = visual,
                Smoke = smoke,
                Pilot = new BomberPilot(),
                Waypoint = _globeNavigation is { } navigation
                    ? GlobeNavigation.Encode(navigation.FromGrid(waypoint)) : waypoint,
                Globe = flight,
            });
            ArmBomber(_bombers[_bombers.Count - 1], 0xB0B0C0DE12345678UL + (ulong)i * 0x9E3779B9UL);
        }
    }

    private void CreateFormationBombers(
        double playerEast,
        double playerNorth,
        double playerAltitude)
    {
        try
        {
            const double speed = 85.0;
            string json = FileAccess.GetFileAsString("res://assets/ai/formations.json");
            FormationCatalog catalog = FormationCatalog.Parse(json);
            FormationGeometry geometry;
            if (_perfBox)
            {
                // The combat-box template caps at 21 slots; the perf scene needs up to 54.
                // Lay the box out as a roughly square grid (spacing ~1.5 wingspans) so every
                // aircraft stays in front of the fixed camera. Draw calls depend on the
                // aircraft count and LOD, not the slot shape, so this is a faithful measure.
                double wingSpan = _bomberDefinition!.WingSpanM;
                int cols = (int)System.Math.Ceiling(System.Math.Sqrt(_formationSize));
                double step = wingSpan * 1.5;
                var slots = new FormationSlot[_formationSize];
                for (int i = 0; i < _formationSize; i++)
                {
                    int col = i % cols;
                    int row = i / cols;
                    slots[i] = new FormationSlot(col * step, row * step, 0.0);
                }
                geometry = new FormationGeometry(
                    "perf-box", 30.0, wingSpan, 1, slots);
            }
            else
            {
                geometry = catalog.CreateGeometry(
                    _formationId!,
                    _formationSize,
                    _bomberDefinition!.WingSpanM,
                    0xA11CE51UL);
            }
            FormationTypeProfile typeProfile = catalog.TypeProfileFor(_formationTypeId);
            _formationSize = geometry.Slots.Length;

            double altitude = _milanRoute ? GlobeNavigation.Milan.Height : playerAltitude + 500.0;
            double cruiseSpeed = _milanRoute ? GlobeNavigation.MilanCruiseMs : speed;
            GlobeNavigation? navigation = _gunnerGlobeFlatPhysics ? null : _globeNavigation;
            double heading = Math.PI;
            var geodeticLeader = navigation?.FromGrid(new(playerEast, playerNorth + 4200.0, altitude));
            if (_milanRoute && geodeticLeader is { } routeStart)
                heading = GlobeNavigation.TrueToGrid(
                    GlobeGeodesic.Inverse(routeStart, GlobeNavigation.Milan).InitialAzimuth, routeStart);
            var leader = AircraftState.CreateAirborne(
                _bomberDefinition,
                altitude,
                cruiseSpeed,
                heading,
                playerEast,
                playerNorth + 4200.0);
            Vec3 forward = leader.Orientation.Rotate(Vec3.UnitX);
            Vec3 right = leader.Orientation.Rotate(Vec3.UnitY);
            Vec3 down = leader.Orientation.Rotate(Vec3.UnitZ);
            var route = new[]
            {
                new FormationRouteWaypoint(
                    leader.Position + forward * 9000.0, 85.0, 4.0),
                new FormationRouteWaypoint(
                    leader.Position + forward * 10_500.0 + right * 402.0,
                    85.0,
                    4.0),
                new FormationRouteWaypoint(
                    leader.Position + forward * 12_098.0 + right * 1500.0,
                    85.0,
                    4.0),
                new FormationRouteWaypoint(
                    leader.Position + forward * 12_000.0 + right * 3000.0,
                    85.0,
                    4.0),
                new FormationRouteWaypoint(
                    leader.Position + forward * 12_000.0 + right * 9000.0,
                    85.0,
                    4.0),
            };
            if (navigation is not null)
            {
                if (_milanRoute)
                {
                    route = [new FormationRouteWaypoint(GlobeNavigation.Encode(GlobeNavigation.Milan), cruiseSpeed, 4)];
                }
                else
                {
                    for (int i = 0; i < route.Length; i++)
                        route[i] = route[i] with { Position = GlobeNavigation.Encode(navigation.FromGrid(route[i].Position)) };
                }
            }

            for (int i = 0; i < geometry.Slots.Length; i++)
            {
                FormationSlot slot = geometry.Slots[i];
                Vec3 position = leader.Position
                    + right * slot.RightMeters
                    - forward * slot.BackMeters
                    + down * slot.DownMeters;
                double memberHeading = heading;
                if (navigation is not null && geodeticLeader is { } start)
                {
                    double convergence = GlobeGeodesy.Project(start).Convergence;
                    var offset = GlobeNavigation.RotateHeading(
                        right * slot.RightMeters - forward * slot.BackMeters + down * slot.DownMeters,
                        convergence);
                    var member = GlobeNavigation.Offset(start, offset);
                    var leg = GlobeGeodesic.Inverse(start, member);
                    memberHeading = GlobeNavigation.TrueToGrid(heading + convergence
                        + leg.FinalAzimuth - leg.InitialAzimuth, member);
                    position = navigation.ToGrid(member);
                }
                AircraftState state = AircraftState.CreateAirborne(
                    _bomberDefinition,
                    position.Z,
                    cruiseSpeed,
                    memberHeading,
                    position.X,
                    position.Y);
                GlobeFlight? flight = CreateCombatFlight(state, _bomberDefinition);
                var sim = new AircraftSimulator(
                    _bomberDefinition,
                    state,
                    flight ?? _ground,
                    0xF02A7A110001UL + (ulong)i * 0x9E3779B9UL,
                    SimBridge.ObstaclesFor(_obstacles, flight),
                    forestCanopy: SimBridge.ForestCanopyFor(_forests, flight),
                    ammoCatalogue: AmmoCatalog.Catalogue);
                var target = new DamageTarget
                {
                    Position = state.Position,
                    Orientation = state.Orientation,
                    Radius = 10.0,
                    MaxHealth = _bomberDefinition.StructuralHealth,
                    Health = _bomberDefinition.StructuralHealth,
                    Static = false,
                    AirframeDamage = sim.AirframeDamage,
                    HitboxLayout = sim.HitboxLayout,
                };
                target.ConfigureEngines(_bomberDefinition.EngineUnits);
                if (flight is null)
                    sim.AddTarget(target);
                if (!_milanRoute)
                    _sim.AddTarget(target);

                var visual = new AircraftVisual();
                visual.Build(_formationTypeId, new Color(0.32f, 0.34f, 0.31f));
                visual.SetHumidityOverride(_humidityOverride);
                visual.SetContrailsEnabled(!_noContrails);
                AddChild(visual);
                var smoke = new DamageSmoke();
                visual.GetSmokeAnchor().AddChild(smoke);
                smoke.Build();
                visual.GlobalTransform = SimBridge.ToGodot(
                    state.Orientation, state.Position, _renderOrigin);

                _bombers.Add(new Bomber
                {
                    Sim = sim,
                    Target = target,
                    Visual = visual,
                    Smoke = smoke,
                    Pilot = new BomberPilot(),
                    Globe = flight,
                    Waypoint = route[0].Position,
                });
                if (!_milanRoute && (!_globe || !_formationTest))
                    ArmBomber(_bombers[_bombers.Count - 1], 0xF02A7A110001UL + (ulong)i * 0x9E3779B9UL);
            }

            _bomberFormation = new Formation(
                geometry,
                route,
                waypointPassRadiusMeters: _milanRoute ? 300.0 : 3000.0,
                turnLookAheadScale: 0.20,
                leaderBankLimitRad: typeProfile.LeaderBankLimitDeg
                    * DeterministicMath.DegToRad,
                slotAileronGain: typeProfile.SlotAileronGain,
                stationRecoveryGain: typeProfile.StationRecoveryGain,
                recoveryClearanceMeters: typeProfile.RecoveryClearanceMeters,
                navigation: navigation,
                controlFlightPathAngle: _milanRoute);
            _bomberStates = new AircraftState[_bombers.Count];
            _bomberDestroyed = new bool[_bombers.Count];
            _bomberControls = new Controls[_bombers.Count];
            for (int i = 0; i < _bombers.Count; i++)
            {
                _bomberStates[i] = navigation is null ? _bombers[i].Sim.State : new AircraftState();
            }

            int errorCapacity = _bombers.Count * 300;
            _formationLevelErrors = new double[errorCapacity];
            _formationTurnErrors = new double[errorCapacity];
            _formationLevelErrorCount = 0;
            _formationTurnErrorCount = 0;
            _formationMinimumSeparation = double.MaxValue;
            _formationMinimumSeparationSeconds = 0.0;
            _formationMinimumSeparationFirst = -1;
            _formationMinimumSeparationSecond = -1;
            _formationInitialLeader = _bomberFormation.LeaderIndex;
            _formationSuccessionSeconds = -1.0;
            _formationReformedSeconds = -1.0;
            _formationReformedMeanError = -1.0;
            _formationReformedStableSamples = 0;
            _formationSafe = true;
            _formationTestFinished = false;
            _formationFrameMsTotal = 0.0;
            _formationFrameCount = 0;
            _formationMinimumAgl = double.MaxValue;
            _formationMaximumAlphaDeg = 0.0;
        }
        catch (Exception error)
        {
            GD.PushError($"Could not create {_formationId} formation: {error.Message}");
            _bomberFormation = null;
            _bombers.Clear();
            _quitAfterInit = true;
            GetTree().Quit(1);
        }
    }

    private int BombersDown()
    {
        int down = 0;
        foreach (Bomber bomber in _bombers)
        {
            if (bomber.Down)
            {
                down++;
            }
        }

        return down;
    }

    private void DestroyFormationLeader()
    {
        if (_bomberFormation is null)
        {
            return;
        }

        int leader = _bomberFormation.LeaderIndex;
        if (leader < 0 || leader >= _bombers.Count)
        {
            _formationSafe = false;
            return;
        }

        _bombers[leader].Target.Health = 0.0;
        _bombers[leader].Sim.Health = 0.0;
    }

    private void UpdateFormationTestMetrics()
    {
        if (_bomberFormation is null || _formationTestFinished)
        {
            return;
        }

        int leader = _bomberFormation.LeaderIndex;
        if (_formationSuccessionSeconds < 0.0
            && _tick > 120 * 240
            && leader != _formationInitialLeader
            && leader >= 0)
        {
            _formationSuccessionSeconds = (_tick - 120 * 240) * PhysicsDt;
        }

        if (_tick % 60 == 0)
        {
            UpdateFormationSeparation();
        }

        if (_tick % 240 == 0)
        {
            double meanError = SampleFormationErrors();
            CheckFormationSafety();
            double reformLimit = string.Equals(
                _formationId, "stream", StringComparison.OrdinalIgnoreCase)
                ? 100.0
                : 25.0;
            if (_formationTrace)
            {
                TraceFormationMetrics();
            }

            if (_formationSuccessionSeconds >= 0.0
                && _formationReformedSeconds < 0.0
                && _bomberFormation.SuccessionSecondsRemaining <= 0.0
                && (_tick - 120 * 240) * PhysicsDt <= 60.0)
            {
                _formationReformedStableSamples = meanError <= reformLimit
                    ? _formationReformedStableSamples + 1
                    : 0;
                if (_formationReformedStableSamples >= 2)
                {
                    _formationReformedSeconds =
                        (_tick - 120 * 240) * PhysicsDt;
                    _formationReformedMeanError = meanError;
                }
            }

            if (_tick == 180 * 240 && _formationReformedSeconds < 0.0)
            {
                _formationReformedMeanError = meanError;
            }
        }

        if (_tick >= 210 * 240)
        {
            FinishFormationTest();
        }
    }

    private void UpdateFormationSeparation()
    {
        if (_bomberFormation is null)
        {
            return;
        }

        for (int i = 0; i < _bombers.Count; i++)
        {
            if (_bombers[i].Sim.Destroyed)
            {
                continue;
            }

            for (int j = i + 1; j < _bombers.Count; j++)
            {
                if (_bombers[j].Sim.Destroyed)
                {
                    continue;
                }

                double distance = _bombers[i].Globe is { } first && _bombers[j].Globe is { } second
                    ? GlobeNavigation.Displacement(first.PositionMsl, second.PositionMsl).Length
                    : (_bombers[i].Sim.State.Position - _bombers[j].Sim.State.Position).Length;
                if (distance < _formationMinimumSeparation)
                {
                    _formationMinimumSeparation = distance;
                    _formationMinimumSeparationSeconds = _tick * PhysicsDt;
                    _formationMinimumSeparationFirst = i;
                    _formationMinimumSeparationSecond = j;
                }
            }
        }
    }

    private void TraceFormationMetrics()
    {
        if (_bomberFormation is null)
        {
            return;
        }

        var line = new StringBuilder(1024);
        line.Append("[formation-trace] t=")
            .Append((_tick * PhysicsDt).ToString("F1", CultureInfo.InvariantCulture))
            .Append(" leader=")
            .Append(_bomberFormation.LeaderIndex)
            .Append(" bank=")
            .Append((_bomberFormation.LeaderDesiredBankRad
                * 180.0 / DeterministicMath.Pi)
                .ToString("F2", CultureInfo.InvariantCulture));
        for (int i = 0; i < _bombers.Count; i++)
        {
            if (_bombers[i].Sim.Destroyed)
            {
                line.Append(" m").Append(i).Append("=lost");
                continue;
            }

            double nearest = double.MaxValue;
            int nearestMember = -1;
            for (int j = 0; j < _bombers.Count; j++)
            {
                if (i == j || _bombers[j].Sim.Destroyed)
                {
                    continue;
                }

                double distance = (
                    _bombers[i].Sim.State.Position
                    - _bombers[j].Sim.State.Position).Length;
                if (distance < nearest)
                {
                    nearest = distance;
                    nearestMember = j;
                }
            }

            line.Append(" m").Append(i)
                .Append(":s").Append(_bomberFormation.SlotIndexFor(i))
                .Append(":e")
                .Append(_bomberFormation.StationErrorFor(i)
                    .ToString("F1", CultureInfo.InvariantCulture))
                .Append(":v")
                .Append(_bombers[i].Sim.State.VelocityEnu.Length
                    .ToString("F1", CultureInfo.InvariantCulture))
                .Append(":th")
                .Append(_bomberControls[i].Throttle
                    .ToString("F2", CultureInfo.InvariantCulture))
                .Append(":n").Append(nearestMember)
                .Append(":d").Append(nearest.ToString("F1", CultureInfo.InvariantCulture));
        }

        GD.Print(line.ToString());
    }

    private double SampleFormationErrors()
    {
        if (_bomberFormation is null)
        {
            return double.MaxValue;
        }

        double sum = 0.0;
        int count = 0;
        double bank = DeterministicMath.Abs(
            _bomberFormation.LeaderDesiredBankRad);
        double seconds = _tick * PhysicsDt;
        for (int i = 0; i < _bombers.Count; i++)
        {
            if (_bombers[i].Sim.Destroyed)
            {
                continue;
            }

            double error = _bomberFormation.StationErrorFor(i);
            if (i == _bomberFormation.LeaderIndex)
            {
                continue;
            }

            sum += error;
            count++;
            if (seconds >= 60.0 && seconds < 120.0
                && bank < 2.0 * DeterministicMath.DegToRad
                && _formationLevelErrorCount < _formationLevelErrors.Length)
            {
                _formationLevelErrors[_formationLevelErrorCount++] = error;
            }
            else if (seconds >= 60.0 && seconds < 120.0
                && bank >= 2.0 * DeterministicMath.DegToRad
                && _formationTurnErrorCount < _formationTurnErrors.Length)
            {
                _formationTurnErrors[_formationTurnErrorCount++] = error;
            }
        }

        return count > 0 ? sum / count : double.MaxValue;
    }

    private void CheckFormationSafety()
    {
        if (_bomberDefinition is null)
        {
            _formationSafe = false;
            return;
        }

        for (int i = 0; i < _bombers.Count; i++)
        {
            Bomber bomber = _bombers[i];
            if (bomber.Sim.Destroyed)
            {
                continue;
            }

            double agl = bomber.Sim.State.Position.Z - _ground.HeightAt(
                bomber.Sim.State.Position.X, bomber.Sim.State.Position.Y);
            _formationMinimumAgl = System.Math.Min(_formationMinimumAgl, agl);
            _formationMaximumAlphaDeg = System.Math.Max(
                _formationMaximumAlphaDeg,
                DeterministicMath.Abs(bomber.Sim.Telemetry.AlphaRad)
                    * 180.0 / DeterministicMath.Pi);
            if (agl < 300.0
                || DeterministicMath.Abs(bomber.Sim.Telemetry.AlphaRad)
                    >= _bomberDefinition.AlphaStallRad
                || bomber.Sim.Crashed)
            {
                _formationSafe = false;
            }
        }
    }

    private void FinishFormationTest()
    {
        if (_bomberFormation is null || _formationTestFinished)
        {
            return;
        }

        _formationTestFinished = true;
        double levelMean = Mean(_formationLevelErrors, _formationLevelErrorCount);
        double levelP95 = Percentile95(
            _formationLevelErrors, _formationLevelErrorCount);
        double turnP95 = Percentile95(
            _formationTurnErrors, _formationTurnErrorCount);
        double averageFrameMs = _formationFrameCount > 0
            ? _formationFrameMsTotal / _formationFrameCount
            : double.NaN;
        bool stream = string.Equals(
            _formationId, "stream", StringComparison.OrdinalIgnoreCase);
        double levelMeanLimit = stream ? 50.0 : 15.0;
        double levelP95Limit = stream ? 120.0 : 35.0;
        double turnP95Limit = stream ? 100.0 : 60.0;
        double reformLimit = stream ? 100.0 : 25.0;
        bool pass = levelMean <= levelMeanLimit
            && levelP95 <= levelP95Limit
            && turnP95 <= turnP95Limit
            && _formationMinimumSeparation
                >= _bomberFormation.MinimumSeparationMeters
            && _formationSuccessionSeconds >= 0.0
            && _formationSuccessionSeconds <= 1.0
            && _formationReformedSeconds >= 0.0
            && _formationReformedSeconds <= 60.0
            && _formationReformedMeanError <= reformLimit
            && _formationSafe;
        GD.Print(
            $"[formation-test] formation={_formationId} type={_formationTypeId} "
            + $"size={_bombers.Count} levelMean={levelMean:F2}m "
            + $"levelP95={levelP95:F2}m turnP95={turnP95:F2}m "
            + $"minSeparation={_formationMinimumSeparation:F2}m "
            + $"closestPair={_formationMinimumSeparationFirst}/"
            + $"{_formationMinimumSeparationSecond} at "
            + $"{_formationMinimumSeparationSeconds:F1}s "
            + $"succession={_formationSuccessionSeconds:F3}s "
            + $"reformedMean={_formationReformedMeanError:F2}m "
            + $"reformedAt={_formationReformedSeconds:F1}s "
            + $"safe={_formationSafe} avgFrameMs={averageFrameMs:F2} "
            + $"minAgl={_formationMinimumAgl:F1}m "
            + $"maxAlpha={_formationMaximumAlphaDeg:F2}deg "
            + $"pass={pass}");
        _quitAfterInit = true;
        GetTree().Quit(pass ? 0 : 1);
    }

    private static double Mean(double[] values, int count)
    {
        if (count == 0)
        {
            return double.PositiveInfinity;
        }

        double sum = 0.0;
        for (int i = 0; i < count; i++)
        {
            sum += values[i];
        }

        return sum / count;
    }

    private static double Percentile95(double[] values, int count)
    {
        if (count == 0)
        {
            return double.PositiveInfinity;
        }

        System.Array.Sort(values, 0, count);
        int index = (int)(0.95 * (count - 1));
        return values[index];
    }

    private void CreateWingmen()
    {
        foreach (Wingman existing in _wingmen)
        {
            existing.Visual.QueueFree();
        }

        _wingmen.Clear();
        if (_wingmanCount <= 0 || (!_wingmenTrail && _enemies.Count == 0 && _bombers.Count == 0))
        {
            return;
        }

        Vec3 forward = _sim.State.Orientation.Rotate(Vec3.UnitX);
        Vec3 right = _sim.State.Orientation.Rotate(Vec3.UnitY);
        double heading = System.Math.Atan2(forward.X, forward.Y);
        double speed = System.Math.Max(120.0, _sim.State.VelocityEnu.Length);

        for (int i = 0; i < _wingmanCount; i++)
        {
            int side = i % 2 == 0 ? -1 : 1;
            double lateral = _wingmenTrail ? (5.8 + (i / 2) * 8.0) : (120.0 + (i / 2) * 90.0);
            double ahead = _wingmenTrail ? (-26.0 - (i / 2) * 14.0) : (80.0 + (i / 2) * 50.0);
            double altOffset = _wingmenTrail ? 2.4 : 40.0;
            Vec3 position = _sim.State.Position + forward * ahead + right * (side * lateral);
            AircraftState state = AircraftState.CreateAirborne(
                _definition,
                position.Z + altOffset,
                speed,
                heading,
                position.X, position.Y);

            GlobeFlight? flight = CreateCombatFlight(state, _definition);
            var sim = new AircraftSimulator(
                _definition, state, flight ?? _ground,
                0x7E11C0DE12345678UL + (ulong)i * 0x9E3779B9UL, SimBridge.ObstaclesFor(_obstacles, flight),
                forestCanopy: SimBridge.ForestCanopyFor(_forests, flight),
                ammoCatalogue: AmmoCatalog.Catalogue);
            if (_wingmenTrail)
            {
                sim.SetGearAndFlaps(0.0, 0.0);
            }
            foreach (Enemy enemy in _enemies)
            {
                sim.AddTarget(enemy.Target);
            }

            foreach (Bomber bomber in _bombers)
            {
                sim.AddTarget(bomber.Target);
            }

            var visual = new AircraftVisual();
            visual.Build(_definition.Id, _definition.Id is "bf109-g6" or "bf109-k4"
                ? new Color(0.42f, 0.44f, 0.42f)
                : new Color(0.20f, 0.27f, 0.17f));
            visual.SetHumidityOverride(_humidityOverride);
            visual.SetContrailsEnabled(!_noContrails);
            AddChild(visual);
            var smoke = new DamageSmoke();
            visual.GetSmokeAnchor().AddChild(smoke);
            smoke.Build();
            visual.GlobalTransform = SimBridge.ToGodot(
                state.Orientation, state.Position, _renderOrigin);

            _wingmen.Add(new Wingman
            {
                Sim = sim,
                Visual = visual,
                Smoke = smoke,
                Globe = flight,
                Side = side,
            });
        }
    }

    private (AircraftState State, Vec3 Ecef) NearestEnemyState(Wingman wingman)
    {
        Enemy? best = null;
        AircraftState? bestState = null;
        Vec3 bestEcef = default;
        double bestDistance = double.MaxValue;
        foreach (Enemy enemy in _enemies)
        {
            if (enemy.Down)
            {
                continue;
            }

            double distance = wingman.Globe is { } ownship
                ? (enemy.Target.Position - ownship.PositionEcef).Length
                : (enemy.Sim.State.Position - wingman.Sim.State.Position).Length;
            if (distance < bestDistance)
            {
                bestDistance = distance;
                best = enemy;
            }
        }

        foreach (Bomber bomber in _bombers)
        {
            if (bomber.Down)
            {
                continue;
            }

            double distance = wingman.Globe is { } ownship
                ? (bomber.Target.Position - ownship.PositionEcef).Length
                : (bomber.Sim.State.Position - wingman.Sim.State.Position).Length;
            if (distance < bestDistance)
            {
                bestDistance = distance;
                bestState = bomber.Sim.State;
                bestEcef = bomber.Target.Position;
            }
        }

        if (bestState is not null)
        {
            return (bestState, bestEcef);
        }

        if (best is not null)
        {
            return (best.Sim.State, best.Target.Position);
        }

        Vec3 forward = _sim.State.Orientation.Rotate(Vec3.UnitX);
        Vec3 right = _sim.State.Orientation.Rotate(Vec3.UnitY);
        Vec3 point = _sim.State.Position + forward * 100.0
            + right * (wingman.Side * 120.0);
        return (new AircraftState
        {
            Position = point,
            VelocityEnu = _sim.State.VelocityEnu,
            Orientation = _sim.State.Orientation,
            MassKg = _definition.MassKg,
            FuelKg = _definition.FuelMassKg,
        }, _globeNavigation?.GridToEcef(point) ?? default);
    }

    private GlobeFlight? CreateCombatFlight(AircraftState state, AircraftDefinition definition) =>
        _globe ? new GlobeFlight(_heightmap.Meta.Origin, _ground, state, definition, airborne: true,
            radialGravity: HasUserFlag("--globe-radial-gravity"),
            diagnostics: _globeCombatDiagnostics) : null;

    private static void PublishCombatTarget(DamageTarget target, AircraftState state, GlobeFlight? flight)
    {
        if (flight is not null)
            flight.PublishTarget(target);
        else
        {
            target.Position = state.Position;
            target.Orientation = state.Orientation;
        }
    }

    private static void SyncTargetHealthAfterStep(
        AircraftSimulator sim, DamageTarget target, double healthBeforeStep)
    {
        double simDamage = DeterministicMath.Max(0.0, healthBeforeStep - sim.Health);
        target.Health = DeterministicMath.Clamp(
            target.Health - simDamage - sim.Damage.StructuralBurnPerSecond * PhysicsDt,
            0.0, target.MaxHealth);
        sim.Health = target.Health;
    }

    private Vec3 CombatGridPosition(Vec3 position) => _renderOrigin.Globe is { } globe
        ? globe.GridAt(GlobeGeodesy.FromEcef(position)) : position;

    private Vector3 CombatRenderPosition(Vec3 position) =>
        _renderOrigin.Globe?.EcefPosition(position) ?? SimBridge.ToGodot(position, _renderOrigin);

    private void CreateEnemies(double playerEast, double playerNorth, double playerAltitude)
    {
        foreach (Enemy existing in _enemies)
        {
            existing.Visual.QueueFree();
        }

        _enemies.Clear();
        _playerTarget = new DamageTarget
        {
            Position = _sim.State.Position,
            Radius = 6.0,
            MaxHealth = _definition.StructuralHealth,
            Health = _definition.StructuralHealth,
            Static = false,
            AirframeDamage = _sim.AirframeDamage,
            HitboxLayout = _sim.HitboxLayout,
        };
        if (_definition.EngineCount > 1)
        {
            _playerTarget.ConfigureEngines(_definition.EngineUnits);
        }

        if (_damageTest)
        {
            _playerTarget.Health = _definition.StructuralHealth * 0.25;
        }
        if (_demoDamage is { } demoDmg)
        {
            _playerTarget.Health = _definition.StructuralHealth * (1.0 - demoDmg.StructuralLoss);
            _playerTarget.EngineDamage = demoDmg.Engine;
            _playerTarget.FuelDamage = demoDmg.Fuel;
            _sim.Health = _playerTarget.Health;
            _sim.Damage.SetComponents(demoDmg.Engine, 0.0, demoDmg.Fuel);
            _sim.Damage.SetFire(demoDmg.Fire);
            _sim.Damage.Update(_sim.Health, _definition.StructuralHealth);
            // Seed representative ballistic hit points (starboard engine cowl, radiator wing root,
            // mid fuselage, and starboard wing) so hit decals sit at recorded ballistic impacts.
            _playerTarget.RecordHitPointBody(new Vec3(2.85, 0.42, -0.32));
            _playerTarget.RecordHitPointBody(new Vec3(2.40, 0.40, -0.18));
            _playerTarget.RecordHitPointBody(new Vec3(1.15, 1.35, -0.05));
            _playerTarget.RecordHitPointBody(new Vec3(1.35, 2.35, -0.10));
            _playerTarget.RecordHitPointBody(new Vec3(0.25, 0.42, -0.36));
            _playerTarget.RecordHitPointBody(new Vec3(-1.85, 0.34, -0.44));
        }

        bool closeSpawn = _duel || _huntStart;
        bool useScenarioHeading = _scriptedMission is not null || _hasScenarioOverride;
        double fwdE = useScenarioHeading ? Math.Sin(_resolvedStartHeadingRad) : 0.0;
        double fwdN = useScenarioHeading ? Math.Cos(_resolvedStartHeadingRad) : 1.0;
        double rightE = fwdN;
        double rightN = -fwdE;
        double baseAhead = _scriptedMission is not null
            ? (closeSpawn ? 900.0 : 1500.0)
            : (closeSpawn ? 400.0 : 1500.0);
        double enemyHeading = useScenarioHeading
            ? _resolvedStartHeadingRad + System.Math.PI
            : System.Math.PI;
        for (int i = 0; i < _banditCount; i++)
        {
            double lateral = (i - (_banditCount - 1) * 0.5) * 500.0;
            double ahead = baseAhead + i * 260.0;
            double east = playerEast + fwdE * ahead + rightE * lateral;
            double north = playerNorth + fwdN * ahead + rightN * lateral;
            double ground = _heightmap.HeightAt(east, north);
            double altitude = closeSpawn
                ? playerAltitude + (i - (_banditCount - 1) * 0.5) * 80.0
                : System.Math.Max(playerAltitude + 300.0, ground + 400.0) + i * 80.0;

            AircraftState state = AircraftState.CreateAirborne(
                _aiDefinition, altitude, 130.0, enemyHeading, east, north);
            GlobeFlight? flight = CreateCombatFlight(state, _aiDefinition);
            var sim = new AircraftSimulator(
                _aiDefinition, state, flight ?? _ground,
                0x51A7C0DE12345678UL + (ulong)i * 0x9E3779B9UL, SimBridge.ObstaclesFor(_obstacles, flight),
                forestCanopy: SimBridge.ForestCanopyFor(_forests, flight),
                ammoCatalogue: AmmoCatalog.Catalogue);
            var target = new DamageTarget
            {
                Position = state.Position,
                Radius = 6.0,
                MaxHealth = _aiDefinition.StructuralHealth,
                Health = _aiDefinition.StructuralHealth,
                Static = false,
                AirframeDamage = sim.AirframeDamage,
                HitboxLayout = sim.HitboxLayout,
            };

            var visual = new AircraftVisual();
            visual.Build(_aiDefinition.Id, _aiDefinition.Id is "bf109-g6" or "bf109-k4"
                ? new Color(0.42f, 0.44f, 0.42f)
                : new Color(0.20f, 0.27f, 0.17f));
            visual.SetHumidityOverride(_humidityOverride);
            visual.SetContrailsEnabled(!_noContrails);
            AddChild(visual);
            var smoke = new DamageSmoke();
            visual.GetSmokeAnchor().AddChild(smoke);
            smoke.Build();
            visual.GlobalTransform = SimBridge.ToGodot(
                state.Orientation, state.Position, _renderOrigin);

            _sim.AddTarget(target);
            sim.AddTarget(_playerTarget);
            if (_damageTest)
            {
                target.Health = _aiDefinition.StructuralHealth * 0.25;
            }

            _enemies.Add(new Enemy
            {
                Sim = sim,
                Target = target,
                Visual = visual,
                Smoke = smoke,
                Globe = flight,
                // Fixed per-bandit seeds keep replays and restarts deterministic.
                Pilot = _aiSenses
                    ? new PursuitPilot(new PilotPerception(seed: 0x0036_0000UL + (ulong)i))
                    : new PursuitPilot(),
            });
        }

        _playerDown = false;
        _downTimer = 0.0;
    }

    private int EnemiesDown()
    {
        int down = 0;
        foreach (Enemy enemy in _enemies)
        {
            if (enemy.Down)
            {
                down++;
            }
        }

        return down;
    }

    private void AddTargets(AircraftSimulator sim)
    {
        // Free any trucks from a previous reset before rebuilding the cluster.
        for (int i = 0; i < _strikeTrucks.Count; i++)
        {
            _strikeTrucks[i].Node.QueueFree();
        }

        _strikeTrucks.Clear();

        if (_scriptedMission is { StrikeTargets: > 0 }
            || (_hasScenarioOverride && _scenario.Id == SingleMissionScenarioId.Strike))
        {
            int count = _scriptedMission is { StrikeTargets: > 0 }
                ? _scriptedMission.StrikeTargets
                : 3;
            double fwdE = Math.Sin(_resolvedStartHeadingRad);
            double fwdN = Math.Cos(_resolvedStartHeadingRad);
            double rightE = fwdN;
            double rightN = -fwdE;
            double standOff = _scriptedMission is not null
                ? (_scriptedMission.AltitudeM > 0.5 ? 1400.0 : 4200.0)
                : 1400.0;
            float baseYaw = (float)(-_resolvedStartHeadingRad * 180.0 / Math.PI);
            for (int t = 0; t < count; t++)
            {
                double lateral = (t - (count - 1) * 0.5) * 9.0;
                double e = _resolvedStartEast + fwdE * standOff + rightE * lateral;
                double n = _resolvedStartNorth + fwdN * standOff + rightN * lateral;
                (e, n) = ClearSpot(e, n);
                double ground = _globe ? _ground.HeightAt(e, n) : _heightmap.HeightAt(e, n);
                Vec3 position = new(e, n, ground + 1.5);
                var target = new DamageTarget
                {
                    Position = _globeNavigation?.GridToEcef(position) ?? position,
                    Radius = 4.5,
                    MaxHealth = 100.0,
                    Health = 100.0,
                };
                sim.AddTarget(target);
                _missionTargets.Add(target);
                StrikeTruck truck = BuildTruck(target, new Vec3(e, n, ground), baseYaw + (t - 1) * 9.0f);
                AddChild(truck.Node);
                _strikeTrucks.Add(truck);
            }

            return;
        }

        // Three supply trucks parked together on open ground east of the airfield and
        // north of the runway clear zone (spec 0011 S5b goal 5). The tight cluster lets
        // a single well-placed pair of 500 lb bombs (15 m blast radius) destroy the dump.
        (double East, double North, float Yaw)[] positions =
        {
            (198.0, 400.0, -12.0f),
            (206.0, 403.0, 6.0f),
            (214.0, 399.0, 15.0f),
        };

        for (int t = 0; t < positions.Length; t++)
        {
            (double east, double north, float yaw) = positions[t];
            double e = 700.0 + east;
            double n = 6750.0 + north;
            (e, n) = ClearSpot(e, n);
            double ground = _globe ? _ground.HeightAt(e, n) : _heightmap.HeightAt(e, n);
            Vec3 position = new(e, n, ground + 1.5);
            var target = new DamageTarget
            {
                Position = _globeNavigation?.GridToEcef(position) ?? position,
                Radius = 4.5,
                MaxHealth = 100.0,
                Health = 100.0,
            };
            sim.AddTarget(target);
            if (_strikeStart)
            {
                _missionTargets.Add(target);
                // A visible truck at the target so the cluster reads at camera range
                // (spec 0011 S5b rework goal 2). The 1.5 m target height is the aim point.
                StrikeTruck truck = BuildTruck(target, new Vec3(e, n, ground), yaw);
                AddChild(truck.Node);
                _strikeTrucks.Add(truck);
            }
        }
    }

    /// <summary>
    /// A procedural 1944 supply truck (Opel Blitz class, 6.0 x 2.3 x 2.7 m): chassis,
    /// front cab with windscreen and roof, canvas-covered cargo bed and six wheels, in
    /// military olive with a lighter cab and a dark canvas (so it reads at ~150 m). No new
    /// art files (spec 0011 S5b rework goal 2). The local origin is the ground contact
    /// point; the caller sets the world position.
    /// </summary>
    private static StrikeTruck BuildTruck(DamageTarget target, Vec3 position, float yaw)
    {
        var body = new StandardMaterial3D
        {
            AlbedoColor = new Color(0.34f, 0.37f, 0.26f),
            Roughness = 0.85f,
            Metallic = 0.05f,
        };
        var cab = new StandardMaterial3D
        {
            AlbedoColor = new Color(0.40f, 0.42f, 0.31f),
            Roughness = 0.80f,
            Metallic = 0.05f,
        };
        var canvas = new StandardMaterial3D
        {
            AlbedoColor = new Color(0.20f, 0.21f, 0.17f),
            Roughness = 0.95f,
        };
        var glass = new StandardMaterial3D
        {
            AlbedoColor = new Color(0.10f, 0.12f, 0.12f),
            Roughness = 0.25f,
            Metallic = 0.30f,
        };
        var tyre = new StandardMaterial3D
        {
            AlbedoColor = new Color(0.06f, 0.06f, 0.06f),
            Roughness = 0.95f,
        };

        var root = new Node3D
        {
            Name = "SupplyTruck",
            RotationDegrees = new Vector3(0.0f, yaw, 0.0f),
        };

        // Chassis rail (length along Z, 5.8 m) and front bumper.
        AddBox(root, body, new Vector3(2.2f, 0.35f, 5.8f), new Vector3(0.0f, 0.55f, 0.0f));
        AddBox(root, body, new Vector3(2.35f, 0.25f, 0.25f), new Vector3(0.0f, 0.60f, -3.05f));
        // Front cab (z -3.0..-1.2), 2.2 wide, up to 2.7 m; roof and windscreen.
        AddBox(root, cab, new Vector3(2.2f, 1.7f, 1.8f), new Vector3(0.0f, 1.45f, -2.1f));
        AddBox(root, cab, new Vector3(2.25f, 0.16f, 1.85f), new Vector3(0.0f, 2.38f, -2.1f));
        AddBox(root, glass, new Vector3(1.95f, 0.55f, 0.06f), new Vector3(0.0f, 1.85f, -3.01f));
        AddBox(root, glass, new Vector3(0.06f, 0.50f, 1.20f), new Vector3(-1.11f, 1.85f, -2.1f));
        AddBox(root, glass, new Vector3(0.06f, 0.50f, 1.20f), new Vector3(1.11f, 1.85f, -2.1f));
        // Rear cargo bed (z -1.0..3.0) with a dark canvas tilt over the load.
        AddBox(root, body, new Vector3(2.3f, 1.0f, 4.0f), new Vector3(0.0f, 1.20f, 1.0f));
        AddBox(root, canvas, new Vector3(2.28f, 1.05f, 3.6f), new Vector3(0.0f, 2.05f, 0.9f));
        AddBox(root, canvas, new Vector3(2.20f, 0.18f, 3.7f), new Vector3(0.0f, 2.62f, 0.9f));

        // Six wheels (radius 0.5, width 0.3), axles along X.
        float[] axles = { -2.1f, 1.1f, 2.2f };
        for (int a = 0; a < axles.Length; a++)
        {
            for (int s = -1; s <= 1; s += 2)
            {
                var wheel = new MeshInstance3D
                {
                    Mesh = new CylinderMesh
                    {
                        TopRadius = 0.5f, BottomRadius = 0.5f, Height = 0.3f,
                        RadialSegments = 12,
                    },
                    MaterialOverride = tyre,
                };
                wheel.RotationDegrees = new Vector3(0.0f, 0.0f, 90.0f);
                wheel.Position = new Vector3(s * 1.08f, 0.5f, axles[a]);
                root.AddChild(wheel);
            }
        }

        DamageSmoke smoke = new();
        root.AddChild(smoke);
        smoke.Build();
        smoke.Position = new Vector3(0.0f, 2.3f, -1.4f);
        smoke.Visible = false;

        // Turbulent licking flame tongues over the cargo bed so a wreck reads as burning
        // cleanly at both close-up and ~150 m without any circular glow blob.
        var truckFireMat = new ShaderMaterial
        {
            Shader = GD.Load<Shader>("res://assets/shaders/structure_fire.gdshader"),
            RenderPriority = 3,
        };
        float truckSeed = MathF.Abs((float)Math.Sin(position.X * 0.13 + position.Y * 0.07));
        truckFireMat.SetShaderParameter("fallback_custom", new Vector4(0.0f, 1.50f, truckSeed, 0.95f));
        var fire = new MeshInstance3D
        {
            Mesh = new QuadMesh
            {
                Size = new Vector2(3.8f, 5.6f),
                Material = truckFireMat,
            },
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            Position = new Vector3(0.0f, 3.6f, 0.8f),
            Visible = false,
        };
        root.AddChild(fire);

        return new StrikeTruck
        {
            Node = root,
            Position = position,
            Target = target,
            Body = body,
            Canvas = canvas,
            Smoke = smoke,
            Fire = fire,
            Yaw = yaw,
        };
    }

    private static void AddBox(Node3D root, Material material, Vector3 size, Vector3 pos)
    {
        var box = new MeshInstance3D
        {
            Mesh = new BoxMesh { Size = size },
            MaterialOverride = material,
        };
        box.Position = pos;
        root.AddChild(box);
    }

    private void UpdateStrikeTrucks()
    {
        for (int i = 0; i < _strikeTrucks.Count; i++)
        {
            StrikeTruck truck = _strikeTrucks[i];
            truck.Node.GlobalPosition = SimBridge.ToGodot(truck.Position, _renderOrigin);
            if (!truck.Wrecked && !truck.Target.Alive)
            {
                // The sim destroyed this truck: darken and tilt the wreck and light the
                // fire/smoke so the aftermath shows burning vehicles (goal 3).
                truck.Wrecked = true;
                truck.Body.AlbedoColor = new Color(0.10f, 0.10f, 0.09f);
                truck.Canvas.AlbedoColor = new Color(0.07f, 0.07f, 0.06f);
                truck.Node.Rotation = new Vector3(0.06f, truck.Yaw, 0.13f);
                if (truck.Smoke is not null)
                {
                    truck.Smoke.Visible = true;
                    truck.Smoke.Update(1.0, 1.0);
                }

                if (truck.Fire is not null)
                {
                    truck.Fire.Visible = true;
                }
            }

            if (truck.Wrecked && truck.Fire is not null)
            {
                // Cheap flicker so the flame is not a static disc (visual only).
                float pulse = 0.85f + 0.22f * Mathf.Sin((float)_tick * 0.19f + i * 1.7f);
                truck.Fire.Scale = Vector3.One * pulse;
            }
        }
    }

    private static readonly (double East, double North)[] ClearOffsets =
    {
        (0.0, 0.0), (20.0, 0.0), (-20.0, 0.0), (0.0, 20.0), (0.0, -20.0),
        (20.0, 20.0), (-20.0, -20.0), (20.0, -20.0), (-20.0, 20.0),
        (40.0, 0.0), (-40.0, 0.0), (0.0, 40.0), (0.0, -40.0),
    };

    /// <summary>
    /// Returns the first offset position that is not inside a structure (spec 0011 S5b
    /// goal 5: targets sit on open ground). With no obstacle field (tests, headless)
    /// the first offset is always clear, so the layout is unchanged.
    /// </summary>
    private (double East, double North) ClearSpot(double east, double north)
    {
        for (int i = 0; i < ClearOffsets.Length; i++)
        {
            double e = east + ClearOffsets[i].East;
            double n = north + ClearOffsets[i].North;
            if (!_obstacles.Intersects(new Vec3(e, n, 0.0)))
            {
                return (e, n);
            }
        }

        return (east, north);
    }

    private void BuildEnvironment()
    {
        float sunElevation = SkyAtmosphereModel.DefaultMiddayElevationDeg;
        if (ReadUserOption("--sun-elevation") is { } elevation)
        {
            if (float.TryParse(elevation, CultureInfo.InvariantCulture, out float degrees)
                && degrees is >= -90.0f and <= 90.0f)
                sunElevation = degrees;
            else
                GD.PushError("--sun-elevation requires degrees in [-90, 90]");
        }

        double? cliTimeOfDay = LaunchConfig.TimeOfDayUtcHours;
        if (ReadUserOption("--time-of-day") is { } timeOpt)
        {
            if (TimeOfDayModel.TryParseUtcHours(timeOpt, out double hours))
                cliTimeOfDay = hours;
            else
                GD.PushError("--time-of-day requires UTC hours in [0, 24]");
        }

        int? cliMonthDay = null;
        if (ReadUserOption("--month-day") is { } dayOpt)
        {
            if (int.TryParse(dayOpt, NumberStyles.Integer, CultureInfo.InvariantCulture, out int day)
                && day is >= 1 and <= 365)
                cliMonthDay = day;
            else
                GD.PushError("--month-day requires day-of-year in [1, 365]");
        }

        if (_sessionPersistence is not null)
        {
            _sessionPersistence.ResolveTimeOfDay(cliTimeOfDay, cliMonthDay, out _timeOfDayUtcHours, out _monthDay);
        }
        else
        {
            if (cliTimeOfDay.HasValue) _timeOfDayUtcHours = cliTimeOfDay;
            if (cliMonthDay.HasValue) _monthDay = cliMonthDay.Value;
        }

        Vector3 sunDir;
        Vector3 moonDir;
        float lightPitch;
        bool useExactCelestial = _timeOfDayUtcHours.HasValue;

        if (useExactCelestial)
        {
            if (_geodeticSpawn is { } geoSpawn)
            {
                _ephemerisLatitudeDeg = geoSpawn.Latitude / GlobeGeodesy.Degrees;
                _ephemerisLongitudeDeg = geoSpawn.Longitude / GlobeGeodesy.Degrees;
            }
            else if (_spawnSet)
            {
                (_ephemerisLatitudeDeg, _ephemerisLongitudeDeg) =
                    AirfieldCatalog.LocalGridToGeodeticDegrees(_spawnEast, _spawnNorth);
            }
            else if (TheatreCatalog.FindStartLocation(_startLocationId) is { } startEntry)
            {
                _ephemerisLatitudeDeg = startEntry.Latitude;
                _ephemerisLongitudeDeg = startEntry.Longitude;
            }

            CelestialBodyState celestial = CelestialEphemeris.Evaluate(
                _timeOfDayUtcHours!.Value, _ephemerisLatitudeDeg, _ephemerisLongitudeDeg, _monthDay);
            sunElevation = (float)celestial.SolarElevationDeg;
            _atmosphere = SkyAtmosphereModel.Evaluate(in celestial);
            sunDir = new Vector3(
                (float)celestial.SunDirX, (float)celestial.SunDirY, (float)celestial.SunDirZ);
            moonDir = new Vector3(
                (float)celestial.MoonDirX, (float)celestial.MoonDirY, (float)celestial.MoonDirZ);
            lightPitch = SkyAtmosphereModel.DirectionalLightElevationDegrees(sunElevation);
        }
        else
        {
            _atmosphere = SkyAtmosphereModel.Evaluate(sunElevation);
            lightPitch = SkyAtmosphereModel.DirectionalLightElevationDegrees(sunElevation);
            if (sunElevation >= 0.0f)
            {
                moonDir = new Vector3(0.350f, 0.410f, -0.842f);
                sunDir = Vector3.Zero;
            }
            else
            {
                (double sx, double sy, double sz) =
                    CelestialEphemeris.DirectionFromAzimuthElevation(215.0, sunElevation);
                sunDir = new Vector3((float)sx, (float)sy, (float)sz);
                (double mx, double my, double mz) =
                    CelestialEphemeris.DirectionFromAzimuthElevation(215.0, lightPitch);
                moonDir = new Vector3((float)mx, (float)my, (float)mz);
            }
        }

        _sunElevationDeg = sunElevation;
        _skyTop = SkyAtmosphereApplier.ToColor(_atmosphere.SkyTopColor);
        _skyHorizon = SkyAtmosphereApplier.ToColor(_atmosphere.SkyHorizonColor);

        Material skyMaterial = SkyAtmosphereApplier.CreateSkyMaterial(_atmosphere, _globe);

        var environment = new Godot.Environment
        {
            BackgroundMode = Godot.Environment.BGMode.Sky,
            Sky = new Sky { SkyMaterial = skyMaterial },
            AmbientLightSource = Godot.Environment.AmbientSource.Sky,
            AmbientLightSkyContribution = _atmosphere.AmbientSkyContribution,
            TonemapMode = Godot.Environment.ToneMapper.Aces,
            TonemapExposure = 1.0f,
            SsaoEnabled = true,
            GlowEnabled = true,
            GlowIntensity = 0.35f,
            FogEnabled = true,
            FogLightColor = SkyAtmosphereApplier.ToColor(_atmosphere.FogLightColor),
            FogSkyAffect = 0.4f,
        };

        if (_legacyFar)
        {
            // Pre-0015 baseline for matched captures.
            environment.FogDensity = 0.000035f;
        }
        else
        {
            // Depth fog + aerial perspective: clear near the aircraft, opaque at the
            // altitude-dependent outer range. UpdateViewRange moves the band. The
            // curve exponent (2) keeps the first half of the range crisp and ramps
            // only near the edge; the aerial perspective tints distant ridges
            // blue-grey instead of cutting them off.
            environment.FogMode = Godot.Environment.FogModeEnum.Depth;
            environment.FogDensity = 1.0f;
            environment.FogAerialPerspective = 0.65f;
            environment.FogSkyAffect = 0.30f;
            environment.FogDepthCurve = 2.0f;
            environment.FogDepthBegin =
                (float)(TerrainWorld.DefaultViewRangeMeters * 0.55);
            environment.FogDepthEnd = (float)TerrainWorld.DefaultViewRangeMeters;
        }

        _environment = environment;
        var worldEnv = new WorldEnvironment { Environment = environment };
        if (!HasUserFlag("--no-clouds") && !HasUserFlag("--legacy-clouds"))
        {
            var volClouds = new VolumetricCloudsCompositorEffect();
            if (volClouds.PreloadShaders())
            {
                var compositor = new Compositor();
                compositor.CompositorEffects = [volClouds];
                worldEnv.Compositor = compositor;
                _volumetricClouds = volClouds;
            }
        }
        AddChild(worldEnv);

        var sun = new DirectionalLight3D
        {
            RotationDegrees = new Vector3(-lightPitch, -35.0f, 0.0f),
            LightColor = SkyAtmosphereApplier.ToColor(_atmosphere.DirectionalLightColor),
            LightEnergy = _atmosphere.DirectionalLightEnergy,
            ShadowEnabled = true,
            DirectionalShadowMaxDistance = 8000.0f,
        };
        _sun = sun;
        AddChild(sun);

        var moon = new DirectionalLight3D
        {
            ShadowEnabled = false,
            Visible = false,
            LightEnergy = 0.0f,
            DirectionalShadowMaxDistance = 8000.0f,
        };
        _moon = moon;
        AddChild(moon);

        if (!useExactCelestial && sunElevation >= 0.0f)
        {
            sunDir = sun.Transform.Basis.Z.Normalized();
            SkyAtmosphereApplier.PublishCurrent(_atmosphere, sunDir);
        }
        else
        {
            SkyAtmosphereApplier.PublishCurrent(
                _atmosphere, sunDir, moonDir, _atmosphere.MoonIllumination, 0.0f);
            if (_environment.Sky.SkyMaterial is ShaderMaterial)
            {
                SkyAtmosphereApplier.EnsureAndApplySkyMaterial(
                    _environment.Sky.SkyMaterial, _atmosphere, _globe);
            }
        }

        SkyAtmosphereApplier.ApplyCelestialLights(
            _sun, _moon, _atmosphere, sunDir, moonDir,
            useExactSunDirection: useExactCelestial,
            useExactMoonDirection: useExactCelestial);

        _diagNoSsao = HasUserFlag("--no-ssao");
        _diagNoVolFog = HasUserFlag("--no-volfog");
        _diagNoMsaa = HasUserFlag("--no-msaa");
        _diagAaMode = ReadUserOption("--aa-mode")?.Trim().ToLowerInvariant();
        _diagAaKeepSsao = HasUserFlag("--aa-keep-ssao");
        if (float.TryParse(
                ReadUserOption("--aa-scale"),
                NumberStyles.Float,
                CultureInfo.InvariantCulture,
                out float aaScale)
            && float.IsFinite(aaScale))
        {
            _diagAaScale = Mathf.Clamp(aaScale, 0.25f, 2.0f);
        }
        _diagShadowMedium = HasUserFlag("--shadow-medium");
        GpuBudgetDiagnostics.Parse(HasUserFlag, ReadUserOption);
        GpuBudgetDiagnostics.AddProbes(this, ApplyGpuSweepStep, ReadUserOption);

        GraphicsQualityApplier.Apply(
            _environment, GetViewport(), _sun, GameSettings.GraphicsQuality, moon: _moon);
        _lastUhdHighActive = GraphicsQualityApplier.IsUhdBudgetViewport(
            GameSettings.GraphicsQuality, GetViewport());
        ApplyDiagnosticQualityOverrides();
    }

    private void OnViewportSizeChanged()
    {
        bool uhdHigh = GraphicsQualityApplier.IsUhdBudgetViewport(
            GameSettings.GraphicsQuality, GetViewport());
        if (uhdHigh != _lastUhdHighActive)
        {
            _lastUhdHighActive = uhdHigh;
            ApplyGraphicsQuality();
        }
    }

    private void ApplyDiagnosticQualityOverrides()
    {
        if (_diagNoSsao && _environment is not null)
        {
            _environment.SsaoEnabled = false;
        }

        if (_diagNoVolFog && _environment is not null)
        {
            _environment.VolumetricFogEnabled = false;
        }

        if (_diagNoMsaa && GetViewport() is { } vp)
        {
            vp.Msaa3D = Viewport.Msaa.Disabled;
            vp.ScreenSpaceAA = Viewport.ScreenSpaceAAEnum.Fxaa;
        }

        ApplyDiagnosticAaOverride();

        if (_diagShadowMedium && DisplayServer.GetName() != "headless")
        {
            RenderingServer.DirectionalShadowAtlasSetSize(2048, is16Bits: true);
            RenderingServer.DirectionalSoftShadowFilterSetQuality(
                RenderingServer.ShadowQuality.SoftMedium);
        }

        GpuBudgetDiagnostics.Apply(_environment, _sun, _moon);
    }

    /// <summary>
    /// Spec 0038 (L3) <c>--gpu-sweep</c> step: sets every GPU-budget diagnostic from <paramref name="args"/>
    /// (the command-line vocabulary: <c>--no-ssao</c>, <c>--aa-mode msaa2</c>, <c>--no-clouds</c>,
    /// <c>--no-structures</c>, ...), so one process can measure many switches.
    /// </summary>
    private void ApplyGpuSweepStep(string[] args)
    {
        bool Has(string name) => Array.IndexOf(args, name) >= 0;
        string? Read(string name)
        {
            int i = Array.IndexOf(args, name);
            return i >= 0 && i + 1 < args.Length ? args[i + 1] : null;
        }

        _diagNoSsao = Has("--no-ssao");
        _diagNoVolFog = Has("--no-volfog");
        _diagNoMsaa = Has("--no-msaa");
        _diagAaMode = Read("--aa-mode")?.Trim().ToLowerInvariant();
        _diagAaKeepSsao = Has("--aa-keep-ssao");
        _diagAaScale = 1.0f;
        _diagShadowMedium = Has("--shadow-medium");
        GpuBudgetDiagnostics.Parse(Has, Read);
        if (_weatherVisual is not null)
        {
            _weatherVisual.ForceDisableVolumetricFog = _diagNoVolFog;
        }

        if (_volumetricClouds is not null)
        {
            _volumetricClouds.Enabled = !Has("--no-clouds");
        }

        _structures.Visible = !Has("--no-structures");
        _forests.Visible = !Has("--no-forests");
        _precipitation?.ApplyDiagnosticVisibility();
        ApplyGraphicsQuality();
        _forests.SetShadowsEnabled(!Has("--no-forest-shadows")
            && GameSettings.GraphicsQuality >= GraphicsQualityPreset.High);
    }

    /// <summary>
    /// Spec 0037 diagnostic: replaces the preset's anti-aliasing with one named technique.
    /// <c>--aa-mode none|fxaa|smaa|msaa2|msaa4|taa|fsr2|ssaa</c>, <c>--aa-scale</c> sets the 3D
    /// render scale (FSR2 upscales from it; <c>ssaa</c> defaults to 2.0), and
    /// <c>--aa-keep-ssao</c> restores the preset's SSAO where the 4K High path drops it.
    /// </summary>
    private void ApplyDiagnosticAaOverride()
    {
        if (_diagAaMode is null || GetViewport() is not { } vp)
        {
            return;
        }

        Viewport.Msaa msaa = Viewport.Msaa.Disabled;
        Viewport.ScreenSpaceAAEnum screenSpace = Viewport.ScreenSpaceAAEnum.Disabled;
        Viewport.Scaling3DModeEnum scaling = Viewport.Scaling3DModeEnum.Bilinear;
        float scale = _diagAaScale;
        bool taa = false;
        switch (_diagAaMode)
        {
            case "none":
                break;
            case "fxaa":
                screenSpace = Viewport.ScreenSpaceAAEnum.Fxaa;
                break;
            case "smaa":
                screenSpace = Viewport.ScreenSpaceAAEnum.Smaa;
                break;
            case "msaa2":
                msaa = Viewport.Msaa.Msaa2X;
                break;
            case "msaa4":
                msaa = Viewport.Msaa.Msaa4X;
                break;
            case "taa":
                taa = true;
                break;
            case "fsr2":
                scaling = Viewport.Scaling3DModeEnum.Fsr2;
                break;
            case "ssaa":
                msaa = Viewport.Msaa.Msaa4X;
                if (ReadUserOption("--aa-scale") is null)
                {
                    scale = 2.0f;
                }
                break;
            default:
                GD.PushWarning($"--aa-mode '{_diagAaMode}' is not recognised; preset AA kept.");
                return;
        }

        vp.Msaa3D = msaa;
        vp.ScreenSpaceAA = screenSpace;
        vp.UseTaa = taa;
        vp.Scaling3DMode = scaling;
        vp.Scaling3DScale = scale;
        if (_diagAaKeepSsao && _environment is not null)
        {
            _environment.SsaoEnabled =
                GraphicsQualityModel.ProfileFor(GameSettings.GraphicsQuality).SsaoEnabled;
        }

        if (!_diagAaLogged)
        {
            _diagAaLogged = true;
            Vector2 size = vp.GetVisibleRect().Size;
            GD.Print(FormattableString.Invariant(
                $"[aa] mode={_diagAaMode} msaa={msaa} screenSpace={screenSpace} taa={taa} scaling={scaling} scale={scale:F2} ssao={_environment?.SsaoEnabled} viewport={size.X:F0}x{size.Y:F0}"));
        }
    }

    private void ApplyGraphicsQuality()
    {
        VolumetricAtmosphereState? vol = null;
        if (_weatherVisual is { } wv)
        {
            GraphicsQualityProfile profile = GraphicsQualityModel.ProfileFor(GameSettings.GraphicsQuality);
            WeatherVisualParams visual = wv.LatestVisual;
            double visKm = visual.HasExplicitVisibility
                ? visual.EffectiveVisibilityKm
                : (_weatherPreset?.VisibilityKm ?? RegionalWeatherMap.DefaultClearVisibilityKm);
            double hazeTopM = wv.LatestSample is { FogTopMslM: double ft } s
                ? Math.Max(200.0, ft - (s.AltitudeMslM - s.AltitudeAglM))
                : (_weatherPreset?.HazeTopM ?? 2500.0);
            vol = VolumetricAtmosphereModel.Compute(
                _atmosphere.SunElevationDegrees,
                visKm,
                hazeTopM,
                visual.OvercastFactor,
                visual.PrecipitationIntensity,
                profile.VolumetricFogEnabled && !_diagNoVolFog,
                profile.SdfgiEnabled);
        }

        GraphicsQualityApplier.Apply(
            _environment,
            GetViewport(),
            _sun,
            GameSettings.GraphicsQuality,
            _forests,
            _clouds,
            moon: _moon,
            volumetric: vol,
            structures: _structures);
        _lastUhdHighActive = GraphicsQualityApplier.IsUhdBudgetViewport(
            GameSettings.GraphicsQuality, GetViewport());
        ApplyDiagnosticQualityOverrides();
    }

    private void BuildTerrain()
    {
        // _theatreRequest was resolved in _Ready (--theatre > launcher/saved default,
        // raised to Europe for a capital/mountain start unless --theatre is explicit).
        string theatreId = TheatreCatalog.Resolve(_theatreRequest);
        LoadingScreen.Step("Loading terrain");
        string directory, osmPath;
        GeodeticTerrain? geographic = null, geographicCollision = null;
        if (_globe && GeodeticTerrain.Catalog.Load() is { } catalog)
            _heightmap = geographic = TheatreCatalog.LoadGlobeTerrain(catalog, out geographicCollision,
                out directory, out osmPath);
        else
            _heightmap = TheatreCatalog.LoadTerrain(theatreId, out directory, out osmPath);
        _patchManager = _heightmap as MountainPatchManager;
        MissionDate? missionDate = ResolveMissionDate();
        AirfieldCatalog airfieldCatalog = Airfield.LoadCatalog().FilterForDate(missionDate);
        AirfieldPlacementSpec[] resolvedAirfields = FilterAirfieldsForTerrain(
            airfieldCatalog.ResolveAll(_heightmap.Meta.Origin.Easting, _heightmap.Meta.Origin.Northing),
            _heightmap.HalfExtent,
            _globe);
        Airfield.RegisterCatalog(resolvedAirfields, airfieldCatalog);
        RiverData riverData = RiverData.Load(
            "res://assets/water/europe-rivers.json", osmPath, _heightmap);
        if (riverData.Lines.Count > 0 || riverData.Waterways is not null)
        {
            _heightmap = new CarvedTerrain(
                _heightmap, new RiverCarver(riverData));
        }

        GD.Print($"Theatre: {theatreId}");
        var timer = Stopwatch.StartNew();
        WaterMask? waterMask = WaterMaskLoader.Load(_heightmap.Meta.WaterMaskFile);
        _waterMask = waterMask;
        _ground = new AirfieldSurface(CarvedTerrain.GroundSurface(_heightmap, waterMask), resolvedAirfields);
        ITerrainSource airfieldTerrain = _heightmap;
        if (_globe)
        {
            if (_recordPath is not null || _replayData?.Globe is not null)
            {
                string tiles = TheatreCatalog.Directory(TheatreCatalog.Tiles30Id);
                string fine = FileAccess.FileExists($"{tiles}/catalog.json")
                    ? FileAccess.GetSha256($"{tiles}/catalog.json") : "no-inset";
                _replayTerrainIdentity = geographic is null ? $"legacy:{fine}"
                    : $"{FileAccess.GetSha256($"{geographic.Directory}/catalog.json")}:{fine}";
            }
            ITerrainSource collision = geographicCollision ??
                TheatreCatalog.LoadTerrainFull(theatreId, out _, out _);
            RiverData collisionRivers = RiverData.Load(
                "res://assets/water/europe-rivers.json", osmPath, collision);
            if (collisionRivers.Lines.Count > 0 || collisionRivers.Waterways is not null)
                collision = new CarvedTerrain(collision, new RiverCarver(collisionRivers));
            _ground = new AirfieldSurface(CarvedTerrain.GroundSurface(collision, waterMask), resolvedAirfields);
            airfieldTerrain = collision;
            _renderOrigin.Globe = new GlobeRender(_heightmap.Meta.Origin, HasUserFlag("--globe-horizon"));
            GD.Print($"[globe] {(geographic is null ? "no geodetic catalog, using legacy rasters" : "paged geographic rasters")}; EGM2008 payload {GlobeDatum.PayloadHash}");
        }
        // All static world geometry shares one parent. A floating-origin rebase
        // moves this node instead of touching every mesh or instance.
        _worldRoot = new Node3D { Name = "WorldRoot" };
        AddChild(_worldRoot);
        _terrain = new TerrainWorld
        {
            Globe = _renderOrigin.Globe,
            GeographicTerrain = geographic,
            GeographicCollision = geographicCollision,
            EnableForestCanopy = !HasUserFlag("--no-forests")
                && !HasUserFlag("--no-canopy"),
            EnableGroundDetail = !HasUserFlag("--no-ground-detail"),
            EnableRockShader = !HasUserFlag("--no-rock-shader"),
        };
        LoadingScreen.Step("Building the landscape");
        _terrain.Build(
            _heightmap, directory, _patchManager, waterMask, legacyFar: _legacyFar);
        _terrain.SetRenderOrigin(_renderOrigin);
        DirectionalLight3D? activeLight = _atmosphere.SunElevationDegrees < 0.0f && _moon is { Visible: true }
            ? _moon
            : _sun;
        if (activeLight is not null)
        {
            _terrain.SetSkyAndSun(
                activeLight.GlobalTransform.Basis.Z.Normalized(),
                SkyAtmosphereApplier.ToColor(_atmosphere.SunDiscColor),
                activeLight.LightEnergy,
                _skyTop, _skyHorizon,
                SkyAtmosphereApplier.ToColor(_atmosphere.SkySolarHorizonColor),
                SkyAtmosphereApplier.ToColor(_atmosphere.SkyAntiSolarHorizonColor),
                SkyAtmosphereApplier.ToColor(_atmosphere.FogLightColor),
                _atmosphere.LowSunFactor * (1.0f - _atmosphere.NightFactor),
                _environment?.FogSkyAffect ?? 0.30f);
        }
        _terrain.SetWind(
            _weatherPreset.SurfaceWindSpeedMs, _weatherPreset.SurfaceWindDirectionDeg);
        _worldRoot.AddChild(_terrain);

        // World structures (spec 0009) are discovered from every installed region
        // bundle (spec 0010 P7); when present they replace OsmDetail's flat-roofed
        // building extrusions.
        StructureStreamer.LodReference = HasUserFlag("--lod-reference");
        _structures = new StructureStreamer
        {
            Name = "Structures",
            Globe = _renderOrigin.Globe,
            MeasureCells = _globeProfileFrames is not null,
        };
        bool structuresEnabled = !HasUserFlag("--no-structures");
        LoadingScreen.Step("Placing towns and structures");
        if (structuresEnabled)
        {
            _structures.Build(_heightmap);
        }

        _obstacles = StructureObstacleBootstrap.Build(_heightmap, structuresEnabled, _structures, _heightmap);

        _worldRoot.AddChild(_structures);
        _structureDamageFx = new StructureDamageFx
        {
            Name = "StructureDamageFx",
            Globe = _renderOrigin.Globe,
        };
        _worldRoot.AddChild(_structureDamageFx);
        _structureDamageFx.SetMap(_heightmap);
        _structureDamageFx.SetRenderOrigin(_renderOrigin);
        _flakFx = new FlakAndSearchlightFx
        {
            Name = "FlakAndSearchlightFx",
            Globe = _renderOrigin.Globe,
        };
        _worldRoot.AddChild(_flakFx);
        _flakFx.SetMap(_heightmap);
        _flakFx.SetRenderOrigin(_renderOrigin);
        _flakFx.SetWind(
            _weatherPreset.SurfaceWindSpeedMs, _weatherPreset.SurfaceWindDirectionDeg);
        _osm = new OsmDetail
        {
            SkipBuildings = _structures.IsEnabled,
            SkipRoads = _structures.HasNetwork,
            SkipWoods = _globe,
            Globe = _renderOrigin.Globe,
        };
        if (_globe)
            _worldRoot.AddChild(_osm);
        LoadingScreen.Step("Laying roads and railways");
        _osm.Build(_heightmap, osmPath);

        // Forests (spec 0017) own the trees when a bundle is installed; the legacy
        // OSM cone scatter stays for theatres without one.
        _forests = new ForestStreamer { Name = "Forests", Globe = _renderOrigin.Globe };
        _forests.SetSeason(_season);
        _forests.SetWind(
            _weatherPreset.SurfaceWindSpeedMs,
            _weatherPreset.SurfaceWindDirectionDeg,
            _weatherPreset.SurfaceTurbulence);
        _forests.SetLighting(_atmosphere.SunElevationDegrees, _atmosphere.DirectionalLightEnergy);
        if (!HasUserFlag("--no-forest-detail"))
            _forests.SetCanopyMaterial(_terrain.ForestCanopyMaterial, _terrain.ForestCanopyLowlandMaterial);
        LoadingScreen.Step("Planting forests");
        _forests.Build(_heightmap, directory, !HasUserFlag("--no-forests"),
            roadsideEnabled: !HasUserFlag("--no-roadside-trees"), waterMask: waterMask,
            shadowsEnabled: !HasUserFlag("--no-forest-shadows"));
        _worldRoot.AddChild(_forests);
        if (_forests.Enabled)
        {
            _osm.SkipWoods = true;
        }

        // Stream-stall diagnostic: process last (after every streamer) and log the
        // true main-thread frame time. No-op when --perf-trace is off.
        var frameTimer = new FrameTimer { Name = "FrameTimer" };
        frameTimer.ProcessPriority = 1000;
        AddChild(frameTimer);

        LoadingScreen.Step("Preparing airfields and skies");
        AirfieldProfileLibrary airfieldProfileLibrary = Airfield.LoadProfileLibrary();
        string? airfieldProfileOpt = ReadUserOption("--airfield-profile");
        string? airfieldSurfaceOpt = ReadUserOption("--airfield-surface");
        AirfieldSurfaceProfile defaultAirfieldProfile = airfieldProfileLibrary.Resolve(
            theatreId,
            airfieldProfileOpt,
            airfieldSurfaceOpt);
        _impulseAirfieldProfileLibrary = airfieldProfileLibrary;
        _impulseAirfieldProfileOverride = airfieldProfileOpt;
        _impulseAirfieldSurfaceOverride = airfieldSurfaceOpt;
        _cachedImpulseGroundSurface = WheelGroundFxModel.ClassifySurface(
            defaultAirfieldProfile.Id, defaultAirfieldProfile.Surface, onAirfield: true);
        _cachedImpulseAirfieldIndex = int.MinValue;
        GD.Print($"Airfield: {defaultAirfieldProfile.Id} ({defaultAirfieldProfile.Surface}), roster={resolvedAirfields.Length}");
        _airfields = new AirfieldStreamer(
            airfieldTerrain,
            _heightmap.Meta.Origin,
            resolvedAirfields,
            airfieldProfileLibrary,
            theatreId,
            ReadUserOption("--airfield-profile"),
            ReadUserOption("--airfield-surface"),
            _terrain.GetAirfieldOrtho(),
            () => _weatherPreset,
            _renderOrigin.Globe,
            enableProps: !HasUserFlag("--no-airfield-props"),
            airfieldSurface: _ground as AirfieldSurface);
        _worldRoot.AddChild(_airfields);
        if (!HasUserFlag("--no-clouds") && _volumetricClouds is null)
        {
            DirectionalLight3D? cloudLight = _atmosphere.SunElevationDegrees < 0.0f && _moon is { Visible: true }
                ? _moon
                : _sun;
            _clouds = new Cloudscape();
            _clouds.Build(
                clouds: 180,
                tint: SkyAtmosphereApplier.ToColor(_atmosphere.CloudTint, 0.90f),
                atmosphere: _atmosphere,
                sunDirection: cloudLight?.GlobalTransform.Basis.Z.Normalized(),
                globe: _renderOrigin.Globe,
                weather: _weatherPreset,
                origin: _heightmap.Meta.Origin);
            _worldRoot.AddChild(_clouds);
        }

        LoadingScreen.Step("Filling rivers and lakes");
        var rivers = new RiverNetwork { Globe = _renderOrigin.Globe };
        _worldRoot.AddChild(rivers);
        rivers.Build(_heightmap, riverData, _terrain.WaterMaterial);

        timer.Stop();
        GD.Print($"Terrain: {_heightmap.Width}×{_heightmap.Height} @ {_heightmap.Spacing:0} m, " +
                 (geographic is null ? $"ortho {_heightmap.Meta.OrthoSize}px" : "paged geographic ortho") +
                 $", base built in {timer.ElapsedMilliseconds} ms");
    }

    private static AirfieldPlacementSpec[] FilterAirfieldsForTerrain(
        AirfieldPlacementSpec[] all,
        double halfExtent,
        bool globe)
    {
        if (globe || halfExtent >= 1_900_000.0)
        {
            return all;
        }

        double limit = Math.Max(0.0, halfExtent - 1500.0);
        var filtered = new List<AirfieldPlacementSpec>(all.Length);
        for (int i = 0; i < all.Length; i++)
        {
            AirfieldPlacementSpec a = all[i];
            if (a.IsDefault
                || (Math.Abs(a.CenterEast) <= limit && Math.Abs(a.CenterNorth) <= limit))
            {
                filtered.Add(a);
            }
        }

        return filtered.Count > 0 ? filtered.ToArray() : new[] { AirfieldCatalog.DefaultNormandyPlacement };
    }

    private MissionDate? ResolveMissionDate()
    {
        if (ReadUserOption("--mission-date") is { } rawDate)
        {
            if (MissionDate.TryParse(rawDate, out MissionDate parsed))
            {
                return parsed;
            }

            GD.PushError("--mission-date requires YYYY-MM-DD (or YYYY / YYYY-MM)");
        }

        return LaunchConfig.MissionDate;
    }

    /// <summary>
    /// Single-player opponent for the player's type. Axis players meet a Spitfire;
    /// Allied players meet the Axis pool, with the Fw 190 A-8 standing in for the
    /// P-51D's late-1944 Normandy opponent.
    /// </summary>
    private static bool IsAxisAircraft(string id) => id switch
    {
        "bf109-g6" or "bf109-k4" or "fw190-a8" or "fw190-d9" or "bf110-g4"
            or "ar234-b2" or "me262-a1a" => true,
        _ => false,
    };

    private static string EnemyAircraftFor(string playerAircraft) => playerAircraft switch
    {
        "bf109-g6" or "bf109-k4" or "fw190-a8" or "fw190-d9" or "bf110-g4"
            or "ar234-b2" or "me262-a1a" => "spitfire-mk9",
        "p51d-25" => "fw190-a8",
        "p47d-25" => "bf109-g6",
        "typhoon-1b" => "fw190-a8",
        "tempest-v" => "fw190-a8",
        "spitfire-mk14" => "fw190-a8",
        "p38j" => "fw190-a8",
        _ => "bf109-g6",
    };

    private static AircraftDefinition LoadAircraft(string id)
    {
        string directory = $"res://assets/aircraft/{id}";
        try
        {
            string json = FileAccess.GetFileAsString($"{directory}/aircraft.json");
            string csv = FileAccess.GetFileAsString($"{directory}/aero.csv");
            return AircraftLoader.Parse(json, csv);
        }
        catch (Exception error)
        {
            GD.PushError($"Could not load {id} data: {error.Message}");
            return AircraftDefinition.TrainingAircraft;
        }
    }

    /// <summary>
    /// Loads the weather presets and selects one (spec 0012 step 7). Default
    /// <c>calm</c>; <c>--weather</c> picks another, <c>--wind</c>/<c>--turbulence</c>
    /// override the surface wind/turbulence. A calm preset leaves the wind and
    /// turbulence at zero, so the pre-spec trajectory is byte-identical.
    /// </summary>
    private void LoadWeather()
    {
        try
        {
            _weatherLibrary = WeatherPresetDiscovery.Load().Library;
        }
        catch (Exception error)
        {
            GD.PushError($"Could not load weather presets: {error.Message}; using calm");
            _weatherLibrary = new WeatherLibrary(new[] { WeatherPresetLoader.CreateFallbackCalmPreset() });
            _weatherPreset = _weatherLibrary.Default;
            _season = ResolveSeasonOption(_weatherPreset.Season);
            return;
        }

        if (_sessionPersistence is not null)
        {
            _sessionPersistence.ResolveWeather(_weatherLibrary, ReadUserOption, out _weatherPreset, out _weatherSessionSeed);
        }
        else
        {
            string name = ReadUserOption("--weather") ?? LaunchConfig.Weather;
            if (!_weatherLibrary.TryResolve(name, out WeatherPreset preset))
            {
                GD.PushError($"Unknown weather preset '{name}'; using calm");
                preset = _weatherLibrary.Default;
            }

            _weatherPreset = WeatherPresetDiscovery.ApplyCliOverrides(preset, ReadUserOption);
        }

        _season = ResolveSeasonOption(_weatherPreset.Season);
        LaunchConfig.Weather = _weatherPreset.Name;
        GD.Print($"Weather: {_weatherPreset.Name} "
            + $"wind={_weatherPreset.SurfaceWindSpeedMs * 3.6:F0} km/h "
            + $"from {_weatherPreset.SurfaceWindDirectionDeg:F0} deg "
            + $"turbulence={_weatherPreset.SurfaceTurbulence:F2} "
            + $"visibility={(_weatherPreset.VisibilityKm is double v ? $"{v:0} km" : "alt")}"
            + (_weatherPreset.Regions.Count > 0 ? $" regions={_weatherPreset.Regions.Count}" : "")
            + (_season != ForestSeason.Summer ? $" season={_season.ToString().ToLowerInvariant()}" : ""));
    }

    private static ForestSeason ResolveSeasonOption(string? presetSeason)
    {
        string? seasonOpt = ReadUserOption("--season");
        if (seasonOpt is not null && !ForestVisualParams.TryParseSeason(seasonOpt, out _))
        {
            GD.PushWarning($"Unknown --season '{seasonOpt}' (expected summer, autumn, or winter); ignoring");
        }

        return ForestVisualParams.ResolveSeason(seasonOpt, presetSeason);
    }

    /// <summary>
    /// Samples the selected preset at the aircraft's geodetic position and altitude above
    /// terrain (spec 0012 step 7 + spec 0024 regional weather). Calm leaves both at zero.
    /// In <c>--globe</c> mode, transforms the true-north meteorological wind into
    /// <see cref="GlobeFlight.Axes"/> using the aircraft's geodetic position and curved AGL.
    /// </summary>
    private void ApplyWeather(AircraftSimulator sim, GlobeFlight? globe = null) =>
        WeatherPresetDiscovery.ApplyWeatherToSim(
            sim,
            _weatherPreset,
            _ground,
            _heightmap.Meta.Origin,
            _tick * PhysicsDt,
            globe);

    private void BuildAircraft()
    {
        _aircraft = new AircraftVisual();
        _aircraft.Build(_definition.Id, _definition.Id is "bf109-g6" or "bf109-k4"
            ? new Color(0.42f, 0.44f, 0.42f)
            : new Color(0.20f, 0.27f, 0.17f));
        _aircraft.SetCanopyOverride(_canopyOverrideMode, _canopyOverrideFraction);
        _aircraft.SetHumidityOverride(_humidityOverride);
        _aircraft.SetContrailsEnabled(!_noContrails);
        AddChild(_aircraft);

        _fleetContrails = new FleetContrailFx { Enabled = !_noContrails };
        _fleetContrails.Build();
        AddChild(_fleetContrails);

        // Warm fill light for the enclosed cockpit, visible only in cockpit view.
        _cockpitLight = new OmniLight3D
        {
            LightEnergy = 0.30f,
            OmniRange = 1.6f,
            LightColor = new Color(1.0f, 0.92f, 0.80f),
            ShadowEnabled = false,
            Visible = false,
        };
        _cockpitLight.Position = new Vector3(0.0f, 0.52f, -0.30f);
        _aircraft.AddChild(_cockpitLight);

        _playerSmoke = new DamageSmoke();
        _aircraft.GetSmokeAnchor().AddChild(_playerSmoke);
        _playerSmoke.Build();

        // Procedural stores (spec 0011 S5b goal 3): attached at the loadout stations
        // and released following the sim projectiles. World-space (scene-root child).
        _storeVisual = new StoreVisual();
        _storeVisual.Build(_loadout, StoreCatalog.Catalogue, _definition.Id);
        AddChild(_storeVisual);

        _audio = new EngineAudio();
        AddChild(_audio);
        _audio.Configure(_definition, HasUserFlag("--legacy-engine-audio"), HasUserFlag("--engine-roar-off"),
            allowShowcaseSoundscape: !HasUserFlag("--no-showcase-soundscape"));
        _audio.Build(HasUserFlag("--profile-engine-audio"), _recordAudioPath, _recordAudioSeconds);
    }

    private Controls ApplyDemoAudioSequenceControls(string sequence, Controls baseControls, double delta)
    {
        _demoAudioElapsed += delta;
        double t = _demoAudioElapsed;
        switch (sequence.ToLowerInvariant())
        {
            case "startup":
                if (!_demoAudioStarted && t >= 0.25)
                {
                    _demoAudioStarted = true;
                    _audio.BeginStartupSequence();
                }
                return baseControls with
                {
                    Throttle = 0.0,
                    Brake = 1.0,
                    GearDown = 1.0,
                    Flaps = 0.0,
                    Fire = false,
                };

            case "firing":
                // Two crisp wing-gun bursts inside closed cockpit during level cruise.
                bool burst = (t >= 1.05 && t <= 2.15) || (t >= 3.05 && t <= 4.00);
                return baseControls with
                {
                    Throttle = 0.82,
                    GearDown = 0.0,
                    Flaps = 0.0,
                    Fire = burst,
                };

            case "flyby":
                // Stationary exterior observer standing 16 m abeam the CPA point ~390 m ahead of spawn,
                // facing perpendicular toward the flight track so the Spitfire sweeps left -> center -> right
                // across the stereo field with full classical Doppler pitch drop and distance swell.
                if (_audioFlybyCamEnu is null)
                {
                    Vec3 fwd = _sim.State.Orientation.Rotate(Vec3.UnitX);
                    Vec3 right = _sim.State.Orientation.Rotate(Vec3.UnitY);
                    Vec3 horizFwd = new Vec3(fwd.X, fwd.Y, 0.0).NormalizedOrZero();
                    Vec3 horizRight = new Vec3(right.X, right.Y, 0.0).NormalizedOrZero();
                    Vec3 cpaPoint = _sim.State.Position + horizFwd * 390.0;
                    _audioFlybyLookEnu = cpaPoint;
                    _audioFlybyCamEnu = cpaPoint + horizRight * 16.0 + new Vec3(0.0, 0.0, -4.0);
                }
                return baseControls with
                {
                    Throttle = 1.0,
                    GearDown = 0.0,
                    Flaps = 0.0,
                    Fire = false,
                };

            case "approach":
                // Cockpit landing approach: ease throttle, smoothly slide canopy open (0.6 s),
                // lower hydraulic gear (1.0 s -> locks ~6.4 s), deploy pneumatic split flaps (2.4 s -> stops ~6.0 s).
                if (!_demoAudioStarted && t >= 0.60)
                {
                    _demoAudioStarted = true;
                    _aircraft.SetCanopyOverride(
                        SpitfireExteriorMotionModel.CanopyOverrideMode.SmoothTarget, 1.0f);
                }
                return baseControls with
                {
                    Throttle = 0.42,
                    GearDown = t >= 1.0 ? 1.0 : 0.55,
                    Flaps = t >= 2.4 ? 1.0 : 0.55,
                    Fire = false,
                };

            case "sortie":
                // Stress-test full mix: climb/cruise, high-g pull, firing burst, incoming hits + glycol damage, shutdown.
                if (t >= 3.2 && _demoAudioHitsTriggered < 3 && t >= 3.2 + _demoAudioHitsTriggered * 0.22)
                {
                    _audio.TriggerAirframeHit((_demoAudioHitsTriggered - 1) * 1.1, strength: 1.0);
                    _demoAudioHitsTriggered++;
                }
                if (t >= 5.8 && !_demoAudioShutdownFired)
                {
                    _demoAudioShutdownFired = true;
                    _audio.BeginShutdownSequence(_sim.EngineRpm);
                }
                return baseControls with
                {
                    Elevator = (t >= 1.0 && t <= 2.4) ? 0.72 : 0.05,
                    Aileron = (t >= 1.0 && t <= 2.4) ? 0.35 : 0.0,
                    Throttle = t >= 5.8 ? 0.0 : 0.96,
                    GearDown = t >= 4.2 ? 1.0 : 0.0,
                    Flaps = t >= 4.5 ? 1.0 : 0.0,
                    Fire = t >= 2.6 && t <= 3.8,
                };

            default:
                return baseControls;
        }
    }

    private void UpdateAudioFromScene(double delta)
    {
        bool cockpit = _cameraMode == CameraMode.Cockpit && _audioFlybyCamEnu is null;
        if (!_audio.HasShowcaseSoundscape)
        {
            _audio.UpdateFrom(_sim, _throttle, cockpit);
            return;
        }

        Vec3 listenerPosEnu;
        Vec3 listenerVelEnu;
        Vec3 listenerRightEnu;
        if (cockpit)
        {
            listenerPosEnu = _sim.State.Position;
            listenerVelEnu = _sim.State.VelocityEnu;
            listenerRightEnu = _sim.State.Orientation.Rotate(Vec3.UnitY);
            _hasPrevListenerPos = false;
        }
        else if (_audioFlybyCamEnu is { } flybyPos)
        {
            listenerPosEnu = flybyPos;
            listenerVelEnu = Vec3.Zero;
            listenerRightEnu = SimBridge.ToSim(_camera.GlobalTransform.Basis.X).NormalizedOrZero();
            _hasPrevListenerPos = false;
        }
        else if (_cameraMode == CameraMode.Flyby && _flybyState.Anchored)
        {
            listenerPosEnu = _flybyState.AnchorEnu;
            listenerVelEnu = Vec3.Zero;
            listenerRightEnu = SimBridge.ToSim(_camera.GlobalTransform.Basis.X).NormalizedOrZero();
            _hasPrevListenerPos = false;
        }
        else
        {
            listenerPosEnu = SimBridge.ToSim(_camera.GlobalPosition, _renderOrigin);
            listenerRightEnu = SimBridge.ToSim(_camera.GlobalTransform.Basis.X).NormalizedOrZero();
            if (_hasPrevListenerPos && delta > 1e-4)
            {
                Vec3 rawVel = (listenerPosEnu - _prevListenerPosEnu) / delta;
                // Guard against floating-origin jumps or camera cuts.
                listenerVelEnu = rawVel.LengthSquared < 600.0 * 600.0 ? rawVel : _sim.State.VelocityEnu;
            }
            else
            {
                listenerVelEnu = _sim.State.VelocityEnu;
            }
            _prevListenerPosEnu = listenerPosEnu;
            _hasPrevListenerPos = true;
        }

        _audio.UpdateSoundscape(
            _sim,
            _throttle,
            cockpit,
            _aircraft.CanopyOpenFraction,
            _playerTarget,
            listenerPosEnu,
            listenerVelEnu,
            listenerRightEnu);

        // Feed up to 4 nearest active AI aircraft into the exterior Doppler flyby pool (0 allocations).
        int count = 0;
        const double maxRangeSq = SpitfireAudioMath.ExteriorMaxAudibleDistanceM * SpitfireAudioMath.ExteriorMaxAudibleDistanceM;
        ConsiderRemoteAi(_wingmen, listenerPosEnu, maxRangeSq, ref count);
        ConsiderRemoteAi(_enemies, listenerPosEnu, maxRangeSq, ref count);
        ConsiderRemoteAi(_bombers, listenerPosEnu, maxRangeSq, ref count);
        for (int i = 0; i < count; i++)
        {
            _audio.UpdateRemoteAircraft(i, _remoteAudioScratch[i], delta);
        }
        _audio.ClearRemoteAircraftFrom(count);
    }

    private void ConsiderRemoteAi(List<Wingman> list, Vec3 listenerPos, double maxRangeSq, ref int count)
    {
        for (int i = 0; i < list.Count; i++)
        {
            AircraftSimulator sim = list[i].Sim;
            if (!sim.Destroyed)
                InsertNearestRemote(sim, listenerPos, maxRangeSq, ref count);
        }
    }

    private void ConsiderRemoteAi(List<Enemy> list, Vec3 listenerPos, double maxRangeSq, ref int count)
    {
        for (int i = 0; i < list.Count; i++)
        {
            AircraftSimulator sim = list[i].Sim;
            if (!sim.Destroyed)
                InsertNearestRemote(sim, listenerPos, maxRangeSq, ref count);
        }
    }

    private void ConsiderRemoteAi(List<Bomber> list, Vec3 listenerPos, double maxRangeSq, ref int count)
    {
        for (int i = 0; i < list.Count; i++)
        {
            AircraftSimulator sim = list[i].Sim;
            if (!sim.Destroyed)
                InsertNearestRemote(sim, listenerPos, maxRangeSq, ref count);
        }
    }

    private void InsertNearestRemote(AircraftSimulator sim, Vec3 listenerPos, double maxRangeSq, ref int count)
    {
        double distSq = (sim.State.Position - listenerPos).LengthSquared;
        if (distSq > maxRangeSq)
            return;

        int slot = count;
        if (count >= SpitfireSoundscapeSynth.MaxRemoteVoices)
        {
            int worst = 0;
            for (int j = 1; j < SpitfireSoundscapeSynth.MaxRemoteVoices; j++)
            {
                if (_remoteAudioDistSq[j] > _remoteAudioDistSq[worst])
                    worst = j;
            }
            if (distSq >= _remoteAudioDistSq[worst])
                return;
            slot = worst;
        }
        else
        {
            count++;
        }

        _remoteAudioDistSq[slot] = distSq;
        double rpm = sim.EngineRpmAt(0);
        double maxRpm = Math.Max(1.0, sim.Definition.MaxRpm);
        _remoteAudioScratch[slot] = new RemoteAircraftAudioState(
            Active: true,
            Rpm: rpm,
            Load: Math.Clamp(rpm / maxRpm, 0.15, 1.0),
            PropRatio: 0.477,
            Blades: 4,
            Cylinders: 12,
            Position: sim.State.Position,
            Velocity: sim.State.VelocityEnu);
    }

    /// <summary>
    /// A brief, small, additive spark on the player's airframe so a defensive-gun hit is
    /// visible (spec 0011 S2b goal 3, the <c>hit.jpg</c> capture). A .50 hit is a small,
    /// very short spark (&lt; 1 m, &lt; 0.05 s), not an opaque dome — the damage itself
    /// shows through the existing decals/smoke. Hidden until a gunner round damages the
    /// player; nothing here affects the simulation. Skipped with --gunner-no-visuals.
    /// </summary>
    private void BuildPlayerHitFlash()
    {
        if (_gunnerNoVisuals)
        {
            return;
        }

        var mesh = new QuadMesh { Size = new Vector2(0.6f, 0.6f) };
        var material = new StandardMaterial3D
        {
            AlbedoColor = new Color(1.0f, 0.62f, 0.28f),
            EmissionEnabled = true,
            Emission = new Color(1.0f, 0.52f, 0.18f),
            EmissionEnergyMultiplier = 4.0f,
            ShadingMode = BaseMaterial3D.ShadingModeEnum.Unshaded,
            BillboardMode = BaseMaterial3D.BillboardModeEnum.Enabled,
            BlendMode = BaseMaterial3D.BlendModeEnum.Add,
        };
        _playerHitFlash = new MeshInstance3D
        {
            Name = "GunnerHitFlash",
            Mesh = mesh,
            MaterialOverride = material,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            Visible = false,
        };
        _aircraft.AddChild(_playerHitFlash);
    }

    /// <summary>
    /// Loads an aircraft's defensive mounts (<c>gunners.json</c>) and builds a deterministic
    /// <see cref="GunnerSystem"/> (spec 0011 S2b). A missing/empty file returns null (no
    /// gunner, byte-identical). The skill is the <see cref="_gunnerSkill"/> default.
    /// </summary>
    private GunnerSystem? CreateGunner(AircraftDefinition definition, ulong seed)
    {
        string path = $"res://assets/aircraft/{definition.Id}/gunners.json";
        if (!FileAccess.FileExists(path))
        {
            return null;
        }

        try
        {
            GunMountDefinition[] mounts =
                GunnerLoader.Parse(FileAccess.GetFileAsString(path));
            if (mounts.Length == 0)
            {
                return null;
            }

            return new GunnerSystem(mounts, seed) { Skill = _gunnerSkill };
        }
        catch (Exception error)
        {
            GD.PushError($"Could not load {definition.Id} gunners: {error.Message}");
            return null;
        }
    }

    /// <summary>
    /// Gives a freshly created bomber its defensive gunner (spec 0011 S2b) and adds the
    /// current hostile targets (the player, unless the player is a friendly escort in the
    /// formation test, and every bandit). A type with no gunners.json stays null.
    /// </summary>
    private void ArmBomber(Bomber bomber, ulong seed)
    {
        GunnerSystem? gunner = CreateGunner(_bomberDefinition!, seed);
        if (gunner is null)
        {
            return;
        }

        if (!_formationTest)
        {
            gunner.AddTarget(_playerTarget);
        }

        for (int e = 0; e < _enemies.Count; e++)
        {
            gunner.AddTarget(_enemies[e].Target);
        }

        bomber.Gunner = gunner;
    }

    /// <summary>
    /// Builds the player's own gunner (when the player flies a bomber) and binds every
    /// gunner to the visuals (spec 0011 S2b): the tracer list in <see cref="CombatVisual"/>
    /// and the muzzle-flash list in <see cref="GunnerVisual"/>. The player gunner engages
    /// the bandits; the player is never a target of its own gunner.
    /// </summary>
    private void BindGunners()
    {
        _playerGunner = CreateGunner(_definition, 0x5EED00000000000UL);
        if (_playerGunner is not null)
        {
            for (int e = 0; e < _enemies.Count; e++)
            {
                _playerGunner.AddTarget(_enemies[e].Target);
            }
        }

        var gunners = new List<GunnerSystem>(_bombers.Count + 1);
        var shooters = new List<(GunnerSystem Gunner, Node3D Shooter)>(_bombers.Count + 1);
        if (_playerGunner is not null)
        {
            gunners.Add(_playerGunner);
            shooters.Add((_playerGunner, _aircraft));
        }

        for (int i = 0; i < _bombers.Count; i++)
        {
            if (_bombers[i].Gunner is { } gunner)
            {
                gunners.Add(gunner);
                shooters.Add((gunner, _bombers[i].Visual));
            }
        }

        // Rework goal 1: --gunner-no-visuals keeps the sim (the gunners are still stepped)
        // but binds no tracers/flashes, so the visuals' frame cost is measurable.
        if (_gunnerNoVisuals)
        {
            return;
        }

        _combat.BindGunners(gunners);
        _gunnerVisual.Bind(shooters);
    }

    /// <summary>
    /// Places the player 6 o'clock high on the B-17G box for the scripted gunner test
    /// (spec 0011 S2b goal 5): 2,000 m astern and 500 m above the lead, heading at it at
    /// the 150 m/s attack speed. The state is set directly (the mounts fire as the player
    /// closes); the per-step controls are the pure <see cref="RunGunnerTest"/> law.
    /// </summary>
    private void SetupGunnerTest()
    {
        _gunnerShots.Clear();
        _gunnerTotalHits = 0;
        _gunnerFirstHitTick = -1;
        _gunnerReported = false;
        _gunnerReportTick = -1;
        _gunnerBoxShotScheduled = false;
        _gunnerTailShotScheduled = false;
        _camPosOverride = null;
        _camTargetOverride = null;
        _camFovOverride = null;
        _gunnerReportTick = 55 * 240;
        _gunnerMountHits = new int[_bombers.Count > 0 && _bombers[0].Gunner is { } g0
            ? g0.MountCount : 0];
        if (_bombers.Count == 0)
        {
            return;
        }

        Vec3 lead = _bombers[0].Sim.State.Position;
        Vec3 start = lead + new Vec3(_gunnerStartPerturbEast, -2000.0, 500.0);
        Vec3 toLead = lead - start;
        double heading = DeterministicMath.Atan2(toLead.X, toLead.Y);
        _sim.State.Position = start;
        _sim.State.VelocityEnu = new Vec3(
            DeterministicMath.Sin(heading), DeterministicMath.Cos(heading), 0.0) * 150.0;
        _sim.State.Orientation = Quat.FromHeading(heading);
        _sim.State.AngularVelocityBody = Vec3.Zero;
        _globeFlight?.ResetPoseFromGrid(_sim.State);
        PublishCombatTarget(_playerTarget, _sim.State, _globeFlight);
        _gunnerPlayerHealthStart = _playerTarget.Health;
        GD.Print($"[gunner-test] start east={start.X:F0} north={start.Y:F0} alt={start.Z:F0} "
            + $"lead=({lead.X:F0},{lead.Y:F0},{lead.Z:F0}) skill={_gunnerSkill}");
        if (_gunnerFineTrace)
            TraceGunnerFine(0);
    }

    /// <summary>
    /// Steps every defensive gunner once (spec 0011 S2b). The AI bombers engage the player
    /// and the bandits; the player's own gunner (if the player flies a bomber) engages the
    /// bandits. The rounds write the targets' health, so the health is synced back to the
    /// sims afterwards. A hit on the player lights the hit flash and is counted for the
    /// gunner test. No allocation, deterministic (only the gunner's own state is read).
    /// </summary>
    private void StepGunners(double dt)
    {
        int hitsOnPlayer = 0;
        for (int i = 0; i < _bombers.Count; i++)
        {
            Bomber bomber = _bombers[i];
            if (bomber.Gunner is not { } gunner || bomber.Sim.Destroyed)
            {
                continue;
            }

            if (bomber.Globe is { } flight)
                flight.StepGunner(gunner, bomber.Sim.State, dt);
            else
                gunner.Step(bomber.Sim.State.Orientation, bomber.Sim.State.Position,
                    bomber.Sim.State.VelocityEnu, _ground, dt);
            for (int h = 0; h < gunner.HitCount; h++)
            {
                int mount = gunner.HitMount(h);
                if (mount >= 0 && mount < _gunnerMountHits.Length)
                {
                    _gunnerMountHits[mount]++;
                }
            }

            hitsOnPlayer += gunner.HitCount;
        }

        if (_playerGunner is { } playerGunner && !_sim.Destroyed)
        {
            if (_globeFlight is { } flight)
                flight.StepGunner(playerGunner, _sim.State, dt);
            else
                playerGunner.Step(_sim.State.Orientation, _sim.State.Position,
                    _sim.State.VelocityEnu, _ground, dt);
        }

        // The rounds changed the targets' health; push it back to the sims.
        _sim.Health = _playerTarget.Health;
        for (int i = 0; i < _enemies.Count; i++)
        {
            _enemies[i].Sim.Health = _enemies[i].Target.Health;
        }

        if (hitsOnPlayer > 0)
        {
            _gunnerTotalHits += hitsOnPlayer;
            _playerHitFlashTimer = 0.05;
            if (_gunnerFirstHitTick < 0)
            {
                _gunnerFirstHitTick = _tick;
                // The hit shot is the chase camera 2 ticks after the first round lands, so
                // the small additive spark is still lit and the damage reads (goal 4).
                if (_gunnerShotsDir is not null)
                {
                    ScheduleGunnerShot(GunnerShotKind.Hit, _tick + 2);
                }
            }
        }
    }

    private void BuildCamera()
    {
        _camera = new Camera3D
        {
            Fov = 72.0f,
            Near = 1.0f,
            Far = MaxViewDistance,
        };
        AddChild(_camera);
        _camera.MakeCurrent();
    }

    private void BuildHud()
    {
        var layer = new CanvasLayer();
        AddChild(layer);

        _hud = new Label
        {
            Position = new Vector2(24.0f, 20.0f),
            Text = "Iron Skies",
        };
        _hud.AddThemeFontSizeOverride("font_size", 18);
        _hud.AddThemeColorOverride("font_color", new Color(0.95f, 0.97f, 0.95f));
        _hud.AddThemeColorOverride("font_shadow_color", new Color(0.0f, 0.0f, 0.0f, 0.8f));
        _hud.AddThemeConstantOverride("shadow_offset_x", 1);
        _hud.AddThemeConstantOverride("shadow_offset_y", 1);
        layer.AddChild(_hud);

        _keyLegend = new Label
        {
            Position = new Vector2(18.0f, 696.0f),
            Text = LocalizationService.Tr("hud.key_legend_sp"),
            MouseFilter = Control.MouseFilterEnum.Ignore,
        };
        _keyLegend.AddThemeFontSizeOverride("font_size", 11);
        _keyLegend.AddThemeColorOverride("font_color", new Color(0.82f, 0.86f, 0.82f, 0.92f));
        _keyLegend.AddThemeColorOverride("font_shadow_color", new Color(0.0f, 0.0f, 0.0f, 0.9f));
        _keyLegend.AddThemeConstantOverride("shadow_offset_x", 1);
        _keyLegend.AddThemeConstantOverride("shadow_offset_y", 1);
        layer.AddChild(_keyLegend);
        if (_globe)
        {
            _navigationMapOpen = HasUserFlag("--globe-nav-map");
            _navigationMap = new GlobeNavigationMap { MouseFilter = Control.MouseFilterEnum.Ignore, Visible = false };
            layer.AddChild(_navigationMap);
            _navigationMap.SetAnchorsAndOffsetsPreset(Control.LayoutPreset.TopRight);
            _navigationMap.OffsetLeft = -286;
            _navigationMap.OffsetRight = -20;
            _navigationMap.OffsetTop = 20;
            _navigationMap.OffsetBottom = 246;
        }

        _crosshair = new Label
        {
            Text = "+",
            Size = new Vector2(32.0f, 32.0f),
            HorizontalAlignment = HorizontalAlignment.Center,
            VerticalAlignment = VerticalAlignment.Center,
        };
        _crosshair.AddThemeFontSizeOverride("font_size", 22);
        _crosshair.AddThemeColorOverride("font_color", new Color(1.0f, 0.85f, 0.4f, 0.9f));
        layer.AddChild(_crosshair);

        _cockpitPanel = new CockpitPanel();
        layer.AddChild(_cockpitPanel);

        _compassPanel = new HudCompassPanel();
        layer.AddChild(_compassPanel);

        _enginePanel = new HudEnginePanel();
        layer.AddChild(_enginePanel);
        _enginePanel.Bind(_definition);

        _telemetryGraphPanel = new HudTelemetryGraphPanel();
        layer.AddChild(_telemetryGraphPanel);

        _visualCaptionsPanel = new HudVisualCaptionsPanel();
        layer.AddChild(_visualCaptionsPanel);

        if (ShouldSuppressKneeboard())
        {
            _kneeboardOpen = false;
            _kneeboardPanel = null;
        }
        else
        {
            _kneeboardPanel = new KneeboardMapPanel();
            layer.AddChild(_kneeboardPanel);
            InitializeKneeboardCatalog(_kneeboardPanel);
        }

        _message = new Label
        {
            Text = "",
            Size = new Vector2(420.0f, 44.0f),
            HorizontalAlignment = HorizontalAlignment.Center,
            VerticalAlignment = VerticalAlignment.Center,
            Visible = false,
        };
        _message.AddThemeFontSizeOverride("font_size", 30);
        _message.AddThemeColorOverride("font_shadow_color", new Color(0.0f, 0.0f, 0.0f, 0.9f));
        _message.AddThemeConstantOverride("shadow_offset_x", 2);
        _message.AddThemeConstantOverride("shadow_offset_y", 2);
        layer.AddChild(_message);

        _headTrackStatusLabel = new Label
        {
            Text = "",
            Size = new Vector2(360.0f, 28.0f),
            HorizontalAlignment = HorizontalAlignment.Center,
            VerticalAlignment = VerticalAlignment.Center,
            Visible = false,
            MouseFilter = Control.MouseFilterEnum.Ignore,
        };
        _headTrackStatusLabel.AddThemeFontSizeOverride("font_size", 16);
        _headTrackStatusLabel.AddThemeColorOverride("font_color", new Color(0.75f, 0.96f, 0.80f));
        _headTrackStatusLabel.AddThemeColorOverride("font_shadow_color", new Color(0.0f, 0.0f, 0.0f, 0.9f));
        _headTrackStatusLabel.AddThemeConstantOverride("shadow_offset_x", 1);
        _headTrackStatusLabel.AddThemeConstantOverride("shadow_offset_y", 1);
        layer.AddChild(_headTrackStatusLabel);

        _cinemaCameraBadge = new Label
        {
            Text = "",
            Position = new Vector2(20.0f, 18.0f),
            Visible = false,
            MouseFilter = Control.MouseFilterEnum.Ignore,
        };
        _cinemaCameraBadge.AddThemeFontSizeOverride("font_size", 12);
        _cinemaCameraBadge.AddThemeColorOverride("font_color", new Color(0.98f, 0.92f, 0.72f, 0.96f));
        _cinemaCameraBadge.AddThemeColorOverride("font_shadow_color", new Color(0.0f, 0.0f, 0.0f, 0.9f));
        _cinemaCameraBadge.AddThemeConstantOverride("shadow_offset_x", 1);
        _cinemaCameraBadge.AddThemeConstantOverride("shadow_offset_y", 1);
        var cinemaBadgeStyle = new StyleBoxFlat
        {
            BgColor = new Color(0.05f, 0.08f, 0.07f, 0.72f),
            BorderColor = new Color(0.76f, 0.68f, 0.44f, 0.65f),
            BorderWidthLeft = 1,
            BorderWidthTop = 1,
            BorderWidthRight = 1,
            BorderWidthBottom = 1,
            CornerRadiusTopLeft = 4,
            CornerRadiusTopRight = 4,
            CornerRadiusBottomLeft = 4,
            CornerRadiusBottomRight = 4,
            ContentMarginLeft = 10.0f,
            ContentMarginRight = 10.0f,
            ContentMarginTop = 4.0f,
            ContentMarginBottom = 4.0f,
        };
        _cinemaCameraBadge.AddThemeStyleboxOverride("normal", cinemaBadgeStyle);
        layer.AddChild(_cinemaCameraBadge);
    }

    private void ApplyHudAccessibilityStyle()
    {
        AccessibilityPalette palette = GameSettings.CurrentPalette;
        if (_hud is not null)
        {
            _hud.Scale = new Vector2(GameSettings.HudScale, GameSettings.HudScale);
            _hud.AddThemeColorOverride(
                "font_color",
                GameSettings.HudHighContrast
                    ? new Color(0.99f, 1.00f, 0.99f)
                    : UiAccessibility.ToColor(palette.TextPrimary));
            if (GameSettings.HudHighContrast)
            {
                _hud.AddThemeStyleboxOverride(
                    "normal", UiAccessibility.CreateHudBackdropStyle(palette, highContrast: true, 8.0f, 5.0f));
            }
            else
            {
                _hud.RemoveThemeStyleboxOverride("normal");
            }
        }

        if (_keyLegend is not null)
        {
            _keyLegend.AddThemeColorOverride(
                "font_color",
                GameSettings.HudHighContrast
                    ? new Color(0.96f, 0.98f, 0.96f)
                    : UiAccessibility.ToColor(palette.TextMuted, 0.95f));
            if (GameSettings.HudHighContrast)
            {
                _keyLegend.AddThemeStyleboxOverride(
                    "normal", UiAccessibility.CreateHudBackdropStyle(palette, highContrast: true, 6.0f, 2.0f));
            }
            else
            {
                _keyLegend.RemoveThemeStyleboxOverride("normal");
            }
        }

        if (_crosshair is not null)
        {
            _crosshair.AddThemeColorOverride("font_color", UiAccessibility.ToColor(palette.TargetReticle));
        }

        if (_message is not null)
        {
            if (GameSettings.HudHighContrast)
            {
                _message.AddThemeStyleboxOverride(
                    "normal", UiAccessibility.CreateHudBackdropStyle(palette, highContrast: true, 12.0f, 6.0f));
            }
            else
            {
                _message.RemoveThemeStyleboxOverride("normal");
            }
        }

        _cockpitPanel?.ApplyAccessibility(GameSettings.ColorVision, GameSettings.HudHighContrast);
        _compassPanel?.ApplyAccessibility(GameSettings.ColorVision, GameSettings.HudHighContrast);
        _enginePanel?.ApplyAccessibility(GameSettings.ColorVision, GameSettings.HudHighContrast);
        _telemetryGraphPanel?.ApplyAccessibility(GameSettings.ColorVision, GameSettings.HudHighContrast);
    }

    private void OnInGameSettingsChanged()
    {
        if (_keyLegend is not null)
        {
            _keyLegend.Text = LocalizationService.Tr("hud.key_legend_sp");
        }

        ApplyGraphicsQuality();
        ApplyHudAccessibilityStyle();
        SyncHeadTrackingConfig();
        if (!GameSettings.CockpitCameraShakeEnabled)
        {
            _cockpitLifeState.Reset();
            _cockpitImpulseModel.Reset();
            _cockpitViewStabilizer.Reset();
        }
        _mapEditor?.ApplyAccessibility();
        _sortieDebriefPanel?.ApplyAccessibility();
        if (_sim is not null)
        {
            Vector2 viewport = GetViewport().GetVisibleRect().Size;
            _compassPanel.RefreshPresentation(
                GameSettings.HudScale, viewport, GameSettings.ColorVision, GameSettings.HudHighContrast);
            _enginePanel.SyncFrom(
                _sim, in _lastPlayerControls, GameSettings.HudScale, viewport,
                GameSettings.ColorVision, GameSettings.HudHighContrast);
            _telemetryGraphPanel.RefreshPresentation(
                GameSettings.HudScale, viewport, GameSettings.ColorVision, GameSettings.HudHighContrast);
            _visualCaptionsPanel.RefreshPresentation(
                GameSettings.HudScale, GameSettings.UiTextScale, viewport,
                GameSettings.ColorVision, GameSettings.HudHighContrast);
            if (_kneeboardPanel is not null)
            {
                float bottomReserve = _enginePanel.Visible
                    ? _enginePanel.Size.Y * Mathf.Clamp(GameSettings.HudScale, 0.8f, 1.6f) + 30.0f
                    : 0.0f;
                _kneeboardPanel.RefreshPlacement(GameSettings.HudScale, viewport, bottomReserve);
            }
        }
    }

    private void BuildInGameMenu()
    {
        _inGameMenu = new InGameMenu();
        AddChild(_inGameMenu);
        _inGameMenu.Configure(
            InGameMenu.MenuKind.SinglePlayer,
            RestartMission,
            ChangeMissionOrAircraft,
            BackToMainMenu,
            BackToMainMenu,
            ExitGame,
            ToggleMapEditorFromMenu,
            _sortieDebriefPanel is not null ? OpenSortieDebriefFromMenu : null);
        _inGameMenu.Opened += PauseForMenu;
        _inGameMenu.Continued += ResumeFromMenu;
        _inGameMenu.SettingsChanged += OnInGameSettingsChanged;
    }

    private void PauseForMenu()
    {
        _stepClock.SetPaused(true);
        _compassPanel.Visible = false;
        _enginePanel.Visible = false;
        _telemetryGraphPanel.Visible = false;
        _visualCaptionsPanel.Visible = false;
        if (_kneeboardPanel is not null)
        {
            _kneeboardPanel.Visible = false;
        }
        if (_sortieDebriefPanel is { IsOpen: true })
        {
            _sortieDebriefPanel.Close(notify: false);
        }
        Input.MouseMode = Input.MouseModeEnum.Visible;
        GetTree().Paused = true;
    }

    private void ResumeFromMenu()
    {
        GetTree().Paused = false;
        _stepClock.SetPaused(false);
        if (_mapEditor is { IsEditing: true })
        {
            Input.MouseMode = Input.MouseModeEnum.Visible;
            return;
        }

        UpdateEnginePanelVisibility();
        Input.MouseMode = Input.MouseModeEnum.Captured;
    }

    private void ResumeBeforeTransition()
    {
        GetTree().Paused = false;
        _stepClock.SetPaused(false);
        Input.MouseMode = Input.MouseModeEnum.Visible;
    }

    private void UpdateEnginePanelVisibility()
    {
        bool inHeroCockpit = _cameraMode == CameraMode.Cockpit && _aircraft.HasActiveHeroCockpit;
        UpdateEnginePanelVisibility(inHeroCockpit);
    }

    private void UpdateEnginePanelVisibility(bool inHeroCockpit)
    {
        bool paused = GetTree().Paused || (_inGameMenu is { IsOpen: true });
        _compassPanel.Visible = HudMessagePolicy.ShouldShowCompassPanel(_hudVisible, paused);
        _enginePanel.Visible = HudMessagePolicy.ShouldShowEnginePanel(
            _hudVisible, _enginePanelVisible, paused, inHeroCockpit);
        bool showGraphs = HudMessagePolicy.ShouldShowTelemetryGraphs(
            _hudVisible, _telemetryGraphsVisible, paused);
        if (showGraphs && !_telemetryGraphPanel.Visible)
        {
            _telemetryGraphPanel.Visible = true;
            _telemetryGraphPanel.RefreshPresentation(
                GameSettings.HudScale,
                GetViewport().GetVisibleRect().Size,
                GameSettings.ColorVision,
                GameSettings.HudHighContrast);
        }
        else
        {
            _telemetryGraphPanel.Visible = showGraphs;
        }

        _visualCaptionsPanel.Visible = HudMessagePolicy.ShouldShowVisualCaptions(
            _hudVisible, GameSettings.VisualCaptionsEnabled, paused, _visualCaptionsPanel.ActiveCount);
        if (_kneeboardPanel is not null)
        {
            _kneeboardPanel.Visible = _hudVisible && _kneeboardOpen && !paused;
        }
    }

    private void RestartMission()
    {
        ResumeBeforeTransition();
        LoadingScreen.Go("res://scenes/Main.tscn", "Restarting mission",
            "Building terrain, structures and aircraft");
    }

    private void ChangeMissionOrAircraft()
    {
        ResumeBeforeTransition();
        LaunchConfig.OpenSinglePlayerSetup = true;
        LoadingScreen.Go("res://scenes/Launcher.tscn", "Returning to the menu");
    }

    private void BackToMainMenu()
    {
        ResumeBeforeTransition();
        LoadingScreen.Go("res://scenes/Launcher.tscn", "Returning to the menu");
    }

    private static bool IsMenuOpenEvent(InputEvent @event)
    {
        if (@event is InputEventKey key && key.Pressed && !key.Echo)
        {
            return key.Keycode == Key.Escape || key.PhysicalKeycode == Key.Escape;
        }

        return @event is InputEventJoypadButton button && button.Pressed
            && button.ButtonIndex == JoyButton.Start;
    }

    private void ExitGame()
    {
        ResumeBeforeTransition();
        GetTree().Quit();
    }

    private async void CaptureInGameMenu(string path, bool confirmation)
    {
        _inGameMenu.Open();
        if (confirmation)
        {
            _inGameMenu.ShowConfirmationForScreenshot();
        }
        else if (HasUserFlag("--menu-settings"))
        {
            _inGameMenu.ShowSettingsForScreenshot();
        }

        await ToSignal(
            GetTree().CreateTimer(0.5, processAlways: true),
            SceneTreeTimer.SignalName.Timeout);
        await ToSignal(RenderingServer.Singleton, RenderingServer.SignalName.FramePostDraw);
        Image image = GetViewport().GetTexture().GetImage();
        string directory = System.IO.Path.GetDirectoryName(path) ?? ".";
        DirAccess.MakeDirRecursiveAbsolute(ProjectSettings.GlobalizePath(directory));
        Error error = image.SavePng(path);
        if (error != Error.Ok)
        {
            GD.PushError($"Menu screenshot failed: {error}");
        }

        GetTree().Quit();
    }

    public override void _Notification(int what)
    {
        // Never leave the desktop cursor captured if the window loses focus
        // mid-orbit (e.g. alt-tab while holding the right mouse button).
        if (what == NotificationApplicationFocusOut || what == NotificationWMWindowFocusOut)
        {
            Input.MouseMode = Input.MouseModeEnum.Visible;
        }
    }

    public override void _UnhandledInput(InputEvent @event)
    {
        if (@event is InputEventKey debriefKey && debriefKey.Pressed && !debriefKey.Echo
            && (debriefKey.Keycode == Key.Tab || debriefKey.PhysicalKeycode == Key.Tab)
            && _sortieDebriefPanel is not null
            && !_inGameMenu.IsOpen
            && _mapEditor is not { IsEditing: true })
        {
            ToggleSortieDebrief();
            GetViewport().SetInputAsHandled();
            return;
        }

        if (IsMenuOpenEvent(@event))
        {
            if (_sortieDebriefPanel is { IsOpen: true })
            {
                _sortieDebriefPanel.Close();
                GetViewport().SetInputAsHandled();
                return;
            }

            if (!_inGameMenu.IsOpen)
            {
                _inGameMenu.Open();
            }

            GetViewport().SetInputAsHandled();
            return;
        }

        if (_sortieDebriefPanel is { IsOpen: true })
        {
            return;
        }

        if (_mapEditor is { IsEditing: true })
        {
            return;
        }

        if (@event is InputEventMouseButton button)
        {
            if (button.ButtonIndex == MouseButton.Right)
            {
                // Capture while orbiting: relative motion is unbounded, so the
                // camera can spin through the nose-on view on any window size.
                Input.MouseMode = button.Pressed
                    ? Input.MouseModeEnum.Captured
                    : Input.MouseModeEnum.Visible;
                GetViewport().SetInputAsHandled();
                return;
            }

            if (!button.Pressed)
            {
                return;
            }

            if (button.ButtonIndex == MouseButton.WheelUp)
            {
                if (_cameraMode == CameraMode.Flyby)
                {
                    if (_flybyManualPositioned)
                    {
                        _flybyDistance = Mathf.Clamp(_flybyDistance - 3.0f, 10.0f, 180.0f);
                    }
                    else
                    {
                        _flybyFovOffsetDeg = Mathf.Clamp(_flybyFovOffsetDeg - 3.0f, -24.0f, 36.0f);
                    }
                }
                else
                {
                    _chaseDistance = Mathf.Clamp(_chaseDistance - 2.0f, 8.0f, 90.0f);
                }

                GetViewport().SetInputAsHandled();
            }
            else if (button.ButtonIndex == MouseButton.WheelDown)
            {
                if (_cameraMode == CameraMode.Flyby)
                {
                    if (_flybyManualPositioned)
                    {
                        _flybyDistance = Mathf.Clamp(_flybyDistance + 3.0f, 10.0f, 180.0f);
                    }
                    else
                    {
                        _flybyFovOffsetDeg = Mathf.Clamp(_flybyFovOffsetDeg + 3.0f, -24.0f, 36.0f);
                    }
                }
                else
                {
                    _chaseDistance = Mathf.Clamp(_chaseDistance + 2.0f, 8.0f, 90.0f);
                }

                GetViewport().SetInputAsHandled();
            }

            return;
        }

        if (@event is InputEventMouseMotion motion
            && Input.IsMouseButtonPressed(MouseButton.Right))
        {
            if (IsAutomatedCameraLocked())
            {
                return;
            }

            if (_cameraMode == CameraMode.Cockpit)
            {
                _cockpitLook.ApplyMouseDelta(motion.Relative.X, motion.Relative.Y);
            }
            else if (_cameraMode == CameraMode.Chase)
            {
                _chaseYaw = Mathf.Wrap(
                    _chaseYaw - motion.Relative.X * 0.004f, -Mathf.Pi, Mathf.Pi);
                _chasePitch = Mathf.Clamp(
                    _chasePitch + motion.Relative.Y * 0.15f, -12.0f, 85.0f);
            }
            else if (_cameraMode == CameraMode.Flyby)
            {
                EnsureFlybyManualPositioned();
                _flybyYawRad = Mathf.Wrap(
                    _flybyYawRad - motion.Relative.X * 0.004f, -Mathf.Pi, Mathf.Pi);
                _flybyPitchDeg = Mathf.Clamp(
                    _flybyPitchDeg + motion.Relative.Y * 0.15f, -35.0f, 75.0f);
            }

            GetViewport().SetInputAsHandled();
        }
    }

    private void EnsureFlybyManualPositioned()
    {
        if (_flybyManualPositioned)
        {
            return;
        }

        _flybyManualPositioned = true;
        if (_hasLastFlybyPose)
        {
            Vec3 rel = _lastFlybyPose.PositionEnu - _lastFlybyPose.LookTargetEnu;
            double horiz = System.Math.Sqrt(rel.X * rel.X + rel.Y * rel.Y);
            _flybyYawRad = horiz > 1e-6 ? MathF.Atan2((float)rel.Y, (float)rel.X) : 0.0f;
            _flybyPitchDeg = Mathf.Clamp(
                Mathf.RadToDeg(MathF.Atan2((float)rel.Z, MathF.Max((float)horiz, 1e-3f))),
                -35.0f, 75.0f);
            _flybyDistance = Mathf.Clamp((float)rel.Length, 10.0f, 180.0f);
        }
        else
        {
            _flybyYawRad = 0.0f;
            _flybyPitchDeg = 8.0f;
            _flybyDistance = 28.0f;
        }
    }

    private void ResetView()
    {
        if (!IsHeadTrackingBypassed())
        {
            _headTrackingModel.Recenter();
            if (GameSettings.HeadTrackingEnabled
                && _headTrackingModel.HasSample
                && !_headTrackingModel.IsPaused)
            {
                ShowHeadTrackStatus(LocalizationService.Tr("hud.head_tracking_recentered"));
            }
        }

        if (!IsAutomatedCameraLocked() || _cameraMode != CameraMode.Cockpit)
        {
            _cockpitLook.Reset(
                _cameraMode == CameraMode.Cockpit
                    ? CockpitLookModel.DefaultCockpitPitchRadians
                    : 0.0);
        }
        _chaseYaw = 0.0f;
        _chasePitch = 15.0f;
        _chaseDistance = 26.0f;
        _seatHeight = 0.72f;
        _flybyState.Reset();
        _hasLastFlybyPose = false;
        _flybyManualPositioned = false;
        _flybyYawRad = 0.0f;
        _flybyPitchDeg = 0.0f;
        _flybyDistance = 28.0f;
        _flybyFovOffsetDeg = 0.0f;
        _trackState.Reset();
    }

    private bool IsAutomatedCameraLocked() =>
        _lockCockpitLook
        || _benchmarkMode
        || _warmupTest
        || _perfBox
        || _traversalTest
        || _structuresTest
        || _forestsTest
        || _takeoffTest
        || _missionTest
        || _strikeTest
        || _gunnerTest
        || _formationTest
        || _destructionTest
        || _damageTest
        || _camFixedOffset.HasValue
        || _chaseSwayEnabled
        || _chaseOrbitRateDegPerSec != 0.0f;

    private bool IsHeadTrackingBypassed() => IsAutomatedCameraLocked();

    private void SyncHeadTrackingConfig()
    {
        bool active = GameSettings.HeadTrackingEnabled && !IsHeadTrackingBypassed();
        _headTrackingReceiver.Configure(active, GameSettings.HeadTrackingUdpPort);
        _headTrackingModel.Sampling = GameSettings.HeadTrackingSampling;
        if (!active)
        {
            _headTrackingModel.Reset();
        }
    }

    private void ShowHeadTrackStatus(string text)
    {
        if (_headTrackStatusLabel is null)
        {
            return;
        }

        _headTrackStatusLabel.Text = text;
        _headTrackStatusRemaining = 2.0;
        _headTrackStatusLabel.Visible = _hudVisible;
    }

    private void ApplyCameraLook(double yaw, double pitch)
    {
        if (IsAutomatedCameraLocked() || _screenshotPath is not null)
        {
            return;
        }
        if (_cameraMode == CameraMode.Cockpit)
        {
            _cockpitLook.ApplyPanInput(yaw, pitch, PhysicsDt);
        }
        else if (_cameraMode == CameraMode.Chase)
        {
            _chaseYaw = Mathf.Wrap(
                _chaseYaw + (float)(yaw * 1.5 * PhysicsDt), -Mathf.Pi, Mathf.Pi);
            _chasePitch = Mathf.Clamp(
                _chasePitch + (float)(pitch * 40.0 * PhysicsDt), -12.0f, 85.0f);
        }
        else if (_cameraMode == CameraMode.Flyby)
        {
            if (System.Math.Abs(yaw) > 1e-6 || System.Math.Abs(pitch) > 1e-6)
            {
                EnsureFlybyManualPositioned();
                _flybyYawRad = Mathf.Wrap(
                    _flybyYawRad + (float)(yaw * 1.5 * PhysicsDt), -Mathf.Pi, Mathf.Pi);
                _flybyPitchDeg = Mathf.Clamp(
                    _flybyPitchDeg + (float)(pitch * 40.0 * PhysicsDt), -35.0f, 75.0f);
            }
        }
    }

    /// <summary>
    /// Rebases the render frame when the player crosses a 4 km cell. Static geometry
    /// moves with one parent node and the terrain shader rects are re-expressed in the
    /// new render space. The camera is placed rigidly from the sim state afterwards, so
    /// it does not need shifting here.
    /// </summary>
    private void UpdateRenderOrigin(bool force = false)
    {
        bool changed = _renderOrigin.Update(
            _sim.State.Position.X, _sim.State.Position.Y);
        if (!changed && !force)
        {
            return;
        }

        if (_worldRoot is not null)
        {
            _worldRoot.Position = _renderOrigin.WorldNodePosition;
        }

        if (_renderOrigin.Globe is { } globe)
        {
            globe.Rebase(_renderOrigin.East, _renderOrigin.North);
            _clouds?.UpdateGlobe(
                globe, _renderOrigin.East, _renderOrigin.North,
                _viewRange?.OuterMeters ?? TerrainWorld.DefaultViewRangeMeters);
        }
        _terrain?.SetRenderOrigin(_renderOrigin);
    }

    private void UpdateCamera(double delta = 0.0)
    {
        if (_headTrackStatusLabel is not null && _headTrackStatusRemaining > 0.0)
        {
            _headTrackStatusRemaining -= delta;
            if (_headTrackStatusRemaining <= 0.0 || !_hudVisible)
            {
                _headTrackStatusLabel.Visible = false;
            }
            else
            {
                Vector2 vp = GetViewport().GetVisibleRect().Size;
                _headTrackStatusLabel.Position = new Vector2(vp.X * 0.5f - 180.0f, vp.Y - 84.0f);
                _headTrackStatusLabel.Visible = true;
            }
        }

        _camera.Near = _cameraMode == CameraMode.Cockpit ? 0.05f : 1.0f;
        if (_cameraMode != _lastCameraMode)
        {
            _cockpitViewStabilizer.Reset();
            _lastCameraMode = _cameraMode;
        }
        bool cockpit = _cameraMode == CameraMode.Cockpit;
        bool cinemaCamera = _cameraMode is CameraMode.Flyby or CameraMode.Track;
        _aircraft.SetCockpitView(cockpit, _useHeroCockpit);
        bool heroCockpit = _aircraft.HasActiveHeroCockpit;
        _crosshair.Visible = HudMessagePolicy.ShouldShowFallbackCrosshair(_hudVisible, cockpit, heroCockpit);
        _cockpitPanel.Visible = _hudVisible && cockpit && (!heroCockpit || _forceCockpitOverlay);
        UpdateEnginePanelVisibility(cockpit && heroCockpit);
        UpdateCinemaCameraBadge(cinemaCamera);
        if (_cockpitLight is not null)
        {
            bool showFallbackLight = cockpit && !heroCockpit;
            _cockpitLight.Visible = showFallbackLight;
            if (showFallbackLight)
            {
                bool night = SkyAtmosphereModel.Current.SunElevationDegrees <= 0.0f;
                _cockpitLight.LightColor = night
                    ? new Color(0.70f, 0.94f, 0.72f)
                    : new Color(1.0f, 0.92f, 0.80f);
                _cockpitLight.LightEnergy = night ? 0.50f : 0.30f;
            }
        }

        // A scripted strike-test shot overrides the chase camera in the half second before
        // its capture tick (spec 0011 S5b rework goal 2).
        UpdateStrikeShotCamera();
        // A scripted gunner-test shot overrides it the same way (spec 0011 S2b goal 4).
        UpdateGunnerShotCamera();
        if (_screenshotTarget is null && _screenshotLook is { } lookAt && _spawnSet && _spawnAltitude > 0)
        {
            double radians = lookAt.Heading * Math.PI / 180.0;
            double te = _spawnEast + Math.Sin(radians) * lookAt.Distance;
            double tn = _spawnNorth + Math.Cos(radians) * lookAt.Distance;
            _screenshotTarget = new Vec3(te, tn, _ground.HeightAt(te, tn));
        }
        if (_screenshotOffsetCam is { } offCam && _screenshotOffsetTarget is { } offTgt)
        {
            double fwdE = Math.Sin(_resolvedStartHeadingRad);
            double fwdN = Math.Cos(_resolvedStartHeadingRad);
            double rightE = fwdN;
            double rightN = -fwdE;
            double camE = _resolvedStartEast + offCam.East * rightE + offCam.North * fwdE;
            double camN = _resolvedStartNorth + offCam.East * rightN + offCam.North * fwdN;
            double tgtE = _resolvedStartEast + offTgt.X * rightE + offTgt.Y * fwdE;
            double tgtN = _resolvedStartNorth + offTgt.X * rightN + offTgt.Y * fwdN;
            Vec3 camEnu = new(camE, camN, _ground.HeightAt(camE, camN) + offCam.Up);
            Vec3 tgtEnu = new(tgtE, tgtN, _ground.HeightAt(tgtE, tgtN) + offTgt.Z);
            Vector3 camUp = _renderOrigin.Globe is { } gr
                ? gr.Orientation(camEnu, Basis.Identity).Y
                : Vector3.Up;
            _camera.Fov = offCam.Fov;
            _camera.GlobalPosition = SimBridge.ToGodot(camEnu, _renderOrigin);
            _camera.LookAt(SimBridge.ToGodot(tgtEnu, _renderOrigin), camUp);
            return;
        }
        if (_screenshotTarget is { } fixedTarget && _spawnSet && _spawnAltitude > 0)
        {
            _camera.Fov = 70.0f;
            _camera.GlobalPosition = SimBridge.ToGodot(
                new Vec3(_spawnEast, _spawnNorth, _spawnAltitude), _renderOrigin);
            _camera.LookAt(SimBridge.ToGodot(fixedTarget, _renderOrigin), Vector3.Up);
            return;
        }
        if (_audioFlybyCamEnu is { } flybyCamEnu)
        {
            _camera.Fov = 55.0f;
            _camera.GlobalPosition = SimBridge.ToGodot(flybyCamEnu, _renderOrigin);
            _camera.LookAt(SimBridge.ToGodot(_audioFlybyLookEnu, _renderOrigin), Vector3.Up);
            return;
        }
        if (_camPosOverride is not null && _camTargetOverride is not null)
        {
            _camera.Fov = _camFovOverride ?? 72.0f;
            _camera.GlobalPosition = _camPosOverride.Value;
            _camera.LookAt(_camTargetOverride.Value, Vector3.Up);
            return;
        }
        if (_camFixedOffset is { } fx)
        {
            StepCockpitCameraImpulse(delta, inCockpit: false);
            _aircraft.SetCockpitView(false, _useHeroCockpit);
            _aircraft.SetCockpitPanelOffset(Vector3.Zero);
            if (!_camFixedAnchorInitialized)
            {
                Vec3 acPos = _viewPosition;
                Vec3 upDir = _globe
                    ? CameraCinemaModel.ComputeGlobeLocalUpFromEcef(acPos)
                    : Vec3.UnitZ;
                Vec3 rawFwd = _viewOrientation.Rotate(Vec3.UnitX);
                Vec3 horizFwd = (rawFwd - upDir * rawFwd.Dot(upDir)).NormalizedOrZero();
                if (horizFwd.LengthSquared < 1e-6)
                {
                    horizFwd = Vec3.UnitY;
                }
                Vec3 horizRight = Vec3.Cross(horizFwd, upDir).NormalizedOrZero();
                if (horizRight.LengthSquared < 1e-6)
                {
                    horizRight = Vec3.UnitX;
                }

                Vec3 anchor = acPos
                    + horizRight * fx.RightM
                    + horizFwd * fx.FwdM
                    + upDir * fx.UpOffsetM;
                if (!_globe)
                {
                    double g = SampleCinemaGroundHeight(anchor.X, anchor.Y);
                    anchor = new Vec3(anchor.X, anchor.Y, System.Math.Max(anchor.Z, g + 12.0));
                }
                _camFixedAnchorPos = anchor;
                _camFixedAnchorInitialized = true;
            }

            Vec3 desiredLook = _viewPosition;
            if (_camFixedTrackBombs)
            {
                if (_camFixedImpactCount > 0)
                {
                    Vec3 anchorUp = _globe
                        ? CameraCinemaModel.ComputeGlobeLocalUpFromEcef(_camFixedAnchorPos)
                        : Vec3.UnitZ;
                    desiredLook = _camFixedImpactSum * (1.0 / _camFixedImpactCount) + anchorUp * 18.0;
                }
                else if (_sim.Stores.FallingCount > 0)
                {
                    Vec3 bombSum = Vec3.Zero;
                    int bombCount = _sim.Stores.FallingCount;
                    for (int i = 0; i < bombCount; i++)
                    {
                        bombSum += _sim.Stores.FallingPositionAt(i);
                    }
                    desiredLook = bombSum * (1.0 / bombCount);
                }
            }

            CameraCinemaPose fixedPose = CameraCinemaModel.StepFixedVantageCamera(
                ref _camFixedState,
                _camFixedAnchorPos,
                desiredLook,
                fx.FovDeg,
                delta,
                _camFixedTrackBombs ? 0.28 : 0.10);
            ApplyCinemaCameraPose(in fixedPose);
            return;
        }

        // --perf-box: a fixed camera behind and above the box so every aircraft is in view
        // (the draw-call measurement must see the whole formation). It follows the leader,
        // so the box stays framed as it flies. The 640 m stand-off keeps all aircraft inside
        // the LOD0/1/2 band (none reaches the 1,500 m impostor), matching the 36 + 16
        // gallery measurement.
        if (_perfBox && _bombers.Count > 0)
        {
            int leadIndex = _bomberFormation?.LeaderIndex is int li
                && li >= 0 && li < _bombers.Count
                ? li
                : 0;
            Basis leadBasis = SimBridge.ToGodot(_bombers[leadIndex].Sim.State.Orientation);
            Vector3 leadPos = SimBridge.ToGodot(
                _bombers[leadIndex].Sim.State.Position, _renderOrigin);
            _camera.Fov = 50.0f;
            // 3/4 front-side gallery view (matches the original 36 + 16 measurement):
            // the box recedes diagonally so the far half is frustum-culled / at the
            // impostor band, as in the gallery, instead of the all-visible worst case.
            Vector3 centre = leadPos + leadBasis.Z * 240.0f;
            _camera.GlobalPosition = centre + leadBasis.X * 165.0f
                + leadBasis.Z * 150.0f + Vector3.Up * 70.0f;
            _camera.LookAt(centre, Vector3.Up);
            return;
        }

        if (cockpit)
        {
            bool wideDown = FlightInput.Pressed(FlightAction.CockpitFovWide);
            bool normalDown = FlightInput.Pressed(FlightAction.CockpitFovNormal);
            bool zoomDown = FlightInput.Pressed(FlightAction.CockpitFovZoom);
            _cockpitFovModel.Update(
                GameSettings.CockpitFovControlMode,
                wideJustPressed: wideDown && !_prevFovWideKey,
                normalJustPressed: normalDown && !_prevFovNormalKey,
                zoomJustPressed: zoomDown && !_prevFovZoomKey,
                joystickAxisAvailable: HotasInput.IsAxisAvailable(HotasAxis.CockpitFov),
                joystickAxisValue: HotasInput.GetAxis(HotasAxis.CockpitFov),
                deltaSeconds: delta);
            _prevFovWideKey = wideDown;
            _prevFovNormalKey = normalDown;
            _prevFovZoomKey = zoomDown;
        }
        else
        {
            _prevFovWideKey = false;
            _prevFovNormalKey = false;
            _prevFovZoomKey = false;
        }

        _camera.Fov = cockpit ? (float)_cockpitFovModel.CurrentFovDegrees : 72.0f;

        if (_cameraMode == CameraMode.Top)
        {
            StepCockpitCameraImpulse(delta, inCockpit: false);
            Vector3 target = SimBridge.ToGodot(_viewPosition, _renderOrigin);
            _camera.GlobalPosition = target + new Vector3(0.0f, 700.0f, 0.0f);
            _camera.LookAt(target, new Vector3(0.0f, 0.0f, -1.0f));
            return;
        }

        if (_cameraMode == CameraMode.Flyby)
        {
            StepCockpitCameraImpulse(delta, inCockpit: false);
            _aircraft.SetCockpitPanelOffset(Vector3.Zero);
            Vec3 acPos = _viewPosition;
            CinemaAircraftInput acInput = new(
                PositionEnu: acPos,
                VelocityEnu: _viewVelocity,
                ForwardEnu: _viewOrientation.Rotate(Vec3.UnitX),
                RightEnu: _viewOrientation.Rotate(Vec3.UnitY),
                UpEnu: -_viewOrientation.Rotate(Vec3.UnitZ),
                GroundHeightM: SampleCinemaGroundHeight(acPos.X, acPos.Y));
            FlybyConfig flyCfg = FlybyConfig.Default;
            CameraCinemaPose pose;
            if (_flybyManualPositioned)
            {
                double flybyPitchRad = Mathf.DegToRad(_flybyPitchDeg);
                (double camE, double camN) = CameraCinemaModel.PredictFlybyPositionedHorizontal(
                    in acInput, _flybyYawRad, flybyPitchRad, _flybyDistance);
                double camGroundH = SampleCinemaGroundHeight(camE, camN);
                pose = CameraCinemaModel.ComputeFlybyPositionedPose(
                    in acInput,
                    _flybyYawRad,
                    flybyPitchRad,
                    _flybyDistance,
                    flyCfg.CloseFovDegrees + _flybyFovOffsetDeg,
                    camGroundH,
                    flyCfg.MinTerrainClearanceM);
            }
            else
            {
                double anchorGroundH;
                if (CameraCinemaModel.NeedsFlybyReplant(in _flybyState, in acInput, in flyCfg))
                {
                    (double predE, double predN) = CameraCinemaModel.PredictFlybyAnchorHorizontal(
                        in acInput, _flybyState.PassCount, in flyCfg);
                    anchorGroundH = SampleCinemaGroundHeight(predE, predN);
                }
                else
                {
                    anchorGroundH = SampleCinemaGroundHeight(_flybyState.AnchorEnu.X, _flybyState.AnchorEnu.Y);
                }

                pose = CameraCinemaModel.StepFlyby(
                    ref _flybyState, in acInput, anchorGroundH, delta, in flyCfg);
                if (_flybyFovOffsetDeg != 0.0f)
                {
                    double fov = System.Math.Clamp(pose.FovDegrees + _flybyFovOffsetDeg, 18.0, 75.0);
                    pose = pose with { FovDegrees = fov };
                }
            }

            _lastFlybyPose = pose;
            _hasLastFlybyPose = true;
            ApplyCinemaCameraPose(in pose);
            return;
        }

        if (_cameraMode == CameraMode.Track)
        {
            StepCockpitCameraImpulse(delta, inCockpit: false);
            _aircraft.SetCockpitPanelOffset(Vector3.Zero);
            Vec3 acPos = _viewPosition;
            CinemaAircraftInput acInput = new(
                PositionEnu: acPos,
                VelocityEnu: _viewVelocity,
                ForwardEnu: _viewOrientation.Rotate(Vec3.UnitX),
                RightEnu: _viewOrientation.Rotate(Vec3.UnitY),
                UpEnu: -_viewOrientation.Rotate(Vec3.UnitZ),
                GroundHeightM: SampleCinemaGroundHeight(acPos.X, acPos.Y));
            TrackConfig trkCfg = TrackConfig.Default;
            CinemaTargetInput targetInput = ResolveTrackCinemaTarget(acPos);
            (double camE, double camN) = CameraCinemaModel.PredictTrackCameraHorizontal(
                in _trackState, in acInput, in targetInput, delta, in trkCfg);
            double camGroundH = SampleCinemaGroundHeight(camE, camN);
            CameraCinemaPose pose = CameraCinemaModel.StepTrack(
                ref _trackState, in acInput, in targetInput, camGroundH, delta, in trkCfg);
            _lastTrackTargetKind = pose.TargetKind;
            UpdateCinemaCameraBadge(true);
            ApplyCinemaCameraPose(in pose);
            return;
        }

        if (_cameraMode == CameraMode.Cockpit)
        {
            var cockpitBasis = SimBridge.ToGodot(_viewOrientation);
            if (_renderOrigin.Globe is { } cockpitGlobe)
            {
                cockpitBasis = cockpitGlobe.Orientation(_viewPosition, cockpitBasis);
            }
            Vector3 aircraft = SimBridge.ToGodot(
                _viewPosition, _renderOrigin);
            // Hero eye datums follow the authored seats and reflector apertures; one table
            // (SpitfireCockpitMotionModel.GetPilotEyeDatum) serves single player, multiplayer
            // and the cockpit rigs.
            (float eyeX, float eyeHeight, float aft) =
                SpitfireCockpitMotionModel.GetPilotEyeDatum(_definition.Id, heroCockpit);
            Vector3 eye = aircraft + cockpitBasis.Y * (eyeHeight + (_seatHeight - 0.72f))
                + cockpitBasis.Z * aft;
            eye += cockpitBasis.X * eyeX;

            bool cockpitLifeActive = GameSettings.CockpitCameraShakeEnabled
                && heroCockpit
                && AircraftVisual.UsesShowcaseCockpitLife(_definition.Id)
                && !_cockpitLifeOptOut
                && !IsAutomatedCameraLocked()
                && DisplayServer.GetName() != "headless";
            int totalEngines = Math.Max(1, _sim.EngineCount);
            int runningEngines = 0;
            double rpmSum = 0.0;
            for (int e = 0; e < totalEngines; e++)
            {
                double eRpm = _sim.EngineRpmAt(e);
                if (eRpm > SpitfireCockpitMotionModel.EngineOffRpmThreshold
                    && !_sim.EngineFailedAt(e) && !_sim.EngineFeatheredAt(e) && !_sim.EngineFlamedOutAt(e))
                {
                    rpmSum += eRpm;
                    runningEngines++;
                }
            }
            double avgRpm = runningEngines > 0 ? rpmSum / runningEngines : _sim.EngineRpm;
            double maxEngineRpm = _definition.Engines.Length > 0
                ? _definition.Engines[0].MaxRpm
                : _definition.MaxRpm;
            SpitfireCockpitMotionModel.PilotLifeOffsets life = FleetCockpitLifeModel.StepPilotLife(
                ref _cockpitLifeState,
                _definition.Id,
                delta,
                avgRpm,
                maxEngineRpm,
                _sim.Telemetry.LoadFactorG,
                _sim.Telemetry.BetaRad,
                cockpitLifeActive,
                runningEngines,
                totalEngines);
            Vector3 panelOffset = Vector3.Zero;
            if (cockpitLifeActive)
            {
                eye += cockpitBasis.X * life.EyeOffsetX
                    + cockpitBasis.Y * life.EyeOffsetY
                    + cockpitBasis.Z * life.EyeOffsetZ;
                panelOffset = new Vector3(life.PanelOffsetX, life.PanelOffsetY, life.PanelOffsetZ);
            }

            HeadTrackingPose headPose = default;
            if (GameSettings.HeadTrackingEnabled && !IsHeadTrackingBypassed())
            {
                _headTrackingReceiver.DrainInto(_headTrackingModel);
                headPose = _headTrackingModel.Evaluate(
                    OpenTrackUdpReceiver.GetTimestampSeconds(),
                    CockpitHeadBox.ForAircraftId(_definition.Id),
                    GameSettings.HeadTrackingTranslationEnabled,
                    GameSettings.HeadTrackingRollEnabled);
            }

            if (headPose.IsActive)
            {
                eye += cockpitBasis.X * (float)headPose.OffsetXM
                    + cockpitBasis.Y * (float)headPose.OffsetYM
                    + cockpitBasis.Z * (float)headPose.OffsetZM;
            }

            // When Cockpit Camera Shake is disabled, lock camera orientation strictly to the
            // airframe so cockpit canopy bars remain rock-steady with zero relative lag wobble.
            const bool stabilizeView = false;
            _cockpitViewStabilizer.Reset();
            Quat viewOrientation = _cockpitViewStabilizer.Step(
                _viewOrientation, delta, stabilizeView);
            Basis viewBasis = cockpitBasis;
            if (stabilizeView && _renderOrigin.Globe is { } viewGlobe)
            {
                viewBasis = viewGlobe.Orientation(_viewPosition, viewBasis);
            }

            float cockpitYawRad = headPose.IsActive ? (float)headPose.YawRad : (float)_cockpitLook.YawRadians;
            float cockpitPitchRad = headPose.IsActive ? (float)headPose.PitchRad : (float)_cockpitLook.PitchRadians;
            Basis look = viewBasis.Rotated(viewBasis.Y, cockpitYawRad);
            look = look.Rotated(look.X, cockpitPitchRad + life.EyePitchRad);
            float totalRollRad = (cockpitLifeActive ? life.EyeRollRad : 0.0f)
                + (headPose.IsActive ? (float)headPose.RollRad : 0.0f);
            if (totalRollRad != 0.0f)
            {
                look = look.Rotated(look.Z, totalRollRad);
            }

            // Armoured windscreen periscope lift: view the world from the optically displaced eye
            // and carry the cockpit interior along, so only what lies beyond the glass shifts.
            Basis toLocal = cockpitBasis.Transposed();
            Vector3 glassOffset = _armoredWindscreenView.Evaluate(
                _aircraft, _definition.Id, toLocal * (eye - aircraft), toLocal * -look.Z);
            eye += cockpitBasis * glassOffset;
            _aircraft.SetCockpitPanelOffset(panelOffset + glassOffset);

            CockpitCameraImpulseSample impulse = StepCockpitCameraImpulse(delta, inCockpit: true);
            if (impulse.Active)
            {
                eye += cockpitBasis.X * impulse.EyeOffsetRightM
                    + cockpitBasis.Y * impulse.EyeOffsetUpM
                    - cockpitBasis.Z * impulse.EyeOffsetFwdM;
                if (impulse.YawOffsetDeg != 0.0f)
                {
                    look = look.Rotated(look.Y, Mathf.DegToRad(impulse.YawOffsetDeg));
                }
                if (impulse.PitchOffsetDeg != 0.0f)
                {
                    look = look.Rotated(look.X, Mathf.DegToRad(impulse.PitchOffsetDeg));
                }
                if (impulse.RollOffsetDeg != 0.0f)
                {
                    look = look.Rotated(look.Z, Mathf.DegToRad(impulse.RollOffsetDeg));
                }
            }
            _camera.GlobalTransform = new Transform3D(look, eye);
            return;
        }

        StepCockpitCameraImpulse(delta, inCockpit: false);
        _aircraft.SetCockpitPanelOffset(Vector3.Zero);

        Vector3 position = SimBridge.ToGodot(_viewPosition, _renderOrigin);
        var basis = SimBridge.ToGodot(_viewOrientation);
        if (_renderOrigin.Globe is { } globe)
            basis = globe.Orientation(_viewPosition, basis);
        Vector3 up = basis.Y;

        float effectiveChaseYaw = _chaseYaw;
        float effectiveChasePitch = _chasePitch;
        if (_chaseSwayEnabled || _chaseOrbitRateDegPerSec != 0.0f)
        {
            CameraCinemaModel.EvaluateChaseSway(
                _tick * PhysicsDt + _viewTimeOffset,
                _chaseYaw,
                _chasePitch,
                _chaseSwayEnabled ? _chaseSwayYawAmpDeg : 0.0,
                _chaseSwayEnabled ? _chaseSwayPitchAmpDeg : 0.0,
                _chaseSwayPeriodSec,
                _chaseOrbitRateDegPerSec,
                out double swayYaw,
                out double swayPitch);
            effectiveChaseYaw = (float)swayYaw;
            effectiveChasePitch = (float)swayPitch;
        }

        float pitchRad = Mathf.DegToRad(effectiveChasePitch);
        // World-horizontal back direction, rotated by the chase yaw. Building the
        // offset from a horizontal axis plus a vertical component keeps the distance
        // from the aircraft exactly _chaseDistance. The camera is placed rigidly on
        // that sphere every step: a world-space lerp would trail the moving aircraft
        // by speed/6 metres and make the radius depend on the orbit angle.
        Vector3 flatBack = new(basis.Z.X, 0.0f, basis.Z.Z);
        if (flatBack.LengthSquared() < 1e-6f)
        {
            flatBack = Vector3.Back;
        }

        flatBack = flatBack.Normalized().Rotated(Vector3.Up, effectiveChaseYaw);
        Vector3 desired = position
            + flatBack * (_chaseDistance * Mathf.Cos(pitchRad))
            + Vector3.Up * (_chaseDistance * Mathf.Sin(pitchRad));
        // Terrain safety only. This is the one case that may lift the camera off the
        // wheel-set radius; do not clamp or smooth the orbit in any other way.
        if (_renderOrigin.Globe is { } globeTerrain)
        {
            Vec3 grid = globeTerrain.GridPosition(desired);
            double height = _heightmap.HeightAt(grid.X, grid.Y);
            desired.Y = Mathf.Max(desired.Y, globeTerrain.Position(new Vec3(grid.X, grid.Y, height)).Y + 3.0f);
        }
        else
        {
            double ground = _heightmap.HeightAt(
                _renderOrigin.AbsoluteEast(desired.X),
                _renderOrigin.AbsoluteNorth(desired.Z));
            desired.Y = Mathf.Max(desired.Y, (float)ground + 3.0f);
        }

        _camera.GlobalPosition = desired;
        Vector3 viewDir = position - desired;
        Vector3 upHint = up;
        if (viewDir.LengthSquared() > 1e-6f
            && Mathf.Abs(up.Normalized().Dot(viewDir.Normalized())) > 0.95f)
        {
            // Near-vertical view: aircraft-up as the LookAt hint is degenerate.
            upHint = Vector3.Forward;
        }

        // Aim at the CoG so the aircraft stays centred at every orbit angle.
        _camera.LookAt(position, upHint);
    }

    private CockpitCameraImpulseSample StepCockpitCameraImpulse(double delta, bool inCockpit)
    {
        if (_sim is null)
        {
            return CockpitCameraImpulseSample.Zero;
        }

        bool shakeAllowed = GameSettings.CockpitCameraShakeEnabled
            || _demoCockpitImpulseMode != CockpitCameraImpulseDemoMode.None;
        bool lockedOrSuppressed = _cockpitImpulseSuppressed || _lockCockpitLook || !shakeAllowed;
        if (inCockpit
            && !lockedOrSuppressed
            && _demoCockpitImpulseMode != CockpitCameraImpulseDemoMode.None
            && double.IsFinite(delta)
            && delta > 0.0)
        {
            _demoCockpitImpulseElapsed += Math.Min(delta, 0.1);
        }

        WeaponSystem weapons = _sim.Weapons;
        int slotCount = Math.Min(weapons.SlotCount, _cockpitImpulseLastSlotFired.Length);
        int cumulativeRounds = 0;
        double maxFiredCaliberMm = 0.0;
        if (!_cockpitImpulseWeaponInit)
        {
            for (int s = 0; s < slotCount; s++)
            {
                int count = weapons.SlotFiredCount(s);
                _cockpitImpulseLastSlotFired[s] = count;
                cumulativeRounds += count;
            }
            _cockpitImpulseWeaponInit = true;
        }
        else
        {
            for (int s = 0; s < slotCount; s++)
            {
                int count = weapons.SlotFiredCount(s);
                cumulativeRounds += count;
                if (count > _cockpitImpulseLastSlotFired[s])
                {
                    WeaponDefinition w = weapons.SlotDefinition(s);
                    double cal = CockpitCameraImpulseModel.InferCaliberMm(w.ProjectileMassKg, w.Damage);
                    if (cal > maxFiredCaliberMm)
                    {
                        maxFiredCaliberMm = cal;
                    }
                }
                _cockpitImpulseLastSlotFired[s] = count;
            }
        }

        bool onGround = _sim.Telemetry.OnGround;
        double vx = _sim.State.VelocityEnu.X;
        double vy = _sim.State.VelocityEnu.Y;
        double groundSpeedMs = DeterministicMath.Sqrt(vx * vx + vy * vy);
        double verticalSpeedMs = _sim.State.VelocityEnu.Z;
        double buffetIntensity = _sim.Telemetry.BuffetIntensity;
        GroundSurfaceKind groundSurface = onGround
            ? ResolveCockpitImpulseGroundSurface()
            : _cachedImpulseGroundSurface;

        if (!lockedOrSuppressed && inCockpit)
        {
            switch (_demoCockpitImpulseMode)
            {
                case CockpitCameraImpulseDemoMode.Cruise:
                    onGround = false;
                    buffetIntensity = 0.0;
                    cumulativeRounds = 0;
                    verticalSpeedMs = 0.0;
                    break;
                case CockpitCameraImpulseDemoMode.Buffet:
                    onGround = false;
                    buffetIntensity = Math.Max(buffetIntensity, 0.88);
                    break;
                case CockpitCameraImpulseDemoMode.Recoil:
                    onGround = false;
                    buffetIntensity = 0.0;
                    if (maxFiredCaliberMm <= 0.0)
                    {
                        maxFiredCaliberMm = CockpitCameraImpulseModel.ReferenceCannonCaliberMm;
                    }
                    break;
                case CockpitCameraImpulseDemoMode.Touchdown:
                    // Hold an airborne approach state until ~70 ms before screenshot capture
                    // (peak downward seat-suspension compression), then touch down crisply.
                    double captureTimeSec = _screenshotTicks > 0 ? _screenshotTicks / 240.0 : 2.5;
                    double triggerSec = Math.Max(0.4, captureTimeSec - 0.075);
                    if (!_demoCockpitImpulseTouchdownFired && _demoCockpitImpulseElapsed < triggerSec)
                    {
                        onGround = false;
                        verticalSpeedMs = -3.4;
                    }
                    else
                    {
                        _demoCockpitImpulseTouchdownFired = true;
                        onGround = true;
                        verticalSpeedMs = -3.4;
                        groundSpeedMs = Math.Max(groundSpeedMs, 34.0);
                    }
                    break;
            }
        }

        var input = new CockpitCameraImpulseInput(
            DeltaSeconds: delta,
            InCockpit: inCockpit,
            LockedView: lockedOrSuppressed,
            OnGround: onGround,
            GroundSpeedMs: groundSpeedMs,
            VerticalSpeedMs: verticalSpeedMs,
            BuffetIntensity: buffetIntensity,
            CumulativeRoundsFired: cumulativeRounds,
            WeaponCaliberMm: maxFiredCaliberMm > 0.0
                ? maxFiredCaliberMm
                : CockpitCameraImpulseModel.ReferenceCannonCaliberMm,
            GroundSurface: groundSurface);

        return _cockpitImpulseModel.Step(in input);
    }

    private GroundSurfaceKind ResolveCockpitImpulseGroundSurface()
    {
        if (_ground is not AirfieldSurface airfieldSurface)
        {
            return _cachedImpulseGroundSurface;
        }

        IReadOnlyList<AirfieldPlacementSpec> airfields = airfieldSurface.Airfields;
        double east = _sim.State.Position.X;
        double north = _sim.State.Position.Y;
        if (_globeFlight is { } globe)
        {
            (east, north) = globe.IntegrationLocalToGrid(east, north);
        }

        int matched = -1;
        for (int i = 0; i < airfields.Count; i++)
        {
            AirfieldPlacementSpec spec = airfields[i];
            double de = east - spec.CenterEast;
            double dn = north - spec.CenterNorth;
            if (Math.Abs(de) > spec.ClearBoundingHalfEast + 80.0
                || Math.Abs(dn) > spec.ClearBoundingHalfNorth + 80.0)
            {
                continue;
            }

            double along = de * spec.FwdE + dn * spec.FwdN;
            double across = de * spec.RightE + dn * spec.RightN;
            if (Math.Abs(along) <= spec.LengthMeters * 0.5 + 110.0
                && Math.Abs(across) <= spec.HalfWidthMeters + 140.0)
            {
                matched = i;
                break;
            }
        }

        if (matched == _cachedImpulseAirfieldIndex)
        {
            return _cachedImpulseGroundSurface;
        }

        _cachedImpulseAirfieldIndex = matched;
        AirfieldProfileLibrary lib = _impulseAirfieldProfileLibrary ?? AirfieldProfileLibrary.Fallback;
        if (matched >= 0)
        {
            AirfieldPlacementSpec spec = airfields[matched];
            AirfieldSurfaceProfile profile = spec.IsDefault
                ? lib.Resolve(null, _impulseAirfieldProfileOverride, _impulseAirfieldSurfaceOverride)
                : lib.Resolve(null, profileOverride: spec.ProfileId, surfaceOverride: null);
            _cachedImpulseGroundSurface = WheelGroundFxModel.ClassifySurface(
                profile.Id, profile.Surface, onAirfield: true);
        }
        else
        {
            _cachedImpulseGroundSurface = WheelGroundFxModel.ClassifySurface(
                _impulseAirfieldProfileOverride, AirfieldSurfaceType.Grass, onAirfield: false);
        }

        return _cachedImpulseGroundSurface;
    }

    private double SampleCinemaGroundHeight(double east, double north)
    {
        if (!double.IsFinite(east) || !double.IsFinite(north))
        {
            return 0.0;
        }

        double groundH = _ground is not null ? _ground.HeightAt(east, north) : 0.0;
        double mapH = _heightmap is not null ? _heightmap.HeightAt(east, north) : groundH;
        if (!double.IsFinite(groundH))
        {
            groundH = 0.0;
        }

        if (!double.IsFinite(mapH))
        {
            mapH = groundH;
        }

        return Math.Max(groundH, mapH);
    }

    private CinemaTargetInput ResolveTrackCinemaTarget(Vec3 playerPos)
    {
        // Priority 1: Active bomber formation (formation centroid near the closest alive bomber).
        double nearestBomberDistSq = double.PositiveInfinity;
        Vec3 nearestBomberPos = Vec3.Zero;
        bool hasBomber = false;
        for (int i = 0; i < _bombers.Count; i++)
        {
            Bomber b = _bombers[i];
            if (b.Down || b.Sim.Destroyed)
            {
                continue;
            }

            Vec3 bp = RenderTimePosition(b.Sim);
            double dSq = (bp - playerPos).LengthSquared;
            if (dSq < nearestBomberDistSq)
            {
                nearestBomberDistSq = dSq;
                nearestBomberPos = bp;
                hasBomber = true;
            }
        }

        if (hasBomber)
        {
            const double clusterRadiusSq = 1500.0 * 1500.0;
            Vec3 sum = Vec3.Zero;
            int count = 0;
            for (int i = 0; i < _bombers.Count; i++)
            {
                Bomber b = _bombers[i];
                if (b.Down || b.Sim.Destroyed)
                {
                    continue;
                }

                Vec3 bp = RenderTimePosition(b.Sim);
                if ((bp - nearestBomberPos).LengthSquared <= clusterRadiusSq)
                {
                    sum += bp;
                    count++;
                }
            }

            Vec3 centroid = count > 0 ? sum / count : nearestBomberPos;
            return new CinemaTargetInput(true, centroid, CinemaTargetKind.BomberFormation);
        }

        // Priority 2: Nearest active enemy bandit.
        double nearestEnemyDistSq = double.PositiveInfinity;
        Vec3 nearestEnemyPos = Vec3.Zero;
        bool hasEnemy = false;
        for (int i = 0; i < _enemies.Count; i++)
        {
            Enemy e = _enemies[i];
            if (e.Down || e.Sim.Destroyed)
            {
                continue;
            }

            Vec3 ep = RenderTimePosition(e.Sim);
            double dSq = (ep - playerPos).LengthSquared;
            if (dSq < nearestEnemyDistSq)
            {
                nearestEnemyDistSq = dSq;
                nearestEnemyPos = ep;
                hasEnemy = true;
            }
        }

        if (hasEnemy)
        {
            return new CinemaTargetInput(true, nearestEnemyPos, CinemaTargetKind.EnemyBandit);
        }

        // Priority 3: Nearest active strike target.
        double nearestStrikeDistSq = double.PositiveInfinity;
        Vec3 nearestStrikePos = Vec3.Zero;
        bool hasStrike = false;
        for (int i = 0; i < _missionTargets.Count; i++)
        {
            DamageTarget t = _missionTargets[i];
            if (!t.Alive)
            {
                continue;
            }

            Vec3 tp = CombatGridPosition(t.Position);
            double dSq = (tp - playerPos).LengthSquared;
            if (dSq < nearestStrikeDistSq)
            {
                nearestStrikeDistSq = dSq;
                nearestStrikePos = tp;
                hasStrike = true;
            }
        }

        if (hasStrike)
        {
            return new CinemaTargetInput(true, nearestStrikePos, CinemaTargetKind.StrikeTarget);
        }

        return CinemaTargetInput.None;
    }

    private void ApplyCinemaCameraPose(in CameraCinemaPose pose)
    {
        Vector3 camPos = SimBridge.ToGodot(pose.PositionEnu, _renderOrigin);
        Vector3 lookTarget = SimBridge.ToGodot(pose.LookTargetEnu, _renderOrigin);

        Vector3 localUp;
        Vector3 fallbackFwd;
        if (_renderOrigin.Globe is { } globe)
        {
            Basis tangent = globe.Orientation(pose.PositionEnu, Basis.Identity);
            localUp = tangent.Y;
            fallbackFwd = -tangent.Z;
        }
        else
        {
            localUp = Vector3.Up;
            fallbackFwd = Vector3.Forward;
        }

        Vec3 safeUp = CameraCinemaModel.ComputeSafeUpHint(
            new Vec3(lookTarget.X - camPos.X, lookTarget.Y - camPos.Y, lookTarget.Z - camPos.Z),
            new Vec3(localUp.X, localUp.Y, localUp.Z),
            new Vec3(fallbackFwd.X, fallbackFwd.Y, fallbackFwd.Z));
        Vector3 upHint = new((float)safeUp.X, (float)safeUp.Y, (float)safeUp.Z);

        _camera.Fov = (float)pose.FovDegrees;
        _camera.GlobalPosition = camPos;
        if ((lookTarget - camPos).LengthSquared() > 1e-6f)
        {
            _camera.LookAt(lookTarget, upHint);
        }
    }

    private void UpdateCinemaCameraBadge(bool cinemaCamera)
    {
        if (_cinemaCameraBadge is null)
        {
            return;
        }

        bool paused = GetTree().Paused || (_inGameMenu is { IsOpen: true });
        bool visible = _hudVisible && !paused && cinemaCamera;
        _cinemaCameraBadge.Visible = visible;
        if (!visible)
        {
            return;
        }

        string text = CameraCinemaModel.FormatCinemaBadgeText(
            _cameraMode == CameraMode.Flyby,
            _lastTrackTargetKind,
            _flybyManualPositioned);
        if (!string.Equals(text, _lastCinemaBadgeText, StringComparison.Ordinal))
        {
            _cinemaCameraBadge.Text = text;
            _lastCinemaBadgeText = text;
        }

        float scale = Mathf.Clamp(GameSettings.HudScale, 0.8f, 1.3f);
        _cinemaCameraBadge.Scale = new Vector2(scale, scale);
        Vector2 vp = GetViewport().GetVisibleRect().Size;
        _cinemaCameraBadge.Position = _hud.Visible
            ? new Vector2(18.0f, Mathf.Max(18.0f, vp.Y - 56.0f * scale))
            : new Vector2(20.0f, 18.0f);
    }

    private void InitializeMapEditor()
    {
        bool hasSessionEditorItems = false;
        if (_sessionPersistence is not null)
        {
            foreach (PlacedWorldItem item in _sessionPersistence.World.PlacedItems.Values)
            {
                if (item.Kind.StartsWith(MapEditorModel.ObjectKindPrefix, StringComparison.Ordinal)
                    || item.Kind.StartsWith(MapEditorModel.GroundKindPrefix, StringComparison.Ordinal))
                {
                    hasSessionEditorItems = true;
                    break;
                }
            }
        }

        bool hasExplicitDeltaFile = !string.IsNullOrWhiteSpace(_editorDeltasPath)
            && System.IO.File.Exists(ProjectSettings.GlobalizePath(_editorDeltasPath));

        if (!_mapEditorMode && !_mapEditorSmoke && !hasSessionEditorItems && !hasExplicitDeltaFile)
        {
            return;
        }

        MapEditorController editor = EnsureMapEditor();
        editor.LoadPersistedDeltas(preferExplicitDeltaFile: _editorDeltasPath is not null);

        if (_mapEditorSmoke)
        {
            return;
        }

        if (_mapEditorMode)
        {
            if (_mapEditorShowcase)
            {
                editor.SeedShowcaseScene(Airfield.East - 102.0, Airfield.SouthThreshold + 290.0);
            }

            SetMapEditorActive(true);
        }
    }

    private MapEditorController EnsureMapEditor()
    {
        if (_mapEditor is not null)
        {
            return _mapEditor;
        }

        string theatreId = TheatreCatalog.Resolve(_theatreRequest);
        _mapEditor = new MapEditorController(
            theatreId,
            _worldRoot,
            _airfields,
            _heightmap,
            _renderOrigin,
            _camera,
            _sessionPersistence,
            () => (uint)_tick,
            _editorDeltasPath);
        AddChild(_mapEditor);
        return _mapEditor;
    }

    private void ToggleMapEditorFromMenu()
    {
        bool nextActive = !(_mapEditor is { IsEditing: true });
        SetMapEditorActive(nextActive);
    }

    private void SetMapEditorActive(bool active)
    {
        if (active)
        {
            MapEditorController editor = EnsureMapEditor();
            double focusE = _spawnSet || _geodeticSpawn is not null
                ? _resolvedStartEast
                : (_sim is not null && !_mapEditorMode
                    ? _sim.State.Position.X
                    : Airfield.East - 80.0);
            double focusN = _spawnSet || _geodeticSpawn is not null
                ? _resolvedStartNorth
                : (_sim is not null && !_mapEditorMode
                    ? _sim.State.Position.Y
                    : Airfield.North - 60.0);

            _hud.Visible = false;
            _keyLegend.Visible = false;
            _crosshair.Visible = false;
            _cockpitPanel.Visible = false;
            _compassPanel.Visible = false;
            _enginePanel.Visible = false;
            _telemetryGraphPanel.Visible = false;
            _visualCaptionsPanel.Visible = false;
            if (_kneeboardPanel is not null)
            {
                _kneeboardPanel.Visible = false;
            }
            _message.Visible = false;
            if (_navigationMap is not null)
            {
                _navigationMap.Visible = false;
            }

            if (_mapEditorMode && _aircraft is not null)
            {
                _aircraft.Visible = false;
            }

            if (_mapEditorShowcase)
            {
                double showE = Airfield.East - 102.0;
                double showN = Airfield.SouthThreshold + 290.0;
                editor.SetEditing(
                    true, showE + 2.0, showN + 4.0,
                    yawDeg: -34.0f, pitchDeg: 28.0f, distanceM: 86.0f, preserveHover: true);
            }
            else
            {
                editor.SetEditing(true, focusE, focusN);
            }
        }
        else if (_mapEditor is not null)
        {
            _mapEditor.FlushOnExit();
            _mapEditor.SetEditing(false, 0.0, 0.0);
            if (_aircraft is not null)
            {
                _aircraft.Visible = true;
            }

            _hud.Visible = HudMessagePolicy.ShouldShowLegacyTelemetryText(_hudVisible, _debugHudTextVisible);
            _keyLegend.Visible = _hudVisible;
            UpdateEnginePanelVisibility();
            Input.MouseMode = Input.MouseModeEnum.Captured;
        }
    }

    private void StepMapEditor(double delta)
    {
        if (_mapEditor is null)
        {
            return;
        }

        double focusE = _mapEditor.FocusEast;
        double focusN = _mapEditor.FocusNorth;
        double focusElev = _mapEditor.VisualGroundHeightAt(focusE, focusN);

        if (_renderOrigin.Update(focusE, focusN))
        {
            if (_worldRoot is not null)
            {
                _worldRoot.Position = _renderOrigin.WorldNodePosition;
            }

            if (_renderOrigin.Globe is { } globe)
            {
                globe.Rebase(_renderOrigin.East, _renderOrigin.North);
                _clouds?.UpdateGlobe(
                    globe, _renderOrigin.East, _renderOrigin.North,
                    _viewRange.OuterMeters);
            }

            _terrain.SetRenderOrigin(_renderOrigin);
        }

        _terrain.SetFocus(new Vector3((float)focusE, 0.0f, (float)-focusN));
        _osm.SetFocus(focusE, focusN);
        _forests.SetFocus(focusE, focusN, focusElev + 60.0);
        _structures.SetFocus(focusE, focusN);
        _airfields.SetFocus(focusE, focusN);
        _viewRange.Tick(delta);
        _weatherVisual?.Update(
            _weatherPreset, _sim, _ground, _heightmap.Meta.Origin, _globeFlight,
            _weatherSessionSeed, _tick * PhysicsDt, delta, _camera,
            false, 0.0);
        _sessionPersistence?.Tick(delta, (uint)_tick, _tick * PhysicsDt);

        if (_screenshotPath is not null && !_screenshotStarted)
        {
            _editorScreenshotElapsed += delta;
            if (_editorScreenshotElapsed >= _editorScreenshotDelay)
            {
                _screenshotStarted = true;
                CaptureScreenshot(_screenshotPath);
            }
        }
    }

    private void UpdateFlakAndSearchlightFx(double delta)
    {
        if (_flakFx is null)
        {
            return;
        }

        if (_takeoffTest || _missionTest || _strikeTest || _formationTest || _gunnerTest
            || _destructionTest || _warmupTest || _benchmarkMode || _perfBox
            || _replaying || _structuresTest || _forestsTest || _traversalTest
            || _damageTest || _mapEditorMode)
        {
            _flakFx.HideAll();
            return;
        }

        bool flakEnabled = _flakFlag
            || _missionKind == MissionKind.Bomber
            || _missionKind == MissionKind.Strike;
        bool searchlightsEnabled = _searchlightsFlag
            || _missionKind == MissionKind.Bomber
            || _missionKind == MissionKind.Strike
            || _airfields.ActiveCount > 0
            || _structures.IsEnabled;

        double playerE = _sim.State.Position.X;
        double playerN = _sim.State.Position.Y;
        double playerAlt = _sim.State.Position.Z;

        bool hasTarget = false;
        double tgtE = playerE;
        double tgtN = playerN;
        double tgtAlt = playerAlt;
        double focusE = playerE;
        double focusN = playerN;

        int aliveBombers = 0;
        double sumBE = 0.0;
        double sumBN = 0.0;
        double sumBAlt = 0.0;
        for (int i = 0; i < _bombers.Count; i++)
        {
            Bomber b = _bombers[i];
            if (b.Down || b.Sim.Destroyed)
            {
                continue;
            }

            aliveBombers++;
            sumBE += b.Sim.State.Position.X;
            sumBN += b.Sim.State.Position.Y;
            sumBAlt += b.Sim.State.Position.Z;
        }

        if (aliveBombers > 0)
        {
            hasTarget = true;
            tgtE = sumBE / aliveBombers;
            tgtN = sumBN / aliveBombers;
            tgtAlt = sumBAlt / aliveBombers;
            focusE = 0.5 * (playerE + tgtE);
            focusN = 0.5 * (playerN + tgtN);
        }
        else if (_missionKind == MissionKind.Strike && _missionTargets.Count > 0)
        {
            double se = 0.0;
            double sn = 0.0;
            double sa = 0.0;
            for (int i = 0; i < _missionTargets.Count; i++)
            {
                Vec3 p = CombatGridPosition(_missionTargets[i].Position);
                se += p.X;
                sn += p.Y;
                sa += p.Z;
            }

            double inv = 1.0 / _missionTargets.Count;
            hasTarget = true;
            tgtE = se * inv;
            tgtN = sn * inv;
            tgtAlt = Math.Max(sa * inv + 220.0, playerAlt);
            focusE = 0.5 * (playerE + tgtE);
            focusN = 0.5 * (playerN + tgtN);
        }
        else if (!_sim.Telemetry.OnGround)
        {
            hasTarget = true;
            tgtE = playerE;
            tgtN = playerN;
            tgtAlt = playerAlt;
        }

        if (flakEnabled)
        {
            _flakFx.ClearFlakAnchors();
            if (aliveBombers > 0)
            {
                int stride = Math.Max(1, _bombers.Count / 6);
                int added = 0;
                for (int i = 0; i < _bombers.Count && added < 6; i += stride)
                {
                    Bomber b = _bombers[i];
                    if (b.Down || b.Sim.Destroyed)
                    {
                        continue;
                    }

                    Vec3 bp = b.Sim.State.Position;
                    Vec3 bv = b.Sim.State.VelocityEnu;
                    _flakFx.AddFlakAnchor(
                        bp.X, bp.Y, bp.Z,
                        bv.X, bv.Y, bv.Z,
                        radiusScale: 1.0f,
                        seed: unchecked((uint)(i + 1) * 0x9E3779B9u));
                    added++;
                }
            }
            else if (_missionKind == MissionKind.Strike && _missionTargets.Count > 0)
            {
                _flakFx.AddFlakAnchor(
                    tgtE, tgtN, tgtAlt,
                    0.0, 0.0, 0.0,
                    radiusScale: 1.2f,
                    seed: 0x57A1CE01u);
            }
            else if (_flakFlag)
            {
                Vec3 vel = _sim.State.VelocityEnu;
                double hSpeed = Math.Sqrt(vel.X * vel.X + vel.Y * vel.Y);
                double fwdE = hSpeed > 5.0 ? vel.X / hSpeed : 0.0;
                double fwdN = hSpeed > 5.0 ? vel.Y / hSpeed : 1.0;
                _flakFx.AddFlakAnchor(
                    playerE + fwdE * 520.0,
                    playerN + fwdN * 520.0,
                    Math.Max(playerAlt, _heightmap.HeightAt(playerE, playerN) + 250.0),
                    vel.X, vel.Y, vel.Z,
                    radiusScale: 1.0f,
                    seed: 0xF1AC0001u);
            }
        }

        _flakFx.StepFx(
            _tick * PhysicsDt,
            delta,
            focusE,
            focusN,
            flakEnabled,
            searchlightsEnabled,
            hasTarget,
            tgtE,
            tgtN,
            tgtAlt);
    }
}
