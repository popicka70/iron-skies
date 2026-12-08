using IronSkies.FlightModel.World;
using Xunit;

namespace IronSkies.FlightModel.Tests;

public sealed class FarWaterMaskMipTests
{
    [Fact]
    public void MipChainLengthMatchesNonPowerOfTwoPage()
    {
        // 520 = 512 + 2*4 apron -> 520^2 + 260^2 + 130^2 + 65^2 + 32^2 + 16^2 + 8^2 + 4^2 + 2^2 + 1^2.
        Assert.Equal(360_490, FarWaterMaskMip.MipChainByteLength(520));
    }

    [Fact]
    public void ZeroLandRemainsStrictlyZeroAcrossAllMips()
    {
        var mip0 = new byte[64 * 64];
        byte[] chain = FarWaterMaskMip.BuildMipChain(mip0, 64);
        Assert.Equal(FarWaterMaskMip.MipChainByteLength(64), chain.Length);
        Assert.All(chain, b => Assert.Equal((byte)0, b));
    }

    [Fact]
    public void ThinChannelRemainsNonZeroThroughDeepMipLevels()
    {
        const int size = 520;
        var mip0 = new byte[size * size];
        // Single 1-texel (62.5 m) vertical channel at partial coverage (~47%), e.g. narrow river.
        for (int y = 0; y < size; y++)
            mip0[y * size + 256] = 120;

        byte[] chain = FarWaterMaskMip.BuildMipChain(mip0, size);

        // Inspect mip 4 (32x32, ~1,000 m/texel) and mip 5 (16x16, ~2,000 m/texel).
        int offset = 0;
        int dim = size;
        for (int level = 0; level < 4; level++)
        {
            offset += dim * dim;
            dim >>= 1;
        }
        Assert.Equal(32, dim);
        byte mip4Val = chain[offset + 16 * 32 + 16];
        Assert.True(mip4Val >= 7, $"Expected mip 4 coverage >= 7, got {mip4Val}");

        offset += dim * dim;
        dim >>= 1;
        Assert.Equal(16, dim);
        byte mip5Val = chain[offset + 8 * 16 + 8];
        Assert.True(mip5Val >= 3, $"Expected mip 5 coverage >= 3, got {mip5Val}");
    }

    [Fact]
    public void OddBoundaryTexelContributesToLastMipCell()
    {
        // 5x5 -> 2x2 -> 1x1; wet texel only at (4, 4) must still propagate to mip 1 and mip 2.
        var mip0 = new byte[25];
        mip0[24] = 255;

        byte[] chain = FarWaterMaskMip.BuildMipChain(mip0, 5);
        Assert.Equal(25 + 4 + 1, chain.Length);
        Assert.Equal(0, chain[25 + 0]);
        Assert.Equal(0, chain[25 + 1]);
        Assert.Equal(0, chain[25 + 2]);
        Assert.True(chain[25 + 3] > 0);
        Assert.True(chain[29] > 0);
    }
}
