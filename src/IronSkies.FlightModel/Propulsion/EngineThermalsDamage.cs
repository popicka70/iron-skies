using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Propulsion;

public sealed partial class EngineModel
{
    private const double GlycolBoilingSeaLevelC = 104.5;
    private const double SeaLevelPressureKpa = 101.325;
    private const double OilPressureCriticalPsi = 25.0;
    private const double RadialDetonationChtC = 260.0;
    private const double RadialSeizureChtC = 300.0;

    private double _iasMs = 80.0;
    private double _propwashMs = 20.0;
    private bool _hasFlightContext;
    private CoolantBreachType _coolantBreach = CoolantBreachType.None;
    private bool _coolantPressurized = true;
    private bool _wasCoolantPressurized = true;
    private bool _coolantBoiling;
    private double _coolantBoilPointC = GlycolBoilingSeaLevelC;
    private double _vaporQuality;
    private double _pendingCoolantBoilOff;
    private int _deadCylinders;
    private double _baffleIntegrity = 1.0;
    private bool _electricalFailed;
    private bool _propGovernorRunaway;
    private double _governorRpmFactor = 1.0;
    private double _governorEfficiencyScale = 1.0;
    private double _lockedPitchFraction = -1.0;
    private bool _oilPressureCriticalRaised;
    private bool _propGovernorRunawayRaised;
    private AirframeDamageEventFlags _pendingEvents;

    /// <summary>True when liquid coolant is actively boiling / vapor-locking (Spec 0158).</summary>
    public bool CoolantBoiling => _coolantBoiling;

    /// <summary>Current 70/30 water-glycol saturation boiling point (°C, Spec 0158).</summary>
    public double CoolantBoilPointC => _coolantBoilPointC;

    /// <summary>Flash-boil vapor quality <c>x_v</c> (0..1) collapsing liquid convective conductance.</summary>
    public double CoolantVaporQuality => _vaporQuality;

    /// <summary>Number of dead/knocked-out cylinders on an air-cooled radial engine (Spec 0158).</summary>
    public int DeadCylinders => _deadCylinders;

    /// <summary>Air-cooled radial cowling/baffle integrity (0..1, Spec 0158).</summary>
    public double BaffleIntegrity => _baffleIntegrity;

    /// <summary>True while an oil-starved hydromatic governor is in fine-pitch overspeed runaway.</summary>
    public bool PropGovernorRunaway => _propGovernorRunaway;

    /// <summary>
    /// Computes the 70/30 water-glycol saturation boiling point (°C) at system pressure
    /// <paramref name="systemPressureKpa"/>: <c>104.5 + 29.8*ln(p_r) + 1.8*(ln(p_r))^2</c> (Spec 0158).
    /// </summary>
    public static double ComputeGlycolBoilPointC(double systemPressureKpa)
    {
        double pr = DeterministicMath.Max(0.10, systemPressureKpa / SeaLevelPressureKpa);
        double lnPr = DeterministicMath.Log(pr);
        return GlycolBoilingSeaLevelC + 29.8 * lnPr + 1.8 * lnPr * lnPr;
    }

    /// <summary>
    /// Supplies per-step flight airflow and propulsion-damage context without allocating (Spec 0158).
    /// </summary>
    public void SetFlightAndDamageContext(
        double iasMs,
        double propwashMs,
        CoolantBreachType coolantBreach,
        bool coolantPressurized,
        int deadCylinders,
        double baffleIntegrity,
        bool electricalFailed)
    {
        _hasFlightContext = true;
        _iasMs = double.IsFinite(iasMs) ? DeterministicMath.Max(0.0, iasMs) : 0.0;
        _propwashMs = double.IsFinite(propwashMs) ? DeterministicMath.Max(0.0, propwashMs) : 0.0;
        _coolantBreach = _config.CoolingType == CoolingType.Liquid ? coolantBreach : CoolantBreachType.None;
        _coolantPressurized = _config.CoolingType == CoolingType.Liquid && coolantPressurized;
        int nCyl = _config.EffectiveCylinderCount;
        _deadCylinders = _config.CoolingType == CoolingType.AirRadial
            ? System.Math.Clamp(deadCylinders, 0, nCyl)
            : 0;
        _baffleIntegrity = double.IsFinite(baffleIntegrity)
            ? DeterministicMath.Clamp(baffleIntegrity, 0.0, 1.0)
            : 1.0;
        _electricalFailed = electricalFailed;
    }

    /// <summary>Consumes deterministic propulsion events raised on the last step (Spec 0158/0159).</summary>
    public AirframeDamageEventFlags ConsumePendingEvents()
    {
        AirframeDamageEventFlags flags = _pendingEvents;
        _pendingEvents = AirframeDamageEventFlags.None;
        return flags;
    }

    /// <summary>Consumes coolant fraction boiled off during the last step so <see cref="AirframeDamageState"/> stays synced.</summary>
    public double ConsumePendingCoolantBoilOff()
    {
        double delta = _pendingCoolantBoilOff;
        _pendingCoolantBoilOff = 0.0;
        return delta;
    }

    private double ComputeAirFlowCoolingFactor(double densityRatio)
    {
        if (!_hasFlightContext)
        {
            return 1.0;
        }
        double sigmaSqrt = DeterministicMath.Sqrt(DeterministicMath.Max(0.15, densityRatio));
        double vEff = _iasMs + 0.65 * _propwashMs;
        return DeterministicMath.Clamp(0.65 + 0.45 * sigmaSqrt * (vEff / 100.0), 0.65, 1.65);
    }

    private void StepPropellerGovernor(
        double throttle, double ratedMaxRpm, double dt, ref double targetRpm)
    {
        bool oilLost = OilLevel < 0.99 && OilPressurePsi < OilPressureCriticalPsi;
        if (oilLost && !_oilPressureCriticalRaised)
        {
            _oilPressureCriticalRaised = true;
            _pendingEvents |= AirframeDamageEventFlags.OilPressureCritical;
        }

        double govBlend = DeterministicMath.Clamp(dt / 1.8, 0.0, 1.0);
        switch (_config.PropGovernorType)
        {
            case PropGovernorType.CounterweightHydraulic:
            {
                double desired = oilLost ? 0.62 : 1.0;
                _governorRpmFactor += (desired - _governorRpmFactor) * govBlend;
                _governorEfficiencyScale = oilLost ? 0.86 : 1.0;
                _propGovernorRunaway = false;
                if (oilLost)
                {
                    targetRpm *= _governorRpmFactor;
                }
                break;
            }
            case PropGovernorType.HydromaticDoubleActing:
            {
                if (oilLost)
                {
                    // Fine-pitch oil-loss overspeed runaway (115–130% RPM) until feathered.
                    double airOverspeed = 1.21 + DeterministicMath.Clamp((_iasMs - 55.0) / 150.0, 0.0, 0.07);
                    _governorRpmFactor += (airOverspeed - _governorRpmFactor) * govBlend;
                    _governorEfficiencyScale = 0.78;
                    _propGovernorRunaway = true;
                    if (!_propGovernorRunawayRaised)
                    {
                        _propGovernorRunawayRaised = true;
                        _pendingEvents |= AirframeDamageEventFlags.PropGovernorRunaway;
                    }
                    double runawayRpm = ratedMaxRpm * _governorRpmFactor;
                    targetRpm = DeterministicMath.Max(targetRpm, runawayRpm);
                }
                else
                {
                    _governorRpmFactor += (1.0 - _governorRpmFactor) * govBlend;
                    _governorEfficiencyScale = 1.0;
                    _propGovernorRunaway = false;
                }
                break;
            }
            case PropGovernorType.ElectricVdmOrCurtiss:
            {
                // Electric pitch motor is immune to oil-pressure loss; electrical bus loss locks pitch.
                _propGovernorRunaway = false;
                if (_electricalFailed)
                {
                    if (_lockedPitchFraction < 0.0)
                    {
                        _lockedPitchFraction = ratedMaxRpm > 0.0
                            ? DeterministicMath.Clamp(_rpm / ratedMaxRpm, 0.35, 1.0)
                            : 0.75;
                    }
                    double speedShift = 0.25 * (_iasMs - 95.0) / 100.0;
                    double fixedPitchFactor = DeterministicMath.Clamp(
                        0.82 + 0.18 * throttle + speedShift, 0.65, 1.18);
                    _governorRpmFactor += (fixedPitchFactor - _governorRpmFactor) * govBlend;
                    _governorEfficiencyScale = 0.92;
                    targetRpm = ratedMaxRpm * _lockedPitchFraction * _governorRpmFactor;
                }
                else
                {
                    _lockedPitchFraction = -1.0;
                    _governorRpmFactor += (1.0 - _governorRpmFactor) * govBlend;
                    _governorEfficiencyScale = 1.0;
                }
                break;
            }
            default:
            {
                _governorRpmFactor = 1.0;
                _governorEfficiencyScale = 1.0;
                _propGovernorRunaway = false;
                break;
            }
        }
    }

    private double ComputeDeadCylinderPowerFactor()
    {
        if (_config.CoolingType != CoolingType.AirRadial || _deadCylinders <= 0)
        {
            return 1.0;
        }
        int nCyl = _config.EffectiveCylinderCount;
        if (_deadCylinders >= nCyl)
        {
            _selfSeized = true;
            return 0.0;
        }
        return DeterministicMath.Clamp(1.0 - 1.15 * _deadCylinders / nCyl, 0.0, 1.0);
    }

    private double ComputeThermalPowerDerate()
    {
        if (_config.CoolingType == CoolingType.AirRadial)
        {
            if (_baffleIntegrity < 0.99 && _coolantC > RadialDetonationChtC)
            {
                return DeterministicMath.Clamp(1.0 - (_coolantC - RadialDetonationChtC) / 55.0, 0.30, 1.0);
            }
            if (_coolantC > _config.CoolantMaxC)
            {
                return DeterministicMath.Clamp(1.0 - (_coolantC - _config.CoolantMaxC) / 30.0, 0.25, 1.0);
            }
            return 1.0;
        }

        if (_coolantC > _config.CoolantMaxC)
        {
            return DeterministicMath.Clamp(1.0 - (_coolantC - _config.CoolantMaxC) / 30.0, 0.25, 1.0);
        }
        return 1.0;
    }

    private void StepCoolantOilThermalsAndWear(
        double throttle,
        double heat,
        double thermalHeat,
        double radiatorInput,
        in AtmosphereSample atmosphere,
        double ambientC,
        double dt)
    {
        bool isAirCooled = _config.CoolingType == CoolingType.AirRadial;
        double airFlowFactor = ComputeAirFlowCoolingFactor(atmosphere.DensityRatio);
        double h0 = 0.020 + 0.060 * radiatorInput * airFlowFactor;
        double throttleDemand = DeterministicMath.Max(heat, throttle * 0.72);

        if (!isAirCooled)
        {
            // Liquid-cooled pressurized 70/30 water-glycol boiling & flash-boil vapor lock (Spec 0158).
            double pAmbKpa = DeterministicMath.Max(10.0, atmosphere.PressurePa * 0.001);
            double capKpa = _config.EffectiveCoolantCapPressureKpa;
            bool breached = _coolantBreach != CoolantBreachType.None
                || !_coolantPressurized
                || CoolantLevel < 0.98;
            if (_wasCoolantPressurized && breached)
            {
                _wasCoolantPressurized = false;
                _pendingEvents |= AirframeDamageEventFlags.CoolantDepressurized;
                double ambBoil = ComputeGlycolBoilPointC(pAmbKpa);
                if (_coolantC > ambBoil)
                {
                    _pendingCoolantBoilOff += 0.06;
                }
            }

            double pSysKpa = pAmbKpa + (breached ? 0.0 : capKpa);
            _coolantBoilPointC = ComputeGlycolBoilPointC(pSysKpa);

            if (breached)
            {
                double superheat = DeterministicMath.Max(0.0, _coolantC - _coolantBoilPointC);
                double siteVaporFloor = _coolantBreach switch
                {
                    CoolantBreachType.Header => _coolantC >= _coolantBoilPointC - 3.0 ? 0.35 : 0.0,
                    CoolantBreachType.Jacket => 0.55,
                    _ => 0.0,
                };
                double targetXv = DeterministicMath.Max(siteVaporFloor, DeterministicMath.Clamp(superheat / 22.0, 0.0, 1.0));
                double xvTau = targetXv > _vaporQuality ? 1.5 : 5.0;
                _vaporQuality += (targetXv - _vaporQuality) * DeterministicMath.Clamp(dt / xvTau, 0.0, 1.0);
                _vaporQuality = DeterministicMath.Clamp(_vaporQuality, 0.0, 1.0);

                bool wasBoiling = _coolantBoiling;
                _coolantBoiling = _vaporQuality > 0.08;
                if (!wasBoiling && _vaporQuality > 0.15)
                {
                    _pendingEvents |= AirframeDamageEventFlags.CoolantFlashBoil;
                }

                if (superheat > 0.0 && CoolantLevel > 0.0)
                {
                    double boilRate = (0.0020 + 0.00025 * superheat) * (0.35 + 0.65 * heat);
                    _pendingCoolantBoilOff += boilRate * dt;
                }
            }
            else
            {
                _vaporQuality = DeterministicMath.Max(0.0, _vaporQuality - 0.25 * dt);
                _coolantBoiling = false;
            }

            double fCool = DeterministicMath.Clamp(CoolantLevel, 0.02, 1.0);
            double airBlockFloor = 0.0075 + 0.13 * h0 * (1.0 - DeterministicMath.Clamp(throttleDemand, 0.0, 1.0));
            double coolantCooling = breached
                ? DeterministicMath.Max(airBlockFloor, h0 * (1.0 - 0.85 * _vaporQuality) * DeterministicMath.Pow(fCool, 0.6))
                : h0;
            double dryHeatScale = throttleDemand * DeterministicMath.Clamp(throttleDemand / 0.60, 0.35, 1.0);
            double extraCoolantHeat = breached && throttleDemand > 0.08
                ? (1.0 - DeterministicMath.Clamp(CoolantLevel, 0.0, 1.0)) * 4.8 * dryHeatScale
                : 0.0;
            double maxCoolantClamp = breached ? 310.0 : 250.0;
            _coolantC += (4.25 * thermalHeat + extraCoolantHeat - coolantCooling * (_coolantC - ambientC)) * dt;
            _coolantC = DeterministicMath.Clamp(_coolantC, ambientC, maxCoolantClamp);
        }
        else
        {
            // Air-cooled radial: zero liquid coolant loop; _coolantC tracks CHT modulated by cowling baffles.
            _coolantBoiling = false;
            _vaporQuality = 0.0;
            _coolantBoilPointC = RadialSeizureChtC;
            bool baffleDamaged = _baffleIntegrity < 0.99;
            double chtCooling = baffleDamaged
                ? DeterministicMath.Max(0.007, h0 * (0.30 + 0.70 * _baffleIntegrity))
                : h0;
            double extraBaffleHeat = baffleDamaged && heat > 0.08
                ? (1.0 - _baffleIntegrity) * 4.8 * thermalHeat
                : 0.0;
            double maxChtClamp = baffleDamaged ? 360.0 : 250.0;
            _coolantC += (4.25 * thermalHeat + extraBaffleHeat - chtCooling * (_coolantC - ambientC)) * dt;
            _coolantC = DeterministicMath.Clamp(_coolantC, ambientC, maxChtClamp);
        }

        // Viscous oil-film thermal & boundary-friction model (Spec 0158; removes 12.0 s hard cliff).
        // Total-loss WW1 rotaries consume castor oil continuously in normal flight, so lubrication
        // only enters boundary friction once the oil tank actually runs low (< 15%).
        bool oilDepleted = _config.IsRotary ? OilLevel < 0.15 : OilLevel < 0.99;
        double oilCooling = (0.010 + 0.030 * radiatorInput * airFlowFactor)
            * (oilDepleted ? DeterministicMath.Clamp(OilLevel, 0.08, 1.0) : 1.0);
        double oilPsi = OilPressurePsi;
        double phiFilm = DeterministicMath.Clamp(oilPsi / OilPressureCriticalPsi, 0.0, 1.0)
            * DeterministicMath.Clamp(1.0 - DeterministicMath.Max(0.0, _oilC - 115.0) / 65.0, 0.15, 1.0);
        double rpmRatio = _config.MaxRpm > 0.0
            ? DeterministicMath.Clamp(_rpm / _config.MaxRpm, 0.0, 1.35)
            : 0.5;
        double boundaryFricHeat = oilDepleted
            ? (1.0 - phiFilm) * 4.8 * (0.25 + 0.75 * rpmRatio * rpmRatio)
            : 0.0;
        _oilC += (2.0 * thermalHeat + boundaryFricHeat - oilCooling * (_oilC - ambientC)) * dt;
        _oilC = DeterministicMath.Clamp(_oilC, ambientC, 240.0);

        // Coupled progressive thermal & bearing seizure wear (no arbitrary 12 s cliff).
        double wearRate = 0.0;
        double load = DeterministicMath.Max(0.08, throttleDemand);
        if (!isAirCooled)
        {
            bool coolantDamaged = _coolantBreach != CoolantBreachType.None
                || !_coolantPressurized
                || CoolantLevel < 0.98;
            double wearThresholdC = coolantDamaged ? _config.CoolantMaxC + 5.0 : _config.CoolantMaxC + 25.0;
            double coolantExcess = _coolantC - wearThresholdC;
            if (coolantExcess > 0.0)
            {
                double siteMult = _coolantBreach switch
                {
                    CoolantBreachType.Jacket => 0.42,
                    CoolantBreachType.Header => 0.13,
                    CoolantBreachType.Radiator => 0.65,
                    _ => 1.0,
                };
                double dryFrac = 1.0 - DeterministicMath.Clamp(CoolantLevel, 0.0, 1.0);
                double dryBlockBoost = CoolantLevel < 0.20 ? 3.8 * (0.20 - CoolantLevel) / 0.20 : 0.0;
                double dryMult = coolantDamaged ? (1.0 + 1.5 * dryFrac + dryBlockBoost) : 0.35;
                wearRate += (coolantExcess / 40.0) * 0.015 * siteMult * dryMult * load * (0.35 + 0.65 * load);
            }
        }
        else if (_baffleIntegrity < 0.99 && _coolantC > RadialSeizureChtC)
        {
            double chtExcess = _coolantC - RadialSeizureChtC;
            wearRate += (chtExcess / 30.0) * 0.024 * load;
        }

        if (oilDepleted)
        {
            double dryFilm = 1.0 - phiFilm;
            wearRate += 0.0072 * dryFilm * dryFilm * (0.34 + 0.66 * rpmRatio * rpmRatio);
            if (_oilC > _config.OilMaxC + 15.0)
            {
                wearRate += ((_oilC - (_config.OilMaxC + 15.0)) / 50.0) * 0.0025 * DeterministicMath.Max(0.20, rpmRatio);
            }
        }
        else if (_oilC > _config.OilMaxC + 48.0)
        {
            wearRate += ((_oilC - (_config.OilMaxC + 48.0)) / 35.0) * 0.030 * load;
        }

        if (wearRate > 0.0)
        {
            _thermalWear = DeterministicMath.Clamp(_thermalWear + wearRate * dt, 0.0, 1.0);
            if (_thermalWear >= 1.0)
            {
                _selfSeized = true;
            }
        }
    }

    public void CaptureThermalSnapshot(out EngineThermalSnapshot snapshot)
    {
        snapshot = new EngineThermalSnapshot
        {
            Rpm = _rpm,
            StartupRemainingSec = _startupRemainingSec,
            CoolantLevel = CoolantLevel,
            OilLevel = OilLevel,
            CoolantC = _coolantC,
            OilC = _oilC,
            BoostSeconds = _boostSeconds,
            TakeoffSeconds = _takeoffSeconds,
            ThermalWear = _thermalWear,
            SputterPhase = _sputterPhase,
            VaporQuality = _vaporQuality,
            CoolantBoilPointC = _coolantBoilPointC,
            PendingCoolantBoilOff = _pendingCoolantBoilOff,
            GovernorRpmFactor = _governorRpmFactor,
            GovernorEfficiencyScale = _governorEfficiencyScale,
            LockedPitchFraction = _lockedPitchFraction,
            ExternalSeized = _externalSeized,
            SelfSeized = _selfSeized,
            FuelStarved = _fuelStarved,
            CoolantBoiling = _coolantBoiling,
            WasCoolantPressurized = _wasCoolantPressurized,
            PropGovernorRunaway = _propGovernorRunaway,
            OilPressureCriticalRaised = _oilPressureCriticalRaised,
            PropGovernorRunawayRaised = _propGovernorRunawayRaised,
            BlipCut = _blipCut,
            PendingEvents = (uint)_pendingEvents,
        };
    }

    public void RestoreThermalSnapshot(in EngineThermalSnapshot snapshot)
    {
        _rpm = snapshot.Rpm;
        _startupRemainingSec = snapshot.StartupRemainingSec;
        CoolantLevel = snapshot.CoolantLevel;
        OilLevel = snapshot.OilLevel;
        _coolantC = snapshot.CoolantC;
        _oilC = snapshot.OilC;
        _boostSeconds = snapshot.BoostSeconds;
        _takeoffSeconds = snapshot.TakeoffSeconds;
        _thermalWear = snapshot.ThermalWear;
        _sputterPhase = snapshot.SputterPhase;
        _vaporQuality = snapshot.VaporQuality;
        _coolantBoilPointC = snapshot.CoolantBoilPointC;
        _pendingCoolantBoilOff = snapshot.PendingCoolantBoilOff;
        _governorRpmFactor = snapshot.GovernorRpmFactor;
        _governorEfficiencyScale = snapshot.GovernorEfficiencyScale;
        _lockedPitchFraction = snapshot.LockedPitchFraction;
        _externalSeized = snapshot.ExternalSeized;
        _selfSeized = snapshot.SelfSeized;
        _fuelStarved = snapshot.FuelStarved;
        _coolantBoiling = snapshot.CoolantBoiling;
        _wasCoolantPressurized = snapshot.WasCoolantPressurized;
        _propGovernorRunaway = snapshot.PropGovernorRunaway;
        _oilPressureCriticalRaised = snapshot.OilPressureCriticalRaised;
        _propGovernorRunawayRaised = snapshot.PropGovernorRunawayRaised;
        _blipCut = snapshot.BlipCut;
        _pendingEvents = (AirframeDamageEventFlags)snapshot.PendingEvents;
    }
}
