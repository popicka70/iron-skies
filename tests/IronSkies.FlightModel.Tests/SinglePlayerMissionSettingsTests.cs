using System;
using System.IO;
using System.Linq;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Math;
using IronSkies.Game;
using IronSkies.Game.World;

namespace IronSkies.FlightModel.Tests;

public sealed class SinglePlayerMissionSettingsTests
{
    private static string AircraftRootDir =>
        Path.Combine(AppContext.BaseDirectory, "aircraft");

    private static string BuiltInLocaleDir =>
        Path.Combine(AppContext.BaseDirectory, "locale");

    [Fact]
    public void ClampingAndNormalizationHandleBoundariesAndInvalidInputs()
    {
        Assert.Equal(0, SinglePlayerMissionSettingsModel.ClampBandits(-5));
        Assert.Equal(0, SinglePlayerMissionSettingsModel.ClampBandits(0));
        Assert.Equal(6, SinglePlayerMissionSettingsModel.ClampBandits(6));
        Assert.Equal(12, SinglePlayerMissionSettingsModel.ClampBandits(12));
        Assert.Equal(12, SinglePlayerMissionSettingsModel.ClampBandits(99));

        Assert.Equal(0, SinglePlayerMissionSettingsModel.ClampAllies(-3));
        Assert.Equal(0, SinglePlayerMissionSettingsModel.ClampAllies(0));
        Assert.Equal(4, SinglePlayerMissionSettingsModel.ClampAllies(4));
        Assert.Equal(12, SinglePlayerMissionSettingsModel.ClampAllies(12));
        Assert.Equal(12, SinglePlayerMissionSettingsModel.ClampAllies(50));

        Assert.Equal(0.0, SinglePlayerMissionSettingsModel.ClampStartAltitudeMeters(-200.0));
        Assert.Equal(0.0, SinglePlayerMissionSettingsModel.ClampStartAltitudeMeters(double.NaN));
        Assert.Equal(0.0, SinglePlayerMissionSettingsModel.ClampStartAltitudeMeters(double.PositiveInfinity));
        Assert.Equal(430.0, SinglePlayerMissionSettingsModel.ClampStartAltitudeMeters(430.2));
        Assert.Equal(12_000.0, SinglePlayerMissionSettingsModel.ClampStartAltitudeMeters(25_000.0));

        Assert.Equal("", SinglePlayerMissionSettingsModel.NormalizeWeatherSetting(null));
        Assert.Equal("", SinglePlayerMissionSettingsModel.NormalizeWeatherSetting("   "));
        Assert.Equal(
            "situation:squall-line:seed=42:month=6:constant",
            SinglePlayerMissionSettingsModel.NormalizeWeatherSetting("  situation:squall-line:seed=42:month=6:constant  "));

        Assert.Equal("", SinglePlayerMissionSettingsModel.NormalizeMissionDateSetting(null));
        Assert.Equal("", SinglePlayerMissionSettingsModel.NormalizeMissionDateSetting("not-a-date"));
        Assert.Equal("1944-06-20", SinglePlayerMissionSettingsModel.NormalizeMissionDateSetting("1944-06-20"));
        Assert.Equal("1940-08-01", SinglePlayerMissionSettingsModel.NormalizeMissionDateSetting("1940-08"));

        Assert.Equal(0UL, SinglePlayerMissionSettingsModel.ParseWeatherSeedSetting(null));
        Assert.Equal(0UL, SinglePlayerMissionSettingsModel.ParseWeatherSeedSetting("abc"));
        Assert.Equal(98765UL, SinglePlayerMissionSettingsModel.ParseWeatherSeedSetting("98765"));
        Assert.Equal("", SinglePlayerMissionSettingsModel.FormatWeatherSeedSetting(0UL));
        Assert.Equal("98765", SinglePlayerMissionSettingsModel.FormatWeatherSeedSetting(98765UL));

        foreach (WeatherMapLayer layer in Enum.GetValues<WeatherMapLayer>())
        {
            string raw = SinglePlayerMissionSettingsModel.ToConfigString(layer);
            Assert.Equal(layer, SinglePlayerMissionSettingsModel.ParseWeatherMapLayer(raw));
        }
        Assert.Equal(WeatherMapLayer.Radar, SinglePlayerMissionSettingsModel.ParseWeatherMapLayer("unknown"));
    }

    [Fact]
    public void AltitudePresetsAndScenarioDefaultsMatchSpecs()
    {
        Assert.Equal(0, SinglePlayerMissionSettingsModel.FindAltitudePresetIndex(0.0));
        Assert.Equal(1, SinglePlayerMissionSettingsModel.FindAltitudePresetIndex(300.0));
        Assert.Equal(4, SinglePlayerMissionSettingsModel.FindAltitudePresetIndex(1500.0));
        Assert.Equal(8, SinglePlayerMissionSettingsModel.FindAltitudePresetIndex(8000.0));
        Assert.Equal(-1, SinglePlayerMissionSettingsModel.FindAltitudePresetIndex(430.0));
        Assert.Equal(-1, SinglePlayerMissionSettingsModel.FindAltitudePresetIndex(3500.0));
        Assert.Equal(-1, SinglePlayerMissionSettingsModel.FindAltitudePresetIndex(double.NaN));

        Assert.Equal((1, 2, 0.0), SinglePlayerMissionSettingsModel.DefaultForcesAndAltitude(
            SingleMissionScenarioModel.Get(SingleMissionScenarioId.FreeFlight)));
        Assert.Equal((0, 0, 0.0), SinglePlayerMissionSettingsModel.DefaultForcesAndAltitude(
            SingleMissionScenarioModel.Get(SingleMissionScenarioId.Takeoff)));
        Assert.Equal((0, 0, 430.0), SinglePlayerMissionSettingsModel.DefaultForcesAndAltitude(
            SingleMissionScenarioModel.Get(SingleMissionScenarioId.Approach)));
        Assert.Equal((1, 2, 2200.0), SinglePlayerMissionSettingsModel.DefaultForcesAndAltitude(
            SingleMissionScenarioModel.Get(SingleMissionScenarioId.BomberIntercept)));
        Assert.Equal((2, 1, 1500.0), SinglePlayerMissionSettingsModel.DefaultForcesAndAltitude(
            SingleMissionScenarioModel.Get(SingleMissionScenarioId.FighterSweep)));
        Assert.Equal((1, 0, 1500.0), SinglePlayerMissionSettingsModel.DefaultForcesAndAltitude(
            SingleMissionScenarioModel.Get(SingleMissionScenarioId.Duel)));
        Assert.Equal((2, 2, 300.0), SinglePlayerMissionSettingsModel.DefaultForcesAndAltitude(
            SingleMissionScenarioModel.Get(SingleMissionScenarioId.Strike)));
    }

    [Fact]
    public void BanditAndAllyResolutionObeysStrictPrecedence()
    {
        SingleMissionScenarioSpec duel = SingleMissionScenarioModel.Get(SingleMissionScenarioId.Duel);
        SingleMissionScenarioSpec sweep = SingleMissionScenarioModel.Get(SingleMissionScenarioId.FighterSweep);
        SingleMissionScenarioSpec free = SingleMissionScenarioModel.Default;

        // Clean automated tests always yield 0 even when launcher or CLI values exist.
        Assert.Equal(0, SinglePlayerMissionSettingsModel.ResolveBanditCount(
            forceZeroForCleanTest: true, cliBandits: 4, scriptedMissionBandits: 3, scriptedMaxBandits: 6,
            launchBandits: 5, hasScenarioOverride: true, scenario: sweep, strikeOrHuntStart: true,
            huntRequiresAtLeastOne: true));
        Assert.Equal(0, SinglePlayerMissionSettingsModel.ResolveAllyCount(
            forceZeroForCleanTest: true, cliAllies: 4, scriptedMissionEscorts: 2, scriptedMaxEscorts: 3,
            launchAllies: 5, isDuel: false, hasScenarioOverride: true, scenario: sweep));

        // CLI wins over launcher and scenario.
        Assert.Equal(7, SinglePlayerMissionSettingsModel.ResolveBanditCount(
            forceZeroForCleanTest: false, cliBandits: 7, scriptedMissionBandits: null, scriptedMaxBandits: 6,
            launchBandits: 3, hasScenarioOverride: true, scenario: duel, strikeOrHuntStart: false,
            huntRequiresAtLeastOne: false));
        Assert.Equal(4, SinglePlayerMissionSettingsModel.ResolveAllyCount(
            forceZeroForCleanTest: false, cliAllies: 4, scriptedMissionEscorts: null, scriptedMaxEscorts: 3,
            launchAllies: 2, isDuel: true, hasScenarioOverride: true, scenario: duel));

        // Single Player launcher choice overrides duel/scenario defaults, including explicit 0 in hunt.
        Assert.Equal(0, SinglePlayerMissionSettingsModel.ResolveBanditCount(
            forceZeroForCleanTest: false, cliBandits: null, scriptedMissionBandits: null, scriptedMaxBandits: 6,
            launchBandits: 0, hasScenarioOverride: true, scenario: sweep, strikeOrHuntStart: true,
            huntRequiresAtLeastOne: true));
        Assert.Equal(3, SinglePlayerMissionSettingsModel.ResolveAllyCount(
            forceZeroForCleanTest: false, cliAllies: null, scriptedMissionEscorts: null, scriptedMaxEscorts: 3,
            launchAllies: 3, isDuel: true, hasScenarioOverride: true, scenario: duel));

        // Direct CLI without launcher preserves legacy defaults (hunt >= 1, duel allies = 0, free flight 1/2).
        Assert.Equal(1, SinglePlayerMissionSettingsModel.ResolveBanditCount(
            forceZeroForCleanTest: false, cliBandits: 0, scriptedMissionBandits: null, scriptedMaxBandits: 6,
            launchBandits: null, hasScenarioOverride: false, scenario: free, strikeOrHuntStart: true,
            huntRequiresAtLeastOne: true));
        Assert.Equal(0, SinglePlayerMissionSettingsModel.ResolveAllyCount(
            forceZeroForCleanTest: false, cliAllies: null, scriptedMissionEscorts: null, scriptedMaxEscorts: 3,
            launchAllies: null, isDuel: true, hasScenarioOverride: false, scenario: free));
        Assert.Equal(1, SinglePlayerMissionSettingsModel.ResolveBanditCount(
            forceZeroForCleanTest: false, cliBandits: null, scriptedMissionBandits: null, scriptedMaxBandits: 6,
            launchBandits: null, hasScenarioOverride: false, scenario: free, strikeOrHuntStart: false,
            huntRequiresAtLeastOne: false));
        Assert.Equal(2, SinglePlayerMissionSettingsModel.ResolveAllyCount(
            forceZeroForCleanTest: false, cliAllies: null, scriptedMissionEscorts: null, scriptedMaxEscorts: 3,
            launchAllies: null, isDuel: false, hasScenarioOverride: false, scenario: free));
    }

    [Fact]
    public void WingmenSpawnWhenExplicitlyRequestedEvenWithZeroBandits()
    {
        // Legacy CLI `--bandits 0` without `--wingmen` suppresses implicit wingmen.
        Assert.False(SinglePlayerMissionSettingsModel.ShouldSpawnWingmen(
            wingmanCount: 2, explicitAlliesRequested: false, wingmenTrail: false,
            hasDamageShowcase: false, enemyCount: 0, bomberCount: 0));

        // Explicit Single Player allies or `--wingmen`/`--allies` spawn even with 0 enemies and 0 bombers.
        Assert.True(SinglePlayerMissionSettingsModel.ShouldSpawnWingmen(
            wingmanCount: 2, explicitAlliesRequested: true, wingmenTrail: false,
            hasDamageShowcase: false, enemyCount: 0, bomberCount: 0));

        // Explicit 0 allies spawns none even when bandits exist.
        Assert.False(SinglePlayerMissionSettingsModel.ShouldSpawnWingmen(
            wingmanCount: 0, explicitAlliesRequested: true, wingmenTrail: false,
            hasDamageShowcase: false, enemyCount: 3, bomberCount: 0));
    }

    [Fact]
    public void LauncherStartAltitudeResolvesRunwayAirborneApproachAndCitySafely()
    {
        SingleMissionScenarioSpec free = SingleMissionScenarioModel.Default;
        SingleMissionScenarioSpec takeoff = SingleMissionScenarioModel.Get(SingleMissionScenarioId.Takeoff);
        SingleMissionScenarioSpec approach = SingleMissionScenarioModel.Get(SingleMissionScenarioId.Approach);
        SingleMissionScenarioSpec sweep = SingleMissionScenarioModel.Get(SingleMissionScenarioId.FighterSweep);

        // No override when LaunchConfig value is null or CLI overrides exist or automated test runs.
        Assert.Null(SinglePlayerMissionSettingsModel.ResolveLauncherStartAltitude(
            null, false, false, false, false, 0.0, false, free));
        Assert.Null(SinglePlayerMissionSettingsModel.ResolveLauncherStartAltitude(
            2000.0, hasCliAltitudeOrAirStart: true, false, false, false, 0.0, false, free));
        Assert.Null(SinglePlayerMissionSettingsModel.ResolveLauncherStartAltitude(
            2000.0, false, isAutomatedOrScriptedRun: true, false, false, 0.0, false, free));

        // Airfield + 0 m => runway start even for combat or approach scenarios.
        ResolvedStartAltitude? runwaySweep = SinglePlayerMissionSettingsModel.ResolveLauncherStartAltitude(
            0.0, false, false, dataStartApplied: true, startLocationAirborne: false, 0.0,
            hasScenarioOverride: true, sweep);
        Assert.Equal(new ResolvedStartAltitude(false, false, 0.0), runwaySweep);

        ResolvedStartAltitude? runwayApproach = SinglePlayerMissionSettingsModel.ResolveLauncherStartAltitude(
            0.0, false, false, dataStartApplied: true, startLocationAirborne: false, 0.0,
            hasScenarioOverride: true, approach);
        Assert.Equal(new ResolvedStartAltitude(false, false, 0.0), runwayApproach);

        // Airfield + > 0 m => airborne at requested altitude (even for Free Flight or Take-off).
        ResolvedStartAltitude? airFree = SinglePlayerMissionSettingsModel.ResolveLauncherStartAltitude(
            3500.0, false, false, dataStartApplied: false, startLocationAirborne: false, 0.0,
            hasScenarioOverride: false, free);
        Assert.Equal(new ResolvedStartAltitude(true, false, 3500.0), airFree);

        ResolvedStartAltitude? airTakeoff = SinglePlayerMissionSettingsModel.ResolveLauncherStartAltitude(
            1200.0, false, false, dataStartApplied: true, startLocationAirborne: false, 0.0,
            hasScenarioOverride: true, takeoff);
        Assert.Equal(new ResolvedStartAltitude(true, false, 1200.0), airTakeoff);

        // Approach + > 0 m keeps approach geometry at custom altitude.
        ResolvedStartAltitude? customApproach = SinglePlayerMissionSettingsModel.ResolveLauncherStartAltitude(
            800.0, false, false, dataStartApplied: true, startLocationAirborne: false, 0.0,
            hasScenarioOverride: true, approach);
        Assert.Equal(new ResolvedStartAltitude(true, true, 800.0), customApproach);

        // City / non-airfield + 0 m safely falls back to the city's airborne altitude (never 0 m ground).
        ResolvedStartAltitude? cityDefault = SinglePlayerMissionSettingsModel.ResolveLauncherStartAltitude(
            0.0, false, false, dataStartApplied: true, startLocationAirborne: true, 600.0,
            hasScenarioOverride: false, free);
        Assert.Equal(new ResolvedStartAltitude(true, false, 600.0), cityDefault);

        // City / non-airfield + explicit 4000 m uses 4000 m AGL.
        ResolvedStartAltitude? cityCustom = SinglePlayerMissionSettingsModel.ResolveLauncherStartAltitude(
            4000.0, false, false, dataStartApplied: true, startLocationAirborne: true, 600.0,
            hasScenarioOverride: false, free);
        Assert.Equal(new ResolvedStartAltitude(true, false, 4000.0), cityCustom);

        // Display helpers agree with runtime behavior.
        var runwayEntry = new StartLocationEntry(
            "airfield", "Carpiquet", "France", StartLocationKind.Airfield,
            49.27, -0.36, 0.0, 0.0, Airborne: false, "", "", false);
        var cityEntry = new StartLocationEntry(
            "capital-london", "London", "United Kingdom", StartLocationKind.City,
            51.51, -0.13, 600.0, 0.0, Airborne: true, "europe-1944", "england-southeast-1944", false);

        Assert.False(SinglePlayerMissionSettingsModel.IsEffectivelyAirborne(runwayEntry, 0.0));
        Assert.Equal(0.0, SinglePlayerMissionSettingsModel.ResolveDisplayAltitudeAglMeters(runwayEntry, 0.0));
        Assert.True(SinglePlayerMissionSettingsModel.IsEffectivelyAirborne(runwayEntry, 2500.0));
        Assert.Equal(2500.0, SinglePlayerMissionSettingsModel.ResolveDisplayAltitudeAglMeters(runwayEntry, 2500.0));

        Assert.True(SinglePlayerMissionSettingsModel.IsEffectivelyAirborne(cityEntry, 0.0));
        Assert.Equal(600.0, SinglePlayerMissionSettingsModel.ResolveDisplayAltitudeAglMeters(cityEntry, 0.0));
        Assert.True(SinglePlayerMissionSettingsModel.IsEffectivelyAirborne(cityEntry, 4500.0));
        Assert.Equal(4500.0, SinglePlayerMissionSettingsModel.ResolveDisplayAltitudeAglMeters(cityEntry, 4500.0));
    }

    [Fact]
    public void HighAltitudeSpawnSpeedStaysAboveStallAcrossEntireFleet()
    {
        string[] aircraftFiles = Directory.GetFiles(AircraftRootDir, "aircraft.json", SearchOption.AllDirectories)
            .OrderBy(p => p, StringComparer.Ordinal)
            .ToArray();
        Assert.True(aircraftFiles.Length >= 34);

        SingleMissionScenarioSpec scenario = SingleMissionScenarioModel.Get(SingleMissionScenarioId.FighterSweep);
        double[] testAltitudes = { 600.0, 2000.0, 5000.0, 8000.0, 10_000.0 };

        foreach (string file in aircraftFiles)
        {
            AircraftDefinition def = AircraftLoader.LoadFromDirectory(Path.GetDirectoryName(file)!);
            double cleanStallSl = SingleMissionScenarioModel.ComputeFlappedStallSpeedMs(def, flaps: 0.0);

            foreach (double altM in testAltitudes)
            {
                double tas = SingleMissionScenarioModel.ComputeAirborneSpawnSpeedMs(scenario, def, altM);
                double rho = DeterministicMath.Max(Isa.Sample(altM).DensityKgM3, 0.22);
                double tasScale = DeterministicMath.Sqrt(SingleMissionScenarioModel.SeaLevelAirDensityKgM3 / rho);
                double stallTas = cleanStallSl * tasScale;

                double minTas = def.VneIasMs < 80.0 ? 28.0 : 40.0;
                Assert.True(double.IsFinite(tas) && tas > minTas,
                    $"{def.Id} @ {altM:0}m: invalid TAS {tas}");
                Assert.True(tas > stallTas * 1.10,
                    $"{def.Id} @ {altM:0}m: TAS {tas:F1} m/s lacks margin above stall TAS {stallTas:F1} m/s");
                if (def.VneIasMs > 50.0)
                {
                    double maxSafeTas = def.VneIasMs * tasScale * 0.90;
                    Assert.True(tas < maxSafeTas,
                        $"{def.Id} @ {altM:0}m: TAS {tas:F1} m/s exceeds 90% Vne TAS {maxSafeTas:F1} m/s");
                }
            }
        }

        // Glideslope stays bounded across custom approach altitudes.
        Assert.Equal(
            SingleMissionScenarioModel.ApproachGlideslopeRad,
            SingleMissionScenarioModel.ComputeApproachGlideslopeRad(430.0),
            precision: 6);
        Assert.InRange(
            SingleMissionScenarioModel.ComputeApproachGlideslopeRad(900.0),
            -6.0 * DeterministicMath.DegToRad - 1e-6,
            -2.0 * DeterministicMath.DegToRad + 1e-6);
        Assert.Equal(0.0, SingleMissionScenarioModel.ComputeApproachGlideslopeRad(2500.0), precision: 6);

        // AI speed scaling preserves exact base speed at <= 2500 m and increases above 2500 m.
        Assert.Equal(130.0, SinglePlayerMissionSettingsModel.ScaleAiSpeedForAltitude(130.0, 1500.0));
        Assert.Equal(130.0, SinglePlayerMissionSettingsModel.ScaleAiSpeedForAltitude(130.0, 2500.0));
        Assert.True(SinglePlayerMissionSettingsModel.ScaleAiSpeedForAltitude(130.0, 8000.0) > 160.0);
    }

    [Fact]
    public void All29LocalesContainSinglePlayerForcesAndAltitudeKeys()
    {
        LocalizationCatalog catalog = LocalizationCatalog.LoadFromSources(
            new[] { LocalizationSource.FromDirectory(BuiltInLocaleDir) });
        Assert.False(catalog.HasErrors);
        Assert.Equal(29, catalog.Count);

        string[] requiredKeys =
        {
            "single.era",
            "single.era.ww1",
            "single.era.ww2",
            "single.setup_aircraft",
            "single.setup_weather",
            "single.weather_dialog.title",
            "single.weather_dialog.done",
            "single.aircraft_dialog.title",
            "single.aircraft_dialog.armament_section",
            "single.bandits",
            "single.allies",
            "single.start_altitude",
            "single.altitude_preset.runway",
            "single.altitude_custom",
        };

        foreach (LocaleDescriptor locale in catalog.Locales)
        {
            foreach (string key in requiredKeys)
            {
                Assert.True(locale.Strings.TryGetValue(key, out string? val) && !string.IsNullOrWhiteSpace(val),
                    $"Locale '{locale.Code}' missing non-blank '{key}'");
            }
        }
    }

    [Fact]
    public void EraConfigStringsRoundTripAndFallbackCleanly()
    {
        Assert.Equal("ww1", SinglePlayerMissionSettingsModel.ToConfigString(IronSkies.FlightModel.Combat.AircraftEra.Ww1));
        Assert.Equal("ww2", SinglePlayerMissionSettingsModel.ToConfigString(IronSkies.FlightModel.Combat.AircraftEra.Ww2));
        Assert.Equal(IronSkies.FlightModel.Combat.AircraftEra.Ww1, SinglePlayerMissionSettingsModel.ParseEraSetting("ww1"));
        Assert.Equal(IronSkies.FlightModel.Combat.AircraftEra.Ww1, SinglePlayerMissionSettingsModel.ParseEraSetting("  WWI "));
        Assert.Equal(IronSkies.FlightModel.Combat.AircraftEra.Ww2, SinglePlayerMissionSettingsModel.ParseEraSetting("ww2"));
        Assert.Equal(IronSkies.FlightModel.Combat.AircraftEra.Ww2, SinglePlayerMissionSettingsModel.ParseEraSetting(""));
        Assert.Equal(
            IronSkies.FlightModel.Combat.AircraftEra.Ww1,
            SinglePlayerMissionSettingsModel.ParseEraSetting("unknown-era", IronSkies.FlightModel.Combat.AircraftEra.Ww1));
    }
}
