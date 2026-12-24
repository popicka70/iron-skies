using System;
using Godot;

namespace IronSkies.Game;

public sealed partial class Gallery : Node3D
{
    private static bool IsExcludedFromGroundBounds(string nodeName) =>
        nodeName.StartsWith("PropDisc_", StringComparison.Ordinal)
        || nodeName.StartsWith("Needle", StringComparison.Ordinal)
        || nodeName is "CockpitInterior" or "FallbackFloor"
            or "WheelContactShadows" or "WheelGroundFx" or "SpitfireCombatFx"
            or "DamageDecals" or "BombBayVisual"
            or "AircraftNavBulbs" or "AircraftNavHalos"
            or "ExhaustPlumes" or "ExhaustSmoke"
            or "PilotLod0" or "PilotLod1";

    /// <summary>
    /// Computes the exact local-space bounding box of the visible LOD0 exterior airframe
    /// relative to <paramref name="root"/>. Skips hidden subtrees, distant LOD1/LOD2 meshes
    /// (<see cref="GeometryInstance3D.VisibilityRangeBegin"/> &gt; 1 m), prop discs, cockpit
    /// interiors, and FX/decal helpers, and transforms actual mesh vertices rather than the
    /// 8 corners of each child's local AABB so rotated nodes never inflate the grounding height.
    /// </summary>
    private static Aabb ComputeLocalAabb(Node3D root)
    {
        var bounds = new Aabb();
        bool any = false;
        AccumulateVisibleLod0Bounds(root, Transform3D.Identity, isRoot: true, ref bounds, ref any);
        return bounds;
    }

    private static void AccumulateVisibleLod0Bounds(
        Node node,
        Transform3D parentXform,
        bool isRoot,
        ref Aabb bounds,
        ref bool any)
    {
        if (!isRoot)
        {
            if (node is Node3D node3D && !node3D.Visible)
            {
                return;
            }

            if (IsExcludedFromGroundBounds(node.Name.ToString()))
            {
                return;
            }
        }

        Transform3D currentXform = !isRoot && node is Node3D n3d
            ? parentXform * n3d.Transform
            : parentXform;

        if (node is MeshInstance3D meshInstance
            && meshInstance.VisibilityRangeBegin <= 1.0f
            && meshInstance.Mesh is Mesh mesh)
        {
            bool expandedFromVertices = false;
            int surfaceCount = mesh.GetSurfaceCount();
            for (int surface = 0; surface < surfaceCount; surface++)
            {
                Godot.Collections.Array arrays = mesh.SurfaceGetArrays(surface);
                if (arrays.Count <= (int)Mesh.ArrayType.Vertex)
                {
                    continue;
                }

                Vector3[] verts = arrays[(int)Mesh.ArrayType.Vertex].AsVector3Array();
                if (verts.Length == 0)
                {
                    continue;
                }

                expandedFromVertices = true;
                for (int i = 0; i < verts.Length; i++)
                {
                    ExpandPoint(currentXform * verts[i], ref bounds, ref any);
                }
            }

            if (!expandedFromVertices)
            {
                Aabb local = meshInstance.GetAabb();
                if (local.Size.LengthSquared() > 1e-8f)
                {
                    for (int i = 0; i < 8; i++)
                    {
                        Vector3 corner = currentXform * new Vector3(
                            (i & 1) == 0 ? local.Position.X : local.End.X,
                            (i & 2) == 0 ? local.Position.Y : local.End.Y,
                            (i & 4) == 0 ? local.Position.Z : local.End.Z);
                        ExpandPoint(corner, ref bounds, ref any);
                    }
                }
            }
        }

        int childCount = node.GetChildCount();
        for (int i = 0; i < childCount; i++)
        {
            AccumulateVisibleLod0Bounds(node.GetChild(i), currentXform, isRoot: false, ref bounds, ref any);
        }
    }

    private static void ExpandPoint(Vector3 point, ref Aabb bounds, ref bool any)
    {
        if (!float.IsFinite(point.X) || !float.IsFinite(point.Y) || !float.IsFinite(point.Z))
        {
            return;
        }

        if (!any)
        {
            bounds = new Aabb(point, Vector3.Zero);
            any = true;
        }
        else
        {
            bounds = bounds.Expand(point);
        }
    }
}
