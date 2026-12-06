using IronSkies.Game.World;
using Xunit;

namespace IronSkies.FlightModel.Tests;

public sealed class GeodeticDetailTests
{
    [Fact]
    public void NearestCornerKeepsCameraAtLeastQuarterDegreeFromWindowEdge()
    {
        // Odessa (30.73 E, 46.48 N) -> corner (61, 93) = (30.5 E, 46.5 N)
        // Window covers [30.0..31.0 E] x [46.0..47.0 N]
        GeodeticDetailGrid.Corner corner = GeodeticDetailGrid.NearestCorner(30.73, 46.48);
        Assert.Equal(new GeodeticDetailGrid.Corner(61, 93), corner);

        (float west, float negNorth, float width, float height) =
            GeodeticDetailGrid.WindowShaderRect(corner);
        Assert.Equal(30.0f, west, 5);
        Assert.Equal(-47.0f, negNorth, 5);
        Assert.Equal(1.0f, width, 5);
        Assert.Equal(1.0f, height, 5);

        // Camera is >= 0.25 deg from every edge (30.73 is 0.27 from east, 46.48 is 0.48 from south)
        Assert.True(30.73 - west >= 0.25 && (west + width) - 30.73 >= 0.25);
        Assert.True((-negNorth) - 46.48 >= 0.25 && 46.48 - (-negNorth - height) >= 0.25);
    }

    [Fact]
    public void WindowCellsAndBitsMatchNorthUpLayout()
    {
        var corner = new GeodeticDetailGrid.Corner(61, 93); // centre (30.5 E, 46.5 N)
        // row 0 = north half [46.5..47.0], row 1 = south half [46.0..46.5]
        Assert.Equal("60_93.jpg.bin", GeodeticDetailGrid.WindowCell(corner, 0, 0).FileName); // NW: [30.0..30.5, 46.5..47.0]
        Assert.Equal("61_93.jpg.bin", GeodeticDetailGrid.WindowCell(corner, 1, 0).FileName); // NE: [30.5..31.0, 46.5..47.0]
        Assert.Equal("60_92.jpg.bin", GeodeticDetailGrid.WindowCell(corner, 0, 1).FileName); // SW: [30.0..30.5, 46.0..46.5]
        Assert.Equal("61_92.jpg.bin", GeodeticDetailGrid.WindowCell(corner, 1, 1).FileName); // SE: [30.5..31.0, 46.0..46.5]

        // Absent mask (0) always returns false (absent = off)
        Assert.False(GeodeticDetailGrid.TrySampleCell(corner, 0, 30.73, 46.48, out _, out _, out _, out _));

        // Odessa (30.73 E, 46.48 N) lies in SE cell (col=1, row=1, bit 3 = 0b1000)
        int seBit = GeodeticDetailGrid.CellBit(1, 1);
        Assert.Equal(8, seBit);
        Assert.True(GeodeticDetailGrid.TrySampleCell(corner, seBit, 30.73, 46.48,
            out double u, out double v, out int col, out int row));
        Assert.Equal(1, col);
        Assert.Equal(1, row);
        Assert.Equal(0.73, u, 5);
        Assert.Equal(0.52, v, 5);

        // Point in NW cell returns false when only SE bit is installed
        Assert.False(GeodeticDetailGrid.TrySampleCell(corner, seBit, 30.25, 46.75,
            out _, out _, out _, out _));
    }

    [Fact]
    public void NegativeLongitudeWesternEuropeCellsRoundCorrectly()
    {
        // Normandy (-0.37 E, 49.22 N) -> corner (-1, 98) = (-0.5 E, 49.0 N)
        GeodeticDetailGrid.Corner corner = GeodeticDetailGrid.NearestCorner(-0.37, 49.22);
        Assert.Equal(new GeodeticDetailGrid.Corner(-1, 98), corner);
        Assert.True(GeodeticDetailGrid.TrySampleCell(corner, 0xF, -0.37, 49.22,
            out double u, out double v, out int col, out int row));
        Assert.InRange(u, 0.25, 0.75);
        Assert.InRange(v, 0.25, 0.75);
        Assert.Equal(1, col);
        Assert.Equal(0, row);
    }
}
