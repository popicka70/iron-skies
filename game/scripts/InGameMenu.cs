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

    private Control _root = null!;
    private PanelContainer _mainPanel = null!;
    private Control _buttons = null!;
    private Control _confirmation = null!;
    private PanelContainer _confirmPanel = null!;
    private Control _settingsOverlay = null!;
    private PanelContainer _settingsPanel = null!;
    private Button _continueButton = null!;
    private Button? _sortieDebriefButton;
    private Button? _restartButton;
    private Button? _changeFlightButton;
    private Button? _mapEditorButton;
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
    private HSlider _hudScaleSlider = null!;
    private OptionButton _colorVisionOption = null!;
    private CheckButton _highContrastCheck = null!;
    private CheckButton _visualCaptionsCheck = null!;
    private HSlider _uiTextScaleSlider = null!;
    private OptionButton _languageOption = null!;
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

        UiAccessibility.WireVerticalChain(_mainMenuFocusControls, wrap: true);

        BuildConfirmation();
        BuildSettingsPanel();
        LocalizationService.LanguageChanged += OnLanguageChanged;
        ApplyAccessibilityTheme();
    }

    public override void _ExitTree()
    {
        LocalizationService.LanguageChanged -= OnLanguageChanged;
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
        var qualityLabel = new Label { Text = "Graphics quality" };
        RegisterFontScale(qualityLabel, 14);
        body.AddChild(qualityLabel);
        _graphicsQualityOption = new OptionButton { CustomMinimumSize = new Vector2(0.0f, 32.0f) };
        RegisterFontScale(_graphicsQualityOption, 14);
        foreach (GraphicsQualityPreset preset in Enum.GetValues<GraphicsQualityPreset>())
        {
            int idx = _graphicsQualityOption.ItemCount;
            _graphicsQualityOption.AddItem(GraphicsQualityModel.DisplayName(preset));
            _graphicsQualityOption.SetItemMetadata(idx, (int)preset);
        }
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

        _languageLabel = new Label { Text = LocalizationService.Tr("settings.language") };
        RegisterFontScale(_languageLabel, 14);
        body.AddChild(_languageLabel);
        _languageOption = new OptionButton { CustomMinimumSize = new Vector2(0.0f, 32.0f) };
        RegisterFontScale(_languageOption, 14);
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
        body.AddChild(_languageOption);
        _settingsFocusControls.Add(_languageOption);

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

        Color textPrimary = GameSettings.HudHighContrast
            ? new Color(0.98f, 0.99f, 0.98f)
            : UiAccessibility.ToColor(palette.TextPrimary);
        Color textMuted = UiAccessibility.ToColor(palette.TextMuted);

        _titleLabel.AddThemeColorOverride("font_color", textPrimary);
        _subtitleLabel.AddThemeColorOverride("font_color", textMuted);
        _settingsTitleLabel.AddThemeColorOverride("font_color", textPrimary);
        _confirmHeading.AddThemeColorOverride("font_color", textPrimary);
        _confirmationText.AddThemeColorOverride("font_color", textPrimary);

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
        _pendingAction = null;
        _confirmation.Visible = false;
        _settingsOverlay.Visible = false;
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
            _hudScaleSlider.Value = GameSettings.HudScale;
            _hudScaleValueLabel.Text = $"{Mathf.RoundToInt(GameSettings.HudScale * 100.0f)}%";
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

    private void PopulateVsyncOptions()
    {
        bool wasSyncing = _syncingSettings;
        _syncingSettings = true;
        _vsyncOption.Clear();
        foreach (DisplayVsyncMode mode in DisplayPacingModel.VsyncModes)
        {
            int idx = _vsyncOption.ItemCount;
            _vsyncOption.AddItem(LocalizationService.Tr(
                "settings.vsync." + DisplayPacingModel.ToConfigString(mode)));
            _vsyncOption.SetItemMetadata(idx, (int)mode);
        }
        _vsyncOption.Selected = (int)GameSettings.VsyncMode;
        _syncingSettings = wasSyncing;
    }

    private void PopulateFrameRateCapOptions()
    {
        bool wasSyncing = _syncingSettings;
        _syncingSettings = true;
        _frameRateCapOption.Clear();
        foreach (FrameRateCapSetting cap in DisplayPacingModel.FrameRateCaps)
        {
            int idx = _frameRateCapOption.ItemCount;
            _frameRateCapOption.AddItem(LocalizationService.Tr(
                "settings.frame_rate_cap." + DisplayPacingModel.ToConfigString(cap)));
            _frameRateCapOption.SetItemMetadata(idx, (int)cap);
        }
        _frameRateCapOption.Selected = (int)GameSettings.FrameRateCap;
        _syncingSettings = wasSyncing;
    }

    private void PopulateAntiAliasingOptions()
    {
        bool wasSyncing = _syncingSettings;
        _syncingSettings = true;
        _antiAliasingOption.Clear();
        foreach (GraphicsAntiAliasingSetting setting in GraphicsQualityModel.AntiAliasingSettings)
        {
            int idx = _antiAliasingOption.ItemCount;
            _antiAliasingOption.AddItem(LocalizationService.Tr(
                "settings.anti_aliasing." + GraphicsQualityModel.ToConfigString(setting)));
            _antiAliasingOption.SetItemMetadata(idx, (int)setting);
        }
        _antiAliasingOption.Selected = (int)GameSettings.AntiAliasing;
        _syncingSettings = wasSyncing;
    }

    private void PopulateCockpitFovModeOptions()
    {
        if (_cockpitFovModeOption is null)
        {
            return;
        }

        _cockpitFovModeOption.Clear();
        _cockpitFovModeOption.AddItem(LocalizationService.Tr("settings.cockpit_fov_presets"));
        _cockpitFovModeOption.SetItemMetadata(0, (int)CockpitFovMode.Presets);
        _cockpitFovModeOption.AddItem(LocalizationService.Tr("settings.cockpit_fov_axis"));
        _cockpitFovModeOption.SetItemMetadata(1, (int)CockpitFovMode.JoystickAxis);
        _cockpitFovModeOption.Selected = (int)GameSettings.CockpitFovControlMode;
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
        if (_root is null)
        {
            return;
        }

        _syncingSettings = true;
        try
        {
            _titleLabel.Text = _kind == MenuKind.SinglePlayer
                ? LocalizationService.Tr("pause.title_single")
                : LocalizationService.Tr("pause.title_multiplayer");
            _subtitleLabel.Text = _kind == MenuKind.SinglePlayer
                ? LocalizationService.Tr("pause.subtitle_single")
                : LocalizationService.Tr("pause.subtitle_multiplayer");
            _continueButton.Text = LocalizationService.Tr("pause.continue");
            if (_sortieDebriefButton is not null)
            {
                _sortieDebriefButton.Text = LocalizationService.Tr("pause.sortie_debrief");
            }
            if (_restartButton is not null)
            {
                _restartButton.Text = LocalizationService.Tr("pause.restart_mission");
            }
            if (_changeFlightButton is not null)
            {
                _changeFlightButton.Text = LocalizationService.Tr("pause.change_mission");
            }
            if (_mapEditorButton is not null)
            {
                _mapEditorButton.Text = LocalizationService.Tr("pause.map_editor");
            }
            if (_leaveServerButton is not null)
            {
                _leaveServerButton.Text = LocalizationService.Tr("pause.leave_server");
            }

            _settingsButton.Text = LocalizationService.Tr("pause.settings");
            _mainMenuButton.Text = LocalizationService.Tr("pause.main_menu");
            _exitGameButton.Text = LocalizationService.Tr("pause.exit_game");

            _confirmHeading.Text = LocalizationService.Tr("pause.confirm_heading");
            _confirmYesButton.Text = LocalizationService.Tr("pause.yes");
            _confirmNoButton.Text = LocalizationService.Tr("pause.no");

            _settingsTitleLabel.Text = LocalizationService.Tr("settings.pause_title");
            _volLabel.Text = LocalizationService.Tr("settings.master_volume");
            _fullscreenCheck.Text = LocalizationService.Tr("settings.fullscreen");
            _cockpitFovModeLabel.Text = LocalizationService.Tr("settings.cockpit_fov_control");
            PopulateCockpitFovModeOptions();
            _antiAliasingLabel.Text = LocalizationService.Tr("settings.anti_aliasing");
            PopulateAntiAliasingOptions();
            RefreshAircraftVisibilityLocalization();
            _vsyncLabel.Text = LocalizationService.Tr("settings.vsync");
            PopulateVsyncOptions();
            _frameRateCapLabel.Text = LocalizationService.Tr("settings.frame_rate_cap");
            PopulateFrameRateCapOptions();
            _headTrackingEnabledCheck.Text = LocalizationService.Tr("settings.head_tracking_enabled");
            _headTrackingPortLabel.Text = LocalizationService.Tr("settings.head_tracking_port");
            _headTracking6DofCheck.Text = LocalizationService.Tr("settings.head_tracking_6dof");
            _cockpitCameraShakeCheck.Text = LocalizationService.Tr("settings.cockpit_camera_shake");
            _armoredGlassRefractionCheck.Text = LocalizationService.Tr("settings.armored_glass_refraction");
            _hudScaleLabel.Text = LocalizationService.Tr("settings.hud_scale");
            _colorVisionLabel.Text = LocalizationService.Tr("settings.color_vision_mode");
            PopulateColorVisionOptions();
            _highContrastCheck.Text = LocalizationService.Tr("settings.hud_high_contrast");
            _visualCaptionsCheck.Text = LocalizationService.Tr("settings.visual_captions");
            _textScaleLabel.Text = LocalizationService.Tr("settings.ui_text_scale");
            _languageLabel.Text = LocalizationService.Tr("settings.language");
            SelectLanguageOption(LocalizationService.CurrentLanguage);
            _diagHeaderLabel.Text = LocalizationService.Tr("settings.diagnostics_section");
            _crashReportingCheck.Text = LocalizationService.Tr("settings.crash_reporting");
            _autoUpdateCheck.Text = LocalizationService.Tr("settings.auto_update_check");
            _exportDiagnosticButton.Text = LocalizationService.Tr("settings.export_diagnostic_bundle");
            _settingsBackButton.Text = LocalizationService.Tr("menu.back");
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
        if (IsOpen && !_confirmation.Visible && !_settingsOverlay.Visible)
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
        else
        {
            ContinueFlight();
        }

        GetViewport().SetInputAsHandled();
    }
}
