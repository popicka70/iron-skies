using System;
using IronSkies.FlightModel.Ai;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Combat;

public sealed partial class AaaBatteryModel
{
    /// <summary>Reads a unit's live physical azimuth and elevation angles (rad, ENU) with zero allocations.</summary>
    public bool GetUnitAimAngles(int siteIndex, int unitIndex, out double azimuthRad, out double elevationRad)
    {
        if ((uint)siteIndex >= (uint)_sites.Length)
        {
            azimuthRad = 0.0;
            elevationRad = 0.0;
            return false;
        }

        ref readonly RuntimeSite site = ref _sites[siteIndex];
        if ((uint)unitIndex >= (uint)site.UnitCount)
        {
            azimuthRad = 0.0;
            elevationRad = 0.0;
            return false;
        }

        ref readonly RuntimeUnit u = ref _units[site.UnitOffset + unitIndex];
        azimuthRad = u.Turret.CurrentAzimuthRad;
        elevationRad = u.Turret.CurrentElevationRad;
        return true;
    }

    /// <summary>Reads the doctrinal firing mode of a site's heavy director (0 B alloc).</summary>
    public AaaHeavyFireMode GetSiteFireMode(int siteIndex) =>
        (uint)siteIndex < (uint)_sites.Length ? _directors[siteIndex].Mode : AaaHeavyFireMode.Idle;

    /// <summary>Reads live turret laying, zenith saturation, and salvo commit status for one unit (0 B alloc).</summary>
    public bool GetUnitTurretStatus(
        int siteIndex,
        int unitIndex,
        out bool laidOnTarget,
        out bool zenithSaturated,
        out bool salvoCommitted,
        out double slewUtil01)
    {
        if ((uint)siteIndex >= (uint)_sites.Length)
        {
            laidOnTarget = false;
            zenithSaturated = false;
            salvoCommitted = false;
            slewUtil01 = 0.0;
            return false;
        }

        ref readonly RuntimeSite site = ref _sites[siteIndex];
        if ((uint)unitIndex >= (uint)site.UnitCount)
        {
            laidOnTarget = false;
            zenithSaturated = false;
            salvoCommitted = false;
            slewUtil01 = 0.0;
            return false;
        }

        ref readonly AaaTurretState t = ref _units[site.UnitOffset + unitIndex].Turret;
        laidOnTarget = t.LaidToleranceMet;
        zenithSaturated = t.ZenithSaturated;
        salvoCommitted = t.SalvoCommitted;
        slewUtil01 = t.SlewRateUtil01;
        return true;
    }

    /// <summary>Reads a site director's filtered track state (position, velocity, maneuver innovation ratio).</summary>
    public bool TryGetSiteDirectorTrack(
        int siteIndex,
        out uint trackedAircraftId,
        out Vec3 estPosition,
        out Vec3 estVelocity,
        out double maneuverRatio)
    {
        if ((uint)siteIndex < (uint)_sites.Length && _directors[siteIndex].HasTrack)
        {
            ref readonly AaaBatteryDirectorState d = ref _directors[siteIndex];
            trackedAircraftId = d.TrackedAircraftId;
            estPosition = d.EstPosition;
            estVelocity = d.EstVelocity;
            maneuverRatio = d.ManeuverRatioEma;
            return true;
        }

        trackedAircraftId = 0u;
        estPosition = Vec3.Zero;
        estVelocity = Vec3.Zero;
        maneuverRatio = 0.0;
        return false;
    }

    private AaaSensorMeasurementSpec EvaluateSensorsDetailed(
        int siteIndex,
        Vec3 targetPosition,
        double targetAglM,
        double sunElevationDeg,
        ILineOfSightQuery? cloudSight,
        IAaaTerrainLosQuery? terrainLos,
        bool requireSearchlightCapture)
    {
        ref readonly RuntimeSite site = ref _sites[siteIndex];
        bool isNight = !double.IsFinite(sunElevationDeg) || sunElevationDeg < DuskSunThresholdDeg;
        double effAgl = double.IsFinite(targetAglM) ? targetAglM : (targetPosition.Z - site.Position.Z);

        bool hasEw = false;
        bool hasFcRadar = false;
        bool hasOptical = false;
        bool hasSearchlight = false;

        double bestFcRangeSigma = double.PositiveInfinity;
        double bestFcAngleRad = 0.25 * DeterministicMath.DegToRad;
        double bestFcSmooth = 8.0;
        double bestFcAcq = 7.5;
        Vec3 bestFcPos = site.Position;

        double bestOptRangeSigma = double.PositiveInfinity;
        double bestOptSmooth = 8.0;
        double bestOptAcq = 7.0;
        Vec3 bestOptPos = site.Position;

        for (int i = 0; i < site.UnitCount; i++)
        {
            ref readonly RuntimeUnit u = ref _units[site.UnitOffset + i];
            if (u.Destroyed || u.SuppressionRemainingSec > 0.0)
            {
                continue;
            }

            Vec3 disp = targetPosition - u.Position;
            double dist = disp.Length;
            if (dist > u.Spec.DetectRangeM)
            {
                continue;
            }

            switch (u.Spec.Category)
            {
                case AaaEquipmentCategory.EarlyWarningRadar:
                    if (AaaSensorTracker.IsRadarClutterClear(u.Spec, u.Position, targetPosition, effAgl)
                        && (terrainLos is null || terrainLos.IsLineClear(u.Position, targetPosition)))
                    {
                        hasEw = true;
                    }
                    break;

                case AaaEquipmentCategory.FireControlRadar:
                    if (AaaSensorTracker.IsRadarClutterClear(u.Spec, u.Position, targetPosition, effAgl)
                        && (terrainLos is null || terrainLos.IsLineClear(u.Position, targetPosition)))
                    {
                        hasFcRadar = true;
                        double rSig = u.Spec.RadarRangeSigmaM > 0.0 ? u.Spec.RadarRangeSigmaM : 35.0;
                        if (rSig < bestFcRangeSigma)
                        {
                            bestFcRangeSigma = rSig;
                            bestFcAngleRad = (u.Spec.RadarAngleSigmaDeg > 0.0 ? u.Spec.RadarAngleSigmaDeg : 0.25)
                                * DeterministicMath.DegToRad;
                            bestFcSmooth = u.Spec.DirectorSmoothSec > 0.0 ? u.Spec.DirectorSmoothSec : 8.0;
                            bestFcAcq = u.Spec.AcquisitionSec > 0.0 ? u.Spec.AcquisitionSec : 7.5;
                            bestFcPos = u.Position;
                        }
                    }
                    break;

                case AaaEquipmentCategory.OpticalDirector:
                    if (!isNight
                        && (terrainLos is null || terrainLos.IsLineClear(u.Position, targetPosition))
                        && (cloudSight is null || cloudSight.IsClear(u.Position, disp)))
                    {
                        hasOptical = true;
                        bool glare = AaaSensorTracker.IsInSunGlare(disp, sunElevationDeg);
                        double rSig = AaaSensorTracker.ComputeStereoRangeSigmaM(
                            dist,
                            u.Spec.StereoBaseM > 0.0 ? u.Spec.StereoBaseM : 4.0,
                            u.Spec.StereoMagnification > 0.0 ? u.Spec.StereoMagnification : 24.0,
                            glare);
                        if (rSig < bestOptRangeSigma)
                        {
                            bestOptRangeSigma = rSig;
                            bestOptSmooth = u.Spec.DirectorSmoothSec > 0.0 ? u.Spec.DirectorSmoothSec : 8.0;
                            bestOptAcq = u.Spec.AcquisitionSec > 0.0 ? u.Spec.AcquisitionSec : 7.0;
                            bestOptPos = u.Position;
                        }
                    }
                    break;

                case AaaEquipmentCategory.Searchlight:
                    if (isNight
                        && (!requireSearchlightCapture || u.Turret.SearchlightLocked)
                        && (terrainLos is null || terrainLos.IsLineClear(u.Position, targetPosition))
                        && (cloudSight is null || cloudSight.IsClear(u.Position, disp)))
                    {
                        hasSearchlight = true;
                    }
                    break;
            }
        }

        // Spec 0162: Searchlight capture restores OpticalDirector accuracy at night (never FireControlRadar).
        AaaSensorTier tier = hasFcRadar
            ? AaaSensorTier.FireControlRadar
            : ((hasOptical || hasSearchlight) ? AaaSensorTier.OpticalDirector : AaaSensorTier.DegradedBarrage);

        var state = new AaaSensorState(hasEw, hasFcRadar, hasOptical, hasSearchlight, tier);
        if (tier == AaaSensorTier.FireControlRadar)
        {
            return new AaaSensorMeasurementSpec(state, bestFcRangeSigma, bestFcAngleRad, bestFcSmooth, bestFcAcq, bestFcPos);
        }

        if (tier == AaaSensorTier.OpticalDirector)
        {
            double optRange = double.IsFinite(bestOptRangeSigma)
                ? bestOptRangeSigma
                : AaaSensorTracker.ComputeStereoRangeSigmaM((targetPosition - site.Position).Length, 4.0, 24.0, false) * 1.35;
            double optAngle = hasOptical
                ? AaaSensorTracker.DefaultOpticalAngleSigmaRad
                : AaaSensorTracker.DefaultOpticalAngleSigmaRad * 1.45;
            return new AaaSensorMeasurementSpec(state, optRange, optAngle, bestOptSmooth, bestOptAcq, bestOptPos);
        }

        return new AaaSensorMeasurementSpec(
            state,
            AaaSensorTracker.DefaultBarrageRangeSigmaM,
            AaaSensorTracker.DefaultBarrageAngleSigmaRad,
            DirectorSmoothSec: 10.0,
            AcquisitionSec: 6.0,
            SensorPosition: site.Position);
    }

    private void StepHeavyDirectorTick(
        int siteIndex,
        double stepDt,
        ReadOnlySpan<AaaAircraftTarget> targets,
        double sunElevationDeg,
        ILineOfSightQuery? cloudSight,
        Vec3 windVelocity,
        IAaaTerrainLosQuery? terrainLos)
    {
        ref RuntimeSite site = ref _sites[siteIndex];
        ref AaaBatteryDirectorState dir = ref _directors[siteIndex];

        int heavyTargetIdx = AaaBatteryDirector.SelectHeavyTarget(
            site.Position,
            site.Faction,
            site.HeavyMinRangeM,
            site.HeavyMaxRangeM,
            site.HeavyMinAltM,
            site.HeavyMaxAltM,
            dir.HasTrack ? dir.TrackedAircraftId : 0u,
            targets);

        if (heavyTargetIdx < 0)
        {
            // Even when no aircraft fits the heavy envelope, update sector alert from any hostile in bubble.
            site.SectorAlert = false;
            for (int t = 0; t < targets.Length; t++)
            {
                if (!AircraftFactionResolver.AreHostile(site.Faction, targets[t].Faction)) continue;
                double agl = AaaSensorTracker.ResolveTargetAglM(in targets[t], site.Position.Z);
                AaaSensorState alertCheck = EvaluateSensorsDetailed(
                    siteIndex, targets[t].Position, agl, sunElevationDeg, cloudSight, terrainLos, requireSearchlightCapture: true).State;
                if (alertCheck.HasEarlyWarning || alertCheck.HasFireControlRadar || alertCheck.HasSearchlightLock)
                {
                    site.SectorAlert = true;
                    break;
                }
            }

            AaaBatteryDirector.StepNoTarget(ref dir, stepDt);
            ClearHeavyGunCommands(ref site);
            StepSearchlights(ref site, hasTarget: false, Vec3.Zero, sunElevationDeg, cloudSight, terrainLos, stepDt);
            return;
        }

        ref readonly AaaAircraftTarget heavyTarget = ref targets[heavyTargetIdx];
        double targetAgl = AaaSensorTracker.ResolveTargetAglM(in heavyTarget, site.Position.Z);

        // Slew night searchlights toward target first so beam capture feeds night optical tracking.
        StepSearchlights(ref site, hasTarget: true, heavyTarget.Position, sunElevationDeg, cloudSight, terrainLos, stepDt);

        AaaSensorMeasurementSpec sensor = EvaluateSensorsDetailed(
            siteIndex,
            heavyTarget.Position,
            targetAgl,
            sunElevationDeg,
            cloudSight,
            terrainLos,
            requireSearchlightCapture: true);

        site.SectorAlert = sensor.State.HasEarlyWarning
            || sensor.State.HasFireControlRadar
            || sensor.State.HasSearchlightLock;

        if (!site.HasHeavyGuns)
        {
            return;
        }

        // Director updates strictly from targetTruePos (NEVER heavyTarget.Velocity!).
        AaaBatteryDirector.StepDirector(
            ref dir,
            site.Position,
            site.Faction,
            heavyTarget.AircraftId,
            heavyTarget.Position,
            in sensor,
            site.HeavyMaxTraverseRadSec,
            stepDt,
            targets,
            ref _rng);

        // Issue parallax-corrected laying commands to each surviving heavy gun in the battery.
        int gunOrdinal = 0;
        for (int uIdx = 0; uIdx < site.UnitCount; uIdx++)
        {
            ref RuntimeUnit u = ref _units[site.UnitOffset + uIdx];
            if (u.Spec.Category != AaaEquipmentCategory.HeavyGun)
            {
                continue;
            }

            int ordinal = gunOrdinal++;
            if (u.Destroyed || u.SuppressionRemainingSec > 0.0 || u.BallisticsTable is null)
            {
                u.HasDirectorCommand = false;
                u.CommandCanCommit = false;
                u.Turret.SalvoCommitted = false;
                continue;
            }

            if (dir.Mode is AaaHeavyFireMode.Idle or AaaHeavyFireMode.HoldFireFriendly)
            {
                u.HasDirectorCommand = false;
                u.CommandCanCommit = false;
                u.Turret.SalvoCommitted = false;
                continue;
            }

            if (u.Turret.SalvoCommitted)
            {
                continue;
            }

            Vec3 muzzlePos = u.Position + new Vec3(0.0, 0.0, 2.0);
            AaaBallisticShotSolution sol;
            Vec3 aimPoint;
            double azRate = 0.0;
            double elRate = 0.0;

            if (dir.Mode == AaaHeavyFireMode.Acquiring)
            {
                // Slew barrels onto rough director bearing during acquisition, but hold fire until settled.
                AaaTurretKinematics.ComputeAngles(dir.EstPosition - muzzlePos, out double roughAz, out double roughEl);
                AaaTurretKinematics.ComputeAngularRates(muzzlePos, dir.EstPosition, dir.EstVelocity, out azRate, out elRate, out _);
                u.HasDirectorCommand = true;
                u.CommandCanCommit = false;
                u.CmdAzimuthRad = roughAz;
                u.CmdElevationRad = roughEl;
                u.CmdAzRateRadSec = azRate;
                u.CmdElRateRadSec = elRate;
                u.CmdAimPoint = dir.EstPosition;
                u.CmdTofSec = 0.0;
                continue;
            }

            if (dir.Mode == AaaHeavyFireMode.BoxBarrage)
            {
                aimPoint = AaaBatteryDirector.ComputeBarrageAimPoint(in dir, ordinal, ref _rng);
                sol = u.BallisticsTable.SolveForAimPoint(muzzlePos, aimPoint, windVelocity, refineExact: false);
            }
            else
            {
                // PredictedContinuous (Kommandoverfahren): solve full T_pred = t_dead + t_flight using ONLY EstVelocity!
                sol = u.BallisticsTable.SolveMovingIntercept(
                    muzzlePos,
                    dir.EstPosition,
                    dir.EstVelocity,
                    windVelocity,
                    u.Spec.DeadTimeSec,
                    out aimPoint,
                    refineExact: false);
                AaaTurretKinematics.ComputeAngularRates(muzzlePos, aimPoint, dir.EstVelocity, out azRate, out elRate, out _);
            }

            if (!sol.Valid)
            {
                u.HasDirectorCommand = false;
                u.CommandCanCommit = false;
                continue;
            }

            u.HasDirectorCommand = true;
            u.CommandCanCommit = true;
            u.CmdAzimuthRad = sol.AzimuthRad;
            u.CmdElevationRad = sol.ElevationRad;
            u.CmdTofSec = sol.TimeOfFlightSec;
            u.CmdAzRateRadSec = azRate;
            u.CmdElRateRadSec = elRate;
            u.CmdAimPoint = aimPoint;
        }
    }

    private void StepHeavyKinematicsAndCommits(int siteIndex, double dt, Vec3 windVelocity)
    {
        ref RuntimeSite site = ref _sites[siteIndex];
        if (!site.HasHeavyGuns)
        {
            return;
        }

        ref readonly AaaBatteryDirectorState dir = ref _directors[siteIndex];
        int heavyOrdinal = 0;

        for (int uIdx = 0; uIdx < site.UnitCount; uIdx++)
        {
            ref RuntimeUnit u = ref _units[site.UnitOffset + uIdx];
            if (u.Spec.Category != AaaEquipmentCategory.HeavyGun)
            {
                continue;
            }

            int ordinal = heavyOrdinal++;
            if (u.Destroyed || u.SuppressionRemainingSec > 0.0)
            {
                u.Turret.SalvoCommitted = false;
                u.Turret.LaidToleranceMet = false;
                continue;
            }

            double speedScale = u.Hp < u.Spec.MaxHp * 0.85 ? AaaTurretKinematics.DamagedSlewScale : 1.0;

            if (u.Turret.SalvoCommitted)
            {
                // Crew is ramming/setting the committed round; fine-slew to committed angles while dead-time counts down.
                AaaTurretKinematics.StepSlew(
                    ref u.Turret,
                    u.Turret.CommittedAzimuthRad,
                    u.Turret.CommittedElevationRad,
                    u.Spec,
                    speedScale,
                    dt);

                if (dir.Mode == AaaHeavyFireMode.HoldFireFriendly)
                {
                    u.Turret.SalvoCommitted = false;
                    continue;
                }

                u.Turret.DeadTimeRemainingSec -= dt;
                if (u.Turret.DeadTimeRemainingSec <= 0.0)
                {
                    FireCommittedHeavyShell(ref site, uIdx, ref u);
                }

                continue;
            }

            if (!u.HasDirectorCommand)
            {
                u.Turret.LaidToleranceMet = false;
                continue;
            }

            AaaTurretKinematics.StepSlew(
                ref u.Turret,
                u.CmdAzimuthRad,
                u.CmdElevationRad,
                u.Spec,
                speedScale,
                dt,
                u.CmdAzRateRadSec,
                u.CmdElRateRadSec);

            if (!u.CommandCanCommit || !u.Turret.LaidToleranceMet || u.FireCooldownSec > 0.0
                || u.Spec.FireRateRpm <= 0.0 || EffectiveFireTempoScale <= 0.0)
            {
                continue;
            }

            // Gun laid within 1.5° and unsuppressed -> commit round to fuze setter & breech for t_dead.
            Vec3 muzzlePos = u.Position + new Vec3(0.0, 0.0, 2.0);
            Vec3 commitAim = dir.Mode == AaaHeavyFireMode.PredictedContinuous
                ? u.CmdAimPoint + dir.EstVelocity * site.TickAccumSec
                : u.CmdAimPoint;
            AaaBallisticShotSolution exact = u.BallisticsTable is not null
                ? u.BallisticsTable.SolveForAimPoint(muzzlePos, commitAim, windVelocity, refineExact: false)
                : default;
            if (!exact.Valid)
            {
                continue;
            }

            // Mechanical barrel-to-barrel dispersion (1.5–3.0 mil).
            double dispRad = (u.Spec.GunDispersionMil > 0.0 ? u.Spec.GunDispersionMil : 2.0) * 0.001;
            double azScatter = AaaSensorTracker.SampleNormal(dispRad, ref _rng);
            double elScatter = AaaSensorTracker.SampleNormal(dispRad, ref _rng);

            bool useVt = AaaFuzePolicy.IsVtFuzeAllowed(u.Spec, MissionDate, site.ZoneKind);
            double fuzeTime;
            if (useVt)
            {
                fuzeTime = DeterministicMath.Clamp(exact.TimeOfFlightSec + 2.0, u.Spec.MinFuzeSec, u.Spec.MaxFuzeSec);
            }
            else
            {
                double fuzeErr = AaaSensorTracker.SampleNormal(u.Spec.FuzeScatterSec, ref _rng);
                fuzeTime = DeterministicMath.Clamp(exact.TimeOfFlightSec + fuzeErr, u.Spec.MinFuzeSec, u.Spec.MaxFuzeSec);
            }

            u.Turret.SalvoCommitted = true;
            u.Turret.DeadTimeRemainingSec = DeterministicMath.Max(0.05, u.Spec.DeadTimeSec + (ordinal & 3) * 0.06);
            u.Turret.CommittedAzimuthRad = AaaTurretKinematics.WrapAngleRad(exact.AzimuthRad + azScatter);
            u.Turret.CommittedElevationRad = DeterministicMath.Clamp(
                exact.ElevationRad + elScatter,
                u.Spec.MinElevationDeg * DeterministicMath.DegToRad,
                u.Spec.MaxElevationDeg * DeterministicMath.DegToRad);
            u.Turret.CommittedFuzeSec = fuzeTime;
            u.Turret.CommittedAimPoint = commitAim;
            u.Turret.CommittedVt = useVt;
        }
    }

    private void FireCommittedHeavyShell(ref RuntimeSite site, int uIdx, ref RuntimeUnit u)
    {
        u.Turret.SalvoCommitted = false;
        double tempo = EffectiveFireTempoScale;
        double shotPeriod = (60.0 / u.Spec.FireRateRpm) / DeterministicMath.Max(0.10, tempo);
        // Dead time already elapsed while ramming/setting the fuze; remaining cooldown covers breech reload.
        u.FireCooldownSec = DeterministicMath.Max(0.5, shotPeriod - u.Spec.DeadTimeSec);

        Vec3 muzzlePos = u.Position + new Vec3(0.0, 0.0, 2.0);
        Vec3 launchDir = AaaTurretKinematics.DirectionFromAngles(
            u.Turret.CommittedAzimuthRad,
            u.Turret.CommittedElevationRad);
        byte shotSeed = (byte)(_rng.NextUInt64() & 0xFFUL);
        bool vtWillFunction = u.Turret.CommittedVt && (_rng.NextDouble() < AaaFuzePolicy.VtDefaultReliability);

        Vec3 launchVelocity = launchDir * u.Spec.MuzzleVelocityMs;
        byte calCode = AaaFireRecord.EncodeCaliberCode(u.Spec.CaliberMm);
        _projectiles.Spawn(
            site.SiteId,
            (byte)uIdx,
            site.Faction,
            u.Turret.CommittedVt ? AaaProjectileKind.HeavyVt : AaaProjectileKind.HeavyTimed,
            muzzlePos,
            launchVelocity,
            u.Turret.CommittedAimPoint,
            u.Spec.MuzzleVelocityMs,
            u.Turret.CommittedFuzeSec,
            u.Spec.MinFuzeSec,
            selfDestructSec: 0.0,
            tracerBurnSec: u.Spec.TracerBurnSec,
            u.Spec.CaliberMm,
            u.Spec.ShellMassKg,
            u.Spec.ExplosiveMassKg,
            u.DragAreaOver2Mass,
            u.Spec.DirectDamage,
            u.Position.Z,
            vtWillFunction,
            shotSeed);

        EmitFireEvent(
            site.SiteId,
            (byte)uIdx,
            AaaFireEventKind.HeavyMuzzleFire,
            muzzlePos,
            radiusCode: calCode >= 3 ? (byte)3 : (byte)2,
            seed: shotSeed,
            velocity: launchVelocity,
            faction: site.Faction,
            caliberCode: calCode);
    }

    private void StepSearchlights(
        ref RuntimeSite site,
        bool hasTarget,
        Vec3 targetPos,
        double sunElevationDeg,
        ILineOfSightQuery? cloudSight,
        IAaaTerrainLosQuery? terrainLos,
        double dt)
    {
        bool isNight = !double.IsFinite(sunElevationDeg) || sunElevationDeg < DuskSunThresholdDeg;
        for (int uIdx = 0; uIdx < site.UnitCount; uIdx++)
        {
            ref RuntimeUnit u = ref _units[site.UnitOffset + uIdx];
            if (u.Spec.Category != AaaEquipmentCategory.Searchlight)
            {
                continue;
            }

            if (!isNight || !hasTarget || u.Destroyed || u.SuppressionRemainingSec > 0.0)
            {
                u.Turret.SearchlightCaptureSec = 0.0;
                u.Turret.SearchlightLocked = false;
                continue;
            }

            Vec3 disp = targetPos - u.Position;
            double dist = disp.Length;
            bool clear = dist <= u.Spec.DetectRangeM
                && (terrainLos is null || terrainLos.IsLineClear(u.Position, targetPos))
                && (cloudSight is null || cloudSight.IsClear(u.Position, disp));
            if (!clear)
            {
                u.Turret.SearchlightCaptureSec = DeterministicMath.Max(0.0, u.Turret.SearchlightCaptureSec - dt);
                if (u.Turret.SearchlightCaptureSec <= 0.0)
                {
                    u.Turret.SearchlightLocked = false;
                }
                continue;
            }

            AaaTurretKinematics.ComputeAngles(disp, out double az, out double el);
            double speedScale = u.Hp < u.Spec.MaxHp * 0.85 ? AaaTurretKinematics.DamagedSlewScale : 1.0;
            AaaTurretKinematics.StepSlew(
                ref u.Turret, az, el, u.Spec, speedScale, dt,
                laidToleranceRad: AaaTurretKinematics.SearchlightCaptureToleranceRad);

            double captureNeeded = u.Spec.AcquisitionSec > 0.5 ? u.Spec.AcquisitionSec : 3.0;
            if (u.Turret.LaidToleranceMet)
            {
                u.Turret.SearchlightCaptureSec = DeterministicMath.Min(captureNeeded + 2.0, u.Turret.SearchlightCaptureSec + dt);
                if (u.Turret.SearchlightCaptureSec >= captureNeeded)
                {
                    u.Turret.SearchlightLocked = true;
                }
            }
            else
            {
                u.Turret.SearchlightCaptureSec = DeterministicMath.Max(0.0, u.Turret.SearchlightCaptureSec - dt * 0.5);
                if (u.Turret.SearchlightCaptureSec < captureNeeded * 0.5)
                {
                    u.Turret.SearchlightLocked = false;
                }
            }

            Vec3 beamDir = AaaTurretKinematics.DirectionFromAngles(
                u.Turret.CurrentAzimuthRad, u.Turret.CurrentElevationRad);
            EmitFireEvent(
                site.SiteId,
                (byte)uIdx,
                AaaFireEventKind.SearchlightLock,
                u.Position,
                radiusCode: u.Turret.SearchlightLocked ? (byte)1 : (byte)0,
                seed: (byte)((site.SiteId * 31 + uIdx * 17) & 0xFF),
                velocity: beamDir * 4800.0,
                faction: site.Faction,
                caliberCode: 0);
        }
    }

    /// <summary>
    /// Copies active, surviving, unsuppressed night searchlight beams within <paramref name="maxRangeM"/>
    /// of <paramref name="focusEastM"/>, <paramref name="focusNorthM"/> (0 B alloc; Spec 0164).
    /// Destroying or suppressing a searchlight unit immediately removes its beam from the returned span.
    /// </summary>
    public int CopyActiveSearchlightBeams(
        double sunElevationDeg,
        double focusEastM,
        double focusNorthM,
        double maxRangeM,
        Span<AaaSearchlightBeamInfo> destination)
    {
        if (destination.IsEmpty
            || !double.IsFinite(sunElevationDeg)
            || sunElevationDeg >= DuskSunThresholdDeg)
        {
            return 0;
        }

        double maxR2 = maxRangeM > 0.0 ? maxRangeM * maxRangeM : double.PositiveInfinity;
        int written = 0;

        for (int s = 0; s < _sites.Length && written < destination.Length; s++)
        {
            ref readonly RuntimeSite site = ref _sites[s];
            double de = site.Position.X - focusEastM;
            double dn = site.Position.Y - focusNorthM;
            if (de * de + dn * dn > maxR2)
            {
                continue;
            }

            for (int uIdx = 0; uIdx < site.UnitCount && written < destination.Length; uIdx++)
            {
                ref readonly RuntimeUnit u = ref _units[site.UnitOffset + uIdx];
                if (u.Spec.Category != AaaEquipmentCategory.Searchlight
                    || u.Destroyed
                    || u.SuppressionRemainingSec > 0.0)
                {
                    continue;
                }

                // Only illuminate when the site is alerted or the lamp is actively sweeping/locked at night.
                uint lampSeed = unchecked((uint)site.SiteId * 0x9E37_79B9u ^ (uint)(uIdx + 1) * 0x85EB_CA6Bu);
                double elRad = DeterministicMath.Clamp(
                    u.Turret.CurrentElevationRad,
                    25.0 * DeterministicMath.DegToRad,
                    85.0 * DeterministicMath.DegToRad);
                destination[written++] = new AaaSearchlightBeamInfo(
                    site.SiteId,
                    (byte)uIdx,
                    site.Faction,
                    u.Position,
                    u.Turret.CurrentAzimuthRad,
                    elRad,
                    u.Turret.SearchlightLocked,
                    lampSeed);
            }
        }

        return written;
    }

    private void ClearHeavyGunCommands(ref RuntimeSite site)
    {
        for (int uIdx = 0; uIdx < site.UnitCount; uIdx++)
        {
            ref RuntimeUnit u = ref _units[site.UnitOffset + uIdx];
            if (u.Spec.Category == AaaEquipmentCategory.HeavyGun)
            {
                u.HasDirectorCommand = false;
                u.CommandCanCommit = false;
                u.Turret.SalvoCommitted = false;
            }
        }
    }

    /// <summary>Reads live light-gunner human tracking, range estimate, walk-in, and magazine state (0 B alloc).</summary>
    public bool TryGetLightGunnerStatus(
        int siteIndex,
        int unitIndex,
        out double estimatedRangeM,
        out double walkInSec,
        out int roundsInMagazine,
        out double reloadRemainingSec,
        out int totalRoundsFired)
    {
        if ((uint)siteIndex < (uint)_sites.Length)
        {
            ref readonly RuntimeSite site = ref _sites[siteIndex];
            if ((uint)unitIndex < (uint)site.UnitCount)
            {
                ref readonly AaaLightGunnerState g = ref _units[site.UnitOffset + unitIndex].LightGunner;
                estimatedRangeM = g.EstimatedRangeM;
                walkInSec = g.WalkInSec;
                roundsInMagazine = g.RoundsInMagazine;
                reloadRemainingSec = g.ReloadRemainingSec;
                totalRoundsFired = g.TotalRoundsFired;
                return true;
            }
        }

        estimatedRangeM = 0.0;
        walkInSec = 0.0;
        roundsInMagazine = 0;
        reloadRemainingSec = 0.0;
        totalRoundsFired = 0;
        return false;
    }

    private void StepLightGunsOnSite(
        int siteIndex,
        double dt,
        ReadOnlySpan<AaaAircraftTarget> targets,
        double sunElevationDeg,
        ILineOfSightQuery? cloudSight,
        Vec3 windVelocity,
        IAaaTerrainLosQuery? terrainLos)
    {
        ref readonly RuntimeSite site = ref _sites[siteIndex];

        // Check once per site whether an intact Kerrison predictor or night searchlight assists light mounts.
        bool hasKerrison = false;
        bool hasSearchlightLock = false;
        for (int i = 0; i < site.UnitCount; i++)
        {
            ref readonly RuntimeUnit probe = ref _units[site.UnitOffset + i];
            if (probe.Destroyed || probe.SuppressionRemainingSec > 0.0)
            {
                continue;
            }

            if (probe.Spec.Category == AaaEquipmentCategory.OpticalDirector
                && string.Equals(probe.Spec.Id, "kerrison-predictor", StringComparison.Ordinal))
            {
                hasKerrison = true;
            }
            else if (probe.Spec.Category == AaaEquipmentCategory.Searchlight && probe.Turret.SearchlightLocked)
            {
                hasSearchlightLock = true;
            }
        }

        for (int uIdx = 0; uIdx < site.UnitCount; uIdx++)
        {
            ref RuntimeUnit u = ref _units[site.UnitOffset + uIdx];
            if (u.Spec.Category != AaaEquipmentCategory.LightGun || u.Destroyed || u.BallisticsTable is null)
            {
                continue;
            }

            Vec3 muzzlePos = u.Position + new Vec3(0.0, 0.0, 1.8);
            int tgtIdx = !targets.IsEmpty
                ? AaaLightGunnerModel.SelectLightTarget(
                    muzzlePos,
                    site.Faction,
                    u.Spec,
                    sunElevationDeg,
                    hasSearchlightLock,
                    cloudSight,
                    terrainLos,
                    u.LightGunner.HasTrack ? u.LightGunner.TrackedAircraftId : 0u,
                    targets)
                : -1;

            bool hasTarget = tgtIdx >= 0;
            uint tgtId = hasTarget ? targets[tgtIdx].AircraftId : 0u;
            Vec3 tgtPos = hasTarget ? targets[tgtIdx].Position : Vec3.Zero;
            double hpRatio = u.Spec.MaxHp > 0.0 ? u.Hp / u.Spec.MaxHp : 1.0;
            bool linkedDirector = hasKerrison && string.Equals(u.Spec.Id, "bofors-40mm", StringComparison.Ordinal);

            AaaLightGunnerModel.StepLightMount(
                ref u.LightGunner,
                ref u.Turret,
                u.Spec,
                u.BallisticsTable,
                u.DragAreaOver2Mass,
                site.SiteId,
                (byte)uIdx,
                site.Faction,
                muzzlePos,
                platformVelocity: Vec3.Zero,
                u.Position.Z,
                hpRatio,
                isSuppressed: u.SuppressionRemainingSec > 0.0,
                sectorAlert: site.SectorAlert,
                linkedLightDirector: linkedDirector,
                seaDisturbanceRad: 0.0,
                sunElevationDeg,
                hasTarget,
                tgtId,
                tgtPos,
                windVelocity,
                dt,
                _projectiles,
                ref _rng,
                _fireEvents,
                ref _fireEventCount,
                fireTempoScale: EffectiveFireTempoScale);
        }
    }
}
