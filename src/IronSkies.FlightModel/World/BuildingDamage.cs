using System;
using System.Collections.Generic;
using System.IO;
using System.Text.Json;
using System.Text.Json.Serialization;

namespace IronSkies.FlightModel.World;

/// <summary>
/// Discrete visual and collision damage stage for a building or landmark (spec 0022).
/// Stored in bits 0..1 of <see cref="BuildingDamageFlags"/>.
/// </summary>
public enum DamageStage : byte
{
    Intact = 0,
    Light = 1,
    Gutted = 2,
    Rubble = 3,
}

/// <summary>
/// Fire / smoke progression for a damaged building or landmark (spec 0022).
/// Stored in bits 2..3 of <see cref="BuildingDamageFlags"/>.
/// </summary>
public enum FireState : byte
{
    None = 0,
    Smouldering = 1,
    ActiveFire = 2,
    BurnedOut = 3,
}

/// <summary>
/// 1-byte synced destruction attribute payload per non-default building (spec 0022 D1.1):
/// <list type="bullet">
///   <item><description>Bits 0..1: <see cref="DamageStage"/> (Intact/Light/Gutted/Rubble)</description></item>
///   <item><description>Bits 2..3: <see cref="FireState"/> (None/Smouldering/ActiveFire/BurnedOut)</description></item>
///   <item><description>Bits 4..5: <see cref="BreachVariant"/> (0..3 wall-breach quadrant)</description></item>
///   <item><description>Bits 6..7: <see cref="Reserved"/> (future bridge/crater flags, 0 in v1)</description></item>
/// </list>
/// </summary>
public readonly struct BuildingDamageFlags : IEquatable<BuildingDamageFlags>
{
    private const byte StageMask = 0x03;
    private const byte FireMask = 0x0C;
    private const byte BreachMask = 0x30;
    private const byte ReservedMask = 0xC0;

    public static readonly BuildingDamageFlags Intact = default;

    public byte Raw { get; }

    public BuildingDamageFlags(byte raw) => Raw = raw;

    public BuildingDamageFlags(
        DamageStage stage,
        FireState fire = FireState.None,
        byte breachVariant = 0,
        byte reserved = 0)
    {
        Raw = (byte)(
            ((byte)stage & 0x03)
            | (((byte)fire & 0x03) << 2)
            | ((breachVariant & 0x03) << 4)
            | ((reserved & 0x03) << 6));
    }

    public DamageStage Stage => (DamageStage)(Raw & StageMask);

    public FireState Fire => (FireState)((Raw & FireMask) >> 2);

    public byte BreachVariant => (byte)((Raw & BreachMask) >> 4);

    public byte Reserved => (byte)((Raw & ReservedMask) >> 6);

    /// <summary>True when all bits are zero (default intact building, omitted from sparse state).</summary>
    public bool IsDefault => Raw == 0;

    /// <summary>True when the building has lost its roof/upper structure (Gutted or Rubble).</summary>
    public bool IsStructurallyCollapsed => Stage >= DamageStage.Gutted;

    public static BuildingDamageFlags FromRaw(byte raw) => new(raw);

    public BuildingDamageFlags WithStage(DamageStage stage) =>
        new((byte)((Raw & ~StageMask) | ((byte)stage & 0x03)));

    public BuildingDamageFlags WithFire(FireState fire) =>
        new((byte)((Raw & ~FireMask) | (((byte)fire & 0x03) << 2)));

    public BuildingDamageFlags WithBreachVariant(byte breachVariant) =>
        new((byte)((Raw & ~BreachMask) | ((breachVariant & 0x03) << 4)));

    public BuildingDamageFlags WithReserved(byte reserved) =>
        new((byte)((Raw & ~ReservedMask) | ((reserved & 0x03) << 6)));

    public bool Equals(BuildingDamageFlags other) => Raw == other.Raw;

    public override bool Equals(object? obj) => obj is BuildingDamageFlags other && Equals(other);

    public override int GetHashCode() => Raw;

    public static bool operator ==(BuildingDamageFlags left, BuildingDamageFlags right) =>
        left.Raw == right.Raw;

    public static bool operator !=(BuildingDamageFlags left, BuildingDamageFlags right) =>
        left.Raw != right.Raw;

    public override string ToString() =>
        $"{Stage}/{Fire}/B{BreachVariant}" + (Reserved != 0 ? $"/R{Reserved}" : "");
}

/// <summary>
/// Data-driven blast-only structural hardness for one building archetype or landmark kind
/// (loaded from <c>game/assets/structures/destruction.json</c>).
/// Guns and cannons never damage buildings (spec 0022 owner decision 2026-12-07), so no
/// cannon/MG multipliers exist here.
/// </summary>
public readonly struct BuildingArchetypeHardness : IEquatable<BuildingArchetypeHardness>
{
    public ushort MaxHp { get; }
    public double FireChance { get; }
    public double RubbleHeightM { get; }

    public BuildingArchetypeHardness(ushort maxHp, double fireChance, double rubbleHeightM)
    {
        MaxHp = maxHp;
        FireChance = fireChance;
        RubbleHeightM = rubbleHeightM;
    }

    public void Validate(string id)
    {
        if (MaxHp < 1)
        {
            throw new InvalidDataException($"destruction archetype '{id}': maxHp must be >= 1 (got {MaxHp}).");
        }

        if (!double.IsFinite(FireChance) || FireChance < 0.0 || FireChance > 1.0)
        {
            throw new InvalidDataException(
                $"destruction archetype '{id}': fireChance must be in [0, 1] (got {FireChance}).");
        }

        if (!double.IsFinite(RubbleHeightM) || RubbleHeightM <= 0.0 || RubbleHeightM > 10.0)
        {
            throw new InvalidDataException(
                $"destruction archetype '{id}': rubbleHeightM must be in (0, 10] (got {RubbleHeightM}).");
        }
    }

    public bool Equals(BuildingArchetypeHardness other) =>
        MaxHp == other.MaxHp
        && FireChance.Equals(other.FireChance)
        && RubbleHeightM.Equals(other.RubbleHeightM);

    public override bool Equals(object? obj) =>
        obj is BuildingArchetypeHardness other && Equals(other);

    public override int GetHashCode() => HashCode.Combine(MaxHp, FireChance, RubbleHeightM);

    public static bool operator ==(BuildingArchetypeHardness left, BuildingArchetypeHardness right) =>
        left.Equals(right);

    public static bool operator !=(BuildingArchetypeHardness left, BuildingArchetypeHardness right) =>
        !left.Equals(right);
}

/// <summary>
/// Read-only query surface consumed by <see cref="StructureObstacleField"/> (Phase 2) and
/// renderers without coupling them to mutation logic.
/// </summary>
public interface IBuildingDamageReader
{
    BuildingDamageFlags GetBuildingFlags(
        int cellX,
        int cellY,
        ulong canonicalId,
        double localEastM,
        double localNorthM);

    BuildingDamageFlags GetLandmarkFlags(ulong landmarkKey);

    double GetRubbleHeightM(byte archetypeIndex);
}

/// <summary>
/// Validated destruction tuning loaded from <c>game/assets/structures/destruction.json</c>.
/// Engine-free and allocation-free on lookup by archetype index.
/// </summary>
public sealed class DestructionConfig
{
    public const int CurrentVersion = 1;
    public const int DefaultLightThresholdPercent = 90;
    public const int DefaultGuttedThresholdPercent = 60;
    public const int DefaultRubbleThresholdPercent = 15;
    public const int DefaultActiveFireSeconds = 180;
    public const int DefaultSmoulderingSeconds = 300;
    public const double DefaultRubbleHeightM = 2.2;
    public const byte UnknownArchetypeIndex = byte.MaxValue;

    /// <summary>
    /// All landmark recipe kinds from <c>tools/mapgen/landmarks.py</c> (<c>LANDMARK_KINDS</c>).
    /// Every kind must be defined in <c>destruction.json</c>.
    /// </summary>
    public static readonly string[] RequiredLandmarkKinds =
    {
        "castle", "chateau", "abbey", "cathedral", "church",
        "lighthouse", "works", "bridge_bascule", "dam", "tower",
        "belfry", "bridge_arch", "pen",
    };

    /// <summary>
    /// Landmark recipe kinds that do not already appear in <see cref="StructureCell.Archetypes"/>,
    /// assigned contiguous byte indices immediately after <c>StructureCell.Archetypes.Length</c>
    /// so <see cref="GetHardness(byte)"/> and <see cref="IBuildingDamageReader.GetRubbleHeightM"/>
    /// resolve all 29 archetypes and landmark kinds in O(1) without heap allocation.
    /// </summary>
    private static readonly string[] ExtraLandmarkKinds =
    {
        "works", "bridge_bascule", "dam", "tower", "belfry", "bridge_arch", "pen",
    };

    private static readonly Dictionary<string, byte> NameToIndex = BuildNameToIndex();

    private readonly BuildingArchetypeHardness[] _byArchetypeIndex;
    private readonly Dictionary<string, BuildingArchetypeHardness> _byName;

    public int LightThresholdPercent { get; }
    public int GuttedThresholdPercent { get; }
    public int RubbleThresholdPercent { get; }
    public int ActiveFireSeconds { get; }
    public int SmoulderingSeconds { get; }
    public BuildingArchetypeHardness DefaultHardness { get; }
    public SegmentedDestructionConfig Segmented { get; }

    public int ArchetypeCount => _byName.Count;

    public DestructionConfig(
        int lightThresholdPercent,
        int guttedThresholdPercent,
        int rubbleThresholdPercent,
        int activeFireSeconds,
        int smoulderingSeconds,
        BuildingArchetypeHardness defaultHardness,
        IReadOnlyDictionary<string, BuildingArchetypeHardness> archetypes)
        : this(
            lightThresholdPercent,
            guttedThresholdPercent,
            rubbleThresholdPercent,
            activeFireSeconds,
            smoulderingSeconds,
            defaultHardness,
            archetypes,
            SegmentedDestructionConfig.Default)
    {
    }

    public DestructionConfig(
        int lightThresholdPercent,
        int guttedThresholdPercent,
        int rubbleThresholdPercent,
        int activeFireSeconds,
        int smoulderingSeconds,
        BuildingArchetypeHardness defaultHardness,
        IReadOnlyDictionary<string, BuildingArchetypeHardness> archetypes,
        SegmentedDestructionConfig? segmented)
    {
        if (rubbleThresholdPercent < 0
            || guttedThresholdPercent <= rubbleThresholdPercent
            || lightThresholdPercent <= guttedThresholdPercent
            || lightThresholdPercent > 100)
        {
            throw new InvalidDataException(
                $"destruction thresholds must satisfy 0 <= rubble ({rubbleThresholdPercent}) "
                + $"< gutted ({guttedThresholdPercent}) < light ({lightThresholdPercent}) <= 100.");
        }

        if (activeFireSeconds < 1)
        {
            throw new InvalidDataException(
                $"destruction activeFireSeconds must be >= 1 (got {activeFireSeconds}).");
        }

        if (smoulderingSeconds < 1)
        {
            throw new InvalidDataException(
                $"destruction smoulderingSeconds must be >= 1 (got {smoulderingSeconds}).");
        }

        defaultHardness.Validate("default");

        LightThresholdPercent = lightThresholdPercent;
        GuttedThresholdPercent = guttedThresholdPercent;
        RubbleThresholdPercent = rubbleThresholdPercent;
        ActiveFireSeconds = activeFireSeconds;
        SmoulderingSeconds = smoulderingSeconds;
        DefaultHardness = defaultHardness;
        Segmented = segmented ?? SegmentedDestructionConfig.Default;

        _byName = new Dictionary<string, BuildingArchetypeHardness>(
            archetypes.Count, StringComparer.OrdinalIgnoreCase);
        foreach (KeyValuePair<string, BuildingArchetypeHardness> kv in archetypes)
        {
            kv.Value.Validate(kv.Key);
            _byName[kv.Key] = kv.Value;
        }

        int baseCount = StructureCell.Archetypes.Length;
        _byArchetypeIndex = new BuildingArchetypeHardness[baseCount + ExtraLandmarkKinds.Length];
        for (int i = 0; i < baseCount; i++)
        {
            string name = StructureCell.Archetypes[i];
            if (!_byName.TryGetValue(name, out BuildingArchetypeHardness hardness))
            {
                throw new InvalidDataException(
                    $"destruction config is missing required cell archetype '{name}'.");
            }

            _byArchetypeIndex[i] = hardness;
        }

        for (int i = 0; i < RequiredLandmarkKinds.Length; i++)
        {
            string kind = RequiredLandmarkKinds[i];
            if (!_byName.ContainsKey(kind))
            {
                throw new InvalidDataException(
                    $"destruction config is missing required landmark kind '{kind}'.");
            }
        }

        for (int i = 0; i < ExtraLandmarkKinds.Length; i++)
        {
            _byArchetypeIndex[baseCount + i] = _byName[ExtraLandmarkKinds[i]];
        }
    }

    /// <summary>
    /// Maps a cell archetype name or landmark kind to its O(1) index for
    /// <see cref="GetHardness(byte)"/> and <see cref="IBuildingDamageReader.GetRubbleHeightM"/>.
    /// Returns <see cref="UnknownArchetypeIndex"/> for unknown names.
    /// </summary>
    public static byte ArchetypeIndexForName(string? name) =>
        !string.IsNullOrEmpty(name) && NameToIndex.TryGetValue(name, out byte index)
            ? index
            : UnknownArchetypeIndex;

    /// <summary>
    /// Deprecated v1 placeholder (spec 0022): returns false now that Spec 0040 implements
    /// progressive multi-section bridge and dam destruction. Use <see cref="IsBridgeOrDamKind"/>
    /// to identify segmented bridge/dam landmark kinds.
    /// </summary>
    public static bool IsDeferredStructureKind(string? kind) => false;

    /// <summary>True for bridge and dam landmark kinds (<c>bridge_*</c>, <c>dam</c>).</summary>
    public static bool IsBridgeOrDamKind(string? kind)
    {
        if (string.IsNullOrEmpty(kind))
        {
            return false;
        }

        return kind.StartsWith("bridge_", StringComparison.OrdinalIgnoreCase)
            || string.Equals(kind, "dam", StringComparison.OrdinalIgnoreCase);
    }

    private static Dictionary<string, byte> BuildNameToIndex()
    {
        var map = new Dictionary<string, byte>(
            StructureCell.Archetypes.Length + ExtraLandmarkKinds.Length,
            StringComparer.OrdinalIgnoreCase);
        for (int i = 0; i < StructureCell.Archetypes.Length; i++)
        {
            map[StructureCell.Archetypes[i]] = (byte)i;
        }

        for (int i = 0; i < ExtraLandmarkKinds.Length; i++)
        {
            map[ExtraLandmarkKinds[i]] = (byte)(StructureCell.Archetypes.Length + i);
        }

        return map;
    }

    /// <summary>O(1), allocation-free hardness lookup by cell archetype or landmark kind index.</summary>
    public BuildingArchetypeHardness GetHardness(byte archetypeIndex) =>
        archetypeIndex < _byArchetypeIndex.Length
            ? _byArchetypeIndex[archetypeIndex]
            : DefaultHardness;

    /// <summary>Hardness lookup by archetype name or landmark kind, falling back to <see cref="DefaultHardness"/>.</summary>
    public BuildingArchetypeHardness GetHardness(string archetypeOrLandmarkKind) =>
        !string.IsNullOrEmpty(archetypeOrLandmarkKind)
        && _byName.TryGetValue(archetypeOrLandmarkKind, out BuildingArchetypeHardness hardness)
            ? hardness
            : DefaultHardness;

    public bool TryGetHardness(string archetypeOrLandmarkKind, out BuildingArchetypeHardness hardness)
    {
        if (string.IsNullOrEmpty(archetypeOrLandmarkKind))
        {
            hardness = DefaultHardness;
            return false;
        }

        return _byName.TryGetValue(archetypeOrLandmarkKind, out hardness);
    }

    /// <summary>
    /// Deterministic damage stage from integer HP using exact integer multiplication
    /// (zero floating-point rounding drift).
    /// </summary>
    public DamageStage StageForHp(ushort hp, ushort maxHp)
    {
        if (maxHp == 0 || hp == 0)
        {
            return DamageStage.Rubble;
        }

        if (hp >= maxHp)
        {
            return DamageStage.Intact;
        }

        long hp100 = (long)hp * 100L;
        if (hp100 <= (long)maxHp * RubbleThresholdPercent)
        {
            return DamageStage.Rubble;
        }

        if (hp100 <= (long)maxHp * GuttedThresholdPercent)
        {
            return DamageStage.Gutted;
        }

        if (hp100 <= (long)maxHp * LightThresholdPercent)
        {
            return DamageStage.Light;
        }

        return DamageStage.Intact;
    }

    /// <summary>Built-in default tuning matching <c>game/assets/structures/destruction.json</c> for tests.</summary>
    public static DestructionConfig CreateDefault()
    {
        var map = new Dictionary<string, BuildingArchetypeHardness>(StringComparer.OrdinalIgnoreCase)
        {
            ["shed"] = new(300, 0.55, 1.8),
            ["barn"] = new(300, 0.55, 1.8),
            ["hangar"] = new(300, 0.45, 2.0),
            ["windmill"] = new(300, 0.50, 1.8),

            ["house"] = new(600, 0.40, 2.0),
            ["farmhouse"] = new(600, 0.40, 2.0),

            ["townhouse"] = new(1000, 0.30, 2.2),
            ["apartment"] = new(1000, 0.30, 2.2),
            ["station"] = new(1000, 0.25, 2.2),

            ["industrial"] = new(1800, 0.25, 2.5),
            ["works"] = new(1800, 0.25, 2.5),
            ["chimney"] = new(1800, 0.05, 2.2),
            ["water_tower"] = new(1800, 0.05, 2.2),

            ["church"] = new(2400, 0.20, 2.5),
            ["chapel"] = new(2400, 0.20, 2.3),
            ["church_tower"] = new(2400, 0.10, 2.5),
            ["manor"] = new(2400, 0.25, 2.4),
            ["chateau"] = new(2400, 0.25, 2.5),
            ["lighthouse"] = new(2400, 0.05, 2.4),
            ["belfry"] = new(2400, 0.15, 2.5),
            ["tower"] = new(2400, 0.10, 2.5),

            ["cathedral"] = new(4500, 0.15, 3.0),
            ["abbey"] = new(4500, 0.15, 3.0),
            ["castle"] = new(4500, 0.10, 3.0),
            ["bridge_arch"] = new(4500, 0.05, 2.5),
            ["bridge_bascule"] = new(4500, 0.05, 2.5),

            ["fort"] = new(15000, 0.05, 3.2),
            ["pen"] = new(25000, 0.05, 3.5),
            ["dam"] = new(30000, 0.0, 3.5),
        };

        return new DestructionConfig(
            DefaultLightThresholdPercent,
            DefaultGuttedThresholdPercent,
            DefaultRubbleThresholdPercent,
            DefaultActiveFireSeconds,
            DefaultSmoulderingSeconds,
            new BuildingArchetypeHardness(1000, 0.30, DefaultRubbleHeightM),
            map);
    }
}

/// <summary>
/// Loads <c>game/assets/structures/destruction.json</c> into a validated
/// <see cref="DestructionConfig"/>. Engine-free: the Godot layer reads the file text and
/// passes it to <see cref="Parse"/>, matching <see cref="Combat.StoreLoader"/>.
/// </summary>
public static class DestructionConfigLoader
{
    public const string DefaultFileName = "destruction.json";

    public static DestructionConfig LoadFromDirectory(string directory) =>
        LoadFromFile(Path.Combine(directory, DefaultFileName));

    public static DestructionConfig LoadFromFile(string path) =>
        Parse(File.ReadAllText(path));

    public static DestructionConfig Parse(string json)
    {
        if (string.IsNullOrWhiteSpace(json))
        {
            throw new InvalidDataException("Destruction config JSON is empty.");
        }

        DestructionConfigDto? dto;
        try
        {
            dto = JsonSerializer.Deserialize(json, DestructionJsonContext.Default.DestructionConfigDto);
        }
        catch (JsonException ex)
        {
            throw new InvalidDataException($"Invalid destruction config JSON: {ex.Message}", ex);
        }

        if (dto is null)
        {
            throw new InvalidDataException("Destruction config JSON deserialized to null.");
        }

        if (dto.Version != DestructionConfig.CurrentVersion)
        {
            throw new InvalidDataException(
                $"Unsupported destruction config version {dto.Version} (expected {DestructionConfig.CurrentVersion}).");
        }

        if (dto.Archetypes is null || dto.Archetypes.Length == 0)
        {
            throw new InvalidDataException("Destruction config must contain a non-empty 'archetypes' array.");
        }

        int lightPct = dto.StageThresholds?.LightPercent ?? DestructionConfig.DefaultLightThresholdPercent;
        int guttedPct = dto.StageThresholds?.GuttedPercent ?? DestructionConfig.DefaultGuttedThresholdPercent;
        int rubblePct = dto.StageThresholds?.RubblePercent ?? DestructionConfig.DefaultRubbleThresholdPercent;

        int activeSec = dto.Fire?.ActiveFireSeconds ?? DestructionConfig.DefaultActiveFireSeconds;
        int smoulderSec = dto.Fire?.SmoulderingSeconds ?? DestructionConfig.DefaultSmoulderingSeconds;

        BuildingArchetypeHardness defaultHardness = dto.Default is not null
            ? ToHardness(dto.Default, "default")
            : new BuildingArchetypeHardness(1000, 0.30, DestructionConfig.DefaultRubbleHeightM);

        var map = new Dictionary<string, BuildingArchetypeHardness>(
            dto.Archetypes.Length, StringComparer.OrdinalIgnoreCase);

        for (int i = 0; i < dto.Archetypes.Length; i++)
        {
            ArchetypeHardnessDto row = dto.Archetypes[i];
            if (string.IsNullOrWhiteSpace(row.Id))
            {
                throw new InvalidDataException($"archetypes[{i}] is missing 'id'.");
            }

            string id = row.Id.Trim();
            if (map.ContainsKey(id))
            {
                throw new InvalidDataException($"Duplicate destruction archetype id '{id}'.");
            }

            map[id] = ToHardness(row, id);
        }

        return new DestructionConfig(
            lightPct,
            guttedPct,
            rubblePct,
            activeSec,
            smoulderSec,
            defaultHardness,
            map,
            ToSegmented(dto.BridgesAndDams));
    }

    private static SegmentedDestructionConfig ToSegmented(BridgesAndDamsDto? s) => s is null
        ? SegmentedDestructionConfig.Default
        : new SegmentedDestructionConfig
        {
            BridgeLightHp = s.BridgeLightHp,
            BridgeSteelHp = s.BridgeSteelHp,
            BridgeMasonryHp = s.BridgeMasonryHp,
            BridgePierHp = s.BridgePierHp,
            DamGravityBayHp = s.DamGravityBayHp,
            DamArchBayHp = s.DamArchBayHp,
            DamEarthBayHp = s.DamEarthBayHp,
            DamagedThresholdPercent = s.DamagedThresholdPercent,
            ArchDamFlankCascadeRatio = s.ArchDamFlankCascadeRatio,
            HydrostaticDepthFactorPerMeter = s.HydrostaticDepthFactorPerMeter,
            HydrostaticMaxBoost = s.HydrostaticMaxBoost,
            MinBlastDamage = s.MinBlastDamage,
            FloodDestroyMinDepthM = s.FloodDestroyMinDepthM,
            FloodDestroyMinSpeedMps = s.FloodDestroyMinSpeedMps,
            FloodDamagePerSecond = s.FloodDamagePerSecond,
            DamBreachErosionDamagePerSecond = double.IsFinite(s.DamBreachErosionDamagePerSecond) && s.DamBreachErosionDamagePerSecond >= 0.0
                ? s.DamBreachErosionDamagePerSecond
                : SegmentedDestructionConfig.Default.DamBreachErosionDamagePerSecond,
        };

    private static BuildingArchetypeHardness ToHardness(ArchetypeHardnessDto row, string id)
    {
        if (row.MaxHp < 1 || row.MaxHp > ushort.MaxValue)
        {
            throw new InvalidDataException(
                $"destruction archetype '{id}': maxHp must be in [1, {ushort.MaxValue}] (got {row.MaxHp}).");
        }

        var hardness = new BuildingArchetypeHardness(
            (ushort)row.MaxHp,
            row.FireChance,
            row.RubbleHeightM);
        hardness.Validate(id);
        return hardness;
    }
}

[JsonUnmappedMemberHandling(JsonUnmappedMemberHandling.Disallow)]
internal sealed class DestructionConfigDto
{
    public int Version { get; init; }
    public string? Notes { get; init; }
    public StageThresholdsDto? StageThresholds { get; init; }
    public FireTimingDto? Fire { get; init; }
    public BridgesAndDamsDto? BridgesAndDams { get; init; }
    public ArchetypeHardnessDto? Default { get; init; }
    public ArchetypeHardnessDto[]? Archetypes { get; init; }
}

[JsonUnmappedMemberHandling(JsonUnmappedMemberHandling.Disallow)]
internal sealed class StageThresholdsDto
{
    public int LightPercent { get; init; } = DestructionConfig.DefaultLightThresholdPercent;
    public int GuttedPercent { get; init; } = DestructionConfig.DefaultGuttedThresholdPercent;
    public int RubblePercent { get; init; } = DestructionConfig.DefaultRubbleThresholdPercent;
}

[JsonUnmappedMemberHandling(JsonUnmappedMemberHandling.Disallow)]
internal sealed class FireTimingDto
{
    public int ActiveFireSeconds { get; init; } = DestructionConfig.DefaultActiveFireSeconds;
    public int SmoulderingSeconds { get; init; } = DestructionConfig.DefaultSmoulderingSeconds;
}

[JsonUnmappedMemberHandling(JsonUnmappedMemberHandling.Disallow)]
internal sealed class ArchetypeHardnessDto
{
    public string? Id { get; init; }
    public int MaxHp { get; init; }
    public double FireChance { get; init; }
    public double RubbleHeightM { get; init; } = DestructionConfig.DefaultRubbleHeightM;
    public string? Notes { get; init; }
}

[JsonUnmappedMemberHandling(JsonUnmappedMemberHandling.Disallow)]
internal sealed class BridgesAndDamsDto
{
    public int BridgeLightHp { get; init; } = 600;
    public int BridgeSteelHp { get; init; } = 1800;
    public int BridgeMasonryHp { get; init; } = 2600;
    public int BridgePierHp { get; init; } = 1600;
    public int DamGravityBayHp { get; init; } = 7500;
    public int DamArchBayHp { get; init; } = 5000;
    public int DamEarthBayHp { get; init; } = 11000;
    public double DamagedThresholdPercent { get; init; } = 65.0;
    public double ArchDamFlankCascadeRatio { get; init; } = 0.40;
    public double HydrostaticDepthFactorPerMeter { get; init; } = 0.033;
    public double HydrostaticMaxBoost { get; init; } = 1.825;
    public double MinBlastDamage { get; init; } = 50.0;
    public double FloodDestroyMinDepthM { get; init; } = 2.0;
    public double FloodDestroyMinSpeedMps { get; init; } = 4.0;
    public double FloodDamagePerSecond { get; init; } = 850.0;
    public double DamBreachErosionDamagePerSecond { get; init; } = 850.0;
}

[JsonSourceGenerationOptions(PropertyNameCaseInsensitive = true)]
[JsonSerializable(typeof(DestructionConfigDto))]
internal partial class DestructionJsonContext : JsonSerializerContext
{
}
