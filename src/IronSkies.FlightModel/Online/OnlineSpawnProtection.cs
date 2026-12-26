using System;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Online;

/// <summary>
/// Pure, engine-free airfield spawn-protection, CAP patrol standoff, and dynamic AAA faction
/// resolution helpers for Online Theatre Operations (ADR-0063). Zero allocations on hot paths.
/// </summary>
public static class OnlineSpawnProtection
{
    /// <summary>Horizontal radius around an operational friendly airfield where grounded/departing pilots are sheltered from AI acquisition.</summary>
    public const double FriendlyAirfieldProtectionRadiusMeters = 4_500.0;

    /// <summary>Maximum AGL altitude (m) under which a departing pilot inside a friendly base bubble stays sheltered from AI acquisition.</summary>
    public const double ProtectedMaxAglMeters = 150.0;

    /// <summary>Maximum ground/airspeed (m/s) under which a low-altitude pilot inside a friendly base bubble stays sheltered from AI acquisition.</summary>
    public const double ProtectedMaxSpeedMs = 90.0;

    /// <summary>Minimum standoff (m) that AI CAP patrol centers maintain from opposing operational airfields.</summary>
    public const double CapEnemyAirfieldStandoffMeters = 8_000.0;

    /// <summary>Maximum AGL (m) for a parked/taxiing aircraft to be excluded from AAA target acquisition.</summary>
    public const double GroundedAaaMaxAglMeters = 15.0;

    /// <summary>Maximum speed (m/s) for a parked/taxiing aircraft to be excluded from AAA target acquisition.</summary>
    public const double GroundedAaaMaxSpeedMs = 15.0;

    private const double MetersPerDegLat = 111_320.0;

    /// <summary>
    /// Returns true when an aircraft belonging to <paramref name="coalitionIndex"/> is parked,
    /// rolling for takeoff, or in initial low-altitude climbout within
    /// <see cref="FriendlyAirfieldProtectionRadiusMeters"/> of an operational friendly airfield.
    /// </summary>
    public static bool IsProtectedOnFriendlyAirfield(
        OperationDefinition operation,
        CoalitionPlaneset planeset,
        AirfieldCatalog? catalog,
        int coalitionIndex,
        double latDeg,
        double lonDeg,
        double aglMeters,
        double speedMs)
    {
        if (operation is null || planeset is null || catalog is null || coalitionIndex < 0)
        {
            return false;
        }

        if (!double.IsFinite(aglMeters) || !double.IsFinite(speedMs)
            || aglMeters >= ProtectedMaxAglMeters || speedMs >= ProtectedMaxSpeedMs)
        {
            return false;
        }

        return IsWithinOperationalAirfieldRadius(
            operation, planeset, catalog, coalitionIndex, latDeg, lonDeg, FriendlyAirfieldProtectionRadiusMeters);
    }

    /// <summary>
    /// Returns true when an aircraft is parked/stationary on the ground and should not be
    /// targeted by AAA batteries while spawning or sitting on a runway/apron.
    /// </summary>
    public static bool IsGroundedForAaa(double aglMeters, double speedMs) =>
        double.IsFinite(aglMeters) && double.IsFinite(speedMs)
        && aglMeters < GroundedAaaMaxAglMeters
        && speedMs < GroundedAaaMaxSpeedMs;

    /// <summary>
    /// Adjusts an AI CAP patrol point away from any opposing operational airfield closer than
    /// <see cref="CapEnemyAirfieldStandoffMeters"/>, biasing toward the AI coalition's nearest
    /// friendly airfield or the AO center so enemy fighters do not orbit directly over active runways.
    /// </summary>
    public static bool AdjustCapPatrolPointAwayFromEnemyAirfields(
        OperationDefinition operation,
        CoalitionPlaneset planeset,
        AirfieldCatalog? catalog,
        int aiCoalitionIndex,
        double latDeg,
        double lonDeg,
        out double safeLatDeg,
        out double safeLonDeg)
    {
        safeLatDeg = latDeg;
        safeLonDeg = lonDeg;
        if (operation is null || planeset is null || catalog is null || aiCoalitionIndex < 0)
        {
            return false;
        }

        bool adjusted = false;
        for (int pass = 0; pass < 2; pass++)
        {
            double closestDist = CapEnemyAirfieldStandoffMeters;
            double enemyLat = 0.0;
            double enemyLon = 0.0;
            bool foundCloseEnemy = false;

            for (int i = 0; i < operation.Airfields.Length; i++)
            {
                int afCol = planeset.GetAirfieldCoalitionIndex(i);
                if (afCol < 0 || afCol == aiCoalitionIndex || !planeset.IsAirfieldOperational(i))
                {
                    continue;
                }

                AirfieldSpec? spec = catalog.FindById(operation.Airfields[i].AirfieldId);
                if (spec is null)
                {
                    continue;
                }

                double dist = SpawnSlotManager.HorizontalDistanceMeters(safeLatDeg, safeLonDeg, spec.Latitude, spec.Longitude);
                if (dist < closestDist)
                {
                    closestDist = dist;
                    enemyLat = spec.Latitude;
                    enemyLon = spec.Longitude;
                    foundCloseEnemy = true;
                }
            }

            if (!foundCloseEnemy)
            {
                break;
            }

            // Prefer pushing away from the enemy airfield toward the nearest operational friendly base.
            double dirTargetLat = operation.AoBounds.CenterLat;
            double dirTargetLon = operation.AoBounds.CenterLon;
            double bestFriendlyDist = double.MaxValue;
            for (int i = 0; i < operation.Airfields.Length; i++)
            {
                if (planeset.GetAirfieldCoalitionIndex(i) != aiCoalitionIndex || !planeset.IsAirfieldOperational(i))
                {
                    continue;
                }

                AirfieldSpec? spec = catalog.FindById(operation.Airfields[i].AirfieldId);
                if (spec is null)
                {
                    continue;
                }

                double d = SpawnSlotManager.HorizontalDistanceMeters(enemyLat, enemyLon, spec.Latitude, spec.Longitude);
                if (d < bestFriendlyDist)
                {
                    bestFriendlyDist = d;
                    dirTargetLat = spec.Latitude;
                    dirTargetLon = spec.Longitude;
                }
            }

            double cosLat = DeterministicMath.Max(0.2, DeterministicMath.Cos(enemyLat * DeterministicMath.DegToRad));
            double dNorthM = (dirTargetLat - enemyLat) * MetersPerDegLat;
            double dEastM = (dirTargetLon - enemyLon) * MetersPerDegLat * cosLat;
            double lenM = DeterministicMath.Sqrt(dNorthM * dNorthM + dEastM * dEastM);
            if (lenM < 1.0)
            {
                dNorthM = (safeLatDeg - enemyLat) * MetersPerDegLat;
                dEastM = (safeLonDeg - enemyLon) * MetersPerDegLat * cosLat;
                lenM = DeterministicMath.Sqrt(dNorthM * dNorthM + dEastM * dEastM);
            }
            if (lenM < 1.0)
            {
                dNorthM = 1.0;
                dEastM = 0.0;
                lenM = 1.0;
            }

            double pushM = CapEnemyAirfieldStandoffMeters + 500.0;
            double nextLat = enemyLat + (dNorthM / lenM) * (pushM / MetersPerDegLat);
            double nextLon = enemyLon + (dEastM / lenM) * (pushM / (MetersPerDegLat * cosLat));
            safeLatDeg = DeterministicMath.Clamp(nextLat, operation.AoBounds.MinLat, operation.AoBounds.MaxLat);
            safeLonDeg = DeterministicMath.Clamp(nextLon, operation.AoBounds.MinLon, operation.AoBounds.MaxLon);
            adjusted = true;
        }

        return adjusted;
    }

    /// <summary>
    /// Resolves the live <see cref="AaaFaction"/> for an AAA battery inside an Online Theatre Operation
    /// so dynamic sector captures and airfield flips immediately align nearby flak batteries with the
    /// capturing coalition instead of leaving them shooting at friendly aircraft on spawn.
    /// </summary>
    public static AaaFaction ResolveOnlineAaaSiteFaction(
        OperationDefinition operation,
        ReadOnlySpan<SectorControlState> sectors,
        CoalitionPlaneset planeset,
        int aaaSiteId,
        double siteLatDeg,
        double siteLonDeg,
        AaaFaction fallbackFaction)
    {
        if (operation is null || planeset is null)
        {
            return fallbackFaction;
        }

        // 1. Explicit static target mapping in the operation definition.
        for (int i = 0; i < operation.StaticTargets.Length; i++)
        {
            OperationStaticTargetDef target = operation.StaticTargets[i];
            if (target.AaaSiteId != aaaSiteId)
            {
                continue;
            }

            if (!string.IsNullOrWhiteSpace(target.SectorId)
                && TryFindSectorOwner(sectors, target.SectorId, out string sectorOwner))
            {
                return CoalitionIdToAaaFaction(sectorOwner, fallbackFaction);
            }

            if (!string.IsNullOrWhiteSpace(target.AirfieldId))
            {
                int afIdx = operation.FindAirfieldIndex(target.AirfieldId);
                if (afIdx >= 0)
                {
                    return CoalitionIdToAaaFaction(planeset.GetAirfieldCoalitionId(afIdx), fallbackFaction);
                }
            }

            return CoalitionIdToAaaFaction(target.Coalition, fallbackFaction);
        }

        // 2. Containment inside a live operation sector.
        double bestDist = double.MaxValue;
        string? bestOwner = null;
        for (int i = 0; i < sectors.Length; i++)
        {
            double dist = SpawnSlotManager.HorizontalDistanceMeters(siteLatDeg, siteLonDeg, sectors[i].Lat, sectors[i].Lon);
            double radiusM = DeterministicMath.Max(500.0, sectors[i].RadiusKm * 1000.0);
            if (dist <= radiusM && dist < bestDist)
            {
                bestDist = dist;
                bestOwner = sectors[i].OwnerCoalitionId;
            }
        }

        return bestOwner is not null
            ? CoalitionIdToAaaFaction(bestOwner, fallbackFaction)
            : fallbackFaction;
    }

    public static AaaFaction CoalitionIdToAaaFaction(string? coalitionId, AaaFaction fallback = AaaFaction.Allied)
    {
        if (string.IsNullOrWhiteSpace(coalitionId))
        {
            return fallback;
        }

        return string.Equals(coalitionId.Trim(), "axis", StringComparison.OrdinalIgnoreCase)
            ? AaaFaction.Axis
            : AaaFaction.Allied;
    }

    private static bool IsWithinOperationalAirfieldRadius(
        OperationDefinition operation,
        CoalitionPlaneset planeset,
        AirfieldCatalog catalog,
        int coalitionIndex,
        double latDeg,
        double lonDeg,
        double radiusMeters)
    {
        for (int i = 0; i < operation.Airfields.Length; i++)
        {
            if (planeset.GetAirfieldCoalitionIndex(i) != coalitionIndex || !planeset.IsAirfieldOperational(i))
            {
                continue;
            }

            AirfieldSpec? spec = catalog.FindById(operation.Airfields[i].AirfieldId);
            if (spec is null)
            {
                continue;
            }

            if (SpawnSlotManager.HorizontalDistanceMeters(latDeg, lonDeg, spec.Latitude, spec.Longitude) <= radiusMeters)
            {
                return true;
            }
        }

        return false;
    }

    private static bool TryFindSectorOwner(
        ReadOnlySpan<SectorControlState> sectors,
        string sectorId,
        out string ownerCoalitionId)
    {
        for (int i = 0; i < sectors.Length; i++)
        {
            if (string.Equals(sectors[i].Id, sectorId, StringComparison.OrdinalIgnoreCase))
            {
                ownerCoalitionId = sectors[i].OwnerCoalitionId;
                return true;
            }
        }

        ownerCoalitionId = string.Empty;
        return false;
    }
}
