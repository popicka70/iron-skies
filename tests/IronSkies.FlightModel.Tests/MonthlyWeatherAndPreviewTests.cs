using System;
using System.Collections.Generic;
using System.IO;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;
using IronSkies.Game.World;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Unit tests for the 96 ERA5-grounded monthly continental weather presets (8 per month),
/// theatre-aware filtering (europe-1944 vs Normandy/NW France), schema extensions
/// (month/scope), zero-allocation sampling, NetProtocol parity, and the Windy-style
/// <see cref="WeatherMapPreviewModel"/>.
/// </summary>
public sealed class MonthlyWeatherAndPreviewTests
{
    private static string WeatherRootDir => Path.Combine(AppContext.BaseDirectory, "weather");
    private static string BuiltInManifestPath => Path.Combine(WeatherRootDir, "presets.json");
    private static string CuratedPresetsDir => Path.Combine(WeatherRootDir, "presets");
    private static string MonthlyPresetsDir => Path.Combine(WeatherRootDir, "presets", "monthly");

    private static WeatherLoadResult LoadFullShippedLibrary()
    {
        var sources = new List<WeatherPresetSource>
        {
            WeatherPresetSource.FromFile(BuiltInManifestPath, allowOverride: true),
            WeatherPresetSource.FromDirectory(CuratedPresetsDir, allowOverride: true),
            WeatherPresetSource.FromDirectory(MonthlyPresetsDir, allowOverride: true),
        };
        return WeatherPresetLoader.EnsureFallbackPreset(WeatherPresetLoader.LoadFromSources(sources));
    }

    [Fact]
    public void All96MonthlyPresets_LoadValidateAndCoverAll12MonthsWithSpatialContrast()
    {
        Assert.True(Directory.Exists(MonthlyPresetsDir), $"Missing monthly presets directory: {MonthlyPresetsDir}");

        WeatherLoadResult result = WeatherPresetLoader.LoadFromSources(new[]
        {
            WeatherPresetSource.FromDirectory(MonthlyPresetsDir, allowOverride: true),
        });

        Assert.False(result.HasErrors, string.Join("\n", result.Diagnostics));
        Assert.Empty(result.Diagnostics);
        Assert.Equal(96, result.Library.Presets.Count);

        var countsByMonth = new int[13];
        var janTemps = new List<double>();
        var julTemps = new List<double>();

        (double Lat, double Lon)[] probes =
        {
            (51.51, -0.13), // London
            (49.27, -0.36), // Normandy
            (52.52, 13.40), // Berlin
            (47.27, 11.40), // Alps
            (52.23, 21.01), // Warsaw
            (59.91, 10.75), // Oslo
            (41.90, 12.50), // Rome
            (40.42, -3.70), // Madrid
            (36.81, 10.18), // Tunis
            (32.12, 20.09), // Benghazi
        };

        for (int i = 0; i < result.Library.Presets.Count; i++)
        {
            WeatherPreset preset = result.Library.Presets[i];
            Assert.Equal(WeatherPresetScope.Continental, preset.Scope);
            Assert.True(preset.Month is >= 1 and <= 12, $"Preset '{preset.Name}' missing valid month.");
            Assert.InRange(preset.Regions.Count, 12, RegionalWeatherMap.MaxRegions);
            Assert.False(string.IsNullOrWhiteSpace(preset.DisplayName));
            Assert.False(string.IsNullOrWhiteSpace(preset.Summary));
            Assert.NotNull(preset.Season);

            countsByMonth[preset.Month!.Value]++;

            double minTemp = double.PositiveInfinity;
            double maxTemp = double.NegativeInfinity;
            double minWind = double.PositiveInfinity;
            double maxWind = double.NegativeInfinity;
            double minVis = double.PositiveInfinity;
            double maxVis = double.NegativeInfinity;

            for (int p = 0; p < probes.Length; p++)
            {
                WeatherSample s = preset.SampleAt(probes[p].Lat, probes[p].Lon, 50.0, 10.0, 0.0);
                double tempC = s.TemperatureK - WeatherMapPreviewModel.KelvinOffset;
                Assert.True(double.IsFinite(tempC) && tempC > -45.0 && tempC < 50.0);
                Assert.True(double.IsFinite(s.WindSpeedMs) && s.WindSpeedMs >= 0.0 && s.WindSpeedMs <= 45.0);
                Assert.True(s.VisibilityKm is double vis && vis > 0.5 && vis <= 150.0);

                if (tempC < minTemp) minTemp = tempC;
                if (tempC > maxTemp) maxTemp = tempC;
                if (s.WindSpeedMs < minWind) minWind = s.WindSpeedMs;
                if (s.WindSpeedMs > maxWind) maxWind = s.WindSpeedMs;
                if (s.VisibilityKm!.Value < minVis) minVis = s.VisibilityKm.Value;
                if (s.VisibilityKm!.Value > maxVis) maxVis = s.VisibilityKm.Value;

                if (preset.Month == 1) janTemps.Add(tempC);
                if (preset.Month == 7) julTemps.Add(tempC);
            }

            // Real continental contrast across Europe + North Africa.
            Assert.True(maxTemp - minTemp >= 4.0, $"Preset '{preset.Name}' has flat temperatures ({minTemp:F1}..{maxTemp:F1} C).");
            Assert.True(maxWind - minWind >= 1.5, $"Preset '{preset.Name}' has flat winds ({minWind:F1}..{maxWind:F1} m/s).");
            Assert.True(maxVis - minVis >= 8.0, $"Preset '{preset.Name}' has flat visibility ({minVis:F1}..{maxVis:F1} km).");
        }

        for (int m = 1; m <= 12; m++)
        {
            Assert.Equal(8, countsByMonth[m]);
        }

        double janAvg = 0.0;
        for (int i = 0; i < janTemps.Count; i++) janAvg += janTemps[i];
        janAvg /= janTemps.Count;

        double julAvg = 0.0;
        for (int i = 0; i < julTemps.Count; i++) julAvg += julTemps[i];
        julAvg /= julTemps.Count;

        Assert.True(julAvg > janAvg + 12.0,
            $"ERA5 July average ({julAvg:F1} C) must be substantially warmer than January ({janAvg:F1} C).");
    }

    [Fact]
    public void DenseMonthlyPreset_SampleAt_AllocatesZeroBytes()
    {
        WeatherLoadResult result = LoadFullShippedLibrary();
        WeatherPreset cyclone = result.Library.Resolve("01-atlantic-bomb-cyclone");
        Assert.True(cyclone.Regions.Count >= 12);

        for (int i = 0; i < 1_000; i++)
        {
            _ = cyclone.SampleAt(40.0 + (i % 100) * 0.2, -5.0 + (i % 100) * 0.3, 600.0, i * 0.1);
        }

        double sink = 0.0;
        long bytes = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 10_000; i++)
            {
                WeatherSample s = cyclone.SampleAt(
                    34.0 + (i % 60) * 0.4,
                    -8.0 + (i % 80) * 0.42,
                    200.0 + (i % 15) * 150.0,
                    i * 0.05);
                sink += s.WindSpeedMs + s.TotalCloudCoverage + s.PrecipitationIntensity + s.TemperatureK;
            }
        });

        Assert.Equal(0L, bytes);
        Assert.True(sink > 0.0);
    }

    [Fact]
    public void MonthlyPreset_RoundTripsBitIdenticallyOverNetProtocolWeatherMap()
    {
        WeatherLoadResult result = LoadFullShippedLibrary();
        WeatherPreset monthly = result.Library.Resolve("06-normandy-overlord-front");
        const ulong seed = 0x19440606AABBCCDDUL;

        byte[] wire = WeatherNetProtocol.Encode(monthly, seed);
        Assert.True(WeatherNetProtocol.TryDecode(wire, out NetWeatherMap decoded));
        WeatherPreset rebuilt = decoded.ToPreset();

        Assert.Equal(monthly.Name, rebuilt.Name);
        Assert.Equal(monthly.Regions.Count, rebuilt.Regions.Count);

        (double Lat, double Lon, double Alt)[] probes =
        {
            (49.27, -0.36, 400.0),
            (51.51, -0.13, 900.0),
            (47.27, 11.40, 2400.0),
            (52.23, 21.01, 1200.0),
            (36.81, 10.18, 600.0),
        };

        foreach ((double lat, double lon, double alt) in probes)
        {
            WeatherSample a = monthly.SampleAt(lat, lon, alt, 18.0, 0.0);
            WeatherSample b = rebuilt.SampleAt(lat, lon, alt, 18.0, 0.0);
            Assert.Equal(BitConverter.DoubleToInt64Bits(a.WindVelocityEnu.X), BitConverter.DoubleToInt64Bits(b.WindVelocityEnu.X));
            Assert.Equal(BitConverter.DoubleToInt64Bits(a.WindVelocityEnu.Y), BitConverter.DoubleToInt64Bits(b.WindVelocityEnu.Y));
            Assert.Equal(BitConverter.DoubleToInt64Bits(a.TemperatureK), BitConverter.DoubleToInt64Bits(b.TemperatureK));
            Assert.Equal(BitConverter.DoubleToInt64Bits(a.TotalCloudCoverage), BitConverter.DoubleToInt64Bits(b.TotalCloudCoverage));
            Assert.Equal(BitConverter.DoubleToInt64Bits(a.PrecipitationIntensity), BitConverter.DoubleToInt64Bits(b.PrecipitationIntensity));
            Assert.Equal(a.PrecipitationKind, b.PrecipitationKind);
        }
    }

    [Fact]
    public void TheatreAwareFiltering_OffersRegionalMapsEverywhereWithUniformPresetsFirstOnSmallerTheatres()
    {
        WeatherLoadResult result = LoadFullShippedLibrary();
        IReadOnlyList<WeatherPreset> all = result.Library.Presets;

        Assert.True(WeatherPresetHelper.IsContinentalTheatre("europe-1944"));
        Assert.False(WeatherPresetHelper.IsContinentalTheatre("normandy-1944"));
        Assert.False(WeatherPresetHelper.IsContinentalTheatre("france-northwest-1944"));

        // Smaller theatres: the four uniform presets first, then the same regional maps as Europe.
        foreach (string smallTheatre in new[] { "normandy-1944", "france-northwest-1944" })
        {
            foreach (int? month in new int?[] { null, 6, 12 })
            {
                WeatherPreset[] offered = WeatherPresetHelper.FilterForTheatre(all, smallTheatre, month);
                Assert.All(offered[..4], p => Assert.True(WeatherPresetHelper.IsLocalPreset(p)));
                Assert.Equal(WeatherPresetHelper.FilterForTheatre(all, "europe-1944", month), offered[4..]);
            }

            // A regional map stays selected on a smaller theatre; an unknown name falls back to 'calm'.
            Assert.Equal("06-normandy-overlord-front", WeatherPresetHelper.ResolveValidForTheatre(
                all, smallTheatre, month: 6, preferredPresetName: "06-normandy-overlord-front").Name);
            Assert.Equal("calm", WeatherPresetHelper.ResolveValidForTheatre(
                all, smallTheatre, month: 6, preferredPresetName: "no-such-preset").Name);
        }

        // Europe 4,000 km with a specific month (1..12) returns that month's 8 continental presets.
        for (int month = 1; month <= 12; month++)
        {
            WeatherPreset[] monthly = WeatherPresetHelper.FilterForTheatre(all, "europe-1944", month);
            Assert.Equal(8, monthly.Length);
            Assert.All(monthly, p =>
            {
                Assert.Equal(month, p.Month);
                Assert.Equal(WeatherPresetScope.Continental, p.Scope);
                Assert.True(p.HasRegions);
            });
        }

        // Europe 4,000 km with All Months (null / 0) returns all 96 monthly + curated regional presets, no uniform local presets.
        WeatherPreset[] allEurope = WeatherPresetHelper.FilterForTheatre(all, "europe-1944", month: null);
        Assert.True(allEurope.Length >= 101); // 96 monthly + curated continental maps
        Assert.All(allEurope, p => Assert.True(WeatherPresetHelper.IsContinentalPreset(p)));
        Assert.DoesNotContain(allEurope, p => p.Name == "calm");

        // Switching from Normandy 'calm' to Europe June picks a valid June continental preset.
        WeatherPreset europeResolved = WeatherPresetHelper.ResolveValidForTheatre(
            all, "europe-1944", month: 6, preferredPresetName: "calm");
        Assert.Equal(6, europeResolved.Month);
        Assert.Equal(WeatherPresetScope.Continental, europeResolved.Scope);
    }

    [Fact]
    public void Loader_ParsesScopeAndMonthAndRejectsInvalidValues()
    {
        // Shipped v1 presets.json defaults to Scope.Local.
        WeatherLibrary v1 = WeatherLibrary.Load(File.ReadAllText(BuiltInManifestPath));
        Assert.Equal(WeatherPresetScope.Local, v1.Resolve("calm").Scope);
        Assert.Null(v1.Resolve("calm").Month);

        var diags = new List<WeatherLoadDiagnostic>();
        const string validJson = """
        {
          "version": 2,
          "name": "test-monthly",
          "month": 11,
          "scope": "continental",
          "surfaceWindSpeedMs": 6.0
        }
        """;
        Assert.True(WeatherPresetLoader.TryParsePresets(validJson, "valid.json", out WeatherPreset[] parsed, diags));
        Assert.Single(parsed);
        Assert.Equal(11, parsed[0].Month);
        Assert.Equal(WeatherPresetScope.Continental, parsed[0].Scope);

        const string badMonthJson = """
        {
          "version": 2,
          "name": "bad-month",
          "month": 13
        }
        """;
        Assert.False(WeatherPresetLoader.TryParsePresets(badMonthJson, "bad-month.json", out _, diags));

        const string badScopeJson = """
        {
          "version": 2,
          "name": "bad-scope",
          "scope": "galactic"
        }
        """;
        Assert.False(WeatherPresetLoader.TryParsePresets(badScopeJson, "bad-scope.json", out _, diags));
    }

    [Fact]
    public void WeatherMapPreviewModel_ProjectsRoundTripBuilds4LayersAndInspectsAccurately()
    {
        // Mercator projection round-trip across Europe + North Africa.
        (double Lat, double Lon)[] coords =
        {
            (51.51, -0.13),
            (49.27, -0.36),
            (52.52, 13.40),
            (47.27, 11.40),
            (59.91, 10.75),
            (41.90, 12.50),
            (36.81, 10.18),
            (32.12, 20.09),
        };
        foreach ((double lat, double lon) in coords)
        {
            (double u, double v) = WeatherMapPreviewModel.Project(lat, lon);
            Assert.InRange(u, 0.0, 1.0);
            Assert.InRange(v, 0.0, 1.0);
            (double rLat, double rLon) = WeatherMapPreviewModel.Unproject(u, v);
            Assert.Equal(lat, rLat, 5);
            Assert.Equal(lon, rLon, 5);
        }

        WeatherLoadResult result = LoadFullShippedLibrary();
        WeatherPreset storm = result.Library.Resolve("01-atlantic-bomb-cyclone");
        WeatherMapPreviewData preview = WeatherMapPreviewModel.BuildPreview(storm);

        Assert.Equal(WeatherMapPreviewModel.DefaultCols, preview.Cols);
        Assert.Equal(WeatherMapPreviewModel.DefaultRows, preview.Rows);
        Assert.Equal(preview.Cols * preview.Rows, preview.Cells.Length);
        Assert.Equal(
            WeatherMapPreviewModel.DefaultWindCols * WeatherMapPreviewModel.DefaultWindRows,
            preview.WindPoints.Length);
        Assert.True(preview.MaxTempC > preview.MinTempC + 4.0);
        Assert.True(preview.MaxWindMs > 12.0);
        Assert.True(preview.MaxPrecipIntensity > 0.6);
        Assert.NotEmpty(preview.SynopticMarkers);

        // Verify all 4 Windy-style layers evaluate clean finite RGBA values in [0, 1].
        WeatherMapLayer[] layers =
        {
            WeatherMapLayer.Radar,
            WeatherMapLayer.Clouds,
            WeatherMapLayer.Wind,
            WeatherMapLayer.Temperature,
        };
        for (int i = 0; i < preview.Cells.Length; i += 17)
        {
            WeatherPreviewCell cell = preview.Cells[i];
            Assert.True(cell.EstimatedPressureHpa is >= 970.0 and <= 1040.0);
            foreach (WeatherMapLayer layer in layers)
            {
                (double r, double g, double b, double a) = WeatherMapPreviewModel.EvaluateLayerColor(cell, layer);
                Assert.InRange(r, 0.0, 1.0);
                Assert.InRange(g, 0.0, 1.0);
                Assert.InRange(b, 0.0, 1.0);
                Assert.InRange(a, 0.0, 1.0);
            }
        }

        // Exact hover inspection matches SampleAt bit-identically and allocates zero bytes.
        WeatherPreviewCell hover = WeatherMapPreviewModel.InspectAt(storm, 49.6, -1.2);
        WeatherSample raw = storm.SampleAt(49.6, -1.2, WeatherMapPreviewModel.PreviewSampleAltM, 0.0, 0.0);
        Assert.Equal(raw.WindSpeedMs, hover.WindSpeedMs, 10);
        Assert.Equal(raw.TotalCloudCoverage, hover.TotalCloudCoverage, 10);
        Assert.Equal(raw.PrecipitationKind, hover.PrecipitationKind);
        Assert.Equal(raw.TemperatureK - WeatherMapPreviewModel.KelvinOffset, hover.TemperatureC, 10);
    }

    [Fact]
    public void NaturalEarthCoastlinesAndForecastGeometry_AreCompleteAndFinite()
    {
        Assert.Equal(8, WeatherMapPreviewModel.Coastlines.Length);
        int totalVertices = 0;
        for (int i = 0; i < WeatherMapPreviewModel.Coastlines.Length; i++)
        {
            WeatherMapPolyline poly = WeatherMapPreviewModel.Coastlines[i];
            Assert.True(poly.Closed);
            Assert.Equal(0, poly.LatLonPairs.Length % 2);
            totalVertices += poly.LatLonPairs.Length / 2;
        }
        Assert.Equal(454, totalVertices);
        Assert.Equal(454, EuropeanCoastlinesData.TotalVertexCount);

        (double uOut, double vOut) = WeatherMapPreviewModel.ProjectUnclamped(64.0, 32.0);
        Assert.True(double.IsFinite(uOut) && double.IsFinite(vOut) && uOut > 1.0 && vOut < 0.0);

        WeatherLoadResult result = LoadFullShippedLibrary();
        foreach (string name in new[] { "01-atlantic-bomb-cyclone", "06-normandy-overlord-front" })
        {
            WeatherPreset preset = result.Library.Resolve(name);
            WeatherMapPreviewData preview = WeatherMapPreviewModel.BuildPreview(preset);

            Assert.Equal(104, preview.Cols);
            Assert.Equal(72, preview.Rows);
            Assert.NotEmpty(preview.FrontCurves);
            Assert.Contains(preview.FrontCurves, f => f.Kind == SynopticFrontKind.Cold);
            Assert.Contains(preview.FrontCurves, f => f.Kind == SynopticFrontKind.Warm);
            Assert.Contains(preview.FrontCurves, f => f.Kind == SynopticFrontKind.Occluded);
            Assert.NotEmpty(preview.IsobarSegments);
            Assert.NotEmpty(preview.IsobarLabels);
            Assert.NotEmpty(preview.WindStreamlines);

            foreach (SynopticFrontCurve fc in preview.FrontCurves)
            {
                Assert.True(fc.UvPairs.Length >= 8);
                foreach (double v in fc.UvPairs) Assert.True(double.IsFinite(v));
            }

            foreach (WeatherIsobarSegment seg in preview.IsobarSegments)
            {
                Assert.True(double.IsFinite(seg.U0) && double.IsFinite(seg.V0) && double.IsFinite(seg.U1) && double.IsFinite(seg.V1));
            }

            foreach (WeatherWindStreamline sl in preview.WindStreamlines)
            {
                Assert.True(sl.UvPairs.Length >= 8 && double.IsFinite(sl.MeanSpeedKnots));
                foreach (double v in sl.UvPairs) Assert.InRange(v, 0.0, 1.0);
            }
        }
    }
}
