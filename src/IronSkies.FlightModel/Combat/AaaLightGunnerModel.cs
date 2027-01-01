using System;
using IronSkies.FlightModel.Ai;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Combat;

/// <summary>
/// Per-mount human light/medium AAA gunner tracking, range-estimation, walk-in, and cyclic feed state
/// (preallocated value struct, 0 B/tick; Spec 0163 / ADR-0069 Pillar 3).
/// </summary>
public struct AaaLightGunnerState
{
    public bool Initialized;
    public bool HasTrack;
    public uint TrackedAircraftId;
    public double AcquisitionRemainingSec;

    // Human eye-hand lagged sightline angles & filtered angular rate (never peeks target.Velocity).
    public double TrackedLosAzRad;
    public double TrackedLosElRad;
    public double EstAzRateRadSec;
    public double EstElRateRadSec;

    // Visual / stadiametric slant-range estimate and slowly drifting bias.
    public double EstimatedRangeM;
    public double RangeBiasFrac;
    public double InitialLeadSign;

    // Handwheel OU tremor and tracer walk-in progression (resets on jink >= 1.5 g or > 15 deg).
    public double TremorAzRad;
    public double TremorElRad;
    public double WalkInSec;
    public double CumulativeHeadingShiftRad;

    // Observed target position trajectory for jink / aspect detection without reading target.Velocity.
    public Vec3 PrevTargetPos;
    public Vec3 PrevObsVel;
    public bool HasPrevPos;
    public bool HasPrevVel;

    // True cyclic burst, magazine/clip reload, and barrel heat state.
    public bool BurstActive;
    public double BurstTimerSec;
    public double RoundAccum;
    public int RoundsInMagazine;
    public double ReloadRemainingSec;
    public double HeatRounds;
    public double OverheatCooldownSec;
    public double PostSuppressionSlowSec;
    public int RoundCounter;

    // Diagnostics for tests & visual/audio inspection.
    public double LastAimErrorRad;
    public int TotalRoundsFired;
}

/// <summary>
/// Engine-free, deterministic, zero-allocation WW2 light &amp; medium AAA human gunner simulation
/// (Spec 0163 / ADR-0069 Pillar 3). Models neuromuscular tracking lag, angular-rate saturation,
/// visual/stadiametric slant-range estimation lag &amp; nose-on foreshortening, 4 sight tiers,
/// tracer walk-in &amp; jink reset, and true sub-tick cyclic bursts, magazines/clips, and barrel heat.
/// </summary>
public static class AaaLightGunnerModel
{
    public const double WalkInFullSec = 4.2;
    public const double JinkAccelThresholdG = 1.5;
    public const double JinkHeadingShiftRad = 15.0 * DeterministicMath.DegToRad;
    public const double ForeshorteningGain = 0.55;
    public const double FireReleaseToleranceRad = 5.5 * DeterministicMath.DegToRad;
    public const double PostSuppressionSlowDurationSec = 2.0;
    public const double PostSuppressionSlewScale = 0.40;
    public const double NightVisualRangeLimitM = 950.0;

    /// <summary>Selects the highest-priority low-altitude hostile threat for one light/medium mount.</summary>
    public static int SelectLightTarget(
        Vec3 mountPos,
        AaaFaction mountFaction,
        AaaEquipmentSpec spec,
        double sunElevationDeg,
        bool siteHasSearchlightLock,
        ILineOfSightQuery? cloudSight,
        IAaaTerrainLosQuery? terrainLos,
        uint currentTrackedId,
        ReadOnlySpan<AaaAircraftTarget> targets)
    {
        bool isNight = !double.IsFinite(sunElevationDeg) || sunElevationDeg < AaaBatteryModel.DuskSunThresholdDeg;
        double maxEffRange = (isNight && !siteHasSearchlightLock)
            ? DeterministicMath.Min(spec.EngagementMaxRangeM, NightVisualRangeLimitM)
            : spec.EngagementMaxRangeM;

        int bestIdx = -1;
        double bestScore = 0.0;
        for (int i = 0; i < targets.Length; i++)
        {
            ref readonly AaaAircraftTarget t = ref targets[i];
            if (!AircraftFactionResolver.AreHostile(mountFaction, t.Faction))
            {
                continue;
            }

            Vec3 rel = t.Position - mountPos;
            double slant = rel.Length;
            double altAboveMount = t.Position.Z - mountPos.Z;
            if (!double.IsFinite(slant)
                || slant < spec.EngagementMinRangeM
                || slant > maxEffRange
                || altAboveMount < spec.EngagementMinAltM
                || altAboveMount > spec.EngagementMaxAltM)
            {
                continue;
            }

            if (cloudSight is not null && !cloudSight.IsClear(mountPos, rel))
            {
                continue;
            }

            if (terrainLos is not null && !terrainLos.IsLineClear(mountPos, t.Position))
            {
                continue;
            }

            // Prefer closer low-altitude threats; add sticky hysteresis to avoid rapid target thrashing.
            double proxScore = 1.0 / DeterministicMath.Max(150.0, slant);
            double sticky = (currentTrackedId != 0u && t.AircraftId == currentTrackedId) ? 1.35 : 1.0;
            double score = proxScore * sticky;
            if (score > bestScore)
            {
                bestScore = score;
                bestIdx = i;
            }
        }

        return bestIdx;
    }

    /// <summary>
    /// Advances one light/medium AAA mount's human tracking, range estimation, mount slew, burst/magazine/heat
    /// duty cycle, and sub-tick projectile emission into <paramref name="pool"/> with zero allocations.
    /// </summary>
    public static void StepLightMount(
        ref AaaLightGunnerState gunner,
        ref AaaTurretState turret,
        AaaEquipmentSpec spec,
        AaaBallisticsTable table,
        double dragAreaOver2Mass,
        ushort siteOrEntityId,
        byte unitIndex,
        AaaFaction faction,
        Vec3 muzzlePos,
        Vec3 platformVelocity,
        double groundAltM,
        double hpRatio01,
        bool isSuppressed,
        bool sectorAlert,
        bool linkedLightDirector,
        double seaDisturbanceRad,
        double sunElevationDeg,
        bool hasTarget,
        uint targetId,
        Vec3 targetTruePos,
        Vec3 surfaceWindEnu,
        double dt,
        AaaProjectilePool pool,
        ref DeterministicRandom rng,
        Span<AaaFireRecord> fireOut,
        ref int fireCount,
        bool enforceDeckArc = false,
        double deckArcCenterAzRad = 0.0,
        double deckArcHalfRad = DeterministicMath.Pi,
        double fireTempoScale = 1.0)
    {
        if (dt <= 0.0 || !double.IsFinite(dt))
        {
            return;
        }

        if (!gunner.Initialized)
        {
            gunner.Initialized = true;
            gunner.RoundsInMagazine = spec.MagazineCapacity > 0 ? spec.MagazineCapacity : 20;
        }

        // Cool barrel passively whenever not actively firing.
        double maxHeat = spec.MaxHeatRounds > 0 ? spec.MaxHeatRounds : 60.0;
        double coolRate = maxHeat / DeterministicMath.Max(1.0, spec.CooldownSec > 0.0 ? spec.CooldownSec : 5.0);
        if (gunner.OverheatCooldownSec > 0.0)
        {
            gunner.OverheatCooldownSec = DeterministicMath.Max(0.0, gunner.OverheatCooldownSec - dt);
            gunner.HeatRounds = DeterministicMath.Max(0.0, gunner.HeatRounds - coolRate * dt);
        }
        else if (!gunner.BurstActive && gunner.HeatRounds > 0.0)
        {
            gunner.HeatRounds = DeterministicMath.Max(0.0, gunner.HeatRounds - coolRate * 0.75 * dt);
        }

        if (gunner.ReloadRemainingSec > 0.0)
        {
            gunner.ReloadRemainingSec = DeterministicMath.Max(0.0, gunner.ReloadRemainingSec - dt);
        }

        if (isSuppressed)
        {
            gunner.PostSuppressionSlowSec = PostSuppressionSlowDurationSec;
            gunner.BurstActive = false;
            gunner.WalkInSec = 0.0;
            turret.LaidToleranceMet = false;
            return;
        }

        if (gunner.PostSuppressionSlowSec > 0.0)
        {
            gunner.PostSuppressionSlowSec = DeterministicMath.Max(0.0, gunner.PostSuppressionSlowSec - dt);
        }

        if (!hasTarget)
        {
            gunner.HasTrack = false;
            gunner.TrackedAircraftId = 0u;
            gunner.HasPrevPos = false;
            gunner.HasPrevVel = false;
            gunner.BurstActive = false;
            gunner.WalkInSec = 0.0;
            turret.LaidToleranceMet = false;
            return;
        }

        // Resolve effective sight tier: a Bofors 40 mm paired with an intact Kerrison predictor upgrades to LightDirector.
        AaaLightSightTier sightTier = linkedLightDirector
            ? AaaLightSightTier.LightDirector
            : spec.SightTier;

        Vec3 rel = targetTruePos - muzzlePos;
        double trueRange = rel.Length;
        if (trueRange < 15.0)
        {
            return;
        }

        double rh = DeterministicMath.Sqrt(rel.X * rel.X + rel.Y * rel.Y);
        double trueAz = FastAtan2(rel.X, rel.Y);
        double trueEl = FastAtan2(rel.Z, rh);

        if (enforceDeckArc)
        {
            double arcOffset = DeterministicMath.Abs(AaaTurretKinematics.WrapAngleRad(trueAz - deckArcCenterAzRad));
            if (arcOffset > deckArcHalfRad)
            {
                gunner.BurstActive = false;
                turret.LaidToleranceMet = false;
                return;
            }
        }

        double sightRangeSigma = ResolveRangeErrorFrac(sightTier, spec.RangeErrorFrac);

        // New target lock -> initialize sightline, acquisition countdown, and initial human range error bias.
        if (!gunner.HasTrack || gunner.TrackedAircraftId != targetId)
        {
            gunner.HasTrack = true;
            gunner.TrackedAircraftId = targetId;
            gunner.AcquisitionRemainingSec = sectorAlert ? 1.10 : 1.95;
            gunner.TrackedLosAzRad = trueAz;
            gunner.TrackedLosElRad = trueEl;
            gunner.EstAzRateRadSec = 0.0;
            gunner.EstElRateRadSec = 0.0;
            gunner.RangeBiasFrac = DeterministicMath.Clamp(
                AaaSensorTracker.SampleNormal(sightRangeSigma, ref rng), -0.45, 0.55);
            // Ensure opening human estimate has non-trivial realistic uncertainty on unassisted sights.
            if (sightTier <= AaaLightSightTier.CourseSpeedSight && DeterministicMath.Abs(gunner.RangeBiasFrac) < sightRangeSigma * 0.45)
            {
                gunner.RangeBiasFrac = (rng.NextDouble() < 0.5 ? -1.0 : 1.0) * sightRangeSigma * (0.65 + 0.55 * rng.NextDouble());
            }
            gunner.EstimatedRangeM = trueRange * (1.0 + gunner.RangeBiasFrac);
            gunner.InitialLeadSign = rng.NextDouble() < 0.5 ? -1.0 : 1.0;
            gunner.WalkInSec = 0.0;
            gunner.CumulativeHeadingShiftRad = 0.0;
            gunner.PrevTargetPos = targetTruePos;
            gunner.HasPrevPos = true;
            gunner.HasPrevVel = false;
            gunner.BurstActive = false;
            gunner.BurstTimerSec = 0.0;
        }

        // 1. Detect jinks (>= 1.5 g) and > 15 deg heading turns strictly from observed position trajectory.
        double cosAspect = 0.0;
        double sinAspect = 1.0;
        if (gunner.HasPrevPos && dt >= 0.005)
        {
            Vec3 obsVel = (targetTruePos - gunner.PrevTargetPos) * (1.0 / dt);
            double obsSpd = obsVel.Length;
            if (obsSpd > 10.0)
            {
                Vec3 velDir = obsVel * (1.0 / obsSpd);
                Vec3 losUnit = rel * (1.0 / trueRange);
                cosAspect = DeterministicMath.Abs(losUnit.Dot(velDir));
                sinAspect = DeterministicMath.Sqrt(DeterministicMath.Max(0.0, 1.0 - cosAspect * cosAspect));
            }

            if (gunner.HasPrevVel)
            {
                Vec3 obsAcc = (obsVel - gunner.PrevObsVel) * (1.0 / dt);
                double accelG = obsAcc.Length * (1.0 / 9.80665);

                double prevHSpdSq = gunner.PrevObsVel.X * gunner.PrevObsVel.X + gunner.PrevObsVel.Y * gunner.PrevObsVel.Y;
                double curHSpdSq = obsVel.X * obsVel.X + obsVel.Y * obsVel.Y;
                if (prevHSpdSq > 100.0 && curHSpdSq > 100.0)
                {
                    // Sin/cos heading change via 2D cross/dot avoids 2 Atan2 calls per mount per tick.
                    double cross = gunner.PrevObsVel.X * obsVel.Y - gunner.PrevObsVel.Y * obsVel.X;
                    double dot = gunner.PrevObsVel.X * obsVel.X + gunner.PrevObsVel.Y * obsVel.Y;
                    double denom = DeterministicMath.Sqrt(prevHSpdSq * curHSpdSq);
                    double sinTurn = DeterministicMath.Abs(cross) / denom;
                    double dHdg = dot >= 0.0 ? sinTurn : (DeterministicMath.Pi - sinTurn);
                    gunner.CumulativeHeadingShiftRad += dHdg;
                }

                // Exponentially decay heading accumulator over ~1.5 s so slow drifts don't false-trigger.
                gunner.CumulativeHeadingShiftRad *= 1.5 / (1.5 + dt);

                if (accelG >= JinkAccelThresholdG || gunner.CumulativeHeadingShiftRad >= JinkHeadingShiftRad)
                {
                    // Sharp jink or breakaway resets tracer walk-in, disturbs range picture, and flips human sight bias.
                    gunner.WalkInSec = 0.0;
                    gunner.CumulativeHeadingShiftRad = 0.0;
                    double jinkKick = FastNormal(ref rng) * (sightRangeSigma * 0.90);
                    gunner.RangeBiasFrac = DeterministicMath.Clamp(gunner.RangeBiasFrac * 0.4 + jinkKick, -0.48, 0.58);
                    gunner.InitialLeadSign = rng.NextDouble() < 0.5 ? -1.0 : 1.0;
                }
            }

            gunner.PrevObsVel = obsVel;
            gunner.HasPrevVel = true;
        }
        gunner.PrevTargetPos = targetTruePos;
        gunner.HasPrevPos = true;

        // 2. Rate-aided human neuromuscular sightline tracking (McRuer crossover model):
        //    predicts forward using tracked angular velocity so steady targets converge to ~0 lag,
        //    while sudden jinks naturally cause human tracking overshoot!
        double baseHumanLag = spec.HumanLagSec > 0.1 ? spec.HumanLagSec : 0.45;
        if (sightTier == AaaLightSightTier.LightDirector)
        {
            baseHumanLag *= 0.62;
        }
        if (gunner.PostSuppressionSlowSec > 0.0)
        {
            baseHumanLag *= 1.35;
        }

        double kTrack = dt / (baseHumanLag + dt);
        double prevLosAz = gunner.TrackedLosAzRad;
        double prevLosEl = gunner.TrackedLosElRad;
        double predLosAz = AaaTurretKinematics.WrapAngleRad(prevLosAz + gunner.EstAzRateRadSec * dt);
        double predLosEl = DeterministicMath.Clamp(prevLosEl + gunner.EstElRateRadSec * dt, -0.4, DeterministicMath.HalfPi);
        double dLosAz = AaaTurretKinematics.WrapAngleRad(trueAz - predLosAz);
        double dLosEl = trueEl - predLosEl;
        gunner.TrackedLosAzRad = AaaTurretKinematics.WrapAngleRad(predLosAz + dLosAz * kTrack);
        gunner.TrackedLosElRad = DeterministicMath.Clamp(predLosEl + dLosEl * kTrack, -0.4, DeterministicMath.HalfPi);

        double instAzRate = AaaTurretKinematics.WrapAngleRad(gunner.TrackedLosAzRad - prevLosAz) / dt;
        double instElRate = (gunner.TrackedLosElRad - prevLosEl) / dt;
        double rateTau = sightTier switch
        {
            AaaLightSightTier.LightDirector => 0.25,
            AaaLightSightTier.GyroSight => 0.40,
            AaaLightSightTier.CourseSpeedSight => 0.52,
            _ => 0.72,
        };
        double kRate = dt / (rateTau + dt);
        gunner.EstAzRateRadSec = DeterministicMath.Lerp(gunner.EstAzRateRadSec, instAzRate, kRate);
        gunner.EstElRateRadSec = DeterministicMath.Lerp(gunner.EstElRateRadSec, instElRate, kRate);

        // 3. Visual / stadiametric slant-range estimation with lag tau_R and nose-on foreshortening.
        // Manual visual sights never converge below a realistic human depth-judgment floor (~42-58% of
        // initial bias); only LightDirector predictors refine range further.
        double walk01 = DeterministicMath.Clamp(gunner.WalkInSec / WalkInFullSec, 0.0, 1.0);
        double minRangeResid = sightTier switch
        {
            AaaLightSightTier.LightDirector => 0.22,
            AaaLightSightTier.GyroSight => 0.36,
            AaaLightSightTier.CourseSpeedSight => 0.42,
            _ => 0.52,
        };
        double effRangeBias = gunner.RangeBiasFrac * DeterministicMath.Lerp(1.0, minRangeResid, walk01);
        double foreshorten = ForeshorteningGain * DeterministicMath.Max(0.0, cosAspect - 0.72);
        double sunGlarePenalty = AaaSensorTracker.IsInSunGlare(rel, sunElevationDeg) ? 1.45 : 1.0;
        double rPerceived = trueRange * (1.0 + effRangeBias * sunGlarePenalty + foreshorten);
        double tauRange = sightTier switch
        {
            AaaLightSightTier.LightDirector => 1.15,
            AaaLightSightTier.GyroSight => 1.8,
            AaaLightSightTier.CourseSpeedSight => 2.2,
            _ => 2.8,
        };
        double kRange = dt / (tauRange + dt);
        gunner.EstimatedRangeM = DeterministicMath.Max(50.0, gunner.EstimatedRangeM + (rPerceived - gunner.EstimatedRangeM) * kRange);

        // 4. Compute transverse lead from estimated range & tracked sightline angular rate (zero velocity peeking!).
        // Derive (cosAz, sinAz, cosEl, sinEl) from true LOS unit vector via small-angle rotation when close
        // (accurate to < 0.05 mil for |d| <= 0.30 rad; avoids 4 polynomial Sin/Cos calls per mount per tick).
        double invRange = 1.0 / trueRange;
        double ux = rel.X * invRange;
        double uy = rel.Y * invRange;
        double uz = rel.Z * invRange;
        double trueCosEl = DeterministicMath.Sqrt(ux * ux + uy * uy);
        double dTrackAz = AaaTurretKinematics.WrapAngleRad(gunner.TrackedLosAzRad - trueAz);
        double dTrackEl = gunner.TrackedLosElRad - trueEl;

        double cosEl, sinEl, cosAz, sinAz;
        if (trueCosEl > 0.05 && DeterministicMath.Abs(dTrackAz) <= 0.30 && DeterministicMath.Abs(dTrackEl) <= 0.30)
        {
            double invTrueCosEl = 1.0 / trueCosEl;
            double tSinAz = ux * invTrueCosEl;
            double tCosAz = uy * invTrueCosEl;

            double da2 = dTrackAz * dTrackAz;
            double cDa = 1.0 - da2 * (0.5 - da2 * (1.0 / 24.0));
            double sDa = dTrackAz * (1.0 - da2 * (1.0 / 6.0));
            cosAz = tCosAz * cDa - tSinAz * sDa;
            sinAz = tSinAz * cDa + tCosAz * sDa;

            double de2 = dTrackEl * dTrackEl;
            double cDe = 1.0 - de2 * (0.5 - de2 * (1.0 / 24.0));
            double sDe = dTrackEl * (1.0 - de2 * (1.0 / 6.0));
            cosEl = trueCosEl * cDe - uz * sDe;
            sinEl = uz * cDe + trueCosEl * sDe;
        }
        else
        {
            cosEl = DeterministicMath.Cos(gunner.TrackedLosElRad);
            sinEl = DeterministicMath.Sin(gunner.TrackedLosElRad);
            cosAz = DeterministicMath.Cos(gunner.TrackedLosAzRad);
            sinAz = DeterministicMath.Sin(gunner.TrackedLosAzRad);
        }

        Vec3 losDir = new(sinAz * cosEl, cosAz * cosEl, sinEl);
        Vec3 eAz = new(cosAz, -sinAz, 0.0);
        Vec3 eEl = new(-sinAz * sinEl, -cosAz * sinEl, cosEl);

        Vec3 estPos = muzzlePos + losDir * gunner.EstimatedRangeM;
        Vec3 estTransVel = eAz * (gunner.EstAzRateRadSec * gunner.EstimatedRangeM * cosEl)
            + eEl * (gunner.EstElRateRadSec * gunner.EstimatedRangeM);

        // Angular-rate saturation & tracer-chasing under-lead on fast crossers.
        double poweredTravDeg = linkedLightDirector
            ? DeterministicMath.Max(50.0, spec.MaxTraverseDegSec)
            : spec.CoarseTraverseDegSec;
        double maxTravRadSec = poweredTravDeg * DeterministicMath.DegToRad;
        double omegaCross = DeterministicMath.Sqrt(
            (gunner.EstAzRateRadSec * cosEl) * (gunner.EstAzRateRadSec * cosEl)
            + gunner.EstElRateRadSec * gunner.EstElRateRadSec);
        double omegaRatio = maxTravRadSec > 1e-4 ? omegaCross / maxTravRadSec : 0.0;

        // First bursts under-lead fast crossing targets (optical tracer parallax); walk-in corrects over 3-5 s.
        double tracerUnderLead = sightTier == AaaLightSightTier.LightDirector
            ? 0.03 * (1.0 - walk01)
            : (0.14 * DeterministicMath.Clamp((sinAspect - 0.50) * 2.0, 0.0, 1.0) * (1.0 - walk01));
        double satLagFrac = omegaRatio > 0.65
            ? DeterministicMath.Clamp(0.45 * (omegaRatio - 0.65) * (omegaRatio - 0.65), 0.0, 0.45)
            : 0.0;

        double leadScale = DeterministicMath.Clamp(1.0 - tracerUnderLead - satLagFrac, 0.40, 1.15);

        // Fast calibrated G1 light-caliber ToF & gravity-drop estimate (avoids 99-row table scan at 20 Hz).
        double dragScale = DeterministicMath.Clamp(dragAreaOver2Mass * 210.0, 0.04, 0.45);
        double estTof = DeterministicMath.Clamp(
            (gunner.EstimatedRangeM / DeterministicMath.Max(150.0, spec.MuzzleVelocityMs))
            * (1.0 + dragScale * (gunner.EstimatedRangeM * 0.001)),
            0.05,
            table.MaxFuzeSec);

        Vec3 windShift = sightTier == AaaLightSightTier.LightDirector
            ? surfaceWindEnu * DeterministicMath.Max(0.0, estTof - gunner.EstimatedRangeM / spec.MuzzleVelocityMs)
            : Vec3.Zero;
        Vec3 deltaLead = (estTransVel - platformVelocity) * (estTof * leadScale)
            - windShift
            + new Vec3(0.0, 0.0, 0.5 * 9.80665 * estTof * estTof);
        Vec3 leadAimPoint = estPos + deltaLead;

        // Tangent-plane lead angle projection (exact to ~2 mil for lead angles <= 20°, saves 2 Atan2/mount/tick).
        double estR = DeterministicMath.Max(30.0, gunner.EstimatedRangeM + losDir.Dot(deltaLead));
        double tanAz = eAz.Dot(deltaLead) / DeterministicMath.Max(20.0, estR * DeterministicMath.Max(0.18, cosEl));
        double tanEl = eEl.Dot(deltaLead) / estR;
        double leadAzOff = tanAz / (1.0 + 0.28 * tanAz * tanAz);
        double leadElOff = tanEl / (1.0 + 0.28 * tanEl * tanEl);
        double cmdAz = AaaTurretKinematics.WrapAngleRad(gunner.TrackedLosAzRad + leadAzOff);
        double cmdEl = gunner.TrackedLosElRad + leadElOff;

        // 5. Sight-tier human aim bias + OU handwheel tremor + range visual acuity + dive-stress + sea disturbance.
        // Historical NDRC Div 7 manual tracking RMS (~10-18 mil manual sights, ~6 mil gyro, ~2.6 mil director)
        // widens naturally at long slant range (> 750 m, where a 10 m fighter subtends < 13 mil) and during
        // fast head-on diving approaches so aircraft can realistically ingress and engage ground targets
        // while still facing serious danger if loitering straight inside ~800 m.
        double baseSightMil = sightTier switch
        {
            AaaLightSightTier.LightDirector => 2.6,
            AaaLightSightTier.GyroSight => 6.0,
            AaaLightSightTier.CourseSpeedSight => 10.5,
            _ => 18.0,
        };
        double rangeVisScale = sightTier == AaaLightSightTier.LightDirector
            ? (1.0 + 0.25 * DeterministicMath.Max(0.0, (trueRange - 900.0) * 0.001))
            : (1.0 + 0.85 * DeterministicMath.Max(0.0, (trueRange - 720.0) * 0.001));
        double diveStressMult = 1.0
            + 0.55 * DeterministicMath.Clamp((cosAspect - 0.65) / 0.35, 0.0, 1.0)
            * DeterministicMath.Clamp((trueRange - 350.0) / 700.0, 0.0, 1.0);
        double walkErrorMult = DeterministicMath.Lerp(2.35, 0.78, walk01) * sunGlarePenalty * rangeVisScale * diveStressMult;
        double tremorSigmaRad = (baseSightMil * 0.00072) * walkErrorMult;
        double ouDecay = 0.8 / (0.8 + dt);
        double ouNoiseScale = DeterministicMath.Sqrt(DeterministicMath.Max(0.0, 1.0 - ouDecay * ouDecay));
        gunner.TremorAzRad = gunner.TremorAzRad * ouDecay + FastNormal(ref rng) * tremorSigmaRad * ouNoiseScale;
        gunner.TremorElRad = gunner.TremorElRad * ouDecay + FastNormal(ref rng) * tremorSigmaRad * ouNoiseScale;

        double openingBiasRad = (baseSightMil * 0.0036) * rangeVisScale * diveStressMult * (1.0 - walk01) * gunner.InitialLeadSign;
        double seaErrAz = seaDisturbanceRad > 0.0 ? FastNormal(ref rng) * (seaDisturbanceRad * 0.6) : 0.0;
        double seaErrEl = seaDisturbanceRad > 0.0 ? FastNormal(ref rng) * seaDisturbanceRad : 0.0;

        // Trailing angular lag on high-crossing-rate saturation pushes aim behind target motion.
        double trailAz = omegaRatio > 0.65
            ? -DeterministicMath.Sign(gunner.EstAzRateRadSec) * (0.14 * (omegaRatio - 0.65) * (omegaRatio - 0.65))
            : 0.0;

        double finalCmdAz = AaaTurretKinematics.WrapAngleRad(cmdAz + gunner.TremorAzRad + openingBiasRad + seaErrAz + trailAz);
        double finalCmdEl = cmdEl + gunner.TremorElRad + openingBiasRad * 0.5 + seaErrEl;

        // 6. Step physical mount slew with 2-speed coarse/fine transition and suppression/damage scaling.
        double azDelta = DeterministicMath.Abs(AaaTurretKinematics.WrapAngleRad(finalCmdAz - turret.CurrentAzimuthRad));
        double activeTravDeg = linkedLightDirector
            ? DeterministicMath.Max(50.0, spec.MaxTraverseDegSec)
            : (azDelta > 8.0 * DeterministicMath.DegToRad ? spec.CoarseTraverseDegSec : spec.FineTraverseDegSec);
        double speedScale = (hpRatio01 < 0.85 ? AaaTurretKinematics.DamagedSlewScale : 1.0)
            * (gunner.PostSuppressionSlowSec > 0.0 ? PostSuppressionSlewScale : 1.0)
            * (activeTravDeg / DeterministicMath.Max(1.0, spec.MaxTraverseDegSec));

        AaaTurretKinematics.StepSlew(
            ref turret,
            finalCmdAz,
            finalCmdEl,
            spec,
            speedScale,
            dt,
            demandedAzRateRadSec: gunner.EstAzRateRadSec,
            demandedElRateRadSec: gunner.EstElRateRadSec,
            laidToleranceRad: FireReleaseToleranceRad);

        // Track diagnostic aim error vs true intercept for walk-in verification.
        double errAz = AaaTurretKinematics.WrapAngleRad(turret.CurrentAzimuthRad - trueAz);
        double errEl = turret.CurrentElevationRad - trueEl;
        gunner.LastAimErrorRad = DeterministicMath.Sqrt(errAz * errAz + errEl * errEl);

        // Acquisition countdown before first burst.
        if (gunner.AcquisitionRemainingSec > 0.0)
        {
            gunner.AcquisitionRemainingSec = DeterministicMath.Max(0.0, gunner.AcquisitionRemainingSec - dt);
            return;
        }

        double clampedTempo = double.IsFinite(fireTempoScale) ? DeterministicMath.Clamp(fireTempoScale, 0.0, 2.0) : 1.0;
        if (clampedTempo <= 0.0 || gunner.ReloadRemainingSec > 0.0 || gunner.OverheatCooldownSec > 0.0 || !turret.LaidToleranceMet)
        {
            gunner.BurstActive = false;
            gunner.WalkInSec = DeterministicMath.Max(0.0, gunner.WalkInSec - dt * 0.25);
            return;
        }

        // 7. Disciplined burst / observation-pause duty cycle & true sub-tick cyclic emission.
        gunner.BurstTimerSec -= dt;
        if (gunner.BurstTimerSec <= 0.0)
        {
            gunner.BurstActive = !gunner.BurstActive;
            if (gunner.BurstActive)
            {
                double bMin = spec.BurstMinSec > 0.2 ? spec.BurstMinSec : 1.1;
                double bMax = spec.BurstMaxSec >= bMin ? spec.BurstMaxSec : bMin + 0.9;
                double burstScale = clampedTempo < 1.0 ? DeterministicMath.Sqrt(clampedTempo) : 1.0;
                gunner.BurstTimerSec = DeterministicMath.Max(0.30, DeterministicMath.Lerp(bMin, bMax, rng.NextDouble()) * burstScale);
            }
            else
            {
                // Brief pause (0.5..1.1 s at 1.0 tempo) to observe tracer curve before next burst.
                double pauseScale = clampedTempo < 1.0 ? (1.0 / DeterministicMath.Max(0.15, clampedTempo)) : 1.0;
                gunner.BurstTimerSec = (0.50 + 0.60 * rng.NextDouble()) * pauseScale;
                gunner.RoundAccum = 0.0;
            }
        }

        if (!gunner.BurstActive || spec.FireRateRpm <= 0.0)
        {
            gunner.WalkInSec = DeterministicMath.Max(0.0, gunner.WalkInSec - dt * 0.15);
            return;
        }

        // Advance tracer walk-in strictly while actively observing live tracers fired on target.
        gunner.WalkInSec = DeterministicMath.Min(WalkInFullSec + 1.0, gunner.WalkInSec + dt);

        double roundsThisTick = dt * (spec.FireRateRpm / 60.0);
        gunner.RoundAccum += roundsThisTick;
        int wholeRounds = (int)DeterministicMath.Floor(gunner.RoundAccum);
        if (wholeRounds <= 0)
        {
            return;
        }
        gunner.RoundAccum -= wholeRounds;

        // Pool-saturation protection: when pool > 75% full, pack 2-round paired slugs for high-RPM mounts.
        bool packPaired = pool.ActiveCount > (AaaProjectilePool.MaxProjectiles * 3) / 4 && wholeRounds >= 2;
        int stepStride = packPaired ? 2 : 1;

        bool hasSelfDestruct = spec.FuzeKind == AaaFuzeKind.ImpactSelfDestruct && spec.SelfDestructSec > 0.0;
        AaaProjectileKind projKind = hasSelfDestruct ? AaaProjectileKind.LightSelfDestruct : AaaProjectileKind.LightImpact;
        // Combine single-shot barrel dispersion with realistic full-auto carriage/chassis recoil vibration.
        double staticDispRad = (spec.GunDispersionMil > 0.0 ? spec.GunDispersionMil : 4.0) * 0.001;
        double recoilVibRad = (spec.CaliberMm >= 35.0 ? 3.5 : (spec.BarrelCount >= 4 ? 7.2 : 4.8)) * 0.001;
        double barrelDispRad = DeterministicMath.Sqrt(staticDispRad * staticDispRad + recoilVibRad * recoilVibRad);
        int tracerInterval = spec.TracerInterval > 0 ? spec.TracerInterval : 1;
        int firedCount = 0;

        // Derive current barrel orthonormal frame from TrackedLos frame via small-angle rotation when close
        // (accurate to < 0.1 mil for |d| <= 0.25 rad; eliminates 4 polynomial trig calls per mount per tick).
        double dCurAz = AaaTurretKinematics.WrapAngleRad(turret.CurrentAzimuthRad - gunner.TrackedLosAzRad);
        double dCurEl = turret.CurrentElevationRad - gunner.TrackedLosElRad;
        double bCosAz, bSinAz, bCosEl, bSinEl;
        if (DeterministicMath.Abs(dCurAz) <= 0.30 && DeterministicMath.Abs(dCurEl) <= 0.30)
        {
            double da2 = dCurAz * dCurAz;
            double cDa = 1.0 - da2 * (0.5 - da2 * (1.0 / 24.0));
            double sDa = dCurAz * (1.0 - da2 * (1.0 / 6.0));
            bCosAz = cosAz * cDa - sinAz * sDa;
            bSinAz = sinAz * cDa + cosAz * sDa;

            double de2 = dCurEl * dCurEl;
            double cDe = 1.0 - de2 * (0.5 - de2 * (1.0 / 24.0));
            double sDe = dCurEl * (1.0 - de2 * (1.0 / 6.0));
            bCosEl = cosEl * cDe - sinEl * sDe;
            bSinEl = sinEl * cDe + cosEl * sDe;
        }
        else
        {
            bCosEl = DeterministicMath.Cos(turret.CurrentElevationRad);
            bSinEl = DeterministicMath.Sin(turret.CurrentElevationRad);
            bCosAz = DeterministicMath.Cos(turret.CurrentAzimuthRad);
            bSinAz = DeterministicMath.Sin(turret.CurrentAzimuthRad);
        }
        Vec3 barrelFwd = new(bSinAz * bCosEl, bCosAz * bCosEl, bSinEl);
        Vec3 barrelRight = new(bCosAz, -bSinAz, 0.0);
        Vec3 barrelUp = new(-bSinAz * bSinEl, -bCosAz * bSinEl, bCosEl);
        Vec3 lastLaunchVel = default;

        for (int r = 0; r < wholeRounds; r += stepStride)
        {
            if (gunner.RoundsInMagazine <= 0)
            {
                gunner.BurstActive = false;
                gunner.ReloadRemainingSec = spec.ReloadSec > 0.1 ? spec.ReloadSec : 2.5;
                gunner.RoundsInMagazine = spec.MagazineCapacity > 0 ? spec.MagazineCapacity : 20;
                gunner.RoundAccum = 0.0;
                break;
            }

            if (gunner.HeatRounds >= maxHeat)
            {
                gunner.BurstActive = false;
                gunner.OverheatCooldownSec = spec.CooldownSec > 0.5 ? spec.CooldownSec : 5.0;
                gunner.RoundAccum = 0.0;
                break;
            }

            int consume = System.Math.Min(stepStride, gunner.RoundsInMagazine);
            gunner.RoundsInMagazine -= consume;
            gunner.HeatRounds += consume;
            gunner.TotalRoundsFired += consume;
            firedCount += consume;

            double dAzDisp = FastNormal(ref rng) * barrelDispRad;
            double dElDisp = FastNormal(ref rng) * barrelDispRad;
            Vec3 launchDir = (barrelFwd + barrelRight * dAzDisp + barrelUp * dElDisp).NormalizedOrZero();
            Vec3 launchVel = launchDir * spec.MuzzleVelocityMs + platformVelocity;
            lastLaunchVel = launchVel;

            bool isTracer = (gunner.RoundCounter++ % tracerInterval) == 0;
            double sdSec = hasSelfDestruct
                ? DeterministicMath.Max(0.5, spec.SelfDestructSec + FastNormal(ref rng) * spec.FuzeScatterSec)
                : 0.0;
            byte seed = (byte)(rng.NextUInt64() & 0xFFUL);

            // Sub-tick spatial stagger so burst rounds form a real spaced stream instead of overlapping on one point.
            double subFrac = (double)r / DeterministicMath.Max(1, wholeRounds);
            Vec3 spawnPos = muzzlePos + launchVel * (subFrac * dt * 0.5);

            pool.Spawn(
                siteOrEntityId,
                unitIndex,
                faction,
                projKind,
                spawnPos,
                launchVel,
                leadAimPoint,
                spec.MuzzleVelocityMs,
                fuzeTimeSec: 0.0,
                minFuzeSec: spec.MinFuzeSec,
                selfDestructSec: sdSec,
                tracerBurnSec: isTracer ? spec.TracerBurnSec : 0.0,
                spec.CaliberMm,
                spec.ShellMassKg,
                spec.ExplosiveMassKg,
                dragAreaOver2Mass,
                spec.DirectDamage * consume,
                groundAltM,
                vtWillFunction: false,
                seed);

            if (gunner.RoundsInMagazine <= 0)
            {
                gunner.BurstActive = false;
                gunner.ReloadRemainingSec = spec.ReloadSec > 0.1 ? spec.ReloadSec : 2.5;
                gunner.RoundsInMagazine = spec.MagazineCapacity > 0 ? spec.MagazineCapacity : 20;
                gunner.RoundAccum = 0.0;
                break;
            }
        }

        if (firedCount > 0 && fireCount < fireOut.Length)
        {
            fireOut[fireCount++] = new AaaFireRecord(
                siteOrEntityId,
                unitIndex,
                AaaFireEventKind.LightTracer,
                muzzlePos,
                RadiusCode: 1,
                Seed: (byte)(gunner.RoundCounter & 0xFF),
                Velocity: lastLaunchVel,
                Faction: faction,
                CaliberCode: AaaFireRecord.EncodeCaliberCode(spec.CaliberMm));
        }
    }

    /// <summary>Fast pure IEEE-754 rational atan2 accurate to &lt; 0.08 mil (~0.0046 deg), 0 loops, 0 Sqrt.</summary>
    private static double FastAtan2(double y, double x)
    {
        if (x == 0.0 && y == 0.0) return 0.0;
        double ax = x < 0.0 ? -x : x;
        double ay = y < 0.0 ? -y : y;
        double a;
        if (ay <= ax)
        {
            double z = ay / ax;
            double z2 = z * z;
            a = z * (1.0 + 0.372003 * z2) / (1.0 + z2 * (0.703384 + 0.043562 * z2));
        }
        else
        {
            double z = ax / ay;
            double z2 = z * z;
            a = DeterministicMath.HalfPi - z * (1.0 + 0.372003 * z2) / (1.0 + z2 * (0.703384 + 0.043562 * z2));
        }

        if (x >= 0.0) return y >= 0.0 ? a : -a;
        return y >= 0.0 ? DeterministicMath.Pi - a : a - DeterministicMath.Pi;
    }

    /// <summary>Fast zero-transcendental Irwin-Hall(3) unit-variance Gaussian approximation (mean 0, std 1).</summary>
    private static double FastNormal(ref DeterministicRandom rng) =>
        (rng.NextDouble() + rng.NextDouble() + rng.NextDouble() - 1.5) * 2.0;

    private static double ResolveRangeErrorFrac(AaaLightSightTier tier, double specRangeErr)
    {
        double tierDefault = tier switch
        {
            AaaLightSightTier.LightDirector => 0.08,
            AaaLightSightTier.GyroSight => 0.13,
            AaaLightSightTier.CourseSpeedSight => 0.16,
            _ => 0.28,
        };
        if (tier == AaaLightSightTier.LightDirector)
        {
            return DeterministicMath.Min(tierDefault, specRangeErr > 0.0 ? specRangeErr : tierDefault);
        }

        return specRangeErr > 0.0 ? specRangeErr : tierDefault;
    }
}
