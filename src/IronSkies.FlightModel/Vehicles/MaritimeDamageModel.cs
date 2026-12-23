using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Vehicles;

/// <summary>Five-zone maritime hitbox topology per ADR-0034.</summary>
public enum VesselHitZone : byte
{
    Bow = 0,
    Midships = 1,
    Stern = 2,
    Superstructure = 3,
    DeckArmament = 4,
}

/// <summary>Ordnance category driving maritime armor defeat and waterline breach calibration.</summary>
public enum VesselWeaponKind : byte
{
    MachineGun = 0,
    Cannon20mm = 1,
    HeavyCannon = 2,
    Rocket = 3,
    SkipBomb = 4,
    DirectBomb = 5,
    DepthCharge = 6,
}

/// <summary>Hazard detonation/ignition events emitted for ADR-0037 strategic hazard coupling.</summary>
public enum MaritimeHazardEventKind : byte
{
    None = 0,
    MagazineDetonation = 1,
    TankerBleve = 2,
    FuelIgnition = 3,
    OilSlickIgnited = 4,
}

/// <summary>Direct projectile, rocket, skip-bomb, or bomb hit payload.</summary>
public readonly record struct MaritimeProjectileHit(
    VesselHitZone Zone,
    VesselWeaponKind Weapon,
    double PenetrationMmRha,
    double DamagePoints,
    double ExplosiveKg,
    double DamageRadiusM,
    bool IsIncendiary = false,
    bool IsWaterline = false,
    double SideSign = 0.0);

/// <summary>Underwater or near-miss blast shockwave query in ENU metres.</summary>
public readonly record struct MaritimeBlastShock(
    Vec3 WorldPosition,
    double ExplosiveKg,
    double DamageRadiusM,
    ExplosiveFillerKind Filler,
    ImpactMediumKind Medium);

/// <summary>Zero-allocation hazard/secondary-blast event emitted into a fixed ring buffer.</summary>
public readonly record struct MaritimeHazardEvent(
    uint VesselId,
    MaritimeHazardEventKind Kind,
    VesselCargoHazardClass HazardClass,
    double EquivalentTntKg,
    double FuelMassKg,
    Vec3 Position,
    int CompartmentIndex,
    bool IsCatastrophic);

/// <summary>
/// Engine-free, zero-allocation compartmentalized damage, armour penetration, underwater
/// mining-shock, progressive flooding, sinking, oil slick, and hazard event model (ADR-0034).
/// Strictly uses <see cref="double"/> and <see cref="DeterministicMath"/>.
/// </summary>
public sealed class MaritimeDamageModel
{
    public const int MaxCompartments = MaritimeVesselCatalog.MaxCompartments;
    public const int MaxHazardEvents = 8;
    public const double MiningShockRadiusMultiplier = 1.5;

    private readonly MaritimeVesselSpec _spec;
    private readonly uint _vesselId;
    private readonly double[] _flood01 = new double[MaxCompartments];
    private readonly double[] _floodRatePerSec = new double[MaxCompartments];
    private readonly MaritimeHazardEvent[] _hazardRing = new MaritimeHazardEvent[MaxHazardEvents];

    private int _hazardWrite;
    private int _hazardCount;
    private int _hitSequence;
    private double _listTorqueAccum;
    private bool _catastrophicEmitted;
    private bool _oilIgnitedEmitted;
    private bool _hullBreakPendingEvent;

    public MaritimeDamageModel(MaritimeVesselSpec spec, uint vesselId)
    {
        _spec = spec ?? throw new ArgumentNullException(nameof(spec));
        _vesselId = vesselId;
        CompartmentCount = spec.CompartmentCount;
        HullIntegrity01 = 1.0;
        SuperstructureIntegrity01 = 1.0;
        DeckArmamentIntegrity01 = spec.DeckAaaMountIds.Length > 0 ? 1.0 : 0.0;
        PressureHullIntegrity01 = spec.IsSubmarine ? 1.0 : 0.0;
        RudderAuthority01 = 1.0;
        PropulsionAuthority01 = 1.0;
    }

    public int CompartmentCount { get; }
    public double HullIntegrity01 { get; private set; }
    public double SuperstructureIntegrity01 { get; private set; }
    public double DeckArmamentIntegrity01 { get; private set; }
    public double PressureHullIntegrity01 { get; private set; }
    public double AaaSuppressedTimerSec { get; private set; }
    public double FireIntensity01 { get; private set; }
    public double TotalFlood01 { get; private set; }
    public double ExtraDraftM { get; private set; }
    public double TrimPitchDeg { get; private set; }
    public double ListRollDeg { get; private set; }
    public double RudderAuthority01 { get; private set; }
    public double PropulsionAuthority01 { get; private set; }
    public double OilSlickRadiusM { get; private set; }
    public bool OilSlickActive { get; private set; }
    public bool OilSlickIgnited { get; private set; }
    public bool RisingOilAndBubblesActive { get; private set; }
    public bool CannotDive { get; private set; }
    public bool IsSinking { get; private set; }
    /// <summary>True once a heavy midships bomb, torpedo/mining shock, or magazine/BLEVE hit breaks the vessel's keel.</summary>
    public bool IsHullBroken { get; private set; }
    /// <summary>
    /// Non-catastrophic oily smoke emission intensity <c>[0, 1]</c>, active whenever
    /// <see cref="FireIntensity01"/> exceeds <c>0.15</c> (Spec 0088 Phase 4 Step 19).
    /// </summary>
    public double FireSmokeIntensity01 =>
        FireIntensity01 > 0.15 ? DeterministicMath.Clamp((FireIntensity01 - 0.15) / 0.85, 0.0, 1.0) : 0.0;
    public bool DeckArmamentSilenced =>
        _spec.DeckAaaMountIds.Length == 0 || DeckArmamentIntegrity01 <= 0.05 || AaaSuppressedTimerSec > 0.0;

    /// <summary>Returns true once when <see cref="IsHullBroken"/> transitions to true (for Channel 3 <c>EntityEventKind.HullBreak</c> replication).</summary>
    public bool ConsumeHullBreakTriggered()
    {
        if (!_hullBreakPendingEvent)
        {
            return false;
        }

        _hullBreakPendingEvent = false;
        return true;
    }

    /// <summary>Forces hull break-back on a replicated client receiving <c>EntityEventKind.HullBreak</c>.</summary>
    public void ForceHullBreak()
    {
        if (IsHullBroken)
        {
            return;
        }

        IsHullBroken = true;
        IsSinking = true;
        int mid = CompartmentCount / 2;
        AddCompartmentBreach(mid, 0.50, 0.14, 0.0);
        SpillAdjacentFlood(mid, 0.30, 0.09);
        RecomputeHydrostatics();
    }

    public int PendingHazardEventCount => _hazardCount;

    public double GetCompartmentFlood01(int index)
    {
        if ((uint)index >= (uint)CompartmentCount)
        {
            return 0.0;
        }

        return _flood01[index];
    }

    public double GetCompartmentFloodRate(int index)
    {
        if ((uint)index >= (uint)CompartmentCount)
        {
            return 0.0;
        }

        return _floodRatePerSec[index];
    }

    /// <summary>Packs the first 4 compartment flood levels (2 bits each) into 1 byte for compact Channel 3 summaries.</summary>
    public byte PackFloodSummaryByte()
    {
        int value = 0;
        int slots = CompartmentCount < 4 ? CompartmentCount : 4;
        for (int i = 0; i < slots; i++)
        {
            int q = (int)DeterministicMath.Clamp(_flood01[i] * 3.99, 0.0, 3.0);
            value |= q << (i * 2);
        }

        return (byte)value;
    }

    public bool TryDequeueHazardEvent(out MaritimeHazardEvent evt)
    {
        if (_hazardCount <= 0)
        {
            evt = default;
            return false;
        }

        int readIndex = (_hazardWrite - _hazardCount + MaxHazardEvents) % MaxHazardEvents;
        evt = _hazardRing[readIndex];
        _hazardCount--;
        return true;
    }

    /// <summary>
    /// Applies a direct projectile, rocket, skip-bomb, or bomb hit.
    /// Returns false when completely deflected (e.g., gun hits against a submarine past 6 m depth).
    /// </summary>
    public bool ApplyProjectileHit(in MaritimeProjectileHit hit, double currentDepthM, Vec3 vesselWorldPos)
    {
        if (currentDepthM < 0.0)
        {
            currentDepthM = 0.0;
        }

        bool isGun = hit.Weapon == VesselWeaponKind.MachineGun
            || hit.Weapon == VesselWeaponKind.Cannon20mm
            || hit.Weapon == VesselWeaponKind.HeavyCannon;

        if (_spec.Submarine is { } sub && isGun && currentDepthM > sub.GunImmuneDepthM)
        {
            return false;
        }

        double side = ResolveSideSign(hit.SideSign);
        double armorMm = ArmorForHit(hit.Zone, hit.IsWaterline || hit.Weapon == VesselWeaponKind.SkipBomb);
        double effectiveDamage = DeterministicMath.Max(0.0, hit.DamagePoints);
        bool causedAnyEffect = false;

        if (hit.Zone == VesselHitZone.DeckArmament)
        {
            if (_spec.DeckAaaMountIds.Length > 0)
            {
                double suppressSec = isGun ? 10.0 : 15.0;
                AaaSuppressedTimerSec = DeterministicMath.Max(AaaSuppressedTimerSec, suppressSec);
                double penScale = ComputeGunArmorFactor(hit.PenetrationMmRha, armorMm, isGun);
                double loss = (effectiveDamage * (isGun ? 0.85 : 1.15) * penScale)
                    / DeterministicMath.Max(1.0, _spec.DeckArmamentStrength);
                DeckArmamentIntegrity01 = DeterministicMath.Clamp(DeckArmamentIntegrity01 - loss, 0.0, 1.0);
                causedAnyEffect = true;
            }

            if (hit.ExplosiveKg > 0.0 || hit.IsIncendiary)
            {
                FireIntensity01 = DeterministicMath.Clamp(FireIntensity01 + (hit.IsIncendiary ? 0.14 : 0.06), 0.0, 1.0);
                causedAnyEffect = true;
            }

            return causedAnyEffect;
        }

        if (hit.Zone == VesselHitZone.Superstructure)
        {
            double penScale = ComputeGunArmorFactor(hit.PenetrationMmRha, armorMm, isGun);
            double superLoss = (effectiveDamage * penScale) / DeterministicMath.Max(1.0, _spec.SuperstructureStrength);
            SuperstructureIntegrity01 = DeterministicMath.Clamp(SuperstructureIntegrity01 - superLoss, 0.0, 1.0);
            if (_spec.DeckAaaMountIds.Length > 0 && isGun)
            {
                AaaSuppressedTimerSec = DeterministicMath.Max(AaaSuppressedTimerSec, 8.0);
            }

            if (hit.IsIncendiary || hit.ExplosiveKg >= 10.0)
            {
                FireIntensity01 = DeterministicMath.Clamp(FireIntensity01 + (hit.IsIncendiary ? 0.22 : 0.10), 0.0, 1.0);
            }

            if (OilSlickActive && hit.IsIncendiary)
            {
                IgniteOilSlick(vesselWorldPos);
            }

            return superLoss > 0.0 || hit.IsIncendiary;
        }

        int compartment = MapZoneToCompartment(hit.Zone);
        double hullArmorFactor = hit.Weapon switch
        {
            VesselWeaponKind.Rocket => DeterministicMath.Max(0.75, ComputeGunArmorFactor(hit.PenetrationMmRha, armorMm, false)),
            VesselWeaponKind.SkipBomb => 1.35,
            VesselWeaponKind.DirectBomb => ComputeBombArmorFactor(hit.PenetrationMmRha, armorMm, hit.ExplosiveKg),
            VesselWeaponKind.DepthCharge => 1.45,
            _ => ComputeGunArmorFactor(hit.PenetrationMmRha, armorMm, isGun: true),
        };

        if (hullArmorFactor <= 0.0 && !hit.IsIncendiary)
        {
            return false;
        }

        double hullLoss = (effectiveDamage * hullArmorFactor) / DeterministicMath.Max(1.0, _spec.HullStrength);
        HullIntegrity01 = DeterministicMath.Clamp(HullIntegrity01 - hullLoss, 0.0, 1.0);

        double breachImmediate = 0.0;
        double breachRate = 0.0;

        if (hit.Weapon == VesselWeaponKind.SkipBomb)
        {
            double bombScale = DeterministicMath.Clamp(0.35 + hit.ExplosiveKg / 260.0, 0.35, 1.25);
            breachImmediate = 0.26 * bombScale;
            breachRate = 0.048 * bombScale;
            FireIntensity01 = DeterministicMath.Clamp(FireIntensity01 + 0.25, 0.0, 1.0);
        }
        else if (hit.Weapon == VesselWeaponKind.Rocket)
        {
            double rocketScale = hit.IsWaterline ? 1.25 : 0.85;
            breachImmediate = 0.14 * rocketScale;
            breachRate = 0.026 * rocketScale;
            FireIntensity01 = DeterministicMath.Clamp(FireIntensity01 + (hit.IsIncendiary ? 0.18 : 0.08), 0.0, 1.0);
        }
        else if (hit.Weapon == VesselWeaponKind.DirectBomb)
        {
            double yieldScale = DeterministicMath.Clamp(0.28 + hit.ExplosiveKg / 320.0, 0.25, 1.4) * hullArmorFactor;
            breachImmediate = 0.18 * yieldScale;
            breachRate = 0.032 * yieldScale;
            SpillAdjacentFlood(compartment, breachImmediate * 0.35, breachRate * 0.35);
            FireIntensity01 = DeterministicMath.Clamp(FireIntensity01 + (hit.IsIncendiary ? 0.30 : 0.18), 0.0, 1.0);
        }
        else if (hit.Weapon == VesselWeaponKind.DepthCharge)
        {
            double dcScale = DeterministicMath.Clamp(0.30 + hit.ExplosiveKg / 180.0, 0.30, 1.3);
            breachImmediate = 0.22 * dcScale;
            breachRate = 0.042 * dcScale;
        }
        else
        {
            // Gun / 20 mm cannon breaches only light hulls or when armor is meaningfully defeated.
            if (hullArmorFactor >= 0.45)
            {
                double waterlineMult = hit.IsWaterline ? 1.4 : 0.55;
                breachImmediate = hullLoss * 0.25 * waterlineMult;
                breachRate = hullLoss * 0.015 * waterlineMult;
            }

            if (hit.IsIncendiary)
            {
                FireIntensity01 = DeterministicMath.Clamp(FireIntensity01 + 0.10, 0.0, 1.0);
            }
        }

        if (breachImmediate > 0.0 || breachRate > 0.0)
        {
            AddCompartmentBreach(compartment, breachImmediate, breachRate, side);
            if (_spec.HazardFuelMassKg > 0.0)
            {
                OilSlickActive = true;
            }
        }

        if (_spec.Submarine is { } subSpec && hullArmorFactor > 0.0)
        {
            double pressureDmg = effectiveDamage * hullArmorFactor;
            if (hit.Weapon == VesselWeaponKind.Rocket || hit.Weapon == VesselWeaponKind.SkipBomb
                || hit.Weapon == VesselWeaponKind.DirectBomb || hit.Weapon == VesselWeaponKind.DepthCharge)
            {
                pressureDmg *= 1.25;
            }

            ApplyPressureHullDamage(pressureDmg, subSpec);
        }

        if (hit.Zone == VesselHitZone.Stern && hullArmorFactor > 0.0)
        {
            RudderAuthority01 = DeterministicMath.Clamp(
                RudderAuthority01 - hullLoss * 1.4 - breachImmediate * 0.35, 0.12, 1.0);
        }
        else if (hit.Zone == VesselHitZone.Midships && hullArmorFactor > 0.0)
        {
            PropulsionAuthority01 = DeterministicMath.Clamp(
                PropulsionAuthority01 - hullLoss * 1.1 - breachImmediate * 0.25, 0.0, 1.0);
        }

        if (OilSlickActive && hit.IsIncendiary)
        {
            IgniteOilSlick(vesselWorldPos);
        }

        EvaluateCatastrophicHazard(hit.Zone, hit.ExplosiveKg, hit.IsIncendiary, compartment, vesselWorldPos);
        if (!IsHullBroken
            && hit.Zone == VesselHitZone.Midships
            && hit.Weapon is VesselWeaponKind.DirectBomb or VesselWeaponKind.SkipBomb or VesselWeaponKind.DepthCharge
            && (hit.ExplosiveKg >= 150.0 || HullIntegrity01 <= 0.25)
            && HullIntegrity01 <= 0.45)
        {
            TriggerHullBreak(compartment);
        }

        RecomputeHydrostatics();
        return true;
    }

    /// <summary>
    /// Evaluates an underwater near-miss detonation mining shockwave (<= 1.5 * damageRadiusM in Water).
    /// Remains lethal to submerged submarines past gun-immunity depth.
    /// </summary>
    public bool ApplyUnderwaterShock(
        in MaritimeBlastShock shock,
        Vec3 vesselWorldPos,
        double headingRad,
        double currentDepthM)
    {
        if (shock.Medium != ImpactMediumKind.Water || shock.DamageRadiusM <= 0.0 || shock.ExplosiveKg <= 0.0)
        {
            return false;
        }

        double reFactor = DetonationFxModel.RelativeEffectiveness(shock.Filler);
        if (reFactor <= 0.0)
        {
            return false;
        }

        double shockLimit = MiningShockRadiusMultiplier * shock.DamageRadiusM;
        double dx = shock.WorldPosition.X - vesselWorldPos.X;
        double dy = shock.WorldPosition.Y - vesselWorldPos.Y;
        double dz = shock.WorldPosition.Z - vesselWorldPos.Z;
        double dist = DeterministicMath.Sqrt(dx * dx + dy * dy + dz * dz);
        if (dist > shockLimit)
        {
            return false;
        }

        double proximity = DeterministicMath.Clamp(1.0 - dist / shockLimit, 0.0, 1.0);
        double shockFactor = DeterministicMath.Pow(proximity, 1.6);
        double effectiveKg = shock.ExplosiveKg * reFactor * shockFactor * 1.35;
        if (effectiveKg <= 0.01)
        {
            return false;
        }

        double fwdE = DeterministicMath.Sin(headingRad);
        double fwdN = DeterministicMath.Cos(headingRad);
        double alongM = dx * fwdE + dy * fwdN;
        double acrossM = dx * fwdN - dy * fwdE;
        double side = acrossM >= 0.0 ? 1.0 : -1.0;

        double halfLen = DeterministicMath.Max(1.0, 0.5 * _spec.LengthM);
        double station01 = DeterministicMath.Clamp(0.5 - 0.5 * (alongM / halfLen), 0.0, 1.0);
        int compartment = (int)DeterministicMath.Clamp(
            DeterministicMath.Floor(station01 * CompartmentCount), 0.0, CompartmentCount - 1);

        double depthAmp = 1.0;
        if (_spec.Submarine is { } sub)
        {
            double clampedDepth = DeterministicMath.Max(0.0, currentDepthM);
            depthAmp = 1.0 + 0.65 * DeterministicMath.Clamp(clampedDepth / sub.CrushDepthM, 0.0, 1.0);
        }

        double hullDmg = effectiveKg * 2.2 * depthAmp;
        double hullLoss = hullDmg / DeterministicMath.Max(1.0, _spec.HullStrength);
        HullIntegrity01 = DeterministicMath.Clamp(HullIntegrity01 - hullLoss, 0.0, 1.0);

        double floodJump = DeterministicMath.Clamp((effectiveKg / 110.0) * depthAmp, 0.04, 0.65);
        double floodRate = DeterministicMath.Clamp((effectiveKg / 950.0) * depthAmp, 0.008, 0.095);
        AddCompartmentBreach(compartment, floodJump, floodRate, side);
        SpillAdjacentFlood(compartment, floodJump * 0.3, floodRate * 0.3);

        if (_spec.HazardFuelMassKg > 0.0)
        {
            OilSlickActive = true;
        }

        if (compartment == CompartmentCount - 1)
        {
            RudderAuthority01 = DeterministicMath.Clamp(RudderAuthority01 - hullLoss * 1.25, 0.10, 1.0);
        }
        else if (compartment > 0 && compartment < CompartmentCount - 1)
        {
            PropulsionAuthority01 = DeterministicMath.Clamp(PropulsionAuthority01 - hullLoss * 0.9, 0.0, 1.0);
        }

        if (_spec.Submarine is { } subSpec)
        {
            ApplyPressureHullDamage(effectiveKg * 2.45 * depthAmp, subSpec);
            if (currentDepthM > 1.0 && (HullIntegrity01 <= 0.15 || IsSinking || TotalFlood01 >= 0.35))
            {
                RisingOilAndBubblesActive = true;
            }
        }

        if (_spec.CargoHazardClass == VesselCargoHazardClass.Magazine && effectiveKg >= 90.0 && HullIntegrity01 <= 0.55)
        {
            EmitCatastrophicHazard(MaritimeHazardEventKind.MagazineDetonation, compartment, vesselWorldPos);
        }

        bool isMidshipsComp = CompartmentCount <= 2 || (compartment > 0 && compartment < CompartmentCount - 1);
        if (!IsHullBroken && isMidshipsComp && effectiveKg >= 140.0 && (HullIntegrity01 <= 0.40 || IsSinking))
        {
            TriggerHullBreak(compartment);
        }

        RecomputeHydrostatics();
        if (_spec.IsSubmarine && currentDepthM > 1.0 && (IsSinking || HullIntegrity01 <= 0.0))
        {
            RisingOilAndBubblesActive = true;
        }

        return true;
    }

    /// <summary>Advances progressive flooding, oil slick spread, fires, and AAA suppression decay.</summary>
    public void Step(double dt, Vec3 vesselWorldPos)
    {
        if (dt <= 0.0)
        {
            return;
        }

        if (AaaSuppressedTimerSec > 0.0)
        {
            AaaSuppressedTimerSec = DeterministicMath.Max(0.0, AaaSuppressedTimerSec - dt);
        }

        if (FireIntensity01 > 0.0)
        {
            double fireDamage = FireIntensity01 * 0.008 * dt;
            SuperstructureIntegrity01 = DeterministicMath.Clamp(SuperstructureIntegrity01 - fireDamage, 0.0, 1.0);
            if (FireIntensity01 > 0.35 && _spec.CargoHazardClass != VesselCargoHazardClass.None)
            {
                int midComp = CompartmentCount / 2;
                EvaluateCatastrophicHazard(VesselHitZone.Midships, 0.0, true, midComp, vesselWorldPos);
            }

            if (IsSinking)
            {
                FireIntensity01 = DeterministicMath.Clamp(FireIntensity01 - 0.06 * dt, 0.0, 1.0);
            }
            else
            {
                FireIntensity01 = DeterministicMath.Clamp(FireIntensity01 - 0.004 * dt, 0.0, 1.0);
            }
        }

        double maxLeak = 0.0;
        for (int i = 0; i < CompartmentCount; i++)
        {
            double rate = _floodRatePerSec[i];
            if (IsSinking && rate < 0.08)
            {
                rate = 0.08;
            }

            if (rate > 0.0)
            {
                _flood01[i] = DeterministicMath.Clamp(_flood01[i] + rate * dt, 0.0, 1.0);
            }

            if (_flood01[i] > maxLeak)
            {
                maxLeak = _flood01[i];
            }
        }

        if (OilSlickActive || maxLeak > 0.05)
        {
            OilSlickActive = true;
            double maxRadius = _spec.CargoHazardClass == VesselCargoHazardClass.FuelTanker
                ? 140.0
                : DeterministicMath.Clamp(18.0 + DeterministicMath.Sqrt(_spec.HazardFuelMassKg) * 0.14, 18.0, 95.0);
            double spreadRate = OilSlickRadiusM < maxRadius ? (1.2 + TotalFlood01 * 2.4) : 0.0;
            OilSlickRadiusM = DeterministicMath.Min(maxRadius, OilSlickRadiusM + spreadRate * dt);
        }

        RecomputeHydrostatics();
    }

    public ulong MixStateHash(ulong hash)
    {
        hash = MixDouble(hash, HullIntegrity01);
        hash = MixDouble(hash, SuperstructureIntegrity01);
        hash = MixDouble(hash, DeckArmamentIntegrity01);
        hash = MixDouble(hash, PressureHullIntegrity01);
        hash = MixDouble(hash, AaaSuppressedTimerSec);
        hash = MixDouble(hash, FireIntensity01);
        hash = MixDouble(hash, TotalFlood01);
        hash = MixDouble(hash, ExtraDraftM);
        hash = MixDouble(hash, TrimPitchDeg);
        hash = MixDouble(hash, ListRollDeg);
        hash = MixDouble(hash, RudderAuthority01);
        hash = MixDouble(hash, PropulsionAuthority01);
        hash = MixDouble(hash, OilSlickRadiusM);
        hash = MixByte(hash, CannotDive ? (byte)1 : (byte)0);
        hash = MixByte(hash, IsSinking ? (byte)1 : (byte)0);
        hash = MixByte(hash, IsHullBroken ? (byte)1 : (byte)0);
        hash = MixByte(hash, OilSlickIgnited ? (byte)1 : (byte)0);
        hash = MixByte(hash, RisingOilAndBubblesActive ? (byte)1 : (byte)0);
        for (int i = 0; i < CompartmentCount; i++)
        {
            hash = MixDouble(hash, _flood01[i]);
            hash = MixDouble(hash, _floodRatePerSec[i]);
        }

        return hash;
    }

    private void ApplyPressureHullDamage(double pressureDamage, SubmarineSpec sub)
    {
        double loss = pressureDamage / DeterministicMath.Max(1.0, sub.PressureHullStrength);
        PressureHullIntegrity01 = DeterministicMath.Clamp(PressureHullIntegrity01 - loss, 0.0, 1.0);
        if (PressureHullIntegrity01 < sub.CannotDiveIntegrityFraction)
        {
            CannotDive = true;
        }
    }

    private void RecomputeHydrostatics()
    {
        double sum = 0.0;
        double moment = 0.0;
        for (int i = 0; i < CompartmentCount; i++)
        {
            double f = _flood01[i];
            sum += f;
            double station = CompartmentCount <= 1 ? 0.0 : 1.0 - 2.0 * i / (CompartmentCount - 1);
            moment += station * f;
        }

        TotalFlood01 = sum / DeterministicMath.Max(1, CompartmentCount);
        ExtraDraftM = TotalFlood01 * (_spec.FreeboardM + _spec.DraftM * 0.55);

        double trimDenom = DeterministicMath.Max(1.0, CompartmentCount * 0.35);
        // Bow compartment is +station, producing negative (bow-down) pitch.
        TrimPitchDeg = DeterministicMath.Clamp(-(moment / trimDenom) * 18.0, -24.0, 24.0);

        double listBias = DeterministicMath.Clamp(_listTorqueAccum, -1.0, 1.0);
        ListRollDeg = DeterministicMath.Clamp(listBias * (TotalFlood01 * 28.0 + 6.0 * (TotalFlood01 > 0.02 ? 1.0 : 0.0)), -45.0, 45.0);

        double sinkThreshold = DeterministicMath.Clamp(_spec.ReserveBuoyancyFactor + 0.12, 0.35, 0.85);
        if (!IsSinking && (TotalFlood01 >= sinkThreshold || HullIntegrity01 <= 0.0))
        {
            IsSinking = true;
            if (_spec.IsSubmarine)
            {
                RisingOilAndBubblesActive = true;
            }
        }
    }

    private void AddCompartmentBreach(int compartment, double immediateFlood, double floodRate, double sideSign)
    {
        if ((uint)compartment >= (uint)CompartmentCount)
        {
            return;
        }

        _flood01[compartment] = DeterministicMath.Clamp(_flood01[compartment] + immediateFlood, 0.0, 1.0);
        _floodRatePerSec[compartment] = DeterministicMath.Min(0.25, _floodRatePerSec[compartment] + floodRate);
        _listTorqueAccum = DeterministicMath.Clamp(_listTorqueAccum + sideSign * (0.18 + immediateFlood * 0.85), -1.0, 1.0);
    }

    private void SpillAdjacentFlood(int compartment, double immediateFlood, double floodRate)
    {
        if (compartment > 0)
        {
            _flood01[compartment - 1] = DeterministicMath.Clamp(_flood01[compartment - 1] + immediateFlood, 0.0, 1.0);
            _floodRatePerSec[compartment - 1] = DeterministicMath.Min(0.25, _floodRatePerSec[compartment - 1] + floodRate);
        }

        if (compartment + 1 < CompartmentCount)
        {
            _flood01[compartment + 1] = DeterministicMath.Clamp(_flood01[compartment + 1] + immediateFlood, 0.0, 1.0);
            _floodRatePerSec[compartment + 1] = DeterministicMath.Min(0.25, _floodRatePerSec[compartment + 1] + floodRate);
        }
    }

    private void EvaluateCatastrophicHazard(
        VesselHitZone zone, double explosiveKg, bool isIncendiary, int compartment, Vec3 vesselWorldPos)
    {
        if (_catastrophicEmitted || _spec.CargoHazardClass == VesselCargoHazardClass.None)
        {
            return;
        }

        if (_spec.CargoHazardClass == VesselCargoHazardClass.FuelTanker)
        {
            bool severeTrigger = (zone == VesselHitZone.Midships && (HullIntegrity01 <= 0.45 || explosiveKg >= 120.0))
                || (isIncendiary && FireIntensity01 >= 0.45);
            if (severeTrigger)
            {
                EmitCatastrophicHazard(MaritimeHazardEventKind.TankerBleve, compartment, vesselWorldPos);
                IgniteOilSlick(vesselWorldPos);
            }
        }
        else if (_spec.CargoHazardClass == VesselCargoHazardClass.Magazine)
        {
            bool severeTrigger = (zone == VesselHitZone.Midships && (HullIntegrity01 <= 0.35 || explosiveKg >= 180.0))
                || (FireIntensity01 >= 0.65 && HullIntegrity01 <= 0.55);
            if (severeTrigger)
            {
                EmitCatastrophicHazard(MaritimeHazardEventKind.MagazineDetonation, compartment, vesselWorldPos);
            }
        }
        else if (_spec.CargoHazardClass == VesselCargoHazardClass.Munitions
            && explosiveKg >= 150.0 && HullIntegrity01 <= 0.30)
        {
            EmitCatastrophicHazard(MaritimeHazardEventKind.MagazineDetonation, compartment, vesselWorldPos);
        }
        else if (_spec.CargoHazardClass == VesselCargoHazardClass.Fuel && isIncendiary && HullIntegrity01 <= 0.55)
        {
            EmitCatastrophicHazard(MaritimeHazardEventKind.FuelIgnition, compartment, vesselWorldPos);
        }
    }

    private void EmitCatastrophicHazard(MaritimeHazardEventKind kind, int compartment, Vec3 vesselWorldPos)
    {
        _catastrophicEmitted = true;
        double equivTnt = _spec.HazardEquivalentTntKg > 0.0
            ? _spec.HazardEquivalentTntKg
            : (_spec.CargoHazardClass == VesselCargoHazardClass.FuelTanker ? 4200.0 : 1200.0);
        PushHazardEvent(new MaritimeHazardEvent(
            _vesselId,
            kind,
            _spec.CargoHazardClass,
            equivTnt,
            _spec.HazardFuelMassKg,
            vesselWorldPos,
            compartment,
            IsCatastrophic: true));
        HullIntegrity01 = DeterministicMath.Clamp(HullIntegrity01 - 0.55, 0.0, 1.0);
        FireIntensity01 = 1.0;
        IsSinking = true;
        AddCompartmentBreach(compartment, 0.55, 0.14, 0.0);
        SpillAdjacentFlood(compartment, 0.35, 0.10);
        if (kind is MaritimeHazardEventKind.MagazineDetonation or MaritimeHazardEventKind.TankerBleve)
        {
            TriggerHullBreak(compartment);
        }
    }

    private void TriggerHullBreak(int compartment)
    {
        if (IsHullBroken)
        {
            return;
        }

        IsHullBroken = true;
        _hullBreakPendingEvent = true;
        IsSinking = true;
        AddCompartmentBreach(compartment, 0.45, 0.12, 0.0);
        SpillAdjacentFlood(compartment, 0.25, 0.08);
    }

    private void IgniteOilSlick(Vec3 vesselWorldPos)
    {
        OilSlickIgnited = true;
        if (_oilIgnitedEmitted)
        {
            return;
        }

        _oilIgnitedEmitted = true;
        PushHazardEvent(new MaritimeHazardEvent(
            _vesselId,
            MaritimeHazardEventKind.OilSlickIgnited,
            _spec.CargoHazardClass,
            0.0,
            _spec.HazardFuelMassKg,
            vesselWorldPos,
            CompartmentCount / 2,
            IsCatastrophic: false));
    }

    private void PushHazardEvent(in MaritimeHazardEvent evt)
    {
        _hazardRing[_hazardWrite] = evt;
        _hazardWrite = (_hazardWrite + 1) % MaxHazardEvents;
        if (_hazardCount < MaxHazardEvents)
        {
            _hazardCount++;
        }
    }

    private int MapZoneToCompartment(VesselHitZone zone) => zone switch
    {
        VesselHitZone.Bow => 0,
        VesselHitZone.Stern => CompartmentCount - 1,
        _ => CompartmentCount / 2,
    };

    private double ArmorForHit(VesselHitZone zone, bool isBeltHit) => zone switch
    {
        VesselHitZone.Superstructure => _spec.SuperstructureArmorMmRha,
        VesselHitZone.DeckArmament => _spec.DeckArmamentArmorMmRha,
        _ => isBeltHit ? _spec.BeltArmorMmRha : _spec.DeckArmorMmRha,
    };

    private double ResolveSideSign(double explicitSide)
    {
        if (explicitSide > 0.0)
        {
            return 1.0;
        }

        if (explicitSide < 0.0)
        {
            return -1.0;
        }

        _hitSequence++;
        return (_hitSequence & 1) == 0 ? 1.0 : -1.0;
    }

    private static double ComputeGunArmorFactor(double penMm, double armorMm, bool isGun)
    {
        if (armorMm <= 0.0)
        {
            return 1.0;
        }

        double ratio = penMm / armorMm;
        if (ratio >= 1.25)
        {
            return 1.0;
        }

        if (ratio >= 0.65)
        {
            return DeterministicMath.Lerp(0.45, 1.0, (ratio - 0.65) / 0.60);
        }

        // Heavy armoured cruisers effectively shrug off rifle-calibre and light 20 mm fire.
        return isGun ? 0.0 : 0.15;
    }

    private static double ComputeBombArmorFactor(double penMm, double armorMm, double explosiveKg)
    {
        if (armorMm <= 0.0 || penMm >= armorMm || explosiveKg >= 200.0)
        {
            return 1.25;
        }

        double ratio = DeterministicMath.Clamp(penMm / armorMm, 0.25, 1.0);
        return DeterministicMath.Lerp(0.55, 1.15, ratio);
    }

    private static ulong MixDouble(ulong hash, double value)
    {
        ulong bits = (ulong)BitConverter.DoubleToInt64Bits(value == 0.0 ? 0.0 : value);
        hash ^= bits;
        return hash * 1099511628211UL;
    }

    private static ulong MixByte(ulong hash, byte value)
    {
        hash ^= value;
        return hash * 1099511628211UL;
    }
}
