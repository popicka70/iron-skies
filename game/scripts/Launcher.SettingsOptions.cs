using System;
using System.Collections.Generic;
using System.Globalization;
using System.Threading;
using System.Threading.Tasks;
using Godot;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Traffic;
using IronSkies.FlightModel.Mission;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.World;
using IronSkies.Game.Net;
using IronSkies.Game.UI;
using IronSkies.Game.World;

namespace IronSkies.Game;

public sealed partial class Launcher : Control
{
    private static void PopulateEraOptionControl(OptionButton? option)
    {
        if (option is null)
        {
            return;
        }

        option.Clear();
        AircraftEra[] eras = SinglePlayerAircraftSummaryModel.SupportedEras;
        for (int i = 0; i < eras.Length; i++)
        {
            option.AddItem(LocalizationService.Tr(SinglePlayerAircraftSummaryModel.EraLocalizationKey(eras[i])));
            option.SetItemMetadata(i, SinglePlayerMissionSettingsModel.ToConfigString(eras[i]));
        }
    }

    private void SyncEraPickers()
    {
        _syncingEraPickers = true;
        try
        {
            string eraToken = SinglePlayerMissionSettingsModel.ToConfigString(_selectedEra);
            SelectOptionByMeta(_singleEraOption, eraToken);
            SelectOptionByMeta(_aircraftDialogEraOption, eraToken);
        }
        finally
        {
            _syncingEraPickers = false;
        }
    }

    private static void SelectOptionByMeta(OptionButton? option, string meta)
    {
        if (option is null)
        {
            return;
        }

        for (int i = 0; i < option.ItemCount; i++)
        {
            if (string.Equals(option.GetItemMetadata(i).AsString(), meta, StringComparison.OrdinalIgnoreCase))
            {
                option.Selected = i;
                return;
            }
        }
    }

    private void SelectSingleEra(AircraftEra era, bool persist = true)
    {
        _selectedEra = era;
        GameSettings.SingleEra = era;
        GameSettings.HasSavedSingleEra = true;
        SyncEraPickers();

        string? remembered = _lastAircraftByEra.TryGetValue(era, out string? prevId) ? prevId : null;
        string currentId = GameSettings.PlayerAircraft;
        AircraftEra currentEra = AircraftRegistry.FindById(currentId)?.Era
            ?? AircraftFactionResolver.ResolveEra(currentId);
        string targetId = currentEra == era
            ? currentId
            : AircraftCatalog.ResolveAircraftForEra(AircraftRegistry.All, era, remembered);

        GameSettings.PlayerAircraft = targetId;
        _lastAircraftByEra[era] = targetId;

        SyncAircraftPickers();
        PopulateAircraftDialogList();
        RefreshAircraftDialogDetails(reloadPreview: true);

        if (persist && !_syncingSinglePlayer && !_syncingSettings)
        {
            GameSettings.Save();
        }

        RefreshSinglePlayerSummary();
    }

    private static void PopulateAircraftOption(OptionButton option)
    {
        option.Clear();
        IReadOnlyList<AircraftCatalogEntry> all = AircraftRegistry.All;
        for (int i = 0; i < all.Count; i++)
        {
            option.AddItem(all[i].DisplayName);
            option.SetItemMetadata(i, all[i].Id);
        }
    }

    private void SelectPlayerAircraft(string aircraftId, bool persist = true)
    {
        if (string.IsNullOrEmpty(aircraftId))
        {
            return;
        }

        GameSettings.PlayerAircraft = aircraftId;
        AircraftEra era = AircraftRegistry.FindById(aircraftId)?.Era
            ?? AircraftFactionResolver.ResolveEra(aircraftId);
        _selectedEra = era;
        GameSettings.SingleEra = era;
        GameSettings.HasSavedSingleEra = true;
        _lastAircraftByEra[era] = aircraftId;

        SyncEraPickers();
        SyncAircraftPickers();
        PopulateAircraftDialogList();
        RefreshAircraftDialogDetails(reloadPreview: true);
        if (persist && !_syncingSinglePlayer && !_syncingSettings)
        {
            GameSettings.Save();
        }

        RefreshSinglePlayerSummary();
    }

    private void SelectPlayerLoadout(string loadoutName, bool persist = true)
    {
        GameSettings.PlayerLoadout = loadoutName ?? "";
        SyncAircraftPickers();
        RefreshAircraftDialogDetails(reloadPreview: false);
        if (persist && !_syncingSinglePlayer && !_syncingSettings)
        {
            GameSettings.Save();
        }

        RefreshSinglePlayerSummary();
    }

    /// <summary>
    /// Synchronises the aircraft and loadout pickers in both Settings and Single Player
    /// from <see cref="GameSettings"/> (one code path). A saved loadout the selected
    /// aircraft does not carry falls back to None so switching type never keeps a stale fit.
    /// </summary>
    private void SyncAircraftPickers()
    {
        _syncingAircraftPickers = true;
        try
        {
            int aircraftIdx = AircraftRegistry.IndexOf(GameSettings.PlayerAircraft);
            if (_aircraftOption is not null && aircraftIdx >= 0)
            {
                _aircraftOption.Selected = aircraftIdx;
            }

            if (_onlineAircraftOption is not null && aircraftIdx >= 0)
            {
                _onlineAircraftOption.Selected = aircraftIdx;
            }

            LoadoutDefinition[] loadouts = StoreCatalog.LoadFor(GameSettings.PlayerAircraft);
            int selectedLoadout = 0;
            for (int i = 0; i < loadouts.Length; i++)
            {
                if (loadouts[i].Name == GameSettings.PlayerLoadout)
                {
                    selectedLoadout = i + 1;
                    break;
                }
            }

            if (selectedLoadout == 0 && !string.IsNullOrEmpty(GameSettings.PlayerLoadout))
            {
                GameSettings.PlayerLoadout = "";
            }

            PopulateLoadoutOption(_loadoutOption, loadouts, selectedLoadout);
            PopulateLoadoutOption(_singleLoadoutOption, loadouts, selectedLoadout);
            PopulateLoadoutOption(_onlineLoadoutOption, loadouts, selectedLoadout);
            SyncLiveryPickers();
        }
        finally
        {
            _syncingAircraftPickers = false;
        }
    }

    private static void PopulateLoadoutOption(
        OptionButton? option, LoadoutDefinition[] loadouts, int selectedIndex)
    {
        if (option is null)
        {
            return;
        }

        option.Clear();
        option.AddItem(LocalizationService.Tr("single.loadout_none"));
        for (int i = 0; i < loadouts.Length; i++)
        {
            option.AddItem(loadouts[i].Name);
            option.SetItemMetadata(i + 1, loadouts[i].Name);
        }

        option.Selected = selectedIndex;
    }

    private void PopulateGraphicsQualityOptions()
    {
        if (_graphicsQualityOption is null)
        {
            return;
        }

        _graphicsQualityOption.Clear();
        foreach (GraphicsQualityPreset preset in Enum.GetValues<GraphicsQualityPreset>())
        {
            int idx = _graphicsQualityOption.ItemCount;
            _graphicsQualityOption.AddItem(LocalizedGraphicsQualityName(preset));
            _graphicsQualityOption.SetItemMetadata(idx, (int)preset);
        }

        _graphicsQualityOption.Selected = (int)GameSettings.GraphicsQuality;
    }

    private void PopulateAntiAliasingOptions()
    {
        if (_antiAliasingOption is null)
        {
            return;
        }

        _antiAliasingOption.Clear();
        foreach (GraphicsAntiAliasingSetting setting in GraphicsQualityModel.AntiAliasingSettings)
        {
            int idx = _antiAliasingOption.ItemCount;
            _antiAliasingOption.AddItem(LocalizationService.Tr(
                "settings.anti_aliasing." + GraphicsQualityModel.ToConfigString(setting)));
            _antiAliasingOption.SetItemMetadata(idx, (int)setting);
        }

        _antiAliasingOption.Selected = (int)GameSettings.AntiAliasing;
    }

    private void PopulateAircraftVisibilityOptions()
    {
        if (_aircraftVisibilityOption is null)
        {
            return;
        }

        _aircraftVisibilityOption.Clear();
        foreach (AircraftVisibilityMode mode in Enum.GetValues<AircraftVisibilityMode>())
        {
            int idx = _aircraftVisibilityOption.ItemCount;
            _aircraftVisibilityOption.AddItem(LocalizationService.Tr(
                "settings.aircraft_visibility." + AircraftVisibilityModel.ToConfigString(mode)));
            _aircraftVisibilityOption.SetItemMetadata(idx, (int)mode);
        }

        _aircraftVisibilityOption.Selected = (int)GameSettings.AircraftVisibility;
    }

    private void PopulateTrafficDensityOptions()
    {
        if (_trafficDensityOption is null)
        {
            return;
        }

        _trafficDensityOption.Clear();
        foreach (TrafficDensityPreset preset in Enum.GetValues<TrafficDensityPreset>())
        {
            int idx = _trafficDensityOption.ItemCount;
            _trafficDensityOption.AddItem(LocalizationService.Tr(
                "settings.traffic_density." + GameSettings.ToConfigString(preset)));
            _trafficDensityOption.SetItemMetadata(idx, (int)preset);
        }

        _trafficDensityOption.Selected = (int)GameSettings.TrafficDensity;
    }

    private void RunDisplaySettingsSelfTest(string spec)
    {
        string[] parts = spec.Split(':');
        DisplayVsyncMode vsync = DisplayPacingModel.ParseVsyncMode(parts[0]);
        FrameRateCapSetting cap = DisplayPacingModel.ParseFrameRateCap(parts.Length > 1 ? parts[1] : "");
        _vsyncOption.Select((int)vsync);
        _vsyncOption.EmitSignal(OptionButton.SignalName.ItemSelected, (int)vsync);
        _frameRateCapOption.Select((int)cap);
        _frameRateCapOption.EmitSignal(OptionButton.SignalName.ItemSelected, (int)cap);
        GD.Print(FormattableString.Invariant(
            $"[display-selftest] picked vsync={DisplayPacingModel.ToConfigString(vsync)} cap={DisplayPacingModel.ToConfigString(cap)} -> engine vsync={DisplayServer.WindowGetVsyncMode()} maxFps={Engine.MaxFps}"));
        GetTree().Quit();
    }

    private void PopulateVsyncOptions()
    {
        if (_vsyncOption is null)
        {
            return;
        }

        _vsyncOption.Clear();
        foreach (DisplayVsyncMode mode in DisplayPacingModel.VsyncModes)
        {
            int idx = _vsyncOption.ItemCount;
            _vsyncOption.AddItem(LocalizationService.Tr(
                "settings.vsync." + DisplayPacingModel.ToConfigString(mode)));
            _vsyncOption.SetItemMetadata(idx, (int)mode);
        }

        _vsyncOption.Selected = (int)GameSettings.VsyncMode;
    }

    private void PopulateFrameRateCapOptions()
    {
        if (_frameRateCapOption is null)
        {
            return;
        }

        _frameRateCapOption.Clear();
        foreach (FrameRateCapSetting cap in DisplayPacingModel.FrameRateCaps)
        {
            int idx = _frameRateCapOption.ItemCount;
            _frameRateCapOption.AddItem(LocalizationService.Tr(
                "settings.frame_rate_cap." + DisplayPacingModel.ToConfigString(cap)));
            _frameRateCapOption.SetItemMetadata(idx, (int)cap);
        }

        _frameRateCapOption.Selected = (int)GameSettings.FrameRateCap;
    }

    private void PopulateTheatreOptions()
    {
        PopulateTheatreOptionControl(_theatreOption);
        PopulateTheatreOptionControl(_singleTheatreOption);
    }

    private static void PopulateTheatreOptionControl(OptionButton? option)
    {
        if (option is null)
        {
            return;
        }

        option.Clear();
        int selectedTheatre = 0;
        for (int i = 0; i < TheatreCatalog.All.Length; i++)
        {
            TheatreCatalog.Entry entry = TheatreCatalog.All[i];
            bool installed = TheatreCatalog.IsInstalled(entry.Id);
            string displayName = LocalizedTheatreName(entry.Id);
            if (installed && TheatreCatalog.IsUniversalGlobe(entry.Id))
            {
                displayName = $"{displayName} ({TheatreCatalog.FormatUniversalGlobeCoverageSuffix()})";
            }

            option.AddItem(
                installed
                    ? displayName
                    : LocalizationService.Tr("settings.theatre_not_installed", displayName));
            option.SetItemMetadata(i, entry.Id);
            if (entry.Id == GameSettings.Theatre)
            {
                selectedTheatre = i;
            }
        }

        option.Selected = selectedTheatre;
    }

    private void SelectTheatre(string theatreId)
    {
        if (string.IsNullOrWhiteSpace(theatreId))
        {
            return;
        }

        GameSettings.Theatre = theatreId;
        GameSettings.Save();
        _syncingSettings = true;
        try
        {
            PopulateTheatreOptions();
        }
        finally
        {
            _syncingSettings = false;
        }

        RefreshTheatreStatus();
        RefreshWeatherPresets();
        UpdateWeatherDialogLocationBanner();
        SaveSinglePlayerSettings();
        UpdateLocationDetail(TheatreCatalog.FindStartLocation(_selectedStartId));
        RefreshSinglePlayerSummary();
    }

    private void SelectWeatherMonth(int month)
    {
        _selectedWeatherMonth = WeatherPresetHelper.ClampMonthSetting(month);
        GameSettings.WeatherMonth = _selectedWeatherMonth;
        OnMissionPlaceOrMonthChanged();
        RefreshWeatherPresets();
        SaveSinglePlayerSettings();
        RefreshSinglePlayerSummary();
    }

    private void PopulateColorVisionOptions()
    {
        if (_colorVisionOption is null)
        {
            return;
        }

        _colorVisionOption.Clear();
        foreach (ColorVisionMode mode in Enum.GetValues<ColorVisionMode>())
        {
            int idx = _colorVisionOption.ItemCount;
            _colorVisionOption.AddItem(LocalizationService.ColorVisionDisplayName(mode));
            _colorVisionOption.SetItemMetadata(idx, (int)mode);
        }

        _colorVisionOption.Selected = (int)GameSettings.ColorVision;
    }

    private void PopulateLanguageOptions()
    {
        if (_languageOption is null)
        {
            return;
        }

        _languageOption.Clear();
        IReadOnlyList<LocaleDescriptor> locales = LocalizationService.AvailableLocales;
        for (int i = 0; i < locales.Count; i++)
        {
            _languageOption.AddItem(locales[i].DisplayLabel);
            _languageOption.SetItemMetadata(i, locales[i].Code);
        }

        SelectLanguageOption(LocalizationService.CurrentLanguage);
    }

    private void SelectLanguageOption(string languageCode)
    {
        if (_languageOption is null || _languageOption.ItemCount == 0)
        {
            return;
        }

        string resolved = LocalizationService.Catalog.ResolveAvailableCode(languageCode);
        for (int i = 0; i < _languageOption.ItemCount; i++)
        {
            if (string.Equals(_languageOption.GetItemMetadata(i).AsString(), resolved, StringComparison.Ordinal))
            {
                _languageOption.Selected = i;
                return;
            }
        }

        _languageOption.Selected = 0;
    }

    private void PopulateRadioLanguageOptions()
    {
        if (_radioLanguageOption is null)
        {
            return;
        }

        _radioLanguageOption.Clear();
        _radioLanguageOption.AddItem(LocalizationService.Tr("settings.radio_language.follow_ui"));
        _radioLanguageOption.SetItemMetadata(0, RadioCommsLanguageResolver.FollowUiToken);
        IReadOnlyList<LocaleDescriptor> locales = LocalizationService.AvailableLocales;
        for (int i = 0; i < locales.Count; i++)
        {
            int idx = i + 1;
            _radioLanguageOption.AddItem(locales[i].DisplayLabel);
            _radioLanguageOption.SetItemMetadata(idx, locales[i].Code);
        }

        SelectRadioLanguageOption(GameSettings.RadioLanguage);
    }

    private void SelectRadioLanguageOption(string radioSetting)
    {
        if (_radioLanguageOption is null || _radioLanguageOption.ItemCount == 0)
        {
            return;
        }

        string normalized = RadioCommsLanguageResolver.NormalizeSetting(radioSetting);
        if (string.Equals(normalized, RadioCommsLanguageResolver.FollowUiToken, StringComparison.Ordinal))
        {
            _radioLanguageOption.Selected = 0;
            return;
        }

        string resolved = LocalizationService.Catalog.ResolveAvailableCode(normalized);
        for (int i = 1; i < _radioLanguageOption.ItemCount; i++)
        {
            if (string.Equals(_radioLanguageOption.GetItemMetadata(i).AsString(), resolved, StringComparison.Ordinal))
            {
                _radioLanguageOption.Selected = i;
                return;
            }
        }

        _radioLanguageOption.Selected = 0;
    }

    private void RunLanguageSelfTest(string spec)
    {
        string[] parts = spec.Split(':');
        string requestedLang = parts[0];
        string requestedRadio = parts.Length > 1 ? parts[1] : RadioCommsLanguageResolver.FollowUiToken;

        string resolvedLang = LocalizationService.Catalog.ResolveAvailableCode(requestedLang);
        int langIdx = 0;
        for (int i = 0; i < _languageOption.ItemCount; i++)
        {
            if (string.Equals(_languageOption.GetItemMetadata(i).AsString(), resolvedLang, StringComparison.Ordinal))
            {
                langIdx = i;
                break;
            }
        }

        _languageOption.Select(langIdx);
        _languageOption.EmitSignal(OptionButton.SignalName.ItemSelected, langIdx);

        string normRadio = RadioCommsLanguageResolver.NormalizeSetting(requestedRadio);
        int radioIdx = 0;
        if (!string.Equals(normRadio, RadioCommsLanguageResolver.FollowUiToken, StringComparison.Ordinal))
        {
            string resolvedRadio = LocalizationService.Catalog.ResolveAvailableCode(normRadio);
            for (int i = 1; i < _radioLanguageOption.ItemCount; i++)
            {
                if (string.Equals(_radioLanguageOption.GetItemMetadata(i).AsString(), resolvedRadio, StringComparison.Ordinal))
                {
                    radioIdx = i;
                    break;
                }
            }
        }

        _radioLanguageOption.Select(radioIdx);
        _radioLanguageOption.EmitSignal(OptionButton.SignalName.ItemSelected, radioIdx);

        // Reload from persisted user://settings.cfg to prove round-trip persistence.
        GameSettings.Load();
        LocalizationService.ApplyFromSettings();
        string expectedRadio = RadioCommsLanguageResolver.ResolveEffectiveLocale(
            LocalizationService.Catalog, resolvedLang, normRadio);
        string actualEffectiveRadio = LocalizationService.EffectiveRadioLanguage;
        string title = LocalizationService.Tr("settings.title");
        string atcLine = RadioCommsService.FormatPreview(RadioMessageId.TowerClearedTakeoff, "Spitfire 1", "09", "270/8");

        bool ok = string.Equals(GameSettings.Language, resolvedLang, StringComparison.Ordinal)
            && string.Equals(actualEffectiveRadio, expectedRadio, StringComparison.Ordinal)
            && !string.Equals(title, "settings.title", StringComparison.Ordinal)
            && !string.Equals(atcLine, "atc.tower.cleared_takeoff", StringComparison.Ordinal);

        GD.Print($"[lang-selftest] {(ok ? "PASS" : "FAIL")} lang={GameSettings.Language} radio={GameSettings.RadioLanguage} effective_radio={actualEffectiveRadio} title={title} atc={atcLine}");
        GetTree().Quit(ok ? 0 : 1);
    }

    private void RunSinglePlayerSettingsSelfTest()
    {
        ShowSinglePlayer();

        void PickByMeta(OptionButton opt, string meta)
        {
            for (int i = 0; i < opt.ItemCount; i++)
            {
                if (!opt.IsItemSeparator(i) && string.Equals(opt.GetItemMetadata(i).AsString(), meta, StringComparison.Ordinal))
                {
                    opt.Select(i);
                    opt.EmitSignal(OptionButton.SignalName.ItemSelected, i);
                    return;
                }
            }
        }

        // Exercise Era switching (WW1 -> WW2) and nested Aircraft Setup dialog selection.
        PickByMeta(_singleEraOption, "ww1");
        bool ww1Selected = _selectedEra == AircraftEra.Ww1
            && AircraftFactionResolver.IsWw1Aircraft(GameSettings.PlayerAircraft);
        PickByMeta(_singleEraOption, "ww2");
        ShowSinglePlayerAircraft();
        for (int i = 0; i < _aircraftDialogList.ItemCount; i++)
        {
            if (string.Equals(_aircraftDialogList.GetItemMetadata(i).AsString(), "p51d-25", StringComparison.Ordinal))
            {
                _aircraftDialogList.Select(i);
                _aircraftDialogList.EmitSignal(ItemList.SignalName.ItemSelected, i);
                break;
            }
        }

        if (_singleLoadoutOption.ItemCount > 1)
        {
            _singleLoadoutOption.Select(1);
            _singleLoadoutOption.EmitSignal(OptionButton.SignalName.ItemSelected, 1);
        }

        Back();

        string targetTheatre = TheatreCatalog.IsInstalled(TheatreCatalog.EuropeId)
            ? TheatreCatalog.EuropeId
            : TheatreCatalog.DefaultId;
        PickByMeta(_singleTheatreOption, targetTheatre);

        ShowSinglePlayerWeather();
        for (int i = 0; i < _singleMonthOption.ItemCount; i++)
        {
            if (_singleMonthOption.GetItemMetadata(i).AsInt32() == 10)
            {
                _singleMonthOption.Select(i);
                _singleMonthOption.EmitSignal(OptionButton.SignalName.ItemSelected, i);
                break;
            }
        }

        // Pick a predefined fixed preset (for October) and exercise semi-dynamic generation + seed reroll.
        int weatherPick = 0;
        for (int i = 1; i < _singleWeatherOption.ItemCount; i++)
        {
            if (_singleWeatherOption.IsItemSeparator(i))
            {
                continue;
            }

            string meta = _singleWeatherOption.GetItemMetadata(i).AsString();
            if (!WeatherCode.IsCode(meta))
            {
                weatherPick = i;
                break;
            }
        }

        _singleWeatherOption.Select(weatherPick);
        _singleWeatherOption.EmitSignal(OptionButton.SignalName.ItemSelected, weatherPick);
        _semiDynamicCheck.ButtonPressed = true;
        _newWeatherButton.EmitSignal(BaseButton.SignalName.Pressed);
        _changingWeatherCheck.ButtonPressed = false;
        _singleWeatherMapPreview.SetLayer(WeatherMapLayer.Clouds, notify: true);
        _singleTimeSpin.Value = 17.5;
        Back();

        PickByMeta(_singleScenarioOption, "fighter-sweep");
        bool scenarioDefaultsApplied = _selectedBandits == 2 && _selectedAllies == 1
            && Math.Abs(_selectedStartAltitudeM - 1500.0) < 0.5;

        _singleBanditsSpin.Value = 5;
        _singleAlliesSpin.Value = 3;
        _singleAltitudeSpin.Value = 3500;
        PickByMeta(_singleDateOption, "1944-06-20");

        if (TheatreCatalog.IsInstalled(TheatreCatalog.EuropeId))
        {
            SelectStartLocationInLists("raf-biggin-hill");
        }

        AircraftEra expEra = _selectedEra;
        string expAircraft = GameSettings.PlayerAircraft;
        string expLoadout = GameSettings.PlayerLoadout;
        string expTheatre = GameSettings.Theatre;
        int expMonth = _selectedWeatherMonth;
        string expWeather = _selectedWeather;
        ulong expSeed = _weatherSeed;
        bool expChanging = !_weatherConstant;
        bool expSemiDynamic = _presetSemiDynamic;
        WeatherMapLayer expLayer = _singleWeatherMapPreview.ActiveLayer;
        double expTime = _selectedTimeOfDayHours;
        string expScenario = _selectedScenarioId;
        int expBandits = _selectedBandits;
        int expAllies = _selectedAllies;
        double expAlt = _selectedStartAltitudeM;
        string expDate = _selectedMissionDate?.ToIsoString() ?? "";
        string expStart = _selectedStartId;

        GameSettings.Load();
        bool ok = ww1Selected
            && scenarioDefaultsApplied
            && PresetWeatherCode.IsCode(expWeather)
            && GameSettings.SingleEra == expEra
            && GameSettings.PlayerAircraft == expAircraft
            && GameSettings.PlayerLoadout == expLoadout
            && GameSettings.Theatre == expTheatre
            && GameSettings.WeatherMonth == expMonth
            && GameSettings.SingleWeather == expWeather
            && GameSettings.SingleWeatherSeed == expSeed
            && GameSettings.SingleWeatherChanging == expChanging
            && GameSettings.SingleWeatherSemiDynamic == expSemiDynamic
            && GameSettings.SingleWeatherMapLayer == expLayer
            && Math.Abs(GameSettings.SingleTimeOfDayHours - expTime) < 0.01
            && GameSettings.SingleScenario == expScenario
            && GameSettings.SingleBandits == expBandits
            && GameSettings.SingleAllies == expAllies
            && Math.Abs(GameSettings.SingleStartAltitudeMeters - expAlt) < 0.5
            && GameSettings.SingleMissionDate == expDate
            && GameSettings.StartLocation == expStart;

        GD.Print(FormattableString.Invariant(
            $"[single-settings-selftest] {(ok ? "PASS" : "FAIL")} era={GameSettings.SingleEra} aircraft={GameSettings.PlayerAircraft} loadout={GameSettings.PlayerLoadout} theatre={GameSettings.Theatre} month={GameSettings.WeatherMonth} weather={GameSettings.SingleWeather} seed={GameSettings.SingleWeatherSeed} changing={GameSettings.SingleWeatherChanging} semi_dyn={GameSettings.SingleWeatherSemiDynamic} layer={GameSettings.SingleWeatherMapLayer} time={GameSettings.SingleTimeOfDayHours:F1} scenario={GameSettings.SingleScenario} bandits={GameSettings.SingleBandits} allies={GameSettings.SingleAllies} alt={GameSettings.SingleStartAltitudeMeters:F0} date={GameSettings.SingleMissionDate} start={GameSettings.StartLocation}"));
        GetTree().Quit(ok ? 0 : 1);
    }

    private void RunSinglePlayerSettingsVerify()
    {
        ShowSinglePlayer();
        AircraftEra uiEra = SinglePlayerMissionSettingsModel.ParseEraSetting(
            _singleEraOption.GetItemMetadata(_singleEraOption.Selected).AsString());
        ShowSinglePlayerAircraft();
        int[] selectedAircraftItems = _aircraftDialogList.GetSelectedItems();
        string uiAircraft = selectedAircraftItems.Length > 0
            ? _aircraftDialogList.GetItemMetadata(selectedAircraftItems[0]).AsString()
            : "";
        string uiLoadout = _singleLoadoutOption.Selected == 0
            ? ""
            : _singleLoadoutOption.GetItemMetadata(_singleLoadoutOption.Selected).AsString();
        Back();

        string uiTheatre = _singleTheatreOption.GetItemMetadata(_singleTheatreOption.Selected).AsString();
        ShowSinglePlayerWeather();
        int uiMonth = _singleMonthOption.GetItemMetadata(_singleMonthOption.Selected).AsInt32();
        string uiWeatherMeta = _singleWeatherOption.GetItemMetadata(_singleWeatherOption.Selected).AsString();
        string expectedWeatherMeta = WeatherCode.TryParse(GameSettings.SingleWeather, out WeatherCode savedCode)
            ? WeatherCode.Prefix + savedCode.Situation
            : PresetWeatherCode.TryParse(GameSettings.SingleWeather, out PresetWeatherCode savedPresetCode)
                ? savedPresetCode.PresetId
                : GameSettings.SingleWeather;
        bool uiChanging = _changingWeatherCheck.ButtonPressed;
        bool uiSemiDynamic = _semiDynamicCheck.ButtonPressed;
        WeatherMapLayer uiLayer = _singleWeatherMapPreview.ActiveLayer;
        double uiTime = _singleTimeSpin.Value;
        double expectedUiTime = _selectedTimeReference == TimeReferenceMode.Utc
            ? TimeOfDayModel.RoundHalfHour(GameSettings.SingleTimeOfDayHours)
            : TimeOfDayModel.RoundHalfHour(
                TimeOfDayModel.UtcToLocalHours(
                    GameSettings.SingleTimeOfDayHours,
                    TimeOfDayModel.LocalTimeOffsetHours(SituationPlace().LonDeg)));
        Back();

        string uiScenario = _singleScenarioOption.GetItemMetadata(_singleScenarioOption.Selected).AsString();
        int uiBandits = (int)Math.Round(_singleBanditsSpin.Value);
        int uiAllies = (int)Math.Round(_singleAlliesSpin.Value);
        double uiAlt = _singleAltitudeSpin.Value;
        string uiDate = _singleDateOption.GetItemMetadata(_singleDateOption.Selected).AsString();

        bool ok = uiEra == GameSettings.SingleEra
            && uiAircraft == GameSettings.PlayerAircraft
            && uiLoadout == GameSettings.PlayerLoadout
            && uiTheatre == GameSettings.Theatre
            && uiMonth == GameSettings.WeatherMonth
            && uiWeatherMeta == expectedWeatherMeta
            && _selectedWeather == GameSettings.SingleWeather
            && (GameSettings.SingleWeatherSeed == 0UL || _weatherSeed == GameSettings.SingleWeatherSeed)
            && uiChanging == GameSettings.SingleWeatherChanging
            && uiSemiDynamic == (WeatherCode.IsCode(GameSettings.SingleWeather) || GameSettings.SingleWeatherSemiDynamic)
            && uiLayer == GameSettings.SingleWeatherMapLayer
            && Math.Abs(uiTime - expectedUiTime) < 0.01
            && uiScenario == GameSettings.SingleScenario
            && uiBandits == GameSettings.SingleBandits
            && uiAllies == GameSettings.SingleAllies
            && Math.Abs(uiAlt - GameSettings.SingleStartAltitudeMeters) < 0.5
            && uiDate == GameSettings.SingleMissionDate
            && _selectedStartId == GameSettings.StartLocation;

        GD.Print(FormattableString.Invariant(
            $"[single-settings-verify] {(ok ? "PASS" : "FAIL")} era={uiEra} aircraft={uiAircraft} loadout={uiLoadout} theatre={uiTheatre} month={uiMonth} weather={_selectedWeather} seed={_weatherSeed} changing={uiChanging} semi_dyn={uiSemiDynamic} layer={uiLayer} time={uiTime:F1} scenario={uiScenario} bandits={uiBandits} allies={uiAllies} alt={uiAlt:F0} date={uiDate} start={_selectedStartId}"));
        GetTree().Quit(ok ? 0 : 1);
    }

    private void OnLanguageChanged()
    {
        ApplyLocalizedTexts();
    }

    private void ApplyLocalizedTexts()
    {
        _syncingSettings = true;
        try
        {
            if (_mainTitleLabel is not null) _mainTitleLabel.Text = LocalizationService.Tr("menu.title");
            if (_mainSubtitleLabel is not null) _mainSubtitleLabel.Text = LocalizationService.Tr("menu.subtitle");
            if (_mainSingleSectionLabel is not null) _mainSingleSectionLabel.Text = LocalizationService.Tr("menu.section_single_player");
            if (_mainOnlineSectionLabel is not null) _mainOnlineSectionLabel.Text = LocalizationService.Tr("menu.section_online");
            if (_mainSingleButton is not null) _mainSingleButton.Text = LocalizationService.Tr("menu.single_player");
            if (_mainMissionsButton is not null) _mainMissionsButton.Text = LocalizationService.Tr("menu.missions");
            if (_mainDuelButton is not null) _mainDuelButton.Text = LocalizationService.Tr("menu.duel");
            if (_mainOnlineButton is not null) _mainOnlineButton.Text = LocalizationService.Tr("menu.online");
            if (_mainGalleryButton is not null) _mainGalleryButton.Text = LocalizationService.Tr("menu.aircraft_gallery");
            if (_mainSettingsButton is not null) _mainSettingsButton.Text = LocalizationService.Tr("menu.settings");
            if (_mainQuitButton is not null) _mainQuitButton.Text = LocalizationService.Tr("menu.quit");
            ApplyOnlineLocalizedTexts();
            ApplyLiveryLocalizedTexts();

            if (_singleTitleLabel is not null) _singleTitleLabel.Text = LocalizationService.Tr("single.title");
            if (_singleEraLabel is not null) _singleEraLabel.Text = LocalizationService.Tr("single.era");
            PopulateEraOptionControl(_singleEraOption);
            PopulateEraOptionControl(_aircraftDialogEraOption);
            SyncEraPickers();
            if (_singleAircraftCardTitle is not null) _singleAircraftCardTitle.Text = LocalizationService.Tr("single.aircraft");
            if (_singleAircraftSetupButton is not null) _singleAircraftSetupButton.Text = LocalizationService.Tr("single.setup_aircraft");
            if (_singleWeatherCardTitle is not null) _singleWeatherCardTitle.Text = LocalizationService.Tr("single.weather");
            if (_singleWeatherSetupButton is not null) _singleWeatherSetupButton.Text = LocalizationService.Tr("single.setup_weather");
            if (_singleLoadoutLabel is not null) _singleLoadoutLabel.Text = LocalizationService.Tr("single.loadout");
            if (_singleTheatreLabel is not null) _singleTheatreLabel.Text = LocalizationService.Tr("settings.theatre");
            if (_singleMonthLabel is not null) _singleMonthLabel.Text = LocalizationService.Tr("single.weather_month");
            if (_singleWeatherLabel is not null) _singleWeatherLabel.Text = LocalizationService.Tr("single.weather");
            LocalizeSituationControls();
            if (_singleWeatherMapHeader is not null) _singleWeatherMapHeader.Text = LocalizationService.Tr("weather.map.header");
            _singleWeatherMapPreview?.ApplyLocalizedTexts();
            ApplySingleWeatherDialogLocalizedTexts();
            ApplySingleAircraftDialogLocalizedTexts();
            if (_singleTimeLabel is not null) _singleTimeLabel.Text = LocalizationService.Tr("single.time_of_day");
            if (_singleTimeLocalButton is not null) _singleTimeLocalButton.Text = LocalizationService.Tr("single.time_mode.local");
            if (_singleTimeUtcButton is not null) _singleTimeUtcButton.Text = LocalizationService.Tr("single.time_mode.utc");
            if (_singleTimeOption is not null)
            {
                PopulateSingleTimeOptions();
                SyncSingleTimePicker();
            }
            if (_singleConditionsLabel is not null) _singleConditionsLabel.Text = LocalizationService.Tr("single.conditions");
            if (_singleScenarioLabel is not null) _singleScenarioLabel.Text = LocalizationService.Tr("single.scenario");
            if (_singleScenarioOption is not null) PopulateSingleScenarioOptions();
            if (_singleAlternativeLabel is not null) _singleAlternativeLabel.Text = LocalizationService.Tr("single.alternative");
            if (_singleAlternativeOption is not null) SyncSingleScenarioPickers();
            if (_singleBanditsLabel is not null) _singleBanditsLabel.Text = LocalizationService.Tr("single.bandits");
            if (_singleAlliesLabel is not null) _singleAlliesLabel.Text = LocalizationService.Tr("single.allies");
            if (_singleAltitudeLabel is not null) _singleAltitudeLabel.Text = LocalizationService.Tr("single.start_altitude");
            if (_singleAltitudeOption is not null)
            {
                PopulateSingleAltitudeOptions();
                SyncSingleAltitudePicker();
            }
            if (_singleSearch is not null) _singleSearch.PlaceholderText = LocalizationService.Tr("single.search_placeholder");
            if (_singleSearchClear is not null) _singleSearchClear.Text = LocalizationService.Tr("single.search_clear");
            if (_singleCountryHeader is not null) _singleCountryHeader.Text = LocalizationService.Tr("single.countries");
            if (_singleBackButton is not null) _singleBackButton.Text = LocalizationService.Tr("menu.back");
            if (_singleSettingsButton is not null) _singleSettingsButton.Text = LocalizationService.Tr("single.settings_theatre");
            if (_singleMissionsButton is not null) _singleMissionsButton.Text = LocalizationService.Tr("single.missions_builder");
            if (_singleMapEditorButton is not null) _singleMapEditorButton.Text = LocalizationService.Tr("single.map_editor");

            if (_missionsTitleLabel is not null) _missionsTitleLabel.Text = LocalizationService.Tr("missions.builder_title");
            if (_missionsQuickLabel is not null) _missionsQuickLabel.Text = LocalizationService.Tr("missions.quick_sortie");
            if (_missionsQuickStrikeButton is not null) _missionsQuickStrikeButton.Text = LocalizationService.Tr("missions.quick_strike");
            if (_missionsQuickHuntButton is not null) _missionsQuickHuntButton.Text = LocalizationService.Tr("missions.quick_hunt");
            if (_missionsQuickBombersButton is not null) _missionsQuickBombersButton.Text = LocalizationService.Tr("missions.quick_bombers");
            if (_missionsListHeader is not null) _missionsListHeader.Text = LocalizationService.Tr("missions.list_header");
            if (_missionNewButton is not null) _missionNewButton.Text = LocalizationService.Tr("missions.new_custom");
            if (_missionEditButton is not null) _missionEditButton.Text = LocalizationService.Tr("missions.edit_clone");
            if (_missionDeleteButton is not null) _missionDeleteButton.Text = LocalizationService.Tr("missions.delete_custom");
            if (_missionEditorHeader is not null) _missionEditorHeader.Text = LocalizationService.Tr("missions.editor_header");
            for (int i = 0; i < _missionEditorFieldLabels.Count; i++)
            {
                _missionEditorFieldLabels[i].Label.Text = LocalizationService.Tr(_missionEditorFieldLabels[i].Key);
            }
            PopulateMissionEditorTheatreOptions();
            RefreshMissionEditorWeatherOptions();
            if (_missionObjLabel is not null) _missionObjLabel.Text = LocalizationService.Tr("missions.editor.objectives");
            if (_missionObjAirCombat is not null) _missionObjAirCombat.Text = LocalizationService.Tr("missions.obj.air_combat");
            if (_missionObjStrikeDump is not null) _missionObjStrikeDump.Text = LocalizationService.Tr("missions.obj.strike_dump");
            if (_missionObjInterceptBombers is not null) _missionObjInterceptBombers.Text = LocalizationService.Tr("missions.obj.intercept_bombers");
            if (_missionObjReturnToBase is not null) _missionObjReturnToBase.Text = LocalizationService.Tr("missions.obj.return_to_base");
            if (_missionBriefLabel is not null) _missionBriefLabel.Text = LocalizationService.Tr("missions.editor.briefing");
            if (_missionEditBriefing is not null) _missionEditBriefing.PlaceholderText = LocalizationService.Tr("missions.editor.briefing_placeholder");
            if (_missionSaveButton is not null) _missionSaveButton.Text = LocalizationService.Tr("missions.editor.save");
            if (_missionCancelButton is not null) _missionCancelButton.Text = LocalizationService.Tr("missions.editor.cancel");
            if (_missionsBackButton is not null) _missionsBackButton.Text = LocalizationService.Tr("menu.back");

            if (_settingsTitleLabel is not null) _settingsTitleLabel.Text = LocalizationService.Tr("settings.title");
            if (_settingsVolLabel is not null) _settingsVolLabel.Text = LocalizationService.Tr("settings.master_volume");
            if (_settingsHudScaleLabel is not null) _settingsHudScaleLabel.Text = LocalizationService.Tr("settings.hud_scale");
            if (_fullscreenCheck is not null) _fullscreenCheck.Text = LocalizationService.Tr("settings.fullscreen");
            if (_invertPitchCheck is not null) _invertPitchCheck.Text = LocalizationService.Tr("settings.invert_pitch");
            if (_settingsQualityLabel is not null) _settingsQualityLabel.Text = LocalizationService.Tr("settings.graphics_quality");
            PopulateGraphicsQualityOptions();
            if (_settingsAntiAliasingLabel is not null) _settingsAntiAliasingLabel.Text = LocalizationService.Tr("settings.anti_aliasing");
            PopulateAntiAliasingOptions();
            if (_settingsAircraftVisibilityLabel is not null) _settingsAircraftVisibilityLabel.Text = LocalizationService.Tr("settings.aircraft_visibility");
            PopulateAircraftVisibilityOptions();
            if (_settingsVsyncLabel is not null) _settingsVsyncLabel.Text = LocalizationService.Tr("settings.vsync");
            PopulateVsyncOptions();
            if (_settingsFrameRateCapLabel is not null) _settingsFrameRateCapLabel.Text = LocalizationService.Tr("settings.frame_rate_cap");
            PopulateFrameRateCapOptions();
            if (_settingsFovModeLabel is not null) _settingsFovModeLabel.Text = LocalizationService.Tr("settings.cockpit_fov_control");
            if (_cockpitFovModeOption is not null) PopulateCockpitFovModeOptions(_cockpitFovModeOption);
            if (_headTrackingEnabledCheck is not null) _headTrackingEnabledCheck.Text = LocalizationService.Tr("settings.head_tracking_enabled");
            if (_headTrackingPortLabel is not null) _headTrackingPortLabel.Text = LocalizationService.Tr("settings.head_tracking_port");
            if (_headTracking6DofCheck is not null) _headTracking6DofCheck.Text = LocalizationService.Tr("settings.head_tracking_6dof");
            if (_cockpitCameraShakeCheck is not null) _cockpitCameraShakeCheck.Text = LocalizationService.Tr("settings.cockpit_camera_shake");
            if (_icingCheck is not null) _icingCheck.Text = LocalizationService.Tr("settings.icing");
            if (_reduceFlashesCheck is not null) _reduceFlashesCheck.Text = LocalizationService.Tr("settings.reduce_flashes");
            if (_armoredGlassRefractionCheck is not null) _armoredGlassRefractionCheck.Text = LocalizationService.Tr("settings.armored_glass_refraction");
            if (_settingsAircraftLabel is not null) _settingsAircraftLabel.Text = LocalizationService.Tr("settings.player_aircraft");
            if (_settingsLoadoutLabel is not null) _settingsLoadoutLabel.Text = LocalizationService.Tr("settings.loadout");
            if (_settingsTheatreLabel is not null) _settingsTheatreLabel.Text = LocalizationService.Tr("settings.theatre");
            PopulateTheatreOptions();
            if (_settingsAccessHeader is not null) _settingsAccessHeader.Text = LocalizationService.Tr("settings.accessibility_section");
            if (_settingsCvLabel is not null) _settingsCvLabel.Text = LocalizationService.Tr("settings.color_vision_mode");
            PopulateColorVisionOptions();
            if (_settingsTsLabel is not null) _settingsTsLabel.Text = LocalizationService.Tr("settings.ui_text_scale");
            if (_highContrastCheck is not null) _highContrastCheck.Text = LocalizationService.Tr("settings.hud_high_contrast");
            if (_visualCaptionsCheck is not null) _visualCaptionsCheck.Text = LocalizationService.Tr("settings.visual_captions");
            if (_settingsLanguageLabel is not null) _settingsLanguageLabel.Text = LocalizationService.Tr("settings.language");
            SelectLanguageOption(LocalizationService.CurrentLanguage);
            if (_settingsRadioLanguageLabel is not null) _settingsRadioLanguageLabel.Text = LocalizationService.Tr("settings.radio_language");
            PopulateRadioLanguageOptions();
            if (_settingsTrafficDensityLabel is not null) _settingsTrafficDensityLabel.Text = LocalizationService.Tr("settings.traffic_density");
            PopulateTrafficDensityOptions();
            if (_settingsDiagHeader is not null) _settingsDiagHeader.Text = LocalizationService.Tr("settings.diagnostics_section");
            if (_crashReportingCheck is not null) _crashReportingCheck.Text = LocalizationService.Tr("settings.crash_reporting");
            if (_autoUpdateCheck is not null) _autoUpdateCheck.Text = LocalizationService.Tr("settings.auto_update_check");
            if (_exportDiagnosticButton is not null) _exportDiagnosticButton.Text = LocalizationService.Tr("settings.export_diagnostic_bundle");
            if (_settingsHotasButton is not null) _settingsHotasButton.Text = LocalizationService.Tr("settings.hotas");
            if (_settingsKeysButton is not null) _settingsKeysButton.Text = LocalizationService.Tr("settings.key_bindings");
            if (_settingsBackButton is not null) _settingsBackButton.Text = LocalizationService.Tr("menu.back");

            if (_keysTitleLabel is not null) _keysTitleLabel.Text = LocalizationService.Tr("settings.keys_title");
            if (_keysColActionLabel is not null) _keysColActionLabel.Text = LocalizationService.Tr("settings.keys.col_action");
            if (_keysColKeyboardLabel is not null) _keysColKeyboardLabel.Text = LocalizationService.Tr("settings.keys.col_keyboard");
            if (_keysColJoystickLabel is not null) _keysColJoystickLabel.Text = LocalizationService.Tr("settings.keys.col_joystick");
            if (_keysCaptureClearButton is not null) _keysCaptureClearButton.Text = LocalizationService.Tr("settings.keys.clear_binding");
            for (int i = 0; i < _keyJoyClearButtons.Count; i++)
            {
                _keyJoyClearButtons[i].Text = LocalizationService.Tr("settings.hotas.clear");
            }
            foreach ((FlightAction action, Label label) in _keyActionLabels)
            {
                label.Text = FlightInput.Label(action);
            }
            if (_keysResetButton is not null) _keysResetButton.Text = LocalizationService.Tr("settings.reset_defaults");
            if (_keysBackButton is not null) _keysBackButton.Text = LocalizationService.Tr("menu.back");
            if (_hotasCaptureClearButton is not null) _hotasCaptureClearButton.Text = LocalizationService.Tr("settings.keys.clear_binding");
            RefreshKeyBindings();

            if (_hotasTitleLabel is not null) _hotasTitleLabel.Text = LocalizationService.Tr("settings.hotas_title");
            if (_hotasRefreshButton is not null) _hotasRefreshButton.Text = LocalizationService.Tr("settings.hotas_refresh");
            if (_hotasDeadzoneLabel is not null) _hotasDeadzoneLabel.Text = LocalizationService.Tr("settings.hotas_deadzone");
            if (_hotasAxesLabel is not null) _hotasAxesLabel.Text = LocalizationService.Tr("settings.hotas_axes_section");
            if (_hotasButtonsLabel is not null) _hotasButtonsLabel.Text = LocalizationService.Tr("settings.hotas.buttons_section");
            foreach ((HotasAxis axis, Label label) in _hotasAxisLabels)
            {
                label.Text = HotasInput.AxisLabel(axis);
            }
            foreach ((HotasButton button, Label label) in _hotasButtonLabels)
            {
                label.Text = HotasInput.ButtonLabel(button);
            }
            foreach (CheckButton invertCheck in _hotasInvertChecks.Values)
            {
                invertCheck.Text = LocalizationService.Tr("settings.hotas.invert");
            }
            for (int i = 0; i < _hotasClearButtons.Count; i++)
            {
                _hotasClearButtons[i].Text = LocalizationService.Tr("settings.hotas.clear");
            }
            if (_hotasStatus is not null && _awaitingHotasAxis is null && _awaitingHotasButton is null && _calibratingAxis is null)
            {
                _hotasStatus.Text = LocalizationService.Tr("settings.hotas.hint");
            }
            if (_hotasResetButton is not null) _hotasResetButton.Text = LocalizationService.Tr("settings.hotas.reset");
            if (_hotasBackButton is not null) _hotasBackButton.Text = LocalizationService.Tr("menu.back");
        }
        finally
        {
            _syncingSettings = false;
        }

        SyncAircraftPickers();
        RefreshWeatherPresets();
        RefreshTheatreStatus();
        RefreshHotas();
        UpdateScanStatusLabel();
        PopulateSingleMissionDateOptions();
        if (_countryList is not null && _countryList.ItemCount > 0)
        {
            PopulateCountryList();
            OnSingleSearchChanged(_singleSearch?.Text ?? "");
        }
        else if (_singleFlyButton is not null)
        {
            UpdateLocationDetail(TheatreCatalog.FindStartLocation(_selectedStartId));
        }
        if (_missionList is not null && _missionEntries.Count > 0)
        {
            RefreshMissionsOverlay();
        }
        RefreshSinglePlayerSummary();
    }

    private void NavigateTo(LauncherScreen screen)
    {
        LauncherScreen previous = _navigation.Current;
        _navigation.Navigate(screen);
        ApplyScreen(previous, returning: false);
    }

    private void Back()
    {
        LauncherScreen previous = _navigation.Current;
        if (!_navigation.Back())
        {
            return;
        }

        ApplyScreen(previous, returning: true);
    }

    private void ApplyScreen(LauncherScreen previous, bool returning)
    {
        HideSinglePlayer();
        HideSinglePlayerWeather();
        HideSinglePlayerAircraft();
        HideOnline();
        HideMissions();
        HideSettings();
        HideKeys();
        HideHotas();

        switch (_navigation.Current)
        {
            case LauncherScreen.MainMenu:
                RefreshWeatherPresets();
                Control mainTarget = previous switch
                {
                    LauncherScreen.SinglePlayer => _mainSingleButton,
                    LauncherScreen.Online => _mainOnlineButton,
                    LauncherScreen.Missions => _mainMissionsButton,
                    LauncherScreen.Settings => _mainSettingsButton,
                    _ => _mainSingleButton,
                };
                mainTarget.CallDeferred(Control.MethodName.GrabFocus);
                break;
            case LauncherScreen.SinglePlayer:
                RefreshWeatherPresets();
                RefreshSinglePlayerSummary();
                _singleOverlay.Visible = true;
                Control spTarget = returning && previous == LauncherScreen.SinglePlayerWeather
                    ? _singleWeatherSetupButton
                    : returning && previous == LauncherScreen.SinglePlayerAircraft
                        ? _singleAircraftSetupButton
                        : returning && previous == LauncherScreen.Settings
                            ? _singleSettingsButton
                            : _countryList;
                if (ReadOption("--launcher-shot") is null)
                {
                    spTarget.CallDeferred(Control.MethodName.GrabFocus);
                }
                break;
            case LauncherScreen.SinglePlayerWeather:
                RefreshWeatherPresets();
                UpdateWeatherDialogLocationBanner();
                _singleWeatherOverlay.Visible = true;
                if (ReadOption("--launcher-shot") is null)
                {
                    _singleWeatherOption.CallDeferred(Control.MethodName.GrabFocus);
                }
                break;
            case LauncherScreen.SinglePlayerAircraft:
                SyncEraPickers();
                SyncAircraftPickers();
                PopulateAircraftDialogList();
                _singleAircraftOverlay.Visible = true;
                _aircraftPreviewViewport?.SetPreviewActive(true);
                RefreshAircraftDialogDetails(reloadPreview: true);
                if (ReadOption("--launcher-shot") is null)
                {
                    _aircraftDialogList.CallDeferred(Control.MethodName.GrabFocus);
                }
                break;
            case LauncherScreen.Online:
                SyncAircraftPickers();
                _onlineOverlay.Visible = true;
                Control onlineTarget = returning && previous == LauncherScreen.Settings
                    ? _onlineSettingsButton
                    : _address;
                if (ReadOption("--launcher-shot") is null)
                {
                    onlineTarget.CallDeferred(Control.MethodName.GrabFocus);
                }
                break;
            case LauncherScreen.Missions:
                _missionsOverlay.Visible = true;
                _missionFirstButton.CallDeferred(Control.MethodName.GrabFocus);
                break;
            case LauncherScreen.Settings:
                _settingsOverlay.Visible = true;
                Control settingsTarget = HasFlag("--launcher-focus-accessibility")
                    ? _colorVisionOption
                    : returning && previous == LauncherScreen.Keys
                        ? _settingsKeysButton
                        : returning && previous == LauncherScreen.Hotas
                            ? _settingsHotasButton
                            : _volumeSlider;
                settingsTarget.CallDeferred(Control.MethodName.GrabFocus);
                break;
            case LauncherScreen.Keys:
                _keysOverlay.Visible = true;
                _keysFirstButton?.CallDeferred(Control.MethodName.GrabFocus);
                break;
            case LauncherScreen.Hotas:
                _hotasOverlay.Visible = true;
                _hotasRefreshButton?.CallDeferred(Control.MethodName.GrabFocus);
                break;
        }
    }

    private void OnExportDiagnosticBundlePressed()
    {
        DiagnosticExportResult result = CrashReporterService.ExportDiagnosticBundle(
            reason: "launcher_settings_export",
            mode: "launcher");
        if (_diagnosticStatusLabel is null)
        {
            return;
        }

        _diagnosticStatusLabel.Text = result.Ok
            ? LocalizationService.Tr("settings.diagnostic_exported", System.IO.Path.GetFileName(result.JsonPath))
            : LocalizationService.Tr("settings.diagnostic_export_failed");
    }

    private void RefreshTheatreStatus()
    {
        if (_theatreStatus is null)
        {
            return;
        }

        bool installed = TheatreCatalog.IsInstalled(GameSettings.Theatre);
        _theatreStatus.Text = !installed
            ? LocalizationService.Tr("settings.theatre_status_missing")
            : TheatreCatalog.IsUniversalGlobe(GameSettings.Theatre)
                ? $"{LocalizedTheatreName(TheatreCatalog.EarthGlobeId)} — {TheatreCatalog.FormatUniversalGlobeCoverageSuffix()}"
                : GameSettings.Theatre == TheatreCatalog.EuropeId
                    ? (TheatreCatalog.IsInstalled(TheatreCatalog.LargeId)
                        ? LocalizationService.Tr("settings.theatre_status_europe_full")
                        : LocalizationService.Tr("settings.theatre_status_europe_base"))
                    : GameSettings.Theatre == TheatreCatalog.LargeId
                        ? LocalizationService.Tr("settings.theatre_status_regional")
                        : LocalizationService.Tr("settings.theatre_status_sample");
        _theatreStatus.AddThemeColorOverride(
            "font_color",
            installed
                ? new Color(0.62f, 0.85f, 0.58f)
                : new Color(0.92f, 0.76f, 0.45f));
    }

}
