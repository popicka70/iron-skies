using System;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.World;

/// <summary>Display mode for the unified dual-size in-game navigation map (ADR-0071 / Spec 0171).</summary>
public enum NavMapDisplayMode : byte
{
    Hidden = 0,
    Compact = 1,
    Large = 2,
}

/// <summary>User-toggleable military navigation chart layers.</summary>
[Flags]
public enum NavMapLayers : ushort
{
    None = 0,
    Relief = 1 << 0,
    Water = 1 << 1,
    RailAndRoads = 1 << 2,
    Places = 1 << 3,
    Airfields = 1 << 4,
    Tactical = 1 << 5,
    Grid = 1 << 6,
    All = Relief | Water | RailAndRoads | Places | Airfields | Tactical | Grid,
}

/// <summary>Named military chart scale preset.</summary>
public readonly record struct NavZoomPreset(
    double HalfExtentMeters,
    double InnerRingKm,
    double OuterRingKm,
    double GridSpacingMeters,
    string ShortCode,
    string ScaleLabel);

/// <summary>Live cursor telemetry under the mouse pointer on the navigation chart.</summary>
public readonly record struct NavCursorTelemetry(
    bool Valid,
    double LatDeg,
    double LonDeg,
    double EastM,
    double NorthM,
    double ElevationM,
    bool HasElevation,
    double BearingFromPlayerDeg,
    int ClockFromPlayer,
    double DistanceFromPlayerKm,
    double EteSeconds);

/// <summary>Interactive military navigation ruler leg (True Bearing, Reciprocal, Distance, ETE).</summary>
public readonly record struct NavRulerMeasurement(
    bool Active,
    bool HasAnchorB,
    double StartLatDeg,
    double StartLonDeg,
    double StartEastM,
    double StartNorthM,
    double EndLatDeg,
    double EndLonDeg,
    double EndEastM,
    double EndNorthM,
    double BearingDeg,
    double ReciprocalDeg,
    double DistanceKm,
    double EteSeconds);

/// <summary>Clamped border pointer when an active GCI/objective reference lies off-chart.</summary>
public readonly record struct NavOffscreenPointer(
    double EdgeU,
    double EdgeV,
    double BearingDeg,
    double DistanceKm);

/// <summary>One breadcrumb position sample for the pilot's dead-reckoning track.</summary>
public readonly record struct NavTrailSample(
    double EastM,
    double NorthM,
    double LatDeg,
    double LonDeg);

/// <summary>
/// Pure, engine-free, deterministic, zero-allocation viewport camera, pan/zoom, cursor
/// telemetry, navigation ruler, flight trail, and off-screen bearing-pointer model shared
/// by both Compact and Large military navigation charts (ADR-0071 / Spec 0171).
/// </summary>
public sealed class NavigationChartViewportModel
{
    public const double MinHalfExtentMeters = 5_000.0;
    public const double MaxHalfExtentMeters = 500_000.0;
    public const int TrailCapacity = 64;
    private const double MetersPerDegLat = 111_132.92;
    private const double TrailMinStepMetersSq = 450.0 * 450.0;

    public static readonly NavZoomPreset[] Presets =
    [
        new(10_000.0,   3.0,   6.0,   2_500.0, "TACT", "TACT 10 km"),
        new(25_000.0,   8.0,  16.0,   5_000.0, "APPR", "APPR 25 km"),
        new(65_000.0,  20.0,  40.0,  20_000.0, "SECT", "SECT 65 km"),
        new(160_000.0, 50.0, 100.0,  50_000.0, "OPS",  "OPS 160 km"),
        new(360_000.0, 120.0, 240.0, 100_000.0, "THTR", "THTR 360 km"),
    ];

    private readonly NavTrailSample[] _trail = new NavTrailSample[TrailCapacity];
    private int _trailHead;
    private int _trailCount;

    public NavMapDisplayMode DisplayMode { get; private set; } = NavMapDisplayMode.Hidden;
    public NavMapLayers Layers { get; set; } = NavMapLayers.All;

    public double CompactHalfExtentMeters { get; private set; } = 65_000.0;
    public double LargeHalfExtentMeters { get; private set; } = 160_000.0;

    public bool FollowOwnship { get; private set; } = true;
    public bool UseGlobeGeodetic { get; private set; }
    public double CenterEastM { get; private set; }
    public double CenterNorthM { get; private set; }
    public double CenterLatDeg { get; private set; }
    public double CenterLonDeg { get; private set; }

    public double PlayerEastM { get; private set; }
    public double PlayerNorthM { get; private set; }
    public double PlayerLatDeg { get; private set; }
    public double PlayerLonDeg { get; private set; }
    public double PlayerHeadingDeg { get; private set; }
    public double PlayerSpeedMs { get; private set; }

    // Interactive ruler state
    public bool RulerModeActive { get; set; }
    private bool _rulerHasStart;
    private bool _rulerHasEnd;
    private double _rulerStartE, _rulerStartN, _rulerStartLat, _rulerStartLon;
    private double _rulerEndE, _rulerEndN, _rulerEndLat, _rulerEndLon;

    public double ActiveHalfExtentMeters =>
        DisplayMode == NavMapDisplayMode.Large ? LargeHalfExtentMeters : CompactHalfExtentMeters;

    public int TrailCount => _trailCount;

    public void SetDisplayMode(NavMapDisplayMode mode)
    {
        DisplayMode = mode;
        if (mode == NavMapDisplayMode.Compact)
        {
            // Compact kneeboard always tracks ownship cleanly.
            FollowOwnship = true;
            SyncCenterToPlayer();
        }
    }

    public void ToggleCompact()
    {
        if (DisplayMode == NavMapDisplayMode.Hidden)
        {
            SetDisplayMode(NavMapDisplayMode.Compact);
        }
        else
        {
            SetDisplayMode(NavMapDisplayMode.Hidden);
        }
    }

    public void ToggleLarge()
    {
        if (DisplayMode == NavMapDisplayMode.Large)
        {
            SetDisplayMode(NavMapDisplayMode.Hidden);
        }
        else
        {
            SetDisplayMode(NavMapDisplayMode.Large);
        }
    }

    public void ToggleExpandCompact()
    {
        SetDisplayMode(DisplayMode == NavMapDisplayMode.Large
            ? NavMapDisplayMode.Compact
            : NavMapDisplayMode.Large);
    }

    public void ToggleLayer(NavMapLayers layer) => Layers ^= layer;
    public bool HasLayer(NavMapLayers layer) => (Layers & layer) != 0;

    public void SetZoomHalfExtent(double halfExtentMeters, bool forLarge)
    {
        double clamped = DeterministicMath.Clamp(
            double.IsFinite(halfExtentMeters) ? halfExtentMeters : 65_000.0,
            MinHalfExtentMeters, MaxHalfExtentMeters);
        if (forLarge) LargeHalfExtentMeters = clamped;
        else CompactHalfExtentMeters = clamped;
    }

    public bool ZoomInStep() => StepZoomPreset(-1);
    public bool ZoomOutStep() => StepZoomPreset(+1);

    private bool StepZoomPreset(int delta)
    {
        bool large = DisplayMode == NavMapDisplayMode.Large;
        double cur = large ? LargeHalfExtentMeters : CompactHalfExtentMeters;
        int nearest = NearestPresetIndex(cur);
        int target = System.Math.Clamp(nearest + delta, 0, Presets.Length - 1);
        double next = Presets[target].HalfExtentMeters;
        if (DeterministicMath.Abs(next - cur) < 1.0)
            return false;
        SetZoomHalfExtent(next, large);
        return true;
    }

    /// <summary>
    /// Smoothly zooms by <paramref name="factor"/> (e.g. 0.78 zoom in, 1.28 zoom out),
    /// keeping the world point under normalized cursor <c>(anchorU, anchorV)</c> fixed when
    /// panning freely on the Large map (0 B).
    /// </summary>
    public void ZoomByFactor(double factor, double anchorU = 0.5, double anchorV = 0.5, double aspect = 1.0)
    {
        if (!double.IsFinite(factor) || factor <= 0.05) return;
        bool large = DisplayMode == NavMapDisplayMode.Large;
        double oldHalfY = large ? LargeHalfExtentMeters : CompactHalfExtentMeters;
        double newHalfY = DeterministicMath.Clamp(oldHalfY * factor, MinHalfExtentMeters, MaxHalfExtentMeters);
        if (DeterministicMath.Abs(newHalfY - oldHalfY) < 1.0) return;

        if (large && !FollowOwnship && double.IsFinite(anchorU) && double.IsFinite(anchorV))
        {
            double safeAspect = aspect > 0.2 ? aspect : 1.0;
            ScreenToWorld(anchorU, anchorV, safeAspect, out double beforeE, out double beforeN, out double beforeLat, out double beforeLon);
            SetZoomHalfExtent(newHalfY, forLarge: true);
            ScreenToWorld(anchorU, anchorV, safeAspect, out double afterE, out double afterN, out double afterLat, out double afterLon);
            if (UseGlobeGeodetic)
            {
                CenterLatDeg = DeterministicMath.Clamp(CenterLatDeg + (beforeLat - afterLat), -85.0, 85.0);
                CenterLonDeg = WrapLon(CenterLonDeg + WrapLon(beforeLon - afterLon));
            }
            else
            {
                CenterEastM += beforeE - afterE;
                CenterNorthM += beforeN - afterN;
            }
            return;
        }

        SetZoomHalfExtent(newHalfY, large);
    }

    /// <summary>Pans the Large map by normalized delta <c>(du, dv)</c> and unlocks ownship follow.</summary>
    public void PanByNormalizedDelta(double du, double dv, double aspect)
    {
        if (!double.IsFinite(du) || !double.IsFinite(dv)) return;
        FollowOwnship = false;
        double safeAspect = aspect > 0.2 ? aspect : 1.0;
        double halfY = ActiveHalfExtentMeters;
        double halfX = halfY * safeAspect;
        double dEast = -du * 2.0 * halfX;
        double dNorth = dv * 2.0 * halfY;

        if (UseGlobeGeodetic)
        {
            double cosLat = DeterministicMath.Max(0.10, DeterministicMath.Cos(CenterLatDeg * DeterministicMath.DegToRad));
            CenterLatDeg = DeterministicMath.Clamp(CenterLatDeg + dNorth / MetersPerDegLat, -85.0, 85.0);
            CenterLonDeg = WrapLon(CenterLonDeg + dEast / (MetersPerDegLat * cosLat));
        }
        else
        {
            CenterEastM += dEast;
            CenterNorthM += dNorth;
        }
    }

    public void FocusOnGeo(double latDeg, double lonDeg, double? halfExtentMeters = null)
    {
        if (!double.IsFinite(latDeg) || !double.IsFinite(lonDeg)) return;
        FollowOwnship = false;
        CenterLatDeg = DeterministicMath.Clamp(latDeg, -85.0, 85.0);
        CenterLonDeg = WrapLon(lonDeg);
        if (halfExtentMeters is double h && double.IsFinite(h))
            SetZoomHalfExtent(h, forLarge: DisplayMode == NavMapDisplayMode.Large);
    }

    public void FocusOnEnu(double eastM, double northM, double? halfExtentMeters = null)
    {
        if (!double.IsFinite(eastM) || !double.IsFinite(northM)) return;
        FollowOwnship = false;
        CenterEastM = eastM;
        CenterNorthM = northM;
        if (halfExtentMeters is double h && double.IsFinite(h))
            SetZoomHalfExtent(h, forLarge: DisplayMode == NavMapDisplayMode.Large);
    }

    public void FitGeoBounds(double minLat, double maxLat, double minLon, double maxLon, double aspect)
    {
        if (!double.IsFinite(minLat) || !double.IsFinite(maxLat)
            || !double.IsFinite(minLon) || !double.IsFinite(maxLon)) return;
        FollowOwnship = false;
        double midLat = 0.5 * (minLat + maxLat);
        double dLon = maxLon - minLon;
        if (dLon < 0.0)
        {
            dLon += 360.0;
        }

        double midLon = WrapLon(minLon + 0.5 * dLon);
        double cosLat = DeterministicMath.Max(0.10, DeterministicMath.Cos(midLat * DeterministicMath.DegToRad));
        double halfNorthM = DeterministicMath.Abs(maxLat - minLat) * 0.5 * MetersPerDegLat;
        double halfEastM = DeterministicMath.Abs(dLon) * 0.5 * MetersPerDegLat * cosLat;
        double safeAspect = aspect > 0.2 ? aspect : 1.0;
        double neededHalfY = DeterministicMath.Max(halfNorthM, halfEastM / safeAspect) * 1.12;
        CenterLatDeg = DeterministicMath.Clamp(midLat, -85.0, 85.0);
        CenterLonDeg = WrapLon(midLon);
        SetZoomHalfExtent(neededHalfY, forLarge: true);
    }

    public void RecenterOnOwnship()
    {
        FollowOwnship = true;
        SyncCenterToPlayer();
    }

    public void UpdatePlayer(
        double eastM,
        double northM,
        double latDeg,
        double lonDeg,
        bool useGlobeGeodetic,
        double headingDeg,
        double speedMs)
    {
        UseGlobeGeodetic = useGlobeGeodetic;
        PlayerEastM = double.IsFinite(eastM) ? eastM : 0.0;
        PlayerNorthM = double.IsFinite(northM) ? northM : 0.0;
        PlayerLatDeg = double.IsFinite(latDeg) ? DeterministicMath.Clamp(latDeg, -89.5, 89.5) : 0.0;
        PlayerLonDeg = double.IsFinite(lonDeg) ? WrapLon(lonDeg) : 0.0;
        PlayerHeadingDeg = NormalizeDeg(headingDeg);
        PlayerSpeedMs = double.IsFinite(speedMs) && speedMs > 0.0 ? speedMs : 0.0;

        if (FollowOwnship || DisplayMode == NavMapDisplayMode.Compact)
        {
            SyncCenterToPlayer();
        }

        RecordTrailSample();
    }

    public void ResetTrail()
    {
        _trailHead = 0;
        _trailCount = 0;
    }

    public NavTrailSample GetTrailSample(int oldestBasedIndex)
    {
        int oldest = (_trailHead - _trailCount + TrailCapacity) % TrailCapacity;
        return _trail[(oldest + oldestBasedIndex) % TrailCapacity];
    }

    public NavZoomPreset NearestPreset() => Presets[NearestPresetIndex(ActiveHalfExtentMeters)];

    public static int NearestPresetIndex(double halfExtentMeters)
    {
        int best = 0;
        double bestErr = double.MaxValue;
        for (int i = 0; i < Presets.Length; i++)
        {
            double err = DeterministicMath.Abs(Presets[i].HalfExtentMeters - halfExtentMeters);
            if (err < bestErr)
            {
                bestErr = err;
                best = i;
            }
        }
        return best;
    }

    public bool ProjectWorldToUv(
        double eastM,
        double northM,
        double latDeg,
        double lonDeg,
        double aspect,
        out double u,
        out double v,
        out double distFromCenterSq)
    {
        double safeAspect = aspect > 0.2 ? aspect : 1.0;
        double halfY = ActiveHalfExtentMeters;
        double halfX = halfY * safeAspect;
        double dE, dN;

        if (UseGlobeGeodetic)
        {
            double cosLat = DeterministicMath.Max(0.08, DeterministicMath.Cos(CenterLatDeg * DeterministicMath.DegToRad));
            dN = (latDeg - CenterLatDeg) * MetersPerDegLat;
            dE = WrapLon(lonDeg - CenterLonDeg) * MetersPerDegLat * cosLat;
        }
        else
        {
            dE = eastM - CenterEastM;
            dN = northM - CenterNorthM;
        }

        u = 0.5 + dE / (2.0 * halfX);
        v = 0.5 - dN / (2.0 * halfY);
        distFromCenterSq = dE * dE + dN * dN;
        return u >= 0.0 && u <= 1.0 && v >= 0.0 && v <= 1.0;
    }

    public void ScreenToWorld(
        double u,
        double v,
        double aspect,
        out double eastM,
        out double northM,
        out double latDeg,
        out double lonDeg)
    {
        double safeAspect = aspect > 0.2 ? aspect : 1.0;
        double halfY = ActiveHalfExtentMeters;
        double halfX = halfY * safeAspect;
        double dE = (u - 0.5) * 2.0 * halfX;
        double dN = (0.5 - v) * 2.0 * halfY;

        eastM = CenterEastM + dE;
        northM = CenterNorthM + dN;

        double cosLat = DeterministicMath.Max(0.08, DeterministicMath.Cos(CenterLatDeg * DeterministicMath.DegToRad));
        latDeg = DeterministicMath.Clamp(CenterLatDeg + dN / MetersPerDegLat, -89.5, 89.5);
        lonDeg = WrapLon(CenterLonDeg + dE / (MetersPerDegLat * cosLat));
    }

    public NavCursorTelemetry EvaluateCursor(
        double u,
        double v,
        double aspect,
        double elevationM = double.NaN)
    {
        if (!double.IsFinite(u) || !double.IsFinite(v) || u < 0.0 || u > 1.0 || v < 0.0 || v > 1.0)
            return default;

        ScreenToWorld(u, v, aspect, out double e, out double n, out double lat, out double lon);
        ComputeLegFromPlayer(e, n, lat, lon, out double brg, out int clock, out double distKm, out double eteS);
        bool hasElev = double.IsFinite(elevationM);
        return new NavCursorTelemetry(
            Valid: true,
            LatDeg: lat,
            LonDeg: lon,
            EastM: e,
            NorthM: n,
            ElevationM: hasElev ? elevationM : 0.0,
            HasElevation: hasElev,
            BearingFromPlayerDeg: brg,
            ClockFromPlayer: clock,
            DistanceFromPlayerKm: distKm,
            EteSeconds: eteS);
    }

    public void ComputeLegFromPlayer(
        double targetEastM,
        double targetNorthM,
        double targetLatDeg,
        double targetLonDeg,
        out double bearingDeg,
        out int clockPosition,
        out double distanceKm,
        out double eteSeconds)
    {
        ComputeLegBetween(
            PlayerEastM, PlayerNorthM, PlayerLatDeg, PlayerLonDeg,
            targetEastM, targetNorthM, targetLatDeg, targetLonDeg,
            UseGlobeGeodetic,
            out bearingDeg,
            out distanceKm);
        clockPosition = ComputeRelativeClock(PlayerHeadingDeg, bearingDeg);
        double speedMs = PlayerSpeedMs >= 15.0 ? PlayerSpeedMs : 0.0;
        eteSeconds = speedMs > 0.0 ? (distanceKm * 1000.0) / speedMs : 0.0;
    }

    public static void ComputeLegBetween(
        double fromE, double fromN, double fromLat, double fromLon,
        double toE, double toN, double toLat, double toLon,
        bool useGlobe,
        out double bearingDeg,
        out double distanceKm)
    {
        double dE, dN;
        if (useGlobe)
        {
            double meanLat = 0.5 * (fromLat + toLat);
            double cosLat = DeterministicMath.Max(0.08, DeterministicMath.Cos(meanLat * DeterministicMath.DegToRad));
            dN = (toLat - fromLat) * MetersPerDegLat;
            dE = WrapLon(toLon - fromLon) * MetersPerDegLat * cosLat;
        }
        else
        {
            dE = toE - fromE;
            dN = toN - fromN;
        }

        double distM = DeterministicMath.Sqrt(dE * dE + dN * dN);
        distanceKm = distM * 0.001;
        bearingDeg = distM > 1.0
            ? NormalizeDeg(DeterministicMath.Atan2(dE, dN) / DeterministicMath.DegToRad)
            : 0.0;
    }

    /// <summary>Computes pilot-relative clock position (1..12, 12 = dead ahead, 3 = right, 6 = behind, 9 = left).</summary>
    public static int ComputeRelativeClock(double ownHeadingDeg, double targetBearingDeg)
    {
        double rel = NormalizeDeg(targetBearingDeg - ownHeadingDeg);
        int hour = ((int)DeterministicMath.Floor((rel + 15.0) / 30.0)) % 12;
        return hour == 0 ? 12 : hour;
    }

    public void ClickRulerPoint(double u, double v, double aspect)
    {
        ScreenToWorld(u, v, aspect, out double e, out double n, out double lat, out double lon);
        if (!_rulerHasStart || _rulerHasEnd)
        {
            _rulerStartE = e; _rulerStartN = n; _rulerStartLat = lat; _rulerStartLon = lon;
            _rulerHasStart = true;
            _rulerHasEnd = false;
        }
        else
        {
            _rulerEndE = e; _rulerEndN = n; _rulerEndLat = lat; _rulerEndLon = lon;
            _rulerHasEnd = true;
        }
    }

    public void ClearRuler()
    {
        _rulerHasStart = false;
        _rulerHasEnd = false;
    }

    public NavRulerMeasurement EvaluateRuler(double hoverU, double hoverV, double aspect, bool hasHover)
    {
        if (!_rulerHasStart && !(RulerModeActive && hasHover))
            return default;

        double sE, sN, sLat, sLon;
        double eE, eN, eLat, eLon;

        if (!_rulerHasStart)
        {
            // Preview leg directly from ownship to cursor when ruler mode is armed.
            sE = PlayerEastM; sN = PlayerNorthM; sLat = PlayerLatDeg; sLon = PlayerLonDeg;
            ScreenToWorld(hoverU, hoverV, aspect, out eE, out eN, out eLat, out eLon);
        }
        else if (_rulerHasEnd)
        {
            sE = _rulerStartE; sN = _rulerStartN; sLat = _rulerStartLat; sLon = _rulerStartLon;
            eE = _rulerEndE; eN = _rulerEndN; eLat = _rulerEndLat; eLon = _rulerEndLon;
        }
        else if (hasHover)
        {
            sE = _rulerStartE; sN = _rulerStartN; sLat = _rulerStartLat; sLon = _rulerStartLon;
            ScreenToWorld(hoverU, hoverV, aspect, out eE, out eN, out eLat, out eLon);
        }
        else
        {
            return default;
        }

        ComputeLegBetween(sE, sN, sLat, sLon, eE, eN, eLat, eLon, UseGlobeGeodetic, out double brg, out double distKm);
        double speedMs = PlayerSpeedMs >= 15.0 ? PlayerSpeedMs : 0.0;
        double eteS = speedMs > 0.0 ? (distKm * 1000.0) / speedMs : 0.0;
        return new NavRulerMeasurement(
            Active: true,
            HasAnchorB: _rulerHasEnd,
            StartLatDeg: sLat, StartLonDeg: sLon, StartEastM: sE, StartNorthM: sN,
            EndLatDeg: eLat, EndLonDeg: eLon, EndEastM: eE, EndNorthM: eN,
            BearingDeg: brg,
            ReciprocalDeg: NormalizeDeg(brg + 180.0),
            DistanceKm: distKm,
            EteSeconds: eteS);
    }

    public bool TryComputeOffscreenPointer(
        double targetEastM,
        double targetNorthM,
        double targetLatDeg,
        double targetLonDeg,
        double aspect,
        out NavOffscreenPointer pointer)
    {
        pointer = default;
        bool inside = ProjectWorldToUv(targetEastM, targetNorthM, targetLatDeg, targetLonDeg, aspect, out double u, out double v, out _);
        if (inside && u >= 0.04 && u <= 0.96 && v >= 0.04 && v <= 0.96)
            return false;

        double du = u - 0.5;
        double dv = v - 0.5;
        double maxAbs = DeterministicMath.Max(DeterministicMath.Abs(du), DeterministicMath.Abs(dv));
        if (maxAbs < 1e-6) return false;

        const double edgeHalf = 0.455;
        double scale = edgeHalf / maxAbs;
        double eu = 0.5 + du * scale;
        double ev = 0.5 + dv * scale;

        ComputeLegFromPlayer(targetEastM, targetNorthM, targetLatDeg, targetLonDeg, out double brg, out _, out double distKm, out _);
        pointer = new NavOffscreenPointer(eu, ev, brg, distKm);
        return true;
    }

    private void SyncCenterToPlayer()
    {
        CenterEastM = PlayerEastM;
        CenterNorthM = PlayerNorthM;
        CenterLatDeg = PlayerLatDeg;
        CenterLonDeg = PlayerLonDeg;
    }

    private void RecordTrailSample()
    {
        if (_trailCount > 0)
        {
            int lastIdx = (_trailHead - 1 + TrailCapacity) % TrailCapacity;
            ref readonly NavTrailSample prev = ref _trail[lastIdx];
            double dE, dN;
            if (UseGlobeGeodetic)
            {
                double cosLat = DeterministicMath.Max(0.10, DeterministicMath.Cos(PlayerLatDeg * DeterministicMath.DegToRad));
                dN = (PlayerLatDeg - prev.LatDeg) * MetersPerDegLat;
                dE = WrapLon(PlayerLonDeg - prev.LonDeg) * MetersPerDegLat * cosLat;
            }
            else
            {
                dE = PlayerEastM - prev.EastM;
                dN = PlayerNorthM - prev.NorthM;
            }

            if (dE * dE + dN * dN < TrailMinStepMetersSq)
                return;
        }

        _trail[_trailHead] = new NavTrailSample(PlayerEastM, PlayerNorthM, PlayerLatDeg, PlayerLonDeg);
        _trailHead = (_trailHead + 1) % TrailCapacity;
        if (_trailCount < TrailCapacity) _trailCount++;
    }

    public static double NormalizeDeg(double deg)
    {
        if (!double.IsFinite(deg)) return 0.0;
        double r = deg % 360.0;
        if (r < 0.0) r += 360.0;
        return r >= 360.0 ? 0.0 : r;
    }

    public static double WrapLon(double lon)
    {
        if (!double.IsFinite(lon)) return 0.0;
        double r = (lon + 180.0) % 360.0;
        if (r < 0.0) r += 360.0;
        return r - 180.0;
    }
}
