using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Propulsion;

/// <summary>
/// Turbojet (Jumo 004B class) for spec 0011 S3. Selected by <c>engines[].type: "jet"</c>;
/// every other aircraft keeps the piston <see cref="EngineModel"/> and is byte-identical.
///
/// <para>Model (all numbers cited; estimates are marked):</para>
/// <list type="bullet">
/// <item>Spool: <c>RPM → idle + (max−idle)·throttle</c> through a first-order lag whose time
///   constant is longer at low rpm (8 s at idle → 3 s at max, derived from the published
///   idle→full time of ~15 s, key.aero), plus a hard acceleration cap (600 rpm/s).</item>
/// <item>Thrust: <c>T = T_static·(rpm/max)^n · σ^k · g(M)</c> with <c>T_static</c> and the
///   idle/max rpm from the data (8.8 kN at 8,700 rpm, idle 3,000 rpm — Deutsches Museum;
///   Wikipedia 109-004B), <c>n = 2</c> (thrust ∝ (rpm/max)² near the top), <c>k = 1</c>
///   (mass flow ∝ density, σ = ρ/ρ₀) and <c>g(M) = max(0, 1 − 0.5·M)</c> (linear ram-drag
///   estimate) by default. The Ar 234 B-2 data overrides k to the measured turbojet
///   0.70 (spec 0011 S3 parameter, defaults-off: absent = the pre-parameter model).</item>
/// <item>Handling: advancing the throttle faster than 0.1/s below 6,000 rpm, or above
///   6,000 m, flames the engine out (Me 262 manual: the control unit only operates above
///   6,000 rpm; key.aero: above ~6,000 m any throttle change can flame out). A flamed-out
///   engine makes no thrust, spools down to the windmill rpm and can be relit only below
///   4,000 m and above 50 m/s after a 3 s delay (key.aero: relight only below ~4,000 m).</item>
/// <item>Abuse: sustained over-temperature (EGT &gt; 750 °C, turbine limit ~775 °C =
///   1,427 °F) or overspeed (rpm &gt; max) for 60 s seizes the engine through the existing
///   <see cref="IEngineModel.Seized"/> hook (no new damage system).</item>
/// <item>Fuel: <c>burn = TSFC·thrust + idle flow</c>, TSFC = 1.43 kg/(daN·h) (Deutsches
///   Museum 143 kg/kNh) derived from the data's full-throttle flow and static thrust, plus a
///   small idle flow (estimate) so the spool keeps burning fuel at idle.</item>
/// </list>
///
/// The model is deterministic (no <see cref="System.Math"/> transcendentals, no float, no
/// parallelism) and allocation-free in <see cref="Step"/>.
/// </summary>
public sealed class JetEngineModel : IEngineModel
{
    // --- spool (derived from the published idle→full time of ~15 s) ---
    private const double SpoolTauMaxSeconds = 9.0;   // at idle (long)
    private const double SpoolTauMinSeconds = 3.0;   // at max rpm (short)
    private const double MaxSpoolAccelRpmPerSec = 500.0;
    private const double WindmillRpmFraction = 0.25; // windmilling spool, fraction of idle (est.)

    // --- thrust curve ---
    // T ∝ (rpm/max)^2 near the top (n = 2); the altitude exponent and ram slope
    // are per-engine data (defaults k = 1, slope = 0.5 = the pre-parameter model).
    private const double WindmillDragAreaM2 = 0.1;   // lumped effective windmill area (est.)

    // --- handling limits (Me 262 manual / key.aero) ---
    private const double StallRpmThreshold = 6000.0;  // control unit only above 6,000 rpm
    private const double StallAltitudeThreshold = 6000.0; // above ~6,000 m any throttle change flames out
    private const double RelightMaxAltitudeM = 4000.0;   // relight only below ~4,000 m
    private const double RelightMinSpeedMs = 50.0;       // needs airflow (~180 km/h)
    private const double RelightDelaySeconds = 3.0;
    private const double ThrottleFilterTauSeconds = 0.20; // smooths 60 Hz HOTAS quantization spikes
    private const double RunwaySafetySpeedMs = 25.0;      // guards idle/runway startup advances

    // --- temperature / abuse (turbine limit ~775 °C = 1,427 °F) ---
    private const double IdleEgtC = 400.0;
    private const double MaxEgtC = 800.0;
    private const double MaxContinuousEgtC = 750.0;
    private const double EgtTauSeconds = 7.0;        // combustor + turbine thermal soak lag
    private const double AbuseGraceSeconds = 60.0;

    // --- fuel ---
    private const double IdleFuelKgPerSecond = 0.01; // small idle flow (est.)

    private readonly EngineDefinition _config;
    private readonly double _windmillRpm;
    private readonly double _tsfc; // kg per (N·s), from the data's full-flow / static-thrust

    private double _rpm;
    private double _filteredThrottle;
    private bool _started;
    private double _egtC;
    private double _abuseSeconds;
    private double _thermalWear;
    private double _bladeDamage;
    private AirframeDamageEventFlags _pendingEvents;
    private double _relightTimer;
    private double _airspeed;      // last airspeed seen by ThrustN (one step lag, for relight)
    private bool _hasAirspeed;
    private bool _flamedOut;
    private bool _selfSeized;
    private bool _fuelStarved;
    private bool _ignitionEnabled = true;
    private double _startupRemainingSec;
    public const double StartupDurationSeconds = 5.5;

    public JetEngineModel(EngineDefinition config, double ambientC = 15.0)
    {
        _config = config;
        _rpm = config.IdleRpm;
        _egtC = IdleEgtC;
        _windmillRpm = config.IdleRpm * WindmillRpmFraction;
        _tsfc = config.MaxStaticThrustN > 0.0
            ? config.FuelBurnKgPerSecondAtFullThrottle / config.MaxStaticThrustN
            : 0.0;
        _ = ambientC;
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
    public double ManifoldPressureInHg => 0.0;
    public double CoolantC => 0.0;
    public double OilC => 0.0;
    public double BoostSeconds => 0.0;
    public double PowerWatts => 0.0;
    public double FuelBurnKgPerSecond { get; private set; }

    /// <summary>Exhaust gas temperature, °C (for the HUD / abuse check).</summary>
    public double ExhaustGasTempC => _egtC;

    public double PowerScale { get; set; } = 1.0;
    public double CoolantLevel { get; set; } = 1.0;
    public double OilLevel { get; set; } = 1.0;

    /// <summary>Compressor/turbine ballistic blade damage (0..1, Spec 0158).</summary>
    public double BladeDamage
    {
        get => _bladeDamage;
        set => _bladeDamage = double.IsFinite(value) ? DeterministicMath.Clamp(value, 0.0, 1.0) : 0.0;
    }

    /// <summary>Effective throttle-advance surge margin degraded by blade damage: <c>rate_0 * (1 - 0.75 * D_blade)</c>.</summary>
    public double EffectiveSurgeThrottleRatePerSec =>
        _config.JetFlameoutThrottleRatePerSec * (1.0 - 0.75 * _bladeDamage);

    /// <summary>Consumes deterministic propulsion damage events raised during the last step (Spec 0158/0159).</summary>
    public AirframeDamageEventFlags ConsumePendingEvents()
    {
        AirframeDamageEventFlags flags = _pendingEvents;
        _pendingEvents = AirframeDamageEventFlags.None;
        return flags;
    }

    private bool _externalSeized;
    public bool Seized
    {
        get => _externalSeized || _selfSeized;
        set => _externalSeized = value;
    }

    public bool Feathered { get; set; }
    public bool Windmilling => false;
    public bool IsJet => true;
    public bool IsRocket => false;
    public bool SelfSeized => _selfSeized;
    public bool FlamedOut => _flamedOut;
    public double ThermalWear => _thermalWear;
    public bool FuelStarved => _fuelStarved;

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
            if (value && !_selfSeized && !_externalSeized)
            {
                if (_rpm < _config.IdleRpm * 0.70)
                {
                    _startupRemainingSec = StartupDurationSeconds;
                }
                if (_flamedOut && (!_hasAirspeed || _airspeed < RunwaySafetySpeedMs))
                {
                    _flamedOut = false;
                }
            }
            else
            {
                _startupRemainingSec = 0.0;
            }
        }
    }

    public bool IsStarting => _ignitionEnabled && _startupRemainingSec > 0.0 && !_selfSeized && !_externalSeized && !_fuelStarved;
    public double OilPressurePsi
    {
        get
        {
            if (_selfSeized || _flamedOut || _externalSeized || _rpm <= 10.0)
            {
                return 0.0;
            }
            double rpmFactor = _config.MaxRpm > 0.0
                ? DeterministicMath.Clamp(0.40 + 0.60 * (_rpm / _config.MaxRpm), 0.0, 1.0)
                : 1.0;
            double wearFactor = DeterministicMath.Clamp(1.0 - 0.55 * _thermalWear, 0.25, 1.0);
            return DeterministicMath.Clamp(
                80.0 * DeterministicMath.Clamp(OilLevel, 0.0, 1.0) * wearFactor * rpmFactor, 0.0, 100.0);
        }
    }
    public int SuperchargerStageIndex => 0;
    public SuperchargerStage ActiveSuperchargerStage => SuperchargerStage.None;
    public double MixturePowerFactor => _flamedOut || _selfSeized || _fuelStarved ? 0.0 : 1.0;
    public double MixtureFuelScale => 1.0;
    public bool IsAutoMixture => true;
    public bool IsMixtureLeaningEnabled => false;
    public SuperchargerMode SuperchargerMode
    {
        get => SuperchargerMode.Auto;
        set { }
    }

    public void Step(
        double throttleInput, double mixtureInput, double radiatorInput,
        in AtmosphereSample atmosphere, double dt, double fuelKg)
    {
        double throttle = DeterministicMath.Clamp(throttleInput, 0.0, 1.0);
        double altitude = atmosphere.AltitudeMeters;
        bool hasFuel = fuelKg > 0.0 && mixtureInput > 0.1;

        // --- flame-out from a fast throttle advance in the danger zone ---
        // The first step only establishes the throttle baseline (the game may start at a
        // high throttle); the rate check runs from the second step on using a short 1-pole
        // filtered throttle so 60 Hz HOTAS quantization does not cause false spikes.
        // Stationary/low-speed runway operation below relight altitude is guarded so idle
        // takeoff advances do not flame out on the tarmac.
        double rate = 0.0;
        if (!_started)
        {
            _filteredThrottle = throttle;
            _started = true;
        }
        else
        {
            double prevFiltered = _filteredThrottle;
            double alpha = dt / (ThrottleFilterTauSeconds + dt);
            _filteredThrottle += (throttle - _filteredThrottle) * alpha;
            rate = (_filteredThrottle - prevFiltered) / dt;
        }

        bool runwaySafe = _hasAirspeed
            && _airspeed < RunwaySafetySpeedMs
            && altitude <= RelightMaxAltitudeM;
        double surgeRateLimit = EffectiveSurgeThrottleRatePerSec;
        bool fastAdvance = !runwaySafe && rate > surgeRateLimit;
        bool dangerZone = _rpm < StallRpmThreshold || altitude > StallAltitudeThreshold || _bladeDamage > 0.20;
        if (fastAdvance && dangerZone && !_flamedOut && !_selfSeized && hasFuel)
        {
            _flamedOut = true;
            _relightTimer = 0.0;
            if (_bladeDamage > 0.0)
            {
                _pendingEvents |= AirframeDamageEventFlags.CompressorSurgeDamage | AirframeDamageEventFlags.TailpipeFireIgnite;
            }
        }

        // --- abuse (over-temperature / overspeed) seizes through the existing hook ---
        bool overtemp = _egtC > MaxContinuousEgtC;
        bool overspeed = _rpm > _config.MaxRpm;
        if ((overtemp || overspeed) && !_flamedOut && hasFuel)
        {
            _abuseSeconds += dt;
        }
        else if (_abuseSeconds > 0.0)
        {
            _abuseSeconds = DeterministicMath.Max(0.0, _abuseSeconds - dt * 2.0);
        }

        if (_abuseSeconds >= AbuseGraceSeconds)
        {
            _selfSeized = true;
        }

        // --- spool / relight ---
        if (!_ignitionEnabled)
        {
            double offTarget = _hasAirspeed && _airspeed > 20.0 ? _windmillRpm : 0.0;
            SpoolToward(offTarget, dt, allowBelowWindmill: offTarget == 0.0);
            if (offTarget == 0.0)
            {
                // Bearing/compressor viscous + Coulomb rundown brings the rotor cleanly to rest.
                _rpm = DeterministicMath.Max(0.0, _rpm - 120.0 * dt);
            }
            _egtC += (0.0 - _egtC) * DeterministicMath.Clamp(dt / 4.0, 0.0, 1.0);
            FuelBurnKgPerSecond = 0.0;
            return;
        }

        if (_selfSeized)
        {
            SpoolToward(_windmillRpm, dt);
            _egtC += (0.0 - _egtC) * DeterministicMath.Clamp(dt / 4.0, 0.0, 1.0);
            FuelBurnKgPerSecond = 0.0;
            return;
        }

        if (_flamedOut)
        {
            SpoolToward(_windmillRpm, dt);
            _egtC += (0.0 - _egtC) * DeterministicMath.Clamp(dt / 4.0, 0.0, 1.0);
            FuelBurnKgPerSecond = 0.0;
            TryRelight(altitude, dt, hasFuel);
            return;
        }

        if (!hasFuel)
        {
            // Fuel starvation: spool down to windmill, no combustion, no positive thrust.
            _fuelStarved = true;
            SpoolToward(_windmillRpm, dt);
            _egtC += (0.0 - _egtC) * DeterministicMath.Clamp(dt / 4.0, 0.0, 1.0);
            FuelBurnKgPerSecond = 0.0;
            return;
        }
        _fuelStarved = false;

        if (_startupRemainingSec > 0.0)
        {
            _startupRemainingSec = DeterministicMath.Max(0.0, _startupRemainingSec - dt);
            double startBlend = DeterministicMath.Clamp(dt / 2.2, 0.0, 1.0);
            _rpm += (_config.IdleRpm - _rpm) * startBlend;
            _egtC += (IdleEgtC - _egtC) * DeterministicMath.Clamp(dt / 3.0, 0.0, 1.0);
            FuelBurnKgPerSecond = IdleFuelKgPerSecond;
            return;
        }

        double wearScale = _thermalWear > 0.0
            ? DeterministicMath.Clamp(1.0 - 0.70 * _thermalWear, 0.25, 1.0)
            : 1.0;
        double targetRpm = _config.IdleRpm
            + (_config.MaxRpm - _config.IdleRpm) * throttle * PowerScale * wearScale;
        SpoolToward(targetRpm, dt);

        // Couple EGT to spooled turbine state (85% spool + 15% fuel-flow lead) with a
        // convex high-RPM rise so <= 90% throttle stays continuously safe (< 750 °C) and
        // takeoff/combat acceleration never triggers an instant false overheat before spool-up.
        // Oil depletion raises bearing friction, accelerating EGT climb and permanent wear.
        double rpmSpan = DeterministicMath.Max(1.0, _config.MaxRpm - _config.IdleRpm);
        double spoolFrac = DeterministicMath.Clamp((_rpm - _config.IdleRpm) / rpmSpan, 0.0, 1.0);
        double thermalLoad = 0.85 * spoolFrac + 0.15 * throttle;
        double oilDeficit = OilLevel < 0.99 ? DeterministicMath.Clamp(1.0 - OilLevel, 0.0, 1.0) : 0.0;
        double bearingHeatC = oilDeficit > 0.0 ? oilDeficit * (140.0 + 180.0 * thermalLoad) : 0.0;
        double bladeHeatC = _bladeDamage > 0.0 ? 180.0 * _bladeDamage + 160.0 * _thermalWear * throttle : 0.0;
        double egtTarget = IdleEgtC
            + (MaxEgtC - IdleEgtC) * (0.65 * thermalLoad + 0.35 * thermalLoad * thermalLoad)
            + bearingHeatC
            + bladeHeatC;
        _egtC += (egtTarget - _egtC) * DeterministicMath.Clamp(dt / EgtTauSeconds, 0.0, 1.0);

        bool tinidurCreepActive = _bladeDamage > 0.0 && _egtC > MaxContinuousEgtC;
        if (oilDeficit > 0.0 || _egtC > MaxEgtC + 20.0 || tinidurCreepActive)
        {
            double egtExcess = DeterministicMath.Max(0.0, _egtC - (MaxEgtC + 20.0));
            double load = DeterministicMath.Max(0.10, thermalLoad);
            double oilRate = oilDeficit * (oilDeficit > 0.65 ? 0.075 : 0.025);
            double creepRate = 0.0;
            if (tinidurCreepActive)
            {
                // Nonlinear Tinidur turbine creep ∝ (EGT - 750)^2 -> rotor burst in 15-60 s (Spec 0158).
                double over750 = _egtC - MaxContinuousEgtC;
                creepRate = 3.2e-6 * over750 * over750;
            }
            double wearRate = (oilRate + egtExcess / 250.0 * 0.05) * load + creepRate;
            _thermalWear = DeterministicMath.Clamp(_thermalWear + wearRate * dt, 0.0, 1.0);
            if (_thermalWear >= 1.0)
            {
                _selfSeized = true;
                if (tinidurCreepActive || _bladeDamage > 0.0)
                {
                    _pendingEvents |= AirframeDamageEventFlags.CompressorSurgeDamage | AirframeDamageEventFlags.TailpipeFireIgnite;
                }
                FuelBurnKgPerSecond = 0.0;
                return;
            }
        }

        double thrust = ComputeThrustN(_airspeed, atmosphere);
        FuelBurnKgPerSecond = _tsfc * thrust + IdleFuelKgPerSecond;
    }

    public double ThrustN(double airspeedMs, in AtmosphereSample atmosphere)
    {
        _airspeed = airspeedMs;
        _hasAirspeed = true;
        return ComputeThrustN(airspeedMs, atmosphere);
    }

    private double ComputeThrustN(double airspeedMs, in AtmosphereSample atmosphere)
    {
        if (!_ignitionEnabled || _selfSeized || _flamedOut || _fuelStarved)
        {
            // Windmill drag: the windmilling spool is a bluff body to the airflow.
            double q = 0.5 * atmosphere.DensityKgM3 * airspeedMs * airspeedMs;
            return -q * WindmillDragAreaM2;
        }

        if (_startupRemainingSec > 0.0)
        {
            return 0.0;
        }

        double rpmRatio = DeterministicMath.Clamp(_rpm / _config.MaxRpm, 0.0, 1.0);
        // n = 2 (thrust ∝ (rpm/max)²) is a constant, so the power is a plain
        // multiplication — no transcendental, determinism preserved.
        double staticThrust = _config.MaxStaticThrustN * rpmRatio * rpmRatio;
        // k = 1 keeps the pre-parameter mass-flow lapse as a plain multiply
        // (byte-identical); a data set may use the measured turbojet σ^0.7–0.8.
        double altitudeFactor;
        if (_config.JetThrustAltitudeCurvature == 0.0)
        {
            // Single-exponent path: unchanged for every existing data set
            // (the Ar 234 and the fixture tests), byte-identical.
            altitudeFactor = _config.JetThrustAltitudeExponent == 1.0
                ? atmosphere.DensityRatio
                : DeterministicMath.Pow(atmosphere.DensityRatio,
                                        _config.JetThrustAltitudeExponent);
        }
        else
        {
            // Two-parameter lapse: the exponent rises with altitude, so the
            // curve can match the sea-level/6 km speed and the ceiling at once
            // (the Me 262 fit; see validation.md).
            double exponent = _config.JetThrustAltitudeExponent
                + _config.JetThrustAltitudeCurvature
                * (1.0 - atmosphere.DensityRatio);
            altitudeFactor = DeterministicMath.Pow(atmosphere.DensityRatio, exponent);
        }
        double mach = airspeedMs / atmosphere.SpeedOfSoundMs;
        double machFactor = DeterministicMath.Max(
            0.0, 1.0 - _config.JetRamThrustSlope * mach);
        double wearScale = _thermalWear > 0.0
            ? DeterministicMath.Clamp(1.0 - 0.70 * _thermalWear, 0.25, 1.0)
            : 1.0;
        double bladeScale = _bladeDamage > 0.0
            ? DeterministicMath.Clamp(1.0 - 0.85 * _bladeDamage, 0.05, 1.0)
            : 1.0;
        return staticThrust * altitudeFactor * machFactor * PowerScale * wearScale * bladeScale;
    }

    private void SpoolToward(double targetRpm, double dt, bool allowBelowWindmill = false)
    {
        double span = DeterministicMath.Max(1.0, _config.MaxRpm - _config.IdleRpm);
        double t = DeterministicMath.Clamp((_rpm - _config.IdleRpm) / span, 0.0, 1.0);
        double tau = SpoolTauMaxSeconds + (SpoolTauMinSeconds - SpoolTauMaxSeconds) * t;
        double blend = DeterministicMath.Clamp(dt / tau, 0.0, 1.0);
        double next = _rpm + (targetRpm - _rpm) * blend;
        double maxDelta = MaxSpoolAccelRpmPerSec * dt;
        next = DeterministicMath.Clamp(next, _rpm - maxDelta, _rpm + maxDelta);
        double minRpm = allowBelowWindmill ? 0.0 : _windmillRpm;
        _rpm = DeterministicMath.Clamp(next, minRpm, _config.MaxRpm);
    }

    private void TryRelight(double altitude, double dt, bool hasFuel)
    {
        bool inEnvelope = hasFuel
            && altitude < RelightMaxAltitudeM
            && _airspeed > RelightMinSpeedMs;
        if (!inEnvelope)
        {
            _relightTimer = 0.0;
            return;
        }

        _relightTimer += dt;
        if (_relightTimer >= RelightDelaySeconds)
        {
            _flamedOut = false;
            _relightTimer = 0.0;
        }
    }

    public void CaptureThermalSnapshot(out EngineThermalSnapshot snapshot)
    {
        snapshot = new EngineThermalSnapshot
        {
            Rpm = _rpm,
            FilteredThrottle = _filteredThrottle,
            StartupRemainingSec = _startupRemainingSec,
            Started = _started,
            CoolantLevel = CoolantLevel,
            OilLevel = OilLevel,
            EgtC = _egtC,
            AbuseSeconds = _abuseSeconds,
            ThermalWear = _thermalWear,
            RelightTimer = _relightTimer,
            BladeDamage = _bladeDamage,
            ExternalSeized = _externalSeized,
            SelfSeized = _selfSeized,
            FlamedOut = _flamedOut,
            FuelStarved = _fuelStarved,
            PendingEvents = (uint)_pendingEvents,
        };
    }

    public void RestoreThermalSnapshot(in EngineThermalSnapshot snapshot)
    {
        _rpm = snapshot.Rpm;
        _filteredThrottle = snapshot.FilteredThrottle;
        _startupRemainingSec = snapshot.StartupRemainingSec;
        _started = snapshot.Started;
        CoolantLevel = snapshot.CoolantLevel;
        OilLevel = snapshot.OilLevel;
        _egtC = snapshot.EgtC;
        _abuseSeconds = snapshot.AbuseSeconds;
        _thermalWear = snapshot.ThermalWear;
        _relightTimer = snapshot.RelightTimer;
        _bladeDamage = snapshot.BladeDamage;
        _externalSeized = snapshot.ExternalSeized;
        _selfSeized = snapshot.SelfSeized;
        _flamedOut = snapshot.FlamedOut;
        _fuelStarved = snapshot.FuelStarved;
        _pendingEvents = (AirframeDamageEventFlags)snapshot.PendingEvents;
    }
}