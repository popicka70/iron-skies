using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Aircraft;

/// <summary>
/// Single simulation-owned 32-part structural damage, systems, and failure state
/// (ADR-0017 §2, ADR-0020). Preallocated once at construction; all runtime methods
/// allocate zero bytes and use <see cref="DeterministicMath"/> only.
/// </summary>
public sealed partial class AirframeDamageState
{
    public const int MaxEngines = 4;
    public const int MaxFuelZones = 3; // 0 = main/center, 1 = wing L, 2 = wing R

    private readonly double[] _integrity = new double[AirframePartHierarchy.PartCount];
    private readonly double[] _jammedDeflection = new double[AirframePartHierarchy.PartCount];
    private readonly uint[] _cascadeMasks = new uint[AirframePartHierarchy.PartCount];
    private readonly double[] _partHoleAreaM2 = new double[AirframePartHierarchy.PartCount];
    private readonly double[] _partPetalFactor = new double[AirframePartHierarchy.PartCount];
    private readonly double[] _finHalfIntegrity = new double[2];
    private readonly double[] _rudderHalfIntegrity = new double[2];
    private readonly double[] _engineCoolant = new double[MaxEngines];
    private readonly double[] _engineOil = new double[MaxEngines];
    private readonly double[] _engineCoolantLeak = new double[MaxEngines];
    private readonly double[] _engineOilLeak = new double[MaxEngines];
    private readonly double[] _tankLeakAreaCm2 = new double[MaxFuelZones];
    private readonly bool[] _tankSelfSealing = new bool[MaxFuelZones];
    private readonly double[] _tankFuelFraction = new double[MaxFuelZones];
    private readonly double[] _tankCapacityShare = { 0.40, 0.30, 0.30 };
    private readonly double[] _zoneFire = new double[MaxFuelZones];
    private readonly double[] _zoneFireExposure = new double[MaxFuelZones];
    private readonly double[] _engineFire = new double[MaxEngines];
    private readonly double[] _engineFireExposure = new double[MaxEngines];

    private int _engineCount = 1;
    private int _finCount = 1;
    private double _referenceWingAreaM2 = 22.5;
    private double _elevatorStickFreeFactor = 1.0;
    private double _rudderStickFreeFactor = 1.0;
    private double _totalFuelCapacityKg = 450.0;
    private double _lastTickFuelLostKg;
    private uint _detachedMask;
    private uint _jammedMask;
    private uint _freeMask;
    private uint _burningMask;
    private EquipmentFailureFlags _equipmentFailures;
    private double _overstressFraction;
    private double _flutterFatigue;
    private PilotCondition _pilot = PilotCondition.Ok;
    private ushort _revision;

    public AirframeDamageState(int engineCount = 1)
    {
        _engineCount = System.Math.Clamp(engineCount, 1, MaxEngines);
        for (int i = 0; i < AirframePartHierarchy.PartCount; i++)
        {
            _cascadeMasks[i] = AirframePartHierarchy.DescendantMaskOf((AirframePartId)i);
        }
        Reset();
    }

    /// <summary>
    /// Binds per-aircraft wing-to-engine cascades and fuel-zone shares once at simulator
    /// construction so detaching a wing immediately sheds wing engines, props, and wing fuel.
    /// </summary>
    public void ConfigureAircraftTopology(AircraftDefinition definition, AirframeHitboxLayout layout)
    {
        uint[] masks = AirframePartHierarchy.BuildAircraftCascadeMasks(definition, layout);
        for (int i = 0; i < AirframePartHierarchy.PartCount; i++)
        {
            _cascadeMasks[i] = masks[i];
        }

        _referenceWingAreaM2 = DeterministicMath.Max(1.0, definition.WingAreaM2);
        int finVolumes = 0;
        DamagePartVolume[] volumes = layout.Volumes;
        for (int i = 0; i < volumes.Length; i++)
        {
            if (volumes[i].PartId == AirframePartId.Fin)
            {
                finVolumes++;
            }
        }
        _finCount = definition.FinCount > 0
            ? (definition.FinCount >= 2 ? 2 : 1)
            : (finVolumes >= 2 ? 2 : 1);

        int elevRed = definition.CableRedundancy is { Length: >= 1 } cr0 ? cr0[0] : 1;
        int rudRed = definition.CableRedundancy is { Length: >= 2 } cr1 ? cr1[1] : _finCount;
        int ailRed = definition.CableRedundancy is { Length: >= 3 } cr2 ? cr2[2] : 1;
        ConfigureControlAndStructureProfile(
            definition.StructuralArchetype,
            definition.DavisWingOverride,
            definition.ControlLinkageType,
            elevRed,
            rudRed,
            ailRed);

        ConfigurePropulsionAndFuelTopology(definition, layout);
        ConfigureFireAndCountermeasures(definition, layout);
    }

    /// <summary>Fractional share of total internal fuel carried in zone <paramref name="zone"/> (0=center, 1=port wing, 2=starboard wing).</summary>
    public double TankCapacityShare(int zone) =>
        (uint)zone < MaxFuelZones ? _tankCapacityShare[zone] : 0.0;

    /// <summary>Returns true when port and starboard wing fuel fractions differ.</summary>
    public bool HasAsymmetricWingFuel() =>
        (_tankCapacityShare[1] > 0.0 || _tankCapacityShare[2] > 0.0)
        && DeterministicMath.Abs(_tankFuelFraction[1] - _tankFuelFraction[2]) > 1e-6;

    /// <summary>Immediately empties a detached fuel zone and extinguishes leaks/fire in that zone.</summary>
    public void EmptyFuelZone(int zone)
    {
        if ((uint)zone >= MaxFuelZones)
        {
            return;
        }
        bool changed = _tankFuelFraction[zone] > 0.0
            || _zoneFuelKg[zone] > 0.0
            || _tankLeakAreaCm2[zone] > 0.0
            || _zoneFire[zone] > 0.0;
        if (_tankFuelFraction[zone] > 0.0 || _zoneFuelKg[zone] > 0.0)
        {
            _hasFuelZoneLeakedOrEmptied = true;
        }
        _tankFuelFraction[zone] = 0.0;
        _zoneFuelKg[zone] = 0.0;
        for (int i = 0; i < _individualTankCount; i++)
        {
            if (_tankZoneIndex[i] == zone)
            {
                _tankFuelKg[i] = 0.0;
            }
        }
        _tankLeakAreaCm2[zone] = 0.0;
        _tankInitialHoleCm2[zone] = 0.0;
        _tankBlastTear[zone] = false;
        _tankPressurizedFeed[zone] = false;
        _zoneFire[zone] = 0.0;
        _fireClass[MaxEngines + zone] = FireClass.None;
        uint clearBits = (1u << zone) | (1u << (8 + zone));
        if ((_burningMask & clearBits) != 0u)
        {
            _burningMask &= ~clearBits;
            changed = true;
        }
        if (changed)
        {
            _revision++;
        }
    }

    /// <summary>Enforces configured parent-to-child detachment cascades (e.g. after remote wire sync).</summary>
    public void EnforceConfiguredCascades()
    {
        if (_detachedMask == 0u)
        {
            return;
        }
        uint expanded = _detachedMask;
        for (int i = 0; i < AirframePartHierarchy.PartCount; i++)
        {
            if ((_detachedMask & (1u << i)) != 0u)
            {
                expanded |= _cascadeMasks[i];
            }
        }
        uint added = expanded & ~_detachedMask;
        if (added == 0u)
        {
            return;
        }
        _detachedMask = expanded;
        _jammedMask &= ~added;
        _freeMask &= ~added;
        for (int i = 0; i < AirframePartHierarchy.PartCount; i++)
        {
            if ((added & (1u << i)) != 0u)
            {
                _integrity[i] = 0.0;
            }
        }
        if ((added & AirframePartHierarchy.Mask(AirframePartId.Fin)) != 0u)
        {
            _finHalfIntegrity[0] = 0.0;
            _finHalfIntegrity[1] = 0.0;
        }
        if ((added & AirframePartHierarchy.Mask(AirframePartId.Rudder)) != 0u)
        {
            _rudderHalfIntegrity[0] = 0.0;
            _rudderHalfIntegrity[1] = 0.0;
        }
        ClearDetachedEngineFires(added);
        _revision++;
    }

    public int EngineCount => _engineCount;
    public uint DetachedMask => _detachedMask;
    public uint JammedMask => _jammedMask;
    public uint FreeFloatingMask => _freeMask;
    public uint BurningMask => _burningMask;
    public EquipmentFailureFlags EquipmentFailures => _equipmentFailures;
    public double OverstressFraction => _overstressFraction;
    public double FlutterFatigue => _flutterFatigue;
    public PilotCondition Pilot => _pilot;
    public ushort Revision => _revision;

    /// <summary>Fast-path guard so intact aircraft stay bit-identical to pre-0020 flight.</summary>
    public bool IsIntact => _revision == 0 && _flutterFatigue == 0.0 && _overstressFraction == 0.0
        && _equipmentFailures == EquipmentFailureFlags.None
        && _elevatorStickFreeFactor == 1.0 && _rudderStickFreeFactor == 1.0
        && ControlsAndStructureAreIntact
        && FluidsAndPropulsionAreIntact
        && FireAndThermalsAreIntact;

    public bool IsEquipmentFailed(EquipmentFailureFlags flag) =>
        flag != EquipmentFailureFlags.None && (_equipmentFailures & flag) == flag;

    public void FailEquipment(EquipmentFailureFlags flags)
    {
        EquipmentFailureFlags next = _equipmentFailures | flags;
        if (next != _equipmentFailures)
        {
            _equipmentFailures = next;
            _revision++;
        }
    }

    public void SetFuelCapacityKg(double totalFuelKg)
    {
        _totalFuelCapacityKg = DeterministicMath.Max(1.0, totalFuelKg);
        if (_individualTankCount <= 0)
        {
            for (int z = 0; z < MaxFuelZones; z++)
            {
                _zoneInitialCapacityKg[z] = _totalFuelCapacityKg * _tankCapacityShare[z];
                _zoneFuelKg[z] = _zoneInitialCapacityKg[z] * _tankFuelFraction[z];
            }
        }
    }

    public bool IsPilotKilled => _pilot == PilotCondition.Killed;

    public bool IsDestroyed =>
        _pilot == PilotCondition.Killed ||
        IsDetached(AirframePartId.FuselageCenter) ||
        IsDetached(AirframePartId.FuselageRear) ||
        GetIntegrity(AirframePartId.FuselageCenter) <= 0.05 ||
        (IsDetached(AirframePartId.WingInnerL) && IsDetached(AirframePartId.WingInnerR));

    public void Reset()
    {
        for (int i = 0; i < AirframePartHierarchy.PartCount; i++)
        {
            _integrity[i] = 1.0;
            _jammedDeflection[i] = 0.0;
            _partHoleAreaM2[i] = 0.0;
            _partPetalFactor[i] = 1.0;
        }
        _finHalfIntegrity[0] = 1.0;
        _finHalfIntegrity[1] = 1.0;
        _rudderHalfIntegrity[0] = 1.0;
        _rudderHalfIntegrity[1] = 1.0;
        _elevatorStickFreeFactor = 1.0;
        _rudderStickFreeFactor = 1.0;
        for (int e = 0; e < MaxEngines; e++)
        {
            _engineCoolant[e] = 1.0;
            _engineOil[e] = 1.0;
            _engineCoolantLeak[e] = 0.0;
            _engineOilLeak[e] = 0.0;
            _engineFire[e] = 0.0;
            _engineFireExposure[e] = 0.0;
        }
        for (int z = 0; z < MaxFuelZones; z++)
        {
            _tankLeakAreaCm2[z] = 0.0;
            _tankSelfSealing[z] = false;
            _tankFuelFraction[z] = 1.0;
            _zoneFire[z] = 0.0;
            _zoneFireExposure[z] = 0.0;
        }
        _detachedMask = 0u;
        _jammedMask = 0u;
        _freeMask = 0u;
        _burningMask = 0u;
        _equipmentFailures = EquipmentFailureFlags.None;
        _overstressFraction = 0.0;
        _flutterFatigue = 0.0;
        _pilot = PilotCondition.Ok;
        ResetControlsAndStructure();
        ResetFluidsAndPropulsion();
        ResetFireAndThermals();
        _revision = 0;
    }

    public double GetIntegrity(AirframePartId part) => _integrity[(int)part];

    public bool IsDetached(AirframePartId part) =>
        (_detachedMask & AirframePartHierarchy.Mask(part)) != 0u;

    public bool IsJammed(AirframePartId part) =>
        (_jammedMask & AirframePartHierarchy.Mask(part)) != 0u;

    public bool IsFreeFloating(AirframePartId part) =>
        (_freeMask & AirframePartHierarchy.Mask(part)) != 0u;

    public double JammedDeflection(AirframePartId part) => _jammedDeflection[(int)part];

    public double EngineCoolantLevel(int index) =>
        (uint)index < MaxEngines ? _engineCoolant[index] : 1.0;

    public double EngineOilLevel(int index) =>
        (uint)index < MaxEngines ? _engineOil[index] : 1.0;

    public double EngineCoolantAt(int index) => EngineCoolantLevel(index);
    public double EngineOilAt(int index) => EngineOilLevel(index);

    public double EngineIntegrityAt(int index) =>
        (uint)index < _engineCount ? _integrity[(int)AirframePartId.Engine0 + index] : 1.0;

    public double SurfaceEffectiveness(AirframePartId part)
    {
        if (IsDetached(part) || IsFreeFloating(part))
        {
            return 0.0;
        }
        double integrity = part == AirframePartId.Fin ? EffectiveFinIntegrity() : _integrity[(int)part];
        return IsJammed(part)
            ? 0.25 * integrity
            : integrity;
    }

    public double ZoneFire(int zone) =>
        (uint)zone < MaxFuelZones ? _zoneFire[zone] : 0.0;

    public double EngineFireIntensity(int engineIndex) =>
        (uint)engineIndex < MaxEngines ? _engineFire[engineIndex] : 0.0;

    public double TankLeakAreaCm2(int zone) =>
        (uint)zone < MaxFuelZones ? _tankLeakAreaCm2[zone] : 0.0;

    public double TankFuelFraction(int zone) =>
        (uint)zone < MaxFuelZones ? _tankFuelFraction[zone] : 0.0;

    public bool IsTankActivelyLeaking(int zone, double remainingFuelKg) =>
        (uint)zone < MaxFuelZones
        && remainingFuelKg > 0.0
        && _tankLeakAreaCm2[zone] > 0.0
        && _tankFuelFraction[zone] > 0.0;

    public double EffectiveFuelLeakKgPerSecond(double remainingFuelKg)
    {
        if (remainingFuelKg <= 0.0)
        {
            return 0.0;
        }
        double total = 0.0;
        for (int z = 0; z < MaxFuelZones; z++)
        {
            if (_tankFuelFraction[z] <= 0.0)
            {
                continue;
            }
            total += ZoneOrificeLeakKgPerSecond(z) + (_zoneFire[z] > 0.05 ? _zoneFire[z] * 2.5 : 0.0);
        }
        return DeterministicMath.Clamp(total, 0.0, 12.0);
    }

    public double TotalFuelLeakKgPerSecond() =>
        EffectiveFuelLeakKgPerSecond(double.PositiveInfinity);

    public double MaxFireIntensity()
    {
        double m = 0.0;
        for (int z = 0; z < MaxFuelZones; z++)
        {
            if (_zoneFire[z] > m)
            {
                m = _zoneFire[z];
            }
        }
        for (int e = 0; e < _engineCount; e++)
        {
            if (_engineFire[e] > m)
            {
                m = _engineFire[e];
            }
        }
        return m;
    }

    public void DamagePart(AirframePartId part, double amount) =>
        DamagePart(part, amount, holeAreaM2: -1.0, petalFactor: 1.6);

    public void DamagePart(AirframePartId part, double amount, double holeAreaM2, double petalFactor)
    {
        if (amount <= 0.0 || IsDetached(part))
        {
            return;
        }

        int idx = (int)part;
        double prev = _integrity[idx];
        double next = DeterministicMath.Clamp(prev - amount, 0.0, 1.0);
        double inferredHole = holeAreaM2 >= 0.0 ? holeAreaM2 : NominalPartAreaM2(part) * amount;
        if (inferredHole > 0.0)
        {
            RecordSkinPerforation(part, inferredHole, petalFactor);
        }

        if (next != prev)
        {
            _integrity[idx] = next;
            if (part == AirframePartId.Fin && _finCount >= 2 && prev > 1e-6)
            {
                double ratio = next / prev;
                _finHalfIntegrity[0] = DeterministicMath.Clamp(_finHalfIntegrity[0] * ratio, 0.0, 1.0);
                _finHalfIntegrity[1] = DeterministicMath.Clamp(_finHalfIntegrity[1] * ratio, 0.0, 1.0);
            }
            else if (part == AirframePartId.Rudder && _finCount >= 2 && prev > 1e-6)
            {
                double ratio = next / prev;
                _rudderHalfIntegrity[0] = DeterministicMath.Clamp(_rudderHalfIntegrity[0] * ratio, 0.0, 1.0);
                _rudderHalfIntegrity[1] = DeterministicMath.Clamp(_rudderHalfIntegrity[1] * ratio, 0.0, 1.0);
            }
            _revision++;
        }

        // Control surfaces jam or go free when heavily damaged; structural panels detach at zero.
        if (AirframePartHierarchy.IsControlSurface(part))
        {
            if (next <= 0.12)
            {
                DetachPart(part);
            }
            else if (next <= 0.45 && !IsJammed(part) && !IsFreeFloating(part))
            {
                SetFreeFloating(part);
            }
        }
        else if (part != AirframePartId.Cockpit &&
                 part is not (AirframePartId.Engine0 or AirframePartId.Engine1 or
                              AirframePartId.Engine2 or AirframePartId.Engine3) &&
                 part is not (AirframePartId.FuelTankMain or AirframePartId.FuelTankWingL or
                              AirframePartId.FuelTankWingR) &&
                 next <= 0.05)
        {
            DetachPart(part);
        }
    }

    public void DetachPart(AirframePartId part)
    {
        uint cascade = _cascadeMasks[(int)part];
        uint added = cascade & ~_detachedMask;
        if (added == 0u)
        {
            return;
        }

        _detachedMask |= cascade;
        _jammedMask &= ~cascade;
        _freeMask &= ~cascade;
        for (int i = 0; i < AirframePartHierarchy.PartCount; i++)
        {
            if ((added & (1u << i)) != 0u)
            {
                _integrity[i] = 0.0;
            }
        }
        if ((added & AirframePartHierarchy.Mask(AirframePartId.Fin)) != 0u)
        {
            _finHalfIntegrity[0] = 0.0;
            _finHalfIntegrity[1] = 0.0;
        }
        if ((added & AirframePartHierarchy.Mask(AirframePartId.Rudder)) != 0u)
        {
            _rudderHalfIntegrity[0] = 0.0;
            _rudderHalfIntegrity[1] = 0.0;
        }
        ClearDetachedEngineFires(added);
        _revision++;
    }

    public void JamPart(AirframePartId part, double deflection)
    {
        uint bit = AirframePartHierarchy.Mask(part);
        if ((_detachedMask & bit) != 0u)
        {
            return;
        }
        double clamped = DeterministicMath.Clamp(deflection, -1.0, 1.0);
        if ((_jammedMask & bit) == 0u || DeterministicMath.Abs(_jammedDeflection[(int)part] - clamped) > 0.01)
        {
            _jammedMask |= bit;
            _freeMask &= ~bit;
            _jammedDeflection[(int)part] = clamped;
            _revision++;
        }
    }

    public void SetFreeFloating(AirframePartId part)
    {
        uint bit = AirframePartHierarchy.Mask(part);
        if ((_detachedMask & bit) != 0u || (_freeMask & bit) != 0u)
        {
            return;
        }
        _freeMask |= bit;
        _jammedMask &= ~bit;
        _revision++;
    }

    public void SetOverstress(double fraction)
    {
        _overstressFraction = DeterministicMath.Clamp(fraction, 0.0, 1.0);
    }

    public void AddOverstress(double delta)
    {
        if (delta <= 0.0)
        {
            return;
        }
        double next = DeterministicMath.Clamp(_overstressFraction + delta, 0.0, 1.0);
        if (next != _overstressFraction)
        {
            _overstressFraction = next;
            _revision++;
        }
    }

    public void AddFlutterFatigue(double delta)
    {
        if (delta <= 0.0)
        {
            return;
        }
        _flutterFatigue = DeterministicMath.Clamp(_flutterFatigue + delta, 0.0, 2.0);
    }

    public void DecayFlutterFatigue(double delta)
    {
        if (_flutterFatigue > 0.0 && delta > 0.0)
        {
            _flutterFatigue = DeterministicMath.Max(0.0, _flutterFatigue - delta);
        }
    }

    public void DamageEngineFluid(int engineIndex, double coolantLeakRate, double oilLeakRate)
    {
        if ((uint)engineIndex >= MaxEngines)
        {
            return;
        }
        if (coolantLeakRate > 0.0 && _engineCoolingType[engineIndex] == CoolingType.Liquid)
        {
            DamageEngineCoolantSite(engineIndex, CoolantBreachType.Radiator, coolantLeakRate);
        }
        if (oilLeakRate > 0.0 && _engineCoolingType[engineIndex] != CoolingType.Rocket)
        {
            DamageEngineOilSite(engineIndex, pressurizedCooler: true, oilLeakRate);
        }
    }

    public void PunctureTank(
        int zone, double holeAreaCm2, bool selfSealing, bool incendiary, ref DeterministicRandom rng,
        bool blastTear = false, bool pressurizedLine = false) =>
        PunctureTank(
            zone, holeAreaCm2, selfSealing, incendiary, ref rng,
            blastTear, pressurizedLine,
            caliberMm: blastTear ? 20.0 : (holeAreaCm2 >= 4.0 ? 20.0 : (holeAreaCm2 >= 1.5 ? 12.7 : 7.7)),
            projectileKind: incendiary
                ? (blastTear ? Combat.AmmunitionKind.HighExplosiveIncendiary : Combat.AmmunitionKind.ArmorPiercingIncendiary)
                : Combat.AmmunitionKind.Ball,
            isTracer: false,
            isExplosiveHit: blastTear);

    public void PunctureTank(
        int zone,
        double holeAreaCm2,
        bool selfSealing,
        bool incendiary,
        ref DeterministicRandom rng,
        bool blastTear,
        bool pressurizedLine,
        double caliberMm,
        Combat.AmmunitionKind projectileKind,
        bool isTracer,
        bool isExplosiveHit)
    {
        if ((uint)zone >= MaxFuelZones)
        {
            return;
        }
        _tankSelfSealing[zone] = selfSealing;
        _tankLeakAreaCm2[zone] = DeterministicMath.Clamp(_tankLeakAreaCm2[zone] + holeAreaCm2, 0.0, 35.0);
        _tankInitialHoleCm2[zone] = DeterministicMath.Clamp(_tankInitialHoleCm2[zone] + holeAreaCm2, 0.0, 35.0);
        if (holeAreaCm2 > 0.0)
        {
            _hasFuelZoneLeakedOrEmptied = true;
        }
        if (blastTear || holeAreaCm2 > 6.0)
        {
            _tankBlastTear[zone] = true;
        }
        if (pressurizedLine)
        {
            _tankPressurizedFeed[zone] = true;
        }
        if (_tankLeakAreaCm2[zone] > 0.0 && _tankFuelFraction[zone] > 0.0)
        {
            _burningMask |= (1u << (8 + zone));
        }

        // Spec 0159: Antoine ullage vapor-space explosion gate before external exit-hole fire ignition.
        bool exploded = TryTriggerUllageExplosion(
            zone, caliberMm, projectileKind, incendiary, isTracer, isExplosiveHit,
            selfSealing, blastTear || holeAreaCm2 > 6.0, ref rng);

        if (!exploded)
        {
            double ignitionChance = (isExplosiveHit && incendiary && caliberMm >= 18.0)
                ? 0.55
                : (incendiary ? 0.38 : (isTracer ? 0.16 : 0.06));
            if (_fuelType == FuelType.J2Kerosene)
            {
                ignitionChance *= 0.45;
            }
            if (selfSealing)
            {
                ignitionChance *= (holeAreaCm2 > 6.0 || blastTear) ? 0.45 : 0.14;
            }
            if (rng.NextDouble() < ignitionChance && _zoneFire[zone] < 0.25)
            {
                FireClass fireClass = pressurizedLine ? FireClass.PressurizedFuelLine : FireClass.FuelTank;
                IgniteZone(zone, pressurizedLine ? 0.55 : 0.35, fireClass);
            }
        }

        CheckHypergolicReactivity();
        _revision++;
    }

    public void IgniteZone(int zone, double initialIntensity = 0.4) =>
        IgniteZone(zone, initialIntensity, FireClass.FuelTank);

    public void IgniteZone(int zone, double initialIntensity, FireClass fireClass)
    {
        if ((uint)zone >= MaxFuelZones)
        {
            return;
        }
        double next = DeterministicMath.Clamp(DeterministicMath.Max(_zoneFire[zone], initialIntensity), 0.0, 1.0);
        if (next > 0.0)
        {
            bool newlyIgnited = _zoneFire[zone] <= 0.05;
            EnsureThermalsInitializedFromAmbient();
            _zoneFire[zone] = next;
            FireClass resolved = fireClass == FireClass.None ? FireClass.FuelTank : fireClass;
            if (_fireClass[MaxEngines + zone] == FireClass.None || resolved == FireClass.PressurizedFuelLine)
            {
                _fireClass[MaxEngines + zone] = resolved;
            }
            _burningMask |= (1u << zone);
            if (newlyIgnited)
            {
                _events |= AirframeDamageEventFlags.FireIgnited;
            }
            _revision++;
        }
    }

    public void IgniteEngine(int engineIndex, double initialIntensity = 0.45) =>
        IgniteEngine(engineIndex, initialIntensity, FireClass.EngineOilFuel);

    public void IgniteEngine(int engineIndex, double initialIntensity, FireClass fireClass)
    {
        if ((uint)engineIndex >= MaxEngines)
        {
            return;
        }
        if (IsDetached((AirframePartId)((int)AirframePartId.Engine0 + engineIndex)))
        {
            return;
        }
        double next = DeterministicMath.Clamp(
            DeterministicMath.Max(_engineFire[engineIndex], initialIntensity), 0.0, 1.0);
        if (next > 0.0)
        {
            bool newlyIgnited = _engineFire[engineIndex] <= 0.05;
            EnsureThermalsInitializedFromAmbient();
            _engineFire[engineIndex] = next;
            FireClass resolved = fireClass == FireClass.None ? FireClass.EngineOilFuel : fireClass;
            if (_fireClass[engineIndex] == FireClass.None || resolved is FireClass.PressurizedFuelLine or FireClass.Tailpipe)
            {
                _fireClass[engineIndex] = resolved;
            }
            _burningMask |= (1u << (3 + engineIndex));
            if (newlyIgnited)
            {
                _events |= AirframeDamageEventFlags.FireIgnited;
            }
            _revision++;
        }
    }

    public void DamagePilot(bool severe)
    {
        PilotCondition next = severe ? PilotCondition.Killed : PilotCondition.Wounded;
        if (next > _pilot)
        {
            _pilot = next;
            _revision++;
        }
    }

    /// <summary>Total fuel mass (kg) drained by tank leaks and fuel fires in the last <see cref="TickSystems"/> step.</summary>
    public double LastTickFuelLostKg => _lastTickFuelLostKg;

    public void TickSystems(double dt, bool extinguish, double remainingFuelKg = double.PositiveInfinity)
    {
        _lastTickFuelLostKg = 0.0;
        if (dt <= 0.0)
        {
            return;
        }

        bool hasTotalFuel = remainingFuelKg > 0.0;
        uint newBurning = 0u;
        for (int e = 0; e < _engineCount; e++)
        {
            if (_engineCoolantLeak[e] > 0.0 && _engineCoolant[e] > 0.0)
            {
                _engineCoolant[e] = DeterministicMath.Max(0.0, _engineCoolant[e] - _engineCoolantLeak[e] * dt);
            }
            if (_engineOilLeak[e] > 0.0 && _engineOil[e] > 0.0)
            {
                _engineOil[e] = DeterministicMath.Max(0.0, _engineOil[e] - _engineOilLeak[e] * dt);
            }

            if (_engineFire[e] > 0.0)
            {
                if (extinguish)
                {
                    _engineFire[e] = DeterministicMath.Max(0.0, _engineFire[e] - 0.85 * dt);
                }
                else if (hasTotalFuel || _engineOil[e] > 0.02)
                {
                    _engineFire[e] = DeterministicMath.Clamp(_engineFire[e] + 0.08 * dt, 0.0, 1.0);
                }
                else
                {
                    _engineFire[e] = DeterministicMath.Max(0.0, _engineFire[e] - 0.25 * dt);
                }

                if (_engineFire[e] > 0.05)
                {
                    newBurning |= (1u << (3 + e));
                    DamagePart((AirframePartId)((int)AirframePartId.Engine0 + e), _engineFire[e] * 0.03 * dt);
                    _engineFireExposure[e] += _engineFire[e] * dt;
                    double exp = _engineFireExposure[e];
                    if (exp >= 3.0)
                    {
                        StickEngineControls(e);
                    }
                    if (exp >= 5.0)
                    {
                        FailEquipment(EquipmentFailureFlags.Electrical | EquipmentFailureFlags.Radio);
                    }
                    int adjZone = AdjacentFuelZoneForEngine(e);
                    if (!extinguish && exp >= 6.0 && _zoneFire[adjZone] < 0.25)
                    {
                        IgniteZone(adjZone, 0.35, FireClass.FuelTank);
                        newBurning |= (1u << adjZone);
                    }
                    if (exp >= 8.0)
                    {
                        FailEquipment(EquipmentFailureFlags.Hydraulics);
                    }
                }
                else
                {
                    _engineFire[e] = 0.0;
                }
            }
        }

        for (int z = 0; z < MaxFuelZones; z++)
        {
            StepTankSelfSealing(z, dt);

            bool tankHasFuel = hasTotalFuel && _tankFuelFraction[z] > 0.0;
            if (tankHasFuel)
            {
                double zoneLossKgS = ZoneOrificeLeakKgPerSecond(z) + (_zoneFire[z] > 0.05 ? _zoneFire[z] * 2.5 : 0.0);
                if (zoneLossKgS > 0.0)
                {
                    _lastTickFuelLostKg += DrainZoneTanks(z, zoneLossKgS * dt);
                    RecomputeZoneTotalsFromTanks();
                    tankHasFuel = _tankFuelFraction[z] > 0.0;
                }
                if (tankHasFuel && _tankLeakAreaCm2[z] > 0.0 && ZoneLeakPressurePa(z) > 0.0)
                {
                    newBurning |= (1u << (8 + z));
                }
            }

            if (_zoneFire[z] > 0.0)
            {
                if (!tankHasFuel)
                {
                    // Starved fuel-fed fire decays quickly once tank/total fuel reaches 0.
                    _zoneFire[z] = DeterministicMath.Max(0.0, _zoneFire[z] - 0.65 * dt);
                }
                else if (extinguish)
                {
                    _zoneFire[z] = DeterministicMath.Max(0.0, _zoneFire[z] - 0.85 * dt);
                }
                else if (_tankLeakAreaCm2[z] > 0.5)
                {
                    _zoneFire[z] = DeterministicMath.Clamp(_zoneFire[z] + 0.14 * dt, 0.0, 1.0);
                }
                else
                {
                    _zoneFire[z] = DeterministicMath.Max(0.0, _zoneFire[z] - 0.12 * dt);
                }

                if (_zoneFire[z] > 0.05)
                {
                    newBurning |= (1u << z);
                    // Fire gradually burns adjacent structure and progressively fails onboard systems.
                    AirframePartId targetPart = z switch
                    {
                        1 => AirframePartId.WingInnerL,
                        2 => AirframePartId.WingInnerR,
                        _ => AirframePartId.FuselageCenter,
                    };
                    DamagePart(targetPart, _zoneFire[z] * 0.025 * dt);
                    _zoneFireExposure[z] += _zoneFire[z] * dt;
                    ApplyZoneFireEquipmentFailures(z, _zoneFireExposure[z]);
                }
                else
                {
                    _zoneFire[z] = 0.0;
                }
            }
        }

        if (newBurning != _burningMask)
        {
            _burningMask = newBurning;
            _revision++;
        }
    }

    private void ApplyZoneFireEquipmentFailures(int zone, double exposure)
    {
        if (zone == 0)
        {
            if (exposure >= 2.0) FailEquipment(EquipmentFailureFlags.CockpitSmoke);
            if (exposure >= 3.2) FailEquipment(EquipmentFailureFlags.Electrical | EquipmentFailureFlags.Radio);
            if (exposure >= 6.0) FailEquipment(EquipmentFailureFlags.Instruments);
            if (exposure >= 8.0) FailEquipment(EquipmentFailureFlags.Hydraulics);
            if (exposure >= 12.0)
            {
                SeverControlRun(ControlRunAxis.Elevator, bypassRedundancy: true);
                SeverControlRun(ControlRunAxis.Rudder, bypassRedundancy: true);
                FailEquipment(EquipmentFailureFlags.ControlCables);
            }
        }
        else if (zone == 1)
        {
            if (exposure >= 3.2) FailEquipment(EquipmentFailureFlags.GunsLeft);
            if (exposure >= 7.5) FailEquipment(EquipmentFailureFlags.Hydraulics);
            if (exposure >= 11.0) FailEquipment(EquipmentFailureFlags.Electrical);
        }
        else if (zone == 2)
        {
            if (exposure >= 3.2) FailEquipment(EquipmentFailureFlags.GunsRight);
            if (exposure >= 7.5) FailEquipment(EquipmentFailureFlags.Hydraulics);
            if (exposure >= 11.0) FailEquipment(EquipmentFailureFlags.Electrical);
        }
    }

    public double DerivedHealthFraction()
    {
        if (IsDestroyed)
        {
            return 0.0;
        }
        double minStruct = DeterministicMath.Min(
            _integrity[(int)AirframePartId.FuselageCenter],
            _integrity[(int)AirframePartId.FuselageRear]);
        double avgWing = 0.25 * (
            _integrity[(int)AirframePartId.WingInnerL] +
            _integrity[(int)AirframePartId.WingOuterL] +
            _integrity[(int)AirframePartId.WingInnerR] +
            _integrity[(int)AirframePartId.WingOuterR]);
        double frac = DeterministicMath.Clamp(0.55 * minStruct + 0.45 * avgWing, 0.05, 1.0);
        return frac;
    }

    /// <summary>Projects 32-part state onto the legacy <see cref="DamageModel"/> adapter.</summary>
    public void ProjectToLegacy(DamageModel legacy, double remainingFuelKg = double.PositiveInfinity)
    {
        double maxEngDmg = 0.0;
        for (int e = 0; e < _engineCount; e++)
        {
            double partDmg = 1.0 - _integrity[(int)AirframePartId.Engine0 + e];
            double fluidDmg = DeterministicMath.Max(1.0 - _engineCoolant[e], 1.0 - _engineOil[e]) * 0.65;
            double combined = DeterministicMath.Clamp(DeterministicMath.Max(partDmg, fluidDmg), 0.0, 1.0);
            if (combined > maxEngDmg)
            {
                maxEngDmg = combined;
            }
        }

        double ctrlDmg = 0.0;
        ctrlDmg = DeterministicMath.Max(ctrlDmg, 1.0 - _integrity[(int)AirframePartId.AileronL]);
        ctrlDmg = DeterministicMath.Max(ctrlDmg, 1.0 - _integrity[(int)AirframePartId.AileronR]);
        ctrlDmg = DeterministicMath.Max(ctrlDmg, 1.0 - _integrity[(int)AirframePartId.ElevatorL]);
        ctrlDmg = DeterministicMath.Max(ctrlDmg, 1.0 - _integrity[(int)AirframePartId.ElevatorR]);
        ctrlDmg = DeterministicMath.Max(ctrlDmg, 1.0 - _integrity[(int)AirframePartId.Rudder]);

        double fuelDmg = 0.0;
        if (remainingFuelKg > 0.0)
        {
            for (int z = 0; z < MaxFuelZones; z++)
            {
                if (_tankFuelFraction[z] <= 0.0)
                {
                    continue;
                }
                double zoneDmg = DeterministicMath.Clamp(_tankLeakAreaCm2[z] / 12.0, 0.0, 1.0);
                if (zoneDmg > fuelDmg)
                {
                    fuelDmg = zoneDmg;
                }
            }
        }

        legacy.SetComponents(maxEngDmg, ctrlDmg, fuelDmg);
        legacy.SetFuelLeakKgPerSecond(EffectiveFuelLeakKgPerSecond(remainingFuelKg));
        // Bidirectional projection (Spec 0159): unlatches Damage.Fire cleanly to 0.0 on extinguishment.
        legacy.SetFire(MaxFireIntensity());
    }

    /// <summary>Packs compact 4-bit integrities and bitmasks into a wire frame (ADR-0020).</summary>
    public void CopyPartNibbles(Span<byte> dest16)
    {
        for (int i = 0; i < 16; i++)
        {
            int lo = (int)(DeterministicMath.Clamp(_integrity[i * 2], 0.0, 1.0) * 15.0 + 0.5);
            int hi = (int)(DeterministicMath.Clamp(_integrity[i * 2 + 1], 0.0, 1.0) * 15.0 + 0.5);
            dest16[i] = (byte)((lo & 0x0F) | ((hi & 0x0F) << 4));
        }
    }

    /// <summary>Applies authoritative wire masks and 4-bit part integrities from the server.</summary>
    public void ApplyWireState(
        uint detachedMask,
        uint jammedMask,
        uint freeMask,
        uint burningMask,
        PilotCondition pilot,
        double overstressFraction,
        ReadOnlySpan<byte> partNibbles16,
        ReadOnlySpan<byte> engineFluidBytes4,
        EquipmentFailureFlags equipmentFailures = EquipmentFailureFlags.None)
    {
        _detachedMask = detachedMask;
        _jammedMask = jammedMask;
        _freeMask = freeMask;
        _burningMask = burningMask;
        _equipmentFailures = equipmentFailures;
        _pilot = pilot;
        _overstressFraction = DeterministicMath.Clamp(overstressFraction, 0.0, 1.0);

        for (int i = 0; i < 16 && i < partNibbles16.Length; i++)
        {
            byte packed = partNibbles16[i];
            _integrity[i * 2] = (packed & 0x0F) / 15.0;
            _integrity[i * 2 + 1] = ((packed >> 4) & 0x0F) / 15.0;
            if ((_detachedMask & (1u << (i * 2))) != 0u)
            {
                _integrity[i * 2] = 0.0;
            }
            if ((_detachedMask & (1u << (i * 2 + 1))) != 0u)
            {
                _integrity[i * 2 + 1] = 0.0;
            }
        }
        _finHalfIntegrity[0] = _integrity[(int)AirframePartId.Fin];
        _finHalfIntegrity[1] = _integrity[(int)AirframePartId.Fin];
        _rudderHalfIntegrity[0] = _integrity[(int)AirframePartId.Rudder];
        _rudderHalfIntegrity[1] = _integrity[(int)AirframePartId.Rudder];

        for (int e = 0; e < _engineCount && e < engineFluidBytes4.Length; e++)
        {
            byte fluid = engineFluidBytes4[e];
            _engineCoolant[e] = (fluid & 0x0F) / 15.0;
            _engineOil[e] = ((fluid >> 4) & 0x0F) / 15.0;
        }

        for (int z = 0; z < MaxFuelZones; z++)
        {
            if ((_burningMask & (1u << z)) != 0u)
            {
                if (_zoneFire[z] < 0.5)
                {
                    _zoneFire[z] = 0.65;
                }
            }
            else
            {
                _zoneFire[z] = 0.0;
            }
        }
        for (int e = 0; e < MaxEngines; e++)
        {
            if ((_burningMask & (1u << (3 + e))) != 0u)
            {
                if (_engineFire[e] < 0.5)
                {
                    _engineFire[e] = 0.65;
                }
            }
            else
            {
                _engineFire[e] = 0.0;
            }
        }

        _revision++;
    }

    public void PackEngineFluidBytes(Span<byte> dest4)
    {
        for (int e = 0; e < MaxEngines; e++)
        {
            int c = (int)(DeterministicMath.Clamp(_engineCoolant[e], 0.0, 1.0) * 15.0 + 0.5);
            int o = (int)(DeterministicMath.Clamp(_engineOil[e], 0.0, 1.0) * 15.0 + 0.5);
            dest4[e] = (byte)((c & 0x0F) | ((o & 0x0F) << 4));
        }
    }
}
