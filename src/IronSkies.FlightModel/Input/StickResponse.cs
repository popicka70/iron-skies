using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Input;

/// <summary>
/// Deterministic, engine-free manual stick shaping and axis-smoothing helpers used by the
/// player input loop (<c>Main</c> / <c>MultiplayerMain</c>) without affecting AI autopilots.
/// </summary>
public static class StickResponse
{
    public const double DefaultStickExpo = 0.30;
    public const double DefaultElevatorTauSeconds = 0.11;
    public const double DefaultAileronTauSeconds = 0.08;
    public const double DefaultRudderTauSeconds = 0.12;

    /// <summary>
    /// Applies a monotonic cubic/linear blend <c>(1 - expo) * x + expo * x^3</c> on [-1, 1],
    /// preserving endpoints (-1, 0, +1) while giving finer precision near stick center.
    /// </summary>
    public static double ApplyExpo(double input, double expo = DefaultStickExpo)
    {
        double clamped = DeterministicMath.Clamp(input, -1.0, 1.0);
        double e = DeterministicMath.Clamp(expo, 0.0, 1.0);
        return (1.0 - e) * clamped + e * clamped * clamped * clamped;
    }

    /// <summary>
    /// Advances a 1-pole exponential stick filter toward <paramref name="target"/> using time
    /// constant <paramref name="tauSeconds"/>. Returns <paramref name="target"/> immediately when
    /// <paramref name="tauSeconds"/> &lt;= 0.
    /// </summary>
    public static double FilterAxis(double current, double target, double dt, double tauSeconds)
    {
        if (tauSeconds <= 0.0 || dt <= 0.0)
        {
            return target;
        }

        double alpha = dt / (tauSeconds + dt);
        return current + (target - current) * alpha;
    }
}
