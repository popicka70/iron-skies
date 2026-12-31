using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Control;

/// <summary>How the straight-and-level autopilot was engaged (ADR-0046 / Spec 0095).</summary>
public enum AutopilotOrigin : byte
{
    None = 0,
    ManualF6 = 1,
    AutoCrewHandoff = 2,
}

/// <summary>
/// Optional player aids (spec 0069): automatic rudder and a straight-and-level autopilot.
/// Both only move the normal <see cref="Controls"/>, so the aircraft keeps its own limits, and
/// both give way to the pilot. Deterministic; <see cref="Apply"/> allocates nothing.
/// </summary>
public sealed class FlightAssist
{
    /// <summary>Extra stick beyond the engagement position that hands control back to the pilot.</summary>
    public const double BreakoutThreshold = 0.20;

    private const double RudderOverrideStart = 0.05;
    private const double RudderOverrideFull = 0.25;
    private const double RollStartThrottle = 0.25;
    private const double RollLatchSpeedMs = 6.0;
    private const double MaxCrossTrackHeadingRad = 0.06;
    private const double RudderRatePerSec = 5.0;
    private const double StickRatePerSec = 2.5;
    private const double ReferenceQbarPa = 6_000.0;
    private const double MaxLevelClimbMs = 6.0;
    private const double MaxLevelBankRad = 0.35;
    private const double WingsLevelRad = 0.07;
    private const double MinAirspeedMs = 20.0;
    private const double MinAirRudderSpeedMs = 10.0;

    private double _rudder;
    private double _rudderIntegral;
    private bool _wasOnGround;
    private bool _rollLatched;
    private double _rollHeadingRad;
    private Vec3 _rollOrigin;

    private double _elevator;
    private double _aileron;
    private double _elevatorIntegral;
    private double _aileronIntegral;
    private double _stickElevatorRef;
    private double _stickAileronRef;
    private bool _altitudeCaptured;
    private bool _headingCaptured;

    public bool RudderAssistEnabled { get; set; }
    public bool AutopilotEngaged { get; private set; }
    public AutopilotOrigin AutopilotOrigin { get; private set; }
    public bool DisengagedByPilot { get; private set; }
    public double TargetAltitudeM { get; private set; }
    public double TargetHeadingRad { get; private set; }

    /// <summary>Forgets every latched path and engagement (new flight). Keeps the rudder option.</summary>
    public void Reset()
    {
        AutopilotEngaged = false;
        AutopilotOrigin = Control.AutopilotOrigin.None;
        DisengagedByPilot = false;
        _rudder = 0.0;
        _rudderIntegral = 0.0;
        _wasOnGround = false;
        _rollLatched = false;
    }

    /// <summary>Engages straight-and-level hold (manual F6 origin). Refused on the ground or below flying speed.</summary>
    public bool EngageAutopilot(AircraftState state, in FlightTelemetry telemetry, in Controls pilot) =>
        EngageAutopilot(state, in telemetry, in pilot, Control.AutopilotOrigin.ManualF6);

    /// <summary>
    /// Engages straight-and-level hold with an explicit <see cref="Control.AutopilotOrigin"/>
    /// (Spec 0069 / ADR-0046). Refused on the ground or below flying speed.
    /// </summary>
    public bool EngageAutopilot(
        AircraftState state,
        in FlightTelemetry telemetry,
        in Controls pilot,
        AutopilotOrigin origin)
    {
        if (telemetry.OnGround || telemetry.SpeedMs < MinAirspeedMs)
        {
            return false;
        }

        AutopilotEngaged = true;
        AutopilotOrigin = origin == Control.AutopilotOrigin.None
            ? Control.AutopilotOrigin.ManualF6
            : origin;
        DisengagedByPilot = false;
        _altitudeCaptured = false;
        _headingCaptured = false;
        TargetAltitudeM = state.Position.Z;
        TargetHeadingRad = Attitude.From(state).Heading;
        // Start from the pilot's stick so the hand-over does not jerk the aircraft.
        _elevator = _elevatorIntegral = pilot.Elevator;
        _aileron = _aileronIntegral = pilot.Aileron;
        _stickElevatorRef = DeterministicMath.Abs(pilot.Elevator);
        _stickAileronRef = DeterministicMath.Abs(pilot.Aileron);
        return true;
    }

    /// <summary>
    /// Engages straight-and-level autopilot on leaving the pilot seat if not already engaged
    /// (preserving an existing <see cref="Control.AutopilotOrigin.ManualF6"/> or ongoing
    /// <see cref="Control.AutopilotOrigin.AutoCrewHandoff"/> across station-to-station switches).
    /// Returns true only when this call newly engaged autopilot.
    /// </summary>
    public bool EngageCrewHandoff(AircraftState state, in FlightTelemetry telemetry, in Controls pilot)
    {
        if (AutopilotEngaged)
        {
            return false;
        }

        return EngageAutopilot(state, in telemetry, in pilot, Control.AutopilotOrigin.AutoCrewHandoff);
    }

    /// <summary>
    /// Re-latches the stick breakout baseline to the pilot's current stick deflection (e.g. on
    /// returning to the pilot seat after an off-center stick moved while away). Zero allocations.
    /// </summary>
    public void SyncStickReference(in Controls pilot)
    {
        _stickElevatorRef = DeterministicMath.Abs(pilot.Elevator);
        _stickAileronRef = DeterministicMath.Abs(pilot.Aileron);
    }

    public void DisengageAutopilot()
    {
        AutopilotEngaged = false;
        AutopilotOrigin = Control.AutopilotOrigin.None;
    }

    /// <summary>Returns the pilot's controls with the active aids applied. Call once per fixed tick.</summary>
    public Controls Apply(AircraftState state, in FlightTelemetry telemetry, in Controls pilot, double dt) =>
        Apply(state, in telemetry, in pilot, dt, suppressStickBreakout: false);

    /// <summary>
    /// Returns the pilot's controls with the active aids applied. Pass
    /// <paramref name="suppressStickBreakout"/> = <see langword="true"/> while the player occupies
    /// a non-pilot crew station so off-center or noisy HOTAS axes cannot disengage straight-and-level
    /// autopilot behind the player's back (ADR-0046 Pillar 2). Allocates nothing.
    /// </summary>
    public Controls Apply(
        AircraftState state,
        in FlightTelemetry telemetry,
        in Controls pilot,
        double dt,
        bool suppressStickBreakout)
    {
        DisengagedByPilot = false;
        Attitude attitude = Attitude.From(state);
        Controls controls = pilot;

        if (AutopilotEngaged)
        {
            if (!suppressStickBreakout && PilotTakesOver(pilot))
            {
                AutopilotEngaged = false;
                AutopilotOrigin = Control.AutopilotOrigin.None;
                DisengagedByPilot = true;
            }
            else if (telemetry.OnGround)
            {
                AutopilotEngaged = false;
                AutopilotOrigin = Control.AutopilotOrigin.None;
            }
            else
            {
                controls = HoldLevel(state, telemetry, controls, attitude, dt);
            }
        }

        if (RudderAssistEnabled || AutopilotEngaged)
        {
            Controls rudderSource = suppressStickBreakout && AutopilotEngaged
                ? pilot with { Rudder = 0.0 }
                : pilot;
            controls = controls with { Rudder = StepRudder(state, telemetry, rudderSource, attitude, dt) };
        }
        else
        {
            _rudder = pilot.Rudder;
            _rudderIntegral = 0.0;
            _rollLatched = false;
        }

        _wasOnGround = telemetry.OnGround;
        return controls;
    }

    private bool PilotTakesOver(in Controls pilot)
    {
        double elevator = DeterministicMath.Abs(pilot.Elevator);
        double aileron = DeterministicMath.Abs(pilot.Aileron);
        // The reference follows the stick back to centre, so releasing it never counts as input.
        _stickElevatorRef = DeterministicMath.Min(_stickElevatorRef, elevator);
        _stickAileronRef = DeterministicMath.Min(_stickAileronRef, aileron);
        return elevator > _stickElevatorRef + BreakoutThreshold
            || aileron > _stickAileronRef + BreakoutThreshold;
    }

    private Controls HoldLevel(
        AircraftState state, in FlightTelemetry telemetry, in Controls pilot, in Attitude attitude, double dt)
    {
        double speed = DeterministicMath.Max(telemetry.SpeedMs, MinAirspeedMs);
        double gain = DeterministicMath.Clamp(
            ReferenceQbarPa / DeterministicMath.Max(telemetry.DynamicPressurePa, 1.0), 0.15, 2.5);
        Vec3 omega = state.AngularVelocityBody;
        double climb = state.VelocityEnu.Z;

        // Roll the wings level first and keep the heading reached there.
        if (!_headingCaptured)
        {
            TargetHeadingRad = attitude.Heading;
            _headingCaptured = DeterministicMath.Abs(attitude.Bank) < WingsLevelRad
                && DeterministicMath.Abs(omega.X) < 0.10;
        }

        double headingError = WrapAngle(TargetHeadingRad - attitude.Heading);
        double bankTarget = DeterministicMath.Clamp(headingError * 1.0, -MaxLevelBankRad, MaxLevelBankRad);
        double rollRateTarget = DeterministicMath.Clamp((bankTarget - attitude.Bank) * 1.2, -0.35, 0.35);
        double rollError = rollRateTarget - omega.X;
        _aileronIntegral = DeterministicMath.Clamp(
            _aileronIntegral + rollError * 0.6 * gain * dt, -0.8, 0.8);
        double aileron = rollError * 0.55 * gain + _aileronIntegral;

        // Level off first and keep the altitude reached there.
        if (!_altitudeCaptured)
        {
            TargetAltitudeM = state.Position.Z;
            _altitudeCaptured = DeterministicMath.Abs(climb) < 1.5;
        }

        double climbTarget = DeterministicMath.Clamp(
            (TargetAltitudeM - state.Position.Z) * 0.20, -MaxLevelClimbMs, MaxLevelClimbMs);
        double pathError = DeterministicMath.Clamp((climbTarget - climb) / speed, -0.20, 0.20);
        double pitchRateTarget = DeterministicMath.Clamp(pathError * 0.9, -0.10, 0.10);
        double turnRate = Isa.Gravity * DeterministicMath.Sin(attitude.Bank)
            * DeterministicMath.Sin(attitude.Bank) / speed;
        double pitchError = pitchRateTarget + turnRate - omega.Y;
        // Never pull towards the stall: out of energy, the autopilot lets the aircraft sink.
        bool nearStall = telemetry.AlphaRad > 0.19;
        if (nearStall)
        {
            pitchError = DeterministicMath.Min(pitchError, (0.19 - telemetry.AlphaRad) * 2.0);
        }

        _elevatorIntegral = DeterministicMath.Clamp(
            _elevatorIntegral + pitchError * 2.2 * gain * dt, -0.9, 0.9);
        double elevator = pitchError * 1.6 * gain + _elevatorIntegral;

        double step = StickRatePerSec * dt;
        _aileron = MoveToward(_aileron, DeterministicMath.Clamp(aileron, -1.0, 1.0), step);
        _elevator = MoveToward(_elevator, DeterministicMath.Clamp(elevator, -1.0, 1.0), step);
        return pilot with { Elevator = _elevator, Aileron = _aileron };
    }

    private double StepRudder(
        AircraftState state, in FlightTelemetry telemetry, in Controls pilot, in Attitude attitude, double dt)
    {
        double pilotRudder = DeterministicMath.Abs(pilot.Rudder);
        double share = 1.0 - DeterministicMath.Clamp(
            (pilotRudder - RudderOverrideStart) / (RudderOverrideFull - RudderOverrideStart), 0.0, 1.0);
        if (telemetry.OnGround != _wasOnGround)
        {
            _rudderIntegral = _rudder;
            _rollLatched = false;
        }

        double command = telemetry.OnGround
            ? GroundRudder(state, telemetry, pilot, attitude, share, dt)
            : AirRudder(state, telemetry, attitude, share, dt);
        double target = DeterministicMath.Clamp(pilot.Rudder + command * share, -1.0, 1.0);
        _rudder = MoveToward(_rudder, target, RudderRatePerSec * dt);
        return _rudder;
    }

    /// <summary>Keeps the runway line: heading, slow drift back to the line, strong yaw damping.</summary>
    private double GroundRudder(
        AircraftState state, in FlightTelemetry telemetry, in Controls pilot, in Attitude attitude,
        double share, double dt)
    {
        Vec3 velocity = state.VelocityEnu;
        double speed = DeterministicMath.Sqrt(velocity.X * velocity.X + velocity.Y * velocity.Y);
        bool rolling = speed > RollLatchSpeedMs || (pilot.Throttle > RollStartThrottle && speed > 0.5);
        if (!rolling || share < 1.0)
        {
            // Taxiing or steering by hand: follow the pilot, latch again when they let go.
            _rollLatched = false;
            _rudderIntegral = 0.0;
            return 0.0;
        }

        if (!_rollLatched)
        {
            _rollLatched = true;
            // At speed the ground track is the runway line; a crabbed touchdown heading is not.
            _rollHeadingRad = speed > 15.0 ? DeterministicMath.Atan2(velocity.X, velocity.Y) : attitude.Heading;
            _rollOrigin = state.Position;
        }

        double east = state.Position.X - _rollOrigin.X;
        double north = state.Position.Y - _rollOrigin.Y;
        double crossTrack = east * DeterministicMath.Cos(_rollHeadingRad) - north * DeterministicMath.Sin(_rollHeadingRad);
        double correction = DeterministicMath.Clamp(-crossTrack * 0.012, -MaxCrossTrackHeadingRad, MaxCrossTrackHeadingRad);
        double error = WrapAngle(_rollHeadingRad + correction - attitude.Heading);
        double limit = DeterministicMath.Clamp(0.25 + 0.70 * (speed - 8.0) / 18.0, 0.25, 0.95);
        _rudderIntegral = DeterministicMath.Clamp(_rudderIntegral + error * 2.0 * dt, -limit, limit);
        return DeterministicMath.Clamp(
            error * 5.2 + _rudderIntegral - state.AngularVelocityBody.Z * 3.6, -limit, limit);
    }

    /// <summary>Centres the ball: nulls sideslip and damps yaw about the coordinated turn rate.</summary>
    private double AirRudder(
        AircraftState state, in FlightTelemetry telemetry, in Attitude attitude, double share, double dt)
    {
        if (telemetry.SpeedMs < MinAirRudderSpeedMs)
        {
            _rudderIntegral = 0.0;
            return 0.0;
        }

        double gain = DeterministicMath.Clamp(
            ReferenceQbarPa / DeterministicMath.Max(telemetry.DynamicPressurePa, 1.0), 0.35, 1.8);
        double coordinatedYawRate = Isa.Gravity * DeterministicMath.Sin(attitude.Bank)
            * DeterministicMath.Cos(attitude.Pitch) / telemetry.SpeedMs;
        double yawError = coordinatedYawRate - state.AngularVelocityBody.Z;
        double slip = DeterministicMath.Clamp(telemetry.BetaRad, -0.35, 0.35);
        if (share >= 1.0)
        {
            _rudderIntegral = DeterministicMath.Clamp(_rudderIntegral + slip * 2.5 * gain * dt, -0.9, 0.9);
        }

        return DeterministicMath.Clamp(slip * 2.0 * gain + yawError * 0.7 * gain + _rudderIntegral, -1.0, 1.0);
    }

    private static double MoveToward(double current, double target, double step) =>
        current + DeterministicMath.Clamp(target - current, -step, step);

    private static double WrapAngle(double angle)
    {
        while (angle > DeterministicMath.Pi)
        {
            angle -= DeterministicMath.TwoPi;
        }

        while (angle < -DeterministicMath.Pi)
        {
            angle += DeterministicMath.TwoPi;
        }

        return angle;
    }

    private readonly record struct Attitude(double Heading, double Pitch, double Bank)
    {
        public static Attitude From(AircraftState state)
        {
            Vec3 forward = state.Orientation.Rotate(Vec3.UnitX);
            Vec3 right = state.Orientation.Rotate(Vec3.UnitY);
            Vec3 up = -state.Orientation.Rotate(Vec3.UnitZ);
            return new Attitude(
                DeterministicMath.Atan2(forward.X, forward.Y),
                DeterministicMath.Atan2(forward.Z, DeterministicMath.Sqrt(
                    forward.X * forward.X + forward.Y * forward.Y)),
                DeterministicMath.Atan2(-right.Z, up.Z));
        }
    }
}
