using System.Globalization;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;

namespace IronSkies.FlightModel.Atmosphere;

/// <summary>
/// Text code naming a semi-dynamic weather realization generated from a predefined preset
/// (spec 0117), for example <c>preset:06-normandy-overlord-front:seed=48291</c> or
/// <c>preset:channel-front:seed=77:constant</c>.
/// </summary>
/// <param name="PresetId">Name of the source preset in <see cref="WeatherLibrary"/>.</param>
/// <param name="Seed">Deterministic seed controlling synoptic shift, perturbations, and local cells.</param>
/// <param name="Constant">When true, keeps the seeded <c>t = 0</c> state constant without flight-time evolution.</param>
public readonly record struct PresetWeatherCode(string PresetId, ulong Seed, bool Constant = false)
{
    public const string Prefix = "preset:";

    public static bool IsCode(string? text) =>
        text?.StartsWith(Prefix, StringComparison.Ordinal) == true;

    public static bool TryParse(string? text, out PresetWeatherCode code)
    {
        code = default;
        if (!IsCode(text))
        {
            return false;
        }

        string[] parts = text!.Split(':');
        if (parts.Length < 2 || string.IsNullOrWhiteSpace(parts[1]))
        {
            return false;
        }

        string presetId = parts[1].Trim();
        if (presetId.Length == 0 || presetId.Any(char.IsWhiteSpace))
        {
            return false;
        }

        ulong seed = 1;
        bool constant = false;
        for (int i = 2; i < parts.Length; i++)
        {
            if (parts[i] == "constant")
            {
                constant = true;
            }
            else if (parts[i].StartsWith("seed=", StringComparison.Ordinal)
                && ulong.TryParse(parts[i].AsSpan(5), NumberStyles.None, CultureInfo.InvariantCulture, out ulong parsedSeed))
            {
                seed = parsedSeed;
            }
            else
            {
                return false;
            }
        }

        code = new PresetWeatherCode(presetId, seed, constant);
        return true;
    }

    public override string ToString() =>
        FormattableString.Invariant($"{Prefix}{PresetId}:seed={Seed}")
        + (Constant ? ":constant" : "");
}

/// <summary>
/// Generates deterministic, meteorologically coherent semi-dynamic weather realizations
/// anchored to any predefined <see cref="WeatherPreset"/> (monthly continental map, curated
/// continental preset, uniform preset, or external drop-in JSON; spec 0117).
/// <para>
/// Pure <see cref="double"/> + <see cref="DeterministicMath"/>; runs at session start / launcher
/// selection (never inside the per-frame loop) and returns a <see cref="WeatherNetProtocol.Canonical"/>
/// preset ready for identical simulation across single-player, server, client, and replay.
/// </para>
/// </summary>
public static class PresetWeatherGenerator
{
    private const double EuropeAnchorLatDeg = 48.5;
    private const double EuropeAnchorLonDeg = 8.0;
    private const double MaxWireBudgetBytes = WeatherNetProtocol.MaxMessageBytes - 1_536;

    /// <summary>Deterministic session cloud-pattern seed linked to a <see cref="PresetWeatherCode"/>.</summary>
    public static ulong CloudSeed(PresetWeatherCode code) =>
        new Draw(code.Seed, $"preset-clouds:{code.PresetId}").Hash("session");

    /// <summary>
    /// Generates a semi-dynamic <see cref="WeatherPreset"/> anchored to <paramref name="basePreset"/>.
    /// </summary>
    public static WeatherPreset Generate(
        WeatherPreset basePreset,
        PresetWeatherCode code,
        double startUtcHours = 12.0,
        double? refLatDeg = null,
        double? refLonDeg = null)
    {
        ArgumentNullException.ThrowIfNull(basePreset);
        double clampedStartH = double.IsFinite(startUtcHours)
            ? DeterministicMath.Clamp(startUtcHours, 0.0, 24.0)
            : 12.0;

        string generatedName = (code with { PresetId = basePreset.Name }).ToString();
        var draw = new Draw(code.Seed, $"preset:{basePreset.Name}");

        WeatherPreset built = basePreset.HasRegions
            ? GenerateRegional(basePreset, generatedName, code.Constant, clampedStartH, refLatDeg, refLonDeg, in draw)
            : GenerateUniform(basePreset, generatedName, code.Constant, clampedStartH, refLatDeg ?? 49.27, refLonDeg ?? -0.36, in draw);

        return WeatherNetProtocol.Canonical(built);
    }

    /// <summary>
    /// Freezes a dynamically evolving preset (regional dynamics or timeline) at
    /// <paramref name="elapsedSec"/> for deterministic captures (<c>--weather-elapsed</c>) and tests.
    /// </summary>
    public static WeatherPreset SnapshotAt(WeatherPreset preset, double elapsedSec, double latDeg, double lonDeg)
    {
        ArgumentNullException.ThrowIfNull(preset);
        if (!double.IsFinite(elapsedSec) || elapsedSec <= 0.0)
        {
            return preset;
        }

        if (preset.Timeline is { } timeline)
        {
            return WeatherNetProtocol.Canonical(
                timeline.StateAt(timeline.LocalTimeSec(latDeg, lonDeg, elapsedSec), preset.Name, preset.DisplayName, preset.Summary));
        }

        if (!preset.Dynamics.IsActive)
        {
            return preset;
        }

        RegionalWeatherDynamics dyn = preset.Dynamics;
        DynamicsModulation baseMod = dyn.EvaluateModulation(latDeg, lonDeg, elapsedSec);

        var movedRegions = new WeatherRegion[preset.Regions.Count];
        for (int i = 0; i < preset.Regions.Count; i++)
        {
            WeatherRegion r = preset.Regions[i];
            dyn.AdvectFeature(r.LatDeg, r.LonDeg, elapsedSec, out double movedLat, out double movedLon);
            DynamicsModulation rMod = dyn.EvaluateModulation(movedLat, movedLon, elapsedSec);
            movedRegions[i] = FreezeRegion(r, movedLat, movedLon, in rMod);
        }

        Vec3 baseWind = preset.WindAt(WeatherPreset.ReferenceHeightM);
        RegionalWeatherDynamics.ApplyWind(baseWind.X, baseWind.Y, in baseMod, 35.0, out double bE, out double bN);
        double bSpeed = DeterministicMath.Sqrt(bE * bE + bN * bN);
        double bDir = bSpeed > 1e-6
            ? WeatherRegion.NormalizeDirection(DeterministicMath.Atan2(-bE, -bN) / DeterministicMath.DegToRad)
            : preset.SurfaceWindDirectionDeg;

        double bTemp = DeterministicMath.Clamp(
            preset.SurfaceTemperatureOffsetC + baseMod.TempDeltaC,
            WeatherRegion.MinTemperatureOffsetC,
            WeatherRegion.MaxTemperatureOffsetC);
        double? bFreeze = preset.FreezingLevelMslM is { } fz
            ? DeterministicMath.Max(0.0, fz + baseMod.TempDeltaC / WeatherRegion.StandardLapseRateCPerM)
            : null;
        double? bVis = preset.VisibilityKm is { } vk
            ? DeterministicMath.Clamp(vk * baseMod.VisibilityScale, 0.4, 150.0)
            : null;
        double bPrecip = DeterministicMath.Clamp(preset.PrecipitationIntensity * baseMod.PrecipScale, 0.0, 1.0);
        double bStorm = DeterministicMath.Clamp(preset.ThunderstormActivity * baseMod.StormScale, 0.0, 1.0);
        CloudLayerSpec[] bClouds = FreezeLayers(preset.CloudLayers, in baseMod);

        return WeatherNetProtocol.Canonical(new WeatherPreset(
            preset.Name, bSpeed, bDir, preset.ShearExponent, preset.GradientHeightM,
            preset.SurfaceTurbulence, preset.TurbulenceScaleHeightM, preset.TurbulenceFloor,
            bVis, preset.HazeTopM, preset.Season, preset.DisplayName, preset.Summary,
            bTemp, bFreeze, bClouds,
            bPrecip <= 0.0 ? null : preset.ExplicitPrecipitationKind, bPrecip, bStorm,
            movedRegions, preset.Month, preset.Scope, preset.Profile, timeline: null,
            dynamics: RegionalWeatherDynamics.None));
    }

    private static WeatherPreset GenerateRegional(
        WeatherPreset basePreset,
        string generatedName,
        bool constant,
        double startUtcHours,
        double? refLatDeg,
        double? refLonDeg,
        in Draw draw)
    {
        // Measure preset's synoptic character to calibrate macro shift and dynamics realistically.
        double avgWind = basePreset.SurfaceWindSpeedMs;
        double maxPrecip = basePreset.PrecipitationIntensity;
        double maxStorm = basePreset.ThunderstormActivity;
        int fogRegions = 0;
        double windESum = 0.0, windNSum = 0.0;
        for (int i = 0; i < basePreset.Regions.Count; i++)
        {
            WeatherRegion r = basePreset.Regions[i];
            avgWind += r.SurfaceWindSpeedMs;
            maxPrecip = DeterministicMath.Max(maxPrecip, r.PrecipitationIntensity);
            maxStorm = DeterministicMath.Max(maxStorm, r.ThunderstormActivity);
            if ((r.VisibilityKm ?? 80.0) <= 3.0 && r.SurfaceWindSpeedMs <= 5.5)
            {
                fogRegions++;
            }

            Vec3 w = r.WindAt(WeatherPreset.ReferenceHeightM);
            windESum += w.X;
            windNSum += w.Y;
        }

        int regCount = basePreset.Regions.Count;
        avgWind /= (regCount + 1);
        bool isCalmOrFog = fogRegions >= 3 || (avgWind < 5.0 && maxPrecip < 0.35);

        // Compute authored region envelope and anchor. Keep exact Europe anchor/clamps when
        // the preset is European and spawn is inside (or omitted); otherwise shift/clamp to spawn.
        double minAuthLat = double.PositiveInfinity, maxAuthLat = double.NegativeInfinity;
        double minAuthLon = double.PositiveInfinity, maxAuthLon = double.NegativeInfinity;
        double sumSinLon = 0.0, sumCosLon = 0.0, sumLat = 0.0;
        for (int i = 0; i < regCount; i++)
        {
            WeatherRegion r = basePreset.Regions[i];
            if (r.LatDeg < minAuthLat) minAuthLat = r.LatDeg;
            if (r.LatDeg > maxAuthLat) maxAuthLat = r.LatDeg;
            if (r.LonDeg < minAuthLon) minAuthLon = r.LonDeg;
            if (r.LonDeg > maxAuthLon) maxAuthLon = r.LonDeg;
            sumLat += r.LatDeg;
            double lonRad = r.LonDeg * DeterministicMath.DegToRad;
            sumSinLon += DeterministicMath.Sin(lonRad);
            sumCosLon += DeterministicMath.Cos(lonRad);
        }

        double authCenterLat = regCount > 0 ? sumLat / regCount : EuropeAnchorLatDeg;
        double authCenterLon = regCount > 0
            ? WeatherMapPreviewModel.WrapLonDeg(DeterministicMath.Atan2(sumSinLon, sumCosLon) / DeterministicMath.DegToRad)
            : EuropeAnchorLonDeg;
        bool authoredInEurope = regCount > 0
            && minAuthLat >= 25.0 && maxAuthLat <= 68.0
            && minAuthLon >= -20.0 && maxAuthLon <= 40.0;
        bool refOutsidePreset = false;
        double shiftLat = 0.0;
        double shiftLon = 0.0;
        if (refLatDeg is { } rLat && refLonDeg is { } rLon && double.IsFinite(rLat) && double.IsFinite(rLon))
        {
            double cleanRefLon = WeatherMapPreviewModel.WrapLonDeg(rLon);
            bool refInEuropeTheatre = rLat >= 24.0 && rLat <= 68.0 && cleanRefLon >= -20.0 && cleanRefLon <= 48.0;
            bool insidePresetEnvelope = authoredInEurope
                ? refInEuropeTheatre
                : (rLat >= minAuthLat - 2.0 && rLat <= maxAuthLat + 2.0
                    && cleanRefLon >= minAuthLon - 2.0 && cleanRefLon <= maxAuthLon + 2.0);
            if (!insidePresetEnvelope)
            {
                double dLonToAuth = WeatherMapPreviewModel.WrapLonDeg(cleanRefLon - authCenterLon);
                refOutsidePreset = true;
                shiftLat = rLat - authCenterLat;
                shiftLon = dLonToAuth;
            }
        }

        bool useEuropeClamps = authoredInEurope && !refOutsidePreset;
        double pivotLatDeg = useEuropeClamps ? EuropeAnchorLatDeg : authCenterLat;
        double pivotLonDeg = useEuropeClamps ? EuropeAnchorLonDeg : authCenterLon;
        double anchorLatDeg = useEuropeClamps
            ? EuropeAnchorLatDeg
            : DeterministicMath.Clamp(authCenterLat + shiftLat, -72.0, 72.0);
        double anchorLonDeg = useEuropeClamps
            ? EuropeAnchorLonDeg
            : WeatherMapPreviewModel.WrapLonDeg(authCenterLon + shiftLon);

        // Coherent synoptic macro displacement & subtle rotation around anchor.
        double latSpan = isCalmOrFog ? 1.05 : 1.75;
        double lonSpan = isCalmOrFog ? 1.60 : 2.70;
        double macroDLat = (draw["macro.lat"] * 2.0 - 1.0) * latSpan;
        double macroDLon = (draw["macro.lon"] * 2.0 - 1.0) * lonSpan;
        double macroRotRad = (draw["macro.rot"] * 2.0 - 1.0) * (isCalmOrFog ? 5.5 : 9.5) * DeterministicMath.DegToRad;
        double cosRot = DeterministicMath.Cos(macroRotRad);
        double sinRot = DeterministicMath.Sin(macroRotRad);

        // Correlated continental-scale anomalies so the whole airmass stays meteorologically coherent.
        double macroTempDelta = (draw["macro.temp"] * 2.0 - 1.0) * 2.3;
        double macroWindScale = 0.86 + draw["macro.windScale"] * 0.28; // [0.86, 1.14]
        double macroWindVeerDeg = (draw["macro.windVeer"] * 2.0 - 1.0) * 12.0;
        double macroCloudShift = (draw["macro.cloud"] * 2.0 - 1.0) * 0.09;
        double macroPrecipScale = 0.84 + draw["macro.precip"] * 0.34; // [0.84, 1.18]
        double macroVisScale = 0.86 + draw["macro.vis"] * 0.28;      // [0.86, 1.14]

        // Perturb baseline atmosphere.
        double baseWindSpeed = DeterministicMath.Clamp(
            basePreset.SurfaceWindSpeedMs * macroWindScale * (0.90 + draw["base.wind"] * 0.20), 0.0, 32.0);
        double baseWindDir = WeatherRegion.NormalizeDirection(
            basePreset.SurfaceWindDirectionDeg + macroWindVeerDeg + (draw["base.dir"] * 2.0 - 1.0) * 8.0);
        double baseTurb = DeterministicMath.Clamp(
            basePreset.SurfaceTurbulence * (0.85 + draw["base.turb"] * 0.30), 0.0, 0.96);
        double baseTurbFloor = DeterministicMath.Min(baseTurb, basePreset.TurbulenceFloor * (0.85 + draw["base.turb"] * 0.30));
        double baseTemp = DeterministicMath.Clamp(
            basePreset.SurfaceTemperatureOffsetC + macroTempDelta,
            WeatherRegion.MinTemperatureOffsetC,
            WeatherRegion.MaxTemperatureOffsetC);
        double? baseFreeze = PerturbFreezing(basePreset.FreezingLevelMslM, macroTempDelta);
        double? baseVis = basePreset.VisibilityKm is { } bv
            ? DeterministicMath.Clamp(bv * macroVisScale * (0.90 + draw["base.vis"] * 0.20), 0.6, 140.0)
            : null;
        double? baseHaze = basePreset.HazeTopM is { } bh
            ? DeterministicMath.Clamp(bh * (0.88 + draw["base.haze"] * 0.24), 120.0, 6_000.0)
            : null;
        CloudLayerSpec[] baseClouds = PerturbLayers(basePreset.CloudLayers, macroCloudShift, "base", in draw);
        double basePrecip = basePreset.PrecipitationIntensity > 0.0
            ? DeterministicMath.Clamp(basePreset.PrecipitationIntensity * macroPrecipScale, 0.04, 1.0)
            : 0.0;
        double baseStorm = basePreset.ThunderstormActivity > 0.0
            ? DeterministicMath.Clamp(basePreset.ThunderstormActivity * (0.80 + draw["base.storm"] * 0.40), 0.04, 1.0)
            : 0.0;
        PrecipitationKind? baseKind = ResolvePrecipKind(basePreset.ExplicitPrecipitationKind, basePrecip, baseFreeze, baseTemp);

        // Perturb every authored region coherently.
        var regions = new List<WeatherRegion>(regCount + 4);
        var usedNames = new HashSet<string>(StringComparer.Ordinal);
        for (int i = 0; i < regCount; i++)
        {
            WeatherRegion r = basePreset.Regions[i];
            string key = $"r.{r.Name}";

            // Macro synoptic rotation + translation + local jitter.
            double dLat0 = r.LatDeg - pivotLatDeg;
            double dLon0 = WeatherMapPreviewModel.WrapLonDeg(r.LonDeg - pivotLonDeg);
            double rotLat = anchorLatDeg + dLat0 * cosRot - dLon0 * sinRot * 0.65;
            double rotLon = anchorLonDeg + dLat0 * sinRot * 1.15 + dLon0 * cosRot;
            double localDLat = (draw[key + ".lat"] * 2.0 - 1.0) * 0.62;
            double localDLon = (draw[key + ".lon"] * 2.0 - 1.0) * 0.92;
            double lat = useEuropeClamps
                ? DeterministicMath.Clamp(rotLat + macroDLat + localDLat, 28.0, 66.0)
                : DeterministicMath.Clamp(rotLat + macroDLat + localDLat, -72.0, 72.0);
            double lon = useEuropeClamps
                ? DeterministicMath.Clamp(rotLon + macroDLon + localDLon, -16.0, 36.0)
                : WeatherMapPreviewModel.WrapLonDeg(rotLon + macroDLon + localDLon);

            double radiusScale = 0.86 + draw[key + ".rad"] * 0.30; // [0.86, 1.16]
            double innerKm = DeterministicMath.Max(0.0, r.InnerRadiusKm * radiusScale);
            double outerKm = DeterministicMath.Max(innerKm + 15.0, r.OuterRadiusKm * radiusScale);
            double weight = DeterministicMath.Clamp(r.Weight * (0.88 + draw[key + ".w"] * 0.24), 0.2, 4.0);

            double localTempDelta = macroTempDelta + (draw[key + ".temp"] * 2.0 - 1.0) * 1.3;
            double tempOffset = DeterministicMath.Clamp(
                r.SurfaceTemperatureOffsetC + localTempDelta,
                WeatherRegion.MinTemperatureOffsetC,
                WeatherRegion.MaxTemperatureOffsetC);
            double? freeze = PerturbFreezing(r.FreezingLevelMslM, localTempDelta);

            double windSpeed = DeterministicMath.Clamp(
                r.SurfaceWindSpeedMs * macroWindScale * (0.84 + draw[key + ".wind"] * 0.32), 0.2, 34.0);
            // Keep fog banks calm so WeatherRules / physical realism stay intact.
            if (HasFogLayer(r.CloudLayers) && windSpeed > 5.2)
            {
                windSpeed = DeterministicMath.Min(windSpeed, 5.2);
            }

            double windDir = WeatherRegion.NormalizeDirection(
                r.SurfaceWindDirectionDeg + macroWindVeerDeg + (draw[key + ".dir"] * 2.0 - 1.0) * 11.0);
            double turb = DeterministicMath.Clamp(r.SurfaceTurbulence * (0.82 + draw[key + ".turb"] * 0.36), 0.02, 0.96);
            double turbFloor = DeterministicMath.Min(turb, r.TurbulenceFloor * (0.82 + draw[key + ".turb"] * 0.36));
            double? vis = r.VisibilityKm is { } rv
                ? DeterministicMath.Clamp(rv * macroVisScale * (0.82 + draw[key + ".vis"] * 0.38), 0.6, 140.0)
                : null;
            double? fogTop = r.FogTopMslM is { } rf
                ? DeterministicMath.Clamp(rf * (0.88 + draw[key + ".fogTop"] * 0.24), 120.0, 5_500.0)
                : null;

            CloudLayerSpec[] layers = PerturbLayers(r.CloudLayers, macroCloudShift, key, in draw);
            double precip = r.PrecipitationIntensity > 0.0
                ? DeterministicMath.Clamp(r.PrecipitationIntensity * macroPrecipScale * (0.82 + draw[key + ".prec"] * 0.36), 0.05, 1.0)
                : 0.0;
            double storm = r.ThunderstormActivity > 0.0
                ? DeterministicMath.Clamp(r.ThunderstormActivity * (0.76 + draw[key + ".storm"] * 0.48), 0.05, 1.0)
                : 0.0;
            double effFreeze = freeze ?? WeatherRegion.DeriveFreezingLevelMslM(tempOffset);
            if (effFreeze < 1_200.0 && storm > 0.40)
            {
                storm = 0.40;
            }

            PrecipitationKind? kind = ResolvePrecipKind(r.ExplicitPrecipitationKind, precip, freeze, tempOffset);
            WeatherProfile? profile = PerturbProfile(r.Profile, localTempDelta, macroWindScale, macroWindVeerDeg);

            usedNames.Add(r.Name);
            regions.Add(new WeatherRegion(
                r.Name, lat, lon, innerKm, outerKm, windSpeed, windDir,
                r.ShearExponent, r.GradientHeightM, turb, r.TurbulenceScaleHeightM, turbFloor,
                vis, fogTop, tempOffset, freeze, layers, kind, precip, storm, weight, profile));
        }

        // Inject 2..3 procedural sub-synoptic mesoscale cells anchored to existing regions.
        int mesoscaleWanted = regCount <= RegionalWeatherMap.MaxRegions - 3
            ? 2 + (draw["meso.count"] > 0.45 ? 1 : 0)
            : 0;
        var mesoscale = BuildMesoscaleCells(regions, usedNames, mesoscaleWanted, useEuropeClamps, in draw);
        for (int i = 0; i < mesoscale.Count; i++)
        {
            regions.Add(mesoscale[i]);
        }

        RegionalWeatherDynamics dynamics = constant
            ? RegionalWeatherDynamics.None
            : BuildRegionalDynamics(basePreset, windESum, windNSum, regCount, isCalmOrFog, maxPrecip, maxStorm, startUtcHours, anchorLatDeg, in draw);

        WeatherProfile? baseProfile = PerturbProfile(basePreset.Profile, macroTempDelta, macroWindScale, macroWindVeerDeg);
        WeatherPreset candidate = BuildRegionalPreset(
            basePreset, generatedName, baseWindSpeed, baseWindDir, baseTurb, baseTurbFloor,
            baseVis, baseHaze, baseTemp, baseFreeze, baseClouds, baseKind, basePrecip, baseStorm,
            regions.ToArray(), baseProfile, dynamics);

        // Guard against oversized custom drop-in presets by trimming procedural mesoscale cells if needed.
        if (mesoscale.Count > 0 && ExceedsWireBudget(candidate))
        {
            regions.RemoveRange(regCount, mesoscale.Count);
            candidate = BuildRegionalPreset(
                basePreset, generatedName, baseWindSpeed, baseWindDir, baseTurb, baseTurbFloor,
                baseVis, baseHaze, baseTemp, baseFreeze, baseClouds, baseKind, basePrecip, baseStorm,
                regions.ToArray(), baseProfile, dynamics);
        }

        return candidate;
    }

    private static WeatherPreset BuildRegionalPreset(
        WeatherPreset basePreset,
        string name,
        double windSpeed,
        double windDir,
        double turb,
        double turbFloor,
        double? vis,
        double? haze,
        double tempOffset,
        double? freeze,
        CloudLayerSpec[] clouds,
        PrecipitationKind? kind,
        double precip,
        double storm,
        WeatherRegion[] regions,
        WeatherProfile? profile,
        RegionalWeatherDynamics dynamics) =>
        new(
            name, windSpeed, windDir, basePreset.ShearExponent, basePreset.GradientHeightM,
            turb, basePreset.TurbulenceScaleHeightM, turbFloor, vis, haze,
            basePreset.Season, basePreset.DisplayName, basePreset.Summary,
            tempOffset, freeze, clouds, kind, precip, storm,
            regions, basePreset.Month, basePreset.Scope, profile, timeline: null, dynamics: dynamics);

    private static List<WeatherRegion> BuildMesoscaleCells(
        List<WeatherRegion> perturbedRegions,
        HashSet<string> usedNames,
        int count,
        bool useEuropeClamps,
        in Draw draw)
    {
        var cells = new List<WeatherRegion>(count);
        if (count <= 0 || perturbedRegions.Count == 0)
        {
            return cells;
        }

        for (int k = 0; k < count; k++)
        {
            string key = $"meso.{k}";
            int anchorIdx = (int)(draw.Hash(key + ".anchor") % (ulong)perturbedRegions.Count);
            WeatherRegion anchor = perturbedRegions[anchorIdx];

            double dLat = (draw[key + ".dlat"] * 2.0 - 1.0) * 1.45;
            double dLon = (draw[key + ".dlon"] * 2.0 - 1.0) * 2.10;
            double lat = useEuropeClamps
                ? DeterministicMath.Clamp(anchor.LatDeg + dLat, 32.0, 62.5)
                : DeterministicMath.Clamp(anchor.LatDeg + dLat, -72.0, 72.0);
            double lon = useEuropeClamps
                ? DeterministicMath.Clamp(anchor.LonDeg + dLon, -10.0, 29.0)
                : WeatherMapPreviewModel.WrapLonDeg(anchor.LonDeg + dLon);
            double innerKm = 36.0 + draw[key + ".in"] * 34.0;   // 36..70 km
            double outerKm = innerKm + 70.0 + draw[key + ".out"] * 50.0; // 106..190 km

            string cellName = $"meso-cell-{k + 1}";
            while (!usedNames.Add(cellName))
            {
                cellName += "x";
            }

            double effFreeze = anchor.EffectiveFreezingLevelMslM;
            bool wetAnchor = anchor.PrecipitationIntensity >= 0.25 || anchor.ThunderstormActivity >= 0.20;
            bool makeClearing = wetAnchor && draw[key + ".kind"] > 0.65;

            if (makeClearing)
            {
                // Localized post-frontal bright break / clearing pocket.
                CloudLayerSpec[] layers =
                [
                    new(1_250.0 + draw[key + ".cb"] * 450.0, 2_200.0 + draw[key + ".ct"] * 500.0,
                        0.18 + draw[key + ".cc"] * 0.16, false, new CloudLayerDetail(CloudType.CumulusHumilis)),
                ];
                cells.Add(new WeatherRegion(
                    cellName, lat, lon, innerKm, outerKm,
                    DeterministicMath.Clamp(anchor.SurfaceWindSpeedMs * 0.72, 1.2, 16.0),
                    WeatherRegion.NormalizeDirection(anchor.SurfaceWindDirectionDeg + 14.0),
                    anchor.ShearExponent, anchor.GradientHeightM,
                    DeterministicMath.Clamp(anchor.SurfaceTurbulence * 0.55, 0.05, 0.35),
                    anchor.TurbulenceScaleHeightM, 0.02,
                    visibilityKm: 42.0 + draw[key + ".vis"] * 28.0,
                    fogTopMslM: 2_300.0,
                    surfaceTemperatureOffsetC: DeterministicMath.Clamp(anchor.SurfaceTemperatureOffsetC + 0.8, -60.0, 50.0),
                    freezingLevelMslM: DeterministicMath.Max(0.0, effFreeze + 120.0),
                    cloudLayers: layers,
                    precipitationKind: null,
                    precipitationIntensity: 0.0,
                    thunderstormActivity: 0.0,
                    weight: 1.55));
            }
            else if (wetAnchor)
            {
                // Localized embedded convective shower / squall core.
                bool coldSnow = effFreeze <= 700.0;
                bool warmStorm = effFreeze >= 1_800.0 && draw[key + ".st"] > 0.40;
                CloudType cType = coldSnow ? CloudType.CumulusCongestus
                    : warmStorm ? CloudType.Cumulonimbus : CloudType.CumulusCongestus;
                double baseM = 580.0 + draw[key + ".cb"] * 420.0;
                double topM = warmStorm ? 8_200.0 + draw[key + ".ct"] * 2_600.0 : 4_200.0 + draw[key + ".ct"] * 1_600.0;
                double thunder = warmStorm ? DeterministicMath.Clamp(0.42 + draw[key + ".th"] * 0.42, 0.0, 0.92) : 0.08;
                double precip = DeterministicMath.Clamp(anchor.PrecipitationIntensity + 0.14 + draw[key + ".pr"] * 0.14, 0.40, 0.96);
                CloudLayerSpec[] layers =
                [
                    new(baseM, topM, DeterministicMath.Clamp(0.76 + draw[key + ".cc"] * 0.20, 0.6, 0.96),
                        CloudTypes.IsStorm(cType), new CloudLayerDetail(cType)),
                ];
                cells.Add(new WeatherRegion(
                    cellName, lat, lon, innerKm, outerKm,
                    DeterministicMath.Clamp(anchor.SurfaceWindSpeedMs * 1.18 + 2.2, 3.0, 32.0),
                    WeatherRegion.NormalizeDirection(anchor.SurfaceWindDirectionDeg + (draw[key + ".wd"] * 2.0 - 1.0) * 14.0),
                    anchor.ShearExponent, anchor.GradientHeightM,
                    DeterministicMath.Clamp(anchor.SurfaceTurbulence + 0.16, 0.25, 0.92),
                    anchor.TurbulenceScaleHeightM, DeterministicMath.Min(0.10, anchor.SurfaceTurbulence + 0.16),
                    visibilityKm: DeterministicMath.Clamp((anchor.VisibilityKm ?? 12.0) * 0.58, 1.8, 7.5),
                    fogTopMslM: 1_900.0,
                    surfaceTemperatureOffsetC: DeterministicMath.Clamp(anchor.SurfaceTemperatureOffsetC - 1.2, -60.0, 50.0),
                    freezingLevelMslM: DeterministicMath.Max(0.0, effFreeze - 180.0),
                    cloudLayers: layers,
                    precipitationKind: coldSnow ? PrecipitationKind.Snow : null,
                    precipitationIntensity: precip,
                    thunderstormActivity: thunder,
                    weight: 1.75));
            }
            else if (anchor.SurfaceWindSpeedMs <= 5.5 && draw[key + ".calm"] < 0.45)
            {
                // Localized valley mist / shallow radiation fog pocket in calm air.
                double topM = 280.0 + draw[key + ".ft"] * 180.0;
                CloudLayerSpec[] layers =
                [
                    new(0.0, topM, 0.68 + draw[key + ".cc"] * 0.24, false, new CloudLayerDetail(CloudType.Fog)),
                ];
                cells.Add(new WeatherRegion(
                    cellName, lat, lon, innerKm, outerKm,
                    DeterministicMath.Clamp(anchor.SurfaceWindSpeedMs * 0.55, 0.5, 3.2),
                    anchor.SurfaceWindDirectionDeg,
                    anchor.ShearExponent, anchor.GradientHeightM,
                    0.04, anchor.TurbulenceScaleHeightM, 0.0,
                    visibilityKm: 1.4 + draw[key + ".vis"] * 1.6,
                    fogTopMslM: topM,
                    surfaceTemperatureOffsetC: DeterministicMath.Clamp(anchor.SurfaceTemperatureOffsetC - 1.0, -60.0, 50.0),
                    freezingLevelMslM: DeterministicMath.Max(0.0, effFreeze - 150.0),
                    cloudLayers: layers,
                    precipitationKind: null,
                    precipitationIntensity: 0.0,
                    thunderstormActivity: 0.0,
                    weight: 1.55));
            }
            else
            {
                // Localized fair-weather cumulus street patch.
                double baseM = 1_300.0 + draw[key + ".cb"] * 650.0;
                double topM = baseM + 950.0 + draw[key + ".ct"] * 900.0;
                CloudLayerSpec[] layers =
                [
                    new(baseM, topM, 0.34 + draw[key + ".cc"] * 0.22, false,
                        new CloudLayerDetail(CloudType.CumulusStreets, cellSizeKm: 5.0 + draw[key + ".cs"] * 2.5,
                            alignmentDeg: anchor.SurfaceWindDirectionDeg)),
                ];
                cells.Add(new WeatherRegion(
                    cellName, lat, lon, innerKm, outerKm,
                    DeterministicMath.Clamp(anchor.SurfaceWindSpeedMs * 1.05, 1.5, 18.0),
                    anchor.SurfaceWindDirectionDeg,
                    anchor.ShearExponent, anchor.GradientHeightM,
                    DeterministicMath.Clamp(anchor.SurfaceTurbulence + 0.08, 0.08, 0.45),
                    anchor.TurbulenceScaleHeightM, 0.02,
                    visibilityKm: DeterministicMath.Clamp((anchor.VisibilityKm ?? 60.0) * 0.90, 24.0, 85.0),
                    fogTopMslM: 2_400.0,
                    surfaceTemperatureOffsetC: anchor.SurfaceTemperatureOffsetC,
                    freezingLevelMslM: effFreeze,
                    cloudLayers: layers,
                    precipitationKind: null,
                    precipitationIntensity: 0.0,
                    thunderstormActivity: 0.0,
                    weight: 1.40));
            }
        }

        return cells;
    }

    private static RegionalWeatherDynamics BuildRegionalDynamics(
        WeatherPreset basePreset,
        double windESum,
        double windNSum,
        int regCount,
        bool isCalmOrFog,
        double maxPrecip,
        double maxStorm,
        double startUtcHours,
        double anchorLatDeg,
        in Draw draw)
    {
        // Derive continental synoptic steering velocity from the preset's mean flow,
        // biased gently eastward like real European mid-latitude Rossby steering.
        double meanE = regCount > 0 ? windESum / regCount : 4.0;
        double meanN = regCount > 0 ? windNSum / regCount : 0.0;
        double flowSpeed = DeterministicMath.Sqrt(meanE * meanE + meanN * meanN);
        double steeringDirRad = flowSpeed > 0.5
            ? DeterministicMath.Atan2(meanE, meanN)
            : DeterministicMath.HalfPi; // due east
        // Blend 65% toward prevailing eastward storm track + seeded deviation.
        double trackRad = steeringDirRad * 0.55 + DeterministicMath.HalfPi * 0.45
            + (draw["dyn.dir"] * 2.0 - 1.0) * 0.42;

        double targetSpeedKmh = isCalmOrFog
            ? 8.0 + draw["dyn.spd"] * 12.0       // 8..20 km/h slow ridge/fog drift
            : 24.0 + draw["dyn.spd"] * 24.0;     // 24..48 km/h realistic frontal progression
        double driftEastKmh = DeterministicMath.Clamp(
            targetSpeedKmh * DeterministicMath.Sin(trackRad), -RegionalWeatherDynamics.MaxDriftSpeedKmh, RegionalWeatherDynamics.MaxDriftSpeedKmh);
        double driftNorthKmh = DeterministicMath.Clamp(
            targetSpeedKmh * DeterministicMath.Cos(trackRad) * 0.55, -24.0, 24.0);

        double cyclePeriodH = 7.0 + draw["dyn.period"] * 6.0; // 7..13 h
        double cyclePhaseRad = draw["dyn.phase"] * DeterministicMath.TwoPi;
        double intensityAmp = (maxPrecip > 0.35 || maxStorm > 0.30)
            ? 0.24 + draw["dyn.amp"] * 0.16   // 0.24..0.40 active system breathing
            : 0.16 + draw["dyn.amp"] * 0.12;  // 0.16..0.28 gentle ridge breathing

        bool winter = string.Equals(basePreset.Season, "winter", StringComparison.OrdinalIgnoreCase);
        double diurnalStrength = isCalmOrFog
            ? 0.72 + draw["dyn.diurnal"] * 0.24
            : winter
                ? 0.35 + draw["dyn.diurnal"] * 0.25
                : 0.55 + draw["dyn.diurnal"] * 0.35;
        double windVeerDeg = 8.0 + draw["dyn.veer"] * 10.0; // 8..18 deg

        return new RegionalWeatherDynamics(
            DriftEastKmh: driftEastKmh,
            DriftNorthKmh: driftNorthKmh,
            RefLatDeg: anchorLatDeg,
            StartUtcHours: startUtcHours,
            CyclePeriodHours: cyclePeriodH,
            CyclePhaseRad: cyclePhaseRad,
            IntensityAmplitude: intensityAmp,
            DiurnalStrength: diurnalStrength,
            WindVeerAmplitudeDeg: windVeerDeg);
    }

    private static WeatherPreset GenerateUniform(
        WeatherPreset basePreset,
        string generatedName,
        bool constant,
        double startUtcHours,
        double refLatDeg,
        double refLonDeg,
        in Draw draw)
    {
        bool isCalm = string.Equals(basePreset.Name, "calm", StringComparison.OrdinalIgnoreCase)
            && basePreset.SurfaceWindSpeedMs <= 0.05
            && basePreset.CloudLayers.Count == 0
            && basePreset.PrecipitationIntensity <= 0.0;

        CloudLayerSpec[] seedLayers = MaterializeUniformBaseLayers(basePreset, isCalm, in draw);

        double baseWind = isCalm
            ? 0.6 + draw["u.wind"] * 2.4
            : DeterministicMath.Clamp(basePreset.SurfaceWindSpeedMs * (0.76 + draw["u.wind"] * 0.48), 0.2, 32.0);
        double baseDir = isCalm
            ? draw["u.dir"] * 360.0
            : WeatherRegion.NormalizeDirection(basePreset.SurfaceWindDirectionDeg + (draw["u.dir"] * 2.0 - 1.0) * 32.0);
        double baseTurb = isCalm
            ? 0.02 + draw["u.turb"] * 0.05
            : DeterministicMath.Clamp(basePreset.SurfaceTurbulence * (0.78 + draw["u.turb"] * 0.44), 0.02, 0.95);
        double baseTurbFloor = DeterministicMath.Min(baseTurb, isCalm ? 0.01 : basePreset.TurbulenceFloor * (0.78 + draw["u.turb"] * 0.44));
        double tempDelta = (draw["u.temp"] * 2.0 - 1.0) * 3.0;
        double baseTemp = DeterministicMath.Clamp(
            basePreset.SurfaceTemperatureOffsetC + tempDelta,
            WeatherRegion.MinTemperatureOffsetC,
            WeatherRegion.MaxTemperatureOffsetC);
        double? baseFreeze = PerturbFreezing(basePreset.FreezingLevelMslM, tempDelta);
        double baseVis = DeterministicMath.Clamp(
            (basePreset.VisibilityKm ?? 55.0) * (0.78 + draw["u.vis"] * 0.44), 1.2, 120.0);
        double? baseHaze = basePreset.HazeTopM is { } bh
            ? DeterministicMath.Clamp(bh * (0.85 + draw["u.haze"] * 0.30), 250.0, 5_000.0)
            : 2_000.0;
        double basePrecip = basePreset.PrecipitationIntensity > 0.0
            ? DeterministicMath.Clamp(basePreset.PrecipitationIntensity * (0.76 + draw["u.prec"] * 0.48), 0.05, 1.0)
            : 0.0;
        double baseStorm = basePreset.ThunderstormActivity > 0.0
            ? DeterministicMath.Clamp(basePreset.ThunderstormActivity * (0.75 + draw["u.storm"] * 0.50), 0.05, 1.0)
            : 0.0;

        CloudLayerSpec[] perturbedStart = PerturbLayers(seedLayers, (draw["u.cloud"] * 2.0 - 1.0) * 0.12, "u", in draw);
        WeatherPreset startState = BuildUniformKeyState(
            basePreset, generatedName, baseWind, baseDir, baseTurb, baseTurbFloor,
            baseVis, baseHaze, baseTemp, baseFreeze, perturbedStart, basePrecip, baseStorm);

        if (constant)
        {
            return startState;
        }

        // Build a smooth 5-key 12-hour timeline with diurnal solar response and synoptic trend.
        const int keyCount = 5;
        double[] hours = [0.0, 2.0, 5.0, 8.5, 12.0];
        double trendSign = draw["u.trend"] > 0.5 ? 1.0 : -1.0;
        double trendStrength = 0.12 + draw["u.trendMag"] * 0.22;
        double totalVeer = (draw["u.veer"] * 2.0 - 1.0) * 28.0;
        double sun0 = DeterministicMath.Sin((startUtcHours + refLonDeg / 15.0 - 9.0) * DeterministicMath.Pi / 12.0);

        var keys = new WeatherKey[keyCount];
        keys[0] = new WeatherKey(0.0, startState);
        for (int k = 1; k < keyCount; k++)
        {
            double h = hours[k];
            double frac = h / 12.0;
            double sunK = DeterministicMath.Sin((startUtcHours + h + refLonDeg / 15.0 - 9.0) * DeterministicMath.Pi / 12.0);
            double diurnal = (sunK - sun0) * 0.70;
            double wave = DeterministicMath.Sin(frac * DeterministicMath.Pi) * trendSign * trendStrength;

            double wSpeed = DeterministicMath.Clamp(baseWind * (1.0 + wave * 0.65), 0.2, 32.0);
            double wDir = WeatherRegion.NormalizeDirection(baseDir + totalVeer * frac);
            double turb = DeterministicMath.Clamp(baseTurb * (1.0 + wave * 0.50 + DeterministicMath.Max(0.0, diurnal) * 0.15), 0.02, 0.95);
            double tFloor = DeterministicMath.Min(turb, baseTurbFloor);
            double temp = DeterministicMath.Clamp(baseTemp + diurnal * 2.4 - wave * 1.5, -60.0, 50.0);
            double? freeze = PerturbFreezing(baseFreeze, diurnal * 2.4 - wave * 1.5);
            double vis = DeterministicMath.Clamp(baseVis * (1.0 - wave * 0.55), 1.0, 120.0);

            var mod = new DynamicsModulation(
                CloudCoverDelta: DeterministicMath.Clamp(wave * 0.55 + DeterministicMath.Max(0.0, diurnal) * 0.10, -0.32, 0.32),
                PrecipScale: DeterministicMath.Clamp(1.0 + wave * 1.25, 0.45, 1.55),
                StormScale: DeterministicMath.Clamp(1.0 + wave * 1.35 + DeterministicMath.Max(0.0, diurnal) * 0.25, 0.40, 1.65),
                WindSpeedScale: 1.0, WindVeerDeg: 0.0, TempDeltaC: 0.0,
                FogBurnoffFactor: DeterministicMath.Clamp(DeterministicMath.Max(0.0, diurnal) * 0.55, 0.0, 0.72),
                VisibilityScale: 1.0, PressureDeltaHpa: 0.0);

            CloudLayerSpec[] kClouds = FreezeLayers(perturbedStart, in mod);
            double kPrecip = basePrecip > 0.0
                ? DeterministicMath.Clamp(basePrecip * mod.PrecipScale, 0.0, 1.0)
                : 0.0;
            double kStorm = baseStorm > 0.0
                ? DeterministicMath.Clamp(baseStorm * mod.StormScale, 0.0, 1.0)
                : 0.0;

            keys[k] = new WeatherKey(
                h * 3_600.0,
                BuildUniformKeyState(basePreset, generatedName, wSpeed, wDir, turb, tFloor, vis, baseHaze, temp, freeze, kClouds, kPrecip, kStorm));
        }

        double frontSpeedMs = isCalm ? 0.0 : DeterministicMath.Clamp(baseWind * 0.65, 2.0, 16.0);
        var timeline = new WeatherTimeline(keys, frontSpeedMs, WeatherRegion.NormalizeDirection(baseDir + 180.0), refLatDeg, refLonDeg);
        return new WeatherPreset(
            generatedName, startState.SurfaceWindSpeedMs, startState.SurfaceWindDirectionDeg,
            startState.ShearExponent, startState.GradientHeightM,
            startState.SurfaceTurbulence, startState.TurbulenceScaleHeightM, startState.TurbulenceFloor,
            startState.VisibilityKm, startState.HazeTopM, startState.Season,
            basePreset.DisplayName, basePreset.Summary,
            startState.SurfaceTemperatureOffsetC, startState.FreezingLevelMslM,
            [.. startState.CloudLayers], startState.ExplicitPrecipitationKind,
            startState.PrecipitationIntensity, startState.ThunderstormActivity,
            regions: null, basePreset.Month, basePreset.Scope, startState.Profile, timeline: timeline);
    }

    private static WeatherPreset BuildUniformKeyState(
        WeatherPreset basePreset,
        string name,
        double windSpeed,
        double windDir,
        double turb,
        double turbFloor,
        double visKm,
        double? hazeTop,
        double tempOffset,
        double? freeze,
        CloudLayerSpec[] layers,
        double precip,
        double storm)
    {
        PrecipitationKind? kind = ResolvePrecipKind(basePreset.ExplicitPrecipitationKind, precip, freeze, tempOffset);
        return new WeatherPreset(
            name, windSpeed, windDir, basePreset.ShearExponent, basePreset.GradientHeightM,
            turb, basePreset.TurbulenceScaleHeightM, turbFloor, visKm, hazeTop,
            basePreset.Season, basePreset.DisplayName, basePreset.Summary,
            tempOffset, freeze, layers, kind, precip, storm,
            regions: null, basePreset.Month, basePreset.Scope, basePreset.Profile);
    }

    private static CloudLayerSpec[] MaterializeUniformBaseLayers(WeatherPreset preset, bool isCalm, in Draw draw)
    {
        if (preset.CloudLayers.Count > 0)
        {
            return [.. preset.CloudLayers];
        }

        if (isCalm)
        {
            return
            [
                new(1_600.0 + draw["calm.cb"] * 500.0, 2_300.0 + draw["calm.ct"] * 450.0,
                    0.08 + draw["calm.cc"] * 0.14, false, new CloudLayerDetail(CloudType.CumulusHumilis)),
                new(8_400.0, 9_800.0, 0.10 + draw["calm.ci"] * 0.14, false, new CloudLayerDetail(CloudType.Cirrus)),
            ];
        }

        if (VolumetricCloudModel.TryGetFallbackUniformClouds(
                preset.Name, out CloudLayerSpec low, out CloudLayerSpec mid, out CloudLayerSpec high))
        {
            var list = new List<CloudLayerSpec>(3);
            if (low.Coverage > 0.005) list.Add(low);
            if (mid.Coverage > 0.005) list.Add(mid);
            if (high.Coverage > 0.005) list.Add(high);
            return list.ToArray();
        }

        return Array.Empty<CloudLayerSpec>();
    }

    private static CloudLayerSpec[] PerturbLayers(
        IReadOnlyList<CloudLayerSpec> source,
        double macroCloudShift,
        string prefix,
        in Draw draw)
    {
        if (source.Count == 0)
        {
            return Array.Empty<CloudLayerSpec>();
        }

        var list = new List<CloudLayerSpec>(source.Count);
        for (int i = 0; i < source.Count; i++)
        {
            CloudLayerSpec c = source[i];
            if (c.Coverage <= 0.0)
            {
                continue;
            }

            string k = $"{prefix}.cl{i}";
            bool isFog = c.Detail?.Type == CloudType.Fog || c.BaseMslM <= 20.0;
            double baseScale = 0.85 + draw[k + ".b"] * 0.30;
            double depthScale = 0.84 + draw[k + ".d"] * 0.34;
            double depth = DeterministicMath.Max(60.0, (c.TopMslM - c.BaseMslM) * depthScale);
            double newBase = isFog ? c.BaseMslM : DeterministicMath.Clamp(c.BaseMslM * baseScale, 80.0, 12_500.0);
            double newTop = DeterministicMath.Clamp(newBase + depth, newBase + 40.0, 14_000.0);
            double coverJitter = (draw[k + ".c"] * 2.0 - 1.0) * 0.12;
            double newCover = DeterministicMath.Clamp(c.Coverage + macroCloudShift + coverJitter, 0.02, 1.0);

            CloudLayerDetail? detail = c.Detail;
            if (detail is not null)
            {
                double? density = detail.Density is { } den
                    ? DeterministicMath.Clamp(den * (0.86 + draw[k + ".den"] * 0.28), 0.1, CloudLayerDetail.MaxDensity)
                    : null;
                double? cellKm = detail.CellSizeKm is { } cs
                    ? DeterministicMath.Clamp(cs * (0.84 + draw[k + ".cs"] * 0.32), 0.05, 95.0)
                    : null;
                double? alignDeg = detail.AlignmentDeg is { } al
                    ? WeatherRegion.NormalizeDirection(al + (draw[k + ".al"] * 2.0 - 1.0) * 14.0)
                    : null;
                detail = new CloudLayerDetail(detail.Type, density, detail.BaseVariationM, detail.TopVariationM, cellKm, alignDeg);
            }

            list.Add(new CloudLayerSpec(newBase, newTop, newCover, c.IsStormCell, detail));
        }

        return list.ToArray();
    }

    private static WeatherRegion FreezeRegion(
        WeatherRegion r, double movedLat, double movedLon, in DynamicsModulation mod)
    {
        Vec3 w = r.WindAt(WeatherPreset.ReferenceHeightM);
        RegionalWeatherDynamics.ApplyWind(w.X, w.Y, in mod, 35.0, out double e, out double n);
        double speed = DeterministicMath.Sqrt(e * e + n * n);
        double dir = speed > 1e-6
            ? WeatherRegion.NormalizeDirection(DeterministicMath.Atan2(-e, -n) / DeterministicMath.DegToRad)
            : r.SurfaceWindDirectionDeg;
        double temp = DeterministicMath.Clamp(
            r.SurfaceTemperatureOffsetC + mod.TempDeltaC,
            WeatherRegion.MinTemperatureOffsetC,
            WeatherRegion.MaxTemperatureOffsetC);
        double? freeze = PerturbFreezing(r.FreezingLevelMslM, mod.TempDeltaC);
        double? vis = r.VisibilityKm is { } rv
            ? DeterministicMath.Clamp(
                rv * mod.VisibilityScale * (HasFogLayer(r.CloudLayers) ? 1.0 + mod.FogBurnoffFactor * 3.5 : 1.0),
                0.5, 150.0)
            : null;
        double precip = DeterministicMath.Clamp(r.PrecipitationIntensity * mod.PrecipScale, 0.0, 1.0);
        double storm = DeterministicMath.Clamp(r.ThunderstormActivity * mod.StormScale, 0.0, 1.0);
        CloudLayerSpec[] clouds = FreezeLayers(r.CloudLayers, in mod);
        PrecipitationKind? kind = ResolvePrecipKind(r.ExplicitPrecipitationKind, precip, freeze, temp);
        return new WeatherRegion(
            r.Name, movedLat, movedLon, r.InnerRadiusKm, r.OuterRadiusKm,
            speed, dir, r.ShearExponent, r.GradientHeightM,
            r.SurfaceTurbulence, r.TurbulenceScaleHeightM, r.TurbulenceFloor,
            vis, r.FogTopMslM, temp, freeze, clouds, kind, precip, storm, r.Weight, r.Profile);
    }

    private static CloudLayerSpec[] FreezeLayers(IReadOnlyList<CloudLayerSpec> layers, in DynamicsModulation mod)
    {
        if (layers.Count == 0)
        {
            return Array.Empty<CloudLayerSpec>();
        }

        var result = new List<CloudLayerSpec>(layers.Count);
        for (int i = 0; i < layers.Count; i++)
        {
            CloudLayerSpec c = layers[i];
            double cov = RegionalWeatherDynamics.ApplyCloudCoverage(c.Coverage, c.BaseMslM, in mod);
            if (cov > 0.005)
            {
                result.Add(new CloudLayerSpec(c.BaseMslM, c.TopMslM, cov, c.IsStormCell, c.Detail));
            }
        }

        return result.ToArray();
    }

    private static WeatherProfile? PerturbProfile(
        WeatherProfile? profile, double tempDeltaC, double windScale, double windVeerDeg)
    {
        if (profile is null)
        {
            return null;
        }

        var levels = new WeatherProfileLevel[profile.Levels.Count];
        for (int i = 0; i < levels.Length; i++)
        {
            WeatherProfileLevel l = profile.Levels[i];
            levels[i] = new WeatherProfileLevel(
                l.HeightMslM,
                DeterministicMath.Clamp(l.TemperatureC + tempDeltaC, -95.0, 58.0),
                l.HumidityPercent,
                DeterministicMath.Clamp(l.WindSpeedMs * windScale, 0.0, 145.0),
                WeatherRegion.NormalizeDirection(l.WindDirectionDeg + windVeerDeg));
        }

        return new WeatherProfile(levels);
    }

    private static double? PerturbFreezing(double? baseFreeze, double tempDeltaC) =>
        baseFreeze is { } fz
            ? DeterministicMath.Max(0.0, fz + tempDeltaC / WeatherRegion.StandardLapseRateCPerM)
            : null;

    private static PrecipitationKind? ResolvePrecipKind(
        PrecipitationKind? explicitKind, double precip, double? freezeM, double tempOffsetC)
    {
        if (precip <= 0.0)
        {
            return null;
        }

        if (explicitKind == PrecipitationKind.None)
        {
            return null;
        }

        // Prevent snow in warm air if a positive temperature perturbation lifted the freezing level high.
        double effFreeze = freezeM ?? WeatherRegion.DeriveFreezingLevelMslM(tempOffsetC);
        if (explicitKind == PrecipitationKind.Snow && effFreeze > 1_800.0)
        {
            return null; // fall back to altitude-based Auto
        }

        return explicitKind;
    }

    private static bool HasFogLayer(IReadOnlyList<CloudLayerSpec> layers)
    {
        for (int i = 0; i < layers.Count; i++)
        {
            if (layers[i].Detail?.Type == CloudType.Fog || layers[i].BaseMslM < CloudTypeClassifier.FogBaseMaxM)
            {
                return true;
            }
        }

        return false;
    }

    private static bool ExceedsWireBudget(WeatherPreset preset)
    {
        try
        {
            byte[] encoded = WeatherNetProtocol.Encode(preset, 0UL);
            return encoded.Length > MaxWireBudgetBytes;
        }
        catch (ArgumentException)
        {
            return true;
        }
    }

    private readonly struct Draw(ulong seed, string scope)
    {
        private readonly ulong _seed = Mix(seed ^ Text(scope));

        public double this[string name] => (Hash(name) >> 11) * (1.0 / 9_007_199_254_740_992.0);

        public ulong Hash(string name) => Mix(_seed + Text(name));

        private static ulong Text(string text)
        {
            ulong hash = 14695981039346656037UL;
            foreach (char c in text)
            {
                hash = unchecked((hash ^ c) * 1099511628211UL);
            }

            return hash;
        }

        private static ulong Mix(ulong z)
        {
            z = unchecked(z + 0x9E3779B97F4A7C15UL);
            z = unchecked((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9UL);
            z = unchecked((z ^ (z >> 27)) * 0x94D049BB133111EBUL);
            return z ^ (z >> 31);
        }
    }
}
