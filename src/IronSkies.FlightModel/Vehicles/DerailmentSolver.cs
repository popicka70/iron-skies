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
    public const double GroundSlideFrictionMu = 0.58;
    public const double SlopeSampleDeltaM = 2.0;
    public const double RestingSpeedThresholdMs = 0.15;
    public const double RestingAngularThresholdRadS = 0.04;
    public const double MaxRollRad = 1.48; // ~85 deg resting on side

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
        ref DeterministicRandom rng)
    {
        double fwdE = DeterministicMath.Cos(headingYawRad);
        double fwdN = DeterministicMath.Sin(headingYawRad);
        double rightE = fwdN;
        double rightN = -fwdE;

        // Alternating jackknife direction per car down the consist for realistic accordioning.
        double sideSign = ((carIndexFromSplit & 1) == 0 ? 1.0 : -1.0);
        if (rng.NextDouble() < 0.25) sideSign = -sideSign;

        double lateralKick = (1.6 + 0.18 * DeterministicMath.Abs(speedMs) + blastImpulse * 0.08) * sideSign;
        double forwardRetain = bridgeCollapse ? 0.55 : DeterministicMath.Clamp(0.88 - carIndexFromSplit * 0.03, 0.35, 0.88);
        double absSpeed = DeterministicMath.Abs(speedMs);
        double vF = absSpeed * forwardRetain;
        double vL = lateralKick * (0.75 + 0.5 * rng.NextDouble());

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
            VelEastMs = fwdE * vF + rightE * vL,
            VelNorthMs = fwdN * vF + rightN * vL,
            VelUpMs = blastImpulse > 5.0 ? DeterministicMath.Min(4.5, blastImpulse * 0.04) : 0.0,
            YawRad = headingYawRad,
            YawRateRadS = sideSign * (0.28 + 0.035 * absSpeed + rng.NextDouble() * 0.35),
            RollRad = 0.0,
            RollRateRadS = (bridgeCollapse || absSpeed > 11.0 || blastImpulse > 6.0)
                ? sideSign * (0.45 + rng.NextDouble() * 0.85)
                : sideSign * 0.12,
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

        double currentElev = state.WorldElevM;
        bool airborne = currentElev > hCenter + 0.08 || state.VelUpMs > 0.0;
        if (airborne)
        {
            state.VelUpMs -= GravityMs2 * dtSeconds;
            state.OffsetUpM += state.VelUpMs * dtSeconds;
            if (state.WorldElevM <= hCenter)
            {
                state.OffsetUpM = hCenter - state.BaseElevM;
                // Damped ground impact bounce suppression.
                state.VelUpMs = 0.0;
                state.VelEastMs *= 0.65;
                state.VelNorthMs *= 0.65;
            }
        }
        else
        {
            // Slope acceleration along downhill tangent + Coulomb ballast/soil friction.
            double gravE = -GravityMs2 * dHdE;
            double gravN = -GravityMs2 * dHdN;
            double speed = DeterministicMath.Sqrt(state.VelEastMs * state.VelEastMs + state.VelNorthMs * state.VelNorthMs);
            if (speed > 1e-4)
            {
                double drag = GroundSlideFrictionMu * GravityMs2;
                double decel = DeterministicMath.Min(drag, speed / dtSeconds);
                state.VelEastMs += (gravE - (state.VelEastMs / speed) * decel) * dtSeconds;
                state.VelNorthMs += (gravN - (state.VelNorthMs / speed) * decel) * dtSeconds;
            }
            else
            {
                double slopeMag = DeterministicMath.Sqrt(gravE * gravE + gravN * gravN);
                if (slopeMag > GroundSlideFrictionMu * GravityMs2)
                {
                    state.VelEastMs += gravE * dtSeconds;
                    state.VelNorthMs += gravN * dtSeconds;
                }
                else
                {
                    state.VelEastMs = 0.0;
                    state.VelNorthMs = 0.0;
                }
            }

            state.OffsetUpM = hCenter - state.BaseElevM;
        }

        state.OffsetEastM += state.VelEastMs * dtSeconds;
        state.OffsetNorthM += state.VelNorthMs * dtSeconds;

        // Angular damping for jackknife yaw and rollover.
        double yawDamp = DeterministicMath.Exp(-2.2 * dtSeconds);
        state.YawRad += state.YawRateRadS * dtSeconds;
        state.YawRateRadS *= yawDamp;

        double targetRoll = DeterministicMath.Abs(state.RollRad) > 0.72
            ? DeterministicMath.Sign(state.RollRad) * MaxRollRad
            : 0.0;
        double rollSpring = (targetRoll - state.RollRad) * 3.2;
        state.RollRateRadS = (state.RollRateRadS + rollSpring * dtSeconds) * DeterministicMath.Exp(-1.8 * dtSeconds);
        state.RollRad = DeterministicMath.Clamp(state.RollRad + state.RollRateRadS * dtSeconds, -MaxRollRad, MaxRollRad);

        // Align pitch gently with terrain slope along car heading.
        double carSlope = dHdE * DeterministicMath.Cos(state.YawRad) + dHdN * DeterministicMath.Sin(state.YawRad);
        double targetPitch = DeterministicMath.Atan(carSlope);
        state.PitchRad = DeterministicMath.Lerp(state.PitchRad, targetPitch, DeterministicMath.Clamp(3.0 * dtSeconds, 0.0, 1.0));

        double newSpeed = DeterministicMath.Sqrt(state.VelEastMs * state.VelEastMs + state.VelNorthMs * state.VelNorthMs);
        if (!airborne
            && newSpeed < RestingSpeedThresholdMs
            && DeterministicMath.Abs(state.YawRateRadS) < RestingAngularThresholdRadS
            && DeterministicMath.Abs(state.RollRateRadS) < RestingAngularThresholdRadS
            && state.AgeSeconds > 1.2)
        {
            state.VelEastMs = 0.0;
            state.VelNorthMs = 0.0;
            state.YawRateRadS = 0.0;
            state.RollRateRadS = 0.0;
            state.Resting = true;
        }
    }
}
