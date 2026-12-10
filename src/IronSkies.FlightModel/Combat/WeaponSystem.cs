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

    private sealed class Slot
    {
        public required WeaponDefinition Definition { get; init; }
        public required double CaliberMm { get; init; }
        public required bool Explosive { get; init; }
        public int Ammo;
        public double Cooldown;
        public int FiredCount;
    }

    private readonly List<Slot> _slots = new();
    private readonly List<Projectile> _projectiles = new();
    private readonly List<DamageTarget> _targets = new();
    private readonly ProjectileImpactEvent[] _impacts = new ProjectileImpactEvent[MaxImpactEvents];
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

    public WeaponSystem(AircraftDefinition definition, ulong randomSeed)
    {
        _initialSeed = randomSeed;
        foreach (WeaponDefinition weapon in definition.Weapons)
        {
            weapon.Validate(definition.Id, _slots.Count);
            double caliberMm = InferCaliberMm(weapon);
            _slots.Add(new Slot
            {
                Definition = weapon,
                CaliberMm = caliberMm,
                Explosive = caliberMm >= 20.0,
                Ammo = weapon.Ammo,
            });
        }

        _random = new DeterministicRandom(randomSeed);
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
        _projectiles.Clear();
        _recoil = default;
        _impactCount = 0;
        _impactTotal = 0;
        Array.Clear(_impacts);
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

    public void Step(
        bool fire, Quat orientation, Vec3 position, Vec3 velocity,
        IGroundSurface ground, double dt, ICombatFrame? frame = null)
    {
        _recoil = default;
        for (int s = 0; s < _slots.Count; s++)
        {
            Slot slot = _slots[s];
            slot.Cooldown -= dt;
            if (!fire || slot.Ammo <= 0 || slot.Cooldown > 0.0)
            {
                continue;
            }

            Spawn(s, slot, orientation, position, velocity, frame);
            slot.Ammo--;
            slot.Cooldown += 60.0 / slot.Definition.RoundsPerMinute;
        }

        for (int i = _projectiles.Count - 1; i >= 0; i--)
        {
            Projectile projectile = _projectiles[i];
            projectile.Age += dt;
            if (projectile.Age > ProjectileLifetimeSeconds)
            {
                _projectiles.RemoveAt(i);
                continue;
            }

            Vec3 previous = projectile.Position;
            projectile.Velocity = frame is null ? new Vec3(
                projectile.Velocity.X,
                projectile.Velocity.Y,
                projectile.Velocity.Z - Isa.Gravity * dt)
                : projectile.Velocity + frame.Acceleration(previous, projectile.Velocity, out _) * dt;
            projectile.Position += projectile.Velocity * dt;

            if (frame is null)
            {
                double groundZ = ground.HeightAt(projectile.Position.X, projectile.Position.Y);
                if (projectile.Position.Z <= groundZ)
                {
                    Vec3 surfacePos = InterpolateGroundImpact(previous, projectile.Position, groundZ);
                    RecordImpact(surfacePos, projectile.Velocity, projectile.SlotIndex, ProjectileImpactKind.Ground);
                    _projectiles.RemoveAt(i);
                    continue;
                }
            }
            else if (frame.TryGroundContact(projectile.Position, out Vec3 contact))
            {
                RecordImpact(contact, projectile.Velocity, projectile.SlotIndex, ProjectileImpactKind.Ground);
                _projectiles.RemoveAt(i);
                continue;
            }

            bool hit = false;
            foreach (DamageTarget target in _targets)
            {
                if (!target.Alive)
                {
                    continue;
                }

                double radius = target.Radius;
                double distance = DistanceSquaredToSegment(
                    previous, projectile.Position, target.Position, out Vec3 hitPoint);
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

                    RecordImpact(impact, projectile.Velocity, projectile.SlotIndex, ProjectileImpactKind.Target);
                    hit = true;
                    break;
                }
            }

            if (hit)
            {
                _projectiles.RemoveAt(i);
            }
        }
    }

    private void Spawn(int slotIndex, Slot slot, Quat orientation, Vec3 position, Vec3 velocity, ICombatFrame? frame)
    {
        WeaponDefinition weapon = slot.Definition;
        int roundIndex = slot.FiredCount++;
        Vec3 muzzle = position + orientation.Rotate(weapon.MuzzleOffsetBody);
        double spread = weapon.DispersionRad;
        Vec3 direction = new Vec3(
            1.0,
            (_random.NextDouble() - 0.5) * spread,
            (_random.NextDouble() - 0.5) * spread);
        Vec3 bodyDirection = direction.NormalizedOrZero();
        Vec3 worldDirection = orientation.Rotate(bodyDirection);

        Vec3 launchVelocity = velocity + worldDirection * weapon.MuzzleVelocityMs;
        _projectiles.Add(new Projectile
        {
            Position = frame?.ToWorldPoint(muzzle) ?? muzzle,
            Velocity = frame?.ToWorldVector(launchVelocity) ?? launchVelocity,
            Damage = weapon.Damage,
            SlotIndex = slotIndex,
            RoundIndex = roundIndex,
        });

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

        if (local.X > 1.2 && System.Math.Abs(local.Y) < 3.0)
        {
            target.EngineDamage = DeterministicMath.Clamp(
                target.EngineDamage + amount, 0.0, 1.0);
        }
        else if (System.Math.Abs(local.Y) > 3.0)
        {
            target.ControlDamage = DeterministicMath.Clamp(
                target.ControlDamage + amount, 0.0, 1.0);
        }
        else if (local.X < -1.0 && System.Math.Abs(local.Y) < 3.0)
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

    private void RecordImpact(Vec3 position, Vec3 velocity, int slotIndex, ProjectileImpactKind kind)
    {
        double caliberMm = 7.7;
        bool explosive = false;
        if ((uint)slotIndex < (uint)_slots.Count)
        {
            Slot slot = _slots[slotIndex];
            caliberMm = slot.CaliberMm;
            explosive = slot.Explosive;
        }

        _impacts[(int)(_impactTotal % MaxImpactEvents)] = new ProjectileImpactEvent(
            position, velocity, caliberMm, explosive, kind);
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

    private static double InferCaliberMm(WeaponDefinition weapon)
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
}

/// <summary>
/// Immutable observational record of a projectile impact on terrain or a damageable target.
/// Stored in a fixed-size ring buffer on <see cref="WeaponSystem"/> for presentation FX only;
/// never affects projectile flight, hit resolution, or damage.
/// </summary>
public readonly record struct ProjectileImpactEvent(
    Vec3 Position,
    Vec3 Velocity,
    double CaliberMm,
    bool Explosive,
    ProjectileImpactKind Kind);
