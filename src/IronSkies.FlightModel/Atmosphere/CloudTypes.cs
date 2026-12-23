using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Atmosphere;

/// <summary>
/// The 18 cloud types of ADR-0041. The numbers are part of the network and save format
/// (spec 0082 step 11): never renumber them, only append.
/// </summary>
public enum CloudType : byte
{
    Fog = 1,
    Stratus = 2,
    StratusFractus = 3,
    Stratocumulus = 4,
    StratocumulusRolls = 5,
    CumulusHumilis = 6,
    CumulusStreets = 7,
    CumulusMediocris = 8,
    CumulusCongestus = 9,
    Cumulonimbus = 10,
    CumulonimbusIncus = 11,
    Nimbostratus = 12,
    Altostratus = 13,
    Altocumulus = 14,
    AltocumulusLenticularis = 15,
    Cirrus = 16,
    Cirrocumulus = 17,
    Cirrostratus = 18,
}

/// <summary>Text ids used in JSON files, and small facts that do not need the catalogue.</summary>
public static class CloudTypes
{
    public const int Count = 18;

    private static readonly string[] Ids =
    [
        "fog", "stratus", "stratus-fractus", "stratocumulus", "stratocumulus-rolls",
        "cumulus-humilis", "cumulus-streets", "cumulus-mediocris", "cumulus-congestus",
        "cumulonimbus", "cumulonimbus-incus", "nimbostratus", "altostratus", "altocumulus",
        "altocumulus-lenticularis", "cirrus", "cirrocumulus", "cirrostratus",
    ];

    /// <summary>All ids in enum order, for messages and tools.</summary>
    public static IReadOnlyList<string> AllIds => Ids;

    public static bool IsDefined(CloudType type) => (int)type is >= 1 and <= Count;

    public static string IdOf(CloudType type) =>
        IsDefined(type)
            ? Ids[(int)type - 1]
            : throw new ArgumentOutOfRangeException(nameof(type), $"Unknown cloud type {(int)type}.");

    public static bool TryParse(string? id, out CloudType type)
    {
        string trimmed = id?.Trim() ?? "";
        for (int i = 0; i < Ids.Length; i++)
        {
            if (string.Equals(Ids[i], trimmed, StringComparison.OrdinalIgnoreCase))
            {
                type = (CloudType)(i + 1);
                return true;
            }
        }

        type = default;
        return false;
    }

    public static bool IsStorm(CloudType type) =>
        type is CloudType.Cumulonimbus or CloudType.CumulonimbusIncus;
}

/// <summary>
/// Gives a type to layers from files that do not name one (schema versions 1 and 2). It follows
/// the thresholds of <see cref="VolumetricCloudModel.ClassifyMorphology"/>, so an old preset
/// keeps the kind of sky it has today. Streets, rolls, scud and wave clouds are never guessed:
/// the old format holds nothing that tells them apart.
/// </summary>
public static class CloudTypeClassifier
{
    public const double MidBandBaseM = 2_500.0;
    public const double HighBandBaseM = 6_000.0;

    /// <summary>A layer that starts this close to sea level is fog rather than stratus.</summary>
    public const double FogBaseMaxM = 60.0;

    /// <summary>Cumulus thicker than this is towering cumulus.</summary>
    public const double ToweringThicknessM = 2_600.0;

    /// <summary>Cumulus thicker than this, or covering more than a third of the sky, is broken cumulus.</summary>
    public const double BrokenThicknessM = 1_000.0;

    /// <summary>Storms that reach this height have an anvil.</summary>
    public const double AnvilTopM = 8_000.0;

    private const double StormActivity = 0.45;

    /// <summary>
    /// Writes one type per layer. A type named in the file always wins. The layers of one place
    /// belong together: old files split a thunderstorm into a low and a middle layer, and both
    /// get the same storm type.
    /// </summary>
    public static void Classify(
        ReadOnlySpan<CloudLayerSpec> layers,
        double precipitationIntensity,
        double thunderstormActivity,
        Span<CloudType> types)
    {
        if (types.Length < layers.Length)
        {
            throw new ArgumentException("One result per layer is needed.", nameof(types));
        }

        double stormTop = 0.0;
        for (int i = 0; i < layers.Length; i++)
        {
            if (layers[i].Detail?.Type is null && IsStormLayer(layers[i], thunderstormActivity))
            {
                stormTop = DeterministicMath.Max(stormTop, layers[i].TopMslM);
            }
        }

        CloudType storm = stormTop >= AnvilTopM ? CloudType.CumulonimbusIncus : CloudType.Cumulonimbus;
        for (int i = 0; i < layers.Length; i++)
        {
            types[i] = layers[i].Detail?.Type
                ?? (IsStormLayer(layers[i], thunderstormActivity)
                    ? storm
                    : ClassifyCalm(layers[i], precipitationIntensity, thunderstormActivity));
        }
    }

    private static bool IsStormLayer(in CloudLayerSpec layer, double thunder) =>
        layer.BaseMslM < HighBandBaseM && (layer.IsStormCell || thunder >= StormActivity);

    private static CloudType ClassifyCalm(in CloudLayerSpec layer, double precipitation, double thunder)
    {
        double cover = layer.Coverage;
        double thickness = layer.TopMslM - layer.BaseMslM;
        if (layer.BaseMslM >= HighBandBaseM)
        {
            return cover < 0.35 ? CloudType.Cirrus
                : cover <= 0.65 ? CloudType.Cirrocumulus
                : CloudType.Cirrostratus;
        }

        if (layer.BaseMslM >= MidBandBaseM)
        {
            return cover >= 0.65 || (precipitation > 0.30 && cover >= 0.42)
                ? CloudType.Altostratus
                : CloudType.Altocumulus;
        }

        if (layer.BaseMslM < 550.0 && thickness < 950.0)
        {
            return layer.BaseMslM <= FogBaseMaxM ? CloudType.Fog : CloudType.Stratus;
        }

        if (cover > 0.78 && precipitation > 0.35 && thunder < 0.30)
        {
            return CloudType.Nimbostratus;
        }

        if (cover >= 0.52)
        {
            return CloudType.Stratocumulus;
        }

        return thickness >= ToweringThicknessM ? CloudType.CumulusCongestus
            : thickness >= BrokenThicknessM || cover > 0.34 ? CloudType.CumulusMediocris
            : CloudType.CumulusHumilis;
    }
}
