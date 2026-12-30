using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Aircraft;

public sealed partial class AirframeDamageState
{
    public const int MaxFireSlots = MaxEngines + MaxFuelZones; // 0..3 engines, 4..6 fuel zones
    public const int MaxAmmoBanks = 3; // 0=Left wing, 1=Right wing, 2=Nose
    public const double DefaultAmbientTempC = 15.0;

    // Preallocated Spec 0159 fire, thermal, firewall, cockpit, ammo, fabric, and extinguisher state (0 B/tick).
    private readonly FireClass[] _fireClass = new FireClass[MaxFireSlots];
    private readonly double[] _sparTempC = { DefaultAmbientTempC, DefaultAmbientTempC };
    private readonly double[] _sparMaxTempC = { DefaultAmbientTempC, DefaultAmbientTempC };
    private readonly double[] _firewallIntegrity = { 1.0, 1.0, 1.0, 1.0 };
    private readonly double[] _firewallTempC = { DefaultAmbientTempC, DefaultAmbientTempC, DefaultAmbientTempC, DefaultAmbientTempC };
    private double _cockpitTempC = DefaultAmbientTempC;
    private readonly double[] _ammoTempC = { DefaultAmbientTempC, DefaultAmbientTempC, DefaultAmbientTempC };
    private readonly double[] _ammoCookOffTimer = new double[MaxAmmoBanks];
    private readonly int[] _pendingAmmoCookOff = new int[MaxAmmoBanks];
    private readonly byte[] _extinguisherCharges = new byte[MaxEngines];
    private readonly double[] _extinguisherActiveSec = new double[MaxEngines];
    private readonly double[] _fabricBurnFraction = new double[2];
    private readonly double[] _fabricTempC = { DefaultAmbientTempC, DefaultAmbientTempC };
    private readonly double[] _oilMistIgnitionAccum = new double[MaxEngines];
    private readonly AirframePartId[] _engineAttachmentPart =
    {
        AirframePartId.FuselageFront,
        AirframePartId.FuselageFront,
        AirframePartId.FuselageFront,
        AirframePartId.FuselageFront,
    };

    private ExtinguisherType _extinguisherType = ExtinguisherType.None;
    private byte _initialExtinguisherCharges;
    private bool _hasUllageInerting;
    private AmmoPropellantType _ammoPropellantType = AmmoPropellantType.Nitrocellulose;
    private bool _deltaDrevesina;
    private bool _hasFabricSkin;
    private double _ambientPressureKpa = AirframeFireModel.SeaLevelPressureKpa;
    private double _ambientTempC = DefaultAmbientTempC;
    private bool _fireThermalStateDirty;
    private bool _hasWeaponSystemBound;

    /// <summary>Configured chemical engine-bay extinguisher type (Spec 0159).</summary>
    public ExtinguisherType ExtinguisherType => _extinguisherType;

    /// <summary>Initial finite extinguisher bottle count per engine.</summary>
    public byte InitialExtinguisherCharges => _initialExtinguisherCharges;

    /// <summary>True on late Soviet aircraft equipped with exhaust-gas tank ullage inerting (-85% ullage blast risk).</summary>
    public bool HasUllageInerting => _hasUllageInerting;

    /// <summary>Ammunition propellant chemistry governing thermal cook-off threshold (165 °C cordite / 185 °C NC).</summary>
    public AmmoPropellantType AmmoPropellantType => _ammoPropellantType;

    /// <summary>True on Lavochkin delta-drevesina wood-monocoque airframes (1.5× slower pyrolysis).</summary>
    public bool DeltaDrevesina => _deltaDrevesina;

    /// <summary>True on fabric-over-lattice airframes (Wellington, Hurricane, Po-2).</summary>
    public bool HasFabricSkin => _hasFabricSkin;

    /// <summary>Ambient static pressure (kPa) updated per step for Antoine ullage vapor calculations.</summary>
    public double AmbientPressureKpa
    {
        get => _ambientPressureKpa;
        set => _ambientPressureKpa = double.IsFinite(value)
            ? DeterministicMath.Clamp(value, 5.0, 120.0)
            : AirframeFireModel.SeaLevelPressureKpa;
    }

    /// <summary>Ambient outside air temperature (°C) updated per step for thermal ODE equilibrium.</summary>
    public double AmbientTempC
    {
        get => _ambientTempC;
        set => _ambientTempC = double.IsFinite(value)
            ? DeterministicMath.Clamp(value, -70.0, 55.0)
            : DefaultAmbientTempC;
    }

    /// <summary>True when attached to an <see cref="AircraftSimulator"/> that drains live ammo from <see cref="WeaponSystem"/>.</summary>
    internal bool HasWeaponSystemBound
    {
        get => _hasWeaponSystemBound;
        set => _hasWeaponSystemBound = value;
    }

    /// <summary>Structural host part (<c>FuselageFront</c>, <c>WingInnerL</c>, or <c>WingInnerR</c>) for engine <paramref name="engineIndex"/>.</summary>
    public AirframePartId EngineAttachmentPart(int engineIndex) =>
        (uint)engineIndex < MaxEngines ? _engineAttachmentPart[engineIndex] : AirframePartId.FuselageFront;

    /// <summary>Active fire class on engine bay <paramref name="engineIndex"/> (0..3).</summary>
    public FireClass EngineFireClassAt(int engineIndex) =>
        (uint)engineIndex < MaxEngines ? _fireClass[engineIndex] : FireClass.None;

    /// <summary>Active fire class on fuel zone <paramref name="zone"/> (0=Main, 1=WingL, 2=WingR).</summary>
    public FireClass ZoneFireClassAt(int zone) =>
        (uint)zone < MaxFuelZones ? _fireClass[MaxEngines + zone] : FireClass.None;

    /// <summary>Current lumped-capacitance wing spar temperature (°C) for side (0=L, 1=R).</summary>
    public double SparTemperatureC(int side) =>
        (uint)side < 2u ? (_fireThermalStateDirty ? _sparTempC[side] : _ambientTempC) : _ambientTempC;

    /// <summary>Peak historical wing spar temperature (°C) for side (0=L, 1=R) governing irreversible 2024-T3 overaging.</summary>
    public double SparMaxTemperatureC(int side) =>
        (uint)side < 2u ? (_fireThermalStateDirty ? _sparMaxTempC[side] : _ambientTempC) : _ambientTempC;

    /// <summary>Remaining steel/asbestos firewall integrity (0..1) behind engine <paramref name="engineIndex"/>.</summary>
    public double FirewallIntegrityAt(int engineIndex) =>
        (uint)engineIndex < MaxEngines ? _firewallIntegrity[engineIndex] : 1.0;

    /// <summary>Current firewall temperature (°C) behind engine <paramref name="engineIndex"/>.</summary>
    public double FirewallTemperatureC(int engineIndex) =>
        (uint)engineIndex < MaxEngines ? (_fireThermalStateDirty ? _firewallTempC[engineIndex] : _ambientTempC) : _ambientTempC;

    /// <summary>Current cockpit interior air temperature (°C) driving pilot thermal wounding and lethality.</summary>
    public double CockpitTemperatureC => _fireThermalStateDirty ? _cockpitTempC : _ambientTempC;

    /// <summary>Current ammunition bay temperature (°C) for bank (0=Left wing, 1=Right wing, 2=Nose).</summary>
    public double AmmoBankTemperatureC(int bank) =>
        (uint)bank < MaxAmmoBanks ? (_fireThermalStateDirty ? _ammoTempC[bank] : _ambientTempC) : _ambientTempC;

    /// <summary>Remaining finite chemical extinguisher charges on engine <paramref name="engineIndex"/>.</summary>
    public byte EngineExtinguisherChargesAt(int engineIndex) =>
        (uint)engineIndex < MaxEngines ? _extinguisherCharges[engineIndex] : (byte)0;

    /// <summary>Remaining active chemical extinguisher burst duration (s) on engine <paramref name="engineIndex"/>.</summary>
    public double EngineExtinguisherActiveSecondsAt(int engineIndex) =>
        (uint)engineIndex < MaxEngines ? _extinguisherActiveSec[engineIndex] : 0.0;

    /// <summary>Bitmask (bits 0..3) of engines currently discharging chemical extinguishing agent.</summary>
    public byte EngineExtinguisherActiveMask
    {
        get
        {
            byte mask = 0;
            for (int e = 0; e < _engineCount; e++)
            {
                if (_extinguisherActiveSec[e] > 0.0)
                {
                    mask |= (byte)(1 << e);
                }
            }
            return mask;
        }
    }

    /// <summary>Burned-off fabric skin fraction (0..1) on wing side (0=L, 1=R) for <see cref="StructuralArchetype.GeodeticFabric"/> airframes.</summary>
    public double FabricBurnFraction(int side) =>
        (uint)side < 2u ? _fabricBurnFraction[side] : 0.0;

    /// <summary>Consumes the number of staggered ammunition cook-off rounds queued for <paramref name="bank"/> (0=L, 1=R, 2=Nose).</summary>
    public int ConsumePendingAmmoCookOffRounds(int bank)
    {
        if ((uint)bank >= MaxAmmoBanks)
        {
            return 0;
        }
        int count = _pendingAmmoCookOff[bank];
        _pendingAmmoCookOff[bank] = 0;
        return count;
    }

    private bool FireAndThermalsAreIntact
    {
        get
        {
            if (_fireThermalStateDirty)
            {
                return false;
            }
            for (int i = 0; i < MaxFireSlots; i++)
            {
                if (_fireClass[i] != FireClass.None)
                {
                    return false;
                }
            }
            for (int e = 0; e < _engineCount; e++)
            {
                if (_firewallIntegrity[e] < 1.0 || _extinguisherActiveSec[e] > 0.0
                    || _extinguisherCharges[e] < _initialExtinguisherCharges)
                {
                    return false;
                }
            }
            return _fabricBurnFraction[0] == 0.0 && _fabricBurnFraction[1] == 0.0;
        }
    }

    private void ConfigureFireAndCountermeasures(AircraftDefinition definition, AirframeHitboxLayout layout)
    {
        _extinguisherType = definition.ExtinguisherType;
        _initialExtinguisherCharges = (byte)System.Math.Clamp(definition.ExtinguisherCharges, 0, 8);
        if (_extinguisherType == ExtinguisherType.None)
        {
            _initialExtinguisherCharges = 0;
        }
        _hasUllageInerting = definition.HasUllageInerting;
        _ammoPropellantType = definition.AmmoPropellantType;
        _deltaDrevesina = definition.DeltaDrevesina;
        _hasFabricSkin = definition.StructuralArchetype == StructuralArchetype.GeodeticFabric;

        double fuseHalfY = AirframePartHierarchy.ResolveFuselageHalfWidthY(layout);
        EngineDefinition[] engines = definition.EngineUnits;
        int count = System.Math.Min(engines.Length, MaxEngines);
        for (int e = 0; e < MaxEngines; e++)
        {
            _engineAttachmentPart[e] = e < count
                ? (AirframePartHierarchy.EngineHostWing(engines[e], fuseHalfY) ?? AirframePartId.FuselageFront)
                : AirframePartId.FuselageFront;
            _extinguisherCharges[e] = e < count ? _initialExtinguisherCharges : (byte)0;
            _extinguisherActiveSec[e] = 0.0;
        }
    }

    private void ResetFireAndThermals()
    {
        for (int i = 0; i < MaxFireSlots; i++)
        {
            _fireClass[i] = FireClass.None;
        }
        for (int s = 0; s < 2; s++)
        {
            _sparTempC[s] = _ambientTempC;
            _sparMaxTempC[s] = _ambientTempC;
            _fabricBurnFraction[s] = 0.0;
            _fabricTempC[s] = _ambientTempC;
        }
        for (int e = 0; e < MaxEngines; e++)
        {
            _firewallIntegrity[e] = 1.0;
            _firewallTempC[e] = _ambientTempC;
            _extinguisherCharges[e] = e < _engineCount ? _initialExtinguisherCharges : (byte)0;
            _extinguisherActiveSec[e] = 0.0;
            _oilMistIgnitionAccum[e] = 0.0;
        }
        for (int b = 0; b < MaxAmmoBanks; b++)
        {
            _ammoTempC[b] = _ambientTempC;
            _ammoCookOffTimer[b] = 0.0;
            _pendingAmmoCookOff[b] = 0;
        }
        _cockpitTempC = _ambientTempC;
        _fireThermalStateDirty = false;
    }

    private void EnsureThermalsInitializedFromAmbient()
    {
        if (_fireThermalStateDirty)
        {
            return;
        }

        _fireThermalStateDirty = true;
        double t = _ambientTempC;
        _sparTempC[0] = t;
        _sparTempC[1] = t;
        _sparMaxTempC[0] = t;
        _sparMaxTempC[1] = t;
        _fabricTempC[0] = t;
        _fabricTempC[1] = t;
        for (int e = 0; e < MaxEngines; e++)
        {
            _firewallTempC[e] = t;
        }
        for (int b = 0; b < MaxAmmoBanks; b++)
        {
            _ammoTempC[b] = t;
        }
        _cockpitTempC = t;
    }

    /// <summary>
    /// Manually triggers one finite extinguisher bottle on engine <paramref name="engineIndex"/>.
    /// Returns false when the aircraft carries no extinguisher, the bottle is already discharging,
    /// the engine is detached, or all charges are depleted.
    /// </summary>
    public bool TriggerEngineExtinguisher(int engineIndex)
    {
        if ((uint)engineIndex >= (uint)_engineCount
            || _extinguisherType == ExtinguisherType.None
            || _extinguisherCharges[engineIndex] == 0
            || _extinguisherActiveSec[engineIndex] > 0.0
            || IsDetached((AirframePartId)((int)AirframePartId.Engine0 + engineIndex)))
        {
            return false;
        }

        double duration = AirframeFireModel.ExtinguisherBurstDurationSeconds(_extinguisherType);
        if (duration <= 0.0)
        {
            return false;
        }

        EnsureThermalsInitializedFromAmbient();
        _extinguisherCharges[engineIndex]--;
        _extinguisherActiveSec[engineIndex] = duration;
        _revision++;
        return true;
    }

    /// <summary>
    /// Directly extinguishes an engine fire (test/internal helper) and clears its active fire class &amp; mask bit.
    /// </summary>
    public void ClearEngineFire(int engineIndex)
    {
        if ((uint)engineIndex >= MaxEngines)
        {
            return;
        }
        bool changed = _engineFire[engineIndex] > 0.0 || _fireClass[engineIndex] != FireClass.None;
        _engineFire[engineIndex] = 0.0;
        _fireClass[engineIndex] = FireClass.None;
        _burningMask &= ~(1u << (3 + engineIndex));
        if (changed)
        {
            _revision++;
        }
    }

    /// <summary>
    /// Directly extinguishes a fuel-zone fire (test/internal helper) and clears its active fire class &amp; mask bit.
    /// </summary>
    public void ClearZoneFire(int zone)
    {
        if ((uint)zone >= MaxFuelZones)
        {
            return;
        }
        bool changed = _zoneFire[zone] > 0.0 || _fireClass[MaxEngines + zone] != FireClass.None;
        _zoneFire[zone] = 0.0;
        _fireClass[MaxEngines + zone] = FireClass.None;
        _burningMask &= ~(1u << zone);
        if (changed)
        {
            _revision++;
        }
    }

    /// <summary>Updates spar thermal temperature and recomputes <c>k_T</c> for side (0=L, 1=R).</summary>
    private void ApplySparTemperature(int side, double nextTempC)
    {
        double clamped = DeterministicMath.Clamp(nextTempC, -70.0, 850.0);
        _sparTempC[side] = clamped;
        if (clamped > _sparMaxTempC[side])
        {
            _sparMaxTempC[side] = clamped;
        }
        double kT = AirframeFireModel.ComputeThermalStrengthRetention(
            _structuralArchetype, _sparTempC[side], _sparMaxTempC[side]);
        SetSparThermalStrengthFactor(side, kT);
    }

    /// <summary>Returns the adjacent fuel zone index for engine <paramref name="engineIndex"/> (never teleports wing engines to Zone 0).</summary>
    public int AdjacentFuelZoneForEngine(int engineIndex)
    {
        AirframePartId host = EngineAttachmentPart(engineIndex);
        return host switch
        {
            AirframePartId.WingInnerL => 1,
            AirframePartId.WingInnerR => 2,
            _ => 0,
        };
    }

    /// <summary>
    /// Evaluates Antoine vapor-space ullage explosion physics on ballistic penetration of tank <paramref name="zone"/> (Spec 0159).
    /// Returns true if an ullage explosion occurred (emitting <see cref="AirframeDamageEventFlags.FuelTankUllageExplosion"/>
    /// and detaching the hosting wing panel or fuselage center).
    /// </summary>
    internal bool TryTriggerUllageExplosion(
        int zone,
        double caliberMm,
        AmmunitionKind projectileKind,
        bool incendiary,
        bool isTracer,
        bool isExplosiveHit,
        bool selfSealing,
        bool blastTear,
        ref DeterministicRandom rng)
    {
        if ((uint)zone >= MaxFuelZones)
        {
            return false;
        }

        AirframePartId hostPart = zone switch
        {
            1 => AirframePartId.WingInnerL,
            2 => AirframePartId.WingInnerR,
            _ => AirframePartId.FuselageCenter,
        };
        if (IsDetached(hostPart))
        {
            return false;
        }

        double thermalFactor = AirframeFireModel.ProjectileUllageThermalFactor(
            projectileKind, caliberMm, incendiary, isTracer, isExplosiveHit);
        bool smallCaliberSeal = selfSealing && !blastTear && caliberMm <= 14.0;
        double prob = AirframeFireModel.ComputeUllageExplosionProbability(
            _fuelType,
            _tankFuelFraction[zone],
            _fuelTempC,
            _ambientPressureKpa,
            thermalFactor,
            _hasUllageInerting,
            smallCaliberSeal);
        if (prob <= 0.0 || rng.NextDouble() >= prob)
        {
            return false;
        }

        EnsureThermalsInitializedFromAmbient();
        _events |= AirframeDamageEventFlags.FuelTankUllageExplosion;
        IgniteZone(zone, 0.95, FireClass.FuelTank);
        DetachPart(hostPart);
        _revision++;
        return true;
    }

    /// <summary>
    /// Accumulates pressurized oil-mist ignition risk on hot exhaust manifolds (600–850 °C)
    /// or jet hot sections (&gt; 450 °C) and ignites <see cref="FireClass.EngineOilFuel"/> once reached (Spec 0159).
    /// </summary>
    internal void StepOilMistExhaustIgnition(
        int engineIndex, double dt, double exhaustTempC, double oilPressurePsi)
    {
        if ((uint)engineIndex >= (uint)_engineCount || dt <= 0.0)
        {
            return;
        }
        if (_engineFire[engineIndex] > 0.05
            || IsDetached((AirframePartId)((int)AirframePartId.Engine0 + engineIndex)))
        {
            _oilMistIgnitionAccum[engineIndex] = 0.0;
            return;
        }

        double hotThresholdC = _engineCoolingType[engineIndex] == CoolingType.AxialJet ? 450.0 : 600.0;
        bool activePressurizedSpray = _oilPressurizedSiteLeak[engineIndex]
            && _engineOilLeak[engineIndex] >= 0.015
            && _engineOil[engineIndex] > 0.02
            && oilPressurePsi >= 15.0
            && exhaustTempC >= hotThresholdC;

        if (!activePressurizedSpray)
        {
            if (_oilMistIgnitionAccum[engineIndex] > 0.0)
            {
                _oilMistIgnitionAccum[engineIndex] = DeterministicMath.Max(
                    0.0, _oilMistIgnitionAccum[engineIndex] - 0.05 * dt);
            }
            return;
        }

        double tempFactor = 0.25 + 0.75 * DeterministicMath.Clamp((exhaustTempC - hotThresholdC) / 250.0, 0.0, 1.0);
        double pressureFactor = DeterministicMath.Clamp(oilPressurePsi / 60.0, 0.25, 1.5);
        _oilMistIgnitionAccum[engineIndex] += _engineOilLeak[engineIndex] * tempFactor * pressureFactor * dt;
        if (_oilMistIgnitionAccum[engineIndex] >= 0.45)
        {
            _oilMistIgnitionAccum[engineIndex] = 0.0;
            IgniteEngine(engineIndex, 0.45, FireClass.EngineOilFuel);
        }
    }

    /// <summary>Detaches an engine's active fire/extinguisher state when its structural part detaches.</summary>
    private void ClearDetachedEngineFires(uint addedDetachedMask)
    {
        for (int e = 0; e < _engineCount; e++)
        {
            if ((addedDetachedMask & (1u << ((int)AirframePartId.Engine0 + e))) != 0u)
            {
                _engineFire[e] = 0.0;
                _fireClass[e] = FireClass.None;
                _extinguisherActiveSec[e] = 0.0;
                _burningMask &= ~(1u << (3 + e));
            }
        }
    }
}
