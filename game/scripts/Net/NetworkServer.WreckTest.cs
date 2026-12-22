using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;

namespace IronSkies.Game.Net;

public sealed partial class NetworkServer
{
    private const double WreckTestTailSeconds = 3.0;
    private const double WreckTestCrashSeconds = 14.0;
    private double _wreckTestSeconds;
    private int _wreckTestStage;

    /// <summary>
    /// For <c>tools/net_wreck_test.sh</c>: shoots the tail off player 2 at altitude, and after the
    /// respawn (flat world only) flies the new aircraft into the ground.
    /// </summary>
    internal bool WreckNetTest { get; init; }

    private void StepWreckNetTest(double delta)
    {
        if (!WreckNetTest)
        {
            return;
        }

        ServerPlayer? victim = null;
        foreach (ServerPlayer player in _players.Values)
        {
            if (player.Id == 2)
            {
                victim = player;
            }
        }
        if (victim is null || victim.LastSequence == 0)
        {
            return;
        }

        _wreckTestSeconds += delta;
        if (_wreckTestStage == 0 && _wreckTestSeconds >= WreckTestTailSeconds)
        {
            _wreckTestStage = 1;
            victim.Sim.AirframeDamage.DetachPart(AirframePartId.FuselageRear);
            GD.Print("[net-wreck-test] tail of player 2 detached");
        }
        else if (_wreckTestStage == 1 && _wreckTestSeconds >= WreckTestCrashSeconds && victim.Globe is null)
        {
            _wreckTestStage = 2;
            AircraftState state = victim.Sim.State;
            double ground = _map.HeightAt(state.Position.X, state.Position.Y);
            state.Position = new Vec3(state.Position.X, state.Position.Y, ground + 120.0);
            state.VelocityEnu = new Vec3(state.VelocityEnu.X, state.VelocityEnu.Y, -70.0);
            GD.Print("[net-wreck-test] player 2 sent into the ground");
        }
    }
}
