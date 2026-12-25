using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Mission;
using IronSkies.FlightModel.Net;
using IronSkies.Game.World;
using Xunit;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Unit tests for semi-dynamic weather generation anchored to predefined presets
/// (<see cref="PresetWeatherCode"/>, <see cref="PresetWeatherGenerator"/>,
/// <see cref="RegionalWeatherDynamics"/>, and <see cref="WeatherNetProtocol"/> v9; spec 0117).
/// </summary>
public sealed class PresetWeatherGeneratorTests
{
    private static readonly CloudTypeCatalog Catalog =
        CloudTypeCatalog.LoadFromFile(Path.Combine(ShippedWeather.Root, "catalog", "cloud-types.json"));

    private static readonly WeatherLibrary AllPresets = ShippedWeather.LoadAll().Library;

    private static void FlatMap(double eastM, double northM, out double latDeg, out double lonDeg)
    {
        latDeg = 49.27 + northM / 111_194.9266;
        lonDeg = -0.36 + eastM / (111_194.9266 * System.Math.Cos(49.27 * System.Math.PI / 180.0));
    }

    [Fact]
    public void PresetWeatherCode_ParsesAndFormatsCleanlyAndRejectsInvalidInputs()
    {
        Assert.True(PresetWeatherCode.IsCode("preset:06-normandy-overlord-front:seed=48291"));
        Assert.True(PresetWeatherCode.TryParse("preset:06-normandy-overlord-front:seed=48291", out PresetWeatherCode code));
        Assert.Equal("06-normandy-overlord-front", code.PresetId);
        Assert.Equal(48_291UL, code.Seed);
        Assert.False(code.Constant);
        Assert.Equal("preset:06-normandy-overlord-front:seed=48291", code.ToString());

        Assert.True(PresetWeatherCode.TryParse("preset:calm:seed=7:constant", out PresetWeatherCode constant));
        Assert.Equal("calm", constant.PresetId);
        Assert.Equal(7UL, constant.Seed);
        Assert.True(constant.Constant);
        Assert.Equal("preset:calm:seed=7:constant", constant.ToString());

        Assert.True(PresetWeatherCode.TryParse("preset:breezy", out PresetWeatherCode minimal));
        Assert.Equal("breezy", minimal.PresetId);
        Assert.Equal(1UL, minimal.Seed);
        Assert.False(minimal.Constant);

        Assert.False(PresetWeatherCode.TryParse(null, out _));
        Assert.False(PresetWeatherCode.TryParse("", out _));
        Assert.False(PresetWeatherCode.TryParse("06-normandy-overlord-front", out _));
        Assert.False(PresetWeatherCode.TryParse("situation:typical:seed=1", out _));
        Assert.False(PresetWeatherCode.TryParse("preset:", out _));
        Assert.False(PresetWeatherCode.TryParse("preset:bad id:seed=1", out _));
        Assert.False(PresetWeatherCode.TryParse("preset:calm:seed=-5", out _));
        Assert.False(PresetWeatherCode.TryParse("preset:calm:unknown=1", out _));
    }

    [Theory]
    [InlineData("01-atlantic-bomb-cyclone")]
    [InlineData("06-normandy-overlord-front")]
    [InlineData("06-pyrenees-alps-mountain-waves")]
    [InlineData("07-saharan-dust-alpine-clear")]
    [InlineData("12-alpine-christmas-blizzard")]
    [InlineData("channel-front")]
    public void RegionalSemiDynamic_IsDeterministicAndDiverseAcrossSeeds(string presetId)
    {
        WeatherPreset basePreset = AllPresets.Resolve(presetId);
        var codeA = new PresetWeatherCode(presetId, 10_421UL, Constant: false);
        var codeB = new PresetWeatherCode(presetId, 88_903UL, Constant: false);

        WeatherPreset a1 = PresetWeatherGenerator.Generate(basePreset, codeA, startUtcHours: 9.0);
        WeatherPreset a2 = PresetWeatherGenerator.Generate(basePreset, codeA, startUtcHours: 9.0);
        WeatherPreset b = PresetWeatherGenerator.Generate(basePreset, codeB, startUtcHours: 9.0);

        Assert.Equal(codeA.ToString(), a1.Name);
        Assert.Equal(basePreset.Month, a1.Month);
        Assert.Equal(basePreset.Scope, a1.Scope);
        Assert.Equal(basePreset.Season, a1.Season);
        Assert.True(a1.Dynamics.IsActive);
        Assert.True(a1.Varies);
        Assert.True(a1.Regions.Count >= basePreset.Regions.Count);
        Assert.True(a1.Regions.Count <= RegionalWeatherMap.MaxRegions);

        ulong seedA = PresetWeatherGenerator.CloudSeed(codeA);
        byte[] wireA1 = WeatherNetProtocol.Encode(a1, seedA);
        byte[] wireA2 = WeatherNetProtocol.Encode(a2, seedA);
        byte[] wireB = WeatherNetProtocol.Encode(b, PresetWeatherGenerator.CloudSeed(codeB));

        Assert.Equal(wireA1, wireA2);
        Assert.NotEqual(wireA1, wireB);
        Assert.True(wireA1.Length < WeatherNetProtocol.MaxMessageBytes, $"{presetId}: {wireA1.Length} bytes");

        // Verify different seeds produce measurable variation across Europe without breaking bounds.
        (double Lat, double Lon)[] probes =
        [
            (49.27, -0.36),
            (51.51, -0.13),
            (47.27, 11.40),
            (52.52, 13.40),
            (41.90, 12.50),
        ];

        double totalDiff = 0.0;
        foreach ((double lat, double lon) in probes)
        {
            WeatherSample sa = a1.SampleAt(lat, lon, 600.0, 3_600.0);
            WeatherSample sb = b.SampleAt(lat, lon, 600.0, 3_600.0);
            Assert.True(double.IsFinite(sa.WindSpeedMs) && sa.WindSpeedMs is >= 0.0 and <= 45.0);
            Assert.True(double.IsFinite(sa.TemperatureK) && sa.TemperatureK is > 210.0 and < 330.0);
            totalDiff += (sa.WindVelocityEnu - sb.WindVelocityEnu).Length
                + System.Math.Abs(sa.TemperatureK - sb.TemperatureK)
                + System.Math.Abs(sa.TotalCloudCoverage - sb.TotalCloudCoverage) * 10.0;
        }

        Assert.True(totalDiff > 2.0, $"Seeds produced near-identical weather for {presetId} (diff={totalDiff:F3})");
    }

    [Fact]
    public void AllShippedPresets_GenerateValidSemiDynamicAndRoundTripOverV9Wire()
    {
        Assert.True(AllPresets.Presets.Count >= 107);
        int checkedCount = 0;

        for (int i = 0; i < AllPresets.Presets.Count; i++)
        {
            WeatherPreset basePreset = AllPresets.Presets[i];
            ulong seed = (ulong)(1_000 + i * 37);

            foreach (bool constant in new[] { false, true })
            {
                var code = new PresetWeatherCode(basePreset.Name, seed, constant);
                WeatherPreset generated = PresetWeatherGenerator.Generate(basePreset, code, startUtcHours: 8.5);
                ulong cloudSeed = PresetWeatherGenerator.CloudSeed(code);

                byte[] wire = WeatherNetProtocol.Encode(generated, cloudSeed, serverTimeSec: 1_800.0);
                Assert.InRange(wire.Length, 100, WeatherNetProtocol.MaxMessageBytes);
                Assert.True(WeatherNetProtocol.TryDecode(wire, out NetWeatherMap decoded), basePreset.Name);
                Assert.Equal(generated.Dynamics, decoded.Preset.Dynamics);
                Assert.Equal(wire, WeatherNetProtocol.Encode(decoded.Preset, cloudSeed, serverTimeSec: 1_800.0));

                foreach (double t in new[] { 0.0, 7_200.0 })
                {
                    WeatherSample s1 = generated.SampleAt(49.27, -0.36, 900.0, t);
                    WeatherSample s2 = decoded.Preset.SampleAt(49.27, -0.36, 900.0, t);
                    Assert.Equal(s1, s2);
                }
            }

            checkedCount++;
        }

        Assert.Equal(AllPresets.Presets.Count, checkedCount);
    }

    [Fact]
    public void RegionalSemiDynamic_EvolvesSmoothlyAndDriftsSynopticFeaturesOnMapPreview()
    {
        WeatherPreset basePreset = AllPresets.Resolve("06-normandy-overlord-front");
        WeatherPreset dynamicPreset = PresetWeatherGenerator.Generate(
            basePreset, new PresetWeatherCode(basePreset.Name, 4_242UL, Constant: false), startUtcHours: 7.0);

        // Step every 30s over 8 hours: no abrupt jumps in any weather field.
        WeatherSample before = dynamicPreset.SampleAt(49.27, -0.36, 800.0, 0.0);
        double maxWindDelta = 0.0;
        double maxCoverDelta = 0.0;
        for (double t = 30.0; t <= 8.0 * 3_600.0; t += 30.0)
        {
            WeatherSample now = dynamicPreset.SampleAt(49.27, -0.36, 800.0, t);
            double windDelta = (now.WindVelocityEnu - before.WindVelocityEnu).Length;
            double coverDelta = System.Math.Abs(now.TotalCloudCoverage - before.TotalCloudCoverage);
            Assert.InRange(windDelta, 0.0, 0.45);
            Assert.InRange(coverDelta, 0.0, 0.03);
            Assert.InRange(System.Math.Abs(now.PrecipitationIntensity - before.PrecipitationIntensity), 0.0, 0.03);
            Assert.InRange(System.Math.Abs(now.TemperatureK - before.TemperatureK), 0.0, 0.15);
            if (before.VisibilityKm is double v0 && now.VisibilityKm is double v1)
            {
                Assert.InRange(v1 / v0, 0.94, 1.06);
            }

            maxWindDelta = System.Math.Max(maxWindDelta, windDelta);
            maxCoverDelta = System.Math.Max(maxCoverDelta, coverDelta);
            before = now;
        }

        // Synoptic markers and fronts move noticeably between 0h and +4h on the weather map preview.
        WeatherMapPreviewData t0 = WeatherMapPreviewModel.BuildPreview(dynamicPreset, simTimeSec: 0.0);
        WeatherMapPreviewData t4 = WeatherMapPreviewModel.BuildPreview(dynamicPreset, simTimeSec: 4.0 * 3_600.0);
        Assert.NotEmpty(t0.SynopticMarkers);
        Assert.Equal(t0.SynopticMarkers.Length, t4.SynopticMarkers.Length);

        double maxMarkerMoveKm = 0.0;
        for (int i = 0; i < t0.SynopticMarkers.Length; i++)
        {
            double distKm = RegionalWeatherMap.GreatCircleDistanceKm(
                t0.SynopticMarkers[i].LatDeg, t0.SynopticMarkers[i].LonDeg,
                t4.SynopticMarkers[i].LatDeg, t4.SynopticMarkers[i].LonDeg);
            maxMarkerMoveKm = System.Math.Max(maxMarkerMoveKm, distKm);
        }

        Assert.True(maxMarkerMoveKm > 30.0, $"Expected synoptic drift > 30 km over 4h, got {maxMarkerMoveKm:F1} km");
    }

    [Fact]
    public void MorningFogPreset_LiftsAndWarmsUnderMorningSolarDiurnalHeating()
    {
        WeatherPreset fogBase = AllPresets.Resolve("01-channel-winter-fog-stratus");
        WeatherPreset evolving = PresetWeatherGenerator.Generate(
            fogBase, new PresetWeatherCode(fogBase.Name, 314UL, Constant: false), startUtcHours: 6.0);

        // Find the foggiest probe in the preset at t = 0 and verify it warms and clears by midday (+5h).
        (double Lat, double Lon)[] probes =
        [
            (49.27, -0.36),
            (50.85, 1.50),
            (51.51, -0.13),
            (48.86, 2.35),
            (45.46, 9.19),
            (50.08, 8.24),
        ];

        (double Lat, double Lon) best = probes[0];
        double lowestVis = double.PositiveInfinity;
        foreach ((double lat, double lon) in probes)
        {
            WeatherSample s0 = evolving.SampleAt(lat, lon, 80.0, 0.0);
            if (s0.VisibilityKm is double v && v < lowestVis)
            {
                lowestVis = v;
                best = (lat, lon);
            }
        }

        Assert.True(lowestVis < 10.0, $"Expected foggy probe < 10 km, got {lowestVis:F1} km");
        WeatherSample dawn = evolving.SampleAt(best.Lat, best.Lon, 80.0, 0.0);
        WeatherSample midday = evolving.SampleAt(best.Lat, best.Lon, 80.0, 5.0 * 3_600.0);
        Assert.True(midday.TemperatureK > dawn.TemperatureK + 0.5,
            $"Expected warming from dawn ({dawn.TemperatureK - 273.15:F1} C) to midday ({midday.TemperatureK - 273.15:F1} C)");
        Assert.True((midday.VisibilityKm ?? 80.0) > (dawn.VisibilityKm ?? 0.0) * 1.15,
            $"Expected visibility lift from {dawn.VisibilityKm:F2} km to {midday.VisibilityKm:F2} km");
    }

    [Fact]
    public void ConstantModeMatchesEvolvingAtT0_AndSnapshotFreezesDynamicWeather()
    {
        WeatherPreset basePreset = AllPresets.Resolve("06-normandy-overlord-front");
        var code = new PresetWeatherCode(basePreset.Name, 5_555UL, Constant: false);

        WeatherPreset evolving = PresetWeatherGenerator.Generate(basePreset, code, startUtcHours: 10.0);
        WeatherPreset constant = PresetWeatherGenerator.Generate(basePreset, code with { Constant = true }, startUtcHours: 10.0);

        Assert.True(evolving.Dynamics.IsActive);
        Assert.False(constant.Dynamics.IsActive);
        Assert.Equal(evolving.SampleAt(49.27, -0.36, 700.0, 0.0), constant.SampleAt(49.27, -0.36, 700.0, 0.0));

        WeatherSample c0 = constant.SampleAt(49.27, -0.36, 700.0, 0.0);
        WeatherSample c4 = constant.SampleAt(49.27, -0.36, 700.0, 14_400.0);
        Assert.Equal(c0.TemperatureK, c4.TemperatureK);
        Assert.Equal(c0.VisibilityKm, c4.VisibilityKm);
        Assert.Equal(constant.SamplePressureHpa(49.27, -0.36, 0.0), constant.SamplePressureHpa(49.27, -0.36, 14_400.0));

        WeatherMapPreviewData cm0 = WeatherMapPreviewModel.BuildPreview(constant, simTimeSec: 0.0);
        WeatherMapPreviewData cm4 = WeatherMapPreviewModel.BuildPreview(constant, simTimeSec: 14_400.0);
        for (int i = 0; i < cm0.SynopticMarkers.Length; i++)
        {
            Assert.Equal(cm0.SynopticMarkers[i].LatDeg, cm4.SynopticMarkers[i].LatDeg);
            Assert.Equal(cm0.SynopticMarkers[i].LonDeg, cm4.SynopticMarkers[i].LonDeg);
        }

        WeatherSample e0 = evolving.SampleAt(49.27, -0.36, 700.0, 0.0);
        WeatherSample e4 = evolving.SampleAt(49.27, -0.36, 700.0, 14_400.0);
        Assert.NotEqual(e0.TemperatureK, e4.TemperatureK);
        Assert.NotEqual(evolving.SamplePressureHpa(49.27, -0.36, 0.0), evolving.SamplePressureHpa(49.27, -0.36, 14_400.0));

        WeatherPreset frozen = PresetWeatherGenerator.SnapshotAt(evolving, 7_200.0, 49.27, -0.36);
        Assert.False(frozen.Dynamics.IsActive);
        WeatherSample f0 = frozen.SampleAt(49.27, -0.36, 700.0, 0.0);
        WeatherSample f3 = frozen.SampleAt(49.27, -0.36, 700.0, 10_000.0);
        Assert.Equal(f0.TemperatureK, f3.TemperatureK);
        Assert.Equal(f0.VisibilityKm, f3.VisibilityKm);
        Assert.NotEqual(e0.TemperatureK, f0.TemperatureK);
    }

    [Theory]
    [InlineData("calm")]
    [InlineData("breezy")]
    [InlineData("gusty")]
    [InlineData("stormy")]
    public void UniformSemiDynamic_CreatesSmoothTimelineAndSupportsConstantMode(string presetId)
    {
        WeatherPreset basePreset = AllPresets.Resolve(presetId);
        var code = new PresetWeatherCode(presetId, 2_026UL, Constant: false);

        WeatherPreset evolving = PresetWeatherGenerator.Generate(basePreset, code, startUtcHours: 9.0, refLatDeg: 49.27, refLonDeg: -0.36);
        WeatherPreset constant = PresetWeatherGenerator.Generate(basePreset, code with { Constant = true }, startUtcHours: 9.0, refLatDeg: 49.27, refLonDeg: -0.36);

        Assert.NotNull(evolving.Timeline);
        Assert.Equal(5, evolving.Timeline!.Keys.Count);
        Assert.True(evolving.Varies);
        Assert.Null(constant.Timeline);
        Assert.False(constant.Dynamics.IsActive);
        Assert.Equal(constant.SampleAt(49.27, -0.36, 600.0, 0.0), constant.SampleAt(49.27, -0.36, 600.0, 10_800.0));

        WeatherSample before = evolving.SampleAt(49.27, -0.36, 600.0, 0.0);
        for (double t = 60.0; t <= 8.0 * 3_600.0; t += 60.0)
        {
            WeatherSample now = evolving.SampleAt(49.27, -0.36, 600.0, t);
            Assert.InRange(System.Math.Abs(now.TotalCloudCoverage - before.TotalCloudCoverage), 0.0, 0.05);
            Assert.InRange((now.WindVelocityEnu - before.WindVelocityEnu).Length, 0.0, 0.8);
            before = now;
        }

        WeatherPreset frozen = PresetWeatherGenerator.SnapshotAt(evolving, 5_400.0, 49.27, -0.36);
        Assert.Null(frozen.Timeline);
        Assert.Equal(frozen.SampleAt(49.27, -0.36, 600.0, 0.0), frozen.SampleAt(49.27, -0.36, 600.0, 9_000.0));
    }

    [Fact]
    public void RegionalSemiDynamic_SampleAtAndCloudFieldModel_AllocateZeroBytes()
    {
        WeatherPreset basePreset = AllPresets.Resolve("06-normandy-overlord-front");
        WeatherPreset preset = PresetWeatherGenerator.Generate(
            basePreset, new PresetWeatherCode(basePreset.Name, 9_999UL, Constant: false), startUtcHours: 10.0);
        var field = new CloudFieldModel(preset, Catalog, 42UL, FlatMap);
        Span<CloudColumnLayer> column = stackalloc CloudColumnLayer[CloudFieldModel.MaxColumnLayers];
        Span<StormCell> storms = stackalloc StormCell[8];

        // Warm up JIT / caches.
        for (int i = 0; i < 64; i++)
        {
            _ = preset.SampleAt(49.27, -0.36, 900.0, 1_800.0 + i * 10.0);
            _ = field.SampleColumn(i * 400.0, i * 300.0, 3_600.0, column);
            _ = field.ExtinctionAt(new Vec3(i * 400.0, i * 300.0, 1_400.0), 3_600.0);
            _ = field.StormCellsNear(new Vec3(0.0, 0.0, 0.0), 40_000.0, 3_600.0, storms);
        }

        double sink = 0.0;
        long sampleBytes = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 4_000; i++)
            {
                WeatherSample s = preset.SampleAt(
                    45.0 + (i % 40) * 0.25,
                    -2.0 + (i % 50) * 0.30,
                    600.0 + (i % 10) * 200.0,
                    3_600.0 + i * 0.25);
                sink += s.WindSpeedMs + s.TotalCloudCoverage + s.TemperatureK;
            }
        });

        long cloudBytes = AllocationProbe.MinAllocatedBytes(() =>
        {
            Span<CloudColumnLayer> col = stackalloc CloudColumnLayer[CloudFieldModel.MaxColumnLayers];
            Span<StormCell> st = stackalloc StormCell[8];
            for (int i = 0; i < 200; i++)
            {
                int n = field.SampleColumn(i * 350.0, i * 250.0, 5_400.0 + i, col);
                sink += n + field.ExtinctionAt(new Vec3(i * 350.0, i * 250.0, 1_500.0), 5_400.0 + i);
                sink += field.OpticalDepth(new Vec3(0.0, 0.0, 500.0), new Vec3(4_000.0, 2_000.0, 2_500.0), 5_400.0 + i);
                sink += field.StormCellsNear(new Vec3(0.0, 0.0, 0.0), 40_000.0, 5_400.0 + i, st);
            }
        });

        Assert.Equal(0L, sampleBytes);
        Assert.Equal(0L, cloudBytes);
        Assert.True(sink > 0.0);
    }

    [Fact]
    public void WeatherPresetHelper_ApplyOverridesPreservesRegionalDynamics()
    {
        WeatherPreset basePreset = AllPresets.Resolve("06-normandy-overlord-front");
        WeatherPreset evolving = PresetWeatherGenerator.Generate(
            basePreset, new PresetWeatherCode(basePreset.Name, 777UL, Constant: false), startUtcHours: 11.0);
        Assert.True(evolving.Dynamics.IsActive);

        WeatherPreset overridden = WeatherPresetHelper.ApplyOverrides(
            evolving, windSpeedMs: 12.0, windDirectionDeg: 270.0, turbulence: null, visibilityKm: null);
        Assert.Equal(evolving.Dynamics, overridden.Dynamics);
    }

    [Fact]
    public void ScriptedMissionCatalog_AcceptsValidSemiDynamicPresetCodeAndRejectsUnknown()
    {
        var validWeather = AllPresets.Presets.Select(p => p.Name).ToArray();
        var mission = new ScriptedMissionDefinition
        {
            Id = "semi-dyn-test",
            Title = "Semi-Dynamic Test",
            Theatre = "europe-1944",
            Aircraft = "spitfire-mk9",
            Weather = "preset:06-normandy-overlord-front:seed=42",
            SpawnLat = 49.27,
            SpawnLon = -0.36,
            AltitudeM = 1200.0,
            HeadingDeg = 90.0,
            Briefing = "Test semi-dynamic weather sortie.",
            Objectives = [ScriptedObjectiveKind.AirCombat],
        };

        MissionValidationResult ok = ScriptedMissionCatalog.Validate(mission, validWeatherIds: validWeather);
        Assert.True(ok.IsValid, string.Join("; ", ok.Errors));

        mission.Weather = "preset:no-such-preset:seed=42";
        MissionValidationResult bad = ScriptedMissionCatalog.Validate(mission, validWeatherIds: validWeather);
        Assert.False(bad.IsValid);
    }
}
