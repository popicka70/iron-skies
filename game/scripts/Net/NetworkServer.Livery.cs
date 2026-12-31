using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Net;

namespace IronSkies.Game.Net;

public sealed partial class NetworkServer
{
    private bool TryHandlePendingLiveryPacket(PendingPeer pending, byte[] packet)
    {
        if (!NetProtocol.TryDecodePlayerLivery(packet, out _, out AircraftLiverySelection sel))
        {
            return false;
        }

        pending.Livery = sel.Normalized();
        return true;
    }

    private bool TryHandleInFlightLiveryPacket(long peerId, ServerPlayer player, byte[] packet)
    {
        if (!NetProtocol.TryDecodePlayerLivery(packet, out _, out AircraftLiverySelection sel))
        {
            return false;
        }

        player.Livery = sel.Normalized();
        BroadcastPlayerLivery(player.Id, player.Livery, excludePeerId: peerId);
        return true;
    }

    private void SyncPlayerLiveriesOnJoin(long newPeerId, ServerPlayer newPlayer, AircraftLiverySelection initialLivery)
    {
        newPlayer.Livery = initialLivery.Normalized();

        // Send all existing players' active liveries to the newly joined peer.
        foreach (ServerPlayer existing in _players.Values)
        {
            if (existing.Id == newPlayer.Id || existing.Livery.IsEmpty)
            {
                continue;
            }

            _multiplayer.SendBytes(
                NetProtocol.EncodePlayerLivery(existing.Id, existing.Livery),
                (int)newPeerId,
                MultiplayerPeer.TransferModeEnum.Reliable,
                0);
        }

        // Relay the newly joined player's livery to all other connected peers.
        if (!newPlayer.Livery.IsEmpty)
        {
            BroadcastPlayerLivery(newPlayer.Id, newPlayer.Livery, excludePeerId: newPeerId);
        }
    }

    private void BroadcastPlayerLivery(byte playerId, AircraftLiverySelection selection, long excludePeerId)
    {
        if (selection.IsEmpty)
        {
            return;
        }

        byte[] packet = NetProtocol.EncodePlayerLivery(playerId, selection);
        foreach ((long peerId, _) in _players)
        {
            if (peerId == excludePeerId)
            {
                continue;
            }

            _multiplayer.SendBytes(packet, (int)peerId, MultiplayerPeer.TransferModeEnum.Reliable, 0);
        }
    }
}
