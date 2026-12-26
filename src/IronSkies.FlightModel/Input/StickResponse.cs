using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Input;

/// <summary>Per-axis control filter time constants (seconds) derived from airframe inertia (Spec 0133).</summary>
public readonly record struct StickAxisTaus(
    double ElevatorTauSeconds,
    double AileronTauSeconds,
    double RudderTauSeconds);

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
    /// Derives class-appropriate control-stick / yoke lag time constants from airframe inertia
    /// so nimble fighters feel crisp while heavy bombers feel weighty and deliberate (Spec 0133).
    /// Zero heap allocations.
    /// </summary>
    public static StickAxisTaus ComputeAxisTaus(AircraftDefinition definition)
    {
        double aileronScale = DeterministicMath.Pow(
            DeterministicMath.Max(definition.IxxKgM2, 800.0) / 4500.0, 0.24);
        double elevatorScale = DeterministicMath.Pow(
            DeterministicMath.Max(definition.IyyKgM2, 1200.0) / 5500.0, 0.22);
        double rudderScale = DeterministicMath.Pow(
            DeterministicMath.Max(definition.IzzKgM2, 2000.0) / 9000.0, 0.20);

        return new StickAxisTaus(
            ElevatorTauSeconds: DeterministicMath.Clamp(0.100 * elevatorScale, 0.072, 0.240),
            AileronTauSeconds: DeterministicMath.Clamp(0.075 * aileronScale, 0.052, 0.240),
            RudderTauSeconds: DeterministicMath.Clamp(0.110 * rudderScale, 0.080, 0.260));
    }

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
