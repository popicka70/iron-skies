using IronSkies.Game.World;
using Xunit;

namespace IronSkies.FlightModel.Tests;

public sealed class ForestCanopyTests
{
    private const double EuropeHalfM = 2_000_000.0;

    [Fact]
    public void AbsentManifestOrMissingEastKeyStaysOff()
    {
        Assert.False(ForestCanopyManifest.Parse(null).HasEast);
        Assert.False(ForestCanopyManifest.Parse("").HasEast);
        Assert.False(ForestCanopyManifest.Parse("{}").HasEast);
        Assert.False(ForestCanopyManifest.Parse("not-json").HasEast);

        const string legacyJson = """
            {
              "format": 1,
              "canopyFile": "canopy.png.bin",
              "canopyRect": [-2000000.0, -2000000.0, 4000000.0, 4000000.0]
            }
            """;
        ForestCanopyManifest legacy = ForestCanopyManifest.Parse(legacyJson);
        Assert.Equal("canopy.png.bin", legacy.CanopyFile);
        Assert.False(legacy.HasEast);
        Assert.False(legacy.ShouldLoadEast(isGlobe: false));
        Assert.False(legacy.ShouldLoadEast(isGlobe: true));
    }

    [Fact]
    public void EastCanopyPageLoadsOnlyUnderGlobe()
    {
        const string extendedJson = """
            {
              "format": 1,
              "canopyFile": "canopy.png.bin",
              "canopyRect": [-2000000.0, -2000000.0, 4000000.0, 4000000.0],
              "canopyEastFile": "canopy_east.png.bin",
              "canopyEastRect": [2000000.0, -2000000.0, 2000000.0, 4000000.0]
            }
            """;
        ForestCanopyManifest manifest = ForestCanopyManifest.Parse(extendedJson);
        Assert.True(manifest.HasEast);
        Assert.False(manifest.ShouldLoadEast(isGlobe: false));
        Assert.True(manifest.ShouldLoadEast(isGlobe: true));
        Assert.Equal("canopy_east.png.bin", manifest.CanopyEastFile);
        Assert.Equal(new ForestCanopyRect(2_000_000, -2_000_000, 2_000_000, 4_000_000),
            manifest.CanopyEastRect);
    }

    [Fact]
    public void InvalidOrEmptyEastRectIsTreatedAsAbsent()
    {
        const string badJson = """
            {
              "canopyEastFile": "canopy_east.png.bin",
              "canopyEastRect": [2000000.0, -2000000.0, 0.0, 4000000.0]
            }
            """;
        ForestCanopyManifest manifest = ForestCanopyManifest.Parse(badJson);
        Assert.False(manifest.HasEast);
        Assert.Null(manifest.CanopyEastFile);
        Assert.Null(manifest.CanopyEastRect);
    }

    [Fact]
    public void PageSelectionHandlesWestEastSeamAndOutOfBounds()
    {
        const string extendedJson = """
            {
              "canopyFile": "canopy.png.bin",
              "canopyRect": [-2000000.0, -2000000.0, 4000000.0, 4000000.0],
              "canopyEastFile": "canopy_east.png.bin",
              "canopyEastRect": [2000000.0, -2000000.0, 2000000.0, 4000000.0]
            }
            """;
        ForestCanopyManifest manifest = ForestCanopyManifest.Parse(extendedJson);

        // Normandy (inside main square) -> page 0
        int page = manifest.SelectPage(0.0, 0.0, EuropeHalfM, isGlobe: true, out double u, out double v);
        Assert.Equal(0, page);
        Assert.Equal(0.5, u, 6);
        Assert.Equal(0.5, v, 6);

        // Seam at east = +2,000,000 m -> main right edge u=1.0; +1 m east -> east page u≈0
        Assert.Equal(0, manifest.SelectPage(2_000_000.0, 0.0, EuropeHalfM, isGlobe: true, out double uSeam, out _));
        Assert.Equal(1.0, uSeam, 6);
        Assert.Equal(1, manifest.SelectPage(2_000_001.0, 0.0, EuropeHalfM, isGlobe: true, out double uEastSeam, out double vEastSeam));
        Assert.InRange(uEastSeam, 0.0, 1e-5);
        Assert.Equal(0.5, vEastSeam, 6);

        // Kyiv outskirts (E=2,155,026, N=691,476) -> east page under globe, absent in flat
        Assert.Equal(-1, manifest.SelectPage(2_155_026.0, 691_476.0, EuropeHalfM, isGlobe: false, out _, out _));
        Assert.Equal(1, manifest.SelectPage(2_155_026.0, 691_476.0, EuropeHalfM, isGlobe: true, out double uKyiv, out double vKyiv));
        Assert.Equal((2_155_026.0 - 2_000_000.0) / 2_000_000.0, uKyiv, 6);
        Assert.Equal((2_000_000.0 - 691_476.0) / 4_000_000.0, vKyiv, 6);

        // Odessa (E=2,381,400, N=274,100) -> east page under globe
        Assert.Equal(1, manifest.SelectPage(2_381_400.0, 274_100.0, EuropeHalfM, isGlobe: true, out double uOdessa, out double vOdessa));
        Assert.Equal((2_381_400.0 - 2_000_000.0) / 2_000_000.0, uOdessa, 6);
        Assert.Equal((2_000_000.0 - 274_100.0) / 4_000_000.0, vOdessa, 6);

        // Beyond +4,000 km -> outside all pages (-1, no border clamping smear)
        Assert.Equal(-1, manifest.SelectPage(4_500_000.0, 0.0, EuropeHalfM, isGlobe: true, out _, out _));
    }

    [Fact]
    public void ShaderRectMatchesRenderOriginRebase()
    {
        var eastRect = new ForestCanopyRect(2_000_000.0, -2_000_000.0, 2_000_000.0, 4_000_000.0);
        // Render origin near Kyiv (E=2,156,000, N=692,000)
        (float rx, float ry, float rw, float rh) = eastRect.ToShaderRect(2_156_000.0, 692_000.0);
        // source_pos for Kyiv = (east - originE, -north + originN)
        double srcX = 2_155_026.0 - 2_156_000.0;
        double srcZ = -691_476.0 + 692_000.0;
        double shaderU = (srcX - rx) / rw;
        double shaderV = (srcZ - ry) / rh;
        Assert.True(eastRect.TrySampleUv(2_155_026.0, 691_476.0, out double expectedU, out double expectedV));
        Assert.Equal(expectedU, shaderU, 6);
        Assert.Equal(expectedV, shaderV, 6);
    }

    [Fact]
    public void ExtendedZone30TileAddressingHasNoCollisionsBeyondX125()
    {
        // Verify Kyiv (134,43), Odessa (148,17), eastern Ukraine (203,80) alongside west (-27,-90)
        Assert.Equal(134, ForestTileAddressing.TileIndex(2_155_026.0));
        Assert.Equal(43, ForestTileAddressing.TileIndex(691_476.0));
        Assert.Equal(148, ForestTileAddressing.TileIndex(2_381_400.0));
        Assert.Equal(17, ForestTileAddressing.TileIndex(274_100.0));
        Assert.Equal(203, ForestTileAddressing.TileIndex(3_263_000.0));

        var keys = new System.Collections.Generic.HashSet<int>();
        for (int y = -100; y <= 140; y++)
        {
            for (int x = -50; x <= 250; x++)
            {
                Assert.True(keys.Add(ForestTileAddressing.TileKey(x, y)));
                int slot = ForestTileAddressing.CanopySlot(x, y);
                Assert.InRange(slot, 0, 8);
            }
        }
    }
}
