namespace IronSkies.FlightModel.Atmosphere;

/// <summary>
/// Optional layer data of weather schema version 3 (spec 0082). A missing value is
/// <see langword="null"/>; <see cref="CloudTypeCatalog.Resolve"/> fills it from the catalogue.
/// Kept as a reference beside <see cref="CloudLayerSpec"/>, so old layers and the averaged
/// layers of a weather sample cost nothing extra.
/// </summary>
public sealed record CloudLayerDetail
{
    public const double MaxDensity = 3.0;
    public const double MaxVariationM = 5_000.0;
    public const double MinCellSizeKm = 0.02;
    public const double MaxCellSizeKm = 100.0;

    public CloudLayerDetail(
        CloudType? type = null,
        double? density = null,
        double? baseVariationM = null,
        double? topVariationM = null,
        double? cellSizeKm = null,
        double? alignmentDeg = null)
    {
        if (type is not null && !CloudTypes.IsDefined(type.Value))
        {
            throw new ArgumentOutOfRangeException(nameof(type), $"Unknown cloud type {(int)type.Value}.");
        }

        Require(density is null || (density > 0.0 && density <= MaxDensity),
            nameof(density), $"density must be above 0 and at most {MaxDensity}.");
        Require(IsVariation(baseVariationM),
            nameof(baseVariationM), $"baseVariationM must be in [0, {MaxVariationM}] metres.");
        Require(IsVariation(topVariationM),
            nameof(topVariationM), $"topVariationM must be in [0, {MaxVariationM}] metres.");
        Require(cellSizeKm is null || (cellSizeKm >= MinCellSizeKm && cellSizeKm <= MaxCellSizeKm),
            nameof(cellSizeKm), $"cellSizeKm must be in [{MinCellSizeKm}, {MaxCellSizeKm}] kilometres.");
        Require(alignmentDeg is null || (alignmentDeg >= 0.0 && alignmentDeg <= 360.0),
            nameof(alignmentDeg), "alignmentDeg must be in [0, 360] degrees.");

        Type = type;
        Density = density;
        BaseVariationM = baseVariationM;
        TopVariationM = topVariationM;
        CellSizeKm = cellSizeKm;
        AlignmentDeg = alignmentDeg;
    }

    public CloudType? Type { get; }

    /// <summary>Factor on the water content of the type; 1 is the catalogue value.</summary>
    public double? Density { get; }

    /// <summary>How far the base rises and falls around <see cref="CloudLayerSpec.BaseMslM"/>.</summary>
    public double? BaseVariationM { get; }

    /// <summary>How far tops rise and fall around <see cref="CloudLayerSpec.TopMslM"/>.</summary>
    public double? TopVariationM { get; }

    /// <summary>Size of one cloud, cell or wave.</summary>
    public double? CellSizeKm { get; }

    /// <summary>Compass direction in which rows or wave crests run (90 and 270 are the same).</summary>
    public double? AlignmentDeg { get; }

    // Comparisons with NaN are false, so NaN and infinity fail every check above.
    private static bool IsVariation(double? value) =>
        value is null || (value >= 0.0 && value <= MaxVariationM);

    private static void Require(bool ok, string name, string message)
    {
        if (!ok)
        {
            throw new ArgumentOutOfRangeException(name, message);
        }
    }
}

/// <summary>One layer with every value present, ready for the cloud field.</summary>
public readonly record struct ResolvedCloudLayer(
    CloudType Type,
    double BaseMslM,
    double TopMslM,
    double Coverage,
    double Density,
    double BaseVariationM,
    double TopVariationM,
    double CellSizeKm,
    double AlignmentDeg);
