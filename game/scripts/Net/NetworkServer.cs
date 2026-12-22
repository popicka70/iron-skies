using System;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.Threading;
using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.World;
using IronSkies.Game.World;

namespace IronSkies.Game.Net;

/// <summary>
/// Authoritative headless server. It owns one <see cref="AircraftSimulator"/> per client,
/// applies their latest inputs at 240 Hz, resolves projectiles/damage, and broadcasts
/// 30 Hz state snapshots over ENet.
/// </summary>
public sealed partial class NetworkServer : Node, IServerAdminHost
{
    private const double NetworkTick = 1.0 / 30.0;
    private const int SimStepsPerTick = 8; // 240 Hz / 30 Hz
    private const int ServerObstacleLruCells = 256;
    private const int DestructionTickInterval = 3; // 30 Hz / 3 = 10 Hz
    public const int MaxPlayers = 64;
    private const double RelevanceMeters = 15_000.0;

    private sealed class PendingPeer
    {
        public byte[]? Salt { get; init; }
        public string RemoteIp { get; init; } = "";
        public string Callsign = "";
        public byte AircraftType;
        public bool HasType;
        public bool Authenticated;
        public double Seconds;
    }

    private sealed class ServerPlayer
    {
        public required byte Id { get; init; }
        public required byte AircraftType { get; init; }
        public required AircraftDefinition Definition { get; init; }
        public required AircraftSimulator Sim { get; set; }
        public string Callsign { get; init; } = "";
        public string RemoteIp { get; init; } = "";
        public GlobeFlight? Globe;
        public GlobeNetworkGround? GlobeGround;
        public long SnapshotBytes;
        public long SnapshotPackets;
        public long DestructionBytes;
        public long DestructionPackets;
        public long DestructionBytesThisSecond;
        public long PeakDestructionBytesPerSecond;
        public readonly Dictionary<byte, DamageTarget> Targets = new();
        public Controls Controls = new(GearDown: 0.0, Throttle: 0.6, Mixture: 0.9);
        public uint LastSequence;
        public uint LastAckTick;
        public readonly Dictionary<uint, NetSnapshot> History = new();
        public readonly PoseHistory Poses = new(512);
        public double LagTicks;
        public int LagSteps;
        public bool HasAck;
        public int InputsThisSecond;
        public readonly ServerHealthLedger HealthLedger = new();
        public double DeadSeconds;
        public bool CrashLogged;
        public double PrevHealth;
        public byte PrevFire;
        public ushort LastBroadcastDamageRev;
        public int PrevFallingCount;
        public bool PendingPriorityEvent;

        /// <summary>Defensive gunner (spec 0011 S2b); null when the aircraft has no gunners.json.</summary>
        public GunnerSystem? Gunner;

        /// <summary>Per-mount ammo last tick, to detect a mount firing (for the fire event).</summary>
        public int[] LastAmmo = System.Array.Empty<int>();
    }

    private readonly Dictionary<long, ServerPlayer> _players = new();
    private readonly Dictionary<byte, ServerPlayer> _playersById = new();
    private readonly Dictionary<long, PendingPeer> _pending = new();
    private readonly Dictionary<long, double> _disconnectAt = new();
    private readonly NetRelevanceScheduler _relevanceScheduler = new();
    private readonly List<ServerPlayer> _broadcastPlayers = new(MaxPlayers);
    private readonly List<long> _broadcastPeerIds = new(MaxPlayers);
    private readonly NetPeerRelevanceInput[] _relevanceInputs = new NetPeerRelevanceInput[MaxPlayers];
    private readonly NetPlayerState[] _playerStatesScratch = new NetPlayerState[MaxPlayers];
    private readonly int[] _selectedIndicesScratch = new int[MaxPlayers];
    private readonly List<uint> _staleTicksScratch = new(32);
    private byte[]? _passwordHash;
    private IGroundSurface _map = null!;
    private IObstacleField _obstacles = NoObstacles.Instance;
    private StructureObstacleField? _structureObstacles;
    private FrameProjectedObstacleField? _globeEcefObstacles;
    private WorldDestructionState _destructionState = null!;
    private StructureDamageResolver? _damageResolver;
    private IStructureImpactHandler? _impactHandler;
    private readonly DestructionInterestScheduler _destructionScheduler = new();
    private ulong _sourcePinFingerprint;
    private ushort _structureRegionCount;
    private long _destructionBytesThisSecond;
    private AircraftDefinition[] _definitions = null!;
    private WeatherPreset _weather = null!;
    private ulong _weatherSeed = WeatherSeed.DefaultSessionSeed;
    private string _loadoutName = "";

    private static readonly WeatherPreset CalmWeather =
        new("calm", 0.0, 0.0, 1.0 / 7.0, 200.0, 0.0, 100.0, 0.0);
    private static readonly TerrainOrigin DefaultWeatherOrigin = new()
    {
        Easting = AirfieldCatalog.DefaultEuropeOriginEasting,
        Northing = AirfieldCatalog.DefaultEuropeOriginNorthing,
    };
    private SceneMultiplayer _multiplayer = null!;
    private ENetMultiplayerPeer? _enetPeer;
    private NetAccessControl _accessControl = new();
    private readonly ConcurrentQueue<string> _adminCommandQueue = new();
    private CancellationTokenSource? _adminConsoleCts;
    private Thread? _adminConsoleThread;
    private ServerRegistryReporter? _registryReporter;
    private double _accumulator;
    private uint _tick;
    private double _statsTimer;
    private double _bytesThisSecond;
    private long _fullSent;
    private long _deltaSent;
    private bool _hosted;
    private double _emptySeconds;
    private double _tickMsAccum;
    private int _tickSamples;
    private long _simStep;
    private readonly System.Diagnostics.Stopwatch _tickTimer = new();
    internal Func<GlobeNetworkGround>? GlobeGroundFactory { get; init; }
    internal TerrainOrigin? GlobeOrigin { get; init; }
    internal bool GlobeTest { get; init; }
    internal bool GlobeCombatTest { get; init; }
    internal bool GlobeTelemetry { get; init; }
    internal bool MeasureSnapshots { get; init; }
    internal bool DestructionNetTest { get; init; }
    internal int DestructionMaxTrackedPerCell { get; init; } = WorldDestructionState.DefaultMaxTrackedPerCell;
    internal byte? DestructionCompatVersionOverride { get; init; }
    internal SessionPersistenceHost? Persistence { get; init; }
    internal string? BackupSessionDest { get; init; }
    internal double? TimeOfDayUtcHours { get; init; }
    internal int DayOfYear { get; init; } = CelestialEphemeris.DefaultSolsticeDayOfYear;
    internal int MissionDatePacked { get; init; }
    internal double QuitAfterSeconds { get; init; } = -1.0;
    internal bool SessionSmokeMutate { get; init; }
    private SessionPersistenceHost? _persistence;
    private string? _backupSessionDest;
    private double? _timeOfDayUtcHours;
    private int _dayOfYear = CelestialEphemeris.DefaultSolsticeDayOfYear;
    private int _missionDatePacked;
    private double _quitAfterSeconds = -1.0;
    private double _uptimeSeconds;
    private ulong _nextSortieId = 1;
    private readonly Dictionary<long, ulong> _playerSorties = new();
    private bool IsGlobe => GlobeGroundFactory is not null;

    public NetAccessControl AccessControl => _accessControl;
    int IServerAdminHost.ServerTick => (int)_tick;
    int IServerAdminHost.MaxPlayers => MaxPlayers;

    public void Start(
        int port, IGroundSurface map, AircraftDefinition[] definitions, bool hosted = false,
        string name = "Iron Skies Server", int discoveryPort = DiscoveryProtocol.DefaultPort,
        string? password = null, IObstacleField? obstacles = null,
        WeatherPreset? weather = null, ulong weatherSeed = WeatherSeed.DefaultSessionSeed,
        string? loadoutName = null, StructureObstacleField? structureObstacles = null,
        DestructionConfig? destructionConfig = null, NetAccessControl? accessControl = null,
        bool adminConsole = false, ServerRegistryConfig? registryConfig = null)
    {
        _map = map;
        _obstacles = obstacles ?? NoObstacles.Instance;
        _structureObstacles = structureObstacles ?? (obstacles as StructureObstacleField);
        _destructionState = new WorldDestructionState(
            destructionConfig,
            maxTrackedPerCell: DestructionMaxTrackedPerCell);
        _destructionState.Prewarm(
            cellCount: 64,
            entriesPerCell: System.Math.Min(128, DestructionMaxTrackedPerCell),
            landmarkCount: 32);

        _persistence = Persistence;
        _backupSessionDest = BackupSessionDest;
        _timeOfDayUtcHours = TimeOfDayUtcHours;
        _dayOfYear = DayOfYear;
        _missionDatePacked = MissionDatePacked;
        _quitAfterSeconds = QuitAfterSeconds;
        if (_persistence is not null)
        {
            _persistence.AttachDestructionState(_destructionState, () => (uint)_simStep);
            foreach (ulong existingSortieId in _persistence.World.Sorties.Keys)
            {
                if (existingSortieId >= _nextSortieId)
                {
                    _nextSortieId = existingSortieId + 1;
                }
            }

            if (SessionSmokeMutate)
            {
                _persistence.ApplySmokeMutations(_destructionState, tick: 1u);
            }
        }

        if (_structureObstacles is not null)
        {
            _structureObstacles.SetMaxLoadedCells(ServerObstacleLruCells);
            _structureObstacles.DamageReader = _destructionState;
            _sourcePinFingerprint = _structureObstacles.SourcePinFingerprint;
            _structureRegionCount = (ushort)System.Math.Min(_structureObstacles.RegionCount, ushort.MaxValue);
            if (IsGlobe && GlobeOrigin is { } globeOrigin)
            {
                _globeEcefObstacles = new FrameProjectedObstacleField(
                    _structureObstacles,
                    new GlobeEcefObstacleMapper(
                        globeOrigin.Easting, globeOrigin.Northing, GlobeRender.Datum));
                _damageResolver = new StructureDamageResolver(_globeEcefObstacles, _destructionState);
            }
            else
            {
                _damageResolver = new StructureDamageResolver(_structureObstacles, _destructionState);
            }
            _impactHandler = _damageResolver;
            _destructionScheduler.RegisterLandmarkPositions(_structureObstacles.LandmarkPositions);
            InitServerHydrology();
        }

        _loadoutName = loadoutName ?? "";
        _definitions = definitions.Length > 0 ? definitions : throw new ArgumentException(
            "At least one aircraft definition is required.", nameof(definitions));
        _weather = weather ?? CalmWeather;
        _weatherSeed = weatherSeed;
        _hosted = hosted;
        _passwordHash = string.IsNullOrEmpty(password) ? null : NetAuth.HashPassword(password);
        _accessControl = accessControl ?? new NetAccessControl();

        var peer = new ENetMultiplayerPeer();
        // Never pass maxChannels: Godot 4.7.2 hands it to ENet as the incoming bandwidth (bytes/s), and
        // joining clients then drop most of their inputs. Without it ENet allows every channel.
        Error error = peer.CreateServer(port, MaxPlayers);
        if (error != Error.Ok)
        {
            GD.PushError($"Could not listen on port {port}: {error}");
            return;
        }

        _enetPeer = peer;
        Multiplayer.MultiplayerPeer = peer;
        _multiplayer = (SceneMultiplayer)Multiplayer;
        _multiplayer.PeerConnected += OnPeerConnected;
        _multiplayer.PeerDisconnected += OnPeerDisconnected;
        _multiplayer.PeerPacket += OnPeerPacket;

        string accessSummary = _accessControl.WhitelistEnabled
            ? $", whitelist=on ({_accessControl.WhitelistCount})"
            : "";
        string banSummary = _accessControl.BanCount > 0
            ? $", bans={_accessControl.BanCount}"
            : "";
        GD.Print($"Iron Skies server listening on UDP {port} (max {MaxPlayers} players, " +
                 $"{(_passwordHash is null ? "open" : "password-protected")}{accessSummary}{banSummary})"
                 + (IsGlobe ? $"; WGS84 globe v{GlobeNetProtocol.Version}" : ""));

        var beacon = new ServerBeacon(
            name, port, () => _players.Count, discoveryPort, _passwordHash is not null);
        AddChild(beacon);
        beacon.Start();

        if (adminConsole)
        {
            StartAdminConsoleReader();
        }

        if (registryConfig is not null)
        {
            _registryReporter = new ServerRegistryReporter(registryConfig);
            _registryReporter.Start(); } InitLivingWorld();
    }

    public override void _ExitTree()
    {
        _persistence?.FlushAndClose(_simStep / 240.0, (uint)_simStep, _backupSessionDest);
        _registryReporter?.Dispose();
        _registryReporter = null;
        _adminConsoleCts?.Cancel();
        Multiplayer.MultiplayerPeer?.Close();
    }

    public override void _Process(double delta)
    {
        if (_multiplayer is null)
        {
            return;
        }

        _uptimeSeconds += delta;
        _persistence?.Tick(delta, (uint)_simStep, _simStep / 240.0);
        if (_quitAfterSeconds > 0.0 && _uptimeSeconds >= _quitAfterSeconds)
        {
            GD.Print($"[server] --quit-after {_quitAfterSeconds:F1}s reached; flushing and exiting");
            _persistence?.FlushAndClose(_simStep / 240.0, (uint)_simStep, _backupSessionDest);
            GetTree().Quit(0);
            return;
        }

        DrainAdminCommands();

        double now = Time.GetTicksMsec() / 1000.0;
        var rejected = new List<long>();
        foreach ((long peerId, double at) in _disconnectAt)
        {
            if (now >= at)
            {
                rejected.Add(peerId);
            }
        }

        foreach (long peerId in rejected)
        {
            _disconnectAt.Remove(peerId);
            _multiplayer.DisconnectPeer((int)peerId);
        }

        var expired = new List<long>();
        foreach ((long peerId, PendingPeer pending) in _pending)
        {
            pending.Seconds += delta;
            if (pending.Seconds > 10.0)
            {
                expired.Add(peerId);
            }
        }

        foreach (long peerId in expired)
        {
            _pending.Remove(peerId);
            _multiplayer.DisconnectPeer((int)peerId);
        }

        if (_players.Count == 0)
        {
            if (_hosted && _pending.Count == 0 && _disconnectAt.Count == 0)
            {
                _emptySeconds += delta;
                if (_emptySeconds > 8.0)
                {
                    GD.Print("Host server idle; exiting");
                    GetTree().Quit();
                }
            }

            return;
        }

        if (GlobeCombatTest && _tick == 0)
        {
            if (_players.Count < 2)
                return;
            foreach (ServerPlayer player in _players.Values)
                if (player.LastSequence == 0)
                    return;
        }
        _emptySeconds = 0.0;
        StepWreckNetTest(delta);
        _accumulator += delta;
        int guard = 0;
        while (_accumulator >= NetworkTick && guard++ < 5)
        {
            ServerTick((float)NetworkTick);
            _accumulator -= NetworkTick;
        }

        _statsTimer += delta;
        if (_statsTimer >= 1.0 && _players.Count > 0)
        {
            _statsTimer = 0.0;
            double averageTick = _tickSamples > 0 ? _tickMsAccum / _tickSamples : 0.0;
            double lagTicks = 0.0;
            foreach (ServerPlayer player in _players.Values)
            {
                lagTicks += player.LagTicks;
            }

            lagTicks = _players.Count > 0 ? lagTicks / _players.Count : 0.0;
            GD.Print($"[server] players={_players.Count} tick={_tick} " +
                     $"outKBps={_bytesThisSecond / 1024.0:F1} avgTick={averageTick:F2}ms " +
                     $"full={_fullSent} delta={_deltaSent} lag={lagTicks:F1}t");
            _bytesThisSecond = 0.0;
            _destructionBytesThisSecond = 0L;
            foreach (ServerPlayer player in _players.Values)
            {
                player.InputsThisSecond = 0;
                if (player.DestructionBytesThisSecond > player.PeakDestructionBytesPerSecond)
                {
                    player.PeakDestructionBytesPerSecond = player.DestructionBytesThisSecond;
                }

                if (MeasureSnapshots)
                    GD.Print(FormattableString.Invariant(
                        $"[net-wire] player={player.Id} tick={_tick} packets={player.SnapshotPackets} bytes={player.SnapshotBytes}"));
                if (DestructionNetTest)
                {
                    GD.Print(FormattableString.Invariant(
                        $"[destruction-wire] player={player.Id} tick={_tick} packets={player.DestructionPackets} bytes={player.DestructionBytes} rateBps={player.DestructionBytesThisSecond} peakBps={player.PeakDestructionBytesPerSecond}"));
                }

                player.DestructionBytesThisSecond = 0L;
                if (player.Globe is { } flight)
                {
                    if (GlobeTest)
                        GD.Print(FormattableString.Invariant(
                            $"[globe-net-server] player={player.Id} packets={player.SnapshotPackets} bytes={player.SnapshotBytes} {player.GlobeGround!.Terrain.Residency}"));
                    if (GlobeTelemetry)
                        GD.Print("[telemetry] " + GlobeTelemetrySample.Json(flight, _simStep, player.Id));
                }
            }

            _fullSent = 0;
            _deltaSent = 0;
            _tickMsAccum = 0.0;
            _tickSamples = 0;
        }
    }

    private void OnPeerConnected(long peerId)
    {
        SetPeerSilenceLimit(peerId, JoinSilenceLimitMs);
        string remoteIp = GetPeerIp(peerId);
        if (_accessControl.IsIpBanned(remoteIp))
        {
            AccessDecision ban = _accessControl.Evaluate(null, remoteIp);
            GD.Print($"Rejecting peer {peerId} (ip={remoteIp}): banned ({ban.Reason})");
            SendRejectNoticeAndScheduleDisconnect(
                peerId, NetProtocol.AuthFailBanned, ban.Reason);
            return;
        }

        if (_players.Count + _pending.Count >= MaxPlayers)
        {
            GD.Print($"Rejecting peer {peerId}: server full");
            _multiplayer.DisconnectPeer((int)peerId);
            return;
        }

        if (_passwordHash is not null)
        {
            byte[] salt = NetAuth.CreateSalt();
            _pending[peerId] = new PendingPeer { Salt = salt, RemoteIp = remoteIp };
            _multiplayer.SendBytes(
                NetProtocol.EncodeAuthRequest(salt), (int)peerId,
                MultiplayerPeer.TransferModeEnum.Reliable, 0);
            GD.Print($"Peer {peerId} challenged for password");
            return;
        }

        // Wait for the client's JoinRequest so the server knows which aircraft to use.
        _pending[peerId] = new PendingPeer { Authenticated = true, RemoteIp = remoteIp };
    }

    private void SendRejectNoticeAndScheduleDisconnect(
        long peerId, byte authFailedReason, string? notice = null)
    {
        if (!string.IsNullOrWhiteSpace(notice))
        {
            _multiplayer.SendBytes(
                NetProtocol.EncodeServerNotice(notice), (int)peerId,
                MultiplayerPeer.TransferModeEnum.Reliable, 0);
        }

        _multiplayer.SendBytes(
            NetProtocol.EncodeAuthFailed(authFailedReason), (int)peerId,
            MultiplayerPeer.TransferModeEnum.Reliable, 0);
        // Give ENet a moment to flush the reason before dropping the peer.
        _disconnectAt[peerId] = Time.GetTicksMsec() / 1000.0 + 0.3;
    }

    public IReadOnlyList<ConnectedPeerInfo> GetConnectedPeers()
    {
        var list = new List<ConnectedPeerInfo>(_players.Count);
        foreach ((long peerId, ServerPlayer player) in _players)
        {
            list.Add(new ConnectedPeerInfo(
                peerId,
                player.Id,
                player.Callsign,
                player.RemoteIp,
                player.Definition.Id));
        }

        return list;
    }

    public bool KickPeer(long peerId, string reason)
    {
        string cleanReason = string.IsNullOrWhiteSpace(reason) ? "Kicked by administrator" : reason.Trim();
        if (_players.TryGetValue(peerId, out ServerPlayer? player))
        {
            bool isBan = _accessControl.Evaluate(player.Callsign, player.RemoteIp).Kind
                == AccessDecisionKind.Banned;
            byte failCode = isBan ? NetProtocol.AuthFailBanned : NetProtocol.AuthFailKicked;
            string verb = isBan ? "Banned" : "Kicked";
            string callsignLabel = string.IsNullOrEmpty(player.Callsign) ? "-" : player.Callsign;
            string ipLabel = string.IsNullOrEmpty(player.RemoteIp) ? "-" : player.RemoteIp;
            GD.Print($"[admin] {verb} peer {peerId} (player={player.Id}, callsign='{callsignLabel}', ip={ipLabel}): {cleanReason}");
            SendRejectNoticeAndScheduleDisconnect(peerId, failCode, $"{verb}: {cleanReason}");
            RemovePeer(peerId);
            if (_players.Count > 0)
            {
                Broadcast();
            }

            return true;
        }

        if (_pending.Remove(peerId, out PendingPeer? pending))
        {
            bool isBan = _accessControl.Evaluate(pending.Callsign, pending.RemoteIp).Kind
                == AccessDecisionKind.Banned;
            byte failCode = isBan ? NetProtocol.AuthFailBanned : NetProtocol.AuthFailKicked;
            string verb = isBan ? "Banned" : "Kicked";
            GD.Print($"[admin] {verb} pending peer {peerId} (callsign='{pending.Callsign}', ip={pending.RemoteIp}): {cleanReason}");
            SendRejectNoticeAndScheduleDisconnect(peerId, failCode, $"{verb}: {cleanReason}");
            return true;
        }

        return false;
    }

    public void BroadcastNotice(string message)
    {
        if (string.IsNullOrWhiteSpace(message))
        {
            return;
        }

        byte[] packet = NetProtocol.EncodeServerNotice(message);
        foreach (long peerId in _players.Keys)
        {
            _multiplayer.SendBytes(
                packet, (int)peerId, MultiplayerPeer.TransferModeEnum.Reliable, 0);
        }

        GD.Print($"[server-say] {message.Trim()}");
    }

    private void StartAdminConsoleReader()
    {
        if (_adminConsoleThread is not null)
        {
            return;
        }

        _adminConsoleCts = new CancellationTokenSource();
        CancellationToken ct = _adminConsoleCts.Token;
        _adminConsoleThread = new Thread(() =>
        {
            while (!ct.IsCancellationRequested)
            {
                string? line;
                try
                {
                    line = Console.In.ReadLine();
                }
                catch
                {
                    break;
                }

                if (line is null)
                {
                    // Stdin reached EOF (e.g. closed pipe / headless runner); exit cleanly.
                    break;
                }

                if (!string.IsNullOrWhiteSpace(line))
                {
                    _adminCommandQueue.Enqueue(line);
                }
            }
        })
        {
            IsBackground = true,
            Name = "IronSkies-AdminConsole",
        };
        _adminConsoleThread.Start();
        GD.Print("[admin] Admin console enabled (reading non-blocking commands from stdin)");
    }

    private void DrainAdminCommands()
    {
        while (_adminCommandQueue.TryDequeue(out string? commandLine))
        {
            AdminCommandResult result = ServerAdminCommands.Execute(commandLine, this);
            GD.Print($"[admin] {result.Output}");
        }

        _registryReporter?.UpdateState(_players.Count, _accessControl.WhitelistEnabled);
    }

    /// <summary>
    /// Loads an aircraft's defensive mounts (<c>gunners.json</c>) for the server-owned gunner
    /// (spec 0011 S2b). A missing/empty file returns null (no gunner, byte-identical). The
    /// gunner AI is server-owned; the client only renders the fire events it broadcasts.
    /// </summary>
    private static GunnerSystem? CreateGunner(AircraftDefinition definition, ulong seed)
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
            return mounts.Length == 0 ? null : new GunnerSystem(mounts, seed, AmmoCatalog.Catalogue);
        }
        catch (Exception error)
        {
            GD.PushError($"Could not load {definition.Id} gunners: {error.Message}");
            return null;
        }
    }

    /// <summary>
    /// Broadcasts one fire event per mount whose ammunition dropped this step (spec 0011 S2b
    /// goal 4), so every client can draw the tracer and muzzle flash for a bomber it does not
    /// simulate. The first step only seeds the per-mount ammo (no false fire). A player with
    /// no gunner never calls this.
    /// </summary>
    private void SendGunnerFire(ServerPlayer player, GunnerSystem gunner)
    {
        if (player.LastAmmo.Length != gunner.MountCount)
        {
            player.LastAmmo = new int[gunner.MountCount];
            for (int m = 0; m < gunner.MountCount; m++)
            {
                player.LastAmmo[m] = gunner.MountAmmo(m);
            }

            return;
        }

        for (int m = 0; m < gunner.MountCount; m++)
        {
            int ammo = gunner.MountAmmo(m);
            if (ammo >= player.LastAmmo[m])
            {
                continue;
            }

            player.PendingPriorityEvent = true;

            Vec3 pivot = gunner.MountPivotBody(m);
            Vec3 muzzle = player.Sim.State.Position
                + player.Sim.State.Orientation.Rotate(pivot);
            Vec3 direction = player.Sim.State.Orientation.Rotate(gunner.MountAimDirBody(m));
            byte[] data = NetProtocol.EncodeGunnerFire(new NetGunnerFire
            {
                ShooterId = player.Id,
                MountIndex = (byte)m,
                MuzzlePosition = muzzle,
                Direction = direction,
            });
            foreach (long peerId in _players.Keys)
            {
                _multiplayer.SendBytes(
                    data, (int)peerId, MultiplayerPeer.TransferModeEnum.Reliable, 0);
            }
        }

        for (int m = 0; m < gunner.MountCount; m++)
        {
            player.LastAmmo[m] = gunner.MountAmmo(m);
        }
    }

    private void AddPlayer(
        long peerId, byte requestedType, string callsign = "", string remoteIp = "")
    {
        byte playerId = 0;
        for (byte candidate = 1; candidate <= MaxPlayers; candidate++)
        {
            bool used = false;
            foreach (ServerPlayer existing in _players.Values)
            {
                if (existing.Id == candidate)
                {
                    used = true;
                    break;
                }
            }

            if (!used)
            {
                playerId = candidate;
                break;
            }
        }

        if (playerId == 0)
        {
            GD.Print($"Rejecting peer {peerId}: no player slot");
            _multiplayer.DisconnectPeer((int)peerId);
            return;
        }

        byte aircraftType = (byte)System.Math.Clamp(
            (int)requestedType, 0, _definitions.Length - 1);
        AircraftDefinition definition = _definitions[aircraftType];
        GlobeNetworkGround? globeGround = GlobeGroundFactory?.Invoke();
        AircraftState spawn = SpawnState(playerId, definition, globeGround?.Surface ?? _map);
        GlobeFlight? flight = globeGround is null ? null
            : new GlobeFlight(GlobeOrigin!, globeGround.Surface, spawn, definition, airborne: true);
        ulong aircraftSeed = WeatherSeed.DeriveAircraftSeed(_weatherSeed, playerId);
        LoadoutDefinition? loadout = StoreCatalog.Find(definition.Id, _loadoutName);
        var sim = new AircraftSimulator(
            definition, spawn, flight ?? _map, aircraftSeed, SimBridge.ObstaclesFor(_obstacles, flight),
            loadout: loadout, storeCatalogue: StoreCatalog.Catalogue,
            ammoCatalogue: AmmoCatalog.Catalogue);
        sim.Stores.StructureImpactHandler = _impactHandler;
        ConfigureServerPlayerBombing(playerId, sim, definition);
        var player = new ServerPlayer
        {
            Id = playerId,
            AircraftType = aircraftType,
            Definition = definition,
            Sim = sim,
            Callsign = callsign,
            RemoteIp = remoteIp,
            Globe = flight,
            GlobeGround = globeGround,
            Gunner = CreateGunner(definition, WeatherSeed.DeriveAircraftSeed(_weatherSeed, playerId)),
            PrevHealth = sim.Health,
            PrevFallingCount = sim.Stores.FallingCount,
        };

        _relevanceScheduler.ResetPeer(playerId);

        foreach (ServerPlayer other in _players.Values)
        {
            AttachTarget(player, other);
            AttachTarget(other, player);
            // The gunner engages the same aircraft the fixed guns do (spec 0011 S2b): the
            // new player's target joins the existing gunners and vice versa. A type with no
            // gunners.json has no gunner, so this is a no-op for the current fighters.
            if (player.Gunner is { } gunner)
            {
                gunner.AddTarget(player.Targets[other.Id]);
            }

            other.Gunner?.AddTarget(other.Targets[player.Id]);
        }

        _players[peerId] = player;
        _playersById[playerId] = player;
        _destructionScheduler.AddPeer(peerId);

        NetPlayerState state = PlayerState(player);
        byte[]? weather = System.Text.Encoding.UTF8.GetByteCount(_weather.Name) <= 255
            ? NetProtocol.EncodeWeather(_weather, _weatherSeed)
            : null;
        byte[] weatherMap = NetProtocol.EncodeWeatherMap(_weather, _weatherSeed);
        byte[] welcome = IsGlobe ? GlobeNetProtocol.EncodeWelcome(playerId, state, loadout?.Name ?? "")
            : NetProtocol.EncodeWelcome(playerId, state);
        if (IsGlobe)
        {
            if (weather is not null)
                _multiplayer.SendBytes(weather, (int)peerId, MultiplayerPeer.TransferModeEnum.Reliable, 0);
            _multiplayer.SendBytes(weatherMap, (int)peerId, MultiplayerPeer.TransferModeEnum.Reliable, 0);
        }
        _multiplayer.SendBytes(welcome, (int)peerId,
            MultiplayerPeer.TransferModeEnum.Reliable, 0);

        // Keep the legacy weather ordering. Globe sends it first so the client can
        // initialise prediction with the session's aircraft seed at welcome.
        if (!IsGlobe)
        {
            if (weather is not null)
                _multiplayer.SendBytes(weather, (int)peerId, MultiplayerPeer.TransferModeEnum.Reliable, 0);
            _multiplayer.SendBytes(weatherMap, (int)peerId, MultiplayerPeer.TransferModeEnum.Reliable, 0);
        }

        // Spec 0022 D3.3: send destruction compatibility handshake on Channel 0 reliable right
        // after Welcome/Weather. Legacy types 1..17 remain byte-identical.
        byte[] compat = DestructionNetProtocol.EncodeCompat(new NetStructureCompat
        {
            ProtocolVersion = DestructionCompatVersionOverride ?? DestructionNetProtocol.ProtocolVersion,
            SourcePinFingerprint = _sourcePinFingerprint,
            RegionCount = _structureRegionCount,
            MaxTrackedPerCell = (ushort)_destructionState.MaxTrackedPerCell,
        });
        _multiplayer.SendBytes(compat, (int)peerId, MultiplayerPeer.TransferModeEnum.Reliable, 0);

        if (_timeOfDayUtcHours.HasValue || _missionDatePacked != 0)
        {
            double utc = 12.0;
            int day = _dayOfYear;
            if (_timeOfDayUtcHours.HasValue)
            {
                (utc, day) = SessionWorldMetadata.AdvanceCelestialTime(
                    _timeOfDayUtcHours.Value, _dayOfYear, _simStep / 240.0);
            }

            byte[] timePacket = NetProtocol.EncodeSessionTime(
                new NetProtocol.NetSessionTime(_timeOfDayUtcHours.HasValue, utc, day, _missionDatePacked));
            _multiplayer.SendBytes(timePacket, (int)peerId, MultiplayerPeer.TransferModeEnum.Reliable, 0);
        }

        // Send active 32-part structural damage states to the newly joined peer (ADR-0020).
        foreach (ServerPlayer existing in _players.Values)
        {
            if (existing.Sim.AirframeDamage.Revision != 0)
            {
                var frame = NetProtocol.NetAirframeDamage.PopulateFrom(
                    existing.Id, existing.Sim.AirframeDamage);
                byte[] pkt = NetProtocol.EncodeAirframeDamage(frame);
                _multiplayer.SendBytes(pkt, (int)peerId, MultiplayerPeer.TransferModeEnum.Reliable, 0);
            }
        }

        if (_persistence is not null)
        {
            ulong sortieId = _nextSortieId++;
            _playerSorties[peerId] = sortieId;
            _persistence.RecordSortie(new SortieRecord
            {
                SortieId = sortieId,
                PlayerId = playerId,
                Callsign = callsign,
                AircraftId = definition.Id,
                AirfieldId = "default",
                StartTick = (uint)_simStep,
                EndTick = (uint)_simStep,
                Status = SortieStatus.Active,
            }, (uint)_simStep);
        }

        string callsignTag = string.IsNullOrEmpty(callsign) ? "" : $", callsign='{callsign}'";
        GD.Print($"Player {playerId} joined (peer {peerId}, {definition.DisplayName}{callsignTag}); " +
                 $"{_players.Count} online");
        _registryReporter?.UpdateState(_players.Count, _accessControl.WhitelistEnabled);
        Broadcast();
    }

    private bool RemovePeer(long peerId, out ServerPlayer? removed)
    {
        if (!_players.Remove(peerId, out removed))
        {
            return false;
        }

        _playersById.Remove(removed.Id);
        _relevanceScheduler.ResetPeer(removed.Id);
        _destructionScheduler.RemovePeer(peerId);
        _registryReporter?.UpdateState(_players.Count, _accessControl.WhitelistEnabled);
        if (_persistence is not null && _playerSorties.Remove(peerId, out ulong sortieId))
        {
            _persistence.RecordSortie(new SortieRecord
            {
                SortieId = sortieId,
                PlayerId = removed.Id,
                Callsign = removed.Callsign,
                AircraftId = removed.Definition.Id,
                AirfieldId = "default",
                StartTick = _persistence.World.Sorties.TryGetValue(sortieId, out SortieRecord? prev)
                    ? prev.StartTick
                    : 0u,
                EndTick = (uint)_simStep,
                Status = removed.Sim.Destroyed ? SortieStatus.Lost : SortieStatus.Landed,
            }, (uint)_simStep);
        }

        foreach (ServerPlayer other in _players.Values)
        {
            if (other.Targets.TryGetValue(removed.Id, out DamageTarget? target))
            {
                target.Health = 0.0;
            }
        }

        return true;
    }

    private void RemovePeer(long peerId) => RemovePeer(peerId, out _);

    private void OnPeerDisconnected(long peerId)
    {
        _pending.Remove(peerId);
        _disconnectAt.Remove(peerId);

        OnPeerDisconnectedLivingWorld(peerId); if (!RemovePeer(peerId, out ServerPlayer? player) || player is null)
        {
            return;
        }

        GD.Print($"Player {player.Id} left; {_players.Count} online");
        Broadcast();
    }

    private void TryCompletePendingJoin(long peerId, PendingPeer pending)
    {
        AccessDecision decision = _accessControl.Evaluate(pending.Callsign, pending.RemoteIp);
        if (decision.Kind != AccessDecisionKind.Allowed)
        {
            _pending.Remove(peerId);
            byte failCode = decision.Kind == AccessDecisionKind.Banned
                ? NetProtocol.AuthFailBanned
                : NetProtocol.AuthFailNotWhitelisted;
            string callsignLabel = string.IsNullOrEmpty(pending.Callsign) ? "-" : pending.Callsign;
            string ipLabel = string.IsNullOrEmpty(pending.RemoteIp) ? "-" : pending.RemoteIp;
            GD.Print($"Rejecting peer {peerId} (callsign='{callsignLabel}', ip={ipLabel}): " +
                     $"{decision.Kind} ({decision.Reason})");
            SendRejectNoticeAndScheduleDisconnect(peerId, failCode, decision.Reason);
            return;
        }

        _pending.Remove(peerId);
        AddPlayer(peerId, pending.AircraftType, pending.Callsign, pending.RemoteIp);
    }

    private void OnPeerPacket(long peerId, byte[] packet)
    {
        if (_pending.TryGetValue(peerId, out PendingPeer? pending))
        {
            if (NetProtocol.TryDecodeCallsign(packet, out string callsign))
            {
                pending.Callsign = callsign;
                return;
            }

            bool globeJoin = packet.Length > 0 && packet[0] == GlobeNetProtocol.TypeJoin;
            bool flatJoin = NetProtocol.TryDecodeJoinRequest(packet, out byte requestedType);
            if (globeJoin || flatJoin)
            {
                byte rejection = globeJoin != IsGlobe
                    ? (IsGlobe ? GlobeNetProtocol.RequiresGlobe : GlobeNetProtocol.RequiresFlat)
                    : globeJoin && (packet.Length != 3 || packet[1] != GlobeNetProtocol.Version)
                        ? GlobeNetProtocol.WrongVersion : (byte)0;
                if (rejection != 0)
                {
                    _pending.Remove(peerId);
                    GD.Print($"Peer {peerId} rejected: incompatible world frame/protocol ({rejection})");
                    _multiplayer.SendBytes(NetProtocol.EncodeAuthFailed(rejection), (int)peerId,
                        MultiplayerPeer.TransferModeEnum.Reliable, 0);
                    _disconnectAt[peerId] = Time.GetTicksMsec() / 1000.0 + 0.3;
                    return;
                }
                if (globeJoin)
                    requestedType = packet[2];
                pending.AircraftType = requestedType;
                pending.HasType = true;
                if (pending.Authenticated)
                {
                    TryCompletePendingJoin(peerId, pending);
                }

                return;
            }

            if (pending.Salt is not null
                && !pending.Authenticated
                && packet.Length > 0
                && packet[0] == NetProtocol.TypeAuthResponse
                && NetProtocol.TryDecodeAuthResponse(packet, out byte[] hash))
            {
                byte[] expected = NetAuth.ComputeResponse(pending.Salt, _passwordHash!);
                if (NetAuth.Verify(expected, hash))
                {
                    pending.Authenticated = true;
                    if (pending.HasType)
                    {
                        TryCompletePendingJoin(peerId, pending);
                    }

                    return;
                }
            }

            if (pending.Salt is null || pending.Authenticated)
            {
                return;
            }

            _pending.Remove(peerId);
            GD.Print($"Peer {peerId} failed authentication");
            _multiplayer.SendBytes(
                NetProtocol.EncodeAuthFailed(NetProtocol.AuthFailWrongPassword), (int)peerId,
                MultiplayerPeer.TransferModeEnum.Reliable, 0);
            // Give ENet a moment to flush the reason before dropping the peer.
            _disconnectAt[peerId] = Time.GetTicksMsec() / 1000.0 + 0.3;
            return;
        }

        if (!_players.TryGetValue(peerId, out ServerPlayer? player))
        {
            return;
        }

        if (packet.Length > 0 && packet[0] == DestructionNetProtocol.TypeStructCompat)
        {
            if (!DestructionNetProtocol.TryDecodeCompat(packet, out NetStructureCompat compat))
            {
                return;
            }

            if (!compat.IsVersionCompatible)
            {
                RemovePeer(peerId);

                GD.PushError($"[destruction] rejecting peer {peerId}: incompatible destruction protocol version " +
                             $"(client={compat.ProtocolVersion}, server={DestructionNetProtocol.ProtocolVersion})");
                _multiplayer.SendBytes(
                    NetProtocol.EncodeAuthFailed(DestructionNetProtocol.IncompatibleVersionReason),
                    (int)peerId, MultiplayerPeer.TransferModeEnum.Reliable, 0);
                _disconnectAt[peerId] = Time.GetTicksMsec() / 1000.0 + 0.3;
                return;
            }

            if (compat.SourcePinFingerprint != _sourcePinFingerprint)
            {
                GD.PushWarning($"[destruction] peer {peerId} source pin fingerprint mismatch " +
                               $"(client=0x{compat.SourcePinFingerprint:X16} server=0x{_sourcePinFingerprint:X16}); " +
                               "continuing with canonical IDs (unknown IDs ignored)");
            }
            else if (DestructionNetTest)
            {
                GD.Print($"[destruction-compat] peer {peerId} matched v{compat.ProtocolVersion} " +
                         $"fp=0x{compat.SourcePinFingerprint:X16} regions={compat.RegionCount}");
            }

            return;
        }

        if (packet.Length > 0 && packet[0] == DestructionNetProtocol.TypeStructAck)
        {
            if (DestructionNetProtocol.TryDecodeAck(packet, out NetStructureAck ack))
            {
                _destructionScheduler.OnPeerAck(peerId, _simStep / 240.0, in ack, _destructionState);
            }

            return;
        }

        if (TryHandleBombingPacket(player, packet) || TryHandleLivingWorldPacket(peerId, packet)) return;
        if (!NetProtocol.TryDecodeInputBrakes(packet, out NetControlFrame frame))
        {
            return;
        }

        if (frame.Sequence <= player.LastSequence)
        {
            return;
        }

        // The client sends 30 Hz; allow headroom for jitter but not a packet flood.
        if (player.InputsThisSecond >= 180)
        {
            return;
        }

        player.InputsThisSecond++;
        if (player.LastSequence == 0)
        {
            SetPeerSilenceLimit(peerId, FlightSilenceLimitMs);
        }

        player.LastSequence = frame.Sequence;
        player.Controls = frame.Controls;
        if (frame.AckTick != 0 && frame.AckTick <= _tick)
        {
            player.LastAckTick = frame.AckTick;

            // The client renders remotes roughly one snapshot behind the newest
            // applied snapshot, so rewind by that plus its network delay.
            double sample = System.Math.Clamp(
                _tick - frame.AckTick + 1.0, 0.0, 20.0);
            player.LagTicks = player.HasAck
                ? player.LagTicks * 0.75 + sample * 0.25
                : sample;
            player.HasAck = true;
        }
    }

    private void ServerTick(float dt)
    {
        _tickTimer.Restart();

        foreach (ServerPlayer player in _players.Values)
        {
            player.LagSteps = player.HasAck
                ? (int)System.Math.Round(
                    System.Math.Clamp(player.LagTicks, 0.0, 20.0) * SimStepsPerTick)
                : 0;
        }

        foreach (ServerPlayer victim in _players.Values)
        {
            double engine = 0.0;
            double control = 0.0;
            double fuel = 0.0;
            int engineCount = victim.Definition.EngineCount;
            double[] engineByEngine = engineCount > 1 ? new double[engineCount] : Array.Empty<double>();
            foreach (ServerPlayer attacker in _players.Values)
            {
                if (attacker.Id == victim.Id)
                {
                    continue;
                }

                if (attacker.Targets.TryGetValue(victim.Id, out DamageTarget? hit))
                {
                    engine += hit.EngineDamage;
                    control += hit.ControlDamage;
                    fuel += hit.FuelDamage;
                    for (int i = 0; i < engineByEngine.Length
                        && i < hit.EngineDamageByEngine.Length; i++)
                    {
                        engineByEngine[i] += hit.EngineDamageByEngine[i];
                    }
                }
            }

            if (victim.Sim.AirframeDamage.IsIntact)
            {
                victim.Sim.Damage.SetComponents(engine, control, fuel);
                victim.Sim.Damage.SetEngineComponents(engineByEngine);
            }
        }

        if (_structureObstacles is { } obstacleField)
        {
            foreach (ServerPlayer player in _players.Values)
            {
                if (player.Globe is { } globe && _globeEcefObstacles is { } ecefObstacles)
                {
                    ecefObstacles.Prewarm(globe.PositionEcef, 1000.0);
                }
                else
                {
                    obstacleField.Prewarm(player.Sim.State.Position.X,
                        player.Sim.State.Position.Y, 1000.0);
                }
            }
        }

        for (int step = 0; step < SimStepsPerTick; step++)
        {
            long index = _simStep;
            if (_damageResolver is not null)
            {
                _damageResolver.CurrentTick = (uint)_simStep;
            }

            StepServerSegmentedAndFire((uint)_simStep);

            foreach (ServerPlayer player in _players.Values)
            {
                player.Poses.Add(index, Position(player));
            }

            foreach (ServerPlayer player in _players.Values)
            {
                foreach ((byte victimId, DamageTarget target) in player.Targets)
                {
                    if (!_playersById.TryGetValue(victimId, out ServerPlayer? victim))
                    {
                        continue;
                    }

                    // Lag-compensated hitboxes: projectiles are tested against the
                    // pose the shooter saw, not the live authoritative pose.
                    victim.Globe?.PublishTarget(target);
                    target.Position = player.LagSteps > 0
                        && victim.Poses.TryGet(index - player.LagSteps, out Vec3 historical)
                            ? historical
                            : Position(victim);
                    if (victim.Globe is null)
                        target.Orientation = victim.Sim.State.Orientation;
                }

                ApplyWeather(player.Sim, player.GlobeGround?.Surface ?? _map, player.Globe);
                double healthBeforeStep = player.Sim.Health;
                if (player.Globe is { } flight)
                    flight.Step(player.Sim, player.Controls, 1.0 / 240.0);
                else
                    player.Sim.Step(player.Controls, 1.0 / 240.0);
                player.HealthLedger.RecordStepLoss(healthBeforeStep, player.Sim.Health);

                if (player.Controls.Fire || player.Controls.Release || player.Controls.Jettison)
                {
                    player.PendingPriorityEvent = true;
                }

                StoreSystem stores = player.Sim.Stores;
                int detCount = stores.DetonationCount;
                if (detCount > 0 || stores.FallingCount != player.PrevFallingCount)
                {
                    player.PendingPriorityEvent = true;
                    player.PrevFallingCount = stores.FallingCount;
                }
                for (int d = 0; d < detCount; d++)
                    BroadcastCosmeticDetonation(player, stores.DetonationAt(d));
                for (int f = 0; f < stores.ImpactFxCount; f++)
                    BroadcastCosmeticDetonation(player, stores.ImpactFxAt(f));

                // Defensive gunner (spec 0011 S2b): server-owned, stepped with the sim. The
                // rounds damage the enemy targets' health (read by the damage pass below); the
                // fire events are broadcast so clients draw the tracers. No gunner = no-op.
                if (player.Gunner is { } gunner)
                {
                    if (player.Globe is { } globe)
                        globe.StepGunner(gunner, player.Sim.State, 1.0 / 240.0);
                    else
                    {
                        gunner.Step(
                            player.Sim.State.Orientation, player.Sim.State.Position,
                            player.Sim.State.VelocityEnu, _map, 1.0 / 240.0);
                        SendGunnerFire(player, gunner);
                    }
                }
            }

            _simStep++;
        }

        foreach (ServerPlayer victim in _players.Values)
        {
            double damage = 0.0;
            foreach (ServerPlayer attacker in _players.Values)
            {
                if (attacker.Id == victim.Id)
                {
                    continue;
                }

                if (attacker.Targets.TryGetValue(victim.Id, out DamageTarget? target))
                {
                    damage += target.MaxHealth - target.Health;
                }
            }

            double ledgerHealth = victim.HealthLedger.ComposeHealth(
                victim.Definition.StructuralHealth,
                damage,
                victim.Sim.Damage.StructuralBurnPerSecond,
                dt);
            victim.Sim.Health = !victim.Sim.AirframeDamage.IsIntact
                ? System.Math.Min(
                    ledgerHealth,
                    victim.Sim.AirframeDamage.DerivedHealthFraction() * victim.Definition.StructuralHealth)
                : ledgerHealth;

            byte fireByte = (byte)System.Math.Round(
                System.Math.Clamp(victim.Sim.Damage.Fire, 0.0, 1.0) * 255.0);
            if (victim.Sim.Health < victim.PrevHealth - 0.5 || fireByte > victim.PrevFire)
            {
                victim.PendingPriorityEvent = true;
            }

            victim.PrevHealth = victim.Sim.Health;
            victim.PrevFire = fireByte;

            if (!victim.Sim.State.IsFinite)
            {
                GD.PushWarning($"Player {victim.Id} state diverged; respawning");
                Respawn(victim);
            }

            if (victim.Sim.Crashed && !victim.CrashLogged)
            {
                victim.CrashLogged = true;
                string cause = AircraftSimulator.CrashCauseLabel(victim.Sim.CrashCause);
                Vec3 pos = victim.Sim.State.Position;
                IGroundSurface surface = victim.GlobeGround?.Surface ?? _map;
                double agl = pos.Z - surface.HeightAt(pos.X, pos.Y);
                GD.Print($"[crash] player={victim.Id} cause={cause} "
                         + $"east={pos.X:F1} north={pos.Y:F1} "
                         + $"altitude={pos.Z:F1} agl={agl:F1} "
                         + $"speed={victim.Sim.Telemetry.SpeedMs:F1}");
            }

            if (victim.Sim.Destroyed)
            {
                victim.DeadSeconds += dt;
                if (victim.DeadSeconds > 5.0)
                {
                    Respawn(victim);
                }
            }
        }

        _tick++;
        Broadcast();
        if (_tick % DestructionTickInterval == 0)
        {
            TickDestructionSync();
        }

        _tickTimer.Stop();
        _tickMsAccum += _tickTimer.Elapsed.TotalMilliseconds;
        _tickSamples++;
    }

    private void Respawn(ServerPlayer player)
    {
        IGroundSurface ground = player.GlobeGround?.Surface ?? _map;
        AircraftState spawn = SpawnState(player.Id, player.Definition, ground);
        if (player.Globe is not null)
            player.Globe = new GlobeFlight(GlobeOrigin!, ground, spawn, player.Definition, airborne: true);
        LoadoutDefinition? loadout = StoreCatalog.Find(
            player.Definition.Id, _loadoutName);
        var newSim = new AircraftSimulator(
            player.Definition, spawn, player.Globe ?? ground,
            WeatherSeed.DeriveAircraftSeed(_weatherSeed, player.Id),
            SimBridge.ObstaclesFor(_obstacles, player.Globe),
            loadout: loadout, storeCatalogue: StoreCatalog.Catalogue,
            ammoCatalogue: AmmoCatalog.Catalogue);
        newSim.Stores.StructureImpactHandler = _impactHandler;
        ConfigureServerPlayerBombing(player.Id, newSim, player.Definition);
        // Keep this player's damage against other aircraft; only the respawned
        // aircraft's own hitbox is reset below.
        foreach (DamageTarget target in player.Targets.Values)
        {
            newSim.AddTarget(target);
        }

        player.Sim = newSim;
        player.Poses.Clear();
        player.HealthLedger.Reset();
        player.DeadSeconds = 0.0;
        player.CrashLogged = false;
        player.PrevHealth = newSim.Health;
        player.PrevFire = 0;
        player.PrevFallingCount = newSim.Stores.FallingCount;
        player.PendingPriorityEvent = true;
        _relevanceScheduler.ResetPeer(player.Id);
        player.Controls = new Controls(GearDown: 0.0, Throttle: 0.6, Mixture: 0.9);
        foreach (ServerPlayer other in _players.Values)
        {
            if (other.Targets.TryGetValue(player.Id, out DamageTarget? target))
            {
                target.Reset(); target.Position = Position(player);
                target.AirframeDamage = newSim.AirframeDamage; target.HitboxLayout = newSim.HitboxLayout;
            }
        }

        GD.Print($"Player {player.Id} respawned");
    }

    private void AttachTarget(ServerPlayer owner, ServerPlayer victim)
    {
        var target = new DamageTarget
        {
            Position = Position(victim),
            Radius = 6.0,
            MaxHealth = victim.Definition.StructuralHealth,
            Health = victim.Definition.StructuralHealth,
            Static = false,
            AirframeDamage = victim.Sim.AirframeDamage,
            HitboxLayout = victim.Sim.HitboxLayout,
        };
        if (victim.Definition.EngineCount > 1)
        {
            target.ConfigureEngines(victim.Definition.EngineUnits);
        }
        owner.Targets[victim.Id] = target;
        owner.Sim.AddTarget(target);
    }

    /// <summary>
    /// Samples the server-owned weather preset at the aircraft's geodetic position and
    /// height above terrain (spec 0012 step 7 + spec 0024 regional weather). Calm leaves
    /// both at zero, so the default (calm) server is byte-identical to the pre-spec path.
    /// </summary>
    private void ApplyWeather(AircraftSimulator sim, IGroundSurface ground, GlobeFlight? globe = null) =>
        WeatherPresetDiscovery.ApplyWeatherToSim(
            sim,
            _weather,
            ground,
            GlobeOrigin ?? DefaultWeatherOrigin,
            _simStep / 240.0,
            globe);

    private AircraftState SpawnState(byte playerId, AircraftDefinition definition, IGroundSurface terrain)
    {
        (double east, double north, double heading)[] spawns =
        {
            (0.0, 5200.0, 0.0),
            (0.0, 6800.0, DeterministicMath.Pi),
            (-700.0, 6000.0, DeterministicMath.HalfPi),
            (700.0, 6000.0, -DeterministicMath.HalfPi),
        };

        double east;
        double north;
        double heading;
        if (playerId <= spawns.Length)
        {
            (east, north, heading) = spawns[playerId - 1];
        }
        else
        {
            double angle = (playerId - spawns.Length - 1)
                * DeterministicMath.TwoPi / (MaxPlayers - spawns.Length);
            east = 1200.0 * DeterministicMath.Sin(angle);
            north = 6000.0 + 1200.0 * DeterministicMath.Cos(angle);
            heading = angle + DeterministicMath.Pi;
        }

        if (DestructionNetTest)
        {
            // Deterministic Caen bombing range over cell (0, -3) (5,080 buildings, centre (1000, -5000)),
            // keyed by aircraft id so startup timing never races player roles:
            //   spitfire-mk14 (bomber): low run-in south of Caen releasing bomb squarely into (0, -3);
            //   bf109-g6 (observer): nearby inside Tier 0 (0-3 km);
            //   spitfire-mk9 (late joiner): starts outside 8 km L0/L1 ring (inside L2 8-24 km) flying North into (0, -3).
            double dEast;
            double dNorth;
            double dHeading = 0.0;
            double dAgl;
            double dSpeed;
            if (definition.Id == "spitfire-mk14")
            {
                dEast = 370.0;
                dNorth = -4900.0;
                dAgl = 150.0;
                dSpeed = 120.0;
            }
            else if (definition.Id == "bf109-g6")
            {
                dEast = 1400.0;
                dNorth = -5000.0;
                dAgl = 600.0;
                dSpeed = 100.0;
            }
            else
            {
                dEast = 1000.0;
                dNorth = -14800.0;
                dAgl = 600.0;
                dSpeed = 150.0;
            }

            double dGround = terrain.HeightAt(dEast, dNorth);
            return AircraftState.CreateAirborne(
                definition, dGround + dAgl, dSpeed, dHeading, dEast, dNorth);
        }

        double ground;
        if (GlobeCombatTest && playerId <= 2)
        {
            // A short opposing pass straddles a render cell in paged DEM territory,
            // outside the Normandy inlay and legacy continental coverage.
            const double degrees = GlobeGeodesy.Degrees;
            var city = GlobeGeodesy.Project(new GlobeGeodesy.Geodetic(44.43 * degrees, 26.10 * degrees, 0));
            east = city.East - GlobeOrigin!.Easting;
            double cell = RenderOrigin.CellSizeMeters;
            double boundary = (System.Math.Floor((city.North - GlobeOrigin.Northing) / cell) + 0.5) * cell;
            north = boundary + (playerId == 1 ? -100 : 100);
            ground = terrain.HeightAt(east, boundary);
        }
        else
            ground = terrain.HeightAt(east, north);
        return AircraftState.CreateAirborne(
            definition, ground + 1500.0, 120.0, heading, east, north);
    }

    private static Vec3 Position(ServerPlayer player) => player.Globe?.PositionEcef ?? player.Sim.State.Position;

    private static NetPlayerState PlayerState(ServerPlayer player)
    {
        NetPlayerState state = NetPlayerState.FromSimulator(player.Id, player.Sim, player.AircraftType);
        if (player.Globe is { } flight)
        {
            state.Position = GlobeNetProtocol.QuantizePosition(flight.PositionEcef);
            state.Velocity = flight.VelocityEcef;
            state.Orientation = flight.OrientationEcef;
        }
        return state;
    }

    private NetGlobeEntity[] GlobeEntities(Vec3 anchor)
    {
        var entities = new List<NetGlobeEntity>();
        void Add(ServerPlayer player, NetGlobeEntityKind kind, Vec3 position, Vec3 velocity)
        {
            if (entities.Count < GlobeNetProtocol.MaxEntities
                && (position - anchor).LengthSquared <= RelevanceMeters * RelevanceMeters)
                entities.Add(new(kind, player.Id, position, velocity));
        }
        // Prioritize long-lived released stores, then sample tracers from each pool.
        foreach (ServerPlayer player in _players.Values)
        {
            StoreSystem stores = player.Sim.Stores;
            int count = stores.FallingCount;
            for (int i = 0; i < count; i++)
                Add(player, NetGlobeEntityKind.Store, stores.FallingPositionAt(i), stores.FallingVelocityAt(i));
        }
        foreach (ServerPlayer player in _players.Values)
        {
            var rounds = player.Sim.Weapons.Projectiles;
            for (int i = rounds.Count - 1; i >= 0; i -= 5)
                Add(player, NetGlobeEntityKind.Round, rounds[i].Position, rounds[i].Velocity);
            if (player.Gunner is { } gunner)
                for (int slot = 0; slot < gunner.ProjectileCapacity; slot++)
                    if (gunner.TryGetProjectile(slot, out int id, out Vec3 position, out Vec3 velocity)
                        && id % 5 == 0)
                        Add(player, NetGlobeEntityKind.Round, position, velocity);
        }
        return entities.ToArray();
    }

    private void SendDestructionPacket(long peerId, byte[] packet)
    {
        _multiplayer.SendBytes(
            packet, (int)peerId, MultiplayerPeer.TransferModeEnum.Unreliable,
            DestructionNetProtocol.DestructionChannel);
        _bytesThisSecond += packet.Length;
        _destructionBytesThisSecond += packet.Length;
        if (_players.TryGetValue(peerId, out ServerPlayer? player))
        {
            player.DestructionBytes += packet.Length;
            player.DestructionPackets++;
            player.DestructionBytesThisSecond += packet.Length;
        }
    }

    private void BroadcastCosmeticDetonation(ServerPlayer owner, DetonationEvent det)
    {
        double localE = det.Position.X;
        double localN = det.Position.Y;
        if (IsGlobe)
        {
            if (!GlobeStructureImpactAdapter.TryEcefToTheatreLocal(
                    det.Position, GlobeOrigin!, GlobeRender.Datum, out Vec3 local))
            {
                return;
            }

            localE = local.X;
            localN = local.Y;
        }

        var wire = NetStructureDetonation.FromEvent(in det, IsGlobe);
        _destructionScheduler.BroadcastDetonation(in wire, localE, localN, SendDestructionPacket); ForwardLivingWorldDetonation(in det);

        if (DestructionNetTest)
        {
            int cx = (int)System.Math.Floor(localE / WorldDestructionState.CellSizeMeters);
            int cy = (int)System.Math.Floor(localN / WorldDestructionState.CellSizeMeters);
            uint rev = _destructionState.GetCellRevision(cx, cy);
            int tracked = _destructionState.GetCellTrackedCount(cx, cy);
            int razedBits = _destructionState.GetRazedMask(cx, cy).PopCount();
            ulong cellHash = _destructionState.CellWireStateHash(cx, cy);
            ulong wireHash = _destructionState.WireStateHash();
            GD.Print(FormattableString.Invariant(
                $"[destruction-server] detonation player={owner.Id} cell=({cx},{cy}) rev={rev} tracked={tracked} razed={razedBits} cellHash={cellHash:X16} wireHash={wireHash:X16} ms={DateTimeOffset.UtcNow.ToUnixTimeMilliseconds()}"));
        }
    }

    private void TickDestructionSync()
    {
        if (_players.Count == 0)
        {
            return;
        }

        foreach ((long peerId, ServerPlayer player) in _players)
        {
            Vec3 pos = player.Sim.State.Position;
            Vec3 vel = player.Sim.State.VelocityEnu;
            IGroundSurface surface = player.GlobeGround?.Surface ?? _map;
            double agl = System.Math.Max(0.0, pos.Z - surface.HeightAt(pos.X, pos.Y));
            _destructionScheduler.UpdatePeerPose(peerId, pos.X, pos.Y, agl, vel.X, vel.Y);
        }

        _destructionScheduler.Tick(
            _simStep / 240.0,
            NetworkTick * DestructionTickInterval,
            _destructionState,
            SendDestructionPacket); TickLivingWorldSync();
    }

    private void Broadcast()
    {
        if (_players.Count == 0) { return; }
        _broadcastPlayers.Clear();
        _broadcastPeerIds.Clear();
        foreach ((long peerId, ServerPlayer player) in _players)
        {
            if (_broadcastPlayers.Count >= MaxPlayers)
            {
                break;
            }

            int idx = _broadcastPlayers.Count;
            _broadcastPlayers.Add(player);
            _broadcastPeerIds.Add(peerId);
            _playerStatesScratch[idx] = PlayerState(player);
            _relevanceInputs[idx] = new NetPeerRelevanceInput
            {
                PlayerId = player.Id,
                Position = Position(player),
                PriorityEvent = player.PendingPriorityEvent,
            };
        }

        int count = _broadcastPlayers.Count;
        ReadOnlySpan<NetPeerRelevanceInput> candidateSpan = _relevanceInputs.AsSpan(0, count);
        Span<int> selectedSpan = _selectedIndicesScratch.AsSpan(0, count);

        // Tiered interest management: each client receives itself at 30 Hz plus
        // peers scheduled across Tier 0 (30 Hz), Tier 1 (10 Hz), and Tier 2 (3 Hz).
        for (int r = 0; r < count; r++)
        {
            ServerPlayer recipient = _broadcastPlayers[r];
            // Joins and leaves re-broadcast a tick; a second version would corrupt the delta baseline.
            if (recipient.History.ContainsKey(_tick)) { continue; }
            long peerId = _broadcastPeerIds[r];
            int selectedCount = _relevanceScheduler.SelectForRecipient(
                _tick, r, candidateSpan, selectedSpan);
            var states = new NetPlayerState[selectedCount];
            for (int k = 0; k < selectedCount; k++)
            {
                states[k] = _playerStatesScratch[selectedSpan[k]];
            }

            var snapshot = new NetSnapshot
            {
                Tick = _tick,
                SelfId = recipient.Id,
                Anchor = recipient.Globe is { } flight
                    ? GlobeNetProtocol.QuantizePosition(flight.PositionEcef) : recipient.Sim.State.Position,
                Players = states,
            };

            // Acknowledge-based delta: the client tells us the newest snapshot it has.
            // Send a full keyframe when it has none, every second, or when the acked
            // snapshot is no longer in our history.
            NetSnapshot? baseline = null;
            bool hasBaseline = recipient.LastAckTick != 0
                && _tick % 30 != 0
                && recipient.History.TryGetValue(recipient.LastAckTick, out baseline);
            byte[] data = IsGlobe
                ? GlobeNetProtocol.Encode(snapshot, baseline, GlobeEntities(snapshot.Anchor))
                : hasBaseline
                ? NetProtocol.EncodeSnapshotDelta(snapshot, baseline!)
                : NetProtocol.EncodeSnapshot(snapshot);

            _multiplayer.SendBytes(
                data, (int)peerId, MultiplayerPeer.TransferModeEnum.Unreliable, 1);
            _bytesThisSecond += data.Length;
            recipient.SnapshotBytes += data.Length;
            recipient.SnapshotPackets++;
            if (hasBaseline)
            {
                _deltaSent++;
            }
            else
            {
                _fullSent++;
            }

            recipient.History[_tick] = snapshot;
            if (recipient.History.Count > 90)
            {
                uint oldest = _tick > 90 ? _tick - 90 : 0;
                _staleTicksScratch.Clear();
                foreach (uint tick in recipient.History.Keys)
                {
                    if (tick < oldest)
                    {
                        _staleTicksScratch.Add(tick);
                    }
                }

                for (int s = 0; s < _staleTicksScratch.Count; s++)
                {
                    recipient.History.Remove(_staleTicksScratch[s]);
                }
            }
        }

        for (int i = 0; i < count; i++)
        {
            ServerPlayer src = _broadcastPlayers[i];
            if (src.Sim.AirframeDamage.Revision != src.LastBroadcastDamageRev)
            {
                src.LastBroadcastDamageRev = src.Sim.AirframeDamage.Revision;
                var frame = NetProtocol.NetAirframeDamage.PopulateFrom(
                    src.Id, src.Sim.AirframeDamage);
                byte[] pkt = NetProtocol.EncodeAirframeDamage(frame);
                for (int r = 0; r < count; r++)
                {
                    _multiplayer.SendBytes(
                        pkt, (int)_broadcastPeerIds[r], MultiplayerPeer.TransferModeEnum.Reliable, 0);
                    _bytesThisSecond += pkt.Length;
                }
            }
            src.PendingPriorityEvent = false;
        }
    }
}
