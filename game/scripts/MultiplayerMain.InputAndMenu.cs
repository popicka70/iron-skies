using System;
using System.Collections.Generic;
using System.Globalization;
using System.Text;
using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Input;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.World;
using IronSkies.Game.Net;
using IronSkies.Game.World;

namespace IronSkies.Game;

public sealed partial class MultiplayerMain : Node3D
{
    private bool _clientAdminEventsWired;

    private void BuildInGameMenu()
    {
        _inGameMenu = new InGameMenu();
        AddChild(_inGameMenu);
        _inGameMenu.Configure(
            InGameMenu.MenuKind.Multiplayer,
            ResumeNoOp,
            ResumeNoOp,
            LeaveServer,
            BackToMainMenu,
            ExitGame);
        _inGameMenu.Opened += OnInGameMenuOpened;
        _inGameMenu.Continued += OnInGameMenuContinued;
        _inGameMenu.SettingsChanged += OnInGameSettingsChanged;
        _inGameMenu.AdminCommandRequested += OnInGameAdminCommandRequested;
        _inGameMenu.FinishSortieRequested += OnInGameFinishSortieRequested;
    }

    private void EnsureClientAdminEventsWired()
    {
        if (_client is null)
        {
            return;
        }

        if (!_clientAdminEventsWired)
        {
            _client.AdminStateReceived += OnClientAdminStateReceived;
            _clientAdminEventsWired = true;
        }

        if (_client.LatestAdminState is { } latest)
        {
            _inGameMenu?.UpdateAdminState(latest);
            _readyRoomPanel?.SetServerAdminVisible(latest.CallerRole >= OidcRole.Admin);
        }
    }

    private void OnClientAdminStateReceived(OidcAdminStatePacket state)
    {
        _inGameMenu?.UpdateAdminState(state);
        _readyRoomPanel?.SetServerAdminVisible(state.CallerRole >= OidcRole.Admin);
    }

    private void OnInGameAdminCommandRequested(OidcAdminCommandPacket command)
    {
        _client?.SendAdminCommand(command);
    }

    private void ApplyHudAccessibilityStyle()
    {
        AccessibilityPalette palette = GameSettings.CurrentPalette;
        if (_hud is not null)
        {
            _hud.Scale = new Vector2(GameSettings.HudScale, GameSettings.HudScale);
            _hud.AddThemeColorOverride(
                "font_color",
                GameSettings.HudHighContrast
                    ? new Color(0.99f, 1.00f, 0.99f)
                    : UiAccessibility.ToColor(palette.TextPrimary));
            if (GameSettings.HudHighContrast)
            {
                _hud.AddThemeStyleboxOverride(
                    "normal", UiAccessibility.CreateHudBackdropStyle(palette, highContrast: true, 8.0f, 5.0f));
            }
            else
            {
                _hud.RemoveThemeStyleboxOverride("normal");
            }
        }

        if (_keyLegend is not null)
        {
            _keyLegend.AddThemeColorOverride(
                "font_color",
                GameSettings.HudHighContrast
                    ? new Color(0.96f, 0.98f, 0.96f)
                    : UiAccessibility.ToColor(palette.TextMuted, 0.95f));
            if (GameSettings.HudHighContrast)
            {
                _keyLegend.AddThemeStyleboxOverride(
                    "normal", UiAccessibility.CreateHudBackdropStyle(palette, highContrast: true, 6.0f, 2.0f));
            }
            else
            {
                _keyLegend.RemoveThemeStyleboxOverride("normal");
            }
        }

        if (_crosshair is not null)
        {
            _crosshair.AddThemeColorOverride("font_color", UiAccessibility.ToColor(palette.TargetReticle));
        }

        if (_message is not null)
        {
            _message.AddThemeColorOverride("font_color", UiAccessibility.ToColor(palette.Danger));
            if (GameSettings.HudHighContrast)
            {
                _message.AddThemeStyleboxOverride(
                    "normal", UiAccessibility.CreateHudBackdropStyle(palette, highContrast: true, 12.0f, 6.0f));
            }
            else
            {
                _message.RemoveThemeStyleboxOverride("normal");
            }
        }

        _compassPanel?.ApplyAccessibility(GameSettings.ColorVision, GameSettings.HudHighContrast);
        _enginePanel?.ApplyAccessibility(GameSettings.ColorVision, GameSettings.HudHighContrast);
        _telemetryGraphPanel?.ApplyAccessibility(GameSettings.ColorVision, GameSettings.HudHighContrast);
    }

    private void ApplyGraphicsQuality()
    {
        GraphicsQualityApplier.Apply(
            _environment,
            GetViewport(),
            _sun,
            GameSettings.GraphicsQuality,
            clouds: _clouds,
            moon: _moon,
            structures: _structures);
        ApplyExplosionsAndDestructionQuality(GameSettings.GraphicsQuality);
        _alpineOutcrops?.SetQualityPreset(GameSettings.GraphicsQuality);
    }

    private void OnInGameSettingsChanged()
    {
        if (_keyLegend is not null)
        {
            _keyLegend.Text = LocalizationService.Tr("hud.key_legend_mp");
        }

        ApplyGraphicsQuality();
        ApplyHudAccessibilityStyle();
        SyncHeadTrackingConfig();
        if (!GameSettings.CockpitCameraShakeEnabled)
        {
            _cockpitViewStabilizer.Reset();
        }
        if (_localSim is not null)
        {
            Vector2 viewport = GetViewport().GetVisibleRect().Size;
            _compassPanel?.RefreshPresentation(
                GameSettings.HudScale, viewport, GameSettings.ColorVision, GameSettings.HudHighContrast);
            _enginePanel?.SyncFrom(
                _localSim, in _lastAppliedControls, GameSettings.HudScale, viewport,
                GameSettings.ColorVision, GameSettings.HudHighContrast);
            _telemetryGraphPanel?.RefreshPresentation(
                GameSettings.HudScale, viewport, GameSettings.ColorVision, GameSettings.HudHighContrast);
            _visualCaptionsPanel?.RefreshPresentation(
                GameSettings.HudScale, GameSettings.UiTextScale, viewport,
                GameSettings.ColorVision, GameSettings.HudHighContrast);
            _radioFeedPanel?.RefreshPresentation(
                GameSettings.HudScale, GameSettings.UiTextScale, viewport,
                GameSettings.ColorVision, GameSettings.HudHighContrast);
        }
    }

    private static void ResumeNoOp()
    {
    }

    private void OnInGameMenuOpened()
    {
        EnsureClientAdminEventsWired();
        _heldControls = _lastControls;
        _menuOpenedTick = _tick;
        if (_compassPanel is not null)
        {
            _compassPanel.Visible = false;
        }
        if (_enginePanel is not null)
        {
            _enginePanel.Visible = false;
        }
        if (_telemetryGraphPanel is not null)
        {
            _telemetryGraphPanel.Visible = false;
        }
        if (_visualCaptionsPanel is not null)
        {
            _visualCaptionsPanel.Visible = false;
        }
        if (_radioFeedPanel is not null)
        {
            _radioFeedPanel.Visible = false;
        }
        if (_mpKneeboardPanel is not null)
        {
            _mpKneeboardPanel.Visible = false;
        }
        Input.MouseMode = Input.MouseModeEnum.Visible;
        GD.Print($"[menu] multiplayer opened paused={GetTree().Paused} " +
                 "controlsHeld=True");
    }

    private void OnInGameMenuContinued()
    {
        _mpCrewControl.OnMenuClosed(Input.IsMouseButtonPressed(MouseButton.Left));
        SyncMpMouseModeForCrewStation();
        GD.Print($"[menu] multiplayer closed ticksAdvanced={_tick - _menuOpenedTick}");
    }

    private void LeaveServer()
    {
        _client?.Disconnect();
        LaunchConfig.OpenOnlineSetup = true;
        LoadingScreen.Go("res://scenes/Launcher.tscn", LocalizationService.Tr("loading.leaving_server"));
    }

    private void BackToMainMenu()
    {
        _client?.Disconnect();
        LaunchConfig.OpenOnlineSetup = false;
        LoadingScreen.Go("res://scenes/Launcher.tscn", LocalizationService.Tr("loading.leaving_server"));
    }

    private void ExitGame()
    {
        _client?.Disconnect();
        GetTree().Quit();
    }

    private Controls ReadControls()
    {
        double pitch = Mathf.Clamp(
            (FlightInput.Pressed(FlightAction.PitchUp) || HotasInput.Pressed(HotasButton.PitchUp) ? 1.0 : 0.0)
            - (FlightInput.Pressed(FlightAction.PitchDown) || HotasInput.Pressed(HotasButton.PitchDown) ? 1.0 : 0.0),
            -1.0, 1.0);
        double roll = Mathf.Clamp(
            (FlightInput.Pressed(FlightAction.RollRight) || HotasInput.Pressed(HotasButton.RollRight) ? 1.0 : 0.0)
            - (FlightInput.Pressed(FlightAction.RollLeft) || HotasInput.Pressed(HotasButton.RollLeft) ? 1.0 : 0.0),
            -1.0, 1.0);
        double yaw = Mathf.Clamp(
            (FlightInput.Pressed(FlightAction.RudderRight) || HotasInput.Pressed(HotasButton.RudderRight) ? 1.0 : 0.0)
            - (FlightInput.Pressed(FlightAction.RudderLeft) || HotasInput.Pressed(HotasButton.RudderLeft) ? 1.0 : 0.0),
            -1.0, 1.0);

        if (HotasInput.HasAxis(HotasAxis.Pitch))
        {
            double value = HotasInput.GetAxis(HotasAxis.Pitch);
            if (System.Math.Abs(value) > 0.001) pitch = value;
        }

        if (HotasInput.HasAxis(HotasAxis.Roll))
        {
            double value = HotasInput.GetAxis(HotasAxis.Roll);
            if (System.Math.Abs(value) > 0.001) roll = value;
        }

        if (HotasInput.HasAxis(HotasAxis.Yaw))
        {
            double value = HotasInput.GetAxis(HotasAxis.Yaw);
            if (System.Math.Abs(value) > 0.001) yaw = value;
        }

        if (GameSettings.InvertPitch)
        {
            pitch = -pitch;
        }

        double targetPitch = StickResponse.ApplyExpo(pitch, GameSettings.StickExpo);
        double targetRoll = StickResponse.ApplyExpo(roll, GameSettings.StickExpo);
        double targetYaw = StickResponse.ApplyExpo(yaw, GameSettings.StickExpo);
        StickAxisTaus stickTaus = StickResponse.ComputeAxisTaus(_definition);
        _elevator = StickResponse.FilterAxis(_elevator, targetPitch, PhysicsDt, stickTaus.ElevatorTauSeconds);
        _aileron = StickResponse.FilterAxis(_aileron, targetRoll, PhysicsDt, stickTaus.AileronTauSeconds);
        _rudder = StickResponse.FilterAxis(_rudder, targetYaw, PhysicsDt, stickTaus.RudderTauSeconds);
        ReadMpFlightAssistControls();

        double throttleDelta = (FlightInput.Pressed(FlightAction.ThrottleUp) ? 1.0 : 0.0)
            - (FlightInput.Pressed(FlightAction.ThrottleDown) ? 1.0 : 0.0)
            + (HotasInput.Pressed(HotasButton.ThrottleUp) ? 1.0 : 0.0)
            - (HotasInput.Pressed(HotasButton.ThrottleDown) ? 1.0 : 0.0);
        bool hasThrottleAxis = HotasInput.IsAxisAvailable(HotasAxis.Throttle);
        _throttle = _groundThrottleLatch.Resolve(
            _throttle,
            hasThrottleAxis,
            hasThrottleAxis ? HotasInput.GetAxis(HotasAxis.Throttle) : 0.0,
            throttleDelta,
            0.4,
            PhysicsDt);

        double brake = FlightInput.Pressed(FlightAction.Brake) ? 1.0 : 0.0;
        if (HotasInput.Pressed(HotasButton.Brake))
        {
            brake = 1.0;
        }

        if (HotasInput.IsAxisAvailable(HotasAxis.Brake))
        {
            brake = System.Math.Max(brake, HotasInput.GetAxis(HotasAxis.Brake));
        }

        double brakeLeft = FlightInput.Pressed(FlightAction.BrakeLeft) ? 1.0 : 0.0;
        if (HotasInput.Pressed(HotasButton.BrakeLeft))
        {
            brakeLeft = 1.0;
        }

        if (HotasInput.IsAxisAvailable(HotasAxis.BrakeLeft))
        {
            brakeLeft = System.Math.Max(brakeLeft, HotasInput.GetAxis(HotasAxis.BrakeLeft));
        }

        double brakeRight = FlightInput.Pressed(FlightAction.BrakeRight) ? 1.0 : 0.0;
        if (HotasInput.Pressed(HotasButton.BrakeRight))
        {
            brakeRight = 1.0;
        }

        if (HotasInput.IsAxisAvailable(HotasAxis.BrakeRight))
        {
            brakeRight = System.Math.Max(brakeRight, HotasInput.GetAxis(HotasAxis.BrakeRight));
        }

        _brake = brake;
        _brakeLeft = brakeLeft;
        _brakeRight = brakeRight;
        bool lmbDown = Input.IsMouseButtonPressed(MouseButton.Left);
        _mpCrewControl.UpdatePointerButtonState(lmbDown);
        CrewStationRole mpRole = CurrentMpCrewStationRole();
        bool allowMpPilotKeyFire = _mpCrewControl.CanFirePilotKeyboardWeapons(mpRole);
        bool allowMpPilotMouseFire = _mpCrewControl.CanFirePilotMouseWeapons(
            mpRole, bombsightInteractive: _cameraMode == CameraMode.Bombardier && _mpBombardierEyepiece,
            IsMpPointerOverCrewSchematic());
        bool mpKeyAllGuns = allowMpPilotKeyFire
            && (FlightInput.Pressed(FlightAction.Fire) || HotasInput.Pressed(HotasButton.Fire));
        bool mpKeyMg = allowMpPilotKeyFire
            && (FlightInput.Pressed(FlightAction.FireMachineGuns) || HotasInput.Pressed(HotasButton.FireMachineGuns));
        bool mpKeyCannon = allowMpPilotKeyFire
            && (FlightInput.Pressed(FlightAction.FireCannons) || HotasInput.Pressed(HotasButton.FireCannons));
        bool mpMouseFire = allowMpPilotMouseFire && lmbDown;
        if (mpKeyAllGuns || mpMouseFire)
        {
            _fire = true;
            _fireMask = WeaponFireMask.All;
        }
        else if (mpKeyMg || mpKeyCannon)
        {
            _fire = true;
            _fireMask = (mpKeyMg ? WeaponFireMask.Primary : WeaponFireMask.None)
                | (mpKeyCannon ? WeaponFireMask.Secondary : WeaponFireMask.None);
        }
        else
        {
            _fire = false;
            _fireMask = WeaponFireMask.All;
        }

        // Store release/jettison & dedicated rocket fire (spec 0011 S5b / spec 0132).
        _fireRockets = FlightInput.Pressed(FlightAction.FireRockets)
            || HotasInput.Pressed(HotasButton.FireRockets);
        bool mpRocketRelease = _fireRockets && _localSim is { Stores.HasRemainingRockets: true };
        _release = FlightInput.Pressed(FlightAction.Release)
            || HotasInput.Pressed(HotasButton.Release)
            || mpRocketRelease;
        _jettison = FlightInput.Pressed(FlightAction.Jettison)
            || HotasInput.Pressed(HotasButton.Jettison);
        ReadMpBombingControls();

        double radiatorDelta = (FlightInput.Pressed(FlightAction.RadiatorUp) ? 1.0 : 0.0)
            - (FlightInput.Pressed(FlightAction.RadiatorDown) ? 1.0 : 0.0)
            + (HotasInput.Pressed(HotasButton.RadiatorUp) ? 1.0 : 0.0)
            - (HotasInput.Pressed(HotasButton.RadiatorDown) ? 1.0 : 0.0);
        _radiator = HotasInput.IsAxisAvailable(HotasAxis.Radiator)
            ? HotasInput.GetAxis(HotasAxis.Radiator)
            : Mathf.Clamp(_radiator + radiatorDelta * 0.4 * PhysicsDt, 0.0, 1.0);

        double mixtureDelta = (FlightInput.Pressed(FlightAction.MixtureRich) ? 1.0 : 0.0)
            - (FlightInput.Pressed(FlightAction.MixtureLean) ? 1.0 : 0.0)
            + (HotasInput.Pressed(HotasButton.MixtureRich) ? 1.0 : 0.0)
            - (HotasInput.Pressed(HotasButton.MixtureLean) ? 1.0 : 0.0);
        _mixture = HotasInput.IsAxisAvailable(HotasAxis.Mixture)
            ? HotasInput.GetAxis(HotasAxis.Mixture)
            : Mathf.Clamp(_mixture + mixtureDelta * 0.4 * PhysicsDt, 0.0, 1.0);

        bool flapKey = FlightInput.Pressed(FlightAction.Flaps)
            || HotasInput.Pressed(HotasButton.Flaps);
        if (flapKey && !_prevFlap)
        {
            _flapTarget = FlapControlModel.NextFlapTarget(_definition, _flapTarget, out FlapDetentKind detent);
            string detentKey = detent switch
            {
                FlapDetentKind.None => "hud.flaps.none",
                FlapDetentKind.Takeoff => "hud.flaps.takeoff",
                FlapDetentKind.Landing => "hud.flaps.landing",
                _ => "hud.flaps.up",
            };
            ShowHeadTrackStatus(LocalizationService.Tr(detentKey), 2.0);
        }

        _prevFlap = flapKey;

        if (_flapOverspeedWarnCooldown > 0.0)
        {
            _flapOverspeedWarnCooldown = System.Math.Max(0.0, _flapOverspeedWarnCooldown - PhysicsDt);
        }
        else if (_localSim is { Telemetry.OnGround: false }
            && FlapControlModel.IsFlapOverspeed(
                FlapControlModel.ComputeEasMs(_localSim.Telemetry.SpeedMs, _localSim.Telemetry.DensityKgM3),
                _definition,
                _localSim.FlapPosition))
        {
            _flapOverspeedWarnCooldown = 3.5;
            ShowHeadTrackStatus(LocalizationService.Tr("hud.flaps.overspeed"), 3.0);
        }

        bool gearKey = FlightInput.Pressed(FlightAction.Gear)
            || HotasInput.Pressed(HotasButton.Gear);
        if (gearKey && !_prevGear && _localSim is { Telemetry.OnGround: false })
        {
            _gearTarget = _gearTarget > 0.5 ? 0.0 : 1.0;
        }

        _prevGear = gearKey;

        bool engineStartStopKey = FlightInput.Pressed(FlightAction.EngineStartStop)
            || HotasInput.Pressed(HotasButton.EngineStartStop);
        if (engineStartStopKey && !_prevEngineStartStop)
        {
            _mpEngineIgnitionEnabled = !_mpEngineIgnitionEnabled;
            _localSim?.SetEngineIgnition(_mpEngineIgnitionEnabled);
            if (_mpEngineIgnitionEnabled)
            {
                if (_localSim is { AnyEngineStarting: true })
                {
                    _audio.BeginStartupSequence();
                    ShowHeadTrackStatus(LocalizationService.Tr("hud.engine.starting"), 3.0);
                }
                else
                {
                    ShowHeadTrackStatus(LocalizationService.Tr("hud.engine.running"), 2.0);
                }
            }
            else
            {
                _audio.BeginShutdownSequence(_localSim?.EngineRpm ?? 700.0);
                ShowHeadTrackStatus(LocalizationService.Tr("hud.engine.shutdown"), 3.0);
            }
        }

        _prevEngineStartStop = engineStartStopKey;

        bool canopyKey = FlightInput.Pressed(FlightAction.CanopyToggle)
            || HotasInput.Pressed(HotasButton.CanopyToggle);
        if (canopyKey && !_prevCanopyToggle && _playerVisual is not null)
        {
            if (!_playerVisual.HasMovableCanopy)
            {
                ShowHeadTrackStatus(LocalizationService.Tr("hud.canopy.fixed"), 2.5);
            }
            else
            {
                bool currentlyOpen = _manualCanopyOpen || _playerVisual.CanopyOpenFraction > 0.5f;
                double iasMs = _localSim is not null
                    ? _localSim.Telemetry.SpeedMs
                        * System.Math.Sqrt(System.Math.Max(0.0, _localSim.Telemetry.DensityKgM3) / 1.225)
                    : 0.0;
                if (!currentlyOpen && iasMs > 70.0)
                {
                    ShowHeadTrackStatus(LocalizationService.Tr("hud.canopy.too_fast"), 2.5);
                }
                else
                {
                    _manualCanopyOpen = !currentlyOpen;
                    _playerVisual.SetCanopyOverride(
                        SpitfireExteriorMotionModel.CanopyOverrideMode.SmoothTarget,
                        _manualCanopyOpen ? 1.0f : 0.0f);
                    ShowHeadTrackStatus(LocalizationService.Tr(
                        _manualCanopyOpen ? "hud.canopy.opened" : "hud.canopy.closed"), 2.0);
                }
            }
        }

        _prevCanopyToggle = canopyKey;

        bool trimReset = FlightInput.Pressed(FlightAction.TrimReset)
            || HotasInput.JustPressed(HotasButton.TrimReset);
        double trimElevatorDir = TrimInputModel.CombineDigitalDirection(
            FlightInput.Pressed(FlightAction.TrimUp),
            FlightInput.Pressed(FlightAction.TrimDown),
            HotasInput.Pressed(HotasButton.TrimUp),
            HotasInput.Pressed(HotasButton.TrimDown));
        double trimAileronDir = TrimInputModel.CombineDigitalDirection(
            FlightInput.Pressed(FlightAction.TrimAileronRight),
            FlightInput.Pressed(FlightAction.TrimAileronLeft),
            HotasInput.Pressed(HotasButton.TrimAileronRight),
            HotasInput.Pressed(HotasButton.TrimAileronLeft));
        double trimRudderDir = TrimInputModel.CombineDigitalDirection(
            FlightInput.Pressed(FlightAction.TrimRudderRight),
            FlightInput.Pressed(FlightAction.TrimRudderLeft),
            HotasInput.Pressed(HotasButton.TrimRudderRight),
            HotasInput.Pressed(HotasButton.TrimRudderLeft));
        bool hasElevTrimAxis = HotasInput.IsAxisAvailable(HotasAxis.TrimElevator);
        bool hasAilTrimAxis = HotasInput.IsAxisAvailable(HotasAxis.TrimAileron);
        bool hasRudTrimAxis = HotasInput.IsAxisAvailable(HotasAxis.TrimRudder);
        _trimElevator = TrimInputModel.StepAxis(
            _trimElevator,
            trimReset,
            hasElevTrimAxis,
            hasElevTrimAxis ? HotasInput.GetAxis(HotasAxis.TrimElevator) : 0.0,
            trimElevatorDir,
            PhysicsDt);
        _trimAileron = TrimInputModel.StepAxis(
            _trimAileron,
            trimReset,
            hasAilTrimAxis,
            hasAilTrimAxis ? HotasInput.GetAxis(HotasAxis.TrimAileron) : 0.0,
            trimAileronDir,
            PhysicsDt);
        _trimRudder = TrimInputModel.StepAxis(
            _trimRudder,
            trimReset,
            hasRudTrimAxis,
            hasRudTrimAxis ? HotasInput.GetAxis(HotasAxis.TrimRudder) : 0.0,
            trimRudderDir,
            PhysicsDt);

        bool headTrackKey = FlightInput.Pressed(FlightAction.HeadTrackToggle);
        if ((headTrackKey && !_prevHeadTrackToggleKey)
            || HotasInput.JustPressed(HotasButton.HeadTrackToggle))
        {
            if (GameSettings.HeadTrackingEnabled && !IsHeadTrackingBypassed())
            {
                bool paused = _headTrackingModel.TogglePaused();
                ShowHeadTrackStatus(LocalizationService.Tr(
                    paused ? "hud.head_tracking_paused" : "hud.head_tracking_resumed"));
            }
        }
        _prevHeadTrackToggleKey = headTrackKey;

        // Online missions disallow outside views: stay locked inside Cockpit.
        bool cameraKey = FlightInput.Pressed(FlightAction.Camera)
            || HotasInput.Pressed(HotasButton.Camera);
        if (cameraKey && !_prevCamera)
        {
            _cameraMode = CameraMode.Cockpit;
        }

        _prevCamera = cameraKey;

        bool camF1Key = Input.IsPhysicalKeyPressed(Key.F1);
        if (camF1Key && !_prevCamF1Key)
        {
            _cameraMode = CameraMode.Cockpit;
        }
        _prevCamF1Key = camF1Key;

        bool camF2Key = Input.IsPhysicalKeyPressed(Key.F2);
        if (camF2Key && !_prevCamF2Key)
        {
            _cameraMode = CameraMode.Cockpit;
        }
        _prevCamF2Key = camF2Key;

        bool camF5Key = Input.IsPhysicalKeyPressed(Key.F5);
        if (camF5Key && !_prevCamF5Key)
        {
            _cameraMode = CameraMode.Cockpit;
        }
        _prevCamF5Key = camF5Key;

        if ((!FlightInput.ConflictsWithFlightAction(FlightAction.LookCenter)
                && FlightInput.Pressed(FlightAction.LookCenter))
            || Input.IsPhysicalKeyPressed(Key.Home)
            || HotasInput.JustPressed(HotasButton.CameraCenter))
        {
            ResetView();
        }

        // Keep the local HUD remaining counts in step with the predicted release.
        if (_release && !_prevRelease)
        {
            _storeHud.ApplyRelease();
        }

        if (_jettison && !_prevJettison)
        {
            _storeHud.Clear();
        }

        _prevRelease = _release;
        _prevJettison = _jettison;

        bool hudKey = Input.IsPhysicalKeyPressed(Key.H);
        if (hudKey && !_prevHudKey)
        {
            _hudVisible = !_hudVisible;
        }

        _prevHudKey = hudKey;

        bool engineHudKey = Input.IsPhysicalKeyPressed(Key.F9);
        if (engineHudKey && !_prevEnginePanelKey)
        {
            _enginePanelVisible = !_enginePanelVisible;
        }

        _prevEnginePanelKey = engineHudKey;

        bool telemetryGraphsKey = Input.IsPhysicalKeyPressed(Key.F10);
        if (telemetryGraphsKey && !_prevTelemetryGraphsKey)
        {
            _telemetryGraphsVisible = !_telemetryGraphsVisible;
        }

        _prevTelemetryGraphsKey = telemetryGraphsKey;
        bool debugHudTextKey = Input.IsPhysicalKeyPressed(Key.F11);
        if (debugHudTextKey && !_prevDebugHudTextKey)
        {
            _debugHudTextVisible = !_debugHudTextVisible;
        }

        _prevDebugHudTextKey = debugHudTextKey;

        bool featherKey = FlightInput.Pressed(FlightAction.Feather)
            || HotasInput.Pressed(HotasButton.Feather);
        if (featherKey && !_prevFeatherKey && _localSim is { EngineCount: > 1 })
        {
            _localSim.FeatherMostDamagedEngine();
            byte featherMask = 0;
            int engCount = Math.Min(_localSim.EngineCount, AirframeDamageState.MaxEngines);
            for (int e = 0; e < engCount; e++)
            {
                if (_localSim.EngineFeatheredAt(e))
                {
                    featherMask |= (byte)(1 << e);
                }
            }
            _client?.SendSystemsInputIfChanged(in _lastAppliedControls, featherMask, featherMaskValid: true);
        }
        _prevFeatherKey = featherKey;

        ReadMpKneeboardControls();
        ReadMpRadioVectorControls();

        double cameraYaw = HotasInput.IsAxisAvailable(HotasAxis.CameraYaw)
            ? HotasInput.GetAxis(HotasAxis.CameraYaw) : 0.0;
        double cameraPitch = HotasInput.IsAxisAvailable(HotasAxis.CameraPitch)
            ? HotasInput.GetAxis(HotasAxis.CameraPitch) : 0.0;
        bool allowKeyLookLeft = !FlightInput.ConflictsWithFlightAction(FlightAction.LookLeft);
        bool allowKeyLookRight = !FlightInput.ConflictsWithFlightAction(FlightAction.LookRight);
        bool allowKeyLookUp = !FlightInput.ConflictsWithFlightAction(FlightAction.LookUp);
        bool allowKeyLookDown = !FlightInput.ConflictsWithFlightAction(FlightAction.LookDown);
        cameraYaw += (HotasInput.Pressed(HotasButton.CameraLeft) ? 1.0 : 0.0)
            - (HotasInput.Pressed(HotasButton.CameraRight) ? 1.0 : 0.0)
            + (allowKeyLookLeft && FlightInput.Pressed(FlightAction.LookLeft) ? 1.0 : 0.0)
            - (allowKeyLookRight && FlightInput.Pressed(FlightAction.LookRight) ? 1.0 : 0.0);
        cameraPitch += (HotasInput.Pressed(HotasButton.CameraUp) ? 1.0 : 0.0)
            - (HotasInput.Pressed(HotasButton.CameraDown) ? 1.0 : 0.0)
            + (allowKeyLookUp && FlightInput.Pressed(FlightAction.LookUp) ? 1.0 : 0.0)
            - (allowKeyLookDown && FlightInput.Pressed(FlightAction.LookDown) ? 1.0 : 0.0);
        ApplyCameraLook(cameraYaw, cameraPitch);

        double rawMixture = HotasInput.IsAxisAvailable(HotasAxis.Mixture)
            ? HotasInput.GetAxis(HotasAxis.Mixture) : _mixture;
        return new Controls(
            Elevator: _elevator,
            Aileron: _aileron,
            Rudder: _rudder,
            Throttle: _mpEngineIgnitionEnabled ? _throttle : 0.0,
            Flaps: _flapTarget,
            GearDown: _gearTarget,
            Brake: _brake,
            BrakeLeft: _brakeLeft,
            BrakeRight: _brakeRight,
            Radiator: _radiator,
            TrimElevator: _trimElevator,
            TrimAileron: _trimAileron,
            TrimRudder: _trimRudder,
            Mixture: _mpEngineIgnitionEnabled ? rawMixture : 0.0,
            Fire: _fire,
            Extinguish: FlightInput.Pressed(FlightAction.Extinguish)
                || HotasInput.Pressed(HotasButton.Extinguish),
            Release: _release,
            Jettison: _jettison,
            FireRockets: _fireRockets,
            FireMask: _fireMask,
            BlipSwitch: FlightInput.Pressed(FlightAction.BlipSwitch)
                || HotasInput.Pressed(HotasButton.BlipSwitch));
    }

    public override void _UnhandledInput(InputEvent @event)
    {
        if (_serverMode || _headlessClient || _inGameMenu is null)
        {
            return;
        }

        if (IsInGameMenuEvent(@event))
        {
            if (_mpKneeboardPanel is { IsLargeOpen: true })
            {
                _mpKneeboardPanel.CloseLarge();
                GetViewport().SetInputAsHandled();
                return;
            }

            if (!_inGameMenu.IsOpen)
            {
                _inGameMenu.Open();
            }

            GetViewport().SetInputAsHandled();
            return;
        }

        if (IsOnlineOpsUiOpen() || _mpKneeboardPanel is { IsLargeOpen: true })
        {
            return;
        }

        if (@event is InputEventMouseButton button)
        {
            if (button.ButtonIndex == MouseButton.Right && _cameraMode != CameraMode.Gunner)
            {
                // Capture while holding RMB for unbounded cockpit look (1:1 parity with Main.InputAndMenu.cs);
                // releasing RMB returns immediately to visible OS pointer for clickable UI (ADR-0071 / Spec 0170).
                Input.MouseMode = button.Pressed
                    ? Input.MouseModeEnum.Captured
                    : Input.MouseModeEnum.Visible;
                GetViewport().SetInputAsHandled();
                return;
            }

            if (!button.Pressed)
            {
                return;
            }

            if (_cameraMode == CameraMode.Chase)
            {
                if (button.ButtonIndex == MouseButton.WheelUp)
                {
                    _chaseDistance = Mathf.Clamp(_chaseDistance - 2.0f, 8.0f, 90.0f);
                    GetViewport().SetInputAsHandled();
                }
                else if (button.ButtonIndex == MouseButton.WheelDown)
                {
                    _chaseDistance = Mathf.Clamp(_chaseDistance + 2.0f, 8.0f, 90.0f);
                    GetViewport().SetInputAsHandled();
                }
            }

            return;
        }

        if (@event is InputEventMouseMotion motion
            && Input.IsMouseButtonPressed(MouseButton.Right))
        {
            if (_cameraMode == CameraMode.Cockpit)
            {
                if (!_lockCockpitLook)
                {
                    _cockpitLook.ApplyMouseDelta(motion.Relative.X, motion.Relative.Y);
                }
            }
            else if (_cameraMode == CameraMode.Chase)
            {
                _chaseYaw = Mathf.Wrap(
                    _chaseYaw - motion.Relative.X * 0.004f, -Mathf.Pi, Mathf.Pi);
                _chasePitch = Mathf.Clamp(
                    _chasePitch + motion.Relative.Y * 0.15f, -12.0f, 85.0f);
            }

            GetViewport().SetInputAsHandled();
        }
    }

    private static bool IsInGameMenuEvent(InputEvent @event)
    {
        if (@event is InputEventKey key && key.Pressed && !key.Echo)
        {
            return key.Keycode == Key.Escape || key.PhysicalKeycode == Key.Escape;
        }

        return @event is InputEventJoypadButton button && button.Pressed
            && Input.IsJoyKnown(button.Device)
            && button.ButtonIndex == JoyButton.Start;
    }

    private void TickMenuTest(double delta)
    {
        if (!_menuTest || _menuTestClosed || _inGameMenu is null)
        {
            return;
        }

        _menuTestElapsed += delta;
        if (!_menuTestOpened && _menuTestElapsed >= 2.0)
        {
            _menuTestOpened = true;
            _inGameMenu.Open();
            if (_menuConfirmTest)
            {
                _inGameMenu.ShowConfirmationForScreenshot();
            }
        }
        else if (_menuTestOpened && _menuTestElapsed >= 3.0
                 && _screenshotPath is null)
        {
            _menuTestClosed = true;
            _inGameMenu.Continue();
        }
    }

}
