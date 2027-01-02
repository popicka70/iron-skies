using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Atmosphere;

/// <summary>
/// Windy.com-inspired visual map layer for the continental weather preview.
/// </summary>
public enum WeatherMapLayer
{
    Radar = 0,
    Clouds = 1,
    Wind = 2,
    Temperature = 3,
}

/// <summary>
/// One sampled grid cell on the continental weather preview map.
/// Pure double precision (zero <c>float</c>, zero <c>System.Math</c>).
/// </summary>
public readonly record struct WeatherPreviewCell(
    double LatDeg,
    double LonDeg,
    double TemperatureC,
    double FreezingLevelMslM,
    double WindSpeedMs,
    double WindDirectionDeg,
    double Turbulence,
    double TotalCloudCoverage,
    double LowCloudCoverage,
    double MidCloudCoverage,
    double HighCloudCoverage,
    double LowestCloudBaseMslM,
    PrecipitationKind PrecipitationKind,
    double PrecipitationIntensity,
    double RainMmPerHour,
    double SnowMmPerHour,
    double ThunderstormActivity,
    double VisibilityKm,
    double EstimatedPressureHpa,
    bool HasStormCell);

/// <summary>One wind-barb / streamline sample point on the preview map.</summary>
public readonly record struct WeatherPreviewWindPoint(
    double U,
    double V,
    double LatDeg,
    double LonDeg,
    double SpeedMs,
    double SpeedKnots,
    double DirectionDeg);

/// <summary>Synoptic Low (<c>L</c>) or High (<c>H</c>) pressure badge placed on the map.</summary>
public readonly record struct WeatherPreviewSynopticMarker(
    string Label,
    double U,
    double V,
    double LatDeg,
    double LonDeg,
    double EstimatedPressureHpa,
    bool IsLow,
    bool HasLightning);

/// <summary>One WW2 reference city/hub marker on the European theatre map.</summary>
public readonly record struct WeatherMapHub(
    string Name,
    double LatDeg,
    double LonDeg,
    bool IsPrimary);

/// <summary>Simplified geographic coastline polyline in WGS84 degrees.</summary>
public readonly record struct WeatherMapPolyline(
    string Name,
    bool Closed,
    double[] LatLonPairs);

/// <summary>
/// Antimeridian-safe Web-Mercator viewport definition for the global weather map preview.
/// Pure <see cref="double"/> + <see cref="DeterministicMath"/>.
/// </summary>
public readonly record struct WeatherMapViewport(
    double MinLatDeg,
    double MaxLatDeg,
    double CenterLonDeg,
    double LonSpanDeg)
{
    public static readonly WeatherMapViewport Europe = new(
        WeatherMapPreviewModel.MinLatDeg,
        WeatherMapPreviewModel.MaxLatDeg,
        0.5 * (WeatherMapPreviewModel.MinLonDeg + WeatherMapPreviewModel.MaxLonDeg),
        WeatherMapPreviewModel.MaxLonDeg - WeatherMapPreviewModel.MinLonDeg);

    public bool IsEurope =>
        DeterministicMath.Abs(MinLatDeg - Europe.MinLatDeg) < 1e-6
        && DeterministicMath.Abs(MaxLatDeg - Europe.MaxLatDeg) < 1e-6
        && DeterministicMath.Abs(CenterLonDeg - Europe.CenterLonDeg) < 1e-6
        && DeterministicMath.Abs(LonSpanDeg - Europe.LonSpanDeg) < 1e-6;

    public double HalfLonSpanDeg => 0.5 * LonSpanDeg;

    public bool Contains(double latDeg, double lonDeg, double marginDeg = 0.0)
    {
        if (!double.IsFinite(latDeg) || !double.IsFinite(lonDeg))
        {
            return false;
        }

        double dLon = WeatherMapPreviewModel.WrapLonDeg(lonDeg - CenterLonDeg);
        return latDeg >= MinLatDeg - marginDeg
            && latDeg <= MaxLatDeg + marginDeg
            && DeterministicMath.Abs(dLon) <= HalfLonSpanDeg + marginDeg;
    }

    /// <summary>
    /// Returns the classic Europe viewport when spawning inside Europe; otherwise centers
    /// an Antimeridian-safe Mercator window (~42° longitude wide) on the spawn location.
    /// </summary>
    public static WeatherMapViewport ForSpawn(double latDeg, double lonDeg)
    {
        if (!double.IsFinite(latDeg) || !double.IsFinite(lonDeg))
        {
            return Europe;
        }

        double wrappedLon = WeatherMapPreviewModel.WrapLonDeg(lonDeg);
        double clampedLat = DeterministicMath.Clamp(latDeg, -78.0, 78.0);
        if (clampedLat >= 31.5 && clampedLat <= 61.5 && wrappedLon >= -10.5 && wrappedLon <= 29.5)
        {
            return Europe;
        }

        const double lonSpanDeg = 42.0;
        double mercSpan = (lonSpanDeg * DeterministicMath.DegToRad) / 1.45;
        double centerMerc = WeatherMapPreviewModel.LatToMercatorY(clampedLat);
        double minMerc = centerMerc - 0.5 * mercSpan;
        double maxMerc = centerMerc + 0.5 * mercSpan;
        double limitMin = WeatherMapPreviewModel.LatToMercatorY(-78.0);
        double limitMax = WeatherMapPreviewModel.LatToMercatorY(78.0);
        if (minMerc < limitMin)
        {
            maxMerc += limitMin - minMerc;
            minMerc = limitMin;
        }

        if (maxMerc > limitMax)
        {
            minMerc -= maxMerc - limitMax;
            maxMerc = limitMax;
        }

        minMerc = DeterministicMath.Max(minMerc, limitMin);
        maxMerc = DeterministicMath.Min(maxMerc, limitMax);
        return new WeatherMapViewport(
            WeatherMapPreviewModel.MercatorYToLat(minMerc),
            WeatherMapPreviewModel.MercatorYToLat(maxMerc),
            wrappedLon,
            lonSpanDeg);
    }
}

/// <summary>
/// Complete deterministic preview snapshot for rendering a Windy.com-style multi-layer
/// weather map (Radar/Rain/Thunder, Clouds, Wind, Temp/Freezing) for any viewport.
/// </summary>
public sealed class WeatherMapPreviewData
{
    public WeatherMapPreviewData(
        string presetName,
        int cols,
        int rows,
        WeatherPreviewCell[] cells,
        WeatherPreviewWindPoint[] windPoints,
        WeatherPreviewSynopticMarker[] synopticMarkers,
        double minTempC,
        double maxTempC,
        double maxWindMs,
        double maxPrecipIntensity,
        double maxThunderstorm,
        SynopticFrontCurve[]? frontCurves = null,
        WeatherIsobarSegment[]? isobarSegments = null,
        WeatherIsobarLabel[]? isobarLabels = null,
        WeatherWindStreamline[]? windStreamlines = null,
        WeatherMapViewport? viewport = null)
    {
        PresetName = presetName;
        Cols = cols;
        Rows = rows;
        Cells = cells;
        WindPoints = windPoints;
        SynopticMarkers = synopticMarkers;
        MinTempC = minTempC;
        MaxTempC = maxTempC;
        MaxWindMs = maxWindMs;
        MaxPrecipIntensity = maxPrecipIntensity;
        MaxThunderstorm = maxThunderstorm;
        FrontCurves = frontCurves ?? Array.Empty<SynopticFrontCurve>();
        IsobarSegments = isobarSegments ?? Array.Empty<WeatherIsobarSegment>();
        IsobarLabels = isobarLabels ?? Array.Empty<WeatherIsobarLabel>();
        WindStreamlines = windStreamlines ?? Array.Empty<WeatherWindStreamline>();
        Viewport = viewport ?? WeatherMapViewport.Europe;
    }

    public string PresetName { get; }
    public int Cols { get; }
    public int Rows { get; }
    public WeatherPreviewCell[] Cells { get; }
    public WeatherPreviewWindPoint[] WindPoints { get; }
    public WeatherPreviewSynopticMarker[] SynopticMarkers { get; }
    public double MinTempC { get; }
    public double MaxTempC { get; }
    public double MaxWindMs { get; }
    public double MaxPrecipIntensity { get; }
    public double MaxThunderstorm { get; }
    public SynopticFrontCurve[] FrontCurves { get; }
    public WeatherIsobarSegment[] IsobarSegments { get; }
    public WeatherIsobarLabel[] IsobarLabels { get; }
    public WeatherWindStreamline[] WindStreamlines { get; }
    public WeatherMapViewport Viewport { get; }

    public WeatherPreviewCell CellAt(int col, int row) => Cells[row * Cols + col];
}

/// <summary>
/// Engine-free continental weather map projection, European coastline vector catalog,
/// synoptic pressure estimator, and deterministic grid sampler for the Launcher preview UI.
/// Strictly uses <see cref="double"/> and <see cref="DeterministicMath"/> (zero Godot,
/// zero <c>float</c>, zero <c>System.Math</c>).
/// </summary>
public static class WeatherMapPreviewModel
{
    public const double MinLatDeg = 31.0;
    public const double MaxLatDeg = 62.0;
    public const double MinLonDeg = -11.0;
    public const double MaxLonDeg = 30.0;

    public const int DefaultCols = 104;
    public const int DefaultRows = 72;
    public const int DefaultWindCols = 11;
    public const int DefaultWindRows = 7;

    public const double PreviewSampleAltM = 10.0;
    public const double KnotsPerMs = 1.9438444924406048;
    public const double KelvinOffset = 273.15;

    private static readonly double MercatorMinY = LatToMercatorY(MinLatDeg);
    private static readonly double MercatorMaxY = LatToMercatorY(MaxLatDeg);

    public static readonly WeatherMapHub[] EuropeanHubs =
    {
        new("London", 51.51, -0.13, true),
        new("Normandy", 49.27, -0.36, true),
        new("Paris", 48.86, 2.35, true),
        new("Brest", 48.39, -4.49, false),
        new("Berlin", 52.52, 13.40, true),
        new("Prague", 50.08, 14.44, true),
        new("Alps", 47.27, 11.40, true),
        new("Warsaw", 52.23, 21.01, true),
        new("Oslo", 59.91, 10.75, true),
        new("Bergen", 60.39, 5.32, false),
        new("Rome", 41.90, 12.50, true),
        new("Madrid", 40.42, -3.70, true),
        new("Gibraltar", 36.14, -5.35, false),
        new("Tunis", 36.81, 10.18, true),
        new("Benghazi", 32.12, 20.09, true),
        new("Athens", 37.98, 23.73, true),
    };

    /// <summary>
    /// Public-domain Natural Earth 110 m land polygons covering Europe + North Africa
    /// (8 polygons, 454 vertices) clipped to [29..64 N, -13..32 E].
    /// </summary>
    public static readonly WeatherMapPolyline[] Coastlines = EuropeanCoastlinesData.Polygons;

    /// <summary>
    /// Public-domain Natural Earth 110 m global land polygons plus 50 m Pacific WW2 islands.
    /// </summary>
    public static readonly WeatherMapPolyline[] GlobalCoastlines = GlobalCoastlinesData.Polygons;

    public static readonly WeatherMapHub[] GlobalHubs =
    {
        // Europe & North Africa
        new("London", 51.51, -0.13, true),
        new("Normandy", 49.27, -0.36, true),
        new("Paris", 48.86, 2.35, true),
        new("Berlin", 52.52, 13.40, true),
        new("Prague", 50.08, 14.44, true),
        new("Alps", 47.27, 11.40, true),
        new("Warsaw", 52.23, 21.01, true),
        new("Oslo", 59.91, 10.75, true),
        new("Rome", 41.90, 12.50, true),
        new("Madrid", 40.42, -3.70, true),
        new("Tunis", 36.81, 10.18, true),
        new("Benghazi", 32.12, 20.09, true),
        new("Athens", 37.98, 23.73, true),
        new("Moscow", 55.76, 37.62, true),
        new("Cairo", 30.04, 31.24, true),
        new("Reykjavik", 64.15, -21.94, true),
        // Pacific & Southeast Asia
        new("Singapore", 1.35, 103.82, true),
        new("Batavia", -6.21, 106.85, true),
        new("Manila", 14.59, 120.98, true),
        new("Leyte", 11.24, 125.00, true),
        new("Taipei", 25.03, 121.57, true),
        new("Okinawa", 26.21, 127.68, true),
        new("Tokyo", 35.68, 139.69, true),
        new("Iwo Jima", 24.78, 141.32, true),
        new("Saipan", 15.18, 145.75, true),
        new("Guam", 13.48, 144.79, true),
        new("Truk", 7.45, 151.85, true),
        new("Rabaul", -4.20, 152.17, true),
        new("Port Moresby", -9.44, 147.18, true),
        new("Munda", -8.33, 157.27, true),
        new("Guadalcanal", -9.43, 160.05, true),
        new("Kwajalein", 8.72, 167.73, true),
        new("Tarawa", 1.33, 172.98, true),
        new("Wake", 19.28, 166.65, true),
        new("Midway", 28.21, -177.38, true),
        new("Pearl Harbor", 21.35, -157.95, true),
        new("Darwin", -12.46, 130.84, true),
        new("Sydney", -33.87, 151.21, true),
        // Americas
        new("San Francisco", 37.77, -122.42, true),
        new("New York", 40.71, -74.01, true),
    };

    public static double WrapLonDeg(double lonDeg)
    {
        if (!double.IsFinite(lonDeg))
        {
            return 0.0;
        }

        double wrapped = lonDeg - 360.0 * DeterministicMath.Floor((lonDeg + 180.0) / 360.0);
        return wrapped >= 180.0 ? wrapped - 360.0 : wrapped;
    }

    public static (double U, double V) Project(double latDeg, double lonDeg) =>
        Project(WeatherMapViewport.Europe, latDeg, lonDeg);

    public static (double U, double V) Project(in WeatherMapViewport viewport, double latDeg, double lonDeg)
    {
        double clampedLat = DeterministicMath.Clamp(latDeg, viewport.MinLatDeg, viewport.MaxLatDeg);
        double dLon = WrapLonDeg(lonDeg - viewport.CenterLonDeg);
        double u = 0.5 + dLon / viewport.LonSpanDeg;
        double minY = LatToMercatorY(viewport.MinLatDeg);
        double maxY = LatToMercatorY(viewport.MaxLatDeg);
        double my = LatToMercatorY(clampedLat);
        double v = (maxY - my) / (maxY - minY);
        return (u, v);
    }

    public static (double U, double V) ProjectUnclamped(double latDeg, double lonDeg) =>
        ProjectUnclamped(WeatherMapViewport.Europe, latDeg, lonDeg);

    public static (double U, double V) ProjectUnclamped(in WeatherMapViewport viewport, double latDeg, double lonDeg)
    {
        double safeLat = DeterministicMath.Clamp(latDeg, -85.0, 85.0);
        double dLon = WrapLonDeg(lonDeg - viewport.CenterLonDeg);
        double u = 0.5 + dLon / viewport.LonSpanDeg;
        double minY = LatToMercatorY(viewport.MinLatDeg);
        double maxY = LatToMercatorY(viewport.MaxLatDeg);
        double my = LatToMercatorY(safeLat);
        double v = (maxY - my) / (maxY - minY);
        return (u, v);
    }

    public static (double U, double V) ProjectUnwrappedLon(in WeatherMapViewport viewport, double latDeg, double unwrappedLonDeg)
    {
        double safeLat = DeterministicMath.Clamp(latDeg, -85.0, 85.0);
        double u = 0.5 + (unwrappedLonDeg - viewport.CenterLonDeg) / viewport.LonSpanDeg;
        double minY = LatToMercatorY(viewport.MinLatDeg);
        double maxY = LatToMercatorY(viewport.MaxLatDeg);
        double my = LatToMercatorY(safeLat);
        double v = (maxY - my) / (maxY - minY);
        return (u, v);
    }

    public static (double LatDeg, double LonDeg) Unproject(double u, double v) =>
        Unproject(WeatherMapViewport.Europe, u, v);

    public static (double LatDeg, double LonDeg) Unproject(in WeatherMapViewport viewport, double u, double v)
    {
        double cu = DeterministicMath.Clamp(u, 0.0, 1.0);
        double cv = DeterministicMath.Clamp(v, 0.0, 1.0);
        double lon = WrapLonDeg(viewport.CenterLonDeg + (cu - 0.5) * viewport.LonSpanDeg);
        double minY = LatToMercatorY(viewport.MinLatDeg);
        double maxY = LatToMercatorY(viewport.MaxLatDeg);
        double my = maxY - cv * (maxY - minY);
        double lat = MercatorYToLat(my);
        return (DeterministicMath.Clamp(lat, viewport.MinLatDeg, viewport.MaxLatDeg), lon);
    }

    /// <summary>
    /// Evaluates a single exact point on the continental weather map for hover/click inspection.
    /// Zero allocations.
    /// </summary>
    public static WeatherPreviewCell InspectAt(
        WeatherPreset preset,
        double latDeg,
        double lonDeg,
        double simTimeSec = 0.0)
    {
        ArgumentNullException.ThrowIfNull(preset);
        WeatherSample sample = preset.SampleAt(latDeg, lonDeg, PreviewSampleAltM, simTimeSec, groundHeightM: 0.0);
        double pressureHpa = preset.SamplePressureHpa(latDeg, lonDeg, simTimeSec);
        return BuildCell(sample, pressureHpa);
    }

    /// <summary>
    /// Samples the full preview grid, wind-barb lattice, and synoptic Low/High center badges
    /// for <paramref name="preset"/>.
    /// </summary>
    public static WeatherMapPreviewData BuildPreview(
        WeatherPreset preset,
        int cols = DefaultCols,
        int rows = DefaultRows,
        int windCols = DefaultWindCols,
        int windRows = DefaultWindRows,
        double simTimeSec = 0.0,
        WeatherMapViewport? viewport = null)
    {
        ArgumentNullException.ThrowIfNull(preset);
        WeatherMapViewport vp = viewport ?? WeatherMapViewport.Europe;
        if (cols < 2 || rows < 2)
        {
            throw new ArgumentOutOfRangeException(nameof(cols), "Preview grid must be at least 2x2.");
        }

        if (windCols < 1 || windRows < 1)
        {
            throw new ArgumentOutOfRangeException(nameof(windCols), "Wind grid must be at least 1x1.");
        }

        var cells = new WeatherPreviewCell[cols * rows];
        double minTemp = double.PositiveInfinity;
        double maxTemp = double.NegativeInfinity;
        double maxWind = 0.0;
        double maxPrecip = 0.0;
        double maxThunder = 0.0;

        for (int r = 0; r < rows; r++)
        {
            double v = (r + 0.5) / rows;
            for (int c = 0; c < cols; c++)
            {
                double u = (c + 0.5) / cols;
                (double lat, double lon) = Unproject(in vp, u, v);
                WeatherSample sample = preset.SampleAt(lat, lon, PreviewSampleAltM, simTimeSec, groundHeightM: 0.0);
                double pressureHpa = preset.SamplePressureHpa(lat, lon, simTimeSec);
                WeatherPreviewCell cell = BuildCell(sample, pressureHpa);
                cells[r * cols + c] = cell;

                if (cell.TemperatureC < minTemp) minTemp = cell.TemperatureC;
                if (cell.TemperatureC > maxTemp) maxTemp = cell.TemperatureC;
                if (cell.WindSpeedMs > maxWind) maxWind = cell.WindSpeedMs;
                if (cell.PrecipitationIntensity > maxPrecip) maxPrecip = cell.PrecipitationIntensity;
                if (cell.ThunderstormActivity > maxThunder) maxThunder = cell.ThunderstormActivity;
            }
        }

        var windPoints = new WeatherPreviewWindPoint[windCols * windRows];
        for (int wr = 0; wr < windRows; wr++)
        {
            double v = (wr + 0.5) / windRows;
            for (int wc = 0; wc < windCols; wc++)
            {
                double u = (wc + 0.5) / windCols;
                (double lat, double lon) = Unproject(in vp, u, v);
                WeatherSample sample = preset.SampleAt(lat, lon, PreviewSampleAltM, simTimeSec, groundHeightM: 0.0);
                windPoints[wr * windCols + wc] = new WeatherPreviewWindPoint(
                    u,
                    v,
                    lat,
                    lon,
                    sample.WindSpeedMs,
                    sample.WindSpeedMs * KnotsPerMs,
                    sample.WindDirectionDeg);
            }
        }

        WeatherPreviewSynopticMarker[] markers = BuildSynopticMarkers(preset, simTimeSec, in vp);
        SynopticFrontCurve[] fronts = WeatherMapForecastGeometry.BuildFrontCurves(
            preset.SynopticSystems, preset.Dynamics, simTimeSec, vp);
        (WeatherIsobarSegment[] isobars, WeatherIsobarLabel[] isobarLabels) =
            WeatherMapForecastGeometry.BuildIsobars(cells, cols, rows, stepHpa: 4.0);
        WeatherWindStreamline[] streamlines = WeatherMapForecastGeometry.BuildWindStreamlines(preset, simTimeSec, vp);

        return new WeatherMapPreviewData(
            preset.Name,
            cols,
            rows,
            cells,
            windPoints,
            markers,
            minTemp,
            maxTemp,
            maxWind,
            maxPrecip,
            maxThunder,
            fronts,
            isobars,
            isobarLabels,
            streamlines,
            vp);
    }

    /// <summary>
    /// Computes deterministic RGBA color components in [0, 1] for one preview cell on a given
    /// Windy-inspired layer (Radar/Rain/Snow/Thunder, Clouds, Wind, or Temperature).
    /// </summary>
    public static (double R, double G, double B, double A) EvaluateLayerColor(
        in WeatherPreviewCell cell,
        WeatherMapLayer layer)
    {
        return layer switch
        {
            WeatherMapLayer.Radar => EvaluateRadarColor(cell),
            WeatherMapLayer.Clouds => EvaluateCloudsColor(cell),
            WeatherMapLayer.Wind => EvaluateWindColor(cell),
            WeatherMapLayer.Temperature => EvaluateTemperatureColor(cell),
            _ => (0.0, 0.0, 0.0, 0.0),
        };
    }

    public static string CompassLabel(double directionDeg)
    {
        double wrapped = WeatherRegion.NormalizeDirection(directionDeg);
        int idx = (int)DeterministicMath.Floor((wrapped + 22.5) / 45.0) & 7;
        return idx switch
        {
            0 => "N",
            1 => "NE",
            2 => "E",
            3 => "SE",
            4 => "S",
            5 => "SW",
            6 => "W",
            _ => "NW",
        };
    }

    private static WeatherPreviewCell BuildCell(in WeatherSample sample, double pressureHpa)
    {
        double tempC = sample.TemperatureK - KelvinOffset;
        double visKm = sample.VisibilityKm ?? RegionalWeatherMap.DefaultClearVisibilityKm;
        double rainMmHr = sample.RainIntensity > 0.0
            ? 0.4 + 24.0 * sample.RainIntensity * sample.RainIntensity
            : 0.0;
        double snowMmHr = sample.SnowIntensity > 0.0
            ? 0.3 + 12.0 * sample.SnowIntensity * sample.SnowIntensity
            : 0.0;

        return new WeatherPreviewCell(
            sample.LatitudeDeg,
            sample.LongitudeDeg,
            tempC,
            sample.FreezingLevelMslM,
            sample.WindSpeedMs,
            sample.WindDirectionDeg,
            sample.TurbulenceIntensity,
            sample.TotalCloudCoverage,
            sample.LowCloud.Coverage,
            sample.MidCloud.Coverage,
            sample.HighCloud.Coverage,
            sample.LowestCloudBaseMslM,
            sample.PrecipitationKind,
            sample.PrecipitationIntensity,
            rainMmHr,
            snowMmHr,
            sample.ThunderstormActivity,
            visKm,
            pressureHpa,
            sample.HasStormCell);
    }

    private static double EstimateSynopticPressureHpa(in WeatherSample sample) =>
        SynopticFieldModel.EstimateLegacyPressureHpa(in sample);

    private static WeatherPreviewSynopticMarker[] BuildSynopticMarkers(
        WeatherPreset preset,
        double simTimeSec,
        in WeatherMapViewport viewport)
    {
        if (preset.SynopticSystems.Count > 0)
        {
            var markers = new List<WeatherPreviewSynopticMarker>(preset.SynopticSystems.Count);
            for (int i = 0; i < preset.SynopticSystems.Count; i++)
            {
                SynopticSystem sys = preset.SynopticSystems[i];
                preset.Dynamics.AdvectFeature(sys.CenterLatDeg, sys.CenterLonDeg, simTimeSec, out double movedLat, out double movedLon);
                if (!viewport.Contains(movedLat, movedLon, marginDeg: 1.0))
                {
                    continue;
                }

                (double u, double v) = Project(in viewport, movedLat, movedLon);
                double pressure = preset.SamplePressureHpa(movedLat, movedLon, simTimeSec);
                markers.Add(new WeatherPreviewSynopticMarker(
                    sys.Kind == SynopticSystemKind.Low ? "L" : "H",
                    u,
                    v,
                    movedLat,
                    movedLon,
                    pressure,
                    sys.Kind == SynopticSystemKind.Low,
                    sys.Kind == SynopticSystemKind.Low && sys.ThunderstormActivity >= 0.40));
            }

            if (markers.Count > 0)
            {
                return markers.ToArray();
            }
        }

        if (preset.Regions.Count == 0)
        {
            return Array.Empty<WeatherPreviewSynopticMarker>();
        }

        var selected = new List<WeatherPreviewSynopticMarker>(6);
        for (int i = 0; i < preset.Regions.Count; i++)
        {
            WeatherRegion r = preset.Regions[i];
            if (!viewport.Contains(r.LatDeg, r.LonDeg, marginDeg: -1.0))
            {
                continue;
            }

            WeatherSample s = preset.SampleAt(r.LatDeg, r.LonDeg, PreviewSampleAltM, simTimeSec, 0.0);
            double pressure = EstimateSynopticPressureHpa(s);
            bool isLow = s.PrecipitationIntensity >= 0.65 || s.ThunderstormActivity >= 0.45 || pressure <= 998.0;
            bool isHigh = !isLow && pressure >= 1022.5 && s.TotalCloudCoverage <= 0.28 && s.PrecipitationIntensity <= 0.02;
            if (!isLow && !isHigh)
            {
                continue;
            }

            // Avoid overlapping badges closer than 520 km to keep the map uncluttered.
            bool tooClose = false;
            for (int j = 0; j < selected.Count; j++)
            {
                double dKm = RegionalWeatherMap.GreatCircleDistanceKm(
                    r.LatDeg, r.LonDeg, selected[j].LatDeg, selected[j].LonDeg);
                if (dKm < 520.0)
                {
                    tooClose = true;
                    break;
                }
            }

            if (tooClose)
            {
                continue;
            }

            (double u, double v) = Project(in viewport, r.LatDeg, r.LonDeg);
            selected.Add(new WeatherPreviewSynopticMarker(
                isLow ? "L" : "H",
                u,
                v,
                r.LatDeg,
                r.LonDeg,
                pressure,
                isLow,
                s.ThunderstormActivity >= 0.40));

            if (selected.Count >= 6)
            {
                break;
            }
        }

        return selected.ToArray();
    }

    private static (double R, double G, double B, double A) EvaluateRadarColor(in WeatherPreviewCell cell)
    {
        if (cell.PrecipitationIntensity <= 0.04 && cell.ThunderstormActivity <= 0.08)
        {
            // Very subtle cloud-echo shadow where overcast without precip.
            if (cell.TotalCloudCoverage > 0.55)
            {
                double t = (cell.TotalCloudCoverage - 0.55) / 0.45;
                return (0.28, 0.36, 0.46, 0.14 * t);
            }

            return (0.0, 0.0, 0.0, 0.0);
        }

        if (cell.PrecipitationKind == PrecipitationKind.Snow)
        {
            double s = DeterministicMath.Clamp(cell.PrecipitationIntensity, 0.0, 1.0);
            // Icy cyan -> bright glacier blue -> pale lavender-white heavy blizzard.
            double r = DeterministicMath.Lerp(0.45, 0.88, s);
            double g = DeterministicMath.Lerp(0.84, 0.94, s);
            double b = DeterministicMath.Lerp(0.98, 1.00, s);
            double a = DeterministicMath.Lerp(0.35, 0.86, s);
            return (r, g, b, a);
        }

        // Rain & Thunderstorm Windy radar ramp: teal-blue -> green -> yellow -> orange -> magenta-red
        double p = DeterministicMath.Clamp(
            DeterministicMath.Max(cell.PrecipitationIntensity, cell.ThunderstormActivity * 0.85),
            0.0,
            1.0);
        if (p < 0.25)
        {
            double t = p / 0.25;
            return (
                DeterministicMath.Lerp(0.10, 0.14, t),
                DeterministicMath.Lerp(0.55, 0.78, t),
                DeterministicMath.Lerp(0.76, 0.42, t),
                DeterministicMath.Lerp(0.22, 0.54, t));
        }

        if (p < 0.55)
        {
            double t = (p - 0.25) / 0.30;
            return (
                DeterministicMath.Lerp(0.14, 0.96, t),
                DeterministicMath.Lerp(0.78, 0.86, t),
                DeterministicMath.Lerp(0.42, 0.14, t),
                DeterministicMath.Lerp(0.54, 0.74, t));
        }

        if (p < 0.80)
        {
            double t = (p - 0.55) / 0.25;
            return (
                DeterministicMath.Lerp(0.96, 0.96, t),
                DeterministicMath.Lerp(0.86, 0.34, t),
                DeterministicMath.Lerp(0.14, 0.10, t),
                DeterministicMath.Lerp(0.74, 0.84, t));
        }

        double hi = (p - 0.80) / 0.20;
        return (
            DeterministicMath.Lerp(0.96, 0.92, hi),
            DeterministicMath.Lerp(0.34, 0.16, hi),
            DeterministicMath.Lerp(0.10, 0.78, hi),
            DeterministicMath.Lerp(0.84, 0.90, hi));
    }

    private static (double R, double G, double B, double A) EvaluateCloudsColor(in WeatherPreviewCell cell)
    {
        double cov = DeterministicMath.Clamp(cell.TotalCloudCoverage, 0.0, 1.0);
        if (cov <= 0.06)
        {
            return (0.0, 0.0, 0.0, 0.0);
        }

        // Meteosat/MODIS infrared + visible satellite blend:
        // high ice tops / storm anvils shine crisp luminous white, mid decks silver-white,
        // low marine/cumulus decks cool slate-blue-grey with crisp dry-slot contrast.
        double hiW = DeterministicMath.Clamp(cell.HighCloudCoverage * 0.90 + (cell.HasStormCell ? 0.35 : 0.0), 0.0, 1.0);
        double midW = DeterministicMath.Clamp(cell.MidCloudCoverage, 0.0, 1.0);
        double lowW = DeterministicMath.Clamp(cell.LowCloudCoverage, 0.0, 1.0);
        double wSum = DeterministicMath.Max(hiW + midW + lowW, 0.001);

        double r = (0.60 * lowW + 0.80 * midW + 0.95 * hiW) / wSum;
        double g = (0.69 * lowW + 0.86 * midW + 0.97 * hiW) / wSum;
        double b = (0.78 * lowW + 0.93 * midW + 1.00 * hiW) / wSum;
        double norm = DeterministicMath.Clamp((cov - 0.06) / 0.94, 0.0, 1.0);
        double a = DeterministicMath.Clamp(norm * norm * 0.32 + norm * 0.62, 0.0, 0.92);
        return (r, g, b, a);
    }

    private static (double R, double G, double B, double A) EvaluateWindColor(in WeatherPreviewCell cell)
    {
        // Windy wind ramp (m/s): 0-4 deep blue, 4-8 teal-green, 8-13 yellow-green, 13-18 orange, 18+ magenta
        double w = DeterministicMath.Clamp(cell.WindSpeedMs, 0.0, 26.0);
        if (w < 4.0)
        {
            double t = w / 4.0;
            return (
                DeterministicMath.Lerp(0.10, 0.12, t),
                DeterministicMath.Lerp(0.24, 0.56, t),
                DeterministicMath.Lerp(0.56, 0.74, t),
                DeterministicMath.Lerp(0.36, 0.52, t));
        }

        if (w < 8.5)
        {
            double t = (w - 4.0) / 4.5;
            return (
                DeterministicMath.Lerp(0.12, 0.24, t),
                DeterministicMath.Lerp(0.56, 0.80, t),
                DeterministicMath.Lerp(0.74, 0.44, t),
                DeterministicMath.Lerp(0.52, 0.66, t));
        }

        if (w < 13.5)
        {
            double t = (w - 8.5) / 5.0;
            return (
                DeterministicMath.Lerp(0.24, 0.95, t),
                DeterministicMath.Lerp(0.80, 0.78, t),
                DeterministicMath.Lerp(0.44, 0.14, t),
                DeterministicMath.Lerp(0.66, 0.76, t));
        }

        if (w < 19.0)
        {
            double t = (w - 13.5) / 5.5;
            return (
                DeterministicMath.Lerp(0.95, 0.92, t),
                DeterministicMath.Lerp(0.78, 0.26, t),
                DeterministicMath.Lerp(0.14, 0.22, t),
                DeterministicMath.Lerp(0.76, 0.84, t));
        }

        double hi = DeterministicMath.Clamp((w - 19.0) / 7.0, 0.0, 1.0);
        return (
            DeterministicMath.Lerp(0.92, 0.76, hi),
            DeterministicMath.Lerp(0.26, 0.14, hi),
            DeterministicMath.Lerp(0.22, 0.86, hi),
            DeterministicMath.Lerp(0.84, 0.88, hi));
    }

    private static (double R, double G, double B, double A) EvaluateTemperatureColor(in WeatherPreviewCell cell)
    {
        // Windy temperature ramp (°C): -15 violet-blue -> 0 cyan -> 10 green -> 20 yellow -> 32 red-orange
        double temp = DeterministicMath.Clamp(cell.TemperatureC, -16.0, 34.0);
        const double alpha = 0.68;
        if (temp < 0.0)
        {
            double t = (temp + 16.0) / 16.0;
            return (
                DeterministicMath.Lerp(0.36, 0.18, t),
                DeterministicMath.Lerp(0.24, 0.72, t),
                DeterministicMath.Lerp(0.86, 0.96, t),
                alpha);
        }

        if (temp < 10.0)
        {
            double t = temp / 10.0;
            return (
                DeterministicMath.Lerp(0.18, 0.28, t),
                DeterministicMath.Lerp(0.72, 0.80, t),
                DeterministicMath.Lerp(0.96, 0.42, t),
                alpha);
        }

        if (temp < 20.0)
        {
            double t = (temp - 10.0) / 10.0;
            return (
                DeterministicMath.Lerp(0.28, 0.95, t),
                DeterministicMath.Lerp(0.80, 0.84, t),
                DeterministicMath.Lerp(0.42, 0.18, t),
                alpha);
        }

        if (temp < 28.0)
        {
            double t = (temp - 20.0) / 8.0;
            return (
                DeterministicMath.Lerp(0.95, 0.96, t),
                DeterministicMath.Lerp(0.84, 0.42, t),
                DeterministicMath.Lerp(0.18, 0.12, t),
                alpha);
        }

        double hi = DeterministicMath.Clamp((temp - 28.0) / 6.0, 0.0, 1.0);
        return (
            DeterministicMath.Lerp(0.96, 0.82, hi),
            DeterministicMath.Lerp(0.42, 0.12, hi),
            DeterministicMath.Lerp(0.12, 0.18, hi),
            alpha);
    }

    internal static double LatToMercatorY(double latDeg)
    {
        double angle = DeterministicMath.QuarterPi + 0.5 * latDeg * DeterministicMath.DegToRad;
        double tanVal = DeterministicMath.Sin(angle) / DeterministicMath.Cos(angle);
        return DeterministicMath.Log(tanVal);
    }

    internal static double MercatorYToLat(double mercatorY)
    {
        double rad = 2.0 * DeterministicMath.Atan(DeterministicMath.Exp(mercatorY)) - DeterministicMath.HalfPi;
        return rad / DeterministicMath.DegToRad;
    }
}
