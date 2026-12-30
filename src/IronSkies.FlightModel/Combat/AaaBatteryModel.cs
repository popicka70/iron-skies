using System;
using IronSkies.FlightModel.Ai;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Combat;

/// <summary>Compact 2-bit networked operational status per AAA site unit (ADR-0035).</summary>
public enum AaaUnitState : byte
{
    Intact = 0,
    Suppressed = 1,
    Damaged = 2,
    Destroyed = 3,
}

/// <summary>Optional zero-alloc terrain/DEM horizon line-of-sight callback interface.</summary>
public interface IAaaTerrainLosQuery
{
    bool IsLineClear(Vec3 from, Vec3 to);
}

/// <summary>Live target snapshot fed into <see cref="AaaBatteryModel.Step"/> (ENU metres).</summary>
public readonly record struct AaaAircraftTarget(
    uint AircraftId,
    Vec3 Position,
    Vec3 Velocity,
    AaaFaction Faction,
    Quat Orientation = default,
    AirframeHitboxLayout? HitboxLayout = null,
    AirframeDamageState? AirframeDamage = null,
    StoreSystem? Stores = null);

/// <summary>Fire/tracer/lock event emitted for Channel 3 replication (<see cref="AaaFireEventKind"/>).</summary>
public enum AaaFireEventKind : byte
{
    HeavyAirburst = 0,
    LightTracer = 1,
    SearchlightLock = 2,
    ReadyAmmoCookOff = 3,
    HeavyMuzzleFire = 4,
    LightSelfDestruct = 5,
}

/// <summary>Value-type record queued when a gun fires, a lamp locks, or ready ammo cooks off.</summary>
public readonly record struct AaaFireRecord(
    ushort SiteId,
    byte UnitIndex,
    AaaFireEventKind Kind,
    Vec3 Position,
    byte RadiusCode,
    byte Seed);

/// <summary>Shrapnel, tracer, or barrage-balloon cable damage output targeting <see cref="AirframeDamageState"/>.</summary>
public readonly record struct AaaAirframeDamageEvent(
    uint AircraftId,
    AirframePartId PartId,
    double NormalizedDamage,
    double TurbulenceImpulseMs,
    Vec3 BlastPosition,
    double DistanceM,
    bool IsDirectHit,
    double BlastRadiusM = 35.0,
    double ExplosiveMassKg = 1.2,
    bool AppliedToAirframe = false);

/// <summary>Secondary ready-ammo cook-off event (compatible with Spec 0057/0066 blast routing).</summary>
public readonly record struct AaaCookOffEvent(
    ushort SiteId,
    byte UnitIndex,
    Vec3 Position,
    double EquivalentTntKg,
    uint Seed);

/// <summary>Evaluated sensor network status for one site against a target.</summary>
public readonly record struct AaaSensorState(
    bool HasEarlyWarning,
    bool HasFireControlRadar,
    bool HasOpticalDirector,
    bool HasSearchlightLock,
    AaaSensorTier EffectiveTier);

/// <summary>
/// Engine-free, deterministic, zero-allocation integrated air-defence battery simulation
/// (Spec 0065 / ADR-0035, upgraded by Spec 0161 / ADR-0069 Pillar 1). Ticks active acquisition
/// and 3-DOF atmospheric ballistic firing tables at 2 Hz within 25 km of live aircraft,
/// integrating airborne heavy timed/VT shells and light automatic projectiles through
/// <see cref="AaaProjectilePool"/>, enforcing cloud sight optical occlusion, MG crew suppression
/// (8–15 s), revetment blast shielding, stochastic $1/r^2$ OBB shrapnel, ready-ammo cook-offs,
/// and barrage balloon cable hazards.
/// </summary>
public sealed class AaaBatteryModel
{
    public const double ActiveTickIntervalSeconds = 0.5;
    public const double ActiveEngagementBubbleM = 25_000.0;
    public const double DuskSunThresholdDeg = 3.0;
    public const double MinSuppressionCaliberMm = 7.62;
    public const int MaxFireEvents = 256;
    public const int MaxDamageEvents = 128;
    public const int MaxCookOffEvents = 64;

    private struct RuntimeUnit
    {
        public AaaEquipmentSpec Spec;
        public AaaBallisticsTable? BallisticsTable;
        public double DragAreaOver2Mass;
        public Vec3 Position;
        public double HeadingRad;
        public bool Revetment;
        public double Hp;
        public double SuppressionAccum;
        public double SuppressionRemainingSec;
        public double FireCooldownSec;
        public bool Destroyed;
    }

    private struct RuntimeSite
    {
        public ushort SiteId;
        public AaaFaction Faction;
        public AaaSiteZoneKind ZoneKind;
        public Vec3 Position;
        public int UnitOffset;
        public int UnitCount;
        public ushort Revision;
        public bool Dirty;
        public bool SectorAlert;
        public double TickAccumSec;
    }

    private readonly RuntimeSite[] _sites;
    private readonly RuntimeUnit[] _units;
    private readonly AaaProjectilePool _projectiles = new();
    private readonly AaaFireRecord[] _fireEvents = new AaaFireRecord[MaxFireEvents];
    private readonly AaaAirframeDamageEvent[] _damageEvents = new AaaAirframeDamageEvent[MaxDamageEvents];
    private readonly AaaCookOffEvent[] _cookOffEvents = new AaaCookOffEvent[MaxCookOffEvents];

    private int _fireEventCount;
    private int _damageEventCount;
    private int _cookOffEventCount;
    private DeterministicRandom _rng;

    public AaaBatteryModel(
        ReadOnlySpan<AaaSiteSpec> sites,
        ReadOnlySpan<Vec3> siteWorldPositions,
        AaaCatalog catalog,
        ulong seed = 0xA4A0_0065_1944_0001UL,
        MissionDate? missionDate = null)
    {
        ArgumentNullException.ThrowIfNull(catalog);
        if (sites.Length != siteWorldPositions.Length)
        {
            throw new ArgumentException("sites and siteWorldPositions lengths must match.");
        }

        MissionDate = missionDate ?? new MissionDate(1944, 6, 20);
        _rng = new DeterministicRandom(seed);
        _sites = new RuntimeSite[sites.Length];

        int totalUnits = 0;
        for (int i = 0; i < sites.Length; i++)
        {
            totalUnits += sites[i].Units.Length;
        }

        _units = new RuntimeUnit[totalUnits];
        int unitCursor = 0;
        for (int s = 0; s < sites.Length; s++)
        {
            AaaSiteSpec spec = sites[s];
            Vec3 origin = siteWorldPositions[s];
            _sites[s] = new RuntimeSite
            {
                SiteId = spec.Id,
                Faction = spec.Faction,
                ZoneKind = spec.ZoneKind,
                Position = origin,
                UnitOffset = unitCursor,
                UnitCount = spec.Units.Length,
                Revision = 1,
                Dirty = false,
                SectorAlert = false,
                TickAccumSec = (s & 3) * 0.125, // stagger 2 Hz ticks deterministically
            };

            for (int u = 0; u < spec.Units.Length; u++)
            {
                AaaSiteUnitPlacement up = spec.Units[u];
                if (!catalog.TryGetEquipment(up.EquipmentId, out AaaEquipmentSpec? equip) || equip is null)
                {
                    throw new InvalidOperationException($"Unknown AAA equipment '{up.EquipmentId}'.");
                }

                AaaBallisticsTable? table = catalog.GetBallisticsTable(equip.Id);
                double dragCoeff = table is not null
                    ? table.DragAreaOver2Mass
                    : AaaBallisticsTable.ComputeDragAreaOver2Mass(
                        equip.CaliberMm > 0.0 ? equip.CaliberMm : 20.0,
                        equip.ShellMassKg > 0.0 ? equip.ShellMassKg : 0.12,
                        equip.G1FormFactor > 0.0 ? equip.G1FormFactor : 1.0);

                double altOffset = equip.Category == AaaEquipmentCategory.BarrageBalloon ? 650.0 : 0.0;
                _units[unitCursor++] = new RuntimeUnit
                {
                    Spec = equip,
                    BallisticsTable = table,
                    DragAreaOver2Mass = dragCoeff,
                    Position = new Vec3(
                        origin.X + up.OffsetEastM,
                        origin.Y + up.OffsetNorthM,
                        origin.Z + altOffset),
                    HeadingRad = up.HeadingDeg * DeterministicMath.DegToRad,
                    Revetment = up.Revetment,
                    Hp = equip.MaxHp,
                    SuppressionAccum = 0.0,
                    SuppressionRemainingSec = 0.0,
                    FireCooldownSec = 0.0,
                    Destroyed = false,
                };
            }
        }
    }

    public MissionDate MissionDate { get; set; }
    public int SiteCount => _sites.Length;
    public int TotalUnitCount => _units.Length;
    public int FireEventCount => _fireEventCount;
    public int DamageEventCount => _damageEventCount;
    public int CookOffEventCount => _cookOffEventCount;
    public int ActiveProjectileCount => _projectiles.ActiveCount;
    public int ProjectileSlotCount => AaaProjectilePool.MaxProjectiles;

    /// <summary>Inspects one airborne shell slot without allocations (used by visuals and tests).</summary>
    public bool TryGetActiveProjectile(int slotIndex, out AaaProjectileSnapshot snapshot) =>
        _projectiles.TryGetSnapshot(slotIndex, out snapshot);

    public int FindSiteIndexById(ushort siteId)
    {
        for (int i = 0; i < _sites.Length; i++)
        {
            if (_sites[i].SiteId == siteId)
            {
                return i;
            }
        }

        return -1;
    }

    public ushort GetSiteId(int siteIndex) => _sites[siteIndex].SiteId;
    public AaaFaction GetSiteFaction(int siteIndex) => _sites[siteIndex].Faction;
    public ushort GetSiteRevision(int siteIndex) => _sites[siteIndex].Revision;
    public bool IsSiteDirty(int siteIndex) => _sites[siteIndex].Dirty;
    public void ClearSiteDirty(int siteIndex) => _sites[siteIndex].Dirty = false;
    public bool IsSiteAlerted(int siteIndex) => _sites[siteIndex].SectorAlert;

    /// <summary>
    /// Updates a site's active faction (e.g. after a dynamic campaign sector capture).
    /// Zero allocations; bumps revision and marks dirty only when the faction changes.
    /// </summary>
    public bool SetSiteFaction(int siteIndex, AaaFaction faction)
    {
        if ((uint)siteIndex >= (uint)_sites.Length || _sites[siteIndex].Faction == faction)
        {
            return false;
        }

        _sites[siteIndex].Faction = faction;
        _sites[siteIndex].Revision++;
        _sites[siteIndex].Dirty = true;
        return true;
    }

    public AaaUnitState GetUnitState(int siteIndex, int unitIndex)
    {
        ref readonly RuntimeSite site = ref _sites[siteIndex];
        ref readonly RuntimeUnit u = ref _units[site.UnitOffset + unitIndex];
        return ComputeUnitState(in u);
    }

    public double GetUnitHp(int siteIndex, int unitIndex)
    {
        ref readonly RuntimeSite site = ref _sites[siteIndex];
        return _units[site.UnitOffset + unitIndex].Hp;
    }

    public int CopySiteUnitStates(int siteIndex, Span<AaaUnitState> destination)
    {
        ref readonly RuntimeSite site = ref _sites[siteIndex];
        int count = site.UnitCount < destination.Length ? site.UnitCount : destination.Length;
        for (int i = 0; i < count; i++)
        {
            destination[i] = ComputeUnitState(in _units[site.UnitOffset + i]);
        }

        return count;
    }

    /// <summary>
    /// Evaluates surviving sensors against one target. <paramref name="cloudSight"/> limits the optical
    /// director and the searchlight; radar sees through cloud. Null means a clear sky.
    /// </summary>
    public AaaSensorState EvaluateSensors(
        int siteIndex,
        Vec3 targetPosition,
        double sunElevationDeg,
        ILineOfSightQuery? cloudSight,
        IAaaTerrainLosQuery? terrainLos = null)
    {
        ref readonly RuntimeSite site = ref _sites[siteIndex];
        bool isNight = !double.IsFinite(sunElevationDeg) || sunElevationDeg < DuskSunThresholdDeg;
        bool hasEw = false;
        bool hasFcRadar = false;
        bool hasOptical = false;
        bool hasSearchlight = false;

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
                    if (terrainLos is null || terrainLos.IsLineClear(u.Position, targetPosition))
                    {
                        hasEw = true;
                    }
                    break;
                case AaaEquipmentCategory.FireControlRadar:
                    if (terrainLos is null || terrainLos.IsLineClear(u.Position, targetPosition))
                    {
                        hasFcRadar = true;
                    }
                    break;
                case AaaEquipmentCategory.OpticalDirector:
                    if (!isNight
                        && (terrainLos is null || terrainLos.IsLineClear(u.Position, targetPosition))
                        && (cloudSight is null || cloudSight.IsClear(u.Position, disp)))
                    {
                        hasOptical = true;
                    }
                    break;
                case AaaEquipmentCategory.Searchlight:
                    if (isNight
                        && (terrainLos is null || terrainLos.IsLineClear(u.Position, targetPosition))
                        && (cloudSight is null || cloudSight.IsClear(u.Position, disp)))
                    {
                        hasSearchlight = true;
                    }
                    break;
            }
        }

        AaaSensorTier tier = (hasFcRadar || hasSearchlight)
            ? AaaSensorTier.FireControlRadar
            : (hasOptical ? AaaSensorTier.OpticalDirector : AaaSensorTier.DegradedBarrage);
        return new AaaSensorState(hasEw, hasFcRadar, hasOptical, hasSearchlight, tier);
    }

    /// <summary>
    /// Advances all batteries, suppression timers, and pending timed-fuze bursts with zero
    /// managed heap allocations. <paramref name="cloudSight"/> knows the weather at each site, so
    /// batteries far apart can have different skies. Null means a clear sky.
    /// </summary>
    public void Step(
        double dt,
        ReadOnlySpan<AaaAircraftTarget> targets,
        double sunElevationDeg,
        ILineOfSightQuery? cloudSight,
        Vec3 windVelocity,
        IAaaTerrainLosQuery? terrainLos = null)
    {
        if (!double.IsFinite(dt) || dt <= 0.0)
        {
            return;
        }

        _projectiles.Step(
            dt,
            targets,
            windVelocity,
            terrainLos,
            ref _rng,
            _fireEvents,
            ref _fireEventCount,
            _damageEvents,
            ref _damageEventCount);
        CheckBarrageBalloonCables(targets);

        for (int s = 0; s < _sites.Length; s++)
        {
            ref RuntimeSite site = ref _sites[s];
            AdvanceUnitTimers(ref site, dt);

            bool anyInBubble = false;
            int closestTargetIdx = -1;
            double closestDistSq = ActiveEngagementBubbleM * ActiveEngagementBubbleM;
            bool ewDetected = false;

            for (int t = 0; t < targets.Length; t++)
            {
                if (targets[t].Faction == site.Faction)
                {
                    continue;
                }

                Vec3 diff = targets[t].Position - site.Position;
                double dSq = diff.LengthSquared;
                if (dSq <= closestDistSq)
                {
                    anyInBubble = true;
                    closestDistSq = dSq;
                    closestTargetIdx = t;
                }
            }

            if (!anyInBubble || closestTargetIdx < 0)
            {
                site.SectorAlert = false;
                continue;
            }

            site.TickAccumSec += dt;
            if (site.TickAccumSec < ActiveTickIntervalSeconds)
            {
                continue;
            }

            double stepDt = site.TickAccumSec;
            site.TickAccumSec = 0.0;

            AaaAircraftTarget target = targets[closestTargetIdx];
            AaaSensorState sensor = EvaluateSensors(
                s, target.Position, sunElevationDeg, cloudSight, terrainLos);
            ewDetected = sensor.HasEarlyWarning;
            site.SectorAlert = ewDetected || sensor.HasFireControlRadar || sensor.HasSearchlightLock;

            if (sensor.HasSearchlightLock)
            {
                EmitFireEvent(site.SiteId, 0, AaaFireEventKind.SearchlightLock, target.Position, 0);
            }

            for (int uIdx = 0; uIdx < site.UnitCount; uIdx++)
            {
                ref RuntimeUnit u = ref _units[site.UnitOffset + uIdx];
                if (u.Destroyed || u.SuppressionRemainingSec > 0.0)
                {
                    continue;
                }

                if (u.Spec.Category is not (AaaEquipmentCategory.HeavyGun or AaaEquipmentCategory.LightGun))
                {
                    continue;
                }

                if (u.FireCooldownSec > 0.0 || u.Spec.FireRateRpm <= 0.0)
                {
                    continue;
                }

                bool isHeavy = u.Spec.Category == AaaEquipmentCategory.HeavyGun;
                AaaBallisticsTable? table = u.BallisticsTable;
                if (table is null)
                {
                    continue;
                }

                // Light guns are aimed by eye, with or without a radar on the site.
                if (!isHeavy && cloudSight is not null
                    && !cloudSight.IsClear(u.Position, target.Position - u.Position))
                {
                    continue;
                }

                Vec3 relTarget = target.Position - u.Position;
                double slantRange = relTarget.Length;
                double altAboveGun = target.Position.Z - u.Position.Z;
                if (!double.IsFinite(slantRange)
                    || slantRange < u.Spec.EngagementMinRangeM
                    || slantRange > u.Spec.EngagementMaxRangeM
                    || altAboveGun < u.Spec.EngagementMinAltM
                    || altAboveGun > u.Spec.EngagementMaxAltM)
                {
                    continue;
                }

                Vec3 muzzlePos = u.Position + new Vec3(0.0, 0.0, isHeavy ? 2.0 : 1.8);
                Vec3 leadVel = (isHeavy && sensor.EffectiveTier == AaaSensorTier.DegradedBarrage)
                    ? target.Velocity * 0.5
                    : target.Velocity;
                AaaBallisticShotSolution sol = table.SolveMovingIntercept(
                    muzzlePos,
                    target.Position,
                    leadVel,
                    windVelocity,
                    deadTimeSec: 0.0,
                    out Vec3 predictedAim);
                if (!sol.Valid)
                {
                    continue;
                }

                double shotPeriod = 60.0 / u.Spec.FireRateRpm;
                u.FireCooldownSec = DeterministicMath.Max(stepDt, shotPeriod);

                double aimRange = (predictedAim - muzzlePos).Length;
                double sigmaM = isHeavy
                    ? AaaBallisticsSolver.ComputeDispersionSigmaM(sensor.EffectiveTier, aimRange)
                    : DeterministicMath.Clamp(aimRange * 0.018, 6.0, 38.0);
                Vec3 scatter = AaaBallisticsSolver.SampleGaussianOffset(sigmaM, ref _rng);
                Vec3 aimWithScatter = predictedAim + scatter;
                AaaBallisticShotSolution scatteredSol = table.SolveForAimPoint(
                    muzzlePos, aimWithScatter, windVelocity, refineExact: isHeavy);
                if (scatteredSol.Valid)
                {
                    sol = scatteredSol;
                }
                else
                {
                    aimWithScatter = predictedAim;
                }

                byte shotSeed = (byte)(_rng.NextUInt64() & 0xFFUL);

                if (isHeavy)
                {
                    bool useVt = AaaFuzePolicy.IsVtFuzeAllowed(u.Spec, MissionDate, site.ZoneKind);
                    double fuzeTime;
                    bool vtWillFunction = false;
                    if (useVt)
                    {
                        vtWillFunction = _rng.NextDouble() < AaaFuzePolicy.VtDefaultReliability;
                        fuzeTime = DeterministicMath.Clamp(
                            sol.TimeOfFlightSec + 2.0, u.Spec.MinFuzeSec, u.Spec.MaxFuzeSec);
                    }
                    else
                    {
                        double fuzeErr = SampleNormal(u.Spec.FuzeScatterSec, ref _rng);
                        fuzeTime = DeterministicMath.Clamp(
                            sol.TimeOfFlightSec + fuzeErr, u.Spec.MinFuzeSec, u.Spec.MaxFuzeSec);
                    }

                    _projectiles.Spawn(
                        site.SiteId,
                        (byte)uIdx,
                        site.Faction,
                        useVt ? AaaProjectileKind.HeavyVt : AaaProjectileKind.HeavyTimed,
                        muzzlePos,
                        sol.LaunchDirection * u.Spec.MuzzleVelocityMs,
                        aimWithScatter,
                        u.Spec.MuzzleVelocityMs,
                        fuzeTime,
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

                    // Emit muzzle flash at t = 0; HeavyAirburst emits strictly when the shell detonates in flight.
                    EmitFireEvent(site.SiteId, (byte)uIdx, AaaFireEventKind.HeavyMuzzleFire, muzzlePos, 2, shotSeed);
                }
                else
                {
                    bool hasSelfDestruct = u.Spec.FuzeKind == AaaFuzeKind.ImpactSelfDestruct
                        && u.Spec.SelfDestructSec > 0.0;
                    AaaProjectileKind lightKind = hasSelfDestruct
                        ? AaaProjectileKind.LightSelfDestruct
                        : AaaProjectileKind.LightImpact;
                    int roundsInTick = System.Math.Clamp((int)DeterministicMath.Floor(stepDt / shotPeriod + 0.5), 1, 4);

                    for (int r = 0; r < roundsInTick; r++)
                    {
                        Vec3 launchDir = sol.LaunchDirection;
                        if (r > 0)
                        {
                            Vec3 jitter = AaaBallisticsSolver.SampleGaussianOffset(0.008, ref _rng);
                            launchDir = (launchDir + jitter).NormalizedOrZero();
                        }

                        double sdSec = hasSelfDestruct
                            ? DeterministicMath.Max(0.5, u.Spec.SelfDestructSec + SampleNormal(u.Spec.FuzeScatterSec, ref _rng))
                            : 0.0;
                        byte roundSeed = (byte)((shotSeed + r * 37) & 0xFF);

                        _projectiles.Spawn(
                            site.SiteId,
                            (byte)uIdx,
                            site.Faction,
                            lightKind,
                            muzzlePos,
                            launchDir * u.Spec.MuzzleVelocityMs,
                            aimWithScatter,
                            u.Spec.MuzzleVelocityMs,
                            fuzeTimeSec: 0.0,
                            minFuzeSec: u.Spec.MinFuzeSec,
                            selfDestructSec: sdSec,
                            tracerBurnSec: u.Spec.TracerBurnSec,
                            u.Spec.CaliberMm,
                            u.Spec.ShellMassKg,
                            u.Spec.ExplosiveMassKg,
                            u.DragAreaOver2Mass,
                            u.Spec.DirectDamage,
                            u.Position.Z,
                            vtWillFunction: false,
                            roundSeed);
                    }

                    EmitFireEvent(site.SiteId, (byte)uIdx, AaaFireEventKind.LightTracer, aimWithScatter, 1, shotSeed);
                }
            }
        }
    }

    /// <summary>
    /// Applies projectile/cannon/rocket/bomb impact against a specific site unit, enforcing
    /// revetment blast shielding on indirect hits and 8–15 s MG crew suppression.
    /// </summary>
    public bool ApplyUnitDamage(
        ushort siteId,
        int unitIndex,
        double rawDamage,
        double caliberMm,
        double penetrationMmRha,
        bool isDirectHit,
        out AaaUnitState newState)
    {
        newState = AaaUnitState.Intact;
        int siteIdx = FindSiteIndexById(siteId);
        if (siteIdx < 0)
        {
            return false;
        }

        ref RuntimeSite site = ref _sites[siteIdx];
        if ((uint)unitIndex >= (uint)site.UnitCount)
        {
            return false;
        }

        ref RuntimeUnit u = ref _units[site.UnitOffset + unitIndex];
        if (u.Destroyed)
        {
            newState = AaaUnitState.Destroyed;
            return false;
        }

        AaaUnitState prev = ComputeUnitState(in u);
        double effectiveDamage = rawDamage < 0.0 ? 0.0 : rawDamage;

        if (!isDirectHit && u.Revetment)
        {
            effectiveDamage *= (1.0 - u.Spec.RevetmentShielding);
        }

        // Light rifle-calibre rounds suppress exposed crews but deal reduced damage to armoured gun mounts.
        if (isDirectHit && caliberMm >= MinSuppressionCaliberMm && u.Spec.SuppressionSeconds > 0.0)
        {
            double ratio = effectiveDamage / u.Spec.MaxHp;
            u.SuppressionAccum += ratio + 0.06;
            if (u.SuppressionAccum >= u.Spec.SuppressionThreshold)
            {
                u.SuppressionRemainingSec = DeterministicMath.Clamp(u.Spec.SuppressionSeconds, 8.0, 15.0);
                u.SuppressionAccum = 0.0;
            }
        }

        if (isDirectHit && u.Spec.ArmorMmRha > 0.0 && penetrationMmRha < u.Spec.ArmorMmRha * 0.6)
        {
            effectiveDamage *= 0.25;
        }

        u.Hp -= effectiveDamage;
        if (u.Hp <= 0.0)
        {
            u.Hp = 0.0;
            u.Destroyed = true;
            u.SuppressionRemainingSec = 0.0;
            if (u.Spec.HasReadyAmmo)
            {
                double tntKg = 12.0 + _rng.NextDouble() * 53.0;
                uint cookSeed = (uint)(_rng.NextUInt64() & 0xFFFF_FFFFUL);
                EmitCookOffEvent(site.SiteId, (byte)unitIndex, u.Position, tntKg, cookSeed);
                EmitFireEvent(site.SiteId, (byte)unitIndex, AaaFireEventKind.ReadyAmmoCookOff, u.Position, 3, (byte)(cookSeed & 0xFFu));
            }
        }

        newState = ComputeUnitState(in u);
        if (newState != prev)
        {
            site.Revision++;
            site.Dirty = true;
        }

        return true;
    }

    /// <summary>Applies indirect bomb/sympathetic-blast splash damage to all units in radius.</summary>
    public int ApplyBlastDamage(Vec3 blastPosition, double damageRadiusM, double explosiveKg)
    {
        if (damageRadiusM <= 0.0 || explosiveKg <= 0.0)
        {
            return 0;
        }

        int hitCount = 0;
        double outer = damageRadiusM * 2.0;
        for (int s = 0; s < _sites.Length; s++)
        {
            ref RuntimeSite site = ref _sites[s];
            for (int uIdx = 0; uIdx < site.UnitCount; uIdx++)
            {
                ref RuntimeUnit u = ref _units[site.UnitOffset + uIdx];
                if (u.Destroyed)
                {
                    continue;
                }

                double dist = (u.Position - blastPosition).Length;
                if (dist > outer)
                {
                    continue;
                }

                double dmg = StructureDamageResolver.ComputeBlastDamage(dist, damageRadiusM, explosiveKg);
                bool direct = dist <= 4.0;
                if (dmg > 0.0 && ApplyUnitDamage(site.SiteId, uIdx, dmg, 100.0, 25.0, direct, out _))
                {
                    hitCount++;
                }
            }
        }

        return hitCount;
    }

    public int DrainFireEvents(Span<AaaFireRecord> destination)
    {
        int n = _fireEventCount < destination.Length ? _fireEventCount : destination.Length;
        for (int i = 0; i < n; i++)
        {
            destination[i] = _fireEvents[i];
        }

        _fireEventCount = 0;
        return n;
    }

    public int DrainDamageEvents(Span<AaaAirframeDamageEvent> destination)
    {
        int n = _damageEventCount < destination.Length ? _damageEventCount : destination.Length;
        for (int i = 0; i < n; i++)
        {
            destination[i] = _damageEvents[i];
        }

        _damageEventCount = 0;
        return n;
    }

    public int DrainCookOffEvents(Span<AaaCookOffEvent> destination)
    {
        int n = _cookOffEventCount < destination.Length ? _cookOffEventCount : destination.Length;
        for (int i = 0; i < n; i++)
        {
            destination[i] = _cookOffEvents[i];
        }

        _cookOffEventCount = 0;
        return n;
    }

    private void AdvanceUnitTimers(ref RuntimeSite site, double dt)
    {
        for (int i = 0; i < site.UnitCount; i++)
        {
            ref RuntimeUnit u = ref _units[site.UnitOffset + i];
            if (u.FireCooldownSec > 0.0)
            {
                u.FireCooldownSec = DeterministicMath.Max(0.0, u.FireCooldownSec - dt);
            }

            if (u.SuppressionRemainingSec > 0.0)
            {
                u.SuppressionRemainingSec = DeterministicMath.Max(0.0, u.SuppressionRemainingSec - dt);
                if (u.SuppressionRemainingSec == 0.0 && !u.Destroyed)
                {
                    site.Revision++;
                    site.Dirty = true;
                }
            }

            if (u.SuppressionAccum > 0.0)
            {
                u.SuppressionAccum = DeterministicMath.Max(0.0, u.SuppressionAccum - dt * 0.02);
            }
        }
    }

    private static double SampleNormal(double sigma, ref DeterministicRandom rng)
    {
        if (sigma <= 0.0)
        {
            return 0.0;
        }

        double u1 = DeterministicMath.Max(1e-9, rng.NextDouble());
        double u2 = rng.NextDouble();
        double mag = DeterministicMath.Sqrt(-2.0 * DeterministicMath.Log(u1));
        return mag * DeterministicMath.Cos(DeterministicMath.TwoPi * u2) * sigma;
    }

    private void CheckBarrageBalloonCables(ReadOnlySpan<AaaAircraftTarget> targets)
    {
        if (targets.IsEmpty)
        {
            return;
        }

        for (int s = 0; s < _sites.Length; s++)
        {
            ref readonly RuntimeSite site = ref _sites[s];
            for (int uIdx = 0; uIdx < site.UnitCount; uIdx++)
            {
                ref readonly RuntimeUnit u = ref _units[site.UnitOffset + uIdx];
                if (u.Destroyed || u.Spec.Category != AaaEquipmentCategory.BarrageBalloon)
                {
                    continue;
                }

                for (int t = 0; t < targets.Length; t++)
                {
                    Vec3 p = targets[t].Position;
                    if (p.Z < site.Position.Z || p.Z > u.Position.Z)
                    {
                        continue;
                    }

                    double dx = p.X - u.Position.X;
                    double dy = p.Y - u.Position.Y;
                    if (dx * dx + dy * dy <= 6.0 * 6.0)
                    {
                        EmitDamageEvent(
                            targets[t].AircraftId,
                            AirframePartId.WingOuterL,
                            u.Spec.DirectDamage,
                            6.5,
                            new Vec3(u.Position.X, u.Position.Y, p.Z),
                            DeterministicMath.Sqrt(dx * dx + dy * dy),
                            isDirectHit: true);
                    }
                }
            }
        }
    }

    private void EmitFireEvent(
        ushort siteId,
        byte unitIndex,
        AaaFireEventKind kind,
        Vec3 position,
        byte radiusCode,
        byte seed = 0)
    {
        if (_fireEventCount >= MaxFireEvents)
        {
            return;
        }

        _fireEvents[_fireEventCount++] = new AaaFireRecord(siteId, unitIndex, kind, position, radiusCode, seed);
    }

    private void EmitDamageEvent(
        uint aircraftId,
        AirframePartId part,
        double dmg,
        double turb,
        Vec3 blastPos,
        double distM,
        bool isDirectHit,
        double blastRadiusM = 35.0,
        double explosiveMassKg = 1.2,
        bool appliedToAirframe = false)
    {
        if (_damageEventCount >= MaxDamageEvents)
        {
            return;
        }

        _damageEvents[_damageEventCount++] = new AaaAirframeDamageEvent(
            aircraftId, part, dmg, turb, blastPos, distM, isDirectHit,
            blastRadiusM, explosiveMassKg, appliedToAirframe);
    }

    private void EmitCookOffEvent(ushort siteId, byte unitIndex, Vec3 pos, double tntKg, uint seed)
    {
        if (_cookOffEventCount >= MaxCookOffEvents)
        {
            return;
        }

        _cookOffEvents[_cookOffEventCount++] = new AaaCookOffEvent(siteId, unitIndex, pos, tntKg, seed);
    }

    private static AaaUnitState ComputeUnitState(in RuntimeUnit u)
    {
        if (u.Destroyed)
        {
            return AaaUnitState.Destroyed;
        }

        if (u.SuppressionRemainingSec > 0.0)
        {
            return AaaUnitState.Suppressed;
        }

        return u.Hp < u.Spec.MaxHp * 0.85 ? AaaUnitState.Damaged : AaaUnitState.Intact;
    }

    /// <summary>
    /// Engine-free OBB blast/flak shrapnel entry point shared by SP (<c>Main.LivingWorld</c>),
    /// MP (<c>NetworkServer.LivingWorld</c>), and tests (Spec 0160 §2). Routes blast pressure and
    /// deterministic fragment rays through <see cref="BallisticHitResolver.ApplyBlastShrapnel"/>,
    /// respecting <see cref="CoolingType"/>, puncturing exposed tanks, and igniting fires via Spec 0159.
    /// </summary>
    public static bool ApplyAirframeHazardShrapnel(
        AirframeHitboxLayout layout,
        AirframeDamageState state,
        Vec3 aircraftPosition,
        Quat aircraftOrientation,
        Vec3 blastPositionWorld,
        double normalizedDamage,
        StoreSystem? stores = null,
        double explicitRadiusM = 0.0,
        double explicitExplosiveMassKg = 0.0)
    {
        if (normalizedDamage <= 0.0 || !double.IsFinite(normalizedDamage))
        {
            return false;
        }

        Vec3 deltaWorld = blastPositionWorld - aircraftPosition;
        double rawDist = deltaWorld.Length;
        Quat ori = ResolveOrientation(aircraftOrientation);
        Vec3 blastPosBody = ori.InverseRotate(deltaWorld);

        double clampedNorm = DeterministicMath.Clamp(normalizedDamage, 0.03, 0.95);
        double radiusM = explicitRadiusM > 0.0
            ? explicitRadiusM
            : DeterministicMath.Max(
                rawDist / DeterministicMath.Max(0.12, 1.0 - clampedNorm),
                DeterministicMath.Max(rawDist + 10.0, 28.0));
        double distanceM = rawDist > 0.01
            ? DeterministicMath.Min(rawDist, radiusM * (1.0 - 0.12))
            : radiusM * (1.0 - clampedNorm);
        double explosiveKg = explicitExplosiveMassKg > 0.0
            ? explicitExplosiveMassKg
            : DeterministicMath.Clamp(clampedNorm * 6.5, 0.8, 25.0);

        ulong seed = HashBlastSeed(blastPositionWorld, aircraftPosition, normalizedDamage);
        var rng = new DeterministicRandom(seed);
        return BallisticHitResolver.ApplyBlastShrapnel(
            layout, state, blastPosBody, explosiveKg, distanceM, radiusM,
            ref rng, stores, incendiary: true);
    }

    private static Quat ResolveOrientation(Quat q)
    {
        double normSq = q.X * q.X + q.Y * q.Y + q.Z * q.Z + q.W * q.W;
        return normSq > 0.5 ? q : Quat.Identity;
    }

    private static ulong HashBlastSeed(Vec3 blastPos, Vec3 acPos, double normDmg)
    {
        ulong h = 0xA4A0_0160_B1A5_7001UL;
        h = (h ^ (ulong)BitConverter.DoubleToInt64Bits(blastPos.X)) * 0x9E3779B97F4A7C15UL;
        h = (h ^ (ulong)BitConverter.DoubleToInt64Bits(blastPos.Y)) * 0x9E3779B97F4A7C15UL;
        h = (h ^ (ulong)BitConverter.DoubleToInt64Bits(blastPos.Z)) * 0x9E3779B97F4A7C15UL;
        h = (h ^ (ulong)BitConverter.DoubleToInt64Bits(acPos.X)) * 0x9E3779B97F4A7C15UL;
        h = (h ^ (ulong)BitConverter.DoubleToInt64Bits(acPos.Y)) * 0x9E3779B97F4A7C15UL;
        h = (h ^ (ulong)BitConverter.DoubleToInt64Bits(normDmg)) * 0x9E3779B97F4A7C15UL;
        return h == 0UL ? 0xA4A0_0160_0000_0001UL : h;
    }

    private static AirframePartId SelectHitPart(ref DeterministicRandom rng) =>
        (rng.NextUInt64() & 7UL) switch
        {
            0 => AirframePartId.FuselageCenter,
            1 => AirframePartId.FuselageRear,
            2 => AirframePartId.WingInnerL,
            3 => AirframePartId.WingInnerR,
            4 => AirframePartId.WingOuterL,
            5 => AirframePartId.WingOuterR,
            6 => AirframePartId.Engine0,
            _ => AirframePartId.TailplaneL,
        };
}
