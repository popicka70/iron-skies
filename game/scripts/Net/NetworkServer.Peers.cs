using Godot;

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
}
