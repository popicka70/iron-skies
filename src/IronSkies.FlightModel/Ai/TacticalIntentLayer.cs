using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Ai;

/// <summary>High-level ~1 Hz tactical intent states for learned fighter pilots (Spec 0036 Step 8).</summary>
public enum TacticalIntent : byte
{
    Search = 0,
    Engage = 1,
    Extend = 2,
    DefensiveBreak = 3,
    Disengage = 4,
    RtbDamaged = 5,
}

/// <summary>
/// Deterministic, zero-allocation ~1 Hz tactical-intent state machine (Spec 0036 Step 8).
/// Reads only own-ship state/damage/ammo and <see cref="PerceivedContact"/>; never leaks
/// omniscient target state and outputs only <see cref="Controls"/>.
/// </summary>
public sealed class TacticalIntentLayer
{
    /// <summary>Default 1 Hz evaluation cadence at the 240 Hz simulation tick.</summary>
    public const int DefaultUpdateIntervalTicks = 240;

    private const double RtbHealthThreshold = 0.35;
    private const double RtbHealthReleaseThreshold = 0.65;
    private const double RtbEngineThreshold = 0.45;
    private const double RtbWingAsymmetryThreshold = 0.35;
    private const double ExtendHoldSeconds = 6.0;

    private int _ticksUntilUpdate;
    private double _extendSecondsRemaining;
    private bool _rtbLatched;
    private AiDamageResponseState _damageState;

    public TacticalIntentLayer(
        int updateIntervalTicks = DefaultUpdateIntervalTicks,
        Vec3? homeDirectionEnu = null)
    {
        UpdateIntervalTicks = System.Math.Max(1, updateIntervalTicks);
        HomeDirectionEnu = homeDirectionEnu;
    }

    public int UpdateIntervalTicks { get; }
    public Vec3? HomeDirectionEnu { get; set; }
    public TacticalIntent CurrentIntent { get; private set; } = TacticalIntent.Search;
    public bool BailoutRequested => _damageState.BailoutRequested;
    public byte DesiredFeatherMask => _damageState.LatchedFeatherMask;

    /// <summary>Resets latched intent timers for a fresh sortie.</summary>
    public void Reset()
    {
        _ticksUntilUpdate = 0;
        _extendSecondsRemaining = 0.0;
        _rtbLatched = false;
        _damageState.Reset();
        CurrentIntent = TacticalIntent.Search;
    }

    /// <summary>
    /// Simulator-aware update evaluating ALL engines <c>0..EngineCount-1</c>, coolant/oil leaks,
    /// active fires, control jams/severs, structural/flutter limits, and cockpit breaches (Spec 0160).
    /// Zero heap allocations.
    /// </summary>
    public bool Update(AircraftSimulator selfSim, in PerceivedContact contact, double dt)
    {
        AiDamageAssessment damage = AiDamageResponse.Assess(selfSim);
        AiDamageResponse.UpdateStateAndActuateFeather(selfSim, in damage, ref _damageState);

        if (_extendSecondsRemaining > 0.0)
        {
            _extendSecondsRemaining = DeterministicMath.Max(0.0, _extendSecondsRemaining - dt);
        }

        // Immediate reaction on active fire, unrecoverable breach, or newly triggered RTB damage.
        bool urgentDamage = damage.AnyFire || damage.Unrecoverable || (damage.ShouldRtb && !_rtbLatched);
        if (_ticksUntilUpdate <= 0 || urgentDamage)
        {
            AircraftState selfState = selfSim.State;
            if (damage.ShouldRtb)
            {
                _rtbLatched = true;
            }
            else if (_rtbLatched
                && damage.HealthNormalized >= RtbHealthReleaseThreshold
                && damage.MinEngineIntegrity >= 0.70
                && !damage.AnyFire
                && !damage.AnyThermalOrLeakStress
                && !damage.HasControlDamage
                && !damage.PilotWounded)
            {
                _rtbLatched = false;
            }

            if (_rtbLatched)
            {
                CurrentIntent = TacticalIntent.RtbDamaged;
            }
            else
            {
                CurrentIntent = EvaluateIntent(
                    in selfState,
                    selfSim.Telemetry.SpeedMs,
                    damage.HealthNormalized,
                    damage.MinEngineIntegrity,
                    damage.WingAsymmetry,
                    selfSim.Weapons.TotalAmmo,
                    in contact);
            }

            _ticksUntilUpdate = UpdateIntervalTicks - 1;
        }
        else
        {
            _ticksUntilUpdate--;
        }

        return CurrentIntent is TacticalIntent.Extend
            or TacticalIntent.Disengage
            or TacticalIntent.RtbDamaged;
    }

    /// <summary>
    /// Updates tactical intent at ~1 Hz (and immediately when forced or on tick 0).
    /// Returns true if the intent layer overrides the low-level policy (<see cref="TacticalIntent.Extend"/>,
    /// <see cref="TacticalIntent.Disengage"/>, or <see cref="TacticalIntent.RtbDamaged"/>).
    /// </summary>
    public bool Update(
        in AircraftState self,
        double speedMs,
        double healthNormalized,
        double engine0Integrity,
        double wingAsymmetry,
        int totalAmmo,
        in PerceivedContact contact,
        double dt)
    {
        if (_extendSecondsRemaining > 0.0)
        {
            _extendSecondsRemaining = DeterministicMath.Max(0.0, _extendSecondsRemaining - dt);
        }

        if (_ticksUntilUpdate <= 0)
        {
            CurrentIntent = EvaluateIntent(
                in self,
                speedMs,
                healthNormalized,
                engine0Integrity,
                wingAsymmetry,
                totalAmmo,
                in contact);
            _ticksUntilUpdate = UpdateIntervalTicks - 1;
        }
        else
        {
            _ticksUntilUpdate--;
        }

        return CurrentIntent is TacticalIntent.Extend
            or TacticalIntent.Disengage
            or TacticalIntent.RtbDamaged;
    }

    private TacticalIntent EvaluateIntent(
        in AircraftState self,
        double speedMs,
        double healthNormalized,
        double engine0Integrity,
        double wingAsymmetry,
        int totalAmmo,
        in PerceivedContact contact)
    {
        bool severeDamage = healthNormalized < RtbHealthThreshold
            || engine0Integrity < RtbEngineThreshold
            || DeterministicMath.Abs(wingAsymmetry) > RtbWingAsymmetryThreshold;
        if (severeDamage)
        {
            _rtbLatched = true;
        }
        else if (_rtbLatched && healthNormalized >= RtbHealthReleaseThreshold && engine0Integrity >= 0.70)
        {
            _rtbLatched = false;
        }

        if (_rtbLatched)
        {
            return TacticalIntent.RtbDamaged;
        }

        if (!contact.Known)
        {
            return TacticalIntent.Search;
        }

        if (totalAmmo <= 0)
        {
            return TacticalIntent.Disengage;
        }

        double range = contact.RelativePosition.Length;
        Vec3 relDirBody = range > 1e-6
            ? self.Orientation.InverseRotate(contact.RelativePosition / range)
            : Vec3.UnitX;
        Vec3 relVelBody = self.Orientation.InverseRotate(contact.RelativeVelocity);

        if (contact.Visible && range < 650.0 && relDirBody.X < -0.35 && relVelBody.X > 15.0)
        {
            return TacticalIntent.DefensiveBreak;
        }

        if (_extendSecondsRemaining > 0.0)
        {
            return TacticalIntent.Extend;
        }

        if (range < 240.0 && relDirBody.X < 0.0 && speedMs < 125.0)
        {
            _extendSecondsRemaining = ExtendHoldSeconds;
            return TacticalIntent.Extend;
        }

        return TacticalIntent.Engage;
    }

    /// <summary>
    /// Computes safe, guns-cold, zero-allocation <see cref="Controls"/> for tactical override states
    /// (<see cref="TacticalIntent.Extend"/>, <see cref="TacticalIntent.Disengage"/>,
    /// <see cref="TacticalIntent.RtbDamaged"/>).
    /// </summary>
    public Controls ComputeTacticalControls(in AircraftState self, in PerceivedContact contact)
    {
        Vec3 forward = self.Orientation.Rotate(Vec3.UnitX);
        Vec3 right = self.Orientation.Rotate(Vec3.UnitY);
        Vec3 up = -self.Orientation.Rotate(Vec3.UnitZ);

        double heading = DeterministicMath.Atan2(forward.X, forward.Y);
        double pitch = DeterministicMath.Atan2(forward.Z, DeterministicMath.Sqrt(
            forward.X * forward.X + forward.Y * forward.Y));
        double bank = DeterministicMath.Atan2(-right.Z, up.Z);

        double desiredBank = 0.0;
        double desiredPitch = 0.06;
        double throttle = 1.0;
        double radiator = 0.5;

        if (CurrentIntent == TacticalIntent.RtbDamaged)
        {
            Vec3 home = HomeDirectionEnu ?? Vec3.UnitX;
            double homeHeading = DeterministicMath.Atan2(home.X, home.Y);
            double headingError = NormalizeAngle(homeHeading - heading);
            desiredBank = DeterministicMath.Clamp(headingError * 1.2, -0.42, 0.42);
            desiredPitch = self.Position.Z < 750.0 ? 0.05 : 0.0;
            throttle = 0.48;
            radiator = 1.0;
        }
        else if (CurrentIntent == TacticalIntent.Disengage && contact.Known)
        {
            Vec3 away = -contact.RelativePosition;
            double awayHoriz = DeterministicMath.Sqrt(away.X * away.X + away.Y * away.Y);
            if (awayHoriz > 1.0)
            {
                double awayHeading = DeterministicMath.Atan2(away.X, away.Y);
                double headingError = NormalizeAngle(awayHeading - heading);
                desiredBank = DeterministicMath.Clamp(headingError * 1.5, -0.85, 0.85);
            }

            desiredPitch = 0.02;
            throttle = 1.0;
        }
        else
        {
            // Extend: wings level, shallow climb to rebuild speed and separation.
            desiredBank = 0.0;
            desiredPitch = 0.08;
            throttle = 1.0;
        }

        // Terrain-floor protection.
        if (self.Position.Z < 450.0)
        {
            desiredBank = 0.0;
            desiredPitch = 0.28;
            throttle = 1.0;
        }

        double aileron = DeterministicMath.Clamp((desiredBank - bank) * 2.0 - self.AngularVelocityBody.X * 0.35, -1.0, 1.0);
        double elevator = DeterministicMath.Clamp((desiredPitch - pitch) * 2.4 - self.AngularVelocityBody.Y * 0.55, -0.8, 0.85);
        double rudder = DeterministicMath.Clamp(-self.AngularVelocityBody.Z * 0.4, -0.5, 0.5);

        return new Controls(
            Elevator: elevator,
            Aileron: aileron,
            Rudder: rudder,
            Throttle: throttle,
            Flaps: 0.0,
            GearDown: 0.0,
            Radiator: radiator,
            TrimElevator: 0.0,
            TrimAileron: 0.0,
            TrimRudder: 0.0,
            Mixture: 0.9,
            Fire: false).Clamped();
    }

    /// <summary>
    /// Simulator-aware tactical controls applying full Spec 0160 thermal/leak throttling,
    /// radiator/cowl management, fire shutoff/extinguisher/feathering/blowout, G/flutter caps,
    /// and bailout handling (zero heap allocations).
    /// </summary>
    public Controls ComputeTacticalControls(AircraftSimulator selfSim, in PerceivedContact contact)
    {
        AiDamageAssessment damage = AiDamageResponse.Assess(selfSim);
        AiDamageResponse.UpdateStateAndActuateFeather(selfSim, in damage, ref _damageState);

        if (CurrentIntent == TacticalIntent.RtbDamaged || _damageState.BailoutRequested || damage.AnyFire)
        {
            Vec3 homeDir = HomeDirectionEnu ?? (contact.Known && contact.RelativePosition.LengthSquared > 1.0
                ? -contact.RelativePosition
                : Vec3.UnitX);
            return AiDamageResponse.ComputeDamagedFlightControls(selfSim, in damage, ref _damageState, homeDir);
        }

        AircraftState selfState = selfSim.State;
        Controls tactical = ComputeTacticalControls(in selfState, in contact);
        return AiDamageResponse.ApplySafetyAndCountermeasures(selfSim, tactical, in damage, ref _damageState);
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
