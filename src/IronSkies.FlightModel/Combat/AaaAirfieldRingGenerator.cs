using System;
using System.Collections.Generic;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Traffic;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Combat;

/// <summary>
/// Deterministic seeded procedural light/medium point-defence AAA ring generator for military
/// airfields across Europe &amp; North Africa (Spec 0164 / ADR-0069 Pillar 4).
///
/// <para>Scales unit density by airfield tier (<c>2–4</c> light/medium guns + <c>0–1</c>
/// searchlight on Tier 1–2 fields; <c>1–2</c> light guns on Tier 3 strips), resolves historical
/// owning faction via <see cref="FrontlineCatalog"/> and operator metadata for the active
/// <see cref="MissionDate"/>, selects authentic Axis / Western Allied / Soviet PVO mounts, and
/// strictly suppresses rings within <see cref="CuratedSiteExclusionRadiusM"/> (<c>4 km</c>) of
/// any curated <see cref="AaaSiteSpec"/>.</para>
/// </summary>
public static class AaaAirfieldRingGenerator
{
    public const double CuratedSiteExclusionRadiusM = 4_000.0;
    public const ushort ProceduralSiteIdBase = 20_000;
    public const ushort ProceduralSiteIdMax = 31_999;

    /// <summary>
    /// Generates deterministic procedural AAA sites for airfields not already protected by a curated
    /// <see cref="AaaSiteSpec"/> within <paramref name="exclusionRadiusM"/> (<c>4 km</c> default).
    /// </summary>
    public static int GenerateRings(
        ReadOnlySpan<AirfieldPlacementSpec> airfields,
        ReadOnlySpan<AaaSiteSpec> curatedSites,
        ReadOnlySpan<Vec3> curatedSitePositionsLocal,
        AaaCatalog aaaCatalog,
        FrontlineCatalog? frontlines,
        MissionDate date,
        List<AaaSiteSpec> outputSites,
        List<Vec3>? outputPositionsLocal = null,
        double exclusionRadiusM = CuratedSiteExclusionRadiusM,
        int maxGeneratedSites = 256,
        double gunDensityScale = 1.0,
        bool includeTier3 = true)
    {
        ArgumentNullException.ThrowIfNull(aaaCatalog);
        ArgumentNullException.ThrowIfNull(outputSites);

        if (!double.IsFinite(gunDensityScale) || gunDensityScale <= 0.0 || maxGeneratedSites <= 0)
        {
            return 0;
        }

        double clampedDensity = DeterministicMath.Clamp(gunDensityScale, 0.0, 2.0);
        double exclR2 = exclusionRadiusM * exclusionRadiusM;
        int generated = 0;

        for (int i = 0; i < airfields.Length && generated < maxGeneratedSites; i++)
        {
            ref readonly AirfieldPlacementSpec af = ref airfields[i];
            int tier = af.Tier is >= 1 and <= 3 ? af.Tier : 2;
            if (!includeTier3 && tier >= 3)
            {
                continue;
            }

            if (IsNearCuratedSite(af.CenterEast, af.CenterNorth, af.Latitude, af.Longitude, curatedSites, curatedSitePositionsLocal, exclR2, exclusionRadiusM))
            {
                continue;
            }

            AaaFaction faction = ResolveAirfieldFaction(in af, frontlines, date, out bool isSoviet);
            ulong seed = HashAirfieldSeed(af.Id, date);
            var rng = new DeterministicRandom(seed);

            int gunCount = tier switch
            {
                1 => 3 + (int)(rng.NextUInt64() & 1UL), // 3..4 light/medium guns
                2 => 2 + (int)(rng.NextUInt64() % 3UL), // 2..4 light/medium guns
                _ => 1 + (int)(rng.NextUInt64() & 1UL), // 1..2 light guns
            };
            if (clampedDensity != 1.0)
            {
                gunCount = (int)DeterministicMath.Floor(gunCount * clampedDensity + 0.5);
                if (gunCount < 1) gunCount = 1;
            }
            bool addSearchlight = tier == 1 || (tier == 2 && clampedDensity > 0.65 && (rng.NextUInt64() & 1UL) == 0UL);
            string? searchlightId = ResolveSearchlightId(faction, aaaCatalog);
            if (searchlightId is null)
            {
                addSearchlight = false;
            }

            int unitCount = gunCount + (addSearchlight ? 1 : 0);
            var units = new AaaSiteUnitPlacement[unitCount];

            // Place gun pits on a perimeter ring well outside runway clear zones.
            double ringRadiusM = DeterministicMath.Clamp(af.LengthMeters * 0.45 + 240.0, 320.0, 950.0);
            double baseAngle = rng.NextDouble() * DeterministicMath.TwoPi;
            double angleStep = DeterministicMath.TwoPi / gunCount;

            for (int g = 0; g < gunCount; g++)
            {
                double ang = baseAngle + g * angleStep + (rng.NextDouble() - 0.5) * 0.25;
                double rad = ringRadiusM * (0.90 + rng.NextDouble() * 0.22);
                double offE = DeterministicMath.Sin(ang) * rad;
                double offN = DeterministicMath.Cos(ang) * rad;
                double hdgDeg = (ang * (180.0 / DeterministicMath.Pi) + 360.0) % 360.0;
                string eqId = SelectGunEquipmentId(faction, isSoviet, tier, g, date, aaaCatalog);

                units[g] = new AaaSiteUnitPlacement
                {
                    EquipmentId = eqId,
                    OffsetEastM = offE,
                    OffsetNorthM = offN,
                    HeadingDeg = hdgDeg,
                    Revetment = tier <= 2,
                };
            }

            if (addSearchlight && searchlightId is not null)
            {
                double sAng = baseAngle + DeterministicMath.Pi * 0.5;
                double sRad = ringRadiusM * 0.78;
                units[gunCount] = new AaaSiteUnitPlacement
                {
                    EquipmentId = searchlightId,
                    OffsetEastM = DeterministicMath.Sin(sAng) * sRad,
                    OffsetNorthM = DeterministicMath.Cos(sAng) * sRad,
                    HeadingDeg = (sAng * (180.0 / DeterministicMath.Pi) + 360.0) % 360.0,
                    Revetment = true,
                };
            }

            ushort siteId = (ushort)(ProceduralSiteIdBase + (generated % (ProceduralSiteIdMax - ProceduralSiteIdBase + 1)));
            var site = new AaaSiteSpec
            {
                Id = siteId,
                Slug = $"af-aaa-{af.Id}",
                Name = $"{af.Id} Airfield Point-Defence AAA",
                Theatre = string.IsNullOrEmpty(af.Region) ? "europe" : af.Region,
                Faction = faction,
                ZoneKind = AaaSiteZoneKind.Land,
                Latitude = af.Latitude,
                Longitude = af.Longitude,
                ExactLocalEast = af.CenterEast,
                ExactLocalNorth = af.CenterNorth,
                ActiveFrom = new MissionDate(1939, 9, 1),
                ActiveTo = new MissionDate(1945, 9, 2),
                SectorId = $"af-{af.Id}",
                PairedFacilityId = 0,
                Units = units,
            };

            outputSites.Add(site);
            outputPositionsLocal?.Add(new Vec3(af.CenterEast, af.CenterNorth, 0.0));
            generated++;
        }

        return generated;
    }

    private static bool IsNearCuratedSite(
        double afE,
        double afN,
        double afLat,
        double afLon,
        ReadOnlySpan<AaaSiteSpec> curatedSites,
        ReadOnlySpan<Vec3> curatedPositionsLocal,
        double exclR2,
        double exclR)
    {
        if (curatedPositionsLocal.Length == curatedSites.Length && curatedPositionsLocal.Length > 0)
        {
            for (int c = 0; c < curatedPositionsLocal.Length; c++)
            {
                double de = afE - curatedPositionsLocal[c].X;
                double dn = afN - curatedPositionsLocal[c].Y;
                if (de * de + dn * dn <= exclR2)
                {
                    return true;
                }
            }
            return false;
        }

        // Geodetic equirectangular fallback when local positions were not pre-resolved.
        double cosLat = DeterministicMath.Cos(afLat * DeterministicMath.DegToRad);
        for (int c = 0; c < curatedSites.Length; c++)
        {
            double dLatM = (afLat - curatedSites[c].Latitude) * 111_132.0;
            double dLonM = (afLon - curatedSites[c].Longitude) * 111_320.0 * cosLat;
            if (dLatM * dLatM + dLonM * dLonM <= exclR * exclR)
            {
                return true;
            }
        }

        return false;
    }

    private static AaaFaction ResolveAirfieldFaction(
        in AirfieldPlacementSpec af,
        FrontlineCatalog? frontlines,
        MissionDate date,
        out bool isSoviet)
    {
        isSoviet = false;
        if (!string.IsNullOrEmpty(af.ActiveOperator))
        {
            if (af.ActiveOperator.Contains("VVS", StringComparison.OrdinalIgnoreCase)
                || af.ActiveOperator.Contains("Soviet", StringComparison.OrdinalIgnoreCase)
                || af.ActiveOperator.Contains("USSR", StringComparison.OrdinalIgnoreCase))
            {
                isSoviet = true;
                return AaaFaction.Allied;
            }
            if (af.ActiveOperator.Contains("Luftwaffe", StringComparison.OrdinalIgnoreCase)
                || af.ActiveOperator.Contains("Regia", StringComparison.OrdinalIgnoreCase)
                || af.ActiveOperator.Contains("Axis", StringComparison.OrdinalIgnoreCase))
            {
                return AaaFaction.Axis;
            }
            if (af.ActiveOperator.Contains("RAF", StringComparison.OrdinalIgnoreCase)
                || af.ActiveOperator.Contains("USAAF", StringComparison.OrdinalIgnoreCase)
                || af.ActiveOperator.Contains("Allied", StringComparison.OrdinalIgnoreCase))
            {
                return AaaFaction.Allied;
            }
        }

        if (frontlines is not null)
        {
            TrafficFaction tf = frontlines.ResolveFaction(date, af.Longitude, af.Latitude);
            if (tf == TrafficFaction.Axis)
            {
                return AaaFaction.Axis;
            }
            if (tf == TrafficFaction.Soviet)
            {
                isSoviet = true;
                return AaaFaction.Allied;
            }
            if (tf == TrafficFaction.Allies)
            {
                isSoviet = af.Longitude >= 21.0 && af.Latitude >= 43.0;
                return AaaFaction.Allied;
            }
        }

        // Geographic fallback if outside frontline polygons.
        if (af.Longitude >= 23.0 && af.Latitude >= 44.0)
        {
            isSoviet = true;
            return AaaFaction.Allied;
        }
        if (af.Longitude <= 1.8 && af.Latitude >= 50.0)
        {
            return AaaFaction.Allied;
        }

        return AaaFaction.Axis;
    }

    private static string SelectGunEquipmentId(
        AaaFaction faction,
        bool isSoviet,
        int tier,
        int gunIndex,
        MissionDate date,
        AaaCatalog catalog)
    {
        if (faction == AaaFaction.Axis)
        {
            if (tier <= 2 && gunIndex == 0 && IsEquipAvailable("flak-37mm", date, catalog))
            {
                return "flak-37mm";
            }
            if ((gunIndex & 1) == 1 && IsEquipAvailable("flakvierling-20mm", date, catalog))
            {
                return "flakvierling-20mm";
            }
            return "flak-38-20mm";
        }

        if (isSoviet)
        {
            if (tier <= 2 && gunIndex == 0 && IsEquipAvailable("37mm-61k", date, catalog))
            {
                return "37mm-61k";
            }
            if ((gunIndex & 1) == 1 && IsEquipAvailable("25mm-72k", date, catalog))
            {
                return "25mm-72k";
            }
            return IsEquipAvailable("dshk-12-7mm", date, catalog) ? "dshk-12-7mm" : "oerlikon-20mm";
        }

        // Western Allied (RAF / USAAF).
        if (tier <= 2 && gunIndex == 0 && IsEquipAvailable("bofors-40mm", date, catalog))
        {
            return "bofors-40mm";
        }
        if ((gunIndex & 1) == 1 && IsEquipAvailable("m45-quadmount", date, catalog))
        {
            return "m45-quadmount";
        }
        return "oerlikon-20mm";
    }

    private static string? ResolveSearchlightId(AaaFaction faction, AaaCatalog catalog)
    {
        string? fallback = null;
        ReadOnlySpan<AaaEquipmentSpec> all = catalog.Equipment;
        for (int i = 0; i < all.Length; i++)
        {
            if (all[i].Category != AaaEquipmentCategory.Searchlight)
            {
                continue;
            }
            if (all[i].Faction == faction)
            {
                return all[i].Id;
            }
            fallback ??= all[i].Id;
        }
        return fallback;
    }

    private static bool IsEquipAvailable(string id, MissionDate date, AaaCatalog catalog) =>
        catalog.TryGetEquipment(id, out AaaEquipmentSpec? eq)
        && eq is not null
        && eq.IsActiveOn(date);

    private static ulong HashAirfieldSeed(string id, MissionDate date)
    {
        ulong h = 0xAF00_0164_1944_0001UL ^ (ulong)(uint)date.Packed;
        for (int i = 0; i < id.Length; i++)
        {
            h = (h ^ id[i]) * 0x9E37_79B9_7F4A_7C15UL;
        }
        return h == 0UL ? 1UL : h;
    }
}
