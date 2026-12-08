using System;
using System.Collections.Generic;
using System.IO;
using System.Reflection;
using System.Reflection.Emit;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Spec 0024 Phase 1 tests: regional weather-map spatial blending, rain/snow auto-resolution
/// via freezing level, multi-layer clouds, zero-allocation stepping, legacy preset
/// invariance, multi-source JSON discovery/validation, and deterministic/IL purity checks.
/// </summary>
public class RegionalWeatherTests
{
    private static WeatherLibrary LoadShippedPresets() =>
        WeatherLibrary.Load(File.ReadAllText(Path.Combine(
            AppContext.BaseDirectory, "weather", "presets.json")));

    private static WeatherPreset BuildEuropeanFrontPreset()
    {
        var channelFront = new WeatherRegion(
            name: "english-channel-front",
            latDeg: 50.0,
            lonDeg: -1.0,
            innerRadiusKm: 180.0,
            outerRadiusKm: 550.0,
            surfaceWindSpeedMs: 14.0,
            surfaceWindDirectionDeg: 255.0,
            shearExponent: 0.142857,
            gradientHeightM: 450.0,
            surfaceTurbulence: 0.55,
            turbulenceScaleHeightM: 220.0,
            turbulenceFloor: 0.08,
            visibilityKm: 7.5,
            fogTopMslM: 1800.0,
            surfaceTemperatureOffsetC: -2.0,
            freezingLevelMslM: 1800.0,
            cloudLayers:
            [
                new CloudLayerSpec(650.0, 2200.0, 0.90, isStormCell: false),
                new CloudLayerSpec(3100.0, 5200.0, 0.70, isStormCell: false),
            ],
            precipitationKind: PrecipitationKind.Rain,
            precipitationIntensity: 0.75,
            thunderstormActivity: 0.35,
            weight: 1.0);

        var alpineClear = new WeatherRegion(
            name: "alpine-south-clear",
            latDeg: 45.5,
            lonDeg: 9.0,
            innerRadiusKm: 160.0,
            outerRadiusKm: 550.0,
            surfaceWindSpeedMs: 2.0,
            surfaceWindDirectionDeg: 140.0,
            shearExponent: 0.142857,
            gradientHeightM: 250.0,
            surfaceTurbulence: 0.05,
            turbulenceScaleHeightM: 120.0,
            turbulenceFloor: 0.01,
            visibilityKm: 70.0,
            fogTopMslM: 2200.0,
            surfaceTemperatureOffsetC: 4.0,
            freezingLevelMslM: 2900.0,
            cloudLayers:
            [
                new CloudLayerSpec(7500.0, 9000.0, 0.15, isStormCell: false),
            ],
            precipitationKind: null,
            precipitationIntensity: 0.0,
            thunderstormActivity: 0.0,
            weight: 1.0);

        return new WeatherPreset(
            name: "channel-front",
            surfaceWindSpeedMs: 6.0,
            surfaceWindDirectionDeg: 240.0,
            shearExponent: 0.142857,
            gradientHeightM: 300.0,
            surfaceTurbulence: 0.15,
            turbulenceScaleHeightM: 150.0,
            turbulenceFloor: 0.02,
            visibilityKm: 40.0,
            hazeTopM: 2000.0,
            season: "autumn",
            displayName: "Channel Front",
            summary: "Wet westerly front across the Channel clearing toward northern Italy.",
            surfaceTemperatureOffsetC: 0.0,
            freezingLevelMslM: null,
            cloudLayers:
            [
                new CloudLayerSpec(1400.0, 2300.0, 0.30, isStormCell: false),
            ],
            precipitationKind: null,
            precipitationIntensity: 0.0,
            thunderstormActivity: 0.0,
            regions: new[] { channelFront, alpineClear });
    }

    [Fact]
    public void EuropeanRegions_BlendSmoothlyBetweenChannelFrontAndAlpineSouth()
    {
        WeatherPreset preset = BuildEuropeanFrontPreset();

        WeatherSample channel = preset.SampleAt(50.0, -1.0, 500.0, 12.0);
        WeatherSample mid = preset.SampleAt(47.75, 4.0, 500.0, 12.0);
        WeatherSample alpine = preset.SampleAt(45.5, 9.0, 500.0, 12.0);
        WeatherSample farEast = preset.SampleAt(52.0, 21.0, 500.0, 12.0);

        Assert.Equal(1, channel.ActiveRegionCount);
        Assert.Equal(PrecipitationKind.Rain, channel.PrecipitationKind);
        Assert.Equal(0.75, channel.PrecipitationIntensity, 10);
        Assert.Equal(7.5, channel.VisibilityKm!.Value, 10);
        Assert.Equal(0.35, channel.ThunderstormActivity, 10);
        Assert.True(channel.LowCloud.Coverage > 0.85);
        Assert.True(channel.WindSpeedMs > 15.0);

        Assert.Equal(1, alpine.ActiveRegionCount);
        Assert.Equal(PrecipitationKind.None, alpine.PrecipitationKind);
        Assert.Equal(0.0, alpine.PrecipitationIntensity, 10);
        Assert.Equal(70.0, alpine.VisibilityKm!.Value, 10);
        Assert.Equal(0.0, alpine.ThunderstormActivity, 10);
        Assert.Equal(0.0, alpine.LowCloud.Coverage, 10);
        Assert.Equal(0.15, alpine.HighCloud.Coverage, 10);
        Assert.True(alpine.WindSpeedMs < 3.5);
        Assert.Equal(2, mid.ActiveRegionCount);

        // Midpoint falls smoothly between the Channel front and Alpine south.
        Assert.True(mid.VisibilityKm!.Value > channel.VisibilityKm.Value);
        Assert.True(mid.VisibilityKm.Value < alpine.VisibilityKm.Value);
        Assert.True(mid.TurbulenceIntensity > alpine.TurbulenceIntensity);
        Assert.True(mid.TurbulenceIntensity < channel.TurbulenceIntensity);

        // Outside all regions falls back to the preset baseline exactly.
        Assert.Equal(0, farEast.ActiveRegionCount);
        Assert.Equal(40.0, farEast.VisibilityKm!.Value, 10);
        Assert.Equal(0.30, farEast.TotalCloudCoverage, 10);
        Assert.Equal(preset.WindAt(500.0), farEast.WindVelocityEnu);
    }

    [Fact]
    public void WinterStorm_AutoResolvesSnowAboveFreezingLevelAndRainAtWarmSeaLevel()
    {
        var alpineWinterStorm = new WeatherRegion(
            name: "alps-winter-storm",
            latDeg: 46.5,
            lonDeg: 10.0,
            innerRadiusKm: 180.0,
            outerRadiusKm: 350.0,
            surfaceWindSpeedMs: 12.0,
            surfaceWindDirectionDeg: 310.0,
            shearExponent: 0.142857,
            gradientHeightM: 400.0,
            surfaceTurbulence: 0.45,
            turbulenceScaleHeightM: 200.0,
            turbulenceFloor: 0.08,
            visibilityKm: 3.5,
            fogTopMslM: 3500.0,
            surfaceTemperatureOffsetC: -8.0, // ~1077 m freezing level
            freezingLevelMslM: null,
            cloudLayers:
            [
                new CloudLayerSpec(900.0, 5500.0, 0.95, isStormCell: true),
            ],
            precipitationKind: null, // auto-resolve via freezing level
            precipitationIntensity: 0.85,
            thunderstormActivity: 0.40);

        var preset = new WeatherPreset(
            name: "alpine-winter",
            surfaceWindSpeedMs: 4.0,
            surfaceWindDirectionDeg: 270.0,
            shearExponent: 0.142857,
            gradientHeightM: 300.0,
            surfaceTurbulence: 0.1,
            turbulenceScaleHeightM: 150.0,
            turbulenceFloor: 0.02,
            visibilityKm: 45.0,
            hazeTopM: 2000.0,
            regions: new[] { alpineWinterStorm });

        // Warm sea level (below freezing level ~1077 m): rain.
        WeatherSample seaLevel = preset.SampleAt(46.5, 10.0, 100.0, 5.0);
        Assert.Equal(PrecipitationKind.Rain, seaLevel.PrecipitationKind);
        Assert.Equal(0.85, seaLevel.RainIntensity, 10);
        Assert.Equal(0.0, seaLevel.SnowIntensity, 10);
        Assert.True(seaLevel.TemperatureK > 273.15);

        // Cold alpine altitude (above freezing level): snow.
        WeatherSample alpinePeak = preset.SampleAt(46.5, 10.0, 2200.0, 5.0);
        Assert.Equal(PrecipitationKind.Snow, alpinePeak.PrecipitationKind);
        Assert.Equal(0.85, alpinePeak.SnowIntensity, 10);
        Assert.Equal(0.0, alpinePeak.RainIntensity, 10);
        Assert.True(alpinePeak.TemperatureK < 273.15);
        Assert.True(alpinePeak.HasStormCell);
    }

    [Fact]
    public void SpatialTransition_IsMonotonicAndContinuousAcrossCellBoundaries()
    {
        var singleCell = new WeatherRegion(
            name: "normandy-squall",
            latDeg: 49.3,
            lonDeg: -0.4,
            innerRadiusKm: 80.0,
            outerRadiusKm: 240.0,
            surfaceWindSpeedMs: 18.0,
            surfaceWindDirectionDeg: 280.0,
            shearExponent: 0.142857,
            gradientHeightM: 400.0,
            surfaceTurbulence: 0.70,
            turbulenceScaleHeightM: 200.0,
            turbulenceFloor: 0.10,
            visibilityKm: 4.0,
            fogTopMslM: 1500.0,
            surfaceTemperatureOffsetC: -4.0,
            freezingLevelMslM: 1200.0,
            cloudLayers: [new CloudLayerSpec(500.0, 2600.0, 0.95, isStormCell: true)],
            precipitationKind: PrecipitationKind.Rain,
            precipitationIntensity: 0.80,
            thunderstormActivity: 0.60);

        var preset = new WeatherPreset(
            name: "squall-test",
            surfaceWindSpeedMs: 2.0,
            surfaceWindDirectionDeg: 280.0,
            shearExponent: 0.142857,
            gradientHeightM: 300.0,
            surfaceTurbulence: 0.05,
            turbulenceScaleHeightM: 150.0,
            turbulenceFloor: 0.01,
            visibilityKm: 60.0,
            hazeTopM: 2000.0,
            surfaceTemperatureOffsetC: 2.0,
            regions: new[] { singleCell });

        const int steps = 120;
        WeatherSample prev = preset.SampleAt(49.3, -0.4, 300.0, 1.0);
        for (int i = 1; i <= steps; i++)
        {
            // Sweep eastward from -0.4 deg (~0 km) out to +5.6 deg (~435 km, well past 240 km outer radius).
            double lon = -0.4 + 6.0 * i / steps;
            WeatherSample cur = preset.SampleAt(49.3, lon, 300.0, 1.0);

            // Monotonic transitions from squall core outward to clear baseline.
            Assert.True(cur.WindSpeedMs <= prev.WindSpeedMs + 1e-9);
            Assert.True(cur.TurbulenceIntensity <= prev.TurbulenceIntensity + 1e-9);
            Assert.True(cur.VisibilityKm!.Value >= prev.VisibilityKm!.Value - 1e-9);
            Assert.True(cur.TotalCloudCoverage <= prev.TotalCloudCoverage + 1e-9);
            Assert.True(cur.PrecipitationIntensity <= prev.PrecipitationIntensity + 1e-9);
            Assert.True(cur.ThunderstormActivity <= prev.ThunderstormActivity + 1e-9);

            // No abrupt jumps between consecutive ~3.6 km samples.
            Assert.True(DeterministicMath.Abs(cur.WindSpeedMs - prev.WindSpeedMs) < 1.2);
            Assert.True(DeterministicMath.Abs(cur.TotalCloudCoverage - prev.TotalCloudCoverage) < 0.05);
            Assert.True(DeterministicMath.Abs(cur.PrecipitationIntensity - prev.PrecipitationIntensity) < 0.05);

            prev = cur;
        }

        Assert.Equal(0, prev.ActiveRegionCount);
        Assert.Equal(60.0, prev.VisibilityKm!.Value, 10);
    }

    [Fact]
    public void WindVectorBlending_WrapsAcrossNorthCorrectly()
    {
        var westOfNorth = new WeatherRegion(
            name: "nnw",
            latDeg: 50.0,
            lonDeg: 0.0,
            innerRadiusKm: 100.0,
            outerRadiusKm: 300.0,
            surfaceWindSpeedMs: 10.0,
            surfaceWindDirectionDeg: 350.0);

        var eastOfNorth = new WeatherRegion(
            name: "nne",
            latDeg: 50.0,
            lonDeg: 3.0,
            innerRadiusKm: 100.0,
            outerRadiusKm: 300.0,
            surfaceWindSpeedMs: 10.0,
            surfaceWindDirectionDeg: 10.0);

        var preset = new WeatherPreset(
            name: "north-wind",
            surfaceWindSpeedMs: 10.0,
            surfaceWindDirectionDeg: 0.0,
            shearExponent: 0.142857,
            gradientHeightM: 300.0,
            surfaceTurbulence: 0.0,
            turbulenceScaleHeightM: 100.0,
            turbulenceFloor: 0.0,
            regions: new[] { westOfNorth, eastOfNorth });

        WeatherSample midpoint = preset.SampleAt(50.0, 1.5, 10.0, 0.0);
        // Wind FROM north blows toward south (-Y), never toward north (+Y).
        Assert.True(midpoint.WindVelocityEnu.Y < -9.0, $"Expected southward flow, got {midpoint.WindVelocityEnu}");
        Assert.True(DeterministicMath.Abs(midpoint.WindVelocityEnu.X) < 0.5);
    }

    [Fact]
    public void SampleAt_DoesNotAllocate()
    {
        WeatherPreset regional = BuildEuropeanFrontPreset();
        WeatherPreset calm = LoadShippedPresets().Default;

        // Warm up JIT.
        for (int i = 0; i < 1_000; i++)
        {
            _ = regional.SampleAt(48.0 + 0.001 * (i % 100), 2.0 + 0.001 * (i % 100), 800.0, i * 0.1);
            _ = calm.SampleAt(49.0, -0.3, 500.0, i * 0.1);
        }

        double sink = 0.0;
        long regionalBytes = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 10_000; i++)
            {
                WeatherSample s = regional.SampleAt(
                    47.0 + (i % 50) * 0.08,
                    -1.0 + (i % 80) * 0.12,
                    300.0 + (i % 20) * 100.0,
                    i * 0.05);
                sink += s.WindSpeedMs + s.TotalCloudCoverage + s.PrecipitationIntensity;
            }
        });

        long calmBytes = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 10_000; i++)
            {
                WeatherSample s = calm.SampleAt(49.27, -0.35, 1000.0, i * 0.05);
                sink += s.TemperatureK + s.TurbulenceIntensity;
            }
        });

        Assert.Equal(0L, regionalBytes);
        Assert.Equal(0L, calmBytes);
        Assert.True(sink > 0.0);
    }

    [Fact]
    public void LegacyFourPresets_MatchWindAtTurbulenceAtAndVisibilityBitIdentically()
    {
        WeatherLibrary library = LoadShippedPresets();
        double[] heights = { 0.0, 10.0, 150.0, 500.0, 1800.0, 4500.0 };

        foreach (string name in new[] { "calm", "breezy", "gusty", "stormy" })
        {
            WeatherPreset preset = library.Resolve(name);
            Assert.Empty(preset.Regions);

            foreach (double alt in heights)
            {
                WeatherSample sample = preset.SampleAt(49.272798, -0.357540, alt, 42.0);
                Vec3 expectedWind = preset.WindAt(alt);
                double expectedTurb = preset.TurbulenceAt(alt);

                Assert.Equal(
                    BitConverter.DoubleToInt64Bits(expectedWind.X),
                    BitConverter.DoubleToInt64Bits(sample.WindVelocityEnu.X));
                Assert.Equal(
                    BitConverter.DoubleToInt64Bits(expectedWind.Y),
                    BitConverter.DoubleToInt64Bits(sample.WindVelocityEnu.Y));
                Assert.Equal(
                    BitConverter.DoubleToInt64Bits(expectedWind.Z),
                    BitConverter.DoubleToInt64Bits(sample.WindVelocityEnu.Z));
                Assert.Equal(
                    BitConverter.DoubleToInt64Bits(expectedTurb),
                    BitConverter.DoubleToInt64Bits(sample.TurbulenceIntensity));
                Assert.Equal(
                    BitConverter.DoubleToInt64Bits(preset.VisibilityKm!.Value),
                    BitConverter.DoubleToInt64Bits(sample.VisibilityKm!.Value));
            }
        }

        WeatherSample calmSample = library.Default.SampleAt(49.272798, -0.357540, 1000.0, 10.0);
        Assert.Equal(Vec3.Zero, calmSample.WindVelocityEnu);
        Assert.Equal(0.0, calmSample.TurbulenceIntensity, 12);
        Assert.Equal(0.0, calmSample.TotalCloudCoverage, 12);
        Assert.Equal(PrecipitationKind.None, calmSample.PrecipitationKind);
        Assert.Equal(0.0, calmSample.ThunderstormActivity, 12);
        Assert.Equal(0.0, calmSample.LightningIntensity, 12);
    }

    [Fact]
    public void Loader_MergesManifestBuiltInAndLexicalExternalDirectoriesSafely()
    {
        string tempRoot = Path.Combine(Path.GetTempPath(), $"iron-skies-weather-{Guid.NewGuid():N}");
        string builtInDir = Path.Combine(tempRoot, "built-in");
        string extDirA = Path.Combine(tempRoot, "ext-a");
        string extDirB = Path.Combine(tempRoot, "ext-b");
        Directory.CreateDirectory(builtInDir);
        Directory.CreateDirectory(extDirA);
        Directory.CreateDirectory(extDirB);

        try
        {
            string manifestPath = Path.Combine(tempRoot, "presets.json");
            File.WriteAllText(manifestPath, File.ReadAllText(Path.Combine(
                AppContext.BaseDirectory, "weather", "presets.json")));

            // Single-preset drop-in file in built-in presets/*.json.
            File.WriteAllText(Path.Combine(builtInDir, "channel-front.json"), """
            {
              "name": "channel-front",
              "displayName": "Channel Front",
              "summary": "Rainy westerly front over the Channel.",
              "surfaceWindSpeedMs": 7.0,
              "surfaceWindDirectionDeg": 260.0,
              "visibilityKm": 35.0,
              "hazeTopM": 2000.0,
              "regions": [
                {
                  "name": "channel",
                  "latDeg": 50.0,
                  "lonDeg": -1.0,
                  "innerRadiusKm": 120.0,
                  "outerRadiusKm": 350.0,
                  "surfaceWindSpeedMs": 14.0,
                  "visibilityKm": 8.0,
                  "precipitationKind": "rain",
                  "precipitationIntensity": 0.7,
                  "cloudLayers": [
                    { "baseMslM": 600.0, "topMslM": 2400.0, "coverage": 0.85 }
                  ]
                }
              ]
            }
            """);

            // Lexical override inside extDirA: 01-override.json then 02-override.json.
            File.WriteAllText(Path.Combine(extDirA, "01-custom.json"), """
            {
              "name": "rhine-fog",
              "displayName": "Rhine Morning Fog (v1)",
              "visibilityKm": 12.0,
              "regions": [
                {
                  "latDeg": 50.5,
                  "lonDeg": 7.2,
                  "innerRadiusKm": 40.0,
                  "outerRadiusKm": 120.0,
                  "visibilityKm": 1.8,
                  "fogTopMslM": 450.0
                }
              ]
            }
            """);

            File.WriteAllText(Path.Combine(extDirA, "02-custom.json"), """
            {
              "name": "rhine-fog",
              "displayName": "Rhine Morning Fog (v2)",
              "visibilityKm": 15.0,
              "regions": [
                {
                  "latDeg": 50.5,
                  "lonDeg": 7.2,
                  "innerRadiusKm": 40.0,
                  "outerRadiusKm": 120.0,
                  "visibilityKm": 2.5,
                  "fogTopMslM": 500.0
                }
              ]
            }
            """);

            // Malformed and out-of-range external files must NOT crash loading.
            File.WriteAllText(Path.Combine(extDirB, "01-malformed.json"), "{ not valid json !!!");
            File.WriteAllText(Path.Combine(extDirB, "02-bad-lat.json"), """
            {
              "name": "bad-lat",
              "regions": [
                { "latDeg": 95.0, "lonDeg": 5.0, "outerRadiusKm": 100.0 }
              ]
            }
            """);
            File.WriteAllText(Path.Combine(extDirB, "03-bad-lon.json"), """
            {
              "name": "bad-lon",
              "regions": [
                { "latDeg": 45.0, "lonDeg": -185.0, "outerRadiusKm": 100.0 }
              ]
            }
            """);
            File.WriteAllText(Path.Combine(extDirB, "04-bad-radii.json"), """
            {
              "name": "bad-radii",
              "regions": [
                { "latDeg": 45.0, "lonDeg": 5.0, "innerRadiusKm": 250.0, "outerRadiusKm": 100.0 }
              ]
            }
            """);
            File.WriteAllText(Path.Combine(extDirB, "05-bad-visibility.json"), """
            {
              "name": "bad-vis",
              "visibilityKm": 0.0
            }
            """);
            File.WriteAllText(Path.Combine(extDirB, "06-bad-coverage.json"), """
            {
              "name": "bad-cloud",
              "cloudLayers": [
                { "baseMslM": 500.0, "topMslM": 1500.0, "coverage": 1.5 }
              ]
            }
            """);
            File.WriteAllText(Path.Combine(extDirB, "07-valid-alps.json"), """
            {
              "name": "alpine-snow",
              "displayName": "Alpine Snowstorm",
              "surfaceWindSpeedMs": 11.0,
              "surfaceWindDirectionDeg": 320.0,
              "visibilityKm": 6.0,
              "surfaceTemperatureOffsetC": -18.0,
              "precipitationKind": "auto",
              "precipitationIntensity": 0.8
            }
            """);

            string nonExistentDir = Path.Combine(tempRoot, "does-not-exist");
            WeatherLoadResult result = WeatherPresetLoader.LoadLayered(
                manifestPath,
                builtInDir,
                new[] { extDirA, extDirB, nonExistentDir });

            Assert.True(result.HasErrors);
            Assert.Equal(6, result.Diagnostics.Count);

            // All valid presets survived alongside errors.
            Assert.True(result.Library.TryResolve("calm", out _));
            Assert.True(result.Library.TryResolve("channel-front", out WeatherPreset channel));
            Assert.True(result.Library.TryResolve("rhine-fog", out WeatherPreset rhine));
            Assert.True(result.Library.TryResolve("alpine-snow", out WeatherPreset alps));

            Assert.Equal("Channel Front", channel.DisplayName);
            Assert.Single(channel.Regions);
            Assert.Equal(0.85, channel.SampleAt(50.0, -1.0, 500.0, 0.0).LowCloud.Coverage, 10);

            // Lexical order: 02-custom.json overrode 01-custom.json.
            Assert.Equal("Rhine Morning Fog (v2)", rhine.DisplayName);
            Assert.Equal(2.5, rhine.SampleAt(50.5, 7.2, 100.0, 0.0).VisibilityKm!.Value, 10);

            // Cold alpine snow auto-resolved to Snow at sea level because freezing level == 0.
            Assert.Equal(PrecipitationKind.Snow, alps.SampleAt(46.5, 10.0, 200.0, 0.0).PrecipitationKind);

            // Invalid presets were rejected and omitted from library.
            Assert.False(result.Library.TryResolve("bad-lat", out _));
            Assert.False(result.Library.TryResolve("bad-lon", out _));
            Assert.False(result.Library.TryResolve("bad-radii", out _));
            Assert.False(result.Library.TryResolve("bad-vis", out _));
            Assert.False(result.Library.TryResolve("bad-cloud", out _));
        }
        finally
        {
            if (Directory.Exists(tempRoot))
            {
                Directory.Delete(tempRoot, recursive: true);
            }
        }
    }

    [Fact]
    public void RegionWeightCloudAccessorsAndEffectiveVisibility_BehaveAsSpecified()
    {
        var broadFront = new WeatherRegion(
            name: "broad-front",
            latDeg: 50.0,
            lonDeg: 2.0,
            innerRadiusKm: 300.0,
            outerRadiusKm: 450.0,
            surfaceWindSpeedMs: 8.0,
            surfaceWindDirectionDeg: 260.0,
            visibilityKm: 20.0,
            fogTopMslM: 1500.0,
            cloudLayers:
            [
                new CloudLayerSpec(900.0, 2200.0, 0.70),
                new CloudLayerSpec(3500.0, 4800.0, 0.40),
            ],
            precipitationKind: PrecipitationKind.Rain,
            precipitationIntensity: 0.40,
            weight: 1.0);

        var embeddedCell = new WeatherRegion(
            name: "embedded-storm-cell",
            latDeg: 50.0,
            lonDeg: 2.0,
            innerRadiusKm: 60.0,
            outerRadiusKm: 60.0, // InnerRadiusKm == OuterRadiusKm must not divide by zero
            surfaceWindSpeedMs: 22.0,
            surfaceWindDirectionDeg: 290.0,
            visibilityKm: 3.0,
            fogTopMslM: 2500.0,
            cloudLayers:
            [
                new CloudLayerSpec(600.0, 9500.0, 0.95, isStormCell: true),
            ],
            precipitationKind: PrecipitationKind.Rain,
            precipitationIntensity: 0.95,
            thunderstormActivity: 0.90,
            weight: 4.0);

        var preset = new WeatherPreset(
            name: "weighted-storm",
            surfaceWindSpeedMs: 4.0,
            surfaceWindDirectionDeg: 250.0,
            shearExponent: 0.142857,
            gradientHeightM: 300.0,
            surfaceTurbulence: 0.1,
            turbulenceScaleHeightM: 150.0,
            turbulenceFloor: 0.02,
            regions: new[] { broadFront, embeddedCell });

        WeatherSample center = preset.SampleAt(50.0, 2.0, 500.0, 2.5);
        Assert.Equal(2, center.ActiveRegionCount);
        Assert.True(center.ThunderstormActivity > 0.70);
        Assert.True(center.HasStormCell);
        Assert.Equal(2, center.CloudLayerCount);
        Assert.Equal(center.LowCloud, center.GetCloudLayer(0));
        Assert.Equal(center.MidCloud, center.GetCloudLayer(1));
        Assert.Throws<ArgumentOutOfRangeException>(() => center.GetCloudLayer(2));

        // Above fog top, effective visibility grows exponentially.
        WeatherSample highAlt = preset.SampleAt(50.0, 2.0, 5000.0, 2.5);
        Assert.True(highAlt.EffectiveVisibilityKm()!.Value > highAlt.VisibilityKm!.Value);

        // Contradictory PrecipitationKind.None with intensity > 0 is rejected.
        Assert.Throws<ArgumentOutOfRangeException>(() => new WeatherRegion(
            name: "bad-precip",
            latDeg: 49.0,
            lonDeg: 1.0,
            innerRadiusKm: 10.0,
            outerRadiusKm: 50.0,
            surfaceWindSpeedMs: 5.0,
            surfaceWindDirectionDeg: 0.0,
            precipitationKind: PrecipitationKind.None,
            precipitationIntensity: 0.5));
    }

    [Fact]
    public void Loader_RejectsMoreThan64RegionsWithoutCrashing()
    {
        var regionsJson = new System.Text.StringBuilder();
        for (int i = 0; i < 65; i++)
        {
            if (i > 0)
            {
                regionsJson.Append(',');
            }

            regionsJson.Append(
                $"{{\"name\":\"r{i}\",\"latDeg\":{40.0 + (i % 15)},\"lonDeg\":{-5.0 + (i % 20)},\"outerRadiusKm\":50.0}}");
        }

        string json = $$"""
        {
          "name": "too-many-regions",
          "regions": [{{regionsJson}}]
        }
        """;

        var diagnostics = new List<WeatherLoadDiagnostic>();
        bool ok = WeatherPresetLoader.TryParsePresets(json, "too-many.json", out WeatherPreset[] parsed, diagnostics);
        Assert.False(ok);
        Assert.Empty(parsed);
        Assert.Contains(diagnostics, d =>
            d.Severity == WeatherDiagnosticSeverity.Error && d.Message.Contains("64"));
    }

    [Fact]
    public void SampleAt_IsBitForBitDeterministicAcrossRepeatedEvaluations()
    {
        WeatherPreset preset = BuildEuropeanFrontPreset();

        for (int i = 0; i < 64; i++)
        {
            double lat = 44.5 + i * 0.12;
            double lon = -3.0 + i * 0.22;
            double alt = 100.0 + i * 85.0;
            double t = i * 1.75;

            WeatherSample a = preset.SampleAt(lat, lon, alt, t);
            WeatherSample b = preset.SampleAt(lat, lon, alt, t);

            Assert.Equal(BitConverter.DoubleToInt64Bits(a.WindVelocityEnu.X), BitConverter.DoubleToInt64Bits(b.WindVelocityEnu.X));
            Assert.Equal(BitConverter.DoubleToInt64Bits(a.WindVelocityEnu.Y), BitConverter.DoubleToInt64Bits(b.WindVelocityEnu.Y));
            Assert.Equal(BitConverter.DoubleToInt64Bits(a.TurbulenceIntensity), BitConverter.DoubleToInt64Bits(b.TurbulenceIntensity));
            Assert.Equal(BitConverter.DoubleToInt64Bits(a.VisibilityKm!.Value), BitConverter.DoubleToInt64Bits(b.VisibilityKm!.Value));
            Assert.Equal(BitConverter.DoubleToInt64Bits(a.TemperatureK), BitConverter.DoubleToInt64Bits(b.TemperatureK));
            Assert.Equal(BitConverter.DoubleToInt64Bits(a.TotalCloudCoverage), BitConverter.DoubleToInt64Bits(b.TotalCloudCoverage));
            Assert.Equal(BitConverter.DoubleToInt64Bits(a.PrecipitationIntensity), BitConverter.DoubleToInt64Bits(b.PrecipitationIntensity));
            Assert.Equal(BitConverter.DoubleToInt64Bits(a.LightningIntensity), BitConverter.DoubleToInt64Bits(b.LightningIntensity));
            Assert.Equal(a.PrecipitationKind, b.PrecipitationKind);
        }
    }

    [Fact]
    public void AtmosphereTypes_HaveZeroSystemMathSingleOrGodotReferences()
    {
        Assembly flightModel = typeof(WeatherPreset).Assembly;

        foreach (AssemblyName refName in flightModel.GetReferencedAssemblies())
        {
            Assert.False(
                refName.Name is not null && refName.Name.StartsWith("Godot", StringComparison.OrdinalIgnoreCase),
                $"IronSkies.FlightModel must not reference Godot assembly '{refName.Name}'.");
        }

        const BindingFlags AllMethods =
            BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance | BindingFlags.Static | BindingFlags.DeclaredOnly;

        foreach (Type type in flightModel.GetTypes())
        {
            if (type.Namespace != "IronSkies.FlightModel.Atmosphere")
            {
                continue;
            }

            foreach (FieldInfo field in type.GetFields(AllMethods))
            {
                Assert.NotEqual(typeof(float), field.FieldType);
            }

            foreach (MethodBase method in GetAllExecutables(type, AllMethods))
            {
                foreach (ParameterInfo param in method.GetParameters())
                {
                    Assert.NotEqual(typeof(float), param.ParameterType);
                }

                MethodBody? body = method.GetMethodBody();
                if (body is null)
                {
                    continue;
                }

                foreach (LocalVariableInfo local in body.LocalVariables)
                {
                    Assert.NotEqual(typeof(float), local.LocalType);
                }

                byte[]? il = body.GetILAsByteArray();
                if (il is null)
                {
                    continue;
                }

                foreach (int metadataToken in ScanCallTokens(il))
                {
                    MemberInfo? resolved;
                    try
                    {
                        resolved = type.Module.ResolveMember(
                            metadataToken,
                            type.IsGenericType ? type.GetGenericArguments() : null,
                            method is MethodInfo mi && mi.IsGenericMethod ? mi.GetGenericArguments() : null);
                    }
                    catch
                    {
                        continue;
                    }

                    if (resolved is null)
                    {
                        continue;
                    }

                    string? declaringName = resolved.DeclaringType?.FullName;
                    Assert.False(
                        declaringName == "System.Math" || declaringName == "System.MathF",
                        $"{type.Name}.{method.Name} calls forbidden {declaringName}.{resolved.Name}; use DeterministicMath.");
                }
            }
        }
    }

    private static IEnumerable<MethodBase> GetAllExecutables(Type type, BindingFlags flags)
    {
        foreach (ConstructorInfo ctor in type.GetConstructors(flags))
        {
            yield return ctor;
        }

        foreach (MethodInfo method in type.GetMethods(flags))
        {
            yield return method;
        }
    }

    private static IEnumerable<int> ScanCallTokens(byte[] il)
    {
        var tokens = new List<int>();
        var singleByteOpCodes = new Dictionary<byte, OpCode>();
        var twoByteOpCodes = new Dictionary<byte, OpCode>();
        foreach (FieldInfo f in typeof(OpCodes).GetFields(BindingFlags.Public | BindingFlags.Static))
        {
            if (f.GetValue(null) is OpCode op)
            {
                ushort val = (ushort)op.Value;
                if (val < 0x100)
                {
                    singleByteOpCodes[(byte)val] = op;
                }
                else if ((val & 0xFF00) == 0xFE00)
                {
                    twoByteOpCodes[(byte)(val & 0xFF)] = op;
                }
            }
        }

        int i = 0;
        while (i < il.Length)
        {
            OpCode op;
            byte b = il[i++];
            if (b == 0xFE && i < il.Length)
            {
                op = twoByteOpCodes[il[i++]];
            }
            else
            {
                op = singleByteOpCodes[b];
            }

            if ((op == OpCodes.Call || op == OpCodes.Callvirt) && i + 4 <= il.Length)
            {
                tokens.Add(BitConverter.ToInt32(il, i));
            }

            i += op.OperandType switch
            {
                OperandType.InlineNone => 0,
                OperandType.ShortInlineBrTarget or OperandType.ShortInlineI or OperandType.ShortInlineVar => 1,
                OperandType.InlineVar => 2,
                OperandType.InlineI or OperandType.InlineBrTarget or OperandType.InlineField
                    or OperandType.InlineMethod or OperandType.InlineSig or OperandType.InlineString
                    or OperandType.InlineTok or OperandType.InlineType or OperandType.ShortInlineR => 4,
                OperandType.InlineI8 or OperandType.InlineR => 8,
                OperandType.InlineSwitch => i + 4 <= il.Length
                    ? 4 + 4 * BitConverter.ToInt32(il, i)
                    : il.Length - i,
                _ => 0,
            };
        }

        return tokens;
    }

    private static WeatherLoadResult LoadShippedLayeredLibrary() =>
        WeatherPresetLoader.LoadLayered(
            Path.Combine(AppContext.BaseDirectory, "weather", "presets.json"),
            Path.Combine(AppContext.BaseDirectory, "weather", "presets"),
            externalDirectories: null);

    [Fact]
    public void ShippedCuratedRegionalPresets_LoadCleanlyWithoutDiagnostics()
    {
        WeatherLoadResult result = LoadShippedLayeredLibrary();

        Assert.False(result.HasErrors);
        Assert.Empty(result.Diagnostics);

        foreach (string legacy in new[] { "calm", "breezy", "gusty", "stormy" })
        {
            Assert.True(result.Library.TryResolve(legacy, out _), $"Missing legacy preset '{legacy}'.");
        }

        (string Name, string Season)[] expected =
        {
            ("clear-summer", "summer"),
            ("channel-front", "summer"),
            ("alpine-winter-snowstorm", "winter"),
            ("autumn-fog-and-squalls", "autumn"),
            ("north-sea-gale", "autumn"),
        };

        foreach ((string name, string season) in expected)
        {
            Assert.True(result.Library.TryResolve(name, out WeatherPreset preset), $"Missing preset '{name}'.");
            Assert.Equal(season, preset.Season);
            Assert.False(string.IsNullOrWhiteSpace(preset.DisplayName));
            Assert.False(string.IsNullOrWhiteSpace(preset.Summary));
            Assert.True(preset.Regions.Count >= 4, $"Expected multiple European regions in '{name}'.");
        }
    }

    [Fact]
    public void ShippedCuratedRegionalPresets_SampleCleanlyAcrossEuropeDetermineIdenticallyAndPreserveCalm()
    {
        WeatherLoadResult result = LoadShippedLayeredLibrary();
        WeatherLibrary library = result.Library;

        (string Label, double Lat, double Lon)[] cities =
        {
            ("London", 51.5074, -0.1278),
            ("Normandy", 49.2685, -0.3578),
            ("Alps", 46.50, 10.00),
            ("Warsaw", 52.2297, 21.0122),
            ("Mediterranean", 43.2965, 5.3698),
        };

        double[] altitudes = { 150.0, 1_200.0, 3_500.0 };
        string[] curatedNames =
        {
            "clear-summer",
            "channel-front",
            "alpine-winter-snowstorm",
            "autumn-fog-and-squalls",
            "north-sea-gale",
        };

        foreach (string presetName in curatedNames)
        {
            WeatherPreset preset = library.Resolve(presetName);

            // Round-trip over NetProtocol TypeWeatherMap must preserve bit-identical sampling.
            byte[] wire = NetProtocol.EncodeWeatherMap(preset, 0x19440606CAFEBABEUL);
            Assert.True(NetProtocol.TryDecodeWeatherMap(wire, out NetWeatherMap netMap));
            WeatherPreset decoded = netMap.ToPreset();

            foreach ((string label, double lat, double lon) in cities)
            {
                foreach (double alt in altitudes)
                {
                    WeatherSample a = preset.SampleAt(lat, lon, alt, 18.5, 50.0);
                    WeatherSample b = preset.SampleAt(lat, lon, alt, 18.5, 50.0);
                    WeatherSample c = decoded.SampleAt(lat, lon, alt, 18.5, 50.0);

                    Assert.True(double.IsFinite(a.WindSpeedMs) && a.WindSpeedMs >= 0.0, $"{presetName}@{label}");
                    Assert.True(double.IsFinite(a.WindDirectionDeg), $"{presetName}@{label}");
                    Assert.True(double.IsFinite(a.TurbulenceIntensity) && a.TurbulenceIntensity is >= 0.0 and <= 1.0);
                    Assert.True(a.VisibilityKm is double vis && double.IsFinite(vis) && vis > 0.0);
                    Assert.True(double.IsFinite(a.TemperatureK) && a.TemperatureK > 100.0);
                    Assert.True(double.IsFinite(a.TotalCloudCoverage) && a.TotalCloudCoverage is >= 0.0 and <= 1.0);
                    Assert.True(double.IsFinite(a.PrecipitationIntensity) && a.PrecipitationIntensity is >= 0.0 and <= 1.0);
                    Assert.True(double.IsFinite(a.ThunderstormActivity) && a.ThunderstormActivity is >= 0.0 and <= 1.0);
                    Assert.True(double.IsFinite(a.LightningIntensity) && a.LightningIntensity is >= 0.0 and <= 1.0);

                    Assert.Equal(BitConverter.DoubleToInt64Bits(a.WindVelocityEnu.X), BitConverter.DoubleToInt64Bits(b.WindVelocityEnu.X));
                    Assert.Equal(BitConverter.DoubleToInt64Bits(a.WindVelocityEnu.Y), BitConverter.DoubleToInt64Bits(b.WindVelocityEnu.Y));
                    Assert.Equal(BitConverter.DoubleToInt64Bits(a.VisibilityKm!.Value), BitConverter.DoubleToInt64Bits(b.VisibilityKm!.Value));
                    Assert.Equal(BitConverter.DoubleToInt64Bits(a.WindVelocityEnu.X), BitConverter.DoubleToInt64Bits(c.WindVelocityEnu.X));
                    Assert.Equal(BitConverter.DoubleToInt64Bits(a.WindVelocityEnu.Y), BitConverter.DoubleToInt64Bits(c.WindVelocityEnu.Y));
                    Assert.Equal(BitConverter.DoubleToInt64Bits(a.TotalCloudCoverage), BitConverter.DoubleToInt64Bits(c.TotalCloudCoverage));
                    Assert.Equal(a.PrecipitationKind, c.PrecipitationKind);
                }
            }

            // Zero-allocation verification per curated regional preset.
            double sink = 0.0;
            for (int w = 0; w < 200; w++)
            {
                _ = preset.SampleAt(49.2685, -0.3578, 800.0, w * 0.1, 50.0);
            }
            long allocBytes = AllocationProbe.MinAllocatedBytes(() =>
            {
                for (int i = 0; i < 2_000; i++)
                {
                    WeatherSample s = preset.SampleAt(46.5 + (i % 8) * 0.6, -1.0 + (i % 12) * 1.8, 1_000.0, i * 0.05, 50.0);
                    sink += s.WindSpeedMs + s.TotalCloudCoverage + s.PrecipitationIntensity;
                }
            });
            Assert.Equal(0L, allocBytes);
            Assert.True(double.IsFinite(sink));
        }

        // Characteristic regional contrasts for each curated European scenario:
        WeatherPreset clearSummer = library.Resolve("clear-summer");
        Assert.True(clearSummer.SampleAt(49.27, -0.36, 500.0, 0.0).VisibilityKm!.Value > 50.0);
        Assert.Equal(PrecipitationKind.None, clearSummer.SampleAt(51.51, -0.13, 500.0, 0.0).PrecipitationKind);

        WeatherPreset channelFront = library.Resolve("channel-front");
        WeatherSample cfNormandy = channelFront.SampleAt(49.4, -0.4, 400.0, 10.0);
        WeatherSample cfMed = channelFront.SampleAt(43.3, 5.4, 400.0, 10.0);
        Assert.Equal(PrecipitationKind.Rain, cfNormandy.PrecipitationKind);
        Assert.True(cfNormandy.PrecipitationIntensity > 0.70);
        Assert.True(cfNormandy.TotalCloudCoverage > 0.85);
        Assert.Equal(PrecipitationKind.None, cfMed.PrecipitationKind);
        Assert.True(cfMed.VisibilityKm!.Value > cfNormandy.VisibilityKm!.Value * 5.0);

        WeatherPreset alpineWinter = library.Resolve("alpine-winter-snowstorm");
        WeatherSample awAlps = alpineWinter.SampleAt(46.5, 10.0, 2_200.0, 10.0, 1_500.0);
        WeatherSample awLondon = alpineWinter.SampleAt(51.51, -0.13, 400.0, 10.0, 20.0);
        Assert.Equal(PrecipitationKind.Snow, awAlps.PrecipitationKind);
        Assert.True(awAlps.SnowIntensity > 0.80);
        Assert.True(awAlps.VisibilityKm!.Value < 3.0);
        Assert.Equal(PrecipitationKind.None, awLondon.PrecipitationKind);
        Assert.True(awLondon.VisibilityKm!.Value > 15.0);

        WeatherPreset autumnFog = library.Resolve("autumn-fog-and-squalls");
        Assert.True(autumnFog.SampleAt(50.0, -0.8, 150.0, 5.0).VisibilityKm!.Value < 3.0);
        Assert.True(autumnFog.SampleAt(50.6, 7.2, 150.0, 5.0).VisibilityKm!.Value < 3.0);
        Assert.True(autumnFog.SampleAt(45.1, 10.2, 150.0, 5.0).VisibilityKm!.Value < 3.0);
        Assert.Equal(PrecipitationKind.Rain, autumnFog.SampleAt(54.2, 3.2, 400.0, 5.0).PrecipitationKind);

        WeatherPreset northSeaGale = library.Resolve("north-sea-gale");
        WeatherSample nsgCore = northSeaGale.SampleAt(54.8, 2.8, 500.0, 10.0);
        WeatherSample nsgMed = northSeaGale.SampleAt(42.8, 7.5, 500.0, 10.0);
        Assert.True(nsgCore.WindSpeedMs > 20.0);
        Assert.True(nsgCore.ThunderstormActivity > 0.70);
        Assert.Equal(PrecipitationKind.Rain, nsgCore.PrecipitationKind);
        Assert.True(nsgMed.WindSpeedMs < 4.0);
        Assert.Equal(0.0, nsgMed.ThunderstormActivity);
        Assert.True(nsgMed.VisibilityKm!.Value > 70.0);

        // Calm invariance remains completely untouched.
        WeatherPreset calm = library.Default;
        WeatherSample calmSample = calm.SampleAt(49.2685, -0.3578, 1_000.0, 10.0, 50.0);
        Assert.Equal(Vec3.Zero, calmSample.WindVelocityEnu);
        Assert.Equal(0.0, calmSample.TurbulenceIntensity);
        Assert.Equal(0.0, calmSample.TotalCloudCoverage);
        Assert.Equal(PrecipitationKind.None, calmSample.PrecipitationKind);
        Assert.Equal(80.0, calmSample.VisibilityKm!.Value, 10);
    }
}
