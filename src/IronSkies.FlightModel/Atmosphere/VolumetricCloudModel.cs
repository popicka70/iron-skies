using System;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Atmosphere;

/// <summary>
/// Observer altitude band relative to the active primary volumetric cloud deck.
/// </summary>
public enum CloudAltitudeBand
{
    BelowDeck = 0,
    InCloud = 1,
    AboveDeck = 2,
}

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
/// Double-precision wrapped horizontal wind advection offsets (metres ENU) for the low,
/// mid, and high cloud decks, plus floating-origin-relative offsets synchronized to
/// <see cref="VolumetricCloudModel.WrapPeriodMeters"/> so 4 km origin rebases never snap
/// or jitter volumetric cloud coordinates.
/// </summary>
public readonly record struct CloudAdvectionOffsets(
    double LowOffsetEastM,
    double LowOffsetNorthM,
    double MidOffsetEastM,
    double MidOffsetNorthM,
    double HighOffsetEastM,
    double HighOffsetNorthM,
    double LowOriginRelativeEastM,
    double LowOriginRelativeNorthM,
    double MidOriginRelativeEastM,
    double MidOriginRelativeNorthM,
    double HighOriginRelativeEastM,
    double HighOriginRelativeNorthM);

/// <summary>
/// Altitude-dependent cloud deck state and overhead optical transmittance at the
/// observer's MSL altitude.
/// </summary>
public readonly record struct CloudDeckAltitudeState(
    CloudAltitudeBand Band,
    double DeckBlend,
    double InCloudFactor,
    double OverheadOpticalDepth,
    double OverheadTransmittance,
    double EffectiveBaseMslM,
    double EffectiveTopMslM);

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

    /// <summary>Minimum clamped solar elevation (degrees) for sun-angle horizontal shadow shift.</summary>
    public const double ShadowMapMinProjectionElevationDeg = 8.0;

    /// <summary>Maximum horizontal sun-projection shift (metres), matching CloudShadowModel.</summary>
    public const double ShadowMapMaxProjectionShiftMeters = 12_000.0;

    /// <summary>Normalized radial distance [0..1] where the shadow map starts fading to clear.</summary>
    public const double ShadowMapFadeStartFraction = 0.80;

    /// <summary>Normalized radial distance [0..1] where the shadow map reaches clear (1.0).</summary>
    public const double ShadowMapFadeEndFraction = 0.97;

    /// <summary>Ratio of low-deck cloud advection speed to surface wind speed (matches CloudShadowModel).</summary>
    public const double LowDriftSpeedFactor = 1.25;

    /// <summary>Ratio of mid-deck cloud advection speed to surface wind speed (altitude wind shear).</summary>
    public const double MidDriftSpeedFactor = 1.65;

    /// <summary>Ratio of high-deck cirrus advection speed to surface wind speed.</summary>
    public const double HighDriftSpeedFactor = 2.15;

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
    /// Computes double-precision wrapped horizontal wind advection offsets per cloud deck
    /// (low, mid, high) and origin-relative offsets so 4 km floating-origin rebases remain
    /// bit-invariant.
    ///
    /// <para>Wind direction follows the meteorological <i>from</i> convention (0° = from North,
    /// 90° = from East), so air moves toward <c>(-sin θ, -cos θ)</c> in ENU metres.</para>
    /// </summary>
    public static CloudAdvectionOffsets ComputeAdvection(
        double windSpeedMs,
        double windDirectionDeg,
        double simTimeSec,
        double renderOriginEastM = 0.0,
        double renderOriginNorthM = 0.0)
    {
        if (!double.IsFinite(windSpeedMs)
            || !double.IsFinite(windDirectionDeg)
            || !double.IsFinite(simTimeSec)
            || !double.IsFinite(renderOriginEastM)
            || !double.IsFinite(renderOriginNorthM))
        {
            return default;
        }

        double speed = DeterministicMath.Clamp(windSpeedMs, 0.0, 80.0);
        double rad = windDirectionDeg * DeterministicMath.DegToRad;
        double moveEast = -DeterministicMath.Sin(rad);
        double moveNorth = -DeterministicMath.Cos(rad);

        double baseDist = speed * simTimeSec;
        double lowEast = moveEast * baseDist * LowDriftSpeedFactor;
        double lowNorth = moveNorth * baseDist * LowDriftSpeedFactor;
        double midEast = moveEast * baseDist * MidDriftSpeedFactor;
        double midNorth = moveNorth * baseDist * MidDriftSpeedFactor;
        double highEast = moveEast * baseDist * HighDriftSpeedFactor;
        double highNorth = moveNorth * baseDist * HighDriftSpeedFactor;

        return new CloudAdvectionOffsets(
            LowOffsetEastM: WrapPeriod(lowEast, WrapPeriodMeters),
            LowOffsetNorthM: WrapPeriod(lowNorth, WrapPeriodMeters),
            MidOffsetEastM: WrapPeriod(midEast, WrapPeriodMeters),
            MidOffsetNorthM: WrapPeriod(midNorth, WrapPeriodMeters),
            HighOffsetEastM: WrapPeriod(highEast, WrapPeriodMeters),
            HighOffsetNorthM: WrapPeriod(highNorth, WrapPeriodMeters),
            LowOriginRelativeEastM: WrapPeriod(renderOriginEastM - lowEast, WrapPeriodMeters),
            LowOriginRelativeNorthM: WrapPeriod(renderOriginNorthM - lowNorth, WrapPeriodMeters),
            MidOriginRelativeEastM: WrapPeriod(renderOriginEastM - midEast, WrapPeriodMeters),
            MidOriginRelativeNorthM: WrapPeriod(renderOriginNorthM - midNorth, WrapPeriodMeters),
            HighOriginRelativeEastM: WrapPeriod(renderOriginEastM - highEast, WrapPeriodMeters),
            HighOriginRelativeNorthM: WrapPeriod(renderOriginNorthM - highNorth, WrapPeriodMeters));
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
    /// Classifies observer altitude relative to the active cloud layers in
    /// <paramref name="sample"/> and computes smooth deck blend, in-cloud immersion factor,
    /// and overhead optical depth / transmittance above the observer.
    /// </summary>
    public static CloudDeckAltitudeState EvaluateAltitudeState(in WeatherSample sample)
    {
        CloudLayerSpec low = sample.LowCloud;
        CloudLayerSpec mid = sample.MidCloud;
        CloudLayerSpec high = sample.HighCloud;
        return EvaluateAltitudeState(
            sample.AltitudeMslM,
            in low,
            in mid,
            in high,
            sample.HasStormCell);
    }

    /// <summary>
    /// Classifies <paramref name="altitudeMslM"/> relative to the low/mid/high cloud layers
    /// and estimates overhead optical depth and Beer-Lambert solar transmittance above the
    /// aircraft (<c>1.0</c> above the cloud tops, naturally attenuated below thick decks).
    /// </summary>
    public static CloudDeckAltitudeState EvaluateAltitudeState(
        double altitudeMslM,
        in CloudLayerSpec lowCloud,
        in CloudLayerSpec midCloud,
        in CloudLayerSpec highCloud,
        bool hasStormCell = false)
    {
        if (!double.IsFinite(altitudeMslM))
        {
            return new CloudDeckAltitudeState(
                Band: CloudAltitudeBand.BelowDeck,
                DeckBlend: 0.0,
                InCloudFactor: 0.0,
                OverheadOpticalDepth: 0.0,
                OverheadTransmittance: 1.0,
                EffectiveBaseMslM: 0.0,
                EffectiveTopMslM: 0.0);
        }

        bool hasLow = lowCloud.Coverage > MinActiveCoverage && lowCloud.TopMslM > lowCloud.BaseMslM;
        bool hasMid = midCloud.Coverage > MinActiveCoverage && midCloud.TopMslM > midCloud.BaseMslM;
        bool hasHigh = highCloud.Coverage > MinActiveCoverage && highCloud.TopMslM > highCloud.BaseMslM;

        if (!hasLow && !hasMid && !hasHigh)
        {
            return new CloudDeckAltitudeState(
                Band: CloudAltitudeBand.BelowDeck,
                DeckBlend: 0.0,
                InCloudFactor: 0.0,
                OverheadOpticalDepth: 0.0,
                OverheadTransmittance: 1.0,
                EffectiveBaseMslM: 0.0,
                EffectiveTopMslM: 0.0);
        }

        // Primary volumetric deck spans active low and mid clouds (or high if only cirrus exists).
        double effectiveBase;
        double effectiveTop;
        if (hasLow || hasMid)
        {
            effectiveBase = hasLow && hasMid
                ? DeterministicMath.Min(lowCloud.BaseMslM, midCloud.BaseMslM)
                : (hasLow ? lowCloud.BaseMslM : midCloud.BaseMslM);
            effectiveTop = hasLow && hasMid
                ? DeterministicMath.Max(lowCloud.TopMslM, midCloud.TopMslM)
                : (hasLow ? lowCloud.TopMslM : midCloud.TopMslM);
        }
        else
        {
            effectiveBase = highCloud.BaseMslM;
            effectiveTop = highCloud.TopMslM;
        }

        CloudAltitudeBand band;
        if (altitudeMslM < effectiveBase)
        {
            band = CloudAltitudeBand.BelowDeck;
        }
        else if (altitudeMslM <= effectiveTop)
        {
            band = CloudAltitudeBand.InCloud;
        }
        else
        {
            band = CloudAltitudeBand.AboveDeck;
        }

        double deckBlend = WeatherVisualParams.SmoothStep(effectiveBase, effectiveTop, altitudeMslM);

        // Smooth in-cloud immersion factor peaks inside whichever active deck contains the aircraft.
        double inLow = hasLow ? LayerImmersion(altitudeMslM, in lowCloud, 1.0) : 0.0;
        double inMid = hasMid ? LayerImmersion(altitudeMslM, in midCloud, 0.85) : 0.0;
        double inHigh = hasHigh ? LayerImmersion(altitudeMslM, in highCloud, 0.25) : 0.0;
        double inCloudFactor = DeterministicMath.Clamp(
            DeterministicMath.Max(inLow, DeterministicMath.Max(inMid, inHigh)),
            0.0,
            1.0);

        // Integrate remaining overhead optical depth above altitudeMslM across all active decks.
        double stormGain = hasStormCell ? 1.45 : 1.0;
        double tau = 0.0;
        if (hasLow)
        {
            double fracAbove = LayerFractionAbove(altitudeMslM, in lowCloud);
            double thicknessKm = DeterministicMath.Max(0.25, (lowCloud.TopMslM - lowCloud.BaseMslM) * 0.001);
            double layerStorm = lowCloud.IsStormCell ? 1.35 : 1.0;
            tau += fracAbove * lowCloud.Coverage * lowCloud.Coverage * (0.68 + 0.22 * thicknessKm) * layerStorm * stormGain;
        }

        if (hasMid)
        {
            double fracAbove = LayerFractionAbove(altitudeMslM, in midCloud);
            double thicknessKm = DeterministicMath.Max(0.25, (midCloud.TopMslM - midCloud.BaseMslM) * 0.001);
            double layerStorm = midCloud.IsStormCell ? 1.25 : 1.0;
            tau += fracAbove * midCloud.Coverage * midCloud.Coverage * (0.45 + 0.16 * thicknessKm) * layerStorm;
        }

        if (hasHigh)
        {
            double fracAbove = LayerFractionAbove(altitudeMslM, in highCloud);
            tau += fracAbove * highCloud.Coverage * 0.14;
        }

        double transmittance = tau <= 1e-9 ? 1.0 : DeterministicMath.Exp(-tau);
        transmittance = DeterministicMath.Clamp(transmittance, 0.0, 1.0);

        return new CloudDeckAltitudeState(
            Band: band,
            DeckBlend: deckBlend,
            InCloudFactor: inCloudFactor,
            OverheadOpticalDepth: tau,
            OverheadTransmittance: transmittance,
            EffectiveBaseMslM: effectiveBase,
            EffectiveTopMslM: effectiveTop);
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
    /// Computes the horizontal ENU offset (+East, +North) from a ground/observer point toward
    /// the sun up to <paramref name="altitudeDeltaM"/> above the observer, clamped by
    /// <see cref="ShadowMapMinProjectionElevationDeg"/> and <see cref="ShadowMapMaxProjectionShiftMeters"/>.
    /// </summary>
    public static void ComputeSunProjectionShift(
        double altitudeDeltaM,
        double sunElevationDeg,
        double sunDirX,
        double sunDirZ,
        out double shiftEastM,
        out double shiftNorthM)
    {
        shiftEastM = 0.0;
        shiftNorthM = 0.0;
        if (!double.IsFinite(altitudeDeltaM)
            || !double.IsFinite(sunElevationDeg)
            || !double.IsFinite(sunDirX)
            || !double.IsFinite(sunDirZ)
            || altitudeDeltaM <= 0.0
            || sunElevationDeg <= ShadowMapMinSunElevationDeg)
        {
            return;
        }

        double sunEast = sunDirX;
        double sunNorth = -sunDirZ;
        double horizLen = DeterministicMath.Sqrt(sunEast * sunEast + sunNorth * sunNorth);
        if (horizLen <= 1e-6)
        {
            return;
        }

        double clampedElevRad = DeterministicMath.Clamp(
            sunElevationDeg, ShadowMapMinProjectionElevationDeg, 89.5) * DeterministicMath.DegToRad;
        double sinE = DeterministicMath.Sin(clampedElevRad);
        double cosE = DeterministicMath.Cos(clampedElevRad);
        double tanE = sinE / DeterministicMath.Max(cosE, 1e-6);
        double dist = tanE > 1e-6
            ? DeterministicMath.Clamp(altitudeDeltaM / tanE, 0.0, ShadowMapMaxProjectionShiftMeters)
            : ShadowMapMaxProjectionShiftMeters;

        double invHoriz = 1.0 / horizLen;
        shiftEastM = sunEast * invHoriz * dist;
        shiftNorthM = sunNorth * invHoriz * dist;
    }

    /// <summary>
    /// Evaluates local sun-projected solar transmittance in <c>[0, 1]</c> at an aircraft's
    /// 3D world position, smoothly darkening the airframe &amp; cockpit beneath cumulus/storm
    /// clouds while brightening them inside sunlit blue-sky corridors and above cloud tops.
    /// </summary>
    public static double EvaluateLocalSunTransmittance(
        double obsAbsEastM,
        double obsAbsNorthM,
        double obsAltMslM,
        double sunElevationDeg,
        double sunDirX,
        double sunDirZ,
        in CloudLayerSpec lowCloud,
        in CloudLayerSpec midCloud,
        in CloudLayerSpec highCloud,
        bool hasStormCell,
        double windSpeedMs,
        double windDirDeg,
        double simTimeSec)
    {
        if (!double.IsFinite(obsAbsEastM)
            || !double.IsFinite(obsAbsNorthM)
            || !double.IsFinite(obsAltMslM)
            || !double.IsFinite(sunElevationDeg)
            || sunElevationDeg <= ShadowMapMinSunElevationDeg)
        {
            return 1.0;
        }

        CloudDeckAltitudeState altState = EvaluateAltitudeState(
            obsAltMslM, in lowCloud, in midCloud, in highCloud, hasStormCell);
        if (altState.OverheadOpticalDepth <= 1e-6)
        {
            return 1.0;
        }

        double midAltM = 0.5 * (altState.EffectiveBaseMslM + altState.EffectiveTopMslM);
        double altDelta = DeterministicMath.Max(0.0, midAltM - obsAltMslM);
        ComputeSunProjectionShift(
            altDelta, sunElevationDeg, sunDirX, sunDirZ,
            out double shiftE, out double shiftN);

        CloudAdvectionOffsets adv = ComputeAdvection(
            windSpeedMs, windDirDeg, simTimeSec, 0.0, 0.0);

        double projE = WrapPeriod(obsAbsEastM + shiftE - adv.LowOffsetEastM, WrapPeriodMeters);
        double projN = WrapPeriod(obsAbsNorthM + shiftN - adv.LowOffsetNorthM, WrapPeriodMeters);

        // Smooth deterministic multi-scale cumulus corridor modulation matching macro/meso
        // cloud wavelengths (40.96 km / 16.384 km) so broken clouds produce natural sunlit
        // corridors and shaded cloud bellies while solid overcast stays uniformly shaded.
        double twoPi = 2.0 * DeterministicMath.Pi;
        double e1 = projE * (twoPi / 40_960.0);
        double n1 = projN * (twoPi / 40_960.0);
        double e2 = (0.8 * projE - 0.6 * projN) * (twoPi / 16_384.0);
        double n2 = (0.6 * projE + 0.8 * projN) * (twoPi / 16_384.0);
        double macro = 0.5 + 0.5 * (DeterministicMath.Sin(e1) * DeterministicMath.Cos(n1));
        double meso = 0.5 + 0.5 * (DeterministicMath.Cos(e2 + 0.7) * DeterministicMath.Sin(n2 - 0.4));
        double cellField = 0.55 * macro + 0.45 * meso;

        double maxCov = DeterministicMath.Max(lowCloud.Coverage, midCloud.Coverage);
        double thresh = 0.72 - 0.58 * DeterministicMath.Clamp(maxCov, 0.0, 1.0);
        double cellMask = WeatherVisualParams.SmoothStep(thresh - 0.16, thresh + 0.16, cellField);
        double overcastFill = WeatherVisualParams.SmoothStep(0.72, 0.96, maxCov);
        double localMod = overcastFill + (1.0 - overcastFill) * (0.18 + 1.15 * cellMask);

        double effTau = altState.OverheadOpticalDepth * localMod;
        double trans = effTau <= 1e-9 ? 1.0 : DeterministicMath.Exp(-effTau);
        return DeterministicMath.Clamp(trans, 0.0, 1.0);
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

    private static double LayerFractionAbove(double altitudeMslM, in CloudLayerSpec layer)
    {
        if (altitudeMslM <= layer.BaseMslM)
        {
            return 1.0;
        }

        if (altitudeMslM >= layer.TopMslM)
        {
            return 0.0;
        }

        double thickness = layer.TopMslM - layer.BaseMslM;
        return thickness > 1e-6
            ? DeterministicMath.Clamp((layer.TopMslM - altitudeMslM) / thickness, 0.0, 1.0)
            : 0.0;
    }

    private static double LayerImmersion(double altitudeMslM, in CloudLayerSpec layer, double densityScale)
    {
        double thickness = layer.TopMslM - layer.BaseMslM;
        if (thickness <= 1e-6 || altitudeMslM <= layer.BaseMslM || altitudeMslM >= layer.TopMslM)
        {
            return 0.0;
        }

        double margin = DeterministicMath.Min(EdgeTransitionMeters, thickness * 0.35);
        double enter = WeatherVisualParams.SmoothStep(layer.BaseMslM, layer.BaseMslM + margin, altitudeMslM);
        double exit = 1.0 - WeatherVisualParams.SmoothStep(layer.TopMslM - margin, layer.TopMslM, altitudeMslM);
        return enter * exit * layer.Coverage * densityScale;
    }
}
