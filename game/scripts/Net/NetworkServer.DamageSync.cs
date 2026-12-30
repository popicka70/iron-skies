using System;
using System.Collections.Generic;
using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Net;

namespace IronSkies.Game.Net;

public sealed partial class NetworkServer
{
    private const int MaxSystemsInputPacketsPerSecond = 180;

    private struct SystemsPeerInputState
    {
        public uint LastSequence;
        public int PacketsThisSecond;
        public double WindowStartSec;
        public SystemsInputFrame ActiveFrame;
        public bool HasFrame;
    }

    private readonly DamageSyncScheduler _damageSyncScheduler = new();
    private readonly DamageSyncSource[] _damageSourcesScratch = new DamageSyncSource[MaxBroadcastEntities];
    private readonly DamageSyncRecipient[] _damageRecipientsScratch = new DamageSyncRecipient[MaxPlayers];
    private readonly Dictionary<byte, SystemsPeerInputState> _systemsInputStates = new();
    private byte[][]? _damageSendBuffersByLen;
    private DamageSyncPacketSink? _damageSendSink;

    private void EnsureDamageSyncInitialized()
    {
        if (_damageSendBuffersByLen is null)
        {
            int maxLen = System.Math.Max(NetProtocol.AirframeDamageSize, DamageExtNetProtocol.AirframeDamageExtMaxSize);
            _damageSendBuffersByLen = new byte[maxLen + 1][];
            for (int len = 1; len <= maxLen; len++)
            {
                _damageSendBuffersByLen[len] = new byte[len];
            }
        }
        _damageSendSink ??= SendScheduledDamagePacket;
    }

    private void SendScheduledDamagePacket(
        long recipientPeerId,
        int channel,
        bool reliable,
        ReadOnlySpan<byte> payload)
    {
        if (payload.IsEmpty || _multiplayer is null)
        {
            return;
        }

        byte[] buffer;
        if (_damageSendBuffersByLen is not null && payload.Length < _damageSendBuffersByLen.Length)
        {
            buffer = _damageSendBuffersByLen[payload.Length];
            payload.CopyTo(buffer);
        }
        else
        {
            buffer = payload.ToArray();
        }

        MultiplayerPeer.TransferModeEnum mode = reliable
            ? MultiplayerPeer.TransferModeEnum.Reliable
            : MultiplayerPeer.TransferModeEnum.Unreliable;
        _multiplayer.SendBytes(buffer, (int)recipientPeerId, mode, channel);
        _bytesThisSecond += payload.Length;
    }

    private int PopulateDamageSourcesScratch()
    {
        int count = 0;
        foreach (ServerPlayer player in _players.Values)
        {
            if (count >= _damageSourcesScratch.Length)
            {
                break;
            }
            _damageSourcesScratch[count++] = new DamageSyncSource
            {
                PlayerId = player.Id,
                Position = Position(player),
                State = player.Sim.AirframeDamage,
                Simulator = player.Sim,
            };
        }

        for (int i = 0; i < _onlineAiAircraft.Count && count < _damageSourcesScratch.Length; i++)
        {
            OnlineAiAircraft ai = _onlineAiAircraft[i];
            _damageSourcesScratch[count++] = new DamageSyncSource
            {
                PlayerId = ai.Id,
                Position = AiPosition(ai),
                State = ai.Sim.AirframeDamage,
                Simulator = ai.Sim,
            };
        }

        return count;
    }

    /// <summary>
    /// Sends immediate Channel 2 reliable core + Channel 1 unreliable ext catch-up frames
    /// for all damaged aircraft within interest radius of a newly joined peer (Spec 0160 §1).
    /// Zero damage packets ever travel on Channel 0.
    /// </summary>
    private void SendJoinAirframeDamageCatchUp(long peerId, ServerPlayer joinedPlayer)
    {
        EnsureDamageSyncInitialized();
        int sourceCount = PopulateDamageSourcesScratch();
        _damageSyncScheduler.SendJoinCatchUp(
            peerId,
            joinedPlayer.Id,
            Position(joinedPlayer),
            _uptimeSeconds,
            _damageSourcesScratch.AsSpan(0, sourceCount),
            _damageSendSink!);
    }

    /// <summary>
    /// Broadcasts coalesced Channel 2 reliable <see cref="NetProtocol.TypeAirframeDamage"/> (&lt;= 15 km)
    /// and Channel 1 unreliable <see cref="DamageExtNetProtocol.TypeAirframeDamageExt"/> (&lt;= 8 km,
    /// paced self 4 Hz / &lt; 3 km 2 Hz / 3-8 km 1 Hz) across all human and Online AI aircraft (Spec 0160 §1).
    /// </summary>
    private void BroadcastAllAirframeDamage(int humanCount)
    {
        EnsureDamageSyncInitialized();
        if (humanCount <= 0)
        {
            return;
        }

        int recipientCount = System.Math.Min(humanCount, _damageRecipientsScratch.Length);
        int sourceCount = 0;
        for (int i = 0; i < recipientCount; i++)
        {
            ServerPlayer player = _broadcastPlayers[i];
            var pos = Position(player);
            _damageRecipientsScratch[i] = new DamageSyncRecipient
            {
                PeerId = _broadcastPeerIds[i],
                PlayerId = player.Id,
                Position = pos,
            };
            if (sourceCount < _damageSourcesScratch.Length)
            {
                _damageSourcesScratch[sourceCount++] = new DamageSyncSource
                {
                    PlayerId = player.Id,
                    Position = pos,
                    State = player.Sim.AirframeDamage,
                    Simulator = player.Sim,
                };
            }
            player.LastBroadcastDamageRev = player.Sim.AirframeDamage.Revision;
            player.PendingPriorityEvent = false;
        }

        for (int i = 0; i < _onlineAiAircraft.Count && sourceCount < _damageSourcesScratch.Length; i++)
        {
            OnlineAiAircraft ai = _onlineAiAircraft[i];
            _damageSourcesScratch[sourceCount++] = new DamageSyncSource
            {
                PlayerId = ai.Id,
                Position = AiPosition(ai),
                State = ai.Sim.AirframeDamage,
                Simulator = ai.Sim,
            };
            ai.LastBroadcastDamageRev = ai.Sim.AirframeDamage.Revision;
            ai.PendingPriorityEvent = false;
        }

        _damageSyncScheduler.Tick(
            _uptimeSeconds,
            _damageSourcesScratch.AsSpan(0, sourceCount),
            _damageRecipientsScratch.AsSpan(0, recipientCount),
            _damageSendSink!);
    }

    private void OnDamageSyncPeerRemoved(long peerId, byte playerId)
    {
        _damageSyncScheduler.RemoveRecipient(peerId);
        _damageSyncScheduler.ResetSource(playerId);
        _systemsInputStates.Remove(playerId);
    }

    private void OnDamageSyncPlayerRespawned(byte playerId)
    {
        _systemsInputStates.Remove(playerId);
    }

    /// <summary>
    /// Decodes client -&gt; server <see cref="DamageExtNetProtocol.TypeInputSystems"/> (57, 10 B)
    /// carrying fuel selector, crossfeed, boost pumps, fuel shutoff, propeller feathering, and
    /// per-engine extinguisher triggers (Spec 0160 §1).
    /// </summary>
    private bool TryHandleSystemsInputPacket(ServerPlayer player, byte[] packet)
    {
        if (packet.Length == 0 || packet[0] != DamageExtNetProtocol.TypeInputSystems)
        {
            return false;
        }

        if (!DamageExtNetProtocol.TryDecodeInputSystems(packet, out SystemsInputFrame frame))
        {
            return true;
        }

        _systemsInputStates.TryGetValue(player.Id, out SystemsPeerInputState state);
        if (frame.Sequence <= state.LastSequence && state.HasFrame)
        {
            return true;
        }

        if (_uptimeSeconds - state.WindowStartSec >= 1.0)
        {
            state.WindowStartSec = _uptimeSeconds;
            state.PacketsThisSecond = 0;
        }

        if (state.PacketsThisSecond >= MaxSystemsInputPacketsPerSecond)
        {
            _systemsInputStates[player.Id] = state;
            return true;
        }

        state.PacketsThisSecond++;
        state.LastSequence = frame.Sequence;
        state.ActiveFrame = frame;
        state.HasFrame = true;
        _systemsInputStates[player.Id] = state;

        player.Controls = frame.ApplyToControls(in player.Controls);

        if ((frame.Flags & SystemsInputFrame.FlagFeatherMaskValid) != 0)
        {
            int engCount = System.Math.Min(player.Sim.EngineCount, AirframeDamageState.MaxEngines);
            for (int e = 0; e < engCount; e++)
            {
                bool desiredFeathered = (frame.EngineFeatherMask & (1 << e)) != 0;
                if (player.Sim.EngineFeatheredAt(e) != desiredFeathered)
                {
                    player.Sim.SetEngineFeathered(e, desiredFeathered);
                }
            }
        }

        return true;
    }

    /// <summary>
    /// Re-overlays the player's latest authoritative <see cref="SystemsInputFrame"/> onto
    /// <see cref="ServerPlayer.Controls"/> after a legacy type-15 flight input packet is dequeued,
    /// preserving fuel selector, boost pumps, fuel shutoff, and per-engine extinguisher state.
    /// </summary>
    private void ApplyPersistentSystemsControls(ServerPlayer player)
    {
        if (_systemsInputStates.TryGetValue(player.Id, out SystemsPeerInputState state) && state.HasFrame)
        {
            player.Controls = state.ActiveFrame.ApplyToControls(in player.Controls);
        }
    }
}
