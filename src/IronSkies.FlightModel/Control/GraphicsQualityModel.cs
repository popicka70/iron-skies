using System;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Control;

/// <summary>
/// User-selectable rendering quality presets.
/// </summary>
public enum GraphicsQualityPreset
{
    Low = 0,
    Medium = 1,
    High = 2,
    Ultra = 3,
}

/// <summary>
/// Tonemapping operator applied to HDR scene radiance.
/// </summary>
public enum GraphicsTonemapMode
{
    Linear = 0,
    Reinhardt = 1,
    Filmic = 2,
    Aces = 3,
    Agx = 4,
}

/// <summary>
/// Anti-aliasing mode applied to the primary 3D viewport.
/// </summary>
public enum GraphicsAntiAliasingMode
{
    Off = 0,
    Fxaa = 1,
    Msaa2x = 2,
    Msaa4x = 3,
}

/// <summary>
/// User-selectable anti-aliasing technique. <see cref="Auto"/> follows the quality preset
/// (and its 4K budget rule); every other value overrides the preset at any resolution.
/// </summary>
public enum GraphicsAntiAliasingSetting
{
    Auto = 0,
    Off = 1,
    Fxaa = 2,
    Smaa = 3,
    Msaa2x = 4,
    Msaa4x = 5,
    Taa = 6,
    Fsr2 = 7,
}

/// <summary>
/// How <c>Ultra</c> gives up GPU time at 4K (spec 0038 L3, owner decision pending): see
/// <see cref="GraphicsQualityModel.UhdUltraBudgetProfile"/>.
/// </summary>
public enum UhdUltraBudgetMode
{
    /// <summary>Keeps MSAA 4x and every detail setting; drops SSAO and SSIL (the same trade as 4K <c>High</c>).</summary>
    AoOff = 0,

    /// <summary>Keeps SSAO (half resolution); drops SSIL, MSAA 4x to 2x on Automatic AA, High-quality volumetric clouds.</summary>
    KeepAo = 1,
}

/// <summary>
/// Screen-space (post-process) anti-aliasing filter.
/// </summary>
public enum GraphicsScreenSpaceAa
{
    Off = 0,
    Fxaa = 1,
    Smaa = 2,
}

/// <summary>
/// The concrete viewport anti-aliasing state resolved from a preset and the user setting.
/// <see cref="Fsr2"/> means FSR 2.2 at native resolution (render scale 1.0).
/// </summary>
public readonly record struct ResolvedAntiAliasing(
    int MsaaSamples,
    GraphicsScreenSpaceAa ScreenSpace,
    bool Taa,
    bool Fsr2);

/// <summary>
/// Engine-free rendering quality parameter bundle for a <see cref="GraphicsQualityPreset"/>.
/// All continuous values use deterministic double-precision scalars.
/// </summary>
public readonly record struct GraphicsQualityProfile(
    GraphicsQualityPreset Preset,
    GraphicsTonemapMode Tonemap,
    double TonemapExposure,
    double TonemapWhite,
    double TonemapAgxContrast,
    bool GlowEnabled,
    double GlowIntensity,
    double GlowBloom,
    double GlowHdrThreshold,
    bool SsaoEnabled,
    double SsaoIntensity,
    double SsaoRadius,
    int SsaoQuality,
    bool SsilEnabled,
    double SsilIntensity,
    int DirectionalShadowResolution,
    int DirectionalShadowFilterQuality,
    double DirectionalShadowSplitBias,
    double DirectionalShadowMaxDistance,
    GraphicsAntiAliasingMode AntiAliasing,
    int MsaaSamples,
    bool FxaaEnabled,
    double TerrainLodScale,
    double VegetationDetailScale,
    double CloudDetailScale,
    bool VolumetricFogEnabled = false,
    int VolumetricFogDetail = 0,
    double VolumetricFogLengthScale = 1.0,
    bool SdfgiEnabled = false,
    int SdfgiCascades = 4,
    double SdfgiMinCellSize = 2.5,
    double SdfgiBounceFeedback = 0.0,
    double SdfgiEnergy = 0.0,
    double StructureDetailScale = 1.0,
    bool SsaoHalfSize = true,
    bool DirectionalShadowBlendSplits = false,
    GraphicsQualityPreset? VolumetricCloudQuality = null);

/// <summary>
/// Deterministic frame-time statistics collected across a fixed benchmark window.
/// </summary>
public readonly record struct BenchmarkSummary(
    int FrameCount,
    double TotalMs,
    double MinMs,
    double MeanMs,
    double P50Ms,
    double P95Ms,
    double P99Ms,
    double MaxMs,
    double EffectiveFps)
{
    public static readonly BenchmarkSummary Empty = new(0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0);
}

/// <summary>
/// Pure deterministic quality-preset catalog, input clamping/parsing, and LOD helpers
/// without any engine dependencies.
/// </summary>
public static class GraphicsQualityModel
{
    public const GraphicsQualityPreset DefaultPreset = GraphicsQualityPreset.High;
    public const GraphicsAntiAliasingSetting DefaultAntiAliasingSetting = GraphicsAntiAliasingSetting.Auto;

    /// <summary>
    /// Tone curve for calculated light (spec 0075, refined in spec 0154 / ADR-0067), chosen once for
    /// all scenes: sunlit highlights and cloud sun-breaks reach crisp white without clipping while
    /// shadows drop cleanly to photographic depth without crushing dark detail or night views.
    /// </summary>
    public const double PhotographicWhite = 6.8;
    public const double PhotographicContrast = 1.64;

    /// <summary>Every anti-aliasing setting in menu order (allocation-free enumeration).</summary>
    public static ReadOnlySpan<GraphicsAntiAliasingSetting> AntiAliasingSettings =>
    [
        GraphicsAntiAliasingSetting.Auto,
        GraphicsAntiAliasingSetting.Off,
        GraphicsAntiAliasingSetting.Fxaa,
        GraphicsAntiAliasingSetting.Smaa,
        GraphicsAntiAliasingSetting.Msaa2x,
        GraphicsAntiAliasingSetting.Msaa4x,
        GraphicsAntiAliasingSetting.Taa,
        GraphicsAntiAliasingSetting.Fsr2,
    ];
    public const double MinExposure = 0.50;
    public const double MaxExposure = 2.00;
    public const double DefaultExposure = 1.00;
    public const double MinDetailScale = 0.25;
    public const double MaxDetailScale = 2.00;
    public const double DefaultDetailScale = 1.00;

    private static readonly GraphicsQualityProfile LowProfile = new(
        Preset: GraphicsQualityPreset.Low,
        Tonemap: GraphicsTonemapMode.Agx,
        TonemapExposure: 1.00,
        TonemapWhite: PhotographicWhite,
        TonemapAgxContrast: PhotographicContrast,
        GlowEnabled: false,
        GlowIntensity: 0.00,
        GlowBloom: 0.00,
        GlowHdrThreshold: 1.75,
        SsaoEnabled: false,
        SsaoIntensity: 0.00,
        SsaoRadius: 0.00,
        SsaoQuality: 0,
        SsilEnabled: false,
        SsilIntensity: 0.00,
        DirectionalShadowResolution: 1024,
        DirectionalShadowFilterQuality: 1,
        DirectionalShadowSplitBias: 0.08,
        DirectionalShadowMaxDistance: 2500.0,
        AntiAliasing: GraphicsAntiAliasingMode.Off,
        MsaaSamples: 0,
        FxaaEnabled: false,
        TerrainLodScale: 0.65,
        VegetationDetailScale: 0.50,
        CloudDetailScale: 0.50,
        VolumetricFogEnabled: false,
        VolumetricFogDetail: 0,
        VolumetricFogLengthScale: 1.0,
        SdfgiEnabled: false,
        SdfgiCascades: 4,
        SdfgiMinCellSize: 2.5,
        SdfgiBounceFeedback: 0.0,
        SdfgiEnergy: 0.0,
        StructureDetailScale: 0.55);

    private static readonly GraphicsQualityProfile MediumProfile = new(
        Preset: GraphicsQualityPreset.Medium,
        Tonemap: GraphicsTonemapMode.Agx,
        TonemapExposure: 1.00,
        TonemapWhite: PhotographicWhite,
        TonemapAgxContrast: PhotographicContrast,
        GlowEnabled: true,
        GlowIntensity: 0.28,
        GlowBloom: 0.05,
        GlowHdrThreshold: 1.72,
        SsaoEnabled: false,
        SsaoIntensity: 0.00,
        SsaoRadius: 0.00,
        SsaoQuality: 1,
        SsilEnabled: false,
        SsilIntensity: 0.00,
        DirectionalShadowResolution: 2048,
        DirectionalShadowFilterQuality: 2,
        DirectionalShadowSplitBias: 0.065,
        DirectionalShadowMaxDistance: 4000.0,
        AntiAliasing: GraphicsAntiAliasingMode.Fxaa,
        MsaaSamples: 0,
        FxaaEnabled: true,
        TerrainLodScale: 0.85,
        VegetationDetailScale: 0.75,
        CloudDetailScale: 0.75,
        VolumetricFogEnabled: false,
        VolumetricFogDetail: 0,
        VolumetricFogLengthScale: 1.0,
        SdfgiEnabled: false,
        SdfgiCascades: 4,
        SdfgiMinCellSize: 2.5,
        SdfgiBounceFeedback: 0.0,
        SdfgiEnergy: 0.0,
        StructureDetailScale: 0.75);

    private static readonly GraphicsQualityProfile HighProfile = new(
        Preset: GraphicsQualityPreset.High,
        Tonemap: GraphicsTonemapMode.Agx,
        TonemapExposure: 1.00,
        TonemapWhite: PhotographicWhite,
        TonemapAgxContrast: PhotographicContrast,
        GlowEnabled: true,
        GlowIntensity: 0.36,
        GlowBloom: 0.08,
        GlowHdrThreshold: 1.65,
        SsaoEnabled: true,
        SsaoIntensity: 1.00,
        SsaoRadius: 1.00,
        SsaoQuality: 2,
        SsilEnabled: false,
        SsilIntensity: 0.00,
        DirectionalShadowResolution: 4096,
        DirectionalShadowFilterQuality: 3,
        DirectionalShadowSplitBias: 0.055,
        DirectionalShadowMaxDistance: 3500.0,
        AntiAliasing: GraphicsAntiAliasingMode.Msaa4x,
        MsaaSamples: 4,
        FxaaEnabled: false,
        TerrainLodScale: 1.00,
        VegetationDetailScale: 1.00,
        CloudDetailScale: 1.00,
        VolumetricFogEnabled: true,
        VolumetricFogDetail: 1,
        VolumetricFogLengthScale: 1.0,
        SdfgiEnabled: false,
        SdfgiCascades: 4,
        SdfgiMinCellSize: 2.5,
        SdfgiBounceFeedback: 0.40,
        SdfgiEnergy: 0.82,
        StructureDetailScale: 1.00);

    private static readonly GraphicsQualityProfile UltraProfile = new(
        Preset: GraphicsQualityPreset.Ultra,
        Tonemap: GraphicsTonemapMode.Agx,
        TonemapExposure: 1.02,
        TonemapWhite: PhotographicWhite,
        TonemapAgxContrast: PhotographicContrast,
        GlowEnabled: true,
        GlowIntensity: 0.42,
        GlowBloom: 0.10,
        GlowHdrThreshold: 1.60,
        SsaoEnabled: true,
        SsaoIntensity: 1.30,
        SsaoRadius: 1.20,
        SsaoQuality: 3,
        SsilEnabled: true,
        SsilIntensity: 0.45,
        DirectionalShadowResolution: 8192,
        DirectionalShadowFilterQuality: 4,
        DirectionalShadowSplitBias: 0.05,
        DirectionalShadowMaxDistance: 9000.0,
        AntiAliasing: GraphicsAntiAliasingMode.Msaa4x,
        MsaaSamples: 4,
        FxaaEnabled: false,
        TerrainLodScale: 1.25,
        VegetationDetailScale: 1.25,
        CloudDetailScale: 1.25,
        VolumetricFogEnabled: true,
        VolumetricFogDetail: 2,
        VolumetricFogLengthScale: 1.25,
        SdfgiEnabled: true,
        SdfgiCascades: 6,
        SdfgiMinCellSize: 2.0,
        SdfgiBounceFeedback: 0.48,
        SdfgiEnergy: 0.90,
        StructureDetailScale: 1.00,
        // Spec 0038 L3: half-resolution SSAO costs 0.85-0.91 ms less at 3608x2030 and its frames match
        // the full-resolution ones within the run-to-run noise (PSNR 64-71 dB, A/A 61-70 dB).
        SsaoHalfSize: true,
        DirectionalShadowBlendSplits: true);

    public static GraphicsQualityProfile ProfileFor(GraphicsQualityPreset preset) => preset switch
    {
        GraphicsQualityPreset.Low => LowProfile,
        GraphicsQualityPreset.Medium => MediumProfile,
        GraphicsQualityPreset.High => HighProfile,
        GraphicsQualityPreset.Ultra => UltraProfile,
        _ => HighProfile,
    };

    /// <summary>The preset volumetric clouds render with (the profile's own preset unless overridden).</summary>
    public static GraphicsQualityPreset CloudQualityPreset(in GraphicsQualityProfile profile) =>
        profile.VolumetricCloudQuality ?? profile.Preset;

    /// <summary>
    /// Spec 0038 (L3) proposal, default off (<c>--uhd-ultra-budget</c>): <c>Ultra</c> at <c>&gt;= 4.5M</c>
    /// pixels, the counterpart of the 4K <c>High</c> rule. Measurements and crop sheets are in the
    /// spec's "L3 results". SSAO and SSIL share a normal-roughness pre-pass, so dropping only one of
    /// them saves 1.2-1.5 ms while dropping both saves about 5-6 ms. Other presets are returned unchanged.
    /// </summary>
    public static GraphicsQualityProfile UhdUltraBudgetProfile(
        in GraphicsQualityProfile ultra,
        UhdUltraBudgetMode mode = UhdUltraBudgetMode.AoOff)
    {
        if (ultra.Preset != GraphicsQualityPreset.Ultra)
        {
            return ultra;
        }

        return mode switch
        {
            UhdUltraBudgetMode.KeepAo => ultra with
            {
                SsilEnabled = false,
                SsaoHalfSize = true,
                AntiAliasing = GraphicsAntiAliasingMode.Msaa2x,
                MsaaSamples = 2,
                VolumetricCloudQuality = GraphicsQualityPreset.High,
            },
            _ => ultra with
            {
                SsaoEnabled = false,
                SsilEnabled = false,
            },
        };
    }

    public static GraphicsQualityPreset ParsePreset(string? value) =>
        TryParsePreset(value, out GraphicsQualityPreset preset) ? preset : DefaultPreset;

    public static bool TryParsePreset(string? value, out GraphicsQualityPreset preset)
    {
        if (string.IsNullOrWhiteSpace(value))
        {
            preset = DefaultPreset;
            return false;
        }

        ReadOnlySpan<char> trimmed = value.AsSpan().Trim();
        if (trimmed.Equals("low", StringComparison.OrdinalIgnoreCase))
        {
            preset = GraphicsQualityPreset.Low;
            return true;
        }

        if (trimmed.Equals("medium", StringComparison.OrdinalIgnoreCase)
            || trimmed.Equals("med", StringComparison.OrdinalIgnoreCase))
        {
            preset = GraphicsQualityPreset.Medium;
            return true;
        }

        if (trimmed.Equals("high", StringComparison.OrdinalIgnoreCase))
        {
            preset = GraphicsQualityPreset.High;
            return true;
        }

        if (trimmed.Equals("ultra", StringComparison.OrdinalIgnoreCase))
        {
            preset = GraphicsQualityPreset.Ultra;
            return true;
        }

        preset = DefaultPreset;
        return false;
    }

    public static string ToConfigString(GraphicsQualityPreset preset) => preset switch
    {
        GraphicsQualityPreset.Low => "low",
        GraphicsQualityPreset.Medium => "medium",
        GraphicsQualityPreset.High => "high",
        GraphicsQualityPreset.Ultra => "ultra",
        _ => "high",
    };

    public static string DisplayName(GraphicsQualityPreset preset) => preset switch
    {
        GraphicsQualityPreset.Low => "Low",
        GraphicsQualityPreset.Medium => "Medium",
        GraphicsQualityPreset.High => "High",
        GraphicsQualityPreset.Ultra => "Ultra",
        _ => "High",
    };

    /// <summary>
    /// Resolves the viewport anti-aliasing state. <paramref name="uhdHighBudget"/> is the
    /// 4K <c>High</c> budget rule (FXAA instead of MSAA); it applies only to
    /// <see cref="GraphicsAntiAliasingSetting.Auto"/>, never to an explicit user choice.
    /// </summary>
    public static ResolvedAntiAliasing ResolveAntiAliasing(
        in GraphicsQualityProfile profile,
        GraphicsAntiAliasingSetting setting,
        bool uhdHighBudget) => setting switch
        {
            GraphicsAntiAliasingSetting.Off => new(0, GraphicsScreenSpaceAa.Off, false, false),
            GraphicsAntiAliasingSetting.Fxaa => new(0, GraphicsScreenSpaceAa.Fxaa, false, false),
            GraphicsAntiAliasingSetting.Smaa => new(0, GraphicsScreenSpaceAa.Smaa, false, false),
            GraphicsAntiAliasingSetting.Msaa2x => new(2, GraphicsScreenSpaceAa.Off, false, false),
            GraphicsAntiAliasingSetting.Msaa4x => new(4, GraphicsScreenSpaceAa.Off, false, false),
            GraphicsAntiAliasingSetting.Taa => new(0, GraphicsScreenSpaceAa.Off, true, false),
            GraphicsAntiAliasingSetting.Fsr2 => new(0, GraphicsScreenSpaceAa.Off, false, true),
            _ => uhdHighBudget
                ? new(0, GraphicsScreenSpaceAa.Fxaa, false, false)
                : new(
                    profile.MsaaSamples,
                    profile.FxaaEnabled ? GraphicsScreenSpaceAa.Fxaa : GraphicsScreenSpaceAa.Off,
                    false,
                    false),
        };

    public static GraphicsAntiAliasingSetting ParseAntiAliasingSetting(string? value)
    {
        if (string.IsNullOrWhiteSpace(value))
        {
            return DefaultAntiAliasingSetting;
        }

        ReadOnlySpan<char> trimmed = value.AsSpan().Trim();
        foreach (GraphicsAntiAliasingSetting setting in AntiAliasingSettings)
        {
            if (trimmed.Equals(ToConfigString(setting), StringComparison.OrdinalIgnoreCase))
            {
                return setting;
            }
        }

        return DefaultAntiAliasingSetting;
    }

    public static string ToConfigString(GraphicsAntiAliasingSetting setting) => setting switch
    {
        GraphicsAntiAliasingSetting.Off => "off",
        GraphicsAntiAliasingSetting.Fxaa => "fxaa",
        GraphicsAntiAliasingSetting.Smaa => "smaa",
        GraphicsAntiAliasingSetting.Msaa2x => "msaa2",
        GraphicsAntiAliasingSetting.Msaa4x => "msaa4",
        GraphicsAntiAliasingSetting.Taa => "taa",
        GraphicsAntiAliasingSetting.Fsr2 => "fsr2",
        _ => "auto",
    };

    public static string DisplayName(GraphicsAntiAliasingSetting setting) => setting switch
    {
        GraphicsAntiAliasingSetting.Off => "Off",
        GraphicsAntiAliasingSetting.Fxaa => "FXAA",
        GraphicsAntiAliasingSetting.Smaa => "SMAA",
        GraphicsAntiAliasingSetting.Msaa2x => "MSAA 2×",
        GraphicsAntiAliasingSetting.Msaa4x => "MSAA 4×",
        GraphicsAntiAliasingSetting.Taa => "TAA (experimental)",
        GraphicsAntiAliasingSetting.Fsr2 => "FSR 2 (experimental)",
        _ => "Automatic",
    };

    public static double ClampExposure(double exposure) =>
        ClampFinite(exposure, MinExposure, MaxExposure, DefaultExposure);

    public static double ClampDetailScale(double scale) =>
        ClampFinite(scale, MinDetailScale, MaxDetailScale, DefaultDetailScale);

    /// <summary>End of the first shadow cascade until the camera fits it to the aircraft.</summary>
    public const double DefaultFirstShadowCascadeM = 36.0;

    /// <summary>Ends of the second and third shadow cascade: the near streets, then the near landscape.</summary>
    public static (double SecondM, double ThirdM) ShadowCascades(double maxDistanceM) =>
        (DeterministicMath.Min(400.0, 0.12 * maxDistanceM), DeterministicMath.Min(2_000.0, 0.40 * maxDistanceM));

    /// <summary>
    /// End of the first shadow cascade, just behind the aircraft in view, so that it shades itself with a
    /// few centimetres per texel. Steps of 4 m keep the cascade still while the camera moves.
    /// </summary>
    public static double FirstShadowCascade(bool inCockpit, double cameraDistanceM, double wingSpanM)
    {
        double wanted = inCockpit ? 0.75 * wingSpanM + 2.0 : cameraDistanceM + 0.70 * wingSpanM;
        return DeterministicMath.Clamp(DeterministicMath.Floor(wanted / 4.0 + 1.0) * 4.0, 12.0, 120.0);
    }

    public static double ComputeMeshLodThreshold(double terrainLodScale)
    {
        double clamped = ClampDetailScale(terrainLodScale);
        return 1.0 / clamped;
    }

    public static double ClampFinite(double value, double min, double max, double fallback)
    {
        if (!double.IsFinite(value))
        {
            return fallback;
        }

        return DeterministicMath.Clamp(value, min, max);
    }
}

/// <summary>
/// Pre-allocated, zero-allocation deterministic frame-time collector and percentile
/// evaluator for benchmark runs.
/// </summary>
public sealed class BenchmarkWindow
{
    public const int DefaultCapacity = 4096;

    private readonly double[] _samples;
    private readonly double[] _sorted;
    private int _count;
    private double _totalMs;

    public BenchmarkWindow(int capacity = DefaultCapacity)
    {
        int validCapacity = capacity < 1 ? 1 : capacity;
        _samples = new double[validCapacity];
        _sorted = new double[validCapacity];
    }

    public int Capacity => _samples.Length;
    public int Count => _count;
    public bool IsFull => _count >= _samples.Length;

    public void Reset()
    {
        _count = 0;
        _totalMs = 0.0;
    }

    public bool RecordFrame(double frameTimeMs)
    {
        if (!double.IsFinite(frameTimeMs) || frameTimeMs < 0.0)
        {
            return false;
        }

        if (_count >= _samples.Length)
        {
            return false;
        }

        _samples[_count++] = frameTimeMs;
        _totalMs += frameTimeMs;
        return true;
    }

    public BenchmarkSummary ComputeSummary()
    {
        if (_count == 0)
        {
            return BenchmarkSummary.Empty;
        }

        for (int i = 0; i < _count; i++)
        {
            _sorted[i] = _samples[i];
        }

        Span<double> slice = _sorted.AsSpan(0, _count);
        HeapSort(slice);
        return BuildSummary(slice, _totalMs);
    }

    /// <summary>
    /// Computes deterministic summary statistics over <paramref name="samples"/> using a
    /// caller-provided <paramref name="scratch"/> buffer without allocating.
    /// Non-finite or negative entries are skipped.
    /// </summary>
    public static BenchmarkSummary Summarize(ReadOnlySpan<double> samples, Span<double> scratch)
    {
        int count = 0;
        double totalMs = 0.0;
        int limit = samples.Length < scratch.Length ? samples.Length : scratch.Length;
        for (int i = 0; i < samples.Length && count < limit; i++)
        {
            double value = samples[i];
            if (double.IsFinite(value) && value >= 0.0)
            {
                scratch[count++] = value;
                totalMs += value;
            }
        }

        if (count == 0)
        {
            return BenchmarkSummary.Empty;
        }

        Span<double> valid = scratch.Slice(0, count);
        HeapSort(valid);
        return BuildSummary(valid, totalMs);
    }

    private static BenchmarkSummary BuildSummary(ReadOnlySpan<double> sorted, double totalMs)
    {
        int count = sorted.Length;
        double minMs = sorted[0];
        double maxMs = sorted[count - 1];
        double meanMs = totalMs / count;
        double p50Ms = PercentileSorted(sorted, 0.50);
        double p95Ms = PercentileSorted(sorted, 0.95);
        double p99Ms = PercentileSorted(sorted, 0.99);
        double effectiveFps = totalMs > 0.0 ? (count * 1000.0) / totalMs : 0.0;

        return new BenchmarkSummary(
            FrameCount: count,
            TotalMs: totalMs,
            MinMs: minMs,
            MeanMs: meanMs,
            P50Ms: p50Ms,
            P95Ms: p95Ms,
            P99Ms: p99Ms,
            MaxMs: maxMs,
            EffectiveFps: effectiveFps);
    }

    private static double PercentileSorted(ReadOnlySpan<double> sorted, double quantile)
    {
        int n = sorted.Length;
        if (n == 1)
        {
            return sorted[0];
        }

        double q = DeterministicMath.Clamp(quantile, 0.0, 1.0);
        double rank = q * (n - 1);
        int lo = (int)DeterministicMath.Floor(rank);
        int hi = lo + 1;
        if (hi >= n)
        {
            return sorted[n - 1];
        }

        double frac = rank - lo;
        return DeterministicMath.Lerp(sorted[lo], sorted[hi], frac);
    }

    private static void HeapSort(Span<double> values)
    {
        int n = values.Length;
        for (int i = n / 2 - 1; i >= 0; i--)
        {
            SiftDown(values, i, n);
        }

        for (int end = n - 1; end > 0; end--)
        {
            double temp = values[0];
            values[0] = values[end];
            values[end] = temp;
            SiftDown(values, 0, end);
        }
    }

    private static void SiftDown(Span<double> values, int root, int count)
    {
        int current = root;
        while (true)
        {
            int left = current * 2 + 1;
            if (left >= count)
            {
                break;
            }

            int largest = current;
            if (values[left] > values[largest])
            {
                largest = left;
            }

            int right = left + 1;
            if (right < count && values[right] > values[largest])
            {
                largest = right;
            }

            if (largest == current)
            {
                break;
            }

            double temp = values[current];
            values[current] = values[largest];
            values[largest] = temp;
            current = largest;
        }
    }
}
