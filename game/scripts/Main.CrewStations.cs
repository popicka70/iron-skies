using System;
using System.Globalization;
using Godot;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Math;

namespace IronSkies.Game;

public partial class Main : Node3D
{
    private const double ObserverYawLimitRad = 2.53;
    private const double ObserverPitchMinRad = -1.25;
    private const double ObserverPitchMaxRad = 1.15;

    private CrewManifest? _crewManifest;
    private CanvasLayer? _crewSchematicLayer;
    private CrewStationSchematicOverlay? _crewSchematicOverlay;
    private readonly CrewStationControlModel _crewControl = new();
    private int _activeCrewStationIndex;
    private double _observerLookYawRad;
    private double _observerLookPitchRad;

    private string? _cliCaptureStationId;
    private bool _cliCaptureStationAds;
    private bool _cliPinCrewSchematic;
    private double? _cliStationAzDeg;
    private double? _cliStationElDeg;
    private bool _crewAutopilotTest;
    private bool _crewStationTest;

    private bool _prevCrewSchematicKey;
    private bool _prevCrewControlModeKey;
    private bool _prevGunnerPrevMountKey;
    private bool _prevGunnerReloadKey;
    private bool _prevGunnerRoeKey;
    private bool _prevGunnerRangeKey;

    private Key _cachedCrewModeKey = Key.None;
    private FlightModifiers _cachedCrewModeMods = FlightModifiers.None;
    private string _cachedCrewModeKeyLabel = "~";

    private readonly bool[] _gunnerAudioWasReloading = new bool[16];
    private readonly bool[] _gunnerAudioWasOverheated = new bool[16];

    private static bool IsInteriorCrewStationMode(CameraMode mode) =>
        mode is CameraMode.Cockpit
            or CameraMode.Bombardier
            or CameraMode.Gunner
            or CameraMode.Observer;

    private static bool IsNonPilotCrewStationMode(CameraMode mode) =>
        mode is CameraMode.Bombardier
            or CameraMode.Gunner
            or CameraMode.Observer;

    private CrewStationRole CurrentCrewStationRole() => _cameraMode switch
    {
        CameraMode.Gunner => CrewStationRole.Gunner,
        CameraMode.Bombardier => CrewStationRole.Bombardier,
        CameraMode.Observer => CrewStationRole.Observer,
        _ => CrewStationRole.Pilot,
    };

    private bool IsFullScreenBombsightActive() =>
        _bombsightOverlay is { IsFullScreenInteractive: true };

    private string CurrentCrewModeKeyLabel()
    {
        Key key = FlightInput.Get(FlightAction.CrewControlMode);
        FlightModifiers mods = FlightInput.GetModifiers(FlightAction.CrewControlMode);
        if (key != _cachedCrewModeKey || mods != _cachedCrewModeMods)
        {
            _cachedCrewModeKey = key;
            _cachedCrewModeMods = mods;
            _cachedCrewModeKeyLabel = key == Key.None
                ? FlightInput.KeyName(FlightAction.CrewStationSchematic)
                : FlightInput.KeyName(FlightAction.CrewControlMode);
        }

        return _cachedCrewModeKeyLabel;
    }

    private CrewStationDefinition? GetActiveCrewStation() =>
        _crewManifest is not null && (uint)_activeCrewStationIndex < (uint)_crewManifest.StationCount
            ? _crewManifest[_activeCrewStationIndex]
            : null;

    private bool IsActiveStationOpenSlipstream()
    {
        if (_cameraMode == CameraMode.Gunner && HasPlayerGunnerMounts())
        {
            int idx = Math.Clamp(_activeGunnerMountIndex, 0, _playerGunner!.MountCount - 1);
            if (_playerGunner.MountDefinition(idx).IsOpenSlipstream)
            {
                return true;
            }
        }

        return GetActiveCrewStation()?.IsOpenSlipstream ?? false;
    }

    private void GetActiveStationBodyCoords(out float bodyX, out float bodyY)
    {
        if (_cameraMode == CameraMode.Gunner && HasPlayerGunnerMounts())
        {
            int idx = Math.Clamp(_activeGunnerMountIndex, 0, _playerGunner!.MountCount - 1);
            Vec3 pivot = _playerGunner.MountDefinition(idx).PivotBody;
            bodyX = (float)pivot.X;
            bodyY = (float)pivot.Y;
            return;
        }

        if (GetActiveCrewStation() is { EyeBody: { } eye })
        {
            bodyX = (float)eye.X;
            bodyY = (float)eye.Y;
            return;
        }

        if (_cameraMode == CameraMode.Bombardier && _bombingSpec?.Station is { } st)
        {
            bodyX = (float)st.EyeBody.X;
            bodyY = (float)st.EyeBody.Y;
            return;
        }

        bodyX = 0.0f;
        bodyY = 0.0f;
    }

    private void ResolveActiveCrewStationVisualTarget(out string? stationId, out bool usesSharedCockpit)
    {
        CrewStationDefinition? active = GetActiveCrewStation();
        if (_cameraMode == CameraMode.Gunner && HasPlayerGunnerMounts())
        {
            int idx = Math.Clamp(_activeGunnerMountIndex, 0, _playerGunner!.MountCount - 1);
            stationId = _playerGunner.MountName(idx);
            usesSharedCockpit = active?.UsesSharedCockpit ?? false;
            return;
        }

        if (_cameraMode == CameraMode.Bombardier)
        {
            stationId = "bombardier";
            usesSharedCockpit = active?.UsesSharedCockpit ?? false;
            return;
        }

        if (_cameraMode == CameraMode.Observer && active is { Kind: CrewStationKind.Observer })
        {
            stationId = active.Id;
            usesSharedCockpit = active.UsesSharedCockpit;
            return;
        }

        stationId = null;
        usesSharedCockpit = false;
    }

    private void BuildCrewStationHud()
    {
        if (_crewSchematicOverlay is not null)
        {
            return;
        }

        _crewSchematicLayer = new CanvasLayer
        {
            Name = "CrewStationSchematicLayer",
            Layer = 10,
        };
        AddChild(_crewSchematicLayer);

        _crewSchematicOverlay = new CrewStationSchematicOverlay
        {
            Name = "CrewStationSchematicOverlay",
        };
        _crewSchematicLayer.AddChild(_crewSchematicOverlay);
        _crewSchematicOverlay.PointerInteractionStarted += OnCrewSchematicPointerPressed;
        _crewSchematicOverlay.StationClicked += OnCrewSchematicStationClicked;
        _crewSchematicOverlay.ModeButtonClicked += OnCrewSchematicModeButtonClicked;

        if (_crewManifest is not null)
        {
            _crewSchematicOverlay.Configure(_crewManifest);
            if (_cliPinCrewSchematic)
            {
                _crewControl.EnterStationSelect(CurrentCrewStationRole(), pinSchematic: true);
                _crewSchematicOverlay.SetPinned(true);
            }
        }
    }

    private void OnCrewSchematicPointerPressed()
    {
        _crewControl.OnSchematicPointerPressed();
        _gunnerTriggerHeld = false;
        _fire = false;
    }

    private void OnCrewSchematicStationClicked(int stationIndex)
    {
        EnterCrewStation(stationIndex, flashSchematic: true, fromSchematicClick: true);
    }

    private void OnCrewSchematicModeButtonClicked()
    {
        ToggleCrewControlMode(fromSchematicClick: true);
    }

    private void ToggleCrewControlMode(bool fromSchematicClick)
    {
        CrewStationRole role = CurrentCrewStationRole();
        if (!_crewControl.ToggleControlMode(
                role,
                _crewManifest is { HasNonPilotStations: true },
                IsFullScreenBombsightActive(),
                latchLmbRelease: fromSchematicClick))
        {
            return;
        }

        _crewSchematicOverlay?.SetPinned(_crewControl.IsSchematicPinned);
        if (role == CrewStationRole.Gunner)
        {
            if (!_crewControl.IsOperatingGunnerWeapon(CrewStationRole.Gunner))
            {
                _gunnerTriggerHeld = false;
                _gunnerZoomed = false;
                _gunnerFreeLookHeld = false;
                if (HasPlayerGunnerMounts())
                {
                    int idx = Math.Clamp(_activeGunnerMountIndex, 0, _playerGunner!.MountCount - 1);
                    _playerGunner.SetManualAim(
                        idx,
                        _playerGunner.MountTargetAzimuthDeg(idx),
                        _playerGunner.MountTargetElevationDeg(idx),
                        trigger: false);
                }
                ShowCrewStationStatus("crew.hud.status_station_select", "CREW SELECT: WEAPONS SAFE", 1.8);
            }
            else
            {
                ShowCrewStationStatus("crew.hud.status_weapon_live", "WEAPON CONTROL: LIVE", 1.8);
            }
        }

        SyncMouseModeForActiveView();
    }

    private void BuildCrewManifestForCurrentAircraft()
    {
        GunMountDefinition[]? mounts = null;
        if (_playerGunner is { MountCount: > 0 } gunner)
        {
            mounts = new GunMountDefinition[gunner.MountCount];
            for (int i = 0; i < mounts.Length; i++)
            {
                mounts[i] = gunner.MountDefinition(i);
            }
        }

        string? crewJson = LoadCrewJsonForAircraft(_definition.Id);
        _crewManifest = CrewManifest.Build(_definition.Id, _bombingSpec, mounts, crewJson);
        _activeCrewStationIndex = _crewManifest.PilotStationIndex;

        if (_crewSchematicOverlay is not null)
        {
            _crewSchematicOverlay.Configure(_crewManifest);
            if (_cliPinCrewSchematic)
            {
                _crewControl.EnterStationSelect(CurrentCrewStationRole(), pinSchematic: true);
                _crewSchematicOverlay.SetPinned(true);
            }
        }
    }

    private static string? LoadCrewJsonForAircraft(string aircraftId)
    {
        string path = $"res://assets/aircraft/{aircraftId}/crew.json";
        return FileAccess.FileExists(path) ? FileAccess.GetFileAsString(path) : null;
    }

    private void ResetCrewStationState()
    {
        _crewControl.Reset();
        _activeCrewStationIndex = 0;
        _observerLookYawRad = 0.0;
        _observerLookPitchRad = 0.0;
        _prevCrewSchematicKey = false;
        _prevCrewControlModeKey = false;
        _prevGunnerPrevMountKey = false;
        _prevGunnerReloadKey = false;
        _prevGunnerRoeKey = false;
        _prevGunnerRangeKey = false;
        _gunnerRigState.Reset();
        _crewSchematicOverlay?.HideImmediate();
        _aircraft?.SetActiveCrewStation(null, isFirstPersonStation: false);
        _audio?.SetCrewStationAcoustics(false, false, 0.0f, 0.0f, 0.0f);
        _audio?.UpdateTurretMotorHum(false, 0.0f, false);
    }

    private ulong CurrentCrewAliveMask() =>
        _crewManifest is null
            ? 0UL
            : _crewManifest.BuildCrewAliveMask(_playerGunner, pilotAlive: _sim is null || !_sim.Destroyed);

    private void ShowCrewStationStatus(string localeKey, string fallback, double seconds = 2.2)
    {
        ShowHeadTrackStatus(
            LocalizationService.Catalog.ContainsKey(localeKey)
                ? LocalizationService.Tr(localeKey)
                : fallback,
            seconds);
    }

    private void EnterCrewStation(int stationIndex, bool flashSchematic = true, bool fromSchematicClick = false)
    {
        if (_crewManifest is null || (uint)stationIndex >= (uint)_crewManifest.StationCount)
        {
            return;
        }

        if (stationIndex == _crewManifest.PilotStationIndex)
        {
            ReturnToPilotSeat(flashSchematic, fromSchematicClick);
            return;
        }

        ulong aliveMask = CurrentCrewAliveMask();
        if (!_crewManifest.IsStationAvailable(stationIndex, aliveMask))
        {
            ShowCrewStationStatus("crew.hud.kia", "CREW INCAPACITATED");
            return;
        }

        CrewStationDefinition station = _crewManifest[stationIndex];
        _activeCrewStationIndex = stationIndex;

        if (station.RequiresLeavingPilotSeat)
        {
            EnsureCrewStationAutopilot();
        }

        switch (station.Kind)
        {
            case CrewStationKind.Gunner when HasPlayerGunnerMounts()
                && station.LinkedMountIndex >= 0
                && station.LinkedMountIndex < _playerGunner!.MountCount:
                _bombsightEyepieceActive = false;
                _activeGunnerMountIndex = station.LinkedMountIndex;
                _cameraMode = CameraMode.Gunner;
                _crewControl.OnStationEntered(CrewStationRole.Gunner, fromSchematicClick);
                if (_cliPinCrewSchematic)
                {
                    _crewControl.EnterStationSelect(CrewStationRole.Gunner, pinSchematic: true);
                }
                _gunnerZoomed = _crewControl.CanAdsGunner(CrewStationRole.Gunner) && _cliCaptureStationAds;
                _gunnerTriggerHeld = false;
                _gunnerFreeLookHeld = false;
                _gunnerFreeLookDeltaYawRad = 0.0f;
                _gunnerFreeLookDeltaPitchRad = 0.0f;
                _gunnerRigState.Reset();
                _playerGunner.TakeManualControl(_activeGunnerMountIndex);
                _aircraft?.SetActiveCrewStation(station.Id, isFirstPersonStation: true, usesSharedCockpit: station.UsesSharedCockpit);
                break;

            case CrewStationKind.Bombardier:
                _playerGunner?.ReleaseManualControl();
                HideGunnerSightOverlay();
                _cameraMode = CameraMode.Bombardier;
                _crewControl.OnStationEntered(CrewStationRole.Bombardier, fromSchematicClick);
                _bombardierLookYawRad = 0.0;
                _bombardierLookPitchRad = 0.0;
                _aircraft?.SetActiveCrewStation("bombardier", isFirstPersonStation: true, usesSharedCockpit: station.UsesSharedCockpit);
                break;

            case CrewStationKind.Observer:
                _bombsightEyepieceActive = false;
                _playerGunner?.ReleaseManualControl();
                HideGunnerSightOverlay();
                _cameraMode = CameraMode.Observer;
                _crewControl.OnStationEntered(CrewStationRole.Observer, fromSchematicClick);
                _observerLookYawRad = 0.0;
                _observerLookPitchRad = 0.0;
                _aircraft?.SetActiveCrewStation(station.Id, isFirstPersonStation: true, usesSharedCockpit: station.UsesSharedCockpit);
                break;

            default:
                ReturnToPilotSeat(flashSchematic, fromSchematicClick);
                return;
        }

        _crewSchematicOverlay?.SetPinned(_crewControl.IsSchematicPinned);
        SyncMouseModeForActiveView();
        if (flashSchematic)
        {
            _crewSchematicOverlay?.TriggerAutoFlash();
        }

        ShowCrewStationStatus(station.DisplayNameKey, station.Id.ToUpperInvariant());
    }

    private void ReturnToPilotSeat(bool flashSchematic = false, bool fromSchematicClick = false)
    {
        bool wasAway = _awayFromPilotSeat || IsNonPilotCrewStationMode(_cameraMode);
        _activeCrewStationIndex = _crewManifest?.PilotStationIndex ?? 0;
        _cameraMode = CameraMode.Cockpit;
        _crewControl.OnStationEntered(CrewStationRole.Pilot, fromSchematicClick);
        _crewSchematicOverlay?.SetPinned(_crewControl.IsSchematicPinned);
        _bombsightEyepieceActive = false;
        _gunnerZoomed = false;
        _gunnerTriggerHeld = false;
        _gunnerFreeLookHeld = false;
        _gunnerFreeLookDeltaYawRad = 0.0f;
        _gunnerFreeLookDeltaPitchRad = 0.0f;
        _playerGunner?.ReleaseManualControl();
        HideGunnerSightOverlay();
        _aircraft?.SetActiveCrewStation(null, isFirstPersonStation: false);

        if (wasAway)
        {
            NotifyReturnedToPilotSeat();
        }

        if (flashSchematic && _crewManifest is { HasNonPilotStations: true })
        {
            _crewSchematicOverlay?.TriggerAutoFlash();
        }

        SyncMouseModeForActiveView();
    }

    private void UpdateCrewSchematicOverlay(double delta)
    {
        if (_crewSchematicOverlay is null || _crewManifest is null || !_crewManifest.HasNonPilotStations)
        {
            return;
        }

        bool paused = GetTree().Paused || (_inGameMenu is { IsOpen: true });
        CrewStationRole role = CurrentCrewStationRole();
        bool fullScreenSight = IsFullScreenBombsightActive();
        bool shouldShow = _crewControl.ShouldShowSchematic(
            role,
            hasNonPilotStations: true,
            _hudVisible,
            paused,
            fullScreenSight,
            _crewSchematicOverlay.IsAutoFlashActive);

        if (!shouldShow && !_crewSchematicOverlay.Visible)
        {
            return;
        }

        bool alwaysVisible = shouldShow && role != CrewStationRole.Pilot && !fullScreenSight;
        Vector2 viewport = GetViewport().GetVisibleRect().Size;
        _crewSchematicOverlay.SyncFrom(
            _crewManifest,
            _playerGunner,
            _activeCrewStationIndex,
            CurrentCrewAliveMask(),
            _hudVisible,
            paused,
            delta,
            GameSettings.HudScale,
            viewport,
            GameSettings.ColorVision,
            GameSettings.HudHighContrast,
            forceVisible: alwaysVisible,
            controlMode: _crewControl.EffectiveControlMode(role),
            inGunnerStation: role == CrewStationRole.Gunner,
            modeKeyLabel: CurrentCrewModeKeyLabel(),
            mouseCaptured: Input.MouseMode == Input.MouseModeEnum.Captured);
    }

    private void HideCrewSchematicOverlay()
    {
        _crewSchematicOverlay?.HideImmediate();
    }

    private HeadTrackingPose EvaluateCrewStationHeadTracking(string aircraftId)
    {
        if (!GameSettings.HeadTrackingEnabled || IsHeadTrackingBypassed())
        {
            return default;
        }

        _headTrackingReceiver.DrainInto(_headTrackingModel);
        return _headTrackingModel.Evaluate(
            OpenTrackUdpReceiver.GetTimestampSeconds(),
            CockpitHeadBox.ForAircraftId(aircraftId),
            GameSettings.HeadTrackingTranslationEnabled,
            GameSettings.HeadTrackingRollEnabled);
    }

    private void ApplyObserverLook(double yaw, double pitch)
    {
        _observerLookYawRad = Math.Clamp(
            _observerLookYawRad + yaw * 1.6 * PhysicsDt,
            -ObserverYawLimitRad,
            ObserverYawLimitRad);
        _observerLookPitchRad = Math.Clamp(
            _observerLookPitchRad + pitch * 1.4 * PhysicsDt,
            ObserverPitchMinRad,
            ObserverPitchMaxRad);
    }

    private void ApplyObserverMouseDelta(float dx, float dy)
    {
        if (IsAutomatedCameraLocked())
        {
            return;
        }

        _observerLookYawRad = Math.Clamp(
            _observerLookYawRad - dx * 0.004,
            -ObserverYawLimitRad,
            ObserverYawLimitRad);
        _observerLookPitchRad = Math.Clamp(
            _observerLookPitchRad - dy * 0.004,
            ObserverPitchMinRad,
            ObserverPitchMaxRad);
    }

    private void UpdateObserverCamera(double delta)
    {
        StepCockpitCameraImpulse(delta, inCockpit: false);
        _aircraft.SetCockpitPanelOffset(Vector3.Zero);

        CrewStationDefinition? station = GetActiveCrewStation();
        if (station is null || station.Kind != CrewStationKind.Observer)
        {
            ReturnToPilotSeat(flashSchematic: false);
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
        if (GunnerCameraRig.TryComputeObserverPose(
                _aircraft,
                station,
                aircraftPos,
                aircraftBasis,
                _observerLookYawRad,
                _observerLookPitchRad,
                headPose,
                out Vector3 camPos,
                out Basis camBasis,
                out Vector3 seatOffsetWorld,
                out float fovDeg,
                out bool isHeroStation))
        {
            _camera.Fov = fovDeg;
            _camera.GlobalTransform = new Transform3D(camBasis, camPos);
            _aircraft.SetCrewStationCamera(camBasis, aircraftBasis, seatOffsetWorld);
            UpdateObserverStationOverlay(station, isHeroStation);
            return;
        }

        UpdateCockpitCamera(delta, _aircraft.HasActiveHeroCockpit);
    }

    private void UpdateObserverStationOverlay(CrewStationDefinition station, bool isHeroStation)
    {
        if (_gunnerSightOverlay is null)
        {
            return;
        }

        bool paused = GetTree().Paused || (_inGameMenu is { IsOpen: true });
        if (!_hudVisible || paused || _cameraMode != CameraMode.Observer)
        {
            _gunnerSightOverlay.SetState(default);
            return;
        }

        var state = new GunnerSightOverlayState(
            Active: true,
            MountIndex: 0,
            MountCount: _crewManifest?.ObserverStationCount ?? 1,
            MountName: station.Id,
            GunName: string.Empty,
            GunCount: 0,
            Ammo: 0,
            InitialAmmo: 0,
            CrewState: GunnerState.Ok,
            IsOccluded: false,
            IsZoomed: false,
            IsFiring: false,
            AzimuthDeg: 0.0,
            ElevationDeg: 0.0,
            TargetAzimuthDeg: 0.0,
            TargetElevationDeg: 0.0,
            AzimuthCenterDeg: 0.0,
            AzimuthHalfSpanDeg: 180.0,
            IsFull360: true,
            ElevationMinDeg: -90.0,
            ElevationMaxDeg: 90.0,
            BoreOnScreen: false,
            BoreScreenX: 0.0f,
            BoreScreenY: 0.0f,
            ComputingSight: false,
            HasHeroStation: isHeroStation,
            IsObserverStation: true,
            StationDisplayNameKey: station.DisplayNameKey,
            AiRoe: _playerGunner?.Roe ?? GunnerRoe.FireAtWill,
            AiRangeBand: _playerGunner?.RangeBand ?? GunnerRangeBand.Long,
            HudVisible: _hudVisible,
            IsWeaponOperating: false,
            ModeToggleKeyLabel: CurrentCrewModeKeyLabel());
        _gunnerSightOverlay.SetState(in state);
    }

    private void SyncCrewStationAcousticsAndAudio(bool inInteriorStation)
    {
        if (_audio is null || _sim is null)
        {
            return;
        }

        bool inNonPilotInterior = inInteriorStation && IsNonPilotCrewStationMode(_cameraMode);
        if (!inNonPilotInterior)
        {
            _audio.SetCrewStationAcoustics(false, false, 0.0f, 0.0f, 0.0f);
            _audio.UpdateTurretMotorHum(false, 0.0f, activeInStation: false);
            return;
        }

        GetActiveStationBodyCoords(out float bodyX, out float bodyY);
        bool openSlipstream = IsActiveStationOpenSlipstream();
        float iasMs = (float)_sim.Telemetry.SpeedMs;
        _audio.SetCrewStationAcoustics(true, openSlipstream, bodyX, bodyY, iasMs);

        if (_cameraMode == CameraMode.Gunner && HasPlayerGunnerMounts())
        {
            int idx = Math.Clamp(_activeGunnerMountIndex, 0, _playerGunner!.MountCount - 1);
            GunMountDefinition def = _playerGunner.MountDefinition(idx);
            float angSpeed = (float)_playerGunner.MountAngularSpeedDegPerSec(idx);
            _audio.UpdateTurretMotorHum(def.Powered, angSpeed, activeInStation: true);
        }
        else
        {
            _audio.UpdateTurretMotorHum(false, 0.0f, activeInStation: false);
        }
    }

    private int ResolveCliStationIndex(string query)
    {
        if (_crewManifest is null || string.IsNullOrWhiteSpace(query))
        {
            return -1;
        }

        int exact = _crewManifest.FindStationIndex(query);
        if (exact >= 0)
        {
            return exact;
        }

        for (int i = 0; i < _crewManifest.StationCount; i++)
        {
            if (string.Equals(_crewManifest[i].Id, query, StringComparison.OrdinalIgnoreCase))
            {
                return i;
            }
        }

        if (int.TryParse(query, NumberStyles.Integer, CultureInfo.InvariantCulture, out int parsedIdx)
            && parsedIdx >= 0 && parsedIdx < _crewManifest.StationCount)
        {
            return parsedIdx;
        }

        return -1;
    }

    private void ApplyCliStationAimIfRequested()
    {
        if (_cameraMode != CameraMode.Gunner || !HasPlayerGunnerMounts())
        {
            return;
        }

        if (!_cliStationAzDeg.HasValue && !_cliStationElDeg.HasValue)
        {
            return;
        }

        int idx = Math.Clamp(_activeGunnerMountIndex, 0, _playerGunner!.MountCount - 1);
        double targetAz = _cliStationAzDeg ?? _playerGunner.MountTargetAzimuthDeg(idx);
        double targetEl = _cliStationElDeg ?? _playerGunner.MountTargetElevationDeg(idx);
        _playerGunner.SetManualAim(idx, targetAz, targetEl, trigger: false);

        // Pre-settle turret kinematics cleanly so live GPU screenshots at tick N show the exact requested pose.
        if (_sim is not null && _ground is not null)
        {
            _playerGunner.GearPosition = _sim.GearPosition;
            for (int step = 0; step < 240 * 8; step++)
            {
                _playerGunner.Step(_sim.State.Orientation, _sim.State.Position, _sim.State.VelocityEnu, _ground, PhysicsDt);
                double azErr = Math.Abs(_playerGunner.MountAzimuthDeg(idx) - _playerGunner.MountTargetAzimuthDeg(idx));
                double elErr = Math.Abs(_playerGunner.MountElevationDeg(idx) - _playerGunner.MountTargetElevationDeg(idx));
                if (azErr < 0.05 && elErr < 0.05)
                {
                    break;
                }
            }
        }
    }
}
