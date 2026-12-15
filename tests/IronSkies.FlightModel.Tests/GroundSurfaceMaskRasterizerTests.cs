using System;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Tests;

public sealed class GroundSurfaceMaskRasterizerTests
{
    [Fact]
    public void RasterizeCell_EmptyCellReturnsNull()
    {
        var empty = new StructureCell.Data();
        Assert.Null(GroundSurfaceMaskRasterizer.RasterizeCell(empty, 2000.0));
    }

    [Fact]
    public void RasterizeCell_WritesFootprintContactAoUrbanLotAndMipLength()
    {
        var data = new StructureCell.Data
        {
            Records = new[]
            {
                new StructureCell.Record
                {
                    Id = 1,
                    East = 1000f,
                    North = 1000f,
                    Yaw = 0f,
                    Length = 40f,
                    Width = 24f,
                    Archetype = 1, // townhouse (urban)
                },
            },
        };

        byte[]? mips = GroundSurfaceMaskRasterizer.RasterizeCell(data, 2000.0);
        Assert.NotNull(mips);
        Assert.Equal(GroundSurfaceMaskRasterizer.FullMipByteLength, mips!.Length);
        Assert.Equal(GroundSurfaceMaskRasterizer.MipChainByteLength(), mips.Length);

        int cx = 256;
        int cy = 256;
        int centerIdx = (cy * 512 + cx) * 4;
        Assert.Equal(255, mips[centerIdx + 0]); // R: inside building footprint
        Assert.True(mips[centerIdx + 1] > 180); // G: strong urban courtyard lot
        Assert.Equal(0, mips[centerIdx + 3]);   // A: non-industrial

        // Surrounding 12 m courtyard pixel (dx = 3 px ~ 11.7 m): G dilated urban lot active.
        int lotIdx = (cy * 512 + (cx + 3)) * 4;
        Assert.True(mips[lotIdx + 1] > 100);
    }

    [Fact]
    public void RasterizeCell_WritesIndustrialSubtypeAndRoadVergeMask()
    {
        var data = new StructureCell.Data
        {
            Records = new[]
            {
                new StructureCell.Record
                {
                    Id = 2,
                    East = 500f,
                    North = 500f,
                    Yaw = 0f,
                    Length = 50f,
                    Width = 30f,
                    Archetype = 15, // industrial
                },
            },
            Lines = new[]
            {
                new StructureCell.Line
                {
                    Kind = StructureCell.LineKind.Primary,
                    Width = 8.0f,
                    Points = new[] { 200f, 1200f, 800f, 1200f },
                },
            },
        };

        byte[]? mips = GroundSurfaceMaskRasterizer.RasterizeCell(data, 2000.0);
        Assert.NotNull(mips);

        int indIdx = (128 * 512 + 128) * 4; // 500 m / 2000 m * 512 = 128
        Assert.True(mips![indIdx + 3] > 180); // A: industrial

        int roadY = (int)(1200.0 / 2000.0 * 512.0);
        int roadIdx = (roadY * 512 + 128) * 4;
        Assert.True(mips[roadIdx + 2] > 150); // B: road verge corridor
    }

    [Fact]
    public void RasterizeCell_SkipsBridgesFromRoadVergeMask()
    {
        var data = new StructureCell.Data
        {
            Lines = new[]
            {
                new StructureCell.Line
                {
                    Kind = StructureCell.LineKind.Primary,
                    Flags = StructureCell.LineBridge,
                    Bridge = StructureCell.Bridge.StoneArch,
                    Width = 8.0f,
                    Points = new[] { 400f, 1000f, 800f, 1000f },
                },
            },
        };

        byte[]? mips = GroundSurfaceMaskRasterizer.RasterizeCell(data, 2000.0);
        Assert.NotNull(mips);
        int y = 256;
        int x = 150;
        Assert.Equal(0, mips![(y * 512 + x) * 4 + 2]);
    }
}
