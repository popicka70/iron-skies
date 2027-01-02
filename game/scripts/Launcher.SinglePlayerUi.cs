using System;
using System.Collections.Generic;
using System.Globalization;
using Godot;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Mission;
using IronSkies.FlightModel.World;
using IronSkies.Game.UI;
using IronSkies.Game.World;

namespace IronSkies.Game;

public sealed partial class Launcher : Control
{
    private void BuildSinglePlayerOverlay()
    {
        _singleOverlay = BuildOverlay();
        _singlePanel = (PanelContainer)_singleOverlay.GetChild(1);
        _singlePanel.OffsetLeft = -560.0f;
        _singlePanel.OffsetRight = 560.0f;
        _singlePanel.OffsetTop = -372.0f;
        _singlePanel.OffsetBottom = 382.0f;
        var content = (VBoxContainer)_singlePanel.GetChild(0);
        content.AddThemeConstantOverride("separation", 8);

        _singleTitleLabel = new Label
        {
            Text = LocalizationService.Tr("single.title"),
            HorizontalAlignment = HorizontalAlignment.Center,
        };
        RegisterFontScale(_singleTitleLabel, 22);
        content.AddChild(_singleTitleLabel);

        // Top row: Era (WW1 / WW2) + Theatre.
        BuildSinglePlayerEraAndTheatreRow(content);

        // Compact Aircraft & Weather summary cards with dedicated nested Setup dialog buttons (spec 0184).
        BuildSinglePlayerSummaryCardsRow(content);

        // Scenario, Forces, Starting Altitude, and spacious Countries/Locations picker.
        BuildSinglePlayerScenarioAndLocations(content);

        _singleStatus = new Label
        {
            Text = "",
            HorizontalAlignment = HorizontalAlignment.Center,
            AutowrapMode = TextServer.AutowrapMode.WordSmart,
        };
        RegisterFontScale(_singleStatus, 12);
        _singleStatus.AddThemeColorOverride("font_color", new Color(0.62f, 0.72f, 0.64f));
        content.AddChild(_singleStatus);

        BuildSinglePlayerActionButtons(content);
        WireSinglePlayerFocusChain();
    }

    private void BuildSinglePlayerEraAndTheatreRow(VBoxContainer content)
    {
        var topRow = new HBoxContainer();
        topRow.AddThemeConstantOverride("separation", 14);
        content.AddChild(topRow);

        var eraBox = new VBoxContainer { SizeFlagsHorizontal = SizeFlags.ExpandFill };
        eraBox.AddThemeConstantOverride("separation", 2);
        topRow.AddChild(eraBox);
        _singleEraLabel = new Label { Text = LocalizationService.Tr("single.era") };
        RegisterFontScale(_singleEraLabel, 12);
        _singleEraLabel.AddThemeColorOverride("font_color", new Color(0.72f, 0.78f, 0.72f));
        eraBox.AddChild(_singleEraLabel);
        _singleEraOption = new OptionButton
        {
            CustomMinimumSize = new Vector2(0.0f, 32.0f),
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
            FitToLongestItem = false,
            ClipText = true,
            TextOverrunBehavior = TextServer.OverrunBehavior.TrimEllipsis,
        };
        RegisterFontScale(_singleEraOption, 14);
        PopulateEraOptionControl(_singleEraOption);
        _singleEraOption.ItemSelected += index =>
        {
            if (_syncingEraPickers)
            {
                return;
            }

            AircraftEra era = SinglePlayerMissionSettingsModel.ParseEraSetting(
                _singleEraOption.GetItemMetadata((int)index).AsString(), _selectedEra);
            SelectSingleEra(era);
        };
        eraBox.AddChild(_singleEraOption);

        var theatreBox = new VBoxContainer { SizeFlagsHorizontal = SizeFlags.ExpandFill };
        theatreBox.AddThemeConstantOverride("separation", 2);
        topRow.AddChild(theatreBox);
        _singleTheatreLabel = new Label { Text = LocalizationService.Tr("settings.theatre") };
        RegisterFontScale(_singleTheatreLabel, 12);
        _singleTheatreLabel.AddThemeColorOverride("font_color", new Color(0.72f, 0.78f, 0.72f));
        theatreBox.AddChild(_singleTheatreLabel);
        _singleTheatreOption = new OptionButton
        {
            CustomMinimumSize = new Vector2(0.0f, 32.0f),
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
            FitToLongestItem = false,
            ClipText = true,
            TextOverrunBehavior = TextServer.OverrunBehavior.TrimEllipsis,
        };
        RegisterFontScale(_singleTheatreOption, 14);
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

    private void BuildSinglePlayerSummaryCardsRow(VBoxContainer content)
    {
        var cardsRow = new HBoxContainer();
        cardsRow.AddThemeConstantOverride("separation", 14);
        content.AddChild(cardsRow);

        // Left summary card: Aircraft description + Setup Aircraft button
        PanelContainer aircraftCard = CreateSubCardPanel(12.0f, 9.0f);
        aircraftCard.SizeFlagsHorizontal = SizeFlags.ExpandFill;
        cardsRow.AddChild(aircraftCard);

        var acBox = new VBoxContainer();
        acBox.AddThemeConstantOverride("separation", 4);
        aircraftCard.AddChild(acBox);

        var acHeader = new HBoxContainer();
        acHeader.AddThemeConstantOverride("separation", 8);
        acBox.AddChild(acHeader);

        _singleAircraftCardTitle = new Label
        {
            Text = LocalizationService.Tr("single.aircraft"),
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
            VerticalAlignment = VerticalAlignment.Center,
        };
        RegisterFontScale(_singleAircraftCardTitle, 12);
        _singleAircraftCardTitle.AddThemeColorOverride("font_color", new Color(0.66f, 0.84f, 0.90f));
        acHeader.AddChild(_singleAircraftCardTitle);

        _singleAircraftSetupButton = new Button
        {
            Text = LocalizationService.Tr("single.setup_aircraft"),
            CustomMinimumSize = new Vector2(150.0f, 28.0f),
        };
        RegisterFontScale(_singleAircraftSetupButton, 13);
        _singleAircraftSetupButton.Pressed += ShowSinglePlayerAircraft;
        acHeader.AddChild(_singleAircraftSetupButton);

        _singleAircraftCardName = new Label
        {
            Text = "",
            ClipText = true,
            TextOverrunBehavior = TextServer.OverrunBehavior.TrimEllipsis,
        };
        RegisterFontScale(_singleAircraftCardName, 14);
        _singleAircraftCardName.AddThemeColorOverride("font_color", new Color(0.95f, 0.96f, 0.92f));
        acBox.AddChild(_singleAircraftCardName);

        _singleAircraftCardDetail = new Label
        {
            Text = "",
            AutowrapMode = TextServer.AutowrapMode.WordSmart,
            CustomMinimumSize = new Vector2(0.0f, 36.0f),
        };
        RegisterFontScale(_singleAircraftCardDetail, 12);
        _singleAircraftCardDetail.AddThemeColorOverride("font_color", new Color(0.75f, 0.84f, 0.76f));
        acBox.AddChild(_singleAircraftCardDetail);

        // Right summary card: Weather description + Setup Weather button
        PanelContainer weatherCard = CreateSubCardPanel(12.0f, 9.0f);
        weatherCard.SizeFlagsHorizontal = SizeFlags.ExpandFill;
        cardsRow.AddChild(weatherCard);

        var wxBox = new VBoxContainer();
        wxBox.AddThemeConstantOverride("separation", 4);
        weatherCard.AddChild(wxBox);

        var wxHeader = new HBoxContainer();
        wxHeader.AddThemeConstantOverride("separation", 8);
        wxBox.AddChild(wxHeader);

        _singleWeatherCardTitle = new Label
        {
            Text = LocalizationService.Tr("single.weather"),
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
            VerticalAlignment = VerticalAlignment.Center,
        };
        RegisterFontScale(_singleWeatherCardTitle, 12);
        _singleWeatherCardTitle.AddThemeColorOverride("font_color", new Color(0.66f, 0.84f, 0.90f));
        wxHeader.AddChild(_singleWeatherCardTitle);

        _singleWeatherSetupButton = new Button
        {
            Text = LocalizationService.Tr("single.setup_weather"),
            CustomMinimumSize = new Vector2(150.0f, 28.0f),
        };
        RegisterFontScale(_singleWeatherSetupButton, 13);
        _singleWeatherSetupButton.Pressed += ShowSinglePlayerWeather;
        wxHeader.AddChild(_singleWeatherSetupButton);

        _singleWeatherCardHeadline = new Label
        {
            Text = "",
            ClipText = true,
            TextOverrunBehavior = TextServer.OverrunBehavior.TrimEllipsis,
        };
        RegisterFontScale(_singleWeatherCardHeadline, 14);
        _singleWeatherCardHeadline.AddThemeColorOverride("font_color", new Color(0.95f, 0.96f, 0.92f));
        wxBox.AddChild(_singleWeatherCardHeadline);

        _singleWeatherCardDetail = new Label
        {
            Text = "",
            AutowrapMode = TextServer.AutowrapMode.WordSmart,
            CustomMinimumSize = new Vector2(0.0f, 36.0f),
        };
        RegisterFontScale(_singleWeatherCardDetail, 12);
        _singleWeatherCardDetail.AddThemeColorOverride("font_color", new Color(0.75f, 0.84f, 0.76f));
        wxBox.AddChild(_singleWeatherCardDetail);
    }

    private void BuildSinglePlayerScenarioAndLocations(VBoxContainer content)
    {
        var mainColumn = new VBoxContainer
        {
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
            SizeFlagsVertical = SizeFlags.ExpandFill,
        };
        mainColumn.AddThemeConstantOverride("separation", 6);
        content.AddChild(mainColumn);

        // Scenario selector + curated airfield/region preset picker + 1-line summary.
        var scenarioRow = new HBoxContainer();
        scenarioRow.AddThemeConstantOverride("separation", 12);
        mainColumn.AddChild(scenarioRow);

        var scenarioBox = new VBoxContainer { CustomMinimumSize = new Vector2(300.0f, 0.0f) };
        scenarioBox.AddThemeConstantOverride("separation", 2);
        scenarioRow.AddChild(scenarioBox);
        _singleScenarioLabel = new Label { Text = LocalizationService.Tr("single.scenario") };
        RegisterFontScale(_singleScenarioLabel, 12);
        _singleScenarioLabel.AddThemeColorOverride("font_color", new Color(0.72f, 0.78f, 0.72f));
        scenarioBox.AddChild(_singleScenarioLabel);
        _singleScenarioOption = new OptionButton
        {
            CustomMinimumSize = new Vector2(300.0f, 30.0f),
        };
        RegisterFontScale(_singleScenarioOption, 14);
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
        RegisterFontScale(_singleAlternativeLabel, 12);
        _singleAlternativeLabel.AddThemeColorOverride("font_color", new Color(0.72f, 0.78f, 0.72f));
        alternativeBox.AddChild(_singleAlternativeLabel);
        _singleAlternativeOption = new OptionButton
        {
            CustomMinimumSize = new Vector2(0.0f, 30.0f),
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
            FitToLongestItem = false,
            ClipText = true,
            TextOverrunBehavior = TextServer.OverrunBehavior.TrimEllipsis,
        };
        RegisterFontScale(_singleAlternativeOption, 14);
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
        RegisterFontScale(_singleScenarioSummary, 12);
        _singleScenarioSummary.AddThemeColorOverride("font_color", new Color(0.76f, 0.86f, 0.78f));
        mainColumn.AddChild(_singleScenarioSummary);

        // Forces (Bandits / Allies) + Starting Altitude row (spec 0116).
        BuildSinglePlayerForcesAndAltitudeRow(mainColumn);

        // Cross-country search bar + Mission date filter.
        var searchRow = new HBoxContainer();
        searchRow.AddThemeConstantOverride("separation", 8);
        mainColumn.AddChild(searchRow);
        _singleSearch = new LineEdit
        {
            PlaceholderText = LocalizationService.Tr("single.search_placeholder"),
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
            CustomMinimumSize = new Vector2(0.0f, 30.0f),
        };
        RegisterFontScale(_singleSearch, 14);
        _singleSearch.TextChanged += OnSingleSearchChanged;
        searchRow.AddChild(_singleSearch);
        _singleSearchClear = new Button
        {
            Text = LocalizationService.Tr("single.search_clear"),
            CustomMinimumSize = new Vector2(68.0f, 30.0f),
            Visible = false,
        };
        RegisterFontScale(_singleSearchClear, 13);
        _singleSearchClear.Pressed += () =>
        {
            _singleSearch.Text = "";
            OnSingleSearchChanged("");
            _countryList.GrabFocus();
        };
        searchRow.AddChild(_singleSearchClear);

        _singleDateOption = new OptionButton
        {
            CustomMinimumSize = new Vector2(220.0f, 30.0f),
            FitToLongestItem = false,
            ClipText = true,
            TextOverrunBehavior = TextServer.OverrunBehavior.TrimEllipsis,
        };
        RegisterFontScale(_singleDateOption, 13);
        PopulateSingleMissionDateOptions();
        _singleDateOption.ItemSelected += OnSingleMissionDateSelected;
        searchRow.AddChild(_singleDateOption);

        // Two-level picker: Level 1 = Countries, Level 2 = Locations grouped by kind.
        var split = new HBoxContainer
        {
            SizeFlagsVertical = SizeFlags.ExpandFill,
            CustomMinimumSize = new Vector2(0.0f, 200.0f),
        };
        split.AddThemeConstantOverride("separation", 12);
        mainColumn.AddChild(split);

        var countryPane = new VBoxContainer
        {
            CustomMinimumSize = new Vector2(240.0f, 0.0f),
            SizeFlagsVertical = SizeFlags.ExpandFill,
        };
        countryPane.AddThemeConstantOverride("separation", 4);
        split.AddChild(countryPane);
        _singleCountryPane = countryPane;

        _singleCountryHeader = new Label { Text = LocalizationService.Tr("single.countries") };
        RegisterFontScale(_singleCountryHeader, 12);
        _singleCountryHeader.AddThemeColorOverride("font_color", new Color(0.65f, 0.76f, 0.68f));
        countryPane.AddChild(_singleCountryHeader);

        _countryList = new ItemList
        {
            SizeFlagsVertical = SizeFlags.ExpandFill,
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
            AllowRmbSelect = false,
        };
        RegisterFontScale(_countryList, 14);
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
        RegisterFontScale(_locationHeader, 12);
        _locationHeader.AddThemeColorOverride("font_color", new Color(0.65f, 0.76f, 0.68f));
        locationPane.AddChild(_locationHeader);

        _locationList = new ItemList
        {
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
            SizeFlagsVertical = SizeFlags.ExpandFill,
            AllowRmbSelect = false,
        };
        RegisterFontScale(_locationList, 14);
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
        RegisterFontScale(_locationDetail, 12);
        _locationDetail.AddThemeColorOverride("font_color", new Color(0.75f, 0.84f, 0.76f));
        mainColumn.AddChild(_locationDetail);
    }

    private void BuildSinglePlayerForcesAndAltitudeRow(VBoxContainer parent)
    {
        var forcesRow = new HBoxContainer();
        forcesRow.AddThemeConstantOverride("separation", 12);
        parent.AddChild(forcesRow);

        var banditsBox = new VBoxContainer { CustomMinimumSize = new Vector2(128.0f, 0.0f) };
        banditsBox.AddThemeConstantOverride("separation", 2);
        forcesRow.AddChild(banditsBox);
        _singleBanditsLabel = new Label { Text = LocalizationService.Tr("single.bandits") };
        RegisterFontScale(_singleBanditsLabel, 12);
        _singleBanditsLabel.AddThemeColorOverride("font_color", new Color(0.72f, 0.78f, 0.72f));
        banditsBox.AddChild(_singleBanditsLabel);
        _singleBanditsSpin = new SpinBox
        {
            MinValue = SinglePlayerMissionSettingsModel.MinBandits,
            MaxValue = SinglePlayerMissionSettingsModel.MaxBandits,
            Step = 1,
            Rounded = true,
            Value = _selectedBandits,
            CustomMinimumSize = new Vector2(128.0f, 30.0f),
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

        var alliesBox = new VBoxContainer { CustomMinimumSize = new Vector2(128.0f, 0.0f) };
        alliesBox.AddThemeConstantOverride("separation", 2);
        forcesRow.AddChild(alliesBox);
        _singleAlliesLabel = new Label { Text = LocalizationService.Tr("single.allies") };
        RegisterFontScale(_singleAlliesLabel, 12);
        _singleAlliesLabel.AddThemeColorOverride("font_color", new Color(0.72f, 0.78f, 0.72f));
        alliesBox.AddChild(_singleAlliesLabel);
        _singleAlliesSpin = new SpinBox
        {
            MinValue = SinglePlayerMissionSettingsModel.MinAllies,
            MaxValue = SinglePlayerMissionSettingsModel.MaxAllies,
            Step = 1,
            Rounded = true,
            Value = _selectedAllies,
            CustomMinimumSize = new Vector2(128.0f, 30.0f),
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
        RegisterFontScale(_singleAltitudeLabel, 12);
        _singleAltitudeLabel.AddThemeColorOverride("font_color", new Color(0.72f, 0.78f, 0.72f));
        altBox.AddChild(_singleAltitudeLabel);

        var altControlsRow = new HBoxContainer();
        altControlsRow.AddThemeConstantOverride("separation", 8);
        altBox.AddChild(altControlsRow);

        _singleAltitudeOption = new OptionButton
        {
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
            CustomMinimumSize = new Vector2(180.0f, 30.0f),
        };
        RegisterFontScale(_singleAltitudeOption, 14);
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
            CustomMinimumSize = new Vector2(124.0f, 30.0f),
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
            CustomMinimumSize = new Vector2(118.0f, 36.0f),
        };
        RegisterFontScale(back, 14);
        back.Pressed += Back;
        actions.AddChild(back);
        _singleBackButton = back;

        var configure = new Button
        {
            Text = LocalizationService.Tr("single.settings_theatre"),
            CustomMinimumSize = new Vector2(170.0f, 36.0f),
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
            CustomMinimumSize = new Vector2(120.0f, 36.0f),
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
        UiAccessibility.WireHorizontalChain(new Control[] { _singleEraOption, _singleTheatreOption });
        UiAccessibility.WireHorizontalChain(new Control[] { _singleAircraftSetupButton, _singleWeatherSetupButton });
        UiAccessibility.WireHorizontalChain(new Control[] { _singleScenarioOption, _singleAlternativeOption });
        UiAccessibility.WireHorizontalChain(new Control[] { _singleBanditsSpin, _singleAlliesSpin, _singleAltitudeOption, _singleAltitudeSpin });
        UiAccessibility.WireHorizontalChain(new Control[] { _singleSearch, _singleSearchClear, _singleDateOption });
        UiAccessibility.WireHorizontalChain(new Control[] { _countryList, _locationList });
        UiAccessibility.WireHorizontalChain(new Control[] { _singleBackButton, _singleSettingsButton, _singleMissionsButton, _singleMapEditorButton, _singleFlyButton }, wrap: true);

        _singleEraOption.FocusNeighborTop = _singleBackButton.GetPath();
        _singleEraOption.FocusNeighborBottom = _singleAircraftSetupButton.GetPath();
        _singleTheatreOption.FocusNeighborTop = _singleFlyButton.GetPath();
        _singleTheatreOption.FocusNeighborBottom = _singleWeatherSetupButton.GetPath();

        _singleAircraftSetupButton.FocusNeighborTop = _singleEraOption.GetPath();
        _singleAircraftSetupButton.FocusNeighborBottom = _singleScenarioOption.GetPath();
        _singleWeatherSetupButton.FocusNeighborTop = _singleTheatreOption.GetPath();
        _singleWeatherSetupButton.FocusNeighborBottom = _singleAlternativeOption.GetPath();

        _singleScenarioOption.FocusNeighborTop = _singleAircraftSetupButton.GetPath();
        _singleScenarioOption.FocusNeighborBottom = _singleBanditsSpin.GetPath();
        _singleAlternativeOption.FocusNeighborTop = _singleWeatherSetupButton.GetPath();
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
        _singleBackButton.FocusNeighborBottom = _singleEraOption.GetPath();
        _singleSettingsButton.FocusNeighborBottom = _singleEraOption.GetPath();
        _singleFlyButton.FocusNeighborBottom = _singleTheatreOption.GetPath();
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

        bool keepUniversalGlobe = TheatreCatalog.IsUniversalGlobe(GameSettings.Theatre);
        if (!keepUniversalGlobe && location.RequiredTheatre.Length > 0)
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
        LaunchConfig.TimeOfDayUtcHours = launchTimeUtc;
        LaunchConfig.MissionDate = _selectedMissionDate;
        LaunchConfig.Bandits = mapEditor ? 0 : _selectedBandits;
        LaunchConfig.Allies = mapEditor ? 0 : _selectedAllies;
        LaunchConfig.StartAltitudeAglMeters = mapEditor ? null : _selectedStartAltitudeM;
        LaunchConfig.Globe = location.GlobeOnly || keepUniversalGlobe;
        LaunchConfig.MapEditor = mapEditor;
        HideSinglePlayer();
        HideSinglePlayerWeather();
        HideSinglePlayerAircraft();
        string loadingTitle = scenario.Id == SingleMissionScenarioId.FreeFlight
            ? location.Label
            : $"{LocalizedScenarioDisplayName(scenario)} — {location.Label}";
        LoadingScreen.Go("res://scenes/Main.tscn", loadingTitle, SinglePlayerDetail());
    }

    private void RestoreSinglePlayerSettingsFromGameSettings()
    {
        AircraftEra aircraftEra = AircraftRegistry.FindById(GameSettings.PlayerAircraft)?.Era
            ?? AircraftFactionResolver.ResolveEra(GameSettings.PlayerAircraft);
        _selectedEra = GameSettings.HasSavedSingleEra
            ? GameSettings.SingleEra
            : aircraftEra;
        if (aircraftEra != _selectedEra)
        {
            GameSettings.PlayerAircraft = AircraftCatalog.ResolveAircraftForEra(
                AircraftRegistry.All, _selectedEra, null);
        }

        _lastAircraftByEra[_selectedEra] = GameSettings.PlayerAircraft;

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

        _selectedTimeReference = GameSettings.SingleTimeReference;
        _selectedTimePresetId = GameSettings.SingleTimePresetId ?? "";

        if (TimeOfDayModel.TryParseUtcHours(ReadOption("--time-of-day"), out double cliHours))
        {
            _selectedTimeOfDayHours = cliHours;
            _selectedTimePresetId = "";
        }
        else
        {
            _selectedTimeOfDayHours = TimeOfDayModel.ClampUtcHours(GameSettings.SingleTimeOfDayHours);
            if (_selectedTimeOfDayHours >= 24.0)
            {
                _selectedTimeOfDayHours = 0.0;
            }

            if (string.IsNullOrEmpty(_selectedTimePresetId))
            {
                int match = TimeOfDayModel.FindPresetIndexForHours(_selectedTimeOfDayHours);
                if (match >= 0)
                {
                    _selectedTimePresetId = TimeOfDayModel.Presets[match].Id;
                }
            }
        }
    }

    private void SaveSinglePlayerSettings(bool force = false)
    {
        if (!force && (_syncingSinglePlayer || _syncingSettings))
        {
            return;
        }

        GameSettings.SingleEra = _selectedEra;
        GameSettings.HasSavedSingleEra = true;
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
        GameSettings.SingleTimeReference = _selectedTimeReference;
        GameSettings.SingleTimePresetId = _selectedTimePresetId;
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

        SyncEraPickers();
        SyncAircraftPickers();
        RefreshAircraftDialogDetails(reloadPreview: false);
        string aircraftName = AircraftRegistry.DisplayNameFor(GameSettings.PlayerAircraft);
        string loadout = string.IsNullOrEmpty(GameSettings.PlayerLoadout)
            ? LocalizationService.Tr("single.loadout_none")
            : GameSettings.PlayerLoadout;
        string weatherLabel = LocalizedWeatherDisplayNameById(_selectedWeather);
        string timeLabel = FormatMissionTimeSummary();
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
            UpdateWeatherDialogLocationBanner();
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
