using System;
using System.Collections.Generic;
using System.Threading;
using Godot;
using IronSkies.FlightModel.Net;

namespace IronSkies.Game.Net;

public sealed partial class NetworkServer
{
    /// <summary>
    /// A joining client loads the world around its spawn on the main thread and cannot answer
    /// meanwhile. The server waits at least this long until its first control input.
    /// </summary>
    private const int JoinSilenceLimitMs = 30_000;

    /// <summary>ENet's default minimum; ENet waits longer when the measured latency was high.</summary>
    private const int FlightSilenceLimitMs = 5_000;

    private const int EnetTimeoutLimit = 32;
    private const int EnetTimeoutMaximumMs = 30_000;

    private void SetPeerSilenceLimit(long peerId, int milliseconds) =>
        _enetPeer?.GetPeer((int)peerId)?.SetTimeout(EnetTimeoutLimit, milliseconds, EnetTimeoutMaximumMs);

    private string GetPeerIp(long peerId)
    {
        try
        {
            ENetPacketPeer? peer = _enetPeer?.GetPeer((int)peerId);
            return peer?.GetRemoteAddress() ?? string.Empty;
        }
        catch
        {
            return string.Empty;
        }
    }

    public IReadOnlyList<ConnectedPeerInfo> GetConnectedPeers()
    {
        var list = new List<ConnectedPeerInfo>(TotalConnectedPlayerCount);
        foreach ((long peerId, ServerPlayer player) in _players)
        {
            list.Add(new ConnectedPeerInfo(
                peerId,
                player.Id,
                player.Callsign,
                player.RemoteIp,
                player.Definition.Id));
        }

        AppendOnlineOpsLobbyConnectedPeers(list);
        return list;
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

        SendNoticeToOnlineOpsLobbyOnlyPeers(packet);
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
            if (TryHandleSecurityAdminConsoleCommand(commandLine, out string secOut))
            {
                GD.Print($"[admin] {secOut}");
                continue;
            }

            AdminCommandResult result = ServerAdminCommands.Execute(commandLine, this);
            string trimmed = commandLine.Trim();
            if (trimmed.StartsWith("unban ", StringComparison.OrdinalIgnoreCase))
            {
                string unbanTarget = trimmed["unban ".Length..].Trim();
                if (ClearAutoBanFromUnbanTarget(unbanTarget, "console") && !result.Ok)
                {
                    GD.Print($"[admin] Cleared auto-ban for '{unbanTarget}'.");
                    continue;
                }
            }

            GD.Print($"[admin] {result.Output}");
        }

        _registryReporter?.UpdateState(TotalConnectedPlayerCount, EffectiveWhitelistEnabled);
    }
}
