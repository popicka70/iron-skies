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
        public AirframeDamageState? AirframeDamage;
        public ushort LastDamageRevision;
        public byte AircraftType;
        public double MaxHealth = 1000.0;
        public NetPlayerState Current = new();
        public RemotePoseInterpolator Interpolator;
        public bool HasState;
        public double LastSeen;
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
    private StructureStreamer? _structures;
    private StructureDamageFx? _structureDamageFx;
    private OsmDetail _osm = null!;
    private Cloudscape? _clouds;
    private VolumetricCloudsCompositorEffect? _volumetricClouds;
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
    private string _terrainDirectory = "res://assets/terrain/normandy-1944";
    private string _terrainOsmPath = "res://assets/terrain/normandy-1944/osm.json";
    private RiverData _riverData = new();
    private AircraftVisual _playerVisual = null!;
    private DamageSmoke _playerSmoke = null!;
    private FleetContrailFx? _fleetContrails;
    private bool _noContrails;
    private EngineAudio _audio = null!;
    private CombatVisual _combat = null!;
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
    private bool _weatherReceived;
    private bool _weatherMapReceived;
    private byte[]? _pendingSnapshotPacket;
    private readonly Dictionary<uint, NetSnapshot> _snapshotHistory = new();
    private uint _lastSnapshotTick;
    private readonly Dictionary<byte, RemotePlayer> _remotes = new();
    private readonly Dictionary<byte, DamageTarget> _remoteTargets = new();
    // Remote aircraft types whose GLB/LOD/merge has not been warmed yet (one per frame,
    // inside the shared StreamBudget). A type is warmed when the first peer of that type
    // is seen; the visual is built on a later frame, so the first-appearance frame is a
    // cache hit, not the warm.
    private readonly List<string> _pendingWarmTypes = new();

    private double _accumulator;
    private double _hudTimer;
    private long _snapshotCount;
    private long _fullSnapshotCount;
    private long _deltaSnapshotCount;
    private long _droppedSnapshotCount;

    private double _throttle = 0.6;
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
    private bool _release;
    private bool _jettison;
    private bool _prevFlap;
    private bool _prevGear;
    private bool _prevCamera;
    private bool _prevCamF1Key;
    private bool _prevCamF2Key;
    private bool _prevCamF5Key;

    private enum CameraMode
    {
        Chase,
        Cockpit,
        Top,
    }

    private CameraMode _cameraMode = CameraMode.Chase;
    private CameraMode _lastCameraMode = CameraMode.Chase;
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
        _globe = HasFlag("--globe");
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
        bool hosted = HasFlag("--hosted");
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

        string theatreId = TheatreCatalog.Resolve(
            ReadOption("--theatre") ?? (_globe ? TheatreCatalog.EuropeId : LaunchConfig.CurrentTheatre));
        GeodeticTerrain.Catalog? catalog = null;
        LoadingScreen.Step("Loading terrain");
        if (_globe)
        {
            catalog = GeodeticTerrain.Catalog.Load();
            if (theatreId != TheatreCatalog.EuropeId || catalog is null)
            {
                GD.PushError("Multiplayer --globe requires the Europe theatre and its geodetic terrain catalog.");
                GetTree().Quit(2);
                return;
            }
            _map = _geographic = TheatreCatalog.LoadGlobeTerrain(catalog, out _geographicCollision,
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
        _riverData = RiverData.Load(
            "res://assets/water/europe-rivers.json", _terrainOsmPath, _map);
        if (_riverData.Lines.Count > 0 || _riverData.Waterways is not null)
        {
            _map = new CarvedTerrain(_map, new RiverCarver(_riverData));
        }

        GD.Print($"Theatre: {theatreId}");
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

        AirfieldCatalog airfieldCatalog = Airfield.LoadCatalog().FilterForDate(missionDate);
        AirfieldPlacementSpec[] resolvedAirfields = airfieldCatalog.ResolveAll(
            _map.Meta.Origin.Easting, _map.Meta.Origin.Northing);
        Airfield.RegisterCatalog(resolvedAirfields, airfieldCatalog);

        _waterMask = WaterMaskLoader.Load(_map.Meta.WaterMaskFile);
        RiverData? collisionRivers = _geographicCollision is { } collision
            ? RiverData.Load("res://assets/water/europe-rivers.json", _terrainOsmPath, collision) : null;
        _ground = _geographicCollision is { } pages
            ? GlobeNetworkGround.Create(pages, collisionRivers!, _waterMask, resolvedAirfields).Surface
            : new AirfieldSurface(CarvedTerrain.GroundSurface(_map, _waterMask), resolvedAirfields);
        LoadingScreen.Step("Indexing towns and structures");
        _obstacles = StructureObstacleBootstrap.Build(_map, !HasFlag("--no-structures"), terrainSource: _map);
        _structureObstacles = _obstacles as StructureObstacleField;
        bool extendedRoster = _globe || _destructionNetTest;
        _definitions = extendedRoster
            ? [LoadAircraft("spitfire-mk9"), LoadAircraft("bf109-g6"), LoadAircraft("spitfire-mk14"),
                LoadAircraft("b17g")]
            : [LoadAircraft("spitfire-mk9"), LoadAircraft("bf109-g6")];
        string requestedAircraft = ReadOption("--aircraft") ?? GameSettings.PlayerAircraft;
        _localType = requestedAircraft is "bf109" or "bf109-g6" ? (byte)1
            : extendedRoster && requestedAircraft == "spitfire-mk14" ? (byte)2
            : extendedRoster && requestedAircraft == "b17g" ? (byte)3 : (byte)0;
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
                Heightmap normandy = Heightmap.Load(TheatreCatalog.Directory(TheatreCatalog.DefaultId));
                groundFactory = () => GlobeNetworkGround.Create(
                    new GeodeticTerrain(_map.Meta, globeCatalog, normandy, authoritative: true),
                    collisionRivers!, _waterMask, resolvedAirfields);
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

                persistence.ResolveWeather(library, ReadOption, out weather, out weatherSeed);
                persistence.ResolveTimeOfDay(cliTimeOfDay, cliDayOfYear, out serverTimeOfDay, out serverDayOfYear);
            }
            else
            {
                weather = LoadWeatherPreset();
            }

            _server = new NetworkServer
            {
                GlobeGroundFactory = groundFactory,
                GlobeOrigin = _map.Meta.Origin,
                GlobeTest = _globeNetTest,
                GlobeCombatTest = _globeCombatTest,
                GlobeTelemetry = _telemetry,
                MeasureSnapshots = HasFlag("--net-measure"),
                DestructionNetTest = _destructionNetTest,
                DestructionMaxTrackedPerCell = destructionCap,
                DestructionCompatVersionOverride = compatVersionOverride,
                Persistence = persistence,
                BackupSessionDest = backupSessionDir,
                TimeOfDayUtcHours = serverTimeOfDay,
                DayOfYear = serverDayOfYear,
                MissionDatePacked = missionDate?.Packed ?? 0,
                QuitAfterSeconds = quitAfterSec,
                SessionSmokeMutate = sessionSmokeMutate,
            };
            AddChild(_server);
            NetAccessControl? accessControl = LoadServerAccessControl();
            if (accessControl is null)
            {
                persistence?.Dispose();
                GetTree().Quit(2);
                return;
            }
            bool adminConsole = HasFlag("--admin-console");
            ServerRegistryConfig? registryConfig = LoadServerRegistryConfig(
                serverName, theatreId, weather, password, accessControl);
            _server.Start(
                _port, _ground, _definitions, hosted, serverName, discoveryPort, password,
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
        _structures?.SetDestructionSync(_clientDestructionSync);
        _structureDamageFx?.Bind(
            _structures, _clientDestructionState, _clientDestructionSync, _map, _renderOrigin);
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
        _client.SessionTimeReceived += OnSessionTime;
        _client.AirframeDamageReceived += OnAirframeDamage;
        _client.GunnerFireReceived += OnGunnerFire;
        _client.StructureCompatReceived += OnStructureCompat;
        _client.DestructionPacketReceived += OnDestructionPacket;
        string? callsign = ReadOption("--callsign");
        _client.Start(_serverAddress, _port, password, _localType, callsign);
    }

    /// <summary>
    /// A server-owned defensive-gun fire event (spec 0011 S2b goal 4): draw a tracer streak
    /// at the round's muzzle. The client never runs the gunner AI; it only renders the event.
    /// </summary>
    private void OnGunnerFire(NetGunnerFire fire)
    {
        if (_combat is null)
        {
            return;
        }

        Vector3 head = _renderOrigin.Globe?.EcefPosition(fire.MuzzlePosition)
            ?? SimBridge.ToGodot(fire.MuzzlePosition, _renderOrigin);
        Vector3 tail = _renderOrigin.Globe?.EcefPosition(fire.MuzzlePosition - fire.Direction * 25.0)
            ?? SimBridge.ToGodot(fire.MuzzlePosition - fire.Direction * 25.0, _renderOrigin);
        _combat.SpawnGunnerTracer(head, tail);
    }

    public override void _PhysicsProcess(double delta)
    {
        HotasInput.Update();

        if (_serverMode)
        {
            return;
        }

        if (_localSim is null)
        {
            return;
        }

        // Keep the far terrain, far plane and haze in step with the local aircraft
        // (spec 0015); the preset arrives with the weather message. The headless
        // client skips BuildWorld, so the controller may be absent.
        if (_weatherReceived && _viewRange is not null)
        {
            _viewRange.Tick(delta);
            if (_renderOrigin.Globe is { } rangeGlobe)
            {
                _clouds?.SetOuterRange(
                    rangeGlobe, _renderOrigin.East, _renderOrigin.North, _viewRange.OuterMeters);
            }
        }

        if (_structureObstacles is { } obstacleField)
        {
            if (_localGlobe is { } localGlobe
                && localGlobe.TryIntegrationLocalToObstacleSpace(
                    Vec3.Zero, out Vec3 obsPos, out double scale))
            {
                obstacleField.Prewarm(obsPos.X, obsPos.Y,
                    scale > 1.0 ? 1000.0 * scale : 1000.0);
            }
            else
            {
                obstacleField.Prewarm(_localSim.State.Position.X, _localSim.State.Position.Y,
                    1000.0);
            }
        }

        if (_headlessClient)
        {
            var aiControls = new Controls(Throttle: 0.6, GearDown: 0.0, Mixture: 0.9);
            _accumulator += delta;
            int headlessSteps = 0;
            while (_accumulator >= PhysicsDt && headlessSteps < 8)
            {
                ApplyLocalWeather();
                StepLocal(TestControls(aiControls));
                _accumulator -= PhysicsDt;
                headlessSteps++;
                if (_globe || _destructionNetTest)
                    _tick++;
            }

            _client?.SendControls(TestControls(aiControls), delta, _lastSnapshotTick);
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
            _lastControls = controls;
        }
        controls = TestControls(controls);
        _lastAppliedControls = controls;
        _accumulator += delta;
        int steps = 0;
        double targetEvalNow = _remoteTargets.Count > 0 ? Time.GetTicksMsec() / 1000.0 : 0.0;
        BeginRenderPoseTick();
        while (_accumulator >= PhysicsDt && steps < 8)
        {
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

            ApplyLocalWeather();
            StepLocal(controls);
            _accumulator -= PhysicsDt;
            _tick++;
            steps++;
        }

        _client?.SendControls(controls, delta, _lastSnapshotTick);
        TickClientDestruction(delta);

        UpdateRenderOrigin();
        _playerVisual.GlobalTransform = EndRenderPoseTick();
        double relHumidity = FleetContrailModel.EstimateHumidity(_weatherPreset);
        _playerVisual.UpdateFrom(_localSim, delta, controls, relativeHumidity: relHumidity);
        _playerVisual.UpdateGroundContact(_ground, _renderOrigin, _localSim.State.Position, _localSim.GearPosition);
        _storeVisual?.Update(
            _localSim, _playerVisual.GlobalTransform, _renderOrigin, delta,
            _storeHud.StationRemaining);
        _playerSmoke.Update(_localSim.Damage.Smoke, _localSim.Damage.Fire);
        _audio.UpdateFrom(_localSim, _throttle, _cameraMode == CameraMode.Cockpit);
        if (_headlessClient)
        {
            UpdateWorldStreamerFocus();
        }

        UpdateCamera(delta);
        if (_weatherReceived)
        {
            _weatherVisual?.Update(
                _weatherPreset, _localSim, _ground, _map.Meta.Origin, _localGlobe,
                _weatherSessionSeed, _tick * PhysicsDt, delta, _camera,
                _cameraMode == CameraMode.Cockpit, _playerVisual.CanopyOpenFraction);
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
        double osmMilliseconds = (Time.GetTicksUsec() - osmStart) / 1000.0;
        if (osmMilliseconds > 16.0)
        {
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
        if (!_headlessClient && _localSim is not null)
        {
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
        _fleetContrails?.BeginFrame(
            delta,
            _renderOrigin,
            relHumidity,
            surfaceTemperatureOffsetC: _weatherPreset?.SurfaceTemperatureOffsetC ?? 0.0,
            sun: _sun);
        if (_localSim is not null)
        {
            _fleetContrails?.UpdateAircraft(_localSim, _playerVisual, _renderOrigin);
        }
        UpdateRemotes(delta);
        _fleetContrails?.EndFrame();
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
        if (_hudTimer > 0.1)
        {
            _hudTimer = 0.0;
            UpdateHud();
            if (_hasWelcome && _localSim is not null && _telemetryGraphPanel is not null)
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

    private async void OnAuthenticationFailed(string message)
    {
        GD.Print($"[mp] {message}");
        if (_headlessClient)
        {
            return;
        }

        if (_message is not null)
        {
            _message.Visible = true;
            _message.Text = message;
        }

        await ToSignal(GetTree().CreateTimer(2.5), SceneTreeTimer.SignalName.Timeout);
        LoadingScreen.Go("res://scenes/Launcher.tscn", "Returning to the menu");
    }

    private void OnServerNotice(string notice)
    {
        GD.Print($"[mp] notice: {notice}");
        if (!_headlessClient && _message is not null)
        {
            _message.Visible = true;
            _message.Text = notice;
        }
    }

    private NetAccessControl? LoadServerAccessControl()
    {
        var ac = new NetAccessControl();
        string? whitelistPath = ReadOption("--whitelist");
        string? banlistPath = ReadOption("--banlist");
        bool requireWhitelist = HasFlag("--require-whitelist");

        if (!string.IsNullOrWhiteSpace(whitelistPath))
        {
            string resolved = System.IO.Path.GetFullPath(whitelistPath);
            try
            {
                if (System.IO.File.Exists(resolved))
                {
                    ac.LoadWhitelist(resolved, forceEnabled: requireWhitelist ? true : null);
                }
                else
                {
                    ac.WhitelistPath = resolved;
                    ac.WhitelistEnabled = true;
                    GD.Print($"[access] Whitelist '{resolved}' does not exist yet; starting with empty whitelist.");
                }
            }
            catch (Exception error)
            {
                GD.PushError($"Failed to load whitelist '{resolved}': {error.Message}");
                return null;
            }
        }

        if (!string.IsNullOrWhiteSpace(banlistPath))
        {
            string resolved = System.IO.Path.GetFullPath(banlistPath);
            try
            {
                if (System.IO.File.Exists(resolved))
                {
                    ac.LoadBanlist(resolved);
                }
                else
                {
                    ac.BanlistPath = resolved;
                    GD.Print($"[access] Banlist '{resolved}' does not exist yet; starting with empty banlist.");
                }
            }
            catch (Exception error)
            {
                GD.PushError($"Failed to load banlist '{resolved}': {error.Message}");
                return null;
            }
        }

        if (requireWhitelist)
        {
            ac.WhitelistEnabled = true;
        }

        return ac;
    }

    private ServerRegistryConfig? LoadServerRegistryConfig(
        string serverName,
        string theatreId,
        WeatherPreset weather,
        string? password,
        NetAccessControl accessControl)
    {
        string? rawUrl = ReadOption("--registry-url");
        if (string.IsNullOrWhiteSpace(rawUrl))
        {
            return null;
        }

        if (!ServerRegistryHttpClient.TryNormalizeRegistryBaseUrl(rawUrl, out Uri? baseUri) || baseUri is null)
        {
            GD.PushWarning($"[registry] ignoring invalid --registry-url '{rawUrl}'");
            return null;
        }

        string? publicHost = ReadOption("--public-host");
        string? token = ReadOption("--registry-token");
        int interval = int.TryParse(
            ReadOption("--registry-interval-s"),
            NumberStyles.Integer,
            CultureInfo.InvariantCulture,
            out int parsedInterval)
            ? ServerRegistryModel.ClampHeartbeatIntervalSeconds(parsedInterval)
            : ServerRegistryModel.DefaultHeartbeatIntervalSeconds;

        return new ServerRegistryConfig
        {
            BaseUri = baseUri,
            ServerName = serverName,
            Port = _port,
            PublicHost = string.IsNullOrWhiteSpace(publicHost) ? null : publicHost.Trim(),
            Theatre = theatreId,
            WeatherPreset = weather.Name,
            MaxPlayers = NetworkServer.MaxPlayers,
            HasPassword = !string.IsNullOrEmpty(password),
            InitialWhitelist = accessControl.WhitelistEnabled,
            ServerVersion = _globe ? $"{ServerRegistryModel.CurrentServerVersion}-globe" : ServerRegistryModel.CurrentServerVersion,
            BearerToken = string.IsNullOrWhiteSpace(token) ? null : token.Trim(),
            IntervalSeconds = interval,
        };
    }

    private void OnWeather(NetWeather weather)
    {
        if (_weatherMapReceived)
        {
            return;
        }

        ApplyReceivedWeather(weather.ToPreset(), weather.SessionSeed, isRegionalMap: false);
    }

    private void OnWeatherMap(NetWeatherMap weatherMap)
    {
        _weatherMapReceived = true;
        ApplyReceivedWeather(weatherMap.ToPreset(), weatherMap.SessionSeed, isRegionalMap: true);
    }

    private void OnSessionTime(NetProtocol.NetSessionTime sessionTime)
    {
        if (ReadOption("--mission-date") is null
            && MissionDate.TryFromPacked(sessionTime.MissionDatePacked, out MissionDate netMissionDate))
        {
            AirfieldCatalog filtered = Airfield.LoadCatalog().FilterForDate(netMissionDate);
            AirfieldPlacementSpec[] resolved = filtered.ResolveAll(
                _map.Meta.Origin.Easting, _map.Meta.Origin.Northing);
            Airfield.RegisterCatalog(resolved, filtered);
        }

        if (ReadOption("--time-of-day") is not null)
        {
            return;
        }

        if (sessionTime.HasTimeOfDay)
        {
            _timeOfDayUtcHours = sessionTime.UtcHours;
            _monthDay = sessionTime.DayOfYear;
            _weatherVisual?.SetCelestialTime(_timeOfDayUtcHours, _monthDay);
        }

        GD.Print(FormattableString.Invariant(
            $"[mp] session-time: hasTime={sessionTime.HasTimeOfDay} utc={sessionTime.UtcHours:F4} day={sessionTime.DayOfYear} date={sessionTime.MissionDatePacked}"));
    }

    private void ApplyReceivedWeather(WeatherPreset preset, ulong sessionSeed, bool isRegionalMap)
    {
        _weatherPreset = preset;
        _weatherSessionSeed = sessionSeed;
        _weatherReceived = true;
        _structureDamageFx?.SetWind(
            _weatherPreset.SurfaceWindSpeedMs, _weatherPreset.SurfaceWindDirectionDeg);

        // If the predicted simulator already exists (weather arrived just after the
        // welcome), re-seed its gust stream so it matches the server's copy from here on.
        if (_localSim is not null)
        {
            _localSim.SetTurbulenceSeed(
                WeatherSeed.DeriveAircraftSeed(_weatherSessionSeed, _localId));
        }

        string visibility = _weatherPreset.VisibilityKm is double v ? $"{v:0} km" : "alt";
        string prefix = isRegionalMap ? "[mp] weather-map" : "[mp] weather";
        GD.Print($"{prefix}: {_weatherPreset.Name} "
            + $"wind={_weatherPreset.SurfaceWindSpeedMs * 3.6:F0} km/h "
            + $"from {_weatherPreset.SurfaceWindDirectionDeg:F0} deg "
            + $"turbulence={_weatherPreset.SurfaceTurbulence:F2} "
            + $"visibility={visibility}"
            + (_weatherPreset.Regions.Count > 0 ? $" regions={_weatherPreset.Regions.Count}" : ""));

        // Apply the received visibility to the far terrain / haze now (spec 0015) so the
        // client logs the same [view] line as the single-player client. The local
        // simulator may not exist yet (weather can precede the welcome); the periodic
        // tick then applies it once it does. The headless client has no world.
        if (_localSim is not null && _viewRange is not null)
        {
            _weatherVisual?.Update(
                _weatherPreset, _localSim, _ground, _map.Meta.Origin, _localGlobe,
                _weatherSessionSeed, _tick * PhysicsDt, 0.0, _camera,
                _cameraMode == CameraMode.Cockpit, _playerVisual.CanopyOpenFraction, force: true);
            _viewRange.UpdateViewRange(force: true);
            _weatherVisual?.Update(
                _weatherPreset, _localSim, _ground, _map.Meta.Origin, _localGlobe,
                _weatherSessionSeed, _tick * PhysicsDt, 0.0, _camera,
                _cameraMode == CameraMode.Cockpit, _playerVisual.CanopyOpenFraction, force: true);
        }
        if (_clouds is not null && _renderOrigin.Globe is { } weatherGlobe)
        {
            _clouds.SetWeather(
                _weatherPreset, weatherGlobe,
                _viewRange?.OuterMeters ?? TerrainWorld.DefaultViewRangeMeters);
        }
    }

    private void OnWelcome(byte playerId, NetPlayerState state)
    {
        _localId = playerId;
        _hasWelcome = true;
        byte type = (byte)System.Math.Clamp((int)state.AircraftType, 0, _definitions.Length - 1);
        _definition = _definitions[type];
        string loadoutName = _globe ? _client!.GlobeLoadout : _loadoutName;
        _loadout = StoreCatalog.Find(_definition.Id, loadoutName);
        if (_globe && loadoutName.Length > 0 && _loadout is null)
        {
            GD.PushError($"Server loadout '{loadoutName}' is not installed for {_definition.Id}.");
            GetTree().Quit(2);
            return;
        }
        _storeHud.Build(_loadout);

        var localState = new AircraftState
        {
            Position = _renderOrigin.Globe?.GridAt(GlobeGeodesy.FromEcef(state.Position)) ?? state.Position,
            VelocityEnu = state.Velocity,
            Orientation = state.Orientation,
            AngularVelocityBody = state.AngularVelocity,
            MassKg = _definition.MassKg,
            FuelKg = _definition.FuelMassKg,
        };

        if (_globe)
        {
            _localGlobe = new GlobeFlight(_map.Meta.Origin, _ground, localState, _definition, airborne: true);
            _localGlobe.SetNetworkPose(localState, state.Position, state.Velocity, state.Orientation);
        }
        _localSim = new AircraftSimulator(_definition, localState, _localGlobe ?? _ground,
            _weatherReceived
                ? WeatherSeed.DeriveAircraftSeed(_weatherSessionSeed, playerId)
                : 0xC0FFEE1234UL,
            SimBridge.ObstaclesFor(_obstacles, _localGlobe),
            loadout: _loadout, storeCatalogue: StoreCatalog.Catalogue,
            ammoCatalogue: AmmoCatalog.Catalogue)
        {
            AllowIrreversibleStructuralFailure = false,
        };
        if (_globe)
            _netEngineDamage = new double[_localSim.EngineCount];
        _localSim.Health = state.Health;
        _localSim.Damage.SetComponents(
            state.EngineDamage / 255.0,
            state.ControlDamage / 255.0,
            state.FuelDamage / 255.0);
        _localSim.Damage.SetFire(state.Fire / 255.0);
        if (_weatherReceived && _viewRange is not null)
        {
            // Weather arrived before the welcome: apply the range now that the local
            // simulator exists (spec 0015). The headless client has no world.
            _weatherVisual?.ResetCameraVelocity();
            _weatherVisual?.Update(
                _weatherPreset, _localSim, _ground, _map.Meta.Origin, _localGlobe,
                _weatherSessionSeed, _tick * PhysicsDt, 0.0, _camera,
                _cameraMode == CameraMode.Cockpit, _playerVisual.CanopyOpenFraction, force: true);
            _viewRange.UpdateViewRange(force: true);
            _weatherVisual?.Update(
                _weatherPreset, _localSim, _ground, _map.Meta.Origin, _localGlobe,
                _weatherSessionSeed, _tick * PhysicsDt, 0.0, _camera,
                _cameraMode == CameraMode.Cockpit, _playerVisual.CanopyOpenFraction, force: true);
            if (_renderOrigin.Globe is { } welcomeGlobe)
            {
                _clouds?.UpdateGlobe(
                    welcomeGlobe, _renderOrigin.East, _renderOrigin.North, _viewRange.OuterMeters);
            }
        }
        if (!_headlessClient)
        {
            _audio.Configure(_definition, HasFlag("--legacy-engine-audio"), HasFlag("--engine-roar-off"));
            _enginePanel?.Bind(_definition);
            _telemetryGraphPanel?.Reset();
            _graphMaxFrameMs = 0.0;
            _graphLastFrameMs = 0.0;
            _graphPrevGcPause = GC.GetTotalPauseDuration();
            _playerVisual.Visible = true;
            _storeVisual = new StoreVisual();
            _storeVisual.Build(_loadout, StoreCatalog.Catalogue, _definition.Id);
            AddChild(_storeVisual);
            UpdateRenderOrigin(force: true);
            _playerVisual.GlobalTransform = LocalTransform();
            if (!_globe)
                _combat.Bind(_localSim);
            _terrain.Prewarm(SimBridge.ToGodot(localState.Position));
            _osm.SetFocus(
                localState.Position.X, localState.Position.Y, immediate: true);
            _structures?.SetFocus(
                localState.Position.X, localState.Position.Y, immediate: true);
            _structureDamageFx?.SetFocus(
                localState.Position.X, localState.Position.Y);
            _camera.GlobalPosition = _playerVisual.GlobalPosition
                + new Vector3(0, 12, 40);
            _snapCamera = true;
        }
        if (_headlessClient && _globe)
            UpdateRenderOrigin(force: true);
        if (_globe)
            _renderOrigin.Epoch = 0;
        _initialOriginNorth = _renderOrigin.North;

        GD.Print($"[mp] welcome: player {playerId} at {state.Position}");

        _snapshotHistory.Clear();
        _lastSnapshotTick = 0;

        if (_pendingSnapshotPacket is not null)
        {
            byte[] pending = _pendingSnapshotPacket;
            _pendingSnapshotPacket = null;
            OnSnapshotPacket(pending);
        }

    }

    private void OnSnapshotPacket(byte[] packet)
    {
        if (!_hasWelcome || _localSim is null)
        {
            _pendingSnapshotPacket = packet;
            return;
        }

        if (packet.Length == 0)
        {
            return;
        }

        byte[] wire = packet;
        if (_globe && !GlobeNetProtocol.TryUnwrap(wire, out packet))
        {
            _droppedSnapshotCount++;
            return;
        }

        void Accept(NetSnapshot snapshot, bool delta)
        {
            if (_globe)
            {
                if (snapshot.SelfId != _localId || _snapshotCount > 0 && snapshot.Tick <= _lastSnapshotTick)
                    return;
                NetGlobeEntity[] entities = GlobeNetProtocol.ReadEntities(wire, packet.Length, snapshot.Anchor);
                if (Array.Exists(entities, e => e.Owner != _localId && e.Kind == NetGlobeEntityKind.Round))
                    _combatSnapshots++;
                if (Array.Exists(entities, e => e.Kind == NetGlobeEntityKind.Store))
                    _storeSnapshots++;
                _combat?.SetNetEntities(entities, _localId);
            }
            if (delta)
                _deltaSnapshotCount++;
            else
                _fullSnapshotCount++;
            ApplySnapshot(snapshot);
        }

        if (packet[0] is NetProtocol.TypeSnapshot or NetProtocol.TypeSnapshotMulti)
        {
            if (NetProtocol.TryDecodeSnapshot(packet, out NetSnapshot full))
                Accept(full, delta: false);

            return;
        }

        if (packet[0] is not (NetProtocol.TypeSnapshotDelta or NetProtocol.TypeSnapshotDeltaMulti)
            || !NetProtocol.TryReadDeltaBaseline(packet, out uint baselineTick)
            || !_snapshotHistory.TryGetValue(baselineTick, out NetSnapshot? baseline))
        {
            // The acked baseline is gone; drop it and wait for the next keyframe.
            _droppedSnapshotCount++;
            return;
        }

        if (NetProtocol.TryDecodeSnapshotDelta(packet, baseline, out NetSnapshot delta))
            Accept(delta, delta: true);
        else
        {
            _droppedSnapshotCount++;
        }
    }

    private void ApplySnapshot(NetSnapshot snapshot)
    {
        _snapshotCount++;
        _lastSnapshotTick = snapshot.Tick;
        _snapshotHistory[snapshot.Tick] = snapshot;
        if (_snapshotHistory.Count > 90)
        {
            var stale = new List<uint>();
            uint oldest = snapshot.Tick > 90 ? snapshot.Tick - 90 : 0;
            foreach (uint tick in _snapshotHistory.Keys)
            {
                if (tick < oldest)
                {
                    stale.Add(tick);
                }
            }

            foreach (uint tick in stale)
            {
                _snapshotHistory.Remove(tick);
            }
        }

        double now = Time.GetTicksMsec() / 1000.0;
        foreach (NetPlayerState state in snapshot.Players)
        {
            if (state.PlayerId == _localId)
            {
                ReconcileLocal(state);
            }
            else if (!_headlessClient || _globe)
            {
                UpdateRemote(snapshot.Tick, now, state);
            }
        }

        if (!_headlessClient)
        {
            UpdateHud();
        }
    }

    private void ReconcileLocal(NetPlayerState server)
    {
        if (_localSim is null)
        {
            return;
        }

        AircraftState state = _localSim.State;
        if (_localGlobe is { } globe)
        {
            double blend = (server.Position - globe.PositionEcef).Length > 30.0 ? 1 : 0.25;
            globe.SetNetworkPose(state, Lerp(globe.PositionEcef, server.Position, blend),
                Lerp(globe.VelocityEcef, server.Velocity, blend),
                Quat.Nlerp(globe.OrientationEcef, server.Orientation, blend));
            state.AngularVelocityBody = Lerp(state.AngularVelocityBody, server.AngularVelocity, blend);
            _serverDamage |= server.Health < _definition.StructuralHealth - 1;
        }
        else if ((server.Position - state.Position).Length > 30.0)
        {
            state.Position = server.Position;
            state.VelocityEnu = server.Velocity;
            state.Orientation = server.Orientation;
            state.AngularVelocityBody = server.AngularVelocity;
        }
        else
        {
            const double blend = 0.25;
            state.Position = Lerp(state.Position, server.Position, blend);
            state.VelocityEnu = Lerp(state.VelocityEnu, server.Velocity, blend);
            state.Orientation = Quat.Nlerp(state.Orientation, server.Orientation, blend);
            state.AngularVelocityBody = Lerp(
                state.AngularVelocityBody, server.AngularVelocity, blend);
        }

        _localSim.Health = server.Health;
        _localSim.Damage.SetComponents(
            server.EngineDamage / 255.0,
            server.ControlDamage / 255.0,
            server.FuelDamage / 255.0);
        _localSim.Damage.SetFire(server.Fire / 255.0);
        if (_globe && server.EngineDamagePerEngine.Length == _netEngineDamage.Length)
        {
            for (int i = 0; i < _netEngineDamage.Length; i++)
                _netEngineDamage[i] = server.EngineDamagePerEngine[i] / 255.0;
            _localSim.Damage.SetEngineComponents(_netEngineDamage);
        }
    }

    private void UpdateRemote(uint serverTick, double now, NetPlayerState state)
    {
        if (!_remotes.TryGetValue(state.PlayerId, out RemotePlayer? remote))
        {
            // Defer the visual: queue the type for the warm-up (ProcessWarmQueue builds it
            // on a later frame), so the first-appearance frame is not the warm.
            AircraftDefinition remoteDef = _definitions[
                System.Math.Clamp((int)state.AircraftType, 0, _definitions.Length - 1)];
            remote = new RemotePlayer
            {
                AircraftType = state.AircraftType,
                MaxHealth = remoteDef.StructuralHealth,
                AirframeDamage = new AirframeDamageState(remoteDef.EngineCount),
            };
            _remotes[state.PlayerId] = remote;
            string typeName = RemoteTypeName(state.AircraftType);
            if (!AircraftVisual.IsWarmed(typeName) && !_pendingWarmTypes.Contains(typeName))
            {
                _pendingWarmTypes.Add(typeName);
            }

            GD.Print($"[mp] remote player {state.PlayerId} appeared " +
                     $"(type {state.AircraftType})");
        }

        remote.LastSeen = now;
        remote.HasState = true;
        remote.Current = state;
        NetworkClient.PushRemotePoseSample(ref remote.Interpolator, serverTick, now, state);

        if (_localSim is not null && !_remoteTargets.ContainsKey(state.PlayerId))
        {
            var target = new DamageTarget
            {
                Position = state.Position,
                Radius = 8.0,
                MaxHealth = remote.MaxHealth,
                Health = remote.MaxHealth,
                Static = false,
            };
            _remoteTargets[state.PlayerId] = target;
            _localSim.AddTarget(target);
        }
    }

    /// <summary>
    /// Builds the visual for any remote whose type is already warmed (from an earlier
    /// frame), then warms one still-pending type inside the shared stream budget. The
    /// warm and the visual build are on different frames, so the first-appearance frame
    /// is a cache hit, not the warm.
    /// </summary>
    private void ProcessWarmQueue()
    {
        foreach (RemotePlayer remote in _remotes.Values)
        {
            if (remote.Visual is null
                && AircraftVisual.IsWarmed(RemoteTypeName(remote.AircraftType)))
            {
                CreateRemoteVisual(remote, remote.AircraftType);
                break; // one visual per frame (each is a cache-hit Build, ~10 ms)
            }
        }

        if (_pendingWarmTypes.Count > 0 && StreamBudget.RemainingMilliseconds > 0.0)
        {
            string type = _pendingWarmTypes[0];
            _pendingWarmTypes.RemoveAt(0);
            AircraftVisual.Warm(type);
            GD.Print($"[warmup] mp warmed type={type}");
        }
    }

    private void CreateRemoteVisual(RemotePlayer remote, byte aircraftType)
    {
        var visual = new AircraftVisual();
        visual.Build(RemoteTypeName(aircraftType),
            aircraftType == 1
                ? new Color(0.42f, 0.44f, 0.42f)
                : new Color(0.20f, 0.27f, 0.17f));
        AddChild(visual);
        var smoke = new DamageSmoke();
        visual.GetSmokeAnchor().AddChild(smoke);
        smoke.Build();
        remote.Visual = visual;
        remote.Smoke = smoke;
    }

    private string RemoteTypeName(byte aircraftType) =>
        _definitions[Math.Clamp((int)aircraftType, 0, _definitions.Length - 1)].Id;

    private void RemoveStaleRemotes()
    {
        double now = Time.GetTicksMsec() / 1000.0;
        var stale = new List<byte>();
        foreach ((byte id, RemotePlayer remote) in _remotes)
        {
            if (now - remote.LastSeen > 5.0)
            {
                stale.Add(id);
            }
        }

        foreach (byte id in stale)
        {
            RemotePlayer remote = _remotes[id];
            if (remote.Visual is not null)
            {
                RemoveChild(remote.Visual);
                remote.Visual.QueueFree();
            }

            _remotes.Remove(id);
            if (_remoteTargets.TryGetValue(id, out DamageTarget? target))
            {
                target.Health = 0.0;
            }
        }
    }

    private void OnAirframeDamage(NetProtocol.NetAirframeDamage frame)
    {
        if (_localSim is not null && frame.PlayerId == _localId)
        {
            frame.ApplyTo(_localSim.AirframeDamage);
            return;
        }

        if (_remotes.TryGetValue(frame.PlayerId, out RemotePlayer? remote))
        {
            remote.AirframeDamage ??= new AirframeDamageState(
                _definitions[Math.Clamp((int)remote.AircraftType, 0, _definitions.Length - 1)].EngineCount);
            frame.ApplyTo(remote.AirframeDamage);
            remote.LastDamageRevision = frame.Revision;
        }
    }

    private void UpdateRemotes(double delta)
    {
        double now = RemotePoseClockSeconds();

        foreach (RemotePlayer remote in _remotes.Values)
        {
            // The visual is built on a later frame than the first snapshot (ProcessWarmQueue).
            AircraftVisual? visual = remote.Visual;
            DamageSmoke? smoke = remote.Smoke;
            if (!remote.HasState || !remote.Interpolator.HasSample || visual is null || smoke is null)
            {
                continue;
            }

            RemotePose pose = NetworkClient.EvaluateRemotePose(in remote.Interpolator, now);
            Vec3 position = pose.Position;
            Quat orientation = pose.Orientation;
            if (_globeNetTest && remote.Interpolator.IsInterpolating(now))
                _interpolatedFrames++;
            double rpm = pose.Rpm;
            double flap = pose.Flap;
            double gear = pose.Gear;

            visual.GlobalTransform = _renderOrigin.Globe?.EcefTransform(orientation, position)
                ?? SimBridge.ToGodot(orientation, position, _renderOrigin);
            visual.UpdateExternal(rpm, flap, gear, delta);
            if (_renderOrigin.Globe is null && remote.AirframeDamage is not null)
            {
                visual.UpdateRemoteAirframeDamage(
                    remote.AirframeDamage, position, orientation, remote.Current.Velocity, delta);
            }
            if (_fleetContrails is not null && _definitions.Length > 0)
            {
                AircraftDefinition remoteDef = _definitions[Math.Clamp((int)remote.AircraftType, 0, _definitions.Length - 1)];
                double speedMs = remote.Current.Velocity.Length;
                _fleetContrails.UpdateRemoteAircraft(
                    remoteDef, position, orientation, speedMs, rpm, onGround: false, visual, _renderOrigin);
            }
            if (_renderOrigin.Globe is null)
            {
                visual.UpdateGroundContact(_ground, _renderOrigin, position, gear);
            }

            double healthFraction = remote.MaxHealth > 0.0
                ? remote.Current.Health / remote.MaxHealth
                : 1.0;
            double engine = remote.Current.EngineDamage / 255.0;
            double structural = 1.0 - healthFraction;
            double fire = remote.Current.Fire / 255.0;
            smoke.Update(
                System.Math.Max(System.Math.Max(engine * 1.1, structural * 0.8), fire),
                fire);
        }
    }

    private void BuildWorld()
    {
        float sunElevation = SkyAtmosphereModel.DefaultMiddayElevationDeg;
        if (ReadOption("--sun-elevation") is { } elevation
            && float.TryParse(elevation, CultureInfo.InvariantCulture, out float degrees)
            && degrees is >= -90.0f and <= 90.0f)
        {
            sunElevation = degrees;
        }

        if (ReadOption("--time-of-day") is { } timeOpt
            && double.TryParse(timeOpt, NumberStyles.Float, CultureInfo.InvariantCulture, out double hours)
            && double.IsFinite(hours) && hours >= 0.0 && hours <= 24.0)
        {
            _timeOfDayUtcHours = hours;
        }

        if (ReadOption("--month-day") is { } dayOpt
            && int.TryParse(dayOpt, NumberStyles.Integer, CultureInfo.InvariantCulture, out int day)
            && day is >= 1 and <= 365)
        {
            _monthDay = day;
        }

        bool useExactCelestial = _timeOfDayUtcHours.HasValue;
        SkyAtmosphereState atmosphere;
        Vector3 sunDir;
        Vector3 moonDir;
        float lightPitch;

        if (useExactCelestial)
        {
            CelestialBodyState celestial = CelestialEphemeris.Evaluate(
                _timeOfDayUtcHours!.Value,
                CelestialEphemeris.DefaultNormandyLatitudeDeg,
                CelestialEphemeris.DefaultNormandyLongitudeDeg,
                _monthDay);
            sunElevation = (float)celestial.SolarElevationDeg;
            atmosphere = SkyAtmosphereModel.Evaluate(in celestial);
            sunDir = new Vector3(
                (float)celestial.SunDirX, (float)celestial.SunDirY, (float)celestial.SunDirZ);
            moonDir = new Vector3(
                (float)celestial.MoonDirX, (float)celestial.MoonDirY, (float)celestial.MoonDirZ);
            lightPitch = SkyAtmosphereModel.DirectionalLightElevationDegrees(sunElevation);
        }
        else
        {
            atmosphere = SkyAtmosphereModel.Evaluate(sunElevation);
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
        Color skyTop = SkyAtmosphereApplier.ToColor(atmosphere.SkyTopColor);
        Color skyHorizon = SkyAtmosphereApplier.ToColor(atmosphere.SkyHorizonColor);
        Material skyMaterial = SkyAtmosphereApplier.CreateSkyMaterial(atmosphere, _globe);

        var environment = new Godot.Environment
        {
            BackgroundMode = Godot.Environment.BGMode.Sky,
            Sky = new Sky { SkyMaterial = skyMaterial },
            AmbientLightSource = Godot.Environment.AmbientSource.Sky,
            AmbientLightSkyContribution = atmosphere.AmbientSkyContribution,
            TonemapMode = Godot.Environment.ToneMapper.Aces,
            SsaoEnabled = true,
            GlowEnabled = true,
            GlowIntensity = 0.35f,
            FogEnabled = true,
            FogLightColor = SkyAtmosphereApplier.ToColor(atmosphere.FogLightColor),
            // Depth fog + aerial perspective (spec 0015), matching Main.BuildEnvironment:
            // clear near the aircraft, opaque at the altitude/weather outer range.
            // ViewRangeController moves the band once the weather message arrives.
            FogMode = Godot.Environment.FogModeEnum.Depth,
            FogDensity = 1.0f,
            FogAerialPerspective = 0.65f,
            FogSkyAffect = 0.30f,
            FogDepthCurve = 2.0f,
            FogDepthBegin =
                (float)(TerrainWorld.DefaultViewRangeMeters * 0.55),
            FogDepthEnd = (float)TerrainWorld.DefaultViewRangeMeters,
        };
        _environment = environment;
        var worldEnv = new WorldEnvironment { Environment = environment };
        if (!HasFlag("--no-clouds") && !HasFlag("--legacy-clouds"))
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
            LightColor = SkyAtmosphereApplier.ToColor(atmosphere.DirectionalLightColor),
            LightEnergy = atmosphere.DirectionalLightEnergy,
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
            SkyAtmosphereApplier.PublishCurrent(atmosphere, sunDir);
        }
        else
        {
            SkyAtmosphereApplier.PublishCurrent(
                atmosphere, sunDir, moonDir, atmosphere.MoonIllumination, 0.0f);
            if (_environment.Sky.SkyMaterial is ShaderMaterial)
            {
                SkyAtmosphereApplier.EnsureAndApplySkyMaterial(
                    _environment.Sky.SkyMaterial, atmosphere, _globe);
            }
        }

        SkyAtmosphereApplier.ApplyCelestialLights(
            _sun, _moon, atmosphere, sunDir, moonDir,
            useExactSunDirection: useExactCelestial,
            useExactMoonDirection: useExactCelestial);

        _worldRoot = new Node3D { Name = "WorldRoot" };
        AddChild(_worldRoot);
        _terrain = new TerrainWorld
        {
            Globe = _renderOrigin.Globe, GeographicTerrain = _geographic,
            GeographicCollision = _geographicCollision,
        };
        LoadingScreen.Step("Building the landscape");
        _terrain.Build(_map, _terrainDirectory, _patchManager, _waterMask);
        _terrain.SetRenderOrigin(_renderOrigin);
        if (_sun is not null)
        {
            _terrain.SetSkyAndSun(
                _sun.GlobalTransform.Basis.Z.Normalized(),
                SkyAtmosphereApplier.ToColor(atmosphere.SunDiscColor),
                atmosphere.DirectionalLightEnergy,
                skyTop, skyHorizon,
                SkyAtmosphereApplier.ToColor(atmosphere.SkySolarHorizonColor),
                SkyAtmosphereApplier.ToColor(atmosphere.SkyAntiSolarHorizonColor),
                SkyAtmosphereApplier.ToColor(atmosphere.FogLightColor),
                atmosphere.LowSunFactor * (1.0f - atmosphere.NightFactor),
                environment.FogSkyAffect);
        }
        _worldRoot.AddChild(_terrain);
        _structures = new StructureStreamer
        {
            Name = "Structures",
            Globe = _renderOrigin.Globe,
        };
        if (!HasFlag("--no-structures"))
        {
            _structures.Build(_map);
        }
        _worldRoot.AddChild(_structures);
        _structureDamageFx = new StructureDamageFx
        {
            Name = "StructureDamageFx",
            Globe = _renderOrigin.Globe,
        };
        _worldRoot.AddChild(_structureDamageFx);
        _structureDamageFx.SetMap(_map);
        _structureDamageFx.SetRenderOrigin(_renderOrigin);
        _osm = new OsmDetail
        {
            SkipBuildings = _structures.IsEnabled,
            SkipRoads = _structures.HasNetwork,
            SkipWoods = _globe,
            Globe = _renderOrigin.Globe,
        };
        LoadingScreen.Step("Laying roads and railways");
        _osm.Build(_map, _terrainOsmPath);
        _worldRoot.AddChild(_osm);
        AirfieldSurfaceProfile airfieldProfile = Airfield.LoadProfileLibrary().Resolve(
            _map.Meta.Id,
            ReadOption("--airfield-profile"),
            ReadOption("--airfield-surface"));
        var airfield = new Airfield();
        airfield.Build(_geographicCollision ?? _map, airfieldProfile, _terrain.GetAirfieldOrtho(), () => _weatherPreset);
        _worldRoot.AddChild(airfield);
        if (_renderOrigin.Globe is { } globe)
            airfield.ProjectRunway(globe);
        if (!HasFlag("--no-clouds") && _volumetricClouds is null)
        {
            _clouds = new Cloudscape();
            _clouds.Build(
                clouds: 180,
                tint: SkyAtmosphereApplier.ToColor(atmosphere.CloudTint, 0.90f),
                atmosphere: atmosphere,
                sunDirection: _sun?.GlobalTransform.Basis.Z.Normalized(),
                globe: _renderOrigin.Globe,
                weather: _weatherPreset,
                origin: _map.Meta.Origin);
            _worldRoot.AddChild(_clouds);
        }

        var rivers = new RiverNetwork { Globe = _renderOrigin.Globe };
        _worldRoot.AddChild(rivers);
        LoadingScreen.Step("Filling rivers and lakes");
        rivers.Build(_map, _riverData, _terrain.WaterMaterial);
        if (!_globe)
            _terrain.Prewarm(new Vector3(0.0f, (float)_map.HeightAt(0, 6000) + 1500.0f, -6000.0f));

        _noContrails = HasFlag("--no-contrails");
        _playerVisual = new AircraftVisual();
        _playerVisual.Build(_definition.Id,
            _localType == 1
            ? new Color(0.42f, 0.44f, 0.42f)
            : new Color(0.20f, 0.27f, 0.17f));
        _playerVisual.SetContrailsEnabled(!_noContrails);
        _playerVisual.Visible = false;
        AddChild(_playerVisual);

        _fleetContrails = new FleetContrailFx { Enabled = !_noContrails };
        _fleetContrails.Build();
        AddChild(_fleetContrails);
        _playerSmoke = new DamageSmoke();
        _playerVisual.GetSmokeAnchor().AddChild(_playerSmoke);
        _playerSmoke.Build();

        _audio = new EngineAudio();
        AddChild(_audio);
        _audio.Build(HasFlag("--profile-engine-audio"));

        _combat = new CombatVisual { Globe = _renderOrigin.Globe, RenderOrigin = _renderOrigin };
        _combat.Build();
        _worldRoot.AddChild(_combat);
        _combat.TopLevel = true;
        _combat.GlobalTransform = Transform3D.Identity;

        _camera = new Camera3D
        {
            Fov = 72.0f,
            Near = 1.0f,
            Far = MaxViewDistance,
        };
        AddChild(_camera);
        _camera.GlobalPosition = new Vector3(0.0f, 2000.0f, 3000.0f);
        _camera.LookAt(new Vector3(0.0f, 1400.0f, -3000.0f));
        _camera.MakeCurrent();

        _precipitation = new PrecipitationController { Name = "Precipitation" };
        AddChild(_precipitation);
        _precipitation.Build();
        _precipAudio = new PrecipitationAudio { Name = "PrecipitationAudio" };
        AddChild(_precipAudio);
        _precipAudio.Build();
        _weatherVisual = new WeatherVisualController(
            _environment, _sun, _terrain, null, _clouds,
            _precipitation, _precipAudio, _globe, _sunElevationDeg,
            moon: _moon,
            timeOfDayUtcHours: _timeOfDayUtcHours,
            dayOfYear: _monthDay,
            volumetricClouds: _volumetricClouds,
            renderOrigin: _renderOrigin,
            outerRangeProvider: () => _viewRange?.OuterMeters ?? TerrainWorld.DefaultViewRangeMeters,
            structures: _structures);

        _viewRange = new ViewRangeController(
            _environment, _camera, _terrain,
            () => _localSim is null
                ? double.NaN
                : _localSim.State.Position.Z
                    - _ground.HeightAt(
                        _localSim.State.Position.X, _localSim.State.Position.Y),
            () => _weatherPreset,
            sampleProvider: () => _weatherVisual?.LatestSample);
        ApplyGraphicsQuality();

        var layer = new CanvasLayer();
        AddChild(layer);
        _hud = new Label
        {
            Position = new Vector2(24.0f, 20.0f),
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
            Text = LocalizationService.Tr("hud.key_legend_mp"),
            MouseFilter = Control.MouseFilterEnum.Ignore,
        };
        _keyLegend.AddThemeFontSizeOverride("font_size", 11);
        _keyLegend.AddThemeColorOverride("font_color", new Color(0.82f, 0.86f, 0.82f, 0.92f));
        _keyLegend.AddThemeColorOverride("font_shadow_color", new Color(0.0f, 0.0f, 0.0f, 0.9f));
        _keyLegend.AddThemeConstantOverride("shadow_offset_x", 1);
        _keyLegend.AddThemeConstantOverride("shadow_offset_y", 1);
        layer.AddChild(_keyLegend);

        _compassPanel = new HudCompassPanel { Visible = false };
        layer.AddChild(_compassPanel);

        _enginePanel = new HudEnginePanel { Visible = false };
        layer.AddChild(_enginePanel);

        _telemetryGraphPanel = new HudTelemetryGraphPanel { Visible = false };
        layer.AddChild(_telemetryGraphPanel);

        _visualCaptionsPanel = new HudVisualCaptionsPanel { Visible = false };
        layer.AddChild(_visualCaptionsPanel);

        _crosshair = new Label
        {
            Text = "+",
            Position = new Vector2(784.0f, 432.0f),
            Size = new Vector2(32.0f, 32.0f),
            HorizontalAlignment = HorizontalAlignment.Center,
            VerticalAlignment = VerticalAlignment.Center,
        };
        _crosshair.AddThemeFontSizeOverride("font_size", 22);
        _crosshair.AddThemeColorOverride("font_color", new Color(1.0f, 0.85f, 0.4f, 0.9f));
        layer.AddChild(_crosshair);

        _message = new Label
        {
            Text = "",
            Position = new Vector2(480.0f, 500.0f),
            Size = new Vector2(640.0f, 44.0f),
            HorizontalAlignment = HorizontalAlignment.Center,
            Visible = false,
        };
        _message.AddThemeFontSizeOverride("font_size", 30);
        _message.AddThemeColorOverride("font_color", new Color(1.0f, 0.4f, 0.3f));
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

        BuildInGameMenu();
        SyncHeadTrackingConfig();
    }

    private void BuildInGameMenu()
    {
        _inGameMenu = new InGameMenu();
        AddChild(_inGameMenu);
        _inGameMenu.Configure(
            InGameMenu.MenuKind.Multiplayer,
            ResumeNoOp,
            ResumeNoOp,
            LeaveServer,
            BackToMainMenu,
            ExitGame);
        _inGameMenu.Opened += OnInGameMenuOpened;
        _inGameMenu.Continued += OnInGameMenuContinued;
        _inGameMenu.SettingsChanged += OnInGameSettingsChanged;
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
            _message.AddThemeColorOverride("font_color", UiAccessibility.ToColor(palette.Danger));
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

        _compassPanel?.ApplyAccessibility(GameSettings.ColorVision, GameSettings.HudHighContrast);
        _enginePanel?.ApplyAccessibility(GameSettings.ColorVision, GameSettings.HudHighContrast);
        _telemetryGraphPanel?.ApplyAccessibility(GameSettings.ColorVision, GameSettings.HudHighContrast);
    }

    private void ApplyGraphicsQuality()
    {
        GraphicsQualityApplier.Apply(
            _environment,
            GetViewport(),
            _sun,
            GameSettings.GraphicsQuality,
            clouds: _clouds,
            moon: _moon,
            structures: _structures);
    }

    private void OnInGameSettingsChanged()
    {
        if (_keyLegend is not null)
        {
            _keyLegend.Text = LocalizationService.Tr("hud.key_legend_mp");
        }

        ApplyGraphicsQuality();
        ApplyHudAccessibilityStyle();
        SyncHeadTrackingConfig();
        if (!GameSettings.CockpitCameraShakeEnabled)
        {
            _cockpitViewStabilizer.Reset();
        }
        if (_localSim is not null)
        {
            Vector2 viewport = GetViewport().GetVisibleRect().Size;
            _compassPanel?.RefreshPresentation(
                GameSettings.HudScale, viewport, GameSettings.ColorVision, GameSettings.HudHighContrast);
            _enginePanel?.SyncFrom(
                _localSim, in _lastAppliedControls, GameSettings.HudScale, viewport,
                GameSettings.ColorVision, GameSettings.HudHighContrast);
            _telemetryGraphPanel?.RefreshPresentation(
                GameSettings.HudScale, viewport, GameSettings.ColorVision, GameSettings.HudHighContrast);
            _visualCaptionsPanel?.RefreshPresentation(
                GameSettings.HudScale, GameSettings.UiTextScale, viewport,
                GameSettings.ColorVision, GameSettings.HudHighContrast);
        }
    }

    private static void ResumeNoOp()
    {
    }

    private void OnInGameMenuOpened()
    {
        _heldControls = _lastControls;
        _menuOpenedTick = _tick;
        if (_compassPanel is not null)
        {
            _compassPanel.Visible = false;
        }
        if (_enginePanel is not null)
        {
            _enginePanel.Visible = false;
        }
        if (_telemetryGraphPanel is not null)
        {
            _telemetryGraphPanel.Visible = false;
        }
        if (_visualCaptionsPanel is not null)
        {
            _visualCaptionsPanel.Visible = false;
        }
        Input.MouseMode = Input.MouseModeEnum.Visible;
        GD.Print($"[menu] multiplayer opened paused={GetTree().Paused} " +
                 "controlsHeld=True");
    }

    private void OnInGameMenuContinued()
    {
        Input.MouseMode = Input.MouseModeEnum.Captured;
        GD.Print($"[menu] multiplayer closed ticksAdvanced={_tick - _menuOpenedTick}");
    }

    private void LeaveServer()
    {
        _client?.Disconnect();
        LoadingScreen.Go("res://scenes/Launcher.tscn", "Leaving the server");
    }

    private void BackToMainMenu()
    {
        _client?.Disconnect();
        LoadingScreen.Go("res://scenes/Launcher.tscn", "Leaving the server");
    }

    private void ExitGame()
    {
        _client?.Disconnect();
        GetTree().Quit();
    }

    private Controls ReadControls()
    {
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

        double targetPitch = StickResponse.ApplyExpo(pitch, GameSettings.StickExpo);
        double targetRoll = StickResponse.ApplyExpo(roll, GameSettings.StickExpo);
        double targetYaw = StickResponse.ApplyExpo(yaw, GameSettings.StickExpo);
        _elevator = StickResponse.FilterAxis(
            _elevator, targetPitch, PhysicsDt, StickResponse.DefaultElevatorTauSeconds);
        _aileron = StickResponse.FilterAxis(
            _aileron, targetRoll, PhysicsDt, StickResponse.DefaultAileronTauSeconds);
        _rudder = StickResponse.FilterAxis(
            _rudder, targetYaw, PhysicsDt, StickResponse.DefaultRudderTauSeconds);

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
            _throttle = Mathf.Clamp(_throttle + throttleDelta * 0.4 * PhysicsDt, 0.0, 1.0);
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
        _fire = FlightInput.Pressed(FlightAction.Fire)
            || HotasInput.Pressed(HotasButton.Fire)
            || Input.IsMouseButtonPressed(MouseButton.Left);

        // Store release/jettison (spec 0011 S5b). The server owns the release; the
        // client only sends the held state and renders the server's result.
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

        bool flapKey = FlightInput.Pressed(FlightAction.Flaps)
            || HotasInput.Pressed(HotasButton.Flaps);
        if (flapKey && !_prevFlap)
        {
            _flapTarget = _flapTarget > 0.5 ? 0.0 : 1.0;
        }

        _prevFlap = flapKey;

        bool gearKey = FlightInput.Pressed(FlightAction.Gear)
            || HotasInput.Pressed(HotasButton.Gear);
        if (gearKey && !_prevGear && _localSim is { Telemetry.OnGround: false })
        {
            _gearTarget = _gearTarget > 0.5 ? 0.0 : 1.0;
        }

        _prevGear = gearKey;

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
        if (cameraKey && !_prevCamera)
        {
            _cameraMode = _cameraMode switch
            {
                CameraMode.Chase => CameraMode.Cockpit,
                _ => CameraMode.Chase,
            };
        }

        _prevCamera = cameraKey;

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

        bool camF5Key = Input.IsPhysicalKeyPressed(Key.F5);
        if (camF5Key && !_prevCamF5Key)
        {
            _cameraMode = CameraMode.Top;
        }
        _prevCamF5Key = camF5Key;

        if ((!FlightInput.ConflictsWithFlightAction(FlightAction.LookCenter)
                && FlightInput.Pressed(FlightAction.LookCenter))
            || Input.IsPhysicalKeyPressed(Key.Home)
            || HotasInput.JustPressed(HotasButton.CameraCenter))
        {
            ResetView();
        }

        // Keep the local HUD remaining counts in step with the predicted release.
        if (_release && !_prevRelease)
        {
            _storeHud.ApplyRelease();
        }

        if (_jettison && !_prevJettison)
        {
            _storeHud.Clear();
        }

        _prevRelease = _release;
        _prevJettison = _jettison;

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

        return new Controls(
            Elevator: _elevator,
            Aileron: _aileron,
            Rudder: _rudder,
            Throttle: _throttle,
            Flaps: _flapTarget,
            GearDown: _gearTarget,
            Brake: _brake,
            BrakeLeft: _brakeLeft,
            BrakeRight: _brakeRight,
            Radiator: _radiator,
            TrimElevator: _trimElevator,
            TrimAileron: _trimAileron,
            TrimRudder: _trimRudder,
            Mixture: HotasInput.IsAxisAvailable(HotasAxis.Mixture)
                ? HotasInput.GetAxis(HotasAxis.Mixture) : _mixture,
            Fire: _fire,
            Extinguish: FlightInput.Pressed(FlightAction.Extinguish)
                || HotasInput.Pressed(HotasButton.Extinguish),
            Release: _release,
            Jettison: _jettison);
    }

    public override void _UnhandledInput(InputEvent @event)
    {
        if (_serverMode || _headlessClient || _inGameMenu is null)
        {
            return;
        }

        if (IsInGameMenuEvent(@event))
        {
            if (!_inGameMenu.IsOpen)
            {
                _inGameMenu.Open();
            }

            GetViewport().SetInputAsHandled();
            return;
        }

        if (@event is InputEventMouseButton button && button.Pressed)
        {
            if (button.ButtonIndex == MouseButton.WheelUp)
            {
                _chaseDistance = Mathf.Clamp(_chaseDistance - 2.0f, 8.0f, 90.0f);
                GetViewport().SetInputAsHandled();
            }
            else if (button.ButtonIndex == MouseButton.WheelDown)
            {
                _chaseDistance = Mathf.Clamp(_chaseDistance + 2.0f, 8.0f, 90.0f);
                GetViewport().SetInputAsHandled();
            }

            return;
        }

        if (@event is InputEventMouseMotion motion
            && Input.IsMouseButtonPressed(MouseButton.Right))
        {
            if (_cameraMode == CameraMode.Cockpit)
            {
                if (!_lockCockpitLook)
                {
                    _cockpitLook.ApplyMouseDelta(motion.Relative.X, motion.Relative.Y);
                }
            }
            else if (_cameraMode == CameraMode.Chase)
            {
                _chaseYaw = Mathf.Wrap(
                    _chaseYaw - motion.Relative.X * 0.004f, -Mathf.Pi, Mathf.Pi);
                _chasePitch = Mathf.Clamp(
                    _chasePitch + motion.Relative.Y * 0.15f, -12.0f, 85.0f);
            }

            GetViewport().SetInputAsHandled();
        }
    }

    private static bool IsInGameMenuEvent(InputEvent @event)
    {
        if (@event is InputEventKey key && key.Pressed && !key.Echo)
        {
            return key.Keycode == Key.Escape || key.PhysicalKeycode == Key.Escape;
        }

        return @event is InputEventJoypadButton button && button.Pressed
            && button.ButtonIndex == JoyButton.Start;
    }

    private void TickMenuTest(double delta)
    {
        if (!_menuTest || _menuTestClosed || _inGameMenu is null)
        {
            return;
        }

        _menuTestElapsed += delta;
        if (!_menuTestOpened && _menuTestElapsed >= 2.0)
        {
            _menuTestOpened = true;
            _inGameMenu.Open();
            if (_menuConfirmTest)
            {
                _inGameMenu.ShowConfirmationForScreenshot();
            }
        }
        else if (_menuTestOpened && _menuTestElapsed >= 3.0
                 && _screenshotPath is null)
        {
            _menuTestClosed = true;
            _inGameMenu.Continue();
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

        if (!_lockCockpitLook || _cameraMode != CameraMode.Cockpit)
        {
            _cockpitLook.Reset(
                _cameraMode == CameraMode.Cockpit
                    ? CockpitLookModel.DefaultCockpitPitchRadians
                    : 0.0);
        }
        _chaseYaw = 0.0f;
        _chasePitch = 15.0f;
        _chaseDistance = 30.0f;
    }

    private bool IsHeadTrackingBypassed() =>
        _serverMode
        || _headlessClient
        || _lockCockpitLook
        || _netTestRemaining > 0.0
        || _globeNetTest
        || _destructionNetTest;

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
        if (_cameraMode == CameraMode.Cockpit)
        {
            if (_lockCockpitLook)
            {
                return;
            }
            _cockpitLook.ApplyPanInput(yaw, pitch, PhysicsDt);
        }
        else if (_cameraMode == CameraMode.Chase)
        {
            _chaseYaw = Mathf.Wrap(
                _chaseYaw + (float)(yaw * 1.5 * PhysicsDt), -Mathf.Pi, Mathf.Pi);
            _chasePitch = Mathf.Clamp(
                _chasePitch + (float)(pitch * 40.0 * PhysicsDt), -12.0f, 85.0f);
        }
    }

    /// <summary>
    /// Rebases the render frame on a 4 km crossing; see Main.UpdateRenderOrigin.
    /// </summary>
    private void UpdateRenderOrigin(bool force = false)
    {
        if (_localSim is null)
        {
            return;
        }

        double oldEast = _renderOrigin.East;
        double oldNorth = _renderOrigin.North;
        bool changed = _renderOrigin.Update(
            _localSim.State.Position.X, _localSim.State.Position.Y);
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
            _snapCamera = true;
        }
        _terrain?.SetRenderOrigin(_renderOrigin);

        if (!_globe && changed && _camera is not null)
        {
            _camera.GlobalPosition += new Vector3(
                (float)(oldEast - _renderOrigin.East),
                0.0f,
                (float)(_renderOrigin.North - oldNorth));
        }
    }

    private void UpdateCamera(double delta)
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

        if (_localSim is null)
        {
            return;
        }

        bool showLegacyHud = _hasWelcome
            ? HudMessagePolicy.ShouldShowLegacyTelemetryText(_hudVisible, _debugHudTextVisible)
            : _hudVisible;
        _hud.Visible = showLegacyHud;
        if (_keyLegend is not null)
        {
            _keyLegend.Visible = _hudVisible;
        }
        _camera.Near = _cameraMode == CameraMode.Cockpit ? 0.05f : 1.0f;
        if (_cameraMode != _lastCameraMode)
        {
            _cockpitViewStabilizer.Reset();
            _lastCameraMode = _cameraMode;
        }
        bool cockpit = _cameraMode == CameraMode.Cockpit;
        _playerVisual.SetCockpitView(cockpit);
        bool heroCockpit = _playerVisual.HasActiveHeroCockpit;
        _crosshair.Visible = HudMessagePolicy.ShouldShowFallbackCrosshair(_hudVisible, cockpit, heroCockpit);
        if (_compassPanel is not null)
        {
            _compassPanel.Visible = _hasWelcome
                && HudMessagePolicy.ShouldShowCompassPanel(_hudVisible, _inGameMenu.IsOpen || GetTree().Paused);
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
        if (_enginePanel is not null)
        {
            bool inHeroCockpit = _cameraMode == CameraMode.Cockpit && heroCockpit;
            _enginePanel.Visible = _hasWelcome
                && HudMessagePolicy.ShouldShowEnginePanel(
                    _hudVisible, _enginePanelVisible, _inGameMenu.IsOpen || GetTree().Paused, inHeroCockpit);
        }
        if (_telemetryGraphPanel is not null)
        {
            bool showGraphs = _hasWelcome
                && HudMessagePolicy.ShouldShowTelemetryGraphs(
                    _hudVisible, _telemetryGraphsVisible, _inGameMenu.IsOpen || GetTree().Paused);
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
        }
        if (_visualCaptionsPanel is not null)
        {
            _visualCaptionsPanel.Visible = _hasWelcome
                && HudMessagePolicy.ShouldShowVisualCaptions(
                    _hudVisible, GameSettings.VisualCaptionsEnabled,
                    _inGameMenu.IsOpen || GetTree().Paused, _visualCaptionsPanel.ActiveCount);
        }

        Vector3 position = SimBridge.ToGodot(
            _viewPosition, _renderOrigin);
        var basis = SimBridge.ToGodot(_viewOrientation);
        if (_renderOrigin.Globe is { } mpGlobe)
        {
            basis = mpGlobe.Orientation(_viewPosition, basis);
        }
        Vector3 forward = -basis.Z;
        Vector3 up = basis.Y;

        if (_cameraMode == CameraMode.Top)
        {
            _camera.GlobalPosition = position + new Vector3(0.0f, 700.0f, 0.0f);
            _camera.LookAt(position, new Vector3(0.0f, 0.0f, -1.0f));
            return;
        }

        if (_cameraMode == CameraMode.Cockpit)
        {
            // Same eye table as single player (Main.UpdateCamera).
            (float eyeX, float eyeY, float eyeZ) =
                SpitfireCockpitMotionModel.GetPilotEyeDatum(_localSim.Definition.Id, heroCockpit);
            Vector3 eye = position + basis * new Vector3(eyeX, eyeY, eyeZ);
            HeadTrackingPose headPose = default;
            if (GameSettings.HeadTrackingEnabled && !IsHeadTrackingBypassed())
            {
                _headTrackingReceiver.DrainInto(_headTrackingModel);
                headPose = _headTrackingModel.Evaluate(
                    OpenTrackUdpReceiver.GetTimestampSeconds(),
                    CockpitHeadBox.ForAircraftId(_localSim.Definition.Id),
                    GameSettings.HeadTrackingTranslationEnabled,
                    GameSettings.HeadTrackingRollEnabled);
            }

            if (headPose.IsActive)
            {
                eye += basis.X * (float)headPose.OffsetXM
                    + basis.Y * (float)headPose.OffsetYM
                    + basis.Z * (float)headPose.OffsetZM;
            }

            const bool stabilizeView = false;
            _cockpitViewStabilizer.Reset();
            Quat viewOrientation = _cockpitViewStabilizer.Step(
                _viewOrientation, delta, stabilizeView);
            Basis viewBasis = basis;
            if (stabilizeView && _renderOrigin.Globe is { } viewGlobe)
            {
                viewBasis = viewGlobe.Orientation(_viewPosition, viewBasis);
            }

            float cockpitYawRad = headPose.IsActive ? (float)headPose.YawRad : (float)_cockpitLook.YawRadians;
            float cockpitPitchRad = headPose.IsActive ? (float)headPose.PitchRad : (float)_cockpitLook.PitchRadians;
            Basis look = viewBasis.Rotated(viewBasis.Y, cockpitYawRad);
            look = look.Rotated(look.X, cockpitPitchRad);
            if (headPose.IsActive && headPose.RollRad != 0.0)
            {
                look = look.Rotated(look.Z, (float)headPose.RollRad);
            }
            // Armoured windscreen periscope lift (shared with single player; see ArmoredWindscreenView).
            Basis toLocal = basis.Transposed();
            Vector3 glassOffset = _armoredWindscreenView.Evaluate(
                _playerVisual, _localSim.Definition.Id, toLocal * (eye - position), toLocal * -look.Z);
            eye += basis * glassOffset;
            _playerVisual.SetCockpitPanelOffset(glassOffset);
            _camera.GlobalTransform = new Transform3D(look, eye);
            return;
        }

        float pitchRad = Mathf.DegToRad(_chasePitch);
        Vector3 backDir = basis.Z.Rotated(Vector3.Up, _chaseYaw).Normalized();
        Vector3 desired = position
            + backDir * (_chaseDistance * Mathf.Cos(pitchRad))
            + up * (_chaseDistance * Mathf.Sin(pitchRad));
        double ground = _map.HeightAt(
            _renderOrigin.AbsoluteEast(desired.X),
            _renderOrigin.AbsoluteNorth(desired.Z));
        desired.Y = Mathf.Max(desired.Y, (float)ground + 3.0f);
        float smoothing = 1.0f - Mathf.Exp(-6.0f * (float)delta);
        Vector3 smoothed = _snapCamera
            ? desired
            : _camera.GlobalPosition.Lerp(desired, smoothing);
        _snapCamera = false;
        double smoothedGround = _map.HeightAt(
            _renderOrigin.AbsoluteEast(smoothed.X),
            _renderOrigin.AbsoluteNorth(smoothed.Z));
        smoothed.Y = Mathf.Max(smoothed.Y, (float)smoothedGround + 2.0f);
        _camera.GlobalPosition = smoothed;
        _camera.LookAt(position + forward * 8.0f, up);
    }

    private void UpdateHud()
    {
        _hudText.Clear();
        _hudText.Append("Iron Skies — Multiplayer\n");
        _hudText.Append("Theatre   ").Append(_map.Meta.Name).Append('\n');

        if (_client is null || !_client.Connected)
        {
            if (_compassPanel is not null)
            {
                _compassPanel.Visible = false;
            }
            if (_enginePanel is not null)
            {
                _enginePanel.Visible = false;
            }
            if (_telemetryGraphPanel is not null)
            {
                _telemetryGraphPanel.Visible = false;
            }
            if (_visualCaptionsPanel is not null)
            {
                _visualCaptionsPanel.Visible = false;
            }
            _hudText.Append("Connecting to ").Append(_serverAddress).Append(':').Append(_port).Append("\n\n");
            _hudText.Append(
                "W/S throttle   arrows pitch/roll   A/D rudder   Space fire   C view   X extinguish");
            _hud.Text = _hudText.ToString();
            return;
        }

        if (!_hasWelcome || _localSim is null)
        {
            if (_compassPanel is not null)
            {
                _compassPanel.Visible = false;
            }
            if (_enginePanel is not null)
            {
                _enginePanel.Visible = false;
            }
            if (_telemetryGraphPanel is not null)
            {
                _telemetryGraphPanel.Visible = false;
            }
            if (_visualCaptionsPanel is not null)
            {
                _visualCaptionsPanel.Visible = false;
            }
            _hudText.Append("Connected; waiting for spawn...\n");
            _hud.Text = _hudText.ToString();
            return;
        }

        if (_hud.Visible)
        {
            _hudText.Append("Player ").Append((int)_localId)
                .Append("   Snapshots ").Append(_snapshotCount)
                .Append("   Players ").Append(_remotes.Count + 1)
                .Append("   Stick ").Append(HotasInput.Summary()).Append('\n');
            _hudText.Append("Speed     ").Append((_localSim.Telemetry.SpeedMs * 1.94384).ToString("F0"))
                .Append(" kt   Altitude ").Append((_localSim.State.AltitudeMeters * 3.28084).ToString("F0"))
                .Append(" ft\n");
            _hudText.Append("Health    ").Append(_localSim.Health.ToString("F0")).Append("   ")
                .Append(_localSim.Telemetry.OnGround ? "ON GROUND" : "AIRBORNE").Append('\n');
            _hudText.Append("Trim      E ")
                .Append(FormatTrim(_localSim.Definition.Trim.Elevator, _trimElevator))
                .Append("  A ")
                .Append(FormatTrim(_localSim.Definition.Trim.Aileron, _trimAileron))
                .Append("  R ")
                .Append(FormatTrim(_localSim.Definition.Trim.Rudder, _trimRudder))
                .Append('\n');
            _storeHud.AppendTo(_hudText);

            DamageModel damage = _localSim.Damage;
            if (damage.EnginePowerScale < 0.99 || damage.ControlScale < 0.99
                || damage.FuelLeakKgPerSecond > 0.0)
            {
                _hudText.Append("Damage    Engine ")
                    .Append((damage.EnginePowerScale * 100.0).ToString("F0"))
                    .Append("%   Controls ")
                    .Append((damage.ControlScale * 100.0).ToString("F0")).Append('%');
                if (damage.FuelLeakKgPerSecond > 0.0)
                {
                    _hudText.Append("   Fuel leak ")
                        .Append(damage.FuelLeakKgPerSecond.ToString("F1")).Append(" kg/s");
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

            foreach (RemotePlayer remote in _remotes.Values)
            {
                _hudText.Append("Bandit ").Append((int)remote.Current.PlayerId)
                    .Append(": ").Append(remote.Current.Health.ToString("F0")).Append("   ");
            }

            _hud.Text = _hudText.ToString();
        }

        Vector2 viewport = GetViewport().GetVisibleRect().Size;
        if (_compassPanel is not null)
        {
            double mpHeadingDeg = _localGlobe is { } mpGlobe
                ? HudCompassModel.WrapDegrees(mpGlobe.TrueHeading / GlobeGeodesy.Degrees)
                : HudCompassModel.HeadingDegreesFromEnuOrientation(_localSim.State.Orientation);
            double? mpHomeBearingDeg = _localGlobe is null
                ? HudCompassModel.HomeBearingDegreesFromEnu(
                    _localSim.State.Position, Airfield.East, Airfield.North)
                : null;
            _compassPanel.SyncFrom(
                mpHeadingDeg,
                mpHomeBearingDeg,
                GameSettings.HudScale,
                viewport,
                GameSettings.ColorVision,
                GameSettings.HudHighContrast);
        }
        if (_keyLegend is not null)
        {
            float legendScale = Mathf.Clamp(GameSettings.HudScale, 0.8f, 1.3f);
            _keyLegend.Scale = new Vector2(legendScale, legendScale);
            _keyLegend.Position = new Vector2(
                18.0f,
                Mathf.Max(12.0f, viewport.Y - 24.0f * legendScale));
        }
        _enginePanel?.SyncFrom(
            _localSim,
            in _lastAppliedControls,
            GameSettings.HudScale,
            viewport,
            GameSettings.ColorVision,
            GameSettings.HudHighContrast);

        if (_visualCaptionsPanel is not null)
        {
            bool healthDropped = !double.IsNaN(_prevLocalHealth) && _localSim.Health < _prevLocalHealth - 0.5;
            _prevLocalHealth = _localSim.Health;
            double captionDt = _captionDeltaAccum;
            _captionDeltaAccum = 0.0;
            _visualCaptionsPanel.SyncFrom(
                _localSim,
                _enginePanel?.GaugeModel,
                healthDropped,
                captionDt,
                GameSettings.HudScale,
                GameSettings.UiTextScale,
                viewport,
                GameSettings.ColorVision,
                GameSettings.HudHighContrast);
            _visualCaptionsPanel.Visible = _hasWelcome
                && HudMessagePolicy.ShouldShowVisualCaptions(
                    _hudVisible, GameSettings.VisualCaptionsEnabled,
                    _inGameMenu.IsOpen || GetTree().Paused, _visualCaptionsPanel.ActiveCount);
        }

        bool dead = _localSim.Health <= 0.0;
        _message.Visible = _hudVisible && dead;
        if (dead)
        {
            _message.Text = LocalizationService.Tr("hud.banner.shot_down_respawning");
            _message.AddThemeColorOverride("font_color", UiAccessibility.ToColor(GameSettings.CurrentPalette.Danger));
        }
    }

    private static string FormatTrim(bool fitted, double value) =>
        fitted ? value.ToString("+0.00;-0.00;0.00") : "—";

    private async void CaptureScreenshot(string path)
    {
        await ToSignal(RenderingServer.Singleton, RenderingServer.SignalName.FramePostDraw);
        Image image = GetViewport().GetTexture().GetImage();
        Error error = image.SavePng(path);
        if (error == Error.Ok)
        {
            GD.Print($"Screenshot written to {path}");
        }
        else
        {
            GD.PushError($"Screenshot failed: {error}");
        }

        GetTree().Quit();
    }

    private void TickNetTest(double delta)
    {
        if (_netTestRemaining <= 0.0)
        {
            return;
        }

        _netTestRemaining -= delta;
        if (_netTestRemaining <= 0.0)
        {
            PrintNetTest();
        }
    }

    private void PrintNetTest()
    {
        bool welcome = _hasWelcome && _localSim is not null;
        GD.Print($"[net-test] connected={_client?.Connected} welcome={welcome} " +
                 $"player={_localId} snapshots={_snapshotCount} remotes={_remotes.Count} " +
                 $"full={_fullSnapshotCount} delta={_deltaSnapshotCount} " +
                 $"dropped={_droppedSnapshotCount}");
        if (welcome)
        {
            GD.Print($"[net-test] aircraft={_definition.Id} " +
                     $"health={_localSim!.Health:F0} pos={_localSim.State.Position}");
        }

        // Stream-budget proof (rework): the shared per-frame budget must be reset in
        // multiplayer too, or the terrain/OSM streamers starve after the first frames.
        // The smoke test asserts minimum counts, so a missing BeginFrame fails it.
        // Null on the --headless-client (no world), hence the ?. — the smoke test
        // clients build the world and report real counts.
        GD.Print($"[stream-count] terrainChunks={_terrain?.ResidentChunks ?? 0} " +
                 $"osmTiles={_osm?.ResidentTiles ?? 0} osmBuilt={_osm?.BuiltTiles ?? 0}");
        if (_globeNetTest)
            GD.Print($"[globe-net-test] originEpoch={_renderOrigin.Epoch} roundSnapshots={_combatSnapshots} " +
                     $"storeSnapshots={_storeSnapshots} serverDamage={_serverDamage} " +
                     $"cellShiftN={_renderOrigin.North - _initialOriginNorth:F0} interpolated={_interpolatedFrames}");
        if (_destructionNetTest && _clientDestructionSync is not null && _clientDestructionState is not null)
        {
            if (_destructionBytesThisSecond > _destructionPeakBytesPerSecond)
            {
                _destructionPeakBytesPerSecond = _destructionBytesThisSecond;
            }

            double avgBps = _destructionSessionSeconds > 0.0
                ? _clientDestructionSync.BytesReceived / _destructionSessionSeconds
                : 0.0;
            uint targetRev = _clientDestructionState.GetCellRevision(0, -3);
            int targetTracked = _clientDestructionState.GetCellTrackedCount(0, -3);
            int targetRazed = _clientDestructionState.GetRazedMask(0, -3).PopCount();
            ulong targetCellHash = _clientDestructionState.CellWireStateHash(0, -3);
            ulong wireHash = _clientDestructionState.WireStateHash();
            GD.Print(string.Create(
                CultureInfo.InvariantCulture,
                $"[destruction-net-test] compatReceived={_destructionCompatReceived} compatMatched={_destructionCompatMatched} compatWarning={_destructionCompatWarning} packets={_clientDestructionSync.PacketsReceived} bytes={_clientDestructionSync.BytesReceived} peakBps={_destructionPeakBytesPerSecond} avgBps={avgBps:F1} deltas={_clientDestructionSync.DeltasApplied} fullCells={_clientDestructionSync.FullCellsApplied} blocks={_clientDestructionSync.BlockSummariesApplied} detonations={_clientDestructionSync.DetonationsReceived} activeCells={_clientDestructionState.ActiveCellCount} targetCellRev={targetRev} targetTracked={targetTracked} targetRazed={targetRazed} targetCellHash={targetCellHash:X16} wireHash={wireHash:X16}"));
        }

        ServerProcessManager.Instance?.Stop();
        GetTree().Quit();
    }

    public override void _ExitTree()
    {
        _headTrackingReceiver.Dispose();
        _terrain?.SetVolumetricCloudBuffer(null, false);
        _terrain?.SetVolumetricCloudShadowMap(default, force: true);
        _volumetricClouds?.DisposeGpuResources();
        ServerProcessManager.Instance?.Stop();
    }

    private static Vec3 Lerp(Vec3 a, Vec3 b, double t) => a + (b - a) * t;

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
    /// Loads the weather presets and selects one for the server (spec 0012 step 7).
    /// Default <c>calm</c>; <c>--weather</c> picks another, <c>--wind</c>/<c>--turbulence</c>
    /// override the surface wind/turbulence. The client never calls this — it takes the
    /// preset from the server's <see cref="NetProtocol.TypeWeather"/> message.
    /// </summary>
    private WeatherPreset LoadWeatherPreset()
    {
        WeatherLibrary library;
        try
        {
            library = WeatherPresetDiscovery.Load().Library;
        }
        catch (Exception error)
        {
            GD.PushError($"Could not load weather presets: {error.Message}; using calm");
            return WeatherPresetLoader.CreateFallbackCalmPreset();
        }

        string name = ReadOption("--weather") ?? LaunchConfig.Weather;
        if (!library.TryResolve(name, out WeatherPreset preset))
        {
            GD.PushError($"Unknown weather preset '{name}'; using calm");
            preset = library.Default;
        }

        WeatherPreset resolved = WeatherPresetDiscovery.ApplyCliOverrides(preset, ReadOption);
        string visibility = resolved.VisibilityKm is double v ? $"{v:0} km" : "alt";
        GD.Print($"Weather: {resolved.Name} "
            + $"wind={resolved.SurfaceWindSpeedMs * 3.6:F0} km/h "
            + $"from {resolved.SurfaceWindDirectionDeg:F0} deg "
            + $"turbulence={resolved.SurfaceTurbulence:F2} "
            + $"visibility={visibility}"
            + (resolved.Regions.Count > 0 ? $" regions={resolved.Regions.Count}" : ""));
        return resolved;
    }

    /// <summary>
    /// Samples the server-sent preset at the predicted aircraft's geodetic position and
    /// height above terrain (spec 0012 step 7 + spec 0024 regional weather). No-op until
    /// the weather message arrives (calm is the default anyway).
    /// </summary>
    private void ApplyLocalWeather()
    {
        if (_localSim is null || _weatherPreset is null)
        {
            return;
        }

        double simTimeSec = _tick * PhysicsDt;
        WeatherPresetDiscovery.ApplyWeatherToSim(
            _localSim,
            _weatherPreset,
            _ground,
            _map.Meta.Origin,
            simTimeSec,
            _localGlobe);
        // Water ripples follow the same local surface wind (visual only).
        (double windSpeedMs, double windDirectionDeg) = WeatherPresetDiscovery.SampleSurfaceWind(
            _weatherPreset,
            _localSim,
            _ground,
            _map.Meta.Origin,
            simTimeSec,
            _localGlobe);
        _terrain?.SetWind(windSpeedMs, windDirectionDeg);
    }

    private static DestructionConfig LoadDestructionConfig() =>
        StructureObstacleBootstrap.LoadDestructionConfig();

    private void OnStructureCompat(NetStructureCompat compat)
    {
        _destructionCompatReceived = true;
        if (!compat.IsVersionCompatible)
        {
            string reason = $"Incompatible destruction protocol version " +
                            $"(server={compat.ProtocolVersion}, client={DestructionNetProtocol.ProtocolVersion}).";
            GD.PushError($"[destruction] {reason}");
            _client?.Disconnect();
            OnAuthenticationFailed(reason);
            return;
        }

        ulong localFingerprint = _structureObstacles?.SourcePinFingerprint ?? 0UL;
        if (ReadOption("--destruction-fingerprint") is { } fpOverride
            && ulong.TryParse(fpOverride, NumberStyles.HexNumber, CultureInfo.InvariantCulture, out ulong parsedFp))
        {
            localFingerprint = parsedFp;
        }

        byte clientVersion = byte.TryParse(
            ReadOption("--destruction-compat-version"), out byte parsedVer)
            ? parsedVer
            : DestructionNetProtocol.ProtocolVersion;

        byte[] reply = DestructionNetProtocol.EncodeCompat(new NetStructureCompat
        {
            ProtocolVersion = clientVersion,
            SourcePinFingerprint = localFingerprint,
            RegionCount = (ushort)System.Math.Min(_structureObstacles?.RegionCount ?? 0, ushort.MaxValue),
            MaxTrackedPerCell = (ushort)(_clientDestructionState?.MaxTrackedPerCell
                ?? WorldDestructionState.DefaultMaxTrackedPerCell),
        });
        _client?.SendStructureCompat(reply);

        if (compat.SourcePinFingerprint != localFingerprint)
        {
            _destructionCompatWarning = true;
            GD.PushWarning($"[destruction] source pin fingerprint mismatch " +
                           $"(server=0x{compat.SourcePinFingerprint:X16} local=0x{localFingerprint:X16}); " +
                           "continuing with canonical IDs (unknown IDs ignored)");
        }
        else
        {
            _destructionCompatMatched = true;
        }
    }

    private void OnDestructionPacket(byte[] packet)
    {
        if (_clientDestructionSync is null)
        {
            return;
        }

        _destructionBytesThisSecond += packet.Length;
        _clientDestructionSync.HandlePacket(packet);
    }

    private void OnClientCellSynced(int cellX, int cellY, uint rev)
    {
        if (_clientDestructionState is null)
        {
            return;
        }

        int tracked = _clientDestructionState.GetCellTrackedCount(cellX, cellY);
        int razed = _clientDestructionState.GetRazedMask(cellX, cellY).PopCount();
        ulong cellHash = _clientDestructionState.CellWireStateHash(cellX, cellY);
        GD.Print(FormattableString.Invariant(
            $"[destruction-client] player={_localId} cell=({cellX},{cellY}) rev={rev} tracked={tracked} razed={razed} cellHash={cellHash:X16} ms={DateTimeOffset.UtcNow.ToUnixTimeMilliseconds()}"));
    }

    private void TickClientDestruction(double delta)
    {
        if (_clientDestructionSync is null || _localSim is null)
        {
            return;
        }

        _destructionSessionSeconds += delta;
        _destructionRateTimer += delta;
        if (_destructionRateTimer >= 1.0)
        {
            if (_destructionBytesThisSecond > _destructionPeakBytesPerSecond)
            {
                _destructionPeakBytesPerSecond = _destructionBytesThisSecond;
            }

            _destructionBytesThisSecond = 0;
            _destructionRateTimer -= 1.0;
        }

        double nowSeconds = Time.GetTicksMsec() / 1000.0;
        if (_clientDestructionSync.TryBuildAck(nowSeconds, out byte[] ack))
        {
            _client?.SendStructureAck(ack);
        }

        _destructionEvictTimer += delta;
        if (_destructionEvictTimer >= 0.5)
        {
            _destructionEvictTimer = 0.0;
            _clientDestructionSync.EvictDistant(
                _localSim.State.Position.X,
                _localSim.State.Position.Y);
        }
    }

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
