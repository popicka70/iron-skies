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

/// <summary>
/// Main scene menu. Also dispatches CLI arguments so the same executable can run
/// single-player scenes, a dedicated server, or a client.
/// </summary>
public sealed partial class Launcher : Control
{
    private LineEdit _address = null!;
    private LineEdit _port = null!;
    private LineEdit _password = null!;
    private Label _status = null!;
    private ItemList _servers = null!;
    private Label _scanStatus = null!;
    private Control _settingsOverlay = null!;
    private Control _missionsOverlay = null!;
    private Control _singleOverlay = null!;
    private PanelContainer _singlePanel = null!;
    private Label _singleStatus = null!;
    private OptionButton _singleAircraftOption = null!;
    private OptionButton _singleLoadoutOption = null!;
    private Label _singleTheatreLabel = null!;
    private OptionButton _singleTheatreOption = null!;
    private Control _singleMonthBox = null!;
    private Label _singleMonthLabel = null!;
    private OptionButton _singleMonthOption = null!;
    private OptionButton _singleWeatherOption = null!;
    private OptionButton _singleTimeOption = null!;
    private SpinBox _singleTimeSpin = null!;
    private Label _singleWeatherSummary = null!;
    private Control _singleWeatherMapPane = null!;
    private Label _singleWeatherMapHeader = null!;
    private WeatherMapPreview _singleWeatherMapPreview = null!;
    private Label _singleScenarioLabel = null!;
    private OptionButton _singleScenarioOption = null!;
    private Label _singleAlternativeLabel = null!;
    private OptionButton _singleAlternativeOption = null!;
    private Label _singleScenarioSummary = null!;
    private OptionButton _hostMonthOption = null!;
    private OptionButton _hostWeatherOption = null!;
    private Button _hostWeatherMapButton = null!;
    private PanelContainer _hostWeatherMapPanel = null!;
    private Label _hostWeatherMapHeader = null!;
    private WeatherMapPreview _hostWeatherMapPreview = null!;
    private WeatherLoadResult? _weatherLoadResult;
    private string _selectedWeather = "calm";
    private string _selectedHostWeather = "calm";
    private int _selectedWeatherMonth = WeatherPresetHelper.DefaultContinentalMonth;
    private double _selectedTimeOfDayHours = TimeOfDayModel.DefaultUtcHours;
    private string _selectedScenarioId = SingleMissionScenarioModel.DefaultKey;
    private MissionDate? _selectedMissionDate;
    private OptionButton _singleDateOption = null!;
    private bool _syncingWeatherPickers;
    private bool _syncingTimePicker;
    private bool _syncingScenarioPickers;
    private LineEdit _singleSearch = null!;
    private Button _singleSearchClear = null!;
    private Control _singleCountryPane = null!;
    private ItemList _countryList = null!;
    private Label _locationHeader = null!;
    private ItemList _locationList = null!;
    private Label _locationDetail = null!;
    private Button _singleFlyButton = null!;
    private Button _singleMissionsButton = null!;
    private Button _singleMapEditorButton = null!;
    private Button _singleBackButton = null!;
    private Button _singleSettingsButton = null!;
    private Button _mainSingleButton = null!;
    private Button _mainMissionsButton = null!;
    private Button _mainDuelButton = null!;
    private Button _mainGalleryButton = null!;
    private Button _mainHostButton = null!;
    private Button _mainScanButton = null!;
    private Button _mainJoinButton = null!;
    private Button _mainSettingsButton = null!;
    private Control _missionFirstButton = null!;
    private Label _campaignSummaryLabel = null!;
    private ItemList _missionList = null!;
    private Control _missionPreviewPane = null!;
    private Control _missionEditorPane = null!;
    private Label _missionDetailTitle = null!;
    private Label _missionDetailRecord = null!;
    private Label _missionDetailMeta = null!;
    private Label _missionDetailForces = null!;
    private Label _missionDetailObjectives = null!;
    private Label _missionDetailBriefing = null!;
    private Label _missionStatusLabel = null!;
    private Button _missionNewButton = null!;
    private Button _missionEditButton = null!;
    private Button _missionDeleteButton = null!;
    private Button _missionFlyButton = null!;
    private LineEdit _missionEditId = null!;
    private LineEdit _missionEditTitle = null!;
    private OptionButton _missionEditTheatre = null!;
    private OptionButton _missionEditAircraft = null!;
    private OptionButton _missionEditWeather = null!;
    private LineEdit _missionEditLat = null!;
    private LineEdit _missionEditLon = null!;
    private SpinBox _missionEditAlt = null!;
    private SpinBox _missionEditHeading = null!;
    private SpinBox _missionEditBandits = null!;
    private SpinBox _missionEditEscorts = null!;
    private SpinBox _missionEditBombers = null!;
    private SpinBox _missionEditTargets = null!;
    private SpinBox _missionEditTimeLimit = null!;
    private CheckBox _missionObjAirCombat = null!;
    private CheckBox _missionObjStrikeDump = null!;
    private CheckBox _missionObjInterceptBombers = null!;
    private CheckBox _missionObjReturnToBase = null!;
    private LineEdit _missionEditBriefing = null!;
    private Label _missionEditorStatus = null!;
    private readonly List<ScriptedMissionEntry> _missionEntries = new();
    private CampaignProgressModel _campaignProgress = new();
    private string _selectedMissionId = "01-normandy-patrol";
    private Button _mainQuitButton = null!;
    private Label _mainTitleLabel = null!;
    private Label _mainSubtitleLabel = null!;
    private Label _mainHostWeatherLabel = null!;
    private Label _mainLanLabel = null!;
    private Label _mainHintLabel = null!;
    private Label _singleTitleLabel = null!;
    private Label _singleAircraftLabel = null!;
    private Label _singleLoadoutLabel = null!;
    private Label _singleWeatherLabel = null!;
    private Label _singleTimeLabel = null!;
    private Label _singleConditionsLabel = null!;
    private Label _singleCountryHeader = null!;
    private Label? _missionsTitleLabel;
    private Label? _missionsQuickLabel;
    private Button? _missionsQuickStrikeButton;
    private Button? _missionsQuickHuntButton;
    private Button? _missionsQuickBombersButton;
    private Label? _missionsListHeader;
    private Label? _missionEditorHeader;
    private Label? _missionObjLabel;
    private Label? _missionBriefLabel;
    private Button? _missionSaveButton;
    private Button? _missionCancelButton;
    private Button? _missionsBackButton;
    private readonly List<(Label Label, string Key)> _missionEditorFieldLabels = new();
    private Label _settingsTitleLabel = null!;
    private Label _settingsVolLabel = null!;
    private Label _settingsHudScaleLabel = null!;
    private Label _settingsQualityLabel = null!;
    private Label _settingsAntiAliasingLabel = null!;
    private Label _settingsVsyncLabel = null!;
    private Label _settingsFrameRateCapLabel = null!;
    private Label _settingsAircraftLabel = null!;
    private Label _settingsLoadoutLabel = null!;
    private Label _settingsTheatreLabel = null!;
    private Label _settingsAccessHeader = null!;
    private Label _settingsCvLabel = null!;
    private Label _settingsTsLabel = null!;
    private Label _settingsLanguageLabel = null!;
    private OptionButton _languageOption = null!;
    private Label _settingsDiagHeader = null!;
    private CheckButton _crashReportingCheck = null!;
    private CheckButton _autoUpdateCheck = null!;
    private Button _exportDiagnosticButton = null!;
    private Label _diagnosticStatusLabel = null!;
    private Button _settingsBackButton = null!;
    private Label _keysTitleLabel = null!;
    private Label _hotasTitleLabel = null!;
    private Label _hotasDeadzoneLabel = null!;
    private Label _hotasAxesLabel = null!;
    private Label _hotasButtonsLabel = null!;
    private readonly List<Button> _hotasClearButtons = new();
    private Button _settingsHotasButton = null!;
    private Button _settingsKeysButton = null!;
    private Button _keysFirstButton = null!;
    private Button _keysResetButton = null!;
    private Button _keysBackButton = null!;
    private Button _hotasRefreshButton = null!;
    private Button _hotasResetButton = null!;
    private Button _hotasBackButton = null!;
    private ColorRect _background = null!;
    private readonly List<PanelContainer> _overlayPanels = new();
    private readonly List<(Control Control, int BaseFontSize)> _scaledFontControls = new();
    private string _selectedCountry = "";
    private string _selectedStartId = "airfield";
    private bool _syncingAircraftPickers;
    private bool _syncingSettings;
    private HSlider _volumeSlider = null!;
    private Label _volumeValueLabel = null!;
    private CheckButton _fullscreenCheck = null!;
    private OptionButton _aircraftOption = null!;
    private OptionButton _loadoutOption = null!;
    private OptionButton _theatreOption = null!;
    private Label _theatreStatus = null!;
    private HSlider _hudScaleSlider = null!;
    private Label _hudScaleValueLabel = null!;
    private CheckButton _invertPitchCheck = null!;
    private Label _settingsFovModeLabel = null!;
    private OptionButton _cockpitFovModeOption = null!;
    private CheckBox _headTrackingEnabledCheck = null!;
    private Label _headTrackingPortLabel = null!;
    private SpinBox _headTrackingPortSpin = null!;
    private CheckBox _headTracking6DofCheck = null!;
    private CheckBox _cockpitCameraShakeCheck = null!;
    private CheckBox _armoredGlassRefractionCheck = null!;
    private OptionButton _graphicsQualityOption = null!;
    private OptionButton _antiAliasingOption = null!;
    private OptionButton _vsyncOption = null!;
    private OptionButton _frameRateCapOption = null!;
    private OptionButton _colorVisionOption = null!;
    private CheckButton _highContrastCheck = null!;
    private CheckButton _visualCaptionsCheck = null!;
    private HSlider _uiTextScaleSlider = null!;
    private Label _uiTextScaleValueLabel = null!;
    private Control _keysOverlay = null!;
    private Label _keysStatus = null!;
    private ScrollContainer _keysScroll = null!;
    private readonly Dictionary<FlightAction, Button> _keyButtons = new();
    private FlightAction? _rebindAction;
    private Button? _rebindButton;

    private Control _hotasOverlay = null!;
    private Label _hotasDevices = null!;
    private Label _hotasStatus = null!;
    private HSlider _hotasDeadzone = null!;
    private ScrollContainer _hotasScroll = null!;
    private readonly Dictionary<HotasAxis, Button> _hotasAxisButtons = new();
    private readonly Dictionary<HotasAxis, CheckButton> _hotasInvertChecks = new();
    private readonly Dictionary<HotasAxis, Button> _hotasCalibrateButtons = new();
    private readonly Dictionary<HotasButton, Button> _hotasButtonButtons = new();
    private readonly LauncherNavigation _navigation = new();
    private HotasAxis? _awaitingHotasAxis;
    private HotasButton? _awaitingHotasButton;
    private Button? _hotasBindingButton;
    private HotasAxis? _calibratingAxis;
    private Button? _calibratingButton;
    private double _calibrationMin;
    private double _calibrationMax;
    private ServerProcessManager? _serverProcess;

    private PacketPeerUdp? _browserSocket;
    private double _scanRemaining;
    private bool _lanScanActive;
    private bool _silentScan;
    private LineEdit _registryUrlInput = null!;
    private OptionButton _serverSourceFilterOption = null!;
    private ServerSourceFilter _serverSourceFilter = ServerSourceFilter.All;
    private CancellationTokenSource? _registryCts;
    private Task<RegistryFetchResult>? _registryFetchTask;
    private Task<UpdateCheckResult>? _updateCheckCliTask;
    private bool _registryFetchError;
    private bool _registryInvalidUrl;
    private sealed record FoundServer(
        string Name,
        string Address,
        int Port,
        int Players,
        int MaxPlayers,
        bool HasPassword,
        bool Whitelist,
        string Theatre,
        string WeatherPreset,
        string Version,
        ServerSource Source);

    private readonly Dictionary<string, FoundServer> _found = new();

    public override void _Ready()
    {
        UiInputSanitizer.SanitizeInputMap();
        SetAnchorsPreset(LayoutPreset.FullRect);
        GameSettings.Load();
        GameSettings.ApplyCommandLineOverrides(OS.GetCmdlineUserArgs());
        CrashReporterService.Initialize();
        LocalizationService.ApplyFromSettings();
        GameSettings.ApplyAudio();
        GameSettings.ApplyDisplay();

        string? diagnosticBundleDir = ReadOption("--write-diagnostic-bundle");
        if (diagnosticBundleDir is not null)
        {
            CrashReporterService.RecordEvent(0.0, DiagnosticSeverity.Info, "cli", "write_diagnostic_bundle");
            DiagnosticExportResult exportResult = CrashReporterService.ExportDiagnosticBundle(
                diagnosticBundleDir,
                reason: "cli_diagnostic_bundle",
                mode: "cli");
            if (exportResult.Ok)
            {
                GD.Print($"[diagnostics] status=ok json={exportResult.JsonPath} summary={exportResult.SummaryPath}");
                GetTree().Quit(0);
            }
            else
            {
                GD.PushError($"[diagnostics] status=error error={exportResult.ErrorMessage}");
                GetTree().Quit(1);
            }

            return;
        }

        string? updateCheckUrl = ReadOption("--check-update-url");
        if (updateCheckUrl is not null)
        {
            _updateCheckCliTask = CrashReporterService.FetchAndEvaluateUpdateAsync(updateCheckUrl);
            return;
        }

        // Command-line dispatch (exported builds use the same executable).
        if (HasFlag("--server") || ReadOption("--connect") is not null)
        {
            LoadingScreen.Go("res://scenes/Multiplayer.tscn",
                HasFlag("--server")
                    ? LocalizationService.Tr("mp.starting_server")
                    : LocalizationService.Tr("mp.joining_title"),
                ReadOption("--connect") ?? "");
            return;
        }

        if (HasFlag("--gallery"))
        {
            LoadingScreen.Go("res://scenes/Gallery.tscn", LocalizationService.Tr("menu.aircraft_gallery"));
            return;
        }

        if (!HasFlag("--host")
            && LauncherCommandLine.StartsMainScene(OS.GetCmdlineUserArgs()))
        {
            LoadingScreen.Go("res://scenes/Main.tscn", LocalizationService.Tr("menu.title"), SinglePlayerDetail());
            return;
        }

        if (HasFlag("--scan-servers"))
        {
            _silentScan = true;
            StartScan();
            return;
        }

        _selectedWeatherMonth = WeatherPresetHelper.ClampMonthSetting(GameSettings.WeatherMonth);
        string initialWeather = ReadOption("--weather") ?? LaunchConfig.Weather;
        if (!string.IsNullOrWhiteSpace(initialWeather))
        {
            _selectedWeather = initialWeather;
            _selectedHostWeather = initialWeather;
        }
        if (TimeOfDayModel.TryParseUtcHours(ReadOption("--time-of-day"), out double cliHours))
        {
            _selectedTimeOfDayHours = cliHours;
        }
        else if (LaunchConfig.TimeOfDayUtcHours is double launchHours)
        {
            _selectedTimeOfDayHours = TimeOfDayModel.ClampUtcHours(launchHours);
        }

        BuildUi();
        StartScan();

        // --display-settings-selftest <vsync>:<cap> (e.g. adaptive:half_refresh): picks the entries in the
        // VSync and Frame-rate limit option buttons exactly as a click would, prints the applied engine
        // state and quits (spec 0038 acceptance: settings apply live and persist).
        if (ReadOption("--display-settings-selftest") is { } displaySelfTest)
        {
            RunDisplaySettingsSelfTest(displaySelfTest);
            return;
        }

        if (LaunchConfig.OpenSinglePlayerSetup)
        {
            LaunchConfig.OpenSinglePlayerSetup = false;
            ShowSinglePlayer();
        }
        else if (HasFlag("--open-settings"))
        {
            ShowSettings();
        }
        else if (HasFlag("--open-missions"))
        {
            ShowMissions();
            if (HasFlag("--open-mission-builder"))
            {
                OpenMissionEditor(newMission: true);
            }
        }
        else if (HasFlag("--open-keys"))
        {
            ShowSettings();
            ShowKeys();
        }
        else if (HasFlag("--open-hotas"))
        {
            ShowSettings();
            ShowHotas();
        }
        else if (HasFlag("--open-singleplayer"))
        {
            ShowSinglePlayer();
            if (ReadOption("--single-scenario") is { } reviewScenario
                && SingleMissionScenarioModel.TryParse(reviewScenario, out SingleMissionScenarioSpec reviewSpec))
            {
                SelectSingleScenario(reviewSpec.Key);
            }

            if (ReadOption("--single-country") is { } reviewCountry)
            {
                SelectCountryByName(reviewCountry);
            }

            if (ReadOption("--single-search") is { } reviewSearch)
            {
                _singleSearch.Text = reviewSearch;
                OnSingleSearchChanged(reviewSearch);
            }

            ApplyWeatherMapCliReviewOptions();
        }

        // --loading-shot <png>: capture the loading screen as a region load shows it (review).
        string? loadingShot = ReadOption("--loading-shot");
        if (loadingShot is not null)
        {
            LoadingScreen.Hold("Normandy — Carpiquet", SinglePlayerDetail());
            CaptureScreenshot(loadingShot);
            return;
        }

        string? launcherShot = ReadOption("--launcher-shot");
        if (launcherShot is not null)
        {
            CaptureScreenshot(launcherShot);
            return;
        }

        if (HasFlag("--host"))
        {
            OnHostPressed();
        }
        else if (_navigation.Current == LauncherScreen.MainMenu && _mainSingleButton is not null)
        {
            _mainSingleButton.CallDeferred(Control.MethodName.GrabFocus);
        }
    }

    private void RegisterFontScale(Control control, int baseFontSize)
    {
        _scaledFontControls.Add((control, baseFontSize));
        control.AddThemeFontSizeOverride(
            "font_size", UiAccessibility.ScaledFontSize(baseFontSize, GameSettings.UiTextScale));
    }

    private void ApplyAccessibilityTheme()
    {
        AccessibilityPalette palette = GameSettings.CurrentPalette;
        Theme = UiAccessibility.BuildMenuTheme(
            GameSettings.ColorVision, GameSettings.UiTextScale, GameSettings.HudHighContrast);

        if (_background is not null)
        {
            _background.Color = GameSettings.HudHighContrast
                ? new Color(0.02f, 0.03f, 0.045f)
                : new Color(0.035f, 0.055f, 0.075f);
        }

        StyleBoxFlat panelStyle = UiAccessibility.CreatePanelStyle(
            palette, GameSettings.HudHighContrast, 24.0f, 18.0f);
        for (int i = 0; i < _overlayPanels.Count; i++)
        {
            _overlayPanels[i].AddThemeStyleboxOverride("panel", panelStyle);
        }

        for (int i = 0; i < _scaledFontControls.Count; i++)
        {
            (Control ctrl, int baseSize) = _scaledFontControls[i];
            ctrl.AddThemeFontSizeOverride(
                "font_size", UiAccessibility.ScaledFontSize(baseSize, GameSettings.UiTextScale));
        }
    }

    private void BuildUi()
    {
        _background = new ColorRect { Color = new Color(0.035f, 0.055f, 0.075f) };
        _background.SetAnchorsPreset(LayoutPreset.FullRect);
        AddChild(_background);

        var box = new VBoxContainer
        {
            AnchorLeft = 0.5f,
            AnchorTop = 0.5f,
            AnchorRight = 0.5f,
            AnchorBottom = 0.5f,
            OffsetLeft = -270.0f,
            OffsetTop = -425.0f,
            OffsetRight = 270.0f,
            OffsetBottom = 425.0f,
            Alignment = BoxContainer.AlignmentMode.Center,
        };
        box.AddThemeConstantOverride("separation", 5);
        AddChild(box);

        _mainTitleLabel = new Label
        {
            Text = LocalizationService.Tr("menu.title"),
            HorizontalAlignment = HorizontalAlignment.Center,
        };
        RegisterFontScale(_mainTitleLabel, 46);
        _mainTitleLabel.AddThemeColorOverride("font_color", new Color(0.92f, 0.94f, 0.88f));
        box.AddChild(_mainTitleLabel);

        _mainSubtitleLabel = new Label
        {
            Text = LocalizationService.Tr("menu.subtitle"),
            HorizontalAlignment = HorizontalAlignment.Center,
        };
        RegisterFontScale(_mainSubtitleLabel, 16);
        _mainSubtitleLabel.AddThemeColorOverride("font_color", new Color(0.65f, 0.72f, 0.66f));
        box.AddChild(_mainSubtitleLabel);

        box.AddChild(new Control { CustomMinimumSize = new Vector2(0.0f, 6.0f) });

        Button MakeButton(string text)
        {
            var button = new Button
            {
                Text = text,
                CustomMinimumSize = new Vector2(440.0f, 36.0f),
            };
            RegisterFontScale(button, 17);
            box.AddChild(button);
            return button;
        }

        _mainSingleButton = MakeButton(LocalizationService.Tr("menu.single_player"));
        _mainSingleButton.Pressed += ShowSinglePlayer;

        _mainMissionsButton = MakeButton(LocalizationService.Tr("menu.missions"));
        _mainMissionsButton.Pressed += ShowMissions;

        _mainDuelButton = MakeButton(LocalizationService.Tr("menu.duel"));
        _mainDuelButton.Pressed += () =>
        {
            LaunchConfig.Reset();
            LaunchConfig.Mission = "duel";
            LoadingScreen.Go("res://scenes/Main.tscn", MissionTitle("duel"), SinglePlayerDetail());
        };

        _mainGalleryButton = MakeButton(LocalizationService.Tr("menu.aircraft_gallery"));
        _mainGalleryButton.Pressed +=
            () => LoadingScreen.Go("res://scenes/Gallery.tscn", LocalizationService.Tr("menu.aircraft_gallery"));

        _mainHostButton = MakeButton(LocalizationService.Tr("menu.host_and_play"));
        _mainHostButton.Pressed += OnHostPressed;

        var hostWeatherRow = new HBoxContainer();
        hostWeatherRow.AddThemeConstantOverride("separation", 8);
        box.AddChild(hostWeatherRow);

        _mainHostWeatherLabel = new Label
        {
            Text = LocalizationService.Tr("menu.host_weather"),
            CustomMinimumSize = new Vector2(104.0f, 0.0f),
            SizeFlagsVertical = SizeFlags.ShrinkCenter,
        };
        RegisterFontScale(_mainHostWeatherLabel, 13);
        _mainHostWeatherLabel.AddThemeColorOverride("font_color", new Color(0.72f, 0.78f, 0.72f));
        hostWeatherRow.AddChild(_mainHostWeatherLabel);

        _hostMonthOption = new OptionButton
        {
            CustomMinimumSize = new Vector2(108.0f, 28.0f),
        };
        RegisterFontScale(_hostMonthOption, 13);
        _hostMonthOption.ItemSelected += index =>
        {
            if (_syncingWeatherPickers)
            {
                return;
            }

            SelectWeatherMonth(_hostMonthOption.GetItemMetadata((int)index).AsInt32());
        };
        hostWeatherRow.AddChild(_hostMonthOption);

        _hostWeatherOption = new OptionButton
        {
            CustomMinimumSize = new Vector2(0.0f, 28.0f),
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
        };
        RegisterFontScale(_hostWeatherOption, 14);
        _hostWeatherOption.ItemSelected += index =>
        {
            if (_syncingWeatherPickers)
            {
                return;
            }

            _selectedHostWeather = _hostWeatherOption.GetItemMetadata((int)index).AsString();
            UpdateWeatherOptionTooltip(_hostWeatherOption, _selectedHostWeather);
            RefreshHostWeatherMapPreview();
        };
        hostWeatherRow.AddChild(_hostWeatherOption);

        _hostWeatherMapButton = new Button
        {
            Text = LocalizationService.Tr("weather.map.toggle_button"),
            ToggleMode = true,
            CustomMinimumSize = new Vector2(62.0f, 28.0f),
        };
        RegisterFontScale(_hostWeatherMapButton, 13);
        _hostWeatherMapButton.Toggled += pressed =>
        {
            if (_hostWeatherMapPanel is not null)
            {
                _hostWeatherMapPanel.Visible = pressed && WeatherPresetHelper.IsContinentalTheatre(GameSettings.Theatre);
                if (_hostWeatherMapPanel.Visible)
                {
                    RefreshHostWeatherMapPreview();
                }
            }
        };
        hostWeatherRow.AddChild(_hostWeatherMapButton);

        _mainLanLabel = new Label
        {
            Text = LocalizationService.Tr("menu.servers"),
            HorizontalAlignment = HorizontalAlignment.Center,
        };
        RegisterFontScale(_mainLanLabel, 12);
        _mainLanLabel.AddThemeColorOverride("font_color", new Color(0.55f, 0.62f, 0.58f));
        box.AddChild(_mainLanLabel);

        var registryRow = new HBoxContainer();
        registryRow.AddThemeConstantOverride("separation", 8);
        box.AddChild(registryRow);

        _registryUrlInput = new LineEdit
        {
            Text = GameSettings.RegistryUrl,
            PlaceholderText = LocalizationService.Tr("menu.registry_url_placeholder"),
            CustomMinimumSize = new Vector2(0.0f, 32.0f),
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
        };
        RegisterFontScale(_registryUrlInput, 13);
        _registryUrlInput.TextSubmitted += _ =>
        {
            CommitRegistryUrlSetting();
            StartScan();
        };
        _registryUrlInput.FocusExited += CommitRegistryUrlSetting;
        registryRow.AddChild(_registryUrlInput);

        _serverSourceFilterOption = new OptionButton
        {
            CustomMinimumSize = new Vector2(108.0f, 32.0f),
        };
        RegisterFontScale(_serverSourceFilterOption, 13);
        PopulateServerSourceFilterOptions();
        _serverSourceFilterOption.ItemSelected += index =>
        {
            _serverSourceFilter = (ServerSourceFilter)_serverSourceFilterOption.GetItemMetadata((int)index).AsInt32();
            RebuildServerList();
            UpdateScanStatusLabel();
        };
        registryRow.AddChild(_serverSourceFilterOption);

        _servers = new ItemList { CustomMinimumSize = new Vector2(520.0f, 76.0f) };
        RegisterFontScale(_servers, 13);
        _servers.ItemSelected += OnServerSelected;
        box.AddChild(_servers);

        var scanRow = new HBoxContainer();
        scanRow.AddThemeConstantOverride("separation", 10);
        box.AddChild(scanRow);

        _mainScanButton = new Button
        {
            Text = LocalizationService.Tr("menu.refresh_servers"),
            CustomMinimumSize = new Vector2(160.0f, 30.0f),
        };
        RegisterFontScale(_mainScanButton, 14);
        _mainScanButton.Pressed += StartScan;
        scanRow.AddChild(_mainScanButton);

        _scanStatus = new Label
        {
            Text = LocalizationService.Tr("menu.scan_prompt"),
            SizeFlagsVertical = SizeFlags.ShrinkCenter,
        };
        RegisterFontScale(_scanStatus, 13);
        _scanStatus.AddThemeColorOverride("font_color", new Color(0.6f, 0.68f, 0.62f));
        scanRow.AddChild(_scanStatus);

        var row = new HBoxContainer();
        row.AddThemeConstantOverride("separation", 8);
        box.AddChild(row);

        _address = new LineEdit
        {
            Text = "127.0.0.1",
            PlaceholderText = LocalizationService.Tr("menu.address_placeholder"),
            CustomMinimumSize = new Vector2(300.0f, 34.0f),
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
        };
        RegisterFontScale(_address, 14);
        row.AddChild(_address);

        _port = new LineEdit
        {
            Text = LaunchConfig.DefaultPort.ToString(),
            PlaceholderText = LocalizationService.Tr("menu.port_placeholder"),
            CustomMinimumSize = new Vector2(132.0f, 34.0f),
        };
        RegisterFontScale(_port, 14);
        row.AddChild(_port);

        _password = new LineEdit
        {
            Secret = true,
            PlaceholderText = LocalizationService.Tr("menu.password_placeholder"),
            CustomMinimumSize = new Vector2(440.0f, 34.0f),
        };
        RegisterFontScale(_password, 14);
        box.AddChild(_password);

        _mainJoinButton = MakeButton(LocalizationService.Tr("menu.join_server"));
        _mainJoinButton.Pressed += OnJoinPressed;

        _status = new Label
        {
            Text = "",
            HorizontalAlignment = HorizontalAlignment.Center,
        };
        RegisterFontScale(_status, 14);
        _status.AddThemeColorOverride("font_color", new Color(0.85f, 0.75f, 0.55f));
        box.AddChild(_status);

        box.AddChild(new Control { CustomMinimumSize = new Vector2(0.0f, 6.0f) });

        _mainSettingsButton = MakeButton(LocalizationService.Tr("menu.settings"));
        _mainSettingsButton.Pressed += ShowSettings;

        _mainQuitButton = MakeButton(LocalizationService.Tr("menu.quit"));
        _mainQuitButton.Pressed += () => GetTree().Quit();

        _mainHintLabel = new Label
        {
            Text = LocalizationService.Tr("menu.dedicated_hint"),
            HorizontalAlignment = HorizontalAlignment.Center,
        };
        RegisterFontScale(_mainHintLabel, 12);
        _mainHintLabel.AddThemeColorOverride("font_color", new Color(0.45f, 0.52f, 0.48f));
        box.AddChild(_mainHintLabel);

        UiAccessibility.WireVerticalChain(new Control[]
        {
            _mainSingleButton,
            _mainMissionsButton,
            _mainDuelButton,
            _mainGalleryButton,
            _mainHostButton,
            _hostWeatherOption,
            _registryUrlInput,
            _servers,
            _mainScanButton,
            _address,
            _password,
            _mainJoinButton,
            _mainSettingsButton,
            _mainQuitButton,
        }, wrap: true);
        UiAccessibility.WireHorizontalChain(new Control[] { _registryUrlInput, _serverSourceFilterOption }, wrap: false);
        _serverSourceFilterOption.FocusMode = FocusModeEnum.All;
        _serverSourceFilterOption.FocusNeighborTop = _hostWeatherOption.GetPath();
        _serverSourceFilterOption.FocusNeighborBottom = _servers.GetPath();
        UiAccessibility.WireHorizontalChain(new Control[] { _address, _port }, wrap: false);
        _port.FocusMode = FocusModeEnum.All;
        _port.FocusNeighborTop = _mainScanButton.GetPath();
        _port.FocusNeighborBottom = _password.GetPath();

        BuildHostWeatherMapPanel();
        BuildSettingsOverlay();
        BuildMissionsOverlay();
        BuildSinglePlayerOverlay();
        BuildKeysOverlay();
        BuildHotasOverlay();
        RefreshWeatherPresets();
        LocalizationService.LanguageChanged += OnLanguageChanged;
        ApplyAccessibilityTheme();
    }

    private void BuildHostWeatherMapPanel()
    {
        _hostWeatherMapPanel = new PanelContainer
        {
            AnchorLeft = 1.0f,
            AnchorRight = 1.0f,
            AnchorTop = 0.5f,
            AnchorBottom = 0.5f,
            OffsetLeft = -428.0f,
            OffsetRight = -16.0f,
            OffsetTop = -205.0f,
            OffsetBottom = 205.0f,
            Visible = false,
        };
        _overlayPanels.Add(_hostWeatherMapPanel);
        AddChild(_hostWeatherMapPanel);

        var vbox = new VBoxContainer { SizeFlagsVertical = SizeFlags.ExpandFill };
        vbox.AddThemeConstantOverride("separation", 4);
        _hostWeatherMapPanel.AddChild(vbox);

        _hostWeatherMapHeader = new Label
        {
            Text = LocalizationService.Tr("weather.map.host_header"),
            HorizontalAlignment = HorizontalAlignment.Center,
        };
        _hostWeatherMapHeader.AddThemeFontSizeOverride("font_size", 12);
        _hostWeatherMapHeader.AddThemeColorOverride("font_color", new Color(0.68f, 0.84f, 0.90f));
        vbox.AddChild(_hostWeatherMapHeader);

        _hostWeatherMapPreview = new WeatherMapPreview
        {
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
            SizeFlagsVertical = SizeFlags.ExpandFill,
        };
        vbox.AddChild(_hostWeatherMapPreview);
    }

    private void BuildSinglePlayerOverlay()
    {
        _singleOverlay = BuildOverlay();
        _singlePanel = (PanelContainer)_singleOverlay.GetChild(1);
        _singlePanel.OffsetLeft = -470.0f;
        _singlePanel.OffsetRight = 470.0f;
        _singlePanel.OffsetTop = -345.0f;
        _singlePanel.OffsetBottom = 345.0f;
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

        // Month (Europe only) + Weather preset + Time-of-Day picker + condition summary.
        var weatherRow = new HBoxContainer();
        weatherRow.AddThemeConstantOverride("separation", 10);
        content.AddChild(weatherRow);

        var monthBox = new VBoxContainer { CustomMinimumSize = new Vector2(132.0f, 0.0f) };
        monthBox.AddThemeConstantOverride("separation", 2);
        weatherRow.AddChild(monthBox);
        _singleMonthBox = monthBox;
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

        var weatherBox = new VBoxContainer { CustomMinimumSize = new Vector2(248.0f, 0.0f) };
        weatherBox.AddThemeConstantOverride("separation", 2);
        weatherRow.AddChild(weatherBox);
        _singleWeatherLabel = new Label { Text = LocalizationService.Tr("single.weather") };
        _singleWeatherLabel.AddThemeFontSizeOverride("font_size", 12);
        _singleWeatherLabel.AddThemeColorOverride("font_color", new Color(0.72f, 0.78f, 0.72f));
        weatherBox.AddChild(_singleWeatherLabel);
        _singleWeatherOption = new OptionButton
        {
            CustomMinimumSize = new Vector2(248.0f, 30.0f),
        };
        _singleWeatherOption.ItemSelected += index =>
        {
            if (_syncingWeatherPickers)
            {
                return;
            }

            _selectedWeather = _singleWeatherOption.GetItemMetadata((int)index).AsString();
            LaunchConfig.Weather = _selectedWeather;
            RefreshSingleWeatherSummary();
            RefreshSinglePlayerSummary();
        };
        weatherBox.AddChild(_singleWeatherOption);

        var timeBox = new VBoxContainer { CustomMinimumSize = new Vector2(252.0f, 0.0f) };
        timeBox.AddThemeConstantOverride("separation", 2);
        weatherRow.AddChild(timeBox);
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
            if (_syncingTimePicker)
            {
                return;
            }

            double hours = _singleTimeOption.GetItemMetadata((int)index).AsDouble();
            if (hours >= 0.0)
            {
                _selectedTimeOfDayHours = TimeOfDayModel.ClampUtcHours(hours);
                LaunchConfig.TimeOfDayUtcHours = _selectedTimeOfDayHours;
                SyncSingleTimePicker();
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
            if (_syncingTimePicker)
            {
                return;
            }

            _selectedTimeOfDayHours = TimeOfDayModel.ClampUtcHours(value);
            LaunchConfig.TimeOfDayUtcHours = _selectedTimeOfDayHours;
            SyncSingleTimePicker();
            RefreshSinglePlayerSummary();
        };
        timeControlsRow.AddChild(_singleTimeSpin);
        SyncSingleTimePicker();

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
            CustomMinimumSize = new Vector2(0.0f, 210.0f),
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

        // Right column: Windy-style interactive continental weather map (europe-1944 only).
        var weatherMapPane = new VBoxContainer
        {
            CustomMinimumSize = new Vector2(490.0f, 0.0f),
            SizeFlagsVertical = SizeFlags.ExpandFill,
            Visible = false,
        };
        weatherMapPane.AddThemeConstantOverride("separation", 4);
        bodySplit.AddChild(weatherMapPane);
        _singleWeatherMapPane = weatherMapPane;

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
        weatherMapPane.AddChild(_singleWeatherMapPreview);

        _singleStatus = new Label
        {
            Text = "",
            HorizontalAlignment = HorizontalAlignment.Center,
            AutowrapMode = TextServer.AutowrapMode.WordSmart,
        };
        _singleStatus.AddThemeFontSizeOverride("font_size", 12);
        _singleStatus.AddThemeColorOverride("font_color", new Color(0.62f, 0.72f, 0.64f));
        content.AddChild(_singleStatus);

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

        UiAccessibility.WireHorizontalChain(new Control[] { _singleAircraftOption, _singleLoadoutOption, _singleTheatreOption });
        UiAccessibility.WireHorizontalChain(new Control[] { _singleMonthOption, _singleWeatherOption, _singleTimeOption, _singleTimeSpin });
        UiAccessibility.WireHorizontalChain(new Control[] { _singleScenarioOption, _singleAlternativeOption });
        UiAccessibility.WireHorizontalChain(new Control[] { _singleSearch, _singleSearchClear });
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
        _singleScenarioOption.FocusNeighborBottom = _singleSearch.GetPath();
        _singleAlternativeOption.FocusNeighborTop = _singleTimeOption.GetPath();
        _singleAlternativeOption.FocusNeighborBottom = _singleSearch.GetPath();

        _singleSearch.FocusNeighborTop = _singleScenarioOption.GetPath();
        _singleSearch.FocusNeighborBottom = _countryList.GetPath();
        _singleSearchClear.FocusNeighborTop = _singleAlternativeOption.GetPath();
        _singleSearchClear.FocusNeighborBottom = _locationList.GetPath();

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

        SyncAircraftPickers();
    }

    private void PopulateSingleMissionDateOptions()
    {
        if (_singleDateOption is null)
        {
            return;
        }

        _singleDateOption.Clear();
        (string Label, string DateText)[] presets =
        {
            ("All 1940–45 (Sandbox)", ""),
            ("1940-08-15 · Battle of Britain", "1940-08-15"),
            ("1941-06-22 · Barbarossa", "1941-06-22"),
            ("1942-10-23 · El Alamein", "1942-10-23"),
            ("1943-07-10 · Sicily / Kursk", "1943-07-10"),
            ("1944-06-20 · Normandy D-Day", "1944-06-20"),
            ("1945-04-15 · Endgame Europe", "1945-04-15"),
        };
        for (int i = 0; i < presets.Length; i++)
        {
            _singleDateOption.AddItem(presets[i].Label);
            _singleDateOption.SetItemMetadata(i, presets[i].DateText);
        }

        _singleDateOption.Select(0);
    }

    private void OnSingleMissionDateSelected(long index)
    {
        if (_singleDateOption is null || index < 0 || index >= _singleDateOption.ItemCount)
        {
            return;
        }

        string raw = _singleDateOption.GetItemMetadata((int)index).AsString();
        _selectedMissionDate = !string.IsNullOrEmpty(raw) && MissionDate.TryParse(raw, out MissionDate parsed)
            ? parsed
            : null;
        PopulateCountryList();
        if (!string.IsNullOrWhiteSpace(_singleSearch.Text))
        {
            PopulateSearchResults(_singleSearch.Text);
        }
        else
        {
            PopulateLocationsForCountry(_selectedCountry);
        }
    }

    private void PopulateCountryList()
    {
        _countryList.Clear();
        IReadOnlyList<StartLocationEntry> all = TheatreCatalog.StartLocationsForDate(_selectedMissionDate);
        string[] countries = StartLocationCatalog.Countries(all);
        var counts = new Dictionary<string, int>(StringComparer.OrdinalIgnoreCase);
        for (int i = 0; i < all.Count; i++)
        {
            string c = all[i].Country;
            counts[c] = counts.TryGetValue(c, out int n) ? n + 1 : 1;
        }

        int selectedIdx = 0;
        for (int i = 0; i < countries.Length; i++)
        {
            string country = countries[i];
            int idx = _countryList.AddItem($"{country} ({counts[country]})");
            _countryList.SetItemMetadata(idx, country);
            if (string.Equals(country, _selectedCountry, StringComparison.OrdinalIgnoreCase))
            {
                selectedIdx = idx;
            }
        }

        if (_countryList.ItemCount > 0)
        {
            _countryList.Select(selectedIdx);
            _countryList.EnsureCurrentIsVisible();
            _selectedCountry = _countryList.GetItemMetadata(selectedIdx).AsString();
        }
    }

    private void SelectCountryByName(string country)
    {
        for (int i = 0; i < _countryList.ItemCount; i++)
        {
            string name = _countryList.GetItemMetadata(i).AsString();
            if (string.Equals(name, country, StringComparison.OrdinalIgnoreCase))
            {
                _countryList.Select(i);
                _countryList.EnsureCurrentIsVisible();
                OnCountrySelected(i);
                return;
            }
        }
    }

    private void OnCountrySelected(long index)
    {
        if (index < 0 || index >= _countryList.ItemCount)
        {
            return;
        }

        _selectedCountry = _countryList.GetItemMetadata((int)index).AsString();
        PopulateLocationsForCountry(_selectedCountry);
    }

    private void OnSingleSearchChanged(string query)
    {
        bool searching = !string.IsNullOrWhiteSpace(query);
        _singleSearchClear.Visible = searching;
        _singleCountryPane.Visible = !searching;
        if (searching)
        {
            PopulateSearchResults(query);
        }
        else
        {
            PopulateLocationsForCountry(_selectedCountry);
        }
    }

    private void PopulateLocationsForCountry(string country)
    {
        _locationList.Clear();
        StartLocationEntry[] entries = StartLocationCatalog.ForCountry(
            TheatreCatalog.StartLocationsForDate(_selectedMissionDate), country);
        _locationHeader.Text = LocalizationService.Tr(
            "single.locations_country_count",
            country.ToUpperInvariant(),
            entries.Length);

        var counts = new Dictionary<StartLocationKind, int>();
        foreach (StartLocationEntry entry in entries)
        {
            counts[entry.Kind] = counts.TryGetValue(entry.Kind, out int n) ? n + 1 : 1;
        }

        StartLocationKind? currentKind = null;
        int rememberIdx = -1;
        int firstSelectableIdx = -1;
        string rememberedId = LaunchConfig.CurrentStartLocation;

        foreach (StartLocationEntry entry in entries)
        {
            if (currentKind != entry.Kind)
            {
                currentKind = entry.Kind;
                string header =
                    $"── {LocalizedKindGroupLabel(entry.Kind).ToUpperInvariant()} " +
                    $"({counts[entry.Kind]}) ──";
                int headerIdx = _locationList.AddItem(header, selectable: false);
                _locationList.SetItemCustomFgColor(headerIdx, new Color(0.62f, 0.78f, 0.68f));
                _locationList.SetItemMetadata(headerIdx, "");
            }

            int idx = AddLocationListItem(entry, includeCountry: false, rememberedId);
            if (entry.Id == _selectedStartId || (rememberIdx < 0 && entry.Id == rememberedId))
            {
                rememberIdx = idx;
            }

            if (firstSelectableIdx < 0 && !_locationList.IsItemDisabled(idx))
            {
                firstSelectableIdx = idx;
            }
        }

        SelectLocationIndex(rememberIdx >= 0 ? rememberIdx : firstSelectableIdx);
    }

    private void PopulateSearchResults(string query)
    {
        _locationList.Clear();
        StartLocationEntry[] matches = StartLocationCatalog.Search(
            TheatreCatalog.StartLocationsForDate(_selectedMissionDate), query);
        _locationHeader.Text = LocalizationService.Tr(
            "single.search_results_header",
            matches.Length,
            query.Trim());

        if (matches.Length == 0)
        {
            int emptyIdx = _locationList.AddItem(
                LocalizationService.Tr("single.search_no_matches"),
                selectable: false);
            _locationList.SetItemCustomFgColor(emptyIdx, new Color(0.65f, 0.68f, 0.66f));
            _locationList.SetItemMetadata(emptyIdx, "");
            UpdateLocationDetail(null);
            return;
        }

        int rememberIdx = -1;
        int firstSelectableIdx = -1;
        string rememberedId = LaunchConfig.CurrentStartLocation;
        foreach (StartLocationEntry entry in matches)
        {
            int idx = AddLocationListItem(entry, includeCountry: true, rememberedId);
            if (entry.Id == _selectedStartId)
            {
                rememberIdx = idx;
            }

            if (firstSelectableIdx < 0 && !_locationList.IsItemDisabled(idx))
            {
                firstSelectableIdx = idx;
            }
        }

        SelectLocationIndex(rememberIdx >= 0 ? rememberIdx : firstSelectableIdx);
    }

    private int AddLocationListItem(
        StartLocationEntry entry, bool includeCountry, string rememberedId)
    {
        StartLocationAvailability availability = TheatreCatalog.CheckStartAvailability(entry);
        string text = includeCountry
            ? $"{entry.Label}  ·  {entry.Country} ({LocalizedKindSingularLabel(entry.Kind)})"
            : entry.Label;
        if (entry.GlobeOnly)
        {
            text += $"  {LocalizationService.Tr("single.tag_globe")}";
        }

        if (entry.Id == rememberedId)
        {
            text += $"  {LocalizationService.Tr("single.tag_current")}";
        }

        if (!availability.Available)
        {
            text += $"  — {LocalizedDisabledReason(entry, availability)}";
        }

        int idx = _locationList.AddItem(text);
        _locationList.SetItemMetadata(idx, entry.Id);
        if (!availability.Available)
        {
            _locationList.SetItemDisabled(idx, true);
            _locationList.SetItemCustomFgColor(idx, new Color(0.52f, 0.56f, 0.54f));
        }
        else if (entry.Id == rememberedId)
        {
            _locationList.SetItemCustomFgColor(idx, new Color(0.84f, 0.96f, 0.78f));
        }
        else if (entry.GlobeOnly)
        {
            _locationList.SetItemCustomFgColor(idx, new Color(0.76f, 0.88f, 0.96f));
        }

        return idx;
    }

    private void SelectLocationIndex(int index)
    {
        if (index < 0 || index >= _locationList.ItemCount)
        {
            UpdateLocationDetail(null);
            return;
        }

        _locationList.Select(index);
        _locationList.EnsureCurrentIsVisible();
        OnLocationSelected(index);
    }

    private void FocusFirstSelectableLocation()
    {
        if (_locationList.ItemCount == 0)
        {
            return;
        }

        int[] selected = _locationList.GetSelectedItems();
        if (selected.Length == 0)
        {
            for (int i = 0; i < _locationList.ItemCount; i++)
            {
                if (_locationList.IsItemSelectable(i) && !_locationList.IsItemDisabled(i))
                {
                    SelectLocationIndex(i);
                    break;
                }
            }
        }

        _locationList.GrabFocus();
    }

    private void OnLocationSelected(long index)
    {
        if (index < 0 || index >= _locationList.ItemCount)
        {
            UpdateLocationDetail(null);
            return;
        }

        string id = _locationList.GetItemMetadata((int)index).AsString();
        StartLocationEntry? entry = TheatreCatalog.FindStartLocation(id);
        if (entry is not null)
        {
            _selectedStartId = entry.Id;
        }

        SyncSingleAlternativeSelection();
        UpdateLocationDetail(entry);
    }

    private void UpdateLocationDetail(StartLocationEntry? entry)
    {
        if (entry is null)
        {
            _locationDetail.Text = LocalizationService.Tr("single.detail_select_prompt");
            _locationDetail.AddThemeColorOverride("font_color", new Color(0.70f, 0.75f, 0.72f));
            _singleFlyButton.Disabled = true;
            _singleFlyButton.Text = LocalizationService.Tr("single.fly");
            return;
        }

        StartLocationAvailability availability = TheatreCatalog.CheckStartAvailability(entry);
        string latDir = entry.Latitude >= 0 ? "N" : "S";
        string lonDir = entry.Longitude >= 0 ? "E" : "W";
        string altText = entry.Airborne
            ? LocalizationService.Tr(
                "single.detail_airborne",
                entry.AltitudeMeters.ToString("0", CultureInfo.InvariantCulture),
                entry.HeadingDegrees.ToString("000", CultureInfo.InvariantCulture))
            : LocalizationService.Tr("single.detail_runway_start");
        string modeText = entry.GlobeOnly
            ? LocalizationService.Tr("single.detail_globe_auto")
            : entry.RequiresEurope
                ? LocalizationService.Tr("single.detail_europe_theatre")
                : LocalizedTheatreName(GameSettings.Theatre);

        if (!availability.Available)
        {
            _locationDetail.Text = LocalizationService.TrFormat(
                "single.detail_unavailable",
                entry.Label,
                entry.Country,
                LocalizedDisabledReason(entry, availability));
            _locationDetail.AddThemeColorOverride("font_color", new Color(0.92f, 0.72f, 0.45f));
            _singleFlyButton.Disabled = true;
            _singleFlyButton.Text = LocalizationService.Tr("single.unavailable");
            return;
        }

        _locationDetail.Text =
            $"{entry.Label} · {entry.Country} · {Math.Abs(entry.Latitude):F2}°{latDir}, " +
            $"{Math.Abs(entry.Longitude):F2}°{lonDir} · {altText} · {modeText}";
        _singleWeatherMapPreview?.SetSpawnLocation(entry.Latitude, entry.Longitude, entry.Label);
        _locationDetail.AddThemeColorOverride(
            "font_color",
            entry.GlobeOnly
                ? new Color(0.74f, 0.88f, 0.96f)
                : new Color(0.74f, 0.85f, 0.76f));
        _singleFlyButton.Disabled = false;
        SingleMissionScenarioSpec activeScenario = SingleMissionScenarioModel.Resolve(_selectedScenarioId);
        if (activeScenario.Id == SingleMissionScenarioId.FreeFlight)
        {
            _singleFlyButton.Text = entry.GlobeOnly
                ? LocalizationService.Tr("single.fly_from_globe", entry.Label)
                : LocalizationService.Tr("single.fly_from", entry.Label);
        }
        else
        {
            string scenarioName = LocalizedScenarioDisplayName(activeScenario);
            _singleFlyButton.Text = entry.GlobeOnly
                ? LocalizationService.Tr("single.fly_scenario_globe", scenarioName)
                : LocalizationService.Tr("single.fly_scenario", scenarioName);
        }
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

        if (location.RequiresEurope)
        {
            GameSettings.Theatre = TheatreCatalog.EuropeId;
        }

        GameSettings.StartLocation = location.Id;
        GameSettings.Save();
        SingleMissionScenarioSpec scenario = mapEditor
            ? SingleMissionScenarioModel.Default
            : SingleMissionScenarioModel.Resolve(_selectedScenarioId);
        LaunchConfig.Reset();
        LaunchConfig.Scenario = scenario.Key;
        LaunchConfig.Mission = scenario.LaunchMission;
        LaunchConfig.StartLocation = location.Id;
        LaunchConfig.Weather = _selectedWeather;
        LaunchConfig.TimeOfDayUtcHours = _selectedTimeOfDayHours;
        LaunchConfig.MissionDate = _selectedMissionDate;
        LaunchConfig.Globe = location.GlobeOnly;
        LaunchConfig.MapEditor = mapEditor;
        HideSinglePlayer();
        string loadingTitle = scenario.Id == SingleMissionScenarioId.FreeFlight
            ? location.Label
            : $"{LocalizedScenarioDisplayName(scenario)} — {location.Label}";
        LoadingScreen.Go("res://scenes/Main.tscn", loadingTitle, SinglePlayerDetail());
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

    private void PopulateSingleTimeOptions()
    {
        if (_singleTimeOption is null)
        {
            return;
        }

        _singleTimeOption.Clear();
        for (int i = 0; i < TimeOfDayModel.Presets.Length; i++)
        {
            TimeOfDayPreset preset = TimeOfDayModel.Presets[i];
            _singleTimeOption.AddItem(LocalizedTimePresetDisplayName(preset));
            _singleTimeOption.SetItemMetadata(i, preset.UtcHours);
        }

        int customIdx = _singleTimeOption.ItemCount;
        _singleTimeOption.AddItem(LocalizationService.Tr("single.time_custom"));
        _singleTimeOption.SetItemMetadata(customIdx, -1.0);
    }

    private void SyncSingleTimePicker()
    {
        if (_singleTimeOption is null || _singleTimeSpin is null)
        {
            return;
        }

        _syncingTimePicker = true;
        try
        {
            _singleTimeSpin.Value = _selectedTimeOfDayHours;
            int presetIdx = TimeOfDayModel.FindPresetIndexForHours(_selectedTimeOfDayHours);
            _singleTimeOption.Selected = presetIdx >= 0
                ? presetIdx
                : _singleTimeOption.ItemCount - 1;
        }
        finally
        {
            _syncingTimePicker = false;
        }
    }

    private void PopulateSingleScenarioOptions()
    {
        if (_singleScenarioOption is null)
        {
            return;
        }

        _singleScenarioOption.Clear();
        for (int i = 0; i < SingleMissionScenarioModel.All.Length; i++)
        {
            SingleMissionScenarioSpec spec = SingleMissionScenarioModel.All[i];
            _singleScenarioOption.AddItem(LocalizedScenarioDisplayName(spec));
            _singleScenarioOption.SetItemMetadata(i, spec.Key);
        }
    }

    private void PopulateSingleAlternativeOptions(SingleMissionScenarioSpec spec)
    {
        if (_singleAlternativeOption is null)
        {
            return;
        }

        _singleAlternativeOption.Clear();
        for (int i = 0; i < spec.Alternatives.Length; i++)
        {
            ScenarioAlternative alt = spec.Alternatives[i];
            _singleAlternativeOption.AddItem(alt.Label);
            _singleAlternativeOption.SetItemMetadata(i, alt.StartLocationId);
        }

        int customIdx = _singleAlternativeOption.ItemCount;
        _singleAlternativeOption.AddItem(LocalizationService.Tr("single.alternative_custom"));
        _singleAlternativeOption.SetItemMetadata(customIdx, "");
    }

    private void SyncSingleAlternativeSelection()
    {
        if (_singleAlternativeOption is null)
        {
            return;
        }

        SingleMissionScenarioSpec spec = SingleMissionScenarioModel.Resolve(_selectedScenarioId);
        _syncingScenarioPickers = true;
        try
        {
            int altIdx = SingleMissionScenarioModel.FindAlternativeIndex(spec, _selectedStartId);
            _singleAlternativeOption.Selected = altIdx >= 0
                ? altIdx
                : _singleAlternativeOption.ItemCount - 1;
        }
        finally
        {
            _syncingScenarioPickers = false;
        }
    }

    private void SyncSingleScenarioPickers()
    {
        if (_singleScenarioOption is null || _singleAlternativeOption is null)
        {
            return;
        }

        SingleMissionScenarioSpec spec = SingleMissionScenarioModel.Resolve(_selectedScenarioId);
        _selectedScenarioId = spec.Key;
        _syncingScenarioPickers = true;
        try
        {
            for (int i = 0; i < _singleScenarioOption.ItemCount; i++)
            {
                if (string.Equals(_singleScenarioOption.GetItemMetadata(i).AsString(), spec.Key, StringComparison.OrdinalIgnoreCase))
                {
                    _singleScenarioOption.Selected = i;
                    break;
                }
            }

            PopulateSingleAlternativeOptions(spec);
            int altIdx = SingleMissionScenarioModel.FindAlternativeIndex(spec, _selectedStartId);
            _singleAlternativeOption.Selected = altIdx >= 0
                ? altIdx
                : _singleAlternativeOption.ItemCount - 1;
        }
        finally
        {
            _syncingScenarioPickers = false;
        }

        if (_singleScenarioSummary is not null)
        {
            _singleScenarioSummary.Text = LocalizedScenarioSummary(spec);
        }
    }

    private void SelectSingleScenario(string scenarioKey)
    {
        SingleMissionScenarioSpec spec = SingleMissionScenarioModel.Resolve(scenarioKey);
        _selectedScenarioId = spec.Key;
        LaunchConfig.Scenario = spec.Key;

        // If switching to an airfield-specific scenario (Take-off or Approach) while a non-airfield
        // location is selected, jump automatically to the scenario's default airfield preset.
        if (spec.UseApproachGeometry || spec.ForceOnGround)
        {
            StartLocationEntry? current = TheatreCatalog.FindStartLocation(_selectedStartId);
            if (current is null || current.Kind != StartLocationKind.Airfield)
            {
                SelectStartLocationInLists(spec.Alternatives[0].StartLocationId);
            }
        }

        SyncSingleScenarioPickers();
        UpdateLocationDetail(TheatreCatalog.FindStartLocation(_selectedStartId));
        RefreshSinglePlayerSummary();
    }

    private void OnSingleAlternativeSelected(int index)
    {
        if (_singleAlternativeOption is null || index < 0 || index >= _singleAlternativeOption.ItemCount)
        {
            return;
        }

        string startId = _singleAlternativeOption.GetItemMetadata(index).AsString();
        if (string.IsNullOrEmpty(startId))
        {
            return;
        }

        SelectStartLocationInLists(startId);
    }

    private void SelectStartLocationInLists(string startLocationId)
    {
        StartLocationEntry? entry = TheatreCatalog.FindStartLocation(startLocationId);
        if (entry is null)
        {
            return;
        }

        _selectedStartId = entry.Id;
        _selectedCountry = entry.Country;
        if (!string.IsNullOrEmpty(_singleSearch.Text))
        {
            _singleSearch.Text = "";
            _singleSearchClear.Visible = false;
            _singleCountryPane.Visible = true;
        }

        SelectCountryByName(entry.Country);
        SyncSingleAlternativeSelection();
        RefreshSinglePlayerSummary();
    }

    private void ShowSinglePlayer()
    {
        string currentId = LaunchConfig.CurrentStartLocation;
        StartLocationEntry? current = TheatreCatalog.FindStartLocation(currentId)
            ?? TheatreCatalog.FindStartLocation("airfield");
        _selectedStartId = current?.Id ?? "airfield";
        _selectedCountry = current?.Country ?? "France";
        _selectedScenarioId = SingleMissionScenarioModel.Resolve(LaunchConfig.Scenario).Key;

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

        RefreshWeatherPresets();
        SyncSingleTimePicker();
        PopulateCountryList();
        PopulateLocationsForCountry(_selectedCountry);
        SyncSingleScenarioPickers();
        UpdateLocationDetail(TheatreCatalog.FindStartLocation(_selectedStartId));
        RefreshSinglePlayerSummary();

        NavigateTo(LauncherScreen.SinglePlayer);
        if (ReadOption("--launcher-shot") is null)
        {
            _countryList.GrabFocus();
        }
    }

    private void HideSinglePlayer() => _singleOverlay.Visible = false;

    private void BuildHotasOverlay()
    {
        _hotasOverlay = BuildOverlay();
        var panel = (PanelContainer)_hotasOverlay.GetChild(1);
        panel.OffsetLeft = -350.0f;
        panel.OffsetRight = 350.0f;
        panel.OffsetTop = -340.0f;
        panel.OffsetBottom = 340.0f;
        var content = (VBoxContainer)panel.GetChild(0);
        content.AddThemeConstantOverride("separation", 6);

        _hotasTitleLabel = new Label
        {
            Text = LocalizationService.Tr("settings.hotas_title"),
            HorizontalAlignment = HorizontalAlignment.Center,
        };
        _hotasTitleLabel.AddThemeFontSizeOverride("font_size", 22);
        content.AddChild(_hotasTitleLabel);

        _hotasDevices = new Label
        {
            Text = "",
            AutowrapMode = TextServer.AutowrapMode.WordSmart,
            CustomMinimumSize = new Vector2(0.0f, 34.0f),
        };
        _hotasDevices.AddThemeFontSizeOverride("font_size", 12);
        content.AddChild(_hotasDevices);

        var deviceRow = new HBoxContainer();
        deviceRow.AddThemeConstantOverride("separation", 8);
        content.AddChild(deviceRow);
        var refresh = new Button
        {
            Text = LocalizationService.Tr("settings.hotas_refresh"),
            CustomMinimumSize = new Vector2(160.0f, 28.0f),
        };
        RegisterFontScale(refresh, 13);
        refresh.Pressed += RefreshHotas;
        deviceRow.AddChild(refresh);
        _hotasRefreshButton = refresh;

        _hotasDeadzoneLabel = new Label { Text = LocalizationService.Tr("settings.hotas_deadzone") };
        _hotasDeadzoneLabel.SizeFlagsVertical = Control.SizeFlags.ShrinkCenter;
        deviceRow.AddChild(_hotasDeadzoneLabel);
        _hotasDeadzone = new HSlider
        {
            MinValue = 0.02,
            MaxValue = 0.30,
            Step = 0.01,
            Value = GameSettings.HotasDeadzone,
            CustomMinimumSize = new Vector2(180.0f, 22.0f),
            SizeFlagsVertical = Control.SizeFlags.ShrinkCenter,
        };
        _hotasDeadzone.ValueChanged += value =>
        {
            GameSettings.HotasDeadzone = (float)value;
            GameSettings.Save();
        };
        deviceRow.AddChild(_hotasDeadzone);

        var scroll = new ScrollContainer
        {
            CustomMinimumSize = new Vector2(0.0f, 300.0f),
            FollowFocus = true,
            HorizontalScrollMode = ScrollContainer.ScrollMode.Disabled,
        };
        _hotasScroll = scroll;
        content.AddChild(scroll);
        var rows = new VBoxContainer();
        rows.AddThemeConstantOverride("separation", 4);
        scroll.AddChild(rows);

        var hotasVerticalFocus = new List<Control> { refresh };
        UiAccessibility.WireHorizontalChain(new Control[] { refresh, _hotasDeadzone });

        _hotasAxesLabel = new Label { Text = LocalizationService.Tr("settings.hotas_axes_section") };
        rows.AddChild(_hotasAxesLabel);
        foreach (HotasAxis action in Enum.GetValues<HotasAxis>())
        {
            var row = new HBoxContainer();
            row.AddThemeConstantOverride("separation", 6);
            var label = new Label
            {
                Text = HotasInput.AxisLabel(action),
                CustomMinimumSize = new Vector2(96.0f, 0.0f),
                SizeFlagsVertical = Control.SizeFlags.ShrinkCenter,
            };
            row.AddChild(label);

            var bind = new Button
            {
                Text = HotasInput.AxisBindingLabel(action),
                CustomMinimumSize = new Vector2(230.0f, 26.0f),
            };
            HotasAxis captured = action;
            bind.Pressed += () => BeginHotasAxisBind(captured, bind);
            _hotasAxisButtons[action] = bind;
            row.AddChild(bind);

            var invert = new CheckButton
            {
                Text = LocalizationService.Tr("settings.hotas.invert"),
                ButtonPressed = HotasInput.AxisBindings[action].Invert,
            };
            invert.Toggled += pressed =>
            {
                HotasInput.AxisBindings[action].Invert = pressed;
                GameSettings.Save();
            };
            _hotasInvertChecks[action] = invert;
            row.AddChild(invert);

            var calibrate = new Button
            {
                Text = LocalizationService.Tr("settings.hotas.calibrate"),
                CustomMinimumSize = new Vector2(80.0f, 26.0f),
            };
            calibrate.Pressed += () => ToggleCalibration(action, calibrate);
            _hotasCalibrateButtons[action] = calibrate;
            row.AddChild(calibrate);

            var clear = new Button
            {
                Text = LocalizationService.Tr("settings.hotas.clear"),
                CustomMinimumSize = new Vector2(56.0f, 26.0f),
            };
            _hotasClearButtons.Add(clear);
            clear.Pressed += () =>
            {
                HotasInput.ClearAxis(action);
                GameSettings.Save();
                RefreshHotas();
            };
            row.AddChild(clear);
            rows.AddChild(row);
            UiAccessibility.WireHorizontalChain(new Control[] { bind, invert, calibrate, clear });
            hotasVerticalFocus.Add(bind);
        }

        _hotasButtonsLabel = new Label { Text = LocalizationService.Tr("settings.hotas.buttons_section") };
        rows.AddChild(_hotasButtonsLabel);
        foreach (HotasButton action in Enum.GetValues<HotasButton>())
        {
            var row = new HBoxContainer();
            row.AddThemeConstantOverride("separation", 6);
            var label = new Label
            {
                Text = HotasInput.ButtonLabel(action),
                CustomMinimumSize = new Vector2(96.0f, 0.0f),
                SizeFlagsVertical = Control.SizeFlags.ShrinkCenter,
            };
            row.AddChild(label);

            var bind = new Button
            {
                Text = HotasInput.ButtonBindingLabel(action),
                CustomMinimumSize = new Vector2(230.0f, 26.0f),
            };
            HotasButton captured = action;
            bind.Pressed += () => BeginHotasButtonBind(captured, bind);
            _hotasButtonButtons[action] = bind;
            row.AddChild(bind);

            var clear = new Button
            {
                Text = LocalizationService.Tr("settings.hotas.clear"),
                CustomMinimumSize = new Vector2(56.0f, 26.0f),
            };
            _hotasClearButtons.Add(clear);
            clear.Pressed += () =>
            {
                HotasInput.ClearButton(action);
                GameSettings.Save();
                RefreshHotas();
            };
            row.AddChild(clear);
            rows.AddChild(row);
            UiAccessibility.WireHorizontalChain(new Control[] { bind, clear });
            hotasVerticalFocus.Add(bind);
        }

        _hotasStatus = new Label
        {
            Text = LocalizationService.Tr("settings.hotas.hint"),
            HorizontalAlignment = HorizontalAlignment.Center,
        };
        RegisterFontScale(_hotasStatus, 12);
        _hotasStatus.AddThemeColorOverride("font_color", new Color(0.85f, 0.75f, 0.55f));
        content.AddChild(_hotasStatus);

        var bottom = new HBoxContainer();
        bottom.AddThemeConstantOverride("separation", 8);
        content.AddChild(bottom);
        var reset = new Button
        {
            Text = LocalizationService.Tr("settings.hotas.reset"),
            CustomMinimumSize = new Vector2(150.0f, 30.0f),
        };
        RegisterFontScale(reset, 14);
        reset.Pressed += () =>
        {
            HotasInput.ResetAll();
            GameSettings.Save();
            RefreshHotas();
        };
        bottom.AddChild(reset);
        _hotasResetButton = reset;
        var close = new Button
        {
            Text = LocalizationService.Tr("menu.back"),
            CustomMinimumSize = new Vector2(0.0f, 30.0f),
            SizeFlagsHorizontal = Control.SizeFlags.ExpandFill,
        };
        RegisterFontScale(close, 14);
        close.Pressed += Back;
        bottom.AddChild(close);
        _hotasBackButton = close;
        hotasVerticalFocus.Add(reset);
        UiAccessibility.WireVerticalChain(hotasVerticalFocus, wrap: true);
        UiAccessibility.WireHorizontalChain(new Control[] { reset, close });
        close.FocusNeighborTop = hotasVerticalFocus[^2].GetPath();
        close.FocusNeighborBottom = _hotasDeadzone.GetPath();
        _hotasDeadzone.FocusNeighborBottom = hotasVerticalFocus[1].GetPath();
        _hotasDeadzone.FocusNeighborTop = close.GetPath();
        RefreshHotas();
    }

    private void RefreshHotas()
    {
        if (_hotasDevices is null)
        {
            return;
        }

        var devices = HotasInput.Devices();
        if (devices.Count == 0)
        {
            _hotasDevices.Text = LocalizationService.Tr("settings.hotas.no_device");
        }
        else
        {
            var lines = new System.Collections.Generic.List<string>();
            foreach (HotasDevice device in devices)
            {
                lines.Add(LocalizationService.Tr("settings.hotas.device_entry", device.Index, device.Name));
            }

            _hotasDevices.Text = string.Join("   ·   ", lines);
        }

        foreach ((HotasAxis action, Button button) in _hotasAxisButtons)
        {
            button.Text = HotasInput.AxisBindingLabel(action);
            _hotasInvertChecks[action].ButtonPressed =
                HotasInput.AxisBindings[action].Invert;
            _hotasCalibrateButtons[action].Text = _calibratingAxis == action
                ? LocalizationService.Tr("settings.hotas.stop")
                : LocalizationService.Tr("settings.hotas.calibrate");
        }

        foreach ((HotasButton action, Button button) in _hotasButtonButtons)
        {
            button.Text = HotasInput.ButtonBindingLabel(action);
        }
    }

    private void BeginHotasAxisBind(HotasAxis action, Button button)
    {
        CancelHotasCapture();
        HideKeys();
        _awaitingHotasAxis = action;
        _hotasBindingButton = button;
        button.Text = LocalizationService.Tr("settings.hotas.move_axis");
        _hotasStatus!.Text = LocalizationService.Tr("settings.hotas.move_axis_for", HotasInput.AxisLabel(action));
    }

    private void BeginHotasButtonBind(HotasButton action, Button button)
    {
        CancelHotasCapture();
        HideKeys();
        _awaitingHotasButton = action;
        _hotasBindingButton = button;
        button.Text = LocalizationService.Tr("settings.hotas.press_button");
        _hotasStatus!.Text = LocalizationService.Tr("settings.hotas.press_button_for", HotasInput.ButtonLabel(action));
    }

    private void CancelHotasCapture()
    {
        _awaitingHotasAxis = null;
        _awaitingHotasButton = null;
        _hotasBindingButton = null;
        RefreshHotas();
    }

    private void ToggleCalibration(HotasAxis action, Button button)
    {
        if (_calibratingAxis == action)
        {
            if (_calibrationMax - _calibrationMin > 0.1)
            {
                HotasInput.AxisBindings[action].Min = _calibrationMin;
                HotasInput.AxisBindings[action].Max = _calibrationMax;
                GameSettings.Save();
                _hotasStatus!.Text = LocalizationService.TrFormat(
                    "settings.hotas.calibrated",
                    HotasInput.AxisLabel(action),
                    _calibrationMin.ToString("F2", CultureInfo.InvariantCulture),
                    _calibrationMax.ToString("F2", CultureInfo.InvariantCulture));
            }
            else
            {
                _hotasStatus!.Text = LocalizationService.Tr("settings.hotas.calibration_too_small");
            }

            _calibratingAxis = null;
            _calibratingButton = null;
            RefreshHotas();
            return;
        }

        if (!HotasInput.AxisBindings[action].Bound)
        {
            _hotasStatus!.Text = LocalizationService.Tr("settings.hotas.bind_axis_first");
            return;
        }

        _calibratingAxis = action;
        _calibratingButton = button;
        _calibrationMin = double.MaxValue;
        _calibrationMax = double.MinValue;
        button.Text = LocalizationService.Tr("settings.hotas.stop");
        _hotasStatus!.Text = LocalizationService.Tr("settings.hotas.calibration_prompt", HotasInput.AxisLabel(action));
    }

    private void ShowHotas()
    {
        CancelHotasCapture();
        RefreshHotas();
        NavigateTo(LauncherScreen.Hotas);
    }

    private void HideHotas()
    {
        CancelHotasCapture();
        _calibratingAxis = null;
        _calibratingButton = null;
        _hotasOverlay.Visible = false;
    }

    private void BuildKeysOverlay()
    {
        _keysOverlay = BuildOverlay();
        var keysPanel = (PanelContainer)_keysOverlay.GetChild(1);
        keysPanel.OffsetTop = -310.0f;
        keysPanel.OffsetBottom = 310.0f;
        var content = (VBoxContainer)keysPanel.GetChild(0);
        _keysTitleLabel = new Label
        {
            Text = LocalizationService.Tr("settings.keys_title"),
            HorizontalAlignment = HorizontalAlignment.Center,
        };
        _keysTitleLabel.AddThemeFontSizeOverride("font_size", 22);
        content.AddChild(_keysTitleLabel);

        var scroll = new ScrollContainer
        {
            CustomMinimumSize = new Vector2(0.0f, 380.0f),
            FollowFocus = true,
            HorizontalScrollMode = ScrollContainer.ScrollMode.Disabled,
        };
        _keysScroll = scroll;
        content.AddChild(scroll);
        var grid = new GridContainer { Columns = 2 };
        grid.AddThemeConstantOverride("h_separation", 20);
        grid.AddThemeConstantOverride("v_separation", 6);
        scroll.AddChild(grid);

        var keysFocusChain = new List<Control>();
        foreach (FlightAction action in Enum.GetValues<FlightAction>())
        {
            var actionLabel = new Label
            {
                Text = FlightInput.Label(action),
                SizeFlagsVertical = Control.SizeFlags.ShrinkCenter,
            };
            RegisterFontScale(actionLabel, 14);
            grid.AddChild(actionLabel);
            var button = new Button
            {
                Text = FlightInput.KeyName(action),
                CustomMinimumSize = new Vector2(150.0f, 28.0f),
            };
            RegisterFontScale(button, 13);
            FlightAction captured = action;
            button.Pressed += () => BeginRebind(captured, button);
            _keyButtons[action] = button;
            grid.AddChild(button);
            keysFocusChain.Add(button);
            if (_keysFirstButton is null)
            {
                _keysFirstButton = button;
            }
        }

        _keysStatus = new Label
        {
            Text = "",
            HorizontalAlignment = HorizontalAlignment.Center,
        };
        RegisterFontScale(_keysStatus, 13);
        _keysStatus.AddThemeColorOverride("font_color", new Color(0.85f, 0.75f, 0.55f));
        content.AddChild(_keysStatus);

        var reset = new Button
        {
            Text = LocalizationService.Tr("settings.reset_defaults"),
            CustomMinimumSize = new Vector2(0.0f, 30.0f),
        };
        RegisterFontScale(reset, 14);
        reset.Pressed += () =>
        {
            FlightInput.ResetDefaults();
            GameSettings.Save();
            foreach ((FlightAction action, Button button) in _keyButtons)
            {
                button.Text = FlightInput.KeyName(action);
            }

            _keysStatus!.Text = LocalizationService.Tr("settings.defaults_restored");
        };
        content.AddChild(reset);
        _keysResetButton = reset;

        var close = new Button
        {
            Text = LocalizationService.Tr("menu.back"),
            CustomMinimumSize = new Vector2(0.0f, 34.0f),
        };
        RegisterFontScale(close, 15);
        close.Pressed += Back;
        content.AddChild(close);
        _keysBackButton = close;

        keysFocusChain.Add(reset);
        keysFocusChain.Add(close);
        UiAccessibility.WireVerticalChain(keysFocusChain, wrap: true);
    }

    private void BeginRebind(FlightAction action, Button button)
    {
        _rebindAction = action;
        _rebindButton = button;
        button.Text = LocalizationService.Tr("settings.keys.press_key");
        _keysStatus!.Text = LocalizationService.Tr("settings.keys.press_key_for", FlightInput.Label(action));
    }

    private void ShowKeys()
    {
        foreach ((FlightAction action, Button button) in _keyButtons)
        {
            button.Text = FlightInput.KeyName(action);
        }

        _keysStatus!.Text = "";
        _rebindAction = null;
        _rebindButton = null;
        NavigateTo(LauncherScreen.Keys);
    }

    private void HideKeys()
    {
        _rebindAction = null;
        _rebindButton = null;
        _keysOverlay.Visible = false;
    }

    public override void _Input(InputEvent @event)
    {
        if (_awaitingHotasAxis is not null)
        {
            if (@event is InputEventKey escape && escape.Pressed
                && (escape.Keycode == Key.Escape || escape.PhysicalKeycode == Key.Escape))
            {
                CancelHotasCapture();
                GetViewport().SetInputAsHandled();
                return;
            }

            if (@event is InputEventJoypadMotion motion
                && System.Math.Abs(motion.AxisValue) > 0.35f)
            {
                HotasInput.BindAxis(_awaitingHotasAxis.Value, motion.Device, motion.Axis);
                GameSettings.Save();
                string label = HotasInput.AxisBindingLabel(_awaitingHotasAxis.Value);
                _hotasStatus!.Text = LocalizationService.Tr("settings.hotas.bound_axis", label);
                _awaitingHotasAxis = null;
                _hotasBindingButton = null;
                RefreshHotas();
                GetViewport().SetInputAsHandled();
                return;
            }

            if (@event is InputEventJoypadMotion)
            {
                GetViewport().SetInputAsHandled();
            }

            return;
        }

        if (UiInputSanitizer.ShouldConsumeUiEvent(
                @event, uiActive: true, awaitingHotasAxisBind: false))
        {
            GetViewport().SetInputAsHandled();
            return;
        }

        if (_awaitingHotasButton is not null)
        {
            if (@event is InputEventKey escape && escape.Pressed
                && (escape.Keycode == Key.Escape || escape.PhysicalKeycode == Key.Escape))
            {
                CancelHotasCapture();
                GetViewport().SetInputAsHandled();
                return;
            }

            if (@event is InputEventJoypadButton button && button.Pressed)
            {
                HotasInput.BindButton(_awaitingHotasButton.Value, button.Device,
                    button.ButtonIndex);
                GameSettings.Save();
                _hotasStatus!.Text = LocalizationService.Tr(
                    "settings.hotas.bound_button",
                    HotasInput.ButtonBindingLabel(_awaitingHotasButton.Value));
                _awaitingHotasButton = null;
                _hotasBindingButton = null;
                RefreshHotas();
                GetViewport().SetInputAsHandled();
                return;
            }

            return;
        }

        if (_navigation.Current == LauncherScreen.SinglePlayer
            && _singleSearch is not null
            && _singleSearch.HasFocus()
            && @event is InputEventKey searchEsc && searchEsc.Pressed && !searchEsc.Echo
            && (searchEsc.Keycode == Key.Escape || searchEsc.PhysicalKeycode == Key.Escape))
        {
            if (!string.IsNullOrEmpty(_singleSearch.Text))
            {
                _singleSearch.Text = "";
                OnSingleSearchChanged("");
                _countryList.GrabFocus();
            }
            else
            {
                Back();
            }

            GetViewport().SetInputAsHandled();
            return;
        }

        if (_rebindAction is null || @event is not InputEventKey key || !key.Pressed
            || key.Echo)
        {
            return;
        }

        Key code = key.PhysicalKeycode != Key.None ? key.PhysicalKeycode : key.Keycode;
        if (code == Key.Escape)
        {
            CancelRebind();
            GetViewport().SetInputAsHandled();
            return;
        }

        FlightModifiers modifiers = FlightInput.ModifiersFor(key);
        FlightAction? conflict = FlightInput.Find(_rebindAction.Value, code, modifiers);
        if (conflict is not null)
        {
            _keysStatus!.Text = LocalizationService.Tr(
                "settings.keys.conflict",
                FlightInput.KeyName(conflict.Value),
                FlightInput.Label(conflict.Value));
            CancelRebind();
            GetViewport().SetInputAsHandled();
            return;
        }

        FlightInput.Set(_rebindAction.Value, code, modifiers);
        GameSettings.Save();
        _keyButtons[_rebindAction.Value].Text = FlightInput.KeyName(_rebindAction.Value);
        _keysStatus!.Text = LocalizationService.Tr("settings.keys.saved");
        _rebindAction = null;
        _rebindButton = null;
        GetViewport().SetInputAsHandled();
    }

    public override void _UnhandledInput(InputEvent @event)
    {
        bool back = @event is InputEventKey key && key.Pressed && !key.Echo
            && (key.Keycode == Key.Escape || key.PhysicalKeycode == Key.Escape);
        back |= @event is InputEventJoypadButton button && button.Pressed
            && button.ButtonIndex == JoyButton.Back;
        if (!back || _navigation.Current == LauncherScreen.MainMenu)
        {
            return;
        }

        if (_navigation.Current == LauncherScreen.SinglePlayer
            && _singleSearch is not null
            && !string.IsNullOrEmpty(_singleSearch.Text))
        {
            _singleSearch.Text = "";
            OnSingleSearchChanged("");
            _countryList.GrabFocus();
            GetViewport().SetInputAsHandled();
            return;
        }

        Back();
        GetViewport().SetInputAsHandled();
    }

    private void CancelRebind()
    {
        if (_rebindAction is not null && _rebindButton is not null)
        {
            _rebindButton.Text = FlightInput.KeyName(_rebindAction.Value);
        }

        _rebindAction = null;
        _rebindButton = null;
    }

    private void BuildMissionsOverlay()
    {
        _missionsOverlay = BuildOverlay();
        var panel = (PanelContainer)_missionsOverlay.GetChild(1);
        panel.OffsetLeft = -540.0f;
        panel.OffsetRight = 540.0f;
        panel.OffsetTop = -355.0f;
        panel.OffsetBottom = 355.0f;
        var content = (VBoxContainer)panel.GetChild(0);
        content.AddThemeConstantOverride("separation", 6);

        _missionsTitleLabel = new Label
        {
            Text = LocalizationService.Tr("missions.builder_title"),
            HorizontalAlignment = HorizontalAlignment.Center,
        };
        RegisterFontScale(_missionsTitleLabel, 22);
        content.AddChild(_missionsTitleLabel);

        _campaignSummaryLabel = new Label
        {
            Text = LocalizationService.TrFormat("missions.campaign_summary", 0, 10, 0),
            HorizontalAlignment = HorizontalAlignment.Center,
        };
        RegisterFontScale(_campaignSummaryLabel, 13);
        _campaignSummaryLabel.AddThemeColorOverride("font_color", new Color(0.76f, 0.88f, 0.78f));
        content.AddChild(_campaignSummaryLabel);

        // Quick instant-action sorties (classic strike / hunt / bombers).
        var quickRow = new HBoxContainer();
        quickRow.AddThemeConstantOverride("separation", 8);
        content.AddChild(quickRow);
        _missionsQuickLabel = new Label
        {
            Text = LocalizationService.Tr("missions.quick_sortie"),
            VerticalAlignment = VerticalAlignment.Center,
        };
        RegisterFontScale(_missionsQuickLabel, 12);
        _missionsQuickLabel.AddThemeColorOverride("font_color", new Color(0.70f, 0.76f, 0.72f));
        quickRow.AddChild(_missionsQuickLabel);

        var strike = new Button { Text = LocalizationService.Tr("missions.quick_strike"), CustomMinimumSize = new Vector2(130.0f, 30.0f) };
        RegisterFontScale(strike, 13);
        strike.Pressed += () => StartMission("strike");
        quickRow.AddChild(strike);
        _missionsQuickStrikeButton = strike;

        var hunt = new Button { Text = LocalizationService.Tr("missions.quick_hunt"), CustomMinimumSize = new Vector2(145.0f, 30.0f) };
        RegisterFontScale(hunt, 13);
        hunt.Pressed += () => StartMission("hunt");
        quickRow.AddChild(hunt);
        _missionsQuickHuntButton = hunt;

        var bomber = new Button { Text = LocalizationService.Tr("missions.quick_bombers"), CustomMinimumSize = new Vector2(145.0f, 30.0f) };
        RegisterFontScale(bomber, 13);
        bomber.Pressed += () => StartMission("bombers");
        quickRow.AddChild(bomber);
        _missionsQuickBombersButton = bomber;

        var split = new HBoxContainer
        {
            SizeFlagsVertical = SizeFlags.ExpandFill,
        };
        split.AddThemeConstantOverride("separation", 12);
        content.AddChild(split);

        var leftPane = new VBoxContainer
        {
            CustomMinimumSize = new Vector2(420.0f, 0.0f),
            SizeFlagsVertical = SizeFlags.ExpandFill,
        };
        leftPane.AddThemeConstantOverride("separation", 4);
        split.AddChild(leftPane);

        _missionsListHeader = new Label { Text = LocalizationService.Tr("missions.list_header") };
        RegisterFontScale(_missionsListHeader, 12);
        _missionsListHeader.AddThemeColorOverride("font_color", new Color(0.65f, 0.76f, 0.68f));
        leftPane.AddChild(_missionsListHeader);

        _missionList = new ItemList
        {
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
            SizeFlagsVertical = SizeFlags.ExpandFill,
            AllowRmbSelect = false,
        };
        _missionList.AddThemeFontSizeOverride("font_size", 13);
        _missionList.ItemSelected += OnMissionListSelected;
        _missionList.ItemActivated += _ => StartSelectedScriptedMission();
        leftPane.AddChild(_missionList);
        _missionFirstButton = _missionList;

        var rightPane = new VBoxContainer
        {
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
            SizeFlagsVertical = SizeFlags.ExpandFill,
        };
        rightPane.AddThemeConstantOverride("separation", 6);
        split.AddChild(rightPane);

        // Preview pane.
        var previewPane = new VBoxContainer
        {
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
            SizeFlagsVertical = SizeFlags.ExpandFill,
        };
        previewPane.AddThemeConstantOverride("separation", 8);
        rightPane.AddChild(previewPane);
        _missionPreviewPane = previewPane;

        _missionDetailTitle = new Label
        {
            Text = LocalizationService.Tr("missions.select_prompt"),
            AutowrapMode = TextServer.AutowrapMode.WordSmart,
        };
        RegisterFontScale(_missionDetailTitle, 18);
        previewPane.AddChild(_missionDetailTitle);

        _missionDetailRecord = new Label
        {
            Text = "",
            AutowrapMode = TextServer.AutowrapMode.WordSmart,
        };
        RegisterFontScale(_missionDetailRecord, 13);
        _missionDetailRecord.AddThemeColorOverride("font_color", new Color(0.84f, 0.94f, 0.78f));
        previewPane.AddChild(_missionDetailRecord);

        _missionDetailMeta = new Label
        {
            Text = "",
            AutowrapMode = TextServer.AutowrapMode.WordSmart,
        };
        RegisterFontScale(_missionDetailMeta, 13);
        _missionDetailMeta.AddThemeColorOverride("font_color", new Color(0.75f, 0.84f, 0.78f));
        previewPane.AddChild(_missionDetailMeta);

        _missionDetailForces = new Label
        {
            Text = "",
            AutowrapMode = TextServer.AutowrapMode.WordSmart,
        };
        RegisterFontScale(_missionDetailForces, 13);
        previewPane.AddChild(_missionDetailForces);

        _missionDetailObjectives = new Label
        {
            Text = "",
            AutowrapMode = TextServer.AutowrapMode.WordSmart,
        };
        RegisterFontScale(_missionDetailObjectives, 13);
        _missionDetailObjectives.AddThemeColorOverride("font_color", new Color(0.80f, 0.88f, 0.96f));
        previewPane.AddChild(_missionDetailObjectives);

        _missionDetailBriefing = new Label
        {
            Text = "",
            AutowrapMode = TextServer.AutowrapMode.WordSmart,
            SizeFlagsVertical = SizeFlags.ExpandFill,
        };
        RegisterFontScale(_missionDetailBriefing, 14);
        previewPane.AddChild(_missionDetailBriefing);

        _missionStatusLabel = new Label
        {
            Text = "",
            AutowrapMode = TextServer.AutowrapMode.WordSmart,
        };
        RegisterFontScale(_missionStatusLabel, 12);
        _missionStatusLabel.AddThemeColorOverride("font_color", new Color(0.92f, 0.72f, 0.45f));
        previewPane.AddChild(_missionStatusLabel);

        var builderButtons = new HBoxContainer();
        builderButtons.AddThemeConstantOverride("separation", 8);
        previewPane.AddChild(builderButtons);

        _missionNewButton = new Button { Text = LocalizationService.Tr("missions.new_custom"), CustomMinimumSize = new Vector2(160.0f, 32.0f) };
        RegisterFontScale(_missionNewButton, 13);
        _missionNewButton.Pressed += () => OpenMissionEditor(newMission: true);
        builderButtons.AddChild(_missionNewButton);

        _missionEditButton = new Button { Text = LocalizationService.Tr("missions.edit_clone"), CustomMinimumSize = new Vector2(130.0f, 32.0f) };
        RegisterFontScale(_missionEditButton, 13);
        _missionEditButton.Pressed += () => OpenMissionEditor(newMission: false);
        builderButtons.AddChild(_missionEditButton);

        _missionDeleteButton = new Button { Text = LocalizationService.Tr("missions.delete_custom"), CustomMinimumSize = new Vector2(130.0f, 32.0f) };
        RegisterFontScale(_missionDeleteButton, 13);
        _missionDeleteButton.Pressed += DeleteSelectedCustomMission;
        builderButtons.AddChild(_missionDeleteButton);

        // Inline Create / Edit Mission Builder pane.
        var editorPane = new VBoxContainer
        {
            Visible = false,
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
            SizeFlagsVertical = SizeFlags.ExpandFill,
        };
        editorPane.AddThemeConstantOverride("separation", 6);
        rightPane.AddChild(editorPane);
        _missionEditorPane = editorPane;

        _missionEditorHeader = new Label { Text = LocalizationService.Tr("missions.editor_header") };
        RegisterFontScale(_missionEditorHeader, 15);
        _missionEditorHeader.AddThemeColorOverride("font_color", new Color(0.84f, 0.94f, 0.78f));
        editorPane.AddChild(_missionEditorHeader);

        var grid = new GridContainer { Columns = 4 };
        grid.AddThemeConstantOverride("h_separation", 8);
        grid.AddThemeConstantOverride("v_separation", 6);
        editorPane.AddChild(grid);

        _missionEditId = AddEditorLineField(grid, "missions.editor.id", "custom-normandy-sortie");
        _missionEditTitle = AddEditorLineField(grid, "missions.editor.title", "Custom Normandy Sortie");

        _missionEditTheatre = AddEditorOptionField(grid, "missions.editor.theatre");
        PopulateMissionEditorTheatreOptions();

        _missionEditAircraft = AddEditorOptionField(grid, "missions.editor.aircraft");
        PopulateAircraftOption(_missionEditAircraft);

        _missionEditWeather = AddEditorOptionField(grid, "missions.editor.weather");
        RefreshMissionEditorWeatherOptions();

        _missionEditTimeLimit = AddEditorSpinField(grid, "missions.editor.time_limit", 0, 7200, 30, 900);
        _missionEditLat = AddEditorLineField(grid, "missions.editor.spawn_lat", "49.268483");
        _missionEditLon = AddEditorLineField(grid, "missions.editor.spawn_lon", "-0.357798");
        _missionEditAlt = AddEditorSpinField(grid, "missions.editor.altitude", 0, 12000, 50, 1200);
        _missionEditHeading = AddEditorSpinField(grid, "missions.editor.heading", 0, 359, 5, 0);
        _missionEditBandits = AddEditorSpinField(grid, "missions.editor.bandits", 0, ScriptedMissionCatalog.MaxBandits, 1, 2);
        _missionEditEscorts = AddEditorSpinField(grid, "missions.editor.escorts", 0, ScriptedMissionCatalog.MaxEscorts, 1, 1);
        _missionEditBombers = AddEditorSpinField(grid, "missions.editor.bombers", 0, ScriptedMissionCatalog.MaxBombers, 1, 0);
        _missionEditTargets = AddEditorSpinField(grid, "missions.editor.targets", 0, ScriptedMissionCatalog.MaxStrikeTargets, 1, 0);

        var objRow = new HBoxContainer();
        objRow.AddThemeConstantOverride("separation", 10);
        editorPane.AddChild(objRow);
        _missionObjLabel = new Label { Text = LocalizationService.Tr("missions.editor.objectives") };
        RegisterFontScale(_missionObjLabel, 12);
        objRow.AddChild(_missionObjLabel);
        _missionObjAirCombat = new CheckBox { Text = LocalizationService.Tr("missions.obj.air_combat"), ButtonPressed = true };
        _missionObjStrikeDump = new CheckBox { Text = LocalizationService.Tr("missions.obj.strike_dump") };
        _missionObjInterceptBombers = new CheckBox { Text = LocalizationService.Tr("missions.obj.intercept_bombers") };
        _missionObjReturnToBase = new CheckBox { Text = LocalizationService.Tr("missions.obj.return_to_base"), ButtonPressed = true };
        objRow.AddChild(_missionObjAirCombat);
        objRow.AddChild(_missionObjStrikeDump);
        objRow.AddChild(_missionObjInterceptBombers);
        objRow.AddChild(_missionObjReturnToBase);

        var briefRow = new HBoxContainer();
        briefRow.AddThemeConstantOverride("separation", 8);
        editorPane.AddChild(briefRow);
        _missionBriefLabel = new Label { Text = LocalizationService.Tr("missions.editor.briefing"), CustomMinimumSize = new Vector2(70.0f, 0.0f) };
        RegisterFontScale(_missionBriefLabel, 12);
        briefRow.AddChild(_missionBriefLabel);
        _missionEditBriefing = new LineEdit
        {
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
            PlaceholderText = LocalizationService.Tr("missions.editor.briefing_placeholder"),
        };
        briefRow.AddChild(_missionEditBriefing);

        _missionEditorStatus = new Label
        {
            Text = "",
            AutowrapMode = TextServer.AutowrapMode.WordSmart,
        };
        RegisterFontScale(_missionEditorStatus, 12);
        _missionEditorStatus.AddThemeColorOverride("font_color", new Color(0.95f, 0.72f, 0.45f));
        editorPane.AddChild(_missionEditorStatus);

        var editorActions = new HBoxContainer();
        editorActions.AddThemeConstantOverride("separation", 8);
        editorPane.AddChild(editorActions);
        var saveCustom = new Button { Text = LocalizationService.Tr("missions.editor.save"), CustomMinimumSize = new Vector2(230.0f, 32.0f) };
        RegisterFontScale(saveCustom, 13);
        saveCustom.Pressed += SaveMissionFromEditor;
        editorActions.AddChild(saveCustom);
        _missionSaveButton = saveCustom;
        var cancelEdit = new Button { Text = LocalizationService.Tr("missions.editor.cancel"), CustomMinimumSize = new Vector2(100.0f, 32.0f) };
        RegisterFontScale(cancelEdit, 13);
        cancelEdit.Pressed += CloseMissionEditor;
        editorActions.AddChild(cancelEdit);
        _missionCancelButton = cancelEdit;

        var actions = new HBoxContainer();
        actions.AddThemeConstantOverride("separation", 8);
        content.AddChild(actions);

        var close = new Button { Text = LocalizationService.Tr("menu.back"), CustomMinimumSize = new Vector2(120.0f, 36.0f) };
        RegisterFontScale(close, 15);
        close.Pressed += Back;
        actions.AddChild(close);
        _missionsBackButton = close;

        _missionFlyButton = new Button
        {
            Text = LocalizationService.Tr("missions.fly_selected"),
            CustomMinimumSize = new Vector2(0.0f, 36.0f),
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
            TextOverrunBehavior = TextServer.OverrunBehavior.TrimEllipsis,
        };
        RegisterFontScale(_missionFlyButton, 16);
        _missionFlyButton.Pressed += StartSelectedScriptedMission;
        actions.AddChild(_missionFlyButton);

        UiAccessibility.WireHorizontalChain(new Control[] { strike, hunt, bomber });
        UiAccessibility.WireHorizontalChain(new Control[] { close, _missionFlyButton }, wrap: true);
    }

    private LineEdit AddEditorLineField(GridContainer grid, string labelKey, string initial)
    {
        var label = new Label { Text = LocalizationService.Tr(labelKey) };
        RegisterFontScale(label, 12);
        _missionEditorFieldLabels.Add((label, labelKey));
        grid.AddChild(label);
        var edit = new LineEdit
        {
            Text = initial,
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
            CustomMinimumSize = new Vector2(140.0f, 28.0f),
        };
        grid.AddChild(edit);
        return edit;
    }

    private OptionButton AddEditorOptionField(GridContainer grid, string labelKey)
    {
        var label = new Label { Text = LocalizationService.Tr(labelKey) };
        RegisterFontScale(label, 12);
        _missionEditorFieldLabels.Add((label, labelKey));
        grid.AddChild(label);
        var option = new OptionButton
        {
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
            CustomMinimumSize = new Vector2(140.0f, 28.0f),
        };
        grid.AddChild(option);
        return option;
    }

    private SpinBox AddEditorSpinField(
        GridContainer grid, string labelKey, double min, double max, double step, double value)
    {
        var label = new Label { Text = LocalizationService.Tr(labelKey) };
        RegisterFontScale(label, 12);
        _missionEditorFieldLabels.Add((label, labelKey));
        grid.AddChild(label);
        var spin = new SpinBox
        {
            MinValue = min,
            MaxValue = max,
            Step = step,
            Value = value,
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
            CustomMinimumSize = new Vector2(110.0f, 28.0f),
        };
        grid.AddChild(spin);
        return spin;
    }

    private void PopulateMissionEditorTheatreOptions()
    {
        if (_missionEditTheatre is null)
        {
            return;
        }

        string previous = SelectedMetadata(_missionEditTheatre, ScriptedMissionCatalog.NormandyTheatreId);
        _missionEditTheatre.Clear();
        _missionEditTheatre.AddItem($"{LocalizedTheatreName(ScriptedMissionCatalog.NormandyTheatreId)} ({ScriptedMissionCatalog.NormandyTheatreId})");
        _missionEditTheatre.SetItemMetadata(0, ScriptedMissionCatalog.NormandyTheatreId);
        _missionEditTheatre.AddItem($"{LocalizedTheatreName(ScriptedMissionCatalog.EuropeTheatreId)} ({ScriptedMissionCatalog.EuropeTheatreId})");
        _missionEditTheatre.SetItemMetadata(1, ScriptedMissionCatalog.EuropeTheatreId);
        SelectOptionByMetadata(_missionEditTheatre, previous);
    }

    private void RefreshMissionEditorWeatherOptions()
    {
        if (_missionEditWeather is null)
        {
            return;
        }

        string previous = SelectedMetadata(_missionEditWeather, "clear-summer");
        _missionEditWeather.Clear();
        WeatherLoadResult wx = _weatherLoadResult ?? WeatherPresetDiscovery.Load(logDiagnostics: false);
        IReadOnlyList<WeatherPreset> presets = wx.Library.Presets;
        for (int i = 0; i < presets.Count; i++)
        {
            _missionEditWeather.AddItem(LocalizedWeatherDisplayName(presets[i]));
            _missionEditWeather.SetItemMetadata(i, presets[i].Name);
        }

        SelectOptionByMetadata(_missionEditWeather, previous);
    }

    private void RefreshMissionsOverlay()
    {
        _missionEntries.Clear();
        _missionEntries.AddRange(MissionCatalogLoader.LoadAll(includeCustom: true));
        _campaignProgress = MissionCatalogLoader.LoadCampaignProgress();

        int builtInTotal = 0;
        int builtInCompleted = 0;
        for (int i = 0; i < _missionEntries.Count; i++)
        {
            if (!_missionEntries[i].IsCustom)
            {
                builtInTotal++;
                if (_campaignProgress.IsCompleted(_missionEntries[i].Definition.Id))
                {
                    builtInCompleted++;
                }
            }
        }

        _campaignSummaryLabel.Text = LocalizationService.TrFormat(
            "missions.campaign_summary",
            builtInCompleted,
            builtInTotal,
            _campaignProgress.TotalScore());

        _missionList.Clear();
        bool addedHistoricalHeader = false;
        bool addedCustomHeader = false;
        int selectIndex = -1;
        int firstSelectable = -1;

        for (int i = 0; i < _missionEntries.Count; i++)
        {
            ScriptedMissionEntry entry = _missionEntries[i];
            if (!entry.IsCustom && !addedHistoricalHeader)
            {
                addedHistoricalHeader = true;
                int hdr = _missionList.AddItem(LocalizationService.Tr("missions.section_historical"), selectable: false);
                _missionList.SetItemCustomFgColor(hdr, new Color(0.62f, 0.78f, 0.68f));
                _missionList.SetItemMetadata(hdr, "");
            }
            else if (entry.IsCustom && !addedCustomHeader)
            {
                addedCustomHeader = true;
                int hdr = _missionList.AddItem(LocalizationService.Tr("missions.section_custom"), selectable: false);
                _missionList.SetItemCustomFgColor(hdr, new Color(0.76f, 0.86f, 0.96f));
                _missionList.SetItemMetadata(hdr, "");
            }

            string badge = _campaignProgress.TryGetRecord(entry.Definition.Id, out MissionCompletionRecord rec) && rec.Completed
                ? $"[✓ {rec.BestGrade} {CampaignProgressModel.FormatElapsed(rec.BestTimeSeconds)}] "
                : entry.IsCustom ? LocalizationService.Tr("missions.badge_custom") : "[ ] ";
            string aircraftName = AircraftRegistry.DisplayNameFor(entry.Definition.Aircraft);
            int idx = _missionList.AddItem($"{badge}{entry.Definition.Title}  ({aircraftName})");
            _missionList.SetItemMetadata(idx, entry.Definition.Id);
            if (rec.Completed)
            {
                _missionList.SetItemCustomFgColor(idx, new Color(0.84f, 0.96f, 0.78f));
            }

            if (firstSelectable < 0)
            {
                firstSelectable = idx;
            }

            if (string.Equals(entry.Definition.Id, _selectedMissionId, StringComparison.Ordinal))
            {
                selectIndex = idx;
            }
        }

        int targetIdx = selectIndex >= 0 ? selectIndex : firstSelectable;
        if (targetIdx >= 0)
        {
            _missionList.Select(targetIdx);
            _missionList.EnsureCurrentIsVisible();
            OnMissionListSelected(targetIdx);
        }
        else
        {
            UpdateMissionDetail(null);
        }
    }

    private ScriptedMissionEntry? FindSelectedMissionEntry()
    {
        for (int i = 0; i < _missionEntries.Count; i++)
        {
            if (string.Equals(_missionEntries[i].Definition.Id, _selectedMissionId, StringComparison.Ordinal))
            {
                return _missionEntries[i];
            }
        }

        return null;
    }

    private void OnMissionListSelected(long index)
    {
        if (index < 0 || index >= _missionList.ItemCount)
        {
            UpdateMissionDetail(null);
            return;
        }

        string id = _missionList.GetItemMetadata((int)index).AsString();
        if (string.IsNullOrEmpty(id))
        {
            return;
        }

        _selectedMissionId = id;
        UpdateMissionDetail(FindSelectedMissionEntry());
    }

    private void UpdateMissionDetail(ScriptedMissionEntry? entry)
    {
        if (entry is null)
        {
            _missionDetailTitle.Text = LocalizationService.Tr("missions.none_selected");
            _missionDetailRecord.Text = "";
            _missionDetailMeta.Text = "";
            _missionDetailForces.Text = "";
            _missionDetailObjectives.Text = "";
            _missionDetailBriefing.Text = "";
            _missionStatusLabel.Text = "";
            _missionFlyButton.Disabled = true;
            _missionFlyButton.Text = LocalizationService.Tr("missions.fly_selected");
            _missionEditButton.Disabled = true;
            _missionDeleteButton.Disabled = true;
            return;
        }

        ScriptedMissionDefinition d = entry.Definition;
        string kindTag = entry.IsCustom
            ? LocalizationService.Tr("missions.kind_custom")
            : LocalizationService.Tr("missions.kind_historical");
        _missionDetailTitle.Text = $"{d.Title}  [{kindTag}]";

        if (_campaignProgress.TryGetRecord(d.Id, out MissionCompletionRecord rec) && rec.Completed)
        {
            _missionDetailRecord.Text = LocalizationService.TrFormat(
                "missions.record_completed",
                rec.BestGrade,
                CampaignProgressModel.FormatElapsed(rec.BestTimeSeconds),
                rec.BestScore,
                rec.Completions,
                rec.Attempts);
        }
        else
        {
            _missionDetailRecord.Text = rec.Attempts > 0
                ? LocalizationService.Tr("missions.record_attempts", rec.Attempts)
                : LocalizationService.Tr("missions.record_unflown");
        }

        string latDir = d.SpawnLat >= 0 ? "N" : "S";
        string lonDir = d.SpawnLon >= 0 ? "E" : "W";
        string aircraftName = AircraftRegistry.DisplayNameFor(d.Aircraft);
        _missionDetailMeta.Text = LocalizationService.TrFormat(
            "missions.detail_meta",
            LocalizedTheatreName(d.Theatre),
            aircraftName,
            LocalizedWeatherDisplayNameById(d.Weather),
            $"{Math.Abs(d.SpawnLat):F3}°{latDir}",
            $"{Math.Abs(d.SpawnLon):F3}°{lonDir}",
            d.AltitudeM.ToString("0", CultureInfo.InvariantCulture),
            d.HeadingDeg.ToString("000", CultureInfo.InvariantCulture));

        string timeText = d.TimeLimitS > 0.0
            ? $"{d.TimeLimitS:0} s"
            : LocalizationService.Tr("missions.time_no_limit");
        _missionDetailForces.Text = LocalizationService.TrFormat(
            "missions.detail_forces",
            d.Bandits,
            d.Escorts,
            d.BomberCount,
            d.StrikeTargets,
            timeText);

        var objLabels = new List<string>(d.Objectives.Count);
        for (int i = 0; i < d.Objectives.Count; i++)
        {
            objLabels.Add($"• {ScriptedMissionCatalog.ObjectiveLabel(d.Objectives[i], d)}");
        }
        _missionDetailObjectives.Text =
            LocalizationService.Tr("missions.detail_objectives_header") + "\n" + string.Join("\n", objLabels);
        _missionDetailBriefing.Text = d.Briefing;

        bool theatreInstalled = TheatreCatalog.IsInstalled(d.Theatre);
        _missionStatusLabel.Text = theatreInstalled
            ? ""
            : LocalizationService.Tr("missions.theatre_not_installed_warning", d.Theatre);

        _missionFlyButton.Disabled = false;
        _missionFlyButton.Text = LocalizationService.Tr("missions.fly_mission", d.Title);
        _missionEditButton.Disabled = false;
        _missionDeleteButton.Disabled = !entry.IsCustom;
    }

    private void OpenMissionEditor(bool newMission)
    {
        RefreshMissionEditorWeatherOptions();
        ScriptedMissionDefinition? template = newMission ? null : FindSelectedMissionEntry()?.Definition;
        if (template is null)
        {
            _missionEditId.Text = $"custom-sortie-{_missionEntries.Count + 1}";
            _missionEditTitle.Text = "Custom Normandy Patrol";
            SelectOptionByMetadata(_missionEditTheatre, ScriptedMissionCatalog.NormandyTheatreId);
            SelectOptionByMetadata(_missionEditAircraft, GameSettings.PlayerAircraft);
            SelectOptionByMetadata(_missionEditWeather, "clear-summer");
            _missionEditLat.Text = "49.268483";
            _missionEditLon.Text = "-0.357798";
            _missionEditAlt.Value = 1200.0;
            _missionEditHeading.Value = 0.0;
            _missionEditBandits.Value = 2;
            _missionEditEscorts.Value = 1;
            _missionEditBombers.Value = 0;
            _missionEditTargets.Value = 0;
            _missionEditTimeLimit.Value = 900;
            _missionObjAirCombat.ButtonPressed = true;
            _missionObjStrikeDump.ButtonPressed = false;
            _missionObjInterceptBombers.ButtonPressed = false;
            _missionObjReturnToBase.ButtonPressed = true;
            _missionEditBriefing.Text = "Custom patrol sortie over Normandy.";
        }
        else
        {
            bool isCustom = FindSelectedMissionEntry()?.IsCustom == true;
            _missionEditId.Text = isCustom ? template.Id : $"{template.Id}-custom";
            _missionEditTitle.Text = isCustom ? template.Title : $"{template.Title} (Custom)";
            SelectOptionByMetadata(_missionEditTheatre, template.Theatre);
            SelectOptionByMetadata(_missionEditAircraft, template.Aircraft);
            SelectOptionByMetadata(_missionEditWeather, template.Weather);
            _missionEditLat.Text = template.SpawnLat.ToString("0.######", CultureInfo.InvariantCulture);
            _missionEditLon.Text = template.SpawnLon.ToString("0.######", CultureInfo.InvariantCulture);
            _missionEditAlt.Value = template.AltitudeM;
            _missionEditHeading.Value = template.HeadingDeg;
            _missionEditBandits.Value = template.Bandits;
            _missionEditEscorts.Value = template.Escorts;
            _missionEditBombers.Value = template.BomberCount;
            _missionEditTargets.Value = template.StrikeTargets;
            _missionEditTimeLimit.Value = template.TimeLimitS;
            _missionObjAirCombat.ButtonPressed = template.Objectives.Contains(ScriptedObjectiveKind.AirCombat);
            _missionObjStrikeDump.ButtonPressed = template.Objectives.Contains(ScriptedObjectiveKind.StrikeDump);
            _missionObjInterceptBombers.ButtonPressed = template.Objectives.Contains(ScriptedObjectiveKind.InterceptBombers);
            _missionObjReturnToBase.ButtonPressed = template.Objectives.Contains(ScriptedObjectiveKind.ReturnToBase);
            _missionEditBriefing.Text = template.Briefing;
        }

        _missionEditorStatus.Text = "";
        _missionPreviewPane.Visible = false;
        _missionEditorPane.Visible = true;
    }

    private void CloseMissionEditor()
    {
        _missionEditorPane.Visible = false;
        _missionPreviewPane.Visible = true;
    }

    private void SaveMissionFromEditor()
    {
        if (!double.TryParse(_missionEditLat.Text.Trim(), NumberStyles.Float, CultureInfo.InvariantCulture, out double lat)
            || !double.TryParse(_missionEditLon.Text.Trim(), NumberStyles.Float, CultureInfo.InvariantCulture, out double lon))
        {
            _missionEditorStatus.Text = LocalizationService.Tr("missions.editor.invalid_coords");
            return;
        }

        var objectives = new List<ScriptedObjectiveKind>();
        if (_missionObjAirCombat.ButtonPressed) objectives.Add(ScriptedObjectiveKind.AirCombat);
        if (_missionObjStrikeDump.ButtonPressed) objectives.Add(ScriptedObjectiveKind.StrikeDump);
        if (_missionObjInterceptBombers.ButtonPressed) objectives.Add(ScriptedObjectiveKind.InterceptBombers);
        if (_missionObjReturnToBase.ButtonPressed) objectives.Add(ScriptedObjectiveKind.ReturnToBase);

        var draft = new ScriptedMissionDefinition
        {
            Id = ScriptedMissionCatalog.SanitizeId(_missionEditId.Text),
            Title = _missionEditTitle.Text.Trim(),
            Theatre = SelectedMetadata(_missionEditTheatre, ScriptedMissionCatalog.NormandyTheatreId),
            Aircraft = SelectedMetadata(_missionEditAircraft, AircraftCatalog.DefaultAircraftId),
            Weather = SelectedMetadata(_missionEditWeather, "clear-summer"),
            SpawnLat = lat,
            SpawnLon = lon,
            AltitudeM = _missionEditAlt.Value,
            HeadingDeg = _missionEditHeading.Value,
            Bandits = (int)_missionEditBandits.Value,
            Escorts = (int)_missionEditEscorts.Value,
            BomberCount = (int)_missionEditBombers.Value,
            StrikeTargets = (int)_missionEditTargets.Value,
            TimeLimitS = _missionEditTimeLimit.Value,
            Briefing = _missionEditBriefing.Text.Trim(),
            Objectives = objectives,
        };

        if (!MissionCatalogLoader.SaveCustomMission(draft, out ScriptedMissionDefinition saved, out string error))
        {
            _missionEditorStatus.Text = error;
            return;
        }

        _selectedMissionId = saved.Id;
        CloseMissionEditor();
        RefreshMissionsOverlay();
    }

    private void DeleteSelectedCustomMission()
    {
        ScriptedMissionEntry? entry = FindSelectedMissionEntry();
        if (entry is null || !entry.IsCustom)
        {
            return;
        }

        if (MissionCatalogLoader.DeleteCustomMission(entry.Definition.Id))
        {
            _selectedMissionId = "01-normandy-patrol";
            RefreshMissionsOverlay();
        }
    }

    private static void SelectOptionByMetadata(OptionButton option, string metadata)
    {
        for (int i = 0; i < option.ItemCount; i++)
        {
            if (string.Equals(option.GetItemMetadata(i).AsString(), metadata, StringComparison.Ordinal))
            {
                option.Selected = i;
                return;
            }
        }

        if (option.ItemCount > 0)
        {
            option.Selected = 0;
        }
    }

    private static string SelectedMetadata(OptionButton option, string fallback)
    {
        int idx = option.Selected;
        if (idx < 0 || idx >= option.ItemCount)
        {
            return fallback;
        }

        string value = option.GetItemMetadata(idx).AsString();
        return string.IsNullOrEmpty(value) ? fallback : value;
    }

    private void StartSelectedScriptedMission()
    {
        ScriptedMissionEntry? entry = FindSelectedMissionEntry();
        if (entry is null)
        {
            return;
        }

        ScriptedMissionDefinition m = entry.Definition;
        LaunchConfig.Reset();
        LaunchConfig.MissionId = m.Id;
        LaunchConfig.Aircraft = m.Aircraft;
        LaunchConfig.Weather = m.Weather;
        LaunchConfig.Theatre = m.Theatre;
        LoadingScreen.Go("res://scenes/Main.tscn", m.Title, SinglePlayerDetail());
    }

    private void StartMission(string mission)
    {
        LaunchConfig.Reset();
        LaunchConfig.Mission = mission;
        LoadingScreen.Go("res://scenes/Main.tscn", MissionTitle(mission), SinglePlayerDetail());
    }

    private static string SinglePlayerDetail() => LocalizationService.Tr("loading.building_world");

    private static string MissionTitle(string mission) => mission switch
    {
        "bombers" => LocalizationService.Tr("missions.title.bombers"),
        "hunt" => LocalizationService.Tr("missions.title.hunt"),
        "strike" => LocalizationService.Tr("missions.title.strike"),
        "duel" => LocalizationService.Tr("missions.title.duel"),
        _ => char.ToUpperInvariant(mission[0]) + mission[1..],
    };

    private void ShowMissions()
    {
        RefreshWeatherPresets();
        RefreshMissionsOverlay();
        CloseMissionEditor();
        NavigateTo(LauncherScreen.Missions);
    }

    private void HideMissions()
    {
        _missionsOverlay.Visible = false;
    }

    private Control BuildOverlay()
    {
        var overlay = new Control { Visible = false };
        overlay.SetAnchorsPreset(LayoutPreset.FullRect);
        AddChild(overlay);

        var dim = new ColorRect { Color = new Color(0.0f, 0.0f, 0.0f, 0.68f) };
        dim.SetAnchorsPreset(LayoutPreset.FullRect);
        overlay.AddChild(dim);

        var panel = new PanelContainer
        {
            AnchorLeft = 0.5f,
            AnchorTop = 0.5f,
            AnchorRight = 0.5f,
            AnchorBottom = 0.5f,
            OffsetLeft = -250.0f,
            OffsetTop = -280.0f,
            OffsetRight = 250.0f,
            OffsetBottom = 280.0f,
        };
        _overlayPanels.Add(panel);
        panel.AddThemeStyleboxOverride("panel",
            UiAccessibility.CreatePanelStyle(GameSettings.CurrentPalette, GameSettings.HudHighContrast));
        overlay.AddChild(panel);

        var content = new VBoxContainer();
        content.AddThemeConstantOverride("separation", 12);
        panel.AddChild(content);
        return overlay;
    }

    private void BuildSettingsOverlay()
    {
        _settingsOverlay = new Control { Visible = false };
        _settingsOverlay.SetAnchorsPreset(LayoutPreset.FullRect);
        AddChild(_settingsOverlay);

        var dim = new ColorRect { Color = new Color(0.0f, 0.0f, 0.0f, 0.68f) };
        dim.SetAnchorsPreset(LayoutPreset.FullRect);
        _settingsOverlay.AddChild(dim);

        var panel = new PanelContainer
        {
            AnchorLeft = 0.5f,
            AnchorTop = 0.5f,
            AnchorRight = 0.5f,
            AnchorBottom = 0.5f,
            OffsetLeft = -340.0f,
            OffsetTop = -330.0f,
            OffsetRight = 340.0f,
            OffsetBottom = 330.0f,
        };
        _overlayPanels.Add(panel);
        panel.AddThemeStyleboxOverride("panel",
            UiAccessibility.CreatePanelStyle(GameSettings.CurrentPalette, GameSettings.HudHighContrast));
        _settingsOverlay.AddChild(panel);

        var outer = new VBoxContainer();
        outer.AddThemeConstantOverride("separation", 8);
        panel.AddChild(outer);

        _settingsTitleLabel = new Label
        {
            Text = LocalizationService.Tr("settings.title"),
            HorizontalAlignment = HorizontalAlignment.Center,
        };
        RegisterFontScale(_settingsTitleLabel, 24);
        outer.AddChild(_settingsTitleLabel);

        var scroll = new ScrollContainer
        {
            SizeFlagsVertical = SizeFlags.ExpandFill,
            FollowFocus = true,
            HorizontalScrollMode = ScrollContainer.ScrollMode.Disabled,
        };
        outer.AddChild(scroll);

        var content = new VBoxContainer { SizeFlagsHorizontal = SizeFlags.ExpandFill };
        content.AddThemeConstantOverride("separation", 8);
        scroll.AddChild(content);

        VBoxContainer MakeCol(HBoxContainer row)
        {
            var col = new VBoxContainer { SizeFlagsHorizontal = SizeFlags.ExpandFill };
            col.AddThemeConstantOverride("separation", 3);
            row.AddChild(col);
            return col;
        }

        // Row 1: Master volume | HUD scale
        var slidersRow = new HBoxContainer();
        slidersRow.AddThemeConstantOverride("separation", 16);
        content.AddChild(slidersRow);

        var volCol = MakeCol(slidersRow);
        var volHeader = new HBoxContainer();
        volCol.AddChild(volHeader);
        _settingsVolLabel = new Label
        {
            Text = LocalizationService.Tr("settings.master_volume"),
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
        };
        RegisterFontScale(_settingsVolLabel, 13);
        volHeader.AddChild(_settingsVolLabel);
        _volumeValueLabel = new Label { HorizontalAlignment = HorizontalAlignment.Right };
        RegisterFontScale(_volumeValueLabel, 13);
        volHeader.AddChild(_volumeValueLabel);
        _volumeSlider = new HSlider
        {
            MinValue = 0.0,
            MaxValue = 1.0,
            Step = 0.01,
            Value = GameSettings.MasterVolume,
            CustomMinimumSize = new Vector2(0.0f, 24.0f),
        };
        _volumeSlider.ValueChanged += value =>
        {
            if (_syncingSettings) return;
            GameSettings.MasterVolume = (float)value;
            _volumeValueLabel.Text = $"{Mathf.RoundToInt(GameSettings.MasterVolume * 100.0f)}%";
            GameSettings.ApplyAudio();
            GameSettings.Save();
        };
        volCol.AddChild(_volumeSlider);

        var hudCol = MakeCol(slidersRow);
        var hudHeader = new HBoxContainer();
        hudCol.AddChild(hudHeader);
        _settingsHudScaleLabel = new Label
        {
            Text = LocalizationService.Tr("settings.hud_scale"),
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
        };
        RegisterFontScale(_settingsHudScaleLabel, 13);
        hudHeader.AddChild(_settingsHudScaleLabel);
        _hudScaleValueLabel = new Label { HorizontalAlignment = HorizontalAlignment.Right };
        RegisterFontScale(_hudScaleValueLabel, 13);
        hudHeader.AddChild(_hudScaleValueLabel);
        _hudScaleSlider = new HSlider
        {
            MinValue = 0.8,
            MaxValue = 1.6,
            Step = 0.05,
            Value = GameSettings.HudScale,
            CustomMinimumSize = new Vector2(0.0f, 24.0f),
        };
        _hudScaleSlider.ValueChanged += value =>
        {
            if (_syncingSettings) return;
            GameSettings.HudScale = (float)value;
            _hudScaleValueLabel.Text = $"{Mathf.RoundToInt(GameSettings.HudScale * 100.0f)}%";
            GameSettings.Save();
        };
        hudCol.AddChild(_hudScaleSlider);

        // Row 2: Fullscreen | Invert pitch
        var displayRow = new HBoxContainer();
        displayRow.AddThemeConstantOverride("separation", 16);
        content.AddChild(displayRow);

        _fullscreenCheck = new CheckButton
        {
            Text = LocalizationService.Tr("settings.fullscreen"),
            ButtonPressed = GameSettings.Fullscreen,
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
        };
        RegisterFontScale(_fullscreenCheck, 14);
        _fullscreenCheck.Toggled += pressed =>
        {
            if (_syncingSettings) return;
            GameSettings.Fullscreen = pressed;
            GameSettings.ApplyDisplay();
            GameSettings.Save();
        };
        displayRow.AddChild(_fullscreenCheck);

        _invertPitchCheck = new CheckButton
        {
            Text = LocalizationService.Tr("settings.invert_pitch"),
            ButtonPressed = GameSettings.InvertPitch,
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
        };
        RegisterFontScale(_invertPitchCheck, 14);
        _invertPitchCheck.Toggled += pressed =>
        {
            if (_syncingSettings) return;
            GameSettings.InvertPitch = pressed;
            GameSettings.Save();
        };
        displayRow.AddChild(_invertPitchCheck);

        // Row 2b: Graphics quality | Anti-aliasing | Cockpit FOV control mode
        var qualityFovRow = new HBoxContainer();
        qualityFovRow.AddThemeConstantOverride("separation", 16);
        content.AddChild(qualityFovRow);

        var qualityCol = MakeCol(qualityFovRow);
        _settingsQualityLabel = new Label { Text = LocalizationService.Tr("settings.graphics_quality") };
        RegisterFontScale(_settingsQualityLabel, 13);
        qualityCol.AddChild(_settingsQualityLabel);
        _graphicsQualityOption = new OptionButton { CustomMinimumSize = new Vector2(0.0f, 30.0f) };
        RegisterFontScale(_graphicsQualityOption, 14);
        PopulateGraphicsQualityOptions();
        _graphicsQualityOption.ItemSelected += index =>
        {
            if (_syncingSettings) return;
            GameSettings.GraphicsQuality =
                (GraphicsQualityPreset)_graphicsQualityOption.GetItemMetadata((int)index).AsInt32();
            GameSettings.Save();
        };
        qualityCol.AddChild(_graphicsQualityOption);

        var antiAliasingCol = MakeCol(qualityFovRow);
        _settingsAntiAliasingLabel = new Label { Text = LocalizationService.Tr("settings.anti_aliasing") };
        RegisterFontScale(_settingsAntiAliasingLabel, 13);
        antiAliasingCol.AddChild(_settingsAntiAliasingLabel);
        _antiAliasingOption = new OptionButton { CustomMinimumSize = new Vector2(0.0f, 30.0f) };
        RegisterFontScale(_antiAliasingOption, 14);
        PopulateAntiAliasingOptions();
        _antiAliasingOption.ItemSelected += index =>
        {
            if (_syncingSettings) return;
            GameSettings.AntiAliasing =
                (GraphicsAntiAliasingSetting)_antiAliasingOption.GetItemMetadata((int)index).AsInt32();
            GameSettings.Save();
        };
        antiAliasingCol.AddChild(_antiAliasingOption);

        var fovCol = MakeCol(qualityFovRow);
        _settingsFovModeLabel = new Label { Text = LocalizationService.Tr("settings.cockpit_fov_control") };
        RegisterFontScale(_settingsFovModeLabel, 13);
        fovCol.AddChild(_settingsFovModeLabel);
        _cockpitFovModeOption = new OptionButton { CustomMinimumSize = new Vector2(0.0f, 30.0f) };
        RegisterFontScale(_cockpitFovModeOption, 14);
        PopulateCockpitFovModeOptions(_cockpitFovModeOption);
        _cockpitFovModeOption.ItemSelected += index =>
        {
            if (_syncingSettings) return;
            GameSettings.CockpitFovControlMode =
                (CockpitFovMode)_cockpitFovModeOption.GetItemMetadata((int)index).AsInt32();
            GameSettings.Save();
        };
        fovCol.AddChild(_cockpitFovModeOption);

        // Row 2b2: VSync | Frame-rate limit (spec 0038); both apply immediately.
        var pacingRow = new HBoxContainer();
        pacingRow.AddThemeConstantOverride("separation", 16);
        content.AddChild(pacingRow);

        var vsyncCol = MakeCol(pacingRow);
        _settingsVsyncLabel = new Label { Text = LocalizationService.Tr("settings.vsync") };
        RegisterFontScale(_settingsVsyncLabel, 13);
        vsyncCol.AddChild(_settingsVsyncLabel);
        _vsyncOption = new OptionButton { CustomMinimumSize = new Vector2(0.0f, 30.0f) };
        RegisterFontScale(_vsyncOption, 14);
        PopulateVsyncOptions();
        _vsyncOption.ItemSelected += index =>
        {
            if (_syncingSettings) return;
            GameSettings.VsyncMode =
                (DisplayVsyncMode)_vsyncOption.GetItemMetadata((int)index).AsInt32();
            DisplayPacingApplier.Apply();
            GameSettings.Save();
        };
        vsyncCol.AddChild(_vsyncOption);

        var frameRateCapCol = MakeCol(pacingRow);
        _settingsFrameRateCapLabel = new Label { Text = LocalizationService.Tr("settings.frame_rate_cap") };
        RegisterFontScale(_settingsFrameRateCapLabel, 13);
        frameRateCapCol.AddChild(_settingsFrameRateCapLabel);
        _frameRateCapOption = new OptionButton { CustomMinimumSize = new Vector2(0.0f, 30.0f) };
        RegisterFontScale(_frameRateCapOption, 14);
        PopulateFrameRateCapOptions();
        _frameRateCapOption.ItemSelected += index =>
        {
            if (_syncingSettings) return;
            GameSettings.FrameRateCap =
                (FrameRateCapSetting)_frameRateCapOption.GetItemMetadata((int)index).AsInt32();
            DisplayPacingApplier.Apply();
            GameSettings.Save();
        };
        frameRateCapCol.AddChild(_frameRateCapOption);

        // Row 2c: Head tracking (OpenTrack UDP) | Port
        var headTrackRow = new HBoxContainer();
        headTrackRow.AddThemeConstantOverride("separation", 16);
        content.AddChild(headTrackRow);

        _headTrackingEnabledCheck = new CheckBox
        {
            Text = LocalizationService.Tr("settings.head_tracking_enabled"),
            ButtonPressed = GameSettings.HeadTrackingEnabled,
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
        };
        RegisterFontScale(_headTrackingEnabledCheck, 14);
        _headTrackingEnabledCheck.Toggled += pressed =>
        {
            if (_syncingSettings) return;
            GameSettings.HeadTrackingEnabled = pressed;
            GameSettings.Save();
        };
        headTrackRow.AddChild(_headTrackingEnabledCheck);

        var headTrackPortBox = new HBoxContainer();
        headTrackPortBox.AddThemeConstantOverride("separation", 8);
        headTrackRow.AddChild(headTrackPortBox);
        _headTrackingPortLabel = new Label
        {
            Text = LocalizationService.Tr("settings.head_tracking_port"),
            SizeFlagsVertical = SizeFlags.ShrinkCenter,
        };
        RegisterFontScale(_headTrackingPortLabel, 13);
        headTrackPortBox.AddChild(_headTrackingPortLabel);
        _headTrackingPortSpin = new SpinBox
        {
            MinValue = OpenTrackUdpReceiver.MinPort,
            MaxValue = OpenTrackUdpReceiver.MaxPort,
            Step = 1,
            Rounded = true,
            Value = GameSettings.HeadTrackingUdpPort,
            CustomMinimumSize = new Vector2(96.0f, 30.0f),
        };
        _headTrackingPortSpin.ValueChanged += value =>
        {
            if (_syncingSettings) return;
            GameSettings.HeadTrackingUdpPort = OpenTrackUdpReceiver.ClampPort(Mathf.RoundToInt((float)value));
            GameSettings.Save();
        };
        headTrackPortBox.AddChild(_headTrackingPortSpin);

        // Row 2d: 6-DOF head translation | Cockpit camera shake | Armoured glass refraction
        var headTrackOptionsRow = new HBoxContainer();
        headTrackOptionsRow.AddThemeConstantOverride("separation", 16);
        content.AddChild(headTrackOptionsRow);

        _headTracking6DofCheck = new CheckBox
        {
            Text = LocalizationService.Tr("settings.head_tracking_6dof"),
            ButtonPressed = GameSettings.HeadTrackingTranslationEnabled,
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
        };
        RegisterFontScale(_headTracking6DofCheck, 14);
        _headTracking6DofCheck.Toggled += pressed =>
        {
            if (_syncingSettings) return;
            GameSettings.HeadTrackingTranslationEnabled = pressed;
            GameSettings.Save();
        };
        headTrackOptionsRow.AddChild(_headTracking6DofCheck);

        _cockpitCameraShakeCheck = new CheckBox
        {
            Text = LocalizationService.Tr("settings.cockpit_camera_shake"),
            ButtonPressed = GameSettings.CockpitCameraShakeEnabled,
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
        };
        RegisterFontScale(_cockpitCameraShakeCheck, 14);
        _cockpitCameraShakeCheck.Toggled += pressed =>
        {
            if (_syncingSettings) return;
            GameSettings.CockpitCameraShakeEnabled = pressed;
            GameSettings.Save();
        };
        headTrackOptionsRow.AddChild(_cockpitCameraShakeCheck);

        _armoredGlassRefractionCheck = new CheckBox
        {
            Text = LocalizationService.Tr("settings.armored_glass_refraction"),
            ButtonPressed = GameSettings.ArmoredGlassRefractionEnabled,
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
        };
        RegisterFontScale(_armoredGlassRefractionCheck, 14);
        _armoredGlassRefractionCheck.Toggled += pressed =>
        {
            if (_syncingSettings) return;
            GameSettings.ArmoredGlassRefractionEnabled = pressed;
            GameSettings.Save();
        };
        headTrackOptionsRow.AddChild(_armoredGlassRefractionCheck);

        // Row 3: Player aircraft | Loadout
        var aircraftRow = new HBoxContainer();
        aircraftRow.AddThemeConstantOverride("separation", 16);
        content.AddChild(aircraftRow);

        var acCol = MakeCol(aircraftRow);
        _settingsAircraftLabel = new Label { Text = LocalizationService.Tr("settings.player_aircraft") };
        RegisterFontScale(_settingsAircraftLabel, 13);
        acCol.AddChild(_settingsAircraftLabel);
        _aircraftOption = new OptionButton { CustomMinimumSize = new Vector2(0.0f, 30.0f) };
        RegisterFontScale(_aircraftOption, 14);
        PopulateAircraftOption(_aircraftOption);
        _aircraftOption.ItemSelected += index =>
        {
            if (_syncingAircraftPickers || _syncingSettings)
            {
                return;
            }

            SelectPlayerAircraft(_aircraftOption.GetItemMetadata((int)index).AsString());
        };
        acCol.AddChild(_aircraftOption);

        var loadoutCol = MakeCol(aircraftRow);
        _settingsLoadoutLabel = new Label { Text = LocalizationService.Tr("settings.loadout") };
        RegisterFontScale(_settingsLoadoutLabel, 13);
        loadoutCol.AddChild(_settingsLoadoutLabel);
        _loadoutOption = new OptionButton { CustomMinimumSize = new Vector2(0.0f, 30.0f) };
        RegisterFontScale(_loadoutOption, 14);
        _loadoutOption.ItemSelected += index =>
        {
            if (_syncingAircraftPickers || _syncingSettings)
            {
                return;
            }

            string loadout = index == 0
                ? ""
                : _loadoutOption.GetItemMetadata((int)index).AsString();
            SelectPlayerLoadout(loadout);
        };
        loadoutCol.AddChild(_loadoutOption);
        SyncAircraftPickers();

        // Row 4: Theatre
        _settingsTheatreLabel = new Label { Text = LocalizationService.Tr("settings.theatre") };
        RegisterFontScale(_settingsTheatreLabel, 13);
        content.AddChild(_settingsTheatreLabel);
        _theatreOption = new OptionButton { CustomMinimumSize = new Vector2(0.0f, 30.0f) };
        RegisterFontScale(_theatreOption, 14);
        PopulateTheatreOptions();
        _theatreOption.ItemSelected += index =>
        {
            if (_syncingSettings) return;
            SelectTheatre(_theatreOption.GetItemMetadata((int)index).AsString());
        };
        content.AddChild(_theatreOption);

        _theatreStatus = new Label();
        RegisterFontScale(_theatreStatus, 12);
        content.AddChild(_theatreStatus);
        RefreshTheatreStatus();

        // Section: ACCESSIBILITY
        _settingsAccessHeader = new Label { Text = LocalizationService.Tr("settings.accessibility_section") };
        RegisterFontScale(_settingsAccessHeader, 12);
        _settingsAccessHeader.AddThemeColorOverride("font_color", new Color(0.65f, 0.78f, 0.72f));
        content.AddChild(_settingsAccessHeader);

        // Row 5: Color vision mode | UI text scale
        var accessRow1 = new HBoxContainer();
        accessRow1.AddThemeConstantOverride("separation", 16);
        content.AddChild(accessRow1);

        var cvCol = MakeCol(accessRow1);
        _settingsCvLabel = new Label { Text = LocalizationService.Tr("settings.color_vision_mode") };
        RegisterFontScale(_settingsCvLabel, 13);
        cvCol.AddChild(_settingsCvLabel);
        _colorVisionOption = new OptionButton { CustomMinimumSize = new Vector2(0.0f, 30.0f) };
        RegisterFontScale(_colorVisionOption, 14);
        PopulateColorVisionOptions();
        _colorVisionOption.ItemSelected += index =>
        {
            if (_syncingSettings) return;
            GameSettings.ColorVision = (ColorVisionMode)_colorVisionOption.GetItemMetadata((int)index).AsInt32();
            GameSettings.Save();
            ApplyAccessibilityTheme();
        };
        cvCol.AddChild(_colorVisionOption);

        var tsCol = MakeCol(accessRow1);
        var tsHeader = new HBoxContainer();
        tsCol.AddChild(tsHeader);
        _settingsTsLabel = new Label
        {
            Text = LocalizationService.Tr("settings.ui_text_scale"),
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
        };
        RegisterFontScale(_settingsTsLabel, 13);
        tsHeader.AddChild(_settingsTsLabel);
        _uiTextScaleValueLabel = new Label { HorizontalAlignment = HorizontalAlignment.Right };
        RegisterFontScale(_uiTextScaleValueLabel, 13);
        tsHeader.AddChild(_uiTextScaleValueLabel);
        _uiTextScaleSlider = new HSlider
        {
            MinValue = AccessibilityModel.MinUiTextScale,
            MaxValue = AccessibilityModel.MaxUiTextScale,
            Step = 0.05,
            Value = GameSettings.UiTextScale,
            CustomMinimumSize = new Vector2(0.0f, 24.0f),
        };
        _uiTextScaleSlider.ValueChanged += value =>
        {
            if (_syncingSettings) return;
            GameSettings.UiTextScale = (float)AccessibilityModel.ClampUiTextScale(value);
            _uiTextScaleValueLabel.Text = $"{Mathf.RoundToInt(GameSettings.UiTextScale * 100.0f)}%";
            GameSettings.Save();
            ApplyAccessibilityTheme();
        };
        tsCol.AddChild(_uiTextScaleSlider);

        // Row 6: HUD high contrast | Visual captions
        var accessRow2 = new HBoxContainer();
        accessRow2.AddThemeConstantOverride("separation", 16);
        content.AddChild(accessRow2);

        _highContrastCheck = new CheckButton
        {
            Text = LocalizationService.Tr("settings.hud_high_contrast"),
            ButtonPressed = GameSettings.HudHighContrast,
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
        };
        RegisterFontScale(_highContrastCheck, 14);
        _highContrastCheck.Toggled += pressed =>
        {
            if (_syncingSettings) return;
            GameSettings.HudHighContrast = pressed;
            GameSettings.Save();
            ApplyAccessibilityTheme();
        };
        accessRow2.AddChild(_highContrastCheck);

        _visualCaptionsCheck = new CheckButton
        {
            Text = LocalizationService.Tr("settings.visual_captions"),
            ButtonPressed = GameSettings.VisualCaptionsEnabled,
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
        };
        RegisterFontScale(_visualCaptionsCheck, 14);
        _visualCaptionsCheck.Toggled += pressed =>
        {
            if (_syncingSettings) return;
            GameSettings.VisualCaptionsEnabled = pressed;
            GameSettings.Save();
        };
        accessRow2.AddChild(_visualCaptionsCheck);

        // Row 7: Language
        var languageRow = new HBoxContainer();
        languageRow.AddThemeConstantOverride("separation", 16);
        content.AddChild(languageRow);

        _settingsLanguageLabel = new Label
        {
            Text = LocalizationService.Tr("settings.language"),
            SizeFlagsVertical = SizeFlags.ShrinkCenter,
            CustomMinimumSize = new Vector2(120.0f, 0.0f),
        };
        RegisterFontScale(_settingsLanguageLabel, 13);
        languageRow.AddChild(_settingsLanguageLabel);

        _languageOption = new OptionButton
        {
            CustomMinimumSize = new Vector2(0.0f, 30.0f),
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
        };
        RegisterFontScale(_languageOption, 14);
        PopulateLanguageOptions();
        _languageOption.ItemSelected += index =>
        {
            if (_syncingSettings) return;
            string code = _languageOption.GetItemMetadata((int)index).AsString();
            GameSettings.Language = LocalizationCatalog.NormalizeOrDefault(code);
            GameSettings.Save();
            LocalizationService.SetLanguage(GameSettings.Language);
        };
        languageRow.AddChild(_languageOption);

        // Section: DIAGNOSTICS & UPDATES (opt-in only)
        _settingsDiagHeader = new Label { Text = LocalizationService.Tr("settings.diagnostics_section") };
        RegisterFontScale(_settingsDiagHeader, 12);
        _settingsDiagHeader.AddThemeColorOverride("font_color", new Color(0.65f, 0.78f, 0.72f));
        content.AddChild(_settingsDiagHeader);

        var diagRow = new HBoxContainer();
        diagRow.AddThemeConstantOverride("separation", 16);
        content.AddChild(diagRow);

        _crashReportingCheck = new CheckButton
        {
            Text = LocalizationService.Tr("settings.crash_reporting"),
            ButtonPressed = GameSettings.CrashReportingEnabled,
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
        };
        RegisterFontScale(_crashReportingCheck, 14);
        _crashReportingCheck.Toggled += pressed =>
        {
            if (_syncingSettings) return;
            GameSettings.CrashReportingEnabled = pressed;
            GameSettings.Save();
        };
        diagRow.AddChild(_crashReportingCheck);

        _autoUpdateCheck = new CheckButton
        {
            Text = LocalizationService.Tr("settings.auto_update_check"),
            ButtonPressed = GameSettings.AutoUpdateCheckEnabled,
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
        };
        RegisterFontScale(_autoUpdateCheck, 14);
        _autoUpdateCheck.Toggled += pressed =>
        {
            if (_syncingSettings) return;
            GameSettings.AutoUpdateCheckEnabled = pressed;
            GameSettings.Save();
        };
        diagRow.AddChild(_autoUpdateCheck);

        _exportDiagnosticButton = new Button
        {
            Text = LocalizationService.Tr("settings.export_diagnostic_bundle"),
            CustomMinimumSize = new Vector2(0.0f, 32.0f),
        };
        RegisterFontScale(_exportDiagnosticButton, 14);
        _exportDiagnosticButton.Pressed += OnExportDiagnosticBundlePressed;
        content.AddChild(_exportDiagnosticButton);

        _diagnosticStatusLabel = new Label
        {
            AutowrapMode = TextServer.AutowrapMode.WordSmart,
        };
        RegisterFontScale(_diagnosticStatusLabel, 12);
        content.AddChild(_diagnosticStatusLabel);

        // Row 8: Joystick / HOTAS | Key bindings
        var bindingsRow = new HBoxContainer();
        bindingsRow.AddThemeConstantOverride("separation", 16);
        content.AddChild(bindingsRow);

        var hotasButton = new Button
        {
            Text = LocalizationService.Tr("settings.hotas"),
            CustomMinimumSize = new Vector2(0.0f, 34.0f),
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
        };
        RegisterFontScale(hotasButton, 14);
        hotasButton.Pressed += ShowHotas;
        bindingsRow.AddChild(hotasButton);
        _settingsHotasButton = hotasButton;

        var keysButton = new Button
        {
            Text = LocalizationService.Tr("settings.key_bindings"),
            CustomMinimumSize = new Vector2(0.0f, 34.0f),
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
        };
        RegisterFontScale(keysButton, 14);
        keysButton.Pressed += ShowKeys;
        bindingsRow.AddChild(keysButton);
        _settingsKeysButton = keysButton;

        _settingsBackButton = new Button
        {
            Text = LocalizationService.Tr("menu.back"),
            CustomMinimumSize = new Vector2(0.0f, 38.0f),
        };
        RegisterFontScale(_settingsBackButton, 16);
        _settingsBackButton.Pressed += Back;
        outer.AddChild(_settingsBackButton);

        // Wire 2D focus navigation across SettingsMenu
        UiAccessibility.WireHorizontalChain(new Control[] { _volumeSlider, _hudScaleSlider });
        UiAccessibility.WireHorizontalChain(new Control[] { _fullscreenCheck, _invertPitchCheck });
        UiAccessibility.WireHorizontalChain(new Control[] { _graphicsQualityOption, _antiAliasingOption, _cockpitFovModeOption });
        UiAccessibility.WireHorizontalChain(new Control[] { _vsyncOption, _frameRateCapOption });
        UiAccessibility.WireHorizontalChain(new Control[] { _headTrackingEnabledCheck, _headTrackingPortSpin });
        UiAccessibility.WireHorizontalChain(new Control[] { _headTracking6DofCheck, _cockpitCameraShakeCheck, _armoredGlassRefractionCheck });
        UiAccessibility.WireHorizontalChain(new Control[] { _aircraftOption, _loadoutOption });
        UiAccessibility.WireHorizontalChain(new Control[] { _colorVisionOption, _uiTextScaleSlider });
        UiAccessibility.WireHorizontalChain(new Control[] { _highContrastCheck, _visualCaptionsCheck });
        UiAccessibility.WireHorizontalChain(new Control[] { _crashReportingCheck, _autoUpdateCheck });
        UiAccessibility.WireHorizontalChain(new Control[] { _settingsHotasButton, _settingsKeysButton });

        UiAccessibility.WireVerticalChain(new Control[]
        {
            _volumeSlider,
            _fullscreenCheck,
            _graphicsQualityOption,
            _vsyncOption,
            _headTrackingEnabledCheck,
            _headTracking6DofCheck,
            _aircraftOption,
            _theatreOption,
            _colorVisionOption,
            _highContrastCheck,
            _languageOption,
            _crashReportingCheck,
            _exportDiagnosticButton,
            _settingsHotasButton,
            _settingsBackButton,
        }, wrap: true);

        _hudScaleSlider.FocusMode = FocusModeEnum.All;
        _hudScaleSlider.FocusNeighborTop = _settingsBackButton.GetPath();
        _hudScaleSlider.FocusNeighborBottom = _invertPitchCheck.GetPath();

        _invertPitchCheck.FocusMode = FocusModeEnum.All;
        _invertPitchCheck.FocusNeighborTop = _hudScaleSlider.GetPath();
        _invertPitchCheck.FocusNeighborBottom = _cockpitFovModeOption.GetPath();

        _cockpitFovModeOption.FocusMode = FocusModeEnum.All;
        _cockpitFovModeOption.FocusNeighborTop = _invertPitchCheck.GetPath();
        _cockpitFovModeOption.FocusNeighborBottom = _frameRateCapOption.GetPath();

        _frameRateCapOption.FocusMode = FocusModeEnum.All;
        _frameRateCapOption.FocusNeighborTop = _cockpitFovModeOption.GetPath();
        _frameRateCapOption.FocusNeighborBottom = _headTrackingPortSpin.GetPath();

        _headTrackingPortSpin.FocusMode = FocusModeEnum.All;
        _headTrackingPortSpin.FocusNeighborTop = _frameRateCapOption.GetPath();
        _headTrackingPortSpin.FocusNeighborBottom = _cockpitCameraShakeCheck.GetPath();

        _cockpitCameraShakeCheck.FocusMode = FocusModeEnum.All;
        _cockpitCameraShakeCheck.FocusNeighborTop = _headTrackingPortSpin.GetPath();
        _cockpitCameraShakeCheck.FocusNeighborBottom = _loadoutOption.GetPath();

        _armoredGlassRefractionCheck.FocusMode = FocusModeEnum.All;
        _armoredGlassRefractionCheck.FocusNeighborTop = _headTrackingPortSpin.GetPath();
        _armoredGlassRefractionCheck.FocusNeighborBottom = _loadoutOption.GetPath();

        _loadoutOption.FocusMode = FocusModeEnum.All;
        _loadoutOption.FocusNeighborTop = _cockpitCameraShakeCheck.GetPath();
        _loadoutOption.FocusNeighborBottom = _theatreOption.GetPath();

        _uiTextScaleSlider.FocusMode = FocusModeEnum.All;
        _uiTextScaleSlider.FocusNeighborTop = _theatreOption.GetPath();
        _uiTextScaleSlider.FocusNeighborBottom = _visualCaptionsCheck.GetPath();

        _visualCaptionsCheck.FocusMode = FocusModeEnum.All;
        _visualCaptionsCheck.FocusNeighborTop = _uiTextScaleSlider.GetPath();
        _visualCaptionsCheck.FocusNeighborBottom = _languageOption.GetPath();

        _settingsKeysButton.FocusMode = FocusModeEnum.All;
        _settingsKeysButton.FocusNeighborTop = _exportDiagnosticButton.GetPath();
        _settingsKeysButton.FocusNeighborBottom = _settingsBackButton.GetPath();

        _autoUpdateCheck.FocusMode = FocusModeEnum.All;
        _autoUpdateCheck.FocusNeighborTop = _languageOption.GetPath();
        _autoUpdateCheck.FocusNeighborBottom = _exportDiagnosticButton.GetPath();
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

    private void SelectPlayerAircraft(string aircraftId)
    {
        if (string.IsNullOrEmpty(aircraftId))
        {
            return;
        }

        GameSettings.PlayerAircraft = aircraftId;
        SyncAircraftPickers();
        GameSettings.Save();
        RefreshSinglePlayerSummary();
    }

    private void SelectPlayerLoadout(string loadoutName)
    {
        GameSettings.PlayerLoadout = loadoutName ?? "";
        SyncAircraftPickers();
        GameSettings.Save();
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

            if (_singleAircraftOption is not null && aircraftIdx >= 0)
            {
                _singleAircraftOption.Selected = aircraftIdx;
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
        UpdateLocationDetail(TheatreCatalog.FindStartLocation(_selectedStartId));
        RefreshSinglePlayerSummary();
    }

    private void SelectWeatherMonth(int month)
    {
        _selectedWeatherMonth = WeatherPresetHelper.ClampMonthSetting(month);
        GameSettings.WeatherMonth = _selectedWeatherMonth;
        GameSettings.Save();
        RefreshWeatherPresets();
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
            if (_mainSingleButton is not null) _mainSingleButton.Text = LocalizationService.Tr("menu.single_player");
            if (_mainMissionsButton is not null) _mainMissionsButton.Text = LocalizationService.Tr("menu.missions");
            if (_mainDuelButton is not null) _mainDuelButton.Text = LocalizationService.Tr("menu.duel");
            if (_mainGalleryButton is not null) _mainGalleryButton.Text = LocalizationService.Tr("menu.aircraft_gallery");
            if (_mainHostButton is not null) _mainHostButton.Text = LocalizationService.Tr("menu.host_and_play");
            if (_mainHostWeatherLabel is not null) _mainHostWeatherLabel.Text = LocalizationService.Tr("menu.host_weather");
            if (_mainLanLabel is not null) _mainLanLabel.Text = LocalizationService.Tr("menu.servers");
            if (_mainScanButton is not null) _mainScanButton.Text = LocalizationService.Tr("menu.refresh_servers");
            if (_registryUrlInput is not null) _registryUrlInput.PlaceholderText = LocalizationService.Tr("menu.registry_url_placeholder");
            PopulateServerSourceFilterOptions();
            if (_address is not null) _address.PlaceholderText = LocalizationService.Tr("menu.address_placeholder");
            if (_port is not null) _port.PlaceholderText = LocalizationService.Tr("menu.port_placeholder");
            if (_password is not null) _password.PlaceholderText = LocalizationService.Tr("menu.password_placeholder");
            if (_mainJoinButton is not null) _mainJoinButton.Text = LocalizationService.Tr("menu.join_server");
            if (_mainSettingsButton is not null) _mainSettingsButton.Text = LocalizationService.Tr("menu.settings");
            if (_mainQuitButton is not null) _mainQuitButton.Text = LocalizationService.Tr("menu.quit");
            if (_mainHintLabel is not null) _mainHintLabel.Text = LocalizationService.Tr("menu.dedicated_hint");

            if (_singleTitleLabel is not null) _singleTitleLabel.Text = LocalizationService.Tr("single.title");
            if (_singleAircraftLabel is not null) _singleAircraftLabel.Text = LocalizationService.Tr("single.aircraft");
            if (_singleLoadoutLabel is not null) _singleLoadoutLabel.Text = LocalizationService.Tr("single.loadout");
            if (_singleTheatreLabel is not null) _singleTheatreLabel.Text = LocalizationService.Tr("settings.theatre");
            if (_singleMonthLabel is not null) _singleMonthLabel.Text = LocalizationService.Tr("single.weather_month");
            if (_singleWeatherLabel is not null) _singleWeatherLabel.Text = LocalizationService.Tr("single.weather");
            if (_singleWeatherMapHeader is not null) _singleWeatherMapHeader.Text = LocalizationService.Tr("weather.map.header");
            if (_hostWeatherMapHeader is not null) _hostWeatherMapHeader.Text = LocalizationService.Tr("weather.map.host_header");
            if (_hostWeatherMapButton is not null) _hostWeatherMapButton.Text = LocalizationService.Tr("weather.map.toggle_button");
            _singleWeatherMapPreview?.ApplyLocalizedTexts();
            _hostWeatherMapPreview?.ApplyLocalizedTexts();
            if (_singleTimeLabel is not null) _singleTimeLabel.Text = LocalizationService.Tr("single.time_of_day");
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
            if (_settingsDiagHeader is not null) _settingsDiagHeader.Text = LocalizationService.Tr("settings.diagnostics_section");
            if (_crashReportingCheck is not null) _crashReportingCheck.Text = LocalizationService.Tr("settings.crash_reporting");
            if (_autoUpdateCheck is not null) _autoUpdateCheck.Text = LocalizationService.Tr("settings.auto_update_check");
            if (_exportDiagnosticButton is not null) _exportDiagnosticButton.Text = LocalizationService.Tr("settings.export_diagnostic_bundle");
            if (_settingsHotasButton is not null) _settingsHotasButton.Text = LocalizationService.Tr("settings.hotas");
            if (_settingsKeysButton is not null) _settingsKeysButton.Text = LocalizationService.Tr("settings.key_bindings");
            if (_settingsBackButton is not null) _settingsBackButton.Text = LocalizationService.Tr("menu.back");

            if (_keysTitleLabel is not null) _keysTitleLabel.Text = LocalizationService.Tr("settings.keys_title");
            if (_keysResetButton is not null) _keysResetButton.Text = LocalizationService.Tr("settings.reset_defaults");
            if (_keysBackButton is not null) _keysBackButton.Text = LocalizationService.Tr("menu.back");

            if (_hotasTitleLabel is not null) _hotasTitleLabel.Text = LocalizationService.Tr("settings.hotas_title");
            if (_hotasRefreshButton is not null) _hotasRefreshButton.Text = LocalizationService.Tr("settings.hotas_refresh");
            if (_hotasDeadzoneLabel is not null) _hotasDeadzoneLabel.Text = LocalizationService.Tr("settings.hotas_deadzone");
            if (_hotasAxesLabel is not null) _hotasAxesLabel.Text = LocalizationService.Tr("settings.hotas_axes_section");
            if (_hotasButtonsLabel is not null) _hotasButtonsLabel.Text = LocalizationService.Tr("settings.hotas.buttons_section");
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
        if (_countryList is not null && _countryList.ItemCount > 0)
        {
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

    private void ShowSettings()
    {
        _syncingSettings = true;
        try
        {
            _volumeSlider.Value = GameSettings.MasterVolume;
            _volumeValueLabel.Text = $"{Mathf.RoundToInt(GameSettings.MasterVolume * 100.0f)}%";
            _fullscreenCheck.ButtonPressed = GameSettings.Fullscreen;
            SyncAircraftPickers();
            _hudScaleSlider.Value = GameSettings.HudScale;
            _hudScaleValueLabel.Text = $"{Mathf.RoundToInt(GameSettings.HudScale * 100.0f)}%";
            _invertPitchCheck.ButtonPressed = GameSettings.InvertPitch;
            _graphicsQualityOption.Selected = (int)GameSettings.GraphicsQuality;
            _antiAliasingOption.Selected = (int)GameSettings.AntiAliasing;
            _vsyncOption.Selected = (int)GameSettings.VsyncMode;
            _frameRateCapOption.Selected = (int)GameSettings.FrameRateCap;
            _cockpitFovModeOption.Selected = (int)GameSettings.CockpitFovControlMode;
            _headTrackingEnabledCheck.ButtonPressed = GameSettings.HeadTrackingEnabled;
            _headTrackingPortSpin.Value = GameSettings.HeadTrackingUdpPort;
            _headTracking6DofCheck.ButtonPressed = GameSettings.HeadTrackingTranslationEnabled;
            _cockpitCameraShakeCheck.ButtonPressed = GameSettings.CockpitCameraShakeEnabled;
            _armoredGlassRefractionCheck.ButtonPressed = GameSettings.ArmoredGlassRefractionEnabled;
            for (int i = 0; i < _theatreOption.ItemCount; i++)
            {
                if (_theatreOption.GetItemMetadata(i).AsString() == GameSettings.Theatre)
                {
                    _theatreOption.Selected = i;
                    break;
                }
            }

            _colorVisionOption.Selected = (int)GameSettings.ColorVision;
            _highContrastCheck.ButtonPressed = GameSettings.HudHighContrast;
            _visualCaptionsCheck.ButtonPressed = GameSettings.VisualCaptionsEnabled;
            _uiTextScaleSlider.Value = GameSettings.UiTextScale;
            _uiTextScaleValueLabel.Text = $"{Mathf.RoundToInt(GameSettings.UiTextScale * 100.0f)}%";
            SelectLanguageOption(LocalizationService.CurrentLanguage);
            _crashReportingCheck.ButtonPressed = GameSettings.CrashReportingEnabled;
            _autoUpdateCheck.ButtonPressed = GameSettings.AutoUpdateCheckEnabled;
            _diagnosticStatusLabel.Text = "";
        }
        finally
        {
            _syncingSettings = false;
        }

        RefreshTheatreStatus();
        NavigateTo(LauncherScreen.Settings);
    }

    private static void PopulateCockpitFovModeOptions(OptionButton option)
    {
        option.Clear();
        option.AddItem(LocalizationService.Tr("settings.cockpit_fov_presets"));
        option.SetItemMetadata(0, (int)CockpitFovMode.Presets);
        option.AddItem(LocalizationService.Tr("settings.cockpit_fov_axis"));
        option.SetItemMetadata(1, (int)CockpitFovMode.JoystickAxis);
        option.Selected = (int)GameSettings.CockpitFovControlMode;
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
                Control spTarget = returning && previous == LauncherScreen.Settings
                    ? _singleSettingsButton
                    : _countryList;
                if (ReadOption("--launcher-shot") is null)
                {
                    spTarget.CallDeferred(Control.MethodName.GrabFocus);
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

    private void HideSettings()
    {
        _settingsOverlay.Visible = false;
    }

    private void OnServerSelected(long index)
    {
        string metadata = _servers.GetItemMetadata((int)index).AsString();
        string[] parts = metadata.Split('\n');
        if (parts.Length == 2)
        {
            _address.Text = parts[0];
            _port.Text = parts[1];
        }
    }

    private void PopulateServerSourceFilterOptions()
    {
        if (_serverSourceFilterOption is null)
        {
            return;
        }

        _serverSourceFilterOption.Clear();
        _serverSourceFilterOption.AddItem(LocalizationService.Tr("menu.server_source_all"));
        _serverSourceFilterOption.SetItemMetadata(0, (int)ServerSourceFilter.All);
        _serverSourceFilterOption.AddItem(LocalizationService.Tr("menu.server_source_lan"));
        _serverSourceFilterOption.SetItemMetadata(1, (int)ServerSourceFilter.Lan);
        _serverSourceFilterOption.AddItem(LocalizationService.Tr("menu.server_source_internet"));
        _serverSourceFilterOption.SetItemMetadata(2, (int)ServerSourceFilter.Internet);
        _serverSourceFilterOption.Selected = (int)_serverSourceFilter;
    }

    private void CommitRegistryUrlSetting()
    {
        if (_syncingSettings || _registryUrlInput is null)
        {
            return;
        }

        string normalized = _registryUrlInput.Text.Trim();
        if (!string.Equals(normalized, GameSettings.RegistryUrl, StringComparison.Ordinal))
        {
            GameSettings.RegistryUrl = normalized;
            GameSettings.Save();
        }
    }

    private void StartScan()
    {
        CloseBrowserSocket();
        CancelRegistryFetch();
        _found.Clear();
        _servers?.Clear();
        _registryFetchError = false;
        _registryInvalidUrl = false;
        _lanScanActive = false;

        _browserSocket = new PacketPeerUdp();
        if (BindBrowserSocket(_browserSocket))
        {
            _browserSocket.SetBroadcastEnabled(true);
            byte[] query = DiscoveryProtocol.EncodeQuery();
            SendQuery("255.255.255.255", query);
            SendQuery("127.0.0.1", query);
            _scanRemaining = 1.5;
            _lanScanActive = true;
        }
        else
        {
            _browserSocket = null;
        }

        string rawRegistryUrl = (_registryUrlInput?.Text ?? GameSettings.RegistryUrl ?? "").Trim();
        if (!string.IsNullOrEmpty(rawRegistryUrl))
        {
            if (ServerRegistryHttpClient.TryNormalizeRegistryBaseUrl(rawRegistryUrl, out Uri? baseUri)
                && baseUri is not null)
            {
                _registryCts = new CancellationTokenSource();
                _registryFetchTask = ServerRegistryHttpClient.FetchServersAsync(baseUri, ct: _registryCts.Token);
            }
            else
            {
                _registryInvalidUrl = true;
            }
        }

        if (!_lanScanActive && _registryFetchTask is null)
        {
            if (!_silentScan && _scanStatus is not null)
            {
                _scanStatus.Text = _registryInvalidUrl
                    ? LocalizationService.Tr("menu.scan_invalid_registry")
                    : LocalizationService.Tr("menu.scan_error");
            }
            else if (_silentScan)
            {
                FinishScan();
            }

            return;
        }

        if (!_silentScan && _scanStatus is not null)
        {
            _scanStatus.Text = LocalizationService.Tr("menu.scan_scanning");
        }
    }

    public override void _Process(double delta)
    {
        if (_updateCheckCliTask is { IsCompleted: true } completedUpdate)
        {
            _updateCheckCliTask = null;
            UpdateCheckResult updateResult = completedUpdate.GetAwaiter().GetResult();
            string latest = string.IsNullOrEmpty(updateResult.LatestVersion)
                ? "none"
                : updateResult.LatestVersion;
            GD.Print($"[update-check] status={updateResult.Status} current={updateResult.CurrentVersion} latest={latest}"
                     + (string.IsNullOrEmpty(updateResult.ErrorMessage) ? "" : $" error={updateResult.ErrorMessage}"));
            GetTree().Quit(updateResult.Status == UpdateCheckStatus.Invalid ? 1 : 0);
            return;
        }

        if (_calibratingAxis is not null
            && HotasInput.ReadRawAxis(_calibratingAxis.Value, out double raw))
        {
            _calibrationMin = System.Math.Min(_calibrationMin, raw);
            _calibrationMax = System.Math.Max(_calibrationMax, raw);
            if (_hotasStatus is not null)
            {
                _hotasStatus.Text = LocalizationService.TrFormat(
                    "settings.hotas.calibrating_live",
                    HotasInput.AxisBindings[_calibratingAxis.Value].AxisIndex + 1,
                    raw.ToString("F2", CultureInfo.InvariantCulture),
                    _calibrationMin.ToString("F2", CultureInfo.InvariantCulture),
                    _calibrationMax.ToString("F2", CultureInfo.InvariantCulture));
            }
        }

        if (_registryFetchTask is { IsCompleted: true } completedFetch)
        {
            _registryFetchTask = null;
            RegistryFetchResult fetchResult = completedFetch.GetAwaiter().GetResult();
            HandleRegistryFetchResult(fetchResult);
            if (!_lanScanActive)
            {
                FinishScan();
            }
        }

        if (!_lanScanActive || _browserSocket is null)
        {
            return;
        }

        while (_browserSocket.GetAvailablePacketCount() > 0)
        {
            byte[] packet = _browserSocket.GetPacket();
            string ip = _browserSocket.GetPacketIP();
            if (DiscoveryProtocol.TryDecodeResponse(
                packet, out string name, out int port, out int players, out int maxPlayers,
                out bool hasPassword))
            {
                AddLanServer(ip, name, port, players, maxPlayers, hasPassword);
            }
        }

        _scanRemaining -= delta;
        if (_scanRemaining <= 0.0)
        {
            _lanScanActive = false;
            CloseBrowserSocket();
            if (_registryFetchTask is null || _silentScan == false)
            {
                FinishScan();
            }
        }
    }

    private void AddLanServer(
        string ip, string name, int port, int players, int maxPlayers, bool hasPassword)
    {
        // The same local server can answer both the broadcast and the loopback probe.
        // Prefer the non-loopback address when both arrive.
        string key = $"LAN|{name}|{port}";
        bool loopback = ip is "127.0.0.1" or "::1" or "::ffff:127.0.0.1";
        if (_found.TryGetValue(key, out FoundServer? existing))
        {
            bool existingLoopback =
                existing.Address is "127.0.0.1" or "::1" or "::ffff:127.0.0.1";
            if (!existingLoopback || loopback)
            {
                return;
            }
        }

        _found[key] = new FoundServer(
            name,
            ip,
            port,
            players,
            maxPlayers,
            hasPassword,
            Whitelist: false,
            Theatre: "",
            WeatherPreset: "",
            Version: ServerRegistryModel.CurrentServerVersion,
            ServerSource.Lan);
        if (_silentScan)
        {
            return;
        }

        RebuildServerList();
        UpdateScanStatusLabel();
    }

    private void HandleRegistryFetchResult(RegistryFetchResult result)
    {
        if (!result.Ok)
        {
            _registryFetchError = true;
            if (!_silentScan)
            {
                UpdateScanStatusLabel();
            }
            return;
        }

        for (int i = 0; i < result.Servers.Count; i++)
        {
            ServerRegistryEntry s = result.Servers[i];
            string key = $"INET|{s.Host}|{s.Port}";
            _found[key] = new FoundServer(
                s.Name,
                s.Host,
                s.Port,
                s.Players,
                s.MaxPlayers,
                s.HasPassword,
                s.Whitelist,
                s.Theatre,
                s.WeatherPreset,
                s.Version,
                ServerSource.Internet);
        }

        if (_silentScan)
        {
            return;
        }

        RebuildServerList();
        UpdateScanStatusLabel();
    }

    private List<FoundServer> GetFilteredSortedServers()
    {
        var list = new List<FoundServer>(_found.Count);
        foreach (FoundServer server in _found.Values)
        {
            if (_serverSourceFilter == ServerSourceFilter.Lan && server.Source != ServerSource.Lan)
            {
                continue;
            }

            if (_serverSourceFilter == ServerSourceFilter.Internet && server.Source != ServerSource.Internet)
            {
                continue;
            }

            list.Add(server);
        }

        list.Sort((a, b) =>
        {
            int cmp = b.Players.CompareTo(a.Players);
            if (cmp != 0) return cmp;
            cmp = string.Compare(a.Name, b.Name, StringComparison.OrdinalIgnoreCase);
            if (cmp != 0) return cmp;
            cmp = a.Source.CompareTo(b.Source);
            if (cmp != 0) return cmp;
            cmp = string.Compare(a.Address, b.Address, StringComparison.OrdinalIgnoreCase);
            if (cmp != 0) return cmp;
            return a.Port.CompareTo(b.Port);
        });
        return list;
    }

    private void RebuildServerList()
    {
        if (_servers is null)
        {
            return;
        }

        _servers.Clear();
        List<FoundServer> visible = GetFilteredSortedServers();
        for (int i = 0; i < visible.Count; i++)
        {
            FoundServer server = visible[i];
            int index = _servers.ItemCount;
            string line = ServerRegistryModel.FormatBrowserEntry(
                server.Source,
                server.Name,
                server.Address,
                server.Port,
                server.Players,
                server.MaxPlayers,
                server.HasPassword,
                server.Whitelist,
                server.Source == ServerSource.Internet ? server.Theatre : null);
            _servers.AddItem(line);
            _servers.SetItemMetadata(index, $"{server.Address}\n{server.Port}");
        }
    }

    private void UpdateScanStatusLabel()
    {
        if (_scanStatus is null)
        {
            return;
        }

        int visibleCount = _servers?.ItemCount ?? 0;
        if (_registryInvalidUrl)
        {
            _scanStatus.Text = LocalizationService.Tr("menu.scan_invalid_registry");
            return;
        }

        if (_lanScanActive || _registryFetchTask is not null)
        {
            _scanStatus.Text = visibleCount == 0
                ? LocalizationService.Tr("menu.scan_scanning")
                : LocalizationService.Tr("menu.scan_found", visibleCount);
            return;
        }

        if (_registryFetchError)
        {
            _scanStatus.Text = visibleCount == 0
                ? LocalizationService.Tr("menu.scan_none_registry_err")
                : LocalizationService.Tr("menu.scan_found_registry_err", visibleCount);
            return;
        }

        _scanStatus.Text = visibleCount == 0
            ? LocalizationService.Tr("menu.scan_none")
            : LocalizationService.Tr("menu.scan_found", visibleCount);
    }

    private void SendQuery(string address, byte[] query)
    {
        if (_browserSocket is null)
        {
            return;
        }

        if (_browserSocket.SetDestAddress(address, DiscoveryProtocol.DefaultPort) == Error.Ok)
        {
            _browserSocket.PutPacket(query);
        }
    }

    private static bool BindBrowserSocket(PacketPeerUdp socket)
    {
        if (socket.Bind(0) == Error.Ok)
        {
            return true;
        }

        for (int attempt = 0; attempt < 16; attempt++)
        {
            int port = 40000 + (int)(GD.Randi() % 20000);
            if (socket.Bind(port) == Error.Ok)
            {
                return true;
            }
        }

        socket.Close();
        return false;
    }

    private void FinishScan()
    {
        CloseBrowserSocket();
        if (_silentScan)
        {
            if (_registryFetchTask is not null)
            {
                return;
            }

            List<FoundServer> sorted = GetFilteredSortedServers();
            for (int i = 0; i < sorted.Count; i++)
            {
                FoundServer server = sorted[i];
                string srcTag = server.Source == ServerSource.Lan ? "[LAN]" : "[INET]";
                string pwTag = server.HasPassword ? "[PW] " : "";
                string wlTag = server.Whitelist ? "[WL] " : "";
                GD.Print($"[scan] {srcTag} {pwTag}{wlTag}{server.Name} | " +
                         $"{server.Address}:{server.Port} | " +
                         $"{server.Players}/{server.MaxPlayers}" +
                         (string.IsNullOrEmpty(server.Theatre) ? "" : $" | {server.Theatre}"));
            }

            GD.Print($"[scan] {sorted.Count} server(s) found");
            GetTree().Quit();
            return;
        }

        UpdateScanStatusLabel();
    }

    private void CloseBrowserSocket()
    {
        _lanScanActive = false;
        _browserSocket?.Close();
        _browserSocket = null;
    }

    private void CancelRegistryFetch()
    {
        _registryCts?.Cancel();
        _registryCts?.Dispose();
        _registryCts = null;
        _registryFetchTask = null;
    }

    public override void _ExitTree()
    {
        LocalizationService.LanguageChanged -= OnLanguageChanged;
        CloseBrowserSocket();
        CancelRegistryFetch();
    }

    private async void OnHostPressed()
    {
        CloseBrowserSocket();
        CancelRegistryFetch();
        int port = HostPort();
        string hostWeather = ReadOption("--weather") ?? _selectedHostWeather;
        if (string.IsNullOrWhiteSpace(hostWeather))
        {
            hostWeather = "calm";
        }

        _serverProcess = new ServerProcessManager();
        GetTree().Root.AddChild(_serverProcess);
        ServerProcessManager.Instance = _serverProcess;

        LoadingScreen.Hold(
            LocalizationService.Tr("mp.hosting_title"),
            LocalizationService.Tr("mp.hosting_starting", port));
        if (!_serverProcess.Start(
                port,
                HasFlag("--globe"),
                hostWeather,
                ReadOption("--registry-url"),
                ReadOption("--public-host"),
                ReadOption("--registry-token")))
        {
            LoadingScreen.Dismiss();
            if (_status is not null)
            {
                _status.Text = LocalizationService.Tr("mp.hosting_failed");
            }

            return;
        }

        if (_status is not null)
        {
            _status.Text = LocalizationService.Tr("mp.hosting_status_starting", port);
        }

        await ToSignal(GetTree().CreateTimer(3.0), SceneTreeTimer.SignalName.Timeout);

        LaunchConfig.Address = "127.0.0.1";
        LaunchConfig.Port = port;
        LaunchConfig.Weather = hostWeather;
        LoadingScreen.Go("res://scenes/Multiplayer.tscn",
            LocalizationService.Tr("mp.hosting_title"),
            LocalizationService.Tr("mp.hosting_joining", port));
    }

    private void RefreshWeatherPresets()
    {
        _weatherLoadResult = WeatherPresetDiscovery.Load();
        WeatherLibrary library = _weatherLoadResult.Library;
        string activeTheatre = GameSettings.Theatre;
        bool isContinental = WeatherPresetHelper.IsContinentalTheatre(activeTheatre);
        int? activeMonth = isContinental && _selectedWeatherMonth >= 1 && _selectedWeatherMonth <= 12
            ? _selectedWeatherMonth
            : null;

        WeatherPreset[] visiblePresets = WeatherPresetHelper.FilterForTheatre(
            library.Presets,
            activeTheatre,
            activeMonth);

        WeatherPreset resolvedSingle = WeatherPresetHelper.ResolveValidForTheatre(
            library.Presets,
            activeTheatre,
            activeMonth,
            _selectedWeather);
        _selectedWeather = resolvedSingle.Name;
        LaunchConfig.Weather = _selectedWeather;

        WeatherPreset resolvedHost = WeatherPresetHelper.ResolveValidForTheatre(
            library.Presets,
            activeTheatre,
            activeMonth,
            _selectedHostWeather);
        _selectedHostWeather = resolvedHost.Name;

        _syncingWeatherPickers = true;
        try
        {
            PopulateMonthOption(_singleMonthOption, _selectedWeatherMonth);
            PopulateMonthOption(_hostMonthOption, _selectedWeatherMonth);
            PopulateWeatherOption(_singleWeatherOption, visiblePresets, _weatherLoadResult, _selectedWeather);
            PopulateWeatherOption(_hostWeatherOption, visiblePresets, _weatherLoadResult, _selectedHostWeather);
        }
        finally
        {
            _syncingWeatherPickers = false;
        }

        UpdateContinentalWeatherModeUi(isContinental);
        RefreshSingleWeatherSummary();
        UpdateWeatherOptionTooltip(_hostWeatherOption, _selectedHostWeather);
        RefreshHostWeatherMapPreview();
    }

    private void UpdateContinentalWeatherModeUi(bool isContinental)
    {
        if (_singleMonthBox is not null)
        {
            _singleMonthBox.Visible = isContinental;
        }

        if (_singleWeatherMapPane is not null)
        {
            _singleWeatherMapPane.Visible = isContinental;
        }

        if (_singlePanel is not null)
        {
            float halfW = isContinental ? 610.0f : 470.0f;
            _singlePanel.OffsetLeft = -halfW;
            _singlePanel.OffsetRight = halfW;
        }

        if (_hostMonthOption is not null)
        {
            _hostMonthOption.Visible = isContinental;
        }

        if (_hostWeatherMapButton is not null)
        {
            _hostWeatherMapButton.Visible = isContinental;
            if (!isContinental)
            {
                _hostWeatherMapButton.SetPressedNoSignal(false);
            }
        }

        if (_hostWeatherMapPanel is not null && !isContinental)
        {
            _hostWeatherMapPanel.Visible = false;
        }
    }

    private static void PopulateMonthOption(OptionButton? option, int selectedMonth)
    {
        if (option is null)
        {
            return;
        }

        option.Clear();
        int selectedIndex = 0;
        for (int m = 0; m <= 12; m++)
        {
            string label = LocalizedMonthName(m);
            option.AddItem(label);
            option.SetItemMetadata(m, m);
            if (m == selectedMonth)
            {
                selectedIndex = m;
            }
        }

        option.Selected = selectedIndex;
    }

    private static string LocalizedMonthName(int month)
    {
        string key = month is >= 1 and <= 12
            ? $"weather.month.{month:D2}"
            : "weather.month.all";
        return LocalizationService.Catalog.ContainsKey(key)
            ? LocalizationService.Tr(key)
            : WeatherPresetHelper.MonthEnglishName(month);
    }

    private static void PopulateWeatherOption(
        OptionButton? option,
        IReadOnlyList<WeatherPreset> presets,
        WeatherLoadResult loadResult,
        string selectedName)
    {
        if (option is null)
        {
            return;
        }

        option.Clear();
        int selectedIndex = 0;
        for (int i = 0; i < presets.Count; i++)
        {
            WeatherPreset preset = presets[i];
            option.AddItem(LocalizedWeatherDisplayName(preset));
            option.SetItemMetadata(i, preset.Name);
            loadResult.PresetSources.TryGetValue(preset.Name, out string? sourcePath);
            option.SetItemTooltip(i, FormatLocalizedWeatherTooltip(preset, sourcePath));
            if (string.Equals(preset.Name, selectedName, StringComparison.Ordinal))
            {
                selectedIndex = i;
            }
        }

        if (presets.Count > 0)
        {
            option.Selected = selectedIndex;
        }
    }

    private void RefreshSingleWeatherSummary()
    {
        if (_singleWeatherSummary is null || _weatherLoadResult is null)
        {
            return;
        }

        if (!_weatherLoadResult.Library.TryResolve(_selectedWeather, out WeatherPreset preset))
        {
            preset = _weatherLoadResult.Library.Default;
        }

        _singleWeatherSummary.Text = FormatLocalizedWeatherSummary(preset);
        UpdateWeatherOptionTooltip(_singleWeatherOption, preset.Name);
        if (_singleWeatherMapPreview is not null && WeatherPresetHelper.IsContinentalTheatre(GameSettings.Theatre))
        {
            _singleWeatherMapPreview.SetPreset(preset);
        }
    }

    private void RefreshHostWeatherMapPreview()
    {
        if (_hostWeatherMapPreview is null || _weatherLoadResult is null)
        {
            return;
        }

        if (!WeatherPresetHelper.IsContinentalTheatre(GameSettings.Theatre))
        {
            return;
        }

        if (!_weatherLoadResult.Library.TryResolve(_selectedHostWeather, out WeatherPreset preset))
        {
            preset = _weatherLoadResult.Library.Default;
        }

        _hostWeatherMapPreview.SetPreset(preset);
    }

    private void ApplyWeatherMapCliReviewOptions()
    {
        if (_singleWeatherMapPreview is null)
        {
            return;
        }

        string? layerArg = ReadOption("--weather-layer");
        if (!string.IsNullOrWhiteSpace(layerArg))
        {
            WeatherMapLayer layer = layerArg.Trim().ToLowerInvariant() switch
            {
                "clouds" or "cloud" => WeatherMapLayer.Clouds,
                "wind" => WeatherMapLayer.Wind,
                "temp" or "temperature" => WeatherMapLayer.Temperature,
                _ => WeatherMapLayer.Radar,
            };
            _singleWeatherMapPreview.SetLayer(layer);
        }

        string? hoverArg = ReadOption("--weather-hover");
        if (!string.IsNullOrWhiteSpace(hoverArg))
        {
            string[] parts = hoverArg.Split(',');
            if (parts.Length == 2
                && double.TryParse(parts[0], NumberStyles.Float, CultureInfo.InvariantCulture, out double lat)
                && double.TryParse(parts[1], NumberStyles.Float, CultureInfo.InvariantCulture, out double lon))
            {
                _singleWeatherMapPreview.SetPinnedProbe(lat, lon);
            }
        }
    }

    private void UpdateWeatherOptionTooltip(OptionButton? option, string presetName)
    {
        if (option is null || _weatherLoadResult is null)
        {
            return;
        }

        if (!_weatherLoadResult.Library.TryResolve(presetName, out WeatherPreset preset))
        {
            preset = _weatherLoadResult.Library.Default;
        }

        _weatherLoadResult.PresetSources.TryGetValue(preset.Name, out string? sourcePath);
        option.TooltipText = FormatLocalizedWeatherTooltip(preset, sourcePath);
    }

    private static string LocalizedScenarioDisplayName(SingleMissionScenarioSpec spec)
    {
        string key = SingleMissionScenarioModel.GetDisplayNameKey(spec);
        return LocalizationService.Catalog.ContainsKey(key)
            ? LocalizationService.Tr(key)
            : spec.DisplayName;
    }

    private static string LocalizedScenarioSummary(SingleMissionScenarioSpec spec)
    {
        string key = SingleMissionScenarioModel.GetSummaryKey(spec);
        return LocalizationService.Catalog.ContainsKey(key)
            ? LocalizationService.Tr(key)
            : spec.Summary;
    }

    private static string LocalizedTimePresetDisplayName(TimeOfDayPreset preset)
    {
        string key = $"single.time_preset.{preset.Id}";
        return LocalizationService.Catalog.ContainsKey(key)
            ? LocalizationService.Tr(key)
            : preset.DisplayName;
    }

    private static string LocalizedWeatherDisplayName(WeatherPreset preset)
    {
        string key = $"weather.preset.{preset.Name}";
        return LocalizationService.Catalog.ContainsKey(key)
            ? LocalizationService.Tr(key)
            : preset.DisplayName;
    }

    private string LocalizedWeatherDisplayNameById(string weatherName)
    {
        if (_weatherLoadResult is not null
            && _weatherLoadResult.Library.TryResolve(weatherName, out WeatherPreset preset))
        {
            return LocalizedWeatherDisplayName(preset);
        }

        string key = $"weather.preset.{weatherName}";
        return LocalizationService.Catalog.ContainsKey(key)
            ? LocalizationService.Tr(key)
            : weatherName;
    }

    private static string LocalizedTheatreName(string theatreId)
    {
        string key = $"theatre.{theatreId}";
        return LocalizationService.Catalog.ContainsKey(key)
            ? LocalizationService.Tr(key)
            : TheatreCatalog.Name(theatreId);
    }

    private static string LocalizedGraphicsQualityName(GraphicsQualityPreset preset) => preset switch
    {
        GraphicsQualityPreset.Low => LocalizationService.Tr("settings.graphics_quality.low"),
        GraphicsQualityPreset.Medium => LocalizationService.Tr("settings.graphics_quality.medium"),
        GraphicsQualityPreset.High => LocalizationService.Tr("settings.graphics_quality.high"),
        GraphicsQualityPreset.Ultra => LocalizationService.Tr("settings.graphics_quality.ultra"),
        _ => GraphicsQualityModel.DisplayName(preset),
    };

    private static string LocalizedKindGroupLabel(StartLocationKind kind) => kind switch
    {
        StartLocationKind.Airfield => LocalizationService.Tr("single.kind_group.airfield"),
        StartLocationKind.City => LocalizationService.Tr("single.kind_group.city"),
        StartLocationKind.Landmark => LocalizationService.Tr("single.kind_group.landmark"),
        StartLocationKind.Mountain => LocalizationService.Tr("single.kind_group.mountain"),
        _ => StartLocationCatalog.KindGroupLabel(kind),
    };

    private static string LocalizedKindSingularLabel(StartLocationKind kind) => kind switch
    {
        StartLocationKind.Airfield => LocalizationService.Tr("single.kind_singular.airfield"),
        StartLocationKind.City => LocalizationService.Tr("single.kind_singular.city"),
        StartLocationKind.Landmark => LocalizationService.Tr("single.kind_singular.landmark"),
        StartLocationKind.Mountain => LocalizationService.Tr("single.kind_singular.mountain"),
        _ => StartLocationCatalog.KindSingularLabel(kind),
    };

    private static string LocalizedDisabledReason(
        StartLocationEntry entry, StartLocationAvailability availability)
    {
        if (!TheatreCatalog.IsInstalled(StartLocationCatalog.EuropeLayerId))
        {
            return LocalizationService.Tr("single.disabled.europe_not_installed");
        }

        if (entry.GlobeOnly && !TheatreCatalog.IsGeodeticInstalled())
        {
            return LocalizationService.Tr("single.disabled.globe_not_installed");
        }

        if (entry.LayerId.Length > 0
            && !string.Equals(entry.LayerId, StartLocationCatalog.EuropeLayerId, StringComparison.Ordinal)
            && !TheatreCatalog.IsInstalled(entry.LayerId))
        {
            return LocalizationService.Tr("single.disabled.layer_not_installed", entry.LayerId);
        }

        if (entry.RegionId.Length > 0 && !TheatreCatalog.IsRegionInstalled(entry.RegionId))
        {
            return LocalizationService.Tr("single.disabled.region_not_installed", entry.RegionId);
        }

        return availability.DisabledReason ?? "";
    }

    private static string FormatLocalizedWeatherSummary(WeatherPreset preset)
    {
        var parts = new List<string>(5);
        double minWindKmh = preset.SurfaceWindSpeedMs * 3.6;
        double maxWindKmh = minWindKmh;
        double? minVisKm = preset.VisibilityKm;
        double? maxVisKm = preset.VisibilityKm;
        bool hasRain = preset.PrecipitationKind == PrecipitationKind.Rain && preset.PrecipitationIntensity > 0.0;
        bool hasSnow = preset.PrecipitationKind == PrecipitationKind.Snow && preset.PrecipitationIntensity > 0.0;
        bool hasStorm = preset.ThunderstormActivity > 0.0;

        for (int i = 0; i < preset.Regions.Count; i++)
        {
            WeatherRegion r = preset.Regions[i];
            double wKmh = r.SurfaceWindSpeedMs * 3.6;
            if (wKmh < minWindKmh) minWindKmh = wKmh;
            if (wKmh > maxWindKmh) maxWindKmh = wKmh;

            if (r.VisibilityKm is double rv)
            {
                minVisKm = minVisKm is double curMin ? Math.Min(curMin, rv) : rv;
                maxVisKm = maxVisKm is double curMax ? Math.Max(curMax, rv) : rv;
            }

            if (r.PrecipitationIntensity > 0.0)
            {
                if (r.ExplicitPrecipitationKind == PrecipitationKind.Snow
                    || (r.ExplicitPrecipitationKind is null && r.EffectiveFreezingLevelMslM <= 0.0))
                {
                    hasSnow = true;
                }
                else
                {
                    hasRain = true;
                }
            }

            if (r.ThunderstormActivity > 0.0)
            {
                hasStorm = true;
            }
        }

        if (maxWindKmh <= 0.05)
        {
            parts.Add(LocalizationService.Tr("weather.cond.calm"));
        }
        else if (Math.Abs(maxWindKmh - minWindKmh) < 1.0)
        {
            double wrapped = ((preset.SurfaceWindDirectionDeg % 360.0) + 360.0) % 360.0;
            string[] sectors = { "N", "NE", "E", "SE", "S", "SW", "W", "NW" };
            string dir = sectors[(int)Math.Floor((wrapped + 22.5) / 45.0) & 7];
            parts.Add(LocalizationService.Tr(
                "weather.cond.wind_dir",
                maxWindKmh.ToString("F0", CultureInfo.InvariantCulture),
                dir));
        }
        else
        {
            parts.Add(LocalizationService.Tr(
                "weather.cond.wind_range",
                minWindKmh.ToString("F0", CultureInfo.InvariantCulture),
                maxWindKmh.ToString("F0", CultureInfo.InvariantCulture)));
        }

        if (minVisKm is double vMin && maxVisKm is double vMax)
        {
            if (Math.Abs(vMax - vMin) < 0.5)
            {
                parts.Add(LocalizationService.Tr(
                    "weather.cond.vis_km",
                    vMin.ToString("0.#", CultureInfo.InvariantCulture)));
            }
            else
            {
                parts.Add(LocalizationService.Tr(
                    "weather.cond.vis_range_km",
                    vMin.ToString("0.#", CultureInfo.InvariantCulture),
                    vMax.ToString("0.#", CultureInfo.InvariantCulture)));
            }
        }
        else
        {
            parts.Add(LocalizationService.Tr("weather.cond.vis_alt"));
        }

        if (hasRain && hasSnow)
        {
            parts.Add(LocalizationService.Tr("weather.cond.rain_snow"));
        }
        else if (hasSnow)
        {
            parts.Add(LocalizationService.Tr("weather.cond.snow"));
        }
        else if (hasRain)
        {
            parts.Add(LocalizationService.Tr("weather.cond.rain"));
        }

        if (hasStorm)
        {
            parts.Add(LocalizationService.Tr("weather.cond.storms"));
        }

        if (preset.Regions.Count > 0)
        {
            parts.Add(preset.Regions.Count == 1
                ? LocalizationService.Tr("weather.cond.region_one")
                : LocalizationService.Tr("weather.cond.regions_many", preset.Regions.Count));
        }

        return string.Join(" · ", parts);
    }

    private static string FormatLocalizedWeatherTooltip(WeatherPreset preset, string? sourcePath = null)
    {
        var sb = new System.Text.StringBuilder();
        string displayName = LocalizedWeatherDisplayName(preset);
        sb.Append(displayName);
        if (!string.Equals(displayName, preset.Name, StringComparison.Ordinal))
        {
            sb.Append(" (").Append(preset.Name).Append(')');
        }

        if (!string.IsNullOrWhiteSpace(preset.Summary))
        {
            sb.AppendLine().Append(preset.Summary);
        }

        sb.AppendLine().Append(FormatLocalizedWeatherSummary(preset));
        if (!string.IsNullOrWhiteSpace(preset.Season))
        {
            sb.Append(" · ").Append(LocalizationService.Tr("weather.tooltip.season", preset.Season));
        }

        if (!string.IsNullOrWhiteSpace(sourcePath))
        {
            sb.AppendLine().Append(LocalizationService.Tr("weather.tooltip.source", sourcePath));
        }

        return sb.ToString();
    }

    private void OnJoinPressed()
    {
        CloseBrowserSocket();
        CancelRegistryFetch();
        LaunchConfig.Address = string.IsNullOrWhiteSpace(_address.Text)
            ? "127.0.0.1"
            : _address.Text.Trim();
        LaunchConfig.Port = ParsePort();
        LaunchConfig.Password = _password?.Text ?? "";
        LoadingScreen.Go("res://scenes/Multiplayer.tscn",
            LocalizationService.Tr("mp.joining_title"),
            $"{LaunchConfig.Address}:{LaunchConfig.Port}");
    }

    private int HostPort()
    {
        if (int.TryParse(ReadOption("--port"), out int cliPort) && cliPort is > 0 and < 65536)
        {
            return cliPort;
        }

        return ParsePort();
    }

    private int ParsePort() =>
        int.TryParse(_port?.Text, out int port) && port is > 0 and < 65536
            ? port
            : LaunchConfig.DefaultPort;

    private async void CaptureScreenshot(string path)
    {
        await ToSignal(GetTree().CreateTimer(0.1), SceneTreeTimer.SignalName.Timeout);
        if (HasFlag("--launcher-focus-accessibility") && _colorVisionOption is not null)
        {
            _colorVisionOption.GrabFocus();
        }
        if (HasFlag("--launcher-trim-review"))
        {
            if (_keysOverlay.Visible)
            {
                _keysScroll.ScrollVertical = 440;
            }

            if (_hotasOverlay.Visible)
            {
                _hotasScroll.ScrollVertical = 1000;
            }
        }

        await ToSignal(GetTree().CreateTimer(1.7), SceneTreeTimer.SignalName.Timeout);
        await ToSignal(RenderingServer.Singleton, RenderingServer.SignalName.FramePostDraw);
        Image image = GetViewport().GetTexture().GetImage();
        Error error = (path.EndsWith(".jpg", StringComparison.OrdinalIgnoreCase)
            || path.EndsWith(".jpeg", StringComparison.OrdinalIgnoreCase))
            ? image.SaveJpg(path, 0.90f)
            : image.SavePng(path);
        if (error == Error.Ok)
        {
            GD.Print($"Launcher screenshot written to {path}");
        }

        GetTree().Quit();
    }

    private static string? ReadOption(string name)
    {
        string[] args = OS.GetCmdlineUserArgs();
        for (int i = 0; i < args.Length - 1; i++)
        {
            if (args[i] == name)
            {
                return args[i + 1];
            }
        }

        return null;
    }

    private static bool HasFlag(string name)
    {
        foreach (string arg in OS.GetCmdlineUserArgs())
        {
            if (arg == name)
            {
                return true;
            }
        }

        return false;
    }
}
