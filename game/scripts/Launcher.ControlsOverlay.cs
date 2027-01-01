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
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.World;
using IronSkies.Game.Net;
using IronSkies.Game.UI;
using IronSkies.Game.World;

namespace IronSkies.Game;

public sealed partial class Launcher : Control
{
    private void BuildHotasOverlay()
    {
        _hotasOverlay = BuildOverlay();
        var panel = (PanelContainer)_hotasOverlay.GetChild(1);
        panel.OffsetLeft = -350.0f;
        panel.OffsetRight = 350.0f;
        panel.OffsetTop = -305.0f;
        panel.OffsetBottom = 345.0f;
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
            _hotasAxisLabels[action] = label;
            row.AddChild(label);

            var bind = new Button
            {
                Text = HotasInput.AxisBindingLabel(action),
                CustomMinimumSize = new Vector2(230.0f, 26.0f),
                ClipText = true,
                TextOverrunBehavior = TextServer.OverrunBehavior.TrimEllipsis,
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
            _hotasButtonLabels[action] = label;
            row.AddChild(label);

            var bind = new Button
            {
                Text = HotasInput.ButtonBindingLabel(action),
                CustomMinimumSize = new Vector2(230.0f, 26.0f),
                ClipText = true,
                TextOverrunBehavior = TextServer.OverrunBehavior.TrimEllipsis,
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

        var hotasStatusRow = new HBoxContainer();
        hotasStatusRow.AddThemeConstantOverride("separation", 8);
        content.AddChild(hotasStatusRow);
        _hotasStatus = new Label
        {
            Text = LocalizationService.Tr("settings.hotas.hint"),
            HorizontalAlignment = HorizontalAlignment.Center,
            SizeFlagsHorizontal = Control.SizeFlags.ExpandFill,
            SizeFlagsVertical = Control.SizeFlags.ShrinkCenter,
        };
        RegisterFontScale(_hotasStatus, 12);
        _hotasStatus.AddThemeColorOverride("font_color", new Color(0.85f, 0.75f, 0.55f));
        hotasStatusRow.AddChild(_hotasStatus);

        _hotasCaptureClearButton = new Button
        {
            Text = LocalizationService.Tr("settings.keys.clear_binding"),
            CustomMinimumSize = new Vector2(110.0f, 24.0f),
            Visible = false,
        };
        RegisterFontScale(_hotasCaptureClearButton, 12);
        _hotasCaptureClearButton.Pressed += ClearActiveHotasCapture;
        hotasStatusRow.AddChild(_hotasCaptureClearButton);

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
            string axisLabel = HotasInput.AxisBindingLabel(action);
            button.Text = axisLabel;
            button.TooltipText = axisLabel;
            _hotasInvertChecks[action].ButtonPressed =
                HotasInput.AxisBindings[action].Invert;
            _hotasCalibrateButtons[action].Text = _calibratingAxis == action
                ? LocalizationService.Tr("settings.hotas.stop")
                : LocalizationService.Tr("settings.hotas.calibrate");
        }

        foreach ((HotasButton action, Button button) in _hotasButtonButtons)
        {
            string buttonLabel = HotasInput.ButtonBindingLabel(action);
            button.Text = buttonLabel;
            button.TooltipText = buttonLabel;
        }

        RefreshKeyBindings();
    }

    private void BeginHotasAxisBind(HotasAxis action, Button button)
    {
        CancelHotasCapture();
        CancelRebind();
        HideKeys();
        _awaitingHotasAxis = action;
        _hotasBindingButton = button;
        button.Text = LocalizationService.Tr("settings.hotas.move_axis");
        _hotasStatus!.Text = LocalizationService.Tr("settings.hotas.move_axis_for", HotasInput.AxisLabel(action));
        _hotasCaptureClearButton.Visible = true;
    }

    private void BeginHotasButtonBind(HotasButton action, Button button)
    {
        CancelHotasCapture();
        CancelRebind();
        HideKeys();
        _rebindConflicts.Reset();
        _axisCaptureLatch.Reset();
        HotasInput.SnapshotAllAxisValues(_axisCaptureBaselines);
        _awaitingHotasButton = action;
        _hotasBindingButton = button;
        button.Text = LocalizationService.Tr("settings.hotas.press_button");
        _hotasStatus!.Text = LocalizationService.Tr("settings.hotas.press_button_for", HotasInput.ButtonLabel(action));
        _hotasCaptureClearButton.Visible = true;
    }

    private void CancelHotasCapture()
    {
        _awaitingHotasAxis = null;
        _awaitingHotasButton = null;
        _hotasBindingButton = null;
        _rebindConflicts.Reset();
        _axisCaptureLatch.Reset();
        _axisCaptureBaselines.Clear();
        if (_hotasCaptureClearButton is not null)
        {
            _hotasCaptureClearButton.Visible = false;
        }
        RefreshHotas();
    }

    private void ClearActiveHotasCapture()
    {
        if (_awaitingHotasAxis is { } axis)
        {
            HotasInput.ClearAxis(axis);
            GameSettings.Save();
            _hotasStatus!.Text = LocalizationService.Tr("settings.keys.cleared", HotasInput.AxisLabel(axis));
        }
        else if (_awaitingHotasButton is { } button)
        {
            HotasInput.ClearButton(button);
            GameSettings.Save();
            _hotasStatus!.Text = LocalizationService.Tr("settings.keys.cleared", HotasInput.ButtonLabel(button));
        }

        _awaitingHotasAxis = null;
        _awaitingHotasButton = null;
        _hotasBindingButton = null;
        _hotasCaptureClearButton.Visible = false;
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
        keysPanel.OffsetLeft = -370.0f;
        keysPanel.OffsetRight = 370.0f;
        keysPanel.OffsetTop = -305.0f;
        keysPanel.OffsetBottom = 345.0f;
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
            CustomMinimumSize = new Vector2(0.0f, 400.0f),
            FollowFocus = true,
            HorizontalScrollMode = ScrollContainer.ScrollMode.Disabled,
        };
        _keysScroll = scroll;
        content.AddChild(scroll);
        var grid = new GridContainer { Columns = 4 };
        grid.AddThemeConstantOverride("h_separation", 12);
        grid.AddThemeConstantOverride("v_separation", 6);
        scroll.AddChild(grid);

        _keysColActionLabel = new Label
        {
            Text = LocalizationService.Tr("settings.keys.col_action"),
            SizeFlagsHorizontal = Control.SizeFlags.ExpandFill,
        };
        RegisterFontScale(_keysColActionLabel, 13);
        _keysColActionLabel.AddThemeColorOverride("font_color", new Color(0.82f, 0.84f, 0.88f));
        grid.AddChild(_keysColActionLabel);

        _keysColKeyboardLabel = new Label
        {
            Text = LocalizationService.Tr("settings.keys.col_keyboard"),
            HorizontalAlignment = HorizontalAlignment.Center,
            CustomMinimumSize = new Vector2(150.0f, 0.0f),
        };
        RegisterFontScale(_keysColKeyboardLabel, 13);
        _keysColKeyboardLabel.AddThemeColorOverride("font_color", new Color(0.82f, 0.84f, 0.88f));
        grid.AddChild(_keysColKeyboardLabel);

        _keysColJoystickLabel = new Label
        {
            Text = LocalizationService.Tr("settings.keys.col_joystick"),
            HorizontalAlignment = HorizontalAlignment.Center,
            CustomMinimumSize = new Vector2(170.0f, 0.0f),
        };
        RegisterFontScale(_keysColJoystickLabel, 13);
        _keysColJoystickLabel.AddThemeColorOverride("font_color", new Color(0.82f, 0.84f, 0.88f));
        grid.AddChild(_keysColJoystickLabel);

        grid.AddChild(new Control { CustomMinimumSize = new Vector2(56.0f, 0.0f) });

        var keysFocusChain = new List<Control>();
        foreach (FlightAction action in Enum.GetValues<FlightAction>())
        {
            var actionLabel = new Label
            {
                Text = FlightInput.Label(action),
                SizeFlagsHorizontal = Control.SizeFlags.ExpandFill,
                SizeFlagsVertical = Control.SizeFlags.ShrinkCenter,
            };
            _keyActionLabels[action] = actionLabel;
            RegisterFontScale(actionLabel, 14);
            grid.AddChild(actionLabel);

            var button = new Button
            {
                Text = FlightInput.KeyName(action),
                CustomMinimumSize = new Vector2(150.0f, 28.0f),
                ClipText = true,
                TextOverrunBehavior = TextServer.OverrunBehavior.TrimEllipsis,
            };
            RegisterFontScale(button, 13);
            FlightAction captured = action;
            button.Pressed += () => BeginRebind(captured, button);
            _keyButtons[action] = button;
            grid.AddChild(button);

            var joyButton = new Button
            {
                Text = HotasInput.TryGetHotasButton(action, out HotasButton hb)
                    ? HotasInput.CompactButtonBindingLabel(hb)
                    : "",
                TooltipText = HotasInput.TryGetHotasButton(action, out HotasButton hbTip)
                    ? HotasInput.ButtonBindingLabel(hbTip)
                    : "",
                CustomMinimumSize = new Vector2(170.0f, 28.0f),
                ClipText = true,
                TextOverrunBehavior = TextServer.OverrunBehavior.TrimEllipsis,
            };
            RegisterFontScale(joyButton, 13);
            joyButton.Pressed += () => BeginKeyJoyBind(captured, joyButton);
            _keyJoyButtons[action] = joyButton;
            grid.AddChild(joyButton);

            var clearJoy = new Button
            {
                Text = LocalizationService.Tr("settings.hotas.clear"),
                CustomMinimumSize = new Vector2(56.0f, 28.0f),
            };
            RegisterFontScale(clearJoy, 12);
            clearJoy.Pressed += () =>
            {
                CancelRebind();
                FlightInput.Clear(captured);
                if (HotasInput.TryGetHotasButton(captured, out HotasButton mapped))
                {
                    HotasInput.ClearButton(mapped);
                }

                GameSettings.Save();
                RefreshKeyBindings();
                RefreshHotas();
                _keysStatus!.Text = LocalizationService.Tr("settings.keys.cleared", FlightInput.Label(captured));
            };
            _keyJoyClearButtons.Add(clearJoy);
            grid.AddChild(clearJoy);

            UiAccessibility.WireHorizontalChain(new Control[] { button, joyButton, clearJoy });
            keysFocusChain.Add(button);
            if (_keysFirstButton is null)
            {
                _keysFirstButton = button;
            }
        }

        var keysStatusRow = new HBoxContainer();
        keysStatusRow.AddThemeConstantOverride("separation", 8);
        content.AddChild(keysStatusRow);
        _keysStatus = new Label
        {
            Text = "",
            HorizontalAlignment = HorizontalAlignment.Center,
            SizeFlagsHorizontal = Control.SizeFlags.ExpandFill,
            SizeFlagsVertical = Control.SizeFlags.ShrinkCenter,
        };
        RegisterFontScale(_keysStatus, 13);
        _keysStatus.AddThemeColorOverride("font_color", new Color(0.85f, 0.75f, 0.55f));
        keysStatusRow.AddChild(_keysStatus);

        _keysCaptureClearButton = new Button
        {
            Text = LocalizationService.Tr("settings.keys.clear_binding"),
            CustomMinimumSize = new Vector2(110.0f, 24.0f),
            Visible = false,
        };
        RegisterFontScale(_keysCaptureClearButton, 12);
        _keysCaptureClearButton.Pressed += ClearActiveKeyRebind;
        keysStatusRow.AddChild(_keysCaptureClearButton);

        var reset = new Button
        {
            Text = LocalizationService.Tr("settings.reset_defaults"),
            CustomMinimumSize = new Vector2(0.0f, 30.0f),
        };
        RegisterFontScale(reset, 14);
        reset.Pressed += () =>
        {
            CancelRebind();
            FlightInput.ResetDefaults();
            GameSettings.Save();
            RefreshKeyBindings();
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

    private void RefreshKeyBindings()
    {
        foreach ((FlightAction action, Button button) in _keyButtons)
        {
            if (_rebindAction == action)
            {
                continue;
            }

            string keyName = FlightInput.KeyName(action);
            button.Text = keyName;
            button.TooltipText = keyName;
        }

        foreach ((FlightAction action, Button joyButton) in _keyJoyButtons)
        {
            if (_rebindJoyAction == action || !HotasInput.TryGetHotasButton(action, out HotasButton hb))
            {
                continue;
            }

            joyButton.Text = HotasInput.CompactButtonBindingLabel(hb);
            joyButton.TooltipText = HotasInput.ButtonBindingLabel(hb);
        }
    }

    private void BeginRebind(FlightAction action, Button button)
    {
        CancelHotasCapture();
        CancelRebind();
        _rebindConflicts.Reset();
        _axisCaptureLatch.Reset();
        HotasInput.SnapshotAllAxisValues(_axisCaptureBaselines);
        _rebindAction = action;
        _rebindButton = button;
        button.Text = LocalizationService.Tr("settings.keys.press_key_or_button");
        _keysStatus!.Text = LocalizationService.Tr("settings.keys.press_key_or_button_for", FlightInput.Label(action));
        _keysCaptureClearButton.Visible = true;
    }

    private void BeginKeyJoyBind(FlightAction action, Button button)
    {
        CancelHotasCapture();
        CancelRebind();
        _rebindConflicts.Reset();
        _axisCaptureLatch.Reset();
        HotasInput.SnapshotAllAxisValues(_axisCaptureBaselines);
        _rebindJoyAction = action;
        _rebindJoyButton = button;
        button.Text = LocalizationService.Tr("settings.hotas.press_button");
        _keysStatus!.Text = LocalizationService.Tr("settings.hotas.press_button_for", FlightInput.Label(action));
        _keysCaptureClearButton.Visible = true;
    }

    private void ClearActiveKeyRebind()
    {
        if (_rebindAction is { } keyAction)
        {
            FlightInput.Clear(keyAction);
            GameSettings.Save();
            _keysStatus!.Text = LocalizationService.Tr("settings.keys.key_cleared", FlightInput.Label(keyAction));
        }
        else if (_rebindJoyAction is { } joyAction)
        {
            if (HotasInput.TryGetHotasButton(joyAction, out HotasButton hb))
            {
                HotasInput.ClearButton(hb);
                GameSettings.Save();
            }

            _keysStatus!.Text = LocalizationService.Tr("settings.keys.joy_cleared", FlightInput.Label(joyAction));
        }

        _rebindAction = null;
        _rebindButton = null;
        _rebindJoyAction = null;
        _rebindJoyButton = null;
        _keysCaptureClearButton.Visible = false;
        RefreshKeyBindings();
        RefreshHotas();
    }

    private void ShowKeys()
    {
        CancelRebind();
        RefreshKeyBindings();
        _keysStatus!.Text = "";
        NavigateTo(LauncherScreen.Keys);
    }

    private void HideKeys()
    {
        CancelRebind();
        _keysOverlay.Visible = false;
    }

    public override void _Input(InputEvent @event)
    {
        if (_suppressJoyRelease is { } pendingRelease
            && @event is InputEventJoypadButton relBtn
            && !relBtn.Pressed
            && relBtn.Device == pendingRelease.Device
            && relBtn.ButtonIndex == pendingRelease.Button)
        {
            _suppressJoyRelease = null;
            GetViewport().SetInputAsHandled();
            return;
        }

        if (_awaitingHotasAxis is not null)
        {
            if (@event is InputEventKey key && key.Pressed && !key.Echo)
            {
                Key code = key.PhysicalKeycode != Key.None ? key.PhysicalKeycode : key.Keycode;
                if (code == Key.Escape)
                {
                    CancelHotasCapture();
                    GetViewport().SetInputAsHandled();
                    return;
                }

                if (code is Key.Delete or Key.Backspace)
                {
                    ClearActiveHotasCapture();
                    GetViewport().SetInputAsHandled();
                    return;
                }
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
                _hotasCaptureClearButton.Visible = false;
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

        bool awaitingDigitalJoy = _awaitingHotasButton is not null
            || _rebindJoyAction is not null
            || _rebindAction is not null;
        if (!awaitingDigitalJoy && UiInputSanitizer.ShouldConsumeUiEvent(
                @event, uiActive: true, awaitingHotasAxisBind: false))
        {
            GetViewport().SetInputAsHandled();
            return;
        }

        if (_awaitingHotasButton is not null)
        {
            if (@event is InputEventKey key && key.Pressed && !key.Echo)
            {
                Key code = key.PhysicalKeycode != Key.None ? key.PhysicalKeycode : key.Keycode;
                if (code == Key.Escape)
                {
                    CancelHotasCapture();
                    GetViewport().SetInputAsHandled();
                    return;
                }

                if (code is Key.Delete or Key.Backspace)
                {
                    ClearActiveHotasCapture();
                    GetViewport().SetInputAsHandled();
                    return;
                }
            }

            if (@event is InputEventJoypadButton button)
            {
                GetViewport().SetInputAsHandled();
                if (!button.Pressed)
                {
                    return;
                }

                TryBindHotasButtonOrAxis(
                    _awaitingHotasButton.Value, button.Device, button.ButtonIndex, null, 0, fromKeysOverlay: false);
                return;
            }

            if (@event is InputEventJoypadMotion motion)
            {
                GetViewport().SetInputAsHandled();
                if (TryDetectCapturedAxisHalf(motion, out int dir))
                {
                    TryBindHotasButtonOrAxis(
                        _awaitingHotasButton.Value, motion.Device, null, motion.Axis, dir, fromKeysOverlay: false);
                }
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

        if (_rebindJoyAction is not null)
        {
            if (@event is InputEventKey key && key.Pressed && !key.Echo)
            {
                Key code = key.PhysicalKeycode != Key.None ? key.PhysicalKeycode : key.Keycode;
                if (code == Key.Escape)
                {
                    CancelRebind();
                    GetViewport().SetInputAsHandled();
                    return;
                }

                if (code is Key.Delete or Key.Backspace)
                {
                    ClearActiveKeyRebind();
                    GetViewport().SetInputAsHandled();
                    return;
                }
            }

            if (@event is InputEventJoypadButton joyBtn)
            {
                GetViewport().SetInputAsHandled();
                if (!joyBtn.Pressed)
                {
                    return;
                }

                if (HotasInput.TryGetHotasButton(_rebindJoyAction.Value, out HotasButton hb))
                {
                    TryBindHotasButtonOrAxis(hb, joyBtn.Device, joyBtn.ButtonIndex, null, 0, fromKeysOverlay: true);
                }
                else
                {
                    CancelRebind();
                }
                return;
            }

            if (@event is InputEventJoypadMotion joyMotion)
            {
                GetViewport().SetInputAsHandled();
                if (TryDetectCapturedAxisHalf(joyMotion, out int dir)
                    && HotasInput.TryGetHotasButton(_rebindJoyAction.Value, out HotasButton hb))
                {
                    TryBindHotasButtonOrAxis(hb, joyMotion.Device, null, joyMotion.Axis, dir, fromKeysOverlay: true);
                }
                return;
            }

            return;
        }

        if (_rebindAction is not null)
        {
            if (@event is InputEventJoypadButton joyBtn)
            {
                GetViewport().SetInputAsHandled();
                if (!joyBtn.Pressed)
                {
                    return;
                }

                if (HotasInput.TryGetHotasButton(_rebindAction.Value, out HotasButton hb))
                {
                    TryBindHotasButtonOrAxis(hb, joyBtn.Device, joyBtn.ButtonIndex, null, 0, fromKeysOverlay: true);
                }
                else
                {
                    CancelRebind();
                }
                return;
            }

            if (@event is InputEventJoypadMotion joyMotion)
            {
                GetViewport().SetInputAsHandled();
                if (TryDetectCapturedAxisHalf(joyMotion, out int dir)
                    && HotasInput.TryGetHotasButton(_rebindAction.Value, out HotasButton hb))
                {
                    TryBindHotasButtonOrAxis(hb, joyMotion.Device, null, joyMotion.Axis, dir, fromKeysOverlay: true);
                }
                return;
            }

            if (@event is not InputEventKey key || !key.Pressed || key.Echo)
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
            if (FlightInput.IsStandaloneModifierKey(code))
            {
                // Wait for the main key so chords like Ctrl+. or Shift+R bind cleanly (Spec 0132).
                if (_rebindButton is not null)
                {
                    FlightModifiers previewMods = FlightInput.ModifiersIncludingKey(code, modifiers);
                    string modPrefix = FlightInput.FormatModifierPrefix(previewMods);
                    _rebindButton.Text = modPrefix.Length > 0
                        ? modPrefix + "..."
                        : LocalizationService.Tr("settings.keys.press_key_or_button");
                }
                GetViewport().SetInputAsHandled();
                return;
            }

            if (FlightInput.IsReservedSystemKey(code))
            {
                _keysStatus!.Text = LocalizationService.Tr(
                    "settings.keys.reserved",
                    FlightInput.FormatChord(code, FlightModifiers.None));
                GetViewport().SetInputAsHandled();
                return;
            }

            FlightAction targetAction = _rebindAction.Value;
            FlightAction? conflict = FlightInput.Find(targetAction, code, modifiers);
            string chordToken = $"key:{(long)code}:{(int)modifiers}";
            bool yieldLook = conflict is { } cAction && FlightInput.IsUncustomizedLookDefault(cAction);
            RebindConflictResolution resolution = _rebindConflicts.Evaluate(
                chordToken, conflict is not null, yieldLook);

            if (resolution == RebindConflictResolution.PromptOverwrite && conflict is { } existing)
            {
                _keysStatus!.Text = LocalizationService.Tr(
                    "settings.keys.conflict_confirm",
                    FlightInput.FormatChord(code, modifiers),
                    FlightInput.Label(existing));
                GetViewport().SetInputAsHandled();
                return;
            }

            string? clearedFrom = null;
            if (conflict is { } steal
                && resolution is RebindConflictResolution.AutoYieldConflict or RebindConflictResolution.ConfirmOverwrite)
            {
                FlightInput.Clear(steal);
                clearedFrom = FlightInput.Label(steal);
            }

            FlightInput.Set(targetAction, code, modifiers);
            GameSettings.Save();
            _rebindAction = null;
            _rebindButton = null;
            _keysCaptureClearButton.Visible = false;
            RefreshKeyBindings();
            _keysStatus!.Text = clearedFrom is not null
                ? LocalizationService.Tr("settings.keys.reassigned", FlightInput.KeyName(targetAction), clearedFrom)
                : LocalizationService.Tr("settings.keys.saved");
            GetViewport().SetInputAsHandled();
        }
    }

    private bool TryDetectCapturedAxisHalf(InputEventJoypadMotion motion, out int direction)
    {
        var key = (motion.Device, (int)motion.Axis);
        if (!_axisCaptureBaselines.TryGetValue(key, out double baseline))
        {
            baseline = AxisDigitalTriggerModel.ResolveFallbackBaseline(motion.AxisValue);
            _axisCaptureBaselines[key] = baseline;
        }

        return _axisCaptureLatch.TryTriggerEdge(
            motion.Device, (int)motion.Axis, baseline, motion.AxisValue, out direction);
    }

    private void TryBindHotasButtonOrAxis(
        HotasButton hb,
        int device,
        JoyButton? joyButton,
        JoyAxis? joyAxis,
        int axisDirection,
        bool fromKeysOverlay)
    {
        HotasButton? conflict = joyButton is { } btn
            ? HotasInput.FindButtonConflict(hb, device, btn)
            : HotasInput.FindAxisDigitalConflict(hb, device, joyAxis!.Value, axisDirection);
        string token = joyButton is { } b
            ? $"jbtn:{device}:{(int)b}"
            : $"jaxis:{device}:{(int)joyAxis!.Value}:{axisDirection}";
        string displayToken = joyButton is { } b2
            ? JoystickButtonBindingModel.FormatButtonToken((int)b2, compact: true)
            : JoystickButtonBindingModel.FormatAxisHalfToken((int)joyAxis!.Value, axisDirection, compact: true);

        RebindConflictResolution resolution = _rebindConflicts.Evaluate(token, conflict is not null);
        Label statusLabel = fromKeysOverlay ? _keysStatus! : _hotasStatus!;
        if (resolution == RebindConflictResolution.PromptOverwrite && conflict is { } existing)
        {
            statusLabel.Text = LocalizationService.Tr(
                "settings.keys.conflict_confirm",
                displayToken,
                HotasInput.ButtonLabel(existing));
            return;
        }

        string? clearedFrom = null;
        if (conflict is { } steal && resolution == RebindConflictResolution.ConfirmOverwrite)
        {
            HotasInput.ClearButton(steal);
            clearedFrom = HotasInput.ButtonLabel(steal);
        }

        if (joyButton is { } bindBtn)
        {
            HotasInput.BindButton(hb, device, bindBtn);
            _suppressJoyRelease = (device, bindBtn);
        }
        else
        {
            HotasInput.BindButtonAxis(hb, device, joyAxis!.Value, axisDirection);
        }

        GameSettings.Save();
        statusLabel.Text = clearedFrom is not null
            ? LocalizationService.Tr("settings.keys.reassigned", HotasInput.ButtonBindingLabel(hb), clearedFrom)
            : LocalizationService.Tr("settings.hotas.bound_button", HotasInput.ButtonBindingLabel(hb));
        _awaitingHotasButton = null;
        _hotasBindingButton = null;
        _hotasCaptureClearButton.Visible = false;
        _rebindAction = null;
        _rebindButton = null;
        _rebindJoyAction = null;
        _rebindJoyButton = null;
        _keysCaptureClearButton.Visible = false;
        _axisCaptureLatch.Reset();
        _axisCaptureBaselines.Clear();
        RefreshKeyBindings();
        RefreshHotas();
    }

    public override void _UnhandledInput(InputEvent @event)
    {
        bool back = @event is InputEventKey key && key.Pressed && !key.Echo
            && (key.Keycode == Key.Escape || key.PhysicalKeycode == Key.Escape);
        back |= @event is InputEventJoypadButton button && button.Pressed
            && Input.IsJoyKnown(button.Device)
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

        if (_navigation.Current == LauncherScreen.SinglePlayerAircraft
            && _aircraftDialogSearch is not null
            && !string.IsNullOrEmpty(_aircraftDialogSearch.Text))
        {
            _aircraftDialogSearch.Text = "";
            _aircraftDialogSearchClear.Visible = false;
            PopulateAircraftDialogList();
            _aircraftDialogList.GrabFocus();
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

        if (_rebindJoyAction is not null && _rebindJoyButton is not null
            && HotasInput.TryGetHotasButton(_rebindJoyAction.Value, out HotasButton hb))
        {
            _rebindJoyButton.Text = HotasInput.CompactButtonBindingLabel(hb);
        }

        _rebindAction = null;
        _rebindButton = null;
        _rebindJoyAction = null;
        _rebindJoyButton = null;
        _rebindConflicts.Reset();
        _axisCaptureLatch.Reset();
        _axisCaptureBaselines.Clear();
        if (_keysCaptureClearButton is not null)
        {
            _keysCaptureClearButton.Visible = false;
        }
    }

}
