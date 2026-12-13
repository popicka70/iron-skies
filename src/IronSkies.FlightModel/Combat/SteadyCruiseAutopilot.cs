using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Combat;

/// <summary>
/// Slew-rate-limited, trim-preserving wings-level cruise autopilot for scripted captures.
/// Holds the spawn heading and altitude gently (including low-altitude passes below 300 m)
/// without abrupt stick deflections or throttle overrides. Deterministic and zero-allocation.
/// </summary>
public sealed class SteadyCruiseAutopilot
{
    private const double MaxStickRatePerSec = 0.30;

    private double _elevator;
    private double _aileron;
    private double _rudder;
    private double _elevIntegral;
    private double _ailIntegral;
    private double _latchedThrottle = -1.0;

    /// <summary>
    /// Clears integrated trim biases, control states, and latched cruise throttle for a new flight.
    /// </summary>
    public void Reset()
    {
        _elevator = 0.0;
        _aileron = 0.0;
        _rudder = 0.0;
        _elevIntegral = 0.0;
        _ailIntegral = 0.0;
        _latchedThrottle = -1.0;
    }

    /// <summary>
    /// Computes rate-limited level-cruise controls toward <paramref name="waypoint"/> while holding
    /// the auto-trimmed <paramref name="trimmedThrottle"/>.
    /// </summary>
    public Controls Compute(AircraftState self, Vec3 waypoint, double trimmedThrottle, double dt)
    {
        if (_latchedThrottle < 0.0)
        {
            _latchedThrottle = DeterministicMath.Clamp(trimmedThrottle, 0.25, 0.90);
        }

        Vec3 forward = self.Orientation.Rotate(Vec3.UnitX);
        Vec3 right = self.Orientation.Rotate(Vec3.UnitY);
        Vec3 up = -self.Orientation.Rotate(Vec3.UnitZ);

        double heading = DeterministicMath.Atan2(forward.X, forward.Y);
        double pitch = DeterministicMath.Atan2(forward.Z, DeterministicMath.Sqrt(
            forward.X * forward.X + forward.Y * forward.Y));
        double horizSpeed = DeterministicMath.Sqrt(
            self.VelocityEnu.X * self.VelocityEnu.X + self.VelocityEnu.Y * self.VelocityEnu.Y);
        double gamma = horizSpeed > 15.0
            ? DeterministicMath.Atan2(self.VelocityEnu.Z, horizSpeed)
            : pitch;
        double bank = DeterministicMath.Atan2(-right.Z, up.Z);

        Vec3 toWaypoint = waypoint - self.Position;
        double desiredHeading = DeterministicMath.Atan2(toWaypoint.X, toWaypoint.Y);
        double headingError = NormalizeAngle(desiredHeading - heading);
        double altitudeError = toWaypoint.Z;

        double desiredGamma = DeterministicMath.Clamp(altitudeError * 0.0050, -0.05, 0.05);
        double desiredBank = DeterministicMath.Clamp(headingError * 0.55, -0.12, 0.12);

        double gammaErr = desiredGamma - gamma;
        _elevIntegral = DeterministicMath.Clamp(_elevIntegral + gammaErr * 0.15 * dt, -0.10, 0.10);
        double targetElev = DeterministicMath.Clamp(
            gammaErr * 1.10 - self.AngularVelocityBody.Y * 0.60 + _elevIntegral,
            -0.20,
            0.20);

        double bankErr = desiredBank - bank;
        _ailIntegral = DeterministicMath.Clamp(_ailIntegral + bankErr * 0.06 * dt, -0.08, 0.08);
        double targetAil = DeterministicMath.Clamp(
            bankErr * 0.50 - self.AngularVelocityBody.X * 0.35 + _ailIntegral,
            -0.18,
            0.18);

        double targetRud = DeterministicMath.Clamp(
            headingError * 0.06 - self.AngularVelocityBody.Z * 0.25,
            -0.12,
            0.12);

        double maxStep = MaxStickRatePerSec * (dt > 0.0 ? dt : 0.0);
        _elevator = SlewToward(_elevator, targetElev, maxStep);
        _aileron = SlewToward(_aileron, targetAil, maxStep);
        _rudder = SlewToward(_rudder, targetRud, maxStep);

        return new Controls(
            Elevator: _elevator,
            Aileron: _aileron,
            Rudder: _rudder,
            Throttle: _latchedThrottle,
            Flaps: 0.0,
            GearDown: 0.0,
            Radiator: 0.5,
            Mixture: 0.9,
            Fire: false);
    }

    private static double SlewToward(double current, double target, double maxStep)
    {
        double delta = target - current;
        if (delta > maxStep)
        {
            return current + maxStep;
        }
        if (delta < -maxStep)
        {
            return current - maxStep;
        }
        return target;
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
