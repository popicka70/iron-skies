using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Aircraft;

/// <summary>
/// Progressive battle damage. Component damage can come from hit zones (engine, wings,
/// fuel tanks) and is combined with the damage implied by the remaining structural
/// health, so a wrecked airframe is always badly degraded even without zone hits.
/// </summary>
public sealed class DamageModel
{
    private double _engine;
    private double _control;
    private double _fuel;
    private double _fire;
    private double[] _enginePerUnit = Array.Empty<double>();
    private double[] _engineDamagePerUnit = Array.Empty<double>();

    public double StructuralFraction { get; private set; } = 1.0;

    /// <summary>Combined component damage, 0 (healthy) … 1 (destroyed).</summary>
    public double EngineDamage { get; private set; }
    public double ControlDamage { get; private set; }
    public double FuelDamage { get; private set; }

    /// <summary>Number of per-engine damage values (0 = legacy single aggregate).</summary>
    public int EngineUnitCount => _enginePerUnit.Length;

    /// <summary>Per-engine zone damage after structural blending, 0 … 1.</summary>
    public double EngineDamageAt(int index) =>
        _engineDamagePerUnit.Length == 0
            ? EngineDamage
            : _engineDamagePerUnit[System.Math.Clamp(index, 0, _engineDamagePerUnit.Length - 1)];

    /// <summary>Engine power multiplier, 1 (healthy) … 0.2.</summary>
    public double EnginePowerScale { get; private set; } = 1.0;

    /// <summary>Elevator/aileron/rudder authority multiplier, 1 … 0.3.</summary>
    public double ControlScale { get; private set; } = 1.0;

    /// <summary>Fuel lost through damaged tanks and fire, kg/s.</summary>
    public double FuelLeakKgPerSecond { get; private set; }

    /// <summary>0 (clean) … 1 (heavy smoke), for effects.</summary>
    public double Smoke { get; private set; }

    /// <summary>0 (no fire) … 1 (raging). Grows from fuel/engine damage and can be
    /// suppressed with the extinguisher.</summary>
    public double Fire => _fire;

    /// <summary>Structural damage per second while burning.</summary>
    public double StructuralBurnPerSecond => _fire * 12.0;

    /// <summary>Stuck-surface roll bias, radians-ish of aileron command.</summary>
    public double RollBias { get; private set; }

    public bool EngineSeized => EngineDamage >= 0.98;

    // Progressive control-surface failures. They are deterministic functions of the
    // synced control damage, so no extra network state is needed.
    public bool TrimJammed => ControlDamage >= 0.40;
    public bool RudderJammed => ControlDamage >= 0.55;
    public bool AileronJammed => ControlDamage >= 0.70;
    public bool ElevatorJammed => ControlDamage >= 0.85;

    /// <summary>Applies the authoritative zone damage (0…1 per component).</summary>
    public void SetComponents(double engine, double control, double fuel)
    {
        _engine = DeterministicMath.Clamp(engine, 0.0, 1.0);
        _control = DeterministicMath.Clamp(control, 0.0, 1.0);
        _fuel = DeterministicMath.Clamp(fuel, 0.0, 1.0);
    }

    /// <summary>
    /// Applies authoritative per-engine zone damage. An empty array restores the
    /// legacy single-engine aggregate so the pre-S1 behaviour is unchanged.
    /// </summary>
    public void SetEngineComponents(double[] damage)
    {
        if (damage.Length == 0)
        {
            _enginePerUnit = Array.Empty<double>();
            _engineDamagePerUnit = Array.Empty<double>();
            return;
        }

        if (_enginePerUnit.Length != damage.Length)
        {
            _enginePerUnit = new double[damage.Length];
            _engineDamagePerUnit = new double[damage.Length];
        }

        for (int i = 0; i < damage.Length; i++)
        {
            _enginePerUnit[i] = DeterministicMath.Clamp(damage[i], 0.0, 1.0);
        }
    }

    /// <summary>Power multiplier for engine <paramref name="index"/> (legacy aggregate when unset).</summary>
    public double EnginePowerScaleFor(int index) =>
        _enginePerUnit.Length == 0
            ? EnginePowerScale
            : DeterministicMath.Clamp(
                1.0 - EngineDamageAt(index) * 0.8 - Fire * 0.2, 0.20, 1.0);

    public bool EngineSeizedFor(int index) => EngineDamageAt(index) >= 0.98;

    /// <summary>
    /// Re-derives the component damage from the structural health.
    /// <paramref name="groundContactLoss"/> is the part of the lost health that came from
    /// survivable ground contact (gear overload or collapse, keel/wingtip scrape, prop strike):
    /// it still counts toward <see cref="StructuralFraction"/> and smoke, but not toward the
    /// engine/fuel/control blend, so a hard landing or a gear collapse cannot by itself ignite
    /// the fuel and burn an otherwise intact airframe (spec 0027 landing physics). Combat hits,
    /// canopy strikes and fatal crashes are not contact loss and blend as before; the default
    /// 0 keeps the legacy behaviour bit-identical.
    /// </summary>
    public void Update(double health, double maxHealth, double groundContactLoss = 0.0)
    {
        double fraction = maxHealth > 0.0
            ? DeterministicMath.Clamp(health / maxHealth, 0.0, 1.0)
            : 0.0;
        StructuralFraction = fraction;
        double systemsFraction = groundContactLoss > 0.0 && maxHealth > 0.0
            ? DeterministicMath.Clamp((health + groundContactLoss) / maxHealth, 0.0, 1.0)
            : fraction;
        double structural = 1.0 - systemsFraction;
        double structuralVisual = 1.0 - fraction;

        EngineDamage = DeterministicMath.Clamp(
            System.Math.Max(_engine, structural * 0.9), 0.0, 1.0);

        for (int i = 0; i < _enginePerUnit.Length; i++)
        {
            _engineDamagePerUnit[i] = DeterministicMath.Clamp(
                System.Math.Max(_enginePerUnit[i], structural * 0.9), 0.0, 1.0);
            if (_engineDamagePerUnit[i] > EngineDamage)
            {
                EngineDamage = _engineDamagePerUnit[i];
            }
        }

        ControlDamage = DeterministicMath.Clamp(
            System.Math.Max(_control, structural * 0.8), 0.0, 1.0);
        FuelDamage = DeterministicMath.Clamp(
            System.Math.Max(_fuel, structural > 0.30 ? (structural - 0.30) * 1.2 : 0.0),
            0.0, 1.0);

        EnginePowerScale = DeterministicMath.Clamp(
            1.0 - EngineDamage * 0.8 - Fire * 0.2, 0.20, 1.0);
        ControlScale = DeterministicMath.Clamp(1.0 - ControlDamage * 0.7, 0.30, 1.0);
        RollBias = ControlDamage > 0.35 ? (ControlDamage - 0.35) * 0.25 : 0.0;
        FuelLeakKgPerSecond = DeterministicMath.Clamp(
            FuelDamage * 4.0 + Fire * 3.0, 0.0, 6.0);
        Smoke = DeterministicMath.Clamp(
            System.Math.Max(System.Math.Max(EngineDamage * 1.1, structuralVisual * 0.8), Fire),
            0.0, 1.0);
    }

    /// <summary>Advances the fire state. Fire grows toward the component-damage target
    /// and is suppressed while the extinguisher is held; without suppression it slowly
    /// burns out once the ignition source is gone.</summary>
    public void Tick(double dt, bool extinguish)
    {
        if (dt <= 0.0)
        {
            return;
        }

        double target = ComputeFire(EngineDamage, FuelDamage);
        if (_fire < target)
        {
            _fire = DeterministicMath.Clamp(_fire + dt * 0.55, 0.0, target);
        }

        if (extinguish)
        {
            _fire = DeterministicMath.Clamp(_fire - dt * 1.0, 0.0, 1.0);
        }
        else if (target <= 0.05)
        {
            _fire = DeterministicMath.Clamp(_fire - dt * 0.25, 0.0, 1.0);
        }
    }

    public void SetFire(double fire)
    {
        _fire = DeterministicMath.Clamp(fire, 0.0, 1.0);
    }

    /// <summary>Overrides the reported leak rate (used by the 32-part damage adapter).</summary>
    public void SetFuelLeakKgPerSecond(double leakKgPerSecond)
    {
        FuelLeakKgPerSecond = DeterministicMath.Clamp(leakKgPerSecond, 0.0, 8.0);
    }

    /// <summary>Fire level from component damage; shared with remote aircraft rendering.</summary>
    public static double ComputeFire(double engineDamage, double fuelDamage)
    {
        double fromFuel = fuelDamage > 0.45 ? (fuelDamage - 0.45) / 0.55 : 0.0;
        double fromEngine = engineDamage > 0.85 ? (engineDamage - 0.85) / 0.15 : 0.0;
        return DeterministicMath.Clamp(System.Math.Max(fromFuel, fromEngine), 0.0, 1.0);
    }

    public void CaptureSnapshot(out DamageModelSnapshot snapshot)
    {
        snapshot = new DamageModelSnapshot
        {
            RawEngine = _engine,
            RawControl = _control,
            RawFuel = _fuel,
            Fire = _fire,
            StructuralFraction = StructuralFraction,
            EngineDamage = EngineDamage,
            ControlDamage = ControlDamage,
            FuelDamage = FuelDamage,
            EnginePowerScale = EnginePowerScale,
            ControlScale = ControlScale,
            FuelLeakKgPerSecond = FuelLeakKgPerSecond,
            Smoke = Smoke,
            RollBias = RollBias,
        };
    }

    public void RestoreSnapshot(in DamageModelSnapshot snapshot)
    {
        _engine = snapshot.RawEngine;
        _control = snapshot.RawControl;
        _fuel = snapshot.RawFuel;
        _fire = snapshot.Fire;
        StructuralFraction = snapshot.StructuralFraction;
        EngineDamage = snapshot.EngineDamage;
        ControlDamage = snapshot.ControlDamage;
        FuelDamage = snapshot.FuelDamage;
        EnginePowerScale = snapshot.EnginePowerScale;
        ControlScale = snapshot.ControlScale;
        FuelLeakKgPerSecond = snapshot.FuelLeakKgPerSecond;
        Smoke = snapshot.Smoke;
        RollBias = snapshot.RollBias;
    }
}

/// <summary>Zero-allocation snapshot of legacy <see cref="DamageModel"/> scalar damage &amp; fire state.</summary>
public struct DamageModelSnapshot
{
    public double RawEngine;
    public double RawControl;
    public double RawFuel;
    public double Fire;
    public double StructuralFraction;
    public double EngineDamage;
    public double ControlDamage;
    public double FuelDamage;
    public double EnginePowerScale;
    public double ControlScale;
    public double FuelLeakKgPerSecond;
    public double Smoke;
    public double RollBias;
}
