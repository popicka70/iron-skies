using System;
using System.Collections.Generic;
using System.Diagnostics;
using Godot;

namespace IronSkies.Game;

/// <summary>
/// Headless integration check for <see cref="AircraftVisual"/>'s static-surface
/// merge (spec 0011 W2-09 rework round 1). For every tested type it:
///
/// 1. builds the visual with the merge off and with the merge on and asserts the
///    per-material triangle totals match (every merged surface keeps its original
///    material -- rework defect 1) and the per-material surface counts are logged;
/// 2. asserts the animated contract nodes still move after the merge (propeller
///    rotation, flap rotation, gear transform) and the damage smoke anchor resolves;
/// 3. times the first (cache miss) and second (cache hit) merge of the type
///    (rework defect 2: instances must share the merged meshes);
/// 4. asserts that the tangents of the merged skin follow its texture. Without them a panel line
///    turns from a groove into a ridge where the texture patch is rotated.
///
/// Run: godot --headless --path game scenes/MergeTest.tscn
/// (exit code 0 = PASS, 1 = FAIL).
/// </summary>
public sealed partial class MergeTest : Node3D
{
    // The five rework types plus the P-51D escort the perf-box spawns.
    private static readonly string[] Types =
    {
        "b24j", "b17g", "lancaster-b1", "halifax-b3", "spitfire-mk9", "p51d-25",
    };

    /// <summary>Share of the skin area whose tangents may point the wrong way: slivers and folded texture corners.</summary>
    private const double MaxWrongTangents = 0.01;

    public override void _Ready()
    {
        bool ok = true;

        // With a window (without --headless) the merged meshes come from the in-flight preload instead of
        // from the build, so both ways to make them can be checked.
        foreach (string type in Types)
        {
            AircraftVisual.RequestAsyncPreload(type);
        }

        AircraftVisual.FinishAsyncPreloads((type, built) =>
        {
            GD.Print($"[merge-test] {type} preloaded");
            built?.Free();
        });

        foreach (string type in Types)
        {
            ok &= CheckType(type);
        }

        GD.Print($"[merge-test] {(ok ? "PASS" : "FAIL")}");
        GetTree().Quit(ok ? 0 : 1);
    }

    private static bool CheckType(string type)
    {
        bool ok = true;

        // 1. Per-material triangle totals: merge off vs merge on.
        AircraftVisual.MergeEnabled = false;
        var offVisual = new AircraftVisual();
        offVisual.Build(type);
        var offSurfaces = new Dictionary<string, int>();
        var offTriangles = new Dictionary<string, long>();
        CountSurfaces(offVisual, offSurfaces, offTriangles);
        offVisual.Free();

        AircraftVisual.MergeEnabled = true;
        var onVisual = new AircraftVisual();
        onVisual.Build(type);
        double firstMergeMs = AircraftVisual.LastMergeMilliseconds;
        var onSurfaces = new Dictionary<string, int>();
        var onTriangles = new Dictionary<string, long>();
        CountSurfaces(onVisual, onSurfaces, onTriangles);

        int offTotal = 0;
        int onTotal = 0;
        long offTri = 0;
        long onTri = 0;
        foreach (int count in offSurfaces.Values) offTotal += count;
        foreach (int count in onSurfaces.Values) onTotal += count;
        foreach (long tri in offTriangles.Values) offTri += tri;
        foreach (long tri in onTriangles.Values) onTri += tri;

        bool materialsMatch = offTriangles.Count == onTriangles.Count;
        if (materialsMatch)
        {
            foreach (KeyValuePair<string, long> pair in offTriangles)
            {
                if (!onTriangles.TryGetValue(pair.Key, out long onTri2)
                    || onTri2 != pair.Value)
                {
                    materialsMatch = false;
                    break;
                }
            }
        }

        GD.Print($"[merge-test] {type} merge-off: materials={offSurfaces.Count} "
            + $"surfaces={offTotal} triangles={offTri}");
        GD.Print($"[merge-test] {type} merge-on:  materials={onSurfaces.Count} "
            + $"surfaces={onTotal} triangles={onTri}");
        GD.Print($"[merge-test] {type} per-material triangles "
            + $"{(materialsMatch ? "MATCH" : "MISMATCH")} "
            + $"({offSurfaces.Count} materials before / {onSurfaces.Count} after)");
        ok &= materialsMatch;

        // 2. Animated contract nodes + smoke anchor on the merged visual.
        bool animated = CheckAnimated(onVisual, type);
        GD.Print($"[merge-test] {type} animated: "
            + $"prop={(animated ? "PASS" : "FAIL")} "
            + $"flap={(animated ? "PASS" : "FAIL")} "
            + $"gear={(animated ? "PASS" : "FAIL")} "
            + $"smoke={(onVisual.GetSmokeAnchor() is not null ? "PASS" : "FAIL")}");
        ok &= animated;

        double wrong = WrongTangentShare(onVisual);
        GD.Print($"[merge-test] {type} tangents against the texture: {wrong * 100.0:F2}% of the skin "
            + $"{(wrong <= MaxWrongTangents ? "PASS" : "FAIL")}");
        ok &= wrong <= MaxWrongTangents;

        // 3. Merge time: first (cache miss) vs second (cache hit) instance.
        var second = new AircraftVisual();
        second.Build(type);
        double secondMergeMs = AircraftVisual.LastMergeMilliseconds;
        GD.Print($"[merge-test] {type} merge ms: first={firstMergeMs:F3} second={secondMergeMs:F3}");
        second.Free();
        onVisual.Free();
        return ok;
    }

    private static bool CheckAnimated(AircraftVisual visual, string type)
    {
        bool ok = true;

        // Propeller: the rotation must advance with rpm (the contract node is
        // excluded from the merge, so the runtime can still spin it).
        Node3D? prop = visual.FindChild("Propeller", true, false) as Node3D
            ?? visual.FindChild("PropellerL", true, false) as Node3D;
        if (prop is not null)
        {
            Vector3 before = prop.Rotation;
            visual.UpdateExternal(2500.0, 0.0, 1.0, 0.1);
            if (prop.Rotation == before)
            {
                GD.Print($"[merge-test] {type} propeller did not rotate");
                ok = false;
            }
        }

        // Flaps: full travel about the type's own hinge line.
        Node3D? flap = visual.FindChild("FlapL", true, false) as Node3D;
        if (flap is not null)
        {
            float travel = type == "spitfire-mk9"
                ? Mathf.DegToRad((float)SpitfireExteriorMotionModel.SplitFlapMaxDeg)
                : Mathf.DegToRad(FleetExteriorKinematicsModel.ResolveProfile(type).FlapMaxDeg);
            visual.UpdateExternal(0.0, 0.0, 1.0, 0.0);
            Quaternion up = flap.Quaternion;
            visual.UpdateExternal(0.0, 1.0, 1.0, 0.0);
            float turned = up.AngleTo(flap.Quaternion);
            if (Math.Abs(turned - travel) > 1e-3f)
            {
                GD.Print($"[merge-test] {type} flap turned {turned:F4} rad, expected {travel:F4}");
                ok = false;
            }
        }

        // Gear: the leg transform must change between down and up.
        Node3D? gear = visual.FindChild("GearMainL", true, false) as Node3D;
        if (gear is not null)
        {
            visual.UpdateExternal(0.0, 0.0, 1.0, 0.0);
            Transform3D down = gear.Transform;
            visual.UpdateExternal(0.0, 0.0, 0.0, 0.0);
            if (gear.Transform == down)
            {
                GD.Print($"[merge-test] {type} gear did not move");
                ok = false;
            }
        }

        return ok;
    }

    /// <summary>
    /// Counts the renderable surfaces and triangles per material in the visual
    /// subtree. The runtime prop discs are skipped: they are per-instance meshes
    /// (not part of the merge) with per-instance materials, so they would not
    /// match between the two builds.
    /// </summary>
    private static void CountSurfaces(
        Node node, Dictionary<string, int> surfaces, Dictionary<string, long> triangles)
    {
        if (node is MeshInstance3D mesh
            && mesh.Mesh is Mesh m
            && !mesh.Name.ToString().StartsWith("PropDisc_", StringComparison.Ordinal))
        {
            for (int s = 0; s < m.GetSurfaceCount(); s++)
            {
                Material? material = mesh.GetActiveMaterial(s) as Material
                    ?? mesh.MaterialOverride;
                string key = MaterialKey(material);
                surfaces[key] = surfaces.TryGetValue(key, out int c) ? c + 1 : 1;
                long tri = TriangleCount(m, s);
                triangles[key] = triangles.TryGetValue(key, out long t) ? t + tri : tri;
            }
        }

        foreach (Node child in node.GetChildren())
        {
            CountSurfaces(child, surfaces, triangles);
        }
    }

    /// <summary>Area with a tangent or bitangent that points against the texture direction, of all skin with a normal map.</summary>
    private static double WrongTangentShare(Node root)
    {
        double all = 0.0, wrong = 0.0;
        Add(root);
        return all > 0.0 ? wrong / all : 0.0;

        void Add(Node node)
        {
            if (node is MeshInstance3D { Mesh: { } mesh } instance)
            {
                for (int s = 0; s < mesh.GetSurfaceCount(); s++)
                {
                    if (instance.GetActiveMaterial(s) is BaseMaterial3D { NormalEnabled: true })
                    {
                        AddSurface(mesh.SurfaceGetArrays(s));
                    }
                }
            }

            foreach (Node child in node.GetChildren())
            {
                Add(child);
            }
        }

        void AddSurface(Godot.Collections.Array arrays)
        {
            Vector3[] points = arrays[(int)Mesh.ArrayType.Vertex].AsVector3Array();
            Vector3[] normals = arrays[(int)Mesh.ArrayType.Normal].AsVector3Array();
            float[] tangents = arrays[(int)Mesh.ArrayType.Tangent].AsFloat32Array();
            Vector2[] uv = arrays[(int)Mesh.ArrayType.TexUV].AsVector2Array();
            int[] index = arrays[(int)Mesh.ArrayType.Index].AsInt32Array();
            for (int k = 0; k + 2 < index.Length; k += 3)
            {
                int a = index[k], b = index[k + 1], c = index[k + 2];
                Vector3 e1 = points[b] - points[a], e2 = points[c] - points[a];
                Vector2 d1 = uv[b] - uv[a], d2 = uv[c] - uv[a];
                float det = d1.X * d2.Y - d1.Y * d2.X;
                if (Math.Abs(det) < 1e-12f)
                {
                    continue;
                }

                Vector3 alongU = (e1 * d2.Y - e2 * d1.Y) / det, alongV = (e2 * d1.X - e1 * d2.X) / det;
                double area = e1.Cross(e2).Length() / 6.0;
                foreach (int i in new[] { a, b, c })
                {
                    var tangent = new Vector3(tangents[i * 4], tangents[i * 4 + 1], tangents[i * 4 + 2]);
                    Vector3 bitangent = normals[i].Cross(tangent) * tangents[i * 4 + 3];
                    all += area;
                    // The bitangent points up in the texture, against V.
                    wrong += tangent.Dot(alongU) <= 0f || bitangent.Dot(alongV) >= 0f ? area : 0.0;
                }
            }
        }
    }

    /// <summary>What a material looks like: every aircraft has its own copies, so instance ids never match.</summary>
    private static string MaterialKey(Material? material) => material switch
    {
        null => "none",
        BaseMaterial3D b => $"{b.ResourceName}|{b.AlbedoColor}|{b.Roughness}|{b.Metallic}|{b.Transparency}|"
            + $"{b.AlbedoTexture?.GetRid().Id}|{b.NormalTexture?.GetRid().Id}",
        ShaderMaterial m => $"{m.ResourceName}|{m.Shader?.GetRid().Id}",
        _ => $"{material.GetClass()}|{material.ResourceName}",
    };

    private static long TriangleCount(Mesh m, int surface)
    {
        Godot.Collections.Array arrays = m.SurfaceGetArrays(surface);
        var idx = arrays[(int)Mesh.ArrayType.Index].AsInt32Array();
        if (idx.Length > 0)
        {
            return idx.Length / 3;
        }

        return arrays[(int)Mesh.ArrayType.Vertex].AsVector3Array().Length / 3;
    }
}