using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.World;

/// <summary>
/// Canonical European &amp; North African mountain range classifications for alpine treeline,
/// krummholz dwarf-pine belt, and 3D crag/lithology placement (ADR-0070 / Spec 0167).
/// </summary>
public enum AlpineRangeId : byte
{
    EuropeanFallback = 0,
    HighTatras = 1,
    NorthernCalcareousAlps = 2,
    WesternAlpsGranite = 3,
    Dolomites = 4,
    Pyrenees = 5,
    CarpathiansFagaras = 6,
    NorwegianFjordsScandes = 7,
    ScottishHighlands = 8,
    DinaricBalkanKarst = 9,
    HighAtlas = 10,
    TropicalPacific = 11,
}

/// <summary>
/// Resolved timberline and krummholz ceiling profile at a geographic location (metres MSL).
/// </summary>
public readonly record struct AlpineTreelineProfile(
    AlpineRangeId Range,
    double TimberlineMeters,
    double KrummholzCeilingMeters,
    bool OasisOnlyValleyForest);

/// <summary>
/// Deterministic alpine vegetation filter &amp; krummholz dwarf-pine transform result for a single tree.
/// Visual/streaming classification only — never alters flight-physics terrain height.
/// </summary>
public readonly record struct AlpineTreeEvaluation(
    bool Keep,
    double DensityFactor,
    double HeightScale,
    double WidthScale,
    double KrummholzFactor,
    double ConiferBias,
    AlpineRangeId Range);

/// <summary>
/// Engine-free, strictly <c>double</c> + <see cref="DeterministicMath"/>, zero-allocation alpine
/// timberline, krummholz dwarf-pine belt (*kosodrevina* / *Latschen* / *Pinus mugo*), and hard
/// steep-slope tree-culling model (ADR-0070 / Spec 0167).
/// </summary>
public static class AlpineTreelineModel
{
    /// <summary>
    /// Full tree density slope ceiling (<c>sin(32.0°) ≈ 0.53</c>): slopes at or below this retain
    /// 100% slope survival.
    /// </summary>
    public const double FullDensityMaxSlopeSin = 0.53;

    /// <summary>
    /// Hard steep-cliff cutoff (<c>sin(42.1°) ≈ 0.67</c>): zero trees survive above this slope,
    /// preventing conifers from growing sideways out of sheer alpine and fjord walls.
    /// </summary>
    public const double HardCutoffSlopeSin = 0.67;

    /// <summary>
    /// Maximum ground slope (<c>sin(8.0°) ≈ 0.14</c>) allowed for valley/oasis trees in the arid
    /// High Atlas where continuous mountain forest does not exist.
    /// </summary>
    public const double HighAtlasOasisMaxSlopeSin = 0.14;

    /// <summary>Upper elevation cap (m MSL) for flat valley-bottom oasis trees in the High Atlas.</summary>
    public const double HighAtlasOasisMaxElevMeters = 1750.0;

    /// <summary>Minimum height scale inside the upper krummholz dwarf-pine cushion belt (~2–4 m).</summary>
    public const double MinKrummholzHeightScale = 0.14;

    /// <summary>Minimum crown width scale for wide, prostrate dwarf-pine cushions (*Pinus mugo*).</summary>
    public const double MinKrummholzWidthScale = 0.46;

    /// <summary>Sub-timberline feathering band below timberline where tall trees begin tapering.</summary>
    public const double SubTimberlineTransitionMeters = 110.0;

    /// <summary>Default 3-tap finite-difference baseline (m) matching the 25–30 m DEM grid.</summary>
    public const double DefaultSlopeStepMeters = 25.0;

    private const double ZoneBlendMarginDeg = 0.30;

    private readonly record struct RangeZone(
        AlpineRangeId Id,
        double MinLat,
        double MaxLat,
        double MinLon,
        double MaxLon,
        double TimberlineM,
        double KrummholzCeilingM);

    private static readonly RangeZone[] Zones =
    {
        new(AlpineRangeId.HighTatras,             48.80, 49.45,  19.45, 20.65, 1550.0, 1800.0),
        new(AlpineRangeId.NorthernCalcareousAlps, 47.05, 47.90,   9.60, 16.30, 1800.0, 2050.0),
        new(AlpineRangeId.WesternAlpsGranite,     44.10, 47.05,   5.50, 10.75, 1980.0, 2180.0),
        new(AlpineRangeId.Dolomites,              46.05, 46.88,  10.85, 12.90, 2000.0, 2180.0),
        new(AlpineRangeId.Pyrenees,               42.05, 43.30,  -2.25,  3.20, 2050.0, 2220.0),
        new(AlpineRangeId.CarpathiansFagaras,     45.00, 47.85,  22.10, 26.80, 1700.0, 1950.0),
        new(AlpineRangeId.NorwegianFjordsScandes, 58.10, 71.00,   4.00, 22.00,  850.0, 1000.0),
        new(AlpineRangeId.ScottishHighlands,      55.55, 59.30,  -8.50, -1.60,  400.0,  450.0),
        new(AlpineRangeId.DinaricBalkanKarst,     39.60, 45.60,  13.50, 23.60, 1750.0, 1950.0),
        new(AlpineRangeId.HighAtlas,              30.10, 34.30, -10.60, -1.80,    0.0,    0.0),
    };

    /// <summary>
    /// Computes <c>sin(slope)</c> from a 3-tap height probe <c>(hCenter, hEast, hNorth)</c> separated
    /// by <paramref name="stepMeters"/>. Zero allocation, strictly <see cref="DeterministicMath"/>.
    /// </summary>
    public static double ComputeSinSlopeFrom3Tap(
        double hCenter,
        double hEast,
        double hNorth,
        double stepMeters = DefaultSlopeStepMeters)
    {
        if (!double.IsFinite(hCenter) || !double.IsFinite(hEast) || !double.IsFinite(hNorth)
            || !double.IsFinite(stepMeters) || stepMeters <= 1e-6)
        {
            return 0.0;
        }

        double gx = (hEast - hCenter) / stepMeters;
        double gn = (hNorth - hCenter) / stepMeters;
        double tanSq = gx * gx + gn * gn;
        if (tanSq <= 1e-12)
        {
            return 0.0;
        }

        return DeterministicMath.Sqrt(tanSq / (1.0 + tanSq));
    }

    /// <summary>
    /// Symmetric latitude-based fallback timberline (m MSL): <c>2,150 m</c> at <c>|lat| = 44°</c>
    /// tapering smoothly to <c>600 m</c> at <c>|lat| = 65°</c> in both hemispheres.
    /// </summary>
    public static double FallbackTimberlineMeters(double latDeg)
    {
        double absLat = DeterministicMath.Abs(double.IsFinite(latDeg) ? latDeg : 48.0);
        double t = DeterministicMath.Clamp((absLat - 44.0) / (65.0 - 44.0), 0.0, 1.0);
        return DeterministicMath.Lerp(2150.0, 600.0, t);
    }

    /// <summary>
    /// Resolves the dominant mountain range and smoothly blended timberline / krummholz ceiling
    /// at WGS84 (<paramref name="lonDeg"/>, <paramref name="latDeg"/>).
    /// </summary>
    public static AlpineTreelineProfile ResolveProfile(double lonDeg, double latDeg)
    {
        double safeLon = GlobalBiomeModel.WrapLonDeg(double.IsFinite(lonDeg) ? lonDeg : 0.0);
        double safeLat = double.IsFinite(latDeg) ? latDeg : 48.0;

        if (DeterministicMath.Abs(safeLat) <= 23.5)
        {
            return new AlpineTreelineProfile(
                AlpineRangeId.TropicalPacific, 3400.0, 3700.0, OasisOnlyValleyForest: false);
        }

        double fallbackTimber = FallbackTimberlineMeters(safeLat);
        double fallbackKrummholz = fallbackTimber + 180.0;

        double weightSum = 0.0;
        double timberWeighted = 0.0;
        double krummholzWeighted = 0.0;
        double bestWeight = 0.0;
        AlpineRangeId dominant = AlpineRangeId.EuropeanFallback;

        for (int i = 0; i < Zones.Length; i++)
        {
            ref readonly RangeZone z = ref Zones[i];
            double w = ComputeBoxWeight(safeLon, safeLat, z.MinLon, z.MaxLon, z.MinLat, z.MaxLat, ZoneBlendMarginDeg);
            if (w <= 0.0)
            {
                continue;
            }

            double zTimber = z.TimberlineM;
            double zKrummholz = z.KrummholzCeilingM;
            if (z.Id == AlpineRangeId.NorwegianFjordsScandes)
            {
                ResolveNorwayCoastalTreeline(safeLon, safeLat, out zTimber, out zKrummholz);
            }
            else if (z.Id == AlpineRangeId.DinaricBalkanKarst)
            {
                ResolveDinaricCoastalTreeline(safeLon, safeLat, out zTimber, out zKrummholz);
            }

            weightSum += w;
            timberWeighted += w * zTimber;
            krummholzWeighted += w * zKrummholz;
            if (w > bestWeight)
            {
                bestWeight = w;
                dominant = z.Id;
            }
        }

        if (weightSum <= 1e-6)
        {
            return new AlpineTreelineProfile(
                AlpineRangeId.EuropeanFallback, fallbackTimber, fallbackKrummholz, OasisOnlyValleyForest: false);
        }

        double zoneBlend = DeterministicMath.Clamp(weightSum, 0.0, 1.0);
        double invW = 1.0 / weightSum;
        double avgTimber = timberWeighted * invW;
        double avgKrummholz = krummholzWeighted * invW;
        double finalTimber = DeterministicMath.Lerp(fallbackTimber, avgTimber, zoneBlend);
        double finalKrummholz = DeterministicMath.Lerp(fallbackKrummholz, avgKrummholz, zoneBlend);
        bool oasisOnly = dominant == AlpineRangeId.HighAtlas && bestWeight >= 0.5;
        if (oasisOnly)
        {
            finalTimber = 0.0;
            finalKrummholz = 0.0;
        }

        return new AlpineTreelineProfile(dominant, finalTimber, finalKrummholz, oasisOnly);
    }

    /// <summary>
    /// Classifies the dominant mountain range at (<paramref name="lonDeg"/>, <paramref name="latDeg"/>).
    /// </summary>
    public static AlpineRangeId ClassifyRange(double lonDeg, double latDeg) =>
        ResolveProfile(lonDeg, latDeg).Range;

    /// <summary>
    /// Evaluates whether a tree survives alpine elevation, krummholz stunting, and steep-slope
    /// culling, returning deterministic height/width scales and conifer/dwarf-pine species bias.
    /// </summary>
    public static AlpineTreeEvaluation Evaluate(
        double lonDeg,
        double latDeg,
        double elevMeters,
        double sinSlope,
        uint treeHash)
    {
        AlpineTreelineProfile profile = ResolveProfile(lonDeg, latDeg);
        return Evaluate(in profile, elevMeters, sinSlope, treeHash);
    }

    /// <summary>
    /// Fast overload reusing a pre-resolved <see cref="AlpineTreelineProfile"/> (0 B/call).
    /// </summary>
    public static AlpineTreeEvaluation Evaluate(
        in AlpineTreelineProfile profile,
        double elevMeters,
        double sinSlope,
        uint treeHash)
    {
        double safeSlope = double.IsFinite(sinSlope) ? DeterministicMath.Clamp(sinSlope, 0.0, 1.0) : 0.0;
        double safeElev = double.IsFinite(elevMeters) ? elevMeters : 0.0;

        // Hard steep-cliff cutoff (> ~42°): zero trees on sheer alpine/fjord cliffs everywhere.
        if (safeSlope > HardCutoffSlopeSin)
        {
            return new AlpineTreeEvaluation(false, 0.0, 0.0, 0.0, 0.0, 1.0, profile.Range);
        }

        // High Atlas: no continuous mountain forest — keep trees strictly on flat low-slope valley oases.
        if (profile.OasisOnlyValleyForest)
        {
            if (safeSlope > HighAtlasOasisMaxSlopeSin || safeElev > HighAtlasOasisMaxElevMeters)
            {
                return new AlpineTreeEvaluation(false, 0.0, 0.0, 0.0, 0.0, 0.0, profile.Range);
            }

            double slopeKeep = 1.0 - SmoothStep01(safeSlope / HighAtlasOasisMaxSlopeSin);
            double oasisDensity = 0.25 + 0.75 * slopeKeep;
            bool keepOasis = HashUnit(treeHash, 0xA175u) < oasisDensity;
            return new AlpineTreeEvaluation(keepOasis, oasisDensity, 0.85, 0.90, 0.0, 0.20, profile.Range);
        }

        // Slope taper across 32°..42° (sin 0.53..0.67).
        double slopeDensity = 1.0;
        double slopeHeight = 1.0;
        if (safeSlope > FullDensityMaxSlopeSin)
        {
            double u = (safeSlope - FullDensityMaxSlopeSin) / (HardCutoffSlopeSin - FullDensityMaxSlopeSin);
            double remain = 1.0 - DeterministicMath.Clamp(u, 0.0, 1.0);
            slopeDensity = remain * remain;
            slopeHeight = 0.42 + 0.58 * remain;
        }

        // Hard ceiling above the krummholz belt: zero trees on bare alpine summits/ridges.
        if (safeElev > profile.KrummholzCeilingMeters)
        {
            return new AlpineTreeEvaluation(false, 0.0, 0.0, 0.0, 1.0, 1.0, profile.Range);
        }

        double elevDensity = 1.0;
        double elevHeight = 1.0;
        double elevWidth = 1.0;
        double krummholzFactor = 0.0;
        double coniferBias = 0.0;

        // Deterministic micro-raggedness (±24 m) strictly inside the band below ceiling so
        // the timberline transition looks organic rather than a ruler-straight contour line.
        double jitterM = (HashUnit(treeHash, 0x5B2Du) - 0.5) * 48.0;
        double effectiveTimber = DeterministicMath.Max(0.0, profile.TimberlineMeters + jitterM);
        if (effectiveTimber > profile.KrummholzCeilingMeters - 10.0)
        {
            effectiveTimber = DeterministicMath.Max(0.0, profile.KrummholzCeilingMeters - 10.0);
        }

        if (safeElev > effectiveTimber)
        {
            double band = DeterministicMath.Max(profile.KrummholzCeilingMeters - effectiveTimber, 10.0);
            double k = DeterministicMath.Clamp((safeElev - effectiveTimber) / band, 0.0, 1.0);
            double ks = SmoothStep01(k);
            krummholzFactor = ks;

            // Smoothly reduce height from ~0.82 at timberline down to 0.14 (2–4 m dwarf-pine mats),
            // while keeping crown width wider (0.46) for prostrate Pinus mugo cushions.
            elevHeight = DeterministicMath.Lerp(0.82, MinKrummholzHeightScale, ks);
            elevWidth = DeterministicMath.Lerp(0.92, MinKrummholzWidthScale, ks);
            elevDensity = DeterministicMath.Lerp(0.90, 0.16, ks);
            coniferBias = DeterministicMath.Lerp(0.55, 1.0, ks);
        }
        else if (safeElev > effectiveTimber - SubTimberlineTransitionMeters)
        {
            double s = DeterministicMath.Clamp(
                (safeElev - (effectiveTimber - SubTimberlineTransitionMeters)) / SubTimberlineTransitionMeters,
                0.0, 1.0);
            double ss = SmoothStep01(s);
            elevHeight = DeterministicMath.Lerp(1.0, 0.82, ss);
            elevWidth = DeterministicMath.Lerp(1.0, 0.92, ss);
            elevDensity = DeterministicMath.Lerp(1.0, 0.90, ss);
            coniferBias = 0.55 * ss;
        }

        double combinedDensity = slopeDensity * elevDensity;
        bool keep = combinedDensity >= 0.9999 || HashUnit(treeHash, 0x3C91u) < combinedDensity;
        if (!keep)
        {
            return new AlpineTreeEvaluation(
                false, combinedDensity, elevHeight * slopeHeight, elevWidth, krummholzFactor, coniferBias, profile.Range);
        }

        double finalHeight = DeterministicMath.Clamp(elevHeight * slopeHeight, MinKrummholzHeightScale, 1.0);
        double finalWidth = DeterministicMath.Clamp(elevWidth * (0.72 + 0.28 * slopeHeight), MinKrummholzWidthScale, 1.0);
        return new AlpineTreeEvaluation(
            true, combinedDensity, finalHeight, finalWidth, krummholzFactor, coniferBias, profile.Range);
    }

    /// <summary>
    /// Applies alpine conifer / dwarf-pine species bias inside the upper sub-alpine and krummholz
    /// belt (e.g. *Pinus mugo* / dark Scots pine &amp; fir cushions in Alps/Tatras/Carpathians; hardy
    /// birch &amp; Scots pine in Norway/Scotland).
    /// </summary>
    public static int ResolveAlpineSpecies(
        int baseSpecies,
        double coniferBias,
        double krummholzFactor,
        AlpineRangeId range,
        uint speciesHash)
    {
        if (coniferBias <= 0.01 && krummholzFactor <= 0.01)
        {
            return baseSpecies;
        }

        uint mix = speciesHash ^ (speciesHash >> 13) ^ 0x9E3779B9u;
        double roll01 = (mix & 0xFFFFu) / 65536.0;
        if (krummholzFactor >= 0.15)
        {
            if (range == AlpineRangeId.NorwegianFjordsScandes)
            {
                // Subarctic Scandes treeline: mountain birch & dwarfed Scots pine.
                return roll01 < 0.58 ? ForestSpeciesCatalog.Birch : ForestSpeciesCatalog.ScotsPine;
            }

            if (range == AlpineRangeId.ScottishHighlands)
            {
                return roll01 < 0.65 ? ForestSpeciesCatalog.ScotsPine : ForestSpeciesCatalog.Birch;
            }

            // Alpine/Tatras/Carpathians/Pyrenees krummholz: dark olive Pinus mugo (ScotsPine/SilverFir/Spruce).
            if (roll01 < 0.54) return ForestSpeciesCatalog.ScotsPine;
            if (roll01 < 0.84) return ForestSpeciesCatalog.SilverFir;
            return ForestSpeciesCatalog.Spruce;
        }

        if (ForestSpeciesCatalog.IsConifer(baseSpecies))
        {
            return baseSpecies;
        }

        if (roll01 < coniferBias)
        {
            if (range == AlpineRangeId.NorwegianFjordsScandes)
            {
                return (mix & 1u) == 0u ? ForestSpeciesCatalog.Birch : ForestSpeciesCatalog.ScotsPine;
            }

            uint sub = (mix >> 16) % 100u;
            return sub < 48u ? ForestSpeciesCatalog.Spruce
                : (sub < 82u ? ForestSpeciesCatalog.ScotsPine : ForestSpeciesCatalog.SilverFir);
        }

        return baseSpecies;
    }

    private static void ResolveNorwayCoastalTreeline(
        double lonDeg, double latDeg, out double timberlineM, out double krummholzM)
    {
        // West Norwegian outer coast follows lon ≈ 5.1 + (lat - 58.5) * 0.62 from Rogaland to Lofoten.
        double coastLon = 5.1 + (latDeg - 58.5) * 0.62;
        double inlandDeg = lonDeg - coastLon;
        double inlandT = SmoothStep01((inlandDeg - 0.35) / 2.75);
        double northPenalty = SmoothStep01((latDeg - 63.0) / 6.0) * 140.0;

        timberlineM = DeterministicMath.Max(220.0, DeterministicMath.Lerp(350.0, 850.0, inlandT) - northPenalty);
        krummholzM = timberlineM + DeterministicMath.Lerp(110.0, 150.0, inlandT);
    }

    private static void ResolveDinaricCoastalTreeline(
        double lonDeg, double latDeg, out double timberlineM, out double krummholzM)
    {
        // Adriatic coast runs NW->SE near lon ≈ 15.0 + (44.5 - lat) * 1.15 (Velebit coastal karst lower).
        double coastLon = 15.0 + (44.5 - latDeg) * 1.15;
        double inlandDeg = lonDeg - coastLon;
        double inlandT = SmoothStep01((inlandDeg + 0.15) / 1.10);
        timberlineM = DeterministicMath.Lerp(1420.0, 1750.0, inlandT);
        krummholzM = timberlineM + 200.0;
    }

    private static double ComputeBoxWeight(
        double lon, double lat,
        double minLon, double maxLon,
        double minLat, double maxLat,
        double marginDeg)
    {
        double dLon = lon < minLon ? (minLon - lon) : (lon > maxLon ? (lon - maxLon) : 0.0);
        double dLat = lat < minLat ? (minLat - lat) : (lat > maxLat ? (lat - maxLat) : 0.0);
        if (dLon >= marginDeg || dLat >= marginDeg)
        {
            return 0.0;
        }

        if (dLon <= 0.0 && dLat <= 0.0)
        {
            return 1.0;
        }

        double dist = DeterministicMath.Sqrt(dLon * dLon + dLat * dLat);
        if (dist >= marginDeg)
        {
            return 0.0;
        }

        return 1.0 - SmoothStep01(dist / marginDeg);
    }

    private static double SmoothStep01(double t)
    {
        double c = DeterministicMath.Clamp(t, 0.0, 1.0);
        return c * c * (3.0 - 2.0 * c);
    }

    private static double HashUnit(uint hash, uint salt)
    {
        uint h = (hash ^ salt) * 2654435761u;
        h ^= h >> 16;
        h *= 2246822519u;
        h ^= h >> 13;
        return (h & 0xFFFFFFu) / 16777216.0;
    }
}
