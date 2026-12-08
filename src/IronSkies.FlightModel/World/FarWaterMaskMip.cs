using System;
using System.Buffers;

namespace IronSkies.FlightModel.World;

/// <summary>
/// Pure-math mipmap pyramid builder for far water coverage pages (<c>R8</c>).
/// Accumulates box averages in float from mip 0 without chained 8-bit truncation so
/// narrow channels remain nonzero at high mip levels while zero-coverage land stays zero.
/// </summary>
public static class FarWaterMaskMip
{
    public static int MipChainByteLength(int size)
    {
        if (size <= 0)
            throw new ArgumentOutOfRangeException(nameof(size));
        int total = 0;
        int dim = size;
        while (true)
        {
            total += dim * dim;
            if (dim == 1)
                break;
            dim = System.Math.Max(1, dim >> 1);
        }
        return total;
    }

    public static byte[] BuildMipChain(ReadOnlySpan<byte> mip0, int size)
    {
        if (size <= 0 || mip0.Length != size * size)
            throw new ArgumentException("Invalid mip0 buffer length.", nameof(mip0));

        byte[] output = new byte[MipChainByteLength(size)];
        mip0.CopyTo(output.AsSpan(0, size * size));

        float[] current = ArrayPool<float>.Shared.Rent(size * size);
        float[] next = ArrayPool<float>.Shared.Rent(System.Math.Max(1, (size >> 1) * (size >> 1)));
        try
        {
            for (int i = 0; i < mip0.Length; i++)
                current[i] = mip0[i] / 255.0f;

            int srcDim = size;
            int writeOffset = size * size;
            while (srcDim > 1)
            {
                int dstDim = System.Math.Max(1, srcDim >> 1);
                bool odd = (srcDim & 1) == 1;
                for (int y = 0; y < dstDim; y++)
                {
                    int sy0 = y * 2;
                    int ySpan = odd && y == dstDim - 1 ? 3 : 2;
                    for (int x = 0; x < dstDim; x++)
                    {
                        int sx0 = x * 2;
                        int xSpan = odd && x == dstDim - 1 ? 3 : 2;
                        float sum = 0.0f;
                        for (int dy = 0; dy < ySpan; dy++)
                        {
                            int row = (sy0 + dy) * srcDim;
                            for (int dx = 0; dx < xSpan; dx++)
                                sum += current[row + sx0 + dx];
                        }
                        float avg = sum / (xSpan * ySpan);
                        next[y * dstDim + x] = avg;
                        output[writeOffset + y * dstDim + x] = avg <= 0.0f
                            ? (byte)0
                            : (byte)System.Math.Clamp((int)MathF.Round(avg * 255.0f), 1, 255);
                    }
                }
                writeOffset += dstDim * dstDim;
                (current, next) = (next, current);
                srcDim = dstDim;
            }
        }
        finally
        {
            ArrayPool<float>.Shared.Return(current);
            ArrayPool<float>.Shared.Return(next);
        }
        return output;
    }
}
