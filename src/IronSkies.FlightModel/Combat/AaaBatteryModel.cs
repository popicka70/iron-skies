using System;
using System.Collections.Generic;
using IronSkies.FlightModel.Ai;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Vehicles;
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
    StoreSystem? Stores = null,
    double WingspanM = 0.0,
    double AltitudeAglM = double.NaN,
    bool IsMultiEngine = false);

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
    byte Seed,
    Vec3 Velocity = default,
    AaaFaction Faction = AaaFaction.Axis,
    byte CaliberCode = 0)
{
    /// <summary>Compact 2-bit caliber band: 0 (&lt;=25 mm), 1 (26–50 mm), 2 (51–119 mm), 3 (&gt;=120 mm).</summary>
    public static byte EncodeCaliberCode(double caliberMm) =>
        caliberMm >= 120.0 ? (byte)3
        : caliberMm >= 51.0 ? (byte)2
        : caliberMm >= 26.0 ? (byte)1
        : (byte)0;

    /// <summary>Representative caliber (mm) for a 2-bit wire <paramref name="caliberCode"/>.</summary>
    public static double DecodeCaliberMm(byte caliberCode) => (caliberCode & 0x03) switch
    {
        0 => 20.0,
        1 => 40.0,
        2 => 88.0,
        _ => 128.0,
    };
}

/// <summary>Live searchlight projector beam state emitted from surviving <see cref="AaaBatteryModel"/> units (0 B alloc).</summary>
public readonly record struct AaaSearchlightBeamInfo(
    ushort SiteId,
    byte UnitIndex,
    AaaFaction Faction,
    Vec3 BasePosition,
    double AzimuthRad,
    double ElevationRad,
    bool Locked,
    uint Seed);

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
/// (Spec 0065 / ADR-0035, upgraded by Specs 0161–0162 / ADR-0069 Pillars 1–2). Ticks heavy
/// battery directors (noisy $\alpha\text{–}\beta$ velocity estimation with zero velocity peeking,
/// radar clutter floors, stereoscopic $R^2$ range error, acquisition/dead-time pipelines, and
/// doctrinal *Predicted*/*BoxBarrage*/*HoldFireFriendly* modes), per-gun turret slew &amp; zenith
/// dead cones, and 3-DOF atmospheric ballistic shells through <see cref="AaaProjectilePool"/>.
/// </summary>
public sealed partial class AaaBatteryModel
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

        // Spec 0162/0163: live turret laying, zenith saturation, dead-time commit & light gunner state.
        public AaaTurretState Turret;
        public AaaLightGunnerState LightGunner;
        public bool HasDirectorCommand;
        public bool CommandCanCommit;
        public double CmdAzimuthRad;
        public double CmdElevationRad;
        public double CmdTofSec;
        public double CmdAzRateRadSec;
        public double CmdElRateRadSec;
        public Vec3 CmdAimPoint;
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
        public double HeavyMinRangeM;
        public double HeavyMaxRangeM;
        public double HeavyMinAltM;
        public double HeavyMaxAltM;
        public double HeavyMaxTraverseRadSec;
        public bool HasHeavyGuns;
    }

    private readonly RuntimeSite[] _sites;
    private readonly RuntimeUnit[] _units;
    private readonly AaaBatteryDirectorState[] _directors;
    private readonly AaaMobileMountManager _mobileMounts;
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
        _directors = new AaaBatteryDirectorState[sites.Length];
        _mobileMounts = new AaaMobileMountManager(catalog);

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
            int siteUnitStart = unitCursor;

            double hMinR = double.PositiveInfinity;
            double hMaxR = 0.0;
            double hMinAlt = double.PositiveInfinity;
            double hMaxAlt = 0.0;
            double hMaxTravRad = 0.0;
            bool hasHeavy = false;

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

                if (equip.Category == AaaEquipmentCategory.HeavyGun)
                {
                    hasHeavy = true;
                    if (equip.EngagementMinRangeM < hMinR) hMinR = equip.EngagementMinRangeM;
                    if (equip.EngagementMaxRangeM > hMaxR) hMaxR = equip.EngagementMaxRangeM;
                    if (equip.EngagementMinAltM < hMinAlt) hMinAlt = equip.EngagementMinAltM;
                    if (equip.EngagementMaxAltM > hMaxAlt) hMaxAlt = equip.EngagementMaxAltM;
                    double tr = equip.MaxTraverseDegSec * DeterministicMath.DegToRad;
                    if (tr > hMaxTravRad) hMaxTravRad = tr;
                }

                double headingRad = AaaTurretKinematics.WrapAngleRad(up.HeadingDeg * DeterministicMath.DegToRad);
                double readyElRad = equip.Category == AaaEquipmentCategory.HeavyGun
                    ? 35.0 * DeterministicMath.DegToRad
                    : (equip.Category == AaaEquipmentCategory.LightGun
                        ? 20.0 * DeterministicMath.DegToRad
                        : 45.0 * DeterministicMath.DegToRad);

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
                    HeadingRad = headingRad,
                    Revetment = up.Revetment,
                    Hp = equip.MaxHp,
                    SuppressionAccum = 0.0,
                    SuppressionRemainingSec = 0.0,
                    FireCooldownSec = 0.0,
                    Destroyed = false,
                    Turret = new AaaTurretState
                    {
                        CurrentAzimuthRad = headingRad,
                        CurrentElevationRad = readyElRad,
                        CommandedAzimuthRad = headingRad,
                        CommandedElevationRad = readyElRad,
                    },
                };
            }

            _sites[s] = new RuntimeSite
            {
                SiteId = spec.Id,
                Faction = spec.Faction,
                ZoneKind = spec.ZoneKind,
                Position = origin,
                UnitOffset = siteUnitStart,
                UnitCount = spec.Units.Length,
                Revision = 1,
                Dirty = false,
                SectorAlert = false,
                TickAccumSec = (s & 3) * 0.125, // stagger 2 Hz ticks deterministically
                HeavyMinRangeM = hasHeavy ? hMinR : 900.0,
                HeavyMaxRangeM = hasHeavy ? hMaxR : 10500.0,
                HeavyMinAltM = hasHeavy ? hMinAlt : 400.0,
                HeavyMaxAltM = hasHeavy ? hMaxAlt : 9800.0,
                HeavyMaxTraverseRadSec = hasHeavy && hMaxTravRad > 0.0 ? hMaxTravRad : (11.0 * DeterministicMath.DegToRad),
                HasHeavyGuns = hasHeavy,
            };
        }
    }

    public MissionDate MissionDate { get; set; }

    /// <summary>
    /// Sustained AAA firing cadence scale (<c>1.0</c> = full historical battery tempo;
    /// <c>&lt; 1.0</c> lengthens heavy-gun reload intervals and light-gun observation pauses
    /// while preserving authentic shell ballistics; <c>0.0</c> holds all fire while keeping
    /// sensors/radars active for GCI; Spec 0185).
    /// </summary>
    public double FireTempoScale { get; set; } = 1.0;

    internal double EffectiveFireTempoScale =>
        double.IsFinite(FireTempoScale) ? DeterministicMath.Clamp(FireTempoScale, 0.0, 2.0) : 1.0;

    public int SiteCount => _sites.Length;
    public int TotalUnitCount => _units.Length;
    public int FireEventCount => _fireEventCount;
    public int DamageEventCount => _damageEventCount;
    public int CookOffEventCount => _cookOffEventCount;
    public int ActiveProjectileCount => _projectiles.ActiveCount;
    public int ProjectileSlotCount => AaaProjectilePool.MaxProjectiles;
    public int ActiveMobileMountCount => _mobileMounts.ActiveMountCount;

    /// <summary>
    /// Synchronizes and steps live Tier-0 SPAA, flak train cars, and surfaced armed naval vessels
    /// through <see cref="AaaMobileMountManager"/> into the shared <see cref="AaaProjectilePool"/> (0 B/tick).
    /// </summary>
    public void StepMobileMounts(
        double dt,
        GroundVehicleCatalog? vehicleCatalog,
        GroundVehicleSim? groundVehicles,
        TrainConsistSim? trains,
        IReadOnlyList<MaritimeVesselSim>? vessels,
        ReadOnlySpan<AaaAircraftTarget> targets,
        double sunElevationDeg,
        ILineOfSightQuery? cloudSight,
        Vec3 windVelocity,
        IAaaTerrainLosQuery? terrainLos = null)
    {
        _mobileMounts.SyncAndStep(
            dt,
            vehicleCatalog,
            groundVehicles,
            trains,
            vessels,
            targets,
            sunElevationDeg,
            cloudSight,
            windVelocity,
            terrainLos,
            MissionDate,
            _projectiles,
            ref _rng,
            _fireEvents,
            ref _fireEventCount,
            EffectiveFireTempoScale);
    }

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
    /// Evaluates surviving sensors against one target, enforcing radar ground-clutter blind floors,
    /// cloud occlusion for optical/searchlight units, and searchlight restoration to
    /// <see cref="AaaSensorTier.OpticalDirector"/> (Spec 0162 / ADR-0069 Pillar 2).
    /// </summary>
    public AaaSensorState EvaluateSensors(
        int siteIndex,
        Vec3 targetPosition,
        double sunElevationDeg,
        ILineOfSightQuery? cloudSight,
        IAaaTerrainLosQuery? terrainLos = null,
        double targetAglM = double.NaN) =>
        EvaluateSensorsDetailed(siteIndex, targetPosition, targetAglM, sunElevationDeg, cloudSight, terrainLos, requireSearchlightCapture: false).State;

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

            for (int t = 0; t < targets.Length; t++)
            {
                if (!AircraftFactionResolver.AreHostile(site.Faction, targets[t].Faction))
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
                AaaBatteryDirector.StepNoTarget(ref _directors[s], dt);
                StepHeavyKinematicsAndCommits(s, dt, windVelocity);
                StepLightGunsOnSite(s, dt, ReadOnlySpan<AaaAircraftTarget>.Empty, sunElevationDeg, cloudSight, windVelocity, terrainLos);
                continue;
            }

            // Step physical heavy gun slewing & fuze-setter dead-time commits smoothly on every tick.
            StepHeavyKinematicsAndCommits(s, dt, windVelocity);

            // Step light/medium AAA human gunners on every tick (true cyclic bursts, range lag & walk-in; Spec 0163).
            StepLightGunsOnSite(s, dt, targets, sunElevationDeg, cloudSight, windVelocity, terrainLos);

            site.TickAccumSec += dt;
            if (site.TickAccumSec < ActiveTickIntervalSeconds)
            {
                continue;
            }

            double stepDt = site.TickAccumSec;
            site.TickAccumSec = 0.0;

            // Step heavy battery director, searchlight slewing, and heavy gun commands at 2 Hz (Spec 0162).
            StepHeavyDirectorTick(s, stepDt, targets, sunElevationDeg, cloudSight, windVelocity, terrainLos);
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
                EmitFireEvent(
                    site.SiteId,
                    (byte)unitIndex,
                    AaaFireEventKind.ReadyAmmoCookOff,
                    u.Position,
                    3,
                    (byte)(cookSeed & 0xFFu),
                    Vec3.Zero,
                    site.Faction,
                    AaaFireRecord.EncodeCaliberCode(u.Spec.CaliberMm));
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
        byte seed = 0,
        Vec3 velocity = default,
        AaaFaction faction = AaaFaction.Axis,
        byte caliberCode = 0)
    {
        if (_fireEventCount >= MaxFireEvents)
        {
            return;
        }

        _fireEvents[_fireEventCount++] = new AaaFireRecord(
            siteId, unitIndex, kind, position, radiusCode, seed, velocity, faction, caliberCode);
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
