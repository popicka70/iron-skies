using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Combat;

public sealed partial class GunnerSystem
{
    /// <summary>Capacity of the fixed-size observational gunner impact ring buffer.</summary>
    public const int MaxImpactEvents = 256;

    private readonly ProjectileImpactEvent[] _impacts = new ProjectileImpactEvent[MaxImpactEvents];
    private int _impactCount;
    private long _impactTotal;

    private sealed partial class MountState
    {
        public double MeanDragFactor;
    }

    private sealed partial class ProjectileSlot
    {
        public double DragFactorM2PerKg;
        public TracerColorKind TracerColor;
        public double TracerIgnitionDelaySeconds;
        public double TracerBurnSeconds;
        public double SelfDestructSeconds;
    }

    /// <summary>Number of observational gunner impacts retained in the ring buffer.</summary>
    public int ImpactEventCount => _impactCount;

    /// <summary>Monotonic total count of gunner impacts recorded since construction.</summary>
    public long ImpactEventTotal => _impactTotal;

    /// <summary>Returns the <paramref name="index"/>-th retained gunner impact event (oldest = 0).</summary>
    public ProjectileImpactEvent ImpactEventAt(int index)
    {
        if ((uint)index >= (uint)_impactCount)
        {
            throw new ArgumentOutOfRangeException(nameof(index));
        }

        long oldest = _impactTotal - _impactCount;
        return _impacts[(int)((oldest + index) % MaxImpactEvents)];
    }

    /// <summary>Retrieves the observational impact event for monotonic <paramref name="sequence"/> (0 B alloc).</summary>
    public bool TryGetImpactEvent(long sequence, out ProjectileImpactEvent impact)
    {
        long oldest = _impactTotal - _impactCount;
        if (sequence < oldest || sequence >= _impactTotal)
        {
            impact = default;
            return false;
        }

        impact = _impacts[(int)(sequence % MaxImpactEvents)];
        return true;
    }

    /// <summary>True when mount <paramref name="index"/> fires a loaded belt from <c>ammunition.json</c>.</summary>
    public bool MountHasBelt(int index) =>
        (uint)index < (uint)_mounts.Length && _mounts[index].Belt is not null;

    /// <summary>
    /// Zero-allocation read-only pool-slot accessor exposing tracer, burnout, and caliber
    /// metadata alongside kinematics for calibrated tracer rendering (Spec 0092 / Spec 0093).
    /// </summary>
    public bool TryGetProjectileBallistics(
        int slot,
        out int id,
        out Vec3 position,
        out Vec3 velocity,
        out double age,
        out double caliberMm,
        out TracerColorKind tracerColor,
        out double tracerIgnitionDelaySeconds,
        out double tracerBurnSeconds)
    {
        ProjectileSlot p = _pool[slot];
        id = p.Id;
        position = p.Position;
        velocity = p.Velocity;
        age = p.Age;
        caliberMm = p.CaliberMm;
        tracerColor = p.TracerColor;
        tracerIgnitionDelaySeconds = p.TracerIgnitionDelaySeconds;
        tracerBurnSeconds = p.TracerBurnSeconds;
        return p.Active;
    }

    /// <summary>
    /// Steps defensive gunners and in-flight projectiles with deterministic ISA quadratic drag,
    /// wind, and aerodynamic/G-load environment (Spec 0095). Allocates zero bytes.
    /// </summary>
    public void Step(
        Quat orientation, Vec3 position, Vec3 velocity,
        IGroundSurface ground, double dt, ICombatFrame? frame, Vec3 windVelocityEnu,
        double dynamicPressurePa, double indicatedAirspeedMs, double loadFactorG)
    {
        SetFlightEnvironment(dynamicPressurePa, indicatedAirspeedMs, loadFactorG);
        Step(orientation, position, velocity, ground, dt, frame, windVelocityEnu);
    }

    /// <summary>
    /// Steps defensive gunners and in-flight projectiles with deterministic ISA quadratic drag
    /// and wind (Spec 0092 Step 3). Allocates zero bytes.
    /// </summary>
    public void Step(
        Quat orientation, Vec3 position, Vec3 velocity,
        IGroundSurface ground, double dt, ICombatFrame? frame, Vec3 windVelocityEnu)
    {
        _hitCount = 0;
        for (int i = 0; i < _mounts.Length; i++)
        {
            StepMount(i, _mounts[i], orientation, position, velocity, dt, frame, windVelocityEnu);
        }

        Vec3 windWorld = frame?.ToWorldVector(windVelocityEnu) ?? windVelocityEnu;
        StepProjectilesWithBallistics(ground, dt, frame, windWorld);
    }

    private static void InitMountBallistics(MountState m)
    {
        m.MeanDragFactor = m.Def.Gun.DragFactorM2PerKg > 0.0
            ? m.Def.Gun.DragFactorM2PerKg
            : WeaponSystem.ComputeBeltMeanDrag(m.Belt);
    }

    private static void AssignSlotBallistics(
        ProjectileSlot slot, MountState m, AmmunitionDefinition? round)
    {
        if (round is not null)
        {
            slot.DragFactorM2PerKg = m.Def.Gun.DragFactorM2PerKg > 0.0
                ? m.Def.Gun.DragFactorM2PerKg
                : round.DragFactorM2PerKg;
            slot.TracerColor = round.TracerColor;
            slot.TracerIgnitionDelaySeconds = round.TracerIgnitionDelaySeconds;
            slot.TracerBurnSeconds = round.TracerBurnSeconds;
            slot.SelfDestructSeconds = round.SelfDestructSeconds;
        }
        else
        {
            slot.DragFactorM2PerKg = m.Def.Gun.DragFactorM2PerKg;
            slot.TracerColor = TracerColorKind.None;
            slot.TracerIgnitionDelaySeconds = 0.0;
            slot.TracerBurnSeconds = 0.0;
            slot.SelfDestructSeconds = 0.0;
        }
    }

    private void StepProjectilesWithBallistics(
        IGroundSurface ground, double dt, ICombatFrame? frame, Vec3 windWorld)
    {
        IGroundSurfaceBounds? groundBounds = frame is null ? ground as IGroundSurfaceBounds : null;
        for (int i = 0; i < MaxProjectiles; i++)
        {
            ProjectileSlot p = _pool[i];
            if (!p.Active)
            {
                continue;
            }

            p.Age += dt;
            if (p.Age > ProjectileLifetimeSeconds)
            {
                p.Active = false;
                _activeCount--;
                continue;
            }

            if (p.SelfDestructSeconds > 0.0 && p.Age >= p.SelfDestructSeconds)
            {
                RecordImpact(p.Position, p.Velocity, p, ProjectileImpactKind.Airburst);
                p.Active = false;
                _activeCount--;
                continue;
            }

            Vec3 previous = p.Position;
            double altM;
            Vec3 baseAccel;
            if (frame is null)
            {
                altM = previous.Z;
                baseAccel = new Vec3(0.0, 0.0, -Isa.Gravity);
            }
            else
            {
                baseAccel = frame.Acceleration(previous, p.Velocity, out altM);
            }

            if (p.DragFactorM2PerKg > 0.0)
            {
                Vec3 vRel = p.Velocity - windWorld;
                double speedRel = vRel.Length;
                if (speedRel > 0.1)
                {
                    double rho = Isa.Density(altM);
                    baseAccel -= vRel * (0.5 * rho * p.DragFactorM2PerKg * speedRel);
                }
            }

            p.Velocity += baseAccel * dt;
            p.Position += p.Velocity * dt;

            if (frame is null)
            {
                if (groundBounds is null
                    || p.Position.Z <= groundBounds.UpperBoundHeightAt(p.Position.X, p.Position.Y))
                {
                    double groundZ = ground.HeightAt(p.Position.X, p.Position.Y);
                    if (p.Position.Z <= groundZ)
                    {
                        Vec3 surfacePos = InterpolateGroundImpact(previous, p.Position, groundZ);
                        RecordImpact(surfacePos, p.Velocity, p, ProjectileImpactKind.Ground);
                        p.Active = false;
                        _activeCount--;
                        continue;
                    }
                }
            }
            else if (frame.TryGroundContact(p.Position, out Vec3 contact))
            {
                RecordImpact(contact, p.Velocity, p, ProjectileImpactKind.Ground);
                p.Active = false;
                _activeCount--;
                continue;
            }

            // Projectiles once fired never discriminate friend or foe.
            bool hit = TryHitTargetList(_targets, p, previous)
                || TryHitTargetList(_friendlyTargets, p, previous);

            if (hit)
            {
                p.Active = false;
                _activeCount--;
            }
        }
    }

    private void RecordImpact(
        Vec3 position, Vec3 velocity, ProjectileSlot slot, ProjectileImpactKind kind)
    {
        bool explosive = slot.ExplosiveMassKg > 0.0;
        bool incendiary = slot.Incendiary || slot.Kind == AmmunitionKind.Incendiary;
        _impacts[(int)(_impactTotal % MaxImpactEvents)] = new ProjectileImpactEvent(
            position,
            velocity,
            slot.CaliberMm,
            explosive,
            kind,
            slot.Kind,
            incendiary,
            slot.ExplosiveMassKg,
            slot.BlastRadiusM);
        _impactTotal++;
        if (_impactCount < MaxImpactEvents)
        {
            _impactCount++;
        }
    }

    private static Vec3 InterpolateGroundImpact(Vec3 previous, Vec3 current, double groundZ)
    {
        double dz = previous.Z - current.Z;
        if (dz > 1e-9 && previous.Z >= groundZ)
        {
            double t = DeterministicMath.Clamp((previous.Z - groundZ) / dz, 0.0, 1.0);
            return new Vec3(
                previous.X + (current.X - previous.X) * t,
                previous.Y + (current.Y - previous.Y) * t,
                groundZ);
        }

        return new Vec3(current.X, current.Y, groundZ);
    }

    /// <summary>
    /// Drag- and wind-aware iterative intercept (lead) solver (Spec 0092 Step 3).
    /// Reduces cleanly to the vacuum lead solver when <paramref name="dragFactorM2PerKg"/> is zero.
    /// </summary>
    public static Vec3 ComputeLead(
        Vec3 muzzle,
        Vec3 shooterVelocity,
        Vec3 targetPosition,
        Vec3 targetVelocity,
        double muzzleSpeed,
        double dragFactorM2PerKg,
        double altitudeMeters,
        Vec3 windVelocity,
        out double timeOfFlight)
    {
        double v0 = DeterministicMath.Max(muzzleSpeed, 50.0);
        if (dragFactorM2PerKg <= 0.0)
        {
            return ComputeLead(muzzle, shooterVelocity, targetPosition, targetVelocity, v0, out timeOfFlight);
        }

        double rho = Isa.Sample(altitudeMeters).DensityKgM3;
        double c = 0.5 * rho * dragFactorM2PerKg;
        if (c <= 1e-12)
        {
            return ComputeLead(muzzle, shooterVelocity, targetPosition, targetVelocity, v0, out timeOfFlight);
        }

        Vec3 relToTarget = targetPosition - muzzle;
        double t = DeterministicMath.Max(1e-3, relToTarget.Length / v0);
        Vec3 uDir = relToTarget.NormalizedOrZero();
        if (uDir.LengthSquared < 0.5)
        {
            uDir = Vec3.UnitX;
        }

        Vec3 shooterRelAir = shooterVelocity - windVelocity;
        for (int i = 0; i < 6; i++)
        {
            Vec3 aim = targetPosition + targetVelocity * t;
            Vec3 vRel0Vec = shooterRelAir + uDir * v0;
            double vRel0 = DeterministicMath.Max(50.0, vRel0Vec.Length);
            double cv = c * vRel0;
            double u = cv * t;
            double lnTerm = DeterministicMath.Log(1.0 + u);
            double tEff = u > 1e-6 ? lnTerm / cv : t;
            double drop = u > 1e-5
                ? (Isa.Gravity / (cv * cv)) * (0.25 * u * u + 0.5 * u - 0.5 * lnTerm)
                : 0.5 * Isa.Gravity * t * t;

            Vec3 r = (aim - muzzle - windVelocity * t) - shooterRelAir * tEff;
            r = new Vec3(r.X, r.Y, r.Z + drop);
            double rLen = r.Length;
            if (rLen < 1e-6)
            {
                break;
            }

            uDir = r * (1.0 / rLen);
            double expArg = DeterministicMath.Clamp(cv * (rLen / v0), 0.0, 4.0);
            double newT = (DeterministicMath.Exp(expArg) - 1.0) / cv;
            t = DeterministicMath.Clamp(newT, 1e-3, ProjectileLifetimeSeconds);
        }

        timeOfFlight = t;
        return uDir;
    }
}
