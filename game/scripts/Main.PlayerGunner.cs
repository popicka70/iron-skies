using System;
using System.Globalization;
using Godot;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Control;

namespace IronSkies.Game;

public partial class Main : Node3D
{
    private const double GunnerMouseDegPerPxBase = 0.14;
    private const double GunnerKeySlewDegPerSec = 55.0;

    private GunnerSightOverlay? _gunnerSightOverlay;
    private GunnerCameraRigState _gunnerRigState;
    private int _activeGunnerMountIndex;
    private string? _cliGunnerMount;
    private bool _gunnerZoomed;
    private bool _gunnerFreeLookHeld;
    private float _gunnerFreeLookDeltaYawRad;
    private float _gunnerFreeLookDeltaPitchRad;
    private float _gunnerCurrentFovDeg = GunnerCameraRig.HeroTrackFovDeg;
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
        else if (string.Equals(cameraOption, "observer", StringComparison.OrdinalIgnoreCase))
        {
            _cameraMode = CameraMode.Observer;
        }

        if (ReadUserOption("--gunner-mount") is { } mountOpt && !string.IsNullOrWhiteSpace(mountOpt))
        {
            _cliGunnerMount = mountOpt.Trim();
        }

        if ((ReadUserOption("--capture-station") ?? ReadUserOption("--station")) is { } stationOpt
            && !string.IsNullOrWhiteSpace(stationOpt))
        {
            _cliCaptureStationId = stationOpt.Trim();
        }

        if (HasUserFlag("--capture-station-ads") || HasUserFlag("--ads"))
        {
            _cliCaptureStationAds = true;
        }

        if (HasUserFlag("--crew-schematic"))
        {
            _cliPinCrewSchematic = true;
        }

        if (double.TryParse(
                ReadUserOption("--station-az"),
                NumberStyles.Float,
                CultureInfo.InvariantCulture,
                out double cliAz)
            && double.IsFinite(cliAz))
        {
            _cliStationAzDeg = cliAz;
        }

        if (double.TryParse(
                ReadUserOption("--station-el"),
                NumberStyles.Float,
                CultureInfo.InvariantCulture,
                out double cliEl)
            && double.IsFinite(cliEl))
        {
            _cliStationElDeg = cliEl;
        }
    }

    private void ApplyInitialPlayerGunnerCliState()
    {
        if (_crewManifest is null)
        {
            BuildCrewManifestForCurrentAircraft();
        }

        if (!string.IsNullOrEmpty(_cliCaptureStationId))
        {
            int stationIdx = ResolveCliStationIndex(_cliCaptureStationId);
            if (stationIdx >= 0)
            {
                EnterCrewStation(stationIdx, flashSchematic: false);
                ApplyCliStationAimIfRequested();
                return;
            }
        }

        if (_cameraMode == CameraMode.Observer)
        {
            if (_crewManifest is { ObserverStationCount: > 0 })
            {
                int obsIdx = _crewManifest.NextAvailableStation(
                    -1, CurrentCrewAliveMask(), CrewStationKind.Observer, +1);
                if (obsIdx >= 0)
                {
                    EnterCrewStation(obsIdx, flashSchematic: false);
                    return;
                }
            }

            _cameraMode = CameraMode.Cockpit;
            return;
        }

        if (_cameraMode == CameraMode.Bombardier)
        {
            if (_crewManifest is { HasNonPilotBombardier: true })
            {
                EnterCrewStation(_crewManifest.BombardierStationIndex, flashSchematic: false);
            }
            else
            {
                _cameraMode = CameraMode.Cockpit;
            }
            return;
        }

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
            int stationIdx = _crewManifest?.FindStationByMountIndex(_activeGunnerMountIndex) ?? -1;
            if (stationIdx >= 0)
            {
                EnterCrewStation(stationIdx, flashSchematic: false);
            }
            else
            {
                _playerGunner.TakeManualControl(_activeGunnerMountIndex);
                _gunnerZoomed = _cliCaptureStationAds;
            }
            ApplyCliStationAimIfRequested();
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

        BuildCrewStationHud();
    }

    private void ResetPlayerGunnerState()
    {
        _activeGunnerMountIndex = 0;
        _gunnerZoomed = false;
        _gunnerFreeLookHeld = false;
        _gunnerFreeLookDeltaYawRad = 0.0f;
        _gunnerFreeLookDeltaPitchRad = 0.0f;
        _gunnerCurrentFovDeg = GunnerCameraRig.HeroTrackFovDeg;
        _gunnerTriggerHeld = false;
        _prevGunnerStationKey = false;
        _prevGunnerNextMountKey = false;
        _gunnerAudioTrackerInit = false;
        _playerGunner?.ReleaseManualControl();
        _gunnerSightOverlay?.SetState(default);
        ResetCrewStationState();
    }

    private bool HasPlayerGunnerMounts() =>
        _playerGunner is { MountCount: > 0 };

    private void ReadGunnerStationControls()
    {
        bool lmbDown = Input.IsMouseButtonPressed(MouseButton.Left);
        _crewControl.UpdatePointerButtonState(lmbDown);

        bool modeKey = FlightInput.Pressed(FlightAction.CrewControlMode)
            || HotasInput.Pressed(HotasButton.CrewControlMode);
        if (modeKey && !_prevCrewControlModeKey)
        {
            ToggleCrewControlMode(fromSchematicClick: false);
        }
        _prevCrewControlModeKey = modeKey;

        bool schematicKey = FlightInput.Pressed(FlightAction.CrewStationSchematic)
            || HotasInput.Pressed(HotasButton.CrewStationSchematic);
        if (schematicKey && !_prevCrewSchematicKey)
        {
            ToggleCrewControlMode(fromSchematicClick: false);
        }
        _prevCrewSchematicKey = schematicKey;

        bool stationKey = FlightInput.Pressed(FlightAction.GunnerStation)
            || HotasInput.Pressed(HotasButton.GunnerStation);
        if (stationKey && !_prevGunnerStationKey)
        {
            HandleGunnerStationKey();
        }
        _prevGunnerStationKey = stationKey;

        bool nextMountKey = FlightInput.Pressed(FlightAction.GunnerNextMount)
            || HotasInput.Pressed(HotasButton.GunnerNextMount);
        if (nextMountKey && !_prevGunnerNextMountKey)
        {
            CycleGunnerMount(+1);
        }
        _prevGunnerNextMountKey = nextMountKey;

        bool prevMountKey = FlightInput.Pressed(FlightAction.GunnerPrevMount)
            || HotasInput.Pressed(HotasButton.GunnerPrevMount);
        if (prevMountKey && !_prevGunnerPrevMountKey)
        {
            CycleGunnerMount(-1);
        }
        _prevGunnerPrevMountKey = prevMountKey;

        if (HasPlayerGunnerMounts())
        {
            bool roeKey = FlightInput.Pressed(FlightAction.GunnerRoeCycle)
                || HotasInput.Pressed(HotasButton.GunnerRoeCycle);
            if (roeKey && !_prevGunnerRoeKey)
            {
                GunnerRoe nextRoe = _playerGunner!.CycleRoe();
                ShowCrewStationStatus(
                    nextRoe == GunnerRoe.HoldFire ? "crew.hud.roe_hold_fire" : "crew.hud.roe_fire_at_will",
                    nextRoe == GunnerRoe.HoldFire ? "AI GUNNERS: HOLD FIRE" : "AI GUNNERS: FIRE AT WILL");
            }
            _prevGunnerRoeKey = roeKey;

            bool rangeKey = FlightInput.Pressed(FlightAction.GunnerRangeCycle)
                || HotasInput.Pressed(HotasButton.GunnerRangeCycle);
            if (rangeKey && !_prevGunnerRangeKey)
            {
                GunnerRangeBand nextBand = _playerGunner!.CycleRangeBand();
                string key = nextBand switch
                {
                    GunnerRangeBand.Close => "crew.hud.range_close",
                    GunnerRangeBand.Normal => "crew.hud.range_normal",
                    _ => "crew.hud.range_long",
                };
                string fallback = nextBand switch
                {
                    GunnerRangeBand.Close => "AI RANGE: CLOSE (350 m)",
                    GunnerRangeBand.Normal => "AI RANGE: NORMAL (650 m)",
                    _ => "AI RANGE: LONG (1000 m)",
                };
                ShowCrewStationStatus(key, fallback);
            }
            _prevGunnerRangeKey = rangeKey;
        }
        else
        {
            _prevGunnerRoeKey = false;
            _prevGunnerRangeKey = false;
        }

        if (_cameraMode == CameraMode.Gunner)
        {
            if (!HasPlayerGunnerMounts() || _sim.Destroyed)
            {
                ReturnToPilotSeat(flashSchematic: false);
                return;
            }

            _activeGunnerMountIndex = Math.Clamp(_activeGunnerMountIndex, 0, _playerGunner!.MountCount - 1);
            if (_playerGunner.ManualMountIndex != _activeGunnerMountIndex)
            {
                _playerGunner.TakeManualControl(_activeGunnerMountIndex);
            }

            bool reloadKey = FlightInput.Pressed(FlightAction.GunnerReload)
                || HotasInput.Pressed(HotasButton.GunnerReload);
            if (reloadKey && !_prevGunnerReloadKey)
            {
                _playerGunner.RequestManualReload(_activeGunnerMountIndex);
            }
            _prevGunnerReloadKey = reloadKey;

            bool pointerOverSchematic = IsPointerOverCrewSchematic()
                || (_kneeboardPanel is { IsPointerOverPanel: true });
            bool uiModalOpen = _kneeboardPanel is { IsLargeOpen: true }
                || (_inGameMenu is { IsOpen: true })
                || (_sortieDebriefPanel is { IsOpen: true });
            bool mouseCaptured = Input.MouseMode == Input.MouseModeEnum.Captured;
            bool canMouseFire = _crewControl.CanFireGunnerMouseWeapons(
                CrewStationRole.Gunner, pointerOverSchematic, mouseCaptured, uiModalOpen);
            bool canKeyFire = _crewControl.CanFireGunnerKeyboardWeapons(CrewStationRole.Gunner, uiModalOpen);
            bool trigger = (canMouseFire && lmbDown)
                || (canKeyFire && (FlightInput.Pressed(FlightAction.Fire) || HotasInput.Pressed(HotasButton.Fire)));
            bool canAds = _crewControl.CanAdsGunner(CrewStationRole.Gunner, uiModalOpen);
            _gunnerTriggerHeld = trigger;
            _gunnerZoomed = canAds && (_cliCaptureStationAds || Input.IsMouseButtonPressed(MouseButton.Right));
            _gunnerFreeLookHeld = canAds && Input.IsMouseButtonPressed(MouseButton.Middle);

            double targetAz = _cliStationAzDeg ?? _playerGunner.MountTargetAzimuthDeg(_activeGunnerMountIndex);
            double targetEl = _cliStationElDeg ?? _playerGunner.MountTargetElevationDeg(_activeGunnerMountIndex);
            _playerGunner.SetManualAim(_activeGunnerMountIndex, targetAz, targetEl, trigger);
        }
        else
        {
            _prevGunnerReloadKey = false;
            if (_playerGunner is { ManualMountIndex: >= 0 })
            {
                _gunnerTriggerHeld = false;
                _gunnerZoomed = false;
                _gunnerFreeLookHeld = false;
                _playerGunner.ReleaseManualControl();
            }
        }
    }

    private bool IsPointerOverCrewSchematic()
    {
        if (_crewSchematicOverlay is not { Visible: true } schematic)
        {
            return false;
        }

        return Input.MouseMode != Input.MouseModeEnum.Captured
            && (schematic.IsPointerInside || schematic.GetGlobalRect().HasPoint(GetViewport().GetMousePosition()));
    }

    private void HandleGunnerStationKey()
    {
        if (HasPlayerGunnerMounts())
        {
            if (_cameraMode != CameraMode.Gunner)
            {
                int stationIdx = _crewManifest?.FindStationByMountIndex(_activeGunnerMountIndex) ?? -1;
                ulong alive = CurrentCrewAliveMask();
                if (stationIdx < 0 || (_crewManifest is not null && !_crewManifest.IsStationAvailable(stationIdx, alive)))
                {
                    stationIdx = _crewManifest?.NextAvailableStation(-1, alive, CrewStationKind.Gunner, +1) ?? -1;
                }

                if (stationIdx >= 0)
                {
                    EnterCrewStation(stationIdx, flashSchematic: true);
                }
                else
                {
                    EnterGunnerStation(_activeGunnerMountIndex);
                }
                return;
            }

            // Multi-gunner aircraft: F7 cycles through gunner stations; F1 returns to Pilot.
            // Single-gunner aircraft: F7 toggles back to Pilot cleanly.
            if ((_crewManifest?.GunnerStationCount ?? _playerGunner!.MountCount) > 1)
            {
                CycleGunnerMount(+1);
            }
            else
            {
                ReturnToPilotSeat(flashSchematic: true);
            }
            return;
        }

        if (_crewManifest is { ObserverStationCount: > 0 })
        {
            ulong alive = CurrentCrewAliveMask();
            int cur = _cameraMode == CameraMode.Observer ? _activeCrewStationIndex : -1;
            int nextObs = _crewManifest.NextAvailableStation(cur, alive, CrewStationKind.Observer, +1);
            if (nextObs >= 0 && nextObs != _activeCrewStationIndex)
            {
                EnterCrewStation(nextObs, flashSchematic: true);
            }
            else
            {
                ReturnToPilotSeat(flashSchematic: true);
            }
            return;
        }

        ShowCrewStationStatus("gunner.hud.no_gunners", "NO DEFENSIVE GUNNERS");
    }

    private void EnterGunnerStation(int mountIndex)
    {
        if (!HasPlayerGunnerMounts())
        {
            return;
        }

        int normalized = ((mountIndex % _playerGunner!.MountCount) + _playerGunner.MountCount)
            % _playerGunner.MountCount;
        int stationIdx = _crewManifest?.FindStationByMountIndex(normalized) ?? -1;
        if (stationIdx >= 0)
        {
            EnterCrewStation(stationIdx, flashSchematic: true);
            return;
        }

        EnsureCrewStationAutopilot();
        _bombsightEyepieceActive = false;
        _activeGunnerMountIndex = normalized;
        _cameraMode = CameraMode.Gunner;
        _gunnerZoomed = _cliCaptureStationAds;
        _gunnerTriggerHeld = false;
        _gunnerFreeLookHeld = false;
        _gunnerRigState.Reset();
        _playerGunner.TakeManualControl(_activeGunnerMountIndex);
        SyncMouseModeForActiveView();
    }

    private void ExitGunnerStation(CameraMode targetMode)
    {
        if (targetMode == CameraMode.Cockpit)
        {
            ReturnToPilotSeat(flashSchematic: true);
            return;
        }

        bool wasAway = _awayFromPilotSeat || IsNonPilotCrewStationMode(_cameraMode);
        _cameraMode = targetMode;
        _activeCrewStationIndex = 0;
        _gunnerZoomed = false;
        _gunnerTriggerHeld = false;
        _gunnerFreeLookHeld = false;
        _playerGunner?.ReleaseManualControl();
        HideGunnerSightOverlay();
        _aircraft?.SetActiveCrewStation(null, isFirstPersonStation: false);
        if (wasAway && targetMode != CameraMode.BombBay)
        {
            NotifyReturnedToPilotSeat();
        }
        SyncMouseModeForActiveView();
    }

    private void CycleGunnerMount(int delta)
    {
        if (!HasPlayerGunnerMounts())
        {
            if (_crewManifest is { ObserverStationCount: > 0 })
            {
                ulong aliveObs = CurrentCrewAliveMask();
                int curObs = _cameraMode == CameraMode.Observer ? _activeCrewStationIndex : -1;
                int nextObs = _crewManifest.NextAvailableStation(curObs, aliveObs, CrewStationKind.Observer, delta);
                if (nextObs >= 0)
                {
                    EnterCrewStation(nextObs, flashSchematic: true);
                }
            }
            return;
        }

        if (_crewManifest is not null)
        {
            ulong alive = CurrentCrewAliveMask();
            int curStation = _cameraMode == CameraMode.Gunner
                ? _activeCrewStationIndex
                : _crewManifest.FindStationByMountIndex(_activeGunnerMountIndex);
            int nextStation = _crewManifest.NextAvailableStation(
                _cameraMode == CameraMode.Gunner ? curStation : -1,
                alive,
                CrewStationKind.Gunner,
                delta);
            if (nextStation >= 0)
            {
                EnterCrewStation(nextStation, flashSchematic: true);
                return;
            }
        }

        if (_cameraMode != CameraMode.Gunner)
        {
            EnterGunnerStation(_activeGunnerMountIndex);
            return;
        }

        int count = _playerGunner!.MountCount;
        int next = ((_activeGunnerMountIndex + delta) % count + count) % count;
        EnterGunnerStation(next);
    }

    private void SelectGunnerMountDirect(int index)
    {
        if (!HasPlayerGunnerMounts() || index < 0 || index >= _playerGunner!.MountCount)
        {
            return;
        }

        int stationIdx = _crewManifest?.FindStationByMountIndex(index) ?? -1;
        if (stationIdx >= 0)
        {
            EnterCrewStation(stationIdx, flashSchematic: true);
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

        double fovScale = _gunnerCurrentFovDeg / GunnerCameraRig.HeroTrackFovDeg;
        double degPerPx = GunnerMouseDegPerPxBase * fovScale;
        double dAz = dx * degPerPx;
        double dEl = -dy * degPerPx;
        _cliStationAzDeg = null;
        _cliStationElDeg = null;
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
        if (Math.Abs(dAz) > 1e-6 || Math.Abs(dEl) > 1e-6)
        {
            _cliStationAzDeg = null;
            _cliStationElDeg = null;
            _playerGunner!.ApplyManualAimDelta(_activeGunnerMountIndex, dAz, dEl, _gunnerTriggerHeld);
        }
    }

    private bool HandleGunnerUnhandledInput(InputEvent @event)
    {
        // Digits 1-9 / 0 jump directly to stations in CrewManifest when in any non-pilot
        // crew station or while the Crew Station Schematic (Ctrl+C / 3.5 s flash) is showing.
        if (_crewManifest is { HasNonPilotStations: true }
            && (IsNonPilotCrewStationMode(_cameraMode) || (_crewSchematicOverlay is { IsShowing: true }))
            && @event is InputEventKey key && key.Pressed && !key.Echo
            && !key.CtrlPressed && !key.AltPressed && !key.ShiftPressed)
        {
            int stationIdx = key.PhysicalKeycode switch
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
                Key.Key0 => 9,
                _ => -1,
            };
            if (stationIdx >= 0 && stationIdx < _crewManifest.StationCount)
            {
                EnterCrewStation(stationIdx, flashSchematic: true);
                return true;
            }
        }

        if (_cameraMode == CameraMode.Observer)
        {
            if (@event is InputEventMouseButton obsBtn && obsBtn.ButtonIndex == MouseButton.Middle)
            {
                if (!_isHeadlessDisplay && !IsAutomatedCameraLocked() && _crewSchematicOverlay is not { IsPinned: true })
                {
                    Input.MouseMode = obsBtn.Pressed
                        ? Input.MouseModeEnum.Captured
                        : Input.MouseModeEnum.Visible;
                }
                return true;
            }

            if (@event is InputEventMouseMotion obsMotion
                && (Input.IsMouseButtonPressed(MouseButton.Right)
                    || Input.IsMouseButtonPressed(MouseButton.Middle)))
            {
                ApplyObserverMouseDelta(obsMotion.Relative.X, obsMotion.Relative.Y);
                return true;
            }

            return false;
        }

        if (_cameraMode != CameraMode.Gunner || !HasPlayerGunnerMounts())
        {
            return false;
        }

        bool mouseCaptured = Input.MouseMode == Input.MouseModeEnum.Captured;
        if (@event is InputEventMouseMotion motion)
        {
            if (IsAutomatedCameraLocked())
            {
                return true;
            }

            if (!_crewControl.CanAimGunnerWithMouse(CrewStationRole.Gunner, mouseCaptured))
            {
                return false;
            }

            if (_gunnerFreeLookHeld)
            {
                _gunnerFreeLookDeltaYawRad += -motion.Relative.X * 0.004f;
                _gunnerFreeLookDeltaPitchRad += -motion.Relative.Y * 0.004f;
            }
            else
            {
                ApplyGunnerMouseDelta(motion.Relative.X, motion.Relative.Y);
            }
            return true;
        }

        if (@event is InputEventMouseButton button)
        {
            if (button.ButtonIndex == MouseButton.Left)
            {
                if (!button.Pressed)
                {
                    _crewControl.UpdatePointerButtonState(lmbCurrentlyDown: false);
                    if (_gunnerTriggerHeld)
                    {
                        _gunnerTriggerHeld = false;
                        _playerGunner!.SetManualAim(
                            _activeGunnerMountIndex,
                            _playerGunner.MountTargetAzimuthDeg(_activeGunnerMountIndex),
                            _playerGunner.MountTargetElevationDeg(_activeGunnerMountIndex),
                            trigger: false);
                    }
                    return _crewControl.IsOperatingGunnerWeapon(CrewStationRole.Gunner);
                }

                GunnerWorldClickResult clickResult = _crewControl.OnGunnerWorldLeftClick(
                    IsPointerOverCrewSchematic(), mouseCaptured);
                if (clickResult == GunnerWorldClickResult.IgnoredOverSchematic)
                {
                    return false;
                }

                if (clickResult == GunnerWorldClickResult.EnteredWeaponControlWithoutFiring)
                {
                    _crewSchematicOverlay?.SetPinned(false);
                    _gunnerTriggerHeld = false;
                    SyncMouseModeForActiveView();
                    ShowCrewStationStatus("crew.hud.status_weapon_live", "WEAPON CONTROL: LIVE", 1.8);
                    return true;
                }

                if (clickResult == GunnerWorldClickResult.SuppressedByLatch)
                {
                    _gunnerTriggerHeld = false;
                    return true;
                }

                _gunnerTriggerHeld = true;
                _playerGunner!.SetManualAim(
                    _activeGunnerMountIndex,
                    _playerGunner.MountTargetAzimuthDeg(_activeGunnerMountIndex),
                    _playerGunner.MountTargetElevationDeg(_activeGunnerMountIndex),
                    trigger: true);
                return true;
            }

            if (button.ButtonIndex == MouseButton.Middle)
            {
                if (!_crewControl.CanAdsGunner(CrewStationRole.Gunner))
                {
                    return false;
                }
                _gunnerFreeLookHeld = button.Pressed;
                return true;
            }

            if (button.ButtonIndex == MouseButton.Right)
            {
                if (!_crewControl.CanAdsGunner(CrewStationRole.Gunner))
                {
                    return false;
                }
                if (!IsAutomatedCameraLocked() && _screenshotPath is null)
                {
                    _cliCaptureStationAds = false;
                }
                _gunnerZoomed = button.Pressed;
                return true;
            }

            if (button.Pressed && button.ButtonIndex == MouseButton.WheelUp
                && _crewControl.IsOperatingGunnerWeapon(CrewStationRole.Gunner))
            {
                CycleGunnerMount(-1);
                return true;
            }

            if (button.Pressed && button.ButtonIndex == MouseButton.WheelDown
                && _crewControl.IsOperatingGunnerWeapon(CrewStationRole.Gunner))
            {
                CycleGunnerMount(+1);
                return true;
            }

            return false;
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

        Vector3 aircraftPos = SimBridge.ToGodot(_viewPosition, _renderOrigin);
        Basis aircraftBasis = SimBridge.ToGodot(_viewOrientation);
        if (_renderOrigin.Globe is { } globe)
        {
            aircraftBasis = globe.Orientation(_viewPosition, aircraftBasis);
        }

        HeadTrackingPose headPose = EvaluateCrewStationHeadTracking(_definition.Id);
        var rigInput = new GunnerCameraRigInput(
            MountIndex: _activeGunnerMountIndex,
            AdsRequested: _gunnerZoomed,
            FreeLookHeld: _gunnerFreeLookHeld,
            FreeLookDeltaYawRad: _gunnerFreeLookDeltaYawRad,
            FreeLookDeltaPitchRad: _gunnerFreeLookDeltaPitchRad,
            CameraShakeEnabled: GameSettings.CockpitCameraShakeEnabled && !IsAutomatedCameraLocked(),
            HeadPose: headPose,
            DeltaSeconds: delta);
        _gunnerFreeLookDeltaYawRad = 0.0f;
        _gunnerFreeLookDeltaPitchRad = 0.0f;

        if (GunnerCameraRig.TryComputeRigPose(
                _aircraft,
                _playerGunner,
                aircraftPos,
                aircraftBasis,
                in rigInput,
                ref _gunnerRigState,
                out GunnerCameraRigPose pose))
        {
            _gunnerCurrentFovDeg = pose.FovDeg;
            _camera.Fov = pose.FovDeg;
            _camera.GlobalTransform = new Transform3D(pose.CameraBasisWorld, pose.CameraPosWorld);
            _aircraft.SetCrewStationCamera(pose.CameraBasisWorld, aircraftBasis, pose.SeatOffsetWorld);
            UpdateGunnerSightOverlay(pose.BoreWorldPoint, pose.IsHeroStation);
            return;
        }

        UpdateCockpitCamera(delta, _aircraft.HasActiveHeroCockpit);
    }

    private void UpdateGunnerSightOverlay(Vector3 boreWorldPoint, bool isHeroStation)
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
        GunnerMountTelemetry mt = gunner.GetMountTelemetry(idx);
        GunnerSystem.GetAzimuthArcBounds(def, out double centerDeg, out double halfSpanDeg, out bool isFull360);

        bool boreOnScreen = !_camera.IsPositionBehind(boreWorldPoint);
        Vector2 boreScreen = boreOnScreen ? _camera.UnprojectPosition(boreWorldPoint) : Vector2.Zero;
        CrewStationDefinition? station = GetActiveCrewStation();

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
            IsOccluded: mt.IsCutout,
            IsZoomed: _gunnerZoomed,
            IsFiring: _gunnerTriggerHeld && mt.TotalAmmoRemaining > 0 && !mt.IsCutout && !mt.IsReloading && !mt.IsOverheated,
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
            ComputingSight: def.ComputingSight,
            HasHeroStation: isHeroStation,
            IsObserverStation: false,
            StationDisplayNameKey: station?.DisplayNameKey ?? $"crew.station.{def.Name}",
            FeedKind: def.FeedKind,
            AmmoInMag: mt.AmmoInMag,
            MagazineCapacity: def.MagazineCapacity,
            ReserveMagazines: mt.ReserveMagazines,
            IsReloading: mt.IsReloading,
            ReloadProgress: (float)mt.ReloadProgress,
            BarrelHeat: (float)mt.BarrelHeat,
            IsOverheated: mt.IsOverheated,
            TriggerBlockedByCutout: mt.TriggerBlockedByCutout,
            AiRoe: gunner.Roe,
            AiRangeBand: gunner.RangeBand,
            HudVisible: _hudVisible,
            IsWeaponOperating: _crewControl.IsOperatingGunnerWeapon(CrewStationRole.Gunner),
            ModeToggleKeyLabel: CurrentCrewModeKeyLabel());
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
                _gunnerAudioWasReloading[i] = _playerGunner.MountIsReloading(i);
                _gunnerAudioWasOverheated[i] = _playerGunner.MountIsOverheated(i);
            }
            _gunnerAudioTrackerInit = true;
            return;
        }

        int activeMount = _cameraMode == CameraMode.Gunner ? _activeGunnerMountIndex : -1;
        for (int i = 0; i < count; i++)
        {
            int now = _playerGunner.MountFiredCount(i);
            int deltaShots = now - _gunnerAudioLastFired[i];
            _gunnerAudioLastFired[i] = now;

            GunnerMountTelemetry mt = _playerGunner.GetMountTelemetry(i);
            bool wasRel = _gunnerAudioWasReloading[i];
            bool wasHeat = _gunnerAudioWasOverheated[i];
            _gunnerAudioWasReloading[i] = mt.IsReloading;
            _gunnerAudioWasOverheated[i] = mt.IsOverheated;

            GunMountDefinition def = _playerGunner.MountDefinition(i);
            float calMm = MuzzleFlashVisualModel.InferCaliberMm(def.Gun);
            float pan = (float)Math.Clamp(def.PivotBody.Y * 0.25, -0.6, 0.6);

            if (i == activeMount)
            {
                if (deltaShots > 0)
                {
                    int emit = Math.Min(deltaShots, 2);
                    for (int k = 0; k < emit; k++)
                    {
                        _audio.PlayGunnerStationCue(GunnerAudioCue.BreechShot, calMm, pan);
                        _audio.PlayGunnerStationCue(GunnerAudioCue.BrassClink, calMm, pan);
                    }
                }

                if (mt.TriggerBlockedByCutout)
                {
                    _audio.PlayGunnerStationCue(GunnerAudioCue.InterrupterCutoutClick, calMm);
                }

                if (!wasRel && mt.IsReloading)
                {
                    _audio.PlayGunnerStationCue(GunnerAudioCue.DrumReloadStart, calMm);
                }
                else if (wasRel && !mt.IsReloading)
                {
                    _audio.PlayGunnerStationCue(GunnerAudioCue.DrumReloadComplete, calMm);
                }

                if ((!wasHeat && mt.IsOverheated) || (mt.IsOverheated && _gunnerTriggerHeld))
                {
                    _audio.PlayGunnerStationCue(GunnerAudioCue.OverheatStop, calMm);
                }
            }
            else if (deltaShots > 0 && (i == _playerGunner.ManualMountIndex || _cameraMode == CameraMode.Gunner || _cameraMode == CameraMode.Cockpit))
            {
                int emit = Math.Min(deltaShots, 2);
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
            || (_mapEditor is { IsEditing: true })
            || (_kneeboardPanel is { IsLargeOpen: true });
        bool capture = _crewControl.ShouldCaptureMouse(
            CurrentCrewStationRole(),
            uiModalOpen,
            IsFullScreenBombsightActive(),
            _bombsightOverlay is { IsRmbPanning: true },
            Input.IsMouseButtonPressed(MouseButton.Right),
            Input.IsMouseButtonPressed(MouseButton.Middle));
        Input.MouseMode = capture
            ? Input.MouseModeEnum.Captured
            : Input.MouseModeEnum.Visible;
    }
}
