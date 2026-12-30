using System;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Combat;

/// <summary>Physical flight/detonation class of an airborne AAA projectile (Spec 0161 / ADR-0069).</summary>
public enum AaaProjectileKind : byte
{
    HeavyTimed = 0,
    HeavyVt = 1,
    LightImpact = 2,
    LightSelfDestruct = 3,
}

/// <summary>Read-only zero-alloc snapshot of one airborne AAA shell (for visuals, net, and tests).</summary>
public readonly record struct AaaProjectileSnapshot(
    ushort SiteId,
    byte UnitIndex,
    AaaFaction Faction,
    AaaProjectileKind Kind,
    Vec3 Position,
    Vec3 Velocity,
    Vec3 PlannedBurstPosition,
    double AgeSec,
    double FuzeTimeSec,
    double TracerBurnSec,
    double CaliberMm);

/// <summary>
/// Fixed-capacity (<c>1,024</c>), engine-free, deterministic, zero-allocation 3-DOF atmospheric
/// AAA projectile integrator (Spec 0161 / ADR-0069 Pillar 1).
/// Uses hot/cold struct-of-arrays splitting so 1,024 live projectiles integrate in &lt;= 0.25 ms/tick
/// while resolving terrain impact, swept-segment 32-part OBB direct hits, date-gated Allied VT
/// proximity PCA triggers, detonation-time clockwork airbursts, and *Zerleger* self-destruct puffs.
/// </summary>
public sealed class AaaProjectilePool
{
    public const int MaxProjectiles = 1024;
    public const double MaxSubStepSec = 0.05;
    private const double BroadPhaseMarginM = 22.0;

    // Fallback bounding box half-extents (body frame: +X forward, +Y right, +Z down) for lightweight targets without OBBs.
    private static readonly Vec3 FallbackFighterHalfExtents = new(4.5, 5.2, 1.4);

    // Hot integration data kept compact (80 bytes) to minimize L1/L2 bandwidth during 1,024-shell ticks.
    private struct HotSlot
    {
        public Vec3 Position;
        public Vec3 Velocity;
        public double AgeSec;
        public double DetonateTimeSec; // FuzeTimeSec for heavy, SelfDestructSec for LightSelfDestruct, 0 otherwise
        public double DragAreaOver2Mass;
        public double GunAltitudeM;
        public AaaProjectileKind Kind;
        public bool Active;
        public bool VtWillFunction;
    }

    // Cold metadata touched only on spawn, snapshot, direct hit, or detonation.
    private struct ColdSlot
    {
        public Vec3 PlannedBurstPosition;
        public double MuzzleSpeedMs;
        public double FuzeTimeSec;
        public double MinFuzeSec;
        public double SelfDestructSec;
        public double TracerBurnSec;
        public double CaliberMm;
        public double ShellMassKg;
        public double ExplosiveMassKg;
        public double DirectDamage;
        public ushort SiteId;
        public byte UnitIndex;
        public AaaFaction Faction;
        public byte Seed;
    }

    private readonly HotSlot[] _hot = new HotSlot[MaxProjectiles];
    private readonly ColdSlot[] _cold = new ColdSlot[MaxProjectiles];
    private readonly Projectile _scratchProjectile = new();
    private int _spawnCursor;
    private int _activeCount;

    public int ActiveCount => _activeCount;

    /// <summary>Attempts to read the airborne projectile at <paramref name="slotIndex"/> (0 B alloc).</summary>
    public bool TryGetSnapshot(int slotIndex, out AaaProjectileSnapshot snapshot)
    {
        if ((uint)slotIndex < MaxProjectiles && _hot[slotIndex].Active)
        {
            ref readonly HotSlot h = ref _hot[slotIndex];
            ref readonly ColdSlot c = ref _cold[slotIndex];
            snapshot = new AaaProjectileSnapshot(
                c.SiteId,
                c.UnitIndex,
                c.Faction,
                h.Kind,
                h.Position,
                h.Velocity,
                c.PlannedBurstPosition,
                h.AgeSec,
                c.FuzeTimeSec,
                c.TracerBurnSec,
                c.CaliberMm);
            return true;
        }

        snapshot = default;
        return false;
    }

    /// <summary>Spawns one live 3-DOF AAA projectile into the fixed ring buffer (0 B alloc).</summary>
    public void Spawn(
        ushort siteId,
        byte unitIndex,
        AaaFaction faction,
        AaaProjectileKind kind,
        Vec3 muzzlePosition,
        Vec3 launchVelocity,
        Vec3 plannedBurstPosition,
        double muzzleSpeedMs,
        double fuzeTimeSec,
        double minFuzeSec,
        double selfDestructSec,
        double tracerBurnSec,
        double caliberMm,
        double shellMassKg,
        double explosiveMassKg,
        double dragAreaOver2Mass,
        double directDamage,
        double gunAltitudeM,
        bool vtWillFunction,
        byte seed)
    {
        int chosen = -1;
        if (_activeCount < MaxProjectiles)
        {
            for (int probe = 0; probe < MaxProjectiles; probe++)
            {
                int idx = (_spawnCursor + probe) & (MaxProjectiles - 1);
                if (!_hot[idx].Active)
                {
                    chosen = idx;
                    _spawnCursor = (idx + 1) & (MaxProjectiles - 1);
                    _activeCount++;
                    break;
                }
            }
        }

        if (chosen < 0)
        {
            chosen = _spawnCursor;
            _spawnCursor = (_spawnCursor + 1) & (MaxProjectiles - 1);
        }

        bool isHeavy = kind is AaaProjectileKind.HeavyTimed or AaaProjectileKind.HeavyVt;
        _hot[chosen] = new HotSlot
        {
            Position = muzzlePosition,
            Velocity = launchVelocity,
            AgeSec = 0.0,
            DetonateTimeSec = isHeavy ? fuzeTimeSec : (kind == AaaProjectileKind.LightSelfDestruct ? selfDestructSec : 0.0),
            DragAreaOver2Mass = dragAreaOver2Mass,
            GunAltitudeM = gunAltitudeM,
            Kind = kind,
            Active = true,
            VtWillFunction = vtWillFunction,
        };

        _cold[chosen] = new ColdSlot
        {
            PlannedBurstPosition = plannedBurstPosition,
            MuzzleSpeedMs = muzzleSpeedMs,
            FuzeTimeSec = fuzeTimeSec,
            MinFuzeSec = minFuzeSec,
            SelfDestructSec = selfDestructSec,
            TracerBurnSec = tracerBurnSec,
            CaliberMm = caliberMm,
            ShellMassKg = shellMassKg,
            ExplosiveMassKg = explosiveMassKg,
            DirectDamage = directDamage,
            SiteId = siteId,
            UnitIndex = unitIndex,
            Faction = faction,
            Seed = seed,
        };
    }

    /// <summary>
    /// Integrates all active projectiles by <paramref name="dt"/> (sub-stepping at &lt;= 0.05 s),
    /// resolving terrain impact, swept-segment OBB direct hits, VT PCA triggers, timed-fuze bursts,
    /// and *Zerleger* self-destructs with zero managed heap allocations.
    /// </summary>
    public void Step(
        double dt,
        ReadOnlySpan<AaaAircraftTarget> targets,
        Vec3 surfaceWindEnu,
        IAaaTerrainLosQuery? terrainLos,
        ref DeterministicRandom rng,
        Span<AaaFireRecord> fireOut,
        ref int fireCount,
        Span<AaaAirframeDamageEvent> damageOut,
        ref int damageCount)
    {
        if (!double.IsFinite(dt) || dt <= 0.0 || _activeCount <= 0)
        {
            return;
        }

        int subSteps = dt <= MaxSubStepSec
            ? 1
            : System.Math.Max(1, (int)DeterministicMath.Floor(dt / MaxSubStepSec + 0.999999999));
        double subDt = dt / subSteps;
        int targetCount = targets.Length;
        HotSlot[] hotArr = _hot;
        bool hasTerrain = terrainLos is not null;

        for (int step = 0; step < subSteps && _activeCount > 0; step++)
        {
            double stepTimeOffset = step * subDt;
            for (int i = 0; i < MaxProjectiles; i++)
            {
                ref HotSlot p = ref hotArr[i];
                if (!p.Active)
                {
                    continue;
                }

                Vec3 prevPos = p.Position;
                double prevAge = p.AgeSec;
                AaaBallisticsTable.StepRk23D(
                    ref p.Position,
                    ref p.Velocity,
                    surfaceWindEnu,
                    p.GunAltitudeM,
                    p.DragAreaOver2Mass,
                    subDt);
                double nextAge = prevAge + subDt;
                p.AgeSec = nextAge;

                AaaProjectileKind kind = p.Kind;
                bool isHeavy = kind <= AaaProjectileKind.HeavyVt;
                bool detonateNow = p.DetonateTimeSec > 0.0 && nextAge >= p.DetonateTimeSec;
                Vec3 endPos = p.Position;
                if (detonateNow)
                {
                    double frac = DeterministicMath.Clamp((p.DetonateTimeSec - prevAge) / subDt, 0.0, 1.0);
                    endPos = prevPos + (p.Position - prevPos) * frac;
                }

                // 1. Terrain / ground impact check.
                if ((endPos.Z <= p.GunAltitudeM && p.Velocity.Z < 0.0 && prevAge > 0.05)
                    || (hasTerrain && !terrainLos!.IsLineClear(prevPos, endPos)))
                {
                    p.Active = false;
                    _activeCount--;
                    continue;
                }

                // 2. Fast inline broad-phase check before touching cold data or narrow-phase OBBs.
                if (targetCount > 0)
                {
                    double midX = (prevPos.X + endPos.X) * 0.5;
                    double midY = (prevPos.Y + endPos.Y) * 0.5;
                    double midZ = (prevPos.Z + endPos.Z) * 0.5;
                    double sx = endPos.X - prevPos.X;
                    double sy = endPos.Y - prevPos.Y;
                    double sz = endPos.Z - prevPos.Z;
                    double broadRSq = 0.5 * (sx * sx + sy * sy + sz * sz) + 2.0 * BroadPhaseMarginM * BroadPhaseMarginM;

                    bool anyNear = false;
                    for (int t = 0; t < targetCount; t++)
                    {
                        ref readonly AaaAircraftTarget tgt = ref targets[t];
                        double dx = tgt.Position.X + tgt.Velocity.X * stepTimeOffset - midX;
                        double dy = tgt.Position.Y + tgt.Velocity.Y * stepTimeOffset - midY;
                        double dz = tgt.Position.Z + tgt.Velocity.Z * stepTimeOffset - midZ;
                        if (dx * dx + dy * dy + dz * dz <= broadRSq)
                        {
                            anyNear = true;
                            break;
                        }
                    }

                    if (anyNear)
                    {
                        ref readonly ColdSlot c = ref _cold[i];
                        if (TryResolveDirectHit(
                                in p, in c, prevPos, endPos, targets, stepTimeOffset, ref rng, damageOut, ref damageCount))
                        {
                            p.Active = false;
                            _activeCount--;
                            continue;
                        }

                        // 3. Allied date/theatre-gated VT proximity Doppler PCA trigger.
                        if (kind == AaaProjectileKind.HeavyVt
                            && p.VtWillFunction
                            && nextAge >= c.MinFuzeSec
                            && (endPos.Z - p.GunAltitudeM) >= AaaFuzePolicy.VtMinAglMeters
                            && TryTriggerVtProximity(in c, prevPos, endPos, targets, stepTimeOffset, out Vec3 vtBurstPos))
                        {
                            DetonateAirburst(
                                in p, in c, vtBurstPos, AaaFireEventKind.HeavyAirburst,
                                targets, stepTimeOffset, ref rng, fireOut, ref fireCount, damageOut, ref damageCount);
                            p.Active = false;
                            _activeCount--;
                            continue;
                        }
                    }
                }

                // 4 & 5. Mechanical clockwork timed-fuze detonation or light Zerleger self-destruct.
                if (detonateNow)
                {
                    ref readonly ColdSlot c = ref _cold[i];
                    AaaFireEventKind evtKind = isHeavy
                        ? AaaFireEventKind.HeavyAirburst
                        : AaaFireEventKind.LightSelfDestruct;
                    DetonateAirburst(
                        in p, in c, endPos, evtKind,
                        targets, stepTimeOffset, ref rng, fireOut, ref fireCount, damageOut, ref damageCount);
                    p.Active = false;
                    _activeCount--;
                    continue;
                }

                // 6. Hard lifetime cap.
                if (nextAge >= (isHeavy ? 55.0 : 14.0))
                {
                    p.Active = false;
                    _activeCount--;
                }
            }
        }
    }

    private bool TryResolveDirectHit(
        in HotSlot p,
        in ColdSlot c,
        Vec3 segStart,
        Vec3 segEnd,
        ReadOnlySpan<AaaAircraftTarget> targets,
        double stepTimeOffset,
        ref DeterministicRandom rng,
        Span<AaaAirframeDamageEvent> damageOut,
        ref int damageCount)
    {
        Vec3 seg = segEnd - segStart;
        double segLenSq = seg.LengthSquared;
        Vec3 segMid = (segStart + segEnd) * 0.5;
        double broadRSq = 0.5 * segLenSq + 2.0 * BroadPhaseMarginM * BroadPhaseMarginM;

        for (int t = 0; t < targets.Length; t++)
        {
            ref readonly AaaAircraftTarget tgt = ref targets[t];
            Vec3 tgtPos = tgt.Position + tgt.Velocity * stepTimeOffset;
            if ((tgtPos - segMid).LengthSquared > broadRSq)
            {
                continue;
            }

            Quat ori = ResolveOrientation(tgt.Orientation);
            if (tgt.HitboxLayout is { } layout && tgt.AirframeDamage is { } af)
            {
                PopulateScratchProjectile(in p, in c, segEnd);
                if (BallisticHitResolver.ResolveProjectileHit(
                        segStart,
                        segEnd,
                        _scratchProjectile,
                        tgtPos,
                        ori,
                        layout,
                        af,
                        ref rng,
                        out Vec3 impactWorld,
                        tgt.Stores))
                {
                    AirframePartId part = BallisticHitResolver.SelectAspectFacingPart(
                        layout, ori.InverseRotate(impactWorld - tgtPos), ref rng);
                    double turb = c.CaliberMm >= 75.0 ? 4.5 : (c.CaliberMm >= 35.0 ? 1.5 : 0.4);
                    AppendDamage(
                        damageOut,
                        ref damageCount,
                        new AaaAirframeDamageEvent(
                            tgt.AircraftId,
                            part,
                            c.DirectDamage,
                            turb,
                            impactWorld,
                            (impactWorld - tgtPos).Length,
                            IsDirectHit: true,
                            BlastRadiusM: _scratchProjectile.BlastRadiusM,
                            ExplosiveMassKg: c.ExplosiveMassKg,
                            AppliedToAirframe: true));
                    return true;
                }
            }
            else
            {
                Vec3 localA = ori.InverseRotate(segStart - tgtPos);
                Vec3 localB = ori.InverseRotate(segEnd - tgtPos);
                if (IntersectSegmentAabb(localA, localB, Vec3.Zero, FallbackFighterHalfExtents, out double tHit))
                {
                    Vec3 impactWorld = segStart + seg * tHit;
                    AirframePartId part = SelectFallbackHitPart(ref rng);
                    double turb = c.CaliberMm >= 75.0 ? 4.5 : (c.CaliberMm >= 35.0 ? 1.5 : 0.4);
                    AppendDamage(
                        damageOut,
                        ref damageCount,
                        new AaaAirframeDamageEvent(
                            tgt.AircraftId,
                            part,
                            c.DirectDamage,
                            turb,
                            impactWorld,
                            (impactWorld - tgtPos).Length,
                            IsDirectHit: true,
                            BlastRadiusM: c.ExplosiveMassKg > 0.0 ? 6.0 : 0.0,
                            ExplosiveMassKg: c.ExplosiveMassKg,
                            AppliedToAirframe: false));
                    return true;
                }
            }
        }

        return false;
    }

    private static bool TryTriggerVtProximity(
        in ColdSlot c,
        Vec3 segStart,
        Vec3 segEnd,
        ReadOnlySpan<AaaAircraftTarget> targets,
        double stepTimeOffset,
        out Vec3 triggerPos)
    {
        triggerPos = segEnd;
        double vtR = AaaFuzePolicy.ResolveVtTriggerRadiusM(c.CaliberMm);
        double vtRSq = vtR * vtR;
        Vec3 seg = segEnd - segStart;
        double segLenSq = seg.LengthSquared;

        double earliestS = 2.0;
        bool triggered = false;

        for (int t = 0; t < targets.Length; t++)
        {
            Vec3 tgtPos = targets[t].Position + targets[t].Velocity * stepTimeOffset;
            double s = segLenSq > 1e-8
                ? DeterministicMath.Clamp((tgtPos - segStart).Dot(seg) / segLenSq, 0.0, 1.0)
                : 0.0;
            Vec3 pca = segStart + seg * s;
            if ((tgtPos - pca).LengthSquared <= vtRSq && s < earliestS)
            {
                earliestS = s;
                triggerPos = pca;
                triggered = true;
            }
        }

        return triggered;
    }

    private static void DetonateAirburst(
        in HotSlot p,
        in ColdSlot c,
        Vec3 burstPos,
        AaaFireEventKind eventKind,
        ReadOnlySpan<AaaAircraftTarget> targets,
        double stepTimeOffset,
        ref DeterministicRandom rng,
        Span<AaaFireRecord> fireOut,
        ref int fireCount,
        Span<AaaAirframeDamageEvent> damageOut,
        ref int damageCount)
    {
        byte radiusCode = c.CaliberMm >= 120.0 ? (byte)3
            : c.CaliberMm >= 75.0 ? (byte)2
            : (byte)1;

        byte calCode = AaaFireRecord.EncodeCaliberCode(c.CaliberMm);
        if (fireCount < fireOut.Length)
        {
            fireOut[fireCount++] = new AaaFireRecord(
                c.SiteId,
                c.UnitIndex,
                eventKind,
                burstPos,
                radiusCode,
                c.Seed,
                p.Velocity,
                c.Faction,
                calCode);
        }

        Vec3 shellDir = p.Velocity.NormalizedOrZero();
        for (int t = 0; t < targets.Length; t++)
        {
            ref readonly AaaAircraftTarget tgt = ref targets[t];
            Vec3 tgtPos = tgt.Position + tgt.Velocity * stepTimeOffset;
            double projArea = AaaFragmentationModel.EstimateProjectedAreaM2(in tgt);

            AaaFragmentationResult frag = AaaFragmentationModel.EvaluateBurst(
                burstPos,
                shellDir,
                tgtPos,
                c.CaliberMm,
                c.ShellMassKg,
                c.ExplosiveMassKg,
                c.DirectDamage,
                projArea,
                ref rng);

            if (!frag.InCoreBlast && frag.FragmentHits <= 0)
            {
                continue;
            }

            bool appliedObb = false;
            AirframePartId hitPart;
            if (tgt.HitboxLayout is { } layout && tgt.AirframeDamage is { } af)
            {
                Quat ori = ResolveOrientation(tgt.Orientation);
                Vec3 blastBody = ori.InverseRotate(burstPos - tgtPos);
                if (frag.InCoreBlast)
                {
                    double coreRadius = DeterministicMath.Max(14.0, AaaFragmentationModel.CoreBlastRadiusM(c.CaliberMm) * 1.6);
                    double effDist = DeterministicMath.Min(frag.DistanceM, coreRadius * 0.90);
                    BallisticHitResolver.ApplyBlastShrapnel(
                        layout, af, blastBody, DeterministicMath.Max(0.1, c.ExplosiveMassKg),
                        effDist, coreRadius, ref rng, tgt.Stores, incendiary: true);
                    appliedObb = true;
                }
                else
                {
                    appliedObb = BallisticHitResolver.ApplyDiscreteFragments(
                        layout, af, blastBody, frag.FragmentHits,
                        DeterministicMath.Max(0.1, c.ExplosiveMassKg),
                        frag.DistanceM, frag.MaxRadiusM, ref rng, tgt.Stores, incendiary: true);
                }

                hitPart = BallisticHitResolver.SelectAspectFacingPart(layout, blastBody, ref rng);
            }
            else
            {
                hitPart = SelectFallbackHitPart(ref rng);
            }

            AppendDamage(
                damageOut,
                ref damageCount,
                new AaaAirframeDamageEvent(
                    tgt.AircraftId,
                    hitPart,
                    frag.NormalizedDamage,
                    frag.TurbulenceImpulseMs,
                    burstPos,
                    frag.DistanceM,
                    IsDirectHit: false,
                    BlastRadiusM: frag.MaxRadiusM,
                    ExplosiveMassKg: c.ExplosiveMassKg,
                    AppliedToAirframe: appliedObb));
        }
    }

    private void PopulateScratchProjectile(in HotSlot p, in ColdSlot c, Vec3 endPos)
    {
        bool hasHe = c.ExplosiveMassKg > 0.0;
        // Caliber-authentic direct-hit kinetic damage & HE blast radius calibrated to match
        // aircraft weapon definitions (ammunition.json: 12.7 mm ~3.5 / 0 m, 20 mm ~9.5 / 0.85 m,
        // 25 mm ~11.5 / 1.05 m, 37-40 mm ~17 / 2.0 m, heavy >= 75 mm ~48 / 8.0 m).
        double baseCalDamage = c.CaliberMm >= 75.0 ? 48.0
            : c.CaliberMm >= 35.0 ? 17.0
            : c.CaliberMm >= 23.0 ? 11.5
            : c.CaliberMm >= 18.0 ? 9.5
            : 3.5;
        _scratchProjectile.Position = endPos;
        _scratchProjectile.Velocity = p.Velocity;
        _scratchProjectile.Age = p.AgeSec;
        _scratchProjectile.Damage = baseCalDamage;
        _scratchProjectile.SlotIndex = c.UnitIndex;
        _scratchProjectile.RoundIndex = c.Seed;
        _scratchProjectile.Alive = true;
        _scratchProjectile.DragFactorM2PerKg = p.DragAreaOver2Mass;
        _scratchProjectile.MuzzleSpeedMs = c.MuzzleSpeedMs;
        _scratchProjectile.CaliberMm = c.CaliberMm;
        _scratchProjectile.Kind = hasHe
            ? AmmunitionKind.HighExplosiveIncendiary
            : AmmunitionKind.ArmorPiercingIncendiary;
        _scratchProjectile.PenetrationMmRha = EstimatePenetrationMm(c.CaliberMm);
        _scratchProjectile.ExplosiveMassKg = c.ExplosiveMassKg;
        _scratchProjectile.BlastRadiusM = c.CaliberMm >= 75.0 ? 8.0
            : c.CaliberMm >= 35.0 ? (hasHe ? 2.0 : 0.0)
            : c.CaliberMm >= 23.0 ? (hasHe ? 1.05 : 0.0)
            : hasHe ? 0.85 : 0.0;
        _scratchProjectile.Incendiary = true;
        _scratchProjectile.TracerColor = c.TracerBurnSec > 0.0 ? TracerColorKind.YellowWhite : TracerColorKind.None;
        _scratchProjectile.TracerIgnitionDelaySeconds = 0.0;
        _scratchProjectile.TracerBurnSeconds = c.TracerBurnSec;
        _scratchProjectile.SelfDestructSeconds = c.SelfDestructSec;
    }

    private static double EstimatePenetrationMm(double caliberMm) =>
        caliberMm >= 75.0 ? 60.0
        : caliberMm >= 35.0 ? 32.0
        : caliberMm >= 18.0 ? 16.0
        : 12.0;

    private static void AppendDamage(
        Span<AaaAirframeDamageEvent> dst,
        ref int count,
        in AaaAirframeDamageEvent evt)
    {
        if (count < dst.Length)
        {
            dst[count++] = evt;
        }
    }

    private static Quat ResolveOrientation(Quat q)
    {
        double normSq = q.X * q.X + q.Y * q.Y + q.Z * q.Z + q.W * q.W;
        return normSq > 0.5 ? q : Quat.Identity;
    }

    private static bool IntersectSegmentAabb(Vec3 a, Vec3 b, Vec3 center, Vec3 half, out double tEnter)
    {
        tEnter = 0.0;
        double tMin = 0.0;
        double tMax = 1.0;
        Vec3 d = b - a;

        if (!ClipSlab(a.X, d.X, center.X - half.X, center.X + half.X, ref tMin, ref tMax)) return false;
        if (!ClipSlab(a.Y, d.Y, center.Y - half.Y, center.Y + half.Y, ref tMin, ref tMax)) return false;
        if (!ClipSlab(a.Z, d.Z, center.Z - half.Z, center.Z + half.Z, ref tMin, ref tMax)) return false;

        tEnter = tMin;
        return true;
    }

    private static bool ClipSlab(double origin, double delta, double minB, double maxB, ref double tMin, ref double tMax)
    {
        if (DeterministicMath.Abs(delta) < 1e-12)
        {
            return origin >= minB && origin <= maxB;
        }

        double invD = 1.0 / delta;
        double t1 = (minB - origin) * invD;
        double t2 = (maxB - origin) * invD;
        if (t1 > t2)
        {
            (t1, t2) = (t2, t1);
        }

        if (t1 > tMin) tMin = t1;
        if (t2 < tMax) tMax = t2;
        return tMin <= tMax;
    }

    private static AirframePartId SelectFallbackHitPart(ref DeterministicRandom rng) =>
        (rng.NextUInt64() & 7UL) switch
        {
            0 => AirframePartId.FuselageCenter,
            1 => AirframePartId.FuselageRear,
            2 => AirframePartId.WingInnerL,
            3 => AirframePartId.WingInnerR,
            4 => AirframePartId.WingOuterL,
            5 => AirframePartId.WingOuterR,
            6 => AirframePartId.Engine0,
            _ => AirframePartId.TailplaneL,
        };
}
