using System;
using System.Collections.Generic;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;

namespace IronSkies.Game.Net;

public sealed partial class NetworkServer
{
    private const int MaxBombingPacketsPerSecond = 180;

    private struct BombingPeerNetState
    {
        public uint LastSequence;
        public int PacketsThisSecond;
        public double WindowStartSec;
        public short LastCourseCentideg;
        public BombingSpec? Spec;
    }

    private readonly Dictionary<byte, BombingPeerNetState> _bombingStates = new();

    private void ConfigureServerPlayerBombing(
        byte playerId, AircraftSimulator sim, AircraftDefinition definition)
    {
        BombingSpec? spec = StoreCatalog.LoadBombingSpec(definition.Id);
        sim.ConfigureBombing(spec);
        sim.SetGearAndFlaps(0.0, 0.0);
        _bombingStates[playerId] = new BombingPeerNetState
        {
            LastSequence = 0,
            PacketsThisSecond = 0,
            WindowStartSec = _uptimeSeconds,
            Spec = spec,
        };
    }

    private bool TryHandleBombingPacket(ServerPlayer player, byte[] packet)
    {
        if (packet.Length == 0 || packet[0] != BombingNetProtocol.TypeInputBombing)
        {
            return false;
        }

        if (!BombingNetProtocol.TryDecode(packet, out BombingInputFrame frame))
        {
            return true;
        }

        _bombingStates.TryGetValue(player.Id, out BombingPeerNetState state);
        if (frame.Sequence <= state.LastSequence)
        {
            return true;
        }

        if (_uptimeSeconds - state.WindowStartSec >= 1.0)
        {
            state.WindowStartSec = _uptimeSeconds;
            state.PacketsThisSecond = 0;
        }

        if (state.PacketsThisSecond >= MaxBombingPacketsPerSecond)
        {
            _bombingStates[player.Id] = state;
            return true;
        }

        state.PacketsThisSecond++;
        state.LastSequence = frame.Sequence;
        _bombingStates[player.Id] = state;

        AircraftSimulator sim = player.Sim;
        if (sim.BombBay.HasBay)
        {
            sim.BombBay.SetTargetOpen(frame.BayOpen);
        }

        if (sim.DiveBrakes.HasDiveBrakes)
        {
            sim.DiveBrakes.SetTargetDeployed(frame.DiveBrake);
            if (frame.ContactAltM > 0)
            {
                sim.DiveBrakes.SetReleaseAglM(frame.ContactAltM);
            }
        }

        sim.Stores.SetFuzeMode(frame.FuzeMode);
        sim.Stores.SetReleaseMode(frame.ReleaseMode);
        sim.Stores.SetStationGroup(frame.StationGroup);
        if (frame.TrainIntervalMs > 0)
        {
            sim.Stores.ConfigureReleaseOverride(null, frame.TrainIntervalMs * 0.001);
        }

        sim.AutoReleaseEnabled = frame.AutoRelease;

        if (!frame.ApCoupled)
        {
            if (sim.BombingAutopilotState.Engaged)
            {
                sim.BombingAutopilotState.Disengage();
            }
        }
        else
        {
            BombingAutopilotMode mode = frame.AutopilotMode != BombingAutopilotMode.None
                ? frame.AutopilotMode
                : (state.Spec is { Autopilot: not BombingAutopilotMode.None } spec
                    ? spec.Autopilot
                    : BombingAutopilotMode.LevelHold);

            if (!sim.BombingAutopilotState.Engaged || sim.BombingAutopilotState.Mode != mode)
            {
                Vec3 fwd = sim.State.Orientation.Rotate(Vec3.UnitX);
                double headingRad = DeterministicMath.Atan2(fwd.X, fwd.Y)
                    + (frame.CourseAdjustCentideg * 0.01) * DeterministicMath.DegToRad;
                sim.BombingAutopilotState.Engage(mode, sim.State.Position.Z, headingRad);
                state.LastCourseCentideg = frame.CourseAdjustCentideg;
            }
            else if (frame.CourseAdjustCentideg != state.LastCourseCentideg)
            {
                int deltaCentideg = frame.CourseAdjustCentideg - state.LastCourseCentideg;
                sim.BombingAutopilotState.AdjustCourse(
                    (deltaCentideg * 0.01) * DeterministicMath.DegToRad);
                state.LastCourseCentideg = frame.CourseAdjustCentideg;
            }
            _bombingStates[player.Id] = state;
        }

        return true;
    }
}
