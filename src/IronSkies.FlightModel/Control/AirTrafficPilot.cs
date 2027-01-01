using IronSkies.FlightModel.Aero;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Traffic;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Control;

/// <summary>
/// Engine-free, deterministic, zero-allocation 6-DOF ambient air-traffic autopilot (Spec 0072).
/// Flies the real <see cref="AircraftSimulator"/> strictly through <see cref="Controls"/> across
/// runway-centerline takeoff, climb with gear/flap retraction, terrain-safe point-to-point cruise,
/// rectangular left/right traffic patterns, 3-degree final approach, flare, touchdown, touch-and-go
/// or full-stop braked rollout + west-apron vacate, and automatic go-around on occupied runways.
/// </summary>
public sealed partial class AirTrafficPilot
{
    private const double TailUpSpeedFraction = 0.80;
    private const double DefaultRotationPitchRad = 0.18;
    private const double GlideslopeTan = 0.0524077792830412; // tan(3.0 deg)
    private const double GlideslopeRad = 3.0 * DeterministicMath.DegToRad;
    private const double MaxCruiseBankRad = 22.0 * DeterministicMath.DegToRad;
    private const double MaxPatternBankRad = 25.0 * DeterministicMath.DegToRad;
    private const double FlareTriggerWheelAglM = 11.5;
    private const double TouchAndGoRollSeconds = 0.7;
    private const double FullStopBrakeDelaySeconds = 1.4;
    private const double VacateAcrossTargetM = -52.0;

    private readonly AircraftDefinition _definition;
    private readonly bool _tricycle;
    private readonly bool _hasRetractableGear;
    private readonly bool _isDirectThrust;
    private readonly double _staticGroundPitchRad;
    private readonly double _gearHeightM;
    private readonly double _vStallFlappedMs;
    private readonly double _vStallCleanMs;
    private readonly double _vRefMs;
    private readonly double _safeVleMs;
    private readonly double _safeVfeMs;
    private readonly double _approachMaxRollRateRadS;

    private double _phaseElapsedSec;
    private double _takeoffInitialAltM;
    private double _groundPitchRad;
    private bool _groundPitchCaptured;
    private double _bankIntegral;
    private double _headingIntegral;
    private double _gammaIntegral;
    private double _throttleIntegral;
    private double _crossTrackIntegral;
    private double _vacateTargetAlongM;
    private bool _vacateTargetSet;
    private double _cachedGroundZ;
    private double _cachedGroundE = double.NaN;
    private double _cachedGroundN = double.NaN;
    private int _groundCacheAge;
    private double _cachedLookGroundZ;
    private double _cachedLookE = double.NaN;
    private double _cachedLookN = double.NaN;
    private int _lookCacheAge;

    public AirTrafficPilot(AircraftDefinition definition)
    {
        _definition = definition;
        _tricycle = ComputeGearGeometry(
            definition,
            out _hasRetractableGear,
            out _gearHeightM,
            out _staticGroundPitchRad);

        _isDirectThrust = definition.EngineUnits.Length > 0 && definition.EngineUnits[0].IsDirectThrust;
        _vStallFlappedMs = ComputeStallSpeedMs(definition, flaps: 1.0);
        _vStallCleanMs = ComputeStallSpeedMs(definition, flaps: 0.0);
        _vRefMs = DeterministicMath.Max(_vStallFlappedMs * 1.26, definition.Takeoff.RotateSpeedMs * 0.96);
        _safeVleMs = definition.VleGearMs > 10.0 ? definition.VleGearMs * 0.92 : 72.0;
        _safeVfeMs = definition.VfeFlapsMs > 10.0 ? definition.VfeFlapsMs * 0.92 : 64.0;
        double clpAbs = DeterministicMath.Max(0.15, DeterministicMath.Abs(definition.ClP));
        double span = DeterministicMath.Max(6.0, definition.WingSpanM);
        _approachMaxRollRateRadS = DeterministicMath.Clamp(
            (definition.ClAileronPerRad / clpAbs) * (2.0 * _vRefMs / span),
            0.08,
            2.5);
    }

    public double VRefMs => _vRefMs;
    public double FlappedStallSpeedMs => _vStallFlappedMs;
    public bool IsTricycle => _tricycle;
    public double MaxTakeoffCenterlineErrorM { get; private set; }
    public double LastTouchdownSinkRateMs { get; private set; }
    public bool HasTouchedDown { get; private set; }
    public int GoAroundCount { get; private set; }
    public int CompletedTouchAndGoCount { get; private set; }
    public int CompletedFullStopCount { get; private set; }

    public void Reset()
    {
        _phaseElapsedSec = 0.0;
        _takeoffInitialAltM = 0.0;
        _groundPitchRad = _staticGroundPitchRad;
        _groundPitchCaptured = false;
        _bankIntegral = 0.0;
        _headingIntegral = 0.0;
        _crossTrackIntegral = 0.0;
        _gammaIntegral = 0.0;
        _throttleIntegral = 0.0;
        _crossTrackIntegral = 0.0;
        _vacateTargetAlongM = 0.0;
        _vacateTargetSet = false;
        _cachedGroundE = double.NaN;
        _cachedGroundN = double.NaN;
        _groundCacheAge = 0;
        _cachedLookE = double.NaN;
        _cachedLookN = double.NaN;
        _lookCacheAge = 0;
        MaxTakeoffCenterlineErrorM = 0.0;
        LastTouchdownSinkRateMs = 0.0;
        HasTouchedDown = false;
        GoAroundCount = 0;
        CompletedTouchAndGoCount = 0;
        CompletedFullStopCount = 0;
    }

    /// <summary>
    /// Computes deterministic 6-DOF <see cref="Controls"/> for one simulation tick and advances
    /// <paramref name="plan"/>.<see cref="AirTrafficPlanRecord.Phase"/> cleanly across phases.
    /// Zero heap allocations.
    /// </summary>
    public Controls Compute(
        AircraftState state,
        FlightTelemetry telemetry,
        in AirfieldRunwayPlacement depRunway,
        in AirfieldRunwayPlacement arrRunway,
        ref AirTrafficPlanRecord plan,
        IGroundSurface ground,
        double dt,
        bool arrivalRunwayOccupied = false,
        bool departureRunwayOccupied = false,
        Vec3? localPositionOverrideEnu = null)
    {
        if (dt <= 0.0 || !double.IsFinite(dt))
        {
            return Controls.Neutral;
        }

        Vec3 pos = localPositionOverrideEnu ?? state.Position;
        Vec3 vel = state.VelocityEnu;
        Vec3 forward = state.Orientation.Rotate(Vec3.UnitX);
        Vec3 right = state.Orientation.Rotate(Vec3.UnitY);
        Vec3 up = -state.Orientation.Rotate(Vec3.UnitZ);

        double heading = DeterministicMath.Atan2(forward.X, forward.Y);
        double horizFwd = DeterministicMath.Sqrt(forward.X * forward.X + forward.Y * forward.Y);
        double pitch = DeterministicMath.Atan2(forward.Z, DeterministicMath.Max(horizFwd, 1e-6));
        double bank = DeterministicMath.Atan2(-right.Z, up.Z);
        double horizSpeed = DeterministicMath.Sqrt(vel.X * vel.X + vel.Y * vel.Y);
        double airspeed = telemetry.SpeedMs;
        double gdx = pos.X - _cachedGroundE;
        double gdy = pos.Y - _cachedGroundN;
        bool nearSurface = double.IsNaN(_cachedGroundE) || (pos.Z - _cachedGroundZ) < 60.0;
        if (nearSurface || _groundCacheAge >= 24 || gdx * gdx + gdy * gdy > 256.0)
        {
            _cachedGroundZ = ground.HeightAt(pos.X, pos.Y);
            _cachedGroundE = pos.X;
            _cachedGroundN = pos.Y;
            _groundCacheAge = 0;
        }
        else
        {
            _groundCacheAge++;
        }
        double groundZ = _cachedGroundZ;
        double agl = pos.Z - groundZ;
        double wheelAgl = agl - _gearHeightM;

        _phaseElapsedSec += dt;
        plan.PhaseTimerSec = _phaseElapsedSec;
        plan.EastM = pos.X;
        plan.NorthM = pos.Y;
        plan.AltitudeM = pos.Z;
        plan.HeadingRad = heading;
        plan.SpeedMs = airspeed;

        switch (plan.Phase)
        {
            case AirTrafficPhase.Parked:
            case AirTrafficPhase.Turnaround:
                return ComputeParkedOrTurnaround(ref plan, departureRunwayOccupied);

            case AirTrafficPhase.TakeoffRoll:
                return ComputeTakeoffRoll(
                    state, telemetry, in depRunway, ref plan,
                    pos, vel, heading, pitch, bank, agl, dt);

            case AirTrafficPhase.InitialClimb:
                return ComputeInitialClimb(
                    state, telemetry, in depRunway, in arrRunway, ref plan,
                    pos, vel, heading, pitch, bank, horizSpeed, airspeed, agl, dt);

            case AirTrafficPhase.Cruise:
                return ComputeCruiseOrDescent(
                    state, telemetry, in arrRunway, ref plan, ground,
                    pos, vel, heading, pitch, bank, horizSpeed, airspeed, isDescent: false, dt);

            case AirTrafficPhase.Descent:
                return ComputeCruiseOrDescent(
                    state, telemetry, in arrRunway, ref plan, ground,
                    pos, vel, heading, pitch, bank, horizSpeed, airspeed, isDescent: true, dt);

            case AirTrafficPhase.PatternEntry:
            case AirTrafficPhase.Downwind:
            case AirTrafficPhase.Base:
                return ComputePatternLeg(
                    state, telemetry, in arrRunway, ref plan,
                    pos, vel, heading, pitch, bank, horizSpeed, airspeed, agl, arrivalRunwayOccupied, dt);

            case AirTrafficPhase.FinalApproach:
                return ComputeFinalApproach(
                    state, telemetry, in arrRunway, ref plan, ground,
                    pos, vel, heading, pitch, bank, horizSpeed, airspeed, agl, wheelAgl, arrivalRunwayOccupied, dt);

            case AirTrafficPhase.Flare:
                return ComputeFlare(
                    state, telemetry, in arrRunway, ref plan, ground,
                    pos, vel, heading, pitch, bank, horizSpeed, airspeed, wheelAgl, arrivalRunwayOccupied, dt);

            case AirTrafficPhase.Rollout:
                return ComputeRollout(
                    state, telemetry, in arrRunway, ref plan,
                    pos, vel, heading, pitch, bank, airspeed, dt);

            case AirTrafficPhase.VacateRunway:
                return ComputeVacateRunway(
                    state, telemetry, in arrRunway, ref plan,
                    pos, vel, heading, bank, airspeed, dt);

            default:
                return Controls.Neutral;
        }
    }

    private Controls ComputeParkedOrTurnaround(ref AirTrafficPlanRecord plan, bool departureRunwayOccupied)
    {
        if (plan.Phase == AirTrafficPhase.Turnaround
            && _phaseElapsedSec >= plan.TurnaroundDurationSec
            && !departureRunwayOccupied)
        {
            TransitionTo(ref plan, AirTrafficPhase.TakeoffRoll);
        }

        return new Controls(
            Elevator: _tricycle ? 0.0 : 0.45,
            Throttle: 0.0,
            Flaps: 0.0,
            GearDown: 1.0,
            Radiator: 0.5,
            Brake: 0.85,
            Mixture: 0.85,
            TailwheelLock: true);
    }

    private Controls ComputeTakeoffRoll(
        AircraftState state,
        FlightTelemetry telemetry,
        in AirfieldRunwayPlacement rwy,
        ref AirTrafficPlanRecord plan,
        Vec3 pos,
        Vec3 vel,
        double heading,
        double pitch,
        double bank,
        double agl,
        double dt)
    {
        ProjectOntoRunway(in rwy, pos, vel, out _, out double across, out double crossRate);
        MaxTakeoffCenterlineErrorM = DeterministicMath.Max(MaxTakeoffCenterlineErrorM, DeterministicMath.Abs(across));

        if (!_groundPitchCaptured)
        {
            _takeoffInitialAltM = pos.Z;
            _groundPitchRad = pitch;
            _groundPitchCaptured = true;
        }
        else if (telemetry.OnGround && _phaseElapsedSec < 2.0)
        {
            double alpha = DeterministicMath.Clamp(dt * 6.0, 0.0, 1.0);
            _groundPitchRad += (pitch - _groundPitchRad) * alpha;
        }

        // Track runway centerline with bounded intercept angle so crosswinds / crests never push off strip.
        double intercept = -DeterministicMath.Clamp(across * 0.012 + crossRate * 0.038, -0.14, 0.14);
        double desiredHeading = NormalizeAngle(rwy.GridHeadingRad + intercept);
        double headingError = NormalizeAngle(desiredHeading - heading);

        double throttleRamp = DeterministicMath.Min(1.8, DeterministicMath.Max(1.0, _definition.Takeoff.ThrottleRampSeconds));
        double throttleProgress = DeterministicMath.Clamp(_phaseElapsedSec / throttleRamp, 0.0, 1.0);
        double throttle = _isDirectThrust
            ? DeterministicMath.Clamp(0.55 + 0.35 * throttleProgress, 0.55, 0.90)
            : 0.78 + 0.22 * throttleProgress;

        if (!telemetry.OnGround || telemetry.SpeedMs >= 15.0)
        {
            _bankIntegral = DeterministicMath.Clamp(_bankIntegral - bank * dt, -0.35, 0.35);
        }

        if (!telemetry.OnGround || telemetry.SpeedMs >= 18.0)
        {
            _headingIntegral = DeterministicMath.Clamp(_headingIntegral + headingError * dt, -0.45, 0.45);
        }

        double rudderLimit = telemetry.OnGround
            ? DeterministicMath.Clamp(0.28 + 0.67 * (telemetry.SpeedMs - 8.0) / 18.0, 0.28, 0.95)
            : 1.0;

        // Positive bank = right wing down -> negative aileron rolls left to wings level.
        double aileron = DeterministicMath.Clamp(
            -bank * 7.5 + _bankIntegral * 2.8 - state.AngularVelocityBody.X * 2.0,
            -1.0, 1.0);
        double headingGain = telemetry.OnGround ? 5.2 : 4.2;
        double rudder = DeterministicMath.Clamp(
            headingError * headingGain + _headingIntegral * 2.0 - state.AngularVelocityBody.Z * 3.6,
            -rudderLimit, rudderLimit);

        double pitchRate = state.AngularVelocityBody.Y;
        double speed = telemetry.SpeedMs;
        double rotateSpeed = _definition.Takeoff.RotateSpeedMs;
        bool rotate = speed >= (_tricycle ? rotateSpeed * 0.95 : rotateSpeed);
        double elevator;

        if (rotate)
        {
            bool clearOfRunway = pos.Z > _takeoffInitialAltM + 0.5;
            if (!_tricycle && !clearOfRunway)
            {
                double targetRotatePitch = DeterministicMath.Max(_groundPitchRad, 0.14);
                double rateCmd = DeterministicMath.Clamp((targetRotatePitch - pitch) * 2.5, 0.0, 0.12);
                elevator = DeterministicMath.Clamp(0.22 + (rateCmd - pitchRate) * 6.0, 0.18, 0.95);
            }
            else
            {
                double pitchTarget = _definition.Takeoff.PitchTargetRad
                    ?? (_tricycle ? _staticGroundPitchRad + 9.5 * DeterministicMath.DegToRad : DefaultRotationPitchRad);
                if (_tricycle && pitchTarget < 10.5 * DeterministicMath.DegToRad)
                {
                    pitchTarget = 10.5 * DeterministicMath.DegToRad;
                }
                double progress = DeterministicMath.Clamp((speed - rotateSpeed * 0.95) / 1.0, 0.0, 1.0);
                double targetPitch = _groundPitchRad + (pitchTarget - _groundPitchRad) * progress;
                if (_tricycle && (_definition.Takeoff.DirectRotation || telemetry.OnGround))
                {
                    elevator = DeterministicMath.Clamp((targetPitch - pitch) * 14.0 - pitchRate * 2.5, -1.0, 1.0);
                }
                else
                {
                    double targetPitchRate = DeterministicMath.Clamp(
                        (targetPitch - pitch) * 2.2,
                        -0.12,
                        DeterministicMath.Max(0.0, (targetPitch - pitch) * 2.2));
                    double rateGain = _tricycle && telemetry.OnGround ? 14.0 : 8.0;
                    elevator = DeterministicMath.Clamp((targetPitchRate - pitchRate) * rateGain, -1.0, 1.0);
                }
            }
        }
        else if (!telemetry.OnGround)
        {
            double airPitchTarget = DeterministicMath.Max(0.08, _groundPitchRad - 0.03);
            elevator = DeterministicMath.Clamp((airPitchTarget - pitch) * 4.0 - pitchRate * 0.8, -1.0, 1.0);
        }
        else
        {
            double targetPitch;
            if (!_tricycle && speed >= rotateSpeed * TailUpSpeedFraction)
            {
                double progress = DeterministicMath.Clamp(
                    (speed - rotateSpeed * TailUpSpeedFraction)
                    / DeterministicMath.Max(1.0, rotateSpeed * (1.0 - TailUpSpeedFraction)),
                    0.0, 1.0);
                targetPitch = _groundPitchRad - 0.005 * progress;
            }
            else if (_phaseElapsedSec < 2.0)
            {
                targetPitch = _groundPitchRad;
            }
            else
            {
                targetPitch = _groundPitchRad + 0.025;
            }

            // Prevent nose-down prop strike if entering TakeoffRoll with tail already up (e.g. touch-and-go).
            double maxTailUpElev = (!_tricycle && pitch < 0.08) ? 0.55 : 0.0;
            elevator = DeterministicMath.Clamp((targetPitch - pitch) * 8.0 - pitchRate * 1.5, -0.55, maxTailUpElev);
        }

        // Transition to InitialClimb once safely airborne and climbing.
        if (!telemetry.OnGround && agl >= 14.0 && vel.Z > 0.8 && speed >= rotateSpeed * 0.94)
        {
            TransitionTo(ref plan, AirTrafficPhase.InitialClimb);
        }

        return new Controls(
            Elevator: elevator,
            Aileron: aileron,
            Rudder: rudder,
            Throttle: throttle,
            Flaps: _definition.Takeoff.Flaps,
            GearDown: 1.0,
            Radiator: 0.6,
            Mixture: 0.9,
            TailwheelLock: telemetry.OnGround);
    }

    private Controls ComputeInitialClimb(
        AircraftState state,
        FlightTelemetry telemetry,
        in AirfieldRunwayPlacement depRunway,
        in AirfieldRunwayPlacement arrRunway,
        ref AirTrafficPlanRecord plan,
        Vec3 pos,
        Vec3 vel,
        double heading,
        double pitch,
        double bank,
        double horizSpeed,
        double airspeed,
        double agl,
        double dt)
    {
        double gearDown = (_hasRetractableGear && agl >= 25.0) ? 0.0 : 1.0;
        double flaps = (agl >= 55.0 && airspeed >= _definition.Takeoff.RotateSpeedMs * 1.12)
            ? 0.0
            : _definition.Takeoff.Flaps;

        double climbSpeedTarget = DeterministicMath.Max(
            _definition.Takeoff.RotateSpeedMs * 1.28,
            plan.CruiseSpeedMs * 0.78);
        double speedMargin = DeterministicMath.Clamp((airspeed - _vStallCleanMs * 1.12) / 14.0, 0.0, 1.0);
        double desiredGamma = 0.045 + 0.075 * speedMargin;
        double actualGamma = DeterministicMath.Atan2(vel.Z, DeterministicMath.Max(horizSpeed, 20.0));

        // Hold runway heading cleanly during initial climb-out.
        double headingError = NormalizeAngle(depRunway.GridHeadingRad - heading);
        double desiredBank = DeterministicMath.Clamp(headingError * 1.1, -0.18, 0.18);

        double throttle = _isDirectThrust ? 0.90 : 1.0;
        if (airspeed > climbSpeedTarget + 14.0)
        {
            throttle = 0.85;
        }

        ComputeAttitudeControls(
            state, telemetry, pitch, bank, desiredBank, actualGamma, desiredGamma,
            dt, out double elevator, out double aileron, out double rudder);

        // Release to PatternEntry (circuit) or Cruise (point-to-point) once clear of departure altitude.
        ProjectOntoRunway(in depRunway, pos, vel, out double along, out _, out _);
        double releaseAgl = plan.MissionKind == AirTrafficMissionKind.TrainingCircuit
            ? AirTrafficPlanner.ClimbReleaseAglMeters
            : 240.0;
        if (agl >= releaseAgl && along >= depRunway.LengthMeters * 0.35 && gearDown <= 0.01)
        {
            if (plan.MissionKind == AirTrafficMissionKind.TrainingCircuit)
            {
                TransitionTo(ref plan, AirTrafficPhase.PatternEntry);
            }
            else
            {
                TransitionTo(ref plan, AirTrafficPhase.Cruise);
            }
        }
        else if (plan.MissionKind == AirTrafficMissionKind.TrainingCircuit && agl >= 280.0)
        {
            TransitionTo(ref plan, AirTrafficPhase.PatternEntry);
        }

        _ = arrRunway;
        _ = pitch;
        return new Controls(
            Elevator: elevator,
            Aileron: aileron,
            Rudder: rudder,
            Throttle: throttle,
            Flaps: flaps,
            GearDown: gearDown,
            Radiator: 0.65,
            Mixture: 0.9);
    }

    private Controls ComputeCruiseOrDescent(
        AircraftState state,
        FlightTelemetry telemetry,
        in AirfieldRunwayPlacement arrRunway,
        ref AirTrafficPlanRecord plan,
        IGroundSurface ground,
        Vec3 pos,
        Vec3 vel,
        double heading,
        double pitch,
        double bank,
        double horizSpeed,
        double airspeed,
        bool isDescent,
        double dt)
    {
        AirTrafficPlanner.ComputePatternWaypoint(
            in arrRunway,
            plan.Arrival.RightHandPattern,
            plan.GroundElevationArrM,
            AirTrafficPhase.PatternEntry,
            out double wpE,
            out double wpN,
            out double patternAlt);

        double dx = wpE - pos.X;
        double dy = wpN - pos.Y;
        double dist = DeterministicMath.Sqrt(dx * dx + dy * dy);

        // Terrain lookahead safety (no hardcoded 300 m MSL floor; purely terrain-relative!).
        double lookDist = DeterministicMath.Max(800.0, airspeed * 10.0);
        double lookE = pos.X + DeterministicMath.Sin(heading) * lookDist;
        double lookN = pos.Y + DeterministicMath.Cos(heading) * lookDist;
        double ldx = lookE - _cachedLookE;
        double ldy = lookN - _cachedLookN;
        if (double.IsNaN(_cachedLookE) || _lookCacheAge >= 24 || ldx * ldx + ldy * ldy > 400.0)
        {
            _cachedLookGroundZ = ground.HeightAt(lookE, lookN);
            _cachedLookE = lookE;
            _cachedLookN = lookN;
            _lookCacheAge = 0;
        }
        else
        {
            _lookCacheAge++;
        }
        double terrainFloor = DeterministicMath.Max(_cachedGroundZ, _cachedLookGroundZ) + 150.0;

        double targetAlt;
        double targetSpeed;
        if (!isDescent)
        {
            targetAlt = DeterministicMath.Max(plan.CruiseAltitudeMsl, terrainFloor);
            targetSpeed = plan.CruiseSpeedMs;
            if (dist <= 12_000.0)
            {
                TransitionTo(ref plan, AirTrafficPhase.Descent);
            }
        }
        else
        {
            double frac = DeterministicMath.Clamp((dist - 1_500.0) / 10_500.0, 0.0, 1.0);
            double descentAlt = patternAlt + (plan.CruiseAltitudeMsl - patternAlt) * frac;
            targetAlt = DeterministicMath.Max(descentAlt, terrainFloor);
            targetSpeed = plan.CruiseSpeedMs * 0.84;
            if (dist <= 1_800.0)
            {
                TransitionTo(ref plan, AirTrafficPhase.Downwind);
            }
        }

        double trackHeading = horizSpeed > 10.0 ? DeterministicMath.Atan2(vel.X, vel.Y) : heading;
        double desiredHeading = dist > 1.0 ? DeterministicMath.Atan2(dx, dy) : trackHeading;
        double headingError = NormalizeAngle(desiredHeading - trackHeading);
        double desiredBank = DeterministicMath.Clamp(headingError * 1.30, -MaxCruiseBankRad, MaxCruiseBankRad);

        double altErr = targetAlt - pos.Z;
        double desiredVz = DeterministicMath.Clamp(altErr * 0.10, -5.5, plan.ClimbRateMs);
        double desiredGamma = DeterministicMath.Atan2(desiredVz, DeterministicMath.Max(horizSpeed, 25.0));
        double actualGamma = DeterministicMath.Atan2(vel.Z, DeterministicMath.Max(horizSpeed, 25.0));

        ComputeAttitudeControls(
            state, telemetry, pitch, bank, desiredBank, actualGamma, desiredGamma,
            dt, out double elevator, out double aileron, out double rudder);
        double throttle = ComputeSpeedThrottle(airspeed, targetSpeed, dt, minThrottle: 0.18, maxThrottle: 0.90);

        _ = pitch;
        return new Controls(
            Elevator: elevator,
            Aileron: aileron,
            Rudder: rudder,
            Throttle: throttle,
            Flaps: 0.0,
            GearDown: _hasRetractableGear ? 0.0 : 1.0,
            Radiator: 0.5,
            Mixture: 0.88);
    }

    private Controls ComputePatternLeg(
        AircraftState state,
        FlightTelemetry telemetry,
        in AirfieldRunwayPlacement arrRunway,
        ref AirTrafficPlanRecord plan,
        Vec3 pos,
        Vec3 vel,
        double heading,
        double pitch,
        double bank,
        double horizSpeed,
        double airspeed,
        double agl,
        bool arrivalRunwayOccupied,
        double dt)
    {
        AirTrafficPlanner.ComputePatternWaypoint(
            in arrRunway,
            plan.Arrival.RightHandPattern,
            plan.GroundElevationArrM,
            plan.Phase,
            out double wpE,
            out double wpN,
            out double wpAlt);

        double dx = wpE - pos.X;
        double dy = wpN - pos.Y;
        double dist = DeterministicMath.Sqrt(dx * dx + dy * dy);

        // Smooth lead turn into the next pattern leg so we don't overshoot final centerline.
        double captureRadius = plan.Phase == AirTrafficPhase.Base ? 380.0 : 320.0;
        double targetSpeed;
        double targetGear = _hasRetractableGear ? 0.0 : 1.0;
        double targetFlaps = 0.0;

        if (plan.Phase == AirTrafficPhase.PatternEntry)
        {
            targetSpeed = DeterministicMath.Max(_vRefMs * 1.28, plan.CruiseSpeedMs * 0.78);
            if (dist <= captureRadius)
            {
                TransitionTo(ref plan, AirTrafficPhase.Downwind);
            }
        }
        else if (plan.Phase == AirTrafficPhase.Downwind)
        {
            targetSpeed = DeterministicMath.Max(_vRefMs * 1.18, plan.CruiseSpeedMs * 0.72);
            ProjectOntoRunway(in arrRunway, pos, vel, out double along, out _, out _);
            double halfLen = arrRunway.LengthMeters * 0.5;
            // Begin gentle pattern descent once abeam the threshold; keep clean flaps until Base.
            if (along < -halfLen * 0.2)
            {
                double descFrac = DeterministicMath.Clamp((-halfLen * 0.2 - along) / (halfLen * 0.8 + AirTrafficPlanner.PatternBaseExtensionMeters), 0.0, 1.0);
                wpAlt = plan.GroundElevationArrM + (AirTrafficPlanner.PatternAglMeters - descFrac * 90.0);
                if (airspeed <= _safeVleMs)
                {
                    targetGear = 1.0;
                }
            }
            if (dist <= captureRadius || along <= -(halfLen + AirTrafficPlanner.PatternBaseExtensionMeters))
            {
                // If runway is occupied, extend downwind slightly instead of turning onto final over conflict.
                if (arrivalRunwayOccupied && _phaseElapsedSec < 45.0)
                {
                    wpE -= arrRunway.FwdE * 800.0;
                    wpN -= arrRunway.FwdN * 800.0;
                    dx = wpE - pos.X;
                    dy = wpN - pos.Y;
                    dist = DeterministicMath.Sqrt(dx * dx + dy * dy);
                }
                else
                {
                    TransitionTo(ref plan, AirTrafficPhase.Base);
                }
            }
        }
        else
        {
            // Base leg: slow gently to 1.12 * Vref at 165 m AGL (matches 3 deg glideslope at base-to-final intercept).
            targetSpeed = _vRefMs * 1.12;
            wpAlt = plan.GroundElevationArrM + 165.0;
            if (airspeed <= _safeVleMs)
            {
                targetGear = 1.0;
            }
            if (airspeed <= _safeVfeMs)
            {
                targetFlaps = 0.35;
            }

            ProjectOntoRunway(in arrRunway, pos, vel, out _, out double across, out _);
            // Kinematic lead-turn radius matched directly to the FinalApproach bank limit and roll-in lag.
            double rollAuthority = DeterministicMath.Clamp((_approachMaxRollRateRadS - 0.12) / 0.15, 0.0, 1.0);
            double turnBank = 0.28 + 0.16 * rollAuthority;
            double baseBankTan = DeterministicMath.Sin(turnBank) / DeterministicMath.Cos(turnBank);
            double turnRadius = horizSpeed * horizSpeed / (9.80665 * baseBankTan);
            double rollInDist = horizSpeed * DeterministicMath.Clamp(0.16 / _approachMaxRollRateRadS, 0.25, 1.4);
            double turnLead = DeterministicMath.Clamp(turnRadius * 0.98 + rollInDist, 280.0, 1_450.0);
            if (dist <= captureRadius || DeterministicMath.Abs(across) <= turnLead)
            {
                TransitionTo(ref plan, AirTrafficPhase.FinalApproach);
            }
        }

        double trackHeading = horizSpeed > 10.0 ? DeterministicMath.Atan2(vel.X, vel.Y) : heading;
        double desiredHeading = dist > 1.0 ? DeterministicMath.Atan2(dx, dy) : trackHeading;
        double headingError = NormalizeAngle(desiredHeading - trackHeading);
        double desiredBank = DeterministicMath.Clamp(headingError * 1.45, -MaxPatternBankRad, MaxPatternBankRad);

        double altErr = wpAlt - pos.Z;
        double desiredVz = DeterministicMath.Clamp(altErr * 0.16, -4.2, DeterministicMath.Max(4.0, plan.ClimbRateMs));
        if (agl < 140.0)
        {
            desiredVz = DeterministicMath.Max(desiredVz, 1.5);
        }
        double desiredGamma = DeterministicMath.Atan2(desiredVz, DeterministicMath.Max(horizSpeed, 22.0));
        double actualGamma = DeterministicMath.Atan2(vel.Z, DeterministicMath.Max(horizSpeed, 22.0));

        ComputeAttitudeControls(
            state, telemetry, pitch, bank, desiredBank, actualGamma, desiredGamma,
            dt, out double elevator, out double aileron, out double rudder);
        double throttle = ComputeSpeedThrottle(airspeed, targetSpeed, dt, minThrottle: agl < 150.0 ? 0.35 : 0.10, maxThrottle: 0.90);

        _ = agl;
        _ = pitch;
        return new Controls(
            Elevator: elevator,
            Aileron: aileron,
            Rudder: rudder,
            Throttle: throttle,
            Flaps: targetFlaps,
            GearDown: targetGear,
            Radiator: 0.55,
            Mixture: 0.9);
    }

}
