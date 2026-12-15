using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Tests;

/// <summary>Spec 0042: hysteresis bounds for keeping streamed detail preload tiles during turns.</summary>
public sealed class DetailPreloadPolicyTests
{
    private const double HalfExtent = 2_000_000.0;
    private const double Stride = 64_000.0;

    [Fact]
    public void KeepsNorthPreloadBandAcrossHeadingReversalWithinHysteresisMargin()
    {
        // Focus tile (36, 28): west = -2e6 + 36*64000 = 304000, north = 2e6 - 28*64000 = 208000.
        double tileWest = -HalfExtent + 36 * Stride;
        double tileNorth = HalfExtent - 28 * Stride;
        double east = tileWest + 32_000.0;
        // 10 km south of the north edge: outside 8 km preload trigger, inside 12 km eviction margin.
        double north = tileNorth - 10_000.0;

        for (int tx = 35; tx <= 37; tx++)
        {
            Assert.True(DetailPreloadPolicy.ShouldKeepPreloadTile(
                tx, 26, 36, 28, east, north, HalfExtent, Stride));
        }

        // Row 25 (dx/dy beyond immediate preload band) or opposite side (> 12 km away) is evicted.
        Assert.False(DetailPreloadPolicy.ShouldKeepPreloadTile(
            36, 30, 36, 28, east, north, HalfExtent, Stride));
        Assert.False(DetailPreloadPolicy.ShouldKeepPreloadTile(
            36, 25, 36, 28, east, north, HalfExtent, Stride));
    }

    [Fact]
    public void EvictsPreloadBandOnceAircraftFliesPastEvictMargin()
    {
        double tileWest = -HalfExtent + 36 * Stride;
        double tileNorth = HalfExtent - 28 * Stride;
        double east = tileWest + 32_000.0;
        double beyondHysteresisNorth = tileNorth - 12_001.0;

        for (int tx = 35; tx <= 37; tx++)
        {
            Assert.False(DetailPreloadPolicy.ShouldKeepPreloadTile(
                tx, 26, 36, 28, east, beyondHysteresisNorth, HalfExtent, Stride));
        }
    }

    [Fact]
    public void UnsetFocusNeverKeepsPreloadTiles()
    {
        Assert.False(DetailPreloadPolicy.ShouldKeepPreloadTile(
            36, 26, -1, -1, 0.0, 0.0, HalfExtent, Stride));
    }
}
