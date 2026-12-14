using System;
using System.Collections.Generic;
using System.IO;
using System.Text.Json;
using System.Text.Json.Serialization;

namespace IronSkies.FlightModel.World;

public enum DamStructureType : byte
{
    Gravity = 0,
    Arch = 1,
    Earth = 2,
}

/// <summary>
/// Data-authored calibration and hydrological tuning for one named dam landmark (spec 0040).
/// Built-in defaults match <c>game/assets/structures/dams.json</c>.
/// </summary>
public sealed class DamConfig
{
    public string Id { get; init; } = "";
    public string Theatre { get; init; } = "";
    public DamStructureType DamType { get; init; } = DamStructureType.Gravity;
    public double ReservoirWaterLevelM { get; init; }
    public double CrestAltitudeM { get; init; }
    public bool NeedsSyntheticReservoir { get; init; }
    public double UpstreamGapSealM { get; init; } = 60.0;
    public double ReservoirMaxRadiusM { get; init; } = 5000.0;
    public double ReservoirVolumeM3 { get; init; } = 20000000.0;
    public double FloodMaxLengthM { get; init; } = 15000.0;
    public double FloodPeakSpeedMps { get; init; } = 18.0;
    public int BayCount { get; init; } = 6;

    public SegmentedKind ToSegmentedKind() => DamType switch
    {
        DamStructureType.Arch => SegmentedKind.DamArch,
        DamStructureType.Earth => SegmentedKind.DamEarth,
        _ => SegmentedKind.DamGravity,
    };

    public void Validate()
    {
        if (string.IsNullOrWhiteSpace(Id))
        {
            throw new InvalidDataException("dam config entry is missing id.");
        }

        if (!double.IsFinite(ReservoirWaterLevelM) || !double.IsFinite(CrestAltitudeM))
        {
            throw new InvalidDataException($"dam '{Id}' has non-finite elevation.");
        }

        if (BayCount < 1 || BayCount > BridgeGeometry.MaxSections)
        {
            throw new InvalidDataException(
                $"dam '{Id}' bayCount must be in [1, {BridgeGeometry.MaxSections}] (got {BayCount}).");
        }

        if (ReservoirMaxRadiusM < 200.0 || FloodMaxLengthM < 500.0 || FloodPeakSpeedMps <= 0.5)
        {
            throw new InvalidDataException($"dam '{Id}' hydrology bounds are invalid.");
        }
    }
}

/// <summary>
/// Registry and JSON loader for <see cref="DamConfig"/>. Provides allocation-free O(1) lookup by
/// dam landmark string ID and exposes calibrated built-in defaults for engine-free unit tests.
/// </summary>
public static class DamConfigCatalog
{
    public const string DefaultFileName = "dams.json";
    public const int CurrentVersion = 1;

    private static readonly Dictionary<string, DamConfig> s_builtIn = CreateBuiltInMap();
    private static volatile Dictionary<string, DamConfig> s_active = s_builtIn;

    public static IReadOnlyDictionary<string, DamConfig> Active => s_active;

    public static bool TryGet(string? landmarkId, out DamConfig config)
    {
        if (string.IsNullOrWhiteSpace(landmarkId))
        {
            config = null!;
            return false;
        }

        return s_active.TryGetValue(landmarkId, out config!);
    }

    public static void Register(IEnumerable<DamConfig> configs)
    {
        ArgumentNullException.ThrowIfNull(configs);
        var map = new Dictionary<string, DamConfig>(s_builtIn, StringComparer.OrdinalIgnoreCase);
        foreach (DamConfig cfg in configs)
        {
            cfg.Validate();
            map[cfg.Id] = cfg;
        }

        s_active = map;
    }

    public static void ResetToBuiltIn() => s_active = s_builtIn;

    public static IReadOnlyList<DamConfig> LoadFromFile(string path) => Parse(File.ReadAllText(path));

    public static IReadOnlyList<DamConfig> Parse(string json)
    {
        if (string.IsNullOrWhiteSpace(json))
        {
            throw new InvalidDataException("Dam config JSON is empty.");
        }

        DamConfigFileDto? dto = JsonSerializer.Deserialize(json, DamConfigJsonContext.Default.DamConfigFileDto);
        if (dto is null)
        {
            throw new InvalidDataException("Dam config JSON deserialized to null.");
        }

        if (dto.Version != CurrentVersion)
        {
            throw new InvalidDataException(
                $"Unsupported dam config version {dto.Version} (expected {CurrentVersion}).");
        }

        if (dto.Dams is null || dto.Dams.Length == 0)
        {
            throw new InvalidDataException("Dam config must contain a non-empty 'dams' array.");
        }

        var list = new List<DamConfig>(dto.Dams.Length);
        foreach (DamConfigEntryDto row in dto.Dams)
        {
            DamStructureType damType = (row.DamType ?? "gravity").Trim().ToLowerInvariant() switch
            {
                "arch" => DamStructureType.Arch,
                "earth" => DamStructureType.Earth,
                "gravity" => DamStructureType.Gravity,
                string other => throw new InvalidDataException($"Unknown damType '{other}' for '{row.Id}'."),
            };

            var cfg = new DamConfig
            {
                Id = (row.Id ?? "").Trim(),
                Theatre = (row.Theatre ?? "").Trim(),
                DamType = damType,
                ReservoirWaterLevelM = row.ReservoirWaterLevelM,
                CrestAltitudeM = row.CrestAltitudeM,
                NeedsSyntheticReservoir = row.NeedsSyntheticReservoir,
                UpstreamGapSealM = row.UpstreamGapSealM,
                ReservoirMaxRadiusM = row.ReservoirMaxRadiusM,
                ReservoirVolumeM3 = row.ReservoirVolumeM3,
                FloodMaxLengthM = row.FloodMaxLengthM,
                FloodPeakSpeedMps = row.FloodPeakSpeedMps,
                BayCount = row.BayCount,
            };
            cfg.Validate();
            list.Add(cfg);
        }

        return list;
    }

    private static Dictionary<string, DamConfig> CreateBuiltInMap()
    {
        DamConfig[] items =
        [
            new DamConfig
            {
                Id = "barrage-de-vezins",
                Theatre = "seine-cotentin-1944",
                DamType = DamStructureType.Arch,
                ReservoirWaterLevelM = 58.5,
                CrestAltitudeM = 61.0,
                NeedsSyntheticReservoir = true,
                UpstreamGapSealM = 40.0,
                ReservoirMaxRadiusM = 4200.0,
                ReservoirVolumeM3 = 12000000.0,
                FloodMaxLengthM = 14000.0,
                FloodPeakSpeedMps = 18.0,
                BayCount = 6,
            },
            new DamConfig
            {
                Id = "barrage-de-la-roche-qui-boit",
                Theatre = "seine-cotentin-1944",
                DamType = DamStructureType.Arch,
                ReservoirWaterLevelM = 27.8,
                CrestAltitudeM = 29.2,
                NeedsSyntheticReservoir = true,
                UpstreamGapSealM = 35.0,
                ReservoirMaxRadiusM = 2800.0,
                ReservoirVolumeM3 = 4000000.0,
                FloodMaxLengthM = 9000.0,
                FloodPeakSpeedMps = 14.0,
                BayCount = 5,
            },
            new DamConfig
            {
                Id = "mohne-dam",
                Theatre = "rhine-ruhr-1944",
                DamType = DamStructureType.Gravity,
                ReservoirWaterLevelM = 214.1,
                CrestAltitudeM = 217.5,
                NeedsSyntheticReservoir = false,
                UpstreamGapSealM = 65.0,
                ReservoirMaxRadiusM = 9000.0,
                ReservoirVolumeM3 = 134000000.0,
                FloodMaxLengthM = 30000.0,
                FloodPeakSpeedMps = 24.0,
                BayCount = 8,
            },
            new DamConfig
            {
                Id = "eder-dam",
                Theatre = "rhine-ruhr-1944",
                DamType = DamStructureType.Arch,
                ReservoirWaterLevelM = 243.1,
                CrestAltitudeM = 246.5,
                NeedsSyntheticReservoir = false,
                UpstreamGapSealM = 80.0,
                ReservoirMaxRadiusM = 10000.0,
                ReservoirVolumeM3 = 202000000.0,
                FloodMaxLengthM = 32000.0,
                FloodPeakSpeedMps = 25.0,
                BayCount = 8,
            },
            new DamConfig
            {
                Id = "sorpe-dam",
                Theatre = "rhine-ruhr-1944",
                DamType = DamStructureType.Earth,
                ReservoirWaterLevelM = 284.1,
                CrestAltitudeM = 287.5,
                NeedsSyntheticReservoir = false,
                UpstreamGapSealM = 110.0,
                ReservoirMaxRadiusM = 7000.0,
                ReservoirVolumeM3 = 70000000.0,
                FloodMaxLengthM = 24000.0,
                FloodPeakSpeedMps = 20.0,
                BayCount = 8,
            },
            new DamConfig
            {
                Id = "ennepe-dam",
                Theatre = "rhine-ruhr-1944",
                DamType = DamStructureType.Gravity,
                ReservoirWaterLevelM = 313.1,
                CrestAltitudeM = 316.5,
                NeedsSyntheticReservoir = false,
                UpstreamGapSealM = 170.0,
                ReservoirMaxRadiusM = 4500.0,
                ReservoirVolumeM3 = 12600000.0,
                FloodMaxLengthM = 16000.0,
                FloodPeakSpeedMps = 17.0,
                BayCount = 6,
            },
            new DamConfig
            {
                Id = "lister-dam",
                Theatre = "rhine-ruhr-1944",
                DamType = DamStructureType.Gravity,
                ReservoirWaterLevelM = 306.1,
                CrestAltitudeM = 314.0,
                NeedsSyntheticReservoir = false,
                UpstreamGapSealM = 50.0,
                ReservoirMaxRadiusM = 4500.0,
                ReservoirVolumeM3 = 22000000.0,
                FloodMaxLengthM = 16000.0,
                FloodPeakSpeedMps = 16.0,
                BayCount = 6,
            },
        ];

        var map = new Dictionary<string, DamConfig>(items.Length, StringComparer.OrdinalIgnoreCase);
        foreach (DamConfig cfg in items)
        {
            map[cfg.Id] = cfg;
        }
        return map;
    }
}

[JsonUnmappedMemberHandling(JsonUnmappedMemberHandling.Disallow)]
internal sealed class DamConfigFileDto
{
    public int Version { get; init; }
    public string? Notes { get; init; }
    public DamConfigEntryDto[]? Dams { get; init; }
}

[JsonUnmappedMemberHandling(JsonUnmappedMemberHandling.Disallow)]
internal sealed class DamConfigEntryDto
{
    public string? Id { get; init; }
    public string? Theatre { get; init; }
    public string? DamType { get; init; }
    public double ReservoirWaterLevelM { get; init; }
    public double CrestAltitudeM { get; init; }
    public bool NeedsSyntheticReservoir { get; init; }
    public double UpstreamGapSealM { get; init; } = 60.0;
    public double ReservoirMaxRadiusM { get; init; } = 5000.0;
    public double ReservoirVolumeM3 { get; init; } = 20000000.0;
    public double FloodMaxLengthM { get; init; } = 15000.0;
    public double FloodPeakSpeedMps { get; init; } = 18.0;
    public int BayCount { get; init; } = 6;
    public string? Notes { get; init; }
}

[JsonSourceGenerationOptions(PropertyNameCaseInsensitive = true)]
[JsonSerializable(typeof(DamConfigFileDto))]
internal partial class DamConfigJsonContext : JsonSerializerContext
{
}
