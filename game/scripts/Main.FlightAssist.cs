using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;

namespace IronSkies.Game;

public partial class Main : Node3D
{
    private readonly FlightAssistController _flightAssist = new();
    private bool _awayFromPilotSeat;

    /// <summary>Scripted flights (tests, captures, replays) fly their own controls untouched.</summary>
    private bool FlightAidsAvailable =>
        _takeoffPilot is null && _demoControls is null && _demoAudioSequence is null
        && !_autopilot && !_replaying && !_structuresTest;

    private bool IsCrewStationAwayFromPilotSeat()
    {
        if (_cameraMode is CameraMode.Cockpit or CameraMode.Chase or CameraMode.Top
            or CameraMode.Flyby or CameraMode.Track)
        {
            _awayFromPilotSeat = false;
            return false;
        }

        if (_cameraMode == CameraMode.Gunner)
        {
            return true;
        }

        if (_cameraMode == CameraMode.Bombardier)
        {
            return CrewManifest.HasDedicatedBombardierStation(_bombingSpec);
        }

        return _awayFromPilotSeat;
    }

    /// <summary>
    /// Engages Spec 0069 straight-and-level autopilot when leaving the pilot seat for a
    /// dedicated non-pilot crew station (ADR-0046 Pillar 2). Leaves any already-active
    /// manual or bombing autopilot untouched. Returns true only when crew handoff engaged.
    /// </summary>
    private bool EnsureCrewStationAutopilot()
    {
        _awayFromPilotSeat = true;
        if (!FlightAidsAvailable)
        {
            return false;
        }

        var stick = new Controls(Elevator: _elevator, Aileron: _aileron, Rudder: _rudder);
        if (_flightAssist.TryEngageCrewHandoff(_sim, in stick))
        {
            ShowHeadTrackStatus(FlightAssistController.AutopilotCrewEngagedMessage());
            return true;
        }

        return false;
    }

    /// <summary>
    /// Re-latches the stick breakout baseline on returning to the pilot seat so Option B
    /// smooth stick breakout triggers cleanly on intentional deflection with zero jerk.
    /// </summary>
    private void NotifyReturnedToPilotSeat()
    {
        _awayFromPilotSeat = false;
        var stick = new Controls(Elevator: _elevator, Aileron: _aileron, Rudder: _rudder);
        _flightAssist.OnReturnedToPilotSeat(in stick);
    }

    private void ReadFlightAssistControls()
    {
        if (!FlightAidsAvailable)
        {
            return;
        }

        var stick = new Controls(Elevator: _elevator, Aileron: _aileron, Rudder: _rudder);
        if (_flightAssist.ReadHotkeys(_sim, stick) is { } message)
        {
            ShowHeadTrackStatus(message);
        }
    }

    private Controls ApplyFlightAssist(in Controls pilot) =>
        ApplyFlightAssist(in pilot, IsCrewStationAwayFromPilotSeat());

    private Controls ApplyFlightAssist(in Controls pilot, bool awayFromPilotSeat)
    {
        if (!FlightAidsAvailable)
        {
            return pilot;
        }

        Controls input = _flightAssistTest ? StepFlightAssistTest() : pilot;
        Controls controls = _flightAssist.Apply(
            _sim, input, PhysicsDt, out bool handedBack, awayFromPilotSeat: awayFromPilotSeat);
        if (handedBack)
        {
            ShowHeadTrackStatus(FlightAssistController.AutopilotOffMessage());
        }

        return controls;
    }
}
