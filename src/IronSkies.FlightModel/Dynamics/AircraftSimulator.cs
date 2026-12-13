using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Aero;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Propulsion;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Aircraft;

/// <summary>External inputs for a step in a moving Earth-fixed local frame.</summary>
public readonly record struct LocalFlightEnvironment(
    double GeopotentialAltitude, Vec3 Gravity, Vec3 Coriolis, double GravityMagnitude);

/// <summary>Derived values for HUD, validation and telemetry.</summary>
public readonly record struct FlightTelemetry(
    double AlphaRad,
    double BetaRad,
    double Mach,
    double LoadFactorG,
    double ThrustN,
    double DynamicPressurePa,
    double SpeedMs,
    double DensityKgM3,
    bool OnGround,
    double BuffetIntensity = 0.0);

/// <summary>
/// Cause of a fatal crash recorded once on <see cref="AircraftSimulator"/>
/// (spec 0027 phase 1, step 5). <see cref="Terrain"/>, <see cref="Water"/>, and
/// <see cref="GearCollapse"/> are reserved for phase 2.
/// </summary>
public enum CrashCause
{
    None = 0,
    Structure = 1,
    ForestCanopy = 2,
    Terrain = 3,
    Water = 4,
    GearCollapse = 5,
}

/// <summary>
/// Integrated 6-DOF aircraft. The caller advances it with a fixed timestep
/// (240 Hz in the game). No engine dependency, no allocation in <see cref="Step"/>.
/// </summary>
public sealed class AircraftSimulator
{
    private const double MinSpeedForAero = 0.5;

    // Forest canopy collision constants (spec 0017 remaining work #2).
    // Upper 3.0 m of leafy crowns cause progressive airframe damage and drag;
    // deeper plunges into trunks/heavy limbs are fatal.
    public const double CanopySkimThresholdMeters = 3.0;
    private const double MaxCanopyCheckAglMeters = 65.0;
    private const double CanopySkimHealthFractionPerSecond = 0.90;
    private const double CanopySkimDragDecelMs2 = 28.0;
    private const double CanopySkimRollImpulseRadPerSec2 = 2.4;
    private const double CanopySkimYawImpulseRadPerSec2 = 0.9;
    private const double CanopySkimPitchDownImpulseRadPerSec2 = 0.4;

    // Propeller drag coefficients referenced to disc area. Engineering estimates
    // (see ADR-0012 and game/assets/aircraft/ju88-a4/validation.md).
    private const double WindmillDragCoefficient = 0.12;
    private const double FeatherDragCoefficient = 0.015;

    private readonly IGroundSurface _ground;
    private Vec3 _lastStepPosition;
    private Quat _lastStepOrientation;
    private readonly IObstacleField _obstacles;
    private readonly IForestCanopyQuery? _forestCanopy;
    private readonly IEngineModel[] _engineModels;
    private readonly EngineDefinition[] _engineConfigs;
    private readonly double[] _engineThrottleOverride;
    private readonly double[] _engineMixtureOverride;
    private readonly bool[] _engineFailed;
    private readonly WeaponSystem _weapons;
    private readonly StoreSystem _stores;
    private readonly FuelMassModel? _fuelMassModel;
    private readonly double[] _lastGearCompressionM;
    private readonly double[] _lastGearNormalLoadN;
    private readonly bool[] _gearLegCollapsed;
    private readonly double[] _gearLegPeakLoadN;
    private readonly bool[] _propStruck;
    private readonly AirframeContactModel _contactModel;
    private readonly bool _hasRetractableGear;
    private readonly bool _hasFixedGear;
    private bool _wasOnGround;
    private bool _wasOnGear;
    private bool _hasBeenOnGround;
    private bool _hasLiftedOff;
    private double _flapPosition;
    private double _gearPosition = 1.0;

    private DrydenTurbulence _turbulence;

    // Total propeller thrust from the previous step, used for the propwash dynamic
    // pressure (step 5, spec 0012). One step of lag at 240 Hz is negligible.
    private double _lastThrust;

    // Elapsed simulation time, used to drive the deterministic buffet oscillation
    // (step 6 goal 3, spec 0012). A single double, so the step stays allocation-free.
    private double _simTime;

    // 1-pole filtered angle-of-attack rate for downwash-lag pitch damping (CmAlphaDot,
    // spec 0023 phase 2). Stored as scalar primitives so Step remains zero-allocation.
    private const double AlphaDotFilterTauSeconds = 0.02;
    private double _prevAlphaRad;
    private double _alphaDotFiltered;
    private bool _hasPrevAlpha;

    private double _appliedDetachedMassKg;
    private double _overGAccumSeconds;
    private readonly AirframeMassProperties _airframeMassProperties;

    /// <summary>Multi-part OBB layout for terminal ballistics (ADR-0020).</summary>
    public AirframeHitboxLayout HitboxLayout { get; }

    /// <summary>Authoritative 32-part structural damage state (ADR-0020).</summary>
    public AirframeDamageState AirframeDamage { get; }

    /// <summary>
    /// True on single-player and authoritative server so overspeed/over-G can snap parts;
    /// false on remote multiplayer clients which apply irreversible detachments from server frames.
    /// </summary>
    /// <summary>
    /// Enables V_NE/M_crit_limit/V_FE/V_LE/over-G structural limits and high-speed aeroelastic
    /// effects. Defaults true for all SP/MP simulation; synthetic wind-tunnel tests probing
    /// above structural limits set this false.
    /// </summary>
    public bool StructuralEnvelopeEnabled { get; set; } = true;

    public bool AllowIrreversibleStructuralFailure { get; set; } = true;

    public AircraftDefinition Definition { get; }
    public AircraftState State { get; }
    public FlightTelemetry Telemetry { get; private set; }
    public Vec3 CenterOfGravityBody => _fuelMassModel?.At(State.FuelKg).CenterBody ?? Vec3.Zero;

    /// <summary>Actual flap position, 0 (up) … 1 (full down).</summary>
    public double FlapPosition => _flapPosition;

    /// <summary>Actual gear position, 0 (up) … 1 (down).</summary>
    public double GearPosition => _gearPosition;

    /// <summary>
    /// Mean wind velocity in the ENU frame (m/s). The default is calm; the runtime sets
    /// this from the weather. The gust from <see cref="TurbulenceIntensity"/> is added to
    /// it before the air-relative airflow is computed (spec 0012 step 1).
    /// </summary>
    public Vec3 WindVelocityEnu { get; set; }

    /// <summary>
    /// Turbulence intensity, 0 (smooth) … 1 (severe). Default 0 leaves the simulation
    /// byte-identical to the pre-spec behaviour. A three-axis Dryden gust is
    /// added to <see cref="WindVelocityEnu"/>; the noise is seeded, so it is deterministic.
    /// </summary>
    public double TurbulenceIntensity { get; set; }

    /// <summary>
    /// Resets the seeded gust stream (spec 0012 step 7). The multiplayer client calls
    /// this when the server's weather message arrives after the predicted simulator was
    /// created, so its gust stream matches the server's copy from the next step on.
    /// </summary>
    public void SetTurbulenceSeed(ulong seed) =>
        _turbulence = new DrydenTurbulence(seed);

    /// <summary>Seeds the gear/flap positions for airborne starts or replay setup.</summary>
    public void SetGearAndFlaps(double gearDown, double flapDown)
    {
        _gearPosition = _hasRetractableGear ? DeterministicMath.Clamp(gearDown, 0.0, 1.0) : 1.0;
        _flapPosition = DeterministicMath.Clamp(flapDown, 0.0, 1.0);
    }

    public double EngineRpm => _engineModels[0].Rpm;
    public double ManifoldPressureInHg => _engineModels[0].ManifoldPressureInHg;
    public double CoolantC => _engineModels[0].CoolantC;
    public double OilC => _engineModels[0].OilC;
    public double EnginePowerWatts => _engineModels[0].PowerWatts;
    public double BoostSeconds => _engineModels[0].BoostSeconds;
    public WeaponSystem Weapons => _weapons;

    /// <summary>External stores (bombs, rockets, drop tanks) carried and released (S5).</summary>
    public StoreSystem Stores => _stores;

    /// <summary>Number of installed engines (1 for every aircraft without an engines array).</summary>
    public int EngineCount => _engineModels.Length;

    public double EngineRpmAt(int index) => _engineModels[ClampEngineIndex(index)].Rpm;
    public double EngineManifoldPressureAt(int index) =>
        _engineModels[ClampEngineIndex(index)].ManifoldPressureInHg;
    public double EngineCoolantAt(int index) => _engineModels[ClampEngineIndex(index)].CoolantC;
    public double EngineOilAt(int index) => _engineModels[ClampEngineIndex(index)].OilC;
    public double? EngineExhaustGasTempAt(int index) =>
        _engineModels[ClampEngineIndex(index)] is JetEngineModel jet ? jet.ExhaustGasTempC : null;
    public double EnginePowerWattsAt(int index) =>
        _engineModels[ClampEngineIndex(index)].PowerWatts;
    public bool EngineFailedAt(int index) => _engineModels[ClampEngineIndex(index)].Seized;
    public bool EngineFeatheredAt(int index) =>
        _engineModels[ClampEngineIndex(index)].Feathered;
    public bool EngineWindmillingAt(int index) =>
        _engineModels[ClampEngineIndex(index)].Windmilling;

    /// <summary>True while engine <paramref name="index"/> is flamed out (turbojet only).</summary>
    public bool EngineFlamedOutAt(int index) =>
        _engineModels[ClampEngineIndex(index)].FlamedOut;

    /// <summary>Numeric supercharger stage of engine <paramref name="index"/> (0 = NA/jet, 1 = MS/low, 2 = FS/high).</summary>
    public int EngineSuperchargerStageIndexAt(int index) =>
        _engineModels[ClampEngineIndex(index)].SuperchargerStageIndex;

    /// <summary>Active supercharger stage of engine <paramref name="index"/>.</summary>
    public SuperchargerStage EngineSuperchargerStageAt(int index) =>
        _engineModels[ClampEngineIndex(index)].ActiveSuperchargerStage;

    /// <summary>Mixture power multiplier of engine <paramref name="index"/>.</summary>
    public double EngineMixturePowerFactorAt(int index) =>
        _engineModels[ClampEngineIndex(index)].MixturePowerFactor;

    /// <summary>Mixture fuel-flow multiplier of engine <paramref name="index"/>.</summary>
    public double EngineMixtureFuelScaleAt(int index) =>
        _engineModels[ClampEngineIndex(index)].MixtureFuelScale;

    /// <summary>True when engine <paramref name="index"/> uses automatic mixture control.</summary>
    public bool EngineIsAutoMixtureAt(int index) =>
        _engineModels[ClampEngineIndex(index)].IsAutoMixture;

    /// <summary>True when engine <paramref name="index"/> has continuous mixture leaning enabled.</summary>
    public bool EngineIsMixtureLeaningEnabledAt(int index) =>
        _engineModels[ClampEngineIndex(index)].IsMixtureLeaningEnabled;

    /// <summary>Active supercharger mode of engine <paramref name="index"/>.</summary>
    public SuperchargerMode EngineSuperchargerModeAt(int index) =>
        _engineModels[ClampEngineIndex(index)].SuperchargerMode;

    /// <summary>Sets supercharger gear mode across all installed engines.</summary>
    public void SetSuperchargerMode(SuperchargerMode mode)
    {
        for (int i = 0; i < _engineModels.Length; i++)
        {
            _engineModels[i].SuperchargerMode = mode;
        }
    }

    /// <summary>Cycles supercharger mode Auto -&gt; Low -&gt; High -&gt; Auto when multi-speed supercharged.</summary>
    public SuperchargerMode CycleSuperchargerMode()
    {
        bool multiSpeed = false;
        for (int i = 0; i < _engineConfigs.Length; i++)
        {
            if (!_engineConfigs[i].IsJet && _engineConfigs[i].Gearbox is { GearCount: > 1 })
            {
                multiSpeed = true;
                break;
            }
        }

        if (!multiSpeed)
        {
            return SuperchargerMode.Auto;
        }

        SuperchargerMode next = _engineModels[0].SuperchargerMode switch
        {
            SuperchargerMode.Auto => SuperchargerMode.Low,
            SuperchargerMode.Low => SuperchargerMode.High,
            _ => SuperchargerMode.Auto,
        };
        SetSuperchargerMode(next);
        return next;
    }

    public int SuperchargerStageIndex => _engineModels[0].SuperchargerStageIndex;
    public SuperchargerStage ActiveSuperchargerStage => _engineModels[0].ActiveSuperchargerStage;
    public double MixturePowerFactor => _engineModels[0].MixturePowerFactor;
    public double MixtureFuelScale => _engineModels[0].MixtureFuelScale;

    public double TotalEnginePowerWatts
    {
        get
        {
            double total = 0.0;
            for (int i = 0; i < _engineModels.Length; i++)
            {
                total += _engineModels[i].PowerWatts;
            }

            return total;
        }
    }

    private int ClampEngineIndex(int index) =>
        index < 0 ? 0 : index >= _engineModels.Length ? _engineModels.Length - 1 : index;

    /// <summary>Overrides one engine's throttle (0…1); <see cref="ClearEngineControls"/> restores the link.</summary>
    public void SetEngineThrottle(int index, double throttle)
    {
        _engineThrottleOverride[ClampEngineIndex(index)] =
            DeterministicMath.Clamp(throttle, 0.0, 1.0);
    }

    /// <summary>Overrides one engine's mixture (0…1); <see cref="ClearEngineControls"/> restores the link.</summary>
    public void SetEngineMixture(int index, double mixture)
    {
        _engineMixtureOverride[ClampEngineIndex(index)] =
            DeterministicMath.Clamp(mixture, 0.0, 1.0);
    }

    /// <summary>Restores the default linked throttle/mixture for every engine.</summary>
    public void ClearEngineControls()
    {
        for (int i = 0; i < _engineThrottleOverride.Length; i++)
        {
            _engineThrottleOverride[i] = -1.0;
            _engineMixtureOverride[i] = -1.0;
        }
    }

    /// <summary>Feathers (or un-feathers) one propeller.</summary>
    public void SetEngineFeathered(int index, bool feathered)
    {
        _engineModels[ClampEngineIndex(index)].Feathered = feathered;
    }

    /// <summary>Marks one engine as failed (test/AI hook); damage can also seize it.</summary>
    public void SetEngineFailed(int index, bool failed)
    {
        _engineFailed[ClampEngineIndex(index)] = failed;
    }

    /// <summary>Feathers the engine with the most damage; returns its index or -1.</summary>
    public int FeatherMostDamagedEngine()
    {
        int best = -1;
        double bestDamage = 0.02;
        for (int i = 0; i < _engineModels.Length; i++)
        {
            double damage = Damage.EngineDamageAt(i);
            if (!_engineModels[i].Feathered && damage > bestDamage)
            {
                bestDamage = damage;
                best = i;
            }
        }

        if (best >= 0)
        {
            _engineModels[best].Feathered = true;
        }

        return best;
    }


    /// <summary>Structural health, 0…<see cref="AircraftDefinition.StructuralHealth"/>. The game syncs this from projectile hits.</summary>
    public double Health { get; set; } = 100.0;

    /// <summary>
    /// Health lost to survivable ground contact (gear overload/collapse, airframe scrape, prop
    /// strike), capped by the health actually missing. Excluded from the engine/fuel ignition
    /// blend in <see cref="DamageModel.Update"/>; reset by a fatal crash.
    /// </summary>
    public double GroundContactDamage =>
        DeterministicMath.Clamp(_groundContactDamage, 0.0, DeterministicMath.Max(0.0, Definition.StructuralHealth - Health));

    private double _groundContactDamage;
    private double _healthAfterLastStep = double.PositiveInfinity;

    /// <summary>Battle damage derived from <see cref="Health"/>.</summary>
    public DamageModel Damage { get; } = new();

    public bool Destroyed => Health <= 0.0;

    /// <summary>
    /// True after a fatal crash (structure or forest canopy in phase 1).
    /// The crash uses the same terminal state as a destroyed aircraft: health zero,
    /// velocity and rotation stopped, so the game's down/respawn paths fire.
    /// </summary>
    public bool Crashed { get; private set; }

    /// <summary>Cause of the fatal crash, set once when the aircraft crashes.</summary>
    public CrashCause CrashCause { get; private set; } = CrashCause.None;

    /// <summary>True when the fatal crash was caused by hitting forest canopy (spec 0017).</summary>
    public bool CrashedIntoCanopy => CrashCause == CrashCause.ForestCanopy;

    /// <summary>Canonical log label for a <see cref="CrashCause"/> value.</summary>
    public static string CrashCauseLabel(CrashCause cause) => cause switch
    {
        CrashCause.Structure => "structure",
        CrashCause.ForestCanopy => "forest canopy",
        CrashCause.Terrain => "terrain",
        CrashCause.Water => "water",
        CrashCause.GearCollapse => "gear collapse",
        _ => "none",
    };

    /// <summary>Canopy penetration depth (m) from the last step, 0 when clear.</summary>
    public double LastCanopyPenetrationMeters { get; private set; }

    /// <summary>
    /// Minimum ground speed (m/s) required for a canopy collision check, preventing
    /// false tree strikes while stationary, taxiing, or rolling below takeoff speed.
    /// </summary>
    public static double MinCanopyStrikeSpeedMs(AircraftDefinition definition) =>
        DeterministicMath.Max(15.0, definition.Takeoff.RotateSpeedMs * 0.55);
    public double LastAeroRollMoment { get; private set; }
    public double LastEngineRollMoment { get; private set; }
    public double LastGearRollMoment { get; private set; }
    public double LastGearVerticalRollMoment { get; private set; }
    public double LastGearLateralRollMoment { get; private set; }
    public double LastGearSteeringRollMoment { get; private set; }
    public double LastGyroRollMoment { get; private set; }
    public double LastTunnelCorrectionMeters { get; private set; }
    /// <summary>Effective elevator surface deflection (-1..+1, includes trim and damage authority) from the last step.</summary>
    public double LastElevatorDeflection { get; private set; }
    /// <summary>Effective aileron surface deflection (-1..+1, includes trim, damage authority and roll bias) from the last step.</summary>
    public double LastAileronDeflection { get; private set; }
    /// <summary>Effective rudder surface deflection (-1..+1, includes trim and damage authority) from the last step.</summary>
    public double LastRudderDeflection { get; private set; }

    /// <summary>Number of landing-gear legs (read-only presentation telemetry).</summary>
    public int GearLegCount => _lastGearCompressionM.Length;

    /// <summary>Compression depth (m) of gear leg <paramref name="index"/> on the last step (0 when airborne).</summary>
    public double LastGearCompressionAt(int index) =>
        (uint)index < (uint)_lastGearCompressionM.Length ? _lastGearCompressionM[index] : 0.0;

    /// <summary>Normal ground reaction load (N) on gear leg <paramref name="index"/> on the last step (0 when airborne).</summary>
    public double LastGearNormalLoadAt(int index) =>
        (uint)index < (uint)_lastGearNormalLoadN.Length ? _lastGearNormalLoadN[index] : 0.0;

    /// <summary>True when landing-gear leg <paramref name="legIndex"/> has structurally collapsed (spec 0027 phase 3).</summary>
    public bool IsGearLegCollapsed(int legIndex) =>
        (uint)legIndex < (uint)_gearLegCollapsed.Length && _gearLegCollapsed[legIndex];

    /// <summary>True when at least one landing-gear leg has collapsed.</summary>
    public bool AnyGearCollapsed { get; private set; }

    /// <summary>True once any piston propeller disc has struck terrain.</summary>
    public bool PropellerStruck { get; private set; }

    /// <summary>True once either wingtip has scraped terrain.</summary>
    public bool WingtipStruck { get; private set; }

    /// <summary>Vertical sink rate (m/s, positive downward) recorded on the most recent touchdown.</summary>
    public double LastTouchdownSinkRateMs { get; private set; }

    /// <summary>Precomputed airframe contact points and gear overload limits for this aircraft.</summary>
    public AirframeContactModel ContactModel => _contactModel;

    public void AddTarget(DamageTarget target)
    {
        _weapons.AddTarget(target);
        _stores.AddTarget(target);
    }

    public AircraftSimulator(
        AircraftDefinition definition,
        AircraftState? initialState = null,
        IGroundSurface? ground = null,
        ulong randomSeed = 0x1F2E3D4C5B6A7988UL,
        IObstacleField? obstacles = null,
        LoadoutDefinition? loadout = null,
        IReadOnlyDictionary<string, StoreDefinition>? storeCatalogue = null,
        IForestCanopyQuery? forestCanopy = null,
        AmmunitionCatalogue? ammoCatalogue = null)
    {
        ArgumentNullException.ThrowIfNull(definition);
        definition.Validate();
        Definition = definition;
        State = initialState ?? AircraftState.CreateAirborne(definition);
        _lastStepPosition = State.Position;
        _lastStepOrientation = State.Orientation;
        _ground = ground ?? FlatGround.Instance;
        _obstacles = obstacles ?? NoObstacles.Instance;
        _forestCanopy = forestCanopy;
        _engineConfigs = definition.EngineUnits;
        _engineModels = new IEngineModel[_engineConfigs.Length];
        _engineThrottleOverride = new double[_engineConfigs.Length];
        _engineMixtureOverride = new double[_engineConfigs.Length];
        _engineFailed = new bool[_engineConfigs.Length];
        for (int i = 0; i < _engineConfigs.Length; i++)
        {
            _engineModels[i] = _engineConfigs[i].IsJet
                ? new JetEngineModel(_engineConfigs[i])
                : new EngineModel(_engineConfigs[i]);
            _engineThrottleOverride[i] = -1.0;
            _engineMixtureOverride[i] = -1.0;
        }

        WeaponDefinition[]? extraWeapons = null;
        if (loadout is { WeaponAdditions.Length: > 0 })
        {
            extraWeapons = new WeaponDefinition[loadout.WeaponAdditions.Length];
            for (int i = 0; i < extraWeapons.Length; i++)
            {
                extraWeapons[i] = loadout.WeaponAdditions[i].Weapon;
            }
        }

        _weapons = new WeaponSystem(definition, randomSeed, ammoCatalogue, 0.0, extraWeapons);
        _stores = new StoreSystem(loadout, storeCatalogue);
        HitboxLayout = AirframeHitboxLayout.FromDefinition(definition);
        AirframeDamage = new AirframeDamageState(_engineModels.Length);
        _airframeMassProperties = new AirframeMassProperties(definition, HitboxLayout);
        _fuelMassModel = definition.FuelTanks is null ? null : new FuelMassModel(definition);
        _lastGearCompressionM = new double[definition.GearLegs.Length];
        _lastGearNormalLoadN = new double[definition.GearLegs.Length];
        _gearLegCollapsed = new bool[definition.GearLegs.Length];
        _gearLegPeakLoadN = new double[definition.GearLegs.Length];
        _propStruck = new bool[_engineConfigs.Length];
        _contactModel = AirframeContactModel.FromDefinition(definition);
        bool hasRetractable = false;
        bool hasFixed = false;
        for (int i = 0; i < definition.GearLegs.Length; i++)
        {
            if (definition.GearLegs[i].Retractable)
            {
                hasRetractable = true;
            }
            else
            {
                hasFixed = true;
            }
        }
        _hasRetractableGear = hasRetractable;
        _hasFixedGear = hasFixed;
        _turbulence = new DrydenTurbulence(randomSeed);
        Health = definition.StructuralHealth;

        // Carried stores add mass from the first tick (0 when no loadout, so the
        // pre-S5 trajectory is byte-identical).
        State.MassKg += _stores.AttachedMassKg;
    }

    /// <summary>Expresses the current pose in a new integration frame without a teleport sweep.
    /// Use only at a tick boundary, before Step. Ground, wind and obstacles must use the new
    /// frame; active projectiles and released stores require a persistent combat frame.</summary>
    public void ReframePose(Vec3 position, Vec3 velocity, Quat orientation)
    {
        State.Position = _lastStepPosition = position;
        State.VelocityEnu = velocity;
        State.Orientation = _lastStepOrientation = orientation;
    }

    public void Step(Controls rawControls, double dt) => Step(rawControls, dt, null);

    public void Step(Controls rawControls, double dt, LocalFlightEnvironment? environment,
        ICombatFrame? combatFrame = null)
    {
        if (dt <= 0.0)
        {
            throw new ArgumentOutOfRangeException(nameof(dt), "Timestep must be positive.");
        }

        Controls c = rawControls.Clamped();
        _simTime += dt;
        if (Destroyed)
        {
            c = c with { Throttle = 0.0, Fire = false };
        }

        AircraftDefinition d = Definition;
        if (!AirframeDamage.IsIntact)
        {
            if (AirframeDamage.IsPilotKilled)
            {
                c = c with { Elevator = 0.0, Aileron = 0.0, Rudder = 0.0 };
            }

            AirframeDamage.TickSystems(dt, c.Extinguish);
            double leakKgS = AirframeDamage.TotalFuelLeakKgPerSecond();
            if (leakKgS > 0.0 && State.FuelKg > 0.0)
            {
                double leaked = DeterministicMath.Min(State.FuelKg, leakKgS * dt);
                State.FuelKg -= leaked;
                State.MassKg = DeterministicMath.Max(1.0, State.MassKg - leaked);
            }

            _airframeMassProperties.SyncMask(AirframeDamage.DetachedMask);
            if (_airframeMassProperties.DetachedMassKg != _appliedDetachedMassKg)
            {
                double baseTotalMass = State.MassKg + _appliedDetachedMassKg;
                double delta = _airframeMassProperties.DetachedMassKg - _appliedDetachedMassKg;
                State.MassKg = DeterministicMath.Max(d.EmptyMassKg * 0.30, State.MassKg - delta);
                _appliedDetachedMassKg = _airframeMassProperties.DetachedMassKg;
            }
        }

        FuelMassProperties massProperties = _fuelMassModel?.At(State.FuelKg) ?? default;
        bool hasDetachedMass = _airframeMassProperties.DetachedMassKg > 0.0;
        if (hasDetachedMass)
        {
            FuelMassProperties baseProps = _fuelMassModel is not null
                ? massProperties
                : new FuelMassProperties(
                    Vec3.Zero,
                    new InertiaTensor(new Vec3(d.IxxKgM2, d.IyyKgM2, d.IzzKgM2), Vec3.Zero));
            massProperties = _airframeMassProperties.Combine(
                State.MassKg + _appliedDetachedMassKg, baseProps, out _);
        }
        bool useCustomInertia = _fuelMassModel is not null || hasDetachedMass;
        Vec3 center = massProperties.CenterBody;
        if (Health > _healthAfterLastStep)
        {
            // External repair/respawn/reconciliation raised the health: retire that much of the
            // recorded ground-contact loss so later combat damage is not mistaken for it.
            _groundContactDamage = DeterministicMath.Max(0.0, _groundContactDamage - (Health - _healthAfterLastStep));
        }

        if (!AirframeDamage.IsIntact)
        {
            AirframeDamage.ProjectToLegacy(Damage);
            double derivedHealth = AirframeDamage.DerivedHealthFraction() * d.StructuralHealth;
            if (derivedHealth < Health)
            {
                Health = derivedHealth;
            }
            if (AirframeDamage.IsDestroyed && !Crashed)
            {
                MarkCrashed(State.Position, CrashCause.Structure);
            }
        }
        else
        {
            Damage.Update(Health, d.StructuralHealth, GroundContactDamage);
            Damage.Tick(dt, c.Extinguish);
        }

        for (int i = 0; i < _engineModels.Length; i++)
        {
            bool partDetached = !AirframeDamage.IsIntact
                && AirframeDamage.IsDetached((AirframePartId)((int)AirframePartId.Engine0 + i));
            double engIntegrity = !AirframeDamage.IsIntact ? AirframeDamage.EngineIntegrityAt(i) : 1.0;
            _engineModels[i].PowerScale = DeterministicMath.Min(Damage.EnginePowerScaleFor(i), engIntegrity);
            _engineModels[i].Seized = _engineFailed[i] || Damage.EngineSeizedFor(i) || partDetached;
            if (!AirframeDamage.IsIntact)
            {
                _engineModels[i].CoolantLevel = AirframeDamage.EngineCoolantAt(i);
                _engineModels[i].OilLevel = AirframeDamage.EngineOilAt(i);
            }
        }

        if (Crashed)
        {
            // A fatally crashed aircraft remains halted at the impact site while active
            // projectiles, stores, engines and fires continue to tick deterministically.
            Health = 0.0;
            State.VelocityEnu = Vec3.Zero;
            State.AngularVelocityBody = Vec3.Zero;
            AtmosphereSample crashedAtm = Isa.Sample(environment?.GeopotentialAltitude ?? State.AltitudeMeters);
            for (int i = 0; i < _engineModels.Length; i++)
            {
                _engineModels[i].Seized = true;
                _engineModels[i].Step(0.0, 0.0, c.Radiator, crashedAtm, dt, 0.0);
            }

            _lastThrust = 0.0;
            _lastStepPosition = State.Position;
            _lastStepOrientation = State.Orientation;
            _weapons.Step(false, State.Orientation, State.Position, Vec3.Zero, _ground, dt, combatFrame);
            _stores.Step(false, false, State.Orientation, State.Position, Vec3.Zero, _ground, dt, combatFrame);
            bool crashedOnGround = CrashCause == CrashCause.Terrain || CrashCause == CrashCause.GearCollapse;
            Telemetry = new FlightTelemetry(
                0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, crashedAtm.DensityKgM3, crashedOnGround, 0.0);
            _healthAfterLastStep = Health;
            return;
        }

        _flapPosition = MoveToward(_flapPosition, c.Flaps, dt, d.FlapTravelSeconds);
        _gearPosition = _hasRetractableGear
            ? MoveToward(_gearPosition, c.GearDown, dt, d.GearTravelSeconds)
            : 1.0;
        LastTunnelCorrectionMeters = 0.0;
        if (!Crashed && (State.Position != _lastStepPosition || !State.Orientation.Equals(_lastStepOrientation)))
        {
            // A caller can replace the pose without a physical sweep (reset/reconciliation).
            // Recover invalid overlap before handing it to the spring.
            PreventTunnel(State.Position, State.Orientation, externalPose: true);
            ResetAlphaDotState();
        }

        double authority = Damage.ControlScale;
        double elevatorInput = Damage.ElevatorJammed ? 0.05 : c.Elevator;
        double aileronInput = Damage.AileronJammed ? 0.0 : c.Aileron;
        double rudderInput = Damage.RudderJammed ? 0.0 : c.Rudder;
        double trimElevator = Damage.TrimJammed || !d.Trim.Elevator ? 0.0 : c.TrimElevator;
        double trimAileron = Damage.TrimJammed || !d.Trim.Aileron ? 0.0 : c.TrimAileron;
        double trimRudder = Damage.TrimJammed || !d.Trim.Rudder ? 0.0 : c.TrimRudder;

        Quat q = State.Orientation;
        Vec3 previousPosition = State.Position;
        Vec3 vBody = q.InverseRotate(State.VelocityEnu);

        // Air-relative airflow: the aircraft flies through the air mass, so the
        // aerodynamic angles, dynamic pressure and Mach use the wind-corrected
        // velocity, not the ground velocity. In calm air (the default) this is
        // identical to vBody, so existing behaviour is unchanged.
        Vec3 gustEnu = TurbulenceIntensity > 0.0 ? SampleGust(dt) : Vec3.Zero;
        Vec3 airVelocityBody = vBody - q.InverseRotate(WindVelocityEnu + gustEnu);
        double airspeed = airVelocityBody.Length;
        AtmosphereSample atm = Isa.Sample(environment?.GeopotentialAltitude ?? State.AltitudeMeters);
        for (int i = 0; i < _engineModels.Length; i++)
        {
            double throttle = _engineThrottleOverride[i] >= 0.0
                ? _engineThrottleOverride[i]
                : c.Throttle;
            double mixture = _engineMixtureOverride[i] >= 0.0
                ? _engineMixtureOverride[i]
                : c.Mixture;
            _engineModels[i].Step(throttle, mixture, c.Radiator, atm, dt,
                State.FuelKg + _stores.DropTankFuelKg);
        }

        double alpha = 0.0;
        double beta = 0.0;
        double alphaDot = 0.0;
        if (airspeed > MinSpeedForAero)
        {
            alpha = DeterministicMath.Atan2(airVelocityBody.Z, airVelocityBody.X);
            double horizontal = DeterministicMath.Sqrt(
                airVelocityBody.X * airVelocityBody.X + airVelocityBody.Z * airVelocityBody.Z);
            beta = DeterministicMath.Atan2(airVelocityBody.Y, horizontal);
            if (_hasPrevAlpha)
            {
                double rawAlphaDot = (alpha - _prevAlphaRad) / dt;
                double filterGain = dt / (AlphaDotFilterTauSeconds + dt);
                _alphaDotFiltered += (rawAlphaDot - _alphaDotFiltered) * filterGain;
                alphaDot = _alphaDotFiltered;
            }
            _prevAlphaRad = alpha;
            _hasPrevAlpha = true;
        }
        else
        {
            ResetAlphaDotState();
        }

        Vec3 omega = State.AngularVelocityBody;
        double qhat = airspeed > MinSpeedForAero ? omega.Y * d.MeanChordM / (2.0 * airspeed) : 0.0;
        double phat = airspeed > MinSpeedForAero ? omega.X * d.WingSpanM / (2.0 * airspeed) : 0.0;
        double rhat = airspeed > MinSpeedForAero ? omega.Z * d.WingSpanM / (2.0 * airspeed) : 0.0;
        double alphaDotHat = airspeed > MinSpeedForAero ? alphaDot * d.MeanChordM / (2.0 * airspeed) : 0.0;

        double qbar = 0.5 * atm.DensityKgM3 * airspeed * airspeed;

        // Free-stream Mach number. Computed here (not at the end of the step) so the
        // aerodynamic coefficients can use it: a 2-D (alpha × Mach) table interpolates in
        // Mach, and the compressibility model (spec 0012 step 6) needs it too. In calm air
        // this is identical to the pre-spec value; the default 1-D path ignores it.
        double mach = airspeed / atm.SpeedOfSoundMs;

        // Dynamic-pressure control-force stiffening and transonic control roll-off
        // (spec 0023 phase 3). All multipliers equal 1.0 when their parameters are 0,
        // keeping legacy definitions bit-identical.
        double machCtrl = AeroModel.MachControlFactor(d, mach);
        double elevStiff = AeroModel.ControlStiffeningFactor(qbar, d.ElevatorStiffeningQPa);
        double ailStiff = AeroModel.ControlStiffeningFactor(qbar, d.AileronStiffeningQPa);
        double rudStiff = AeroModel.ControlStiffeningFactor(qbar, d.RudderStiffeningQPa);

        double elevatorRaw = (elevatorInput * elevStiff + trimElevator * d.TrimElevatorAuthority) * authority;
        if (d.FixedElevatorTabBias != 0.0)
        {
            elevatorRaw += d.FixedElevatorTabBias;
        }
        elevatorRaw *= machCtrl;

        double aileronRaw = (aileronInput * ailStiff + trimAileron * d.TrimAileronAuthority) * authority
            + Damage.RollBias;
        if (d.FixedAileronTabBias != 0.0)
        {
            aileronRaw += d.FixedAileronTabBias;
        }
        aileronRaw *= machCtrl;

        double rudderRaw = (rudderInput * rudStiff + trimRudder * d.TrimRudderAuthority) * authority;
        if (d.FixedRudderTabBias != 0.0)
        {
            rudderRaw += d.FixedRudderTabBias;
        }
        rudderRaw *= machCtrl;

        double elevator = DeterministicMath.Clamp(elevatorRaw, -1.0, 1.0);
        double aileron = DeterministicMath.Clamp(aileronRaw, -1.0, 1.0);
        double rudder = DeterministicMath.Clamp(rudderRaw, -1.0, 1.0);
        double effectiveFlapPos = _flapPosition;
        if (!AirframeDamage.IsIntact)
        {
            double tailAuthority = 0.5 * (
                AirframeDamage.SurfaceEffectiveness(AirframePartId.TailplaneL)
                + AirframeDamage.SurfaceEffectiveness(AirframePartId.TailplaneR));
            double elevAuthority = 0.5 * (
                AirframeDamage.SurfaceEffectiveness(AirframePartId.ElevatorL)
                + AirframeDamage.SurfaceEffectiveness(AirframePartId.ElevatorR));
            double ailAuthority = 0.5 * (
                AirframeDamage.SurfaceEffectiveness(AirframePartId.AileronL)
                + AirframeDamage.SurfaceEffectiveness(AirframePartId.AileronR));
            double rudAuthority = AirframeDamage.SurfaceEffectiveness(AirframePartId.Rudder)
                * AirframeDamage.SurfaceEffectiveness(AirframePartId.Fin);
            elevator *= elevAuthority * tailAuthority;
            aileron *= ailAuthority;
            rudder *= rudAuthority;
            effectiveFlapPos *= 0.5 * (
                AirframeDamage.SurfaceEffectiveness(AirframePartId.FlapL)
                + AirframeDamage.SurfaceEffectiveness(AirframePartId.FlapR));
        }

        // High-speed compressibility / aeroelastic aileron reversal roll-off above 1.05 V_NE (ADR-0020).
        if (StructuralEnvelopeEnabled && d.VneIasMs > 0.0 && qbar > 0.0)
        {
            double easCheckMs = DeterministicMath.Sqrt(2.0 * qbar / Isa.SeaLevelDensityKgM3);
            double vneFrac = easCheckMs / d.VneIasMs;
            if (vneFrac > 1.05)
            {
                double rev = DeterministicMath.Clamp(1.0 - (vneFrac - 1.05) * 6.0, -0.35, 1.0);
                aileron *= rev;
            }
        }

        LastElevatorDeflection = elevator;
        LastAileronDeflection = aileron;
        LastRudderDeflection = rudder;

        // Post-stall outer-wing / tailplane control washout (spec 0023 phase 4).
        // Factors equal 1.0 below stall or when washout == 0.0 (legacy bit-identical).
        double stallBlend = AeroModel.StallBlend(d, alpha);
        double elevatorAero = d.StallElevatorWashout > 0.0 && stallBlend > 0.0
            ? elevator * AeroModel.StallControlWashoutFactor(d.StallElevatorWashout, stallBlend)
            : elevator;
        double aileronRollAero = d.StallAileronWashout > 0.0 && stallBlend > 0.0
            ? aileron * AeroModel.StallControlWashoutFactor(d.StallAileronWashout, stallBlend)
            : aileron;

        // Propwash: the slipstream adds dynamic pressure over the wing, so lift and drag
        // use a higher effective q̄ at high power (spec 0012 step 5). Default factor 0
        // leaves qbarWing == qbar, so existing behaviour is unchanged.
        double qbarWing = d.PropwashLiftFactor > 0.0 && d.WingAreaM2 > 0.0
            ? qbar + d.PropwashLiftFactor * _lastThrust / d.WingAreaM2
            : qbar;
        Vec3 vhat = airspeed > MinSpeedForAero ? airVelocityBody / airspeed : Vec3.Zero;

        // Ground effect (spec 0012 remaining work 2): within about one span of the terrain
        // the induced drag falls and the lift-curve slope rises (the ground-effect C_L is the
        // wing's own C_L scaled by the φ-reduced induced-angle ratio). h is the height of
        // the wing (≈ the CoG; the data has no separate wing z offset) above the terrain
        // under the aircraft; b is the wing span. Default strength 0 leaves h/b = ∞, so the
        // coefficients are unchanged and the trajectory is byte-identical.
        double heightOverSpan = double.PositiveInfinity;
        if (d.GroundEffectStrength > 0.0 && d.WingSpanM > 0.0)
        {
            double wingHeight = DeterministicMath.Max(HeightAboveSurface(State.Position), 0.0);
            heightOverSpan = wingHeight / d.WingSpanM;
        }

        double cl = AeroModel.LiftCoefficient(d, alpha, elevatorAero, effectiveFlapPos, heightOverSpan, mach);
        double cd = AeroModel.DragCoefficient(
            d, alpha, elevatorAero, effectiveFlapPos, _gearPosition, c.Radiator, heightOverSpan, mach);
        double cy = d.CyRudderPerRad == 0.0 && d.CyR == 0.0 && d.CyP == 0.0
            ? AeroModel.SideCoefficient(d, beta)
            : AeroModel.SideCoefficient(d, beta, rudder, rhat, phat);
        if (d.FinOffsetDeg != 0.0)
        {
            cy -= d.CyBetaPerRad * (d.FinOffsetDeg * DeterministicMath.DegToRad);
        }

        double leftWingLift = 1.0;
        double rightWingLift = 1.0;
        double tailPitchScale = 1.0;
        double finYawScale = 1.0;
        if (!AirframeDamage.IsIntact)
        {
            leftWingLift = WingPanelLiftFactor(AirframePartId.WingInnerL, AirframePartId.WingOuterL);
            rightWingLift = WingPanelLiftFactor(AirframePartId.WingInnerR, AirframePartId.WingOuterR);
            double wingLiftScale = 0.5 * (leftWingLift + rightWingLift);
            cl *= wingLiftScale;
            cd += AirframeDamage.ParasiteDragIncrement();
            double tailL = AirframeDamage.SurfaceEffectiveness(AirframePartId.TailplaneL);
            double tailR = AirframeDamage.SurfaceEffectiveness(AirframePartId.TailplaneR);
            tailPitchScale = 0.15 + 0.85 * 0.5 * (tailL + tailR);
            finYawScale = 0.15 + 0.85 * AirframeDamage.SurfaceEffectiveness(AirframePartId.Fin);
            cy *= finYawScale;
        }

        double lift = qbarWing * d.WingAreaM2 * cl;
        double drag = qbarWing * d.WingAreaM2 * cd;
        double side = qbar * d.WingAreaM2 * cy;

        // Carried external stores add parasite drag (q̄·CdAttached·A, summed over the
        // external stations). 0 when no loadout, so the pre-S5 trajectory is unchanged.
        drag += qbar * _stores.AttachedDragArea;

        // Lift is perpendicular to the relative wind, in the body X–Z plane, toward "up" (−Z).
        Vec3 liftDirection = new Vec3(vhat.Z, 0.0, -vhat.X).NormalizedOrZero();

        // Power-limited propeller per engine: T = ηP/V, capped by static thrust.
        // Force and moment are summed at each engine's body position; a propeller
        // torque reaction is added when the engine declares a rotation.
        Vec3 forceBody = liftDirection * lift
            - vhat * drag
            + new Vec3(0.0, side, 0.0);
        Vec3 aeroForce = forceBody;
        Vec3 engineMomentBody = Vec3.Zero;
        Vec3 propAngularMomentum = Vec3.Zero;
        double thrust = 0.0;
        // Propwash-on-tail dynamic-pressure increment (spec 0012 remaining work 4),
        // accumulated over the engines whose slipstream reaches the tail. 0 when the
        // per-aircraft factor is 0 (the default), so the control moments are unchanged.
        double propwashTailQbar = 0.0;
        for (int i = 0; i < _engineModels.Length; i++)
        {
            IEngineModel engine = _engineModels[i];
            EngineDefinition config = _engineConfigs[i];
            double engineThrust = engine.ThrustN(airspeed, atm);
            Vec3 engineForce = config.ThrustAxisBody * engineThrust;
            forceBody += engineForce;
            thrust += engineThrust;
            Vec3 engineArm = _fuelMassModel is null ? config.PositionBody : config.PositionBody - center;
            engineMomentBody += Vec3.Cross(engineArm, engineForce);
            if (config.PositionBody == Vec3.Zero
                && (d.EngineSideCantDeg != 0.0 || d.EngineDownThrustDeg != 0.0))
            {
                double propArmX = d.FuselageLengthM > 0.0
                    ? d.FuselageLengthM * 0.28
                    : d.MeanChordM * 1.25;
                engineMomentBody += new Vec3(
                    0.0, -propArmX * engineForce.Z, propArmX * engineForce.Y);
            }

            // Propwash on the tail (spec 0012 remaining work 4): the slipstream raises the
            // dynamic pressure the elevator and rudder see. Momentum theory gives the
            // slipstream dynamic-pressure rise across the disc as Δq = T / A_disc (the
            // difference between the slipstream and freestream dynamic pressures). Only
            // engines whose slipstream reaches the tail count (on the centreline, i.e. the
            // lateral offset within one propeller radius); the per-aircraft factor scales it.
            double tailPropwashFactor = config.SlipstreamSwirlFactor > 0.0
                ? DeterministicMath.Max(d.PropwashTailFactor, 0.25)
                : d.PropwashTailFactor;
            if (tailPropwashFactor > 0.0 && config.PropellerDiameterM > 0.0
                && SlipstreamReachesTail(config))
            {
                double discArea = DeterministicMath.Pi
                    * config.PropellerDiameterM * config.PropellerDiameterM * 0.25;
                propwashTailQbar += tailPropwashFactor * engineThrust / discArea;
            }

            double rotationSign = config.RotationSign;
            double propRpm = engine.Rpm * config.PropellerGearRatio;
            if (rotationSign != 0.0 && engine.PowerWatts > 0.0)
            {
                double omegaProp = DeterministicMath.Max(propRpm, 1.0)
                    * DeterministicMath.TwoPi / 60.0;
                double torque = engine.PowerWatts / omegaProp;
                double torqueRollScale = DeterministicMath.Clamp(
                    1.0 - config.SlipstreamTorqueRecovery, 0.0, 1.0);
                double netRollTorque = torque * torqueRollScale;
                engineMomentBody += config.ThrustAxisBody * (-rotationSign * netRollTorque);
            }

            // Propeller angular momentum: a spinning prop resists axis changes, so a
            // pitch or yaw rate produces a gyroscopic precession moment (ω × L). Off
            // unless the engine declares a propeller inertia (spec 0012 step 2).
            if (rotationSign != 0.0 && config.PropellerInertiaKgM2 > 0.0 && propRpm > 1.0)
            {
                double omegaProp = propRpm * DeterministicMath.TwoPi / 60.0;
                propAngularMomentum += config.ThrustAxisBody
                    * (config.PropellerInertiaKgM2 * omegaProp * rotationSign);
            }

            // P-factor (spec 0023 phase 1): asymmetric blade AoA at non-zero α/β shifts
            // the thrust centre laterally/vertically proportional to T, R, rotation hand.
            if (config.PFactorStrength > 0.0 && rotationSign != 0.0
                && config.PropellerDiameterM > 0.0 && engineThrust > 0.0
                && airspeed > MinSpeedForAero)
            {
                double propRadius = 0.5 * config.PropellerDiameterM;
                double speedFactor = DeterministicMath.Clamp(airspeed / 10.0, 0.0, 1.0);
                double pMomentScale = config.PFactorStrength * rotationSign
                    * engineThrust * propRadius * speedFactor;
                engineMomentBody += new Vec3(
                    0.0,
                    pMomentScale * DeterministicMath.Sin(beta),
                    -pMomentScale * DeterministicMath.Sin(alpha));
            }

            // Helical slipstream swirl on the vertical fin (spec 0023 phase 1): swirl
            // angle scales with shaft torque vs slipstream dynamic pressure at the tail.
            if (config.SlipstreamSwirlFactor > 0.0 && rotationSign != 0.0
                && config.PropellerDiameterM > 0.0 && engine.PowerWatts > 0.0
                && SlipstreamReachesTail(config))
            {
                double propRadius = 0.5 * config.PropellerDiameterM;
                double discArea = DeterministicMath.Pi * propRadius * propRadius;
                double omegaPropSwirl = DeterministicMath.Max(propRpm, 1.0)
                    * DeterministicMath.TwoPi / 60.0;
                double shaftTorque = engine.PowerWatts / omegaPropSwirl;
                double thrustPositive = DeterministicMath.Max(engineThrust, 0.0);
                double qSlip = qbar + thrustPositive / discArea;
                double swirlAngle = -config.SlipstreamSwirlFactor * rotationSign
                    * shaftTorque / (2.0 * qSlip * discArea * propRadius);
                swirlAngle = DeterministicMath.Clamp(swirlAngle, -0.35, 0.35);
                double qFin = qbar + tailPropwashFactor * thrustPositive / discArea;
                forceBody += new Vec3(
                    0.0,
                    qFin * d.WingAreaM2 * (-d.CyBetaPerRad * swirlAngle),
                    0.0);
                engineMomentBody += new Vec3(
                    0.0,
                    0.0,
                    qFin * d.WingAreaM2 * d.WingSpanM * d.CnBetaPerRad * swirlAngle);
            }

            // A failed engine's propeller windmills (high drag); feathering reduces it.
            if (config.PropellerDiameterM > 0.0 && (engine.Seized || engine.Feathered))
            {
                double axialSpeed = airVelocityBody.Dot(config.ThrustAxisBody);
                if (DeterministicMath.Abs(axialSpeed) > 0.5)
                {
                    double discArea = DeterministicMath.Pi
                        * config.PropellerDiameterM * config.PropellerDiameterM * 0.25;
                    double coefficient = engine.Feathered
                        ? FeatherDragCoefficient
                        : WindmillDragCoefficient;
                    double propDrag = 0.5 * atm.DensityKgM3 * axialSpeed * axialSpeed
                        * discArea * coefficient;
                    Vec3 propForce = config.ThrustAxisBody
                        * (-DeterministicMath.Sign(axialSpeed) * propDrag);
                    forceBody += propForce;
                    engineMomentBody += Vec3.Cross(engineArm, propForce);
                }
            }
        }

        _lastThrust = thrust;
        Vec3 acceleration = environment is { } local ? local.Gravity + local.Coriolis
            : new Vec3(0.0, 0.0, -Isa.Gravity);
        double gravityMagnitude = environment?.GravityMagnitude ?? Isa.Gravity;
        forceBody += q.InverseRotate(acceleration) * State.MassKg;

        double cm = d.CmAlphaDot == 0.0 && d.CmFlapsPerUnit == 0.0 && d.CmGear == 0.0
            ? AeroModel.PitchMomentCoefficient(d, alpha, elevatorAero, qhat, mach)
            : AeroModel.PitchMomentCoefficient(
                d, alpha, elevatorAero, qhat, mach, alphaDotHat, effectiveFlapPos, _gearPosition);
        double rollCoef = d.ClBetaPerRad * beta + d.ClAileronPerRad * aileronRollAero
            + d.ClRudderPerRad * rudder + d.ClP * phat;
        double clR = d.ClR + d.ClRPerCl * cl;
        if (clR != 0.0)
        {
            rollCoef += clR * rhat;
        }
        if (d.WingWashInDiffDeg != 0.0)
        {
            rollCoef += 0.125 * d.ClAlphaPerRad
                * (d.WingWashInDiffDeg * DeterministicMath.DegToRad);
        }

        double yawCoef = d.CnBetaPerRad * beta * finYawScale + d.CnRudderPerRad * rudder
            + d.CnAileronPerRad * aileron + d.CnR * rhat * finYawScale;
        double cnP = d.CnP + d.CnPPerCl * cl;
        if (cnP != 0.0)
        {
            yawCoef += cnP * phat;
        }
        if (d.CnAlphaSpin != 0.0 && stallBlend > 0.0)
        {
            yawCoef += d.CnAlphaSpin * stallBlend * phat;
        }
        if (d.FinOffsetDeg != 0.0)
        {
            yawCoef += d.CnBetaPerRad * finYawScale * (d.FinOffsetDeg * DeterministicMath.DegToRad);
        }

        if (!AirframeDamage.IsIntact)
        {
            // Tailplane damage removes longitudinal static stability / pitch damping.
            cm *= tailPitchScale;
            // Flap asymmetry (one flap torn/jammed) rolls toward the un-flapped wing.
            double flapEffL = AirframeDamage.SurfaceEffectiveness(AirframePartId.FlapL);
            double flapEffR = AirframeDamage.SurfaceEffectiveness(AirframePartId.FlapR);
            rollCoef += (flapEffL - flapEffR) * _flapPosition * 0.025;
            // Fuselage/wing-root fuel fire smoke & minor structural shudder.
            double wingAsym = leftWingLift - rightWingLift;
            rollCoef += wingAsym * (0.28 * DeterministicMath.Max(0.25, DeterministicMath.Abs(cl)));
            yawCoef += (rightWingLift - leftWingLift) * 0.045;
        }

        // Pre-stall / post-stall buffet and smooth wing drop (spec 0012 step 6 goal 3 /
        // spec 0023 phase 4). Defaults (0) leave the pre-spec path byte-identical.
        double buffetIntensity = 0.0;
        if (d.BuffetStrength > 0.0)
        {
            double buffetBlend = d.BuffetOnsetMarginDeg > 0.0
                ? AeroModel.BuffetBlend(d, alpha)
                : stallBlend;
            if (buffetBlend > 0.0)
            {
                // Deterministic pseudo-random oscillation: a sum of incommensurate sinusoids
                // of the simulation time, bounded by BuffetStrength. No unseeded randomness,
                // no allocation; identical on every client for the same time history.
                double t = _simTime;
                double oscPitch = 0.6 * DeterministicMath.Sin(t * 37.0)
                    + 0.4 * DeterministicMath.Sin(t * 61.0 + 1.3);
                double oscRoll = 0.6 * DeterministicMath.Sin(t * 43.0 + 2.1)
                    + 0.4 * DeterministicMath.Sin(t * 71.0 + 0.7);
                cm += d.BuffetStrength * buffetBlend * oscPitch;
                rollCoef += d.BuffetStrength * buffetBlend * oscRoll;
                buffetIntensity = d.BuffetStrength * buffetBlend;
            }
        }

        if (d.WingDropStrength > 0.0 && stallBlend > 0.0)
        {
            double dropFactor = AeroModel.WingDropFactor(d, beta);
            rollCoef -= d.WingDropStrength * stallBlend * dropFactor;
        }

        double easMs = qbar > 0.0 ? DeterministicMath.Sqrt(2.0 * qbar / Isa.SeaLevelDensityKgM3) : 0.0;
        double flutterIntensity = StructuralEnvelopeEnabled
            ? EvaluateHighSpeedFlutter(d, easMs, mach, ref cm, ref rollCoef)
            : 0.0;
        if (flutterIntensity > buffetIntensity)
        {
            buffetIntensity = flutterIntensity;
        }

        // Pitch and yaw moments. The propwash increment (if any) adds dynamic pressure to
        // the elevator and rudder control terms only, not the stability derivatives.
        double pitchMoment = qbar * d.WingAreaM2 * d.MeanChordM * cm;
        double yawMoment = qbar * d.WingAreaM2 * d.WingSpanM * yawCoef;
        if (propwashTailQbar > 0.0)
        {
            pitchMoment += propwashTailQbar * d.WingAreaM2 * d.MeanChordM
                * d.CmElevatorPerRad * elevator;
            yawMoment += propwashTailQbar * d.WingAreaM2 * d.WingSpanM
                * d.CnRudderPerRad * rudder;
        }

        Vec3 momentBody = new(
            qbar * d.WingAreaM2 * d.WingSpanM * rollCoef,
            pitchMoment,
            yawMoment);
        if (_fuelMassModel is not null)
            momentBody -= Vec3.Cross(center, aeroForce);
        LastAeroRollMoment = momentBody.X;
        LastEngineRollMoment = engineMomentBody.X;
        momentBody += engineMomentBody;

        // Keep the stores' existing separate gravity-moment approximation.
        momentBody += _stores.AttachedGravityMomentBody(gravityMagnitude);
        if (_fuelMassModel is not null && _stores.AttachedMassKg > 0.0)
            momentBody -= Vec3.Cross(center, new Vec3(0.0, 0.0, _stores.AttachedMassKg * gravityMagnitude));

        double momentBeforeGear = momentBody.X;
        bool useSymmetricBrake = c.BrakeLeft == 0.0 && c.BrakeRight == 0.0;
        double brakeLeft = useSymmetricBrake ? c.Brake : DeterministicMath.Max(c.Brake, c.BrakeLeft);
        double brakeRight = useSymmetricBrake ? c.Brake : DeterministicMath.Max(c.Brake, c.BrakeRight);
        bool isTakeoffRoll = _hasBeenOnGround
            && !_hasLiftedOff
            && !AnyGearCollapsed
            && (_gearPosition > 0.95 || _hasFixedGear)
            && c.Throttle >= 0.50
            && (-q.Rotate(Vec3.UnitZ)).Z > 0.75
            && (-q.Rotate(Vec3.UnitX)).Z < 0.30;
        bool gearOnGround = ApplyGearForces(
            ref forceBody, ref momentBody, brakeLeft, brakeRight, rudder, q, omega, center, airspeed,
            c.Throttle, isTakeoffRoll);
        LastGearRollMoment = momentBody.X - momentBeforeGear;
        bool airframeOnGround = !Crashed && !isTakeoffRoll && ApplyAirframeContacts(
            ref forceBody, ref momentBody, q, omega, center, dt, gearOnGround);
        bool onGround = gearOnGround || airframeOnGround;
        if (onGround && !_wasOnGround)
        {
            double sink = -State.VelocityEnu.Z;
            if (sink > 0.0)
            {
                LastTouchdownSinkRateMs = sink;
            }
        }
        if (onGround)
        {
            _hasBeenOnGround = true;
        }
        else if (_hasBeenOnGround && !_hasLiftedOff && HeightAboveSurface(State.Position) >= 10.0)
        {
            _hasLiftedOff = true;
        }
        _wasOnGround = onGround;
        _wasOnGear = gearOnGround;

        if (!Crashed)
        {
            // Integrate the mass centre, but publish the fixed datum pose used by gear,
            // muzzle/station placement, sweeps, rendering and snapshots.
            // Newton's second law in the inertial (ENU) frame: dv/dt = R(q)·F_body / m.
            // ADR-0018: the former body-frame form `F/m − ω×v_body` rotated back with the
            // pre-step q added a spurious −R(q)(ω×v) acceleration (V·q ≈ 3 g at 100 m/s and
            // 0.3 rad/s), because the frame-rotation term that cancels it lives in q(t+dt).
            if (_fuelMassModel is not null)
                vBody += Vec3.Cross(omega, center);
            vBody += forceBody * (dt / State.MassKg);

            State.VelocityEnu = q.Rotate(vBody);
            State.Position += State.VelocityEnu * dt;

            // I·ω̇ = M − ω × (I·ω + L_prop).
            Vec3 angularMomentum = !useCustomInertia
                ? new Vec3(d.IxxKgM2 * omega.X, d.IyyKgM2 * omega.Y, d.IzzKgM2 * omega.Z)
                : massProperties.Inertia.Multiply(omega);
            angularMomentum += propAngularMomentum;
            Vec3 gyroscopic = Vec3.Cross(omega, angularMomentum);
            LastGyroRollMoment = -gyroscopic.X;
            omega += !useCustomInertia
                ? new Vec3(
                    (momentBody.X - gyroscopic.X) / d.IxxKgM2 * dt,
                    (momentBody.Y - gyroscopic.Y) / d.IyyKgM2 * dt,
                    (momentBody.Z - gyroscopic.Z) / d.IzzKgM2 * dt)
                : massProperties.Inertia.Solve(momentBody - gyroscopic) * dt;
            State.AngularVelocityBody = omega;
            State.Orientation = Quat.Integrate(q, omega, dt);
            if (_fuelMassModel is not null)
            {
                State.Position += q.Rotate(center) - State.Orientation.Rotate(center);
                State.VelocityEnu -= State.Orientation.Rotate(Vec3.Cross(omega, center));
            }
            double stepLoadG = State.MassKg > 0.0 ? lift / (State.MassKg * gravityMagnitude) : 0.0;
            if (StructuralEnvelopeEnabled)
            {
                StepStructuralLimits(d, dt, onGround, easMs, airspeed, mach, stepLoadG);
            }
            CheckObstacles(previousPosition, q, State.Orientation);
            CheckForestCanopy(onGround, dt);

            BurnFuel(dt);
            if (!Crashed)
            {
                PreventTunnel(previousPosition, q);
            }
        }
        else
        {
            LastGyroRollMoment = 0.0;
        }
        _lastStepPosition = State.Position;
        _lastStepOrientation = State.Orientation;
        _weapons.Step(c.Fire && !Crashed, State.Orientation, State.Position, State.VelocityEnu,
            _ground, dt, combatFrame, WindVelocityEnu, WeaponFireMask.All);
        _stores.Step(c.Release && !Crashed, c.Jettison && !Crashed, State.Orientation, State.Position,
            State.VelocityEnu, _ground, dt, combatFrame);

        // Weapon recoil: the fired projectiles carry momentum forward, so the airframe is
        // pushed back and, for an off-centre gun, yawed/rolled (spec 0012 step 4).
        RecoilImpulse recoil = _weapons.Recoil;
        if (!Crashed && (recoil.LinearBody.LengthSquared > 0.0 || recoil.AngularBody.LengthSquared > 0.0))
        {
            if (!useCustomInertia)
            {
                State.VelocityEnu += q.Rotate(recoil.LinearBody) / State.MassKg;
                State.AngularVelocityBody += new Vec3(
                    recoil.AngularBody.X / d.IxxKgM2,
                    recoil.AngularBody.Y / d.IyyKgM2,
                    recoil.AngularBody.Z / d.IzzKgM2);
            }
            else
            {
                massProperties = _fuelMassModel is not null
                    ? _fuelMassModel.At(State.FuelKg)
                    : new FuelMassProperties(
                        Vec3.Zero,
                        new InertiaTensor(new Vec3(d.IxxKgM2, d.IyyKgM2, d.IzzKgM2), Vec3.Zero));
                if (hasDetachedMass)
                {
                    massProperties = _airframeMassProperties.Combine(
                        State.MassKg + _appliedDetachedMassKg, massProperties, out _);
                }
                center = massProperties.CenterBody;
                Vec3 deltaOmega = massProperties.Inertia.Solve(
                    recoil.AngularBody - Vec3.Cross(center, recoil.LinearBody));
                State.AngularVelocityBody += deltaOmega;
                State.VelocityEnu += State.Orientation.Rotate(recoil.LinearBody / State.MassKg
                    - Vec3.Cross(deltaOmega, center));
            }
        }

        double loadFactor = State.MassKg > 0.0 ? lift / (State.MassKg * gravityMagnitude) : 0.0;
        Telemetry = new FlightTelemetry(
            alpha, beta, mach, loadFactor, thrust, qbar, airspeed, atm.DensityKgM3, onGround,
            buffetIntensity);
        _healthAfterLastStep = Health;
    }

    /// <summary>
    /// Sweeps the airframe's extremities (nose, tail, wingtips and gear contact
    /// points) from the previous to the current pose. The swept test cannot tunnel
    /// through a thin spire at 150 m/s; a hit stops the aircraft at the impact.
    /// </summary>
    private void CheckObstacles(Vec3 previousPosition, Quat previousOrientation,
        Quat orientation)
    {
        if (Crashed)
        {
            return;
        }

        int points = 4 + Definition.GearLegs.Length;
        Span<Vec3> airframe = stackalloc Vec3[points];
        double length = Definition.FuselageLengthM > 0.0
            ? Definition.FuselageLengthM
            : Definition.MeanChordM * 4.5;
        airframe[0] = new Vec3(length * 0.38, 0.0, -0.1);     // nose
        airframe[1] = new Vec3(-length * 0.62, 0.0, 0.1);     // tail
        airframe[2] = new Vec3(0.0, Definition.WingSpanM * 0.5, 0.0);
        airframe[3] = new Vec3(0.0, -Definition.WingSpanM * 0.5, 0.0);
        for (int i = 0; i < Definition.GearLegs.Length; i++)
        {
            airframe[4 + i] = Definition.GearLegs[i].ContactBody;
        }

        for (int i = 0; i < airframe.Length; i++)
        {
            Vec3 local = airframe[i];
            Vec3 from = previousPosition + previousOrientation.Rotate(local);
            Vec3 to = State.Position + orientation.Rotate(local);
            if (!_obstacles.SegmentHits(from, to, out double t))
            {
                continue;
            }

            MarkCrashed(from + (to - from) * t, CrashCause.Structure);
            return;
        }
    }

    private void CheckForestCanopy(bool onGround, double dt)
    {
        LastCanopyPenetrationMeters = 0.0;
        if (_forestCanopy is null || Crashed || onGround)
        {
            return;
        }

        double minSpeed = MinCanopyStrikeSpeedMs(Definition);
        double speedSq = State.VelocityEnu.LengthSquared;
        if (speedSq < minSpeed * minSpeed)
        {
            return;
        }

        double centerAgl = HeightAboveSurface(State.Position);
        if (centerAgl <= 0.0 || centerAgl > MaxCanopyCheckAglMeters)
        {
            return;
        }

        double halfSpan = Definition.WingSpanM * 0.5;
        double length = Definition.FuselageLengthM > 0.0
            ? Definition.FuselageLengthM
            : Definition.MeanChordM * 4.5;

        double centerCanopy = _forestCanopy.CanopyHeightAt(State.Position.X, State.Position.Y);
        double maxPenetration = centerCanopy > 0.0 && centerAgl < centerCanopy
            ? centerCanopy - centerAgl
            : 0.0;

        double leftPen = SampleCanopyPenetration(new Vec3(0.0, -halfSpan, 0.0));
        double rightPen = SampleCanopyPenetration(new Vec3(0.0, halfSpan, 0.0));
        double nosePen = SampleCanopyPenetration(new Vec3(length * 0.38, 0.0, 0.0));
        double tailPen = SampleCanopyPenetration(new Vec3(-length * 0.62, 0.0, 0.0));

        if (leftPen > maxPenetration) maxPenetration = leftPen;
        if (rightPen > maxPenetration) maxPenetration = rightPen;
        if (nosePen > maxPenetration) maxPenetration = nosePen;
        if (tailPen > maxPenetration) maxPenetration = tailPen;

        if (maxPenetration <= 0.0)
        {
            return;
        }

        LastCanopyPenetrationMeters = maxPenetration;

        if (maxPenetration > CanopySkimThresholdMeters)
        {
            MarkCrashed(State.Position, CrashCause.ForestCanopy);
            Damage.Update(Health, Definition.StructuralHealth, GroundContactDamage);
            return;
        }

        // Shallow upper-canopy clipping: progressive structural/airframe damage, drag, and wing snag.
        double speed = DeterministicMath.Sqrt(speedSq);
        double frac = DeterministicMath.Clamp(maxPenetration / CanopySkimThresholdMeters, 0.0, 1.0);
        double speedScale = DeterministicMath.Clamp(speed / 100.0, 0.3, 2.0);
        double damageAmount = Definition.StructuralHealth
            * CanopySkimHealthFractionPerSecond * frac * speedScale * dt;
        Health = DeterministicMath.Max(0.0, Health - damageAmount);
        Damage.Update(Health, Definition.StructuralHealth, GroundContactDamage);

        if (Health <= 0.0)
        {
            MarkCrashed(State.Position, CrashCause.ForestCanopy);
            return;
        }

        double dragDecel = CanopySkimDragDecelMs2 * frac * speedScale;
        double speedDrop = DeterministicMath.Min(speed, dragDecel * dt);
        if (speed > MinSpeedForAero)
        {
            State.VelocityEnu -= (State.VelocityEnu / speed) * speedDrop;
        }

        double wingAsymmetry = DeterministicMath.Clamp(
            (rightPen - leftPen) / CanopySkimThresholdMeters, -1.0, 1.0);
        Vec3 omega = State.AngularVelocityBody;
        State.AngularVelocityBody = new Vec3(
            omega.X + wingAsymmetry * CanopySkimRollImpulseRadPerSec2 * dt,
            omega.Y - CanopySkimPitchDownImpulseRadPerSec2 * frac * dt,
            omega.Z + wingAsymmetry * CanopySkimYawImpulseRadPerSec2 * dt);
    }

    private double SampleCanopyPenetration(Vec3 localBody)
    {
        Vec3 point = State.Position + State.Orientation.Rotate(localBody);
        double agl = HeightAboveSurface(point);
        if (agl <= 0.0)
        {
            return 0.0;
        }

        double canopy = _forestCanopy!.CanopyHeightAt(point.X, point.Y);
        return canopy > 0.0 && agl < canopy ? canopy - agl : 0.0;
    }

    private void MarkCrashed(Vec3 position, CrashCause cause)
    {
        if (!Crashed)
        {
            CrashCause = cause;
        }
        Crashed = true;
        Health = 0.0;
        // A fatal impact is a genuine crash, not a survivable scrape: all lost health blends
        // into the engine/fuel damage (fire) as before.
        _groundContactDamage = 0.0;
        State.Position = position;
        State.VelocityEnu = Vec3.Zero;
        State.AngularVelocityBody = Vec3.Zero;
    }

    private void BurnFuel(double dt)
    {
        double burn = 0.0;
        for (int i = 0; i < _engineModels.Length; i++)
        {
            burn += _engineModels[i].FuelBurnKgPerSecond;
        }

        burn += Damage.FuelLeakKgPerSecond;
        burn *= dt;
        if (burn <= 0.0 || (State.FuelKg <= 0.0 && _stores.DropTankFuelKg <= 0.0))
        {
            return;
        }

        // Drop tanks feed the engines first (spec 0011 S5 goal 3); the main tank covers
        // the remainder. The drop-tank fuel is part of the attached store mass.
        double fromStores = _stores.ConsumeFuel(burn);
        double fromMain = burn - fromStores;
        State.FuelKg = DeterministicMath.Clamp(State.FuelKg - fromMain, 0.0, Definition.FuelMassKg);
        State.MassKg = Definition.ZeroFuelMassKg + State.FuelKg + _stores.AttachedMassKg;
    }

    private Vec3 SampleGust(double dt)
    {
        double agl = HeightAboveSurface(State.Position);
        Vec3 relative = State.VelocityEnu - WindVelocityEnu;
        Vec3 axis = new Vec3(WindVelocityEnu.X, WindVelocityEnu.Y, 0.0).NormalizedOrZero();
        if (axis == Vec3.Zero)
            axis = new Vec3(relative.X, relative.Y, 0.0).NormalizedOrZero();
        if (axis == Vec3.Zero)
            axis = Vec3.UnitX;
        Vec3 gust = _turbulence.Step(relative.Length, agl, TurbulenceIntensity, dt);
        return axis * gust.X + Vec3.Cross(Vec3.UnitZ, axis) * gust.Y + Vec3.UnitZ * gust.Z;
    }

    private const double BumpStopTravelFraction = 0.25;

    // Ground-contact impact and gear overload constants (ADR-0017 §1, spec 0027 phases 2-3).
    private const double FatalNormalClosingSpeedMs = 8.5;
    private const double FatalWingtipClosingSpeedMs = 6.5;
    private const double FatalNoseDiveSin = 0.37460659341591203; // sin(22 deg)
    private const double FatalNoseDiveMinSpeedMs = 25.0;
    private const double FatalInvertedUprightDot = 0.25;
    private const double FatalInvertedMinSpeedMs = 15.0;
    private const double FatalWingtipCartwheelUprightDot = 0.50;
    private const double FatalWingtipCartwheelMinSpeedMs = 35.0;
    private const double CatastrophicGearSinkRateMs = 8.8;
    private const double CatastrophicGearUltimateFactor = 1.45;
    private const double FastTouchdownStallMultiplier = 1.52;
    private const double FastTouchdownReboundMultiplier = 0.68;

    /// <summary>
    /// Spring-damper gear contacts against the terrain heightfield. Each leg produces a
    /// normal force and a moment, plus rolling/lateral friction, tail-wheel steering,
    /// limit-load structural damage, and ultimate-load strut collapse (spec 0027 phase 3).
    /// </summary>
    private bool ApplyGearForces(
        ref Vec3 forceBody, ref Vec3 momentBody, double brakeLeft, double brakeRight, double rudder, Quat q, Vec3 omega,
        Vec3 center, double airspeed, double throttle, bool isTakeoffRoll)
    {
        LastGearVerticalRollMoment = 0.0;
        LastGearLateralRollMoment = 0.0;
        LastGearSteeringRollMoment = 0.0;
        for (int i = 0; i < _lastGearCompressionM.Length; i++)
        {
            _lastGearCompressionM[i] = 0.0;
            _lastGearNormalLoadN[i] = 0.0;
        }
        if (_gearPosition <= 0.95 && !_hasFixedGear)
        {
            for (int i = 0; i < _gearLegPeakLoadN.Length; i++)
            {
                _gearLegPeakLoadN[i] = 0.0;
            }
            return false;
        }

        Vec3 omegaWorld = q.Rotate(omega);
        Vec3 centerWorld = _fuelMassModel is null ? Vec3.Zero : q.Rotate(center);
        Vec3 bodyForward = q.Rotate(Vec3.UnitX);
        double groundSpeedSq = State.VelocityEnu.LengthSquared;
        bool isMoving = groundSpeedSq >= 0.25;
        double effectiveStallSpeed = _contactModel.ReferenceCleanStallSpeedMs
            + (_contactModel.ReferenceFlappedStallSpeedMs - _contactModel.ReferenceCleanStallSpeedMs) * _flapPosition;
        bool fastTouchdownBounce = !isTakeoffRoll
            && throttle < 0.50
            && airspeed > FastTouchdownStallMultiplier * effectiveStallSpeed
            && LastTouchdownSinkRateMs >= 1.85
            && LastTouchdownSinkRateMs <= 3.6;
        bool anyContact = false;

        for (int legIndex = 0; legIndex < Definition.GearLegs.Length; legIndex++)
        {
            if (_gearLegCollapsed[legIndex])
            {
                _gearLegPeakLoadN[legIndex] = 0.0;
                continue;
            }

            GearLeg leg = Definition.GearLegs[legIndex];
            if (leg.Retractable && _gearPosition <= 0.95)
            {
                _gearLegPeakLoadN[legIndex] = 0.0;
                continue;
            }
            Vec3 rWorld = q.Rotate(leg.ContactBody);
            Vec3 point = State.Position + rWorld;
            double penetration;
            Vec3 up;
            bool isTerrainStep = false;
            if (_ground is ICurvedGroundSurface curved)
            {
                GroundContact contact = curved.ContactAt(point);
                penetration = contact.DepthAt(point);
                if (penetration <= 0.0)
                {
                    _gearLegPeakLoadN[legIndex] = 0.0;
                    continue;
                }
                up = contact.Normal;
                Vec3 prevPoint = _lastStepPosition + _lastStepOrientation.Rotate(leg.ContactBody);
                GroundContact prevContact = curved.ContactAt(prevPoint);
                double sweep = (point - prevPoint).Length;
                double surfaceStepUp = (contact.Point - prevContact.Point).Z;
                isTerrainStep = surfaceStepUp > sweep * 0.45 + 0.15
                    || (up.Z < 0.90 && (-q.Rotate(Vec3.UnitZ)).Z > 0.85 && State.VelocityEnu.Z > -3.5);
                if (isTerrainStep)
                {
                    up = Vec3.UnitZ;
                }
            }
            else
            {
                double ground = _ground.HeightAt(point.X, point.Y);
                double depth = ground - point.Z;
                if (depth <= 0.0)
                {
                    _gearLegPeakLoadN[legIndex] = 0.0;
                    continue;
                }
                up = GearSurfaceNormal(point);
                penetration = depth * up.Z;
                isTerrainStep = IsVerticalTerrainStep(leg.ContactBody, point, ground);
                if (isTerrainStep && !isTakeoffRoll)
                {
                    up = Vec3.UnitZ;
                }
            }
            double travel = leg.MaxCompressionMeters;
            double stopStroke = BumpStopTravelFraction * travel;
            bool clampStepImpulse = isTerrainStep && !isTakeoffRoll && (-q.Rotate(Vec3.UnitZ)).Z > 0.85;
            double stepPen = clampStepImpulse
                ? DeterministicMath.Min(penetration, 0.55 * travel)
                : penetration;
            double stopCompression = clampStepImpulse
                ? 0.0
                : DeterministicMath.Max(0.0, stepPen - (travel - stopStroke));
            double ramp = DeterministicMath.Min(stopCompression, stopStroke);
            // Quadratic bump rubber, continued at its terminal tangent for numerical overtravel.
            double bump = clampStepImpulse
                ? 0.0
                : 4.0 * ramp * ramp / stopStroke + 8.0 * (stopCompression - ramp);
            double compressionRate = clampStepImpulse
                ? -(State.VelocityEnu + Vec3.Cross(omegaWorld, rWorld)).Z
                : -(State.VelocityEnu + Vec3.Cross(omegaWorld, rWorld)).Dot(up);
            double engagement = DeterministicMath.Min(stepPen / (0.1 * travel), 1.0);
            // Jounce rubber dissipates additional energy as it compresses; rebound multiplier
            // restricts oleo extension rate during unloading (spec 0023 phase 5). During a
            // too-fast flat touchdown (>1.52 Vs), elastic tyre rebound reduces check-valve
            // suppression so the aircraft bounces realistically instead of sticking.
            double reboundMult = fastTouchdownBounce
                ? DeterministicMath.Min(leg.ReboundDampingMultiplier, FastTouchdownReboundMultiplier)
                : leg.ReboundDampingMultiplier;
            double jounceDamping = compressionRate > 0.0
                ? 1.0 + ramp / stopStroke
                : reboundMult;
            double normalLoad = leg.SpringNPerMeter * (stepPen + bump)
                + engagement * jounceDamping * leg.DampingNsPerMeter * compressionRate;
            if (normalLoad <= 0.0)
            {
                continue;
            }

            // Friction acts at the compressed contact, not at the buried reference point.
            rWorld += up * penetration;
            Vec3 momentArm = _fuelMassModel is null ? rWorld : rWorld - centerWorld;
            Vec3 velocityPoint = State.VelocityEnu + Vec3.Cross(omegaWorld, rWorld);
            Vec3 normal = up * normalLoad;

            Vec3 forward = (bodyForward - up * bodyForward.Dot(up)).NormalizedOrZero();
            if (forward.LengthSquared < 0.5)
            {
                forward = Vec3.Cross(up, q.Rotate(Vec3.UnitY)).NormalizedOrZero();
            }

            Vec3 right = Vec3.Cross(forward, up);
            // Aft and forward wheels steer opposite ways for the same yaw command.
            double steer = leg.Steerable
                ? DeterministicMath.Sign(leg.ContactBody.X) * rudder * 0.6
                : 0.0;
            double sinSteer = DeterministicMath.Sin(steer);
            double cosSteer = DeterministicMath.Cos(steer);
            Vec3 wheelForward = forward * cosSteer + right * sinSteer;
            Vec3 wheelRight = right * cosSteer - forward * sinSteer;
            double vForward = velocityPoint.Dot(wheelForward);
            double vLateral = velocityPoint.Dot(wheelRight);
            double longitudinal = DeterministicMath.Clamp(-vForward * 1.5, -1.0, 1.0);
            // Linear cornering stiffness in tan(slip angle), saturated near 7 degrees.
            // Regularisation at zero speed gives a continuous, passive force.
            double slipSpeed = DeterministicMath.Max(1.0 / 3.0,
                0.12 * DeterministicMath.Abs(vForward));
            double cornering = DeterministicMath.Clamp(-vLateral / slipSpeed, -1.0, 1.0);
            double legBrake = brakeLeft == brakeRight
                ? brakeLeft
                : leg.ContactBody.Y < 0.0
                    ? brakeLeft
                    : leg.ContactBody.Y > 0.0
                        ? brakeRight
                        : 0.5 * (brakeLeft + brakeRight);
            double braking = leg.Braked ? longitudinal * legBrake : 0.0;
            // Rolling resistance is not a brake demand on the friction ellipse.
            double demandSquared = braking * braking + cornering * cornering;
            double scale = demandSquared > 1.0 ? 1.0 / DeterministicMath.Sqrt(demandSquared) : 1.0;
            double dragForce = (longitudinal * leg.RollingFriction + braking * 0.60 * scale)
                * normalLoad;
            double sideForce = cornering * leg.LateralFriction * normalLoad * scale;

            // Strut overload, hard-landing damage, ultimate collapse, and catastrophic gear slam.
            if (isMoving && !isTerrainStep && !isTakeoffRoll)
            {
                GearLegLimits lim = _contactModel.GearLimits[legIndex];
                double noseDiveSin = -bodyForward.Dot(up);
                double cgSinkMs = -State.VelocityEnu.Dot(up);
                double verticalSinkMs = -State.VelocityEnu.Z;
                double wheelVertRate = -(State.VelocityEnu + Vec3.Cross(omegaWorld, rWorld)).Z;
                double effectiveRateForLoad = up.Z > 0.94
                    ? DeterministicMath.Max(0.0, wheelVertRate)
                    : DeterministicMath.Max(0.0, compressionRate);
                double effectiveCgSink = up.Z > 0.94 ? verticalSinkMs : cgSinkMs;
                double horizSpeedSq = groundSpeedSq - cgSinkMs * cgSinkMs;
                bool diveWithGearDown = noseDiveSin > FatalNoseDiveSin
                    && effectiveCgSink > 4.0
                    && groundSpeedSq > FatalNoseDiveMinSpeedMs * FatalNoseDiveMinSpeedMs;
                // Evaluate structural strut load using oleo compression without the numerical
                // bump-stop jounce multiplier spike so single-wheel elastic overtravel does not
                // falsely trip ultimate failure below the 6 m/s slam regime, and exclude runway
                // grade tangential projection along gravity-up on gentle slopes.
                double strutLoadN = leg.SpringNPerMeter * (penetration + 0.25 * bump)
                    + engagement * leg.DampingNsPerMeter * effectiveRateForLoad;
                double strutSideLoadN = DeterministicMath.Abs(cornering) * leg.LateralFriction * strutLoadN * scale;
                // Stationary / low-speed tail-drop settling (e.g. CreateOnGround spawn) must not
                // collapse a tailwheel.
                bool isLowSpeedTailSettle = !leg.Braked && horizSpeedSq < 64.0 && effectiveCgSink < 4.0;
                bool catastrophicSlam = diveWithGearDown
                    || (leg.Braked && (strutLoadN >= lim.UltimateLoadN * CatastrophicGearUltimateFactor
                        || (effectiveRateForLoad >= CatastrophicGearSinkRateMs && penetration > 0.04 * travel)))
                    || (effectiveCgSink >= CatastrophicGearSinkRateMs && penetration > 0.04 * travel);
                if (catastrophicSlam)
                {
                    CollapseGearLeg(legIndex);
                    MarkCrashed(State.Position, diveWithGearDown ? CrashCause.Terrain : CrashCause.GearCollapse);
                    Damage.Update(Health, Definition.StructuralHealth, GroundContactDamage);
                    return true;
                }

                if (!isLowSpeedTailSettle)
                {
                    bool overVle = groundSpeedSq > lim.MaxLandingSpeedMs * lim.MaxLandingSpeedMs
                        && strutLoadN > lim.StaticShareN * 0.5;
                    bool overSideUlt = (strutSideLoadN >= lim.SideUltimateLoadN && DeterministicMath.Abs(vLateral) > 8.0)
                        || (DeterministicMath.Abs(vLateral) > 16.0 && strutLoadN > lim.LimitLoadN * 0.75);
                    bool overVertUlt = leg.Braked
                        ? ((strutLoadN >= lim.UltimateLoadN && (effectiveRateForLoad >= 4.8 || effectiveCgSink >= 4.8))
                            || strutLoadN >= lim.UltimateLoadN * 1.25
                            || (penetration > 1.35 * travel && effectiveRateForLoad >= 5.5))
                        : (strutLoadN >= lim.UltimateLoadN && effectiveCgSink >= 5.5);
                    if (overVertUlt || overSideUlt || overVle)
                    {
                        CollapseGearLeg(legIndex);
                        double collapseLoss = Definition.StructuralHealth * (leg.Braked ? 0.14 : 0.08);
                        Health = DeterministicMath.Max(0.0, Health - collapseLoss);
                        _groundContactDamage += collapseLoss;
                        Damage.Update(Health, Definition.StructuralHealth, GroundContactDamage);
                        if (Health <= 0.0)
                        {
                            MarkCrashed(State.Position, CrashCause.GearCollapse);
                            return true;
                        }
                        continue;
                    }

                    bool exceedsSafeTouchSink = effectiveRateForLoad >= 3.3
                        || effectiveCgSink >= 3.3;
                    if (exceedsSafeTouchSink && strutLoadN > lim.LimitLoadN && strutLoadN > _gearLegPeakLoadN[legIndex])
                    {
                        double prevExcess = DeterministicMath.Max(0.0, _gearLegPeakLoadN[legIndex] - lim.LimitLoadN);
                        double newExcess = strutLoadN - lim.LimitLoadN;
                        double span = DeterministicMath.Max(1.0, lim.UltimateLoadN - lim.LimitLoadN);
                        double deltaFraction = DeterministicMath.Clamp((newExcess - prevExcess) / span, 0.0, 1.0);
                        double limitLoss = Definition.StructuralHealth * 0.18 * deltaFraction;
                        Health = DeterministicMath.Max(0.0, Health - limitLoss);
                        _groundContactDamage += limitLoss;
                        _gearLegPeakLoadN[legIndex] = strutLoadN;
                        Damage.Update(Health, Definition.StructuralHealth, GroundContactDamage);
                        if (Health <= 0.0)
                        {
                            MarkCrashed(State.Position, CrashCause.GearCollapse);
                            return true;
                        }
                    }
                }
            }

            _lastGearCompressionM[legIndex] = penetration;
            _lastGearNormalLoadN[legIndex] = normalLoad;
            LastGearVerticalRollMoment += q.InverseRotate(
                Vec3.Cross(momentArm, normal)).X;

            Vec3 tyre = wheelForward * dragForce + wheelRight * sideForce;
            Vec3 lateral = right * sideForce;
            LastGearLateralRollMoment += q.InverseRotate(
                Vec3.Cross(momentArm, lateral)).X;
            if (steer != 0.0)
            {
                LastGearSteeringRollMoment += q.InverseRotate(
                    Vec3.Cross(momentArm, tyre - forward * dragForce - lateral)).X;
            }

            Vec3 force = normal + tyre;
            forceBody += q.InverseRotate(force);
            momentBody += q.InverseRotate(Vec3.Cross(momentArm, force));
            anyContact = true;
        }

        return anyContact;
    }

    /// <summary>
    /// Evaluates airframe structure contacts (belly keel, aft keel, nose, wingtips and
    /// propeller blade tips) against the terrain when CoG AGL is below the aircraft's
    /// bounding radius. Zero allocations in <see cref="Step"/> (spec 0027 phase 2).
    /// </summary>
    private bool ApplyAirframeContacts(
        ref Vec3 forceBody, ref Vec3 momentBody, Quat q, Vec3 omega, Vec3 center, double dt, bool gearOnGround)
    {
        if (Crashed)
        {
            return false;
        }

        double cgAgl = HeightAboveSurface(State.Position);
        if (cgAgl >= _contactModel.BoundingRadiusMeters)
        {
            return false;
        }

        double cgGroundHeight = _ground is ICurvedGroundSurface curvedSurface
            ? curvedSurface.ContactAt(State.Position).Point.Z
            : _ground.HeightAt(State.Position.X, State.Position.Y);

        Vec3 omegaWorld = q.Rotate(omega);
        Vec3 centerWorld = _fuelMassModel is null ? Vec3.Zero : q.Rotate(center);
        Vec3 bodyForward = q.Rotate(Vec3.UnitX);
        Vec3 bodyUp = -q.Rotate(Vec3.UnitZ);
        double speedSq = State.VelocityEnu.LengthSquared;
        double speed = speedSq > 1e-12 ? DeterministicMath.Sqrt(speedSq) : 0.0;
        bool isMoving = speed >= 0.5;
        bool anySupportContact = false;

        AirframeContactPoint[] points = _contactModel.Points;
        for (int i = 0; i < points.Length; i++)
        {
            AirframeContactPoint pt = points[i];
            Vec3 rWorld = q.Rotate(pt.PositionBody);
            Vec3 point = State.Position + rWorld;
            double penetration;
            Vec3 up;
            if (_ground is ICurvedGroundSurface curved)
            {
                GroundContact contact = curved.ContactAt(point);
                penetration = contact.DepthAt(point);
                if (penetration <= 0.0)
                {
                    continue;
                }
                Vec3 prevPoint = _lastStepPosition + _lastStepOrientation.Rotate(pt.PositionBody);
                GroundContact prevContact = curved.ContactAt(prevPoint);
                double sweep = (point - prevPoint).Length;
                if ((gearOnGround || _gearPosition > 0.95 || _hasFixedGear)
                    && bodyUp.Z > 0.85
                    && DeterministicMath.Abs(State.VelocityEnu.Z) < 2.5
                    && ((contact.Point - prevContact.Point).Z > sweep * 0.45 + 0.15
                        || (contact.Point.Z - cgGroundHeight) > 0.65))
                {
                    continue;
                }
                up = contact.Normal;
            }
            else
            {
                double ground = _ground.HeightAt(point.X, point.Y);
                double depth = ground - point.Z;
                if (depth <= 0.0)
                {
                    continue;
                }
                if (IsVerticalTerrainStep(pt.PositionBody, point, ground)
                    || ((gearOnGround || (_gearPosition > 0.95 || _hasFixedGear))
                        && bodyUp.Z > 0.85
                        && DeterministicMath.Abs(State.VelocityEnu.Z) < 2.0
                        && (ground - cgGroundHeight) > 0.8))
                {
                    continue;
                }
                up = GearSurfaceNormal(point);
                penetration = depth * up.Z;
            }

            Vec3 velocityPoint = State.VelocityEnu + Vec3.Cross(omegaWorld, rWorld);
            double closingSpeedNormal = -velocityPoint.Dot(up);
            double uprightDot = bodyUp.Dot(up);
            double noseDiveSin = -bodyForward.Dot(up);
            bool isWingtip = pt.Kind == AirframeContactKind.WingtipLeft
                || pt.Kind == AirframeContactKind.WingtipRight;

            // Blade tips are not airframe structure: a fast blade-tip contact is a prop strike
            // (handled below), never a fatal impact. Their tip speed includes the pitch rate times
            // the ~3.5 m arm, so on a collapsed gear the nose-down rotation alone exceeded the
            // fatal closing speed and turned a survivable collapse into a burning wreck.
            if (isMoving && pt.Kind != AirframeContactKind.Propeller)
            {
                bool fatalImpact = closingSpeedNormal >= FatalNormalClosingSpeedMs
                    || (noseDiveSin > FatalNoseDiveSin && speed > FatalNoseDiveMinSpeedMs)
                    || (uprightDot < FatalInvertedUprightDot && speed > FatalInvertedMinSpeedMs)
                    || (isWingtip && (closingSpeedNormal >= FatalWingtipClosingSpeedMs
                        || (uprightDot < FatalWingtipCartwheelUprightDot && speed > FatalWingtipCartwheelMinSpeedMs)));
                if (fatalImpact)
                {
                    MarkCrashed(State.Position, CrashCause.Terrain);
                    Damage.Update(Health, Definition.StructuralHealth, GroundContactDamage);
                    return true;
                }
            }

            if (pt.Kind == AirframeContactKind.Propeller)
            {
                bool intactGearUpright = !AnyGearCollapsed
                    && (_gearPosition > 0.95 || _hasFixedGear)
                    && bodyUp.Z > 0.90
                    && bodyForward.Z > -0.10;
                if (intactGearUpright)
                {
                    continue;
                }
                int engIdx = pt.EngineIndex;
                if ((uint)engIdx < (uint)_engineModels.Length
                    && !_propStruck[engIdx]
                    && (isMoving || _engineModels[engIdx].Rpm > 50.0))
                {
                    _propStruck[engIdx] = true;
                    _engineFailed[engIdx] = true;
                    _engineModels[engIdx].Seized = true;
                    PropellerStruck = true;

                    double dragSpeedDrop = DeterministicMath.Min(1.2, speed * 0.08);
                    if (dragSpeedDrop > 0.0)
                    {
                        forceBody += new Vec3(-State.MassKg * dragSpeedDrop / dt, 0.0, 0.0);
                    }
                    double pitchKickRadS = _engineModels.Length > 1 ? -0.05 : -0.10;
                    momentBody += new Vec3(0.0, Definition.IyyKgM2 * pitchKickRadS / dt, 0.0);

                    double propDamage = Definition.StructuralHealth
                        * (0.08 / DeterministicMath.Max(1, _engineModels.Length));
                    Health = DeterministicMath.Max(0.0, Health - propDamage);
                    _groundContactDamage += propDamage;
                    Damage.Update(Health, Definition.StructuralHealth, GroundContactDamage);
                    if (Health <= 0.0)
                    {
                        MarkCrashed(State.Position, CrashCause.Terrain);
                        return true;
                    }
                }
                continue;
            }

            double engagement = DeterministicMath.Min(penetration / 0.02, 1.0);
            double normalLoad = pt.SpringNPerMeter * penetration
                + engagement * pt.DampingNsPerMeter * closingSpeedNormal;
            if (normalLoad <= 0.0)
            {
                continue;
            }

            anySupportContact = true;
            if (isWingtip)
            {
                WingtipStruck = true;
            }

            Vec3 rContact = rWorld + up * penetration;
            Vec3 momentArm = _fuelMassModel is null ? rContact : rContact - centerWorld;
            Vec3 vTang = velocityPoint - up * velocityPoint.Dot(up);
            double vTangSpeed = vTang.Length;
            double frictionScale = DeterministicMath.Min(vTangSpeed / 0.5, 1.0);
            Vec3 frictionForce = vTangSpeed > 1e-6
                ? vTang * (-pt.SkidFriction * normalLoad * frictionScale / vTangSpeed)
                : Vec3.Zero;

            Vec3 totalForce = up * normalLoad + frictionForce;
            forceBody += q.InverseRotate(totalForce);
            momentBody += q.InverseRotate(Vec3.Cross(momentArm, totalForce));

            if (isMoving)
            {
                double skidEnergy = pt.SkidFriction * normalLoad * vTangSpeed * dt;
                double massRef = DeterministicMath.Max(100.0, State.MassKg) * 1012.5;
                double damageMult = isWingtip ? 0.55 : 0.30;
                double healthLoss = Definition.StructuralHealth * damageMult * (skidEnergy / massRef);
                if (isWingtip && vTangSpeed > 5.0)
                {
                    healthLoss += Definition.StructuralHealth * 0.10 * dt;
                }
                if (closingSpeedNormal > 2.5)
                {
                    healthLoss += Definition.StructuralHealth * 0.04 * (closingSpeedNormal - 2.5) * (dt / 0.04);
                }

                if (healthLoss > 0.0)
                {
                    Health = DeterministicMath.Max(0.0, Health - healthLoss);
                    _groundContactDamage += healthLoss;
                    Damage.Update(Health, Definition.StructuralHealth, GroundContactDamage);
                    if (Health <= 0.0)
                    {
                        MarkCrashed(State.Position, CrashCause.Terrain);
                        return true;
                    }
                }
            }
        }

        return anySupportContact;
    }

    private void CollapseGearLeg(int legIndex)
    {
        _gearLegCollapsed[legIndex] = true;
        _gearLegPeakLoadN[legIndex] = 0.0;
        _lastGearCompressionM[legIndex] = 0.0;
        _lastGearNormalLoadN[legIndex] = 0.0;
        AnyGearCollapsed = true;
    }

    private bool IsVerticalTerrainStep(Vec3 localBody, Vec3 currentWorldPoint, double currentGroundHeight)
    {
        Vec3 prevPoint = _lastStepPosition + _lastStepOrientation.Rotate(localBody);
        double sweep = (currentWorldPoint - prevPoint).Length;
        double prevGround = _ground.HeightAt(prevPoint.X, prevPoint.Y);
        return (currentGroundHeight - prevGround) > sweep * 1.5 + 0.25;
    }

    private Vec3 GearSurfaceNormal(Vec3 point)
    {
        const double halfSample = 0.5;
        double eastRise = _ground.HeightAt(point.X + halfSample, point.Y)
            - _ground.HeightAt(point.X - halfSample, point.Y);
        double northRise = _ground.HeightAt(point.X, point.Y + halfSample)
            - _ground.HeightAt(point.X, point.Y - halfSample);
        return new Vec3(-eastRise, -northRise, 2.0 * halfSample).NormalizedOrZero();
    }

    /// <summary>
    /// True when an engine's slipstream washes the tail: the engine is on the centreline,
    /// i.e. its lateral body offset is within one propeller radius of the centreline. A
    /// wing-mounted engine far out on the wing largely misses the tail and is excluded
    /// (spec 0012 remaining work 4). The synthesized single engine sits at y = 0.
    /// </summary>
    private void ResetAlphaDotState()
    {
        _prevAlphaRad = 0.0;
        _alphaDotFiltered = 0.0;
        _hasPrevAlpha = false;
    }

    private double WingPanelLiftFactor(AirframePartId inner, AirframePartId outer)
    {
        if (AirframeDamage.IsDetached(inner))
        {
            return 0.0;
        }
        return 0.60 * AirframeDamage.SurfaceEffectiveness(inner)
            + 0.40 * AirframeDamage.SurfaceEffectiveness(outer);
    }

    private double EvaluateHighSpeedFlutter(
        AircraftDefinition d, double easMs, double mach, ref double cm, ref double rollCoef)
    {
        if (d.VneIasMs <= 0.0)
        {
            return 0.0;
        }

        double vneRatio = easMs / d.VneIasMs;
        double machRatio = d.CriticalMachLimit > 0.0 ? mach / d.CriticalMachLimit : 0.0;
        double stress = DeterministicMath.Max(vneRatio, machRatio);
        if (stress <= 1.00)
        {
            return 0.0;
        }

        double excess = DeterministicMath.Clamp(stress - 1.00, 0.0, 0.35);
        double intensity = DeterministicMath.Clamp(excess * 3.5, 0.05, 0.85);
        double t = _simTime;
        double oscPitch = 0.65 * DeterministicMath.Sin(t * 53.0)
            + 0.35 * DeterministicMath.Sin(t * 89.0 + 0.9);
        double oscRoll = 0.65 * DeterministicMath.Sin(t * 67.0 + 1.7)
            + 0.35 * DeterministicMath.Sin(t * 101.0 + 2.3);
        cm += intensity * 0.14 * oscPitch;
        rollCoef += intensity * 0.09 * oscRoll;
        if (machRatio > 1.00)
        {
            // Severe compressibility Mach tuck nose-down beyond critical Mach limit.
            cm -= DeterministicMath.Clamp((machRatio - 1.00) * 0.45, 0.0, 0.15);
        }
        return intensity;
    }

    private void StepStructuralLimits(
        AircraftDefinition d,
        double dt,
        bool onGround,
        double easMs,
        double airspeed,
        double mach,
        double loadG)
    {
        if (Crashed || airspeed < 20.0)
        {
            return;
        }

        // V_FE: Flap overspeed jams / tears extended flaps.
        if (AllowIrreversibleStructuralFailure && d.VfeFlapsMs > 0.0 && _flapPosition > 0.15)
        {
            double vfeRatio = easMs / d.VfeFlapsMs;
            if (vfeRatio > 1.12)
            {
                double rate = 0.65 * (vfeRatio - 1.10) * dt;
                AirframeDamage.DamagePart(AirframePartId.FlapL, rate * 1.05);
                AirframeDamage.DamagePart(AirframePartId.FlapR, rate);
            }
        }

        // V_LE: Gear overspeed in flight tears/collapses extended landing gear.
        if (AllowIrreversibleStructuralFailure && d.VleGearMs > 0.0
            && _hasRetractableGear && _gearPosition > 0.25 && !onGround)
        {
            double vleRatio = easMs / d.VleGearMs;
            if (vleRatio > 1.18)
            {
                double rate = 0.60 * (vleRatio - 1.15) * dt;
                AirframeDamage.DamagePart(AirframePartId.GearMainL, rate * 1.05);
                AirframeDamage.DamagePart(AirframePartId.GearMainR, rate);
                AirframeDamage.DamagePart(AirframePartId.GearTailOrNose, rate * 0.85);
                if (AirframeDamage.IsDetached(AirframePartId.GearMainL)
                    || AirframeDamage.IsDetached(AirframePartId.GearMainR))
                {
                    for (int i = 0; i < _gearLegCollapsed.Length; i++)
                    {
                        if (!_gearLegCollapsed[i])
                        {
                            CollapseGearLeg(i);
                        }
                    }
                }
            }
        }

        // V_NE / M_crit_limit: 3-stage overspeed flutter fatigue -> control tear -> wing/tail failure.
        if (d.VneIasMs > 0.0)
        {
            double vneRatio = easMs / d.VneIasMs;
            double machRatio = d.CriticalMachLimit > 0.0 ? mach / d.CriticalMachLimit : 0.0;
            double stress = DeterministicMath.Max(vneRatio, machRatio);
            if (stress > 1.00)
            {
                AirframeDamage.SetOverstress(stress - 1.00);
                AirframeDamage.AddFlutterFatigue((stress - 1.00) * dt * 0.45);
            }
            else
            {
                AirframeDamage.SetOverstress(0.0);
                AirframeDamage.DecayFlutterFatigue(dt * 0.25);
            }

            if (AllowIrreversibleStructuralFailure && !onGround)
            {
                if (stress > 1.08)
                {
                    double wear = 0.35 * (stress - 1.06) * dt;
                    AirframeDamage.DamagePart(AirframePartId.AileronL, wear * 1.05);
                    AirframeDamage.DamagePart(AirframePartId.AileronR, wear);
                    AirframeDamage.DamagePart(AirframePartId.ElevatorL, wear * 0.80);
                    AirframeDamage.DamagePart(AirframePartId.ElevatorR, wear * 0.80);
                }

                if (stress > 1.18 || AirframeDamage.FlutterFatigue >= 1.0)
                {
                    if (!AirframeDamage.IsDetached(AirframePartId.WingOuterL))
                    {
                        AirframeDamage.DetachPart(AirframePartId.WingOuterL);
                    }
                    else if (stress > 1.28)
                    {
                        AirframeDamage.DetachPart(AirframePartId.TailplaneL);
                    }
                }
            }
        }

        // Over-G structural overload, weakened linearly by inner-wing spar damage.
        if (!onGround && d.LimitLoadPositiveG > 0.0 && airspeed > 35.0)
        {
            double sparL = AirframeDamage.GetIntegrity(AirframePartId.WingInnerL);
            double sparR = AirframeDamage.GetIntegrity(AirframePartId.WingInnerR);
            double minSpar = DeterministicMath.Min(sparL, sparR);
            double sparScale = 0.45 + 1.05 * minSpar;
            double ultPos = d.LimitLoadPositiveG * sparScale;
            double ultNeg = d.LimitLoadNegativeG < 0.0
                ? d.LimitLoadNegativeG * sparScale
                : -100.0;

            bool overG = loadG > ultPos || loadG < ultNeg;
            if (overG)
            {
                _overGAccumSeconds += dt;
                bool immediateSnap = loadG > ultPos * 1.25 || loadG < ultNeg * 1.25;
                if (AllowIrreversibleStructuralFailure && (_overGAccumSeconds >= 0.10 || immediateSnap))
                {
                    bool snapLeft = sparL <= sparR;
                    bool innerSnap = minSpar < 0.75 || loadG > ultPos * 1.18 || loadG < ultNeg * 1.18;
                    AirframePartId failPart = innerSnap
                        ? (snapLeft ? AirframePartId.WingInnerL : AirframePartId.WingInnerR)
                        : (snapLeft ? AirframePartId.WingOuterL : AirframePartId.WingOuterR);
                    AirframeDamage.DetachPart(failPart);
                    _overGAccumSeconds = 0.0;
                }
            }
            else
            {
                _overGAccumSeconds = DeterministicMath.Max(0.0, _overGAccumSeconds - dt * 2.0);
            }
        }
    }

    private static bool SlipstreamReachesTail(EngineDefinition engine) =>
        DeterministicMath.Abs(engine.PositionBody.Y) <= 0.5 * engine.PropellerDiameterM;

    private static double MoveToward(double current, double target, double dt, double seconds)
    {
        if (seconds <= 0.0)
        {
            return target;
        }

        double step = dt / seconds;
        double delta = target - current;
        if (delta > step)
        {
            return current + step;
        }

        if (delta < -step)
        {
            return current - step;
        }

        return target;
    }

    /// <summary>
    /// Recover an unexpected terrain crossing. Continuous compression (including
    /// bottoming out on a hard landing) is left to the suspension.
    /// </summary>
    private void PreventTunnel(Vec3 previousPosition, Quat previousOrientation, bool externalPose = false)
    {
        if (_ground is ICurvedGroundSurface curved)
        {
            PreventCurvedTunnel(curved, previousPosition, previousOrientation, externalPose);
            return;
        }

        double correction = 0.0;
        if ((_gearPosition > 0.95 || _hasFixedGear) && State.Orientation.Rotate(Vec3.UnitZ).Z < 0.0)
        {
            for (int legIndex = 0; legIndex < Definition.GearLegs.Length; legIndex++)
            {
                if (_gearLegCollapsed[legIndex])
                {
                    continue;
                }
                GearLeg leg = Definition.GearLegs[legIndex];
                if (leg.Retractable && _gearPosition <= 0.95)
                {
                    continue;
                }
                Vec3 point = State.Position + State.Orientation.Rotate(leg.ContactBody);
                double depth = _ground.HeightAt(point.X, point.Y) - point.Z;
                // The stop is elastic: the nominal strut travel is not a rigid boundary.
                double hardTravel = (1.0 + BumpStopTravelFraction) * leg.MaxCompressionMeters;
                if (depth <= hardTravel)
                {
                    continue;
                }

                if (externalPose)
                {
                    correction = DeterministicMath.Max(correction, depth - hardTravel);
                    continue;
                }

                Vec3 previousPoint = previousPosition + previousOrientation.Rotate(leg.ContactBody);
                double sweep = (point - previousPoint).Length;
                double previousDepth = _ground.HeightAt(previousPoint.X, previousPoint.Y) - previousPoint.Z;
                if (depth > hardTravel + sweep && depth > previousDepth + sweep)
                {
                    // Use the compliance depth, not the slope between opposite sides of a cliff.
                    correction = DeterministicMath.Max(correction, depth - hardTravel);
                }
            }
        }

        double bodyDepth = _ground.HeightAt(State.Position.X, State.Position.Y) - State.Position.Z;
        if (bodyDepth > DeterministicMath.Max(0.0, previousPosition.Z - State.Position.Z))
        {
            if (!externalPose && -State.VelocityEnu.Z >= FatalNormalClosingSpeedMs
                && State.VelocityEnu.LengthSquared > FatalInvertedMinSpeedMs * FatalInvertedMinSpeedMs)
            {
                MarkCrashed(State.Position + Vec3.UnitZ * bodyDepth, CrashCause.Terrain);
                Damage.Update(Health, Definition.StructuralHealth, GroundContactDamage);
                return;
            }
            correction = DeterministicMath.Max(correction, bodyDepth);
            State.VelocityEnu = new Vec3(State.VelocityEnu.X, State.VelocityEnu.Y,
                DeterministicMath.Max(0.0, State.VelocityEnu.Z));
        }

        if (correction > 0.0)
        {
            LastTunnelCorrectionMeters += correction;
            State.Position += Vec3.UnitZ * correction;
        }
    }

    private double HeightAboveSurface(Vec3 point) => _ground is ICurvedGroundSurface curved
        ? -curved.ContactAt(point).DepthAt(point)
        : point.Z - _ground.HeightAt(point.X, point.Y);

    private void PreventCurvedTunnel(ICurvedGroundSurface ground, Vec3 previousPosition,
        Quat previousOrientation, bool externalPose)
    {
        GroundContact body = ground.ContactAt(State.Position);
        Vec3 normal = body.Normal;
        double correction = 0;
        if ((_gearPosition > 0.95 || _hasFixedGear) && State.Orientation.Rotate(Vec3.UnitZ).Dot(normal) < 0)
        {
            for (int legIndex = 0; legIndex < Definition.GearLegs.Length; legIndex++)
            {
                if (_gearLegCollapsed[legIndex])
                {
                    continue;
                }
                GearLeg leg = Definition.GearLegs[legIndex];
                if (leg.Retractable && _gearPosition <= 0.95)
                {
                    continue;
                }
                Vec3 point = State.Position + State.Orientation.Rotate(leg.ContactBody);
                GroundContact contact = ground.ContactAt(point);
                double depth = contact.DepthAt(point);
                double hardTravel = (1 + BumpStopTravelFraction) * leg.MaxCompressionMeters;
                if (depth <= hardTravel || depth - hardTravel <= correction)
                    continue;
                if (!externalPose)
                {
                    Vec3 previousPoint = previousPosition + previousOrientation.Rotate(leg.ContactBody);
                    double sweep = (point - previousPoint).Length;
                    if (depth <= hardTravel + sweep ||
                        depth <= ground.ContactAt(previousPoint).DepthAt(previousPoint) + sweep)
                        continue;
                }
                correction = depth - hardTravel;
                normal = contact.Normal;
            }
        }

        double bodyDepth = body.DepthAt(State.Position);
        if (bodyDepth > DeterministicMath.Max(0.0, (previousPosition - State.Position).Dot(body.Normal)))
        {
            double inwardSpeed = State.VelocityEnu.Dot(body.Normal);
            if (!externalPose && -inwardSpeed >= FatalNormalClosingSpeedMs
                && State.VelocityEnu.LengthSquared > FatalInvertedMinSpeedMs * FatalInvertedMinSpeedMs)
            {
                MarkCrashed(State.Position + body.Normal * bodyDepth, CrashCause.Terrain);
                Damage.Update(Health, Definition.StructuralHealth, GroundContactDamage);
                return;
            }
            if (bodyDepth > correction)
            {
                correction = bodyDepth;
                normal = body.Normal;
            }
            if (inwardSpeed < 0)
                State.VelocityEnu -= body.Normal * inwardSpeed;
        }

        if (correction > 0)
        {
            LastTunnelCorrectionMeters += correction;
            State.Position += normal * correction;
        }
    }
}
