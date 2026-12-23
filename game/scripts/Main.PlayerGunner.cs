using System;
using Godot;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;

namespace IronSkies.Game;

public partial class Main : Node3D
{
    private const double GunnerMouseDegPerPxBase = 0.14;
    private const double GunnerKeySlewDegPerSec = 55.0;

    private GunnerSightOverlay? _gunnerSightOverlay;
    private int _activeGunnerMountIndex;
    private string? _cliGunnerMount;
    private bool _gunnerZoomed;
    private float _gunnerCurrentFovDeg = GunnerCameraRig.NormalFovDeg;
    private bool _gunnerTriggerHeld;
    private bool _prevGunnerStationKey;
    private bool _prevGunnerNextMountKey;
    private readonly int[] _gunnerAudioLastFired = new int[16];
    private bool _gunnerAudioTrackerInit;

    private void ParseGunnerCliOptions()
    {
        string? cameraOption = ReadUserOption("--camera");
        if (string.Equals(cameraOption, "gunner", StringComparison.OrdinalIgnoreCase))
        {
            _cameraMode = CameraMode.Gunner;
        }

        if (ReadUserOption("--gunner-mount") is { } mountOpt && !string.IsNullOrWhiteSpace(mountOpt))
        {
            _cliGunnerMount = mountOpt.Trim();
        }
    }

    private void ApplyInitialPlayerGunnerCliState()
    {
        if (!HasPlayerGunnerMounts())
        {
            if (_cameraMode == CameraMode.Gunner)
            {
                _cameraMode = CameraMode.Cockpit;
            }
            return;
        }

        if (!string.IsNullOrEmpty(_cliGunnerMount))
        {
            if (int.TryParse(_cliGunnerMount, out int parsedIdx)
                && parsedIdx >= 0 && parsedIdx < _playerGunner!.MountCount)
            {
                _activeGunnerMountIndex = parsedIdx;
            }
            else
            {
                for (int i = 0; i < _playerGunner!.MountCount; i++)
                {
                    if (string.Equals(_playerGunner.MountName(i), _cliGunnerMount, StringComparison.OrdinalIgnoreCase))
                    {
                        _activeGunnerMountIndex = i;
                        break;
                    }
                }
            }
        }

        if (_cameraMode == CameraMode.Gunner)
        {
            _activeGunnerMountIndex = Math.Clamp(_activeGunnerMountIndex, 0, _playerGunner!.MountCount - 1);
            _playerGunner.TakeManualControl(_activeGunnerMountIndex);
        }
    }

    private void BuildGunnerHud()
    {
        if (_gunnerSightOverlay is null)
        {
            _gunnerSightOverlay = new GunnerSightOverlay { Name = "GunnerSightOverlay" };
            AddChild(_gunnerSightOverlay);
            _gunnerSightOverlay.SetState(default);
        }
    }

    private void ResetPlayerGunnerState()
    {
        _activeGunnerMountIndex = 0;
        _gunnerZoomed = false;
        _gunnerCurrentFovDeg = GunnerCameraRig.NormalFovDeg;
        _gunnerTriggerHeld = false;
        _prevGunnerStationKey = false;
        _prevGunnerNextMountKey = false;
        _gunnerAudioTrackerInit = false;
        _playerGunner?.ReleaseManualControl();
        _gunnerSightOverlay?.SetState(default);
    }

    private bool HasPlayerGunnerMounts() =>
        _playerGunner is { MountCount: > 0 };

    private void ReadGunnerStationControls()
    {
        bool stationKey = FlightInput.Pressed(FlightAction.GunnerStation)
            || HotasInput.Pressed(HotasButton.GunnerStation);
        if (stationKey && !_prevGunnerStationKey)
        {
            ToggleGunnerStation();
        }
        _prevGunnerStationKey = stationKey;

        bool nextMountKey = FlightInput.Pressed(FlightAction.GunnerNextMount)
            || HotasInput.Pressed(HotasButton.GunnerNextMount);
        if (nextMountKey && !_prevGunnerNextMountKey)
        {
            CycleGunnerMount(1);
        }
        _prevGunnerNextMountKey = nextMountKey;

        if (_cameraMode == CameraMode.Gunner)
        {
            if (!HasPlayerGunnerMounts() || _sim.Destroyed)
            {
                ExitGunnerStation(CameraMode.Cockpit);
                return;
            }

            _activeGunnerMountIndex = Math.Clamp(_activeGunnerMountIndex, 0, _playerGunner!.MountCount - 1);
            if (_playerGunner.ManualMountIndex != _activeGunnerMountIndex)
            {
                _playerGunner.TakeManualControl(_activeGunnerMountIndex);
            }

            bool trigger = Input.IsMouseButtonPressed(MouseButton.Left)
                || FlightInput.Pressed(FlightAction.Fire)
                || HotasInput.Pressed(HotasButton.Fire);
            _gunnerTriggerHeld = trigger;
            _gunnerZoomed = Input.IsMouseButtonPressed(MouseButton.Right);
            _playerGunner.SetManualAim(
                _activeGunnerMountIndex,
                _playerGunner.MountTargetAzimuthDeg(_activeGunnerMountIndex),
                _playerGunner.MountTargetElevationDeg(_activeGunnerMountIndex),
                trigger);
        }
        else if (_playerGunner is { ManualMountIndex: >= 0 })
        {
            _gunnerTriggerHeld = false;
            _gunnerZoomed = false;
            _playerGunner.ReleaseManualControl();
        }
    }

    private void ToggleGunnerStation()
    {
        if (!HasPlayerGunnerMounts())
        {
            ShowHeadTrackStatus(LocalizationService.Catalog.ContainsKey("gunner.hud.no_gunners")
                ? LocalizationService.Tr("gunner.hud.no_gunners")
                : "NO DEFENSIVE GUNNERS");
            return;
        }

        if (_cameraMode == CameraMode.Gunner)
        {
            ExitGunnerStation(CameraMode.Cockpit);
            return;
        }

        EnterGunnerStation(_activeGunnerMountIndex);
    }

    private void EnterGunnerStation(int mountIndex)
    {
        if (!HasPlayerGunnerMounts())
        {
            return;
        }

        _bombsightEyepieceActive = false;
        _activeGunnerMountIndex = ((mountIndex % _playerGunner!.MountCount) + _playerGunner.MountCount)
            % _playerGunner.MountCount;
        _cameraMode = CameraMode.Gunner;
        _gunnerZoomed = false;
        _gunnerTriggerHeld = false;
        _playerGunner.TakeManualControl(_activeGunnerMountIndex);
        SyncMouseModeForActiveView();
    }

    private void ExitGunnerStation(CameraMode targetMode)
    {
        _cameraMode = targetMode;
        _gunnerZoomed = false;
        _gunnerTriggerHeld = false;
        _playerGunner?.ReleaseManualControl();
        _gunnerSightOverlay?.SetState(default);
        SyncMouseModeForActiveView();
    }

    private void CycleGunnerMount(int delta)
    {
        if (!HasPlayerGunnerMounts())
        {
            return;
        }

        if (_cameraMode != CameraMode.Gunner)
        {
            EnterGunnerStation(_activeGunnerMountIndex);
            return;
        }

        int count = _playerGunner!.MountCount;
        int next = ((_activeGunnerMountIndex + delta) % count + count) % count;
        _activeGunnerMountIndex = next;
        _playerGunner.TakeManualControl(_activeGunnerMountIndex);
    }

    private void SelectGunnerMountDirect(int index)
    {
        if (!HasPlayerGunnerMounts() || index < 0 || index >= _playerGunner!.MountCount)
        {
            return;
        }

        _activeGunnerMountIndex = index;
        if (_cameraMode == CameraMode.Gunner)
        {
            _playerGunner.TakeManualControl(_activeGunnerMountIndex);
        }
    }

    private void ApplyGunnerMouseDelta(float dx, float dy)
    {
        if (_cameraMode != CameraMode.Gunner || !HasPlayerGunnerMounts() || IsAutomatedCameraLocked())
        {
            return;
        }

        double fovScale = _gunnerCurrentFovDeg / GunnerCameraRig.NormalFovDeg;
        double degPerPx = GunnerMouseDegPerPxBase * fovScale;
        double dAz = dx * degPerPx;
        double dEl = -dy * degPerPx;
        _playerGunner!.ApplyManualAimDelta(_activeGunnerMountIndex, dAz, dEl, _gunnerTriggerHeld);
    }

    private void ApplyGunnerKeyLook(double yaw, double pitch)
    {
        if (_cameraMode != CameraMode.Gunner || !HasPlayerGunnerMounts())
        {
            return;
        }

        double dAz = -yaw * GunnerKeySlewDegPerSec * PhysicsDt;
        double dEl = pitch * GunnerKeySlewDegPerSec * PhysicsDt;
        if (System.Math.Abs(dAz) > 1e-6 || System.Math.Abs(dEl) > 1e-6)
        {
            _playerGunner!.ApplyManualAimDelta(_activeGunnerMountIndex, dAz, dEl, _gunnerTriggerHeld);
        }
    }

    private bool HandleGunnerUnhandledInput(InputEvent @event)
    {
        if (_cameraMode != CameraMode.Gunner || !HasPlayerGunnerMounts())
        {
            return false;
        }

        if (@event is InputEventMouseMotion motion)
        {
            if (!IsAutomatedCameraLocked())
            {
                ApplyGunnerMouseDelta(motion.Relative.X, motion.Relative.Y);
            }
            return true;
        }

        if (@event is InputEventMouseButton button)
        {
            if (button.Pressed && Input.MouseMode != Input.MouseModeEnum.Captured
                && !_isHeadlessDisplay && !IsAutomatedCameraLocked())
            {
                Input.MouseMode = Input.MouseModeEnum.Captured;
            }

            if (button.ButtonIndex == MouseButton.Left)
            {
                _gunnerTriggerHeld = button.Pressed;
                _playerGunner!.SetManualAim(
                    _activeGunnerMountIndex,
                    _playerGunner.MountTargetAzimuthDeg(_activeGunnerMountIndex),
                    _playerGunner.MountTargetElevationDeg(_activeGunnerMountIndex),
                    _gunnerTriggerHeld);
                return true;
            }

            if (button.ButtonIndex == MouseButton.Right)
            {
                _gunnerZoomed = button.Pressed;
                return true;
            }

            if (button.Pressed && button.ButtonIndex == MouseButton.WheelUp)
            {
                CycleGunnerMount(-1);
                return true;
            }

            if (button.Pressed && button.ButtonIndex == MouseButton.WheelDown)
            {
                CycleGunnerMount(1);
                return true;
            }

            return false;
        }

        if (@event is InputEventKey key && key.Pressed && !key.Echo
            && !key.CtrlPressed && !key.AltPressed && !key.ShiftPressed)
        {
            int digit = key.PhysicalKeycode switch
            {
                Key.Key1 => 0,
                Key.Key2 => 1,
                Key.Key3 => 2,
                Key.Key4 => 3,
                Key.Key5 => 4,
                Key.Key6 => 5,
                Key.Key7 => 6,
                Key.Key8 => 7,
                Key.Key9 => 8,
                _ => -1,
            };
            if (digit >= 0 && digit < _playerGunner!.MountCount)
            {
                SelectGunnerMountDirect(digit);
                return true;
            }
        }

        return false;
    }

    private void UpdateGunnerCamera(double delta)
    {
        StepCockpitCameraImpulse(delta, inCockpit: false);
        _aircraft.SetCockpitPanelOffset(Vector3.Zero);

        if (!HasPlayerGunnerMounts())
        {
            UpdateCockpitCamera(delta, _aircraft.HasActiveHeroCockpit);
            return;
        }

        float targetFov = _gunnerZoomed ? GunnerCameraRig.ZoomFovDeg : GunnerCameraRig.NormalFovDeg;
        float lerpAlpha = delta > 0.0 ? 1.0f - Mathf.Exp((float)(-14.0 * delta)) : 1.0f;
        _gunnerCurrentFovDeg = Mathf.Lerp(_gunnerCurrentFovDeg, targetFov, lerpAlpha);

        Vector3 aircraftPos = SimBridge.ToGodot(_viewPosition, _renderOrigin);
        Basis aircraftBasis = SimBridge.ToGodot(_viewOrientation);
        if (_renderOrigin.Globe is { } globe)
        {
            aircraftBasis = globe.Orientation(_viewPosition, aircraftBasis);
        }

        if (GunnerCameraRig.TryComputeMountPose(
                _playerGunner,
                _activeGunnerMountIndex,
                aircraftPos,
                aircraftBasis,
                _gunnerCurrentFovDeg,
                out Vector3 camPos,
                out Basis camBasis,
                out Vector3 boreWorldPoint))
        {
            _camera.Fov = _gunnerCurrentFovDeg;
            _camera.GlobalTransform = new Transform3D(camBasis, camPos);
            UpdateGunnerSightOverlay(boreWorldPoint);
            return;
        }

        UpdateCockpitCamera(delta, _aircraft.HasActiveHeroCockpit);
    }

    private void UpdateGunnerSightOverlay(Vector3 boreWorldPoint)
    {
        if (_gunnerSightOverlay is null)
        {
            return;
        }

        bool paused = GetTree().Paused || (_inGameMenu is { IsOpen: true });
        if (!_hudVisible || paused || _cameraMode != CameraMode.Gunner || !HasPlayerGunnerMounts())
        {
            _gunnerSightOverlay.SetState(default);
            return;
        }

        GunnerSystem gunner = _playerGunner!;
        int idx = Math.Clamp(_activeGunnerMountIndex, 0, gunner.MountCount - 1);
        GunMountDefinition def = gunner.MountDefinition(idx);
        GunnerSystem.GetAzimuthArcBounds(def, out double centerDeg, out double halfSpanDeg, out bool isFull360);

        bool boreOnScreen = !_camera.IsPositionBehind(boreWorldPoint);
        Vector2 boreScreen = boreOnScreen ? _camera.UnprojectPosition(boreWorldPoint) : Vector2.Zero;

        var state = new GunnerSightOverlayState(
            Active: true,
            MountIndex: idx,
            MountCount: gunner.MountCount,
            MountName: def.Name,
            GunName: def.Gun.Name,
            GunCount: def.GunCount,
            Ammo: gunner.MountAmmo(idx),
            InitialAmmo: gunner.MountInitialAmmo(idx),
            CrewState: gunner.MountCrewState(idx),
            IsOccluded: gunner.MountIsOccluded(idx),
            IsZoomed: _gunnerZoomed,
            IsFiring: _gunnerTriggerHeld && gunner.MountAmmo(idx) > 0 && !gunner.MountIsOccluded(idx),
            AzimuthDeg: gunner.MountAzimuthDeg(idx),
            ElevationDeg: gunner.MountElevationDeg(idx),
            TargetAzimuthDeg: gunner.MountTargetAzimuthDeg(idx),
            TargetElevationDeg: gunner.MountTargetElevationDeg(idx),
            AzimuthCenterDeg: centerDeg,
            AzimuthHalfSpanDeg: halfSpanDeg,
            IsFull360: isFull360,
            ElevationMinDeg: def.ElevationMinDeg,
            ElevationMaxDeg: def.ElevationMaxDeg,
            BoreOnScreen: boreOnScreen,
            BoreScreenX: boreScreen.X,
            BoreScreenY: boreScreen.Y,
            ComputingSight: def.ComputingSight);
        _gunnerSightOverlay.SetState(in state);
    }

    private void HideGunnerSightOverlay()
    {
        _gunnerSightOverlay?.SetState(default);
    }

    private void SyncPlayerGunnerAudio()
    {
        if (_playerGunner is null || _audio is null)
        {
            return;
        }

        int count = Math.Min(_playerGunner.MountCount, _gunnerAudioLastFired.Length);
        if (!_gunnerAudioTrackerInit)
        {
            for (int i = 0; i < count; i++)
            {
                _gunnerAudioLastFired[i] = _playerGunner.MountFiredCount(i);
            }
            _gunnerAudioTrackerInit = true;
            return;
        }

        for (int i = 0; i < count; i++)
        {
            int now = _playerGunner.MountFiredCount(i);
            int deltaShots = now - _gunnerAudioLastFired[i];
            _gunnerAudioLastFired[i] = now;
            if (deltaShots <= 0)
            {
                continue;
            }

            // Always play player-manned turret shots; also play nearby AI turret shots softly.
            if (i == _playerGunner.ManualMountIndex || _cameraMode == CameraMode.Gunner)
            {
                GunMountDefinition def = _playerGunner.MountDefinition(i);
                int emit = Math.Min(deltaShots, 2);
                double pan = Math.Clamp(def.PivotBody.Y * 0.25, -0.6, 0.6);
                for (int k = 0; k < emit; k++)
                {
                    _audio.TriggerPlayerGunnerShot(def.Gun.Name, def.Gun.ProjectileMassKg, pan);
                }
            }
        }
    }

    private void SyncMouseModeForActiveView()
    {
        if (_isHeadlessDisplay || IsAutomatedCameraLocked())
        {
            return;
        }

        bool uiModalOpen = GetTree().Paused
            || (_inGameMenu is { IsOpen: true })
            || (_sortieDebriefPanel is { IsOpen: true })
            || (_mapEditor is { IsEditing: true });
        if (uiModalOpen)
        {
            Input.MouseMode = Input.MouseModeEnum.Visible;
            return;
        }

        if (_cameraMode == CameraMode.Gunner)
        {
            Input.MouseMode = Input.MouseModeEnum.Captured;
            return;
        }

        if (_bombsightOverlay is { IsInteractiveActive: true } overlay)
        {
            Input.MouseMode = overlay.IsRmbPanning
                ? Input.MouseModeEnum.Captured
                : Input.MouseModeEnum.Visible;
            return;
        }

        Input.MouseMode = Input.IsMouseButtonPressed(MouseButton.Right)
            ? Input.MouseModeEnum.Captured
            : Input.MouseModeEnum.Visible;
    }
}
