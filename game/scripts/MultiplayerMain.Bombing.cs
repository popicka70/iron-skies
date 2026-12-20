using System;
using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;

namespace IronSkies.Game;

public sealed partial class MultiplayerMain : Node3D
{
    private const double MpBombingCourseStepDegPerSec = 18.0;
    private const double MpBombingCourseMaxOffsetDeg = 45.0;
    private const double MpBombingTrainIntervalStepSec = 0.05;

    private AircraftSimulator? _mpBombingConfiguredSim;
    private BombingSpec? _mpBombingSpec;
    private double _mpBombingCourseOffsetDeg;
    private bool _mpBombingDirty;

    private bool _prevMpBombBayKey;
    private bool _prevMpBombApKey;
    private bool _prevMpBombAutoRelKey;
    private bool _prevMpDiveBrakeKey;
    private bool _prevMpReleaseModeKey;
    private bool _prevMpStationGroupKey;
    private bool _prevMpFuzeModeKey;
    private bool _prevMpTrainDownKey;
    private bool _prevMpTrainUpKey;

    private void EnsureMpBombingConfigured()
    {
        if (_localSim is null || ReferenceEquals(_mpBombingConfiguredSim, _localSim))
        {
            return;
        }

        _mpBombingConfiguredSim = _localSim;
        _mpBombingSpec = StoreCatalog.LoadBombingSpec(_definition.Id);
        _localSim.ConfigureBombing(_mpBombingSpec);
        _mpBombingCourseOffsetDeg = 0.0;
        _mpBombingDirty = false;
    }

    private void ReadMpBombingControls()
    {
        EnsureMpBombingConfigured();
        if (_localSim is null)
        {
            return;
        }

        bool changed = false;

        bool bayKey = FlightInput.Pressed(FlightAction.BombBayToggle)
            || HotasInput.Pressed(HotasButton.BombBayToggle);
        if (bayKey && !_prevMpBombBayKey && _localSim.BombBay.HasBay)
        {
            _localSim.BombBay.Toggle();
            changed = true;
        }
        _prevMpBombBayKey = bayKey;

        bool apKey = FlightInput.Pressed(FlightAction.BombAutopilotToggle)
            || HotasInput.Pressed(HotasButton.BombAutopilotToggle);
        if (apKey && !_prevMpBombApKey)
        {
            if (_localSim.BombingAutopilotState.Engaged)
            {
                _localSim.BombingAutopilotState.Disengage();
            }
            else
            {
                BombingAutopilotMode mode = _mpBombingSpec is { Autopilot: not BombingAutopilotMode.None } spec
                    ? spec.Autopilot
                    : BombingAutopilotMode.LevelHold;
                Vec3 fwd = _localSim.State.Orientation.Rotate(Vec3.UnitX);
                double headingRad = DeterministicMath.Atan2(fwd.X, fwd.Y);
                _localSim.BombingAutopilotState.Engage(mode, _localSim.State.Position.Z, headingRad);
            }
            changed = true;
        }
        _prevMpBombApKey = apKey;

        bool autoRelKey = FlightInput.Pressed(FlightAction.BombAutoReleaseToggle)
            || HotasInput.Pressed(HotasButton.BombAutoReleaseToggle);
        if (autoRelKey && !_prevMpBombAutoRelKey)
        {
            _localSim.AutoReleaseEnabled = !_localSim.AutoReleaseEnabled;
            changed = true;
        }
        _prevMpBombAutoRelKey = autoRelKey;

        bool diveBrakeKey = FlightInput.Pressed(FlightAction.DiveBrakeToggle)
            || HotasInput.Pressed(HotasButton.DiveBrakeToggle);
        if (diveBrakeKey && !_prevMpDiveBrakeKey && _localSim.DiveBrakes.HasDiveBrakes)
        {
            _localSim.DiveBrakes.Toggle();
            changed = true;
        }
        _prevMpDiveBrakeKey = diveBrakeKey;

        bool releaseModeKey = FlightInput.Pressed(FlightAction.ReleaseModeCycle)
            || HotasInput.Pressed(HotasButton.ReleaseModeCycle);
        if (releaseModeKey && !_prevMpReleaseModeKey)
        {
            _localSim.Stores.CycleReleaseMode();
            changed = true;
        }
        _prevMpReleaseModeKey = releaseModeKey;

        bool stationGroupKey = FlightInput.Pressed(FlightAction.StationGroupCycle)
            || HotasInput.Pressed(HotasButton.StationGroupCycle);
        if (stationGroupKey && !_prevMpStationGroupKey)
        {
            _localSim.Stores.CycleStationGroup();
            changed = true;
        }
        _prevMpStationGroupKey = stationGroupKey;

        bool fuzeModeKey = FlightInput.Pressed(FlightAction.FuzeModeCycle)
            || HotasInput.Pressed(HotasButton.FuzeModeCycle);
        if (fuzeModeKey && !_prevMpFuzeModeKey)
        {
            _localSim.Stores.CycleFuzeMode();
            changed = true;
        }
        _prevMpFuzeModeKey = fuzeModeKey;

        bool trainDownKey = FlightInput.Pressed(FlightAction.TrainIntervalDown)
            || HotasInput.Pressed(HotasButton.TrainIntervalDown);
        if (trainDownKey && !_prevMpTrainDownKey)
        {
            _localSim.Stores.AdjustTrainInterval(-MpBombingTrainIntervalStepSec);
            changed = true;
        }
        _prevMpTrainDownKey = trainDownKey;

        bool trainUpKey = FlightInput.Pressed(FlightAction.TrainIntervalUp)
            || HotasInput.Pressed(HotasButton.TrainIntervalUp);
        if (trainUpKey && !_prevMpTrainUpKey)
        {
            _localSim.Stores.AdjustTrainInterval(MpBombingTrainIntervalStepSec);
            changed = true;
        }
        _prevMpTrainUpKey = trainUpKey;

        double courseDir =
            ((FlightInput.Pressed(FlightAction.BombsightCourseRight) || HotasInput.Pressed(HotasButton.BombsightCourseRight)) ? 1.0 : 0.0)
            - ((FlightInput.Pressed(FlightAction.BombsightCourseLeft) || HotasInput.Pressed(HotasButton.BombsightCourseLeft)) ? 1.0 : 0.0);
        if (courseDir != 0.0)
        {
            double deltaDeg = courseDir * MpBombingCourseStepDegPerSec * PhysicsDt;
            _mpBombingCourseOffsetDeg = System.Math.Clamp(
                _mpBombingCourseOffsetDeg + deltaDeg,
                -MpBombingCourseMaxOffsetDeg,
                MpBombingCourseMaxOffsetDeg);
            if (_localSim.BombingAutopilotState.Engaged)
            {
                _localSim.BombingAutopilotState.AdjustCourse(deltaDeg * DeterministicMath.DegToRad);
            }
            changed = true;
        }

        if (_localSim.BombingAutopilotState.Engaged
            && (DeterministicMath.Abs(_aileron) > BombingAutopilot.ManualBreakoutThreshold
                || DeterministicMath.Abs(_elevator) > BombingAutopilot.ManualBreakoutThreshold
                || DeterministicMath.Abs(_rudder) > BombingAutopilot.ManualBreakoutThreshold))
        {
            _localSim.BombingAutopilotState.Disengage();
            changed = true;
        }

        if (changed)
        {
            _mpBombingDirty = true;
        }
    }

    private void SendMpBombingInputIfChanged()
    {
        if (_client is not { Connected: true, Joined: true } || _localSim is null || !_mpBombingDirty)
        {
            return;
        }

        ushort trainMs = (ushort)System.Math.Round(
            System.Math.Clamp(_localSim.Stores.ReleaseIntervalSeconds, 0.10, 2.50) * 1000.0);
        short courseCentideg = (short)System.Math.Round(
            System.Math.Clamp(_mpBombingCourseOffsetDeg, -180.0, 180.0) * 100.0);
        ushort contactAltM = (ushort)System.Math.Round(
            System.Math.Clamp(_localSim.DiveBrakes.ReleaseAglM, 0.0, ushort.MaxValue));
        BombingAutopilotMode apMode = _localSim.BombingAutopilotState.Engaged
            ? _localSim.BombingAutopilotState.Mode
            : BombingAutopilotMode.None;

        var frame = new BombingInputFrame(
            Sequence: 0,
            BayOpen: _localSim.BombBay.TargetOpen >= 0.5,
            DiveBrake: _localSim.DiveBrakes.TargetDeployed,
            ApCoupled: _localSim.BombingAutopilotState.Engaged,
            AutoRelease: _localSim.AutoReleaseEnabled,
            FuzeMode: _localSim.Stores.FuzeMode,
            ReleaseMode: _localSim.Stores.Mode,
            StationGroup: _localSim.Stores.StationGroup,
            TrainIntervalMs: trainMs,
            CourseAdjustCentideg: courseCentideg,
            ContactAltM: contactAltM,
            AutopilotMode: apMode);
        _client.SendBombingInputIfChanged(in frame);
        _mpBombingDirty = false;
    }
}
