using System;
using System.Collections.Generic;
using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Traffic;
using IronSkies.FlightModel.Vehicles;
using IronSkies.FlightModel.World;
using IronSkies.Game.World;

namespace IronSkies.Game.World;

/// <summary>
/// Runtime bundle of all Wave 1 Living World &amp; Tactical Systems catalogs (ADRs 0031–0037,
/// Specs 0062–0068), loaded via <see cref="Godot.FileAccess"/> so dev runs and exported
/// <c>.pck</c> builds share the exact same path.
/// </summary>
public sealed class LivingWorldCatalogs
{
    public const string AaaEquipmentPath = "res://assets/combat/aaa_catalog.json";
    public const string AaaSitesPath = "res://assets/combat/aaa_sites.json";
    public const string HazardPropertiesPath = "res://assets/structures/hazard_properties.json";
    public const string StrategicFacilitiesPath = "res://assets/structures/strategic_facilities.json";
    public const string GroundVehiclesPath = "res://assets/vehicles/ground_vehicles.json";
    public const string TrainsPath = "res://assets/vehicles/trains.json";
    public const string VesselsPath = "res://assets/vehicles/vessels.json";
    public const string FrontlinesPath = "res://assets/traffic/frontlines.json";
    public const string MaritimeLanesPath = "res://assets/traffic/maritime_lanes.json";
    public const string MaritimeBerthsPath = "res://assets/traffic/maritime_berths.json";
    public const string MaritimePortsPath = "res://assets/traffic/maritime_ports.json";

    public required AaaCatalog Aaa { get; init; }
    public required HazardPropertyCatalog Hazards { get; init; }
    public required StrategicFacilityCatalog StrategicFacilities { get; init; }
    public required GroundVehicleCatalog Vehicles { get; init; }
    public required GroundVehicleCatalog GroundOnly { get; init; }
    public required GroundVehicleCatalog TrainsOnly { get; init; }
    public required MaritimeVesselCatalog Vessels { get; init; }
    public required FrontlineCatalog Frontlines { get; init; }
    public required MaritimeLaneCatalog MaritimeLanes { get; init; }
    public required MaritimeBerthCatalog MaritimeBerths { get; init; }
    public required MaritimePortCatalog Ports { get; init; }

    public static LivingWorldCatalogs LoadAll()
    {
        AaaEquipmentSpec[] equipment = AaaCatalog.ParseEquipment(ReadText(AaaEquipmentPath));
        AaaSiteSpec[] sites = AaaCatalog.ParseSites(ReadText(AaaSitesPath), equipment);
        var aaa = new AaaCatalog(equipment, sites);

        HazardPropertyCatalog hazards = HazardPropertyCatalog.Parse(ReadText(HazardPropertiesPath));
        StrategicFacilityCatalog facilities = StrategicFacilityCatalog.Parse(
            ReadText(StrategicFacilitiesPath), hazards);

        GroundVehicleCatalog groundOnly = GroundVehicleCatalog.LoadFromJson(ReadText(GroundVehiclesPath));
        GroundVehicleCatalog trainsOnly = GroundVehicleCatalog.LoadFromJson(ReadText(TrainsPath));
        var merged = new VehicleArchetype[groundOnly.Count + trainsOnly.Count];
        for (int i = 0; i < groundOnly.Count; i++)
        {
            merged[i] = groundOnly.GetAt(i);
        }
        for (int i = 0; i < trainsOnly.Count; i++)
        {
            merged[groundOnly.Count + i] = trainsOnly.GetAt(i);
        }
        var vehicles = new GroundVehicleCatalog(merged);

        MaritimeVesselCatalog vessels = MaritimeVesselCatalog.Parse(ReadText(VesselsPath));
        FrontlineCatalog frontlines = FrontlineCatalog.Parse(ReadText(FrontlinesPath));
        MaritimeLaneCatalog lanes = MaritimeLaneCatalog.ParseJson(ReadText(MaritimeLanesPath));
        MaritimeBerthCatalog berths = FileAccess.FileExists(MaritimeBerthsPath)
            ? MaritimeBerthCatalog.ParseJson(ReadText(MaritimeBerthsPath))
            : MaritimeBerthCatalog.Empty;
        MaritimePortCatalog ports = Main.LoadMaritimePortsCatalog();

        return new LivingWorldCatalogs
        {
            Aaa = aaa,
            Hazards = hazards,
            StrategicFacilities = facilities,
            Vehicles = vehicles,
            GroundOnly = groundOnly,
            TrainsOnly = trainsOnly,
            Vessels = vessels,
            Frontlines = frontlines,
            MaritimeLanes = lanes,
            MaritimeBerths = berths,
            Ports = ports,
        };
    }

    public static bool TryLoadAll(out LivingWorldCatalogs? catalogs, out string? error)
    {
        try
        {
            catalogs = LoadAll();
            error = null;
            return true;
        }
        catch (Exception ex)
        {
            catalogs = null;
            error = ex.Message;
            return false;
        }
    }

    /// <summary>
    /// Verifies every cross-catalog foreign key (AAA mounts, hazard profiles, paired strategic
    /// facility IDs) resolves cleanly with zero dangling references.
    /// </summary>
    public bool ValidateCrossReferences(out List<string> errors)
    {
        errors = new List<string>();
        var facilityIds = new HashSet<uint>();
        ReadOnlySpan<StrategicFacilitySpec> facilities = StrategicFacilities.Facilities;
        for (int i = 0; i < facilities.Length; i++)
        {
            facilityIds.Add(facilities[i].Id);
            for (int c = 0; c < facilities[i].Components.Length; c++)
            {
                string profileId = facilities[i].Components[c].ProfileId;
                if (!Hazards.TryGetProfile(profileId, out _))
                {
                    errors.Add($"facility '{facilities[i].Slug}' component '{facilities[i].Components[c].Name}' missing hazard profile '{profileId}'");
                }
            }
        }

        ReadOnlySpan<AaaSiteSpec> sites = Aaa.Sites;
        for (int i = 0; i < sites.Length; i++)
        {
            if (sites[i].PairedFacilityId != 0 && !facilityIds.Contains(sites[i].PairedFacilityId))
            {
                errors.Add($"aaa site '{sites[i].Slug}' references missing pairedFacilityId {sites[i].PairedFacilityId}");
            }
            for (int u = 0; u < sites[i].Units.Length; u++)
            {
                string eqId = sites[i].Units[u].EquipmentId;
                if (!Aaa.TryGetEquipment(eqId, out _))
                {
                    errors.Add($"aaa site '{sites[i].Slug}' unit[{u}] missing equipment '{eqId}'");
                }
            }
        }

        ReadOnlySpan<VehicleArchetype> allVehicles = Vehicles.Archetypes;
        for (int i = 0; i < allVehicles.Length; i++)
        {
            VehicleArchetype arch = allVehicles[i];
            if (!string.IsNullOrEmpty(arch.AaaMountId) && !Aaa.TryGetEquipment(arch.AaaMountId, out _))
            {
                errors.Add($"vehicle '{arch.Id}' missing aaaMountId '{arch.AaaMountId}'");
            }
            if (!string.IsNullOrEmpty(arch.Hazard.HazardProfileId) && !Hazards.TryGetProfile(arch.Hazard.HazardProfileId, out _))
            {
                errors.Add($"vehicle '{arch.Id}' missing hazardProfileId '{arch.Hazard.HazardProfileId}'");
            }
        }

        IReadOnlyList<MaritimeVesselSpec> allVessels = Vessels.All;
        for (int i = 0; i < allVessels.Count; i++)
        {
            MaritimeVesselSpec v = allVessels[i];
            if (v.DeckAaaMountIds is { Length: > 0 })
            {
                for (int m = 0; m < v.DeckAaaMountIds.Length; m++)
                {
                    if (!Aaa.TryGetEquipment(v.DeckAaaMountIds[m], out _))
                    {
                        errors.Add($"vessel '{v.Id}' missing deckAaaMountId '{v.DeckAaaMountIds[m]}'");
                    }
                }
            }
            if (!string.IsNullOrEmpty(v.HazardProfileId) && !Hazards.TryGetProfile(v.HazardProfileId, out _))
            {
                errors.Add($"vessel '{v.Id}' missing hazardProfileId '{v.HazardProfileId}'");
            }
        }

        for (int i = 0; i < MaritimeLanes.LaneCount; i++)
        {
            string[] laneVesselIds = MaritimeLanes.GetLaneVesselIds(i);
            for (int v = 0; v < laneVesselIds.Length; v++)
            {
                if (!Vessels.TryGetById(laneVesselIds[v], out _))
                {
                    errors.Add($"maritime lane[{i}] references missing vesselId '{laneVesselIds[v]}'");
                }
            }
        }

        for (int i = 0; i < MaritimeBerths.Count; i++)
        {
            MaritimeBerth berth = MaritimeBerths.GetBerth(i);
            if (!Vessels.TryGetById(berth.VesselId, out _))
            {
                errors.Add($"maritime berth '{berth.Id}' references missing vesselId '{berth.VesselId}'");
            }
        }

        return errors.Count == 0;
    }

    /// <summary>
    /// Builds an <see cref="AaaAircraftTarget"/> wired with the aircraft's real 32-part OBB hitbox
    /// layout, orientation, airframe damage state, drop tanks, wingspan, AGL, and engine count
    /// (zero allocations; eliminates oversized non-rotating fallback AABBs).
    /// </summary>
    public static AaaAircraftTarget CreateAaaTarget(
        uint aircraftId,
        AircraftSimulator sim,
        Vec3 localPos,
        AaaFaction faction,
        double groundAltM = double.NaN)
    {
        double agl = double.IsFinite(groundAltM) ? localPos.Z - groundAltM : double.NaN;
        return new AaaAircraftTarget(
            aircraftId,
            localPos,
            sim.State.VelocityEnu,
            faction,
            sim.State.Orientation,
            sim.HitboxLayout,
            sim.AirframeDamage,
            sim.Stores,
            sim.Definition.WingSpanM,
            agl,
            IsMultiEngine: sim.Definition.EngineCount > 1);
    }

    /// <summary>
    /// Applies one <see cref="AaaAirframeDamageEvent"/> to <paramref name="sim"/> without double-counting
    /// damage or synthesizing heavy TNT blast shrapnel for direct small-caliber hits. When
    /// <see cref="AaaAirframeDamageEvent.AppliedToAirframe"/> is true, <see cref="AaaProjectilePool"/>
    /// has already resolved exact terminal ballistics onto <see cref="AircraftSimulator.AirframeDamage"/>,
    /// so we sync aggregate <see cref="AircraftSimulator.Health"/> cleanly from
    /// <see cref="AirframeDamageState.DerivedHealthFraction"/> (matching <see cref="WeaponSystem"/>)
    /// and apply only turbulence impulse.
    /// </summary>
    public static void ApplyAaaDamageEvent(AircraftSimulator sim, in AaaAirframeDamageEvent evt)
    {
        double maxHp = sim.Definition.StructuralHealth;
        if (evt.AppliedToAirframe)
        {
            if (maxHp > 0.0)
            {
                double derived = sim.AirframeDamage.IsDestroyed
                    ? 0.0
                    : maxHp * sim.AirframeDamage.DerivedHealthFraction();
                sim.Health = DeterministicMath.Min(sim.Health, derived);
            }
        }
        else if (evt.NormalizedDamage > 0.0)
        {
            if (maxHp > 0.0)
            {
                sim.Health = DeterministicMath.Max(0.0, sim.Health - evt.NormalizedDamage * maxHp);
            }

            if (!evt.IsDirectHit || evt.ExplosiveMassKg >= 0.05)
            {
                AaaBatteryModel.ApplyAirframeHazardShrapnel(
                    sim.HitboxLayout,
                    sim.AirframeDamage,
                    sim.State.Position,
                    sim.State.Orientation,
                    evt.BlastPosition,
                    evt.NormalizedDamage,
                    sim.Stores,
                    explicitRadiusM: evt.BlastRadiusM,
                    explicitExplosiveMassKg: evt.ExplosiveMassKg);
            }
        }

        if (evt.TurbulenceImpulseMs > 0.0)
        {
            Vec3 away = sim.State.Position - evt.BlastPosition;
            double len = away.Length;
            Vec3 dir = len > 0.1 ? away * (1.0 / len) : Vec3.UnitZ;
            sim.State.VelocityEnu += dir * evt.TurbulenceImpulseMs;
        }
    }

    /// <summary>
    /// Applies normalized blast/shrapnel damage scaled by <see cref="AircraftDefinition.StructuralHealth"/>
    /// (never current <c>Health</c>) and pushes airframe velocity away from <paramref name="blastPos"/>.
    /// Shared across SP (<c>Main.LivingWorld</c>) and MP (<c>NetworkServer.LivingWorld</c>).
    /// </summary>
    public static void ApplyAirframeHazard(
        AircraftSimulator sim,
        double normalizedDamage,
        double turbulenceImpulseMs,
        Vec3 blastPos)
    {
        if (normalizedDamage > 0.0)
        {
            double maxHp = sim.Definition.StructuralHealth;
            if (maxHp > 0.0)
            {
                sim.Health = DeterministicMath.Max(0.0, sim.Health - normalizedDamage * maxHp);
            }

            ApplyAirframeFlakShrapnel(sim, normalizedDamage, blastPos);
        }

        if (turbulenceImpulseMs > 0.0)
        {
            Vec3 away = sim.State.Position - blastPos;
            double len = away.Length;
            Vec3 dir = len > 0.1 ? away * (1.0 / len) : Vec3.UnitZ;
            sim.State.VelocityEnu += dir * turbulenceImpulseMs;
        }
    }

    private static void ApplyAirframeFlakShrapnel(
        AircraftSimulator sim,
        double normalizedDamage,
        Vec3 blastPos)
    {
        AaaBatteryModel.ApplyAirframeHazardShrapnel(
            sim.HitboxLayout,
            sim.AirframeDamage,
            sim.State.Position,
            sim.State.Orientation,
            blastPos,
            normalizedDamage,
            sim.Stores);
    }

    /// <summary>Builds a valid empty <see cref="RailNetworkGraph"/> when no <c>ISRN</c> sidecar is installed.</summary>
    public static RailNetworkGraph CreateEmptyRailGraph() =>
        new(new RailNetworkData
        {
            Nodes = Array.Empty<RailNode>(),
            Edges = Array.Empty<RailEdge>(),
            VertexEastM = Array.Empty<double>(),
            VertexNorthM = Array.Empty<double>(),
            Yards = Array.Empty<RailYardRecord>(),
            CsrOffsets = new uint[] { 0u },
            CsrEdgeRefs = Array.Empty<RailCsrEdgeRef>(),
            SourcePinFingerprint = 0UL,
        });

    private static string ReadText(string resPath)
    {
        if (!FileAccess.FileExists(resPath))
        {
            throw new System.IO.FileNotFoundException($"Missing Living World catalog '{resPath}'.");
        }
        return FileAccess.GetFileAsString(resPath);
    }
}
