using System;
using System.Collections.Generic;
using IronSkies.FlightModel.Vehicles;

namespace IronSkies.FlightModel.Traffic;

/// <summary>
/// Deterministic WW2 railway consist composition templates for Allied (British/USATC) and Axis (DRB)
/// moving and parked trains (Spec 0063, ADR-0033). Engine-free so both <c>Main.LivingWorld.Trains.cs</c>
/// and unit tests share one canonical source of truth.
/// </summary>
public static class RailConsistTemplates
{
    public static string[] BuildMovingConsistCars(GroundVehicleCatalog catalog, bool isAllied, int variant)
    {
        ArgumentNullException.ThrowIfNull(catalog);
        int v = ((variant % 5) + 5) % 5;

        string? tender = PickFirst(catalog, "tender_br52", "drg_tender_2_2_t26");
        string? box = PickFirst(catalog, "boxcar_g10");
        string? tank = PickFirst(catalog, "tanker_zas", "tankcar_zas");
        string? flat = PickFirst(catalog, "flatbed_ssys");
        string? flak = PickFirst(catalog, "flak_flatcar_20mm", "flak_flatcar");
        string? coach = PickFirst(catalog, "coach_drg");
        string? ammo = PickFirst(catalog, "ammo_wagon_de", "boxcar_g10");
        string? gun = PickFirst(catalog, "armoured_gun_car_bp42", "armored_gun_car");

        if (v == 4)
        {
            return BuildFuelTrainConsistCars(catalog, isAllied);
        }

        string?[] raw;
        if (isAllied)
        {
            raw = v switch
            {
                0 => new[] { PickFirst(catalog, "lner_a4_wartime", "usatc_s160", "shunter_steam", "br52_kriegslok"), tender, coach, coach, coach, coach, box },
                1 => new[] { PickFirst(catalog, "usatc_s160", "lner_a4_wartime", "shunter_steam", "br52_kriegslok"), tender, box, flat, tank, box, flat, box },
                2 => new[] { PickFirst(catalog, "shunter_steam", "usatc_s160", "lner_a4_wartime", "br52_kriegslok"), box, flat, tank, box, flat, box },
                _ => new[] { PickFirst(catalog, "lner_a4_wartime", "usatc_s160", "shunter_steam", "br52_kriegslok"), tender, coach, coach, tank, tank, box, flat },
            };
        }
        else
        {
            raw = v switch
            {
                0 => new[] { PickFirst(catalog, "br52_kriegslok", "br01_express"), tender, box, tank, flat, box, flak, tank, box },
                1 => new[] { PickFirst(catalog, "armoured_loco_bp42", "br52_kriegslok"), tender, gun, flat, ammo, tank, box, gun },
                2 => new[] { PickFirst(catalog, "br01_express", "br52_kriegslok"), tender, coach, coach, coach, coach, flak },
                _ => new[] { PickFirst(catalog, "br52_kriegslok", "br01_express"), tender, tank, tank, ammo, flak, box, flat },
            };
        }

        return CompactIds(raw);
    }

    /// <summary>Dedicated high-value WW2 POL fuel train consist (6–8 tank cars + escort; Spec 0168).</summary>
    public static string[] BuildFuelTrainConsistCars(GroundVehicleCatalog catalog, bool isAllied)
    {
        ArgumentNullException.ThrowIfNull(catalog);
        string? loco = isAllied
            ? PickFirst(catalog, "usatc_s160", "lner_a4_wartime", "br52_kriegslok")
            : PickFirst(catalog, "br52_kriegslok", "br01_express");
        string? tender = PickFirst(catalog, "tender_br52", "drg_tender_2_2_t26");
        string? tank = PickFirst(catalog, "tanker_zas", "tankcar_zas");
        string? flak = PickFirst(catalog, "flak_flatcar_20mm", "flak_flatcar");
        string? box = PickFirst(catalog, "boxcar_g10");
        string?[] raw = isAllied
            ? new[] { loco, tender, box, tank, tank, tank, tank, tank, tank, box }
            : new[] { loco, tender, flak, tank, tank, tank, tank, tank, tank, tank, flak };
        return CompactIds(raw);
    }

    /// <summary>Dedicated WW2 ordnance/ammunition supply train consist (Spec 0168).</summary>
    public static string[] BuildAmmoTrainConsistCars(GroundVehicleCatalog catalog, bool isAllied)
    {
        ArgumentNullException.ThrowIfNull(catalog);
        string? loco = isAllied
            ? PickFirst(catalog, "usatc_s160", "lner_a4_wartime", "br52_kriegslok")
            : PickFirst(catalog, "armoured_loco_bp42", "br52_kriegslok");
        string? tender = PickFirst(catalog, "tender_br52", "drg_tender_2_2_t26");
        string? ammo = PickFirst(catalog, "ammo_wagon_de", "boxcar_g10");
        string? gun = PickFirst(catalog, "armoured_gun_car_bp42", "armored_gun_car");
        string? flak = PickFirst(catalog, "flak_flatcar_20mm", "flak_flatcar");
        string? tank = PickFirst(catalog, "tanker_zas", "tankcar_zas");
        string?[] raw = isAllied
            ? new[] { loco, tender, ammo, ammo, ammo, tank, ammo, ammo }
            : new[] { loco, tender, gun, ammo, ammo, tank, ammo, ammo, flak, gun };
        return CompactIds(raw);
    }

    public static string[] BuildParkedConsistCars(
        GroundVehicleCatalog catalog,
        bool isAllied,
        int variant,
        double maxTrackLenM)
    {
        ArgumentNullException.ThrowIfNull(catalog);
        int v = ((variant % 4) + 4) % 4;

        string? tender = PickFirst(catalog, "tender_br52", "drg_tender_2_2_t26");
        string? box = PickFirst(catalog, "boxcar_g10");
        string? tank = PickFirst(catalog, "tanker_zas", "tankcar_zas");
        string? flat = PickFirst(catalog, "flatbed_ssys");
        string? flak = PickFirst(catalog, "flak_flatcar_20mm", "flak_flatcar");
        string? coach = PickFirst(catalog, "coach_drg");
        string? ammo = PickFirst(catalog, "ammo_wagon_de", "boxcar_g10");
        string? gun = PickFirst(catalog, "armoured_gun_car_bp42", "armored_gun_car");

        string?[] raw = isAllied
            ? v switch
            {
                0 => new[] { PickFirst(catalog, "lner_a4_wartime", "usatc_s160", "shunter_steam"), tender, coach, coach, box },
                1 => new[] { PickFirst(catalog, "shunter_steam", "usatc_s160"), box, flat, tank, box },
                2 => new[] { PickFirst(catalog, "usatc_s160", "lner_a4_wartime", "shunter_steam"), tender, tank, tank, tank, tank, tank },
                _ => new[] { PickFirst(catalog, "usatc_s160", "lner_a4_wartime", "shunter_steam"), tender, box, flat, tank },
            }
            : v switch
            {
                0 => new[] { PickFirst(catalog, "br52_kriegslok", "br01_express"), tender, box, tank, flat },
                1 => new[] { PickFirst(catalog, "armoured_loco_bp42", "br52_kriegslok"), tender, gun, flak, ammo },
                2 => new[] { PickFirst(catalog, "br52_kriegslok", "br01_express"), tender, tank, tank, tank, tank, tank, flak },
                _ => new[] { PickFirst(catalog, "br01_express", "br52_kriegslok"), tender, coach, coach, box },
            };

        var cars = new List<string>(CompactIds(raw));
        while (cars.Count > 2 && EstimateConsistLengthM(catalog, cars) + 20.0 > maxTrackLenM)
        {
            cars.RemoveAt(cars.Count - 1);
        }

        return cars.ToArray();
    }

    public static double EstimateConsistLengthM(GroundVehicleCatalog catalog, IReadOnlyList<string> carIds)
    {
        ArgumentNullException.ThrowIfNull(catalog);
        ArgumentNullException.ThrowIfNull(carIds);

        double total = 0.0;
        for (int i = 0; i < carIds.Count; i++)
        {
            if (catalog.TryGetById(carIds[i], out VehicleArchetype arch))
            {
                total += arch.LengthM + (i < carIds.Count - 1 ? arch.CouplerGapM : 0.0);
            }
        }

        return total;
    }

    private static string? PickFirst(GroundVehicleCatalog catalog, params string[] ids)
    {
        for (int i = 0; i < ids.Length; i++)
        {
            if (catalog.TryGetIndex(ids[i], out _))
            {
                return ids[i];
            }
        }

        return null;
    }

    private static string[] CompactIds(string?[] ids)
    {
        int count = 0;
        for (int i = 0; i < ids.Length; i++)
        {
            if (!string.IsNullOrEmpty(ids[i]))
            {
                count++;
            }
        }

        var result = new string[count];
        int cursor = 0;
        for (int i = 0; i < ids.Length; i++)
        {
            if (!string.IsNullOrEmpty(ids[i]))
            {
                result[cursor++] = ids[i]!;
            }
        }

        return result;
    }
}
