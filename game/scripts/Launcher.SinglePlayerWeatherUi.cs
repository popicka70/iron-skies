using System;
using System.Globalization;
using Godot;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Control;
using IronSkies.Game.UI;
using IronSkies.Game.World;

namespace IronSkies.Game;

/// <summary>
/// Dedicated nested Weather Setup dialog opened from the Single Player setup screen
/// (spec 0184). Houses month, weather/situation selection, semi-dynamic/evolving/reroll
/// controls, time of day, local outlook description, the interactive Continental Weather Map,
/// and the vertical cloud-layer cross-section diagram.
/// </summary>
public sealed partial class Launcher : Control
{
    private Control _singleWeatherOverlay = null!;
    private PanelContainer _singleWeatherPanel = null!;
    private Label _weatherDialogTitleLabel = null!;
    private Label _weatherDialogLocationLabel = null!;
    private Label _weatherDialogModeLabel = null!;
    private Button _weatherDialogBackButton = null!;

    private void BuildSinglePlayerWeatherOverlay()
    {
        _singleWeatherOverlay = BuildOverlay();
        _singleWeatherPanel = (PanelContainer)_singleWeatherOverlay.GetChild(1);
        _singleWeatherPanel.OffsetLeft = -620.0f;
        _singleWeatherPanel.OffsetRight = 620.0f;
        _singleWeatherPanel.OffsetTop = -372.0f;
        _singleWeatherPanel.OffsetBottom = 382.0f;

        var content = (VBoxContainer)_singleWeatherPanel.GetChild(0);
        content.AddThemeConstantOverride("separation", 8);

        _weatherDialogTitleLabel = new Label
        {
            Text = LocalizationService.Tr("single.weather_dialog.title"),
            HorizontalAlignment = HorizontalAlignment.Center,
        };
        RegisterFontScale(_weatherDialogTitleLabel, 22);
        content.AddChild(_weatherDialogTitleLabel);

        _weatherDialogLocationLabel = new Label
        {
            Text = "",
            HorizontalAlignment = HorizontalAlignment.Center,
            AutowrapMode = TextServer.AutowrapMode.WordSmart,
        };
        RegisterFontScale(_weatherDialogLocationLabel, 12);
        _weatherDialogLocationLabel.AddThemeColorOverride("font_color", new Color(0.66f, 0.80f, 0.78f));
        content.AddChild(_weatherDialogLocationLabel);

        var bodySplit = new HBoxContainer
        {
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
            SizeFlagsVertical = SizeFlags.ExpandFill,
        };
        bodySplit.AddThemeConstantOverride("separation", 16);
        content.AddChild(bodySplit);

        // Left column: weather, month, situation/dynamic controls, time of day, and outlook summary.
        var leftColumn = new VBoxContainer
        {
            CustomMinimumSize = new Vector2(430.0f, 0.0f),
            SizeFlagsVertical = SizeFlags.ExpandFill,
        };
        leftColumn.AddThemeConstantOverride("separation", 10);
        bodySplit.AddChild(leftColumn);

        // Month
        var monthBox = new VBoxContainer();
        monthBox.AddThemeConstantOverride("separation", 3);
        leftColumn.AddChild(monthBox);
        _singleMonthLabel = new Label { Text = LocalizationService.Tr("single.weather_month") };
        RegisterFontScale(_singleMonthLabel, 12);
        _singleMonthLabel.AddThemeColorOverride("font_color", new Color(0.72f, 0.78f, 0.72f));
        monthBox.AddChild(_singleMonthLabel);
        _singleMonthOption = new OptionButton
        {
            CustomMinimumSize = new Vector2(0.0f, 32.0f),
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
        };
        RegisterFontScale(_singleMonthOption, 14);
        _singleMonthOption.ItemSelected += index =>
        {
            if (_syncingWeatherPickers)
            {
                return;
            }

            SelectWeatherMonth(_singleMonthOption.GetItemMetadata((int)index).AsInt32());
        };
        monthBox.AddChild(_singleMonthOption);

        // Weather / situation selector
        var weatherBox = new VBoxContainer();
        weatherBox.AddThemeConstantOverride("separation", 3);
        leftColumn.AddChild(weatherBox);
        _singleWeatherLabel = new Label { Text = LocalizationService.Tr("single.weather") };
        RegisterFontScale(_singleWeatherLabel, 12);
        _singleWeatherLabel.AddThemeColorOverride("font_color", new Color(0.72f, 0.78f, 0.72f));
        weatherBox.AddChild(_singleWeatherLabel);
        _singleWeatherOption = new OptionButton
        {
            CustomMinimumSize = new Vector2(0.0f, 32.0f),
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
            FitToLongestItem = false,
            ClipText = true,
            TextOverrunBehavior = TextServer.OverrunBehavior.TrimEllipsis,
        };
        RegisterFontScale(_singleWeatherOption, 14);
        _singleWeatherOption.ItemSelected += index =>
        {
            if (_syncingWeatherPickers || _syncingSinglePlayer)
            {
                return;
            }

            _selectedWeather = WithSeed(_singleWeatherOption.GetItemMetadata((int)index).AsString());
            LaunchConfig.Weather = _selectedWeather;
            SaveSinglePlayerSettings();
            RefreshSingleWeatherSummary();
            RefreshSinglePlayerSummary();
        };
        weatherBox.AddChild(_singleWeatherOption);

        // Situation / semi-dynamic / reroll / changing controls
        BuildSituationControls(leftColumn);

        // Time of day (Local solar presets + Local/UTC reference toggle + dual readout)
        var timeBox = new VBoxContainer();
        timeBox.AddThemeConstantOverride("separation", 3);
        leftColumn.AddChild(timeBox);

        var timeHeaderRow = new HBoxContainer();
        timeHeaderRow.AddThemeConstantOverride("separation", 6);
        timeBox.AddChild(timeHeaderRow);

        _singleTimeLabel = new Label
        {
            Text = LocalizationService.Tr("single.time_of_day"),
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
        };
        RegisterFontScale(_singleTimeLabel, 12);
        _singleTimeLabel.AddThemeColorOverride("font_color", new Color(0.72f, 0.78f, 0.72f));
        timeHeaderRow.AddChild(_singleTimeLabel);

        _singleTimeLocalButton = new Button
        {
            Text = LocalizationService.Tr("single.time_mode.local"),
            ToggleMode = true,
            CustomMinimumSize = new Vector2(62.0f, 22.0f),
        };
        RegisterFontScale(_singleTimeLocalButton, 11);
        _singleTimeLocalButton.Pressed += () => SetSingleTimeReferenceMode(TimeReferenceMode.Local);
        timeHeaderRow.AddChild(_singleTimeLocalButton);

        _singleTimeUtcButton = new Button
        {
            Text = LocalizationService.Tr("single.time_mode.utc"),
            ToggleMode = true,
            CustomMinimumSize = new Vector2(54.0f, 22.0f),
        };
        RegisterFontScale(_singleTimeUtcButton, 11);
        _singleTimeUtcButton.Pressed += () => SetSingleTimeReferenceMode(TimeReferenceMode.Utc);
        timeHeaderRow.AddChild(_singleTimeUtcButton);

        var timeControlsRow = new HBoxContainer();
        timeControlsRow.AddThemeConstantOverride("separation", 8);
        timeBox.AddChild(timeControlsRow);
        _singleTimeOption = new OptionButton
        {
            CustomMinimumSize = new Vector2(0.0f, 32.0f),
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
        };
        RegisterFontScale(_singleTimeOption, 14);
        PopulateSingleTimeOptions();
        _singleTimeOption.ItemSelected += index =>
        {
            if (_syncingTimePicker || _syncingSinglePlayer)
            {
                return;
            }

            string presetId = _singleTimeOption.GetItemMetadata((int)index).AsString();
            if (!string.IsNullOrEmpty(presetId))
            {
                (double lat, double lon) = SituationPlace();
                _selectedTimePresetId = presetId;
                _selectedTimeOfDayHours = TimeOfDayModel.ResolvePresetUtcHours(
                    presetId, lat, lon, WeatherRequest.MiddleOf(SituationMonth));
                LaunchConfig.TimeOfDayUtcHours = _selectedTimeOfDayHours;
                SyncSingleTimePicker();
                SaveSinglePlayerSettings();
                RefreshSingleWeatherSummary();
                RefreshSinglePlayerSummary();
            }
        };
        timeControlsRow.AddChild(_singleTimeOption);

        _singleTimeSpin = new SpinBox
        {
            MinValue = 0.0,
            MaxValue = 23.5,
            Step = 0.5,
            Value = _selectedTimeOfDayHours,
            Suffix = "h",
            CustomMinimumSize = new Vector2(96.0f, 32.0f),
        };
        _singleTimeSpin.ValueChanged += value =>
        {
            if (_syncingTimePicker || _syncingSinglePlayer)
            {
                return;
            }

            (double lat, double lon) = SituationPlace();
            double offset = TimeOfDayModel.LocalTimeOffsetHours(lon);
            double chosen = TimeOfDayModel.WrapHours24(value);
            _selectedTimeOfDayHours = _selectedTimeReference == TimeReferenceMode.Utc
                ? chosen
                : TimeOfDayModel.LocalToUtcHours(chosen, offset);
            double localHours = TimeOfDayModel.UtcToLocalHours(_selectedTimeOfDayHours, offset);
            int matchIdx = TimeOfDayModel.FindLocalPresetIndex(
                localHours, lat, lon, WeatherRequest.MiddleOf(SituationMonth));
            _selectedTimePresetId = matchIdx >= 0 ? TimeOfDayModel.Presets[matchIdx].Id : "";
            LaunchConfig.TimeOfDayUtcHours = _selectedTimeOfDayHours;
            SyncSingleTimePicker();
            SaveSinglePlayerSettings();
            RefreshSingleWeatherSummary();
            RefreshSinglePlayerSummary();
        };
        timeControlsRow.AddChild(_singleTimeSpin);

        _singleTimeDualLabel = new Label
        {
            Text = "",
            HorizontalAlignment = HorizontalAlignment.Right,
        };
        RegisterFontScale(_singleTimeDualLabel, 11);
        _singleTimeDualLabel.AddThemeColorOverride("font_color", new Color(0.66f, 0.84f, 0.90f));
        timeBox.AddChild(_singleTimeDualLabel);
        SyncSingleTimePicker();

        // Conditions & local forecast card
        PanelContainer condCard = CreateSubCardPanel(12.0f, 10.0f);
        condCard.SizeFlagsVertical = SizeFlags.ExpandFill;
        leftColumn.AddChild(condCard);

        var condBox = new VBoxContainer();
        condBox.AddThemeConstantOverride("separation", 6);
        condCard.AddChild(condBox);

        _singleConditionsLabel = new Label { Text = LocalizationService.Tr("single.conditions") };
        RegisterFontScale(_singleConditionsLabel, 12);
        _singleConditionsLabel.AddThemeColorOverride("font_color", new Color(0.66f, 0.84f, 0.90f));
        condBox.AddChild(_singleConditionsLabel);

        _weatherDialogModeLabel = new Label
        {
            Text = "",
            AutowrapMode = TextServer.AutowrapMode.WordSmart,
        };
        RegisterFontScale(_weatherDialogModeLabel, 13);
        _weatherDialogModeLabel.AddThemeColorOverride("font_color", new Color(0.92f, 0.94f, 0.88f));
        condBox.AddChild(_weatherDialogModeLabel);

        _singleWeatherSummary = new Label
        {
            Text = "",
            SizeFlagsVertical = SizeFlags.ExpandFill,
            AutowrapMode = TextServer.AutowrapMode.WordSmart,
        };
        RegisterFontScale(_singleWeatherSummary, 13);
        _singleWeatherSummary.AddThemeColorOverride("font_color", new Color(0.76f, 0.86f, 0.78f));
        condBox.AddChild(_singleWeatherSummary);

        // Right column: spacious interactive continental weather map & vertical cloud-layer profile.
        var weatherMapPane = new VBoxContainer
        {
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
            SizeFlagsVertical = SizeFlags.ExpandFill,
        };
        weatherMapPane.AddThemeConstantOverride("separation", 5);
        bodySplit.AddChild(weatherMapPane);

        _singleWeatherMapHeader = new Label
        {
            Text = LocalizationService.Tr("weather.map.header"),
            HorizontalAlignment = HorizontalAlignment.Left,
        };
        RegisterFontScale(_singleWeatherMapHeader, 12);
        _singleWeatherMapHeader.AddThemeColorOverride("font_color", new Color(0.66f, 0.84f, 0.90f));
        weatherMapPane.AddChild(_singleWeatherMapHeader);

        _singleWeatherMapPreview = new WeatherMapPreview
        {
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
            SizeFlagsVertical = SizeFlags.ExpandFill,
        };
        _singleWeatherMapPreview.SetLayer(GameSettings.SingleWeatherMapLayer);
        _singleWeatherMapPreview.LayerChanged += _ => SaveSinglePlayerSettings();
        weatherMapPane.AddChild(_singleWeatherMapPreview);
        weatherMapPane.AddChild(_weatherLayers = new WeatherLayerDiagram());

        // Footer bar
        var actions = new HBoxContainer();
        actions.AddThemeConstantOverride("separation", 10);
        content.AddChild(actions);

        actions.AddChild(new Control { SizeFlagsHorizontal = SizeFlags.ExpandFill });

        _weatherDialogBackButton = new Button
        {
            Text = LocalizationService.Tr("single.weather_dialog.done"),
            CustomMinimumSize = new Vector2(180.0f, 36.0f),
        };
        RegisterFontScale(_weatherDialogBackButton, 15);
        _weatherDialogBackButton.Pressed += Back;
        actions.AddChild(_weatherDialogBackButton);

        WireSingleWeatherFocusChain();
    }

    private void WireSingleWeatherFocusChain()
    {
        UiAccessibility.WireVerticalChain(new Control[]
        {
            _singleMonthOption,
            _singleWeatherOption,
            _semiDynamicCheck,
            _singleTimeOption,
            _weatherDialogBackButton,
        }, wrap: true);

        UiAccessibility.WireHorizontalChain(new Control[] { _semiDynamicCheck, _newWeatherButton, _changingWeatherCheck });
        UiAccessibility.WireHorizontalChain(new Control[] { _singleTimeLocalButton, _singleTimeUtcButton });
        UiAccessibility.WireHorizontalChain(new Control[] { _singleTimeOption, _singleTimeSpin });

        _newWeatherButton.FocusNeighborTop = _singleWeatherOption.GetPath();
        _newWeatherButton.FocusNeighborBottom = _singleTimeOption.GetPath();
        _changingWeatherCheck.FocusNeighborTop = _singleWeatherOption.GetPath();
        _changingWeatherCheck.FocusNeighborBottom = _singleTimeSpin.GetPath();
        _singleTimeSpin.FocusNeighborTop = _changingWeatherCheck.GetPath();
        _singleTimeSpin.FocusNeighborBottom = _weatherDialogBackButton.GetPath();
    }

    private void ShowSinglePlayerWeather()
    {
        _syncingSinglePlayer = true;
        try
        {
            _singleWeatherMapPreview?.SetLayer(GameSettings.SingleWeatherMapLayer);
            _semiDynamicCheck?.SetPressedNoSignal(_presetSemiDynamic);
            _changingWeatherCheck?.SetPressedNoSignal(!_weatherConstant);
            RefreshWeatherPresets();
            PopulateSingleTimeOptions();
            SyncSingleTimePicker();
            UpdateWeatherDialogLocationBanner();
        }
        finally
        {
            _syncingSinglePlayer = false;
        }

        NavigateTo(LauncherScreen.SinglePlayerWeather);
    }

    private void HideSinglePlayerWeather()
    {
        if (_singleWeatherOverlay is not null)
        {
            _singleWeatherOverlay.Visible = false;
        }
    }

    private void UpdateWeatherDialogLocationBanner()
    {
        if (_weatherDialogLocationLabel is null)
        {
            return;
        }

        StartLocationEntry? entry = TheatreCatalog.FindStartLocation(_selectedStartId);
        if (entry is null)
        {
            _weatherDialogLocationLabel.Text = LocalizedTheatreName(GameSettings.Theatre);
            return;
        }

        string latDir = entry.Latitude >= 0.0 ? "N" : "S";
        string lonDir = entry.Longitude >= 0.0 ? "E" : "W";
        string place = string.Format(
            CultureInfo.InvariantCulture,
            "{0} ({1:F2}°{2}, {3:F2}°{4}) · {5}",
            entry.Label,
            Math.Abs(entry.Latitude),
            latDir,
            Math.Abs(entry.Longitude),
            lonDir,
            LocalizedTheatreName(GameSettings.Theatre));
        _weatherDialogLocationLabel.Text = LocalizationService.Tr("single.weather_dialog.location", place);
        if (_singleWeatherMapHeader is not null)
        {
            _singleWeatherMapHeader.Text = WeatherMapViewport.ForSpawn(entry.Latitude, entry.Longitude).IsEurope
                ? LocalizationService.Tr("weather.map.header")
                : $"WEATHER MAP · {entry.Label.ToUpperInvariant()}";
        }
        _singleWeatherMapPreview?.SetSpawnLocation(entry.Latitude, entry.Longitude, entry.Label);
    }

    private void SetSingleTimeReferenceMode(TimeReferenceMode mode)
    {
        if (_syncingTimePicker || _syncingSinglePlayer)
        {
            return;
        }

        _selectedTimeReference = mode;
        SyncSingleTimePicker();
        SaveSinglePlayerSettings();
        RefreshSingleWeatherSummary();
        RefreshSinglePlayerSummary();
    }

    private void RefreshWeatherCardAndDialogLabels(WeatherPreset preset, string outlookText)
    {
        string weatherName = LocalizedWeatherDisplayNameById(_selectedWeather);
        string monthName = LocalizedMonthName(_selectedWeatherMonth);
        string timeLabel = FormatMissionTimeSummary();
        bool isGenerated = WeatherCode.IsCode(_selectedWeather) || PresetWeatherCode.IsCode(_selectedWeather);
        string modeText = !isGenerated
            ? LocalizationService.Tr("single.weather_dialog.mode_preset")
            : (_weatherConstant
                ? LocalizationService.Tr("single.weather_dialog.mode_static_seed")
                : LocalizationService.Tr("single.weather_dialog.mode_dynamic"));

        if (_weatherDialogModeLabel is not null)
        {
            _weatherDialogModeLabel.Text = $"{weatherName} · {monthName} · {timeLabel} · {modeText}";
        }

        if (_singleWeatherCardHeadline is not null)
        {
            _singleWeatherCardHeadline.Text = $"{weatherName} · {monthName} · {timeLabel}";
        }

        if (_singleWeatherCardDetail is not null)
        {
            _singleWeatherCardDetail.Text = string.IsNullOrWhiteSpace(outlookText)
                ? modeText
                : outlookText;
        }
    }

    private void ApplySingleWeatherDialogLocalizedTexts()
    {
        if (_weatherDialogTitleLabel is not null)
        {
            _weatherDialogTitleLabel.Text = LocalizationService.Tr("single.weather_dialog.title");
        }

        if (_weatherDialogBackButton is not null)
        {
            _weatherDialogBackButton.Text = LocalizationService.Tr("single.weather_dialog.done");
        }

        UpdateWeatherDialogLocationBanner();
    }
}
