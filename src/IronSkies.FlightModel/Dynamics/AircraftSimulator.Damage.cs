using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Propulsion;

namespace IronSkies.FlightModel.Aircraft;

public sealed partial class AircraftSimulator
{
    private const double MaxWreckSinkMs = 50.0;
    private double _wreckSinkMs;
    private uint _lastProcessedDetachedMask;
    private double _fuselageHalfWidthY;
    private double _wingOuterStartY;
    private FuelSelectorMode _lastFuelSelector = FuelSelectorMode.All;
    private bool _hasUsedCustomFuelSelector;

    private void InitializeDamageTopology(AircraftDefinition definition, AirframeHitboxLayout layout)
    {
        _fuselageHalfWidthY = AirframePartHierarchy.ResolveFuselageHalfWidthY(layout);
        _wingOuterStartY = AirframePartHierarchy.ResolveWingOuterStartY(definition, layout);
        InitializeDamageAeroGeometry(definition, layout);
        InitializeStructuralLoadGeometry(definition, layout);
    }

    private void ProcessDetachmentChanges(Quat q, Vec3 position, Vec3 velocityEnu, ICombatFrame? combatFrame)
    {
        AirframeDamage.EnforceConfiguredCascades();
        uint currentMask = AirframeDamage.DetachedMask;
        uint newlyDetached = currentMask & ~_lastProcessedDetachedMask;
        if (newlyDetached != 0u)
        {
            if ((newlyDetached & AirframePartHierarchy.Mask(AirframePartId.WingInnerL)) != 0u)
            {
                _stores.DropStationsOnDetachedWing(
                    AirframePartId.WingInnerL, _fuselageHalfWidthY, _wingOuterStartY, q, position, velocityEnu, combatFrame);
            }
            else if ((newlyDetached & AirframePartHierarchy.Mask(AirframePartId.WingOuterL)) != 0u)
            {
                _stores.DropStationsOnDetachedWing(
                    AirframePartId.WingOuterL, _fuselageHalfWidthY, _wingOuterStartY, q, position, velocityEnu, combatFrame);
            }

            if ((newlyDetached & AirframePartHierarchy.Mask(AirframePartId.WingInnerR)) != 0u)
            {
                _stores.DropStationsOnDetachedWing(
                    AirframePartId.WingInnerR, _fuselageHalfWidthY, _wingOuterStartY, q, position, velocityEnu, combatFrame);
            }
            else if ((newlyDetached & AirframePartHierarchy.Mask(AirframePartId.WingOuterR)) != 0u)
            {
                _stores.DropStationsOnDetachedWing(
                    AirframePartId.WingOuterR, _fuselageHalfWidthY, _wingOuterStartY, q, position, velocityEnu, combatFrame);
            }

            if ((newlyDetached & AirframePartHierarchy.Mask(AirframePartId.FuelTankWingL)) != 0u)
            {
                DropDetachedWingFuelZone(1);
            }
            if ((newlyDetached & AirframePartHierarchy.Mask(AirframePartId.FuelTankWingR)) != 0u)
            {
                DropDetachedWingFuelZone(2);
            }
        }

        _airframeMassProperties.SyncMask(currentMask);
        if (_airframeMassProperties.DetachedMassKg != _appliedDetachedMassKg || newlyDetached != 0u)
        {
            _appliedDetachedMassKg = _airframeMassProperties.DetachedMassKg;
            State.MassKg = RecomputeTotalMassKg();
        }
        else if (currentMask == 0u && _appliedDetachedMassKg > 0.0)
        {
            _appliedDetachedMassKg = 0.0;
            State.MassKg = RecomputeTotalMassKg();
        }

        _lastProcessedDetachedMask = currentMask;
    }

    private void DropDetachedWingFuelZone(int zone)
    {
        double zoneKg = AirframeDamage.ZoneFuelKg(zone);
        if (zoneKg <= 0.0 || State.FuelKg <= 0.0)
        {
            AirframeDamage.EmptyFuelZone(zone);
            return;
        }

        double droppedKg = DeterministicMath.Min(State.FuelKg, zoneKg);
        State.FuelKg = DeterministicMath.Max(0.0, State.FuelKg - droppedKg);
        AirframeDamage.EmptyFuelZone(zone);
    }

    private bool IsEngineDetached(int engineIndex) =>
        !AirframeDamage.IsIntact
        && (uint)engineIndex < AirframeDamageState.MaxEngines
        && AirframeDamage.IsDetached((AirframePartId)((int)AirframePartId.Engine0 + engineIndex));

    private double RecomputeTotalMassKg()
    {
        double raw = Definition.ZeroFuelMassKg - _appliedDetachedMassKg + State.FuelKg + _stores.AttachedMassKg;
        return DeterministicMath.Max(Definition.EmptyMassKg * 0.30, raw);
    }

    private Vec3 ComputeCenterOfGravityBody()
    {
        bool hasCustomFuelDist = AirframeDamage.HasNonStandardFuelDistribution || _hasUsedCustomFuelSelector;
        bool bypassIntactFuel = _fuelMassModel is null
            || (!hasCustomFuelDist && !Definition.IntactFuelMassShift);
        if (bypassIntactFuel && AirframeDamage.DetachedMask == 0u)
        {
            return Vec3.Zero;
        }
        _airframeMassProperties.SyncMask(AirframeDamage.DetachedMask);
        return ComputeCurrentMassProperties(out _).CenterBody;
    }

    private FuelMassProperties ComputeCurrentMassProperties(out bool useCustomInertia)
    {
        AircraftDefinition d = Definition;
        bool hasDetachedMass = _airframeMassProperties.DetachedMassKg > 0.0;
        bool hasAsymmetricFuel = AirframeDamage.HasAsymmetricWingFuel();
        bool hasCustomFuelDist = AirframeDamage.HasNonStandardFuelDistribution || _hasUsedCustomFuelSelector;
        bool usePerTank = _fuelMassModel is not null && AirframeDamage.IndividualTankCount > 0 && hasCustomFuelDist;
        bool useScalarFuel = !usePerTank && _fuelMassModel is not null && d.IntactFuelMassShift;
        bool useFuelMass = usePerTank || useScalarFuel;

        if (!hasDetachedMass && !hasAsymmetricFuel && !hasCustomFuelDist)
        {
            useCustomInertia = useScalarFuel;
            return useScalarFuel ? _fuelMassModel!.At(State.FuelKg) : default;
        }

        FuelMassProperties massProperties = usePerTank
            ? _fuelMassModel!.AtPerTank(AirframeDamage.TankFuelKgSpan)
            : (useScalarFuel ? _fuelMassModel!.At(State.FuelKg) : default);

        if (hasDetachedMass)
        {
            FuelMassProperties baseProps = useFuelMass
                ? massProperties
                : new FuelMassProperties(
                    Vec3.Zero,
                    new InertiaTensor(new Vec3(d.IxxKgM2, d.IyyKgM2, d.IzzKgM2), Vec3.Zero));
            double baseMassKg = d.ZeroFuelMassKg + State.FuelKg + _stores.AttachedMassKg;
            massProperties = _airframeMassProperties.Combine(baseMassKg, baseProps, out _);
        }
        else if (hasAsymmetricFuel && !useFuelMass)
        {
            massProperties = new FuelMassProperties(
                Vec3.Zero,
                new InertiaTensor(new Vec3(d.IxxKgM2, d.IyyKgM2, d.IzzKgM2), Vec3.Zero));
        }

        useCustomInertia = useFuelMass || hasDetachedMass || hasAsymmetricFuel;
        return massProperties;
    }

    private void ApplyPreStepFuelControls(in Controls c, double dt, double ambientTempC)
    {
        _lastFuelSelector = c.FuelSelector;
        if (c.FuelSelector is FuelSelectorMode.Main or FuelSelectorMode.WingL or FuelSelectorMode.WingR)
        {
            _hasUsedCustomFuelSelector = true;
        }
        AirframeDamage.ApplyFuelControls(c.FuelSelector, c.BoostPumpMask);

        // Keep per-tank state synchronized if State.FuelKg was externally adjusted (e.g. respawn/test setup).
        if (AirframeDamage.IsIntact && !_hasUsedCustomFuelSelector
            && DeterministicMath.Abs(State.FuelKg - AirframeDamage.TotalTrackedFuelKg) > 1e-3)
        {
            AirframeDamage.SyncFuelFromTotalKg(State.FuelKg);
        }

        // Slow bulk fuel thermal soak toward ambient air (tau = 1800 s).
        if (double.IsFinite(ambientTempC))
        {
            double alpha = DeterministicMath.Clamp(dt / 1800.0, 0.0, 1.0);
            AirframeDamage.FuelTemperatureC += (ambientTempC - AirframeDamage.FuelTemperatureC) * alpha;
        }
    }

    /// <summary>
    /// Computes a per-slot weapon disable bitmask from <see cref="EquipmentFailureFlags"/>
    /// (GunsLeft/GunsRight/GunsNose) and detached wing panels (spec 0071). Zero allocations.
    /// </summary>
    public ulong ComputeDisabledWeaponSlotsMask()
    {
        if (AirframeDamage.IsIntact)
        {
            return 0UL;
        }

        ulong mask = 0UL;
        bool gunsLeftDead = AirframeDamage.IsEquipmentFailed(EquipmentFailureFlags.GunsLeft)
            || AirframeDamage.IsDetached(AirframePartId.WingInnerL);
        bool gunsRightDead = AirframeDamage.IsEquipmentFailed(EquipmentFailureFlags.GunsRight)
            || AirframeDamage.IsDetached(AirframePartId.WingInnerR);
        bool gunsNoseDead = AirframeDamage.IsEquipmentFailed(EquipmentFailureFlags.GunsNose);
        bool outerLeftDead = AirframeDamage.IsDetached(AirframePartId.WingOuterL);
        bool outerRightDead = AirframeDamage.IsDetached(AirframePartId.WingOuterR);
        double outerThresholdY = 0.25 * Definition.WingSpanM;

        int count = _weapons.SlotCount;
        for (int i = 0; i < count && i < 64; i++)
        {
            double y = _weapons.SlotDefinition(i).MuzzleOffsetBody.Y;
            bool disabled = y < -0.45
                ? gunsLeftDead || (outerLeftDead && y < -outerThresholdY)
                : y > 0.45
                    ? gunsRightDead || (outerRightDead && y > outerThresholdY)
                    : gunsNoseDead;
            if (disabled)
            {
                mask |= 1UL << i;
            }
        }

        return mask;
    }

    /// <summary>
    /// Drops a wreck that stopped against a wall or in the treetops straight down to the ground.
    /// Terrain and water impacts already rest on the surface and stay where they are.
    /// </summary>
    private void SettleCrashedWreck(double dt, double gravity)
    {
        double height = CrashCause is CrashCause.Structure or CrashCause.ForestCanopy
            ? HeightAboveSurface(State.Position)
            : 0.0;
        if (height <= 1e-3)
        {
            _wreckSinkMs = 0.0;
            State.VelocityEnu = Vec3.Zero;
            return;
        }

        _wreckSinkMs = DeterministicMath.Min(_wreckSinkMs + gravity * dt, MaxWreckSinkMs);
        double drop = _wreckSinkMs * dt;
        bool landed = drop >= height;
        State.Position -= Vec3.UnitZ * (landed ? height : drop);
        State.VelocityEnu = landed ? Vec3.Zero : Vec3.UnitZ * -_wreckSinkMs;
    }

    private double ComputeUsableFuelKgForEngine(int engineIndex, in Controls c)
    {
        if ((uint)engineIndex < AirframeDamageState.MaxEngines
            && (c.FuelShutoffMask & (1 << engineIndex)) != 0)
        {
            return 0.0;
        }

        bool transferFailed = !AirframeDamage.IsIntact
            && AirframeDamage.IsEquipmentFailed(EquipmentFailureFlags.FuelTransfer);
        bool dropTanksUsable = !transferFailed
            && c.FuelSelector is FuelSelectorMode.All or FuelSelectorMode.Crossfeed;
        double dropFuel = dropTanksUsable ? _stores.DropTankFuelKg : 0.0;

        if (AirframeDamage.IsIntact && c.FuelSelector == FuelSelectorMode.All)
        {
            return State.FuelKg + dropFuel;
        }

        double internalAvail = AirframeDamage.AvailableInternalFuelKg(c.FuelSelector);
        if (transferFailed)
        {
            bool hasMainZone = AirframeDamage.ZoneCapacityKg(0) > 1e-6;
            bool hasWingZones = AirframeDamage.ZoneCapacityKg(1) > 1e-6
                || AirframeDamage.ZoneCapacityKg(2) > 1e-6;
            if (hasMainZone && hasWingZones)
            {
                // Wing tanks are already locked out by AvailableInternalFuelKg; full main tank remains usable.
                return DeterministicMath.Min(State.FuelKg, internalAvail);
            }

            double unusableReserveKg = Definition.FuelMassKg * 0.30;
            if ((hasMainZone && AirframeDamage.TankFuelFraction(0) <= 0.0)
                || State.FuelKg <= unusableReserveKg)
            {
                return 0.0;
            }
            return DeterministicMath.Max(0.0, DeterministicMath.Min(State.FuelKg, internalAvail) - unusableReserveKg);
        }

        double clampedInternal = DeterministicMath.Min(State.FuelKg, internalAvail);
        return clampedInternal + dropFuel;
    }

    private bool IsPropellerDetached(int engineIndex) =>
        !AirframeDamage.IsIntact
        && !_engineConfigs[engineIndex].IsDirectThrust
        && (uint)engineIndex < AirframeDamageState.MaxEngines
        && AirframeDamage.IsDetached((AirframePartId)((int)AirframePartId.Propeller0 + engineIndex));

    /// <summary>Oil pressure (0..100 psi) of engine <paramref name="index"/> (Spec 0158).</summary>
    public double EngineOilPressurePsiAt(int index) =>
        _engineModels[ClampEngineIndex(index)].OilPressurePsi;

    /// <summary>Permanent internal thermal/bearing wear (0..1) of engine <paramref name="index"/> (Spec 0158).</summary>
    public double EngineThermalWearAt(int index) =>
        _engineModels[ClampEngineIndex(index)].ThermalWear;

    /// <summary>True when engine <paramref name="index"/> is currently fuel-starved (Spec 0158).</summary>
    public bool EngineFuelStarvedAt(int index) =>
        _engineModels[ClampEngineIndex(index)].FuelStarved;

    /// <summary>Count of knocked-out/dead cylinders on radial engine <paramref name="index"/> (Spec 0158).</summary>
    public int EngineDeadCylindersAt(int index) =>
        _engineModels[ClampEngineIndex(index)].DeadCylinders;

    /// <summary>Compressor/turbine ballistic blade damage (0..1) on axial jet engine <paramref name="index"/> (Spec 0158).</summary>
    public double EngineBladeDamageAt(int index) =>
        _engineModels[ClampEngineIndex(index)].BladeDamage;

    /// <summary>True when liquid coolant on engine <paramref name="index"/> is actively boiling / vapor-locking (Spec 0158).</summary>
    public bool EngineCoolantBoilingAt(int index) =>
        _engineModels[ClampEngineIndex(index)].CoolantBoiling;

    /// <summary>Current 70/30 water-glycol saturation boiling point (°C) of engine <paramref name="index"/> (Spec 0158).</summary>
    public double EngineCoolantBoilPointAt(int index) =>
        _engineModels[ClampEngineIndex(index)].CoolantBoilPointC;

    /// <summary>True while engine <paramref name="index"/> is in oil-loss hydromatic fine-pitch overspeed runaway (Spec 0158).</summary>
    public bool EnginePropGovernorRunawayAt(int index) =>
        _engineModels[ClampEngineIndex(index)].PropGovernorRunaway;

    /// <summary>Accumulated windscreen oil obscuration fraction (0..0.92) from nose-mounted tractor leaks (Spec 0158/0160).</summary>
    public double WindscreenOilFraction => AirframeDamage.WindscreenOilFraction;

    private bool CanFeatherEngine(int index)
    {
        int idx = ClampEngineIndex(index);
        // Double-acting hydromatic propellers rely on an electric feathering pump (Spec 0158).
        if (_engineConfigs[idx].PropGovernorType == PropGovernorType.HydromaticDoubleActing
            && !AirframeDamage.IsIntact
            && AirframeDamage.IsEquipmentFailed(EquipmentFailureFlags.Electrical))
        {
            return false;
        }
        return true;
    }

    private void SyncEnginesPreStep(double easMs, in AtmosphereSample atm)
    {
        bool intact = AirframeDamage.IsIntact;
        bool electricalFailed = !intact && AirframeDamage.IsEquipmentFailed(EquipmentFailureFlags.Electrical);
        double perEngineThrust = _engineModels.Length > 0
            ? DeterministicMath.Max(0.0, _lastThrust / _engineModels.Length)
            : 0.0;
        double rho = DeterministicMath.Max(0.15, atm.DensityKgM3);

        for (int i = 0; i < _engineModels.Length; i++)
        {
            IEngineModel model = _engineModels[i];
            if (model is EngineModel piston)
            {
                double dia = _engineConfigs[i].PropellerDiameterM > 0.5 ? _engineConfigs[i].PropellerDiameterM : 3.0;
                double discArea = DeterministicMath.Pi * dia * dia * 0.25;
                double propwashMs = perEngineThrust > 0.0
                    ? DeterministicMath.Sqrt(2.0 * perEngineThrust / (rho * discArea))
                    : 0.0;
                piston.SetFlightAndDamageContext(
                    easMs,
                    propwashMs,
                    intact ? CoolantBreachType.None : AirframeDamage.EngineCoolantBreachAt(i),
                    intact || AirframeDamage.IsEngineCoolantPressurized(i),
                    intact ? 0 : AirframeDamage.EngineDeadCylindersAt(i),
                    intact ? 1.0 : AirframeDamage.EngineBaffleIntegrityAt(i),
                    electricalFailed);
            }
            else if (model is JetEngineModel jet)
            {
                jet.BladeDamage = intact ? 0.0 : AirframeDamage.EngineBladeDamageAt(i);
            }
            else if (model is RocketEngineModel rocket)
            {
                rocket.HypergolicCutoff = !intact && AirframeDamage.HypergolicDeflagrationTriggered;
            }
        }
    }

    private void SyncEnginesPostStep()
    {
        for (int i = 0; i < _engineModels.Length; i++)
        {
            IEngineModel model = _engineModels[i];
            if (model is EngineModel piston)
            {
                AirframeDamageEventFlags ev = piston.ConsumePendingEvents();
                if (ev != AirframeDamageEventFlags.None)
                {
                    AirframeDamage.RaiseEvent(ev);
                }
                double boilOff = piston.ConsumePendingCoolantBoilOff();
                if (boilOff > 0.0)
                {
                    AirframeDamage.ApplyCoolantBoilOff(i, boilOff);
                }
            }
            else if (model is JetEngineModel jet)
            {
                AirframeDamageEventFlags ev = jet.ConsumePendingEvents();
                if (ev != AirframeDamageEventFlags.None)
                {
                    AirframeDamage.RaiseEvent(ev);
                    if ((ev & AirframeDamageEventFlags.TailpipeFireIgnite) != 0)
                    {
                        AirframeDamage.IgniteEngine(i, 0.50, FireClass.Tailpipe);
                    }
                }
            }
        }
    }

    /// <summary>
    /// Aligns local predicted engine RPM(s) with an authoritative network welcome or pre-input
    /// snapshot so airborne spawns do not start with a multi-second torque/slipstream mismatch.
    /// Zero heap allocations.
    /// </summary>
    public void SyncNetworkEngineRpm(double averageRpm, ReadOnlySpan<double> perEngineRpm = default)
    {
        for (int i = 0; i < _engineModels.Length; i++)
        {
            double rpm = i < perEngineRpm.Length && perEngineRpm[i] > 0.0
                ? perEngineRpm[i]
                : averageRpm;
            if (double.IsFinite(rpm) && rpm > 0.0)
            {
                _engineModels[i].SyncRpmForNetwork(rpm);
            }
        }
    }

    /// <summary>
    /// Captures all cumulative damage, engine thermal/wear, turbulence RNG, actuator, and fuel
    /// state into a preallocated <see cref="AirframeAndPropulsionSnapshot"/> (0 B alloc) before
    /// predicted reconciliation replay (Spec 0160).
    /// </summary>
    public void CaptureAirframeAndPropulsionSnapshot(AirframeAndPropulsionSnapshot snapshot)
    {
        AirframeDamage.CaptureSnapshot(snapshot.Airframe);
        Damage.CaptureSnapshot(out snapshot.LegacyDamage);
        int engCount = System.Math.Min(_engineModels.Length, AirframeDamageState.MaxEngines);
        snapshot.EngineCount = engCount;
        for (int i = 0; i < engCount; i++)
        {
            _engineModels[i].CaptureThermalSnapshot(out snapshot.Engines[i]);
        }
        snapshot.DropTankStationCount = _stores.CaptureDropTankSnapshot(
            snapshot.DropTankFuelKg, snapshot.DropTankLeakCm2, snapshot.DropTankBurning);
        snapshot.FuelKg = State.FuelKg;
        snapshot.MassKg = State.MassKg;
        snapshot.Health = Health;
        snapshot.HealthAfterLastStep = _healthAfterLastStep;
        snapshot.GroundContactDamage = _groundContactDamage;
        snapshot.AppliedDetachedMassKg = _appliedDetachedMassKg;
        snapshot.LastProcessedDetachedMask = _lastProcessedDetachedMask;
        snapshot.LastFuelSelector = _lastFuelSelector;
        snapshot.HasUsedCustomFuelSelector = _hasUsedCustomFuelSelector;
        snapshot.Turbulence = _turbulence;
        snapshot.SimTime = _simTime;
        snapshot.FlapPosition = _flapPosition;
        snapshot.GearPosition = _gearPosition;
        snapshot.LastThrust = _lastThrust;
    }

    /// <summary>
    /// Restores all cumulative damage, engine thermal/wear, and fuel state from a preallocated
    /// <see cref="AirframeAndPropulsionSnapshot"/> (0 B alloc) after predicted reconciliation replay (Spec 0160).
    /// </summary>
    public void RestoreAirframeAndPropulsionSnapshot(AirframeAndPropulsionSnapshot snapshot)
    {
        AirframeDamage.RestoreSnapshot(snapshot.Airframe);
        Damage.RestoreSnapshot(in snapshot.LegacyDamage);
        int engCount = System.Math.Min(snapshot.EngineCount, _engineModels.Length);
        for (int i = 0; i < engCount; i++)
        {
            _engineModels[i].RestoreThermalSnapshot(in snapshot.Engines[i]);
        }
        _stores.RestoreDropTankSnapshot(
            snapshot.DropTankStationCount, snapshot.DropTankFuelKg, snapshot.DropTankLeakCm2, snapshot.DropTankBurning);
        State.FuelKg = snapshot.FuelKg;
        State.MassKg = snapshot.MassKg;
        Health = snapshot.Health;
        _healthAfterLastStep = snapshot.HealthAfterLastStep;
        _groundContactDamage = snapshot.GroundContactDamage;
        _appliedDetachedMassKg = snapshot.AppliedDetachedMassKg;
        _lastProcessedDetachedMask = snapshot.LastProcessedDetachedMask;
        _lastFuelSelector = snapshot.LastFuelSelector;
        _hasUsedCustomFuelSelector = snapshot.HasUsedCustomFuelSelector;
        _turbulence = snapshot.Turbulence;
        _simTime = snapshot.SimTime;
        _flapPosition = snapshot.FlapPosition;
        _gearPosition = snapshot.GearPosition;
        _lastThrust = snapshot.LastThrust;
    }
}

/// <summary>
/// Preallocated zero-allocation snapshot wrapping <see cref="AirframeDamageState"/>,
/// per-engine <see cref="EngineThermalSnapshot"/>, legacy <see cref="DamageModelSnapshot"/>,
/// and <see cref="AircraftState.FuelKg"/> / per-tank / drop-tank fuel across client reconciliation replay
/// (Spec 0160 §1 / ADR-0068 Pillar 5).
/// </summary>
public sealed class AirframeAndPropulsionSnapshot
{
    public readonly AirframeDamageSnapshot Airframe = new();
    public readonly EngineThermalSnapshot[] Engines = new EngineThermalSnapshot[AirframeDamageState.MaxEngines];
    public readonly double[] DropTankFuelKg = new double[StoreSystem.MaxDropTankSnapshotStations];
    public readonly double[] DropTankLeakCm2 = new double[StoreSystem.MaxDropTankSnapshotStations];
    public readonly bool[] DropTankBurning = new bool[StoreSystem.MaxDropTankSnapshotStations];
    public DamageModelSnapshot LegacyDamage;
    internal Atmosphere.DrydenTurbulence Turbulence;
    public int EngineCount;
    public int DropTankStationCount;
    public double FuelKg;
    public double MassKg;
    public double Health;
    public double HealthAfterLastStep;
    public double GroundContactDamage;
    public double AppliedDetachedMassKg;
    public uint LastProcessedDetachedMask;
    public FuelSelectorMode LastFuelSelector;
    public bool HasUsedCustomFuelSelector;
    public double SimTime;
    public double FlapPosition;
    public double GearPosition;
    public double LastThrust;

    public void Capture(AircraftSimulator sim) => sim.CaptureAirframeAndPropulsionSnapshot(this);
    public void Restore(AircraftSimulator sim) => sim.RestoreAirframeAndPropulsionSnapshot(this);
}
