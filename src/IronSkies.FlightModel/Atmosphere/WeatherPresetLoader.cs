using System.Text.Json;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Atmosphere;

public enum WeatherDiagnosticSeverity
{
    Warning = 0,
    Error = 1,
}

public readonly record struct WeatherLoadDiagnostic(
    WeatherDiagnosticSeverity Severity,
    string Source,
    string Message);

public enum WeatherPresetSourceKind
{
    File = 0,
    Directory = 1,
    JsonText = 2,
}

/// <summary>
/// One ordered preset discovery source passed to <see cref="WeatherPresetLoader.LoadFromSources"/>.
/// </summary>
public sealed class WeatherPresetSource
{
    private WeatherPresetSource(
        WeatherPresetSourceKind kind,
        string pathOrName,
        string? jsonText,
        bool allowOverride)
    {
        Kind = kind;
        PathOrName = pathOrName;
        JsonText = jsonText;
        AllowOverride = allowOverride;
    }

    public WeatherPresetSourceKind Kind { get; }
    public string PathOrName { get; }
    public string? JsonText { get; }
    public bool AllowOverride { get; }

    public static WeatherPresetSource FromFile(string path, bool allowOverride = true)
    {
        if (string.IsNullOrWhiteSpace(path))
        {
            throw new ArgumentException("File path must not be empty.", nameof(path));
        }

        return new WeatherPresetSource(WeatherPresetSourceKind.File, path, null, allowOverride);
    }

    public static WeatherPresetSource FromDirectory(string path, bool allowOverride = true)
    {
        if (string.IsNullOrWhiteSpace(path))
        {
            throw new ArgumentException("Directory path must not be empty.", nameof(path));
        }

        return new WeatherPresetSource(WeatherPresetSourceKind.Directory, path, null, allowOverride);
    }

    public static WeatherPresetSource FromJson(string json, string sourceName, bool allowOverride = true)
    {
        ArgumentNullException.ThrowIfNull(json);
        if (string.IsNullOrWhiteSpace(sourceName))
        {
            throw new ArgumentException("Source name must not be empty.", nameof(sourceName));
        }

        return new WeatherPresetSource(WeatherPresetSourceKind.JsonText, sourceName, json, allowOverride);
    }
}

public sealed class WeatherLoadResult
{
    public WeatherLoadResult(
        WeatherLibrary library,
        WeatherLoadDiagnostic[] diagnostics,
        Dictionary<string, string> presetSources)
    {
        Library = library;
        Diagnostics = diagnostics;
        PresetSources = presetSources;
        for (int i = 0; i < diagnostics.Length; i++)
        {
            if (diagnostics[i].Severity == WeatherDiagnosticSeverity.Error)
            {
                HasErrors = true;
                break;
            }
        }
    }

    public WeatherLibrary Library { get; }
    public IReadOnlyList<WeatherLoadDiagnostic> Diagnostics { get; }
    public IReadOnlyDictionary<string, string> PresetSources { get; }
    public bool HasErrors { get; }
}

/// <summary>
/// Runtime multi-source weather preset loader and schema validator. Supports both
/// multi-preset manifests (<c>presets.json</c>) and single-preset drop-in files
/// (<c>presets/*.json</c>, external creator directories) with deterministic merge order
/// and non-crashing error diagnostics.
/// </summary>
public static class WeatherPresetLoader
{
    public const int MinSupportedVersion = 1;
    public const int MaxSupportedVersion = 2;

    private const double DefaultShearExponent = 1.0 / 7.0;
    private const double DefaultGradientHeightM = 300.0;
    private const double DefaultTurbulenceScaleHeightM = 150.0;

    public static WeatherPreset CreateFallbackCalmPreset() =>
        new(
            name: "calm",
            surfaceWindSpeedMs: 0.0,
            surfaceWindDirectionDeg: 0.0,
            shearExponent: DefaultShearExponent,
            gradientHeightM: 200.0,
            surfaceTurbulence: 0.0,
            turbulenceScaleHeightM: 100.0,
            turbulenceFloor: 0.0,
            visibilityKm: 80.0,
            hazeTopM: 2_000.0);

    /// <summary>
    /// Loads presets in deterministic layered order:
    /// 1. Built-in manifest file (<paramref name="builtInManifestPath"/>) if present;
    /// 2. Built-in presets directory (<paramref name="builtInPresetsDir"/>) sorted lexically;
    /// 3. Each external creator directory in <paramref name="externalDirectories"/> sorted lexically.
    /// </summary>
    public static WeatherLoadResult LoadLayered(
        string? builtInManifestPath,
        string? builtInPresetsDir,
        IEnumerable<string>? externalDirectories,
        WeatherPreset? fallbackPreset = null)
    {
        var sources = new List<WeatherPresetSource>();

        if (!string.IsNullOrWhiteSpace(builtInManifestPath) && File.Exists(builtInManifestPath))
        {
            sources.Add(WeatherPresetSource.FromFile(builtInManifestPath, allowOverride: true));
        }

        if (!string.IsNullOrWhiteSpace(builtInPresetsDir) && Directory.Exists(builtInPresetsDir))
        {
            sources.Add(WeatherPresetSource.FromDirectory(builtInPresetsDir, allowOverride: true));
        }

        if (externalDirectories is not null)
        {
            foreach (string dir in externalDirectories)
            {
                if (!string.IsNullOrWhiteSpace(dir) && Directory.Exists(dir))
                {
                    sources.Add(WeatherPresetSource.FromDirectory(dir, allowOverride: true));
                }
            }
        }

        return LoadFromSources(sources, fallbackPreset);
    }

    public static WeatherLoadResult LoadFromSources(
        IEnumerable<WeatherPresetSource> sources,
        WeatherPreset? fallbackPreset = null)
    {
        ArgumentNullException.ThrowIfNull(sources);

        var diagnostics = new List<WeatherLoadDiagnostic>();
        var ordered = new List<WeatherPreset>();
        var indexByName = new Dictionary<string, int>(StringComparer.Ordinal);
        var presetSources = new Dictionary<string, string>(StringComparer.Ordinal);

        foreach (WeatherPresetSource source in sources)
        {
            if (source is null)
            {
                continue;
            }

            switch (source.Kind)
            {
                case WeatherPresetSourceKind.JsonText:
                    MergeJsonText(
                        source.JsonText!,
                        source.PathOrName,
                        source.AllowOverride,
                        ordered,
                        indexByName,
                        presetSources,
                        diagnostics);
                    break;

                case WeatherPresetSourceKind.File:
                    if (!File.Exists(source.PathOrName))
                    {
                        diagnostics.Add(new WeatherLoadDiagnostic(
                            WeatherDiagnosticSeverity.Warning,
                            source.PathOrName,
                            $"Weather preset file not found: '{source.PathOrName}'."));
                        break;
                    }

                    LoadAndMergeFile(
                        source.PathOrName,
                        source.AllowOverride,
                        ordered,
                        indexByName,
                        presetSources,
                        diagnostics);
                    break;

                case WeatherPresetSourceKind.Directory:
                    if (!Directory.Exists(source.PathOrName))
                    {
                        break;
                    }

                    string[] files;
                    try
                    {
                        files = Directory.GetFiles(source.PathOrName, "*.json");
                    }
                    catch (Exception ex) when (ex is IOException or UnauthorizedAccessException)
                    {
                        diagnostics.Add(new WeatherLoadDiagnostic(
                            WeatherDiagnosticSeverity.Error,
                            source.PathOrName,
                            $"Failed to scan weather directory '{source.PathOrName}': {ex.Message}"));
                        break;
                    }

                    Array.Sort(files, static (a, b) =>
                        StringComparer.Ordinal.Compare(Path.GetFileName(a), Path.GetFileName(b)));

                    for (int i = 0; i < files.Length; i++)
                    {
                        LoadAndMergeFile(
                            files[i],
                            source.AllowOverride,
                            ordered,
                            indexByName,
                            presetSources,
                            diagnostics);
                    }

                    break;
            }
        }

        if (ordered.Count == 0)
        {
            WeatherPreset fallback = fallbackPreset ?? CreateFallbackCalmPreset();
            ordered.Add(fallback);
            presetSources[fallback.Name] = "<fallback>";
        }

        var library = new WeatherLibrary(ordered.ToArray());
        return new WeatherLoadResult(library, diagnostics.ToArray(), presetSources);
    }

    /// <summary>
    /// Guarantees that <paramref name="fallbackPreset"/> (default <c>calm</c>) exists in the
    /// loaded library even when a primary manifest failed to load alongside valid custom files.
    /// </summary>
    public static WeatherLoadResult EnsureFallbackPreset(
        WeatherLoadResult result,
        WeatherPreset? fallbackPreset = null)
    {
        ArgumentNullException.ThrowIfNull(result);
        WeatherPreset fallback = fallbackPreset ?? CreateFallbackCalmPreset();
        if (result.Library.TryResolve(fallback.Name, out _))
        {
            return result;
        }

        var merged = new WeatherPreset[result.Library.Presets.Count + 1];
        merged[0] = fallback;
        for (int i = 0; i < result.Library.Presets.Count; i++)
        {
            merged[i + 1] = result.Library.Presets[i];
        }

        var sources = new Dictionary<string, string>(result.PresetSources, StringComparer.Ordinal)
        {
            [fallback.Name] = "<fallback>",
        };
        var diagnostics = new WeatherLoadDiagnostic[result.Diagnostics.Count];
        for (int i = 0; i < result.Diagnostics.Count; i++)
        {
            diagnostics[i] = result.Diagnostics[i];
        }

        return new WeatherLoadResult(new WeatherLibrary(merged), diagnostics, sources);
    }

    public static bool TryParsePresets(
        string json,
        string sourceName,
        out WeatherPreset[] presets,
        IList<WeatherLoadDiagnostic> diagnostics)
    {
        ArgumentNullException.ThrowIfNull(diagnostics);
        presets = Array.Empty<WeatherPreset>();

        if (string.IsNullOrWhiteSpace(json))
        {
            diagnostics.Add(new WeatherLoadDiagnostic(
                WeatherDiagnosticSeverity.Error,
                sourceName,
                "Weather JSON is empty."));
            return false;
        }

        JsonDocument doc;
        try
        {
            doc = JsonDocument.Parse(json);
        }
        catch (JsonException ex)
        {
            diagnostics.Add(new WeatherLoadDiagnostic(
                WeatherDiagnosticSeverity.Error,
                sourceName,
                $"Malformed JSON at line {ex.LineNumber}: {ex.Message}"));
            return false;
        }

        using (doc)
        {
            JsonElement root = doc.RootElement;
            if (root.ValueKind != JsonValueKind.Object)
            {
                diagnostics.Add(new WeatherLoadDiagnostic(
                    WeatherDiagnosticSeverity.Error,
                    sourceName,
                    "Weather JSON root must be an object."));
                return false;
            }

            int? documentVersion = null;
            if (TryGetPropertyIgnoreCase(root, "version", out JsonElement versionElem))
            {
                if (versionElem.ValueKind != JsonValueKind.Number
                    || !versionElem.TryGetInt32(out int version)
                    || version < MinSupportedVersion
                    || version > MaxSupportedVersion)
                {
                    diagnostics.Add(new WeatherLoadDiagnostic(
                        WeatherDiagnosticSeverity.Error,
                        sourceName,
                        $"Unsupported weather schema version (expected {MinSupportedVersion}..{MaxSupportedVersion})."));
                    return false;
                }

                documentVersion = version;
            }

            bool hasPresetsProperty = TryGetPropertyIgnoreCase(root, "presets", out JsonElement presetsElem);
            if (hasPresetsProperty)
            {
                if (presetsElem.ValueKind != JsonValueKind.Array)
                {
                    diagnostics.Add(new WeatherLoadDiagnostic(
                        WeatherDiagnosticSeverity.Error,
                        sourceName,
                        "Manifest property 'presets' must be an array."));
                    return false;
                }

                WeatherFileDto? fileDto;
                try
                {
                    fileDto = JsonSerializer.Deserialize(json, WeatherJsonContext.Default.WeatherFileDto);
                }
                catch (JsonException ex)
                {
                    diagnostics.Add(new WeatherLoadDiagnostic(
                        WeatherDiagnosticSeverity.Error,
                        sourceName,
                        $"Invalid manifest schema: {ex.Message}"));
                    return false;
                }

                if (fileDto?.Presets is null || fileDto.Presets.Length == 0)
                {
                    diagnostics.Add(new WeatherLoadDiagnostic(
                        WeatherDiagnosticSeverity.Error,
                        sourceName,
                        "Manifest 'presets' array is empty."));
                    return false;
                }

                var parsed = new List<WeatherPreset>(fileDto.Presets.Length);
                var seenInFile = new HashSet<string>(StringComparer.Ordinal);
                for (int i = 0; i < fileDto.Presets.Length; i++)
                {
                    WeatherPresetDto? dto = fileDto.Presets[i];
                    if (dto is null)
                    {
                        diagnostics.Add(new WeatherLoadDiagnostic(
                            WeatherDiagnosticSeverity.Error,
                            sourceName,
                            $"Preset #{i} is null."));
                        continue;
                    }

                    if (!TryBuildPreset(dto, documentVersion, sourceName, $"preset #{i}", out WeatherPreset? preset, diagnostics))
                    {
                        continue;
                    }

                    if (!seenInFile.Add(preset!.Name))
                    {
                        diagnostics.Add(new WeatherLoadDiagnostic(
                            WeatherDiagnosticSeverity.Error,
                            sourceName,
                            $"Duplicate preset name '{preset.Name}' within '{sourceName}'."));
                        continue;
                    }

                    parsed.Add(preset);
                }

                presets = parsed.ToArray();
                return presets.Length > 0;
            }

            if (TryGetPropertyIgnoreCase(root, "name", out _))
            {
                WeatherPresetDto? presetDto;
                try
                {
                    presetDto = JsonSerializer.Deserialize(json, WeatherJsonContext.Default.WeatherPresetDto);
                }
                catch (JsonException ex)
                {
                    diagnostics.Add(new WeatherLoadDiagnostic(
                        WeatherDiagnosticSeverity.Error,
                        sourceName,
                        $"Invalid preset JSON schema: {ex.Message}"));
                    return false;
                }

                if (presetDto is null
                    || !TryBuildPreset(presetDto, documentVersion, sourceName, "root preset", out WeatherPreset? single, diagnostics))
                {
                    return false;
                }

                presets = new[] { single! };
                return true;
            }

            diagnostics.Add(new WeatherLoadDiagnostic(
                WeatherDiagnosticSeverity.Error,
                sourceName,
                "Weather JSON must contain either 'presets' (manifest) or 'name' (single preset)."));
            return false;
        }
    }

    private static void LoadAndMergeFile(
        string filePath,
        bool allowOverride,
        List<WeatherPreset> ordered,
        Dictionary<string, int> indexByName,
        Dictionary<string, string> presetSources,
        List<WeatherLoadDiagnostic> diagnostics)
    {
        string json;
        try
        {
            json = File.ReadAllText(filePath);
        }
        catch (Exception ex) when (ex is IOException or UnauthorizedAccessException)
        {
            diagnostics.Add(new WeatherLoadDiagnostic(
                WeatherDiagnosticSeverity.Error,
                filePath,
                $"Failed to read weather file '{filePath}': {ex.Message}"));
            return;
        }

        MergeJsonText(json, filePath, allowOverride, ordered, indexByName, presetSources, diagnostics);
    }

    private static void MergeJsonText(
        string json,
        string sourceName,
        bool allowOverride,
        List<WeatherPreset> ordered,
        Dictionary<string, int> indexByName,
        Dictionary<string, string> presetSources,
        List<WeatherLoadDiagnostic> diagnostics)
    {
        if (!TryParsePresets(json, sourceName, out WeatherPreset[] parsed, diagnostics))
        {
            return;
        }

        for (int i = 0; i < parsed.Length; i++)
        {
            WeatherPreset preset = parsed[i];
            if (indexByName.TryGetValue(preset.Name, out int existingIndex))
            {
                if (allowOverride)
                {
                    ordered[existingIndex] = preset;
                    presetSources[preset.Name] = sourceName;
                }
                else
                {
                    diagnostics.Add(new WeatherLoadDiagnostic(
                        WeatherDiagnosticSeverity.Warning,
                        sourceName,
                        $"Skipping duplicate weather preset '{preset.Name}' from '{sourceName}'."));
                }
            }
            else
            {
                indexByName[preset.Name] = ordered.Count;
                ordered.Add(preset);
                presetSources[preset.Name] = sourceName;
            }
        }
    }

    private static bool TryBuildPreset(
        WeatherPresetDto dto,
        int? documentVersion,
        string sourceName,
        string contextLabel,
        out WeatherPreset? preset,
        IList<WeatherLoadDiagnostic> diagnostics)
    {
        preset = null;
        if (string.IsNullOrWhiteSpace(dto.Name))
        {
            diagnostics.Add(new WeatherLoadDiagnostic(
                WeatherDiagnosticSeverity.Error,
                sourceName,
                $"{contextLabel} has no 'name'."));
            return false;
        }

        string label = $"preset '{dto.Name.Trim()}'";

        double windSpeed = dto.SurfaceWindSpeedMs ?? 0.0;
        double windDir = dto.SurfaceWindDirectionDeg ?? 0.0;
        double shear = dto.ShearExponent ?? DefaultShearExponent;
        double gradientH = dto.GradientHeightM ?? DefaultGradientHeightM;
        double surfaceTurb = dto.SurfaceTurbulence ?? 0.0;
        double turbScaleH = dto.TurbulenceScaleHeightM ?? DefaultTurbulenceScaleHeightM;
        double turbFloor = dto.TurbulenceFloor ?? 0.0;
        double? visibilityKm = dto.VisibilityKm;
        double? hazeTopM = dto.HazeTopM ?? dto.FogTopMslM;
        double tempOffsetC = dto.SurfaceTemperatureOffsetC ?? 0.0;
        double? freezingLevel = dto.FreezingLevelMslM;
        double precipIntensity = dto.PrecipitationIntensity ?? 0.0;
        double thunderstorm = dto.ThunderstormActivity ?? 0.0;

        if (!TryParsePrecipitationKind(dto.PrecipitationKind, sourceName, label, out PrecipitationKind? precipKind, diagnostics))
        {
            return false;
        }

        if (dto.Month is int monthVal && (monthVal < 1 || monthVal > 12))
        {
            diagnostics.Add(new WeatherLoadDiagnostic(
                WeatherDiagnosticSeverity.Error,
                sourceName,
                $"{label}: invalid month {monthVal} (expected 1..12)."));
            return false;
        }

        bool isV1Uniform = (dto.Version ?? documentVersion) == 1
            && (dto.Regions is null || dto.Regions.Length == 0);
        if (!TryParseScope(dto.Scope, isV1Uniform, sourceName, label, out WeatherPresetScope scope, diagnostics))
        {
            return false;
        }

        if (!TryBuildCloudLayers(dto.CloudLayers, sourceName, label, out CloudLayerSpec[] cloudLayers, diagnostics))
        {
            return false;
        }

        if (dto.Regions is not null && dto.Regions.Length > RegionalWeatherMap.MaxRegions)
        {
            diagnostics.Add(new WeatherLoadDiagnostic(
                WeatherDiagnosticSeverity.Error,
                sourceName,
                $"{label} defines {dto.Regions.Length} regions, exceeding maximum {RegionalWeatherMap.MaxRegions}."));
            return false;
        }

        WeatherRegion[]? regions = null;
        if (dto.Regions is not null && dto.Regions.Length > 0)
        {
            regions = new WeatherRegion[dto.Regions.Length];
            for (int r = 0; r < dto.Regions.Length; r++)
            {
                WeatherRegionDto? rDto = dto.Regions[r];
                if (rDto is null)
                {
                    diagnostics.Add(new WeatherLoadDiagnostic(
                        WeatherDiagnosticSeverity.Error,
                        sourceName,
                        $"{label} region #{r} is null."));
                    return false;
                }

                if (!TryBuildRegion(
                        rDto,
                        r,
                        sourceName,
                        label,
                        windSpeed,
                        windDir,
                        shear,
                        gradientH,
                        surfaceTurb,
                        turbScaleH,
                        turbFloor,
                        visibilityKm,
                        tempOffsetC,
                        freezingLevel,
                        cloudLayers,
                        precipKind,
                        precipIntensity,
                        thunderstorm,
                        out WeatherRegion? builtRegion,
                        diagnostics))
                {
                    return false;
                }

                regions[r] = builtRegion!;
            }
        }

        try
        {
            preset = new WeatherPreset(
                dto.Name,
                windSpeed,
                windDir,
                shear,
                gradientH,
                surfaceTurb,
                turbScaleH,
                turbFloor,
                visibilityKm,
                hazeTopM,
                dto.Season,
                dto.DisplayName,
                dto.Summary,
                tempOffsetC,
                freezingLevel,
                cloudLayers,
                precipKind,
                precipIntensity,
                thunderstorm,
                regions,
                dto.Month,
                scope);
            return true;
        }
        catch (ArgumentException ex)
        {
            diagnostics.Add(new WeatherLoadDiagnostic(
                WeatherDiagnosticSeverity.Error,
                sourceName,
                $"{label}: {ex.Message}"));
            return false;
        }
    }

    private static bool TryBuildRegion(
        WeatherRegionDto dto,
        int index,
        string sourceName,
        string presetLabel,
        double baseWindSpeed,
        double baseWindDir,
        double baseShear,
        double baseGradientH,
        double baseSurfaceTurb,
        double baseTurbScaleH,
        double baseTurbFloor,
        double? baseVisibilityKm,
        double baseTempOffsetC,
        double? baseFreezingLevel,
        CloudLayerSpec[] baseCloudLayers,
        PrecipitationKind? basePrecipKind,
        double basePrecipIntensity,
        double baseThunderstorm,
        out WeatherRegion? region,
        IList<WeatherLoadDiagnostic> diagnostics)
    {
        region = null;
        string regionLabel = $"{presetLabel} region #{index}";

        string name;
        if (dto.Name is null)
        {
            name = $"region-{index}";
        }
        else if (string.IsNullOrWhiteSpace(dto.Name))
        {
            diagnostics.Add(new WeatherLoadDiagnostic(
                WeatherDiagnosticSeverity.Error,
                sourceName,
                $"{regionLabel} has an empty 'name'."));
            return false;
        }
        else
        {
            name = dto.Name.Trim();
            regionLabel = $"{presetLabel} region '{name}'";
        }

        if (dto.LatDeg is null)
        {
            diagnostics.Add(new WeatherLoadDiagnostic(
                WeatherDiagnosticSeverity.Error,
                sourceName,
                $"{regionLabel} is missing required 'latDeg'."));
            return false;
        }

        if (dto.LonDeg is null)
        {
            diagnostics.Add(new WeatherLoadDiagnostic(
                WeatherDiagnosticSeverity.Error,
                sourceName,
                $"{regionLabel} is missing required 'lonDeg'."));
            return false;
        }

        if (dto.OuterRadiusKm is null)
        {
            diagnostics.Add(new WeatherLoadDiagnostic(
                WeatherDiagnosticSeverity.Error,
                sourceName,
                $"{regionLabel} is missing required 'outerRadiusKm'."));
            return false;
        }

        double innerRadius = dto.InnerRadiusKm ?? 0.0;
        double outerRadius = dto.OuterRadiusKm.Value;
        double weight = dto.Weight ?? 1.0;

        double windSpeed = dto.SurfaceWindSpeedMs ?? baseWindSpeed;
        double windDir = dto.SurfaceWindDirectionDeg ?? baseWindDir;
        double shear = dto.ShearExponent ?? baseShear;
        double gradientH = dto.GradientHeightM ?? baseGradientH;
        double surfaceTurb = dto.SurfaceTurbulence ?? baseSurfaceTurb;
        double turbScaleH = dto.TurbulenceScaleHeightM ?? baseTurbScaleH;
        double turbFloor = dto.TurbulenceFloor
            ?? DeterministicMath.Min(baseTurbFloor, surfaceTurb);
        double? visibilityKm = dto.VisibilityKm ?? baseVisibilityKm;
        double? fogTopMslM = dto.FogTopMslM;
        double tempOffsetC = dto.SurfaceTemperatureOffsetC ?? baseTempOffsetC;
        double? freezingLevel = dto.FreezingLevelMslM ?? baseFreezingLevel;
        double precipIntensity = dto.PrecipitationIntensity ?? basePrecipIntensity;
        double thunderstorm = dto.ThunderstormActivity ?? baseThunderstorm;

        PrecipitationKind? precipKind = basePrecipKind;
        if (dto.PrecipitationKind is not null
            && !TryParsePrecipitationKind(dto.PrecipitationKind, sourceName, regionLabel, out precipKind, diagnostics))
        {
            return false;
        }

        CloudLayerSpec[] cloudLayers = baseCloudLayers;
        if (dto.CloudLayers is not null
            && !TryBuildCloudLayers(dto.CloudLayers, sourceName, regionLabel, out cloudLayers, diagnostics))
        {
            return false;
        }

        try
        {
            region = new WeatherRegion(
                name,
                dto.LatDeg.Value,
                dto.LonDeg.Value,
                innerRadius,
                outerRadius,
                windSpeed,
                windDir,
                shear,
                gradientH,
                surfaceTurb,
                turbScaleH,
                turbFloor,
                visibilityKm,
                fogTopMslM,
                tempOffsetC,
                freezingLevel,
                cloudLayers,
                precipKind,
                precipIntensity,
                thunderstorm,
                weight);
            return true;
        }
        catch (ArgumentException ex)
        {
            diagnostics.Add(new WeatherLoadDiagnostic(
                WeatherDiagnosticSeverity.Error,
                sourceName,
                $"{regionLabel}: {ex.Message}"));
            return false;
        }
    }

    private static bool TryBuildCloudLayers(
        CloudLayerDto[]? dtos,
        string sourceName,
        string ownerLabel,
        out CloudLayerSpec[] layers,
        IList<WeatherLoadDiagnostic> diagnostics)
    {
        if (dtos is null || dtos.Length == 0)
        {
            layers = Array.Empty<CloudLayerSpec>();
            return true;
        }

        layers = new CloudLayerSpec[dtos.Length];
        for (int i = 0; i < dtos.Length; i++)
        {
            CloudLayerDto? dto = dtos[i];
            if (dto is null)
            {
                diagnostics.Add(new WeatherLoadDiagnostic(
                    WeatherDiagnosticSeverity.Error,
                    sourceName,
                    $"{ownerLabel} cloudLayer #{i} is null."));
                return false;
            }

            if (dto.BaseMslM is null || dto.TopMslM is null || dto.Coverage is null)
            {
                diagnostics.Add(new WeatherLoadDiagnostic(
                    WeatherDiagnosticSeverity.Error,
                    sourceName,
                    $"{ownerLabel} cloudLayer #{i} must specify 'baseMslM', 'topMslM', and 'coverage'."));
                return false;
            }

            try
            {
                layers[i] = new CloudLayerSpec(
                    dto.BaseMslM.Value,
                    dto.TopMslM.Value,
                    dto.Coverage.Value,
                    dto.IsStormCell ?? false);
            }
            catch (ArgumentException ex)
            {
                diagnostics.Add(new WeatherLoadDiagnostic(
                    WeatherDiagnosticSeverity.Error,
                    sourceName,
                    $"{ownerLabel} cloudLayer #{i}: {ex.Message}"));
                return false;
            }
        }

        return true;
    }

    private static bool TryParsePrecipitationKind(
        string? raw,
        string sourceName,
        string ownerLabel,
        out PrecipitationKind? kind,
        IList<WeatherLoadDiagnostic> diagnostics)
    {
        if (raw is null)
        {
            kind = null;
            return true;
        }

        string normalized = raw.Trim();
        if (string.Equals(normalized, "auto", StringComparison.OrdinalIgnoreCase))
        {
            kind = null;
            return true;
        }

        if (string.Equals(normalized, "none", StringComparison.OrdinalIgnoreCase))
        {
            kind = PrecipitationKind.None;
            return true;
        }

        if (string.Equals(normalized, "rain", StringComparison.OrdinalIgnoreCase))
        {
            kind = PrecipitationKind.Rain;
            return true;
        }

        if (string.Equals(normalized, "snow", StringComparison.OrdinalIgnoreCase))
        {
            kind = PrecipitationKind.Snow;
            return true;
        }

        diagnostics.Add(new WeatherLoadDiagnostic(
            WeatherDiagnosticSeverity.Error,
            sourceName,
            $"{ownerLabel}: invalid precipitationKind '{raw}' (expected 'none', 'rain', 'snow', or 'auto')."));
        kind = null;
        return false;
    }

    private static bool TryParseScope(
        string? raw,
        bool defaultToLocal,
        string sourceName,
        string ownerLabel,
        out WeatherPresetScope scope,
        IList<WeatherLoadDiagnostic> diagnostics)
    {
        if (string.IsNullOrWhiteSpace(raw))
        {
            scope = defaultToLocal ? WeatherPresetScope.Local : WeatherPresetScope.Any;
            return true;
        }

        string normalized = raw.Trim();
        if (string.Equals(normalized, "any", StringComparison.OrdinalIgnoreCase))
        {
            scope = WeatherPresetScope.Any;
            return true;
        }

        if (string.Equals(normalized, "local", StringComparison.OrdinalIgnoreCase))
        {
            scope = WeatherPresetScope.Local;
            return true;
        }

        if (string.Equals(normalized, "continental", StringComparison.OrdinalIgnoreCase))
        {
            scope = WeatherPresetScope.Continental;
            return true;
        }

        diagnostics.Add(new WeatherLoadDiagnostic(
            WeatherDiagnosticSeverity.Error,
            sourceName,
            $"{ownerLabel}: invalid scope '{raw}' (expected 'local', 'continental', or 'any')."));
        scope = WeatherPresetScope.Any;
        return false;
    }

    private static bool TryGetPropertyIgnoreCase(
        JsonElement obj,
        string name,
        out JsonElement value)
    {
        foreach (JsonProperty prop in obj.EnumerateObject())
        {
            if (string.Equals(prop.Name, name, StringComparison.OrdinalIgnoreCase))
            {
                value = prop.Value;
                return true;
            }
        }

        value = default;
        return false;
    }
}
