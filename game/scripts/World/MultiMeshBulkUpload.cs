using Godot;

namespace IronSkies.Game.World;

/// <summary>
/// Zero-allocation cached-RID <see cref="RenderingServer.MultimeshSetBuffer"/> bulk upload
/// helpers eliminating Forward+ <c>_multimesh_make_local -&gt; RD::buffer_get_data</c> stalls
/// and <c>Resource::emit_changed()</c> CPU spikes across road, rail, and online air traffic
/// renderers (Spec 0088 / ADR-0066 Pillar 4).
/// </summary>
internal static class MultiMeshBulkUpload
{
    internal const int StrideTransform = 12;            // 12 Transform3D
    internal const int StrideTransformColor = 16;       // 12 Transform3D + 4 Color
    internal const int StrideTransformCustom = 16;      // 12 Transform3D + 4 CustomData
    internal const int StrideTransformColorCustom = 20; // 12 Transform3D + 4 Color + 4 CustomData

    internal static void WriteTransform(
        float[] buffer, int index, in Transform3D tf)
    {
        int o = index * StrideTransform;
        Basis b = tf.Basis;
        Vector3 p = tf.Origin;
        buffer[o + 0] = b.Row0.X;
        buffer[o + 1] = b.Row0.Y;
        buffer[o + 2] = b.Row0.Z;
        buffer[o + 3] = p.X;
        buffer[o + 4] = b.Row1.X;
        buffer[o + 5] = b.Row1.Y;
        buffer[o + 6] = b.Row1.Z;
        buffer[o + 7] = p.Y;
        buffer[o + 8] = b.Row2.X;
        buffer[o + 9] = b.Row2.Y;
        buffer[o + 10] = b.Row2.Z;
        buffer[o + 11] = p.Z;
    }

    internal static void WriteTransformCustom(
        float[] buffer, int index, in Transform3D tf, Color custom)
    {
        int o = index * StrideTransformCustom;
        Basis b = tf.Basis;
        Vector3 p = tf.Origin;
        buffer[o + 0] = b.Row0.X;
        buffer[o + 1] = b.Row0.Y;
        buffer[o + 2] = b.Row0.Z;
        buffer[o + 3] = p.X;
        buffer[o + 4] = b.Row1.X;
        buffer[o + 5] = b.Row1.Y;
        buffer[o + 6] = b.Row1.Z;
        buffer[o + 7] = p.Y;
        buffer[o + 8] = b.Row2.X;
        buffer[o + 9] = b.Row2.Y;
        buffer[o + 10] = b.Row2.Z;
        buffer[o + 11] = p.Z;
        buffer[o + 12] = custom.R;
        buffer[o + 13] = custom.G;
        buffer[o + 14] = custom.B;
        buffer[o + 15] = custom.A;
    }

    internal static void WriteTransformColor(
        float[] buffer, int index, in Transform3D tf, Color color)
    {
        int o = index * StrideTransformColor;
        Basis b = tf.Basis;
        Vector3 p = tf.Origin;
        buffer[o + 0] = b.Row0.X;
        buffer[o + 1] = b.Row0.Y;
        buffer[o + 2] = b.Row0.Z;
        buffer[o + 3] = p.X;
        buffer[o + 4] = b.Row1.X;
        buffer[o + 5] = b.Row1.Y;
        buffer[o + 6] = b.Row1.Z;
        buffer[o + 7] = p.Y;
        buffer[o + 8] = b.Row2.X;
        buffer[o + 9] = b.Row2.Y;
        buffer[o + 10] = b.Row2.Z;
        buffer[o + 11] = p.Z;
        buffer[o + 12] = color.R;
        buffer[o + 13] = color.G;
        buffer[o + 14] = color.B;
        buffer[o + 15] = color.A;
    }

    internal static void WriteTransformColorCustom(
        float[] buffer, int index, in Transform3D tf, Color color, Color custom)
    {
        int o = index * StrideTransformColorCustom;
        Basis b = tf.Basis;
        Vector3 p = tf.Origin;
        buffer[o + 0] = b.Row0.X;
        buffer[o + 1] = b.Row0.Y;
        buffer[o + 2] = b.Row0.Z;
        buffer[o + 3] = p.X;
        buffer[o + 4] = b.Row1.X;
        buffer[o + 5] = b.Row1.Y;
        buffer[o + 6] = b.Row1.Z;
        buffer[o + 7] = p.Y;
        buffer[o + 8] = b.Row2.X;
        buffer[o + 9] = b.Row2.Y;
        buffer[o + 10] = b.Row2.Z;
        buffer[o + 11] = p.Z;
        buffer[o + 12] = color.R;
        buffer[o + 13] = color.G;
        buffer[o + 14] = color.B;
        buffer[o + 15] = color.A;
        buffer[o + 16] = custom.R;
        buffer[o + 17] = custom.G;
        buffer[o + 18] = custom.B;
        buffer[o + 19] = custom.A;
    }

    internal static void Commit(
        Rid mmRid,
        MultiMeshInstance3D? node,
        float[] buffer,
        int count,
        ref int lastVisibleCount)
    {
        if (count <= 0)
        {
            if (lastVisibleCount != 0)
            {
                RenderingServer.MultimeshSetVisibleInstances(mmRid, 0);
                lastVisibleCount = 0;
            }
            if (node is not null && node.Visible)
            {
                node.Visible = false;
            }
            return;
        }

        RenderingServer.MultimeshSetBuffer(mmRid, buffer);
        if (count != lastVisibleCount)
        {
            RenderingServer.MultimeshSetVisibleInstances(mmRid, count);
            lastVisibleCount = count;
        }
        if (node is not null && !node.Visible)
        {
            node.Visible = true;
        }
    }
}
