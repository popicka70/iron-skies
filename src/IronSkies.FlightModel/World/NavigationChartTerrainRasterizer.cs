using System;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.World;

/// <summary>Auto-detected local terrain peak elevation marker (spot height) on the navigation chart.</summary>
public readonly record struct NavSpotHeight(
    double U,
    double V,
    double LatDeg,
    double LonDeg,
    double EastM,
    double NorthM,
    int ElevationMeters);

/// <summary>Bit-packed landcover &amp; water mask sample passed into <see cref="NavigationChartTerrainRasterizer"/>.</summary>
public static class NavTerrainMaskBits
{
    public const byte SeaOrWater = 1 << 0;
    public const byte PolderDry = 1 << 1;
    public const byte ForestMask = 0b0001_1100; // bits 2..4 -> 0..7
    public const byte UrbanMask = 0b0110_0000;  // bits 5..6 -> 0..3

    public static byte Pack(bool isWater, bool isPolderDry, int forest0to7, int urban0to3)
    {
        int b = (isWater ? 1 : 0) | (isPolderDry ? 2 : 0);
        int f = System.Math.Clamp(forest0to7, 0, 7);
        int u = System.Math.Clamp(urban0to3, 0, 3);
        return (byte)(b | (f << 2) | (u << 5));
    }

    public static bool IsWater(byte mask) => (mask & SeaOrWater) != 0 && (mask & PolderDry) == 0;
    public static int ForestLevel(byte mask) => (mask & ForestMask) >> 2;
    public static int UrbanLevel(byte mask) => (mask & UrbanMask) >> 5;
}

/// <summary>
/// Pure, engine-free, deterministic, zero-allocation (with reusable <see cref="Workspace"/>)
/// WW2 military topographic &amp; aeronautical chart rasterizer (ADR-0071 / Spec 0171).
/// Synthesizes hypsometric elevation bands, Horn 3×3 NW hillshade, zoom-adaptive elevation
/// contours (minor + index), sea/polder shoreline ink, woodland &amp; built-up tints, night
/// dark-slate red-cockpit adaptation, and automatic peak spot-height extraction.
/// </summary>
public static class NavigationChartTerrainRasterizer
{
    public const int MaxSpotHeights = 6;
    private const double MetersPerDegLat = 111_132.92;

    // NW lighting vector (azimuth 315 deg, elevation 42 deg).
    private const double SunDirX = -0.52548275;
    private const double SunDirY = 0.52548275;
    private const double SunDirZ = 0.66913061;

    /// <summary>Preallocated reusable buffers enabling strictly 0 B steady-state raster updates.</summary>
    public sealed class Workspace
    {
        public int Size { get; }
        public double[] Heights { get; }
        public byte[] Masks { get; }
        public byte[] RgbaBytes { get; }
        public NavSpotHeight[] SpotHeights { get; } = new NavSpotHeight[MaxSpotHeights];
        public int SpotHeightCount { get; internal set; }
        public double MinElevationM { get; internal set; }
        public double MaxElevationM { get; internal set; }
        public double MinorContourIntervalM { get; internal set; }
        public double MajorContourIntervalM { get; internal set; }

        public Workspace(int size)
        {
            if (size < 32 || size > 1024)
                throw new ArgumentOutOfRangeException(nameof(size), "Raster size must be in [32, 1024].");
            Size = size;
            Heights = new double[size * size];
            Masks = new byte[size * size];
            RgbaBytes = new byte[size * size * 4];
        }
    }

    public readonly record struct RenderRequest(
        double CenterEastM,
        double CenterNorthM,
        double CenterLatDeg,
        double CenterLonDeg,
        double HalfExtentMeters,
        bool UseGlobeGeodetic,
        float NightFactor,
        bool ShowRelief,
        bool ShowContours,
        bool ShowForestAndUrban);

    public static void PickContourIntervals(double halfExtentMeters, out double minorM, out double majorM)
    {
        if (halfExtentMeters <= 20_000.0)
        {
            minorM = 50.0;
            majorM = 200.0;
        }
        else if (halfExtentMeters <= 80_000.0)
        {
            minorM = 100.0;
            majorM = 500.0;
        }
        else if (halfExtentMeters <= 200_000.0)
        {
            minorM = 200.0;
            majorM = 1_000.0;
        }
        else
        {
            minorM = 500.0;
            majorM = 1_000.0;
        }
    }

    /// <summary>
    /// Rasterizes a north-up RGBA8 military topographic chart into <paramref name="ws"/> (0 B alloc).
    /// When <c>UseGlobeGeodetic</c> is true, <paramref name="sampleHeight"/> and <paramref name="sampleMask"/>
    /// receive <c>(latDeg, lonDeg)</c>; in flat mode they receive <c>(eastM, northM)</c>.
    /// </summary>
    public static void Render(
        Workspace ws,
        in RenderRequest req,
        Func<double, double, double> sampleHeight,
        Func<double, double, byte>? sampleMask = null)
    {
        ArgumentNullException.ThrowIfNull(ws);
        ArgumentNullException.ThrowIfNull(sampleHeight);

        int size = ws.Size;
        double half = req.HalfExtentMeters > 500.0 ? req.HalfExtentMeters : 500.0;
        double span = 2.0 * half;
        double pixelMeters = span / size;
        double cosLat = DeterministicMath.Cos(DeterministicMath.Clamp(req.CenterLatDeg, -85.0, 85.0) * DeterministicMath.DegToRad);
        if (cosLat < 0.08) cosLat = 0.08;
        double invMetersPerDegLat = 1.0 / MetersPerDegLat;
        double invMetersPerDegLon = 1.0 / (MetersPerDegLat * cosLat);

        double[] heights = ws.Heights;
        byte[] masks = ws.Masks;
        double minH = double.MaxValue;
        double maxH = double.MinValue;

        for (int py = 0; py < size; py++)
        {
            double v = (py + 0.5) / size;
            double dNorth = (0.5 - v) * span;
            double rowCoordB = req.UseGlobeGeodetic
                ? DeterministicMath.Clamp(req.CenterLatDeg + dNorth * invMetersPerDegLat, -89.5, 89.5)
                : req.CenterNorthM + dNorth;
            int rowOff = py * size;

            for (int px = 0; px < size; px++)
            {
                double u = (px + 0.5) / size;
                double dEast = (u - 0.5) * span;
                double coordA = req.UseGlobeGeodetic
                    ? GlobalBiomeModel.WrapLonDeg(req.CenterLonDeg + dEast * invMetersPerDegLon)
                    : req.CenterEastM + dEast;

                double h = req.UseGlobeGeodetic
                    ? sampleHeight(rowCoordB, coordA)
                    : sampleHeight(coordA, rowCoordB);
                if (!double.IsFinite(h)) h = 0.0;

                byte m = sampleMask is not null
                    ? (req.UseGlobeGeodetic ? sampleMask(rowCoordB, coordA) : sampleMask(coordA, rowCoordB))
                    : (byte)0;

                // Treat elevations strictly below sea level as water unless inside a known dry polder.
                if (h <= 0.05 && (m & NavTerrainMaskBits.PolderDry) == 0)
                {
                    // Zero-height flat sea tiles (GLO-30 returns 0.0 m over ocean) are flagged when
                    // mask marks water OR when height is negative; 0.0 m inland stays land unless masked.
                    if (h < -0.25) m |= NavTerrainMaskBits.SeaOrWater;
                }

                heights[rowOff + px] = h;
                masks[rowOff + px] = m;
                if (h < minH) minH = h;
                if (h > maxH) maxH = h;
            }
        }

        ws.MinElevationM = minH < double.MaxValue ? minH : 0.0;
        ws.MaxElevationM = maxH > double.MinValue ? maxH : 0.0;

        PickContourIntervals(half, out double minorInterval, out double majorInterval);
        ws.MinorContourIntervalM = minorInterval;
        ws.MajorContourIntervalM = majorInterval;

        // Vertical exaggeration for readable military relief shading without harsh speckling.
        double reliefExag = half <= 30_000.0 ? 2.4 : (half <= 120_000.0 ? 3.2 : 4.2);
        double invTwoDx = reliefExag / (2.0 * pixelMeters);
        float night = req.NightFactor < 0.0f ? 0.0f : (req.NightFactor > 1.0f ? 1.0f : req.NightFactor);

        byte[] rgba = ws.RgbaBytes;

        for (int py = 0; py < size; py++)
        {
            int yM = py > 0 ? py - 1 : 0;
            int yP = py + 1 < size ? py + 1 : size - 1;
            int rowOff = py * size;
            int rowM = yM * size;
            int rowP = yP * size;

            for (int px = 0; px < size; px++)
            {
                int idx = rowOff + px;
                double h = heights[idx];
                byte mask = masks[idx];
                bool isWater = NavTerrainMaskBits.IsWater(mask);

                EvaluateHypsometricRgb(h, isWater, night, req.ShowRelief, out float r, out float g, out float b);

                int xM = px > 0 ? px - 1 : 0;
                int xP = px + 1 < size ? px + 1 : size - 1;

                if (!isWater)
                {
                    if (req.ShowForestAndUrban)
                    {
                        int forest = NavTerrainMaskBits.ForestLevel(mask);
                        if (forest > 0)
                        {
                            float ft = (forest / 7.0f) * 0.42f;
                            float fr = Lerp(0.60f, 0.095f, night);
                            float fg = Lerp(0.71f, 0.070f, night);
                            float fb = Lerp(0.50f, 0.045f, night);
                            r = Lerp(r, fr, ft);
                            g = Lerp(g, fg, ft);
                            b = Lerp(b, fb, ft);
                        }

                        int urban = NavTerrainMaskBits.UrbanLevel(mask);
                        if (urban > 0)
                        {
                            float ut = (urban / 3.0f) * 0.46f;
                            float ur = Lerp(0.76f, 0.22f, night);
                            float ug = Lerp(0.61f, 0.09f, night);
                            float ub = Lerp(0.52f, 0.07f, night);
                            r = Lerp(r, ur, ut);
                            g = Lerp(g, ug, ut);
                            b = Lerp(b, ub, ut);
                        }
                    }

                    if (req.ShowRelief)
                    {
                        // Horn 3x3 slope normal for crisp cartographic hillshade.
                        double dzdx = ((heights[rowM + xP] + 2.0 * heights[rowOff + xP] + heights[rowP + xP])
                                     - (heights[rowM + xM] + 2.0 * heights[rowOff + xM] + heights[rowP + xM])) * (0.25 * invTwoDx);
                        double dzdy = ((heights[rowM + xM] + 2.0 * heights[rowM + px] + heights[rowM + xP])
                                     - (heights[rowP + xM] + 2.0 * heights[rowP + px] + heights[rowP + xP])) * (0.25 * invTwoDx);

                        double invLen = 1.0 / DeterministicMath.Sqrt(dzdx * dzdx + dzdy * dzdy + 1.0);
                        double dot = (-dzdx * SunDirX - dzdy * SunDirY + SunDirZ) * invLen;
                        // Gentle cartographic shade curve centered around flat terrain (~0.67).
                        float shade = (float)DeterministicMath.Clamp(0.74 + (dot - SunDirZ) * 0.62, 0.56, 1.18);
                        r *= shade;
                        g *= shade;
                        b *= shade;
                    }

                    if (req.ShowContours && h >= 1.0)
                    {
                        int majorBand = (int)DeterministicMath.Floor(h / majorInterval);
                        int majorR = (int)DeterministicMath.Floor(heights[rowOff + xP] / majorInterval);
                        int majorD = (int)DeterministicMath.Floor(heights[rowP + px] / majorInterval);
                        if ((majorBand != majorR && !NavTerrainMaskBits.IsWater(masks[rowOff + xP]))
                            || (majorBand != majorD && !NavTerrainMaskBits.IsWater(masks[rowP + px])))
                        {
                            float mr = Lerp(0.36f, 0.44f, night);
                            float mg = Lerp(0.26f, 0.16f, night);
                            float mb = Lerp(0.16f, 0.10f, night);
                            r = Lerp(r, mr, 0.58f);
                            g = Lerp(g, mg, 0.58f);
                            b = Lerp(b, mb, 0.58f);
                        }
                        else
                        {
                            int minorBand = (int)DeterministicMath.Floor(h / minorInterval);
                            int minorR = (int)DeterministicMath.Floor(heights[rowOff + xP] / minorInterval);
                            int minorD = (int)DeterministicMath.Floor(heights[rowP + px] / minorInterval);
                            if ((minorBand != minorR && !NavTerrainMaskBits.IsWater(masks[rowOff + xP]))
                                || (minorBand != minorD && !NavTerrainMaskBits.IsWater(masks[rowP + px])))
                            {
                                float cr = Lerp(0.45f, 0.34f, night);
                                float cg = Lerp(0.36f, 0.13f, night);
                                float cb = Lerp(0.24f, 0.08f, night);
                                r = Lerp(r, cr, 0.32f);
                                g = Lerp(g, cg, 0.32f);
                                b = Lerp(b, cb, 0.32f);
                            }
                        }
                    }

                    // Crisp shoreline ink where land borders water.
                    bool touchesWater = NavTerrainMaskBits.IsWater(masks[rowOff + xM])
                        || NavTerrainMaskBits.IsWater(masks[rowOff + xP])
                        || NavTerrainMaskBits.IsWater(masks[rowM + px])
                        || NavTerrainMaskBits.IsWater(masks[rowP + px]);
                    if (touchesWater)
                    {
                        float sr = Lerp(0.22f, 0.48f, night);
                        float sg = Lerp(0.36f, 0.18f, night);
                        float sb = Lerp(0.48f, 0.14f, night);
                        r = Lerp(r, sr, 0.72f);
                        g = Lerp(g, sg, 0.72f);
                        b = Lerp(b, sb, 0.72f);
                    }
                }
                else
                {
                    // Subtle coastal water bathymetry brightening near land.
                    bool nearLand = !NavTerrainMaskBits.IsWater(masks[rowOff + xM])
                        || !NavTerrainMaskBits.IsWater(masks[rowOff + xP])
                        || !NavTerrainMaskBits.IsWater(masks[rowM + px])
                        || !NavTerrainMaskBits.IsWater(masks[rowP + px]);
                    if (nearLand)
                    {
                        r = Lerp(r, Lerp(0.84f, 0.12f, night), 0.28f);
                        g = Lerp(g, Lerp(0.90f, 0.08f, night), 0.28f);
                        b = Lerp(b, Lerp(0.94f, 0.10f, night), 0.28f);
                    }
                }

                int o = idx * 4;
                rgba[o] = ToByte(r);
                rgba[o + 1] = ToByte(g);
                rgba[o + 2] = ToByte(b);
                rgba[o + 3] = 255;
            }
        }

        ExtractSpotHeights(ws, in req, span, invMetersPerDegLat, invMetersPerDegLon);
    }

    public static void EvaluateHypsometricRgb(
        double elevationM,
        bool isWater,
        float nightFactor,
        bool showRelief,
        out float r,
        out float g,
        out float b)
    {
        if (isWater)
        {
            r = Lerp(0.70f, 0.036f, nightFactor);
            g = Lerp(0.80f, 0.044f, nightFactor);
            b = Lerp(0.85f, 0.068f, nightFactor);
            return;
        }

        if (!showRelief)
        {
            r = Lerp(0.88f, 0.052f, nightFactor);
            g = Lerp(0.83f, 0.042f, nightFactor);
            b = Lerp(0.70f, 0.048f, nightFactor);
            return;
        }

        // Authentic 1944 WW2 RAF/GSGS aeronautical hypsometric parchment ramp.
        float dr, dg, db;
        if (elevationM < 100.0)
        {
            float t = (float)DeterministicMath.Clamp(elevationM / 100.0, 0.0, 1.0);
            dr = Lerp(0.89f, 0.86f, t);
            dg = Lerp(0.86f, 0.84f, t);
            db = Lerp(0.74f, 0.70f, t);
        }
        else if (elevationM < 300.0)
        {
            float t = (float)((elevationM - 100.0) / 200.0);
            dr = Lerp(0.86f, 0.83f, t);
            dg = Lerp(0.84f, 0.78f, t);
            db = Lerp(0.70f, 0.62f, t);
        }
        else if (elevationM < 700.0)
        {
            float t = (float)((elevationM - 300.0) / 400.0);
            dr = Lerp(0.83f, 0.78f, t);
            dg = Lerp(0.78f, 0.68f, t);
            db = Lerp(0.62f, 0.50f, t);
        }
        else if (elevationM < 1400.0)
        {
            float t = (float)((elevationM - 700.0) / 700.0);
            dr = Lerp(0.78f, 0.70f, t);
            dg = Lerp(0.68f, 0.55f, t);
            db = Lerp(0.50f, 0.40f, t);
        }
        else if (elevationM < 2400.0)
        {
            float t = (float)((elevationM - 1400.0) / 1000.0);
            dr = Lerp(0.70f, 0.76f, t);
            dg = Lerp(0.55f, 0.70f, t);
            db = Lerp(0.40f, 0.64f, t);
        }
        else
        {
            float t = (float)DeterministicMath.Clamp((elevationM - 2400.0) / 1600.0, 0.0, 1.0);
            dr = Lerp(0.76f, 0.87f, t);
            dg = Lerp(0.70f, 0.84f, t);
            db = Lerp(0.64f, 0.82f, t);
        }

        // Night cockpit dark-slate crimson relief (elevations lift warm amber-red gently without glare).
        float elevNorm = (float)DeterministicMath.Clamp(elevationM / 2500.0, 0.0, 1.0);
        float nr = 0.052f + elevNorm * 0.145f;
        float ng = 0.036f + elevNorm * 0.050f;
        float nb = 0.042f + elevNorm * 0.032f;

        r = Lerp(dr, nr, nightFactor);
        g = Lerp(dg, ng, nightFactor);
        b = Lerp(db, nb, nightFactor);
    }

    private static void ExtractSpotHeights(
        Workspace ws,
        in RenderRequest req,
        double span,
        double invMetersPerDegLat,
        double invMetersPerDegLon)
    {
        ws.SpotHeightCount = 0;
        if (!req.ShowRelief || (ws.MaxElevationM - ws.MinElevationM) < 45.0)
            return;

        int size = ws.Size;
        int margin = System.Math.Max(8, size / 12);
        int cell = System.Math.Max(16, size / 4);
        double[] heights = ws.Heights;
        byte[] masks = ws.Masks;

        // Partition chart into a coarse 3x3 grid and pick prominent distinct local peaks.
        int count = 0;
        int minSepPx = size / 5;
        int minSepSq = minSepPx * minSepPx;

        for (int cy = margin; cy < size - margin && count < MaxSpotHeights; cy += cell)
        {
            int yEnd = System.Math.Min(size - margin, cy + cell);
            for (int cx = margin; cx < size - margin && count < MaxSpotHeights; cx += cell)
            {
                int xEnd = System.Math.Min(size - margin, cx + cell);
                double bestH = double.MinValue;
                double sumH = 0.0;
                int samples = 0;
                int bestX = -1, bestY = -1;

                for (int y = cy; y < yEnd; y += 2)
                {
                    int row = y * size;
                    for (int x = cx; x < xEnd; x += 2)
                    {
                        if (NavTerrainMaskBits.IsWater(masks[row + x])) continue;
                        double hv = heights[row + x];
                        sumH += hv;
                        samples++;
                        if (hv > bestH)
                        {
                            bestH = hv;
                            bestX = x;
                            bestY = y;
                        }
                    }
                }

                if (bestX < 0 || samples < 8) continue;
                double meanH = sumH / samples;
                if (bestH < 120.0 || (bestH - meanH) < 35.0) continue;

                // Ensure minimum spacing from already picked spot heights (replace lower peak if closer).
                int conflict = -1;
                for (int k = 0; k < count; k++)
                {
                    int ox = (int)(ws.SpotHeights[k].U * size);
                    int oy = (int)(ws.SpotHeights[k].V * size);
                    int dx = bestX - ox, dy = bestY - oy;
                    if (dx * dx + dy * dy < minSepSq)
                    {
                        conflict = k;
                        break;
                    }
                }

                double u = (bestX + 0.5) / size;
                double v = (bestY + 0.5) / size;
                double dEast = (u - 0.5) * span;
                double dNorth = (0.5 - v) * span;
                double lat = req.CenterLatDeg + dNorth * invMetersPerDegLat;
                double lon = req.UseGlobeGeodetic
                    ? GlobalBiomeModel.WrapLonDeg(req.CenterLonDeg + dEast * invMetersPerDegLon)
                    : req.CenterLonDeg + dEast * invMetersPerDegLon;
                var candidate = new NavSpotHeight(
                    u, v, lat, lon, req.CenterEastM + dEast, req.CenterNorthM + dNorth,
                    (int)DeterministicMath.Floor(bestH + 0.5));

                if (conflict >= 0)
                {
                    if (candidate.ElevationMeters > ws.SpotHeights[conflict].ElevationMeters)
                        ws.SpotHeights[conflict] = candidate;
                }
                else
                {
                    ws.SpotHeights[count++] = candidate;
                }
            }
        }

        ws.SpotHeightCount = count;
    }

    private static float Lerp(float a, float b, float t) => a + (b - a) * t;

    private static byte ToByte(float v)
    {
        float c = v < 0.0f ? 0.0f : (v > 1.0f ? 1.0f : v);
        return (byte)(c * 255.0f + 0.5f);
    }
}
