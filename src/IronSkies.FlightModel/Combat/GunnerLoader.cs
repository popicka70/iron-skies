using System.Text.Json;
using System.Text.Json.Serialization;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Combat;

/// <summary>
/// Loads the per-aircraft gun mounts (<c>game/assets/aircraft/&lt;id&gt;/gunners.json</c>)
/// into <see cref="GunMountDefinition"/> values (spec 0011 S2 goal 1). Engine-free, like
/// <see cref="LoadoutLoader"/> and <see cref="Aircraft.AircraftLoader"/>. A missing file
/// means the aircraft has no defensive gunners (the caller passes an empty array), so the
/// pre-S2 behaviour is byte-identical.
/// </summary>
public static class GunnerLoader
{
    /// <summary>Loads from a real aircraft directory (tools, tests, dedicated server).</summary>
    public static GunMountDefinition[] LoadFromDirectory(string directory)
    {
        string jsonPath = Path.Combine(directory, "gunners.json");
        if (!File.Exists(jsonPath))
        {
            return Array.Empty<GunMountDefinition>();
        }

        return Parse(File.ReadAllText(jsonPath));
    }

    /// <summary>Parses gunner text (a <c>{ "mounts": [ … ] }</c> object or a bare array).</summary>
    public static GunMountDefinition[] Parse(string json)
    {
        GunnerCatalogueDto? catalogue =
            JsonSerializer.Deserialize(json, GunnerJsonContext.Default.GunnerCatalogueDto);
        MountDto[]? rows = catalogue?.Mounts;
        if (rows is null)
        {
            rows = JsonSerializer.Deserialize(json, GunnerJsonContext.Default.MountDtoArray);
        }

        if (rows is null)
        {
            throw new InvalidDataException("Gun mount catalogue is empty.");
        }

        var mounts = new GunMountDefinition[rows.Length];
        var seen = new HashSet<string>(StringComparer.Ordinal);
        for (int i = 0; i < rows.Length; i++)
        {
            MountDto row = rows[i];
            string name = string.IsNullOrWhiteSpace(row.Name)
                ? throw new InvalidDataException($"mounts[{i}] is missing 'name'")
                : row.Name;
            if (!seen.Add(name))
            {
                throw new InvalidDataException($"Duplicate mount name '{name}'.");
            }

            if (row.Pivot is not { Length: 3 } pivot)
            {
                throw new InvalidDataException($"mount '{name}' pivot must be [x, y, z].");
            }

            if (row.Crew is not { Length: 3 } crew)
            {
                throw new InvalidDataException($"mount '{name}' crew must be [x, y, z].");
            }

            WeaponDefinition gun = ParseGun(name, row.Gun);
            GunFeedKind feedKind = ParseFeedKind(name, row.FeedKind);
            int magCap = row.MagazineCapacity ?? 0;
            int reserveMags = row.ReserveMagazines
                ?? (feedKind == GunFeedKind.Drum && magCap > 0 && gun.Ammo > magCap
                    ? (gun.Ammo - magCap) / magCap
                    : 0);
            GunSightKind sightKind = string.IsNullOrWhiteSpace(row.SightKind)
                ? (row.ComputingSight ? GunSightKind.ComputingGyro : GunSightKind.RingAndBead)
                : ParseSightKind(name, row.SightKind);
            PlanformNormPos? planformPos = ParsePlanformNormPos(name, row.PlanformNormPos);

            GunMountDefinition mount = new()
            {
                Name = name,
                PivotBody = new Vec3(pivot[0], pivot[1], pivot[2]),
                Gun = gun,
                GunCount = row.Count <= 0 ? 1 : row.Count,
                BarrelLengthM = row.BarrelLengthM,
                BarrelLateralOffsetsM = row.BarrelLateralOffsetsM is { Length: > 0 } ? row.BarrelLateralOffsetsM : null,
                RetractNode = string.IsNullOrWhiteSpace(row.RetractNode) ? null : row.RetractNode.Trim(),
                MuzzleArchetype = string.IsNullOrWhiteSpace(row.MuzzleArchetype) ? null : row.MuzzleArchetype.Trim(),
                AzimuthMinDeg = row.Azimuth is { Length: 2 } azMin ? azMin[0] : -180.0,
                AzimuthMaxDeg = row.Azimuth is { Length: 2 } azMax ? azMax[1] : 180.0,
                ElevationMinDeg = row.Elevation is { Length: 2 } elMin ? elMin[0] : -89.0,
                ElevationMaxDeg = row.Elevation is { Length: 2 } elMax ? elMax[1] : 89.0,
                TraverseRateDegPerSec = row.Traverse <= 0.0 ? 60.0 : row.Traverse,
                ElevationRateDegPerSec = row.ElevationRate <= 0.0 ? 60.0 : row.ElevationRate,
                Powered = row.Powered,
                ComputingSight = row.ComputingSight,
                CrewStationBody = new Vec3(crew[0], crew[1], crew[2]),
                Occlusion = ParseOcclusion(name, row.Occlusion),
                CrewMemberId = string.IsNullOrWhiteSpace(row.CrewMemberId) ? null : row.CrewMemberId.Trim(),
                FeedKind = feedKind,
                MagazineCapacity = magCap,
                ReserveMagazines = reserveMags,
                ReloadDurationSec = row.ReloadDurationSec ?? 4.0,
                SightKind = sightKind,
                TurretKit = string.IsNullOrWhiteSpace(row.TurretKit) ? null : row.TurretKit.Trim(),
                IsOpenSlipstream = row.IsOpenSlipstream,
                StartAzimuthDeg = row.StartAzimuthDeg,
                StartElevationDeg = row.StartElevationDeg,
                ProfileCamMinElDeg = row.ProfileCamMinElDeg is { Length: > 0 } ? row.ProfileCamMinElDeg : null,
                PlanformNormPos = planformPos,
                SlewAccelDegPerSec2 = row.SlewAccelDegPerSec2,
                Source = row.Source ?? "",
            };
            mount.Validate("gunners", i);
            mounts[i] = mount;
        }

        return mounts;
    }

    private static WeaponDefinition ParseGun(string mount, GunDto? gun)
    {
        if (gun is null)
        {
            throw new InvalidDataException($"mount '{mount}' has no gun.");
        }

        if (string.IsNullOrWhiteSpace(gun.Name))
        {
            throw new InvalidDataException($"mount '{mount}' gun is missing 'name'.");
        }

        return new WeaponDefinition
        {
            Name = gun.Name,
            MuzzleVelocityMs = gun.MuzzleVelocity <= 0.0 ? 860.0 : gun.MuzzleVelocity,
            RoundsPerMinute = gun.Rpm <= 0.0 ? 600.0 : gun.Rpm,
            Ammo = gun.Ammo,
            Damage = gun.Damage,
            DispersionRad = gun.Dispersion <= 0.0 ? 0.003 : gun.Dispersion,
            ProjectileMassKg = gun.ProjectileMass,
            BeltId = string.IsNullOrWhiteSpace(gun.BeltId) ? null : gun.BeltId,
        };
    }

    private static OcclusionCone[] ParseOcclusion(string mount, OcclusionDto[]? cones)
    {
        if (cones is null || cones.Length == 0)
        {
            return Array.Empty<OcclusionCone>();
        }

        var result = new OcclusionCone[cones.Length];
        for (int i = 0; i < cones.Length; i++)
        {
            OcclusionDto cone = cones[i];
            if (cone.Direction is not { Length: 3 } direction)
            {
                throw new InvalidDataException(
                    $"mount '{mount}' occlusion {i} direction must be [x, y, z].");
            }

            result[i] = new OcclusionCone(
                new Vec3(direction[0], direction[1], direction[2]),
                cone.HalfAngle <= 0.0 ? 30.0 : cone.HalfAngle);
        }

        return result;
    }

    private static string NormalizeToken(string raw) =>
        raw.Trim().ToLowerInvariant().Replace("-", "").Replace("_", "").Replace(" ", "");

    private static GunFeedKind ParseFeedKind(string mount, string? raw)
    {
        if (string.IsNullOrWhiteSpace(raw))
        {
            return GunFeedKind.Belt;
        }

        return NormalizeToken(raw) switch
        {
            "belt" => GunFeedKind.Belt,
            "drum" or "pan" or "magazine" => GunFeedKind.Drum,
            _ => throw new InvalidDataException($"mount '{mount}' has unknown feedKind '{raw}'."),
        };
    }

    private static GunSightKind ParseSightKind(string mount, string raw) =>
        NormalizeToken(raw) switch
        {
            "ringandbead" or "ringbead" or "kreiskorn" or "v41" or "ve42" => GunSightKind.RingAndBead,
            "spidersight" or "spider" => GunSightKind.SpiderSight,
            "weathervanering" or "weathervane" => GunSightKind.WeathervaneRing,
            "ironpost" or "iron" => GunSightKind.IronPost,
            "reflectorfixed" or "reflector" or "n6a" or "n8" or "revi" or "mk2" or "mk3" => GunSightKind.ReflectorFixed,
            "computinggyro" or "gyro" or "computing" or "sperryk3" or "sperryk4" or "k3" or "k4" => GunSightKind.ComputingGyro,
            _ => throw new InvalidDataException($"mount '{mount}' has unknown sightKind '{raw}'."),
        };

    private static PlanformNormPos? ParsePlanformNormPos(string mount, double[]? values)
    {
        if (values is null)
        {
            return null;
        }

        if (values.Length != 2)
        {
            throw new InvalidDataException($"mount '{mount}' planformNormPos must be [x, y].");
        }

        return new PlanformNormPos(values[0], values[1]);
    }
}

internal sealed class GunnerCatalogueDto
{
    public MountDto[]? Mounts { get; init; }
}

internal sealed class MountDto
{
    public string? Name { get; init; }
    public double[]? Pivot { get; init; }
    public GunDto? Gun { get; init; }
    public int Count { get; init; } = 1;
    public double BarrelLengthM { get; init; }
    public double[]? BarrelLateralOffsetsM { get; init; }
    public string? RetractNode { get; init; }
    public string? MuzzleArchetype { get; init; }
    public double[]? Azimuth { get; init; }
    public double[]? Elevation { get; init; }
    public double Traverse { get; init; }
    public double ElevationRate { get; init; }
    public bool Powered { get; init; }
    public bool ComputingSight { get; init; }
    public double[]? Crew { get; init; }
    public OcclusionDto[]? Occlusion { get; init; }
    public string? CrewMemberId { get; init; }
    public string? FeedKind { get; init; }
    public int? MagazineCapacity { get; init; }
    public int? ReserveMagazines { get; init; }
    public double? ReloadDurationSec { get; init; }
    public string? SightKind { get; init; }
    public string? TurretKit { get; init; }
    public bool IsOpenSlipstream { get; init; }
    public double? StartAzimuthDeg { get; init; }
    public double? StartElevationDeg { get; init; }
    public double[]? ProfileCamMinElDeg { get; init; }
    public double[]? PlanformNormPos { get; init; }
    public double? SlewAccelDegPerSec2 { get; init; }
    public string? Source { get; init; }
}

internal sealed class GunDto
{
    public string? Name { get; init; }
    public double MuzzleVelocity { get; init; }
    public double Rpm { get; init; }
    public int Ammo { get; init; }
    public double Damage { get; init; }
    public double Dispersion { get; init; }
    public double ProjectileMass { get; init; }
    public string? BeltId { get; init; }
}

internal sealed class OcclusionDto
{
    public double[]? Direction { get; init; }
    public double HalfAngle { get; init; }
}

[JsonSourceGenerationOptions(PropertyNameCaseInsensitive = true)]
[JsonSerializable(typeof(GunnerCatalogueDto))]
[JsonSerializable(typeof(MountDto[]))]
internal partial class GunnerJsonContext : JsonSerializerContext
{
}