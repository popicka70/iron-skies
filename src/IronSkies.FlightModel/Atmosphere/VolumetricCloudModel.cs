using System;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Atmosphere;

/// <summary>
/// Volumetric cloud quality parameters mapped deterministically from
/// <see cref="GraphicsQualityPreset"/> (Spec 0028).
/// </summary>
public readonly record struct VolumetricCloudQualityConfig(
    GraphicsQualityPreset Preset,
    double ResolutionScale,
    int CheckerboardSize,
    int PrimarySteps,
    int LightSteps);

/// <summary>
/// Deterministic sliding 2D cloud shadow map window parameters (Spec 0028 Phase 3).
/// Snapped in absolute ENU space so shadow texels remain world-locked across camera motion
/// and 4 km floating-origin rebases.
/// </summary>
public readonly record struct VolumetricCloudShadowParams(
    bool Active,
    int Resolution,
    int UpdateIntervalFrames,
    double CenterAbsEastM,
    double CenterAbsNorthM,
    double CenterRelEastM,
    double CenterRelNorthM,
    double ExtentMeters,
    double Strength);

/// <summary>
/// Deterministic WMO cloud genus morphology channels packed into <c>tex_weather2</c> (Spec 0058 Phase 3):
/// <list type="bullet">
/// <item><description><see cref="LowType"/>: 0.0–0.14 Stratus, 0.14–0.24 Nimbostratus, 0.30–0.44 Stratocumulus, 0.62–0.76 Cumulus, 0.85–1.00 Cumulonimbus.</description></item>
/// <item><description><see cref="MidType"/>: 0.08–0.22 Altostratus, 0.45–0.62 Altocumulus, 0.85–1.00 Cumulonimbus upper turret/anvil.</description></item>
/// <item><description><see cref="HighType"/>: 0.08–0.22 Cirrus filaments, 0.35–0.55 Cirrocumulus, 0.75–0.95 Cirrostratus veil.</description></item>
/// <item><description><see cref="FlowAngleDeg"/>: normalized meteorological wind/shear direction in <c>[0, 360)</c>.</description></item>
/// </list>
/// </summary>
public readonly record struct CloudMorphologyParams(
    double LowType,
    double MidType,
    double HighType,
    double FlowAngleDeg);

/// <summary>
/// Engine-free, deterministic, zero-allocation volumetric cloud simulation helpers
/// (Spec 0028 Phases 1 &amp; 3). Uses <see cref="DeterministicMath"/> and <c>double</c>
/// exclusively (zero <c>float</c>, zero <c>System.Math</c>, zero Godot types).
/// </summary>
public static class VolumetricCloudModel
{
    /// <summary>
    /// Exact world-space tiling period (metres) synchronized with
    /// <c>CloudShadowModel.WrapPeriodMeters</c> (<c>128 * 6,400 m = 819.2 km</c>).
    /// </summary>
    public const double WrapPeriodMeters = 819_200.0;

    /// <summary>Minimum cloud coverage below which volumetric rendering skips cleanly.</summary>
    public const double MinActiveCoverage = 0.01;

    /// <summary>Sliding 2D GPU cloud shadow map horizontal extent (140 × 140 km).</summary>
    public const double ShadowMapExtentMeters = 140_000.0;

    /// <summary>Cloud shadow map resolution on Low graphics quality (updated every 2 frames).</summary>
    public const int ShadowMapLowResolution = 256;

    /// <summary>Cloud shadow map resolution on Medium / High / Ultra quality (~273.4 m/texel).</summary>
    public const int ShadowMapHighResolution = 512;

    /// <summary>
    /// World-space snap quantum (<c>140,000 / 256 = 546.875 m</c>, exact multiple of both
    /// 256² and 512² texel sizes) preventing shadow texel swimming as the camera moves.
    /// </summary>
    public const double ShadowMapSnapMeters = ShadowMapExtentMeters / ShadowMapLowResolution;

    /// <summary>Solar elevation (degrees) at or below which cloud shadows are strictly inactive.</summary>
    public const double ShadowMapMinSunElevationDeg = 2.0;

    /// <summary>Normalized radial distance [0..1] where the shadow map starts fading to clear.</summary>
    public const double ShadowMapFadeStartFraction = 0.80;

    /// <summary>Normalized radial distance [0..1] where the shadow map reaches clear (1.0).</summary>
    public const double ShadowMapFadeEndFraction = 0.97;

    /// <summary>Vertical transition margin (metres) for smooth in-cloud entry/exit blending.</summary>
    public const double EdgeTransitionMeters = 120.0;

    /// <summary>Deterministic longest-edge caps for internal volumetric cloud raymarch targets.</summary>
    public const int MaxLowResExtentLow = 640;
    public const int MaxLowResExtentMedium = 800;
    public const int MaxLowResExtentHigh = 960;
    public const int MaxLowResExtentUltra = 1920;

    private static readonly VolumetricCloudQualityConfig LowQuality = new(
        Preset: GraphicsQualityPreset.Low,
        ResolutionScale: 0.25,
        CheckerboardSize: 2,
        PrimarySteps: 28,
        LightSteps: 4);

    private static readonly VolumetricCloudQualityConfig MediumQuality = new(
        Preset: GraphicsQualityPreset.Medium,
        ResolutionScale: 0.50,
        CheckerboardSize: 2,
        PrimarySteps: 36,
        LightSteps: 5);

    private static readonly VolumetricCloudQualityConfig HighQuality = new(
        Preset: GraphicsQualityPreset.High,
        ResolutionScale: 0.50,
        CheckerboardSize: 2,
        PrimarySteps: 48,
        LightSteps: 6);

    // Spec 0038 L3: CheckerboardSize 2 (a quarter of the rays per frame, history fills the rest) saves
    // 3.6 ms in the London storm at 3608x2030 and the frames stay within PSNR 53-62 dB of the full march
    // in three moving views (storm sideways, convective sky, storm with a rotating camera).
    private static readonly VolumetricCloudQualityConfig UltraQuality = new(
        Preset: GraphicsQualityPreset.Ultra,
        ResolutionScale: 0.50,
        CheckerboardSize: 2,
        PrimarySteps: 64,
        LightSteps: 6);

    /// <summary>
    /// Returns the deterministic volumetric cloud quality configuration for
    /// <paramref name="preset"/>.
    /// </summary>
    public static VolumetricCloudQualityConfig QualityFor(GraphicsQualityPreset preset) => preset switch
    {
        GraphicsQualityPreset.Low => LowQuality,
        GraphicsQualityPreset.Medium => MediumQuality,
        GraphicsQualityPreset.High => HighQuality,
        GraphicsQualityPreset.Ultra => UltraQuality,
        _ => HighQuality,
    };

    /// <summary>
    /// Computes the even-dimensioned internal raymarch resolution from the full viewport size,
    /// applying the preset scale and longest-edge cap so 4K viewports stay bounded.
    /// </summary>
    public static (int Width, int Height) ComputeLowResolution(
        int fullWidth,
        int fullHeight,
        GraphicsQualityPreset preset)
    {
        if (fullWidth <= 0 || fullHeight <= 0)
        {
            return (16, 16);
        }

        return ComputeLowResolution(fullWidth, fullHeight, QualityFor(preset), 0);
    }

    /// <summary>
    /// Same as the preset overload for an explicit <paramref name="cfg"/>; a
    /// <paramref name="maxExtentOverride"/> above zero replaces the preset's longest-edge cap.
    /// </summary>
    public static (int Width, int Height) ComputeLowResolution(
        int fullWidth,
        int fullHeight,
        in VolumetricCloudQualityConfig cfg,
        int maxExtentOverride)
    {
        if (fullWidth <= 0 || fullHeight <= 0)
        {
            return (16, 16);
        }

        double scaledW = fullWidth * cfg.ResolutionScale;
        double scaledH = fullHeight * cfg.ResolutionScale;
        int maxExtent = maxExtentOverride > 0
            ? maxExtentOverride
            : cfg.Preset switch
            {
                GraphicsQualityPreset.Low => MaxLowResExtentLow,
                GraphicsQualityPreset.Medium => MaxLowResExtentMedium,
                GraphicsQualityPreset.High => MaxLowResExtentHigh,
                GraphicsQualityPreset.Ultra => MaxLowResExtentUltra,
                _ => MaxLowResExtentHigh,
            };

        double longest = scaledW > scaledH ? scaledW : scaledH;
        if (longest > maxExtent)
        {
            double shrink = maxExtent / longest;
            scaledW *= shrink;
            scaledH *= shrink;
        }

        int width = (int)DeterministicMath.Floor(scaledW * 0.5 + 0.5) * 2;
        int height = (int)DeterministicMath.Floor(scaledH * 0.5 + 0.5) * 2;
        return (width < 16 ? 16 : width, height < 16 ? 16 : height);
    }

    /// <summary>
    /// Wraps <paramref name="value"/> into <c>[0, period)</c> in double precision without
    /// introducing negative zero or returning <paramref name="period"/>.
    /// </summary>
    public static double WrapPeriod(double value, double period)
    {
        if (!double.IsFinite(value) || !double.IsFinite(period) || period <= 0.0)
        {
            return 0.0;
        }

        double quotient = DeterministicMath.Floor(value / period);
        double wrapped = value - quotient * period;
        if (wrapped < 0.0)
        {
            wrapped += period;
        }

        return wrapped >= period || wrapped == 0.0 ? 0.0 : wrapped;
    }

    /// <summary>
    /// Supplies deterministic volumetric cloud decks for uniform legacy presets
    /// (<c>breezy</c>, <c>gusty</c>, <c>stormy</c>) that omit explicit <c>cloudLayers</c>
    /// in <c>presets.json</c> for backward test compatibility, while keeping <c>calm</c>
    /// strictly clear (<see langword="false"/>, zero coverage, 0.00 ms early-out).
    /// </summary>
    public static bool TryGetFallbackUniformClouds(
        string? presetName,
        out CloudLayerSpec lowCloud,
        out CloudLayerSpec midCloud,
        out CloudLayerSpec highCloud)
    {
        if (string.IsNullOrWhiteSpace(presetName))
        {
            lowCloud = default;
            midCloud = default;
            highCloud = default;
            return false;
        }

        ReadOnlySpan<char> name = presetName.AsSpan().Trim();
        if (name.Equals("breezy", StringComparison.OrdinalIgnoreCase))
        {
            lowCloud = new CloudLayerSpec(1_100.0, 2_750.0, 0.38, isStormCell: false);
            midCloud = default;
            highCloud = new CloudLayerSpec(7_800.0, 9_100.0, 0.18, isStormCell: false);
            return true;
        }

        if (name.Equals("gusty", StringComparison.OrdinalIgnoreCase))
        {
            lowCloud = new CloudLayerSpec(1_050.0, 2_950.0, 0.58, isStormCell: false);
            midCloud = new CloudLayerSpec(3_800.0, 5_200.0, 0.28, isStormCell: false);
            highCloud = new CloudLayerSpec(7_600.0, 9_000.0, 0.22, isStormCell: false);
            return true;
        }

        if (name.Equals("stormy", StringComparison.OrdinalIgnoreCase))
        {
            lowCloud = new CloudLayerSpec(650.0, 4_200.0, 0.92, isStormCell: true);
            midCloud = new CloudLayerSpec(3_600.0, 6_200.0, 0.72, isStormCell: true);
            highCloud = new CloudLayerSpec(7_500.0, 9_200.0, 0.45, isStormCell: false);
            return true;
        }

        lowCloud = default;
        midCloud = default;
        highCloud = default;
        return false;
    }

    /// <summary>
    /// Computes deterministic sliding 2D cloud shadow map window parameters snapped in
    /// absolute ENU space so shadow texels stay world-locked across camera motion and 4 km
    /// floating-origin rebases. Strictly returns inactive (<see cref="VolumetricCloudShadowParams.Active"/> == <c>false</c>)
    /// when clear (<paramref name="maxCloudCoverage"/> &lt;= <see cref="MinActiveCoverage"/>),
    /// at twilight/night (<paramref name="sunElevationDeg"/> &lt;= <see cref="ShadowMapMinSunElevationDeg"/>),
    /// or when any input is non-finite.
    /// </summary>
    public static VolumetricCloudShadowParams ComputeShadowMapParams(
        double camAbsEastM,
        double camAbsNorthM,
        double renderOriginEastM,
        double renderOriginNorthM,
        double maxCloudCoverage,
        double sunElevationDeg,
        GraphicsQualityPreset quality,
        double overcastFactor = 0.0)
    {
        if (!double.IsFinite(camAbsEastM)
            || !double.IsFinite(camAbsNorthM)
            || !double.IsFinite(renderOriginEastM)
            || !double.IsFinite(renderOriginNorthM)
            || !double.IsFinite(maxCloudCoverage)
            || !double.IsFinite(sunElevationDeg)
            || !double.IsFinite(overcastFactor))
        {
            return default;
        }

        if (maxCloudCoverage <= MinActiveCoverage || sunElevationDeg <= ShadowMapMinSunElevationDeg)
        {
            return default;
        }

        double sunFade = WeatherVisualParams.SmoothStep(ShadowMapMinSunElevationDeg, 12.0, sunElevationDeg);
        double safeOvercast = DeterministicMath.Clamp(overcastFactor, 0.0, 1.0);
        // Prevent double-darkening when global overcast already dims DirectionalLightEnergy,
        // while keeping broken cumulus streets and storm-front walls crisp and deep.
        double overcastBalance = 1.0 - 0.30 * WeatherVisualParams.SmoothStep(0.75, 0.98, safeOvercast);
        double strength = DeterministicMath.Clamp(sunFade * overcastBalance, 0.0, 1.0);
        if (strength <= 1e-4)
        {
            return default;
        }

        int resolution = quality == GraphicsQualityPreset.Low
            ? ShadowMapLowResolution
            : ShadowMapHighResolution;
        int updateInterval = quality == GraphicsQualityPreset.Low ? 2 : 1;

        double centerAbsE = DeterministicMath.Floor(camAbsEastM / ShadowMapSnapMeters + 0.5) * ShadowMapSnapMeters;
        double centerAbsN = DeterministicMath.Floor(camAbsNorthM / ShadowMapSnapMeters + 0.5) * ShadowMapSnapMeters;

        return new VolumetricCloudShadowParams(
            Active: true,
            Resolution: resolution,
            UpdateIntervalFrames: updateInterval,
            CenterAbsEastM: centerAbsE,
            CenterAbsNorthM: centerAbsN,
            CenterRelEastM: centerAbsE - renderOriginEastM,
            CenterRelNorthM: centerAbsN - renderOriginNorthM,
            ExtentMeters: ShadowMapExtentMeters,
            Strength: strength);
    }

    /// <summary>
    /// Deterministically classifies WMO low/mid/high cloud genera and shear/flow alignment
    /// from an atmospheric sample and resolved cloud layers (zero allocations, pure <c>double</c>).
    /// </summary>
    public static CloudMorphologyParams ClassifyMorphology(
        in WeatherSample sample,
        in CloudLayerSpec low,
        in CloudLayerSpec mid,
        in CloudLayerSpec high,
        double stormWeight)
    {
        double clampedStorm = double.IsFinite(stormWeight)
            ? DeterministicMath.Clamp(stormWeight, 0.0, 1.0)
            : 0.0;
        double precip = double.IsFinite(sample.PrecipitationIntensity)
            ? DeterministicMath.Clamp(sample.PrecipitationIntensity, 0.0, 1.0)
            : 0.0;
        double thunder = double.IsFinite(sample.ThunderstormActivity)
            ? DeterministicMath.Clamp(sample.ThunderstormActivity, 0.0, 1.0)
            : 0.0;

        // Low genus: 0.06..0.14 St, 0.14..0.24 Ns, 0.30..0.44 Sc, 0.62..0.76 Cu, 0.85..1.00 Cb.
        double lowType = 0.66;
        if (low.Coverage > MinActiveCoverage)
        {
            double lowThickness = DeterministicMath.Max(0.0, low.TopMslM - low.BaseMslM);
            if (clampedStorm >= 0.45 || low.IsStormCell || thunder >= 0.45)
            {
                double strength = DeterministicMath.Clamp(
                    DeterministicMath.Max(clampedStorm, thunder), 0.0, 1.0);
                lowType = 0.85 + 0.15 * strength;
            }
            else if (low.BaseMslM < 550.0 && lowThickness < 950.0 && clampedStorm < 0.25)
            {
                double thickT = DeterministicMath.Clamp(lowThickness / 950.0, 0.0, 1.0);
                lowType = 0.06 + 0.08 * thickT;
            }
            else if (low.Coverage > 0.78 && precip > 0.35 && thunder < 0.30)
            {
                double rainT = DeterministicMath.Clamp((precip - 0.35) / 0.65, 0.0, 1.0);
                lowType = 0.14 + 0.10 * rainT;
            }
            else if (low.Coverage >= 0.52)
            {
                double covT = DeterministicMath.Clamp((low.Coverage - 0.52) / 0.48, 0.0, 1.0);
                lowType = 0.30 + 0.14 * (1.0 - covT);
            }
            else
            {
                double vertT = DeterministicMath.Clamp((lowThickness - 700.0) / 1_900.0, 0.0, 1.0);
                lowType = 0.62 + 0.14 * vertT;
            }
        }

        // Mid genus: 0.08..0.22 As, 0.45..0.62 Ac, 0.85..1.00 Cb upper turret/anvil.
        double midType = 0.50;
        if (mid.Coverage > MinActiveCoverage)
        {
            if (clampedStorm >= 0.45 || mid.IsStormCell || thunder >= 0.45)
            {
                double strength = DeterministicMath.Clamp(
                    DeterministicMath.Max(clampedStorm, thunder), 0.0, 1.0);
                midType = 0.85 + 0.15 * strength;
            }
            else if (mid.Coverage >= 0.65 || (precip > 0.30 && mid.Coverage >= 0.42))
            {
                double sheetT = DeterministicMath.Clamp((mid.Coverage - 0.42) / 0.58, 0.0, 1.0);
                midType = 0.22 - 0.14 * sheetT;
            }
            else
            {
                double covT = DeterministicMath.Clamp(mid.Coverage / 0.65, 0.0, 1.0);
                midType = 0.45 + 0.17 * covT;
            }
        }

        // High genus: 0.08..0.22 Ci, 0.35..0.55 Cc, 0.75..0.95 Cs.
        double highType = 0.14;
        if (high.Coverage > MinActiveCoverage)
        {
            if (high.Coverage < 0.35)
            {
                double t = DeterministicMath.Clamp(high.Coverage / 0.35, 0.0, 1.0);
                highType = 0.08 + 0.14 * t;
            }
            else if (high.Coverage <= 0.65)
            {
                double t = DeterministicMath.Clamp((high.Coverage - 0.35) / 0.30, 0.0, 1.0);
                highType = 0.35 + 0.20 * t;
            }
            else
            {
                double t = DeterministicMath.Clamp((high.Coverage - 0.65) / 0.35, 0.0, 1.0);
                highType = 0.75 + 0.20 * t;
            }
        }

        double flowAngleDeg = double.IsFinite(sample.WindDirectionDeg)
            ? WeatherRegion.NormalizeDirection(sample.WindDirectionDeg)
            : 270.0;
        if (flowAngleDeg >= 360.0 || flowAngleDeg == 0.0)
        {
            flowAngleDeg = 0.0;
        }

        return new CloudMorphologyParams(
            LowType: DeterministicMath.Clamp(lowType, 0.0, 1.0),
            MidType: DeterministicMath.Clamp(midType, 0.0, 1.0),
            HighType: DeterministicMath.Clamp(highType, 0.0, 1.0),
            FlowAngleDeg: flowAngleDeg);
    }

}
