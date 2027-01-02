using System;
using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Net;
using IronSkies.Game.World;

namespace IronSkies.Game.Net;

/// <summary>
/// Thin ENet client: sends input frames at 30 Hz and raises decoded welcome/snapshot
/// events. Prediction, interpolation and presentation live in the scene.
/// </summary>
public sealed partial class NetworkClient : Node
{
    public event Action<byte, NetPlayerState>? WelcomeReceived;
    public event Action<byte[]>? SnapshotPacketReceived;
    public event Action<string>? AuthenticationFailed;

    /// <summary>Raised when the server's legacy weather preset + session seed arrive (spec 0012 step 7).</summary>
    public event Action<NetWeather>? WeatherReceived;

    /// <summary>Raised when the server's full regional weather-map preset + session seed arrive (spec 0024 Phase 2).</summary>
    public event Action<NetWeatherMap>? WeatherMapReceived;
    public event Action<byte>? WeatherVersionMismatch;

    /// <summary>Server-owned defensive-gun fire event (spec 0011 S2b goal 4), for the tracer/flash.</summary>
    public event Action<NetGunnerFire>? GunnerFireReceived;

    /// <summary>Destruction protocol version & source-pin compatibility handshake (spec 0022 D3.3).</summary>
    public event Action<NetStructureCompat>? StructureCompatReceived;

    /// <summary>Raw Channel 2 destruction packet (types 18..21, 23; spec 0022 D3.3).</summary>
    public event Action<byte[]>? DestructionPacketReceived;

    /// <summary>Server operator notice or kick/ban reason text (type 27).</summary>
    public event Action<string>? ServerNoticeReceived;

    /// <summary>Server authoritative celestial time-of-day and day-of-year (type 28).</summary>
    public event Action<NetProtocol.NetSessionTime>? SessionTimeReceived;

    /// <summary>Server authoritative 32-part structural damage & systems delta (type 29, Ch2 reliable).</summary>
    public event Action<NetProtocol.NetAirframeDamage>? AirframeDamageReceived;

    /// <summary>Server authoritative extended quantized damage &amp; fire delta (type 56, Ch1 unreliable, Spec 0160).</summary>
    public event Action<NetAirframeDamageExt>? AirframeDamageExtReceived;

    /// <summary>Server relayed player modular livery selection (type 59, Ch0 reliable, ADR-0073 / Spec 0178).</summary>
    public event Action<byte, AircraftLiverySelection>? PlayerLiveryReceived;

    public bool Connected { get; private set; }
    public bool Failed { get; private set; }
    public bool Joined { get; private set; }
    public string Address { get; private set; } = "";
    public int Port { get; private set; }
    public uint LastAckTick { get; private set; }

    private SceneMultiplayer _multiplayer = null!;
    private string _password = string.Empty;
    private string _callsign = string.Empty;
    private AircraftLiverySelection _localLivery = AircraftLiverySelection.Empty;
    private byte _aircraftType;
    private bool _authFailed;
    private uint _sequence;
    private uint _bombingSequence;
    private readonly byte[] _bombingBuffer = new byte[BombingNetProtocol.PacketSize];
    private BombingInputFrame _lastSentBombingFrame;
    private bool _hasSentBombingFrame;
    private uint _systemsSequence;
    private readonly byte[] _systemsBuffer = new byte[DamageExtNetProtocol.InputSystemsSize];
    private SystemsInputFrame _lastSentSystemsFrame;
    private bool _hasSentSystemsFrame;
    private byte _latchedEngineFeatherMask;
    private bool _hasLatchedEngineFeatherMask;
    private int _systemsTailResendsRemaining;
    private double _systemsKeepaliveAccum;
    private double _sendTimer;
    private double _timeSinceSend;
    internal bool Globe { get; init; }
    internal string GlobeLoadout { get; private set; } = "";

    public void Start(
        string address, int port, string? password = null, byte aircraftType = 0,
        string? callsign = null, AircraftLiverySelection? livery = null)
    {
        Address = address;
        Port = port;
        _password = password ?? string.Empty;
        string? effectiveCallsign = !string.IsNullOrWhiteSpace(callsign) ? callsign : GameSettings.PlayerCallsign;
        _callsign = NetAccessControl.TryNormalizeCallsign(effectiveCallsign, out string normalizedCallsign)
            ? normalizedCallsign
            : string.Empty;
        _localLivery = livery?.Normalized() ?? AircraftLiverySelection.Empty;
        _aircraftType = aircraftType;
        InitOidcForStart(callsign);
        InitOnlineOpsForStart();
        if (HasReadyRoomShotFlag())
        {
            return;
        }

        if (!AttachFreshPeerConnection())
        {
            return;
        }

        GD.Print($"Connecting to {address}:{port} ...");
    }

    private bool AttachFreshPeerConnection()
    {
        DetachMultiplayerSignals();
        _sequence = 0;
        _systemsSequence = 0;
        ResetSystemsInputState();
        _sendTimer = 0.0;
        var peer = new ENetMultiplayerPeer();
        Error error = peer.CreateClient(Address, Port, LivingWorldChannelCount);
        if (error != Error.Ok)
        {
            Failed = true;
            GD.PushError($"Could not connect to {Address}:{Port}: {error}");
            return false;
        }

        Multiplayer.MultiplayerPeer = peer;
        _multiplayer = (SceneMultiplayer)Multiplayer;
        _multiplayer.ConnectedToServer += OnConnected;
        _multiplayer.ConnectionFailed += OnConnectionFailed;
        _multiplayer.ServerDisconnected += OnServerDisconnected;
        _multiplayer.PeerPacket += OnPeerPacket;
        return true;
    }

    private void DetachMultiplayerSignals()
    {
        if (_multiplayer is null)
        {
            return;
        }

        _multiplayer.ConnectedToServer -= OnConnected;
        _multiplayer.ConnectionFailed -= OnConnectionFailed;
        _multiplayer.ServerDisconnected -= OnServerDisconnected;
        _multiplayer.PeerPacket -= OnPeerPacket;
    }

    public override void _ExitTree()
    {
        Disconnect();
    }

    public void Disconnect()
    {
        CancelOidcOperations();
        ResetOnlineOpsState();
        Connected = false;
        Joined = false;
        _authFailed = true; // The caller shows the reason; do not report a wrong password over it.
        DetachMultiplayerSignals();
        Multiplayer.MultiplayerPeer?.Close();
    }

    /// <summary>
    /// Sends the type-15 input frame carrying all three trim axes, differential brakes,
    /// and store flags at an exact 30.0 Hz cadence (<c>_sendTimer -= 1/30</c>, zero beat drift;
    /// ADR-0066 Pillar 2). Legacy type-1/12/14 encoders remain available for old-client fixtures;
    /// the server decoder accepts all four.
    /// </summary>
    public void SendControls(Controls controls, double delta, uint ackTick) =>
        TrySendControls(controls, delta, ackTick, out _);

    /// <summary>
    /// Sends a control frame when the 30.0 Hz accumulator is due and outputs the sent
    /// input sequence number so the caller can record it in <see cref="ClientPredictionBuffer"/>.
    /// </summary>
    public bool TrySendControls(
        Controls controls, double delta, uint ackTick, out uint sentSequence)
    {
        sentSequence = 0;
        const double sendInterval = 1.0 / 30.0;
        _sendTimer += delta;
        if (!Connected || _sendTimer < sendInterval)
        {
            return false;
        }

        _sendTimer -= sendInterval;
        if (_sendTimer > sendInterval * 2.0)
        {
            _sendTimer = sendInterval;
        }

        LastAckTick = ackTick;
        controls = ApplyOnlineOpsControlOverride(controls);
        sentSequence = ++_sequence;
        var frame = new NetControlFrame(sentSequence, ackTick, controls);
        byte[] data = NetProtocol.EncodeInputBrakes(frame);
        _multiplayer.SendBytes(data, 1, MultiplayerPeer.TransferModeEnum.Unreliable, 1);
        SendSystemsInputIfChanged(in controls);
        return true;
    }

    /// <summary>
    /// Sends one type-15 control frame immediately at an exact 8-substep (30.000 Hz) physics boundary,
    /// keeping client predicted frames 1-to-1 aligned with the server's <c>SimStepsPerTick = 8</c>
    /// regardless of render frame rate.
    /// </summary>
    public bool SendControlsNow(Controls controls, uint ackTick, out uint sentSequence)
    {
        sentSequence = 0;
        if (!Connected || _multiplayer is null)
        {
            return false;
        }

        _sendTimer = 0.0;
        LastAckTick = ackTick;
        controls = ApplyOnlineOpsControlOverride(controls);
        sentSequence = ++_sequence;
        var frame = new NetControlFrame(sentSequence, ackTick, controls);
        byte[] data = NetProtocol.EncodeInputBrakes(frame);
        _multiplayer.SendBytes(data, 1, MultiplayerPeer.TransferModeEnum.Unreliable, 1);
        SendSystemsInputIfChanged(in controls);
        return true;
    }

    /// <summary>
    /// Sends standalone Spec 0160 aircraft systems input (<see cref="DamageExtNetProtocol.TypeInputSystems"/> = 57,
    /// 10 B) carrying fuel selector, crossfeed, boost pumps, fuel shutoff, feathering, and per-engine extinguishers.
    /// </summary>
    public void SendSystemsInput(in SystemsInputFrame frame)
    {
        if (!Connected || !Joined || _multiplayer is null)
        {
            return;
        }

        uint seq = frame.Sequence == 0 ? ++_systemsSequence : frame.Sequence;
        SystemsInputFrame stamped = frame with { Sequence = seq };
        DamageExtNetProtocol.EncodeInputSystems(in stamped, _systemsBuffer);
        _lastSentSystemsFrame = stamped;
        _hasSentSystemsFrame = true;
        _multiplayer.SendBytes(
            _systemsBuffer, 1, MultiplayerPeer.TransferModeEnum.Unreliable,
            DamageExtNetProtocol.SystemsInputChannel);
    }

    /// <summary>Resets latched systems input state on welcome, respawn, or reconnect (Spec 0160).</summary>
    public void ResetSystemsInputState()
    {
        _hasSentSystemsFrame = false;
        _latchedEngineFeatherMask = 0;
        _hasLatchedEngineFeatherMask = false;
        _systemsTailResendsRemaining = 0;
        _systemsKeepaliveAccum = 0.0;
    }

    /// <summary>
    /// Sends <see cref="DamageExtNetProtocol.TypeInputSystems"/> on change with UDP loss resilience:
    /// retains latched feathering across periodic control sends, bursts 6 redundant frames over ~200 ms
    /// on any state transition (including return-to-default / extinguisher release), and refreshes at ~4 Hz
    /// while any non-default systems setting remains active (0 B/s when all systems controls are default).
    /// </summary>
    public void SendSystemsInputIfChanged(
        in Controls controls, byte engineFeatherMask = 0, bool featherMaskValid = false)
    {
        if (featherMaskValid)
        {
            _latchedEngineFeatherMask = engineFeatherMask;
            _hasLatchedEngineFeatherMask = true;
        }

        byte effectiveFeatherMask = _hasLatchedEngineFeatherMask ? _latchedEngineFeatherMask : (byte)0;
        bool effectiveFeatherValid = _hasLatchedEngineFeatherMask;
        SystemsInputFrame candidate = SystemsInputFrame.FromControls(
            0u, in controls, effectiveFeatherMask, effectiveFeatherValid);
        bool isDefault = candidate.FuelSelector == FuelSelectorMode.All
            && !candidate.Crossfeed
            && candidate.BoostPumpMask == Controls.BoostPumpAllOn
            && candidate.EngineFuelShutoffMask == 0
            && candidate.EngineFeatherMask == 0
            && candidate.EngineExtinguishMask == 0
            && candidate.Flags == 0;

        if (!_hasSentSystemsFrame)
        {
            if (isDefault)
            {
                return;
            }
            _systemsTailResendsRemaining = 5;
            _systemsKeepaliveAccum = 0.0;
            SendSystemsInput(in candidate);
            return;
        }

        if (!candidate.PayloadEquals(in _lastSentSystemsFrame))
        {
            _systemsTailResendsRemaining = 5;
            _systemsKeepaliveAccum = 0.0;
            SendSystemsInput(in candidate);
            return;
        }

        if (_systemsTailResendsRemaining > 0)
        {
            _systemsTailResendsRemaining--;
            SendSystemsInput(in candidate);
            return;
        }

        if (!isDefault)
        {
            _systemsKeepaliveAccum += 1.0 / 30.0;
            if (_systemsKeepaliveAccum >= 0.25)
            {
                _systemsKeepaliveAccum = 0.0;
                SendSystemsInput(in candidate);
            }
        }
    }

    /// <summary>
    /// Sends the standalone Spec 0061 bombing-control frame (<see cref="BombingNetProtocol.TypeInputBombing"/> = 30)
    /// alongside legacy type-15 frames. Server remains authoritative for store release and bay interlocks.
    /// </summary>
    public void SendBombingInput(in BombingInputFrame frame)
    {
        if (!Connected || !Joined || _multiplayer is null)
        {
            return;
        }

        uint seq = frame.Sequence == 0 ? ++_bombingSequence : frame.Sequence;
        BombingInputFrame stamped = frame with { Sequence = seq };
        BombingNetProtocol.Encode(in stamped, _bombingBuffer);
        _lastSentBombingFrame = stamped;
        _hasSentBombingFrame = true;
        _multiplayer.SendBytes(_bombingBuffer, 1, MultiplayerPeer.TransferModeEnum.Unreliable, 1);
    }

    /// <summary>Sends a bombing-control packet only when any control field changed since the last send.</summary>
    public void SendBombingInputIfChanged(in BombingInputFrame frame)
    {
        if (_hasSentBombingFrame
            && (frame with { Sequence = _lastSentBombingFrame.Sequence }) == _lastSentBombingFrame)
        {
            return;
        }

        SendBombingInput(in frame);
    }

    /// <summary>Updates a remote aircraft's per-peer pose interpolator from a decoded snapshot sample.</summary>
    public static void PushRemotePoseSample(
        ref RemotePoseInterpolator interpolator, uint serverTick, double nowSeconds, NetPlayerState state) =>
        interpolator.PushSample(serverTick, nowSeconds, state);

    /// <summary>Evaluates a smoothly interpolated remote aircraft pose at <paramref name="nowSeconds"/>.</summary>
    public static RemotePose EvaluateRemotePose(
        in RemotePoseInterpolator interpolator, double nowSeconds) =>
        interpolator.Evaluate(nowSeconds);

    /// <summary>Sends the client's destruction compatibility handshake on Channel 0 reliable.</summary>
    public void SendStructureCompat(byte[] data)
    {
        if (!Connected || _multiplayer is null)
        {
            return;
        }

        _multiplayer.SendBytes(data, 1, MultiplayerPeer.TransferModeEnum.Reliable, 0);
    }

    /// <summary>Sends a client destruction revision ack on Channel 2 unreliable.</summary>
    public void SendStructureAck(byte[] data)
    {
        if (!Connected || !Joined || _multiplayer is null)
        {
            return;
        }

        _multiplayer.SendBytes(
            data, 1, MultiplayerPeer.TransferModeEnum.Unreliable,
            DestructionNetProtocol.DestructionChannel);
    }

    public void SendLocalLivery(AircraftLiverySelection selection)
    {
        _localLivery = selection.Normalized();
        if (!Connected || _multiplayer is null || _localLivery.IsEmpty)
        {
            return;
        }

        _multiplayer.SendBytes(
            NetProtocol.EncodePlayerLivery(0, _localLivery), 1,
            MultiplayerPeer.TransferModeEnum.Reliable, 0);
    }

    private void OnConnected()
    {
        Connected = true;
        if (_callsign.Length > 0)
        {
            _multiplayer.SendBytes(
                NetProtocol.EncodeCallsign(_callsign), 1,
                MultiplayerPeer.TransferModeEnum.Reliable, 0);
        }

        if (!_localLivery.IsEmpty)
        {
            _multiplayer.SendBytes(
                NetProtocol.EncodePlayerLivery(0, _localLivery), 1,
                MultiplayerPeer.TransferModeEnum.Reliable, 0);
        }

        _multiplayer.SendBytes(
            Globe ? GlobeNetProtocol.EncodeJoin(_aircraftType)
                : NetProtocol.EncodeJoinRequest(_aircraftType), 1,
            MultiplayerPeer.TransferModeEnum.Reliable, 0);
        GD.Print($"Connected to {Address}:{Port} as peer {_multiplayer.GetUniqueId()}");
    }

    private void OnConnectionFailed()
    {
        Failed = true;
        GD.PushError($"Connection to {Address}:{Port} failed");
    }

    private void OnServerDisconnected()
    {
        Connected = false;
        if (_oidcSuppressDisconnectError || _oidcRefreshInFlight)
        {
            return;
        }

        if (Joined || InReadyRoom)
        {
            Joined = false;
            InReadyRoom = false;
            GD.Print("Disconnected from server");
        }
        else if (!_authFailed)
        {
            string message = Globe
                ? "Disconnected before joining a compatible --globe server."
                : "Disconnected before joining (wrong password?)";
            GD.PushError(message);
            AuthenticationFailed?.Invoke(message);
        }
    }

    private void OnPeerPacket(long peerId, byte[] packet)
    {
        if (packet.Length == 0)
        {
            return;
        }

        using PerfTrace.MainSpan span = PerfTrace.PacketSpan(packet[0]);
        switch (packet[0])
        {
            case NetProtocol.TypeAuthRequest when NetProtocol.TryDecodeAuthRequest(
                packet, out byte[] salt):
                // The server only asks for this when it is password-protected.
                byte[] hash = NetAuth.ComputeResponse(salt, NetAuth.HashPassword(_password));
                _multiplayer.SendBytes(
                    NetProtocol.EncodeAuthResponse(hash), 1,
                    MultiplayerPeer.TransferModeEnum.Reliable, 0);
                GD.Print("Responded to server password challenge");
                break;

            case NetProtocol.TypeAuthFailed when NetProtocol.TryDecodeAuthFailed(
                packet, out byte reason):
                if (TryHandleOidcAuthFailed(reason))
                {
                    break;
                }

                Failed = true;
                _authFailed = true;
                string message = reason switch
                {
                    NetProtocol.AuthFailWrongPassword => $"Incorrect password for {Address}:{Port}",
                    GlobeNetProtocol.RequiresGlobe => "World frame mismatch: server requires --globe.",
                    GlobeNetProtocol.RequiresFlat => "World frame mismatch: connect without --globe.",
                    GlobeNetProtocol.WrongVersion => "Incompatible globe protocol version.",
                    GlobeNetProtocol.GlobeUniversalMode => "World frame mismatch: server requires universal globe (--universal-globe).",
                    DestructionNetProtocol.IncompatibleVersionReason => "Incompatible destruction protocol version.",
                    NetProtocol.AuthFailBanned => $"Banned from {Address}:{Port}",
                    NetProtocol.AuthFailNotWhitelisted => $"Not whitelisted on {Address}:{Port}",
                    NetProtocol.AuthFailKicked => $"Kicked from {Address}:{Port}",
                    _ => $"Authentication failed ({reason})",
                };
                GD.PushError(message);
                AuthenticationFailed?.Invoke(message);
                break;

            case NetProtocol.TypeServerNotice when NetProtocol.TryDecodeServerNotice(
                packet, out string notice):
                GD.Print($"[server-notice] {notice}");
                ServerNoticeReceived?.Invoke(notice);
                break;

            case NetProtocol.TypeWelcome when !Globe && NetProtocol.TryDecodeWelcome(
                packet, out byte playerId, out NetPlayerState state):
                Joined = true;
                WelcomeReceived?.Invoke(playerId, state);
                break;

            case GlobeNetProtocol.TypeWelcome when Globe && GlobeNetProtocol.TryDecodeWelcome(
                packet, out byte globeId, out NetPlayerState ecef, out string loadout):
                GlobeLoadout = loadout;
                Joined = true;
                WelcomeReceived?.Invoke(globeId, ecef);
                break;

            case NetProtocol.TypeWeather when NetProtocol.TryDecodeWeather(
                packet, out NetWeather weather):
                WeatherReceived?.Invoke(weather);
                break;

            case NetProtocol.TypeWeatherMap when WeatherNetProtocol.IsOtherVersion(packet, out byte weatherVersion):
                WeatherVersionMismatch?.Invoke(weatherVersion);
                break;

            case NetProtocol.TypeWeatherMap when WeatherNetProtocol.TryDecode(
                packet, out NetWeatherMap weatherMap):
                WeatherMapReceived?.Invoke(weatherMap);
                break;

            case NetProtocol.TypeSessionTime when NetProtocol.TryDecodeSessionTime(
                packet, out NetProtocol.NetSessionTime sessionTime):
                SessionTimeReceived?.Invoke(sessionTime);
                break;

            case NetProtocol.TypeAirframeDamage when NetProtocol.TryDecodeAirframeDamage(
                packet, out NetProtocol.NetAirframeDamage airframeDamage):
                AirframeDamageReceived?.Invoke(airframeDamage);
                break;

            case DamageExtNetProtocol.TypeAirframeDamageExt when DamageExtNetProtocol.TryDecodeAirframeDamageExt(
                packet, out NetAirframeDamageExt airframeDamageExt):
                AirframeDamageExtReceived?.Invoke(airframeDamageExt);
                break;

            case NetProtocol.TypePlayerLivery when NetProtocol.TryDecodePlayerLivery(
                packet, out byte liveryPlayerId, out AircraftLiverySelection liverySelection):
                PlayerLiveryReceived?.Invoke(liveryPlayerId, liverySelection);
                break;

            case NetProtocol.TypeGunnerFire when NetProtocol.TryDecodeGunnerFire(
                packet, out NetGunnerFire fire):
                GunnerFireReceived?.Invoke(fire);
                break;

            case NetProtocol.TypeSnapshot:
            case NetProtocol.TypeSnapshotDelta:
            case NetProtocol.TypeSnapshotMulti:
            case NetProtocol.TypeSnapshotDeltaMulti:
            case GlobeNetProtocol.TypeSnapshot:
                SnapshotPacketReceived?.Invoke(packet);
                break;

            case DestructionNetProtocol.TypeStructCompat when DestructionNetProtocol.TryDecodeCompat(
                packet, out NetStructureCompat compat):
                StructureCompatReceived?.Invoke(compat);
                break;

            case DestructionNetProtocol.TypeStructCellDelta:
            case DestructionNetProtocol.TypeStructCellFull:
            case DestructionNetProtocol.TypeStructBlockSummary:
            case DestructionNetProtocol.TypeStructLandmarks:
            case DestructionNetProtocol.TypeStructDetonation:
            case DestructionNetProtocol.TypeStructSegmented:
                DestructionPacketReceived?.Invoke(packet);
                break;

            default:
                if (!DispatchOnlineOpsPacket(packet) && !DispatchOidcPacket(packet))
                {
                    DispatchLivingWorldPacket(packet);
                }
                break;
        }
    }
}
