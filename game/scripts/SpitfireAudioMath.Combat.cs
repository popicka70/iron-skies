using System;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;

namespace IronSkies.Game;

public static partial class SpitfireAudioMath
{
    /// <summary>
    /// Physical provenance of an airframe damage event, replacing the legacy generic metallic "ding"
    /// with distinct physically grounded acoustics (Spec 0186).
    /// </summary>
    public enum DamageImpactKind : byte
    {
        LightBulletHit = 0,
        HeavyBulletHit = 1,
        CannonShellHit = 2,
        ExplosionBlast = 3,
        FlakShrapnel = 4,
        GroundCrunch = 5,
        WaterSmash = 6,
        FuelUllageBlast = 7,
        AmmoCookOffPop = 8,
    }

    /// <summary>Primary skin/airframe acoustic material derived from <see cref="StructuralArchetype"/>.</summary>
    public enum AirframeMaterialKind : byte
    {
        MetalSkin = 0,
        FabricWood = 1,
    }

    /// <summary>Maps an aircraft structural archetype to its primary damage acoustic material.</summary>
    public static AirframeMaterialKind ResolveAirframeMaterial(StructuralArchetype archetype) =>
        archetype is StructuralArchetype.GeodeticFabric or StructuralArchetype.WoodMonocoque
            ? AirframeMaterialKind.FabricWood
            : AirframeMaterialKind.MetalSkin;

    /// <summary>Maps an <see cref="AircraftDefinition"/> to its primary damage acoustic material.</summary>
    public static AirframeMaterialKind ResolveAirframeMaterial(AircraftDefinition aircraft) =>
        aircraft.Era == AircraftEra.Ww1
            || aircraft.StructuralArchetype is StructuralArchetype.GeodeticFabric or StructuralArchetype.WoodMonocoque
            ? AirframeMaterialKind.FabricWood
            : AirframeMaterialKind.MetalSkin;

    /// <summary>
    /// Classifies a ballistic projectile strike into its physical damage impact voice from
    /// projectile caliber (mm) and explosive filler status (zero allocations).
    /// </summary>
    public static DamageImpactKind ClassifyBallisticImpact(double caliberMm, bool isExplosive)
    {
        if (isExplosive || (double.IsFinite(caliberMm) && caliberMm >= 18.0))
        {
            return DamageImpactKind.CannonShellHit;
        }
        if (double.IsFinite(caliberMm) && caliberMm >= 10.5)
        {
            return DamageImpactKind.HeavyBulletHit;
        }
        return DamageImpactKind.LightBulletHit;
    }

    /// <summary>
    /// Resolves physical weapon bore diameter in millimetres (<c>7.7 .. 37.0 mm</c>) from
    /// authoritative weapon name and projectile mass (kg) so gun acoustics scale continuously
    /// across all WW2 machine-gun and autocannon calibers (Spec 0186).
    /// </summary>
    public static double InferWeaponCaliberMm(string? weaponName, double projectileMassKg)
    {
        if (!string.IsNullOrEmpty(weaponName))
        {
            if (weaponName.Contains("37", StringComparison.OrdinalIgnoreCase)
                || weaponName.Contains("BK 3.7", StringComparison.OrdinalIgnoreCase)
                || weaponName.Contains("BK3.7", StringComparison.OrdinalIgnoreCase)
                || weaponName.Contains("NS-37", StringComparison.OrdinalIgnoreCase))
            {
                return 37.0;
            }
            if (weaponName.Contains("30 mm", StringComparison.OrdinalIgnoreCase)
                || weaponName.Contains("30mm", StringComparison.OrdinalIgnoreCase)
                || weaponName.Contains("MK 108", StringComparison.OrdinalIgnoreCase)
                || weaponName.Contains("MK108", StringComparison.OrdinalIgnoreCase)
                || weaponName.Contains("MK 103", StringComparison.OrdinalIgnoreCase)
                || weaponName.Contains("MK103", StringComparison.OrdinalIgnoreCase))
            {
                return 30.0;
            }
            if (weaponName.Contains("23 mm", StringComparison.OrdinalIgnoreCase)
                || weaponName.Contains("23mm", StringComparison.OrdinalIgnoreCase)
                || weaponName.Contains("VYa", StringComparison.OrdinalIgnoreCase))
            {
                return 23.0;
            }
            if (weaponName.Contains("151/15", StringComparison.OrdinalIgnoreCase)
                || weaponName.Contains("15 mm", StringComparison.OrdinalIgnoreCase)
                || weaponName.Contains("15mm", StringComparison.OrdinalIgnoreCase))
            {
                return 15.0;
            }
            if (weaponName.Contains("20 mm", StringComparison.OrdinalIgnoreCase)
                || weaponName.Contains("20mm", StringComparison.OrdinalIgnoreCase)
                || weaponName.Contains("151", StringComparison.OrdinalIgnoreCase)
                || weaponName.Contains("Hispano", StringComparison.OrdinalIgnoreCase)
                || weaponName.Contains("ShVAK", StringComparison.OrdinalIgnoreCase)
                || weaponName.Contains("MG FF", StringComparison.OrdinalIgnoreCase)
                || weaponName.Contains("Type 99", StringComparison.OrdinalIgnoreCase))
            {
                return 20.0;
            }
            if (weaponName.Contains("13 mm", StringComparison.OrdinalIgnoreCase)
                || weaponName.Contains("13mm", StringComparison.OrdinalIgnoreCase)
                || weaponName.Contains("131", StringComparison.OrdinalIgnoreCase))
            {
                return 13.0;
            }
            if (weaponName.Contains("12.7", StringComparison.OrdinalIgnoreCase)
                || weaponName.Contains(".50", StringComparison.OrdinalIgnoreCase)
                || weaponName.Contains("50 cal", StringComparison.OrdinalIgnoreCase)
                || weaponName.Contains("M2", StringComparison.OrdinalIgnoreCase)
                || weaponName.Contains("UBS", StringComparison.OrdinalIgnoreCase)
                || weaponName.Contains("UBT", StringComparison.OrdinalIgnoreCase)
                || weaponName.Contains("Berezin", StringComparison.OrdinalIgnoreCase))
            {
                return 12.7;
            }
            if (weaponName.Contains("7.92", StringComparison.OrdinalIgnoreCase)
                || weaponName.Contains("MG 17", StringComparison.OrdinalIgnoreCase)
                || weaponName.Contains("MG 81", StringComparison.OrdinalIgnoreCase)
                || weaponName.Contains("MG 15", StringComparison.OrdinalIgnoreCase)
                || weaponName.Contains("lMG", StringComparison.OrdinalIgnoreCase))
            {
                return 7.92;
            }
            if (weaponName.Contains("7.62", StringComparison.OrdinalIgnoreCase)
                || weaponName.Contains("ShKAS", StringComparison.OrdinalIgnoreCase))
            {
                return 7.62;
            }
            if (weaponName.Contains(".303", StringComparison.OrdinalIgnoreCase)
                || weaponName.Contains("303", StringComparison.OrdinalIgnoreCase)
                || weaponName.Contains("7.7", StringComparison.OrdinalIgnoreCase)
                || weaponName.Contains("Vickers", StringComparison.OrdinalIgnoreCase)
                || weaponName.Contains("Lewis", StringComparison.OrdinalIgnoreCase))
            {
                return 7.7;
            }
        }

        if (double.IsFinite(projectileMassKg) && projectileMassKg > 0.0)
        {
            if (projectileMassKg >= 0.550) return 37.0;
            if (projectileMassKg >= 0.220) return 30.0;
            if (projectileMassKg >= 0.165) return 23.0;
            if (projectileMassKg >= 0.080) return 20.0;
            if (projectileMassKg >= 0.058) return 15.0;
            if (projectileMassKg >= 0.025) return 12.7;
            return 7.7;
        }

        return 12.7;
    }

    /// <summary>Canonical bore diameter (mm) for a coarse <see cref="GunCalibre"/> fallback.</summary>
    public static double DefaultCaliberMm(GunCalibre calibre) => calibre switch
    {
        GunCalibre.Browning303 => 7.7,
        GunCalibre.Browning50 => 12.7,
        GunCalibre.Hispano20mm => 20.0,
        GunCalibre.Cannon30mm => 30.0,
        _ => 12.7,
    };
}
