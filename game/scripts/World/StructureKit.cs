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
/// Winding is irrelevant: the material renders both sides and orients the flat
/// normal toward the camera.
/// </summary>
public static class StructureKit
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
        public readonly float Z;
        public readonly Level Level;
        public readonly float Inset;
        public readonly float Rise;

        public V(float x, float z, Level level = Level.Eave, float inset = 0.0f,
            float rise = 0.0f)
        {
            X = x;
            Z = z;
            Level = level;
            Inset = inset;
            Rise = rise;
        }

        public static V Roof(float x, float z, float rise, float inset = 0.0f) =>
            new(x, z, Level.Roof, inset, rise);

        public static V Ground(float x, float z) => new(x, z, Level.Ground);

        public Vector3 Position => new(X, Level == Level.Ground ? 0.0f : 1.0f, Z);

        // Placeholder shape (roof height 0.5, inset 0.25) to get face normals.
        public Vector3 Preview => new(
            Inset > 0.0f ? Math.Sign(X) * Math.Max(Math.Abs(X) - Inset * 0.25f, 0.0f) : X,
            Level == Level.Ground ? 0.0f : 1.0f + Rise * 0.5f,
            Z);
    }

    private sealed class Builder
    {
        private readonly List<Vector3> _vertices = new();
        private readonly List<Vector3> _normals = new();
        private readonly List<Vector2> _uv2 = new();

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

        public void Quad(V a, V b, V c, V d)
        {
            Triangle(a, b, c);
            Triangle(a, c, d);
        }

        public void Triangle(V a, V b, V c)
        {
            Vector3 normal = (b.Preview - a.Preview).Cross(c.Preview - a.Preview);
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
        var b = new Builder();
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
                    b.Quad(s0, t0, t1, s1);
                    b.Quad(e0, e1, t1, t0);
                    b.Triangle(s0, e0, t0);
                    b.Triangle(s1, e1, t1);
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
}
