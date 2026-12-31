using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text.Json;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Tests;

internal static class ShippedWeather
{
    public static readonly string Root = Path.Combine(AppContext.BaseDirectory, "weather");

    public static IEnumerable<string> Files() =>
        Directory.GetFiles(Path.Combine(Root, "presets"), "*.json", SearchOption.AllDirectories)
            .Append(Path.Combine(Root, "presets.json"))
            .OrderBy(f => f, StringComparer.Ordinal);

    public static WeatherLoadResult LoadAll() =>
        WeatherPresetLoader.LoadFromSources(Files().Select(f => WeatherPresetSource.FromFile(f, true)));
}

/// <summary>Spec 0082 step 6: cloud detail and profile in preset files, and unchanged old files.</summary>
public class WeatherSchemaVersion3Tests
{
    private const string Layer = "\"baseMslM\": 1000, \"topMslM\": 2000, \"coverage\": 0.5";

    private const string Level0 =
        "{\"heightMslM\": 0, \"temperatureC\": 12, \"humidityPercent\": 80, \"windSpeedMs\": 10, \"windDirectionDeg\": 350}";

    private const string Level1 =
        "{\"heightMslM\": 2000, \"temperatureC\": -2, \"humidityPercent\": 40, \"windSpeedMs\": 10, \"windDirectionDeg\": 10}";

    [Fact]
    public void Shipped_files_load_with_exactly_the_layers_they_contain()
    {
        int files = 0;
        int layers = 0;
        foreach (string file in ShippedWeather.Files())
        {
            WeatherLoadResult result = WeatherPresetLoader.LoadFromSources([WeatherPresetSource.FromFile(file)]);
            Assert.Empty(result.Diagnostics);
            using JsonDocument doc = JsonDocument.Parse(File.ReadAllText(file));
            JsonElement[] presets = doc.RootElement.TryGetProperty("presets", out JsonElement list)
                ? list.EnumerateArray().ToArray()
                : [doc.RootElement];
            foreach (JsonElement json in presets)
            {
                WeatherPreset preset = result.Library.Resolve(json.GetProperty("name").GetString()!);
                Assert.Null(preset.Profile);
                layers += AssertLayers(json, preset.CloudLayers, preset.CloudLayers);
                if (json.TryGetProperty("regions", out JsonElement regions))
                {
                    Assert.Equal(regions.GetArrayLength(), preset.Regions.Count);
                    int r = 0;
                    foreach (JsonElement region in regions.EnumerateArray())
                    {
                        Assert.Null(preset.Regions[r].Profile);
                        layers += AssertLayers(region, preset.Regions[r++].CloudLayers, preset.CloudLayers);
                    }
                }
            }

            files++;
        }

        Assert.Equal(106, files); // 105 preset files (9 curated incl. 2 Solomons + 96 monthly) and the manifest.
        Assert.True(layers > 500, $"Only {layers} layers compared.");
    }

    private static int AssertLayers(
        JsonElement owner, IReadOnlyList<CloudLayerSpec> loaded, IReadOnlyList<CloudLayerSpec> inherited)
    {
        if (!owner.TryGetProperty("cloudLayers", out JsonElement json))
        {
            Assert.Equal(inherited, loaded);
            return 0;
        }

        Assert.Equal(json.GetArrayLength(), loaded.Count);
        int i = 0;
        foreach (JsonElement layer in json.EnumerateArray())
        {
            CloudType? explicitType = null;
            if (layer.TryGetProperty("type", out JsonElement typeEl))
            {
                Assert.True(CloudTypes.TryParse(typeEl.GetString()!, out CloudType parsed));
                explicitType = parsed;
            }

            double? density = layer.TryGetProperty("density", out JsonElement dEl) ? dEl.GetDouble() : null;
            double? baseVar = layer.TryGetProperty("baseVariationM", out JsonElement bvEl) ? bvEl.GetDouble() : null;
            double? topVar = layer.TryGetProperty("topVariationM", out JsonElement tvEl) ? tvEl.GetDouble() : null;
            double? cellKm = layer.TryGetProperty("cellSizeKm", out JsonElement csEl) ? csEl.GetDouble() : null;
            double? alignDeg = layer.TryGetProperty("alignmentDeg", out JsonElement alEl) ? alEl.GetDouble() : null;

            CloudLayerDetail? detail = explicitType is not null || density is not null
                || baseVar is not null || topVar is not null || cellKm is not null || alignDeg is not null
                ? new CloudLayerDetail(explicitType, density, baseVar, topVar, cellKm, alignDeg)
                : null;
            bool isStorm = explicitType is { } t
                ? CloudTypes.IsStorm(t)
                : layer.TryGetProperty("isStormCell", out JsonElement storm) && storm.GetBoolean();

            var expected = new CloudLayerSpec(
                layer.GetProperty("baseMslM").GetDouble(),
                layer.GetProperty("topMslM").GetDouble(),
                layer.GetProperty("coverage").GetDouble(),
                isStorm,
                detail);
            Assert.Equal(expected, loaded[i++]);
        }

        return loaded.Count;
    }

    [Fact]
    public void Version_3_layer_fields_are_read()
    {
        WeatherPreset preset = LoadOne(Preset(3, $$"""
            "cloudLayers": [
              { {{Layer}}, "type": "Cumulus-Streets", "density": 0.8, "baseVariationM": 40,
                "topVariationM": 300, "cellSizeKm": 6, "alignmentDeg": 240 },
              { {{Layer}} },
              { {{Layer}}, "type": "cumulonimbus" }
            ]
            """));
        Assert.Equal(
            new CloudLayerDetail(CloudType.CumulusStreets, 0.8, 40.0, 300.0, 6.0, 240.0),
            preset.CloudLayers[0].Detail);
        Assert.False(preset.CloudLayers[0].IsStormCell);
        Assert.Null(preset.CloudLayers[1].Detail);
        Assert.True(preset.CloudLayers[2].IsStormCell);
    }

    [Theory]
    [InlineData("\"type\": \"cotton\"", "unknown cloud type 'cotton'")]
    [InlineData("\"density\": 0", "density")]
    [InlineData("\"density\": 3.5", "density")]
    [InlineData("\"baseVariationM\": -1", "baseVariationM")]
    [InlineData("\"topVariationM\": 9000", "topVariationM")]
    [InlineData("\"cellSizeKm\": 0", "cellSizeKm")]
    [InlineData("\"alignmentDeg\": 361", "alignmentDeg")]
    [InlineData("\"type\": \"stratus\", \"isStormCell\": true", "contradicts")]
    [InlineData("\"type\": \"cumulonimbus\", \"isStormCell\": false", "contradicts")]
    public void Bad_layer_values_are_reported(string field, string expected) =>
        AssertError(Preset(3, $"\"cloudLayers\": [{{ {Layer}, {field} }}]"), expected);

    [Theory]
    [InlineData(1)]
    [InlineData(2)]
    public void Older_versions_ignore_the_new_fields_with_a_warning(int version)
    {
        string body = $"\"cloudLayers\": [{{ {Layer}, \"type\": \"cumulonimbus\", \"density\": 99 }}], \"profile\": [{Level0}]";
        WeatherLoadResult result = Load(Preset(version, body));
        WeatherPreset preset = result.Library.Resolve("test");
        Assert.Equal(new CloudLayerSpec(1_000.0, 2_000.0, 0.5), preset.CloudLayers[0]);
        Assert.Null(preset.Profile);
        Assert.Equal(2, result.Diagnostics.Count);
        Assert.All(result.Diagnostics, d => Assert.Equal(WeatherDiagnosticSeverity.Warning, d.Severity));
    }

    [Fact]
    public void Six_layers_is_the_limit_for_version_3_only()
    {
        string seven = "\"cloudLayers\": [" + string.Join(",", Enumerable.Repeat($"{{ {Layer} }}", 7)) + "]";
        AssertError(Preset(3, seven), "at most 6");
        Assert.Equal(7, LoadOne(Preset(2, seven)).CloudLayers.Count);
    }

    [Fact]
    public void Profile_is_read_and_regions_inherit_it()
    {
        WeatherPreset preset = LoadOne(Preset(3, $$"""
            "profile": [{{Level0}}, {{Level1}}],
            "regions": [
              { "name": "a", "latDeg": 50, "lonDeg": 1, "outerRadiusKm": 100 },
              { "name": "b", "latDeg": 52, "lonDeg": 1, "outerRadiusKm": 100,
                "profile": [{{Level1}}, {{Level1.Replace("2000", "4000")}}] }
            ]
            """));
        Assert.NotNull(preset.Profile);
        Assert.Equal(preset.Profile.Levels, preset.Regions[0].Profile!.Levels);
        Assert.Equal(4_000.0, preset.Regions[1].Profile!.Levels[1].HeightMslM);

        WeatherProfileSample middle = preset.Profile!.SampleAt(1_000.0);
        Assert.Equal(5.0, middle.TemperatureC, 9);
        Assert.Equal(60.0, middle.HumidityPercent, 9);

        // From 350° to 10° the wind turns through north, not through south.
        Assert.Equal(0.0, middle.WindVelocityEnu.X, 9);
        Assert.InRange(middle.WindVelocityEnu.Y, -10.0, -9.8);

        Assert.Equal(12.0, preset.Profile.SampleAt(-50.0).TemperatureC);
        Assert.Equal(-2.0, preset.Profile.SampleAt(9_000.0).TemperatureC);
        Assert.Equal(12.0, preset.Profile.SampleAt(double.NaN).TemperatureC);
    }

    [Theory]
    [InlineData("", "2 to 8 levels")]
    [InlineData(Level0, "2 to 8 levels")]
    [InlineData(Level1 + "," + Level0, "above the level before it")]
    [InlineData(Level0 + ",{\"heightMslM\": 500}", "level #1 must specify")]
    [InlineData(Level0 + ",{\"heightMslM\": 500, \"temperatureC\": 5, \"humidityPercent\": 101, \"windSpeedMs\": 1, \"windDirectionDeg\": 0}", "humidityPercent")]
    public void Bad_profiles_are_reported(string levels, string expected) =>
        AssertError(Preset(3, $"\"profile\": [{levels}]"), expected);

    /// <summary>Until network version 2, both sides must calculate the same wind without the profile.</summary>
    [Fact]
    public void A_cloud_type_does_not_change_wind_or_temperature()
    {
        const string old = "\"surfaceWindSpeedMs\": 8, \"surfaceWindDirectionDeg\": 200, \"surfaceTurbulence\": 0.3, ";
        WeatherPreset before = LoadOne(Preset(2, old + $"\"cloudLayers\": [{{ {Layer} }}]"));
        WeatherPreset after = LoadOne(Preset(3,
            old + $"\"cloudLayers\": [{{ {Layer}, \"type\": \"cumulus-streets\" }}]"));
        for (double height = 0.0; height < 9_000.0; height += 333.0)
        {
            Assert.Equal(before.WindAt(height), after.WindAt(height));
            Assert.Equal(before.SampleAt(46, 8, height, 0.0).TemperatureK, after.SampleAt(46, 8, height, 0.0).TemperatureK);
            Assert.Equal(before.TurbulenceAt(height), after.TurbulenceAt(height));
        }
    }

    [Fact]
    public void Profile_sampling_does_not_allocate()
    {
        WeatherProfile profile = LoadOne(Preset(3, $"\"profile\": [{Level0}, {Level1}]")).Profile!;
        Vec3 sum = profile.SampleAt(10.0).WindVelocityEnu;
        long start = GC.GetAllocatedBytesForCurrentThread();
        for (int i = 0; i < 1_000; i++)
        {
            sum += profile.SampleAt(i * 3.0).WindVelocityEnu;
        }

        Assert.Equal(0, GC.GetAllocatedBytesForCurrentThread() - start);
        Assert.True(sum.Y < 0.0);
    }

    private static string Preset(int version, string body) =>
        $"{{ \"version\": {version}, \"name\": \"test\", {body} }}";

    private static WeatherLoadResult Load(string json) =>
        WeatherPresetLoader.LoadFromSources([WeatherPresetSource.FromJson(json, "test.json")]);

    private static WeatherPreset LoadOne(string json)
    {
        WeatherLoadResult result = Load(json);
        Assert.Empty(result.Diagnostics);
        return result.Library.Resolve("test");
    }

    private static void AssertError(string json, string expected)
    {
        WeatherLoadResult result = Load(json);
        WeatherLoadDiagnostic error = Assert.Single(result.Diagnostics);
        Assert.Equal(WeatherDiagnosticSeverity.Error, error.Severity);
        Assert.Contains(expected, error.Message);
        Assert.False(result.Library.TryResolve("test", out _));
    }
}
