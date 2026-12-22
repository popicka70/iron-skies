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
        AirframeDamageState af = sim.AirframeDamage;
        Vec3 rel = sim.State.Orientation.InverseRotate(blastPos - sim.State.Position);
        double panelHit = DeterministicMath.Clamp(normalizedDamage * 0.55, 0.02, 0.30);

        if (rel.Y < -0.5)
        {
            af.DamagePart(AirframePartId.WingInnerL, panelHit);
            af.DamagePart(AirframePartId.WingOuterL, panelHit * 0.75);
        }
        else if (rel.Y > 0.5)
        {
            af.DamagePart(AirframePartId.WingInnerR, panelHit);
            af.DamagePart(AirframePartId.WingOuterR, panelHit * 0.75);
        }
        else if (rel.X < -0.5)
        {
            af.DamagePart(AirframePartId.FuselageRear, panelHit);
            af.DamagePart(AirframePartId.Fin, panelHit * 0.65);
        }
        else
        {
            af.DamagePart(AirframePartId.FuselageCenter, panelHit * 0.6);
            af.DamagePart(AirframePartId.Engine0, panelHit * 0.65);
        }

        if (normalizedDamage >= 0.08)
        {
            af.DamageEngineFluid(0, normalizedDamage * 0.08, normalizedDamage * 0.06);
        }

        if (normalizedDamage >= 0.12)
        {
            uint selector = (uint)(DeterministicMath.Abs(rel.X * 13.0 + rel.Y * 29.0 + rel.Z * 7.0) + normalizedDamage * 97.0) % 5u;
            EquipmentFailureFlags eq = selector switch
            {
                0 => EquipmentFailureFlags.Radio,
                1 => EquipmentFailureFlags.Instruments,
                2 => EquipmentFailureFlags.Electrical,
                3 => EquipmentFailureFlags.Hydraulics,
                _ => EquipmentFailureFlags.ControlCables,
            };
            af.FailEquipment(eq);
        }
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
