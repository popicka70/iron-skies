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
    private CheckBox _autoLevelOnCrewStationCheck = null!;

    private void OnAutoLevelSettingLanguageChanged()
    {
        if (_autoLevelOnCrewStationCheck is not null)
        {
            _autoLevelOnCrewStationCheck.Text = LocalizationService.Tr("settings.auto_level_on_crew_station");
        }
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

        BuildSettingsSlidersAndDisplaySection(content);
        BuildSettingsQualityAndHeadTrackingSection(content);
        BuildSettingsAircraftAndTheatreSection(content);
        BuildSettingsAccessibilityAndLanguageSection(content);
        BuildSettingsDiagnosticsAndBindingsSection(content);

        _settingsBackButton = new Button
        {
            Text = LocalizationService.Tr("menu.back"),
            CustomMinimumSize = new Vector2(0.0f, 38.0f),
        };
        RegisterFontScale(_settingsBackButton, 16);
        _settingsBackButton.Pressed += Back;
        outer.AddChild(_settingsBackButton);

        WireSettingsFocusChain();
    }

    private static VBoxContainer MakeSettingsColumn(HBoxContainer row)
    {
        var col = new VBoxContainer { SizeFlagsHorizontal = SizeFlags.ExpandFill };
        col.AddThemeConstantOverride("separation", 3);
        row.AddChild(col);
        return col;
    }

    private void BuildSettingsSlidersAndDisplaySection(VBoxContainer content)
    {

        // Row 1: Master volume | HUD scale
        var slidersRow = new HBoxContainer();
        slidersRow.AddThemeConstantOverride("separation", 16);
        content.AddChild(slidersRow);

        var volCol = MakeSettingsColumn(slidersRow);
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

        var hudCol = MakeSettingsColumn(slidersRow);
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
    }

    private void BuildSettingsQualityAndHeadTrackingSection(VBoxContainer content)
    {

        // Row 2b: Graphics quality | Anti-aliasing | Cockpit FOV control mode
        var qualityFovRow = new HBoxContainer();
        qualityFovRow.AddThemeConstantOverride("separation", 16);
        content.AddChild(qualityFovRow);

        var qualityCol = MakeSettingsColumn(qualityFovRow);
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

        var antiAliasingCol = MakeSettingsColumn(qualityFovRow);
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

        var fovCol = MakeSettingsColumn(qualityFovRow);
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

        var vsyncCol = MakeSettingsColumn(pacingRow);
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

        var frameRateCapCol = MakeSettingsColumn(pacingRow);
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

        var visibilityCol = MakeSettingsColumn(pacingRow);
        _settingsAircraftVisibilityLabel = new Label { Text = LocalizationService.Tr("settings.aircraft_visibility") };
        RegisterFontScale(_settingsAircraftVisibilityLabel, 13);
        visibilityCol.AddChild(_settingsAircraftVisibilityLabel);
        _aircraftVisibilityOption = new OptionButton { CustomMinimumSize = new Vector2(0.0f, 30.0f) };
        RegisterFontScale(_aircraftVisibilityOption, 14);
        PopulateAircraftVisibilityOptions();
        _aircraftVisibilityOption.ItemSelected += index =>
        {
            if (_syncingSettings) return;
            GameSettings.AircraftVisibility =
                (AircraftVisibilityMode)_aircraftVisibilityOption.GetItemMetadata((int)index).AsInt32();
            GameSettings.Save();
        };
        visibilityCol.AddChild(_aircraftVisibilityOption);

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

        _icingCheck = new CheckBox
        {
            Text = LocalizationService.Tr("settings.icing"),
            ButtonPressed = GameSettings.IcingEnabled,
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
        };
        RegisterFontScale(_icingCheck, 14);
        _icingCheck.Toggled += pressed =>
        {
            if (_syncingSettings) return;
            GameSettings.IcingEnabled = pressed;
            GameSettings.Save();
        };
        headTrackOptionsRow.AddChild(_icingCheck);

        _reduceFlashesCheck = new CheckBox
        {
            Text = LocalizationService.Tr("settings.reduce_flashes"),
            ButtonPressed = GameSettings.ReduceFlashes,
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
        };
        RegisterFontScale(_reduceFlashesCheck, 14);
        _reduceFlashesCheck.Toggled += pressed =>
        {
            if (_syncingSettings) return;
            GameSettings.ReduceFlashes = pressed;
            GameSettings.Save();
        };
        headTrackOptionsRow.AddChild(_reduceFlashesCheck);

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

        // Row 2e: Crew-station auto-level autopilot handoff (ADR-0046 / spec 0095)
        var crewAssistRow = new HBoxContainer();
        crewAssistRow.AddThemeConstantOverride("separation", 16);
        content.AddChild(crewAssistRow);

        _autoLevelOnCrewStationCheck = new CheckBox
        {
            Text = LocalizationService.Tr("settings.auto_level_on_crew_station"),
            ButtonPressed = GameSettings.AutoLevelOnCrewStation,
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
        };
        RegisterFontScale(_autoLevelOnCrewStationCheck, 14);
        _autoLevelOnCrewStationCheck.Toggled += pressed =>
        {
            if (_syncingSettings) return;
            GameSettings.AutoLevelOnCrewStation = pressed;
            GameSettings.Save();
        };
        LocalizationService.LanguageChanged += OnAutoLevelSettingLanguageChanged;
        _autoLevelOnCrewStationCheck.TreeExiting += () =>
            LocalizationService.LanguageChanged -= OnAutoLevelSettingLanguageChanged;
        crewAssistRow.AddChild(_autoLevelOnCrewStationCheck);
    }

    private void BuildSettingsAircraftAndTheatreSection(VBoxContainer content)
    {

        // Row 3: Player aircraft | Loadout
        var aircraftRow = new HBoxContainer();
        aircraftRow.AddThemeConstantOverride("separation", 16);
        content.AddChild(aircraftRow);

        var acCol = MakeSettingsColumn(aircraftRow);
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

        var loadoutCol = MakeSettingsColumn(aircraftRow);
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
    }

    private void BuildSettingsAccessibilityAndLanguageSection(VBoxContainer content)
    {

        // Section: ACCESSIBILITY
        _settingsAccessHeader = new Label { Text = LocalizationService.Tr("settings.accessibility_section") };
        RegisterFontScale(_settingsAccessHeader, 12);
        _settingsAccessHeader.AddThemeColorOverride("font_color", new Color(0.65f, 0.78f, 0.72f));
        content.AddChild(_settingsAccessHeader);

        // Row 5: Color vision mode | UI text scale
        var accessRow1 = new HBoxContainer();
        accessRow1.AddThemeConstantOverride("separation", 16);
        content.AddChild(accessRow1);

        var cvCol = MakeSettingsColumn(accessRow1);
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

        var tsCol = MakeSettingsColumn(accessRow1);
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

        // Row 7b: Radio / ATC language
        var radioLanguageRow = new HBoxContainer();
        radioLanguageRow.AddThemeConstantOverride("separation", 16);
        content.AddChild(radioLanguageRow);

        _settingsRadioLanguageLabel = new Label
        {
            Text = LocalizationService.Tr("settings.radio_language"),
            SizeFlagsVertical = SizeFlags.ShrinkCenter,
            CustomMinimumSize = new Vector2(120.0f, 0.0f),
        };
        RegisterFontScale(_settingsRadioLanguageLabel, 13);
        radioLanguageRow.AddChild(_settingsRadioLanguageLabel);

        _radioLanguageOption = new OptionButton
        {
            CustomMinimumSize = new Vector2(0.0f, 30.0f),
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
        };
        RegisterFontScale(_radioLanguageOption, 14);
        PopulateRadioLanguageOptions();
        _radioLanguageOption.ItemSelected += index =>
        {
            if (_syncingSettings) return;
            string code = _radioLanguageOption.GetItemMetadata((int)index).AsString();
            GameSettings.RadioLanguage = RadioCommsLanguageResolver.NormalizeSetting(code);
            GameSettings.Save();
            LocalizationService.SetRadioLanguage(GameSettings.RadioLanguage);
        };
        radioLanguageRow.AddChild(_radioLanguageOption);

        // Row 7c: Living world traffic density (ADR-0036 / Spec 0068)
        var trafficRow = new HBoxContainer();
        trafficRow.AddThemeConstantOverride("separation", 16);
        content.AddChild(trafficRow);

        _settingsTrafficDensityLabel = new Label
        {
            Text = LocalizationService.Tr("settings.traffic_density"),
            SizeFlagsVertical = SizeFlags.ShrinkCenter,
            CustomMinimumSize = new Vector2(120.0f, 0.0f),
        };
        RegisterFontScale(_settingsTrafficDensityLabel, 13);
        trafficRow.AddChild(_settingsTrafficDensityLabel);

        _trafficDensityOption = new OptionButton
        {
            CustomMinimumSize = new Vector2(0.0f, 30.0f),
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
        };
        RegisterFontScale(_trafficDensityOption, 14);
        PopulateTrafficDensityOptions();
        _trafficDensityOption.ItemSelected += index =>
        {
            if (_syncingSettings) return;
            GameSettings.TrafficDensity =
                (TrafficDensityPreset)_trafficDensityOption.GetItemMetadata((int)index).AsInt32();
            GameSettings.Save();
        };
        trafficRow.AddChild(_trafficDensityOption);
    }

    private void BuildSettingsDiagnosticsAndBindingsSection(VBoxContainer content)
    {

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
    }

    private void WireSettingsFocusChain()
    {

        // Wire 2D focus navigation across SettingsMenu
        UiAccessibility.WireHorizontalChain(new Control[] { _volumeSlider, _hudScaleSlider });
        UiAccessibility.WireHorizontalChain(new Control[] { _fullscreenCheck, _invertPitchCheck });
        UiAccessibility.WireHorizontalChain(new Control[] { _graphicsQualityOption, _antiAliasingOption, _cockpitFovModeOption });
        UiAccessibility.WireHorizontalChain(new Control[] { _vsyncOption, _frameRateCapOption, _aircraftVisibilityOption });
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
            _autoLevelOnCrewStationCheck,
            _aircraftOption,
            _theatreOption,
            _colorVisionOption,
            _highContrastCheck,
            _languageOption,
            _radioLanguageOption,
            _trafficDensityOption,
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

        _aircraftVisibilityOption.FocusMode = FocusModeEnum.All;
        _aircraftVisibilityOption.FocusNeighborTop = _cockpitFovModeOption.GetPath();
        _aircraftVisibilityOption.FocusNeighborBottom = _headTrackingPortSpin.GetPath();

        _headTrackingPortSpin.FocusMode = FocusModeEnum.All;
        _headTrackingPortSpin.FocusNeighborTop = _frameRateCapOption.GetPath();
        _headTrackingPortSpin.FocusNeighborBottom = _cockpitCameraShakeCheck.GetPath();

        _cockpitCameraShakeCheck.FocusMode = FocusModeEnum.All;
        _cockpitCameraShakeCheck.FocusNeighborTop = _headTrackingPortSpin.GetPath();
        _cockpitCameraShakeCheck.FocusNeighborBottom = _autoLevelOnCrewStationCheck.GetPath();

        _armoredGlassRefractionCheck.FocusMode = FocusModeEnum.All;
        _armoredGlassRefractionCheck.FocusNeighborTop = _headTrackingPortSpin.GetPath();
        _armoredGlassRefractionCheck.FocusNeighborBottom = _autoLevelOnCrewStationCheck.GetPath();

        _loadoutOption.FocusMode = FocusModeEnum.All;
        _loadoutOption.FocusNeighborTop = _autoLevelOnCrewStationCheck.GetPath();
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
        _autoUpdateCheck.FocusNeighborTop = _trafficDensityOption.GetPath();
        _autoUpdateCheck.FocusNeighborBottom = _exportDiagnosticButton.GetPath();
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
            _aircraftVisibilityOption.Selected = (int)GameSettings.AircraftVisibility;
            _vsyncOption.Selected = (int)GameSettings.VsyncMode;
            _frameRateCapOption.Selected = (int)GameSettings.FrameRateCap;
            _cockpitFovModeOption.Selected = (int)GameSettings.CockpitFovControlMode;
            _headTrackingEnabledCheck.ButtonPressed = GameSettings.HeadTrackingEnabled;
            _headTrackingPortSpin.Value = GameSettings.HeadTrackingUdpPort;
            _headTracking6DofCheck.ButtonPressed = GameSettings.HeadTrackingTranslationEnabled;
            _cockpitCameraShakeCheck.ButtonPressed = GameSettings.CockpitCameraShakeEnabled;
            _icingCheck.ButtonPressed = GameSettings.IcingEnabled;
            _reduceFlashesCheck.ButtonPressed = GameSettings.ReduceFlashes;
            _armoredGlassRefractionCheck.ButtonPressed = GameSettings.ArmoredGlassRefractionEnabled;
            _autoLevelOnCrewStationCheck.Text = LocalizationService.Tr("settings.auto_level_on_crew_station");
            _autoLevelOnCrewStationCheck.ButtonPressed = GameSettings.AutoLevelOnCrewStation;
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
            SelectRadioLanguageOption(GameSettings.RadioLanguage);
            _trafficDensityOption.Selected = (int)GameSettings.TrafficDensity;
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

    private void HideSettings()
    {
        _settingsOverlay.Visible = false;
    }

}
