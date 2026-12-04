using System;
using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Net;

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

    /// <summary>Raised when the server's weather preset + session seed arrive (spec 0012 step 7).</summary>
    public event Action<NetWeather>? WeatherReceived;

    /// <summary>Server-owned defensive-gun fire event (spec 0011 S2b goal 4), for the tracer/flash.</summary>
    public event Action<NetGunnerFire>? GunnerFireReceived;

    public bool Connected { get; private set; }
    public bool Failed { get; private set; }
    public bool Joined { get; private set; }
    public string Address { get; private set; } = "";
    public int Port { get; private set; }

    private SceneMultiplayer _multiplayer = null!;
    private string _password = string.Empty;
    private byte _aircraftType;
    private bool _authFailed;
    private uint _sequence;
    private double _sendTimer;
    private double _timeSinceSend;

    public void Start(
        string address, int port, string? password = null, byte aircraftType = 0)
    {
        Address = address;
        Port = port;
        _password = password ?? string.Empty;
        _aircraftType = aircraftType;

        var peer = new ENetMultiplayerPeer();
        Error error = peer.CreateClient(address, port);
        if (error != Error.Ok)
        {
            Failed = true;
            GD.PushError($"Could not connect to {address}:{port}: {error}");
            return;
        }

        Multiplayer.MultiplayerPeer = peer;
        _multiplayer = (SceneMultiplayer)Multiplayer;
        _multiplayer.ConnectedToServer += OnConnected;
        _multiplayer.ConnectionFailed += OnConnectionFailed;
        _multiplayer.ServerDisconnected += OnServerDisconnected;
        _multiplayer.PeerPacket += OnPeerPacket;

        GD.Print($"Connecting to {address}:{port} ...");
    }

    public override void _ExitTree()
    {
        Disconnect();
    }

    public void Disconnect()
    {
        Connected = false;
        Joined = false;
        Multiplayer.MultiplayerPeer?.Close();
    }

    /// <summary>
    /// Sends one input frame. When <paramref name="hasStores"/> is false the legacy
    /// 57-byte type-1 <see cref="NetProtocol.TypeInput"/> frame is sent (byte-identical
    /// to the pre-S5 path, so the net smoke test is unchanged); when the aircraft carries
    /// stores the type-12 frame adds the <c>Release</c>/<c>Jettison</c> flag bytes
    /// (spec 0011 S5 goal 4).
    /// </summary>
    public void SendControls(
        Controls controls, double delta, uint ackTick, bool hasStores = false)
    {
        _sendTimer += delta;
        if (!Connected || _sendTimer < 1.0 / 30.0)
        {
            return;
        }

        _sendTimer = 0.0;
        var frame = new NetControlFrame(++_sequence, ackTick, controls);
        byte[] data = hasStores
            ? NetProtocol.EncodeInputStores(frame)
            : NetProtocol.EncodeInput(frame);
        _multiplayer.SendBytes(data, 1, MultiplayerPeer.TransferModeEnum.Unreliable, 1);
    }

    private void OnConnected()
    {
        Connected = true;
        _multiplayer.SendBytes(
            NetProtocol.EncodeJoinRequest(_aircraftType), 1,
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
        if (Joined)
        {
            GD.Print("Disconnected from server");
        }
        else if (!_authFailed)
        {
            const string message = "Disconnected before joining (wrong password?)";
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
                Failed = true;
                _authFailed = true;
                string message = reason == 1
                    ? $"Incorrect password for {Address}:{Port}"
                    : $"Authentication failed ({reason})";
                GD.PushError(message);
                AuthenticationFailed?.Invoke(message);
                break;

            case NetProtocol.TypeWelcome when NetProtocol.TryDecodeWelcome(
                packet, out byte playerId, out NetPlayerState state):
                Joined = true;
                WelcomeReceived?.Invoke(playerId, state);
                break;

            case NetProtocol.TypeWeather when NetProtocol.TryDecodeWeather(
                packet, out NetWeather weather):
                WeatherReceived?.Invoke(weather);
                break;

            case NetProtocol.TypeGunnerFire when NetProtocol.TryDecodeGunnerFire(
                packet, out NetGunnerFire fire):
                GunnerFireReceived?.Invoke(fire);
                break;

            case NetProtocol.TypeSnapshot:
            case NetProtocol.TypeSnapshotDelta:
                SnapshotPacketReceived?.Invoke(packet);
                break;
        }
    }
}
