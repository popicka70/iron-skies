using IronSkies.FlightModel.Ai;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Combat;

/// <summary>
/// Bank-to-turn pursuit controller with a simple extend/re-attack cycle.
/// It is deliberately simple and deterministic: heading error drives bank, altitude
/// error drives pitch, rates are damped, and guns fire inside a narrow cone. When it
/// gets too close without a firing solution it extends straight, then re-engages.
/// This is not a tactical AI.
/// <para>
/// Without a <see cref="PilotPerception"/> it reads the exact target state (legacy,
/// byte-identical). With one (spec 0036) it acts only on what its pilot has seen: delayed,
/// noisy, lost behind the tail, in the sun or in a blackout; it fires only at a target in
/// sight and searches when it has none.
/// </para>
/// </summary>
public sealed class PursuitPilot
{
    private enum Mode
    {
        Attack,
        Extend,
    }

    private const double SearchBankRad = 0.45;
    private const double SearchPitchRad = 0.03;
    private const double SearchThrottle = 0.8;

    private Mode _mode = Mode.Attack;
    private double _extendSeconds;
    private AiDamageResponseState _damageState;

    /// <summary>Legacy all-seeing pilot.</summary>
    public PursuitPilot()
    {
    }

    /// <summary>Pilot that acts only on <paramref name="perception"/> (spec 0036).</summary>
    public PursuitPilot(PilotPerception perception)
    {
        Perception = perception ?? throw new ArgumentNullException(nameof(perception));
    }

    /// <summary>The pilot's senses, or null for the legacy all-seeing pilot.</summary>
    public PilotPerception? Perception { get; }

    public bool FireRequested { get; private set; }
    public double DesiredBankRad { get; private set; }

    /// <summary>Distance to the target as the pilot believes it (true distance without
    /// perception); <see cref="double.PositiveInfinity"/> while searching.</summary>
    public double DistanceMeters { get; private set; }
    public bool Extending => _mode == Mode.Extend;

    /// <summary>True while a perceiving pilot has no idea where the target is.</summary>
    public bool Searching { get; private set; }

    /// <summary>Optional homeward ENU direction vector used when <see cref="RtbDamaged"/> latches (Spec 0160).</summary>
    public Vec3? HomeDirectionEnu { get; set; }

    /// <summary>True once severe engine, fluid, fire, structural, or control damage latches RTB (Spec 0160).</summary>
    public bool RtbDamaged => _damageState.RtbLatched;

    /// <summary>True when airframe/cockpit damage is unrecoverable and the pilot signals bailout (Spec 0160).</summary>
    public bool BailoutRequested => _damageState.BailoutRequested;

    /// <summary>Bitmask (bits 0..3) of multi-engine propellers commanded feathered by damage response (Spec 0160).</summary>
    public byte DesiredFeatherMask => _damageState.LatchedFeatherMask;

    /// <summary>
    /// Simulator-aware overload enabling full damage-aware thermal/leak mitigation, fire countermeasures,
    /// structural/flutter envelope protection, RTB latching, and bailout signaling strictly through
    /// <see cref="Controls"/> (ADR-0068 Pillar 5, Spec 0160; zero heap allocations).
    /// </summary>
    public Controls Compute(
        AircraftSimulator selfSim,
        AircraftState target,
        double dt,
        Vec3? localDisplacement = null,
        Vec3? sunDirection = null,
        ILineOfSightQuery? lineOfSight = null)
    {
        AiDamageAssessment damage = AiDamageResponse.Assess(selfSim);
        AiDamageResponse.UpdateStateAndActuateFeather(selfSim, in damage, ref _damageState);

        if (damage.PilotKilled)
        {
            FireRequested = false;
            DesiredBankRad = 0.0;
            return Controls.Neutral;
        }

        if (!damage.HasAnyDamage && !_damageState.RtbLatched && !_damageState.BailoutRequested)
        {
            return Compute(
                selfSim.State,
                target,
                dt,
                localDisplacement,
                selfSim.Telemetry.LoadFactorG,
                sunDirection,
                lineOfSight,
                pilotWounded: false);
        }

        AircraftState selfState = selfSim.State;
        Vec3 toTarget = localDisplacement ?? (target.Position - selfState.Position);
        if (Perception is not null)
        {
            Perception.Update(
                selfState,
                selfSim.Telemetry.LoadFactorG,
                toTarget,
                target.VelocityEnu,
                dt,
                sunDirection,
                lineOfSight,
                damage.PilotWounded,
                selfSim.AirframeDamage.PilotHealth);
            PerceivedContact contact = Perception.Contact;
            Searching = !contact.Known;
            DistanceMeters = contact.Known ? contact.RelativePosition.Length : double.PositiveInfinity;
        }
        else
        {
            Searching = false;
            DistanceMeters = toTarget.Length;
        }

        if (_damageState.BailoutRequested || _damageState.RtbLatched || damage.AnyFire)
        {
            FireRequested = false;
            _mode = Mode.Extend;
            DesiredBankRad = 0.0;
            Vec3 homeDir = HomeDirectionEnu ?? (toTarget.LengthSquared > 1.0 ? -toTarget : Vec3.UnitX);
            return AiDamageResponse.ComputeDamagedFlightControls(selfSim, in damage, ref _damageState, homeDir);
        }

        Controls baseControls = Compute(
            selfState,
            target,
            dt,
            localDisplacement,
            selfSim.Telemetry.LoadFactorG,
            sunDirection,
            lineOfSight,
            damage.PilotWounded);
        Controls guarded = AiDamageResponse.ApplySafetyAndCountermeasures(selfSim, baseControls, in damage, ref _damageState);
        FireRequested = guarded.Fire;
        return guarded;
    }

    /// <param name="self">Own state.</param>
    /// <param name="target">True target state (perception decides what the pilot learns of it).</param>
    /// <param name="dt">Tick length in seconds.</param>
    /// <param name="localDisplacement">Target minus self in the own local frame (globe), or null.</param>
    /// <param name="loadFactorG">Own normal load factor (perception only: G physiology).</param>
    /// <param name="sunDirection">Unit vector toward the sun, own ENU (perception only).</param>
    /// <param name="lineOfSight">Cloud/terrain occlusion (perception only).</param>
    public Controls Compute(AircraftState self, AircraftState target, double dt, Vec3? localDisplacement = null,
        double loadFactorG = 1.0, Vec3? sunDirection = null, ILineOfSightQuery? lineOfSight = null,
        bool pilotWounded = false)
    {
        Vec3 forward = self.Orientation.Rotate(Vec3.UnitX);
        Vec3 right = self.Orientation.Rotate(Vec3.UnitY);
        Vec3 up = -self.Orientation.Rotate(Vec3.UnitZ);

        double heading = DeterministicMath.Atan2(forward.X, forward.Y);
        double pitch = DeterministicMath.Atan2(forward.Z, DeterministicMath.Sqrt(
            forward.X * forward.X + forward.Y * forward.Y));
        double bank = DeterministicMath.Atan2(-right.Z, up.Z);

        Vec3 toTarget = localDisplacement ?? (target.Position - self.Position);
        bool inSight = true;
        if (Perception is not null)
        {
            Perception.Update(self, loadFactorG, toTarget, target.VelocityEnu, dt, sunDirection, lineOfSight, pilotWounded);
            PerceivedContact contact = Perception.Contact;
            Searching = !contact.Known;
            if (Searching)
            {
                return Search(self, pitch, bank);
            }

            toTarget = contact.RelativePosition;
            inSight = contact.Visible;
        }

        DistanceMeters = toTarget.Length;
        double horizontal = DeterministicMath.Sqrt(
            toTarget.X * toTarget.X + toTarget.Y * toTarget.Y);

        double desiredHeading = DeterministicMath.Atan2(toTarget.X, toTarget.Y);
        double headingError = NormalizeAngle(desiredHeading - heading);
        double aimAngle = AngleBetween(forward, toTarget.NormalizedOrZero());

        // Too close to bring the nose around? Extend, then come back.
        if (_mode == Mode.Attack && DistanceMeters < 260.0 && aimAngle > 0.22)
        {
            _mode = Mode.Extend;
            _extendSeconds = 7.0;
        }
        else if (_mode == Mode.Extend)
        {
            _extendSeconds -= dt;
            if (_extendSeconds <= 0.0)
            {
                _mode = Mode.Attack;
            }
        }

        double desiredPitch;
        double throttle;
        if (_mode == Mode.Extend)
        {
            DesiredBankRad = 0.0;
            desiredPitch = 0.02;
            throttle = 1.0;
            FireRequested = false;
        }
        else
        {
            DesiredBankRad = DeterministicMath.Clamp(headingError * 1.8, -1.05, 1.05);
            desiredPitch = DeterministicMath.Clamp(
                DeterministicMath.Atan2(toTarget.Z, DeterministicMath.Min(horizontal, 800.0)),
                -0.35, 0.35);
            throttle = DistanceMeters < 260.0 ? 0.55 : 0.85;
            FireRequested = inSight && DistanceMeters > 90.0 && DistanceMeters < 750.0
                && aimAngle < 0.10 && self.VelocityEnu.Length > 40.0;
        }

        return Fly(self, pitch, bank, desiredPitch, headingError, throttle);
    }

    /// <summary>No idea where the target is: level, gentle turn to look around, guns cold.</summary>
    private Controls Search(AircraftState self, double pitch, double bank)
    {
        _mode = Mode.Attack;
        FireRequested = false;
        DistanceMeters = double.PositiveInfinity;
        DesiredBankRad = SearchBankRad;
        return Fly(self, pitch, bank, SearchPitchRad, 0.0, SearchThrottle);
    }

    private Controls Fly(AircraftState self, double pitch, double bank, double desiredPitch,
        double headingError, double throttle)
    {
        // Never let the AI fly itself into the terrain.
        if (self.Position.Z < 280.0)
        {
            desiredPitch = 0.30;
            DesiredBankRad *= 0.5;
            throttle = 1.0;
        }

        double aileron = DeterministicMath.Clamp(
            (DesiredBankRad - bank) * 2.2 - self.AngularVelocityBody.X * 0.35, -1.0, 1.0);
        double elevator = DeterministicMath.Clamp(
            (desiredPitch - pitch) * 2.6 - self.AngularVelocityBody.Y * 0.55, -1.0, 1.0);
        double rudder = DeterministicMath.Clamp(
            -self.AngularVelocityBody.Z * 0.4 + headingError * 0.15, -0.6, 0.6);

        return new Controls(
            Elevator: elevator,
            Aileron: aileron,
            Rudder: rudder,
            Throttle: throttle,
            Flaps: 0.0,
            GearDown: 0.0,
            Radiator: 0.5,
            Mixture: 0.9,
            Fire: FireRequested);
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

    private static double AngleBetween(Vec3 a, Vec3 b)
    {
        Vec3 cross = Vec3.Cross(a, b);
        return DeterministicMath.Atan2(cross.Length, a.Dot(b));
    }
}
