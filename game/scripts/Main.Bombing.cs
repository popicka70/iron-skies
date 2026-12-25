using System;
using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Math;

namespace IronSkies.Game;

public partial class Main : Node3D
{
    private const double BombingCourseStepDegPerSec = 18.0;
    private const double BombingCourseMaxOffsetDeg = 45.0;
    private const double BombingRateBiasStepMsPerSec = 15.0;
    private const double BombingRateBiasMaxMs = 80.0;
    private const double BombingAltBiasStepMPerSec = 250.0;
    private const double BombingAltBiasMaxM = 2000.0;
    private const double BombingTrainIntervalStepSec = 0.05;
    private const double BombingBreakoutThreshold = BombingAutopilot.ManualBreakoutThreshold;
    private const float BombardierYawLimitRad = 1.15f;
    private const float BombardierPitchMinRad = -1.20f;
    private const float BombardierPitchMaxRad = 0.55f;

    private BombingSpec? _bombingSpec;
    private BombsightOverlay? _bombsightOverlay;
    private BombingHudStrip? _bombingHudStrip;
    private Node3D? _bombardierNoseFrame;
    private BombsightSolution _lastBombsightSolution;
    private bool _bombsightEyepieceActive;
    private bool _bombsightStartEyepiece;
    private bool _bombingUseSecondarySight;
    private BombsightKind? _cliSightOverride;
    private bool _diveBrakesStartDeployed;
    private BombFuzeMode? _cliFuzeOverride;
    private StationGroupFilter? _cliStationGroupOverride;
    private bool _bombingTest;

    private double _bombardierLookYawRad;
    private double _bombardierLookPitchRad;
    private float _bombsightFovOffsetDeg;
    private double _bombingCourseOffsetDeg;
    private double _bombingRateBiasMs;
    private double _bombingAltBiasM;
    private Vec3 _bombingTargetEnu;
    private bool _bombingHasTarget;
    private Vec3? _cliBombingTargetEnu;
    private int _bombsightMouseReleaseTicks;

    private bool _prevBombBayKey;
    private bool _prevBombApKey;
    private bool _prevBombAutoRelKey;
    private bool _prevBombsightStationKey;
    private bool _prevBombsightViewKey;
    private bool _prevDiveBrakeKey;
    private bool _prevReleaseModeKey;
    private bool _prevStationGroupKey;
    private bool _prevFuzeModeKey;
    private bool _prevTrainDownKey;
    private bool _prevTrainUpKey;

    private void ParseBombingCliOptions()
    {
        string? cameraOption = ReadUserOption("--camera");
        if (string.Equals(cameraOption, "bombardier", StringComparison.OrdinalIgnoreCase))
        {
            _cameraMode = CameraMode.Bombardier;
        }

        if (HasUserFlag("--bombsight"))
        {
            _bombsightStartEyepiece = true;
            string? sightArg = ReadBombSightFlagValue();
            if (!string.IsNullOrWhiteSpace(sightArg))
            {
                string norm = sightArg.Trim().ToLowerInvariant().Replace("-", "").Replace("_", "");
                if (norm == "secondary")
                {
                    _bombingUseSecondarySight = true;
                }
                else
                {
                    _cliSightOverride = norm switch
                    {
                        "norden" or "nordenm9" => BombsightKind.NordenM9,
                        "mk14" or "rafmk14" => BombsightKind.RafMk14,
                        "sabs" or "rafsabs" => BombsightKind.RafSabs,
                        "lotfe7" or "lotfe7c" or "lotfe7d" => BombsightKind.Lotfe7,
                        "lotfe7k" => BombsightKind.Lotfe7K,
                        "stuvi5b" or "stuvi" => BombsightKind.Stuvi5B,
                        "gv219" or "gv219d" or "goerzgv219" => BombsightKind.GoerzGv219,
                        "reflector" or "reflectordive" => BombsightKind.ReflectorDive,
                        _ => null,
                    };
                }
            }
        }

        _diveBrakesStartDeployed = HasUserFlag("--dive-brakes");

        if (ReadUserOption("--fuze") is { } fuzeOpt)
        {
            _cliFuzeOverride = fuzeOpt.Trim().ToLowerInvariant().Replace("-", "").Replace("_", "") switch
            {
                "auto" => BombFuzeMode.Auto,
                "safe" => BombFuzeMode.Safe,
                "instant" => BombFuzeMode.Instant,
                "short" or "shortdelay" => BombFuzeMode.ShortDelay,
                "low" or "lowlevel" => BombFuzeMode.LowLevel,
                "skip" => BombFuzeMode.Skip,
                _ => null,
            };
        }

        if (ReadUserOption("--station-group") is { } groupOpt)
        {
            _cliStationGroupOverride = groupOpt.Trim().ToLowerInvariant().Replace("-", "").Replace("_", "") switch
            {
                "all" => StationGroupFilter.All,
                "internal" or "internalbay" or "bay" => StationGroupFilter.InternalBay,
                "external" or "externalracks" or "wings" => StationGroupFilter.ExternalRacks,
                _ => null,
            };
        }

        if (ReadUserOption("--bombing-target") is { } tgtOpt)
        {
            string[] parts = tgtOpt.Split(',');
            if (parts.Length == 3
                && double.TryParse(parts[0], System.Globalization.NumberStyles.Float, System.Globalization.CultureInfo.InvariantCulture, out double te)
                && double.TryParse(parts[1], System.Globalization.NumberStyles.Float, System.Globalization.CultureInfo.InvariantCulture, out double tn)
                && double.TryParse(parts[2], System.Globalization.NumberStyles.Float, System.Globalization.CultureInfo.InvariantCulture, out double tz)
                && double.IsFinite(te) && double.IsFinite(tn) && double.IsFinite(tz))
            {
                _cliBombingTargetEnu = new Vec3(te, tn, tz);
            }
        }
    }

    private static string? ReadBombSightFlagValue()
    {
        string[] args = OS.GetCmdlineUserArgs();
        for (int i = args.Length - 1; i >= 0; i--)
        {
            if (args[i] == "--bombsight")
            {
                if (i + 1 < args.Length && !args[i + 1].StartsWith("--", StringComparison.Ordinal))
                {
                    return args[i + 1];
                }
                return null;
            }
        }
        return null;
    }

    private void InitializeBombingVisuals()
    {
        _bombingSpec = StoreCatalog.LoadBombingSpec(_definition.Id);
        _aircraft.ConfigureBombing(_bombingSpec);

        if (_bombardierNoseFrame is not null)
        {
            _bombardierNoseFrame.GetParent()?.RemoveChild(_bombardierNoseFrame);
            _bombardierNoseFrame.QueueFree();
            _bombardierNoseFrame = null;
        }

        if (_bombingSpec is { Station: not null } && HasDedicatedBombardierStation(_bombingSpec))
        {
            BombardierCameraRig.BuildNoseFrameNode(_aircraft, _bombingSpec);
            _bombardierNoseFrame = _aircraft.GetNodeOrNull<Node3D>(BombardierCameraRig.NoseFrameNodeName);
        }

        if (_bombsightStartEyepiece && _bombingSpec is not null)
        {
            _bombsightEyepieceActive = true;
            if (_cliSightOverride.HasValue && _cliSightOverride.Value == _bombingSpec.SecondarySight)
            {
                _bombingUseSecondarySight = true;
            }

            bool isCockpitSight = _cliSightOverride is BombsightKind.Stuvi5B or BombsightKind.ReflectorDive
                || (!HasDedicatedBombardierStation(_bombingSpec) && _bombingSpec.Sight == BombsightKind.ReflectorDive);
            if (_cameraMode == CameraMode.Chase)
            {
                _cameraMode = isCockpitSight ? CameraMode.Cockpit : CameraMode.Bombardier;
            }
        }
        else if (_cameraMode == CameraMode.Bombardier && !HasDedicatedBombardierStation(_bombingSpec))
        {
            _cameraMode = CameraMode.Cockpit;
        }
    }

    private void BuildBombingHud(CanvasLayer hudLayer)
    {
        if (_bombsightOverlay is null)
        {
            _bombsightOverlay = new BombsightOverlay { Name = "BombsightOverlay" };
            AddChild(_bombsightOverlay);
            _bombsightOverlay.SetVisibleMode(false);
            _bombsightOverlay.CommandTriggered += OnBombsightUiCommand;
            _bombsightOverlay.ApertureTargetClicked += OnBombsightApertureTargetClicked;
            _bombsightOverlay.ApertureCourseRateDragged += OnBombsightApertureCourseRateDragged;
            _bombsightOverlay.ApertureOpticsPanned += OnBombsightApertureOpticsPanned;
            _bombsightOverlay.ApertureZoomStepped += OnBombsightApertureZoomStepped;
        }

        if (_bombingHudStrip is null)
        {
            _bombingHudStrip = new BombingHudStrip { Name = "BombingHudStrip" };
            hudLayer.AddChild(_bombingHudStrip);
            _bombingHudStrip.Visible = false;
        }
    }

    private void ResetBombingState()
    {
        _bombingSpec ??= StoreCatalog.LoadBombingSpec(_definition.Id);
        _sim.ConfigureBombing(_bombingSpec);
        if (_cliFuzeOverride.HasValue)
        {
            _sim.Stores.SetFuzeMode(_cliFuzeOverride.Value);
        }
        if (_cliStationGroupOverride.HasValue)
        {
            _sim.Stores.SetStationGroup(_cliStationGroupOverride.Value);
        }

        bool initialBayOpen = _bombBayStartOpen
            || (_cameraMode == CameraMode.BombBay && _bombBayOpenAtSec <= 0.0);
        if (_bombingSpec is { HasBombBay: true })
        {
            _sim.BombBay.SetOpenImmediate(initialBayOpen ? 1.0 : 0.0);
            _aircraft.SetBombBayOpenFraction(initialBayOpen ? 1.0f : 0.0f);
        }
        else
        {
            _aircraft.SetBombBayOpen(initialBayOpen, 0.0, immediate: true);
        }
        _storeVisual.SetBombBayOpen(initialBayOpen);

        bool initialDiveBrakes = _diveBrakesStartDeployed;
        if (_bombingSpec is { HasDiveBrakes: true })
        {
            _sim.DiveBrakes.SetDeployImmediate(initialDiveBrakes ? 1.0 : 0.0);
            _aircraft.SetDiveBrakeFraction(initialDiveBrakes ? 1.0f : 0.0f);
        }

        _bombsightEyepieceActive = _bombsightStartEyepiece;
        _bombardierLookYawRad = 0.0;
        _bombardierLookPitchRad = 0.0;
        _bombsightFovOffsetDeg = 0.0f;
        _bombingCourseOffsetDeg = 0.0;
        _bombingRateBiasMs = 0.0;
        _bombingAltBiasM = 0.0;
        _bombingHasTarget = _cliBombingTargetEnu.HasValue;
        _bombingTargetEnu = _cliBombingTargetEnu ?? Vec3.Zero;
        _bombsightMouseReleaseTicks = 0;
        _lastBombsightSolution = default;

        _prevBombBayKey = false;
        _prevBombApKey = false;
        _prevBombAutoRelKey = false;
        _prevBombsightStationKey = false;
        _prevBombsightViewKey = false;
        _prevDiveBrakeKey = false;
        _prevReleaseModeKey = false;
        _prevStationGroupKey = false;
        _prevFuzeModeKey = false;
        _prevTrainDownKey = false;
        _prevTrainUpKey = false;
    }

    private void ReadBombingControls()
    {
        if (_sim is null)
        {
            return;
        }

        bool bayKey = FlightInput.Pressed(FlightAction.BombBayToggle)
            || HotasInput.Pressed(HotasButton.BombBayToggle);
        if (bayKey && !_prevBombBayKey && _sim.BombBay.HasBay)
        {
            _sim.BombBay.Toggle();
        }
        _prevBombBayKey = bayKey;

        bool apKey = FlightInput.Pressed(FlightAction.BombAutopilotToggle)
            || HotasInput.Pressed(HotasButton.BombAutopilotToggle);
        if (apKey && !_prevBombApKey)
        {
            ToggleBombingAutopilot();
        }
        _prevBombApKey = apKey;

        bool autoRelKey = FlightInput.Pressed(FlightAction.BombAutoReleaseToggle)
            || HotasInput.Pressed(HotasButton.BombAutoReleaseToggle);
        if (autoRelKey && !_prevBombAutoRelKey)
        {
            _sim.AutoReleaseEnabled = !_sim.AutoReleaseEnabled;
        }
        _prevBombAutoRelKey = autoRelKey;

        bool stationKey = FlightInput.Pressed(FlightAction.BombsightStation)
            || HotasInput.Pressed(HotasButton.BombsightStation);
        if (stationKey && !_prevBombsightStationKey)
        {
            CycleBombardierStation();
        }
        _prevBombsightStationKey = stationKey;

        bool viewKey = FlightInput.Pressed(FlightAction.BombsightView)
            || HotasInput.Pressed(HotasButton.BombsightView);
        if (viewKey && !_prevBombsightViewKey)
        {
            ToggleBombsightView();
        }
        _prevBombsightViewKey = viewKey;

        bool diveBrakeKey = FlightInput.Pressed(FlightAction.DiveBrakeToggle)
            || HotasInput.Pressed(HotasButton.DiveBrakeToggle);
        if (diveBrakeKey && !_prevDiveBrakeKey && _sim.DiveBrakes.HasDiveBrakes)
        {
            _sim.DiveBrakes.Toggle();
        }
        _prevDiveBrakeKey = diveBrakeKey;

        bool releaseModeKey = FlightInput.Pressed(FlightAction.ReleaseModeCycle)
            || HotasInput.Pressed(HotasButton.ReleaseModeCycle);
        if (releaseModeKey && !_prevReleaseModeKey)
        {
            _sim.Stores.CycleReleaseMode();
        }
        _prevReleaseModeKey = releaseModeKey;

        bool stationGroupKey = FlightInput.Pressed(FlightAction.StationGroupCycle)
            || HotasInput.Pressed(HotasButton.StationGroupCycle);
        if (stationGroupKey && !_prevStationGroupKey)
        {
            _sim.Stores.CycleStationGroup();
        }
        _prevStationGroupKey = stationGroupKey;

        bool fuzeModeKey = FlightInput.Pressed(FlightAction.FuzeModeCycle)
            || HotasInput.Pressed(HotasButton.FuzeModeCycle);
        if (fuzeModeKey && !_prevFuzeModeKey)
        {
            _sim.Stores.CycleFuzeMode();
        }
        _prevFuzeModeKey = fuzeModeKey;

        bool trainDownKey = FlightInput.Pressed(FlightAction.TrainIntervalDown)
            || HotasInput.Pressed(HotasButton.TrainIntervalDown);
        if (trainDownKey && !_prevTrainDownKey)
        {
            _sim.Stores.AdjustTrainInterval(-BombingTrainIntervalStepSec);
        }
        _prevTrainDownKey = trainDownKey;

        bool trainUpKey = FlightInput.Pressed(FlightAction.TrainIntervalUp)
            || HotasInput.Pressed(HotasButton.TrainIntervalUp);
        if (trainUpKey && !_prevTrainUpKey)
        {
            _sim.Stores.AdjustTrainInterval(BombingTrainIntervalStepSec);
        }
        _prevTrainUpKey = trainUpKey;

        double courseDir =
            ((FlightInput.Pressed(FlightAction.BombsightCourseRight) || HotasInput.Pressed(HotasButton.BombsightCourseRight)) ? 1.0 : 0.0)
            - ((FlightInput.Pressed(FlightAction.BombsightCourseLeft) || HotasInput.Pressed(HotasButton.BombsightCourseLeft)) ? 1.0 : 0.0);
        if (courseDir != 0.0)
        {
            double deltaDeg = courseDir * BombingCourseStepDegPerSec * PhysicsDt;
            _bombingCourseOffsetDeg = System.Math.Clamp(
                _bombingCourseOffsetDeg + deltaDeg,
                -BombingCourseMaxOffsetDeg,
                BombingCourseMaxOffsetDeg);
            if (_sim.BombingAutopilotState.Engaged)
            {
                _sim.BombingAutopilotState.AdjustCourse(deltaDeg * DeterministicMath.DegToRad);
            }
        }

        double rateDir =
            ((FlightInput.Pressed(FlightAction.BombsightRateUp) || HotasInput.Pressed(HotasButton.BombsightRateUp)) ? 1.0 : 0.0)
            - ((FlightInput.Pressed(FlightAction.BombsightRateDown) || HotasInput.Pressed(HotasButton.BombsightRateDown)) ? 1.0 : 0.0);
        if (rateDir != 0.0)
        {
            _bombingRateBiasMs = System.Math.Clamp(
                _bombingRateBiasMs + rateDir * BombingRateBiasStepMsPerSec * PhysicsDt,
                -BombingRateBiasMaxMs,
                BombingRateBiasMaxMs);
            _bombingAltBiasM = System.Math.Clamp(
                _bombingAltBiasM + rateDir * BombingAltBiasStepMPerSec * PhysicsDt,
                -BombingAltBiasMaxM,
                BombingAltBiasMaxM);
        }

        // Immediate breakout when deliberate pilot stick/rudder exceeds 15%.
        if (_sim.BombingAutopilotState.Engaged
            && (DeterministicMath.Abs(_aileron) > BombingBreakoutThreshold
                || DeterministicMath.Abs(_elevator) > BombingBreakoutThreshold
                || DeterministicMath.Abs(_rudder) > BombingBreakoutThreshold))
        {
            _sim.BombingAutopilotState.Disengage();
        }

        if (_bombsightMouseReleaseTicks > 0)
        {
            _release = true;
            _bombsightMouseReleaseTicks--;
        }
    }

    private bool IsBombsightUiInteractive() =>
        _bombsightOverlay is { IsInteractiveActive: true };

    private void OnBombsightUiCommand(BombsightUiCommand command)
    {
        if (_sim is null)
        {
            return;
        }

        switch (command)
        {
            case BombsightUiCommand.TargetAltDecrease:
                _bombingAltBiasM = System.Math.Clamp(_bombingAltBiasM - 50.0, -BombingAltBiasMaxM, BombingAltBiasMaxM);
                break;
            case BombsightUiCommand.TargetAltIncrease:
                _bombingAltBiasM = System.Math.Clamp(_bombingAltBiasM + 50.0, -BombingAltBiasMaxM, BombingAltBiasMaxM);
                break;
            case BombsightUiCommand.TargetAltReset:
                _bombingAltBiasM = 0.0;
                break;
            case BombsightUiCommand.RateBiasDecrease:
                _bombingRateBiasMs = System.Math.Clamp(_bombingRateBiasMs - 2.0, -BombingRateBiasMaxMs, BombingRateBiasMaxMs);
                break;
            case BombsightUiCommand.RateBiasIncrease:
                _bombingRateBiasMs = System.Math.Clamp(_bombingRateBiasMs + 2.0, -BombingRateBiasMaxMs, BombingRateBiasMaxMs);
                break;
            case BombsightUiCommand.RateBiasReset:
                _bombingRateBiasMs = 0.0;
                break;
            case BombsightUiCommand.CourseDecrease:
                AdjustBombsightCourseDeg(-1.0);
                break;
            case BombsightUiCommand.CourseIncrease:
                AdjustBombsightCourseDeg(1.0);
                break;
            case BombsightUiCommand.CourseReset:
                AdjustBombsightCourseDeg(-_bombingCourseOffsetDeg);
                break;
            case BombsightUiCommand.ToggleAutopilot:
                ToggleBombingAutopilot();
                break;
            case BombsightUiCommand.ToggleAutoRelease:
                _sim.AutoReleaseEnabled = !_sim.AutoReleaseEnabled;
                break;
            case BombsightUiCommand.ToggleBombBay:
                if (_sim.BombBay.HasBay)
                {
                    _sim.BombBay.Toggle();
                }
                break;
            case BombsightUiCommand.ToggleDiveBrakes:
                if (_sim.DiveBrakes.HasDiveBrakes)
                {
                    _sim.DiveBrakes.Toggle();
                }
                break;
            case BombsightUiCommand.CycleReleaseMode:
                _sim.Stores.CycleReleaseMode();
                break;
            case BombsightUiCommand.CycleStationGroup:
                _sim.Stores.CycleStationGroup();
                break;
            case BombsightUiCommand.CycleFuzeMode:
                _sim.Stores.CycleFuzeMode();
                break;
            case BombsightUiCommand.TrainIntervalDecrease:
                _sim.Stores.AdjustTrainInterval(-BombingTrainIntervalStepSec);
                break;
            case BombsightUiCommand.TrainIntervalIncrease:
                _sim.Stores.AdjustTrainInterval(BombingTrainIntervalStepSec);
                break;
            case BombsightUiCommand.ReleaseBomb:
                _bombsightMouseReleaseTicks = 2;
                break;
            case BombsightUiCommand.ResetSight:
                AdjustBombsightCourseDeg(-_bombingCourseOffsetDeg);
                _bombingRateBiasMs = 0.0;
                _bombingAltBiasM = 0.0;
                _bombardierLookYawRad = 0.0;
                _bombardierLookPitchRad = 0.0;
                _bombsightFovOffsetDeg = 0.0f;
                _bombingHasTarget = false;
                _bombingTargetEnu = Vec3.Zero;
                break;
            case BombsightUiCommand.CloseSight:
                _bombsightEyepieceActive = false;
                if (_cameraMode == CameraMode.Bombardier)
                {
                    ReturnToPilotSeat(flashSchematic: false);
                }
                else
                {
                    SyncMouseModeForActiveView();
                }
                break;
        }
    }

    private void AdjustBombsightCourseDeg(double deltaDeg)
    {
        double prev = _bombingCourseOffsetDeg;
        _bombingCourseOffsetDeg = System.Math.Clamp(
            _bombingCourseOffsetDeg + deltaDeg,
            -BombingCourseMaxOffsetDeg,
            BombingCourseMaxOffsetDeg);
        double applied = _bombingCourseOffsetDeg - prev;
        if (applied != 0.0 && _sim.BombingAutopilotState.Engaged)
        {
            _sim.BombingAutopilotState.AdjustCourse(applied * DeterministicMath.DegToRad);
        }
    }

    private void OnBombsightApertureTargetClicked(Vector2 screenPos)
    {
        if (_camera is null || _ground is null)
        {
            return;
        }

        Vector3 rayOrigin = _camera.ProjectRayOrigin(screenPos);
        Vector3 rayDir = _camera.ProjectRayNormal(screenPos);
        if (TryIntersectBombsightRayWithGround(rayOrigin, rayDir, out Vec3 hitEnu))
        {
            _bombingTargetEnu = hitEnu;
            _bombingHasTarget = true;
        }
    }

    private void OnBombsightApertureCourseRateDragged(Vector2 relative)
    {
        if (IsAutomatedCameraLocked())
        {
            return;
        }

        // Left-drag inside the optical lens slews course/autopilot horizontally and rate/optics vertically.
        AdjustBombsightCourseDeg(relative.X * 0.06);
        _bombingRateBiasMs = System.Math.Clamp(
            _bombingRateBiasMs - relative.Y * 0.08,
            -BombingRateBiasMaxMs,
            BombingRateBiasMaxMs);
        _bombardierLookYawRad = System.Math.Clamp(
            _bombardierLookYawRad - relative.X * 0.0018,
            -0.45,
            0.45);
        _bombardierLookPitchRad = System.Math.Clamp(
            _bombardierLookPitchRad - relative.Y * 0.0018,
            -0.45,
            0.45);
    }

    private void OnBombsightApertureOpticsPanned(Vector2 relative)
    {
        if (IsAutomatedCameraLocked())
        {
            return;
        }

        _bombardierLookYawRad = System.Math.Clamp(
            _bombardierLookYawRad - relative.X * 0.0022,
            -0.45,
            0.45);
        _bombardierLookPitchRad = System.Math.Clamp(
            _bombardierLookPitchRad - relative.Y * 0.0022,
            -0.45,
            0.45);
    }

    private void OnBombsightApertureZoomStepped(float deltaFovDeg)
    {
        _bombsightFovOffsetDeg = Mathf.Clamp(_bombsightFovOffsetDeg + deltaFovDeg, -12.0f, 24.0f);
    }

    private bool TryIntersectBombsightRayWithGround(Vector3 rayOrigin, Vector3 rayDir, out Vec3 hitEnu)
    {
        const double maxRangeM = 40_000.0;
        const double stepM = 120.0;
        double prevT = 0.0;
        Vec3 prevEnu = SimBridge.ToSim(rayOrigin, _renderOrigin);
        double prevClearance = prevEnu.Z - _ground.HeightAt(prevEnu.X, prevEnu.Y);

        for (double t = stepM; t <= maxRangeM; t += stepM)
        {
            Vec3 pEnu = SimBridge.ToSim(rayOrigin + rayDir * (float)t, _renderOrigin);
            double clearance = pEnu.Z - _ground.HeightAt(pEnu.X, pEnu.Y);
            if (clearance <= 0.0 && prevClearance > 0.0)
            {
                double lo = prevT;
                double hi = t;
                for (int iter = 0; iter < 10; iter++)
                {
                    double mid = 0.5 * (lo + hi);
                    Vec3 mEnu = SimBridge.ToSim(rayOrigin + rayDir * (float)mid, _renderOrigin);
                    if (mEnu.Z - _ground.HeightAt(mEnu.X, mEnu.Y) <= 0.0)
                    {
                        hi = mid;
                    }
                    else
                    {
                        lo = mid;
                    }
                }

                Vec3 finalEnu = SimBridge.ToSim(rayOrigin + rayDir * (float)hi, _renderOrigin);
                hitEnu = new Vec3(finalEnu.X, finalEnu.Y, _ground.HeightAt(finalEnu.X, finalEnu.Y));
                return true;
            }

            prevT = t;
            prevClearance = clearance;
        }

        hitEnu = Vec3.Zero;
        return false;
    }

    private void ToggleBombingAutopilot()
    {
        if (_sim.BombingAutopilotState.Engaged)
        {
            _sim.BombingAutopilotState.Disengage();
            return;
        }

        BombingAutopilotMode mode = _bombingSpec is { Autopilot: not BombingAutopilotMode.None } spec
            ? spec.Autopilot
            : BombingAutopilotMode.LevelHold;
        Vec3 forward = _sim.State.Orientation.Rotate(Vec3.UnitX);
        double headingRad = DeterministicMath.Atan2(forward.X, forward.Y);
        _sim.BombingAutopilotState.Engage(mode, _sim.State.Position.Z, headingRad);
    }

    private void CycleBombardierStation()
    {
        bool hasStation = HasDedicatedBombardierStation(_bombingSpec);
        bool hasBay = (_bombingSpec?.HasBombBay ?? false) || _aircraft.SupportsBombBay;

        CameraMode targetMode;
        if (hasStation && hasBay)
        {
            targetMode = _cameraMode switch
            {
                CameraMode.Cockpit => CameraMode.Bombardier,
                CameraMode.Bombardier => CameraMode.BombBay,
                CameraMode.BombBay => CameraMode.Cockpit,
                _ => CameraMode.Bombardier,
            };
        }
        else if (hasStation)
        {
            targetMode = _cameraMode == CameraMode.Bombardier
                ? CameraMode.Cockpit
                : CameraMode.Bombardier;
        }
        else if (hasBay)
        {
            targetMode = _cameraMode == CameraMode.BombBay
                ? CameraMode.Cockpit
                : CameraMode.BombBay;
        }
        else
        {
            return;
        }

        if (targetMode == CameraMode.Bombardier)
        {
            if (_crewManifest is { HasNonPilotBombardier: true })
            {
                EnterCrewStation(_crewManifest.BombardierStationIndex, flashSchematic: true);
            }
            else
            {
                EnsureCrewStationAutopilot();
                _cameraMode = CameraMode.Bombardier;
                _bombardierLookYawRad = 0.0;
                _bombardierLookPitchRad = 0.0;
                _aircraft?.SetActiveCrewStation("bombardier", isFirstPersonStation: true);
            }
        }
        else if (targetMode == CameraMode.Cockpit)
        {
            ReturnToPilotSeat(flashSchematic: true);
        }
        else
        {
            _cameraMode = targetMode;
            _aircraft?.SetActiveCrewStation(null, isFirstPersonStation: false);
        }
    }

    private void ToggleBombsightView()
    {
        if (_bombingSpec is null || _bombingSpec.Sight == BombsightKind.None)
        {
            _bombsightEyepieceActive = false;
            return;
        }

        if (_cameraMode == CameraMode.Bombardier)
        {
            _bombsightEyepieceActive = !_bombsightEyepieceActive;
            if (_bombsightEyepieceActive && _bombingSpec.SecondarySight != BombsightKind.None)
            {
                // Keep primary sight active in bombardier station eyepiece.
                _bombingUseSecondarySight = false;
            }
            return;
        }

        if (_cameraMode == CameraMode.Cockpit)
        {
            bool hasCockpitSight = _bombingSpec.Sight == BombsightKind.ReflectorDive
                || _bombingSpec.SecondarySight is BombsightKind.Stuvi5B or BombsightKind.ReflectorDive
                || !HasDedicatedBombardierStation(_bombingSpec);
            if (hasCockpitSight)
            {
                _bombsightEyepieceActive = !_bombsightEyepieceActive;
                _bombingUseSecondarySight = _bombingSpec.SecondarySight is BombsightKind.Stuvi5B or BombsightKind.ReflectorDive;
            }
            else if (HasDedicatedBombardierStation(_bombingSpec))
            {
                _bombsightEyepieceActive = true;
                _bombingUseSecondarySight = false;
                if (_crewManifest is { HasNonPilotBombardier: true })
                {
                    EnterCrewStation(_crewManifest.BombardierStationIndex, flashSchematic: true);
                }
                else
                {
                    EnsureCrewStationAutopilot();
                    _cameraMode = CameraMode.Bombardier;
                    _bombardierLookYawRad = 0.0;
                    _bombardierLookPitchRad = 0.0;
                    _aircraft?.SetActiveCrewStation("bombardier", isFirstPersonStation: true);
                }
            }
            return;
        }

        // From external views or other crew stations, jump into the airframe's primary sight station cleanly.
        if (HasDedicatedBombardierStation(_bombingSpec))
        {
            _bombsightEyepieceActive = true;
            _bombingUseSecondarySight = false;
            if (_crewManifest is { HasNonPilotBombardier: true })
            {
                EnterCrewStation(_crewManifest.BombardierStationIndex, flashSchematic: true);
            }
            else
            {
                EnsureCrewStationAutopilot();
                _cameraMode = CameraMode.Bombardier;
                _bombardierLookYawRad = 0.0;
                _bombardierLookPitchRad = 0.0;
                _aircraft?.SetActiveCrewStation("bombardier", isFirstPersonStation: true);
            }
        }
    }

    private Controls ApplyBombingAutoRelease(Controls playerControls)
    {
        if (!_sim.AutoReleaseEnabled
            || _sim.Stores.RemainingStores <= 0
            || !IsBombBayReadyForActiveLoadout()
            || !_bombingHasTarget)
        {
            return playerControls;
        }

        StoreDefinition? primary = _sim.Stores.PrimaryOrdnance();
        if (primary is null)
        {
            return playerControls;
        }

        SolveActiveBombsight(primary, out _lastBombsightSolution);
        if (_lastBombsightSolution.Valid && _lastBombsightSolution.AutoReleaseReady)
        {
            _release = true;
            return playerControls with { Release = true };
        }

        return playerControls;
    }

    private void SyncBombingBayAndDiveBrakeVisuals(double delta)
    {
        double elapsedBaySec = _tick * PhysicsDt + _viewTimeOffset;
        bool forcedBayOpen = _bombBayStartOpen
            || _cameraMode == CameraMode.BombBay
            || (_bombBayOpenAtSec >= 0.0 && elapsedBaySec >= _bombBayOpenAtSec);

        if (_bombingSpec is { HasBombBay: true })
        {
            if (forcedBayOpen || (_sim.Stores.HasInternalStations && _sim.Stores.IsTrainActive))
            {
                _sim.BombBay.SetTargetOpen(true);
            }

            float bayFraction = (float)_sim.BombBay.OpenFraction;
            _aircraft.SetBombBayOpenFraction(bayFraction);
            _storeVisual.SetBombBayOpen(bayFraction > 0.05f);
        }
        else
        {
            bool wantBombBayOpen = forcedBayOpen
                || (_sim.Stores.HasInternalStations && (_sim.Stores.IsTrainActive || _sim.Stores.FallingCount > 0));
            _aircraft.SetBombBayOpen(wantBombBayOpen, delta);
            _storeVisual.SetBombBayOpen(_aircraft.BombBayOpenFraction > 0.05f);
        }

        if (_bombingSpec is { HasDiveBrakes: true })
        {
            _aircraft.SetDiveBrakeFraction((float)_sim.DiveBrakes.DeployFraction);
        }
    }

    private void UpdateBombingOverlays()
    {
        bool paused = GetTree().Paused || (_inGameMenu is { IsOpen: true });
        bool inBombardier = _cameraMode == CameraMode.Bombardier;
        bool inCockpit = _cameraMode == CameraMode.Cockpit;
        bool inBombBay = _cameraMode == CameraMode.BombBay;

        if (_bombardierNoseFrame is not null)
        {
            BombardierCameraRig.SyncLegacyNoseFrameVisibility(_aircraft, inBombardier, _bombsightEyepieceActive);
        }

        if (!_hudVisible || paused)
        {
            HideBombingOverlays();
            return;
        }

        BombsightKind activeSight = ResolveActiveSight(out string variantId);
        bool showStuviAuto = inCockpit
            && activeSight == BombsightKind.Stuvi5B
            && _sim.DiveBrakes.DeployFraction > 0.1;
        bool overlayVisible = activeSight != BombsightKind.None
            && ((inBombardier && _bombsightEyepieceActive)
                || (inCockpit && (_bombsightEyepieceActive || showStuviAuto)));

        if (activeSight == BombsightKind.ReflectorDive && !(inCockpit && _bombsightEyepieceActive))
        {
            overlayVisible = false;
        }

        bool needSolve = overlayVisible || _sim.AutoReleaseEnabled || inBombardier || inBombBay;
        if (needSolve)
        {
            StoreDefinition? primary = _sim.Stores.PrimaryOrdnance();
            if (primary is not null)
            {
                SolveActiveBombsight(primary, out _lastBombsightSolution);
            }
            else
            {
                _lastBombsightSolution = default;
            }
        }

        if (_bombsightOverlay is null && _bombingHudStrip is null)
        {
            return;
        }

        double groundH = _ground.HeightAt(_sim.State.Position.X, _sim.State.Position.Y);
        double aglM = DeterministicMath.Max(0.0, _sim.State.Position.Z - groundH);
        Vec3 wind = _sim.WindVelocityEnu;
        double windSpeedMs = DeterministicMath.Sqrt(wind.X * wind.X + wind.Y * wind.Y);
        double windDirDeg = windSpeedMs > 0.05
            ? (DeterministicMath.Atan2(-wind.X, -wind.Y) / DeterministicMath.DegToRad + 360.0) % 360.0
            : 0.0;

        Vec3 fwd = _sim.State.Orientation.Rotate(Vec3.UnitX);
        Vec3 right = _sim.State.Orientation.Rotate(Vec3.UnitY);
        Vec3 up = -_sim.State.Orientation.Rotate(Vec3.UnitZ);
        double headingRad = DeterministicMath.Atan2(fwd.X, fwd.Y);
        double pitchRad = DeterministicMath.Atan2(fwd.Z, DeterministicMath.Sqrt(fwd.X * fwd.X + fwd.Y * fwd.Y));
        double bankRad = DeterministicMath.Atan2(-right.Z, up.Z);

        bool hasCutout = activeSight == BombsightKind.ReflectorDive && _bombingSpec?.HasBombBay != true
            ? true
            : (_bombingSpec?.Station?.HasExteriorCutout ?? false);
        bool hasBombBay = HasActiveBombBay();
        bool bayReady = IsBombBayReadyForActiveLoadout();
        bool targetOnScreen = false;
        float targetScreenX = 0.0f;
        float targetScreenY = 0.0f;
        if (_bombingHasTarget && overlayVisible && _camera is not null)
        {
            Vector3 targetWorld = SimBridge.ToGodot(_bombingTargetEnu, _renderOrigin);
            if (!_camera.IsPositionBehind(targetWorld))
            {
                Vector2 proj = _camera.UnprojectPosition(targetWorld);
                targetOnScreen = true;
                targetScreenX = proj.X;
                targetScreenY = proj.Y;
            }
        }

        var state = new BombsightOverlayState(
            Active: overlayVisible,
            Sight: activeSight,
            VariantId: variantId,
            Solution: _lastBombsightSolution,
            TargetAltitudeM: DeterministicMath.Max(50.0, aglM + _bombingAltBiasM),
            CourseOffsetDeg: _bombingCourseOffsetDeg,
            RateBiasMs: _bombingRateBiasMs,
            WindSpeedMs: windSpeedMs,
            WindDirDeg: windDirDeg,
            AutopilotEngaged: _sim.BombingAutopilotState.Engaged,
            AutopilotMode: _sim.BombingAutopilotState.Mode,
            AutoReleaseArmed: _sim.AutoReleaseEnabled,
            BayReady: bayReady,
            BayOpenFraction: hasBombBay ? _sim.BombBay.OpenFraction : -1.0,
            DiveBrakesDeployed: _sim.DiveBrakes.TargetDeployed || _sim.DiveBrakes.DeployFraction > 0.1,
            DiveBrakeFraction: (float)_sim.DiveBrakes.DeployFraction,
            FuzeMode: _sim.Stores.FuzeMode,
            ReleaseMode: _sim.Stores.Mode,
            TrainIntervalSec: _sim.Stores.ReleaseIntervalSeconds,
            StationGroup: _sim.Stores.StationGroup,
            RemainingBombs: _sim.Stores.RemainingStores,
            HasInteriorCutout: hasCutout,
            HeadingRad: headingRad,
            BankRad: bankRad,
            PitchRad: pitchRad,
            SpeedMs: _sim.Telemetry.SpeedMs,
            HasTarget: _bombingHasTarget,
            TargetOnScreen: targetOnScreen,
            TargetScreenX: targetScreenX,
            TargetScreenY: targetScreenY);

        if (_bombsightOverlay is not null)
        {
            bool wasInteractive = _bombsightOverlay.IsInteractiveActive;
            if (overlayVisible)
            {
                _bombsightOverlay.SetState(in state);
            }
            _bombsightOverlay.SetVisibleMode(overlayVisible);
            if (wasInteractive != _bombsightOverlay.IsInteractiveActive)
            {
                SyncMouseModeForActiveView();
            }
        }

        if (_bombingHudStrip is not null)
        {
            bool forceShow = inBombardier || inBombBay || overlayVisible;
            _bombingHudStrip.UpdateState(in state, forceShow);
        }
    }

    private void HideBombingOverlays()
    {
        _bombsightOverlay?.SetVisibleMode(false);
        if (_bombingHudStrip is not null)
        {
            _bombingHudStrip.Visible = false;
        }
        if (_bombardierNoseFrame is not null)
        {
            BombardierCameraRig.SyncLegacyNoseFrameVisibility(
                _aircraft, _cameraMode == CameraMode.Bombardier, _bombsightEyepieceActive);
        }
    }

    private void SolveActiveBombsight(StoreDefinition store, out BombsightSolution sol)
    {
        double targetElev = _bombingHasTarget
            ? _bombingTargetEnu.Z
            : _ground.HeightAt(_sim.State.Position.X, _sim.State.Position.Y);
        BombsightKind sightKind = ResolveActiveSight(out _);
        double pulloutG = _bombingSpec?.DiveBrakes?.PulloutG ?? 4.2;
        var input = new BombsightInput(
            PositionEnu: _sim.State.Position,
            VelocityEnu: _sim.State.VelocityEnu,
            WindEnu: _sim.WindVelocityEnu,
            Orientation: _sim.State.Orientation,
            TargetElevationM: targetElev,
            TargetPositionEnu: _bombingTargetEnu,
            HasTarget: _bombingHasTarget,
            CourseOffsetRad: _bombingCourseOffsetDeg * DeterministicMath.DegToRad,
            BayOpenFraction: _sim.BombBay.OpenFraction,
            RequireBayOpen: HasActiveBombBay()
                && _sim.Stores.HasInternalStations
                && _sim.Stores.StationGroup != StationGroupFilter.ExternalRacks,
            SightKind: sightKind == BombsightKind.None ? BombsightKind.NordenM9 : sightKind,
            PulloutLoadG: pulloutG);
        BombsightModel.Solve(in input, store, out sol, frame: null);
    }

    private bool HasActiveBombBay() =>
        _bombingSpec?.BombBay is { Style: not BombBayStyle.None };

    private bool IsBombBayReadyForActiveLoadout() =>
        !HasActiveBombBay()
        || !_sim.Stores.HasInternalStations
        || _sim.Stores.StationGroup == StationGroupFilter.ExternalRacks
        || !_sim.Stores.IsBayInterlockActive;

    private BombsightKind ResolveActiveSight(out string variantId)
    {
        variantId = "";
        if (_bombingSpec is null)
        {
            return BombsightKind.None;
        }

        if (_cliSightOverride is { } forced && forced != BombsightKind.None)
        {
            variantId = forced == _bombingSpec.SecondarySight
                ? (_bombingSpec.SecondarySightVariantId ?? "")
                : (_bombingSpec.SightVariantId ?? "");
            return forced;
        }

        bool preferSecondary = _bombingSpec.SecondarySight != BombsightKind.None
            && (_bombingUseSecondarySight
                || (_cameraMode == CameraMode.Cockpit
                    && _bombingSpec.SecondarySight is BombsightKind.Stuvi5B or BombsightKind.ReflectorDive));
        if (preferSecondary)
        {
            variantId = _bombingSpec.SecondarySightVariantId ?? "";
            return _bombingSpec.SecondarySight;
        }

        variantId = _bombingSpec.SightVariantId ?? "";
        return _bombingSpec.Sight;
    }

    private static bool HasDedicatedBombardierStation(BombingSpec? spec) =>
        CrewManifest.HasDedicatedBombardierStation(spec);

    private void ApplyBombardierLook(double yaw, double pitch)
    {
        if (_bombsightEyepieceActive)
        {
            return;
        }

        _bombardierLookYawRad = System.Math.Clamp(
            _bombardierLookYawRad + yaw * 1.4 * PhysicsDt,
            -BombardierYawLimitRad,
            BombardierYawLimitRad);
        _bombardierLookPitchRad = System.Math.Clamp(
            _bombardierLookPitchRad + pitch * 1.2 * PhysicsDt,
            BombardierPitchMinRad,
            BombardierPitchMaxRad);
    }

    private void ApplyBombardierMouseDelta(float dx, float dy)
    {
        if (_bombsightEyepieceActive)
        {
            OnBombsightApertureOpticsPanned(new Vector2(dx, dy));
            return;
        }

        _bombardierLookYawRad = System.Math.Clamp(
            _bombardierLookYawRad - dx * 0.004,
            -BombardierYawLimitRad,
            BombardierYawLimitRad);
        _bombardierLookPitchRad = System.Math.Clamp(
            _bombardierLookPitchRad - dy * 0.004,
            BombardierPitchMinRad,
            BombardierPitchMaxRad);
    }

    private void UpdateBombardierCamera(double delta)
    {
        StepCockpitCameraImpulse(delta, inCockpit: false);
        _aircraft.SetCockpitPanelOffset(Vector3.Zero);
        Vector3 aircraftPos = SimBridge.ToGodot(_viewPosition, _renderOrigin);
        Basis aircraftBasis = SimBridge.ToGodot(_viewOrientation);
        if (_renderOrigin.Globe is { } globe)
        {
            aircraftBasis = globe.Orientation(_viewPosition, aircraftBasis);
        }

        HeadTrackingPose headPose = EvaluateCrewStationHeadTracking(_definition.Id);
        if (BombardierCameraRig.TryComputeStationPose(
                _aircraft,
                _bombingSpec,
                aircraftPos,
                aircraftBasis,
                _bombardierLookYawRad,
                _bombardierLookPitchRad,
                _bombsightEyepieceActive,
                headPose,
                out Vector3 camPos,
                out Basis camBasis,
                out Vector3 seatOffsetWorld,
                out float fovDeg,
                out _,
                _bombsightFovOffsetDeg))
        {
            _camera.Fov = fovDeg;
            _camera.GlobalTransform = new Transform3D(camBasis, camPos);
            _aircraft.SetCrewStationCamera(camBasis, aircraftBasis, seatOffsetWorld);
            return;
        }

        UpdateCockpitCamera(delta, _aircraft.HasActiveHeroCockpit);
    }
}
