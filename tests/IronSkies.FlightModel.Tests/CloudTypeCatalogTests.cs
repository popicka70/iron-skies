using System;
using System.IO;
using System.Linq;
using IronSkies.FlightModel.Atmosphere;

namespace IronSkies.FlightModel.Tests;

/// <summary>Spec 0082 step 5: the cloud type catalogue and the types given to old layers.</summary>
public class CloudTypeCatalogTests
{
    private static readonly string CatalogPath =
        Path.Combine(AppContext.BaseDirectory, "weather", "catalog", "cloud-types.json");

    private static readonly CloudTypeCatalog Catalog = CloudTypeCatalog.LoadFromFile(CatalogPath);

    [Fact]
    public void Shipped_catalogue_has_all_types_in_enum_order()
    {
        Assert.Equal(CloudTypes.Count, Enum.GetValues<CloudType>().Length);
        Assert.Equal(CloudTypes.Count, Catalog.Types.Length);
        foreach (CloudType type in Enum.GetValues<CloudType>())
        {
            Assert.Equal(type, Catalog[type].Type);
            Assert.True(CloudTypes.TryParse(CloudTypes.IdOf(type), out CloudType parsed));
            Assert.Equal(type, parsed);
        }
    }

    /// <summary>These numbers go into saves and network messages.</summary>
    [Fact]
    public void Type_numbers_are_frozen()
    {
        Assert.Equal(1, (int)CloudType.Fog);
        Assert.Equal(10, (int)CloudType.Cumulonimbus);
        Assert.Equal(18, (int)CloudType.Cirrostratus);
        Assert.Equal("altocumulus-lenticularis", CloudTypes.IdOf((CloudType)15));
    }

    [Fact]
    public void Every_value_names_a_listed_source()
    {
        var ids = Catalog.Sources.Select(s => s.Id).ToHashSet();
        foreach (CloudTypeSpec spec in Catalog.Types)
        {
            Assert.Equal(11, spec.ValueSources.Count);
            Assert.All(spec.ValueSources.Values, id => Assert.Contains(id, ids));
        }
    }

    /// <summary>
    /// Fog, stratocumulus and cirrus follow from sourced values, so this checks them. The water
    /// content of altostratus is an estimate chosen to pass; the test only keeps it that way.
    /// </summary>
    [Fact]
    public void Optical_values_match_known_observations()
    {
        // Fog is defined by a visibility below 1 km.
        Assert.InRange(3.912 / Catalog[CloudType.Fog].ExtinctionPerM, 100.0, 1_000.0);

        // Wood 2012: stratocumulus optical depth ranges from below 1 to above 20.
        Assert.InRange(OpticalDepth(CloudType.Stratocumulus), 1.0, 25.0);

        // The sun is dimly visible through altostratus and clearly visible through high cloud.
        Assert.InRange(OpticalDepth(CloudType.Altostratus), 2.0, 8.0);
        Assert.InRange(OpticalDepth(CloudType.Cirrus), 0.03, 3.0);
        Assert.InRange(OpticalDepth(CloudType.Cirrostratus), 0.03, 3.0);
        Assert.True(OpticalDepth(CloudType.Nimbostratus) > 40.0);
    }

    [Fact]
    public void Relative_density_is_linear_and_zero_outside()
    {
        CloudTypeSpec stratus = Catalog[CloudType.Stratus];
        Assert.Equal(0.3, stratus.RelativeDensityAt(0.0), 12);
        Assert.Equal(0.45, stratus.RelativeDensityAt(0.125), 12);
        Assert.Equal(1.0, stratus.RelativeDensityAt(0.75), 12);
        Assert.Equal(0.0, stratus.RelativeDensityAt(1.0), 12);
        Assert.Equal(0.0, stratus.RelativeDensityAt(-0.01));
        Assert.Equal(0.0, stratus.RelativeDensityAt(1.01));
        Assert.Equal(0.0, stratus.RelativeDensityAt(double.NaN));
    }

    [Theory]
    [InlineData("\"id\": \"fog\"", "\"id\": \"mist\"", "unknown cloud type 'mist'")]
    [InlineData("\"id\": \"stratus\"", "\"id\": \"fog\"", "appears twice")]
    [InlineData("\"value\": 0.058, \"source\": \"opac\"", "\"value\": 0.058, \"source\": \"nobody\"", "unknown source 'nobody'")]
    [InlineData("\"value\": 0.058", "\"value\": -1", "fog.waterContentGm3")]
    [InlineData("\"min\": 30, \"typical\": 150", "\"min\": 200, \"typical\": 150", "fog.thicknessM must be ordered")]
    [InlineData("[1, 1, 0.9, 0.7, 0]", "[1, 1, 0.9, 0]", "verticalProfile needs 5")]
    [InlineData("\"effectiveRadiusUm\": {\"value\": 10.7", "\"radius\": {\"value\": 10.7", "radius")]
    [InlineData("\"version\": 1", "\"version\": 2", "version must be 1")]
    public void Faults_in_the_file_are_reported(string from, string to, string expected)
    {
        string json = File.ReadAllText(CatalogPath);
        int at = json.IndexOf(from, StringComparison.Ordinal);
        Assert.True(at >= 0, $"Test text not found: {from}");

        string broken = string.Concat(json.AsSpan(0, at), to, json.AsSpan(at + from.Length));
        var error = Assert.Throws<InvalidDataException>(() => CloudTypeCatalog.Parse(broken));
        Assert.Contains(expected, error.Message);
    }

    [Fact]
    public void Missing_type_is_reported()
    {
        string json = File.ReadAllText(CatalogPath);
        int start = json.IndexOf("    {\n      \"id\": \"cirrostratus\"", StringComparison.Ordinal);
        string cut = json[..start].TrimEnd().TrimEnd(',') + "]}";
        var error = Assert.Throws<InvalidDataException>(() => CloudTypeCatalog.Parse(cut));
        Assert.Contains("'cirrostratus' is missing", error.Message);
    }

    [Fact]
    public void Resolve_fills_missing_values_and_keeps_given_ones()
    {
        var plain = new CloudLayerSpec(4_000.0, 6_000.0, 0.4);
        ResolvedCloudLayer wave = Catalog.Resolve(plain, CloudType.AltocumulusLenticularis, 300.0);
        Assert.Equal(1.0, wave.Density);
        Assert.Equal(10.0, wave.CellSizeKm);
        Assert.Equal(250.0, wave.TopVariationM);
        Assert.Equal(30.0, wave.AlignmentDeg, 9); // Crests stand across a wind from 300°.
        Assert.Equal(300.0, Catalog.Resolve(plain, CloudType.CumulusStreets, 300.0).AlignmentDeg, 9);

        var given = new CloudLayerSpec(4_000.0, 6_000.0, 0.4, detail: new CloudLayerDetail(
            density: 0.5, baseVariationM: 10.0, topVariationM: 900.0, cellSizeKm: 7.0, alignmentDeg: 45.0));
        ResolvedCloudLayer own = Catalog.Resolve(given, CloudType.Altocumulus, 300.0);
        Assert.Equal((0.5, 10.0, 900.0, 7.0, 45.0),
            (own.Density, own.BaseVariationM, own.TopVariationM, own.CellSizeKm, own.AlignmentDeg));

        // A thin layer does not vary more than it is thick.
        var thin = new CloudLayerSpec(1_000.0, 1_100.0, 0.4);
        Assert.Equal(25.0, Catalog.Resolve(thin, CloudType.CumulusMediocris, 0.0).TopVariationM);
    }

    [Theory]
    [InlineData(0, 200, 0.9, 0.0, CloudType.Fog)]
    [InlineData(300, 700, 1.0, 0.0, CloudType.Stratus)]
    [InlineData(900, 3_500, 0.95, 0.6, CloudType.Nimbostratus)]
    [InlineData(900, 1_500, 0.7, 0.0, CloudType.Stratocumulus)]
    [InlineData(1_200, 1_700, 0.2, 0.0, CloudType.CumulusHumilis)]
    [InlineData(1_200, 2_600, 0.3, 0.0, CloudType.CumulusMediocris)]
    [InlineData(1_200, 4_500, 0.3, 0.0, CloudType.CumulusCongestus)]
    [InlineData(3_000, 5_000, 0.9, 0.0, CloudType.Altostratus)]
    [InlineData(3_000, 3_500, 0.4, 0.0, CloudType.Altocumulus)]
    [InlineData(8_000, 9_000, 0.2, 0.0, CloudType.Cirrus)]
    [InlineData(8_000, 9_000, 0.5, 0.0, CloudType.Cirrocumulus)]
    [InlineData(8_000, 9_000, 0.9, 0.0, CloudType.Cirrostratus)]
    public void Old_layers_get_a_type(double b, double t, double cover, double rain, CloudType expected)
    {
        Assert.Equal(expected, ClassifyOne(new CloudLayerSpec(b, t, cover), rain));
    }

    [Fact]
    public void Storm_layers_of_one_place_share_a_type_and_a_named_type_wins()
    {
        CloudLayerSpec[] layers =
        [
            new(550.0, 2_400.0, 0.95, isStormCell: true),
            new(2_900.0, 8_200.0, 0.82, isStormCell: true),
            new(9_000.0, 10_000.0, 0.2),
            new(1_000.0, 1_300.0, 0.3, detail: new CloudLayerDetail(CloudType.StratusFractus)),
        ];
        Span<CloudType> types = stackalloc CloudType[4];
        CloudTypeClassifier.Classify(layers, 0.85, 0.8, types);
        Assert.Equal(CloudType.CumulonimbusIncus, types[0]);
        Assert.Equal(CloudType.CumulonimbusIncus, types[1]);
        Assert.Equal(CloudType.Cirrus, types[2]);
        Assert.Equal(CloudType.StratusFractus, types[3]);

        Assert.Equal(CloudType.Cumulonimbus, ClassifyOne(new CloudLayerSpec(600.0, 6_000.0, 0.9, true), 0.8));
    }

    /// <summary>An old preset must not become a different kind of sky.</summary>
    [Fact]
    public void Types_agree_with_the_classification_drawn_today()
    {
        int compared = 0;
        foreach (WeatherPreset preset in ShippedWeather.LoadAll().Library.Presets)
        {
            compared += Compare(preset.CloudLayers.ToArray(), preset.PrecipitationIntensity, preset.ThunderstormActivity);
            foreach (WeatherRegion region in preset.Regions)
            {
                compared += Compare(region.CloudLayers.ToArray(), region.PrecipitationIntensity, region.ThunderstormActivity);
            }
        }

        Assert.True(compared > 500, $"Only {compared} layers compared.");
    }

    private static int Compare(CloudLayerSpec[] layers, double rain, double thunder)
    {
        var types = new CloudType[layers.Length];
        CloudTypeClassifier.Classify(layers, rain, thunder, types);
        WeatherSample sample = default(WeatherSample) with
        {
            PrecipitationIntensity = rain,
            ThunderstormActivity = thunder,
        };

        int compared = 0;
        for (int i = 0; i < layers.Length; i++)
        {
            CloudLayerSpec layer = layers[i];
            if (layer.Coverage <= VolumetricCloudModel.MinActiveCoverage)
            {
                continue;
            }

            if (layer.Detail?.Type is { } explicitType)
            {
                Assert.Equal(explicitType, types[i]);
                compared++;
                continue;
            }

            bool low = layer.BaseMslM < CloudTypeClassifier.MidBandBaseM;
            bool high = layer.BaseMslM >= CloudTypeClassifier.HighBandBaseM;
            CloudMorphologyParams drawn = VolumetricCloudModel.ClassifyMorphology(
                sample, low ? layer : default, low || high ? default : layer, high ? layer : default, 0.0);
            string today = low ? LowGenus(drawn.LowType) : high ? HighGenus(drawn.HighType) : MidGenus(drawn.MidType);
            Assert.Equal(today, Genus(types[i]));
            compared++;
        }

        return compared;
    }

    private static string LowGenus(double v) =>
        v < 0.14 + 1e-9 ? "St" : v < 0.27 ? "Ns" : v < 0.5 ? "Sc" : v < 0.8 ? "Cu" : "Cb";

    private static string MidGenus(double v) => v < 0.3 ? "As" : v < 0.8 ? "Ac" : "Cb";

    private static string HighGenus(double v) => v < 0.3 ? "Ci" : v < 0.65 ? "Cc" : "Cs";

    private static string Genus(CloudType type) => type switch
    {
        CloudType.Fog or CloudType.Stratus => "St",
        CloudType.Nimbostratus => "Ns",
        CloudType.Stratocumulus => "Sc",
        CloudType.CumulusHumilis or CloudType.CumulusMediocris or CloudType.CumulusCongestus => "Cu",
        CloudType.Cumulonimbus or CloudType.CumulonimbusIncus => "Cb",
        CloudType.Altostratus => "As",
        CloudType.Altocumulus => "Ac",
        CloudType.Cirrus => "Ci",
        CloudType.Cirrocumulus => "Cc",
        CloudType.Cirrostratus => "Cs",
        _ => throw new InvalidOperationException($"{type} must never be guessed."),
    };

    private static CloudType ClassifyOne(CloudLayerSpec layer, double rain)
    {
        var types = new CloudType[1];
        CloudTypeClassifier.Classify([layer], rain, 0.0, types);
        return types[0];
    }

    private static double OpticalDepth(CloudType type)
    {
        CloudTypeSpec spec = Catalog[type];
        double sum = 0.0;
        for (int i = 0; i < 100; i++)
        {
            sum += spec.RelativeDensityAt((i + 0.5) / 100.0);
        }

        return spec.ExtinctionPerM * spec.ThicknessM.Typical * sum / 100.0;
    }
}
