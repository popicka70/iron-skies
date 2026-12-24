using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Vehicles;

/// <summary>
/// Zero-allocation deterministic directional RHA ballistic and blast damage solver for
/// ground vehicles and railway rolling stock (Spec 0063, ADR-0033).
/// </summary>
public static class GroundVehicleDamage
{
    public const double RicochetCosThreshold = 0.309; // cos(72 deg)
    public const double MinEffectiveCos = 0.25;

    /// <summary>Result of resolving one projectile hit against a vehicle/car.</summary>
    public readonly record struct BallisticHitResult(
        bool Hit,
        bool Penetrated,
        bool Ricocheted,
        bool BoilerRuptured,
        VehicleHitboxZone Zone,
        double EffectiveArmorMm,
        double PenetrationBudgetMm,
        double DamageApplied);

    /// <summary>
    /// Evaluates one projectile segment in world ENU against a vehicle/car's <c>1..3</c>
    /// oriented hitboxes using obliquity-adjusted directional RHA thickness.
    /// </summary>
    public static BallisticHitResult ApplyProjectileHit(
        VehicleArchetype archetype,
        ref VehicleDamageState state,
        Vec3 vehiclePos,
        Quat vehicleOrientation,
        Vec3 worldSegStart,
        Vec3 worldSegEnd,
        double caliberMm,
        double penetrationMmRha,
        AmmunitionKind ammoKind,
        double kineticDamage,
        double explosiveMassKg,
        bool incendiary,
        ref DeterministicRandom rng)
    {
        if (state.IsDestroyed)
        {
            return default;
        }

        Vec3 localA = vehicleOrientation.InverseRotate(worldSegStart - vehiclePos);
        Vec3 localB = vehicleOrientation.InverseRotate(worldSegEnd - vehiclePos);
        Vec3 segDir = (localB - localA).NormalizedOrZero();

        double bestT = 2.0;
        Vec3 hitNormal = Vec3.UnitZ;
        VehicleHitbox hitBox = default;
        bool found = false;

        for (int i = 0; i < archetype.Hitboxes.Length; i++)
        {
            VehicleHitbox hb = archetype.Hitboxes[i];
            var center = new Vec3(hb.CenterX, hb.CenterY, hb.CenterZ);
            var half = new Vec3(hb.HalfX, hb.HalfY, hb.HalfZ);
            if (IntersectSegmentAabb(localA, localB, center, half, out double tEnter, out Vec3 normal))
            {
                if (tEnter < bestT)
                {
                    bestT = tEnter;
                    hitNormal = normal;
                    hitBox = hb;
                    found = true;
                }
            }
        }

        if (!found)
        {
            return default;
        }

        double faceRha = SelectDirectionalRha(archetype.Armor, hitNormal) * hitBox.ArmorScale;
        double cosTheta = DeterministicMath.Abs(segDir.Dot(hitNormal));
        if (cosTheta < RicochetCosThreshold && faceRha >= 3.0)
        {
            return new BallisticHitResult(true, false, true, false, hitBox.Zone, faceRha / MinEffectiveCos, penetrationMmRha, 0.0);
        }

        double effectiveRha = faceRha / DeterministicMath.Max(MinEffectiveCos, cosTheta);
        bool isExplosive = explosiveMassKg > 0.0 ||
            ammoKind is AmmunitionKind.HighExplosive or AmmunitionKind.HighExplosiveIncendiary or AmmunitionKind.Minengeschoss;

        // Check penetration: AP/kinetic vs directional RHA; heavy HE/cannon overmatches thin plates.
        bool penetrated = penetrationMmRha >= effectiveRha;
        if (!penetrated && isExplosive && caliberMm >= 30.0 && effectiveRha <= 35.0)
        {
            penetrated = true;
        }

        if (!penetrated)
        {
            // Exposed flak crews and open-top mounts can still be suppressed by nearby fire.
            if (archetype.CargoHazard == CargoHazardClass.FlakMount && hitBox.Zone == VehicleHitboxZone.TurretOrAa)
            {
                state.FlakSuppressionS = DeterministicMath.Max(state.FlakSuppressionS, 6.0);
            }

            return new BallisticHitResult(true, false, false, false, hitBox.Zone, effectiveRha, penetrationMmRha, 0.0);
        }

        double dmg = kineticDamage + explosiveMassKg * 450.0;
        if (archetype.IsSoftTarget && caliberMm >= 7.0)
        {
            dmg *= 1.35;
        }

        bool boilerRuptured = false;
        if (hitBox.Zone == VehicleHitboxZone.EngineOrBoiler)
        {
            state.EngineHp = DeterministicMath.Max(0.0, state.EngineHp - dmg);
            state.StructuralHp = DeterministicMath.Max(0.0, state.StructuralHp - dmg * 0.45);
            if (state.EngineHp <= 0.0 && archetype.IsLocomotive && !state.BoilerRuptured && caliberMm >= 12.0)
            {
                state.BoilerRuptured = true;
                boilerRuptured = true;
                state.Stage = state.Stage < VehicleDamageStage.Immobilized ? VehicleDamageStage.Immobilized : state.Stage;
            }
            else if (state.EngineHp <= 0.0 && state.Stage == VehicleDamageStage.Intact)
            {
                state.Stage = VehicleDamageStage.Immobilized;
            }
        }
        else if (hitBox.Zone == VehicleHitboxZone.TurretOrAa)
        {
            state.StructuralHp = DeterministicMath.Max(0.0, state.StructuralHp - dmg * 0.65);
            if (archetype.CargoHazard == CargoHazardClass.FlakMount)
            {
                state.FlakSuppressionS = DeterministicMath.Max(state.FlakSuppressionS, 12.0);
                if (caliberMm >= 12.0 || dmg >= 25.0)
                {
                    state.FlakDestroyed = true;
                }
            }
        }
        else
        {
            state.StructuralHp = DeterministicMath.Max(0.0, state.StructuralHp - dmg);
        }

        // Fuel/ammo ignition via incendiary/HE or deep penetration.
        bool isIncendiaryRound = incendiary || ammoKind == AmmunitionKind.Incendiary;
        bool canIgnite = isIncendiaryRound || isExplosive || caliberMm >= 12.7;
        if (archetype.CargoHazard == CargoHazardClass.Fuel && canIgnite && (archetype.Hazard.AllowCannonIncendiary || explosiveMassKg > 0.0))
        {
            if (state.Stage < VehicleDamageStage.Burning)
            {
                state.Stage = VehicleDamageStage.Burning;
                state.BurningTimerS = 0.0;
                double minD = DeterministicMath.Max(1.0, archetype.Hazard.BleveDelayMinS);
                double maxD = DeterministicMath.Max(minD, archetype.Hazard.BleveDelayMaxS);
                state.HazardCountdownS = minD + (maxD - minD) * rng.NextDouble();
            }
        }
        else if (archetype.CargoHazard == CargoHazardClass.Ammunition && (isExplosive || (isIncendiaryRound && caliberMm >= 12.7)))
        {
            if (state.Stage < VehicleDamageStage.Burning)
            {
                state.Stage = VehicleDamageStage.Burning;
                state.BurningTimerS = 0.0;
                state.HazardCountdownS = 1.5 + rng.NextDouble() * 4.0;
            }
        }

        AdvanceStageFromHp(ref state, archetype, canIgnite, ref rng);
        return new BallisticHitResult(true, true, false, boilerRuptured, hitBox.Zone, effectiveRha, penetrationMmRha, dmg);
    }

    /// <summary>Applies bomb or rocket blast damage and derailment impulse to a vehicle/car.</summary>
    public static bool ApplyBlastDamage(
        VehicleArchetype archetype,
        ref VehicleDamageState state,
        Vec3 vehiclePos,
        Vec3 blastPos,
        double blastRadiusM,
        double equivalentTntKg,
        ref DeterministicRandom rng)
    {
        if (state.IsDestroyed || blastRadiusM <= 0.0 || equivalentTntKg <= 0.0)
        {
            return false;
        }

        double effectiveRadius = blastRadiusM * 1.35;
        double dist = (vehiclePos - blastPos).Length;
        if (dist > effectiveRadius)
        {
            return false;
        }

        double falloff = 1.0 - (dist / effectiveRadius);
        double blastDmg = equivalentTntKg * 14.0 * falloff * falloff;
        // Heavy armour reduces light distant blast slightly, but close bombs/rockets destroy all targets.
        if (archetype.IsArmored && dist > blastRadiusM * 0.45)
        {
            blastDmg *= 0.55;
        }

        state.StructuralHp = DeterministicMath.Max(0.0, state.StructuralHp - blastDmg);
        state.EngineHp = DeterministicMath.Max(0.0, state.EngineHp - blastDmg * 0.8);
        state.LastBlastImpulse = equivalentTntKg * falloff;

        if (archetype.Domain == VehicleDomain.Rail && state.LastBlastImpulse >= 3.0)
        {
            state.DerailImpulsePending = true;
        }

        if (archetype.IsLocomotive && state.EngineHp <= 0.0)
        {
            state.BoilerRuptured = true;
        }

        if (archetype.CargoHazard == CargoHazardClass.FlakMount && dist <= blastRadiusM)
        {
            state.FlakDestroyed = true;
            state.FlakSuppressionS = 15.0;
        }

        if (archetype.CargoHazard is CargoHazardClass.Fuel or CargoHazardClass.Ammunition && falloff > 0.25)
        {
            if (state.Stage < VehicleDamageStage.Burning)
            {
                state.Stage = VehicleDamageStage.Burning;
                state.BurningTimerS = 0.0;
                double minD = archetype.CargoHazard == CargoHazardClass.Fuel
                    ? DeterministicMath.Max(2.0, archetype.Hazard.BleveDelayMinS)
                    : 0.8;
                double maxD = archetype.CargoHazard == CargoHazardClass.Fuel
                    ? DeterministicMath.Max(minD, archetype.Hazard.BleveDelayMaxS)
                    : 3.5;
                state.HazardCountdownS = minD + (maxD - minD) * rng.NextDouble();
            }
        }

        AdvanceStageFromHp(ref state, archetype, incendiaryOrBlast: true, ref rng);
        return true;
    }

    /// <summary>Advances burning/suppression/hazard countdowns and signals cargo detonation if due.</summary>
    public static bool StepDamageTimers(
        VehicleArchetype archetype,
        ref VehicleDamageState state,
        double dtSeconds,
        out VehicleHazardEventKind hazardKind)
    {
        hazardKind = VehicleHazardEventKind.SecondaryFire;
        if (state.FlakSuppressionS > 0.0)
        {
            state.FlakSuppressionS = DeterministicMath.Max(0.0, state.FlakSuppressionS - dtSeconds);
        }

        bool emitHazard = false;
        if (state.HazardCountdownS >= 0.0 && !state.HazardTriggered)
        {
            state.HazardCountdownS -= dtSeconds;
            if (state.HazardCountdownS <= 0.0)
            {
                state.HazardTriggered = true;
                state.HazardCountdownS = -1.0;
                state.Stage = VehicleDamageStage.Wrecked;
                state.StructuralHp = 0.0;
                state.EngineHp = 0.0;
                hazardKind = archetype.CargoHazard == CargoHazardClass.Ammunition
                    ? VehicleHazardEventKind.AmmoCookoff
                    : VehicleHazardEventKind.FuelBleve;
                emitHazard = archetype.Hazard.EquivalentTntKg > 0.0;
            }
        }

        if (state.Stage == VehicleDamageStage.Burning)
        {
            state.BurningTimerS += dtSeconds;
            if (state.BurningTimerS >= 28.0)
            {
                state.Stage = VehicleDamageStage.Wrecked;
            }
        }

        return emitHazard;
    }

    private static void AdvanceStageFromHp(
        ref VehicleDamageState state,
        VehicleArchetype archetype,
        bool incendiaryOrBlast,
        ref DeterministicRandom rng)
    {
        if (state.StructuralHp <= 0.0)
        {
            state.Stage = VehicleDamageStage.Wrecked;
            if (archetype.CargoHazard is CargoHazardClass.Fuel or CargoHazardClass.Ammunition && !state.HazardTriggered && state.HazardCountdownS < 0.0)
            {
                state.HazardCountdownS = 0.25 + rng.NextDouble() * 0.8;
            }

            return;
        }

        double ratio = state.StructuralHp / archetype.StructuralHp;
        if (ratio <= 0.35 && state.Stage < VehicleDamageStage.Burning)
        {
            state.Stage = incendiaryOrBlast ? VehicleDamageStage.Burning : VehicleDamageStage.Immobilized;
        }
        else if (ratio <= 0.65 && state.Stage == VehicleDamageStage.Intact && state.EngineHp <= archetype.EngineHp * 0.35)
        {
            state.Stage = VehicleDamageStage.Immobilized;
        }
    }

    private static double SelectDirectionalRha(in ArmorSpec armor, Vec3 localNormal)
    {
        double ax = DeterministicMath.Abs(localNormal.X);
        double ay = DeterministicMath.Abs(localNormal.Y);
        double az = DeterministicMath.Abs(localNormal.Z);
        if (az >= ax && az >= ay)
        {
            return localNormal.Z >= 0.0 ? armor.TopMm : armor.SideMm;
        }

        // Local +X = forward, -X = rear, +/-Y = side.
        if (ax >= ay)
        {
            return localNormal.X >= 0.0 ? armor.FrontMm : armor.RearMm;
        }

        return armor.SideMm;
    }

    /// <summary>Zero-allocation ray-segment vs axis-aligned box test.</summary>
    public static bool IntersectSegmentAabb(
        Vec3 a,
        Vec3 b,
        Vec3 center,
        Vec3 half,
        out double tEnter,
        out Vec3 normal)
    {
        tEnter = 0.0;
        double tExit = 1.0;
        normal = Vec3.UnitZ;
        Vec3 d = b - a;

        if (!ClipAxis(a.X - center.X, d.X, half.X, Vec3.UnitX, ref tEnter, ref tExit, ref normal)) return false;
        if (!ClipAxis(a.Y - center.Y, d.Y, half.Y, Vec3.UnitY, ref tEnter, ref tExit, ref normal)) return false;
        if (!ClipAxis(a.Z - center.Z, d.Z, half.Z, Vec3.UnitZ, ref tEnter, ref tExit, ref normal)) return false;
        return tEnter <= tExit;
    }

    private static bool ClipAxis(
        double origin,
        double dir,
        double half,
        Vec3 axisNormal,
        ref double tEnter,
        ref double tExit,
        ref Vec3 bestNormal)
    {
        if (DeterministicMath.Abs(dir) < 1e-12)
        {
            return origin >= -half && origin <= half;
        }

        double invD = 1.0 / dir;
        double t0 = (-half - origin) * invD;
        double t1 = (half - origin) * invD;
        Vec3 n0 = -axisNormal;
        if (t0 > t1)
        {
            (t0, t1) = (t1, t0);
            n0 = axisNormal;
        }

        if (t0 > tEnter)
        {
            tEnter = t0;
            bestNormal = n0;
        }

        if (t1 < tExit)
        {
            tExit = t1;
        }

        return tEnter <= tExit;
    }
}
