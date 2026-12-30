using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Control;

/// <summary>
/// Deterministic, zero-allocation trim input resolution shared by single-player
/// (<c>Main</c>) and multiplayer (<c>MultiplayerMain</c>) input loops across elevator,
/// aileron, and rudder trim axes.
/// </summary>
public static class TrimInputModel
{
    /// <summary>Lower bound for a normalized trim axis.</summary>
    public const double MinTrim = -1.0;

    /// <summary>Upper bound for a normalized trim axis.</summary>
    public const double MaxTrim = 1.0;

    /// <summary>
    /// Digital trim slew rate in normalized units per second for keyboard keys and
    /// digital HOTAS trim buttons/rocker halves (<c>0.2 / s</c>, exact 1/3 of the
    /// previous <c>0.6 / s</c> rate: <c>0.01</c> per 50 ms tap, <c>5.0 s</c> neutral
    /// to full deflection, <c>10.0 s</c> lock-to-lock). Continuous analog HOTAS trim
    /// axes bypass this rate and map directly 1:1.
    /// </summary>
    public const double DigitalTrimRatePerSecond = 0.2;

    /// <summary>
    /// Combines keyboard and digital HOTAS trim inputs into a unit direction in
    /// <c>{-1, 0, +1}</c>. Holding both keyboard and HOTAS in the same direction stays
    /// at unit rate instead of doubling speed; opposing inputs cancel to <c>0</c>.
    /// </summary>
    public static double CombineDigitalDirection(
        bool keyIncrease,
        bool keyDecrease,
        bool hotasIncrease,
        bool hotasDecrease) =>
        (keyIncrease || hotasIncrease ? 1.0 : 0.0)
        - (keyDecrease || hotasDecrease ? 1.0 : 0.0);

    /// <summary>
    /// Advances a single normalized trim axis in <c>[-1, +1]</c> for one fixed physics tick.
    /// Reset zeroes the axis immediately; an available continuous analog HOTAS axis maps
    /// directly 1:1 without digital rate scaling; otherwise digital input slews at
    /// <paramref name="ratePerSecond"/> (defaulting to <see cref="DigitalTrimRatePerSecond"/>).
    /// </summary>
    public static double StepAxis(
        double currentTrim,
        bool resetPressed,
        bool analogAxisAvailable,
        double analogAxisValue,
        double digitalDirection,
        double dt,
        double ratePerSecond = DigitalTrimRatePerSecond)
    {
        if (resetPressed)
        {
            return 0.0;
        }

        if (analogAxisAvailable)
        {
            return double.IsFinite(analogAxisValue)
                ? DeterministicMath.Clamp(analogAxisValue, MinTrim, MaxTrim)
                : 0.0;
        }

        double safeCurrent = double.IsFinite(currentTrim)
            ? DeterministicMath.Clamp(currentTrim, MinTrim, MaxTrim)
            : 0.0;
        double safeDirection = double.IsFinite(digitalDirection)
            ? DeterministicMath.Clamp(digitalDirection, -1.0, 1.0)
            : 0.0;
        double safeRate = double.IsFinite(ratePerSecond) && ratePerSecond > 0.0
            ? ratePerSecond
            : 0.0;
        double safeDt = double.IsFinite(dt) && dt > 0.0
            ? dt
            : 0.0;

        return DeterministicMath.Clamp(
            safeCurrent + safeDirection * safeRate * safeDt,
            MinTrim,
            MaxTrim);
    }
}
