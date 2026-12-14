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

}
