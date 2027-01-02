using System;
using Godot;
using IronSkies.FlightModel.Net;
using IronSkies.Game.World;

namespace IronSkies.Game.Net;

internal enum ServerModeResult
{
    Flat,
    Globe,
    GlobeSolomons,
    GlobeUniversal,

    /// <summary>The server answered, but not with its mode (banned, full). Join shows the reason.</summary>
    Refused,
    NoAnswer,
}

/// <summary>
/// Asks a server for its world frame before the client loads a world. It uses its own multiplayer
/// API, so the scene tree's peer stays untouched. The server creates no player for the query.
/// </summary>
internal sealed partial class ServerModeProbe : Node
{
    private const double TimeoutSeconds = 6.0;

    private readonly SceneMultiplayer _api = new();
    private readonly string _address;
    private readonly int _port;
    private readonly Action<ServerModeResult> _completed;
    private double _elapsed;
    private bool _connected;
    private bool _done;

    internal ServerModeProbe(string address, int port, Action<ServerModeResult> completed)
    {
        _address = address;
        _port = port;
        _completed = completed;
    }

    public override void _Ready()
    {
        var peer = new ENetMultiplayerPeer();
        Error error = peer.CreateClient(_address, _port, NetworkClient.LivingWorldChannelCount);
        if (error != Error.Ok)
        {
            GD.PushWarning($"[join] could not connect to {_address}:{_port}: {error}");
            Finish(ServerModeResult.NoAnswer);
            return;
        }

        _api.ConnectedToServer += OnConnected;
        _api.ConnectionFailed += OnConnectionFailed;
        _api.ServerDisconnected += OnServerDisconnected;
        _api.PeerPacket += OnPeerPacket;
        _api.RootPath = GetPath(); // Without a root path SceneMultiplayer drops every packet.
        _api.MultiplayerPeer = peer;
    }

    public override void _Process(double delta)
    {
        if (_done)
        {
            return;
        }

        _api.Poll();
        _elapsed += delta;
        if (!_done && _elapsed > TimeoutSeconds)
        {
            Finish(_connected ? ServerModeResult.Refused : ServerModeResult.NoAnswer);
        }
    }

    public override void _ExitTree()
    {
        _done = true;
        _api.MultiplayerPeer?.Close();
    }

    private void OnConnected()
    {
        _connected = true;
        _api.SendBytes(
            GlobeNetProtocol.EncodeModeQuery(), 1, MultiplayerPeer.TransferModeEnum.Reliable, 0);
    }

    private void OnConnectionFailed() => Finish(ServerModeResult.NoAnswer);

    private void OnServerDisconnected() => Finish(ServerModeResult.Refused);

    private void OnPeerPacket(long peerId, byte[] packet)
    {
        // OIDC servers send TypeAuthOidcChallenge (42) immediately on connect; ignore it
        // because the server answers GlobeNetProtocol.EncodeModeQuery() prior to OIDC auth.
        if (packet.Length > 0 && packet[0] == OidcNetProtocol.TypeAuthOidcChallenge)
        {
            return;
        }

        // A password challenge can arrive first; the server answers the query without it.
        if (NetProtocol.TryDecodeAuthFailed(packet, out byte reason))
        {
            if (GlobeNetProtocol.TryReadServerMode(reason, out bool globe, out string theatreId))
            {
                ServerModeResult res = !globe
                    ? ServerModeResult.Flat
                    : string.Equals(theatreId, TheatreCatalog.EarthGlobeId, StringComparison.OrdinalIgnoreCase)
                        ? ServerModeResult.GlobeUniversal
                        : string.Equals(theatreId, TheatreCatalog.SolomonsId, StringComparison.OrdinalIgnoreCase)
                            ? ServerModeResult.GlobeSolomons
                            : ServerModeResult.Globe;
                Finish(res);
            }
            else
            {
                Finish(ServerModeResult.Refused);
            }
        }
    }

    private void Finish(ServerModeResult result)
    {
        if (_done)
        {
            return;
        }

        _done = true;
        QueueFree();
        _completed(result);
    }
}
