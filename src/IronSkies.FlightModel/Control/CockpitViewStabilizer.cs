using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Control;

/// <summary>
/// Deterministic, zero-allocation orientation stabilizer for cockpit view when in-game
/// cockpit camera shake is disabled. Low-pass filters high-frequency airframe tremors
/// (Dryden gusts, stall buffet, runway roughness) while clamping lag so intentional flight
/// maneuvers stay crisp inside the canopy.
/// </summary>
public sealed class CockpitViewStabilizer
{
    public const double DefaultTimeConstantSec = 0.09;
    public const double MaxLagAngleRad = 2.5 * DeterministicMath.DegToRad;

    private Quat _stabilizedOrientation = Quat.Identity;
    private bool _initialized;

    public bool IsInitialized => _initialized;

    public void Reset()
    {
        _stabilizedOrientation = Quat.Identity;
        _initialized = false;
    }

    public Quat Step(Quat rawOrientation, double deltaSeconds, bool stabilizeEnabled)
    {
        if (!rawOrientation.IsFinite)
        {
            if (_initialized)
            {
                return _stabilizedOrientation;
            }

            _stabilizedOrientation = Quat.Identity;
            _initialized = true;
            return Quat.Identity;
        }

        double lenSq = rawOrientation.X * rawOrientation.X
            + rawOrientation.Y * rawOrientation.Y
            + rawOrientation.Z * rawOrientation.Z
            + rawOrientation.W * rawOrientation.W;
        Quat raw = DeterministicMath.Abs(lenSq - 1.0) <= 1e-14
            ? rawOrientation
            : rawOrientation.Normalized();
        if (!double.IsFinite(deltaSeconds) && _initialized)
        {
            return _stabilizedOrientation;
        }

        if (!stabilizeEnabled
            || !_initialized
            || !double.IsFinite(deltaSeconds)
            || deltaSeconds <= 0.0)
        {
            _stabilizedOrientation = raw;
            _initialized = true;
            return raw;
        }

        double dt = DeterministicMath.Min(deltaSeconds, 0.1);
        double alpha = 1.0 - DeterministicMath.Exp(-dt / DefaultTimeConstantSec);
        Quat current = SlerpShortest(_stabilizedOrientation, raw, alpha);

        // Enforce strict angular lag cap so hard banks/pulls track immediately.
        double dot = AbsDot(current, raw);
        double theta = 2.0 * DeterministicMath.Acos(DeterministicMath.Clamp(dot, 0.0, 1.0));
        if (theta > MaxLagAngleRad && theta > 1e-9)
        {
            double catchUpT = 1.0 - MaxLagAngleRad / theta;
            current = SlerpShortest(current, raw, catchUpT);
        }

        _stabilizedOrientation = current;
        return current;
    }

    public static double AngleBetweenRad(Quat a, Quat b)
    {
        if (!a.IsFinite || !b.IsFinite)
        {
            return 0.0;
        }

        double dot = AbsDot(a.Normalized(), b.Normalized());
        return 2.0 * DeterministicMath.Acos(DeterministicMath.Clamp(dot, 0.0, 1.0));
    }

    private static double AbsDot(Quat a, Quat b) =>
        DeterministicMath.Abs(a.X * b.X + a.Y * b.Y + a.Z * b.Z + a.W * b.W);

    private static Quat SlerpShortest(Quat a, Quat b, double t)
    {
        double clampedT = DeterministicMath.Clamp(t, 0.0, 1.0);
        double rawDot = a.X * b.X + a.Y * b.Y + a.Z * b.Z + a.W * b.W;
        if (rawDot < 0.0)
        {
            b = new Quat(-b.X, -b.Y, -b.Z, -b.W);
            rawDot = -rawDot;
        }

        if (rawDot > 0.999995)
        {
            return Quat.Nlerp(a, b, clampedT);
        }

        double halfTheta = DeterministicMath.Acos(DeterministicMath.Clamp(rawDot, -1.0, 1.0));
        double sinHalfTheta = DeterministicMath.Sqrt(DeterministicMath.Max(0.0, 1.0 - rawDot * rawDot));
        if (sinHalfTheta <= 1e-9)
        {
            return Quat.Nlerp(a, b, clampedT);
        }

        double w0 = DeterministicMath.Sin((1.0 - clampedT) * halfTheta) / sinHalfTheta;
        double w1 = DeterministicMath.Sin(clampedT * halfTheta) / sinHalfTheta;
        return new Quat(
            a.X * w0 + b.X * w1,
            a.Y * w0 + b.Y * w1,
            a.Z * w0 + b.Z * w1,
            a.W * w0 + b.W * w1).Normalized();
    }
}
