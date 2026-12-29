using System;
using System.Collections.Generic;
using Godot;

namespace IronSkies.Game;

public sealed partial class AircraftVisual : Node3D
{
    private const string HullLinerShaderPath = "res://assets/shaders/cockpit_hull_liner.gdshader";
    private const string HullInsideShaderPath = "res://assets/shaders/exterior_hull_inside.gdshader";
    private static readonly StringName HullInsideFirstPerson = "first_person";

    /// <summary>A/B switch (<c>--no-hull-liner</c>): the old cockpit view without centre section and liner,
    /// and the outside view, also in the gallery, without the inside of the skin.</summary>
    internal static bool HullLinerDisabledForDiagnostics =
        Array.IndexOf(OS.GetCmdlineUserArgs(), "--no-hull-liner") >= 0;

    /// <summary>Must match the array size in the shader.</summary>
    private const int GlazingSillSamples = 48;

    /// <summary>Outer radius of the Sperry ball (build_turret_sperry_ball in gunner_station_kit.py).</summary>
    private const float BallRadiusM = 0.53f;

    private static Shader? s_hullLinerShader;
    private static ShaderMaterial? s_hullInsideMaterial;
    private bool _hullInsideHidden;
    private (float Start, float End, float[] Sill)? _glazingSill;
    private static ShaderMaterial? s_linerSkipMaterial;
    private List<(MeshInstance3D Hull, MeshInstance3D Liner, ShaderMaterial Material)>? _hullLiners;

    /// <summary>
    /// Draws the inside of the skin in the outside view, as a second pass of the airframe material. The
    /// damaged material (airframe_damaged.gdshader) replaces that material and draws its own inside.
    /// </summary>
    private static void AddHullInside(Material airframe)
    {
        if (HullLinerDisabledForDiagnostics)
        {
            return;
        }
        s_hullInsideMaterial ??= new ShaderMaterial
        {
            Shader = GD.Load<Shader>(HullInsideShaderPath),
            ResourceName = "exterior_hull_inside",
        };
        airframe.NextPass = s_hullInsideMaterial;
    }

    /// <summary>The material is shared by all aircraft of the type, so the own aircraft is set per mesh.</summary>
    private void HideHullInside(bool hidden)
    {
        if (_hullInsideHidden == hidden || _model is null)
        {
            return;
        }
        _hullInsideHidden = hidden;
        foreach (Node node in _model.FindChildren("*", "MeshInstance3D", true, false))
        {
            if (node is MeshInstance3D mesh)
            {
                mesh.SetInstanceShaderParameter(HullInsideFirstPerson, hidden);
            }
        }
    }

    /// <summary>
    /// The exterior skin is single-sided, so from the pilot's seat its inside is invisible and any
    /// slit between cockpit and skin shows the sky or the ground through the aircraft. In cockpit
    /// view every hull mesh therefore gets a dark primer inner face: the same mesh drawn again with
    /// only the back faces of its skin. Built on first use for the player's aircraft; hidden otherwise.
    /// It is left out above the lower edge of the pilot's glazing, or, for a gunner in the turret
    /// <paramref name="ballStation"/>, inside that ball.
    /// </summary>
    private void SetHullLiner(bool active, Node3D? ballStation = null)
    {
        HideHullInside(_cockpitView || _crewStationFirstPersonActive);
        active &= !HullLinerDisabledForDiagnostics;
        if (active && _hullLiners is null)
        {
            _hullLiners = new List<(MeshInstance3D, MeshInstance3D, ShaderMaterial)>();
            if (_model is not null)
            {
                foreach (Node node in _model.FindChildren("*", "MeshInstance3D", true, false))
                {
                    if (node is MeshInstance3D hull && HasHullSkin(hull))
                    {
                        var liner = new MeshInstance3D
                        {
                            Name = "CockpitHullLiner",
                            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
                        };
                        hull.AddChild(liner);
                        _hullLiners.Add((hull, liner, HullLinerMaterial(TransformBelow(hull, this))));
                    }
                }
            }
        }
        if (_hullLiners is null)
        {
            return;
        }
        foreach ((MeshInstance3D hull, MeshInstance3D liner, ShaderMaterial material) in _hullLiners)
        {
            // The hull mesh is swapped for a cutaway in cockpit view on some types.
            liner.Mesh = active ? hull.Mesh : null;
            if (liner.Mesh is { } mesh)
            {
                // Glass, frames and wheel wells can share the mesh: a liner would close the windows.
                for (int s = 0; s < mesh.GetSurfaceCount(); s++)
                {
                    liner.SetSurfaceOverrideMaterial(s, IsHullSkin(hull, mesh, s) ? material : LinerSkipMaterial());
                }
                SetLinerClip(material, ballStation);
            }
        }
        SyncHullLinerWithDamage();
    }

    /// <summary>
    /// The liner draws the whole mesh, also a wing or tail that airframe_damaged.gdshader cuts away.
    /// That shader is two-sided and draws the inside itself, so the liner goes when a part is lost.
    /// </summary>
    private void SyncHullLinerWithDamage()
    {
        if (_hullLiners is null)
        {
            return;
        }
        foreach ((MeshInstance3D _, MeshInstance3D liner, ShaderMaterial _) in _hullLiners)
        {
            liner.Visible = liner.Mesh is not null && _syncedDetachedMask == 0u;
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
            _centreCockpitMesh = WithoutTriangles(centre, centre.Mesh, (a, b, c) =>
                FacesIntoCockpit(a, b, c, eye)
                || (id == "p51d-25" && InMustangWindscreenBay(a) && InMustangWindscreenBay(b) && InMustangWindscreenBay(c))
                || (id == "me163-b1a" && (InKometCockpitWell(a) || InKometCockpitWell(b) || InKometCockpitWell(c))));
        }
        if (_centreCockpitMesh is not null)
        {
            SwapMeshPreservingOverrides(centre, active ? _centreCockpitMesh : _centreExteriorMesh!, active);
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
            && Mathf.Max(Mathf.Abs(a.X), Mathf.Max(Mathf.Abs(b.X), Mathf.Abs(c.X))) < 0.309f && normal.X * Mathf.Sign(mid.X) < 0.3f)
        {
            return true;
        }
        Vector2 outward = new Vector2(mid.X, mid.Y).Normalized();
        return Mathf.Abs(normal.Z) > 0.8f || new Vector2(normal.X, normal.Y).Dot(outward) < -0.2f;
    }

    /// <summary>The welded windscreen frame of the P-51D: the hoop down to the sill, ahead of it only the posts. The skin below stays.</summary>
    private static bool InMustangWindscreenBay(Vector3 v) =>
        v.Y > Mathf.Lerp(0.31f, 0.46f, Mathf.Clamp((-1.05f - v.Z) / 0.05f, 0.0f, 1.0f)) && v.Z > -1.28f && v.Z < -0.855f;

    private static bool InKometCockpitWell(Vector3 v)
    {
        // Half-width of the flush teardrop canopy along the well (measured from the shipped glazing).
        ReadOnlySpan<float> z = stackalloc[] { -1.91f, -1.78f, -1.55f, -1.24f, -0.88f, -0.60f, -0.30f, -0.12f };
        ReadOnlySpan<float> halfWidth = stackalloc[] { 0.05f, 0.17f, 0.29f, 0.35f, 0.38f, 0.36f, 0.26f, 0.08f };
        if (v.Y < 0.53f || v.Z <= z[0] || v.Z >= z[^1])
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

    private static ArrayMesh WithoutTriangles(MeshInstance3D owner, Mesh source, Func<Vector3, Vector3, Vector3, bool> drop)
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
            result.SurfaceSetMaterial(surface, owner.GetActiveMaterial(s) ?? source.SurfaceGetMaterial(s));
        }
        return result;
    }

    private bool IsHullSkin(MeshInstance3D node, Mesh mesh, int surface) =>
        HullSkinModel.IsHullSkin(
            node.Name, node.GetParent() == _model ? null : node.GetParent().Name,
            (node.GetActiveMaterial(surface) ?? mesh.SurfaceGetMaterial(surface))?.ResourceName);

    private bool HasHullSkin(MeshInstance3D node)
    {
        for (int s = 0; s < (node.Mesh?.GetSurfaceCount() ?? 0); s++)
        {
            if (IsHullSkin(node, node.Mesh!, s))
            {
                return true;
            }
        }
        return false;
    }

    /// <summary>
    /// A ball gunner hangs level with the belly and looks out only below it, so the whole hull above
    /// is closed. Every other gun station looks through a window or a hatch, some of them through
    /// skin that is not cut open, and a liner would close it.
    /// </summary>
    private static bool StationNeedsHullLiner(string stationId) =>
        string.Equals(stationId, "ball", StringComparison.OrdinalIgnoreCase);

    private static ShaderMaterial HullLinerMaterial(Transform3D hullToAircraft)
    {
        s_hullLinerShader ??= GD.Load<Shader>(HullLinerShaderPath);
        var material = new ShaderMaterial { Shader = s_hullLinerShader };
        material.SetShaderParameter("hull_to_aircraft", hullToAircraft);
        return material;
    }

    /// <summary>Draws nothing: for the surfaces of a hull mesh that are not skin.</summary>
    private static ShaderMaterial LinerSkipMaterial()
    {
        if (s_linerSkipMaterial is null)
        {
            s_linerSkipMaterial = HullLinerMaterial(Transform3D.Identity);
            s_linerSkipMaterial.SetShaderParameter("skip", true);
        }
        return s_linerSkipMaterial;
    }

    /// <summary>The glazing is measured only for a clipped liner: the pilot's cockpit must be loaded.</summary>
    private void SetLinerClip(ShaderMaterial material, Node3D? ballStation)
    {
        if (ballStation is not null)
        {
            Vector3 centre = TransformBelow(ballStation, this).Origin;
            material.SetShaderParameter("ball", new Vector4(centre.X, centre.Y, centre.Z, BallRadiusM));
            material.SetShaderParameter("sill_start_z", 0.0f);
            material.SetShaderParameter("sill_end_z", 0.0f);
            return;
        }
        (float start, float end, float[] sill) = _glazingSill ??= MeasureGlazingSill();
        material.SetShaderParameter("ball", Vector4.Zero);
        material.SetShaderParameter("sill_start_z", start);
        material.SetShaderParameter("sill_end_z", end);
        material.SetShaderParameter("sill_y", sill);
    }

    /// <summary>
    /// Bottom edge of the cockpit glazing along the aircraft. Above it the pilot looks out through
    /// glass, so the liner must not show there: the exterior skin often stands a little proud of the
    /// interior sill and would appear as dark teeth along the window.
    /// </summary>
    private (float Start, float End, float[] Sill) MeasureGlazingSill()
    {
        var sill = new float[GlazingSillSamples];
        Array.Fill(sill, float.PositiveInfinity);
        var triangles = new List<Vector3>();
        Node3D? cockpit = _heroCockpit?.Root ?? _fighterCockpit?.Root;
        if (cockpit is not null)
        {
            foreach (string name in new[] { "HoodPane", "QuarterPanes", "ArmourPane" })
            {
                if (cockpit.FindChild(name, true, false) is MeshInstance3D { Mesh: not null } pane)
                {
                    Transform3D toAircraft = TransformBelow(pane, cockpit);
                    foreach (Vector3 vertex in pane.Mesh.GetFaces())
                    {
                        triangles.Add(toAircraft * vertex);
                    }
                }
            }
        }
        if (triangles.Count == 0)
        {
            GD.PushWarning($"[cockpit] {_aircraftId}: no glazing found, hull liner is not clipped at the sill");
            return (0.0f, 0.0f, sill);
        }

        float start = float.PositiveInfinity;
        float end = float.NegativeInfinity;
        foreach (Vector3 vertex in triangles)
        {
            start = Mathf.Min(start, vertex.Z);
            end = Mathf.Max(end, vertex.Z);
        }
        float step = (end - start) / (GlazingSillSamples - 1);
        for (int i = 0; i < triangles.Count; i++)
        {
            Vector3 a = triangles[i];
            Vector3 b = triangles[i % 3 == 2 ? i - 2 : i + 1];
            // Walk each edge finely enough to touch every sample it crosses.
            int steps = 1 + Mathf.CeilToInt(2.0f * Mathf.Abs(b.Z - a.Z) / step);
            for (int k = 0; k <= steps; k++)
            {
                Vector3 p = a.Lerp(b, k / (float)steps);
                int sample = Mathf.Clamp(Mathf.RoundToInt((p.Z - start) / step), 0, GlazingSillSamples - 1);
                sill[sample] = Mathf.Min(sill[sample], p.Y);
            }
        }
        // A frame bar between two panes leaves no glass at a sample: continue the previous value.
        for (int i = 1; i < sill.Length; i++)
        {
            if (float.IsPositiveInfinity(sill[i]))
            {
                sill[i] = sill[i - 1];
            }
        }
        return (start, end, sill);
    }

    internal static Transform3D TransformBelow(Node3D node, Node root)
    {
        Transform3D result = node.Transform;
        for (Node? parent = node.GetParent(); parent is not null && parent != root; parent = parent.GetParent())
        {
            if (parent is Node3D spatial)
            {
                result = spatial.Transform * result;
            }
        }
        return result;
    }
}
