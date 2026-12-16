using System;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.World;

/// <summary>
/// Quality-synced shader fade and CPU placement ring distances (metres) for the three
/// forest geometry tiers (<c>NearLod0</c>, <c>NearImpostor</c>, <c>MidImpostor</c>).
/// </summary>
public readonly record struct ForestLodRanges(
    double NearFadeStart,
    double NearFadeEnd,
    double MidHandoverStart,
    double MidHandoverEnd,
    double NearLod0Radius,
    double NearRadius,
    double MidRadius);

/// <summary>
/// Pure, deterministic, zero-allocation forest LOD range and AGL-relief projection helpers
/// (spec 0017). Keeps CPU ring bounds synchronized with shader cross-fade uniforms across all
/// graphics presets, refocus drift windows, and mountain/valley terrain relief so no circular
/// bare gap opens between <c>NearImpostor</c> and <c>MidImpostor</c>.
/// </summary>
public static class ForestLodModel
{
    public const double BaseNearRefocusMeters = 400.0;
    public const double BaseMidRefocusMeters = 650.0;

    public const double DefaultNearFadeStart = 380.0;
    public const double DefaultNearFadeEnd = 520.0;
    public const double DefaultMidHandoverStart = 1800.0;
    public const double DefaultMidHandoverEnd = 2000.0;
    public const double BaseMidRadiusMeters = 8000.0;

    /// <summary>
    /// Upward terrain rise allowance (metres) when shrinking horizontal <c>NearRadius</c>
    /// at higher AGL so mountain ridges rising above the aircraft valley floor remain covered.
    /// </summary>
    public const double DefaultReliefAllowanceMeters = 350.0;

    /// <summary>
    /// Downward valley drop allowance (metres) when computing <c>MidMinRadius</c> so deep
    /// mountain valleys below the aircraft still have <c>Mid</c> trees overlapping the
    /// <c>NearImpostor</c> 3D fade-out shell.
    /// </summary>
    public const double DefaultValleyDropAllowanceMeters = 550.0;

    public static ForestLodRanges ComputeRanges(double detailScale)
    {
        double safeScale = double.IsFinite(detailScale) ? detailScale : 1.0;
        double clamped = DeterministicMath.Clamp(safeScale, 0.25, 2.0);
        double rangeScale = DeterministicMath.Clamp(clamped, 0.5, 1.25);
        double nearScale = rangeScale < 1.0 ? rangeScale : 1.0;

        double t = DeterministicMath.Clamp((nearScale - 0.5) / 0.5, 0.0, 1.0);
        double nearFadeStart = DeterministicMath.Clamp(220.0 + 160.0 * t, 220.0, 380.0);
        double nearFadeSpan = nearScale < 0.75 ? 100.0 : (nearScale < 1.0 ? 120.0 : 140.0);
        double nearFadeEnd = nearFadeStart + nearFadeSpan;

        double midHandoverEnd = DeterministicMath.Clamp(1200.0 + 800.0 * t, 1200.0, 2000.0);
        double midHandoverStart = midHandoverEnd - 200.0;

        double nearLod0Radius = nearFadeEnd + BaseNearRefocusMeters + 40.0;
        double nearRadius = midHandoverEnd + BaseNearRefocusMeters + 50.0;
        double midRadius = BaseMidRadiusMeters * rangeScale;

        return new ForestLodRanges(
            NearFadeStart: nearFadeStart,
            NearFadeEnd: nearFadeEnd,
            MidHandoverStart: midHandoverStart,
            MidHandoverEnd: midHandoverEnd,
            NearLod0Radius: nearLod0Radius,
            NearRadius: nearRadius,
            MidRadius: midRadius);
    }

    /// <summary>
    /// Computes the horizontal placement radius for <c>Near</c> instances at <paramref name="aglMeters"/>,
    /// smoothly shrinking only once vertical camera-to-canopy distance exceeds the 3D
    /// <c>MidHandoverEnd</c> shell minus <paramref name="reliefAllowanceMeters"/>.
    /// </summary>
    public static double ComputeEffectiveNearRadius(
        in ForestLodRanges ranges,
        double aglMeters,
        double reliefAllowanceMeters = DefaultReliefAllowanceMeters)
    {
        if (aglMeters <= 0.0 || !double.IsFinite(aglMeters))
        {
            return ranges.NearRadius;
        }

        double safeRelief = double.IsFinite(reliefAllowanceMeters) && reliefAllowanceMeters >= 0.0
            ? reliefAllowanceMeters
            : 0.0;
        double minDy = aglMeters > safeRelief ? aglMeters - safeRelief : 0.0;
        double max3d = ranges.MidHandoverEnd + 100.0;
        if (minDy >= max3d)
        {
            return 0.0;
        }

        double horiz = DeterministicMath.Sqrt(max3d * max3d - minDy * minDy)
            + BaseNearRefocusMeters + 50.0;
        return horiz < ranges.NearRadius ? horiz : ranges.NearRadius;
    }

    /// <summary>
    /// Computes the inner horizontal hole radius for <c>Mid</c> instances at <paramref name="aglMeters"/>,
    /// accounting for 3D slant distance, <see cref="BaseMidRefocusMeters"/> drift, and
    /// <paramref name="valleyDropAllowanceMeters"/> so <c>Mid</c> always starts inside
    /// <c>MidHandoverStart</c> from every camera angle over mountain valleys.
    /// </summary>
    public static double ComputeEffectiveMidMinRadius(
        in ForestLodRanges ranges,
        double aglMeters,
        double valleyDropAllowanceMeters = DefaultValleyDropAllowanceMeters)
    {
        double safeAgl = aglMeters > 0.0 && double.IsFinite(aglMeters) ? aglMeters : 0.0;
        double safeDrop = double.IsFinite(valleyDropAllowanceMeters) && valleyDropAllowanceMeters >= 0.0
            ? valleyDropAllowanceMeters
            : 0.0;
        double maxDy = safeAgl + safeDrop;
        double min3d = ranges.MidHandoverStart;
        if (maxDy >= min3d)
        {
            return 0.0;
        }

        double horiz = DeterministicMath.Sqrt(min3d * min3d - maxDy * maxDy)
            - BaseMidRefocusMeters - 50.0;
        return horiz > 0.0 ? horiz : 0.0;
    }
}
