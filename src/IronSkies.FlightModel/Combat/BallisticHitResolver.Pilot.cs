using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Combat;

public static partial class BallisticHitResolver
{
    private const double ArmoredCockpitMinRhaMm = 4.0;
    private const double ArmoredTubMinRhaMm = 14.0;
    private const double StandardCanopyGlazingRhaMm = 1.2;

    /// <summary>
    /// Computes directional effective cockpit armor thickness (mm RHA) from the aircraft's
    /// configured <c>Cockpit</c> armor and projectile travel direction in body axes (+X forward,
    /// +Y starboard, +Z down):
    /// <list type="bullet">
    /// <item>Unarmored cockpits (&lt; 4 mm RHA: all WW1 open-cockpit fighters at 0 mm, Po-2, A6M2,
    /// transports) return their exact unarmored skin thickness from every angle.</item>
    /// <item>Armored WW2 cockpits (&gt;= 4 mm RHA) provide full seat-back steel plate from astern
    /// (<c>segDir.X &gt; 0.35</c>) and bulletproof windscreen/firewall from ahead (<c>segDir.X &lt; -0.35</c>),
    /// while pure lateral or steep overhead canopy shots meet thin canopy glazing (~1.2 mm RHA)
    /// unless the aircraft has an armored attack tub (&gt;= 14 mm RHA, e.g. Il-2M3, Hs 129, Me 262).</item>
    /// </list>
    /// Zero allocations.
    /// </summary>
    public static double ComputeEffectiveCockpitArmorMm(
        in DamagePartVolume cockpitVol,
        Vec3 segDirBody,
        Vec3 hitNormalBody)
    {
        double baseArmor = cockpitVol.ArmorMmRha;
        if (baseArmor < ArmoredCockpitMinRhaMm)
        {
            return baseArmor;
        }

        double absX = DeterministicMath.Abs(segDirBody.X);
        double absY = DeterministicMath.Abs(segDirBody.Y);
        bool armoredTub = baseArmor >= ArmoredTubMinRhaMm;

        // Astern (seat-back armor plate) or head-on (bulletproof windscreen + engine firewall).
        if (absX >= 0.35)
        {
            return baseArmor;
        }

        // Belly / lower fuselage fire coming upward (segDir.Z < -0.55): seat pan & floor armor.
        if (segDirBody.Z < -0.55)
        {
            return armoredTub ? baseArmor : baseArmor * 0.70;
        }

        // Steep overhead diving shot through canopy roof (segDir.Z > 0.60) or pure beam shot into glazing.
        if (segDirBody.Z > 0.60)
        {
            return armoredTub ? baseArmor * 0.35 : StandardCanopyGlazingRhaMm;
        }

        if (absY > 0.72)
        {
            return armoredTub ? baseArmor * 0.75 : StandardCanopyGlazingRhaMm;
        }

        // Oblique quartering canopy/coaming shots: partial sill/headrest armor coverage.
        return armoredTub ? baseArmor * 0.80 : baseArmor * 0.55;
    }

    /// <summary>
    /// Resolves ballistic penetration of the <c>Cockpit</c> volume against the seated pilot's
    /// anatomical sub-volumes (Head, Torso, Limbs) derived from the cockpit OBB. Zero allocations.
    /// </summary>
    private static void ResolvePilotKineticHit(
        Vec3 localA,
        Vec3 localB,
        in DamagePartVolume cockpitVol,
        double caliberMm,
        double keFactor,
        double projectileDamage,
        bool isExplosiveHit,
        AirframeDamageState state,
        ref DeterministicRandom rng)
    {
        if (state.IsPilotKilled)
        {
            return;
        }

        Vec3 c = cockpitVol.CenterBody;
        Vec3 h = cockpitVol.HalfExtentsBody;

        // Seated pilot anatomical sub-boxes inside Cockpit OBB (+X fwd, +Y right, +Z down),
        // cleanly separated in Z into upper Head, mid Torso, and lower Limb zones.
        Vec3 headCenter = new(c.X - 0.12 * h.X, c.Y, c.Z - 0.58 * h.Z);
        Vec3 headHalf = new(
            DeterministicMath.Min(0.16, 0.35 * h.X),
            DeterministicMath.Min(0.15, 0.42 * h.Y),
            DeterministicMath.Min(0.15, 0.26 * h.Z));

        Vec3 torsoCenter = new(c.X - 0.08 * h.X, c.Y, c.Z - 0.04 * h.Z);
        Vec3 torsoHalf = new(
            DeterministicMath.Min(0.24, 0.48 * h.X),
            DeterministicMath.Min(0.24, 0.62 * h.Y),
            DeterministicMath.Min(0.24, 0.30 * h.Z));

        Vec3 limbCenter = new(c.X + 0.10 * h.X, c.Y, c.Z + 0.52 * h.Z);
        Vec3 limbHalf = new(
            DeterministicMath.Min(0.32, 0.60 * h.X),
            DeterministicMath.Min(0.26, 0.68 * h.Y),
            DeterministicMath.Min(0.22, 0.26 * h.Z));

        double energyScale = DeterministicMath.Clamp(keFactor, 0.35, 1.25);
        double caliberScale = caliberMm >= 18.0 ? 1.55
            : caliberMm >= 11.5 ? 1.25
            : 1.0;
        double dmgScale = DeterministicMath.Clamp(projectileDamage / 2.15, 0.70, 2.2) * 0.25 + 0.75;
        double lethalMult = energyScale * caliberScale * dmgScale * (isExplosiveHit ? 1.20 : 1.0);

        bool hitHead = IntersectSegmentAabb(localA, localB, headCenter, headHalf, out _, out _);
        if (hitHead)
        {
            double headLoss = DeterministicMath.Clamp((0.88 + 0.22 * rng.NextDouble()) * lethalMult, 0.55, 1.25);
            double headBleed = headLoss < 1.0 ? 0.028 * lethalMult : 0.0;
            state.ApplyPilotDamage(headLoss, headBleed, PilotTraumaFlags.Head, painShock: 0.95);
            return;
        }

        bool hitTorso = IntersectSegmentAabb(localA, localB, torsoCenter, torsoHalf, out _, out _);
        if (hitTorso)
        {
            double torsoLoss = DeterministicMath.Clamp((0.46 + 0.18 * rng.NextDouble()) * lethalMult, 0.28, 1.10);
            double torsoBleed = (0.014 + 0.010 * rng.NextDouble()) * DeterministicMath.Clamp(caliberScale, 1.0, 1.5);
            state.ApplyPilotDamage(torsoLoss, torsoBleed, PilotTraumaFlags.Torso, painShock: 0.68);
            return;
        }

        bool hitLimb = IntersectSegmentAabb(localA, localB, limbCenter, limbHalf, out _, out _);
        if (hitLimb)
        {
            double limbLoss = DeterministicMath.Clamp((0.24 + 0.12 * rng.NextDouble()) * lethalMult, 0.15, 0.75);
            double limbBleed = (0.0028 + 0.0026 * rng.NextDouble()) * DeterministicMath.Clamp(caliberScale, 1.0, 1.4);
            state.ApplyPilotDamage(limbLoss, limbBleed, PilotTraumaFlags.Limb, painShock: 0.45);
            return;
        }

        // Penetrating shot missed the pilot's direct silhouette: wood splinters / metal spall inside cockpit.
        double spallChance = isExplosiveHit ? 0.55
            : caliberMm >= 12.0 ? 0.35
            : (cockpitVol.ArmorMmRha < 1.0 ? 0.20 : 0.12);
        if (rng.NextDouble() < spallChance)
        {
            double spallLoss = DeterministicMath.Clamp((0.12 + 0.10 * rng.NextDouble()) * caliberScale, 0.08, 0.42);
            double spallBleed = 0.0022 * caliberScale;
            state.ApplyPilotDamage(spallLoss, spallBleed, PilotTraumaFlags.Limb, painShock: 0.30);
        }
    }

    /// <summary>
    /// Applies blast overpressure and shrapnel injury to the pilot when an explosive round or
    /// flak/bomb airburst reaches the <c>Cockpit</c> volume, attenuated by cockpit armor. Zero allocations.
    /// </summary>
    private static void ApplyPilotBlastExposure(
        in DamagePartVolume cockpitVol,
        double blastStrength,
        double exposure01,
        double caliberMm,
        AirframeDamageState state,
        ref DeterministicRandom rng)
    {
        if (state.IsPilotKilled || blastStrength <= 0.0 || exposure01 <= 0.0)
        {
            return;
        }

        double armorAtten = 1.0 / (1.0 + DeterministicMath.Max(0.0, cockpitVol.ArmorMmRha) * 0.14);
        double scaled = (blastStrength * exposure01 * armorAtten) / 28.0;
        if (scaled < 0.06)
        {
            return;
        }

        double loss = DeterministicMath.Clamp(scaled * (0.75 + 0.50 * rng.NextDouble()), 0.08, 1.15);
        PilotTraumaFlags trauma = loss >= 0.65
            ? (PilotTraumaFlags.Head | PilotTraumaFlags.Torso)
            : (loss >= 0.30 ? PilotTraumaFlags.Torso : PilotTraumaFlags.Limb);
        double bleed = loss >= 0.30
            ? DeterministicMath.Clamp(loss * 0.024, 0.006, 0.025)
            : DeterministicMath.Clamp(loss * 0.012, 0.002, 0.005);
        double shock = DeterministicMath.Clamp(0.25 + loss * 0.85, 0.25, 1.0);
        if (caliberMm >= 20.0)
        {
            shock = DeterministicMath.Min(1.0, shock + 0.15);
        }

        state.ApplyPilotDamage(loss, bleed, trauma, shock);
    }
}
