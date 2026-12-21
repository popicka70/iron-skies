using System.Text.Json;
using System.Text.Json.Serialization;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Vehicles;

/// <summary>Archetype family for WW2 surface vessels and submarines (ADR-0034).</summary>
public enum VesselClass : byte
{
    InlandCraft = 0,
    CoastalCraft = 1,
    FastAttack = 2,
    PatrolEscort = 3,
    Merchant = 4,
    Combatant = 5,
    Submarine = 6,
}

/// <summary>Historical belligerent/neutral alignment for <see cref="MissionDate"/> filtering.</summary>
public enum VesselFaction : byte
{
    Neutral = 0,
    Allied = 1,
    Axis = 2,
}

/// <summary>Cargo/magazine volatility class coupled to ADR-0037 hazard events.</summary>
public enum VesselCargoHazardClass : byte
{
    None = 0,
    Fuel = 1,
    FuelTanker = 2,
    Munitions = 3,
    Magazine = 4,
}

/// <summary>Submarine-specific diving, crash-dive, and pressure-hull specification.</summary>
public sealed class SubmarineSpec
{
    public double PeriscopeDepthM { get; init; }
    public double SnorkelDepthM { get; init; }
    public double PatrolDepthM { get; init; }
    public double MinSafeDiveDepthM { get; init; } = 20.0;
    public double MaxOperatingDepthM { get; init; }
    public double CrushDepthM { get; init; }
    public double CrashDiveDurationSec { get; init; }
    public double CrashDivePitchDeg { get; init; }
    public double NormalDiveRateMs { get; init; }
    public double SurfaceRateMs { get; init; }
    public double EmergencyBlowRateMs { get; init; }
    public double PressureHullStrength { get; init; }
    public double GunImmuneDepthM { get; init; } = 6.0;
    public double CannotDiveIntegrityFraction { get; init; } = 0.60;
}

/// <summary>Immutable data specification for one maritime vessel or submarine archetype.</summary>
public sealed class MaritimeVesselSpec
{
    public required string Id { get; init; }
    public required string DisplayName { get; init; }
    public VesselClass VesselClass { get; init; }
    public VesselFaction Faction { get; init; }
    public required string Nation { get; init; }
    public MissionDate ActiveFrom { get; init; }
    public MissionDate ActiveTo { get; init; }
    public bool InlandAllowed { get; init; }

    public double LengthM { get; init; }
    public double BeamM { get; init; }
    public double FreeboardM { get; init; }
    public double DraftM { get; init; }
    public double DisplacementTonnes { get; init; }

    public double MaxSpeedMs { get; init; }
    public double MaxReverseSpeedMs { get; init; }
    public double SubmergedSpeedMs { get; init; }
    public double AccelMs2 { get; init; }
    public double DecelMs2 { get; init; }
    public double TurningCircleDiameterM { get; init; }
    public double MaxRudderAngleDeg { get; init; }

    public int CompartmentCount { get; init; }
    public double BeltArmorMmRha { get; init; }
    public double DeckArmorMmRha { get; init; }
    public double SuperstructureArmorMmRha { get; init; }
    public double DeckArmamentArmorMmRha { get; init; }
    public double HullStrength { get; init; }
    public double SuperstructureStrength { get; init; }
    public double DeckArmamentStrength { get; init; }
    public double ReserveBuoyancyFactor { get; init; }

    public double NaturalRollPeriodSec { get; init; }
    public double NaturalPitchPeriodSec { get; init; }

    public required string[] DeckAaaMountIds { get; init; }
    public VesselCargoHazardClass CargoHazardClass { get; init; }
    public required string HazardProfileId { get; init; }
    public double HazardEquivalentTntKg { get; init; }
    public double HazardFuelMassKg { get; init; }

    public SubmarineSpec? Submarine { get; init; }

    /// <summary>
    /// Optional <c>res://</c> path to an authored 3D GLB hull model (waterline at Y = 0,
    /// bow toward -Z, starboard +X). Empty falls back to the procedural hull batch.
    /// </summary>
    public string ModelPath { get; init; } = string.Empty;

    public bool IsSubmarine => VesselClass == VesselClass.Submarine && Submarine is not null;

    public bool IsActiveOn(MissionDate date) => date >= ActiveFrom && date <= ActiveTo;
}

/// <summary>
/// Engine-free JSON loader and validated catalog for <c>game/assets/vehicles/vessels.json</c>.
/// Uses <see cref="System.Text.Json"/> source generation (zero runtime reflection).
/// </summary>
public sealed class MaritimeVesselCatalog
{
    public const int SupportedVersion = 1;
    public const int MinCompartments = 1;
    public const int MaxCompartments = 6;
    public const double MinimumSubmarineDiveDepthM = 20.0;

    private readonly MaritimeVesselSpec[] _vessels;
    private readonly Dictionary<string, MaritimeVesselSpec> _byId;

    private MaritimeVesselCatalog(MaritimeVesselSpec[] vessels)
    {
        _vessels = vessels;
        _byId = new Dictionary<string, MaritimeVesselSpec>(vessels.Length, StringComparer.Ordinal);
        for (int i = 0; i < vessels.Length; i++)
        {
            _byId[vessels[i].Id] = vessels[i];
        }
    }

    public int Count => _vessels.Length;
    public IReadOnlyList<MaritimeVesselSpec> All => _vessels;

    public bool TryGetById(string id, out MaritimeVesselSpec spec)
    {
        if (string.IsNullOrEmpty(id))
        {
            spec = null!;
            return false;
        }

        return _byId.TryGetValue(id, out spec!);
    }

    public MaritimeVesselSpec GetRequired(string id) =>
        TryGetById(id, out MaritimeVesselSpec spec)
            ? spec
            : throw new KeyNotFoundException($"Unknown maritime vessel archetype '{id}'.");

    /// <summary>Appends matching vessels into caller-provided list without internal allocations.</summary>
    public int CopyActiveInto(MissionDate date, VesselFaction? faction, List<MaritimeVesselSpec> target)
    {
        int added = 0;
        for (int i = 0; i < _vessels.Length; i++)
        {
            MaritimeVesselSpec vessel = _vessels[i];
            if (!vessel.IsActiveOn(date))
            {
                continue;
            }

            if (faction is { } required && vessel.Faction != required)
            {
                continue;
            }

            target.Add(vessel);
            added++;
        }

        return added;
    }

    public List<MaritimeVesselSpec> Filter(MissionDate date, VesselFaction? faction = null)
    {
        var result = new List<MaritimeVesselSpec>(_vessels.Length);
        CopyActiveInto(date, faction, result);
        return result;
    }

    public static MaritimeVesselCatalog LoadFromFile(string path)
    {
        if (!File.Exists(path))
        {
            throw new FileNotFoundException($"Maritime vessel catalog not found: {path}", path);
        }

        return Parse(File.ReadAllText(path));
    }

    public static MaritimeVesselCatalog Parse(string json)
    {
        VesselCatalogDto? dto = JsonSerializer.Deserialize(json, MaritimeVesselJsonContext.Default.VesselCatalogDto)
            ?? throw new InvalidDataException("vessels.json is empty.");

        if (dto.Version != SupportedVersion)
        {
            throw new InvalidDataException(
                $"vessels.json version {dto.Version} is unsupported (expected {SupportedVersion}).");
        }

        if (dto.Vessels is null || dto.Vessels.Length == 0)
        {
            throw new InvalidDataException("vessels.json must define at least one vessel.");
        }

        var seenIds = new HashSet<string>(dto.Vessels.Length, StringComparer.Ordinal);
        var specs = new MaritimeVesselSpec[dto.Vessels.Length];
        for (int i = 0; i < dto.Vessels.Length; i++)
        {
            MaritimeVesselSpec spec = ConvertAndValidate(dto.Vessels[i], i);
            if (!seenIds.Add(spec.Id))
            {
                throw new InvalidDataException($"vessels.json duplicate vessel id '{spec.Id}'.");
            }

            specs[i] = spec;
        }

        return new MaritimeVesselCatalog(specs);
    }

    private static MaritimeVesselSpec ConvertAndValidate(VesselEntryDto dto, int index)
    {
        string prefix = $"vessels[{index}]";
        if (string.IsNullOrWhiteSpace(dto.Id))
        {
            throw new InvalidDataException($"{prefix}.id is required.");
        }

        string id = dto.Id.Trim();
        prefix = $"vessels['{id}']";
        string displayName = string.IsNullOrWhiteSpace(dto.DisplayName) ? id : dto.DisplayName.Trim();
        string nation = string.IsNullOrWhiteSpace(dto.Nation) ? "NEUTRAL" : dto.Nation.Trim();

        VesselClass vesselClass = ParseVesselClass(dto.VesselClass, prefix);
        VesselFaction faction = ParseFaction(dto.Faction, prefix);
        VesselCargoHazardClass hazardClass = ParseHazardClass(dto.CargoHazardClass, prefix);

        if (!MissionDate.TryParseRangeBound(dto.ActiveFrom, isUpperBound: false, out MissionDate activeFrom))
        {
            throw new InvalidDataException($"{prefix}.activeFrom '{dto.ActiveFrom}' is invalid.");
        }

        if (!MissionDate.TryParseRangeBound(dto.ActiveTo, isUpperBound: true, out MissionDate activeTo))
        {
            throw new InvalidDataException($"{prefix}.activeTo '{dto.ActiveTo}' is invalid.");
        }

        if (activeFrom > activeTo)
        {
            throw new InvalidDataException($"{prefix}: activeFrom ({activeFrom}) exceeds activeTo ({activeTo}).");
        }

        RequirePositive(dto.LengthM, $"{prefix}.lengthM");
        RequirePositive(dto.BeamM, $"{prefix}.beamM");
        RequirePositive(dto.FreeboardM, $"{prefix}.freeboardM");
        RequirePositive(dto.DraftM, $"{prefix}.draftM");
        RequirePositive(dto.DisplacementTonnes, $"{prefix}.displacementTonnes");
        RequirePositive(dto.MaxSpeedMs, $"{prefix}.maxSpeedMs");
        RequireNonNegative(dto.MaxReverseSpeedMs, $"{prefix}.maxReverseSpeedMs");
        RequireNonNegative(dto.SubmergedSpeedMs, $"{prefix}.submergedSpeedMs");
        RequirePositive(dto.AccelMs2, $"{prefix}.accelMs2");
        RequirePositive(dto.DecelMs2, $"{prefix}.decelMs2");
        RequirePositive(dto.TurningCircleDiameterM, $"{prefix}.turningCircleDiameterM");
        RequirePositive(dto.MaxRudderAngleDeg, $"{prefix}.maxRudderAngleDeg");
        RequirePositive(dto.HullStrength, $"{prefix}.hullStrength");
        RequirePositive(dto.SuperstructureStrength, $"{prefix}.superstructureStrength");
        RequireNonNegative(dto.DeckArmamentStrength, $"{prefix}.deckArmamentStrength");
        RequireNonNegative(dto.BeltArmorMmRha, $"{prefix}.beltArmorMmRha");
        RequireNonNegative(dto.DeckArmorMmRha, $"{prefix}.deckArmorMmRha");
        RequireNonNegative(dto.SuperstructureArmorMmRha, $"{prefix}.superstructureArmorMmRha");
        RequireNonNegative(dto.DeckArmamentArmorMmRha, $"{prefix}.deckArmamentArmorMmRha");
        RequirePositive(dto.NaturalRollPeriodSec, $"{prefix}.naturalRollPeriodSec");
        RequirePositive(dto.NaturalPitchPeriodSec, $"{prefix}.naturalPitchPeriodSec");
        RequireNonNegative(dto.HazardEquivalentTntKg, $"{prefix}.hazardEquivalentTntKg");
        RequireNonNegative(dto.HazardFuelMassKg, $"{prefix}.hazardFuelMassKg");

        if (dto.CompartmentCount < MinCompartments || dto.CompartmentCount > MaxCompartments)
        {
            throw new InvalidDataException(
                $"{prefix}.compartmentCount must be in [{MinCompartments}, {MaxCompartments}].");
        }

        if (!double.IsFinite(dto.ReserveBuoyancyFactor) || dto.ReserveBuoyancyFactor <= 0.1 || dto.ReserveBuoyancyFactor >= 1.0)
        {
            throw new InvalidDataException($"{prefix}.reserveBuoyancyFactor must be in (0.1, 1.0).");
        }

        string[] aaaIds = Array.Empty<string>();
        if (dto.DeckAaaMountIds is { Length: > 0 } rawAaa)
        {
            aaaIds = new string[rawAaa.Length];
            for (int i = 0; i < rawAaa.Length; i++)
            {
                if (string.IsNullOrWhiteSpace(rawAaa[i]))
                {
                    throw new InvalidDataException($"{prefix}.deckAaaMountIds[{i}] is empty.");
                }

                aaaIds[i] = rawAaa[i].Trim();
            }
        }

        SubmarineSpec? submarine = null;
        if (vesselClass == VesselClass.Submarine)
        {
            if (dto.Submarine is null)
            {
                throw new InvalidDataException($"{prefix}.submarine block is required for Submarine class.");
            }

            submarine = ValidateSubmarine(dto.Submarine, dto.SubmergedSpeedMs, prefix);
        }
        else if (dto.Submarine is not null)
        {
            throw new InvalidDataException($"{prefix}.submarine block is only valid for Submarine class.");
        }

        return new MaritimeVesselSpec
        {
            Id = id,
            DisplayName = displayName,
            VesselClass = vesselClass,
            Faction = faction,
            Nation = nation,
            ActiveFrom = activeFrom,
            ActiveTo = activeTo,
            InlandAllowed = dto.InlandAllowed,
            LengthM = dto.LengthM,
            BeamM = dto.BeamM,
            FreeboardM = dto.FreeboardM,
            DraftM = dto.DraftM,
            DisplacementTonnes = dto.DisplacementTonnes,
            MaxSpeedMs = dto.MaxSpeedMs,
            MaxReverseSpeedMs = dto.MaxReverseSpeedMs,
            SubmergedSpeedMs = dto.SubmergedSpeedMs,
            AccelMs2 = dto.AccelMs2,
            DecelMs2 = dto.DecelMs2,
            TurningCircleDiameterM = dto.TurningCircleDiameterM,
            MaxRudderAngleDeg = dto.MaxRudderAngleDeg,
            CompartmentCount = dto.CompartmentCount,
            BeltArmorMmRha = dto.BeltArmorMmRha,
            DeckArmorMmRha = dto.DeckArmorMmRha,
            SuperstructureArmorMmRha = dto.SuperstructureArmorMmRha,
            DeckArmamentArmorMmRha = dto.DeckArmamentArmorMmRha,
            HullStrength = dto.HullStrength,
            SuperstructureStrength = dto.SuperstructureStrength,
            DeckArmamentStrength = dto.DeckArmamentStrength,
            ReserveBuoyancyFactor = dto.ReserveBuoyancyFactor,
            NaturalRollPeriodSec = dto.NaturalRollPeriodSec,
            NaturalPitchPeriodSec = dto.NaturalPitchPeriodSec,
            DeckAaaMountIds = aaaIds,
            CargoHazardClass = hazardClass,
            HazardProfileId = dto.HazardProfileId?.Trim() ?? string.Empty,
            HazardEquivalentTntKg = dto.HazardEquivalentTntKg,
            HazardFuelMassKg = dto.HazardFuelMassKg,
            Submarine = submarine,
            ModelPath = dto.ModelPath?.Trim() ?? string.Empty,
        };
    }

    private static SubmarineSpec ValidateSubmarine(SubmarineDto s, double submergedSpeedMs, string prefix)
    {
        RequirePositive(submergedSpeedMs, $"{prefix}.submergedSpeedMs");
        RequirePositive(s.PeriscopeDepthM, $"{prefix}.submarine.periscopeDepthM");
        RequirePositive(s.SnorkelDepthM, $"{prefix}.submarine.snorkelDepthM");
        RequirePositive(s.PatrolDepthM, $"{prefix}.submarine.patrolDepthM");
        RequirePositive(s.NormalDiveRateMs, $"{prefix}.submarine.normalDiveRateMs");
        RequirePositive(s.SurfaceRateMs, $"{prefix}.submarine.surfaceRateMs");
        RequirePositive(s.EmergencyBlowRateMs, $"{prefix}.submarine.emergencyBlowRateMs");
        RequirePositive(s.PressureHullStrength, $"{prefix}.submarine.pressureHullStrength");
        RequirePositive(s.GunImmuneDepthM, $"{prefix}.submarine.gunImmuneDepthM");

        if (!double.IsFinite(s.MinSafeDiveDepthM) || s.MinSafeDiveDepthM < MinimumSubmarineDiveDepthM)
        {
            throw new InvalidDataException(
                $"{prefix}.submarine.minSafeDiveDepthM must be >= {MinimumSubmarineDiveDepthM}.");
        }

        if (!double.IsFinite(s.MaxOperatingDepthM) || s.MaxOperatingDepthM <= s.MinSafeDiveDepthM)
        {
            throw new InvalidDataException($"{prefix}.submarine.maxOperatingDepthM must exceed minSafeDiveDepthM.");
        }

        if (!double.IsFinite(s.CrushDepthM) || s.CrushDepthM <= s.MaxOperatingDepthM)
        {
            throw new InvalidDataException($"{prefix}.submarine.crushDepthM must exceed maxOperatingDepthM.");
        }

        if (!double.IsFinite(s.CrashDiveDurationSec) || s.CrashDiveDurationSec < 25.0 || s.CrashDiveDurationSec > 45.0)
        {
            throw new InvalidDataException($"{prefix}.submarine.crashDiveDurationSec must be in [25, 45].");
        }

        if (!double.IsFinite(s.CrashDivePitchDeg) || s.CrashDivePitchDeg > -12.0 || s.CrashDivePitchDeg < -18.0)
        {
            throw new InvalidDataException($"{prefix}.submarine.crashDivePitchDeg must be in [-18, -12].");
        }

        if (!double.IsFinite(s.CannotDiveIntegrityFraction)
            || s.CannotDiveIntegrityFraction <= 0.0
            || s.CannotDiveIntegrityFraction >= 1.0)
        {
            throw new InvalidDataException($"{prefix}.submarine.cannotDiveIntegrityFraction must be in (0, 1).");
        }

        return new SubmarineSpec
        {
            PeriscopeDepthM = s.PeriscopeDepthM,
            SnorkelDepthM = s.SnorkelDepthM,
            PatrolDepthM = s.PatrolDepthM,
            MinSafeDiveDepthM = s.MinSafeDiveDepthM,
            MaxOperatingDepthM = s.MaxOperatingDepthM,
            CrushDepthM = s.CrushDepthM,
            CrashDiveDurationSec = s.CrashDiveDurationSec,
            CrashDivePitchDeg = s.CrashDivePitchDeg,
            NormalDiveRateMs = s.NormalDiveRateMs,
            SurfaceRateMs = s.SurfaceRateMs,
            EmergencyBlowRateMs = s.EmergencyBlowRateMs,
            PressureHullStrength = s.PressureHullStrength,
            GunImmuneDepthM = s.GunImmuneDepthM,
            CannotDiveIntegrityFraction = s.CannotDiveIntegrityFraction,
        };
    }

    private static VesselClass ParseVesselClass(string? value, string prefix) =>
        value?.Trim() switch
        {
            "InlandCraft" => VesselClass.InlandCraft,
            "CoastalCraft" => VesselClass.CoastalCraft,
            "FastAttack" => VesselClass.FastAttack,
            "PatrolEscort" => VesselClass.PatrolEscort,
            "Merchant" => VesselClass.Merchant,
            "Combatant" => VesselClass.Combatant,
            "Submarine" => VesselClass.Submarine,
            _ => throw new InvalidDataException($"{prefix}.vesselClass '{value}' is invalid."),
        };

    private static VesselFaction ParseFaction(string? value, string prefix) =>
        value?.Trim() switch
        {
            "Neutral" => VesselFaction.Neutral,
            "Allied" => VesselFaction.Allied,
            "Axis" => VesselFaction.Axis,
            _ => throw new InvalidDataException($"{prefix}.faction '{value}' is invalid."),
        };

    private static VesselCargoHazardClass ParseHazardClass(string? value, string prefix) =>
        value?.Trim() switch
        {
            "None" or null or "" => VesselCargoHazardClass.None,
            "Fuel" => VesselCargoHazardClass.Fuel,
            "FuelTanker" => VesselCargoHazardClass.FuelTanker,
            "Munitions" => VesselCargoHazardClass.Munitions,
            "Magazine" => VesselCargoHazardClass.Magazine,
            _ => throw new InvalidDataException($"{prefix}.cargoHazardClass '{value}' is invalid."),
        };

    private static void RequirePositive(double value, string field)
    {
        if (!double.IsFinite(value) || value <= 0.0)
        {
            throw new InvalidDataException($"{field} must be finite and > 0.");
        }
    }

    private static void RequireNonNegative(double value, string field)
    {
        if (!double.IsFinite(value) || value < 0.0)
        {
            throw new InvalidDataException($"{field} must be finite and >= 0.");
        }
    }
}

internal sealed class VesselCatalogDto
{
    public int Version { get; init; }
    public VesselEntryDto[]? Vessels { get; init; }
}

internal sealed class VesselEntryDto
{
    public string? Id { get; init; }
    public string? DisplayName { get; init; }
    public string? VesselClass { get; init; }
    public string? Faction { get; init; }
    public string? Nation { get; init; }
    public string? ActiveFrom { get; init; }
    public string? ActiveTo { get; init; }
    public bool InlandAllowed { get; init; }
    public double LengthM { get; init; }
    public double BeamM { get; init; }
    public double FreeboardM { get; init; }
    public double DraftM { get; init; }
    public double DisplacementTonnes { get; init; }
    public double MaxSpeedMs { get; init; }
    public double MaxReverseSpeedMs { get; init; }
    public double SubmergedSpeedMs { get; init; }
    public double AccelMs2 { get; init; }
    public double DecelMs2 { get; init; }
    public double TurningCircleDiameterM { get; init; }
    public double MaxRudderAngleDeg { get; init; }
    public int CompartmentCount { get; init; }
    public double BeltArmorMmRha { get; init; }
    public double DeckArmorMmRha { get; init; }
    public double SuperstructureArmorMmRha { get; init; }
    public double DeckArmamentArmorMmRha { get; init; }
    public double HullStrength { get; init; }
    public double SuperstructureStrength { get; init; }
    public double DeckArmamentStrength { get; init; }
    public double ReserveBuoyancyFactor { get; init; }
    public double NaturalRollPeriodSec { get; init; }
    public double NaturalPitchPeriodSec { get; init; }
    public string[]? DeckAaaMountIds { get; init; }
    public string? CargoHazardClass { get; init; }
    public string? HazardProfileId { get; init; }
    public double HazardEquivalentTntKg { get; init; }
    public double HazardFuelMassKg { get; init; }
    public SubmarineDto? Submarine { get; init; }
    public string? ModelPath { get; init; }
}

internal sealed class SubmarineDto
{
    public double PeriscopeDepthM { get; init; }
    public double SnorkelDepthM { get; init; }
    public double PatrolDepthM { get; init; }
    public double MinSafeDiveDepthM { get; init; } = 20.0;
    public double MaxOperatingDepthM { get; init; }
    public double CrushDepthM { get; init; }
    public double CrashDiveDurationSec { get; init; }
    public double CrashDivePitchDeg { get; init; }
    public double NormalDiveRateMs { get; init; }
    public double SurfaceRateMs { get; init; }
    public double EmergencyBlowRateMs { get; init; }
    public double PressureHullStrength { get; init; }
    public double GunImmuneDepthM { get; init; } = 6.0;
    public double CannotDiveIntegrityFraction { get; init; } = 0.60;
}

[JsonSourceGenerationOptions(
    PropertyNameCaseInsensitive = true,
    ReadCommentHandling = JsonCommentHandling.Skip,
    AllowTrailingCommas = true)]
[JsonSerializable(typeof(VesselCatalogDto))]
internal sealed partial class MaritimeVesselJsonContext : JsonSerializerContext;
