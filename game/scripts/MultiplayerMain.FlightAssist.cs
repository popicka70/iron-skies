using Godot;
using IronSkies.FlightModel.Aircraft;

namespace IronSkies.Game;

public sealed partial class MultiplayerMain : Node3D
{
    private readonly FlightAssistController _flightAssist = new();
    // Last assisted input, so a frame without a fixed step still sends what the aircraft flew.
    private Controls? _mpAssistedControls;

    private void ReadMpFlightAssistControls()
    {
        if (_localSim is null || _scriptedNetInput)
        {
            return;
        }

        var stick = new Controls(Elevator: _elevator, Aileron: _aileron, Rudder: _rudder);
        if (_flightAssist.ReadHotkeys(_localSim, stick) is { } message)
        {
            _mpBombingDirty = true;
            ShowHeadTrackStatus(message);
        }
    }

    private Controls ApplyMpFlightAssist(in Controls pilot)
    {
        if (_scriptedNetInput)
        {
            return pilot;
        }

        Controls controls = _flightAssist.Apply(_localSim!, pilot, PhysicsDt, out bool handedBack);
        if (handedBack)
        {
            ShowHeadTrackStatus(FlightAssistController.AutopilotOffMessage());
        }

        _mpAssistedControls = controls;
        return controls;
    }
}
