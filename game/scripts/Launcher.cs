using System;
using System.Collections.Generic;
using System.Globalization;
using System.Threading;
using System.Threading.Tasks;
using Godot;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Input;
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
    private Label _singleEraLabel = null!;
    private OptionButton _singleEraOption = null!;
    private Label _singleAircraftCardTitle = null!;
    private Label _singleAircraftCardName = null!;
    private Label _singleAircraftCardDetail = null!;
    private Button _singleAircraftSetupButton = null!;
    private Label _singleWeatherCardTitle = null!;
    private Label _singleWeatherCardHeadline = null!;
    private Label _singleWeatherCardDetail = null!;
    private Button _singleWeatherSetupButton = null!;
    private OptionButton _singleLoadoutOption = null!;
    private Label _singleTheatreLabel = null!;
    private OptionButton _singleTheatreOption = null!;
    private Label _singleMonthLabel = null!;
    private OptionButton _singleMonthOption = null!;
    private OptionButton _singleWeatherOption = null!;
    private OptionButton _singleTimeOption = null!;
    private Button _singleTimeLocalButton = null!;
    private Button _singleTimeUtcButton = null!;
    private SpinBox _singleTimeSpin = null!;
    private Label _singleTimeDualLabel = null!;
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
    private WeatherLoadResult? _weatherLoadResult;
    private AircraftEra _selectedEra = AircraftEra.Ww2;
    private readonly Dictionary<AircraftEra, string> _lastAircraftByEra = new();
    private bool _syncingEraPickers;
    private string _selectedWeather = "calm";
    private int _selectedWeatherMonth = WeatherPresetHelper.DefaultContinentalMonth;
    private double _selectedTimeOfDayHours = TimeOfDayModel.DefaultUtcHours;
    private TimeReferenceMode _selectedTimeReference = TimeOfDayModel.DefaultReferenceMode;
    private string _selectedTimePresetId = "midday";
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
    private Label _mainSingleSectionLabel = null!;
    private Label _mainOnlineSectionLabel = null!;
    private Button _mainSingleButton = null!;
    private Button _mainMissionsButton = null!;
    private Button _mainDuelButton = null!;
    private Button _mainOnlineButton = null!;
    private Button _mainGalleryButton = null!;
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
    private Label _mainLanLabel = null!;
    private Label _mainHintLabel = null!;
    private Label _singleTitleLabel = null!;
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
    private readonly List<(PanelContainer Panel, float PadX, float PadY)> _subCardPanels = new();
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
    private readonly KeyRebindConflictTracker _rebindConflicts = new();
    private readonly AxisHalfCaptureLatch _axisCaptureLatch = new();
    private readonly Dictionary<(int Device, int Axis), double> _axisCaptureBaselines = new();
    private (int Device, JoyButton Button)? _suppressJoyRelease;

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
        if (DisplayServer.GetName() != "headless")
        {
            JitWarmup.Start();
        }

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

        if (ReadOption("--join") is null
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
        else if (LaunchConfig.OpenOnlineSetup)
        {
            LaunchConfig.OpenOnlineSetup = false;
            ShowOnline();
        }
        else if (HasFlag("--open-online"))
        {
            ShowOnline();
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
        else if (HasFlag("--open-singleplayer") || HasFlag("--open-single-weather") || HasFlag("--open-single-aircraft"))
        {
            ShowSinglePlayer();
            _syncingSinglePlayer = true;
            try
            {
                if (ReadOption("--single-aircraft") is { } reviewAircraft
                    && AircraftRegistry.FindById(reviewAircraft) is { } reviewAcEntry)
                {
                    SelectPlayerAircraft(reviewAcEntry.Id, persist: false);
                }

                if (ReadOption("--single-loadout") is { } reviewLoadout)
                {
                    SelectPlayerLoadout(reviewLoadout, persist: false);
                }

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
                RefreshSinglePlayerSummary();
            }
            finally
            {
                _syncingSinglePlayer = false;
            }

            if (HasFlag("--open-single-weather"))
            {
                ShowSinglePlayerWeather();
            }
            else if (HasFlag("--open-single-aircraft"))
            {
                ShowSinglePlayerAircraft();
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

        if (ReadOption("--join") is { } joinAddress)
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

        for (int i = 0; i < _subCardPanels.Count; i++)
        {
            (PanelContainer card, float padX, float padY) = _subCardPanels[i];
            card.AddThemeStyleboxOverride("panel", CreateSubCardStyle(palette, padX, padY));
        }

        if (_languageBarPanel is not null)
        {
            _languageBarPanel.AddThemeStyleboxOverride(
                "panel",
                UiAccessibility.CreatePanelStyle(
                    palette, GameSettings.HudHighContrast, 12.0f, 5.0f));
        }

        ApplyOidcUiTheme(palette);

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
            OffsetLeft = -240.0f,
            OffsetTop = -255.0f,
            OffsetRight = 240.0f,
            OffsetBottom = 255.0f,
            Alignment = BoxContainer.AlignmentMode.Center,
        };
        box.AddThemeConstantOverride("separation", 8);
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

        box.AddChild(new Control { CustomMinimumSize = new Vector2(0.0f, 10.0f) });

        Button MakeButton(string text, float height = 40.0f)
        {
            var button = new Button
            {
                Text = text,
                CustomMinimumSize = new Vector2(440.0f, height),
            };
            RegisterFontScale(button, 17);
            box.AddChild(button);
            return button;
        }

        Label MakeSectionHeader(string key)
        {
            var label = new Label
            {
                Text = LocalizationService.Tr(key),
                HorizontalAlignment = HorizontalAlignment.Left,
            };
            RegisterFontScale(label, 12);
            label.AddThemeColorOverride("font_color", new Color(0.60f, 0.72f, 0.65f));
            box.AddChild(label);
            return label;
        }

        // Single Player section
        _mainSingleSectionLabel = MakeSectionHeader("menu.section_single_player");

        _mainSingleButton = MakeButton(LocalizationService.Tr("menu.single_player"), 42.0f);
        _mainSingleButton.Pressed += ShowSinglePlayer;

        var singleSubRow = new HBoxContainer();
        singleSubRow.AddThemeConstantOverride("separation", 8);
        box.AddChild(singleSubRow);

        _mainMissionsButton = new Button
        {
            Text = LocalizationService.Tr("menu.missions"),
            CustomMinimumSize = new Vector2(0.0f, 36.0f),
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
        };
        RegisterFontScale(_mainMissionsButton, 15);
        _mainMissionsButton.Pressed += ShowMissions;
        singleSubRow.AddChild(_mainMissionsButton);

        _mainDuelButton = new Button
        {
            Text = LocalizationService.Tr("menu.duel"),
            CustomMinimumSize = new Vector2(0.0f, 36.0f),
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
        };
        RegisterFontScale(_mainDuelButton, 15);
        _mainDuelButton.Pressed += () =>
        {
            LaunchConfig.Reset();
            LaunchConfig.Mission = "duel";
            LoadingScreen.Go("res://scenes/Main.tscn", MissionTitle("duel"), SinglePlayerDetail());
        };
        singleSubRow.AddChild(_mainDuelButton);

        box.AddChild(new Control { CustomMinimumSize = new Vector2(0.0f, 8.0f) });

        // Online section
        _mainOnlineSectionLabel = MakeSectionHeader("menu.section_online");

        _mainOnlineButton = MakeButton(LocalizationService.Tr("menu.online"), 42.0f);
        _mainOnlineButton.Pressed += () => ShowOnline();

        box.AddChild(new Control { CustomMinimumSize = new Vector2(0.0f, 12.0f) });

        // Showcase & application controls
        _mainGalleryButton = MakeButton(LocalizationService.Tr("menu.aircraft_gallery"), 38.0f);
        _mainGalleryButton.Pressed +=
            () => LoadingScreen.Go("res://scenes/Gallery.tscn", LocalizationService.Tr("menu.aircraft_gallery"));

        _mainSettingsButton = MakeButton(LocalizationService.Tr("menu.settings"), 38.0f);
        _mainSettingsButton.Pressed += ShowSettings;

        _mainQuitButton = MakeButton(LocalizationService.Tr("menu.quit"), 38.0f);
        _mainQuitButton.Pressed += () => GetTree().Quit();

        UiAccessibility.WireVerticalChain(new Control[]
        {
            _mainSingleButton,
            _mainMissionsButton,
            _mainOnlineButton,
            _mainGalleryButton,
            _mainSettingsButton,
            _mainQuitButton,
        }, wrap: true);
        UiAccessibility.WireHorizontalChain(new Control[] { _mainMissionsButton, _mainDuelButton }, wrap: false);
        _mainDuelButton.FocusMode = FocusModeEnum.All;
        _mainDuelButton.FocusNeighborTop = _mainSingleButton.GetPath();
        _mainDuelButton.FocusNeighborBottom = _mainOnlineButton.GetPath();

        BuildOnlineOverlay();
        BuildSettingsOverlay();
        BuildMissionsOverlay();
        BuildSinglePlayerOverlay();
        BuildSinglePlayerWeatherOverlay();
        BuildSinglePlayerAircraftOverlay();
        BuildKeysOverlay();
        BuildHotasOverlay();
        BuildLanguageBar();
        SyncAircraftPickers();
        RefreshWeatherPresets();
        RefreshSinglePlayerSummary();
        LocalizationService.LanguageChanged += OnLanguageChanged;
        ApplyAccessibilityTheme();
    }

    private PanelContainer CreateSubCardPanel(float padX = 12.0f, float padY = 9.0f)
    {
        var panel = new PanelContainer();
        panel.AddThemeStyleboxOverride("panel", CreateSubCardStyle(GameSettings.CurrentPalette, padX, padY));
        _subCardPanels.Add((panel, padX, padY));
        return panel;
    }

    private static StyleBoxFlat CreateSubCardStyle(AccessibilityPalette palette, float padX, float padY)
    {
        StyleBoxFlat style = UiAccessibility.CreatePanelStyle(palette, GameSettings.HudHighContrast, padX, padY);
        style.BgColor = GameSettings.HudHighContrast
            ? new Color(0.05f, 0.065f, 0.08f, 0.96f)
            : new Color(0.055f, 0.075f, 0.095f, 0.92f);
        return style;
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
        CancelOidcUiFlow(showCancelledMessage: false);
        CloseBrowserSocket();
        CancelRegistryFetch();
        CancelManagedServerFetch();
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
