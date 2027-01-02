using System;
using System.Collections.Generic;
using System.Globalization;
using Godot;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.Online;
using IronSkies.FlightModel.World;

namespace IronSkies.Game.Map;

/// <summary>Interactive hover hit target populated during chart rendering (0 B steady state).</summary>
internal readonly record struct NavHitTarget(
    Vector2 ScreenPos,
    float HitRadiusPx,
    NavPictogramKind Pictogram,
    string Title,
    string Detail,
    double WorldEastM,
    double WorldNorthM,
    double WorldLatDeg,
    double WorldLonDeg,
    byte Priority);

/// <summary>
/// Shared zero-allocation Canvas2D military cartographic renderer for both Compact and Large
/// navigation charts (ADR-0071 / Spec 0171). Draws terrain relief raster, coastlines, named
/// rivers, railways, major roads, graticule &amp; range rings, decluttered places/peaks/ports/dams,
/// oriented airfields, online operational layers, contacts, ruler, edge pointers, and legend icons.
/// </summary>
internal sealed partial class NavigationChartRenderer
{
    public const int MaxHitTargets = 256;
    private const int MaxLabelBoxes = 128;

    private readonly Rect2[] _placedLabels = new Rect2[MaxLabelBoxes];
    private int _placedLabelCount;

    private readonly NavHitTarget[] _hitTargets = new NavHitTarget[MaxHitTargets];
    private int _hitTargetCount;

    private readonly Vector2[] _polyScratch = new Vector2[4];
    private readonly Vector2[] _triScratch = new Vector2[3];
    private readonly Vector2[] _pennantScratch = new Vector2[3];
    private readonly Vector2[] _trailPtsScratch = new Vector2[NavigationChartViewportModel.TrailCapacity + 1];

    public int HitTargetCount => _hitTargetCount;

    public bool TryPickHover(Vector2 point, out NavHitTarget picked)
    {
        picked = default;
        float bestScore = float.MaxValue;
        int bestIdx = -1;

        for (int i = 0; i < _hitTargetCount; i++)
        {
            ref readonly NavHitTarget t = ref _hitTargets[i];
            float distSq = t.ScreenPos.DistanceSquaredTo(point);
            float maxSq = t.HitRadiusPx * t.HitRadiusPx;
            if (distSq > maxSq) continue;

            float score = MathF.Sqrt(distSq) - t.Priority * 1.4f;
            if (score < bestScore)
            {
                bestScore = score;
                bestIdx = i;
            }
        }

        if (bestIdx < 0) return false;
        picked = _hitTargets[bestIdx];
        return true;
    }

    public void BeginFrame()
    {
        _placedLabelCount = 0;
        _hitTargetCount = 0;
    }

    private void RegisterHit(
        Vector2 pos, float radius, NavPictogramKind kind,
        string title, string detail,
        double eastM, double northM, double latDeg, double lonDeg, byte priority)
    {
        if (_hitTargetCount >= MaxHitTargets) return;
        _hitTargets[_hitTargetCount++] = new NavHitTarget(
            pos, radius, kind, title, detail, eastM, northM, latDeg, lonDeg, priority);
    }

    public void DrawTerrainRaster(
        Control canvas,
        Rect2 chartRect,
        NavigationChartViewportModel vp,
        NavigationChartTerrainBaker baker,
        in KneeboardPalette pal)
    {
        Color fallbackBg = ToColor(pal.ChartBackground);
        canvas.DrawRect(chartRect, fallbackBg);

        if (baker.Texture is not { } tex) return;

        // Reproject the last baked raster seamlessly into the live viewport so panning/zooming
        // stays completely smooth even while a sharper worker bake is in flight.
        NavigationChartTerrainRasterizer.RenderRequest baked = baker.PublishedRequest;
        double aspect = chartRect.Size.X / Math.Max(1.0, chartRect.Size.Y);
        double bHalf = baked.HalfExtentMeters;
        double cosLat = Math.Max(0.08, Math.Cos(baked.CenterLatDeg * Math.PI / 180.0));

        double tlLat = baked.CenterLatDeg + bHalf / 111_132.92;
        double tlLon = baked.CenterLonDeg - bHalf / (111_132.92 * cosLat);
        double brLat = baked.CenterLatDeg - bHalf / 111_132.92;
        double brLon = baked.CenterLonDeg + bHalf / (111_132.92 * cosLat);

        vp.ProjectWorldToUv(baked.CenterEastM - bHalf, baked.CenterNorthM + bHalf, tlLat, tlLon, aspect, out double u0, out double v0, out _);
        vp.ProjectWorldToUv(baked.CenterEastM + bHalf, baked.CenterNorthM - bHalf, brLat, brLon, aspect, out double u1, out double v1, out _);

        Vector2 p0 = UvToScreen(chartRect, u0, v0);
        Vector2 p1 = UvToScreen(chartRect, u1, v1);
        Rect2 dst = new(p0, p1 - p0);
        if (dst.Size.X > 4.0f && dst.Size.Y > 4.0f)
        {
            // Clip texture rect manually to chartRect via source UV sub-rect so it never bleeds outside the chart frame!
            float left = MathF.Max(chartRect.Position.X, dst.Position.X);
            float top = MathF.Max(chartRect.Position.Y, dst.Position.Y);
            float right = MathF.Min(chartRect.End.X, dst.End.X);
            float bottom = MathF.Min(chartRect.End.Y, dst.End.Y);
            if (right > left + 1.0f && bottom > top + 1.0f)
            {
                float sx0 = (left - dst.Position.X) / dst.Size.X * tex.GetWidth();
                float sy0 = (top - dst.Position.Y) / dst.Size.Y * tex.GetHeight();
                float sx1 = (right - dst.Position.X) / dst.Size.X * tex.GetWidth();
                float sy1 = (bottom - dst.Position.Y) / dst.Size.Y * tex.GetHeight();
                canvas.DrawTextureRectRegion(
                    tex,
                    new Rect2(left, top, right - left, bottom - top),
                    new Rect2(sx0, sy0, sx1 - sx0, sy1 - sy0));
            }
        }
    }

    public void DrawCoastlines(
        Control canvas,
        Rect2 chartRect,
        NavigationChartViewportModel vp,
        in KneeboardPalette pal)
    {
        // At tactical/sector/operational zoom (<180 km), the rasterizer renders high-resolution
        // DEM/watermask shoreline ink directly — skip coarse 1:50M vector chords that cut across bays.
        if (!vp.HasLayer(NavMapLayers.Water) || !vp.UseGlobeGeodetic || vp.ActiveHalfExtentMeters < 180_000.0)
            return;

        float night = pal.NightFactor;
        Color coastInk = LerpColor(new(0.20f, 0.34f, 0.44f, 0.72f), new(0.56f, 0.22f, 0.14f, 0.65f), night);
        double aspect = chartRect.Size.X / Math.Max(1.0, chartRect.Size.Y);
        vp.ScreenToWorld(0.0, 0.0, aspect, out _, out _, out double maxLat, out double minLon);
        vp.ScreenToWorld(1.0, 1.0, aspect, out _, out _, out double minLat, out double maxLon);

        if (ViewportIntersectsGeoBox(
            minLat, maxLat, minLon, maxLon,
            EuropeanCoastlinesData.ClipMinLatDeg, EuropeanCoastlinesData.ClipMaxLatDeg,
            EuropeanCoastlinesData.ClipMinLonDeg, EuropeanCoastlinesData.ClipMaxLonDeg))
        {
            DrawCoastlineSet(canvas, chartRect, vp, aspect, coastInk, EuropeanCoastlinesData.Polygons, clipEuropeBounds: true);
        }

        if (ViewportIntersectsGeoBox(minLat, maxLat, minLon, maxLon, -11.5, -4.5, 154.0, 163.0))
        {
            DrawCoastlineSet(canvas, chartRect, vp, aspect, coastInk, SolomonsCoastlinesData.Polygons, clipEuropeBounds: false);
        }
    }

    private static bool ViewportIntersectsGeoBox(
        double viewMinLat, double viewMaxLat, double viewMinLon, double viewMaxLon,
        double boxMinLat, double boxMaxLat, double boxMinLon, double boxMaxLon)
    {
        if (viewMaxLat < boxMinLat || viewMinLat > boxMaxLat)
            return false;
        if (viewMinLon <= viewMaxLon)
            return viewMaxLon >= boxMinLon && viewMinLon <= boxMaxLon;
        return viewMinLon <= boxMaxLon || viewMaxLon >= boxMinLon;
    }

    private static void DrawCoastlineSet(
        Control canvas,
        Rect2 chartRect,
        NavigationChartViewportModel vp,
        double aspect,
        Color coastInk,
        WeatherMapPolyline[] polys,
        bool clipEuropeBounds)
    {
        for (int i = 0; i < polys.Length; i++)
        {
            double[] pairs = polys[i].LatLonPairs;
            int n = pairs.Length / 2;
            if (n < 3) continue;

            for (int k = 0; k < n; k++)
            {
                int next = (k + 1) % n;
                double lat0 = pairs[k * 2], lon0 = pairs[k * 2 + 1];
                double lat1 = pairs[next * 2], lon1 = pairs[next * 2 + 1];
                if (clipEuropeBounds && EuropeanCoastlinesData.IsClipBoundarySegment(lat0, lon0, lat1, lon1)) continue;
                if (Math.Abs(lat1 - lat0) > 1.2 || Math.Abs(NavigationChartViewportModel.WrapLon(lon1 - lon0)) > 1.6) continue;

                vp.ProjectWorldToUv(0, 0, lat0, lon0, aspect, out double u0, out double v0, out _);
                vp.ProjectWorldToUv(0, 0, lat1, lon1, aspect, out double u1, out double v1, out _);
                Vector2 a = UvToScreen(chartRect, u0, v0);
                Vector2 b = UvToScreen(chartRect, u1, v1);
                if (TryClipSegment(a, b, chartRect, out Vector2 ca, out Vector2 cb))
                {
                    canvas.DrawLine(ca, cb, coastInk, 1.15f, antialiased: true);
                }
            }
        }
    }

    public void DrawRivers(
        Control canvas,
        Font font,
        Rect2 chartRect,
        NavigationChartViewportModel vp,
        NavigationChartCatalog catalog,
        in KneeboardPalette pal,
        bool largeMap)
    {
        if (!vp.HasLayer(NavMapLayers.Water) || catalog.Rivers.Length == 0) return;

        float night = pal.NightFactor;
        Color riverCol = LerpColor(new(0.22f, 0.44f, 0.64f, 0.86f), new(0.46f, 0.20f, 0.22f, 0.78f), night);
        Color riverLabelCol = LerpColor(new(0.14f, 0.34f, 0.54f, 0.92f), new(0.68f, 0.28f, 0.22f, 0.86f), night);
        Color labelBg = ToColor(pal.ChartBackground);
        labelBg.A = 0.62f;

        double aspect = chartRect.Size.X / Math.Max(1.0, chartRect.Size.Y);
        vp.ScreenToWorld(0.0, 0.0, aspect, out double minE, out double maxN, out double maxLat, out double minLon);
        vp.ScreenToWorld(1.0, 1.0, aspect, out double maxE, out double minN, out double minLat, out double maxLon);

        int labeledRivers = 0;
        int maxRiverLabels = largeMap ? 14 : 3;

        for (int r = 0; r < catalog.Rivers.Length; r++)
        {
            NavRiverEntry river = catalog.Rivers[r];
            bool intersects = vp.UseGlobeGeodetic
                ? (minLon <= maxLon
                    ? river.IntersectsGeo(minLat, maxLat, minLon, maxLon)
                    : river.IntersectsGeo(minLat, maxLat, minLon, 180.0)
                        || river.IntersectsGeo(minLat, maxLat, -180.0, maxLon))
                : river.IntersectsEnu(minE, maxE, minN, maxN);
            if (!intersects) continue;

            float widthPx = river.WidthMeters >= 120.0f ? 2.1f : (river.WidthMeters >= 60.0f ? 1.5f : 1.1f);
            bool hasGeo = river.LatDeg.Length == river.PointCount;
            Vector2 labelAnchor = Vector2.Zero;
            bool hasLabelAnchor = false;
            int visibleSegs = 0;

            for (int k = 0; k < river.PointCount - 1; k++)
            {
                vp.ProjectWorldToUv(
                    river.EastM[k], river.NorthM[k],
                    hasGeo ? river.LatDeg[k] : 0.0, hasGeo ? river.LonDeg[k] : 0.0,
                    aspect, out double u0, out double v0, out _);
                vp.ProjectWorldToUv(
                    river.EastM[k + 1], river.NorthM[k + 1],
                    hasGeo ? river.LatDeg[k + 1] : 0.0, hasGeo ? river.LonDeg[k + 1] : 0.0,
                    aspect, out double u1, out double v1, out _);

                Vector2 a = UvToScreen(chartRect, u0, v0);
                Vector2 b = UvToScreen(chartRect, u1, v1);
                if (!TryClipSegment(a, b, chartRect, out Vector2 ca, out Vector2 cb)) continue;

                canvas.DrawLine(ca, cb, riverCol, widthPx, antialiased: true);
                visibleSegs++;
                if (!hasLabelAnchor && visibleSegs == 2)
                {
                    labelAnchor = (ca + cb) * 0.5f;
                    hasLabelAnchor = true;
                }
            }

            if (hasLabelAnchor && labeledRivers < maxRiverLabels && !string.IsNullOrWhiteSpace(river.Name))
            {
                if (TryDrawDeclutteredLabel(canvas, font, chartRect, labelAnchor, river.Name, 9, riverLabelCol, labelBg, offsetY: -6.0f))
                {
                    labeledRivers++;
                }
            }
        }
    }

    public void DrawRailAndRoads(
        Control canvas,
        Rect2 chartRect,
        NavigationChartViewportModel vp,
        NavigationChartCatalog catalog,
        in KneeboardPalette pal,
        bool largeMap)
    {
        if (!vp.HasLayer(NavMapLayers.RailAndRoads)) return;
        double half = vp.ActiveHalfExtentMeters;
        if (half > (largeMap ? 175_000.0 : 75_000.0)) return;

        float night = pal.NightFactor;
        double aspect = chartRect.Size.X / Math.Max(1.0, chartRect.Size.Y);

        // Roads first (underneath railways).
        Color roadPrimary = LerpColor(new(0.68f, 0.36f, 0.18f, 0.62f), new(0.46f, 0.18f, 0.12f, 0.52f), night);
        Color roadSecondary = LerpColor(new(0.62f, 0.44f, 0.24f, 0.40f), new(0.36f, 0.14f, 0.10f, 0.36f), night);
        NavCorridorSegment[] roads = catalog.RoadSegments;
        bool showSecondary = half <= (largeMap ? 65_000.0 : 28_000.0);

        for (int i = 0; i < roads.Length; i++)
        {
            ref readonly NavCorridorSegment s = ref roads[i];
            if (s.ClassKind != 0 && !showSecondary) continue;
            vp.ProjectWorldToUv(s.East0, s.North0, s.Lat0, s.Lon0, aspect, out double u0, out double v0, out _);
            vp.ProjectWorldToUv(s.East1, s.North1, s.Lat1, s.Lon1, aspect, out double u1, out double v1, out _);
            if (!TryClipSegment(UvToScreen(chartRect, u0, v0), UvToScreen(chartRect, u1, v1), chartRect, out Vector2 ca, out Vector2 cb))
                continue;
            canvas.DrawLine(ca, cb, s.ClassKind == 0 ? roadPrimary : roadSecondary, s.ClassKind == 0 ? 1.35f : 0.9f, antialiased: true);
        }

        // Railways (classic WW2 black ink with crosstie ticks when zoomed in!).
        Color railCol = LerpColor(new(0.14f, 0.13f, 0.12f, 0.78f), new(0.66f, 0.24f, 0.15f, 0.68f), night);
        bool drawTies = half <= (largeMap ? 70_000.0 : 28_000.0);
        NavCorridorSegment[] rails = catalog.RailSegments;

        for (int i = 0; i < rails.Length; i++)
        {
            ref readonly NavCorridorSegment s = ref rails[i];
            vp.ProjectWorldToUv(s.East0, s.North0, s.Lat0, s.Lon0, aspect, out double u0, out double v0, out _);
            vp.ProjectWorldToUv(s.East1, s.North1, s.Lat1, s.Lon1, aspect, out double u1, out double v1, out _);
            if (!TryClipSegment(UvToScreen(chartRect, u0, v0), UvToScreen(chartRect, u1, v1), chartRect, out Vector2 ca, out Vector2 cb))
                continue;

            canvas.DrawLine(ca, cb, railCol, 1.3f, antialiased: true);
            if (drawTies)
            {
                Vector2 d = cb - ca;
                float len = d.Length();
                if (len >= 9.0f)
                {
                    Vector2 dir = d / len;
                    Vector2 perp = new(-dir.Y * 2.4f, dir.X * 2.4f);
                    for (float t = 4.5f; t < len - 2.0f; t += 9.0f)
                    {
                        Vector2 p = ca + dir * t;
                        canvas.DrawLine(p - perp, p + perp, railCol, 1.0f);
                    }
                }
            }
        }
    }

    public void DrawGridAndRangeRings(
        Control canvas,
        Font font,
        Rect2 chartRect,
        NavigationChartViewportModel vp,
        in KneeboardPalette pal,
        bool largeMap)
    {
        if (!vp.HasLayer(NavMapLayers.Grid)) return;

        Color gridCol = ToColor(pal.GridLine);
        Color ringCol = ToColor(pal.RangeRing);
        Color ringLblCol = ToColor(pal.RangeRingLabel);
        Color bgPill = ToColor(pal.ChartBackground);
        bgPill.A = 0.78f;

        double aspect = chartRect.Size.X / Math.Max(1.0, chartRect.Size.Y);
        NavZoomPreset preset = vp.NearestPreset();

        if (vp.UseGlobeGeodetic && largeMap)
        {
            // Geographic Lat/Lon graticule on Large Globe chart.
            vp.ScreenToWorld(0.0, 0.0, aspect, out _, out _, out double maxLat, out double minLon);
            vp.ScreenToWorld(1.0, 1.0, aspect, out _, out _, out double minLat, out double maxLon);
            double stepDeg = vp.ActiveHalfExtentMeters <= 30_000.0 ? 0.25
                : (vp.ActiveHalfExtentMeters <= 100_000.0 ? 0.5 : 1.0);

            double firstLat = Math.Ceiling(minLat / stepDeg) * stepDeg;
            for (double lat = firstLat; lat <= maxLat + 1e-6; lat += stepDeg)
            {
                vp.ProjectWorldToUv(0, 0, lat, vp.CenterLonDeg, aspect, out _, out double v, out _);
                float y = chartRect.Position.Y + (float)v * chartRect.Size.Y;
                if (y <= chartRect.Position.Y + 10.0f || y >= chartRect.End.Y - 10.0f) continue;
                canvas.DrawLine(new Vector2(chartRect.Position.X, y), new Vector2(chartRect.End.X, y), gridCol, 0.9f);
                string tag = FormatDegMinute(lat, 'N', 'S');
                canvas.DrawRect(new Rect2(chartRect.Position.X + 3.0f, y - 10.0f, 44.0f, 11.0f), bgPill);
                canvas.DrawString(font, new Vector2(chartRect.Position.X + 5.0f, y - 1.0f), tag, HorizontalAlignment.Left, 42.0f, 9, ringLblCol);
            }

            double lonSpan = maxLon - minLon;
            if (lonSpan < 0.0) lonSpan += 360.0;
            double unwrappedMaxLon = minLon + lonSpan;
            double firstLon = Math.Ceiling(minLon / stepDeg) * stepDeg;
            for (double rawLon = firstLon; rawLon <= unwrappedMaxLon + 1e-6; rawLon += stepDeg)
            {
                double lon = NavigationChartViewportModel.WrapLon(rawLon);
                vp.ProjectWorldToUv(0, 0, vp.CenterLatDeg, lon, aspect, out double u, out _, out _);
                float x = chartRect.Position.X + (float)u * chartRect.Size.X;
                if (x <= chartRect.Position.X + 38.0f || x >= chartRect.End.X - 38.0f) continue;
                canvas.DrawLine(new Vector2(x, chartRect.Position.Y), new Vector2(x, chartRect.End.Y), gridCol, 0.9f);
                string tag = FormatDegMinute(lon, 'E', 'W');
                canvas.DrawRect(new Rect2(x + 2.0f, chartRect.Position.Y + 3.0f, 46.0f, 11.0f), bgPill);
                canvas.DrawString(font, new Vector2(x + 4.0f, chartRect.Position.Y + 12.0f), tag, HorizontalAlignment.Left, 44.0f, 9, ringLblCol);
            }
        }
        else
        {
            // World-anchored metric grid lines.
            double spacing = preset.GridSpacingMeters;
            double halfY = vp.ActiveHalfExtentMeters;
            double halfX = halfY * aspect;
            double anchorE = vp.UseGlobeGeodetic
                ? vp.CenterLonDeg * 111_132.92 * Math.Max(0.10, Math.Cos(vp.CenterLatDeg * Math.PI / 180.0))
                : vp.CenterEastM;
            double anchorN = vp.UseGlobeGeodetic ? vp.CenterLatDeg * 111_132.92 : vp.CenterNorthM;

            double firstE = Math.Ceiling((anchorE - halfX) / spacing) * spacing;
            for (double e = firstE; e <= anchorE + halfX; e += spacing)
            {
                float gx = chartRect.Position.X + (float)(0.5 + (e - anchorE) / (2.0 * halfX)) * chartRect.Size.X;
                if (gx > chartRect.Position.X + 2.0f && gx < chartRect.End.X - 2.0f)
                    canvas.DrawLine(new Vector2(gx, chartRect.Position.Y), new Vector2(gx, chartRect.End.Y), gridCol, 0.9f);
            }

            double firstN = Math.Ceiling((anchorN - halfY) / spacing) * spacing;
            for (double n = firstN; n <= anchorN + halfY; n += spacing)
            {
                float gy = chartRect.Position.Y + (float)(0.5 - (n - anchorN) / (2.0 * halfY)) * chartRect.Size.Y;
                if (gy > chartRect.Position.Y + 2.0f && gy < chartRect.End.Y - 2.0f)
                    canvas.DrawLine(new Vector2(chartRect.Position.X, gy), new Vector2(chartRect.End.X, gy), gridCol, 0.9f);
            }
        }

        // Ownship concentric range rings.
        if (vp.ProjectWorldToUv(vp.PlayerEastM, vp.PlayerNorthM, vp.PlayerLatDeg, vp.PlayerLonDeg, aspect, out double pu, out double pv, out _))
        {
            Vector2 pCenter = UvToScreen(chartRect, pu, pv);
            float pxPerMeter = chartRect.Size.Y / (float)(2.0 * vp.ActiveHalfExtentMeters);
            float rIn = (float)(preset.InnerRingKm * 1000.0) * pxPerMeter;
            float rOut = (float)(preset.OuterRingKm * 1000.0) * pxPerMeter;

            if (rIn >= 16.0f && rIn <= chartRect.Size.Y * 0.95f)
            {
                DrawClippedCircle(canvas, chartRect, pCenter, rIn, ringCol, 1.05f, 64);
                DrawRangeLabel(canvas, font, chartRect, pCenter, rIn, preset.InnerRingKm, ringLblCol, bgPill);
            }

            if (rOut >= 32.0f && rOut <= chartRect.Size.Y * 0.98f)
            {
                DrawClippedCircle(canvas, chartRect, pCenter, rOut, ringCol, 1.15f, 72);
                DrawRangeLabel(canvas, font, chartRect, pCenter, rOut, preset.OuterRingKm, ringLblCol, bgPill);
            }
        }
    }

    public void DrawSpotHeights(
        Control canvas,
        Font font,
        Rect2 chartRect,
        NavigationChartViewportModel vp,
        NavigationChartTerrainBaker baker,
        in KneeboardPalette pal,
        bool largeMap)
    {
        if (!vp.HasLayer(NavMapLayers.Relief) || baker.SpotHeightCount <= 0) return;

        Color col = LerpColor(new(0.28f, 0.20f, 0.14f, 0.88f), new(0.76f, 0.34f, 0.18f, 0.86f), pal.NightFactor);
        Color bg = ToColor(pal.ChartBackground);
        bg.A = 0.68f;
        double aspect = chartRect.Size.X / Math.Max(1.0, chartRect.Size.Y);
        int limit = largeMap ? baker.SpotHeightCount : Math.Min(3, baker.SpotHeightCount);

        ReadOnlySpan<NavSpotHeight> spots = baker.SpotHeights;
        for (int i = 0; i < limit; i++)
        {
            ref readonly NavSpotHeight s = ref spots[i];
            if (!vp.ProjectWorldToUv(s.EastM, s.NorthM, s.LatDeg, s.LonDeg, aspect, out double u, out double v, out _))
                continue;
            if (u < 0.05 || u > 0.95 || v < 0.06 || v > 0.94) continue;
            Vector2 p = UvToScreen(chartRect, u, v);

            _triScratch[0] = p + new Vector2(0.0f, -4.0f);
            _triScratch[1] = p + new Vector2(3.6f, 2.5f);
            _triScratch[2] = p + new Vector2(-3.6f, 2.5f);
            canvas.DrawColoredPolygon(_triScratch, col);

            string txt = string.Create(CultureInfo.InvariantCulture, $"{s.ElevationMeters}m");
            TryDrawDeclutteredLabel(canvas, font, chartRect, p, txt, 8, col, bg, offsetY: -6.0f);
            RegisterHit(p, 11.0f, NavPictogramKind.SpotHeight,
                string.Create(CultureInfo.InvariantCulture, $"{s.ElevationMeters} m MSL"),
                string.Empty, s.EastM, s.NorthM, s.LatDeg, s.LonDeg, priority: 2);
        }
    }

    public void DrawPlaces(
        Control canvas,
        Font font,
        Rect2 chartRect,
        NavigationChartViewportModel vp,
        NavigationChartCatalog catalog,
        in KneeboardPalette pal,
        bool largeMap,
        bool hideStrategicFacilities = false)
    {
        if (!vp.HasLayer(NavMapLayers.Places) || catalog.Places.Length == 0) return;

        double aspect = chartRect.Size.X / Math.Max(1.0, chartRect.Size.Y);
        double half = vp.ActiveHalfExtentMeters;
        float night = pal.NightFactor;

        Color cityDot = ToColor(pal.CityDot);
        Color cityLbl = ToColor(pal.CityLabel);
        Color stratCol = LerpColor(new(0.42f, 0.18f, 0.12f, 0.94f), new(0.86f, 0.36f, 0.20f, 0.92f), night);
        Color portCol = LerpColor(new(0.10f, 0.30f, 0.56f, 0.92f), new(0.56f, 0.32f, 0.22f, 0.90f), night);
        Color damCol = LerpColor(new(0.12f, 0.38f, 0.46f, 0.94f), new(0.62f, 0.32f, 0.18f, 0.90f), night);
        Color lmCol = LerpColor(new(0.36f, 0.24f, 0.12f, 0.88f), new(0.72f, 0.34f, 0.18f, 0.84f), night);
        Color peakCol = LerpColor(new(0.32f, 0.22f, 0.14f, 0.90f), new(0.74f, 0.34f, 0.18f, 0.86f), night);
        Color bg = ToColor(pal.ChartBackground);
        bg.A = 0.78f;

        int maxShown = largeMap ? 58 : 16;
        int shown = 0;

        for (int i = 0; i < catalog.Places.Length && shown < maxShown; i++)
        {
            ref readonly NavPlaceEntry pl = ref catalog.Places[i];
            if (hideStrategicFacilities && pl.Kind == NavPlaceKind.StrategicFacility) continue;
            if (!NavigationChartCatalog.IsPlaceVisibleAtExtent(pl.Kind, half, largeMap)) continue;
            if (!vp.ProjectWorldToUv(pl.EastM, pl.NorthM, pl.LatDeg, pl.LonDeg, aspect, out double u, out double v, out _))
                continue;
            if (u < 0.025 || u > 0.975 || v < 0.035 || v > 0.965) continue;

            Vector2 p = UvToScreen(chartRect, u, v);
            int fontSize = pl.Kind switch
            {
                NavPlaceKind.Capital => largeMap ? 12 : 10,
                NavPlaceKind.MajorCity or NavPlaceKind.StrategicTown => largeMap ? 11 : 10,
                _ => largeMap ? 10 : 9,
            };

            Color lblCol = cityLbl;
            switch (pl.Kind)
            {
                case NavPlaceKind.Capital:
                    canvas.DrawCircle(p, 5.2f, bg);
                    canvas.DrawArc(p, 5.0f, 0.0f, Mathf.Tau, 18, cityDot, 1.8f, antialiased: true);
                    canvas.DrawCircle(p, 2.3f, cityDot);
                    break;

                case NavPlaceKind.MajorCity:
                    canvas.DrawCircle(p, 4.0f, bg);
                    canvas.DrawArc(p, 3.8f, 0.0f, Mathf.Tau, 16, cityDot, 1.4f, antialiased: true);
                    canvas.DrawCircle(p, 1.8f, cityDot);
                    break;

                case NavPlaceKind.StrategicTown:
                    canvas.DrawCircle(p, 4.0f, bg);
                    canvas.DrawArc(p, 3.8f, 0.0f, Mathf.Tau, 16, stratCol, 1.5f, antialiased: true);
                    canvas.DrawCircle(p, 1.8f, stratCol);
                    lblCol = stratCol;
                    break;

                case NavPlaceKind.Port:
                    DrawAnchorIcon(canvas, p, 4.5f, portCol, bg);
                    lblCol = portCol;
                    break;

                case NavPlaceKind.Dam:
                    canvas.DrawLine(p + new Vector2(-4.5f, 0), p + new Vector2(4.5f, 0), bg, 4.2f);
                    canvas.DrawLine(p + new Vector2(-4.0f, 0), p + new Vector2(4.0f, 0), damCol, 2.4f);
                    canvas.DrawLine(p + new Vector2(-2.5f, -3.0f), p + new Vector2(-2.5f, 3.0f), damCol, 1.4f);
                    canvas.DrawLine(p + new Vector2(2.5f, -3.0f), p + new Vector2(2.5f, 3.0f), damCol, 1.4f);
                    lblCol = damCol;
                    break;

                case NavPlaceKind.Peak:
                    _triScratch[0] = p + new Vector2(0, -4.8f);
                    _triScratch[1] = p + new Vector2(4.4f, 3.0f);
                    _triScratch[2] = p + new Vector2(-4.4f, 3.0f);
                    canvas.DrawColoredPolygon(_triScratch, peakCol);
                    lblCol = peakCol;
                    break;

                case NavPlaceKind.Landmark:
                    _polyScratch[0] = p + new Vector2(0, -3.8f);
                    _polyScratch[1] = p + new Vector2(3.8f, 0);
                    _polyScratch[2] = p + new Vector2(0, 3.8f);
                    _polyScratch[3] = p + new Vector2(-3.8f, 0);
                    canvas.DrawColoredPolygon(_polyScratch, lmCol);
                    lblCol = lmCol;
                    break;

                case NavPlaceKind.StrategicFacility:
                    canvas.DrawRect(new Rect2(p.X - 3.5f, p.Y - 3.5f, 7.0f, 7.0f), bg);
                    canvas.DrawRect(new Rect2(p.X - 3.0f, p.Y - 3.0f, 6.0f, 6.0f), stratCol, filled: false, width: 1.5f);
                    lblCol = stratCol;
                    break;

                default: // Town
                    canvas.DrawCircle(p, 2.8f, bg);
                    canvas.DrawArc(p, 2.6f, 0.0f, Mathf.Tau, 12, cityDot, 1.2f, antialiased: true);
                    break;
            }

            bool drawLabel = pl.Kind switch
            {
                NavPlaceKind.Landmark => largeMap && half <= 40_000.0,
                NavPlaceKind.StrategicFacility => largeMap && half <= 50_000.0,
                _ => true,
            };
            if (drawLabel)
            {
                string display = ShortenPlaceLabel(pl.Name, largeMap ? 22 : 16);
                TryDrawDeclutteredLabel(canvas, font, chartRect, p, display, fontSize, lblCol, bg, offsetY: -7.0f);
            }
            RegisterHit(
                p, 12.0f,
                NavigationChartLegendCatalog.ForPlaceKind(pl.Kind),
                pl.Name,
                pl.Subtitle,
                pl.EastM, pl.NorthM, pl.LatDeg, pl.LonDeg,
                priority: (byte)Math.Clamp(pl.Priority / 2, 1, 5));
            shown++;
        }
    }

    private static string ShortenPlaceLabel(string name, int maxLen)
    {
        if (string.IsNullOrWhiteSpace(name)) return string.Empty;
        string s = name.Trim();
        int slash = s.IndexOf(" / ", StringComparison.Ordinal);
        if (slash > 2) s = s.Substring(0, slash).TrimEnd();
        int paren = s.IndexOf(" (", StringComparison.Ordinal);
        if (paren > 2) s = s.Substring(0, paren).TrimEnd();
        if (s.Length <= maxLen) return s;
        return s.Substring(0, maxLen - 1).TrimEnd() + ".";
    }

    private bool TryDrawDeclutteredLabel(
        Control canvas, Font font, Rect2 chartRect,
        Vector2 anchor, string text, int fontSize, Color col, Color backdrop, float offsetY = -8.0f)
    {
        if (string.IsNullOrWhiteSpace(text)) return false;
        Vector2 sz = font.GetStringSize(text, HorizontalAlignment.Left, -1.0f, fontSize);
        float w = MathF.Min(156.0f, sz.X + 6.0f);
        float h = fontSize + 4.0f;

        // Try 4 clean cardinal offsets (above-right, below-right, above-left, below-left).
        Span<Vector2> candidates =
        [
            new Vector2(anchor.X + 6.0f, anchor.Y + offsetY - h + 3.0f),
            new Vector2(anchor.X + 6.0f, anchor.Y + 5.0f),
            new Vector2(anchor.X - 6.0f - w, anchor.Y + offsetY - h + 3.0f),
            new Vector2(anchor.X - 6.0f - w, anchor.Y + 5.0f),
        ];

        for (int c = 0; c < candidates.Length; c++)
        {
            float x = Math.Clamp(candidates[c].X, chartRect.Position.X + 3.0f, MathF.Max(chartRect.Position.X + 3.0f, chartRect.End.X - w - 3.0f));
            float y = Math.Clamp(candidates[c].Y, chartRect.Position.Y + 3.0f, MathF.Max(chartRect.Position.Y + 3.0f, chartRect.End.Y - h - 3.0f));
            Rect2 rect = new(x, y, w, h);

            bool overlaps = false;
            for (int j = 0; j < _placedLabelCount; j++)
            {
                if (rect.Intersects(_placedLabels[j])) { overlaps = true; break; }
            }

            if (!overlaps)
            {
                if (_placedLabelCount < MaxLabelBoxes) _placedLabels[_placedLabelCount++] = rect;
                canvas.DrawRect(rect, backdrop);
                canvas.DrawString(font, new Vector2(x + 3.0f, y + fontSize + 1.0f), text, HorizontalAlignment.Left, w - 4.0f, fontSize, col);
                return true;
            }
        }

        return false;
    }

    private static void DrawRangeLabel(
        Control canvas, Font font, Rect2 chartRect, Vector2 center, float radiusPx, double km, Color col, Color bg)
    {
        Vector2 lp = center + new Vector2(radiusPx * 0.4226f, radiusPx * 0.9063f);
        if (!chartRect.HasPoint(lp)) return;
        string txt = string.Create(CultureInfo.InvariantCulture, $"{km:0} km");
        canvas.DrawRect(new Rect2(lp.X - 18.0f, lp.Y - 9.0f, 36.0f, 11.0f), bg);
        canvas.DrawString(font, new Vector2(lp.X - 18.0f, lp.Y), txt, HorizontalAlignment.Center, 36.0f, 9, col);
    }

    private static void DrawClippedCircle(Control canvas, Rect2 clip, Vector2 c, float r, Color col, float w, int segs)
    {
        float step = Mathf.Tau / segs;
        Vector2 prev = c + new Vector2(r, 0.0f);
        for (int i = 1; i <= segs; i++)
        {
            float a = i * step;
            Vector2 cur = c + new Vector2(MathF.Cos(a) * r, MathF.Sin(a) * r);
            if (TryClipSegment(prev, cur, clip, out Vector2 ca, out Vector2 cb))
                canvas.DrawLine(ca, cb, col, w, antialiased: true);
            prev = cur;
        }
    }

    private static void DrawAnchorIcon(Control canvas, Vector2 p, float r, Color col, Color bg)
    {
        canvas.DrawCircle(p, r + 1.2f, bg);
        canvas.DrawLine(p + new Vector2(0, -r), p + new Vector2(0, r), col, 1.5f);
        canvas.DrawLine(p + new Vector2(-r * 0.6f, -r * 0.35f), p + new Vector2(r * 0.6f, -r * 0.35f), col, 1.3f);
        canvas.DrawArc(p, r * 0.85f, 0.15f, Mathf.Pi - 0.15f, 10, col, 1.4f, antialiased: true);
    }

    internal static Vector2 UvToScreen(Rect2 chartRect, double u, double v) =>
        new(chartRect.Position.X + (float)u * chartRect.Size.X,
            chartRect.Position.Y + (float)v * chartRect.Size.Y);

    internal static Color ToColor(in KneeboardRgba c) => new(c.R, c.G, c.B, c.A);

    internal static Color LerpColor(Color a, Color b, float t) =>
        new(a.R + (b.R - a.R) * t, a.G + (b.G - a.G) * t, a.B + (b.B - a.B) * t, a.A + (b.A - a.A) * t);

    internal static string FormatDegMinute(double deg, char posHem, char negHem)
    {
        char hem = deg >= 0.0 ? posHem : negHem;
        double abs = Math.Abs(deg);
        int d = (int)Math.Floor(abs);
        int m = (int)Math.Round((abs - d) * 60.0);
        if (m >= 60) { d++; m = 0; }
        return m == 0
            ? string.Create(CultureInfo.InvariantCulture, $"{d}°{hem}")
            : string.Create(CultureInfo.InvariantCulture, $"{d}°{m:00}'{hem}");
    }

    internal static bool TryClipSegment(Vector2 a, Vector2 b, Rect2 rect, out Vector2 ca, out Vector2 cb)
    {
        float dx = b.X - a.X, dy = b.Y - a.Y;
        float t0 = 0.0f, t1 = 1.0f;
        if (!ClipTest(-dx, a.X - rect.Position.X, ref t0, ref t1)
            || !ClipTest(dx, rect.End.X - a.X, ref t0, ref t1)
            || !ClipTest(-dy, a.Y - rect.Position.Y, ref t0, ref t1)
            || !ClipTest(dy, rect.End.Y - a.Y, ref t0, ref t1))
        {
            ca = default; cb = default;
            return false;
        }
        ca = new Vector2(a.X + t0 * dx, a.Y + t0 * dy);
        cb = new Vector2(a.X + t1 * dx, a.Y + t1 * dy);
        return true;
    }

    private static bool ClipTest(float p, float q, ref float t0, ref float t1)
    {
        if (MathF.Abs(p) < 1e-6f) return q >= 0.0f;
        float r = q / p;
        if (p < 0.0f) { if (r > t1) return false; if (r > t0) t0 = r; }
        else { if (r < t0) return false; if (r < t1) t1 = r; }
        return true;
    }
}
