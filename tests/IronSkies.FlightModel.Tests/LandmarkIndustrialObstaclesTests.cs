using System;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.World;
using Xunit;

namespace IronSkies.FlightModel.Tests;

public sealed class LandmarkIndustrialObstaclesTests
{
    private sealed class FlatGround : IGroundSurface
    {
        public double HeightAt(double eastMeters, double northMeters) => 120.0;
    }

    private static LandmarkDefinition MakeWorks(string style, double width = 800.0, double depth = 450.0,
        double height = 14.0, int chimneys = 4, double? chimneyMeters = 52.0) => new()
    {
        Key = 0xF000_0000_1234_5678UL ^ (ulong)style.GetHashCode(StringComparison.Ordinal),
        Id = $"test-{style}",
        Kind = "works",
        Style = style,
        HeightMeters = height,
        Chimneys = chimneys,
        ChimneyMeters = chimneyMeters,
        CentreEast = 1000.0,
        CentreNorth = 2000.0,
        Ring = new[]
        {
            1000.0 - width * 0.5, 2000.0 - depth * 0.5,
            1000.0 + width * 0.5, 2000.0 - depth * 0.5,
            1000.0 + width * 0.5, 2000.0 + depth * 0.5,
            1000.0 - width * 0.5, 2000.0 + depth * 0.5,
        },
    };

    [Theory]
    [InlineData("refinery", 15, 38.0, 52.0)]
    [InlineData("synthetic_fuel", 12, 78.0, null)]
    [InlineData("steelworks", 10, 50.0, 52.0)]
    [InlineData("aircraft_factory", 6, 45.0, 52.0)]
    [InlineData("shipyard", 6, 45.0, 52.0)]
    [InlineData("chemical_works", 10, 50.0, 52.0)]
    [InlineData("colliery", 5, 50.0, 52.0)]
    [InlineData("power_station", 3, 50.0, 52.0)]
    [InlineData("hydro_power", 1, 16.0, null)]
    public void SpecializedIndustrialWorks_ProduceGroundedDeterministicObstacles(
        string style, int minBoxes, double minPeakAboveGround, double? chimneyMeters)
    {
        var ground = new FlatGround();
        LandmarkDefinition def = MakeWorks(style, chimneyMeters: chimneyMeters);

        ObstacleBox[] first = LandmarkObstacles.Build(def, ground);
        ObstacleBox[] second = LandmarkObstacles.Build(def, ground);

        Assert.True(first.Length >= minBoxes, $"Style '{style}' produced only {first.Length} obstacle boxes (expected >= {minBoxes}).");
        Assert.Equal(first.Length, second.Length);

        double maxTop = double.MinValue;
        for (int i = 0; i < first.Length; i++)
        {
            ObstacleBox b = first[i];
            Assert.Equal(b.CentreEast, second[i].CentreEast);
            Assert.Equal(b.CentreNorth, second[i].CentreNorth);
            Assert.Equal(b.TopZ, second[i].TopZ);
            Assert.True(double.IsFinite(b.CentreEast) && double.IsFinite(b.CentreNorth));
            Assert.True(b.HalfLength > 0.0 && b.HalfWidth > 0.0);
            Assert.True(b.BaseZ < 120.0 && b.TopZ > 120.0);
            if (b.TopZ > maxTop) maxTop = b.TopZ;
        }

        Assert.True(maxTop - 120.0 >= minPeakAboveGround,
            $"Style '{style}' max height above ground was {maxTop - 120.0:F1} m (expected >= {minPeakAboveGround:F1} m).");
    }
}
