using System;
using System.Collections.Generic;
using System.Text.Json;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.World;

/// <summary>
/// Data-driven definition of one runway strip on a single- or multi-runway
/// 1940–1945 airfield (ADR-0022).
/// </summary>
public sealed record AirfieldRunwaySpec(
    string Id,
    double Latitude,
    double Longitude,
    double HeadingDeg,
    double LengthMeters = 1200.0,
    double WidthMeters = 44.0,
    string? SurfaceOverride = null,
    double? ExactLocalEast = null,
    double? ExactLocalNorth = null,
    double? ExactGridHeadingDeg = null);

/// <summary>
/// Historical operator and surface/profile transition window within 1940–1945 (ADR-0022).
/// </summary>
public sealed record AirfieldPeriodSpec(
    MissionDate From,
    MissionDate To,
    string Operator,
    string? ProfileId = null,
    string? Role = null);

/// <summary>
/// Data-driven definition of a single- or multi-runway 1940–1945 military airfield loaded from
/// <c>game/assets/airfields/airfields.json</c>. Pure engine-free data.
/// </summary>
public sealed record AirfieldSpec(
    string Id,
    string Name,
    string Country,
    string ProfileId,
    double Latitude,
    double Longitude,
    double HeadingDeg,
    double LengthMeters = 1200.0,
    double WidthMeters = 44.0,
    bool IsDefault = false,
    double? ExactLocalEast = null,
    double? ExactLocalNorth = null,
    double? ExactGridHeadingDeg = null,
    string Source = "",
    AirfieldRunwaySpec[]? Runways = null,
    MissionDate? ActiveFrom = null,
    MissionDate? ActiveTo = null,
    AirfieldPeriodSpec[]? Periods = null,
    string[]? Operators = null,
    int Tier = 1,
    string Region = "",
    string ClusterId = "",
    bool GeodeticDetail = true);

/// <summary>
/// Resolved geometry for one individual runway strip in local theatre ENU metres (ADR-0022).
/// Value-type struct so physics and streaming loops allocate zero bytes.
/// </summary>
public readonly record struct AirfieldRunwayPlacement(
    string Id,
    double CenterEast,
    double CenterNorth,
    double GridHeadingRad,
    double FwdE,
    double FwdN,
    double RightE,
    double RightN,
    double LengthMeters,
    double WidthMeters,
    double HalfWidthMeters,
    double ClearBoundingHalfEast,
    double ClearBoundingHalfNorth,
    double StripBoundingHalfEast,
    double StripBoundingHalfNorth,
    double SpawnEast,
    double SpawnNorth,
    double TrueHeadingDeg,
    string? SurfaceOverride,
    bool IsDefault);

/// <summary>
/// Resolved airfield geometry in both extended UTM Zone 30N local theatre metres
/// (flat &amp; grid surface queries) and WGS84 ECEF metres (round-Earth <c>--globe</c> queries).
/// Value-type struct so physics and streaming loops allocate zero bytes.
/// </summary>
public readonly record struct AirfieldPlacementSpec(
    string Id,
    string ProfileId,
    double CenterEast,
    double CenterNorth,
    double GridHeadingRad,
    double FwdE,
    double FwdN,
    double RightE,
    double RightN,
    double LengthMeters,
    double WidthMeters,
    double HalfWidthMeters,
    double ClearBoundingHalfEast,
    double ClearBoundingHalfNorth,
    double StripBoundingHalfEast,
    double StripBoundingHalfNorth,
    double SpawnEast,
    double SpawnNorth,
    double EcefX,
    double EcefY,
    double EcefZ,
    double Latitude,
    double Longitude,
    double TrueHeadingDeg,
    bool IsDefault,
    AirfieldRunwayPlacement[]? SecondaryRunways = null,
    int Tier = 1,
    string Region = "",
    string ActiveOperator = "")
{
    public const double SpawnAlongMeters = 120.0;

    public int RunwayCount => 1 + (SecondaryRunways?.Length ?? 0);

    public AirfieldRunwayPlacement PrimaryRunway => new(
        Id: Id,
        CenterEast: CenterEast,
        CenterNorth: CenterNorth,
        GridHeadingRad: GridHeadingRad,
        FwdE: FwdE,
        FwdN: FwdN,
        RightE: RightE,
        RightN: RightN,
        LengthMeters: LengthMeters,
        WidthMeters: WidthMeters,
        HalfWidthMeters: HalfWidthMeters,
        ClearBoundingHalfEast: ClearBoundingHalfEast,
        ClearBoundingHalfNorth: ClearBoundingHalfNorth,
        StripBoundingHalfEast: StripBoundingHalfEast,
        StripBoundingHalfNorth: StripBoundingHalfNorth,
        SpawnEast: SpawnEast,
        SpawnNorth: SpawnNorth,
        TrueHeadingDeg: TrueHeadingDeg,
        SurfaceOverride: null,
        IsDefault: IsDefault);

    public AirfieldRunwayPlacement GetRunway(int runwayIndex)
    {
        if (runwayIndex <= 0 || SecondaryRunways is null)
        {
            return PrimaryRunway;
        }

        return SecondaryRunways[runwayIndex - 1];
    }
}

/// <summary>
/// Pure engine-free helper evaluating 1940–1945 mission-date timespan availability
/// (<see cref="AirfieldSpec.ActiveFrom"/> / <see cref="AirfieldSpec.ActiveTo"/> /
/// <see cref="AirfieldSpec.Periods"/>) with zero allocations.
/// </summary>
public static class AirfieldAvailability
{
    public static bool IsActiveOn(
        AirfieldSpec spec,
        MissionDate date,
        out string resolvedProfileId,
        out string resolvedOperator)
    {
        resolvedProfileId = spec.ProfileId;
        resolvedOperator = spec.Operators is { Length: > 0 } ? spec.Operators[0] : "";

        if (spec.ActiveFrom is { } from && date < from)
        {
            return false;
        }

        if (spec.ActiveTo is { } to && date > to)
        {
            return false;
        }

        if (spec.Periods is { Length: > 0 } periods)
        {
            for (int i = 0; i < periods.Length; i++)
            {
                AirfieldPeriodSpec p = periods[i];
                if (date >= p.From && date <= p.To)
                {
                    if (!string.IsNullOrWhiteSpace(p.ProfileId))
                    {
                        resolvedProfileId = p.ProfileId;
                    }

                    if (!string.IsNullOrWhiteSpace(p.Operator))
                    {
                        resolvedOperator = p.Operator;
                    }
                }
            }
        }

        return true;
    }
}

/// <summary>
/// Pure engine-free airfield roster loader, coordinate resolver (flat UTM Zone 30N +
/// round-Earth WGS84 ECEF), mission-date availability filter, and zero-allocation
/// surface/clear-zone query engine.
/// </summary>
public sealed partial class AirfieldCatalog
{
    public const double DefaultEuropeOriginEasting = 691506.364;
    public const double DefaultEuropeOriginNorthing = 5455241.9;
    public const double DefaultLengthMeters = 1200.0;
    public const double DefaultWidthMeters = 44.0;
    public const double ClearCorridorHalfWidth = 130.0;
    public const double ClearCorridorEnds = 550.0;
    public const double GroundOffset = 1.0;
    public const double ShoulderMeters = 22.0;

    /// <summary>
    /// Exact legacy Normandy ALG specification at local ENU (700, 5900), heading 0° (grid North),
    /// 1200 x 44 m, preserving every existing take-off golden and test hash bit-for-bit.
    /// </summary>
    public static readonly AirfieldSpec DefaultNormandySpec = new(
        Id: "airfield",
        Name: "Normandy — Carpiquet Airfield (ALG)",
        Country: "France",
        ProfileId: "normandy-alg",
        Latitude: 49.272798,
        Longitude: -0.357540,
        HeadingDeg: 0.0,
        LengthMeters: DefaultLengthMeters,
        WidthMeters: DefaultWidthMeters,
        IsDefault: true,
        ExactLocalEast: 700.0,
        ExactLocalNorth: 5900.0,
        ExactGridHeadingDeg: 0.0,
        Source: "Legacy Normandy reference strip (UTM 30N local 700, 5900)");

    public static readonly AirfieldPlacementSpec DefaultNormandyPlacement =
        Resolve(DefaultNormandySpec, DefaultEuropeOriginEasting, DefaultEuropeOriginNorthing);

    private readonly AirfieldSpec[] _specs;
    private readonly Dictionary<string, int> _indexById;

    public AirfieldCatalog(IEnumerable<AirfieldSpec> specs)
    {
        var list = new List<AirfieldSpec>();
        var indexById = new Dictionary<string, int>(StringComparer.OrdinalIgnoreCase);
        foreach (AirfieldSpec spec in specs)
        {
            if (string.IsNullOrWhiteSpace(spec.Id))
            {
                throw new JsonException("airfields.json airfield entry missing id");
            }

            if (indexById.ContainsKey(spec.Id))
            {
                throw new JsonException($"Duplicate airfield id '{spec.Id}' in airfields.json");
            }

            indexById[spec.Id] = list.Count;
            list.Add(spec);
        }

        if (list.Count == 0)
        {
            indexById[DefaultNormandySpec.Id] = 0;
            list.Add(DefaultNormandySpec);
        }

        _specs = list.ToArray();
        _indexById = indexById;
    }

    public static AirfieldCatalog Fallback => new(new[] { DefaultNormandySpec });

    public IReadOnlyList<AirfieldSpec> Specs => _specs;

    public AirfieldSpec? FindById(string? id)
    {
        if (string.IsNullOrWhiteSpace(id))
        {
            return null;
        }

        return _indexById.TryGetValue(id.Trim(), out int idx) ? _specs[idx] : null;
    }

    /// <summary>
    /// Returns a catalog containing only airfields active on <paramref name="missionDate"/>
    /// with period-resolved <see cref="AirfieldSpec.ProfileId"/> and active operator metadata.
    /// When <paramref name="missionDate"/> is <c>null</c> (sandbox), returns <c>this</c>.
    /// </summary>
    public AirfieldCatalog FilterForDate(MissionDate? missionDate)
    {
        if (missionDate is not { } date)
        {
            return this;
        }

        var active = new List<AirfieldSpec>(_specs.Length);
        for (int i = 0; i < _specs.Length; i++)
        {
            AirfieldSpec spec = _specs[i];
            if (!AirfieldAvailability.IsActiveOn(spec, date, out string profileId, out string op))
            {
                continue;
            }

            if (!string.Equals(profileId, spec.ProfileId, StringComparison.OrdinalIgnoreCase)
                || (op.Length > 0 && (spec.Operators is null || spec.Operators.Length == 0 || spec.Operators[0] != op)))
            {
                spec = spec with
                {
                    ProfileId = profileId,
                    Operators = op.Length > 0 ? new[] { op } : spec.Operators,
                };
            }

            active.Add(spec);
        }

        return active.Count > 0 ? new AirfieldCatalog(active) : Fallback;
    }

    public AirfieldPlacementSpec[] ResolveAll(
        double originEasting = DefaultEuropeOriginEasting,
        double originNorthing = DefaultEuropeOriginNorthing)
    {
        var resolved = new AirfieldPlacementSpec[_specs.Length];
        for (int i = 0; i < _specs.Length; i++)
        {
            resolved[i] = Resolve(_specs[i], originEasting, originNorthing);
        }

        return resolved;
    }

    public static AirfieldCatalog Load(string json)
    {
        using JsonDocument doc = JsonDocument.Parse(json);
        JsonElement root = doc.RootElement;

        if (!root.TryGetProperty("airfields", out JsonElement arr) || arr.ValueKind != JsonValueKind.Array)
        {
            return Fallback;
        }

        var specs = new List<AirfieldSpec>(arr.GetArrayLength());
        foreach (JsonElement item in arr.EnumerateArray())
        {
            string id = item.GetProperty("id").GetString()
                ?? throw new JsonException("airfield entry missing id");
            string name = item.TryGetProperty("name", out JsonElement nEl) ? nEl.GetString() ?? id : id;
            string country = item.TryGetProperty("country", out JsonElement cEl) ? cEl.GetString() ?? "" : "";
            string profileId = item.TryGetProperty("profile", out JsonElement pEl)
                ? pEl.GetString() ?? "normandy-alg"
                : "normandy-alg";

            AirfieldRunwaySpec[]? runways = ParseRunways(id, item);

            double lat = item.TryGetProperty("lat", out JsonElement latEl)
                ? latEl.GetDouble()
                : runways is { Length: > 0 } ? runways[0].Latitude
                    : throw new JsonException($"Airfield '{id}' missing lat.");
            double lon = item.TryGetProperty("lon", out JsonElement lonEl)
                ? lonEl.GetDouble()
                : runways is { Length: > 0 } ? runways[0].Longitude
                    : throw new JsonException($"Airfield '{id}' missing lon.");
            ValidateLatLon(id, lat, lon);

            double headingDeg = item.TryGetProperty("headingDeg", out JsonElement hdgEl)
                ? hdgEl.GetDouble()
                : runways is { Length: > 0 } ? runways[0].HeadingDeg
                    : throw new JsonException($"Airfield '{id}' missing headingDeg.");
            if (!double.IsFinite(headingDeg))
            {
                throw new JsonException($"Airfield '{id}' has non-finite headingDeg.");
            }

            headingDeg = NormalizeDegrees(headingDeg);
            double lengthM = item.TryGetProperty("lengthMeters", out JsonElement lEl)
                ? lEl.GetDouble()
                : runways is { Length: > 0 } ? runways[0].LengthMeters : DefaultLengthMeters;
            double widthM = item.TryGetProperty("widthMeters", out JsonElement wEl)
                ? wEl.GetDouble()
                : runways is { Length: > 0 } ? runways[0].WidthMeters : DefaultWidthMeters;
            ValidateDimensions(id, lengthM, widthM);

            bool isDefault = item.TryGetProperty("isDefault", out JsonElement defEl) && defEl.GetBoolean();
            double? exactEast = item.TryGetProperty("exactLocalEast", out JsonElement eeEl)
                ? eeEl.GetDouble()
                : null;
            double? exactNorth = item.TryGetProperty("exactLocalNorth", out JsonElement enEl)
                ? enEl.GetDouble()
                : null;
            double? exactGridHeading = item.TryGetProperty("exactGridHeadingDeg", out JsonElement egEl)
                ? egEl.GetDouble()
                : null;
            string source = item.TryGetProperty("source", out JsonElement sEl)
                ? sEl.GetString() ?? ""
                : "";

            MissionDate? activeFrom = ParseOptionalDate(id, item, "activeFrom", isUpperBound: false);
            MissionDate? activeTo = ParseOptionalDate(id, item, "activeTo", isUpperBound: true);
            if (activeFrom is { } af && activeTo is { } at && af > at)
            {
                throw new JsonException($"Airfield '{id}' has activeFrom ({af}) > activeTo ({at}).");
            }

            AirfieldPeriodSpec[]? periods = ParsePeriods(id, item);
            string[]? operators = ParseStringArray(item, "operators");
            int tier = item.TryGetProperty("tier", out JsonElement tierEl) ? tierEl.GetInt32() : 1;
            string region = item.TryGetProperty("region", out JsonElement regEl) ? regEl.GetString() ?? "" : "";
            string clusterId = item.TryGetProperty("clusterId", out JsonElement clEl) ? clEl.GetString() ?? "" : "";
            bool geodeticDetail = !item.TryGetProperty("geodeticDetail", out JsonElement gdEl) || gdEl.GetBoolean();

            specs.Add(new AirfieldSpec(
                id, name, country, profileId, lat, lon, headingDeg,
                lengthM, widthM, isDefault, exactEast, exactNorth, exactGridHeading, source,
                runways, activeFrom, activeTo, periods, operators, tier, region, clusterId, geodeticDetail));
        }

        return new AirfieldCatalog(specs);
    }

    public static AirfieldPlacementSpec Resolve(
        AirfieldSpec spec,
        double originEasting = DefaultEuropeOriginEasting,
        double originNorthing = DefaultEuropeOriginNorthing)
    {
        AirfieldRunwaySpec primarySpec = spec.Runways is { Length: > 0 }
            ? spec.Runways[0]
            : new AirfieldRunwaySpec(
                spec.Id, spec.Latitude, spec.Longitude, spec.HeadingDeg,
                spec.LengthMeters, spec.WidthMeters, null,
                spec.ExactLocalEast, spec.ExactLocalNorth, spec.ExactGridHeadingDeg);

        AirfieldRunwayPlacement primary = ResolveRunway(
            primarySpec, spec.IsDefault, originEasting, originNorthing);

        double latRad = primarySpec.Latitude * DeterministicMath.DegToRad;
        double lonRad = primarySpec.Longitude * DeterministicMath.DegToRad;
        Wgs84Projection.Ecef ecef = Wgs84Projection.ToEcef(latRad, lonRad, 0.0);

        double unionClearHalfE = primary.ClearBoundingHalfEast;
        double unionClearHalfN = primary.ClearBoundingHalfNorth;
        double unionStripHalfE = primary.StripBoundingHalfEast;
        double unionStripHalfN = primary.StripBoundingHalfNorth;

        AirfieldRunwayPlacement[]? secondary = null;
        if (spec.Runways is { Length: > 1 } rwySpecs)
        {
            secondary = new AirfieldRunwayPlacement[rwySpecs.Length - 1];
            for (int i = 1; i < rwySpecs.Length; i++)
            {
                AirfieldRunwayPlacement sec = ResolveRunway(
                    rwySpecs[i], isDefault: false, originEasting, originNorthing);
                secondary[i - 1] = sec;

                double dE = DeterministicMath.Abs(sec.CenterEast - primary.CenterEast);
                double dN = DeterministicMath.Abs(sec.CenterNorth - primary.CenterNorth);
                unionClearHalfE = DeterministicMath.Max(unionClearHalfE, dE + sec.ClearBoundingHalfEast);
                unionClearHalfN = DeterministicMath.Max(unionClearHalfN, dN + sec.ClearBoundingHalfNorth);
                unionStripHalfE = DeterministicMath.Max(unionStripHalfE, dE + sec.StripBoundingHalfEast);
                unionStripHalfN = DeterministicMath.Max(unionStripHalfN, dN + sec.StripBoundingHalfNorth);
            }
        }

        string activeOp = spec.Operators is { Length: > 0 } ? spec.Operators[0] : "";

        return new AirfieldPlacementSpec(
            Id: spec.Id,
            ProfileId: spec.ProfileId,
            CenterEast: primary.CenterEast,
            CenterNorth: primary.CenterNorth,
            GridHeadingRad: primary.GridHeadingRad,
            FwdE: primary.FwdE,
            FwdN: primary.FwdN,
            RightE: primary.RightE,
            RightN: primary.RightN,
            LengthMeters: primary.LengthMeters,
            WidthMeters: primary.WidthMeters,
            HalfWidthMeters: primary.HalfWidthMeters,
            ClearBoundingHalfEast: unionClearHalfE,
            ClearBoundingHalfNorth: unionClearHalfN,
            StripBoundingHalfEast: unionStripHalfE,
            StripBoundingHalfNorth: unionStripHalfN,
            SpawnEast: primary.SpawnEast,
            SpawnNorth: primary.SpawnNorth,
            EcefX: ecef.X,
            EcefY: ecef.Y,
            EcefZ: ecef.Z,
            Latitude: primarySpec.Latitude,
            Longitude: primarySpec.Longitude,
            TrueHeadingDeg: primary.TrueHeadingDeg,
            IsDefault: spec.IsDefault,
            SecondaryRunways: secondary,
            Tier: spec.Tier,
            Region: spec.Region,
            ActiveOperator: activeOp);
    }

    /// <summary>
    /// Zero-allocation check whether (<paramref name="east"/>, <paramref name="north"/>) lies
    /// within any registered airfield's rotated runway(s) + clear corridor. Thread-safe on
    /// immutable <paramref name="airfields"/> arrays.
    /// </summary>
    public static bool IsInAnyClearZone(
        AirfieldPlacementSpec[] airfields,
        double east,
        double north,
        double margin = 0.0)
    {
        for (int i = 0; i < airfields.Length; i++)
        {
            if (IsInAirfieldClearZone(in airfields[i], east, north, margin))
            {
                return true;
            }
        }

        return false;
    }

    internal static bool IsInAirfieldClearZone(
        in AirfieldPlacementSpec a,
        double east,
        double north,
        double margin)
    {
        double de = east - a.CenterEast;
        if (DeterministicMath.Abs(de) > a.ClearBoundingHalfEast + margin)
        {
            return false;
        }

        double dn = north - a.CenterNorth;
        if (DeterministicMath.Abs(dn) > a.ClearBoundingHalfNorth + margin)
        {
            return false;
        }

        if (IsInRunwayClearZone(
            a.CenterEast, a.CenterNorth, a.GridHeadingRad,
            a.FwdE, a.FwdN, a.RightE, a.RightN,
            a.LengthMeters, a.HalfWidthMeters,
            a.ClearBoundingHalfEast, a.ClearBoundingHalfNorth,
            a.IsDefault, east, north, margin))
        {
            return true;
        }

        if (a.SecondaryRunways is { Length: > 0 } secondary)
        {
            for (int r = 0; r < secondary.Length; r++)
            {
                ref readonly AirfieldRunwayPlacement s = ref secondary[r];
                if (IsInRunwayClearZone(
                    s.CenterEast, s.CenterNorth, s.GridHeadingRad,
                    s.FwdE, s.FwdN, s.RightE, s.RightN,
                    s.LengthMeters, s.HalfWidthMeters,
                    s.ClearBoundingHalfEast, s.ClearBoundingHalfNorth,
                    s.IsDefault, east, north, margin))
                {
                    return true;
                }
            }
        }

        return false;
    }

    /// <summary>
    /// Zero-allocation deterministic height lift (0..1 m) relative to the raw terrain: the strip
    /// blend (1 on the paved runway, falling to 0 across the shoulders) times the offset.
    /// Graded surfaces use <see cref="StripBlendAt"/> with a <see cref="RunwayGradeProfile"/>.
    /// </summary>
    public static double SurfaceLiftAt(
        AirfieldPlacementSpec[] airfields,
        double east,
        double north,
        double groundOffset = GroundOffset,
        double shoulderMeters = ShoulderMeters) =>
        groundOffset * StripBlendAt(airfields, east, north, shoulderMeters, out _, out _);

    /// <summary>
    /// Strongest strip blend at a point: 1 on the paved runway, linear to 0 across the shoulders,
    /// 0 outside every strip. Returns the owning airfield index and the signed along-track
    /// distance from its runway centre (+ toward the runway heading). Zero allocations.
    /// </summary>
    public static double StripBlendAt(
        AirfieldPlacementSpec[] airfields,
        double east,
        double north,
        double shoulderMeters,
        out int airfieldIndex,
        out double alongCentered) =>
        StripBlendAt(airfields, east, north, shoulderMeters, out airfieldIndex, out _, out alongCentered);

    /// <summary>
    /// Strongest strip blend at a point across all primary and secondary runways, also returning
    /// the winning <paramref name="runwayIndex"/> (0 = primary, 1+ = secondary). Zero allocations.
    /// </summary>
    public static double StripBlendAt(
        AirfieldPlacementSpec[] airfields,
        double east,
        double north,
        double shoulderMeters,
        out int airfieldIndex,
        out int runwayIndex,
        out double alongCentered)
    {
        double maxBlend = 0.0;
        airfieldIndex = -1;
        runwayIndex = -1;
        alongCentered = 0.0;
        for (int i = 0; i < airfields.Length; i++)
        {
            double blend = EvaluateAirfieldStripBlend(
                in airfields[i], east, north, shoulderMeters,
                out int rwyIdx, out double along);
            if (blend > maxBlend)
            {
                maxBlend = blend;
                airfieldIndex = i;
                runwayIndex = rwyIdx;
                alongCentered = along;
                if (maxBlend >= 1.0)
                {
                    break;
                }
            }
        }

        return maxBlend;
    }

    internal static double EvaluateAirfieldStripBlend(
        in AirfieldPlacementSpec a,
        double east,
        double north,
        double shoulderMeters,
        out int runwayIndex,
        out double alongCentered)
    {
        runwayIndex = -1;
        alongCentered = 0.0;

        double de = east - a.CenterEast;
        if (DeterministicMath.Abs(de) > a.StripBoundingHalfEast)
        {
            return 0.0;
        }

        double dn = north - a.CenterNorth;
        if (DeterministicMath.Abs(dn) > a.StripBoundingHalfNorth)
        {
            return 0.0;
        }

        double maxBlend = EvaluateRunwayStripBlend(
            a.CenterEast, a.CenterNorth, a.FwdE, a.FwdN, a.RightE, a.RightN,
            a.LengthMeters, a.HalfWidthMeters, a.StripBoundingHalfEast, a.StripBoundingHalfNorth,
            east, north, shoulderMeters, out double primaryAlong);
        if (maxBlend > 0.0)
        {
            runwayIndex = 0;
            alongCentered = primaryAlong;
        }

        if (maxBlend < 1.0 && a.SecondaryRunways is { Length: > 0 } secondary)
        {
            for (int r = 0; r < secondary.Length; r++)
            {
                ref readonly AirfieldRunwayPlacement s = ref secondary[r];
                double secBlend = EvaluateRunwayStripBlend(
                    s.CenterEast, s.CenterNorth, s.FwdE, s.FwdN, s.RightE, s.RightN,
                    s.LengthMeters, s.HalfWidthMeters, s.StripBoundingHalfEast, s.StripBoundingHalfNorth,
                    east, north, shoulderMeters, out double secAlong);
                if (secBlend > maxBlend)
                {
                    maxBlend = secBlend;
                    runwayIndex = r + 1;
                    alongCentered = secAlong;
                    if (maxBlend >= 1.0)
                    {
                        break;
                    }
                }
            }
        }

        return maxBlend;
    }

    public static double DistanceSquaredFlat(in AirfieldPlacementSpec airfield, double east, double north)
    {
        double de = east - airfield.CenterEast;
        double dn = north - airfield.CenterNorth;
        return de * de + dn * dn;
    }

    public static double DistanceSquaredEcef(
        in AirfieldPlacementSpec airfield,
        double ecefX,
        double ecefY,
        double ecefZ)
    {
        double dx = ecefX - airfield.EcefX;
        double dy = ecefY - airfield.EcefY;
        double dz = ecefZ - airfield.EcefZ;
        return dx * dx + dy * dy + dz * dz;
    }

    /// <summary>
    /// Converts a WGS84 geodetic point (in degrees) to ECEF metres on the WGS84 ellipsoid.
    /// Zero allocations.
    /// </summary>
    public static (double X, double Y, double Z) GeodeticDegreesToEcef(
        double latitudeDeg,
        double longitudeDeg,
        double heightMeters = 0.0)
    {
        Wgs84Projection.Ecef ecef = Wgs84Projection.ToEcef(
            latitudeDeg * DeterministicMath.DegToRad,
            longitudeDeg * DeterministicMath.DegToRad,
            heightMeters);
        return (ecef.X, ecef.Y, ecef.Z);
    }

    /// <summary>
    /// Converts WGS84 ECEF metres to approximate geodetic (LatitudeDeg, LongitudeDeg)
    /// using engine-free <see cref="DeterministicMath"/>. Zero allocations.
    /// </summary>
    internal static (double LatitudeDeg, double LongitudeDeg) EcefToGeodeticDegrees(
        double ecefX,
        double ecefY,
        double ecefZ) =>
        Wgs84Projection.EcefToDegrees(ecefX, ecefY, ecefZ);

    /// <summary>
    /// Converts local theatre grid metres (relative to <paramref name="originEasting"/> /
    /// <paramref name="originNorthing"/>) to WGS84 latitude/longitude in degrees.
    /// </summary>
    public static (double LatitudeDeg, double LongitudeDeg) LocalGridToGeodeticDegrees(
        double east,
        double north,
        double originEasting = DefaultEuropeOriginEasting,
        double originNorthing = DefaultEuropeOriginNorthing)
    {
        return Wgs84Projection.UnprojectToDegrees(originEasting + east, originNorthing + north);
    }

    private static AirfieldRunwayPlacement ResolveRunway(
        AirfieldRunwaySpec spec,
        bool isDefault,
        double originEasting,
        double originNorthing)
    {
        double latRad = spec.Latitude * DeterministicMath.DegToRad;
        double lonRad = spec.Longitude * DeterministicMath.DegToRad;
        Wgs84Projection.Utm utm = Wgs84Projection.Project(latRad, lonRad);

        double centerEast = spec.ExactLocalEast ?? (utm.East - originEasting);
        double centerNorth = spec.ExactLocalNorth ?? (utm.North - originNorthing);

        double gridHeadingRad;
        if (spec.ExactGridHeadingDeg is { } exactHeadingDeg)
        {
            gridHeadingRad = exactHeadingDeg * DeterministicMath.DegToRad;
        }
        else
        {
            double trueHeadingRad = spec.HeadingDeg * DeterministicMath.DegToRad;
            gridHeadingRad = WrapRadians(trueHeadingRad - utm.Convergence);
        }

        double fwdE = DeterministicMath.Sin(gridHeadingRad);
        double fwdN = DeterministicMath.Cos(gridHeadingRad);
        double rightE = fwdN;
        double rightN = -fwdE;

        double halfWidth = spec.WidthMeters * 0.5;
        double halfLength = spec.LengthMeters * 0.5;
        double absCos = DeterministicMath.Abs(fwdN);
        double absSin = DeterministicMath.Abs(fwdE);

        double clearHalfW = halfWidth + ClearCorridorHalfWidth;
        double clearHalfL = halfLength + ClearCorridorEnds;
        double clearBoundingHalfEast = clearHalfW * absCos + clearHalfL * absSin;
        double clearBoundingHalfNorth = clearHalfW * absSin + clearHalfL * absCos;

        double stripHalfW = halfWidth + ShoulderMeters;
        double stripHalfL = halfLength + ShoulderMeters;
        double stripBoundingHalfEast = stripHalfW * absCos + stripHalfL * absSin;
        double stripBoundingHalfNorth = stripHalfW * absSin + stripHalfL * absCos;

        double spawnOffsetFromCenter = AirfieldPlacementSpec.SpawnAlongMeters - halfLength;
        double spawnEast = centerEast + spawnOffsetFromCenter * fwdE;
        double spawnNorth = centerNorth + spawnOffsetFromCenter * fwdN;

        return new AirfieldRunwayPlacement(
            Id: spec.Id,
            CenterEast: centerEast,
            CenterNorth: centerNorth,
            GridHeadingRad: gridHeadingRad,
            FwdE: fwdE,
            FwdN: fwdN,
            RightE: rightE,
            RightN: rightN,
            LengthMeters: spec.LengthMeters,
            WidthMeters: spec.WidthMeters,
            HalfWidthMeters: halfWidth,
            ClearBoundingHalfEast: clearBoundingHalfEast,
            ClearBoundingHalfNorth: clearBoundingHalfNorth,
            StripBoundingHalfEast: stripBoundingHalfEast,
            StripBoundingHalfNorth: stripBoundingHalfNorth,
            SpawnEast: spawnEast,
            SpawnNorth: spawnNorth,
            TrueHeadingDeg: spec.HeadingDeg,
            SurfaceOverride: spec.SurfaceOverride,
            IsDefault: isDefault);
    }

    private static bool IsInRunwayClearZone(
        double centerEast,
        double centerNorth,
        double gridHeadingRad,
        double fwdE,
        double fwdN,
        double rightE,
        double rightN,
        double lengthMeters,
        double halfWidthMeters,
        double clearBoundingHalfEast,
        double clearBoundingHalfNorth,
        bool isDefault,
        double east,
        double north,
        double margin)
    {
        double de = east - centerEast;
        if (DeterministicMath.Abs(de) > clearBoundingHalfEast + margin)
        {
            return false;
        }

        double dn = north - centerNorth;
        if (DeterministicMath.Abs(dn) > clearBoundingHalfNorth + margin)
        {
            return false;
        }

        if (isDefault && gridHeadingRad == 0.0)
        {
            double south = centerNorth - lengthMeters * 0.5;
            double halfW = halfWidthMeters + ClearCorridorHalfWidth + margin;
            return DeterministicMath.Abs(de) <= halfW
                && north >= south - ClearCorridorEnds - margin
                && north <= south + lengthMeters + ClearCorridorEnds + margin;
        }

        double localX = de * rightE + dn * rightN;
        double localAlongCentered = de * fwdE + dn * fwdN;
        return DeterministicMath.Abs(localX) <= halfWidthMeters + ClearCorridorHalfWidth + margin
            && DeterministicMath.Abs(localAlongCentered) <= lengthMeters * 0.5 + ClearCorridorEnds + margin;
    }

    private static double EvaluateRunwayStripBlend(
        double centerEast,
        double centerNorth,
        double fwdE,
        double fwdN,
        double rightE,
        double rightN,
        double lengthMeters,
        double halfWidthMeters,
        double stripBoundingHalfEast,
        double stripBoundingHalfNorth,
        double east,
        double north,
        double shoulderMeters,
        out double alongCentered)
    {
        alongCentered = 0.0;
        double de = east - centerEast;
        if (DeterministicMath.Abs(de) > stripBoundingHalfEast)
        {
            return 0.0;
        }

        double dn = north - centerNorth;
        if (DeterministicMath.Abs(dn) > stripBoundingHalfNorth)
        {
            return 0.0;
        }

        double lateral = DeterministicMath.Abs(de * rightE + dn * rightN);
        double along = de * fwdE + dn * fwdN;
        double halfLength = lengthMeters * 0.5;
        double absAlong = DeterministicMath.Abs(along);
        double longitudinal = absAlong > halfLength ? absAlong - halfLength : 0.0;
        double lateralBlend = 1.0 - DeterministicMath.Clamp(
            (lateral - halfWidthMeters) / shoulderMeters, 0.0, 1.0);
        double longitudinalBlend = 1.0 - DeterministicMath.Clamp(
            longitudinal / shoulderMeters, 0.0, 1.0);
        double blend = DeterministicMath.Min(lateralBlend, longitudinalBlend);
        alongCentered = along;
        return blend;
    }

    private static AirfieldRunwaySpec[]? ParseRunways(string airfieldId, JsonElement item)
    {
        if (!item.TryGetProperty("runways", out JsonElement arr) || arr.ValueKind != JsonValueKind.Array)
        {
            return null;
        }

        int count = arr.GetArrayLength();
        if (count == 0)
        {
            return null;
        }

        if (count > 3)
        {
            throw new JsonException($"Airfield '{airfieldId}' specifies {count} runways (max 3 supported).");
        }

        var list = new AirfieldRunwaySpec[count];
        for (int i = 0; i < count; i++)
        {
            JsonElement r = arr[i];
            string rId = r.TryGetProperty("id", out JsonElement idEl)
                ? idEl.GetString() ?? $"rwy-{i}"
                : $"rwy-{i}";
            double lat = r.GetProperty("lat").GetDouble();
            double lon = r.GetProperty("lon").GetDouble();
            ValidateLatLon($"{airfieldId}/{rId}", lat, lon);

            double headingDeg = r.GetProperty("headingDeg").GetDouble();
            if (!double.IsFinite(headingDeg))
            {
                throw new JsonException($"Runway '{airfieldId}/{rId}' has non-finite headingDeg.");
            }

            headingDeg = NormalizeDegrees(headingDeg);
            double lengthM = r.TryGetProperty("lengthMeters", out JsonElement lEl)
                ? lEl.GetDouble()
                : DefaultLengthMeters;
            double widthM = r.TryGetProperty("widthMeters", out JsonElement wEl)
                ? wEl.GetDouble()
                : DefaultWidthMeters;
            ValidateDimensions($"{airfieldId}/{rId}", lengthM, widthM);

            string? surfaceOverride = r.TryGetProperty("surfaceOverride", out JsonElement soEl)
                ? soEl.GetString()
                : null;
            double? exactEast = r.TryGetProperty("exactLocalEast", out JsonElement eeEl)
                ? eeEl.GetDouble()
                : null;
            double? exactNorth = r.TryGetProperty("exactLocalNorth", out JsonElement enEl)
                ? enEl.GetDouble()
                : null;
            double? exactGridHeading = r.TryGetProperty("exactGridHeadingDeg", out JsonElement egEl)
                ? egEl.GetDouble()
                : null;

            list[i] = new AirfieldRunwaySpec(
                rId, lat, lon, headingDeg, lengthM, widthM,
                surfaceOverride, exactEast, exactNorth, exactGridHeading);
        }

        return list;
    }

    private static MissionDate? ParseOptionalDate(
        string airfieldId, JsonElement item, string propertyName, bool isUpperBound)
    {
        if (!item.TryGetProperty(propertyName, out JsonElement el) || el.ValueKind == JsonValueKind.Null)
        {
            return null;
        }

        string? raw = el.GetString();
        if (string.IsNullOrWhiteSpace(raw))
        {
            return null;
        }

        if (!MissionDate.TryParseRangeBound(raw, isUpperBound, out MissionDate date))
        {
            throw new JsonException($"Airfield '{airfieldId}' has invalid {propertyName} '{raw}'.");
        }

        return date;
    }

    private static AirfieldPeriodSpec[]? ParsePeriods(string airfieldId, JsonElement item)
    {
        if (!item.TryGetProperty("periods", out JsonElement arr) || arr.ValueKind != JsonValueKind.Array)
        {
            return null;
        }

        int count = arr.GetArrayLength();
        if (count == 0)
        {
            return null;
        }

        var list = new AirfieldPeriodSpec[count];
        for (int i = 0; i < count; i++)
        {
            JsonElement p = arr[i];
            string fromRaw = p.GetProperty("from").GetString() ?? "";
            string toRaw = p.GetProperty("to").GetString() ?? "";
            if (!MissionDate.TryParseRangeBound(fromRaw, isUpperBound: false, out MissionDate from)
                || !MissionDate.TryParseRangeBound(toRaw, isUpperBound: true, out MissionDate to)
                || from > to)
            {
                throw new JsonException($"Airfield '{airfieldId}' period[{i}] has invalid date range '{fromRaw}'..'{toRaw}'.");
            }

            string op = p.TryGetProperty("operator", out JsonElement opEl) ? opEl.GetString() ?? "" : "";
            string? prof = p.TryGetProperty("profile", out JsonElement prEl) ? prEl.GetString() : null;
            string? role = p.TryGetProperty("role", out JsonElement roEl) ? roEl.GetString() : null;
            list[i] = new AirfieldPeriodSpec(from, to, op, prof, role);
        }

        return list;
    }

    private static string[]? ParseStringArray(JsonElement item, string propertyName)
    {
        if (!item.TryGetProperty(propertyName, out JsonElement arr) || arr.ValueKind != JsonValueKind.Array)
        {
            return null;
        }

        int count = arr.GetArrayLength();
        if (count == 0)
        {
            return null;
        }

        var result = new string[count];
        for (int i = 0; i < count; i++)
        {
            result[i] = arr[i].GetString() ?? "";
        }

        return result;
    }

    private static void ValidateLatLon(string id, double lat, double lon)
    {
        if (!double.IsFinite(lat) || lat < -85.0 || lat > 85.0
            || !double.IsFinite(lon) || lon < -180.0 || lon > 180.0)
        {
            throw new JsonException($"Airfield '{id}' has out-of-range WGS84 coordinates ({lat}, {lon}).");
        }
    }

    private static void ValidateDimensions(string id, double lengthM, double widthM)
    {
        if (!double.IsFinite(lengthM) || lengthM < 400.0 || !double.IsFinite(widthM) || widthM < 15.0)
        {
            throw new JsonException($"Airfield '{id}' has invalid runway dimensions ({lengthM} x {widthM}).");
        }
    }

    private static double NormalizeDegrees(double deg)
    {
        double wrapped = deg % 360.0;
        return wrapped < 0.0 ? wrapped + 360.0 : wrapped;
    }

    private static double WrapRadians(double rad)
    {
        double x = rad % DeterministicMath.TwoPi;
        if (x >= DeterministicMath.Pi)
        {
            x -= DeterministicMath.TwoPi;
        }
        else if (x < -DeterministicMath.Pi)
        {
            x += DeterministicMath.TwoPi;
        }

        return x;
    }

    /// <summary>
    /// Pure engine-free WGS84 Transverse Mercator (extended UTM Zone 30N) and ECEF
    /// projection matching <c>GlobeGeodesy</c> to sub-millimetre accuracy.
    /// </summary>
    internal static class Wgs84Projection
    {
        private const double A = 6378137.0;
        private const double F = 1.0 / 298.257223563;
        private const double E2 = F * (2.0 - F);
        private const double N = F / (2.0 - F);
        private const double N2 = N * N, N3 = N2 * N, N4 = N3 * N, N5 = N4 * N, N6 = N5 * N;
        private const double K0 = 0.9996;
        private const double Meridian = -3.0 * DeterministicMath.DegToRad;
        private const double FalseEast = 500000.0;
        private const double GridRadius = K0 * A / (1.0 + N) * (1.0 + N2 / 4.0 + N4 / 64.0 + N6 / 256.0);
        private static readonly double E = DeterministicMath.Sqrt(E2);

        private static readonly double[] Alpha =
        {
            N / 2 - 2 * N2 / 3 + 5 * N3 / 16 + 41 * N4 / 180 - 127 * N5 / 288 + 7891 * N6 / 37800,
            13 * N2 / 48 - 3 * N3 / 5 + 557 * N4 / 1440 + 281 * N5 / 630 - 1983433 * N6 / 1935360,
            61 * N3 / 240 - 103 * N4 / 140 + 15061 * N5 / 26880 + 167603 * N6 / 181440,
            49561 * N4 / 161280 - 179 * N5 / 168 + 6601661 * N6 / 7257600,
            34729 * N5 / 80640 - 3418889 * N6 / 1995840,
            212378941 * N6 / 319334400,
        };

        private static readonly double[] Beta =
        {
            N / 2 - 2 * N2 / 3 + 37 * N3 / 96 - N4 / 360 - 81 * N5 / 512 + 96199 * N6 / 604800,
            N2 / 48 + N3 / 15 - 437 * N4 / 1440 + 46 * N5 / 105 - 1118711 * N6 / 3870720,
            17 * N3 / 480 - 37 * N4 / 840 - 209 * N5 / 4480 + 5569 * N6 / 90720,
            4397 * N4 / 161280 - 11 * N5 / 504 - 830251 * N6 / 7257600,
            4583 * N5 / 161280 - 108847 * N6 / 3991680,
            20648693 * N6 / 638668800,
        };

        internal readonly record struct Utm(double East, double North, double Convergence);
        internal readonly record struct Ecef(double X, double Y, double Z);

        internal static Ecef ToEcef(double latRad, double lonRad, double height)
        {
            var (sin, cos) = SinCos(latRad);
            var (sinLon, cosLon) = SinCos(lonRad);
            double radius = A / DeterministicMath.Sqrt(1.0 - E2 * sin * sin);
            return new(
                (radius + height) * cos * cosLon,
                (radius + height) * cos * sinLon,
                (radius * (1.0 - E2) + height) * sin);
        }

        internal static (double LatitudeDeg, double LongitudeDeg) EcefToDegrees(double x, double y, double z)
        {
            double p = DeterministicMath.Sqrt(x * x + y * y);
            double lonRad = Atan2(y, x);
            double latRad = Atan2(z, p * (1.0 - E2));
            for (int i = 0; i < 3; i++)
            {
                var (sinLat, cosLat) = SinCos(latRad);
                double n = A / DeterministicMath.Sqrt(1.0 - E2 * sinLat * sinLat);
                double h = cosLat > 1e-6 ? p / cosLat - n : 0.0;
                latRad = Atan2(z, p * (1.0 - E2 * (n / (n + h))));
            }

            return (latRad / DeterministicMath.DegToRad, lonRad / DeterministicMath.DegToRad);
        }

        internal static Utm Project(double latRad, double lonRad)
        {
            double lam = lonRad - Meridian;
            lam -= DeterministicMath.TwoPi * DeterministicMath.Floor(lam / DeterministicMath.TwoPi + 0.5);
            var (sl, cl) = SinCos(lam);
            var (sin, cos) = SinCos(latRad);
            double tau = sin / cos;
            double taup = InverseConformalTangent(tau);
            double den = DeterministicMath.Sqrt(taup * taup + cl * cl);
            double xi0 = Atan2(taup, cl);
            double t = sl / den;
            double eta0 = DeterministicMath.Sign(t) *
                DeterministicMath.Log(DeterministicMath.Abs(t) + DeterministicMath.Sqrt(1.0 + t * t));

            double xi = xi0, eta = eta0, real = 1.0, imag = 0.0;
            var (s2, c2) = SinCos(2.0 * xi0);
            var (sh2, ch2) = SinhCosh(2.0 * eta0);
            double s = s2, c = c2, sh = sh2, ch = ch2;
            for (int i = 0; i < Alpha.Length; i++)
            {
                int j = 2 * (i + 1);
                xi += Alpha[i] * s * ch;
                eta += Alpha[i] * c * sh;
                real += j * Alpha[i] * c * ch;
                imag += j * Alpha[i] * s * sh;
                (s, c) = (s * c2 + c * s2, c * c2 - s * s2);
                (sh, ch) = (sh * ch2 + ch * sh2, ch * ch2 + sh * sh2);
            }

            double gamma = Atan2(sl * taup, cl * DeterministicMath.Sqrt(1.0 + taup * taup)) + Atan2(imag, real);
            return new(FalseEast + GridRadius * eta, GridRadius * xi, gamma);
        }

        internal static (double LatitudeDeg, double LongitudeDeg) UnprojectToDegrees(double east, double north)
        {
            double xi = north / GridRadius, eta = (east - FalseEast) / GridRadius;
            double xi0 = xi, eta0 = eta;
            var (sin2Xi, cos2Xi) = SinCos(2.0 * xi);
            var (sinh2Eta, cosh2Eta) = SinhCosh(2.0 * eta);
            double s = sin2Xi, c = cos2Xi, sh = sinh2Eta, ch = cosh2Eta;
            for (int i = 0; i < Beta.Length; i++)
            {
                double b = Beta[i];
                xi0 -= b * s * ch;
                eta0 -= b * c * sh;
                (s, c) = (s * cos2Xi + c * sin2Xi, c * cos2Xi - s * sin2Xi);
                (sh, ch) = (sh * cosh2Eta + ch * sinh2Eta, ch * cosh2Eta + sh * sinh2Eta);
            }

            var (sx, cx) = SinCos(xi0);
            sh = SinhCosh(eta0).Sinh;
            double taup = sx / DeterministicMath.Sqrt(sh * sh + cx * cx);
            double tau = taup / (1.0 - E2);
            for (int i = 0; i < 4; i++)
            {
                double estimate = InverseConformalTangent(tau);
                double correction = (taup - estimate) * (1.0 + (1.0 - E2) * tau * tau)
                    / ((1.0 - E2) * DeterministicMath.Sqrt(1.0 + tau * tau)
                        * DeterministicMath.Sqrt(1.0 + estimate * estimate));
                tau += correction;
            }

            double latRad = Atan2(tau, 1.0);
            double lonRad = Meridian + Atan2(sh, cx);
            return (latRad / DeterministicMath.DegToRad, lonRad / DeterministicMath.DegToRad);
        }

        private static (double Sin, double Cos) SinCos(double x)
        {
            const double halfPi = DeterministicMath.HalfPi;
            int quadrant = (int)DeterministicMath.Floor(x / halfPi + 0.5);
            double r = x - quadrant * halfPi, r2 = -r * r;
            double s = r, c = 1.0, st = r, ct = 1.0;
            for (int i = 2; i <= 18; i += 2)
            {
                ct *= r2 / (i * (i - 1));
                st *= r2 / (i * (i + 1));
                c += ct;
                s += st;
            }

            return (quadrant & 3) switch
            {
                0 => (s, c),
                1 => (c, -s),
                2 => (-s, -c),
                _ => (-c, s),
            };
        }

        private static (double Sinh, double Cosh) SinhCosh(double x)
        {
            double s = x, c = 1.0, st = x, ct = 1.0, x2 = x * x;
            for (int i = 2; i <= 24; i += 2)
            {
                ct *= x2 / (i * (i - 1));
                st *= x2 / (i * (i + 1));
                c += ct;
                s += st;
            }

            return (s, c);
        }

        private static double Atan2(double y, double x)
        {
            if (x == 0.0 && y == 0.0)
            {
                return 0.0;
            }

            double ax = DeterministicMath.Abs(x), ay = DeterministicMath.Abs(y);
            bool steep = ay > ax;
            double t = steep ? ax / ay : ay / ax;
            t /= 1.0 + DeterministicMath.Sqrt(1.0 + t * t);
            t /= 1.0 + DeterministicMath.Sqrt(1.0 + t * t);
            double sum = t, term = t, t2 = -t * t;
            for (int i = 3; i <= 23; i += 2)
            {
                term *= t2;
                sum += term / i;
            }

            double angle = steep ? DeterministicMath.HalfPi - 4.0 * sum : 4.0 * sum;
            if (x < 0.0)
            {
                angle = DeterministicMath.Pi - angle;
            }

            return y < 0.0 ? -angle : angle;
        }

        private static double InverseConformalTangent(double tau)
        {
            double hypot = DeterministicMath.Sqrt(1.0 + tau * tau);
            double x = E * tau / hypot, x2 = x * x;
            double y = E * x * (1.0 + x2 * (1.0 / 3.0 + x2 * (1.0 / 5.0 + x2 * (1.0 / 7.0
                + x2 * (1.0 / 9.0 + x2 * (1.0 / 11.0 + x2 / 13.0))))));
            double y2 = y * y;
            double sigma = y * (1.0 + y2 * (1.0 / 6.0 + y2 * (1.0 / 120.0 + y2 / 5040.0)));
            return tau * DeterministicMath.Sqrt(1.0 + sigma * sigma) - sigma * hypot;
        }
    }
}

/// <summary>
/// Pure, deterministic, zero-allocation airfield streaming selector with hysteresis
/// backed by <see cref="AirfieldSpatialIndex"/> (O(1) lookup, ADR-0022).
/// Activates airfields entering <see cref="LoadRadiusMeters"/> and unloads them only once
/// they exit <see cref="UnloadRadiusMeters"/>, avoiding boundary thrashing.
/// Supports both flat grid coordinates and <c>--globe</c> ECEF 3D chord distances.
/// </summary>
public sealed class AirfieldPlacementSelector
{
    public const double DefaultLoadRadiusMeters = 28_000.0;
    public const double DefaultUnloadRadiusMeters = 34_000.0;
    public const double DefaultRefocusDistanceMeters = 250.0;
    public const int DefaultMaxActiveAirfields = 8;

    private readonly AirfieldPlacementSpec[] _airfields;
    private readonly AirfieldSpatialIndex _spatialIndex;
    private readonly bool[] _active;
    private readonly double[] _activeDistSq;
    private readonly int[] _activeIndices;
    private readonly List<int> _candidateScratch = new(32);
    private readonly int[] _dedupEpoch;
    private readonly double _loadRadiusMeters;
    private readonly double _unloadRadiusMeters;
    private readonly double _loadRadiusSq;
    private readonly double _unloadRadiusSq;
    private readonly double _refocusDistanceSq;
    private readonly int _maxActive;
    private int _activeCount;
    private int _epoch;
    private double _lastFocusX;
    private double _lastFocusY;
    private double _lastFocusZ;
    private bool _hasLastFocus;

    public AirfieldPlacementSelector(
        AirfieldPlacementSpec[] airfields,
        double loadRadiusMeters = DefaultLoadRadiusMeters,
        double unloadRadiusMeters = DefaultUnloadRadiusMeters,
        double refocusDistanceMeters = DefaultRefocusDistanceMeters,
        int maxActiveAirfields = DefaultMaxActiveAirfields,
        AirfieldSpatialIndex? spatialIndex = null)
    {
        if (loadRadiusMeters <= 0.0)
        {
            throw new ArgumentOutOfRangeException(nameof(loadRadiusMeters));
        }

        if (unloadRadiusMeters < loadRadiusMeters)
        {
            throw new ArgumentOutOfRangeException(nameof(unloadRadiusMeters),
                "Unload radius must be >= load radius to provide hysteresis.");
        }

        _airfields = airfields ?? Array.Empty<AirfieldPlacementSpec>();
        _spatialIndex = spatialIndex ?? new AirfieldSpatialIndex(_airfields);
        _active = new bool[_airfields.Length];
        _activeDistSq = new double[_airfields.Length];
        _dedupEpoch = new int[_airfields.Length];
        _loadRadiusMeters = loadRadiusMeters;
        _unloadRadiusMeters = unloadRadiusMeters;
        _loadRadiusSq = loadRadiusMeters * loadRadiusMeters;
        _unloadRadiusSq = unloadRadiusMeters * unloadRadiusMeters;
        _refocusDistanceSq = refocusDistanceMeters * refocusDistanceMeters;
        _maxActive = maxActiveAirfields > 0 ? maxActiveAirfields : int.MaxValue;
        int cap = System.Math.Min(_maxActive, _airfields.Length);
        _activeIndices = cap > 0 ? new int[cap] : Array.Empty<int>();
    }

    public int TotalCount => _airfields.Length;

    public int ActiveCount => _activeCount;

    public bool IsActive(int index) => index >= 0 && index < _active.Length && _active[index];

    public void Reset()
    {
        Array.Clear(_active, 0, _active.Length);
        _activeCount = 0;
        _hasLastFocus = false;
    }

    /// <summary>
    /// Updates active airfields for flat UTM local coordinates (<paramref name="focusEast"/>,
    /// <paramref name="focusNorth"/>). Zero heap allocations when caller reuses lists.
    /// </summary>
    public void Update(
        double focusEast,
        double focusNorth,
        List<int> toActivate,
        List<int> toDeactivate,
        bool force = false)
    {
        toActivate.Clear();
        toDeactivate.Clear();

        if (!force && _hasLastFocus)
        {
            double de = focusEast - _lastFocusX;
            double dn = focusNorth - _lastFocusY;
            if (de * de + dn * dn < _refocusDistanceSq)
            {
                return;
            }
        }

        _lastFocusX = focusEast;
        _lastFocusY = focusNorth;
        _lastFocusZ = 0.0;
        _hasLastFocus = true;

        _spatialIndex.QueryFlatRadius(
            focusEast, focusNorth, _loadRadiusMeters,
            _candidateScratch, _dedupEpoch, ref _epoch);
        EvaluateCandidates(useEcef: false, focusEast, focusNorth, 0.0, toActivate, toDeactivate);
    }

    /// <summary>
    /// Updates active airfields for round-Earth <c>--globe</c> ECEF coordinates.
    /// Zero heap allocations when caller reuses lists.
    /// </summary>
    public void UpdateEcef(
        double ecefX,
        double ecefY,
        double ecefZ,
        List<int> toActivate,
        List<int> toDeactivate,
        bool force = false)
    {
        toActivate.Clear();
        toDeactivate.Clear();

        if (!force && _hasLastFocus)
        {
            double dx = ecefX - _lastFocusX;
            double dy = ecefY - _lastFocusY;
            double dz = ecefZ - _lastFocusZ;
            if (dx * dx + dy * dy + dz * dz < _refocusDistanceSq)
            {
                return;
            }
        }

        _lastFocusX = ecefX;
        _lastFocusY = ecefY;
        _lastFocusZ = ecefZ;
        _hasLastFocus = true;

        (double latDeg, double lonDeg) = AirfieldCatalog.EcefToGeodeticDegrees(ecefX, ecefY, ecefZ);
        // Pad geodetic search slightly beyond load radius because ECEF chord <= arc distance.
        _spatialIndex.QueryGeodeticRadius(
            latDeg, lonDeg, _loadRadiusMeters + 50_000.0,
            _candidateScratch, _dedupEpoch, ref _epoch);
        EvaluateCandidates(useEcef: true, ecefX, ecefY, ecefZ, toActivate, toDeactivate);
    }

    /// <summary>
    /// Zero-allocation O(1) average lookup of the closest airfield index in flat grid space, or -1 if empty.
    /// </summary>
    public int ClosestAirfieldIndexFlat(double east, double north) =>
        _spatialIndex.ClosestAirfieldIndexFlat(east, north);

    private void EvaluateCandidates(
        bool useEcef,
        double fx,
        double fy,
        double fz,
        List<int> toActivate,
        List<int> toDeactivate)
    {
        // 1. Deactivate any active airfield that exited the unload radius.
        int write = 0;
        for (int k = 0; k < _activeCount; k++)
        {
            int idx = _activeIndices[k];
            double distSq = useEcef
                ? AirfieldCatalog.DistanceSquaredEcef(in _airfields[idx], fx, fy, fz)
                : AirfieldCatalog.DistanceSquaredFlat(in _airfields[idx], fx, fy);
            _activeDistSq[idx] = distSq;

            if (distSq > _unloadRadiusSq)
            {
                _active[idx] = false;
                toDeactivate.Add(idx);
            }
            else
            {
                _activeIndices[write++] = idx;
            }
        }

        _activeCount = write;

        // 2. Activate nearby candidates in ascending airfieldIndex order (or swap out farthest).
        _candidateScratch.Sort();
        for (int c = 0; c < _candidateScratch.Count; c++)
        {
            int i = _candidateScratch[c];
            if (_active[i])
            {
                continue;
            }

            double distSq = useEcef
                ? AirfieldCatalog.DistanceSquaredEcef(in _airfields[i], fx, fy, fz)
                : AirfieldCatalog.DistanceSquaredFlat(in _airfields[i], fx, fy);
            _activeDistSq[i] = distSq;

            if (distSq > _loadRadiusSq)
            {
                continue;
            }

            if (_activeCount < _maxActive)
            {
                _active[i] = true;
                _activeIndices[_activeCount++] = i;
                toActivate.Add(i);
            }
            else if (_activeCount > 0)
            {
                int farthestPos = -1;
                double farthestDistSq = distSq;
                for (int k = 0; k < _activeCount; k++)
                {
                    int activeIdx = _activeIndices[k];
                    if (_activeDistSq[activeIdx] > farthestDistSq)
                    {
                        farthestDistSq = _activeDistSq[activeIdx];
                        farthestPos = k;
                    }
                }

                if (farthestPos >= 0)
                {
                    int farthestIdx = _activeIndices[farthestPos];
                    _active[farthestIdx] = false;

                    int justActivatedPos = toActivate.IndexOf(farthestIdx);
                    if (justActivatedPos >= 0)
                    {
                        toActivate.RemoveAt(justActivatedPos);
                    }
                    else
                    {
                        toDeactivate.Add(farthestIdx);
                    }

                    _active[i] = true;
                    _activeIndices[farthestPos] = i;
                    toActivate.Add(i);
                }
            }
        }
    }
}
