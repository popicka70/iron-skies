using System;
using System.Collections.Generic;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Net;

namespace IronSkies.Game.Net;

public sealed partial class NetworkServer
{
    private const int MaxCrewPacketsPerSecond = 180;

    private struct CrewPeerNetState
    {
        public uint LastSequence;
        public bool HasSequence;
        public int PacketsThisSecond;
        public double WindowStartSec;
        public bool PrevReload;
    }

    private readonly Dictionary<byte, CrewPeerNetState> _crewStates = new();

    private void OnServerPlayerCrewRemoved(byte playerId) =>
        _crewStates.Remove(playerId);

    private void OnServerPlayerCrewRespawned(ServerPlayer player)
    {
        if (player.Gunner is not null)
        {
            player.Gunner.ReleaseManualControl();
            GunnerSystem? fresh = CreateGunner(
                player.Definition,
                WeatherSeed.DeriveAircraftSeed(_weatherSeed, player.Id) ^ (ulong)_simStep);
            if (fresh is not null)
            {
                foreach (DamageTarget target in player.Targets.Values)
                {
                    fresh.AddTarget(target);
                }

                player.Gunner = fresh;
                player.LastAmmo = Array.Empty<int>();
            }
        }

        if (_crewStates.TryGetValue(player.Id, out CrewPeerNetState state))
        {
            state.PrevReload = false;
            _crewStates[player.Id] = state;
        }
    }

    private void StepServerPlayerGunner(ServerPlayer player, GunnerSystem gunner)
    {
        FlightTelemetry tel = player.Sim.Telemetry;
        gunner.SetFlightEnvironment(tel.DynamicPressurePa, tel.SpeedMs, tel.LoadFactorG);
        gunner.SetCloudSight(AiCloudSight(), player.Sim.State.Position);
        gunner.GearPosition = player.Sim.GearPosition;
        if (player.Globe is { } globe)
        {
            globe.StepGunner(gunner, player.Sim.State, 1.0 / 240.0);
            SendGunnerFire(player, gunner);
        }
        else
        {
            gunner.Step(
                player.Sim.State.Orientation, player.Sim.State.Position,
                player.Sim.State.VelocityEnu, _map, 1.0 / 240.0);
            SendGunnerFire(player, gunner);
        }
    }

    /// <summary>
    /// Handles <see cref="CrewNetProtocol.TypeInputGunner"/> (41) packets from a connected
    /// client (ADR-0046 Pillar 7 / Spec 0095 Step 8). Server stays 100% authoritative on
    /// ballistics, ammo, barrel heat, reload duration, interrupter cutouts, hits, and
    /// <see cref="NetProtocol.TypeGunnerFire"/> broadcasts.
    /// </summary>
    private bool TryHandleCrewPacket(ServerPlayer player, byte[] packet)
    {
        if (packet.Length == 0 || packet[0] != CrewNetProtocol.TypeInputGunner)
        {
            return false;
        }

        if (!CrewNetProtocol.TryDecode(packet, out GunnerInputFrame frame))
        {
            return true;
        }

        _crewStates.TryGetValue(player.Id, out CrewPeerNetState state);
        if (state.HasSequence && frame.Sequence <= state.LastSequence)
        {
            return true;
        }

        if (_uptimeSeconds - state.WindowStartSec >= 1.0)
        {
            state.WindowStartSec = _uptimeSeconds;
            state.PacketsThisSecond = 0;
        }

        if (state.PacketsThisSecond >= MaxCrewPacketsPerSecond)
        {
            _crewStates[player.Id] = state;
            return true;
        }

        state.PacketsThisSecond++;
        state.LastSequence = frame.Sequence;
        state.HasSequence = true;

        if (player.Gunner is not { } gunner)
        {
            state.PrevReload = false;
            _crewStates[player.Id] = state;
            return true;
        }

        // Global AI rules of engagement & opening-fire range band apply to unmanned mounts.
        gunner.SetRoe(frame.Roe);
        gunner.SetRangeBand(frame.RangeBand);

        if (player.Sim.Destroyed || player.Sim.Health <= 0.0
            || frame.StationIdx == CrewNetProtocol.NoStation)
        {
            if (gunner.ManualMountIndex >= 0)
            {
                gunner.ReleaseManualControl();
            }

            state.PrevReload = false;
            _crewStates[player.Id] = state;
            return true;
        }

        int mountIdx = frame.StationIdx;
        if (mountIdx < 0 || mountIdx >= gunner.MountCount)
        {
            _crewStates[player.Id] = state;
            return true;
        }

        if (gunner.MountCrewState(mountIdx) == GunnerState.Killed)
        {
            if (gunner.ManualMountIndex == mountIdx)
            {
                gunner.ReleaseManualControl();
            }

            state.PrevReload = false;
            _crewStates[player.Id] = state;
            return true;
        }

        if (gunner.ManualMountIndex != mountIdx)
        {
            gunner.TakeManualControl(mountIdx);
        }

        gunner.SetManualAim(mountIdx, frame.AzimuthDeg, frame.ElevationDeg, frame.Trigger);
        if (frame.Reload && !state.PrevReload)
        {
            gunner.RequestManualReload(mountIdx);
        }

        state.PrevReload = frame.Reload;
        _crewStates[player.Id] = state;
        return true;
    }
}
