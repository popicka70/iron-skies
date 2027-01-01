using System;
using System.Collections.Generic;
using System.Globalization;
using System.Text;
using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Input;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.World;
using IronSkies.Game.Net;
using IronSkies.Game.World;

namespace IronSkies.Game;

/// <summary>
/// Multiplayer vertical slice: authoritative server or predicted client over ENet.
/// Run the server headless with <c>--server</c>; connect with <c>--connect &lt;ip&gt;</c>.
/// </summary>
public sealed partial class MultiplayerMain : Node3D
{
    private const double PhysicsDt = 1.0 / 240.0;

    private sealed class RemotePlayer
    {
        // Null until ProcessWarmQueue has warmed the type and built the visual, so the
        // first-appearance hitch is not on the frame the peer is first shown.
        public AircraftVisual? Visual { get; set; }
        public DamageSmoke? Smoke { get; set; }
        public AircraftVisual? PendingVisual;
        public int PendingBuildStage;
        public AirframeDamageState? AirframeDamage;
        public ushort LastDamageRevision;
        public byte AircraftType;
        public double MaxHealth = 1000.0;
        public NetPlayerState Current = new();
        public RemotePoseInterpolator Interpolator;
        public RemoteMotionEstimator Motion;
        public bool HasState;
        public double LastSeen;

        /// <summary>The wreck was released; the next living snapshot is the respawned aircraft.</summary>
        public bool AwaitingRespawnPose;
    }

    private ITerrainSource _map = null!;
    private IGroundSurface _ground = null!;
    private IObstacleField _obstacles = NoObstacles.Instance;
    private StructureObstacleField? _structureObstacles;
    private WorldDestructionState? _clientDestructionState;
    private DestructionClientSync? _clientDestructionSync;
    private bool _destructionNetTest;
    private bool _destructionNetBomb;
    private bool _destructionCompatReceived;
    private bool _destructionCompatMatched;
    private bool _destructionCompatWarning;
    private double _destructionEvictTimer;
    private double _destructionRateTimer;
    private long _destructionBytesThisSecond;
    private long _destructionPeakBytesPerSecond;
    private double _destructionSessionSeconds;
    private AircraftDefinition[] _definitions = null!;
    private AircraftDefinition _definition = null!;
    private byte _localType;
    private string _loadoutName = "";
    private LoadoutDefinition? _loadout;
    private readonly StoreHudState _storeHud = new();
    private bool _prevRelease;
    private bool _prevJettison;

    private TerrainWorld _terrain = null!;
    private GroundClutterRing? _groundClutter;
    private AlpineOutcropStreamer? _alpineOutcrops;
    private StructureStreamer? _structures;
    private StructureDamageFx? _structureDamageFx;
    private DetonationFxSystem? _detonationFx;
    private DamReservoirAndFloodRenderer? _damHydrologyRenderer;
    private OsmDetail _osm = null!;
    private Cloudscape? _clouds;
    private VolumetricCloudsCompositorEffect? _volumetricClouds;
    private OpticalFinishCompositorEffect? _opticalFinish;
    private PrecipitationController? _precipitation;
    private PrecipitationAudio? _precipAudio;
    private WeatherVisualController? _weatherVisual;
    private float _sunElevationDeg = SkyAtmosphereModel.DefaultMiddayElevationDeg;
    private double? _timeOfDayUtcHours;
    private int _monthDay = CelestialEphemeris.DefaultSolsticeDayOfYear;
    private DirectionalLight3D? _moon;
    private Node3D _worldRoot = null!;
    private readonly RenderOrigin _renderOrigin = new();
    private MountainPatchManager? _patchManager;
    private WaterMask? _waterMask;
    private string _activeTheatreId = TheatreCatalog.EuropeId;
    private string _terrainDirectory = "res://assets/terrain/normandy-1944";
    private string _terrainOsmPath = "res://assets/terrain/normandy-1944/osm.json";
    private RiverData _riverData = new();
    private AircraftVisual _playerVisual = null!;
    private DamageSmoke _playerSmoke = null!;
    private FleetContrailFx? _fleetContrails;
    private AircraftVisibilityFx? _aircraftVisibility;
    private bool _noContrails;
    private EngineAudio _audio = null!;
    private DetonationAudio? _detonationAudio;
    private CombatVisual _combat = null!;
    private GunnerVisual? _gunnerVisual;
    private StoreVisual _storeVisual = null!;
    private Camera3D _camera = null!;
    private Godot.Environment _environment = null!;
    private DirectionalLight3D? _sun;
    private ViewRangeController _viewRange = null!;
    private Label _hud = null!;
    private Label _keyLegend = null!;
    private HudCompassPanel? _compassPanel;
    private HudEnginePanel? _enginePanel;
    private HudTelemetryGraphPanel? _telemetryGraphPanel;
    private HudVisualCaptionsPanel? _visualCaptionsPanel;
    private HudRadioFeedPanel? _radioFeedPanel;
    private InGameMenu _inGameMenu = null!;
    private double _prevLocalHealth = double.NaN;
    private double _captionDeltaAccum;
    private Controls _lastControls = Controls.Neutral;
    private Controls _lastAppliedControls = Controls.Neutral;
    private Controls _heldControls = Controls.Neutral;
    private long _menuOpenedTick;
    private bool _menuTest;
    private bool _menuConfirmTest;
    private double _menuTestElapsed;
    private bool _menuTestOpened;
    private bool _menuTestClosed;

    // See Main.MaxViewDistance: keep the float depth range valid in cockpit view.
    private const float MaxViewDistance = 120_000.0f;
    private Label _crosshair = null!;
    private Label _message = null!;
    private readonly StringBuilder _hudText = new(512);

    private NetworkServer? _server;
    private NetworkClient? _client;
    private AircraftSimulator? _localSim;
    private byte _localId;
    private bool _hasWelcome;

    // Weather (spec 0012 step 7): the server owns the preset + session seed and sends
    // them after the welcome; the client applies the same preset and the same
    // per-aircraft gust seed so prediction does not drift. Null until the message lands.
    private WeatherPreset? _weatherPreset;
    private ulong _weatherSessionSeed;
    private AircraftWeather? _aircraftWeather;
    private IceWarning _iceWarning;
    private double _weatherTimeOffsetSec;
    private bool _weatherReceived;
    private bool _weatherMapReceived;
    private byte[]? _pendingSnapshotPacket;
    private readonly Dictionary<uint, NetSnapshot> _snapshotHistory = new();
    private uint _lastSnapshotTick;
    private bool _hasLastSnapshotTick;
    private readonly Dictionary<byte, RemotePlayer> _remotes = new();
    private readonly Dictionary<byte, DamageTarget> _remoteTargets = new();
    private double _localServerHealth = 1.0;
    private double _accumulator;
    private double _hudTimer;
    private long _snapshotCount;
    private long _fullSnapshotCount;
    private long _deltaSnapshotCount;
    private long _droppedSnapshotCount;

    private double _throttle = 0.6;
    private GroundThrottleLatch _groundThrottleLatch;
    private double _elevator;
    private double _aileron;
    private double _rudder;
    private double _brake;
    private double _brakeLeft;
    private double _brakeRight;
    private double _flapTarget;
    private double _gearTarget = 1.0;
    private double _trimElevator;
    private double _trimAileron;
    private double _trimRudder;
    private double _radiator = 0.5;
    private double _mixture = 0.85;
    private bool _fire;
    private WeaponFireMask _fireMask = WeaponFireMask.All;
    private bool _fireRockets;
    private bool _release;
    private bool _jettison;
    private bool _prevFlap;
    private bool _prevGear;
    private bool _mpEngineIgnitionEnabled = true;
    private bool _prevEngineStartStop;
    private bool _prevCanopyToggle;
    private bool _manualCanopyOpen;
    private double _flapOverspeedWarnCooldown;
    private bool _prevCamera;
    private bool _prevCamF1Key;
    private bool _prevCamF2Key;
    private bool _prevCamF5Key;

    private enum CameraMode
    {
        Chase,
        Cockpit,
        Top,
        Bombardier,
        Gunner,
        Observer,
    }

    private CameraMode _cameraMode = CameraMode.Cockpit;
    private CameraMode _lastCameraMode = CameraMode.Cockpit;
    private readonly CockpitViewStabilizer _cockpitViewStabilizer = new();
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
    private float _chaseDistance = 30.0f;
    private bool _snapCamera = true;
    private bool _prevHudKey;
    private bool _hudVisible = true;
    private bool _debugHudTextVisible;
    private bool _prevDebugHudTextKey;
    private bool _prevFeatherKey;
    private bool _prevEnginePanelKey;
    private bool _enginePanelVisible = true;
    private bool _prevTelemetryGraphsKey;
    private bool _telemetryGraphsVisible;
    private TimeSpan _graphPrevGcPause;
    private double _graphMaxFrameMs;
    private double _graphLastFrameMs;

    private int _port = 7777;
    private string _serverAddress = "127.0.0.1";
    private bool _serverMode;
    private bool _headlessClient;
    private double _netTestRemaining = -1.0;
    private string? _screenshotPath;
    private int _screenshotTicks = 480;
    private bool _screenshotStarted;
    private long _tick;
    private long _lastFocusUpdateTick = -1;
    private bool _globe;
    private bool _globeNetTest;
    private bool _globeCombatTest;
    private bool _scriptedNetInput;
    private bool _telemetry;
    private double _globeTelemetryTimer;
    private GlobeFlight? _localGlobe;
    private GlobeNetworkGround? _clientGlobeGround;
    private GeodeticTerrain? _geographic, _geographicCollision;
    private double _initialOriginNorth;
    private long _combatSnapshots, _storeSnapshots;
    private long _interpolatedFrames;
    private bool _serverDamage;
    private double[] _netEngineDamage = [];

    private Transform3D LocalTransform() => _localGlobe is { } flight
        ? _renderOrigin.Globe!.EcefTransform(flight.OrientationEcef, flight.PositionEcef)
        : SimBridge.ToGodot(_localSim!.State.Orientation, _localSim.State.Position, _renderOrigin);

    public override void _Ready()
    {
        GameSettings.Load();
        GameSettings.ApplyCommandLineOverrides(OS.GetCmdlineUserArgs());
        LocalizationService.ApplyFromSettings();
        GameSettings.ApplyAudio();
        if (!HasFlag("--server") && !HasFlag("--headless-client"))
        {
            GameSettings.ApplyDisplay();
        }

        _port = int.TryParse(ReadOption("--port"), out int port) ? port : LaunchConfig.Port;
        _serverAddress = ReadOption("--connect") ?? LaunchConfig.Address;
        _serverMode = HasFlag("--server");
        _headlessClient = HasFlag("--headless-client");
        if (!_headlessClient && !_serverMode)
        {
            JitWarmup.Start(); // not on the server: 80 MB of memory, and its tick has 28 ms to spare
        }
        _globe = LaunchConfig.ServerGlobe ?? HasFlag("--globe");
        _globeNetTest = _globe && HasFlag("--globe-net-test");
        _globeCombatTest = _globeNetTest && HasFlag("--globe-net-combat");
        _destructionNetTest = HasFlag("--destruction-net-test");
        _destructionNetBomb = HasFlag("--destruction-net-bomb");
        _scriptedNetInput = _globeNetTest || _destructionNetTest || HasFlag("--net-test-controls");
        _telemetry = _globe && HasFlag("--telemetry");
        ConfigureRenderPose();
        string serverName = ReadOption("--name") ?? "Iron Skies Server";
        if (string.IsNullOrWhiteSpace(serverName))
        {
            serverName = "Iron Skies Server";
        }

        int discoveryPort = int.TryParse(ReadOption("--discovery-port"), out int dp)
            ? dp
            : DiscoveryProtocol.DefaultPort;
        string? password = ReadOption("--password") ?? LaunchConfig.Password;
        if (double.TryParse(ReadOption("--net-test"), out double seconds))
        {
            _netTestRemaining = seconds;
        }

        _screenshotPath = ReadOption("--screenshot");
        _menuTest = HasFlag("--menu-test");
        _menuConfirmTest = HasFlag("--menu-confirm");
        if (HasFlag("--no-hud"))
        {
            _hudVisible = false;
        }
        if (HasFlag("--debug-hud-text"))
        {
            _debugHudTextVisible = true;
        }
        if (float.TryParse(ReadOption("--cockpit-fov"), System.Globalization.NumberStyles.Float,
                System.Globalization.CultureInfo.InvariantCulture, out float mpCockpitFov)
            && float.IsFinite(mpCockpitFov))
        {
            _cockpitFovModel.SetImmediate(Mathf.Clamp(mpCockpitFov, 30.0f, 90.0f));
        }
        _telemetryGraphsVisible = HasFlag("--telemetry-graphs");
        _lockCockpitLook = HasFlag("--lock-cockpit-look");
        if (int.TryParse(ReadOption("--screenshot-delay"), out int screenshotDelay))
        {
            _screenshotTicks = screenshotDelay * 240;
        }

        MissionDate? missionDate = null;
        if (ReadOption("--mission-date") is { } rawMissionDate)
        {
            if (MissionDate.TryParse(rawMissionDate, out MissionDate parsedDate))
            {
                missionDate = parsedDate;
            }
            else
            {
                GD.PushError("--mission-date requires YYYY-MM-DD (or YYYY / YYYY-MM)");
            }
        }
        else if (LaunchConfig.MissionDate is { } launchDate)
        {
            missionDate = launchDate;
        }

        if (_serverMode && !TryPrepareServerOnlineOps(ref missionDate))
        {
            GetTree().Quit(2);
            return;
        }

        string? explicitTheatre = ReadOption("--theatre");
        string theatreId = TheatreCatalog.Resolve(
            explicitTheatre
            ?? (_serverMode && _pendingOnlineOpsConfig is { Operations.Count: > 0 }
                ? _pendingOnlineOpsConfig.InitialOperation.Theatre
                : (_globe ? (LaunchConfig.ServerTheatre ?? TheatreCatalog.EuropeId) : LaunchConfig.CurrentTheatre)));
        _activeTheatreId = theatreId;
        GeodeticTerrain.Catalog? catalog = null;
        LoadingScreen.Step(LocalizationService.Tr("loading.step.terrain"));
        if (_globe)
        {
            catalog = GeodeticTerrain.Catalog.Load(theatreId);
            if (!TheatreCatalog.SupportsGlobe(theatreId) || catalog is null)
            {
                GD.PushError($"Multiplayer --globe requires an installed round-Earth theatre and its geodetic terrain catalog (got '{theatreId}').");
                if (_serverMode || _headlessClient)
                {
                    GetTree().Quit(2);
                }
                else
                {
                    LaunchConfig.OpenOnlineSetup = true;
                    LoadingScreen.Go("res://scenes/Launcher.tscn", LocalizationService.Tr("single.disabled.globe_not_installed"));
                }
                return;
            }
            _map = _geographic = TheatreCatalog.LoadGlobeTerrain(catalog, theatreId, out _geographicCollision,
                out _terrainDirectory, out _terrainOsmPath);
            _renderOrigin.Globe = new GlobeRender(_map.Meta.Origin, showHorizon: false);
        }
        else
        {
            _map = _serverMode
                ? TheatreCatalog.LoadTerrainFull(theatreId, out _terrainDirectory, out _terrainOsmPath)
                : TheatreCatalog.LoadTerrain(theatreId, out _terrainDirectory, out _terrainOsmPath);
        }
        _patchManager = _map as MountainPatchManager;
        _riverData = TheatreCatalog.IsGlobeNativeTheatre(theatreId)
            ? new RiverData()
            : RiverData.Load("res://assets/water/europe-rivers.json", _terrainOsmPath, _map);
        if (_riverData.Lines.Count > 0 || _riverData.Waterways is not null)
        {
            _map = new CarvedTerrain(_map, new RiverCarver(_riverData));
        }

        GD.Print($"Theatre: {theatreId}");

        AirfieldCatalog airfieldCatalog = Airfield.LoadCatalog()
            .FilterForTheatre(theatreId)
            .FilterForDate(missionDate);
        AirfieldPlacementSpec[] resolvedAirfields = airfieldCatalog.ResolveAllForTheatre(
            theatreId, _map.Meta.Origin.Easting, _map.Meta.Origin.Northing, _map.Meta.Crs);
        Airfield.RegisterCatalog(resolvedAirfields, airfieldCatalog);

        bool isGlobeNative = TheatreCatalog.IsGlobeNativeTheatre(theatreId);
        _waterMask = WaterMaskLoader.Load(_map.Meta.WaterMaskFile);
        RiverData? collisionRivers = _geographicCollision is { } collision
            ? (collision.HalfExtent == _map.HalfExtent
                ? _riverData
                : (isGlobeNative ? new RiverData() : RiverData.Load("res://assets/water/europe-rivers.json", _terrainOsmPath, collision)))
            : null;
        _clientGlobeGround = _geographicCollision is { } pages
            ? GlobeNetworkGround.Create(pages, collisionRivers!, _waterMask, resolvedAirfields)
            : null;
        _ground = _clientGlobeGround?.Surface
            ?? new AirfieldSurface(CarvedTerrain.GroundSurface(_map, _waterMask), resolvedAirfields);
        LoadingScreen.Step(LocalizationService.Tr("loading.step.indexing_structures"));
        _obstacles = isGlobeNative
            ? NoObstacles.Instance
            : StructureObstacleBootstrap.Build(_map, !HasFlag("--no-structures"), terrainSource: _map);
        _structureObstacles = _obstacles as StructureObstacleField;
        ConfigureMpClientObstacleCache();
        _definitions = BuildMultiplayerRoster();
        string requestedAircraft = ReadOption("--aircraft") ?? GameSettings.PlayerAircraft;
        _localType = ResolveLocalAircraftType(_definitions, requestedAircraft);
        _definition = _definitions[_localType];
        // The server owns the loadout (spec 0011 S5b goal 1): it is a per-aircraft
        // data file both sides have, so the client reads the same --loadout for
        // prediction and the server applies it authoritatively in AddPlayer.
        _loadoutName = ReadOption("--loadout") ?? GameSettings.PlayerLoadout ?? "";

        if (_serverMode)
        {
            Func<GlobeNetworkGround>? groundFactory = null;
            if (catalog is { } globeCatalog)
            {
                Heightmap? normandy = string.Equals(theatreId, TheatreCatalog.EuropeId, StringComparison.OrdinalIgnoreCase)
                    ? Heightmap.Load(TheatreCatalog.Directory(TheatreCatalog.DefaultId))
                    : null;
                // ADR-0066 Pillar 1: one shared, thread-safe server GeodeticTerrain (mid=64, fine=24, inset30=16, <= 250 MiB).
                GlobeNetworkGround sharedServerGround = GlobeNetworkGround.Create(
                    GeodeticTerrain.CreateServerShared(_map.Meta, globeCatalog, normandy),
                    collisionRivers!,
                    _waterMask,
                    Airfield.RegisteredAirfields as AirfieldPlacementSpec[] ?? [.. Airfield.RegisteredAirfields]);
                groundFactory = () => sharedServerGround;
            }
            int destructionCap = int.TryParse(ReadOption("--destruction-cap"), out int parsedCap) && parsedCap >= 1
                ? parsedCap
                : WorldDestructionState.DefaultMaxTrackedPerCell;
            byte? compatVersionOverride = byte.TryParse(
                ReadOption("--destruction-compat-version"), out byte parsedVer)
                ? parsedVer
                : null;
            string? sessionDbDir = ReadOption("--session-db");
            string sessionId = ReadOption("--session-id") ?? "default";
            string? restoreSessionDir = ReadOption("--restore-session");
            string? backupSessionDir = ReadOption("--backup-session");
            double quitAfterSec = double.TryParse(
                ReadOption("--quit-after"), NumberStyles.Float, CultureInfo.InvariantCulture, out double qa) && qa > 0.0
                ? qa
                : -1.0;
            bool sessionSmokeMutate = HasFlag("--session-smoke-mutate");
            double? cliTimeOfDay = ReadOption("--time-of-day") is { } todStr
                && double.TryParse(todStr, NumberStyles.Float, CultureInfo.InvariantCulture, out double parsedTod)
                && double.IsFinite(parsedTod) && parsedTod >= 0.0 && parsedTod <= 24.0
                ? parsedTod
                : null;
            int? cliDayOfYear = ReadOption("--month-day") is { } dayStr
                && int.TryParse(dayStr, NumberStyles.Integer, CultureInfo.InvariantCulture, out int parsedDay)
                && parsedDay is >= 1 and <= 365
                ? parsedDay
                : null;

            DestructionConfig destructionConfig = LoadDestructionConfig();
            SessionPersistenceHost? persistence = null;
            WeatherPreset weather;
            ulong weatherSeed = WeatherSeed.DefaultSessionSeed;
            double? serverTimeOfDay = cliTimeOfDay;
            int serverDayOfYear = cliDayOfYear ?? CelestialEphemeris.DefaultSolsticeDayOfYear;

            if (!string.IsNullOrWhiteSpace(sessionDbDir))
            {
                persistence = SessionPersistenceHost.Open(
                    sessionDbDir,
                    sessionId,
                    theatreId,
                    restoreFromDir: restoreSessionDir,
                    destructionMaxTrackedPerCell: destructionCap,
                    destructionConfig: destructionConfig);
                WeatherLibrary library;
                try
                {
                    library = WeatherPresetDiscovery.Load().Library;
                }
                catch (Exception error)
                {
                    GD.PushError($"Could not load weather presets: {error.Message}; using calm");
                    library = new WeatherLibrary(new[] { WeatherPresetLoader.CreateFallbackCalmPreset() });
                }

                persistence.ResolveWeather(library, ReadOption, ServerPlace(), out weather, out weatherSeed);
                persistence.ResolveTimeOfDay(cliTimeOfDay, cliDayOfYear, out serverTimeOfDay, out serverDayOfYear);
                if (_pendingOnlineOpsConfig is { Operations.Count: > 0 } opCfg)
                {
                    serverTimeOfDay ??= opCfg.Operations[0].UtcStartHour;
                    if (cliDayOfYear is null) serverDayOfYear = opCfg.Operations[0].MissionDate.DayOfYear;
                }
            }
            else
            {
                weather = ResolveServerWeatherForStartup(
                    out weatherSeed, cliTimeOfDay, cliDayOfYear, ref serverTimeOfDay, ref serverDayOfYear);
            }

            if (_pendingOnlineOpsConfig is null || cliDayOfYear.HasValue)
            {
                serverDayOfYear = cliDayOfYear ?? WeatherSituations.DayFor(weather) ?? serverDayOfYear;
            }
            _server = new NetworkServer
            {
                ActiveTheatreId = theatreId,
                StructuresEnabled = !HasFlag("--no-structures"),
                GlobeGroundFactory = groundFactory,
                GlobeOrigin = _map.Meta.Origin,
                GlobeTest = _globeNetTest,
                GlobeCombatTest = _globeCombatTest,
                GlobeTelemetry = _telemetry,
                MeasureSnapshots = HasFlag("--net-measure"),
                DestructionNetTest = _destructionNetTest,
                WreckNetTest = HasFlag("--net-wreck-test"),
                DestructionMaxTrackedPerCell = destructionCap,
                DestructionCompatVersionOverride = compatVersionOverride,
                Persistence = persistence,
                BackupSessionDest = backupSessionDir,
                TimeOfDayUtcHours = serverTimeOfDay,
                DayOfYear = serverDayOfYear,
                MissionDatePacked = missionDate?.Packed ?? 0,
                QuitAfterSeconds = quitAfterSec,
                SessionSmokeMutate = sessionSmokeMutate,
                DisableAaa = HasFlag("--no-aaa"),
                TrafficDensity = GameSettings.TrafficDensity,
                WeatherEffects = AircraftWeather.FromSettings(),
            };
            AddChild(_server);
            GD.Print(CloudFields.Describe(weather, weatherSeed, _map.Meta.Origin, 0.0));
            NetAccessControl? accessControl = LoadServerAccessControl();
            if (accessControl is null || !ConfigureServerOidc(_server, password) || !ConfigureServerOnlineOps(_server) || !ConfigureServerSecurity(_server))
            {
                persistence?.Dispose();
                GetTree().Quit(2);
                return;
            }
            bool adminConsole = HasFlag("--admin-console");
            ServerRegistryConfig? registryConfig = LoadServerRegistryConfig(
                serverName, theatreId, weather, password, accessControl);
            _server.Start(
                _port, _ground, _definitions, serverName, discoveryPort, password,
                _obstacles, weather, weatherSeed: weatherSeed, loadoutName: _loadoutName,
                structureObstacles: _structureObstacles,
                destructionConfig: destructionConfig,
                accessControl: accessControl,
                adminConsole: adminConsole,
                registryConfig: registryConfig);
            return;
        }

        if (!_headlessClient)
        {
            BuildWorld();
            _hud.Scale = new Vector2(GameSettings.HudScale, GameSettings.HudScale);
            ApplyHudAccessibilityStyle();
        }

        _clientDestructionState = new WorldDestructionState(LoadDestructionConfig());
        _clientDestructionState.Prewarm(32, entriesPerCell: 128, landmarkCount: 16);
        if (_structureObstacles is not null)
        {
            _structureObstacles.DamageReader = _clientDestructionState;
        }
        _structures?.SetDestructionState(_clientDestructionState);

        _clientDestructionSync = new DestructionClientSync(_clientDestructionState);
        BindClientDestructionSyncExplosions(_clientDestructionSync);
        _structures?.SetDestructionSync(_clientDestructionSync);
        _structureDamageFx?.Bind(
            _structures, _clientDestructionState, _clientDestructionSync, _map, _renderOrigin);
        if (_damHydrologyRenderer is not null && _structures is not null)
        {
            _damHydrologyRenderer.Initialize(
                _structures.CollectLoadedDams(), _map, _clientDestructionState);
            if (_map is CarvedTerrain carvedTerrain)
            {
                carvedTerrain.DynamicWaterSampler = _damHydrologyRenderer.TryGetWaterSurface;
                carvedTerrain.DynamicWaterUpperBound = _damHydrologyRenderer.UpperBoundWaterHeightAt;
            }
        }
        if (_destructionNetTest)
        {
            _clientDestructionSync.CellSynced += OnClientCellSynced;
        }

        _client = new NetworkClient { Globe = _globe };
        AddChild(_client);
        _client.WelcomeReceived += OnWelcome;
        _client.SnapshotPacketReceived += OnSnapshotPacket;
        _client.AuthenticationFailed += OnAuthenticationFailed;
        _client.ServerNoticeReceived += OnServerNotice;
        _client.WeatherReceived += OnWeather;
        _client.WeatherMapReceived += OnWeatherMap;
        _client.WeatherVersionMismatch += OnWeatherVersionMismatch;
        _client.SessionTimeReceived += OnSessionTime;
        _client.AirframeDamageReceived += OnAirframeDamage;
        _client.PlayerLiveryReceived += OnPlayerLiveryReceived;
        _client.GunnerFireReceived += OnGunnerFire;
        _client.StructureCompatReceived += OnStructureCompat;
        _client.DestructionPacketReceived += OnDestructionPacket;
        WireClientLivingWorldEvents();
        InitializeMpPacingTrace();
        string? callsign = ReadOption("--callsign");
        AircraftLiverySelection localLivery = GameSettings.GetEffectiveLivery(_definition.Id);
        _client.Start(_serverAddress, _port, password, _localType, callsign, localLivery);
    }

    /// <summary>
    /// A server-owned defensive-gun fire event (Spec 0093 Step 4): forward-projects a
    /// belt-calibrated tracer from the barrel tip along aim direction and triggers a remote
    /// archetype-F turret flash + cordite smoke puff.
    /// </summary>
    private void OnGunnerFire(NetGunnerFire fire)
    {
        if (_combat is null)
        {
            return;
        }

        Vector3 muzzle = _renderOrigin.Globe?.EcefPosition(fire.MuzzlePosition)
            ?? SimBridge.ToGodot(fire.MuzzlePosition, _renderOrigin);
        Vector3 dir = _renderOrigin.Globe is { } globe
            ? globe.EcefVector(fire.Direction).Normalized()
            : SimBridge.ToGodot(fire.Direction).Normalized();
        if (dir.LengthSquared() < 1e-4f)
        {
            dir = Vector3.Forward;
        }

        Vector3 remoteVelWorld = Vector3.Zero;
        if (_remotes.TryGetValue(fire.ShooterId, out RemotePlayer? remote))
        {
            remoteVelWorld = _renderOrigin.Globe is { } velGlobe
                ? velGlobe.EcefVector(remote.Motion.Velocity)
                : SimBridge.ToGodot(remote.Motion.Velocity);
        }

        float calMm = fire.CaliberMm > 1.0f ? fire.CaliberMm : 12.7f;
        _gunnerVisual?.TriggerRemoteTurretFlash(muzzle, dir, calMm, remoteVelWorld);

        TracerColorKind color = fire.CaliberMm > 0.0f
            ? fire.TracerColor
            : TracerColorKind.RedHeadlight;
        if (color != TracerColorKind.None)
        {
            float muzzleSpeed = calMm >= 19.0f ? 840.0f : (calMm >= 12.0f ? 870.0f : 750.0f);
            Vector3 velocityWorld = remoteVelWorld + dir * muzzleSpeed;
            _combat.SpawnRemoteCalibratedTracer(
                muzzle,
                velocityWorld,
                calMm,
                color,
                ignitionDelaySeconds: 0.020,
                burnSeconds: 1.45,
                phaseSeed: ((fire.ShooterId * 17 + fire.MountIndex * 31) % 100) * 0.01f);
        }
    }

    private bool IsImpactOverWater(Vec3 combatPosition)
    {
        double east, north, impactHeight;
        if (_renderOrigin.Globe is { } globe)
        {
            if (!globe.TryGridAt(GlobeGeodesy.FromEcef(combatPosition), out Vec3 grid)) return false;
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

        if (_map is CarvedTerrain carved)
        {
            if (carved.DynamicWaterSampler is { } dyn && dyn(east, north, out _))
            {
                return true;
            }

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

        double surfaceH = _map is not null ? _map.HeightAt(east, north) : impactHeight;
        return _waterMask?.IsWater(east, north, surfaceH) ?? surfaceH <= 0.5;
    }

    private double ImpactGroundHeightAt(Vec3 combatPosition) =>
        _ground is not null ? _ground.HeightAt(combatPosition.X, combatPosition.Y) : 0.0;

    public override void _PhysicsProcess(double delta)
    {
        HotasInput.Update();

        if (_serverMode)
        {
            return;
        }

        if (_localSim is null)
        {
            _accumulator = 0.0;
            _subStepsSinceLastInputSend = 0;
            return;
        }

        if (_headlessClient)
        {
            Controls aiControls = _groundThrottleLatch.IsActive
                ? new Controls(Throttle: 0.0, GearDown: 1.0, Brake: 1.0, Mixture: 0.9)
                : new Controls(Throttle: 0.6, GearDown: 0.0, Mixture: 0.9);
            Controls effectiveAiControls = TestControls(aiControls);
            int headlessBudget = NetStepClock.ConsumeStepBudget(
                ref _accumulator, delta, PhysicsDt, maxStepsPerFrame: 8);
            for (int headlessStep = 0; headlessStep < headlessBudget; headlessStep++)
            {
                if (_subStepsSinceLastInputSend == 0)
                {
                    ApplyLocalWeatherSimOnly();
                }
                StepLocal(effectiveAiControls);
                _subStepsSinceLastInputSend++;
                if (_globe || _destructionNetTest)
                    _tick++;
                if (_subStepsSinceLastInputSend >= 8)
                {
                    if (_client is not null
                        && _client.SendControlsNow(effectiveAiControls, _lastSnapshotTick, out uint sentHeadlessSeq))
                    {
                        RecordPredictedInputFrame(sentHeadlessSeq, effectiveAiControls, RemotePoseClockSeconds());
                    }
                    else
                    {
                        _subStepsSinceLastInputSend = 0;
                    }
                }
            }
            TickClientDestruction(delta);
            if (_globe)
                UpdateRenderOrigin();
            return;
        }

        Controls controls;
        if (_inGameMenu.IsOpen)
        {
            controls = _heldControls;
        }
        else
        {
            controls = ReadControls();
            ReadMpCrewControls(ref controls);
            _lastControls = controls;
        }
        controls = TestControls(controls);
        // Between fixed steps keep the last assisted stick, but always send fresh switches and trigger.
        Controls appliedControls = _mpAssistedControls is { } assisted
            ? controls with { Elevator = assisted.Elevator, Aileron = assisted.Aileron, Rudder = assisted.Rudder }
            : controls;
        int stepBudget = NetStepClock.ConsumeStepBudget(
            ref _accumulator, delta, PhysicsDt, maxStepsPerFrame: 8);
        int steps = 0;
        if (stepBudget > 0 && _remoteTargets.Count > 0)
        {
            double targetEvalNow = RemotePoseClockSeconds();
            foreach ((byte id, DamageTarget target) in _remoteTargets)
            {
                if (_remotes.TryGetValue(id, out RemotePlayer? remote) && remote.HasState)
                {
                    RemotePose pose = NetworkClient.EvaluateRemotePose(
                        in remote.Interpolator, targetEvalNow);
                    target.Position = pose.Position;
                    target.Orientation = pose.Orientation;
                }
            }
        }
        for (int stepIdx = 0; stepIdx < stepBudget; stepIdx++)
        {
            BeginRenderPoseTick();
            if (_subStepsSinceLastInputSend == 0)
            {
                ApplyLocalWeatherSimOnly();
            }
            appliedControls = ApplyMpFlightAssist(FilterMpCrewFlightControls(controls));
            StepLocal(appliedControls);
            StepMpCrewLocal();
            _tick++;
            steps++;
            _subStepsSinceLastInputSend++;
            if (_subStepsSinceLastInputSend >= 8)
            {
                if (_client is not null
                    && _client.SendControlsNow(appliedControls, _lastSnapshotTick, out uint sentSeq))
                {
                    RecordPredictedInputFrame(sentSeq, appliedControls, RemotePoseClockSeconds());
                }
                else
                {
                    _subStepsSinceLastInputSend = 0;
                }
            }
        }

        _lastAppliedControls = appliedControls;
        SendMpBombingInputIfChanged();
        SendMpCrewInput(delta);
        TickClientDestruction(delta);

        if (_globe)
        {
            UpdateRenderOrigin();
        }
        if (steps > 0)
        {
            RecordRenderPoseTickEnd();
        }
        if (_headlessClient)
        {
            UpdateWorldStreamerFocus();
        }
    }

    private Controls TestControls(Controls controls) => !_scriptedNetInput ? controls
        : _destructionNetTest
            ? new Controls(Throttle: 0.75, GearDown: 0.0, Mixture: 0.9,
                Release: _destructionNetBomb && _tick is >= 60 and < 120)
            : new Controls(Throttle: 0.6, GearDown: 0.0, Mixture: 0.9,
                Fire: _globeCombatTest && _tick < 240 * 2,
                Release: _globeCombatTest && _tick is >= 480 and < 500);

    private void StepLocal(Controls controls)
    {
        if (_localGlobe is { } flight)
            flight.Step(_localSim!, controls, PhysicsDt);
        else
            _localSim!.Step(controls, PhysicsDt);
    }

    private void UpdateWorldStreamerFocus()
    {
        using PerfTrace.MainSpan span = PerfTrace.Span("streamer-focus");
        if (_localSim is null || _lastFocusUpdateTick == _tick)
        {
            return;
        }

        _lastFocusUpdateTick = _tick;
        _terrain.SetFocus(SimBridge.ToGodot(_localSim.State.Position));
        ulong osmStart = Time.GetTicksUsec();
        _osm.SetFocus(
            _localSim.State.Position.X, _localSim.State.Position.Y);
        _structures?.SetFocus(
            _localSim.State.Position.X, _localSim.State.Position.Y);
        _structureDamageFx?.SetFocus(
            _localSim.State.Position.X, _localSim.State.Position.Y);
        if ((_groundClutter is { Enabled: true } || _alpineOutcrops is { Enabled: true }) && _camera is not null)
        {
            double ce, cn, calt;
            if (_renderOrigin.Globe is { } clutterGlobe)
            {
                IronSkies.FlightModel.Math.Vec3 grid = clutterGlobe.GridPosition(_camera.GlobalPosition);
                ce = grid.X;
                cn = grid.Y;
                calt = grid.Z;
            }
            else
            {
                Vector3 cp = _camera.GlobalPosition;
                ce = _renderOrigin.AbsoluteEast(cp.X);
                cn = _renderOrigin.AbsoluteNorth(cp.Z);
                calt = cp.Y;
            }
            _groundClutter?.UpdateFocus(ce, cn, calt);
            if (_alpineOutcrops is { Enabled: true })
            {
                if (_sun is not null)
                {
                    float sunElev = MathF.Asin(Math.Clamp(_sun.GlobalTransform.Basis.Z.Y, -1.0f, 1.0f)) * (180.0f / MathF.PI);
                    _alpineOutcrops.SetLighting(sunElev);
                }
                _alpineOutcrops.UpdateFocus(ce, cn, calt);
            }
        }
        _damHydrologyRenderer?.Update(GetProcessDeltaTime(), new Vector3(0.4f, 0.7f, -0.5f), Colors.White);
        double osmMilliseconds = (Time.GetTicksUsec() - osmStart) / 1000.0;
        if (osmMilliseconds > 16.0)
        {
            _mpOsmStallCount++;
            GD.Print($"[stream] OSM focus update {osmMilliseconds:0.0} ms");
        }
    }

    public override void _Process(double delta)
    {
        if (_serverMode)
        {
            return;
        }

        // Stream-stall contract, same as Main._Process: reset the shared per-frame
        // streaming budget before any streamer runs. Godot calls a node's _Process
        // before its children's, and every streamer (terrain, OSM, far mesh) is a
        // child of _worldRoot under this node, so this really runs first. Without
        // the reset the static budget drains to 0 after the first frames and stays
        // there: terrain chunks (UpdateChunks stops below 0.5 ms remaining),
        // structures, forests, OSM and water streaming starve for the whole session.
        StreamBudget.BeginFrame();
        PerfTrace.BeginFrame();
        SlicedTexture.Step();
        if (_localSim is not null)
        {
            UpdateMpObstaclesOncePerFrame();
        }
        if (!_headlessClient && _localSim is not null)
        {
            using (PerfTrace.Span("post-load-gc")) TickMpPostLoadCollection(delta);
            UpdateMpViewRangeAndWindOncePerFrame(delta);
            UpdateWorldStreamerFocus();
        }
        if (_telemetry && _localGlobe is { } flight && (_globeTelemetryTimer += delta) >= 1)
        {
            _globeTelemetryTimer -= 1;
            GD.Print("[telemetry] " + GlobeTelemetrySample.Json(flight, _tick, _localId, _renderOrigin.Epoch));
        }

        if (_headlessClient)
        {
            TickNetTest(delta);
            TickMenuTest(delta);
            return;
        }

        // Warm any newly seen remote aircraft type (one per frame, inside the shared
        // per-frame budget), so the first real remote visual of a type is a cache hit,
        // not the warm.
        ProcessWarmQueue();
        double relHumidity = FleetContrailModel.EstimateHumidity(_weatherPreset);
        if (_localSim is not null)
        {
            double visualDelta = Math.Clamp(delta, 0.0, 0.1);
            DecayLocalRenderErrorSmoothers(visualDelta);
            UpdateRenderOrigin();
            _playerVisual.GlobalTransform = EvaluateLocalRenderTransform();
            using (PerfTrace.Span("player-visual")) _playerVisual.UpdateFrom(_localSim, visualDelta, _lastAppliedControls, relativeHumidity: relHumidity);
            using (PerfTrace.Span("ground-contact")) _playerVisual.UpdateGroundContact(_ground, _renderOrigin, _localSim.State.Position, _localSim.GearPosition);
            _storeVisual?.Update(
                _localSim, _playerVisual.GlobalTransform, _renderOrigin, visualDelta,
                _storeHud.StationRemaining);
            UpdateExplosionsAndDestructionVisuals(visualDelta, relHumidity);
            if (AircraftVisual.UsesShowcaseCombatFx(_definition.Id))
            {
                _playerSmoke.Update(0.0, 0.0);
            }
            else
            {
                _playerSmoke.Update(_localSim.Damage.Smoke, _localSim.Damage.Fire);
            }
            bool interiorStation = IsInInteriorCrewStation();
            using (PerfTrace.Span("crew-audio")) UpdateMpCrewAudioAndPresentation(visualDelta);
            using (PerfTrace.Span("audio")) _audio.UpdateFrom(_localSim, _throttle, interiorStation);
            _detonationAudio?.UpdateListener(
                _camera.GlobalPosition,
                _camera.GlobalTransform.Basis.X,
                interiorStation,
                _playerVisual.CanopyOpenFraction);
            UpdateCamera(visualDelta);
            GraphicsQualityApplier.FitFirstShadowCascade(
                _sun, _moon, interiorStation,
                _camera.GlobalPosition.DistanceTo(_playerVisual.GlobalPosition), _definition.WingSpanM);
            if (_weatherReceived)
            {
                using (PerfTrace.Span("weather")) _weatherVisual?.Update(
                    _weatherPreset, _localSim, _ground, _map.Meta.Origin, _localGlobe,
                    _weatherSessionSeed, WeatherTimeSec, visualDelta, _camera,
                    interiorStation, _playerVisual.CanopyOpenFraction);
            }
        }

        // Advance online traffic & ops state before ADR-0024 visibility submission so promoted
        // online air traffic AircraftVisual transforms match the current frame with zero 1-frame lag.
        TickOnlineOpsClient(delta);

        _fleetContrails?.BeginFrame(
            delta,
            _renderOrigin,
            relHumidity,
            surfaceTemperatureOffsetC: _weatherPreset?.SurfaceTemperatureOffsetC ?? 0.0,
            sun: _sun);
        double visMeters = (_weatherVisual?.LatestSample?.EffectiveVisibilityKm()
            ?? _weatherPreset?.VisibilityKm
            ?? 40.0) * 1000.0;
        _aircraftVisibility?.BeginFrame(_camera, GetViewport(), _sun, visMeters);
        if (_localSim is not null)
        {
            _fleetContrails?.UpdateAircraft(_localSim, _playerVisual, _renderOrigin);
            double localLen = _localSim.Definition.FuselageLengthM > 1.0
                ? _localSim.Definition.FuselageLengthM
                : _localSim.Definition.MeanChordM * 4.5;
            _aircraftVisibility?.SubmitAircraft(
                _localSim.Definition.Id,
                _localSim.Definition.WingSpanM,
                localLen,
                _playerVisual.GlobalTransform,
                _localSim.State.Position,
                _ground,
                _renderOrigin,
                isLocalPlayer: true,
                cockpitView: _cameraMode == CameraMode.Cockpit,
                _playerVisual);
        }
        UpdateRemotes(delta);
        SubmitOnlineTrafficAirVisibilityFx();
        UpdateWrecks(delta);
        using (PerfTrace.Span("contrails")) _fleetContrails?.EndFrame();
        using (PerfTrace.Span("visibility-fx")) _aircraftVisibility?.EndFrame();
        RemoveStaleRemotes();

        if (_localSim is not null)
        {
            _playerVisual.Visible = true;
        }

        _graphLastFrameMs = delta * 1000.0;
        if (_graphLastFrameMs > _graphMaxFrameMs)
        {
            _graphMaxFrameMs = _graphLastFrameMs;
        }

        _captionDeltaAccum += delta;
        _hudTimer += delta;
        if (_hudTimer > 0.1 || _hudDirty)
        {
            bool timerTick = _hudTimer > 0.1;
            if (timerTick)
            {
                _hudTimer = 0.0;
            }
            _hudDirty = false;
            UpdateHud();
            if (timerTick && _localSim is not null && AircraftWeather.Text(_iceWarning.Update(_localSim.IceDragShare)) is { } ice)
                ShowHeadTrackStatus(ice, 6.0);
            if (timerTick && _hasWelcome && _localSim is not null && _telemetryGraphPanel is not null)
            {
                double frameMs = _graphMaxFrameMs > 0.0 ? _graphMaxFrameMs : _graphLastFrameMs;
                _graphMaxFrameMs = 0.0;
                TimeSpan gcTotal = GC.GetTotalPauseDuration();
                double gcPauseMs = (gcTotal - _graphPrevGcPause).TotalMilliseconds;
                _graphPrevGcPause = gcTotal;
                _telemetryGraphPanel.SyncFrom(
                    _localSim.State,
                    _localSim.Telemetry,
                    new FrameTimingSample(frameMs, _terrain?.ResidentChunks ?? 0, gcPauseMs),
                    GameSettings.HudScale,
                    GetViewport().GetVisibleRect().Size,
                    GameSettings.ColorVision,
                    GameSettings.HudHighContrast);
            }
        }

        TickNetTest(delta);
        TickMenuTest(delta);

        if (_screenshotPath is not null && !_screenshotStarted && _hasWelcome
            && _tick >= _screenshotTicks)
        {
            _screenshotStarted = true;
            CaptureScreenshot(_screenshotPath);
        }
    }

    public override void _ExitTree()
    {
        _mpPacing?.FlushIfRecording();
        RestoreMpGcLatencyOnExit();
        foreach (RemotePlayer remote in _remotes.Values)
        {
            if (remote.PendingVisual is { } pending && GodotObject.IsInstanceValid(pending))
            {
                pending.Free();
                remote.PendingVisual = null;
            }
        }
        DisposeOnlineTrafficAirVisualsOnExit();
        AircraftVisual.CancelAsyncPreloads();
        _headTrackingReceiver.Dispose();
        if (_terrain is not null && GodotObject.IsInstanceValid(_terrain)) _terrain.SetVolumetricCloudBuffer(null, false);
        if (_damHydrologyRenderer is not null && GodotObject.IsInstanceValid(_damHydrologyRenderer)) _damHydrologyRenderer.SetVolumetricCloudBuffer(null, false);
        if (_aircraftVisibility is not null && GodotObject.IsInstanceValid(_aircraftVisibility)) _aircraftVisibility.SetVolumetricCloudBuffer(null, false);
        if (_alpineOutcrops is not null && GodotObject.IsInstanceValid(_alpineOutcrops)) _alpineOutcrops.DisposeResources();
        DisposeExplosionsAndDestructionOnExit();
        _opticalFinish?.DisposeGpuResources();
        _opticalFinish = null;
        _volumetricClouds?.DisposeGpuResources();
        SlicedTexture.FlushRetired();
    }

    public override void _Notification(int what)
    {
        // Never leave the desktop cursor captured if the window loses focus mid-orbit or in gunner mode (Spec 0170).
        if (!_serverMode && !_headlessClient
            && (what == NotificationApplicationFocusOut || what == NotificationWMWindowFocusOut))
        {
            Input.MouseMode = Input.MouseModeEnum.Visible;
        }
    }

    private static Vec3 Lerp(Vec3 a, Vec3 b, double t) => a + (b - a) * t;

    private static string? ReadOption(string name)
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

    private static bool HasFlag(string name)
    {
        string[] args = OS.GetCmdlineUserArgs();
        foreach (string arg in args)
        {
            if (arg == name)
            {
                return true;
            }
        }

        return false;
    }
}
