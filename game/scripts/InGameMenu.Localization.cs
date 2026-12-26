using System;
using System.Collections.Generic;
using Godot;
using IronSkies.FlightModel.Control;

namespace IronSkies.Game;

public sealed partial class InGameMenu : CanvasLayer
{
    private void PopulateGraphicsQualityOptions()
    {
        if (_graphicsQualityOption is null)
        {
            return;
        }

        bool wasSyncing = _syncingSettings;
        _syncingSettings = true;
        _graphicsQualityOption.Clear();
        foreach (GraphicsQualityPreset preset in Enum.GetValues<GraphicsQualityPreset>())
        {
            int idx = _graphicsQualityOption.ItemCount;
            _graphicsQualityOption.AddItem(LocalizedGraphicsQualityName(preset));
            _graphicsQualityOption.SetItemMetadata(idx, (int)preset);
        }

        _graphicsQualityOption.Selected = (int)GameSettings.GraphicsQuality;
        _syncingSettings = wasSyncing;
    }

    private static string LocalizedGraphicsQualityName(GraphicsQualityPreset preset) => preset switch
    {
        GraphicsQualityPreset.Low => LocalizationService.Tr("settings.graphics_quality.low"),
        GraphicsQualityPreset.Medium => LocalizationService.Tr("settings.graphics_quality.medium"),
        GraphicsQualityPreset.High => LocalizationService.Tr("settings.graphics_quality.high"),
        GraphicsQualityPreset.Ultra => LocalizationService.Tr("settings.graphics_quality.ultra"),
        _ => GraphicsQualityModel.DisplayName(preset),
    };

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
            if (_finishSortieButton is not null)
            {
                _finishSortieButton.Text = LocalizationService.Tr("pause.finish_sortie");
            }
            if (_serverAdminButton is not null)
            {
                _serverAdminButton.Text = LocalizationService.Tr("admin.menu_button");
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
            _graphicsQualityLabel.Text = LocalizationService.Tr("settings.graphics_quality");
            PopulateGraphicsQualityOptions();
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
            _radioLanguageLabel.Text = LocalizationService.Tr("settings.radio_language");
            PopulateRadioLanguageOptions();
            _diagHeaderLabel.Text = LocalizationService.Tr("settings.diagnostics_section");
            _crashReportingCheck.Text = LocalizationService.Tr("settings.crash_reporting");
            _autoUpdateCheck.Text = LocalizationService.Tr("settings.auto_update_check");
            _exportDiagnosticButton.Text = LocalizationService.Tr("settings.export_diagnostic_bundle");
            _settingsBackButton.Text = LocalizationService.Tr("menu.back");
            ApplyAdminPanelLocalizedTexts();
        }
        finally
        {
            _syncingSettings = false;
        }
    }
}
