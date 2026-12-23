using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Vehicles;

/// <summary>Snapshot of one derailed railcar's analytic motion state (zero RigidBody3D).</summary>
public struct DerailedCarState
{
    public bool Active;
    public bool Resting;
    public double BaseEastM;
    public double BaseNorthM;
    public double BaseElevM;
    public double OffsetEastM;
    public double OffsetNorthM;
    public double OffsetUpM;
    public double VelEastMs;
    public double VelNorthMs;
    public double VelUpMs;
    public double YawRad;
    public double YawRateRadS;
    public double RollRad;
    public double RollRateRadS;
    public double PitchRad;
    public double AgeSeconds;

    public readonly double WorldEastM => BaseEastM + OffsetEastM;
    public readonly double WorldNorthM => BaseNorthM + OffsetNorthM;
    public readonly double WorldElevM => BaseElevM + OffsetUpM;
}

/// <summary>
/// Analytic, deterministic coupler-split, jackknife, lateral-slide, and slope-aware
/// rollover solver for derailed railway cars (Spec 0063, ADR-0033).
/// Uses only <c>double</c>, <see cref="DeterministicMath"/>, and <see cref="DeterministicRandom"/>
/// — zero Godot <c>RigidBody3D</c>, zero heap allocations.
/// </summary>
public static class DerailmentSolver
{
    public const double GravityMs2 = 9.80665;
    public const double LongitudinalPloughMu = 1.25;
    public const double LateralPloughMu = 1.85;
    public const double RolledBodyFrictionMu = 2.20;
    public const double SlopeSampleDeltaM = 2.0;
    public const double RestingSpeedThresholdMs = 0.22;
    public const double RestingAngularThresholdRadS = 0.06;
    public const double MaxRollRad = DeterministicMath.Pi; // Allows 90 deg side rest or up to 180 deg partial tumble

    /// <summary>
    /// Initializes a derailed car's analytic trajectory with seeded jackknife yaw,
    /// lateral slide impulse, and optional rollover rate scaled by speed/blast.
    /// </summary>
    public static void BeginDerailment(
        ref DerailedCarState state,
        double worldEastM,
        double worldNorthM,
        double worldElevM,
        double headingYawRad,
        double pitchRad,
        double speedMs,
        int carIndexFromSplit,
        bool bridgeCollapse,
        double blastImpulse,
        ref DeterministicRandom rng) =>
        BeginDerailment(
            ref state,
            worldEastM,
            worldNorthM,
            worldElevM,
            headingYawRad,
            pitchRad,
            speedMs,
            carIndexFromSplit,
            bridgeCollapse,
            blastImpulse,
            hasBlastOrigin: false,
            blastEastM: 0.0,
            blastNorthM: 0.0,
            ref rng);

    /// <summary>
    /// Initializes a derailed car's analytic trajectory with blast-aware directional push:
    /// when <paramref name="hasBlastOrigin"/> is true, railcars (including parked yard cars)
    /// jackknife, slide, and roll radially away from <c>(blastEastM, blastNorthM)</c>.
    /// </summary>
    public static void BeginDerailment(
        ref DerailedCarState state,
        double worldEastM,
        double worldNorthM,
        double worldElevM,
        double headingYawRad,
        double pitchRad,
        double speedMs,
        int carIndexFromSplit,
        bool bridgeCollapse,
        double blastImpulse,
        bool hasBlastOrigin,
        double blastEastM,
        double blastNorthM,
        ref DeterministicRandom rng)
    {
        double fwdE = DeterministicMath.Cos(headingYawRad);
        double fwdN = DeterministicMath.Sin(headingYawRad);
        double rightE = fwdN;
        double rightN = -fwdE;

        double absSpeed = DeterministicMath.Abs(speedMs);
        double sideSign;
        double blastPushE = 0.0;
        double blastPushN = 0.0;
        double blastLat;

        if (hasBlastOrigin && blastImpulse > 0.0)
        {
            double awayE = worldEastM - blastEastM;
            double awayN = worldNorthM - blastNorthM;
            double dist = DeterministicMath.Sqrt(awayE * awayE + awayN * awayN);
            if (dist > 0.25)
            {
                double uE = awayE / dist;
                double uN = awayN / dist;
                double awayLat = uE * rightE + uN * rightN;
                sideSign = DeterministicMath.Abs(awayLat) > 0.05
                    ? (awayLat >= 0.0 ? 1.0 : -1.0)
                    : ((carIndexFromSplit & 1) == 0 ? 1.0 : -1.0);

                double radialPush = DeterministicMath.Clamp(blastImpulse * 0.020, 0.6, 6.2);
                blastPushE = uE * radialPush;
                blastPushN = uN * radialPush;
                blastLat = DeterministicMath.Clamp(blastImpulse * 0.014, 0.5, 3.8);
            }
            else
            {
                sideSign = ((carIndexFromSplit & 1) == 0 ? 1.0 : -1.0);
                blastLat = DeterministicMath.Clamp(blastImpulse * 0.018, 0.6, 4.4);
            }
        }
        else
        {
            // Alternating jackknife direction per car down the consist for realistic accordioning.
            sideSign = ((carIndexFromSplit & 1) == 0 ? 1.0 : -1.0);
            if (rng.NextDouble() < 0.25) sideSign = -sideSign;
            blastLat = DeterministicMath.Clamp(blastImpulse * 0.016, 0.0, 4.2);
        }

        double baseLat = DeterministicMath.Clamp(
            (hasBlastOrigin ? 0.65 : 1.35) + 0.14 * absSpeed + blastLat,
            0.0,
            6.8);
        double forwardRetain = bridgeCollapse ? 0.48 : DeterministicMath.Clamp(0.52 - carIndexFromSplit * 0.05, 0.18, 0.52);
        double vF = absSpeed * forwardRetain;
        double vL = DeterministicMath.Clamp(baseLat * (0.75 + 0.5 * rng.NextDouble()), 0.0, 7.2) * sideSign;

        double velE = fwdE * vF + rightE * vL + blastPushE;
        double velN = fwdN * vF + rightN * vL + blastPushN;
        double velMag = DeterministicMath.Sqrt(velE * velE + velN * velN);
        if (velMag > 14.0)
        {
            double s = 14.0 / velMag;
            velE *= s;
            velN *= s;
        }

        state = new DerailedCarState
        {
            Active = true,
            Resting = false,
            BaseEastM = worldEastM,
            BaseNorthM = worldNorthM,
            BaseElevM = worldElevM,
            OffsetEastM = 0.0,
            OffsetNorthM = 0.0,
            OffsetUpM = 0.0,
            VelEastMs = velE,
            VelNorthMs = velN,
            VelUpMs = blastImpulse > 8.0 ? DeterministicMath.Min(2.4, blastImpulse * 0.014) : 0.0,
            YawRad = headingYawRad,
            YawRateRadS = sideSign * (0.35 + 0.03 * absSpeed + (hasBlastOrigin ? DeterministicMath.Min(0.85, blastImpulse * 0.005) : 0.0) + rng.NextDouble() * 0.45),
            RollRad = 0.0,
            RollRateRadS = (bridgeCollapse || absSpeed > 10.0 || blastImpulse > 8.0 || (hasBlastOrigin && blastImpulse >= 3.0))
                ? sideSign * (1.25 + DeterministicMath.Min(2.4, blastImpulse * 0.013) + rng.NextDouble() * 1.1)
                : sideSign * (0.35 + rng.NextDouble() * 0.35),
            PitchRad = pitchRad,
            AgeSeconds = 0.0,
        };
    }

    /// <summary>
    /// Integrates one derailed car against the local terrain slope normal with friction
    /// and angular damping until it settles into a permanent resting carcass.
    /// </summary>
    public static void Step(
        ref DerailedCarState state,
        double dtSeconds,
        IGroundSurface ground)
    {
        if (!state.Active || state.Resting || dtSeconds <= 0.0)
        {
            return;
        }

        state.AgeSeconds += dtSeconds;

        double we = state.WorldEastM;
        double wn = state.WorldNorthM;
        double hCenter = ground.HeightAt(we, wn);
        double hEast = ground.HeightAt(we + SlopeSampleDeltaM, wn);
        double hWest = ground.HeightAt(we - SlopeSampleDeltaM, wn);
        double hNorth = ground.HeightAt(we, wn + SlopeSampleDeltaM);
        double hSouth = ground.HeightAt(we, wn - SlopeSampleDeltaM);

        double dHdE = (hEast - hWest) / (2.0 * SlopeSampleDeltaM);
        double dHdN = (hNorth - hSouth) / (2.0 * SlopeSampleDeltaM);

        double dispE;
        double dispN;
        double currentElev = state.WorldElevM;
        bool airborne = currentElev > hCenter + 0.08 || state.VelUpMs > 0.0;
        if (airborne)
        {
            state.VelUpMs -= GravityMs2 * dtSeconds;
            state.OffsetUpM += state.VelUpMs * dtSeconds;
            if (state.WorldElevM <= hCenter)
            {
                state.OffsetUpM = hCenter - state.BaseElevM;
                // Damped ground impact bounce suppression and heavy earth dig-in.
                state.VelUpMs = 0.0;
                state.VelEastMs *= 0.45;
                state.VelNorthMs *= 0.45;
            }

            dispE = state.VelEastMs * dtSeconds;
            dispN = state.VelNorthMs * dtSeconds;
        }
        else
        {
            // Decompose motion into car longitudinal and broadside axes for ballast/soil ploughing friction.
            double prevVelE = state.VelEastMs;
            double prevVelN = state.VelNorthMs;
            double gravE = -GravityMs2 * dHdE;
            double gravN = -GravityMs2 * dHdN;
            double speed = DeterministicMath.Sqrt(prevVelE * prevVelE + prevVelN * prevVelN);
            if (speed > 1e-4)
            {
                double fwdE = DeterministicMath.Cos(state.YawRad);
                double fwdN = DeterministicMath.Sin(state.YawRad);
                double rightE = fwdN;
                double rightN = -fwdE;
                double vLong = prevVelE * fwdE + prevVelN * fwdN;
                double vLat = prevVelE * rightE + prevVelN * rightN;
                double gravLong = gravE * fwdE + gravN * fwdN;
                double gravLat = gravE * rightE + gravN * rightN;

                double muLong = DeterministicMath.Abs(state.RollRad) > 0.55 ? RolledBodyFrictionMu : LongitudinalPloughMu;
                double muLat = DeterministicMath.Abs(state.RollRad) > 0.55 ? RolledBodyFrictionMu : LateralPloughMu;

                vLong = ApplyAxisPloughFriction(vLong, gravLong, muLong * GravityMs2, dtSeconds, out double dLong);
                vLat = ApplyAxisPloughFriction(vLat, gravLat, muLat * GravityMs2, dtSeconds, out double dLat);
                state.VelEastMs = fwdE * vLong + rightE * vLat;
                state.VelNorthMs = fwdN * vLong + rightN * vLat;
                dispE = fwdE * dLong + rightE * dLat;
                dispN = fwdN * dLong + rightN * dLat;
            }
            else
            {
                double slopeMag = DeterministicMath.Sqrt(gravE * gravE + gravN * gravN);
                if (slopeMag > LongitudinalPloughMu * GravityMs2)
                {
                    state.VelEastMs += gravE * dtSeconds;
                    state.VelNorthMs += gravN * dtSeconds;
                }
                else
                {
                    state.VelEastMs = 0.0;
                    state.VelNorthMs = 0.0;
                }

                dispE = state.VelEastMs * dtSeconds;
                dispN = state.VelNorthMs * dtSeconds;
            }

            state.OffsetUpM = hCenter - state.BaseElevM;
        }

        state.OffsetEastM += dispE;
        state.OffsetNorthM += dispN;

        // Faster angular damping for jackknife yaw and rollover onto stable side/roof rest angles.
        double yawDamp = DeterministicMath.Exp(-3.4 * dtSeconds);
        state.YawRad += state.YawRateRadS * dtSeconds;
        state.YawRateRadS *= yawDamp;

        double prevAbsRoll = DeterministicMath.Abs(state.RollRad);
        double rollSign = state.RollRad >= 0.0 ? 1.0 : -1.0;
        double targetRoll = prevAbsRoll < 0.62
            ? 0.0
            : (prevAbsRoll < 2.25 ? rollSign * (DeterministicMath.Pi * 0.5) : rollSign * DeterministicMath.Pi);
        double rollSpring = (targetRoll - state.RollRad) * 6.5;
        state.RollRateRadS = (state.RollRateRadS + rollSpring * dtSeconds) * DeterministicMath.Exp(-2.6 * dtSeconds);
        state.RollRad = DeterministicMath.Clamp(state.RollRad + state.RollRateRadS * dtSeconds, -MaxRollRad, MaxRollRad);
        double halfPi = DeterministicMath.Pi * 0.5;
        double newAbsRoll = DeterministicMath.Abs(state.RollRad);
        if ((prevAbsRoll < halfPi && newAbsRoll >= halfPi) || (prevAbsRoll > halfPi && newAbsRoll <= halfPi))
        {
            double curSpeedSq = state.VelEastMs * state.VelEastMs + state.VelNorthMs * state.VelNorthMs;
            if (curSpeedSq > 1.0)
            {
                state.VelEastMs *= 0.78;
                state.VelNorthMs *= 0.78;
            }
        }

        // Align pitch gently with terrain slope along car heading.
        double carSlope = dHdE * DeterministicMath.Cos(state.YawRad) + dHdN * DeterministicMath.Sin(state.YawRad);
        double targetPitch = DeterministicMath.Atan(carSlope);
        state.PitchRad = DeterministicMath.Lerp(state.PitchRad, targetPitch, DeterministicMath.Clamp(3.0 * dtSeconds, 0.0, 1.0));

        double newSpeed = DeterministicMath.Sqrt(state.VelEastMs * state.VelEastMs + state.VelNorthMs * state.VelNorthMs);
        if (!airborne
            && newSpeed < RestingSpeedThresholdMs
            && DeterministicMath.Abs(state.YawRateRadS) < RestingAngularThresholdRadS
            && DeterministicMath.Abs(state.RollRateRadS) < RestingAngularThresholdRadS
            && state.AgeSeconds > 0.6)
        {
            state.VelEastMs = 0.0;
            state.VelNorthMs = 0.0;
            state.YawRateRadS = 0.0;
            state.RollRateRadS = 0.0;
            state.Resting = true;
        }
    }

    private static double ApplyAxisPloughFriction(
        double velocity, double gravityAccel, double frictionAccel, double dt, out double displacement)
    {
        if (DeterministicMath.Abs(velocity) <= 1e-4)
        {
            if (DeterministicMath.Abs(gravityAccel) > frictionAccel)
            {
                double nextV = gravityAccel * dt;
                displacement = 0.5 * nextV * dt;
                return nextV;
            }

            displacement = 0.0;
            return 0.0;
        }

        double dir = velocity > 0.0 ? 1.0 : -1.0;
        double netAccel = gravityAccel - dir * frictionAccel;
        double decel = DeterministicMath.Min(frictionAccel, DeterministicMath.Abs(velocity) / dt);
        double next = velocity + (gravityAccel - dir * decel) * dt;
        // Exact sub-step stopping distance so large dt (e.g. 0.1 s) never erases real slide displacement.
        if (next * velocity <= 0.0 && DeterministicMath.Abs(gravityAccel) <= frictionAccel)
        {
            double stopTime = DeterministicMath.Min(dt, DeterministicMath.Abs(velocity) / DeterministicMath.Max(1e-6, DeterministicMath.Abs(netAccel)));
            displacement = velocity * stopTime + 0.5 * netAccel * stopTime * stopTime;
            return 0.0;
        }

        displacement = 0.5 * (velocity + next) * dt;
        return next;
    }
}
