using System;
using System.Globalization;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;
using IronSkies.Game.World;

namespace IronSkies.Game;

/// <summary>One selectable Starting Altitude preset in the Single Player setup screen.</summary>
public readonly record struct StartAltitudePreset(string Id, double AltitudeMeters);

/// <summary>Resolved effective spawn airborne state and AGL altitude for a single-player sortie.</summary>
public readonly record struct ResolvedStartAltitude(
    bool Airborne,
    bool UseApproachGeometry,
    double AltitudeAglMeters);

/// <summary>
/// Pure (engine-free) rules, bounds, presets, normalization, and runtime spawn resolution
/// for Single Player mission settings (spec 0116). Linked into <c>IronSkies.FlightModel.Tests</c>.
/// </summary>
public static class SinglePlayerMissionSettingsModel
{
    public const int MinBandits = 0;
    public const int MaxBandits = 12;
    public const int MinAllies = 0;
    public const int MaxAllies = 12;

    public const double MinStartAltitudeMeters = 0.0;
    public const double MaxStartAltitudeMeters = 12_000.0;
    public const double DefaultStartAltitudeMeters = 0.0;
    public const double MinAirborneOverrideMeters = 20.0;

    public static readonly StartAltitudePreset[] AltitudePresets =
    {
        new("runway", 0.0),
        new("300m", 300.0),
        new("600m", 600.0),
        new("1000m", 1000.0),
        new("1500m", 1500.0),
        new("2000m", 2000.0),
        new("3000m", 3000.0),
        new("5000m", 5000.0),
        new("8000m", 8000.0),
    };

    public static int ClampBandits(int value) =>
        Math.Clamp(value, MinBandits, MaxBandits);

    public static int ClampAllies(int value) =>
        Math.Clamp(value, MinAllies, MaxAllies);

    public static double ClampStartAltitudeMeters(double meters) =>
        double.IsFinite(meters)
            ? DeterministicMath.Clamp(Math.Round(meters), MinStartAltitudeMeters, MaxStartAltitudeMeters)
            : DefaultStartAltitudeMeters;

    public static string NormalizeWeatherSetting(string? raw) =>
        string.IsNullOrWhiteSpace(raw) ? "" : raw.Trim();

    public static AircraftEra ParseEraSetting(string? raw, AircraftEra fallback = AircraftEra.Ww2)
    {
        if (string.IsNullOrWhiteSpace(raw))
        {
            return fallback;
        }

        return raw.Trim().ToLowerInvariant() switch
        {
            "ww1" or "wwi" or "1" or "great-war" => AircraftEra.Ww1,
            "ww2" or "wwii" or "2" => AircraftEra.Ww2,
            _ => fallback,
        };
    }

    public static string ToConfigString(AircraftEra era) => era switch
    {
        AircraftEra.Ww1 => "ww1",
        _ => "ww2",
    };

    public static string NormalizeMissionDateSetting(string? raw) =>
        !string.IsNullOrWhiteSpace(raw) && MissionDate.TryParse(raw.Trim(), out MissionDate parsed)
            ? parsed.ToIsoString()
            : "";

    public static ulong ParseWeatherSeedSetting(string? raw) =>
        !string.IsNullOrWhiteSpace(raw)
        && ulong.TryParse(raw.Trim(), NumberStyles.None, CultureInfo.InvariantCulture, out ulong seed)
            ? seed
            : 0UL;

    public static string FormatWeatherSeedSetting(ulong seed) =>
        seed == 0UL ? "" : seed.ToString(CultureInfo.InvariantCulture);

    public static WeatherMapLayer ParseWeatherMapLayer(string? raw) =>
        (raw ?? "").Trim().ToLowerInvariant() switch
        {
            "clouds" or "cloud" or "1" => WeatherMapLayer.Clouds,
            "wind" or "2" => WeatherMapLayer.Wind,
            "temp" or "temperature" or "3" => WeatherMapLayer.Temperature,
            _ => WeatherMapLayer.Radar,
        };

    public static string ToConfigString(WeatherMapLayer layer) => layer switch
    {
        WeatherMapLayer.Clouds => "clouds",
        WeatherMapLayer.Wind => "wind",
        WeatherMapLayer.Temperature => "temperature",
        _ => "radar",
    };

    public static (int Bandits, int Allies, double StartAltitudeMeters) DefaultForcesAndAltitude(
        SingleMissionScenarioSpec scenario)
    {
        ArgumentNullException.ThrowIfNull(scenario);
        double alt = scenario.AirborneOverride
            ? ClampStartAltitudeMeters(scenario.AltitudeAglMeters)
            : 0.0;
        return (
            ClampBandits(scenario.DefaultBandits),
            ClampAllies(scenario.DefaultWingmen),
            alt);
    }

    public static int FindAltitudePresetIndex(double altitudeMeters, double toleranceMeters = 1.0)
    {
        if (!double.IsFinite(altitudeMeters))
        {
            return -1;
        }

        for (int i = 0; i < AltitudePresets.Length; i++)
        {
            if (DeterministicMath.Abs(AltitudePresets[i].AltitudeMeters - altitudeMeters) <= toleranceMeters)
            {
                return i;
            }
        }

        return -1;
    }

    /// <summary>
    /// True when the sortie will start airborne for the chosen <paramref name="entry"/> and
    /// <paramref name="configuredAltitudeMeters"/>. Non-airfield starts (cities, landmarks,
    /// mountains) are always airborne because they have no runway.
    /// </summary>
    public static bool IsEffectivelyAirborne(
        StartLocationEntry? entry, double configuredAltitudeMeters)
    {
        double clamped = ClampStartAltitudeMeters(configuredAltitudeMeters);
        if (clamped > 0.5)
        {
            return true;
        }

        return entry is { Airborne: true };
    }

    /// <summary>
    /// Effective AGL starting altitude shown in the launcher detail line: the player's
    /// configured airborne altitude when &gt; 0, the location's airborne altitude for
    /// non-airfield starts when configured altitude is 0, or 0 for runway starts.
    /// </summary>
    public static double ResolveDisplayAltitudeAglMeters(
        StartLocationEntry? entry, double configuredAltitudeMeters)
    {
        double clamped = ClampStartAltitudeMeters(configuredAltitudeMeters);
        if (clamped > 0.5)
        {
            return clamped;
        }

        return entry is { Airborne: true }
            ? DeterministicMath.Max(MinAirborneOverrideMeters, entry.AltitudeMeters)
            : 0.0;
    }

    /// <summary>
    /// Resolves the active bandit count from CLI, scripted mission, Single Player launcher,
    /// scenario default, and mission fallback. Automated clean tests always receive 0.
    /// </summary>
    public static int ResolveBanditCount(
        bool forceZeroForCleanTest,
        int? cliBandits,
        int? scriptedMissionBandits,
        int scriptedMaxBandits,
        int? launchBandits,
        bool hasScenarioOverride,
        SingleMissionScenarioSpec scenario,
        bool strikeOrHuntStart,
        bool huntRequiresAtLeastOne)
    {
        if (forceZeroForCleanTest)
        {
            return 0;
        }

        int count;
        if (cliBandits.HasValue)
        {
            count = ClampBandits(cliBandits.Value);
        }
        else if (scriptedMissionBandits.HasValue)
        {
            count = Math.Clamp(scriptedMissionBandits.Value, 0, scriptedMaxBandits);
        }
        else if (launchBandits.HasValue)
        {
            count = ClampBandits(launchBandits.Value);
        }
        else if (hasScenarioOverride)
        {
            count = ClampBandits(scenario.DefaultBandits);
        }
        else
        {
            count = strikeOrHuntStart ? 2 : 1;
        }

        if (huntRequiresAtLeastOne && !launchBandits.HasValue && count < 1)
        {
            count = 1;
        }

        return count;
    }

    /// <summary>
    /// Resolves the active ally/wingman count from CLI, scripted mission, Single Player launcher,
    /// duel mode, scenario default, and fallback. Automated clean tests always receive 0.
    /// </summary>
    public static int ResolveAllyCount(
        bool forceZeroForCleanTest,
        int? cliAllies,
        int? scriptedMissionEscorts,
        int scriptedMaxEscorts,
        int? launchAllies,
        bool isDuel,
        bool hasScenarioOverride,
        SingleMissionScenarioSpec scenario)
    {
        if (forceZeroForCleanTest)
        {
            return 0;
        }

        if (cliAllies.HasValue)
        {
            return ClampAllies(cliAllies.Value);
        }

        if (scriptedMissionEscorts.HasValue)
        {
            return Math.Clamp(scriptedMissionEscorts.Value, 0, scriptedMaxEscorts);
        }

        if (launchAllies.HasValue)
        {
            return ClampAllies(launchAllies.Value);
        }

        if (isDuel)
        {
            return 0;
        }

        if (hasScenarioOverride)
        {
            return ClampAllies(scenario.DefaultWingmen);
        }

        return 2;
    }

    /// <summary>
    /// Determines whether wingmen/allies should spawn for the sortie. Explicit requests (Single
    /// Player launcher setting, CLI <c>--wingmen</c>/<c>--allies</c>, scripted mission escorts,
    /// trail or damage-showcase modes) spawn even when no bandits or bombers are present;
    /// implicit defaults keep the legacy suppression when <c>--bandits 0</c> is passed alone.
    /// </summary>
    public static bool ShouldSpawnWingmen(
        int wingmanCount,
        bool explicitAlliesRequested,
        bool wingmenTrail,
        bool hasDamageShowcase,
        int enemyCount,
        int bomberCount) =>
        wingmanCount > 0
        && (explicitAlliesRequested
            || wingmenTrail
            || hasDamageShowcase
            || enemyCount > 0
            || bomberCount > 0);

    /// <summary>
    /// Resolves whether a Single Player launcher altitude setting overrides airborne/ground state
    /// and approach geometry. Returns <see langword="null"/> when no Single Player override applies.
    /// </summary>
    public static ResolvedStartAltitude? ResolveLauncherStartAltitude(
        double? launchStartAltitudeAglMeters,
        bool hasCliAltitudeOrAirStart,
        bool isAutomatedOrScriptedRun,
        bool dataStartApplied,
        bool startLocationAirborne,
        double startLocationAltitudeAglMeters,
        bool hasScenarioOverride,
        SingleMissionScenarioSpec scenario)
    {
        if (!launchStartAltitudeAglMeters.HasValue
            || hasCliAltitudeOrAirStart
            || isAutomatedOrScriptedRun)
        {
            return null;
        }

        double clamped = ClampStartAltitudeMeters(launchStartAltitudeAglMeters.Value);
        if (clamped > 0.5)
        {
            bool useApproach = hasScenarioOverride && scenario.UseApproachGeometry;
            return new ResolvedStartAltitude(
                Airborne: true,
                UseApproachGeometry: useApproach,
                AltitudeAglMeters: DeterministicMath.Max(MinAirborneOverrideMeters, clamped));
        }

        // Configured altitude == 0 m: runway start at airfields (even if scenario normally starts
        // airborne or on approach); safe airborne fallback at non-airfield cities/landmarks/mountains.
        if (dataStartApplied && startLocationAirborne)
        {
            return new ResolvedStartAltitude(
                Airborne: true,
                UseApproachGeometry: false,
                AltitudeAglMeters: DeterministicMath.Max(MinAirborneOverrideMeters, startLocationAltitudeAglMeters));
        }

        return new ResolvedStartAltitude(
            Airborne: false,
            UseApproachGeometry: false,
            AltitudeAglMeters: 0.0);
    }

    /// <summary>
    /// Computes an altitude-appropriate safe airborne speed (m/s TAS) for AI escorts/bandits/bombers
    /// at high altitude, preserving <paramref name="baseSpeedMs"/> unchanged at low/medium altitudes
    /// (&lt;= 2,500 m MSL) so existing combat/mission behavior stays byte-identical.
    /// </summary>
    public static double ScaleAiSpeedForAltitude(double baseSpeedMs, double altitudeMslMeters)
    {
        if (!double.IsFinite(altitudeMslMeters) || altitudeMslMeters <= 2500.0)
        {
            return baseSpeedMs;
        }

        double rho = DeterministicMath.Max(Isa.Sample(altitudeMslMeters).DensityKgM3, 0.25);
        double tasScale = DeterministicMath.Sqrt(
            SingleMissionScenarioModel.SeaLevelAirDensityKgM3 / rho);
        return baseSpeedMs * DeterministicMath.Clamp(tasScale, 1.0, 1.55);
    }
}
