using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Ai;

/// <summary>
/// Station-keeping autopilot for a formation slot. All corrections are pilot controls;
/// aircraft state is never reassigned.
/// </summary>
public sealed class FormationSlotPilot
{
    private const double GravityMs2 = 9.80665;

    private readonly double _bankLimitRad;
    private double _throttleIntegral;

    public FormationSlotPilot(double bankLimitRad = 25.0 * DeterministicMath.DegToRad)
    {
        if (!double.IsFinite(bankLimitRad)
            || bankLimitRad <= 0.0
            || bankLimitRad > 30.0 * DeterministicMath.DegToRad)
        {
            throw new ArgumentOutOfRangeException(
                nameof(bankLimitRad), "Slot bank limit must be in (0, 30] degrees.");
        }

        _bankLimitRad = bankLimitRad;
    }

    public Vec3 DesiredPosition { get; private set; }
    public double StationErrorMeters { get; private set; }
    public double DesiredBankRad { get; private set; }
    public double DesiredPitchRad { get; private set; }
    public double DesiredAirspeedMs { get; private set; }
    public double DesiredThrottle { get; private set; }

    /// <summary>
    /// Computes controls toward <paramref name="slot"/> relative to the leader.
    /// </summary>
    public Controls Compute(
        AircraftState self,
        AircraftState leader,
        FormationSlot slot,
        double leaderThrottle,
        double leaderBankRad,
        double dt)
    {
        if (dt <= 0.0 || !double.IsFinite(dt))
        {
            throw new ArgumentOutOfRangeException(nameof(dt), "Tick duration must be positive.");
        }

        Vec3 leaderForward = leader.Orientation.Rotate(Vec3.UnitX);
        Vec3 leaderRight = leader.Orientation.Rotate(Vec3.UnitY);
        Vec3 leaderDown = leader.Orientation.Rotate(Vec3.UnitZ);
        DesiredPosition = leader.Position
            + leaderRight * slot.RightMeters
            - leaderForward * slot.BackMeters
            + leaderDown * slot.DownMeters;

        Vec3 error = DesiredPosition - self.Position;
        StationErrorMeters = error.Length;
        Vec3 forward = self.Orientation.Rotate(Vec3.UnitX);
        Vec3 right = self.Orientation.Rotate(Vec3.UnitY);
        Vec3 up = -self.Orientation.Rotate(Vec3.UnitZ);
        double heading = DeterministicMath.Atan2(forward.X, forward.Y);
        double pitch = DeterministicMath.Atan2(
            forward.Z,
            DeterministicMath.Sqrt(forward.X * forward.X + forward.Y * forward.Y));
        double bank = DeterministicMath.Atan2(-right.Z, up.Z);

        double desiredVelocityX = leader.VelocityEnu.X + error.X * 0.15;
        double desiredVelocityY = leader.VelocityEnu.Y + error.Y * 0.15;
        double desiredHeading = DeterministicMath.Atan2(desiredVelocityX, desiredVelocityY);
        double headingError = NormalizeAngle(desiredHeading - heading);
        DesiredBankRad = DeterministicMath.Clamp(
            leaderBankRad + headingError * 1.15,
            -_bankLimitRad,
            _bankLimitRad);

        double leaderSpeed = leader.VelocityEnu.Length;
        double selfSpeed = self.VelocityEnu.Length;
        double cosLeaderBank = DeterministicMath.Cos(leaderBankRad);
        double turnRate = DeterministicMath.Abs(cosLeaderBank) > 1e-6
            ? GravityMs2 * DeterministicMath.Sin(leaderBankRad)
                / (DeterministicMath.Max(leaderSpeed, 20.0) * cosLeaderBank)
            : 0.0;
        double forwardError = error.Dot(forward);
        DesiredAirspeedMs = DeterministicMath.Clamp(
            leaderSpeed - turnRate * slot.RightMeters + forwardError * 0.12,
            35.0,
            leaderSpeed * 1.25);
        double speedError = DesiredAirspeedMs - selfSpeed;
        _throttleIntegral = DeterministicMath.Clamp(
            _throttleIntegral + (speedError + forwardError * 0.04) * dt,
            -80.0,
            160.0);
        DesiredThrottle = DeterministicMath.Clamp(
            leaderThrottle
                + speedError * 0.012
                + forwardError * 0.0015
                + _throttleIntegral * 0.0008,
            0.05,
            1.0);

        double downError = error.Dot(-up);
        double desiredVerticalSpeed = DeterministicMath.Clamp(
            downError * -0.10,
            -8.0,
            8.0);
        DesiredPitchRad = DeterministicMath.Clamp(
            DeterministicMath.Atan2(
                desiredVerticalSpeed,
                DeterministicMath.Max(selfSpeed, 20.0)),
            -0.20,
            0.20);

        if (self.Position.Z < 300.0)
        {
            DesiredPitchRad = 0.30;
            DesiredBankRad *= 0.5;
            DesiredThrottle = 1.0;
        }

        double aileron = DeterministicMath.Clamp(
            (DesiredBankRad - bank) * 2.7 - self.AngularVelocityBody.X * 0.70,
            -1.0,
            1.0);
        double elevator = DeterministicMath.Clamp(
            (DesiredPitchRad - pitch) * 3.0 - self.AngularVelocityBody.Y * 0.60,
            -1.0,
            1.0);
        double rudder = DeterministicMath.Clamp(
            headingError * 0.10 - self.AngularVelocityBody.Z * 0.35,
            -0.45,
            0.45);

        return new Controls(
            Elevator: elevator,
            Aileron: aileron,
            Rudder: rudder,
            Throttle: DesiredThrottle,
            Flaps: 0.0,
            GearDown: 0.0,
            Radiator: 0.5,
            Mixture: 0.9,
            Fire: false);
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
