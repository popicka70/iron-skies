using System;
using System.Collections.Generic;
using System.Globalization;
using System.Text;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;

namespace IronSkies.Game;

/// <summary>Propulsion family displayed on the Single Player Aircraft Setup card.</summary>
public enum AircraftPowerplantKind : byte
{
    Piston = 0,
    Rotary = 1,
    Turbojet = 2,
    Rocket = 3,
}

/// <summary>Data-driven aircraft specification &amp; armament summary for the Single Player Aircraft Setup dialog.</summary>
public readonly record struct SinglePlayerAircraftSpecs(
    string Id,
    string DisplayName,
    AircraftEra Era,
    AircraftNationality Nationality,
    string ServiceKey,
    int EngineCount,
    AircraftPowerplantKind PowerplantKind,
    double WingSpanM,
    double LoadedMassKg,
    double VneKmh,
    int FixedBarrelCount,
    string FixedArmamentSummary,
    int DefensiveStationCount,
    int DefensiveBarrelCount,
    string DefensiveArmamentSummary)
{
    public string WingSpanLabel =>
        string.Format(CultureInfo.InvariantCulture, "{0:0.00} m", WingSpanM);

    public string LoadedMassLabel =>
        string.Format(CultureInfo.InvariantCulture, "{0:N0} kg", LoadedMassKg);

    public string VneLabel => VneKmh > 1.0
        ? string.Format(CultureInfo.InvariantCulture, "{0:N0} km/h", VneKmh)
        : "—";
}

/// <summary>Structured summary of a selectable external/internal ordnance loadout.</summary>
public readonly record struct SinglePlayerLoadoutSummary(
    bool HasLoadout,
    string Name,
    string StoresText,
    string WeaponAdditionsText,
    double TotalMassKg,
    int ExternalStoreCount,
    int InternalStoreCount,
    ReleaseMode ReleaseMode,
    bool ReplaceFixedWeapons = false);

/// <summary>
/// Pure (engine-free) formatting helpers for Single Player era badges, aircraft specs,
/// fixed/defensive armament, ordnance loadouts, and compact summary cards (spec 0184).
/// Linked into <c>IronSkies.FlightModel.Tests</c>.
/// </summary>
public static class SinglePlayerAircraftSummaryModel
{
    public static readonly AircraftEra[] SupportedEras =
    {
        AircraftEra.Ww1,
        AircraftEra.Ww2,
    };

    public static string EraLocalizationKey(AircraftEra era) => era switch
    {
        AircraftEra.Ww1 => "single.era.ww1",
        _ => "single.era.ww2",
    };

    public static string EraShortLocalizationKey(AircraftEra era) => era switch
    {
        AircraftEra.Ww1 => "single.era.ww1_short",
        _ => "single.era.ww2_short",
    };

    public static string ResolveServiceLocalizationKey(AircraftEra era, AircraftNationality nationality) =>
        (era, nationality) switch
        {
            (AircraftEra.Ww1, AircraftNationality.Germany) => "single.service.ww1_germany",
            (AircraftEra.Ww1, AircraftNationality.UnitedKingdom) => "single.service.ww1_uk",
            (AircraftEra.Ww1, AircraftNationality.France) => "single.service.ww1_france",
            (_, AircraftNationality.UnitedKingdom) => "gallery.nation.raf",
            (_, AircraftNationality.UnitedStates) => "gallery.nation.usaaf",
            (_, AircraftNationality.Germany) => "gallery.nation.luftwaffe",
            (_, AircraftNationality.SovietUnion) => "single.service.ww2_ussr",
            (_, AircraftNationality.Japan) => "single.service.ww2_japan",
            (_, AircraftNationality.Italy) => "single.service.ww2_italy",
            (_, AircraftNationality.France) => "single.service.ww2_france",
            _ => "gallery.nation.unknown",
        };

    public static SinglePlayerAircraftSpecs FormatSpecs(
        AircraftDefinition def,
        GunMountDefinition[]? gunnerMounts = null)
    {
        ArgumentNullException.ThrowIfNull(def);

        string displayName = string.IsNullOrWhiteSpace(def.DisplayName) ? def.Id : def.DisplayName.Trim();
        AircraftNationality nationality = AircraftFactionResolver.ResolveNationality(def.Id);
        string serviceKey = ResolveServiceLocalizationKey(def.Era, nationality);

        EngineDefinition[] units = def.EngineUnits;
        int engineCount = Math.Max(1, units.Length);
        AircraftPowerplantKind powerplant = AircraftPowerplantKind.Piston;
        if (units.Length > 0)
        {
            if (units[0].IsRocket)
            {
                powerplant = AircraftPowerplantKind.Rocket;
            }
            else if (units[0].IsDirectThrust)
            {
                powerplant = AircraftPowerplantKind.Turbojet;
            }
            else if (units[0].IsRotary)
            {
                powerplant = AircraftPowerplantKind.Rotary;
            }
        }

        string fixedArmament = FormatFixedArmament(def.Weapons);
        (int defStations, int defBarrels, string defArmament) = FormatDefensiveArmament(gunnerMounts);

        return new SinglePlayerAircraftSpecs(
            Id: def.Id,
            DisplayName: displayName,
            Era: def.Era,
            Nationality: nationality,
            ServiceKey: serviceKey,
            EngineCount: engineCount,
            PowerplantKind: powerplant,
            WingSpanM: def.WingSpanM,
            LoadedMassKg: def.MassKg,
            VneKmh: def.VneIasMs > 0.0 ? def.VneIasMs * 3.6 : 0.0,
            FixedBarrelCount: def.Weapons.Length,
            FixedArmamentSummary: fixedArmament,
            DefensiveStationCount: defStations,
            DefensiveBarrelCount: defBarrels,
            DefensiveArmamentSummary: defArmament);
    }

    public static SinglePlayerLoadoutSummary FormatLoadout(
        LoadoutDefinition? loadout,
        IReadOnlyDictionary<string, StoreDefinition>? catalogue)
    {
        if (loadout is null)
        {
            return new SinglePlayerLoadoutSummary(
                HasLoadout: false,
                Name: "",
                StoresText: "",
                WeaponAdditionsText: "",
                TotalMassKg: 0.0,
                ExternalStoreCount: 0,
                InternalStoreCount: 0,
                ReleaseMode: ReleaseMode.Single);
        }

        var order = new List<string>(4);
        var counts = new Dictionary<string, int>(StringComparer.Ordinal);
        double totalMass = 0.0;
        int externalCount = 0;
        int internalCount = 0;

        for (int i = 0; i < loadout.Stations.Length; i++)
        {
            StoreStation station = loadout.Stations[i];
            if (station.Count <= 0)
            {
                continue;
            }

            if (station.Internal)
            {
                internalCount += station.Count;
            }
            else
            {
                externalCount += station.Count;
            }

            string label = station.StoreId;
            if (catalogue is not null && catalogue.TryGetValue(station.StoreId, out StoreDefinition? store))
            {
                label = string.IsNullOrWhiteSpace(store.DisplayName) ? store.Id : store.DisplayName.Trim();
                totalMass += store.MassKg * station.Count;
            }

            if (counts.TryGetValue(label, out int existing))
            {
                counts[label] = existing + station.Count;
            }
            else
            {
                order.Add(label);
                counts[label] = station.Count;
            }
        }

        var sbStores = new StringBuilder(64);
        for (int i = 0; i < order.Count; i++)
        {
            if (i > 0)
            {
                sbStores.Append(", ");
            }

            sbStores.Append(counts[order[i]]).Append("× ").Append(order[i]);
        }

        string weaponAddsText = "";
        if (loadout.WeaponAdditions.Length > 0)
        {
            var addWeapons = new WeaponDefinition[loadout.WeaponAdditions.Length];
            for (int i = 0; i < loadout.WeaponAdditions.Length; i++)
            {
                totalMass += loadout.WeaponAdditions[i].PodMassKg;
                addWeapons[i] = loadout.WeaponAdditions[i].Weapon;
            }

            weaponAddsText = FormatFixedArmament(addWeapons);
        }

        if (loadout.ReplaceFixedWeapons && loadout.ReplacedFixedMassKg > 0.0)
        {
            totalMass -= loadout.ReplacedFixedMassKg;
        }

        return new SinglePlayerLoadoutSummary(
            HasLoadout: true,
            Name: loadout.Name,
            StoresText: sbStores.ToString(),
            WeaponAdditionsText: weaponAddsText,
            TotalMassKg: totalMass,
            ExternalStoreCount: externalCount,
            InternalStoreCount: internalCount,
            ReleaseMode: loadout.ReleaseMode,
            ReplaceFixedWeapons: loadout.ReplaceFixedWeapons);
    }

    public static string FormatFixedArmament(WeaponDefinition[]? weapons)
    {
        if (weapons is null || weapons.Length == 0)
        {
            return "";
        }

        var order = new List<string>(4);
        var counts = new Dictionary<string, int>(StringComparer.Ordinal);
        for (int i = 0; i < weapons.Length; i++)
        {
            string label = NormalizeWeaponLabel(weapons[i].Name);
            if (counts.TryGetValue(label, out int existing))
            {
                counts[label] = existing + 1;
            }
            else
            {
                order.Add(label);
                counts[label] = 1;
            }
        }

        return JoinGroupedCounts(order, counts);
    }

    public static (int Stations, int Barrels, string Summary) FormatDefensiveArmament(
        GunMountDefinition[]? mounts)
    {
        if (mounts is null || mounts.Length == 0)
        {
            return (0, 0, "");
        }

        var order = new List<string>(4);
        var counts = new Dictionary<string, int>(StringComparer.Ordinal);
        int totalBarrels = 0;
        for (int i = 0; i < mounts.Length; i++)
        {
            int barrels = Math.Max(1, mounts[i].GunCount);
            totalBarrels += barrels;
            string label = NormalizeWeaponLabel(mounts[i].Gun?.Name);
            if (counts.TryGetValue(label, out int existing))
            {
                counts[label] = existing + barrels;
            }
            else
            {
                order.Add(label);
                counts[label] = barrels;
            }
        }

        return (mounts.Length, totalBarrels, JoinGroupedCounts(order, counts));
    }

    public static string FormatCompactLiveryLine(
        ResolvedAircraftLivery? resolved,
        string unmarkedLabel,
        string customPrefix)
    {
        if (resolved is null)
        {
            return "";
        }

        var parts = new List<string>(3);
        if (!string.IsNullOrWhiteSpace(resolved.Camouflage.DisplayName))
        {
            parts.Add(resolved.Camouflage.DisplayName.Trim());
        }

        if (string.Equals(resolved.Markings.Id, AircraftLiverySelection.NoneId, StringComparison.Ordinal))
        {
            if (!string.IsNullOrWhiteSpace(unmarkedLabel))
            {
                parts.Add(unmarkedLabel);
            }
        }
        else if (!string.IsNullOrWhiteSpace(resolved.Markings.DisplayName))
        {
            parts.Add(resolved.Markings.DisplayName.Trim());
        }

        if (string.Equals(resolved.Selection.ImmatriculationId, AircraftLiverySelection.CustomImmatriculationId, StringComparison.Ordinal))
        {
            string code = resolved.Selection.CustomCode;
            if (!string.IsNullOrWhiteSpace(code))
            {
                parts.Add(string.IsNullOrWhiteSpace(customPrefix) ? code : $"{customPrefix}: {code}");
            }
        }
        else if (!string.Equals(resolved.Immatriculation.Id, AircraftLiverySelection.NoneId, StringComparison.Ordinal)
                 && !string.IsNullOrWhiteSpace(resolved.Immatriculation.DisplayName))
        {
            parts.Add(resolved.Immatriculation.DisplayName.Trim());
        }

        return string.Join(" · ", parts);
    }

    public static string NormalizeWeaponLabel(string? rawName)
    {
        if (string.IsNullOrWhiteSpace(rawName))
        {
            return "Gun";
        }

        int paren = rawName.IndexOf('(');
        string baseName = (paren >= 0 ? rawName[..paren] : rawName).Trim();
        if (baseName.Length == 0)
        {
            baseName = rawName.Trim();
        }

        baseName = StripTrailingSideToken(baseName);

        if (baseName.Contains("MK 108", StringComparison.OrdinalIgnoreCase)) return "30 mm MK 108";
        if (baseName.Contains("MK 103", StringComparison.OrdinalIgnoreCase)) return "30 mm MK 103";
        if (baseName.Contains("MG 151/20", StringComparison.OrdinalIgnoreCase)) return "20 mm MG 151/20";
        if (baseName.Contains("MG 151/15", StringComparison.OrdinalIgnoreCase)) return "15 mm MG 151/15";
        if (baseName.Contains("MG FF", StringComparison.OrdinalIgnoreCase)) return "20 mm MG FF/M";
        if (baseName.Contains("MG 131", StringComparison.OrdinalIgnoreCase)
            || baseName.Contains("FDL 131", StringComparison.OrdinalIgnoreCase)
            || baseName.Contains("HDL 131", StringComparison.OrdinalIgnoreCase))
        {
            return "13 mm MG 131";
        }

        if (baseName.Contains("MG 17", StringComparison.OrdinalIgnoreCase)) return "7.92 mm MG 17";
        if (baseName.Contains("MG 81", StringComparison.OrdinalIgnoreCase)) return "7.92 mm MG 81";
        if (baseName.Contains("MG 15", StringComparison.OrdinalIgnoreCase)) return "7.92 mm MG 15";
        if (baseName.Contains("08/15", StringComparison.OrdinalIgnoreCase)) return "7.92 mm lMG 08/15";
        if (baseName.Contains(".50", StringComparison.OrdinalIgnoreCase)) return ".50 cal M2";
        if (baseName.Contains("Vickers K", StringComparison.OrdinalIgnoreCase)) return ".303 Vickers K";
        if (baseName.Contains("Vickers", StringComparison.OrdinalIgnoreCase))
        {
            return baseName.Contains("7.7", StringComparison.OrdinalIgnoreCase)
                ? "7.7 mm Vickers Mk I"
                : ".303 Vickers Mk I";
        }

        if (baseName.Contains(".303", StringComparison.OrdinalIgnoreCase)) return ".303 Browning";
        if (baseName.Contains("ShVAK", StringComparison.OrdinalIgnoreCase)) return "20 mm ShVAK";
        if (baseName.Contains("VYa-23", StringComparison.OrdinalIgnoreCase)) return "23 mm VYa-23";
        if (baseName.Contains("ShKAS", StringComparison.OrdinalIgnoreCase)) return "7.62 mm ShKAS";
        if (baseName.Contains("UBT", StringComparison.OrdinalIgnoreCase)) return "12.7 mm Berezin UBT";
        if (baseName.Contains("UBS", StringComparison.OrdinalIgnoreCase)
            || baseName.Contains("Berezin UB", StringComparison.OrdinalIgnoreCase))
        {
            return "12.7 mm Berezin UBS";
        }

        if (baseName.Contains("Type 99", StringComparison.OrdinalIgnoreCase))
        {
            if (baseName.Contains("Mk 2", StringComparison.OrdinalIgnoreCase)
                || baseName.Contains("Mk2", StringComparison.OrdinalIgnoreCase)
                || baseName.Contains("Model 2", StringComparison.OrdinalIgnoreCase)
                || baseName.Contains("99-2", StringComparison.OrdinalIgnoreCase))
            {
                return "20 mm Type 99 Mk 2";
            }

            return "20 mm Type 99";
        }

        if (baseName.Contains("Type 97", StringComparison.OrdinalIgnoreCase)) return "7.7 mm Type 97";
        if (baseName.Contains("Type 89", StringComparison.OrdinalIgnoreCase)) return "7.7 mm Type 89";
        if (baseName.Contains("Type 92", StringComparison.OrdinalIgnoreCase)) return "7.7 mm Type 92";
        if (baseName.Contains("Ho-103", StringComparison.OrdinalIgnoreCase)
            || baseName.Contains("Ho 103", StringComparison.OrdinalIgnoreCase))
        {
            return "12.7 mm Ho-103";
        }

        if (baseName.Contains("Type 3", StringComparison.OrdinalIgnoreCase)) return "13.2 mm Type 3";
        if (baseName.Contains("Ho-203", StringComparison.OrdinalIgnoreCase)
            || baseName.Contains("Ho 203", StringComparison.OrdinalIgnoreCase))
        {
            return "37 mm Ho-203";
        }

        if (baseName.Contains("Ho-5", StringComparison.OrdinalIgnoreCase)
            || baseName.Contains("Ho 5", StringComparison.OrdinalIgnoreCase))
        {
            return "20 mm Ho-5";
        }

        if (baseName.Contains("Type 5", StringComparison.OrdinalIgnoreCase)) return "30 mm Type 5";
        if (baseName.Contains("Breda-SAFAT", StringComparison.OrdinalIgnoreCase)
            || baseName.Contains("Breda SAFAT", StringComparison.OrdinalIgnoreCase))
        {
            return baseName.Contains("12.7", StringComparison.OrdinalIgnoreCase)
                ? "12.7 mm Breda-SAFAT"
                : "7.7 mm Breda-SAFAT";
        }
        if (baseName.Contains("Hispano", StringComparison.OrdinalIgnoreCase))
        {
            if (baseName.Contains("20 mm", StringComparison.OrdinalIgnoreCase)
                || baseName.Contains("20mm", StringComparison.OrdinalIgnoreCase))
            {
                string stripped = baseName
                    .Replace("20 mm", "", StringComparison.OrdinalIgnoreCase)
                    .Replace("20mm", "", StringComparison.OrdinalIgnoreCase)
                    .Trim();
                return stripped.Length > 0 ? $"20 mm {stripped}" : "20 mm Hispano";
            }

            return $"20 mm {baseName}";
        }

        return baseName;
    }

    private static string StripTrailingSideToken(string text)
    {
        if (text.EndsWith(" Left", StringComparison.OrdinalIgnoreCase))
        {
            return text[..^5].TrimEnd();
        }

        if (text.EndsWith(" Right", StringComparison.OrdinalIgnoreCase))
        {
            return text[..^6].TrimEnd();
        }

        return text;
    }

    private static string JoinGroupedCounts(List<string> order, Dictionary<string, int> counts)
    {
        var sb = new StringBuilder(64);
        for (int i = 0; i < order.Count; i++)
        {
            if (i > 0)
            {
                sb.Append(", ");
            }

            string key = order[i];
            sb.Append(counts[key]).Append("× ").Append(key);
        }

        return sb.ToString();
    }
}
