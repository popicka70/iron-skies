using System;
using Godot;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Control;

namespace IronSkies.Game;

public sealed partial class MultiplayerMain : Node3D
{
    private HeadTrackingPose EvaluateMpCrewHeadTracking()
    {
        if (!GameSettings.HeadTrackingEnabled || IsHeadTrackingBypassed() || _localSim is null)
        {
            return default;
        }
        _headTrackingReceiver.DrainInto(_headTrackingModel);
        return _headTrackingModel.Evaluate(
            OpenTrackUdpReceiver.GetTimestampSeconds(),
            CockpitHeadBox.ForAircraftId(_localSim.Definition.Id),
            GameSettings.HeadTrackingTranslationEnabled,
            GameSettings.HeadTrackingRollEnabled);
    }

    private void UpdateMpGunnerCamera(double delta, Vector3 position, Basis basis)
    {
        if (!HasMpPlayerGunners())
        {
            _cameraMode = CameraMode.Cockpit;
            HideMpCrewOverlays();
            return;
        }

        int idx = Math.Clamp(_mpActiveGunnerMountIndex, 0, _mpPlayerGunner!.MountCount - 1);
        _playerVisual?.SetActiveCrewStation(_mpPlayerGunner.MountName(idx), true, false);

        var rigInput = new GunnerCameraRigInput(
            MountIndex: idx, AdsRequested: _mpGunnerAds, FreeLookHeld: _mpGunnerFreeLookHeld,
            FreeLookDeltaYawRad: _mpGunnerFreeLookDeltaYawRad, FreeLookDeltaPitchRad: _mpGunnerFreeLookDeltaPitchRad,
            CameraShakeEnabled: GameSettings.CockpitCameraShakeEnabled, HeadPose: EvaluateMpCrewHeadTracking(),
            DeltaSeconds: delta);
        _mpGunnerFreeLookDeltaYawRad = 0.0f;
        _mpGunnerFreeLookDeltaPitchRad = 0.0f;

        if (GunnerCameraRig.TryComputeRigPose(
                _playerVisual, _mpPlayerGunner, position, basis, in rigInput, ref _mpGunnerRigState, out GunnerCameraRigPose pose))
        {
            _mpGunnerCurrentFovDeg = pose.FovDeg;
            _camera.Fov = pose.FovDeg;
            _camera.GlobalTransform = new Transform3D(pose.CameraBasisWorld, pose.CameraPosWorld);
            _playerVisual?.SetCrewStationCamera(pose.CameraBasisWorld, basis, pose.SeatOffsetWorld);
            UpdateMpGunnerSightOverlay(pose.BoreWorldPoint, pose.IsHeroStation);
        }
    }

    private void UpdateMpBombardierCamera(double delta, Vector3 position, Basis basis)
    {
        _ = delta;
        _mpGunnerSightOverlay?.SetState(default);
        _playerVisual?.SetActiveCrewStation("bombardier", true, ActiveMpCrewStation()?.UsesSharedCockpit ?? false);

        if (BombardierCameraRig.TryComputeStationPose(
                _playerVisual, _mpBombingSpec, position, basis, _mpStationLookYawRad, _mpStationLookPitchRad,
                _mpBombardierEyepiece, EvaluateMpCrewHeadTracking(), out Vector3 camPos, out Basis camBasis,
                out Vector3 seatOffsetWorld, out float fovDeg, out _))
        {
            _camera.Fov = fovDeg;
            _camera.GlobalTransform = new Transform3D(camBasis, camPos);
            _playerVisual?.SetCrewStationCamera(camBasis, basis, seatOffsetWorld);
        }
    }

    private void UpdateMpObserverCamera(double delta, Vector3 position, Basis basis)
    {
        _ = delta;
        CrewStationDefinition? station = ActiveMpCrewStation();
        if (station is null)
        {
            _cameraMode = CameraMode.Cockpit;
            HideMpCrewOverlays();
            return;
        }

        _playerVisual?.SetActiveCrewStation(station.Id, true, station.UsesSharedCockpit);
        if (GunnerCameraRig.TryComputeObserverPose(
                _playerVisual, station, position, basis, _mpStationLookYawRad, _mpStationLookPitchRad,
                EvaluateMpCrewHeadTracking(), out Vector3 camPos, out Basis camBasis,
                out Vector3 seatOffsetWorld, out float fovDeg, out bool isHeroStation))
        {
            _camera.Fov = fovDeg;
            _camera.GlobalTransform = new Transform3D(camBasis, camPos);
            _playerVisual?.SetCrewStationCamera(camBasis, basis, seatOffsetWorld);
            UpdateMpObserverOverlay(station, isHeroStation);
        }
    }

    private void UpdateMpGunnerSightOverlay(Vector3 boreWorldPoint, bool isHeroStation)
    {
        if (_mpGunnerSightOverlay is null) return;
        bool paused = GetTree().Paused || (_inGameMenu is { IsOpen: true });
        if (!_hudVisible || paused || _cameraMode != CameraMode.Gunner || !HasMpPlayerGunners())
        {
            _mpGunnerSightOverlay.SetState(default);
            return;
        }

        GunnerSystem gunner = _mpPlayerGunner!;
        int idx = Math.Clamp(_mpActiveGunnerMountIndex, 0, gunner.MountCount - 1);
        GunMountDefinition def = gunner.MountDefinition(idx);
        GunnerMountTelemetry mt = gunner.GetMountTelemetry(idx);
        GunnerSystem.GetAzimuthArcBounds(def, out double centerDeg, out double halfSpanDeg, out bool isFull360);
        bool boreOnScreen = !_camera.IsPositionBehind(boreWorldPoint);
        Vector2 boreScreen = boreOnScreen ? _camera.UnprojectPosition(boreWorldPoint) : Vector2.Zero;

        var state = new GunnerSightOverlayState(
            Active: true, MountIndex: idx, MountCount: gunner.MountCount, MountName: def.Name,
            GunName: def.Gun.Name, GunCount: def.GunCount, Ammo: gunner.MountAmmo(idx),
            InitialAmmo: gunner.MountInitialAmmo(idx), CrewState: gunner.MountCrewState(idx),
            IsOccluded: mt.IsCutout, IsZoomed: _mpGunnerAds,
            IsFiring: _mpGunnerTriggerHeld && mt.TotalAmmoRemaining > 0 && !mt.IsCutout && !mt.IsReloading && !mt.IsOverheated,
            AzimuthDeg: gunner.MountAzimuthDeg(idx), ElevationDeg: gunner.MountElevationDeg(idx),
            TargetAzimuthDeg: gunner.MountTargetAzimuthDeg(idx), TargetElevationDeg: gunner.MountTargetElevationDeg(idx),
            AzimuthCenterDeg: centerDeg, AzimuthHalfSpanDeg: halfSpanDeg, IsFull360: isFull360,
            ElevationMinDeg: def.ElevationMinDeg, ElevationMaxDeg: def.ElevationMaxDeg,
            BoreOnScreen: boreOnScreen, BoreScreenX: boreScreen.X, BoreScreenY: boreScreen.Y,
            ComputingSight: def.ComputingSight, HasHeroStation: isHeroStation, IsObserverStation: false,
            StationDisplayNameKey: ActiveMpCrewStation()?.DisplayNameKey ?? $"crew.station.{def.Name}",
            FeedKind: def.FeedKind, AmmoInMag: mt.AmmoInMag, MagazineCapacity: def.MagazineCapacity,
            ReserveMagazines: mt.ReserveMagazines, IsReloading: mt.IsReloading,
            ReloadProgress: (float)mt.ReloadProgress, BarrelHeat: (float)mt.BarrelHeat,
            IsOverheated: mt.IsOverheated, TriggerBlockedByCutout: mt.TriggerBlockedByCutout,
            AiRoe: gunner.Roe, AiRangeBand: gunner.RangeBand, HudVisible: _hudVisible,
            IsWeaponOperating: _mpCrewControl.IsOperatingGunnerWeapon(CrewStationRole.Gunner),
            ModeToggleKeyLabel: CurrentMpCrewModeKeyLabel());
        _mpGunnerSightOverlay.SetState(in state);
    }

    private void UpdateMpObserverOverlay(CrewStationDefinition station, bool isHeroStation)
    {
        if (_mpGunnerSightOverlay is null) return;
        bool paused = GetTree().Paused || (_inGameMenu is { IsOpen: true });
        if (!_hudVisible || paused || _cameraMode != CameraMode.Observer)
        {
            _mpGunnerSightOverlay.SetState(default);
            return;
        }

        var state = new GunnerSightOverlayState(
            Active: true, MountIndex: 0, MountCount: _mpCrewManifest?.ObserverStationCount ?? 1,
            MountName: station.Id, GunName: string.Empty, GunCount: 0, Ammo: 0, InitialAmmo: 0,
            CrewState: GunnerState.Ok, IsOccluded: false, IsZoomed: false, IsFiring: false,
            AzimuthDeg: 0.0, ElevationDeg: 0.0, TargetAzimuthDeg: 0.0, TargetElevationDeg: 0.0,
            AzimuthCenterDeg: 0.0, AzimuthHalfSpanDeg: 180.0, IsFull360: true,
            ElevationMinDeg: -90.0, ElevationMaxDeg: 90.0, BoreOnScreen: false, BoreScreenX: 0.0f, BoreScreenY: 0.0f,
            ComputingSight: false, HasHeroStation: isHeroStation, IsObserverStation: true,
            StationDisplayNameKey: station.DisplayNameKey,
            AiRoe: _mpPlayerGunner?.Roe ?? GunnerRoe.FireAtWill,
            AiRangeBand: _mpPlayerGunner?.RangeBand ?? GunnerRangeBand.Long, HudVisible: _hudVisible,
            IsWeaponOperating: false, ModeToggleKeyLabel: CurrentMpCrewModeKeyLabel());
        _mpGunnerSightOverlay.SetState(in state);
    }

    private void HideMpCrewOverlays()
    {
        _mpGunnerSightOverlay?.SetState(default);
        if (_cameraMode == CameraMode.Cockpit && _playerVisual is { IsFirstPersonCrewStationActive: true })
        {
            _playerVisual.SetActiveCrewStation(null, isFirstPersonStation: false);
        }
    }

    private void ResetMpStationLook()
    {
        _mpStationLookYawRad = 0.0;
        _mpStationLookPitchRad = 0.0;
    }

    private void ApplyMpStationKeyLook(double yaw, double pitch)
    {
        if (_cameraMode == CameraMode.Gunner && HasMpPlayerGunners())
        {
            double dAz = -yaw * MpGunnerKeySlewDegPerSec * PhysicsDt;
            double dEl = pitch * MpGunnerKeySlewDegPerSec * PhysicsDt;
            if (Math.Abs(dAz) > 1e-6 || Math.Abs(dEl) > 1e-6)
            {
                _mpPlayerGunner!.ApplyManualAimDelta(_mpActiveGunnerMountIndex, dAz, dEl, _mpGunnerTriggerHeld);
            }
            return;
        }

        if (_cameraMode is CameraMode.Bombardier or CameraMode.Observer)
        {
            _mpStationLookYawRad = Math.Clamp(_mpStationLookYawRad + yaw * 1.6 * PhysicsDt, -2.45, 2.45);
            _mpStationLookPitchRad = Math.Clamp(_mpStationLookPitchRad + pitch * 1.4 * PhysicsDt, -1.25, 1.15);
        }
    }

    private void ApplyMpGunnerMouseDelta(float dx, float dy)
    {
        if (_cameraMode != CameraMode.Gunner || !HasMpPlayerGunners()) return;
        double degPerPx = MpGunnerMouseDegPerPxBase * (_mpGunnerCurrentFovDeg / GunnerCameraRig.HeroTrackFovDeg);
        _mpPlayerGunner!.ApplyManualAimDelta(_mpActiveGunnerMountIndex, dx * degPerPx, -dy * degPerPx, _mpGunnerTriggerHeld);
    }

    private bool HandleMpCrewInputEvent(InputEvent @event)
    {
        if (_serverMode || _headlessClient || _scriptedNetInput
            || _inGameMenu is { IsOpen: true }
            || IsOnlineOpsUiOpen()
            || _mpCrewManifest is null)
        {
            return false;
        }

        bool allowDirectJump = _cameraMode != CameraMode.Cockpit || (_mpCrewSchematicOverlay is { IsShowing: true });
        if (allowDirectJump && _mpCrewManifest.HasNonPilotStations
            && @event is InputEventKey key && key.Pressed && !key.Echo
            && !key.CtrlPressed && !key.AltPressed && !key.ShiftPressed)
        {
            int stationIdx = key.PhysicalKeycode switch
            {
                Key.Key1 => 0, Key.Key2 => 1, Key.Key3 => 2, Key.Key4 => 3, Key.Key5 => 4,
                Key.Key6 => 5, Key.Key7 => 6, Key.Key8 => 7, Key.Key9 => 8, Key.Key0 => 9,
                _ => -1,
            };
            if (stationIdx >= 0 && stationIdx < _mpCrewManifest.StationCount)
            {
                EnterMpCrewStation(stationIdx, in _lastControls);
                return true;
            }
        }

        if (_cameraMode == CameraMode.Cockpit) return false;

        if (_cameraMode == CameraMode.Gunner && HasMpPlayerGunners())
        {
            bool mouseCaptured = Input.MouseMode == Input.MouseModeEnum.Captured;
            if (@event is InputEventMouseMotion motion)
            {
                if (!_mpCrewControl.CanAimGunnerWithMouse(CrewStationRole.Gunner, mouseCaptured)) return false;
                if (_mpGunnerFreeLookHeld)
                {
                    _mpGunnerFreeLookDeltaYawRad += -motion.Relative.X * 0.004f;
                    _mpGunnerFreeLookDeltaPitchRad += -motion.Relative.Y * 0.004f;
                }
                else
                {
                    ApplyMpGunnerMouseDelta(motion.Relative.X, motion.Relative.Y);
                }
                return true;
            }

            if (@event is InputEventMouseButton button)
            {
                if (button.ButtonIndex == MouseButton.Left)
                {
                    if (!button.Pressed)
                    {
                        _mpCrewControl.UpdatePointerButtonState(false);
                        if (_mpGunnerTriggerHeld)
                        {
                            _mpGunnerTriggerHeld = false;
                            _mpPlayerGunner!.SetManualAim(
                                _mpActiveGunnerMountIndex,
                                _mpPlayerGunner.MountTargetAzimuthDeg(_mpActiveGunnerMountIndex),
                                _mpPlayerGunner.MountTargetElevationDeg(_mpActiveGunnerMountIndex),
                                false);
                            _mpCrewDirty = true;
                        }
                        return _mpCrewControl.IsOperatingGunnerWeapon(CrewStationRole.Gunner);
                    }

                    GunnerWorldClickResult res = _mpCrewControl.OnGunnerWorldLeftClick(IsMpPointerOverCrewSchematic(), mouseCaptured);
                    if (res == GunnerWorldClickResult.IgnoredOverSchematic) return false;
                    if (res == GunnerWorldClickResult.EnteredWeaponControlWithoutFiring)
                    {
                        _mpCrewSchematicOverlay?.SetPinned(false);
                        _mpGunnerTriggerHeld = false;
                        SyncMpMouseModeForCrewStation();
                        ShowMpCrewStatus("crew.hud.status_weapon_live", "WEAPON CONTROL: LIVE");
                        return true;
                    }
                    if (res == GunnerWorldClickResult.SuppressedByLatch) { _mpGunnerTriggerHeld = false; return true; }

                    _mpGunnerTriggerHeld = true;
                    _mpPlayerGunner!.SetManualAim(
                        _mpActiveGunnerMountIndex,
                        _mpPlayerGunner.MountTargetAzimuthDeg(_mpActiveGunnerMountIndex),
                        _mpPlayerGunner.MountTargetElevationDeg(_mpActiveGunnerMountIndex),
                        true);
                    _mpCrewDirty = true;
                    return true;
                }
                if (button.ButtonIndex == MouseButton.Middle) { if (!_mpCrewControl.CanAdsGunner(CrewStationRole.Gunner, _mpKneeboardPanel is { IsLargeOpen: true })) return false; _mpGunnerFreeLookHeld = button.Pressed; return true; }
                if (button.ButtonIndex == MouseButton.Right) { if (!_mpCrewControl.CanAdsGunner(CrewStationRole.Gunner, _mpKneeboardPanel is { IsLargeOpen: true })) return false; _mpGunnerAds = button.Pressed; _mpCrewDirty = true; return true; }
                if (button.Pressed && button.ButtonIndex == MouseButton.WheelUp && _mpCrewControl.IsOperatingGunnerWeapon(CrewStationRole.Gunner)) { CycleMpGunnerMount(-1, in _lastControls); return true; }
                if (button.Pressed && button.ButtonIndex == MouseButton.WheelDown && _mpCrewControl.IsOperatingGunnerWeapon(CrewStationRole.Gunner)) { CycleMpGunnerMount(+1, in _lastControls); return true; }
            }
            return false;
        }

        if (_cameraMode is CameraMode.Bombardier or CameraMode.Observer
            && @event is InputEventMouseMotion lookMotion
            && (Input.IsMouseButtonPressed(MouseButton.Right) || Input.IsMouseButtonPressed(MouseButton.Middle)))
        {
            _mpStationLookYawRad = Math.Clamp(_mpStationLookYawRad - lookMotion.Relative.X * 0.004, -2.45, 2.45);
            _mpStationLookPitchRad = Math.Clamp(_mpStationLookPitchRad - lookMotion.Relative.Y * 0.004, -1.25, 1.15);
            return true;
        }

        return false;
    }

    private void SyncMpMouseModeForCrewStation()
    {
        if (_headlessClient
            || string.Equals(DisplayServer.GetName(), "headless", StringComparison.OrdinalIgnoreCase))
        {
            return;
        }

        bool uiModalOpen = GetTree().Paused
            || (_inGameMenu is { IsOpen: true })
            || IsOnlineOpsUiOpen()
            || (_mpKneeboardPanel is { IsLargeOpen: true });
        bool capture = _mpCrewControl.ShouldCaptureMouse(
            CurrentMpCrewStationRole(),
            uiModalOpen,
            fullScreenBombsightActive: _cameraMode == CameraMode.Bombardier && _mpBombardierEyepiece,
            bombsightRmbPanning: false,
            rmbHeld: Input.IsMouseButtonPressed(MouseButton.Right),
            mmbHeld: Input.IsMouseButtonPressed(MouseButton.Middle));
        Input.MouseMode = capture ? Input.MouseModeEnum.Captured : Input.MouseModeEnum.Visible;
    }

    private void ShowMpCrewStatus(string localeKey, string fallback) =>
        ShowHeadTrackStatus(LocalizationService.Catalog.ContainsKey(localeKey)
            ? LocalizationService.Tr(localeKey)
            : fallback);

    private sealed partial class MpCrewInputHook : Node
    {
        private readonly MultiplayerMain _owner;

        public MpCrewInputHook(MultiplayerMain owner) => _owner = owner;

        public override void _UnhandledInput(InputEvent @event)
        {
            if (_owner.HandleMpCrewInputEvent(@event)) GetViewport().SetInputAsHandled();
        }
    }
}
