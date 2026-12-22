using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Net;

/// <summary>
/// Estimates the velocity and body rates of a remote aircraft from its snapshots. The wire carries
/// both only for the receiving player's own aircraft. The estimate spans at least
/// <see cref="WindowTicks"/> server ticks, because positions are quantised and are only sent after
/// 0.25 m of movement.
/// </summary>
public struct RemoteMotionEstimator
{
    public const uint WindowTicks = 6;
    public const uint MaxGapTicks = 45;

    private Vec3 _position;
    private Quat _orientation;
    private uint _tick;
    private bool _hasSample;

    /// <summary>Velocity in the frame of the pushed positions, m/s; zero until known.</summary>
    public Vec3 Velocity { get; private set; }

    /// <summary>Body rates, rad/s; zero until known.</summary>
    public Vec3 BodyRates { get; private set; }

    public void Reset() => this = default;

    public void Push(uint serverTick, Vec3 position, Quat orientation)
    {
        if (_hasSample && serverTick <= _tick)
        {
            return;
        }

        uint ticks = serverTick - _tick;
        if (_hasSample && ticks < WindowTicks)
        {
            return;
        }

        if (_hasSample && ticks <= MaxGapTicks)
        {
            double perSecond = RemotePoseInterpolator.ServerTickRateHz / ticks;
            Velocity = (position - _position) * perSecond;
            Quat turn = _orientation.Conjugate() * orientation;
            double shortArc = turn.W < 0.0 ? -2.0 : 2.0;
            BodyRates = new Vec3(turn.X, turn.Y, turn.Z) * (shortArc * perSecond);
        }

        _position = position;
        _orientation = orientation;
        _tick = serverTick;
        _hasSample = true;
    }
}
