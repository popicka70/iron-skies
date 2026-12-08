using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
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
public sealed class EngineModel : IEngineModel
{
    private readonly EngineDefinition _config;
    private double _rpm;
    private double _coolantC;
    private double _oilC;
    private double _boostSeconds;
    private double _takeoffSeconds;

    public EngineModel(EngineDefinition config, double ambientC = 15.0)
    {
        _config = config;
        _rpm = config.IdleRpm;
        _coolantC = ambientC + 25.0;
        _oilC = ambientC + 20.0;
    }

    public string Id => _config.Id;
    public double Rpm => _rpm;
    public double ManifoldPressureInHg { get; private set; }
    public double CoolantC => _coolantC;
    public double OilC => _oilC;
    public double BoostSeconds => _boostSeconds;
    public double TakeoffSeconds => _takeoffSeconds;
    public double PowerWatts { get; private set; }
    public double FuelBurnKgPerSecond { get; private set; }

    /// <summary>Battle-damage power multiplier supplied by the aircraft.</summary>
    public double PowerScale { get; set; } = 1.0;

    /// <summary>A seized engine produces no power and winds down to zero RPM.</summary>
    public bool Seized { get; set; }

    /// <summary>A feathered engine is stopped and its propeller drag is minimised.</summary>
    public bool Feathered { get; set; }

    /// <summary>True while a dead engine's propeller is still being turned by the airflow.</summary>
    public bool Windmilling => Seized && !Feathered && _rpm > 1.0;

    /// <summary>Piston engines are never the turbojet model.</summary>
    public bool IsJet => false;

    /// <summary>A piston engine never self-seizes from overspeed/over-temperature.</summary>
    public bool SelfSeized => false;

    /// <summary>A piston engine never flames out.</summary>
    public bool FlamedOut => false;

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
            return DeterministicMath.Clamp(
                availablePower / effectiveSpeed, 0.0, _config.MaxStaticThrustN);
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
        return DeterministicMath.Clamp(blended, 0.0, staticCap);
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
        double throttle = fuelKg > 0.0 ? throttleInput : 0.0;
        bool takeoffRatingActive = _config.TakeoffPowerW > 0.0
            && throttle >= 1.0
            && atmosphere.AltitudeMeters < _config.TakeoffAltitudeLimitM
            && _takeoffSeconds < _config.TakeoffTimeLimitS;
        double maxPowerW = takeoffRatingActive
            ? _config.TakeoffPowerW
            : MaxPowerWatts(atmosphere.AltitudeMeters, atmosphere.DensityRatio);
        double rpmScale = 0.55 + 0.45 * PowerScale;
        double ratedMaxRpm = takeoffRatingActive && _config.TakeoffRpm > 0.0
            ? _config.TakeoffRpm
            : _config.MaxRpm;
        double targetRpm = (_config.IdleRpm
            + (ratedMaxRpm - _config.IdleRpm) * throttle) * rpmScale;
        double rpmBlend = _config.RpmLagSeconds > 0.0
            ? DeterministicMath.Clamp(dt / _config.RpmLagSeconds, 0.0, 1.0)
            : 1.0;
        if (Seized || Feathered)
        {
            _rpm += (0.0 - _rpm) * rpmBlend;
            ManifoldPressureInHg = 0.0;
            PowerWatts = 0.0;
            FuelBurnKgPerSecond = 0.0;
            _coolantC += (0.0 - 0.020 * (_coolantC - ambientC)) * dt;
            _oilC += (0.0 - 0.010 * (_oilC - ambientC)) * dt;
            _coolantC = DeterministicMath.Clamp(_coolantC, ambientC, 250.0);
            _oilC = DeterministicMath.Clamp(_oilC, ambientC, 200.0);
            return;
        }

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

        if (_coolantC > _config.CoolantMaxC)
        {
            boostDerate *= DeterministicMath.Clamp(
                1.0 - (_coolantC - _config.CoolantMaxC) / 30.0, 0.25, 1.0);
        }

        double mixture = mixtureInput > 0.1 ? 1.0 : 0.0;
        PowerWatts = maxPowerW * throttle * mixture * boostDerate * PowerScale;

        double heat = maxPowerW > 0.0 ? PowerWatts / maxPowerW : 0.0;
        double cooling = 0.020 + 0.060 * radiatorInput;
        _coolantC += (4.25 * heat - cooling * (_coolantC - ambientC)) * dt;
        _oilC += (2.0 * heat - (0.010 + 0.030 * radiatorInput) * (_oilC - ambientC)) * dt;
        _coolantC = DeterministicMath.Clamp(_coolantC, ambientC, 250.0);
        _oilC = DeterministicMath.Clamp(_oilC, ambientC, 200.0);

        FuelBurnKgPerSecond =
            _config.FuelBurnKgPerSecondAtFullThrottle * (0.05 + 0.95 * heat);

        if (takeoffRatingActive)
        {
            _takeoffSeconds += dt;
        }
    }

    private double MaxPowerWatts(double altitudeMeters, double densityRatio)
    {
        // A multi-speed supercharger (per-engine superchargerGears) replaces the single
        // full-throttle curve: each gear holds its rated power to its full-throttle height
        // and decays with the density ratio above it, with an automatic change at the
        // crossover. Absent the key the single EnginePower curve is used, byte-identical.
        if (_config.Gearbox is { } gearbox)
        {
            return gearbox.PowerWattsAt(altitudeMeters, densityRatio);
        }

        if (_config.EnginePower is { } table)
        {
            return table.PowerWattsAt(altitudeMeters);
        }

        // No table: derive a plausible power from static thrust at ~150 m/s.
        return _config.MaxStaticThrustN * 150.0 / _config.PropellerEfficiency;
    }
}
