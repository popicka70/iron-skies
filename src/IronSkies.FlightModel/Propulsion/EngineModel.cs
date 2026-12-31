using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Propulsion;

/// <summary>
/// Simplified but stateful piston engine: power follows the altitude table at full
/// throttle, with RPM lag, manifold pressure, mixture cutoff, coolant/oil temperatures,
/// radiator cooling and an over-boost timer that eventually derates the engine.
///
/// This is not a thermodynamic model. It produces the right *behaviour* (heat soak,
/// radiator trade-off, boost limits) for the cockpit and for mission design.
/// One instance is stepped per installed engine (see <see cref="EngineDefinition"/>).
/// </summary>
public sealed partial class EngineModel : IEngineModel
{
    private readonly EngineDefinition _config;
    private double _rpm;
    private double _coolantC;
    private double _oilC;
    private double _boostSeconds;
    private double _takeoffSeconds;
    private bool _externalSeized;
    private bool _selfSeized;
    private bool _fuelStarved;
    private bool _ignitionEnabled = true;
    private bool _blipCut;
    private double _startupRemainingSec;
    private double _thermalWear;
    private double _sputterPhase;
    private readonly double _frictionPowerW;
    private readonly double _discAreaM2;

    /// <summary>Electric starter + combustion catch sequence duration (s, Spec 0132).</summary>
    public const double StartupDurationSeconds = 4.2;
    private const double StartupCrankPhaseSeconds = 2.0;
    private const double StarterCrankRpm = 115.0;

    public EngineModel(EngineDefinition config, double ambientC = 15.0)
    {
        _config = config;
        _rpm = config.IdleRpm;
        _coolantC = ambientC + 25.0;
        _oilC = ambientC + 20.0;
        _frictionPowerW = FrictionPowerFraction * MaxPowerWatts(0.0, 1.0);
        _discAreaM2 = DeterministicMath.Pi
            * config.PropellerDiameterM * config.PropellerDiameterM * 0.25;
    }

    public string Id => _config.Id;
    public double Rpm => _rpm;

    public void SyncRpmForNetwork(double rpm)
    {
        if (double.IsFinite(rpm) && rpm > 0.0)
        {
            _rpm = DeterministicMath.Clamp(rpm, 0.0, _config.MaxRpm * 1.15);
        }
    }
    public double ManifoldPressureInHg { get; private set; }
    public double CoolantC => _coolantC;
    public double OilC => _oilC;
    public double BoostSeconds => _boostSeconds;
    public double TakeoffSeconds => _takeoffSeconds;
    public double PowerWatts { get; private set; }
    public double FuelBurnKgPerSecond { get; private set; }

    /// <summary>Battle-damage power multiplier supplied by the aircraft.</summary>
    public double PowerScale { get; set; } = 1.0;

    /// <summary>Remaining coolant fraction (0…1); 1 = intact.</summary>
    public double CoolantLevel { get; set; } = 1.0;

    /// <summary>Remaining oil fraction (0…1); 1 = intact.</summary>
    public double OilLevel { get; set; } = 1.0;

    /// <summary>A seized engine produces no power and winds down to zero RPM.</summary>
    public bool Seized
    {
        get => _externalSeized || _selfSeized;
        set => _externalSeized = value;
    }

    /// <summary>A feathered engine is stopped and its propeller drag is minimised.</summary>
    public bool Feathered { get; set; }

    /// <summary>True while a dead engine's propeller is still being turned by the airflow.</summary>
    public bool Windmilling => Seized && !Feathered && _rpm > 1.0;

    /// <summary>Piston engines are never the turbojet model.</summary>
    public bool IsJet => false;

    /// <summary>Piston engines are never the rocket model.</summary>
    public bool IsRocket => false;

    /// <summary>True for WW1 air-cooled rotary engines supporting blip-switch ignition cuts (ADR-0072).</summary>
    public bool IsRotary => _config.IsRotary;

    /// <summary>True while the pilot holds the rotary blip switch, momentarily grounding magneto ignition.</summary>
    public bool BlipCut
    {
        get => _config.IsRotary && _blipCut;
        set => _blipCut = _config.IsRotary && value;
    }

    /// <summary>True once coolant or oil loss caused fatal thermal seizure (ADR-0020).</summary>
    public bool SelfSeized => _selfSeized;

    /// <summary>A piston engine never flames out.</summary>
    public bool FlamedOut => false;

    /// <summary>Permanent progressive internal thermal/lubrication wear (0..1).</summary>
    public double ThermalWear => _thermalWear;

    /// <summary>Oil pressure (0..100 psi; nominal ~70-80 psi healthy, drops with oil level and wear).</summary>
    public double OilPressurePsi
    {
        get
        {
            if (Seized || Feathered || _rpm <= 10.0)
            {
                return 0.0;
            }
            double rpmFactor = _config.MaxRpm > 0.0
                ? DeterministicMath.Clamp(0.45 + 0.55 * (_rpm / _config.MaxRpm), 0.0, 1.0)
                : 1.0;
            double wearFactor = DeterministicMath.Clamp(1.0 - 0.55 * _thermalWear, 0.25, 1.0);
            return DeterministicMath.Clamp(
                80.0 * DeterministicMath.Clamp(OilLevel, 0.0, 1.0) * wearFactor * rpmFactor, 0.0, 100.0);
        }
    }

    /// <summary>True when fuel available to the engine is exhausted (fuelKg &lt;= 0).</summary>
    public bool FuelStarved => _fuelStarved;

    /// <summary>Pilot ignition / fuel cut-off switch (default true; Spec 0132).</summary>
    public bool IgnitionEnabled
    {
        get => _ignitionEnabled;
        set
        {
            if (value == _ignitionEnabled)
            {
                return;
            }

            _ignitionEnabled = value;
            if (value)
            {
                if (!Seized && !Feathered && _rpm < _config.IdleRpm * 0.45)
                {
                    _startupRemainingSec = StartupDurationSeconds;
                }
            }
            else
            {
                _startupRemainingSec = 0.0;
            }
        }
    }

    /// <summary>True while the starter motor is cranking and catching up to idle RPM.</summary>
    public bool IsStarting => _ignitionEnabled && _startupRemainingSec > 0.0 && !Seized && !Feathered && !_fuelStarved;

    /// <summary>Numeric supercharger stage (0 = NA/jet, 1 = MS/low, 2 = FS/high).</summary>
    public int SuperchargerStageIndex => (int)ActiveSuperchargerStage;

    /// <summary>Active supercharger stage enum matching HUD/telemetry.</summary>
    public SuperchargerStage ActiveSuperchargerStage { get; private set; } = SuperchargerStage.Medium;

    /// <summary>Power multiplier applied by fuel-air mixture leaning (0..1).</summary>
    public double MixturePowerFactor { get; private set; } = 1.0;

    /// <summary>Specific fuel consumption / fuel-flow multiplier from mixture leaning.</summary>
    public double MixtureFuelScale { get; private set; } = 1.0;

    /// <summary>True when this engine has automatic altitude mixture compensation.</summary>
    public bool IsAutoMixture => _config.AutoMixtureControl;

    /// <summary>True when continuous mixture leaning physics are enabled on this engine.</summary>
    public bool IsMixtureLeaningEnabled => _config.MixtureLeaningEnabled;

    /// <summary>Supercharger gear selection mode (automatic crossover or manual override).</summary>
    public SuperchargerMode SuperchargerMode { get; set; } = SuperchargerMode.Auto;

    public readonly record struct MixtureEvaluation(
        double PowerFactor, double FuelScale, double ThermalFactor);

    /// <summary>Speed (m/s) below which the schedule thrust is fully blended to the static cap.</summary>
    private const double StaticBlendLowMs = 10.0;

    /// <summary>Speed (m/s) above which the schedule thrust is used unblended.</summary>
    private const double StaticBlendHighMs = 45.0;

    /// <summary>
    /// Power-limited propeller thrust: <c>T = clamp(η·P / V_eff, 0, T_static)</c>, with the
    /// airspeed clamped to 10…450 m/s exactly as the pre-S3 simulator did, so the piston
    /// trajectory is byte-identical.
    ///
    /// When the engine declares a <see cref="PropellerEfficiencySchedule"/> the constant
    /// efficiency is replaced by <c>η(J)</c> at <c>J = V/(n·D)</c> (n the current rpm, D the
    /// propeller diameter), with a smooth (C1) blend into the static-thrust cap below
    /// <see cref="StaticBlendHighMs"/> so a schedule whose η→0 at J→0 still gives the static
    /// thrust at the start of the take-off roll. Absent the schedule this method is the
    /// pre-spec constant-efficiency path, byte-identical.
    /// </summary>
    public double ThrustN(double airspeedMs, in AtmosphereSample atmosphere)
    {
        double effectiveSpeed = DeterministicMath.Clamp(airspeedMs, 10.0, 450.0);

        if (_config.PropellerEfficiencySchedule is not { } schedule
            || _config.PropellerDiameterM <= 0.0)
        {
            double availablePower = PowerWatts * _config.PropellerEfficiency;
            double thrust = DeterministicMath.Clamp(
                availablePower / effectiveSpeed, 0.0, _config.MaxStaticThrustN);
            return _governorEfficiencyScale < 1.0 ? thrust * _governorEfficiencyScale : thrust;
        }

        // Schedule path: η(J) at the current rpm, then a smooth blend into the static cap
        // at low speed (the schedule is faded out below the blend band, so the static thrust
        // is used at the start of the roll and the schedule takes over as speed builds).
        double revPerSecond = DeterministicMath.Max(_rpm, 1.0) / 60.0;
        double advanceRatio = effectiveSpeed / (revPerSecond * _config.PropellerDiameterM);
        double efficiency = schedule.EfficiencyAt(advanceRatio);
        double scheduleThrust = efficiency * PowerWatts / effectiveSpeed;

        double t = DeterministicMath.Clamp(
            (effectiveSpeed - StaticBlendLowMs) / (StaticBlendHighMs - StaticBlendLowMs),
            0.0, 1.0);
        t = t * t * (3.0 - 2.0 * t);
        double staticCap = DeterministicMath.Clamp(
            PowerWatts * _config.PropellerEfficiency / StaticBlendLowMs,
            0.0, _config.MaxStaticThrustN);
        double blended = staticCap + (scheduleThrust - staticCap) * t;
        double clamped = DeterministicMath.Clamp(blended, 0.0, staticCap);
        return _governorEfficiencyScale < 1.0 ? clamped * _governorEfficiencyScale : clamped;
    }

    /// <summary>
    /// Drag coefficient of a windmilling propeller in fine pitch, on disc area. NACA TR 464
    /// (Hartman 1933, fig. 4) measures 0.07-0.09 for two blades set 22-17 degrees; about 0.12
    /// for the three and four blades used here.
    /// </summary>
    public const double WindmillDragCoefficient = 0.12;

    /// <summary>
    /// Friction and pumping power of a closed-throttle engine at governed rpm as a fraction of
    /// its rated power. Merlin and V-1710 motoring data: about 210 hp at 3,000 rpm.
    /// </summary>
    private const double FrictionPowerFraction = 0.13;

    /// <summary>Shaft power per drag power of a propeller working as a turbine (estimate, TR 464).</summary>
    private const double TurbineEfficiency = 0.6;

    /// <summary>
    /// An idling propeller in fine pitch neither pulls nor drags at V = 1.1 n D (TR 464), which
    /// is 19-22 m/s for the geared propellers in the fleet.
    /// </summary>
    private const double IdleZeroThrustMs = 20.0;

    /// <summary>
    /// Drag of the propeller while the airflow turns the throttled engine (spec 0070). It grows
    /// with dynamic pressure until the engine's own friction is the limit, because the governor
    /// then coarsens the blades. It fades as engine power replaces that friction.
    /// </summary>
    public double IdlingPropellerDragN(double axialSpeedMs, in AtmosphereSample atmosphere)
    {
        if (Seized || Feathered || _discAreaM2 <= 0.0)
        {
            return 0.0;
        }

        double runawayDrag = _propGovernorRunaway && axialSpeedMs > IdleZeroThrustMs
            ? 0.5 * atmosphere.DensityKgM3 * axialSpeedMs * axialSpeedMs
                * _discAreaM2 * WindmillDragCoefficient * 0.65
            : 0.0;

        double brakingPowerW = _frictionPowerW - PowerWatts;
        if (axialSpeedMs <= IdleZeroThrustMs || brakingPowerW <= 0.0)
        {
            return runawayDrag;
        }

        double idle = IdleZeroThrustMs / axialSpeedMs;
        double finePitchDrag = 0.5 * atmosphere.DensityKgM3 * axialSpeedMs * axialSpeedMs
            * _discAreaM2 * WindmillDragCoefficient * (1.0 - idle * idle * idle)
            * (brakingPowerW / _frictionPowerW);
        double governedDrag = brakingPowerW / (TurbineEfficiency * axialSpeedMs);
        return DeterministicMath.Min(finePitchDrag, governedDrag) + runawayDrag;
    }

    /// <summary>
    /// Steps the engine. Controls are passed in so the caller can link one input to all
    /// engines or override a single engine without changing the model.
    /// </summary>
    public void Step(
        double throttleInput, double mixtureInput, double radiatorInput,
        in AtmosphereSample atmosphere, double dt, double fuelKg)
    {
        double ambientC = atmosphere.TemperatureK - 273.15;
        bool fuelStarved = fuelKg <= 0.0;
        _fuelStarved = fuelStarved;
        double throttle = fuelStarved ? 0.0 : throttleInput;
        bool takeoffRatingActive = _config.TakeoffPowerW > 0.0
            && throttle >= 1.0
            && atmosphere.AltitudeMeters < _config.TakeoffAltitudeLimitM
            && _takeoffSeconds < _config.TakeoffTimeLimitS;
        double gearboxOrCurvePowerW = MaxPowerWatts(atmosphere.AltitudeMeters, atmosphere.DensityRatio);
        double maxPowerW = takeoffRatingActive
            ? _config.TakeoffPowerW
            : gearboxOrCurvePowerW;
        double rpmScale = 0.55 + 0.45 * PowerScale;
        double ratedMaxRpm = takeoffRatingActive && _config.TakeoffRpm > 0.0
            ? _config.TakeoffRpm
            : _config.MaxRpm;
        double targetRpm = (_config.IdleRpm
            + (ratedMaxRpm - _config.IdleRpm) * throttle) * rpmScale;
        double rpmBlend = _config.RpmLagSeconds > 0.0
            ? DeterministicMath.Clamp(dt / _config.RpmLagSeconds, 0.0, 1.0)
            : 1.0;
        if (Seized || Feathered || fuelStarved || !_ignitionEnabled)
        {
            _startupRemainingSec = 0.0;
            _propGovernorRunaway = false;
            _coolantBoiling = false;
            _rpm += (0.0 - _rpm) * rpmBlend;
            if (_rpm < 1.0)
            {
                _rpm = 0.0;
            }
            ManifoldPressureInHg = 0.0;
            PowerWatts = 0.0;
            FuelBurnKgPerSecond = 0.0;
            MixturePowerFactor = 0.0;
            MixtureFuelScale = 0.0;
            _coolantC += (0.0 - 0.020 * (_coolantC - ambientC)) * dt;
            _oilC += (0.0 - 0.010 * (_oilC - ambientC)) * dt;
            _coolantC = DeterministicMath.Clamp(_coolantC, ambientC, 250.0);
            _oilC = DeterministicMath.Clamp(_oilC, ambientC, 200.0);
            return;
        }

        // WW1 rotary blip switch (coupe-contact, ADR-0072): instantaneously cuts magneto ignition
        // while letting the heavy spinning crankcase coast smoothly against airflow/windmilling,
        // and catches immediately on release without triggering a WW2 electric starter sequence.
        if (_config.IsRotary && _blipCut)
        {
            _startupRemainingSec = 0.0;
            double windmillTargetRpm = _hasFlightContext
                ? DeterministicMath.Clamp(_iasMs * 11.5, 0.0, _config.MaxRpm * 0.65)
                : 0.0;
            double rotaryCoastTau = DeterministicMath.Max(1.6, _config.RpmLagSeconds * 1.4);
            double coastBlend = DeterministicMath.Clamp(dt / rotaryCoastTau, 0.0, 1.0);
            _rpm += (windmillTargetRpm - _rpm) * coastBlend;
            if (_rpm < 1.0)
            {
                _rpm = 0.0;
            }
            ManifoldPressureInHg = 0.0;
            PowerWatts = 0.0;
            FuelBurnKgPerSecond = 0.0;
            MixturePowerFactor = 0.0;
            MixtureFuelScale = 0.0;
            _coolantC += (0.0 - 0.025 * (_coolantC - ambientC)) * dt;
            _oilC += (0.0 - 0.012 * (_oilC - ambientC)) * dt;
            _coolantC = DeterministicMath.Clamp(_coolantC, ambientC, 250.0);
            _oilC = DeterministicMath.Clamp(_oilC, ambientC, 200.0);
            return;
        }

        if (_startupRemainingSec > 0.0)
        {
            double elapsed = StartupDurationSeconds - _startupRemainingSec;
            _startupRemainingSec = DeterministicMath.Max(0.0, _startupRemainingSec - dt);
            bool hasCombustibleMix = !_config.MixtureLeaningEnabled
                ? mixtureInput > 0.1
                : EvaluateMixture(mixtureInput, atmosphere.DensityRatio, _config).PowerFactor > 0.0;
            if (elapsed < StartupCrankPhaseSeconds || !hasCombustibleMix)
            {
                double crankBlend = DeterministicMath.Clamp(dt / 0.45, 0.0, 1.0);
                _rpm += (StarterCrankRpm - _rpm) * crankBlend;
                ManifoldPressureInHg = 2.0;
                PowerWatts = 0.0;
                FuelBurnKgPerSecond = 0.0;
                MixturePowerFactor = 0.0;
                MixtureFuelScale = 0.0;
                _coolantC += (0.0 - 0.015 * (_coolantC - ambientC)) * dt;
                _oilC += (0.0 - 0.008 * (_oilC - ambientC)) * dt;
                _coolantC = DeterministicMath.Clamp(_coolantC, ambientC, 250.0);
                _oilC = DeterministicMath.Clamp(_oilC, ambientC, 200.0);
                if (!hasCombustibleMix && _startupRemainingSec <= 0.0)
                {
                    _ignitionEnabled = false;
                }
                return;
            }

            double catchFrac = DeterministicMath.Clamp(
                (elapsed - StartupCrankPhaseSeconds) / (StartupDurationSeconds - StartupCrankPhaseSeconds),
                0.0, 1.0);
            double catchTargetRpm = StarterCrankRpm + (_config.IdleRpm - StarterCrankRpm) * catchFrac;
            double catchBlend = DeterministicMath.Clamp(dt / 0.35, 0.0, 1.0);
            _rpm += (catchTargetRpm - _rpm) * catchBlend;
            ManifoldPressureInHg = 4.0 + 4.0 * catchFrac;
            PowerWatts = 0.0;
            FuelBurnKgPerSecond = _config.FuelBurnKgPerSecondAtFullThrottle * 0.04 * catchFrac;
            MixturePowerFactor = catchFrac;
            MixtureFuelScale = 1.0;
            _coolantC += (0.8 * catchFrac - 0.015 * (_coolantC - ambientC)) * dt;
            _oilC += (0.4 * catchFrac - 0.008 * (_oilC - ambientC)) * dt;
            _coolantC = DeterministicMath.Clamp(_coolantC, ambientC, 250.0);
            _oilC = DeterministicMath.Clamp(_oilC, ambientC, 200.0);
            return;
        }

        // Mixture at/below idle cut-off starves combustion and coasts RPM down cleanly
        // (all 43 fleet piston aircraft enable MixtureLeaningEnabled; legacy disabled mode stays bit-identical).
        bool mixtureCutOff = _config.MixtureLeaningEnabled
            && EvaluateMixture(mixtureInput, atmosphere.DensityRatio, _config).PowerFactor <= 0.0;
        if (mixtureCutOff)
        {
            _rpm += (0.0 - _rpm) * rpmBlend;
            if (_rpm < 1.0)
            {
                _rpm = 0.0;
            }
            ManifoldPressureInHg = 0.0;
            PowerWatts = 0.0;
            FuelBurnKgPerSecond = 0.0;
            MixturePowerFactor = 0.0;
            MixtureFuelScale = 0.0;
            _coolantC += (0.0 - 0.020 * (_coolantC - ambientC)) * dt;
            _oilC += (0.0 - 0.010 * (_oilC - ambientC)) * dt;
            _coolantC = DeterministicMath.Clamp(_coolantC, ambientC, 250.0);
            _oilC = DeterministicMath.Clamp(_oilC, ambientC, 200.0);
            return;
        }

        double lowOilFrictionPenalty = OilLevel < 0.35
            ? ((0.35 - OilLevel) / 0.35) * 0.15
            : 0.0;
        double thermalFactor = _thermalWear > 0.0 || lowOilFrictionPenalty > 0.0
            ? DeterministicMath.Clamp(1.0 - _thermalWear * 0.85 - lowOilFrictionPenalty, 0.0, 1.0)
            : 1.0;
        bool lowFuelSputter = fuelKg > 0.0 && fuelKg < 2.5 && throttle > 0.1;
        bool wearSputter = _thermalWear > 0.35;
        double sputterFactor = 1.0;
        if (lowFuelSputter || wearSputter)
        {
            _sputterPhase += dt;
            if (lowFuelSputter)
            {
                double warn = (2.5 - fuelKg) / 2.5;
                double wave = 0.5 + 0.5 * DeterministicMath.Sin(_sputterPhase * 17.0)
                    * DeterministicMath.Sin(_sputterPhase * 5.3);
                sputterFactor = 1.0 - warn * 0.35 * wave;
            }
            if (wearSputter)
            {
                double severity = (_thermalWear - 0.35) / 0.65;
                double misfire = 0.5 + 0.5 * DeterministicMath.Sin(_sputterPhase * 23.0 + 0.7)
                    * DeterministicMath.Sin(_sputterPhase * 7.1);
                double wearDrop = 1.0 - severity * 0.45 * misfire;
                sputterFactor = DeterministicMath.Min(sputterFactor, wearDrop);
            }
        }
        double healthFactor = thermalFactor * sputterFactor;
        bool electricConstantSpeedHolding = _config.PropGovernorType == PropGovernorType.ElectricVdmOrCurtiss
            && !_electricalFailed
            && _thermalWear <= 0.35;
        if (healthFactor < 1.0 && !electricConstantSpeedHolding)
        {
            targetRpm *= DeterministicMath.Clamp(0.45 + 0.55 * healthFactor, 0.25, 1.0);
        }

        StepPropellerGovernor(throttle, ratedMaxRpm, dt, ref targetRpm);
        _rpm += (targetRpm - _rpm) * rpmBlend;

        double maxManifoldPressureInHg =
            takeoffRatingActive && _config.TakeoffManifoldPressureInHg > 0.0
                ? _config.TakeoffManifoldPressureInHg
                : _config.MaxManifoldPressureInHg;
        ManifoldPressureInHg = 8.0 + throttle * (maxManifoldPressureInHg - 8.0);

        if (ManifoldPressureInHg > 55.0)
        {
            _boostSeconds += dt;
        }

        double boostDerate = _boostSeconds > _config.BoostLimitSeconds
            ? DeterministicMath.Clamp(
                1.0 - (_boostSeconds - _config.BoostLimitSeconds) / 60.0, 0.40, 1.0)
            : 1.0;

        boostDerate *= ComputeThermalPowerDerate();
        double deadCylFactor = ComputeDeadCylinderPowerFactor();

        double heat;
        double thermalHeat;
        if (!_config.MixtureLeaningEnabled)
        {
            double mixture = mixtureInput > 0.1 ? 1.0 : 0.0;
            MixturePowerFactor = mixture;
            MixtureFuelScale = mixture > 0.0 ? 1.0 : 0.0;
            double nominalPowerW = maxPowerW * throttle * mixture * boostDerate * PowerScale;
            if (deadCylFactor < 1.0)
            {
                nominalPowerW *= deadCylFactor;
            }
            PowerWatts = healthFactor < 1.0 ? nominalPowerW * healthFactor : nominalPowerW;

            heat = maxPowerW > 0.0 ? nominalPowerW / maxPowerW : 0.0;
            thermalHeat = heat;

            FuelBurnKgPerSecond =
                _config.FuelBurnKgPerSecondAtFullThrottle * (0.05 + 0.95 * heat);
        }
        else
        {
            MixtureEvaluation mixEval = EvaluateMixture(
                mixtureInput, atmosphere.DensityRatio, _config);
            MixturePowerFactor = mixEval.PowerFactor;
            MixtureFuelScale = mixEval.FuelScale;
            double nominalPowerW = maxPowerW * throttle * mixEval.PowerFactor * boostDerate * PowerScale;
            if (deadCylFactor < 1.0)
            {
                nominalPowerW *= deadCylFactor;
            }
            PowerWatts = healthFactor < 1.0 ? nominalPowerW * healthFactor : nominalPowerW;

            heat = maxPowerW > 0.0 ? nominalPowerW / maxPowerW : 0.0;
            thermalHeat = heat * mixEval.ThermalFactor;

            FuelBurnKgPerSecond = mixEval.PowerFactor <= 0.0
                ? 0.0
                : _config.FuelBurnKgPerSecondAtFullThrottle
                    * (0.05 + 0.95 * heat) * mixEval.FuelScale;
        }

        StepCoolantOilThermalsAndWear(throttle, heat, thermalHeat, radiatorInput, in atmosphere, ambientC, dt);

        // Total-loss castor oil lubrication on WW1 rotaries (~2.75 h endurance at full RPM; ADR-0072).
        if (_config.IsRotary && !_selfSeized && _rpm > 50.0 && _config.MaxRpm > 0.0)
        {
            double oilDrain = 0.00010 * DeterministicMath.Clamp(_rpm / _config.MaxRpm, 0.15, 1.15) * dt;
            OilLevel = DeterministicMath.Max(0.0, OilLevel - oilDrain);
        }

        if (_selfSeized)
        {
            _propGovernorRunaway = false;
            ManifoldPressureInHg = 0.0;
            PowerWatts = 0.0;
            FuelBurnKgPerSecond = 0.0;
            MixturePowerFactor = 0.0;
            MixtureFuelScale = 0.0;
        }

        if (takeoffRatingActive)
        {
            _takeoffSeconds += dt;
        }
    }

    /// <summary>
    /// Evaluates continuous altitude-aware fuel-air mixture effects for piston engines.
    /// Guarantees exact (1.0, 1.0, 1.0) at sea level (sigma &gt;= 0.92) for mixture &gt;= 0.80.
    /// </summary>
    public static MixtureEvaluation EvaluateMixture(
        double mixtureInput, double densityRatio, EngineDefinition config)
    {
        double mix = double.IsFinite(mixtureInput)
            ? DeterministicMath.Clamp(mixtureInput, 0.0, 1.0)
            : 0.0;
        if (mix <= 0.10)
        {
            return new MixtureEvaluation(0.0, 0.0, 1.0);
        }

        if (config.AutoMixtureControl)
        {
            if (mix >= 0.80)
            {
                return new MixtureEvaluation(1.0, 1.0, 1.0);
            }

            if (mix >= 0.75)
            {
                double t = (mix - 0.75) / 0.05;
                double s = t * t * (3.0 - 2.0 * t);
                return new MixtureEvaluation(
                    0.94 + 0.06 * s,
                    0.85 + 0.15 * s,
                    1.08 - 0.08 * s);
            }

            if (mix >= 0.50)
            {
                return new MixtureEvaluation(0.94, 0.85, 1.08);
            }

            if (mix <= 0.20)
            {
                return new MixtureEvaluation(0.0, 0.0, 1.0);
            }

            double tLean = (mix - 0.20) / 0.30;
            double sLean = tLean * tLean * (3.0 - 2.0 * tLean);
            return new MixtureEvaluation(
                0.94 * sLean,
                0.85 * sLean,
                1.0 + 0.08 * sLean);
        }

        double sigma = double.IsFinite(densityRatio)
            ? DeterministicMath.Max(0.20, densityRatio)
            : 1.0;
        double phiEq = mix / sigma;
        double leanCut = config.LeanCutoutRatio;
        double richCut = config.RichCutoutRatio;
        if (phiEq <= leanCut || phiEq >= richCut)
        {
            return new MixtureEvaluation(0.0, 0.0, 1.0);
        }

        double plateauLow = DeterministicMath.Min(0.78, config.BestPowerMixture);
        double plateauHigh = DeterministicMath.Max(1.30, config.BestPowerMixture + 0.45);
        if (phiEq >= plateauLow && phiEq <= plateauHigh)
        {
            return new MixtureEvaluation(1.0, 1.0, 1.0);
        }

        if (phiEq < plateauLow)
        {
            double bestEcon = DeterministicMath.Min(config.BestEconomyMixture, plateauLow - 0.05);
            if (phiEq >= bestEcon)
            {
                double t = (phiEq - bestEcon) / DeterministicMath.Max(0.05, plateauLow - bestEcon);
                double s = t * t * (3.0 - 2.0 * t);
                return new MixtureEvaluation(
                    0.92 + 0.08 * s,
                    0.85 + 0.15 * s,
                    1.08 - 0.08 * s);
            }

            double tLean = (phiEq - leanCut) / DeterministicMath.Max(0.05, bestEcon - leanCut);
            double sLean = tLean * tLean * (3.0 - 2.0 * tLean);
            return new MixtureEvaluation(
                0.92 * sLean,
                0.85 * sLean,
                1.0 + 0.08 * sLean);
        }

        double u = (phiEq - plateauHigh) / DeterministicMath.Max(0.10, richCut - plateauHigh);
        double u4 = u * u * u * u;
        double power = DeterministicMath.Max(0.0, 1.0 - 0.20 * u - 0.80 * u4);
        double fuel = 1.0 + 0.80 * u;
        double thermal = DeterministicMath.Max(0.88, 1.0 - 0.12 * u);
        return new MixtureEvaluation(power, fuel, thermal);
    }

    private double MaxPowerWatts(double altitudeMeters, double densityRatio)
    {
        // A multi-speed supercharger (per-engine superchargerGears) replaces the single
        // full-throttle curve: each gear holds its rated power to its full-throttle height
        // and decays with the density ratio above it, with an automatic change at the
        // crossover. Absent the key the single EnginePower curve is used, byte-identical.
        if (_config.Gearbox is { } gearbox)
        {
            if (SuperchargerMode == SuperchargerMode.Low)
            {
                ActiveSuperchargerStage = SuperchargerStage.Medium;
                return gearbox.PowerWattsForGear(0, altitudeMeters, densityRatio);
            }

            if (SuperchargerMode == SuperchargerMode.High && gearbox.GearCount > 1)
            {
                ActiveSuperchargerStage = SuperchargerStage.High;
                return gearbox.PowerWattsForGear(gearbox.GearCount - 1, altitudeMeters, densityRatio);
            }

            int activeGear = gearbox.ActiveGearIndexAt(altitudeMeters);
            ActiveSuperchargerStage = activeGear >= 1
                ? SuperchargerStage.High
                : SuperchargerStage.Medium;
            return gearbox.PowerWattsAt(altitudeMeters, densityRatio);
        }

        ActiveSuperchargerStage = SuperchargerStage.Medium;
        if (_config.EnginePower is { } table)
        {
            return table.PowerWattsAt(altitudeMeters);
        }

        // No table: derive a plausible power from static thrust at ~150 m/s.
        return _config.MaxStaticThrustN * 150.0 / _config.PropellerEfficiency;
    }
}
