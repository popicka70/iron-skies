using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Aircraft;

public sealed partial class AircraftSimulator
{
    private double _latchedThrottle;
    private double _latchedRadiator = 0.5;
    private double _latchedMixture = 0.8;

    private const double MaxWreckSinkMs = 50.0;
    private double _wreckSinkMs;
    private uint _lastProcessedDetachedMask;
    private double _fuselageHalfWidthY;
    private double _wingOuterStartY;

    private void InitializeDamageTopology(AircraftDefinition definition, AirframeHitboxLayout layout)
    {
        _fuselageHalfWidthY = AirframePartHierarchy.ResolveFuselageHalfWidthY(layout);
        _wingOuterStartY = AirframePartHierarchy.ResolveWingOuterStartY(definition, layout);
        InitializeDamageAeroGeometry(definition, layout);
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
        double zoneShare = AirframeDamage.TankCapacityShare(zone);
        double zoneFrac = AirframeDamage.TankFuelFraction(zone);
        if (zoneShare <= 0.0 || zoneFrac <= 0.0 || State.FuelKg <= 0.0)
        {
            AirframeDamage.EmptyFuelZone(zone);
            return;
        }

        double totalWeighted = 0.0;
        for (int z = 0; z < AirframeDamageState.MaxFuelZones; z++)
        {
            totalWeighted += AirframeDamage.TankCapacityShare(z) * AirframeDamage.TankFuelFraction(z);
        }

        double fractionToDrop = totalWeighted > 1e-9
            ? DeterministicMath.Clamp((zoneShare * zoneFrac) / totalWeighted, 0.0, 1.0)
            : 0.0;
        double droppedKg = State.FuelKg * fractionToDrop;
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
        if (_fuelMassModel is null && AirframeDamage.IsIntact && AirframeDamage.DetachedMask == 0u)
        {
            return Vec3.Zero;
        }
        _airframeMassProperties.SyncMask(AirframeDamage.DetachedMask);
        return ComputeCurrentMassProperties(out _).CenterBody;
    }

    private FuelMassProperties ComputeCurrentMassProperties(out bool useCustomInertia)
    {
        AircraftDefinition d = Definition;
        FuelMassProperties massProperties = _fuelMassModel?.At(State.FuelKg) ?? default;
        bool hasDetachedMass = _airframeMassProperties.DetachedMassKg > 0.0;
        bool hasAsymmetricFuel = !AirframeDamage.IsIntact && AirframeDamage.HasAsymmetricWingFuel();
        if (hasDetachedMass)
        {
            FuelMassProperties baseProps = _fuelMassModel is not null
                ? massProperties
                : new FuelMassProperties(
                    Vec3.Zero,
                    new InertiaTensor(new Vec3(d.IxxKgM2, d.IyyKgM2, d.IzzKgM2), Vec3.Zero));
            double baseMassKg = d.ZeroFuelMassKg + State.FuelKg + _stores.AttachedMassKg;
            massProperties = _airframeMassProperties.Combine(baseMassKg, baseProps, out _);
        }
        else if (hasAsymmetricFuel && _fuelMassModel is null)
        {
            massProperties = new FuelMassProperties(
                Vec3.Zero,
                new InertiaTensor(new Vec3(d.IxxKgM2, d.IyyKgM2, d.IzzKgM2), Vec3.Zero));
        }

        useCustomInertia = _fuelMassModel is not null || hasDetachedMass || hasAsymmetricFuel;
        return massProperties;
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

    private void ApplyDamageEquipmentControls(ref Controls c, out bool hydraulicsFailed, out bool engineControlsStuck)
    {
        if (AirframeDamage.IsIntact)
        {
            _latchedThrottle = c.Throttle;
            _latchedRadiator = c.Radiator;
            _latchedMixture = c.Mixture;
            hydraulicsFailed = false;
            engineControlsStuck = false;
            return;
        }

        hydraulicsFailed = AirframeDamage.IsEquipmentFailed(EquipmentFailureFlags.Hydraulics);
        if (hydraulicsFailed)
        {
            SetGearHydraulicsIntegrity(0.0);
        }

        engineControlsStuck = AirframeDamage.IsEquipmentFailed(EquipmentFailureFlags.EngineControls);
        if (engineControlsStuck)
        {
            c = c with
            {
                Throttle = _latchedThrottle,
                Radiator = _latchedRadiator,
                Mixture = _latchedMixture,
            };
        }
        else
        {
            _latchedThrottle = c.Throttle;
            _latchedRadiator = c.Radiator;
            _latchedMixture = c.Mixture;
        }

        if (AllowIrreversibleStructuralFailure && AirframeDamage.IsEquipmentFailed(EquipmentFailureFlags.ControlCables))
        {
            if (!AirframeDamage.IsDetached(AirframePartId.ElevatorL)
                && !AirframeDamage.IsJammed(AirframePartId.ElevatorL)
                && !AirframeDamage.IsFreeFloating(AirframePartId.ElevatorL))
            {
                AirframeDamage.JamPart(AirframePartId.ElevatorL, DeterministicMath.Clamp(c.Elevator, -0.5, 0.5));
            }
            if (!AirframeDamage.IsDetached(AirframePartId.ElevatorR)
                && !AirframeDamage.IsJammed(AirframePartId.ElevatorR)
                && !AirframeDamage.IsFreeFloating(AirframePartId.ElevatorR))
            {
                AirframeDamage.JamPart(AirframePartId.ElevatorR, DeterministicMath.Clamp(c.Elevator, -0.5, 0.5));
            }
            if (!AirframeDamage.IsDetached(AirframePartId.Rudder)
                && !AirframeDamage.IsJammed(AirframePartId.Rudder)
                && !AirframeDamage.IsFreeFloating(AirframePartId.Rudder))
            {
                AirframeDamage.SetFreeFloating(AirframePartId.Rudder);
            }
        }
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

    private double ComputeUsableFuelKgForEngine()
    {
        double totalFuel = State.FuelKg + _stores.DropTankFuelKg;
        if (AirframeDamage.IsIntact || !AirframeDamage.IsEquipmentFailed(EquipmentFailureFlags.FuelTransfer))
        {
            return totalFuel;
        }

        // Damaged fuel pump / crossfeed isolates drop tanks and outboard wing fuel.
        double outboardReserveKg = Definition.FuelMassKg * 0.30;
        if (AirframeDamage.TankFuelFraction(0) <= 0.0 || State.FuelKg <= outboardReserveKg)
        {
            return 0.0;
        }
        return State.FuelKg - outboardReserveKg;
    }

    private bool IsPropellerDetached(int engineIndex) =>
        !AirframeDamage.IsIntact
        && !_engineConfigs[engineIndex].IsDirectThrust
        && (uint)engineIndex < AirframeDamageState.MaxEngines
        && AirframeDamage.IsDetached((AirframePartId)((int)AirframePartId.Propeller0 + engineIndex));

    private void EvaluateControlSurface(
        AirframePartId part, double command, out double deflection, out double extraDragCd)
    {
        if (AirframeDamage.IsDetached(part))
        {
            deflection = 0.0;
            extraDragCd = 0.0025;
        }
        else if (AirframeDamage.IsFreeFloating(part))
        {
            deflection = 0.08 * DeterministicMath.Sin(_simTime * 19.0 + (int)part * 1.7);
            extraDragCd = 0.0012;
        }
        else if (AirframeDamage.IsJammed(part))
        {
            deflection = AirframeDamage.JammedDeflection(part) * AirframeDamage.GetIntegrity(part);
            extraDragCd = 0.0015 * DeterministicMath.Abs(deflection);
        }
        else
        {
            deflection = command * AirframeDamage.GetIntegrity(part);
            extraDragCd = 0.0;
        }
    }
}
