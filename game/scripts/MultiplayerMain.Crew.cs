using System;
using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;
using FileAccess = Godot.FileAccess;

namespace IronSkies.Game;

public sealed partial class MultiplayerMain : Node3D
{
    private const double MpGunnerMouseDegPerPxBase = 0.14;
    private const double MpGunnerKeySlewDegPerSec = 55.0;
    private const double MpCrewSendIntervalSec = 1.0 / 30.0;
    private const float MpObserverDefaultFovDeg = 65.0f;

    private AircraftSimulator? _mpCrewConfiguredSim;
    private CrewManifest? _mpCrewManifest;
    private GunnerSystem? _mpPlayerGunner;
    private GunnerSightOverlay? _mpGunnerSightOverlay;
    private MpCrewInputHook? _mpCrewInputHook;

    private int _mpActiveStationIndex;
    private int _mpActiveGunnerMountIndex;
    private bool _mpGunnerAds;
    private bool _mpGunnerTriggerHeld;
    private bool _mpGunnerReloadRequested;
    private float _mpGunnerCurrentFovDeg = GunnerCameraRig.NormalFovDeg;
    private bool _mpBombardierEyepiece;
    private double _mpStationLookYawRad;
    private double _mpStationLookPitchRad;

    // Edge trackers for Spec 0095 crew controls.
    private bool _prevMpGunnerStationKey;
    private bool _prevMpGunnerNextKey;
    private bool _prevMpGunnerPrevKey;
    private bool _prevMpBombardierKey;
    private bool _prevMpBombardierEyeKey;
    private bool _prevMpGunnerReloadKey;
    private bool _prevMpGunnerRoeKey;
    private bool _prevMpGunnerRangeKey;

    // Spec 0069 Option B smooth stick breakout latch after returning to Pilot (F1).
    private bool _mpReturnBreakoutPending;
    private double _mpReturnEleRef;
    private double _mpReturnAilRef;

    // Local predicted gunner audio edge trackers (preallocated, zero heap allocs).
    private readonly int[] _mpGunnerLastFired = new int[16];
    private readonly bool[] _mpGunnerWasReloading = new bool[16];
    private readonly bool[] _mpGunnerWasOverheated = new bool[16];
    private bool _mpGunnerAudioInit;

    // Preallocated 11 B wire encoder buffer for TypeInputGunner = 41 (zero heap allocs).
    private readonly byte[] _mpCrewPacketBuf = new byte[CrewNetProtocol.PacketSize];
    private uint _mpCrewSequence;
    private double _mpCrewSendTimer;
    private bool _mpCrewDirty;
    private int _mpCrewReleaseBurstLeft;
    private byte _mpLastSentStation = CrewNetProtocol.NoStation;
    private bool _mpLastSentTrigger;
    private bool _mpLastSentReload;
    private bool _mpLastSentAds;
    private GunnerRoe _mpLastSentRoe = GunnerRoe.FireAtWill;
    private GunnerRangeBand _mpLastSentRange = GunnerRangeBand.Long;

    /// <summary>
    /// Online outside-view lock (owner rule 2026-12-22 / ADR-0046 Pillar 7):
    /// ONLY first-person interior stations are permitted online; Chase, Fly-By, Track,
    /// and Top remain strictly disallowed.
    /// </summary>
    private static bool IsAllowedOnlineCameraMode(CameraMode mode) =>
        mode is CameraMode.Cockpit
            or CameraMode.Bombardier
            or CameraMode.Gunner
            or CameraMode.Observer;

    private bool IsInInteriorCrewStation() =>
        IsAllowedOnlineCameraMode(_cameraMode);

    private bool IsMpAwayFromPilotSeat()
    {
        if (_cameraMode == CameraMode.Cockpit || _mpCrewManifest is null)
        {
            return false;
        }

        if ((uint)_mpActiveStationIndex >= (uint)_mpCrewManifest.StationCount)
        {
            return true;
        }

        return _mpCrewManifest[_mpActiveStationIndex].RequiresLeavingPilotSeat;
    }

    private bool IsMpSharedCockpitObserver()
    {
        if (_cameraMode != CameraMode.Observer || _mpCrewManifest is null)
        {
            return false;
        }

        return (uint)_mpActiveStationIndex < (uint)_mpCrewManifest.StationCount
            && _mpCrewManifest[_mpActiveStationIndex].UsesSharedCockpit;
    }

    private bool HasMpPlayerGunners() =>
        _mpPlayerGunner is { MountCount: > 0 };

    private CrewStationDefinition? ActiveMpCrewStation() =>
        _mpCrewManifest is not null && (uint)_mpActiveStationIndex < (uint)_mpCrewManifest.StationCount
            ? _mpCrewManifest[_mpActiveStationIndex]
            : null;

    private void EnsureMpCrewConfigured()
    {
        if (_localSim is null || ReferenceEquals(_mpCrewConfiguredSim, _localSim))
        {
            return;
        }

        EnsureMpBombingConfigured();
        _mpCrewConfiguredSim = _localSim;

        GunMountDefinition[]? mounts = LoadMpGunnerMounts(_definition.Id);
        if (mounts is { Length: > 0 })
        {
            ulong seed = _weatherReceived
                ? WeatherSeed.DeriveAircraftSeed(_weatherSessionSeed, _localId)
                : 0x5EED_0095UL;
            _mpPlayerGunner = new GunnerSystem(mounts, seed, AmmoCatalog.Catalogue);
        }
        else
        {
            _mpPlayerGunner = null;
        }

        string? crewJson = LoadMpCrewJson(_definition.Id);
        _mpCrewManifest = CrewManifest.Build(_definition.Id, _mpBombingSpec, mounts, crewJson);

        if (!_headlessClient && !_serverMode)
        {
            if (_mpGunnerSightOverlay is null && _mpPlayerGunner is not null)
            {
                _mpGunnerSightOverlay = new GunnerSightOverlay { Name = "MpGunnerSightOverlay" };
                AddChild(_mpGunnerSightOverlay);
                _mpGunnerSightOverlay.SetState(default);
            }

            if (_mpBombingSpec is not null && _playerVisual is not null
                && CrewManifest.HasDedicatedBombardierStation(_mpBombingSpec))
            {
                BombardierCameraRig.BuildNoseFrameNode(_playerVisual, _mpBombingSpec);
            }

            if (_mpCrewInputHook is null)
            {
                _mpCrewInputHook = new MpCrewInputHook(this) { Name = "MpCrewInputHook" };
                AddChild(_mpCrewInputHook);
            }
        }

        bool wasInGunner = _mpLastSentStation != CrewNetProtocol.NoStation;
        _cameraMode = CameraMode.Cockpit;
        _mpActiveStationIndex = 0;
        _mpActiveGunnerMountIndex = 0;
        _mpGunnerAds = false;
        _mpGunnerTriggerHeld = false;
        _mpGunnerReloadRequested = false;
        _mpGunnerCurrentFovDeg = GunnerCameraRig.NormalFovDeg;
        _mpBombardierEyepiece = false;
        _mpStationLookYawRad = 0.0;
        _mpStationLookPitchRad = 0.0;
        _mpReturnBreakoutPending = false;
        _mpGunnerAudioInit = false;
        _mpGunnerSightOverlay?.SetState(default);
        _audio?.SetCrewStationAcoustics(false, false, 0.0f, 0.0f, 0.0f);
        _audio?.UpdateTurretMotorHum(false, 0.0f, false);

        if (wasInGunner)
        {
            _mpCrewDirty = true;
            _mpCrewReleaseBurstLeft = 2;
        }
    }

    private static GunMountDefinition[]? LoadMpGunnerMounts(string aircraftId)
    {
        string path = $"res://assets/aircraft/{aircraftId}/gunners.json";
        if (!FileAccess.FileExists(path))
        {
            return null;
        }

        try
        {
            return GunnerLoader.Parse(FileAccess.GetFileAsString(path));
        }
        catch (Exception error)
        {
            GD.PushError($"[mp-crew] could not load {aircraftId} gunners.json: {error.Message}");
            return null;
        }
    }

    private static string? LoadMpCrewJson(string aircraftId)
    {
        string path = $"res://assets/aircraft/{aircraftId}/crew.json";
        return FileAccess.FileExists(path) ? FileAccess.GetFileAsString(path) : null;
    }

    private void ReadMpCrewControls(ref Controls controls)
    {
        EnsureMpCrewConfigured();
        if (_localSim is null || _mpCrewManifest is null || _scriptedNetInput)
        {
            return;
        }

        // Detect return to Pilot seat triggered by F1 (or outside-view lock in ReadControls),
        // or return cleanly to Pilot if the local aircraft was destroyed while in a non-pilot seat.
        if (_mpActiveStationIndex != 0
            && (_cameraMode == CameraMode.Cockpit || _localSim.Destroyed || _localSim.Health <= 0.0))
        {
            ReturnToMpPilotSeat(in controls);
        }

        bool ctrlHeld = Input.IsKeyPressed(Key.Ctrl);
        bool shiftHeld = Input.IsKeyPressed(Key.Shift);

        bool gunnerPrevKey = ctrlHeld && Input.IsPhysicalKeyPressed(Key.F7);
        bool gunnerNextKey = !ctrlHeld && (FlightInput.Pressed(FlightAction.GunnerNextMount)
            || HotasInput.Pressed(HotasButton.GunnerNextMount));
        bool gunnerStationKey = !ctrlHeld && !gunnerNextKey
            && (FlightInput.Pressed(FlightAction.GunnerStation)
                || HotasInput.Pressed(HotasButton.GunnerStation));

        if (gunnerStationKey && !_prevMpGunnerStationKey)
        {
            HandleMpGunnerStationKey(in controls);
        }
        _prevMpGunnerStationKey = gunnerStationKey;

        if (gunnerNextKey && !_prevMpGunnerNextKey)
        {
            CycleMpGunnerMount(+1, in controls);
        }
        _prevMpGunnerNextKey = gunnerNextKey;

        if (gunnerPrevKey && !_prevMpGunnerPrevKey)
        {
            CycleMpGunnerMount(-1, in controls);
        }
        _prevMpGunnerPrevKey = gunnerPrevKey;

        bool bombEyeKey = FlightInput.Pressed(FlightAction.BombsightView)
            || HotasInput.Pressed(HotasButton.BombsightView);
        bool bombStationKey = !bombEyeKey
            && (FlightInput.Pressed(FlightAction.BombsightStation)
                || HotasInput.Pressed(HotasButton.BombsightStation));

        if (bombStationKey && !_prevMpBombardierKey)
        {
            ToggleMpBombardierStation(eyepiece: false, in controls);
        }
        _prevMpBombardierKey = bombStationKey;

        if (bombEyeKey && !_prevMpBombardierEyeKey)
        {
            ToggleMpBombardierStation(eyepiece: true, in controls);
        }
        _prevMpBombardierEyeKey = bombEyeKey;

        // Crew ROE / range controls (Shift+G / Ctrl+G) work on any gunner-equipped aircraft.
        if (HasMpPlayerGunners())
        {
            bool roeKey = shiftHeld && !ctrlHeld && Input.IsPhysicalKeyPressed(Key.G);
            if (roeKey && !_prevMpGunnerRoeKey)
            {
                GunnerRoe nextRoe = _mpPlayerGunner!.CycleRoe();
                _mpCrewDirty = true;
                ShowMpCrewStatus(
                    nextRoe == GunnerRoe.HoldFire ? "crew.hud.roe_hold_fire" : "crew.hud.roe_fire_at_will",
                    nextRoe == GunnerRoe.HoldFire ? "AI GUNNERS: HOLD FIRE" : "AI GUNNERS: FIRE AT WILL");
            }
            _prevMpGunnerRoeKey = roeKey;

            bool rangeKey = ctrlHeld && !shiftHeld && Input.IsPhysicalKeyPressed(Key.G);
            if (rangeKey && !_prevMpGunnerRangeKey)
            {
                GunnerRangeBand nextBand = _mpPlayerGunner!.CycleRangeBand();
                _mpCrewDirty = true;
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
                ShowMpCrewStatus(key, fallback);
            }
            _prevMpGunnerRangeKey = rangeKey;
        }
        else
        {
            _prevMpGunnerRoeKey = false;
            _prevMpGunnerRangeKey = false;
        }

        if (_cameraMode == CameraMode.Gunner)
        {
            if (!HasMpPlayerGunners() || _localSim.Destroyed || _localSim.Health <= 0.0)
            {
                ReturnToMpPilotSeat(in controls);
                return;
            }

            _mpActiveGunnerMountIndex = Math.Clamp(_mpActiveGunnerMountIndex, 0, _mpPlayerGunner!.MountCount - 1);
            if (_mpPlayerGunner.ManualMountIndex != _mpActiveGunnerMountIndex)
            {
                _mpPlayerGunner.TakeManualControl(_mpActiveGunnerMountIndex);
            }

            bool reloadKey = shiftHeld && !ctrlHeld && Input.IsPhysicalKeyPressed(Key.R);
            if (reloadKey && !_prevMpGunnerReloadKey)
            {
                _mpPlayerGunner.RequestManualReload(_mpActiveGunnerMountIndex);
                _mpGunnerReloadRequested = true;
                _mpCrewDirty = true;
            }
            _prevMpGunnerReloadKey = reloadKey;

            bool trigger = Input.IsMouseButtonPressed(MouseButton.Left)
                || FlightInput.Pressed(FlightAction.Fire)
                || HotasInput.Pressed(HotasButton.Fire);
            _mpGunnerTriggerHeld = trigger;
            _mpGunnerAds = Input.IsMouseButtonPressed(MouseButton.Right);

            // Prevent turret LMB / Space trigger from also firing fixed forward pilot guns.
            _fire = false;
            controls = controls with { Fire = false };

            _mpPlayerGunner.SetManualAim(
                _mpActiveGunnerMountIndex,
                _mpPlayerGunner.MountTargetAzimuthDeg(_mpActiveGunnerMountIndex),
                _mpPlayerGunner.MountTargetElevationDeg(_mpActiveGunnerMountIndex),
                trigger);
        }
        else
        {
            _prevMpGunnerReloadKey = false;
            _mpGunnerTriggerHeld = false;
            _mpGunnerAds = false;
            _mpGunnerReloadRequested = false;
            if (_mpPlayerGunner is { ManualMountIndex: >= 0 })
            {
                _mpPlayerGunner.ReleaseManualControl();
            }
        }
    }

    private void HandleMpGunnerStationKey(in Controls controls)
    {
        if (_mpCrewManifest is null)
        {
            return;
        }

        if (HasMpPlayerGunners())
        {
            if (_cameraMode != CameraMode.Gunner)
            {
                int stationIdx = _mpCrewManifest.FindStationByMountIndex(_mpActiveGunnerMountIndex);
                if (stationIdx < 0)
                {
                    stationIdx = _mpCrewManifest.NextAvailableStation(
                        -1, _mpCrewManifest.BuildCrewAliveMask(_mpPlayerGunner), CrewStationKind.Gunner, +1);
                }

                if (stationIdx >= 0)
                {
                    EnterMpCrewStation(stationIdx, in controls);
                }
                return;
            }

            if (_mpCrewManifest.GunnerStationCount > 1)
            {
                CycleMpGunnerMount(+1, in controls);
            }
            else
            {
                ReturnToMpPilotSeat(in controls);
            }
            return;
        }

        // Unarmed multi-crew aircraft (e.g., mosquito-fb6, c47): F7 cycles observer seats.
        if (_mpCrewManifest.ObserverStationCount > 0)
        {
            ulong alive = _mpCrewManifest.BuildCrewAliveMask(null);
            int nextObs = _mpCrewManifest.NextAvailableStation(
                _cameraMode == CameraMode.Observer ? _mpActiveStationIndex : -1,
                alive, CrewStationKind.Observer, +1);
            if (nextObs >= 0 && nextObs != _mpActiveStationIndex)
            {
                EnterMpCrewStation(nextObs, in controls);
            }
            else
            {
                ReturnToMpPilotSeat(in controls);
            }
            return;
        }

        ShowMpCrewStatus("gunner.hud.no_gunners", "NO DEFENSIVE GUNNERS");
    }

    private void CycleMpGunnerMount(int step, in Controls controls)
    {
        if (!HasMpPlayerGunners() || _mpCrewManifest is null)
        {
            return;
        }

        ulong alive = _mpCrewManifest.BuildCrewAliveMask(_mpPlayerGunner);
        int currentStation = _cameraMode == CameraMode.Gunner
            ? _mpActiveStationIndex
            : _mpCrewManifest.FindStationByMountIndex(_mpActiveGunnerMountIndex);
        int nextStation = _mpCrewManifest.NextAvailableStation(
            _cameraMode == CameraMode.Gunner ? currentStation : -1,
            alive, CrewStationKind.Gunner, step);
        if (nextStation >= 0)
        {
            EnterMpCrewStation(nextStation, in controls);
        }
    }

    private void ToggleMpBombardierStation(bool eyepiece, in Controls controls)
    {
        if (_mpCrewManifest is null || !_mpCrewManifest.HasNonPilotBombardier)
        {
            return;
        }

        if (_cameraMode == CameraMode.Bombardier)
        {
            if (eyepiece)
            {
                _mpBombardierEyepiece = !_mpBombardierEyepiece;
                ResetMpStationLook();
                return;
            }

            ReturnToMpPilotSeat(in controls);
            return;
        }

        _mpBombardierEyepiece = eyepiece;
        EnterMpCrewStation(_mpCrewManifest.BombardierStationIndex, in controls);
    }

    private void EnterMpCrewStation(int stationIndex, in Controls controls)
    {
        if (_mpCrewManifest is null || _localSim is null
            || (uint)stationIndex >= (uint)_mpCrewManifest.StationCount)
        {
            return;
        }

        if (stationIndex == _mpCrewManifest.PilotStationIndex)
        {
            ReturnToMpPilotSeat(in controls);
            return;
        }

        ulong aliveMask = _mpCrewManifest.BuildCrewAliveMask(_mpPlayerGunner);
        if (!_mpCrewManifest.IsStationAvailable(stationIndex, aliveMask))
        {
            ShowMpCrewStatus("crew.hud.kia", "CREW INCAPACITATED");
            return;
        }

        CrewStationDefinition station = _mpCrewManifest[stationIndex];
        _mpActiveStationIndex = stationIndex;
        _mpReturnBreakoutPending = false;
        ResetMpStationLook();

        if (station.RequiresLeavingPilotSeat)
        {
            EngageMpCrewAutopilotIfNeeded();
        }

        switch (station.Kind)
        {
            case CrewStationKind.Gunner when HasMpPlayerGunners()
                && station.LinkedMountIndex >= 0
                && station.LinkedMountIndex < _mpPlayerGunner!.MountCount:
                _mpBombardierEyepiece = false;
                _mpActiveGunnerMountIndex = station.LinkedMountIndex;
                _mpGunnerAds = false;
                _mpGunnerTriggerHeld = false;
                _mpGunnerReloadRequested = false;
                _cameraMode = CameraMode.Gunner;
                _mpPlayerGunner.TakeManualControl(_mpActiveGunnerMountIndex);
                _mpCrewDirty = true;
                break;

            case CrewStationKind.Bombardier:
                _mpPlayerGunner?.ReleaseManualControl();
                _cameraMode = CameraMode.Bombardier;
                if (_mpLastSentStation != CrewNetProtocol.NoStation)
                {
                    _mpCrewDirty = true;
                    _mpCrewReleaseBurstLeft = 2;
                }
                break;

            case CrewStationKind.Observer:
                _mpBombardierEyepiece = false;
                _mpPlayerGunner?.ReleaseManualControl();
                _cameraMode = CameraMode.Observer;
                if (_mpLastSentStation != CrewNetProtocol.NoStation)
                {
                    _mpCrewDirty = true;
                    _mpCrewReleaseBurstLeft = 2;
                }
                break;

            default:
                ReturnToMpPilotSeat(in controls);
                return;
        }

        SyncMpMouseModeForCrewStation();
        ShowMpCrewStatus(station.DisplayNameKey, station.Id.ToUpperInvariant());
    }

    private void ReturnToMpPilotSeat(in Controls controls)
    {
        _cameraMode = CameraMode.Cockpit;
        OnMpReturnedToPilotSeat(in controls);
    }

    private void OnMpReturnedToPilotSeat(in Controls controls)
    {
        bool hadGunner = _mpLastSentStation != CrewNetProtocol.NoStation
            || (_mpPlayerGunner is { ManualMountIndex: >= 0 });

        _mpActiveStationIndex = 0;
        _mpBombardierEyepiece = false;
        _mpGunnerAds = false;
        _mpGunnerTriggerHeld = false;
        _mpGunnerReloadRequested = false;
        _mpPlayerGunner?.ReleaseManualControl();
        _mpGunnerSightOverlay?.SetState(default);

        // Spec 0069 Option B smooth breakout: latch current physical stick position so an
        // off-center joystick does not snap/drop autopilot until intentional >20% input or F6.
        if (_flightAssist.AutopilotEngaged)
        {
            _mpReturnBreakoutPending = true;
            _mpReturnEleRef = Math.Abs(controls.Elevator);
            _mpReturnAilRef = Math.Abs(controls.Aileron);
        }
        else
        {
            _mpReturnBreakoutPending = false;
        }

        if (hadGunner)
        {
            _mpCrewDirty = true;
            _mpCrewReleaseBurstLeft = 2;
        }

        SyncMpMouseModeForCrewStation();
    }

    private void EngageMpCrewAutopilotIfNeeded()
    {
        if (_localSim is null
            || _localSim.Crashed
            || _localSim.Destroyed
            || _localSim.Telemetry.OnGround
            || _localSim.Telemetry.SpeedMs < 20.0
            || _localSim.BombingAutopilotState.Engaged
            || _flightAssist.AutopilotEngaged)
        {
            return;
        }

        // Strict Spec 0069 straight-and-level autopilot handoff (engage with neutral stick
        // reference so stick-breakout suppression stays clean while away from pilot seat).
        if (_flightAssist.EngageForTest(_localSim, Controls.Neutral))
        {
            ShowMpCrewStatus("crew.hud.autopilot_engaged", "AUTOPILOT: LEVEL HOLD");
        }
    }

    /// <summary>
    /// Suppresses pilot stick/rudder noise breakout while away from the pilot seat and
    /// implements Option B smooth stick breakout on return to Pilot (F1). Zero allocations.
    /// </summary>
    private Controls FilterMpCrewFlightControls(in Controls pilot)
    {
        if (_scriptedNetInput || !_flightAssist.AutopilotEngaged)
        {
            _mpReturnBreakoutPending = false;
            return pilot;
        }

        if (IsMpAwayFromPilotSeat())
        {
            return pilot with { Elevator = 0.0, Aileron = 0.0, Rudder = 0.0 };
        }

        if (_mpReturnBreakoutPending)
        {
            double ele = Math.Abs(pilot.Elevator);
            double ail = Math.Abs(pilot.Aileron);
            _mpReturnEleRef = Math.Min(_mpReturnEleRef, ele);
            _mpReturnAilRef = Math.Min(_mpReturnAilRef, ail);
            if (ele > _mpReturnEleRef + FlightAssist.BreakoutThreshold
                || ail > _mpReturnAilRef + FlightAssist.BreakoutThreshold)
            {
                _mpReturnBreakoutPending = false;
                return pilot;
            }

            if (_mpReturnEleRef < 0.05 && _mpReturnAilRef < 0.05)
            {
                _mpReturnBreakoutPending = false;
                return pilot;
            }

            return pilot with { Elevator = 0.0, Aileron = 0.0 };
        }

        return pilot;
    }

    private void StepMpCrewLocal()
    {
        if (_localSim is null || _mpPlayerGunner is null)
        {
            return;
        }

        FlightTelemetry tel = _localSim.Telemetry;
        _mpPlayerGunner.SetFlightEnvironment(tel.DynamicPressurePa, tel.SpeedMs, tel.LoadFactorG);
        _mpPlayerGunner.Step(
            _localSim.State.Orientation,
            _localSim.State.Position,
            _localSim.State.VelocityEnu,
            _ground,
            PhysicsDt);

        SyncMpPredictedGunnerAudioCues();
    }

    private void SyncMpPredictedGunnerAudioCues()
    {
        if (_mpPlayerGunner is null || _audio is null || _headlessClient)
        {
            return;
        }

        int count = Math.Min(_mpPlayerGunner.MountCount, _mpGunnerLastFired.Length);
        if (!_mpGunnerAudioInit)
        {
            for (int i = 0; i < count; i++)
            {
                _mpGunnerLastFired[i] = _mpPlayerGunner.MountFiredCount(i);
                _mpGunnerWasReloading[i] = _mpPlayerGunner.MountIsReloading(i);
                _mpGunnerWasOverheated[i] = _mpPlayerGunner.MountIsOverheated(i);
            }
            _mpGunnerAudioInit = true;
            return;
        }

        int activeMount = _cameraMode == CameraMode.Gunner ? _mpActiveGunnerMountIndex : -1;
        for (int i = 0; i < count; i++)
        {
            int nowFired = _mpPlayerGunner.MountFiredCount(i);
            int deltaShots = nowFired - _mpGunnerLastFired[i];
            _mpGunnerLastFired[i] = nowFired;

            GunnerMountTelemetry mt = _mpPlayerGunner.GetMountTelemetry(i);
            bool wasRel = _mpGunnerWasReloading[i];
            bool wasHeat = _mpGunnerWasOverheated[i];
            _mpGunnerWasReloading[i] = mt.IsReloading;
            _mpGunnerWasOverheated[i] = mt.IsOverheated;

            if (i != activeMount)
            {
                continue;
            }

            GunMountDefinition def = _mpPlayerGunner.MountDefinition(i);
            float calMm = MuzzleFlashVisualModel.InferCaliberMm(def.Gun);
            float pan = (float)Math.Clamp(def.PivotBody.Y * 0.25, -0.55, 0.55);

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

            if ((!wasHeat && mt.IsOverheated) || (mt.IsOverheated && _mpGunnerTriggerHeld))
            {
                _audio.PlayGunnerStationCue(GunnerAudioCue.OverheatStop, calMm);
            }
        }
    }

    /// <summary>
    /// Streams compact 11 B body-frame <see cref="CrewNetProtocol.TypeInputGunner"/> (41)
    /// frames to the server at 30 Hz while manning a gunner station, and immediately on
    /// station/trigger/reload/ROE/range changes or release to <see cref="CrewNetProtocol.NoStation"/>.
    /// Zero heap allocations.
    /// </summary>
    private void SendMpCrewInput(double delta)
    {
        if (_client is not { Connected: true, Joined: true }
            || _localSim is null
            || _mpPlayerGunner is null)
        {
            return;
        }

        bool inGunner = _cameraMode == CameraMode.Gunner
            && _mpActiveGunnerMountIndex >= 0
            && _mpActiveGunnerMountIndex < _mpPlayerGunner.MountCount
            && !_localSim.Destroyed;

        byte stationByte = inGunner ? (byte)_mpActiveGunnerMountIndex : CrewNetProtocol.NoStation;
        double azDeg = inGunner ? _mpPlayerGunner.MountTargetAzimuthDeg(_mpActiveGunnerMountIndex) : 0.0;
        double elDeg = inGunner ? _mpPlayerGunner.MountTargetElevationDeg(_mpActiveGunnerMountIndex) : 0.0;
        bool trigger = inGunner && _mpGunnerTriggerHeld;
        bool reload = inGunner && _mpGunnerReloadRequested;
        bool ads = inGunner && _mpGunnerAds;
        GunnerRoe roe = _mpPlayerGunner.Roe;
        GunnerRangeBand range = _mpPlayerGunner.RangeBand;

        bool stateChanged = _mpCrewDirty
            || stationByte != _mpLastSentStation
            || trigger != _mpLastSentTrigger
            || reload != _mpLastSentReload
            || ads != _mpLastSentAds
            || roe != _mpLastSentRoe
            || range != _mpLastSentRange;

        _mpCrewSendTimer += delta;
        bool periodicDue = (inGunner || _mpCrewReleaseBurstLeft > 0)
            && _mpCrewSendTimer >= MpCrewSendIntervalSec;

        if (!stateChanged && !periodicDue)
        {
            return;
        }

        _mpCrewSendTimer = 0.0;
        _mpCrewDirty = false;
        if (!inGunner && _mpCrewReleaseBurstLeft > 0)
        {
            _mpCrewReleaseBurstLeft--;
        }

        var frame = new GunnerInputFrame(
            Sequence: ++_mpCrewSequence,
            StationIdx: stationByte,
            AzimuthDeg: azDeg,
            ElevationDeg: elDeg,
            Trigger: trigger,
            Reload: reload,
            Roe: roe,
            RangeBand: range,
            Ads: ads);

        CrewNetProtocol.Encode(in frame, _mpCrewPacketBuf);
        _client.SendLivingWorldAck(_mpCrewPacketBuf, channel: 1);

        _mpLastSentStation = stationByte;
        _mpLastSentTrigger = trigger;
        _mpLastSentReload = reload;
        _mpLastSentAds = ads;
        _mpLastSentRoe = roe;
        _mpLastSentRange = range;
        _mpGunnerReloadRequested = false;
    }

    private void UpdateMpCrewAudioAndPresentation(double delta)
    {
        if (_localSim is null || _audio is null)
        {
            return;
        }

        // Toggle procedural bombardier nose frame visibility cleanly.
        if (_playerVisual?.GetNodeOrNull<Node3D>(BombardierCameraRig.NoseFrameNodeName) is { } noseFrame)
        {
            noseFrame.Visible = _cameraMode == CameraMode.Bombardier && !_mpBombardierEyepiece;
        }

        CrewStationDefinition? station = ActiveMpCrewStation();
        bool inNonPilotInterior = _cameraMode != CameraMode.Cockpit && IsInInteriorCrewStation();
        if (!inNonPilotInterior || station is null)
        {
            _audio.SetCrewStationAcoustics(false, false, 0.0f, 0.0f, 0.0f);
            _audio.UpdateTurretMotorHum(false, 0.0f, false);
            return;
        }

        float iasMs = (float)_localSim.Telemetry.SpeedMs;
        float bodyX = 0.0f;
        float bodyY = 0.0f;
        bool openSlipstream = station.IsOpenSlipstream;

        if (_cameraMode == CameraMode.Gunner && HasMpPlayerGunners())
        {
            int idx = Math.Clamp(_mpActiveGunnerMountIndex, 0, _mpPlayerGunner!.MountCount - 1);
            GunMountDefinition def = _mpPlayerGunner.MountDefinition(idx);
            bodyX = (float)def.PivotBody.X;
            bodyY = (float)def.PivotBody.Y;
            openSlipstream = openSlipstream || def.IsOpenSlipstream;
            float angVel = (float)_mpPlayerGunner.MountAngularSpeedDegPerSec(idx);
            _audio.UpdateTurretMotorHum(def.Powered, angVel, activeInStation: true);
        }
        else
        {
            if (station.EyeBody.HasValue)
            {
                bodyX = (float)station.EyeBody.Value.X;
                bodyY = (float)station.EyeBody.Value.Y;
            }
            _audio.UpdateTurretMotorHum(false, 0.0f, activeInStation: false);
        }

        _audio.SetCrewStationAcoustics(true, openSlipstream, bodyX, bodyY, iasMs);
        _ = delta;
    }

    private void UpdateMpGunnerCamera(double delta, Vector3 position, Basis basis)
    {
        if (!HasMpPlayerGunners())
        {
            _cameraMode = CameraMode.Cockpit;
            HideMpCrewOverlays();
            return;
        }

        float targetFov = _mpGunnerAds ? GunnerCameraRig.ZoomFovDeg : GunnerCameraRig.NormalFovDeg;
        float lerpAlpha = delta > 0.0 ? 1.0f - Mathf.Exp((float)(-14.0 * delta)) : 1.0f;
        _mpGunnerCurrentFovDeg = Mathf.Lerp(_mpGunnerCurrentFovDeg, targetFov, lerpAlpha);

        if (GunnerCameraRig.TryComputeMountPose(
                _mpPlayerGunner,
                _mpActiveGunnerMountIndex,
                position,
                basis,
                _mpGunnerCurrentFovDeg,
                out Vector3 camPos,
                out Basis camBasis,
                out Vector3 boreWorldPoint))
        {
            _camera.Fov = _mpGunnerCurrentFovDeg;
            _camera.GlobalTransform = new Transform3D(camBasis, camPos);
            UpdateMpGunnerSightOverlay(boreWorldPoint);
        }
    }

    private void UpdateMpBombardierCamera(double delta, Vector3 position, Basis basis)
    {
        _ = delta;
        HideMpCrewOverlays();
        if (BombardierCameraRig.TryComputeStationPose(
                _mpBombingSpec,
                position,
                basis,
                _mpStationLookYawRad,
                _mpStationLookPitchRad,
                _mpBombardierEyepiece,
                out Vector3 camPos,
                out Basis camBasis,
                out float fovDeg))
        {
            _camera.Fov = fovDeg;
            _camera.GlobalTransform = new Transform3D(camBasis, camPos);
        }
    }

    private void UpdateMpObserverCamera(double delta, Vector3 position, Basis basis)
    {
        _ = delta;
        HideMpCrewOverlays();
        CrewStationDefinition? station = ActiveMpCrewStation();
        Vec3 eyeBody = station?.EyeBody ?? new Vec3(0.0, 0.0, -0.5);
        Vector3 eyeLocal = GunnerCameraRig.BodyToLocal(eyeBody);
        float yaw = Mathf.Clamp((float)_mpStationLookYawRad, -2.45f, 2.45f);
        float pitch = Mathf.Clamp((float)_mpStationLookPitchRad, -1.25f, 1.15f);
        Basis look = basis.Rotated(basis.Y, yaw);
        look = look.Rotated(look.X, pitch);
        _camera.Fov = MpObserverDefaultFovDeg;
        _camera.GlobalTransform = new Transform3D(look.Orthonormalized(), position + basis * eyeLocal);
    }

    private void UpdateMpGunnerSightOverlay(Vector3 boreWorldPoint)
    {
        if (_mpGunnerSightOverlay is null)
        {
            return;
        }

        bool paused = GetTree().Paused || (_inGameMenu is { IsOpen: true });
        if (!_hudVisible || paused || _cameraMode != CameraMode.Gunner || !HasMpPlayerGunners())
        {
            _mpGunnerSightOverlay.SetState(default);
            return;
        }

        GunnerSystem gunner = _mpPlayerGunner!;
        int idx = Math.Clamp(_mpActiveGunnerMountIndex, 0, gunner.MountCount - 1);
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
            IsZoomed: _mpGunnerAds,
            IsFiring: _mpGunnerTriggerHeld && gunner.MountAmmo(idx) > 0 && !gunner.MountIsOccluded(idx),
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
        _mpGunnerSightOverlay.SetState(in state);
    }

    private void HideMpCrewOverlays() =>
        _mpGunnerSightOverlay?.SetState(default);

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
                _mpPlayerGunner!.ApplyManualAimDelta(
                    _mpActiveGunnerMountIndex, dAz, dEl, _mpGunnerTriggerHeld);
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
        if (_cameraMode != CameraMode.Gunner || !HasMpPlayerGunners())
        {
            return;
        }

        double fovScale = _mpGunnerCurrentFovDeg / GunnerCameraRig.NormalFovDeg;
        double degPerPx = MpGunnerMouseDegPerPxBase * fovScale;
        _mpPlayerGunner!.ApplyManualAimDelta(
            _mpActiveGunnerMountIndex, dx * degPerPx, -dy * degPerPx, _mpGunnerTriggerHeld);
    }

    private bool HandleMpCrewInputEvent(InputEvent @event)
    {
        if (_serverMode || _headlessClient || _scriptedNetInput
            || _inGameMenu is { IsOpen: true }
            || _mpCrewManifest is null
            || _cameraMode == CameraMode.Cockpit)
        {
            return false;
        }

        // Direct station jump via digits 1-9 / 0 while inside any non-pilot crew station.
        if (@event is InputEventKey key && key.Pressed && !key.Echo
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
            if (stationIdx >= 0 && stationIdx < _mpCrewManifest.StationCount)
            {
                EnterMpCrewStation(stationIdx, in _lastControls);
                return true;
            }
        }

        if (_cameraMode == CameraMode.Gunner && HasMpPlayerGunners())
        {
            if (@event is InputEventMouseMotion motion)
            {
                ApplyMpGunnerMouseDelta(motion.Relative.X, motion.Relative.Y);
                return true;
            }

            if (@event is InputEventMouseButton button)
            {
                if (button.ButtonIndex == MouseButton.Left)
                {
                    _mpGunnerTriggerHeld = button.Pressed;
                    _mpPlayerGunner!.SetManualAim(
                        _mpActiveGunnerMountIndex,
                        _mpPlayerGunner.MountTargetAzimuthDeg(_mpActiveGunnerMountIndex),
                        _mpPlayerGunner.MountTargetElevationDeg(_mpActiveGunnerMountIndex),
                        _mpGunnerTriggerHeld);
                    _mpCrewDirty = true;
                    return true;
                }

                if (button.ButtonIndex == MouseButton.Right)
                {
                    _mpGunnerAds = button.Pressed;
                    _mpCrewDirty = true;
                    return true;
                }

                if (button.Pressed && button.ButtonIndex == MouseButton.WheelUp)
                {
                    CycleMpGunnerMount(-1, in _lastControls);
                    return true;
                }

                if (button.Pressed && button.ButtonIndex == MouseButton.WheelDown)
                {
                    CycleMpGunnerMount(+1, in _lastControls);
                    return true;
                }
            }

            return false;
        }

        if (_cameraMode is CameraMode.Bombardier or CameraMode.Observer
            && @event is InputEventMouseMotion lookMotion
            && Input.IsMouseButtonPressed(MouseButton.Right))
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
            || string.Equals(DisplayServer.GetName(), "headless", StringComparison.OrdinalIgnoreCase)
            || _inGameMenu is { IsOpen: true })
        {
            return;
        }

        if (_cameraMode == CameraMode.Gunner)
        {
            Input.MouseMode = Input.MouseModeEnum.Captured;
        }
        else
        {
            Input.MouseMode = Input.IsMouseButtonPressed(MouseButton.Right)
                ? Input.MouseModeEnum.Captured
                : Input.MouseModeEnum.Visible;
        }
    }

    private void ShowMpCrewStatus(string localeKey, string fallback) =>
        ShowHeadTrackStatus(LocalizationService.Catalog.ContainsKey(localeKey)
            ? LocalizationService.Tr(localeKey)
            : fallback);

    private sealed partial class MpCrewInputHook : Node
    {
        private readonly MultiplayerMain _owner;

        public MpCrewInputHook(MultiplayerMain owner) => _owner = owner;

        public override void _Input(InputEvent @event)
        {
            if (_owner.HandleMpCrewInputEvent(@event))
            {
                GetViewport().SetInputAsHandled();
            }
        }
    }
}
