using System;
using System.Collections.Generic;
using Godot;

namespace IronSkies.Game;

public sealed partial class AircraftVisual : Node3D
{
    private const string HullLinerShaderPath = "res://assets/shaders/cockpit_hull_liner.gdshader";

    /// <summary>A/B switch (<c>--no-hull-liner</c>): the old cockpit view without centre section and liner.</summary>
    internal static bool HullLinerDisabledForDiagnostics;

    private static ShaderMaterial? s_hullLinerMaterial;
    private List<(MeshInstance3D Hull, MeshInstance3D Liner)>? _hullLiners;

    /// <summary>
    /// The exterior skin is single-sided, so from the pilot's seat its inside is invisible and any
    /// slit between cockpit and skin shows the sky or the ground through the aircraft. In cockpit
    /// view every hull mesh therefore gets a dark primer inner face: the same mesh drawn again with
    /// only its back faces. Built on first use for the player's aircraft; hidden otherwise.
    /// </summary>
    private void SetHullLiner(bool active)
    {
        active &= !HullLinerDisabledForDiagnostics;
        if (active && _hullLiners is null)
        {
            _hullLiners = new List<(MeshInstance3D, MeshInstance3D)>();
            if (_model is not null)
            {
                foreach (Node node in _model.FindChildren("*", "MeshInstance3D", true, false))
                {
                    if (node is MeshInstance3D hull && IsHullSkin(hull))
                    {
                        var liner = new MeshInstance3D
                        {
                            Name = "CockpitHullLiner",
                            MaterialOverride = HullLinerMaterial(),
                            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
                        };
                        hull.AddChild(liner);
                        _hullLiners.Add((hull, liner));
                    }
                }
            }
        }
        if (_hullLiners is null)
        {
            return;
        }
        foreach ((MeshInstance3D hull, MeshInstance3D liner) in _hullLiners)
        {
            liner.Visible = active;
            // The hull mesh is swapped for a cutaway in cockpit view on some types.
            liner.Mesh = active ? hull.Mesh : null;
        }
    }

    /// <summary>
    /// Some exteriors carry parts in the centre section that the cockpit interior replaces: an
    /// exterior-only tub and bulkheads (Bf 109 F/G, Spitfire IIa, Ho 229), welded windscreen frames
    /// (P-51D) or a dark deck closing the cockpit well (Me 163). They would cover the interior, so
    /// they are dropped in cockpit view only; the liner on the outer skin still closes the hull.
    /// </summary>
    private void SetCentreSectionTrim(bool active)
    {
        if (_fuselageCentre is not MeshInstance3D { Mesh: not null } centre)
        {
            return;
        }
        if (active && _centreCockpitMesh is null)
        {
            (float x, float y, float z) = SpitfireCockpitMotionModel.GetHeroPilotEyeDatum(_aircraftId);
            var eye = new Vector3(x, y, z);
            string id = _aircraftId;
            _centreExteriorMesh = centre.Mesh;
            _centreCockpitMesh = WithoutTriangles(centre.Mesh, (a, b, c) =>
                FacesIntoCockpit(a, b, c, eye)
                || (id == "p51d-25" && InMustangWindscreenBay(a) && InMustangWindscreenBay(b) && InMustangWindscreenBay(c))
                || (id == "me163-b1a" && InKometCockpitWell(a) && InKometCockpitWell(b) && InKometCockpitWell(c)));
        }
        if (_centreCockpitMesh is not null)
        {
            centre.Mesh = active ? _centreCockpitMesh : _centreExteriorMesh;
        }
    }

    /// <summary>True for a face near the pilot that points at the eye and towards the hull axis.</summary>
    private static bool FacesIntoCockpit(Vector3 a, Vector3 b, Vector3 c, Vector3 eye)
    {
        Vector3 mid = (a + b + c) / 3.0f;
        if (Mathf.Abs(mid.Z - eye.Z) > 1.6f || mid.Y < eye.Y - 1.6f)
        {
            return false;
        }
        // Godot front faces wind clockwise.
        Vector3 normal = (c - a).Cross(b - a).Normalized();
        if (normal.Dot(eye - mid) <= 0.0f)
        {
            return false;
        }
        // Anything the pilot looks onto inside the open bay: decks and sloping seat bulkheads. The
        // hull shoulders outside the sill lean outwards and stay.
        if (Mathf.Abs(mid.Z - eye.Z) < 0.56f && mid.Y < eye.Y
            && Mathf.Abs(mid.X) < 0.34f && normal.X * Mathf.Sign(mid.X) < 0.3f)
        {
            return true;
        }
        Vector2 outward = new Vector2(mid.X, mid.Y).Normalized();
        return Mathf.Abs(normal.Z) > 0.8f || new Vector2(normal.X, normal.Y).Dot(outward) < -0.2f;
    }

    private static bool InMustangWindscreenBay(Vector3 v) => v.Y > 0.43f && v.Z > -1.45f && v.Z < -0.95f;

    private static bool InKometCockpitWell(Vector3 v)
    {
        // Half-width of the teardrop canopy along the well (measured from the shipped glazing).
        ReadOnlySpan<float> z = stackalloc[] { -1.52f, -1.50f, -1.30f, -1.10f, -0.88f, -0.60f, -0.30f, -0.12f };
        ReadOnlySpan<float> halfWidth = stackalloc[] { 0.05f, 0.10f, 0.26f, 0.33f, 0.36f, 0.35f, 0.26f, 0.08f };
        if (v.Y < 0.60f || v.Z <= z[0] || v.Z >= z[^1])
        {
            return false;
        }
        int i = 1;
        while (v.Z > z[i])
        {
            i++;
        }
        return Mathf.Abs(v.X) < Mathf.Lerp(halfWidth[i - 1], halfWidth[i], (v.Z - z[i - 1]) / (z[i] - z[i - 1]));
    }

    private Mesh? _centreExteriorMesh;
    private Mesh? _centreCockpitMesh;

    private static ArrayMesh WithoutTriangles(Mesh source, Func<Vector3, Vector3, Vector3, bool> drop)
    {
        var result = new ArrayMesh();
        for (int s = 0; s < source.GetSurfaceCount(); s++)
        {
            var arrays = source.SurfaceGetArrays(s);
            Vector3[] vertices = arrays[(int)Mesh.ArrayType.Vertex].AsVector3Array();
            int[] indices = arrays[(int)Mesh.ArrayType.Index].AsInt32Array();
            var kept = new List<int>(indices.Length);
            for (int i = 0; i + 2 < indices.Length; i += 3)
            {
                if (!drop(vertices[indices[i]], vertices[indices[i + 1]], vertices[indices[i + 2]]))
                {
                    kept.Add(indices[i]);
                    kept.Add(indices[i + 1]);
                    kept.Add(indices[i + 2]);
                }
            }
            if (kept.Count == 0)
            {
                continue;
            }
            arrays[(int)Mesh.ArrayType.Index] = kept.ToArray();
            int surface = result.GetSurfaceCount();
            result.AddSurfaceFromArrays(Mesh.PrimitiveType.Triangles, arrays);
            result.SurfaceSetMaterial(surface, source.SurfaceGetMaterial(s));
        }
        return result;
    }

    private static bool IsHullSkin(MeshInstance3D node)
    {
        string name = node.Name.ToString();
        return node.Mesh is not null
            && (name is "FuselageFront" or "FuselageCenter" or "FuselageRear" or "ExteriorSkin" or "ExteriorStatic");
    }

    private static ShaderMaterial HullLinerMaterial() =>
        s_hullLinerMaterial ??= new ShaderMaterial { Shader = GD.Load<Shader>(HullLinerShaderPath) };
}
