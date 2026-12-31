using System.Collections.Generic;
using IronSkies.FlightModel.Aircraft;

namespace IronSkies.Game;

public sealed partial class MultiplayerMain
{
    private readonly Dictionary<byte, AircraftLiverySelection> _remoteLiveries = new();

    private void OnPlayerLiveryReceived(byte playerId, AircraftLiverySelection selection)
    {
        if (playerId == _localId)
        {
            return;
        }

        _remoteLiveries[playerId] = selection;
        if (_remotes.TryGetValue(playerId, out RemotePlayer? remote) && remote.Visual is not null)
        {
            remote.Visual.ApplyLivery(selection);
        }
    }

    private void ApplyRemoteLiveryIfKnown(byte playerId, AircraftVisual visual)
    {
        if (_remoteLiveries.TryGetValue(playerId, out AircraftLiverySelection selection))
        {
            visual.ApplyLivery(selection);
        }
    }
}
