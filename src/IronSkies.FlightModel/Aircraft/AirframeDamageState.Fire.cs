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
    private bool _isWw1Era;
    private double _ambientPressureKpa = AirframeFireModel.SeaLevelPressureKpa;
    private double _ambientTempC = DefaultAmbientTempC;
    private bool _fireThermalStateDirty;
    private bool _prevExtinguishPressed;
    private byte _prevEngineExtinguishMask;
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
        _isWw1Era = definition.Era == AircraftEra.Ww1;
        _hasFabricSkin = definition.StructuralArchetype == StructuralArchetype.GeodeticFabric || _isWw1Era;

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
        _prevExtinguishPressed = false;
        _prevEngineExtinguishMask = 0;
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
        RaiseEvent(AirframeDamageEventFlags.FuelTankUllageExplosion);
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
        double effectiveSpray = DeterministicMath.Min(_engineOilLeak[engineIndex], 0.08);
        _oilMistIgnitionAccum[engineIndex] += effectiveSpray * tempFactor * pressureFactor * dt;
        if (_oilMistIgnitionAccum[engineIndex] >= 0.45)
        {
            _oilMistIgnitionAccum[engineIndex] = 0.0;
            IgniteEngine(engineIndex, 0.45, FireClass.EngineOilFuel);
        }
    }

    /// <summary>
    /// Advances all fluid leaks, chemical extinguisher discharges, multi-zone fire intensity ODEs,
    /// lumped-capacitance wing spar / fabric / firewall / cockpit / ammo thermal ODEs, and spatial
    /// adjacency propagation for one fixed timestep <paramref name="dt"/> (Spec 0159; zero allocations).
    /// </summary>
    public void StepFireAndThermals(double dt, in FireFlightContext ctx)
    {
        _lastTickFuelLostKg = 0.0;
        if (dt <= 0.0)
        {
            return;
        }

        if (double.IsFinite(ctx.AmbientPressurePa) && ctx.AmbientPressurePa > 0.0)
        {
            _ambientPressureKpa = DeterministicMath.Clamp(ctx.AmbientPressurePa * 0.001, 5.0, 120.0);
        }
        if (double.IsFinite(ctx.AmbientTempC))
        {
            _ambientTempC = DeterministicMath.Clamp(ctx.AmbientTempC, -70.0, 55.0);
        }

        // Edge-triggered finite chemical extinguisher actuation (fighters with 0 bottles are strict no-ops).
        byte newlyRequestedMask = (byte)(ctx.EngineExtinguishMask & ~_prevEngineExtinguishMask);
        _prevEngineExtinguishMask = ctx.EngineExtinguishMask;
        for (int e = 0; e < _engineCount; e++)
        {
            if ((newlyRequestedMask & (1 << e)) != 0)
            {
                TriggerEngineExtinguisher(e);
            }
        }

        bool extinguishRising = ctx.ExtinguishPressed && !_prevExtinguishPressed;
        _prevExtinguishPressed = ctx.ExtinguishPressed;
        if (extinguishRising && _extinguisherType != ExtinguisherType.None)
        {
            for (int e = 0; e < _engineCount; e++)
            {
                if (_engineFire[e] > 0.05 && _extinguisherCharges[e] > 0 && _extinguisherActiveSec[e] <= 0.0)
                {
                    TriggerEngineExtinguisher(e);
                    break;
                }
            }
        }

        bool hasTotalFuel = ctx.RemainingFuelKg > 0.0;
        bool allEnginesFuelCut = true;
        for (int e = 0; e < _engineCount; e++)
        {
            if (!ctx.IsEngineFuelCut(e))
            {
                allEnginesFuelCut = false;
                break;
            }
        }

        double phiO2 = AirframeFireModel.ComputeOxygenFactor(ctx.AmbientPressurePa);
        uint newBurning = 0u;

        // 1. Engine fluid leaks, hot-exhaust oil-mist ignition, engine-bay fire ODE, and steel firewalls.
        double engFeed0 = 0.0, engFeed1 = 0.0, engFeed2 = 0.0, engFeed3 = 0.0;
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

            if (IsDetached((AirframePartId)((int)AirframePartId.Engine0 + e)))
            {
                _engineFire[e] = 0.0;
                _fireClass[e] = FireClass.None;
                _extinguisherActiveSec[e] = 0.0;
                continue;
            }

            StepOilMistExhaustIgnition(e, dt, ctx.ExhaustTempCAt(e), ctx.OilPressurePsiAt(e));

            double activeAgentSec = _extinguisherActiveSec[e];
            if (activeAgentSec > 0.0)
            {
                _extinguisherActiveSec[e] = DeterministicMath.Max(0.0, activeAgentSec - dt);
            }

            if (_engineFire[e] > 0.0)
            {
                EnsureThermalsInitializedFromAmbient();
                FireClass fc = _fireClass[e] == FireClass.None ? FireClass.EngineOilFuel : _fireClass[e];
                bool isDirectThrust = _engineCoolingType[e] is CoolingType.AxialJet or CoolingType.Rocket;
                bool feathered = ctx.IsEngineFeathered(e);
                bool fuelCut = ctx.IsEngineFuelCut(e);
                bool windmilling = ctx.IsEngineWindmilling(e);
                double cowlOpen = ctx.CowlOpenAt(e);

                double fFuel = ComputeEngineFireFuelFeed(e, fc, hasTotalFuel, fuelCut, feathered, windmilling, isDirectThrust);
                if (e == 0) engFeed0 = fFuel;
                else if (e == 1) engFeed1 = fFuel;
                else if (e == 2) engFeed2 = fFuel;
                else engFeed3 = fFuel;

                double phiAir = AirframeFireModel.ComputeEngineAirflowFactor(cowlOpen, ctx.IasMs, feathered);
                double growthCoeff = fc == FireClass.PressurizedFuelLine ? 0.24 : 0.16;
                double growth = growthCoeff * phiO2 * DeterministicMath.Clamp(phiAir, 0.25, 1.80)
                    * fFuel * (1.0 - 0.15 * _engineFire[e]);
                double damp = fFuel > 0.15 ? 0.055 * _engineFire[e] : 0.0;
                double starveDecay = fFuel <= 0.15
                    ? ((fc == FireClass.PressurizedFuelLine ? 0.20 : 0.14) * (1.0 - fFuel / 0.15) + 0.03)
                    : 0.0;

                double blowoutRate = 0.0;
                if (AirframeFireModel.CanBlowOutByDive(fc, fFuel, cowlOpen))
                {
                    double vBlow = AirframeFireModel.ComputeBlowoutSpeedMs(fFuel);
                    if (ctx.IasMs >= vBlow)
                    {
                        blowoutRate = 0.35 + 0.015 * (ctx.IasMs - vBlow);
                    }
                }

                double agentRate = 0.0;
                if (activeAgentSec > 0.0)
                {
                    double eta = AirframeFireModel.ComputeExtinguisherEffectiveness(
                        _extinguisherType, cowlOpen, ctx.IasMs, fuelCut, feathered, isDirectThrust);
                    agentRate = 0.72 * eta;
                }

                double nextI = DeterministicMath.Clamp(
                    _engineFire[e] + (growth - damp - starveDecay - blowoutRate - agentRate) * dt, 0.0, 1.0);
                if (nextI <= 0.05)
                {
                    _engineFire[e] = 0.0;
                    _fireClass[e] = FireClass.None;
                    if (agentRate > 0.0 && agentRate >= blowoutRate)
                    {
                        RaiseEvent(AirframeDamageEventFlags.FireExtinguishedByAgent);
                    }
                    else if (blowoutRate > 0.0)
                    {
                        RaiseEvent(AirframeDamageEventFlags.FireExtinguishedByBlowout);
                    }
                    _revision++;
                }
                else
                {
                    _engineFire[e] = nextI;
                    newBurning |= (1u << (3 + e));
                    DamagePart((AirframePartId)((int)AirframePartId.Engine0 + e), nextI * 0.020 * dt);
                    _engineFireExposure[e] += nextI * dt;
                    double exp = _engineFireExposure[e];
                    if (exp >= 3.0)
                    {
                        StickEngineControls(e);
                    }
                    if (exp >= 5.0)
                    {
                        FailEquipment(EquipmentFailureFlags.Electrical | EquipmentFailureFlags.Radio);
                    }
                    if (exp >= 8.0)
                    {
                        FailEquipment(EquipmentFailureFlags.Hydraulics);
                    }

                    double engFan = AirframeFireModel.ComputeDiveFanningMultiplier(fc, fFuel, cowlOpen, ctx.IasMs);
                    StepEngineFirewallAndSpread(e, dt, nextI, phiO2, ctx.BetaRad, engFan, ref newBurning);
                }
            }
            else if (_fireThermalStateDirty && _firewallTempC[e] > _ambientTempC)
            {
                _firewallTempC[e] = DeterministicMath.Clamp(
                    _firewallTempC[e] + (_ambientTempC - _firewallTempC[e]) * DeterministicMath.Clamp(0.03 * dt, 0.0, 1.0),
                    -70.0, 950.0);
            }
        }

        // 2. Fuel-zone self-sealing, orifice drain, and fuel-zone fire ODE (no linear wing-HP drain).
        double zoneFeed0 = 0.0, zoneFeed1 = 0.0, zoneFeed2 = 0.0;
        for (int z = 0; z < MaxFuelZones; z++)
        {
            StepTankSelfSealing(z, dt);

            bool hasDedicatedTank = _zoneInitialCapacityKg[z] > 1e-6;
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
            else if (!hasDedicatedTank && _zoneFire[z] > 0.05 && hasTotalFuel && !allEnginesFuelCut)
            {
                // Spilled/fuel-line fire on a wing without a dedicated wing tank (e.g. Spitfire Mk IX) drains main fuel modestly.
                double spillKg = DrainZoneTanks(0, _zoneFire[z] * 0.35 * dt);
                if (spillKg > 0.0)
                {
                    RecomputeZoneTotalsFromTanks();
                    _lastTickFuelLostKg += spillKg;
                }
            }

            if (_zoneFire[z] > 0.0)
            {
                AirframePartId hostPart = z switch
                {
                    1 => AirframePartId.WingInnerL,
                    2 => AirframePartId.WingInnerR,
                    _ => AirframePartId.FuselageCenter,
                };
                if (IsDetached(hostPart))
                {
                    _zoneFire[z] = 0.0;
                    _fireClass[MaxEngines + z] = FireClass.None;
                    continue;
                }

                EnsureThermalsInitializedFromAmbient();
                FireClass fc = _fireClass[MaxEngines + z] == FireClass.None ? FireClass.FuelTank : _fireClass[MaxEngines + z];
                double fFuel = ComputeZoneFireFuelFeed(z, fc, hasDedicatedTank, tankHasFuel, hasTotalFuel, allEnginesFuelCut);
                if (z == 0) zoneFeed0 = fFuel;
                else if (z == 1) zoneFeed1 = fFuel;
                else zoneFeed2 = fFuel;

                double growthCoeff = fc == FireClass.PressurizedFuelLine ? 0.24 : 0.16;
                double growth = growthCoeff * phiO2 * fFuel;
                double damp = fFuel > 0.15 ? 0.05 * _zoneFire[z] : 0.0;
                double starveBase = (!tankHasFuel && hasDedicatedTank)
                    ? 0.65
                    : (fc == FireClass.PressurizedFuelLine ? 0.20 : 0.14);
                double starveDecay = fFuel <= 0.15
                    ? (starveBase * (1.0 - fFuel / 0.15) + 0.03)
                    : 0.0;

                double blowoutRate = 0.0;
                if (AirframeFireModel.CanBlowOutByDive(fc, fFuel, cowlOpen01: 1.0))
                {
                    double vBlow = AirframeFireModel.ComputeBlowoutSpeedMs(fFuel);
                    if (ctx.IasMs >= vBlow)
                    {
                        blowoutRate = 0.35 + 0.015 * (ctx.IasMs - vBlow);
                    }
                }

                double nextI = DeterministicMath.Clamp(
                    _zoneFire[z] + (growth - damp - starveDecay - blowoutRate) * dt, 0.0, 1.0);
                if (nextI <= 0.05)
                {
                    _zoneFire[z] = 0.0;
                    _fireClass[MaxEngines + z] = FireClass.None;
                    if (blowoutRate > 0.0)
                    {
                        RaiseEvent(AirframeDamageEventFlags.FireExtinguishedByBlowout);
                    }
                    _revision++;
                }
                else
                {
                    _zoneFire[z] = nextI;
                    newBurning |= (1u << z);
                    if (z == 0)
                    {
                        // Center fuselage fire slowly chars structural frame while cockpit heat kills pilot in 15-45 s.
                        DamagePart(AirframePartId.FuselageCenter, nextI * 0.008 * dt);
                    }
                    _zoneFireExposure[z] += nextI * dt;
                    ApplyZoneFireEquipmentFailures(z, _zoneFireExposure[z]);
                }
            }
        }

        // 3. Lumped-capacitance wing spar, fabric skin, cockpit, and ammunition bay thermal ODEs.
        if (_fireThermalStateDirty)
        {
            StepWingSparAndFabricThermals(dt, in ctx, phiO2, zoneFeed1, zoneFeed2, engFeed0, engFeed1, engFeed2, engFeed3);
            StepCockpitThermalsAndPilot(dt, in ctx);
            StepAmmoBayThermalsAndCookOff(dt, in ctx);
        }

        if (newBurning != _burningMask)
        {
            _burningMask = newBurning;
            _revision++;
        }

        SyncFluidNibbleRevision();
    }

    private double ComputeEngineFireFuelFeed(
        int e, FireClass fc, bool hasTotalFuel, bool fuelCut, bool feathered, bool windmilling, bool isDirectThrust)
    {
        if (fc == FireClass.PressurizedFuelLine)
        {
            return (hasTotalFuel && !fuelCut) ? 1.0 : 0.0;
        }
        if (fc == FireClass.Tailpipe)
        {
            return (hasTotalFuel && !fuelCut) ? 0.90 : 0.0;
        }

        // EngineOilFuel: fuel spray plus crankshaft-pumped oil (feathering stops windmilling oil pump).
        double fuelComp = (hasTotalFuel && !fuelCut) ? 0.65 : 0.0;
        double oilComp = 0.0;
        if (_engineOil[e] > 0.02)
        {
            if (feathered || (isDirectThrust && fuelCut))
            {
                oilComp = 0.04;
            }
            else if (windmilling || !fuelCut)
            {
                oilComp = 0.45 * DeterministicMath.Clamp(_engineOil[e], 0.15, 1.0);
            }
            else
            {
                oilComp = 0.12 * DeterministicMath.Clamp(_engineOil[e], 0.15, 1.0);
            }
        }
        return DeterministicMath.Clamp(fuelComp + oilComp, 0.0, 1.0);
    }

    private double ComputeZoneFireFuelFeed(
        int z, FireClass fc, bool hasDedicatedTank, bool tankHasFuel, bool hasTotalFuel, bool allEnginesFuelCut)
    {
        if (hasDedicatedTank)
        {
            if (!tankHasFuel)
            {
                return 0.0;
            }
            if (_tankInitialHoleCm2[z] > 0.0 && _tankSelfSealing[z] && _tankLeakAreaCm2[z] <= 0.35)
            {
                return 0.0;
            }
            if (fc == FireClass.PressurizedFuelLine)
            {
                return (_tankIsolated[z] || allEnginesFuelCut || !_tankBoostPumpOn[z]) ? 0.0 : 1.0;
            }
            if (_tankIsolated[z] || allEnginesFuelCut)
            {
                return _tankLeakAreaCm2[z] > 0.5 ? 0.14 : 0.0;
            }
            if (_tankInitialHoleCm2[z] <= 0.0)
            {
                return 0.85;
            }
            return _tankLeakAreaCm2[z] > 0.5 ? 1.0 : 0.45;
        }

        // Fuselage-only aircraft with an explicitly ignited wing/line fire (e.g. Spitfire Mk IX wing fire).
        if (!hasTotalFuel)
        {
            return 0.0;
        }
        if (fc == FireClass.PressurizedFuelLine)
        {
            return (allEnginesFuelCut || !_tankBoostPumpOn[z]) ? 0.0 : 1.0;
        }
        return allEnginesFuelCut ? 0.0 : 0.85;
    }

    private void StepEngineFirewallAndSpread(
        int e, double dt, double fireIntensity, double phiO2, double betaRad, double fanMult, ref uint newBurning)
    {
        AirframePartId host = _engineAttachmentPart[e];
        int sideSign = host == AirframePartId.WingInnerL ? -1 : (host == AirframePartId.WingInnerR ? 1 : 0);
        double psiSlip = AirframeFireModel.ComputeSideslipPlumeFactor(betaRad, sideSign);

        double qFw = (_isWw1Era ? 29.5 : 18.5) * fireIntensity * (0.85 + 0.15 * phiO2) * psiSlip * fanMult;
        _firewallTempC[e] = DeterministicMath.Clamp(
            _firewallTempC[e] + (qFw - 0.022 * (_firewallTempC[e] - _ambientTempC)) * dt,
            -70.0, 950.0);

        double fwThresholdC = _isWw1Era ? 200.0 : 320.0;
        if (_firewallTempC[e] > fwThresholdC && _firewallIntegrity[e] > 0.0)
        {
            double fwRateMult = _isWw1Era ? 5.0 : 1.0;
            double degRate = 0.0135 * fwRateMult
                * DeterministicMath.Clamp((_firewallTempC[e] - fwThresholdC) / 380.0, 0.15, 1.5)
                * (0.5 + 0.5 * fireIntensity);
            double nextFw = DeterministicMath.Max(0.0, _firewallIntegrity[e] - degRate * dt);
            _firewallIntegrity[e] = nextFw;
            if (nextFw <= 0.0)
            {
                RaiseEvent(AirframeDamageEventFlags.FirewallBreached);
                int adjZone = AdjacentFuelZoneForEngine(e);
                if (host == AirframePartId.FuselageFront)
                {
                    FailEquipment(EquipmentFailureFlags.CockpitSmoke);
                }
                if (_zoneFire[adjZone] < 0.35 && (_zoneInitialCapacityKg[adjZone] <= 1e-6 || _tankFuelFraction[adjZone] > 0.0))
                {
                    IgniteZone(adjZone, 0.45, FireClass.FuelTank);
                    newBurning |= (1u << adjZone);
                }
                _revision++;
            }
        }

        // Wing nacelle plume heat ignites adjacent wing fuel zone (Zone 1 or Zone 2, NEVER Zone 0) once nacelle roasts.
        if (host is AirframePartId.WingInnerL or AirframePartId.WingInnerR && _firewallTempC[e] >= 420.0)
        {
            int wingZone = host == AirframePartId.WingInnerL ? 1 : 2;
            if (_zoneFire[wingZone] < 0.25 && (_zoneInitialCapacityKg[wingZone] <= 1e-6 || _tankFuelFraction[wingZone] > 0.0))
            {
                IgniteZone(wingZone, 0.35, FireClass.FuelTank);
                newBurning |= (1u << wingZone);
            }
        }
    }

    private void StepWingSparAndFabricThermals(
        double dt,
        in FireFlightContext ctx,
        double phiO2,
        double zoneFeed1,
        double zoneFeed2,
        double engFeed0,
        double engFeed1,
        double engFeed2,
        double engFeed3)
    {
        double rhoTerm = 0.90 + 0.10 * DeterministicMath.Sqrt(DeterministicMath.Max(0.20, ctx.AirDensityRatio));
        double speedTerm = 0.90 + 0.10 * DeterministicMath.Min(ctx.IasMs / 115.0, 2.0);
        double hConv = 0.014 * rhoTerm * speedTerm;
        double qBase = 20.5 * (0.96 + 0.04 * phiO2);
        double cTh = AirframeFireModel.SparThermalCapacitanceScale(_structuralArchetype, _deltaDrevesina);
        double rAmb = (_ambientTempC + 273.15) / 673.15;
        double rAmb2 = rAmb * rAmb;
        double rAmb4 = rAmb2 * rAmb2;

        for (int s = 0; s < 2; s++)
        {
            AirframePartId wingPart = s == 0 ? AirframePartId.WingInnerL : AirframePartId.WingInnerR;
            if (IsDetached(wingPart))
            {
                continue;
            }

            int z = s + 1;
            double zFeed = s == 0 ? zoneFeed1 : zoneFeed2;
            double iEff = _zoneFire[z];
            double fanMult = iEff > 0.05
                ? AirframeFireModel.ComputeDiveFanningMultiplier(
                    _fireClass[MaxEngines + z] == FireClass.None ? FireClass.FuelTank : _fireClass[MaxEngines + z],
                    zFeed, cowlOpen01: 1.0, ctx.IasMs)
                : 1.0;

            for (int e = 0; e < _engineCount; e++)
            {
                if (_engineAttachmentPart[e] != wingPart || _engineFire[e] <= 0.05)
                {
                    continue;
                }
                double engWeight = 0.55 + 0.45 * (1.0 - _firewallIntegrity[e]);
                double engContrib = _engineFire[e] * engWeight;
                double eFeed = e == 0 ? engFeed0 : (e == 1 ? engFeed1 : (e == 2 ? engFeed2 : engFeed3));
                FireClass eClass = _fireClass[e] == FireClass.None ? FireClass.EngineOilFuel : _fireClass[e];
                double engFan = AirframeFireModel.ComputeDiveFanningMultiplier(eClass, eFeed, ctx.CowlOpenAt(e), ctx.IasMs);
                if (engContrib * engFan > iEff * fanMult)
                {
                    iEff = engContrib;
                    fanMult = engFan;
                }
            }

            int sideSign = s == 0 ? -1 : 1;
            double psiSlip = AirframeFireModel.ComputeSideslipPlumeFactor(ctx.BetaRad, sideSign);

            double rCur = (_sparTempC[s] + 273.15) / 673.15;
            double rCur2 = rCur * rCur;
            double rCur4 = rCur2 * rCur2;
            double radLoss = 18.0 * (rCur4 - rAmb4);

            double dT = (qBase * fanMult * iEff * psiSlip - hConv * (_sparTempC[s] - _ambientTempC) - radLoss) / cTh;
            ApplySparTemperature(s, _sparTempC[s] + dT * dt);

            if (_hasFabricSkin)
            {
                double dTFab = 32.0 * iEff * psiSlip - 0.060 * (_fabricTempC[s] - _ambientTempC);
                _fabricTempC[s] = DeterministicMath.Clamp(_fabricTempC[s] + dTFab * dt, -70.0, 850.0);
                if (_fabricTempC[s] > 220.0 && _fabricBurnFraction[s] < 1.0 && iEff > 0.05)
                {
                    double burnRate = 0.14 * iEff * ((_fabricTempC[s] - 220.0) / 100.0 + 0.40);
                    double nextFab = DeterministicMath.Clamp(_fabricBurnFraction[s] + burnRate * dt, 0.0, 1.0);
                    if (nextFab != _fabricBurnFraction[s])
                    {
                        _fabricBurnFraction[s] = nextFab;
                        _revision++;
                    }
                }
            }
        }
    }

    private void StepCockpitThermalsAndPilot(double dt, in FireFlightContext ctx)
    {
        double psiCenter = AirframeFireModel.ComputeSideslipPlumeFactor(ctx.BetaRad, side: 0);
        double qCockpit = 0.0;
        if (_zoneFire[0] > 0.05)
        {
            qCockpit += 8.6 * _zoneFire[0] * psiCenter;
        }
        for (int e = 0; e < _engineCount; e++)
        {
            if (_engineAttachmentPart[e] == AirframePartId.FuselageFront && _engineFire[e] > 0.05)
            {
                double fwBypass = 0.08 + 0.92 * (1.0 - _firewallIntegrity[e]);
                qCockpit += 7.2 * _engineFire[e] * fwBypass * psiCenter;
            }
        }

        double hCockpit = 0.018 * (0.80 + 0.20 * DeterministicMath.Min(ctx.IasMs / 100.0, 2.0));
        _cockpitTempC = DeterministicMath.Clamp(
            _cockpitTempC + (qCockpit - hCockpit * (_cockpitTempC - _ambientTempC)) * dt,
            -70.0, 450.0);

        if (_cockpitTempC >= 55.0)
        {
            FailEquipment(EquipmentFailureFlags.CockpitSmoke);
        }
        if (_cockpitTempC >= 110.0)
        {
            _pilotTrauma |= PilotTraumaFlags.Thermal;
            DamagePilot(severe: false);
        }
        if (_cockpitTempC >= 195.0)
        {
            _pilotTrauma |= PilotTraumaFlags.Thermal;
            DamagePilot(severe: true);
        }
    }

    private void StepAmmoBayThermalsAndCookOff(double dt, in FireFlightContext ctx)
    {
        double thresholdC = AirframeFireModel.AmmoCookOffThresholdC(_ammoPropellantType);
        for (int b = 0; b < MaxAmmoBanks; b++)
        {
            double bankFire = 0.0;
            int sideSign = b == 0 ? -1 : (b == 1 ? 1 : 0);
            if (b == 0)
            {
                bankFire = _zoneFire[1];
                for (int e = 0; e < _engineCount; e++)
                {
                    if (_engineAttachmentPart[e] == AirframePartId.WingInnerL && _engineFire[e] > bankFire)
                    {
                        bankFire = _engineFire[e];
                    }
                }
            }
            else if (b == 1)
            {
                bankFire = _zoneFire[2];
                for (int e = 0; e < _engineCount; e++)
                {
                    if (_engineAttachmentPart[e] == AirframePartId.WingInnerR && _engineFire[e] > bankFire)
                    {
                        bankFire = _engineFire[e];
                    }
                }
            }
            else
            {
                bankFire = _zoneFire[0];
                for (int e = 0; e < _engineCount; e++)
                {
                    if (_engineAttachmentPart[e] == AirframePartId.FuselageFront && _engineFire[e] > 0.05)
                    {
                        double noseContrib = _engineFire[e] * (0.20 + 0.80 * (1.0 - _firewallIntegrity[e]));
                        if (noseContrib > bankFire)
                        {
                            bankFire = noseContrib;
                        }
                    }
                }
            }

            double psi = AirframeFireModel.ComputeSideslipPlumeFactor(ctx.BetaRad, sideSign);
            double dTAmmo = 11.5 * bankFire * psi - 0.025 * (_ammoTempC[b] - _ambientTempC);
            _ammoTempC[b] = DeterministicMath.Clamp(_ammoTempC[b] + dTAmmo * dt, -70.0, 600.0);

            if (_ammoTempC[b] >= thresholdC)
            {
                double roundsPerSec = 0.8 + 1.4 * DeterministicMath.Clamp((_ammoTempC[b] - thresholdC) / 100.0, 0.0, 1.5);
                _ammoCookOffTimer[b] += roundsPerSec * dt;
                while (_ammoCookOffTimer[b] >= 1.0)
                {
                    _ammoCookOffTimer[b] -= 1.0;
                    if (_hasWeaponSystemBound)
                    {
                        _pendingAmmoCookOff[b]++;
                    }
                    else
                    {
                        RaiseEvent(AirframeDamageEventFlags.AmmoCookOff);
                        _revision++;
                    }
                }
            }
            else
            {
                _ammoCookOffTimer[b] = 0.0;
            }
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
