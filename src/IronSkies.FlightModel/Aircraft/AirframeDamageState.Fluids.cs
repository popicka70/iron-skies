using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Aircraft;

public sealed partial class AirframeDamageState
{
    public const int MaxIndividualTanks = 16;
    public const double FuelOrificeCd = 0.62;
    public const double DensityAvgasKgM3 = 720.0;
    public const double DensityJ2KgM3 = 815.0;
    public const double DensityHypergolicKgM3 = 1280.0;
    public const double GravityAccelMs2 = 9.80665;
    public const double DefaultTankHeadMeters = 0.55; // ~3.88 kPa hydrostatic head at full 1 g fill (total 2.5-6.3 kPa gravity band)
    public const double TankVentSumpPressurePa = 2435.0; // baseline sump/ram-vent pressure so low-fill leaks stay in 2-7 kPa band
    public const double BoostPumpPressurePa = 60_000.0; // 60 kPa (inside 35-105 kPa Spec 0158 band)
    public const double MaxWindscreenOil = 0.92;

    // Per-engine explicit propulsion/cooling topology & damage state (Spec 0158)
    private readonly CoolingType[] _engineCoolingType = new CoolingType[MaxEngines];
    private readonly int[] _engineCylinderCount = { 12, 12, 12, 12 };
    private readonly CoolantBreachType[] _coolantBreachType = new CoolantBreachType[MaxEngines];
    private readonly bool[] _coolantPressurized = { true, true, true, true };
    private readonly bool[] _oilPressurizedSiteLeak = new bool[MaxEngines];
    private readonly byte[] _deadCylinders = new byte[MaxEngines];
    private readonly double[] _baffleIntegrity = { 1.0, 1.0, 1.0, 1.0 };
    private readonly double[] _jetBladeDamage = new double[MaxEngines];
    private byte _tractorNoseEngineMask;
    private double _windscreenOil;
    private bool _windscreenOilCoated;

    // Per-zone and per-tank fuel state (Spec 0158)
    private readonly double[] _tankInitialHoleCm2 = new double[MaxFuelZones];
    private readonly bool[] _tankBlastTear = new bool[MaxFuelZones];
    private readonly bool[] _tankPressurizedFeed = new bool[MaxFuelZones];
    private readonly bool[] _tankBoostPumpOn = { true, true, true };
    private readonly bool[] _tankIsolated = new bool[MaxFuelZones];
    private readonly double[] _zoneInitialCapacityKg = new double[MaxFuelZones];
    private readonly double[] _zoneFuelKg = new double[MaxFuelZones];
    private readonly double[] _tankHeightM = { DefaultTankHeadMeters, DefaultTankHeadMeters, DefaultTankHeadMeters };
    private readonly bool[] _zoneDefaultSelfSealing = new bool[MaxFuelZones];

    // Individual tanks mirrored from AircraftDefinition.FuelTanks (zero-alloc fixed buffer)
    private int _individualTankCount;
    private readonly double[] _tankInitialKg = new double[MaxIndividualTanks];
    private readonly double[] _tankFuelKg = new double[MaxIndividualTanks];
    private readonly int[] _tankZoneIndex = new int[MaxIndividualTanks];
    private readonly int[] _tankDrainGroup = new int[MaxIndividualTanks];

    private FuelType _fuelType = FuelType.Avgas100;
    private double _fuelTempC = 15.0;
    private double _lastLoadFactorG = 1.0;
    private bool _hypergolicDeflagration;
    private bool _hasFuelZoneLeakedOrEmptied;

    /// <summary>Primary fuel chemistry configured for this airframe (Spec 0158).</summary>
    public FuelType FuelType => _fuelType;

    /// <summary>Current bulk fuel temperature (°C) governing self-sealing rubber kinetics (Spec 0158).</summary>
    public double FuelTemperatureC
    {
        get => _fuelTempC;
        set => _fuelTempC = double.IsFinite(value) ? DeterministicMath.Clamp(value, -65.0, 60.0) : 15.0;
    }

    /// <summary>Current normal load factor (g) governing gravity-head fuel leak discharge.</summary>
    public double LeakLoadFactorG
    {
        get => _lastLoadFactorG;
        set => _lastLoadFactorG = double.IsFinite(value) ? DeterministicMath.Clamp(value, -5.0, 15.0) : 1.0;
    }

    /// <summary>Accumulated tractor-nose oil obscuration on the windscreen (0..0.92, Spec 0158/0160).</summary>
    public double WindscreenOilFraction => _windscreenOil;

    /// <summary>True when a Me 163 hypergolic T-Stoff / C-Stoff cross-breach deflagration has triggered.</summary>
    public bool HypergolicDeflagrationTriggered => _hypergolicDeflagration;

    /// <summary>
    /// True once any fuel zone has leaked, burned, been emptied/detached, or become laterally asymmetric,
    /// activating per-tank <see cref="FuelMassModel.AtPerTank"/> CoG &amp; inertia tracking (Spec 0158).
    /// </summary>
    public bool HasNonStandardFuelDistribution => _hasFuelZoneLeakedOrEmptied || HasAsymmetricWingFuel();

    /// <summary>Number of individual internal fuel tanks configured from <c>aircraft.json</c> (0 when legacy).</summary>
    public int IndividualTankCount => _individualTankCount;

    /// <summary>Zero-allocation read-only span of per-tank fuel masses (kg) for <see cref="FuelMassModel.AtPerTank"/>.</summary>
    public ReadOnlySpan<double> TankFuelKgSpan =>
        _individualTankCount > 0
            ? new ReadOnlySpan<double>(_tankFuelKg, 0, _individualTankCount)
            : ReadOnlySpan<double>.Empty;

    /// <summary>Sum of remaining fuel (kg) across all tracked internal zones/tanks.</summary>
    public double TotalTrackedFuelKg =>
        _zoneFuelKg[0] + _zoneFuelKg[1] + _zoneFuelKg[2];

    /// <summary>Remaining fuel (kg) in fuel zone <paramref name="zone"/> (0=Main, 1=WingL, 2=WingR).</summary>
    public double ZoneFuelKg(int zone) =>
        (uint)zone < MaxFuelZones ? _zoneFuelKg[zone] : 0.0;

    /// <summary>Initial capacity (kg) in fuel zone <paramref name="zone"/>.</summary>
    public double ZoneCapacityKg(int zone) =>
        (uint)zone < MaxFuelZones ? _zoneInitialCapacityKg[zone] : 0.0;

    /// <summary>Remaining fuel (kg) in individual tank <paramref name="tankIndex"/>.</summary>
    public double IndividualTankFuelKg(int tankIndex) =>
        (uint)tankIndex < (uint)_individualTankCount ? _tankFuelKg[tankIndex] : 0.0;

    /// <summary>Explicit cooling type configured for engine <paramref name="engineIndex"/>.</summary>
    public CoolingType EngineCoolingTypeAt(int engineIndex) =>
        (uint)engineIndex < MaxEngines ? _engineCoolingType[engineIndex] : CoolingType.Liquid;

    /// <summary>Configured cylinder count for engine <paramref name="engineIndex"/>.</summary>
    public int EngineCylinderCountAt(int engineIndex) =>
        (uint)engineIndex < MaxEngines ? _engineCylinderCount[engineIndex] : 12;

    /// <summary>True when engine <paramref name="engineIndex"/> is a nose-mounted tractor engine ahead of the windscreen.</summary>
    public bool IsTractorNoseEngine(int engineIndex) =>
        (uint)engineIndex < MaxEngines && (_tractorNoseEngineMask & (1 << engineIndex)) != 0;

    /// <summary>Active coolant breach site on liquid-cooled engine <paramref name="engineIndex"/>.</summary>
    public CoolantBreachType EngineCoolantBreachAt(int engineIndex) =>
        (uint)engineIndex < MaxEngines ? _coolantBreachType[engineIndex] : CoolantBreachType.None;

    /// <summary>True while engine <paramref name="engineIndex"/> still holds pressurized glycol cap pressure.</summary>
    public bool IsEngineCoolantPressurized(int engineIndex) =>
        (uint)engineIndex < MaxEngines && _coolantPressurized[engineIndex];

    /// <summary>Current coolant leak rate fraction/s for engine <paramref name="engineIndex"/>.</summary>
    public double EngineCoolantLeakRateAt(int engineIndex) =>
        (uint)engineIndex < MaxEngines ? _engineCoolantLeak[engineIndex] : 0.0;

    /// <summary>Current oil leak rate fraction/s for engine <paramref name="engineIndex"/>.</summary>
    public double EngineOilLeakRateAt(int engineIndex) =>
        (uint)engineIndex < MaxEngines ? _engineOilLeak[engineIndex] : 0.0;

    /// <summary>Number of dead/knocked-out cylinders on air-cooled radial engine <paramref name="engineIndex"/>.</summary>
    public int EngineDeadCylindersAt(int engineIndex) =>
        (uint)engineIndex < MaxEngines ? _deadCylinders[engineIndex] : 0;

    /// <summary>Cooling baffle / cowling integrity (0..1) on air-cooled radial engine <paramref name="engineIndex"/>.</summary>
    public double EngineBaffleIntegrityAt(int engineIndex) =>
        (uint)engineIndex < MaxEngines ? _baffleIntegrity[engineIndex] : 1.0;

    /// <summary>Compressor/turbine blade ballistic damage (0..1) on axial turbojet engine <paramref name="engineIndex"/>.</summary>
    public double EngineBladeDamageAt(int engineIndex) =>
        (uint)engineIndex < MaxEngines ? _jetBladeDamage[engineIndex] : 0.0;

    /// <summary>True when zone <paramref name="zone"/> boost pump is energized.</summary>
    public bool IsTankBoostPumpOn(int zone) =>
        (uint)zone < MaxFuelZones && _tankBoostPumpOn[zone];

    /// <summary>True when zone <paramref name="zone"/> is isolated from the active fuel manifold.</summary>
    public bool IsTankIsolated(int zone) =>
        (uint)zone < MaxFuelZones && _tankIsolated[zone];

    /// <summary>True when zone <paramref name="zone"/> has a breached pressurized feed line.</summary>
    public bool HasTankPressurizedFeedLeak(int zone) =>
        (uint)zone < MaxFuelZones && _tankPressurizedFeed[zone];

    /// <summary>True when zone <paramref name="zone"/> holds an active T-Stoff breach (Me 163 zone 0).</summary>
    public bool HasTStoffBreach =>
        _fuelType == FuelType.HypergolicRocket && _tankLeakAreaCm2[0] > 0.0 && _tankFuelFraction[0] > 0.0;

    /// <summary>True when either wing C-Stoff compartment (Me 163 zones 1/2) is breached and leaking.</summary>
    public bool HasCStoffBreach =>
        _fuelType == FuelType.HypergolicRocket
        && ((_tankLeakAreaCm2[1] > 0.0 && _tankFuelFraction[1] > 0.0)
            || (_tankLeakAreaCm2[2] > 0.0 && _tankFuelFraction[2] > 0.0));

    private bool FluidsAndPropulsionAreIntact
    {
        get
        {
            if (_windscreenOil > 0.0 || _hypergolicDeflagration)
            {
                return false;
            }
            for (int e = 0; e < _engineCount; e++)
            {
                if (_coolantBreachType[e] != CoolantBreachType.None
                    || _deadCylinders[e] > 0
                    || _baffleIntegrity[e] < 1.0
                    || _jetBladeDamage[e] > 0.0
                    || _engineCoolantLeak[e] > 0.0
                    || _engineOilLeak[e] > 0.0)
                {
                    return false;
                }
            }
            for (int z = 0; z < MaxFuelZones; z++)
            {
                if (_tankLeakAreaCm2[z] > 0.0 || _tankPressurizedFeed[z])
                {
                    return false;
                }
            }
            return true;
        }
    }

    private void ResetFluidsAndPropulsion()
    {
        for (int e = 0; e < MaxEngines; e++)
        {
            _coolantBreachType[e] = CoolantBreachType.None;
            _coolantPressurized[e] = _engineCoolingType[e] == CoolingType.Liquid;
            _oilPressurizedSiteLeak[e] = false;
            _deadCylinders[e] = 0;
            _baffleIntegrity[e] = 1.0;
            _jetBladeDamage[e] = 0.0;
        }

        for (int z = 0; z < MaxFuelZones; z++)
        {
            _tankInitialHoleCm2[z] = 0.0;
            _tankBlastTear[z] = false;
            _tankPressurizedFeed[z] = false;
            _tankBoostPumpOn[z] = true;
            _tankIsolated[z] = false;
            _tankSelfSealing[z] = _zoneDefaultSelfSealing[z];
            _zoneInitialCapacityKg[z] = _totalFuelCapacityKg * _tankCapacityShare[z];
            _zoneFuelKg[z] = _zoneInitialCapacityKg[z];
            _tankFuelFraction[z] = _zoneInitialCapacityKg[z] > 1e-6 ? 1.0 : 0.0;
        }

        for (int i = 0; i < _individualTankCount; i++)
        {
            _tankFuelKg[i] = _tankInitialKg[i];
        }

        _windscreenOil = 0.0;
        _windscreenOilCoated = false;
        _fuelTempC = 15.0;
        _lastLoadFactorG = 1.0;
        _hypergolicDeflagration = false;
        _hasFuelZoneLeakedOrEmptied = false;
    }

    private void ConfigurePropulsionAndFuelTopology(AircraftDefinition definition, AirframeHitboxLayout layout)
    {
        EngineDefinition[] engines = definition.EngineUnits;
        int count = System.Math.Min(engines.Length, MaxEngines);
        _tractorNoseEngineMask = 0;
        for (int e = 0; e < MaxEngines; e++)
        {
            if (e < count)
            {
                _engineCoolingType[e] = engines[e].CoolingType;
                _engineCylinderCount[e] = engines[e].EffectiveCylinderCount;
                _coolantPressurized[e] = engines[e].CoolingType == CoolingType.Liquid;
                if (engines[e].TractorNoseEngine)
                {
                    _tractorNoseEngineMask |= (byte)(1 << e);
                }
            }
            else
            {
                _engineCoolingType[e] = CoolingType.Liquid;
                _engineCylinderCount[e] = 12;
                _coolantPressurized[e] = true;
            }
        }

        _fuelType = count > 0 ? engines[0].FuelType : (definition.FuelType ?? FuelType.Avgas100);
        _totalFuelCapacityKg = DeterministicMath.Max(1.0, definition.FuelMassKg);

        if (definition.FuelTanks is { Length: > 0 } tanks && definition.FuelMassKg > 0.0)
        {
            double fuseHalfY = AirframePartHierarchy.ResolveFuselageHalfWidthY(layout);
            _individualTankCount = System.Math.Min(tanks.Length, MaxIndividualTanks);
            double z0 = 0.0, z1 = 0.0, z2 = 0.0;
            bool s0 = false, s1 = false, s2 = false;
            for (int i = 0; i < _individualTankCount; i++)
            {
                int z = AirframeHitboxLayout.ResolveTankZoneIndex(tanks[i], fuseHalfY);
                _tankInitialKg[i] = tanks[i].InitialKg;
                _tankFuelKg[i] = tanks[i].InitialKg;
                _tankZoneIndex[i] = z;
                _tankDrainGroup[i] = tanks[i].DrainGroup;
                bool seal = tanks[i].EffectiveSelfSealing;
                if (z == 0) { z0 += tanks[i].InitialKg; s0 |= seal; }
                else if (z == 1) { z1 += tanks[i].InitialKg; s1 |= seal; }
                else { z2 += tanks[i].InitialKg; s2 |= seal; }
            }

            double sum = z0 + z1 + z2;
            if (sum > 1e-6)
            {
                _tankCapacityShare[0] = z0 / sum;
                _tankCapacityShare[1] = z1 / sum;
                _tankCapacityShare[2] = z2 / sum;
            }

            _zoneDefaultSelfSealing[0] = s0;
            _zoneDefaultSelfSealing[1] = s1;
            _zoneDefaultSelfSealing[2] = s2;
            _zoneInitialCapacityKg[0] = z0;
            _zoneInitialCapacityKg[1] = z1;
            _zoneInitialCapacityKg[2] = z2;
            _zoneFuelKg[0] = z0;
            _zoneFuelKg[1] = z1;
            _zoneFuelKg[2] = z2;
            for (int z = 0; z < MaxFuelZones; z++)
            {
                _tankSelfSealing[z] = _zoneDefaultSelfSealing[z];
                _tankFuelFraction[z] = _zoneInitialCapacityKg[z] > 1e-6 ? 1.0 : 0.0;
            }
        }
        else
        {
            _individualTankCount = 0;
            for (int z = 0; z < MaxFuelZones; z++)
            {
                _zoneInitialCapacityKg[z] = _totalFuelCapacityKg * _tankCapacityShare[z];
                _zoneFuelKg[z] = _zoneInitialCapacityKg[z];
                _tankFuelFraction[z] = _zoneInitialCapacityKg[z] > 1e-6 ? 1.0 : 0.0;
            }
        }
    }

    /// <summary>
    /// Syncs per-tank fuel masses from an initial/overridden scalar <paramref name="totalFuelKg"/>
    /// following the aircraft's normal drain-group order (zero allocations).
    /// </summary>
    public void SyncFuelFromTotalKg(double totalFuelKg)
    {
        double clampedTotal = DeterministicMath.Clamp(totalFuelKg, 0.0, _totalFuelCapacityKg);
        if (_individualTankCount <= 0)
        {
            double frac = _totalFuelCapacityKg > 1e-6 ? clampedTotal / _totalFuelCapacityKg : 0.0;
            for (int z = 0; z < MaxFuelZones; z++)
            {
                _zoneInitialCapacityKg[z] = _totalFuelCapacityKg * _tankCapacityShare[z];
                _zoneFuelKg[z] = _zoneInitialCapacityKg[z] * frac;
                _tankFuelFraction[z] = _zoneInitialCapacityKg[z] > 1e-6 ? frac : 0.0;
            }
            return;
        }

        // Fill in reverse drain-group order (highest drain group stays full longest, matching FuelMassModel.At).
        int maxGroup = 0;
        for (int i = 0; i < _individualTankCount; i++)
        {
            if (_tankDrainGroup[i] > maxGroup)
            {
                maxGroup = _tankDrainGroup[i];
            }
            _tankFuelKg[i] = 0.0;
        }

        double remaining = clampedTotal;
        for (int g = maxGroup; g >= 0 && remaining > 1e-12; g--)
        {
            double groupCap = 0.0;
            for (int i = 0; i < _individualTankCount; i++)
            {
                if (_tankDrainGroup[i] == g)
                {
                    groupCap += _tankInitialKg[i];
                }
            }
            if (groupCap <= 1e-12)
            {
                continue;
            }
            double take = DeterministicMath.Min(remaining, groupCap);
            double ratio = take / groupCap;
            for (int i = 0; i < _individualTankCount; i++)
            {
                if (_tankDrainGroup[i] == g)
                {
                    _tankFuelKg[i] = _tankInitialKg[i] * ratio;
                }
            }
            remaining -= take;
        }

        RecomputeZoneTotalsFromTanks();
    }

    /// <summary>
    /// Sets the fill fraction (<c>0..1</c>) of an individual fuel zone (<c>0</c>=Main, <c>1</c>=WingL, <c>2</c>=WingR)
    /// directly without altering other zones (zero allocations).
    /// </summary>
    public void SetZoneFuelFraction(int zone, double fraction)
    {
        if ((uint)zone >= MaxFuelZones)
        {
            return;
        }
        double clamped = DeterministicMath.Clamp(fraction, 0.0, 1.0);
        if (_individualTankCount <= 0)
        {
            double cap = _totalFuelCapacityKg * _tankCapacityShare[zone];
            _zoneInitialCapacityKg[zone] = cap;
            _zoneFuelKg[zone] = cap * clamped;
            _tankFuelFraction[zone] = cap > 1e-6 ? clamped : 0.0;
            return;
        }

        for (int i = 0; i < _individualTankCount; i++)
        {
            if (_tankZoneIndex[i] == zone)
            {
                _tankFuelKg[i] = _tankInitialKg[i] * clamped;
            }
        }
        RecomputeZoneTotalsFromTanks();
    }

    private void RecomputeZoneTotalsFromTanks()
    {
        if (_individualTankCount <= 0)
        {
            return;
        }

        _zoneFuelKg[0] = 0.0;
        _zoneFuelKg[1] = 0.0;
        _zoneFuelKg[2] = 0.0;
        for (int i = 0; i < _individualTankCount; i++)
        {
            int z = _tankZoneIndex[i];
            if ((uint)z < MaxFuelZones)
            {
                _zoneFuelKg[z] += _tankFuelKg[i];
            }
        }
        for (int z = 0; z < MaxFuelZones; z++)
        {
            _tankFuelFraction[z] = _zoneInitialCapacityKg[z] > 1e-6
                ? DeterministicMath.Clamp(_zoneFuelKg[z] / _zoneInitialCapacityKg[z], 0.0, 1.0)
                : 0.0;
        }
    }

    /// <summary>Updates boost-pump and tank-isolation flags from pilot <see cref="Controls"/> (zero allocations).</summary>
    public void ApplyFuelControls(FuelSelectorMode selector, byte boostPumpMask)
    {
        bool transferFailed = IsEquipmentFailed(EquipmentFailureFlags.FuelTransfer);
        for (int z = 0; z < MaxFuelZones; z++)
        {
            _tankBoostPumpOn[z] = !transferFailed && ((boostPumpMask & (1 << z)) != 0);
            _tankIsolated[z] = selector switch
            {
                FuelSelectorMode.Main => z != 0,
                FuelSelectorMode.WingL => z != 1,
                FuelSelectorMode.WingR => z != 2,
                _ => false,
            };
        }
    }

    /// <summary>Returns usable internal fuel (kg) accessible under the active <paramref name="selector"/>.</summary>
    public double AvailableInternalFuelKg(FuelSelectorMode selector)
    {
        bool transferFailed = IsEquipmentFailed(EquipmentFailureFlags.FuelTransfer);
        if (transferFailed)
        {
            // Failed fuel transfer restricts feed to main center tank (if present); wing-only
            // aircraft return raw wing fuel and enforce the 30% unusable reserve in AircraftSimulator.
            if (_zoneInitialCapacityKg[0] > 1e-6)
            {
                return _zoneFuelKg[0];
            }
            return _zoneFuelKg[1] + _zoneFuelKg[2];
        }

        return selector switch
        {
            FuelSelectorMode.Main => _zoneFuelKg[0],
            FuelSelectorMode.WingL => _zoneFuelKg[1],
            FuelSelectorMode.WingR => _zoneFuelKg[2],
            _ => _zoneFuelKg[0] + _zoneFuelKg[1] + _zoneFuelKg[2],
        };
    }

    /// <summary>
    /// Consumes <paramref name="burnKg"/> from internal tanks respecting <paramref name="selector"/>
    /// and <c>DrainGroup</c> order (zero allocations). Returns actual kg consumed.
    /// </summary>
    public double ConsumeFuelFromTanks(double burnKg, FuelSelectorMode selector)
    {
        if (burnKg <= 0.0)
        {
            return 0.0;
        }

        if (IsEquipmentFailed(EquipmentFailureFlags.FuelTransfer) && _zoneInitialCapacityKg[0] > 1e-6)
        {
            selector = FuelSelectorMode.Main;
        }

        if (_individualTankCount <= 0)
        {
            return ConsumeLegacyZoneFuel(burnKg, selector);
        }

        double remaining = burnKg;
        if (selector is FuelSelectorMode.Main or FuelSelectorMode.WingL or FuelSelectorMode.WingR)
        {
            int targetZone = selector == FuelSelectorMode.Main ? 0 : (selector == FuelSelectorMode.WingL ? 1 : 2);
            double consumed = DrainZoneTanks(targetZone, remaining);
            RecomputeZoneTotalsFromTanks();
            return consumed;
        }

        if (selector == FuelSelectorMode.Crossfeed)
        {
            // Equalize across all non-empty tanks proportionally.
            double totalAvail = _zoneFuelKg[0] + _zoneFuelKg[1] + _zoneFuelKg[2];
            if (totalAvail <= 1e-12)
            {
                return 0.0;
            }
            double take = DeterministicMath.Min(remaining, totalAvail);
            double frac = take / totalAvail;
            for (int i = 0; i < _individualTankCount; i++)
            {
                _tankFuelKg[i] = DeterministicMath.Max(0.0, _tankFuelKg[i] * (1.0 - frac));
            }
            RecomputeZoneTotalsFromTanks();
            return take;
        }

        // FuelSelectorMode.All: lowest drain group first, proportionally within each group.
        int maxGroup = 0;
        for (int i = 0; i < _individualTankCount; i++)
        {
            if (_tankDrainGroup[i] > maxGroup)
            {
                maxGroup = _tankDrainGroup[i];
            }
        }

        double totalConsumed = 0.0;
        for (int g = 0; g <= maxGroup && remaining > 1e-12; g++)
        {
            double groupAvail = 0.0;
            for (int i = 0; i < _individualTankCount; i++)
            {
                if (_tankDrainGroup[i] == g && _tankFuelKg[i] > 0.0)
                {
                    groupAvail += _tankFuelKg[i];
                }
            }
            if (groupAvail <= 1e-12)
            {
                continue;
            }

            double take = DeterministicMath.Min(remaining, groupAvail);
            double frac = take / groupAvail;
            for (int i = 0; i < _individualTankCount; i++)
            {
                if (_tankDrainGroup[i] == g && _tankFuelKg[i] > 0.0)
                {
                    _tankFuelKg[i] = DeterministicMath.Max(0.0, _tankFuelKg[i] * (1.0 - frac));
                }
            }
            remaining -= take;
            totalConsumed += take;
        }

        RecomputeZoneTotalsFromTanks();
        return totalConsumed;
    }

    private double DrainZoneTanks(int zone, double amountKg)
    {
        if ((uint)zone >= MaxFuelZones || amountKg <= 0.0)
        {
            return 0.0;
        }

        if (_individualTankCount <= 0)
        {
            double cap = DeterministicMath.Max(1.0, _totalFuelCapacityKg * _tankCapacityShare[zone]);
            double avail = cap * _tankFuelFraction[zone];
            double take = DeterministicMath.Min(amountKg, avail);
            _zoneFuelKg[zone] = DeterministicMath.Max(0.0, avail - take);
            _tankFuelFraction[zone] = DeterministicMath.Clamp(_zoneFuelKg[zone] / cap, 0.0, 1.0);
            return take;
        }

        double zoneAvail = 0.0;
        for (int i = 0; i < _individualTankCount; i++)
        {
            if (_tankZoneIndex[i] == zone && _tankFuelKg[i] > 0.0)
            {
                zoneAvail += _tankFuelKg[i];
            }
        }
        if (zoneAvail <= 1e-12)
        {
            return 0.0;
        }

        double taken = DeterministicMath.Min(amountKg, zoneAvail);
        double frac = taken / zoneAvail;
        for (int i = 0; i < _individualTankCount; i++)
        {
            if (_tankZoneIndex[i] == zone && _tankFuelKg[i] > 0.0)
            {
                _tankFuelKg[i] = DeterministicMath.Max(0.0, _tankFuelKg[i] * (1.0 - frac));
            }
        }
        return taken;
    }

    private double ConsumeLegacyZoneFuel(double burnKg, FuelSelectorMode selector)
    {
        if (selector is FuelSelectorMode.Main or FuelSelectorMode.WingL or FuelSelectorMode.WingR)
        {
            int z = selector == FuelSelectorMode.Main ? 0 : (selector == FuelSelectorMode.WingL ? 1 : 2);
            return DrainZoneTanks(z, burnKg);
        }

        double total = 0.0;
        for (int z = 0; z < MaxFuelZones; z++)
        {
            double cap = _totalFuelCapacityKg * _tankCapacityShare[z];
            _zoneInitialCapacityKg[z] = cap;
            _zoneFuelKg[z] = cap * _tankFuelFraction[z];
            total += _zoneFuelKg[z];
        }
        if (total <= 1e-12)
        {
            return 0.0;
        }
        double take = DeterministicMath.Min(burnKg, total);
        double frac = take / total;
        for (int z = 0; z < MaxFuelZones; z++)
        {
            _zoneFuelKg[z] = DeterministicMath.Max(0.0, _zoneFuelKg[z] * (1.0 - frac));
            _tankFuelFraction[z] = _zoneInitialCapacityKg[z] > 1e-6
                ? DeterministicMath.Clamp(_zoneFuelKg[z] / _zoneInitialCapacityKg[z], 0.0, 1.0)
                : 0.0;
        }
        return take;
    }

    /// <summary>Fuel density (kg/m³) for orifice-law leak discharge (Spec 0158).</summary>
    public double FuelDensityKgM3 => _fuelType switch
    {
        FuelType.J2Kerosene => DensityJ2KgM3,
        FuelType.HypergolicRocket => DensityHypergolicKgM3,
        _ => DensityAvgasKgM3,
    };

    /// <summary>
    /// Computes orifice-law leak mass flow (kg/s) for fuel zone <paramref name="zone"/>:
    /// <c>m_dot = C_d * A_eff * sqrt(2 * rho * deltaP)</c>, distinguishing gravity head (2–7 kPa)
    /// from pressurized boost-pump feed (35–105 kPa) (Spec 0158).
    /// </summary>
    public double ZoneOrificeLeakKgPerSecond(int zone)
    {
        if ((uint)zone >= MaxFuelZones || _tankFuelFraction[zone] <= 0.0 || _tankLeakAreaCm2[zone] <= 0.0)
        {
            return 0.0;
        }

        double deltaP = ZoneLeakPressurePa(zone);
        if (deltaP <= 0.0)
        {
            return 0.0;
        }

        double areaM2 = _tankLeakAreaCm2[zone] * 1e-4;
        return FuelOrificeCd * areaM2 * DeterministicMath.Sqrt(2.0 * FuelDensityKgM3 * deltaP);
    }

    /// <summary>Effective leak pressure differential <c>deltaP</c> (Pa) across fuel zone <paramref name="zone"/>.</summary>
    public double ZoneLeakPressurePa(int zone)
    {
        if ((uint)zone >= MaxFuelZones || _tankFuelFraction[zone] <= 0.0 || _tankLeakAreaCm2[zone] <= 0.0)
        {
            return 0.0;
        }

        if (_tankPressurizedFeed[zone] && _tankIsolated[zone])
        {
            return 0.0;
        }

        double fill = DeterministicMath.Clamp(_tankFuelFraction[zone], 0.03, 1.0);
        double nz = DeterministicMath.Max(0.15, _lastLoadFactorG);
        double pGrav = TankVentSumpPressurePa + FuelDensityKgM3 * GravityAccelMs2 * _tankHeightM[zone] * fill * nz;
        if (_tankPressurizedFeed[zone] && _tankBoostPumpOn[zone] && !IsEquipmentFailed(EquipmentFailureFlags.FuelTransfer))
        {
            return pGrav + BoostPumpPressurePa;
        }
        return pGrav;
    }

    /// <summary>Marks zone <paramref name="zone"/> as having a pressurized boost-pump feed-line puncture.</summary>
    public void SetTankPressurizedFeed(int zone, bool pressurized)
    {
        if ((uint)zone >= MaxFuelZones)
        {
            return;
        }
        if (_tankPressurizedFeed[zone] != pressurized)
        {
            _tankPressurizedFeed[zone] = pressurized;
            _revision++;
        }
    }

    /// <summary>
    /// Computes cold-slowed rubber self-sealing time constant
    /// <c>tau(T_fuel) = tau_0 * clamp(1 + 0.035 * (15 - T_fuel), 0.7, 3.0)</c> (Spec 0158).
    /// </summary>
    public static double ComputeSelfSealingTauSeconds(double initialHoleCm2, double fuelTempC)
    {
        double tau0 = initialHoleCm2 <= 1.5 ? 8.0 : 20.0;
        double tempScale = DeterministicMath.Clamp(1.0 + 0.035 * (15.0 - fuelTempC), 0.7, 3.0);
        return tau0 * tempScale;
    }

    /// <summary>Steps caliber- and fuel-temperature-gated self-sealing rubber kinetics for zone <paramref name="zone"/>.</summary>
    private void StepTankSelfSealing(int zone, double dt)
    {
        double area = _tankLeakAreaCm2[zone];
        if (area <= 0.0 || !_tankSelfSealing[zone])
        {
            return;
        }

        double initHole = DeterministicMath.Max(_tankInitialHoleCm2[zone], area);
        if (_tankBlastTear[zone] || initHole > 6.0)
        {
            // 20/30 mm HE / blast tear (> 6 cm²): rubber carcass defeated (max 18% contraction, stays open).
            double tearFloor = initHole * 0.82;
            if (area > tearFloor)
            {
                double next = area + (tearFloor - area) * DeterministicMath.Clamp(dt / 25.0, 0.0, 1.0);
                _tankLeakAreaCm2[zone] = DeterministicMath.Max(tearFloor, next);
            }
            return;
        }

        // Kinetic MG/HMG puncture (<= 12.7 mm, <= 6 cm²): seals exponentially with cold-slowed tau.
        // 3–6 cm² tumbled exits retain ~2% residual weep; <= 3 cm² closes completely.
        double weepFloor = initHole > 3.0 ? initHole * 0.02 : 0.0;
        if (area <= weepFloor)
        {
            _tankLeakAreaCm2[zone] = weepFloor;
            return;
        }

        double tau = ComputeSelfSealingTauSeconds(initHole, _fuelTempC);
        double target = weepFloor - 0.16 * (initHole - weepFloor);
        double updated = area + (target - area) * DeterministicMath.Clamp(dt / tau, 0.0, 1.0);
        _tankLeakAreaCm2[zone] = updated <= weepFloor ? weepFloor : updated;
    }

    /// <summary>
    /// Routes a liquid-cooled radiator, header, or jacket hit into the parent engine's coolant loop (Spec 0158).
    /// Ignored cleanly on non-liquid engines (radials, jets, rockets).
    /// </summary>
    public void DamageEngineCoolantSite(int engineIndex, CoolantBreachType site, double leakRatePerSec)
    {
        if ((uint)engineIndex >= MaxEngines || site == CoolantBreachType.None || leakRatePerSec <= 0.0)
        {
            return;
        }
        if (_engineCoolingType[engineIndex] != CoolingType.Liquid)
        {
            return;
        }

        if (_coolantPressurized[engineIndex])
        {
            _coolantPressurized[engineIndex] = false;
            // High-pressure cap blowdown ejects an immediate surge (~6% coolant) on sudden depressurization.
            _engineCoolant[engineIndex] = DeterministicMath.Max(0.0, _engineCoolant[engineIndex] - 0.06);
            RaiseEvent(AirframeDamageEventFlags.CoolantDepressurized);
        }

        if (site > _coolantBreachType[engineIndex])
        {
            _coolantBreachType[engineIndex] = site;
        }

        _engineCoolantLeak[engineIndex] = DeterministicMath.Clamp(
            _engineCoolantLeak[engineIndex] + leakRatePerSec, 0.0, 0.35);
        SyncFluidNibbleCacheOnly();
        _extDirtySectionMask |= IronSkies.FlightModel.Net.DamageExtNetProtocol.SectionWearAndLeaks;
        _revision++;
    }

    /// <summary>Routes an oil cooler/gallery (pressurized) or oil tank (gravity) hit into engine <paramref name="engineIndex"/>.</summary>
    public void DamageEngineOilSite(int engineIndex, bool pressurizedCooler, double leakRatePerSec)
    {
        if ((uint)engineIndex >= MaxEngines || leakRatePerSec <= 0.0)
        {
            return;
        }
        if (_engineCoolingType[engineIndex] == CoolingType.Rocket)
        {
            return;
        }

        _oilPressurizedSiteLeak[engineIndex] |= pressurizedCooler;
        _engineOilLeak[engineIndex] = DeterministicMath.Clamp(
            _engineOilLeak[engineIndex] + leakRatePerSec, 0.0, 0.35);
        _revision++;
    }

    /// <summary>Knocks out <paramref name="count"/> cylinders on an air-cooled radial engine (Spec 0158).</summary>
    public void KnockOutCylinder(int engineIndex, int count = 1)
    {
        if ((uint)engineIndex >= MaxEngines || count <= 0 || _engineCoolingType[engineIndex] != CoolingType.AirRadial)
        {
            return;
        }

        int maxCyl = System.Math.Max(1, _engineCylinderCount[engineIndex]);
        int next = System.Math.Min(maxCyl, _deadCylinders[engineIndex] + count);
        if (next > _deadCylinders[engineIndex])
        {
            _deadCylinders[engineIndex] = (byte)next;
            RaiseEvent(AirframeDamageEventFlags.CylinderKnockedOut);
            _revision++;
        }
    }

    /// <summary>Degrades cowling/baffle cooling integrity on an air-cooled radial engine (Spec 0158).</summary>
    public void DamageEngineBaffles(int engineIndex, double amount)
    {
        if ((uint)engineIndex >= MaxEngines || amount <= 0.0 || _engineCoolingType[engineIndex] != CoolingType.AirRadial)
        {
            return;
        }

        double next = DeterministicMath.Clamp(_baffleIntegrity[engineIndex] - amount, 0.0, 1.0);
        if (next < _baffleIntegrity[engineIndex])
        {
            _baffleIntegrity[engineIndex] = next;
            _revision++;
        }
    }

    /// <summary>Applies ballistic compressor/turbine blade damage (0..1) on an axial turbojet engine (Spec 0158).</summary>
    public void DamageJetBlades(int engineIndex, double amount)
    {
        if ((uint)engineIndex >= MaxEngines || amount <= 0.0 || _engineCoolingType[engineIndex] != CoolingType.AxialJet)
        {
            return;
        }

        double next = DeterministicMath.Clamp(_jetBladeDamage[engineIndex] + amount, 0.0, 1.0);
        if (next > _jetBladeDamage[engineIndex])
        {
            _jetBladeDamage[engineIndex] = next;
            RaiseEvent(AirframeDamageEventFlags.CompressorSurgeDamage);
            _revision++;
        }
    }

    /// <summary>Evaluates Me 163 hypergolic T-Stoff + C-Stoff cross-breach reactivity and raises deflagration if both leak.</summary>
    public void CheckHypergolicReactivity(bool forceCrossBreach = false)
    {
        if (_fuelType != FuelType.HypergolicRocket || _hypergolicDeflagration)
        {
            return;
        }

        bool bothLeaking = HasTStoffBreach && HasCStoffBreach;
        bool crossWithBothPresent = forceCrossBreach
            && _tankFuelFraction[0] > 0.0
            && (_tankFuelFraction[1] > 0.0 || _tankFuelFraction[2] > 0.0);
        if (bothLeaking || crossWithBothPresent)
        {
            _hypergolicDeflagration = true;
            RaiseEvent(AirframeDamageEventFlags.HypergolicDeflagration);
            IgniteEngine(0, 0.90, FireClass.PressurizedFuelLine);
            IgniteZone(0, 0.85, FireClass.FuelTank);
            _revision++;
        }
    }

    /// <summary>
    /// Integrates windscreen oil obscuration (<c>0..0.92</c>) strictly from nose-mounted tractor engines
    /// leaking oil, with gentle IAS thinning while never clearing completely (Spec 0158).
    /// </summary>
    public void StepWindscreenOil(double dt, double iasMs)
    {
        if (dt <= 0.0)
        {
            return;
        }

        double noseOilLeakSum = 0.0;
        for (int e = 0; e < _engineCount; e++)
        {
            if (IsTractorNoseEngine(e) && _engineOilLeak[e] > 0.0 && _engineOil[e] > 0.0)
            {
                noseOilLeakSum += _engineOilLeak[e];
            }
        }

        if (noseOilLeakSum > 0.0)
        {
            // k_spray scaled so moderate/heavy nose oil leak coats windscreen over ~10-35 s up to 0.92.
            double sprayRate = 3.2 * noseOilLeakSum * (1.0 - _windscreenOil / MaxWindscreenOil);
            _windscreenOil = DeterministicMath.Clamp(_windscreenOil + sprayRate * dt, 0.0, MaxWindscreenOil);
            if (_windscreenOil > 0.02)
            {
                _windscreenOilCoated = true;
            }
        }
        else if (_windscreenOilCoated && _windscreenOil > 0.15 && iasMs > 20.0)
        {
            double thin = 0.0025 * DeterministicMath.Clamp(iasMs / 100.0, 0.2, 2.0) * (_windscreenOil - 0.15) * dt;
            _windscreenOil = DeterministicMath.Max(0.15, _windscreenOil - thin);
        }
    }

    /// <summary>Applies external coolant vapor boil-off fraction from <see cref="Propulsion.EngineModel"/>.</summary>
    public void ApplyCoolantBoilOff(int engineIndex, double deltaFraction)
    {
        if ((uint)engineIndex >= MaxEngines || deltaFraction <= 0.0 || _engineCoolingType[engineIndex] != CoolingType.Liquid)
        {
            return;
        }

        double next = DeterministicMath.Max(0.0, _engineCoolant[engineIndex] - deltaFraction);
        if (next != _engineCoolant[engineIndex])
        {
            _engineCoolant[engineIndex] = next;
            SyncFluidNibbleRevision();
        }
    }
}
