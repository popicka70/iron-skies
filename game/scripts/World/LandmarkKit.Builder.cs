using System;
using System.Collections.Generic;
using Godot;
using IronSkies.FlightModel.World;

namespace IronSkies.Game.World;

public static partial class LandmarkKit
{
    // ----------------------------------------------------------------- helpers

    private static Vector3 P(Vector2 point, float y) => new(point.X, y, -point.Y);

    private static Vector2 Normalize(Vector2 value)
    {
        float lengthSquared = value.X * value.X + value.Y * value.Y;
        return lengthSquared < 1e-10f
            ? Vector2.Zero
            : new Vector2(value.X / Mathf.Sqrt(lengthSquared), value.Y / Mathf.Sqrt(lengthSquared));
    }

    private static float Cross(Vector2 a, Vector2 b) => a.X * b.Y - a.Y * b.X;

    private static float Dot(Vector2 a, Vector2 b) => a.X * b.X + a.Y * b.Y;

    private static Vector2 Tangent(Vector2 outward) => new(-outward.Y, outward.X);

    /// <summary>
    /// True when the tower at <paramref name="side"/> of the west front should be
    /// built. A tower centre is <c>westEnd + lateral * (across * side)</c>, so the
    /// world-north component of <c>lateral * side</c> says which corner is south.
    /// "both" (or an east-west façade where the choice is meaningless) keeps both.
    /// </summary>
    private static bool TowerOnSide(string want, Vector2 lateral, int side)
    {
        if (string.IsNullOrEmpty(want) || want == "both" || Mathf.Abs(lateral.Y) < 1e-4f)
        {
            return true;
        }

        int southSide = lateral.Y < 0.0f ? 1 : -1;
        return want == "south" ? side == southSide : side != southSide;
    }

    private static Vector2[] BoxRing(Vector2 centre, Vector2 u, Vector2 v, float halfU,
        float halfV) => new[]
    {
        centre - u * halfU - v * halfV,
        centre + u * halfU - v * halfV,
        centre + u * halfU + v * halfV,
        centre - u * halfU + v * halfV,
    };

    private static Vector2[] Circle(Vector2 centre, float radius, int sides)
    {
        sides = Math.Max(sides, 4);
        var ring = new Vector2[sides];
        for (int i = 0; i < sides; i++)
        {
            float angle = Mathf.Tau * i / sides;
            ring[i] = centre + new Vector2(Mathf.Cos(angle), Mathf.Sin(angle)) * radius;
        }

        return ring;
    }

    /// <summary>
    /// Ground range over a footprint, sampled at every vertex and at most every
    /// 10 m along each edge so a long façade never misses a ridge under it.
    /// </summary>
    private static (float Min, float Max) FootprintGround(IReadOnlyList<Vector2> ring,
        GroundHeight ground)
    {
        float min = float.MaxValue, max = float.MinValue;
        for (int i = 0; i < ring.Count; i++)
        {
            Vector2 a = ring[i], c = ring[(i + 1) % ring.Count];
            float length = a.DistanceTo(c);
            int steps = Math.Max(1, (int)Mathf.Ceil(length / 10.0f));
            for (int k = 0; k < steps; k++)
            {
                Vector2 point = a.Lerp(c, k / (float)steps);
                float elevation = ground(point.X, point.Y);
                min = Math.Min(min, elevation);
                max = Math.Max(max, elevation);
            }
        }

        return (min, max);
    }

    /// <summary>Ground range under a single element (drum, keep, pavilion).</summary>
    private static (float Min, float Max) SampleGround(IReadOnlyList<Vector2> points,
        Vector2 centre, GroundHeight ground)
    {
        float min = ground(centre.X, centre.Y), max = min;
        for (int i = 0; i < points.Count; i++)
        {
            float elevation = ground(points[i].X, points[i].Y);
            min = Math.Min(min, elevation);
            max = Math.Max(max, elevation);
        }

        return (min, max);
    }

    private static Vector2 Average(IReadOnlyList<Vector2> ring)
    {
        Vector2 sum = Vector2.Zero;
        for (int i = 0; i < ring.Count; i++)
        {
            sum += ring[i];
        }

        return sum / Math.Max(ring.Count, 1);
    }

    private static Vector2 PolygonCentroid(IReadOnlyList<Vector2> ring)
    {
        double area = 0.0, cx = 0.0, cy = 0.0;
        for (int i = 0; i < ring.Count; i++)
        {
            Vector2 a = ring[i], b = ring[(i + 1) % ring.Count];
            double cross = (double)a.X * b.Y - (double)b.X * a.Y;
            area += cross;
            cx += (a.X + b.X) * cross;
            cy += (a.Y + b.Y) * cross;
        }

        if (Math.Abs(area) < 1e-6)
        {
            return Average(ring);
        }

        double scale = 1.0 / (3.0 * area);
        return new Vector2((float)(cx * scale), (float)(cy * scale));
    }

    private readonly struct Obb
    {
        public readonly Vector2 Centre;
        public readonly Vector2 U;       // long axis, east/north
        public readonly Vector2 V;       // short axis
        public readonly float Length;
        public readonly float Width;

        public Obb(Vector2 centre, Vector2 u, Vector2 v, float length, float width)
        {
            Centre = centre;
            U = u;
            V = v;
            Length = length;
            Width = width;
        }
    }

    /// <summary>Minimum-area rectangle over all footprint edge directions.</summary>
    private static Obb FitObb(IReadOnlyList<Vector2> ring)
    {
        Vector2 bestCentre = Average(ring);
        Vector2 bestU = Vector2.Right, bestV = Vector2.Up;
        float bestLength = 0.0f, bestWidth = 0.0f, bestArea = float.MaxValue;
        for (int i = 0; i < ring.Count; i++)
        {
            Vector2 edge = ring[(i + 1) % ring.Count] - ring[i];
            Vector2 u = Normalize(edge);
            if (u == Vector2.Zero)
            {
                continue;
            }

            Vector2 v = new(-u.Y, u.X);
            float minU = float.MaxValue, maxU = float.MinValue;
            float minV = float.MaxValue, maxV = float.MinValue;
            for (int k = 0; k < ring.Count; k++)
            {
                float du = Dot(ring[k], u), dv = Dot(ring[k], v);
                minU = Math.Min(minU, du);
                maxU = Math.Max(maxU, du);
                minV = Math.Min(minV, dv);
                maxV = Math.Max(maxV, dv);
            }

            float length = maxU - minU, width = maxV - minV;
            float area = length * width;
            if (area >= bestArea)
            {
                continue;
            }

            bestArea = area;
            bestU = u;
            bestV = v;
            bestLength = length;
            bestWidth = width;
            bestCentre = u * ((minU + maxU) * 0.5f) + v * ((minV + maxV) * 0.5f);
        }

        if (bestWidth > bestLength)
        {
            (bestU, bestV) = (bestV, bestU);
            (bestLength, bestWidth) = (bestWidth, bestLength);
        }

        return new Obb(bestCentre, bestU, bestV, bestLength, bestWidth);
    }

    /// <summary>
    /// Vertex accumulator with the baked-mesh facade layout. Triangles are also
    /// counted per recipe part (nave, towers, …) so the build log shows what a
    /// landmark is actually made of.
    /// </summary>
    private sealed class Builder
    {
        private readonly NetMesh _mesh;
        private readonly Dictionary<string, int> _parts;
        private readonly bool _gutted;
        private readonly byte _breach;
        private readonly float _scorch;
        private readonly Vector2 _breachDir;
        private string _part = "misc";
        public bool IsGutted => _gutted;
        private int _partTriangles;

        /// <summary>Flushes the open part's counter, then returns the mesh.</summary>
        public NetMesh Mesh
        {
            get
            {
                FlushPart();
                return _mesh;
            }
        }

        public Builder(int capacity, Dictionary<string, int> parts)
            : this(capacity, parts, t_gutted, t_breachVariant, t_gutted ? 0.84f : 0.0f)
        {
        }

        public Builder(int capacity, Dictionary<string, int> parts, bool gutted, byte breachVariant, float defaultScorch)
        {
            _mesh = new NetMesh(capacity);
            _parts = parts;
            _gutted = gutted;
            _breach = breachVariant;
            _scorch = defaultScorch;
            _breachDir = (breachVariant & 3) switch
            {
                0 => new Vector2(0.0f, 1.0f),
                1 => new Vector2(1.0f, 0.0f),
                2 => new Vector2(0.0f, -1.0f),
                _ => new Vector2(-1.0f, 0.0f),
            };
        }

        public void Begin(string part)
        {
            FlushPart();
            _part = part;
        }

        private void FlushPart()
        {
            if (_partTriangles == 0)
            {
                return;
            }

            _parts.TryGetValue(_part, out int count);
            _parts[_part] = count + _partTriangles;
            _partTriangles = 0;
        }

        public static Vector3 P(Vector2 point, float y) => new(point.X, y, -point.Y);

        public void Tri(Vector3 a, Vector3 b, Vector3 c, Vector2 ua, Vector2 ub, Vector2 uc,
            float bodyTop, Color colour)
        {
            Add(a, ua, bodyTop, colour);
            Add(b, ub, bodyTop, colour);
            Add(c, uc, bodyTop, colour);
            _partTriangles++;
        }

        public void Quad(Vector3 a, Vector3 b, Vector3 c, Vector3 d,
            Vector2 ua, Vector2 ub, Vector2 uc, Vector2 ud, float bodyTop, Color colour)
        {
            Tri(a, b, c, ua, ub, uc, bodyTop, colour);
            Tri(a, c, d, ua, uc, ud, bodyTop, colour);
        }

        private void Add(Vector3 position, Vector2 uv, float bodyTop, Color colour)
        {
            _mesh.Vertices.Add(position);
            _mesh.Uv.Add(uv);
            _mesh.Uv2.Add(new Vector2(bodyTop, _scorch));
            _mesh.Colors.Add(colour);
        }

        private float GuttedTop(Vector2 midpoint, float y0, float y1)
        {
            if (!_gutted)
            {
                return y1;
            }

            float h = y1 - y0;
            if (h <= 2.5f)
            {
                return y1;
            }

            float len = midpoint.Length();
            bool breachedSide = len > 0.5f && Dot(midpoint / len, _breachDir) > 0.25f;
            float frac = breachedSide ? 0.48f : 0.83f;
            return y0 + h * frac;
        }

        /// <summary>Vertical wall quad from a to b with facade UVs.</summary>
        public void Wall(Vector2 a, Vector2 b, float y0, float y1, float along,
            float bodyTop, Color colour)
        {
            if (_gutted && (_part == "mast" || _part == "roof"))
            {
                return;
            }

            if (_gutted)
            {
                float gy1 = GuttedTop((a + b) * 0.5f, y0, y1);
                bodyTop = Math.Max(gy1 + 0.5f, bodyTop - (y1 - gy1));
                y1 = gy1;
            }

            float length = a.DistanceTo(b);
            Quad(P(a, y0), P(b, y0), P(b, y1), P(a, y1),
                new Vector2(along, y0), new Vector2(along + length, y0),
                new Vector2(along + length, y1), new Vector2(along, y1), bodyTop, colour);
        }

        /// <summary>Extrudes a convex ring from y0 to y1, optionally capping the top.</summary>
        public void Body(IReadOnlyList<Vector2> ring, float y0, float y1, float bodyTop,
            Color colour, bool cap)
        {
            float along = 0.0f;
            for (int i = 0; i < ring.Count; i++)
            {
                Vector2 a = ring[i], b = ring[(i + 1) % ring.Count];
                Wall(a, b, y0, y1, along, bodyTop, colour);
                along += a.DistanceTo(b);
            }

            if (cap)
            {
                Cap(ring, y1, bodyTop, colour);
            }
        }

        public void Cap(IReadOnlyList<Vector2> ring, float y, float bodyTop, Color colour)
        {
            if (_gutted && _part != "platforms")
            {
                return;
            }

            Vector2 centre = Average(ring);
            float along = 0.0f;
            for (int i = 0; i < ring.Count; i++)
            {
                Vector2 a = ring[i], b = ring[(i + 1) % ring.Count];
                float length = a.DistanceTo(b);
                Tri(P(centre, y), P(a, y), P(b, y),
                    new Vector2(along, y), new Vector2(along, y), new Vector2(along + length, y),
                    bodyTop, colour);
                along += length;
            }
        }

        /// <summary>
        /// Lofts between two same-sized rings (a tapered or curved surface such as
        /// the crossing dome) with facade UVs: metres along the ring, metres above
        /// the base.
        /// </summary>
        public void Loft(IReadOnlyList<Vector2> lower, float y0,
            IReadOnlyList<Vector2> upper, float y1, float bodyTop, Color colour)
        {
            int count = Math.Min(lower.Count, upper.Count);
            float along = 0.0f;
            for (int i = 0; i < count; i++)
            {
                int next = (i + 1) % count;
                Vector2 a = lower[i], b = lower[next];
                Vector2 c = upper[next], d = upper[i];
                float length = a.DistanceTo(b);
                Quad(P(a, y0), P(b, y0), P(c, y1), P(d, y1),
                    new Vector2(along, y0), new Vector2(along + length, y0),
                    new Vector2(along + length, y1), new Vector2(along, y1),
                    bodyTop, colour);
                along += length;
            }
        }

        /// <summary>
        /// Square tapered column between two centres (the tower legs and shaft):
        /// 4 side quads, no caps, so the next stage continues exactly.
        /// </summary>
        public void TaperedBox(Vector2 centre0, Vector2 u, Vector2 v, float half0,
            float y0, Vector2 centre1, float half1, float y1, Color colour)
        {
            Vector2[] lower = BoxRing(centre0, u, v, half0, half0);
            Vector2[] upper = BoxRing(centre1, u, v, half1, half1);
            Loft(lower, y0, upper, y1, Math.Max(y0, y1) + 0.5f, colour);
        }

        /// <summary>
        /// One thin curved prism following a decorative arch in a vertical face:
        /// the arch curve rises from <paramref name="ySpring"/> at ±halfSpan to
        /// <paramref name="yApex"/> at the centre. Built as front/back ribbons,
        /// top/bottom bands and two end caps, <paramref name="depth"/> deep.
        /// </summary>
        public void ArchBand(Vector2 centre, Vector2 across, Vector2 normal,
            float halfSpan, float depth, float ySpring, float yApex,
            float thickness, int segments, Color colour)
        {
            segments = Math.Max(segments, 2);
            float halfDepth = depth * 0.5f;
            float span = halfSpan * 2.0f;
            float bodyTop = yApex + thickness + 0.5f;
            Vector2 previous = centre - across * halfSpan;
            float previousY = ySpring;
            Vector2 first = previous;
            for (int i = 1; i <= segments; i++)
            {
                float t = i / (float)segments;
                Vector2 point = centre + across * (-halfSpan + span * t);
                float y = ySpring + (yApex - ySpring) * Mathf.Sin(Mathf.Pi * t);
                Vector2 n = normal * halfDepth;
                Vector3 f0 = P(previous + n, previousY), f1 = P(point + n, y);
                Vector3 b0 = P(previous - n, previousY), b1 = P(point - n, y);
                Vector2 lowerA = new(0.0f, previousY), lowerB = new(span * t, y);
                Quad(f0, f1, P(point + n, y + thickness), P(previous + n, previousY + thickness),
                    lowerA, lowerB, new Vector2(lowerB.X, y + thickness),
                    new Vector2(lowerA.X, previousY + thickness), bodyTop, colour);
                Quad(b1, b0, P(previous - n, previousY + thickness), P(point - n, y + thickness),
                    lowerB, lowerA, new Vector2(lowerA.X, previousY + thickness),
                    new Vector2(lowerB.X, y + thickness), bodyTop, colour);
                Quad(P(previous + n, previousY + thickness),
                    P(point + n, y + thickness), b1, P(previous - n, previousY + thickness),
                    lowerA, lowerB, lowerB, lowerA, bodyTop, colour);
                Quad(b0, P(point - n, y), f1, f0,
                    lowerA, lowerB, lowerB, lowerA, bodyTop, colour);
                previous = point;
                previousY = y;
            }

            // Close the two ends where the band meets the legs.
            Vector2 start = first, end = centre + across * halfSpan;
            Vector2 dn = normal * halfDepth;
            Quad(P(start + dn, ySpring), P(start - dn, ySpring),
                P(start - dn, ySpring + thickness), P(start + dn, ySpring + thickness),
                new Vector2(0.0f, ySpring), new Vector2(depth, ySpring),
                new Vector2(depth, ySpring + thickness),
                new Vector2(0.0f, ySpring + thickness), bodyTop, colour);
            float endY = ySpring + (yApex - ySpring) * Mathf.Sin(Mathf.Pi);
            Quad(P(end - dn, endY), P(end + dn, endY),
                P(end + dn, endY + thickness), P(end - dn, endY + thickness),
                new Vector2(0.0f, endY), new Vector2(depth, endY),
                new Vector2(depth, endY + thickness),
                new Vector2(0.0f, endY + thickness), bodyTop, colour);
        }

        /// <summary>Gable or hip roof over an oriented rectangle.</summary>
        public void HippedRoof(Vector2 centre, Vector2 u, Vector2 v, float halfU, float halfV,
            float eave, float rise, Color colour, bool hip)
        {
            if (_gutted)
            {
                return;
            }

            rise = Math.Max(rise, 0.2f);
            Vector2 a2 = centre - u * halfU - v * halfV;
            Vector2 b2 = centre + u * halfU - v * halfV;
            Vector2 c2 = centre + u * halfU + v * halfV;
            Vector2 d2 = centre - u * halfU + v * halfV;
            float ridgeHalf = hip
                ? Math.Max(halfU - halfV * 0.9f, halfU * 0.12f)
                : halfU;
            Vector2 r0 = centre - u * ridgeHalf;
            Vector2 r1 = centre + u * ridgeHalf;
            float top = eave + rise;

            Vector3 A = P(a2, eave), B = P(b2, eave), C = P(c2, eave), D = P(d2, eave);
            Vector3 R0 = P(r0, top), R1 = P(r1, top);
            float span = Math.Max(halfU * 2.0f, 1.0f);
            Vector2 EaveA = new(0.0f, eave), EaveB = new(span, eave);
            Vector2 RidgeL = new(0.0f, top), RidgeR = new(span, top);

            // Two slopes (+v and −v).
            Quad(D, C, R1, R0, EaveA, EaveB, RidgeR, RidgeL, eave, colour);
            Quad(B, A, R0, R1, EaveA, EaveB, RidgeL, RidgeR, eave, colour);

            if (hip)
            {
                // Sloping hips at both ends.
                Tri(A, D, R0, new Vector2(0.0f, eave), new Vector2(halfV, eave),
                    new Vector2(halfV * 0.5f, top), eave, colour);
                Tri(C, B, R1, new Vector2(0.0f, eave), new Vector2(halfV, eave),
                    new Vector2(halfV * 0.5f, top), eave, colour);
            }
            else
            {
                // Vertical gable ends are masonry, not roof. Body top = eave so
                // the shader paints no slate and no windows on the triangle.
                Tri(A, D, R0, new Vector2(0.0f, eave), new Vector2(halfV * 2.0f, eave),
                    new Vector2(halfV, top), eave + 0.5f, colour);
                Tri(C, B, R1, new Vector2(0.0f, eave), new Vector2(halfV * 2.0f, eave),
                    new Vector2(halfV, top), eave + 0.5f, colour);
            }
        }

        public void PyramidRoof(Vector2 centre, Vector2 u, Vector2 v, float halfU, float halfV,
            float eave, float rise, Color colour)
        {
            if (_gutted)
            {
                return;
            }

            rise = Math.Max(rise, 0.2f);
            Vector2 a2 = centre - u * halfU - v * halfV;
            Vector2 b2 = centre + u * halfU - v * halfV;
            Vector2 c2 = centre + u * halfU + v * halfV;
            Vector2 d2 = centre - u * halfU + v * halfV;
            Vector3 apex = P(centre, eave + rise);
            Vector2 eave2 = new(0.0f, eave), ridge = new(0.0f, eave + rise);
            Tri(P(a2, eave), P(b2, eave), apex, eave2, new Vector2(halfU, eave), ridge,
                eave, colour);
            Tri(P(b2, eave), P(c2, eave), apex, eave2, new Vector2(halfV, eave), ridge,
                eave, colour);
            Tri(P(c2, eave), P(d2, eave), apex, eave2, new Vector2(halfU, eave), ridge,
                eave, colour);
            Tri(P(d2, eave), P(a2, eave), apex, eave2, new Vector2(halfV, eave), ridge,
                eave, colour);
        }

        public void MansardRoof(Vector2 centre, Vector2 u, Vector2 v, float halfU, float halfV,
            float eave, float rise, Color colour)
        {
            if (_gutted)
            {
                return;
            }

            float lower = Math.Min(rise * 0.55f, 4.0f);
            float top = eave + lower;
            float insetU = halfU * 0.06f, insetV = halfV * 0.24f;
            Vector2 a2 = centre - u * halfU - v * halfV;
            Vector2 b2 = centre + u * halfU - v * halfV;
            Vector2 c2 = centre + u * halfU + v * halfV;
            Vector2 d2 = centre - u * halfU + v * halfV;
            Vector2 a3 = centre - u * (halfU - insetU) - v * (halfV - insetV);
            Vector2 b3 = centre + u * (halfU - insetU) - v * (halfV - insetV);
            Vector2 c3 = centre + u * (halfU - insetU) + v * (halfV - insetV);
            Vector2 d3 = centre - u * (halfU - insetU) + v * (halfV - insetV);
            Vector2 eaveUV = new(0.0f, eave), topUV = new(0.0f, top);

            Quad(P(a2, eave), P(b2, eave), P(b3, top), P(a3, top),
                eaveUV, new Vector2(1.0f, eave), new Vector2(1.0f, top), topUV, eave, colour);
            Quad(P(b2, eave), P(c2, eave), P(c3, top), P(b3, top),
                eaveUV, new Vector2(1.0f, eave), new Vector2(1.0f, top), topUV, eave, colour);
            Quad(P(c2, eave), P(d2, eave), P(d3, top), P(c3, top),
                eaveUV, new Vector2(1.0f, eave), new Vector2(1.0f, top), topUV, eave, colour);
            Quad(P(d2, eave), P(a2, eave), P(a3, top), P(d3, top),
                eaveUV, new Vector2(1.0f, eave), new Vector2(1.0f, top), topUV, eave, colour);
            HippedRoof(centre, u, v, halfU - insetU, halfV - insetV, top,
                Math.Max(rise - lower, 0.4f), colour, hip: true);
        }

        /// <summary>Octagonal/square cone over a tower (spire).</summary>
        public void ConeRoof(Vector2 centre, float radius, float eave, float rise, int sides,
            Color colour)
        {
            if (_gutted)
            {
                return;
            }

            sides = Math.Max(sides, 4);
            rise = Math.Max(rise, 0.5f);
            Vector3 apex = P(centre, eave + rise);
            Vector2 previous = new(Mathf.Cos(0.0f), Mathf.Sin(0.0f));
            for (int i = 1; i <= sides; i++)
            {
                float angle = Mathf.Tau * i / sides;
                Vector2 current = new(Mathf.Cos(angle), Mathf.Sin(angle));
                Vector2 pa = centre + previous * radius;
                Vector2 pb = centre + current * radius;
                Tri(P(pa, eave), P(pb, eave), apex,
                    new Vector2(i * 2.0f, eave), new Vector2((i + 1) * 2.0f, eave),
                    new Vector2(i * 2.0f + 1.0f, eave + rise), eave, colour);
                previous = current;
            }
        }

        /// <summary>Half-octagon apse bulging along +outward with a fan roof.</summary>
        public void Apse(Vector2 centre, Vector2 outward, Vector2 across, float radius,
            float y0, float eave, float rise, int segments, Color colour)
        {
            segments = Math.Max(segments, 2);
            var points = new List<Vector2>(segments + 1);
            for (int i = 0; i <= segments; i++)
            {
                float angle = Mathf.Pi * i / segments - Mathf.Pi * 0.5f;
                points.Add(centre + outward * (Mathf.Cos(angle) * radius)
                    + across * (Mathf.Sin(angle) * radius));
            }

            float along = 0.0f;
            for (int i = 1; i < points.Count; i++)
            {
                Wall(points[i - 1], points[i], y0, eave, along, eave + 0.5f, colour);
                along += points[i - 1].DistanceTo(points[i]);
            }

            if (_gutted)
            {
                return;
            }

            Vector2 apex = centre + outward * (radius * 0.35f);
            Vector3 top = P(apex, eave + rise);
            for (int i = 1; i < points.Count; i++)
            {
                Tri(P(points[i - 1], eave), P(points[i], eave), top,
                    new Vector2(i * 2.0f, eave), new Vector2((i + 1) * 2.0f, eave),
                    new Vector2(i * 2.0f + 1.0f, eave + rise), eave, colour);
            }
        }

        /// <summary>Round tower prism.</summary>
        public void Prism(Vector2 centre, float radius, int sides, float y0, float y1,
            float bodyTop, Color colour, bool cap)
        {
            Body(Circle(centre, radius, sides), y0, y1, bodyTop, colour, cap);
        }

        /// <summary>Tapered round tower (radius0 at y0, radius1 at y1).</summary>
        public void Frustum(Vector2 centre, float radius0, float radius1, int sides,
            float y0, float y1, Color colour, bool cap = false)
        {
            if (_gutted && _part == "mast")
            {
                return;
            }

            if (_gutted && y1 - y0 > 3.5f)
            {
                y1 = y0 + (y1 - y0) * 0.83f;
                cap = false;
            }

            sides = Math.Max(sides, 4);
            Vector2[] ring0 = Circle(centre, radius0, sides);
            Vector2[] ring1 = Circle(centre, radius1, sides);
            float bodyTop = Math.Max(y0, y1) + 0.5f;
            float along = 0.0f;
            for (int i = 0; i < sides; i++)
            {
                int next = (i + 1) % sides;
                Vector2 a = ring0[i], b = ring0[next];
                Vector2 c = ring1[next], d = ring1[i];
                float length = a.DistanceTo(b);
                Quad(P(a, y0), P(b, y0), P(c, y1), P(d, y1),
                    new Vector2(along, y0), new Vector2(along + length, y0),
                    new Vector2(along + length, y1), new Vector2(along, y1),
                    bodyTop, colour);
                along += length;
            }

            if (cap)
            {
                Cap(ring1, y1, bodyTop, colour);
            }
        }

        /// <summary>Rectangular member from a to b with vertical sides.</summary>
        public void Beam(Vector2 a, Vector2 b, float ya, float yb, float halfWidth,
            float halfDepth, Color colour)
        {
            Vector2 direction = Normalize(b - a);
            if (direction == Vector2.Zero)
            {
                return;
            }

            Vector2 across = new(-direction.Y, direction.X);
            Vector2 a0 = a - across * halfWidth, a1 = a + across * halfWidth;
            Vector2 b0 = b - across * halfWidth, b1 = b + across * halfWidth;
            float at = ya + halfDepth, ab = ya - halfDepth;
            float bt = yb + halfDepth, bb = yb - halfDepth;
            float top = Math.Max(at, bt) + 0.5f;
            float length = a.DistanceTo(b);
            Quad(P(a0, ab), P(b0, bb), P(b1, bb), P(a1, ab),
                new Vector2(0, ab), new Vector2(length, bb), new Vector2(length, bb),
                new Vector2(0, ab), top, colour);
            Quad(P(a1, ab), P(b1, bb), P(b1, bt), P(a1, at),
                new Vector2(0, ab), new Vector2(length, bb), new Vector2(length, bt),
                new Vector2(0, at), top, colour);
            Quad(P(a1, at), P(b1, bt), P(b0, bt), P(a0, at),
                new Vector2(0, at), new Vector2(length, bt), new Vector2(length, bt),
                new Vector2(0, at), top, colour);
            Quad(P(a0, at), P(b0, bt), P(b0, bb), P(a0, ab),
                new Vector2(0, at), new Vector2(length, bt), new Vector2(length, bb),
                new Vector2(0, ab), top, colour);
            Quad(P(a0, ab), P(a1, ab), P(a1, at), P(a0, at),
                new Vector2(0, ab), new Vector2(halfWidth * 2.0f, ab),
                new Vector2(halfWidth * 2.0f, at), new Vector2(0, at), top, colour);
            Quad(P(b1, bb), P(b0, bb), P(b0, bt), P(b1, bt),
                new Vector2(0, bb), new Vector2(halfWidth * 2.0f, bb),
                new Vector2(halfWidth * 2.0f, bt), new Vector2(0, bt), top, colour);
        }
    }
}
