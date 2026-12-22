using Godot;
using IronSkies.FlightModel.Aircraft;

namespace IronSkies.Game;

public partial class Main : Node3D
{
    private readonly FlightAssistController _flightAssist = new();

    /// <summary>Scripted flights (tests, captures, replays) fly their own controls untouched.</summary>
    private bool FlightAidsAvailable =>
        _takeoffPilot is null && _demoControls is null && _demoAudioSequence is null
        && !_autopilot && !_replaying && !_structuresTest;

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

    private Controls ApplyFlightAssist(in Controls pilot)
    {
        if (!FlightAidsAvailable)
        {
            return pilot;
        }

        Controls input = _flightAssistTest ? StepFlightAssistTest() : pilot;
        Controls controls = _flightAssist.Apply(_sim, input, PhysicsDt, out bool handedBack);
        if (handedBack)
        {
            ShowHeadTrackStatus(FlightAssistController.AutopilotOffMessage());
        }

        return controls;
    }
}
