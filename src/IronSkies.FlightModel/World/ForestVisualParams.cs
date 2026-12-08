using System;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.World;

/// <summary>Visual foliage season for forest rendering and canopy shading (spec 0017).</summary>
public enum ForestSeason
{
    Summer = 0,
    Autumn = 1,
    Winter = 2,
}

/// <summary>
/// Deterministic shader-space forest wind parameters derived from the active weather preset.
/// Godot horizontal XZ coordinates map ENU (+east, +north) to (+east, -north).
/// </summary>
public readonly record struct ForestWindState(
    float WindDirX,
    float WindDirZ,
    float NearWindStrength,
    float MidWindStrength,
    float LeanStrength,
    float GustFrequency);

/// <summary>Per-species foliage retention and autumn colour shift for a season.</summary>
public readonly record struct ForestSpeciesAppearance(
    float FoliageRetention,
    float AutumnTintStrength,
    bool IsDeciduous);

/// <summary>
/// Season-calibrated terrain canopy &amp; understory tint and coverage weights matching
/// <c>terrain_common.gdshaderinc</c>. <see cref="ForestSeason.Summer"/> values match the
/// pre-season shader constants bit-for-bit.
/// </summary>
public readonly record struct ForestCanopyAppearance(
    int SeasonMode,
    float AutumnAmount,
    float WinterAmount,
    float BroadleafTintR,
    float BroadleafTintG,
    float BroadleafTintB,
    float ConiferTintR,
    float ConiferTintG,
    float ConiferTintB,
    float CoarseBroadleafTintR,
    float CoarseBroadleafTintG,
    float CoarseBroadleafTintB,
    float CoarseConiferTintR,
    float CoarseConiferTintG,
    float CoarseConiferTintB,
    float FloorBroadleafTintR,
    float FloorBroadleafTintG,
    float FloorBroadleafTintB,
    float FloorConiferTintR,
    float FloorConiferTintG,
    float FloorConiferTintB,
    float BroadleafCoverageScale,
    float FloorBroadleafWeightScale);

/// <summary>
/// Pure, deterministic near-tree directional shadow casting policy (spec 0017 remaining work #5).
/// Keeps directional shadows bounded to close 3D near trees below the altitude gate.
/// </summary>
public readonly record struct ForestShadowParams(
    bool Enabled,
    float FadeStartMeters,
    float FadeEndMeters,
    float ShadowCullDistanceMeters,
    float AlphaScissor);

/// <summary>
/// Pure, deterministic low-sun, twilight, and moonlit-night calibration across near crowns,
/// trunks, impostors, mid billboards, and terrain canopy shading (spec 0017 remaining work #5).
/// Daylight elevations (&gt;= 16 deg) evaluate to exact identity so midday and golden-hour
/// captures remain bit-identical.
/// </summary>
public readonly record struct ForestLightingState(
    float LowSunAmount,
    float NightAmount,
    float FoliageDesaturation,
    float FoliageTintR,
    float FoliageTintG,
    float FoliageTintB,
    float NearCrownGain,
    float NearImpostorGain,
    float MidBillboardGain,
    float TrunkGain,
    float CanopyNightDesat,
    float CanopyNightGain);

/// <summary>
/// Engine-free, zero-allocation season, weather-wind, night-lighting, and near-shadow visual
/// parameter mapping for forest trees, roadside poplars, and terrain canopy shading (spec 0017).
/// Visual only — never read by <c>AircraftSimulator.Step</c>.
/// </summary>
public static class ForestVisualParams
{
    public const int ForestSpeciesCount = 6;
    public const int PoplarSpeciesIndex = 6;

    /// <summary>Baseline calm ambient sway strength matching <c>tree.gdshader</c> on main.</summary>
    public const float DefaultNearWindStrength = 0.085f;

    /// <summary>Baseline calm ambient sway strength matching <c>tree_impostor.gdshader</c> on main.</summary>
    public const float DefaultMidWindStrength = 0.035f;

    public const float DefaultShadowFadeStartMeters = 320.0f;
    public const float DefaultShadowFadeEndMeters = 520.0f;
    public const float DefaultShadowCullDistanceMeters = 420.0f;
    public const float DefaultShadowAlphaScissor = 0.44f;
    public const double MaxShadowAglMeters = 1200.0;
    public const float DaylightThresholdDegrees = 16.0f;

    public static readonly ForestLightingState DaylightLighting = new(
        LowSunAmount: 0.0f,
        NightAmount: 0.0f,
        FoliageDesaturation: 0.0f,
        FoliageTintR: 1.0f,
        FoliageTintG: 1.0f,
        FoliageTintB: 1.0f,
        NearCrownGain: 1.0f,
        NearImpostorGain: 1.0f,
        MidBillboardGain: 1.0f,
        TrunkGain: 1.0f,
        CanopyNightDesat: 0.0f,
        CanopyNightGain: 1.0f);

    public static readonly ForestWindState CalmWind = new(
        WindDirX: 0.0f,
        WindDirZ: 0.0f,
        NearWindStrength: DefaultNearWindStrength,
        MidWindStrength: DefaultMidWindStrength,
        LeanStrength: 0.0f,
        GustFrequency: 1.0f);

    private static readonly ForestCanopyAppearance SummerCanopy = new(
        SeasonMode: 0,
        AutumnAmount: 0.0f,
        WinterAmount: 0.0f,
        BroadleafTintR: 0.55f, BroadleafTintG: 0.71f, BroadleafTintB: 0.43f,
        ConiferTintR: 0.36f, ConiferTintG: 0.54f, ConiferTintB: 0.37f,
        CoarseBroadleafTintR: 0.50f, CoarseBroadleafTintG: 0.64f, CoarseBroadleafTintB: 0.40f,
        CoarseConiferTintR: 0.30f, CoarseConiferTintG: 0.44f, CoarseConiferTintB: 0.30f,
        FloorBroadleafTintR: 0.36f, FloorBroadleafTintG: 0.47f, FloorBroadleafTintB: 0.28f,
        FloorConiferTintR: 0.24f, FloorConiferTintG: 0.36f, FloorConiferTintB: 0.24f,
        BroadleafCoverageScale: 1.0f,
        FloorBroadleafWeightScale: 1.0f);

    private static readonly ForestCanopyAppearance AutumnCanopy = new(
        SeasonMode: 1,
        AutumnAmount: 1.0f,
        WinterAmount: 0.0f,
        BroadleafTintR: 0.86f, BroadleafTintG: 0.54f, BroadleafTintB: 0.24f,
        ConiferTintR: 0.36f, ConiferTintG: 0.54f, ConiferTintB: 0.37f,
        CoarseBroadleafTintR: 0.80f, CoarseBroadleafTintG: 0.50f, CoarseBroadleafTintB: 0.22f,
        CoarseConiferTintR: 0.30f, CoarseConiferTintG: 0.44f, CoarseConiferTintB: 0.30f,
        FloorBroadleafTintR: 0.54f, FloorBroadleafTintG: 0.36f, FloorBroadleafTintB: 0.18f,
        FloorConiferTintR: 0.24f, FloorConiferTintG: 0.36f, FloorConiferTintB: 0.24f,
        BroadleafCoverageScale: 0.94f,
        FloorBroadleafWeightScale: 0.85f);

    private static readonly ForestCanopyAppearance WinterCanopy = new(
        SeasonMode: 2,
        AutumnAmount: 0.0f,
        WinterAmount: 1.0f,
        BroadleafTintR: 0.55f, BroadleafTintG: 0.50f, BroadleafTintB: 0.44f,
        ConiferTintR: 0.36f, ConiferTintG: 0.54f, ConiferTintB: 0.37f,
        CoarseBroadleafTintR: 0.52f, CoarseBroadleafTintG: 0.48f, CoarseBroadleafTintB: 0.42f,
        CoarseConiferTintR: 0.30f, CoarseConiferTintG: 0.44f, CoarseConiferTintB: 0.30f,
        FloorBroadleafTintR: 0.54f, FloorBroadleafTintG: 0.50f, FloorBroadleafTintB: 0.44f,
        FloorConiferTintR: 0.24f, FloorConiferTintG: 0.36f, FloorConiferTintB: 0.24f,
        BroadleafCoverageScale: 0.45f,
        FloorBroadleafWeightScale: 0.38f);

    /// <summary>Parses <c>summer</c>, <c>autumn</c> (or <c>fall</c>), or <c>winter</c>.</summary>
    public static bool TryParseSeason(string? raw, out ForestSeason season)
    {
        if (string.IsNullOrWhiteSpace(raw))
        {
            season = ForestSeason.Summer;
            return false;
        }

        string trimmed = raw.Trim();
        if (string.Equals(trimmed, "summer", StringComparison.OrdinalIgnoreCase))
        {
            season = ForestSeason.Summer;
            return true;
        }

        if (string.Equals(trimmed, "autumn", StringComparison.OrdinalIgnoreCase)
            || string.Equals(trimmed, "fall", StringComparison.OrdinalIgnoreCase))
        {
            season = ForestSeason.Autumn;
            return true;
        }

        if (string.Equals(trimmed, "winter", StringComparison.OrdinalIgnoreCase))
        {
            season = ForestSeason.Winter;
            return true;
        }

        season = ForestSeason.Summer;
        return false;
    }

    /// <summary>
    /// Resolves the active visual season: CLI <c>--season</c> override takes precedence over
    /// optional preset season metadata, defaulting to <see cref="ForestSeason.Summer"/>.
    /// </summary>
    public static ForestSeason ResolveSeason(string? cliOverride, string? presetSeason = null)
    {
        if (TryParseSeason(cliOverride, out ForestSeason cliSeason))
        {
            return cliSeason;
        }

        if (TryParseSeason(presetSeason, out ForestSeason metaSeason))
        {
            return metaSeason;
        }

        return ForestSeason.Summer;
    }

    /// <summary>
    /// True for deciduous broadleaf forest species (0=beech, 1=oak, 5=birch) and
    /// roadside Lombardy poplars (6); false for evergreen conifers (2=spruce, 3=pine, 4=fir).
    /// </summary>
    public static bool IsDeciduousSpecies(int speciesIndex) =>
        speciesIndex is 0 or 1 or 5 or PoplarSpeciesIndex;

    public static ForestSpeciesAppearance GetSpeciesAppearance(ForestSeason season, int speciesIndex)
    {
        bool deciduous = IsDeciduousSpecies(speciesIndex);
        if (!deciduous)
        {
            return new ForestSpeciesAppearance(1.0f, 0.0f, IsDeciduous: false);
        }

        return season switch
        {
            ForestSeason.Autumn => new ForestSpeciesAppearance(0.92f, 1.0f, IsDeciduous: true),
            ForestSeason.Winter => new ForestSpeciesAppearance(0.0f, 0.0f, IsDeciduous: true),
            _ => new ForestSpeciesAppearance(1.0f, 0.0f, IsDeciduous: true),
        };
    }

    public static ForestCanopyAppearance GetCanopyAppearance(ForestSeason season) => season switch
    {
        ForestSeason.Autumn => AutumnCanopy,
        ForestSeason.Winter => WinterCanopy,
        _ => SummerCanopy,
    };

    /// <summary>Computes shader wind uniforms from an optional <see cref="WeatherPreset"/>.</summary>
    public static ForestWindState ComputeWind(WeatherPreset? preset) =>
        preset is null
            ? CalmWind
            : ComputeWind(preset.SurfaceWindSpeedMs, preset.SurfaceWindDirectionDeg, preset.SurfaceTurbulence);

    /// <summary>
    /// Computes deterministic, allocation-free shader wind uniforms from surface wind
    /// speed (m/s), meteorological from-direction (degrees clockwise from north), and
    /// surface turbulence ([0..1]). Calm wind returns <see cref="CalmWind"/> exactly.
    /// </summary>
    public static ForestWindState ComputeWind(
        double surfaceWindSpeedMs,
        double surfaceWindDirectionDeg,
        double surfaceTurbulence)
    {
        double speed = double.IsFinite(surfaceWindSpeedMs)
            ? DeterministicMath.Clamp(surfaceWindSpeedMs, 0.0, 35.0)
            : 0.0;
        double turb = double.IsFinite(surfaceTurbulence)
            ? DeterministicMath.Clamp(surfaceTurbulence, 0.0, 1.0)
            : 0.0;
        if (speed <= 0.001 && turb <= 0.001)
        {
            return CalmWind;
        }

        float dirX = 0.0f;
        float dirZ = 0.0f;
        if (speed > 0.001 && double.IsFinite(surfaceWindDirectionDeg))
        {
            double rad = surfaceWindDirectionDeg * DeterministicMath.DegToRad;
            // Meteorological "from" -> downwind vector in ENU: east = -sin, north = -cos.
            // Godot horizontal XZ maps +X = east, +Z = -north (south).
            dirX = (float)(-DeterministicMath.Sin(rad));
            dirZ = (float)(DeterministicMath.Cos(rad));
        }

        double near = DeterministicMath.Clamp(
            DefaultNearWindStrength + 0.032 * speed + 0.14 * turb,
            DefaultNearWindStrength,
            0.85);
        double mid = near * (DefaultMidWindStrength / DefaultNearWindStrength);
        double lean = DeterministicMath.Clamp(0.036 * speed + 0.0012 * speed * speed, 0.0, 0.95);
        double freq = DeterministicMath.Clamp(1.0 + 0.045 * speed + 0.30 * turb, 1.0, 2.2);

        return new ForestWindState(
            WindDirX: dirX,
            WindDirZ: dirZ,
            NearWindStrength: (float)near,
            MidWindStrength: (float)mid,
            LeanStrength: (float)lean,
            GustFrequency: (float)freq);
    }

    /// <summary>
    /// Evaluates near-tree shadow casting parameters for a given CLI/settings toggle,
    /// camera height AGL, and active directional light energy.
    /// </summary>
    public static ForestShadowParams ComputeShadowParams(
        bool shadowsEnabled,
        double aglMeters,
        float directionalLightEnergy)
    {
        if (!shadowsEnabled
            || !double.IsFinite(aglMeters)
            || aglMeters > MaxShadowAglMeters
            || !float.IsFinite(directionalLightEnergy)
            || directionalLightEnergy <= 0.01f)
        {
            return new ForestShadowParams(
                Enabled: false,
                FadeStartMeters: DefaultShadowFadeStartMeters,
                FadeEndMeters: DefaultShadowFadeEndMeters,
                ShadowCullDistanceMeters: 0.0f,
                AlphaScissor: 0.40f);
        }

        return new ForestShadowParams(
            Enabled: true,
            FadeStartMeters: DefaultShadowFadeStartMeters,
            FadeEndMeters: DefaultShadowFadeEndMeters,
            ShadowCullDistanceMeters: DefaultShadowCullDistanceMeters,
            AlphaScissor: DefaultShadowAlphaScissor);
    }

    /// <summary>
    /// Computes deterministic, allocation-free twilight/night foliage and canopy calibration
    /// across solar elevation in degrees. Elevations &gt;= 16 deg return <see cref="DaylightLighting"/>.
    /// </summary>
    public static ForestLightingState ComputeLighting(float sunElevationDegrees)
    {
        if (!float.IsFinite(sunElevationDegrees) || sunElevationDegrees >= DaylightThresholdDegrees)
        {
            return DaylightLighting;
        }

        double deg = DeterministicMath.Clamp(sunElevationDegrees, -90.0, DaylightThresholdDegrees);
        double lowSun = SmoothDown(16.0, 2.0, deg);
        double night = SmoothDown(1.5, -6.0, deg);

        double foliageDesat = 0.10 * lowSun + 0.54 * night;
        double tintR = 1.0 - 0.28 * night;
        double tintG = 1.0 - 0.14 * night;
        double tintB = 1.0 + 0.08 * night;

        double nearCrownGain = 1.0 - 0.16 * night;
        double nearImpostorGain = 1.0 - 0.08 * lowSun - 0.24 * night;
        double midBillboardGain = 1.0 - 0.10 * lowSun - 0.28 * night;
        double trunkGain = 1.0 - 0.06 * lowSun - 0.18 * night;
        double canopyDesat = 0.08 * lowSun + 0.52 * night;
        double canopyGain = 1.0 - 0.10 * night;

        return new ForestLightingState(
            LowSunAmount: (float)lowSun,
            NightAmount: (float)night,
            FoliageDesaturation: (float)foliageDesat,
            FoliageTintR: (float)tintR,
            FoliageTintG: (float)tintG,
            FoliageTintB: (float)tintB,
            NearCrownGain: (float)nearCrownGain,
            NearImpostorGain: (float)nearImpostorGain,
            MidBillboardGain: (float)midBillboardGain,
            TrunkGain: (float)trunkGain,
            CanopyNightDesat: (float)canopyDesat,
            CanopyNightGain: (float)canopyGain);
    }

    private static double SmoothDown(double highEdge, double lowEdge, double x)
    {
        double t = DeterministicMath.Clamp((highEdge - x) / (highEdge - lowEdge), 0.0, 1.0);
        return t * t * (3.0 - 2.0 * t);
    }
}
