using System;
using IronSkies.FlightModel.Math;

namespace IronSkies.Game;

public enum KneeboardZoomScale
{
    Approach = 0,
    Sector = 1,
    Continental = 2,
}

public enum KneeboardEntityKind
{
    FriendlyWingman = 0,
    EnemyFighter = 1,
    Bomber = 2,
    StrikeTarget = 3,
}

public readonly record struct KneeboardRgba(float R, float G, float B, float A = 1.0f)
{
    public float Luminance => 0.2126f * R + 0.7152f * G + 0.0722f * B;

    public static KneeboardRgba Lerp(in KneeboardRgba a, in KneeboardRgba b, float t)
    {
        float u = t < 0.0f ? 0.0f : t > 1.0f ? 1.0f : t;
        return new KneeboardRgba(
            a.R + (b.R - a.R) * u,
            a.G + (b.G - a.G) * u,
            a.B + (b.B - a.B) * u,
            a.A + (b.A - a.A) * u);
    }
}

public readonly record struct KneeboardPalette(
    float NightFactor,
    KneeboardRgba BezelBackground,
    KneeboardRgba BezelBorder,
    KneeboardRgba InnerRule,
    KneeboardRgba HeaderBackground,
    KneeboardRgba HeaderText,
    KneeboardRgba HeaderSubtext,
    KneeboardRgba HeaderAccent,
    KneeboardRgba ChartBackground,
    KneeboardRgba GridLine,
    KneeboardRgba RangeRing,
    KneeboardRgba RangeRingLabel,
    KneeboardRgba CardinalLabel,
    KneeboardRgba WindBarb,
    KneeboardRgba WindText,
    KneeboardRgba AirfieldRunway,
    KneeboardRgba AirfieldRunwayCasing,
    KneeboardRgba AirfieldLabel,
    KneeboardRgba CityDot,
    KneeboardRgba CityLabel,
    KneeboardRgba PlayerSymbol,
    KneeboardRgba PlayerOutline,
    KneeboardRgba HeadingVector,
    KneeboardRgba FriendlyColor,
    KneeboardRgba EnemyColor,
    KneeboardRgba BomberColor,
    KneeboardRgba StrikeTargetColor,
    KneeboardRgba FooterBackground,
    KneeboardRgba FooterText);

public readonly record struct KneeboardZoomSpec(
    KneeboardZoomScale Scale,
    double HalfExtentMeters,
    double InnerRingKm,
    double OuterRingKm,
    double GridSpacingMeters,
    string ScaleLabel,
    string InnerRingLabel,
    string OuterRingLabel);

public readonly record struct KneeboardAirfieldEntry(
    string ShortLabel,
    double EastM,
    double NorthM,
    double LatDeg,
    double LonDeg,
    double HeadingDeg,
    double LengthMeters,
    bool IsDefault,
    int Tier = 1);

public readonly record struct KneeboardCityEntry(
    string Label,
    double EastM,
    double NorthM,
    double LatDeg,
    double LonDeg,
    bool IsCapital);

public readonly record struct KneeboardPlayerSnapshot(
    double EastM,
    double NorthM,
    double LatDeg,
    double LonDeg,
    bool UseGlobeGeodetic,
    double HeadingDeg,
    double SpeedMs,
    double AltitudeMslM,
    double AltitudeAglM,
    double WindFromHeadingDeg,
    double WindSpeedMs,
    double SunElevationDeg);

public readonly record struct KneeboardEntityInput(
    KneeboardEntityKind Kind,
    double EastM,
    double NorthM,
    double LatDeg,
    double LonDeg,
    double HeadingDeg,
    bool Alive);

public readonly record struct KneeboardProjectedAirfield(
    string Label,
    double U,
    double V,
    double HeadingDeg,
    double RunwayHalfU,
    double RunwayHalfV,
    double DistanceMeters,
    bool ShowLabel,
    sbyte LabelAlignX,
    sbyte LabelAlignY,
    bool IsDefault);

public readonly record struct KneeboardProjectedCity(
    string Label,
    double U,
    double V,
    double DistanceMeters,
    sbyte LabelAlignX,
    sbyte LabelAlignY,
    bool IsCapital);

public readonly record struct KneeboardProjectedEntity(
    KneeboardEntityKind Kind,
    double U,
    double V,
    double HeadingDeg,
    double DistanceMeters);

public readonly record struct KneeboardWindBarb(
    double FromHeadingDeg,
    double SpeedKnots,
    double ShaftDirX,
    double ShaftDirY,
    int PennantCount,
    int FullFeatherCount,
    int HalfFeatherCount,
    bool IsCalm);

/// <summary>
/// Pure, engine-free, deterministic, zero-allocation navigation projection, zoom scale,
/// range-ring, wind-barb, airfield/city decluttering, and day-parchment vs night-red-cockpit
/// palette model for the 1944 WW2 Pilot Kneeboard &amp; Tactical Map overlay.
/// </summary>
public sealed class KneeboardMapModel
{
    public const int ZoomScaleCount = 3;
    public const int MaxVisibleAirfields = 12;
    public const int MaxVisibleCities = 6;
    public const int MaxEntities = 64;
    public const int MaxGridLinesPerAxis = 16;

    public const double NightBlendStartSunElevationDeg = 3.0;
    public const double NightBlendFullSunElevationDeg = -6.0;
    public const double MetersPerKnot = 1.0 / 1.9438444924406;
    public const double KnotsPerMs = 1.9438444924406;
    public const double FeetPerMeter = 3.2808398950131;

    private const double MetersPerDegreeLat = 111_132.92;
    private const double MinRunwayHalfUv = 0.018;
    private const double MaxRunwayHalfUv = 0.055;
    private const double ChartPadUv = 0.025;
    private const double CityPadUv = 0.060;

    private static readonly KneeboardZoomSpec[] ZoomSpecs =
    {
        new(
            KneeboardZoomScale.Approach,
            HalfExtentMeters: 15_000.0,
            InnerRingKm: 5.0,
            OuterRingKm: 10.0,
            GridSpacingMeters: 5_000.0,
            ScaleLabel: "APPR 15 km",
            InnerRingLabel: "5 km",
            OuterRingLabel: "10 km"),
        new(
            KneeboardZoomScale.Sector,
            HalfExtentMeters: 60_000.0,
            InnerRingKm: 20.0,
            OuterRingKm: 40.0,
            GridSpacingMeters: 20_000.0,
            ScaleLabel: "SECTOR 60 km",
            InnerRingLabel: "20 km",
            OuterRingLabel: "40 km"),
        new(
            KneeboardZoomScale.Continental,
            HalfExtentMeters: 250_000.0,
            InnerRingKm: 80.0,
            OuterRingKm: 160.0,
            GridSpacingMeters: 50_000.0,
            ScaleLabel: "CONT 250 km",
            InnerRingLabel: "80 km",
            OuterRingLabel: "160 km"),
    };

    private static readonly KneeboardPalette DayPalette = new(
        NightFactor: 0.0f,
        BezelBackground: new(0.14f, 0.13f, 0.11f, 0.96f),
        BezelBorder: new(0.42f, 0.36f, 0.26f, 0.94f),
        InnerRule: new(0.48f, 0.42f, 0.30f, 0.85f),
        HeaderBackground: new(0.15f, 0.18f, 0.21f, 0.96f),
        HeaderText: new(0.95f, 0.91f, 0.80f, 1.00f),
        HeaderSubtext: new(0.80f, 0.77f, 0.67f, 0.95f),
        HeaderAccent: new(0.84f, 0.66f, 0.28f, 0.95f),
        ChartBackground: new(0.88f, 0.83f, 0.70f, 0.93f),
        GridLine: new(0.44f, 0.40f, 0.32f, 0.32f),
        RangeRing: new(0.16f, 0.26f, 0.38f, 0.52f),
        RangeRingLabel: new(0.14f, 0.22f, 0.34f, 0.84f),
        CardinalLabel: new(0.10f, 0.16f, 0.26f, 0.94f),
        WindBarb: new(0.12f, 0.22f, 0.36f, 0.92f),
        WindText: new(0.12f, 0.20f, 0.32f, 0.92f),
        AirfieldRunway: new(0.08f, 0.13f, 0.22f, 0.96f),
        AirfieldRunwayCasing: new(0.94f, 0.91f, 0.82f, 0.90f),
        AirfieldLabel: new(0.08f, 0.14f, 0.24f, 0.96f),
        CityDot: new(0.30f, 0.26f, 0.20f, 0.88f),
        CityLabel: new(0.24f, 0.20f, 0.16f, 0.90f),
        PlayerSymbol: new(0.07f, 0.11f, 0.18f, 1.00f),
        PlayerOutline: new(0.96f, 0.92f, 0.80f, 0.96f),
        HeadingVector: new(0.72f, 0.30f, 0.08f, 0.90f),
        FriendlyColor: new(0.10f, 0.34f, 0.70f, 0.96f),
        EnemyColor: new(0.76f, 0.12f, 0.12f, 0.98f),
        BomberColor: new(0.76f, 0.44f, 0.04f, 0.98f),
        StrikeTargetColor: new(0.78f, 0.26f, 0.04f, 0.98f),
        FooterBackground: new(0.15f, 0.17f, 0.19f, 0.95f),
        FooterText: new(0.86f, 0.82f, 0.72f, 0.94f));

    private static readonly KneeboardPalette NightPalette = new(
        NightFactor: 1.0f,
        BezelBackground: new(0.032f, 0.026f, 0.030f, 0.95f),
        BezelBorder: new(0.38f, 0.13f, 0.08f, 0.82f),
        InnerRule: new(0.32f, 0.11f, 0.07f, 0.72f),
        HeaderBackground: new(0.040f, 0.030f, 0.034f, 0.94f),
        HeaderText: new(0.84f, 0.34f, 0.18f, 0.94f),
        HeaderSubtext: new(0.64f, 0.26f, 0.14f, 0.88f),
        HeaderAccent: new(0.78f, 0.28f, 0.14f, 0.88f),
        ChartBackground: new(0.052f, 0.042f, 0.048f, 0.90f),
        GridLine: new(0.34f, 0.13f, 0.09f, 0.26f),
        RangeRing: new(0.54f, 0.19f, 0.11f, 0.48f),
        RangeRingLabel: new(0.68f, 0.26f, 0.15f, 0.78f),
        CardinalLabel: new(0.80f, 0.32f, 0.17f, 0.90f),
        WindBarb: new(0.76f, 0.30f, 0.16f, 0.88f),
        WindText: new(0.74f, 0.29f, 0.16f, 0.88f),
        AirfieldRunway: new(0.86f, 0.36f, 0.19f, 0.92f),
        AirfieldRunwayCasing: new(0.06f, 0.04f, 0.04f, 0.85f),
        AirfieldLabel: new(0.84f, 0.35f, 0.19f, 0.90f),
        CityDot: new(0.56f, 0.22f, 0.13f, 0.78f),
        CityLabel: new(0.62f, 0.25f, 0.14f, 0.80f),
        PlayerSymbol: new(0.92f, 0.44f, 0.20f, 0.96f),
        PlayerOutline: new(0.06f, 0.03f, 0.03f, 0.92f),
        HeadingVector: new(0.86f, 0.34f, 0.15f, 0.84f),
        FriendlyColor: new(0.32f, 0.50f, 0.64f, 0.88f),
        EnemyColor: new(0.90f, 0.24f, 0.16f, 0.94f),
        BomberColor: new(0.84f, 0.46f, 0.15f, 0.90f),
        StrikeTargetColor: new(0.88f, 0.38f, 0.14f, 0.92f),
        FooterBackground: new(0.038f, 0.028f, 0.032f, 0.93f),
        FooterText: new(0.70f, 0.28f, 0.16f, 0.88f));

    private struct CandidateAirfield
    {
        public int CatalogIndex;
        public byte PriorityTier;
        public double U;
        public double V;
        public double DistanceSq;
    }

    private struct CandidateCity
    {
        public int CatalogIndex;
        public double U;
        public double V;
        public double SortKey;
        public double DistanceSq;
    }

    private struct LabelBox
    {
        public double MinU;
        public double MaxU;
        public double MinV;
        public double MaxV;
    }

    private KneeboardAirfieldEntry[] _airfieldCatalog = Array.Empty<KneeboardAirfieldEntry>();
    private KneeboardCityEntry[] _cityCatalog = Array.Empty<KneeboardCityEntry>();

    private readonly CandidateAirfield[] _airfieldScratch = new CandidateAirfield[MaxVisibleAirfields + 1];
    private readonly CandidateCity[] _cityScratch = new CandidateCity[MaxVisibleCities + 1];
    private readonly LabelBox[] _placedLabels = new LabelBox[MaxVisibleAirfields + MaxVisibleCities + 4];
    private int _placedLabelCount;

    private readonly KneeboardProjectedAirfield[] _projectedAirfields = new KneeboardProjectedAirfield[MaxVisibleAirfields];
    private readonly KneeboardProjectedCity[] _projectedCities = new KneeboardProjectedCity[MaxVisibleCities];
    private readonly KneeboardProjectedEntity[] _projectedEntities = new KneeboardProjectedEntity[MaxEntities];
    private readonly KneeboardEntityInput[] _stagedEntities = new KneeboardEntityInput[MaxEntities];

    private readonly double[] _verticalGridUs = new double[MaxGridLinesPerAxis];
    private readonly double[] _horizontalGridVs = new double[MaxGridLinesPerAxis];

    private int _airfieldCount;
    private int _cityCount;
    private int _entityCount;
    private int _stagedEntityCount;
    private int _verticalGridCount;
    private int _horizontalGridCount;

    private int _friendlyCount;
    private int _enemyCount;
    private int _bomberCount;
    private int _strikeTargetCount;

    private KneeboardZoomScale _zoomScale = KneeboardZoomScale.Sector;
    private KneeboardPlayerSnapshot _player;
    private KneeboardPalette _palette = DayPalette;
    private KneeboardWindBarb _windBarb;

    public KneeboardZoomScale ZoomScale => _zoomScale;

    public KneeboardZoomSpec ActiveZoom => ZoomSpecs[(int)_zoomScale];

    public KneeboardPlayerSnapshot Player => _player;

    public KneeboardPalette Palette => _palette;

    public KneeboardWindBarb WindBarb => _windBarb;

    public double InnerRingRadiusUv =>
        ActiveZoom.InnerRingKm * 1000.0 / (2.0 * ActiveZoom.HalfExtentMeters);

    public double OuterRingRadiusUv =>
        ActiveZoom.OuterRingKm * 1000.0 / (2.0 * ActiveZoom.HalfExtentMeters);

    public ReadOnlySpan<KneeboardProjectedAirfield> VisibleAirfields =>
        _projectedAirfields.AsSpan(0, _airfieldCount);

    public ReadOnlySpan<KneeboardProjectedCity> VisibleCities =>
        _projectedCities.AsSpan(0, _cityCount);

    public ReadOnlySpan<KneeboardProjectedEntity> VisibleEntities =>
        _projectedEntities.AsSpan(0, _entityCount);

    public ReadOnlySpan<double> VerticalGridUs =>
        _verticalGridUs.AsSpan(0, _verticalGridCount);

    public ReadOnlySpan<double> HorizontalGridVs =>
        _horizontalGridVs.AsSpan(0, _horizontalGridCount);

    public int FriendlyCount => _friendlyCount;
    public int EnemyCount => _enemyCount;
    public int BomberCount => _bomberCount;
    public int StrikeTargetCount => _strikeTargetCount;

    public static KneeboardZoomSpec SpecFor(KneeboardZoomScale scale)
    {
        int idx = (int)scale;
        if (idx < 0 || idx >= ZoomSpecs.Length)
        {
            idx = (int)KneeboardZoomScale.Sector;
        }

        return ZoomSpecs[idx];
    }

    public void SetCatalogs(
        KneeboardAirfieldEntry[]? airfields,
        KneeboardCityEntry[]? cities)
    {
        _airfieldCatalog = airfields ?? Array.Empty<KneeboardAirfieldEntry>();
        _cityCatalog = cities ?? Array.Empty<KneeboardCityEntry>();
    }

    public void SetZoom(KneeboardZoomScale scale)
    {
        int idx = (int)scale;
        if (idx < 0) idx = 0;
        if (idx >= ZoomScaleCount) idx = ZoomScaleCount - 1;
        _zoomScale = (KneeboardZoomScale)idx;
    }

    public void SetZoomIndex(int index) => SetZoom((KneeboardZoomScale)index);

    /// <summary>Zooms in (smaller extent: Continental -&gt; Sector -&gt; Approach).</summary>
    public bool ZoomIn()
    {
        int next = (int)_zoomScale - 1;
        if (next < 0)
        {
            return false;
        }

        _zoomScale = (KneeboardZoomScale)next;
        return true;
    }

    /// <summary>Zooms out (larger extent: Approach -&gt; Sector -&gt; Continental).</summary>
    public bool ZoomOut()
    {
        int next = (int)_zoomScale + 1;
        if (next >= ZoomScaleCount)
        {
            return false;
        }

        _zoomScale = (KneeboardZoomScale)next;
        return true;
    }

    /// <summary>Cycles Approach -&gt; Sector -&gt; Continental -&gt; Approach.</summary>
    public void CycleZoom()
    {
        _zoomScale = (KneeboardZoomScale)(((int)_zoomScale + 1) % ZoomScaleCount);
    }

    public void BeginEntities()
    {
        _stagedEntityCount = 0;
    }

    public void AddEntity(in KneeboardEntityInput entity)
    {
        if (!entity.Alive || _stagedEntityCount >= MaxEntities)
        {
            return;
        }

        _stagedEntities[_stagedEntityCount++] = entity;
    }

    public void Update(in KneeboardPlayerSnapshot rawPlayer)
    {
        double east = FiniteOrZero(rawPlayer.EastM);
        double north = FiniteOrZero(rawPlayer.NorthM);
        double lat = double.IsFinite(rawPlayer.LatDeg)
            ? DeterministicMath.Clamp(rawPlayer.LatDeg, -89.9, 89.9)
            : 0.0;
        double lon = double.IsFinite(rawPlayer.LonDeg)
            ? WrapLongitudeDeg(rawPlayer.LonDeg)
            : 0.0;
        double heading = WrapDegrees(rawPlayer.HeadingDeg);
        double speed = double.IsFinite(rawPlayer.SpeedMs) && rawPlayer.SpeedMs > 0.0
            ? rawPlayer.SpeedMs
            : 0.0;
        double altMsl = FiniteOrZero(rawPlayer.AltitudeMslM);
        double altAgl = double.IsFinite(rawPlayer.AltitudeAglM) && rawPlayer.AltitudeAglM > 0.0
            ? rawPlayer.AltitudeAglM
            : 0.0;
        double windFrom = WrapDegrees(rawPlayer.WindFromHeadingDeg);
        double windSpeed = double.IsFinite(rawPlayer.WindSpeedMs) && rawPlayer.WindSpeedMs > 0.0
            ? rawPlayer.WindSpeedMs
            : 0.0;
        double sunElev = double.IsFinite(rawPlayer.SunElevationDeg)
            ? rawPlayer.SunElevationDeg
            : 45.0;

        _player = new KneeboardPlayerSnapshot(
            east, north, lat, lon, rawPlayer.UseGlobeGeodetic,
            heading, speed, altMsl, altAgl, windFrom, windSpeed, sunElev);

        _palette = EvaluatePalette(sunElev);
        _windBarb = ComputeWindBarb(windFrom, windSpeed);

        KneeboardZoomSpec zoom = ActiveZoom;
        double halfExtent = zoom.HalfExtentMeters;
        double cosLat = DeterministicMath.Cos(lat * DeterministicMath.DegToRad);
        if (cosLat < 0.05) cosLat = 0.05;

        ComputeGridLines(east, north, lat, lon, rawPlayer.UseGlobeGeodetic, cosLat, halfExtent, zoom.GridSpacingMeters);

        _placedLabelCount = 0;
        // Reserve central player aircraft box and range-ring label spots (155° SSE radial) so labels never collide.
        AddPlacedLabel(0.455, 0.545, 0.455, 0.545);
        const double ringSin = 0.42261826;
        const double ringCosDown = 0.90630779;
        double rIn = InnerRingRadiusUv;
        double rOut = OuterRingRadiusUv;
        AddPlacedLabel(0.5 + rIn * ringSin - 0.06, 0.5 + rIn * ringSin + 0.06, 0.5 + rIn * ringCosDown - 0.03, 0.5 + rIn * ringCosDown + 0.04);
        AddPlacedLabel(0.5 + rOut * ringSin - 0.06, 0.5 + rOut * ringSin + 0.06, 0.5 + rOut * ringCosDown - 0.03, 0.5 + rOut * ringCosDown + 0.04);

        if (halfExtent >= 150_000.0)
        {
            ProjectCities(east, north, lat, lon, rawPlayer.UseGlobeGeodetic, cosLat, halfExtent);
            ProjectAirfields(east, north, lat, lon, rawPlayer.UseGlobeGeodetic, cosLat, halfExtent);
        }
        else
        {
            ProjectAirfields(east, north, lat, lon, rawPlayer.UseGlobeGeodetic, cosLat, halfExtent);
            ProjectCities(east, north, lat, lon, rawPlayer.UseGlobeGeodetic, cosLat, halfExtent);
        }
        ProjectEntities(east, north, lat, lon, rawPlayer.UseGlobeGeodetic, cosLat, halfExtent);
    }

    public static double WrapDegrees(double degrees)
    {
        if (!double.IsFinite(degrees))
        {
            return 0.0;
        }

        double wrapped = degrees % 360.0;
        if (wrapped < 0.0)
        {
            wrapped += 360.0;
        }

        if (wrapped >= 360.0)
        {
            wrapped = 0.0;
        }

        return wrapped;
    }

    public static double WrapLongitudeDeg(double lonDeg)
    {
        if (!double.IsFinite(lonDeg))
        {
            return 0.0;
        }

        double wrapped = (lonDeg + 180.0) % 360.0;
        if (wrapped < 0.0)
        {
            wrapped += 360.0;
        }

        return wrapped - 180.0;
    }

    public static float ComputeNightFactor(double sunElevationDeg)
    {
        if (!double.IsFinite(sunElevationDeg) || sunElevationDeg >= NightBlendStartSunElevationDeg)
        {
            return 0.0f;
        }

        if (sunElevationDeg <= NightBlendFullSunElevationDeg)
        {
            return 1.0f;
        }

        double t = (NightBlendStartSunElevationDeg - sunElevationDeg)
            / (NightBlendStartSunElevationDeg - NightBlendFullSunElevationDeg);
        return (float)(t * t * (3.0 - 2.0 * t));
    }

    public static KneeboardPalette EvaluatePalette(double sunElevationDeg)
    {
        float night = ComputeNightFactor(sunElevationDeg);
        if (night <= 0.0f)
        {
            return DayPalette;
        }

        if (night >= 1.0f)
        {
            return NightPalette;
        }

        return new KneeboardPalette(
            NightFactor: night,
            BezelBackground: KneeboardRgba.Lerp(DayPalette.BezelBackground, NightPalette.BezelBackground, night),
            BezelBorder: KneeboardRgba.Lerp(DayPalette.BezelBorder, NightPalette.BezelBorder, night),
            InnerRule: KneeboardRgba.Lerp(DayPalette.InnerRule, NightPalette.InnerRule, night),
            HeaderBackground: KneeboardRgba.Lerp(DayPalette.HeaderBackground, NightPalette.HeaderBackground, night),
            HeaderText: KneeboardRgba.Lerp(DayPalette.HeaderText, NightPalette.HeaderText, night),
            HeaderSubtext: KneeboardRgba.Lerp(DayPalette.HeaderSubtext, NightPalette.HeaderSubtext, night),
            HeaderAccent: KneeboardRgba.Lerp(DayPalette.HeaderAccent, NightPalette.HeaderAccent, night),
            ChartBackground: KneeboardRgba.Lerp(DayPalette.ChartBackground, NightPalette.ChartBackground, night),
            GridLine: KneeboardRgba.Lerp(DayPalette.GridLine, NightPalette.GridLine, night),
            RangeRing: KneeboardRgba.Lerp(DayPalette.RangeRing, NightPalette.RangeRing, night),
            RangeRingLabel: KneeboardRgba.Lerp(DayPalette.RangeRingLabel, NightPalette.RangeRingLabel, night),
            CardinalLabel: KneeboardRgba.Lerp(DayPalette.CardinalLabel, NightPalette.CardinalLabel, night),
            WindBarb: KneeboardRgba.Lerp(DayPalette.WindBarb, NightPalette.WindBarb, night),
            WindText: KneeboardRgba.Lerp(DayPalette.WindText, NightPalette.WindText, night),
            AirfieldRunway: KneeboardRgba.Lerp(DayPalette.AirfieldRunway, NightPalette.AirfieldRunway, night),
            AirfieldRunwayCasing: KneeboardRgba.Lerp(DayPalette.AirfieldRunwayCasing, NightPalette.AirfieldRunwayCasing, night),
            AirfieldLabel: KneeboardRgba.Lerp(DayPalette.AirfieldLabel, NightPalette.AirfieldLabel, night),
            CityDot: KneeboardRgba.Lerp(DayPalette.CityDot, NightPalette.CityDot, night),
            CityLabel: KneeboardRgba.Lerp(DayPalette.CityLabel, NightPalette.CityLabel, night),
            PlayerSymbol: KneeboardRgba.Lerp(DayPalette.PlayerSymbol, NightPalette.PlayerSymbol, night),
            PlayerOutline: KneeboardRgba.Lerp(DayPalette.PlayerOutline, NightPalette.PlayerOutline, night),
            HeadingVector: KneeboardRgba.Lerp(DayPalette.HeadingVector, NightPalette.HeadingVector, night),
            FriendlyColor: KneeboardRgba.Lerp(DayPalette.FriendlyColor, NightPalette.FriendlyColor, night),
            EnemyColor: KneeboardRgba.Lerp(DayPalette.EnemyColor, NightPalette.EnemyColor, night),
            BomberColor: KneeboardRgba.Lerp(DayPalette.BomberColor, NightPalette.BomberColor, night),
            StrikeTargetColor: KneeboardRgba.Lerp(DayPalette.StrikeTargetColor, NightPalette.StrikeTargetColor, night),
            FooterBackground: KneeboardRgba.Lerp(DayPalette.FooterBackground, NightPalette.FooterBackground, night),
            FooterText: KneeboardRgba.Lerp(DayPalette.FooterText, NightPalette.FooterText, night));
    }

    /// <summary>
    /// Converts a wind velocity vector (m/s blowing TO east/north) into meteorological
    /// wind-from heading degrees and wind speed (m/s).
    /// </summary>
    public static void ComputeWindFromEnu(
        double windToEastMs,
        double windToNorthMs,
        out double fromHeadingDeg,
        out double speedMs)
    {
        if (!double.IsFinite(windToEastMs) || !double.IsFinite(windToNorthMs))
        {
            fromHeadingDeg = 0.0;
            speedMs = 0.0;
            return;
        }

        double magSq = windToEastMs * windToEastMs + windToNorthMs * windToNorthMs;
        if (magSq < 1e-6)
        {
            fromHeadingDeg = 0.0;
            speedMs = 0.0;
            return;
        }

        speedMs = DeterministicMath.Sqrt(magSq);
        double fromRad = DeterministicMath.Atan2(-windToEastMs, -windToNorthMs);
        fromHeadingDeg = WrapDegrees(fromRad / DeterministicMath.DegToRad);
    }

    public static KneeboardWindBarb ComputeWindBarb(double fromHeadingDeg, double speedMs)
    {
        double safeFrom = WrapDegrees(fromHeadingDeg);
        double safeSpeedMs = double.IsFinite(speedMs) && speedMs > 0.0 ? speedMs : 0.0;
        double speedKt = safeSpeedMs * KnotsPerMs;
        double rad = safeFrom * DeterministicMath.DegToRad;
        double shaftX = DeterministicMath.Sin(rad);
        double shaftY = -DeterministicMath.Cos(rad);

        if (speedKt < 2.5)
        {
            return new KneeboardWindBarb(safeFrom, speedKt, shaftX, shaftY, 0, 0, 0, IsCalm: true);
        }

        int roundedFive = (int)Math.Floor((speedKt + 2.5) / 5.0) * 5;
        int pennants = roundedFive / 50;
        int rem = roundedFive - pennants * 50;
        int fullFeathers = rem / 10;
        int halfFeathers = (rem - fullFeathers * 10) >= 5 ? 1 : 0;

        if (pennants > 3) pennants = 3;
        return new KneeboardWindBarb(safeFrom, speedKt, shaftX, shaftY, pennants, fullFeathers, halfFeathers, IsCalm: false);
    }

    public static bool ProjectEnu(
        double playerEastM,
        double playerNorthM,
        double targetEastM,
        double targetNorthM,
        double halfExtentMeters,
        out double u,
        out double v,
        out double distanceSq)
    {
        if (!double.IsFinite(playerEastM) || !double.IsFinite(playerNorthM)
            || !double.IsFinite(targetEastM) || !double.IsFinite(targetNorthM)
            || !double.IsFinite(halfExtentMeters) || halfExtentMeters <= 1.0)
        {
            u = 0.5;
            v = 0.5;
            distanceSq = double.PositiveInfinity;
            return false;
        }

        double dE = targetEastM - playerEastM;
        double dN = targetNorthM - playerNorthM;
        double span = 2.0 * halfExtentMeters;
        u = 0.5 + dE / span;
        v = 0.5 - dN / span;
        distanceSq = dE * dE + dN * dN;
        return u >= 0.0 && u <= 1.0 && v >= 0.0 && v <= 1.0;
    }

    public static bool ProjectGeodetic(
        double playerLatDeg,
        double playerLonDeg,
        double targetLatDeg,
        double targetLonDeg,
        double halfExtentMeters,
        out double u,
        out double v,
        out double distanceSq)
    {
        if (!double.IsFinite(playerLatDeg) || !double.IsFinite(playerLonDeg)
            || !double.IsFinite(targetLatDeg) || !double.IsFinite(targetLonDeg)
            || !double.IsFinite(halfExtentMeters) || halfExtentMeters <= 1.0)
        {
            u = 0.5;
            v = 0.5;
            distanceSq = double.PositiveInfinity;
            return false;
        }

        double cosLat = DeterministicMath.Cos(playerLatDeg * DeterministicMath.DegToRad);
        if (cosLat < 0.05) cosLat = 0.05;
        return ProjectGeodeticWithCos(
            playerLatDeg, playerLonDeg, cosLat, targetLatDeg, targetLonDeg,
            halfExtentMeters, out u, out v, out distanceSq);
    }

    /// <summary>
    /// Shortens catalog airfield names once at load time into crisp 1944 chart labels
    /// (e.g. "Normandy — Carpiquet Airfield (ALG)" -&gt; "Carpiquet ALG").
    /// </summary>
    public static string ShortenAirfieldName(string? fullName)
    {
        if (string.IsNullOrWhiteSpace(fullName))
        {
            return "Airfield";
        }

        string s = fullName.Trim();
        int emDash = s.IndexOf('—');
        if (emDash >= 0 && emDash + 1 < s.Length)
        {
            s = s.Substring(emDash + 1).Trim();
        }

        s = s.Replace(" Airfield (ALG)", " ALG", StringComparison.Ordinal);
        s = s.Replace(" (Fliegerhorst)", "", StringComparison.Ordinal);
        s = s.Replace(" (Feldflugplatz)", "", StringComparison.Ordinal);
        s = s.Replace(" (Forward Grass Strip)", "", StringComparison.Ordinal);
        s = s.Replace(" (Erprobungsstelle)", "", StringComparison.Ordinal);
        s = s.Replace(" (Aerodrome)", "", StringComparison.Ordinal);
        s = s.Replace(" (ALG)", "", StringComparison.Ordinal);
        s = s.Replace("Sainte-Croix-sur-Mer", "Ste-Croix", StringComparison.Ordinal);
        s = s.Replace("Saint-Pierre-du-Mont", "St-Pierre", StringComparison.Ordinal);

        s = s.Trim();
        if (s.Length > 20)
        {
            s = s.Substring(0, 19).TrimEnd() + ".";
        }

        return s.Length > 0 ? s : "Airfield";
    }

    private static bool ProjectGeodeticWithCos(
        double playerLatDeg,
        double playerLonDeg,
        double cosLat,
        double targetLatDeg,
        double targetLonDeg,
        double halfExtentMeters,
        out double u,
        out double v,
        out double distanceSq)
    {
        double dLat = targetLatDeg - playerLatDeg;
        double dLon = WrapLongitudeDeg(targetLonDeg - playerLonDeg);
        double dN = dLat * MetersPerDegreeLat;
        double dE = dLon * MetersPerDegreeLat * cosLat;
        double span = 2.0 * halfExtentMeters;
        u = 0.5 + dE / span;
        v = 0.5 - dN / span;
        distanceSq = dE * dE + dN * dN;
        return u >= 0.0 && u <= 1.0 && v >= 0.0 && v <= 1.0;
    }

    private void ComputeGridLines(
        double playerEastM,
        double playerNorthM,
        double playerLatDeg,
        double playerLonDeg,
        bool useGlobeGeodetic,
        double cosLat,
        double halfExtentMeters,
        double spacingMeters)
    {
        _verticalGridCount = 0;
        _horizontalGridCount = 0;

        if (!double.IsFinite(spacingMeters) || spacingMeters <= 100.0)
        {
            return;
        }

        double anchorEast = useGlobeGeodetic
            ? playerLonDeg * MetersPerDegreeLat * cosLat
            : playerEastM;
        double anchorNorth = useGlobeGeodetic
            ? playerLatDeg * MetersPerDegreeLat
            : playerNorthM;

        double span = 2.0 * halfExtentMeters;
        double minEast = anchorEast - halfExtentMeters;
        double maxEast = anchorEast + halfExtentMeters;
        double firstEast = Math.Ceiling(minEast / spacingMeters) * spacingMeters;
        for (double e = firstEast; e <= maxEast && _verticalGridCount < MaxGridLinesPerAxis; e += spacingMeters)
        {
            double u = 0.5 + (e - anchorEast) / span;
            if (u > 0.01 && u < 0.99)
            {
                _verticalGridUs[_verticalGridCount++] = u;
            }
        }

        double minNorth = anchorNorth - halfExtentMeters;
        double maxNorth = anchorNorth + halfExtentMeters;
        double firstNorth = Math.Ceiling(minNorth / spacingMeters) * spacingMeters;
        for (double n = firstNorth; n <= maxNorth && _horizontalGridCount < MaxGridLinesPerAxis; n += spacingMeters)
        {
            double v = 0.5 - (n - anchorNorth) / span;
            if (v > 0.01 && v < 0.99)
            {
                _horizontalGridVs[_horizontalGridCount++] = v;
            }
        }
    }

    private void ProjectAirfields(
        double playerEastM,
        double playerNorthM,
        double playerLatDeg,
        double playerLonDeg,
        bool useGlobeGeodetic,
        double cosLat,
        double halfExtentMeters)
    {
        bool isContinental = halfExtentMeters >= 150_000.0;
        bool isSector = !isContinental && halfExtentMeters >= 50_000.0;
        int count = 0;
        KneeboardAirfieldEntry[] catalog = _airfieldCatalog;
        for (int i = 0; i < catalog.Length; i++)
        {
            ref readonly KneeboardAirfieldEntry af = ref catalog[i];
            if (isContinental && !af.IsDefault && af.Tier > 1)
            {
                continue;
            }

            bool inBounds = useGlobeGeodetic
                ? ProjectGeodeticWithCos(
                    playerLatDeg, playerLonDeg, cosLat, af.LatDeg, af.LonDeg,
                    halfExtentMeters, out double u, out double v, out double distSq)
                : ProjectEnu(
                    playerEastM, playerNorthM, af.EastM, af.NorthM,
                    halfExtentMeters, out u, out v, out distSq);

            if (!inBounds || u < ChartPadUv || u > 1.0 - ChartPadUv || v < ChartPadUv || v > 1.0 - ChartPadUv)
            {
                continue;
            }

            byte prio = isSector
                ? (af.IsDefault ? (byte)0 : (byte)(af.Tier < 1 ? 1 : af.Tier > 3 ? 3 : af.Tier))
                : (byte)1;

            int pos = count;
            if (count < MaxVisibleAirfields)
            {
                count++;
            }
            else if (IsWorseAirfield(prio, distSq, i, in _airfieldScratch[count - 1], isSector))
            {
                continue;
            }
            else
            {
                pos = count - 1;
            }

            while (pos > 0)
            {
                ref readonly CandidateAirfield prev = ref _airfieldScratch[pos - 1];
                if (!IsWorseAirfield(prev.PriorityTier, prev.DistanceSq, prev.CatalogIndex, prio, distSq, i, isSector))
                {
                    break;
                }

                _airfieldScratch[pos] = prev;
                pos--;
            }

            _airfieldScratch[pos] = new CandidateAirfield
            {
                CatalogIndex = i,
                PriorityTier = prio,
                U = u,
                V = v,
                DistanceSq = distSq,
            };
        }

        _airfieldCount = count;
        double span = 2.0 * halfExtentMeters;
        for (int i = 0; i < count; i++)
        {
            ref readonly CandidateAirfield c = ref _airfieldScratch[i];
            ref readonly KneeboardAirfieldEntry af = ref catalog[c.CatalogIndex];
            double hdg = WrapDegrees(af.HeadingDeg);
            double hdgRad = hdg * DeterministicMath.DegToRad;
            double lenM = double.IsFinite(af.LengthMeters) && af.LengthMeters > 200.0
                ? af.LengthMeters
                : 1200.0;
            double halfLenUv = DeterministicMath.Clamp((0.5 * lenM) / span, MinRunwayHalfUv, MaxRunwayHalfUv);
            double halfU = DeterministicMath.Sin(hdgRad) * halfLenUv;
            double halfV = -DeterministicMath.Cos(hdgRad) * halfLenUv;

            string label = af.ShortLabel ?? "";
            double boxW = EstimateLabelWidthUv(label);
            const double boxH = 0.044;
            bool nearCenter = DeterministicMath.Abs(c.U - 0.5) < 0.05 && DeterministicMath.Abs(c.V - 0.5) < 0.05;
            double padU = nearCenter ? 0.055 : 0.026;
            double padV = nearCenter ? 0.045 : 0.020;
            bool showLabel = TryPlaceLabel(c.U, c.V, boxW, boxH, padU, padV, out sbyte alignX, out sbyte alignY);

            _projectedAirfields[i] = new KneeboardProjectedAirfield(
                label,
                c.U,
                c.V,
                hdg,
                halfU,
                halfV,
                DeterministicMath.Sqrt(c.DistanceSq),
                showLabel,
                alignX,
                alignY,
                af.IsDefault);
        }
    }

    private static bool IsWorseAirfield(
        byte prioA,
        double distSqA,
        int idxA,
        in CandidateAirfield b,
        bool prioritizeTier) =>
        IsWorseAirfield(prioA, distSqA, idxA, b.PriorityTier, b.DistanceSq, b.CatalogIndex, prioritizeTier);

    private static bool IsWorseAirfield(
        byte prioA,
        double distSqA,
        int idxA,
        byte prioB,
        double distSqB,
        int idxB,
        bool prioritizeTier)
    {
        if (prioritizeTier && prioA != prioB)
        {
            return prioA > prioB;
        }

        if (distSqA != distSqB)
        {
            return distSqA > distSqB;
        }

        return idxA > idxB;
    }

    private void ProjectCities(
        double playerEastM,
        double playerNorthM,
        double playerLatDeg,
        double playerLonDeg,
        bool useGlobeGeodetic,
        double cosLat,
        double halfExtentMeters)
    {
        int count = 0;
        KneeboardCityEntry[] catalog = _cityCatalog;
        for (int i = 0; i < catalog.Length; i++)
        {
            ref readonly KneeboardCityEntry city = ref catalog[i];
            bool inBounds = useGlobeGeodetic
                ? ProjectGeodeticWithCos(
                    playerLatDeg, playerLonDeg, cosLat, city.LatDeg, city.LonDeg,
                    halfExtentMeters, out double u, out double v, out double distSq)
                : ProjectEnu(
                    playerEastM, playerNorthM, city.EastM, city.NorthM,
                    halfExtentMeters, out u, out v, out distSq);

            if (!inBounds || u < CityPadUv || u > 1.0 - CityPadUv || v < CityPadUv || v > 1.0 - CityPadUv)
            {
                continue;
            }

            // Slight preference for capitals so London/Paris stay visible on sector/continental charts.
            double sortKey = city.IsCapital ? distSq * 0.45 : distSq;

            int pos = count;
            if (count < MaxVisibleCities)
            {
                count++;
            }
            else if (sortKey > _cityScratch[count - 1].SortKey
                || (sortKey == _cityScratch[count - 1].SortKey && i >= _cityScratch[count - 1].CatalogIndex))
            {
                continue;
            }
            else
            {
                pos = count - 1;
            }

            while (pos > 0)
            {
                ref readonly CandidateCity prev = ref _cityScratch[pos - 1];
                if (prev.SortKey < sortKey || (prev.SortKey == sortKey && prev.CatalogIndex < i))
                {
                    break;
                }

                _cityScratch[pos] = prev;
                pos--;
            }

            _cityScratch[pos] = new CandidateCity
            {
                CatalogIndex = i,
                U = u,
                V = v,
                SortKey = sortKey,
                DistanceSq = distSq,
            };
        }

        int accepted = 0;
        for (int i = 0; i < count; i++)
        {
            ref readonly CandidateCity c = ref _cityScratch[i];
            ref readonly KneeboardCityEntry city = ref catalog[c.CatalogIndex];
            string label = city.Label ?? "";
            double boxW = EstimateLabelWidthUv(label);
            const double boxH = 0.044;
            if (!TryPlaceLabel(c.U, c.V, boxW, boxH, 0.018, 0.016, out sbyte alignX, out sbyte alignY))
            {
                continue;
            }

            _projectedCities[accepted++] = new KneeboardProjectedCity(
                label,
                c.U,
                c.V,
                DeterministicMath.Sqrt(c.DistanceSq),
                alignX,
                alignY,
                city.IsCapital);
        }

        _cityCount = accepted;
    }

    private void ProjectEntities(
        double playerEastM,
        double playerNorthM,
        double playerLatDeg,
        double playerLonDeg,
        bool useGlobeGeodetic,
        double cosLat,
        double halfExtentMeters)
    {
        _entityCount = 0;
        _friendlyCount = 0;
        _enemyCount = 0;
        _bomberCount = 0;
        _strikeTargetCount = 0;

        for (int i = 0; i < _stagedEntityCount; i++)
        {
            ref readonly KneeboardEntityInput e = ref _stagedEntities[i];
            if (!e.Alive)
            {
                continue;
            }

            switch (e.Kind)
            {
                case KneeboardEntityKind.FriendlyWingman: _friendlyCount++; break;
                case KneeboardEntityKind.EnemyFighter: _enemyCount++; break;
                case KneeboardEntityKind.Bomber: _bomberCount++; break;
                case KneeboardEntityKind.StrikeTarget: _strikeTargetCount++; break;
            }

            bool inBounds = useGlobeGeodetic
                ? ProjectGeodeticWithCos(
                    playerLatDeg, playerLonDeg, cosLat, e.LatDeg, e.LonDeg,
                    halfExtentMeters, out double u, out double v, out double distSq)
                : ProjectEnu(
                    playerEastM, playerNorthM, e.EastM, e.NorthM,
                    halfExtentMeters, out u, out v, out distSq);

            if (!inBounds || u < 0.02 || u > 0.98 || v < 0.02 || v > 0.98)
            {
                continue;
            }

            _projectedEntities[_entityCount++] = new KneeboardProjectedEntity(
                e.Kind,
                u,
                v,
                WrapDegrees(e.HeadingDeg),
                DeterministicMath.Sqrt(distSq));
        }
    }

    private static double EstimateLabelWidthUv(string label)
    {
        // Roughly 6.2 px per character on a ~324 px wide chart => ~0.019 UV per char.
        double w = 0.024 + label.Length * 0.0185;
        return DeterministicMath.Clamp(w, 0.08, 0.42);
    }

    private bool TryPlaceLabel(
        double anchorU,
        double anchorV,
        double boxW,
        double boxH,
        double padU,
        double padV,
        out sbyte alignX,
        out sbyte alignY)
    {
        // Try 4 quadrants around the symbol: right-down, right-up, left-down, left-up.
        for (int attempt = 0; attempt < 4; attempt++)
        {
            sbyte sx = (attempt == 0 || attempt == 1) ? (sbyte)1 : (sbyte)-1;
            sbyte sy = (attempt == 0 || attempt == 2) ? (sbyte)1 : (sbyte)-1;

            double minU = sx > 0 ? anchorU + padU : anchorU - padU - boxW;
            double maxU = minU + boxW;
            double minV = sy > 0 ? anchorV + padV : anchorV - padV - boxH;
            double maxV = minV + boxH;

            // Stay inside chart edges (keep clear of top/bottom cardinal letters and wind badge).
            if (minU < 0.03 || maxU > 0.97 || minV < 0.055 || maxV > 0.955)
            {
                continue;
            }

            // Avoid top-right wind barb corner.
            if (maxU > 0.79 && minV < 0.21)
            {
                continue;
            }

            if (!OverlapsAnyPlacedLabel(minU, maxU, minV, maxV))
            {
                AddPlacedLabel(minU, maxU, minV, maxV);
                alignX = sx;
                alignY = sy;
                return true;
            }
        }

        alignX = 1;
        alignY = 1;
        return false;
    }

    private bool OverlapsAnyPlacedLabel(double minU, double maxU, double minV, double maxV)
    {
        for (int i = 0; i < _placedLabelCount; i++)
        {
            ref readonly LabelBox b = ref _placedLabels[i];
            if (minU < b.MaxU && maxU > b.MinU && minV < b.MaxV && maxV > b.MinV)
            {
                return true;
            }
        }

        return false;
    }

    private void AddPlacedLabel(double minU, double maxU, double minV, double maxV)
    {
        if (_placedLabelCount < _placedLabels.Length)
        {
            _placedLabels[_placedLabelCount++] = new LabelBox
            {
                MinU = minU,
                MaxU = maxU,
                MinV = minV,
                MaxV = maxV,
            };
        }
    }

    private static double FiniteOrZero(double value) => double.IsFinite(value) ? value : 0.0;
}
