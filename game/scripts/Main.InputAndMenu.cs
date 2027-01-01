using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.Runtime;
using System.Text;
using System.Text.Json;
using Godot;
using IronSkies.FlightModel.Ai;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Input;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Mission;
using IronSkies.FlightModel.Replay;
using IronSkies.FlightModel.World;
using IronSkies.Game.World;

namespace IronSkies.Game;

public partial class Main : Node3D
{
    private void ReadControls()
    {
        if (FlightInput.Pressed(FlightAction.Reset)
            || (!FlightInput.ConflictsWithFlightAction(FlightAction.LookCenter)
                && FlightInput.Pressed(FlightAction.LookCenter))
            || Input.IsPhysicalKeyPressed(Key.Home)
            || HotasInput.JustPressed(HotasButton.CameraCenter))
        {
            ResetView();
        }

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

        bool cameraKey = FlightInput.Pressed(FlightAction.Camera)
            || HotasInput.Pressed(HotasButton.Camera);
        if (cameraKey && !_prevCameraKey)
        {
            _cameraMode = _cameraMode switch
            {
                CameraMode.Chase => CameraMode.Cockpit,
                _ => CameraMode.Chase,
            };
        }

        _prevCameraKey = cameraKey;

        bool camF1Key = Input.IsPhysicalKeyPressed(Key.F1);
        if (camF1Key && !_prevCamF1Key)
        {
            ReturnToPilotSeat(flashSchematic: IsNonPilotCrewStationMode(_cameraMode));
        }
        _prevCamF1Key = camF1Key;

        bool camF2Key = Input.IsPhysicalKeyPressed(Key.F2);
        if (camF2Key && !_prevCamF2Key)
        {
            _cameraMode = CameraMode.Chase;
        }
        _prevCamF2Key = camF2Key;

        bool camF3Key = Input.IsPhysicalKeyPressed(Key.F3);
        if (camF3Key && !_prevCamF3Key)
        {
            _cameraMode = CameraMode.Flyby;
            _flybyState.Reset();
            _hasCinemaSmoothedUp = false;
            _hasLastFlybyPose = false;
            _flybyManualPositioned = false;
            _flybyYawRad = 0.0f;
            _flybyPitchDeg = 0.0f;
            _flybyDistance = 28.0f;
            _flybyFovOffsetDeg = 0.0f;
        }
        _prevCamF3Key = camF3Key;

        bool camF4Key = Input.IsPhysicalKeyPressed(Key.F4);
        if (camF4Key && !_prevCamF4Key)
        {
            if (_cameraMode == CameraMode.Track)
            {
                _trackState.SideSign = _trackState.SideSign >= 0.0 ? -1.0 : 1.0;
            }
            else
            {
                _cameraMode = CameraMode.Track;
                _trackState.Reset();
                ResetTrackCinemaTargetHysteresis();
                _hasCinemaSmoothedUp = false;
            }
        }
        _prevCamF4Key = camF4Key;

        bool camF5Key = Input.IsPhysicalKeyPressed(Key.F5);
        if (camF5Key && !_prevCamF5Key)
        {
            _cameraMode = CameraMode.Top;
        }
        _prevCamF5Key = camF5Key;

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
        bool mapKey = Input.IsPhysicalKeyPressed(Key.M);
        if (mapKey && !_prevKneeboardKey)
        {
            bool shiftHeld = Input.IsKeyPressed(Key.Shift);
            if (_kneeboardPanel is not null)
            {
                if (shiftHeld)
                {
                    _kneeboardPanel.ToggleLarge();
                }
                else
                {
                    _kneeboardPanel.ToggleCompact();
                }
                _kneeboardOpen = _kneeboardPanel.IsAnyOpen;
            }
            else if (_navigationMap is not null)
            {
                _navigationMapOpen = !_navigationMapOpen;
            }
        }
        _prevKneeboardKey = mapKey;
        _prevNavigationMapKey = mapKey;

        if (_kneeboardPanel is { IsAnyOpen: true } && _hudVisible)
        {
            bool zoomInKey = Input.IsPhysicalKeyPressed(Key.Equal) || Input.IsPhysicalKeyPressed(Key.KpAdd);
            if (zoomInKey && !_prevKneeboardZoomInKey)
            {
                _kneeboardPanel.ZoomIn();
            }
            _prevKneeboardZoomInKey = zoomInKey;

            bool zoomOutKey = Input.IsPhysicalKeyPressed(Key.Minus) || Input.IsPhysicalKeyPressed(Key.KpSubtract);
            if (zoomOutKey && !_prevKneeboardZoomOutKey)
            {
                _kneeboardPanel.ZoomOut();
            }
            _prevKneeboardZoomOutKey = zoomOutKey;
        }
        else
        {
            _prevKneeboardZoomInKey = false;
            _prevKneeboardZoomOutKey = false;
        }

        bool seatUp = Input.IsPhysicalKeyPressed(Key.Pageup);
        bool seatDown = Input.IsPhysicalKeyPressed(Key.Pagedown);
        if (seatUp && !_prevSeatUp)
        {
            _seatHeight = Mathf.Clamp(_seatHeight + 0.03f, 0.58f, 0.86f);
        }
        if (seatDown && !_prevSeatDown)
        {
            _seatHeight = Mathf.Clamp(_seatHeight - 0.03f, 0.58f, 0.86f);
        }
        _prevSeatUp = seatUp;
        _prevSeatDown = seatDown;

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
            0.35,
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
        _crewControl.UpdatePointerButtonState(lmbDown);
        CrewStationRole stationRole = CurrentCrewStationRole();
        bool allowPilotKeyFire = _crewControl.CanFirePilotKeyboardWeapons(stationRole);
        bool allowPilotMouseFire = _crewControl.CanFirePilotMouseWeapons(
            stationRole, IsBombsightUiInteractive(), IsPointerOverCrewSchematic());
        bool keyAllGuns = allowPilotKeyFire
            && (FlightInput.Pressed(FlightAction.Fire) || HotasInput.Pressed(HotasButton.Fire));
        bool keyMg = allowPilotKeyFire
            && (FlightInput.Pressed(FlightAction.FireMachineGuns) || HotasInput.Pressed(HotasButton.FireMachineGuns));
        bool keyCannon = allowPilotKeyFire
            && (FlightInput.Pressed(FlightAction.FireCannons) || HotasInput.Pressed(HotasButton.FireCannons));
        bool mouseFire = allowPilotMouseFire && lmbDown;
        if (_autoFire || keyAllGuns || mouseFire)
        {
            _fire = true;
            _fireMask = WeaponFireMask.All;
        }
        else if (keyMg || keyCannon)
        {
            _fire = true;
            _fireMask = (keyMg ? WeaponFireMask.Primary : WeaponFireMask.None)
                | (keyCannon ? WeaponFireMask.Secondary : WeaponFireMask.None);
        }
        else
        {
            _fire = false;
            _fireMask = WeaponFireMask.All;
        }

        // Store release/jettison & dedicated rocket fire (spec 0011 S5b / spec 0132).
        _release = FlightInput.Pressed(FlightAction.Release)
            || HotasInput.Pressed(HotasButton.Release);
        _fireRockets = FlightInput.Pressed(FlightAction.FireRockets)
            || HotasInput.Pressed(HotasButton.FireRockets);
        _jettison = FlightInput.Pressed(FlightAction.Jettison)
            || HotasInput.Pressed(HotasButton.Jettison);
        ReadBombingControls();
        ReadGunnerStationControls();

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

        bool superchargerKey = FlightInput.Pressed(FlightAction.SuperchargerToggle)
            || HotasInput.Pressed(HotasButton.SuperchargerToggle);
        if (superchargerKey && !_prevSuperchargerKey)
        {
            _sim.CycleSuperchargerMode();
        }

        _prevSuperchargerKey = superchargerKey;

        bool engineStartStopKey = FlightInput.Pressed(FlightAction.EngineStartStop)
            || HotasInput.Pressed(HotasButton.EngineStartStop);
        if (engineStartStopKey && !_prevEngineStartStopKey)
        {
            bool enabled = _sim.ToggleEngineIgnition();
            if (enabled)
            {
                if (_sim.AnyEngineStarting)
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
                _audio.BeginShutdownSequence(_sim.EngineRpm);
                ShowHeadTrackStatus(LocalizationService.Tr("hud.engine.shutdown"), 3.0);
            }
        }

        _prevEngineStartStopKey = engineStartStopKey;

        bool canopyKey = FlightInput.Pressed(FlightAction.CanopyToggle)
            || HotasInput.Pressed(HotasButton.CanopyToggle);
        if (canopyKey && !_prevCanopyToggleKey)
        {
            if (!_aircraft.HasMovableCanopy)
            {
                ShowHeadTrackStatus(LocalizationService.Tr("hud.canopy.fixed"), 2.5);
            }
            else
            {
                bool currentlyOpen = _manualCanopyOpen || _aircraft.CanopyOpenFraction > 0.5f;
                double iasMs = _sim.Telemetry.SpeedMs
                    * System.Math.Sqrt(System.Math.Max(0.0, _sim.Telemetry.DensityKgM3) / 1.225);
                if (!currentlyOpen && iasMs > 70.0)
                {
                    ShowHeadTrackStatus(LocalizationService.Tr("hud.canopy.too_fast"), 2.5);
                }
                else
                {
                    _manualCanopyOpen = !currentlyOpen;
                    _aircraft.SetCanopyOverride(
                        SpitfireExteriorMotionModel.CanopyOverrideMode.SmoothTarget,
                        _manualCanopyOpen ? 1.0f : 0.0f);
                    ShowHeadTrackStatus(LocalizationService.Tr(
                        _manualCanopyOpen ? "hud.canopy.opened" : "hud.canopy.closed"), 2.0);
                }
            }
        }

        _prevCanopyToggleKey = canopyKey;

        bool flapKey = FlightInput.Pressed(FlightAction.Flaps)
            || HotasInput.Pressed(HotasButton.Flaps);
        if (flapKey && !_prevFlapKey)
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

        _prevFlapKey = flapKey;

        if (_flapOverspeedWarnCooldown > 0.0)
        {
            _flapOverspeedWarnCooldown = System.Math.Max(0.0, _flapOverspeedWarnCooldown - PhysicsDt);
        }
        else if (!_sim.Telemetry.OnGround
            && FlapControlModel.IsFlapOverspeed(
                FlapControlModel.ComputeEasMs(_sim.Telemetry.SpeedMs, _sim.Telemetry.DensityKgM3),
                _definition,
                _sim.FlapPosition))
        {
            _flapOverspeedWarnCooldown = 3.5;
            ShowHeadTrackStatus(LocalizationService.Tr("hud.flaps.overspeed"), 3.0);
        }

        bool gearKey = FlightInput.Pressed(FlightAction.Gear)
            || HotasInput.Pressed(HotasButton.Gear);
        if (gearKey && !_prevGearKey && !_sim.Telemetry.OnGround)
        {
            _gearTarget = _gearTarget > 0.5 ? 0.0 : 1.0;
        }

        _prevGearKey = gearKey;

        bool featherKey = FlightInput.Pressed(FlightAction.Feather)
            || HotasInput.Pressed(HotasButton.Feather);
        if (featherKey && !_prevFeatherKey && _sim.EngineCount > 1)
        {
            _sim.FeatherMostDamagedEngine();
        }

        _prevFeatherKey = featherKey;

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

        // Axis-calibrated stick shaping (cubic expo for center precision) and airframe-inertia
        // 1-pole smoothing (spec 0023 phase 5 / spec 0133); AI pilots bypass ReadControls completely.
        double targetPitch = StickResponse.ApplyExpo(pitch, GameSettings.StickExpo);
        double targetRoll = StickResponse.ApplyExpo(roll, GameSettings.StickExpo);
        double targetYaw = StickResponse.ApplyExpo(yaw, GameSettings.StickExpo);
        StickAxisTaus stickTaus = StickResponse.ComputeAxisTaus(_definition);
        _elevator = StickResponse.FilterAxis(_elevator, targetPitch, PhysicsDt, stickTaus.ElevatorTauSeconds);
        _aileron = StickResponse.FilterAxis(_aileron, targetRoll, PhysicsDt, stickTaus.AileronTauSeconds);
        _rudder = StickResponse.FilterAxis(_rudder, targetYaw, PhysicsDt, stickTaus.RudderTauSeconds);
        ReadFlightAssistControls();
        // Store HUD remaining is applied in the fixed step loop (below), not here, so a
        // scripted release (strike test) and a keyboard release both update the per-kind
        // counts in lockstep with the StoreSystem release that happens inside _sim.Step.

        if (FlightInput.Pressed(FlightAction.Reset)
            || HotasInput.JustPressed(HotasButton.Reset))
        {
            ResetFlight();
        }
    }

    private Controls ApplyDemoAudioSequenceControls(string sequence, Controls baseControls, double delta)
    {
        _demoAudioElapsed += delta;
        double t = _demoAudioElapsed;
        switch (sequence.ToLowerInvariant())
        {
            case "startup":
                if (!_demoAudioStarted && t >= 0.25)
                {
                    _demoAudioStarted = true;
                    _audio.BeginStartupSequence();
                }
                return baseControls with
                {
                    Throttle = 0.0,
                    Brake = 1.0,
                    GearDown = 1.0,
                    Flaps = 0.0,
                    Fire = false,
                };

            case "firing":
                // Two crisp wing-gun bursts inside closed cockpit during level cruise.
                bool burst = (t >= 1.05 && t <= 2.15) || (t >= 3.05 && t <= 4.00);
                return baseControls with
                {
                    Throttle = 0.82,
                    GearDown = 0.0,
                    Flaps = 0.0,
                    Fire = burst,
                };

            case "flyby":
                // Stationary exterior observer standing 16 m abeam the CPA point ~390 m ahead of spawn,
                // facing perpendicular toward the flight track so the Spitfire sweeps left -> center -> right
                // across the stereo field with full classical Doppler pitch drop and distance swell.
                if (_audioFlybyCamEnu is null)
                {
                    Vec3 fwd = _sim.State.Orientation.Rotate(Vec3.UnitX);
                    Vec3 right = _sim.State.Orientation.Rotate(Vec3.UnitY);
                    Vec3 horizFwd = new Vec3(fwd.X, fwd.Y, 0.0).NormalizedOrZero();
                    Vec3 horizRight = new Vec3(right.X, right.Y, 0.0).NormalizedOrZero();
                    Vec3 cpaPoint = _sim.State.Position + horizFwd * 390.0;
                    _audioFlybyLookEnu = cpaPoint;
                    _audioFlybyCamEnu = cpaPoint + horizRight * 16.0 + new Vec3(0.0, 0.0, -4.0);
                }
                return baseControls with
                {
                    Throttle = 1.0,
                    GearDown = 0.0,
                    Flaps = 0.0,
                    Fire = false,
                };

            case "approach":
                // Cockpit landing approach: ease throttle, smoothly slide canopy open (0.6 s),
                // lower hydraulic gear (1.0 s -> locks ~6.4 s), deploy pneumatic split flaps (2.4 s -> stops ~6.0 s).
                if (!_demoAudioStarted && t >= 0.60)
                {
                    _demoAudioStarted = true;
                    _aircraft.SetCanopyOverride(
                        SpitfireExteriorMotionModel.CanopyOverrideMode.SmoothTarget, 1.0f);
                }
                return baseControls with
                {
                    Throttle = 0.42,
                    GearDown = t >= 1.0 ? 1.0 : 0.55,
                    Flaps = t >= 2.4 ? 1.0 : 0.55,
                    Fire = false,
                };

            case "sortie":
                // Stress-test full mix: climb/cruise, high-g pull, firing burst, incoming hits + glycol damage, shutdown.
                if (t >= 3.2 && _demoAudioHitsTriggered < 3 && t >= 3.2 + _demoAudioHitsTriggered * 0.22)
                {
                    _audio.TriggerAirframeHit((_demoAudioHitsTriggered - 1) * 1.1, strength: 1.0);
                    _demoAudioHitsTriggered++;
                }
                if (t >= 5.8 && !_demoAudioShutdownFired)
                {
                    _demoAudioShutdownFired = true;
                    _audio.BeginShutdownSequence(_sim.EngineRpm);
                }
                return baseControls with
                {
                    Elevator = (t >= 1.0 && t <= 2.4) ? 0.72 : 0.05,
                    Aileron = (t >= 1.0 && t <= 2.4) ? 0.35 : 0.0,
                    Throttle = t >= 5.8 ? 0.0 : 0.96,
                    GearDown = t >= 4.2 ? 1.0 : 0.0,
                    Flaps = t >= 4.5 ? 1.0 : 0.0,
                    Fire = t >= 2.6 && t <= 3.8,
                };

            default:
                return baseControls;
        }
    }

    private void BuildInGameMenu()
    {
        _inGameMenu = new InGameMenu();
        AddChild(_inGameMenu);
        _inGameMenu.Configure(
            InGameMenu.MenuKind.SinglePlayer,
            RestartMission,
            ChangeMissionOrAircraft,
            BackToMainMenu,
            BackToMainMenu,
            ExitGame,
            ToggleMapEditorFromMenu,
            _sortieDebriefPanel is not null ? OpenSortieDebriefFromMenu : null);
        _inGameMenu.Opened += PauseForMenu;
        _inGameMenu.Continued += ResumeFromMenu;
        _inGameMenu.SettingsChanged += OnInGameSettingsChanged;
    }

    private void PauseForMenu()
    {
        _stepClock.SetPaused(true);
        _compassPanel.Visible = false;
        _enginePanel.Visible = false;
        _telemetryGraphPanel.Visible = false;
        _visualCaptionsPanel.Visible = false;
        if (_kneeboardPanel is not null)
        {
            _kneeboardPanel.Visible = false;
        }
        if (_sortieDebriefPanel is { IsOpen: true })
        {
            _sortieDebriefPanel.Close(notify: false);
        }
        HideBombingOverlays();
        HideGunnerSightOverlay();
        HideCrewSchematicOverlay();
        Input.MouseMode = Input.MouseModeEnum.Visible;
        GetTree().Paused = true;
    }

    private void ResumeFromMenu()
    {
        GetTree().Paused = false;
        _stepClock.SetPaused(false);
        _crewControl.OnMenuClosed(Input.IsMouseButtonPressed(MouseButton.Left));
        if (_mapEditor is { IsEditing: true })
        {
            Input.MouseMode = Input.MouseModeEnum.Visible;
            return;
        }

        UpdateEnginePanelVisibility();
        SyncMouseModeForActiveView();
    }

    private void ResumeBeforeTransition()
    {
        GetTree().Paused = false;
        _stepClock.SetPaused(false);
        Input.MouseMode = Input.MouseModeEnum.Visible;
    }

    private void UpdateEnginePanelVisibility()
    {
        bool inHeroCockpit = _cameraMode == CameraMode.Cockpit && _aircraft.HasActiveHeroCockpit;
        UpdateEnginePanelVisibility(inHeroCockpit);
    }

    private void UpdateEnginePanelVisibility(bool inHeroCockpit)
    {
        bool paused = GetTree().Paused || (_inGameMenu is { IsOpen: true });
        bool inCockpit = _cameraMode == CameraMode.Cockpit;
        _compassPanel.Visible = HudMessagePolicy.ShouldShowCompassPanel(_hudVisible, paused);
        _enginePanel.Visible = inCockpit && HudMessagePolicy.ShouldShowEnginePanel(
            _hudVisible, _enginePanelVisible, paused, inHeroCockpit);
        if (_keyLegend is not null)
        {
            _keyLegend.Visible = _hudVisible && inCockpit && !paused;
        }
        bool showGraphs = HudMessagePolicy.ShouldShowTelemetryGraphs(
            _hudVisible, _telemetryGraphsVisible, paused);
        if (showGraphs && !_telemetryGraphPanel.Visible)
        {
            _telemetryGraphPanel.Visible = true;
            _telemetryGraphPanel.RefreshPresentation(
                GameSettings.HudScale,
                GetViewport().GetVisibleRect().Size,
                GameSettings.ColorVision,
                GameSettings.HudHighContrast);
        }
        else
        {
            _telemetryGraphPanel.Visible = showGraphs;
        }

        _visualCaptionsPanel.Visible = HudMessagePolicy.ShouldShowVisualCaptions(
            _hudVisible, GameSettings.VisualCaptionsEnabled, paused, _visualCaptionsPanel.ActiveCount);
        if (_kneeboardPanel is not null)
        {
            _kneeboardPanel.Visible = _hudVisible && _kneeboardOpen && !paused;
        }
    }

    private void RestartMission()
    {
        ResumeBeforeTransition();
        LoadingScreen.Go("res://scenes/Main.tscn", LocalizationService.Tr("loading.restarting_mission"),
            LocalizationService.Tr("loading.building_world"));
    }

    private void ChangeMissionOrAircraft()
    {
        ResumeBeforeTransition();
        LaunchConfig.OpenSinglePlayerSetup = true;
        LoadingScreen.Go("res://scenes/Launcher.tscn", LocalizationService.Tr("loading.returning_menu"));
    }

    private void BackToMainMenu()
    {
        ResumeBeforeTransition();
        LoadingScreen.Go("res://scenes/Launcher.tscn", LocalizationService.Tr("loading.returning_menu"));
    }

    private static bool IsMenuOpenEvent(InputEvent @event)
    {
        if (@event is InputEventKey key && key.Pressed && !key.Echo)
        {
            return key.Keycode == Key.Escape || key.PhysicalKeycode == Key.Escape;
        }

        return @event is InputEventJoypadButton button && button.Pressed
            && Input.IsJoyKnown(button.Device)
            && button.ButtonIndex == JoyButton.Start;
    }

    private void ExitGame()
    {
        ResumeBeforeTransition();
        GetTree().Quit();
    }

    private async void CaptureInGameMenu(string path, bool confirmation)
    {
        _inGameMenu.Open();
        if (confirmation)
        {
            _inGameMenu.ShowConfirmationForScreenshot();
        }
        else if (HasUserFlag("--menu-settings"))
        {
            _inGameMenu.ShowSettingsForScreenshot();
        }

        await ToSignal(
            GetTree().CreateTimer(0.5, processAlways: true),
            SceneTreeTimer.SignalName.Timeout);
        await ToSignal(RenderingServer.Singleton, RenderingServer.SignalName.FramePostDraw);
        Image image = GetViewport().GetTexture().GetImage();
        string directory = System.IO.Path.GetDirectoryName(path) ?? ".";
        DirAccess.MakeDirRecursiveAbsolute(ProjectSettings.GlobalizePath(directory));
        Error error = image.SavePng(path);
        if (error != Error.Ok)
        {
            GD.PushError($"Menu screenshot failed: {error}");
        }

        GetTree().Quit();
    }


    public override void _UnhandledInput(InputEvent @event)
    {
        if (@event is InputEventKey debriefKey && debriefKey.Pressed && !debriefKey.Echo
            && (debriefKey.Keycode == Key.Tab || debriefKey.PhysicalKeycode == Key.Tab)
            && _sortieDebriefPanel is not null
            && !_inGameMenu.IsOpen
            && _mapEditor is not { IsEditing: true })
        {
            ToggleSortieDebrief();
            GetViewport().SetInputAsHandled();
            return;
        }

        if (IsMenuOpenEvent(@event))
        {
            if (_kneeboardPanel is { IsLargeOpen: true })
            {
                _kneeboardPanel.CloseLarge();
                GetViewport().SetInputAsHandled();
                return;
            }

            if (_sortieDebriefPanel is { IsOpen: true })
            {
                _sortieDebriefPanel.Close();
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

        if (_kneeboardPanel is { IsLargeOpen: true })
        {
            return;
        }

        if (_sortieDebriefPanel is { IsOpen: true })
        {
            return;
        }

        if (_mapEditor is { IsEditing: true })
        {
            return;
        }

        if (HandleGunnerUnhandledInput(@event))
        {
            GetViewport().SetInputAsHandled();
            return;
        }

        if (@event is InputEventMouseButton button)
        {
            if (button.ButtonIndex == MouseButton.Right)
            {
                // Capture while orbiting: relative motion is unbounded, so the
                // camera can spin through the nose-on view on any window size.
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

            if (button.ButtonIndex == MouseButton.WheelUp)
            {
                if (_cameraMode == CameraMode.Flyby)
                {
                    if (_flybyManualPositioned)
                    {
                        _flybyDistance = Mathf.Clamp(_flybyDistance - 3.0f, 10.0f, 180.0f);
                    }
                    else
                    {
                        _flybyFovOffsetDeg = Mathf.Clamp(_flybyFovOffsetDeg - 3.0f, -24.0f, 36.0f);
                    }
                }
                else
                {
                    _chaseDistance = Mathf.Clamp(_chaseDistance - 2.0f, 8.0f, 90.0f);
                }

                GetViewport().SetInputAsHandled();
            }
            else if (button.ButtonIndex == MouseButton.WheelDown)
            {
                if (_cameraMode == CameraMode.Flyby)
                {
                    if (_flybyManualPositioned)
                    {
                        _flybyDistance = Mathf.Clamp(_flybyDistance + 3.0f, 10.0f, 180.0f);
                    }
                    else
                    {
                        _flybyFovOffsetDeg = Mathf.Clamp(_flybyFovOffsetDeg + 3.0f, -24.0f, 36.0f);
                    }
                }
                else
                {
                    _chaseDistance = Mathf.Clamp(_chaseDistance + 2.0f, 8.0f, 90.0f);
                }

                GetViewport().SetInputAsHandled();
            }

            return;
        }

        if (@event is InputEventMouseMotion motion
            && Input.IsMouseButtonPressed(MouseButton.Right))
        {
            if (IsAutomatedCameraLocked())
            {
                return;
            }

            if (_cameraMode == CameraMode.Cockpit)
            {
                _cockpitLook.ApplyMouseDelta(motion.Relative.X, motion.Relative.Y);
            }
            else if (_cameraMode == CameraMode.Chase)
            {
                _chaseYaw = Mathf.Wrap(
                    _chaseYaw - motion.Relative.X * 0.004f, -Mathf.Pi, Mathf.Pi);
                _chasePitch = Mathf.Clamp(
                    _chasePitch + motion.Relative.Y * 0.15f, -12.0f, 85.0f);
            }
            else if (_cameraMode == CameraMode.Flyby)
            {
                EnsureFlybyManualPositioned();
                _flybyYawRad = Mathf.Wrap(
                    _flybyYawRad - motion.Relative.X * 0.004f, -Mathf.Pi, Mathf.Pi);
                _flybyPitchDeg = Mathf.Clamp(
                    _flybyPitchDeg + motion.Relative.Y * 0.15f, -35.0f, 75.0f);
            }
            else if (_cameraMode == CameraMode.Bombardier)
            {
                ApplyBombardierMouseDelta(motion.Relative.X, motion.Relative.Y);
            }
            else if (_cameraMode == CameraMode.Observer)
            {
                ApplyObserverMouseDelta(motion.Relative.X, motion.Relative.Y);
            }

            GetViewport().SetInputAsHandled();
        }
    }

}
