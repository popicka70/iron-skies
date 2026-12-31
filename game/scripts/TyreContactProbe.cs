using System;
using System.Collections.Generic;
using Godot;

namespace IronSkies.Game;

/// <summary>Where a tyre touches the ground, in aircraft space, and the size of the tyre there.</summary>
internal readonly record struct TyreContact(Vector3 Position, float WidthM, float LengthM);

/// <summary>
/// Finds the tyre of a landing-gear leg from its mesh: the vertices within 0.22 m of the lowest one, so that
/// splayed legs (Bf 109, Spitfire) give the point under the rubber and not halfway up the strut. The answer
/// is the same for every aircraft of a type and needs GPU readbacks, so it is measured once per type.
/// </summary>
internal static class TyreContactProbe
{
    private const float BandHeightM = 0.22f;
    private static readonly Dictionary<(string Aircraft, string Leg), TyreContact?> s_measured = new();

    public static bool TryGet(string aircraftId, Node3D owner, Node3D gearNode, out TyreContact contact)
    {
        (string, string) key = (aircraftId, gearNode.Name);
        if (!s_measured.TryGetValue(key, out TyreContact? measured))
        {
            measured = Measure(owner, gearNode);
            s_measured[key] = measured;
        }

        contact = measured ?? default;
        return measured is not null;
    }

    private static TyreContact? Measure(Node3D owner, Node3D gearNode)
    {
        var meshes = new List<MeshInstance3D>();
        CollectMeshes(gearNode, meshes);

        float minY = float.PositiveInfinity;
        var surfaces = new List<(Vector3[] Vertices, Transform3D ToOwner)>(meshes.Count);
        foreach (MeshInstance3D instance in meshes)
        {
            if (instance.Mesh is not Mesh mesh)
            {
                continue;
            }

            Transform3D toOwner = RelativeTransform(owner, instance);
            for (int s = 0; s < mesh.GetSurfaceCount(); s++)
            {
                Vector3[] vertices = MeshReadback.ReadVertices(mesh, s);
                surfaces.Add((vertices, toOwner));
                foreach (Vector3 vertex in vertices)
                {
                    minY = Math.Min(minY, (toOwner * vertex).Y);
                }
            }
        }

        if (!float.IsFinite(minY))
        {
            return null;
        }

        float minX = float.PositiveInfinity, maxX = float.NegativeInfinity;
        float minZ = float.PositiveInfinity, maxZ = float.NegativeInfinity;
        double sumX = 0.0, sumZ = 0.0;
        int count = 0;
        foreach ((Vector3[] vertices, Transform3D toOwner) in surfaces)
        {
            foreach (Vector3 vertex in vertices)
            {
                Vector3 p = toOwner * vertex;
                if (p.Y > minY + BandHeightM)
                {
                    continue;
                }

                sumX += p.X;
                sumZ += p.Z;
                count++;
                minX = Math.Min(minX, p.X);
                maxX = Math.Max(maxX, p.X);
                minZ = Math.Min(minZ, p.Z);
                maxZ = Math.Max(maxZ, p.Z);
            }
        }

        return count == 0
            ? null
            : new TyreContact(
                new Vector3((float)(sumX / count), minY, (float)(sumZ / count)),
                Math.Max(0.05f, maxX - minX),
                Math.Max(0.05f, maxZ - minZ));
    }

    public static void CollectMeshes(Node node, List<MeshInstance3D> output)
    {
        if (node is MeshInstance3D instance)
        {
            output.Add(instance);
        }

        int count = node.GetChildCount();
        for (int i = 0; i < count; i++)
        {
            CollectMeshes(node.GetChild(i), output);
        }
    }

    public static Transform3D RelativeTransform(Node3D ancestor, Node3D node)
    {
        Transform3D xform = Transform3D.Identity;
        Node? cursor = node;
        while (cursor is Node3D current && cursor != ancestor)
        {
            xform = current.Transform * xform;
            cursor = cursor.GetParent();
        }

        return xform;
    }
}
