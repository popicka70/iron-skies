using System;
using System.IO;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.Game.World;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Spec 0024 Phase 3 tests: regional weather-to-visual parameter derivation, calm
/// invariance, sky/fog/overcast/snow-whiteout monotonicity, deterministic non-strobing
/// lightning, procedural weather audio, and zero-allocation stepping.
/// </summary>
public sealed class WeatherVisualParamsTests
{
    private static WeatherLibrary LoadPresets() =>
        WeatherLibrary.Load(File.ReadAllText(Path.Combine(
            AppContext.BaseDirectory, "weather", "presets.json")));

    private static WeatherPreset BuildRegionalFrontAndSnowPreset()
    {
        var rainStorm = new WeatherRegion(
            name: "channel-rain-storm",
            latDeg: 50.0,
            lonDeg: -1.0,
            innerRadiusKm: 150.0,
            outerRadiusKm: 450.0,
            surfaceWindSpeedMs: 16.0,
            surfaceWindDirectionDeg: 260.0,
            surfaceTurbulence: 0.65,
            visibilityKm: 3.5,
            fogTopMslM: 1_500.0,
            surfaceTemperatureOffsetC: -1.0,
            freezingLevelMslM: 2_200.0,
            cloudLayers:
            [
                new CloudLayerSpec(550.0, 2_100.0, 0.96, isStormCell: true),
                new CloudLayerSpec(2_800.0, 5_400.0, 0.80, isStormCell: false),
            ],
            precipitationKind: null,
            precipitationIntensity: 0.85,
            thunderstormActivity: 0.75);

        var alpineSnow = new WeatherRegion(
            name: "alpine-snowstorm",
            latDeg: 46.5,
            lonDeg: 10.0,
            innerRadiusKm: 140.0,
            outerRadiusKm: 400.0,
            surfaceWindSpeedMs: 12.0,
            surfaceWindDirectionDeg: 330.0,
            surfaceTurbulence: 0.50,
            visibilityKm: 2.2,
            fogTopMslM: 3_500.0,
            surfaceTemperatureOffsetC: -16.0,
            freezingLevelMslM: 200.0,
            cloudLayers:
            [
                new CloudLayerSpec(900.0, 3_600.0, 0.94, isStormCell: true),
            ],
            precipitationKind: null,
            precipitationIntensity: 0.90,
            thunderstormActivity: 0.0);

        return new WeatherPreset(
            name: "europe-test-front",
            surfaceWindSpeedMs: 4.0,
            surfaceWindDirectionDeg: 210.0,
            shearExponent: 0.142857,
            gradientHeightM: 300.0,
            surfaceTurbulence: 0.10,
            turbulenceScaleHeightM: 150.0,
            turbulenceFloor: 0.02,
            visibilityKm: 70.0,
            hazeTopM: 2_000.0,
            regions: new[] { rainStorm, alpineSnow });
    }

    [Fact]
    public void CalmAndLegacyPresets_RemainBitIdenticalInAtmosphereAndVisuals()
    {
        WeatherLibrary library = LoadPresets();
        WeatherPreset calm = library.Resolve("calm");

        WeatherSample calmSample = calm.SampleAt(49.3, -0.5, 1_200.0, 18.0, 50.0);
        WeatherVisualParams calmVisual = WeatherVisualParams.Compute(
            in calmSample, WeatherSeed.DefaultSessionSeed, 18.0);

        Assert.True(calmVisual.IsClearCalmBaseline);
        Assert.Equal(0.0, calmVisual.OvercastFactor);
        Assert.Equal(1.0, calmVisual.SunDimmingFactor);
        Assert.Equal(0.0, calmVisual.LowFogBankOpacity);
        Assert.Equal(0.0, calmVisual.SnowWhiteoutFactor);
        Assert.Equal(0.0, calmVisual.PrecipitationIntensity);
        Assert.Equal(0.0, calmVisual.LightningFlash);

        Assert.Equal(
            SkyAtmosphereModel.Evaluate(42.0f),
            SkyAtmosphereModel.Evaluate(42.0f, in calmVisual));
        Assert.Equal(
            SkyAtmosphereModel.Evaluate(4.5f),
            SkyAtmosphereModel.Evaluate(4.5f, in calmVisual));

        foreach (string name in new[] { "breezy", "gusty", "stormy" })
        {
            WeatherSample s = library.Resolve(name).SampleAt(49.3, -0.5, 500.0, 12.0, 50.0);
            WeatherVisualParams v = WeatherVisualParams.Compute(
                in s, WeatherSeed.DefaultSessionSeed, 12.0);
            Assert.True(v.IsClearCalmBaseline, $"{name} must keep IsClearCalmBaseline true.");
        }
    }

    [Fact]
    public void OvercastAndSunDimming_ScaleMonotonicallyWithCloudCoverageAndAltitude()
    {
        double prevOvercast = -1.0;
        double prevSunDim = 2.0;

        foreach (double cov in new[] { 0.0, 0.25, 0.5, 0.75, 1.0 })
        {
            var preset = new WeatherPreset(
                name: "overcast-step",
                surfaceWindSpeedMs: 5.0,
                surfaceWindDirectionDeg: 240.0,
                shearExponent: 0.142857,
                gradientHeightM: 300.0,
                surfaceTurbulence: 0.1,
                turbulenceScaleHeightM: 150.0,
                turbulenceFloor: 0.02,
                visibilityKm: 30.0,
                hazeTopM: 2_000.0,
                cloudLayers: cov > 0.0
                    ? new[] { new CloudLayerSpec(800.0, 2_200.0, cov) }
                    : null);

            WeatherSample s = preset.SampleAt(49.0, 0.0, 500.0, 10.0, 50.0);
            WeatherVisualParams v = WeatherVisualParams.Compute(in s, 1234UL, 10.0);

            Assert.True(v.OvercastFactor >= prevOvercast);
            Assert.True(v.SunDimmingFactor <= prevSunDim);
            prevOvercast = v.OvercastFactor;
            prevSunDim = v.SunDimmingFactor;
        }

        Assert.True(prevOvercast > 0.70);
        Assert.True(prevSunDim < 0.50);

        // Above the cloud deck, overcast darkening tapers off smoothly.
        var deckPreset = new WeatherPreset(
            name: "deck",
            surfaceWindSpeedMs: 5.0,
            surfaceWindDirectionDeg: 240.0,
            shearExponent: 0.142857,
            gradientHeightM: 300.0,
            surfaceTurbulence: 0.1,
            turbulenceScaleHeightM: 150.0,
            turbulenceFloor: 0.02,
            cloudLayers: new[] { new CloudLayerSpec(800.0, 2_000.0, 1.0) });

        WeatherVisualParams below = WeatherVisualParams.Compute(
            deckPreset.SampleAt(49.0, 0.0, 600.0, 10.0), 1UL, 10.0);
        WeatherVisualParams above = WeatherVisualParams.Compute(
            deckPreset.SampleAt(49.0, 0.0, 3_500.0, 10.0), 1UL, 10.0);
        Assert.True(below.OvercastFactor > above.OvercastFactor);
        Assert.True(above.SunDimmingFactor > below.SunDimmingFactor);
    }

    [Fact]
    public void FogBankAndSnowWhiteout_RespondMonotonicallyToVisibilityAndPhase()
    {
        double prevFog = -1.0;
        foreach (double visKm in new[] { 20.0, 8.0, 5.0, 3.0, 1.2 })
        {
            var fogPreset = new WeatherPreset(
                name: "fog",
                surfaceWindSpeedMs: 2.0,
                surfaceWindDirectionDeg: 180.0,
                shearExponent: 0.142857,
                gradientHeightM: 200.0,
                surfaceTurbulence: 0.05,
                turbulenceScaleHeightM: 100.0,
                turbulenceFloor: 0.0,
                visibilityKm: visKm,
                hazeTopM: 450.0);

            WeatherSample s = fogPreset.SampleAt(49.0, 0.0, 150.0, 5.0, 0.0);
            WeatherVisualParams v = WeatherVisualParams.Compute(in s, 1UL, 5.0);
            Assert.True(v.LowFogBankOpacity >= prevFog);
            prevFog = v.LowFogBankOpacity;
        }
        Assert.True(prevFog > 0.95);

        WeatherPreset regional = BuildRegionalFrontAndSnowPreset();
        WeatherSample rainCell = regional.SampleAt(50.0, -1.0, 600.0, 10.0, 0.0);
        WeatherSample snowCell = regional.SampleAt(46.5, 10.0, 1_500.0, 10.0, 1_000.0);
        WeatherSample clearZone = regional.SampleAt(48.0, 5.0, 1_000.0, 10.0, 200.0);

        WeatherVisualParams rainVis = WeatherVisualParams.Compute(in rainCell, 99UL, 10.0);
        WeatherVisualParams snowVis = WeatherVisualParams.Compute(in snowCell, 99UL, 10.0);
        WeatherVisualParams clearVis = WeatherVisualParams.Compute(in clearZone, 99UL, 10.0);

        Assert.Equal(PrecipitationKind.Rain, rainVis.PrecipitationKind);
        Assert.Equal(PrecipitationKind.Snow, snowVis.PrecipitationKind);
        Assert.True(snowVis.SnowWhiteoutFactor > 0.65);
        Assert.Equal(0.0, rainVis.SnowWhiteoutFactor);

        SkyAtmosphereState rainAtmo = SkyAtmosphereModel.Evaluate(42.0f, in rainVis);
        SkyAtmosphereState snowAtmo = SkyAtmosphereModel.Evaluate(42.0f, in snowVis);
        SkyAtmosphereState clearAtmo = SkyAtmosphereModel.Evaluate(42.0f, in clearVis);

        Assert.True(snowAtmo.FogLightColor.R > rainAtmo.FogLightColor.R);
        Assert.True(clearAtmo.DirectionalLightEnergy > rainAtmo.DirectionalLightEnergy);
        Assert.True(rainAtmo.OvercastFactor > 0.70f);
    }

    [Fact]
    public void CloudAppearance_ModulatesDarknessAndSnowTintWithoutStepSeams()
    {
        WeatherPreset regional = BuildRegionalFrontAndSnowPreset();
        WeatherSample clearSample = regional.SampleAt(52.0, 18.0, 1_500.0, 0.0, 0.0);
        WeatherSample rainSample = regional.SampleAt(50.0, -1.0, 1_500.0, 0.0, 0.0);
        WeatherSample snowSample = regional.SampleAt(46.5, 10.0, 1_500.0, 0.0, 0.0);

        WeatherVisualParams.ComputeCloudAppearance(
            in clearSample, clearSample.LowCloud, 0.2,
            out _, out _, out _, out double clearAlpha, out _);
        WeatherVisualParams.ComputeCloudAppearance(
            in rainSample, rainSample.LowCloud, 0.2,
            out double rR, out _, out _, out double rainAlpha, out double rainSize);
        WeatherVisualParams.ComputeCloudAppearance(
            in snowSample, snowSample.LowCloud, 0.2,
            out double sR, out _, out _, out double snowAlpha, out _);

        Assert.Equal(0.0, clearAlpha);
        Assert.True(rainAlpha > 0.75);
        Assert.True(snowAlpha > 0.75);
        Assert.True(rainSize > 1.2);
        // Rainstorm clouds are significantly darker than pale snowstorm clouds.
        Assert.True(rR < 0.65);
        Assert.True(sR > rR + 0.15);
    }

    [Fact]
    public void LightningFlash_IsDeterministicOccasionalAndNonStrobing()
    {
        Assert.Equal(0.0, WeatherVisualParams.ComputeLightningFlash(42UL, 10.0, 0.0));

        double a = WeatherVisualParams.ComputeLightningFlash(0xCAFEBABEUL, 6.25, 0.9);
        double b = WeatherVisualParams.ComputeLightningFlash(0xCAFEBABEUL, 6.25, 0.9);
        Assert.Equal(a, b);

        int activeSamples = 0;
        int totalSamples = 0;
        double maxFlash = 0.0;
        for (double t = 0.0; t < 45.0; t += 0.05)
        {
            double flash = WeatherVisualParams.ComputeLightningFlash(
                WeatherSeed.DefaultSessionSeed, t, 1.0);
            Assert.InRange(flash, 0.0, 1.0);
            if (flash > 0.10)
            {
                activeSamples++;
            }
            if (flash > maxFlash)
            {
                maxFlash = flash;
            }
            totalSamples++;
        }

        double dutyCycle = (double)activeSamples / totalSamples;
        Assert.True(maxFlash > 0.40, $"Expected occasional bright lightning peak, got {maxFlash}");
        Assert.True(dutyCycle > 0.005 && dutyCycle < 0.15,
            $"Lightning duty cycle {dutyCycle:P1} should be occasional, not continuous/strobing.");
    }

    [Fact]
    public void RainIsLouderAtHighSpeed()
    {
        WeatherVisualParams rain = default;
        rain = rain with { RainIntensity = 0.6 };
        double Loudness(double airspeedMs)
        {
            var synth = new WeatherAudioSynth();
            for (int i = 0; i < 60; i++)
            {
                synth.SetState(in rain, cockpitView: true, canopyOpenFraction: 0.0, 0.05, airspeedMs);
            }

            double sum = 0.0;
            for (int i = 0; i < WeatherAudioSynth.Rate; i++)
            {
                synth.Next(out float left, out _);
                sum += left * left;
            }

            return System.Math.Sqrt(sum / WeatherAudioSynth.Rate);
        }

        Assert.InRange(Loudness(140.0) / Loudness(0.0), 1.8, 4.5);
    }

    [Fact]
    public void HailKnocksAndEndsWithTheHail()
    {
        WeatherVisualParams rain = default;
        rain = rain with { RainIntensity = 0.7 };
        WeatherVisualParams hail = rain with { HailIntensity = 1.0 };
        (double Peak, double Loud) Hear(WeatherVisualParams weather)
        {
            var synth = new WeatherAudioSynth();
            for (int i = 0; i < 60; i++)
            {
                synth.SetState(in weather, cockpitView: true, canopyOpenFraction: 0.0, 0.05, 80.0);
            }

            double peak = 0.0, sum = 0.0;
            for (int i = 0; i < 2 * WeatherAudioSynth.Rate; i++)
            {
                synth.Next(out float left, out _);
                peak = System.Math.Max(peak, System.Math.Abs(left));
                sum += left * left;
            }

            return (peak, System.Math.Sqrt(sum / (2 * WeatherAudioSynth.Rate)));
        }

        (double Peak, double Loud) with = Hear(hail), without = Hear(rain);
        Assert.True(with.Peak > 2.0 * without.Peak && with.Peak < 0.85, $"{with} {without}");
        Assert.InRange(with.Loud / without.Loud, 1.3, 8.0);
    }

    [Fact]
    public void WeatherAudioSynth_IsSilentInCalmAndProducesDistinctRainSnowThunder()
    {
        WeatherLibrary library = LoadPresets();
        WeatherSample calmSample = library.Resolve("calm").SampleAt(49.0, 0.0, 500.0, 0.0);
        WeatherVisualParams calmVis = WeatherVisualParams.Compute(in calmSample, 1UL, 0.0);

        var synth = new WeatherAudioSynth();
        synth.SetState(in calmVis, cockpitView: true, canopyOpenFraction: 0.0, deltaSeconds: 0.02);
        Assert.False(synth.IsActive);
        synth.Next(out float cl, out float cr);
        Assert.Equal(0.0f, cl);
        Assert.Equal(0.0f, cr);

        WeatherPreset regional = BuildRegionalFrontAndSnowPreset();
        WeatherSample rainSample = regional.SampleAt(50.0, -1.0, 600.0, 10.0);
        WeatherVisualParams rainVis = WeatherVisualParams.Compute(in rainSample, 1UL, 10.0);

        double exteriorHighDiff = MeasureHighFreqDelta(rainVis, cockpit: false);
        double cockpitHighDiff = MeasureHighFreqDelta(rainVis, cockpit: true);
        Assert.True(exteriorHighDiff > 1e-4);
        Assert.True(cockpitHighDiff < exteriorHighDiff * 0.65,
            $"Closed cockpit should muffle rain hiss ({cockpitHighDiff} vs {exteriorHighDiff}).");

        // Thunder of a flash 1.5 km away.
        var thunderSynth = new WeatherAudioSynth();
        thunderSynth.SetState(in calmVis, cockpitView: false, canopyOpenFraction: 1.0, deltaSeconds: 0.05);
        Assert.False(thunderSynth.IsActive);
        thunderSynth.Thunder(1_500.0);
        Assert.True(thunderSynth.IsActive);
        double sumSq = 0.0;
        for (int i = 0; i < 22_050; i++)
        {
            thunderSynth.Next(out float l, out float r);
            sumSq += l * l + r * r;
        }
        Assert.True(sumSq > 0.01);
    }

    private static double MeasureHighFreqDelta(in WeatherVisualParams vis, bool cockpit)
    {
        var s = new WeatherAudioSynth();
        for (int b = 0; b < 20; b++)
        {
            s.SetState(in vis, cockpit, canopyOpenFraction: 0.0, deltaSeconds: 0.02);
        }

        double diffSum = 0.0;
        float prev = 0.0f;
        for (int i = 0; i < 4096; i++)
        {
            s.Next(out float l, out _);
            diffSum += System.Math.Abs(l - prev);
            prev = l;
        }
        return diffSum / 4096.0;
    }

    [Fact]
    public void VisualAndAudioEvaluation_AllocatesZeroBytes()
    {
        WeatherPreset regional = BuildRegionalFrontAndSnowPreset();
        WeatherSample sample = regional.SampleAt(50.0, -1.0, 600.0, 12.0, 50.0);
        WeatherVisualParams vis = WeatherVisualParams.Compute(
            in sample, WeatherSeed.DefaultSessionSeed, 12.0);
        CloudLayerSpec layer = sample.LowCloud;
        var synth = new WeatherAudioSynth();
        synth.SetState(in vis, cockpitView: true, canopyOpenFraction: 0.0, deltaSeconds: 0.016);

        double sink = 0.0;
        long computeBytes = AllocationProbe.MinAllocatedBytes(() =>
        {
            WeatherVisualParams v = WeatherVisualParams.Compute(
                in sample, WeatherSeed.DefaultSessionSeed, 12.5);
            sink += v.SunDimmingFactor;
        });

        long skyBytes = AllocationProbe.MinAllocatedBytes(() =>
        {
            SkyAtmosphereState a = SkyAtmosphereModel.Evaluate(15.0f, in vis);
            sink += a.DirectionalLightEnergy;
        });

        long cloudBytes = AllocationProbe.MinAllocatedBytes(() =>
        {
            WeatherVisualParams.ComputeCloudAppearance(
                in sample, in layer, 0.35,
                out double r, out _, out _, out double alpha, out _);
            sink += r + alpha;
        });

        long audioBytes = AllocationProbe.MinAllocatedBytes(() =>
        {
            synth.SetState(in vis, cockpitView: true, canopyOpenFraction: 0.0, deltaSeconds: 0.016);
            synth.Next(out float l, out float r);
            sink += l + r;
        });

        Assert.True(double.IsFinite(sink));

        Assert.Equal(0L, computeBytes);
        Assert.Equal(0L, skyBytes);
        Assert.Equal(0L, cloudBytes);
        Assert.Equal(0L, audioBytes);
    }
}
