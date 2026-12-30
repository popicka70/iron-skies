using System;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.World;

/// <summary>
/// Five procedural ADR-0015 faceted angular rock outcrop archetypes (Spec 0167).
/// </summary>
public enum AlpineOutcropArchetype : byte
{
    CliffButtress = 0,
    RidgeTooth = 1,
    StratifiedLedge = 2,
    TalusBoulder = 3,
    MoorCrag = 4,
}

/// <summary>
/// Regional linear bedrock &amp; talus albedo palette and geomorphological thresholds
/// matched to the 10 verified European &amp; Atlas mountain ranges (ADR-0070 / Spec 0167).
/// </summary>
public readonly record struct AlpineLithologyPalette(
    AlpineRangeId Range,
    double PrimaryLinearR,
    double PrimaryLinearG,
    double PrimaryLinearB,
    double TalusLinearR,
    double TalusLinearG,
    double TalusLinearB,
    double StrataPreference,
    double CragElevationFloorMeters,
    bool EnableMoorCrags);

/// <summary>
/// Quality-scaled instance budgets and vertex-shrink fade ranges for <c>AlpineOutcropStreamer</c>.
/// </summary>
public readonly record struct AlpineOutcropQualityBudget(
    bool Enabled,
    int MaxButtresses,
    int MaxRidgeTeeth,
    int MaxStratifiedLedges,
    int MaxMoorCrags,
    int MaxBoulders,
    double ButtressFadeStartM,
    double ButtressFadeEndM,
    double CragFadeStartM,
    double CragFadeEndM,
    double BoulderFadeStartM,
    double BoulderFadeEndM,
    bool CastNearButtressShadows);

/// <summary>
/// Engine-free placement decision for a candidate terrain point (0 B).
/// </summary>
public readonly record struct AlpineOutcropCandidate(
    bool Valid,
    AlpineOutcropArchetype Archetype,
    double ScaleX,
    double ScaleY,
    double ScaleZ,
    double EmbedInwardMeters,
    double EmbedDownMeters,
    double YawRad,
    double NormalTiltWeight,
    double AlbedoLinearR,
    double AlbedoLinearG,
    double AlbedoLinearB,
    int RockLayer,
    bool HasStrata,
    double Seed01);

/// <summary>
/// Cached per-outcrop instance entry inside a 96 m cell of <see cref="AlpineOutcropCellCache"/>.
/// Stored independent of camera focus so interior cells reuse cached placements across boundaries.
/// </summary>
public struct CachedAlpineOutcropItem
{
    public AlpineOutcropArchetype Archetype;
    public float OffsetEastM;
    public float OffsetNorthM;
    public float GroundY;
    public float OutwardE;
    public float OutwardN;
    public float NormalE;
    public float NormalN;
    public float NormalU;
    public float EmbedInwardM;
    public float EmbedDownM;
    public float YawRad;
    public float NormalTiltWeight;
    public float ScaleX;
    public float ScaleY;
    public float ScaleZ;
    public float AlbedoR;
    public float AlbedoG;
    public float AlbedoB;
    public byte RockLayer;
    public byte HasStrata;
    public float Seed01;
}

/// <summary>Cached 144 m x 144 m alpine outcrop cell metadata &amp; globe tangent basis.</summary>
public struct CachedAlpineOutcropCell
{
    public bool Valid;
    public int Gx;
    public int Gy;
    public int Revision;
    public bool IsEmpty;
    public double CellCenterE;
    public double CellCenterN;
    public Vec3 GlobeSurfaceOrigin;
    public Vec3 GlobeEast;
    public Vec3 GlobeUp;
    public Vec3 GlobeNorth;
    public int ItemCount;
}

/// <summary>
/// Engine-free, strictly <c>double</c> + <see cref="DeterministicMath"/>, zero-allocation model
/// for 3D faceted alpine cliff buttresses, ridge teeth, stratified ledges, talus boulders, and
/// moorland crags (ADR-0070 / Spec 0167).
/// </summary>
public static class AlpineOutcropModel
{
    public const int ArchetypeCount = 5;
    public const double CellSizeMeters = 96.0;
    public const int GridRadiusCells = 27; // 55 x 55 window (~2,592 m radius), fits 64 x 64 cache cleanly
    public const double MaxRingRadiusMeters = 2592.0;
    public const double MaxNearShadowRadiusMeters = 1200.0;
    public const int MaxNearShadowInstances = 256;

    /// <summary>Minimum slope (<c>sin(36.9°) ≈ 0.60</c>) for bare convex cliff buttresses and fractured spurs.</summary>
    public const double CliffMinSlopeSin = 0.60;

    /// <summary>Stricter cliff slope (<c>sin(44.4°) ≈ 0.70</c>) required to break through below timberline.</summary>
    public const double SubTreelineCliffMinSlopeSin = 0.70;

    /// <summary>Minimum sharp convex brow/rib Laplacian (m over 28 m stencil) so outcrops never scatter on smooth mid-walls or rounded shoulders.</summary>
    public const double CliffBrowMinConvexityMeters = 1.40;

    /// <summary>Talus boulder slope band (<c>18°..36°</c>, <c>sin 0.309..0.588</c>).</summary>
    public const double TalusMinSlopeSin = 0.309;
    public const double TalusMaxSlopeSin = 0.588;

    /// <summary>Minimum Laplacian convexity (m over 28 m 5-tap stencil) for summit/arête ridge teeth.</summary>
    public const double RidgeMinConvexityMeters = 2.0;

    /// <summary>Minimum slope (<c>sin(35.5°) ≈ 0.58</c>) for genuine steep rocky moorland crag ribs.</summary>
    public const double MoorCragMinSlopeSin = 0.58;

    /// <summary>High-altitude camera ceiling where outcrops begin fading out above surrounding mountain relief.</summary>
    public const double FadeStartAglMeters = 2400.0;
    public const double MaxVisibleAglMeters = 3600.0;

    // Fallback linear RGB bedrock & talus palettes matched 1:1 to Spec 0165 mountain_lithology.json (sRGB -> linear).
    private static readonly AlpineLithologyPalette[] Palettes =
    {
        // EuropeanFallback: sRGB base (0.44, 0.45, 0.46), scree (0.54, 0.54, 0.53)
        new(AlpineRangeId.EuropeanFallback,       0.162, 0.171, 0.179, 0.254, 0.254, 0.242, 0.12, 1300.0, false),
        // HighTatras: sRGB base (0.40, 0.41, 0.43), scree (0.51, 0.52, 0.53)
        new(AlpineRangeId.HighTatras,             0.133, 0.141, 0.156, 0.223, 0.233, 0.242, 0.00, 1550.0, false),
        // NorthernCalcareousAlps: sRGB base (0.55, 0.56, 0.55), scree (0.60, 0.60, 0.59)
        new(AlpineRangeId.NorthernCalcareousAlps, 0.262, 0.275, 0.262, 0.319, 0.319, 0.305, 0.76, 1700.0, false),
        // WesternAlpsGranite: sRGB base (0.34, 0.35, 0.38), scree (0.47, 0.47, 0.48)
        new(AlpineRangeId.WesternAlpsGranite,     0.095, 0.100, 0.119, 0.188, 0.188, 0.198, 0.00, 1900.0, false),
        // Dolomites: sRGB base (0.61, 0.58, 0.52), scree (0.63, 0.61, 0.57)
        new(AlpineRangeId.Dolomites,              0.330, 0.296, 0.233, 0.356, 0.330, 0.283, 0.86, 1900.0, false),
        // Pyrenees: sRGB base (0.54, 0.50, 0.42), scree (0.57, 0.54, 0.48)
        new(AlpineRangeId.Pyrenees,               0.254, 0.214, 0.148, 0.283, 0.254, 0.198, 0.84, 1950.0, false),
        // CarpathiansFagaras: sRGB base (0.39, 0.40, 0.38), scree (0.54, 0.54, 0.53)
        new(AlpineRangeId.CarpathiansFagaras,     0.127, 0.133, 0.119, 0.254, 0.254, 0.242, 0.32, 1650.0, true),
        // NorwegianFjordsScandes: cool blue-slate gneiss sRGB base (0.23, 0.25, 0.29), scree (0.49, 0.51, 0.53)
        new(AlpineRangeId.NorwegianFjordsScandes, 0.043, 0.051, 0.068, 0.205, 0.223, 0.242, 0.00,  140.0, true),
        // ScottishHighlands: dark slate/volcanic sRGB base (0.23, 0.23, 0.25), scree (0.36, 0.35, 0.36)
        new(AlpineRangeId.ScottishHighlands,      0.043, 0.043, 0.051, 0.107, 0.100, 0.107, 0.18,  380.0, true),
        // DinaricBalkanKarst: bright karst limestone sRGB base (0.69, 0.68, 0.64), scree (0.73, 0.72, 0.69)
        new(AlpineRangeId.DinaricBalkanKarst,     0.434, 0.420, 0.367, 0.491, 0.476, 0.434, 0.76,  900.0, false),
        // HighAtlas: terracotta/ochre sedimentary sRGB base (0.46, 0.33, 0.25), scree (0.54, 0.42, 0.32)
        new(AlpineRangeId.HighAtlas,              0.179, 0.089, 0.051, 0.254, 0.148, 0.084, 0.46, 1100.0, false),
    };

    public static int DominantRockLayer(in MountainLithologyCatalog.LithologyProfile lithology)
    {
        int arch = 0;
        double best = lithology.WeightGranite;
        if (lithology.WeightLimestone > best) { arch = 1; best = lithology.WeightLimestone; }
        if (lithology.WeightDarkGneiss > best) { arch = 2; best = lithology.WeightDarkGneiss; }
        if (lithology.WeightAridSedimentary > best) { arch = 3; }
        return arch;
    }

    public static int DefaultRockLayer(AlpineRangeId range) => range switch
    {
        AlpineRangeId.NorthernCalcareousAlps
            or AlpineRangeId.Dolomites
            or AlpineRangeId.Pyrenees
            or AlpineRangeId.DinaricBalkanKarst => 1,
        AlpineRangeId.NorwegianFjordsScandes
            or AlpineRangeId.ScottishHighlands => 2,
        AlpineRangeId.HighAtlas => 3,
        _ => 0,
    };

    public static ref readonly AlpineLithologyPalette GetPalette(AlpineRangeId range)
    {
        int idx = (int)range;
        if ((uint)idx >= (uint)Palettes.Length)
        {
            idx = 0;
        }

        return ref Palettes[idx];
    }

    public static AlpineOutcropQualityBudget BudgetForQuality(GraphicsQualityPreset preset) => preset switch
    {
        GraphicsQualityPreset.Low => new AlpineOutcropQualityBudget(
            Enabled: false,
            MaxButtresses: 0,
            MaxRidgeTeeth: 0,
            MaxStratifiedLedges: 0,
            MaxMoorCrags: 0,
            MaxBoulders: 0,
            ButtressFadeStartM: 0.0,
            ButtressFadeEndM: 0.0,
            CragFadeStartM: 0.0,
            CragFadeEndM: 0.0,
            BoulderFadeStartM: 0.0,
            BoulderFadeEndM: 0.0,
            CastNearButtressShadows: false),

        GraphicsQualityPreset.Medium => new AlpineOutcropQualityBudget(
            Enabled: true,
            MaxButtresses: 1200,
            MaxRidgeTeeth: 450,
            MaxStratifiedLedges: 400,
            MaxMoorCrags: 250,
            MaxBoulders: 1600,
            ButtressFadeStartM: 1150.0,
            ButtressFadeEndM: 1750.0,
            CragFadeStartM: 600.0,
            CragFadeEndM: 950.0,
            BoulderFadeStartM: 400.0,
            BoulderFadeEndM: 700.0,
            CastNearButtressShadows: false),

        GraphicsQualityPreset.High => new AlpineOutcropQualityBudget(
            Enabled: true,
            MaxButtresses: 2200,
            MaxRidgeTeeth: 750,
            MaxStratifiedLedges: 700,
            MaxMoorCrags: 450,
            MaxBoulders: 3000,
            ButtressFadeStartM: 1450.0,
            ButtressFadeEndM: 2150.0,
            CragFadeStartM: 750.0,
            CragFadeEndM: 1200.0,
            BoulderFadeStartM: 500.0,
            BoulderFadeEndM: 850.0,
            CastNearButtressShadows: false),

        _ => new AlpineOutcropQualityBudget(
            Enabled: true,
            MaxButtresses: 2800,
            MaxRidgeTeeth: 900,
            MaxStratifiedLedges: 800,
            MaxMoorCrags: 500,
            MaxBoulders: 4000,
            ButtressFadeStartM: 1600.0,
            ButtressFadeEndM: 2400.0,
            CragFadeStartM: 850.0,
            CragFadeEndM: 1350.0,
            BoulderFadeStartM: 550.0,
            BoulderFadeEndM: 950.0,
            CastNearButtressShadows: true),
    };

    public static int CellIndex(double coordMeters) =>
        (int)DeterministicMath.Floor(coordMeters / CellSizeMeters);

    public static uint HashCell(int gx, int gy, uint salt)
    {
        uint h = 2166136261u;
        h = (h ^ (uint)gx) * 16777619u;
        h ^= h >> 13;
        h = (h ^ (uint)gy) * 16777619u;
        h ^= h >> 13;
        h = (h ^ salt) * 16777619u;
        h ^= h >> 15;
        h *= 0x85EBCA6Bu;
        h ^= h >> 13;
        return h;
    }

    public static double Hash01(uint hash) => (hash & 0xFFFFFFu) / 16777216.0;

    /// <summary>
    /// Smooth camera-altitude fade envelope for alpine outcrops. Allows full visibility when
    /// flying across alpine valleys looking at nearby higher ridges, fading cleanly at high cruise.
    /// </summary>
    public static double ComputeAglFade(double aglMeters)
    {
        if (!double.IsFinite(aglMeters) || aglMeters <= FadeStartAglMeters)
        {
            return 1.0;
        }

        if (aglMeters >= MaxVisibleAglMeters)
        {
            return 0.0;
        }

        double t = (aglMeters - FadeStartAglMeters) / (MaxVisibleAglMeters - FadeStartAglMeters);
        t = DeterministicMath.Clamp(t, 0.0, 1.0);
        return 1.0 - t * t * (3.0 - 2.0 * t);
    }

    /// <summary>
    /// Ultra-fast flat-lowland rejection check using a cell's 5 coarse elevation samples (4 corners + center).
    /// Guarantees <c>0</c> instances and near-zero CPU over flat lowlands such as London or Normandy.
    /// </summary>
    public static bool CanCellContainOutcrops(
        in AlpineLithologyPalette palette,
        double h00,
        double h10,
        double h01,
        double h11,
        double hCenter)
    {
        double minH = DeterministicMath.Min(
            DeterministicMath.Min(h00, h10),
            DeterministicMath.Min(DeterministicMath.Min(h01, h11), hCenter));
        double maxH = DeterministicMath.Max(
            DeterministicMath.Max(h00, h10),
            DeterministicMath.Max(DeterministicMath.Max(h01, h11), hCenter));
        double relief = maxH - minH;

        if (maxH < palette.CragElevationFloorMeters * 0.72)
        {
            return false;
        }

        // Flat plateaux/valleys with < 14 m relief across 144 m (~5.5° max slope) never host cliffs/crags.
        return relief >= 14.0;
    }

    /// <summary>
    /// Computes slope sine, terrain outward normal, horizontal cliff-facing direction, and
    /// discrete Laplacian convexity from a 5-tap DEM stencil (0 B, strictly <see cref="DeterministicMath"/>).
    /// </summary>
    public static void AnalyzeStencil(
        double hCenter,
        double hEast,
        double hWest,
        double hNorth,
        double hSouth,
        double stepMeters,
        out double sinSlope,
        out double laplacianMeters,
        out double outwardE,
        out double outwardN,
        out double normalE,
        out double normalN,
        out double normalU)
    {
        double safeStep = double.IsFinite(stepMeters) && stepMeters > 1e-3 ? stepMeters : 28.0;
        double gx = (hEast - hWest) / (2.0 * safeStep);
        double gn = (hNorth - hSouth) / (2.0 * safeStep);
        double tanSq = gx * gx + gn * gn;
        double slopeTan = DeterministicMath.Sqrt(tanSq);
        double invNorm = 1.0 / DeterministicMath.Sqrt(1.0 + tanSq);

        sinSlope = slopeTan * invNorm;
        normalE = -gx * invNorm;
        normalN = -gn * invNorm;
        normalU = invNorm;
        laplacianMeters = hCenter - 0.25 * (hEast + hWest + hNorth + hSouth);

        if (slopeTan > 1e-5)
        {
            outwardE = -gx / slopeTan;
            outwardN = -gn / slopeTan;
        }
        else
        {
            outwardE = 0.0;
            outwardN = 1.0;
        }
    }

    /// <summary>
    /// Coherent 2-octave geological cluster density (<c>[0..1]</c>) at world metres
    /// (<paramref name="eastM"/>, <paramref name="northM"/>), grouping cliff buttresses,
    /// moor crags, and scree fans into realistic rocky rib bands instead of uniform speckles (0 B).
    /// </summary>
    public static double ComputeClusterDensity(double eastM, double northM)
    {
        double macro = SmoothValueNoise(eastM * (1.0 / 190.0), northM * (1.0 / 190.0), 0x1A2Bu);
        // Rotated 2nd octave (~37 deg) breaks axis alignment into natural diagonal rock ribs.
        double rx = eastM * 0.80 - northM * 0.60;
        double rn = eastM * 0.60 + northM * 0.80;
        double detail = SmoothValueNoise(rx * (1.0 / 68.0), rn * (1.0 / 68.0), 0x6C4Fu);
        return DeterministicMath.Clamp(macro * 0.68 + detail * 0.32, 0.0, 1.0);
    }

    /// <summary>
    /// Classifies a terrain sample using the fallback regional palette when no live
    /// <see cref="MountainLithologyCatalog"/> sample is supplied.
    /// </summary>
    public static AlpineOutcropCandidate EvaluateCandidate(
        in AlpineTreelineProfile treeline,
        in AlpineLithologyPalette palette,
        double elevMeters,
        double sinSlope,
        double laplacianMeters,
        double cellMaxSlopeSin,
        uint hash,
        double clusterDensity = 0.72,
        bool inForest = false,
        double snowLineMeters = double.PositiveInfinity) =>
        EvaluateCandidateCore(
            in treeline, in palette,
            baseR: palette.PrimaryLinearR, baseG: palette.PrimaryLinearG, baseB: palette.PrimaryLinearB,
            talusR: palette.TalusLinearR, talusG: palette.TalusLinearG, talusB: palette.TalusLinearB,
            strataStrength: palette.StrataPreference,
            rockLayer: DefaultRockLayer(palette.Range),
            elevMeters, sinSlope, laplacianMeters, cellMaxSlopeSin,
            hash, clusterDensity, inForest, snowLineMeters);

    /// <summary>
    /// Classifies a terrain sample using live Spec 0165 <see cref="MountainLithologyCatalog.LithologyProfile"/>
    /// albedo, strata strength, and dominant BC7/BC5 rock archetype slice (1:1 match with
    /// <c>terrain_rock.gdshaderinc</c>), suppressing standalone outcrops inside smooth snow bowls and
    /// open planar cliff faces (0 B).
    /// </summary>
    public static AlpineOutcropCandidate EvaluateCandidate(
        in AlpineTreelineProfile treeline,
        in AlpineLithologyPalette palette,
        in MountainLithologyCatalog.LithologyProfile lithology,
        double elevMeters,
        double sinSlope,
        double laplacianMeters,
        double cellMaxSlopeSin,
        uint hash,
        double clusterDensity = 0.72,
        bool inForest = false,
        double snowLineMeters = double.PositiveInfinity) =>
        EvaluateCandidateCore(
            in treeline, in palette,
            baseR: lithology.BaseR, baseG: lithology.BaseG, baseB: lithology.BaseB,
            talusR: lithology.ScreeR, talusG: lithology.ScreeG, talusB: lithology.ScreeB,
            strataStrength: lithology.StrataStrength,
            rockLayer: DominantRockLayer(in lithology),
            elevMeters, sinSlope, laplacianMeters, cellMaxSlopeSin,
            hash, clusterDensity, inForest, snowLineMeters);

    private static AlpineOutcropCandidate EvaluateCandidateCore(
        in AlpineTreelineProfile treeline,
        in AlpineLithologyPalette palette,
        double baseR,
        double baseG,
        double baseB,
        double talusR,
        double talusG,
        double talusB,
        double strataStrength,
        int rockLayer,
        double elevMeters,
        double sinSlope,
        double laplacianMeters,
        double cellMaxSlopeSin,
        uint hash,
        double clusterDensity,
        bool inForest,
        double snowLineMeters)
    {
        if (!double.IsFinite(elevMeters) || !double.IsFinite(sinSlope) || !double.IsFinite(laplacianMeters))
        {
            return default;
        }

        double safeSlope = DeterministicMath.Clamp(sinSlope, 0.0, 1.0);
        double cluster = DeterministicMath.Clamp(clusterDensity, 0.0, 1.0);
        double r0 = Hash01(hash);
        double r1 = Hash01(Mix(hash, 0x1F3Du));
        double r2 = Hash01(Mix(hash, 0x4A7Bu));
        double r3 = Hash01(Mix(hash, 0x7E21u));
        double r4 = Hash01(Mix(hash, 0x9C53u));

        // Suppress standalone outcrops inside smooth high-elevation snow bowls / glacial pockets
        // so dark rock meshes never protrude out of clean concave snowfields (e.g. Dolomites Sella bowl).
        if (double.IsFinite(snowLineMeters)
            && elevMeters >= snowLineMeters - 150.0
            && laplacianMeters < 0.5
            && safeSlope < 0.72)
        {
            return default;
        }

        bool isTreelessUpland = palette.Range is AlpineRangeId.ScottishHighlands or AlpineRangeId.NorwegianFjordsScandes;
        bool aboveTreeline = elevMeters >= treeline.TimberlineMeters - 30.0
            || treeline.OasisOnlyValleyForest
            || (isTreelessUpland && elevMeters >= palette.CragElevationFloorMeters);

        // Below timberline on forested alpine slopes, NEVER scatter outcrops unless truly sheer bare convex rib (>44°).
        if (!aboveTreeline)
        {
            if (inForest || safeSlope < SubTreelineCliffMinSlopeSin || elevMeters < palette.CragElevationFloorMeters * 0.78)
            {
                return default;
            }
        }

        bool hasStrata = strataStrength >= 0.40;

        // 1. Sharp bare convex alpine summit crests & rocky arêtes -> RidgeTooth (10–19 m angular arête bastion).
        if (aboveTreeline
            && !inForest
            && laplacianMeters >= RidgeMinConvexityMeters
            && elevMeters >= palette.CragElevationFloorMeters
            && (safeSlope >= 0.34 || laplacianMeters >= 3.2)
            && cluster >= 0.50)
        {
            if (r0 > 0.72)
            {
                return default;
            }

            double crestBoost = DeterministicMath.Clamp((laplacianMeters - RidgeMinConvexityMeters) / 5.0, 0.0, 1.0);
            double h = 9.5 + 7.0 * r1 + 2.5 * crestBoost;
            double w = h * (1.40 + 0.50 * r2);
            double d = h * (1.20 + 0.42 * r3);
            double yaw = r4 * DeterministicMath.TwoPi;
            return BuildCandidate(
                AlpineOutcropArchetype.RidgeTooth,
                baseR, baseG, baseB,
                scaleX: w, scaleY: h, scaleZ: d,
                embedInwardM: d * 0.22,
                embedDownM: h * 0.34,
                yawRad: yaw,
                normalTiltWeight: 0.24,
                rockLayer: rockLayer,
                hasStrata: hasStrata,
                seed01: r0,
                toneJitter: (r3 - 0.5) * 0.10);
        }

        // 2. Rugged jagged CONVEX cliff brows & rock ribs only (laplacian >= 0.50 m) — zero scatter on smooth open walls!
        double requiredCliffSlope = aboveTreeline ? CliffMinSlopeSin : SubTreelineCliffMinSlopeSin;
        double minCliffCluster = safeSlope >= 0.74 ? 0.56 : 0.62;
        if (safeSlope >= requiredCliffSlope
            && laplacianMeters >= CliffBrowMinConvexityMeters
            && !inForest
            && cluster >= minCliffCluster
            && elevMeters >= palette.CragElevationFloorMeters * 0.90)
        {
            if (r0 > 0.58)
            {
                return default;
            }

            bool chooseStratified = strataStrength > 0.35 && r1 < strataStrength;
            double steepBoost = DeterministicMath.Clamp((safeSlope - CliffMinSlopeSin) / 0.28, 0.0, 1.0);
            if (chooseStratified)
            {
                // Deeply-embedded organic fractured calcareous crag spur (never a rectangular balcony).
                double w = 13.0 + 9.0 * r1 + 2.5 * steepBoost;
                double h = 11.5 + 7.5 * r2 + 2.0 * steepBoost;
                double d = 11.5 + 6.5 * r3;
                double yawJitter = (r4 - 0.5) * 0.42;
                return BuildCandidate(
                    AlpineOutcropArchetype.StratifiedLedge,
                    baseR, baseG, baseB,
                    scaleX: w, scaleY: h, scaleZ: d,
                    embedInwardM: d * 0.34,
                    embedDownM: h * 0.30,
                    yawRad: yawJitter,
                    normalTiltWeight: 0.34,
                    rockLayer: rockLayer,
                    hasStrata: hasStrata,
                    seed01: r0,
                    toneJitter: (r2 - 0.5) * 0.10);
            }
            else
            {
                // Deeply-embedded angular cliff-rib buttress spur on convex rock prows.
                double w = 12.5 + 9.5 * r2 + 2.5 * steepBoost;
                double h = 12.0 + 8.5 * r1 + 2.5 * steepBoost;
                double d = 11.5 + 6.5 * r3;
                double yawJitter = (r4 - 0.5) * 0.48;
                return BuildCandidate(
                    AlpineOutcropArchetype.CliffButtress,
                    baseR, baseG, baseB,
                    scaleX: w, scaleY: h, scaleZ: d,
                    embedInwardM: d * 0.34,
                    embedDownM: h * 0.30,
                    yawRad: yawJitter,
                    normalTiltWeight: 0.38,
                    rockLayer: rockLayer,
                    hasStrata: hasStrata,
                    seed01: r0,
                    toneJitter: (r2 - 0.5) * 0.10);
            }
        }

        // 3. Concave cliff-base scree aprons (18–36°) strictly below snowpack & above treeline -> TalusBoulder (1.5–4.5 m).
        bool belowSnowBowl = !double.IsFinite(snowLineMeters) || elevMeters < snowLineMeters - 250.0;
        bool concaveScreeApron = laplacianMeters <= -0.8 && cellMaxSlopeSin >= 0.60;
        if (aboveTreeline
            && belowSnowBowl
            && !inForest
            && safeSlope >= TalusMinSlopeSin && safeSlope <= TalusMaxSlopeSin
            && concaveScreeApron
            && cluster >= 0.58
            && elevMeters >= palette.CragElevationFloorMeters * 0.85)
        {
            double size = 1.6 + 2.8 * (r1 * r1 * 0.60 + r1 * 0.40);
            double sx = size * (0.95 + 0.42 * r2);
            double sy = size * (0.58 + 0.32 * r3);
            double sz = size * (0.85 + 0.38 * r4);
            return BuildCandidate(
                AlpineOutcropArchetype.TalusBoulder,
                talusR, talusG, talusB,
                scaleX: sx, scaleY: sy, scaleZ: sz,
                embedInwardM: 0.0,
                embedDownM: sy * 0.30,
                yawRad: r4 * DeterministicMath.TwoPi,
                normalTiltWeight: 0.55,
                rockLayer: rockLayer,
                hasStrata: false,
                seed01: r0,
                toneJitter: (r2 - 0.5) * 0.12);
        }

        // 4. Genuine steep convex rocky Scottish/Norwegian crag ribs (zero scatter on smooth flanks/snow).
        bool belowMoorSnow = !double.IsFinite(snowLineMeters) || elevMeters < snowLineMeters - 150.0;
        bool rockyCrest = laplacianMeters >= 2.0 && safeSlope >= 0.44;
        if (aboveTreeline
            && belowMoorSnow
            && !inForest
            && ((safeSlope >= MoorCragMinSlopeSin && laplacianMeters >= 0.45) || rockyCrest)
            && cluster >= 0.64
            && elevMeters >= palette.CragElevationFloorMeters
            && (palette.EnableMoorCrags || elevMeters >= treeline.TimberlineMeters + 40.0))
        {
            if (r0 > (palette.EnableMoorCrags ? 0.58 : 0.38))
            {
                return default;
            }

            double h = 4.5 + 4.5 * r1;
            double w = h * (1.85 + 0.65 * r2);
            double d = h * (1.45 + 0.45 * r3);
            double yawJitter = (r4 - 0.5) * 0.72;
            return BuildCandidate(
                AlpineOutcropArchetype.MoorCrag,
                baseR, baseG, baseB,
                scaleX: w, scaleY: h, scaleZ: d,
                embedInwardM: d * 0.28,
                embedDownM: h * 0.28,
                yawRad: yawJitter,
                normalTiltWeight: 0.48,
                rockLayer: rockLayer,
                hasStrata: hasStrata,
                seed01: r0,
                toneJitter: (r3 - 0.5) * 0.10);
        }

        return default;
    }

    /// <summary>
    /// Bit-exact 23-bit IEEE-754 float packing of the underlying terrain normal XZ (16b),
    /// BC7/BC5 rock atlas archetype slice (<c>0..3</c>, 2b), strata flag (<c>0..1</c>, 1b),
    /// and 4-bit seed (<c>0..15</c>) for <c>INSTANCE_CUSTOM.a</c> (0 B).
    /// </summary>
    public static float PackCustomA(
        double terrainNormalX,
        double terrainNormalZ,
        int rockLayer,
        bool hasStrata,
        double seed01)
    {
        int qNx = (int)DeterministicMath.Clamp(DeterministicMath.Floor((terrainNormalX * 0.5 + 0.5) * 255.0 + 0.5), 0.0, 255.0);
        int qNz = (int)DeterministicMath.Clamp(DeterministicMath.Floor((terrainNormalZ * 0.5 + 0.5) * 255.0 + 0.5), 0.0, 255.0);
        int layer = rockLayer < 0 ? 0 : (rockLayer > 3 ? 3 : rockLayer);
        int strataBit = hasStrata ? 1 : 0;
        int seed4 = (int)DeterministicMath.Clamp(DeterministicMath.Floor(DeterministicMath.Clamp(seed01, 0.0, 0.999) * 16.0), 0.0, 15.0);
        int packed = qNx | (qNz << 8) | (layer << 16) | (strataBit << 18) | (seed4 << 19);
        return packed;
    }

    private static double SmoothValueNoise(double x, double y, uint salt)
    {
        int ix = (int)DeterministicMath.Floor(x);
        int iy = (int)DeterministicMath.Floor(y);
        double fx = x - ix;
        double fy = y - iy;
        double ux = fx * fx * (3.0 - 2.0 * fx);
        double uy = fy * fy * (3.0 - 2.0 * fy);

        double a = Hash01(HashCell(ix, iy, salt));
        double b = Hash01(HashCell(ix + 1, iy, salt));
        double c = Hash01(HashCell(ix, iy + 1, salt));
        double d = Hash01(HashCell(ix + 1, iy + 1, salt));
        double top = a + (b - a) * ux;
        double bot = c + (d - c) * ux;
        return top + (bot - top) * uy;
    }

    private static AlpineOutcropCandidate BuildCandidate(
        AlpineOutcropArchetype archetype,
        double baseR,
        double baseG,
        double baseB,
        double scaleX,
        double scaleY,
        double scaleZ,
        double embedInwardM,
        double embedDownM,
        double yawRad,
        double normalTiltWeight,
        int rockLayer,
        bool hasStrata,
        double seed01,
        double toneJitter)
    {
        double gain = 1.0 + toneJitter;
        double r = DeterministicMath.Clamp(baseR * gain, 0.025, 0.65);
        double g = DeterministicMath.Clamp(baseG * gain, 0.025, 0.65);
        double b = DeterministicMath.Clamp(baseB * gain, 0.025, 0.65);

        int clampedLayer = rockLayer < 0 ? 0 : (rockLayer > 3 ? 3 : rockLayer);
        double clampedSeed = DeterministicMath.Clamp(seed01, 0.005, 0.990);

        return new AlpineOutcropCandidate(
            Valid: true,
            Archetype: archetype,
            ScaleX: scaleX,
            ScaleY: scaleY,
            ScaleZ: scaleZ,
            EmbedInwardMeters: embedInwardM,
            EmbedDownMeters: embedDownM,
            YawRad: yawRad,
            NormalTiltWeight: normalTiltWeight,
            AlbedoLinearR: r,
            AlbedoLinearG: g,
            AlbedoLinearB: b,
            RockLayer: clampedLayer,
            HasStrata: hasStrata,
            Seed01: clampedSeed);
    }

    private static uint Mix(uint hash, uint salt)
    {
        uint h = (hash ^ salt) * 2654435761u;
        h ^= h >> 15;
        h *= 2246822519u;
        h ^= h >> 13;
        return h;
    }
}

/// <summary>
/// Engine-free, zero-allocation direct-mapped 64x64 cache of 144 m alpine outcrop cells covering
/// the full 63x63 <see cref="AlpineOutcropModel"/> window with zero slot collisions.
/// </summary>
public sealed class AlpineOutcropCellCache
{
    public const int GridSide = 64; // strictly > 63 (2 * GridRadiusCells + 1), zero ring collisions
    public const int GridMask = GridSide - 1;
    public const int TotalSlots = GridSide * GridSide;
    public const int MaxItemsPerCell = 14;

    private readonly CachedAlpineOutcropCell[] _cells = new CachedAlpineOutcropCell[TotalSlots];
    private readonly CachedAlpineOutcropItem[] _items = new CachedAlpineOutcropItem[TotalSlots * MaxItemsPerCell];

    public long HitCount { get; private set; }
    public long MissCount { get; private set; }

    public static int SlotIndex(int gx, int gy) => ((gy & GridMask) << 6) | (gx & GridMask);

    public void InvalidateAll()
    {
        for (int i = 0; i < _cells.Length; i++)
        {
            _cells[i].Valid = false;
        }
    }

    public void ResetStats()
    {
        HitCount = 0;
        MissCount = 0;
    }

    public bool TryGetCell(int gx, int gy, int revision, out int slotIndex)
    {
        slotIndex = SlotIndex(gx, gy);
        ref readonly CachedAlpineOutcropCell cell = ref _cells[slotIndex];
        if (cell.Valid && cell.Gx == gx && cell.Gy == gy && cell.Revision == revision)
        {
            HitCount++;
            return true;
        }

        MissCount++;
        return false;
    }

    public ref CachedAlpineOutcropCell GetCellRef(int slotIndex) => ref _cells[slotIndex];

    public Span<CachedAlpineOutcropItem> GetItemsSpan(int slotIndex) =>
        _items.AsSpan(slotIndex * MaxItemsPerCell, MaxItemsPerCell);

    public ReadOnlySpan<CachedAlpineOutcropItem> GetActiveItems(int slotIndex) =>
        _items.AsSpan(slotIndex * MaxItemsPerCell, _cells[slotIndex].ItemCount);

    public void CommitCell(
        int slotIndex,
        int gx,
        int gy,
        int revision,
        bool isEmpty,
        double cellCenterE,
        double cellCenterN,
        int itemCount,
        Vec3 globeOrigin = default,
        Vec3 globeEast = default,
        Vec3 globeUp = default,
        Vec3 globeNorth = default)
    {
        int clampedCount = itemCount < 0 ? 0 : (itemCount > MaxItemsPerCell ? MaxItemsPerCell : itemCount);
        _cells[slotIndex] = new CachedAlpineOutcropCell
        {
            Valid = true,
            Gx = gx,
            Gy = gy,
            Revision = revision,
            IsEmpty = isEmpty || clampedCount == 0,
            CellCenterE = cellCenterE,
            CellCenterN = cellCenterN,
            GlobeSurfaceOrigin = globeOrigin,
            GlobeEast = globeEast,
            GlobeUp = globeUp,
            GlobeNorth = globeNorth,
            ItemCount = isEmpty ? 0 : clampedCount,
        };
    }
}
