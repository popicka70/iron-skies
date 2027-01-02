using System.Collections.Generic;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Vehicles;

namespace IronSkies.FlightModel.Traffic;

/// <summary>
/// Engine-free, zero-allocation COLREGs Rule 14 (head-on starboard turn) and Rule 15 (crossing
/// give-way to starboard) closest-point-of-approach collision avoidance solver (ADR-0075).
/// Adds extra stand-off clearance around burning, sinking, dead-in-water, or rudder-jammed ships.
/// </summary>
public static class MaritimeCollisionAvoidance
{
    public const double HorizonSeconds = 90.0;
    public const double MaxRudderBias = 0.85;

    /// <summary>
    /// Computes additive rudder bias (<c>[-0.85, +0.85]</c>) and throttle multiplier (<c>[0.10, 1.0]</c>)
    /// to avoid collisions with other live vessels.
    /// </summary>
    public static void ComputeAvoidance(
        MaritimeVesselSim own,
        IReadOnlyList<MaritimeVesselSim>? nearbyVessels,
        bool portClear,
        bool starboardClear,
        out double rudderBias,
        out double throttleScale)
    {
        rudderBias = 0.0;
        throttleScale = 1.0;

        if (nearbyVessels is null || nearbyVessels.Count <= 1 || own.State is SubmarineState.Sinking or SubmarineState.Sunk)
        {
            return;
        }

        double ownVx = DeterministicMath.Sin(own.HeadingRad) * own.SpeedMs;
        double ownVy = DeterministicMath.Cos(own.HeadingRad) * own.SpeedMs;
        double fwdE = DeterministicMath.Sin(own.HeadingRad);
        double fwdN = DeterministicMath.Cos(own.HeadingRad);
        double rightE = fwdN;
        double rightN = -fwdE;

        double worstUrgency = 0.0;
        double bestBias = 0.0;
        double bestThrottle = 1.0;

        int count = nearbyVessels.Count;
        for (int i = 0; i < count; i++)
        {
            MaritimeVesselSim other = nearbyVessels[i];
            if (other.Id == own.Id || other.State == SubmarineState.Sunk)
            {
                continue;
            }

            // Ignore fully submerged submarines separated vertically from surface ships.
            if (DeterministicMath.Abs(own.DepthM - other.DepthM) > 12.0)
            {
                continue;
            }

            double relE = other.EastM - own.EastM;
            double relN = other.NorthM - own.NorthM;
            double distSq = relE * relE + relN * relN;

            double safeDist = MaritimeConvoyFormation.MinSafeSeparationM(own.Spec, other.Spec);
            bool otherHazard = other.State == SubmarineState.Sinking
                || other.Damage.FireIntensity01 >= 0.25
                || other.Damage.PropulsionAuthority01 <= 0.15
                || other.Damage.RudderJammed;
            if (otherHazard)
            {
                safeDist += MaritimeConvoyFormation.ExtraCrippledStandOffM;
            }

            double cullDist = safeDist * 3.0 + 300.0;
            if (distSq > cullDist * cullDist)
            {
                continue;
            }

            double otherVx = DeterministicMath.Sin(other.HeadingRad) * other.SpeedMs;
            double otherVy = DeterministicMath.Cos(other.HeadingRad) * other.SpeedMs;
            double relVx = otherVx - ownVx;
            double relVy = otherVy - ownVy;
            double relSpeedSq = relVx * relVx + relVy * relVy;

            double tCpa = 0.0;
            if (relSpeedSq > 1e-4)
            {
                tCpa = DeterministicMath.Clamp(-(relE * relVx + relN * relVy) / relSpeedSq, 0.0, HorizonSeconds);
            }

            double cpaE = relE + relVx * tCpa;
            double cpaN = relN + relVy * tCpa;
            double cpaDist = DeterministicMath.Sqrt(cpaE * cpaE + cpaN * cpaN);
            double curDist = DeterministicMath.Sqrt(distSq);

            if (cpaDist >= safeDist && curDist >= safeDist)
            {
                continue;
            }

            double relAlong = relE * fwdE + relN * fwdN;
            double relAcross = relE * rightE + relN * rightN;

            // Only take strong action if threat is ahead or already inside immediate safe bubble.
            if (relAlong < -own.Spec.LengthM * 0.5 && curDist >= safeDist * 0.75)
            {
                continue;
            }

            double proximity = DeterministicMath.Clamp(1.0 - DeterministicMath.Min(cpaDist, curDist) / safeDist, 0.0, 1.0);
            double timeUrgency = tCpa <= 1.0 ? 1.0 : DeterministicMath.Clamp(1.0 - tCpa / (HorizonSeconds * 1.1), 0.25, 1.0);
            double urgency = proximity * (0.45 + 0.55 * timeUrgency);
            if (otherHazard)
            {
                urgency = DeterministicMath.Clamp(urgency * 1.25, 0.0, 1.0);
            }

            if (urgency <= worstUrgency)
            {
                continue;
            }

            // COLREGs Rule 14 (head-on -> both steer starboard) & Rule 15 (crossing from starboard -> give way right/slow).
            double courseDelta = WrapAngle(other.HeadingRad - own.HeadingRad);
            bool headOn = DeterministicMath.Abs(courseDelta) > 2.35 && relAlong > 0.0;
            bool crossingFromStarboard = relAlong > 0.0 && relAcross > 0.0 && courseDelta < -0.35;

            double desiredSign;
            if (headOn || crossingFromStarboard)
            {
                desiredSign = 1.0; // Starboard turn
            }
            else
            {
                // Steer away from whichever side the obstacle / crippled ship sits on.
                desiredSign = relAcross >= 0.0 ? -1.0 : 1.0;
            }

            // Shore-whisker guard: never force a turn toward blocked shallow water or shore.
            if (desiredSign > 0.0 && !starboardClear)
            {
                desiredSign = portClear ? -1.0 : 0.0;
            }
            else if (desiredSign < 0.0 && !portClear)
            {
                desiredSign = starboardClear ? 1.0 : 0.0;
            }

            worstUrgency = urgency;
            bestBias = desiredSign * DeterministicMath.Clamp(0.28 + 0.57 * urgency, 0.0, MaxRudderBias);
            if (curDist < safeDist * 0.85 && relAlong > 0.0)
            {
                bestThrottle = DeterministicMath.Clamp(1.0 - 0.85 * urgency, 0.10, 1.0);
            }
            else if (crossingFromStarboard && urgency > 0.35)
            {
                bestThrottle = DeterministicMath.Clamp(1.0 - 0.55 * urgency, 0.25, 1.0);
            }
            else
            {
                bestThrottle = 1.0;
            }
        }

        rudderBias = bestBias;
        throttleScale = bestThrottle;
    }

    private static double WrapAngle(double rad) =>
        rad - DeterministicMath.TwoPi * DeterministicMath.Floor(rad / DeterministicMath.TwoPi + 0.5);
}
