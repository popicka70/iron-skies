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

    private readonly struct DamageAeroState
    {
        public readonly double LeftWingLift;
        public readonly double RightWingLift;
        public readonly double TailPitchScale;
        public readonly double FinYawScale;
        public readonly double RollDampingScale;
        public readonly double HingeDragCd;
        public readonly double FlapLeft;
        public readonly double FlapRight;
        public readonly double ElevLeft;
        public readonly double ElevRight;
        public readonly double WingDamageFraction;
        public readonly double SurfaceDamageFraction;

        public DamageAeroState(
            double leftWingLift,
            double rightWingLift,
            double tailPitchScale,
            double finYawScale,
            double rollDampingScale,
            double hingeDragCd,
            double flapLeft,
            double flapRight,
            double elevLeft,
            double elevRight,
            double wingDamageFraction,
            double surfaceDamageFraction)
        {
            LeftWingLift = leftWingLift;
            RightWingLift = rightWingLift;
            TailPitchScale = tailPitchScale;
            FinYawScale = finYawScale;
            RollDampingScale = rollDampingScale;
            HingeDragCd = hingeDragCd;
            FlapLeft = flapLeft;
            FlapRight = flapRight;
            ElevLeft = elevLeft;
            ElevRight = elevRight;
            WingDamageFraction = wingDamageFraction;
            SurfaceDamageFraction = surfaceDamageFraction;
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

    private void ApplyDamagedControlSurfaces(
        double elevatorRaw,
        double aileronRaw,
        double rudderRaw,
        out double elevator,
        out double aileron,
        out double rudder,
        out double effectiveFlapPos,
        out DamageAeroState aeroState)
    {
        double drag = 0.0;
        EvaluateControlSurface(AirframePartId.AileronL, aileronRaw, out double ailL, out double d);
        drag += d;
        EvaluateControlSurface(AirframePartId.AileronR, aileronRaw, out double ailR, out d);
        drag += d;
        EvaluateControlSurface(AirframePartId.ElevatorL, elevatorRaw, out double elevL, out d);
        drag += d;
        EvaluateControlSurface(AirframePartId.ElevatorR, elevatorRaw, out double elevR, out d);
        drag += d;
        EvaluateControlSurface(AirframePartId.Rudder, rudderRaw, out double rudDef, out d);
        drag += d;
        EvaluateControlSurface(AirframePartId.FlapL, _flapPosition, out double flapL, out d);
        drag += d;
        EvaluateControlSurface(AirframePartId.FlapR, _flapPosition, out double flapR, out d);
        drag += d;

        double tailL = AirframeDamage.SurfaceEffectiveness(AirframePartId.TailplaneL);
        double tailR = AirframeDamage.SurfaceEffectiveness(AirframePartId.TailplaneR);
        double finEff = AirframeDamage.SurfaceEffectiveness(AirframePartId.Fin);
        elevL *= tailL;
        elevR *= tailR;

        elevator = DeterministicMath.Clamp(0.5 * (elevL + elevR), -1.0, 1.0);
        aileron = DeterministicMath.Clamp(0.5 * (ailL + ailR), -1.0, 1.0);
        rudder = DeterministicMath.Clamp(rudDef * finEff, -1.0, 1.0);
        effectiveFlapPos = DeterministicMath.Clamp(0.5 * (flapL + flapR), 0.0, 1.0);

        double leftWingLift = WingPanelLiftFactor(AirframePartId.WingInnerL, AirframePartId.WingOuterL);
        double rightWingLift = WingPanelLiftFactor(AirframePartId.WingInnerR, AirframePartId.WingOuterR);
        double wingAvg = 0.5 * (leftWingLift + rightWingLift);
        double wingDamage = 1.0 - wingAvg;
        double tailAvg = 0.5 * (tailL + tailR);
        double ctrlLoss = (drag > 0.0 ? DeterministicMath.Clamp(drag * 40.0, 0.0, 0.35) : 0.0);
        double surfaceDamage = DeterministicMath.Clamp(
            wingDamage + 0.5 * (1.0 - tailAvg) + 0.35 * (1.0 - finEff) + ctrlLoss, 0.0, 1.0);

        aeroState = new DamageAeroState(
            leftWingLift: leftWingLift,
            rightWingLift: rightWingLift,
            tailPitchScale: 0.15 + 0.85 * tailAvg,
            finYawScale: 0.15 + 0.85 * finEff,
            rollDampingScale: 0.25 + 0.75 * wingAvg,
            hingeDragCd: drag,
            flapLeft: flapL,
            flapRight: flapR,
            elevLeft: elevL,
            elevRight: elevR,
            wingDamageFraction: wingDamage,
            surfaceDamageFraction: surfaceDamage);
    }

    private void ApplyDamagedAeroForces(
        AircraftDefinition d,
        double alpha,
        ref double cl,
        ref double cd,
        ref double cy,
        in DamageAeroState s)
    {
        double wingAvg = 0.5 * (s.LeftWingLift + s.RightWingLift);
        cl *= wingAvg;

        // Damaged wing panels stall earlier and suffer increased induced drag (lower effective AR/e).
        if (s.WingDamageFraction > 0.001)
        {
            double effectiveStallRad = d.AlphaStallRad * (0.60 + 0.40 * wingAvg);
            double absAlpha = DeterministicMath.Abs(alpha);
            if (absAlpha > effectiveStallRad)
            {
                double excess = DeterministicMath.Clamp(
                    (absAlpha - effectiveStallRad) / DeterministicMath.Max(0.04, d.StallBlendRad), 0.0, 1.0);
                cl *= 1.0 - 0.35 * excess;
                cd += 0.10 * excess * s.WingDamageFraction;
            }

            double baseDenom = DeterministicMath.Max(0.1, DeterministicMath.Pi * d.OswaldEfficiency * d.AspectRatio);
            double effectiveAr = d.AspectRatio * (0.45 + 0.55 * wingAvg);
            double effectiveE = d.OswaldEfficiency * (0.55 + 0.45 * wingAvg);
            double damagedDenom = DeterministicMath.Max(0.1, DeterministicMath.Pi * effectiveE * effectiveAr);
            cd += DeterministicMath.Max(0.0, (cl * cl) / damagedDenom - (cl * cl) / baseDenom);
        }

        cd += AirframeDamage.ParasiteDragIncrement() + s.HingeDragCd;
        cy *= s.FinYawScale;
    }

    private void ApplyDamagedAeroMoments(
        AircraftDefinition d,
        double alpha,
        double cl,
        double qbar,
        ref double cm,
        ref double rollCoef,
        ref double yawCoef,
        ref double buffetIntensity,
        in DamageAeroState s)
    {
        // Tailplane damage removes longitudinal static stability / pitch damping.
        cm *= s.TailPitchScale;

        // Asymmetric flap & elevator deflection couplings.
        rollCoef += (s.FlapLeft - s.FlapRight) * 0.045;
        yawCoef += (s.FlapLeft - s.FlapRight) * -0.015;
        rollCoef += (s.ElevLeft - s.ElevRight) * 0.025;

        // Wing lift asymmetry and earlier stall wing drop toward the damaged wing.
        double wingAsym = s.LeftWingLift - s.RightWingLift;
        rollCoef += wingAsym * (0.28 * DeterministicMath.Max(0.25, DeterministicMath.Abs(cl)));
        yawCoef += (s.RightWingLift - s.LeftWingLift) * 0.045;
        if (s.WingDamageFraction > 0.001)
        {
            double wingAvg = 0.5 * (s.LeftWingLift + s.RightWingLift);
            double effectiveStallRad = d.AlphaStallRad * (0.60 + 0.40 * wingAvg);
            double absAlpha = DeterministicMath.Abs(alpha);
            if (absAlpha > effectiveStallRad)
            {
                double excess = DeterministicMath.Clamp(
                    (absAlpha - effectiveStallRad) / DeterministicMath.Max(0.04, d.StallBlendRad), 0.0, 1.0);
                rollCoef += wingAsym * (0.35 * excess);
            }
        }

        // Airframe shudder proportional to dynamic pressure * surface damage.
        if (s.SurfaceDamageFraction > 0.01 && qbar > 100.0)
        {
            double qScale = DeterministicMath.Clamp(qbar / 15000.0, 0.0, 1.0);
            double shudder = s.SurfaceDamageFraction * qScale * 0.025;
            double oscPitch = 0.6 * DeterministicMath.Sin(_simTime * 41.0 + 0.4)
                + 0.4 * DeterministicMath.Sin(_simTime * 67.0 + 1.9);
            double oscRoll = 0.6 * DeterministicMath.Sin(_simTime * 47.0 + 1.1)
                + 0.4 * DeterministicMath.Sin(_simTime * 73.0 + 2.5);
            cm += shudder * oscPitch;
            rollCoef += shudder * oscRoll;
            double shudderBuffet = DeterministicMath.Clamp(s.SurfaceDamageFraction * qScale * 0.45, 0.0, 1.0);
            if (shudderBuffet > buffetIntensity)
            {
                buffetIntensity = shudderBuffet;
            }
        }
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
}
