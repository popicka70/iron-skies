using IronSkies.FlightModel.Aero;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Traffic;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Control;

public sealed partial class AirTrafficPilot
{
    private Controls ComputeFinalApproach(
        AircraftState state,
        FlightTelemetry telemetry,
        in AirfieldRunwayPlacement rwy,
        ref AirTrafficPlanRecord plan,
        IGroundSurface ground,
        Vec3 pos,
        Vec3 vel,
        double heading,
        double pitch,
        double bank,
        double horizSpeed,
        double airspeed,
        double agl,
        double wheelAgl,
        bool arrivalRunwayOccupied,
        double dt)
    {
        ProjectOntoRunway(in rwy, pos, vel, out double along, out double across, out double crossRate);
        double halfLen = rwy.LengthMeters * 0.5;
        double tdzAlong = -halfLen + AirTrafficPlanner.TouchdownZoneOffsetMeters;
        double distToTdz = tdzAlong - along;

        // Automatic go-around if runway is occupied, misaligned on short final (< 400 m to threshold & < 40 m AGL), or overshot midpoint.
        bool conflictGoAround = arrivalRunwayOccupied && distToTdz < 2_200.0 && agl < 180.0;
        bool unstableGoAround = (distToTdz < 550.0 && agl < 40.0 && DeterministicMath.Abs(across) > 35.0)
            || (agl < 40.0 && along > 0.0);
        if (conflictGoAround || unstableGoAround)
        {
            return InitiateGoAround(ref plan);
        }

        // Sample graded runway deck along current longitudinal position for accurate glideslope height.
        double clampedAlong = DeterministicMath.Clamp(along, -halfLen, halfLen);
        double deckE = rwy.CenterEast + rwy.FwdE * clampedAlong;
        double deckN = rwy.CenterNorth + rwy.FwdN * clampedAlong;
        double deckZ = ground.HeightAt(deckE, deckN);
        double runwayWheelAgl = pos.Z - deckZ - _gearHeightM;

        if (telemetry.OnGround)
        {
            RecordTouchdown(vel.Z);
            TransitionTo(ref plan, AirTrafficPhase.Rollout);
            return ComputeRollout(state, telemetry, in rwy, ref plan, pos, vel, heading, pitch, bank, airspeed, dt);
        }

        double flareTrigger = DeterministicMath.Clamp(
            FlareTriggerWheelAglM + (_vRefMs - 40.0) * 0.28,
            11.0,
            17.0);
        if (runwayWheelAgl <= flareTrigger && distToTdz <= 700.0 && along < halfLen - 200.0)
        {
            TransitionTo(ref plan, AirTrafficPhase.Flare);
            return ComputeFlare(
                state, telemetry, in rwy, ref plan, ground,
                pos, vel, heading, pitch, bank, horizSpeed, airspeed, runwayWheelAgl, arrivalRunwayOccupied, dt);
        }

        // Pure-pursuit localizer guidance on GROUND TRACK: aims at a speed-scaled carrot point on
        // the extended centerline so sideslip/crosswind/prop torque never causes lateral drift.
        double trackHeading = horizSpeed > 10.0 ? DeterministicMath.Atan2(vel.X, vel.Y) : heading;
        double rwyAlignErr = NormalizeAngle(rwy.GridHeadingRad - trackHeading);
        if (DeterministicMath.Abs(across) < 80.0 && DeterministicMath.Abs(rwyAlignErr) < 0.25)
        {
            _crossTrackIntegral = DeterministicMath.Clamp(_crossTrackIntegral + across * dt * 0.0005, -0.10, 0.10);
        }
        // Scale localizer bandwidth by the aircraft's steady-state approach roll rate (first-principles aero):
        // slow-rolling wide-span transports (C-47, Ju 52/3m) get wider look-ahead and gentler bank so phase margin > 55 deg.
        double rollAuthority = DeterministicMath.Clamp((_approachMaxRollRateRadS - 0.12) / 0.15, 0.0, 1.0);
        double lookAheadSec = 14.5 - 7.0 * rollAuthority;
        double lookAheadM = DeterministicMath.Clamp(horizSpeed * lookAheadSec, 320.0, 680.0);
        double maxIntercept = 0.38 + 0.17 * rollAuthority;
        double interceptAngle = DeterministicMath.Clamp(
            DeterministicMath.Atan2(-across, lookAheadM) - _crossTrackIntegral,
            -maxIntercept,
            maxIntercept);
        double desiredHeading = NormalizeAngle(rwy.GridHeadingRad + interceptAngle);
        double headingError = NormalizeAngle(desiredHeading - trackHeading);
        double farBankMax = 0.28 + 0.16 * rollAuthority;
        double midBankMax = 0.20 + 0.10 * rollAuthority;
        double bankLimit = runwayWheelAgl < 20.0 ? 0.12
            : (runwayWheelAgl < 55.0 ? midBankMax : farBankMax);
        double hdgToBankGain = 0.72 + 0.53 * rollAuthority;
        double desiredBank = DeterministicMath.Clamp(headingError * hdgToBankGain, -bankLimit, bankLimit);

        // 3.0 deg glideslope aiming at TDZ + gear height (gentle descent cap prevents diving through glideslope).
        double gsAlt = deckZ + _gearHeightM + DeterministicMath.Max(0.0, distToTdz) * GlideslopeTan;
        double altErr = gsAlt - pos.Z;
        double minApproachGamma = runwayWheelAgl < 65.0 ? -0.068 : -0.088;
        double desiredGamma = DeterministicMath.Clamp(-GlideslopeRad + altErr * 0.0034, minApproachGamma, 0.065);
        double actualGamma = DeterministicMath.Atan2(vel.Z, DeterministicMath.Max(horizSpeed, 20.0));
        if (runwayWheelAgl < 50.0 && _gammaIntegral < -0.04)
        {
            _gammaIntegral = -0.04;
        }

        // Gentle speed taper toward Vref on short final.
        double speedBlend = DeterministicMath.Clamp((runwayWheelAgl - 15.0) / 100.0, 0.0, 1.0);
        double targetSpeed = _vRefMs * (0.98 + 0.07 * speedBlend);
        double targetGear = airspeed <= _safeVleMs ? 1.0 : (_hasRetractableGear ? 0.0 : 1.0);
        double targetFlaps = airspeed <= _safeVfeMs
            ? (runwayWheelAgl < 145.0 ? 1.0 : 0.5)
            : 0.0;

        ComputeAttitudeControls(
            state, telemetry, pitch, bank, desiredBank, actualGamma, desiredGamma,
            dt, out double elevator, out double aileron, out double rudder);
        double minFinalThrottle = altErr > 20.0 ? 0.35 : 0.04;
        double throttle = ComputeSpeedThrottle(airspeed, targetSpeed, dt, minThrottle: minFinalThrottle, maxThrottle: 0.90);

        _ = wheelAgl;
        return new Controls(
            Elevator: elevator,
            Aileron: aileron,
            Rudder: rudder,
            Throttle: throttle,
            Flaps: targetFlaps,
            GearDown: targetGear,
            Radiator: 0.6,
            Mixture: 0.9);
    }

    private Controls ComputeFlare(
        AircraftState state,
        FlightTelemetry telemetry,
        in AirfieldRunwayPlacement rwy,
        ref AirTrafficPlanRecord plan,
        IGroundSurface ground,
        Vec3 pos,
        Vec3 vel,
        double heading,
        double pitch,
        double bank,
        double horizSpeed,
        double airspeed,
        double wheelAgl,
        bool arrivalRunwayOccupied,
        double dt)
    {
        ProjectOntoRunway(in rwy, pos, vel, out double along, out double across, out double crossRate);
        double halfLen = rwy.LengthMeters * 0.5;

        if (arrivalRunwayOccupied || along > halfLen * 0.45 || DeterministicMath.Abs(across) > 38.0)
        {
            return InitiateGoAround(ref plan);
        }

        if (telemetry.OnGround)
        {
            RecordTouchdown(vel.Z);
            TransitionTo(ref plan, AirTrafficPhase.Rollout);
            return ComputeRollout(state, telemetry, in rwy, ref plan, pos, vel, heading, pitch, bank, airspeed, dt);
        }

        double clampedAlong = DeterministicMath.Clamp(along, -halfLen, halfLen);
        double deckZ = ground.HeightAt(
            rwy.CenterEast + rwy.FwdE * clampedAlong,
            rwy.CenterNorth + rwy.FwdN * clampedAlong);
        double rwyWheelAgl = DeterministicMath.Max(0.0, pos.Z - deckZ - _gearHeightM);

        // Wings level, align nose smoothly with runway centerline.
        double desiredHeading = NormalizeAngle(
            rwy.GridHeadingRad - DeterministicMath.Clamp(across * 0.008 + crossRate * 0.04, -0.10, 0.10));
        double hdgErr = NormalizeAngle(desiredHeading - heading);
        double aileron = DeterministicMath.Clamp(-bank * 5.5 - state.AngularVelocityBody.X * 1.1, -0.8, 0.8);
        double rudder = DeterministicMath.Clamp(hdgErr * 3.5 - state.AngularVelocityBody.Z * 1.5, -0.8, 0.8);

        // Smooth sink-rate arrest: -1.8 m/s at flare entry down to -0.45 m/s at touchdown.
        double flareSpan = DeterministicMath.Clamp(
            FlareTriggerWheelAglM + (_vRefMs - 40.0) * 0.28,
            11.0,
            17.0);
        double targetVz = -DeterministicMath.Clamp(0.45 + rwyWheelAgl * (1.35 / flareSpan), 0.45, 1.9);
        double targetGamma = DeterministicMath.Atan2(targetVz, DeterministicMath.Max(horizSpeed, 18.0));
        double actualGamma = DeterministicMath.Atan2(vel.Z, DeterministicMath.Max(horizSpeed, 18.0));

        // Guarantee positive nose-up flare pitch on tricycles so main wheels touch before nosewheel;
        // for taildraggers keep only a gentle prop-clearance floor so high-lift transports don't balloon in ground effect.
        double minFlarePitch = _tricycle
            ? 3.5 * DeterministicMath.DegToRad
            : 1.0 * DeterministicMath.DegToRad;
        double maxFlarePitch = _tricycle
            ? 8.5 * DeterministicMath.DegToRad
            : DeterministicMath.Max(_staticGroundPitchRad, 10.0 * DeterministicMath.DegToRad);

        double gammaErr = targetGamma - actualGamma;
        _gammaIntegral = DeterministicMath.Clamp(_gammaIntegral + gammaErr * dt * 2.2, -0.10, 0.45);
        double elevator = DeterministicMath.Clamp(
            gammaErr * 8.5 + _gammaIntegral * 3.2 - state.AngularVelocityBody.Y * 0.85,
            -0.35,
            0.98);
        if (rwyWheelAgl < 8.0 && pitch < minFlarePitch)
        {
            double pitchFloorCmd = (minFlarePitch - pitch) * 5.0 - state.AngularVelocityBody.Y * 0.8;
            elevator = DeterministicMath.Clamp(DeterministicMath.Max(elevator, pitchFloorCmd), -0.35, 0.98);
        }
        if (pitch > maxFlarePitch)
        {
            elevator = DeterministicMath.Min(elevator, (maxFlarePitch - pitch) * 4.5 - state.AngularVelocityBody.Y * 0.8);
        }

        // Progressive throttle bleed through flare:
        // Heavy tricycles bleed throttle smoothly to prevent heavy-prop drag pancakes;
        // light/clean taildraggers bleed rapidly to idle below 6 m so ground effect does not cause ballooning.
        double flareFrac = DeterministicMath.Clamp((rwyWheelAgl - 2.0) / DeterministicMath.Max(4.0, flareSpan - 2.0), 0.0, 1.0);
        double throttle = _tricycle ? flareFrac * 0.28 : flareFrac * 0.12;
        if (vel.Z > -0.35 && rwyWheelAgl < flareSpan && airspeed > _vStallFlappedMs * 1.06)
        {
            throttle = 0.0;
        }
        if (airspeed < _vStallFlappedMs * 1.05 && rwyWheelAgl > 1.8)
        {
            throttle = DeterministicMath.Max(throttle, 0.28);
        }
        if (vel.Z < -2.2 && rwyWheelAgl > 0.6)
        {
            throttle = DeterministicMath.Max(throttle, 0.44);
        }

        _ = wheelAgl;
        return new Controls(
            Elevator: elevator,
            Aileron: aileron,
            Rudder: rudder,
            Throttle: throttle,
            Flaps: 1.0,
            GearDown: 1.0,
            Radiator: 0.6,
            Mixture: 0.9);
    }

    private Controls ComputeRollout(
        AircraftState state,
        FlightTelemetry telemetry,
        in AirfieldRunwayPlacement rwy,
        ref AirTrafficPlanRecord plan,
        Vec3 pos,
        Vec3 vel,
        double heading,
        double pitch,
        double bank,
        double airspeed,
        double dt)
    {
        ProjectOntoRunway(in rwy, pos, vel, out double along, out double across, out double crossRate);

        double desiredHeading = NormalizeAngle(
            rwy.GridHeadingRad - DeterministicMath.Clamp(across * 0.015 + crossRate * 0.05, -0.18, 0.18));
        double hdgErr = NormalizeAngle(desiredHeading - heading);
        double aileron = DeterministicMath.Clamp(-bank * 4.5 - state.AngularVelocityBody.X * 0.9, -0.6, 0.6);
        double rudder = DeterministicMath.Clamp(hdgErr * 4.8 - state.AngularVelocityBody.Z * 2.4, -0.95, 0.95);

        // Touch-and-go cycle for training circuits: stabilize briefly on wheels, reset flaps, ramp throttle into TakeoffRoll!
        if (plan.TouchAndGo)
        {
            if (_phaseElapsedSec >= TouchAndGoRollSeconds)
            {
                CompletedTouchAndGoCount++;
                TransitionTo(ref plan, AirTrafficPhase.TakeoffRoll);
                _groundPitchRad = DeterministicMath.Clamp(pitch, 0.04, _staticGroundPitchRad);
                _groundPitchCaptured = true;
                _takeoffInitialAltM = pos.Z;
            }

            double tngRamp = DeterministicMath.Clamp((_phaseElapsedSec - 0.6) / 1.2, 0.0, 1.0);
            double tngThrottle = 0.20 + 0.68 * tngRamp;
            double tngElevator = _tricycle
                ? DeterministicMath.Clamp((0.03 - pitch) * 3.0 - state.AngularVelocityBody.Y * 0.8, -0.20, 0.25)
                : DeterministicMath.Clamp((DeterministicMath.Max(0.08, _staticGroundPitchRad * 0.6) - pitch) * 3.5 - state.AngularVelocityBody.Y * 0.8, 0.10, 0.45);

            return new Controls(
                Elevator: tngElevator,
                Aileron: aileron,
                Rudder: rudder,
                Throttle: tngThrottle,
                Flaps: _definition.Takeoff.Flaps,
                GearDown: 1.0,
                Radiator: 0.6,
                Brake: 0.0,
                Mixture: 0.9,
                TailwheelLock: true);
        }

        // Full-stop landing rollout: settle gently, then apply anti-nose-over progressive braking.
        double elevator;
        if (_tricycle)
        {
            double noseDownTarget = _phaseElapsedSec < 2.0
                ? (1.0 - _phaseElapsedSec * 0.5) * 3.0 * DeterministicMath.DegToRad
                : 0.0;
            elevator = DeterministicMath.Clamp(
                (noseDownTarget - pitch) * 3.0 - state.AngularVelocityBody.Y * 0.8,
                -0.35, 0.35);
        }
        else
        {
            // Taildragger: progressive back-stick as wing unloads so tail stays firmly planted under braking.
            double speedFrac = DeterministicMath.Clamp(airspeed / DeterministicMath.Max(_vRefMs, 20.0), 0.0, 1.0);
            elevator = DeterministicMath.Clamp(0.25 + (1.0 - speedFrac) * 0.55 - state.AngularVelocityBody.Y * 0.5, 0.0, 0.88);
        }

        double brake = 0.0;
        if (telemetry.OnGround && _phaseElapsedSec >= FullStopBrakeDelaySeconds)
        {
            double brakeRamp = DeterministicMath.Clamp((_phaseElapsedSec - FullStopBrakeDelaySeconds) / 2.5, 0.0, 1.0);
            double maxBrake = _tricycle ? 0.62 : 0.38;
            brake = maxBrake * brakeRamp;

            // Anti-nose-over guard for taildraggers: release brakes immediately if tail starts lifting.
            if (!_tricycle && (pitch < _staticGroundPitchRad * 0.45 || state.AngularVelocityBody.Y < -0.12))
            {
                brake = 0.0;
            }
        }

        // Differential brake assist at low taxi speeds to keep centerline straight.
        double brakeLeft = brake;
        double brakeRight = brake;
        if (airspeed < 18.0 && DeterministicMath.Abs(hdgErr) > 0.08)
        {
            double diff = DeterministicMath.Clamp(DeterministicMath.Abs(hdgErr) * 0.45, 0.0, 0.30);
            if (hdgErr < 0.0) brakeLeft = DeterministicMath.Clamp(brake + diff, 0.0, 0.75);
            else brakeRight = DeterministicMath.Clamp(brake + diff, 0.0, 0.75);
        }

        if (telemetry.OnGround && airspeed <= 6.5 && _phaseElapsedSec >= 2.0)
        {
            double halfLen = rwy.LengthMeters * 0.5;
            _vacateTargetAlongM = DeterministicMath.Clamp(along + 75.0, -halfLen + 90.0, halfLen - 110.0);
            _vacateTargetSet = true;
            TransitionTo(ref plan, AirTrafficPhase.VacateRunway);
        }

        _ = dt;
        return new Controls(
            Elevator: elevator,
            Aileron: aileron,
            Rudder: rudder,
            Throttle: 0.0,
            Flaps: 1.0,
            GearDown: 1.0,
            Radiator: 0.6,
            Brake: brake,
            BrakeLeft: brakeLeft,
            BrakeRight: brakeRight,
            Mixture: 0.85,
            TailwheelLock: airspeed > 10.0);
    }

    private Controls ComputeVacateRunway(
        AircraftState state,
        FlightTelemetry telemetry,
        in AirfieldRunwayPlacement rwy,
        ref AirTrafficPlanRecord plan,
        Vec3 pos,
        Vec3 vel,
        double heading,
        double bank,
        double airspeed,
        double dt)
    {
        ProjectOntoRunway(in rwy, pos, vel, out double along, out double across, out _);
        if (!_vacateTargetSet)
        {
            double halfLen = rwy.LengthMeters * 0.5;
            _vacateTargetAlongM = DeterministicMath.Clamp(along + 65.0, -halfLen + 90.0, halfLen - 110.0);
            _vacateTargetSet = true;
        }

        // Target clear of the 44 m strip on the west dispersal apron (across = -52 m).
        double targetE = rwy.CenterEast + rwy.FwdE * _vacateTargetAlongM + rwy.RightE * VacateAcrossTargetM;
        double targetN = rwy.CenterNorth + rwy.FwdN * _vacateTargetAlongM + rwy.RightN * VacateAcrossTargetM;
        double dx = targetE - pos.X;
        double dy = targetN - pos.Y;
        double dist = DeterministicMath.Sqrt(dx * dx + dy * dy);

        bool clearOfRunway = across <= -36.0 || dist <= 16.0 || (_phaseElapsedSec >= 24.0 && across <= -24.0);
        if (clearOfRunway)
        {
            if (airspeed < 1.2 && telemetry.OnGround)
            {
                CompletedFullStopCount++;
                TransitionTo(ref plan, AirTrafficPhase.Turnaround);
            }

            return new Controls(
                Elevator: _tricycle ? 0.0 : 0.55,
                Aileron: DeterministicMath.Clamp(-bank * 3.0, -0.4, 0.4),
                Rudder: 0.0,
                Throttle: 0.0,
                Flaps: 0.0,
                GearDown: 1.0,
                Radiator: 0.5,
                Brake: 0.55,
                Mixture: 0.85,
                TailwheelLock: true);
        }

        double desiredHdg = dist > 1.0 ? DeterministicMath.Atan2(dx, dy) : NormalizeAngle(rwy.GridHeadingRad - DeterministicMath.Pi * 0.5);
        double hdgErr = NormalizeAngle(desiredHdg - heading);
        double rudder = DeterministicMath.Clamp(hdgErr * 3.2 - state.AngularVelocityBody.Z * 1.4, -1.0, 1.0);

        double brakeLeft = 0.0;
        double brakeRight = 0.0;
        if (DeterministicMath.Abs(hdgErr) > 0.14)
        {
            double diff = DeterministicMath.Clamp(DeterministicMath.Abs(hdgErr) * 0.55, 0.10, 0.55);
            if (hdgErr < 0.0) brakeLeft = diff;
            else brakeRight = diff;
        }

        double targetTaxiSpeed = DeterministicMath.Abs(hdgErr) > 0.45 ? 3.5 : 5.5;
        double throttle = airspeed < targetTaxiSpeed
            ? DeterministicMath.Clamp(0.14 + (targetTaxiSpeed - airspeed) * 0.05, 0.08, 0.30)
            : 0.0;
        double brake = airspeed > targetTaxiSpeed + 1.5 ? 0.30 : 0.0;

        _ = dt;
        return new Controls(
            Elevator: _tricycle ? 0.0 : 0.45,
            Aileron: DeterministicMath.Clamp(-bank * 3.0, -0.4, 0.4),
            Rudder: rudder,
            Throttle: throttle,
            Flaps: 0.0,
            GearDown: 1.0,
            Radiator: 0.6,
            Brake: brake,
            BrakeLeft: DeterministicMath.Max(brake, brakeLeft),
            BrakeRight: DeterministicMath.Max(brake, brakeRight),
            Mixture: 0.85,
            TailwheelLock: false);
    }

    private Controls InitiateGoAround(ref AirTrafficPlanRecord plan)
    {
        GoAroundCount++;
        // Ensure training/ferry aircraft re-enters pattern after go-around climb.
        plan.Departure = plan.Arrival;
        plan.GroundElevationDepM = plan.GroundElevationArrM;
        TransitionTo(ref plan, AirTrafficPhase.InitialClimb);
        return new Controls(
            Elevator: 0.30,
            Aileron: 0.0,
            Rudder: 0.0,
            Throttle: _isDirectThrust ? 0.90 : 1.0,
            Flaps: _definition.Takeoff.Flaps,
            GearDown: _hasRetractableGear ? 0.0 : 1.0,
            Radiator: 0.7,
            Mixture: 0.95);
    }

    private void ComputeAttitudeControls(
        AircraftState state,
        FlightTelemetry telemetry,
        double pitch,
        double bank,
        double desiredBank,
        double actualGamma,
        double desiredGamma,
        double dt,
        out double elevator,
        out double aileron,
        out double rudder)
    {
        double gammaErr = desiredGamma - actualGamma;
        _gammaIntegral = DeterministicMath.Clamp(_gammaIntegral + gammaErr * dt * 0.8, -0.18, 0.25);

        // Compensate lift loss in banked turns so pattern turns hold altitude cleanly.
        double cosBank = DeterministicMath.Max(0.75, DeterministicMath.Cos(bank));
        double turnPitchBoost = (1.0 / cosBank - 1.0) * 0.30;

        elevator = DeterministicMath.Clamp(
            gammaErr * 3.2 + _gammaIntegral * 1.4 + turnPitchBoost - state.AngularVelocityBody.Y * 0.70,
            -0.65,
            0.80);

        // Angle-of-attack stall guard.
        double stallGuardAlpha = _definition.AlphaStallRad * 0.78;
        if (telemetry.AlphaRad > stallGuardAlpha)
        {
            elevator = DeterministicMath.Min(elevator, (stallGuardAlpha - telemetry.AlphaRad) * 3.0);
        }

        // Cascaded roll-rate control with strong rate damping + gentle trim integral (eliminates
        // S-turn phase-lag oscillation on high-roll-inertia transports like Ju 52/3m and C-47).
        double bankErr = desiredBank - bank;
        double desiredRollRate = DeterministicMath.Clamp(bankErr * 1.8, -0.55, 0.55);
        double rollRateErr = desiredRollRate - state.AngularVelocityBody.X;
        double qGain = DeterministicMath.Clamp(4_500.0 / DeterministicMath.Max(telemetry.DynamicPressurePa, 400.0), 0.55, 2.2);
        _bankIntegral = DeterministicMath.Clamp(_bankIntegral + rollRateErr * dt * 0.45 * qGain, -0.35, 0.35);
        aileron = DeterministicMath.Clamp(
            rollRateErr * 1.65 * qGain + _bankIntegral,
            -0.95,
            0.95);

        // Coordinated sideslip-zeroing rudder with yaw-rate damping (matches FlightAssist sign convention).
        double speed = DeterministicMath.Max(telemetry.SpeedMs, 15.0);
        double coordinatedYawRate = Isa.Gravity * DeterministicMath.Sin(bank) * DeterministicMath.Cos(pitch) / speed;
        double yawError = coordinatedYawRate - state.AngularVelocityBody.Z;
        double slip = DeterministicMath.Clamp(telemetry.BetaRad, -0.35, 0.35);
        _headingIntegral = DeterministicMath.Clamp(_headingIntegral + slip * 1.2 * dt, -0.55, 0.55);
        rudder = DeterministicMath.Clamp(slip * 1.8 + yawError * 0.75 + _headingIntegral, -0.85, 0.85);
    }

    private double ComputeSpeedThrottle(
        double airspeed,
        double targetSpeed,
        double dt,
        double minThrottle,
        double maxThrottle)
    {
        double speedErr = targetSpeed - airspeed;
        _throttleIntegral = DeterministicMath.Clamp(_throttleIntegral + speedErr * dt * 0.014, -0.35, 0.40);
        return DeterministicMath.Clamp(0.54 + speedErr * 0.028 + _throttleIntegral, minThrottle, maxThrottle);
    }

    private void RecordTouchdown(double vz)
    {
        HasTouchedDown = true;
        LastTouchdownSinkRateMs = DeterministicMath.Max(0.0, -vz);
    }

    private void TransitionTo(ref AirTrafficPlanRecord plan, AirTrafficPhase next)
    {
        plan.Phase = next;
        plan.PhaseTimerSec = 0.0;
        _phaseElapsedSec = 0.0;
        _bankIntegral = 0.0;
        _headingIntegral = 0.0;
        _crossTrackIntegral = 0.0;
        if (next == AirTrafficPhase.TakeoffRoll)
        {
            _groundPitchCaptured = false;
        }
        if (next != AirTrafficPhase.VacateRunway)
        {
            _vacateTargetSet = false;
        }
    }

    private static void ProjectOntoRunway(
        in AirfieldRunwayPlacement rwy,
        Vec3 pos,
        Vec3 vel,
        out double along,
        out double across,
        out double crossRate)
    {
        double de = pos.X - rwy.CenterEast;
        double dn = pos.Y - rwy.CenterNorth;
        along = de * rwy.FwdE + dn * rwy.FwdN;
        across = de * rwy.RightE + dn * rwy.RightN;
        crossRate = vel.X * rwy.RightE + vel.Y * rwy.RightN;
    }

    private static double ComputeStallSpeedMs(AircraftDefinition d, double flaps)
    {
        double clMax = 0.2;
        for (int i = 0; i <= 100; i++)
        {
            double alphaRad = (i * 0.25) * DeterministicMath.DegToRad;
            double cl = AeroModel.LiftCoefficient(d, alphaRad, 0.0, flaps);
            if (cl > clMax)
            {
                clMax = cl;
            }
        }

        double wingArea = DeterministicMath.Max(d.WingAreaM2, 1.0);
        return DeterministicMath.Sqrt(2.0 * d.MassKg * Isa.Gravity / (Isa.SeaLevelDensityKgM3 * wingArea * clMax));
    }

    private static bool ComputeGearGeometry(
        AircraftDefinition d,
        out bool hasRetractableGear,
        out double gearHeightM,
        out double staticGroundPitchRad)
    {
        hasRetractableGear = false;
        gearHeightM = 1.6;
        double maxZ = 0.0;
        double sumMainX = 0.0;
        double sumMainZ = 0.0;
        int mainCount = 0;

        for (int i = 0; i < d.GearLegs.Length; i++)
        {
            GearLeg leg = d.GearLegs[i];
            if (leg.Retractable)
            {
                hasRetractableGear = true;
            }
            if (leg.ContactBody.Z > maxZ)
            {
                maxZ = leg.ContactBody.Z;
            }
            if (leg.IsMainLeg)
            {
                sumMainX += leg.ContactBody.X;
                sumMainZ += leg.ContactBody.Z;
                mainCount++;
            }
        }

        if (maxZ > 0.2)
        {
            gearHeightM = maxZ;
        }

        double mainX = mainCount > 0 ? sumMainX / mainCount : 0.0;
        double mainZ = mainCount > 0 ? sumMainZ / mainCount : maxZ;

        GearLeg? nose = null;
        GearLeg? tail = null;
        for (int i = 0; i < d.GearLegs.Length; i++)
        {
            GearLeg leg = d.GearLegs[i];
            if (!leg.IsMainLeg && leg.ContactBody.X > mainX + 0.3)
            {
                if (nose is null || leg.ContactBody.X > nose.ContactBody.X)
                {
                    nose = leg;
                }
            }
            else if (!leg.IsMainLeg && leg.ContactBody.X < mainX - 0.3)
            {
                if (tail is null || leg.ContactBody.X < tail.ContactBody.X)
                {
                    tail = leg;
                }
            }
        }

        if (nose is not null)
        {
            staticGroundPitchRad = DeterministicMath.Atan2(
                nose.ContactBody.Z - mainZ,
                nose.ContactBody.X - mainX);
            return true;
        }

        staticGroundPitchRad = tail is not null
            ? DeterministicMath.Atan2(mainZ - tail.ContactBody.Z, mainX - tail.ContactBody.X)
            : 0.16;
        return false;
    }

    private static double NormalizeAngle(double angle)
    {
        while (angle > DeterministicMath.Pi) angle -= DeterministicMath.TwoPi;
        while (angle < -DeterministicMath.Pi) angle += DeterministicMath.TwoPi;
        return angle;
    }
}
