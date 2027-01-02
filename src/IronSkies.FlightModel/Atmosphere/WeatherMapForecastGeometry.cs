using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Atmosphere;

/// <summary>Projected WMO synoptic front polyline in normalized map UV coordinates.</summary>
public sealed record SynopticFrontCurve(
    SynopticFrontKind Kind,
    double[] UvPairs);

/// <summary>One marching-squares MSLP isobar contour segment in normalized map UV coordinates.</summary>
public readonly record struct WeatherIsobarSegment(
    double PressureHpa,
    double U0,
    double V0,
    double U1,
    double V1);

/// <summary>One spaced numeric MSLP isobar label anchor (e.g., 984, 1000, 1016, 1024 hPa).</summary>
public readonly record struct WeatherIsobarLabel(
    double PressureHpa,
    double U,
    double V);

/// <summary>One curved wind streamline traced by RK2 integration across the continental map.</summary>
public sealed record WeatherWindStreamline(
    double[] UvPairs,
    double MeanSpeedKnots);

/// <summary>
/// Pure-double, deterministic forecast chart geometry builders for the continental weather map:
/// logarithmic-spiral synoptic fronts matching <see cref="SynopticFieldModel"/>, marching-squares
/// MSLP isobars, and RK2-integrated curved wind streamlines.
/// </summary>
public static class WeatherMapForecastGeometry
{
    /// <summary>
    /// Traces occluded, cold, and warm front arcs for each rotating <see cref="SynopticSystemKind.Low"/>
    /// using the exact same logarithmic-spiral relation used by <see cref="SynopticFieldModel"/>.
    /// </summary>
    public static SynopticFrontCurve[] BuildFrontCurves(
        IReadOnlyList<SynopticSystem> systems,
        RegionalWeatherDynamics dynamics = default,
        double simTimeSec = 0.0,
        WeatherMapViewport? viewport = null)
    {
        if (systems.Count == 0)
        {
            return Array.Empty<SynopticFrontCurve>();
        }

        WeatherMapViewport vp = viewport ?? WeatherMapViewport.Europe;
        double rotOffset = simTimeSec * SynopticFieldModel.AngularDriftRadPerSec;
        var curves = new List<SynopticFrontCurve>(systems.Count * 3);
        for (int i = 0; i < systems.Count; i++)
        {
            SynopticSystem sys = systems[i];
            if (sys.Kind != SynopticSystemKind.Low)
            {
                continue;
            }

            dynamics.AdvectFeature(sys.CenterLatDeg, sys.CenterLonDeg, simTimeSec, out double centerLat, out double centerLon);
            double cosLat = DeterministicMath.Max(0.2, DeterministicMath.Cos(centerLat * DeterministicMath.DegToRad));
            double phiCold = (90.0 - sys.ColdFrontHeadingDeg) * DeterministicMath.DegToRad - rotOffset;
            double phiWarm = (90.0 - sys.WarmFrontHeadingDeg) * DeterministicMath.DegToRad - rotOffset;

            // Triple point sits slightly outside the core along the spiral arm so fronts meet seamlessly.
            double rTripleKm = sys.CoreRadiusKm * 0.82;
            double rMinOccKm = sys.CoreRadiusKm * 0.24;

            // 1. Occluded front: tight hook curling CCW inward from triple point around N/W of the Low eye.
            const int occCount = 10;
            double[] occUv = new double[occCount * 2];
            for (int k = 0; k < occCount; k++)
            {
                double t = k / (double)(occCount - 1);
                double rKm = DeterministicMath.Lerp(rMinOccKm, rTripleKm, t);
                double u = DeterministicMath.Max(rKm / sys.CoreRadiusKm, 0.14);
                // Curve smoothly inward-CCW from the triple-point spiral angle.
                double theta = phiCold + (1.0 - t) * sys.OccludedSpanRad * 0.85
                    - sys.SpiralTightness * DeterministicMath.Log(u);
                WriteLatLonUv(in vp, centerLat, centerLon, rKm, theta, cosLat, occUv, k * 2);
            }
            curves.Add(new SynopticFrontCurve(SynopticFrontKind.Occluded, occUv));

            // 2. Cold front: long logarithmic spiral sweeping outward SW/SSW from the triple point.
            const int coldCount = 14;
            double rColdMaxKm = sys.OuterRadiusKm * 0.90;
            double[] coldUv = new double[coldCount * 2];
            for (int k = 0; k < coldCount; k++)
            {
                double t = k / (double)(coldCount - 1);
                double rKm = DeterministicMath.Lerp(rTripleKm, rColdMaxKm, t);
                double u = DeterministicMath.Max(rKm / sys.CoreRadiusKm, 0.14);
                double theta = phiCold - sys.SpiralTightness * DeterministicMath.Log(u);
                WriteLatLonUv(in vp, centerLat, centerLon, rKm, theta, cosLat, coldUv, k * 2);
            }
            curves.Add(new SynopticFrontCurve(SynopticFrontKind.Cold, coldUv));

            // 3. Warm front: curved arc sweeping ESE/E outward from the triple point.
            const int warmCount = 10;
            double rWarmMaxKm = sys.OuterRadiusKm * 0.72;
            double[] warmUv = new double[warmCount * 2];
            // Offset angle so warm front meets cold front smoothly at rTripleKm.
            double thetaTriple = phiCold - sys.SpiralTightness * DeterministicMath.Log(rTripleKm / sys.CoreRadiusKm);
            for (int k = 0; k < warmCount; k++)
            {
                double t = k / (double)(warmCount - 1);
                double rKm = DeterministicMath.Lerp(rTripleKm, rWarmMaxKm, t);
                double u = DeterministicMath.Max(rKm / sys.CoreRadiusKm, 0.14);
                double spiralWarm = phiWarm - sys.SpiralTightness * 0.55 * DeterministicMath.Log(u);
                double theta = LerpAngle(thetaTriple, spiralWarm, SmoothStep(0.0, 0.45, t));
                WriteLatLonUv(in vp, centerLat, centerLon, rKm, theta, cosLat, warmUv, k * 2);
            }
            curves.Add(new SynopticFrontCurve(SynopticFrontKind.Warm, warmUv));
        }

        return curves.ToArray();
    }

    /// <summary>
    /// Extracts marching-squares MSLP isobar segments every <paramref name="stepHpa"/> hPa
    /// and spaced numeric label anchors every <c>2 * stepHpa</c> hPa (e.g. every 8 hPa).
    /// </summary>
    public static (WeatherIsobarSegment[] Segments, WeatherIsobarLabel[] Labels) BuildIsobars(
        WeatherPreviewCell[] cells,
        int cols,
        int rows,
        double stepHpa = 4.0)
    {
        if (cols < 2 || rows < 2 || cells.Length < cols * rows || stepHpa <= 0.0)
        {
            return (Array.Empty<WeatherIsobarSegment>(), Array.Empty<WeatherIsobarLabel>());
        }

        double minP = double.PositiveInfinity;
        double maxP = double.NegativeInfinity;
        for (int i = 0; i < cols * rows; i++)
        {
            double p = cells[i].EstimatedPressureHpa;
            if (p < minP) minP = p;
            if (p > maxP) maxP = p;
        }

        if (!double.IsFinite(minP) || !double.IsFinite(maxP) || maxP - minP < stepHpa * 0.5)
        {
            return (Array.Empty<WeatherIsobarSegment>(), Array.Empty<WeatherIsobarLabel>());
        }

        double startLevel = DeterministicMath.Floor(minP / stepHpa + 1.0) * stepHpa;
        double endLevel = DeterministicMath.Floor(maxP / stepHpa) * stepHpa;

        var segments = new List<WeatherIsobarSegment>(512);
        var labels = new List<WeatherIsobarLabel>(24);
        double labelStep = stepHpa * 2.0;

        for (double level = startLevel; level <= endLevel + 0.01; level += stepHpa)
        {
            bool wantLabel = DeterministicMath.Abs(
                level - DeterministicMath.Floor(level / labelStep + 0.5) * labelStep) < 0.05;
            double bestLabelScore = -1.0;
            double bestLu = 0.0;
            double bestLv = 0.0;
            int segCountAtLevel = 0;

            for (int r = 0; r < rows - 1; r++)
            {
                double v0 = (r + 0.5) / rows;
                double v1 = (r + 1.5) / rows;
                for (int c = 0; c < cols - 1; c++)
                {
                    double u0 = (c + 0.5) / cols;
                    double u1 = (c + 1.5) / cols;

                    double tl = cells[r * cols + c].EstimatedPressureHpa - level;
                    double tr = cells[r * cols + c + 1].EstimatedPressureHpa - level;
                    double br = cells[(r + 1) * cols + c + 1].EstimatedPressureHpa - level;
                    double bl = cells[(r + 1) * cols + c].EstimatedPressureHpa - level;

                    int count = 0;
                    double x0 = 0.0, y0 = 0.0, x1 = 0.0, y1 = 0.0, x2 = 0.0, y2 = 0.0, x3 = 0.0, y3 = 0.0;

                    if ((tl <= 0.0) != (tr <= 0.0))
                    {
                        double t = -tl / (tr - tl);
                        StoreCross(ref count, u0 + t * (u1 - u0), v0, ref x0, ref y0, ref x1, ref y1, ref x2, ref y2, ref x3, ref y3);
                    }

                    if ((tr <= 0.0) != (br <= 0.0))
                    {
                        double t = -tr / (br - tr);
                        StoreCross(ref count, u1, v0 + t * (v1 - v0), ref x0, ref y0, ref x1, ref y1, ref x2, ref y2, ref x3, ref y3);
                    }

                    if ((bl <= 0.0) != (br <= 0.0))
                    {
                        double t = -bl / (br - bl);
                        StoreCross(ref count, u0 + t * (u1 - u0), v1, ref x0, ref y0, ref x1, ref y1, ref x2, ref y2, ref x3, ref y3);
                    }

                    if ((tl <= 0.0) != (bl <= 0.0))
                    {
                        double t = -tl / (bl - tl);
                        StoreCross(ref count, u0, v0 + t * (v1 - v0), ref x0, ref y0, ref x1, ref y1, ref x2, ref y2, ref x3, ref y3);
                    }

                    if (count >= 2)
                    {
                        segments.Add(new WeatherIsobarSegment(level, x0, y0, x1, y1));
                        segCountAtLevel++;
                        if (wantLabel)
                        {
                            ConsiderLabel(0.5 * (x0 + x1), 0.5 * (y0 + y1), labels, ref bestLabelScore, ref bestLu, ref bestLv);
                        }
                    }

                    if (count == 4)
                    {
                        segments.Add(new WeatherIsobarSegment(level, x2, y2, x3, y3));
                        segCountAtLevel++;
                    }
                }
            }

            if (wantLabel && segCountAtLevel >= 12 && bestLabelScore >= 0.0)
            {
                labels.Add(new WeatherIsobarLabel(level, bestLu, bestLv));
            }
        }

        return (segments.ToArray(), labels.ToArray());
    }

    /// <summary>
    /// Integrates smooth RK2 wind streamlines across a staggered 9x6 lattice so cyclonic CCW
    /// inflow and anticyclonic CW outflow read immediately on the continental forecast map.
    /// </summary>
    public static WeatherWindStreamline[] BuildWindStreamlines(
        WeatherPreset preset,
        double simTimeSec = 0.0,
        WeatherMapViewport? viewport = null)
    {
        WeatherMapViewport vp = viewport ?? WeatherMapViewport.Europe;
        const int seedCols = 9;
        const int seedRows = 6;
        const int steps = 10;
        const double stepUv = 0.015;

        var lines = new List<WeatherWindStreamline>(seedCols * seedRows);
        double[] buf = new double[(steps + 1) * 2];

        for (int r = 0; r < seedRows; r++)
        {
            double baseV = 0.09 + (r / (double)(seedRows - 1)) * 0.82;
            double rowShift = (r & 1) == 1 ? 0.042 : 0.0;
            for (int c = 0; c < seedCols; c++)
            {
                double u = DeterministicMath.Clamp(0.06 + (c / (double)(seedCols - 1)) * 0.88 + rowShift * (c == seedCols - 1 ? -0.6 : 1.0), 0.05, 0.95);
                double v = baseV;

                int count = 1;
                buf[0] = u;
                buf[1] = v;
                double speedSum = 0.0;
                int speedCount = 0;

                for (int s = 0; s < steps; s++)
                {
                    if (!SampleUvDir(preset, in vp, u, v, simTimeSec, out double du1, out double dv1, out double spd1))
                    {
                        break;
                    }

                    double midU = u + du1 * (stepUv * 0.5);
                    double midV = v + dv1 * (stepUv * 0.5);
                    if (midU <= 0.015 || midU >= 0.985 || midV <= 0.015 || midV >= 0.985)
                    {
                        break;
                    }

                    if (!SampleUvDir(preset, in vp, midU, midV, simTimeSec, out double du2, out double dv2, out double spd2))
                    {
                        break;
                    }

                    double nextU = u + du2 * stepUv;
                    double nextV = v + dv2 * stepUv;
                    if (nextU <= 0.01 || nextU >= 0.99 || nextV <= 0.01 || nextV >= 0.99)
                    {
                        break;
                    }

                    u = nextU;
                    v = nextV;
                    buf[count * 2] = u;
                    buf[count * 2 + 1] = v;
                    count++;
                    speedSum += 0.5 * (spd1 + spd2);
                    speedCount++;
                }

                if (count >= 4 && speedCount > 0)
                {
                    double[] pts = new double[count * 2];
                    Array.Copy(buf, pts, count * 2);
                    double meanKt = (speedSum / speedCount) * WeatherMapPreviewModel.KnotsPerMs;
                    lines.Add(new WeatherWindStreamline(pts, meanKt));
                }
            }
        }

        return lines.ToArray();
    }

    private static bool SampleUvDir(
        WeatherPreset preset,
        in WeatherMapViewport viewport,
        double u,
        double v,
        double simTimeSec,
        out double du,
        out double dv,
        out double speedMs)
    {
        (double lat, double lon) = WeatherMapPreviewModel.Unproject(in viewport, u, v);
        WeatherSample sample = preset.SampleAt(lat, lon, WeatherMapPreviewModel.PreviewSampleAltM, simTimeSec, 0.0);
        speedMs = sample.WindSpeedMs;
        if (speedMs < 1.0)
        {
            du = 0.0;
            dv = 0.0;
            return false;
        }

        // Convert ENU velocity (east, north) to UV direction (east -> +U, north -> -V).
        double dx = sample.WindVelocityEnu.X;
        double dy = -sample.WindVelocityEnu.Y;
        double len = DeterministicMath.Sqrt(dx * dx + dy * dy);
        if (len < 1e-6)
        {
            du = 0.0;
            dv = 0.0;
            return false;
        }

        du = dx / len;
        dv = dy / len;
        return true;
    }

    private static void WriteLatLonUv(
        in WeatherMapViewport viewport,
        double centerLatDeg,
        double centerLonDeg,
        double rKm,
        double thetaRad,
        double cosLat,
        double[] dst,
        int index)
    {
        double lat = centerLatDeg + rKm * DeterministicMath.Sin(thetaRad) / SynopticFieldModel.KmPerDegreeLat;
        double lon = WeatherMapPreviewModel.WrapLonDeg(
            centerLonDeg + rKm * DeterministicMath.Cos(thetaRad) / (SynopticFieldModel.KmPerDegreeLat * cosLat));
        (double u, double v) = WeatherMapPreviewModel.ProjectUnclamped(in viewport, lat, lon);
        dst[index] = u;
        dst[index + 1] = v;
    }

    private static double LerpAngle(double a, double b, double t)
    {
        double diff = SynopticFieldModel.WrapPi(b - a);
        return a + diff * t;
    }

    private static double SmoothStep(double e0, double e1, double x)
    {
        double t = DeterministicMath.Clamp((x - e0) / (e1 - e0), 0.0, 1.0);
        return t * t * (3.0 - 2.0 * t);
    }

    private static void StoreCross(
        ref int count,
        double x,
        double y,
        ref double x0,
        ref double y0,
        ref double x1,
        ref double y1,
        ref double x2,
        ref double y2,
        ref double x3,
        ref double y3)
    {
        if (count == 0) { x0 = x; y0 = y; }
        else if (count == 1) { x1 = x; y1 = y; }
        else if (count == 2) { x2 = x; y2 = y; }
        else { x3 = x; y3 = y; }
        count++;
    }

    private static void ConsiderLabel(
        double mu,
        double mv,
        List<WeatherIsobarLabel> existing,
        ref double bestScore,
        ref double bestU,
        ref double bestV)
    {
        if (mu < 0.07 || mu > 0.93 || mv < 0.08 || mv > 0.92)
        {
            return;
        }

        // Prefer positions well clear of edges and already-placed isobar labels.
        double edgeDist = DeterministicMath.Min(
            DeterministicMath.Min(mu, 1.0 - mu),
            DeterministicMath.Min(mv, 1.0 - mv));
        double minLabelDist = 1.0;
        for (int i = 0; i < existing.Count; i++)
        {
            double du = mu - existing[i].U;
            double dv = mv - existing[i].V;
            double d = DeterministicMath.Sqrt(du * du + dv * dv);
            if (d < minLabelDist) minLabelDist = d;
        }

        if (existing.Count > 0 && minLabelDist < 0.14)
        {
            return;
        }

        double score = edgeDist * 0.45 + minLabelDist * 0.55;
        if (score > bestScore)
        {
            bestScore = score;
            bestU = mu;
            bestV = mv;
        }
    }
}
