using System;
using System.Collections.Generic;
using System.Globalization;
using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.Traffic;
using IronSkies.Game.World;

namespace IronSkies.Game;

/// <summary>
/// Small user-settings store. Values are persisted in <c>user://settings.cfg</c> and
/// applied to the audio server, window, and accessibility theme as soon as a scene starts.
/// </summary>
public static class GameSettings
{
    private const string Path = "user://settings.cfg";

    public static float MasterVolume { get; set; } = 0.8f;
    public static bool Fullscreen { get; set; }
    /// <summary>Presentation mode (spec 0038); <c>On</c> is the engine default the game always used.</summary>
    public static DisplayVsyncMode VsyncMode { get; set; } = DisplayPacingModel.DefaultVsyncMode;
    /// <summary>Frame-rate limiter (spec 0038); <c>Off</c> is the uncapped behaviour the game always had.</summary>
    public static FrameRateCapSetting FrameRateCap { get; set; } = DisplayPacingModel.DefaultFrameRateCap;
    public static string PlayerAircraft { get; set; } = "spitfire-mk9";
    public static string PlayerLoadout { get; set; } = "";
    private const string LiveryHistoricalFilterKey = "historical_filter";
    /// <summary>
    /// When true (default), livery pickers and non-CLI effective liveries filter national markings,
    /// camouflages, and immatriculations to historically meaningful combinations for the selected aircraft
    /// (Spec 0180 / ADR-0073).
    /// </summary>
    public static bool LiveryHistoricalFilter { get; set; } = true;
    private static readonly Dictionary<string, AircraftLiverySelection> s_aircraftLiveries = new(StringComparer.Ordinal);
    private static AircraftLiverySelection s_cliLiveryOverride = AircraftLiverySelection.Empty;
    private static readonly Dictionary<string, string> s_aircraftGunsights = new(StringComparer.Ordinal);
    private static string s_cliGunsightOverride = "";
    private static string s_cliGalleryLoadoutOverride = "";

    public static bool HasCliLiveryOverride => !s_cliLiveryOverride.IsEmpty;
    public static bool HasCliGunsightOverride => !string.IsNullOrEmpty(s_cliGunsightOverride);
    public static string CliGalleryLoadoutOverride => s_cliGalleryLoadoutOverride;

    public static string GetAircraftGunsight(string aircraftId) =>
        !string.IsNullOrEmpty(aircraftId) && s_aircraftGunsights.TryGetValue(aircraftId, out string? sight)
            ? sight
            : "";

    public static void SetAircraftGunsight(string aircraftId, string? sightId)
    {
        if (string.IsNullOrEmpty(aircraftId))
        {
            return;
        }

        string clean = AircraftGunsightModel.SanitizeId(sightId);
        if (string.IsNullOrEmpty(clean))
        {
            s_aircraftGunsights.Remove(aircraftId);
        }
        else
        {
            s_aircraftGunsights[aircraftId] = clean;
        }
    }

    public static string GetEffectiveGunsight(string aircraftId)
    {
        string requested = !string.IsNullOrEmpty(s_cliGunsightOverride)
            ? s_cliGunsightOverride
            : GetAircraftGunsight(aircraftId);
        return AircraftGunsightModel.TryResolve(aircraftId, requested, out GunsightOption resolved)
            ? resolved.Id
            : "";
    }

    public static AircraftLiverySelection GetAircraftLivery(string aircraftId) =>
        !string.IsNullOrEmpty(aircraftId) && s_aircraftLiveries.TryGetValue(aircraftId, out AircraftLiverySelection sel)
            ? sel
            : AircraftLiverySelection.Empty;

    public static void SetAircraftLivery(string aircraftId, AircraftLiverySelection selection)
    {
        if (string.IsNullOrEmpty(aircraftId))
        {
            return;
        }

        AircraftLiverySelection norm = selection.Normalized();
        if (norm.IsEmpty)
        {
            s_aircraftLiveries.Remove(aircraftId);
        }
        else
        {
            s_aircraftLiveries[aircraftId] = norm;
        }
    }

    /// <summary>
    /// Returns the persisted livery for <paramref name="aircraftId"/> overlaid with any
    /// non-persisted CLI overrides (<c>--camo</c>, <c>--markings</c>, <c>--immatriculation</c>).
    /// When <see cref="LiveryHistoricalFilter"/> is enabled and no CLI livery override is active,
    /// incompatible persisted selections are coerced to historically meaningful combinations.
    /// </summary>
    public static AircraftLiverySelection GetEffectiveLivery(string aircraftId)
    {
        AircraftLiverySelection saved = GetAircraftLivery(aircraftId);
        AircraftLiverySelection ov = s_cliLiveryOverride;
        if (ov.IsEmpty)
        {
            if (LiveryHistoricalFilter
                && AircraftLiveryRuntime.TryCoerce(aircraftId, saved, historicalOnly: true, out AircraftLiverySelection coerced))
            {
                return coerced;
            }

            return saved;
        }

        return new AircraftLiverySelection(
            CamouflageId: ov.CamouflageId.Length > 0 ? ov.CamouflageId : saved.CamouflageId,
            MarkingsId: ov.MarkingsId.Length > 0 ? ov.MarkingsId : saved.MarkingsId,
            ImmatriculationId: ov.ImmatriculationId.Length > 0 ? ov.ImmatriculationId : saved.ImmatriculationId,
            CustomCode: ov.CustomCode.Length > 0 ? ov.CustomCode : saved.CustomCode,
            CustomColor: !string.IsNullOrEmpty(ov.CustomColor) && ov.CustomCode.Length > 0
                ? ov.CustomColor
                : saved.CustomColor);
    }
    public static string Theatre { get; set; } = "normandy-1944";
    public static string StartLocation { get; set; } = "airfield";
    public static int WeatherMonth { get; set; } = WeatherPresetHelper.DefaultContinentalMonth;
    /// <summary>Persisted Single Player aviation era (<see cref="AircraftEra.Ww1"/> or <see cref="AircraftEra.Ww2"/>, spec 0184).</summary>
    public static AircraftEra SingleEra { get; set; } = AircraftEra.Ww2;
    /// <summary>True when <c>[single_player] era</c> was explicitly saved or set by CLI/UI.</summary>
    public static bool HasSavedSingleEra { get; set; }
    /// <summary>Persisted Single Player weather preset name or generated <c>situation:...</c> code (spec 0116).</summary>
    public static string SingleWeather { get; set; } = "";
    /// <summary>Persisted seed for generated Single Player weather situations (0 = fresh seed on first launch).</summary>
    public static ulong SingleWeatherSeed { get; set; }
    /// <summary>Persisted changing-weather toggle for generated Single Player weather situations and semi-dynamic presets.</summary>
    public static bool SingleWeatherChanging { get; set; } = true;
    /// <summary>Persisted semi-dynamic toggle when selecting a predefined weather preset (spec 0117).</summary>
    public static bool SingleWeatherSemiDynamic { get; set; } = true;
    /// <summary>Persisted active layer on the Single Player continental weather map preview.</summary>
    public static WeatherMapLayer SingleWeatherMapLayer { get; set; } = WeatherMapLayer.Radar;
    /// <summary>Persisted Single Player time of day in UTC hours [0, 24].</summary>
    public static double SingleTimeOfDayHours { get; set; } = TimeOfDayModel.DefaultUtcHours;
    /// <summary>Persisted Single Player time reference mode (<see cref="TimeReferenceMode.Local"/> or <see cref="TimeReferenceMode.Utc"/>).</summary>
    public static TimeReferenceMode SingleTimeReference { get; set; } = TimeOfDayModel.DefaultReferenceMode;
    /// <summary>Persisted solar time preset id (<c>midday</c>, <c>dawn</c>, <c>morning</c>, <c>dusk</c>, <c>night</c>, or empty for custom).</summary>
    public static string SingleTimePresetId { get; set; } = "midday";
    /// <summary>Persisted Single Player scenario key (<see cref="SingleMissionScenarioModel"/>).</summary>
    public static string SingleScenario { get; set; } = SingleMissionScenarioModel.DefaultKey;
    /// <summary>Persisted Single Player historical mission date (ISO YYYY-MM-DD, or empty for All 1940–45).</summary>
    public static string SingleMissionDate { get; set; } = "";
    /// <summary>Persisted Single Player bandit count [0, 12].</summary>
    public static int SingleBandits { get; set; } = SingleMissionScenarioModel.Default.DefaultBandits;
    /// <summary>Persisted Single Player ally/wingman count [0, 12].</summary>
    public static int SingleAllies { get; set; } = SingleMissionScenarioModel.Default.DefaultWingmen;
    /// <summary>Persisted Single Player starting altitude in metres AGL (0 = Runway / location default).</summary>
    public static double SingleStartAltitudeMeters { get; set; } =
        SinglePlayerMissionSettingsModel.DefaultStartAltitudeMeters;
    public static float HudScale { get; set; } = 1.0f;
    public static bool InvertPitch { get; set; }
    public static float HotasDeadzone { get; set; } = 0.08f;
    /// <summary>Automatic rudder (spec 0069): coordinated flight and a straight take-off run.</summary>
    public static bool RudderAssistEnabled { get; set; }
    /// <summary>Automatically engage straight-and-level autopilot when leaving the pilot seat (ADR-0046 / spec 0095).</summary>
    public static bool AutoLevelOnCrewStation { get; set; } = true;
    public static float StickExpo { get; set; } = (float)IronSkies.FlightModel.Input.StickResponse.DefaultStickExpo;
    public static CockpitFovMode CockpitFovControlMode { get; set; } = CockpitFovMode.Presets;
    public static bool HeadTrackingEnabled { get; set; }
    public static int HeadTrackingUdpPort { get; set; } = OpenTrackUdpReceiver.DefaultPort;
    public static bool HeadTrackingTranslationEnabled { get; set; } = true;
    public static bool HeadTrackingRollEnabled { get; set; } = true;
    /// <summary>Diagnostic (<c>--head-tracking-sampling latest|interpolate</c>, never saved): spec 0038 L7.</summary>
    public static HeadTrackingSampling HeadTrackingSampling { get; set; } = HeadTrackingSampling.Interpolate;
    public static bool CockpitCameraShakeEnabled { get; set; }

    /// <summary>Ice on aircraft in solo flights and on servers of this computer (spec 0087).</summary>
    public static bool IcingEnabled { get; set; } = true;

    /// <summary>One soft pulse per lightning flash instead of its flicker, for people who are sensitive to it.</summary>
    public static bool ReduceFlashes { get; set; }
    /// <summary>Armoured windscreen refraction (periscope lift through the thick flat front panel).</summary>
    public static bool ArmoredGlassRefractionEnabled { get; set; } = true;

    public static ColorVisionMode ColorVision { get; set; } = ColorVisionMode.Default;
    public static bool HudHighContrast { get; set; }
    public static bool VisualCaptionsEnabled { get; set; } = true;
    public static float UiTextScale { get; set; } = (float)AccessibilityModel.DefaultUiTextScale;
    public static string Language { get; set; } = LocalizationCatalog.CanonicalLocaleCode;
    /// <summary>Radio / ATC communications language (<c>"auto"</c> follows UI <see cref="Language"/>).</summary>
    public static string RadioLanguage { get; set; } = RadioCommsLanguageResolver.FollowUiToken;
    /// <summary>Continental AI road/rail/maritime/air traffic density preset (ADR-0036 / Spec 0068).</summary>
    public static TrafficDensityPreset TrafficDensity { get; set; } = TrafficDensityPreset.Medium;
    public static GraphicsQualityPreset GraphicsQuality { get; set; } = GraphicsQualityModel.DefaultPreset;
    /// <summary>Anti-aliasing technique; <c>Auto</c> follows the quality preset (spec 0037).</summary>
    public static GraphicsAntiAliasingSetting AntiAliasing { get; set; } =
        GraphicsQualityModel.DefaultAntiAliasingSetting;
    /// <summary>Distant aircraft visibility &amp; spotting mode (ADR-0024 / spec 0041).</summary>
    public static AircraftVisibilityMode AircraftVisibility { get; set; } =
        AircraftVisibilityModel.DefaultMode;
    public static string RegistryUrl { get; set; } = "";
    public static string LastServerAddress { get; set; } = "127.0.0.1";
    public static int LastServerPort { get; set; } = LaunchConfig.DefaultPort;
    /// <summary>Preferred Online player callsign (sanitized 1..32 chars; empty uses OIDC display name or Pilot).</summary>
    public static string PlayerCallsign { get; set; } = "";
    /// <summary>Selected OIDC provider (<c>"google"</c> default or <c>"custom"</c>); never stores tokens.</summary>
    public static string OidcProvider { get; set; } = "google";
    /// <summary>Custom OIDC issuer URL (<c>https://...</c>) when <see cref="OidcProvider"/> is <c>"custom"</c>.</summary>
    public static string OidcIssuer { get; set; } = "";
    /// <summary>Public OAuth 2.0 native desktop client ID (never stores ID or refresh tokens).</summary>
    public static string OidcClientId { get; set; } = "";
    /// <summary>Cached non-secret display name for the active OIDC session.</summary>
    public static string OidcDisplayName { get; set; } = "";
    public static bool CrashReportingEnabled { get; set; }
    public static bool AutoUpdateCheckEnabled { get; set; }

    public static AccessibilityPalette CurrentPalette => AccessibilityModel.PaletteFor(ColorVision);

    public static void Load()
    {
        var config = new ConfigFile();
        if (config.Load(Path) != Error.Ok)
        {
            return;
        }

        MasterVolume = Mathf.Clamp(
            (float)config.GetValue("audio", "master", 0.8f), 0.0f, 1.0f);
        Fullscreen = (bool)config.GetValue("display", "fullscreen", false);
        VsyncMode = DisplayPacingModel.ParseVsyncMode(config.GetValue(
            "display", "vsync_mode",
            DisplayPacingModel.ToConfigString(DisplayPacingModel.DefaultVsyncMode)).AsString());
        FrameRateCap = DisplayPacingModel.ParseFrameRateCap(config.GetValue(
            "display", "frame_rate_cap",
            DisplayPacingModel.ToConfigString(DisplayPacingModel.DefaultFrameRateCap)).AsString());
        PlayerAircraft = (string)config.GetValue("game", "aircraft", "spitfire-mk9");
        PlayerLoadout = (string)config.GetValue("game", "loadout", "");
        string savedTheatre = (string)config.GetValue("game", "theatre", "");
        StartLocation = (string)config.GetValue("game", "start_location", "airfield");
        WeatherMonth = WeatherPresetHelper.ClampMonthSetting(
            (int)config.GetValue("game", "weather_month", WeatherPresetHelper.DefaultContinentalMonth));
        string savedEraRaw = config.GetValue("single_player", "era", "").AsString();
        HasSavedSingleEra = !string.IsNullOrWhiteSpace(savedEraRaw);
        SingleEra = HasSavedSingleEra
            ? SinglePlayerMissionSettingsModel.ParseEraSetting(savedEraRaw, AircraftFactionResolver.ResolveEra(PlayerAircraft))
            : AircraftFactionResolver.ResolveEra(PlayerAircraft);
        SingleWeather = SinglePlayerMissionSettingsModel.NormalizeWeatherSetting(
            config.GetValue("single_player", "weather", "").AsString());
        SingleWeatherSeed = SinglePlayerMissionSettingsModel.ParseWeatherSeedSetting(
            config.GetValue("single_player", "weather_seed", "").AsString());
        SingleWeatherChanging = config.GetValue("single_player", "weather_changing", true).AsBool();
        SingleWeatherSemiDynamic = config.GetValue("single_player", "weather_semi_dynamic", true).AsBool();
        SingleWeatherMapLayer = SinglePlayerMissionSettingsModel.ParseWeatherMapLayer(
            config.GetValue(
                "single_player",
                "weather_map_layer",
                SinglePlayerMissionSettingsModel.ToConfigString(WeatherMapLayer.Radar)).AsString());
        SingleTimeOfDayHours = TimeOfDayModel.ClampUtcHours(
            config.GetValue("single_player", "time_of_day_hours", TimeOfDayModel.DefaultUtcHours).AsDouble());
        string savedTimeRefRaw = config.GetValue(
            "single_player", "time_reference", TimeOfDayModel.FormatReferenceMode(TimeOfDayModel.DefaultReferenceMode)).AsString();
        SingleTimeReference = TimeOfDayModel.TryParseReferenceMode(savedTimeRefRaw, out TimeReferenceMode parsedTimeRef)
            ? parsedTimeRef
            : TimeOfDayModel.DefaultReferenceMode;
        SingleTimePresetId = config.GetValue("single_player", "time_preset", "").AsString().Trim();
        SingleScenario = SingleMissionScenarioModel.Resolve(
            config.GetValue("single_player", "scenario", SingleMissionScenarioModel.DefaultKey).AsString()).Key;
        SingleMissionDate = SinglePlayerMissionSettingsModel.NormalizeMissionDateSetting(
            config.GetValue("single_player", "mission_date", "").AsString());
        SingleBandits = SinglePlayerMissionSettingsModel.ClampBandits(
            config.GetValue(
                "single_player", "bandits", SingleMissionScenarioModel.Default.DefaultBandits).AsInt32());
        SingleAllies = SinglePlayerMissionSettingsModel.ClampAllies(
            config.GetValue(
                "single_player", "allies", SingleMissionScenarioModel.Default.DefaultWingmen).AsInt32());
        SingleStartAltitudeMeters = SinglePlayerMissionSettingsModel.ClampStartAltitudeMeters(
            config.GetValue(
                "single_player",
                "start_altitude_m",
                SinglePlayerMissionSettingsModel.DefaultStartAltitudeMeters).AsDouble());
        Theatre = string.IsNullOrEmpty(savedTheatre)
            ? (TheatreCatalog.IsInstalled(TheatreCatalog.EuropeId)
                ? TheatreCatalog.EuropeId
                : TheatreCatalog.IsInstalled(TheatreCatalog.LargeId)
                    ? TheatreCatalog.LargeId
                    : TheatreCatalog.DefaultId)
            : savedTheatre;
        HudScale = Mathf.Clamp(
            (float)config.GetValue("game", "hud_scale", 1.0f), 0.8f, 1.6f);
        InvertPitch = (bool)config.GetValue("game", "invert_pitch", false);
        HotasDeadzone = Mathf.Clamp(
            (float)config.GetValue("game", "hotas_deadzone", 0.08f), 0.02f, 0.3f);
        RudderAssistEnabled = (bool)config.GetValue("controls", "rudder_assist", false);
        AutoLevelOnCrewStation = (bool)config.GetValue("flight_assists", "auto_level_on_crew_station", true);
        StickExpo = Mathf.Clamp(
            (float)config.GetValue("game", "stick_expo",
                (float)IronSkies.FlightModel.Input.StickResponse.DefaultStickExpo), 0.0f, 0.75f);
        CockpitFovControlMode = CockpitFovModel.ParseMode(
            (string)config.GetValue("controls", "cockpit_fov_mode",
                CockpitFovModel.ToConfigString(CockpitFovMode.Presets)));
        HeadTrackingEnabled = (bool)config.GetValue("head_tracking", "enabled", false);
        HeadTrackingUdpPort = OpenTrackUdpReceiver.ClampPort(
            (int)config.GetValue("head_tracking", "udp_port", OpenTrackUdpReceiver.DefaultPort));
        HeadTrackingTranslationEnabled = (bool)config.GetValue("head_tracking", "translation_enabled", true);
        HeadTrackingRollEnabled = (bool)config.GetValue("head_tracking", "roll_enabled", true);
        CockpitCameraShakeEnabled = (bool)config.GetValue("game", "cockpit_camera_shake", false);
        IcingEnabled = (bool)config.GetValue("game", "icing", true);
        ReduceFlashes = (bool)config.GetValue("game", "reduce_flashes", false);
        ArmoredGlassRefractionEnabled = (bool)config.GetValue("game", "armored_glass_refraction", true);

        string colorVisionRaw = (string)config.GetValue("accessibility", "color_vision_mode", "default");
        ColorVision = AccessibilityModel.ParseColorVisionMode(colorVisionRaw);
        VisualCaptionsEnabled = (bool)config.GetValue("accessibility", "visual_captions_enabled", true);
        UiTextScale = (float)AccessibilityModel.ClampUiTextScale(
            (double)(float)config.GetValue(
                "accessibility", "ui_text_scale", (float)AccessibilityModel.DefaultUiTextScale));
        HudHighContrast = (bool)config.GetValue("hud", "hud_high_contrast", false);
        string fallbackLanguage = (string)config.GetValue(
            "accessibility", "language", LocalizationCatalog.CanonicalLocaleCode);
        string savedLanguage = (string)config.GetValue("general", "language", fallbackLanguage);
        Language = LocalizationCatalog.NormalizeOrDefault(savedLanguage);
        string savedRadioLanguage = (string)config.GetValue(
            "general", "radio_language", RadioCommsLanguageResolver.FollowUiToken);
        RadioLanguage = RadioCommsLanguageResolver.NormalizeSetting(savedRadioLanguage);
        TrafficDensity = ParseTrafficDensity((string)config.GetValue("general", "traffic_density", "medium"));
        string qualityRaw = (string)config.GetValue(
            "graphics", "graphics_quality",
            GraphicsQualityModel.ToConfigString(GraphicsQualityModel.DefaultPreset));
        GraphicsQuality = GraphicsQualityModel.ParsePreset(qualityRaw);
        AntiAliasing = GraphicsQualityModel.ParseAntiAliasingSetting((string)config.GetValue(
            "graphics", "anti_aliasing",
            GraphicsQualityModel.ToConfigString(GraphicsQualityModel.DefaultAntiAliasingSetting)));
        AircraftVisibility = AircraftVisibilityModel.ParseMode((string)config.GetValue(
            "graphics", "aircraft_visibility",
            AircraftVisibilityModel.ToConfigString(AircraftVisibilityModel.DefaultMode)));
        RegistryUrl = ((string)config.GetValue("network", "registry_url", "")).Trim();
        string savedServerAddress = ((string)config.GetValue("network", "server_address", "127.0.0.1")).Trim();
        LastServerAddress = string.IsNullOrEmpty(savedServerAddress) ? "127.0.0.1" : savedServerAddress;
        int savedServerPort = (int)config.GetValue("network", "server_port", LaunchConfig.DefaultPort);
        LastServerPort = savedServerPort is > 0 and < 65536 ? savedServerPort : LaunchConfig.DefaultPort;
        PlayerCallsign = SanitizeOptionalCallsign(
            (string)config.GetValue("network", "player_callsign", ""));
        OidcProvider = NormalizeOidcProvider(
            (string)config.GetValue("network", "oidc_provider", "google"));
        OidcIssuer = ((string)config.GetValue("network", "oidc_issuer", "")).Trim();
        OidcClientId = ((string)config.GetValue("network", "oidc_client_id", "")).Trim();
        OidcDisplayName = SanitizeOptionalCallsign(
            (string)config.GetValue("network", "oidc_display_name", ""));
        CrashReportingEnabled = (bool)config.GetValue("diagnostics", "crash_reporting_enabled", false);
        AutoUpdateCheckEnabled = (bool)config.GetValue("diagnostics", "auto_update_check_enabled", false);

        LiveryHistoricalFilter = true;
        s_aircraftLiveries.Clear();
        if (config.HasSection("livery"))
        {
            LiveryHistoricalFilter = config.GetValue("livery", LiveryHistoricalFilterKey, true).AsBool();
            foreach (string key in config.GetSectionKeys("livery"))
            {
                if (string.Equals(key, LiveryHistoricalFilterKey, StringComparison.Ordinal))
                {
                    continue;
                }

                string rawLivery = config.GetValue("livery", key, "").AsString();
                if (AircraftLiverySelection.TryParseConfigString(rawLivery, out AircraftLiverySelection parsedLivery))
                {
                    s_aircraftLiveries[AircraftLiverySelection.SanitizeId(key)] = parsedLivery;
                }
            }
        }

        s_aircraftGunsights.Clear();
        if (config.HasSection("gunsight"))
        {
            foreach (string key in config.GetSectionKeys("gunsight"))
            {
                string rawSight = config.GetValue("gunsight", key, "").AsString();
                string clean = AircraftGunsightModel.SanitizeId(rawSight);
                if (!string.IsNullOrEmpty(clean))
                {
                    s_aircraftGunsights[AircraftLiverySelection.SanitizeId(key)] = clean;
                }
            }
        }

        FlightInput.Load(config);
        HotasInput.Load(config);
    }

    public static void Save()
    {
        var config = new ConfigFile();
        config.SetValue("audio", "master", MasterVolume);
        config.SetValue("display", "fullscreen", Fullscreen);
        config.SetValue("display", "vsync_mode", DisplayPacingModel.ToConfigString(VsyncMode));
        config.SetValue("display", "frame_rate_cap", DisplayPacingModel.ToConfigString(FrameRateCap));
        config.SetValue("game", "aircraft", PlayerAircraft);
        config.SetValue("game", "loadout", PlayerLoadout);
        config.SetValue("game", "theatre", Theatre);
        config.SetValue("game", "start_location", StartLocation);
        config.SetValue("game", "weather_month", WeatherPresetHelper.ClampMonthSetting(WeatherMonth));
        config.SetValue(
            "single_player",
            "era",
            SinglePlayerMissionSettingsModel.ToConfigString(SingleEra));
        config.SetValue(
            "single_player",
            "weather",
            SinglePlayerMissionSettingsModel.NormalizeWeatherSetting(SingleWeather));
        config.SetValue(
            "single_player",
            "weather_seed",
            SinglePlayerMissionSettingsModel.FormatWeatherSeedSetting(SingleWeatherSeed));
        config.SetValue("single_player", "weather_changing", SingleWeatherChanging);
        config.SetValue("single_player", "weather_semi_dynamic", SingleWeatherSemiDynamic);
        config.SetValue(
            "single_player",
            "weather_map_layer",
            SinglePlayerMissionSettingsModel.ToConfigString(SingleWeatherMapLayer));
        config.SetValue(
            "single_player",
            "time_of_day_hours",
            TimeOfDayModel.ClampUtcHours(SingleTimeOfDayHours));
        config.SetValue(
            "single_player",
            "time_reference",
            TimeOfDayModel.FormatReferenceMode(SingleTimeReference));
        config.SetValue(
            "single_player",
            "time_preset",
            SingleTimePresetId ?? "");
        config.SetValue(
            "single_player",
            "scenario",
            SingleMissionScenarioModel.Resolve(SingleScenario).Key);
        config.SetValue(
            "single_player",
            "mission_date",
            SinglePlayerMissionSettingsModel.NormalizeMissionDateSetting(SingleMissionDate));
        config.SetValue(
            "single_player",
            "bandits",
            SinglePlayerMissionSettingsModel.ClampBandits(SingleBandits));
        config.SetValue(
            "single_player",
            "allies",
            SinglePlayerMissionSettingsModel.ClampAllies(SingleAllies));
        config.SetValue(
            "single_player",
            "start_altitude_m",
            SinglePlayerMissionSettingsModel.ClampStartAltitudeMeters(SingleStartAltitudeMeters));
        config.SetValue("game", "hud_scale", HudScale);
        config.SetValue("game", "invert_pitch", InvertPitch);
        config.SetValue("game", "hotas_deadzone", HotasDeadzone);
        config.SetValue("game", "stick_expo", StickExpo);
        config.SetValue("controls", "rudder_assist", RudderAssistEnabled);
        config.SetValue("flight_assists", "auto_level_on_crew_station", AutoLevelOnCrewStation);
        config.SetValue("controls", "cockpit_fov_mode",
            CockpitFovModel.ToConfigString(CockpitFovControlMode));
        config.SetValue("head_tracking", "enabled", HeadTrackingEnabled);
        config.SetValue("head_tracking", "udp_port", OpenTrackUdpReceiver.ClampPort(HeadTrackingUdpPort));
        config.SetValue("head_tracking", "translation_enabled", HeadTrackingTranslationEnabled);
        config.SetValue("head_tracking", "roll_enabled", HeadTrackingRollEnabled);
        config.SetValue("game", "cockpit_camera_shake", CockpitCameraShakeEnabled);
        config.SetValue("game", "icing", IcingEnabled);
        config.SetValue("game", "reduce_flashes", ReduceFlashes);
        config.SetValue("game", "armored_glass_refraction", ArmoredGlassRefractionEnabled);

        config.SetValue("accessibility", "color_vision_mode", AccessibilityModel.ToConfigString(ColorVision));
        config.SetValue("accessibility", "visual_captions_enabled", VisualCaptionsEnabled);
        config.SetValue("accessibility", "ui_text_scale",
            (float)AccessibilityModel.ClampUiTextScale(UiTextScale));
        config.SetValue("hud", "hud_high_contrast", HudHighContrast);
        config.SetValue("general", "language", LocalizationCatalog.NormalizeOrDefault(Language));
        config.SetValue("general", "radio_language", RadioCommsLanguageResolver.NormalizeSetting(RadioLanguage));
        config.SetValue("general", "traffic_density", ToConfigString(TrafficDensity));
        config.SetValue("graphics", "graphics_quality",
            GraphicsQualityModel.ToConfigString(GraphicsQuality));
        config.SetValue("graphics", "anti_aliasing",
            GraphicsQualityModel.ToConfigString(AntiAliasing));
        config.SetValue("graphics", "aircraft_visibility",
            AircraftVisibilityModel.ToConfigString(AircraftVisibility));
        config.SetValue("network", "registry_url", (RegistryUrl ?? "").Trim());
        config.SetValue(
            "network",
            "server_address",
            string.IsNullOrWhiteSpace(LastServerAddress) ? "127.0.0.1" : LastServerAddress.Trim());
        config.SetValue(
            "network",
            "server_port",
            LastServerPort is > 0 and < 65536 ? LastServerPort : LaunchConfig.DefaultPort);
        config.SetValue("network", "player_callsign", SanitizeOptionalCallsign(PlayerCallsign));
        config.SetValue("network", "oidc_provider", NormalizeOidcProvider(OidcProvider));
        config.SetValue("network", "oidc_issuer", (OidcIssuer ?? "").Trim());
        config.SetValue("network", "oidc_client_id", (OidcClientId ?? "").Trim());
        config.SetValue("network", "oidc_display_name", SanitizeOptionalCallsign(OidcDisplayName));
        config.SetValue("diagnostics", "crash_reporting_enabled", CrashReportingEnabled);
        config.SetValue("diagnostics", "auto_update_check_enabled", AutoUpdateCheckEnabled);

        config.SetValue("livery", LiveryHistoricalFilterKey, LiveryHistoricalFilter);
        foreach (KeyValuePair<string, AircraftLiverySelection> kv in s_aircraftLiveries)
        {
            if (!string.IsNullOrEmpty(kv.Key) && !kv.Value.IsEmpty)
            {
                config.SetValue("livery", kv.Key, kv.Value.ToConfigString());
            }
        }

        foreach (KeyValuePair<string, string> kv in s_aircraftGunsights)
        {
            if (!string.IsNullOrEmpty(kv.Key) && !string.IsNullOrEmpty(kv.Value))
            {
                config.SetValue("gunsight", kv.Key, kv.Value);
            }
        }

        FlightInput.Save(config);
        HotasInput.Save(config);
        config.Save(Path);
    }

    /// <summary>
    /// Applies non-persisted CLI overrides (useful for deterministic screenshots and automated
    /// accessibility verification without mutating <c>user://settings.cfg</c>).
    /// </summary>
    public static void ApplyCommandLineOverrides(string[] args)
    {
        for (int i = 0; i < args.Length; i++)
        {
            string arg = args[i];
            if (arg == "--color-vision" && i + 1 < args.Length)
            {
                ColorVision = AccessibilityModel.ParseColorVisionMode(args[++i]);
            }
            else if (arg == "--high-contrast")
            {
                HudHighContrast = true;
            }
            else if (arg == "--visual-captions")
            {
                VisualCaptionsEnabled = true;
            }
            else if (arg == "--no-visual-captions")
            {
                VisualCaptionsEnabled = false;
            }
            else if (arg == "--ui-text-scale" && i + 1 < args.Length
                     && double.TryParse(args[++i], NumberStyles.Float, CultureInfo.InvariantCulture, out double scale))
            {
                UiTextScale = (float)AccessibilityModel.ClampUiTextScale(scale);
            }
            else if (arg == "--lang" && i + 1 < args.Length)
            {
                Language = LocalizationCatalog.NormalizeOrDefault(args[++i]);
            }
            else if (arg == "--radio-lang" && i + 1 < args.Length)
            {
                RadioLanguage = RadioCommsLanguageResolver.NormalizeSetting(args[++i]);
            }
            else if (arg == "--traffic-density" && i + 1 < args.Length)
            {
                TrafficDensity = ParseTrafficDensity(args[++i]);
            }
            else if (arg == "--quality" && i + 1 < args.Length)
            {
                GraphicsQuality = GraphicsQualityModel.ParsePreset(args[++i]);
            }
            else if (arg == "--visibility-mode" && i + 1 < args.Length)
            {
                AircraftVisibility = AircraftVisibilityModel.ParseMode(args[++i]);
            }
            else if (arg == "--vsync-mode" && i + 1 < args.Length)
            {
                VsyncMode = DisplayPacingModel.ParseVsyncMode(args[++i]);
            }
            else if (arg == "--frame-cap" && i + 1 < args.Length)
            {
                FrameRateCap = DisplayPacingModel.ParseFrameRateCap(args[++i]);
            }
            else if (arg == "--registry-url" && i + 1 < args.Length)
            {
                RegistryUrl = args[++i].Trim();
            }
            else if (arg == "--crash-reporting")
            {
                CrashReportingEnabled = true;
            }
            else if (arg == "--no-crash-reporting")
            {
                CrashReportingEnabled = false;
            }
            else if (arg == "--auto-update-check")
            {
                AutoUpdateCheckEnabled = true;
            }
            else if (arg == "--no-auto-update-check")
            {
                AutoUpdateCheckEnabled = false;
            }
            else if (arg == "--cockpit-fov-mode" && i + 1 < args.Length)
            {
                CockpitFovControlMode = CockpitFovModel.ParseMode(args[++i]);
            }
            else if (arg == "--head-tracking")
            {
                if (i + 1 < args.Length && !args[i + 1].StartsWith("--", StringComparison.Ordinal))
                {
                    string next = args[++i];
                    if (string.Equals(next, "off", StringComparison.OrdinalIgnoreCase)
                        || string.Equals(next, "false", StringComparison.OrdinalIgnoreCase)
                        || string.Equals(next, "0", StringComparison.Ordinal))
                    {
                        HeadTrackingEnabled = false;
                    }
                    else
                    {
                        HeadTrackingEnabled = true;
                    }
                }
                else
                {
                    HeadTrackingEnabled = true;
                }
            }
            else if (arg == "--no-head-tracking")
            {
                HeadTrackingEnabled = false;
            }
            else if (arg == "--head-tracking-sampling" && i + 1 < args.Length)
            {
                string sampling = args[++i];
                if (string.Equals(sampling, "latest", StringComparison.OrdinalIgnoreCase))
                {
                    HeadTrackingSampling = HeadTrackingSampling.Latest;
                }
                else if (string.Equals(sampling, "interpolate", StringComparison.OrdinalIgnoreCase))
                {
                    HeadTrackingSampling = HeadTrackingSampling.Interpolate;
                }
                else
                {
                    GD.PushWarning($"--head-tracking-sampling must be latest|interpolate, got '{sampling}'");
                }
            }
            else if (arg == "--opentrack-port" && i + 1 < args.Length
                     && int.TryParse(args[++i], NumberStyles.Integer, CultureInfo.InvariantCulture, out int otPort))
            {
                HeadTrackingUdpPort = OpenTrackUdpReceiver.ClampPort(otPort);
            }
            else if (arg == "--camera-shake")
            {
                CockpitCameraShakeEnabled = true;
            }
            else if (arg is "--icing" or "--no-icing")
            {
                IcingEnabled = arg == "--icing";
            }
            else if (arg is "--auto-level-crew" or "--no-auto-level-crew")
            {
                AutoLevelOnCrewStation = arg == "--auto-level-crew";
            }
            else if (arg == "--reduce-flashes")
            {
                ReduceFlashes = true;
            }
            else if (arg == "--log-lightning")
            {
                World.WeatherVisualController.LogLightning = true;
            }
            else if (arg == "--no-camera-shake")
            {
                CockpitCameraShakeEnabled = false;
            }
            else if (arg == "--glass-refraction")
            {
                ArmoredGlassRefractionEnabled = true;
            }
            else if (arg == "--no-glass-refraction")
            {
                ArmoredGlassRefractionEnabled = false;
            }
            else if (arg == "--launcher-theatre" && i + 1 < args.Length)
            {
                Theatre = args[++i].Trim();
            }
            else if (arg == "--weather-month" && i + 1 < args.Length
                     && int.TryParse(args[++i], NumberStyles.Integer, CultureInfo.InvariantCulture, out int wm))
            {
                WeatherMonth = WeatherPresetHelper.ClampMonthSetting(wm);
            }
            else if (arg == "--single-era" && i + 1 < args.Length)
            {
                SingleEra = SinglePlayerMissionSettingsModel.ParseEraSetting(args[++i], SingleEra);
                HasSavedSingleEra = true;
            }
            else if (arg is "--camo" or "--gallery-camo" && i + 1 < args.Length)
            {
                s_cliLiveryOverride = s_cliLiveryOverride with { CamouflageId = AircraftLiverySelection.SanitizeId(args[++i]) };
            }
            else if (arg is "--markings" or "--gallery-markings" && i + 1 < args.Length)
            {
                s_cliLiveryOverride = s_cliLiveryOverride with { MarkingsId = AircraftLiverySelection.SanitizeId(args[++i]) };
            }
            else if (arg is "--immatriculation" or "--gallery-immatriculation" && i + 1 < args.Length)
            {
                s_cliLiveryOverride = s_cliLiveryOverride with { ImmatriculationId = AircraftLiverySelection.SanitizeId(args[++i]) };
            }
            else if (arg is "--immat-code" or "--gallery-immat-code" && i + 1 < args.Length)
            {
                s_cliLiveryOverride = s_cliLiveryOverride with
                {
                    ImmatriculationId = AircraftLiverySelection.CustomImmatriculationId,
                    CustomCode = AircraftLiverySelection.SanitizeCustomCode(args[++i]),
                };
            }
            else if (arg is "--immat-color" or "--gallery-immat-color" && i + 1 < args.Length)
            {
                s_cliLiveryOverride = s_cliLiveryOverride with
                {
                    CustomColor = AircraftLiverySelection.SanitizeCustomColor(args[++i]),
                };
            }
            else if (arg is "--livery-all" or "--no-livery-historical-filter")
            {
                LiveryHistoricalFilter = false;
            }
            else if (arg == "--livery-historical-only")
            {
                LiveryHistoricalFilter = true;
            }
            else if (arg is "--gunsight" or "--gallery-gunsight" && i + 1 < args.Length)
            {
                s_cliGunsightOverride = AircraftGunsightModel.SanitizeId(args[++i]);
            }
            else if (arg == "--gallery-loadout" && i + 1 < args.Length)
            {
                s_cliGalleryLoadoutOverride = (args[++i] ?? "").Trim();
            }
        }
    }

    public static string NormalizeOidcProvider(string? raw) =>
        string.Equals((raw ?? "").Trim(), "custom", StringComparison.OrdinalIgnoreCase)
            ? "custom"
            : "google";

    public static string SanitizeOptionalCallsign(string? raw)
    {
        if (string.IsNullOrWhiteSpace(raw))
        {
            return "";
        }

        bool hasPrintable = false;
        foreach (char ch in raw)
        {
            if (!char.IsControl(ch) && !char.IsSurrogate(ch) && !char.IsWhiteSpace(ch))
            {
                hasPrintable = true;
                break;
            }
        }

        return hasPrintable ? OidcTokenValidator.SanitizeCallsign(raw) : "";
    }

    public static string ToConfigString(TrafficDensityPreset preset) => preset switch
    {
        TrafficDensityPreset.Off => "off",
        TrafficDensityPreset.Low => "low",
        TrafficDensityPreset.High => "high",
        _ => "medium",
    };

    public static TrafficDensityPreset ParseTrafficDensity(string? raw) => (raw ?? "").Trim().ToLowerInvariant() switch
    {
        "off" or "none" or "0" => TrafficDensityPreset.Off,
        "low" or "1" => TrafficDensityPreset.Low,
        "high" or "3" => TrafficDensityPreset.High,
        _ => TrafficDensityPreset.Medium,
    };

    public static void ApplyAudio()
    {
        int bus = AudioServer.GetBusIndex("Master");
        AudioServer.SetBusVolumeDb(bus, Mathf.LinearToDb(Mathf.Max(MasterVolume, 0.0001f)));
        AudioServer.SetBusMute(bus, MasterVolume <= 0.0f);
    }

    /// <summary>Applies the window mode, then the VSync mode and frame-rate cap (spec 0038).</summary>
    public static void ApplyDisplay()
    {
        if (DisplayServer.GetName() == "headless")
        {
            return;
        }

        ApplyWindowMode();
        DisplayPacingApplier.Apply();
    }

    private static void ApplyWindowMode()
    {
        if (Fullscreen)
        {
            DisplayServer.WindowSetMode(DisplayServer.WindowMode.Fullscreen);
            return;
        }

        DisplayServer.WindowMode current = DisplayServer.WindowGetMode();
        if (current is DisplayServer.WindowMode.Fullscreen or DisplayServer.WindowMode.ExclusiveFullscreen)
        {
            DisplayServer.WindowSetMode(DisplayServer.WindowMode.Windowed);
        }
    }
}
