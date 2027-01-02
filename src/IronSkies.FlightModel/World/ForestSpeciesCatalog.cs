using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.World;

/// <summary>European woodland ecological region for species mix resolution (spec 0079).</summary>
public enum ForestRegion
{
    CentralEurope = 0,
    England = 1,
    Normandy = 2,
    Alps = 3,
    TropicalPacific = 4,
    TemperatePacific = 5,
    SouthernTemperate = 6,
}

/// <summary>
/// Botanical crown proportions and seasonal classification for one of the 11 Spec 0079
/// European tree species. Visual/streaming metadata only — never read by flight physics.
/// </summary>
public readonly record struct ForestSpeciesProfile(
    int Index,
    string Id,
    bool IsDeciduous,
    bool IsConifer,
    double HeightMeters,
    double CrownWidthMeters,
    double TrunkRadiusMeters,
    double TrunkFraction,
    int LeafAtlasBaseCell,
    int ImpostorAtlasColumn);

/// <summary>
/// Engine-free, deterministic, zero-allocation catalog of all 11 European tree species
/// (spec 0079): beech, oak, spruce, Scots pine, silver fir, birch, elm, ash, lime,
/// orchard apple, and Lombardy poplar, each with 3 distinct crown shape variants and
/// regional species-mix tables (England, Normandy, Central Europe, Alps).
/// </summary>
public static class ForestSpeciesCatalog
{
    public const int Beech = 0;
    public const int Oak = 1;
    public const int Spruce = 2;
    public const int ScotsPine = 3;
    public const int SilverFir = 4;
    public const int Birch = 5;
    public const int Elm = 6;
    public const int Ash = 7;
    public const int Lime = 8;
    public const int OrchardApple = 9;
    public const int Poplar = 10;
    public const int CoconutPalm = 11;
    public const int TropicalEmergent = 12;
    public const int TropicalCanopy = 13;
    public const int TropicalMangrove = 14;

    /// <summary>Ten European forest/woodland species (0..9); Poplar (10) stays on roadside avenues.</summary>
    public const int ForestSpeciesCount = 10;

    /// <summary>Total supported species including Poplar (10) and Tropical Pacific archetypes (11..14).</summary>
    public const int TotalSpeciesCount = 15;

    /// <summary>Distinct near-LOD0 crown silhouettes per species (spec 0079).</summary>
    public const int CrownVariantCount = 3;

    /// <summary>Shader normalization ceiling for per-instance tree height in INSTANCE_CUSTOM.w.</summary>
    public const double ShaderHeightScaleMeters = 40.0;

    public static bool IsTropicalSpecies(int speciesIndex) =>
        speciesIndex is CoconutPalm or TropicalEmergent or TropicalCanopy or TropicalMangrove;

    private static readonly ForestSpeciesProfile[] Profiles =
    {
        new(Beech,            "beech",             true,  false, 27.5, 14.5, 0.42, 0.30, 0,  0),
        new(Oak,              "oak",               true,  false, 23.0, 16.0, 0.56, 0.25, 2,  1),
        new(Spruce,           "spruce",            false, true,  33.0,  9.2, 0.34, 0.14, 4,  2),
        new(ScotsPine,        "pine",              false, true,  26.0, 11.4, 0.38, 0.46, 6,  3),
        new(SilverFir,        "fir",               false, true,  34.0,  8.6, 0.32, 0.12, 8,  4),
        new(Birch,            "birch",             true,  false, 19.5,  8.8, 0.22, 0.34, 10, 5),
        new(Elm,              "elm",               true,  false, 26.5, 13.8, 0.46, 0.28, 0,  1),
        new(Ash,              "ash",               true,  false, 25.0, 12.6, 0.36, 0.32, 10, 0),
        new(Lime,             "lime",              true,  false, 24.0, 13.6, 0.44, 0.22, 2,  0),
        new(OrchardApple,     "orchard_apple",     true,  false,  9.2,  8.4, 0.26, 0.22, 2,  1),
        new(Poplar,           "poplar",            true,  false, 25.0,  4.4, 0.34, 0.14, 0,  6),
        new(CoconutPalm,      "coconut_palm",      false, false, 18.5,  9.6, 0.21, 0.76, 10, 5),
        new(TropicalEmergent, "tropical_emergent", false, false, 36.0, 21.0, 0.64, 0.52, 2,  1),
        new(TropicalCanopy,   "tropical_canopy",   false, false, 25.0, 16.5, 0.44, 0.36, 0,  0),
        new(TropicalMangrove, "tropical_mangrove", false, false, 12.5, 12.4, 0.32, 0.22, 2,  1),
    };

    public static ref readonly ForestSpeciesProfile GetProfile(int speciesIndex)
    {
        int clamped = speciesIndex < 0 ? 0 : (speciesIndex >= Profiles.Length ? Profiles.Length - 1 : speciesIndex);
        return ref Profiles[clamped];
    }

    public static bool IsDeciduous(int speciesIndex) =>
        GetProfile(speciesIndex).IsDeciduous;

    public static bool IsConifer(int speciesIndex) =>
        GetProfile(speciesIndex).IsConifer;

    public static double NominalHeightMeters(int speciesIndex) =>
        GetProfile(speciesIndex).HeightMeters;

    public static double CrownWidthMeters(int speciesIndex) =>
        GetProfile(speciesIndex).CrownWidthMeters;

    public static double EncodeShaderHeight(double heightMeters) =>
        DeterministicMath.Clamp(heightMeters / ShaderHeightScaleMeters, 0.04, 1.0);

    public static double EncodeShaderSpecies(int speciesIndex) =>
        DeterministicMath.Clamp(speciesIndex / (double)TotalSpeciesCount, 0.0, 1.0);

    public static int PickCrownVariant(uint hash) =>
        (int)((hash ^ (hash >> 11)) % (uint)CrownVariantCount);

    /// <summary>
    /// Fast deterministic UTM30 local-metre to (longitude, latitude) degrees conversion
    /// matching <c>terrain_common.gdshaderinc</c>'s origin (<c>49.17° N, -0.37° E</c>).
    /// </summary>
    public static (double LonDeg, double LatDeg) ApproxLonLatFromLocalMeters(double eastMeters, double northMeters)
    {
        double lat = 49.17 + northMeters / 111320.0;
        double cosLat = DeterministicMath.Max(
            DeterministicMath.Cos(lat * DeterministicMath.DegToRad),
            0.1);
        double lon = -0.37 + eastMeters / (111320.0 * cosLat);
        return (lon, lat);
    }

    /// <summary>
    /// Classifies a global location into its ecological region for Spec 0079/0193 species mixes.
    /// Preserves Europe and Tropical Pacific classifications bit-for-bit while routing Japan/Korea/
    /// North Pacific and Southern Hemisphere temperate latitudes to non-European mixes.
    /// </summary>
    public static ForestRegion ClassifyRegion(double lonDeg, double latDeg, double elevMeters)
    {
        if (double.IsFinite(latDeg) && DeterministicMath.Abs(latDeg) <= 23.5)
        {
            return ForestRegion.TropicalPacific;
        }

        double lon = GlobalBiomeModel.WrapLonDeg(lonDeg);
        bool inEuropeLonLat = latDeg >= 35.0 && latDeg <= 72.0 && lon >= -25.0 && lon <= 45.0;

        if ((inEuropeLonLat && elevMeters >= 580.0)
            || (latDeg >= 45.2 && latDeg <= 48.2 && lon >= 5.5 && lon <= 16.5 && elevMeters >= 420.0))
        {
            return ForestRegion.Alps;
        }

        if (latDeg >= 49.9 && latDeg <= 56.5 && lon >= -6.2 && lon <= 2.2)
        {
            return ForestRegion.England;
        }

        if (latDeg >= 47.6 && latDeg <= 49.95 && lon >= -4.8 && lon <= 1.8)
        {
            return ForestRegion.Normandy;
        }

        if (double.IsFinite(latDeg) && latDeg < -23.5)
        {
            return ForestRegion.SouthernTemperate;
        }

        if (double.IsFinite(latDeg) && latDeg > 23.5 && (lon >= 100.0 || lon <= -100.0))
        {
            return ForestRegion.TemperatePacific;
        }

        return ForestRegion.CentralEurope;
    }

    /// <summary>
    /// Deterministically expands a 6-species <c>ISF1</c> base species (0..5) into the full
    /// 10-species woodland catalog (0..9) using regional ecological mix tables for England,
    /// Normandy, Central Europe/Rhineland, and the Alps. Preserves conifer vs deciduous class.
    /// </summary>
    public static int ResolveRegionalSpecies(
        int baseTileSpecies,
        double lonDeg,
        double latDeg,
        double elevMeters,
        uint hash,
        bool isSwamp)
    {
        int roll = (int)((hash ^ (hash >> 7)) % 100u);
        ForestRegion region = ClassifyRegion(lonDeg, latDeg, elevMeters);
        if (region == ForestRegion.TropicalPacific)
        {
            if (isSwamp || elevMeters < 4.5)
            {
                return roll < 54 ? TropicalMangrove : (roll < 86 ? CoconutPalm : TropicalCanopy);
            }

            if (elevMeters < 42.0)
            {
                // Coastal flats, sandy bays & Lunga Point / Munda coconut groves.
                return roll < 38 ? CoconutPalm : roll < 74 ? TropicalCanopy : roll < 92 ? TropicalEmergent : TropicalMangrove;
            }

            if (elevMeters < 160.0)
            {
                return roll < 56 ? TropicalCanopy : roll < 90 ? TropicalEmergent : CoconutPalm;
            }

            // Volcanic ridges, valleys, and montane rainforest up to 2,700 m.
            return roll < 62 ? TropicalCanopy : TropicalEmergent;
        }

        if (baseTileSpecies is Spruce or ScotsPine or SilverFir)
        {
            return baseTileSpecies;
        }

        if (isSwamp)
        {
            // Wet valley woods: birch, ash, oak/willow-like airy broadleaf.
            return roll < 58 ? Birch : (roll < 82 ? Ash : Oak);
        }
        if (baseTileSpecies == Birch)
        {
            return region switch
            {
                ForestRegion.England or ForestRegion.Normandy => roll < 76 ? Birch : Ash,
                _ => roll < 86 ? Birch : Ash,
            };
        }

        if (baseTileSpecies == Oak)
        {
            return region switch
            {
                ForestRegion.England => roll < 46 ? Oak : roll < 72 ? Elm : roll < 86 ? Ash : roll < 94 ? Lime : OrchardApple,
                ForestRegion.Normandy => roll < 44 ? Oak : roll < 68 ? Elm : roll < 82 ? Ash : roll < 90 ? Lime : OrchardApple,
                ForestRegion.Alps => roll < 50 ? Beech : roll < 74 ? Ash : roll < 90 ? Birch : Oak,
                ForestRegion.TemperatePacific => roll < 48 ? Oak : roll < 72 ? Beech : roll < 86 ? Ash : Birch,
                ForestRegion.SouthernTemperate => roll < 58 ? Oak : roll < 82 ? Beech : Birch,
                _ => roll < 54 ? Oak : roll < 72 ? Lime : roll < 86 ? Ash : roll < 95 ? Elm : Beech,
            };
        }

        // Base Beech (0) or fallback broadleaf.
        return region switch
        {
            ForestRegion.England => roll < 44 ? Beech : roll < 66 ? Elm : roll < 82 ? Ash : roll < 94 ? Lime : Oak,
            ForestRegion.Normandy => roll < 46 ? Beech : roll < 68 ? Elm : roll < 84 ? Lime : roll < 94 ? Ash : OrchardApple,
            ForestRegion.Alps => roll < 62 ? Beech : roll < 82 ? Ash : Birch,
            ForestRegion.TemperatePacific => roll < 54 ? Beech : roll < 78 ? Oak : roll < 90 ? Birch : Ash,
            ForestRegion.SouthernTemperate => roll < 62 ? Beech : roll < 88 ? Oak : Birch,
            _ => roll < 56 ? Beech : roll < 74 ? Lime : roll < 88 ? Ash : roll < 96 ? Oak : Elm,
        };
    }

    /// <summary>
    /// Resolves an emergent hedgerow tree species (Oak, Elm, Ash, Orchard Apple, Lime, Beech, Birch)
    /// matching historical 1940s England/Normandy hedgerows and European farmland borders.
    /// </summary>
    public static int ResolveHedgerowTreeSpecies(
        double lonDeg,
        double latDeg,
        double elevMeters,
        uint hash)
    {
        int roll = (int)((hash ^ (hash >> 9)) % 100u);
        ForestRegion region = ClassifyRegion(lonDeg, latDeg, elevMeters);
        return region switch
        {
            ForestRegion.Normandy => roll < 36 ? Oak : roll < 62 ? Elm : roll < 78 ? Ash : roll < 90 ? OrchardApple : roll < 96 ? Beech : Lime,
            ForestRegion.England => roll < 36 ? Oak : roll < 66 ? Elm : roll < 82 ? Ash : roll < 90 ? OrchardApple : roll < 96 ? Lime : Beech,
            ForestRegion.Alps => roll < 38 ? Beech : roll < 64 ? Ash : roll < 84 ? Birch : Spruce,
            ForestRegion.TemperatePacific => roll < 40 ? Oak : roll < 68 ? Beech : roll < 84 ? Birch : ScotsPine,
            ForestRegion.SouthernTemperate => roll < 48 ? Beech : roll < 78 ? Oak : Birch,
            _ => roll < 38 ? Oak : roll < 58 ? Lime : roll < 76 ? Ash : roll < 88 ? Elm : roll < 95 ? Beech : OrchardApple,
        };
    }
}
