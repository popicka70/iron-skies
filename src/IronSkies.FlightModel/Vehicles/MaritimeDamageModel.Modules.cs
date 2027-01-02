using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Vehicles;

/// <summary>Vital internal compartments and systems inside a maritime vessel (ADR-0075).</summary>
public enum VesselVitalModule : byte
{
    None = 0,
    Magazine = 1,
    Machinery = 2,
    FuelBunker = 3,
    SteeringGear = 4,
    Bridge = 5,
}

/// <summary>Distinct damage outcome reported by <see cref="MaritimeDamageModel.ApplyDetailedProjectileHit"/>.</summary>
public enum VesselDamageOutcome : byte
{
    None = 0,
    Ricochet = 1,
    Superficial = 2,
    AaaMountDamaged = 3,
    AaaMountDestroyed = 4,
    MachineryDamaged = 5,
    SteeringJammed = 6,
    FloodingControlled = 7,
    FloodingUncontrolled = 8,
    FireStarted = 9,
    SlowSinking = 10,
    RapidSinking = 11,
    DelayedMagazineCookoff = 12,
    InstantMagazineDetonation = 13,
    TankerBleve = 14,
}

/// <summary>High-level vessel operational condition used by AI, convoys, plumes, and HUD/tests.</summary>
public enum VesselOperationalStatus : byte
{
    Nominal = 0,
    Degraded = 1,
    Burning = 2,
    PartiallyDisabled = 3,
    DeadInWater = 4,
    SlowlySinking = 5,
    RapidlySinking = 6,
    Sunk = 7,
}

/// <summary>Detailed result of applying a direct projectile, bomb, rocket, or torpedo hit.</summary>
public readonly record struct MaritimeHitResult(
    bool Applied,
    VesselDamageOutcome Outcome,
    VesselVitalModule AffectedModule,
    int AffectedMountIndex,
    bool CausedRicochet,
    bool TriggeredCatastrophic,
    bool TriggeredSlowSink,
    double ArmorEffectiveMm,
    double EffectivePenetrationMm);

public sealed partial class MaritimeDamageModel
{
    public const int MaxDeckAaaMounts = MaritimeHitGeometry.MaxDeckAaaMounts;
    public const int VitalModuleCount = 6;

    private readonly double[] _mountIntegrity01 = new double[MaxDeckAaaMounts];
    private readonly double[] _mountSuppressedSec = new double[MaxDeckAaaMounts];
    private readonly double[] _moduleIntegrity01 = new double[VitalModuleCount];

    private int _mountCount;
    private double _delayedMagazineTimerSec;
    private int _delayedMagazineComp;
    private double _jammedRudderAngle;
    private bool _rudderJammed;
    private bool _floodingStabilized;
    private double _activeFloodRatePerSec;
    private bool _hasSunkRef;
    private bool _fuelFireSustained;

    private void InitializeModules()
    {
        _mountCount = _spec.DeckAaaMountIds.Length < MaxDeckAaaMounts
            ? _spec.DeckAaaMountIds.Length
            : MaxDeckAaaMounts;
        for (int m = 0; m < _mountCount; m++)
        {
            _mountIntegrity01[m] = 1.0;
        }

        for (int i = 0; i < VitalModuleCount; i++)
        {
            _moduleIntegrity01[i] = 1.0;
        }
    }

    public int DeckMountCount => _mountCount;
    public bool RudderJammed => _rudderJammed;
    public double JammedRudderAngle => _jammedRudderAngle;
    public bool FloodingStabilized => _floodingStabilized;
    public double ActiveFloodRatePerSec => _activeFloodRatePerSec;
    public double DelayedMagazineTimerSec => _delayedMagazineTimerSec;
    public bool HasDelayedMagazineCookoff => _delayedMagazineTimerSec > 0.0;

    /// <summary>
    /// True when the ship burns fiercely enough to promote into the 60 km Major Burning Target
    /// plume system (ADR-0075).
    /// </summary>
    public bool IsMajorBurningTarget =>
        !_hasSunkRef
        && (FireIntensity01 >= 0.45
            || OilSlickIgnited
            || (FireIntensity01 >= 0.30
                && _spec.CargoHazardClass is VesselCargoHazardClass.FuelTanker
                    or VesselCargoHazardClass.Fuel
                    or VesselCargoHazardClass.Munitions
                    or VesselCargoHazardClass.Magazine));

    public bool HasAnyOperationalDeckMount
    {
        get
        {
            if (_mountCount == 0 || AaaSuppressedTimerSec > 0.0 || IsSinking
                || DeterministicMath.Abs(ListRollDeg) > 24.0 || FireIntensity01 > 0.80)
            {
                return false;
            }

            for (int m = 0; m < _mountCount; m++)
            {
                if (_mountIntegrity01[m] > 0.10 && _mountSuppressedSec[m] <= 0.0)
                {
                    return true;
                }
            }

            return false;
        }
    }

    public double GetDeckMountIntegrity01(int mountIndex)
    {
        if ((uint)mountIndex >= (uint)_mountCount)
        {
            return 0.0;
        }

        return _mountIntegrity01[mountIndex];
    }

    public bool IsDeckMountSuppressed(int mountIndex)
    {
        if ((uint)mountIndex >= (uint)_mountCount)
        {
            return true;
        }

        return AaaSuppressedTimerSec > 0.0 || _mountSuppressedSec[mountIndex] > 0.0;
    }

    public bool IsDeckMountOperational(int mountIndex)
    {
        if ((uint)mountIndex >= (uint)_mountCount)
        {
            return false;
        }

        return !IsSinking
            && !_hasSunkRef
            && DeterministicMath.Abs(ListRollDeg) <= 24.0
            && FireIntensity01 <= 0.80
            && AaaSuppressedTimerSec <= 0.0
            && _mountSuppressedSec[mountIndex] <= 0.0
            && _mountIntegrity01[mountIndex] > 0.10;
    }

    public double GetVitalModuleIntegrity01(VesselVitalModule module)
    {
        int idx = (int)module;
        if ((uint)idx >= (uint)VitalModuleCount)
        {
            return 1.0;
        }

        return _moduleIntegrity01[idx];
    }

    public VesselOperationalStatus GetOperationalStatus()
    {
        if (_hasSunkRef)
        {
            return VesselOperationalStatus.Sunk;
        }

        if (IsSinking)
        {
            return IsHullBroken ? VesselOperationalStatus.RapidlySinking : VesselOperationalStatus.SlowlySinking;
        }

        if (PropulsionAuthority01 <= 0.05)
        {
            return VesselOperationalStatus.DeadInWater;
        }

        if (_rudderJammed || PropulsionAuthority01 < 0.55 || RudderAuthority01 < 0.50 || TotalFlood01 >= 0.25)
        {
            return VesselOperationalStatus.PartiallyDisabled;
        }

        if (FireIntensity01 >= 0.25)
        {
            return VesselOperationalStatus.Burning;
        }

        if (HullIntegrity01 < 0.92 || SuperstructureIntegrity01 < 0.85 || DeckArmamentIntegrity01 < 0.85
            || TotalFlood01 > 0.03)
        {
            return VesselOperationalStatus.Degraded;
        }

        return VesselOperationalStatus.Nominal;
    }

    internal void MarkSunk() => _hasSunkRef = true;

    private void StepModules(double dt, Vec3 vesselWorldPos)
    {
        for (int m = 0; m < _mountCount; m++)
        {
            if (_mountSuppressedSec[m] > 0.0)
            {
                _mountSuppressedSec[m] = DeterministicMath.Max(0.0, _mountSuppressedSec[m] - dt);
            }
        }

        if (_delayedMagazineTimerSec > 0.0 && !IsSinking && !_catastrophicEmitted)
        {
            _delayedMagazineTimerSec -= dt;
            if (_delayedMagazineTimerSec <= 0.0)
            {
                _delayedMagazineTimerSec = 0.0;
                EmitCatastrophicHazard(MaritimeHazardEventKind.MagazineDetonation, _delayedMagazineComp, vesselWorldPos);
            }
        }
    }

    private void RecomputeAggregateMountIntegrity()
    {
        if (_mountCount == 0)
        {
            DeckArmamentIntegrity01 = 0.0;
            return;
        }

        double sum = 0.0;
        for (int m = 0; m < _mountCount; m++)
        {
            sum += _mountIntegrity01[m];
        }

        DeckArmamentIntegrity01 = sum / _mountCount;
    }

    private double ComputeBilgePumpCapacityPerSec()
    {
        if (IsSinking || HullIntegrity01 <= 0.15)
        {
            return 0.0;
        }

        double powerScale = DeterministicMath.Clamp(PropulsionAuthority01, 0.10, 1.0);
        double classBase = _spec.VesselClass switch
        {
            VesselClass.Combatant => 0.015,
            VesselClass.Merchant => 0.011,
            VesselClass.PatrolEscort => 0.012,
            VesselClass.Submarine => 0.010,
            _ => 0.008,
        };
        return classBase * powerScale * (1.0 - 0.55 * TotalFlood01);
    }

    private double ComputeEffectiveArmorMm(double baseArmorMm, double obliquityDeg, VesselWeaponKind weapon)
    {
        if (baseArmorMm <= 0.0 || weapon is VesselWeaponKind.Torpedo or VesselWeaponKind.DepthCharge or VesselWeaponKind.SkipBomb)
        {
            return baseArmorMm;
        }

        double clamped = DeterministicMath.Clamp(obliquityDeg, 0.0, 86.0);
        double cosTheta = DeterministicMath.Max(0.22, DeterministicMath.Cos(clamped * DeterministicMath.DegToRad));
        return baseArmorMm / cosTheta;
    }

    private bool CheckObliquityRicochet(in MaritimeProjectileHit hit, double armorMm)
    {
        if (hit.ImpactObliquityDeg <= 0.0 || armorMm <= 0.0)
        {
            return false;
        }

        bool isGun = hit.Weapon is VesselWeaponKind.MachineGun or VesselWeaponKind.Cannon20mm or VesselWeaponKind.HeavyCannon;
        if (isGun && hit.ImpactObliquityDeg >= 72.0)
        {
            return true;
        }

        if (hit.Weapon == VesselWeaponKind.DirectBomb && hit.ImpactObliquityDeg >= 78.0 && hit.ExplosiveKg < 150.0)
        {
            return true;
        }

        return false;
    }

    private void ApplyVitalModuleDamage(
        VesselVitalModule module,
        double hullLoss,
        double explosiveKg,
        bool isIncendiary,
        bool isTorpedo,
        int compartment,
        double sideSign,
        ref VesselDamageOutcome outcome)
    {
        if (module == VesselVitalModule.None)
        {
            return;
        }

        int idx = (int)module;
        double scale = module switch
        {
            VesselVitalModule.Magazine => isTorpedo ? 2.1 : 1.35,
            VesselVitalModule.SteeringGear => 1.55,
            VesselVitalModule.FuelBunker => isIncendiary ? 1.8 : 1.25,
            VesselVitalModule.Machinery => isTorpedo ? 1.65 : 1.25,
            _ => 1.15,
        };
        double loss = DeterministicMath.Clamp(hullLoss * scale + (explosiveKg / 1200.0), 0.02, 0.85);
        _moduleIntegrity01[idx] = DeterministicMath.Clamp(_moduleIntegrity01[idx] - loss, 0.0, 1.0);

        switch (module)
        {
            case VesselVitalModule.Machinery:
                PropulsionAuthority01 = DeterministicMath.Clamp(
                    DeterministicMath.Min(PropulsionAuthority01, _moduleIntegrity01[idx]), 0.0, 1.0);
                if (outcome < VesselDamageOutcome.MachineryDamaged)
                {
                    outcome = VesselDamageOutcome.MachineryDamaged;
                }
                break;

            case VesselVitalModule.SteeringGear:
                if (!_rudderJammed && _moduleIntegrity01[idx] < 0.35)
                {
                    _rudderJammed = true;
                    double mag = 0.55 + 0.35 * (((_vesselId + (uint)_hitSequence) & 7u) / 7.0);
                    _jammedRudderAngle = sideSign >= 0.0 ? mag : -mag;
                    // A jammed rudder blade remains in the slipstream, turning the ship firmly.
                    RudderAuthority01 = DeterministicMath.Max(RudderAuthority01, 0.75);
                    outcome = VesselDamageOutcome.SteeringJammed;
                }
                else if (!_rudderJammed)
                {
                    RudderAuthority01 = DeterministicMath.Clamp(
                        DeterministicMath.Min(RudderAuthority01, 0.12 + 0.88 * _moduleIntegrity01[idx]), 0.12, 1.0);
                }
                break;

            case VesselVitalModule.FuelBunker:
                if (_spec.HazardFuelMassKg > 0.0)
                {
                    OilSlickActive = true;
                }

                if (isIncendiary || explosiveKg >= 20.0 || _moduleIntegrity01[idx] < 0.50)
                {
                    _fuelFireSustained = true;
                    FireIntensity01 = DeterministicMath.Clamp(FireIntensity01 + (isIncendiary ? 0.34 : 0.20), 0.0, 1.0);
                    if (outcome < VesselDamageOutcome.FireStarted)
                    {
                        outcome = VesselDamageOutcome.FireStarted;
                    }
                }
                break;

            case VesselVitalModule.Magazine:
                bool canExplode = _spec.CargoHazardClass is VesselCargoHazardClass.Magazine or VesselCargoHazardClass.Munitions
                    || _spec.VesselClass == VesselClass.Combatant;
                if (canExplode && !_catastrophicEmitted)
                {
                    if (_moduleIntegrity01[idx] <= 0.20 || (explosiveKg >= 120.0 && _moduleIntegrity01[idx] <= 0.55))
                    {
                        // Instant catastrophic detonation handled by caller via TriggerMagazineDetonation.
                        outcome = VesselDamageOutcome.InstantMagazineDetonation;
                    }
                    else if (_delayedMagazineTimerSec <= 0.0 && (isIncendiary || explosiveKg >= 15.0 || FireIntensity01 >= 0.35))
                    {
                        double frac = ((_vesselId * 2654435761u + (uint)_hitSequence * 1013904223u) & 0xFFFFu) / 65535.0;
                        _delayedMagazineTimerSec = 8.0 + 27.0 * frac;
                        _delayedMagazineComp = compartment;
                        FireIntensity01 = DeterministicMath.Clamp(FireIntensity01 + 0.35, 0.0, 1.0);
                        outcome = VesselDamageOutcome.DelayedMagazineCookoff;
                    }
                }
                break;
        }
    }

    private double ComputeTorpedoBulgeFactor()
    {
        if (_spec.DisplacementTonnes >= 25000.0)
        {
            return 0.42;
        }

        if (_spec.DisplacementTonnes >= 12000.0)
        {
            return 0.58;
        }

        if (_spec.DisplacementTonnes >= 4000.0)
        {
            return 0.78;
        }

        return 1.0;
    }

    private ulong MixModuleStateHash(ulong hash)
    {
        hash = MixDouble(hash, _delayedMagazineTimerSec);
        hash = MixDouble(hash, _jammedRudderAngle);
        hash = MixDouble(hash, _activeFloodRatePerSec);
        hash = MixByte(hash, _rudderJammed ? (byte)1 : (byte)0);
        hash = MixByte(hash, _floodingStabilized ? (byte)1 : (byte)0);
        hash = MixByte(hash, _fuelFireSustained ? (byte)1 : (byte)0);
        hash = MixByte(hash, _hasSunkRef ? (byte)1 : (byte)0);
        for (int m = 0; m < _mountCount; m++)
        {
            hash = MixDouble(hash, _mountIntegrity01[m]);
            hash = MixDouble(hash, _mountSuppressedSec[m]);
        }

        for (int i = 0; i < VitalModuleCount; i++)
        {
            hash = MixDouble(hash, _moduleIntegrity01[i]);
        }

        return hash;
    }
}
