using System;
using System.Collections.Generic;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.World;

public sealed partial class AirfieldCatalog
{
    public const string EarthGlobeTheatreId = "earth-globe";
    public const string EuropeCrs = "EPSG:32630";
    public const string SolomonsTheatreId = "solomons-1942";
    public const string SolomonsCrs = "EPSG:32757";
    public const string PacificTheatreId = "pacific-1942";
    public const string Wgs84Crs = "EPSG:4326";
    public const double DefaultSolomonsOriginEasting = 615804.019;
    public const double DefaultSolomonsOriginNorthing = 8957654.151;

    private const double SolomonsCentralMeridianRad = 159.0 * DeterministicMath.DegToRad;
    private const double SolomonsFalseNorthing = 10_000_000.0;
    private const double Wgs84SemiMajorAxisM = 6378137.0;
    private const double Wgs84Flattening = 1.0 / 298.257223563;
    private const double Wgs84EccentricitySq = Wgs84Flattening * (2.0 - Wgs84Flattening);

    public static bool IsSolomonsRegion(string? region) =>
        string.Equals(region, "solomons", StringComparison.OrdinalIgnoreCase)
        || string.Equals(region, "bougainville", StringComparison.OrdinalIgnoreCase);

    public static bool IsPacificRegion(string? region) =>
        IsSolomonsRegion(region)
        || string.Equals(region, "pacific", StringComparison.OrdinalIgnoreCase)
        || string.Equals(region, "pacific-west", StringComparison.OrdinalIgnoreCase)
        || string.Equals(region, "pacific-central", StringComparison.OrdinalIgnoreCase);

    public static string CrsForRegion(string? region) =>
        IsSolomonsRegion(region) || string.Equals(region, "pacific", StringComparison.OrdinalIgnoreCase)
            ? SolomonsCrs
            : IsPacificRegion(region)
                ? Wgs84Crs
                : EuropeCrs;

    /// <summary>
    /// Returns an <see cref="AirfieldCatalog"/> retaining every regional airfield (Europe,
    /// North Africa, Solomon Islands, and Pacific zones) for the universal
    /// <c>earth-globe</c> theatre without dropping any region.
    /// </summary>
    public AirfieldCatalog FilterForEarthGlobe() =>
        _specs.Length > 0 ? this : Fallback;

    /// <summary>
    /// Resolves every airfield using its own native regional zone CRS and origin while
    /// preserving global WGS84 ECEF positions across Europe, Solomons, and wider Pacific regions.
    /// </summary>
    public AirfieldPlacementSpec[] ResolveAllGlobal(
        double europeOriginEasting = DefaultEuropeOriginEasting,
        double europeOriginNorthing = DefaultEuropeOriginNorthing,
        double solomonsOriginEasting = DefaultSolomonsOriginEasting,
        double solomonsOriginNorthing = DefaultSolomonsOriginNorthing)
    {
        var resolved = new AirfieldPlacementSpec[_specs.Length];
        for (int i = 0; i < _specs.Length; i++)
        {
            AirfieldSpec spec = _specs[i];
            resolved[i] = IsSolomonsRegion(spec.Region)
                ? ResolveForProjection(spec, solomonsOriginEasting, solomonsOriginNorthing, SolomonsCentralMeridianRad, SolomonsFalseNorthing)
                : IsPacificRegion(spec.Region)
                    ? ResolveGeodeticOnly(spec)
                    : Resolve(spec, europeOriginEasting, europeOriginNorthing);
        }

        return resolved;
    }

    public AirfieldCatalog FilterForTheatre(string? theatreId)
    {
        if (string.Equals(theatreId, EarthGlobeTheatreId, StringComparison.OrdinalIgnoreCase))
        {
            return FilterForEarthGlobe();
        }

        bool wantSolomons = string.Equals(theatreId, SolomonsTheatreId, StringComparison.OrdinalIgnoreCase);
        bool wantPacific = string.Equals(theatreId, PacificTheatreId, StringComparison.OrdinalIgnoreCase);
        var filtered = new List<AirfieldSpec>(_specs.Length);
        for (int i = 0; i < _specs.Length; i++)
        {
            AirfieldSpec spec = _specs[i];
            bool include = wantSolomons
                ? IsSolomonsRegion(spec.Region)
                : wantPacific
                    ? IsPacificRegion(spec.Region)
                    : !IsPacificRegion(spec.Region);
            if (include)
            {
                filtered.Add(spec);
            }
        }

        return filtered.Count > 0
            ? new AirfieldCatalog(filtered)
            : (wantSolomons || wantPacific ? new AirfieldCatalog(Array.Empty<AirfieldSpec>()) : Fallback);
    }

    /// <summary>
    /// Computes the WGS84 geodetic coordinates of an airfield's primary takeoff threshold
    /// spawn point directly on the ellipsoid (projection-free; safe across ±180°).
    /// </summary>
    public static (double LatitudeDeg, double LongitudeDeg) ComputeRunwayThresholdGeodetic(AirfieldSpec spec)
    {
        double latRad = spec.Latitude * DeterministicMath.DegToRad;
        double hdgRad = spec.HeadingDeg * DeterministicMath.DegToRad;
        double spawnOffsetM = AirfieldPlacementSpec.SpawnAlongMeters - spec.LengthMeters * 0.5;
        double dNorthM = spawnOffsetM * DeterministicMath.Cos(hdgRad);
        double dEastM = spawnOffsetM * DeterministicMath.Sin(hdgRad);

        double sinLat = DeterministicMath.Sin(latRad);
        double cosLat = DeterministicMath.Cos(latRad);
        double denom = DeterministicMath.Sqrt(1.0 - Wgs84EccentricitySq * sinLat * sinLat);
        double nu = Wgs84SemiMajorAxisM / denom;
        double rho = Wgs84SemiMajorAxisM * (1.0 - Wgs84EccentricitySq) / (denom * denom * denom);

        double spawnLatDeg = spec.Latitude + (dNorthM / rho) / DeterministicMath.DegToRad;
        double lonScale = DeterministicMath.Max(1.0, nu * DeterministicMath.Abs(cosLat));
        double spawnLonDeg = RegionalZoneRegistry.WrapLonDeg(
            spec.Longitude + (dEastM / lonScale) / DeterministicMath.DegToRad);
        return (spawnLatDeg, spawnLonDeg);
    }

    /// <summary>
    /// Resolves an airfield strictly in WGS84 ECEF and true-ENU heading space without
    /// applying any regional UTM projection (used for wide-span Pacific regions on <c>earth-globe</c>).
    /// </summary>
    public static AirfieldPlacementSpec ResolveGeodeticOnly(AirfieldSpec spec)
    {
        double latRad = spec.Latitude * DeterministicMath.DegToRad;
        double lonRad = spec.Longitude * DeterministicMath.DegToRad;
        double hdgRad = spec.HeadingDeg * DeterministicMath.DegToRad;
        double fwdE = DeterministicMath.Sin(hdgRad);
        double fwdN = DeterministicMath.Cos(hdgRad);
        double rightE = fwdN;
        double rightN = -fwdE;

        double halfL = spec.LengthMeters * 0.5;
        double halfW = spec.WidthMeters * 0.5;
        double clearHalfLen = halfL + ClearCorridorEnds;
        double clearHalfWid = DeterministicMath.Max(ClearCorridorHalfWidth, halfW + 90.0);
        double clearBoundE = DeterministicMath.Abs(fwdE) * clearHalfLen + DeterministicMath.Abs(rightE) * clearHalfWid;
        double clearBoundN = DeterministicMath.Abs(fwdN) * clearHalfLen + DeterministicMath.Abs(rightN) * clearHalfWid;
        double stripHalfLen = halfL + ShoulderMeters;
        double stripHalfWid = halfW + ShoulderMeters;
        double stripBoundE = DeterministicMath.Abs(fwdE) * stripHalfLen + DeterministicMath.Abs(rightE) * stripHalfWid;
        double stripBoundN = DeterministicMath.Abs(fwdN) * stripHalfLen + DeterministicMath.Abs(rightN) * stripHalfWid;

        double spawnOffset = -halfL + AirfieldPlacementSpec.SpawnAlongMeters;
        Wgs84Projection.Ecef ecef = Wgs84Projection.ToEcef(latRad, lonRad, 0.0);
        string activeOperator = spec.Operators is { Length: > 0 } ? spec.Operators[0] : "";

        return new AirfieldPlacementSpec(
            Id: spec.Id,
            ProfileId: spec.ProfileId,
            CenterEast: 0.0,
            CenterNorth: 0.0,
            GridHeadingRad: hdgRad,
            FwdE: fwdE,
            FwdN: fwdN,
            RightE: rightE,
            RightN: rightN,
            LengthMeters: spec.LengthMeters,
            WidthMeters: spec.WidthMeters,
            HalfWidthMeters: halfW,
            ClearBoundingHalfEast: clearBoundE,
            ClearBoundingHalfNorth: clearBoundN,
            StripBoundingHalfEast: stripBoundE,
            StripBoundingHalfNorth: stripBoundN,
            SpawnEast: fwdE * spawnOffset,
            SpawnNorth: fwdN * spawnOffset,
            EcefX: ecef.X,
            EcefY: ecef.Y,
            EcefZ: ecef.Z,
            Latitude: spec.Latitude,
            Longitude: spec.Longitude,
            TrueHeadingDeg: spec.HeadingDeg,
            IsDefault: spec.IsDefault,
            SecondaryRunways: null,
            Tier: spec.Tier,
            Region: spec.Region,
            ActiveOperator: activeOperator);
    }

    public AirfieldPlacementSpec[] ResolveAllForTheatre(
        string? theatreId,
        double originEasting,
        double originNorthing,
        string? crs)
    {
        if (string.Equals(theatreId, EarthGlobeTheatreId, StringComparison.OrdinalIgnoreCase)
            || string.Equals(theatreId, PacificTheatreId, StringComparison.OrdinalIgnoreCase)
            || string.Equals(crs?.Trim(), Wgs84Crs, StringComparison.OrdinalIgnoreCase))
        {
            return ResolveAllGlobal();
        }

        if (!string.Equals(crs?.Trim(), SolomonsCrs, StringComparison.OrdinalIgnoreCase))
        {
            return ResolveAll(originEasting, originNorthing);
        }

        var resolved = new AirfieldPlacementSpec[_specs.Length];
        for (int i = 0; i < _specs.Length; i++)
        {
            resolved[i] = ResolveForProjection(_specs[i], originEasting, originNorthing, SolomonsCentralMeridianRad, SolomonsFalseNorthing);
        }

        return resolved;
    }

    public static AirfieldPlacementSpec ResolveForSolomons(
        AirfieldSpec spec,
        double originEasting = DefaultSolomonsOriginEasting,
        double originNorthing = DefaultSolomonsOriginNorthing) =>
        ResolveForProjection(spec, originEasting, originNorthing, SolomonsCentralMeridianRad, SolomonsFalseNorthing);

    public static (double East, double North, double ConvergenceRad) ProjectToCrs(
        double latDeg, double lonDeg, string? crs)
    {
        double latRad = latDeg * DeterministicMath.DegToRad;
        double lonRad = lonDeg * DeterministicMath.DegToRad;
        if (string.Equals(crs?.Trim(), SolomonsCrs, StringComparison.OrdinalIgnoreCase))
        {
            return ProjectTransverseMercator(latRad, lonRad, SolomonsCentralMeridianRad, SolomonsFalseNorthing);
        }

        Wgs84Projection.Utm utm = Wgs84Projection.Project(latRad, lonRad);
        return (utm.East, utm.North, utm.Convergence);
    }

    public static (double LatitudeDeg, double LongitudeDeg) LocalGridToGeodeticDegreesForCrs(
        double east,
        double north,
        double originEasting,
        double originNorthing,
        string? crs)
    {
        if (!string.Equals(crs?.Trim(), SolomonsCrs, StringComparison.OrdinalIgnoreCase))
        {
            return LocalGridToGeodeticDegrees(east, north, originEasting, originNorthing);
        }

        return UnprojectTransverseMercatorToDegrees(
            originEasting + east, originNorthing + north, SolomonsCentralMeridianRad, SolomonsFalseNorthing);
    }

    private static AirfieldPlacementSpec ResolveForProjection(
        AirfieldSpec spec,
        double originEasting,
        double originNorthing,
        double centralMeridianRad,
        double falseNorthing)
    {
        double latRad = spec.Latitude * DeterministicMath.DegToRad;
        double lonRad = spec.Longitude * DeterministicMath.DegToRad;
        (double east, double north, double convergence) = ProjectTransverseMercator(
            latRad, lonRad, centralMeridianRad, falseNorthing);
        double centerEast = east - originEasting;
        double centerNorth = north - originNorthing;
        double gridHeadingRad = spec.HeadingDeg * DeterministicMath.DegToRad - convergence;
        double fwdE = DeterministicMath.Sin(gridHeadingRad);
        double fwdN = DeterministicMath.Cos(gridHeadingRad);
        double rightE = fwdN;
        double rightN = -fwdE;

        double halfL = spec.LengthMeters * 0.5;
        double halfW = spec.WidthMeters * 0.5;
        double clearHalfLen = halfL + ClearCorridorEnds;
        double clearHalfWid = System.Math.Max(ClearCorridorHalfWidth, halfW + 90.0);
        double clearBoundE = System.Math.Abs(fwdE) * clearHalfLen + System.Math.Abs(rightE) * clearHalfWid;
        double clearBoundN = System.Math.Abs(fwdN) * clearHalfLen + System.Math.Abs(rightN) * clearHalfWid;
        double stripHalfLen = halfL + ShoulderMeters;
        double stripHalfWid = halfW + ShoulderMeters;
        double stripBoundE = System.Math.Abs(fwdE) * stripHalfLen + System.Math.Abs(rightE) * stripHalfWid;
        double stripBoundN = System.Math.Abs(fwdN) * stripHalfLen + System.Math.Abs(rightN) * stripHalfWid;

        double spawnOffset = -halfL + AirfieldPlacementSpec.SpawnAlongMeters;
        double spawnEast = centerEast + fwdE * spawnOffset;
        double spawnNorth = centerNorth + fwdN * spawnOffset;
        Wgs84Projection.Ecef ecef = Wgs84Projection.ToEcef(latRad, lonRad, 0.0);

        AirfieldRunwayPlacement[]? secondaries = null;
        if (spec.Runways is { Length: > 1 } runways)
        {
            secondaries = new AirfieldRunwayPlacement[runways.Length - 1];
            for (int i = 1; i < runways.Length; i++)
            {
                AirfieldRunwaySpec r = runways[i];
                double rLat = r.Latitude * DeterministicMath.DegToRad;
                double rLon = r.Longitude * DeterministicMath.DegToRad;
                (double rE, double rN, double rConv) = ProjectTransverseMercator(
                    rLat, rLon, centralMeridianRad, falseNorthing);
                double rcE = rE - originEasting;
                double rcN = rN - originNorthing;
                double rHdg = r.HeadingDeg * DeterministicMath.DegToRad - rConv;
                double rFwdE = DeterministicMath.Sin(rHdg);
                double rFwdN = DeterministicMath.Cos(rHdg);
                double rRightE = rFwdN;
                double rRightN = -rFwdE;
                double rHalfL = r.LengthMeters * 0.5;
                double rHalfW = r.WidthMeters * 0.5;
                double rClearL = rHalfL + ClearCorridorEnds;
                double rClearW = System.Math.Max(ClearCorridorHalfWidth, rHalfW + 90.0);
                double rStripL = rHalfL + ShoulderMeters;
                double rStripW = rHalfW + ShoulderMeters;
                double rSpawnOff = -rHalfL + AirfieldPlacementSpec.SpawnAlongMeters;
                secondaries[i - 1] = new AirfieldRunwayPlacement(
                    Id: r.Id,
                    CenterEast: rcE,
                    CenterNorth: rcN,
                    GridHeadingRad: rHdg,
                    FwdE: rFwdE,
                    FwdN: rFwdN,
                    RightE: rRightE,
                    RightN: rRightN,
                    LengthMeters: r.LengthMeters,
                    WidthMeters: r.WidthMeters,
                    HalfWidthMeters: rHalfW,
                    ClearBoundingHalfEast: System.Math.Abs(rFwdE) * rClearL + System.Math.Abs(rRightE) * rClearW,
                    ClearBoundingHalfNorth: System.Math.Abs(rFwdN) * rClearL + System.Math.Abs(rRightN) * rClearW,
                    StripBoundingHalfEast: System.Math.Abs(rFwdE) * rStripL + System.Math.Abs(rRightE) * rStripW,
                    StripBoundingHalfNorth: System.Math.Abs(rFwdN) * rStripL + System.Math.Abs(rRightN) * rStripW,
                    SpawnEast: rcE + rFwdE * rSpawnOff,
                    SpawnNorth: rcN + rFwdN * rSpawnOff,
                    TrueHeadingDeg: r.HeadingDeg,
                    SurfaceOverride: r.SurfaceOverride,
                    IsDefault: false);
            }
        }

        string activeOperator = spec.Operators is { Length: > 0 } ? spec.Operators[0] : "";
        return new AirfieldPlacementSpec(
            Id: spec.Id,
            ProfileId: spec.ProfileId,
            CenterEast: centerEast,
            CenterNorth: centerNorth,
            GridHeadingRad: gridHeadingRad,
            FwdE: fwdE,
            FwdN: fwdN,
            RightE: rightE,
            RightN: rightN,
            LengthMeters: spec.LengthMeters,
            WidthMeters: spec.WidthMeters,
            HalfWidthMeters: halfW,
            ClearBoundingHalfEast: clearBoundE,
            ClearBoundingHalfNorth: clearBoundN,
            StripBoundingHalfEast: stripBoundE,
            StripBoundingHalfNorth: stripBoundN,
            SpawnEast: spawnEast,
            SpawnNorth: spawnNorth,
            EcefX: ecef.X,
            EcefY: ecef.Y,
            EcefZ: ecef.Z,
            Latitude: spec.Latitude,
            Longitude: spec.Longitude,
            TrueHeadingDeg: spec.HeadingDeg,
            IsDefault: spec.IsDefault,
            SecondaryRunways: secondaries,
            Tier: spec.Tier,
            Region: spec.Region,
            ActiveOperator: activeOperator);
    }

    private static (double East, double North, double Convergence) ProjectTransverseMercator(
        double latRad, double lonRad, double centralMeridianRad, double falseNorthing)
    {
        // Shift longitude into zone-30-equivalent delta so we reuse Wgs84Projection's exact
        // sixth-order Krüger series without duplicating transcendental coefficients.
        const double zone30Meridian = -3.0 * DeterministicMath.DegToRad;
        double shiftedLon = zone30Meridian + (lonRad - centralMeridianRad);
        Wgs84Projection.Utm u = Wgs84Projection.Project(latRad, shiftedLon);
        return (u.East, u.North + falseNorthing, u.Convergence);
    }

    private static (double LatitudeDeg, double LongitudeDeg) UnprojectTransverseMercatorToDegrees(
        double east, double north, double centralMeridianRad, double falseNorthing)
    {
        const double zone30MeridianDeg = -3.0;
        (double latDeg, double shiftedLonDeg) = Wgs84Projection.UnprojectToDegrees(east, north - falseNorthing);
        double lonDeg = shiftedLonDeg - zone30MeridianDeg + centralMeridianRad / DeterministicMath.DegToRad;
        while (lonDeg > 180.0) lonDeg -= 360.0;
        while (lonDeg < -180.0) lonDeg += 360.0;
        return (latDeg, lonDeg);
    }

    public const double UniversalAnchorAirfieldRadiusMeters = 450_000.0;
    private const double UniversalParkedCoordMeters = 1_000_000_000.0;

    /// <summary>
    /// Projects a globally resolved airfield onto the active universal WGS84 tangent anchor
    /// (zero UTM calls, deterministic double math). Returns <see langword="false"/> if the
    /// airfield lies on the back hemisphere or outside <paramref name="maxTangentDistanceMeters"/>.
    /// </summary>
    public static bool TryProjectOntoUniversalAnchor(
        in AirfieldPlacementSpec spec,
        GlobeTangentAnchor anchor,
        AirfieldSpec? rawSpec,
        out AirfieldPlacementSpec projected,
        double maxTangentDistanceMeters = UniversalAnchorAirfieldRadiusMeters)
    {
        if (!TryProjectRunwayToUniversalAnchor(
                spec.Latitude, spec.Longitude, spec.TrueHeadingDeg,
                spec.LengthMeters, spec.WidthMeters, anchor, maxTangentDistanceMeters,
                out double centerEast, out double centerNorth, out double gridHeadingRad,
                out double fwdE, out double fwdN, out double rightE, out double rightN,
                out double clearBoundE, out double clearBoundN,
                out double stripBoundE, out double stripBoundN,
                out double spawnEast, out double spawnNorth))
        {
            projected = default;
            return false;
        }

        AirfieldRunwayPlacement[]? secondaries = null;
        if (rawSpec?.Runways is { Length: > 1 } rawRunways)
        {
            var secList = new List<AirfieldRunwayPlacement>(rawRunways.Length - 1);
            for (int i = 1; i < rawRunways.Length; i++)
            {
                AirfieldRunwaySpec r = rawRunways[i];
                if (!TryProjectRunwayToUniversalAnchor(
                        r.Latitude, r.Longitude, r.HeadingDeg,
                        r.LengthMeters, r.WidthMeters, anchor, maxTangentDistanceMeters,
                        out double rcE, out double rcN, out double rHdg,
                        out double rFwdE, out double rFwdN, out double rRightE, out double rRightN,
                        out double rClearE, out double rClearN,
                        out double rStripE, out double rStripN,
                        out double rSpawnE, out double rSpawnN))
                {
                    continue;
                }

                secList.Add(new AirfieldRunwayPlacement(
                    Id: r.Id,
                    CenterEast: rcE,
                    CenterNorth: rcN,
                    GridHeadingRad: rHdg,
                    FwdE: rFwdE,
                    FwdN: rFwdN,
                    RightE: rRightE,
                    RightN: rRightN,
                    LengthMeters: r.LengthMeters,
                    WidthMeters: r.WidthMeters,
                    HalfWidthMeters: r.WidthMeters * 0.5,
                    ClearBoundingHalfEast: rClearE,
                    ClearBoundingHalfNorth: rClearN,
                    StripBoundingHalfEast: rStripE,
                    StripBoundingHalfNorth: rStripN,
                    SpawnEast: rSpawnE,
                    SpawnNorth: rSpawnN,
                    TrueHeadingDeg: r.HeadingDeg,
                    SurfaceOverride: r.SurfaceOverride,
                    IsDefault: false));
            }

            if (secList.Count > 0)
            {
                secondaries = secList.ToArray();
            }
        }

        projected = spec with
        {
            CenterEast = centerEast,
            CenterNorth = centerNorth,
            GridHeadingRad = gridHeadingRad,
            FwdE = fwdE,
            FwdN = fwdN,
            RightE = rightE,
            RightN = rightN,
            ClearBoundingHalfEast = clearBoundE,
            ClearBoundingHalfNorth = clearBoundN,
            StripBoundingHalfEast = stripBoundE,
            StripBoundingHalfNorth = stripBoundN,
            SpawnEast = spawnEast,
            SpawnNorth = spawnNorth,
            SecondaryRunways = secondaries,
        };
        return true;
    }

    /// <summary>
    /// Projects every globally resolved airfield against <paramref name="anchor"/>:
    /// <list type="bullet">
    ///   <item><paramref name="registered"/> keeps all global airfields (preserving WGS84
    ///         lat/lon/ECEF for charts and ECEF streaming), with nearby strips placed in the
    ///         active tangent frame and distant strips parked outside the ±512 km window so flat
    ///         spatial queries never false-positive.</item>
    ///   <item><paramref name="localGraded"/> contains only the strips inside
    ///         <paramref name="maxTangentDistanceMeters"/> for runway ground grading.</item>
    /// </list>
    /// </summary>
    public static void ProjectAllForUniversalAnchor(
        AirfieldPlacementSpec[] globalSpecs,
        AirfieldCatalog? catalog,
        GlobeTangentAnchor anchor,
        out AirfieldPlacementSpec[] registered,
        out AirfieldPlacementSpec[] localGraded,
        double maxTangentDistanceMeters = UniversalAnchorAirfieldRadiusMeters)
    {
        if (globalSpecs is null || globalSpecs.Length == 0)
        {
            registered = Array.Empty<AirfieldPlacementSpec>();
            localGraded = Array.Empty<AirfieldPlacementSpec>();
            return;
        }

        registered = new AirfieldPlacementSpec[globalSpecs.Length];
        var local = new List<AirfieldPlacementSpec>(32);
        for (int i = 0; i < globalSpecs.Length; i++)
        {
            AirfieldPlacementSpec spec = globalSpecs[i];
            AirfieldSpec? rawSpec = catalog?.FindById(spec.Id);
            if (TryProjectOntoUniversalAnchor(in spec, anchor, rawSpec, out AirfieldPlacementSpec proj, maxTangentDistanceMeters))
            {
                registered[i] = proj;
                local.Add(proj);
            }
            else
            {
                registered[i] = spec with
                {
                    CenterEast = UniversalParkedCoordMeters,
                    CenterNorth = UniversalParkedCoordMeters,
                    SpawnEast = UniversalParkedCoordMeters,
                    SpawnNorth = UniversalParkedCoordMeters,
                    SecondaryRunways = null,
                };
            }
        }

        localGraded = local.Count > 0 ? local.ToArray() : Array.Empty<AirfieldPlacementSpec>();
    }

    private static bool TryProjectRunwayToUniversalAnchor(
        double latDeg,
        double lonDeg,
        double trueHeadingDeg,
        double lengthMeters,
        double widthMeters,
        GlobeTangentAnchor anchor,
        double maxTangentDistanceMeters,
        out double centerEast,
        out double centerNorth,
        out double gridHeadingRad,
        out double fwdE,
        out double fwdN,
        out double rightE,
        out double rightN,
        out double clearBoundE,
        out double clearBoundN,
        out double stripBoundE,
        out double stripBoundN,
        out double spawnEast,
        out double spawnNorth)
    {
        double latRad = latDeg * DeterministicMath.DegToRad;
        double lonRad = lonDeg * DeterministicMath.DegToRad;
        if (!anchor.TryProjectGeodetic(latRad, lonRad, out centerEast, out centerNorth)
            || DeterministicMath.Abs(centerEast) > maxTangentDistanceMeters
            || DeterministicMath.Abs(centerNorth) > maxTangentDistanceMeters)
        {
            centerEast = 0.0;
            centerNorth = 0.0;
            gridHeadingRad = 0.0;
            fwdE = 0.0;
            fwdN = 1.0;
            rightE = 1.0;
            rightN = 0.0;
            clearBoundE = 0.0;
            clearBoundN = 0.0;
            stripBoundE = 0.0;
            stripBoundN = 0.0;
            spawnEast = 0.0;
            spawnNorth = 0.0;
            return false;
        }

        // Project a +100 m geodetic step along the runway's true heading onto the tangent plane
        // so runway azimuth stays exact even hundreds of km from the anchor at high latitudes.
        double hdgRad = trueHeadingDeg * DeterministicMath.DegToRad;
        double sinH = DeterministicMath.Sin(hdgRad);
        double cosH = DeterministicMath.Cos(hdgRad);
        const double probeMeters = 100.0;
        double sinLat = DeterministicMath.Sin(latRad);
        double cosLat = DeterministicMath.Cos(latRad);
        double denom = DeterministicMath.Sqrt(1.0 - Wgs84EccentricitySq * sinLat * sinLat);
        double nu = Wgs84SemiMajorAxisM / denom;
        double rho = Wgs84SemiMajorAxisM * (1.0 - Wgs84EccentricitySq) / (denom * denom * denom);
        double probeLatRad = DeterministicMath.Clamp(
            latRad + (probeMeters * cosH) / rho,
            -DeterministicMath.HalfPi + 1e-6,
            DeterministicMath.HalfPi - 1e-6);
        double lonDenom = DeterministicMath.Max(1.0, nu * DeterministicMath.Abs(cosLat));
        double probeLonRad = GlobeTangentAnchor.WrapLonRad(lonRad + (probeMeters * sinH) / lonDenom);

        if (anchor.TryProjectGeodetic(probeLatRad, probeLonRad, out double probeE, out double probeN))
        {
            double dE = probeE - centerEast;
            double dN = probeN - centerNorth;
            double len = DeterministicMath.Sqrt(dE * dE + dN * dN);
            if (len > 1e-3)
            {
                fwdE = dE / len;
                fwdN = dN / len;
                gridHeadingRad = DeterministicMath.Atan2(fwdE, fwdN);
            }
            else
            {
                fwdE = sinH;
                fwdN = cosH;
                gridHeadingRad = hdgRad;
            }
        }
        else
        {
            fwdE = sinH;
            fwdN = cosH;
            gridHeadingRad = hdgRad;
        }

        rightE = fwdN;
        rightN = -fwdE;
        double halfL = lengthMeters * 0.5;
        double halfW = widthMeters * 0.5;
        double clearHalfLen = halfL + ClearCorridorEnds;
        double clearHalfWid = DeterministicMath.Max(ClearCorridorHalfWidth, halfW + 90.0);
        clearBoundE = DeterministicMath.Abs(fwdE) * clearHalfLen + DeterministicMath.Abs(rightE) * clearHalfWid;
        clearBoundN = DeterministicMath.Abs(fwdN) * clearHalfLen + DeterministicMath.Abs(rightN) * clearHalfWid;
        double stripHalfLen = halfL + ShoulderMeters;
        double stripHalfWid = halfW + ShoulderMeters;
        stripBoundE = DeterministicMath.Abs(fwdE) * stripHalfLen + DeterministicMath.Abs(rightE) * stripHalfWid;
        stripBoundN = DeterministicMath.Abs(fwdN) * stripHalfLen + DeterministicMath.Abs(rightN) * stripHalfWid;
        double spawnOffset = -halfL + AirfieldPlacementSpec.SpawnAlongMeters;
        spawnEast = centerEast + fwdE * spawnOffset;
        spawnNorth = centerNorth + fwdN * spawnOffset;
        return true;
    }
}
