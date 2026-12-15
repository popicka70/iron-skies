using System;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Atmosphere;

/// <summary>
/// Resolved Godot depth-fog and aerial-perspective parameters for a given outer view range
/// and meteorological extinction state.
/// </summary>
public readonly record struct FogBandParams(
    double BeginMeters,
    double EndMeters,
    double Curve,
    double Density,
    double SkyAffect,
    double AerialPerspective);

/// <summary>
/// Deterministic, zero-allocation continuous aerial-perspective depth-fog model (ADR-0025 / Spec 0043).
/// Uses strictly double-precision math (no <c>float</c> in <c>IronSkies.FlightModel</c>).
/// Replaces the 55%-outer dead zone with continuous haze starting within 1.5 km while preserving
/// meteorological Koschmieder fog banks below 8.5 km visibility.
/// </summary>
public static class AtmosphericFogModel
{
    public const double ClearBeginMaxMeters = 1_500.0;
    public const double ClearBeginFraction = 0.08;
    public const double ClearCurve = 1.55;
    public const double ClearSkyAffect = 0.12;
    public const double ClearAerialPerspective = 0.84;

    public static FogBandParams Compute(
        double outerMeters,
        double sigma,
        double effectiveVisibilityKm)
    {
        double safeOuter = DeterministicMath.Max(outerMeters, 500.0);
        double clearBegin = DeterministicMath.Min(ClearBeginMaxMeters, safeOuter * ClearBeginFraction);

        if (double.IsNaN(sigma))
        {
            return new FogBandParams(
                BeginMeters: clearBegin,
                EndMeters: safeOuter,
                Curve: ClearCurve,
                Density: 1.0,
                SkyAffect: ClearSkyAffect,
                AerialPerspective: ClearAerialPerspective);
        }

        if (effectiveVisibilityKm >= 8.5)
        {
            double clearDensity = 1.0 - DeterministicMath.Exp(-sigma * (safeOuter - clearBegin));
            return new FogBandParams(
                BeginMeters: clearBegin,
                EndMeters: safeOuter,
                Curve: ClearCurve,
                Density: DeterministicMath.Clamp(clearDensity, 0.90, 1.0),
                SkyAffect: ClearSkyAffect,
                AerialPerspective: ClearAerialPerspective);
        }

        // Dense fog bank / heavy storm (< 8.5 km): pull depth fog inward to match
        // meteorological visibility V instead of the 30 km minimum mesh radius.
        double bankWeight = 1.0 - WeatherVisualParams.SmoothStep(1.2, 8.5, effectiveVisibilityKm);
        double visScale = effectiveVisibilityKm < 4.0 ? 1.5 : 2.1;
        double visEnd = DeterministicMath.Clamp(visScale * effectiveVisibilityKm * 1000.0, 500.0, safeOuter);
        double fogEnd = visEnd + (safeOuter - visEnd) * (1.0 - bankWeight);
        double fogBeginClear = DeterministicMath.Min(ClearBeginMaxMeters, fogEnd * ClearBeginFraction);
        double fogBegin = DeterministicMath.Lerp(fogBeginClear, fogEnd * ClearBeginFraction, bankWeight);
        double fogCurve = ClearCurve - 0.25 * bankWeight;
        double bankDensity = 1.0 - DeterministicMath.Exp(-sigma * DeterministicMath.Max(fogEnd - fogBegin, 1.0));

        return new FogBandParams(
            BeginMeters: fogBegin,
            EndMeters: fogEnd,
            Curve: fogCurve,
            Density: DeterministicMath.Clamp(bankDensity, 0.92, 1.0),
            SkyAffect: ClearSkyAffect + 0.64 * bankWeight,
            AerialPerspective: ClearAerialPerspective - 0.50 * bankWeight);
    }
}
