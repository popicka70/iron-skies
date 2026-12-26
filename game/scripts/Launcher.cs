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
using IronSkies.FlightModel.Traffic;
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
    private Label _singleMonthLabel = null!;
    private OptionButton _singleMonthOption = null!;
    private OptionButton _singleWeatherOption = null!;
    private OptionButton _singleTimeOption = null!;
    private SpinBox _singleTimeSpin = null!;
    private Label _singleWeatherSummary = null!;
    private Label _singleWeatherMapHeader = null!;
    private WeatherMapPreview _singleWeatherMapPreview = null!;
    private Label _singleScenarioLabel = null!;
    private OptionButton _singleScenarioOption = null!;
    private Label _singleAlternativeLabel = null!;
    private OptionButton _singleAlternativeOption = null!;
    private Label _singleScenarioSummary = null!;
    private Label _singleBanditsLabel = null!;
    private SpinBox _singleBanditsSpin = null!;
    private Label _singleAlliesLabel = null!;
    private SpinBox _singleAlliesSpin = null!;
    private Label _singleAltitudeLabel = null!;
    private OptionButton _singleAltitudeOption = null!;
    private SpinBox _singleAltitudeSpin = null!;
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
    private int _selectedBandits = SingleMissionScenarioModel.Default.DefaultBandits;
    private int _selectedAllies = SingleMissionScenarioModel.Default.DefaultWingmen;
    private double _selectedStartAltitudeM = SinglePlayerMissionSettingsModel.DefaultStartAltitudeMeters;
    private OptionButton _singleDateOption = null!;
    private bool _syncingWeatherPickers;
    private bool _syncingTimePicker;
    private bool _syncingScenarioPickers;
    private bool _syncingAltitudePicker;
    private bool _syncingSinglePlayer;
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
    private Label _settingsAircraftVisibilityLabel = null!;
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
    private Label _settingsRadioLanguageLabel = null!;
    private OptionButton _radioLanguageOption = null!;
    private Label _settingsTrafficDensityLabel = null!;
    private OptionButton _trafficDensityOption = null!;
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
    private Button _keysCaptureClearButton = null!;
    private Button _hotasRefreshButton = null!;
    private Button _hotasResetButton = null!;
    private Button _hotasBackButton = null!;
    private Button _hotasCaptureClearButton = null!;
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
    private CheckBox _icingCheck = null!;
    private CheckBox _reduceFlashesCheck = null!;
    private CheckBox _armoredGlassRefractionCheck = null!;
    private OptionButton _graphicsQualityOption = null!;
    private OptionButton _antiAliasingOption = null!;
    private OptionButton _aircraftVisibilityOption = null!;
    private OptionButton _vsyncOption = null!;
    private OptionButton _frameRateCapOption = null!;
    private OptionButton _colorVisionOption = null!;
    private CheckButton _highContrastCheck = null!;
    private CheckButton _visualCaptionsCheck = null!;
    private HSlider _uiTextScaleSlider = null!;
    private Label _uiTextScaleValueLabel = null!;
    private Control _keysOverlay = null!;
    private Label _keysStatus = null!;
    private Label _keysColActionLabel = null!;
    private Label _keysColKeyboardLabel = null!;
    private Label _keysColJoystickLabel = null!;
    private ScrollContainer _keysScroll = null!;
    private readonly Dictionary<FlightAction, Label> _keyActionLabels = new();
    private readonly Dictionary<FlightAction, Button> _keyButtons = new();
    private readonly Dictionary<FlightAction, Button> _keyJoyButtons = new();
    private readonly List<Button> _keyJoyClearButtons = new();
    private FlightAction? _rebindAction;
    private Button? _rebindButton;
    private FlightAction? _rebindJoyAction;
    private Button? _rebindJoyButton;

    private Control _hotasOverlay = null!;
    private Label _hotasDevices = null!;
    private Label _hotasStatus = null!;
    private HSlider _hotasDeadzone = null!;
    private ScrollContainer _hotasScroll = null!;
    private readonly Dictionary<HotasAxis, Label> _hotasAxisLabels = new();
    private readonly Dictionary<HotasAxis, Button> _hotasAxisButtons = new();
    private readonly Dictionary<HotasAxis, CheckButton> _hotasInvertChecks = new();
    private readonly Dictionary<HotasAxis, Button> _hotasCalibrateButtons = new();
    private readonly Dictionary<HotasButton, Label> _hotasButtonLabels = new();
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
            && ReadOption("--join") is null
            && !HasFlag("--single-fly-selftest")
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

        RestoreSinglePlayerSettingsFromGameSettings();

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

        if (ReadOption("--lang-selftest") is { } langSelfTest)
        {
            RunLanguageSelfTest(langSelfTest);
            return;
        }

        if (HasFlag("--single-settings-selftest"))
        {
            RunSinglePlayerSettingsSelfTest();
            return;
        }

        if (HasFlag("--single-settings-verify"))
        {
            RunSinglePlayerSettingsVerify();
            return;
        }

        if (HasFlag("--single-fly-selftest"))
        {
            ShowSinglePlayer();
            StartSinglePlayer(_selectedStartId);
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
            _syncingSinglePlayer = true;
            try
            {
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
            finally
            {
                _syncingSinglePlayer = false;
            }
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

        if (AircraftMeshCache.Enabled)
        {
            AddChild(new AircraftMeshCacheBuilder());
        }

        if (HasFlag("--host"))
        {
            OnHostPressed();
        }
        else if (ReadOption("--join") is { } joinAddress)
        {
            JoinFromCommandLine(joinAddress);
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

            _selectedHostWeather = WithSeed(_hostWeatherOption.GetItemMetadata((int)index).AsString());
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
                _hostWeatherMapPanel.Visible = pressed;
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

    public override void _ExitTree()
    {
        LocalizationService.LanguageChanged -= OnLanguageChanged;
        CloseBrowserSocket();
        CancelRegistryFetch();
    }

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
