using IronSkies.FlightModel;
using IronSkies.FlightModel.Ai;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;

namespace IronSkies.AiTrainingEnv;

/// <summary>Per-episode telemetry summary populated on episode completion.</summary>
public readonly record struct EpisodeStats(
    TrainingScenario Scenario,
    byte Outcome, // 0=trunc, 1=win, 2=loss, 3=mutual
    int Steps,
    double DamageDealt,
    double DamageTaken,
    double MaxOverG,
    int OverGSteps,
    bool WingSnap,
    bool GroundCrash,
    int OverspeedSteps,
    bool OverspeedViolation,
    double MaxVneRatio,
    double MaxMachRatio,
    double MeanSpeedMs,
    double MeanAltDeltaM,
    int FireSteps);

/// <summary>
/// One deterministic, self-contained 1v1 combat environment slot.
/// The agent flies a real <see cref="AircraftSimulator"/> through <see cref="Controls"/>
/// over rolling terrain and perceives the opponent strictly through <see cref="PilotPerception"/>.
/// Zero heap allocations occur inside <see cref="Step"/> between episode resets.
/// </summary>
public sealed class EnvSlot
{
    private const double MinFloorAglM = 35.0;

    private readonly AircraftDefinition[] _agentPool;
    private readonly AircraftDefinition[] _oppPool;
    private readonly PolicyNetwork[]? _oppPolicies;
    private readonly AmmunitionCatalogue _ammo;
    private readonly TrainingConfig _config;
    private readonly CloudSlabLineOfSight _cloudLos = new();
    private readonly RollingTerrainGround _terrain = new();
    private readonly double[] _obsDoubleScratch = new double[PolicyObservationBuilder.ObservationDim];

    private AircraftDefinition _activeAgentDef = null!;
    private AircraftDefinition _activeOppDef = null!;
    private AircraftSimulator _agentSim = null!;
    private AircraftSimulator _oppSim = null!;
    private DamageTarget _agentTarget = null!;
    private DamageTarget _oppTarget = null!;
    private PilotPerception _agentPerception = null!;
    private PursuitPilot? _oppPursuitPilot;
    private LearnedPilot? _oppLearnedPilot;
    private double _initialAgentAmmo;
    private double _lastThrottle;
    private double _prevRangeM;
    private double _prevAgentHealth;
    private double _prevOppHealth;
    private ulong _episodeSeed;
    private ulong _episodeHash;
    private int _decisionStep;
    private TrainingScenario _scenario;
    private bool _hasValidReset;

    // Episode accumulators for arena / diagnostics.
    private double _epDamageDealt;
    private double _epDamageTaken;
    private double _epMaxOverG;
    private int _epOverGSteps;
    private bool _epWingSnap;
    private bool _epGroundCrash;
    private int _epOverspeedSteps;
    private bool _epOverspeedViolation;
    private double _epMaxVneRatio;
    private double _epMaxMachRatio;
    private double _epSpeedSum;
    private double _epAltDeltaSum;
    private double _epInitialAlt;
    private int _epFireSteps;

    public EnvSlot(
        AircraftDefinition agentDef,
        AircraftDefinition oppDef,
        AmmunitionCatalogue ammo,
        TrainingConfig config)
        : this(new[] { agentDef }, new[] { oppDef }, ammo, config, null)
    {
    }

    public EnvSlot(
        AircraftDefinition[] agentPool,
        AircraftDefinition[] oppPool,
        AmmunitionCatalogue ammo,
        TrainingConfig config,
        PolicyNetwork[]? oppPolicies = null)
    {
        _agentPool = agentPool.Length > 0 ? agentPool : throw new ArgumentException("Agent pool cannot be empty.", nameof(agentPool));
        _oppPool = oppPool.Length > 0 ? oppPool : throw new ArgumentException("Opponent pool cannot be empty.", nameof(oppPool));
        _oppPolicies = oppPolicies is { Length: > 0 } ? oppPolicies : null;
        _ammo = ammo;
        _config = config;
        _activeAgentDef = _agentPool[0];
        _activeOppDef = _oppPool[0];
    }

    public ulong EpisodeHash => _episodeHash;
    public EpisodeStats LastStats { get; private set; }
    internal AircraftSimulator AgentSim => _agentSim;
    internal AircraftSimulator OppSim => _oppSim;
    internal CloudSlabLineOfSight CloudLos => _cloudLos;

    public ulong Reset(ulong seed, TrainingScenario scenario, Span<float> obsOut)
    {
        _episodeSeed = seed == 0 ? 0x0036_0001UL : seed;
        _scenario = scenario;
        ResetInternal();
        WriteObservation(obsOut);
        return _episodeHash;
    }

    public void Step(
        ReadOnlySpan<float> actions,
        Span<float> obsOut,
        out float reward,
        out byte terminated,
        out byte truncated,
        out ulong completedEpisodeHash)
    {
        if (!_hasValidReset)
        {
            ResetInternal();
        }

        double elev = SanitizeAction(actions[0]);
        double ail = SanitizeAction(actions[1]);
        double rud = SanitizeAction(actions[2]);
        double throttle = DeterministicMath.Clamp((SanitizeAction(actions[3]) + 1.0) * 0.5, 0.0, 1.0);
        bool fire = actions[4] > 0.0f;
        _lastThrottle = throttle;
        if (fire && _agentSim.Weapons.TotalAmmo > 0)
        {
            _epFireSteps++;
        }

        // Zero trim matches LearnedPilot & PursuitPilot in live game physics.
        var agentControls = new Controls(
            Elevator: elev,
            Aileron: ail,
            Rudder: rud,
            Throttle: throttle,
            Flaps: 0.0,
            GearDown: 0.0,
            Radiator: 0.5,
            TrimElevator: 0.0,
            TrimAileron: 0.0,
            TrimRudder: 0.0,
            Mixture: 0.9,
            Fire: fire);

        double maxOverG = 0.0;
        double peakLoadFrac = 0.0;
        bool stepWingSnap = false;
        double peakVneFrac = 0.0;
        double peakMachFrac = 0.0;
        bool stepOverspeedBreach = false;
        double limitG = _activeAgentDef.LimitLoadPositiveG > 0.0 ? _activeAgentDef.LimitLoadPositiveG : 7.5;
        double negLimitG = _activeAgentDef.LimitLoadNegativeG < 0.0 ? _activeAgentDef.LimitLoadNegativeG : -3.5;
        double vneMs = _activeAgentDef.VneIasMs > 0.0 ? _activeAgentDef.VneIasMs : 210.0;
        double critMach = _activeAgentDef.CriticalMachLimit > 0.0 ? _activeAgentDef.CriticalMachLimit : 0.80;

        for (int t = 0; t < TrainingConfig.TicksPerDecision; t++)
        {
            Vec3 toOpp = _oppSim.State.Position - _agentSim.State.Position;
            _agentPerception.Update(
                _agentSim.State,
                _agentSim.Telemetry.LoadFactorG,
                toOpp,
                _oppSim.State.VelocityEnu,
                TrainingConfig.PhysicsDt,
                sunDirection: null,
                lineOfSight: _cloudLos);

            double agentHealthBefore = _agentSim.Health;
            uint detachedBefore = _agentSim.AirframeDamage.DetachedMask;
            _agentSim.Damage.SetComponents(
                _agentTarget.EngineDamage,
                _agentTarget.ControlDamage,
                _agentTarget.FuelDamage);
            _agentSim.Damage.SetEngineComponents(_agentTarget.EngineDamageByEngine);
            _agentSim.Step(agentControls, TrainingConfig.PhysicsDt);
            SyncHealth(_agentSim, _agentTarget, agentHealthBefore);
            _agentTarget.Position = _agentSim.State.Position;
            _agentTarget.Velocity = _agentSim.State.VelocityEnu;
            _agentTarget.Orientation = _agentSim.State.Orientation;

            uint detachedAfter = _agentSim.AirframeDamage.DetachedMask;
            double g = _agentSim.Telemetry.LoadFactorG;
            bool stepOverG = g > limitG || g < negLimitG;
            if (stepOverG && detachedAfter != detachedBefore)
            {
                _epWingSnap = true;
                stepWingSnap = true;
            }

            Controls oppControls;
            if (_oppSim.Destroyed)
            {
                oppControls = new Controls(GearDown: 0.0, Mixture: 0.9);
            }
            else if (_config.CurriculumMode == CurriculumMode.GunneryDrone
                && _scenario != TrainingScenario.DamagedFlight)
            {
                oppControls = ComputeDroneControls(_oppSim, _decisionStep, _episodeSeed);
            }
            else if (_oppLearnedPilot is not null)
            {
                oppControls = _oppLearnedPilot.Compute(
                    _oppSim,
                    _agentSim.State,
                    TrainingConfig.PhysicsDt,
                    null,
                    sunDirection: null,
                    lineOfSight: _cloudLos);
            }
            else
            {
                oppControls = _oppPursuitPilot!.Compute(
                    _oppSim.State,
                    _agentSim.State,
                    TrainingConfig.PhysicsDt,
                    null,
                    _oppSim.Telemetry.LoadFactorG,
                    sunDirection: null,
                    lineOfSight: _cloudLos);
            }

            double oppHealthBefore = _oppSim.Health;
            _oppSim.Damage.SetComponents(
                _oppTarget.EngineDamage,
                _oppTarget.ControlDamage,
                _oppTarget.FuelDamage);
            _oppSim.Damage.SetEngineComponents(_oppTarget.EngineDamageByEngine);
            _oppSim.Step(oppControls, TrainingConfig.PhysicsDt);
            SyncHealth(_oppSim, _oppTarget, oppHealthBefore);
            _oppTarget.Position = _oppSim.State.Position;
            _oppTarget.Velocity = _oppSim.State.VelocityEnu;
            _oppTarget.Orientation = _oppSim.State.Orientation;

            if (g > 0.0)
            {
                peakLoadFrac = DeterministicMath.Max(peakLoadFrac, g / limitG);
            }
            else if (g < 0.0)
            {
                peakLoadFrac = DeterministicMath.Max(peakLoadFrac, g / negLimitG);
            }
            if (g > limitG)
            {
                maxOverG = DeterministicMath.Max(maxOverG, g - limitG);
            }
            else
            {
                maxOverG = DeterministicMath.Max(maxOverG, g < negLimitG ? negLimitG - g : 0.0);
            }

            FlightTelemetry atm = _agentSim.Telemetry;
            double easStepMs = atm.DynamicPressurePa > 0.0
                ? DeterministicMath.Sqrt(2.0 * atm.DynamicPressurePa / Isa.SeaLevelDensityKgM3)
                : atm.SpeedMs;
            double vneFrac = easStepMs / vneMs;
            double machFrac = atm.Mach / critMach;
            if (vneFrac > peakVneFrac) peakVneFrac = vneFrac;
            if (machFrac > peakMachFrac) peakMachFrac = machFrac;
            double stress = DeterministicMath.Max(vneFrac, machFrac);
            if (!_epOverspeedViolation && (stress > 1.00 || _agentSim.AirframeDamage.FlutterFatigue > 0.02))
            {
                _epOverspeedViolation = true;
                stepOverspeedBreach = true;
            }
        }

        _decisionStep++;

        if (peakVneFrac > _epMaxVneRatio) _epMaxVneRatio = peakVneFrac;
        if (peakMachFrac > _epMaxMachRatio) _epMaxMachRatio = peakMachFrac;
        double peakSpeedStress = DeterministicMath.Max(peakVneFrac, peakMachFrac);
        if (peakSpeedStress > 1.00)
        {
            _epOverspeedSteps++;
        }

        if (maxOverG > 0.0)
        {
            _epOverGSteps++;
            if (maxOverG > _epMaxOverG)
            {
                _epMaxOverG = maxOverG;
            }
        }

        _epSpeedSum += _agentSim.Telemetry.SpeedMs;
        _epAltDeltaSum += _agentSim.State.Position.Z - _epInitialAlt;

        bool agentGroundHit = IsGroundCollision(_agentSim);
        bool agentDead = agentGroundHit || IsNonGroundFailure(_agentSim);
        if (agentGroundHit)
        {
            _epGroundCrash = true;
        }
        bool oppDead = IsGroundCollision(_oppSim) || IsNonGroundFailure(_oppSim);
        bool term = agentDead || oppDead;
        bool trunc = !term && _decisionStep >= _config.MaxDecisionSteps;

        reward = (float)ComputeReward(
            agentDead,
            agentGroundHit,
            oppDead,
            maxOverG,
            peakLoadFrac,
            stepWingSnap,
            peakSpeedStress,
            stepOverspeedBreach,
            fire);
        terminated = (agentDead, oppDead) switch
        {
            (false, false) => (byte)0,
            (false, true) => (byte)1,  // agent win
            (true, false) => (byte)2,  // agent loss
            (true, true) => (byte)3,   // mutual
        };
        truncated = trunc ? (byte)1 : (byte)0;

        MixStepHash();
        completedEpisodeHash = _episodeHash;

        if (term || trunc)
        {
            int steps = Math.Max(1, _decisionStep);
            LastStats = new EpisodeStats(
                Scenario: _scenario,
                Outcome: terminated,
                Steps: _decisionStep,
                DamageDealt: _epDamageDealt,
                DamageTaken: _epDamageTaken,
                MaxOverG: _epMaxOverG,
                OverGSteps: _epOverGSteps,
                WingSnap: _epWingSnap,
                GroundCrash: _epGroundCrash,
                OverspeedSteps: _epOverspeedSteps,
                OverspeedViolation: _epOverspeedViolation,
                MaxVneRatio: _epMaxVneRatio,
                MaxMachRatio: _epMaxMachRatio,
                MeanSpeedMs: _epSpeedSum / steps,
                MeanAltDeltaM: _epAltDeltaSum / steps,
                FireSteps: _epFireSteps);

            _episodeSeed = EpisodeHashing.SplitMix64(_episodeSeed);
            ResetInternal();
        }

        WriteObservation(obsOut);
    }

    private void ResetInternal()
    {
        var rng = new DeterministicRandom(_episodeSeed);
        _activeAgentDef = _agentPool.Length == 1
            ? _agentPool[0]
            : _agentPool[(int)(rng.NextUInt64() % (ulong)_agentPool.Length)];
        _activeOppDef = _oppPool.Length == 1
            ? _oppPool[0]
            : _oppPool[(int)(rng.NextUInt64() % (ulong)_oppPool.Length)];

        TrainingScenario spawnScenario = _scenario;
        if (_config.CurriculumMode == CurriculumMode.Envelope)
        {
            spawnScenario = ((int)_scenario % 5) switch
            {
                0 => TrainingScenario.LowAltDogfight,
                1 => TrainingScenario.HighSpeedDiveCap,
                2 => TrainingScenario.AerobaticTerrainRecovery,
                3 => TrainingScenario.EnergyRecovery,
                _ => TrainingScenario.DamagedFlight,
            };
        }

        // Configure deterministic rolling terrain relief (low plains, Normandy hills, or ridge valleys).
        int terrainTier = (spawnScenario == TrainingScenario.LowAltDogfight || spawnScenario == TrainingScenario.AerobaticTerrainRecovery)
            ? (1 + (int)(rng.NextUInt64() % 2UL))
            : (int)(rng.NextUInt64() % 3UL);
        double baseElevM = terrainTier switch
        {
            0 => 10.0 + rng.NextDouble() * 40.0,
            1 => 60.0 + rng.NextDouble() * 90.0,
            _ => 120.0 + rng.NextDouble() * 140.0,
        };
        double reliefM = terrainTier switch
        {
            0 => 10.0 + rng.NextDouble() * 35.0,
            1 => 70.0 + rng.NextDouble() * 140.0,
            _ => 160.0 + rng.NextDouble() * 200.0,
        };
        _terrain.Configure(ref rng, baseElevM, reliefM);

        double agentGround0 = _terrain.HeightAt(0.0, 0.0);
        double baseAgl = 900.0 + rng.NextDouble() * 2700.0;
        double baseAlt = agentGround0 + baseAgl;
        double baseSpeed = 125.0 + rng.NextDouble() * 25.0;

        AircraftState agentState;
        AircraftState oppState;
        double oppHeading;
        if (_config.CurriculumMode == CurriculumMode.GunneryDrone
            && spawnScenario != TrainingScenario.DamagedFlight)
        {
            double lowOrMidAgl = (rng.NextUInt64() & 1UL) == 0UL
                ? (380.0 + rng.NextDouble() * 520.0)
                : baseAgl;
            double aAlt = agentGround0 + lowOrMidAgl;
            double dist = 140.0 + rng.NextDouble() * 160.0;
            double lateral = (rng.NextDouble() - 0.5) * 70.0;
            double altDelta = (rng.NextDouble() - 0.5) * 50.0;
            oppHeading = (rng.NextDouble() - 0.5) * 0.25;
            double oppSpeed = baseSpeed * (0.88 + rng.NextDouble() * 0.10);
            double oppGround = _terrain.HeightAt(lateral, dist);
            agentState = AircraftState.CreateAirborne(_activeAgentDef, aAlt, baseSpeed, 0.0, 0.0, 0.0);
            oppState = AircraftState.CreateAirborne(_activeOppDef,
                DeterministicMath.Max(oppGround + 220.0, aAlt + altDelta),
                oppSpeed, oppHeading, lateral, dist);
        }
        else if (_config.CurriculumMode == CurriculumMode.Gunnery
            && (spawnScenario == TrainingScenario.Pursuit || spawnScenario == TrainingScenario.NeutralMerge))
        {
            double lowOrMidAgl = (rng.NextUInt64() & 1UL) == 0UL
                ? (450.0 + rng.NextDouble() * 650.0)
                : baseAgl;
            double aAlt = agentGround0 + lowOrMidAgl;
            double dist = 160.0 + rng.NextDouble() * 220.0;
            double lateral = (rng.NextDouble() - 0.5) * 140.0;
            double altDelta = (rng.NextDouble() - 0.5) * 100.0;
            oppHeading = (rng.NextDouble() - 0.5) * 0.55;
            double oppSpeed = baseSpeed * (0.90 + rng.NextDouble() * 0.12);
            double oppGround = _terrain.HeightAt(lateral, dist);
            agentState = AircraftState.CreateAirborne(_activeAgentDef, aAlt, baseSpeed, 0.0, 0.0, 0.0);
            oppState = AircraftState.CreateAirborne(_activeOppDef,
                DeterministicMath.Max(oppGround + 240.0, aAlt + altDelta),
                oppSpeed, oppHeading, lateral, dist);
        }
        else switch (spawnScenario)
        {
            case TrainingScenario.Pursuit:
            {
                double dist = 420.0 + rng.NextDouble() * 320.0;
                double lateral = (rng.NextDouble() - 0.5) * 160.0;
                double altDelta = (rng.NextDouble() - 0.5) * 100.0;
                oppHeading = (rng.NextDouble() - 0.5) * 0.35;
                double oppGround = _terrain.HeightAt(lateral, dist);
                agentState = AircraftState.CreateAirborne(_activeAgentDef, baseAlt, baseSpeed, 0.0, 0.0, 0.0);
                oppState = AircraftState.CreateAirborne(_activeOppDef,
                    DeterministicMath.Max(oppGround + 250.0, baseAlt + altDelta),
                    baseSpeed * 0.94, oppHeading, lateral, dist);
                break;
            }
            case TrainingScenario.DefensiveBreak:
            {
                double dist = 350.0 + rng.NextDouble() * 250.0;
                double lateral = (rng.NextDouble() - 0.5) * 120.0;
                oppHeading = (rng.NextDouble() - 0.5) * 0.25;
                double oppGround = _terrain.HeightAt(lateral, -dist);
                agentState = AircraftState.CreateAirborne(_activeAgentDef, baseAlt, baseSpeed, 0.0, 0.0, 0.0);
                oppState = AircraftState.CreateAirborne(_activeOppDef,
                    DeterministicMath.Max(oppGround + 300.0, baseAlt + 120.0),
                    baseSpeed + 15.0, oppHeading, lateral, -dist);
                break;
            }
            case TrainingScenario.EnergyRecovery:
            {
                bool highSpeedDive = (_episodeSeed & 1UL) == 1UL;
                double entrySpeed = highSpeedDive
                    ? (170.0 + rng.NextDouble() * 20.0)
                    : (72.0 + rng.NextDouble() * 18.0);
                double entryAgl = highSpeedDive ? (1800.0 + rng.NextDouble() * 1800.0) : (900.0 + rng.NextDouble() * 1200.0);
                double entryAlt = agentGround0 + entryAgl;
                oppHeading = DeterministicMath.Pi;
                double oppGround = _terrain.HeightAt(0.0, 1800.0);
                agentState = AircraftState.CreateAirborne(_activeAgentDef, entryAlt, entrySpeed, 0.0, 0.0, 0.0);
                oppState = AircraftState.CreateAirborne(_activeOppDef,
                    DeterministicMath.Max(oppGround + 500.0, entryAlt + 300.0),
                    130.0, oppHeading, (rng.NextDouble() - 0.5) * 400.0, 1800.0);
                break;
            }
            case TrainingScenario.DamagedFlight:
            {
                double dmgAlt = agentGround0 + 550.0 + rng.NextDouble() * 2000.0;
                oppHeading = DeterministicMath.Pi * 0.75;
                double oppGround = _terrain.HeightAt(400.0, 1400.0);
                agentState = AircraftState.CreateAirborne(_activeAgentDef, dmgAlt, baseSpeed, 0.0, 0.0, 0.0);
                oppState = AircraftState.CreateAirborne(_activeOppDef,
                    DeterministicMath.Max(oppGround + 350.0, dmgAlt + 100.0),
                    baseSpeed * 0.95, oppHeading, 400.0, 1400.0);
                break;
            }
            case TrainingScenario.LowAltDogfight:
            {
                double lowAgl = 280.0 + rng.NextDouble() * 570.0;
                double lowAlt = agentGround0 + lowAgl;
                double dist = 240.0 + rng.NextDouble() * 480.0;
                double lateral = (rng.NextDouble() - 0.5) * 260.0;
                double oppGround = _terrain.HeightAt(lateral, dist);
                double oppAlt = DeterministicMath.Max(oppGround + 260.0, lowAlt + (rng.NextDouble() - 0.5) * 140.0);
                oppHeading = (rng.NextDouble() - 0.5) * 2.2;
                double spd = 110.0 + rng.NextDouble() * 35.0;
                agentState = AircraftState.CreateAirborne(_activeAgentDef, lowAlt, spd, 0.0, 0.0, 0.0);
                oppState = AircraftState.CreateAirborne(_activeOppDef, oppAlt, spd * 0.95, oppHeading, lateral, dist);
                break;
            }
            case TrainingScenario.HighSpeedDiveCap:
            {
                double highAlt = agentGround0 + 4000.0 + rng.NextDouble() * 2500.0;
                double vneMs = _activeAgentDef.VneIasMs > 0.0 ? _activeAgentDef.VneIasMs : 210.0;
                double sigma = Isa.Density(highAlt) / Isa.SeaLevelDensityKgM3;
                double tasAt86Vne = (vneMs * (0.80 + rng.NextDouble() * 0.11)) / DeterministicMath.Sqrt(DeterministicMath.Max(0.35, sigma));
                double entrySpeed = DeterministicMath.Clamp(tasAt86Vne, 165.0, 235.0);
                double dist = 280.0 + rng.NextDouble() * 380.0;
                double lateral = (rng.NextDouble() - 0.5) * 140.0;
                oppHeading = (rng.NextDouble() - 0.5) * 0.30;
                agentState = AircraftState.CreateAirborne(_activeAgentDef, highAlt, entrySpeed, 0.0, 0.0, 0.0);
                oppState = AircraftState.CreateAirborne(_activeOppDef, highAlt - 180.0, entrySpeed * 0.92, oppHeading, lateral, dist);
                break;
            }
            case TrainingScenario.AerobaticTerrainRecovery:
            {
                bool invertedDive = (_episodeSeed & 1UL) == 1UL;
                double recAgl = 380.0 + rng.NextDouble() * 520.0;
                double recAlt = agentGround0 + recAgl;
                double entrySpeed = invertedDive ? (135.0 + rng.NextDouble() * 40.0) : (72.0 + rng.NextDouble() * 20.0);
                oppHeading = DeterministicMath.Pi;
                double oppGround = _terrain.HeightAt(0.0, 1200.0);
                agentState = AircraftState.CreateAirborne(_activeAgentDef, recAlt, entrySpeed, 0.0, 0.0, 0.0);
                oppState = AircraftState.CreateAirborne(_activeOppDef,
                    DeterministicMath.Max(oppGround + 350.0, recAlt + 200.0),
                    125.0, oppHeading, (rng.NextDouble() - 0.5) * 300.0, 1200.0);
                break;
            }
            default: // NeutralMerge
            {
                double offsetE = (rng.NextDouble() - 0.5) * 600.0;
                double distN = 1000.0 + rng.NextDouble() * 1100.0;
                double mergeAlt = agentGround0 + (800.0 + rng.NextDouble() * 2400.0);
                double oppGround = _terrain.HeightAt(offsetE, distN);
                oppHeading = DeterministicMath.Pi;
                agentState = AircraftState.CreateAirborne(_activeAgentDef, mergeAlt, baseSpeed, 0.0, 0.0, 0.0);
                oppState = AircraftState.CreateAirborne(_activeOppDef,
                    DeterministicMath.Max(oppGround + 280.0, mergeAlt + (rng.NextDouble() - 0.5) * 220.0),
                    baseSpeed, oppHeading, offsetE, distN);
                break;
            }
        }

        ulong simSeed = EpisodeHashing.SplitMix64(_episodeSeed ^ 0xA1B2C3D4UL);
        _agentSim = new AircraftSimulator(
            _activeAgentDef, agentState, _terrain, simSeed, ammoCatalogue: _ammo);
        _oppSim = new AircraftSimulator(
            _activeOppDef, oppState, _terrain, simSeed ^ 0x55AA55AAUL, ammoCatalogue: _ammo);

        AirborneTrimResult trim = AirborneSpawnTrimmer.SolveAndSettle(
            _agentSim, 0.0, agentState.VelocityEnu.Length, 0.0, 0.0, 0.0);
        _ = AirborneSpawnTrimmer.SolveAndSettle(
            _oppSim, oppHeading, oppState.VelocityEnu.Length, 0.0, 0.0, 0.0);

        if (spawnScenario == TrainingScenario.EnergyRecovery)
        {
            bool highSpeedDive = (_episodeSeed & 1UL) == 1UL;
            if (highSpeedDive)
            {
                Quat diveOrient = (_agentSim.State.Orientation
                    * Quat.FromAxisAngle(Vec3.UnitX, (rng.NextDouble() - 0.5) * 0.5)
                    * Quat.FromAxisAngle(Vec3.UnitY, -0.42)).Normalized();
                double spd = _agentSim.State.VelocityEnu.Length;
                _agentSim.ReframePose(_agentSim.State.Position, diveOrient.Rotate(new Vec3(spd, 0.0, 0.0)), diveOrient);
            }
            else
            {
                Quat bankTilt = (_agentSim.State.Orientation
                    * Quat.FromAxisAngle(Vec3.UnitY, 0.25)
                    * Quat.FromAxisAngle(Vec3.UnitX, (rng.NextDouble() - 0.5) * 1.1)).Normalized();
                _agentSim.ReframePose(_agentSim.State.Position, _agentSim.State.VelocityEnu, bankTilt);
            }
        }
        else if (spawnScenario == TrainingScenario.HighSpeedDiveCap)
        {
            double diveAngle = -(0.42 + rng.NextDouble() * 0.28); // -24 to -40 deg
            Quat agentDive = (_agentSim.State.Orientation
                * Quat.FromAxisAngle(Vec3.UnitY, diveAngle)
                * Quat.FromAxisAngle(Vec3.UnitX, (rng.NextDouble() - 0.5) * 0.4)).Normalized();
            double spd = _agentSim.State.VelocityEnu.Length;
            _agentSim.ReframePose(_agentSim.State.Position, agentDive.Rotate(new Vec3(spd, 0.0, 0.0)), agentDive);

            Quat oppDive = (_oppSim.State.Orientation * Quat.FromAxisAngle(Vec3.UnitY, diveAngle * 0.8)).Normalized();
            double ospd = _oppSim.State.VelocityEnu.Length;
            _oppSim.ReframePose(_oppSim.State.Position, oppDive.Rotate(new Vec3(ospd, 0.0, 0.0)), oppDive);
        }
        else if (spawnScenario == TrainingScenario.AerobaticTerrainRecovery)
        {
            bool invertedDive = (_episodeSeed & 1UL) == 1UL;
            if (invertedDive)
            {
                double rollSign = ((_episodeSeed >> 1) & 1UL) == 1UL ? 1.0 : -1.0;
                double bankRad = rollSign * (2.1 + rng.NextDouble() * 0.9);
                double pitchDownRad = 0.35 + rng.NextDouble() * 0.27;
                Quat upset = (_agentSim.State.Orientation
                    * Quat.FromAxisAngle(Vec3.UnitY, -pitchDownRad)
                    * Quat.FromAxisAngle(Vec3.UnitX, bankRad)).Normalized();
                double spd = _agentSim.State.VelocityEnu.Length;
                _agentSim.ReframePose(_agentSim.State.Position, upset.Rotate(new Vec3(spd, 0.0, 0.0)), upset);
            }
            else
            {
                Quat noseHigh = (_agentSim.State.Orientation
                    * Quat.FromAxisAngle(Vec3.UnitY, 0.28)
                    * Quat.FromAxisAngle(Vec3.UnitX, (rng.NextDouble() - 0.5) * 1.1)).Normalized();
                _agentSim.ReframePose(_agentSim.State.Position, _agentSim.State.VelocityEnu, noseHigh);
            }
        }

        _agentTarget = CreateTarget(_agentSim);
        _oppTarget = CreateTarget(_oppSim);
        _agentSim.AddTarget(_oppTarget);
        _oppSim.AddTarget(_agentTarget);

        if (spawnScenario == TrainingScenario.DamagedFlight)
        {
            InjectRandomAirframeDamage(ref rng);
        }

        PerceptionProfile agentProfile = PerceptionProfile.Average.ApplyCanopy(_activeAgentDef.Perception);
        _agentPerception = new PilotPerception(agentProfile, seed: _episodeSeed ^ 0x1111_0036UL);

        PilotPerception? oppPerception = _config.OpponentPerceives
            ? new PilotPerception(
                PerceptionProfile.Average.ApplyCanopy(_activeOppDef.Perception),
                seed: _episodeSeed ^ 0x2222_0036UL)
            : null;

        _oppLearnedPilot = null;
        _oppPursuitPilot = null;
        if (_oppPolicies is not null && _config.OpponentPolicyProb > 0.0 && rng.NextDouble() < _config.OpponentPolicyProb)
        {
            PolicyNetwork chosenOpp = _oppPolicies[(int)(rng.NextUInt64() % (ulong)_oppPolicies.Length)];
            _oppLearnedPilot = new LearnedPilot(chosenOpp, oppPerception, TrainingConfig.TicksPerDecision);
        }
        else
        {
            _oppPursuitPilot = oppPerception is not null
                ? new PursuitPilot(oppPerception)
                : new PursuitPilot();
        }

        _cloudLos.UpdateLayers(default, default, default, false);

        Vec3 toOpp = _oppSim.State.Position - _agentSim.State.Position;
        _agentPerception.Update(
            _agentSim.State,
            _agentSim.Telemetry.LoadFactorG,
            toOpp,
            _oppSim.State.VelocityEnu,
            TrainingConfig.PhysicsDt,
            sunDirection: null,
            lineOfSight: _cloudLos);

        _initialAgentAmmo = _agentSim.Weapons.TotalAmmo;
        _lastThrottle = trim.Throttle;
        _prevRangeM = toOpp.Length;
        _prevAgentHealth = _agentSim.Health;
        _prevOppHealth = _oppSim.Health;
        _decisionStep = 0;
        _epDamageDealt = 0.0;
        _epDamageTaken = 0.0;
        _epMaxOverG = 0.0;
        _epOverGSteps = 0;
        _epWingSnap = false;
        _epGroundCrash = false;
        _epOverspeedSteps = 0;
        _epOverspeedViolation = false;
        _epMaxVneRatio = 0.0;
        _epMaxMachRatio = 0.0;
        _epSpeedSum = 0.0;
        _epAltDeltaSum = 0.0;
        _epInitialAlt = _agentSim.State.Position.Z;
        _epFireSteps = 0;
        _episodeHash = EpisodeHashing.MixUInt64(EpisodeHashing.FnvOffsetBasis, _episodeSeed);
        MixStepHash();
        _hasValidReset = true;
    }

    private void InjectRandomAirframeDamage(ref DeterministicRandom rng)
    {
        int mode = (int)(rng.NextUInt64() % 3UL);
        if (mode == 0)
        {
            AirframePartId wing = (rng.NextUInt64() & 1UL) == 0UL ? AirframePartId.WingOuterL : AirframePartId.WingOuterR;
            _agentSim.AirframeDamage.DamagePart(wing, 0.45 + rng.NextDouble() * 0.45);
        }
        else if (mode == 1)
        {
            AirframePartId surf = (rng.NextUInt64() & 1UL) == 0UL ? AirframePartId.AileronL : AirframePartId.AileronR;
            _agentSim.AirframeDamage.JamPart(surf, (rng.NextDouble() - 0.5) * 0.4);
        }
        else
        {
            _agentSim.AirframeDamage.DamagePart(AirframePartId.Engine0, 0.40 + rng.NextDouble() * 0.25);
        }

        double frac = 0.55 + rng.NextDouble() * 0.30;
        _agentSim.Health = _activeAgentDef.StructuralHealth * frac;
        _agentTarget.Health = _agentSim.Health;
    }

    private double ComputeReward(
        bool agentDead,
        bool agentGroundHit,
        bool oppDead,
        double maxOverG,
        double peakLoadFrac,
        bool stepWingSnap,
        double peakSpeedStress,
        bool stepOverspeedBreach,
        bool fire)
    {
        RewardProfile profile = _config.RewardProfile;
        double r = (_scenario == TrainingScenario.Pursuit
            || _scenario == TrainingScenario.NeutralMerge
            || _scenario == TrainingScenario.LowAltDogfight)
            ? -0.002
            : 0.0;

        Vec3 toOpp = _oppSim.State.Position - _agentSim.State.Position;
        double range = toOpp.Length;
        Vec3 fwd = _agentSim.State.Orientation.Rotate(Vec3.UnitX);
        double align = range > 1e-6 ? fwd.Dot(toOpp / range) : 0.0;

        Vec3 relVel = _oppSim.State.VelocityEnu - _agentSim.State.VelocityEnu;
        double leadTime = DeterministicMath.Clamp(range / 760.0, 0.0, 1.15);
        Vec3 leadPos = toOpp + relVel * leadTime;
        double leadDist = leadPos.Length;
        double leadAlign = leadDist > 1e-6 ? fwd.Dot(leadPos / leadDist) : 0.0;
        Vec3 oppFwd = _oppSim.State.Orientation.Rotate(Vec3.UnitX);
        bool behindTarget = range > 1e-6 && oppFwd.Dot(toOpp / range) > 0.35;

        r += 0.005 * DeterministicMath.Max(0.0, align);
        double leadPos4 = leadAlign > 0.0 ? leadAlign * leadAlign * leadAlign * leadAlign : 0.0;
        if (range < 900.0)
        {
            r += 0.025 * leadPos4;
        }
        if (range >= 70.0 && range <= 380.0 && leadAlign > 0.95)
        {
            r += behindTarget ? 0.045 : 0.030;
        }
        if (fire && _agentSim.Weapons.TotalAmmo > 0)
        {
            if (range >= 55.0 && range <= 420.0 && leadAlign > 0.996)
            {
                r += 0.12;
            }
            else if (range >= 55.0 && range <= 460.0 && leadAlign > 0.985)
            {
                r += 0.04;
            }
            else if (range > 550.0 || leadAlign < 0.95)
            {
                r -= 0.004;
            }
        }

        r += DeterministicMath.Clamp((_prevRangeM - range) * 0.001, -0.04, 0.04);
        _prevRangeM = range;

        double oppDmg = DeterministicMath.Max(0.0, _prevOppHealth - _oppSim.Health);
        double agentDmg = DeterministicMath.Max(0.0, _prevAgentHealth - _agentSim.Health);
        _prevOppHealth = _oppSim.Health;
        _prevAgentHealth = _agentSim.Health;
        _epDamageDealt += oppDmg;
        _epDamageTaken += agentDmg;

        r += oppDmg * 0.20;
        r -= agentDmg * (profile == RewardProfile.SurvivalFirst ? 0.12 : 0.06);

        if (peakLoadFrac > 0.76)
        {
            r -= 1.2 * (peakLoadFrac - 0.76);
        }
        if (maxOverG > 0.0)
        {
            r -= 3.0 * maxOverG;
        }
        if (stepWingSnap)
        {
            r -= 50.0;
        }

        // Overspeed (Vne) & compressibility (Mcrit) speed-cap shaping.
        if (peakSpeedStress > 0.82)
        {
            r -= 0.6 * (peakSpeedStress - 0.82);
        }
        if (peakSpeedStress > 0.90)
        {
            r -= 2.5 * (peakSpeedStress - 0.90);
        }
        if (peakSpeedStress > 0.96)
        {
            r -= 8.0 * (peakSpeedStress - 0.96);
        }
        if (peakSpeedStress > 1.00)
        {
            r -= 16.0 * (peakSpeedStress - 1.00);
        }
        if (stepOverspeedBreach)
        {
            r -= 35.0;
        }

        // Rolling-terrain AGL clearance, terrain lookahead, and low-altitude aerobatic feasibility.
        AircraftState st = _agentSim.State;
        FlightTelemetry tm = _agentSim.Telemetry;
        Vec3 up = -st.Orientation.Rotate(Vec3.UnitZ);
        double g0 = _agentSim.GroundHeightAt(st.Position.X, st.Position.Y);
        double g25 = _agentSim.GroundHeightAt(st.Position.X + st.VelocityEnu.X * 2.5, st.Position.Y + st.VelocityEnu.Y * 2.5);
        double g50 = _agentSim.GroundHeightAt(st.Position.X + st.VelocityEnu.X * 5.0, st.Position.Y + st.VelocityEnu.Y * 5.0);
        double groundAhead = DeterministicMath.Max(g0, DeterministicMath.Max(g25, g50));
        double agl = st.Position.Z - g0;
        double projAgl4s = (st.Position.Z + st.VelocityEnu.Z * 4.0) - groundAhead;

        if (agl < 240.0)
        {
            r -= 0.50 * (1.0 - DeterministicMath.Max(0.0, agl) / 240.0);
        }
        if (agl < 100.0)
        {
            r -= 1.20;
        }
        if (projAgl4s < 260.0)
        {
            r -= 0.85 * (1.0 - DeterministicMath.Max(0.0, projAgl4s) / 260.0);
        }
        if (agl < 650.0 && (up.Z < 0.25 || fwd.Z < -0.20) && st.VelocityEnu.Z < -15.0)
        {
            // Prevent low-AGL split-S / nose-down maneuvers toward ground.
            r -= 0.45;
        }

        double easMs = tm.DynamicPressurePa > 0.0
            ? DeterministicMath.Sqrt(2.0 * tm.DynamicPressurePa / Isa.SeaLevelDensityKgM3)
            : tm.SpeedMs;
        double weightN = DeterministicMath.Max(1.0, st.MassKg * 9.81);
        double wingArea = DeterministicMath.Max(1.0, _activeAgentDef.WingAreaM2);
        double vStall = DeterministicMath.Sqrt(2.0 * weightN / (Isa.SeaLevelDensityKgM3 * wingArea * 1.35));
        if (easMs < vStall * 1.35 && fwd.Z > 0.35)
        {
            r -= 0.12;
        }

        // Personality reward shaping (Spec 0036 Step 6).
        double speed = tm.SpeedMs;
        if (profile == RewardProfile.TurnFighter)
        {
            if (range < 750.0 && leadAlign > 0.90 && speed > 80.0)
            {
                r += 0.020;
            }
        }
        else if (profile == RewardProfile.BoomAndZoom)
        {
            double oppSpeed = _oppSim.Telemetry.SpeedMs;
            double agentEnergy = st.Position.Z + (speed * speed) / 19.62;
            double oppEnergy = _oppSim.State.Position.Z + (oppSpeed * oppSpeed) / 19.62;
            if (agentEnergy > oppEnergy && speed > 130.0)
            {
                r += 0.020;
            }
            else if (speed < 90.0)
            {
                r -= 0.020;
            }
        }
        else if (profile == RewardProfile.SurvivalFirst)
        {
            if (range < 700.0 && range > 1e-6)
            {
                double oppThreatAlign = oppFwd.Dot(-toOpp / range);
                if (oppThreatAlign < 0.965)
                {
                    r += 0.020;
                }
            }
        }

        double remFrac = 1.0 - DeterministicMath.Clamp(
            _decisionStep / (double)Math.Max(1, _config.MaxDecisionSteps), 0.0, 1.0);
        if (oppDead)
        {
            r += _epDamageDealt > 10.0 ? (80.0 + 25.0 * remFrac) : 25.0;
        }

        if (agentGroundHit)
        {
            r -= 140.0;
        }
        else if (agentDead)
        {
            r -= profile == RewardProfile.SurvivalFirst ? 110.0 : 80.0;
        }

        return r;
    }

    internal void ComputeTeacherAction(PursuitPilot teacher, Span<float> actionOut)
    {
        if (!_hasValidReset)
        {
            ResetInternal();
        }

        Controls c = teacher.Compute(
            _agentSim.State,
            _oppSim.State,
            TrainingConfig.DecisionDt,
            null,
            _agentSim.Telemetry.LoadFactorG,
            sunDirection: null,
            lineOfSight: _cloudLos);

        WriteControlsAsAction(in c, actionOut);
    }

    internal void ComputeTeacherAction(LeadPursuitTeacher teacher, Span<float> actionOut)
    {
        if (!_hasValidReset)
        {
            ResetInternal();
        }

        PerceivedContact contact = _agentPerception.Contact;
        Controls c = teacher.Compute(
            _agentSim,
            in contact,
            TrainingConfig.DecisionDt);

        WriteControlsAsAction(in c, actionOut);
    }

    private static void WriteControlsAsAction(in Controls c, Span<float> actionOut)
    {
        actionOut[0] = (float)DeterministicMath.Clamp(c.Elevator, -1.0, 1.0);
        actionOut[1] = (float)DeterministicMath.Clamp(c.Aileron, -1.0, 1.0);
        actionOut[2] = (float)DeterministicMath.Clamp(c.Rudder, -1.0, 1.0);
        actionOut[3] = (float)DeterministicMath.Clamp(c.Throttle * 2.0 - 1.0, -1.0, 1.0);
        actionOut[4] = c.Fire ? 0.95f : -0.35f;
    }

    internal void WriteObservation(Span<float> obs)
    {
        Vec3 toOpp = _oppSim.State.Position - _agentSim.State.Position;
        PolicyObservationBuilder.WriteFromSimulator(
            _obsDoubleScratch,
            _agentSim,
            _agentPerception,
            _lastThrottle,
            _initialAgentAmmo,
            toOpp,
            _oppSim.State.VelocityEnu);

        for (int i = 0; i < PolicyObservationBuilder.ObservationDim; i++)
        {
            obs[i] = (float)_obsDoubleScratch[i];
        }
    }

    private void MixStepHash()
    {
        ulong h = _episodeHash;
        h = EpisodeHashing.MixUInt64(h, _agentSim.State.StateHash());
        h = EpisodeHashing.MixUInt64(h, _oppSim.State.StateHash());
        h = EpisodeHashing.MixDouble(h, _agentSim.Health);
        h = EpisodeHashing.MixDouble(h, _oppSim.Health);
        h = EpisodeHashing.MixUInt64(h, (ulong)_agentSim.Weapons.TotalAmmo);
        _episodeHash = h;
    }

    private static bool IsGroundCollision(AircraftSimulator sim)
    {
        if (sim.Crashed)
        {
            return true;
        }

        double ground = sim.GroundHeightAt(sim.State.Position.X, sim.State.Position.Y);
        return (sim.State.Position.Z - ground) < MinFloorAglM;
    }

    private static bool IsNonGroundFailure(AircraftSimulator sim) =>
        sim.Destroyed || sim.AirframeDamage.IsDestroyed || !sim.State.IsFinite;

    private static DamageTarget CreateTarget(AircraftSimulator sim) => new()
    {
        Position = sim.State.Position,
        Velocity = sim.State.VelocityEnu,
        Orientation = sim.State.Orientation,
        Radius = 6.0,
        MaxHealth = sim.Definition.StructuralHealth,
        Health = sim.Definition.StructuralHealth,
        Static = false,
        AirframeDamage = sim.AirframeDamage,
        HitboxLayout = sim.HitboxLayout,
    };

    private static void SyncHealth(AircraftSimulator sim, DamageTarget target, double healthBeforeStep)
    {
        double simDamage = DeterministicMath.Max(0.0, healthBeforeStep - sim.Health);
        target.Health = DeterministicMath.Clamp(
            target.Health - simDamage - sim.Damage.StructuralBurnPerSecond * TrainingConfig.PhysicsDt,
            0.0,
            target.MaxHealth);
        sim.Health = target.Health;
    }

    private static Controls ComputeDroneControls(AircraftSimulator oppSim, int decisionStep, ulong seed)
    {
        AircraftState s = oppSim.State;
        Vec3 fwd = s.Orientation.Rotate(Vec3.UnitX);
        Vec3 right = s.Orientation.Rotate(Vec3.UnitY);
        Vec3 up = -s.Orientation.Rotate(Vec3.UnitZ);
        double pitch = DeterministicMath.Atan2(fwd.Z, DeterministicMath.Sqrt(fwd.X * fwd.X + fwd.Y * fwd.Y));
        double bank = DeterministicMath.Atan2(-right.Z, up.Z);
        double phase = (decisionStep * TrainingConfig.DecisionDt) * 0.55 + (seed & 7UL) * 0.8;
        double targetBank = 0.42 * DeterministicMath.Sin(phase);
        double aileron = DeterministicMath.Clamp((targetBank - bank) * 1.8 - s.AngularVelocityBody.X * 0.35, -1.0, 1.0);
        double elevator = DeterministicMath.Clamp((0.02 - pitch) * 2.2 - s.AngularVelocityBody.Y * 0.55 + 0.14 * DeterministicMath.Abs(DeterministicMath.Sin(targetBank)), -0.6, 0.7);
        double rudder = DeterministicMath.Clamp(-oppSim.Telemetry.BetaRad - s.AngularVelocityBody.Z * 0.4, -0.5, 0.5);
        return new Controls(
            Elevator: elevator,
            Aileron: aileron,
            Rudder: rudder,
            Throttle: 0.85,
            GearDown: 0.0,
            Radiator: 0.5,
            Mixture: 0.9,
            Fire: false).Clamped();
    }

    private static double SanitizeAction(float a) =>
        float.IsFinite(a) ? DeterministicMath.Clamp(a, -1.0, 1.0) : 0.0;
}
