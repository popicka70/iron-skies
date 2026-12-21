using System.Text.Json;
using System.Text.Json.Serialization;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Vehicles;

internal sealed class VehicleCatalogDto
{
    public int SchemaVersion { get; set; } = 1;
    public List<VehicleArchetypeDto> Archetypes { get; set; } = new();
}

internal sealed class VehicleArchetypeDto
{
    public string Id { get; set; } = "";
    public string Name { get; set; } = "";
    public string Domain { get; set; } = "Road";
    public string Category { get; set; } = "UtilityTruck";
    public string Faction { get; set; } = "Neutral";
    public string? ActiveFrom { get; set; }
    public string? ActiveTo { get; set; }
    public double LengthM { get; set; }
    public double WidthM { get; set; }
    public double HeightM { get; set; }
    public double MassKg { get; set; }
    public double MaxSpeedMs { get; set; }
    public double PowerKw { get; set; }
    public double MaxAccelMs2 { get; set; }
    public double MaxBrakeDecelMs2 { get; set; }
    public double TractiveEffortN { get; set; }
    public double AirBrakeDecelMs2 { get; set; }
    public double BogieHalfWheelbaseM { get; set; }
    public double CouplerGapM { get; set; }
    public ushort GaugeMm { get; set; } = 1435;
    public ArmorDto Armor { get; set; } = new();
    public double StructuralHp { get; set; } = 100.0;
    public double EngineHp { get; set; } = 60.0;
    public string CargoHazard { get; set; } = "None";
    public string? AaaMountId { get; set; }
    public HazardDto? HazardProfile { get; set; }
    public string WreckVariant { get; set; } = "default_wreck";
    public string? ModelPath { get; set; }
    public List<HitboxDto> Hitboxes { get; set; } = new();
}

internal sealed class ArmorDto
{
    public double FrontMm { get; set; }
    public double SideMm { get; set; }
    public double RearMm { get; set; }
    public double TopMm { get; set; }
}

internal sealed class HazardDto
{
    public string? HazardProfileId { get; set; }
    public double EquivalentTntKg { get; set; }
    public double BleveDelayMinS { get; set; }
    public double BleveDelayMaxS { get; set; }
    public double CookoffRadiusM { get; set; }
    public string SmokePlumeKind { get; set; } = "none";
    public bool AllowCannonIncendiary { get; set; }
}

internal sealed class HitboxDto
{
    public string Zone { get; set; } = "HullOrCargo";
    public double CenterX { get; set; }
    public double CenterY { get; set; }
    public double CenterZ { get; set; }
    public double HalfX { get; set; }
    public double HalfY { get; set; }
    public double HalfZ { get; set; }
    public double ArmorScale { get; set; } = 1.0;
}

[JsonSourceGenerationOptions(PropertyNameCaseInsensitive = true, ReadCommentHandling = JsonCommentHandling.Skip)]
[JsonSerializable(typeof(VehicleCatalogDto))]
internal sealed partial class VehicleCatalogJsonContext : JsonSerializerContext
{
}

/// <summary>
/// Engine-free, reflection-free (<see cref="JsonSerializerContext"/> source-gen) catalog loader
/// for <c>ground_vehicles.json</c> and <c>trains.json</c> (Spec 0063, ADR-0033).
/// </summary>
public sealed class GroundVehicleCatalog
{
    private readonly VehicleArchetype[] _archetypes;
    private readonly Dictionary<string, int> _indexById;

    public GroundVehicleCatalog(VehicleArchetype[] archetypes)
    {
        ArgumentNullException.ThrowIfNull(archetypes);
        _archetypes = archetypes;
        _indexById = new Dictionary<string, int>(archetypes.Length, StringComparer.Ordinal);
        for (int i = 0; i < archetypes.Length; i++)
        {
            _indexById[archetypes[i].Id] = i;
        }
    }

    public int Count => _archetypes.Length;
    public ReadOnlySpan<VehicleArchetype> Archetypes => _archetypes;

    public VehicleArchetype GetAt(int index) => _archetypes[index];

    public bool TryGetIndex(string id, out int index) => _indexById.TryGetValue(id, out index);

    public bool TryGetById(string id, out VehicleArchetype archetype)
    {
        if (_indexById.TryGetValue(id, out int idx))
        {
            archetype = _archetypes[idx];
            return true;
        }

        archetype = null!;
        return false;
    }

    public void CopyFilteredIndices(
        MissionDate? date,
        VehicleFaction? faction,
        VehicleDomain? domain,
        Span<int> indicesOut,
        out int count)
    {
        int n = 0;
        for (int i = 0; i < _archetypes.Length && n < indicesOut.Length; i++)
        {
            VehicleArchetype a = _archetypes[i];
            if (domain is not null && a.Domain != domain.Value) continue;
            if (faction is not null && a.Faction != faction.Value) continue;
            if (!a.IsActiveOn(date)) continue;
            indicesOut[n++] = i;
        }

        count = n;
    }

    public static GroundVehicleCatalog LoadFromJson(string json)
    {
        ArgumentException.ThrowIfNullOrWhiteSpace(json);
        VehicleCatalogDto? dto = JsonSerializer.Deserialize(json, VehicleCatalogJsonContext.Default.VehicleCatalogDto);
        if (dto is null || dto.SchemaVersion != 1)
        {
            throw new InvalidDataException($"Unsupported vehicle catalog schemaVersion ({dto?.SchemaVersion}).");
        }

        var list = new VehicleArchetype[dto.Archetypes.Count];
        for (int i = 0; i < dto.Archetypes.Count; i++)
        {
            list[i] = ConvertAndValidate(dto.Archetypes[i]);
        }

        return new GroundVehicleCatalog(list);
    }

    public static GroundVehicleCatalog LoadFromFile(string path) =>
        LoadFromJson(File.ReadAllText(path));

    public static GroundVehicleCatalog LoadMergedFiles(params string[] paths)
    {
        var combined = new List<VehicleArchetype>();
        foreach (string path in paths)
        {
            GroundVehicleCatalog single = LoadFromFile(path);
            for (int i = 0; i < single.Count; i++)
            {
                combined.Add(single.GetAt(i));
            }
        }

        return new GroundVehicleCatalog(combined.ToArray());
    }

    private static VehicleArchetype ConvertAndValidate(VehicleArchetypeDto d)
    {
        if (string.IsNullOrWhiteSpace(d.Id))
        {
            throw new InvalidDataException("Vehicle archetype missing id.");
        }

        if (d.LengthM <= 0.0 || d.WidthM <= 0.0 || d.HeightM <= 0.0 || d.MassKg <= 0.0)
        {
            throw new InvalidDataException($"Archetype '{d.Id}' has non-positive dimensions or mass.");
        }

        if (d.StructuralHp <= 0.0 || d.EngineHp <= 0.0 || d.MaxSpeedMs <= 0.0)
        {
            throw new InvalidDataException($"Archetype '{d.Id}' has non-positive HP or maxSpeedMs.");
        }

        if (d.Hitboxes.Count is < 1 or > 3)
        {
            throw new InvalidDataException($"Archetype '{d.Id}' must declare 1..3 hitboxes (got {d.Hitboxes.Count}).");
        }

        var domain = Enum.Parse<VehicleDomain>(d.Domain, ignoreCase: true);
        var category = Enum.Parse<VehicleCategory>(d.Category, ignoreCase: true);
        var faction = Enum.Parse<VehicleFaction>(d.Faction, ignoreCase: true);
        var cargo = Enum.Parse<CargoHazardClass>(d.CargoHazard, ignoreCase: true);

        MissionDate? from = ParseDate(d.Id, d.ActiveFrom, isUpper: false);
        MissionDate? to = ParseDate(d.Id, d.ActiveTo, isUpper: true);

        var hitboxes = new VehicleHitbox[d.Hitboxes.Count];
        for (int i = 0; i < d.Hitboxes.Count; i++)
        {
            HitboxDto h = d.Hitboxes[i];
            if (h.HalfX <= 0.0 || h.HalfY <= 0.0 || h.HalfZ <= 0.0)
            {
                throw new InvalidDataException($"Archetype '{d.Id}' hitbox {i} has non-positive half-extent.");
            }

            hitboxes[i] = new VehicleHitbox(
                Enum.Parse<VehicleHitboxZone>(h.Zone, ignoreCase: true),
                h.CenterX,
                h.CenterY,
                h.CenterZ,
                h.HalfX,
                h.HalfY,
                h.HalfZ,
                h.ArmorScale > 0.0 ? h.ArmorScale : 1.0);
        }

        HazardMetadata hazard = d.HazardProfile is null
            ? new HazardMetadata(0.0, 0.0, 0.0, 0.0, "none", false)
            : new HazardMetadata(
                d.HazardProfile.EquivalentTntKg,
                d.HazardProfile.BleveDelayMinS,
                d.HazardProfile.BleveDelayMaxS,
                d.HazardProfile.CookoffRadiusM,
                d.HazardProfile.SmokePlumeKind ?? "none",
                d.HazardProfile.AllowCannonIncendiary,
                d.HazardProfile.HazardProfileId ?? string.Empty);

        return new VehicleArchetype
        {
            Id = d.Id,
            Name = string.IsNullOrWhiteSpace(d.Name) ? d.Id : d.Name,
            Domain = domain,
            Category = category,
            Faction = faction,
            ActiveFrom = from,
            ActiveTo = to,
            LengthM = d.LengthM,
            WidthM = d.WidthM,
            HeightM = d.HeightM,
            MassKg = d.MassKg,
            MaxSpeedMs = d.MaxSpeedMs,
            PowerKw = d.PowerKw,
            MaxAccelMs2 = d.MaxAccelMs2,
            MaxBrakeDecelMs2 = d.MaxBrakeDecelMs2,
            TractiveEffortN = d.TractiveEffortN,
            AirBrakeDecelMs2 = d.AirBrakeDecelMs2,
            BogieHalfWheelbaseM = d.BogieHalfWheelbaseM,
            CouplerGapM = d.CouplerGapM,
            GaugeMm = d.GaugeMm == 0 ? (ushort)1435 : d.GaugeMm,
            Armor = new ArmorSpec(d.Armor.FrontMm, d.Armor.SideMm, d.Armor.RearMm, d.Armor.TopMm),
            StructuralHp = d.StructuralHp,
            EngineHp = d.EngineHp,
            CargoHazard = cargo,
            AaaMountId = d.AaaMountId ?? string.Empty,
            Hazard = hazard,
            WreckVariant = string.IsNullOrWhiteSpace(d.WreckVariant) ? "default_wreck" : d.WreckVariant,
            ModelPath = string.IsNullOrWhiteSpace(d.ModelPath) ? string.Empty : d.ModelPath.Trim(),
            Hitboxes = hitboxes,
        };
    }

    private static MissionDate? ParseDate(string id, string? raw, bool isUpper)
    {
        if (string.IsNullOrWhiteSpace(raw))
        {
            return null;
        }

        if (!MissionDate.TryParseRangeBound(raw, isUpper, out MissionDate date))
        {
            throw new InvalidDataException($"Archetype '{id}' has invalid date '{raw}'.");
        }

        return date;
    }
}
