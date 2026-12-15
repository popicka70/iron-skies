using System;
using System.Buffers;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.World;

/// <summary>
/// Pure, engine-free, worker-thread-safe rasterizer that turns one decoded 2 km
/// <see cref="StructureCell.Data"/> tile into a mipmapped 512×512 RGBA8 ground surface mask
/// (Spec 0045 B2-W1):
/// <list type="bullet">
///   <item><description><c>R</c>: building footprint + 8 m soft contact-AO skirt.</description></item>
///   <item><description><c>G</c>: urban lot / courtyard / farmyard density.</description></item>
///   <item><description><c>B</c>: road &amp; railway corridor verge mask.</description></item>
///   <item><description><c>A</c>: industrial / station / rail-yard subtype weight.</description></item>
/// </list>
/// Uses <see cref="ArrayPool{T}"/> for all temporary scratch buffers and writes into a
/// caller-owned destination buffer so steady-state streaming allocates 0 B LOH.
/// </summary>
public static class GroundSurfaceMaskRasterizer
{
    public const int MaskSize = 512;
    public const int Mip0ByteLength = MaskSize * MaskSize * 4;
    public const int FullMipByteLength = 1_398_100; // sum_{k=0..9} (512>>k)^2 * 4

    private const byte ArchetypeFarmhouse = 3;
    private const byte ArchetypeBarn = 4;
    private const byte ArchetypeShed = 5;
    private const byte ArchetypeIndustrial = 15;
    private const byte ArchetypeHangar = 16;
    private const byte ArchetypeStation = 17;

    public static int MipChainByteLength(int size = MaskSize)
    {
        if (size <= 0)
        {
            throw new ArgumentOutOfRangeException(nameof(size));
        }

        int total = 0;
        int dim = size;
        while (true)
        {
            total += dim * dim * 4;
            if (dim == 1)
            {
                break;
            }

            dim = System.Math.Max(1, dim >> 1);
        }

        return total;
    }

    public static byte[]? RasterizeCell(StructureCell.Data data, double cellSizeMeters)
    {
        ArgumentNullException.ThrowIfNull(data);
        if (!HasAnySurfaceFeature(data) || cellSizeMeters <= 0.0)
        {
            return null;
        }

        var buffer = new byte[FullMipByteLength];
        return TryRasterizeCell(data, cellSizeMeters, buffer) ? buffer : null;
    }

    public static bool TryRasterizeCell(StructureCell.Data data, double cellSizeMeters, byte[] destination)
    {
        ArgumentNullException.ThrowIfNull(data);
        ArgumentNullException.ThrowIfNull(destination);
        if (destination.Length < FullMipByteLength)
        {
            throw new ArgumentException($"Destination buffer must be at least {FullMipByteLength} bytes.", nameof(destination));
        }

        if (!HasAnySurfaceFeature(data) || cellSizeMeters <= 0.0)
        {
            return false;
        }

        const int pixels = MaskSize * MaskSize;
        double pxPerMetre = MaskSize / cellSizeMeters;

        byte[] scratch = ArrayPool<byte>.Shared.Rent(pixels * 6);
        try
        {
            Span<byte> footprint = scratch.AsSpan(0, pixels);
            Span<byte> blurTmp = scratch.AsSpan(pixels, pixels);
            Span<byte> lotSeed = scratch.AsSpan(pixels * 2, pixels);
            Span<byte> lotDilated = scratch.AsSpan(pixels * 3, pixels);
            Span<byte> verge = scratch.AsSpan(pixels * 4, pixels);
            Span<byte> industrial = scratch.AsSpan(pixels * 5, pixels);

            footprint.Clear();
            lotSeed.Clear();
            verge.Clear();
            industrial.Clear();

            // 1. Rasterize instanced records (oriented rectangles).
            for (int i = 0; i < data.Records.Length; i++)
            {
                ref readonly StructureCell.Record rec = ref data.Records[i];
                bool isRural = rec.Archetype is ArchetypeFarmhouse or ArchetypeBarn or ArchetypeShed;
                bool isInd = rec.Archetype is ArchetypeIndustrial or ArchetypeHangar or ArchetypeStation;
                RasterizeOrientedRect(
                    footprint, lotSeed, isInd ? industrial : Span<byte>.Empty,
                    rec.East * pxPerMetre, rec.North * pxPerMetre,
                    System.Math.Max(2.0, rec.Length) * pxPerMetre,
                    System.Math.Max(2.0, rec.Width) * pxPerMetre,
                    rec.Yaw,
                    lotWeight: isRural ? (byte)135 : (byte)255);
            }

            // 2. Rasterize baked polygons (triangulated building footprints).
            for (int i = 0; i < data.Meshes.Length; i++)
            {
                StructureCell.Mesh m = data.Meshes[i];
                if (m.Points.Length < 6 || m.Triangles.Length < 3)
                {
                    continue;
                }

                bool isRural = m.Archetype is ArchetypeFarmhouse or ArchetypeBarn or ArchetypeShed;
                bool isInd = m.Archetype is ArchetypeIndustrial or ArchetypeHangar or ArchetypeStation;
                byte lotWeight = isRural ? (byte)145 : (byte)255;

                for (int t = 0; t + 2 < m.Triangles.Length; t += 3)
                {
                    int i0 = m.Triangles[t] * 2;
                    int i1 = m.Triangles[t + 1] * 2;
                    int i2 = m.Triangles[t + 2] * 2;
                    if ((uint)(i0 + 1) >= (uint)m.Points.Length
                        || (uint)(i1 + 1) >= (uint)m.Points.Length
                        || (uint)(i2 + 1) >= (uint)m.Points.Length)
                    {
                        continue;
                    }

                    RasterizeTriangle(
                        footprint, lotSeed, isInd ? industrial : Span<byte>.Empty,
                        m.Points[i0] * pxPerMetre, m.Points[i0 + 1] * pxPerMetre,
                        m.Points[i1] * pxPerMetre, m.Points[i1 + 1] * pxPerMetre,
                        m.Points[i2] * pxPerMetre, m.Points[i2 + 1] * pxPerMetre,
                        lotWeight);
                }
            }

            // 3. Rasterize road & railway verges (skipping bridges over waterways).
            for (int i = 0; i < data.Lines.Length; i++)
            {
                StructureCell.Line line = data.Lines[i];
                if ((line.Flags & StructureCell.LineBridge) != 0 || line.Bridge != StructureCell.Bridge.None)
                {
                    continue;
                }

                int pts = line.Points.Length / 2;
                if (pts < 2)
                {
                    continue;
                }

                double halfWMetres = (line.Width > 0.5f ? line.Width : 5.0) * 0.5 + 6.5;
                double radiusPx = System.Math.Clamp(halfWMetres * pxPerMetre, 1.5, 10.0);
                bool isRail = line.IsRail;
                byte corridorVal = line.Kind is StructureCell.LineKind.Primary or StructureCell.LineKind.Secondary
                    ? (byte)255
                    : (byte)205;

                for (int p = 0; p < pts - 1; p++)
                {
                    double ax = line.Points[p * 2] * pxPerMetre;
                    double ay = line.Points[p * 2 + 1] * pxPerMetre;
                    double bx = line.Points[p * 2 + 2] * pxPerMetre;
                    double by = line.Points[p * 2 + 3] * pxPerMetre;
                    RasterizeCapsule(verge, isRail ? industrial : Span<byte>.Empty, ax, ay, bx, by, radiusPx, corridorVal);
                }
            }

            // 4. Soften building contact-AO (R: max(footprint, boxBlur(radius=2)*0.88)).
            BoxBlur5x5(footprint, blurTmp, MaskSize);

            // 5. Dilate urban yards (G) cleanly (radius=4 px -> ~15.6 m courtyard halo around towns,
            //    while rural farmhouses at 135 dilate softer and stay well below full paved density).
            SeparableMaxDilate(lotSeed, lotDilated, MaskSize, radius: 4);
            BoxBlur3x3(lotDilated, lotSeed, MaskSize);

            // Dilate industrial / railyard mask softly into yard apron.
            SeparableMaxDilate(industrial, lotDilated, MaskSize, radius: 4);
            BoxBlur5x5(lotDilated, industrial, MaskSize);

            // Soften road verge edges slightly.
            BoxBlur3x3(verge, lotDilated, MaskSize);

            // Pack mip 0 RGBA8 into destination.
            for (int i = 0; i < pixels; i++)
            {
                int ao = System.Math.Max(footprint[i], (blurTmp[i] * 224) >> 8);
                int dst = i * 4;
                destination[dst + 0] = (byte)ao;
                destination[dst + 1] = lotSeed[i];
                destination[dst + 2] = lotDilated[i];
                destination[dst + 3] = industrial[i];
            }

            BuildRgbaMipChain(destination, MaskSize);
            return true;
        }
        finally
        {
            ArrayPool<byte>.Shared.Return(scratch);
        }
    }

    private static bool HasAnySurfaceFeature(StructureCell.Data data) =>
        data.Records.Length > 0 || data.Meshes.Length > 0 || data.Lines.Length > 0;

    private static void RasterizeOrientedRect(
        Span<byte> footprint, Span<byte> lot, Span<byte> ind,
        double cx, double cy, double lenPx, double widPx, float yawRad, byte lotWeight)
    {
        double sy = DeterministicMath.Sin(yawRad);
        double cyRot = DeterministicMath.Cos(yawRad);
        double hx = lenPx * 0.5;
        double hy = widPx * 0.5;
        double bx = System.Math.Abs(hx * cyRot) + System.Math.Abs(hy * sy);
        double by = System.Math.Abs(hx * sy) + System.Math.Abs(hy * cyRot);

        int x0 = System.Math.Max(0, (int)System.Math.Floor(cx - bx - 0.5));
        int x1 = System.Math.Min(MaskSize - 1, (int)System.Math.Ceiling(cx + bx + 0.5));
        int y0 = System.Math.Max(0, (int)System.Math.Floor(cy - by - 0.5));
        int y1 = System.Math.Min(MaskSize - 1, (int)System.Math.Ceiling(cy + by + 0.5));
        if (x0 > x1 || y0 > y1)
        {
            return;
        }

        double effHx = System.Math.Max(0.45, hx);
        double effHy = System.Math.Max(0.45, hy);
        bool hasInd = !ind.IsEmpty;

        for (int y = y0; y <= y1; y++)
        {
            double dy = (y + 0.5) - cy;
            int row = y * MaskSize;
            for (int x = x0; x <= x1; x++)
            {
                double dx = (x + 0.5) - cx;
                double lx = dx * cyRot + dy * sy;
                double ly = -dx * sy + dy * cyRot;
                if (System.Math.Abs(lx) <= effHx && System.Math.Abs(ly) <= effHy)
                {
                    int idx = row + x;
                    footprint[idx] = 255;
                    if (lot[idx] < lotWeight)
                    {
                        lot[idx] = lotWeight;
                    }
                    if (hasInd)
                    {
                        ind[idx] = 255;
                    }
                }
            }
        }
    }

    private static void RasterizeTriangle(
        Span<byte> footprint, Span<byte> lot, Span<byte> ind,
        double ax, double ay, double bx, double by, double cx, double cy, byte lotWeight)
    {
        int x0 = System.Math.Max(0, (int)System.Math.Floor(System.Math.Min(ax, System.Math.Min(bx, cx))));
        int x1 = System.Math.Min(MaskSize - 1, (int)System.Math.Ceiling(System.Math.Max(ax, System.Math.Max(bx, cx))));
        int y0 = System.Math.Max(0, (int)System.Math.Floor(System.Math.Min(ay, System.Math.Min(by, cy))));
        int y1 = System.Math.Min(MaskSize - 1, (int)System.Math.Ceiling(System.Math.Max(ay, System.Math.Max(by, cy))));
        if (x0 > x1 || y0 > y1)
        {
            return;
        }

        double area = (bx - ax) * (cy - ay) - (by - ay) * (cx - ax);
        if (System.Math.Abs(area) < 1e-6)
        {
            return;
        }
        double sign = area > 0.0 ? 1.0 : -1.0;
        bool hasInd = !ind.IsEmpty;

        for (int y = y0; y <= y1; y++)
        {
            double py = y + 0.5;
            int row = y * MaskSize;
            for (int x = x0; x <= x1; x++)
            {
                double px = x + 0.5;
                double w0 = ((bx - ax) * (py - ay) - (by - ay) * (px - ax)) * sign;
                double w1 = ((cx - bx) * (py - by) - (cy - by) * (px - bx)) * sign;
                double w2 = ((ax - cx) * (py - cy) - (ay - cy) * (px - cx)) * sign;
                if (w0 >= -0.35 && w1 >= -0.35 && w2 >= -0.35)
                {
                    int idx = row + x;
                    footprint[idx] = 255;
                    if (lot[idx] < lotWeight)
                    {
                        lot[idx] = lotWeight;
                    }
                    if (hasInd)
                    {
                        ind[idx] = 255;
                    }
                }
            }
        }
    }

    private static void RasterizeCapsule(
        Span<byte> verge, Span<byte> ind,
        double ax, double ay, double bx, double by, double radiusPx, byte value)
    {
        int x0 = System.Math.Max(0, (int)System.Math.Floor(System.Math.Min(ax, bx) - radiusPx));
        int x1 = System.Math.Min(MaskSize - 1, (int)System.Math.Ceiling(System.Math.Max(ax, bx) + radiusPx));
        int y0 = System.Math.Max(0, (int)System.Math.Floor(System.Math.Min(ay, by) - radiusPx));
        int y1 = System.Math.Min(MaskSize - 1, (int)System.Math.Ceiling(System.Math.Max(ay, by) + radiusPx));
        if (x0 > x1 || y0 > y1)
        {
            return;
        }

        double vx = bx - ax;
        double vy = by - ay;
        double lenSq = vx * vx + vy * vy;
        double rSq = radiusPx * radiusPx;
        bool hasInd = !ind.IsEmpty;

        for (int y = y0; y <= y1; y++)
        {
            double py = y + 0.5;
            int row = y * MaskSize;
            for (int x = x0; x <= x1; x++)
            {
                double px = x + 0.5;
                double t = lenSq > 1e-6 ? ((px - ax) * vx + (py - ay) * vy) / lenSq : 0.0;
                if (t < 0.0) t = 0.0;
                else if (t > 1.0) t = 1.0;
                double dx = px - (ax + t * vx);
                double dy = py - (ay + t * vy);
                double dSq = dx * dx + dy * dy;
                if (dSq <= rSq)
                {
                    double distRatio = DeterministicMath.Sqrt(dSq) / radiusPx;
                    byte v = (byte)(value * (1.0 - 0.55 * distRatio));
                    int idx = row + x;
                    if (verge[idx] < v)
                    {
                        verge[idx] = v;
                    }
                    if (hasInd && ind[idx] < 220)
                    {
                        ind[idx] = 220;
                    }
                }
            }
        }
    }

    private static void BoxBlur3x3(ReadOnlySpan<byte> src, Span<byte> dst, int size)
    {
        for (int y = 0; y < size; y++)
        {
            int y0 = System.Math.Max(0, y - 1);
            int y1 = System.Math.Min(size - 1, y + 1);
            int row = y * size;
            for (int x = 0; x < size; x++)
            {
                int x0 = System.Math.Max(0, x - 1);
                int x1 = System.Math.Min(size - 1, x + 1);
                int sum = 0;
                int cnt = 0;
                for (int yy = y0; yy <= y1; yy++)
                {
                    int r = yy * size;
                    for (int xx = x0; xx <= x1; xx++)
                    {
                        sum += src[r + xx];
                        cnt++;
                    }
                }
                dst[row + x] = (byte)(sum / cnt);
            }
        }
    }

    private static void BoxBlur5x5(ReadOnlySpan<byte> src, Span<byte> dst, int size)
    {
        byte[] tmp = ArrayPool<byte>.Shared.Rent(size * size);
        try
        {
            Span<byte> horiz = tmp.AsSpan(0, size * size);
            for (int y = 0; y < size; y++)
            {
                int row = y * size;
                for (int x = 0; x < size; x++)
                {
                    int x0 = System.Math.Max(0, x - 2);
                    int x1 = System.Math.Min(size - 1, x + 2);
                    int sum = 0;
                    for (int xx = x0; xx <= x1; xx++)
                    {
                        sum += src[row + xx];
                    }
                    horiz[row + x] = (byte)(sum / (x1 - x0 + 1));
                }
            }

            for (int y = 0; y < size; y++)
            {
                int y0 = System.Math.Max(0, y - 2);
                int y1 = System.Math.Min(size - 1, y + 2);
                int row = y * size;
                int count = y1 - y0 + 1;
                for (int x = 0; x < size; x++)
                {
                    int sum = 0;
                    for (int yy = y0; yy <= y1; yy++)
                    {
                        sum += horiz[yy * size + x];
                    }
                    dst[row + x] = (byte)(sum / count);
                }
            }
        }
        finally
        {
            ArrayPool<byte>.Shared.Return(tmp);
        }
    }

    private static void SeparableMaxDilate(ReadOnlySpan<byte> src, Span<byte> dst, int size, int radius)
    {
        byte[] tmp = ArrayPool<byte>.Shared.Rent(size * size);
        try
        {
            Span<byte> horiz = tmp.AsSpan(0, size * size);
            for (int y = 0; y < size; y++)
            {
                int row = y * size;
                for (int x = 0; x < size; x++)
                {
                    int x0 = System.Math.Max(0, x - radius);
                    int x1 = System.Math.Min(size - 1, x + radius);
                    byte mx = 0;
                    for (int xx = x0; xx <= x1; xx++)
                    {
                        byte v = src[row + xx];
                        if (v > mx) mx = v;
                    }
                    horiz[row + x] = mx;
                }
            }

            for (int y = 0; y < size; y++)
            {
                int y0 = System.Math.Max(0, y - radius);
                int y1 = System.Math.Min(size - 1, y + radius);
                int row = y * size;
                for (int x = 0; x < size; x++)
                {
                    byte mx = 0;
                    for (int yy = y0; yy <= y1; yy++)
                    {
                        byte v = horiz[yy * size + x];
                        if (v > mx) mx = v;
                    }
                    dst[row + x] = mx;
                }
            }
        }
        finally
        {
            ArrayPool<byte>.Shared.Return(tmp);
        }
    }

    private static void BuildRgbaMipChain(byte[] buf, int size)
    {
        int srcOffset = 0;
        int srcDim = size;
        while (srcDim > 1)
        {
            int dstDim = System.Math.Max(1, srcDim >> 1);
            int dstOffset = srcOffset + srcDim * srcDim * 4;
            for (int y = 0; y < dstDim; y++)
            {
                int sy0 = y * 2;
                int r0 = srcOffset + sy0 * srcDim * 4;
                int r1 = srcOffset + (sy0 + 1) * srcDim * 4;
                int dRow = dstOffset + y * dstDim * 4;
                for (int x = 0; x < dstDim; x++)
                {
                    int sx0 = x * 8;
                    int p0 = r0 + sx0;
                    int p1 = r0 + sx0 + 4;
                    int p2 = r1 + sx0;
                    int p3 = r1 + sx0 + 4;
                    int d = dRow + x * 4;
                    for (int c = 0; c < 4; c++)
                    {
                        buf[d + c] = (byte)((buf[p0 + c] + buf[p1 + c] + buf[p2 + c] + buf[p3 + c] + 2) >> 2);
                    }
                }
            }

            srcOffset = dstOffset;
            srcDim = dstDim;
        }
    }
}
