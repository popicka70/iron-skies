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
            WeatherMapPolyline[] polys = EuropeanCoastlinesData.Polygons;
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
                for (int k = 0; k < count; k++)
                {
                    (double u, double v) = WeatherMapPreviewModel.ProjectUnclamped(pairs[k * 2], pairs[k * 2 + 1]);
                    var pt = new Vector2((float)(u * sz.X), (float)(v * sz.Y));
                    if (buffer.Count == 0 || buffer[^1].DistanceSquaredTo(pt) > 0.04f)
                    {
                        buffer.Add(pt);
                    }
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
