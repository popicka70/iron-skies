using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Net;

/// <summary>Evaluated remote aircraft pose for rendering.</summary>
public readonly record struct RemotePose(
    Vec3 Position,
    Quat Orientation,
    double Rpm,
    double Flap,
    double Gear);

/// <summary>
/// Smooth per-remote pose interpolator for 3–30 Hz tiered network updates.
/// Uses server tick deltas to adapt the interpolation window per peer, maintains C0 pose
/// continuity on early arrivals and tier transitions, and clamps <c>alpha</c> in <c>[0, 1]</c>
/// so distant turning aircraft never extrapolate sideways.
/// </summary>
public struct RemotePoseInterpolator
{
    public const double ServerTickRateHz = 30.0;
    public const double MinIntervalSeconds = 1.0 / ServerTickRateHz;
    public const double MaxIntervalSeconds = 0.6;
    public const double ReentrySnapGapSeconds = 1.5;
    public const double TeleportSnapDistanceMeters = 2_000.0;

    private Vec3 _startPos;
    private Quat _startOrient;
    private double _startRpm;
    private double _startFlap;
    private double _startGear;

    private Vec3 _targetPos;
    private Quat _targetOrient;
    private double _targetRpm;
    private double _targetFlap;
    private double _targetGear;

    private uint _lastServerTick;
    private double _segmentStartTime;
    private double _segmentDuration;
    private bool _hasSample;

    public readonly bool HasSample => _hasSample;
    public readonly uint LastServerTick => _lastServerTick;
    public readonly double SegmentDuration => _segmentDuration;

    public readonly bool IsInterpolating(double nowSeconds) =>
        _hasSample
        && _segmentDuration > 0.0
        && nowSeconds > _segmentStartTime
        && nowSeconds < _segmentStartTime + _segmentDuration;

    public void Reset()
    {
        _hasSample = false;
        _lastServerTick = 0;
        _segmentStartTime = 0.0;
        _segmentDuration = MinIntervalSeconds;
    }

    /// <summary>
    /// Pushes an authoritative sample at <paramref name="serverTick"/> received at
    /// <paramref name="nowSeconds"/>. Zero heap allocations.
    /// </summary>
    public void PushSample(uint serverTick, double nowSeconds, NetPlayerState state)
    {
        if (!_hasSample)
        {
            SnapTo(serverTick, nowSeconds, state);
            return;
        }

        if (serverTick <= _lastServerTick)
        {
            return;
        }

        double elapsed = nowSeconds - _segmentStartTime;
        double tickDt = (serverTick - _lastServerTick) * MinIntervalSeconds;
        Vec3 delta = state.Position - _targetPos;
        if (elapsed > ReentrySnapGapSeconds
            || tickDt > ReentrySnapGapSeconds
            || delta.LengthSquared > TeleportSnapDistanceMeters * TeleportSnapDistanceMeters)
        {
            SnapTo(serverTick, nowSeconds, state);
            return;
        }

        RemotePose current = Evaluate(nowSeconds);
        _startPos = current.Position;
        _startOrient = current.Orientation;
        _startRpm = current.Rpm;
        _startFlap = current.Flap;
        _startGear = current.Gear;

        _targetPos = state.Position;
        _targetOrient = state.Orientation;
        _targetRpm = state.Rpm;
        _targetFlap = state.Flap;
        _targetGear = state.Gear;

        double baseDt = DeterministicMath.Clamp(tickDt, MinIntervalSeconds, MaxIntervalSeconds);
        double cushion = DeterministicMath.Clamp(baseDt * 0.08, 0.004, 0.025);
        _segmentDuration = baseDt + cushion;
        _segmentStartTime = nowSeconds;
        _lastServerTick = serverTick;
    }

    /// <summary>Evaluates the interpolated pose at <paramref name="nowSeconds"/>.</summary>
    public readonly RemotePose Evaluate(double nowSeconds)
    {
        if (!_hasSample)
        {
            return new RemotePose(Vec3.Zero, Quat.Identity, 0.0, 0.0, 0.0);
        }

        double t = _segmentDuration > 0.0
            ? DeterministicMath.Clamp((nowSeconds - _segmentStartTime) / _segmentDuration, 0.0, 1.0)
            : 1.0;

        return new RemotePose(
            _startPos + (_targetPos - _startPos) * t,
            Quat.Nlerp(_startOrient, _targetOrient, t),
            DeterministicMath.Lerp(_startRpm, _targetRpm, t),
            DeterministicMath.Lerp(_startFlap, _targetFlap, t),
            DeterministicMath.Lerp(_startGear, _targetGear, t));
    }

    private void SnapTo(uint serverTick, double nowSeconds, NetPlayerState state)
    {
        _hasSample = true;
        _lastServerTick = serverTick;
        _segmentStartTime = nowSeconds;
        _segmentDuration = MinIntervalSeconds;

        _startPos = _targetPos = state.Position;
        _startOrient = _targetOrient = state.Orientation;
        _startRpm = _targetRpm = state.Rpm;
        _startFlap = _targetFlap = state.Flap;
        _startGear = _targetGear = state.Gear;
    }
}
