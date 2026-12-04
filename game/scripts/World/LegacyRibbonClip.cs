using System;
using System.Numerics;

namespace IronSkies.Game.World;

internal static class LegacyRibbonClip
{
    // The centreline is already split at tile boundaries, but its bank can
    // project over a covered tile. Clip the complete strip, not another line.
    internal static bool EmitIfClipped(Vector3 a, Vector3 b, Vector3 c, Vector3 d, int size,
        Func<int, int, bool> covered, Action<Vector3, Vector3, Vector3> emit)
    {
        int x0 = Cell(Math.Min(Math.Min(a.X, b.X), Math.Min(c.X, d.X)), size);
        int x1 = Cell(Math.Max(Math.Max(a.X, b.X), Math.Max(c.X, d.X)), size);
        int n0 = Cell(-Math.Max(Math.Max(a.Z, b.Z), Math.Max(c.Z, d.Z)), size);
        int n1 = Cell(-Math.Min(Math.Min(a.Z, b.Z), Math.Min(c.Z, d.Z)), size);
        bool clip = false;
        for (int n = n0; n <= n1 && !clip; n++)
        for (int x = x0; x <= x1 && !clip; x++)
            clip = covered(x, n);
        if (!clip)
            return false;

        Span<Vector3> first = stackalloc Vector3[8];
        Span<Vector3> second = stackalloc Vector3[8];
        for (int n = n0; n <= n1; n++)
        for (int x = x0; x <= x1; x++)
        {
            if (covered(x, n))
                continue;
            first[0] = a;
            first[1] = b;
            first[2] = d;
            first[3] = c;
            int count = Clip(first[..4], second, x * size, true, true);
            count = Clip(second[..count], first, (x + 1) * size, true, false);
            count = Clip(first[..count], second, -(n + 1) * size, false, true);
            count = Clip(second[..count], first, -n * size, false, false);
            for (int i = 1; i + 1 < count; i++)
                if (Vector3.Cross(first[i] - first[0], first[i + 1] - first[0]).Y != 0)
                    emit(first[0], first[i], first[i + 1]);
        }
        return true;
    }

    private static int Cell(float value, int size) => (int)Math.Floor(value / (double)size);

    private static int Clip(ReadOnlySpan<Vector3> source, Span<Vector3> output,
        float boundary, bool useX, bool lower)
    {
        if (source.IsEmpty)
            return 0;
        int count = 0;
        Vector3 previous = source[^1];
        float from = SignedDistance(previous);
        foreach (Vector3 current in source)
        {
            float to = SignedDistance(current);
            if ((from < 0 && to > 0) || (from > 0 && to < 0))
            {
                Vector3 crossing = Vector3.Lerp(previous, current, from / (from - to));
                if (useX)
                    crossing.X = boundary;
                else
                    crossing.Z = boundary;
                output[count++] = crossing;
            }
            if (to >= 0)
                output[count++] = current;
            previous = current;
            from = to;
        }
        return count;

        float SignedDistance(Vector3 p) =>
            ((useX ? p.X : p.Z) - boundary) * (lower ? 1 : -1);
    }
}
