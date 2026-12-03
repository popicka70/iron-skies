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
/// <para>Accuracy (spec 0011 S2 goal 2, rework): the projectile direction carries three
/// independent error sources, not one fudge factor — the gunner's aim steadiness (angular,
/// per skill), the lead-estimation error (large for a ring/reflector sight, a quarter for a
/// K-series computing sight, <see cref="GunMountDefinition.ComputingSight"/>), and the
/// gun's own dispersion cone (<see cref="WeaponDefinition.DispersionRad"/>). The finite
/// traverse/elevation rate adds the tracking lag on a crossing target. The result is the
/// few-per-1,000-rounds hit rate of operational WWII flexible gunnery (the 1943 Eglin AAF
/// tests measured ~0.5 % for aimed fire), not the near-100 % of a perfect lead.</para>
///
/// <para>Determinism: only <see cref="DeterministicMath"/> is used in <see cref="Step"/>
/// (no <c>System.Math</c> transcendentals, no <c>float</c>, no FMA); the projectile pool
/// and the mount array are preallocated, so a step allocates nothing. In multiplayer the
/// server owns this system; clients render its tracers/hits (spec 0011 S2 goal 4).</para>
/// </summary>
public sealed class GunnerSystem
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
    }

    private readonly MountState[] _mounts;
    private readonly ProjectileSlot[] _pool = new ProjectileSlot[MaxProjectiles];
    private readonly List<DamageTarget> _targets = new();
    private readonly List<GunnerFriend> _friends = new();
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

    public GunnerSystem(GunMountDefinition[] mounts, ulong randomSeed)
    {
        ArgumentNullException.ThrowIfNull(mounts);
        _mounts = new MountState[mounts.Length];
        for (int i = 0; i < mounts.Length; i++)
        {
            GunMountDefinition def = mounts[i];
            def.Validate("gunners", i);
            // Start at the middle of the arc (the short way round for a wrap arc).
            double startAz = NormalizeDeg(0.5 * (def.AzimuthMinDeg + def.AzimuthMaxDeg));
            _mounts[i] = new MountState
            {
                Def = def,
                Ammo = def.Gun.Ammo,
                AzimuthDeg = startAz,
                ElevationDeg = DeterministicMath.Clamp(0.0, def.ElevationMinDeg, def.ElevationMaxDeg),
                Random = new DeterministicRandom(randomSeed ^ (0x9E3779B97F4A7C15UL * (ulong)(i + 1))),
            };
        }

        for (int i = 0; i < MaxProjectiles; i++)
        {
            _pool[i] = new ProjectileSlot();
        }
    }

    public int MountCount => _mounts.Length;
    public string MountName(int index) => _mounts[index].Def.Name;
    public int MountAmmo(int index) => _mounts[index].Ammo;
    public GunnerState MountCrewState(int index) => _mounts[index].Crew;
    public int MountTargetIndex(int index) => _mounts[index].TargetIndex;
    public double MountAimErrorDeg(int index) => _mounts[index].LastAimErrorDeg;
    public int MountGunCount(int index) => _mounts[index].Def.GunCount;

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

    public void AddTarget(DamageTarget target) => _targets.Add(target);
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

    public void Step(
        Quat orientation, Vec3 position, Vec3 velocity,
        IGroundSurface ground, double dt)
    {
        _hitCount = 0;
        for (int i = 0; i < _mounts.Length; i++)
        {
            StepMount(i, _mounts[i], orientation, position, velocity, dt);
        }

        StepProjectiles(ground, dt);
    }

    private void StepMount(
        int mountIndex, MountState m, Quat orientation, Vec3 position, Vec3 velocity, double dt)
    {
        if (m.Crew == GunnerState.Killed)
        {
            return;
        }

        m.Cooldown -= dt;
        SelectTarget(m, position, velocity);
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
            pivotWorld, velocity, target.Position, target.Velocity,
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

        UpdateBurst(m, dt);

        GunnerSkill skill = EffectiveSkill(m.Crew);
        (double aimNoise, double leadError, _, _, _, double tol) = SkillParams(skill);
        if (m.Def.ComputingSight)
        {
            leadError *= ComputingSightLeadFactor;
        }

        bool canFire = m.Ammo > 0 && m.Cooldown <= 0.0 && m.InBurst
            && m.ReactionTimer <= 0.0
            && aimErrorRad <= tol
            && IsWithinArc(m, curDir)
            && !IsOccluded(m, curDir)
            && !FriendInLine(pivotWorld, orientation.Rotate(curDir), m);
        if (!canFire)
        {
            return;
        }

        Fire(mountIndex, m, orientation, position, velocity, curDir, aimNoise, leadError);
    }

    private void SelectTarget(MountState m, Vec3 shooterPos, Vec3 shooterVel)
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
            if (current.Alive)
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
            (double _, _, double reaction, _, _, _) = SkillParams(EffectiveSkill(m.Crew));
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

    private void UpdateBurst(MountState m, double dt)
    {
        (double _, _, _, double burst, double pause, _) = SkillParams(EffectiveSkill(m.Crew));
        if (m.InBurst)
        {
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
            }
        }
    }

    private void Fire(
        int mountIndex, MountState m, Quat orientation, Vec3 position, Vec3 velocity,
        Vec3 curDirBody, double aimNoise, double leadError)
    {
        Vec3 worldDir = orientation.Rotate(curDirBody);
        double dispersion = m.Def.Gun.DispersionRad;
        int count = m.Def.GunCount;
        for (int g = 0; g < count; g++)
        {
            double lateral = (g - (count - 1) * 0.5) * GunLateralSpacingM;
            Vec3 gunOffset = new Vec3(0.0, lateral, 0.0);
            Vec3 muzzle = position + orientation.Rotate(m.Def.PivotBody + gunOffset);
            // Three independent angular error sources (spec 0011 S2 goal 2): the gunner's
            // aim steadiness, the lead-estimation error (the sight's, already scaled by the
            // computing-sight factor) and the gun's own dispersion cone. Each round draws
            // all three, so the rounds of a burst scatter independently.
            Vec3 dir = ApplyNoise(worldDir, aimNoise, ref m.Random);
            dir = ApplyNoise(dir, leadError, ref m.Random);
            dir = ApplyNoise(dir, dispersion, ref m.Random);
            Vec3 vel = velocity + dir * m.Def.Gun.MuzzleVelocityMs;
            SpawnProjectile(mountIndex, muzzle, vel, m.Def.Gun.Damage);
        }

        m.Ammo--;
        m.Cooldown += 60.0 / m.Def.Gun.RoundsPerMinute;
    }

    private void SpawnProjectile(int mountIndex, Vec3 position, Vec3 velocity, double damage)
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
            slot.Damage = damage;
            _activeCount++;
            return;
        }
    }

    private void StepProjectiles(IGroundSurface ground, double dt)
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
            p.Velocity = new Vec3(p.Velocity.X, p.Velocity.Y, p.Velocity.Z - Isa.Gravity * dt);
            p.Position += p.Velocity * dt;

            if (p.Position.Z <= ground.HeightAt(p.Position.X, p.Position.Y))
            {
                p.Active = false;
                _activeCount--;
                continue;
            }

            bool hit = false;
            for (int t = 0; t < _targets.Count; t++)
            {
                DamageTarget target = _targets[t];
                if (!target.Alive)
                {
                    continue;
                }

                double distance = DistanceSquaredToSegment(
                    previous, p.Position, target.Position, out Vec3 hitPoint);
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
                    if (_hitCount < MaxHitsPerTick)
                    {
                        _hitRoundIds[_hitCount] = p.Id;
                        _hitMounts[_hitCount] = p.MountIndex;
                        _hitCount++;
                    }

                    hit = true;
                    break;
                }
            }

            if (hit)
            {
                p.Active = false;
                _activeCount--;
            }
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
    /// Per-skill gunnery parameters (spec 0011 S2 goal 2). <c>AimNoiseRad</c> is the
    /// gunner's pointing steadiness (angular half-range, applied per round); <c>LeadErrorRad</c>
    /// is the lead-estimation error for a ring/reflector sight (a computing sight scales it
    /// by <see cref="ComputingSightLeadFactor"/>); <c>ReactionSeconds</c> is the delay
    /// before a newly acquired target is fired at; <c>BurstSeconds</c>/<c>PauseSeconds</c>
    /// are the burst discipline; <c>FireToleranceRad</c> is the aim error within which the
    /// mount may fire. The aim noise and lead error are the dominant accuracy terms: a
    /// novice's total cone is several degrees (a few hits per 1,000 rounds), a veteran's is
    /// about half that (about twice the hits) — the operational WWII range, not a perfect
    /// lead.
    /// </summary>
    private static (double AimNoiseRad, double LeadErrorRad, double ReactionSeconds, double BurstSeconds, double PauseSeconds, double FireToleranceRad) SkillParams(GunnerSkill skill) => skill switch
    {
        GunnerSkill.Novice => (75.0e-3, 100.0e-3, 1.5, 0.5, 1.5, 5.0e-3),
        GunnerSkill.Veteran => (37.0e-3, 50.0e-3, 0.3, 1.5, 0.6, 1.5e-3),
        _ => (52.0e-3, 70.0e-3, 0.8, 1.0, 1.0, 3.0e-3),
    };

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