using System;
using System.IO;
using System.IO.Compression;
using System.Text.Json;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.World;
using Xunit;

namespace IronSkies.FlightModel.Tests;

public sealed class WaterMaskTests
{
    private sealed class TestGround : IGroundSurface
    {
        private readonly double _height;

        public TestGround(double height) => _height = height;

        public double HeightAt(double eastMeters, double northMeters) => _height;
    }

    private static string MaskJson(byte[] cells, int width, int height,
        string? overrides = null)
    {
        using var compressed = new MemoryStream();
        using (var zlib = new ZLibStream(compressed, CompressionLevel.SmallestSize, true))
        {
            zlib.Write(cells, 0, cells.Length);
        }

        string data = Convert.ToBase64String(compressed.ToArray());
        return $$"""
        {
          "id": "test",
          "cellSizeMeters": 100.0,
          "boundsLocalMeters": [0.0, 0.0, {{width * 100}}, {{height * 100}}],
          "width": {{width}},
          "height": {{height}},
          "rowOrder": "north-to-south",
          "data": "{{data}}"{{(overrides is null ? "" : ",\n  \"overrides\": " + overrides)}}
        }
        """;
    }

    [Fact]
    public void LandBelowZeroStaysLand()
    {
        // Row 0 is north: [land, unknown; water, land].
        var mask = WaterMask.FromJson(MaskJson(new byte[]
        {
            (byte)WaterClass.Land, (byte)WaterClass.Unknown,
            (byte)WaterClass.Water, (byte)WaterClass.Land,
        }, 2, 2));

        Assert.Equal(WaterClass.Land, mask.ClassAt(50.0, 150.0));
        Assert.False(mask.IsWater(50.0, 150.0, -5.0));
        var ground = new WaterGround(new TestGround(-5.0), mask);
        Assert.Equal(-5.0, ground.HeightAt(50.0, 150.0));
    }

    [Fact]
    public void WaterDitchesAtTheSurface()
    {
        var mask = WaterMask.FromJson(MaskJson(new byte[]
        {
            (byte)WaterClass.Water, (byte)WaterClass.Unknown,
            (byte)WaterClass.Unknown, (byte)WaterClass.Land,
        }, 2, 2));

        Assert.True(mask.IsWater(50.0, 150.0, -100.0));
        var ground = new WaterGround(new TestGround(-100.0), mask);
        Assert.Equal(0.0, ground.HeightAt(50.0, 150.0));
    }

    [Fact]
    public void UnknownFallsBackToTheHeightRule()
    {
        var mask = WaterMask.FromJson(MaskJson(new byte[]
        {
            (byte)WaterClass.Unknown, (byte)WaterClass.Unknown,
            (byte)WaterClass.Unknown, (byte)WaterClass.Unknown,
        }, 2, 2));

        Assert.True(mask.IsWater(50.0, 50.0, -5.0));
        Assert.False(mask.IsWater(50.0, 50.0, 5.0));
        var polder = new WaterGround(new TestGround(-5.0), mask);
        Assert.Equal(0.0, polder.HeightAt(50.0, 50.0));
        var hill = new WaterGround(new TestGround(5.0), mask);
        Assert.Equal(5.0, hill.HeightAt(50.0, 50.0));
    }

    [Fact]
    public void EraWaterOverrideWinsOverTheModernMask()
    {
        const string overrides = """
        [{"kind": "water", "name": "Flevoland", "ringLocalMeters": [[0, 0], [20, 0], [20, 20], [0, 20]]}]
        """;
        var mask = WaterMask.FromJson(MaskJson(new byte[]
        {
            (byte)WaterClass.Land, (byte)WaterClass.Land,
            (byte)WaterClass.Land, (byte)WaterClass.Land,
        }, 2, 2, overrides));

        Assert.Equal(WaterClass.Water, mask.ClassAt(10.0, 10.0));
        Assert.True(mask.IsWater(10.0, 10.0, 5.0));
        Assert.False(mask.IsWater(50.0, 50.0, -5.0));
        var ground = new WaterGround(new TestGround(-1.0), mask);
        Assert.Equal(0.0, ground.HeightAt(10.0, 10.0));
    }

    [Fact]
    public void IsWaterForMeshRejectsCoastalZeroMetreEdgeButKeepsInteriorPolder()
    {
        // 3x3 grid: interior centre (150,150) is surrounded by Land; (50,250) is boundary Land.
        var cells = new byte[9];
        Array.Fill(cells, (byte)WaterClass.Land);
        cells[0] = (byte)WaterClass.Unknown; // top-left open sea
        var mask = WaterMask.FromJson(MaskJson(cells, 3, 3));

        Assert.True(mask.IsInteriorLand(150.0, 150.0));
        Assert.False(mask.IsInteriorLand(150.0, 250.0)); // adjacent to top-left/border
        // Interior polder at 0.0 m stays dry land.
        Assert.False(mask.IsWaterForMesh(150.0, 150.0, 0.0));
        // Coastal boundary cell at 0.0 m harbour water is treated as water (no 125 m overhang).
        Assert.True(mask.IsWaterForMesh(150.0, 250.0, 0.0));
        // Genuinely negative polder elevation (-2.0 m) stays dry land even near edge.
        Assert.False(mask.IsWaterForMesh(150.0, 250.0, -2.0));
        // Coastal cell above sea level (+3.0 m) stays dry land.
        Assert.False(mask.IsWaterForMesh(150.0, 250.0, 3.0));
    }
}
