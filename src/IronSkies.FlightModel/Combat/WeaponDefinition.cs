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
    /// per gun type is set in a later data pass (e.g. MG 151/20 ≈ 0.10 kg, .50 M2
    /// ≈ 0.046 kg, MK 108 ≈ 0.33 kg, .303 ≈ 0.011 kg). The propellant-gas recoil — a
    /// further ~30–50 % of the shell momentum depending on the gun — is a separate
    /// factor to add with that data.
    /// </summary>
    public double ProjectileMassKg { get; init; }

    /// <summary>Muzzle position in body coordinates (origin at the CoG).</summary>
    public Vec3 MuzzleOffsetBody { get; init; } = new Vec3(1.4, 2.0, -0.05);

    public void Validate(string aircraftId, int index)
    {
        if (Ammo < 0 || RoundsPerMinute <= 0.0 || MuzzleVelocityMs <= 0.0 || Damage < 0.0)
        {
            throw new InvalidOperationException($"{aircraftId}: weapon {index} has invalid data.");
        }

        if (ProjectileMassKg < 0.0 || ProjectileMassKg > 5.0)
        {
            throw new InvalidOperationException(
                $"{aircraftId}: weapon {index} projectileMassKg must be 0…5.");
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
    public bool Alive = true;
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

    public void Reset()
    {
        Health = MaxHealth;
        EngineDamage = 0.0;
        ControlDamage = 0.0;
        FuelDamage = 0.0;
        for (int i = 0; i < EngineDamageByEngine.Length; i++)
        {
            EngineDamageByEngine[i] = 0.0;
        }
    }

    /// <summary>Static props are drawn by CombatVisual. Aircraft use their own visual.</summary>
    public bool Static { get; init; } = true;

    public bool Alive => Health > 0.0;
}
