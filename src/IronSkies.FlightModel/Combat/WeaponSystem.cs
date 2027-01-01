using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Combat;

/// <summary>
/// Deterministic gun and projectile simulation. Projectiles are stepped in the local
/// ENU frame, affected by gravity, and tested against the terrain and spherical targets.
/// In multiplayer the server owns this system; clients render its results.
/// </summary>
public sealed class WeaponSystem
{
    private const double ProjectileLifetimeSeconds = 4.0;

    /// <summary>Radius around a declared engine position that counts as an engine hit.</summary>
    private const double EngineHitRadiusM = 1.5;

    /// <summary>Capacity of the fixed-size observational impact ring buffer.</summary>
    public const int MaxImpactEvents = 256;

    private const int InitialProjectilePoolCapacity = 1024;

    private sealed class Slot
    {
        public required WeaponDefinition Definition { get; init; }
        public required double CaliberMm { get; init; }
        public required bool Explosive { get; init; }
        public required WeaponFireMask FireGroup { get; init; }
        public required Vec3 AimDirectionBody { get; set; }
        public BeltDefinition? Belt { get; init; }
        public int Ammo;
        public double Cooldown;
        public int FiredCount;
    }

    private readonly List<Slot> _slots = new();
    private readonly List<Projectile> _projectiles = new();
    private readonly Stack<Projectile> _projectilePool = new(InitialProjectilePoolCapacity);
    private readonly List<DamageTarget> _targets = new();
    private readonly ProjectileImpactEvent[] _impacts = new ProjectileImpactEvent[MaxImpactEvents];
    private readonly int[] _cookOffCursor = new int[3];
    private readonly ulong _initialSeed;
    private int _impactCount;
    private long _impactTotal;
    private DeterministicRandom _random;
    private RecoilImpulse _recoil;

    /// <summary>
    /// The recoil impulse produced by the shots fired on the most recent
    /// <see cref="Step"/> (body linear and angular impulse, N·s). The simulator applies
    /// it to the airframe (spec 0012 step 4). Zero when nothing was fired.
    /// </summary>
    public RecoilImpulse Recoil => _recoil;

    /// <summary>
    /// Bitmask of disabled fixed-gun slots (bit <c>1UL &lt;&lt; slotIndex</c>). Disabled slots
    /// cannot fire, though their cooldown timers still decrement cleanly.
    /// </summary>
    public ulong DisabledSlotMask { get; set; }

    public WeaponSystem(
        AircraftDefinition definition,
        ulong randomSeed,
        AmmunitionCatalogue? ammoCatalogue = null,
        double convergenceOverrideM = 0.0,
        WeaponDefinition[]? extraWeapons = null,
        bool replaceFixedWeapons = false)
    {
        _initialSeed = randomSeed;
        for (int i = 0; i < InitialProjectilePoolCapacity; i++)
        {
            _projectilePool.Push(new Projectile());
        }

        double defaultConvergence = convergenceOverrideM > 0.0
            ? convergenceOverrideM
            : definition.ConvergenceDistanceM;

        if (!replaceFixedWeapons)
        {
            foreach (WeaponDefinition weapon in definition.Weapons)
            {
                AddSlot(definition.Id, weapon, ammoCatalogue, defaultConvergence);
            }
        }

        if (extraWeapons is { Length: > 0 })
        {
            foreach (WeaponDefinition weapon in extraWeapons)
            {
                AddSlot(definition.Id, weapon, ammoCatalogue, defaultConvergence);
            }
        }

        _random = new DeterministicRandom(randomSeed);
    }

    private void AddSlot(
        string aircraftId,
        WeaponDefinition weapon,
        AmmunitionCatalogue? ammoCatalogue,
        double defaultConvergenceM)
    {
        weapon.Validate(aircraftId, _slots.Count);
        double caliberMm = InferCaliberMm(weapon);
        BeltDefinition? belt = null;
        if (ammoCatalogue is not null && !string.IsNullOrWhiteSpace(weapon.BeltId))
        {
            ammoCatalogue.TryGetBelt(weapon.BeltId, out belt);
        }

        double effectiveCaliberMm = belt is { Rounds.Length: > 0 }
            ? belt.Rounds[0].CaliberMm
            : caliberMm;
        bool hasMeasuredCaliber = belt is { Rounds.Length: > 0 } || weapon.ProjectileMassKg > 0.0;
        WeaponFireMask fireGroup = weapon.Group == WeaponGroup.Secondary
            || (hasMeasuredCaliber && effectiveCaliberMm >= 15.0)
            ? WeaponFireMask.Secondary
            : WeaponFireMask.Primary;

        double convM = weapon.ConvergenceDistanceM > 0.0 ? weapon.ConvergenceDistanceM : defaultConvergenceM;
        Vec3 aimBody = ComputeSlotAimDirectionBody(weapon, belt, convM);

        _slots.Add(new Slot
        {
            Definition = weapon,
            CaliberMm = effectiveCaliberMm,
            Explosive = effectiveCaliberMm >= 20.0,
            FireGroup = fireGroup,
            AimDirectionBody = aimBody,
            Belt = belt,
            Ammo = weapon.Ammo,
        });
    }

    /// <summary>
    /// Re-harmonizes all fixed-gun slots to <paramref name="meters"/> (clamped to [50, 1000] m).
    /// Call at sortie spawn before simulation steps; allocates zero heap memory.
    /// </summary>
    public void SetConvergence(double meters)
    {
        if (!double.IsFinite(meters) || meters <= 0.0)
        {
            return;
        }

        double clamped = DeterministicMath.Clamp(meters, 50.0, 1000.0);
        for (int i = 0; i < _slots.Count; i++)
        {
            Slot slot = _slots[i];
            slot.AimDirectionBody = ComputeSlotAimDirectionBody(slot.Definition, slot.Belt, clamped);
        }
    }

    private static Vec3 ComputeSlotAimDirectionBody(
        WeaponDefinition weapon, BeltDefinition? belt, double convergenceM)
    {
        if (convergenceM <= 1.0 || !double.IsFinite(convergenceM))
        {
            return Vec3.UnitX;
        }

        double aimY = DeterministicMath.Abs(weapon.MuzzleOffsetBody.Y) > 0.45
            ? -weapon.MuzzleOffsetBody.Y
            : 0.0;
        double dragFactor = weapon.DragFactorM2PerKg > 0.0
            ? weapon.DragFactorM2PerKg
            : ComputeBeltMeanDrag(belt);
        return SolveHarmonizedAimBody(convergenceM, aimY, weapon.MuzzleVelocityMs, dragFactor);
    }

    public IReadOnlyList<Projectile> Projectiles => _projectiles;
    public IReadOnlyList<DamageTarget> Targets => _targets;

    /// <summary>
    /// Number of observational projectile impacts retained in the ring buffer (up to
    /// <see cref="MaxImpactEvents"/>). Presentation-only; never read by simulation physics.
    /// </summary>
    public int ImpactEventCount => _impactCount;

    /// <summary>
    /// Monotonic total count of projectile impacts recorded since construction or
    /// <see cref="Reset"/>. Presentation-only; never read by simulation physics.
    /// </summary>
    public long ImpactEventTotal => _impactTotal;

    /// <summary>
    /// Returns the <paramref name="index"/>-th retained observational impact event in
    /// chronological order (<c>0</c> = oldest retained, <c>ImpactEventCount - 1</c> = newest).
    /// </summary>
    public ProjectileImpactEvent ImpactEventAt(int index)
    {
        if ((uint)index >= (uint)_impactCount)
        {
            throw new ArgumentOutOfRangeException(nameof(index));
        }

        long oldest = _impactTotal - _impactCount;
        return _impacts[(int)((oldest + index) % MaxImpactEvents)];
    }

    /// <summary>
    /// Retrieves the observational impact event for monotonic <paramref name="sequence"/>
    /// if it is still within the retained ring buffer window. Zero allocations.
    /// </summary>
    public bool TryGetImpactEvent(long sequence, out ProjectileImpactEvent impact)
    {
        long oldest = _impactTotal - _impactCount;
        if (sequence < oldest || sequence >= _impactTotal)
        {
            impact = default;
            return false;
        }

        impact = _impacts[(int)(sequence % MaxImpactEvents)];
        return true;
    }

    /// <summary>
    /// Clears in-flight projectiles, observational impact events, and recoil, and restores
    /// gun slot ammunition, cooldowns, fired counts, and RNG state.
    /// </summary>
    public void Reset()
    {
        for (int i = 0; i < _projectiles.Count; i++)
        {
            _projectilePool.Push(_projectiles[i]);
        }
        _projectiles.Clear();
        _recoil = default;
        _impactCount = 0;
        _impactTotal = 0;
        Array.Clear(_impacts);
        Array.Clear(_cookOffCursor);
        for (int s = 0; s < _slots.Count; s++)
        {
            Slot slot = _slots[s];
            slot.Ammo = slot.Definition.Ammo;
            slot.Cooldown = 0.0;
            slot.FiredCount = 0;
        }

        _random = new DeterministicRandom(_initialSeed);
    }

    /// <summary>Number of fixed-gun installations (read-only presentation telemetry).</summary>
    public int SlotCount => _slots.Count;

    /// <summary>Remaining ammunition in gun slot <paramref name="index"/> (read-only).</summary>
    public int SlotAmmo(int index) =>
        (uint)index < (uint)_slots.Count ? _slots[index].Ammo : 0;

    /// <summary>Monotonic count of rounds fired by gun slot <paramref name="index"/> (read-only).</summary>
    public int SlotFiredCount(int index) =>
        (uint)index < (uint)_slots.Count ? _slots[index].FiredCount : 0;

    /// <summary>Gun definition for slot <paramref name="index"/> (read-only).</summary>
    public WeaponDefinition SlotDefinition(int index) => _slots[index].Definition;

    /// <summary>True when slot <paramref name="index"/> fires a loaded cartridge belt from <c>ammunition.json</c>.</summary>
    public bool SlotHasBelt(int index) =>
        (uint)index < (uint)_slots.Count && _slots[index].Belt is not null;

    /// <summary>
    /// Returns true if any gun slot belonging to ammunition bank <paramref name="bank"/>
    /// (<c>0</c> = Left wing <c>Y &lt; -0.45</c>, <c>1</c> = Right wing <c>Y &gt; 0.45</c>, <c>2</c> = Nose)
    /// still carries live rounds (Spec 0159; zero allocations).
    /// </summary>
    public bool HasAmmoInBank(int bank)
    {
        if ((uint)bank >= 3u)
        {
            return false;
        }
        for (int i = 0; i < _slots.Count; i++)
        {
            if (SlotAmmoBank(_slots[i]) == bank && _slots[i].Ammo > 0)
            {
                return true;
            }
        }
        return false;
    }

    /// <summary>
    /// Detonates and drains one live round from ammunition bank <paramref name="bank"/> (<c>0</c>=L, <c>1</c>=R, <c>2</c>=Nose)
    /// during thermal cook-off (Spec 0159; zero allocations). Sets <paramref name="isHeavyHe"/> when the cooked-off
    /// cartridge is a &gt;= 20 mm high-explosive / HEI / Minengeschoss shell capable of sympathetic blast damage.
    /// </summary>
    public bool CookOffBankRound(int bank, out bool isHeavyHe)
    {
        isHeavyHe = false;
        if ((uint)bank >= 3u || _slots.Count == 0)
        {
            return false;
        }

        int count = _slots.Count;
        int start = _cookOffCursor[bank] % count;
        for (int offset = 0; offset < count; offset++)
        {
            int idx = (start + offset) % count;
            Slot slot = _slots[idx];
            if (SlotAmmoBank(slot) != bank || slot.Ammo <= 0)
            {
                continue;
            }

            int roundIndex = slot.FiredCount++;
            slot.Ammo--;
            _cookOffCursor[bank] = (idx + 1) % count;

            if (slot.Belt is { Rounds.Length: > 0 } belt)
            {
                AmmunitionDefinition r = belt.Rounds[(roundIndex + idx) % belt.Rounds.Length];
                isHeavyHe = r.CaliberMm >= 20.0
                    && (r.ExplosiveMassKg > 0.0
                        || r.Kind is AmmunitionKind.HighExplosive
                            or AmmunitionKind.HighExplosiveIncendiary
                            or AmmunitionKind.Minengeschoss);
            }
            else
            {
                isHeavyHe = slot.CaliberMm >= 20.0 && slot.Explosive;
            }
            return true;
        }

        return false;
    }

    private static int SlotAmmoBank(Slot slot)
    {
        double y = slot.Definition.MuzzleOffsetBody.Y;
        return y < -0.45 ? 0 : (y > 0.45 ? 1 : 2);
    }

    /// <summary>True when at least one installed fixed gun belongs to the machine-gun (Primary) group.</summary>
    public bool HasPrimaryGuns
    {
        get
        {
            for (int i = 0; i < _slots.Count; i++)
            {
                if (_slots[i].FireGroup == WeaponFireMask.Primary)
                {
                    return true;
                }
            }

            return false;
        }
    }

    /// <summary>True when at least one installed fixed gun belongs to the cannon (Secondary, &gt;= 15 mm) group.</summary>
    public bool HasSecondaryGuns
    {
        get
        {
            for (int i = 0; i < _slots.Count; i++)
            {
                if (_slots[i].FireGroup == WeaponFireMask.Secondary)
                {
                    return true;
                }
            }

            return false;
        }
    }

    public int TotalAmmo
    {
        get
        {
            int total = 0;
            foreach (Slot slot in _slots)
            {
                total += slot.Ammo;
            }

            return total;
        }
    }

    public int AliveTargets
    {
        get
        {
            int alive = 0;
            foreach (DamageTarget target in _targets)
            {
                if (target.Alive)
                {
                    alive++;
                }
            }

            return alive;
        }
    }

    public void AddTarget(DamageTarget target) => _targets.Add(target);
    public bool RemoveTarget(DamageTarget target) => _targets.Remove(target);

    public void Step(
        bool fire, Quat orientation, Vec3 position, Vec3 velocity,
        IGroundSurface ground, double dt, ICombatFrame? frame = null) =>
        Step(fire, orientation, position, velocity, ground, dt, frame, Vec3.Zero, WeaponFireMask.All);

    public void Step(
        bool fire, Quat orientation, Vec3 position, Vec3 velocity,
        IGroundSurface ground, double dt, ICombatFrame? frame,
        Vec3 windVelocityEnu, WeaponFireMask fireMask = WeaponFireMask.All)
    {
        _recoil = default;
        Vec3 windWorld = frame?.ToWorldVector(windVelocityEnu) ?? windVelocityEnu;
        for (int s = 0; s < _slots.Count; s++)
        {
            Slot slot = _slots[s];
            WeaponFireMask slotBit = slot.FireGroup;
            bool slotDisabled = (uint)s < 64u && (DisabledSlotMask & (1UL << s)) != 0UL;
            bool slotWantsFire = fire && !slotDisabled && (fireMask & slotBit) != 0 && slot.Ammo > 0;
            if (!slotWantsFire)
            {
                if (slot.Cooldown > 0.0)
                {
                    slot.Cooldown = DeterministicMath.Max(0.0, slot.Cooldown - dt);
                }
                continue;
            }

            slot.Cooldown -= dt;
            if (slot.Cooldown > 0.0)
            {
                continue;
            }

            Spawn(s, slot, orientation, position, velocity, frame);
            slot.Ammo--;
            slot.Cooldown += 60.0 / slot.Definition.RoundsPerMinute;
        }

        if (_projectiles.Count == 0)
        {
            return;
        }

        // Precompute combined AABB of all alive air targets once per tick so bullets far from
        // every target skip the per-target segment-distance loop in O(1).
        bool hasAliveTargets = false;
        double tMinX = double.PositiveInfinity, tMaxX = double.NegativeInfinity;
        double tMinY = double.PositiveInfinity, tMaxY = double.NegativeInfinity;
        double tMinZ = double.PositiveInfinity, tMaxZ = double.NegativeInfinity;
        for (int t = 0; t < _targets.Count; t++)
        {
            DamageTarget target = _targets[t];
            if (!target.Alive)
            {
                continue;
            }

            double r = target.AirframeDamage is not null && target.HitboxLayout is { } layout
                ? layout.BoundingRadiusM
                : target.Radius;
            Vec3 tp = target.Position;
            double x0 = tp.X - r, x1 = tp.X + r;
            double y0 = tp.Y - r, y1 = tp.Y + r;
            double z0 = tp.Z - r, z1 = tp.Z + r;
            if (x0 < tMinX) tMinX = x0;
            if (x1 > tMaxX) tMaxX = x1;
            if (y0 < tMinY) tMinY = y0;
            if (y1 > tMaxY) tMaxY = y1;
            if (z0 < tMinZ) tMinZ = z0;
            if (z1 > tMaxZ) tMaxZ = z1;
            hasAliveTargets = true;
        }

        IGroundSurfaceBounds? groundBounds = ground as IGroundSurfaceBounds;

        for (int i = _projectiles.Count - 1; i >= 0; i--)
        {
            Projectile projectile = _projectiles[i];
            projectile.Age += dt;
            if (projectile.Age > ProjectileLifetimeSeconds)
            {
                RetireProjectile(i, projectile);
                continue;
            }

            if (projectile.SelfDestructSeconds > 0.0 && projectile.Age >= projectile.SelfDestructSeconds)
            {
                RecordImpact(
                    projectile.Position,
                    projectile.Velocity,
                    projectile,
                    ProjectileImpactKind.Airburst);
                RetireProjectile(i, projectile);
                continue;
            }

            Vec3 previous = projectile.Position;
            double altM;
            Vec3 baseAccel;
            if (frame is null)
            {
                altM = previous.Z;
                baseAccel = new Vec3(0.0, 0.0, -Isa.Gravity);
            }
            else
            {
                baseAccel = frame.Acceleration(previous, projectile.Velocity, out altM);
            }

            if (projectile.DragFactorM2PerKg > 0.0)
            {
                Vec3 vRel = projectile.Velocity - windWorld;
                double speedRel = vRel.Length;
                if (speedRel > 0.1)
                {
                    double rho = Isa.Density(altM);
                    baseAccel -= vRel * (0.5 * rho * projectile.DragFactorM2PerKg * speedRel);
                }
            }

            projectile.Velocity += baseAccel * dt;
            projectile.Position += projectile.Velocity * dt;

            if (frame is null)
            {
                if (groundBounds is null
                    || projectile.Position.Z <= groundBounds.UpperBoundHeightAt(projectile.Position.X, projectile.Position.Y))
                {
                    double groundZ = ground.HeightAt(projectile.Position.X, projectile.Position.Y);
                    if (projectile.Position.Z <= groundZ)
                    {
                        Vec3 surfacePos = InterpolateGroundImpact(previous, projectile.Position, groundZ);
                        RecordImpact(surfacePos, projectile.Velocity, projectile, ProjectileImpactKind.Ground);
                        RetireProjectile(i, projectile);
                        continue;
                    }
                }
            }
            else if (frame.TryGroundContact(projectile.Position, out Vec3 contact))
            {
                RecordImpact(contact, projectile.Velocity, projectile, ProjectileImpactKind.Ground);
                RetireProjectile(i, projectile);
                continue;
            }

            if (!hasAliveTargets)
            {
                continue;
            }

            double pMinX = DeterministicMath.Min(previous.X, projectile.Position.X);
            double pMaxX = DeterministicMath.Max(previous.X, projectile.Position.X);
            if (pMaxX < tMinX || pMinX > tMaxX) continue;
            double pMinY = DeterministicMath.Min(previous.Y, projectile.Position.Y);
            double pMaxY = DeterministicMath.Max(previous.Y, projectile.Position.Y);
            if (pMaxY < tMinY || pMinY > tMaxY) continue;
            double pMinZ = DeterministicMath.Min(previous.Z, projectile.Position.Z);
            double pMaxZ = DeterministicMath.Max(previous.Z, projectile.Position.Z);
            if (pMaxZ < tMinZ || pMinZ > tMaxZ) continue;

            bool hit = false;
            for (int t = 0; t < _targets.Count; t++)
            {
                DamageTarget target = _targets[t];
                if (!target.Alive)
                {
                    continue;
                }

                if (target.AirframeDamage is { } airframe && target.HitboxLayout is { } layout)
                {
                    double broadRadius = layout.BoundingRadiusM;
                    Vec3 tp = target.Position;
                    if (pMaxX < tp.X - broadRadius || pMinX > tp.X + broadRadius
                        || pMaxY < tp.Y - broadRadius || pMinY > tp.Y + broadRadius
                        || pMaxZ < tp.Z - broadRadius || pMinZ > tp.Z + broadRadius)
                    {
                        continue;
                    }

                    double broadDist = DistanceSquaredToSegment(
                        previous, projectile.Position, tp, out _);
                    if (broadDist > broadRadius * broadRadius)
                    {
                        continue;
                    }

                    if (!BallisticHitResolver.ResolveProjectileHit(
                        previous, projectile.Position, projectile,
                        target.Position, target.Orientation, layout, airframe,
                        ref _random, out Vec3 impactWorld, target.Stores))
                    {
                        continue;
                    }

                    Vec3 localHit = target.Orientation.InverseRotate(impactWorld - target.Position);
                    bool hitExplosive = projectile.ExplosiveMassKg > 0.0
                        || projectile.Kind is AmmunitionKind.HighExplosive
                            or AmmunitionKind.HighExplosiveIncendiary
                            or AmmunitionKind.Minengeschoss;
                    target.RecordHitPointBody(localHit, projectile.CaliberMm, hitExplosive);
                    target.Health = airframe.IsDestroyed
                        ? 0.0
                        : target.MaxHealth * airframe.DerivedHealthFraction();
                    SyncTargetAggregatesFromAirframe(target, airframe);
                    RecordImpact(impactWorld, projectile.Velocity, projectile, ProjectileImpactKind.Target);
                    hit = true;
                    break;
                }

                double radius = target.Radius;
                Vec3 sTp = target.Position;
                if (pMaxX < sTp.X - radius || pMinX > sTp.X + radius
                    || pMaxY < sTp.Y - radius || pMinY > sTp.Y + radius
                    || pMaxZ < sTp.Z - radius || pMinZ > sTp.Z + radius)
                {
                    continue;
                }

                double distance = DistanceSquaredToSegment(
                    previous, projectile.Position, sTp, out Vec3 hitPoint);
                if (distance <= radius * radius)
                {
                    target.Health -= projectile.Damage;
                    Vec3 impact = FirstSphereEntry(
                        previous, projectile.Position, target.Position, radius);
                    ApplyZoneDamage(target, impact, projectile.Damage);
                    if (target.Health < 0.0)
                    {
                        target.Health = 0.0;
                    }

                    RecordImpact(impact, projectile.Velocity, projectile, ProjectileImpactKind.Target);
                    hit = true;
                    break;
                }
            }

            if (hit)
            {
                RetireProjectile(i, projectile);
            }
        }
    }

    private void RetireProjectile(int index, Projectile projectile)
    {
        _projectiles.RemoveAt(index);
        _projectilePool.Push(projectile);
    }

    private void Spawn(int slotIndex, Slot slot, Quat orientation, Vec3 position, Vec3 velocity, ICombatFrame? frame)
    {
        WeaponDefinition weapon = slot.Definition;
        int roundIndex = slot.FiredCount++;
        Vec3 muzzle = position + orientation.Rotate(weapon.MuzzleOffsetBody);
        double spread = weapon.DispersionRad;
        Vec3 aim = slot.AimDirectionBody;
        // DispersionRad is consistent ±1 sigma half-angle matching GunnerSystem.ApplyNoise.
        Vec3 direction = new Vec3(
            aim.X,
            aim.Y + (_random.NextDouble() * 2.0 - 1.0) * spread,
            aim.Z + (_random.NextDouble() * 2.0 - 1.0) * spread);
        Vec3 bodyDirection = direction.NormalizedOrZero();
        Vec3 worldDirection = orientation.Rotate(bodyDirection);

        Vec3 launchVelocity = velocity + worldDirection * weapon.MuzzleVelocityMs;

        // Stagger belt phase across multi-gun batteries (slotIndex offset) so wing batteries
        // emit continuous, overlapping tracer streams instead of synchronized 180 m-gapped clumps (Spec 0132).
        AmmunitionDefinition? round = slot.Belt is { Rounds.Length: > 0 } belt
            ? belt.Rounds[(roundIndex + slotIndex) % belt.Rounds.Length]
            : null;

        Projectile proj = _projectilePool.Count > 0 ? _projectilePool.Pop() : new Projectile();
        proj.Position = frame?.ToWorldPoint(muzzle) ?? muzzle;
        proj.Velocity = frame?.ToWorldVector(launchVelocity) ?? launchVelocity;
        proj.Age = 0.0;
        proj.SlotIndex = slotIndex;
        proj.RoundIndex = roundIndex;
        proj.Alive = true;
        proj.MuzzleSpeedMs = weapon.MuzzleVelocityMs;

        if (round is not null)
        {
            proj.Damage = weapon.Damage * round.DamageScale;
            proj.DragFactorM2PerKg = weapon.DragFactorM2PerKg > 0.0
                ? weapon.DragFactorM2PerKg
                : round.DragFactorM2PerKg;
            proj.CaliberMm = round.CaliberMm;
            proj.Kind = round.Kind;
            proj.PenetrationMmRha = round.PenetrationMmRha;
            proj.ExplosiveMassKg = round.ExplosiveMassKg;
            proj.BlastRadiusM = round.BlastRadiusM;
            proj.Incendiary = round.Incendiary;
            proj.TracerColor = round.TracerColor;
            proj.TracerIgnitionDelaySeconds = round.TracerIgnitionDelaySeconds;
            proj.TracerBurnSeconds = round.TracerBurnSeconds;
            proj.SelfDestructSeconds = round.SelfDestructSeconds;
        }
        else
        {
            proj.Damage = weapon.Damage;
            proj.DragFactorM2PerKg = weapon.DragFactorM2PerKg;
            proj.CaliberMm = slot.CaliberMm;
            proj.Kind = slot.Explosive ? AmmunitionKind.HighExplosive : AmmunitionKind.Ball;
            proj.PenetrationMmRha = slot.CaliberMm >= 20.0 ? 15.0 : (slot.CaliberMm >= 12.7 ? 18.0 : 8.0);
            proj.ExplosiveMassKg = slot.Explosive ? (slot.CaliberMm >= 30.0 ? 0.075 : 0.012) : 0.0;
            proj.BlastRadiusM = slot.Explosive ? (slot.CaliberMm >= 30.0 ? 2.2 : 1.0) : 0.0;
            proj.Incendiary = slot.Explosive;
            proj.TracerColor = TracerColorKind.None;
            proj.TracerIgnitionDelaySeconds = 0.0;
            proj.TracerBurnSeconds = 0.0;
            proj.SelfDestructSeconds = 0.0;
        }

        _projectiles.Add(proj);

        // Recoil: the airframe feels the opposite momentum, applied at the muzzle offset
        // (so an off-centre gun also yaws/rolls the aircraft). Body frame, N·s. The
        // propellant gases add momentum as they leave the muzzle, so the impulse is scaled
        // by RecoilGasFactor (1.0 = projectile only; spec 0012 data pass).
        if (weapon.ProjectileMassKg > 0.0)
        {
            Vec3 linear = bodyDirection
                * (-weapon.RecoilGasFactor * weapon.ProjectileMassKg * weapon.MuzzleVelocityMs);
            Vec3 angular = Vec3.Cross(weapon.MuzzleOffsetBody, linear);
            _recoil = new RecoilImpulse(
                _recoil.LinearBody + linear,
                _recoil.AngularBody + angular);
        }
    }

    private static Vec3 FirstSphereEntry(
        Vec3 a, Vec3 b, Vec3 center, double radius)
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

    internal static void SyncTargetAggregatesFromAirframe(
        DamageTarget target, AirframeDamageState airframe)
    {
        double maxEng = 0.0;
        for (int e = 0; e < airframe.EngineCount; e++)
        {
            double dmg = DeterministicMath.Clamp(
                DeterministicMath.Max(
                    1.0 - airframe.GetIntegrity((AirframePartId)((int)AirframePartId.Engine0 + e)),
                    DeterministicMath.Max(1.0 - airframe.EngineCoolantLevel(e), 1.0 - airframe.EngineOilLevel(e)) * 0.65),
                0.0, 1.0);
            if (e < target.EngineDamageByEngine.Length)
            {
                target.EngineDamageByEngine[e] = dmg;
            }
            if (dmg > maxEng)
            {
                maxEng = dmg;
            }
        }
        target.EngineDamage = maxEng;

        double ctrl = 0.0;
        ctrl = DeterministicMath.Max(ctrl, 1.0 - airframe.GetIntegrity(AirframePartId.AileronL));
        ctrl = DeterministicMath.Max(ctrl, 1.0 - airframe.GetIntegrity(AirframePartId.AileronR));
        ctrl = DeterministicMath.Max(ctrl, 1.0 - airframe.GetIntegrity(AirframePartId.ElevatorL));
        ctrl = DeterministicMath.Max(ctrl, 1.0 - airframe.GetIntegrity(AirframePartId.ElevatorR));
        ctrl = DeterministicMath.Max(ctrl, 1.0 - airframe.GetIntegrity(AirframePartId.Rudder));
        target.ControlDamage = DeterministicMath.Clamp(ctrl, 0.0, 1.0);

        target.FuelDamage = DeterministicMath.Clamp(
            DeterministicMath.Max(
                1.0 - airframe.GetIntegrity(AirframePartId.FuelTankMain),
                airframe.MaxFireIntensity()),
            0.0, 1.0);
    }

    internal static void ApplyZoneDamage(
        DamageTarget target, Vec3 hitPoint, double damage)
    {
        if (target.Static)
        {
            return;
        }

        // Body axes: +X forward (nose), +Y right (wings), +Z down.
        Vec3 local = target.Orientation.InverseRotate(hitPoint - target.Position);
        target.RecordHitPointBody(local);
        double amount = damage / 600.0;

        // A multi-engine target uses the nearest nacelle within the engine radius;
        // everything else falls through to the legacy zone rules below.
        if (target.EnginePositionsBody.Length > 0)
        {
            int nearest = NearestEngine(target.EnginePositionsBody, local);
            if ((target.EnginePositionsBody[nearest] - local).LengthSquared
                <= EngineHitRadiusM * EngineHitRadiusM)
            {
                target.EngineDamage = DeterministicMath.Clamp(
                    target.EngineDamage + amount, 0.0, 1.0);
                target.EngineDamageByEngine[nearest] = DeterministicMath.Clamp(
                    target.EngineDamageByEngine[nearest] + amount, 0.0, 1.0);
                return;
            }
        }

        if (local.X > 1.2 && DeterministicMath.Abs(local.Y) < 3.0)
        {
            target.EngineDamage = DeterministicMath.Clamp(
                target.EngineDamage + amount, 0.0, 1.0);
        }
        else if (DeterministicMath.Abs(local.Y) > 3.0)
        {
            target.ControlDamage = DeterministicMath.Clamp(
                target.ControlDamage + amount, 0.0, 1.0);
        }
        else if (local.X < -1.0 && DeterministicMath.Abs(local.Y) < 3.0)
        {
            target.FuelDamage = DeterministicMath.Clamp(
                target.FuelDamage + amount * 1.4, 0.0, 1.0);
        }
    }

    /// <summary>Index of the engine whose body-frame position is nearest the hit.</summary>
    private static int NearestEngine(Vec3[] positions, Vec3 local)
    {
        int best = 0;
        double bestDistance = (positions[0] - local).LengthSquared;
        for (int i = 1; i < positions.Length; i++)
        {
            double distance = (positions[i] - local).LengthSquared;
            if (distance < bestDistance)
            {
                bestDistance = distance;
                best = i;
            }
        }

        return best;
    }

    private void RecordImpact(Vec3 position, Vec3 velocity, Projectile projectile, ProjectileImpactKind kind)
    {
        bool explosive = projectile.ExplosiveMassKg > 0.0;
        bool incendiary = projectile.Incendiary || projectile.Kind == AmmunitionKind.Incendiary;
        _impacts[(int)(_impactTotal % MaxImpactEvents)] = new ProjectileImpactEvent(
            position,
            velocity,
            projectile.CaliberMm,
            explosive,
            kind,
            projectile.Kind,
            incendiary,
            projectile.ExplosiveMassKg,
            projectile.BlastRadiusM);
        _impactTotal++;
        if (_impactCount < MaxImpactEvents)
        {
            _impactCount++;
        }
    }

    private static Vec3 InterpolateGroundImpact(Vec3 previous, Vec3 current, double groundZ)
    {
        double dz = previous.Z - current.Z;
        if (dz > 1e-9 && previous.Z >= groundZ)
        {
            double t = DeterministicMath.Clamp((previous.Z - groundZ) / dz, 0.0, 1.0);
            return new Vec3(
                previous.X + (current.X - previous.X) * t,
                previous.Y + (current.Y - previous.Y) * t,
                groundZ);
        }

        return new Vec3(current.X, current.Y, groundZ);
    }

    internal static double ComputeBeltMeanDrag(BeltDefinition? belt)
    {
        if (belt is not { Rounds.Length: > 0 })
        {
            return 0.0;
        }

        double sum = 0.0;
        for (int i = 0; i < belt.Rounds.Length; i++)
        {
            sum += belt.Rounds[i].DragFactorM2PerKg;
        }

        return sum / belt.Rounds.Length;
    }

    /// <summary>
    /// Solves the harmonized body-frame launch direction so a projectile with
    /// <paramref name="muzzleVelocityMs"/> and <paramref name="dragFactorM2PerKg"/> crosses
    /// the sight datum (<c>z_drop = 0</c>) at <paramref name="convergenceDistanceM"/> under
    /// ISA sea-level density. Executed once per gun slot at construction (0 B in <see cref="Step"/>).
    /// </summary>
    internal static Vec3 SolveHarmonizedAimBody(
        double convergenceDistanceM, double aimY, double muzzleVelocityMs, double dragFactorM2PerKg)
    {
        double v0 = DeterministicMath.Max(muzzleVelocityMs, 50.0);
        double tVacuum = convergenceDistanceM / v0;
        // Body +Z is down; negative Z aims slightly up to compensate ballistic drop.
        double aimZ = -0.5 * Isa.Gravity * tVacuum * tVacuum;
        if (dragFactorM2PerKg <= 0.0)
        {
            return new Vec3(convergenceDistanceM, aimY, aimZ).NormalizedOrZero();
        }

        const double dt = 1.0 / 240.0;
        double rho = Isa.Sample(0.0).DensityKgM3;
        for (int iter = 0; iter < 5; iter++)
        {
            Vec3 dir = new Vec3(convergenceDistanceM, aimY, aimZ).NormalizedOrZero();
            double px = 0.0;
            double pz = 0.0;
            double vx = dir.X * v0;
            double vy = dir.Y * v0;
            double vz = dir.Z * v0;

            bool reached = false;
            for (int step = 0; step < 1200; step++)
            {
                double speed = DeterministicMath.Sqrt(vx * vx + vy * vy + vz * vz);
                if (speed > 0.1)
                {
                    double drag = 0.5 * rho * dragFactorM2PerKg * speed;
                    vx -= vx * drag * dt;
                    vy -= vy * drag * dt;
                    vz -= vz * drag * dt;
                }

                vz += Isa.Gravity * dt;
                double prevX = px;
                double prevZ = pz;
                px += vx * dt;
                pz += vz * dt;
                if (px >= convergenceDistanceM)
                {
                    double dx = px - prevX;
                    double frac = dx > 1e-9
                        ? DeterministicMath.Clamp((convergenceDistanceM - prevX) / dx, 0.0, 1.0)
                        : 1.0;
                    double zAtConv = prevZ + (pz - prevZ) * frac;
                    aimZ -= zAtConv;
                    reached = true;
                    if (DeterministicMath.Abs(zAtConv) < 1e-4)
                    {
                        return new Vec3(convergenceDistanceM, aimY, aimZ).NormalizedOrZero();
                    }
                    break;
                }
            }

            if (!reached)
            {
                break;
            }
        }

        return new Vec3(convergenceDistanceM, aimY, aimZ).NormalizedOrZero();
    }

    internal static double InferCaliberMm(WeaponDefinition weapon)
    {
        double massKg = weapon.ProjectileMassKg;
        if (massKg > 0.0)
        {
            if (massKg >= 0.250)
            {
                return 30.0;
            }

            if (massKg >= 0.080)
            {
                return 20.0;
            }

            if (massKg >= 0.025)
            {
                return 12.7;
            }

            return 7.7;
        }

        if (weapon.Damage >= 18.0)
        {
            return 30.0;
        }

        if (weapon.Damage >= 8.0)
        {
            return 20.0;
        }

        if (weapon.Damage >= 3.0)
        {
            return 12.7;
        }

        return 7.7;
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
}

/// <summary>
/// Recoil impulse from the shots fired in one step, in body coordinates: the linear
/// impulse (N·s) and the angular impulse (N·m·s) about the CoG (spec 0012 step 4).
/// </summary>
public readonly record struct RecoilImpulse(Vec3 LinearBody, Vec3 AngularBody);

/// <summary>Observational classification of what a ballistic projectile struck.</summary>
public enum ProjectileImpactKind : byte
{
    Ground = 0,
    Target = 1,
    Airburst = 2,
}

/// <summary>
/// Immutable observational record of a projectile impact on terrain, a damageable target,
/// or a mid-air Zerleger self-destruct. Stored in fixed-size ring buffers on
/// <see cref="WeaponSystem"/> and <see cref="GunnerSystem"/> for presentation FX only;
/// never affects projectile flight, hit resolution, or damage.
/// </summary>
public readonly record struct ProjectileImpactEvent(
    Vec3 Position,
    Vec3 Velocity,
    double CaliberMm,
    bool Explosive,
    ProjectileImpactKind Kind,
    AmmunitionKind RoundKind = AmmunitionKind.Ball,
    bool Incendiary = false,
    double ExplosiveMassKg = 0.0,
    double BlastRadiusM = 0.0);
