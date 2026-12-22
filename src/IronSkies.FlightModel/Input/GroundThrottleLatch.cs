using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Input;

/// <summary>
/// Holds throttle at idle (0.0) on airfield/ground spawns until a connected HOTAS
/// throttle axis actually moves from its initial sampled position.
/// On Linux/SDL, unmoved joystick axes report 0.0 which unipolar mapping turns into
/// 0.50 (50%), and physical levers left mid-travel would otherwise snap immediately
/// and break parked standstill.
/// Engine-free, deterministic, zero-allocation.
/// </summary>
public struct GroundThrottleLatch
{
    public const double DefaultMovementThreshold = 0.025;

    private bool _active;
    private bool _hasBaseline;
    private double _baselineAxis;

    public readonly bool IsActive => _active;

    public void Arm()
    {
        _active = true;
        _hasBaseline = false;
        _baselineAxis = 0.0;
    }

    public void Disarm()
    {
        _active = false;
        _hasBaseline = false;
        _baselineAxis = 0.0;
    }

    public double Resolve(
        double currentThrottle,
        bool axisAvailable,
        double axisValue,
        double keyDelta,
        double keyRatePerSec,
        double dt)
    {
        double clampedAxis = double.IsFinite(axisValue)
            ? DeterministicMath.Clamp(axisValue, 0.0, 1.0)
            : 0.0;
        double clampedCurrent = double.IsFinite(currentThrottle)
            ? DeterministicMath.Clamp(currentThrottle, 0.0, 1.0)
            : 0.0;
        double clampedDelta = double.IsFinite(keyDelta) ? keyDelta : 0.0;
        double clampedRate = double.IsFinite(keyRatePerSec) ? keyRatePerSec : 0.0;
        double clampedDt = double.IsFinite(dt) ? dt : 0.0;
        double keyNext = DeterministicMath.Clamp(clampedCurrent + clampedDelta * clampedRate * clampedDt, 0.0, 1.0);

        if (!_active)
        {
            return axisAvailable ? clampedAxis : keyNext;
        }

        if (!axisAvailable)
        {
            return keyNext;
        }

        if (!_hasBaseline)
        {
            _baselineAxis = clampedAxis;
            _hasBaseline = true;
            return keyNext;
        }

        if (DeterministicMath.Abs(clampedAxis - _baselineAxis) >= DefaultMovementThreshold)
        {
            _active = false;
            return clampedAxis;
        }

        return keyNext;
    }
}
