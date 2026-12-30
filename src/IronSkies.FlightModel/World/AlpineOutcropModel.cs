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
    double PackedCustomA);

/// <summary>
/// Cached per-outcrop instance entry inside a 144 m cell of <see cref="AlpineOutcropCellCache"/>.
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
    public float PackedCustomA;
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
    public const double CellSizeMeters = 144.0;
    public const int GridRadiusCells = 31; // 63 x 63 window (~4,464 m radius), fits 64 x 64 cache cleanly
    public const double MaxRingRadiusMeters = 4464.0;
    public const double MaxNearShadowRadiusMeters = 1200.0;
    public const int MaxNearShadowInstances = 256;

    /// <summary>Minimum slope (<c>sin(31.3°) ≈ 0.52</c>) for cliff buttresses and stratified ledges.</summary>
    public const double CliffMinSlopeSin = 0.52;

    /// <summary>Talus boulder slope band (<c>18°..36°</c>, <c>sin 0.309..0.588</c>).</summary>
    public const double TalusMinSlopeSin = 0.309;
    public const double TalusMaxSlopeSin = 0.588;

    /// <summary>Minimum Laplacian convexity (m over 28 m 5-tap stencil) for summit/arête ridge teeth.</summary>
    public const double RidgeMinConvexityMeters = 3.2;

    /// <summary>Minimum slope (<c>sin(20°) ≈ 0.34</c>) for moorland / sub-alpine rock crags.</summary>
    public const double MoorCragMinSlopeSin = 0.34;

    /// <summary>High-altitude camera ceiling where outcrops begin fading out above surrounding mountain relief.</summary>
    public const double FadeStartAglMeters = 3800.0;
    public const double MaxVisibleAglMeters = 5200.0;

    // Linear RGB palettes derived from eye-only regional geological targets (ADR-0015 / Spec 0167).
    private static readonly AlpineLithologyPalette[] Palettes =
    {
        // EuropeanFallback: neutral medium alpine granite
        new(AlpineRangeId.EuropeanFallback,       0.147, 0.147, 0.156, 0.235, 0.235, 0.223, 0.30, 1200.0, false),
        // HighTatras: cool neutral silver-medium granodiorite, pale cool-grey angular scree, 0 strata
        new(AlpineRangeId.HighTatras,             0.156, 0.162, 0.178, 0.254, 0.264, 0.287, 0.00, 1350.0, false),
        // NorthernCalcareousAlps: bright pale ash/silver Wetterstein limestone, strong strata
        new(AlpineRangeId.NorthernCalcareousAlps, 0.296, 0.307, 0.296, 0.355, 0.355, 0.344, 0.78, 1350.0, false),
        // WesternAlpsGranite: medium-dark cool slate/charcoal gneiss & granite, pale granite talus
        new(AlpineRangeId.WesternAlpsGranite,     0.107, 0.112, 0.125, 0.205, 0.214, 0.223, 0.15, 1650.0, false),
        // Dolomites: warm pale cream/ivory/buff Dolomia Principale + pale cream ghiaioni, strong strata
        new(AlpineRangeId.Dolomites,              0.330, 0.307, 0.254, 0.381, 0.355, 0.307, 0.88, 1500.0, false),
        // Pyrenees: warm ochre-tan / pale ash-grey calcareous tiers, strong strata
        new(AlpineRangeId.Pyrenees,               0.264, 0.223, 0.162, 0.296, 0.275, 0.235, 0.82, 1550.0, false),
        // CarpathiansFagaras: weathered olive/charcoal schist & cool grey granite, pale-grey scree
        new(AlpineRangeId.CarpathiansFagaras,     0.119, 0.125, 0.119, 0.235, 0.244, 0.235, 0.35, 1400.0, true),
        // NorwegianFjordsScandes: very dark charcoal-slate gneiss & gabbro, pale cool-grey scree
        new(AlpineRangeId.NorwegianFjordsScandes, 0.055, 0.059, 0.073, 0.214, 0.235, 0.254, 0.08,  120.0, true),
        // ScottishHighlands: dark weathered charcoal-slate / volcanic rhyolite, dark-grey scree
        new(AlpineRangeId.ScottishHighlands,      0.047, 0.043, 0.051, 0.107, 0.100, 0.107, 0.20,  220.0, true),
        // DinaricBalkanKarst: bright sun-bleached chalky karst limestone & pale silver scree
        new(AlpineRangeId.DinaricBalkanKarst,     0.418, 0.405, 0.368, 0.462, 0.462, 0.433, 0.75,  700.0, false),
        // HighAtlas: deep chocolate-maroon volcanic & terracotta-ochre rilled sedimentary rock
        new(AlpineRangeId.HighAtlas,              0.147, 0.078, 0.047, 0.214, 0.125, 0.068, 0.45, 1000.0, false),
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
            ButtressFadeStartM: 2100.0,
            ButtressFadeEndM: 2900.0,
            CragFadeStartM: 1800.0,
            CragFadeEndM: 2550.0,
            BoulderFadeStartM: 1000.0,
            BoulderFadeEndM: 1450.0,
            CastNearButtressShadows: false),

        GraphicsQualityPreset.High => new AlpineOutcropQualityBudget(
            Enabled: true,
            MaxButtresses: 2200,
            MaxRidgeTeeth: 750,
            MaxStratifiedLedges: 700,
            MaxMoorCrags: 450,
            MaxBoulders: 3000,
            ButtressFadeStartM: 2800.0,
            ButtressFadeEndM: 3700.0,
            CragFadeStartM: 2400.0,
            CragFadeEndM: 3300.0,
            BoulderFadeStartM: 1300.0,
            BoulderFadeEndM: 1850.0,
            CastNearButtressShadows: false),

        _ => new AlpineOutcropQualityBudget(
            Enabled: true,
            MaxButtresses: 2800,
            MaxRidgeTeeth: 900,
            MaxStratifiedLedges: 800,
            MaxMoorCrags: 500,
            MaxBoulders: 4000,
            ButtressFadeStartM: 3300.0,
            ButtressFadeEndM: 4350.0,
            CragFadeStartM: 2800.0,
            CragFadeEndM: 3900.0,
            BoulderFadeStartM: 1400.0,
            BoulderFadeEndM: 1950.0,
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
    /// Classifies a terrain sample into one of the 5 angular rock outcrop archetypes (or rejects it),
    /// computing realistic dimensions, cliff-embedding depth, orientation, and regional linear albedo.
    /// </summary>
    public static AlpineOutcropCandidate EvaluateCandidate(
        in AlpineTreelineProfile treeline,
        in AlpineLithologyPalette palette,
        double elevMeters,
        double sinSlope,
        double laplacianMeters,
        double cellMaxSlopeSin,
        uint hash)
    {
        if (!double.IsFinite(elevMeters) || !double.IsFinite(sinSlope) || !double.IsFinite(laplacianMeters))
        {
            return default;
        }

        double safeSlope = DeterministicMath.Clamp(sinSlope, 0.0, 1.0);
        double r0 = Hash01(hash);
        double r1 = Hash01(Mix(hash, 0x1F3Du));
        double r2 = Hash01(Mix(hash, 0x4A7Bu));
        double r3 = Hash01(Mix(hash, 0x7E21u));
        double r4 = Hash01(Mix(hash, 0x9C53u));

        bool bareOrAlpine = elevMeters >= treeline.TimberlineMeters - 120.0
            || treeline.OasisOnlyValleyForest
            || palette.Range is AlpineRangeId.ScottishHighlands or AlpineRangeId.NorwegianFjordsScandes;

        // 1. Sharp bare summit crests & rocky arêtes -> RidgeTooth (5–11 m jagged spire/tooth).
        if (laplacianMeters >= RidgeMinConvexityMeters
            && elevMeters >= palette.CragElevationFloorMeters
            && (safeSlope >= 0.26 || laplacianMeters >= 5.5)
            && bareOrAlpine)
        {
            if (r0 > 0.78)
            {
                return default;
            }

            double h = 5.0 + 6.0 * r1;
            double w = h * (0.72 + 0.38 * r2);
            double d = h * (0.62 + 0.34 * r3);
            double yaw = r4 * DeterministicMath.TwoPi;
            return BuildCandidate(
                AlpineOutcropArchetype.RidgeTooth,
                in palette,
                useTalusTint: false,
                scaleX: w, scaleY: h, scaleZ: d,
                embedInwardM: w * 0.08,
                embedDownM: h * 0.24,
                yawRad: yaw,
                normalTiltWeight: 0.10,
                strataLevel: palette.StrataPreference >= 0.60 ? 2 : 0,
                seed01: r0,
                toneJitter: (r3 - 0.5) * 0.22);
        }

        // 2. Steep bare cliff walls (sin_slope > 0.52) -> StratifiedLedge or CliffButtress.
        if (safeSlope >= CliffMinSlopeSin && elevMeters >= palette.CragElevationFloorMeters * 0.85)
        {
            bool chooseStratified = palette.StrataPreference > 0.05 && r0 < palette.StrataPreference;
            if (chooseStratified)
            {
                // StratifiedLedge (7–15 m horizontally stepped calcareous slab/buttress).
                double w = 7.5 + 7.5 * r1;
                double h = 6.5 + 6.5 * r2;
                double d = 5.5 + 5.0 * r3;
                double yawJitter = (r4 - 0.5) * 0.55; // keep ledges facing outward with slight dihedral angle
                return BuildCandidate(
                    AlpineOutcropArchetype.StratifiedLedge,
                    in palette,
                    useTalusTint: false,
                    scaleX: w, scaleY: h, scaleZ: d,
                    embedInwardM: d * 0.44,
                    embedDownM: h * 0.22,
                    yawRad: yawJitter,
                    normalTiltWeight: 0.14,
                    strataLevel: 4,
                    seed01: r0,
                    toneJitter: (r2 - 0.5) * 0.20);
            }
            else
            {
                // CliffButtress (8–18 m angular vertical/diagonal jagged cliff rib, embedded 45%).
                double h = 8.0 + 10.0 * r1;
                double w = 5.5 + 6.5 * r2;
                double d = 5.0 + 5.5 * r3;
                double yawJitter = (r4 - 0.5) * 0.72;
                int strata = palette.StrataPreference >= 0.55 ? 3 : (palette.StrataPreference >= 0.25 ? 1 : 0);
                return BuildCandidate(
                    AlpineOutcropArchetype.CliffButtress,
                    in palette,
                    useTalusTint: false,
                    scaleX: w, scaleY: h, scaleZ: d,
                    embedInwardM: d * 0.45,
                    embedDownM: h * 0.20,
                    yawRad: yawJitter,
                    normalTiltWeight: 0.18,
                    strataLevel: strata,
                    seed01: r0,
                    toneJitter: (r2 - 0.5) * 0.24);
            }
        }

        // 3. Concave / foot-of-cliff talus aprons (18–36°) -> TalusBoulder (1.5–4.5 m angular blocks).
        bool nearSteepCliff = cellMaxSlopeSin >= 0.46 || laplacianMeters <= -1.2;
        if (safeSlope >= TalusMinSlopeSin && safeSlope <= TalusMaxSlopeSin
            && laplacianMeters <= 1.2
            && nearSteepCliff
            && elevMeters >= palette.CragElevationFloorMeters * 0.75
            && bareOrAlpine)
        {
            // Keep rocky moorland slopes from becoming 100% boulders; let MoorCrag claim a share.
            bool allowMoorHere = palette.EnableMoorCrags && safeSlope >= MoorCragMinSlopeSin && r0 < 0.36;
            if (!allowMoorHere)
            {
                double size = 1.5 + 3.0 * (r1 * r1 * 0.65 + r1 * 0.35);
                double sx = size * (0.85 + 0.45 * r2);
                double sy = size * (0.62 + 0.36 * r3);
                double sz = size * (0.80 + 0.40 * r4);
                return BuildCandidate(
                    AlpineOutcropArchetype.TalusBoulder,
                    in palette,
                    useTalusTint: true,
                    scaleX: sx, scaleY: sy, scaleZ: sz,
                    embedInwardM: 0.0,
                    embedDownM: sy * 0.30,
                    yawRad: r4 * DeterministicMath.TwoPi,
                    normalTiltWeight: 0.55,
                    strataLevel: palette.StrataPreference >= 0.60 ? 1 : 0,
                    seed01: r0,
                    toneJitter: (r2 - 0.5) * 0.26);
            }
        }

        // 4. Steep rocky Scottish / Norwegian / sub-alpine flanks -> MoorCrag (3–7 m angular dark outcrops).
        if (safeSlope >= MoorCragMinSlopeSin
            && elevMeters >= palette.CragElevationFloorMeters * 0.90
            && (palette.EnableMoorCrags || elevMeters >= treeline.TimberlineMeters - 80.0))
        {
            if (r0 > (palette.EnableMoorCrags ? 0.62 : 0.34))
            {
                return default;
            }

            double h = 3.0 + 4.0 * r1;
            double w = h * (1.05 + 0.45 * r2);
            double d = h * (0.85 + 0.40 * r3);
            double yawJitter = (r4 - 0.5) * 1.15;
            return BuildCandidate(
                AlpineOutcropArchetype.MoorCrag,
                in palette,
                useTalusTint: false,
                scaleX: w, scaleY: h, scaleZ: d,
                embedInwardM: d * 0.30,
                embedDownM: h * 0.28,
                yawRad: yawJitter,
                normalTiltWeight: 0.32,
                strataLevel: palette.StrataPreference >= 0.55 ? 2 : 0,
                seed01: r0,
                toneJitter: (r3 - 0.5) * 0.22);
        }

        return default;
    }

    private static AlpineOutcropCandidate BuildCandidate(
        AlpineOutcropArchetype archetype,
        in AlpineLithologyPalette palette,
        bool useTalusTint,
        double scaleX,
        double scaleY,
        double scaleZ,
        double embedInwardM,
        double embedDownM,
        double yawRad,
        double normalTiltWeight,
        int strataLevel,
        double seed01,
        double toneJitter)
    {
        double baseR = useTalusTint ? palette.TalusLinearR : palette.PrimaryLinearR;
        double baseG = useTalusTint ? palette.TalusLinearG : palette.PrimaryLinearG;
        double baseB = useTalusTint ? palette.TalusLinearB : palette.PrimaryLinearB;

        double gain = 1.0 + toneJitter;
        double r = DeterministicMath.Clamp(baseR * gain, 0.025, 0.65);
        double g = DeterministicMath.Clamp(baseG * gain, 0.025, 0.65);
        double b = DeterministicMath.Clamp(baseB * gain, 0.025, 0.65);

        int clampedStrata = strataLevel < 0 ? 0 : (strataLevel > 4 ? 4 : strataLevel);
        double clampedSeed = DeterministicMath.Clamp(seed01, 0.005, 0.990);
        double packedA = clampedStrata + clampedSeed;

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
            PackedCustomA: packedA);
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
    public const int MaxItemsPerCell = 8;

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
