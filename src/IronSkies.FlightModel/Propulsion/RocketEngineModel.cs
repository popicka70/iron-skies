using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Propulsion;

/// <summary>
/// Liquid-fuel bipropellant rocket engine model (Walter HWK 109-509A-2 class, Me 163B-1a Komet).
/// Selected explicitly via <c>engines[].type: "rocket"</c>; all existing piston and turbojet
/// aircraft remain byte-identical.
///
/// <para>Physics:</para>
/// <list type="bullet">
/// <item>Fast turbopump lag (~0.5 s) from <c>RocketMinThrustFraction</c> to 100% chamber pressure.</item>
/// <item>Clean chamber shutdown below <c>RocketCutoffThrottle</c>, on fuel exhaustion, or when seized —
///   producing zero thrust and zero windmill drag so rocket interceptors glide authentically.</item>
/// <item>Nozzle pressure-thrust rise with altitude:
///   <c>T = T_sl · chamber · (1 + vacGain · (1 − p/p₀))</c>, independent of airspeed.</item>
/// <item>Mass flow scales linearly with chamber fraction (<c>~4.46 kg/s</c> full burn on HWK 109-509A-2,
///   giving ~450 s = 7.5 min powered endurance from 2,010 kg T-Stoff/C-Stoff).</item>
/// </list>
///
/// Deterministic (<c>double</c> + <see cref="DeterministicMath"/>) and allocation-free.
/// </summary>
public sealed class RocketEngineModel : IEngineModel
{
    private const double SeaLevelPressurePa = 101325.0;
    private const double ShutdownTauSeconds = 0.08;
    private const double CutoffEpsilon = 1e-4;

    private readonly EngineDefinition _config;
    private double _chamberFraction;
    private double _rpm;
    private bool _externalSeized;
    private bool _hypergolicCutoff;
    private bool _fuelStarved;

    public RocketEngineModel(EngineDefinition config)
    {
        _config = config;
        _chamberFraction = 0.0;
        _rpm = 0.0;
    }

    public string Id => _config.Id;
    public double Rpm => _rpm;
    public double ManifoldPressureInHg => 0.0;
    public double CoolantC => 0.0;
    public double OilC => 0.0;
    public double BoostSeconds => 0.0;
    public double PowerWatts => 0.0;
    public double FuelBurnKgPerSecond { get; private set; }
    public double ChamberFraction => _chamberFraction;

    public double PowerScale { get; set; } = 1.0;
    public double CoolantLevel { get; set; } = 1.0;
    public double OilLevel { get; set; } = 1.0;

    public bool Seized
    {
        get => _externalSeized || _hypergolicCutoff;
        set => _externalSeized = value;
    }

    /// <summary>
    /// True once simultaneous/cross-breach T-Stoff &amp; C-Stoff mixing has caused hypergolic
    /// chamber cutoff (Spec 0158). Cuts chamber thrust and fuel flow immediately.
    /// </summary>
    public bool HypergolicCutoff
    {
        get => _hypergolicCutoff;
        set => _hypergolicCutoff = value;
    }

    public bool Feathered { get; set; }
    public bool Windmilling => false;
    public bool IsJet => false;
    public bool IsRocket => true;
    public bool SelfSeized => _hypergolicCutoff;
    public bool FlamedOut => false;
    public double ThermalWear => _hypergolicCutoff ? 1.0 : 0.0;
    public double OilPressurePsi => 0.0;
    public bool FuelStarved => _fuelStarved;
    public bool IgnitionEnabled { get; set; } = true;
    public bool IsStarting => false;
    public int SuperchargerStageIndex => 0;
    public SuperchargerStage ActiveSuperchargerStage => SuperchargerStage.None;
    public double MixturePowerFactor => _chamberFraction > CutoffEpsilon && !Seized ? 1.0 : 0.0;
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
        _ = radiatorInput;
        _ = atmosphere;

        if (dt <= 0.0)
        {
            return;
        }

        double throttle = DeterministicMath.Clamp(throttleInput, 0.0, 1.0);
        double cutoff = _config.RocketCutoffThrottle;
        _fuelStarved = fuelKg <= 0.0;
        bool seized = _externalSeized || _hypergolicCutoff;
        bool active = IgnitionEnabled && !_fuelStarved && mixtureInput > 0.1 && !seized && throttle >= cutoff;

        if (active)
        {
            double minFrac = _config.RocketMinThrustFraction;
            double span = DeterministicMath.Max(1e-6, 1.0 - cutoff);
            double norm = DeterministicMath.Clamp((throttle - cutoff) / span, 0.0, 1.0);
            double target = minFrac + (1.0 - minFrac) * norm;
            double tau = _config.RocketLagSeconds;
            double alpha = tau > 0.0 ? dt / (tau + dt) : 1.0;
            _chamberFraction += (target - _chamberFraction) * alpha;
            _chamberFraction = DeterministicMath.Clamp(_chamberFraction, 0.0, 1.0);
            _rpm = _config.IdleRpm + (_config.MaxRpm - _config.IdleRpm) * _chamberFraction;
            FuelBurnKgPerSecond = _config.FuelBurnKgPerSecondAtFullThrottle * _chamberFraction;
        }
        else
        {
            double alpha = dt / (ShutdownTauSeconds + dt);
            _chamberFraction *= (1.0 - alpha);
            if (_chamberFraction < CutoffEpsilon || seized || fuelKg <= 0.0)
            {
                _chamberFraction = 0.0;
                _rpm = 0.0;
                FuelBurnKgPerSecond = 0.0;
            }
            else
            {
                _rpm = _config.IdleRpm * _chamberFraction;
                FuelBurnKgPerSecond = 0.0;
            }
        }
    }

    public double ThrustN(double airspeedMs, in AtmosphereSample atmosphere)
    {
        _ = airspeedMs;
        if (_externalSeized || _hypergolicCutoff || _chamberFraction <= CutoffEpsilon)
        {
            return 0.0;
        }

        double pressureRatio = DeterministicMath.Clamp(atmosphere.PressurePa / SeaLevelPressurePa, 0.0, 1.0);
        double vacGain = 1.0 + _config.RocketVacuumThrustGain * (1.0 - pressureRatio);
        return _config.MaxStaticThrustN * _chamberFraction * PowerScale * vacGain;
    }

    public void CaptureThermalSnapshot(out EngineThermalSnapshot snapshot)
    {
        snapshot = new EngineThermalSnapshot
        {
            Rpm = _rpm,
            ChamberFraction = _chamberFraction,
            CoolantLevel = CoolantLevel,
            OilLevel = OilLevel,
            ExternalSeized = _externalSeized,
            HypergolicCutoff = _hypergolicCutoff,
            SelfSeized = _hypergolicCutoff,
            FuelStarved = _fuelStarved,
        };
    }

    public void RestoreThermalSnapshot(in EngineThermalSnapshot snapshot)
    {
        _rpm = snapshot.Rpm;
        _chamberFraction = snapshot.ChamberFraction;
        CoolantLevel = snapshot.CoolantLevel;
        OilLevel = snapshot.OilLevel;
        _externalSeized = snapshot.ExternalSeized;
        _hypergolicCutoff = snapshot.HypergolicCutoff;
        _fuelStarved = snapshot.FuelStarved;
    }
}
