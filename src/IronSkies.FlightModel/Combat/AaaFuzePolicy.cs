using System;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Combat;

/// <summary>Primary fuze architecture fitted to an AAA shell (Spec 0161 / ADR-0069 Pillar 1).</summary>
public enum AaaFuzeKind : byte
{
    None = 0,
    MechanicalTime = 1,
    VtProximityEligible = 2,
    Impact = 3,
    ImpactSelfDestruct = 4,
}

/// <summary>Operational environment of an AAA site or mobile mount governing VT fuze release rules.</summary>
public enum AaaSiteZoneKind : byte
{
    Land = 0,
    Coastal = 1,
    Naval = 2,
}

/// <summary>Zones where a VT-eligible Allied weapon was historically authorized to fire proximity fuzes.</summary>
[Flags]
public enum AaaVtZoneFlags : byte
{
    None = 0,
    Naval = 1 << 0,
    Coastal = 1 << 1,
    Land = 1 << 2,
    All = Naval | Coastal | Land,
}

/// <summary>
/// Pure, deterministic WW2 VT (radio proximity) fuze historical release policy (Spec 0161 / ADR-0069).
/// Enforces strict Allied-only, MissionDate-, and theatre-zone gating:
/// naval open-water release from 1943-01-01, coastal V-1 defence from 1944-07-15,
/// and ETO inland land release from 1944-12-19 (SHAEF Ardennes authorization).
/// </summary>
public static class AaaFuzePolicy
{
    public static readonly MissionDate NavalVtReleaseDate = new(1943, 1, 1);
    public static readonly MissionDate CoastalVtReleaseDate = new(1944, 7, 15);
    public static readonly MissionDate LandVtReleaseDate = new(1944, 12, 19);

    public const double VtMinAglMeters = 150.0;
    public const double VtDefaultReliability = 0.85;

    /// <summary>Returns true if <paramref name="spec"/> is authorized to fire VT proximity shells on <paramref name="date"/>.</summary>
    public static bool IsVtFuzeAllowed(AaaEquipmentSpec spec, MissionDate date, AaaSiteZoneKind zone)
    {
        if (spec.Faction != AaaFaction.Allied || spec.FuzeKind != AaaFuzeKind.VtProximityEligible)
        {
            return false;
        }

        if (date < spec.VtAvailableFrom)
        {
            return false;
        }

        return zone switch
        {
            AaaSiteZoneKind.Naval => (spec.VtAllowedZones & AaaVtZoneFlags.Naval) != 0 && date >= NavalVtReleaseDate,
            AaaSiteZoneKind.Coastal => (spec.VtAllowedZones & AaaVtZoneFlags.Coastal) != 0 && date >= CoastalVtReleaseDate,
            AaaSiteZoneKind.Land => (spec.VtAllowedZones & AaaVtZoneFlags.Land) != 0 && date >= LandVtReleaseDate,
            _ => false,
        };
    }

    /// <summary>Resolves the effective VT Doppler trigger radius (metres) for a heavy caliber.</summary>
    public static double ResolveVtTriggerRadiusM(double caliberMm) =>
        caliberMm >= 100.0 ? 18.0 : 16.0;
}
