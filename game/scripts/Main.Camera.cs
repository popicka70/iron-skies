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
    private void BuildCamera()
    {
        _camera = new Camera3D
        {
            Fov = 72.0f,
            Near = IsInteriorCrewStationMode(_cameraMode) ? 0.05f : 1.0f,
            Far = MaxViewDistance,
        };
        AddChild(_camera);
        _camera.MakeCurrent();
    }

    private void EnsureFlybyManualPositioned()
    {
        if (_flybyManualPositioned)
        {
            return;
        }

        _flybyManualPositioned = true;
        if (_hasLastFlybyPose)
        {
            Vec3 rel = _lastFlybyPose.PositionEnu - _lastFlybyPose.LookTargetEnu;
            double horiz = System.Math.Sqrt(rel.X * rel.X + rel.Y * rel.Y);
            _flybyYawRad = horiz > 1e-6 ? MathF.Atan2((float)rel.Y, (float)rel.X) : 0.0f;
            _flybyPitchDeg = Mathf.Clamp(
                Mathf.RadToDeg(MathF.Atan2((float)rel.Z, MathF.Max((float)horiz, 1e-3f))),
                -35.0f, 75.0f);
            _flybyDistance = Mathf.Clamp((float)rel.Length, 10.0f, 180.0f);
        }
        else
        {
            _flybyYawRad = 0.0f;
            _flybyPitchDeg = 8.0f;
            _flybyDistance = 28.0f;
        }
    }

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

        if (!IsAutomatedCameraLocked() || _cameraMode != CameraMode.Cockpit)
        {
            _cockpitLook.Reset(
                _cameraMode == CameraMode.Cockpit
                    ? CockpitLookModel.DefaultCockpitPitchRadians
                    : 0.0);
        }
        _chaseYaw = 0.0f;
        _chasePitch = 15.0f;
        _chaseDistance = 26.0f;
        _seatHeight = 0.72f;
        _flybyState.Reset();
        _hasCinemaSmoothedUp = false;
        _hasLastFlybyPose = false;
        _flybyManualPositioned = false;
        _flybyYawRad = 0.0f;
        _flybyPitchDeg = 0.0f;
        _flybyDistance = 28.0f;
        _flybyFovOffsetDeg = 0.0f;
        _trackState.Reset();
        ResetTrackCinemaTargetHysteresis();
        _hasCinemaSmoothedUp = false;
        _bombardierLookYawRad = 0.0;
        _bombardierLookPitchRad = 0.0;
        _observerLookYawRad = 0.0;
        _observerLookPitchRad = 0.0;
    }

    private bool IsAutomatedCameraLocked() =>
        _lockCockpitLook
        || _benchmarkMode
        || _warmupTest
        || _perfBox
        || _traversalTest
        || _structuresTest
        || _forestsTest
        || _takeoffTest
        || _missionTest
        || _strikeTest
        || _gunnerTest
        || _formationTest
        || _destructionTest
        || _detonationShowcaseDir is not null
        || _detonationBench
        || _bridgeDamTest
        || _bridgeDamVisualProof
        || _damageTest
        || _camFixedOffset.HasValue
        || _chaseSwayEnabled
        || _chaseOrbitRateDegPerSec != 0.0f
        || _cockpitLookKeyframes.Length > 0
        || _cockpitLookSway.HasValue
        || _cockpitFixateOffset.HasValue
        || _cockpitFixateLatLon.HasValue;

    private bool IsHeadTrackingBypassed() => IsAutomatedCameraLocked();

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
        if (IsAutomatedCameraLocked() || _screenshotPath is not null)
        {
            return;
        }

        if (_cameraMode == CameraMode.Cockpit)
        {
            _cockpitLook.ApplyPanInput(yaw, pitch, PhysicsDt);
        }
        else if (_cameraMode == CameraMode.Chase)
        {
            _chaseYaw = Mathf.Wrap(
                _chaseYaw + (float)(yaw * 1.5 * PhysicsDt), -Mathf.Pi, Mathf.Pi);
            _chasePitch = Mathf.Clamp(
                _chasePitch + (float)(pitch * 40.0 * PhysicsDt), -12.0f, 85.0f);
        }
        else if (_cameraMode == CameraMode.Flyby)
        {
            if (System.Math.Abs(yaw) > 1e-6 || System.Math.Abs(pitch) > 1e-6)
            {
                EnsureFlybyManualPositioned();
                _flybyYawRad = Mathf.Wrap(
                    _flybyYawRad + (float)(yaw * 1.5 * PhysicsDt), -Mathf.Pi, Mathf.Pi);
                _flybyPitchDeg = Mathf.Clamp(
                    _flybyPitchDeg + (float)(pitch * 40.0 * PhysicsDt), -35.0f, 75.0f);
            }
        }
        else if (_cameraMode == CameraMode.Bombardier)
        {
            ApplyBombardierLook(yaw, pitch);
        }
        else if (_cameraMode == CameraMode.Gunner)
        {
            ApplyGunnerKeyLook(yaw, pitch);
        }
        else if (_cameraMode == CameraMode.Observer)
        {
            ApplyObserverLook(yaw, pitch);
        }
    }

    /// <summary>
    /// Rebases the render frame when the player crosses a 4 km cell. Static geometry
    /// moves with one parent node and the terrain shader rects are re-expressed in the
    /// new render space. The camera is placed rigidly from the sim state afterwards, so
    /// it does not need shifting here.
    /// </summary>
    private void UpdateRenderOrigin(bool force = false)
    {
        using PerfTrace.MainSpan span = PerfTrace.Span("render-origin");
        bool anchorRebased = false;
        if (_renderOrigin.Globe is { Mode: GlobeCoordinateMode.UniversalTangent } uGlobe)
        {
            if (_renderOrigin.UpdateAnchorIfNeeded(_sim.State.Position.X, _sim.State.Position.Y, out GlobeTangentAnchor newAnchor))
            {
                anchorRebased = true;
                _globeFlight?.RebaseAnchor(newAnchor, _sim.State);
                CloudFields.ActiveUniversalAnchor = newAnchor;
                _terrain?.BeginUniversalAnchorRebase();
                ReprojectUniversalAirfieldsForAnchor(newAnchor);
                _groundClutter?.OnUniversalAnchorRebased();
            }
            else
            {
                CloudFields.ActiveUniversalAnchor = uGlobe.Anchor;
            }
            UpdateUniversalRegionalZonesFromCurrentSim(force: anchorRebased || force);
        }

        bool changed = _renderOrigin.Update(
            _sim.State.Position.X, _sim.State.Position.Y);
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
        }
        _terrain?.SetRenderOrigin(_renderOrigin);
    }

    private void UpdateCamera(double delta = 0.0)
    {
        using PerfTrace.MainSpan span = PerfTrace.Span("camera");
        UpdateHeadTrackStatusOverlay(delta);

        bool inBombBayView = _cameraMode == CameraMode.BombBay
            && !(_camFixedOffset.HasValue
                && PromoCameraModel.ShouldCutBombBayToImpact(_tick * PhysicsDt + _viewTimeOffset, _bombBayCutAtSec));
        _camera.Near = IsInteriorCrewStationMode(_cameraMode) ? 0.05f : inBombBayView ? 0.08f : 1.0f;
        if (_cameraMode != _lastCameraMode)
        {
            _cockpitViewStabilizer.Reset();
            if (_lastCameraMode is CameraMode.Gunner or CameraMode.Observer)
            {
                HideGunnerSightOverlay();
            }
            if (IsNonPilotCrewStationMode(_lastCameraMode) && !IsNonPilotCrewStationMode(_cameraMode))
            {
                _activeCrewStationIndex = _crewManifest?.PilotStationIndex ?? 0;
                if (_cameraMode != CameraMode.BombBay)
                {
                    NotifyReturnedToPilotSeat();
                }
            }
            _lastCameraMode = _cameraMode;
            SyncMouseModeForActiveView();
        }
        bool cockpit = _cameraMode == CameraMode.Cockpit;
        bool nonPilotStation = IsNonPilotCrewStationMode(_cameraMode);
        bool cinemaCamera = _cameraMode is CameraMode.Flyby or CameraMode.Track;
        if (nonPilotStation)
        {
            ResolveActiveCrewStationVisualTarget(out string? stationId, out bool usesSharedCockpit);
            _aircraft.SetActiveCrewStation(stationId, isFirstPersonStation: stationId is not null, usesSharedCockpit: usesSharedCockpit);
        }
        else
        {
            _aircraft.SetActiveCrewStation(null, isFirstPersonStation: false);
            _aircraft.SetCockpitView(cockpit, _useHeroCockpit);
        }
        bool heroCockpit = cockpit && _aircraft.HasActiveHeroCockpit;
        _crosshair.Visible = HudMessagePolicy.ShouldShowFallbackCrosshair(_hudVisible, cockpit, heroCockpit);
        _cockpitPanel.Visible = _hudVisible && cockpit && (!heroCockpit || _forceCockpitOverlay);
        UpdateEnginePanelVisibility(cockpit && heroCockpit);
        UpdateCinemaCameraBadge(cinemaCamera);
        if (_cockpitLight is not null)
        {
            bool showFallbackLight = cockpit && !heroCockpit;
            _cockpitLight.Visible = showFallbackLight;
            if (showFallbackLight)
            {
                bool night = SkyAtmosphereModel.Current.SunElevationDegrees <= 0.0f;
                _cockpitLight.LightColor = night
                    ? new Color(0.70f, 0.94f, 0.72f)
                    : new Color(1.0f, 0.92f, 0.80f);
                _cockpitLight.LightEnergy = night ? 0.50f : 0.30f;
            }
        }

        // A scripted strike-test shot overrides the chase camera in the half second before
        // its capture tick (spec 0011 S5b rework goal 2).
        UpdateStrikeShotCamera();
        // A scripted gunner-test shot overrides it the same way (spec 0011 S2b goal 4).
        UpdateGunnerShotCamera();
        if (TryApplyDiagnosticOrFixedCameraOverride(delta))
        {
            return;
        }

        UpdateCockpitFovInput(cockpit, delta);
        _camera.Fov = cockpit ? (float)_cockpitFovModel.CurrentFovDegrees : 72.0f;

        if (_cameraMode == CameraMode.Top)
        {
            StepCockpitCameraImpulse(delta, inCockpit: false);
            Vector3 target = SimBridge.ToGodot(_viewPosition, _renderOrigin);
            _camera.GlobalPosition = target + new Vector3(0.0f, 700.0f, 0.0f);
            _camera.LookAt(target, new Vector3(0.0f, 0.0f, -1.0f));
            return;
        }

        if (_cameraMode == CameraMode.Flyby)
        {
            UpdateFlybyCamera(delta);
            return;
        }

        if (_cameraMode == CameraMode.Track)
        {
            UpdateTrackCamera(delta);
            return;
        }

        if (_cameraMode == CameraMode.BombBay)
        {
            UpdateBombBayCamera(delta);
            return;
        }

        if (_cameraMode == CameraMode.Bombardier)
        {
            UpdateBombardierCamera(delta);
            return;
        }

        if (_cameraMode == CameraMode.Gunner)
        {
            UpdateGunnerCamera(delta);
            return;
        }

        if (_cameraMode == CameraMode.Observer)
        {
            UpdateObserverCamera(delta);
            return;
        }

        if (_cameraMode == CameraMode.Cockpit)
        {
            UpdateCockpitCamera(delta, heroCockpit);
            return;
        }

        UpdateChaseCamera(delta);
    }

    private void UpdateHeadTrackStatusOverlay(double delta)
    {
        _flightAssist.UpdateIndicator(_hudVisible, FlightAidsAvailable, _visualCaptionsPanel);
        if (_headTrackStatusLabel is not null && _headTrackStatusRemaining > 0.0)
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
    }

    private bool TryApplyDiagnosticOrFixedCameraOverride(double delta)
    {
        if (_screenshotTarget is null && _screenshotLook is { } lookAt && _spawnSet && _spawnAltitude > 0)
        {
            double radians = lookAt.Heading * Math.PI / 180.0;
            double te = _spawnEast + Math.Sin(radians) * lookAt.Distance;
            double tn = _spawnNorth + Math.Cos(radians) * lookAt.Distance;
            _screenshotTarget = new Vec3(te, tn, _ground.HeightAt(te, tn));
        }
        if (_screenshotOffsetCam is { } offCam && _screenshotOffsetTarget is { } offTgt)
        {
            double fwdE = Math.Sin(_resolvedStartHeadingRad);
            double fwdN = Math.Cos(_resolvedStartHeadingRad);
            double rightE = fwdN;
            double rightN = -fwdE;
            double camE = _resolvedStartEast + offCam.East * rightE + offCam.North * fwdE;
            double camN = _resolvedStartNorth + offCam.East * rightN + offCam.North * fwdN;
            double tgtE = _resolvedStartEast + offTgt.X * rightE + offTgt.Y * fwdE;
            double tgtN = _resolvedStartNorth + offTgt.X * rightN + offTgt.Y * fwdN;
            Vec3 camEnu = new(camE, camN, _ground.HeightAt(camE, camN) + offCam.Up);
            Vec3 tgtEnu = new(tgtE, tgtN, _ground.HeightAt(tgtE, tgtN) + offTgt.Z);
            Vector3 camUp = _renderOrigin.Globe is { } gr
                ? gr.Orientation(camEnu, Basis.Identity).Y
                : Vector3.Up;
            _camera.Fov = offCam.Fov;
            _camera.GlobalPosition = SimBridge.ToGodot(camEnu, _renderOrigin);
            _camera.LookAt(SimBridge.ToGodot(tgtEnu, _renderOrigin), camUp);
            return true;
        }
        if (_screenshotTarget is { } fixedTarget && _spawnSet && _spawnAltitude > 0)
        {
            _camera.Fov = 70.0f;
            _camera.GlobalPosition = SimBridge.ToGodot(
                new Vec3(_spawnEast, _spawnNorth, _spawnAltitude), _renderOrigin);
            _camera.LookAt(SimBridge.ToGodot(fixedTarget, _renderOrigin), Vector3.Up);
            return true;
        }
        if (_audioFlybyCamEnu is { } flybyCamEnu)
        {
            _camera.Fov = 55.0f;
            _camera.GlobalPosition = SimBridge.ToGodot(flybyCamEnu, _renderOrigin);
            _camera.LookAt(SimBridge.ToGodot(_audioFlybyLookEnu, _renderOrigin), Vector3.Up);
            return true;
        }
        if (_camPosOverride is not null && _camTargetOverride is not null)
        {
            _camera.Fov = _camFovOverride ?? 72.0f;
            _camera.GlobalPosition = _camPosOverride.Value;
            _camera.LookAt(_camTargetOverride.Value, Vector3.Up);
            return true;
        }
        if (TryUpdateLivingWorldShowcaseCamera(delta))
        {
            return true;
        }
        if (_camFixedOffset is { } fx)
        {
            StepCockpitCameraImpulse(delta, inCockpit: false);
            _aircraft.SetCockpitView(false, _useHeroCockpit);
            _aircraft.SetCockpitPanelOffset(Vector3.Zero);
            if (!_camFixedAnchorInitialized)
            {
                Vec3 acPos = _viewPosition;
                Vec3 upDir = _globe
                    ? CameraCinemaModel.ComputeGlobeLocalUpFromEcef(acPos)
                    : Vec3.UnitZ;
                Vec3 rawFwd = _viewOrientation.Rotate(Vec3.UnitX);
                Vec3 horizFwd = (rawFwd - upDir * rawFwd.Dot(upDir)).NormalizedOrZero();
                if (horizFwd.LengthSquared < 1e-6)
                {
                    horizFwd = Vec3.UnitY;
                }
                Vec3 horizRight = Vec3.Cross(horizFwd, upDir).NormalizedOrZero();
                if (horizRight.LengthSquared < 1e-6)
                {
                    horizRight = Vec3.UnitX;
                }

                Vec3 anchor = acPos
                    + horizRight * fx.RightM
                    + horizFwd * fx.FwdM
                    + upDir * fx.UpOffsetM;
                if (!_globe)
                {
                    double g = SampleCinemaGroundHeight(anchor.X, anchor.Y);
                    anchor = new Vec3(anchor.X, anchor.Y, System.Math.Max(anchor.Z, g + 12.0));
                }
                _camFixedAnchorPos = anchor;
                _camFixedSpawnRight = horizRight;
                _camFixedSpawnFwd = horizFwd;
                _camFixedSpawnUp = upDir;
                _camFixedAnchorInitialized = true;
            }

            if (_cameraMode == CameraMode.BombBay
                && !PromoCameraModel.ShouldCutBombBayToImpact(_tick * PhysicsDt + _viewTimeOffset, _bombBayCutAtSec))
            {
                return false;
            }

            Vec3 desiredLook = _viewPosition;
            if (_camFixedTrackBombs)
            {
                if (_camFixedImpactCount > 0)
                {
                    Vec3 anchorUp = _globe
                        ? CameraCinemaModel.ComputeGlobeLocalUpFromEcef(_camFixedAnchorPos)
                        : Vec3.UnitZ;
                    desiredLook = _camFixedImpactSum * (1.0 / _camFixedImpactCount) + anchorUp * 18.0;
                    if (_camFixedPostPan is { } pan && _camFixedFirstImpactTick >= 0)
                    {
                        double elapsedSinceImpactSec = Math.Max(0.0, (_tick - _camFixedFirstImpactTick) * PhysicsDt);
                        double panAlpha = CameraCinemaModel.ComputeSmoothPanAlpha(
                            elapsedSinceImpactSec, pan.DelaySec, pan.DurSec);
                        if (panAlpha > 0.0)
                        {
                            desiredLook += _camFixedSpawnRight * (pan.RightM * panAlpha)
                                + _camFixedSpawnFwd * (pan.FwdM * panAlpha)
                                + _camFixedSpawnUp * (pan.UpM * panAlpha);
                        }
                    }
                }
                else if (_sim.Stores.FallingCount > 0)
                {
                    Vec3 bombSum = Vec3.Zero;
                    int bombCount = _sim.Stores.FallingCount;
                    for (int i = 0; i < bombCount; i++)
                    {
                        bombSum += _sim.Stores.FallingPositionAt(i);
                    }
                    desiredLook = bombSum * (1.0 / bombCount);
                }
            }

            CameraCinemaPose fixedPose = CameraCinemaModel.StepFixedVantageCamera(
                ref _camFixedState,
                _camFixedAnchorPos,
                desiredLook,
                fx.FovDeg,
                delta,
                _camFixedTrackBombs ? 0.28 : 0.10);
            ApplyCinemaCameraPose(in fixedPose, delta);
            return true;
        }

        // --perf-box: a fixed camera behind and above the box so every aircraft is in view
        // (the draw-call measurement must see the whole formation). It follows the leader,
        // so the box stays framed as it flies. The 640 m stand-off keeps all aircraft inside
        // the LOD0/1/2 band (none reaches the 1,500 m impostor), matching the 36 + 16
        // gallery measurement.
        if (_perfBox && _bombers.Count > 0)
        {
            int leadIndex = _bomberFormation?.LeaderIndex is int li
                && li >= 0 && li < _bombers.Count
                ? li
                : 0;
            Basis leadBasis = SimBridge.ToGodot(_bombers[leadIndex].Sim.State.Orientation);
            Vector3 leadPos = SimBridge.ToGodot(
                _bombers[leadIndex].Sim.State.Position, _renderOrigin);
            _camera.Fov = 50.0f;
            // 3/4 front-side gallery view (matches the original 36 + 16 measurement):
            // the box recedes diagonally so the far half is frustum-culled / at the
            // impostor band, as in the gallery, instead of the all-visible worst case.
            Vector3 centre = leadPos + leadBasis.Z * 240.0f;
            _camera.GlobalPosition = centre + leadBasis.X * 165.0f
                + leadBasis.Z * 150.0f + Vector3.Up * 70.0f;
            _camera.LookAt(centre, Vector3.Up);
            return true;
        }

        return false;
    }

    private void UpdateCockpitFovInput(bool cockpit, double delta)
    {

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
    }

    private void UpdateFlybyCamera(double delta)
    {
            StepCockpitCameraImpulse(delta, inCockpit: false);
            _aircraft.SetCockpitPanelOffset(Vector3.Zero);
            Vec3 acPos = _viewPosition;
            CinemaAircraftInput acInput = new(
                PositionEnu: acPos,
                VelocityEnu: _viewVelocity,
                ForwardEnu: _viewOrientation.Rotate(Vec3.UnitX),
                RightEnu: _viewOrientation.Rotate(Vec3.UnitY),
                UpEnu: -_viewOrientation.Rotate(Vec3.UnitZ),
                GroundHeightM: SampleCinemaGroundHeight(acPos.X, acPos.Y));
            FlybyConfig flyCfg = FlybyConfig.Default;
            CameraCinemaPose pose;
            if (_flybyManualPositioned)
            {
                double flybyPitchRad = Mathf.DegToRad(_flybyPitchDeg);
                (double camE, double camN) = CameraCinemaModel.PredictFlybyPositionedHorizontal(
                    in acInput, _flybyYawRad, flybyPitchRad, _flybyDistance);
                double camGroundH = SampleCinemaGroundHeight(camE, camN);
                pose = CameraCinemaModel.ComputeFlybyPositionedPose(
                    in acInput,
                    _flybyYawRad,
                    flybyPitchRad,
                    _flybyDistance,
                    flyCfg.CloseFovDegrees + _flybyFovOffsetDeg,
                    camGroundH,
                    flyCfg.MinTerrainClearanceM);
            }
            else
            {
                double anchorGroundH;
                if (CameraCinemaModel.NeedsFlybyReplant(in _flybyState, in acInput, in flyCfg))
                {
                    (double predE, double predN) = CameraCinemaModel.PredictFlybyAnchorHorizontal(
                        in acInput, _flybyState.PassCount, in flyCfg);
                    anchorGroundH = SampleCinemaGroundHeight(predE, predN);
                }
                else
                {
                    anchorGroundH = SampleCinemaGroundHeight(_flybyState.AnchorEnu.X, _flybyState.AnchorEnu.Y);
                }

                pose = CameraCinemaModel.StepFlyby(
                    ref _flybyState, in acInput, anchorGroundH, delta, in flyCfg);
                if (_flybyFovOffsetDeg != 0.0f)
                {
                    double fov = System.Math.Clamp(pose.FovDegrees + _flybyFovOffsetDeg, 18.0, 75.0);
                    pose = pose with { FovDegrees = fov };
                }
            }

            _lastFlybyPose = pose;
            _hasLastFlybyPose = true;
            ApplyCinemaCameraPose(in pose, delta);
    }

    private void UpdateTrackCamera(double delta)
    {
            StepCockpitCameraImpulse(delta, inCockpit: false);
            _aircraft.SetCockpitPanelOffset(Vector3.Zero);
            Vec3 acPos = _viewPosition;
            CinemaAircraftInput acInput = new(
                PositionEnu: acPos,
                VelocityEnu: _viewVelocity,
                ForwardEnu: _viewOrientation.Rotate(Vec3.UnitX),
                RightEnu: _viewOrientation.Rotate(Vec3.UnitY),
                UpEnu: -_viewOrientation.Rotate(Vec3.UnitZ),
                GroundHeightM: SampleCinemaGroundHeight(acPos.X, acPos.Y));
            TrackConfig trkCfg = TrackConfig.Default;
            CinemaTargetInput targetInput = ResolveTrackCinemaTarget(acPos, delta);
            (double camE, double camN) = CameraCinemaModel.PredictTrackCameraHorizontal(
                in _trackState, in acInput, in targetInput, delta, in trkCfg);
            double camGroundH = SampleCinemaGroundHeight(camE, camN);
            CameraCinemaPose pose = CameraCinemaModel.StepTrack(
                ref _trackState, in acInput, in targetInput, camGroundH, delta, in trkCfg);
            _lastTrackTargetKind = pose.TargetKind;
            UpdateCinemaCameraBadge(true);
            ApplyCinemaCameraPose(in pose, delta);
    }

    private void UpdateCockpitCamera(double delta, bool heroCockpit)
    {
            var cockpitBasis = SimBridge.ToGodot(_viewOrientation);
            if (_renderOrigin.Globe is { } cockpitGlobe)
            {
                cockpitBasis = cockpitGlobe.Orientation(_viewPosition, cockpitBasis);
            }
            Vector3 aircraft = SimBridge.ToGodot(
                _viewPosition, _renderOrigin);
            // Hero eye datums follow the authored seats and reflector apertures; one table
            // (SpitfireCockpitMotionModel.GetPilotEyeDatum) serves single player, multiplayer
            // and the cockpit rigs.
            (float eyeX, float eyeHeight, float aft) =
                SpitfireCockpitMotionModel.GetPilotEyeDatum(_definition.Id, heroCockpit);
            // Kept relative to the aircraft: adding the kilometre-long position first would round the
            // seat to float32 and shake the cockpit (CockpitRigidView).
            Vector3 seat = cockpitBasis.Y * (eyeHeight + (_seatHeight - 0.72f))
                + cockpitBasis.Z * aft
                + cockpitBasis.X * eyeX;

            bool cockpitLifeActive = GameSettings.CockpitCameraShakeEnabled
                && heroCockpit
                && AircraftVisual.UsesShowcaseCockpitLife(_definition.Id)
                && !_cockpitLifeOptOut
                && !IsAutomatedCameraLocked()
                && !_isHeadlessDisplay;
            int totalEngines = Math.Max(1, _sim.EngineCount);
            int runningEngines = 0;
            double rpmSum = 0.0;
            for (int e = 0; e < totalEngines; e++)
            {
                double eRpm = _sim.EngineRpmAt(e);
                if (eRpm > SpitfireCockpitMotionModel.EngineOffRpmThreshold
                    && !_sim.EngineFailedAt(e) && !_sim.EngineFeatheredAt(e) && !_sim.EngineFlamedOutAt(e))
                {
                    rpmSum += eRpm;
                    runningEngines++;
                }
            }
            double avgRpm = runningEngines > 0 ? rpmSum / runningEngines : _sim.EngineRpm;
            double maxEngineRpm = _definition.Engines.Length > 0
                ? _definition.Engines[0].MaxRpm
                : _definition.MaxRpm;
            SpitfireCockpitMotionModel.PilotLifeOffsets life = FleetCockpitLifeModel.StepPilotLife(
                ref _cockpitLifeState,
                _definition.Id,
                delta,
                avgRpm,
                maxEngineRpm,
                _sim.Telemetry.LoadFactorG,
                _sim.Telemetry.BetaRad,
                cockpitLifeActive,
                runningEngines,
                totalEngines);
            Vector3 panelOffset = Vector3.Zero;
            if (cockpitLifeActive)
            {
                seat += cockpitBasis.X * life.EyeOffsetX
                    + cockpitBasis.Y * life.EyeOffsetY
                    + cockpitBasis.Z * life.EyeOffsetZ;
                panelOffset = new Vector3(life.PanelOffsetX, life.PanelOffsetY, life.PanelOffsetZ);
            }

            HeadTrackingPose headPose = default;
            if (GameSettings.HeadTrackingEnabled && !IsHeadTrackingBypassed())
            {
                _headTrackingReceiver.DrainInto(_headTrackingModel);
                headPose = _headTrackingModel.Evaluate(
                    OpenTrackUdpReceiver.GetTimestampSeconds(),
                    CockpitHeadBox.ForAircraftId(_definition.Id),
                    GameSettings.HeadTrackingTranslationEnabled,
                    GameSettings.HeadTrackingRollEnabled);
            }

            if (headPose.IsActive)
            {
                seat += cockpitBasis.X * (float)headPose.OffsetXM
                    + cockpitBasis.Y * (float)headPose.OffsetYM
                    + cockpitBasis.Z * (float)headPose.OffsetZM;
            }
            if (_cockpitAuditDir is not null)
            {
                seat += cockpitBasis * _cockpitAuditEyeOffset;
            }

            // When Cockpit Camera Shake is disabled, lock camera orientation strictly to the
            // airframe so cockpit canopy bars remain rock-steady with zero relative lag wobble.
            const bool stabilizeView = false;
            _cockpitViewStabilizer.Reset();
            Quat viewOrientation = _cockpitViewStabilizer.Step(
                _viewOrientation, delta, stabilizeView);
            Basis viewBasis = cockpitBasis;
            if (stabilizeView && _renderOrigin.Globe is { } viewGlobe)
            {
                viewBasis = viewGlobe.Orientation(_viewPosition, viewBasis);
            }

            float cockpitYawRad = headPose.IsActive ? (float)headPose.YawRad : (float)_cockpitLook.YawRadians;
            float cockpitPitchRad = headPose.IsActive ? (float)headPose.PitchRad : (float)_cockpitLook.PitchRadians;
            double promoElapsedSec = _tick * PhysicsDt + _viewTimeOffset;
            if (_cockpitFixateOffset.HasValue || _cockpitFixateLatLon.HasValue)
            {
                if (!_cockpitFixateTargetInitialized)
                {
                    if (_cockpitFixateLatLon is { } fixLl)
                    {
                        var geo = GlobeGeodesy.Geodetic.FromDegrees(fixLl.LatDeg, fixLl.LonDeg);
                        Vec3 grid = new GlobeNavigation(_heightmap.Meta.Origin).ToGrid(geo);
                        double gh = SampleCinemaGroundHeight(grid.X, grid.Y);
                        _cockpitFixateTargetEnu = new Vec3(grid.X, grid.Y, gh + fixLl.UpFromGroundM);
                    }
                    else if (_cockpitFixateOffset is { } fixOff)
                    {
                        Vec3 acPos = _viewPosition;
                        Vec3 rawFwd = _viewOrientation.Rotate(Vec3.UnitX);
                        Vec3 horizFwd = new Vec3(rawFwd.X, rawFwd.Y, 0.0).NormalizedOrZero();
                        if (horizFwd.LengthSquared < 1e-6)
                        {
                            horizFwd = Vec3.UnitY;
                        }
                        Vec3 horizRight = new Vec3(horizFwd.Y, -horizFwd.X, 0.0);
                        double te = acPos.X + horizRight.X * fixOff.RightM + horizFwd.X * fixOff.FwdM;
                        double tn = acPos.Y + horizRight.Y * fixOff.RightM + horizFwd.Y * fixOff.FwdM;
                        double gh = SampleCinemaGroundHeight(te, tn);
                        _cockpitFixateTargetEnu = new Vec3(te, tn, gh + fixOff.UpFromGroundM);
                    }
                    _cockpitFixateTargetInitialized = true;
                }

                Vector3 targetGodot = SimBridge.ToGodot(_cockpitFixateTargetEnu, _renderOrigin);
                double blendIn = _cockpitFixateLatLon?.BlendInSec ?? _cockpitFixateOffset!.Value.BlendInSec;
                double returnAt = _cockpitFixateLatLon?.ReturnAtSec ?? _cockpitFixateOffset!.Value.ReturnAtSec;
                PromoCameraModel.ComputeCockpitFixationAngles(
                    new Vec3(aircraft.X + seat.X, aircraft.Y + seat.Y, aircraft.Z + seat.Z),
                    new Vec3(targetGodot.X, targetGodot.Y, targetGodot.Z),
                    new Vec3(-cockpitBasis.Z.X, -cockpitBasis.Z.Y, -cockpitBasis.Z.Z),
                    new Vec3(cockpitBasis.X.X, cockpitBasis.X.Y, cockpitBasis.X.Z),
                    new Vec3(cockpitBasis.Y.X, cockpitBasis.Y.Y, cockpitBasis.Y.Z),
                    promoElapsedSec,
                    blendIn,
                    returnAt,
                    _cockpitBaseYawRad,
                    _cockpitBasePitchRad,
                    out double fixYaw,
                    out double fixPitch);
                cockpitYawRad = (float)fixYaw;
                cockpitPitchRad = (float)fixPitch;
            }
            else if (_cockpitLookKeyframes.Length > 0)
            {
                PromoCameraModel.EvaluateCockpitLookKeyframes(
                    promoElapsedSec, _cockpitLookKeyframes, out double kfYaw, out double kfPitch);
                cockpitYawRad = (float)kfYaw;
                cockpitPitchRad = (float)kfPitch;
            }
            else if (_cockpitLookSway is { } sway)
            {
                PromoCameraModel.EvaluateCockpitLookSway(
                    promoElapsedSec, _cockpitBaseYawRad, _cockpitBasePitchRad,
                    sway.YawAmpDeg, sway.PitchAmpDeg, sway.PeriodSec,
                    out double swYaw, out double swPitch);
                cockpitYawRad = (float)swYaw;
                cockpitPitchRad = (float)swPitch;
            }

            Basis look = viewBasis.Rotated(viewBasis.Y, cockpitYawRad);
            look = look.Rotated(look.X, cockpitPitchRad + life.EyePitchRad);
            float totalRollRad = (cockpitLifeActive ? life.EyeRollRad : 0.0f)
                + (headPose.IsActive ? (float)headPose.RollRad : 0.0f);
            if (totalRollRad != 0.0f)
            {
                look = look.Rotated(look.Z, totalRollRad);
            }

            // Armoured windscreen periscope lift: view the world from the optically displaced eye
            // and carry the cockpit interior along, so only what lies beyond the glass shifts.
            Basis toLocal = cockpitBasis.Transposed();
            Vector3 glassOffset = _armoredWindscreenView.Evaluate(
                _aircraft, _definition.Id, toLocal * seat, toLocal * -look.Z);
            seat += cockpitBasis * glassOffset;
            _aircraft.SetCockpitPanelOffset(panelOffset + glassOffset);

            CockpitCameraImpulseSample impulse = StepCockpitCameraImpulse(delta, inCockpit: true);
            if (impulse.Active)
            {
                seat += cockpitBasis.X * impulse.EyeOffsetRightM
                    + cockpitBasis.Y * impulse.EyeOffsetUpM
                    - cockpitBasis.Z * impulse.EyeOffsetFwdM;
                if (impulse.YawOffsetDeg != 0.0f)
                {
                    look = look.Rotated(look.Y, Mathf.DegToRad(impulse.YawOffsetDeg));
                }
                if (impulse.PitchOffsetDeg != 0.0f)
                {
                    look = look.Rotated(look.X, Mathf.DegToRad(impulse.PitchOffsetDeg));
                }
                if (impulse.RollOffsetDeg != 0.0f)
                {
                    look = look.Rotated(look.Z, Mathf.DegToRad(impulse.RollOffsetDeg));
                }
            }
            _camera.GlobalTransform = new Transform3D(look, aircraft + seat);
            _aircraft.SetCockpitCamera(look, cockpitBasis, seat);
    }

    private void UpdateChaseCamera(double delta)
    {
        StepCockpitCameraImpulse(delta, inCockpit: false);
        _aircraft.SetCockpitPanelOffset(Vector3.Zero);

        Vector3 position = SimBridge.ToGodot(_viewPosition, _renderOrigin);
        var basis = SimBridge.ToGodot(_viewOrientation);
        if (_renderOrigin.Globe is { } globe)
            basis = globe.Orientation(_viewPosition, basis);
        Vector3 up = basis.Y;

        float effectiveChaseYaw = _chaseYaw;
        float effectiveChasePitch = _chasePitch;
        if (_chaseSwayEnabled || _chaseOrbitRateDegPerSec != 0.0f)
        {
            CameraCinemaModel.EvaluateChaseSway(
                _tick * PhysicsDt + _viewTimeOffset,
                _chaseYaw,
                _chasePitch,
                _chaseSwayEnabled ? _chaseSwayYawAmpDeg : 0.0,
                _chaseSwayEnabled ? _chaseSwayPitchAmpDeg : 0.0,
                _chaseSwayPeriodSec,
                _chaseOrbitRateDegPerSec,
                out double swayYaw,
                out double swayPitch);
            effectiveChaseYaw = (float)swayYaw;
            effectiveChasePitch = (float)swayPitch;
        }

        float pitchRad = Mathf.DegToRad(effectiveChasePitch);
        // World-horizontal back direction, rotated by the chase yaw. Building the
        // offset from a horizontal axis plus a vertical component keeps the distance
        // from the aircraft exactly _chaseDistance. The camera is placed rigidly on
        // that sphere every step: a world-space lerp would trail the moving aircraft
        // by speed/6 metres and make the radius depend on the orbit angle.
        Vector3 flatBack = new(basis.Z.X, 0.0f, basis.Z.Z);
        if (flatBack.LengthSquared() < 1e-6f)
        {
            flatBack = Vector3.Back;
        }

        flatBack = flatBack.Normalized().Rotated(Vector3.Up, effectiveChaseYaw);
        Vector3 desired = position
            + flatBack * (_chaseDistance * Mathf.Cos(pitchRad))
            + Vector3.Up * (_chaseDistance * Mathf.Sin(pitchRad));
        // Terrain safety only. This is the one case that may lift the camera off the
        // wheel-set radius; do not clamp or smooth the orbit in any other way.
        if (_renderOrigin.Globe is { } globeTerrain)
        {
            Vec3 grid = globeTerrain.GridPosition(desired);
            double height = _heightmap.HeightAt(grid.X, grid.Y);
            desired.Y = Mathf.Max(desired.Y, globeTerrain.Position(new Vec3(grid.X, grid.Y, height)).Y + 3.0f);
        }
        else
        {
            double ground = _heightmap.HeightAt(
                _renderOrigin.AbsoluteEast(desired.X),
                _renderOrigin.AbsoluteNorth(desired.Z));
            desired.Y = Mathf.Max(desired.Y, (float)ground + 3.0f);
        }

        _camera.GlobalPosition = desired;
        Vector3 viewDir = position - desired;
        Vector3 upHint = up;
        if (viewDir.LengthSquared() > 1e-6f
            && Mathf.Abs(up.Normalized().Dot(viewDir.Normalized())) > 0.95f)
        {
            // Near-vertical view: aircraft-up as the LookAt hint is degenerate.
            upHint = Vector3.Forward;
        }

        // Aim at the CoG so the aircraft stays centred at every orbit angle.
        _camera.LookAt(position, upHint);
    }

    private void UpdateBombBayCamera(double delta)
    {
        StepCockpitCameraImpulse(delta, inCockpit: false);
        _aircraft.SetCockpitPanelOffset(Vector3.Zero);
        if (_aircraft.TryGetBombBayCameraPose(out Vector3 posLocal, out Vector3 lookLocal, out float fovDeg))
        {
            Transform3D acXform = SimBridge.ToGodot(_viewOrientation, _viewPosition, _renderOrigin);
            Vector3 camPos = acXform * posLocal;
            Vector3 lookPos = acXform * lookLocal;
            _camera.Fov = fovDeg;
            _camera.GlobalPosition = camPos;
            if ((lookPos - camPos).LengthSquared() > 1e-6f)
            {
                _camera.LookAt(lookPos, acXform.Basis.Y);
            }
            return;
        }

        UpdateChaseCamera(delta);
    }

}
