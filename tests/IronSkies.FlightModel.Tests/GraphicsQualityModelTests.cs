using System;
using IronSkies.FlightModel.Control;

namespace IronSkies.FlightModel.Tests;

public sealed class GraphicsQualityModelTests
{
    [Theory]
    [InlineData(GraphicsQualityPreset.Low)]
    [InlineData(GraphicsQualityPreset.Medium)]
    [InlineData(GraphicsQualityPreset.High)]
    [InlineData(GraphicsQualityPreset.Ultra)]
    public void ProfilesAreDeterministicAndBounded(GraphicsQualityPreset preset)
    {
        GraphicsQualityProfile p1 = GraphicsQualityModel.ProfileFor(preset);
        GraphicsQualityProfile p2 = GraphicsQualityModel.ProfileFor(preset);
        Assert.Equal(p1, p2);
        Assert.Equal(preset, p1.Preset);

        Assert.InRange(p1.TonemapExposure, GraphicsQualityModel.MinExposure, GraphicsQualityModel.MaxExposure);
        Assert.True(p1.TonemapWhite >= 1.0);
        Assert.True(p1.TonemapAgxContrast >= 1.0);
        Assert.InRange(p1.GlowIntensity, 0.0, 1.0);
        Assert.InRange(p1.GlowBloom, 0.0, 0.5);
        Assert.InRange(p1.GlowHdrThreshold, 0.5, 2.0);
        Assert.InRange(p1.SsaoIntensity, 0.0, 2.0);
        Assert.InRange(p1.SsaoRadius, 0.0, 4.0);
        Assert.InRange(p1.SsaoQuality, 0, 4);
        Assert.InRange(p1.SsilIntensity, 0.0, 1.0);
        Assert.True(p1.DirectionalShadowResolution is 1024 or 2048 or 4096 or 8192);
        Assert.InRange(p1.DirectionalShadowFilterQuality, 0, 5);
        Assert.InRange(p1.DirectionalShadowSplitBias, 0.005, 0.10);
        Assert.InRange(p1.DirectionalShadowMaxDistance, 2000.0, 15000.0);
        Assert.True(p1.MsaaSamples is 0 or 2 or 4 or 8);
        Assert.InRange(p1.TerrainLodScale, GraphicsQualityModel.MinDetailScale, GraphicsQualityModel.MaxDetailScale);
        Assert.InRange(p1.VegetationDetailScale, GraphicsQualityModel.MinDetailScale, GraphicsQualityModel.MaxDetailScale);
        Assert.InRange(p1.CloudDetailScale, GraphicsQualityModel.MinDetailScale, GraphicsQualityModel.MaxDetailScale);
        Assert.InRange(p1.StructureDetailScale, GraphicsQualityModel.MinDetailScale, GraphicsQualityModel.MaxDetailScale);
    }

    [Fact]
    public void PresetProgressionScalesQualityMonotonically()
    {
        GraphicsQualityProfile low = GraphicsQualityModel.ProfileFor(GraphicsQualityPreset.Low);
        GraphicsQualityProfile med = GraphicsQualityModel.ProfileFor(GraphicsQualityPreset.Medium);
        GraphicsQualityProfile high = GraphicsQualityModel.ProfileFor(GraphicsQualityPreset.High);
        GraphicsQualityProfile ultra = GraphicsQualityModel.ProfileFor(GraphicsQualityPreset.Ultra);

        Assert.Equal(GraphicsQualityPreset.High, GraphicsQualityModel.DefaultPreset);

        // SSAO enabled only on High/Ultra; SSIL only on Ultra.
        Assert.False(low.SsaoEnabled);
        Assert.False(med.SsaoEnabled);
        Assert.True(high.SsaoEnabled);
        Assert.True(ultra.SsaoEnabled);
        Assert.False(high.SsilEnabled);
        Assert.True(ultra.SsilEnabled);

        // Volumetric Fog disabled on Low/Medium, enabled on High/Ultra; SDFGI enabled only on Ultra.
        Assert.False(low.VolumetricFogEnabled);
        Assert.False(med.VolumetricFogEnabled);
        Assert.True(high.VolumetricFogEnabled);
        Assert.True(ultra.VolumetricFogEnabled);
        Assert.False(low.SdfgiEnabled);
        Assert.False(med.SdfgiEnabled);
        Assert.False(high.SdfgiEnabled);
        Assert.True(ultra.SdfgiEnabled);

        // Glow disabled on Low, enabled on Medium+.
        Assert.False(low.GlowEnabled);
        Assert.True(med.GlowEnabled);
        Assert.True(high.GlowEnabled);
        Assert.True(ultra.GlowEnabled);
        Assert.True(med.GlowIntensity < high.GlowIntensity);
        Assert.True(high.GlowIntensity <= ultra.GlowIntensity);

        // Shadow resolution & distance increase monotonically.
        Assert.True(low.DirectionalShadowResolution < med.DirectionalShadowResolution);
        Assert.True(med.DirectionalShadowResolution < high.DirectionalShadowResolution);
        Assert.True(high.DirectionalShadowResolution < ultra.DirectionalShadowResolution);
        Assert.True(low.DirectionalShadowMaxDistance < high.DirectionalShadowMaxDistance);
        Assert.True(low.DirectionalShadowMaxDistance < med.DirectionalShadowMaxDistance);
        Assert.Equal(3500.0, high.DirectionalShadowMaxDistance, 6);
        Assert.True(high.DirectionalShadowMaxDistance < ultra.DirectionalShadowMaxDistance);
        Assert.True(low.DirectionalShadowSplitBias > med.DirectionalShadowSplitBias);
        Assert.True(med.DirectionalShadowSplitBias > high.DirectionalShadowSplitBias);
        Assert.True(high.DirectionalShadowSplitBias > ultra.DirectionalShadowSplitBias);

        // Detail scales increase monotonically.
        Assert.True(low.TerrainLodScale < med.TerrainLodScale);
        Assert.True(med.TerrainLodScale < high.TerrainLodScale);
        Assert.True(high.TerrainLodScale < ultra.TerrainLodScale);
        Assert.True(low.VegetationDetailScale < med.VegetationDetailScale);
        Assert.True(med.VegetationDetailScale < high.VegetationDetailScale);
        Assert.True(high.VegetationDetailScale < ultra.VegetationDetailScale);
        Assert.True(low.CloudDetailScale < med.CloudDetailScale);
        Assert.True(med.CloudDetailScale < high.CloudDetailScale);
        Assert.True(high.CloudDetailScale < ultra.CloudDetailScale);
        Assert.Equal(0.55, low.StructureDetailScale, 12);
        Assert.Equal(0.75, med.StructureDetailScale, 12);
        Assert.Equal(1.00, high.StructureDetailScale, 12);
        Assert.Equal(1.00, ultra.StructureDetailScale, 12);

        // Anti-aliasing progression: Off -> FXAA -> MSAA 4x -> MSAA 4x (spec 0037 raised
        // High from MSAA 2x after the measured comparison).
        Assert.Equal(GraphicsAntiAliasingMode.Off, low.AntiAliasing);
        Assert.Equal(GraphicsAntiAliasingMode.Fxaa, med.AntiAliasing);
        Assert.Equal(GraphicsAntiAliasingMode.Msaa4x, high.AntiAliasing);
        Assert.Equal(4, high.MsaaSamples);
        Assert.Equal(GraphicsAntiAliasingMode.Msaa4x, ultra.AntiAliasing);

        // ADR-0025 / Spec 0043: Medium, High, and Ultra standardize on AgX tonemapping.
        Assert.Equal(GraphicsTonemapMode.Agx, med.Tonemap);
        Assert.Equal(GraphicsTonemapMode.Agx, high.Tonemap);
        Assert.Equal(GraphicsTonemapMode.Agx, ultra.Tonemap);

        // Spec 0154: photographic AgX dynamic range and high-threshold optical bloom (no cloud washout).
        Assert.InRange(GraphicsQualityModel.PhotographicWhite, 6.5, 8.0);
        Assert.InRange(GraphicsQualityModel.PhotographicContrast, 1.60, 1.70);
        Assert.InRange(med.GlowHdrThreshold, 1.50, 1.90);
        Assert.InRange(high.GlowHdrThreshold, 1.50, 1.90);
        Assert.InRange(ultra.GlowHdrThreshold, 1.50, 1.90);
    }

    [Fact]
    public void AutoAntiAliasingFollowsThePresetAndTheUhdHighBudget()
    {
        GraphicsQualityProfile low = GraphicsQualityModel.ProfileFor(GraphicsQualityPreset.Low);
        GraphicsQualityProfile med = GraphicsQualityModel.ProfileFor(GraphicsQualityPreset.Medium);
        GraphicsQualityProfile high = GraphicsQualityModel.ProfileFor(GraphicsQualityPreset.High);

        Assert.Equal(
            new ResolvedAntiAliasing(0, GraphicsScreenSpaceAa.Off, false, false),
            GraphicsQualityModel.ResolveAntiAliasing(in low, GraphicsAntiAliasingSetting.Auto, false));
        Assert.Equal(
            new ResolvedAntiAliasing(0, GraphicsScreenSpaceAa.Fxaa, false, false),
            GraphicsQualityModel.ResolveAntiAliasing(in med, GraphicsAntiAliasingSetting.Auto, false));
        Assert.Equal(
            new ResolvedAntiAliasing(4, GraphicsScreenSpaceAa.Off, false, false),
            GraphicsQualityModel.ResolveAntiAliasing(in high, GraphicsAntiAliasingSetting.Auto, false));

        // 4K High keeps FXAA on Auto: MSAA does not fit that budget.
        Assert.Equal(
            new ResolvedAntiAliasing(0, GraphicsScreenSpaceAa.Fxaa, false, false),
            GraphicsQualityModel.ResolveAntiAliasing(in high, GraphicsAntiAliasingSetting.Auto, true));
    }

    [Fact]
    public void ProfileFlagsThatReplacedPresetComparisonsKeepTheirValues()
    {
        // Spec 0038 L3: SSAO resolution, split blending and the cloud preset moved from
        // "Preset < Ultra" style comparisons in the applier into the profile. Ultra now runs SSAO at
        // half resolution too (measured invisible: PSNR >= 64 dB against full resolution in three views).
        foreach (GraphicsQualityPreset preset in Enum.GetValues<GraphicsQualityPreset>())
        {
            GraphicsQualityProfile p = GraphicsQualityModel.ProfileFor(preset);
            Assert.True(p.SsaoHalfSize);
            Assert.Equal(preset >= GraphicsQualityPreset.Ultra, p.DirectionalShadowBlendSplits);
            Assert.Equal(preset, GraphicsQualityModel.CloudQualityPreset(in p));
        }
    }

    [Fact]
    public void UhdUltraBudgetOnlyTouchesUltra()
    {
        foreach (UhdUltraBudgetMode mode in Enum.GetValues<UhdUltraBudgetMode>())
        {
            foreach (GraphicsQualityPreset preset in new[]
                {
                    GraphicsQualityPreset.Low, GraphicsQualityPreset.Medium, GraphicsQualityPreset.High,
                })
            {
                GraphicsQualityProfile p = GraphicsQualityModel.ProfileFor(preset);
                Assert.Equal(p, GraphicsQualityModel.UhdUltraBudgetProfile(in p, mode));
            }
        }
    }

    [Fact]
    public void UhdUltraBudgetAoOffDropsOnlySsaoAndSsil()
    {
        GraphicsQualityProfile ultra = GraphicsQualityModel.ProfileFor(GraphicsQualityPreset.Ultra);
        GraphicsQualityProfile budget = GraphicsQualityModel.UhdUltraBudgetProfile(in ultra);

        Assert.Equal(UhdUltraBudgetMode.AoOff, default(UhdUltraBudgetMode));
        Assert.Equal(ultra with { SsaoEnabled = false, SsilEnabled = false }, budget);
        // MSAA 4x, shadows, fog and clouds stay Ultra; an explicit AA choice never reads the profile.
        Assert.Equal(
            new ResolvedAntiAliasing(4, GraphicsScreenSpaceAa.Off, false, false),
            GraphicsQualityModel.ResolveAntiAliasing(in budget, GraphicsAntiAliasingSetting.Auto, false));
        Assert.Equal(GraphicsQualityPreset.Ultra, GraphicsQualityModel.CloudQualityPreset(in budget));
    }

    [Fact]
    public void UhdUltraBudgetKeepAoTradesMsaaSsilAndCloudsForAmbientOcclusion()
    {
        GraphicsQualityProfile ultra = GraphicsQualityModel.ProfileFor(GraphicsQualityPreset.Ultra);
        GraphicsQualityProfile budget = GraphicsQualityModel.UhdUltraBudgetProfile(
            in ultra, UhdUltraBudgetMode.KeepAo);

        Assert.True(budget.SsaoEnabled);
        Assert.True(budget.SsaoHalfSize);
        Assert.False(budget.SsilEnabled);
        Assert.Equal(GraphicsQualityPreset.High, GraphicsQualityModel.CloudQualityPreset(in budget));
        Assert.Equal(GraphicsQualityPreset.Ultra, budget.Preset);
        Assert.Equal(ultra.DirectionalShadowMaxDistance, budget.DirectionalShadowMaxDistance, 6);

        // MSAA 2x applies to Automatic anti-aliasing only; explicit choices win at any resolution.
        Assert.Equal(
            new ResolvedAntiAliasing(2, GraphicsScreenSpaceAa.Off, false, false),
            GraphicsQualityModel.ResolveAntiAliasing(in budget, GraphicsAntiAliasingSetting.Auto, false));
        Assert.Equal(
            new ResolvedAntiAliasing(4, GraphicsScreenSpaceAa.Off, false, false),
            GraphicsQualityModel.ResolveAntiAliasing(in budget, GraphicsAntiAliasingSetting.Msaa4x, false));
        Assert.Equal(
            new ResolvedAntiAliasing(0, GraphicsScreenSpaceAa.Fxaa, false, false),
            GraphicsQualityModel.ResolveAntiAliasing(in budget, GraphicsAntiAliasingSetting.Fxaa, false));
    }

    [Fact]
    public void ExplicitAntiAliasingOverridesThePresetAtAnyResolution()
    {
        GraphicsQualityProfile high = GraphicsQualityModel.ProfileFor(GraphicsQualityPreset.High);
        var expected = new (GraphicsAntiAliasingSetting Setting, ResolvedAntiAliasing State)[]
        {
            (GraphicsAntiAliasingSetting.Off, new(0, GraphicsScreenSpaceAa.Off, false, false)),
            (GraphicsAntiAliasingSetting.Fxaa, new(0, GraphicsScreenSpaceAa.Fxaa, false, false)),
            (GraphicsAntiAliasingSetting.Smaa, new(0, GraphicsScreenSpaceAa.Smaa, false, false)),
            (GraphicsAntiAliasingSetting.Msaa2x, new(2, GraphicsScreenSpaceAa.Off, false, false)),
            (GraphicsAntiAliasingSetting.Msaa4x, new(4, GraphicsScreenSpaceAa.Off, false, false)),
            (GraphicsAntiAliasingSetting.Taa, new(0, GraphicsScreenSpaceAa.Off, true, false)),
            (GraphicsAntiAliasingSetting.Fsr2, new(0, GraphicsScreenSpaceAa.Off, false, true)),
        };

        foreach ((GraphicsAntiAliasingSetting setting, ResolvedAntiAliasing state) in expected)
        {
            foreach (bool uhdHigh in new[] { false, true })
            {
                Assert.Equal(
                    state, GraphicsQualityModel.ResolveAntiAliasing(in high, setting, uhdHigh));
            }
        }
    }

    [Fact]
    public void AntiAliasingSettingRoundTripsAndFallsBackToAuto()
    {
        Assert.Equal(GraphicsAntiAliasingSetting.Auto, GraphicsQualityModel.DefaultAntiAliasingSetting);
        Assert.Equal(
            Enum.GetValues<GraphicsAntiAliasingSetting>().Length,
            GraphicsQualityModel.AntiAliasingSettings.Length);

        int index = 0;
        foreach (GraphicsAntiAliasingSetting setting in GraphicsQualityModel.AntiAliasingSettings)
        {
            // The menus select by enum value, so menu order must equal the enum order.
            Assert.Equal(index++, (int)setting);
            string raw = GraphicsQualityModel.ToConfigString(setting);
            Assert.Equal(setting, GraphicsQualityModel.ParseAntiAliasingSetting(raw));
            Assert.Equal(
                setting, GraphicsQualityModel.ParseAntiAliasingSetting($"  {raw.ToUpperInvariant()} "));
            Assert.False(string.IsNullOrWhiteSpace(GraphicsQualityModel.DisplayName(setting)));
        }

        Assert.Equal(GraphicsAntiAliasingSetting.Auto, GraphicsQualityModel.ParseAntiAliasingSetting(null));
        Assert.Equal(GraphicsAntiAliasingSetting.Auto, GraphicsQualityModel.ParseAntiAliasingSetting(""));
        Assert.Equal(GraphicsAntiAliasingSetting.Auto, GraphicsQualityModel.ParseAntiAliasingSetting("msaa16"));
    }

    [Fact]
    public void ParseAndConfigRoundTripIsCaseInsensitiveAndSafe()
    {
        foreach (GraphicsQualityPreset preset in Enum.GetValues<GraphicsQualityPreset>())
        {
            string raw = GraphicsQualityModel.ToConfigString(preset);
            Assert.True(GraphicsQualityModel.TryParsePreset(raw, out GraphicsQualityPreset parsed));
            Assert.Equal(preset, parsed);
            Assert.Equal(preset, GraphicsQualityModel.ParsePreset($"  {raw.ToUpperInvariant()}  "));
            Assert.False(string.IsNullOrWhiteSpace(GraphicsQualityModel.DisplayName(preset)));
        }

        Assert.True(GraphicsQualityModel.TryParsePreset("med", out GraphicsQualityPreset med));
        Assert.Equal(GraphicsQualityPreset.Medium, med);

        Assert.False(GraphicsQualityModel.TryParsePreset(null, out GraphicsQualityPreset fallbackNull));
        Assert.Equal(GraphicsQualityModel.DefaultPreset, fallbackNull);
        Assert.False(GraphicsQualityModel.TryParsePreset("potato", out GraphicsQualityPreset fallbackUnknown));
        Assert.Equal(GraphicsQualityModel.DefaultPreset, fallbackUnknown);
        Assert.Equal(GraphicsQualityModel.DefaultPreset, GraphicsQualityModel.ParsePreset("invalid"));
    }

    [Fact]
    public void ClampingHandlesNonFiniteAndOutOfRangeValues()
    {
        Assert.Equal(GraphicsQualityModel.DefaultExposure, GraphicsQualityModel.ClampExposure(double.NaN));
        Assert.Equal(GraphicsQualityModel.DefaultExposure, GraphicsQualityModel.ClampExposure(double.PositiveInfinity));
        Assert.Equal(GraphicsQualityModel.MinExposure, GraphicsQualityModel.ClampExposure(-1.0));
        Assert.Equal(GraphicsQualityModel.MaxExposure, GraphicsQualityModel.ClampExposure(10.0));

        Assert.Equal(GraphicsQualityModel.DefaultDetailScale, GraphicsQualityModel.ClampDetailScale(double.NaN));
        Assert.Equal(GraphicsQualityModel.MinDetailScale, GraphicsQualityModel.ClampDetailScale(0.01));
        Assert.Equal(GraphicsQualityModel.MaxDetailScale, GraphicsQualityModel.ClampDetailScale(9.0));

        Assert.Equal(1.0, GraphicsQualityModel.ComputeMeshLodThreshold(1.0), 12);
        Assert.True(GraphicsQualityModel.ComputeMeshLodThreshold(0.5) > 1.0);
        Assert.True(GraphicsQualityModel.ComputeMeshLodThreshold(1.25) < 1.0);
    }

    [Fact]
    public void BenchmarkWindowComputesExactPercentilesAndEffectiveFps()
    {
        var window = new BenchmarkWindow(capacity: 128);
        Assert.Equal(BenchmarkSummary.Empty, window.ComputeSummary());

        // Record 101 samples (10.0 .. 110.0 ms) in reversed / shuffled order.
        for (int i = 100; i >= 0; i--)
        {
            Assert.True(window.RecordFrame(10.0 + i));
        }

        // Non-finite and negative inputs are ignored cleanly.
        Assert.False(window.RecordFrame(double.NaN));
        Assert.False(window.RecordFrame(double.PositiveInfinity));
        Assert.False(window.RecordFrame(-0.5));

        BenchmarkSummary summary = window.ComputeSummary();
        Assert.Equal(101, summary.FrameCount);
        Assert.Equal(10.0, summary.MinMs, 10);
        Assert.Equal(60.0, summary.MeanMs, 10);
        Assert.Equal(60.0, summary.P50Ms, 10);
        Assert.Equal(105.0, summary.P95Ms, 10);
        Assert.Equal(109.0, summary.P99Ms, 10);
        Assert.Equal(110.0, summary.MaxMs, 10);
        Assert.Equal(1000.0 / 60.0, summary.EffectiveFps, 10);

        // Repeat ComputeSummary and verify identical output.
        Assert.Equal(summary, window.ComputeSummary());

        // Single-sample edge case.
        window.Reset();
        Assert.True(window.RecordFrame(16.0));
        BenchmarkSummary single = window.ComputeSummary();
        Assert.Equal(1, single.FrameCount);
        Assert.Equal(16.0, single.MinMs, 12);
        Assert.Equal(16.0, single.P50Ms, 12);
        Assert.Equal(16.0, single.P95Ms, 12);
        Assert.Equal(16.0, single.P99Ms, 12);
        Assert.Equal(16.0, single.MaxMs, 12);
        Assert.Equal(62.5, single.EffectiveFps, 12);
    }

    [Fact]
    public void BenchmarkSummarizeSpanMatchesWindowDeterministically()
    {
        double[] samples = { 24.0, 8.0, double.NaN, 16.0, -3.0, 12.0, 20.0, 32.0 };
        double[] scratch1 = new double[samples.Length];
        double[] scratch2 = new double[samples.Length];

        BenchmarkSummary s1 = BenchmarkWindow.Summarize(samples, scratch1);
        BenchmarkSummary s2 = BenchmarkWindow.Summarize(samples, scratch2);
        Assert.Equal(s1, s2);
        Assert.Equal(6, s1.FrameCount);
        Assert.Equal(8.0, s1.MinMs, 12);
        Assert.Equal(32.0, s1.MaxMs, 12);
        Assert.Equal(112.0 / 6.0, s1.MeanMs, 10);
        // Sorted valid: [8, 12, 16, 20, 24, 32], n=6 => P50 rank = 0.5*5 = 2.5 => (16+20)/2 = 18
        Assert.Equal(18.0, s1.P50Ms, 10);
    }

    [Fact]
    public void HotPathsAllocateZeroBytes()
    {
        var window = new BenchmarkWindow(capacity: 256);
        double[] scratch = new double[16];
        double[] spanInput = { 16.0, 17.5, 15.2, 18.1, 16.7, 19.0, 15.8, 16.4 };

        long modelAlloc = AllocationProbe.MinAllocatedBytes(() =>
        {
            GraphicsQualityPreset preset = GraphicsQualityModel.ParsePreset("high");
            GraphicsQualityProfile profile = GraphicsQualityModel.ProfileFor(preset);
            _ = GraphicsQualityModel.ComputeMeshLodThreshold(profile.TerrainLodScale);
            _ = GraphicsQualityModel.ToConfigString(preset);
            _ = GraphicsQualityModel.DisplayName(preset);
        });
        Assert.Equal(0L, modelAlloc);

        long windowAlloc = AllocationProbe.MinAllocatedBytes(() =>
        {
            window.Reset();
            for (int i = 0; i < 64; i++)
            {
                window.RecordFrame(12.0 + (i & 7));
            }
            _ = window.ComputeSummary();
        });
        Assert.Equal(0L, windowAlloc);

        long spanAlloc = AllocationProbe.MinAllocatedBytes(() =>
        {
            _ = BenchmarkWindow.Summarize(spanInput, scratch);
        });
        Assert.Equal(0L, spanAlloc);
    }

    [Theory]
    [InlineData(true, 1.0, 11.2)]    // Spitfire cockpit
    [InlineData(false, 9.0, 11.2)]   // chase view
    [InlineData(true, 3.0, 31.6)]    // B-17 cockpit
    [InlineData(false, 45.0, 31.6)]  // bomber from behind
    [InlineData(false, 700.0, 11.2)] // map view
    public void FirstShadowCascade_HoldsTheAircraftAndStaysInFrontOfTheSecond(bool cockpit, double distanceM, double spanM)
    {
        double first = GraphicsQualityModel.FirstShadowCascade(cockpit, distanceM, spanM);
        if (distanceM < 100.0)
        {
            Assert.True(first >= (cockpit ? 0.5 * spanM : distanceM + 0.5 * spanM));
        }

        foreach (GraphicsQualityPreset preset in Enum.GetValues<GraphicsQualityPreset>())
        {
            double far = GraphicsQualityModel.ProfileFor(preset).DirectionalShadowMaxDistance;
            (double second, double third) = GraphicsQualityModel.ShadowCascades(far);
            Assert.True(first < second && second < third && third < far, $"{preset}: {first} {second} {third} {far}");
        }
    }
}
