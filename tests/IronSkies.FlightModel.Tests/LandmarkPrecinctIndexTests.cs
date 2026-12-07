using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Tests;

public class LandmarkPrecinctIndexTests
{
    [Fact]
    public void Add_AcceptsMultiKilometreBridgeAndWallCircuits()
    {
        var index = new LandmarkPrecinctIndex();

        // ~2,467 m span (such as Forth Bridge) rotated diagonally across multiple 512 m cells.
        Assert.True(index.Add(new[]
        {
            (0.0, 0.0), (1800.0, 1700.0), (1770.0, 1730.0), (-30.0, 30.0),
        }));

        // ~5,500 m wall circuit (within MaxSpanMeters).
        Assert.True(index.Add(new[]
        {
            (10_000.0, 10_000.0), (15_500.0, 10_000.0),
            (15_500.0, 14_200.0), (10_000.0, 14_200.0),
        }));

        Assert.Equal(2, index.Count);
        Assert.True(index.Contains(900.0, 865.0));
        Assert.False(index.Contains(900.0, 950.0));
        Assert.True(index.Contains(12_750.0, 12_100.0));
        Assert.False(index.Contains(16_000.0, 12_100.0));
    }

    [Fact]
    public void Add_RejectsOversizedNonFiniteZeroAreaAndShortRings()
    {
        var index = new LandmarkPrecinctIndex();

        Assert.False(index.Add(null!));
        Assert.False(index.Add(new[] { (0.0, 0.0), (10.0, 0.0) }));
        Assert.False(index.Add(new[] { (0.0, 0.0), (1.0, 1.0), (2.0, 2.0) }));
        Assert.False(index.Add(new[] { (0.0, 0.0), (double.NaN, 0.0), (0.0, 10.0) }));
        Assert.False(index.Add(new[] { (0.0, 0.0), (double.PositiveInfinity, 0.0), (0.0, 10.0) }));

        // Exceeds MaxSpanMeters (16,000 m) along easting or northing.
        Assert.False(index.Add(new[]
        {
            (0.0, 0.0), (LandmarkPrecinctIndex.MaxSpanMeters + 1.0, 0.0),
            (LandmarkPrecinctIndex.MaxSpanMeters + 1.0, 100.0), (0.0, 100.0),
        }));
        Assert.False(index.Add(new[]
        {
            (0.0, 0.0), (100.0, 0.0),
            (100.0, LandmarkPrecinctIndex.MaxSpanMeters + 1.0),
            (0.0, LandmarkPrecinctIndex.MaxSpanMeters + 1.0),
        }));

        // Exceeds MaxCoordMeters (guards Cell() against int overflow).
        Assert.False(index.Add(new[]
        {
            (LandmarkPrecinctIndex.MaxCoordMeters + 10.0, 0.0),
            (LandmarkPrecinctIndex.MaxCoordMeters + 20.0, 0.0),
            (LandmarkPrecinctIndex.MaxCoordMeters + 20.0, 10.0),
        }));

        Assert.Equal(0, index.Count);
        Assert.False(index.Contains(double.NaN, 0.0));
        Assert.False(index.Contains(LandmarkPrecinctIndex.MaxCoordMeters + 10.0, 0.0));
    }

    [Fact]
    public void ContainsAndFootprintCentre_HandleConcavePolygonAndCellBoundaries()
    {
        var index = new LandmarkPrecinctIndex();
        Assert.True(index.Add(new[]
        {
            (-530.0, -12.0), (-499.0, -12.0), (-499.0, 10.0),
            (-510.0, 10.0), (-510.0, 40.0), (-530.0, 40.0),
        }));

        // Across 512 m cell boundary inside the concave notch arm, and outside in the notch.
        Assert.True(index.Contains(-512.1, 26.0));
        Assert.True(index.Contains(-511.9, 26.0));
        Assert.True(index.Contains(-502.0, 0.0));
        Assert.False(index.Contains(-502.0, 26.0));

        float[] footprint = { -9, -9, 8, -9, 8, 8, -9, 8 };
        Assert.True(index.ContainsFootprintCentre(footprint, 4, -512.0, 0.0));
        Assert.False(index.ContainsFootprintCentre(footprint, 4, -502.0, 26.0));
    }
}
