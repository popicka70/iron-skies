using System;
using Godot;
using IronSkies.FlightModel.Net;

namespace IronSkies.Game.Net;

public sealed partial class NetworkClient
{
    public const int LivingWorldChannelCount = 4;

    /// <summary>Raw Channel 2 rail cut packet (type 31, ADR-0032).</summary>
    public event Action<byte[]>? RailPacketReceived;

    /// <summary>Raw Channel 2 AAA site state packet (type 32, ADR-0035).</summary>
    public event Action<byte[]>? AaaSitePacketReceived;

    /// <summary>Raw Channel 3 AAA fire/burst/lock event (type 33, ADR-0035).</summary>
    public event Action<byte[]>? AaaFireEventReceived;

    /// <summary>Raw Channel 3 AAA ballistic muzzle/tracer/airburst/beam event (type 58, Spec 0164 / ADR-0069).</summary>
    public event Action<byte[]>? AaaBallisticEventReceived;

    /// <summary>Raw Channel 3 multi-domain traffic entity packet (types 34..38, ADR-0036).</summary>
    public event Action<byte[]>? EntityPacketReceived;

    /// <summary>Raw Channel 2 strategic facility state or cascade packet (types 39/40, ADR-0037).</summary>
    public event Action<byte[]>? HazardPacketReceived;

    private bool DispatchLivingWorldPacket(byte[] packet)
    {
        switch (packet[0])
        {
            case RailNetProtocol.TypeRailCut:
                RailPacketReceived?.Invoke(packet);
                return true;

            case AaaNetProtocol.TypeAaaSiteState:
                AaaSitePacketReceived?.Invoke(packet);
                return true;

            case AaaNetProtocol.TypeAaaFireEvent:
                AaaFireEventReceived?.Invoke(packet);
                return true;

            case AaaNetProtocolBallistic.TypeAaaBallisticEvent:
                AaaBallisticEventReceived?.Invoke(packet);
                return true;

            case EntityNetProtocol.TypeEntitySpawnBatch:
            case EntityNetProtocol.TypeEntityStateDelta:
            case EntityNetProtocol.TypeEntityDespawnBatch:
            case EntityNetProtocol.TypeEntityEvent:
            case EntityNetProtocol.TypeEntityAck:
                EntityPacketReceived?.Invoke(packet);
                return true;

            case HazardNetProtocol.TypeStrategicState:
            case HazardNetProtocol.TypeStrategicCascadeEvent:
                HazardPacketReceived?.Invoke(packet);
                return true;

            default:
                return false;
        }
    }

    public void SendLivingWorldAck(byte[] packet, int channel)
    {
        if (!Connected || _multiplayer is null)
        {
            return;
        }

        _multiplayer.SendBytes(packet, 1, MultiplayerPeer.TransferModeEnum.Unreliable, channel);
    }
}
