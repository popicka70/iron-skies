using System;
using System.Collections.Generic;
using Godot;
using IronSkies.FlightModel.Control;

namespace IronSkies.Game;

/// <summary>Always-process pause and multiplayer menu shared by gameplay scenes.</summary>
public sealed partial class InGameMenu : CanvasLayer
{
    public enum MenuKind
    {
        SinglePlayer,
        Multiplayer,
    }

    public event Action? Opened;
    public event Action? Continued;
    public event Action? SettingsChanged;
    public event Action? FinishSortieRequested;

    private Control _root = null!;
    private PanelContainer _mainPanel = null!;
    private Control _buttons = null!;
    private Control _confirmation = null!;
    private PanelContainer _confirmPanel = null!;
    private Control _settingsOverlay = null!;
    private PanelContainer _settingsPanel = null!;
    private PanelContainer _languageBarPanel = null!;
    private Button _continueButton = null!;
    private Button? _sortieDebriefButton;
    private Button? _restartButton;
    private Button? _changeFlightButton;
    private Button? _mapEditorButton;
    private Button? _finishSortieButton;
    private Button? _serverAdminButton;
    private Button? _leaveServerButton;
    private Button _settingsButton = null!;
    private Button _mainMenuButton = null!;
    private Button _exitGameButton = null!;
    private Button _confirmYesButton = null!;
    private Button _confirmNoButton = null!;
    private Label _confirmationText = null!;
    private Label _confirmHeading = null!;
    private Label _titleLabel = null!;
    private Label _subtitleLabel = null!;

    private HSlider _volumeSlider = null!;
    private CheckButton _fullscreenCheck = null!;
    private Label _graphicsQualityLabel = null!;
    private OptionButton _graphicsQualityOption = null!;
    private Label _antiAliasingLabel = null!;
    private OptionButton _antiAliasingOption = null!;
    private Label _vsyncLabel = null!;
    private OptionButton _vsyncOption = null!;
    private Label _frameRateCapLabel = null!;
    private OptionButton _frameRateCapOption = null!;
    private Label _cockpitFovModeLabel = null!;
    private OptionButton _cockpitFovModeOption = null!;
    private CheckBox _headTrackingEnabledCheck = null!;
    private Label _headTrackingPortLabel = null!;
    private SpinBox _headTrackingPortSpin = null!;
    private CheckBox _headTracking6DofCheck = null!;
    private CheckBox _cockpitCameraShakeCheck = null!;
    private CheckBox _armoredGlassRefractionCheck = null!;
    private CheckBox _autoLevelOnCrewStationCheck = null!;
    private HSlider _hudScaleSlider = null!;
    private OptionButton _colorVisionOption = null!;
    private CheckButton _highContrastCheck = null!;
    private CheckButton _visualCaptionsCheck = null!;
    private HSlider _uiTextScaleSlider = null!;
    private OptionButton _languageOption = null!;
    private Label _radioLanguageLabel = null!;
    private OptionButton _radioLanguageOption = null!;
    private Label _diagHeaderLabel = null!;
    private CheckButton _crashReportingCheck = null!;
    private CheckButton _autoUpdateCheck = null!;
    private Button _exportDiagnosticButton = null!;
    private Label _diagnosticStatusLabel = null!;
    private Label _volLabel = null!;
    private Label _hudScaleLabel = null!;
    private Label _colorVisionLabel = null!;
    private Label _textScaleLabel = null!;
    private Label _languageLabel = null!;
    private Label _uiTextScaleValueLabel = null!;
    private Label _hudScaleValueLabel = null!;
    private Label _volumeValueLabel = null!;
    private Label _settingsTitleLabel = null!;
    private Button _settingsBackButton = null!;

    private readonly List<Control> _mainMenuFocusControls = new();
    private readonly List<Control> _settingsFocusControls = new();
    private readonly List<(Control Control, int BaseFontSize)> _scaledFontControls = new();
    private bool _syncingSettings;

    private Action? _pendingAction;
    private MenuKind _kind;

    public bool IsOpen => _root is not null && _root.Visible;

    /// <summary>Shows or hides the Multiplayer-only Finish Sortie button (hidden in legacy M0 MP).</summary>
    public void SetFinishSortieVisible(bool visible)
    {
        if (_finishSortieButton is null || _kind != MenuKind.Multiplayer)
        {
            return;
        }

        if (_finishSortieButton.Visible == visible)
        {
            return;
        }

        _finishSortieButton.Visible = visible;
        RewireMainMenuFocusChain();
    }

    public void Configure(
        MenuKind kind,
        Action restart,
        Action changeFlight,
        Action leaveServer,
        Action mainMenu,
        Action exitGame,
        Action? toggleMapEditor = null,
        Action? openSortieDebrief = null)
    {
        UiInputSanitizer.SanitizeInputMap();
        ProcessMode = ProcessModeEnum.Always;
        Layer = 100;
        _kind = kind;

        _root = new Control();
        _root.SetAnchorsPreset(Control.LayoutPreset.FullRect);
        _root.MouseFilter = Control.MouseFilterEnum.Stop;
        _root.Visible = false;
        AddChild(_root);

        var dim = new ColorRect { Color = new Color(0.0f, 0.0f, 0.0f, 0.72f) };
        dim.SetAnchorsPreset(Control.LayoutPreset.FullRect);
        _root.AddChild(dim);

        _mainPanel = new PanelContainer
        {
            AnchorLeft = 0.5f,
            AnchorTop = 0.5f,
            AnchorRight = 0.5f,
            AnchorBottom = 0.5f,
            OffsetLeft = -240.0f,
            OffsetTop = -305.0f,
            OffsetRight = 240.0f,
            OffsetBottom = 305.0f,
        };
        _root.AddChild(_mainPanel);

        var column = new VBoxContainer();
        column.AddThemeConstantOverride("separation", 10);
        _mainPanel.AddChild(column);
        _buttons = column;

        _titleLabel = new Label
        {
            Text = kind == MenuKind.SinglePlayer
                ? LocalizationService.Tr("pause.title_single")
                : LocalizationService.Tr("pause.title_multiplayer"),
            HorizontalAlignment = HorizontalAlignment.Center,
        };
        RegisterFontScale(_titleLabel, 26);
        column.AddChild(_titleLabel);

        _subtitleLabel = new Label
        {
            Text = kind == MenuKind.SinglePlayer
                ? LocalizationService.Tr("pause.subtitle_single")
                : LocalizationService.Tr("pause.subtitle_multiplayer"),
            HorizontalAlignment = HorizontalAlignment.Center,
            AutowrapMode = TextServer.AutowrapMode.WordSmart,
        };
        RegisterFontScale(_subtitleLabel, 13);
        column.AddChild(_subtitleLabel);

        column.AddChild(new Control { CustomMinimumSize = new Vector2(0.0f, 4.0f) });
        _continueButton = AddButton(LocalizationService.Tr("pause.continue"), ContinueFlight);
        if (openSortieDebrief is not null)
        {
            _sortieDebriefButton = AddButton(
                LocalizationService.Tr("pause.sortie_debrief"),
                () =>
                {
                    ContinueFlight();
                    openSortieDebrief();
                });
        }

        if (kind == MenuKind.SinglePlayer)
        {
            _restartButton = AddButton(
                LocalizationService.Tr("pause.restart_mission"),
                () => Confirm(LocalizationService.Tr("pause.confirm_restart"), restart));
            _changeFlightButton = AddButton(
                LocalizationService.Tr("pause.change_mission"),
                changeFlight);
            if (toggleMapEditor is not null)
            {
                _mapEditorButton = AddButton(
                    LocalizationService.Tr("pause.map_editor"),
                    () =>
                    {
                        ContinueFlight();
                        toggleMapEditor();
                    });
            }
        }
        else
        {
            _finishSortieButton = AddButton(
                LocalizationService.Tr("pause.finish_sortie"),
                () => Confirm(
                    LocalizationService.Tr("pause.confirm_finish_sortie"),
                    () => FinishSortieRequested?.Invoke()));
            _finishSortieButton.Visible = false;
            _serverAdminButton = AddButton(
                LocalizationService.Tr("admin.menu_button"),
                OpenAdminPanel);
            _serverAdminButton.Visible = false;
            _leaveServerButton = AddButton(
                LocalizationService.Tr("pause.leave_server"),
                () => Confirm(LocalizationService.Tr("pause.confirm_leave_server"), leaveServer));
        }

        _settingsButton = AddButton(LocalizationService.Tr("pause.settings"), OpenSettings);
        _mainMenuButton = AddButton(
            LocalizationService.Tr("pause.main_menu"),
            () => Confirm(LocalizationService.Tr("pause.confirm_main_menu"), mainMenu));
        _exitGameButton = AddButton(
            LocalizationService.Tr("pause.exit_game"),
            () => Confirm(LocalizationService.Tr("pause.confirm_exit"), exitGame));

        RewireMainMenuFocusChain();

        BuildConfirmation();
        BuildSettingsPanel();
        if (kind == MenuKind.Multiplayer)
        {
            BuildAdminPanel();
        }
        BuildLanguageBar();
        LocalizationService.LanguageChanged += OnLanguageChanged;
        LocalizationService.LanguageChanged += OnCrewAssistLabelLanguageChanged;
        ApplyAccessibilityTheme();
    }

    public override void _ExitTree()
    {
        LocalizationService.LanguageChanged -= OnLanguageChanged;
        LocalizationService.LanguageChanged -= OnCrewAssistLabelLanguageChanged;
    }

    private void OnCrewAssistLabelLanguageChanged()
    {
        if (_autoLevelOnCrewStationCheck is not null)
        {
            _autoLevelOnCrewStationCheck.Text = LocalizationService.Tr("settings.auto_level_on_crew_station");
        }
    }

    private Button AddButton(string text, Action action)
    {
        var button = new Button
        {
            Text = text,
            CustomMinimumSize = new Vector2(0.0f, 40.0f),
        };
        RegisterFontScale(button, 18);
        button.Pressed += action;
        _buttons.AddChild(button);
        _mainMenuFocusControls.Add(button);
        return button;
    }

    private void BuildConfirmation()
    {
        _confirmation = new Control { Visible = false };
        _confirmation.SetAnchorsPreset(Control.LayoutPreset.FullRect);
        _root.AddChild(_confirmation);

        var dim = new ColorRect { Color = new Color(0.0f, 0.0f, 0.0f, 0.72f) };
        dim.SetAnchorsPreset(Control.LayoutPreset.FullRect);
        _confirmation.AddChild(dim);

        _confirmPanel = new PanelContainer
        {
            AnchorLeft = 0.5f,
            AnchorTop = 0.5f,
            AnchorRight = 0.5f,
            AnchorBottom = 0.5f,
            OffsetLeft = -230.0f,
            OffsetTop = -95.0f,
            OffsetRight = 230.0f,
            OffsetBottom = 95.0f,
        };
        _confirmation.AddChild(_confirmPanel);

        var column = new VBoxContainer();
        column.AddThemeConstantOverride("separation", 16);
        _confirmPanel.AddChild(column);

        _confirmHeading = new Label
        {
            Text = LocalizationService.Tr("pause.confirm_heading"),
            HorizontalAlignment = HorizontalAlignment.Center,
        };
        RegisterFontScale(_confirmHeading, 16);
        column.AddChild(_confirmHeading);

        _confirmationText = new Label
        {
            HorizontalAlignment = HorizontalAlignment.Center,
            AutowrapMode = TextServer.AutowrapMode.WordSmart,
        };
        RegisterFontScale(_confirmationText, 14);
        column.AddChild(_confirmationText);

        var row = new HBoxContainer();
        row.AddThemeConstantOverride("separation", 10);
        column.AddChild(row);
        var yes = new Button
        {
            Text = LocalizationService.Tr("pause.yes"),
            CustomMinimumSize = new Vector2(0.0f, 36.0f),
            SizeFlagsHorizontal = Control.SizeFlags.ExpandFill,
        };
        RegisterFontScale(yes, 15);
        yes.Pressed += ConfirmAction;
        row.AddChild(yes);
        _confirmYesButton = yes;
        var no = new Button
        {
            Text = LocalizationService.Tr("pause.no"),
            CustomMinimumSize = new Vector2(0.0f, 36.0f),
            SizeFlagsHorizontal = Control.SizeFlags.ExpandFill,
        };
        RegisterFontScale(no, 15);
        no.Pressed += CancelConfirmation;
        row.AddChild(no);
        _confirmNoButton = no;

        UiAccessibility.WireHorizontalChain(new Control[] { yes, no }, wrap: true);
    }

    private void BuildSettingsPanel()
    {
        _settingsOverlay = new Control { Visible = false };
        _settingsOverlay.SetAnchorsPreset(Control.LayoutPreset.FullRect);
        _root.AddChild(_settingsOverlay);

        var dim = new ColorRect { Color = new Color(0.0f, 0.0f, 0.0f, 0.72f) };
        dim.SetAnchorsPreset(Control.LayoutPreset.FullRect);
        _settingsOverlay.AddChild(dim);

        _settingsPanel = new PanelContainer
        {
            AnchorLeft = 0.5f,
            AnchorTop = 0.5f,
            AnchorRight = 0.5f,
            AnchorBottom = 0.5f,
            OffsetLeft = -280.0f,
            OffsetTop = -285.0f,
            OffsetRight = 280.0f,
            OffsetBottom = 285.0f,
        };
        _settingsOverlay.AddChild(_settingsPanel);

        var outer = new VBoxContainer();
        outer.AddThemeConstantOverride("separation", 10);
        _settingsPanel.AddChild(outer);

        _settingsTitleLabel = new Label
        {
            Text = LocalizationService.Tr("settings.pause_title"),
            HorizontalAlignment = HorizontalAlignment.Center,
        };
        RegisterFontScale(_settingsTitleLabel, 22);
        outer.AddChild(_settingsTitleLabel);

        var scroll = new ScrollContainer
        {
            SizeFlagsVertical = Control.SizeFlags.ExpandFill,
            FollowFocus = true,
            HorizontalScrollMode = ScrollContainer.ScrollMode.Disabled,
        };
        outer.AddChild(scroll);

        var body = new VBoxContainer { SizeFlagsHorizontal = Control.SizeFlags.ExpandFill };
        body.AddThemeConstantOverride("separation", 8);
        scroll.AddChild(body);

        // Master volume
        var volRow = new HBoxContainer();
        _volLabel = new Label
        {
            Text = LocalizationService.Tr("settings.master_volume"),
            SizeFlagsHorizontal = Control.SizeFlags.ExpandFill,
        };
        RegisterFontScale(_volLabel, 14);
        volRow.AddChild(_volLabel);
        _volumeValueLabel = new Label { HorizontalAlignment = HorizontalAlignment.Right };
        RegisterFontScale(_volumeValueLabel, 13);
        volRow.AddChild(_volumeValueLabel);
        body.AddChild(volRow);

        _volumeSlider = new HSlider
        {
            MinValue = 0.0,
            MaxValue = 1.0,
            Step = 0.01,
            CustomMinimumSize = new Vector2(0.0f, 24.0f),
        };
        _volumeSlider.ValueChanged += value =>
        {
            if (_syncingSettings) return;
            GameSettings.MasterVolume = (float)value;
            _volumeValueLabel.Text = $"{Mathf.RoundToInt(GameSettings.MasterVolume * 100.0f)}%";
            GameSettings.ApplyAudio();
            GameSettings.Save();
            SettingsChanged?.Invoke();
        };
        body.AddChild(_volumeSlider);
        _settingsFocusControls.Add(_volumeSlider);

        _fullscreenCheck = new CheckButton { Text = LocalizationService.Tr("settings.fullscreen") };
        RegisterFontScale(_fullscreenCheck, 14);
        _fullscreenCheck.Toggled += pressed =>
        {
            if (_syncingSettings) return;
            GameSettings.Fullscreen = pressed;
            GameSettings.ApplyDisplay();
            GameSettings.Save();
            SettingsChanged?.Invoke();
        };
        body.AddChild(_fullscreenCheck);
        _settingsFocusControls.Add(_fullscreenCheck);

        // VSync mode and frame-rate limit (spec 0038); applied immediately.
        _vsyncLabel = new Label { Text = LocalizationService.Tr("settings.vsync") };
        RegisterFontScale(_vsyncLabel, 14);
        body.AddChild(_vsyncLabel);
        _vsyncOption = new OptionButton { CustomMinimumSize = new Vector2(0.0f, 32.0f) };
        RegisterFontScale(_vsyncOption, 14);
        PopulateVsyncOptions();
        _vsyncOption.ItemSelected += index =>
        {
            if (_syncingSettings) return;
            GameSettings.VsyncMode =
                (DisplayVsyncMode)_vsyncOption.GetItemMetadata((int)index).AsInt32();
            DisplayPacingApplier.Apply();
            GameSettings.Save();
            SettingsChanged?.Invoke();
        };
        body.AddChild(_vsyncOption);
        _settingsFocusControls.Add(_vsyncOption);

        _frameRateCapLabel = new Label { Text = LocalizationService.Tr("settings.frame_rate_cap") };
        RegisterFontScale(_frameRateCapLabel, 14);
        body.AddChild(_frameRateCapLabel);
        _frameRateCapOption = new OptionButton { CustomMinimumSize = new Vector2(0.0f, 32.0f) };
        RegisterFontScale(_frameRateCapOption, 14);
        PopulateFrameRateCapOptions();
        _frameRateCapOption.ItemSelected += index =>
        {
            if (_syncingSettings) return;
            GameSettings.FrameRateCap =
                (FrameRateCapSetting)_frameRateCapOption.GetItemMetadata((int)index).AsInt32();
            DisplayPacingApplier.Apply();
            GameSettings.Save();
            SettingsChanged?.Invoke();
        };
        body.AddChild(_frameRateCapOption);
        _settingsFocusControls.Add(_frameRateCapOption);

        // Graphics quality
        _graphicsQualityLabel = new Label { Text = LocalizationService.Tr("settings.graphics_quality") };
        RegisterFontScale(_graphicsQualityLabel, 14);
        body.AddChild(_graphicsQualityLabel);
        _graphicsQualityOption = new OptionButton { CustomMinimumSize = new Vector2(0.0f, 32.0f) };
        RegisterFontScale(_graphicsQualityOption, 14);
        PopulateGraphicsQualityOptions();
        _graphicsQualityOption.ItemSelected += index =>
        {
            if (_syncingSettings) return;
            GameSettings.GraphicsQuality =
                (GraphicsQualityPreset)_graphicsQualityOption.GetItemMetadata((int)index).AsInt32();
            GameSettings.Save();
            SettingsChanged?.Invoke();
        };
        body.AddChild(_graphicsQualityOption);
        _settingsFocusControls.Add(_graphicsQualityOption);

        // Anti-aliasing (spec 0037)
        _antiAliasingLabel = new Label { Text = LocalizationService.Tr("settings.anti_aliasing") };
        RegisterFontScale(_antiAliasingLabel, 14);
        body.AddChild(_antiAliasingLabel);
        _antiAliasingOption = new OptionButton { CustomMinimumSize = new Vector2(0.0f, 32.0f) };
        RegisterFontScale(_antiAliasingOption, 14);
        PopulateAntiAliasingOptions();
        _antiAliasingOption.ItemSelected += index =>
        {
            if (_syncingSettings) return;
            GameSettings.AntiAliasing =
                (GraphicsAntiAliasingSetting)_antiAliasingOption.GetItemMetadata((int)index).AsInt32();
            GameSettings.Save();
            SettingsChanged?.Invoke();
        };
        body.AddChild(_antiAliasingOption);
        _settingsFocusControls.Add(_antiAliasingOption);
        BuildAircraftVisibilitySetting(body);

        // Cockpit FOV control mode
        _cockpitFovModeLabel = new Label { Text = LocalizationService.Tr("settings.cockpit_fov_control") };
        RegisterFontScale(_cockpitFovModeLabel, 14);
        body.AddChild(_cockpitFovModeLabel);
        _cockpitFovModeOption = new OptionButton { CustomMinimumSize = new Vector2(0.0f, 32.0f) };
        RegisterFontScale(_cockpitFovModeOption, 14);
        PopulateCockpitFovModeOptions();
        _cockpitFovModeOption.ItemSelected += index =>
        {
            if (_syncingSettings) return;
            GameSettings.CockpitFovControlMode =
                (CockpitFovMode)_cockpitFovModeOption.GetItemMetadata((int)index).AsInt32();
            GameSettings.Save();
            SettingsChanged?.Invoke();
        };
        body.AddChild(_cockpitFovModeOption);
        _settingsFocusControls.Add(_cockpitFovModeOption);

        // Head tracking (OpenTrack UDP)
        _headTrackingEnabledCheck = new CheckBox
        {
            Text = LocalizationService.Tr("settings.head_tracking_enabled"),
            ButtonPressed = GameSettings.HeadTrackingEnabled,
        };
        RegisterFontScale(_headTrackingEnabledCheck, 14);
        _headTrackingEnabledCheck.Toggled += pressed =>
        {
            if (_syncingSettings) return;
            GameSettings.HeadTrackingEnabled = pressed;
            GameSettings.Save();
            SettingsChanged?.Invoke();
        };
        body.AddChild(_headTrackingEnabledCheck);
        _settingsFocusControls.Add(_headTrackingEnabledCheck);

        var headTrackPortRow = new HBoxContainer();
        headTrackPortRow.AddThemeConstantOverride("separation", 8);
        _headTrackingPortLabel = new Label
        {
            Text = LocalizationService.Tr("settings.head_tracking_port"),
            SizeFlagsHorizontal = Control.SizeFlags.ExpandFill,
            SizeFlagsVertical = Control.SizeFlags.ShrinkCenter,
        };
        RegisterFontScale(_headTrackingPortLabel, 14);
        headTrackPortRow.AddChild(_headTrackingPortLabel);
        _headTrackingPortSpin = new SpinBox
        {
            MinValue = OpenTrackUdpReceiver.MinPort,
            MaxValue = OpenTrackUdpReceiver.MaxPort,
            Step = 1,
            Rounded = true,
            Value = GameSettings.HeadTrackingUdpPort,
            CustomMinimumSize = new Vector2(96.0f, 32.0f),
        };
        _headTrackingPortSpin.ValueChanged += value =>
        {
            if (_syncingSettings) return;
            GameSettings.HeadTrackingUdpPort = OpenTrackUdpReceiver.ClampPort(Mathf.RoundToInt((float)value));
            GameSettings.Save();
            SettingsChanged?.Invoke();
        };
        headTrackPortRow.AddChild(_headTrackingPortSpin);
        body.AddChild(headTrackPortRow);
        _settingsFocusControls.Add(_headTrackingPortSpin);

        _headTracking6DofCheck = new CheckBox
        {
            Text = LocalizationService.Tr("settings.head_tracking_6dof"),
            ButtonPressed = GameSettings.HeadTrackingTranslationEnabled,
        };
        RegisterFontScale(_headTracking6DofCheck, 14);
        _headTracking6DofCheck.Toggled += pressed =>
        {
            if (_syncingSettings) return;
            GameSettings.HeadTrackingTranslationEnabled = pressed;
            GameSettings.Save();
            SettingsChanged?.Invoke();
        };
        body.AddChild(_headTracking6DofCheck);
        _settingsFocusControls.Add(_headTracking6DofCheck);

        _cockpitCameraShakeCheck = new CheckBox
        {
            Text = LocalizationService.Tr("settings.cockpit_camera_shake"),
            ButtonPressed = GameSettings.CockpitCameraShakeEnabled,
        };
        RegisterFontScale(_cockpitCameraShakeCheck, 14);
        _cockpitCameraShakeCheck.Toggled += pressed =>
        {
            if (_syncingSettings) return;
            GameSettings.CockpitCameraShakeEnabled = pressed;
            GameSettings.Save();
            SettingsChanged?.Invoke();
        };
        body.AddChild(_cockpitCameraShakeCheck);
        _settingsFocusControls.Add(_cockpitCameraShakeCheck);

        _armoredGlassRefractionCheck = new CheckBox
        {
            Text = LocalizationService.Tr("settings.armored_glass_refraction"),
            ButtonPressed = GameSettings.ArmoredGlassRefractionEnabled,
        };
        RegisterFontScale(_armoredGlassRefractionCheck, 14);
        _armoredGlassRefractionCheck.Toggled += pressed =>
        {
            if (_syncingSettings) return;
            GameSettings.ArmoredGlassRefractionEnabled = pressed;
            GameSettings.Save();
            SettingsChanged?.Invoke();
        };
        body.AddChild(_armoredGlassRefractionCheck);
        _settingsFocusControls.Add(_armoredGlassRefractionCheck);

        _autoLevelOnCrewStationCheck = new CheckBox
        {
            Text = LocalizationService.Tr("settings.auto_level_on_crew_station"),
            ButtonPressed = GameSettings.AutoLevelOnCrewStation,
        };
        RegisterFontScale(_autoLevelOnCrewStationCheck, 14);
        _autoLevelOnCrewStationCheck.Toggled += pressed =>
        {
            if (_syncingSettings) return;
            GameSettings.AutoLevelOnCrewStation = pressed;
            GameSettings.Save();
            SettingsChanged?.Invoke();
        };
        body.AddChild(_autoLevelOnCrewStationCheck);
        _settingsFocusControls.Add(_autoLevelOnCrewStationCheck);

        // HUD scale
        var hudScaleRow = new HBoxContainer();
        _hudScaleLabel = new Label
        {
            Text = LocalizationService.Tr("settings.hud_scale"),
            SizeFlagsHorizontal = Control.SizeFlags.ExpandFill,
        };
        RegisterFontScale(_hudScaleLabel, 14);
        hudScaleRow.AddChild(_hudScaleLabel);
        _hudScaleValueLabel = new Label { HorizontalAlignment = HorizontalAlignment.Right };
        RegisterFontScale(_hudScaleValueLabel, 13);
        hudScaleRow.AddChild(_hudScaleValueLabel);
        body.AddChild(hudScaleRow);

        _hudScaleSlider = new HSlider
        {
            MinValue = 0.8,
            MaxValue = 1.6,
            Step = 0.05,
            CustomMinimumSize = new Vector2(0.0f, 24.0f),
        };
        _hudScaleSlider.ValueChanged += value =>
        {
            if (_syncingSettings) return;
            GameSettings.HudScale = (float)value;
            _hudScaleValueLabel.Text = $"{Mathf.RoundToInt(GameSettings.HudScale * 100.0f)}%";
            GameSettings.Save();
            SettingsChanged?.Invoke();
        };
        body.AddChild(_hudScaleSlider);
        _settingsFocusControls.Add(_hudScaleSlider);

        // Color vision mode
        _colorVisionLabel = new Label { Text = LocalizationService.Tr("settings.color_vision_mode") };
        RegisterFontScale(_colorVisionLabel, 14);
        body.AddChild(_colorVisionLabel);
        _colorVisionOption = new OptionButton { CustomMinimumSize = new Vector2(0.0f, 32.0f) };
        RegisterFontScale(_colorVisionOption, 14);
        PopulateColorVisionOptions();
        _colorVisionOption.ItemSelected += index =>
        {
            if (_syncingSettings) return;
            GameSettings.ColorVision = (ColorVisionMode)_colorVisionOption.GetItemMetadata((int)index).AsInt32();
            GameSettings.Save();
            ApplyAccessibilityTheme();
            SettingsChanged?.Invoke();
        };
        body.AddChild(_colorVisionOption);
        _settingsFocusControls.Add(_colorVisionOption);

        _highContrastCheck = new CheckButton { Text = LocalizationService.Tr("settings.hud_high_contrast") };
        RegisterFontScale(_highContrastCheck, 14);
        _highContrastCheck.Toggled += pressed =>
        {
            if (_syncingSettings) return;
            GameSettings.HudHighContrast = pressed;
            GameSettings.Save();
            ApplyAccessibilityTheme();
            SettingsChanged?.Invoke();
        };
        body.AddChild(_highContrastCheck);
        _settingsFocusControls.Add(_highContrastCheck);

        _visualCaptionsCheck = new CheckButton { Text = LocalizationService.Tr("settings.visual_captions") };
        RegisterFontScale(_visualCaptionsCheck, 14);
        _visualCaptionsCheck.Toggled += pressed =>
        {
            if (_syncingSettings) return;
            GameSettings.VisualCaptionsEnabled = pressed;
            GameSettings.Save();
            SettingsChanged?.Invoke();
        };
        body.AddChild(_visualCaptionsCheck);
        _settingsFocusControls.Add(_visualCaptionsCheck);

        var textScaleRow = new HBoxContainer();
        _textScaleLabel = new Label
        {
            Text = LocalizationService.Tr("settings.ui_text_scale"),
            SizeFlagsHorizontal = Control.SizeFlags.ExpandFill,
        };
        RegisterFontScale(_textScaleLabel, 14);
        textScaleRow.AddChild(_textScaleLabel);
        _uiTextScaleValueLabel = new Label { HorizontalAlignment = HorizontalAlignment.Right };
        RegisterFontScale(_uiTextScaleValueLabel, 13);
        textScaleRow.AddChild(_uiTextScaleValueLabel);
        body.AddChild(textScaleRow);

        _uiTextScaleSlider = new HSlider
        {
            MinValue = AccessibilityModel.MinUiTextScale,
            MaxValue = AccessibilityModel.MaxUiTextScale,
            Step = 0.05,
            CustomMinimumSize = new Vector2(0.0f, 24.0f),
        };
        _uiTextScaleSlider.ValueChanged += value =>
        {
            if (_syncingSettings) return;
            GameSettings.UiTextScale = (float)AccessibilityModel.ClampUiTextScale(value);
            _uiTextScaleValueLabel.Text = $"{Mathf.RoundToInt(GameSettings.UiTextScale * 100.0f)}%";
            GameSettings.Save();
            ApplyAccessibilityTheme();
            SettingsChanged?.Invoke();
        };
        body.AddChild(_uiTextScaleSlider);
        _settingsFocusControls.Add(_uiTextScaleSlider);

        _radioLanguageLabel = new Label { Text = LocalizationService.Tr("settings.radio_language") };
        RegisterFontScale(_radioLanguageLabel, 14);
        body.AddChild(_radioLanguageLabel);
        _radioLanguageOption = new OptionButton { CustomMinimumSize = new Vector2(0.0f, 32.0f) };
        RegisterFontScale(_radioLanguageOption, 14);
        PopulateRadioLanguageOptions();
        _radioLanguageOption.ItemSelected += index =>
        {
            if (_syncingSettings) return;
            string code = _radioLanguageOption.GetItemMetadata((int)index).AsString();
            GameSettings.RadioLanguage = RadioCommsLanguageResolver.NormalizeSetting(code);
            GameSettings.Save();
            LocalizationService.SetRadioLanguage(GameSettings.RadioLanguage);
            SettingsChanged?.Invoke();
        };
        body.AddChild(_radioLanguageOption);
        _settingsFocusControls.Add(_radioLanguageOption);

        _diagHeaderLabel = new Label { Text = LocalizationService.Tr("settings.diagnostics_section") };
        RegisterFontScale(_diagHeaderLabel, 12);
        _diagHeaderLabel.AddThemeColorOverride("font_color", new Color(0.65f, 0.78f, 0.72f));
        body.AddChild(_diagHeaderLabel);

        _crashReportingCheck = new CheckButton { Text = LocalizationService.Tr("settings.crash_reporting") };
        RegisterFontScale(_crashReportingCheck, 14);
        _crashReportingCheck.Toggled += pressed =>
        {
            if (_syncingSettings) return;
            GameSettings.CrashReportingEnabled = pressed;
            GameSettings.Save();
            SettingsChanged?.Invoke();
        };
        body.AddChild(_crashReportingCheck);
        _settingsFocusControls.Add(_crashReportingCheck);

        _autoUpdateCheck = new CheckButton { Text = LocalizationService.Tr("settings.auto_update_check") };
        RegisterFontScale(_autoUpdateCheck, 14);
        _autoUpdateCheck.Toggled += pressed =>
        {
            if (_syncingSettings) return;
            GameSettings.AutoUpdateCheckEnabled = pressed;
            GameSettings.Save();
            SettingsChanged?.Invoke();
        };
        body.AddChild(_autoUpdateCheck);
        _settingsFocusControls.Add(_autoUpdateCheck);

        _exportDiagnosticButton = new Button
        {
            Text = LocalizationService.Tr("settings.export_diagnostic_bundle"),
            CustomMinimumSize = new Vector2(0.0f, 34.0f),
        };
        RegisterFontScale(_exportDiagnosticButton, 14);
        _exportDiagnosticButton.Pressed += OnExportDiagnosticBundlePressed;
        body.AddChild(_exportDiagnosticButton);
        _settingsFocusControls.Add(_exportDiagnosticButton);

        _diagnosticStatusLabel = new Label
        {
            AutowrapMode = TextServer.AutowrapMode.WordSmart,
        };
        RegisterFontScale(_diagnosticStatusLabel, 12);
        body.AddChild(_diagnosticStatusLabel);

        _settingsBackButton = new Button
        {
            Text = LocalizationService.Tr("menu.back"),
            CustomMinimumSize = new Vector2(0.0f, 36.0f),
        };
        RegisterFontScale(_settingsBackButton, 16);
        _settingsBackButton.Pressed += CloseSettings;
        outer.AddChild(_settingsBackButton);
        _settingsFocusControls.Add(_settingsBackButton);

        UiAccessibility.WireVerticalChain(_settingsFocusControls, wrap: true);
    }

    private void BuildLanguageBar()
    {
        _languageBarPanel = new PanelContainer
        {
            AnchorLeft = 1.0f,
            AnchorTop = 0.0f,
            AnchorRight = 1.0f,
            AnchorBottom = 0.0f,
            GrowHorizontal = Control.GrowDirection.Begin,
            OffsetLeft = -270.0f,
            OffsetTop = 10.0f,
            OffsetRight = -16.0f,
            OffsetBottom = 44.0f,
        };
        _root.AddChild(_languageBarPanel);

        var row = new HBoxContainer();
        row.AddThemeConstantOverride("separation", 8);
        _languageBarPanel.AddChild(row);

        _languageLabel = new Label
        {
            Text = LocalizationService.Tr("settings.language"),
            SizeFlagsVertical = Control.SizeFlags.ShrinkCenter,
        };
        RegisterFontScale(_languageLabel, 13);
        row.AddChild(_languageLabel);

        _languageOption = new OptionButton
        {
            CustomMinimumSize = new Vector2(168.0f, 26.0f),
            FocusMode = Control.FocusModeEnum.All,
        };
        RegisterFontScale(_languageOption, 13);
        PopulateLanguageOptions();
        _languageOption.ItemSelected += index =>
        {
            if (_syncingSettings) return;
            string code = _languageOption.GetItemMetadata((int)index).AsString();
            GameSettings.Language = LocalizationCatalog.NormalizeOrDefault(code);
            GameSettings.Save();
            LocalizationService.SetLanguage(GameSettings.Language);
            SettingsChanged?.Invoke();
        };
        row.AddChild(_languageOption);
    }

    private void RegisterFontScale(Control control, int baseFontSize)
    {
        _scaledFontControls.Add((control, baseFontSize));
    }

    public void ApplyAccessibilityTheme()
    {
        if (_root is null)
        {
            return;
        }

        AccessibilityPalette palette = GameSettings.CurrentPalette;
        _root.Theme = UiAccessibility.BuildMenuTheme(
            GameSettings.ColorVision, GameSettings.UiTextScale, GameSettings.HudHighContrast);

        StyleBoxFlat panelStyle = UiAccessibility.CreatePanelStyle(palette, GameSettings.HudHighContrast, 24.0f, 20.0f);
        _mainPanel.AddThemeStyleboxOverride("panel", panelStyle);
        _confirmPanel.AddThemeStyleboxOverride("panel",
            UiAccessibility.CreatePanelStyle(palette, GameSettings.HudHighContrast, 20.0f, 18.0f));
        _settingsPanel.AddThemeStyleboxOverride("panel", panelStyle);
        _languageBarPanel.AddThemeStyleboxOverride(
            "panel",
            UiAccessibility.CreatePanelStyle(palette, GameSettings.HudHighContrast, 12.0f, 5.0f));

        Color textPrimary = GameSettings.HudHighContrast
            ? new Color(0.98f, 0.99f, 0.98f)
            : UiAccessibility.ToColor(palette.TextPrimary);
        Color textMuted = UiAccessibility.ToColor(palette.TextMuted);

        _titleLabel.AddThemeColorOverride("font_color", textPrimary);
        _subtitleLabel.AddThemeColorOverride("font_color", textMuted);
        _settingsTitleLabel.AddThemeColorOverride("font_color", textPrimary);
        _languageLabel.AddThemeColorOverride("font_color", textMuted);
        _confirmHeading.AddThemeColorOverride("font_color", textPrimary);
        _confirmationText.AddThemeColorOverride("font_color", textPrimary);
        ApplyAdminPanelAccessibilityTheme(palette, panelStyle, textPrimary, textMuted);

        for (int i = 0; i < _scaledFontControls.Count; i++)
        {
            (Control ctrl, int baseSize) = _scaledFontControls[i];
            ctrl.AddThemeFontSizeOverride("font_size", UiAccessibility.ScaledFontSize(baseSize, GameSettings.UiTextScale));
        }
    }

    public void Open()
    {
        if (IsOpen)
        {
            return;
        }

        ApplyAccessibilityTheme();
        _syncingSettings = true;
        try
        {
            SelectLanguageOption(LocalizationService.CurrentLanguage);
        }
        finally
        {
            _syncingSettings = false;
        }
        _pendingAction = null;
        _confirmation.Visible = false;
        _settingsOverlay.Visible = false;
        HideAdminPanelOnMenuTransition();
        _mainPanel.Visible = true;
        _buttons.Visible = true;
        _root.Visible = true;
        Opened?.Invoke();
        _continueButton.CallDeferred(Control.MethodName.GrabFocus);
    }

    public void Close()
    {
        _pendingAction = null;
        _confirmation.Visible = false;
        _settingsOverlay.Visible = false;
        HideAdminPanelOnMenuTransition();
        _mainPanel.Visible = true;
        _buttons.Visible = true;
        _root.Visible = false;
    }

    private void OpenSettings()
    {
        SyncSettingsControls();
        _mainPanel.Visible = false;
        _settingsOverlay.Visible = true;
        _volumeSlider.CallDeferred(Control.MethodName.GrabFocus);
    }

    private void CloseSettings()
    {
        _settingsOverlay.Visible = false;
        _mainPanel.Visible = true;
        _settingsButton.CallDeferred(Control.MethodName.GrabFocus);
    }

    private void SyncSettingsControls()
    {
        _syncingSettings = true;
        try
        {
            _volumeSlider.Value = GameSettings.MasterVolume;
            _volumeValueLabel.Text = $"{Mathf.RoundToInt(GameSettings.MasterVolume * 100.0f)}%";
            _fullscreenCheck.ButtonPressed = GameSettings.Fullscreen;
            _vsyncOption.Selected = (int)GameSettings.VsyncMode;
            _frameRateCapOption.Selected = (int)GameSettings.FrameRateCap;
            _graphicsQualityOption.Selected = (int)GameSettings.GraphicsQuality;
            _antiAliasingOption.Selected = (int)GameSettings.AntiAliasing;
            SyncAircraftVisibilityOption();
            _cockpitFovModeOption.Selected = (int)GameSettings.CockpitFovControlMode;
            _headTrackingEnabledCheck.ButtonPressed = GameSettings.HeadTrackingEnabled;
            _headTrackingPortSpin.Value = GameSettings.HeadTrackingUdpPort;
            _headTracking6DofCheck.ButtonPressed = GameSettings.HeadTrackingTranslationEnabled;
            _cockpitCameraShakeCheck.ButtonPressed = GameSettings.CockpitCameraShakeEnabled;
            _armoredGlassRefractionCheck.ButtonPressed = GameSettings.ArmoredGlassRefractionEnabled;
            _autoLevelOnCrewStationCheck.Text = LocalizationService.Tr("settings.auto_level_on_crew_station");
            _autoLevelOnCrewStationCheck.ButtonPressed = GameSettings.AutoLevelOnCrewStation;
            _hudScaleSlider.Value = GameSettings.HudScale;
            _hudScaleValueLabel.Text = $"{Mathf.RoundToInt(GameSettings.HudScale * 100.0f)}%";
            _colorVisionOption.Selected = (int)GameSettings.ColorVision;
            _highContrastCheck.ButtonPressed = GameSettings.HudHighContrast;
            _visualCaptionsCheck.ButtonPressed = GameSettings.VisualCaptionsEnabled;
            _uiTextScaleSlider.Value = GameSettings.UiTextScale;
            _uiTextScaleValueLabel.Text = $"{Mathf.RoundToInt(GameSettings.UiTextScale * 100.0f)}%";
            SelectLanguageOption(LocalizationService.CurrentLanguage);
            SelectRadioLanguageOption(GameSettings.RadioLanguage);
            _crashReportingCheck.ButtonPressed = GameSettings.CrashReportingEnabled;
            _autoUpdateCheck.ButtonPressed = GameSettings.AutoUpdateCheckEnabled;
            _diagnosticStatusLabel.Text = "";
        }
        finally
        {
            _syncingSettings = false;
        }
    }

    private void OnExportDiagnosticBundlePressed()
    {
        DiagnosticExportResult result = CrashReporterService.ExportDiagnosticBundle(
            reason: "pause_menu_export",
            mode: _kind == MenuKind.SinglePlayer ? "singleplayer" : "multiplayer");
        _diagnosticStatusLabel.Text = result.Ok
            ? LocalizationService.Tr("settings.diagnostic_exported", System.IO.Path.GetFileName(result.JsonPath))
            : LocalizationService.Tr("settings.diagnostic_export_failed");
    }

    private void ContinueFlight()
    {
        Close();
        Continued?.Invoke();
    }

    public void Continue()
    {
        if (IsOpen && !_confirmation.Visible && !_settingsOverlay.Visible && !IsAdminPanelVisible)
        {
            ContinueFlight();
        }
    }

    public void ShowConfirmationForScreenshot()
    {
        if (IsOpen)
        {
            Confirm(
                _kind == MenuKind.SinglePlayer
                    ? LocalizationService.Tr("pause.confirm_restart")
                    : LocalizationService.Tr("pause.confirm_leave_server"),
                () => { });
        }
    }

    /// <summary>Review capture (<c>--menu-shot</c> with <c>--menu-settings</c>): the settings overlay.</summary>
    public void ShowSettingsForScreenshot()
    {
        if (IsOpen)
        {
            OpenSettings();
        }
    }

    private void Confirm(string message, Action action)
    {
        _pendingAction = action;
        _confirmationText.Text = message;
        _mainPanel.Visible = false;
        _confirmation.Visible = true;
        _confirmYesButton.GrabFocus();
    }

    private void ConfirmAction()
    {
        Action? action = _pendingAction;
        Close();
        action?.Invoke();
    }

    private void CancelConfirmation()
    {
        _pendingAction = null;
        _confirmation.Visible = false;
        _mainPanel.Visible = true;
        _continueButton.GrabFocus();
    }

    public override void _Input(InputEvent @event)
    {
        if (UiInputSanitizer.ShouldConsumeUiEvent(
                @event, uiActive: IsOpen, awaitingHotasAxisBind: false))
        {
            GetViewport().SetInputAsHandled();
        }
    }

    public override void _UnhandledInput(InputEvent @event)
    {
        if (!IsOpen)
        {
            return;
        }

        bool back = @event is InputEventKey key && key.Pressed && !key.Echo
            && (key.Keycode == Key.Escape || key.PhysicalKeycode == Key.Escape);
        back |= @event is InputEventJoypadButton joypad && joypad.Pressed
            && Input.IsJoyKnown(joypad.Device)
            && (joypad.ButtonIndex == JoyButton.Start || joypad.ButtonIndex == JoyButton.Back);
        if (!back)
        {
            return;
        }

        if (_confirmation.Visible)
        {
            CancelConfirmation();
        }
        else if (_settingsOverlay.Visible)
        {
            CloseSettings();
        }
        else if (IsAdminPanelVisible)
        {
            CloseAdminPanel();
        }
        else
        {
            ContinueFlight();
        }

        GetViewport().SetInputAsHandled();
    }
}
