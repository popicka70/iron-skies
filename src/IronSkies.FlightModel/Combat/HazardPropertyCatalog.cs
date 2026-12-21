using System;
using System.Collections.Generic;
using System.IO;
using System.Text.Json;
using System.Text.Json.Serialization;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Combat;

/// <summary>Visual plume chemistry class for towering strategic smoke beacons (Spec 0066).</summary>
public enum HazardPlumeKind : byte
{
    OilyBlack = 0,
    WhiteSteam = 1,
    GreyCordite = 2,
    ChemicalAmber = 3,
}

/// <summary>
/// Data-driven hazard profile shared across static strategic facilities (Spec 0066 / ADR-0037),
/// munition/fuel rail wagons (ADR-0033), and oil tankers/warship magazines (ADR-0034).
/// </summary>
public sealed class HazardPropertyProfile
{
    public required string Id { get; init; }
    public required string DisplayName { get; init; }
    public ushort ProfileIndex { get; init; }
    public double MaxHp { get; init; }
    public bool AllowCannonIncendiary { get; init; }
    public double MinCannonCaliberMm { get; init; }
    public double MinPenetrationMm { get; init; }
    public double MinEffectiveExplosiveKg { get; init; }
    public double PrimaryTntKgMin { get; init; }
    public double PrimaryTntKgMax { get; init; }
    public int SecondaryCookOffCountMin { get; init; }
    public int SecondaryCookOffCountMax { get; init; }
    public double CookOffWindowMinSec { get; init; }
    public double CookOffWindowMaxSec { get; init; }
    public double ThermalRadiusMultiplier { get; init; }
    public double ThermalFluxRate { get; init; }
    public double BleveDelayMinSec { get; init; }
    public double BleveDelayMaxSec { get; init; }
    public double BleveTntKg { get; init; }
    public HazardPlumeKind PlumeKind { get; init; }
    public double PlumeHeightM { get; init; }
    public double PlumeDurationSec { get; init; }
    public double BaseOutputWeight { get; init; }

    public bool HasBleve => BleveTntKg > 0.0 && BleveDelayMaxSec > 0.0;
    public bool HasAmmoCascade => PrimaryTntKgMax > 0.0 && SecondaryCookOffCountMax > 0;
}

/// <summary>
/// Engine-free source-generated catalog for strategic hazard profiles and weapon-gating curves.
/// Strictly uses <see cref="double"/> and zero reflection.
/// </summary>
public sealed class HazardPropertyCatalog
{
    public const double ReinforcedSubThresholdMultiplier = 0.06;

    private readonly HazardPropertyProfile[] _profiles;
    private readonly Dictionary<string, HazardPropertyProfile> _byId;

    public HazardPropertyCatalog(HazardPropertyProfile[] profiles)
    {
        ArgumentNullException.ThrowIfNull(profiles);
        _profiles = profiles;
        _byId = new Dictionary<string, HazardPropertyProfile>(profiles.Length, StringComparer.Ordinal);
        for (int i = 0; i < profiles.Length; i++)
        {
            _byId[profiles[i].Id] = profiles[i];
        }
    }

    public int Count => _profiles.Length;
    public ReadOnlySpan<HazardPropertyProfile> Profiles => _profiles;

    public HazardPropertyProfile? GetByIndex(int index) =>
        (uint)index < (uint)_profiles.Length ? _profiles[index] : null;

    public bool TryGetProfile(string id, out HazardPropertyProfile? profile) =>
        _byId.TryGetValue(id, out profile);

    /// <summary>
    /// Evaluates weapon-specific ignition and breach effectiveness against a hazard profile.
    /// Keeps ordinary civil structures strictly unaffected (callers never construct a profile
    /// for civilian residences).
    /// </summary>
    public static double EvaluateWeaponEffectiveness(
        HazardPropertyProfile profile,
        bool isCannonOrMg,
        double caliberMm,
        bool isIncendiary,
        double penetrationMmRha,
        double effectiveExplosiveKg,
        out bool triggersIgnition)
    {
        triggersIgnition = false;
        if (isCannonOrMg)
        {
            if (!profile.AllowCannonIncendiary || !isIncendiary)
            {
                return 0.0;
            }

            double minCal = profile.MinCannonCaliberMm > 0.0 ? profile.MinCannonCaliberMm : 12.7;
            if (caliberMm < minCal)
            {
                return 0.0;
            }

            triggersIgnition = true;
            return DeterministicMath.Clamp(caliberMm / 20.0, 0.35, 1.5);
        }

        // Bombs and rockets: check heavy bunker / flak tower / U-boat pen breach thresholds.
        bool needsThreshold = profile.MinPenetrationMm > 0.0 || profile.MinEffectiveExplosiveKg > 0.0;
        if (needsThreshold)
        {
            bool meetsPen = profile.MinPenetrationMm > 0.0 && penetrationMmRha >= profile.MinPenetrationMm;
            bool meetsHe = profile.MinEffectiveExplosiveKg > 0.0 && effectiveExplosiveKg >= profile.MinEffectiveExplosiveKg;
            if (!meetsPen && !meetsHe)
            {
                return ReinforcedSubThresholdMultiplier;
            }
        }

        triggersIgnition = true;
        return 1.0;
    }

    public static HazardPropertyCatalog LoadFromFile(string path) =>
        Parse(File.ReadAllText(path));

    public static HazardPropertyCatalog Parse(string json)
    {
        HazardPropertyCatalogDto? dto =
            JsonSerializer.Deserialize(json, HazardJsonContext.Default.HazardPropertyCatalogDto);
        if (dto?.Profiles is null || dto.Profiles.Length == 0)
        {
            throw new InvalidDataException("Hazard properties catalog is empty.");
        }

        var profiles = new HazardPropertyProfile[dto.Profiles.Length];
        var seen = new HashSet<string>(StringComparer.Ordinal);
        for (int i = 0; i < dto.Profiles.Length; i++)
        {
            HazardPropertyDto row = dto.Profiles[i];
            if (string.IsNullOrWhiteSpace(row.Id))
            {
                throw new InvalidDataException($"profiles[{i}]: missing id.");
            }
            if (!seen.Add(row.Id))
            {
                throw new InvalidDataException($"Duplicate hazard profile id '{row.Id}'.");
            }
            if (row.MaxHp <= 0.0 || !double.IsFinite(row.MaxHp))
            {
                throw new InvalidDataException($"profile '{row.Id}': maxHp must be finite and > 0.");
            }

            profiles[i] = new HazardPropertyProfile
            {
                Id = row.Id,
                DisplayName = string.IsNullOrWhiteSpace(row.DisplayName) ? row.Id : row.DisplayName,
                ProfileIndex = (ushort)i,
                MaxHp = row.MaxHp,
                AllowCannonIncendiary = row.AllowCannonIncendiary,
                MinCannonCaliberMm = row.MinCannonCaliberMm < 0.0 ? 0.0 : row.MinCannonCaliberMm,
                MinPenetrationMm = row.MinPenetrationMm < 0.0 ? 0.0 : row.MinPenetrationMm,
                MinEffectiveExplosiveKg = row.MinEffectiveExplosiveKg < 0.0 ? 0.0 : row.MinEffectiveExplosiveKg,
                PrimaryTntKgMin = row.PrimaryTntKgMin < 0.0 ? 0.0 : row.PrimaryTntKgMin,
                PrimaryTntKgMax = row.PrimaryTntKgMax < row.PrimaryTntKgMin ? row.PrimaryTntKgMin : row.PrimaryTntKgMax,
                SecondaryCookOffCountMin = row.SecondaryCookOffCountMin < 0 ? 0 : row.SecondaryCookOffCountMin,
                SecondaryCookOffCountMax = row.SecondaryCookOffCountMax < row.SecondaryCookOffCountMin
                    ? row.SecondaryCookOffCountMin
                    : row.SecondaryCookOffCountMax,
                CookOffWindowMinSec = row.CookOffWindowMinSec < 0.0 ? 0.0 : row.CookOffWindowMinSec,
                CookOffWindowMaxSec = row.CookOffWindowMaxSec < row.CookOffWindowMinSec
                    ? row.CookOffWindowMinSec
                    : row.CookOffWindowMaxSec,
                ThermalRadiusMultiplier = row.ThermalRadiusMultiplier < 0.0 ? 0.0 : row.ThermalRadiusMultiplier,
                ThermalFluxRate = row.ThermalFluxRate < 0.0 ? 0.0 : row.ThermalFluxRate,
                BleveDelayMinSec = row.BleveDelayMinSec < 0.0 ? 0.0 : row.BleveDelayMinSec,
                BleveDelayMaxSec = row.BleveDelayMaxSec < row.BleveDelayMinSec ? row.BleveDelayMinSec : row.BleveDelayMaxSec,
                BleveTntKg = row.BleveTntKg < 0.0 ? 0.0 : row.BleveTntKg,
                PlumeKind = ParsePlumeKind(row.PlumeKind, row.Id),
                PlumeHeightM = row.PlumeHeightM < 0.0 ? 0.0 : row.PlumeHeightM,
                PlumeDurationSec = row.PlumeDurationSec < 0.0 ? 0.0 : row.PlumeDurationSec,
                BaseOutputWeight = row.BaseOutputWeight > 0.0 ? row.BaseOutputWeight : 1.0,
            };
        }

        return new HazardPropertyCatalog(profiles);
    }

    private static HazardPlumeKind ParsePlumeKind(string? raw, string id) =>
        (raw ?? "").Trim().ToLowerInvariant() switch
        {
            "oilyblack" or "oily_black" => HazardPlumeKind.OilyBlack,
            "whitesteam" or "white_steam" => HazardPlumeKind.WhiteSteam,
            "greycordite" or "grey_cordite" => HazardPlumeKind.GreyCordite,
            "chemicalamber" or "chemical_amber" => HazardPlumeKind.ChemicalAmber,
            _ => throw new InvalidDataException($"profile '{id}': unknown plumeKind '{raw}'."),
        };
}

internal sealed class HazardPropertyCatalogDto
{
    public int Version { get; init; }
    public HazardPropertyDto[]? Profiles { get; init; }
}

internal sealed class HazardPropertyDto
{
    public string? Id { get; init; }
    public string? DisplayName { get; init; }
    public double MaxHp { get; init; }
    public bool AllowCannonIncendiary { get; init; }
    public double MinCannonCaliberMm { get; init; }
    public double MinPenetrationMm { get; init; }
    public double MinEffectiveExplosiveKg { get; init; }
    public double PrimaryTntKgMin { get; init; }
    public double PrimaryTntKgMax { get; init; }
    public int SecondaryCookOffCountMin { get; init; }
    public int SecondaryCookOffCountMax { get; init; }
    public double CookOffWindowMinSec { get; init; }
    public double CookOffWindowMaxSec { get; init; }
    public double ThermalRadiusMultiplier { get; init; }
    public double ThermalFluxRate { get; init; }
    public double BleveDelayMinSec { get; init; }
    public double BleveDelayMaxSec { get; init; }
    public double BleveTntKg { get; init; }
    public string? PlumeKind { get; init; }
    public double PlumeHeightM { get; init; }
    public double PlumeDurationSec { get; init; }
    public double BaseOutputWeight { get; init; }
}

[JsonSourceGenerationOptions(PropertyNameCaseInsensitive = true)]
[JsonSerializable(typeof(HazardPropertyCatalogDto))]
internal partial class HazardJsonContext : JsonSerializerContext
{
}
