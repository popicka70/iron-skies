using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Combat;

public static partial class BallisticHitResolver
{
    /// <summary>
    /// Resolves a proximity explosive detonation (bomb, rocket, flak airburst, or strategic blast)
    /// against an aircraft's real 32-part + subsystem OBB hitbox layout (Spec 0160 §2 / ADR-0068 Pillar 5).
    /// Casts directional blast overpressure and deterministic fragment rays into blast-facing volumes,
    /// respecting <see cref="CoolingType"/> (zero glycol leaks on air-cooled radials/jets), puncturing
    /// exposed tanks, severing/jamming control runs, and igniting fires via Spec 0159. Zero allocations.
    /// </summary>
    public static bool ApplyBlastShrapnel(
        AirframeHitboxLayout layout,
        AirframeDamageState state,
        Vec3 blastPosBody,
        double explosiveMassKg,
        double distanceM,
        double radiusM,
        ref DeterministicRandom rng,
        StoreSystem? stores = null,
        bool incendiary = true)
    {
        if (radiusM <= 0.0 || explosiveMassKg <= 0.0
            || !double.IsFinite(distanceM) || !double.IsFinite(radiusM) || !double.IsFinite(explosiveMassKg)
            || distanceM < 0.0 || distanceM >= radiusM)
        {
            return false;
        }

        DamagePartVolume[] volumes = layout.Volumes;
        DamagePartVolume[] subVolumes = layout.SubSystemVolumes;
        if (volumes.Length == 0 && subVolumes.Length == 0)
        {
            return false;
        }

        double blastOriginDist = blastPosBody.Length;
        bool interiorBlast = blastOriginDist < 0.35;
        Vec3 toBlastDir = interiorBlast
            ? new Vec3(0.0, 0.0, 1.0)
            : blastPosBody * (1.0 / blastOriginDist);

        double effDist = DeterministicMath.Max(0.25, distanceM);
        double proximity = DeterministicMath.Clamp(1.0 - effDist / radiusM, 0.0, 1.0);
        double massCubeRoot = DeterministicMath.Pow(DeterministicMath.Max(0.05, explosiveMassKg), 1.0 / 3.0);
        double fragCaliberMm = explosiveMassKg >= 50.0 ? 25.0
            : explosiveMassKg >= 5.0 ? 20.0
            : explosiveMassKg >= 0.8 ? 15.0
            : 12.7;
        AmmunitionKind blastKind = incendiary
            ? AmmunitionKind.HighExplosiveIncendiary
            : AmmunitionKind.HighExplosive;

        // Compute directional projection range across intact volumes for aspect shielding.
        double minProj = double.PositiveInfinity;
        double maxProj = double.NegativeInfinity;
        int intactVolumeCount = 0;
        for (int i = 0; i < volumes.Length; i++)
        {
            if (state.IsDetached(volumes[i].PartId))
            {
                continue;
            }
            double proj = volumes[i].CenterBody.Dot(toBlastDir);
            if (proj < minProj) minProj = proj;
            if (proj > maxProj) maxProj = proj;
            intactVolumeCount++;
        }
        if (intactVolumeCount == 0)
        {
            return false;
        }
        double projSpan = DeterministicMath.Max(1.0, maxProj - minProj);

        bool anyHit = false;
        int struckControlRunMask = 0;

        // Pass 1: Directional blast overpressure on exposed aspect-facing airframe + subsystem volumes.
        double overpressureStrength = massCubeRoot * proximity * (0.85 + 0.65 * proximity) * 24.0;
        uint appliedPartMask = 0u;
        int appliedFinHalfMask = 0;
        int appliedRudderHalfMask = 0;

        for (int i = 0; i < volumes.Length; i++)
        {
            DamagePartVolume vol = volumes[i];
            if (state.IsDetached(vol.PartId))
            {
                continue;
            }

            bool independentFinHalf = state.FinCount >= 2
                && (vol.PartId == AirframePartId.Fin || vol.PartId == AirframePartId.Rudder);
            int finHalf = independentFinHalf ? (vol.CenterBody.Y < 0.0 ? 0 : 1) : -1;

            if (independentFinHalf)
            {
                int halfBit = 1 << finHalf;
                if (vol.PartId == AirframePartId.Fin && (appliedFinHalfMask & halfBit) != 0) continue;
                if (vol.PartId == AirframePartId.Rudder && (appliedRudderHalfMask & halfBit) != 0) continue;
            }
            else if ((appliedPartMask & (1u << (int)vol.PartId)) != 0u)
            {
                continue;
            }

            // Pick the closest / most blast-exposed volume when a part has multiple sub-boxes.
            DamagePartVolume bestVol = vol;
            double bestLocalDist = DistanceToAabb(blastPosBody, vol.CenterBody, vol.HalfExtentsBody);
            double bestProj = vol.CenterBody.Dot(toBlastDir);
            if (!independentFinHalf)
            {
                for (int j = i + 1; j < volumes.Length; j++)
                {
                    if (volumes[j].PartId != vol.PartId) continue;
                    double d = DistanceToAabb(blastPosBody, volumes[j].CenterBody, volumes[j].HalfExtentsBody);
                    if (d < bestLocalDist)
                    {
                        bestLocalDist = d;
                        bestVol = volumes[j];
                        bestProj = volumes[j].CenterBody.Dot(toBlastDir);
                    }
                }
            }

            if (bestLocalDist >= radiusM)
            {
                continue;
            }

            double localFalloff = 1.0 - bestLocalDist / radiusM;
            double aspect01 = interiorBlast
                ? 0.90
                : DeterministicMath.Clamp((bestProj - minProj) / projSpan, 0.0, 1.0);
            double aspectWeight = interiorBlast ? 0.90 : (0.10 + 0.90 * aspect01 * aspect01);
            double exposure = localFalloff * aspectWeight;
            if (exposure < 0.16)
            {
                continue;
            }

            double partLoss = DeterministicMath.Clamp(
                (overpressureStrength * exposure) / DeterministicMath.Max(20.0, bestVol.StructuralHp),
                0.0, 1.15);
            if (partLoss <= 0.005)
            {
                continue;
            }

            ApplyDirectVolumeDamage(
                bestVol, partLoss, fragCaliberMm, isExplosiveHit: true,
                effectScale: DeterministicMath.Clamp(exposure, 0.25, 1.0),
                incendiary: incendiary, projectileKind: blastKind, isTracer: false,
                state, ref rng, ref struckControlRunMask, bestVol.CenterBody, finHalf);
            if (bestVol.PartId == AirframePartId.Cockpit)
            {
                ApplyPilotBlastExposure(bestVol, overpressureStrength, exposure, fragCaliberMm, state, ref rng);
            }

            if (independentFinHalf)
            {
                if (vol.PartId == AirframePartId.Fin) appliedFinHalfMask |= 1 << finHalf;
                else appliedRudderHalfMask |= 1 << finHalf;
            }
            else
            {
                appliedPartMask |= 1u << (int)vol.PartId;
            }
            anyHit = true;
        }

        for (int i = 0; i < subVolumes.Length; i++)
        {
            DamagePartVolume sub = subVolumes[i];
            if (state.IsDetached(sub.PartId))
            {
                continue;
            }

            double localDist = DistanceToAabb(blastPosBody, sub.CenterBody, sub.HalfExtentsBody);
            if (localDist >= radiusM)
            {
                continue;
            }

            double localFalloff = 1.0 - localDist / radiusM;
            double aspect01 = interiorBlast
                ? 0.90
                : DeterministicMath.Clamp((sub.CenterBody.Dot(toBlastDir) - minProj) / projSpan, 0.0, 1.0);
            double aspectWeight = interiorBlast ? 0.90 : (0.10 + 0.90 * aspect01 * aspect01);
            double exposure = localFalloff * aspectWeight;
            if (exposure < 0.20)
            {
                continue;
            }

            double subLoss = DeterministicMath.Clamp(
                (overpressureStrength * exposure) / DeterministicMath.Max(15.0, sub.StructuralHp),
                0.0, 1.0);
            if (subLoss > 0.01)
            {
                ApplySubSystemDamage(
                    sub, subLoss, fragCaliberMm, isExplosiveHit: true,
                    DeterministicMath.Clamp(exposure, 0.25, 1.0), incendiary, state, ref rng);
                anyHit = true;
            }
        }

        if (stores is not null)
        {
            int stationCount = stores.StationCount;
            for (int s = 0; s < stationCount; s++)
            {
                if (!stores.TryGetActiveDropTankVolume(s, out Vec3 cBody, out Vec3 hBody, out _))
                {
                    continue;
                }
                double localDist = DistanceToAabb(blastPosBody, cBody, hBody);
                if (localDist >= radiusM)
                {
                    continue;
                }
                double localFalloff = 1.0 - localDist / radiusM;
                double aspect01 = interiorBlast
                    ? 0.90
                    : DeterministicMath.Clamp((cBody.Dot(toBlastDir) - minProj) / projSpan, 0.0, 1.0);
                double aspectWeight = interiorBlast ? 0.90 : (0.10 + 0.90 * aspect01 * aspect01);
                if (localFalloff * aspectWeight >= 0.18)
                {
                    stores.PunctureDropTankStation(
                        s,
                        TankPunctureAreaCm2(fragCaliberMm, true) * DeterministicMath.Clamp(localFalloff * aspectWeight, 0.25, 1.0),
                        incendiary,
                        ref rng);
                    anyHit = true;
                }
            }
        }

        // Pass 2: Deterministic directional fragment ray-casting from blastPosBody into OBB volumes.
        // Physical occlusion: each ray traces from blastPosBody and strikes the earliest-tEnter volumes first,
        // spending armor penetration budget so blast-facing panels/tanks/coolers absorb fragments naturally.
        int rayCount = System.Math.Clamp((int)(6.0 + 14.0 * proximity + 2.5 * massCubeRoot), 6, 24);
        double baseFragPenMm = 5.0 + 9.0 * proximity + 2.2 * massCubeRoot;
        double baseFragDamage = (4.5 + 8.5 * proximity) * DeterministicMath.Clamp(massCubeRoot * 0.75, 0.55, 2.8);

        for (int r = 0; r < rayCount; r++)
        {
            if (!TryPickBlastAimPoint(
                    volumes, subVolumes, state, toBlastDir, minProj, projSpan, interiorBlast, ref rng,
                    out Vec3 aimPoint))
            {
                break;
            }

            Vec3 rayOrigin = interiorBlast
                ? new Vec3(
                    blastPosBody.X + (rng.NextDouble() - 0.5) * 0.4,
                    blastPosBody.Y + (rng.NextDouble() - 0.5) * 0.4,
                    blastPosBody.Z + (rng.NextDouble() - 0.5) * 0.4)
                : blastPosBody;
            Vec3 toAim = aimPoint - rayOrigin;
            double aimLen = toAim.Length;
            if (aimLen < 1e-4)
            {
                continue;
            }
            Vec3 rayDir = toAim * (1.0 / aimLen);
            double maxTraceDist = DeterministicMath.Min(radiusM + 8.0, aimLen + 6.0);
            Vec3 rayEnd = rayOrigin + rayDir * maxTraceDist;

            double penBudget = baseFragPenMm * (0.75 + 0.50 * rng.NextDouble());
            double minT = 0.0;

            for (int hop = 0; hop < 3 && penBudget > 0.25; hop++)
            {
                bool foundHit = false;
                bool hitIsSub = false;
                int hitIndex = -1;
                double bestT = 2.0;
                Vec3 bestNormal = Vec3.UnitX;

                for (int i = 0; i < volumes.Length; i++)
                {
                    if (state.IsDetached(volumes[i].PartId)) continue;
                    if (!IntersectSegmentAabb(rayOrigin, rayEnd, volumes[i].CenterBody, volumes[i].HalfExtentsBody,
                            out double tEnter, out Vec3 normal))
                    {
                        continue;
                    }
                    if (tEnter > minT && tEnter < bestT)
                    {
                        bestT = tEnter;
                        bestNormal = normal;
                        hitIndex = i;
                        hitIsSub = false;
                        foundHit = true;
                    }
                }

                for (int i = 0; i < subVolumes.Length; i++)
                {
                    if (state.IsDetached(subVolumes[i].PartId)) continue;
                    if (!IntersectSegmentAabb(rayOrigin, rayEnd, subVolumes[i].CenterBody, subVolumes[i].HalfExtentsBody,
                            out double tEnter, out Vec3 normal))
                    {
                        continue;
                    }
                    if (tEnter > minT && tEnter < bestT)
                    {
                        bestT = tEnter;
                        bestNormal = normal;
                        hitIndex = i;
                        hitIsSub = true;
                        foundHit = true;
                    }
                }

                if (!foundHit)
                {
                    break;
                }

                minT = bestT + 1e-4;
                Vec3 localHit = rayOrigin + (rayEnd - rayOrigin) * bestT;
                double cosTheta = DeterministicMath.Abs(rayDir.Dot(bestNormal));
                DamagePartVolume hitVol = hitIsSub ? subVolumes[hitIndex] : volumes[hitIndex];
                double hitArmorMm = (!hitIsSub && hitVol.PartId == AirframePartId.Cockpit)
                    ? ComputeEffectiveCockpitArmorMm(hitVol, rayDir, bestNormal)
                    : hitVol.ArmorMmRha;
                double effectiveArmor = hitArmorMm / DeterministicMath.Max(0.25, cosTheta);
                if (penBudget < effectiveArmor)
                {
                    break;
                }

                penBudget = DeterministicMath.Max(0.0, penBudget - effectiveArmor - 1.5);
                double hopAtten = hop == 0 ? 1.0 : (hop == 1 ? 0.65 : 0.40);
                double fragLoss = DeterministicMath.Clamp(
                    (baseFragDamage * hopAtten) / DeterministicMath.Max(15.0, hitVol.StructuralHp),
                    0.01, 0.45);
                double effScale = DeterministicMath.Clamp(proximity * hopAtten, 0.25, 1.0);

                if (hitIsSub)
                {
                    ApplySubSystemDamage(
                        hitVol, fragLoss, fragCaliberMm, isExplosiveHit: true,
                        effScale, incendiary, state, ref rng);
                }
                else
                {
                    int finHalf = state.FinCount >= 2
                        && (hitVol.PartId == AirframePartId.Fin || hitVol.PartId == AirframePartId.Rudder)
                        ? (hitVol.CenterBody.Y < 0.0 ? 0 : 1)
                        : -1;
                    ApplyDirectVolumeDamage(
                        hitVol, fragLoss, fragCaliberMm, isExplosiveHit: true,
                        effScale, incendiary, blastKind, isTracer: false,
                        state, ref rng, ref struckControlRunMask, localHit, finHalf);
                    if (hitVol.PartId == AirframePartId.Cockpit)
                    {
                        ResolvePilotKineticHit(
                            rayOrigin, rayEnd, hitVol, fragCaliberMm, keFactor: 0.75,
                            baseFragDamage * hopAtten, isExplosiveHit: true, state, ref rng);
                    }
                }

                anyHit = true;
            }
        }

        if (anyHit)
        {
            double blastStrength = DeterministicMath.Clamp(
                0.45 + 0.85 * proximity * DeterministicMath.Min(1.6, massCubeRoot * 0.65),
                0.35, 1.5);
            state.RecordBlastAudioImpact(blastPosBody.Y, blastStrength);
        }

        return anyHit;
    }

    /// <summary>
    /// Resolves an exact discrete count <paramref name="fragmentCount"/> of outer-zone flak/HE shrapnel
    /// fragments sampled from a $1/r^2$ Poisson distribution (Spec 0161 / ADR-0069 Pillar 1) against
    /// the aircraft's real 32-part + subsystem OBBs and external drop tanks WITHOUT close-range
    /// blast overpressure. Zero allocations.
    /// </summary>
    public static bool ApplyDiscreteFragments(
        AirframeHitboxLayout layout,
        AirframeDamageState state,
        Vec3 blastPosBody,
        int fragmentCount,
        double explosiveMassKg,
        double distanceM,
        double maxRadiusM,
        ref DeterministicRandom rng,
        StoreSystem? stores = null,
        bool incendiary = true)
    {
        if (fragmentCount <= 0 || maxRadiusM <= 0.0 || explosiveMassKg <= 0.0
            || !double.IsFinite(distanceM) || !double.IsFinite(maxRadiusM)
            || distanceM < 0.0 || distanceM >= maxRadiusM)
        {
            return false;
        }

        DamagePartVolume[] volumes = layout.Volumes;
        DamagePartVolume[] subVolumes = layout.SubSystemVolumes;
        if (volumes.Length == 0 && subVolumes.Length == 0)
        {
            return false;
        }

        double blastOriginDist = blastPosBody.Length;
        bool interiorBlast = blastOriginDist < 0.35;
        Vec3 toBlastDir = interiorBlast
            ? new Vec3(0.0, 0.0, 1.0)
            : blastPosBody * (1.0 / blastOriginDist);

        double minProj = double.PositiveInfinity;
        double maxProj = double.NegativeInfinity;
        int intactCount = 0;
        for (int i = 0; i < volumes.Length; i++)
        {
            if (state.IsDetached(volumes[i].PartId)) continue;
            double proj = volumes[i].CenterBody.Dot(toBlastDir);
            if (proj < minProj) minProj = proj;
            if (proj > maxProj) maxProj = proj;
            intactCount++;
        }
        if (intactCount == 0)
        {
            return false;
        }
        double projSpan = DeterministicMath.Max(1.0, maxProj - minProj);

        int rayCount = System.Math.Clamp(fragmentCount, 1, 24);
        double distFactor = DeterministicMath.Clamp(1.0 - distanceM / maxRadiusM, 0.10, 1.0);
        double massCubeRoot = DeterministicMath.Pow(DeterministicMath.Max(0.05, explosiveMassKg), 1.0 / 3.0);
        double fragCaliberMm = explosiveMassKg >= 2.5 ? 16.0 : (explosiveMassKg >= 0.7 ? 12.7 : 9.0);
        AmmunitionKind fragKind = incendiary
            ? AmmunitionKind.HighExplosiveIncendiary
            : AmmunitionKind.HighExplosive;

        double baseFragPenMm = (2.5 + 8.5 * distFactor) * DeterministicMath.Clamp(massCubeRoot * 0.85, 0.70, 1.65);
        double baseFragDamage = (3.5 + 7.5 * distFactor) * DeterministicMath.Clamp(massCubeRoot * 0.80, 0.65, 2.2);

        bool anyHit = false;
        int struckControlRunMask = 0;

        for (int r = 0; r < rayCount; r++)
        {
            if (!TryPickBlastAimPoint(
                    volumes, subVolumes, state, toBlastDir, minProj, projSpan, interiorBlast, ref rng,
                    out Vec3 aimPoint))
            {
                break;
            }

            Vec3 rayOrigin = interiorBlast
                ? new Vec3(
                    blastPosBody.X + (rng.NextDouble() - 0.5) * 0.4,
                    blastPosBody.Y + (rng.NextDouble() - 0.5) * 0.4,
                    blastPosBody.Z + (rng.NextDouble() - 0.5) * 0.4)
                : blastPosBody;
            Vec3 toAim = aimPoint - rayOrigin;
            double aimLen = toAim.Length;
            if (aimLen < 1e-4)
            {
                continue;
            }

            Vec3 rayDir = toAim * (1.0 / aimLen);
            double maxTraceDist = DeterministicMath.Min(maxRadiusM + 8.0, aimLen + 6.0);
            Vec3 rayEnd = rayOrigin + rayDir * maxTraceDist;

            // Check external drop tanks along the fragment ray first.
            if (stores is not null)
            {
                int stationCount = stores.StationCount;
                for (int s = 0; s < stationCount; s++)
                {
                    if (!stores.TryGetActiveDropTankVolume(s, out Vec3 cBody, out Vec3 hBody, out _))
                    {
                        continue;
                    }
                    if (IntersectSegmentAabb(rayOrigin, rayEnd, cBody, hBody, out _, out _))
                    {
                        stores.PunctureDropTankStation(
                            s,
                            TankPunctureAreaCm2(fragCaliberMm, false) * DeterministicMath.Clamp(distFactor, 0.25, 1.0),
                            incendiary,
                            ref rng);
                        anyHit = true;
                        break;
                    }
                }
            }

            double penBudget = baseFragPenMm * (0.70 + 0.60 * rng.NextDouble());
            double minT = 0.0;
            for (int hop = 0; hop < 2 && penBudget > 0.25; hop++)
            {
                bool foundHit = false;
                bool hitIsSub = false;
                int hitIndex = -1;
                double bestT = 2.0;
                Vec3 bestNormal = Vec3.UnitX;

                for (int i = 0; i < volumes.Length; i++)
                {
                    if (state.IsDetached(volumes[i].PartId)) continue;
                    if (!IntersectSegmentAabb(rayOrigin, rayEnd, volumes[i].CenterBody, volumes[i].HalfExtentsBody,
                            out double tEnter, out Vec3 normal))
                    {
                        continue;
                    }
                    if (tEnter > minT && tEnter < bestT)
                    {
                        bestT = tEnter;
                        bestNormal = normal;
                        hitIndex = i;
                        hitIsSub = false;
                        foundHit = true;
                    }
                }

                for (int i = 0; i < subVolumes.Length; i++)
                {
                    if (state.IsDetached(subVolumes[i].PartId)) continue;
                    if (!IntersectSegmentAabb(rayOrigin, rayEnd, subVolumes[i].CenterBody, subVolumes[i].HalfExtentsBody,
                            out double tEnter, out Vec3 normal))
                    {
                        continue;
                    }
                    if (tEnter > minT && tEnter < bestT)
                    {
                        bestT = tEnter;
                        bestNormal = normal;
                        hitIndex = i;
                        hitIsSub = true;
                        foundHit = true;
                    }
                }

                if (!foundHit)
                {
                    break;
                }

                minT = bestT + 1e-4;
                Vec3 localHit = rayOrigin + (rayEnd - rayOrigin) * bestT;
                double cosTheta = DeterministicMath.Abs(rayDir.Dot(bestNormal));
                DamagePartVolume hitVol = hitIsSub ? subVolumes[hitIndex] : volumes[hitIndex];
                double hitArmorMm = (!hitIsSub && hitVol.PartId == AirframePartId.Cockpit)
                    ? ComputeEffectiveCockpitArmorMm(hitVol, rayDir, bestNormal)
                    : hitVol.ArmorMmRha;
                double effectiveArmor = hitArmorMm / DeterministicMath.Max(0.25, cosTheta);
                if (penBudget < effectiveArmor)
                {
                    break;
                }

                penBudget = DeterministicMath.Max(0.0, penBudget - effectiveArmor - 1.5);
                double hopAtten = hop == 0 ? 1.0 : 0.55;
                double fragLoss = DeterministicMath.Clamp(
                    (baseFragDamage * hopAtten) / DeterministicMath.Max(15.0, hitVol.StructuralHp),
                    0.01, 0.35);
                double effScale = DeterministicMath.Clamp(distFactor * hopAtten, 0.20, 0.90);

                if (hitIsSub)
                {
                    ApplySubSystemDamage(
                        hitVol, fragLoss, fragCaliberMm, isExplosiveHit: false,
                        effScale, incendiary, state, ref rng);
                }
                else
                {
                    int finHalf = state.FinCount >= 2
                        && (hitVol.PartId == AirframePartId.Fin || hitVol.PartId == AirframePartId.Rudder)
                        ? (hitVol.CenterBody.Y < 0.0 ? 0 : 1)
                        : -1;
                    ApplyDirectVolumeDamage(
                        hitVol, fragLoss, fragCaliberMm, isExplosiveHit: false,
                        effScale, incendiary, fragKind, isTracer: false,
                        state, ref rng, ref struckControlRunMask, localHit, finHalf);
                    if (hitVol.PartId == AirframePartId.Cockpit)
                    {
                        ResolvePilotKineticHit(
                            rayOrigin, rayEnd, hitVol, fragCaliberMm, keFactor: 0.70,
                            baseFragDamage * hopAtten, isExplosiveHit: false, state, ref rng);
                    }
                }

                anyHit = true;
            }
        }

        return anyHit;
    }

    /// <summary>
    /// Deterministically picks an intact blast-facing <see cref="AirframePartId"/> from <paramref name="layout"/>
    /// (zero allocations), replacing blind quadrant/8-part pickers for AAA events.
    /// </summary>
    public static AirframePartId SelectAspectFacingPart(
        AirframeHitboxLayout layout,
        Vec3 blastPosBody,
        ref DeterministicRandom rng)
    {
        DamagePartVolume[] volumes = layout.Volumes;
        if (volumes.Length == 0)
        {
            return AirframePartId.FuselageCenter;
        }

        double bestDist = double.PositiveInfinity;
        int bestIdx = 0;
        for (int i = 0; i < volumes.Length; i++)
        {
            double d = DistanceToAabb(blastPosBody, volumes[i].CenterBody, volumes[i].HalfExtentsBody)
                + rng.NextDouble() * 1.5;
            if (d < bestDist)
            {
                bestDist = d;
                bestIdx = i;
            }
        }

        return volumes[bestIdx].PartId;
    }

    private static bool TryPickBlastAimPoint(
        DamagePartVolume[] volumes,
        DamagePartVolume[] subVolumes,
        AirframeDamageState state,
        Vec3 toBlastDir,
        double minProj,
        double projSpan,
        bool interiorBlast,
        ref DeterministicRandom rng,
        out Vec3 aimPoint)
    {
        aimPoint = Vec3.Zero;
        // Favor blast-facing volumes (75% of rays target aspect01 >= 0.40) and occasionally target subsystems directly.
        bool preferSub = subVolumes.Length > 0 && rng.NextDouble() < 0.22;
        DamagePartVolume[] pool = preferSub ? subVolumes : volumes;
        bool facingOnly = !interiorBlast && rng.NextDouble() < 0.78;

        int matchCount = 0;
        int chosen = -1;
        for (int i = 0; i < pool.Length; i++)
        {
            if (state.IsDetached(pool[i].PartId)) continue;
            if (facingOnly)
            {
                double a01 = DeterministicMath.Clamp((pool[i].CenterBody.Dot(toBlastDir) - minProj) / projSpan, 0.0, 1.0);
                if (a01 < 0.35) continue;
            }
            matchCount++;
            if (rng.NextDouble() * matchCount < 1.0)
            {
                chosen = i;
            }
        }

        if (chosen < 0)
        {
            pool = volumes;
            matchCount = 0;
            for (int i = 0; i < pool.Length; i++)
            {
                if (state.IsDetached(pool[i].PartId)) continue;
                matchCount++;
                if (rng.NextDouble() * matchCount < 1.0)
                {
                    chosen = i;
                }
            }
        }

        if (chosen < 0)
        {
            return false;
        }

        DamagePartVolume v = pool[chosen];
        aimPoint = new Vec3(
            v.CenterBody.X + (rng.NextDouble() * 2.0 - 1.0) * v.HalfExtentsBody.X,
            v.CenterBody.Y + (rng.NextDouble() * 2.0 - 1.0) * v.HalfExtentsBody.Y,
            v.CenterBody.Z + (rng.NextDouble() * 2.0 - 1.0) * v.HalfExtentsBody.Z);
        return true;
    }
}
