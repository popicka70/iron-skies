using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Control;

/// <summary>
/// Deterministic take-off pilot for validation runs. It holds the runway heading and
/// wings level, progressively advances the throttle, raises a tailwheel, rotates at
/// the configured speed, and then holds the published take-off attitude.
/// </summary>
public sealed class TakeoffPilot
{
    private const double TailUpSpeedFraction = 0.80;
    private const double RotationTargetRad = 0.20;
    private readonly AircraftDefinition _definition;
    private readonly bool _tricycle;
    private readonly double _groundPitchTargetRad;
    private double _elapsedSeconds;
    private double _initialAltitudeM;
    private double _groundPitchRad;
    private double _targetHeadingRad;
    private double _bankIntegral;
    private double _headingIntegral;
    private bool _initialized;
    private bool _groundPitchCaptured;

    public TakeoffPilot(AircraftDefinition definition)
    {
        _definition = definition;
        _tricycle = TryGetTricycleGeometry(
            definition, out GearLeg nose, out double mainX, out double mainZ);
        _groundPitchTargetRad = _tricycle
            ? DeterministicMath.Atan2(
                nose.ContactBody.Z - mainZ, nose.ContactBody.X - mainX)
            : 0.0;
    }

    public double MaximumBankRad { get; private set; }
    public double MaximumHeadingErrorRad { get; private set; }
    public double RotateSpeedMs => _definition.Takeoff.RotateSpeedMs;

    public Controls Compute(
        AircraftState state, FlightTelemetry telemetry, double dt)
    {
        Vec3 forward = state.Orientation.Rotate(Vec3.UnitX);
        Vec3 right = state.Orientation.Rotate(Vec3.UnitY);
        Vec3 up = -state.Orientation.Rotate(Vec3.UnitZ);
        double heading = DeterministicMath.Atan2(forward.X, forward.Y);
        double pitch = DeterministicMath.Atan2(
            forward.Z,
            DeterministicMath.Sqrt(forward.X * forward.X + forward.Y * forward.Y));
        Vec3 horizonUp =
            (Vec3.UnitZ - forward * forward.Z).NormalizedOrZero();
        double bank = horizonUp.LengthSquared > 0.5
            ? DeterministicMath.Atan2(right.Dot(horizonUp), up.Dot(horizonUp))
            : 0.0;

        if (!_initialized)
        {
            _targetHeadingRad = heading;
            _initialAltitudeM = state.Position.Z;
            _groundPitchRad = pitch;
            _initialized = true;
        }

        _elapsedSeconds += dt;
        if (telemetry.OnGround && _elapsedSeconds < 2.0)
        {
            double alpha = DeterministicMath.Clamp(dt * 6.0, 0.0, 1.0);
            _groundPitchRad += (pitch - _groundPitchRad) * alpha;
            _groundPitchCaptured = true;
        }
        else if (!_groundPitchCaptured)
        {
            _groundPitchRad = pitch;
            _groundPitchCaptured = true;
        }

        double headingError = NormalizeAngle(_targetHeadingRad - heading);
        MaximumBankRad = DeterministicMath.Max(
            MaximumBankRad, DeterministicMath.Abs(bank));
        MaximumHeadingErrorRad = DeterministicMath.Max(
            MaximumHeadingErrorRad, DeterministicMath.Abs(headingError));

        double throttleProgress = DeterministicMath.Clamp(
            _elapsedSeconds / _definition.Takeoff.ThrottleRampSeconds, 0.0, 1.0);
        double throttle = 0.50 + 0.50 * throttleProgress;

        if (!telemetry.OnGround || telemetry.SpeedMs >= 15.0)
        {
            _bankIntegral = DeterministicMath.Clamp(
                _bankIntegral + bank * dt, -0.35, 0.35);
        }
        if (!telemetry.OnGround || telemetry.SpeedMs >= 18.0)
        {
            _headingIntegral = DeterministicMath.Clamp(
                _headingIntegral + headingError * dt, -0.50, 0.50);
        }

        double rudderLimit = telemetry.OnGround
            ? DeterministicMath.Clamp(0.25 + 0.70 * (telemetry.SpeedMs - 8.0) / 18.0, 0.25, 0.95)
            : 1.0;
        double aileron = DeterministicMath.Clamp(
            bank * 7.5 + _bankIntegral * 2.8 - state.AngularVelocityBody.X * 2.0,
            -1.0, 1.0);
        // Proactive taildragger heading PID with strong yaw-rate damping across crest skips
        // so slip stays inside the 7-degree tire linear cornering regime.
        double headingGain = telemetry.OnGround ? 5.2 : 4.2;
        double rudder = DeterministicMath.Clamp(
            headingError * headingGain + _headingIntegral * 2.0
                - state.AngularVelocityBody.Z * 3.6,
            -rudderLimit, rudderLimit);
        double pitchRate = state.AngularVelocityBody.Y;
        double speed = telemetry.SpeedMs;
        double rotateSpeed = _definition.Takeoff.RotateSpeedMs;
        bool rotate = speed >= rotateSpeed;
        double targetPitch = _groundPitchRad;
        double elevator;

        if (rotate)
        {
            bool clearOfRunway = state.Position.Z > _initialAltitudeM + 0.5;
            if (!_tricycle && !clearOfRunway)
            {
                double targetRotatePitch = DeterministicMath.Max(_groundPitchRad, 0.14);
                double rateCmd = DeterministicMath.Clamp((targetRotatePitch - pitch) * 2.5, 0.0, 0.12);
                elevator = DeterministicMath.Clamp(
                    0.22 + (rateCmd - pitchRate) * 6.0, 0.18, 0.95);
            }
            else
            {
                double pitchTarget = _definition.Takeoff.PitchTargetRad
                    ?? (_tricycle ? _groundPitchTargetRad + 8.0 * DeterministicMath.DegToRad
                        : RotationTargetRad);
                double progress = DeterministicMath.Clamp(
                    (speed - rotateSpeed) / 1.0, 0.0, 1.0);
                targetPitch = _groundPitchRad
                    + (pitchTarget - _groundPitchRad) * progress;
                if (_tricycle && _definition.Takeoff.DirectRotation)
                {
                    // Track pitch directly so the pull persists while the mains
                    // still carry weight, rather than fading at the rate limit.
                    elevator = DeterministicMath.Clamp(
                        (targetPitch - pitch) * 12.0 - pitchRate * 3.0, -1.0, 1.0);
                }
                else
                {
                    double targetPitchRate = DeterministicMath.Clamp(
                        (targetPitch - pitch) * 2.0, -0.12, 0.12);
                    targetPitchRate = DeterministicMath.Clamp(
                        targetPitchRate, -0.12,
                        DeterministicMath.Max(0.0, (targetPitch - pitch) * 2.0));
                    double rateGain = _tricycle && telemetry.OnGround ? 12.0 : 8.0;
                    elevator = DeterministicMath.Clamp(
                        (targetPitchRate - pitchRate) * rateGain, -1.0, 1.0);
                }
            }
        }
        else if (!telemetry.OnGround)
        {
            double airPitchTarget = DeterministicMath.Max(0.08, _groundPitchRad - 0.03);
            elevator = DeterministicMath.Clamp(
                (airPitchTarget - pitch) * 4.0 - pitchRate * 0.8, -1.0, 1.0);
        }
        else
        {
            if (!_tricycle && speed >= rotateSpeed * TailUpSpeedFraction)
            {
                double progress = DeterministicMath.Clamp(
                    (speed - rotateSpeed * TailUpSpeedFraction)
                    / (rotateSpeed * (1.0 - TailUpSpeedFraction)),
                    0.0, 1.0);
                targetPitch = _groundPitchRad
                    - 0.005 * progress;
            }
            else if (_elapsedSeconds < 2.0)
            {
                targetPitch = _groundPitchRad;
            }
            else
            {
                targetPitch = _groundPitchRad + 0.025;
            }

            elevator = DeterministicMath.Clamp(
                (targetPitch - pitch) * 8.0 - pitchRate * 1.5, -1.0, 0.0);
        }

        return new Controls(
            Elevator: elevator,
            Aileron: aileron,
            Rudder: rudder,
            Throttle: throttle,
            Flaps: _definition.Takeoff.Flaps,
            GearDown: 1.0,
            Radiator: 0.5,
            Mixture: 0.9,
            TailwheelLock: !_tricycle && telemetry.OnGround);
    }

    private static bool TryGetTricycleGeometry(
        AircraftDefinition definition,
        out GearLeg nose,
        out double mainX,
        out double mainZ)
    {
        double sumMainX = 0.0;
        double sumMainZ = 0.0;
        int mainCount = 0;
        foreach (GearLeg leg in definition.GearLegs)
        {
            if (leg.Braked)
            {
                sumMainX += leg.ContactBody.X;
                sumMainZ += leg.ContactBody.Z;
                mainCount++;
            }
        }

        mainX = mainCount > 0 ? sumMainX / mainCount : 0.0;
        mainZ = mainCount > 0 ? sumMainZ / mainCount : 0.0;
        nose = null!;
        foreach (GearLeg leg in definition.GearLegs)
        {
            if (leg.Steerable
                && !leg.Braked
                && leg.ContactBody.X > mainX
                && (nose is null || leg.ContactBody.X > nose.ContactBody.X))
            {
                nose = leg;
            }
        }

        return nose is not null;
    }

    private static double NormalizeAngle(double angle)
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
}
