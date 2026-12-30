using System;
using System.Collections.Generic;
using System.IO;
using System.Text.Json;
using System.Text.Json.Serialization;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Combat;

/// <summary>Functional class of an integrated air-defence unit (Spec 0065 / ADR-0035).</summary>
public enum AaaEquipmentCategory : byte
{
    EarlyWarningRadar = 0,
    FireControlRadar = 1,
    OpticalDirector = 2,
    Searchlight = 3,
    HeavyGun = 4,
    LightGun = 5,
    BarrageBalloon = 6,
}

/// <summary>Light/medium AAA optical/director sight technology tier (Spec 0163 / ADR-0069 Pillar 3).</summary>
public enum AaaLightSightTier : byte
{
    RingSight = 0,
    CourseSpeedSight = 1,
    GyroSight = 2,
    LightDirector = 3,
}

/// <summary>Combat faction controlling an AAA site or unit.</summary>
public enum AaaFaction : byte
{
    Neutral = 0,
    Allied = 1,
    Axis = 2,
}

/// <summary>Immutable definition of one radar, director, projector, gun, or barrage balloon.</summary>
public sealed class AaaEquipmentSpec
{
    public required string Id { get; init; }
    public required string DisplayName { get; init; }
    public AaaEquipmentCategory Category { get; init; }
    public AaaFaction Faction { get; init; }
    public MissionDate ActiveFrom { get; init; } = MissionDate.MinWW2;
    public MissionDate ActiveTo { get; init; } = MissionDate.MaxWW2;
    public double MaxHp { get; init; }
    public double ArmorMmRha { get; init; }
    public double RevetmentShielding { get; init; }
    public double HitboxHalfX { get; init; }
    public double HitboxHalfY { get; init; }
    public double HitboxHalfZ { get; init; }
    public double SuppressionSeconds { get; init; }
    public double SuppressionThreshold { get; init; }
    public double DetectRangeM { get; init; }
    public double EngagementMinRangeM { get; init; }
    public double EngagementMaxRangeM { get; init; }
    public double EngagementMinAltM { get; init; }
    public double EngagementMaxAltM { get; init; }
    public double MuzzleVelocityMs { get; init; }
    public double DragPerMeter { get; init; }
    public double FireRateRpm { get; init; }
    public double BurstRadiusLethalM { get; init; }
    public double BurstRadiusLightM { get; init; }
    public double DirectDamage { get; init; }
    public bool AllWeather { get; init; }
    public bool TracksOptical { get; init; }
    public bool IsIlluminator { get; init; }
    public bool MountsOnMobile { get; init; }
    public bool HasReadyAmmo { get; init; }

    // Spec 0161 / ADR-0069 Pillar 1: calibrated 3-DOF atmospheric ballistic & fuze fields.
    public double CaliberMm { get; init; }
    public double ShellMassKg { get; init; }
    public double ExplosiveMassKg { get; init; }
    public double G1FormFactor { get; init; }
    public AaaFuzeKind FuzeKind { get; init; }
    public double MinFuzeSec { get; init; }
    public double MaxFuzeSec { get; init; }
    public double FuzeScatterSec { get; init; }
    public double SelfDestructSec { get; init; }
    public double TracerBurnSec { get; init; }
    public MissionDate VtAvailableFrom { get; init; } = MissionDate.MaxWW2;
    public AaaVtZoneFlags VtAllowedZones { get; init; }

    // Spec 0162 / ADR-0069 Pillar 2: heavy/light turret kinematics, directors, and sensor limits.
    public double MaxTraverseDegSec { get; init; }
    public double MaxElevationDegSec { get; init; }
    public double MinElevationDeg { get; init; }
    public double MaxElevationDeg { get; init; }
    public double ZenithDeadConeDeg { get; init; }
    public double DeadTimeSec { get; init; }
    public double GunDispersionMil { get; init; }
    public double DirectorSmoothSec { get; init; }
    public double AcquisitionSec { get; init; }
    public double RadarMinElevDeg { get; init; }
    public double RadarMinAglM { get; init; }
    public double RadarRangeSigmaM { get; init; }
    public double RadarAngleSigmaDeg { get; init; }
    public double StereoBaseM { get; init; }
    public double StereoMagnification { get; init; }

    // Spec 0163 / ADR-0069 Pillar 3: light/medium human gunner sight, burst, magazine & heat specs.
    public AaaLightSightTier SightTier { get; init; }
    public int BarrelCount { get; init; }
    public int MagazineCapacity { get; init; }
    public double ReloadSec { get; init; }
    public double BurstMinSec { get; init; }
    public double BurstMaxSec { get; init; }
    public int MaxHeatRounds { get; init; }
    public double CooldownSec { get; init; }
    public double CoarseTraverseDegSec { get; init; }
    public double FineTraverseDegSec { get; init; }
    public double HumanLagSec { get; init; }
    public double RangeErrorFrac { get; init; }
    public int TracerInterval { get; init; }

    public bool IsActiveOn(MissionDate date) => date >= ActiveFrom && date <= ActiveTo;
}

/// <summary>Relative unit placement inside a curated historical AAA site.</summary>
public sealed class AaaSiteUnitPlacement
{
    public required string EquipmentId { get; init; }
    public double OffsetEastM { get; init; }
    public double OffsetNorthM { get; init; }
    public double HeadingDeg { get; init; }
    public bool Revetment { get; init; }
}

/// <summary>Curated historical AAA battery / radar belt definition.</summary>
public sealed class AaaSiteSpec
{
    public ushort Id { get; init; }
    public required string Slug { get; init; }
    public required string Name { get; init; }
    public required string Theatre { get; init; }
    public AaaFaction Faction { get; init; }
    public double Latitude { get; init; }
    public double Longitude { get; init; }
    public double? ExactLocalEast { get; init; }
    public double? ExactLocalNorth { get; init; }
    public MissionDate ActiveFrom { get; init; } = MissionDate.MinWW2;
    public MissionDate ActiveTo { get; init; } = MissionDate.MaxWW2;
    public required string SectorId { get; init; }
    public uint PairedFacilityId { get; init; }
    public AaaSiteZoneKind ZoneKind { get; init; } = AaaSiteZoneKind.Land;
    public required AaaSiteUnitPlacement[] Units { get; init; }

    public bool IsActiveOn(MissionDate date) => date >= ActiveFrom && date <= ActiveTo;
}

/// <summary>
/// Engine-free source-generated loader and lookup table for WW2 AAA equipment and curated sites.
/// Strictly uses <see cref="double"/> and zero reflection.
/// </summary>
public sealed class AaaCatalog
{
    private readonly AaaEquipmentSpec[] _equipment;
    private readonly AaaSiteSpec[] _sites;
    private readonly Dictionary<string, AaaEquipmentSpec> _equipmentById;
    private readonly Dictionary<string, AaaBallisticsTable?> _ballisticsById;

    public AaaCatalog(AaaEquipmentSpec[] equipment, AaaSiteSpec[] sites)
    {
        ArgumentNullException.ThrowIfNull(equipment);
        ArgumentNullException.ThrowIfNull(sites);
        _equipment = equipment;
        _sites = sites;
        _equipmentById = new Dictionary<string, AaaEquipmentSpec>(equipment.Length, StringComparer.Ordinal);
        _ballisticsById = new Dictionary<string, AaaBallisticsTable?>(equipment.Length, StringComparer.Ordinal);
        for (int i = 0; i < equipment.Length; i++)
        {
            _equipmentById[equipment[i].Id] = equipment[i];
        }
    }

    public ReadOnlySpan<AaaEquipmentSpec> Equipment => _equipment;
    public ReadOnlySpan<AaaSiteSpec> Sites => _sites;

    public bool TryGetEquipment(string id, out AaaEquipmentSpec? spec) =>
        _equipmentById.TryGetValue(id, out spec);

    /// <summary>
    /// Returns (and lazily caches once per catalog instance) the precomputed 3-DOF atmospheric
    /// firing table for <paramref name="equipmentId"/>, or null for non-gun sensors.
    /// </summary>
    public AaaBallisticsTable? GetBallisticsTable(string equipmentId)
    {
        if (_ballisticsById.TryGetValue(equipmentId, out AaaBallisticsTable? cached))
        {
            return cached;
        }

        if (!_equipmentById.TryGetValue(equipmentId, out AaaEquipmentSpec? spec))
        {
            return null;
        }

        AaaBallisticsTable? built = AaaBallisticsTable.BuildFor(spec);
        _ballisticsById[equipmentId] = built;
        return built;
    }

    /// <summary>
    /// Precomputes and caches firing tables for every gun in the catalog during scene load so
    /// mobile SPAA/train/naval mounts never build ballistics tables lazily mid-flight.
    /// </summary>
    public void PrewarmAllBallisticsTables()
    {
        for (int i = 0; i < _equipment.Length; i++)
        {
            AaaEquipmentSpec spec = _equipment[i];
            if (spec.Category is AaaEquipmentCategory.HeavyGun or AaaEquipmentCategory.LightGun)
            {
                _ = GetBallisticsTable(spec.Id);
            }
        }
    }

    /// <summary>Populates <paramref name="destination"/> with all sites active on <paramref name="date"/>.</summary>
    public int GetActiveSites(MissionDate date, List<AaaSiteSpec> destination)
    {
        ArgumentNullException.ThrowIfNull(destination);
        destination.Clear();
        for (int i = 0; i < _sites.Length; i++)
        {
            if (_sites[i].IsActiveOn(date))
            {
                destination.Add(_sites[i]);
            }
        }

        return destination.Count;
    }

    public static AaaCatalog LoadFromDirectory(string combatAssetDirectory)
    {
        string equipJson = File.ReadAllText(Path.Combine(combatAssetDirectory, "aaa_catalog.json"));
        string sitesJson = File.ReadAllText(Path.Combine(combatAssetDirectory, "aaa_sites.json"));
        AaaEquipmentSpec[] equipment = ParseEquipment(equipJson);
        AaaSiteSpec[] sites = ParseSites(sitesJson, equipment);
        return new AaaCatalog(equipment, sites);
    }

    public static AaaEquipmentSpec[] ParseEquipment(string json)
    {
        AaaEquipmentCatalogDto? dto =
            JsonSerializer.Deserialize(json, AaaJsonContext.Default.AaaEquipmentCatalogDto);
        if (dto?.Equipment is null || dto.Equipment.Length == 0)
        {
            throw new InvalidDataException("AAA equipment catalog is empty.");
        }

        var result = new AaaEquipmentSpec[dto.Equipment.Length];
        var seen = new HashSet<string>(StringComparer.Ordinal);
        for (int i = 0; i < dto.Equipment.Length; i++)
        {
            AaaEquipmentDto row = dto.Equipment[i];
            if (string.IsNullOrWhiteSpace(row.Id))
            {
                throw new InvalidDataException($"equipment[{i}] is missing 'id'.");
            }
            if (!seen.Add(row.Id))
            {
                throw new InvalidDataException($"Duplicate AAA equipment id '{row.Id}'.");
            }
            if (row.MaxHp <= 0.0 || !double.IsFinite(row.MaxHp))
            {
                throw new InvalidDataException($"equipment '{row.Id}': maxHp must be finite and > 0.");
            }

            double hx = row.HitboxHalfExtentsM is { Length: >= 1 } ? row.HitboxHalfExtentsM[0] : 2.0;
            double hy = row.HitboxHalfExtentsM is { Length: >= 2 } ? row.HitboxHalfExtentsM[1] : hx;
            double hz = row.HitboxHalfExtentsM is { Length: >= 3 } ? row.HitboxHalfExtentsM[2] : 1.8;

            AaaEquipmentCategory category = ParseCategory(row.Category, row.Id);
            bool isHeavy = category == AaaEquipmentCategory.HeavyGun;
            bool isLight = category == AaaEquipmentCategory.LightGun;
            bool isFcRadar = category == AaaEquipmentCategory.FireControlRadar;
            bool isEwRadar = category == AaaEquipmentCategory.EarlyWarningRadar;
            bool isOptDir = category == AaaEquipmentCategory.OpticalDirector;
            bool isLamp = category == AaaEquipmentCategory.Searchlight;
            double defaultCaliber = isHeavy ? 88.0 : (isLight ? 20.0 : 0.0);
            double defaultMass = isHeavy ? 9.24 : (isLight ? 0.12 : 0.0);
            double defaultExplosive = isHeavy ? 0.87 : (isLight ? 0.006 : 0.0);
            double defaultForm = isHeavy ? 0.86 : (isLight ? 1.05 : 0.0);
            AaaFuzeKind defaultFuze = isHeavy
                ? AaaFuzeKind.MechanicalTime
                : (isLight ? AaaFuzeKind.ImpactSelfDestruct : AaaFuzeKind.None);
            double defaultMaxTrav = isHeavy ? 12.0 : (isLight ? 42.0 : (isLamp ? 10.0 : 18.0));
            double defaultMaxElevRate = isHeavy ? 8.0 : (isLight ? 28.0 : (isLamp ? 8.0 : 12.0));
            double defaultMinElev = isHeavy ? -3.0 : (isLight ? -10.0 : 0.0);
            double defaultMaxElev = isHeavy ? 85.0 : (isLight ? 88.0 : 85.0);
            double maxElev = row.MaxElevationDeg is not null ? row.MaxElevationDeg.Value : defaultMaxElev;
            double defaultZenith = isHeavy ? System.Math.Max(5.0, 90.0 - maxElev) : 2.0;

            AaaLightSightTier defaultSight = isLight ? AaaLightSightTier.CourseSpeedSight : AaaLightSightTier.RingSight;
            AaaLightSightTier parsedSight = ParseLightSightTier(row.SightTier, defaultSight, row.Id);
            double defaultRangeErr = parsedSight switch
            {
                AaaLightSightTier.LightDirector => 0.08,
                AaaLightSightTier.GyroSight => 0.13,
                AaaLightSightTier.CourseSpeedSight => 0.16,
                _ => 0.28,
            };
            double maxTravResolved = row.MaxTraverseDegSec > 0.0 ? row.MaxTraverseDegSec : defaultMaxTrav;
            double coarseTrav = row.CoarseTraverseDegSec > 0.0 ? row.CoarseTraverseDegSec : maxTravResolved;
            double fineTrav = row.FineTraverseDegSec > 0.0 ? row.FineTraverseDegSec : maxTravResolved;

            result[i] = new AaaEquipmentSpec
            {
                Id = row.Id,
                DisplayName = string.IsNullOrWhiteSpace(row.DisplayName) ? row.Id : row.DisplayName,
                Category = category,
                Faction = ParseFaction(row.Faction, row.Id),
                ActiveFrom = ParseDate(row.ActiveFrom, isUpper: false, MissionDate.MinWW2),
                ActiveTo = ParseDate(row.ActiveTo, isUpper: true, MissionDate.MaxWW2),
                MaxHp = row.MaxHp,
                ArmorMmRha = row.ArmorMmRha < 0.0 ? 0.0 : row.ArmorMmRha,
                RevetmentShielding = Clamp01(row.RevetmentShielding),
                HitboxHalfX = hx > 0.0 ? hx : 1.0,
                HitboxHalfY = hy > 0.0 ? hy : 1.0,
                HitboxHalfZ = hz > 0.0 ? hz : 1.0,
                SuppressionSeconds = row.SuppressionSeconds < 0.0 ? 0.0 : row.SuppressionSeconds,
                SuppressionThreshold = Clamp01(row.SuppressionThreshold),
                DetectRangeM = row.DetectRangeM < 0.0 ? 0.0 : row.DetectRangeM,
                EngagementMinRangeM = row.EngagementMinRangeM < 0.0 ? 0.0 : row.EngagementMinRangeM,
                EngagementMaxRangeM = row.EngagementMaxRangeM < 0.0 ? 0.0 : row.EngagementMaxRangeM,
                EngagementMinAltM = row.EngagementMinAltM < 0.0 ? 0.0 : row.EngagementMinAltM,
                EngagementMaxAltM = row.EngagementMaxAltM < 0.0 ? 0.0 : row.EngagementMaxAltM,
                MuzzleVelocityMs = row.MuzzleVelocityMs < 0.0 ? 0.0 : row.MuzzleVelocityMs,
                DragPerMeter = row.DragPerMeter < 0.0 ? 0.0 : row.DragPerMeter,
                FireRateRpm = row.FireRateRpm < 0.0 ? 0.0 : row.FireRateRpm,
                BurstRadiusLethalM = row.BurstRadiusLethalM < 0.0 ? 0.0 : row.BurstRadiusLethalM,
                BurstRadiusLightM = row.BurstRadiusLightM < 0.0 ? 0.0 : row.BurstRadiusLightM,
                DirectDamage = row.DirectDamage < 0.0 ? 0.0 : row.DirectDamage,
                AllWeather = row.AllWeather,
                TracksOptical = row.TracksOptical,
                IsIlluminator = row.IsIlluminator,
                MountsOnMobile = row.MountsOnMobile,
                HasReadyAmmo = row.HasReadyAmmo,
                CaliberMm = row.CaliberMm > 0.0 ? row.CaliberMm : defaultCaliber,
                ShellMassKg = row.ShellMassKg > 0.0 ? row.ShellMassKg : defaultMass,
                ExplosiveMassKg = row.ExplosiveMassKg is not null
                    ? (row.ExplosiveMassKg.Value < 0.0 ? 0.0 : row.ExplosiveMassKg.Value)
                    : defaultExplosive,
                G1FormFactor = row.G1FormFactor > 0.0 ? row.G1FormFactor : defaultForm,
                FuzeKind = ParseFuzeKind(row.FuzeKind, defaultFuze, row.Id),
                MinFuzeSec = row.MinFuzeSec > 0.0 ? row.MinFuzeSec : (isHeavy ? 1.5 : (isLight ? 0.05 : 0.0)),
                MaxFuzeSec = row.MaxFuzeSec > 0.0 ? row.MaxFuzeSec : (isHeavy ? 30.0 : (isLight ? 6.0 : 0.0)),
                FuzeScatterSec = row.FuzeScatterSec is not null
                    ? (row.FuzeScatterSec.Value < 0.0 ? 0.0 : row.FuzeScatterSec.Value)
                    : (isHeavy ? 0.20 : 0.0),
                SelfDestructSec = row.SelfDestructSec is not null
                    ? (row.SelfDestructSec.Value < 0.0 ? 0.0 : row.SelfDestructSec.Value)
                    : (isLight ? 5.2 : 0.0),
                TracerBurnSec = row.TracerBurnSec is not null
                    ? (row.TracerBurnSec.Value < 0.0 ? 0.0 : row.TracerBurnSec.Value)
                    : (isLight ? 4.5 : 0.0),
                VtAvailableFrom = ParseDate(row.VtAvailableFrom, isUpper: false, MissionDate.MaxWW2),
                VtAllowedZones = ParseVtZones(row.VtAllowedZones, row.Id),
                MaxTraverseDegSec = row.MaxTraverseDegSec > 0.0 ? row.MaxTraverseDegSec : defaultMaxTrav,
                MaxElevationDegSec = row.MaxElevationDegSec > 0.0 ? row.MaxElevationDegSec : defaultMaxElevRate,
                MinElevationDeg = row.MinElevationDeg ?? defaultMinElev,
                MaxElevationDeg = maxElev,
                ZenithDeadConeDeg = row.ZenithDeadConeDeg is not null
                    ? (row.ZenithDeadConeDeg.Value < 0.0 ? 0.0 : row.ZenithDeadConeDeg.Value)
                    : defaultZenith,
                DeadTimeSec = row.DeadTimeSec is not null
                    ? (row.DeadTimeSec.Value < 0.0 ? 0.0 : row.DeadTimeSec.Value)
                    : (isHeavy ? 3.0 : (isLight ? 0.35 : 0.0)),
                GunDispersionMil = row.GunDispersionMil > 0.0 ? row.GunDispersionMil : (isHeavy ? 2.0 : 4.0),
                DirectorSmoothSec = row.DirectorSmoothSec > 0.0
                    ? row.DirectorSmoothSec
                    : (isFcRadar || isOptDir ? 8.0 : 0.0),
                AcquisitionSec = row.AcquisitionSec > 0.0
                    ? row.AcquisitionSec
                    : (isFcRadar || isOptDir ? 7.5 : (isLamp ? 3.5 : 0.0)),
                RadarMinElevDeg = row.RadarMinElevDeg is not null
                    ? (row.RadarMinElevDeg.Value < 0.0 ? 0.0 : row.RadarMinElevDeg.Value)
                    : (isFcRadar ? 6.0 : (isEwRadar ? 2.0 : 0.0)),
                RadarMinAglM = row.RadarMinAglM is not null
                    ? (row.RadarMinAglM.Value < 0.0 ? 0.0 : row.RadarMinAglM.Value)
                    : (isFcRadar ? 350.0 : (isEwRadar ? 200.0 : 0.0)),
                RadarRangeSigmaM = row.RadarRangeSigmaM > 0.0 ? row.RadarRangeSigmaM : (isFcRadar ? 35.0 : 0.0),
                RadarAngleSigmaDeg = row.RadarAngleSigmaDeg > 0.0 ? row.RadarAngleSigmaDeg : (isFcRadar ? 0.25 : 0.0),
                StereoBaseM = row.StereoBaseM > 0.0 ? row.StereoBaseM : (isOptDir ? 4.0 : 0.0),
                StereoMagnification = row.StereoMagnification > 0.0 ? row.StereoMagnification : (isOptDir ? 24.0 : 0.0),
                SightTier = parsedSight,
                BarrelCount = row.BarrelCount > 0 ? row.BarrelCount : 1,
                MagazineCapacity = row.MagazineCapacity > 0 ? row.MagazineCapacity : (isLight ? 20 : 0),
                ReloadSec = row.ReloadSec > 0.0 ? row.ReloadSec : (isLight ? 2.5 : 0.0),
                BurstMinSec = row.BurstMinSec > 0.0 ? row.BurstMinSec : (isLight ? 1.1 : 0.0),
                BurstMaxSec = row.BurstMaxSec > 0.0 ? row.BurstMaxSec : (isLight ? 2.2 : 0.0),
                MaxHeatRounds = row.MaxHeatRounds > 0 ? row.MaxHeatRounds : (isLight ? 60 : 0),
                CooldownSec = row.CooldownSec > 0.0 ? row.CooldownSec : (isLight ? 5.0 : 0.0),
                CoarseTraverseDegSec = coarseTrav,
                FineTraverseDegSec = fineTrav,
                HumanLagSec = row.HumanLagSec > 0.0 ? row.HumanLagSec : (isLight ? 0.45 : 0.0),
                RangeErrorFrac = row.RangeErrorFrac > 0.0 ? row.RangeErrorFrac : (isLight ? defaultRangeErr : 0.0),
                TracerInterval = row.TracerInterval > 0 ? row.TracerInterval : 1,
            };
        }

        return result;
    }

    public static AaaSiteSpec[] ParseSites(string json, ReadOnlySpan<AaaEquipmentSpec> equipment)
    {
        AaaSiteCatalogDto? dto =
            JsonSerializer.Deserialize(json, AaaJsonContext.Default.AaaSiteCatalogDto);
        if (dto?.Sites is null)
        {
            throw new InvalidDataException("AAA sites catalog is null.");
        }

        var equipIds = new HashSet<string>(equipment.Length, StringComparer.Ordinal);
        for (int i = 0; i < equipment.Length; i++)
        {
            equipIds.Add(equipment[i].Id);
        }

        var seenIds = new HashSet<ushort>();
        var result = new AaaSiteSpec[dto.Sites.Length];
        for (int i = 0; i < dto.Sites.Length; i++)
        {
            AaaSiteDto row = dto.Sites[i];
            if (row.Id == 0 || !seenIds.Add(row.Id))
            {
                throw new InvalidDataException($"sites[{i}]: invalid or duplicate id '{row.Id}'.");
            }
            if (string.IsNullOrWhiteSpace(row.Slug))
            {
                throw new InvalidDataException($"sites[{i}]: missing slug.");
            }
            if (row.Units is null || row.Units.Length == 0)
            {
                throw new InvalidDataException($"site '{row.Slug}': must contain at least one unit.");
            }

            var units = new AaaSiteUnitPlacement[row.Units.Length];
            for (int u = 0; u < row.Units.Length; u++)
            {
                AaaSiteUnitDto ud = row.Units[u];
                if (string.IsNullOrWhiteSpace(ud.EquipmentId) || !equipIds.Contains(ud.EquipmentId))
                {
                    throw new InvalidDataException(
                        $"site '{row.Slug}' unit[{u}]: unknown equipmentId '{ud.EquipmentId}'.");
                }

                units[u] = new AaaSiteUnitPlacement
                {
                    EquipmentId = ud.EquipmentId,
                    OffsetEastM = ud.OffsetEastM,
                    OffsetNorthM = ud.OffsetNorthM,
                    HeadingDeg = ud.HeadingDeg,
                    Revetment = ud.Revetment,
                };
            }

            result[i] = new AaaSiteSpec
            {
                Id = row.Id,
                Slug = row.Slug,
                Name = string.IsNullOrWhiteSpace(row.Name) ? row.Slug : row.Name,
                Theatre = row.Theatre ?? "",
                Faction = ParseFaction(row.Faction, row.Slug),
                Latitude = row.Latitude,
                Longitude = row.Longitude,
                ExactLocalEast = row.ExactLocalEast,
                ExactLocalNorth = row.ExactLocalNorth,
                ActiveFrom = ParseDate(row.ActiveFrom, isUpper: false, MissionDate.MinWW2),
                ActiveTo = ParseDate(row.ActiveTo, isUpper: true, MissionDate.MaxWW2),
                SectorId = row.SectorId ?? "",
                PairedFacilityId = row.PairedFacilityId,
                ZoneKind = ParseSiteZoneKind(row.ZoneKind, row.Slug),
                Units = units,
            };
        }

        return result;
    }

    private static AaaEquipmentCategory ParseCategory(string? raw, string id) =>
        (raw ?? "").Trim().ToLowerInvariant() switch
        {
            "early_warning_radar" => AaaEquipmentCategory.EarlyWarningRadar,
            "fire_control_radar" => AaaEquipmentCategory.FireControlRadar,
            "optical_director" => AaaEquipmentCategory.OpticalDirector,
            "searchlight" => AaaEquipmentCategory.Searchlight,
            "heavy_gun" => AaaEquipmentCategory.HeavyGun,
            "light_gun" => AaaEquipmentCategory.LightGun,
            "barrage_balloon" => AaaEquipmentCategory.BarrageBalloon,
            _ => throw new InvalidDataException($"equipment '{id}': unknown category '{raw}'."),
        };

    private static AaaFaction ParseFaction(string? raw, string id) =>
        (raw ?? "").Trim().ToLowerInvariant() switch
        {
            "neutral" or "" => AaaFaction.Neutral,
            "allied" => AaaFaction.Allied,
            "axis" => AaaFaction.Axis,
            _ => throw new InvalidDataException($"'{id}': unknown faction '{raw}'."),
        };

    private static MissionDate ParseDate(string? raw, bool isUpper, MissionDate fallback) =>
        MissionDate.TryParseRangeBound(raw, isUpper, out MissionDate parsed) ? parsed : fallback;

    private static AaaFuzeKind ParseFuzeKind(string? raw, AaaFuzeKind fallback, string id)
    {
        if (string.IsNullOrWhiteSpace(raw))
        {
            return fallback;
        }

        return raw.Trim().ToLowerInvariant() switch
        {
            "none" => AaaFuzeKind.None,
            "mechanical_time" => AaaFuzeKind.MechanicalTime,
            "vt_proximity_eligible" => AaaFuzeKind.VtProximityEligible,
            "impact" => AaaFuzeKind.Impact,
            "impact_self_destruct" => AaaFuzeKind.ImpactSelfDestruct,
            _ => throw new InvalidDataException($"equipment '{id}': unknown fuzeKind '{raw}'."),
        };
    }

    private static AaaVtZoneFlags ParseVtZones(string[]? rawZones, string id)
    {
        if (rawZones is null || rawZones.Length == 0)
        {
            return AaaVtZoneFlags.None;
        }

        AaaVtZoneFlags flags = AaaVtZoneFlags.None;
        for (int i = 0; i < rawZones.Length; i++)
        {
            string z = (rawZones[i] ?? "").Trim().ToLowerInvariant();
            flags |= z switch
            {
                "naval" => AaaVtZoneFlags.Naval,
                "coastal" => AaaVtZoneFlags.Coastal,
                "land" => AaaVtZoneFlags.Land,
                "all" => AaaVtZoneFlags.All,
                _ => throw new InvalidDataException($"equipment '{id}': unknown vtAllowedZone '{rawZones[i]}'."),
            };
        }

        return flags;
    }

    private static AaaSiteZoneKind ParseSiteZoneKind(string? raw, string slug)
    {
        if (string.IsNullOrWhiteSpace(raw))
        {
            return AaaSiteZoneKind.Land;
        }

        return raw.Trim().ToLowerInvariant() switch
        {
            "land" => AaaSiteZoneKind.Land,
            "coastal" => AaaSiteZoneKind.Coastal,
            "naval" => AaaSiteZoneKind.Naval,
            _ => throw new InvalidDataException($"site '{slug}': unknown zoneKind '{raw}'."),
        };
    }

    private static AaaLightSightTier ParseLightSightTier(string? raw, AaaLightSightTier fallback, string id)
    {
        if (string.IsNullOrWhiteSpace(raw))
        {
            return fallback;
        }

        return raw.Trim().ToLowerInvariant() switch
        {
            "ring_sight" => AaaLightSightTier.RingSight,
            "course_speed_sight" => AaaLightSightTier.CourseSpeedSight,
            "gyro_sight" => AaaLightSightTier.GyroSight,
            "light_director" => AaaLightSightTier.LightDirector,
            _ => throw new InvalidDataException($"equipment '{id}': unknown sightTier '{raw}'."),
        };
    }

    private static double Clamp01(double v) =>
        !double.IsFinite(v) || v < 0.0 ? 0.0 : (v > 1.0 ? 1.0 : v);
}

internal sealed class AaaEquipmentCatalogDto
{
    public int Version { get; init; }
    public AaaEquipmentDto[]? Equipment { get; init; }
}

internal sealed class AaaEquipmentDto
{
    public string? Id { get; init; }
    public string? DisplayName { get; init; }
    public string? Category { get; init; }
    public string? Faction { get; init; }
    public string? ActiveFrom { get; init; }
    public string? ActiveTo { get; init; }
    public double MaxHp { get; init; }
    public double ArmorMmRha { get; init; }
    public double RevetmentShielding { get; init; }
    public double[]? HitboxHalfExtentsM { get; init; }
    public double SuppressionSeconds { get; init; }
    public double SuppressionThreshold { get; init; }
    public double DetectRangeM { get; init; }
    public double EngagementMinRangeM { get; init; }
    public double EngagementMaxRangeM { get; init; }
    public double EngagementMinAltM { get; init; }
    public double EngagementMaxAltM { get; init; }
    public double MuzzleVelocityMs { get; init; }
    public double DragPerMeter { get; init; }
    public double FireRateRpm { get; init; }
    public double BurstRadiusLethalM { get; init; }
    public double BurstRadiusLightM { get; init; }
    public double DirectDamage { get; init; }
    public bool AllWeather { get; init; }
    public bool TracksOptical { get; init; }
    public bool IsIlluminator { get; init; }
    public bool MountsOnMobile { get; init; }
    public bool HasReadyAmmo { get; init; }
    public double CaliberMm { get; init; }
    public double ShellMassKg { get; init; }
    public double? ExplosiveMassKg { get; init; }
    public double G1FormFactor { get; init; }
    public string? FuzeKind { get; init; }
    public double MinFuzeSec { get; init; }
    public double MaxFuzeSec { get; init; }
    public double? FuzeScatterSec { get; init; }
    public double? SelfDestructSec { get; init; }
    public double? TracerBurnSec { get; init; }
    public string? VtAvailableFrom { get; init; }
    public string[]? VtAllowedZones { get; init; }
    public double MaxTraverseDegSec { get; init; }
    public double MaxElevationDegSec { get; init; }
    public double? MinElevationDeg { get; init; }
    public double? MaxElevationDeg { get; init; }
    public double? ZenithDeadConeDeg { get; init; }
    public double? DeadTimeSec { get; init; }
    public double GunDispersionMil { get; init; }
    public double DirectorSmoothSec { get; init; }
    public double AcquisitionSec { get; init; }
    public double? RadarMinElevDeg { get; init; }
    public double? RadarMinAglM { get; init; }
    public double RadarRangeSigmaM { get; init; }
    public double RadarAngleSigmaDeg { get; init; }
    public double StereoBaseM { get; init; }
    public double StereoMagnification { get; init; }
    public string? SightTier { get; init; }
    public int BarrelCount { get; init; }
    public int MagazineCapacity { get; init; }
    public double ReloadSec { get; init; }
    public double BurstMinSec { get; init; }
    public double BurstMaxSec { get; init; }
    public int MaxHeatRounds { get; init; }
    public double CooldownSec { get; init; }
    public double CoarseTraverseDegSec { get; init; }
    public double FineTraverseDegSec { get; init; }
    public double HumanLagSec { get; init; }
    public double RangeErrorFrac { get; init; }
    public int TracerInterval { get; init; }
}

internal sealed class AaaSiteCatalogDto
{
    public int Version { get; init; }
    public AaaSiteDto[]? Sites { get; init; }
}

internal sealed class AaaSiteDto
{
    public ushort Id { get; init; }
    public string? Slug { get; init; }
    public string? Name { get; init; }
    public string? Theatre { get; init; }
    public string? Faction { get; init; }
    public double Latitude { get; init; }
    public double Longitude { get; init; }
    public double? ExactLocalEast { get; init; }
    public double? ExactLocalNorth { get; init; }
    public string? ActiveFrom { get; init; }
    public string? ActiveTo { get; init; }
    public string? SectorId { get; init; }
    public uint PairedFacilityId { get; init; }
    public string? ZoneKind { get; init; }
    public AaaSiteUnitDto[]? Units { get; init; }
}

internal sealed class AaaSiteUnitDto
{
    public string? EquipmentId { get; init; }
    public double OffsetEastM { get; init; }
    public double OffsetNorthM { get; init; }
    public double HeadingDeg { get; init; }
    public bool Revetment { get; init; }
}

[JsonSourceGenerationOptions(PropertyNameCaseInsensitive = true)]
[JsonSerializable(typeof(AaaEquipmentCatalogDto))]
[JsonSerializable(typeof(AaaSiteCatalogDto))]
internal partial class AaaJsonContext : JsonSerializerContext
{
}
