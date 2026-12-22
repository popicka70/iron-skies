using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;

namespace IronSkies.Game;

/// <summary>
/// <c>--flight-assist-test</c> (spec 0069): parks on the runway, takes off with nobody on the
/// rudder pedals, then hands over to the level autopilot. Runs the real world, flat or globe.
/// </summary>
public partial class Main : Node3D
{
    private const int AssistParkTicks = 240 * 20;
    private const int AssistSettleTicks = 240 * 25;
    private const int AssistHoldTicks = 240 * 90;

    private bool _flightAssistTest;
    private int _assistTick;
    private int _assistEngageTick = -1;
    private Vec3 _assistStart;
    private Vec3 _assistRollDirection;
    private double _assistParkDriftM;
    private double _assistMaxOffsetM;
    private double _assistMaxAltitudeErrorM;
    private double _assistMaxHeadingErrorRad;
    private double _assistHeadingRad;

    private Controls StepFlightAssistTest()
    {
        GameSettings.RudderAssistEnabled = true;
        Vec3 position = _sim.State.Position;
        Vec3 forward = _sim.State.Orientation.Rotate(Vec3.UnitX);
        Vec3 right = _sim.State.Orientation.Rotate(Vec3.UnitY);
        double heading = DeterministicMath.Atan2(forward.X, forward.Y);
        int tick = _assistTick++;
        if (tick < 240 * 5)
        {
            // Let the undercarriage settle before measuring any creep.
            _assistStart = position;
            _assistRollDirection = new Vec3(forward.X, forward.Y, 0.0).NormalizedOrZero();
        }

        Vec3 moved = position - _assistStart;
        double along = moved.X * _assistRollDirection.X + moved.Y * _assistRollDirection.Y;
        double across = moved.X * _assistRollDirection.Y - moved.Y * _assistRollDirection.X;
        if (tick < AssistParkTicks)
        {
            _assistParkDriftM = along;
            return new Controls(Throttle: 0.0, GearDown: 1.0, Mixture: 0.9, Radiator: 0.6);
        }

        double agl = _globeFlight?.HeightAboveGround ?? (position.Z - _ground.HeightAt(position.X, position.Y));
        if (_sim.Telemetry.OnGround)
        {
            _assistMaxOffsetM = DeterministicMath.Max(_assistMaxOffsetM, DeterministicMath.Abs(across));
        }

        Vec3 omega = _sim.State.AngularVelocityBody;
        double elevator = _sim.Telemetry.SpeedMs < 30.0
            ? 0.0
            : DeterministicMath.Clamp((0.14 - forward.Z) * 3.0 - omega.Y, -1.0, 1.0);
        double aileron = DeterministicMath.Clamp(right.Z * 2.0 - omega.X * 0.5, -1.0, 1.0);
        var climb = new Controls(
            Elevator: elevator, Aileron: aileron, Throttle: 1.0, Mixture: 0.9, Radiator: 0.6,
            GearDown: agl > 20.0 ? 0.0 : 1.0, Flaps: agl > 60.0 ? 0.0 : 0.3);
        if (_assistEngageTick < 0)
        {
            if (agl > 400.0 && _flightAssist.EngageForTest(_sim, climb))
            {
                _assistEngageTick = tick;
            }
            else if (tick > 240 * 200 || _sim.Crashed)
            {
                FinishFlightAssistTest(reachedAutopilot: false);
            }

            return climb;
        }

        int held = tick - _assistEngageTick;
        if (held == AssistSettleTicks)
        {
            _assistHeadingRad = heading;
        }
        else if (held > AssistSettleTicks)
        {
            double headingError = DeterministicMath.Abs(heading - _assistHeadingRad);
            headingError = DeterministicMath.Min(headingError, DeterministicMath.TwoPi - headingError);
            _assistMaxHeadingErrorRad = DeterministicMath.Max(_assistMaxHeadingErrorRad, headingError);
            _assistMaxAltitudeErrorM = DeterministicMath.Max(_assistMaxAltitudeErrorM,
                DeterministicMath.Abs(position.Z - _flightAssist.TargetAltitudeM));
        }

        if (held >= AssistHoldTicks || _sim.Crashed)
        {
            FinishFlightAssistTest(reachedAutopilot: _flightAssist.AutopilotEngaged);
        }

        return climb with { Elevator = 0.0, Aileron = 0.0, Throttle = 0.6 };
    }

    private void FinishFlightAssistTest(bool reachedAutopilot)
    {
        if (_quitAfterInit)
        {
            return;
        }

        double headingDeg = _assistMaxHeadingErrorRad / DeterministicMath.DegToRad;
        bool pass = reachedAutopilot && !_sim.Crashed
            && DeterministicMath.Abs(_assistParkDriftM) < 0.10 && _assistMaxOffsetM < 15.0
            && _assistMaxAltitudeErrorM < 5.0 && headingDeg < 2.0;
        GD.Print(System.FormattableString.Invariant(
            $"[flight-assist] {(pass ? "PASS" : "FAIL")} globe={_globe} parkDrift={_assistParkDriftM:F3}m runOffset={_assistMaxOffsetM:F1}m altError={_assistMaxAltitudeErrorM:F1}m headingError={headingDeg:F2}deg autopilot={reachedAutopilot} crashed={_sim.Crashed}"));
        _quitAfterInit = true;
        GetTree().Quit(pass ? 0 : 1);
    }
}
