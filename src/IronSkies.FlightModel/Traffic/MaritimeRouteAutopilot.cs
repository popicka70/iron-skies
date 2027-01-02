using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Vehicles;

namespace IronSkies.FlightModel.Traffic;

/// <summary>Mutable route-follower state for one active Tier-0 maritime vessel (zero heap allocations).</summary>
public struct MaritimeRouteFollowerState
{
    public int LaneIndex;
    public double ProgressMeters;
    public double LateralOffsetMeters;
    public bool Reverse;
    public bool IsDocked;
    public double TargetSpeedMs;
    public double DwellRemainingSec;
    public double SubAlertCooldownSec;
}

/// <summary>
/// Engine-free, deterministic, zero-allocation helm autopilot that drives a
/// <see cref="MaritimeVesselSim"/> along a <see cref="MaritimeLaneCatalog"/> route using
/// multi-waypoint lookahead pursuit, port arrival turnaround dwells, smooth ping-pong/loop
/// turnarounds, submarine hostile-aircraft crash-dive/resurface triggers, and
/// forward/port/starboard water-clearance whiskers.
/// </summary>
public static class MaritimeRouteAutopilot
{
    public const double DefaultSubmarineAlertHoldSec = 45.0;
    private const double InnerWhiskerAngleRad = 0.5585053606381855; // 32 deg
    private const double OuterWhiskerAngleRad = 1.1344640137963142; // 65 deg
    private const double MaxProportionalErrorRad = 0.65;

    public static MaritimeControlInput ComputeHelm(
        MaritimeVesselSim vessel,
        MaritimeLaneCatalog lanes,
        ref MaritimeRouteFollowerState state,
        INavigableWaterQuery waterQuery) =>
        ComputeHelm(vessel, lanes, ref state, waterQuery, dtSec: MaritimeVesselSim.NominalStepSeconds, hostileAircraftNearby: false);

    public static MaritimeControlInput ComputeHelm(
        MaritimeVesselSim vessel,
        MaritimeLaneCatalog lanes,
        ref MaritimeRouteFollowerState state,
        INavigableWaterQuery waterQuery,
        double dtSec,
        bool hostileAircraftNearby = false) =>
        ComputeHelm(vessel, lanes, ref state, waterQuery, dtSec, hostileAircraftNearby, nearbyVessels: null);

    public static MaritimeControlInput ComputeHelm(
        MaritimeVesselSim vessel,
        MaritimeLaneCatalog lanes,
        ref MaritimeRouteFollowerState state,
        INavigableWaterQuery waterQuery,
        double dtSec,
        bool hostileAircraftNearby,
        IReadOnlyList<MaritimeVesselSim>? nearbyVessels)
    {
        if (state.IsDocked
            || vessel.State == SubmarineState.Sinking
            || vessel.State == SubmarineState.Sunk
            || state.LaneIndex < 0
            || state.LaneIndex >= lanes.LaneCount)
        {
            return new MaritimeControlInput(Throttle: 0.0, Rudder: 0.0);
        }

        double safeDt = dtSec > 0.0 && double.IsFinite(dtSec) ? dtSec : MaritimeVesselSim.NominalStepSeconds;
        ComputeSubmarineAlertCommands(
            vessel,
            waterQuery,
            ref state,
            safeDt,
            hostileAircraftNearby,
            out bool alertFlag,
            out bool requestDive,
            out bool requestSurface);

        double totalLen = lanes.LaneLengthMeters(state.LaneIndex);
        if (totalLen <= 1.0)
        {
            return new MaritimeControlInput(
                Throttle: 0.0,
                Rudder: 0.0,
                HostileAircraftAlert: alertFlag,
                RequestDive: requestDive,
                RequestSurface: requestSurface);
        }

        bool isLoop = lanes.IsLaneLooping(state.LaneIndex);
        double turnaroundSec = isLoop ? 0.0 : lanes.GetLaneTurnaroundSeconds(state.LaneIndex);
        double turnBuffer = DeterministicMath.Min(
            totalLen * 0.25,
            DeterministicMath.Max(250.0, vessel.Spec.TurningCircleDiameterM * 0.6));

        // Hold cleanly at terminal port approach during loading/unloading turnaround dwell.
        if (!isLoop && state.DwellRemainingSec > 0.0)
        {
            state.DwellRemainingSec = DeterministicMath.Max(0.0, state.DwellRemainingSec - safeDt);
            return new MaritimeControlInput(
                Throttle: 0.0,
                Rudder: 0.0,
                HostileAircraftAlert: alertFlag,
                RequestDive: requestDive,
                RequestSurface: requestSurface);
        }

        lanes.SampleLanePosition(
            state.LaneIndex,
            state.ProgressMeters,
            state.Reverse,
            out double laneE,
            out double laneN,
            out double laneCourse,
            out _);

        double along = (vessel.EastM - laneE) * DeterministicMath.Sin(laneCourse)
            + (vessel.NorthM - laneN) * DeterministicMath.Cos(laneCourse);
        if (along > 0.0)
        {
            double stepAlong = DeterministicMath.Min(along, DeterministicMath.Max(250.0, vessel.Spec.TurningCircleDiameterM));
            state.ProgressMeters += state.Reverse ? -stepAlong : stepAlong;
        }

        bool arrivedAtPortTerminal = false;
        if (isLoop)
        {
            state.ProgressMeters -= totalLen * DeterministicMath.Floor(state.ProgressMeters / totalLen);
        }
        else
        {
            if (!state.Reverse && state.ProgressMeters >= totalLen - turnBuffer)
            {
                state.Reverse = true;
                arrivedAtPortTerminal = turnaroundSec > 0.0;
            }
            else if (state.Reverse && state.ProgressMeters <= turnBuffer)
            {
                state.Reverse = false;
                arrivedAtPortTerminal = turnaroundSec > 0.0;
            }

            state.ProgressMeters = DeterministicMath.Clamp(state.ProgressMeters, 0.0, totalLen);
        }

        if (arrivedAtPortTerminal)
        {
            state.DwellRemainingSec = turnaroundSec;
            return new MaritimeControlInput(
                Throttle: 0.0,
                Rudder: 0.0,
                HostileAircraftAlert: alertFlag,
                RequestDive: requestDive,
                RequestSurface: requestSurface);
        }

        double lookaheadDist = DeterministicMath.Clamp(
            DeterministicMath.Max(vessel.Spec.LengthM * 5.0, vessel.Spec.TurningCircleDiameterM * 1.15),
            400.0,
            2200.0);
        double targetProgress = state.Reverse
            ? state.ProgressMeters - lookaheadDist
            : state.ProgressMeters + lookaheadDist;
        if (isLoop)
        {
            targetProgress -= totalLen * DeterministicMath.Floor(targetProgress / totalLen);
        }
        else
        {
            targetProgress = DeterministicMath.Clamp(targetProgress, 0.0, totalLen);
        }

        lanes.SampleLanePosition(
            state.LaneIndex,
            targetProgress,
            state.Reverse,
            out double tgtE,
            out double tgtN,
            out double tgtCourse,
            out double tgtMaxSpeed);

        // Apply lateral offset along starboard normal of current travel direction.
        if (DeterministicMath.Abs(state.LateralOffsetMeters) > 1e-3)
        {
            tgtE += DeterministicMath.Cos(tgtCourse) * state.LateralOffsetMeters;
            tgtN -= DeterministicMath.Sin(tgtCourse) * state.LateralOffsetMeters;
        }

        double dx = tgtE - vessel.EastM;
        double dy = tgtN - vessel.NorthM;
        double desiredCourse = (dx * dx + dy * dy) > 1.0
            ? DeterministicMath.Atan2(dx, dy)
            : tgtCourse;
        double headingErr = WrapAngle(desiredCourse - vessel.HeadingRad);

        // Water-clearance whiskers (forward + port/starboard near & outer probes).
        double minSafeDepth = vessel.Spec.DraftM + 2.0;
        double fwdDist = DeterministicMath.Clamp(vessel.Spec.TurningCircleDiameterM * 1.25, 450.0, 1800.0);
        double sideDist = fwdDist * 0.85;
        bool allowInland = vessel.Spec.InlandAllowed;

        bool fwdNearBlocked = !IsNavigable(waterQuery, vessel.EastM, vessel.NorthM, vessel.HeadingRad, fwdDist * 0.5, minSafeDepth, allowInland);
        bool fwdFarBlocked = fwdNearBlocked
            || !IsNavigable(waterQuery, vessel.EastM, vessel.NorthM, vessel.HeadingRad, fwdDist, minSafeDepth, allowInland);

        bool portInnerOk = IsNavigable(waterQuery, vessel.EastM, vessel.NorthM, vessel.HeadingRad - InnerWhiskerAngleRad, sideDist, minSafeDepth, allowInland);
        bool stbdInnerOk = IsNavigable(waterQuery, vessel.EastM, vessel.NorthM, vessel.HeadingRad + InnerWhiskerAngleRad, sideDist, minSafeDepth, allowInland);
        bool portOuterOk = IsNavigable(waterQuery, vessel.EastM, vessel.NorthM, vessel.HeadingRad - OuterWhiskerAngleRad, sideDist * 0.8, minSafeDepth, allowInland);
        bool stbdOuterOk = IsNavigable(waterQuery, vessel.EastM, vessel.NorthM, vessel.HeadingRad + OuterWhiskerAngleRad, sideDist * 0.8, minSafeDepth, allowInland);

        double desiredSpeed = state.TargetSpeedMs > 0.0
            ? DeterministicMath.Min(state.TargetSpeedMs, tgtMaxSpeed)
            : tgtMaxSpeed;
        double maxSpeed = DeterministicMath.Max(0.5, vessel.Spec.MaxSpeedMs);
        double throttle = DeterministicMath.Clamp(desiredSpeed / maxSpeed, 0.0, 1.0);

        // Ease speed smoothly on final approach to a port turnaround endpoint.
        if (!isLoop && turnaroundSec > 0.0)
        {
            double distToTerminal = state.Reverse
                ? DeterministicMath.Max(0.0, state.ProgressMeters - turnBuffer)
                : DeterministicMath.Max(0.0, (totalLen - turnBuffer) - state.ProgressMeters);
            double slowZone = DeterministicMath.Max(600.0, turnBuffer * 2.5);
            if (distToTerminal < slowZone)
            {
                double approachFrac = DeterministicMath.Clamp(distToTerminal / slowZone, 0.0, 1.0);
                throttle *= 0.35 + 0.65 * approachFrac;
            }
        }

        if (DeterministicMath.Abs(headingErr) > 0.8)
        {
            throttle *= 0.55;
        }

        MaritimeCollisionAvoidance.ComputeAvoidance(
            vessel,
            nearbyVessels,
            portClear: portInnerOk && portOuterOk,
            starboardClear: stbdInnerOk && stbdOuterOk,
            out double colBias,
            out double colThrottleScale);
        throttle *= colThrottleScale;

        double rudder;
        if (fwdFarBlocked)
        {
            int portScore = (portInnerOk ? 2 : 0) + (portOuterOk ? 1 : 0);
            int stbdScore = (stbdInnerOk ? 2 : 0) + (stbdOuterOk ? 1 : 0);
            if (portScore > stbdScore)
            {
                rudder = -1.0;
            }
            else if (stbdScore > portScore)
            {
                rudder = 1.0;
            }
            else
            {
                // Equal clearance: turn toward whichever side aligns closer with the target course.
                rudder = headingErr < 0.0 ? -1.0 : 1.0;
            }

            throttle = fwdNearBlocked ? DeterministicMath.Min(throttle, 0.15) : DeterministicMath.Min(throttle, 0.45);
        }
        else
        {
            double avoidBias = colBias;
            if (!portInnerOk && stbdInnerOk)
            {
                avoidBias += 0.55;
            }
            else if (!stbdInnerOk && portInnerOk)
            {
                avoidBias -= 0.55;
            }
            else if (!portOuterOk && stbdOuterOk)
            {
                avoidBias += 0.25;
            }
            else if (!stbdOuterOk && portOuterOk)
            {
                avoidBias -= 0.25;
            }

            rudder = DeterministicMath.Clamp(headingErr / MaxProportionalErrorRad + avoidBias, -1.0, 1.0);
        }

        return new MaritimeControlInput(
            Throttle: throttle,
            Rudder: rudder,
            HostileAircraftAlert: alertFlag,
            RequestDive: requestDive,
            RequestSurface: requestSurface);
    }

    private static void ComputeSubmarineAlertCommands(
        MaritimeVesselSim vessel,
        INavigableWaterQuery waterQuery,
        ref MaritimeRouteFollowerState state,
        double dtSec,
        bool hostileAircraftNearby,
        out bool alertFlag,
        out bool requestDive,
        out bool requestSurface)
    {
        alertFlag = false;
        requestDive = false;
        requestSurface = false;

        if (!vessel.Spec.IsSubmarine)
        {
            return;
        }

        double waterDepthM = vessel.WaterDepthM;
        if (waterDepthM <= 0.0)
        {
            waterQuery.SampleWater(vessel.EastM, vessel.NorthM, out WaterSample current);
            waterDepthM = current.IsWater ? current.WaterDepthM : 0.0;
        }

        bool canDiveHere = vessel.CanSubmergeInDepth(waterDepthM);
        if (hostileAircraftNearby)
        {
            state.SubAlertCooldownSec = DefaultSubmarineAlertHoldSec;
            if (canDiveHere)
            {
                alertFlag = true;
                requestDive = vessel.State is SubmarineState.Surfaced or SubmarineState.SnorkelOrPeriscope;
            }

            return;
        }

        if (state.SubAlertCooldownSec > 0.0)
        {
            state.SubAlertCooldownSec = DeterministicMath.Max(0.0, state.SubAlertCooldownSec - dtSec);
            return;
        }

        if (vessel.State is SubmarineState.Submerged or SubmarineState.SnorkelOrPeriscope)
        {
            requestSurface = true;
        }
    }

    private static bool IsNavigable(
        INavigableWaterQuery waterQuery,
        double eastM,
        double northM,
        double headingRad,
        double distM,
        double minSafeDepthM,
        bool allowInland)
    {
        double probeE = eastM + DeterministicMath.Sin(headingRad) * distM;
        double probeN = northM + DeterministicMath.Cos(headingRad) * distM;
        waterQuery.SampleWater(probeE, probeN, out WaterSample sample);
        if (!sample.IsWater || sample.WaterDepthM < minSafeDepthM)
        {
            return false;
        }

        return allowInland || !sample.IsInlandWaterway;
    }

    private static double WrapAngle(double rad) =>
        rad - DeterministicMath.TwoPi * DeterministicMath.Floor(rad / DeterministicMath.TwoPi + 0.5);
}
