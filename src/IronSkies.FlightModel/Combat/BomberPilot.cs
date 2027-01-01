using IronSkies.FlightModel.Ai;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Combat;

/// <summary>
/// Gentle level-flight autopilot for AI bombers. It holds a heading toward a waypoint and
/// an altitude with shallow turns; it never fires. Deliberately not a fighter AI.
/// </summary>
public sealed class BomberPilot
{
    private AiDamageResponseState _damageState;

    /// <summary>Optional homeward ENU direction vector used when <see cref="RtbDamaged"/> latches (Spec 0160).</summary>
    public Vec3? HomeDirectionEnu { get; set; }

    /// <summary>True once severe engine, fluid, fire, structural, or control damage latches RTB (Spec 0160).</summary>
    public bool RtbDamaged => _damageState.RtbLatched;

    /// <summary>True when airframe/cockpit damage is unrecoverable and the crew signals bailout (Spec 0160).</summary>
    public bool BailoutRequested => _damageState.BailoutRequested;

    /// <summary>Bitmask (bits 0..3) of multi-engine propellers commanded feathered by damage response (Spec 0160).</summary>
    public byte DesiredFeatherMask => _damageState.LatchedFeatherMask;

    /// <summary>
    /// Simulator-aware overload adding multi-engine damage awareness (throttling back &amp; opening cowl/radiators
    /// on leaks/overheats, fuel shutoff + feathering + onboard extinguisher discharge on burning nacelles,
    /// structural/flutter envelope limits, RTB, and bailout signaling; zero heap allocations).
    /// </summary>
    public Controls Compute(AircraftSimulator selfSim, Vec3 waypoint, double dt, Vec3? localDisplacement = null)
    {
        AiDamageAssessment damage = AiDamageResponse.Assess(selfSim);
        AiDamageResponse.UpdateStateAndActuateFeather(selfSim, in damage, ref _damageState);

        if (damage.PilotKilled)
        {
            return Controls.Neutral;
        }

        if (!damage.HasAnyDamage && !_damageState.RtbLatched && !_damageState.BailoutRequested)
        {
            return Compute(selfSim.State, waypoint, dt, localDisplacement);
        }

        if (_damageState.BailoutRequested)
        {
            Vec3 bailHeading = HomeDirectionEnu ?? (localDisplacement ?? (waypoint - selfSim.State.Position));
            return AiDamageResponse.ComputeDamagedFlightControls(selfSim, in damage, ref _damageState, bailHeading);
        }

        Vec3 navWaypoint = waypoint;
        Vec3? navLocalDisp = localDisplacement;
        if (_damageState.RtbLatched && HomeDirectionEnu is { } home && home.LengthSquared > 1e-6)
        {
            Vec3 homeHoriz = new Vec3(home.X, home.Y, 0.0).NormalizedOrZero();
            double safeAlt = DeterministicMath.Max(650.0, selfSim.State.Position.Z);
            navWaypoint = new Vec3(
                selfSim.State.Position.X + homeHoriz.X * 50_000.0,
                selfSim.State.Position.Y + homeHoriz.Y * 50_000.0,
                safeAlt);
            navLocalDisp = null;
        }

        Controls baseControls = Compute(selfSim.State, navWaypoint, dt, navLocalDisp);
        return AiDamageResponse.ApplySafetyAndCountermeasures(selfSim, baseControls, in damage, ref _damageState);
    }
    public Controls Compute(AircraftState self, Vec3 waypoint, double dt, Vec3? localDisplacement = null)
    {
        Vec3 forward = self.Orientation.Rotate(Vec3.UnitX);
        Vec3 right = self.Orientation.Rotate(Vec3.UnitY);
        Vec3 up = -self.Orientation.Rotate(Vec3.UnitZ);

        double heading = DeterministicMath.Atan2(forward.X, forward.Y);
        double pitch = DeterministicMath.Atan2(forward.Z, DeterministicMath.Sqrt(
            forward.X * forward.X + forward.Y * forward.Y));
        double bank = DeterministicMath.Atan2(-right.Z, up.Z);

        Vec3 toWaypoint = localDisplacement ?? (waypoint - self.Position);
        double desiredHeading = DeterministicMath.Atan2(toWaypoint.X, toWaypoint.Y);
        double headingError = NormalizeAngle(desiredHeading - heading);
        double altitudeError = toWaypoint.Z;
        double desiredPitch = DeterministicMath.Clamp(altitudeError * 0.008, -0.11, 0.11);

        if (self.Position.Z < 300.0)
        {
            desiredPitch = 0.3;
        }

        double aileron = DeterministicMath.Clamp(
            (headingError * 1.1 - bank) * 1.4 - self.AngularVelocityBody.X * 0.30,
            -1.0, 1.0);
        double elevator = DeterministicMath.Clamp(
            (desiredPitch - pitch) * 2.2 - self.AngularVelocityBody.Y * 0.45,
            -1.0, 1.0);
        double rudder = DeterministicMath.Clamp(
            headingError * 0.12 - self.AngularVelocityBody.Z * 0.30, -0.5, 0.5);

        return new Controls(
            Elevator: elevator,
            Aileron: aileron,
            Rudder: rudder,
            Throttle: self.Position.Z < 300.0 ? 1.0 : 0.68,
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
