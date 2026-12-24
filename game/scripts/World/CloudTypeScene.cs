using System;
using System.Collections.Generic;
using System.Globalization;
using Godot;
using IronSkies.FlightModel.Atmosphere;

namespace IronSkies.Game.World;

/// <summary>
/// Test weather of spec 0083: <c>--cloud-type &lt;id&gt;[:cover]</c> fills the sky with one cloud type of
/// typical height and thickness, in the clean summer air of the review views.
/// </summary>
internal static class CloudTypeScene
{
    public static WeatherPreset? FromOption(string? option)
    {
        if (option is null)
        {
            return null;
        }

        string[] parts = option.Split(':');
        if (!CloudTypes.TryParse(parts[0], out CloudType type))
        {
            GD.PushError($"Unknown --cloud-type '{parts[0]}' (expected one of {string.Join(", ", CloudTypes.AllIds)})");
            return null;
        }

        CloudTypeSpec spec = CloudFields.Catalog[type];
        double cover = parts.Length > 1
            && double.TryParse(parts[1], NumberStyles.Float, CultureInfo.InvariantCulture, out double wanted)
                ? Math.Clamp(wanted, 0.01, 1.0)
                : TypicalCover(spec);
        double baseM = spec.BaseM.Typical;
        string json = string.Create(CultureInfo.InvariantCulture, $$"""
            { "version": 3, "name": "cloud-type", "displayName": "Cloud type", "summary": "{{CloudTypes.IdOf(type)}}",
              "season": "summer", "surfaceWindSpeedMs": 4, "surfaceWindDirectionDeg": 240, "visibilityKm": 45,
              "cloudLayers": [ { "baseMslM": {{baseM}}, "topMslM": {{baseM + spec.ThicknessM.Typical}},
                "coverage": {{cover}}, "type": "{{CloudTypes.IdOf(type)}}" } ],
              "profile": [
                { "heightMslM": 0, "temperatureC": 18, "humidityPercent": 65, "windSpeedMs": 4, "windDirectionDeg": 240 },
                { "heightMslM": 1500, "temperatureC": 8.2, "humidityPercent": 55, "windSpeedMs": 7, "windDirectionDeg": 247.5 },
                { "heightMslM": 5500, "temperatureC": -17.8, "humidityPercent": 44, "windSpeedMs": 10, "windDirectionDeg": 255 },
                { "heightMslM": 9000, "temperatureC": -40.5, "humidityPercent": 35, "windSpeedMs": 22, "windDirectionDeg": 270 },
                { "heightMslM": 12000, "temperatureC": -56, "humidityPercent": 20, "windSpeedMs": 19.8, "windDirectionDeg": 270 } ] }
            """);
        WeatherLoadResult result = WeatherPresetLoader.LoadFromSources(
            new List<WeatherPresetSource> { WeatherPresetSource.FromJson(json, "--cloud-type") },
            WeatherPresetLoader.CreateFallbackCalmPreset());
        if (result.Library.TryResolve("cloud-type", out WeatherPreset preset))
        {
            return preset;
        }

        foreach (WeatherLoadDiagnostic problem in result.Diagnostics)
        {
            GD.PushError($"--cloud-type: {problem.Message}");
        }

        return null;
    }

    private static double TypicalCover(CloudTypeSpec spec) => spec.Family switch
    {
        CloudFamily.Sheet => 0.97,
        CloudFamily.Cells => 0.70,
        CloudFamily.Heaps => CloudTypes.IsStorm(spec.Type) ? 0.25 : 0.35,
        CloudFamily.Waves => 0.30,
        _ => 0.60,
    };
}
