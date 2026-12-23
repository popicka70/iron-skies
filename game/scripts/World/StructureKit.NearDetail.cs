using System;
using System.Collections.Generic;
using Godot;
using IronSkies.FlightModel.World;

namespace IronSkies.Game.World;

/// <summary>
/// L0a near-detail metric-offset unit building meshes (&lt;= 1.6 km) and compact metric
/// rooftop furniture meshes (chimneys, dormers, party walls, industrial roof monitors),
/// canonicalized CW outward for <c>cull_back</c> Early-Z rendering (ADR-0043 / Spec 0078).
///
/// Metric-offset encoding in <c>TexUV</c> (unused on instanced kit meshes):
///   UV.x = horizontal outward offset in metres (+ = eave overhang, - = parapet inset)
///   UV.y = vertical offset in metres (+ = parapet/ridge cap rise, - = fascia drop)
/// <c>structure_common.gdshaderinc</c> divides these by instance (size_x, size_y, size_z)
/// so eaves, fascias, ridge caps, and parapets stay exact physical thickness at any scale.
/// </summary>
public static partial class StructureKit
{
    private readonly struct NearV
    {
        public readonly float X;
        public readonly float Y;
        public readonly float Z;
        public readonly float Inset;
        public readonly float Rise;
        public readonly float MetricOut;
        public readonly float MetricUp;
        public readonly bool IsRoof;

        public NearV(
            float x, float y, float z,
            float inset = 0.0f, float rise = 0.0f,
            float metricOut = 0.0f, float metricUp = 0.0f,
            bool isRoof = false)
        {
            X = x;
            Y = y;
            Z = z;
            Inset = inset;
            Rise = rise;
            MetricOut = metricOut;
            MetricUp = metricUp;
            IsRoof = isRoof;
        }

        public Vector3 Preview => new(
            (Inset > 0.0f ? MathF.Sign(X) * MathF.Max(MathF.Abs(X) - Inset * 0.25f, 0.0f) : X) + MetricOut * 0.03f,
            Y + (IsRoof ? Rise * 0.5f : 0.0f) + MetricUp * 0.05f,
            Z + MetricOut * 0.03f);
    }

    private sealed class NearBuilder
    {
        private static readonly Vector3 DefaultInterior = new(0.0f, 0.45f, 0.0f);
        private readonly List<Vector3> _vertices = new();
        private readonly List<Vector3> _normals = new();
        private readonly List<Vector2> _uv = new();
        private readonly List<Vector2> _uv2 = new();

        public void Walls()
        {
            (float, float)[] corners = { (-0.5f, -0.5f), (0.5f, -0.5f), (0.5f, 0.5f), (-0.5f, 0.5f) };
            for (int i = 0; i < 4; i++)
            {
                (float x0, float z0) = corners[i];
                (float x1, float z1) = corners[(i + 1) % 4];
                Quad(
                    new NearV(x0, 0.0f, z0),
                    new NearV(x1, 0.0f, z1),
                    new NearV(x1, 1.0f, z1),
                    new NearV(x0, 1.0f, z0));
            }
        }

        public void Quad(NearV a, NearV b, NearV c, NearV d, Vector3? interior = null)
        {
            Triangle(a, b, c, interior);
            Triangle(a, c, d, interior);
        }

        public void Triangle(NearV a, NearV b, NearV c, Vector3? interior = null)
        {
            Vector3 normal = (b.Preview - a.Preview).Cross(c.Preview - a.Preview);
            Vector3 refPoint = interior ?? DefaultInterior;
            Vector3 triCenter = (a.Preview + b.Preview + c.Preview) * (1.0f / 3.0f);
            if (normal.Dot(triCenter - refPoint) > 0.0f)
            {
                (b, c) = (c, b);
                normal = -normal;
            }

            normal = normal.LengthSquared() > 1e-12f ? normal.Normalized() : Vector3.Up;
            Emit(a, normal);
            Emit(b, normal);
            Emit(c, normal);
        }

        public void AddBox(
            float x0, float y0, float z0, float x1, float y1, float z1,
            bool topIsRoof = false, bool allIsRoof = false)
        {
            Vector3 center = new((x0 + x1) * 0.5f, (y0 + y1) * 0.5f, (z0 + z1) * 0.5f);
            float wallRise = allIsRoof ? 1e-3f : 0.0f;
            float topRise = (allIsRoof || topIsRoof) ? 1e-3f : 0.0f;
            bool wRoof = allIsRoof;
            bool tRoof = allIsRoof || topIsRoof;

            NearV b0 = new(x0, y0, z0, rise: wallRise, isRoof: wRoof);
            NearV b1 = new(x1, y0, z0, rise: wallRise, isRoof: wRoof);
            NearV b2 = new(x1, y0, z1, rise: wallRise, isRoof: wRoof);
            NearV b3 = new(x0, y0, z1, rise: wallRise, isRoof: wRoof);
            NearV t0 = new(x0, y1, z0, rise: wallRise, isRoof: wRoof);
            NearV t1 = new(x1, y1, z0, rise: wallRise, isRoof: wRoof);
            NearV t2 = new(x1, y1, z1, rise: wallRise, isRoof: wRoof);
            NearV t3 = new(x0, y1, z1, rise: wallRise, isRoof: wRoof);

            Quad(b0, b1, t1, t0, center);
            Quad(b1, b2, t2, t1, center);
            Quad(b2, b3, t3, t2, center);
            Quad(b3, b0, t0, t3, center);

            // Top face
            Quad(
                new NearV(x0, y1, z0, rise: topRise, isRoof: tRoof),
                new NearV(x1, y1, z0, rise: topRise, isRoof: tRoof),
                new NearV(x1, y1, z1, rise: topRise, isRoof: tRoof),
                new NearV(x0, y1, z1, rise: topRise, isRoof: tRoof),
                center);
        }

        private void Emit(NearV v, Vector3 normal)
        {
            _vertices.Add(new Vector3(v.X, v.Y, v.Z));
            _normals.Add(normal);
            _uv.Add(new Vector2(v.MetricOut, v.MetricUp));
            _uv2.Add(new Vector2(v.Inset, v.IsRoof ? MathF.Max(v.Rise, 1e-4f) : 0.0f));
        }

        public ArrayMesh Commit()
        {
            var arrays = new Godot.Collections.Array();
            arrays.Resize((int)Mesh.ArrayType.Max);
            arrays[(int)Mesh.ArrayType.Vertex] = _vertices.ToArray();
            arrays[(int)Mesh.ArrayType.Normal] = _normals.ToArray();
            arrays[(int)Mesh.ArrayType.TexUV] = _uv.ToArray();
            arrays[(int)Mesh.ArrayType.TexUV2] = _uv2.ToArray();
            var mesh = new ArrayMesh();
            mesh.AddSurfaceFromArrays(Mesh.PrimitiveType.Triangles, arrays);
            return mesh;
        }
    }

    public static ArrayMesh[] BuildNearAll()
    {
        var meshes = new ArrayMesh[StructureCell.RoofCount];
        for (int i = 0; i < meshes.Length; i++)
        {
            meshes[i] = BuildNear((StructureCell.Roof)i);
        }

        return meshes;
    }

    public static ArrayMesh BuildNear(StructureCell.Roof roof)
    {
        // Spire, Sawtooth, Barrel already have articulated silhouettes; reuse canonical mesh.
        if (roof is StructureCell.Roof.Spire or StructureCell.Roof.Sawtooth or StructureCell.Roof.Barrel)
        {
            return Build(roof);
        }

        var b = new NearBuilder();
        b.Walls();

        switch (roof)
        {
            case StructureCell.Roof.Flat:
                BuildNearFlatParapet(b);
                break;
            case StructureCell.Roof.Gable:
                BuildNearPitched(b, inset: 0.0f, overhangM: 0.36f, fasciaDropM: 0.16f);
                break;
            case StructureCell.Roof.Hip:
                BuildNearPitched(b, inset: 1.0f, overhangM: 0.34f, fasciaDropM: 0.16f);
                break;
            case StructureCell.Roof.HalfHip:
                BuildNearPitched(b, inset: 0.45f, overhangM: 0.36f, fasciaDropM: 0.16f);
                break;
            case StructureCell.Roof.Mansard:
                BuildNearMansard(b, overhangM: 0.26f, fasciaDropM: 0.16f);
                break;
            case StructureCell.Roof.Pyramid:
                BuildNearPyramid(b, overhangM: 0.34f, fasciaDropM: 0.16f);
                break;
            case StructureCell.Roof.Shed:
                BuildNearShed(b, overhangM: 0.28f, fasciaDropM: 0.14f);
                break;
        }

        return b.Commit();
    }

    private static void BuildNearFlatParapet(NearBuilder b)
    {
        const float pH = 0.62f;
        const float pIn = -0.36f;
        const float deckUp = 0.08f;

        (float, float)[] c = { (-0.5f, -0.5f), (0.5f, -0.5f), (0.5f, 0.5f), (-0.5f, 0.5f) };
        Vector3 wallInt = new(0.0f, 1.02f, 0.0f);
        for (int i = 0; i < 4; i++)
        {
            (float x0, float z0) = c[i];
            (float x1, float z1) = c[(i + 1) % 4];
            // Outer parapet wall rising +0.62 m above eave.
            b.Quad(
                new NearV(x0, 1.0f, z0),
                new NearV(x1, 1.0f, z1),
                new NearV(x1, 1.0f, z1, metricUp: pH),
                new NearV(x0, 1.0f, z0, metricUp: pH),
                wallInt);

            // Sunlit coping top rim (wall/stone material).
            Vector3 rimInt = new((x0 + x1) * 0.45f, 0.90f, (z0 + z1) * 0.45f);
            b.Quad(
                new NearV(x0, 1.0f, z0, metricUp: pH),
                new NearV(x1, 1.0f, z1, metricUp: pH),
                new NearV(x1, 1.0f, z1, metricOut: pIn, metricUp: pH),
                new NearV(x0, 1.0f, z0, metricOut: pIn, metricUp: pH),
                rimInt);

            // Inner parapet wall dropping down to recessed deck.
            Vector3 innerInt = new((x0 + x1) * 0.55f, 1.02f, (z0 + z1) * 0.55f);
            b.Quad(
                new NearV(x1, 1.0f, z1, metricOut: pIn, metricUp: deckUp),
                new NearV(x0, 1.0f, z0, metricOut: pIn, metricUp: deckUp),
                new NearV(x0, 1.0f, z0, metricOut: pIn, metricUp: pH),
                new NearV(x1, 1.0f, z1, metricOut: pIn, metricUp: pH),
                innerInt);
        }

        // Recessed flat roof deck cap (roof material).
        b.Quad(
            new NearV(-0.5f, 1.0f, -0.5f, rise: 1e-3f, metricOut: pIn, metricUp: deckUp, isRoof: true),
            new NearV(0.5f, 1.0f, -0.5f, rise: 1e-3f, metricOut: pIn, metricUp: deckUp, isRoof: true),
            new NearV(0.5f, 1.0f, 0.5f, rise: 1e-3f, metricOut: pIn, metricUp: deckUp, isRoof: true),
            new NearV(-0.5f, 1.0f, 0.5f, rise: 1e-3f, metricOut: pIn, metricUp: deckUp, isRoof: true),
            new Vector3(0.0f, 0.5f, 0.0f));
    }

    private static void BuildNearPitched(NearBuilder b, float inset, float overhangM, float fasciaDropM)
    {
        // Eave top corners (pushed outward by overhangM) + eave fascia bottom + soffit closure.
        NearV aTop = new(-0.5f, 1.0f, -0.5f, rise: 1e-3f, metricOut: overhangM, isRoof: true);
        NearV bTop = new(0.5f, 1.0f, -0.5f, rise: 1e-3f, metricOut: overhangM, isRoof: true);
        NearV cTop = new(0.5f, 1.0f, 0.5f, rise: 1e-3f, metricOut: overhangM, isRoof: true);
        NearV dTop = new(-0.5f, 1.0f, 0.5f, rise: 1e-3f, metricOut: overhangM, isRoof: true);

        NearV aBot = new(-0.5f, 1.0f, -0.5f, metricOut: overhangM, metricUp: -fasciaDropM);
        NearV bBot = new(0.5f, 1.0f, -0.5f, metricOut: overhangM, metricUp: -fasciaDropM);
        NearV cBot = new(0.5f, 1.0f, 0.5f, metricOut: overhangM, metricUp: -fasciaDropM);
        NearV dBot = new(-0.5f, 1.0f, 0.5f, metricOut: overhangM, metricUp: -fasciaDropM);

        NearV wa = new(-0.5f, 1.0f, -0.5f, metricUp: -fasciaDropM);
        NearV wb = new(0.5f, 1.0f, -0.5f, metricUp: -fasciaDropM);
        NearV wc = new(0.5f, 1.0f, 0.5f, metricUp: -fasciaDropM);
        NearV wd = new(-0.5f, 1.0f, 0.5f, metricUp: -fasciaDropM);

        // Ridge line (overhangs gable ends when inset == 0; inset inward for hip/half-hip).
        float ridgeOut = inset <= 0.01f ? overhangM : 0.0f;
        NearV r1 = new(-0.5f, 1.0f, 0.0f, inset: inset, rise: 1.0f, metricOut: ridgeOut, isRoof: true);
        NearV r2 = new(0.5f, 1.0f, 0.0f, inset: inset, rise: 1.0f, metricOut: ridgeOut, isRoof: true);

        // Main roof slopes.
        b.Quad(aTop, bTop, r2, r1);
        b.Quad(dTop, cTop, r2, r1);

        if (inset > 0.01f)
        {
            // Hip / Half-Hip triangular roof ends.
            b.Triangle(aTop, dTop, r1);
            b.Triangle(bTop, cTop, r2);
            // All four perimeter fascia + soffit bands.
            AddEaveFasciaAndSoffit(b, aTop, bTop, aBot, bBot, wa, wb);
            AddEaveFasciaAndSoffit(b, bTop, cTop, bBot, cBot, wb, wc);
            AddEaveFasciaAndSoffit(b, cTop, dTop, cBot, dBot, wc, wd);
            AddEaveFasciaAndSoffit(b, dTop, aTop, dBot, aBot, wd, wa);
        }
        else
        {
            // Gable walls stay flush with the box body (wall material, no overhang) so gable attic windows work cleanly!
            NearV wA = new(-0.5f, 1.0f, -0.5f);
            NearV wB = new(0.5f, 1.0f, -0.5f);
            NearV wC = new(0.5f, 1.0f, 0.5f);
            NearV wD = new(-0.5f, 1.0f, 0.5f);
            NearV r1Wall = new(-0.5f, 1.0f, 0.0f, inset: 0.0f, rise: 1.0f, isRoof: false);
            NearV r2Wall = new(0.5f, 1.0f, 0.0f, inset: 0.0f, rise: 1.0f, isRoof: false);
            b.Triangle(wA, wD, r1Wall);
            b.Triangle(wB, wC, r2Wall);

            // Long-side eave fascia + soffit.
            AddEaveFasciaAndSoffit(b, aTop, bTop, aBot, bBot, wa, wb);
            AddEaveFasciaAndSoffit(b, cTop, dTop, cBot, dBot, wc, wd);

            // Thick gable bargeboard verge underside closing the gable overhang.
            b.Quad(wA, aTop, r1, r1Wall, new Vector3(-0.35f, 1.2f, -0.25f));
            b.Quad(wD, dTop, r1, r1Wall, new Vector3(-0.35f, 1.2f, 0.25f));
            b.Quad(wB, bTop, r2, r2Wall, new Vector3(0.35f, 1.2f, -0.25f));
            b.Quad(wC, cTop, r2, r2Wall, new Vector3(0.35f, 1.2f, 0.25f));
        }
    }

    private static void BuildNearMansard(NearBuilder b, float overhangM, float fasciaDropM)
    {
        const float lower = 0.72f, zIn = 0.30f, xIn = 0.40f;
        NearV aTop = new(-0.5f, 1.0f, -0.5f, rise: 1e-3f, metricOut: overhangM, isRoof: true);
        NearV bTop = new(0.5f, 1.0f, -0.5f, rise: 1e-3f, metricOut: overhangM, isRoof: true);
        NearV cTop = new(0.5f, 1.0f, 0.5f, rise: 1e-3f, metricOut: overhangM, isRoof: true);
        NearV dTop = new(-0.5f, 1.0f, 0.5f, rise: 1e-3f, metricOut: overhangM, isRoof: true);

        NearV aBot = new(-0.5f, 1.0f, -0.5f, metricOut: overhangM, metricUp: -fasciaDropM);
        NearV bBot = new(0.5f, 1.0f, -0.5f, metricOut: overhangM, metricUp: -fasciaDropM);
        NearV cBot = new(0.5f, 1.0f, 0.5f, metricOut: overhangM, metricUp: -fasciaDropM);
        NearV dBot = new(-0.5f, 1.0f, 0.5f, metricOut: overhangM, metricUp: -fasciaDropM);

        NearV wa = new(-0.5f, 1.0f, -0.5f, metricUp: -fasciaDropM);
        NearV wb = new(0.5f, 1.0f, -0.5f, metricUp: -fasciaDropM);
        NearV wc = new(0.5f, 1.0f, 0.5f, metricUp: -fasciaDropM);
        NearV wd = new(-0.5f, 1.0f, 0.5f, metricUp: -fasciaDropM);

        NearV m1 = new(-0.5f, 1.0f, -zIn, inset: xIn, rise: lower, isRoof: true);
        NearV m2 = new(0.5f, 1.0f, -zIn, inset: xIn, rise: lower, isRoof: true);
        NearV m3 = new(0.5f, 1.0f, zIn, inset: xIn, rise: lower, isRoof: true);
        NearV m4 = new(-0.5f, 1.0f, zIn, inset: xIn, rise: lower, isRoof: true);
        NearV r1 = new(-0.5f, 1.0f, 0.0f, inset: 1.0f, rise: 1.0f, isRoof: true);
        NearV r2 = new(0.5f, 1.0f, 0.0f, inset: 1.0f, rise: 1.0f, isRoof: true);

        b.Quad(aTop, bTop, m2, m1);
        b.Quad(bTop, cTop, m3, m2);
        b.Quad(cTop, dTop, m4, m3);
        b.Quad(dTop, aTop, m1, m4);
        b.Quad(m1, m2, r2, r1);
        b.Quad(m4, m3, r2, r1);
        b.Triangle(m1, m4, r1);
        b.Triangle(m2, m3, r2);

        AddEaveFasciaAndSoffit(b, aTop, bTop, aBot, bBot, wa, wb);
        AddEaveFasciaAndSoffit(b, bTop, cTop, bBot, cBot, wb, wc);
        AddEaveFasciaAndSoffit(b, cTop, dTop, cBot, dBot, wc, wd);
        AddEaveFasciaAndSoffit(b, dTop, aTop, dBot, aBot, wd, wa);
    }

    private static void BuildNearPyramid(NearBuilder b, float overhangM, float fasciaDropM)
    {
        NearV aTop = new(-0.5f, 1.0f, -0.5f, rise: 1e-3f, metricOut: overhangM, isRoof: true);
        NearV bTop = new(0.5f, 1.0f, -0.5f, rise: 1e-3f, metricOut: overhangM, isRoof: true);
        NearV cTop = new(0.5f, 1.0f, 0.5f, rise: 1e-3f, metricOut: overhangM, isRoof: true);
        NearV dTop = new(-0.5f, 1.0f, 0.5f, rise: 1e-3f, metricOut: overhangM, isRoof: true);
        NearV apex = new(0.0f, 1.0f, 0.0f, rise: 1.0f, isRoof: true);

        b.Triangle(aTop, bTop, apex);
        b.Triangle(bTop, cTop, apex);
        b.Triangle(cTop, dTop, apex);
        b.Triangle(dTop, aTop, apex);

        NearV aBot = new(-0.5f, 1.0f, -0.5f, metricOut: overhangM, metricUp: -fasciaDropM);
        NearV bBot = new(0.5f, 1.0f, -0.5f, metricOut: overhangM, metricUp: -fasciaDropM);
        NearV cBot = new(0.5f, 1.0f, 0.5f, metricOut: overhangM, metricUp: -fasciaDropM);
        NearV dBot = new(-0.5f, 1.0f, 0.5f, metricOut: overhangM, metricUp: -fasciaDropM);
        NearV wa = new(-0.5f, 1.0f, -0.5f, metricUp: -fasciaDropM);
        NearV wb = new(0.5f, 1.0f, -0.5f, metricUp: -fasciaDropM);
        NearV wc = new(0.5f, 1.0f, 0.5f, metricUp: -fasciaDropM);
        NearV wd = new(-0.5f, 1.0f, 0.5f, metricUp: -fasciaDropM);
        AddEaveFasciaAndSoffit(b, aTop, bTop, aBot, bBot, wa, wb);
        AddEaveFasciaAndSoffit(b, bTop, cTop, bBot, cBot, wb, wc);
        AddEaveFasciaAndSoffit(b, cTop, dTop, cBot, dBot, wc, wd);
        AddEaveFasciaAndSoffit(b, dTop, aTop, dBot, aBot, wd, wa);
    }

    private static void BuildNearShed(NearBuilder b, float overhangM, float fasciaDropM)
    {
        NearV aTop = new(-0.5f, 1.0f, -0.5f, rise: 1e-3f, metricOut: overhangM, isRoof: true);
        NearV bTop = new(0.5f, 1.0f, -0.5f, rise: 1e-3f, metricOut: overhangM, isRoof: true);
        NearV c1 = new(0.5f, 1.0f, 0.5f, rise: 1.0f, metricOut: overhangM, isRoof: true);
        NearV d1 = new(-0.5f, 1.0f, 0.5f, rise: 1.0f, metricOut: overhangM, isRoof: true);
        b.Quad(aTop, bTop, c1, d1);

        // Flush walls closing the high back and tapered sides.
        NearV wA = new(-0.5f, 1.0f, -0.5f);
        NearV wB = new(0.5f, 1.0f, -0.5f);
        NearV wC = new(0.5f, 1.0f, 0.5f);
        NearV wD = new(-0.5f, 1.0f, 0.5f);
        NearV c1W = new(0.5f, 1.0f, 0.5f, rise: 1.0f, isRoof: false);
        NearV d1W = new(-0.5f, 1.0f, 0.5f, rise: 1.0f, isRoof: false);
        b.Quad(wD, wC, c1W, d1W);
        b.Triangle(wA, wD, d1W);
        b.Triangle(wB, wC, c1W);

        NearV aBot = new(-0.5f, 1.0f, -0.5f, metricOut: overhangM, metricUp: -fasciaDropM);
        NearV bBot = new(0.5f, 1.0f, -0.5f, metricOut: overhangM, metricUp: -fasciaDropM);
        NearV wa = new(-0.5f, 1.0f, -0.5f, metricUp: -fasciaDropM);
        NearV wb = new(0.5f, 1.0f, -0.5f, metricUp: -fasciaDropM);
        AddEaveFasciaAndSoffit(b, aTop, bTop, aBot, bBot, wa, wb);
    }

    private static void AddEaveFasciaAndSoffit(
        NearBuilder b, NearV top0, NearV top1, NearV bot0, NearV bot1, NearV wall0, NearV wall1)
    {
        // Outer fascia lip (wall/trim material, casts crisp shadow edge under roof).
        NearV ft0 = new(top0.X, top0.Y, top0.Z, metricOut: top0.MetricOut, metricUp: 0.0f);
        NearV ft1 = new(top1.X, top1.Y, top1.Z, metricOut: top1.MetricOut, metricUp: 0.0f);
        b.Quad(bot0, bot1, ft1, ft0);
        // Underside soffit closing overhang cleanly to the wall.
        b.Quad(wall0, wall1, bot1, bot0, new Vector3(0.0f, 1.5f, 0.0f));
    }

    /// <summary>
    /// Builds the 4 compact metric rooftop furniture meshes indexed by <see cref="RoofFurnitureKind"/>.
    /// </summary>
    public static ArrayMesh[] BuildFurnitureAll()
    {
        var meshes = new ArrayMesh[BuildingRoofFurniturePlanner.KindCount];
        meshes[(int)RoofFurnitureKind.Chimney] = BuildChimneyMesh();
        meshes[(int)RoofFurnitureKind.Dormer] = BuildDormerMesh();
        meshes[(int)RoofFurnitureKind.PartyWall] = BuildPartyWallMesh();
        meshes[(int)RoofFurnitureKind.RoofMonitor] = BuildRoofMonitorMesh();
        return meshes;
    }

    private static ArrayMesh BuildChimneyMesh()
    {
        var b = new NearBuilder();
        // Brick/stone shaft
        b.AddBox(-0.46f, 0.0f, -0.46f, 0.46f, 0.78f, 0.46f);
        // Corbelled stone/brick crown cap
        b.AddBox(-0.55f, 0.78f, -0.55f, 0.55f, 0.88f, 0.55f, topIsRoof: true);
        // Twin chimney pots (read as crisp dark-capped silhouette at 150-500 m)
        b.AddBox(-0.32f, 0.88f, -0.18f, -0.06f, 1.00f, 0.18f, topIsRoof: true);
        b.AddBox(0.06f, 0.88f, -0.18f, 0.32f, 1.00f, 0.18f, topIsRoof: true);
        return b.Commit();
    }

    private static ArrayMesh BuildDormerMesh()
    {
        var b = new NearBuilder();
        // Dormer box body extending back into roof slope (-Z back, +Z glazed front face).
        b.AddBox(-0.46f, 0.0f, -0.50f, 0.46f, 0.68f, 0.44f);
        // Miniature gabled roof cap overhanging front and sides.
        Vector3 roofCenter = new(0.0f, 0.76f, 0.0f);
        NearV fl = new(-0.54f, 0.66f, 0.54f, rise: 1e-3f, isRoof: true);
        NearV fr = new(0.54f, 0.66f, 0.54f, rise: 1e-3f, isRoof: true);
        NearV bl = new(-0.54f, 0.66f, -0.54f, rise: 1e-3f, isRoof: true);
        NearV br = new(0.54f, 0.66f, -0.54f, rise: 1e-3f, isRoof: true);
        NearV rf = new(0.0f, 1.00f, 0.54f, rise: 1e-3f, isRoof: true);
        NearV rb = new(0.0f, 1.00f, -0.54f, rise: 1e-3f, isRoof: true);
        b.Quad(fl, bl, rb, rf, roofCenter);
        b.Quad(br, fr, rf, rb, roofCenter);
        // Front dormer gable triangle (wall material).
        b.Triangle(
            new NearV(-0.46f, 0.68f, 0.44f),
            new NearV(0.46f, 0.68f, 0.44f),
            new NearV(0.0f, 0.96f, 0.44f),
            roofCenter);
        return b.Commit();
    }

    private static ArrayMesh BuildPartyWallMesh()
    {
        // Raised brick/stone gable firewall divider between terraced houses.
        // Thin along X [-0.5, 0.5], spans building width along Z [-0.5, 0.5], peaks along Z=0.
        var b = new NearBuilder();
        Vector3 center = new(0.0f, 0.40f, 0.0f);
        NearV l0 = new(-0.5f, 0.0f, -0.5f);
        NearV l1 = new(-0.5f, 0.0f, 0.5f);
        NearV l2 = new(-0.5f, 0.22f, 0.5f);
        NearV l3 = new(-0.5f, 1.00f, 0.0f);
        NearV l4 = new(-0.5f, 0.22f, -0.5f);

        NearV r0 = new(0.5f, 0.0f, -0.5f);
        NearV r1 = new(0.5f, 0.0f, 0.5f);
        NearV r2 = new(0.5f, 0.22f, 0.5f);
        NearV r3 = new(0.5f, 1.00f, 0.0f);
        NearV r4 = new(0.5f, 0.22f, -0.5f);

        // Two vertical faces (-X and +X).
        b.Quad(l0, l1, l2, l4, center);
        b.Triangle(l4, l2, l3, center);
        b.Quad(r1, r0, r4, r2, center);
        b.Triangle(r2, r4, r3, center);

        // End vertical edges (-Z and +Z).
        b.Quad(r0, l0, l4, r4, center);
        b.Quad(l1, r1, r2, l2, center);

        // Sloped stone coping top edges (roof/coping accent).
        b.Quad(
            new NearV(-0.5f, 0.22f, -0.5f, rise: 1e-3f, isRoof: true),
            new NearV(0.5f, 0.22f, -0.5f, rise: 1e-3f, isRoof: true),
            new NearV(0.5f, 1.00f, 0.0f, rise: 1e-3f, isRoof: true),
            new NearV(-0.5f, 1.00f, 0.0f, rise: 1e-3f, isRoof: true),
            center);
        b.Quad(
            new NearV(0.5f, 0.22f, 0.5f, rise: 1e-3f, isRoof: true),
            new NearV(-0.5f, 0.22f, 0.5f, rise: 1e-3f, isRoof: true),
            new NearV(-0.5f, 1.00f, 0.0f, rise: 1e-3f, isRoof: true),
            new NearV(0.5f, 1.00f, 0.0f, rise: 1e-3f, isRoof: true),
            center);
        return b.Commit();
    }

    private static ArrayMesh BuildRoofMonitorMesh()
    {
        // Raised industrial skylight monitor / clerestory vent lantern.
        var b = new NearBuilder();
        b.AddBox(-0.48f, 0.0f, -0.46f, 0.48f, 0.62f, 0.46f);
        Vector3 roofCenter = new(0.0f, 0.72f, 0.0f);
        NearV a = new(-0.52f, 0.60f, -0.52f, rise: 1e-3f, isRoof: true);
        NearV bb = new(0.52f, 0.60f, -0.52f, rise: 1e-3f, isRoof: true);
        NearV c = new(0.52f, 0.60f, 0.52f, rise: 1e-3f, isRoof: true);
        NearV d = new(-0.52f, 0.60f, 0.52f, rise: 1e-3f, isRoof: true);
        NearV r1 = new(-0.52f, 1.00f, 0.0f, rise: 1e-3f, isRoof: true);
        NearV r2 = new(0.52f, 1.00f, 0.0f, rise: 1e-3f, isRoof: true);
        b.Quad(a, bb, r2, r1, roofCenter);
        b.Quad(d, c, r2, r1, roofCenter);
        b.Triangle(a, d, r1, roofCenter);
        b.Triangle(bb, c, r2, roofCenter);
        return b.Commit();
    }
}
