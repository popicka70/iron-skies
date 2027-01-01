using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Aircraft;

public sealed partial class AircraftSimulator
{
    private const double BumpStopTravelFraction = 0.25;

    // Ground-contact impact and gear overload constants (ADR-0017 §1, spec 0027 phases 2-4).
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

    // Standstill tyre hold (spec 0069). The slip term alone is a viscous damper: any steady push
    // (runway grade, headwind) makes a parked aircraft creep forever. The tyre anchor adds the
    // missing spring, so the wheel grips a point until the push exceeds the friction limit.
    private const double TyreSlipGainPerMs = 8.0;
    private const double TyreAnchorGainPerM = 15.0;

    private readonly double[] _tyreAnchorM;
    private readonly int[] _tyreContactSerial;
    private int _gearForceSerial;

    /// <summary>Hydraulics integrity governing retractable gear extension/downlock (0..1; 1 = intact).</summary>
    public double GearHydraulicsIntegrity { get; private set; } = 1.0;

    /// <summary>True when landing gear is fixed or retracted legs have reached downlock (&gt; 0.95).</summary>
    public bool IsGearDownlocked => !_hasRetractableGear || _gearPosition > 0.95;

    /// <summary>True once a survivable water landing / ditching contact has occurred (Spec 0027 Phase 4).</summary>
    public bool IsDitched { get; private set; }

    /// <summary>Terrain elevation in metres MSL at the specified local ENU point (zero allocations).</summary>
    public double GroundHeightAt(double eastMeters, double northMeters) =>
        _ground.HeightAt(eastMeters, northMeters);

    /// <summary>Sets gear hydraulics integrity in <c>[0, 1]</c>; below 0.25 prevents incomplete gear from reaching downlock.</summary>
    public void SetGearHydraulicsIntegrity(double integrity) =>
        GearHydraulicsIntegrity = DeterministicMath.Clamp(integrity, 0.0, 1.0);

    private void StepGearActuator(double commandedGearDown, double dt, double travelSeconds)
    {
        if (!_hasRetractableGear)
        {
            _gearPosition = 1.0;
            return;
        }

        if (GearHydraulicsIntegrity < 0.25)
        {
            // Hydraulic pressure loss freezes retraction/extension; un-downlocked legs cap at 0.72.
            if (_gearPosition < 0.95 && commandedGearDown > _gearPosition)
            {
                double maxUnlocked = 0.72;
                double next = MoveToward(_gearPosition, commandedGearDown, dt, travelSeconds);
                _gearPosition = DeterministicMath.Min(next, maxUnlocked);
            }
            return;
        }

        _gearPosition = MoveToward(_gearPosition, commandedGearDown, dt, travelSeconds);
    }

    /// <summary>
    /// Spring-damper / oleo gear contacts against the terrain heightfield. Each leg produces a
    /// normal force and a moment, wheel steering/castering/locking, surface material modulation,
    /// limit-load structural damage, and ultimate-load strut collapse (spec 0027 phases 3-4).
    /// </summary>
    private bool ApplyGearForces(
        ref Vec3 forceBody,
        ref Vec3 momentBody,
        double brakeLeft,
        double brakeRight,
        double rudder,
        double elevatorInput,
        bool tailwheelLock,
        Quat q,
        Vec3 omega,
        Vec3 center,
        bool useCustomInertia,
        double airspeed,
        double throttle,
        bool isTakeoffRoll,
        double dt)
    {
        _gearForceSerial++;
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

        // Fast airborne early-out: when CoG is safely above max gear leg reach (+10 m margin),
        // no leg can touch the terrain; avoids 3-4 per-leg ContactAt/HeightAt calls per tick.
        if (HeightAboveSurface(State.Position) > _maxGearReachMeters + 10.0)
        {
            for (int i = 0; i < _gearLegPeakLoadN.Length; i++)
            {
                _gearLegPeakLoadN[i] = 0.0;
            }
            return false;
        }

        Vec3 omegaWorld = q.Rotate(omega);
        Vec3 centerWorld = !useCustomInertia ? Vec3.Zero : q.Rotate(center);
        Vec3 bodyForward = q.Rotate(Vec3.UnitX);
        double groundSpeedSq = State.VelocityEnu.LengthSquared;
        double groundSpeed = groundSpeedSq > 1e-12 ? DeterministicMath.Sqrt(groundSpeedSq) : 0.0;
        bool isMoving = groundSpeedSq >= 0.25;
        double effectiveStallSpeed = _contactModel.ReferenceCleanStallSpeedMs
            + (_contactModel.ReferenceFlappedStallSpeedMs - _contactModel.ReferenceCleanStallSpeedMs) * _flapPosition;
        bool fastTouchdownBounce = !isTakeoffRoll
            && throttle < 0.50
            && airspeed > FastTouchdownStallMultiplier * effectiveStallSpeed
            && LastTouchdownSinkRateMs >= 1.85
            && LastTouchdownSinkRateMs <= 3.6;
        ISurfaceMaterialQuery? materialQuery = _ground as ISurfaceMaterialQuery;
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

            SurfaceSample surface = materialQuery is not null
                ? materialQuery.SurfaceAt(point.X, point.Y)
                : new SurfaceSample(GroundSurfaceKind.Default);
            bool customSurface = surface.Kind != GroundSurfaceKind.Default;
            SurfaceMaterialProperties surfProps = customSurface
                ? SurfaceMaterialTable.Get(surface.Kind, surface.Wetness)
                : default;

            if (customSurface && !surfProps.IsWater && isMoving && surfProps.RoughnessAmplitudeM > 0.0)
            {
                double bumpRough = SurfaceMaterialTable.RoughnessOffsetMeters(
                    point.X, point.Y, surfProps.RoughnessAmplitudeM);
                penetration = DeterministicMath.Max(0.0, penetration + bumpRough);
                if (penetration <= 0.0)
                {
                    _gearLegPeakLoadN[legIndex] = 0.0;
                    continue;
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
            double normalLoad;
            if (leg.Oleo is { } oleo)
            {
                normalLoad = oleo.ComputeNormalLoadN(stepPen, travel, compressionRate, reboundMult);
            }
            else
            {
                double jounceDamping = compressionRate > 0.0
                    ? 1.0 + ramp / stopStroke
                    : reboundMult;
                normalLoad = leg.SpringNPerMeter * (stepPen + bump)
                    + engagement * jounceDamping * leg.DampingNsPerMeter * compressionRate;
            }
            if (customSurface && surfProps.IsWater)
            {
                // Buoyant support is weaker than hard ground so wheels sink deeper and create pitch-down torque.
                normalLoad *= 0.40;
            }
            if (normalLoad <= 0.0)
            {
                continue;
            }

            // Friction acts at the compressed contact, not at the buried reference point.
            rWorld += up * penetration;
            Vec3 momentArm = !useCustomInertia ? rWorld : rWorld - centerWorld;
            Vec3 velocityPoint = State.VelocityEnu + Vec3.Cross(omegaWorld, rWorld);
            Vec3 normal = up * normalLoad;

            Vec3 forward = (bodyForward - up * bodyForward.Dot(up)).NormalizedOrZero();
            if (forward.LengthSquared < 0.5)
            {
                forward = Vec3.Cross(up, q.Rotate(Vec3.UnitY)).NormalizedOrZero();
            }

            Vec3 right = Vec3.Cross(forward, up);
            ComputeWheelSteeringAndLateralFriction(
                leg, rudder, elevatorInput, tailwheelLock, groundSpeed,
                out double steer, out double legLateralFriction);
            double sinSteer = DeterministicMath.Sin(steer);
            double cosSteer = DeterministicMath.Cos(steer);
            Vec3 wheelForward = forward * cosSteer + right * sinSteer;
            Vec3 wheelRight = right * cosSteer - forward * sinSteer;
            double vForward = velocityPoint.Dot(wheelForward);
            double vLateral = velocityPoint.Dot(wheelRight);
            double longitudinal = StepTyreGrip(legIndex, vForward, dt);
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

            double rollingFriction = leg.RollingFriction;
            double brakeCoeff = 0.60;
            double softSoilDragN = 0.0;
            double hydroWheelDragN = 0.0;
            if (customSurface)
            {
                if (surfProps.IsWater)
                {
                    rollingFriction = surfProps.RollingFriction;
                    brakeCoeff = 0.0;
                    legLateralFriction *= surfProps.LateralScale;
                    // Hydrodynamic strut/wheel drag acts along travel velocity vector.
                    hydroWheelDragN = DeterministicMath.Min(State.MassKg * 12.0, 95.0 * vForward * vForward);
                    if (isMoving)
                    {
                        IsDitched = true;
                    }
                }
                else
                {
                    rollingFriction = leg.IsTailSkid
                        ? DeterministicMath.Max(leg.RollingFriction, surfProps.RollingFriction * 2.5)
                        : surfProps.RollingFriction;
                    brakeCoeff = 0.60 * surfProps.BrakingScale;
                    legLateralFriction *= surfProps.LateralScale;
                    if (surfProps.SoftSinkFactor > 0.0 && isMoving)
                    {
                        softSoilDragN = surfProps.SoftSinkFactor * 0.08 * normalLoad * DeterministicMath.Min(1.0, groundSpeed / 12.0);
                    }
                }
            }

            brakeCoeff *= Runway.Braking;
            legLateralFriction *= Runway.Braking;
            rollingFriction += Runway.AddedRolling;
            double braking = leg.Braked ? longitudinal * legBrake : 0.0;
            // Rolling resistance is not a brake demand on the friction ellipse.
            double demandSquared = braking * braking + cornering * cornering;
            double scale = demandSquared > 1.0 ? 1.0 / DeterministicMath.Sqrt(demandSquared) : 1.0;
            double dragForce = (longitudinal * rollingFriction + braking * brakeCoeff * scale) * normalLoad
                + longitudinal * (softSoilDragN + hydroWheelDragN);
            double sideForce = cornering * legLateralFriction * normalLoad * scale;

            // Strut overload, hard-landing damage, ultimate collapse, and catastrophic gear slam.
            if (isMoving && !isTerrainStep && !isTakeoffRoll && (!customSurface || !surfProps.IsWater))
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
                double strutLoadN = leg.Oleo is { } strutOleo
                    ? strutOleo.ComputeNormalLoadN(penetration, travel, effectiveRateForLoad, 1.0)
                    : leg.SpringNPerMeter * (penetration + 0.25 * bump)
                        + engagement * leg.DampingNsPerMeter * effectiveRateForLoad;
                double strutSideLoadN = DeterministicMath.Abs(cornering) * legLateralFriction * strutLoadN * scale;
                // Stationary / low-speed tail-drop settling (e.g. CreateOnGround spawn) must not
                // collapse a tailwheel or tail skid.
                bool isLowSpeedTailSettle = !leg.IsMainLeg && horizSpeedSq < 64.0 && effectiveCgSink < 4.0;
                bool catastrophicSlam = diveWithGearDown
                    || (leg.IsMainLeg && (strutLoadN >= lim.UltimateLoadN * CatastrophicGearUltimateFactor
                        || (effectiveRateForLoad >= CatastrophicGearSinkRateMs && penetration > 0.04 * travel)))
                    || (effectiveCgSink >= CatastrophicGearSinkRateMs && penetration > 0.04 * travel);
                if (catastrophicSlam)
                {
                    CollapseGearLeg(legIndex);
                    AirframeDamage.RaiseEvent(AirframeDamageEventFlags.GroundImpactHit);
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
                    bool overVertUlt = leg.IsMainLeg
                        ? ((strutLoadN >= lim.UltimateLoadN && (effectiveRateForLoad >= 4.8 || effectiveCgSink >= 4.8))
                            || strutLoadN >= lim.UltimateLoadN * 1.25
                            || (penetration > 1.35 * travel && effectiveRateForLoad >= 5.5))
                        : (strutLoadN >= lim.UltimateLoadN && effectiveCgSink >= 5.5);
                    if (overVertUlt || overSideUlt || overVle)
                    {
                        CollapseGearLeg(legIndex);
                        AirframeDamage.RaiseEvent(AirframeDamageEventFlags.GroundImpactHit);
                        double collapseLoss = Definition.StructuralHealth * (leg.IsMainLeg ? 0.14 : 0.08);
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
                        if (limitLoss > 0.25)
                        {
                            AirframeDamage.RaiseEvent(AirframeDamageEventFlags.GroundImpactHit);
                        }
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
    /// Signed share [-1, 1] of the available longitudinal friction. Saturates at walking pace
    /// (plain Coulomb friction); near standstill the integrated tyre anchor holds the wheel still.
    /// </summary>
    private double StepTyreGrip(int legIndex, double vForward, double dt)
    {
        bool continuous = _tyreContactSerial[legIndex] == _gearForceSerial - 1;
        _tyreContactSerial[legIndex] = _gearForceSerial;
        const double maxAnchorM = 1.0 / TyreAnchorGainPerM;
        double anchor = DeterministicMath.Clamp(
            (continuous ? _tyreAnchorM[legIndex] : 0.0) + vForward * dt, -maxAnchorM, maxAnchorM);
        _tyreAnchorM[legIndex] = anchor;
        return DeterministicMath.Clamp(
            -vForward * TyreSlipGainPerMs - anchor * TyreAnchorGainPerM, -1.0, 1.0);
    }

    private static void ComputeWheelSteeringAndLateralFriction(
        GearLeg leg,
        double rudder,
        double elevatorInput,
        bool tailwheelLock,
        double groundSpeedMs,
        out double steerRad,
        out double lateralFriction)
    {
        lateralFriction = leg.LateralFriction;
        switch (leg.WheelMode)
        {
            case WheelMode.Legacy:
                steerRad = leg.Steerable
                    ? DeterministicMath.Sign(leg.ContactBody.X) * rudder * 0.6
                    : 0.0;
                return;

            case WheelMode.Steered:
            {
                double maxSteerRad = (leg.MaxSteerDeg > 0.0 ? leg.MaxSteerDeg : 6.0) * DeterministicMath.DegToRad;
                double fade = DeterministicMath.Clamp(1.0 - groundSpeedMs / 40.0, 0.25, 1.0);
                steerRad = DeterministicMath.Sign(leg.ContactBody.X) * rudder * maxSteerRad * fade;
                return;
            }

            case WheelMode.Castering:
                steerRad = 0.0;
                lateralFriction = leg.CasterSwivelFriction;
                return;

            case WheelMode.Lockable:
            {
                bool locked = tailwheelLock || elevatorInput < -0.35;
                if (locked)
                {
                    steerRad = 0.0;
                    return;
                }
                if (groundSpeedMs < 10.0)
                {
                    double maxSteerRad = (leg.MaxSteerDeg > 0.0 ? leg.MaxSteerDeg : 6.0) * DeterministicMath.DegToRad;
                    steerRad = DeterministicMath.Sign(leg.ContactBody.X) * rudder * maxSteerRad;
                }
                else
                {
                    steerRad = 0.0;
                    lateralFriction = leg.CasterSwivelFriction;
                }
                return;
            }

            default:
                steerRad = 0.0;
                return;
        }
    }

    /// <summary>
    /// Evaluates airframe structure contacts (belly keel, aft keel, nose, wingtips and
    /// propeller blade tips) against the terrain or water when CoG AGL is below the aircraft's
    /// bounding radius. Zero allocations in <see cref="Step"/> (spec 0027 phases 2 and 4).
    /// </summary>
    private bool ApplyAirframeContacts(
        ref Vec3 forceBody, ref Vec3 momentBody, Quat q, Vec3 omega, Vec3 center, bool useCustomInertia, double dt, bool gearOnGround)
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
        Vec3 centerWorld = !useCustomInertia ? Vec3.Zero : q.Rotate(center);
        Vec3 bodyForward = q.Rotate(Vec3.UnitX);
        Vec3 bodyUp = -q.Rotate(Vec3.UnitZ);
        double speedSq = State.VelocityEnu.LengthSquared;
        double speed = speedSq > 1e-12 ? DeterministicMath.Sqrt(speedSq) : 0.0;
        bool isMoving = speed >= 0.5;
        ISurfaceMaterialQuery? materialQuery = _ground as ISurfaceMaterialQuery;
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

            SurfaceSample surface = materialQuery is not null
                ? materialQuery.SurfaceAt(point.X, point.Y)
                : new SurfaceSample(GroundSurfaceKind.Default);
            bool customSurface = surface.Kind != GroundSurfaceKind.Default;
            SurfaceMaterialProperties surfProps = customSurface
                ? SurfaceMaterialTable.Get(surface.Kind, surface.Wetness)
                : default;
            bool isWater = customSurface && surfProps.IsWater;

            Vec3 velocityPoint = State.VelocityEnu + Vec3.Cross(omegaWorld, rWorld);
            double closingSpeedNormal = -velocityPoint.Dot(up);
            double uprightDot = bodyUp.Dot(up);
            double noseDiveSin = -bodyForward.Dot(up);
            bool isWingtip = pt.Kind == AirframeContactKind.WingtipLeft
                || pt.Kind == AirframeContactKind.WingtipRight;

            // Blade tips are not airframe structure: a fast blade-tip contact is a prop strike
            // (handled below), never a fatal impact.
            if (isMoving && pt.Kind != AirframeContactKind.Propeller)
            {
                bool fatalImpact = closingSpeedNormal >= FatalNormalClosingSpeedMs
                    || (noseDiveSin > FatalNoseDiveSin && speed > FatalNoseDiveMinSpeedMs)
                    || (uprightDot < FatalInvertedUprightDot && speed > FatalInvertedMinSpeedMs)
                    || (isWingtip && (closingSpeedNormal >= FatalWingtipClosingSpeedMs
                        || (uprightDot < FatalWingtipCartwheelUprightDot && speed > FatalWingtipCartwheelMinSpeedMs)));
                if (fatalImpact)
                {
                    AirframeDamage.RaiseEvent(isWater
                        ? AirframeDamageEventFlags.WaterImpactHit
                        : AirframeDamageEventFlags.GroundImpactHit);
                    MarkCrashed(State.Position, isWater ? CrashCause.Water : CrashCause.Terrain);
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
                if (intactGearUpright && !isWater)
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
                    AirframeDamage.RaiseEvent(isWater
                        ? AirframeDamageEventFlags.WaterImpactHit
                        : AirframeDamageEventFlags.GroundImpactHit);
                    Damage.Update(Health, Definition.StructuralHealth, GroundContactDamage);
                    if (Health <= 0.0)
                    {
                        MarkCrashed(State.Position, isWater ? CrashCause.Water : CrashCause.Terrain);
                        return true;
                    }
                }
                continue;
            }

            double normalLoad;
            if (isWater)
            {
                // Buoyant/planing support prevents concrete-like bounce during survivable water ditching.
                IsDitched = true;
                double hydroSpring = pt.SpringNPerMeter * 0.45 * penetration;
                double hydroDamp = pt.DampingNsPerMeter * 1.80 * closingSpeedNormal;
                normalLoad = DeterministicMath.Max(0.0, hydroSpring + hydroDamp);
            }
            else
            {
                double engagement = DeterministicMath.Min(penetration / 0.02, 1.0);
                normalLoad = pt.SpringNPerMeter * penetration
                    + engagement * pt.DampingNsPerMeter * closingSpeedNormal;
            }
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
            Vec3 momentArm = !useCustomInertia ? rContact : rContact - centerWorld;
            Vec3 vTang = velocityPoint - up * velocityPoint.Dot(up);
            double vTangSpeed = vTang.Length;
            double frictionScale = DeterministicMath.Min(vTangSpeed / 0.5, 1.0);
            double effectiveSkidFriction = customSurface ? surfProps.SkidFriction : pt.SkidFriction;
            double extraHydroDrag = isWater ? DeterministicMath.Min(State.MassKg * 14.0, 22.0 * vTangSpeed * vTangSpeed) : 0.0;
            Vec3 frictionForce = vTangSpeed > 1e-6
                ? vTang * (-((effectiveSkidFriction * normalLoad * frictionScale) + extraHydroDrag) / vTangSpeed)
                : Vec3.Zero;

            Vec3 totalForce = up * normalLoad + frictionForce;
            forceBody += q.InverseRotate(totalForce);
            momentBody += q.InverseRotate(Vec3.Cross(momentArm, totalForce));

            if (isMoving)
            {
                double skidEnergy = effectiveSkidFriction * normalLoad * vTangSpeed * dt;
                double massRef = DeterministicMath.Max(100.0, State.MassKg) * 1012.5;
                double damageMult = isWingtip ? 0.55 : (isWater ? 0.16 : 0.30);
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
                    if (healthLoss > 0.15)
                    {
                        AirframeDamage.RaiseEvent(isWater
                            ? AirframeDamageEventFlags.WaterImpactHit
                            : AirframeDamageEventFlags.GroundImpactHit);
                    }
                    Damage.Update(Health, Definition.StructuralHealth, GroundContactDamage);
                    if (Health <= 0.0)
                    {
                        MarkCrashed(State.Position, isWater ? CrashCause.Water : CrashCause.Terrain);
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

    private double HeightAboveSurface(Vec3 point)
    {
        if (_hasStepAgl && point == _stepAglPosition)
        {
            return _stepAglValue;
        }

        double agl = _ground is ICurvedGroundSurface curved
            ? -curved.ContactAt(point).DepthAt(point)
            : point.Z - _ground.HeightAt(point.X, point.Y);
        if (point == State.Position)
        {
            _hasStepAgl = true;
            _stepAglPosition = point;
            _stepAglValue = agl;
        }

        return agl;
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
        double bodyDepth = _ground.HeightAt(State.Position.X, State.Position.Y) - State.Position.Z;
        bool checkLegs = (externalPose || -bodyDepth <= _maxGearReachMeters + 10.0)
            && (_gearPosition > 0.95 || _hasFixedGear)
            && State.Orientation.Rotate(Vec3.UnitZ).Z < 0.0;
        if (checkLegs)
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

        if (bodyDepth > DeterministicMath.Max(0.0, previousPosition.Z - State.Position.Z))
        {
            bool isWaterBody = _ground is ISurfaceMaterialQuery matQuery
                && matQuery.SurfaceAt(State.Position.X, State.Position.Y).Kind == GroundSurfaceKind.Water;
            if (!externalPose && -State.VelocityEnu.Z >= FatalNormalClosingSpeedMs
                && State.VelocityEnu.LengthSquared > FatalInvertedMinSpeedMs * FatalInvertedMinSpeedMs)
            {
                AirframeDamage.RaiseEvent(isWaterBody
                    ? AirframeDamageEventFlags.WaterImpactHit
                    : AirframeDamageEventFlags.GroundImpactHit);
                MarkCrashed(State.Position + Vec3.UnitZ * bodyDepth, isWaterBody ? CrashCause.Water : CrashCause.Terrain);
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
            _hasStepAgl = false;
        }
        else
        {
            _hasStepAgl = true;
            _stepAglPosition = State.Position;
            _stepAglValue = -bodyDepth;
        }
    }

    private void PreventCurvedTunnel(ICurvedGroundSurface ground, Vec3 previousPosition,
        Quat previousOrientation, bool externalPose)
    {
        GroundContact body = ground.ContactAt(State.Position);
        Vec3 normal = body.Normal;
        double bodyDepth = body.DepthAt(State.Position);
        double correction = 0;
        bool checkLegs = (externalPose || -bodyDepth <= _maxGearReachMeters + 10.0)
            && (_gearPosition > 0.95 || _hasFixedGear)
            && State.Orientation.Rotate(Vec3.UnitZ).Dot(normal) < 0;
        if (checkLegs)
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

        if (bodyDepth > DeterministicMath.Max(0.0, (previousPosition - State.Position).Dot(body.Normal)))
        {
            double inwardSpeed = State.VelocityEnu.Dot(body.Normal);
            bool isWaterBody = _ground is ISurfaceMaterialQuery matQuery
                && matQuery.SurfaceAt(State.Position.X, State.Position.Y).Kind == GroundSurfaceKind.Water;
            if (!externalPose && -inwardSpeed >= FatalNormalClosingSpeedMs
                && State.VelocityEnu.LengthSquared > FatalInvertedMinSpeedMs * FatalInvertedMinSpeedMs)
            {
                AirframeDamage.RaiseEvent(isWaterBody
                    ? AirframeDamageEventFlags.WaterImpactHit
                    : AirframeDamageEventFlags.GroundImpactHit);
                MarkCrashed(State.Position + body.Normal * bodyDepth, isWaterBody ? CrashCause.Water : CrashCause.Terrain);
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
            _hasStepAgl = false;
        }
        else
        {
            _hasStepAgl = true;
            _stepAglPosition = State.Position;
            _stepAglValue = -bodyDepth;
        }
    }
}
