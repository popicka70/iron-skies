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
using IronSkies.Game.Map;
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
        public LearnedPilot? LearnedPilot { get; init; }
        public bool Down;
        public bool WeatherInitialized;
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
    private GroundClutterRing? _groundClutter;
    private AlpineOutcropStreamer? _alpineOutcrops;
    private StructureStreamer _structures = null!;
    private StructureDamageFx? _structureDamageFx;
    private DetonationFxSystem? _detonationFx;
    private DamReservoirAndFloodRenderer? _damHydrologyRenderer;
    private FlakAndSearchlightFx? _flakFx;
    private bool _flakFlag;
    private bool _searchlightsFlag;
    private AirfieldStreamer _airfields = null!;
    private Cloudscape? _clouds;
    private VolumetricCloudsCompositorEffect? _volumetricClouds;
    private OpticalFinishCompositorEffect? _opticalFinish;
    private PrecipitationController? _precipitation;
    private PrecipitationAudio? _precipAudio;
    private WeatherVisualController? _weatherVisual;
    private Node3D _worldRoot = null!;
    private readonly RenderOrigin _renderOrigin = new();
    private MountainPatchManager? _patchManager;
    private AircraftVisual _aircraft = null!;
    private DamageSmoke _playerSmoke = null!;
    private EngineAudio _audio = null!;
    private DetonationAudio? _detonationAudio;
    private CombatVisual _combat = null!;
    private StoreVisual _storeVisual = null!;
    private CockpitPanel _cockpitPanel = null!;
    private HudCompassPanel _compassPanel = null!;
    private HudEnginePanel _enginePanel = null!;
    private HudTelemetryGraphPanel _telemetryGraphPanel = null!;
    private HudVisualCaptionsPanel _visualCaptionsPanel = null!;
    private NavigationChartPanel? _kneeboardPanel;
    private bool _kneeboardOpen;
    private bool _prevKneeboardKey;
    private bool _prevKneeboardZoomInKey;
    private bool _prevKneeboardZoomOutKey;
    private int _kneeboardInitialZoom = -1;
    private NavMapDisplayMode _navMapInitialMode = NavMapDisplayMode.Hidden;
    private bool _navMapInitialLegend;
    private bool _navMapInitialRadioTab;
    private double _navMapInitialZoomKm = -1.0;
    private string? _navMapOnlineDemoOp;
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
        public bool WeatherInitialized;
        public RenderPoseTrack Pose;
    }

    private sealed class Wingman
    {
        public required AircraftSimulator Sim { get; init; }
        public required DamageTarget Target { get; init; }
        public required AircraftVisual Visual { get; init; }
        public required DamageSmoke Smoke { get; init; }
        public GlobeFlight? Globe { get; init; }
        public PursuitPilot Pilot { get; } = new();
        public int SlotIndex;
        public int Side;
        public bool Down;
        public bool WeatherInitialized;
        public TargetMemory LastSeen;
        public RenderPoseTrack Pose;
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
    private bool _explicitAlliesRequested;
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
    private double _throttle;
    private GroundThrottleLatch _groundThrottleLatch;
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
    private WeaponFireMask _fireMask = WeaponFireMask.All;
    private bool _fireRockets;
    private bool _release;
    private bool _jettison;
    private bool _prevFlapKey;
    private bool _prevGearKey;
    private bool _prevFeatherKey;
    private bool _prevSuperchargerKey;
    private bool _prevEngineStartStopKey;
    private bool _prevCanopyToggleKey;
    private bool _manualCanopyOpen;
    private double _flapOverspeedWarnCooldown;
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
    private AircraftVisibilityFx? _aircraftVisibility;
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

    private bool _damageTest;
    private string? _damageShowcaseDir;
    // Human-like pilot senses (spec 0036 step 2): default on for bandits; --no-ai-senses opts out.
    private bool _aiSenses = true;
    private bool _learnedAi;
    private bool _playerLearnedAi;
    private bool _aiTactical;
    private string _aiPersonalityArg = "balanced";
    private string _playerAiPersonalityArg = "balanced";
    private AiSkillTier _aiSkillTier = AiSkillTier.Average;
    private string? _learnedAiPolicyPath;
    private PolicyNetwork? _learnedAiPolicy;
    private LearnedPilot? _playerLearnedPilot;
    private readonly Dictionary<AiPilotPersonality, PolicyNetwork> _learnedAiPolicies = new();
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
    private double _autopilotBankDeg;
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
    private bool _bridgeDamTest;
    private bool _bridgeDamTestDone;
    private bool _visibilityTest;
    private bool _visibilityTestDone;
    private bool _bridgeDamVisualProof;
    private string? _bridgeDamProofScene;
    private bool _bridgeDamProofStarted;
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
        BombBay,
        Bombardier,
        Gunner,
        Observer,
    }

    private CameraMode _cameraMode = CameraMode.Cockpit;
    private CameraMode _lastCameraMode = CameraMode.Cockpit;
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
    private CinemaTargetKind _trackHeldKind;
    private Bomber? _trackHeldBomber;
    private Enemy? _trackHeldEnemy;
    private DamageTarget? _trackHeldStrike;
    private CinemaTargetKind _trackCandKind;
    private Bomber? _trackCandBomber;
    private Enemy? _trackCandEnemy;
    private DamageTarget? _trackCandStrike;
    private double _trackCandHoldSec;
    private Vec3 _cinemaSmoothedUp;
    private bool _hasCinemaSmoothedUp;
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
    /// <summary>The sky passes this many times faster, for time lapses; the flight keeps the true weather time.</summary>
    private double _weatherShowRate = 1.0;
    private (double RightM, double FwdM, double UpOffsetM, float FovDeg)? _camFixedOffset;
    private (double RightM, double FwdM, double UpM, double DelaySec, double DurSec)? _camFixedPostPan;
    private bool _camFixedTrackBombs;
    private bool _camFixedAnchorInitialized;
    private Vec3 _camFixedAnchorPos;
    private Vec3 _camFixedSpawnRight = Vec3.UnitX;
    private Vec3 _camFixedSpawnFwd = Vec3.UnitY;
    private Vec3 _camFixedSpawnUp = Vec3.UnitZ;
    private FixedVantageState _camFixedState;
    private Vec3 _camFixedImpactSum;
    private int _camFixedImpactCount;
    private int _camFixedFirstImpactTick = -1;
    private int[] _scriptedReleaseTicks = Array.Empty<int>();
    private double _spawnAltitudeAgl = -1.0;
    private ReleaseMode? _releaseModeOverride;
    private double? _releaseIntervalOverride;
    private bool _bombBayStartOpen;
    private double _bombBayOpenAtSec = -1.0;
    private double _bombBayCutAtSec = -1.0;
    private CockpitLookKeyframe[] _cockpitLookKeyframes = Array.Empty<CockpitLookKeyframe>();
    private (double YawAmpDeg, double PitchAmpDeg, double PeriodSec)? _cockpitLookSway;
    private (double RightM, double FwdM, double UpFromGroundM, double BlendInSec, double ReturnAtSec)? _cockpitFixateOffset;
    private (double LatDeg, double LonDeg, double UpFromGroundM, double BlendInSec, double ReturnAtSec)? _cockpitFixateLatLon;
    private bool _cockpitFixateTargetInitialized;
    private Vec3 _cockpitFixateTargetEnu;
    private double _cockpitBaseYawRad;
    private double _cockpitBasePitchRad = CockpitLookModel.DefaultCockpitPitchRadians;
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
    private (int StartTick, int EndTick)? _scriptedFireBurstTicks;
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
    private RiverData? _riverData;
    private string _terrainDirectory = string.Empty;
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
    private double _allBanditsDownElapsedSeconds = -1.0;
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
    private ReplayStart _recordStart;
    private double _recordInitialHealth;
    private bool _replaying;
    private int _replayIndex;

    private bool _isHeadlessDisplay;

    private bool IsAutomatedOrHeadlessRun() =>
        _isHeadlessDisplay
        || _takeoffTest || _missionTest || _strikeTest || _formationTest || _bombingTest
        || _crewAutopilotTest || _crewStationTest
        || _gunnerTest || _destructionTest || _bridgeDamTest || _bridgeDamVisualProof || _visibilityTest || _damageTest || _damageShowcaseDir is not null || _warmupTest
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
        for (int i = args.Length - 2; i >= 0; i--)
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
        _pacing?.FlushIfRecording();
        (_obstacles as IDisposable)?.Dispose();
        AircraftVisual.CancelAsyncPreloads();
        _airVisualBuild?.Free(); // half built, so not in the tree yet
        _headTrackingReceiver.Dispose();
        _terrain?.SetVolumetricCloudBuffer(null, false);
        _damHydrologyRenderer?.SetVolumetricCloudBuffer(null, false);
        _aircraftVisibility?.SetVolumetricCloudBuffer(null, false);
        _alpineOutcrops?.DisposeResources();
        DisposeExplosionsAndDestructionOnExit();
        _opticalFinish?.DisposeGpuResources();
        _opticalFinish = null;
        _volumetricClouds?.DisposeGpuResources();
        SlicedTexture.FlushRetired();
        if (!_mapEditorShowcase)
        {
            _mapEditor?.FlushOnExit();
        }
        _sessionPersistence?.FlushAndClose(_tick * PhysicsDt, (uint)_tick, _backupSessionDest);
        WriteRecording();
    }
    public override void _Ready()
    {
        var startup = default(StartupContext);
        if (!InitializeDisplayAndEarlyChecks())
        {
            return;
        }
        if (DisplayServer.GetName() != "headless")
        {
            JitWarmup.Start();
        }
        if (HasUserFlag("--crew-autopilot-test"))
        {
            _crewAutopilotTest = true;
            _quitAfterInit = true;
            bool pass = false;
            try
            {
                pass = RunCrewAutopilotTestSuite();
            }
            finally
            {
                GetTree().Quit(pass ? 0 : 1);
            }
            return;
        }
        if (HasUserFlag("--crew-station-test"))
        {
            _crewStationTest = true;
            _quitAfterInit = true;
            bool pass = false;
            try
            {
                pass = RunCrewStationTestSuite();
            }
            finally
            {
                GetTree().Quit(pass ? 0 : 1);
            }
            return;
        }
        if (!ParseCoreCliOptions(ref startup))
        {
            return;
        }
        if (!ResolveMissionAndScenarioOptions())
        {
            return;
        }
        ParseCameraDemoAndCaptureOptions();
        if (!ResolveStructuresTestAndWeather())
        {
            return;
        }
        if (!ResolveSpawnTheatreAndGlobe(ref startup))
        {
            return;
        }
        if (!BuildWorldAndDestruction(in startup))
        {
            return;
        }
        if (!BuildAircraftVisualsAndUi())
        {
            return;
        }
        FinalizeStartupAndDiagnostics(in startup);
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
        SchedulePostLoadCollection();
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

    public override void _Notification(int what)
    {
        if (what == NotificationWMCloseRequest)
        {
            _pacing?.FlushIfRecording();
        }

        // Never leave the desktop cursor captured if the window loses focus
        // mid-orbit (e.g. alt-tab while holding the right mouse button).
        if (what == NotificationApplicationFocusOut || what == NotificationWMWindowFocusOut)
        {
            Input.MouseMode = Input.MouseModeEnum.Visible;
        }
    }
}
