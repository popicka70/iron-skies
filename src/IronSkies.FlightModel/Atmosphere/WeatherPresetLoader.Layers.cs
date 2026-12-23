namespace IronSkies.FlightModel.Atmosphere;

/// <summary>
/// Cloud layers and vertical profile, including the optional fields of schema version 3
/// (spec 0082). A file that declares version 1 or 2 loads exactly as before: fields that belong
/// to version 3 are ignored there with a warning.
/// </summary>
public static partial class WeatherPresetLoader
{
    /// <summary>First schema version with cloud types, layer shape and a vertical profile.</summary>
    public const int CloudDetailVersion = 3;

    /// <summary>Most cloud layers for one place in a version 3 file.</summary>
    public const int MaxLayersPerPlace = 6;

    private static bool TryBuildCloudLayers(
        CloudLayerDto[]? dtos,
        int? version,
        string sourceName,
        string ownerLabel,
        out CloudLayerSpec[] layers,
        IList<WeatherLoadDiagnostic> diagnostics)
    {
        layers = Array.Empty<CloudLayerSpec>();
        if (dtos is null || dtos.Length == 0)
        {
            return true;
        }

        if (version >= CloudDetailVersion && dtos.Length > MaxLayersPerPlace)
        {
            return Fail($"{ownerLabel} has {dtos.Length} cloud layers (at most {MaxLayersPerPlace}).", sourceName, diagnostics);
        }

        var built = new CloudLayerSpec[dtos.Length];
        for (int i = 0; i < dtos.Length; i++)
        {
            CloudLayerDto? dto = dtos[i];
            string label = $"{ownerLabel} cloudLayer #{i}";
            if (dto is null)
            {
                return Fail($"{label} is null.", sourceName, diagnostics);
            }

            if (dto.BaseMslM is null || dto.TopMslM is null || dto.Coverage is null)
            {
                return Fail($"{label} must specify 'baseMslM', 'topMslM', and 'coverage'.", sourceName, diagnostics);
            }

            try
            {
                CloudLayerDetail? detail = null;
                bool isStorm = dto.IsStormCell ?? false;
                if (HasDetail(dto) && AcceptsVersion3(version, label, sourceName, diagnostics))
                {
                    CloudType? type = null;
                    if (dto.Type is not null)
                    {
                        if (!CloudTypes.TryParse(dto.Type, out CloudType parsed))
                        {
                            return Fail(
                                $"{label}: unknown cloud type '{dto.Type}' (expected one of: {string.Join(", ", CloudTypes.AllIds)}).",
                                sourceName, diagnostics);
                        }

                        type = parsed;
                        isStorm = CloudTypes.IsStorm(parsed);
                        if (dto.IsStormCell is not null && dto.IsStormCell.Value != isStorm)
                        {
                            return Fail(
                                $"{label}: 'isStormCell' contradicts type '{CloudTypes.IdOf(parsed)}'; leave it out.",
                                sourceName, diagnostics);
                        }
                    }

                    detail = new CloudLayerDetail(
                        type, dto.Density, dto.BaseVariationM, dto.TopVariationM, dto.CellSizeKm, dto.AlignmentDeg);
                }

                built[i] = new CloudLayerSpec(
                    dto.BaseMslM.Value, dto.TopMslM.Value, dto.Coverage.Value, isStorm, detail);
            }
            catch (ArgumentException ex)
            {
                return Fail($"{label}: {ex.Message}", sourceName, diagnostics);
            }
        }

        layers = built;
        return true;
    }

    private static bool TryBuildProfile(
        WeatherProfileLevelDto[]? dtos,
        int? version,
        string sourceName,
        string ownerLabel,
        out WeatherProfile? profile,
        IList<WeatherLoadDiagnostic> diagnostics)
    {
        profile = null;
        if (dtos is null || !AcceptsVersion3(version, $"{ownerLabel} profile", sourceName, diagnostics))
        {
            return true;
        }

        var levels = new WeatherProfileLevel[dtos.Length];
        for (int i = 0; i < dtos.Length; i++)
        {
            if (dtos[i] is not
                {
                    HeightMslM: double height,
                    TemperatureC: double temperature,
                    HumidityPercent: double humidity,
                    WindSpeedMs: double windSpeed,
                    WindDirectionDeg: double windDirection,
                })
            {
                return Fail(
                    $"{ownerLabel} profile level #{i} must specify 'heightMslM', 'temperatureC', "
                    + "'humidityPercent', 'windSpeedMs', and 'windDirectionDeg'.",
                    sourceName, diagnostics);
            }

            levels[i] = new WeatherProfileLevel(height, temperature, humidity, windSpeed, windDirection);
        }

        try
        {
            profile = new WeatherProfile(levels);
            return true;
        }
        catch (ArgumentException ex)
        {
            return Fail($"{ownerLabel}: {ex.Message}", sourceName, diagnostics);
        }
    }

    private static bool HasDetail(CloudLayerDto dto) =>
        dto.Type is not null
        || dto.Density is not null
        || dto.BaseVariationM is not null
        || dto.TopVariationM is not null
        || dto.CellSizeKm is not null
        || dto.AlignmentDeg is not null;

    /// <summary>A file without a version counts as current.</summary>
    private static bool AcceptsVersion3(
        int? version, string label, string sourceName, IList<WeatherLoadDiagnostic> diagnostics)
    {
        if (version is null or >= CloudDetailVersion)
        {
            return true;
        }

        diagnostics.Add(new WeatherLoadDiagnostic(
            WeatherDiagnosticSeverity.Warning,
            sourceName,
            $"{label}: ignored fields that need \"version\": {CloudDetailVersion} (file says {version})."));
        return false;
    }

    private static bool Fail(string message, string sourceName, IList<WeatherLoadDiagnostic> diagnostics)
    {
        diagnostics.Add(new WeatherLoadDiagnostic(WeatherDiagnosticSeverity.Error, sourceName, message));
        return false;
    }
}
