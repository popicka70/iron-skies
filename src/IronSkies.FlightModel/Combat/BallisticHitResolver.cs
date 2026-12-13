using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Combat;

/// <summary>
/// Deterministic segment-vs-OBB terminal ballistics solver (ADR-0017 §2, ADR-0020).
/// Zero allocations; uses <see cref="DeterministicMath"/> only.
/// </summary>
public static class BallisticHitResolver
{
    private const double RicochetCosThreshold = 0.309; // cos(72 deg) ≈ 0.309

    /// <summary>
    /// Resolves one projectile segment against the target's multi-layer hitbox layout
    /// and writes component, fluid, fuel, pilot, and spar damage directly into
    /// <paramref name="state"/>. Returns true if at least one airframe volume was hit.
    /// </summary>
    public static bool ResolveProjectileHit(
        Vec3 worldSegStart,
        Vec3 worldSegEnd,
        Projectile projectile,
        Vec3 targetPosition,
        Quat targetOrientation,
        AirframeHitboxLayout layout,
        AirframeDamageState state,
        ref DeterministicRandom rng,
        out Vec3 firstImpactWorld)
    {
        Vec3 localA = targetOrientation.InverseRotate(worldSegStart - targetPosition);
        Vec3 localB = targetOrientation.InverseRotate(worldSegEnd - targetPosition);
        Vec3 segDir = (localB - localA).NormalizedOrZero();

        double speedRatio = projectile.MuzzleSpeedMs > 1.0
            ? DeterministicMath.Clamp(projectile.Velocity.Length / projectile.MuzzleSpeedMs, 0.25, 1.35)
            : 1.0;
        // (speedRatio)^1.4 approximated cleanly via sqrt(speedRatio) * speedRatio.
        double keFactor = speedRatio * DeterministicMath.Sqrt(speedRatio);
        double penBudgetMm = projectile.PenetrationMmRha * keFactor;

        bool isExplosive = projectile.ExplosiveMassKg > 0.0 ||
            projectile.Kind is AmmunitionKind.HighExplosive or AmmunitionKind.HighExplosiveIncendiary
                or AmmunitionKind.Minengeschoss or AmmunitionKind.SemiArmorPiercingIncendiary;

        bool anyHit = false;
        double bestT = 2.0;
        Vec3 bestLocalHit = localA;
        DamagePartVolume firstHitVol = default;

        // First pass: locate earliest skin entry and apply kinetic trace in array order.
        for (int i = 0; i < layout.Volumes.Length; i++)
        {
            DamagePartVolume vol = layout.Volumes[i];
            if (state.IsDetached(vol.PartId))
            {
                continue;
            }

            if (!IntersectSegmentAabb(localA, localB, vol.CenterBody, vol.HalfExtentsBody,
                    out double tEnter, out Vec3 normalLocal))
            {
                continue;
            }

            if (tEnter < bestT)
            {
                bestT = tEnter;
                bestLocalHit = localA + (localB - localA) * tEnter;
                firstHitVol = vol;
            }
            anyHit = true;

            if (isExplosive && projectile.Kind != AmmunitionKind.SemiArmorPiercingIncendiary)
            {
                // Non-SAP explosive rounds detonate at first skin contact.
                continue;
            }

            double cosTheta = DeterministicMath.Abs(segDir.Dot(normalLocal));
            if (cosTheta < RicochetCosThreshold && vol.ArmorMmRha >= 3.0)
            {
                // Oblique ricochet imparts only minor skin grazing damage.
                state.DamagePart(vol.PartId, 0.03);
                penBudgetMm *= 0.25;
                continue;
            }

            double effectiveArmor = vol.ArmorMmRha / DeterministicMath.Max(0.25, cosTheta);
            if (penBudgetMm < effectiveArmor * 0.45)
            {
                // Stopped by armor plate.
                penBudgetMm = 0.0;
                break;
            }

            penBudgetMm = DeterministicMath.Max(0.0, penBudgetMm - effectiveArmor);
            double kineticDamage = (projectile.Damage * 2.2 * keFactor) / DeterministicMath.Max(15.0, vol.StructuralHp);
            ApplyDirectVolumeDamage(vol, kineticDamage, projectile.Incendiary, state, ref rng);
            if (penBudgetMm <= 0.1)
            {
                break;
            }
        }

        if (!anyHit)
        {
            firstImpactWorld = worldSegStart;
            return false;
        }

        if (isExplosive)
        {
            double blastRadius = DeterministicMath.Max(0.65, projectile.BlastRadiusM);
            double blastStrength = projectile.ExplosiveMassKg > 0.0
                ? projectile.ExplosiveMassKg * 1450.0 + projectile.Damage * 0.25
                : projectile.Damage * 2.5;

            for (int i = 0; i < layout.Volumes.Length; i++)
            {
                DamagePartVolume vol = layout.Volumes[i];
                if (state.IsDetached(vol.PartId))
                {
                    continue;
                }

                double dist = DistanceToAabb(bestLocalHit, vol.CenterBody, vol.HalfExtentsBody);
                if (dist > blastRadius)
                {
                    continue;
                }

                double falloff = 1.0 - dist / blastRadius;
                double partLoss = (blastStrength * falloff) / DeterministicMath.Max(20.0, vol.StructuralHp);
                ApplyDirectVolumeDamage(vol, partLoss, projectile.Incendiary || projectile.Kind == AmmunitionKind.HighExplosiveIncendiary, state, ref rng);
            }

            // SAPHE also leaves minor residual direct hit on entry volume.
            if (projectile.Kind == AmmunitionKind.SemiArmorPiercingIncendiary)
            {
                ApplyDirectVolumeDamage(firstHitVol, 0.12, true, state, ref rng);
            }
        }

        firstImpactWorld = targetPosition + targetOrientation.Rotate(bestLocalHit);
        return true;
    }

    private static void ApplyDirectVolumeDamage(
        in DamagePartVolume vol,
        double normalizedLoss,
        bool incendiary,
        AirframeDamageState state,
        ref DeterministicRandom rng)
    {
        if (normalizedLoss <= 0.0)
        {
            return;
        }

        state.DamagePart(vol.PartId, normalizedLoss);

        switch (vol.PartId)
        {
            case AirframePartId.Engine0:
            case AirframePartId.Engine1:
            case AirframePartId.Engine2:
            case AirframePartId.Engine3:
            {
                int engIdx = (int)vol.PartId - (int)AirframePartId.Engine0;
                double leak = normalizedLoss * 0.08;
                state.DamageEngineFluid(engIdx, leak, leak * 0.9);
                if (incendiary && normalizedLoss > 0.18 && rng.NextDouble() < 0.25)
                {
                    state.IgniteZone(0, 0.35);
                }
                break;
            }
            case AirframePartId.FuelTankMain:
                state.PunctureTank(0, normalizedLoss * 10.0, vol.SelfSealing, incendiary, ref rng);
                break;
            case AirframePartId.FuelTankWingL:
                state.PunctureTank(1, normalizedLoss * 10.0, vol.SelfSealing, incendiary, ref rng);
                break;
            case AirframePartId.FuelTankWingR:
                state.PunctureTank(2, normalizedLoss * 10.0, vol.SelfSealing, incendiary, ref rng);
                break;
            case AirframePartId.Cockpit:
                if (normalizedLoss > 0.22)
                {
                    state.DamagePilot(normalizedLoss > 0.65);
                }
                break;
            case AirframePartId.WingInnerL:
                if (normalizedLoss > 0.15)
                {
                    state.DamagePart(AirframePartId.FlapL, normalizedLoss * 0.35);
                }
                break;
            case AirframePartId.WingInnerR:
                if (normalizedLoss > 0.15)
                {
                    state.DamagePart(AirframePartId.FlapR, normalizedLoss * 0.35);
                }
                break;
            case AirframePartId.WingOuterL:
                if (normalizedLoss > 0.15)
                {
                    state.DamagePart(AirframePartId.AileronL, normalizedLoss * 0.45);
                }
                break;
            case AirframePartId.WingOuterR:
                if (normalizedLoss > 0.15)
                {
                    state.DamagePart(AirframePartId.AileronR, normalizedLoss * 0.45);
                }
                break;
        }
    }

    private static bool IntersectSegmentAabb(
        Vec3 a, Vec3 b, Vec3 center, Vec3 halfExtents,
        out double tEnter, out Vec3 normal)
    {
        Vec3 d = b - a;
        double tMin = 0.0;
        double tMax = 1.0;
        normal = new Vec3(-1, 0, 0);

        if (!ClipAxis(a.X - center.X, d.X, halfExtents.X, new Vec3(-1, 0, 0), new Vec3(1, 0, 0), ref tMin, ref tMax, ref normal) ||
            !ClipAxis(a.Y - center.Y, d.Y, halfExtents.Y, new Vec3(0, -1, 0), new Vec3(0, 1, 0), ref tMin, ref tMax, ref normal) ||
            !ClipAxis(a.Z - center.Z, d.Z, halfExtents.Z, new Vec3(0, 0, -1), new Vec3(0, 0, 1), ref tMin, ref tMax, ref normal))
        {
            tEnter = 0.0;
            return false;
        }

        tEnter = tMin;
        return true;
    }

    private static bool ClipAxis(
        double originOffset, double dirComp, double extent,
        Vec3 negNormal, Vec3 posNormal,
        ref double tMin, ref double tMax, ref Vec3 hitNormal)
    {
        if (DeterministicMath.Abs(dirComp) < 1e-12)
        {
            return DeterministicMath.Abs(originOffset) <= extent;
        }

        double inv = 1.0 / dirComp;
        double t1 = (-extent - originOffset) * inv;
        double t2 = (extent - originOffset) * inv;
        Vec3 n = negNormal;
        if (t1 > t2)
        {
            (t1, t2) = (t2, t1);
            n = posNormal;
        }

        if (t1 > tMin)
        {
            tMin = t1;
            hitNormal = n;
        }
        if (t2 < tMax)
        {
            tMax = t2;
        }
        return tMin <= tMax;
    }

    private static double DistanceToAabb(Vec3 p, Vec3 center, Vec3 halfExtents)
    {
        double dx = DeterministicMath.Max(0.0, DeterministicMath.Abs(p.X - center.X) - halfExtents.X);
        double dy = DeterministicMath.Max(0.0, DeterministicMath.Abs(p.Y - center.Y) - halfExtents.Y);
        double dz = DeterministicMath.Max(0.0, DeterministicMath.Abs(p.Z - center.Z) - halfExtents.Z);
        return DeterministicMath.Sqrt(dx * dx + dy * dy + dz * dz);
    }
}
