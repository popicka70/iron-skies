using System;
using System.Collections.Generic;
using System.Globalization;
using System.Threading;
using System.Threading.Tasks;
using Godot;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Mission;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.World;
using IronSkies.Game.Net;
using IronSkies.Game.UI;
using IronSkies.Game.World;

namespace IronSkies.Game;

public sealed partial class Launcher : Control
{
    private void BuildSinglePlayerOverlay()
    {
        _singleOverlay = BuildOverlay();
        _singlePanel = (PanelContainer)_singleOverlay.GetChild(1);
        _singlePanel.OffsetLeft = -610.0f;
        _singlePanel.OffsetRight = 610.0f;
        _singlePanel.OffsetTop = -375.0f;
        _singlePanel.OffsetBottom = 385.0f;
        var content = (VBoxContainer)_singlePanel.GetChild(0);
        content.AddThemeConstantOverride("separation", 5);

        _singleTitleLabel = new Label
        {
            Text = LocalizationService.Tr("single.title"),
            HorizontalAlignment = HorizontalAlignment.Center,
        };
        _singleTitleLabel.AddThemeFontSizeOverride("font_size", 22);
        content.AddChild(_singleTitleLabel);

        // Aircraft + loadout pickers (same source & persistence path as Settings).
        BuildSinglePlayerAircraftAndTheatreRow(content);
        BuildLiveryRow(content, compact: false);

        // Month + Weather preset + Time-of-Day picker + condition summary.
        BuildSinglePlayerWeatherAndTimeRow(content);

        // Main body split: left = Scenario + Locations, right = Continental Weather Map (europe-1944 only).
        BuildSinglePlayerScenarioAndLocations(content);

        _singleStatus = new Label
        {
            Text = "",
            HorizontalAlignment = HorizontalAlignment.Center,
            AutowrapMode = TextServer.AutowrapMode.WordSmart,
        };
        _singleStatus.AddThemeFontSizeOverride("font_size", 12);
        _singleStatus.AddThemeColorOverride("font_color", new Color(0.62f, 0.72f, 0.64f));
        content.AddChild(_singleStatus);

        BuildSinglePlayerActionButtons(content);
        WireSinglePlayerFocusChain();

        SyncAircraftPickers();
    }

    private void BuildSinglePlayerAircraftAndTheatreRow(VBoxContainer content)
    {
        var aircraftRow = new HBoxContainer();
        aircraftRow.AddThemeConstantOverride("separation", 12);
        content.AddChild(aircraftRow);

        var aircraftBox = new VBoxContainer { SizeFlagsHorizontal = SizeFlags.ExpandFill };
        aircraftBox.AddThemeConstantOverride("separation", 2);
        aircraftRow.AddChild(aircraftBox);
        _singleAircraftLabel = new Label { Text = LocalizationService.Tr("single.aircraft") };
        _singleAircraftLabel.AddThemeFontSizeOverride("font_size", 12);
        _singleAircraftLabel.AddThemeColorOverride("font_color", new Color(0.72f, 0.78f, 0.72f));
        aircraftBox.AddChild(_singleAircraftLabel);
        _singleAircraftOption = new OptionButton
        {
            CustomMinimumSize = new Vector2(0.0f, 30.0f),
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
        };
        PopulateAircraftOption(_singleAircraftOption);
        _singleAircraftOption.ItemSelected += index =>
        {
            if (_syncingAircraftPickers)
            {
                return;
            }

            SelectPlayerAircraft(_singleAircraftOption.GetItemMetadata((int)index).AsString());
        };
        aircraftBox.AddChild(_singleAircraftOption);

        var loadoutBox = new VBoxContainer { SizeFlagsHorizontal = SizeFlags.ExpandFill };
        loadoutBox.AddThemeConstantOverride("separation", 2);
        aircraftRow.AddChild(loadoutBox);
        _singleLoadoutLabel = new Label { Text = LocalizationService.Tr("single.loadout") };
        _singleLoadoutLabel.AddThemeFontSizeOverride("font_size", 12);
        _singleLoadoutLabel.AddThemeColorOverride("font_color", new Color(0.72f, 0.78f, 0.72f));
        loadoutBox.AddChild(_singleLoadoutLabel);
        _singleLoadoutOption = new OptionButton
        {
            CustomMinimumSize = new Vector2(0.0f, 30.0f),
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
        };
        _singleLoadoutOption.ItemSelected += index =>
        {
            if (_syncingAircraftPickers)
            {
                return;
            }

            string loadout = index == 0
                ? ""
                : _singleLoadoutOption.GetItemMetadata((int)index).AsString();
            SelectPlayerLoadout(loadout);
        };
        loadoutBox.AddChild(_singleLoadoutOption);

        var theatreBox = new VBoxContainer { SizeFlagsHorizontal = SizeFlags.ExpandFill };
        theatreBox.AddThemeConstantOverride("separation", 2);
        aircraftRow.AddChild(theatreBox);
        _singleTheatreLabel = new Label { Text = LocalizationService.Tr("settings.theatre") };
        _singleTheatreLabel.AddThemeFontSizeOverride("font_size", 12);
        _singleTheatreLabel.AddThemeColorOverride("font_color", new Color(0.72f, 0.78f, 0.72f));
        theatreBox.AddChild(_singleTheatreLabel);
        _singleTheatreOption = new OptionButton
        {
            CustomMinimumSize = new Vector2(0.0f, 30.0f),
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
        };
        PopulateTheatreOptionControl(_singleTheatreOption);
        _singleTheatreOption.ItemSelected += index =>
        {
            if (_syncingSettings)
            {
                return;
            }

            SelectTheatre(_singleTheatreOption.GetItemMetadata((int)index).AsString());
        };
        theatreBox.AddChild(_singleTheatreOption);
    }

    private void BuildSinglePlayerWeatherAndTimeRow(VBoxContainer content)
    {

        // Month + Weather preset + Time-of-Day picker + condition summary.
        var weatherRow = new HBoxContainer();
        weatherRow.AddThemeConstantOverride("separation", 10);
        content.AddChild(weatherRow);

        var leftControls = new VBoxContainer();
        leftControls.AddThemeConstantOverride("separation", 3);
        weatherRow.AddChild(leftControls);

        var pickersRow = new HBoxContainer();
        pickersRow.AddThemeConstantOverride("separation", 10);
        leftControls.AddChild(pickersRow);

        var monthBox = new VBoxContainer { CustomMinimumSize = new Vector2(132.0f, 0.0f) };
        monthBox.AddThemeConstantOverride("separation", 2);
        pickersRow.AddChild(monthBox);
        _singleMonthLabel = new Label { Text = LocalizationService.Tr("single.weather_month") };
        _singleMonthLabel.AddThemeFontSizeOverride("font_size", 12);
        _singleMonthLabel.AddThemeColorOverride("font_color", new Color(0.72f, 0.78f, 0.72f));
        monthBox.AddChild(_singleMonthLabel);
        _singleMonthOption = new OptionButton
        {
            CustomMinimumSize = new Vector2(132.0f, 30.0f),
        };
        _singleMonthOption.ItemSelected += index =>
        {
            if (_syncingWeatherPickers)
            {
                return;
            }

            SelectWeatherMonth(_singleMonthOption.GetItemMetadata((int)index).AsInt32());
        };
        monthBox.AddChild(_singleMonthOption);

        var weatherBox = new VBoxContainer { CustomMinimumSize = new Vector2(272.0f, 0.0f) };
        weatherBox.AddThemeConstantOverride("separation", 2);
        pickersRow.AddChild(weatherBox);
        _singleWeatherLabel = new Label { Text = LocalizationService.Tr("single.weather") };
        _singleWeatherLabel.AddThemeFontSizeOverride("font_size", 12);
        _singleWeatherLabel.AddThemeColorOverride("font_color", new Color(0.72f, 0.78f, 0.72f));
        weatherBox.AddChild(_singleWeatherLabel);
        _singleWeatherOption = new OptionButton
        {
            CustomMinimumSize = new Vector2(272.0f, 30.0f),
        };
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

        var timeBox = new VBoxContainer { CustomMinimumSize = new Vector2(252.0f, 0.0f) };
        timeBox.AddThemeConstantOverride("separation", 2);
        pickersRow.AddChild(timeBox);
        _singleTimeLabel = new Label { Text = LocalizationService.Tr("single.time_of_day") };
        _singleTimeLabel.AddThemeFontSizeOverride("font_size", 12);
        _singleTimeLabel.AddThemeColorOverride("font_color", new Color(0.72f, 0.78f, 0.72f));
        timeBox.AddChild(_singleTimeLabel);

        var timeControlsRow = new HBoxContainer();
        timeControlsRow.AddThemeConstantOverride("separation", 6);
        timeBox.AddChild(timeControlsRow);
        _singleTimeOption = new OptionButton
        {
            CustomMinimumSize = new Vector2(168.0f, 30.0f),
        };
        PopulateSingleTimeOptions();
        _singleTimeOption.ItemSelected += index =>
        {
            if (_syncingTimePicker || _syncingSinglePlayer)
            {
                return;
            }

            double hours = _singleTimeOption.GetItemMetadata((int)index).AsDouble();
            if (hours >= 0.0)
            {
                _selectedTimeOfDayHours = TimeOfDayModel.ClampUtcHours(hours);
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
            MinValue = TimeOfDayModel.MinUtcHours,
            MaxValue = TimeOfDayModel.MaxUtcHours,
            Step = 0.5,
            Value = _selectedTimeOfDayHours,
            Suffix = "h",
            CustomMinimumSize = new Vector2(78.0f, 30.0f),
        };
        _singleTimeSpin.ValueChanged += value =>
        {
            if (_syncingTimePicker || _syncingSinglePlayer)
            {
                return;
            }

            _selectedTimeOfDayHours = TimeOfDayModel.ClampUtcHours(value);
            LaunchConfig.TimeOfDayUtcHours = _selectedTimeOfDayHours;
            SyncSingleTimePicker();
            SaveSinglePlayerSettings();
            RefreshSingleWeatherSummary();
            RefreshSinglePlayerSummary();
        };
        timeControlsRow.AddChild(_singleTimeSpin);
        SyncSingleTimePicker();

        BuildSituationControls(leftControls);

        var weatherSummaryBox = new VBoxContainer { SizeFlagsHorizontal = SizeFlags.ExpandFill };
        weatherSummaryBox.AddThemeConstantOverride("separation", 2);
        weatherRow.AddChild(weatherSummaryBox);
        _singleConditionsLabel = new Label { Text = LocalizationService.Tr("single.conditions") };
        _singleConditionsLabel.AddThemeFontSizeOverride("font_size", 12);
        _singleConditionsLabel.AddThemeColorOverride("font_color", new Color(0.72f, 0.78f, 0.72f));
        weatherSummaryBox.AddChild(_singleConditionsLabel);
        _singleWeatherSummary = new Label
        {
            Text = "",
            CustomMinimumSize = new Vector2(0.0f, 30.0f),
            VerticalAlignment = VerticalAlignment.Center,
            AutowrapMode = TextServer.AutowrapMode.WordSmart,
        };
        _singleWeatherSummary.AddThemeFontSizeOverride("font_size", 12);
        _singleWeatherSummary.AddThemeColorOverride("font_color", new Color(0.75f, 0.84f, 0.76f));
        weatherSummaryBox.AddChild(_singleWeatherSummary);
    }

    private void BuildSinglePlayerScenarioAndLocations(VBoxContainer content)
    {

        // Main body split: left = Scenario + Locations, right = Continental Weather Map (europe-1944 only).
        var bodySplit = new HBoxContainer
        {
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
            SizeFlagsVertical = SizeFlags.ExpandFill,
        };
        bodySplit.AddThemeConstantOverride("separation", 12);
        content.AddChild(bodySplit);

        var leftColumn = new VBoxContainer
        {
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
            SizeFlagsVertical = SizeFlags.ExpandFill,
        };
        leftColumn.AddThemeConstantOverride("separation", 5);
        bodySplit.AddChild(leftColumn);

        // Scenario selector + curated airfield/region preset picker + 1-line summary.
        var scenarioRow = new HBoxContainer();
        scenarioRow.AddThemeConstantOverride("separation", 12);
        leftColumn.AddChild(scenarioRow);

        var scenarioBox = new VBoxContainer { CustomMinimumSize = new Vector2(265.0f, 0.0f) };
        scenarioBox.AddThemeConstantOverride("separation", 2);
        scenarioRow.AddChild(scenarioBox);
        _singleScenarioLabel = new Label { Text = LocalizationService.Tr("single.scenario") };
        _singleScenarioLabel.AddThemeFontSizeOverride("font_size", 12);
        _singleScenarioLabel.AddThemeColorOverride("font_color", new Color(0.72f, 0.78f, 0.72f));
        scenarioBox.AddChild(_singleScenarioLabel);
        _singleScenarioOption = new OptionButton
        {
            CustomMinimumSize = new Vector2(265.0f, 30.0f),
        };
        PopulateSingleScenarioOptions();
        _singleScenarioOption.ItemSelected += index =>
        {
            if (_syncingScenarioPickers)
            {
                return;
            }

            SelectSingleScenario(_singleScenarioOption.GetItemMetadata((int)index).AsString());
        };
        scenarioBox.AddChild(_singleScenarioOption);

        var alternativeBox = new VBoxContainer { SizeFlagsHorizontal = SizeFlags.ExpandFill };
        alternativeBox.AddThemeConstantOverride("separation", 2);
        scenarioRow.AddChild(alternativeBox);
        _singleAlternativeLabel = new Label { Text = LocalizationService.Tr("single.alternative") };
        _singleAlternativeLabel.AddThemeFontSizeOverride("font_size", 12);
        _singleAlternativeLabel.AddThemeColorOverride("font_color", new Color(0.72f, 0.78f, 0.72f));
        alternativeBox.AddChild(_singleAlternativeLabel);
        _singleAlternativeOption = new OptionButton
        {
            CustomMinimumSize = new Vector2(0.0f, 30.0f),
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
        };
        _singleAlternativeOption.ItemSelected += index =>
        {
            if (_syncingScenarioPickers)
            {
                return;
            }

            OnSingleAlternativeSelected((int)index);
        };
        alternativeBox.AddChild(_singleAlternativeOption);

        _singleScenarioSummary = new Label
        {
            Text = LocalizedScenarioSummary(SingleMissionScenarioModel.Default),
            CustomMinimumSize = new Vector2(0.0f, 18.0f),
            AutowrapMode = TextServer.AutowrapMode.WordSmart,
        };
        _singleScenarioSummary.AddThemeFontSizeOverride("font_size", 12);
        _singleScenarioSummary.AddThemeColorOverride("font_color", new Color(0.76f, 0.86f, 0.78f));
        leftColumn.AddChild(_singleScenarioSummary);

        // Forces (Bandits / Allies) + Starting Altitude row (spec 0116).
        BuildSinglePlayerForcesAndAltitudeRow(leftColumn);

        // Cross-country search bar.
        var searchRow = new HBoxContainer();
        searchRow.AddThemeConstantOverride("separation", 6);
        leftColumn.AddChild(searchRow);
        _singleSearch = new LineEdit
        {
            PlaceholderText = LocalizationService.Tr("single.search_placeholder"),
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
            CustomMinimumSize = new Vector2(0.0f, 30.0f),
        };
        _singleSearch.TextChanged += OnSingleSearchChanged;
        searchRow.AddChild(_singleSearch);
        _singleSearchClear = new Button
        {
            Text = LocalizationService.Tr("single.search_clear"),
            CustomMinimumSize = new Vector2(68.0f, 30.0f),
            Visible = false,
        };
        _singleSearchClear.Pressed += () =>
        {
            _singleSearch.Text = "";
            OnSingleSearchChanged("");
            _countryList.GrabFocus();
        };
        searchRow.AddChild(_singleSearchClear);

        _singleDateOption = new OptionButton
        {
            CustomMinimumSize = new Vector2(185.0f, 30.0f),
        };
        PopulateSingleMissionDateOptions();
        _singleDateOption.ItemSelected += OnSingleMissionDateSelected;
        searchRow.AddChild(_singleDateOption);

        // Two-level picker: Level 1 = Countries, Level 2 = Locations grouped by kind.
        var split = new HBoxContainer
        {
            SizeFlagsVertical = SizeFlags.ExpandFill,
            CustomMinimumSize = new Vector2(0.0f, 150.0f),
        };
        split.AddThemeConstantOverride("separation", 10);
        leftColumn.AddChild(split);

        var countryPane = new VBoxContainer
        {
            CustomMinimumSize = new Vector2(190.0f, 0.0f),
            SizeFlagsVertical = SizeFlags.ExpandFill,
        };
        countryPane.AddThemeConstantOverride("separation", 4);
        split.AddChild(countryPane);
        _singleCountryPane = countryPane;

        _singleCountryHeader = new Label { Text = LocalizationService.Tr("single.countries") };
        _singleCountryHeader.AddThemeFontSizeOverride("font_size", 12);
        _singleCountryHeader.AddThemeColorOverride("font_color", new Color(0.65f, 0.76f, 0.68f));
        countryPane.AddChild(_singleCountryHeader);

        _countryList = new ItemList
        {
            SizeFlagsVertical = SizeFlags.ExpandFill,
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
            AllowRmbSelect = false,
        };
        _countryList.AddThemeFontSizeOverride("font_size", 14);
        _countryList.ItemSelected += OnCountrySelected;
        _countryList.ItemActivated += _ => FocusFirstSelectableLocation();
        countryPane.AddChild(_countryList);

        var locationPane = new VBoxContainer
        {
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
            SizeFlagsVertical = SizeFlags.ExpandFill,
        };
        locationPane.AddThemeConstantOverride("separation", 4);
        split.AddChild(locationPane);

        _locationHeader = new Label { Text = LocalizationService.Tr("single.locations") };
        _locationHeader.AddThemeFontSizeOverride("font_size", 12);
        _locationHeader.AddThemeColorOverride("font_color", new Color(0.65f, 0.76f, 0.68f));
        locationPane.AddChild(_locationHeader);

        _locationList = new ItemList
        {
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
            SizeFlagsVertical = SizeFlags.ExpandFill,
            AllowRmbSelect = false,
        };
        _locationList.AddThemeFontSizeOverride("font_size", 14);
        _locationList.ItemSelected += OnLocationSelected;
        _locationList.ItemActivated += index =>
        {
            string id = _locationList.GetItemMetadata((int)index).AsString();
            if (!string.IsNullOrEmpty(id))
            {
                StartSinglePlayer(id);
            }
        };
        locationPane.AddChild(_locationList);

        _countryList.FocusNeighborRight = _locationList.GetPath();
        _locationList.FocusNeighborLeft = _countryList.GetPath();

        _locationDetail = new Label
        {
            Text = "",
            AutowrapMode = TextServer.AutowrapMode.WordSmart,
            CustomMinimumSize = new Vector2(0.0f, 20.0f),
        };
        _locationDetail.AddThemeFontSizeOverride("font_size", 12);
        _locationDetail.AddThemeColorOverride("font_color", new Color(0.75f, 0.84f, 0.76f));
        leftColumn.AddChild(_locationDetail);

        // Right column: Windy-style interactive continental weather map.
        var weatherMapPane = new VBoxContainer
        {
            CustomMinimumSize = new Vector2(490.0f, 0.0f),
            SizeFlagsVertical = SizeFlags.ExpandFill,
        };
        weatherMapPane.AddThemeConstantOverride("separation", 4);
        bodySplit.AddChild(weatherMapPane);

        _singleWeatherMapHeader = new Label
        {
            Text = LocalizationService.Tr("weather.map.header"),
            HorizontalAlignment = HorizontalAlignment.Left,
        };
        _singleWeatherMapHeader.AddThemeFontSizeOverride("font_size", 12);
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
    }

    private void BuildSinglePlayerForcesAndAltitudeRow(VBoxContainer leftColumn)
    {
        var forcesRow = new HBoxContainer();
        forcesRow.AddThemeConstantOverride("separation", 10);
        leftColumn.AddChild(forcesRow);

        var banditsBox = new VBoxContainer { CustomMinimumSize = new Vector2(108.0f, 0.0f) };
        banditsBox.AddThemeConstantOverride("separation", 2);
        forcesRow.AddChild(banditsBox);
        _singleBanditsLabel = new Label { Text = LocalizationService.Tr("single.bandits") };
        _singleBanditsLabel.AddThemeFontSizeOverride("font_size", 12);
        _singleBanditsLabel.AddThemeColorOverride("font_color", new Color(0.72f, 0.78f, 0.72f));
        banditsBox.AddChild(_singleBanditsLabel);
        _singleBanditsSpin = new SpinBox
        {
            MinValue = SinglePlayerMissionSettingsModel.MinBandits,
            MaxValue = SinglePlayerMissionSettingsModel.MaxBandits,
            Step = 1,
            Rounded = true,
            Value = _selectedBandits,
            CustomMinimumSize = new Vector2(108.0f, 30.0f),
        };
        _singleBanditsSpin.ValueChanged += value =>
        {
            if (_syncingSinglePlayer)
            {
                return;
            }

            _selectedBandits = SinglePlayerMissionSettingsModel.ClampBandits((int)Math.Round(value));
            SaveSinglePlayerSettings();
            RefreshSinglePlayerSummary();
        };
        banditsBox.AddChild(_singleBanditsSpin);

        var alliesBox = new VBoxContainer { CustomMinimumSize = new Vector2(108.0f, 0.0f) };
        alliesBox.AddThemeConstantOverride("separation", 2);
        forcesRow.AddChild(alliesBox);
        _singleAlliesLabel = new Label { Text = LocalizationService.Tr("single.allies") };
        _singleAlliesLabel.AddThemeFontSizeOverride("font_size", 12);
        _singleAlliesLabel.AddThemeColorOverride("font_color", new Color(0.72f, 0.78f, 0.72f));
        alliesBox.AddChild(_singleAlliesLabel);
        _singleAlliesSpin = new SpinBox
        {
            MinValue = SinglePlayerMissionSettingsModel.MinAllies,
            MaxValue = SinglePlayerMissionSettingsModel.MaxAllies,
            Step = 1,
            Rounded = true,
            Value = _selectedAllies,
            CustomMinimumSize = new Vector2(108.0f, 30.0f),
        };
        _singleAlliesSpin.ValueChanged += value =>
        {
            if (_syncingSinglePlayer)
            {
                return;
            }

            _selectedAllies = SinglePlayerMissionSettingsModel.ClampAllies((int)Math.Round(value));
            SaveSinglePlayerSettings();
            RefreshSinglePlayerSummary();
        };
        alliesBox.AddChild(_singleAlliesSpin);

        var altBox = new VBoxContainer { SizeFlagsHorizontal = SizeFlags.ExpandFill };
        altBox.AddThemeConstantOverride("separation", 2);
        forcesRow.AddChild(altBox);
        _singleAltitudeLabel = new Label { Text = LocalizationService.Tr("single.start_altitude") };
        _singleAltitudeLabel.AddThemeFontSizeOverride("font_size", 12);
        _singleAltitudeLabel.AddThemeColorOverride("font_color", new Color(0.72f, 0.78f, 0.72f));
        altBox.AddChild(_singleAltitudeLabel);

        var altControlsRow = new HBoxContainer();
        altControlsRow.AddThemeConstantOverride("separation", 6);
        altBox.AddChild(altControlsRow);

        _singleAltitudeOption = new OptionButton
        {
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
            CustomMinimumSize = new Vector2(160.0f, 30.0f),
        };
        PopulateSingleAltitudeOptions();
        _singleAltitudeOption.ItemSelected += index =>
        {
            if (_syncingAltitudePicker || _syncingSinglePlayer)
            {
                return;
            }

            double meters = _singleAltitudeOption.GetItemMetadata((int)index).AsDouble();
            if (meters >= 0.0)
            {
                _selectedStartAltitudeM = SinglePlayerMissionSettingsModel.ClampStartAltitudeMeters(meters);
                SyncSingleAltitudePicker();
                SaveSinglePlayerSettings();
                UpdateLocationDetail(TheatreCatalog.FindStartLocation(_selectedStartId));
                RefreshSinglePlayerSummary();
            }
        };
        altControlsRow.AddChild(_singleAltitudeOption);

        _singleAltitudeSpin = new SpinBox
        {
            MinValue = SinglePlayerMissionSettingsModel.MinStartAltitudeMeters,
            MaxValue = SinglePlayerMissionSettingsModel.MaxStartAltitudeMeters,
            Step = 10,
            CustomArrowStep = 100,
            Rounded = true,
            Value = _selectedStartAltitudeM,
            Suffix = " m",
            CustomMinimumSize = new Vector2(108.0f, 30.0f),
        };
        _singleAltitudeSpin.ValueChanged += value =>
        {
            if (_syncingAltitudePicker || _syncingSinglePlayer)
            {
                return;
            }

            _selectedStartAltitudeM = SinglePlayerMissionSettingsModel.ClampStartAltitudeMeters(value);
            SyncSingleAltitudePicker();
            SaveSinglePlayerSettings();
            UpdateLocationDetail(TheatreCatalog.FindStartLocation(_selectedStartId));
            RefreshSinglePlayerSummary();
        };
        altControlsRow.AddChild(_singleAltitudeSpin);
        SyncSingleAltitudePicker();
    }

    private void BuildSinglePlayerActionButtons(VBoxContainer content)
    {

        var actions = new HBoxContainer();
        actions.AddThemeConstantOverride("separation", 8);
        content.AddChild(actions);

        var back = new Button
        {
            Text = LocalizationService.Tr("menu.back"),
            CustomMinimumSize = new Vector2(120.0f, 36.0f),
        };
        RegisterFontScale(back, 14);
        back.Pressed += Back;
        actions.AddChild(back);
        _singleBackButton = back;

        var configure = new Button
        {
            Text = LocalizationService.Tr("single.settings_theatre"),
            CustomMinimumSize = new Vector2(180.0f, 36.0f),
        };
        RegisterFontScale(configure, 14);
        configure.Pressed += ShowSettings;
        actions.AddChild(configure);
        _singleSettingsButton = configure;

        _singleMissionsButton = new Button
        {
            Text = LocalizationService.Tr("single.missions_builder"),
            CustomMinimumSize = new Vector2(150.0f, 36.0f),
        };
        RegisterFontScale(_singleMissionsButton, 14);
        _singleMissionsButton.Pressed += ShowMissions;
        actions.AddChild(_singleMissionsButton);

        _singleMapEditorButton = new Button
        {
            Text = LocalizationService.Tr("single.map_editor"),
            CustomMinimumSize = new Vector2(124.0f, 36.0f),
        };
        RegisterFontScale(_singleMapEditorButton, 14);
        _singleMapEditorButton.Pressed += () => StartSinglePlayer(_selectedStartId, mapEditor: true);
        actions.AddChild(_singleMapEditorButton);

        _singleFlyButton = new Button
        {
            Text = LocalizationService.Tr("single.fly"),
            CustomMinimumSize = new Vector2(0.0f, 36.0f),
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
            TextOverrunBehavior = TextServer.OverrunBehavior.TrimEllipsis,
        };
        RegisterFontScale(_singleFlyButton, 16);
        _singleFlyButton.Pressed += () => StartSinglePlayer(_selectedStartId);
        actions.AddChild(_singleFlyButton);
    }

    private void WireSinglePlayerFocusChain()
    {

        UiAccessibility.WireHorizontalChain(new Control[] { _singleAircraftOption, _singleLoadoutOption, _singleTheatreOption });
        UiAccessibility.WireHorizontalChain(new Control[] { _singleMonthOption, _singleWeatherOption, _singleTimeOption, _singleTimeSpin });
        UiAccessibility.WireHorizontalChain(new Control[] { _singleScenarioOption, _singleAlternativeOption });
        UiAccessibility.WireHorizontalChain(new Control[] { _singleBanditsSpin, _singleAlliesSpin, _singleAltitudeOption, _singleAltitudeSpin });
        UiAccessibility.WireHorizontalChain(new Control[] { _singleSearch, _singleSearchClear, _singleDateOption });
        UiAccessibility.WireHorizontalChain(new Control[] { _countryList, _locationList });
        UiAccessibility.WireHorizontalChain(new Control[] { _singleBackButton, _singleSettingsButton, _singleMissionsButton, _singleMapEditorButton, _singleFlyButton }, wrap: true);

        _singleAircraftOption.FocusNeighborBottom = _singleWeatherOption.GetPath();
        _singleLoadoutOption.FocusNeighborBottom = _singleTimeOption.GetPath();
        _singleAircraftOption.FocusNeighborTop = _singleBackButton.GetPath();
        _singleLoadoutOption.FocusNeighborTop = _singleFlyButton.GetPath();

        _singleWeatherOption.FocusNeighborTop = _singleAircraftOption.GetPath();
        _singleWeatherOption.FocusNeighborBottom = _singleScenarioOption.GetPath();
        _singleTimeOption.FocusNeighborTop = _singleLoadoutOption.GetPath();
        _singleTimeOption.FocusNeighborBottom = _singleAlternativeOption.GetPath();
        _singleTimeSpin.FocusNeighborTop = _singleLoadoutOption.GetPath();
        _singleTimeSpin.FocusNeighborBottom = _singleAlternativeOption.GetPath();

        _singleScenarioOption.FocusNeighborTop = _singleWeatherOption.GetPath();
        _singleScenarioOption.FocusNeighborBottom = _singleBanditsSpin.GetPath();
        _singleAlternativeOption.FocusNeighborTop = _singleTimeOption.GetPath();
        _singleAlternativeOption.FocusNeighborBottom = _singleAltitudeOption.GetPath();

        _singleBanditsSpin.FocusNeighborTop = _singleScenarioOption.GetPath();
        _singleBanditsSpin.FocusNeighborBottom = _singleSearch.GetPath();
        _singleAlliesSpin.FocusNeighborTop = _singleScenarioOption.GetPath();
        _singleAlliesSpin.FocusNeighborBottom = _singleSearch.GetPath();
        _singleAltitudeOption.FocusNeighborTop = _singleAlternativeOption.GetPath();
        _singleAltitudeOption.FocusNeighborBottom = _singleDateOption.GetPath();
        _singleAltitudeSpin.FocusNeighborTop = _singleAlternativeOption.GetPath();
        _singleAltitudeSpin.FocusNeighborBottom = _singleDateOption.GetPath();

        _singleSearch.FocusNeighborTop = _singleBanditsSpin.GetPath();
        _singleSearch.FocusNeighborBottom = _countryList.GetPath();
        _singleSearchClear.FocusNeighborTop = _singleAlliesSpin.GetPath();
        _singleSearchClear.FocusNeighborBottom = _locationList.GetPath();
        _singleDateOption.FocusNeighborTop = _singleAltitudeOption.GetPath();
        _singleDateOption.FocusNeighborBottom = _locationList.GetPath();

        _countryList.FocusNeighborTop = _singleSearch.GetPath();
        _countryList.FocusNeighborBottom = _singleBackButton.GetPath();
        _locationList.FocusNeighborTop = _singleSearch.GetPath();
        _locationList.FocusNeighborBottom = _singleFlyButton.GetPath();

        _singleBackButton.FocusNeighborTop = _countryList.GetPath();
        _singleSettingsButton.FocusNeighborTop = _locationList.GetPath();
        _singleFlyButton.FocusNeighborTop = _locationList.GetPath();
        _singleBackButton.FocusNeighborBottom = _singleAircraftOption.GetPath();
        _singleSettingsButton.FocusNeighborBottom = _singleAircraftOption.GetPath();
        _singleFlyButton.FocusNeighborBottom = _singleLoadoutOption.GetPath();
    }

    private void StartSinglePlayer(string locationId, bool mapEditor = false)
    {
        StartLocationEntry? location = StartLocationCatalog.FindById(
            TheatreCatalog.StartLocationsForDate(_selectedMissionDate), locationId)
            ?? TheatreCatalog.FindStartLocation(locationId);
        if (location is null)
        {
            return;
        }

        StartLocationAvailability availability = TheatreCatalog.CheckStartAvailability(location);
        if (!availability.Available)
        {
            _singleStatus.Text = $"{location.Label}: {LocalizedDisabledReason(location, availability)}.";
            return;
        }

        if (location.RequiredTheatre.Length > 0)
        {
            GameSettings.Theatre = location.RequiredTheatre;
        }

        _selectedStartId = location.Id;
        SaveSinglePlayerSettings(force: true);
        SingleMissionScenarioSpec scenario = mapEditor
            ? SingleMissionScenarioModel.Default
            : SingleMissionScenarioModel.Resolve(_selectedScenarioId);
        LaunchConfig.Reset();
        LaunchConfig.Scenario = scenario.Key;
        LaunchConfig.Mission = scenario.LaunchMission;
        LaunchConfig.StartLocation = location.Id;
        LaunchConfig.Weather = _selectedWeather;
        LaunchConfig.WeatherChosen = true;
        double? launchTimeUtc = _selectedTimeOfDayHours;
        if (launchTimeUtc.HasValue
            && string.Equals(location.RequiredTheatre, TheatreCatalog.SolomonsId, StringComparison.OrdinalIgnoreCase))
        {
            double utc = (launchTimeUtc.Value - 11.0) % 24.0;
            if (utc < 0.0) utc += 24.0;
            launchTimeUtc = utc;
        }
        LaunchConfig.TimeOfDayUtcHours = launchTimeUtc;
        LaunchConfig.MissionDate = _selectedMissionDate;
        LaunchConfig.Bandits = mapEditor ? 0 : _selectedBandits;
        LaunchConfig.Allies = mapEditor ? 0 : _selectedAllies;
        LaunchConfig.StartAltitudeAglMeters = mapEditor ? null : _selectedStartAltitudeM;
        LaunchConfig.Globe = location.GlobeOnly;
        LaunchConfig.MapEditor = mapEditor;
        HideSinglePlayer();
        string loadingTitle = scenario.Id == SingleMissionScenarioId.FreeFlight
            ? location.Label
            : $"{LocalizedScenarioDisplayName(scenario)} — {location.Label}";
        LoadingScreen.Go("res://scenes/Main.tscn", loadingTitle, SinglePlayerDetail());
    }

    private void RestoreSinglePlayerSettingsFromGameSettings()
    {
        string savedDate = SinglePlayerMissionSettingsModel.NormalizeMissionDateSetting(GameSettings.SingleMissionDate);
        _selectedMissionDate = !string.IsNullOrEmpty(savedDate) && MissionDate.TryParse(savedDate, out MissionDate parsedDate)
            ? parsedDate
            : null;

        string savedStartId = string.IsNullOrWhiteSpace(GameSettings.StartLocation)
            ? "airfield"
            : GameSettings.StartLocation;
        StartLocationEntry? savedStart = StartLocationCatalog.FindById(
            TheatreCatalog.StartLocationsForDate(_selectedMissionDate), savedStartId)
            ?? TheatreCatalog.FindStartLocation(savedStartId)
            ?? TheatreCatalog.FindStartLocation("airfield");
        _selectedStartId = savedStart?.Id ?? "airfield";
        _selectedCountry = savedStart?.Country ?? "France";

        _selectedScenarioId = SingleMissionScenarioModel.Resolve(GameSettings.SingleScenario).Key;
        _selectedBandits = SinglePlayerMissionSettingsModel.ClampBandits(GameSettings.SingleBandits);
        _selectedAllies = SinglePlayerMissionSettingsModel.ClampAllies(GameSettings.SingleAllies);
        _selectedStartAltitudeM = SinglePlayerMissionSettingsModel.ClampStartAltitudeMeters(
            GameSettings.SingleStartAltitudeMeters);

        _selectedWeatherMonth = WeatherPresetHelper.ClampMonthSetting(GameSettings.WeatherMonth);
        _weatherSeed = GameSettings.SingleWeatherSeed > 0UL
            ? GameSettings.SingleWeatherSeed
            : WeatherSituations.NewSeed();
        _weatherConstant = !GameSettings.SingleWeatherChanging;
        _presetSemiDynamic = GameSettings.SingleWeatherSemiDynamic;

        string? cliWeather = ReadOption("--weather");
        string savedWeather = SinglePlayerMissionSettingsModel.NormalizeWeatherSetting(GameSettings.SingleWeather);
        string initialWeather;
        if (!string.IsNullOrWhiteSpace(cliWeather))
        {
            initialWeather = cliWeather.Trim();
            if (WeatherCode.TryParse(initialWeather, out WeatherCode cliSit))
            {
                _weatherSeed = cliSit.Seed;
                _weatherConstant = cliSit.Constant;
            }
            else if (PresetWeatherCode.TryParse(initialWeather, out PresetWeatherCode cliPre))
            {
                _presetSemiDynamic = true;
                _weatherSeed = cliPre.Seed;
                _weatherConstant = cliPre.Constant;
            }
            else
            {
                bool cliDynamic = Array.IndexOf(OS.GetCmdlineUserArgs(), "--weather-dynamic") >= 0;
                _presetSemiDynamic = cliDynamic;
                if (ReadOption("--weather-seed") is { } seedArg
                    && ulong.TryParse(seedArg, NumberStyles.None, CultureInfo.InvariantCulture, out ulong parsedSeed))
                {
                    _weatherSeed = parsedSeed;
                }

                if (Array.IndexOf(OS.GetCmdlineUserArgs(), "--weather-constant") >= 0)
                {
                    _weatherConstant = true;
                }

                if (cliDynamic)
                {
                    initialWeather = WithSeed(initialWeather);
                }
            }
        }
        else if (!string.IsNullOrWhiteSpace(savedWeather))
        {
            initialWeather = savedWeather;
            if (WeatherCode.TryParse(savedWeather, out WeatherCode savedCode))
            {
                _weatherSeed = savedCode.Seed;
                _weatherConstant = savedCode.Constant;
            }
            else if (PresetWeatherCode.TryParse(savedWeather, out PresetWeatherCode savedPresetCode))
            {
                _presetSemiDynamic = true;
                _weatherSeed = savedPresetCode.Seed;
                _weatherConstant = savedPresetCode.Constant;
            }
            else
            {
                _presetSemiDynamic = false;
            }
        }
        else
        {
            initialWeather = WithSeed(WeatherCode.Prefix + WeatherCode.Typical);
        }

        _selectedWeather = initialWeather;

        if (TimeOfDayModel.TryParseUtcHours(ReadOption("--time-of-day"), out double cliHours))
        {
            _selectedTimeOfDayHours = cliHours;
        }
        else
        {
            _selectedTimeOfDayHours = TimeOfDayModel.ClampUtcHours(GameSettings.SingleTimeOfDayHours);
        }
    }

    private void SaveSinglePlayerSettings(bool force = false)
    {
        if (!force && (_syncingSinglePlayer || _syncingSettings))
        {
            return;
        }

        GameSettings.StartLocation = _selectedStartId;
        GameSettings.WeatherMonth = WeatherPresetHelper.ClampMonthSetting(_selectedWeatherMonth);
        GameSettings.SingleWeather = SinglePlayerMissionSettingsModel.NormalizeWeatherSetting(_selectedWeather);
        GameSettings.SingleWeatherSeed = _weatherSeed;
        GameSettings.SingleWeatherChanging = !_weatherConstant;
        GameSettings.SingleWeatherSemiDynamic = _presetSemiDynamic;
        if (_singleWeatherMapPreview is not null)
        {
            GameSettings.SingleWeatherMapLayer = _singleWeatherMapPreview.ActiveLayer;
        }
        GameSettings.SingleTimeOfDayHours = TimeOfDayModel.ClampUtcHours(_selectedTimeOfDayHours);
        GameSettings.SingleScenario = SingleMissionScenarioModel.Resolve(_selectedScenarioId).Key;
        GameSettings.SingleMissionDate = _selectedMissionDate?.ToIsoString() ?? "";
        GameSettings.SingleBandits = SinglePlayerMissionSettingsModel.ClampBandits(_selectedBandits);
        GameSettings.SingleAllies = SinglePlayerMissionSettingsModel.ClampAllies(_selectedAllies);
        GameSettings.SingleStartAltitudeMeters =
            SinglePlayerMissionSettingsModel.ClampStartAltitudeMeters(_selectedStartAltitudeM);
        GameSettings.Save();
    }

    private void PopulateSingleAltitudeOptions()
    {
        if (_singleAltitudeOption is null)
        {
            return;
        }

        _singleAltitudeOption.Clear();
        for (int i = 0; i < SinglePlayerMissionSettingsModel.AltitudePresets.Length; i++)
        {
            StartAltitudePreset preset = SinglePlayerMissionSettingsModel.AltitudePresets[i];
            string label = preset.AltitudeMeters <= 0.5
                ? LocalizationService.Tr("single.altitude_preset.runway")
                : $"{preset.AltitudeMeters.ToString("N0", CultureInfo.InvariantCulture)} m";
            _singleAltitudeOption.AddItem(label);
            _singleAltitudeOption.SetItemMetadata(i, preset.AltitudeMeters);
        }

        int customIdx = _singleAltitudeOption.ItemCount;
        _singleAltitudeOption.AddItem(LocalizationService.Tr("single.altitude_custom"));
        _singleAltitudeOption.SetItemMetadata(customIdx, -1.0);
    }

    private void SyncSingleAltitudePicker()
    {
        if (_singleAltitudeOption is null || _singleAltitudeSpin is null)
        {
            return;
        }

        _syncingAltitudePicker = true;
        try
        {
            _singleAltitudeSpin.Value = _selectedStartAltitudeM;
            int presetIdx = SinglePlayerMissionSettingsModel.FindAltitudePresetIndex(_selectedStartAltitudeM);
            _singleAltitudeOption.Selected = presetIdx >= 0
                ? presetIdx
                : _singleAltitudeOption.ItemCount - 1;
        }
        finally
        {
            _syncingAltitudePicker = false;
        }
    }

    private void SyncSingleForcesAndAltitudeControls()
    {
        bool wasSyncing = _syncingSinglePlayer;
        _syncingSinglePlayer = true;
        try
        {
            if (_singleBanditsSpin is not null)
            {
                _singleBanditsSpin.Value = _selectedBandits;
            }

            if (_singleAlliesSpin is not null)
            {
                _singleAlliesSpin.Value = _selectedAllies;
            }

            SyncSingleAltitudePicker();
        }
        finally
        {
            _syncingSinglePlayer = wasSyncing;
        }
    }

    private void RefreshSinglePlayerSummary()
    {
        if (_singleStatus is null)
        {
            return;
        }

        SyncAircraftPickers();
        string aircraftName = AircraftRegistry.DisplayNameFor(GameSettings.PlayerAircraft);
        string loadout = string.IsNullOrEmpty(GameSettings.PlayerLoadout)
            ? LocalizationService.Tr("single.loadout_none")
            : GameSettings.PlayerLoadout;
        string weatherLabel = LocalizedWeatherDisplayNameById(_selectedWeather);
        string timeLabel = TimeOfDayModel.FormatHourMinute(_selectedTimeOfDayHours);
        _singleStatus.Text = LocalizationService.TrFormat(
            "single.summary",
            aircraftName,
            loadout,
            weatherLabel,
            timeLabel,
            LocalizedTheatreName(GameSettings.Theatre));
    }

    private void ShowSinglePlayer()
    {
        _syncingSinglePlayer = true;
        try
        {
            string currentId = string.IsNullOrWhiteSpace(_selectedStartId)
                ? GameSettings.StartLocation
                : _selectedStartId;
            StartLocationEntry? current = StartLocationCatalog.FindById(
                TheatreCatalog.StartLocationsForDate(_selectedMissionDate), currentId)
                ?? TheatreCatalog.FindStartLocation(currentId)
                ?? TheatreCatalog.FindStartLocation("airfield");
            _selectedStartId = current?.Id ?? "airfield";
            _selectedCountry = current?.Country ?? "France";
            _selectedScenarioId = SingleMissionScenarioModel.Resolve(_selectedScenarioId).Key;

            _singleSearch.Text = "";
            _singleSearchClear.Visible = false;
            _singleCountryPane.Visible = true;

            _syncingSettings = true;
            try
            {
                PopulateTheatreOptions();
            }
            finally
            {
                _syncingSettings = false;
            }

            PopulateSingleMissionDateOptions();
            _singleWeatherMapPreview?.SetLayer(GameSettings.SingleWeatherMapLayer);
            _semiDynamicCheck?.SetPressedNoSignal(_presetSemiDynamic);
            _changingWeatherCheck?.SetPressedNoSignal(!_weatherConstant);
            RefreshWeatherPresets();
            SyncSingleTimePicker();
            SyncSingleForcesAndAltitudeControls();
            PopulateCountryList();
            PopulateLocationsForCountry(_selectedCountry);
            SyncSingleScenarioPickers();
            UpdateLocationDetail(TheatreCatalog.FindStartLocation(_selectedStartId));
            RefreshSinglePlayerSummary();
        }
        finally
        {
            _syncingSinglePlayer = false;
        }

        NavigateTo(LauncherScreen.SinglePlayer);
        if (ReadOption("--launcher-shot") is null)
        {
            _countryList.GrabFocus();
        }
    }

    private void HideSinglePlayer() => _singleOverlay.Visible = false;

}
