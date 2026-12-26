using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Control;

/// <summary>Pilot-selectable flap detent stage (Spec 0133).</summary>
public enum FlapDetentKind
{
    None,
    Up,
    Takeoff,
    Landing,
}

/// <summary>
/// Deterministic, zero-allocation flap detent stepping and V_FE overspeed warning helper
/// shared by single-player and multiplayer input loops (Spec 0133).
/// </summary>
public static class FlapControlModel
{
    /// <summary>Intermediate takeoff/combat flap stop for 3-position hydraulic/electric systems.</summary>
    public const double TakeoffDetentFraction = 0.35;

    /// <summary>Warning onset fraction of <see cref="AircraftDefinition.VfeFlapsMs"/>.</summary>
    public const double OverspeedWarningRatio = 0.94;

    /// <summary>True when the aircraft is fitted with trailing-edge flaps.</summary>
    public static bool HasFlaps(AircraftDefinition definition) =>
        definition.ClFlapsPerUnit > 0.0 || definition.CdFlapsPerUnit > 0.0;

    /// <summary>
    /// True for historical two-position (UP / FULL LANDING) pneumatic split-flap fighters
    /// (Spitfire, Hurricane, Yak, La-5/7, I-16, Il-2); other flapped aircraft use three
    /// stages (UP -> TAKEOFF 35% -> LANDING 100% -> UP).
    /// </summary>
    public static bool UsesTwoPositionFlaps(AircraftDefinition definition) =>
        definition.Id is "spitfire-mk2a" or "spitfire-mk9" or "spitfire-mk14"
            or "hurricane-mk2b"
            or "yak1" or "yak3" or "yak9"
            or "la5fn" or "la7"
            or "i16" or "il2m3";

    /// <summary>
    /// Advances the commanded flap target to the next historical detent for
    /// <paramref name="definition"/> and reports the selected stage for HUD feedback.
    /// </summary>
    public static double NextFlapTarget(
        AircraftDefinition definition,
        double currentTarget,
        out FlapDetentKind detent)
    {
        if (!HasFlaps(definition))
        {
            detent = FlapDetentKind.None;
            return 0.0;
        }

        if (UsesTwoPositionFlaps(definition))
        {
            if (currentTarget < 0.5)
            {
                detent = FlapDetentKind.Landing;
                return 1.0;
            }

            detent = FlapDetentKind.Up;
            return 0.0;
        }

        if (currentTarget < 0.15)
        {
            detent = FlapDetentKind.Takeoff;
            return TakeoffDetentFraction;
        }

        if (currentTarget < 0.70)
        {
            detent = FlapDetentKind.Landing;
            return 1.0;
        }

        detent = FlapDetentKind.Up;
        return 0.0;
    }

    /// <summary>
    /// True when flaps are significantly extended above 94% of <c>V_FE</c> (m/s EAS),
    /// warranting a cockpit/HUD overspeed warning before structural flap damage occurs.
    /// </summary>
    public static bool IsFlapOverspeed(
        double easMs,
        AircraftDefinition definition,
        double flapPosition)
    {
        if (definition.VfeFlapsMs <= 0.0 || flapPosition <= 0.15)
        {
            return false;
        }

        return easMs > definition.VfeFlapsMs * OverspeedWarningRatio;
    }

    /// <summary>Computes equivalent airspeed (m/s) from true speed and local density.</summary>
    public static double ComputeEasMs(double speedMs, double densityKgM3) =>
        speedMs * DeterministicMath.Sqrt(DeterministicMath.Max(0.0, densityKgM3) / 1.225);
}
