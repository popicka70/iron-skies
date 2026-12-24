using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Aircraft;

/// <summary>
/// Grip of hard and grass surfaces in rain, snow and freezing rain (spec 0087). Shares of the dry value
/// from braking tests of a Boeing 727 and a YS-11 (NASA TP-2917): 0.46 to 0.50 g dry, 0.35 to 0.42 g wet,
/// 0.30 to 0.35 g in loose snow, 0.10 to 0.12 g on ice.
/// </summary>
/// <param name="Braking">Braking and side grip as a share of the dry value.</param>
/// <param name="AddedRolling">Rolling resistance added by snow, as a coefficient.</param>
public readonly record struct RunwayCondition(double Braking, double AddedRolling)
{
    public static readonly RunwayCondition Dry = new(1.0, 0.0);

    private const double Wet = 0.82, Snow = 0.68, Ice = 0.23, SnowRolling = 0.04;
    private const double FullFrom = 0.2; // precipitation intensity that covers the ground

    /// <summary>From rain and snow (0 … 1) and the temperature at the ground.</summary>
    public static RunwayCondition From(double rain, double snow, double temperatureC) => OnGround(
        DeterministicMath.Clamp(rain / FullFrom, 0.0, 1.0), DeterministicMath.Clamp(snow / FullFrom, 0.0, 1.0),
        temperatureC);

    /// <summary>From the shares of the ground that are wet and white (spec 0086).</summary>
    public static RunwayCondition OnGround(double wet, double white, double temperatureC)
    {
        double frozen = wet * DeterministicMath.Clamp(-temperatureC, 0.0, 1.0); // rain on frozen ground
        double grip = DeterministicMath.Lerp(DeterministicMath.Lerp(1.0, Wet, wet), Ice, frozen);
        return new RunwayCondition(
            DeterministicMath.Min(grip, DeterministicMath.Lerp(1.0, Snow, white)), SnowRolling * white);
    }
}
