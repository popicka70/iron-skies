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
    private PilotGVisionOverlay? _pilotGVisionOverlay;

    private void ResetView()
    {
        if (!IsHeadTrackingBypassed())
        {
            _headTrackingModel.Recenter();
            if (GameSettings.HeadTrackingEnabled
                && _headTrackingModel.HasSample
                && !_headTrackingModel.IsPaused)
            {
                ShowHeadTrackStatus(LocalizationService.Tr("hud.head_tracking_recentered"));
            }
        }

        if (!_lockCockpitLook || _cameraMode != CameraMode.Cockpit)
        {
            _cockpitLook.Reset(
                _cameraMode == CameraMode.Cockpit
                    ? CockpitLookModel.DefaultCockpitPitchRadians
                    : 0.0);
        }
        ResetMpStationLook();
        _chaseYaw = 0.0f;
        _chasePitch = 15.0f;
        _chaseDistance = 30.0f;
    }

    private bool IsHeadTrackingBypassed() =>
        _serverMode
        || _headlessClient
        || _lockCockpitLook
        || _netTestRemaining > 0.0
        || _globeNetTest
        || _destructionNetTest;

    private void SyncHeadTrackingConfig()
    {
        bool active = GameSettings.HeadTrackingEnabled && !IsHeadTrackingBypassed();
        _headTrackingReceiver.Configure(active, GameSettings.HeadTrackingUdpPort);
        _headTrackingModel.Sampling = GameSettings.HeadTrackingSampling;
        if (!active)
        {
            _headTrackingModel.Reset();
        }
    }

    private void ShowHeadTrackStatus(string text, double seconds = 2.0)
    {
        if (_headTrackStatusLabel is null)
        {
            return;
        }

        _headTrackStatusLabel.Text = text;
        _headTrackStatusRemaining = seconds;
        _headTrackStatusLabel.Visible = _hudVisible;
    }

    private void ApplyCameraLook(double yaw, double pitch)
    {
        if (_cameraMode == CameraMode.Cockpit)
        {
            if (_lockCockpitLook)
            {
                return;
            }
            _cockpitLook.ApplyPanInput(yaw, pitch, PhysicsDt);
        }
        else if (_cameraMode is CameraMode.Gunner or CameraMode.Bombardier or CameraMode.Observer)
        {
            ApplyMpStationKeyLook(yaw, pitch);
        }
        else if (_cameraMode == CameraMode.Chase)
        {
            _chaseYaw = Mathf.Wrap(
                _chaseYaw + (float)(yaw * 1.5 * PhysicsDt), -Mathf.Pi, Mathf.Pi);
            _chasePitch = Mathf.Clamp(
                _chasePitch + (float)(pitch * 40.0 * PhysicsDt), -12.0f, 85.0f);
        }
    }

    /// <summary>
    /// Rebases the render frame on a 4 km crossing; see Main.UpdateRenderOrigin.
    /// </summary>
    private void UpdateRenderOrigin(bool force = false)
    {
        using PerfTrace.MainSpan span = PerfTrace.Span("render-origin");
        if (_localSim is null)
        {
            _pilotGVisionOverlay?.Reset();
            return;
        }

        double oldEast = _renderOrigin.East;
        double oldNorth = _renderOrigin.North;
        bool anchorRebased = UpdateMpUniversalAnchorAndZones(force);
        bool changed = _renderOrigin.Update(
            _localSim.State.Position.X, _localSim.State.Position.Y);
        if (!changed && !anchorRebased && !force)
        {
            return;
        }

        if (_worldRoot is not null)
        {
            _worldRoot.Position = _renderOrigin.WorldNodePosition;
        }

        if ((changed || anchorRebased) && !force)
        {
            StreamBudget.SuppressForRebase(additionalFrames: 1);
        }

        if (_renderOrigin.Globe is { } globe)
        {
            globe.Rebase(_renderOrigin.East, _renderOrigin.North);
            _clouds?.UpdateGlobe(
                globe, _renderOrigin.East, _renderOrigin.North,
                _viewRange?.OuterMeters ?? TerrainWorld.DefaultViewRangeMeters);
            _snapCamera = true;
        }
        _terrain?.SetRenderOrigin(_renderOrigin);

        if (!_globe && changed && _camera is not null)
        {
            _camera.GlobalPosition += new Vector3(
                (float)(oldEast - _renderOrigin.East),
                0.0f,
                (float)(_renderOrigin.North - oldNorth));
        }
    }

    private void UpdateCamera(double delta)
    {
        using PerfTrace.MainSpan span = PerfTrace.Span("camera");
        _flightAssist.UpdateIndicator(_hudVisible, _localSim is not null, _visualCaptionsPanel);
        if (_headTrackStatusLabel is not null && _visualCaptionsPanel is not null && _headTrackStatusRemaining > 0.0)
        {
            _headTrackStatusRemaining -= delta;
            if (_headTrackStatusRemaining <= 0.0 || !_hudVisible)
            {
                _headTrackStatusLabel.Visible = false;
            }
            else
            {
                Vector2 vp = GetViewport().GetVisibleRect().Size;
                _headTrackStatusLabel.Position = new Vector2(
                    vp.X * 0.5f - 180.0f, HudBottomStack.StatusTop(_visualCaptionsPanel.TopEdge(vp.Y)));
                _headTrackStatusLabel.Visible = true;
            }
        }

        if (_localSim is null)
        {
            _pilotGVisionOverlay?.Reset();
            return;
        }

        // Online outside-view lock (owner rule 2026-12-22 / ADR-0046 Pillar 7):
        // ONLY first-person interior stations are permitted online (Chase/Fly-By/Track/Top blocked).
        if (!IsAllowedOnlineCameraMode(_cameraMode))
        {
            _cameraMode = CameraMode.Cockpit;
        }

        bool showLegacyHud = _hasWelcome
            ? HudMessagePolicy.ShouldShowLegacyTelemetryText(_hudVisible, _debugHudTextVisible)
            : _hudVisible;
        _hud.Visible = showLegacyHud;
        bool cockpit = _cameraMode == CameraMode.Cockpit;
        if (!_serverMode && !_headlessClient)
        {
            if (_pilotGVisionOverlay is null)
            {
                _pilotGVisionOverlay = new PilotGVisionOverlay();
                AddChild(_pilotGVisionOverlay);
                _pilotGVisionOverlay.Build();
            }
            AirframeDamageState afVis = _localSim.AirframeDamage;
            _pilotGVisionOverlay.Step(
                _localSim.Telemetry.LoadFactorG,
                delta,
                cockpit,
                afVis.Pilot != PilotCondition.Ok,
                afVis.PilotHealth,
                afVis.PilotPainShock,
                afVis.IsPilotBleeding);
        }
        bool interiorStation = IsInInteriorCrewStation();
        if (_keyLegend is not null)
        {
            _keyLegend.Visible = _hudVisible && cockpit;
        }
        _camera.Near = interiorStation ? 0.05f : 1.0f;
        if (_cameraMode != _lastCameraMode)
        {
            _cockpitViewStabilizer.Reset();
            _lastCameraMode = _cameraMode;
        }
        _playerVisual.SetCockpitView(cockpit || IsMpSharedCockpitObserver());
        bool heroCockpit = cockpit && _playerVisual.HasActiveHeroCockpit;
        _crosshair.Visible = HudMessagePolicy.ShouldShowFallbackCrosshair(_hudVisible, cockpit, heroCockpit);
        if (_compassPanel is not null)
        {
            _compassPanel.Visible = _hasWelcome
                && HudMessagePolicy.ShouldShowCompassPanel(_hudVisible, _inGameMenu.IsOpen || GetTree().Paused);
        }
        if (cockpit)
        {
            bool wideDown = FlightInput.Pressed(FlightAction.CockpitFovWide)
                || HotasInput.Pressed(HotasButton.CockpitFovWide);
            bool normalDown = FlightInput.Pressed(FlightAction.CockpitFovNormal)
                || HotasInput.Pressed(HotasButton.CockpitFovNormal);
            bool zoomDown = FlightInput.Pressed(FlightAction.CockpitFovZoom)
                || HotasInput.Pressed(HotasButton.CockpitFovZoom);
            _cockpitFovModel.Update(
                GameSettings.CockpitFovControlMode,
                wideJustPressed: wideDown && !_prevFovWideKey,
                normalJustPressed: normalDown && !_prevFovNormalKey,
                zoomJustPressed: zoomDown && !_prevFovZoomKey,
                joystickAxisAvailable: HotasInput.IsAxisAvailable(HotasAxis.CockpitFov),
                joystickAxisValue: HotasInput.GetAxis(HotasAxis.CockpitFov),
                deltaSeconds: delta);
            _prevFovWideKey = wideDown;
            _prevFovNormalKey = normalDown;
            _prevFovZoomKey = zoomDown;
        }
        else
        {
            _prevFovWideKey = false;
            _prevFovNormalKey = false;
            _prevFovZoomKey = false;
        }
        _camera.Fov = cockpit ? (float)_cockpitFovModel.CurrentFovDegrees : 72.0f;
        if (_enginePanel is not null)
        {
            bool inHeroCockpit = cockpit && heroCockpit;
            _enginePanel.Visible = _hasWelcome && cockpit
                && HudMessagePolicy.ShouldShowEnginePanel(
                    _hudVisible, _enginePanelVisible, _inGameMenu.IsOpen || GetTree().Paused, inHeroCockpit);
        }
        if (_telemetryGraphPanel is not null)
        {
            bool showGraphs = _hasWelcome
                && HudMessagePolicy.ShouldShowTelemetryGraphs(
                    _hudVisible, _telemetryGraphsVisible, _inGameMenu.IsOpen || GetTree().Paused);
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
        }
        if (_visualCaptionsPanel is not null)
        {
            _visualCaptionsPanel.Visible = _hasWelcome
                && HudMessagePolicy.ShouldShowVisualCaptions(
                    _hudVisible, GameSettings.VisualCaptionsEnabled,
                    _inGameMenu.IsOpen || GetTree().Paused, _visualCaptionsPanel.ActiveCount);
        }

        Transform3D aircraftXform = _hasLocalRenderTransform
            ? _localRenderTransform
            : _playerVisual.GlobalTransform;
        Vector3 position = aircraftXform.Origin;
        Basis basis = aircraftXform.Basis;
        Vector3 forward = -basis.Z;
        Vector3 up = basis.Y;

        if (_cameraMode == CameraMode.Top)
        {
            _camera.GlobalPosition = position + new Vector3(0.0f, 700.0f, 0.0f);
            _camera.LookAt(position, new Vector3(0.0f, 0.0f, -1.0f));
            return;
        }

        if (_cameraMode == CameraMode.Gunner)
        {
            UpdateMpGunnerCamera(delta, position, basis);
            return;
        }

        if (_cameraMode == CameraMode.Bombardier)
        {
            UpdateMpBombardierCamera(delta, position, basis);
            return;
        }

        if (_cameraMode == CameraMode.Observer)
        {
            UpdateMpObserverCamera(delta, position, basis);
            return;
        }

        HideMpCrewOverlays();
        if (_cameraMode == CameraMode.Cockpit)
        {
            // Same eye table as single player (Main.UpdateCamera).
            (float eyeX, float eyeY, float eyeZ) =
                SpitfireCockpitMotionModel.GetPilotEyeDatum(_localSim.Definition.Id, heroCockpit);
            Vector3 seat = basis * new Vector3(eyeX, eyeY, eyeZ);
            HeadTrackingPose headPose = default;
            if (GameSettings.HeadTrackingEnabled && !IsHeadTrackingBypassed())
            {
                _headTrackingReceiver.DrainInto(_headTrackingModel);
                headPose = _headTrackingModel.Evaluate(
                    OpenTrackUdpReceiver.GetTimestampSeconds(),
                    CockpitHeadBox.ForAircraftId(_localSim.Definition.Id),
                    GameSettings.HeadTrackingTranslationEnabled,
                    GameSettings.HeadTrackingRollEnabled);
            }

            if (headPose.IsActive)
            {
                seat += basis.X * (float)headPose.OffsetXM
                    + basis.Y * (float)headPose.OffsetYM
                    + basis.Z * (float)headPose.OffsetZM;
            }

            _cockpitViewStabilizer.Reset();
            Basis viewBasis = basis;

            float cockpitYawRad = headPose.IsActive ? (float)headPose.YawRad : (float)_cockpitLook.YawRadians;
            float cockpitPitchRad = headPose.IsActive ? (float)headPose.PitchRad : (float)_cockpitLook.PitchRadians;
            Basis look = viewBasis.Rotated(viewBasis.Y, cockpitYawRad);
            look = look.Rotated(look.X, cockpitPitchRad);
            if (headPose.IsActive && headPose.RollRad != 0.0)
            {
                look = look.Rotated(look.Z, (float)headPose.RollRad);
            }
            // Armoured windscreen periscope lift (shared with single player; see ArmoredWindscreenView).
            Basis toLocal = basis.Transposed();
            Vector3 glassOffset = _armoredWindscreenView.Evaluate(
                _playerVisual, _localSim.Definition.Id, toLocal * seat, toLocal * -look.Z);
            seat += basis * glassOffset;
            ApplyClientCockpitShockJolt(ref look, ref seat, basis);
            _playerVisual.SetCockpitPanelOffset(glassOffset);
            _camera.GlobalTransform = new Transform3D(look, position + seat);
            _playerVisual.SetCockpitCamera(look, basis, seat);
            return;
        }

        float pitchRad = Mathf.DegToRad(_chasePitch);
        Vector3 backDir = basis.Z.Rotated(Vector3.Up, _chaseYaw).Normalized();
        Vector3 desired = position
            + backDir * (_chaseDistance * Mathf.Cos(pitchRad))
            + up * (_chaseDistance * Mathf.Sin(pitchRad));
        double ground = _map.HeightAt(
            _renderOrigin.AbsoluteEast(desired.X),
            _renderOrigin.AbsoluteNorth(desired.Z));
        desired.Y = Mathf.Max(desired.Y, (float)ground + 3.0f);
        float smoothing = 1.0f - Mathf.Exp(-6.0f * (float)delta);
        Vector3 smoothed = _snapCamera
            ? desired
            : _camera.GlobalPosition.Lerp(desired, smoothing);
        _snapCamera = false;
        double smoothedGround = _map.HeightAt(
            _renderOrigin.AbsoluteEast(smoothed.X),
            _renderOrigin.AbsoluteNorth(smoothed.Z));
        smoothed.Y = Mathf.Max(smoothed.Y, (float)smoothedGround + 2.0f);
        _camera.GlobalPosition = smoothed;
        _camera.LookAt(position + forward * 8.0f, up);
    }

    private void UpdateHud()
    {
        using PerfTrace.MainSpan span = PerfTrace.Span("hud");
        _hudText.Clear();
        _hudText.Append("Iron Skies — Multiplayer\n");
        _hudText.Append("Theatre   ").Append(_map.Meta.Name).Append('\n');

        if (_client is null || !_client.Connected)
        {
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
            _hudText.Append(LocalizationService.Tr("mp.connecting_to", _serverAddress, _port)).Append("\n\n");
            _hudText.Append(
                "W/S throttle   arrows pitch/roll   A/D rudder   Space fire   X extinguish");
            _hud.Text = _hudText.ToString();
            return;
        }

        if (!_hasWelcome || _localSim is null)
        {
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
            _hudText.Append(LocalizationService.Tr("mp.waiting_for_spawn")).Append('\n');
            _hud.Text = _hudText.ToString();
            return;
        }

        if (_hud.Visible)
        {
            _hudText.Append("Player ").Append((int)_localId)
                .Append("   Snapshots ").Append(_snapshotCount)
                .Append("   Players ").Append(_remotes.Count + 1)
                .Append("   Stick ").Append(HotasInput.Summary()).Append('\n');
            _hudText.Append("Speed     ").Append((_localSim.Telemetry.SpeedMs * 1.94384).ToString("F0"))
                .Append(" kt   Altitude ").Append((_localSim.State.AltitudeMeters * 3.28084).ToString("F0"))
                .Append(" ft\n");
            _hudText.Append("Health    ").Append(_localSim.Health.ToString("F0")).Append("   ")
                .Append(_localSim.Telemetry.OnGround ? "ON GROUND" : "AIRBORNE").Append('\n');
            _hudText.Append("Trim      E ")
                .Append(FormatTrim(_localSim.Definition.Trim.Elevator, _trimElevator))
                .Append("  A ")
                .Append(FormatTrim(_localSim.Definition.Trim.Aileron, _trimAileron))
                .Append("  R ")
                .Append(FormatTrim(_localSim.Definition.Trim.Rudder, _trimRudder))
                .Append('\n');
            _storeHud.AppendTo(_hudText);

            DamageModel damage = _localSim.Damage;
            if (damage.EnginePowerScale < 0.99 || damage.ControlScale < 0.99
                || damage.FuelLeakKgPerSecond > 0.0)
            {
                _hudText.Append("Damage    Engine ")
                    .Append((damage.EnginePowerScale * 100.0).ToString("F0"))
                    .Append("%   Controls ")
                    .Append((damage.ControlScale * 100.0).ToString("F0")).Append('%');
                if (damage.FuelLeakKgPerSecond > 0.0)
                {
                    _hudText.Append("   Fuel leak ")
                        .Append(damage.FuelLeakKgPerSecond.ToString("F1")).Append(" kg/s");
                }

                _hudText.Append('\n');
            }

            AirframeDamageState localAf = _localSim.AirframeDamage;
            PilotHealthStatus localPilotStatus = localAf.PilotStatus;
            bool localPilotInjured = localPilotStatus != PilotHealthStatus.Healthy;
            if (damage.EngineSeized || damage.Fire > 0.15 || localPilotInjured || damage.TrimJammed
                || damage.RudderJammed || damage.AileronJammed || damage.ElevatorJammed)
            {
                _hudText.Append("Status    ");
                if (localPilotStatus == PilotHealthStatus.Incapacitated) _hudText.Append("PILOT KIA   ");
                else if (localPilotStatus == PilotHealthStatus.SeverelyWounded)
                {
                    _hudText.Append("PILOT CRIT ").Append((localAf.PilotHealth * 100.0).ToString("F0"))
                        .Append(localAf.IsPilotBleeding ? "% BLEEDING   " : "%   ");
                }
                else if (localPilotStatus == PilotHealthStatus.Wounded)
                {
                    _hudText.Append("PILOT WOUNDED ").Append((localAf.PilotHealth * 100.0).ToString("F0"))
                        .Append(localAf.IsPilotBleeding ? "% BLEEDING   " : "%   ");
                }
                if (damage.EngineSeized)
                {
                    _hudText.Append("ENGINE SEIZED   ");
                }

                if (damage.Fire > 0.15)
                {
                    _hudText.Append("FIRE   ");
                }

                if (damage.TrimJammed) _hudText.Append("TRIM JAM   ");
                if (damage.RudderJammed) _hudText.Append("RUDDER JAM   ");
                if (damage.AileronJammed) _hudText.Append("AILERON JAM   ");
                if (damage.ElevatorJammed) _hudText.Append("ELEVATOR JAM");
                _hudText.Append('\n');
            }

            foreach (RemotePlayer remote in _remotes.Values)
            {
                _hudText.Append("Bandit ").Append((int)remote.Current.PlayerId)
                    .Append(": ").Append(remote.Current.Health.ToString("F0")).Append("   ");
            }

            _hud.Text = _hudText.ToString();
        }

        Vector2 viewport = GetViewport().GetVisibleRect().Size;
        if (_compassPanel is not null)
        {
            double mpHeadingDeg = _localGlobe is { } mpGlobe
                ? HudCompassModel.WrapDegrees(mpGlobe.TrueHeading / GlobeGeodesy.Degrees)
                : HudCompassModel.HeadingDegreesFromEnuOrientation(_localSim.State.Orientation);
            double? mpHomeBearingDeg = _localGlobe is null
                ? HudCompassModel.HomeBearingDegreesFromEnu(
                    _localSim.State.Position, Airfield.East, Airfield.North)
                : null;
            _compassPanel.SyncFrom(
                mpHeadingDeg,
                mpHomeBearingDeg,
                GameSettings.HudScale,
                viewport,
                GameSettings.ColorVision,
                GameSettings.HudHighContrast);
        }
        if (_keyLegend is not null)
        {
            float legendScale = Mathf.Clamp(GameSettings.HudScale, 0.8f, 1.3f);
            _keyLegend.Scale = new Vector2(legendScale, legendScale);
            _keyLegend.Position = new Vector2(
                18.0f,
                Mathf.Max(12.0f, viewport.Y - 24.0f * legendScale));
        }
        _enginePanel?.SyncFrom(
            _localSim,
            in _lastAppliedControls,
            GameSettings.HudScale,
            viewport,
            GameSettings.ColorVision,
            GameSettings.HudHighContrast);

        if (_visualCaptionsPanel is not null)
        {
            bool healthDropped = !double.IsNaN(_prevLocalHealth) && _localSim.Health < _prevLocalHealth - 0.5;
            _prevLocalHealth = _localSim.Health;
            double captionDt = _captionDeltaAccum;
            _captionDeltaAccum = 0.0;
            _visualCaptionsPanel.SyncFrom(
                _localSim,
                _enginePanel?.GaugeModel,
                healthDropped,
                captionDt,
                GameSettings.HudScale,
                GameSettings.UiTextScale,
                viewport,
                GameSettings.ColorVision,
                GameSettings.HudHighContrast);
            _visualCaptionsPanel.Visible = _hasWelcome
                && HudMessagePolicy.ShouldShowVisualCaptions(
                    _hudVisible, GameSettings.VisualCaptionsEnabled,
                    _inGameMenu.IsOpen || GetTree().Paused, _visualCaptionsPanel.ActiveCount);
        }

        bool dead = _localSim.Health <= 0.0 || _localSim.AirframeDamage.IsPilotKilled;
        if (_hudVisible && dead)
        {
            _message.Visible = true;
            _message.Size = new Vector2(640.0f, 44.0f);
            _message.Position = new Vector2((viewport.X - 640.0f) * 0.5f, viewport.Y * 0.46f);
            _message.Text = LocalizationService.Tr(
                _localSim.AirframeDamage.IsPilotKilled
                    ? "hud.banner.pilot_killed_respawning"
                    : "hud.banner.shot_down_respawning");
            _message.AddThemeColorOverride("font_color", UiAccessibility.ToColor(GameSettings.CurrentPalette.Danger));
        }
        else if (_hudVisible && TryFormatActiveOperationDebriefBanner(out string debriefBanner))
        {
            float hudScale = Mathf.Clamp(GameSettings.HudScale, 0.8f, 1.6f);
            float bannerW = MathF.Min(viewport.X - 40.0f, 1080.0f);
            _message.Visible = true;
            _message.Size = new Vector2(bannerW, 44.0f);
            _message.Position = new Vector2((viewport.X - bannerW) * 0.5f, 84.0f * hudScale);
            _message.Text = debriefBanner;
            _message.AddThemeColorOverride("font_color", UiAccessibility.ToColor(GameSettings.CurrentPalette.Caution));
        }
        else if (_hudVisible && TryFormatBlitzArrivalToast(out string blitzToast))
        {
            float hudScale = Mathf.Clamp(GameSettings.HudScale, 0.8f, 1.6f);
            float bannerW = MathF.Min(viewport.X - 40.0f, 1080.0f);
            _message.Visible = true;
            _message.Size = new Vector2(bannerW, 44.0f);
            _message.Position = new Vector2((viewport.X - bannerW) * 0.5f, 84.0f * hudScale);
            _message.Text = blitzToast;
            _message.AddThemeColorOverride("font_color", UiAccessibility.ToColor(GameSettings.CurrentPalette.Accent));
        }
        else
        {
            _message.Visible = false;
        }
    }

    private static string FormatTrim(bool fitted, double value) =>
        fitted ? value.ToString("+0.00;-0.00;0.00") : "—";

    private async void CaptureScreenshot(string path)
    {
        await ToSignal(RenderingServer.Singleton, RenderingServer.SignalName.FramePostDraw);
        Image image = GetViewport().GetTexture().GetImage();
        Error error = image.SavePng(path);
        if (error == Error.Ok)
        {
            GD.Print($"Screenshot written to {path}");
        }
        else
        {
            GD.PushError($"Screenshot failed: {error}");
        }

        GetTree().Quit();
    }

}
