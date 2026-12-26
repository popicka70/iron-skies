using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Combat;

/// <summary>Distinguishes explosive blasts from inert kinetic entries and fuel deflagrations (spec 0057).</summary>
public enum DetonationEventKind : byte
{
    Explosive = 0,
    KineticImpact = 1,
    FuelDeflagration = 2,
}

/// <summary>
/// One detonation or impact FX event, exposed so the game layer can render a blast (S5b / spec 0057).
/// Preallocated fixed rings are reused every step, so <see cref="StoreSystem.Step"/> never allocates.
/// </summary>
public readonly record struct DetonationEvent(
    Vec3 Position,
    double Radius,
    double ExplosiveKg,
    WarheadClass Warhead = WarheadClass.GeneralPurpose,
    ExplosiveFillerKind Filler = ExplosiveFillerKind.Tnt,
    ImpactMediumKind Medium = ImpactMediumKind.SoilGrass,
    double FuzeDelaySeconds = 0.0,
    Vec3 ImpactVelocity = default,
    bool IsBuriedOrInterior = false,
    double FuelMassKg = 0.0,
    DetonationEventKind EventKind = DetonationEventKind.Explosive);

/// <summary>
/// Non-allocating per-tick release record emitted when <see cref="StoreSystem.Step"/>
/// releases any store, including non-explosive <see cref="StoreKind.Cargo"/> and
/// <see cref="StoreKind.Paratroop"/> transport loads (Spec 0129).
/// </summary>
public readonly record struct StoreReleaseEvent(
    string StoreId,
    StoreKind Kind,
    Vec3 Position,
    Vec3 Velocity,
    int LoadoutOrdinal,
    double MassKg,
    bool IsJettison);

/// <summary>
/// Deterministic external-store simulation (spec 0011 S5 goals 3-4). It owns the stores
/// still attached to the aircraft (mass and drag added to the airframe, CoG moment from
/// each station's offset) and the stores already released (free projectiles: bombs fall
/// with drag, rockets accelerate during the motor burn then coast). A store that reaches
/// the ground detonates and damages every <see cref="DamageTarget"/> within its radius
/// with a linear falloff; a drop tank is inert (it never explodes). Structures are not
/// <see cref="DamageTarget"/>s yet, so they are not destructible (stated, S5b).
///
/// <para>Determinism: only <see cref="DeterministicMath"/> is used in
/// <see cref="Step"/> (no <c>System.Math</c> transcendentals, no <c>float</c>, no FMA);
/// the projectile pool and the event ring are preallocated, so a step allocates nothing.
/// In multiplayer the server owns this system; clients render its results.</para>
/// </summary>
public sealed partial class StoreSystem
{
    private const int MaxFallingStores = 96;
    private const int MaxEvents = 16;
    private const int MaxReleaseEvents = 32;

    /// <summary>Blast damage at the centre per kg of explosive (game parameter).</summary>
    public const double DamagePerKgExplosive = 12.0;

    /// <summary>Default release interval for <see cref="ReleaseMode.Train"/> (2 bombs/s).</summary>
    public const double DefaultTrainIntervalSeconds = 0.50;

    private sealed class Station
    {
        public required StoreDefinition Store { get; init; }
        public int Remaining;
        public double FuelRemainingKg;
        public Vec3 PositionBody;
        public bool Internal;
        public int OrdinalBase;
        public int ReleasedCount;
    }

    /// <summary>Fuel threshold (kg) above which a jettisoned drop tank triggers a fuel deflagration (spec 0057).</summary>
    public const double DropTankFireMinFuelKg = 5.0;

    private sealed class FallingStore
    {
        public bool Active;
        public StoreDefinition Store = null!;
        public Vec3 Position;
        public Vec3 Velocity;
        public double Age;
        public double BurnRemaining;
        public Vec3 ThrustDir;
        public double FuzeDelay;
        public bool Armed;
        public bool Inert;
        public int LoadoutOrdinal;
        public double FuelMassKg;
        public Vec3 ImpactVelocity;
        public ImpactMediumKind ImpactMedium;
        public bool IsBuriedOrInterior;
        public BombFuzeMode FuzeMode;
        public double EffectiveFuzeDelay;
        public bool IsSafeDud;
        public int SkipBounces;
        public bool SkipDelayActive;
        public double SkipDelayRemaining;
    }

    private readonly List<Station> _stations = new();
    private readonly FallingStore[] _pool = new FallingStore[MaxFallingStores];
    private readonly DetonationEvent[] _events = new DetonationEvent[MaxEvents];
    private readonly DetonationEvent[] _impactFxEvents = new DetonationEvent[MaxEvents];
    private readonly StoreReleaseEvent[] _releaseEvents = new StoreReleaseEvent[MaxReleaseEvents];
    private readonly List<DamageTarget> _targets = new();
    private ReleaseMode _mode;
    private double _releaseIntervalSeconds;
    private readonly double _podMassKg;
    private readonly double _podDragAreaM2;
    private int _eventCount;
    private int _impactFxCount;
    private int _releaseEventCount;
    private int _totalReleasedParatroops;
    private int _totalReleasedCargo;
    private bool _inJettison;
    private bool _lastRelease;
    private bool _lastJettison;
    private bool _lastFireRockets;
    private bool _trainActive;
    private double _trainCountdown;

    /// <summary>Number of stations still carrying at least one store.</summary>
    public int RemainingStations
    {
        get
        {
            int n = 0;
            for (int i = 0; i < _stations.Count; i++)
            {
                if (_stations[i].Remaining > 0)
                {
                    n++;
                }
            }

            return n;
        }
    }

    /// <summary>Total stores still attached (bombs + rockets + drop tanks).</summary>
    public int RemainingStores
    {
        get
        {
            int n = 0;
            for (int i = 0; i < _stations.Count; i++)
            {
                n += _stations[i].Remaining;
            }

            return n;
        }
    }

    /// <summary>True when at least one station still carries an unguided rocket (Spec 0132).</summary>
    public bool HasRemainingRockets
    {
        get
        {
            for (int i = 0; i < _stations.Count; i++)
            {
                if (_stations[i].Remaining > 0 && _stations[i].Store.IsRocket)
                {
                    return true;
                }
            }

            return false;
        }
    }

    /// <summary>Mass of everything still attached (kg): each store plus drop-tank fuel.</summary>
    public double AttachedMassKg
    {
        get
        {
            double mass = 0.0;
            for (int i = 0; i < _stations.Count; i++)
            {
                Station s = _stations[i];
                if (s.Remaining <= 0)
                {
                    continue;
                }

                mass += s.Remaining * s.Store.MassKg;
                if (s.Store.IsDropTank)
                {
                    mass += s.FuelRemainingKg;
                }
            }

            return mass + _podMassKg;
        }
    }

    /// <summary>
    /// Extra drag area while carried (m²): the sum of <c>CdAttached·referenceArea</c>
    /// over the external stations still loaded. Internal (bomb-bay) stations add no drag
    /// (the bay doors are not modelled, so an internal store is simply shielded from the
    /// airstream until released — stated, not hidden).
    /// </summary>
    public double AttachedDragArea
    {
        get
        {
            double area = 0.0;
            for (int i = 0; i < _stations.Count; i++)
            {
                Station s = _stations[i];
                if (s.Remaining > 0 && !s.Internal)
                {
                    area += s.Remaining * s.Store.CdAttached * s.Store.ReferenceAreaM2;
                }
            }

            return area + _podDragAreaM2;
        }
    }

    /// <summary>Fuel still held in the attached drop tanks (kg); 0 when none.</summary>
    public double DropTankFuelKg
    {
        get
        {
            double fuel = 0.0;
            for (int i = 0; i < _stations.Count; i++)
            {
                Station s = _stations[i];
                if (s.Remaining > 0 && s.Store.IsDropTank)
                {
                    fuel += s.FuelRemainingKg;
                }
            }

            return fuel;
        }
    }

    /// <summary>Detonations produced by the most recent <see cref="Step"/> (for the game).</summary>
    public int DetonationCount => _eventCount;

    public DetonationEvent DetonationAt(int index) => _events[index];

    /// <summary>Non-explosive impact FX events (kinetic entries, fuel deflagrations) from the most recent <see cref="Step"/>.</summary>
    public int ImpactFxCount => _impactFxCount;

    public DetonationEvent ImpactFxAt(int index) => _impactFxEvents[index];

    /// <summary>Store release events emitted during the most recent <see cref="Step"/> (0 B/tick).</summary>
    public int ReleaseEventCount => _releaseEventCount;

    public StoreReleaseEvent ReleaseEventAt(int index) => _releaseEvents[index];

    /// <summary>Cumulative count of <see cref="StoreKind.Paratroop"/> stores released since construction.</summary>
    public int TotalReleasedParatroops => _totalReleasedParatroops;

    /// <summary>Cumulative count of <see cref="StoreKind.Cargo"/> stores released since construction.</summary>
    public int TotalReleasedCargo => _totalReleasedCargo;

    /// <summary>True when at least one remaining station carries <see cref="StoreKind.Cargo"/>.</summary>
    public bool HasCargoStores
    {
        get
        {
            for (int i = 0; i < _stations.Count; i++)
            {
                if (_stations[i].Remaining > 0 && _stations[i].Store.IsCargo)
                {
                    return true;
                }
            }

            return false;
        }
    }

    /// <summary>True when at least one remaining station carries <see cref="StoreKind.Paratroop"/>.</summary>
    public bool HasParatroopStores
    {
        get
        {
            for (int i = 0; i < _stations.Count; i++)
            {
                if (_stations[i].Remaining > 0 && _stations[i].Store.IsParatroop)
                {
                    return true;
                }
            }

            return false;
        }
    }

    /// <summary>Optional forest canopy query used to classify woodland impacts (spec 0057).</summary>
    public IForestCanopyQuery? ForestCanopyQuery { get; set; }

    /// <summary>Number of stores currently in free fall (for the game and the release test).</summary>
    public int FallingCount
    {
        get
        {
            int n = 0;
            for (int i = 0; i < MaxFallingStores; i++)
            {
                if (_pool[i].Active)
                {
                    n++;
                }
            }

            return n;
        }
    }

    private FallingStore? FallingAt(int index)
    {
        if (index < 0)
        {
            return null;
        }

        for (int i = 0; i < MaxFallingStores; i++)
        {
            if (_pool[i].Active && index-- == 0)
            {
                return _pool[i];
            }
        }

        return null;
    }

    public Vec3 FallingPositionAt(int index) => FallingAt(index)?.Position ?? Vec3.Zero;
    public Vec3 FallingVelocityAt(int index) => FallingAt(index)?.Velocity ?? Vec3.Zero;
    public double FallingAgeAt(int index) => FallingAt(index)?.Age ?? 0.0;
    public int FallingOrdinalAt(int index) => FallingAt(index)?.LoadoutOrdinal ?? -1;

    /// <summary>Active release mode (may be overridden at setup via <see cref="ConfigureReleaseOverride"/>).</summary>
    public ReleaseMode Mode => _mode;

    /// <summary>Configured intervalometer period in seconds for <see cref="ReleaseMode.Train"/>.</summary>
    public double ReleaseIntervalSeconds => _releaseIntervalSeconds;

    /// <summary>True while an intervalometer stick release sequence is actively dropping stores.</summary>
    public bool IsTrainActive => _trainActive;

    /// <summary>Number of configured loadout stations.</summary>
    public int StationCount => _stations.Count;

    /// <summary>Remaining stores at loadout station <paramref name="index"/>.</summary>
    public int StationRemainingAt(int index) =>
        (uint)index < (uint)_stations.Count ? _stations[index].Remaining : 0;

    /// <summary>True if at least one station is an internal bomb-bay station.</summary>
    public bool HasInternalStations
    {
        get
        {
            for (int i = 0; i < _stations.Count; i++)
            {
                if (_stations[i].Internal)
                {
                    return true;
                }
            }

            return false;
        }
    }

    /// <summary>
    /// Optional setup-time override for release mode and/or train intervalometer cadence
    /// (for promo scripts and tactical runs).
    /// </summary>
    public void ConfigureReleaseOverride(ReleaseMode? mode, double? intervalSeconds)
    {
        if (mode.HasValue)
        {
            _mode = mode.Value;
        }

        if (intervalSeconds.HasValue && double.IsFinite(intervalSeconds.Value) && intervalSeconds.Value > 0.0)
        {
            _releaseIntervalSeconds = DeterministicMath.Clamp(intervalSeconds.Value, 0.05, 10.0);
        }
    }

    /// <summary>
    /// Optional hook for direct bomb/rocket hits on structures and blast resolution
    /// (spec 0022 D2.2). When null (default), behaviour is bit-identical to pre-0022.
    /// </summary>
    public IStructureImpactHandler? StructureImpactHandler { get; set; }

    public StoreSystem(
        LoadoutDefinition? loadout,
        IReadOnlyDictionary<string, StoreDefinition>? catalogue,
        IStructureImpactHandler? structureImpactHandler = null)
    {
        StructureImpactHandler = structureImpactHandler;
        _mode = loadout?.ReleaseMode ?? ReleaseMode.Single;
        _releaseIntervalSeconds = loadout is { ReleaseIntervalSeconds: > 0.0 }
            ? DeterministicMath.Clamp(loadout.ReleaseIntervalSeconds, 0.05, 10.0)
            : DefaultTrainIntervalSeconds;
        for (int i = 0; i < MaxFallingStores; i++)
        {
            _pool[i] = new FallingStore();
        }

        if (loadout is null)
        {
            return;
        }

        for (int w = 0; w < loadout.WeaponAdditions.Length; w++)
        {
            _podMassKg += loadout.WeaponAdditions[w].PodMassKg;
            _podDragAreaM2 += loadout.WeaponAdditions[w].PodDragAreaM2;
        }

        if (catalogue is null)
        {
            return;
        }

        int ordinalBase = 0;
        foreach (StoreStation station in loadout.Stations)
        {
            if (!catalogue.TryGetValue(station.StoreId, out StoreDefinition? store))
            {
                throw new InvalidOperationException(
                    $"loadout '{loadout.Name}': unknown store '{station.StoreId}'.");
            }

            _stations.Add(new Station
            {
                Store = store,
                Remaining = station.Count,
                FuelRemainingKg = store.IsDropTank ? station.Count * store.FuelCapacityKg : 0.0,
                PositionBody = station.PositionBody,
                Internal = station.Internal,
                OrdinalBase = ordinalBase,
            });
            ordinalBase += station.Count;
        }
    }

    public void AddTarget(DamageTarget target) => _targets.Add(target);

    /// <summary>
    /// Draws up to <paramref name="requestedKg"/> from the attached drop tanks first
    /// (spec 0011 S5 goal 3: drop tanks feed the engines first). Returns the mass taken;
    /// the caller draws the remainder from the airframe's main tank.
    /// </summary>
    public double ConsumeFuel(double requestedKg)
    {
        if (requestedKg <= 0.0)
        {
            return 0.0;
        }

        double need = requestedKg;
        for (int i = 0; i < _stations.Count && need > 0.0; i++)
        {
            Station s = _stations[i];
            if (s.Remaining <= 0 || !s.Store.IsDropTank || s.FuelRemainingKg <= 0.0)
            {
                continue;
            }

            double take = DeterministicMath.Min(need, s.FuelRemainingKg);
            s.FuelRemainingKg -= take;
            need -= take;
        }

        return requestedKg - need;
    }

    /// <summary>
    /// The gravitational moment of the attached stores about the CoG (body N·m), from
    /// each station's mass offset <c>r × (0, 0, m·g)</c>. The CoG reference point itself
    /// is not shifted (spec 0012 defers CoG travel); this applies the pitch/roll moment of
    /// the offset mass so the aircraft noses toward a heavy forward or asymmetric load.
    /// </summary>
    public Vec3 AttachedGravityMomentBody(double gravity = Isa.Gravity)
    {
        Vec3 moment = Vec3.Zero;
        for (int i = 0; i < _stations.Count; i++)
        {
            Station s = _stations[i];
            if (s.Remaining <= 0)
            {
                continue;
            }

            double mass = s.Remaining * s.Store.MassKg;
            if (s.Store.IsDropTank)
            {
                mass += s.FuelRemainingKg;
            }

            // r × (0, 0, m·g) = (y·m·g, −x·m·g, 0).
            moment = new Vec3(
                moment.X + s.PositionBody.Y * mass * gravity,
                moment.Y - s.PositionBody.X * mass * gravity,
                moment.Z);
        }

        return moment;
    }

    public void Step(
        bool release, bool jettison,
        Quat orientation, Vec3 position, Vec3 velocity,
        IGroundSurface ground, double dt, ICombatFrame? frame = null, Vec3 wind = default,
        bool fireRockets = false)
    {
        _eventCount = 0;
        _impactFxCount = 0;
        _releaseEventCount = 0;
        Vec3 windWorld = frame?.ToWorldVector(wind) ?? wind;

        bool startedTrainThisTick = false;
        // Edge-triggered release so holding the button does not empty the aircraft in one
        // tick (deterministic: the same input sequence gives the same result).
        if (release && !_lastRelease)
        {
            if (_mode == ReleaseMode.Train)
            {
                if (ReleaseNextTrainStore(orientation, position, velocity, frame)
                    && HasRemainingTrainStores())
                {
                    _trainActive = true;
                    _trainCountdown = EffectiveTrainInterval();
                    startedTrainThisTick = true;
                }
                else
                {
                    _trainActive = false;
                    _trainCountdown = 0.0;
                }
            }
            else
            {
                Release(_mode, orientation, position, velocity, frame);
            }
        }

        if (fireRockets && !_lastFireRockets)
        {
            ReleaseRockets(_mode, orientation, position, velocity, frame);
        }

        if (jettison && !_lastJettison)
        {
            Jettison(orientation, position, velocity, frame);
        }

        _lastRelease = release;
        _lastJettison = jettison;
        _lastFireRockets = fireRockets;
        if (_pendingInternalJettison)
        {
            _inJettison = true;
            try
            {
                StepPendingInternalJettison(orientation, position, velocity, frame);
            }
            finally
            {
                _inJettison = false;
            }
        }
        else
        {
            StepPendingInternalJettison(orientation, position, velocity, frame);
        }

        if (_trainActive && !startedTrainThisTick)
        {
            _trainCountdown -= dt;
            double interval = EffectiveTrainInterval();
            while (_trainActive && _trainCountdown <= 1e-9)
            {
                if (!ReleaseNextTrainStore(orientation, position, velocity, frame)
                    || !HasRemainingTrainStores())
                {
                    _trainActive = false;
                    _trainCountdown = 0.0;
                    break;
                }

                _trainCountdown += interval;
            }
        }

        for (int i = 0; i < MaxFallingStores; i++)
        {
            FallingStore store = _pool[i];
            if (!store.Active)
            {
                continue;
            }

            store.Age += dt;
            if (store.Armed)
            {
                store.FuzeDelay -= dt;
                if (store.FuzeDelay <= 0.0)
                {
                    Detonate(store, store.Position);
                    store.Active = false;
                }
                continue;
            }

            if (StepSkipDelayCountdown(store, dt))
            {
                continue;
            }

            // Current mass: constant before the burn, linearly decreasing during the burn
            // (constant-thrust, linearly-decreasing-mass model — the standard solid-motor
            // approximation), constant at the burnout value after.
            double currentMass = store.Store.MassKg;
            if (store.Store.IsRocket)
            {
                if (store.BurnRemaining > 0.0)
                {
                    double burnElapsed = store.Store.MotorBurnSeconds - store.BurnRemaining;
                    currentMass = store.Store.MassKg
                        - store.Store.PropellantMassKg * burnElapsed / store.Store.MotorBurnSeconds;
                }
                else
                {
                    currentMass = store.Store.MassKg - store.Store.PropellantMassKg;
                }
            }

            // Rocket motor: thrust along the launch direction during the burn, then coast.
            if (store.Store.IsRocket && store.BurnRemaining > 0.0)
            {
                double accel = store.Store.MotorThrustN / currentMass;
                store.Velocity += store.ThrustDir * (accel * dt);
                store.BurnRemaining -= dt;
            }

            double altitude = store.Position.Z;
            if (frame is null)
                store.Velocity = new Vec3(store.Velocity.X, store.Velocity.Y,
                    store.Velocity.Z - Isa.Gravity * dt);
            else
                store.Velocity += frame.Acceleration(store.Position, store.Velocity, out altitude) * dt;

            // Free-fall drag: air-relative v_rel = v - wind. Zero wind keeps exact pre-0061 math.
            if (windWorld.LengthSquared > 0.0)
            {
                Vec3 vRel = store.Velocity - windWorld;
                double relSpeed = vRel.Length;
                if (relSpeed > 0.1)
                {
                    AtmosphereSample atm = Isa.Sample(DeterministicMath.Max(altitude, 0.0));
                    double dragAccel = 0.5 * atm.DensityKgM3 * relSpeed * relSpeed
                        * store.Store.CdFreeFall * store.Store.ReferenceAreaM2 / currentMass;
                    double dvScale = DeterministicMath.Min(1.0, dragAccel * dt / relSpeed);
                    store.Velocity -= vRel * dvScale;
                }
            }
            else
            {
                double speed = store.Velocity.Length;
                if (speed > 0.1)
                {
                    AtmosphereSample atm = Isa.Sample(DeterministicMath.Max(altitude, 0.0));
                    double dragAccel = 0.5 * atm.DensityKgM3 * speed * speed
                        * store.Store.CdFreeFall * store.Store.ReferenceAreaM2 / currentMass;
                    double factor = DeterministicMath.Max(0.0, 1.0 - dragAccel * dt / speed);
                    store.Velocity *= factor;
                }
            }

            Vec3 prevPos = store.Position;
            store.Position += store.Velocity * dt;

            Vec3 contact;
            bool onGround;
            double groundHeight = 0.0;
            if (frame is null)
            {
                groundHeight = ground.HeightAt(store.Position.X, store.Position.Y);
                contact = new Vec3(store.Position.X, store.Position.Y, groundHeight);
                onGround = store.Position.Z <= groundHeight;
            }
            else
                onGround = frame.TryGroundContact(store.Position, out contact);

            IStructureImpactHandler? structureImpact = StructureImpactHandler;
            if (structureImpact is not null
                && structureImpact.TrySegmentHit(prevPos, store.Position, out double hitT, out Vec3 structContact))
            {
                bool structureBeforeGround;
                if (!onGround)
                {
                    structureBeforeGround = true;
                }
                else if (frame is null)
                {
                    double dz = prevPos.Z - store.Position.Z;
                    double groundT = dz > 1e-12
                        ? DeterministicMath.Clamp((prevPos.Z - groundHeight) / dz, 0.0, 1.0)
                        : 0.0;
                    structureBeforeGround = hitT <= groundT;
                }
                else
                {
                    structureBeforeGround = true;
                }

                if (structureBeforeGround)
                {
                    HandleSurfaceContact(store, structContact, ImpactMediumKind.UrbanStructure, frame);
                    continue;
                }
            }

            if (onGround)
            {
                ImpactMediumKind medium = ClassifyGroundMedium(contact, ground, frame);
                HandleSurfaceContact(store, contact, medium, frame);
                continue;
            }

            if (store.Armed)
            {
                store.FuzeDelay -= dt;
                if (store.FuzeDelay <= 0.0)
                {
                    Detonate(store, store.Position);
                    store.Active = false;
                }
            }
        }
    }

    private void Release(ReleaseMode mode, Quat orientation, Vec3 position, Vec3 velocity, ICombatFrame? frame)
    {
        if (mode == ReleaseMode.Salvo)
        {
            for (int i = 0; i < _stations.Count; i++)
            {
                Station s = _stations[i];
                if (!CanReleaseStation(s))
                {
                    continue;
                }

                while (s.Remaining > 0)
                {
                    Spawn(s, orientation, position, velocity, frame);
                    s.Remaining--;
                }
            }

            return;
        }

        int toRelease = mode == ReleaseMode.Pairs ? 2 : 1;
        for (int i = 0; i < _stations.Count && toRelease > 0; i++)
        {
            Station s = _stations[i];
            if (!CanReleaseStation(s))
            {
                continue;
            }

            while (s.Remaining > 0 && toRelease > 0)
            {
                Spawn(s, orientation, position, velocity, frame);
                s.Remaining--;
                toRelease--;
            }
        }
    }

    private void ReleaseRockets(ReleaseMode mode, Quat orientation, Vec3 position, Vec3 velocity, ICombatFrame? frame)
    {
        if (mode == ReleaseMode.Salvo)
        {
            for (int i = 0; i < _stations.Count; i++)
            {
                Station s = _stations[i];
                if (!s.Store.IsRocket || !CanReleaseStation(s))
                {
                    continue;
                }

                while (s.Remaining > 0)
                {
                    Spawn(s, orientation, position, velocity, frame);
                    s.Remaining--;
                }
            }

            return;
        }

        if (mode == ReleaseMode.Pairs)
        {
            // Prefer one port + one starboard rocket so underwing rocket pairs launch symmetrically.
            Station? left = null;
            Station? right = null;
            for (int i = 0; i < _stations.Count; i++)
            {
                Station s = _stations[i];
                if (s.Remaining <= 0 || !s.Store.IsRocket || !CanReleaseStation(s))
                {
                    continue;
                }

                if (left is null && s.PositionBody.Y < -0.05)
                {
                    left = s;
                }
                else if (right is null && s.PositionBody.Y > 0.05)
                {
                    right = s;
                }

                if (left is not null && right is not null)
                {
                    break;
                }
            }

            if (left is not null && right is not null)
            {
                Spawn(left, orientation, position, velocity, frame);
                left.Remaining--;
                Spawn(right, orientation, position, velocity, frame);
                right.Remaining--;
                return;
            }
        }

        int toRelease = mode == ReleaseMode.Pairs ? 2 : 1;
        for (int i = 0; i < _stations.Count && toRelease > 0; i++)
        {
            Station s = _stations[i];
            if (!s.Store.IsRocket || !CanReleaseStation(s))
            {
                continue;
            }

            while (s.Remaining > 0 && toRelease > 0)
            {
                Spawn(s, orientation, position, velocity, frame);
                s.Remaining--;
                toRelease--;
            }
        }
    }

    private double EffectiveTrainInterval() =>
        double.IsFinite(_releaseIntervalSeconds) && _releaseIntervalSeconds > 0.0
            ? DeterministicMath.Clamp(_releaseIntervalSeconds, 0.05, 10.0)
            : DefaultTrainIntervalSeconds;

    private bool HasRemainingTrainStores()
    {
        for (int i = 0; i < _stations.Count; i++)
        {
            Station s = _stations[i];
            if (s.Remaining > 0 && !s.Store.IsDropTank && CanReleaseStation(s))
            {
                return true;
            }
        }

        return false;
    }

    private bool ReleaseNextTrainStore(Quat orientation, Vec3 position, Vec3 velocity, ICombatFrame? frame)
    {
        // Prefer ordnance (bombs/rockets) in train order so external drop tanks are never
        // inadvertently dropped as part of an intervalometer stick.
        for (int i = 0; i < _stations.Count; i++)
        {
            Station s = _stations[i];
            if (s.Remaining > 0 && !s.Store.IsDropTank && CanReleaseStation(s))
            {
                Spawn(s, orientation, position, velocity, frame);
                s.Remaining--;
                return true;
            }
        }

        for (int i = 0; i < _stations.Count; i++)
        {
            Station s = _stations[i];
            if (s.Remaining > 0 && CanReleaseStation(s))
            {
                Spawn(s, orientation, position, velocity, frame);
                s.Remaining--;
                return true;
            }
        }

        return false;
    }

    private void Jettison(Quat orientation, Vec3 position, Vec3 velocity, ICombatFrame? frame)
    {
        _trainActive = false;
        _trainCountdown = 0.0;
        bool deferredInternal = false;
        for (int i = 0; i < _stations.Count; i++)
        {
            Station s = _stations[i];
            if (s.Remaining <= 0)
            {
                continue;
            }

            if (s.Internal && !s.Store.IsParatroop && IsBayInterlockActive)
            {
                deferredInternal = true;
                continue;
            }

            _inJettison = true;
            try
            {
                while (s.Remaining > 0)
                {
                    Spawn(s, orientation, position, velocity, frame);
                    s.Remaining--;
                }
            }
            finally
            {
                _inJettison = false;
            }
        }

        _pendingInternalJettison = deferredInternal;
    }

    private void Spawn(Station station, Quat orientation, Vec3 position, Vec3 velocity, ICombatFrame? frame)
    {
        FallingStore? slot = FindFreeSlot();
        if (slot is null)
        {
            return;
        }

        slot.Active = true;
        slot.Store = station.Store;
        slot.LoadoutOrdinal = station.OrdinalBase + station.ReleasedCount;
        station.ReleasedCount++;
        Vec3 releasePoint = position + orientation.Rotate(station.PositionBody);
        slot.Position = frame?.ToWorldPoint(releasePoint) ?? releasePoint;
        slot.Velocity = frame?.ToWorldVector(velocity) ?? velocity;
        slot.Age = 0.0;
        slot.BurnRemaining = station.Store.MotorBurnSeconds;
        Vec3 forward = orientation.Rotate(Vec3.UnitX);
        slot.ThrustDir = frame?.ToWorldVector(forward) ?? forward;
        slot.FuzeDelay = 0.0;
        slot.Armed = false;
        slot.Inert = station.Store.IsNonExplosive;
        slot.ImpactVelocity = Vec3.Zero;
        slot.ImpactMedium = ImpactMediumKind.SoilGrass;
        slot.IsBuriedOrInterior = false;
        InitializeBombingSlot(slot, station.Store);
        if (station.Store.IsCargo || station.Store.IsParatroop)
        {
            slot.Inert = true;
            slot.EffectiveFuzeDelay = 0.0;
            slot.IsSafeDud = false;
        }
        if (station.Store.IsDropTank && station.Remaining > 0)
        {
            double perTankFuel = station.FuelRemainingKg / station.Remaining;
            slot.FuelMassKg = perTankFuel;
            station.FuelRemainingKg = DeterministicMath.Max(0.0, station.FuelRemainingKg - perTankFuel);
        }
        else
        {
            slot.FuelMassKg = 0.0;
        }

        if (_releaseEventCount < MaxReleaseEvents)
        {
            _releaseEvents[_releaseEventCount++] = new StoreReleaseEvent(
                station.Store.Id,
                station.Store.Kind,
                slot.Position,
                slot.Velocity,
                slot.LoadoutOrdinal,
                station.Store.MassKg,
                _inJettison);
        }

        if (station.Store.IsParatroop)
        {
            _totalReleasedParatroops++;
        }
        else if (station.Store.IsCargo)
        {
            _totalReleasedCargo++;
        }
    }

    private FallingStore? FindFreeSlot()
    {
        for (int i = 0; i < MaxFallingStores; i++)
        {
            if (!_pool[i].Active)
            {
                return _pool[i];
            }
        }

        return null;
    }

    private ImpactMediumKind ClassifyGroundMedium(Vec3 contact, IGroundSurface ground, ICombatFrame? frame)
    {
        double eastM = contact.X;
        double northM = contact.Y;
        if (frame is not null)
        {
            frame.TryWorldToHorizontal(contact, out eastM, out northM);
        }

        // With a combat frame the point above is a map coordinate, but the ground may expect the
        // aircraft's local frame, so only an unframed ground can classify it.
        if (frame is null && ground is ISurfaceMaterialQuery matQuery)
        {
            GroundSurfaceKind surface = matQuery.SurfaceAt(eastM, northM).Kind;
            switch (surface)
            {
                case GroundSurfaceKind.Water:
                    return ImpactMediumKind.Water;
                case GroundSurfaceKind.Concrete:
                case GroundSurfaceKind.Tarmac:
                case GroundSurfaceKind.SommerfeldTrack:
                case GroundSurfaceKind.CrushedLimestone:
                    return ImpactMediumKind.ConcreteTarmac;
                case GroundSurfaceKind.DesertSand:
                    return ImpactMediumKind.DrySand;
                case GroundSurfaceKind.WinterSnow:
                    return ImpactMediumKind.Snow;
                case GroundSurfaceKind.Mud:
                    return ImpactMediumKind.Mud;
            }
        }

        if (ForestCanopyQuery is not null && ForestCanopyQuery.CanopyHeightAt(eastM, northM) > 1.5)
        {
            return ImpactMediumKind.ForestWoodland;
        }

        return ImpactMediumKind.SoilGrass;
    }

    private void HandleSurfaceContact(FallingStore store, Vec3 contact, ImpactMediumKind medium, ICombatFrame? frame)
    {
        Vec3 impactVel = store.Velocity;
        store.ImpactVelocity = impactVel;
        store.ImpactMedium = medium;

        if (TryHandleBombingContact(store, contact, medium, frame, impactVel))
        {
            return;
        }

        if (store.Inert)
        {
            if (store.Store.IsCargo || store.Store.IsParatroop)
            {
                // Transport cargo/paratroop release is non-explosive and suppresses DetonationEvent.
                store.Active = false;
                return;
            }

            bool fuelFire = store.Store.IsDropTank && store.FuelMassKg > DropTankFireMinFuelKg;
            EmitImpactFx(new DetonationEvent(
                contact,
                Radius: fuelFire ? 6.0 + DeterministicMath.Pow(store.FuelMassKg, 1.0 / 3.0) * 1.4 : 2.5,
                ExplosiveKg: 0.0,
                Warhead: fuelFire ? WarheadClass.FuelTank : store.Store.WarheadClass,
                Filler: fuelFire ? ExplosiveFillerKind.HydrocarbonFuel : store.Store.ExplosiveFiller,
                Medium: medium,
                FuzeDelaySeconds: 0.0,
                ImpactVelocity: impactVel,
                IsBuriedOrInterior: false,
                FuelMassKg: store.FuelMassKg,
                EventKind: fuelFire ? DetonationEventKind.FuelDeflagration : DetonationEventKind.KineticImpact));
            store.Active = false;
            return;
        }

        double fuzeDelay = store.EffectiveFuzeDelay;
        if (fuzeDelay > 0.0 && !store.Armed)
        {
            // Delayed fuze: emit kinetic entry puff and arm subterranean/interior delay.
            store.Position = contact;
            store.Velocity = Vec3.Zero;
            store.Armed = true;
            store.FuzeDelay = store.SkipDelayActive
                ? DeterministicMath.Min(store.SkipDelayRemaining, fuzeDelay)
                : fuzeDelay;
            store.SkipDelayActive = false;
            store.IsBuriedOrInterior = medium != ImpactMediumKind.Water;
            EmitImpactFx(new DetonationEvent(
                contact,
                Radius: 3.0,
                ExplosiveKg: 0.0,
                Warhead: store.Store.WarheadClass,
                Filler: store.Store.ExplosiveFiller,
                Medium: medium,
                FuzeDelaySeconds: store.FuzeDelay,
                ImpactVelocity: impactVel,
                IsBuriedOrInterior: store.IsBuriedOrInterior,
                FuelMassKg: 0.0,
                EventKind: DetonationEventKind.KineticImpact));
            return;
        }

        store.Position = contact;
        store.IsBuriedOrInterior = store.Store.WarheadClass is WarheadClass.ArmorPiercing or WarheadClass.SemiArmorPiercing
            && medium != ImpactMediumKind.Water;
        Detonate(store, contact);
        store.Active = false;
    }

    private void EmitImpactFx(in DetonationEvent evt)
    {
        if (_impactFxCount < MaxEvents)
        {
            _impactFxEvents[_impactFxCount++] = evt;
        }
    }

    private void Detonate(FallingStore store, Vec3 structureBlastPosition)
    {
        double radius = store.Store.DamageRadiusM;
        double maxDamage = store.Store.ExplosiveMassKg * DamagePerKgExplosive;
        for (int i = 0; i < _targets.Count; i++)
        {
            DamageTarget target = _targets[i];
            if (!target.Alive)
            {
                continue;
            }

            double dx = target.Position.X - store.Position.X;
            double dy = target.Position.Y - store.Position.Y;
            double dz = target.Position.Z - store.Position.Z;
            double distance = DeterministicMath.Sqrt(dx * dx + dy * dy + dz * dz);
            if (distance >= radius)
            {
                continue;
            }

            // Linear falloff: full damage at the centre, zero at the radius.
            double falloff = 1.0 - distance / radius;
            target.Health -= maxDamage * falloff;
            if (target.Health < 0.0)
            {
                target.Health = 0.0;
            }
        }

        var evt = new DetonationEvent(
            store.Position,
            radius,
            store.Store.ExplosiveMassKg,
            store.Store.WarheadClass,
            store.Store.ExplosiveFiller,
            store.ImpactMedium,
            store.EffectiveFuzeDelay,
            store.ImpactVelocity,
            store.IsBuriedOrInterior,
            store.FuelMassKg,
            DetonationEventKind.Explosive);
        if (_eventCount < MaxEvents)
        {
            _events[_eventCount++] = evt;
        }

        DetonationEvent structEvt = evt with { Position = structureBlastPosition };
        StructureImpactHandler?.OnDetonation(in structEvt);
    }
}