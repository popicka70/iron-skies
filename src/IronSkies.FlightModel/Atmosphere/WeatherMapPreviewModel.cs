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
/// Complete deterministic preview snapshot for rendering a Windy.com-style multi-layer
/// continental European weather map (Radar/Rain/Thunder, Clouds, Wind, Temp/Freezing).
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
        double maxThunderstorm)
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

    public const int DefaultCols = 52;
    public const int DefaultRows = 36;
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
    /// Simplified public-domain geographic coastline contours covering the 4,000 km
    /// Europe + North Africa theatre for the Windy-style interactive weather preview.
    /// Pairs are (latDeg, lonDeg).
    /// </summary>
    public static readonly WeatherMapPolyline[] Coastlines =
    {
        // Mainland Western/Central/Southern/Eastern Europe + Scandinavia loop (open at east edge)
        new("europe-mainland", false, new[]
        {
            36.1, -5.4,   // Gibraltar
            37.0, -8.9,   // SW Portugal
            41.2, -8.7,   // Porto
            43.4, -9.0,   // Galicia
            43.5, -5.6,   // Asturias
            43.4, -1.8,   // Basque
            45.6, -1.2,   // Gironde
            47.6, -3.2,   // South Brittany
            48.4, -4.7,   // Brest
            49.6, -1.8,   // Cherbourg
            49.3, -0.3,   // Normandy
            50.9, 1.8,    // Calais
            51.9, 4.1,    // Rotterdam
            53.4, 6.2,    // Frisia
            53.9, 8.7,    // Elbe mouth
            55.5, 8.4,    // Jutland W
            57.7, 10.6,   // Skagen
            55.6, 12.6,   // Copenhagen
            54.4, 10.2,   // Kiel
            54.4, 13.4,   // Rugen
            54.5, 18.6,   // Gdansk
            55.7, 21.1,   // Klaipeda
            57.0, 24.1,   // Riga
            59.4, 24.7,   // Tallinn
            60.0, 30.0,   // Gulf of Finland
        }),
        new("scandinavia", false, new[]
        {
            58.0, 7.0,    // Lindesnes
            59.0, 5.5,    // Stavanger
            60.4, 5.1,    // Bergen
            62.5, 6.2,    // Alesund
            62.0, 10.0,   // Interior north edge
            62.0, 17.5,   // Gulf of Bothnia W
            59.3, 18.1,   // Stockholm
            56.2, 15.6,   // Karlskrona
            55.4, 13.0,   // Malmo
            57.7, 11.9,   // Gothenburg
            59.9, 10.7,   // Oslo fjord
            58.0, 7.0,    // Close south tip
        }),
        new("mediterranean-europe", false, new[]
        {
            36.1, -5.4,   // Gibraltar
            36.7, -2.5,   // Almeria
            39.5, -0.3,   // Valencia
            41.4, 2.2,    // Barcelona
            43.3, 3.5,    // Gulf of Lion
            43.3, 5.4,    // Marseille
            44.4, 8.9,    // Genoa
            42.4, 11.1,   // Tuscany
            41.7, 12.3,   // Rome coast
            40.8, 14.2,   // Naples
            38.1, 15.6,   // Calabria
            40.5, 18.1,   // Apulia
            41.9, 16.0,   // Gargano
            44.4, 12.3,   // Ravenna
            45.5, 13.7,   // Trieste
            44.1, 15.2,   // Zadar
            42.6, 18.1,   // Dubrovnik
            40.5, 19.4,   // Albania
            38.2, 21.7,   // Patras
            36.5, 22.5,   // Peloponnese
            37.9, 23.7,   // Athens
            40.6, 22.9,   // Thessaloniki
            40.9, 26.0,   // Thrace
            41.1, 29.0,   // Bosphorus
            42.7, 27.9,   // Black Sea W
            45.2, 29.7,   // Danube delta
        }),
        new("great-britain", true, new[]
        {
            50.1, -5.6,   // Land's End
            50.4, -4.1,   // Plymouth
            50.8, -1.1,   // Portsmouth
            51.1, 1.4,    // Dover
            51.5, 0.7,    // Thames
            52.9, 1.7,    // Norfolk
            54.5, -0.6,   // Yorkshire
            55.9, -2.1,   // Berwick
            57.6, -1.8,   // Aberdeen
            58.6, -3.1,   // John o' Groats
            58.5, -5.0,   // NW Scotland
            56.5, -5.8,   // Argyll
            54.8, -3.4,   // Solway
            53.4, -3.1,   // Liverpool
            52.4, -4.1,   // Cardigan
            51.6, -5.0,   // Pembroke
            51.4, -3.2,   // Bristol Ch
        }),
        new("ireland", true, new[]
        {
            51.5, -9.5,
            52.2, -6.4,
            53.4, -6.1,
            55.2, -6.2,
            55.2, -8.3,
            54.1, -10.1,
            52.6, -9.9,
        }),
        new("sicily", true, new[]
        {
            38.2, 15.6,
            37.5, 15.1,
            36.7, 15.1,
            37.5, 12.6,
            38.1, 12.7,
            38.2, 13.4,
        }),
        new("sardinia", true, new[]
        {
            41.2, 9.4,
            39.2, 9.5,
            39.0, 8.4,
            40.9, 8.2,
        }),
        new("corsica", true, new[]
        {
            43.0, 9.4,
            41.4, 9.2,
            41.5, 8.8,
            42.6, 8.7,
        }),
        new("crete", true, new[]
        {
            35.5, 23.6,
            35.3, 26.2,
            35.0, 26.1,
            35.2, 23.6,
        }),
        new("north-africa", false, new[]
        {
            31.0, -9.8,   // Morocco Atlantic
            33.6, -7.6,   // Casablanca
            35.8, -5.8,   // Tangier
            35.2, -2.9,   // Melilla
            35.7, -0.6,   // Oran
            36.8, 3.1,    // Algiers
            36.9, 7.8,    // Annaba
            37.3, 9.9,    // Bizerte
            36.8, 10.9,   // Cap Bon
            34.7, 10.8,   // Sfax
            33.1, 11.5,   // Djerba
            32.9, 13.2,   // Tripoli
            32.4, 15.1,   // Misrata
            31.1, 16.6,   // Sirte
            31.1, 19.6,   // Gulf of Sidra E
            32.1, 20.1,   // Benghazi
            32.9, 22.2,   // Derna
            32.1, 24.0,   // Tobruk
            31.4, 27.2,   // Marsa Matruh
            31.2, 30.0,   // Alexandria
        }),
    };

    /// <summary>
    /// Projects WGS84 (<paramref name="latDeg"/>, <paramref name="lonDeg"/>) onto normalized
    /// map UV coordinates in [0, 1] x [0, 1] (U left->right west->east, V top->bottom north->south)
    /// using Web-Mercator proportions matching Windy.com.
    /// </summary>
    public static (double U, double V) Project(double latDeg, double lonDeg)
    {
        double clampedLat = DeterministicMath.Clamp(latDeg, MinLatDeg, MaxLatDeg);
        double u = (lonDeg - MinLonDeg) / (MaxLonDeg - MinLonDeg);
        double my = LatToMercatorY(clampedLat);
        double v = (MercatorMaxY - my) / (MercatorMaxY - MercatorMinY);
        return (u, v);
    }

    /// <summary>Inverse Mercator projection from normalized map UV in [0, 1] to WGS84 degrees.</summary>
    public static (double LatDeg, double LonDeg) Unproject(double u, double v)
    {
        double cu = DeterministicMath.Clamp(u, 0.0, 1.0);
        double cv = DeterministicMath.Clamp(v, 0.0, 1.0);
        double lon = MinLonDeg + cu * (MaxLonDeg - MinLonDeg);
        double my = MercatorMaxY - cv * (MercatorMaxY - MercatorMinY);
        double lat = MercatorYToLat(my);
        return (DeterministicMath.Clamp(lat, MinLatDeg, MaxLatDeg), lon);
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
        return BuildCell(sample);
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
        double simTimeSec = 0.0)
    {
        ArgumentNullException.ThrowIfNull(preset);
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
                (double lat, double lon) = Unproject(u, v);
                WeatherSample sample = preset.SampleAt(lat, lon, PreviewSampleAltM, simTimeSec, groundHeightM: 0.0);
                WeatherPreviewCell cell = BuildCell(sample);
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
                (double lat, double lon) = Unproject(u, v);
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

        WeatherPreviewSynopticMarker[] markers = BuildSynopticMarkers(preset, simTimeSec);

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
            maxThunder);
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

    private static WeatherPreviewCell BuildCell(in WeatherSample sample)
    {
        double tempC = sample.TemperatureK - KelvinOffset;
        double visKm = sample.VisibilityKm ?? RegionalWeatherMap.DefaultClearVisibilityKm;
        double rainMmHr = sample.RainIntensity > 0.0
            ? 0.4 + 24.0 * sample.RainIntensity * sample.RainIntensity
            : 0.0;
        double snowMmHr = sample.SnowIntensity > 0.0
            ? 0.3 + 12.0 * sample.SnowIntensity * sample.SnowIntensity
            : 0.0;
        double pressureHpa = EstimateSynopticPressureHpa(sample);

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

    private static double EstimateSynopticPressureHpa(in WeatherSample sample)
    {
        // Derive a physically plausible synoptic MSL pressure indicator (975..1034 hPa)
        // from storm/precipitation/wind/cloud regime so hover readouts & L/H badges are consistent.
        double pressure = 1015.0;
        pressure -= sample.PrecipitationIntensity * 16.0;
        pressure -= sample.ThunderstormActivity * 8.0;
        pressure -= DeterministicMath.Max(0.0, sample.WindSpeedMs - 6.0) * 1.15;
        pressure -= (sample.TotalCloudCoverage - 0.35) * 9.0;
        if (sample.PrecipitationIntensity <= 0.02 && sample.TotalCloudCoverage < 0.25 && sample.WindSpeedMs < 7.0)
        {
            pressure += 10.5;
        }

        return DeterministicMath.Clamp(pressure, 972.0, 1036.0);
    }

    private static WeatherPreviewSynopticMarker[] BuildSynopticMarkers(WeatherPreset preset, double simTimeSec)
    {
        if (preset.Regions.Count == 0)
        {
            return Array.Empty<WeatherPreviewSynopticMarker>();
        }

        var selected = new List<WeatherPreviewSynopticMarker>(6);
        for (int i = 0; i < preset.Regions.Count; i++)
        {
            WeatherRegion r = preset.Regions[i];
            if (r.LatDeg < MinLatDeg + 1.0 || r.LatDeg > MaxLatDeg - 1.0
                || r.LonDeg < MinLonDeg + 1.0 || r.LonDeg > MaxLonDeg - 1.0)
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

            (double u, double v) = Project(r.LatDeg, r.LonDeg);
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
        if (cov <= 0.05)
        {
            return (0.0, 0.0, 0.0, 0.0);
        }

        // Low/storm clouds lean cooler dense slate-white; high cirrus leans silvery pale blue.
        double stormDark = cell.HasStormCell ? 0.22 : 0.0;
        double lowBias = cell.LowCloudCoverage * 0.12;
        double r = DeterministicMath.Clamp(0.84 - stormDark - lowBias * 0.6, 0.38, 0.94);
        double g = DeterministicMath.Clamp(0.89 - stormDark * 0.9 - lowBias * 0.4, 0.44, 0.96);
        double b = DeterministicMath.Clamp(0.96 - stormDark * 0.5, 0.56, 0.99);
        double a = DeterministicMath.Clamp(cov * 0.84, 0.08, 0.88);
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

    private static double LatToMercatorY(double latDeg)
    {
        double angle = DeterministicMath.QuarterPi + 0.5 * latDeg * DeterministicMath.DegToRad;
        double tanVal = DeterministicMath.Sin(angle) / DeterministicMath.Cos(angle);
        return DeterministicMath.Log(tanVal);
    }

    private static double MercatorYToLat(double mercatorY)
    {
        double rad = 2.0 * DeterministicMath.Atan(DeterministicMath.Exp(mercatorY)) - DeterministicMath.HalfPi;
        return rad / DeterministicMath.DegToRad;
    }
}
