using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Combat;

/// <summary>
/// Deterministic segment-vs-OBB terminal ballistics solver (ADR-0017 §2, ADR-0020).
/// Zero allocations; uses <see cref="DeterministicMath"/> only.
/// </summary>
public static partial class BallisticHitResolver
{
    private const double RicochetCosThreshold = 0.309; // cos(72 deg) ≈ 0.309
    private const int MaxSortedRayHits = 32;

    private readonly record struct RayVolumeHit(int Index, double TEnter, Vec3 Normal);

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
        out Vec3 firstImpactWorld,
        StoreSystem? stores = null)
    {
        Vec3 localA = targetOrientation.InverseRotate(worldSegStart - targetPosition);
        Vec3 localB = targetOrientation.InverseRotate(worldSegEnd - targetPosition);
        Vec3 segDir = (localB - localA).NormalizedOrZero();

        double speedRatio = projectile.MuzzleSpeedMs > 1.0
            ? DeterministicMath.Clamp(projectile.Velocity.Length / projectile.MuzzleSpeedMs, 0.25, 1.35)
            : 1.0;
        // (speedRatio)^1.4 approximated cleanly via sqrt(speedRatio) * speedRatio.
        double keFactor = speedRatio * DeterministicMath.Sqrt(speedRatio);
        double caliberMm = ResolveCaliberMm(projectile);
        double caliberKineticMult = CaliberKineticMultiplier(caliberMm);
        double penBudgetMm = projectile.PenetrationMmRha * keFactor;

        bool isExplosive = projectile.ExplosiveMassKg > 0.0 ||
            projectile.Kind is AmmunitionKind.HighExplosive or AmmunitionKind.HighExplosiveIncendiary
                or AmmunitionKind.Minengeschoss or AmmunitionKind.SemiArmorPiercingIncendiary;

        bool anyHit = false;
        double bestT = 2.0;
        Vec3 bestLocalHit = localA;
        DamagePartVolume firstHitVol = default;

        // First pass: collect all intersecting volumes sorted in true physical ray order (ascending tEnter)
        // using zero-allocation stack storage so nose engines cannot shield rear tanks or cockpits from astern.
        Span<RayVolumeHit> rayHits = stackalloc RayVolumeHit[MaxSortedRayHits];
        int rayHitCount = 0;
        DamagePartVolume[] volumes = layout.Volumes;
        for (int i = 0; i < volumes.Length; i++)
        {
            DamagePartVolume vol = volumes[i];
            if (state.IsDetached(vol.PartId))
            {
                continue;
            }

            if (!IntersectSegmentAabb(localA, localB, vol.CenterBody, vol.HalfExtentsBody,
                    out double tEnter, out Vec3 normalLocal))
            {
                continue;
            }

            int insertAt = rayHitCount;
            if (rayHitCount == MaxSortedRayHits)
            {
                if (tEnter >= rayHits[MaxSortedRayHits - 1].TEnter)
                {
                    continue;
                }
                insertAt = MaxSortedRayHits - 1;
            }
            else
            {
                rayHitCount++;
            }

            while (insertAt > 0 && tEnter < rayHits[insertAt - 1].TEnter)
            {
                rayHits[insertAt] = rayHits[insertAt - 1];
                insertAt--;
            }
            rayHits[insertAt] = new RayVolumeHit(i, tEnter, normalLocal);
        }

        int struckControlRunMask = 0;
        if (rayHitCount > 0)
        {
            anyHit = true;
            bestT = rayHits[0].TEnter;
            bestLocalHit = localA + (localB - localA) * bestT;
            firstHitVol = volumes[rayHits[0].Index];
        }

        // Several volumes of one part stand next to each other; a round spends armor on the part and damages it once.
        // Twin-fin aircraft (state.FinCount >= 2) track independent port/starboard fin halves.
        uint struckPartMask = 0u;
        int struckFinHalfMask = 0;
        int struckRudderHalfMask = 0;
        bool runKineticPass = !isExplosive || projectile.Kind == AmmunitionKind.SemiArmorPiercingIncendiary;
        for (int h = 0; runKineticPass && h < rayHitCount; h++)
        {
            DamagePartVolume vol = volumes[rayHits[h].Index];
            Vec3 normalLocal = rayHits[h].Normal;
            Vec3 volHitLocal = localA + (localB - localA) * rayHits[h].TEnter;

            int finHalf = -1;
            if (state.FinCount >= 2 && (vol.PartId == AirframePartId.Fin || vol.PartId == AirframePartId.Rudder))
            {
                finHalf = vol.CenterBody.Y < 0.0 ? 0 : 1;
                if (vol.PartId == AirframePartId.Fin)
                {
                    if ((struckFinHalfMask & (1 << finHalf)) != 0)
                    {
                        continue;
                    }
                    struckFinHalfMask |= 1 << finHalf;
                }
                else
                {
                    if ((struckRudderHalfMask & (1 << finHalf)) != 0)
                    {
                        continue;
                    }
                    struckRudderHalfMask |= 1 << finHalf;
                }
            }
            else
            {
                uint partBit = 1u << (int)vol.PartId;
                if ((struckPartMask & partBit) != 0u)
                {
                    continue;
                }
                struckPartMask |= partBit;
            }

            double cosTheta = DeterministicMath.Abs(segDir.Dot(normalLocal));
            double plateArmorMm = vol.PartId == AirframePartId.Cockpit
                ? ComputeEffectiveCockpitArmorMm(vol, segDir, normalLocal)
                : vol.ArmorMmRha;
            if (cosTheta < RicochetCosThreshold && plateArmorMm >= 3.0)
            {
                // Oblique ricochet imparts only minor skin grazing damage.
                if (finHalf >= 0 && vol.PartId == AirframePartId.Fin)
                {
                    state.DamageFinHalf(finHalf, 0.03, holeAreaM2: 0.0005, petalFactor: 1.0);
                }
                else if (finHalf >= 0 && vol.PartId == AirframePartId.Rudder)
                {
                    state.DamageRudderHalf(finHalf, 0.03, holeAreaM2: 0.0005, petalFactor: 1.0);
                }
                else
                {
                    state.DamagePart(vol.PartId, 0.03, holeAreaM2: 0.0005, petalFactor: 1.0);
                }
                penBudgetMm *= 0.25;
                continue;
            }

            double effectiveArmor = plateArmorMm / DeterministicMath.Max(0.25, cosTheta);
            if (penBudgetMm < effectiveArmor)
            {
                // Stopped by armor plate (e.g. 7.62-7.92 mm rifle rounds vs >= 8-11 mm RHA).
                penBudgetMm = 0.0;
                break;
            }

            penBudgetMm = DeterministicMath.Max(0.0, penBudgetMm - effectiveArmor);
            double kineticDamage = (projectile.Damage * caliberKineticMult * keFactor)
                / DeterministicMath.Max(15.0, vol.StructuralHp);
            bool directIncendiary = projectile.Incendiary || projectile.Kind == AmmunitionKind.Incendiary;
            bool isTracer = projectile.TracerColor != TracerColorKind.None;
            ApplyDirectVolumeDamage(
                vol, kineticDamage, caliberMm, isExplosiveHit: false,
                effectScale: 1.0, directIncendiary, projectile.Kind, isTracer, state, ref rng,
                ref struckControlRunMask, volHitLocal, finHalf);
            if (vol.PartId == AirframePartId.Cockpit)
            {
                ResolvePilotKineticHit(
                    localA, localB, vol, caliberMm, keFactor, projectile.Damage,
                    isExplosiveHit: false, state, ref rng);
            }
            if (penBudgetMm <= 0.1)
            {
                break;
            }
        }

        // Typed internal subsystem volumes (Radiator, CoolantHeader, OilCooler, OilTank) without widening 32-part mask.
        ResolveSubSystemKineticPass(
            localA, localB, segDir, projectile, caliberMm, caliberKineticMult, keFactor, isExplosive,
            layout.SubSystemVolumes, state, ref rng, ref penBudgetMm, ref anyHit, ref bestT, ref bestLocalHit);

        // Runtime-active external drop tanks queried directly from StoreSystem (unprotected; never self-seal).
        if (stores is not null)
        {
            ResolveDropTankKineticPass(
                localA, localB, projectile, caliberMm, isExplosive,
                stores, ref rng, ref anyHit, ref bestT, ref bestLocalHit);
        }

        if (!anyHit)
        {
            firstImpactWorld = worldSegStart;
            return false;
        }

        if (isExplosive)
        {
            double blastRadius = projectile.BlastRadiusM > 0.0
                ? DeterministicMath.Max(0.25, projectile.BlastRadiusM)
                : 0.65;
            double blastStrength = projectile.ExplosiveMassKg > 0.0
                ? projectile.ExplosiveMassKg * 1450.0
                    + projectile.Damage * (caliberMm >= 28.0 ? 0.50 : 0.35) * keFactor
                : projectile.Damage * caliberKineticMult;
            bool blastIncendiary = projectile.Incendiary
                || projectile.Kind is AmmunitionKind.HighExplosiveIncendiary or AmmunitionKind.Incendiary;

            for (int i = 0; i < layout.Volumes.Length; i++)
            {
                DamagePartVolume vol = layout.Volumes[i];
                if (state.IsDetached(vol.PartId))
                {
                    continue;
                }

                bool independentFinHalf = state.FinCount >= 2
                    && (vol.PartId == AirframePartId.Fin || vol.PartId == AirframePartId.Rudder);
                double dist = DistanceToAabb(bestLocalHit, vol.CenterBody, vol.HalfExtentsBody);
                if (!independentFinHalf)
                {
                    while (i + 1 < layout.Volumes.Length && layout.Volumes[i + 1].PartId == vol.PartId)
                    {
                        i++;
                        dist = DeterministicMath.Min(dist, DistanceToAabb(
                            bestLocalHit, layout.Volumes[i].CenterBody, layout.Volumes[i].HalfExtentsBody));
                    }
                }
                if (dist > blastRadius)
                {
                    continue;
                }

                double falloff = 1.0 - dist / blastRadius;
                double partLoss = (blastStrength * falloff) / DeterministicMath.Max(20.0, vol.StructuralHp);
                int blastFinHalf = independentFinHalf ? (vol.CenterBody.Y < 0.0 ? 0 : 1) : -1;
                ApplyDirectVolumeDamage(
                    vol, partLoss, caliberMm, isExplosiveHit: true,
                    effectScale: DeterministicMath.Clamp(falloff, 0.25, 1.0),
                    blastIncendiary, projectile.Kind, projectile.TracerColor != TracerColorKind.None,
                    state, ref rng, ref struckControlRunMask, bestLocalHit, blastFinHalf);
                if (vol.PartId == AirframePartId.Cockpit)
                {
                    ApplyPilotBlastExposure(vol, blastStrength, falloff, caliberMm, state, ref rng);
                }
            }

            // Explosive blast reach onto typed propulsion/fluid subsystem volumes and external drop tanks.
            for (int i = 0; i < layout.SubSystemVolumes.Length; i++)
            {
                DamagePartVolume sub = layout.SubSystemVolumes[i];
                if (state.IsDetached(sub.PartId))
                {
                    continue;
                }
                double dist = DistanceToAabb(bestLocalHit, sub.CenterBody, sub.HalfExtentsBody);
                if (dist > blastRadius)
                {
                    continue;
                }
                double falloff = 1.0 - dist / blastRadius;
                double subLoss = (blastStrength * falloff) / DeterministicMath.Max(15.0, sub.StructuralHp);
                ApplySubSystemDamage(sub, subLoss, caliberMm, isExplosiveHit: true,
                    DeterministicMath.Clamp(falloff, 0.25, 1.0), blastIncendiary, state, ref rng);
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
                    double dist = DistanceToAabb(bestLocalHit, cBody, hBody);
                    if (dist > blastRadius)
                    {
                        continue;
                    }
                    double falloff = DeterministicMath.Clamp(1.0 - dist / blastRadius, 0.25, 1.0);
                    stores.PunctureDropTankStation(s, TankPunctureAreaCm2(caliberMm, true) * falloff, blastIncendiary, ref rng);
                }
            }

            // SAPHE also leaves minor residual direct hit on entry volume.
            if (projectile.Kind == AmmunitionKind.SemiArmorPiercingIncendiary)
            {
                int firstFinHalf = state.FinCount >= 2
                    && (firstHitVol.PartId == AirframePartId.Fin || firstHitVol.PartId == AirframePartId.Rudder)
                    ? (firstHitVol.CenterBody.Y < 0.0 ? 0 : 1)
                    : -1;
                ApplyDirectVolumeDamage(
                    firstHitVol, 0.12, caliberMm, isExplosiveHit: true,
                    effectScale: 1.0, incendiary: true, projectile.Kind,
                    projectile.TracerColor != TracerColorKind.None, state, ref rng,
                    ref struckControlRunMask, bestLocalHit, firstFinHalf);
            }
        }

        firstImpactWorld = targetPosition + targetOrientation.Rotate(bestLocalHit);
        return true;
    }

    private static double ResolveCaliberMm(Projectile projectile)
    {
        if (projectile.CaliberMm > 0.0)
        {
            return projectile.CaliberMm;
        }

        if (projectile.ExplosiveMassKg >= 0.05)
        {
            return 30.0;
        }

        if (projectile.ExplosiveMassKg > 0.005 || projectile.Damage >= 8.0)
        {
            return 20.0;
        }

        if (projectile.PenetrationMmRha >= 14.0 || projectile.Damage >= 3.0)
        {
            return 12.7;
        }

        return 7.7;
    }

    private static double CaliberKineticMultiplier(double caliberMm)
    {
        if (caliberMm <= 8.5)
        {
            return 0.65; // 7.62-7.92 mm rifle-caliber
        }

        if (caliberMm <= 14.0)
        {
            return 2.30; // 12.7-13 mm heavy MG (~3.5x rifle-caliber)
        }

        if (caliberMm <= 22.0)
        {
            return 2.80; // 15-20 mm cannon AP/ball
        }

        return 3.40; // 30 mm heavy cannon AP/APCR
    }

    private static double TankPunctureAreaCm2(double caliberMm, bool isExplosiveHit)
    {
        if (caliberMm <= 8.5)
        {
            return isExplosiveHit ? 0.9 : 0.6;
        }

        if (caliberMm <= 14.0)
        {
            return isExplosiveHit ? 2.5 : 2.1;
        }

        if (caliberMm <= 22.0)
        {
            return isExplosiveHit ? 7.5 : 4.5; // HE tear defeats 6.0 cm^2 self-sealing limit
        }

        return isExplosiveHit ? 18.0 : 9.0; // 30 mm catastrophic tear
    }

    private static double EngineFluidLeakPerSecond(double caliberMm, bool isExplosiveHit)
    {
        if (caliberMm <= 8.5)
        {
            return isExplosiveHit ? 0.025 : 0.018; // ~40-56 s delayed failure
        }

        if (caliberMm <= 14.0)
        {
            return isExplosiveHit ? 0.06 : 0.045; // ~17-22 s failure
        }

        if (caliberMm <= 22.0)
        {
            return isExplosiveHit ? 0.13 : (caliberMm < 18.0 ? 0.085 : 0.105); // ~8-12 s failure
        }

        return isExplosiveHit ? 0.24 : 0.19; // ~4-5 s rapid failure
    }

    private static void ComputeSkinPerforation(
        double caliberMm, bool isExplosiveHit, double effectScale, double normalizedLoss,
        out double holeAreaM2, out double petalFactor)
    {
        if (!isExplosiveHit)
        {
            double radiusM = 0.00075 * caliberMm;
            holeAreaM2 = DeterministicMath.Pi * radiusM * radiusM * (2.5 + 4.0 * normalizedLoss) * effectScale;
            petalFactor = caliberMm >= 14.0 ? 1.25 : 1.0;
            return;
        }

        if (caliberMm <= 14.0)
        {
            holeAreaM2 = 0.015 * effectScale;
            petalFactor = 1.65;
        }
        else if (caliberMm <= 22.0)
        {
            holeAreaM2 = (0.055 + 0.08 * normalizedLoss) * effectScale;
            petalFactor = 2.0;
        }
        else
        {
            holeAreaM2 = (0.12 + 0.16 * normalizedLoss) * effectScale;
            petalFactor = 2.35;
        }
    }

    private static void ApplyDirectVolumeDamage(
        in DamagePartVolume vol,
        double normalizedLoss,
        double caliberMm,
        bool isExplosiveHit,
        double effectScale,
        bool incendiary,
        AmmunitionKind projectileKind,
        bool isTracer,
        AirframeDamageState state,
        ref DeterministicRandom rng,
        ref int struckControlRunMask,
        Vec3 localHit,
        int finHalf = -1)
    {
        if (normalizedLoss <= 0.0)
        {
            return;
        }

        ComputeSkinPerforation(caliberMm, isExplosiveHit, effectScale, normalizedLoss,
            out double holeAreaM2, out double petalFactor);
        if (finHalf >= 0 && vol.PartId == AirframePartId.Fin)
        {
            state.DamageFinHalf(finHalf, normalizedLoss, holeAreaM2, petalFactor);
        }
        else if (finHalf >= 0 && vol.PartId == AirframePartId.Rudder)
        {
            state.DamageRudderHalf(finHalf, normalizedLoss, holeAreaM2, petalFactor);
        }
        else
        {
            state.DamagePart(vol.PartId, normalizedLoss, holeAreaM2, petalFactor);
        }

        if (AirframePartHierarchy.IsControlSurface(vol.PartId))
        {
            ResolveControlSurfaceHingeHit(vol, normalizedLoss, isExplosiveHit, state, ref rng, finHalf);
            return;
        }

        switch (vol.PartId)
        {
            case AirframePartId.Engine0:
            case AirframePartId.Engine1:
            case AirframePartId.Engine2:
            case AirframePartId.Engine3:
            {
                int engIdx = (int)vol.PartId - (int)AirframePartId.Engine0;
                double leak = EngineFluidLeakPerSecond(caliberMm, isExplosiveHit) * effectScale;
                CoolingType cooling = state.EngineCoolingTypeAt(engIdx);
                if (cooling == CoolingType.Liquid)
                {
                    state.DamageEngineCoolantSite(engIdx, CoolantBreachType.Jacket, leak);
                    state.DamageEngineOilSite(engIdx, pressurizedCooler: true, leak * 0.65);
                }
                else if (cooling == CoolingType.AirRadial)
                {
                    // Air-cooled radial/rotary: zero liquid coolant loop! Cylinder knock-out + baffle degradation + crankcase oil.
                    int deadCount = (isExplosiveHit && caliberMm >= 18.0 && normalizedLoss > 0.25) ? 2 : 1;
                    bool knockCylinder = normalizedLoss >= 0.06 || isExplosiveHit
                        || (normalizedLoss >= 0.012
                            && rng.NextDouble() < DeterministicMath.Clamp(normalizedLoss * 6.5, 0.12, 0.65));
                    if (knockCylinder)
                    {
                        state.KnockOutCylinder(engIdx, deadCount);
                    }
                    state.DamageEngineBaffles(engIdx, DeterministicMath.Clamp(normalizedLoss * 0.90, 0.05, 0.55));
                    bool oilBreach = normalizedLoss >= 0.14 || isExplosiveHit
                        || (normalizedLoss >= 0.012
                            && rng.NextDouble() < DeterministicMath.Clamp(normalizedLoss * 4.5, 0.10, 0.50));
                    if (oilBreach)
                    {
                        state.DamageEngineOilSite(engIdx, pressurizedCooler: false, leak * 0.45);
                    }
                }
                else if (cooling == CoolingType.AxialJet)
                {
                    // Axial turbojet (Jumo 004B): compressor/turbine blade damage + bearing oil + tailpipe fire hook.
                    double bladeLoss = DeterministicMath.Clamp(normalizedLoss * (isExplosiveHit ? 1.45 : 1.05), 0.06, 0.65);
                    state.DamageJetBlades(engIdx, bladeLoss);
                    state.DamageEngineOilSite(engIdx, pressurizedCooler: true, leak * 0.50);
                    if (incendiary || (isExplosiveHit && normalizedLoss > 0.18))
                    {
                        state.RaiseEvent(AirframeDamageEventFlags.TailpipeFireIgnite);
                        state.IgniteEngine(engIdx, isExplosiveHit ? 0.60 : 0.45, FireClass.Tailpipe);
                    }
                }
                else if (cooling == CoolingType.Rocket)
                {
                    // Hypergolic rocket chamber / turbopump breach: severe hit mixes residual T-Stoff & C-Stoff.
                    if (normalizedLoss > 0.22 || isExplosiveHit || incendiary)
                    {
                        state.CheckHypergolicReactivity(forceCrossBreach: true);
                    }
                }

                if (cooling != CoolingType.AxialJet && cooling != CoolingType.Rocket && incendiary)
                {
                    double engFireChance = normalizedLoss > 0.18
                        ? 0.25
                        : (normalizedLoss >= 0.025
                            ? DeterministicMath.Clamp(normalizedLoss * 2.2, 0.08, 0.25)
                            : 0.0);
                    if (engFireChance > 0.0 && rng.NextDouble() < engFireChance)
                    {
                        FireClass engFireClass = isExplosiveHit && caliberMm >= 18.0
                            ? FireClass.PressurizedFuelLine
                            : FireClass.EngineOilFuel;
                        state.IgniteEngine(engIdx, isExplosiveHit ? 0.55 : 0.40, engFireClass);
                    }
                }
                if (normalizedLoss > 0.45 || (isExplosiveHit && normalizedLoss > 0.28))
                {
                    state.StickEngineControls(engIdx);
                }
                break;
            }
            case AirframePartId.Propeller0:
            case AirframePartId.Propeller1:
            case AirframePartId.Propeller2:
            case AirframePartId.Propeller3:
            {
                int engIdx = (int)vol.PartId - (int)AirframePartId.Propeller0;
                if (normalizedLoss > 0.25)
                {
                    state.DamagePart((AirframePartId)((int)AirframePartId.Engine0 + engIdx), normalizedLoss * 0.20);
                }
                break;
            }
            case AirframePartId.GearMainL:
            case AirframePartId.GearMainR:
            case AirframePartId.GearTailOrNose:
                if (normalizedLoss > 0.35 || (isExplosiveHit && normalizedLoss > 0.22))
                {
                    state.FailEquipment(EquipmentFailureFlags.Hydraulics);
                }
                break;
            case AirframePartId.FuelTankMain:
                state.PunctureTank(
                    0, TankPunctureAreaCm2(caliberMm, isExplosiveHit) * effectScale,
                    vol.SelfSealing, incendiary, ref rng,
                    blastTear: isExplosiveHit && caliberMm >= 18.0,
                    pressurizedLine: false,
                    caliberMm: caliberMm,
                    projectileKind: projectileKind,
                    isTracer: isTracer,
                    isExplosiveHit: isExplosiveHit);
                break;
            case AirframePartId.FuelTankWingL:
                state.PunctureTank(
                    1, TankPunctureAreaCm2(caliberMm, isExplosiveHit) * effectScale,
                    vol.SelfSealing, incendiary, ref rng,
                    blastTear: isExplosiveHit && caliberMm >= 18.0,
                    pressurizedLine: false,
                    caliberMm: caliberMm,
                    projectileKind: projectileKind,
                    isTracer: isTracer,
                    isExplosiveHit: isExplosiveHit);
                break;
            case AirframePartId.FuelTankWingR:
                state.PunctureTank(
                    2, TankPunctureAreaCm2(caliberMm, isExplosiveHit) * effectScale,
                    vol.SelfSealing, incendiary, ref rng,
                    blastTear: isExplosiveHit && caliberMm >= 18.0,
                    pressurizedLine: false,
                    caliberMm: caliberMm,
                    projectileKind: projectileKind,
                    isTracer: isTracer,
                    isExplosiveHit: isExplosiveHit);
                break;
            case AirframePartId.Cockpit:
                if (normalizedLoss > 0.18 || state.GetIntegrity(AirframePartId.Cockpit) < 0.72)
                {
                    state.FailEquipment(EquipmentFailureFlags.Instruments);
                }
                if (normalizedLoss > 0.30 || state.GetIntegrity(AirframePartId.Cockpit) < 0.50)
                {
                    state.FailEquipment(EquipmentFailureFlags.Electrical | EquipmentFailureFlags.Radio);
                }
                break;
            case AirframePartId.FuselageCenter:
                if (normalizedLoss > 0.38 || (isExplosiveHit && normalizedLoss > 0.22))
                {
                    state.FailEquipment(EquipmentFailureFlags.Electrical | EquipmentFailureFlags.Hydraulics);
                }
                if (normalizedLoss > 0.32 || (isExplosiveHit && normalizedLoss > 0.18)
                    || ((normalizedLoss >= 0.035 || state.GetIntegrity(AirframePartId.FuselageCenter) < 0.65)
                        && rng.NextDouble() < DeterministicMath.Clamp(normalizedLoss * 2.2, 0.06, 0.30)))
                {
                    ResolveFuselageControlRunHit(
                        vol, normalizedLoss, isExplosiveHit, localHit, state, ref rng, ref struckControlRunMask);
                }
                break;
            case AirframePartId.FuselageRear:
                if (normalizedLoss > 0.28 || (isExplosiveHit && normalizedLoss > 0.16)
                    || ((normalizedLoss >= 0.035 || state.GetIntegrity(AirframePartId.FuselageRear) < 0.65)
                        && rng.NextDouble() < DeterministicMath.Clamp(normalizedLoss * 2.2, 0.06, 0.30)))
                {
                    ResolveFuselageControlRunHit(
                        vol, normalizedLoss, isExplosiveHit, localHit, state, ref rng, ref struckControlRunMask);
                }
                break;
            case AirframePartId.FuselageFront:
                if (normalizedLoss > 0.35 || (isExplosiveHit && normalizedLoss > 0.22)
                    || (state.GetIntegrity(AirframePartId.FuselageFront) < 0.50 && rng.NextDouble() < 0.25))
                {
                    state.FailEquipment(EquipmentFailureFlags.GunsNose);
                }
                break;
            case AirframePartId.WingInnerL:
                if (normalizedLoss > 0.15)
                {
                    state.DamagePart(AirframePartId.FlapL, normalizedLoss * 0.35);
                }
                if (normalizedLoss > 0.32 || (isExplosiveHit && normalizedLoss > 0.18)
                    || ((normalizedLoss >= 0.035 || state.GetIntegrity(AirframePartId.WingInnerL) < 0.65)
                        && rng.NextDouble() < DeterministicMath.Clamp(normalizedLoss * 2.2, 0.06, 0.30)))
                {
                    ResolveWingControlRunHit(
                        ControlRunAxis.AileronL, AirframePartId.AileronL, normalizedLoss, isExplosiveHit,
                        state, ref rng, ref struckControlRunMask);
                }
                if (normalizedLoss > 0.45 || (state.GetIntegrity(AirframePartId.WingInnerL) < 0.45 && rng.NextDouble() < 0.25))
                {
                    state.FailEquipment(EquipmentFailureFlags.GunsLeft);
                }
                break;
            case AirframePartId.WingInnerR:
                if (normalizedLoss > 0.15)
                {
                    state.DamagePart(AirframePartId.FlapR, normalizedLoss * 0.35);
                }
                if (normalizedLoss > 0.32 || (isExplosiveHit && normalizedLoss > 0.18)
                    || ((normalizedLoss >= 0.035 || state.GetIntegrity(AirframePartId.WingInnerR) < 0.65)
                        && rng.NextDouble() < DeterministicMath.Clamp(normalizedLoss * 2.2, 0.06, 0.30)))
                {
                    ResolveWingControlRunHit(
                        ControlRunAxis.AileronR, AirframePartId.AileronR, normalizedLoss, isExplosiveHit,
                        state, ref rng, ref struckControlRunMask);
                }
                if (normalizedLoss > 0.45 || (state.GetIntegrity(AirframePartId.WingInnerR) < 0.45 && rng.NextDouble() < 0.25))
                {
                    state.FailEquipment(EquipmentFailureFlags.GunsRight);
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

    private static void ResolveControlSurfaceHingeHit(
        in DamagePartVolume vol,
        double normalizedLoss,
        bool isExplosiveHit,
        AirframeDamageState state,
        ref DeterministicRandom rng,
        int finHalf)
    {
        AirframePartId part = vol.PartId;
        if (state.IsDetached(part))
        {
            return;
        }

        // On twin-fin aircraft, a hinge hit on one rudder does not jam or free-float the independent opposite rudder.
        if (part == AirframePartId.Rudder && state.FinCount >= 2 && finHalf >= 0)
        {
            int otherHalf = 1 - finHalf;
            if (state.RudderHalfIntegrity(otherHalf) > 0.45)
            {
                if (normalizedLoss >= 0.12 && rng.NextDouble() < (isExplosiveHit ? 0.50 : 0.30))
                {
                    state.DamageMassBalance(part, DeterministicMath.Clamp(normalizedLoss * 0.65, 0.10, 0.50));
                }
                return;
            }
        }

        // Mass-balance horn/weight damage lowers aeroelastic flutter onset speed (Spec 0157).
        double mbRoll = rng.NextDouble();
        double mbThreshold = isExplosiveHit ? 0.65 : 0.42;
        if (normalizedLoss >= 0.12 && mbRoll < mbThreshold)
        {
            double mbLoss = DeterministicMath.Clamp(normalizedLoss * (isExplosiveHit ? 1.85 : 1.35), 0.15, 1.0);
            state.DamageMassBalance(part, mbLoss);
        }

        // Independent trim-tab hit (separate from primary cables/bellcrank).
        int trimAxis = part switch
        {
            AirframePartId.ElevatorL or AirframePartId.ElevatorR => 0,
            AirframePartId.AileronL or AirframePartId.AileronR => 1,
            AirframePartId.Rudder => 2,
            _ => -1,
        };
        if (trimAxis >= 0 && normalizedLoss >= 0.18 && rng.NextDouble() < 0.28)
        {
            state.DamageTrimTab(trimAxis, DeterministicMath.Clamp(normalizedLoss * 1.4, 0.25, 1.0));
        }

        // Medium/heavy hinge/bellcrank hit deterministically selects Restricted, Jammed (at impact deflection), or FreeFloat.
        bool hingeTriggered = normalizedLoss >= 0.14 || isExplosiveHit
            || (normalizedLoss >= 0.03 && rng.NextDouble() < normalizedLoss * 1.8);
        if (!hingeTriggered)
        {
            return;
        }
        if (state.IsJammed(part))
        {
            return;
        }

        double hingeRoll = rng.NextDouble();
        bool isFlap = part is AirframePartId.FlapL or AirframePartId.FlapR;
        bool isPushrod = state.LinkageKind == ControlLinkageKind.Pushrod;
        double jamProb = isFlap ? 0.62 : (isPushrod ? 0.56 : 0.48);
        double restrictEnd = isFlap ? 0.88 : 0.78;
        double impactDeflection = state.CurrentSurfaceDeflection(part);

        if (hingeRoll < jamProb)
        {
            state.JamPart(part, impactDeflection);
        }
        else if (hingeRoll < restrictEnd && !state.IsFreeFloating(part))
        {
            double cap = DeterministicMath.Clamp(0.72 - normalizedLoss * 0.60, 0.28, 0.70);
            state.RestrictPart(part, cap);
        }
        else
        {
            state.SetFreeFloating(part);
        }
    }

    private static void ResolveFuselageControlRunHit(
        in DamagePartVolume vol,
        double normalizedLoss,
        bool isExplosiveHit,
        Vec3 localHit,
        AirframeDamageState state,
        ref DeterministicRandom rng,
        ref int struckControlRunMask)
    {
        // Route spatially: dorsal/upper fuselage hits bias rudder cables; mid/lower bias elevator runs.
        double relZ = localHit.Z - vol.CenterBody.Z;
        ControlRunAxis axis = relZ < -0.15 * vol.HalfExtentsBody.Z
            ? ControlRunAxis.Rudder
            : (relZ > 0.15 * vol.HalfExtentsBody.Z
                ? ControlRunAxis.Elevator
                : (rng.NextDouble() < 0.55 ? ControlRunAxis.Elevator : ControlRunAxis.Rudder));

        int bit = 1 << (int)axis;
        if ((struckControlRunMask & bit) != 0)
        {
            return;
        }
        struckControlRunMask |= bit;

        double severity = normalizedLoss + (isExplosiveHit ? 0.18 : 0.0);
        AirframePartId refPart = axis == ControlRunAxis.Elevator ? AirframePartId.ElevatorL : AirframePartId.Rudder;
        double currentDefl = state.CurrentSurfaceDeflection(refPart);
        ControlLinkageState effect = SelectLinkageHitEffect(severity, state.LinkageKind, ref rng);
        double cap = DeterministicMath.Clamp(0.75 - severity * 0.50, 0.30, 0.70);
        state.HitControlRun(axis, effect, currentDefl, cap);
    }

    private static void ResolveWingControlRunHit(
        ControlRunAxis axis,
        AirframePartId surfacePart,
        double normalizedLoss,
        bool isExplosiveHit,
        AirframeDamageState state,
        ref DeterministicRandom rng,
        ref int struckControlRunMask)
    {
        int bit = 1 << (int)axis;
        if ((struckControlRunMask & bit) != 0)
        {
            return;
        }
        struckControlRunMask |= bit;

        double severity = normalizedLoss + (isExplosiveHit ? 0.15 : 0.0);
        double currentDefl = state.CurrentSurfaceDeflection(surfacePart);
        ControlLinkageState effect = SelectLinkageHitEffect(severity, state.LinkageKind, ref rng);
        double cap = DeterministicMath.Clamp(0.75 - severity * 0.50, 0.30, 0.70);
        state.HitControlRun(axis, effect, currentDefl, cap);
    }

    private static ControlLinkageState SelectLinkageHitEffect(
        double severity, ControlLinkageKind linkageKind, ref DeterministicRandom rng)
    {
        double roll = rng.NextDouble();
        if (severity >= 0.48)
        {
            // Heavy hit: pushrods can jam on bend, cables cleanly sever.
            return linkageKind == ControlLinkageKind.Pushrod && roll < 0.35
                ? ControlLinkageState.Jammed
                : ControlLinkageState.Severed;
        }
        if (severity >= 0.30)
        {
            double severCut = linkageKind == ControlLinkageKind.Cable ? 0.55 : 0.38;
            double jamCut = linkageKind == ControlLinkageKind.Pushrod ? 0.78 : 0.70;
            if (roll < severCut)
            {
                return ControlLinkageState.Severed;
            }
            return roll < jamCut ? ControlLinkageState.Jammed : ControlLinkageState.Restricted;
        }
        return ControlLinkageState.Restricted;
    }

    private static void ResolveSubSystemKineticPass(
        Vec3 localA,
        Vec3 localB,
        Vec3 segDir,
        Projectile projectile,
        double caliberMm,
        double caliberKineticMult,
        double keFactor,
        bool isExplosive,
        DamagePartVolume[] subVolumes,
        AirframeDamageState state,
        ref DeterministicRandom rng,
        ref double penBudgetMm,
        ref bool anyHit,
        ref double bestT,
        ref Vec3 bestLocalHit)
    {
        if (subVolumes.Length == 0)
        {
            return;
        }

        double subPen = DeterministicMath.Max(penBudgetMm, projectile.PenetrationMmRha * keFactor * 0.65);
        bool directIncendiary = projectile.Incendiary || projectile.Kind == AmmunitionKind.Incendiary;
        for (int i = 0; i < subVolumes.Length; i++)
        {
            DamagePartVolume sub = subVolumes[i];
            if (state.IsDetached(sub.PartId))
            {
                continue;
            }
            if (!IntersectSegmentAabb(localA, localB, sub.CenterBody, sub.HalfExtentsBody, out double tEnter, out Vec3 normalLocal))
            {
                continue;
            }

            if (tEnter < bestT)
            {
                bestT = tEnter;
                bestLocalHit = localA + (localB - localA) * tEnter;
            }
            anyHit = true;

            if (isExplosive && projectile.Kind != AmmunitionKind.SemiArmorPiercingIncendiary)
            {
                continue;
            }

            double cosTheta = DeterministicMath.Abs(segDir.Dot(normalLocal));
            double effectiveArmor = sub.ArmorMmRha / DeterministicMath.Max(0.25, cosTheta);
            if (subPen < effectiveArmor)
            {
                continue;
            }
            subPen = DeterministicMath.Max(0.0, subPen - effectiveArmor);
            double loss = (projectile.Damage * caliberKineticMult * keFactor) / DeterministicMath.Max(15.0, sub.StructuralHp);
            ApplySubSystemDamage(sub, loss, caliberMm, isExplosiveHit: false, 1.0, directIncendiary, state, ref rng);
        }
    }

    private static void ResolveDropTankKineticPass(
        Vec3 localA,
        Vec3 localB,
        Projectile projectile,
        double caliberMm,
        bool isExplosive,
        StoreSystem stores,
        ref DeterministicRandom rng,
        ref bool anyHit,
        ref double bestT,
        ref Vec3 bestLocalHit)
    {
        int stationCount = stores.StationCount;
        bool directIncendiary = projectile.Incendiary || projectile.Kind == AmmunitionKind.Incendiary;
        for (int s = 0; s < stationCount; s++)
        {
            if (!stores.TryGetActiveDropTankVolume(s, out Vec3 cBody, out Vec3 hBody, out _))
            {
                continue;
            }
            if (!IntersectSegmentAabb(localA, localB, cBody, hBody, out double tEnter, out _))
            {
                continue;
            }
            if (tEnter < bestT)
            {
                bestT = tEnter;
                bestLocalHit = localA + (localB - localA) * tEnter;
            }
            anyHit = true;
            if (!isExplosive || projectile.Kind == AmmunitionKind.SemiArmorPiercingIncendiary)
            {
                stores.PunctureDropTankStation(s, TankPunctureAreaCm2(caliberMm, false), directIncendiary, ref rng);
            }
        }
    }

    private static void ApplySubSystemDamage(
        in DamagePartVolume sub,
        double normalizedLoss,
        double caliberMm,
        bool isExplosiveHit,
        double effectScale,
        bool incendiary,
        AirframeDamageState state,
        ref DeterministicRandom rng)
    {
        if (normalizedLoss <= 0.0)
        {
            return;
        }

        int engIdx = sub.SubSystemIndex >= 0
            ? sub.SubSystemIndex
            : (sub.PartId is >= AirframePartId.Engine0 and <= AirframePartId.Engine3
                ? (int)sub.PartId - (int)AirframePartId.Engine0
                : 0);

        switch (sub.SubSystem)
        {
            case DamageSubSystem.Radiator:
            {
                // Spec 0158 drain timelines: .303/.50 -> 60-180 s (0.006-0.016/s), 20 mm -> 15-45 s (0.025-0.065/s).
                double rate = caliberMm <= 8.5
                    ? 0.0075
                    : caliberMm <= 14.0
                        ? 0.014
                        : isExplosiveHit ? 0.045 : 0.032;
                state.DamageEngineCoolantSite(engIdx, CoolantBreachType.Radiator, rate * effectScale);
                break;
            }
            case DamageSubSystem.CoolantHeader:
            {
                // Spec 0158 drain timeline: 20-60 s + immediate vapor lock.
                double rate = caliberMm <= 8.5 ? 0.018 : caliberMm <= 14.0 ? 0.030 : 0.050;
                state.DamageEngineCoolantSite(engIdx, CoolantBreachType.Header, rate * effectScale);
                break;
            }
            case DamageSubSystem.OilCooler:
            {
                // Spec 0158 pressurized cooler/gallery: 20-90 s drain.
                double rate = caliberMm <= 8.5 ? 0.014 : caliberMm <= 14.0 ? 0.026 : 0.048;
                state.DamageEngineOilSite(engIdx, pressurizedCooler: true, rate * effectScale);
                if (incendiary && rng.NextDouble() < 0.22)
                {
                    state.IgniteEngine(engIdx, 0.38, FireClass.EngineOilFuel);
                }
                break;
            }
            case DamageSubSystem.OilTank:
            {
                // Spec 0158 gravity oil tank: 90-300 s drain.
                double rate = caliberMm <= 8.5 ? 0.0045 : caliberMm <= 14.0 ? 0.0075 : 0.012;
                state.DamageEngineOilSite(engIdx, pressurizedCooler: false, rate * effectScale);
                if (incendiary && rng.NextDouble() < 0.20)
                {
                    state.IgniteEngine(engIdx, 0.35, FireClass.EngineOilFuel);
                }
                break;
            }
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
