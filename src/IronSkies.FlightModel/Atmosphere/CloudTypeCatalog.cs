using System.Text.Json;
using System.Text.Json.Serialization;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Atmosphere;

public enum CloudLevel : byte { Low, Deep, Middle, High }

/// <summary>Shape family of spec 0083; one drawing function each.</summary>
public enum CloudFamily : byte { Sheet, Cells, Heaps, Waves, Fibres }

/// <summary>How the clouds of a layer are arranged.</summary>
public enum CloudOrganisation : byte { Sheet, Random, Rows, ClosedCells, Waves }

public enum CloudPhase : byte { Water, Mixed, Ice }

public readonly record struct CloudValueRange(double Min, double Typical, double Max);

/// <summary>Where a catalogue value comes from. <c>estimate</c> means that no source was found.</summary>
public sealed record CloudValueSource(string Id, string Title, string? Url);

/// <summary>Properties of one cloud type. Heights are above the ground.</summary>
public sealed class CloudTypeSpec
{
    private readonly double[] _verticalProfile;
    private readonly double[] _densityBelow;

    internal CloudTypeSpec(double[] verticalProfile, IReadOnlyDictionary<string, string> valueSources)
    {
        _verticalProfile = verticalProfile;
        ValueSources = valueSources;
        _densityBelow = new double[verticalProfile.Length];
        for (int i = 1; i < _densityBelow.Length; i++)
        {
            _densityBelow[i] = _densityBelow[i - 1]
                + 0.5 * (verticalProfile[i - 1] + verticalProfile[i]) / (verticalProfile.Length - 1);
        }
    }

    public required CloudType Type { get; init; }
    public required string DisplayName { get; init; }
    public required string Abbreviation { get; init; }
    public required CloudLevel Level { get; init; }
    public required CloudFamily Family { get; init; }
    public required CloudOrganisation Organisation { get; init; }
    public required CloudPhase Phase { get; init; }
    public required CloudValueRange BaseM { get; init; }
    public required CloudValueRange ThicknessM { get; init; }
    public required CloudValueRange CellSizeKm { get; init; }
    public required double WaterContentGm3 { get; init; }
    public required double EffectiveRadiusUm { get; init; }
    public required double BaseVariationM { get; init; }
    public required double TopVariationM { get; init; }
    public required CloudValueRange RainRateMmH { get; init; }
    public required CloudValueRange UpdraughtMs { get; init; }

    /// <summary>Turbulence inside the cloud on the scale of the simulator, 0 … 1.</summary>
    public required double Turbulence { get; init; }

    /// <summary>Source id of every value, by JSON field name.</summary>
    public IReadOnlyDictionary<string, string> ValueSources { get; }

    /// <summary>
    /// Visible extinction (1/m) where the cloud is densest. For drops much larger than the
    /// wavelength it follows from water content and drop size: 3·L / (2·ρ·r).
    /// </summary>
    public double ExtinctionPerM =>
        1.5 * WaterContentGm3 / ((Phase == CloudPhase.Ice ? 0.917 : 1.0) * EffectiveRadiusUm);

    /// <summary>Water content relative to the maximum; 0 is the base and 1 the top of the cloud.</summary>
    public double RelativeDensityAt(double heightFraction)
    {
        if (!(heightFraction >= 0.0 && heightFraction <= 1.0))
        {
            return 0.0;
        }

        double position = heightFraction * (_verticalProfile.Length - 1);
        int index = (int)position;
        if (index >= _verticalProfile.Length - 1)
        {
            return _verticalProfile[^1];
        }

        double lower = _verticalProfile[index];
        return lower + (_verticalProfile[index + 1] - lower) * (position - index);
    }

    /// <summary>
    /// Integral of <see cref="RelativeDensityAt"/> from the base up to a height; at 1 it is the mean
    /// density of the whole cloud.
    /// </summary>
    public double DensityBelow(double heightFraction)
    {
        double position = DeterministicMath.Clamp(heightFraction, 0.0, 1.0) * (_verticalProfile.Length - 1);
        int index = (int)position;
        if (index >= _verticalProfile.Length - 1)
        {
            return _densityBelow[^1];
        }

        double t = position - index;
        double lower = _verticalProfile[index];
        return _densityBelow[index]
            + t * (lower + 0.5 * t * (_verticalProfile[index + 1] - lower)) / (_verticalProfile.Length - 1);
    }
}

/// <summary>
/// The 18 cloud types of <c>game/assets/weather/catalog/cloud-types.json</c> (spec 0082). The file
/// is part of the game, so any fault in it throws <see cref="InvalidDataException"/>.
/// </summary>
public sealed class CloudTypeCatalog
{
    public const int SupportedVersion = 1;
    public const int ProfilePoints = 5;

    /// <summary>Source id of values without a source.</summary>
    public const string EstimateSourceId = "estimate";

    private readonly CloudTypeSpec[] _types;

    private CloudTypeCatalog(CloudTypeSpec[] types, CloudValueSource[] sources)
    {
        _types = types;
        Sources = sources;
    }

    public ReadOnlySpan<CloudTypeSpec> Types => _types;
    public IReadOnlyList<CloudValueSource> Sources { get; }

    public CloudTypeSpec this[CloudType type] =>
        CloudTypes.IsDefined(type)
            ? _types[(int)type - 1]
            : throw new ArgumentOutOfRangeException(nameof(type), $"Unknown cloud type {(int)type}.");

    public static CloudTypeCatalog LoadFromFile(string path) => Parse(File.ReadAllText(path));

    /// <summary>
    /// Completes a layer. Values from the file win; the rest comes from the catalogue. Without
    /// <c>alignmentDeg</c>, rows run along the wind and wave crests run across it.
    /// </summary>
    public ResolvedCloudLayer Resolve(in CloudLayerSpec layer, CloudType type, double windDirectionDeg)
    {
        CloudTypeSpec spec = this[type];
        CloudLayerDetail? detail = layer.Detail;

        // Typical variations fit typical clouds. A thin layer must not vary more than it is thick.
        double limit = 0.25 * (layer.TopMslM - layer.BaseMslM);
        double alignment = detail?.AlignmentDeg
            ?? windDirectionDeg + (spec.Organisation == CloudOrganisation.Waves ? 90.0 : 0.0);
        return new ResolvedCloudLayer(
            type,
            layer.BaseMslM,
            layer.TopMslM,
            layer.Coverage,
            detail?.Density ?? 1.0,
            detail?.BaseVariationM ?? DeterministicMath.Min(spec.BaseVariationM, limit),
            detail?.TopVariationM ?? DeterministicMath.Min(spec.TopVariationM, limit),
            detail?.CellSizeKm ?? DefaultCellSizeKm(spec, layer.TopMslM - layer.BaseMslM),
            WeatherRegion.NormalizeDirection(alignment));
    }

    // A heap is about as wide as it is tall, so its cells grow with the thickness of the layer.
    private static double DefaultCellSizeKm(CloudTypeSpec spec, double thicknessM) =>
        spec.Family == CloudFamily.Heaps
            ? DeterministicMath.Clamp(
                spec.CellSizeKm.Typical * thicknessM / spec.ThicknessM.Typical, spec.CellSizeKm.Min, spec.CellSizeKm.Max)
            : spec.CellSizeKm.Typical;

    public static CloudTypeCatalog Parse(string json)
    {
        CloudCatalogDto dto;
        try
        {
            dto = JsonSerializer.Deserialize(json, CloudCatalogJsonContext.Default.CloudCatalogDto)
                ?? throw new InvalidDataException("Cloud catalogue is empty.");
        }
        catch (JsonException ex)
        {
            throw new InvalidDataException($"Cloud catalogue: {ex.Message}", ex);
        }

        Require(dto.Version == SupportedVersion, $"version must be {SupportedVersion} (got {dto.Version}).");

        var sourceIds = new HashSet<string>(StringComparer.Ordinal);
        var sources = new CloudValueSource[dto.Sources.Length];
        for (int i = 0; i < sources.Length; i++)
        {
            CloudSourceDto s = dto.Sources[i];
            Require(!string.IsNullOrWhiteSpace(s.Id) && sourceIds.Add(s.Id), $"source #{i} has no id or a duplicate id.");
            Require(!string.IsNullOrWhiteSpace(s.Title), $"source '{s.Id}' has no title.");
            Require(s.Id == EstimateSourceId || s.Url?.StartsWith("https://", StringComparison.Ordinal) == true,
                $"source '{s.Id}' needs an https address.");
            sources[i] = new CloudValueSource(s.Id, s.Title, s.Url);
        }

        var types = new CloudTypeSpec[CloudTypes.Count];
        foreach (CloudTypeDto row in dto.Types)
        {
            Require(CloudTypes.TryParse(row.Id, out CloudType type), $"unknown cloud type '{row.Id}'.");
            Require(types[(int)type - 1] is null, $"cloud type '{row.Id}' appears twice.");
            types[(int)type - 1] = Build(type, row, sourceIds);
        }

        for (int i = 0; i < types.Length; i++)
        {
            Require(types[i] is not null, $"cloud type '{CloudTypes.AllIds[i]}' is missing.");
        }

        return new CloudTypeCatalog(types, sources);
    }

    private static CloudTypeSpec Build(CloudType type, CloudTypeDto row, HashSet<string> sourceIds)
    {
        var used = new Dictionary<string, string>(StringComparer.Ordinal);

        void Cite(string field, string source)
        {
            Require(sourceIds.Contains(source), $"{row.Id}.{field}: unknown source '{source}'.");
            used.Add(field, source);
        }

        double Value(string field, CloudValueDto value, double min, double max)
        {
            Cite(field, value.Source);
            Require(value.Value >= min && value.Value <= max, $"{row.Id}.{field} must be in [{min}, {max}].");
            return value.Value;
        }

        CloudValueRange Range(string field, CloudRangeDto range, double min, double max)
        {
            Cite(field, range.Source);
            Require(range.Min >= min && range.Min <= range.Typical && range.Typical <= range.Max && range.Max <= max,
                $"{row.Id}.{field} must be ordered and in [{min}, {max}].");
            return new CloudValueRange(range.Min, range.Typical, range.Max);
        }

        double[] profile = row.VerticalProfile.Values;
        Cite("verticalProfile", row.VerticalProfile.Source);
        bool reachesOne = false;
        Require(profile.Length == ProfilePoints, $"{row.Id}.verticalProfile needs {ProfilePoints} values.");
        foreach (double p in profile)
        {
            Require(p >= 0.0 && p <= 1.0, $"{row.Id}.verticalProfile must be in [0, 1].");
            reachesOne |= p == 1.0;
        }

        Require(reachesOne, $"{row.Id}.verticalProfile must reach 1.");
        Require(!string.IsNullOrWhiteSpace(row.DisplayName) && !string.IsNullOrWhiteSpace(row.Abbreviation),
            $"{row.Id} needs displayName and abbreviation.");

        return new CloudTypeSpec(profile, used)
        {
            Type = type,
            DisplayName = row.DisplayName,
            Abbreviation = row.Abbreviation,
            Level = row.Level,
            Family = row.Family,
            Organisation = row.Organisation,
            Phase = row.Phase,
            BaseM = Range("baseM", row.BaseM, 0.0, 15_000.0),
            ThicknessM = Range("thicknessM", row.ThicknessM, 10.0, 15_000.0),
            CellSizeKm = Range("cellSizeKm", row.CellSizeKm, CloudLayerDetail.MinCellSizeKm, CloudLayerDetail.MaxCellSizeKm),
            WaterContentGm3 = Value("waterContentGm3", row.WaterContentGm3, 0.0001, 5.0),
            EffectiveRadiusUm = Value("effectiveRadiusUm", row.EffectiveRadiusUm, 1.0, 200.0),
            BaseVariationM = Value("baseVariationM", row.BaseVariationM, 0.0, CloudLayerDetail.MaxVariationM),
            TopVariationM = Value("topVariationM", row.TopVariationM, 0.0, CloudLayerDetail.MaxVariationM),
            RainRateMmH = Range("rainRateMmH", row.RainRateMmH, 0.0, 200.0),
            UpdraughtMs = Range("updraughtMs", row.UpdraughtMs, 0.0, 60.0),
            Turbulence = Value("turbulence", row.Turbulence, 0.0, 1.0),
        };
    }

    private static void Require(bool ok, string message)
    {
        if (!ok)
        {
            throw new InvalidDataException($"Cloud catalogue: {message}");
        }
    }
}

internal sealed class CloudCatalogDto
{
    public required int Version { get; init; }
    public required CloudSourceDto[] Sources { get; init; }
    public required CloudTypeDto[] Types { get; init; }
}

internal sealed class CloudSourceDto
{
    public required string Id { get; init; }
    public required string Title { get; init; }
    public string? Url { get; init; }
}

internal sealed class CloudValueDto
{
    public required double Value { get; init; }
    public required string Source { get; init; }
    public string? Note { get; init; }
}

internal sealed class CloudRangeDto
{
    public required double Min { get; init; }
    public required double Typical { get; init; }
    public required double Max { get; init; }
    public required string Source { get; init; }
    public string? Note { get; init; }
}

internal sealed class CloudProfileDto
{
    public required double[] Values { get; init; }
    public required string Source { get; init; }
    public string? Note { get; init; }
}

internal sealed class CloudTypeDto
{
    public required string Id { get; init; }
    public required string DisplayName { get; init; }
    public required string Abbreviation { get; init; }
    public required CloudLevel Level { get; init; }
    public required CloudFamily Family { get; init; }
    public required CloudOrganisation Organisation { get; init; }
    public required CloudPhase Phase { get; init; }
    public required CloudRangeDto BaseM { get; init; }
    public required CloudRangeDto ThicknessM { get; init; }
    public required CloudRangeDto CellSizeKm { get; init; }
    public required CloudValueDto WaterContentGm3 { get; init; }
    public required CloudValueDto EffectiveRadiusUm { get; init; }
    public required CloudProfileDto VerticalProfile { get; init; }
    public required CloudValueDto BaseVariationM { get; init; }
    public required CloudValueDto TopVariationM { get; init; }
    public required CloudRangeDto RainRateMmH { get; init; }
    public required CloudRangeDto UpdraughtMs { get; init; }
    public required CloudValueDto Turbulence { get; init; }
}

[JsonSerializable(typeof(CloudCatalogDto))]
[JsonSourceGenerationOptions(
    PropertyNamingPolicy = JsonKnownNamingPolicy.CamelCase,
    UseStringEnumConverter = true,
    RespectNullableAnnotations = true,
    UnmappedMemberHandling = JsonUnmappedMemberHandling.Disallow)]
internal partial class CloudCatalogJsonContext : JsonSerializerContext;
