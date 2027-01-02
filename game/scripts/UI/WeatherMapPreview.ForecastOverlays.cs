using System;
using System.Collections.Generic;
using System.Globalization;
using Godot;
using IronSkies.FlightModel.Atmosphere;

namespace IronSkies.Game.UI;

public sealed partial class WeatherMapPreview
{
    private sealed partial class WeatherMapCanvas
    {
        private static readonly Color LandFillColor = new(0.115f, 0.155f, 0.190f, 1.0f);
        private static readonly Color SeaBaseColor = new(0.050f, 0.095f, 0.165f, 1.0f);
        private static readonly Color ColdFrontColor = new(0.23f, 0.61f, 1.00f, 0.96f);
        private static readonly Color WarmFrontColor = new(1.00f, 0.31f, 0.31f, 0.96f);
        private static readonly Color OccludedFrontColor = new(0.72f, 0.44f, 1.00f, 0.96f);

        private void DrawLandPolygons(Vector2 sz)
        {
            WeatherMapPolyline[] polys = _viewport.IsEurope
                ? EuropeanCoastlinesData.Polygons
                : WeatherMapPreviewModel.GlobalCoastlines;
            var buffer = new List<Vector2>(384);

            for (int i = 0; i < polys.Length; i++)
            {
                double[] pairs = polys[i].LatLonPairs;
                int count = pairs.Length / 2;
                if (count < 3)
                {
                    continue;
                }

                buffer.Clear();
                double minU = double.PositiveInfinity, maxU = double.NegativeInfinity;
                double minV = double.PositiveInfinity, maxV = double.NegativeInfinity;
                double prevUnwrapped = _viewport.CenterLonDeg + WeatherMapPreviewModel.WrapLonDeg(pairs[1] - _viewport.CenterLonDeg);
                for (int k = 0; k < count; k++)
                {
                    double rawLon = pairs[k * 2 + 1];
                    double unwrappedLon = k == 0
                        ? prevUnwrapped
                        : prevUnwrapped + WeatherMapPreviewModel.WrapLonDeg(rawLon - prevUnwrapped);
                    prevUnwrapped = unwrappedLon;
                    (double u, double v) = WeatherMapPreviewModel.ProjectUnwrappedLon(in _viewport, pairs[k * 2], unwrappedLon);
                    if (u < minU) minU = u;
                    if (u > maxU) maxU = u;
                    if (v < minV) minV = v;
                    if (v > maxV) maxV = v;
                    var pt = new Vector2((float)(u * sz.X), (float)(v * sz.Y));
                    if (buffer.Count == 0 || buffer[^1].DistanceSquaredTo(pt) > 0.04f)
                    {
                        buffer.Add(pt);
                    }
                }

                if (maxU < -0.25 || minU > 1.25 || maxV < -0.25 || minV > 1.25)
                {
                    continue;
                }

                if (buffer.Count >= 3 && buffer[0].DistanceSquaredTo(buffer[^1]) <= 0.04f)
                {
                    buffer.RemoveAt(buffer.Count - 1);
                }

                if (buffer.Count < 3)
                {
                    continue;
                }

                Vector2[] pts = buffer.ToArray();
                int[] tris = Geometry2D.TriangulatePolygon(pts);
                if (tris.Length >= 3)
                {
                    DrawColoredPolygon(pts, LandFillColor);
                }
            }
        }

        private void DrawViewportCoastlines(Vector2 sz)
        {
            var casingColor = new Color(0.03f, 0.06f, 0.10f, 0.82f);
            var lineColor = new Color(0.84f, 0.90f, 0.95f, 0.84f);
            bool isEurope = _viewport.IsEurope;
            WeatherMapPolyline[] lines = isEurope
                ? EuropeanCoastlinesData.Polygons
                : WeatherMapPreviewModel.GlobalCoastlines;
            var run = new List<Vector2>(128);

            for (int i = 0; i < lines.Length; i++)
            {
                double[] pairs = lines[i].LatLonPairs;
                int count = pairs.Length / 2;
                if (count < 2)
                {
                    continue;
                }

                run.Clear();
                double prevUnwrapped = _viewport.CenterLonDeg + WeatherMapPreviewModel.WrapLonDeg(pairs[1] - _viewport.CenterLonDeg);
                for (int k = 0; k < count; k++)
                {
                    int next = (k + 1) % count;
                    double lat0 = pairs[k * 2];
                    double lon0 = pairs[k * 2 + 1];
                    double lat1 = pairs[next * 2];
                    double lon1 = pairs[next * 2 + 1];
                    if (isEurope && EuropeanCoastlinesData.IsClipBoundarySegment(lat0, lon0, lat1, lon1))
                    {
                        FlushCoastRun(run, casingColor, lineColor);
                        prevUnwrapped = _viewport.CenterLonDeg + WeatherMapPreviewModel.WrapLonDeg(lon1 - _viewport.CenterLonDeg);
                        continue;
                    }

                    double uLon0 = k == 0 ? prevUnwrapped : prevUnwrapped;
                    double dLon = WeatherMapPreviewModel.WrapLonDeg(lon1 - uLon0);
                    double uLon1 = uLon0 + dLon;
                    prevUnwrapped = uLon1;

                    if (Math.Abs(dLon) > 120.0)
                    {
                        FlushCoastRun(run, casingColor, lineColor);
                        continue;
                    }

                    (double u0, double v0) = WeatherMapPreviewModel.ProjectUnwrappedLon(in _viewport, lat0, uLon0);
                    (double u1, double v1) = WeatherMapPreviewModel.ProjectUnwrappedLon(in _viewport, lat1, uLon1);
                    if ((u0 < -0.2 && u1 < -0.2) || (u0 > 1.2 && u1 > 1.2)
                        || (v0 < -0.2 && v1 < -0.2) || (v0 > 1.2 && v1 > 1.2))
                    {
                        FlushCoastRun(run, casingColor, lineColor);
                        continue;
                    }

                    var p0 = new Vector2((float)(u0 * sz.X), (float)(v0 * sz.Y));
                    var p1 = new Vector2((float)(u1 * sz.X), (float)(v1 * sz.Y));
                    if (run.Count == 0)
                    {
                        run.Add(p0);
                    }

                    run.Add(p1);
                }

                FlushCoastRun(run, casingColor, lineColor);
            }
        }

        private void DrawViewportGraticule(Vector2 sz)
        {
            var gridColor = new Color(0.22f, 0.34f, 0.46f, 0.28f);
            var labelColor = new Color(0.45f, 0.58f, 0.68f, 0.65f);
            Font? font = ThemeDB.FallbackFont;

            double latStart = Math.Ceiling(_viewport.MinLatDeg / 5.0) * 5.0;
            for (double lat = latStart; lat <= _viewport.MaxLatDeg; lat += 5.0)
            {
                (_, double v) = WeatherMapPreviewModel.Project(in _viewport, lat, _viewport.CenterLonDeg);
                float y = (float)(v * sz.Y);
                DrawLine(new Vector2(0.0f, y), new Vector2(sz.X, y), gridColor, 1.0f);
                if (font is not null && ((int)Math.Round(lat) % 10 == 0))
                {
                    int rounded = (int)Math.Round(lat);
                    string lbl = rounded == 0 ? "0°" : rounded > 0 ? $"{rounded}°N" : $"{-rounded}°S";
                    DrawString(font, new Vector2(4.0f, y - 2.0f), lbl, HorizontalAlignment.Left, -1, 9, labelColor);
                }
            }

            double minUnwrapped = _viewport.CenterLonDeg - _viewport.HalfLonSpanDeg;
            double maxUnwrapped = _viewport.CenterLonDeg + _viewport.HalfLonSpanDeg;
            double lonStart = Math.Ceiling(minUnwrapped / 10.0) * 10.0;
            for (double uLon = lonStart; uLon <= maxUnwrapped; uLon += 10.0)
            {
                double u = 0.5 + (uLon - _viewport.CenterLonDeg) / _viewport.LonSpanDeg;
                float x = (float)(u * sz.X);
                DrawLine(new Vector2(x, 0.0f), new Vector2(x, sz.Y), gridColor, 1.0f);
                if (font is not null && u > 0.06 && u < 0.94)
                {
                    int wrapped = (int)Math.Round(WeatherMapPreviewModel.WrapLonDeg(uLon));
                    string lbl = wrapped == 0 ? "0°"
                        : Math.Abs(wrapped) == 180 ? "180°"
                        : wrapped > 0 ? $"{wrapped}°E" : $"{-wrapped}°W";
                    DrawString(font, new Vector2(x + 2.0f, sz.Y - 4.0f), lbl, HorizontalAlignment.Left, -1, 9, labelColor);
                }
            }
        }

        private void DrawViewportHubs(Vector2 sz)
        {
            Font? font = ThemeDB.FallbackFont;
            if (font is null)
            {
                return;
            }

            WeatherMapHub[] hubs = _viewport.IsEurope
                ? WeatherMapPreviewModel.EuropeanHubs
                : WeatherMapPreviewModel.GlobalHubs;
            var placed = new List<Vector2>(24);
            for (int i = 0; i < hubs.Length; i++)
            {
                WeatherMapHub h = hubs[i];
                if (!h.IsPrimary || !_viewport.Contains(h.LatDeg, h.LonDeg))
                {
                    continue;
                }

                (double u, double v) = WeatherMapPreviewModel.Project(in _viewport, h.LatDeg, h.LonDeg);
                if (u < 0.04 || u > 0.94 || v < 0.06 || v > 0.94)
                {
                    continue;
                }

                Vector2 pos = new((float)(u * sz.X), (float)(v * sz.Y));
                bool overlaps = false;
                for (int j = 0; j < placed.Count; j++)
                {
                    if (Math.Abs(pos.X - placed[j].X) < 42.0f && Math.Abs(pos.Y - placed[j].Y) < 14.0f)
                    {
                        overlaps = true;
                        break;
                    }
                }

                if (overlaps)
                {
                    continue;
                }

                placed.Add(pos);
                DrawCircle(pos, 2.6f, new Color(0.02f, 0.04f, 0.08f, 0.85f));
                DrawCircle(pos, 1.7f, new Color(0.88f, 0.94f, 0.98f, 0.90f));
                if (_layer != WeatherMapLayer.Temperature)
                {
                    DrawOutlinedText(font, pos + new Vector2(4.0f, 3.0f), h.Name, 9, new Color(0.86f, 0.92f, 0.96f, 0.88f));
                }
            }
        }

        private void DrawViewportTempHubs(Vector2 sz, Font font)
        {
            WeatherMapHub[] hubs = _viewport.IsEurope
                ? WeatherMapPreviewModel.EuropeanHubs
                : WeatherMapPreviewModel.GlobalHubs;
            var placed = new List<Vector2>(24);
            for (int i = 0; i < hubs.Length; i++)
            {
                WeatherMapHub h = hubs[i];
                if (!h.IsPrimary || !_viewport.Contains(h.LatDeg, h.LonDeg))
                {
                    continue;
                }

                (double u, double v) = WeatherMapPreviewModel.Project(in _viewport, h.LatDeg, h.LonDeg);
                if (u < 0.04 || u > 0.94 || v < 0.06 || v > 0.94)
                {
                    continue;
                }

                Vector2 p = new((float)(u * sz.X), (float)(v * sz.Y));
                bool overlaps = false;
                for (int j = 0; j < placed.Count; j++)
                {
                    if (Math.Abs(p.X - placed[j].X) < 34.0f && Math.Abs(p.Y - placed[j].Y) < 14.0f)
                    {
                        overlaps = true;
                        break;
                    }
                }

                if (overlaps)
                {
                    continue;
                }

                placed.Add(p);
                WeatherPreviewCell hc = WeatherMapPreviewModel.InspectAt(_preset!, h.LatDeg, h.LonDeg, _simTimeSec);
                string txt = string.Format(CultureInfo.InvariantCulture, "{0:F0}°", hc.TemperatureC);
                DrawOutlinedText(font, p + new Vector2(5.0f, -4.0f), txt, 10, new Color(1.0f, 0.98f, 0.86f));
            }
        }

        private void DrawIsobars(Vector2 sz, WeatherMapPreviewData preview, float alphaScale)
        {
            WeatherIsobarSegment[] segs = preview.IsobarSegments;
            if (segs.Length == 0 || alphaScale <= 0.01f)
            {
                return;
            }

            Color minorBack = new(0.02f, 0.05f, 0.09f, 0.34f * alphaScale);
            Color minorLine = new(0.86f, 0.93f, 0.99f, 0.44f * alphaScale);
            Color majorBack = new(0.02f, 0.05f, 0.09f, 0.52f * alphaScale);
            Color majorLine = new(0.95f, 0.98f, 1.00f, 0.72f * alphaScale);

            for (int i = 0; i < segs.Length; i++)
            {
                WeatherIsobarSegment s = segs[i];
                var a = new Vector2((float)(s.U0 * sz.X), (float)(s.V0 * sz.Y));
                var b = new Vector2((float)(s.U1 * sz.X), (float)(s.V1 * sz.Y));
                bool isMajor = IsMajorIsobar(s.PressureHpa);
                if (isMajor)
                {
                    DrawLine(a, b, majorBack, 2.3f, antialiased: true);
                    DrawLine(a, b, majorLine, 1.35f, antialiased: true);
                }
                else
                {
                    DrawLine(a, b, minorBack, 1.7f, antialiased: true);
                    DrawLine(a, b, minorLine, 0.95f, antialiased: true);
                }
            }

            Font? font = ThemeDB.FallbackFont;
            if (font is null || alphaScale < 0.40f)
            {
                return;
            }

            WeatherIsobarLabel[] labels = preview.IsobarLabels;
            Color labelCol = new(0.90f, 0.96f, 1.00f, 0.86f * alphaScale);
            Color pillCol = new(0.04f, 0.08f, 0.14f, 0.68f * alphaScale);
            for (int i = 0; i < labels.Length; i++)
            {
                WeatherIsobarLabel lbl = labels[i];
                var pos = new Vector2((float)(lbl.U * sz.X), (float)(lbl.V * sz.Y));
                string txt = string.Format(CultureInfo.InvariantCulture, "{0:F0}", lbl.PressureHpa);
                DrawRect(new Rect2(pos.X - 14.0f, pos.Y - 6.5f, 28.0f, 12.0f), pillCol, filled: true);
                DrawString(font, pos + new Vector2(-14.0f, 3.0f), txt, HorizontalAlignment.Center, 28.0f, 9, labelCol);
            }
        }

        private static bool IsMajorIsobar(double pressureHpa)
        {
            double rounded = Math.Round(pressureHpa);
            return rounded == 976.0 || rounded == 988.0 || rounded == 1000.0 || rounded == 1012.0 || rounded == 1024.0 || rounded == 1036.0;
        }

        private void DrawSynopticFronts(Vector2 sz, WeatherMapPreviewData preview, float alphaScale)
        {
            SynopticFrontCurve[] curves = preview.FrontCurves;
            if (curves.Length == 0 || alphaScale <= 0.01f)
            {
                return;
            }

            Color casing = new(0.03f, 0.05f, 0.09f, 0.78f * alphaScale);
            for (int i = 0; i < curves.Length; i++)
            {
                SynopticFrontCurve curve = curves[i];
                int count = curve.UvPairs.Length / 2;
                if (count < 2)
                {
                    continue;
                }

                var pts = new Vector2[count];
                for (int k = 0; k < count; k++)
                {
                    pts[k] = new Vector2(
                        (float)(curve.UvPairs[k * 2] * sz.X),
                        (float)(curve.UvPairs[k * 2 + 1] * sz.Y));
                }

                Color stroke = curve.Kind switch
                {
                    SynopticFrontKind.Cold => ColdFrontColor with { A = ColdFrontColor.A * alphaScale },
                    SynopticFrontKind.Warm => WarmFrontColor with { A = WarmFrontColor.A * alphaScale },
                    _ => OccludedFrontColor with { A = OccludedFrontColor.A * alphaScale },
                };

                DrawPolyline(pts, casing, 3.8f, antialiased: true);
                DrawPolyline(pts, stroke, 2.0f, antialiased: true);

                // Place WMO triangles (cold) / semicircles (warm) / alternating (occluded)
                // facing the left-hand normal (+T.Y, -T.X), i.e. warm sector / cold air ahead of front.
                const float spacingPx = 22.0f;
                float accum = 11.0f;
                int symbolIndex = 0;
                for (int k = 0; k < count - 1; k++)
                {
                    Vector2 a = pts[k];
                    Vector2 b = pts[k + 1];
                    Vector2 delta = b - a;
                    float segLen = delta.Length();
                    if (segLen < 1.0f)
                    {
                        continue;
                    }

                    Vector2 tan = delta / segLen;
                    Vector2 nrm = new(tan.Y, -tan.X);
                    float d = accum;
                    while (d <= segLen - 4.0f)
                    {
                        Vector2 p = a + tan * d;
                        if (p.X > 4.0f && p.X < sz.X - 4.0f && p.Y > 4.0f && p.Y < sz.Y - 4.0f)
                        {
                            bool drawTri = curve.Kind == SynopticFrontKind.Cold
                                || (curve.Kind == SynopticFrontKind.Occluded && (symbolIndex & 1) == 0);
                            if (drawTri)
                            {
                                DrawFrontTriangle(p, tan, nrm, stroke, casing);
                            }
                            else
                            {
                                DrawFrontSemicircle(p, tan, nrm, stroke, casing);
                            }
                        }

                        symbolIndex++;
                        d += spacingPx;
                    }

                    accum = d - segLen;
                }
            }
        }

        private void DrawFrontTriangle(Vector2 center, Vector2 tan, Vector2 nrm, Color fill, Color casing)
        {
            Vector2[] tri =
            {
                center - tan * 3.6f,
                center + tan * 3.6f,
                center + nrm * 6.4f,
            };
            DrawColoredPolygon(tri, casing);
            Vector2[] inner =
            {
                center - tan * 2.9f + nrm * 0.2f,
                center + tan * 2.9f + nrm * 0.2f,
                center + nrm * 5.6f,
            };
            DrawColoredPolygon(inner, fill);
        }

        private void DrawFrontSemicircle(Vector2 center, Vector2 tan, Vector2 nrm, Color fill, Color casing)
        {
            const int arcSegs = 6;
            const float radius = 4.2f;
            var outer = new Vector2[arcSegs + 1];
            var inner = new Vector2[arcSegs + 1];
            for (int s = 0; s <= arcSegs; s++)
            {
                float ang = MathF.PI * s / arcSegs;
                Vector2 dir = tan * MathF.Cos(ang) + nrm * MathF.Sin(ang);
                outer[s] = center + dir * (radius + 0.9f);
                inner[s] = center + dir * radius;
            }

            DrawColoredPolygon(outer, casing);
            DrawColoredPolygon(inner, fill);
        }

        private void DrawWindStreamlines(Vector2 sz, WeatherMapPreviewData preview, float alphaScale)
        {
            WeatherWindStreamline[] lines = preview.WindStreamlines;
            if (lines.Length == 0 || alphaScale <= 0.01f)
            {
                return;
            }

            for (int i = 0; i < lines.Length; i++)
            {
                WeatherWindStreamline line = lines[i];
                int count = line.UvPairs.Length / 2;
                if (count < 2)
                {
                    continue;
                }

                var pts = new Vector2[count];
                for (int k = 0; k < count; k++)
                {
                    pts[k] = new Vector2(
                        (float)(line.UvPairs[k * 2] * sz.X),
                        (float)(line.UvPairs[k * 2 + 1] * sz.Y));
                }

                float spdT = (float)Math.Clamp((line.MeanSpeedKnots - 4.0) / 36.0, 0.0, 1.0);
                Color col = new(
                    Mathf.Lerp(0.58f, 1.00f, spdT),
                    Mathf.Lerp(0.84f, 0.98f, spdT),
                    Mathf.Lerp(1.00f, 0.90f, spdT),
                    Mathf.Lerp(0.26f, 0.62f, spdT) * alphaScale);

                DrawPolyline(pts, col, 1.25f, antialiased: true);

                // Small arrowhead at the leading end to show circulation sense immediately.
                Vector2 tip = pts[count - 1];
                Vector2 prev = pts[count - 2];
                Vector2 d = tip - prev;
                if (d.LengthSquared() > 1.0f)
                {
                    Vector2 dir = d.Normalized();
                    Vector2 perp = new(-dir.Y, dir.X);
                    DrawLine(tip, tip - dir * 4.5f + perp * 2.5f, col, 1.2f, antialiased: true);
                    DrawLine(tip, tip - dir * 4.5f - perp * 2.5f, col, 1.2f, antialiased: true);
                }
            }
        }

        private void DrawWindBarb(Vector2 center, double fromDeg, double speedKnots)
        {
            Color barbColor = speedKnots >= 35.0
                ? new Color(1.0f, 0.90f, 0.96f, 0.98f)
                : new Color(0.95f, 0.98f, 1.0f, 0.92f);
            Color casing = new(0.02f, 0.05f, 0.09f, 0.78f);

            if (speedKnots < 2.5)
            {
                DrawArc(center, 3.0f, 0.0f, Mathf.Tau, 12, casing, 2.2f);
                DrawArc(center, 3.0f, 0.0f, Mathf.Tau, 12, barbColor, 1.2f);
                return;
            }

            // Meteorological WMO barb: staff points INTO the wind (toward fromDeg);
            // feathers extend on the left (low-pressure side in Northern Hemisphere).
            double fromRad = fromDeg * Math.PI / 180.0;
            Vector2 staffDir = new((float)Math.Sin(fromRad), -(float)Math.Cos(fromRad));
            Vector2 featherDir = new(-staffDir.Y, staffDir.X);
            // Slightly angled outward toward the tail end (+staffDir).
            Vector2 tickDir = (featherDir * 0.92f + staffDir * 0.39f).Normalized();

            const float staffLen = 17.0f;
            Vector2 tail = center + staffDir * staffLen;
            DrawLine(center, tail, casing, 2.8f, antialiased: true);
            DrawLine(center, tail, barbColor, 1.4f, antialiased: true);
            DrawCircle(center, 1.7f, barbColor);

            int rounded = (int)Math.Round(speedKnots / 5.0) * 5;
            float cursor = staffLen;
            int pennants = rounded / 50;
            rounded %= 50;
            int fulls = rounded / 10;
            rounded %= 10;
            int halves = rounded >= 5 ? 1 : 0;

            for (int p = 0; p < pennants; p++)
            {
                Vector2 b0 = center + staffDir * cursor;
                Vector2 b1 = center + staffDir * Math.Max(4.0f, cursor - 4.8f);
                Vector2 apex = b0 + featherDir * 7.8f;
                Vector2[] tri = { b0, b1, apex };
                DrawColoredPolygon(tri, barbColor);
                cursor -= 5.8f;
            }

            for (int f = 0; f < fulls; f++)
            {
                Vector2 b = center + staffDir * cursor;
                Vector2 tip = b + tickDir * 7.6f;
                DrawLine(b, tip, casing, 2.4f, antialiased: true);
                DrawLine(b, tip, barbColor, 1.35f, antialiased: true);
                cursor -= 3.6f;
            }

            if (halves > 0)
            {
                float hCursor = (pennants == 0 && fulls == 0) ? Math.Max(4.0f, cursor - 3.0f) : cursor;
                Vector2 b = center + staffDir * hCursor;
                Vector2 tip = b + tickDir * 4.2f;
                DrawLine(b, tip, casing, 2.4f, antialiased: true);
                DrawLine(b, tip, barbColor, 1.35f, antialiased: true);
            }
        }
    }
}
