using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Combat;

/// <summary>One gun installation on an aircraft.</summary>
public sealed class WeaponDefinition
{
    public required string Name { get; init; }
    public double MuzzleVelocityMs { get; init; } = 860.0;
    public double RoundsPerMinute { get; init; } = 600.0;
    public int Ammo { get; init; } = 120;
    public double Damage { get; init; } = 10.0;
    public double DispersionRad { get; init; } = 0.003;

    /// <summary>
    /// Projectile mass (kg) used for the recoil impulse the firing aircraft feels
    /// (momentum = mass · muzzle velocity). Default 0 disables recoil: the real mass
    /// per gun type is set in the spec 0012 data pass (e.g. MG 151/20 M-Geschoss
    /// ≈ 0.092 kg, MG 131 ≈ 0.036 kg, .50 M2 ≈ 0.046 kg, Hispano Mk II ≈ 0.130 kg).
    /// </summary>
    public double ProjectileMassKg { get; init; }

    /// <summary>
    /// Propellant-gas recoil factor: the total recoil impulse is
    /// <c>RecoilGasFactor · ProjectileMassKg · MuzzleVelocityMs</c>. 1.0 (default) is
    /// the projectile momentum alone (the pre-spec path); the propellant gases add
    /// momentum as they leave the muzzle, so the factor is &gt; 1. It is the ratio of
    /// the propellant-gas momentum to the projectile momentum plus one, estimated per
    /// cartridge as <c>1 + gasVelocityFactor · chargeMass / projectileMass</c> with the
    /// gas leaving at ~1.5× the muzzle velocity (spec 0012 data pass). Valid 1.0–2.0.
    /// </summary>
    public double RecoilGasFactor { get; init; } = 1.0;

    /// <summary>Muzzle position in body coordinates (origin at the CoG).</summary>
    public Vec3 MuzzleOffsetBody { get; init; } = new Vec3(1.4, 2.0, -0.05);

    /// <summary>True when the gun fires through the propeller disc via an interrupter gear or prop hub.</summary>
    public bool Synchronized { get; init; }

    /// <summary>Optional spent-case ejection chute position in body coordinates (m).</summary>
    public Vec3? ChuteOffsetBody { get; init; }

    /// <summary>
    /// Optional visual muzzle ports in body coordinates (m) when one combat weapon slot
    /// alternates visually across multiple physical airframe ports (e.g. Spitfire C-wing).
    /// </summary>
    public Vec3[]? VisualMuzzlesBody { get; init; }

    /// <summary>Optional ADR-0045 muzzle-flash mount archetype override (e.g. "A".."G").</summary>
    public string? MuzzleArchetype { get; init; }

    /// <summary>Optional ammunition belt id in <c>ammunition.json</c> (ADR-0019).</summary>
    public string? BeltId { get; init; }

    /// <summary>Calibrated quadratic aerodynamic drag factor <c>Cd * A / m</c> (m²/kg); 0 = vacuum legacy path.</summary>
    public double DragFactorM2PerKg { get; init; }

    /// <summary>Optional per-gun convergence range (m); 0 = inherit aircraft convergence or parallel bore-sight.</summary>
    public double ConvergenceDistanceM { get; init; }

    /// <summary>Primary or secondary trigger group (ADR-0019).</summary>
    public WeaponGroup Group { get; init; } = WeaponGroup.Primary;

    public void Validate(string aircraftId, int index)
    {
        if (Ammo < 0 || RoundsPerMinute <= 0.0 || MuzzleVelocityMs <= 0.0 || Damage < 0.0)
        {
            throw new InvalidOperationException($"{aircraftId}: weapon {index} has invalid data.");
        }

        if (!MuzzleOffsetBody.IsFinite)
        {
            throw new InvalidOperationException($"{aircraftId}: weapon {index} muzzle offset must be finite.");
        }

        if (ChuteOffsetBody is { } chute && !chute.IsFinite)
        {
            throw new InvalidOperationException($"{aircraftId}: weapon {index} chute offset must be finite.");
        }

        if (VisualMuzzlesBody is { } visualMuzzles)
        {
            for (int i = 0; i < visualMuzzles.Length; i++)
            {
                if (!visualMuzzles[i].IsFinite)
                {
                    throw new InvalidOperationException(
                        $"{aircraftId}: weapon {index} visualMuzzles[{i}] must be finite.");
                }
            }
        }

        if (ProjectileMassKg < 0.0 || ProjectileMassKg > 5.0)
        {
            throw new InvalidOperationException(
                $"{aircraftId}: weapon {index} projectileMassKg must be 0…5.");
        }

        if (RecoilGasFactor < 1.0 || RecoilGasFactor > 2.0)
        {
            throw new InvalidOperationException(
                $"{aircraftId}: weapon {index} recoilGasFactor must be 1.0…2.0.");
        }

        if (!double.IsFinite(DragFactorM2PerKg) || DragFactorM2PerKg < 0.0)
        {
            throw new InvalidOperationException(
                $"{aircraftId}: weapon {index} dragFactorM2PerKg must be >= 0.");
        }

        if (!double.IsFinite(ConvergenceDistanceM) || ConvergenceDistanceM < 0.0)
        {
            throw new InvalidOperationException(
                $"{aircraftId}: weapon {index} convergenceDistanceM must be >= 0.");
        }
    }
}

/// <summary>A shell in flight, in the theatre's local ENU frame.</summary>
public sealed class Projectile
{
    public Vec3 Position;
    public Vec3 Velocity;
    public double Age;
    public double Damage;
    public int SlotIndex;
    public int RoundIndex;
    public bool Alive = true;
    public double DragFactorM2PerKg;
    public double MuzzleSpeedMs;
    public double CaliberMm;
    public AmmunitionKind Kind;
    public double PenetrationMmRha;
    public double ExplosiveMassKg;
    public double BlastRadiusM;
    public bool Incendiary;
    public TracerColorKind TracerColor;
    public double TracerIgnitionDelaySeconds;
    public double TracerBurnSeconds;
    public double SelfDestructSeconds;
}

/// <summary>Static or moving damageable object; the M0 shooting range uses stationary targets.</summary>
public sealed class DamageTarget
{
    public Vec3 Position;

    /// <summary>
    /// Target velocity in the world frame (m/s). Default zero (static target, the pre-S2
    /// behaviour). The gunner lead solver (spec 0011 S2 goal 2) uses it to predict the
    /// intercept; the fixed-gun <see cref="WeaponSystem"/> ignores it, so existing
    /// behaviour is byte-identical.
    /// </summary>
    public Vec3 Velocity;

    /// <summary>Victim body orientation, used to classify hit zones.</summary>
    public Quat Orientation = Quat.Identity;

    /// <summary>
    /// Optional 32-part component damage state &amp; hitbox layout (ADR-0017 §2, ADR-0020).
    /// When both are non-null, <see cref="WeaponSystem"/> resolves hits via
    /// <see cref="BallisticHitResolver"/> instead of the legacy spherical hit zones.
    /// </summary>
    public AirframeDamageState? AirframeDamage { get; set; }
    public AirframeHitboxLayout? HitboxLayout { get; set; }

    /// <summary>Optional external store system so runtime-attached drop tanks expose real hitboxes (Spec 0158).</summary>
    public StoreSystem? Stores { get; set; }

    public double Radius = 4.0;
    public double MaxHealth = 100.0;
    public double Health = 100.0;

    /// <summary>Accumulated zone damage, 0 (healthy) … 1 (destroyed).</summary>
    public double EngineDamage;
    public double ControlDamage;
    public double FuelDamage;

    /// <summary>
    /// Optional per-engine damage mapping. Empty means the legacy single-engine
    /// zone rule (any hit in the forward fuselage damages "the engine").
    /// </summary>
    public Vec3[] EnginePositionsBody = Array.Empty<Vec3>();
    public double[] EngineDamageByEngine = Array.Empty<double>();

    /// <summary>Allocates the per-engine arrays once per target (setup, not step).</summary>
    public void ConfigureEngines(EngineDefinition[] engines)
    {
        EnginePositionsBody = new Vec3[engines.Length];
        EngineDamageByEngine = new double[engines.Length];
        for (int i = 0; i < engines.Length; i++)
        {
            EnginePositionsBody[i] = engines[i].PositionBody;
        }
    }

    public const int MaxRecordedHitPoints = 16;
    private readonly Vec3[] _hitPointsBody = new Vec3[MaxRecordedHitPoints];
    private readonly double[] _hitPointsCaliberMm = new double[MaxRecordedHitPoints];
    private readonly bool[] _hitPointsExplosive = new bool[MaxRecordedHitPoints];
    private int _hitPointCount;
    private int _hitPointTotal;

    /// <summary>Number of unique local-body hit points retained in the ring buffer (up to <see cref="MaxRecordedHitPoints"/>).</summary>
    public int HitPointCount => _hitPointCount;

    /// <summary>Total monotonic count of recorded local-body hit points (presentation only).</summary>
    public int HitPointTotal => _hitPointTotal;

    /// <summary>Recorded hit point in target body coordinates (+X forward, +Y right, +Z down).</summary>
    public Vec3 HitPointBody(int index) =>
        (uint)index < (uint)_hitPointCount ? _hitPointsBody[index] : Vec3.Zero;

    /// <summary>Recorded striking projectile caliber (mm) for ring-buffer entry <paramref name="index"/> (Spec 0186).</summary>
    public double HitPointCaliberMm(int index) =>
        (uint)index < (uint)_hitPointCount ? _hitPointsCaliberMm[index] : 12.7;

    /// <summary>Whether ring-buffer entry <paramref name="index"/> was an explosive shell hit (Spec 0186).</summary>
    public bool HitPointExplosive(int index) =>
        (uint)index < (uint)_hitPointCount && _hitPointsExplosive[index];

    /// <summary>Records one local-body impact point into the fixed ring buffer (allocation-free).</summary>
    public void RecordHitPointBody(Vec3 localBody) =>
        RecordHitPointBody(localBody, caliberMm: 12.7, isExplosive: false);

    /// <summary>Records one local-body impact point with projectile caliber &amp; explosive provenance (allocation-free).</summary>
    public void RecordHitPointBody(Vec3 localBody, double caliberMm, bool isExplosive)
    {
        int slot = _hitPointTotal % MaxRecordedHitPoints;
        _hitPointsBody[slot] = localBody;
        _hitPointsCaliberMm[slot] = double.IsFinite(caliberMm) && caliberMm > 0.0 ? caliberMm : 12.7;
        _hitPointsExplosive[slot] = isExplosive;
        _hitPointTotal++;
        if (_hitPointCount < MaxRecordedHitPoints)
        {
            _hitPointCount++;
        }
    }

    public void Reset()
    {
        Health = MaxHealth;
        EngineDamage = 0.0;
        ControlDamage = 0.0;
        FuelDamage = 0.0;
        _hitPointCount = 0;
        _hitPointTotal = 0;
        for (int i = 0; i < EngineDamageByEngine.Length; i++)
        {
            EngineDamageByEngine[i] = 0.0;
        }
        AirframeDamage?.Reset();
    }

    /// <summary>Static props are drawn by CombatVisual. Aircraft use their own visual.</summary>
    public bool Static { get; init; } = true;

    public bool Alive => Health > 0.0;
}
