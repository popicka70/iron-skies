using System;
using System.Collections.Generic;

namespace IronSkies.FlightModel.World;

/// <summary>Grouping category inside the in-game Map Pictogram Legend (ADR-0071 / Spec 0171).</summary>
public enum NavLegendCategory : byte
{
    Navigation = 0,
    Geography = 1,
    AirfieldsAndLogistics = 2,
    CombatAndRadio = 3,
}

/// <summary>
/// Canonical identifier for every pictogram drawn on the Compact and Large navigation charts.
/// Powers both the clickable Pictogram Legend (<c>?</c>) and live hover tooltips so descriptions
/// remain 100% consistent across all 29 locales.
/// </summary>
public enum NavPictogramKind : byte
{
    // Navigation & Terrain
    Ownship = 0,
    HeadingVector = 1,
    FlightTrail = 2,
    WindBarb = 3,
    SpotHeight = 4,
    ContourLines = 5,

    // Geography & Infrastructure
    CapitalCity = 6,
    TownSettlement = 7,
    Landmark = 8,
    MaritimePort = 9,
    Dam = 10,
    River = 11,
    Railway = 12,
    MajorRoad = 13,
    Forest = 14,

    // Airfields & Logistics
    AirfieldFriendly = 15,
    AirfieldEnemy = 16,
    AirSpawnGate = 17,
    AirfieldReadiness = 18,
    ClosedPadWarning = 19,
    ResupplyNeeded = 20,
    SupplyCorridor = 21,

    // Combat, Targets & Radio
    FrontlineSector = 22,
    StrikeTarget = 23,
    DynamicTaskZone = 24,
    ReconConfirmed = 25,
    GciRadarAlert = 26,
    RadarLostZone = 27,
    ParatroopDropZone = 28,
    FriendlyWingman = 29,
    BomberFormation = 30,
    EnemyFighter = 31,
}

/// <summary>Structured legend entry mapping a pictogram to its category and 29-locale keys.</summary>
public readonly record struct NavLegendItem(
    NavPictogramKind Kind,
    NavLegendCategory Category,
    string TitleKey,
    string DescriptionKey,
    bool OnlineOnly = false);

/// <summary>Engine-free canonical catalog of all military navigation chart pictograms.</summary>
public static class NavigationChartLegendCatalog
{
    private static readonly NavLegendItem[] AllItems =
    [
        // Navigation
        new(NavPictogramKind.Ownship, NavLegendCategory.Navigation, "navmap.sym.ownship.title", "navmap.sym.ownship.desc"),
        new(NavPictogramKind.HeadingVector, NavLegendCategory.Navigation, "navmap.sym.heading.title", "navmap.sym.heading.desc"),
        new(NavPictogramKind.FlightTrail, NavLegendCategory.Navigation, "navmap.sym.trail.title", "navmap.sym.trail.desc"),
        new(NavPictogramKind.WindBarb, NavLegendCategory.Navigation, "navmap.sym.wind.title", "navmap.sym.wind.desc"),
        new(NavPictogramKind.SpotHeight, NavLegendCategory.Navigation, "navmap.sym.spot_height.title", "navmap.sym.spot_height.desc"),
        new(NavPictogramKind.ContourLines, NavLegendCategory.Navigation, "navmap.sym.contours.title", "navmap.sym.contours.desc"),

        // Geography & Infrastructure
        new(NavPictogramKind.CapitalCity, NavLegendCategory.Geography, "navmap.sym.capital.title", "navmap.sym.capital.desc"),
        new(NavPictogramKind.TownSettlement, NavLegendCategory.Geography, "navmap.sym.town.title", "navmap.sym.town.desc"),
        new(NavPictogramKind.Landmark, NavLegendCategory.Geography, "navmap.sym.landmark.title", "navmap.sym.landmark.desc"),
        new(NavPictogramKind.MaritimePort, NavLegendCategory.Geography, "navmap.sym.port.title", "navmap.sym.port.desc"),
        new(NavPictogramKind.Dam, NavLegendCategory.Geography, "navmap.sym.dam.title", "navmap.sym.dam.desc"),
        new(NavPictogramKind.River, NavLegendCategory.Geography, "navmap.sym.river.title", "navmap.sym.river.desc"),
        new(NavPictogramKind.Railway, NavLegendCategory.Geography, "navmap.sym.railway.title", "navmap.sym.railway.desc"),
        new(NavPictogramKind.MajorRoad, NavLegendCategory.Geography, "navmap.sym.road.title", "navmap.sym.road.desc"),
        new(NavPictogramKind.Forest, NavLegendCategory.Geography, "navmap.sym.forest.title", "navmap.sym.forest.desc"),

        // Airfields & Logistics
        new(NavPictogramKind.AirfieldFriendly, NavLegendCategory.AirfieldsAndLogistics, "navmap.sym.airfield.title", "navmap.sym.airfield.desc"),
        new(NavPictogramKind.AirfieldEnemy, NavLegendCategory.AirfieldsAndLogistics, "navmap.sym.airfield_enemy.title", "navmap.sym.airfield_enemy.desc", OnlineOnly: true),
        new(NavPictogramKind.AirSpawnGate, NavLegendCategory.AirfieldsAndLogistics, "navmap.sym.air_gate.title", "navmap.sym.air_gate.desc", OnlineOnly: true),
        new(NavPictogramKind.AirfieldReadiness, NavLegendCategory.AirfieldsAndLogistics, "navmap.sym.readiness.title", "navmap.sym.readiness.desc", OnlineOnly: true),
        new(NavPictogramKind.ClosedPadWarning, NavLegendCategory.AirfieldsAndLogistics, "navmap.sym.closed_pad.title", "navmap.sym.closed_pad.desc", OnlineOnly: true),
        new(NavPictogramKind.ResupplyNeeded, NavLegendCategory.AirfieldsAndLogistics, "navmap.sym.resupply.title", "navmap.sym.resupply.desc", OnlineOnly: true),
        new(NavPictogramKind.SupplyCorridor, NavLegendCategory.AirfieldsAndLogistics, "navmap.sym.supply_corridor.title", "navmap.sym.supply_corridor.desc", OnlineOnly: true),

        // Combat, Targets & Radio
        new(NavPictogramKind.FrontlineSector, NavLegendCategory.CombatAndRadio, "navmap.sym.sector.title", "navmap.sym.sector.desc", OnlineOnly: true),
        new(NavPictogramKind.StrikeTarget, NavLegendCategory.CombatAndRadio, "navmap.sym.strike_target.title", "navmap.sym.strike_target.desc"),
        new(NavPictogramKind.DynamicTaskZone, NavLegendCategory.CombatAndRadio, "navmap.sym.dynamic_task.title", "navmap.sym.dynamic_task.desc", OnlineOnly: true),
        new(NavPictogramKind.ReconConfirmed, NavLegendCategory.CombatAndRadio, "navmap.sym.recon.title", "navmap.sym.recon.desc", OnlineOnly: true),
        new(NavPictogramKind.GciRadarAlert, NavLegendCategory.CombatAndRadio, "navmap.sym.gci_alert.title", "navmap.sym.gci_alert.desc", OnlineOnly: true),
        new(NavPictogramKind.RadarLostZone, NavLegendCategory.CombatAndRadio, "navmap.sym.radar_lost.title", "navmap.sym.radar_lost.desc", OnlineOnly: true),
        new(NavPictogramKind.ParatroopDropZone, NavLegendCategory.CombatAndRadio, "navmap.sym.paratroop.title", "navmap.sym.paratroop.desc", OnlineOnly: true),
        new(NavPictogramKind.FriendlyWingman, NavLegendCategory.CombatAndRadio, "navmap.sym.wingman.title", "navmap.sym.wingman.desc"),
        new(NavPictogramKind.BomberFormation, NavLegendCategory.CombatAndRadio, "navmap.sym.bomber.title", "navmap.sym.bomber.desc"),
        new(NavPictogramKind.EnemyFighter, NavLegendCategory.CombatAndRadio, "navmap.sym.bandit.title", "navmap.sym.bandit.desc"),
    ];

    public static IReadOnlyList<NavLegendItem> Items => AllItems;

    public static NavLegendItem Get(NavPictogramKind kind)
    {
        int idx = (int)kind;
        if ((uint)idx < (uint)AllItems.Length && AllItems[idx].Kind == kind)
            return AllItems[idx];
        for (int i = 0; i < AllItems.Length; i++)
            if (AllItems[i].Kind == kind) return AllItems[i];
        return AllItems[0];
    }

    public static string CategoryLocaleKey(NavLegendCategory category) => category switch
    {
        NavLegendCategory.Navigation => "navmap.cat.navigation",
        NavLegendCategory.Geography => "navmap.cat.geography",
        NavLegendCategory.AirfieldsAndLogistics => "navmap.cat.airfields",
        NavLegendCategory.CombatAndRadio => "navmap.cat.combat",
        _ => "navmap.cat.navigation",
    };

    public static NavPictogramKind ForPlaceKind(NavPlaceKind kind) => kind switch
    {
        NavPlaceKind.Capital or NavPlaceKind.MajorCity => NavPictogramKind.CapitalCity,
        NavPlaceKind.Landmark => NavPictogramKind.Landmark,
        NavPlaceKind.Port => NavPictogramKind.MaritimePort,
        NavPlaceKind.Dam => NavPictogramKind.Dam,
        NavPlaceKind.Peak => NavPictogramKind.SpotHeight,
        NavPlaceKind.StrategicFacility => NavPictogramKind.StrikeTarget,
        NavPlaceKind.OperationSector => NavPictogramKind.FrontlineSector,
        _ => NavPictogramKind.TownSettlement,
    };
}
