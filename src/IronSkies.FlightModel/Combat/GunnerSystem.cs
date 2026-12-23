using IronSkies.FlightModel.Ai;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Combat;

/// <summary>
/// One friendly aircraft in the world (spec 0011 S2 goal 2, no friendly fire). The owner
/// updates <see cref="Position"/> each tick; the gunner blocks a burst whose line of fire
/// passes within <see cref="ClearanceRadius"/> of the friend. A plain mutable class so the
/// owner can move it without reallocating (the gunner step never allocates).
/// </summary>
public sealed class GunnerFriend
{
    public Vec3 Position;
    public double ClearanceRadius = 5.0;
}

/// <summary>
/// Deterministic defensive-gun simulation (spec 0011 S2 goals 2-3). One
/// <see cref="GunMountDefinition"/> per mount (loaded from <c>gunners.json</c>); the AI
/// selects a target among the enemy <see cref="DamageTarget"/>s, solves the projectile
/// intercept (lead) with the gun's muzzle velocity, the shooter's own velocity and a
/// gravity drop, slews the mount toward the aim point at its traverse/elevation rate, and
/// fires bursts only when the aim error is within the skill tolerance, the line is inside
/// the mount's arc and no friendly is in the line of fire. Skill (novice/average/veteran)
/// scales the reaction delay and the burst discipline; ammunition runs out. A hit near a
/// crew station can wound or kill the gunner (<see cref="ApplyCrewHit"/>); a killed
/// gunner stops firing.
///
/// <para>Accuracy (spec 0011 S2 goal 2, rework 3): the projectile direction carries
/// three error sources with the right correlation, not one fudge factor and not three
/// independent per-round draws. (a) The <b>lead-estimation error is a per-burst bias</b>
/// (<see cref="GunMountDefinition.ComputingSight"/> scales it ×0.25 for a K-series
/// sight): it is drawn once at burst start and held for the whole burst — the stream
/// misses to one side — then decays toward zero during the burst at a per-skill rate
/// (the gunner sees the tracers and walks the burst onto the target, time constant
/// ~1–2 s for average, faster for veterans). (b) The <b>aim wobble is a slowly varying
/// band-limited signal</b> per mount (a sum of three incommensurate sinusoids, seeded
/// phases, amplitude per skill), not white per-round noise. (c) The <b>gun's own
/// dispersion cone</b> (<see cref="WeaponDefinition.DispersionRad"/>) is drawn per
/// round, unchanged. The finite traverse/elevation rate adds the tracking lag on a
/// crossing target. The result is the few-per-1,000-rounds hit rate of operational
/// WWII flexible gunnery (the 1943 Eglin AAF tests measured ~0.5 % for aimed fire),
/// with the rounds of one burst tightly grouped (spread ≈ dispersion + wobble) around
/// the burst's bias — not the ~4° per-round shotgun cone of independent redraws, and
/// not the near-100 % of a perfect lead.</para>
///
/// <para>Determinism: only <see cref="DeterministicMath"/> is used in <see cref="Step"/>
/// (no <c>System.Math</c> transcendentals, no <c>float</c>, no FMA); the projectile pool
/// and the mount array are preallocated, so a step allocates nothing. In multiplayer the
/// server owns this system; clients render its tracers/hits (spec 0011 S2 goal 4).</para>
/// </summary>
public sealed partial class GunnerSystem
{
    private const int MaxProjectiles = 512;
    private const double ProjectileLifetimeSeconds = 4.0;
    private const double CrewHitRadiusM = 1.5;
    private const double MaxEngagementRangeM = 1500.0;
    private const double SwitchThreatFactor = 1.5;
    private const double GunLateralSpacingM = 0.3;
    private const double MinShootRangeM = 30.0;
    private const int MaxHitsPerTick = 32;

    /// <summary>
    /// Lead-estimation error multiplier for a computing (K-series) sight (spec 0011 S2
    /// goal 2). The sight solves the lead, so the residual lead error is a fraction of the
    /// ring/reflector value; the aim steadiness and the gun dispersion are unchanged.
    /// </summary>
    private const double ComputingSightLeadFactor = 0.25;

    private sealed class MountState
    {
        public required GunMountDefinition Def;
        public BeltDefinition? Belt;
        public double CaliberMm;
        public bool Explosive;
        public int FiredCount;
        public int Ammo;
        public double Cooldown;
        public double AzimuthDeg;
        public double ElevationDeg;
        public int TargetIndex = -1;
        public double ReactionTimer;
        public double BurstTimer;
        public double PauseTimer;
        public bool InBurst;
        public GunnerState Crew = GunnerState.Ok;
        public double CrewHealth = 100.0;
        public double LastAimErrorDeg;
        public DeterministicRandom Random;

        /// <summary>Mount time (s); drives the slowly varying aim wobble.</summary>
        public double Time;

        /// <summary>Per-burst lead bias (rad, mount azimuth/elevation), drawn at burst start and decaying toward zero during the burst (tracer correction).</summary>
        public double BurstBiasAz;
        public double BurstBiasEl;

        /// <summary>Current aim wobble (rad, mount azimuth/elevation) from the band-limited signal.</summary>
        public double WobbleAz;
        public double WobbleEl;

        /// <summary>Burst counter; increments at each burst start (rounds carry it, so a burst's rounds can be grouped).</summary>
        public int BurstId;

        /// <summary>Wobble phases (rad, seeded per mount); three incommensurate sinusoids per axis.</summary>
        public double PhaseAz1;
        public double PhaseAz2;
        public double PhaseAz3;
        public double PhaseEl1;
        public double PhaseEl2;
        public double PhaseEl3;

        /// <summary>Player manual turret control fields (zero-alloc, deterministic).</summary>
        public bool ManualControl;
        public double ManualTargetAzimuthDeg;
        public double ManualTargetElevationDeg;
        public bool ManualTrigger;
        public bool ManualBlockedByOcclusion;
    }

    private sealed class ProjectileSlot
    {
        public bool Active;
        public int Id;
        public int MountIndex;
        public Vec3 Position;
        public Vec3 Velocity;
        public double Age;
        public double Damage;
        public double MuzzleSpeedMs;
        public double CaliberMm;
        public AmmunitionKind Kind;
        public double PenetrationMmRha;
        public double ExplosiveMassKg;
        public double BlastRadiusM;
        public bool Incendiary;

        /// <summary>Burst id the round was fired in (for grouping a burst's rounds).</summary>
        public int BurstId;
    }

    private readonly MountState[] _mounts;
    private readonly ProjectileSlot[] _pool = new ProjectileSlot[MaxProjectiles];
    private readonly List<DamageTarget> _targets = new();
    private readonly List<DamageTarget> _friendlyTargets = new();
    private readonly List<GunnerFriend> _friends = new();
    private readonly Projectile _scratchProjectile = new();
    private DeterministicRandom _hitRandom;
    private ILineOfSightQuery? _cloudSight;
    private Vec3 _sightOrigin;
    private int _nextProjectileId;
    private int _activeCount;
    private readonly int[] _hitRoundIds = new int[MaxHitsPerTick];
    private readonly int[] _hitMounts = new int[MaxHitsPerTick];
    private int _hitCount;

    /// <summary>
    /// Base skill of every gunner on this aircraft (spec 0011 S2 goal 2). A wounded gunner
    /// fires one level worse; a killed gunner does not fire. Default <see cref="GunnerSkill.Average"/>.
    /// </summary>
    public GunnerSkill Skill { get; set; } = GunnerSkill.Average;

    public GunnerSystem(
        GunMountDefinition[] mounts,
        ulong randomSeed,
        AmmunitionCatalogue? ammoCatalogue = null)
    {
        ArgumentNullException.ThrowIfNull(mounts);
        _hitRandom = new DeterministicRandom(randomSeed ^ 0xA5A5_5A5A_1944_0071UL);
        _mounts = new MountState[mounts.Length];
        for (int i = 0; i < mounts.Length; i++)
        {
            GunMountDefinition def = mounts[i];
            def.Validate("gunners", i);
            double caliberMm = WeaponSystem.InferCaliberMm(def.Gun);
            BeltDefinition? belt = null;
            if (ammoCatalogue is not null && !string.IsNullOrWhiteSpace(def.Gun.BeltId))
            {
                ammoCatalogue.TryGetBelt(def.Gun.BeltId, out belt);
            }
            // Start at the middle of the arc (the short way round for a wrap arc).
            double startAz = NormalizeDeg(0.5 * (def.AzimuthMinDeg + def.AzimuthMaxDeg));
            MountState m = new MountState
            {
                Def = def,
                Belt = belt,
                CaliberMm = caliberMm,
                Explosive = caliberMm >= 20.0,
                Ammo = def.Gun.Ammo,
                AzimuthDeg = startAz,
                ElevationDeg = DeterministicMath.Clamp(0.0, def.ElevationMinDeg, def.ElevationMaxDeg),
                Random = new DeterministicRandom(randomSeed ^ (0x9E3779B97F4A7C15UL * (ulong)(i + 1))),
            };

            // Seed the wobble phases (six draws, uniform [0, 2pi)): the aim wobble is a
            // sum of three incommensurate sinusoids per axis, so the signal is
            // deterministic and band-limited (no per-round white noise).
            m.PhaseAz1 = m.Random.NextDouble() * 2.0 * DeterministicMath.Pi;
            m.PhaseAz2 = m.Random.NextDouble() * 2.0 * DeterministicMath.Pi;
            m.PhaseAz3 = m.Random.NextDouble() * 2.0 * DeterministicMath.Pi;
            m.PhaseEl1 = m.Random.NextDouble() * 2.0 * DeterministicMath.Pi;
            m.PhaseEl2 = m.Random.NextDouble() * 2.0 * DeterministicMath.Pi;
            m.PhaseEl3 = m.Random.NextDouble() * 2.0 * DeterministicMath.Pi;
            _mounts[i] = m;
        }

        for (int i = 0; i < MaxProjectiles; i++)
        {
            _pool[i] = new ProjectileSlot();
        }
    }

    public int MountCount => _mounts.Length;
    public string MountName(int index) => _mounts[index].Def.Name;
    public int MountAmmo(int index) => _mounts[index].Ammo;

    /// <summary>Round capacity of a mount (per trigger pull; the mount fires <see cref="MountGunCount"/> rounds per pull).</summary>
    public int MountInitialAmmo(int index) => _mounts[index].Def.Gun.Ammo;

    /// <summary>Mount pivot in the body frame (m) — the muzzle-flash origin (spec 0011 S2b visuals).</summary>
    public Vec3 MountPivotBody(int index) => _mounts[index].Def.PivotBody;

    /// <summary>Current mount aim direction in the body frame (unit) — the turret/gun facing (spec 0011 S2b visuals).</summary>
    public Vec3 MountAimDirBody(int index) =>
        FromAzEl(_mounts[index].AzimuthDeg, _mounts[index].ElevationDeg);
    public GunnerState MountCrewState(int index) => _mounts[index].Crew;
    public int MountTargetIndex(int index) => _mounts[index].TargetIndex;
    public double MountAimErrorDeg(int index) => _mounts[index].LastAimErrorDeg;
    public int MountGunCount(int index) => _mounts[index].Def.GunCount;

    /// <summary>Current burst id of a mount (0 = no burst yet; increments at each burst start).</summary>
    public int MountBurstId(int index) => _mounts[index].BurstId;

    /// <summary>Current per-burst lead bias magnitude (mrad) — the burst's offset from the true lead; decays during the burst.</summary>
    public double MountBiasMrad(int index)
    {
        MountState m = _mounts[index];
        return DeterministicMath.Sqrt(m.BurstBiasAz * m.BurstBiasAz + m.BurstBiasEl * m.BurstBiasEl) * 1000.0;
    }

    /// <summary>Current aim wobble magnitude (mrad) — the slowly varying aim signal (not per-round noise).</summary>
    public double MountWobbleMrad(int index)
    {
        MountState m = _mounts[index];
        return DeterministicMath.Sqrt(m.WobbleAz * m.WobbleAz + m.WobbleEl * m.WobbleEl) * 1000.0;
    }

    public int ActiveProjectileCount => _activeCount;

    /// <summary>Rounds that hit a target on the most recent <see cref="Step"/> (for tracers/hit events).</summary>
    public int HitCount => _hitCount;
    public int HitRoundId(int index) => _hitRoundIds[index];
    public int HitMount(int index) => _hitMounts[index];

    public int ProjectileIdAt(int index)
    {
        int seen = 0;
        for (int i = 0; i < MaxProjectiles; i++)
        {
            if (_pool[i].Active && seen++ == index)
            {
                return _pool[i].Id;
            }
        }

        return -1;
    }

    public int ProjectileMountAt(int index)
    {
        int seen = 0;
        for (int i = 0; i < MaxProjectiles; i++)
        {
            if (_pool[i].Active && seen++ == index)
            {
                return _pool[i].MountIndex;
            }
        }

        return -1;
    }

    public Vec3 ProjectilePositionAt(int index)
    {
        int seen = 0;
        for (int i = 0; i < MaxProjectiles; i++)
        {
            if (_pool[i].Active && seen++ == index)
            {
                return _pool[i].Position;
            }
        }

        return Vec3.Zero;
    }

    public Vec3 ProjectileVelocityAt(int index)
    {
        int seen = 0;
        for (int i = 0; i < MaxProjectiles; i++)
        {
            if (_pool[i].Active && seen++ == index)
            {
                return _pool[i].Velocity;
            }
        }

        return Vec3.Zero;
    }

    public int ProjectileBurstAt(int index)
    {
        int seen = 0;
        for (int i = 0; i < MaxProjectiles; i++)
        {
            if (_pool[i].Active && seen++ == index)
            {
                return _pool[i].BurstId;
            }
        }

        return -1;
    }

    /// <summary>Pool slot count (spec 0011 S2b visuals): the visuals iterate the slots once.</summary>
    public int ProjectileCapacity => MaxProjectiles;

    /// <summary>
    /// Read-only pool-slot accessor for the visuals (spec 0011 S2b rework goal 1): returns
    /// the slot's active flag and, when active, its id/position/velocity. The visuals walk
    /// the slots once (O(capacity)) instead of rescanning the pool per projectile (the old
    /// per-round <see cref="ProjectileIdAt"/>/<see cref="ProjectilePositionAt"/> calls were
    /// O(n²) and cost ~6x frame time under a heavy burst). The simulation is untouched.
    /// </summary>
    public bool TryGetProjectile(int slot, out int id, out Vec3 position, out Vec3 velocity)
    {
        ProjectileSlot p = _pool[slot];
        id = p.Id;
        position = p.Position;
        velocity = p.Velocity;
        return p.Active;
    }

    public void AddTarget(DamageTarget target) => _targets.Add(target);
    public void AddFriendlyHitTarget(DamageTarget target) => _friendlyTargets.Add(target);
    public void AddFriend(GunnerFriend friend) => _friends.Add(friend);

    /// <summary>
    /// Applies a hit to the own aircraft at a body-frame point (spec 0011 S2 goal 3). The
    /// nearest crew station within <see cref="CrewHitRadiusM"/> takes the damage; a crew
    /// member at 0 health is killed (stops firing), below full health is wounded (fires one
    /// skill level worse). Deterministic from the hit position.
    /// </summary>
    public void ApplyCrewHit(Vec3 hitPointBody, double amount)
    {
        if (amount <= 0.0)
        {
            return;
        }

        int nearest = -1;
        double best = CrewHitRadiusM * CrewHitRadiusM;
        for (int i = 0; i < _mounts.Length; i++)
        {
            double d = (_mounts[i].Def.CrewStationBody - hitPointBody).LengthSquared;
            if (d <= best)
            {
                best = d;
                nearest = i;
            }
        }

        if (nearest < 0)
        {
            return;
        }

        MountState m = _mounts[nearest];
        if (m.Crew == GunnerState.Killed)
        {
            return;
        }

        m.CrewHealth -= amount;
        if (m.CrewHealth <= 0.0)
        {
            m.CrewHealth = 0.0;
            m.Crew = GunnerState.Killed;
        }
        else if (m.CrewHealth < 100.0)
        {
            m.Crew = GunnerState.Wounded;
        }
    }

    /// <summary>
    /// Cloud sight for the next <see cref="Step"/>. <paramref name="observerPosition"/> is the aircraft
    /// in theatre-local metres above sea level: in globe mode <see cref="Step"/> itself works around
    /// the aircraft's own origin and has no altitude. Null means a clear sky.
    /// </summary>
    public void SetCloudSight(ILineOfSightQuery? cloudSight, Vec3 observerPosition)
    {
        _cloudSight = cloudSight;
        _sightOrigin = observerPosition;
    }

    private bool CanSee(DamageTarget target, Vec3 shooterPos, ICombatFrame? frame)
    {
        if (_cloudSight is null)
        {
            return true;
        }

        Vec3 toTarget = target.Position - shooterPos;
        return _cloudSight.IsClear(_sightOrigin, frame?.ToLocalVector(toTarget) ?? toTarget);
    }

    public void Step(
        Quat orientation, Vec3 position, Vec3 velocity,
        IGroundSurface ground, double dt, ICombatFrame? frame = null)
    {
        _hitCount = 0;
        for (int i = 0; i < _mounts.Length; i++)
        {
            StepMount(i, _mounts[i], orientation, position, velocity, dt, frame);
        }

        StepProjectiles(ground, dt, frame);
    }

    private void StepMount(
        int mountIndex, MountState m, Quat orientation, Vec3 position, Vec3 velocity, double dt,
        ICombatFrame? frame)
    {
        if (m.Crew == GunnerState.Killed)
        {
            return;
        }

        if (m.Cooldown > 0.0)
        {
            m.Cooldown = DeterministicMath.Max(0.0, m.Cooldown - dt);
        }

        if (m.ManualControl)
        {
            StepManualMount(mountIndex, m, orientation, position, velocity, dt, frame);
            return;
        }

        // Per-skill gunnery parameters (rework 3): the aim-wobble amplitude, the
        // lead-bias draw, the bias decay time constant (tracer correction), the
        // burst discipline and the fire tolerance (the reaction delay is applied
        // when a new target is acquired, in SelectTarget).
        GunnerSkill skill = EffectiveSkill(m.Crew);
        (double wobbleAmp, double leadError, double biasTau, double _,
            double burstSeconds, double pauseSeconds, double tol) = SkillParams(skill);
        if (m.Def.ComputingSight)
        {
            leadError *= ComputingSightLeadFactor;
        }

        // Slowly varying aim wobble (band-limited, per mount; rework 3b): the gunner's
        // pointing steadiness is a deterministic signal, not white per-round noise.
        m.Time += dt;
        m.WobbleAz = wobbleAmp * Wobble(m.Time, m.PhaseAz1, m.PhaseAz2, m.PhaseAz3);
        m.WobbleEl = wobbleAmp * Wobble(m.Time, m.PhaseEl1, m.PhaseEl2, m.PhaseEl3);

        SelectTarget(m, frame?.ToWorldPoint(position) ?? position, frame?.ToWorldVector(velocity) ?? velocity, frame);
        if (m.TargetIndex < 0)
        {
            return;
        }

        DamageTarget target = _targets[m.TargetIndex];
        if (!target.Alive)
        {
            m.TargetIndex = -1;
            return;
        }

        // Muzzle (pivot) world position; the small lateral gun offset is applied per shot.
        Vec3 pivotWorld = position + orientation.Rotate(m.Def.PivotBody);
        Vec3 leadWorld = ComputeLead(
            pivotWorld, velocity, frame?.ToLocalPoint(target.Position) ?? target.Position,
            frame?.ToLocalVector(target.Velocity) ?? target.Velocity,
            m.Def.Gun.MuzzleVelocityMs, out _);
        Vec3 bodyDir = orientation.InverseRotate(leadWorld);
        double desiredAz = RadiansToDeg(DeterministicMath.Atan2(bodyDir.Y, bodyDir.X));
        double desiredEl = RadiansToDeg(DeterministicMath.Atan2(
            -bodyDir.Z, DeterministicMath.Sqrt(bodyDir.X * bodyDir.X + bodyDir.Y * bodyDir.Y)));

        m.AzimuthDeg = MoveAngleToward(m.AzimuthDeg, desiredAz, m.Def.TraverseRateDegPerSec * dt);
        m.ElevationDeg = MoveToward(
            m.ElevationDeg, desiredEl, m.Def.ElevationRateDegPerSec * dt);

        Vec3 curDir = FromAzEl(m.AzimuthDeg, m.ElevationDeg);
        double aimErrorRad = AngleBetween(curDir, bodyDir);
        m.LastAimErrorDeg = RadiansToDeg(aimErrorRad);

        if (m.ReactionTimer > 0.0)
        {
            m.ReactionTimer -= dt;
        }

        // Per-burst lead bias (rework 3a): drawn at burst start, decays toward zero
        // during the burst (the gunner walks the burst onto the target from the tracers).
        UpdateBurst(m, dt, leadError, biasTau, burstSeconds, pauseSeconds);

        bool canFire = m.Ammo > 0 && m.Cooldown <= 0.0 && m.InBurst
            && m.ReactionTimer <= 0.0
            && aimErrorRad <= tol
            && IsWithinArc(m, curDir)
            && !IsOccluded(m, curDir)
            && !FriendInLine(frame?.ToWorldPoint(pivotWorld) ?? pivotWorld,
                frame?.ToWorldVector(orientation.Rotate(curDir)) ?? orientation.Rotate(curDir), m);
        if (!canFire)
        {
            return;
        }

        Fire(mountIndex, m, orientation, position, velocity, curDir, frame);
    }

    private void SelectTarget(MountState m, Vec3 shooterPos, Vec3 shooterVel, ICombatFrame? frame)
    {
        int best = -1;
        double bestThreat = -1.0;  // -1 so a zero-threat (stationary) target is still the best
        for (int i = 0; i < _targets.Count; i++)
        {
            DamageTarget t = _targets[i];
            if (!t.Alive)
            {
                continue;
            }

            if ((t.Position - shooterPos).Length > MaxEngagementRangeM)
            {
                continue;  // out of range: not a threat yet
            }

            if (!CanSee(t, shooterPos, frame))
            {
                continue;  // hidden by cloud
            }

            double threat = Threat(t, shooterPos, shooterVel);
            if (threat > bestThreat)
            {
                bestThreat = threat;
                best = i;
            }
        }

        if (best < 0)
        {
            m.TargetIndex = -1;
            return;
        }

        // Stick with the current target unless another is clearly more threatening.
        if (m.TargetIndex >= 0 && m.TargetIndex < _targets.Count)
        {
            DamageTarget current = _targets[m.TargetIndex];
            if (current.Alive && CanSee(current, shooterPos, frame))
            {
                double currentThreat = Threat(current, shooterPos, shooterVel);
                if (currentThreat * SwitchThreatFactor >= bestThreat)
                {
                    return;  // keep the current target (hysteresis)
                }
            }
        }

        if (m.TargetIndex != best)
        {
            m.TargetIndex = best;
            (double _, double _, double _, double reaction, _, _, _) = SkillParams(EffectiveSkill(m.Crew));
            m.ReactionTimer = reaction;
            m.InBurst = false;
            m.PauseTimer = 0.0;
        }
    }

    private static double Threat(DamageTarget t, Vec3 shooterPos, Vec3 shooterVel)
    {
        Vec3 toT = t.Position - shooterPos;
        double range = toT.Length;
        if (range < 1.0)
        {
            return 0.0;
        }

        Vec3 relVel = t.Velocity - shooterVel;
        double closing = -toT.Dot(relVel) / range;  // m/s, positive when closing
        if (closing <= 0.0)
        {
            return 0.0;
        }

        // Aspect: how head-on the target flies (1 = straight at the shooter). Folded into
        // the threat so a head-on fighter outranks a receding one at the same range.
        Vec3 toShooter = (shooterPos - t.Position).NormalizedOrZero();
        Vec3 targetDir = t.Velocity.NormalizedOrZero();
        double aspect = DeterministicMath.Max(0.0, targetDir.Dot(toShooter));
        return (closing / range) * (0.5 + 0.5 * aspect);
    }

    /// <summary>
    /// Burst discipline (spec 0011 S2 goal 2) and the per-burst lead bias (rework 3a).
    /// When a burst starts, the lead-estimation error is drawn <b>once</b> (uniform
    /// ±<paramref name="leadError"/> per axis, already scaled by the computing-sight
    /// factor) and held for the whole burst — the stream misses to one side, as a real
    /// gunner's does. During the burst the bias decays toward zero at the per-skill
    /// rate (time constant <paramref name="biasTau"/>): the gunner sees the tracers
    /// and walks the burst onto the target. The bias is <b>not</b> redrawn per round
    /// (that would turn every burst into a ~4° shotgun cone).
    /// </summary>
    private void UpdateBurst(
        MountState m, double dt, double leadError, double biasTau,
        double burst, double pause)
    {
        if (m.InBurst)
        {
            double decay = DeterministicMath.Exp(-dt / biasTau);
            m.BurstBiasAz *= decay;
            m.BurstBiasEl *= decay;
            m.BurstTimer -= dt;
            if (m.BurstTimer <= 0.0)
            {
                m.InBurst = false;
                m.PauseTimer = pause;
            }
        }
        else
        {
            m.PauseTimer -= dt;
            if (m.PauseTimer <= 0.0)
            {
                m.InBurst = true;
                m.BurstTimer = burst;
                m.BurstId++;
                m.BurstBiasAz = (m.Random.NextDouble() * 2.0 - 1.0) * leadError;
                m.BurstBiasEl = (m.Random.NextDouble() * 2.0 - 1.0) * leadError;
            }
        }
    }

    /// <summary>
    /// Fires one round of the burst (spec 0011 S2 goal 2, rework 3). The projectile
    /// direction carries the <b>per-burst lead bias</b> (<see cref="UpdateBurst"/>,
    /// constant for the burst, decaying) plus the <b>slowly varying aim wobble</b>
    /// (both in the mount's azimuth/elevation, from the mount state), and the <b>gun's
    /// own dispersion cone</b> is drawn per round (<see cref="WeaponDefinition.DispersionRad"/>).
    /// The bias and the wobble are shared by every round of the burst, so the rounds
    /// stay tightly grouped and the burst as a whole is offset from the true lead —
    /// the gunner then walks the next burst onto the target.
    /// </summary>
    private void Fire(
        int mountIndex, MountState m, Quat orientation, Vec3 position, Vec3 velocity,
        Vec3 curDirBody, ICombatFrame? frame)
    {
        Vec3 worldDir = orientation.Rotate(curDirBody);
        double dispersion = m.Def.Gun.DispersionRad;
        double offAz = m.BurstBiasAz + m.WobbleAz;
        double offEl = m.BurstBiasEl + m.WobbleEl;
        int count = m.Def.GunCount;
        for (int g = 0; g < count; g++)
        {
            int roundIndex = m.FiredCount++;
            AmmunitionDefinition? round = m.Belt is { Rounds.Length: > 0 } belt
                ? belt.Rounds[roundIndex % belt.Rounds.Length]
                : null;
            double lateral = (g - (count - 1) * 0.5) * GunLateralSpacingM;
            Vec3 gunOffset = new Vec3(0.0, lateral, 0.0);
            Vec3 muzzle = position + orientation.Rotate(m.Def.PivotBody + gunOffset);
            Vec3 dir = OffsetDir(worldDir, offAz, offEl);
            dir = ApplyNoise(dir, dispersion, ref m.Random);
            Vec3 vel = velocity + dir * m.Def.Gun.MuzzleVelocityMs;
            SpawnProjectile(mountIndex, m, round, frame?.ToWorldPoint(muzzle) ?? muzzle,
                frame?.ToWorldVector(vel) ?? vel, m.BurstId);
        }

        m.Ammo--;
        m.Cooldown = 60.0 / m.Def.Gun.RoundsPerMinute;
    }

    private void SpawnProjectile(
        int mountIndex, MountState m, AmmunitionDefinition? round,
        Vec3 position, Vec3 velocity, int burstId)
    {
        for (int i = 0; i < MaxProjectiles; i++)
        {
            ProjectileSlot slot = _pool[i];
            if (slot.Active)
            {
                continue;
            }

            slot.Active = true;
            slot.Id = _nextProjectileId++;
            slot.MountIndex = mountIndex;
            slot.Position = position;
            slot.Velocity = velocity;
            slot.Age = 0.0;
            slot.MuzzleSpeedMs = m.Def.Gun.MuzzleVelocityMs;
            if (round is not null)
            {
                slot.Damage = m.Def.Gun.Damage * round.DamageScale;
                slot.CaliberMm = round.CaliberMm;
                slot.Kind = round.Kind;
                slot.PenetrationMmRha = round.PenetrationMmRha;
                slot.ExplosiveMassKg = round.ExplosiveMassKg;
                slot.BlastRadiusM = round.BlastRadiusM;
                slot.Incendiary = round.Incendiary;
            }
            else
            {
                slot.Damage = m.Def.Gun.Damage;
                slot.CaliberMm = m.CaliberMm;
                slot.Kind = m.Explosive ? AmmunitionKind.HighExplosive : AmmunitionKind.Ball;
                slot.PenetrationMmRha = m.CaliberMm >= 20.0 ? 15.0 : (m.CaliberMm >= 12.7 ? 18.0 : 8.0);
                slot.ExplosiveMassKg = m.Explosive ? (m.CaliberMm >= 30.0 ? 0.075 : 0.012) : 0.0;
                slot.BlastRadiusM = m.Explosive ? (m.CaliberMm >= 30.0 ? 2.2 : 1.0) : 0.0;
                slot.Incendiary = m.Explosive;
            }
            slot.BurstId = burstId;
            _activeCount++;
            return;
        }
    }

    private void StepProjectiles(IGroundSurface ground, double dt, ICombatFrame? frame)
    {
        for (int i = 0; i < MaxProjectiles; i++)
        {
            ProjectileSlot p = _pool[i];
            if (!p.Active)
            {
                continue;
            }

            p.Age += dt;
            if (p.Age > ProjectileLifetimeSeconds)
            {
                p.Active = false;
                _activeCount--;
                continue;
            }

            Vec3 previous = p.Position;
            p.Velocity = frame is null
                ? new Vec3(p.Velocity.X, p.Velocity.Y, p.Velocity.Z - Isa.Gravity * dt)
                : p.Velocity + frame.Acceleration(previous, p.Velocity, out _) * dt;
            p.Position += p.Velocity * dt;

            if (frame is null ? p.Position.Z <= ground.HeightAt(p.Position.X, p.Position.Y)
                : frame.TryGroundContact(p.Position, out _))
            {
                p.Active = false;
                _activeCount--;
                continue;
            }

            // Projectiles once fired never discriminate friend or foe.
            bool hit = TryHitTargetList(_targets, p, previous)
                || TryHitTargetList(_friendlyTargets, p, previous);

            if (hit)
            {
                p.Active = false;
                _activeCount--;
            }
        }
    }

    private bool TryHitTargetList(List<DamageTarget> targets, ProjectileSlot p, Vec3 previous)
    {
        for (int t = 0; t < targets.Count; t++)
        {
            DamageTarget target = targets[t];
            if (!target.Alive)
            {
                continue;
            }

            if (target.AirframeDamage is { } airframe && target.HitboxLayout is { } layout)
            {
                double broadRadius = layout.BoundingRadiusM;
                if (DistanceSquaredToSegment(previous, p.Position, target.Position, out _)
                    > broadRadius * broadRadius)
                {
                    continue;
                }

                FillScratchProjectile(p);
                if (!BallisticHitResolver.ResolveProjectileHit(
                    previous, p.Position, _scratchProjectile,
                    target.Position, target.Orientation, layout, airframe,
                    ref _hitRandom, out Vec3 impactWorld))
                {
                    continue;
                }

                Vec3 localHit = target.Orientation.InverseRotate(impactWorld - target.Position);
                target.RecordHitPointBody(localHit);
                target.Health = airframe.IsDestroyed
                    ? 0.0
                    : target.MaxHealth * airframe.DerivedHealthFraction();
                WeaponSystem.SyncTargetAggregatesFromAirframe(target, airframe);
                RecordHit(p.Id, p.MountIndex);
                return true;
            }

            double distance = DistanceSquaredToSegment(
                previous, p.Position, target.Position, out _);
            double radius = target.Radius;
            if (distance <= radius * radius)
            {
                target.Health -= p.Damage;
                if (target.Health < 0.0)
                {
                    target.Health = 0.0;
                }

                Vec3 impact = FirstSphereEntry(previous, p.Position, target.Position, radius);
                WeaponSystem.ApplyZoneDamage(target, impact, p.Damage);
                RecordHit(p.Id, p.MountIndex);
                return true;
            }
        }

        return false;
    }

    private void FillScratchProjectile(ProjectileSlot p)
    {
        _scratchProjectile.Position = p.Position;
        _scratchProjectile.Velocity = p.Velocity;
        _scratchProjectile.Age = p.Age;
        _scratchProjectile.Damage = p.Damage;
        _scratchProjectile.SlotIndex = p.MountIndex;
        _scratchProjectile.Alive = true;
        _scratchProjectile.MuzzleSpeedMs = p.MuzzleSpeedMs;
        _scratchProjectile.CaliberMm = p.CaliberMm;
        _scratchProjectile.Kind = p.Kind;
        _scratchProjectile.PenetrationMmRha = p.PenetrationMmRha;
        _scratchProjectile.ExplosiveMassKg = p.ExplosiveMassKg;
        _scratchProjectile.BlastRadiusM = p.BlastRadiusM;
        _scratchProjectile.Incendiary = p.Incendiary;
    }

    private void RecordHit(int roundId, int mountIndex)
    {
        if (_hitCount < MaxHitsPerTick)
        {
            _hitRoundIds[_hitCount] = roundId;
            _hitMounts[_hitCount] = mountIndex;
            _hitCount++;
        }
    }

    private bool IsWithinArc(MountState m, Vec3 bodyDir)
    {
        double az = RadiansToDeg(DeterministicMath.Atan2(bodyDir.Y, bodyDir.X));
        double el = RadiansToDeg(DeterministicMath.Atan2(
            -bodyDir.Z, DeterministicMath.Sqrt(bodyDir.X * bodyDir.X + bodyDir.Y * bodyDir.Y)));
        if (el < m.Def.ElevationMinDeg || el > m.Def.ElevationMaxDeg)
        {
            return false;
        }

        double min = m.Def.AzimuthMinDeg;
        double max = m.Def.AzimuthMaxDeg;
        return min <= max ? (az >= min && az <= max) : (az >= min || az <= max);
    }

    private bool IsOccluded(MountState m, Vec3 bodyDir)
    {
        for (int i = 0; i < m.Def.Occlusion.Length; i++)
        {
            OcclusionCone cone = m.Def.Occlusion[i];
            if (AngleBetween(bodyDir, cone.DirectionBody) <= cone.HalfAngleDeg * DeterministicMath.DegToRad)
            {
                return true;
            }
        }

        return false;
    }

    private bool FriendInLine(Vec3 muzzle, Vec3 worldDir, MountState m)
    {
        for (int i = 0; i < _friends.Count; i++)
        {
            GunnerFriend f = _friends[i];
            Vec3 toF = f.Position - muzzle;
            double along = toF.Dot(worldDir);
            if (along <= 0.0)
            {
                continue;
            }

            Vec3 closest = muzzle + worldDir * along;
            double dist = (f.Position - closest).Length;
            if (dist <= f.ClearanceRadius)
            {
                return true;
            }
        }

        return false;
    }

    private GunnerSkill EffectiveSkill(GunnerState crew) => crew switch
    {
        GunnerState.Wounded => Degrade(Skill),
        _ => Skill,
    };

    private static GunnerSkill Degrade(GunnerSkill skill) => skill switch
    {
        GunnerSkill.Veteran => GunnerSkill.Average,
        GunnerSkill.Average => GunnerSkill.Novice,
        _ => GunnerSkill.Novice,
    };

    /// <summary>
    /// Per-skill gunnery parameters (spec 0011 S2 goal 2, rework 3). <c>WobbleAmpRad</c>
    /// is the peak amplitude of the slowly varying aim wobble (a sum of three
    /// incommensurate sinusoids, RMS ≈ 0.41× the peak; it replaces the old per-round
    /// white aim noise with the same RMS, so the rounds of one burst stay grouped). The
    /// <c>LeadErrorRad</c> is the lead-estimation error for a ring/reflector sight —
    /// drawn <b>once per burst</b> as the burst's bias (a computing sight scales it by
    /// <see cref="ComputingSightLeadFactor"/>); it is larger than the old per-round value
    /// because the bias decays during the burst (the <c>BiasTauSeconds</c> tracer
    /// correction: average ~1–2 s, faster for veterans, slower for novices), so the
    /// <b>effective</b> (mean-square) lead error over a burst matches the old per-round
    /// one. <c>ReactionSeconds</c> is the delay before a newly acquired target is fired
    /// at; <c>BurstSeconds</c>/<c>PauseSeconds</c> are the burst discipline;
    /// <c>FireToleranceRad</c> is the aim error within which the mount may fire. The
    /// per-burst bias is the dominant accuracy term (a novice's burst is several degrees
    /// off, a veteran's about half that — a few hits per 1,000 rounds), the wobble and
    /// the gun dispersion set the (much smaller) within-burst spread — the operational
    /// WWII range, not a per-round shotgun cone and not a perfect lead.
    /// </summary>
    private static (double WobbleAmpRad, double LeadErrorRad, double BiasTauSeconds, double ReactionSeconds, double BurstSeconds, double PauseSeconds, double FireToleranceRad) SkillParams(GunnerSkill skill) => skill switch
    {
        GunnerSkill.Novice => (110.0e-3, 110.0e-3, 3.0, 1.5, 0.5, 1.5, 5.0e-3),
        GunnerSkill.Veteran => (65.0e-3, 80.0e-3, 1.0, 0.3, 1.5, 0.6, 1.5e-3),
        _ => (80.0e-3, 80.0e-3, 1.5, 0.8, 1.0, 1.0, 3.0e-3),
    };

    // The aim wobble (rework 3b): a band-limited signal per mount, the sum of three
    // incommensurate sinusoids (no common period, so the pattern never repeats within an
    // engagement). The frequencies (0.13–0.5 Hz) are the gunner's pointing steadiness:
    // slow enough that the rounds of one burst share (nearly) the same wobble (the
    // within-burst spread is the small change of the wobble plus the gun dispersion, not
    // a per-round redraw of the lead), fast enough that the wobble is re-drawn many times
    // over an engagement (the hit rate is set by the wobble amplitude, not by the luck of
    // one burst's draw).
    private const double WobbleFreq1 = 0.8;   // rad/s
    private const double WobbleFreq2 = 1.8;
    private const double WobbleFreq3 = 3.2;

    private static double Wobble(double t, double p1, double p2, double p3)
    {
        double s = DeterministicMath.Sin(WobbleFreq1 * t + p1)
            + DeterministicMath.Sin(WobbleFreq2 * t + p2)
            + DeterministicMath.Sin(WobbleFreq3 * t + p3);
        return s / 3.0;   // peak ±1, RMS ≈ 0.41
    }

    /// <summary>Rotates <paramref name="dir"/> by the small azimuth/elevation offsets (rad) in the plane perpendicular to it.</summary>
    private static Vec3 OffsetDir(Vec3 dir, double offAz, double offEl)
    {
        Vec3 helper = DeterministicMath.Abs(dir.Z) < 0.9 ? Vec3.UnitZ : Vec3.UnitX;
        Vec3 t1 = Vec3.Cross(dir, helper).NormalizedOrZero();
        Vec3 t2 = Vec3.Cross(dir, t1);
        return (dir + t1 * offAz + t2 * offEl).NormalizedOrZero();
    }

    /// <summary>
    /// Iterative intercept (lead) solve (spec 0011 S2 goal 2). Returns the launch direction
    /// (unit, world) that puts a projectile of the given muzzle speed, inheriting the
    /// shooter's velocity and dropping under gravity, on the target's predicted position.
    /// The time of flight is <paramref name="timeOfFlight"/>.
    /// </summary>
    public static Vec3 ComputeLead(
        Vec3 muzzle, Vec3 shooterVelocity, Vec3 targetPosition, Vec3 targetVelocity,
        double muzzleSpeed, out double timeOfFlight)
    {
        double t = (targetPosition - muzzle).Length / muzzleSpeed;
        if (t < 1e-3)
        {
            t = 1e-3;
        }

        for (int i = 0; i < 5; i++)
        {
            Vec3 aim = targetPosition + targetVelocity * t;
            Vec3 r = aim - muzzle - shooterVelocity * t;
            r = new Vec3(r.X, r.Y, r.Z + 0.5 * Isa.Gravity * t * t);
            double newT = r.Length / muzzleSpeed;
            if (newT < 1e-3)
            {
                break;
            }

            t = newT;
        }

        Vec3 aimFinal = targetPosition + targetVelocity * t;
        Vec3 rFinal = aimFinal - muzzle - shooterVelocity * t;
        rFinal = new Vec3(rFinal.X, rFinal.Y, rFinal.Z + 0.5 * Isa.Gravity * t * t);
        timeOfFlight = t;
        return rFinal.NormalizedOrZero();
    }

    private static Vec3 ApplyNoise(Vec3 dir, double sigma, ref DeterministicRandom rng)
    {
        Vec3 helper = DeterministicMath.Abs(dir.Z) < 0.9 ? Vec3.UnitZ : Vec3.UnitX;
        Vec3 t1 = Vec3.Cross(dir, helper).NormalizedOrZero();
        Vec3 t2 = Vec3.Cross(dir, t1);
        double a = (rng.NextDouble() - 0.5) * 2.0 * sigma;
        double b = (rng.NextDouble() - 0.5) * 2.0 * sigma;
        return (dir + t1 * a + t2 * b).NormalizedOrZero();
    }

    private static Vec3 FromAzEl(double azDeg, double elDeg)
    {
        double az = azDeg * DeterministicMath.DegToRad;
        double el = elDeg * DeterministicMath.DegToRad;
        double c = DeterministicMath.Cos(el);
        return new Vec3(c * DeterministicMath.Cos(az), c * DeterministicMath.Sin(az), -DeterministicMath.Sin(el));
    }

    private static double RadiansToDeg(double rad) => rad * (180.0 / DeterministicMath.Pi);

    private static double NormalizeDeg(double deg)
    {
        while (deg > 180.0)
        {
            deg -= 360.0;
        }

        while (deg < -180.0)
        {
            deg += 360.0;
        }

        return deg;
    }

    private static double MoveToward(double current, double target, double maxStep)
    {
        double diff = target - current;
        if (DeterministicMath.Abs(diff) <= maxStep)
        {
            return target;
        }

        return current + DeterministicMath.Sign(diff) * maxStep;
    }

    private static double MoveAngleToward(double current, double target, double maxStep)
    {
        double diff = NormalizeDeg(target - current);
        if (DeterministicMath.Abs(diff) <= maxStep)
        {
            return NormalizeDeg(target);
        }

        return NormalizeDeg(current + DeterministicMath.Sign(diff) * maxStep);
    }

    private static double AngleBetween(Vec3 a, Vec3 b)
    {
        Vec3 cross = Vec3.Cross(a, b);
        return DeterministicMath.Atan2(cross.Length, a.Dot(b));
    }

    private static double DistanceSquaredToSegment(
        Vec3 a, Vec3 b, Vec3 point, out Vec3 closest)
    {
        Vec3 ab = b - a;
        double lengthSquared = ab.LengthSquared;
        if (lengthSquared < 1e-12)
        {
            closest = a;
            return (point - a).LengthSquared;
        }

        double t = (point - a).Dot(ab) / lengthSquared;
        t = DeterministicMath.Clamp(t, 0.0, 1.0);
        closest = a + ab * t;
        return (point - closest).LengthSquared;
    }

    private static Vec3 FirstSphereEntry(Vec3 a, Vec3 b, Vec3 center, double radius)
    {
        Vec3 d = b - a;
        Vec3 f = a - center;
        double c = f.LengthSquared - radius * radius;
        if (c <= 0.0)
        {
            return a;
        }

        double aa = d.LengthSquared;
        if (aa < 1e-12)
        {
            return a;
        }

        double bb = 2.0 * f.Dot(d);
        double discriminant = bb * bb - 4.0 * aa * c;
        if (discriminant < 0.0)
        {
            return a;
        }

        double t = (-bb - DeterministicMath.Sqrt(discriminant)) / (2.0 * aa);
        t = DeterministicMath.Clamp(t, 0.0, 1.0);
        return a + d * t;
    }
}