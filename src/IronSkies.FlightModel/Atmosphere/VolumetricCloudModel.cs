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
/// Engine-free, deterministic, zero-allocation volumetric cloud simulation helpers
/// (Spec 0028 Phase 1). Uses <see cref="DeterministicMath"/> and <c>double</c>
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

    /// <summary>Ratio of low-deck cloud advection speed to surface wind speed (matches CloudShadowModel).</summary>
    public const double LowDriftSpeedFactor = 1.25;

    /// <summary>Ratio of mid-deck cloud advection speed to surface wind speed (altitude wind shear).</summary>
    public const double MidDriftSpeedFactor = 1.65;

    /// <summary>Ratio of high-deck cirrus advection speed to surface wind speed.</summary>
    public const double HighDriftSpeedFactor = 2.15;

    /// <summary>Vertical transition margin (metres) for smooth in-cloud entry/exit blending.</summary>
    public const double EdgeTransitionMeters = 120.0;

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

    private static readonly VolumetricCloudQualityConfig UltraQuality = new(
        Preset: GraphicsQualityPreset.Ultra,
        ResolutionScale: 0.50,
        CheckerboardSize: 1,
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
