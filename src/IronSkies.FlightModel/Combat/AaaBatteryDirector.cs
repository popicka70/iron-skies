using System;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Combat;

/// <summary>Doctrinal firing state of a heavy AAA battery director (Spec 0162 / ADR-0069 Pillar 2).</summary>
public enum AaaHeavyFireMode : byte
{
    Idle = 0,
    Acquiring = 1,
    PredictedContinuous = 2,
    BoxBarrage = 3,
    HoldFireFriendly = 4,
}

/// <summary>
/// Stateful per-site heavy AAA fire-control director state (preallocated value struct, 0 B/tick).
/// Estimates target position and velocity strictly by filtering noisy sensor observations — NEVER
/// reads ground-truth <c>target.Velocity</c>.
/// </summary>
public struct AaaBatteryDirectorState
{
    public AaaHeavyFireMode Mode;
    public uint TrackedAircraftId;
    public bool HasTrack;
    public bool VelocityInitialized;
    public double AcquisitionRemainingSec;
    public double TrackAgeSec;
    public double TrackLostSec;
    public Vec3 AcqOriginPos;
    public Vec3 EstPosition;
    public Vec3 EstVelocity;
    public double InnovationEmaM;
    public double ManeuverRatioEma;
    public double LastSensorSigmaM;
    public AaaSensorTier LastSensorTier;
    public Vec3 BarrageBoxCenter;
    public Vec3 BarrageBoxHeadingDir;
    public double BarrageHoldSec;
}

/// <summary>
/// Engine-free, deterministic, zero-allocation WW2 heavy AAA battery director (Spec 0162 / ADR-0069 Pillar 2):
/// bomber/trackability target priority, 5–10 s acquisition (halved with EW radar), noisy $\alpha\text{–}\beta$
/// velocity estimation with zero velocity peeking, maneuver-innovation detection switching from
/// *PredictedContinuous* to *BoxBarrage*, and *HoldFireFriendly* (*Sperrhöhe*) deconfliction.
/// </summary>
public static class AaaBatteryDirector
{
    public const double ManeuverBarrageThreshold = 2.2;
    public const double ManeuverRecoverThreshold = 1.45;
    public const double BarrageMinHoldSec = 8.0;
    public const double FriendlyDeconflictRadiusM = 800.0;
    public const double FriendlyVerticalMarginM = 400.0;
    public const double BarrageBoxHalfWidthM = 180.0;
    public const double BarrageBoxHalfHeightM = 110.0;
    public const double TrackDropTimeoutSec = 6.0;

    /// <summary>
    /// Scores hostile targets for a heavy AAA battery strictly by heavy-envelope fit, multi-engine/bomber
    /// threat weight, altitude suitability, and track continuity (zero reading of <c>target.Velocity</c>).
    /// </summary>
    public static int SelectHeavyTarget(
        Vec3 sitePos,
        AaaFaction siteFaction,
        double minHeavyRangeM,
        double maxHeavyRangeM,
        double minHeavyAltM,
        double maxHeavyAltM,
        uint currentTrackedId,
        ReadOnlySpan<AaaAircraftTarget> targets)
    {
        int bestIdx = -1;
        double bestScore = 0.0;

        for (int i = 0; i < targets.Length; i++)
        {
            ref readonly AaaAircraftTarget t = ref targets[i];
            if (!AircraftFactionResolver.AreHostile(siteFaction, t.Faction))
            {
                continue;
            }

            Vec3 rel = t.Position - sitePos;
            double slant = rel.Length;
            double altAgl = AaaSensorTracker.ResolveTargetAglM(in t, sitePos.Z);
            if (!double.IsFinite(slant) || slant < minHeavyRangeM || slant > maxHeavyRangeM)
            {
                continue;
            }
            if (altAgl < minHeavyAltM || altAgl > maxHeavyAltM)
            {
                continue;
            }

            bool bomberLike = t.IsMultiEngine
                || t.WingspanM >= 16.0
                || (t.AirframeDamage is { EngineCount: >= 2 });
            double sizeWeight = bomberLike ? 2.5 : 1.0;

            // Favor medium/high-altitude targets where heavy mounts can track comfortably (avoid low strafers).
            double altFactor = DeterministicMath.Clamp((altAgl - minHeavyAltM) / 2500.0, 0.25, 1.4);
            double rangeFactor = 1.0 / (1.0 + (slant / DeterministicMath.Max(2000.0, maxHeavyRangeM)));
            double stickyBonus = (currentTrackedId != 0u && t.AircraftId == currentTrackedId) ? 1.25 : 1.0;

            double score = sizeWeight * altFactor * rangeFactor * stickyBonus;
            if (score > bestScore)
            {
                bestScore = score;
                bestIdx = i;
            }
        }

        return bestIdx;
    }

    /// <summary>
    /// Returns true if any friendly aircraft is operating inside the target airspace (<c>&lt;= 800 m</c>
    /// of the tracked enemy or its predicted intercept corridor).
    /// </summary>
    public static bool HasFriendlyInTargetAirspace(
        AaaFaction siteFaction,
        Vec3 trackedPos,
        Vec3 predictedAimPos,
        ReadOnlySpan<AaaAircraftTarget> targets)
    {
        double rSq = FriendlyDeconflictRadiusM * FriendlyDeconflictRadiusM;
        for (int i = 0; i < targets.Length; i++)
        {
            ref readonly AaaAircraftTarget f = ref targets[i];
            if (f.Faction != siteFaction)
            {
                continue;
            }

            if ((f.Position - trackedPos).LengthSquared <= rSq
                || (f.Position - predictedAimPos).LengthSquared <= rSq)
            {
                return true;
            }
        }

        return false;
    }

    /// <summary>
    /// Advances the stateful heavy battery director on a discrete observation tick (<c>dt ≈ 0.5 s</c>).
    /// Accepts ONLY the target's true position (never <c>target.Velocity</c>) to generate a noisy sensor
    /// observation and update the finite-bandwidth $\alpha\text{–}\beta$ filter and doctrinal fire mode.
    /// </summary>
    public static void StepDirector(
        ref AaaBatteryDirectorState dir,
        Vec3 sitePos,
        AaaFaction siteFaction,
        uint targetAircraftId,
        Vec3 targetTruePos,
        in AaaSensorMeasurementSpec sensor,
        double batteryMaxTraverseRadSec,
        double dt,
        ReadOnlySpan<AaaAircraftTarget> allTargets,
        ref DeterministicRandom rng)
    {
        if (dt <= 0.0)
        {
            return;
        }

        if (dir.BarrageHoldSec > 0.0)
        {
            dir.BarrageHoldSec = DeterministicMath.Max(0.0, dir.BarrageHoldSec - dt);
        }

        Vec3 noisyPos = AaaSensorTracker.SampleNoisyPosition(
            sensor.SensorPosition,
            targetTruePos,
            sensor.RangeSigmaM,
            sensor.AngleSigmaRad,
            ref rng,
            out double combinedSigmaM);

        dir.LastSensorSigmaM = combinedSigmaM;
        dir.LastSensorTier = sensor.State.EffectiveTier;

        // New target lock -> initialize track and start historical acquisition countdown.
        if (!dir.HasTrack || dir.TrackedAircraftId != targetAircraftId)
        {
            dir.HasTrack = true;
            dir.TrackedAircraftId = targetAircraftId;
            dir.VelocityInitialized = false;
            dir.AcqOriginPos = noisyPos;
            dir.EstPosition = noisyPos;
            dir.EstVelocity = Vec3.Zero;
            dir.TrackAgeSec = 0.0;
            dir.TrackLostSec = 0.0;
            dir.InnovationEmaM = 0.0;
            dir.ManeuverRatioEma = 0.0;
            double baseAcq = sensor.AcquisitionSec > 0.5 ? sensor.AcquisitionSec : 7.0;
            dir.AcquisitionRemainingSec = sensor.State.HasEarlyWarning ? baseAcq * 0.5 : baseAcq;
            dir.BarrageBoxCenter = noisyPos;
            dir.BarrageBoxHeadingDir = new Vec3(1.0, 0.0, 0.0);
            dir.Mode = AaaHeavyFireMode.Acquiring;
            return;
        }

        dir.TrackAgeSec += dt;
        dir.TrackLostSec = 0.0;

        // During the acquisition baseline window, average out sensor noise via cumulative baseline displacement
        // (matching how real WW2 directors integrated course & speed over 4–8 s before releasing fire).
        if (dir.AcquisitionRemainingSec > 0.0)
        {
            // Lightly smooth the origin over the first second to halve endpoint variance.
            if (dir.TrackAgeSec <= 1.05)
            {
                Vec3 backOrigin = noisyPos - dir.EstVelocity * dir.TrackAgeSec;
                dir.AcqOriginPos += (backOrigin - dir.AcqOriginPos) * 0.35;
            }

            Vec3 acqPred = dir.EstPosition + dir.EstVelocity * dt;
            dir.EstPosition = acqPred + (noisyPos - acqPred) * 0.45;
            double span = DeterministicMath.Max(0.5, dir.TrackAgeSec);
            Vec3 baseVel = (dir.EstPosition - dir.AcqOriginPos) * (1.0 / span);
            double bSpd = baseVel.Length;
            if (bSpd > 260.0)
            {
                baseVel *= 260.0 / bSpd;
            }

            dir.EstVelocity = dir.VelocityInitialized
                ? dir.EstVelocity + (baseVel - dir.EstVelocity) * 0.50
                : baseVel;
            dir.VelocityInitialized = true;

            dir.AcquisitionRemainingSec = DeterministicMath.Max(0.0, dir.AcquisitionRemainingSec - dt);
            if (dir.AcquisitionRemainingSec > 0.0)
            {
                dir.Mode = AaaHeavyFireMode.Acquiring;
                return;
            }
        }
        else
        {
            // Critically-damped finite-bandwidth alpha-beta director filter (omega_n = 2 / tau_track, zeta = 0.8).
            double tau = DeterministicMath.Clamp(sensor.DirectorSmoothSec > 1.0 ? sensor.DirectorSmoothSec : 8.0, 4.0, 12.0);
            double omegaN = 2.0 / tau;
            double alpha = DeterministicMath.Clamp(1.6 * omegaN * dt, 0.12, 0.45);
            double beta = DeterministicMath.Clamp(omegaN * omegaN * dt * dt, 0.012, 0.085);

            Vec3 predPos = dir.EstPosition + dir.EstVelocity * dt;
            Vec3 resid = noisyPos - predPos;
            double residM = resid.Length;

            dir.EstPosition = predPos + resid * alpha;
            dir.EstVelocity += resid * (beta / dt);

            double estSpd = dir.EstVelocity.Length;
            if (estSpd > 280.0)
            {
                dir.EstVelocity *= 280.0 / estSpd;
            }

            // Exponentially smoothed maneuver innovation against expected sensor measurement floor.
            double expectedFloor = DeterministicMath.Max(22.0, combinedSigmaM * 1.15);
            double normInnov = residM / expectedFloor;
            double emaGain = DeterministicMath.Clamp(dt / 2.2, 0.10, 0.40);
            dir.InnovationEmaM = DeterministicMath.Lerp(dir.InnovationEmaM, residM, emaGain);
            dir.ManeuverRatioEma = DeterministicMath.Lerp(dir.ManeuverRatioEma, normInnov, emaGain);
        }

        // Friendly airspace deconfliction (Sperrhöhe) takes top doctrinal priority.
        Vec3 roughPred = dir.EstPosition + dir.EstVelocity * 10.0;
        if (HasFriendlyInTargetAirspace(siteFaction, dir.EstPosition, roughPred, allTargets))
        {
            dir.Mode = AaaHeavyFireMode.HoldFireFriendly;
            return;
        }

        // Estimate demanded angular traverse rate from our OWN filtered velocity estimate (never ground truth!).
        AaaTurretKinematics.ComputeAngularRates(
            sitePos, dir.EstPosition, dir.EstVelocity,
            out double estAzRate, out _, out _);
        bool highAngRate = DeterministicMath.Abs(estAzRate) > 0.75 * batteryMaxTraverseRadSec;
        bool hasPrecisionSensor = sensor.State.EffectiveTier is AaaSensorTier.FireControlRadar or AaaSensorTier.OpticalDirector;

        bool triggerBarrage = !hasPrecisionSensor
            || highAngRate
            || dir.ManeuverRatioEma >= ManeuverBarrageThreshold;

        if (triggerBarrage)
        {
            if (dir.Mode != AaaHeavyFireMode.BoxBarrage || dir.BarrageHoldSec <= 0.0)
            {
                // Project fixed barrage curtain box ahead of coarse raid vector.
                Vec3 hVel = new(dir.EstVelocity.X, dir.EstVelocity.Y, 0.0);
                double hSpd = hVel.Length;
                Vec3 hDir = hSpd > 15.0 ? hVel * (1.0 / hSpd) : (sitePos - dir.EstPosition).NormalizedOrZero();
                hDir = new Vec3(hDir.X, hDir.Y, 0.0).NormalizedOrZero();
                if (hDir.LengthSquared < 0.25)
                {
                    hDir = new Vec3(1.0, 0.0, 0.0);
                }

                double leadDist = DeterministicMath.Clamp(hSpd * 14.0, 400.0, 2200.0);
                dir.BarrageBoxHeadingDir = hDir;
                dir.BarrageBoxCenter = new Vec3(
                    dir.EstPosition.X + hDir.X * leadDist,
                    dir.EstPosition.Y + hDir.Y * leadDist,
                    dir.EstPosition.Z);
                dir.BarrageHoldSec = BarrageMinHoldSec;
            }

            dir.Mode = AaaHeavyFireMode.BoxBarrage;
        }
        else if (dir.Mode == AaaHeavyFireMode.BoxBarrage
            && (dir.BarrageHoldSec > 0.0 || dir.ManeuverRatioEma > ManeuverRecoverThreshold))
        {
            // Stay in BoxBarrage until hold expires and target flies steady again.
            dir.Mode = AaaHeavyFireMode.BoxBarrage;
        }
        else
        {
            dir.Mode = AaaHeavyFireMode.PredictedContinuous;
        }
    }

    /// <summary>Resets a director to Idle when no valid heavy target remains in range.</summary>
    public static void StepNoTarget(ref AaaBatteryDirectorState dir, double dt)
    {
        if (!dir.HasTrack)
        {
            dir.Mode = AaaHeavyFireMode.Idle;
            return;
        }

        dir.TrackLostSec += dt;
        if (dir.TrackLostSec >= TrackDropTimeoutSec)
        {
            dir.HasTrack = false;
            dir.TrackedAircraftId = 0u;
            dir.VelocityInitialized = false;
            dir.Mode = AaaHeavyFireMode.Idle;
        }
    }

    /// <summary>
    /// Computes a deterministic staggered grid point inside the battery's <c>360 x 360 x 220 m</c>
    /// barrage curtain box for gun <paramref name="gunOrdinal"/> (0 B alloc).
    /// </summary>
    public static Vec3 ComputeBarrageAimPoint(in AaaBatteryDirectorState dir, int gunOrdinal, ref DeterministicRandom rng)
    {
        Vec3 fwd = dir.BarrageBoxHeadingDir;
        Vec3 right = new(-fwd.Y, fwd.X, 0.0);
        // Distribute guns evenly across 4 quadrant sectors plus deterministic jitter.
        double sx = ((gunOrdinal & 1) == 0 ? -0.55 : 0.55) + (rng.NextDouble() * 0.9 - 0.45);
        double sy = ((gunOrdinal & 2) == 0 ? -0.55 : 0.55) + (rng.NextDouble() * 0.9 - 0.45);
        double sz = (rng.NextDouble() * 2.0 - 1.0);
        return dir.BarrageBoxCenter
            + fwd * (sx * BarrageBoxHalfWidthM)
            + right * (sy * BarrageBoxHalfWidthM)
            + new Vec3(0.0, 0.0, sz * BarrageBoxHalfHeightM);
    }
}
