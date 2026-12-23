using System;
using System.Collections.Generic;
using Godot;
using IronSkies.FlightModel.World;

namespace IronSkies.Game.World;

/// <summary>
/// Unit building meshes, one per roof type (spec 0009 step 7). The body is the box
/// x ∈ [-0.5, 0.5] (length), z ∈ [-0.5, 0.5] (width), y ∈ [0, 1] (eave); instance
/// transforms scale it to metres. Roof vertices carry UV2 = (inset, rise):
/// <c>structure.gdshader</c> lifts them to <c>1 + rise·roofHeight/eave</c> and pulls
/// them <c>inset</c> half-widths toward the centre along x, so pitch and hips stay
/// correct for any footprint aspect ratio without per-building geometry.
/// Intact closed unit meshes canonicalize clockwise front-face winding for
/// <c>structure_cull_back.gdshader</c> (<c>cull_back</c>); damaged open-shell meshes
/// stay on <c>structure.gdshader</c> (<c>cull_disabled</c>).
/// </summary>
public static partial class StructureKit
{
    private enum Level
    {
        Ground,
        Eave,
        Roof,
    }

    private readonly struct V
    {
        public readonly float X;
        public readonly float Y;
        public readonly float Z;
        public readonly Level Level;
        public readonly float Inset;
        public readonly float Rise;
        public readonly bool Custom;

        public V(float x, float z, Level level = Level.Eave, float inset = 0.0f,
            float rise = 0.0f)
        {
            X = x;
            Y = level == Level.Ground ? 0.0f : 1.0f;
            Z = z;
            Level = level;
            Inset = inset;
            Rise = rise;
            Custom = false;
        }

        private V(float x, float y, float z, float uv2X)
        {
            X = x;
            Y = y;
            Z = z;
            Level = y <= 0.0f ? Level.Ground : Level.Eave;
            Inset = uv2X;
            Rise = 0.0f;
            Custom = true;
        }

        public static V Roof(float x, float z, float rise, float inset = 0.0f) =>
            new(x, z, Level.Roof, inset, rise);

        public static V Ground(float x, float z) => new(x, z, Level.Ground);

        public static V At(float x, float y, float z, float uv2X = 0.0f) =>
            new(x, y, z, uv2X);

        public Vector3 Position => new(X, Y, Z);

        // Placeholder shape (roof height 0.5, inset 0.25) to get face normals.
        public Vector3 Preview => Custom
            ? new Vector3(X, Y, Z)
            : new Vector3(
                Inset > 0.0f ? Math.Sign(X) * Math.Max(Math.Abs(X) - Inset * 0.25f, 0.0f) : X,
                Level == Level.Ground ? 0.0f : 1.0f + Rise * 0.5f,
                Z);
    }

    private sealed class Builder
    {
        private static readonly Vector3 DefaultInterior = new(0.0f, 0.45f, 0.0f);
        private readonly bool _canonicalizeCwOutward;
        private readonly List<Vector3> _vertices = new();
        private readonly List<Vector3> _normals = new();
        private readonly List<Vector2> _uv2 = new();

        public Builder(bool canonicalizeCwOutward = false)
        {
            _canonicalizeCwOutward = canonicalizeCwOutward;
        }

        public void Walls()
        {
            (float, float)[] corners = { (-0.5f, -0.5f), (0.5f, -0.5f), (0.5f, 0.5f), (-0.5f, 0.5f) };
            for (int i = 0; i < 4; i++)
            {
                (float x0, float z0) = corners[i];
                (float x1, float z1) = corners[(i + 1) % 4];
                Quad(V.Ground(x0, z0), V.Ground(x1, z1), new V(x1, z1), new V(x0, z0));
            }
        }

        public void Quad(V a, V b, V c, V d, Vector3? interior = null)
        {
            Triangle(a, b, c, interior);
            Triangle(a, c, d, interior);
        }

        public void Triangle(V a, V b, V c, Vector3? interior = null)
        {
            Vector3 normal = (b.Preview - a.Preview).Cross(c.Preview - a.Preview);
            if (_canonicalizeCwOutward)
            {
                Vector3 refPoint = interior ?? DefaultInterior;
                Vector3 triCenter = (a.Preview + b.Preview + c.Preview) * (1.0f / 3.0f);
                // Godot 4 cull_back keeps clockwise front faces, whose (b - a) x (c - a)
                // points inward (away from outward vector triCenter - refPoint).
                if (normal.Dot(triCenter - refPoint) > 0.0f)
                {
                    (b, c) = (c, b);
                    normal = -normal;
                }
            }

            normal = normal.LengthSquared() > 1e-12f ? normal.Normalized() : Vector3.Up;
            Emit(a, normal);
            Emit(b, normal);
            Emit(c, normal);
        }

        private void Emit(V v, Vector3 normal)
        {
            _vertices.Add(v.Position);
            _normals.Add(normal);
            // rise > 0 marks a shader-displaced roof vertex; eave/ground vertices are 0.
            _uv2.Add(new Vector2(v.Inset,
                v.Level == Level.Roof ? Math.Max(v.Rise, 1e-4f) : 0.0f));
        }

        public ArrayMesh Commit()
        {
            var arrays = new Godot.Collections.Array();
            arrays.Resize((int)Mesh.ArrayType.Max);
            arrays[(int)Mesh.ArrayType.Vertex] = _vertices.ToArray();
            arrays[(int)Mesh.ArrayType.Normal] = _normals.ToArray();
            arrays[(int)Mesh.ArrayType.TexUV2] = _uv2.ToArray();
            var mesh = new ArrayMesh();
            mesh.AddSurfaceFromArrays(Mesh.PrimitiveType.Triangles, arrays);
            return mesh;
        }

        public int VertexCount => _vertices.Count;
    }

    public static ArrayMesh[] BuildAll()
    {
        var meshes = new ArrayMesh[StructureCell.RoofCount];
        for (int i = 0; i < meshes.Length; i++)
        {
            meshes[i] = Build((StructureCell.Roof)i);
        }

        return meshes;
    }

    public static ArrayMesh Build(StructureCell.Roof roof)
    {
        var b = new Builder(canonicalizeCwOutward: true);
        b.Walls();
        V a = new(-0.5f, -0.5f), bb = new(0.5f, -0.5f), c = new(0.5f, 0.5f), d = new(-0.5f, 0.5f);
        switch (roof)
        {
            case StructureCell.Roof.Flat:
                b.Quad(a, bb, c, d);
                break;
            case StructureCell.Roof.Gable:
            case StructureCell.Roof.Hip:
            case StructureCell.Roof.HalfHip:
            {
                float inset = roof switch
                {
                    StructureCell.Roof.Hip => 1.0f,
                    StructureCell.Roof.HalfHip => 0.45f,
                    _ => 0.0f,
                };
                V r1 = V.Roof(-0.5f, 0.0f, 1.0f, inset), r2 = V.Roof(0.5f, 0.0f, 1.0f, inset);
                b.Quad(a, bb, r2, r1);
                b.Quad(d, c, r2, r1);
                b.Triangle(a, d, r1);
                b.Triangle(bb, c, r2);
                break;
            }
            case StructureCell.Roof.Mansard:
            {
                const float lower = 0.72f, zIn = 0.3f, xIn = 0.4f;
                V m1 = V.Roof(-0.5f, -zIn, lower, xIn), m2 = V.Roof(0.5f, -zIn, lower, xIn);
                V m3 = V.Roof(0.5f, zIn, lower, xIn), m4 = V.Roof(-0.5f, zIn, lower, xIn);
                V r1 = V.Roof(-0.5f, 0.0f, 1.0f, 1.0f), r2 = V.Roof(0.5f, 0.0f, 1.0f, 1.0f);
                b.Quad(a, bb, m2, m1);
                b.Quad(bb, c, m3, m2);
                b.Quad(c, d, m4, m3);
                b.Quad(d, a, m1, m4);
                b.Quad(m1, m2, r2, r1);
                b.Quad(m4, m3, r2, r1);
                b.Triangle(m1, m4, r1);
                b.Triangle(m2, m3, r2);
                break;
            }
            case StructureCell.Roof.Pyramid:
            case StructureCell.Roof.Spire:
            {
                V apex = V.Roof(0.0f, 0.0f, 1.0f);
                b.Triangle(a, bb, apex);
                b.Triangle(bb, c, apex);
                b.Triangle(c, d, apex);
                b.Triangle(d, a, apex);
                break;
            }
            case StructureCell.Roof.Shed:
            {
                V d1 = V.Roof(-0.5f, 0.5f, 1.0f), c1 = V.Roof(0.5f, 0.5f, 1.0f);
                b.Quad(a, bb, c1, d1);
                b.Quad(d, c, c1, d1);
                b.Triangle(a, d, d1);
                b.Triangle(bb, c, c1);
                break;
            }
            case StructureCell.Roof.Sawtooth:
            {
                const int teeth = 4;
                for (int i = 0; i < teeth; i++)
                {
                    float x0 = -0.5f + i / (float)teeth, x1 = x0 + 1.0f / teeth;
                    V s0 = new(x0, -0.5f), s1 = new(x0, 0.5f);
                    V e0 = new(x1, -0.5f), e1 = new(x1, 0.5f);
                    V t0 = V.Roof(x1, -0.5f, 1.0f), t1 = V.Roof(x1, 0.5f, 1.0f);
                    Vector3 toothInterior = new(x0 + (x1 - x0) * 0.65f, 1.08f, 0.0f);
                    b.Quad(s0, t0, t1, s1, toothInterior);
                    b.Quad(e0, e1, t1, t0, toothInterior);
                    b.Triangle(s0, e0, t0, toothInterior);
                    b.Triangle(s1, e1, t1, toothInterior);
                }

                break;
            }
            case StructureCell.Roof.Barrel:
            {
                const int segments = 8;
                V previous0 = a, previous1 = bb;
                V centre0 = new(-0.5f, 0.0f), centre1 = new(0.5f, 0.0f);
                for (int k = 1; k <= segments; k++)
                {
                    float z = -0.5f + k / (float)segments;
                    float rise = MathF.Sin(MathF.PI * k / segments);
                    V n0 = rise > 1e-4f ? V.Roof(-0.5f, z, rise) : new V(-0.5f, z);
                    V n1 = rise > 1e-4f ? V.Roof(0.5f, z, rise) : new V(0.5f, z);
                    b.Quad(previous0, previous1, n1, n0);
                    b.Triangle(centre0, previous0, n0);
                    b.Triangle(centre1, previous1, n1);
                    previous0 = n0;
                    previous1 = n1;
                }

                break;
            }
        }

        return b.Commit();
    }

    /// <summary>
    /// Roof height in metres for a footprint (length along x, width across).
    /// Matches the unit meshes above; capped so huge footprints stay plausible.
    /// </summary>
    public static float RoofHeight(StructureCell.Roof roof, float length, float width,
        float pitchDegrees)
    {
        float tan = MathF.Tan(Math.Clamp(pitchDegrees, 0.0f, 80.0f) * MathF.PI / 180.0f);
        return roof switch
        {
            StructureCell.Roof.Flat => 0.0f,
            StructureCell.Roof.Gable or StructureCell.Roof.Hip or StructureCell.Roof.HalfHip =>
                Math.Min(width * 0.5f * tan, Math.Min(width * 0.9f, 14.0f)),
            StructureCell.Roof.Mansard => Math.Min(width * 0.5f * tan * 0.85f, 9.0f),
            StructureCell.Roof.Pyramid => Math.Min(Math.Min(length, width) * 0.5f * tan, 12.0f),
            StructureCell.Roof.Spire => Math.Clamp(Math.Max(length, width) * 2.4f, 6.0f, 60.0f),
            StructureCell.Roof.Shed => Math.Min(width * tan, width * 0.4f),
            StructureCell.Roof.Sawtooth => Math.Min(length * 0.25f * tan, 4.0f),
            StructureCell.Roof.Barrel => Math.Min(width * 0.32f, 14.0f),
            _ => 0.0f,
        };
    }

    /// <summary>
    /// Builds all project-original procedural damaged unit kit meshes (spec 0022 D4.1),
    /// indexed by <see cref="DamagedMeshKind"/> (slot 0 unused, 1..3 populated).
    /// </summary>
    public static ArrayMesh[] BuildDamagedAll()
    {
        var meshes = new ArrayMesh[4];
        meshes[(int)DamagedMeshKind.GuttedShell] = BuildDamaged(DamagedMeshKind.GuttedShell);
        meshes[(int)DamagedMeshKind.RubbleMound] = BuildDamaged(DamagedMeshKind.RubbleMound);
        meshes[(int)DamagedMeshKind.RuinedTower] = BuildDamaged(DamagedMeshKind.RuinedTower);
        return meshes;
    }

    public static ArrayMesh BuildDamaged(DamagedMeshKind kind)
    {
        var b = new Builder();
        switch (kind)
        {
            case DamagedMeshKind.GuttedShell:
                BuildGuttedShell(b);
                break;
            case DamagedMeshKind.RubbleMound:
                BuildRubbleMound(b);
                break;
            case DamagedMeshKind.RuinedTower:
                BuildRuinedTower(b);
                break;
            default:
                b.Walls();
                break;
        }

        return b.Commit();
    }

    private static void BuildGuttedShell(Builder b)
    {
        // Roofless hollow masonry shell with stepped horizontal brick-course parapets
        // (max y = 0.84 to match ObstacleBox gutted collision height) and a blown-out
        // breach on the +Z side.
        ReadOnlySpan<(float t, float h)> side0 = stackalloc (float, float)[] // -Z
        {
            (-1.00f, 0.78f), (-0.42f, 0.78f), (-0.30f, 0.58f), (0.32f, 0.58f), (0.44f, 0.74f), (1.00f, 0.74f),
        };
        ReadOnlySpan<(float t, float h)> side1 = stackalloc (float, float)[] // +X
        {
            (-1.00f, 0.74f), (-0.45f, 0.74f), (-0.32f, 0.84f), (0.28f, 0.84f), (0.40f, 0.60f), (1.00f, 0.60f),
        };
        ReadOnlySpan<(float t, float h)> side2 = stackalloc (float, float)[] // +Z (breach)
        {
            (-1.00f, 0.60f), (-0.65f, 0.60f), (-0.50f, 0.28f), (0.45f, 0.26f), (0.60f, 0.56f), (1.00f, 0.56f),
        };
        ReadOnlySpan<(float t, float h)> side3 = stackalloc (float, float)[] // -X
        {
            (-1.00f, 0.56f), (-0.38f, 0.56f), (-0.25f, 0.80f), (0.35f, 0.80f), (0.48f, 0.78f), (1.00f, 0.78f),
        };
        BuildSteppedHollowShell(b, outerHalf: 0.50f, innerHalf: 0.41f, floorY: 0.14f,
            centerHumpY: 0.24f, rimUv2X: -0.60f, side0, side1, side2, side3);
    }

    private static void BuildRuinedTower(Builder b)
    {
        // Shattered truncated church/clock tower stub with stepped masonry top (max y = 0.56).
        ReadOnlySpan<(float t, float h)> side0 = stackalloc (float, float)[]
        {
            (-1.00f, 0.54f), (-0.30f, 0.54f), (-0.15f, 0.42f), (0.45f, 0.42f), (0.60f, 0.48f), (1.00f, 0.48f),
        };
        ReadOnlySpan<(float t, float h)> side1 = stackalloc (float, float)[]
        {
            (-1.00f, 0.48f), (-0.40f, 0.48f), (-0.25f, 0.32f), (0.35f, 0.32f), (0.50f, 0.38f), (1.00f, 0.38f),
        };
        ReadOnlySpan<(float t, float h)> side2 = stackalloc (float, float)[]
        {
            (-1.00f, 0.38f), (-0.35f, 0.38f), (-0.20f, 0.46f), (0.35f, 0.46f), (0.50f, 0.40f), (1.00f, 0.40f),
        };
        ReadOnlySpan<(float t, float h)> side3 = stackalloc (float, float)[]
        {
            (-1.00f, 0.40f), (-0.45f, 0.40f), (-0.30f, 0.56f), (0.40f, 0.56f), (0.55f, 0.54f), (1.00f, 0.54f),
        };
        BuildSteppedHollowShell(b, outerHalf: 0.50f, innerHalf: 0.36f, floorY: 0.18f,
            centerHumpY: 0.26f, rimUv2X: -0.65f, side0, side1, side2, side3);
    }

    private static void BuildSteppedHollowShell(Builder b, float outerHalf, float innerHalf,
        float floorY, float centerHumpY, float rimUv2X,
        ReadOnlySpan<(float t, float h)> side0,
        ReadOnlySpan<(float t, float h)> side1,
        ReadOnlySpan<(float t, float h)> side2,
        ReadOnlySpan<(float t, float h)> side3)
    {
        for (int side = 0; side < 4; side++)
        {
            ReadOnlySpan<(float t, float h)> prof = side switch
            {
                0 => side0,
                1 => side1,
                2 => side2,
                _ => side3,
            };
            for (int s = 0; s < prof.Length - 1; s++)
            {
                float t0 = prof[s].t;
                float t1 = prof[s + 1].t;
                float h0 = prof[s].h;
                float h1 = prof[s + 1].h;

                (float ox0, float oz0, float ix0, float iz0) = ShellPoint(side, t0, outerHalf, innerHalf);
                (float ox1, float oz1, float ix1, float iz1) = ShellPoint(side, t1, outerHalf, innerHalf);

                // Outer wall (top edge slightly charred via -0.25 at high vertices? No, keep 0.0
                // for clean palette; shader applies parapet soot directly from scorch).
                b.Quad(
                    V.At(ox0, 0.0f, oz0, 0.0f),
                    V.At(ox1, 0.0f, oz1, 0.0f),
                    V.At(ox1, h1, oz1, 0.0f),
                    V.At(ox0, h0, oz0, 0.0f));

                // Inner wall (UV2.x = -1 chars the burned-out interior).
                b.Quad(
                    V.At(ix1, floorY, iz1, -1.0f),
                    V.At(ix0, floorY, iz0, -1.0f),
                    V.At(ix0, h0, iz0, -1.0f),
                    V.At(ix1, h1, iz1, -1.0f));

                // Fractured masonry parapet top rim.
                b.Quad(
                    V.At(ox0, h0, oz0, rimUv2X),
                    V.At(ox1, h1, oz1, rimUv2X),
                    V.At(ix1, h1, iz1, rimUv2X),
                    V.At(ix0, h0, iz0, rimUv2X));
            }
        }

        // Charred rubble floor inside the hollow core.
        V c = V.At(0.0f, centerHumpY, 0.0f, -1.0f);
        V f0 = V.At(-innerHalf, floorY, -innerHalf, -1.0f);
        V f1 = V.At(innerHalf, floorY, -innerHalf, -1.0f);
        V f2 = V.At(innerHalf, floorY, innerHalf, -1.0f);
        V f3 = V.At(-innerHalf, floorY, innerHalf, -1.0f);
        b.Triangle(f0, f1, c);
        b.Triangle(f1, f2, c);
        b.Triangle(f2, f3, c);
        b.Triangle(f3, f0, c);
    }

    private static (float ox, float oz, float ix, float iz) ShellPoint(
        int side, float t, float outerHalf, float innerHalf)
    {
        // Clamp inner coordinates so corner segments never overlap or pinch.
        float it = Math.Clamp(t * outerHalf, -innerHalf, innerHalf);
        float ot = t * outerHalf;
        return side switch
        {
            0 => (ot, -outerHalf, it, -innerHalf),
            1 => (outerHalf, ot, innerHalf, it),
            2 => (-ot, outerHalf, -it, innerHalf),
            _ => (-outerHalf, -ot, -innerHalf, -it),
        };
    }

    private static void BuildRubbleMound(Builder b)
    {
        // Multi-faceted low bevelled rubble mound with outer ash skirt + integrated corner wall stubs.
        ReadOnlySpan<(float x, float z)> skirt = stackalloc (float, float)[]
        {
            (-0.50f, -0.50f), (0.00f, -0.50f), (0.50f, -0.50f), (0.50f, 0.00f),
            (0.50f, 0.50f), (0.00f, 0.50f), (-0.50f, 0.50f), (-0.50f, 0.00f),
        };
        ReadOnlySpan<(float x, float y, float z)> mid = stackalloc (float, float, float)[]
        {
            (-0.44f, 0.28f, -0.44f), (0.02f, 0.36f, -0.45f), (0.44f, 0.26f, -0.44f), (0.45f, 0.38f, -0.02f),
            (0.44f, 0.30f, 0.44f), (-0.02f, 0.34f, 0.45f), (-0.44f, 0.28f, 0.44f), (-0.45f, 0.36f, 0.02f),
        };
        ReadOnlySpan<(float x, float y, float z)> ridge = stackalloc (float, float, float)[]
        {
            (-0.30f, 0.66f, -0.28f), (0.04f, 0.80f, -0.32f), (0.30f, 0.60f, -0.26f), (0.30f, 0.74f, 0.04f),
            (0.28f, 0.68f, 0.30f), (-0.04f, 0.58f, 0.32f), (-0.30f, 0.76f, 0.28f), (-0.30f, 0.64f, -0.02f),
        };
        V peak = V.At(0.04f, 0.94f, -0.04f, -0.15f);

        for (int i = 0; i < 8; i++)
        {
            int j = (i + 1) % 8;
            V s0 = V.At(skirt[i].x, 0.0f, skirt[i].z, -0.55f);
            V s1 = V.At(skirt[j].x, 0.0f, skirt[j].z, -0.55f);
            V m0 = V.At(mid[i].x, mid[i].y, mid[i].z, -0.35f);
            V m1 = V.At(mid[j].x, mid[j].y, mid[j].z, -0.35f);
            V r0 = V.At(ridge[i].x, ridge[i].y, ridge[i].z, -0.15f);
            V r1 = V.At(ridge[j].x, ridge[j].y, ridge[j].z, -0.15f);
            b.Quad(s0, s1, m1, m0);
            b.Quad(m0, m1, r1, r0);
            b.Triangle(r0, r1, peak);
        }

        // Two broken corner masonry stubs anchored directly into the rubble shoulders.
        AddCornerStub(b, +0.43f, +0.43f, -0.20f, -0.18f, cornerH: 0.96f, legAH: 0.64f, legBH: 0.56f, thick: 0.07f);
        AddCornerStub(b, -0.43f, -0.43f, +0.18f, +0.20f, cornerH: 0.88f, legAH: 0.54f, legBH: 0.60f, thick: 0.07f);
    }

    private static void AddCornerStub(Builder b, float cx, float cz, float dx, float dz,
        float cornerH, float legAH, float legBH, float thick)
    {
        float sx = MathF.Sign(dx);
        float sz = MathF.Sign(dz);
        float ix = cx + sx * thick;
        float iz = cz + sz * thick;
        float ax = cx + dx;
        float bz = cz + dz;

        // Leg along X
        b.Quad(V.At(cx, 0.0f, cz, 0.0f), V.At(ax, 0.0f, cz, 0.0f), V.At(ax, legAH, cz, 0.0f), V.At(cx, cornerH, cz, 0.0f));
        b.Quad(V.At(ax, 0.0f, iz, -0.65f), V.At(cx, 0.0f, iz, -0.65f), V.At(cx, cornerH, iz, -0.65f), V.At(ax, legAH, iz, -0.65f));
        b.Quad(V.At(cx, cornerH, cz, -0.55f), V.At(ax, legAH, cz, -0.55f), V.At(ax, legAH, iz, -0.55f), V.At(cx, cornerH, iz, -0.55f));
        b.Quad(V.At(ax, 0.0f, cz, -0.55f), V.At(ax, 0.0f, iz, -0.55f), V.At(ax, legAH, iz, -0.55f), V.At(ax, legAH, cz, -0.55f));

        // Leg along Z
        b.Quad(V.At(cx, 0.0f, bz, 0.0f), V.At(cx, 0.0f, cz, 0.0f), V.At(cx, cornerH, cz, 0.0f), V.At(cx, legBH, bz, 0.0f));
        b.Quad(V.At(ix, 0.0f, cz, -0.65f), V.At(ix, 0.0f, bz, -0.65f), V.At(ix, legBH, bz, -0.65f), V.At(ix, cornerH, cz, -0.65f));
        b.Quad(V.At(cx, legBH, bz, -0.55f), V.At(cx, cornerH, cz, -0.55f), V.At(ix, cornerH, cz, -0.55f), V.At(ix, legBH, bz, -0.55f));
        b.Quad(V.At(cx, 0.0f, bz, -0.55f), V.At(ix, 0.0f, bz, -0.55f), V.At(ix, legBH, bz, -0.55f), V.At(cx, legBH, bz, -0.55f));
    }
}
