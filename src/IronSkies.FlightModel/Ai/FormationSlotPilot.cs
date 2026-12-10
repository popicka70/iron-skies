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
    private const double PitchBiasGain = 0.002;
    private const double MaxPitchBiasRad = 0.12;
    private double _pitchBias;

    private readonly double _bankLimitRad;
    private readonly double _aileronGain;
    private readonly IFlightNavigation? _navigation;
    private double _throttleIntegral;

    public FormationSlotPilot(
        double bankLimitRad = 30.0 * DeterministicMath.DegToRad,
        double aileronGain = 3.5,
        IFlightNavigation? navigation = null)
    {
        if (!double.IsFinite(bankLimitRad)
            || bankLimitRad <= 0.0
            || bankLimitRad > 45.0 * DeterministicMath.DegToRad)
        {
            throw new ArgumentOutOfRangeException(
                nameof(bankLimitRad), "Slot bank limit must be in (0, 45] degrees.");
        }

        if (!double.IsFinite(aileronGain)
            || aileronGain <= 0.0
            || aileronGain > 8.0)
        {
            throw new ArgumentOutOfRangeException(
                nameof(aileronGain), "Aileron gain must be in (0, 8].");
        }

        _bankLimitRad = bankLimitRad;
        _aileronGain = aileronGain;
        _navigation = navigation;
    }

    public Vec3 DesiredPosition { get; private set; }
    public double StationErrorMeters { get; private set; }
    public double DesiredBankRad { get; private set; }
    public double DesiredPitchRad { get; private set; }
    public double DesiredAirspeedMs { get; private set; }
    public double DesiredThrottle { get; private set; }

    /// <summary>Clears integral state when the assigned slot changes.</summary>
    public void Reset()
    {
        _throttleIntegral = 0.0;
    }

    /// <summary>
    /// Computes controls toward <paramref name="slot"/> relative to the leader.
    /// </summary>
    public Controls Compute(
        AircraftState self,
        AircraftState leader,
        FormationSlot slot,
        double leaderThrottle,
        double leaderBankRad,
        double dt,
        double stationCorrectionScale = 1.0)
    {
        if (dt <= 0.0 || !double.IsFinite(dt))
        {
            throw new ArgumentOutOfRangeException(nameof(dt), "Tick duration must be positive.");
        }

        Vec3 leaderForward = leader.Orientation.Rotate(Vec3.UnitX);
        Vec3 leaderRight = leader.Orientation.Rotate(Vec3.UnitY);
        Vec3 leaderDown = leader.Orientation.Rotate(Vec3.UnitZ);
        DesiredPosition = _navigation is null
            ? leader.Position + leaderRight * slot.RightMeters
                - leaderForward * slot.BackMeters + leaderDown * slot.DownMeters
            : _navigation.Offset(leader.Position, leaderRight * slot.RightMeters
                - leaderForward * slot.BackMeters + leaderDown * slot.DownMeters);

        double leaderSpeed = leader.VelocityEnu.Length;
        double cosLeaderBank = DeterministicMath.Cos(leaderBankRad);
        double turnRate = DeterministicMath.Abs(cosLeaderBank) > 1e-6
            ? GravityMs2 * DeterministicMath.Sin(leaderBankRad)
                / (DeterministicMath.Max(leaderSpeed, 20.0) * cosLeaderBank)
            : 0.0;
        Vec3 slotVelocity = leaderForward
                * (leaderSpeed - turnRate * slot.RightMeters)
            - leaderRight * (turnRate * slot.BackMeters);
        if (_navigation is not null)
            slotVelocity = _navigation.Transport(leader.Position, self.Position, slotVelocity);
        return ComputeTarget(
            self,
            DesiredPosition,
            slotVelocity,
            leaderSpeed - turnRate * slot.RightMeters,
            leaderThrottle,
            leaderBankRad,
            dt,
            stationCorrectionScale);
    }

    /// <summary>
    /// Computes controls toward a point sampled from the leader's historical track.
    /// </summary>
    public Controls ComputeTrack(
        AircraftState self,
        Vec3 desiredPosition,
        Vec3 desiredVelocity,
        double leaderThrottle,
        double dt,
        double stationCorrectionScale = 1.0)
    {
        if (dt <= 0.0 || !double.IsFinite(dt))
        {
            throw new ArgumentOutOfRangeException(nameof(dt), "Tick duration must be positive.");
        }

        if (!desiredPosition.IsFinite || !desiredVelocity.IsFinite)
        {
            throw new ArgumentException("Track target position and velocity must be finite.");
        }

        DesiredPosition = desiredPosition;
        double trackSpeed = DeterministicMath.Max(desiredVelocity.Length, 35.0);
        return ComputeTarget(
            self,
            desiredPosition,
            _navigation?.Transport(desiredPosition, self.Position, desiredVelocity) ?? desiredVelocity,
            trackSpeed,
            leaderThrottle,
            0.0,
            dt,
            stationCorrectionScale);
    }

    private Controls ComputeTarget(
        AircraftState self,
        Vec3 desiredPosition,
        Vec3 slotVelocity,
        double baseAirspeedMs,
        double leaderThrottle,
        double leaderBankRad,
        double dt,
        double stationCorrectionScale)
    {
        stationCorrectionScale = DeterministicMath.Clamp(
            stationCorrectionScale, 1.0, 2.0);
        Vec3 error = _navigation?.Displacement(self.Position, desiredPosition) ?? (desiredPosition - self.Position);
        StationErrorMeters = error.Length;
        Vec3 forward = self.Orientation.Rotate(Vec3.UnitX);
        Vec3 right = self.Orientation.Rotate(Vec3.UnitY);
        Vec3 up = -self.Orientation.Rotate(Vec3.UnitZ);
        double heading = DeterministicMath.Atan2(forward.X, forward.Y);
        double pitch = DeterministicMath.Atan2(
            forward.Z,
            DeterministicMath.Sqrt(forward.X * forward.X + forward.Y * forward.Y));
        double bank = DeterministicMath.Atan2(-right.Z, up.Z);
        double desiredVelocityX = slotVelocity.X
            + error.X * 0.65 * stationCorrectionScale
            + (slotVelocity.X - self.VelocityEnu.X) * 0.80;
        double desiredVelocityY = slotVelocity.Y
            + error.Y * 0.65 * stationCorrectionScale
            + (slotVelocity.Y - self.VelocityEnu.Y) * 0.80;
        double desiredHeading = DeterministicMath.Atan2(desiredVelocityX, desiredVelocityY);
        double headingError = NormalizeAngle(desiredHeading - heading);
        DesiredBankRad = DeterministicMath.Clamp(
            leaderBankRad + headingError * 2.50,
            -_bankLimitRad,
            _bankLimitRad);

        double selfSpeed = self.VelocityEnu.Length;
        double forwardError = error.Dot(forward);
        DesiredAirspeedMs = DeterministicMath.Clamp(
            baseAirspeedMs + forwardError * 0.65 * stationCorrectionScale,
            35.0,
            baseAirspeedMs * 1.25);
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
            downError * -0.30 * stationCorrectionScale,
            -8.0,
            8.0);
        // Fly the flight path, not the nose: level flight needs pitch = trim alpha, so a pure
        // pitch-attitude law leaves a steady height error. A slow, bounded vertical-speed
        // integrator supplies that bias (ADR-0018: under the old -omega x v integration the
        // flight path was coupled to the nose and hid the offset).
        _pitchBias = DeterministicMath.Clamp(
            _pitchBias + (desiredVerticalSpeed - self.VelocityEnu.Z) * PitchBiasGain * dt,
            -MaxPitchBiasRad,
            MaxPitchBiasRad);
        DesiredPitchRad = DeterministicMath.Clamp(
            DeterministicMath.Atan2(
                desiredVerticalSpeed,
                DeterministicMath.Max(selfSpeed, 20.0)),
            -0.20,
            0.20) + _pitchBias;

        if (self.Position.Z < 300.0)
        {
            DesiredPitchRad = 0.30;
            DesiredBankRad *= 0.5;
            DesiredThrottle = 1.0;
        }

        double aileron = DeterministicMath.Clamp(
            (DesiredBankRad - bank) * _aileronGain
                - self.AngularVelocityBody.X * 0.90,
            -1.0,
            1.0);
        double elevator = DeterministicMath.Clamp(
            (DesiredPitchRad - pitch) * 5.0 - self.AngularVelocityBody.Y * 0.80,
            -1.0,
            1.0);
        double rudder = DeterministicMath.Clamp(
            headingError * 0.10 - self.AngularVelocityBody.Z * 0.35,
            -0.45,
            0.45);
        double flaps = DeterministicMath.Abs(leaderBankRad) < 2.0 * DeterministicMath.DegToRad
            && forwardError < -20.0
            ? DeterministicMath.Min(1.0, -forwardError * 0.008)
            : 0.0;

        return new Controls(
            Elevator: elevator,
            Aileron: aileron,
            Rudder: rudder,
            Throttle: DesiredThrottle,
            Flaps: flaps,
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
