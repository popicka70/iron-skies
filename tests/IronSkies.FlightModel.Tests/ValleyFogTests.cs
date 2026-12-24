using IronSkies.FlightModel.Atmosphere;
using IronSkies.Game.World;
using IronSkies.FlightModel.Math;
using Xunit;

namespace IronSkies.FlightModel.Tests;

/// <summary>Spec 0086 step 6: fog lies on the valley floor.</summary>
public sealed class ValleyFogTests
{
    private static readonly ValleyFloorMap Floors = ValleyFloorMap.Parse(
        File.ReadAllBytes(Path.Combine(ShippedWeather.Root, "catalog", "valley-floors.gz")));

    private static Vec3 Grid(double lat, double lon)
    {
        GlobeGeodesy.Utm utm = GlobeGeodesy.Project(new GlobeGeodesy.Geodetic(lat * GlobeGeodesy.Degrees, lon * GlobeGeodesy.Degrees, 0.0));
        return new Vec3(utm.East, utm.North, 0.0);
    }

    private static CloudFieldModel Fog(double cover, ValleyFloorMap? floors) => new(
        new WeatherPreset("fog-test", 1.0, 250.0, 0.143, 500.0, 0.2, 200.0, 0.02,
            cloudLayers: [new CloudLayerSpec(0.0, 150.0, cover, detail: new CloudLayerDetail(CloudType.Fog))]),
        CloudFieldModelTests.Catalog, 9UL, CloudFieldModelTests.ToGeodetic, floors);

    [Theory]
    [InlineData(47.27, 11.39, 574.0)] // Innsbruck
    [InlineData(45.19, 5.72, 212.0)]  // Grenoble
    [InlineData(46.23, 7.36, 490.0)]  // Sion
    [InlineData(50.36, 7.60, 65.0)]   // Koblenz
    [InlineData(48.14, 11.57, 515.0)] // Munich
    [InlineData(51.30, 0.50, 5.0)]    // Kent
    [InlineData(50.00, -4.00, 0.0)]   // the Channel
    public void FloorsAreThoseOfTheRealValleys(double lat, double lon, double heightM)
    {
        Vec3 at = Grid(lat, lon);
        Assert.InRange(Floors.At(at.X, at.Y, out _), heightM - 20.0, heightM + 20.0);
    }

    [Fact]
    public void FogFillsTheValleyAndLeavesTheMountains()
    {
        CloudFieldModel field = Fog(0.95, Floors);
        Vec3 town = Grid(47.265, 11.39);
        int filled = 0;
        for (int i = 0; i < 40; i++)
        {
            // Up the valley of the Inn, about 10 km.
            double east = town.X + (i - 20) * 250.0, north = town.Y;
            double floor = Floors.At(east, north, out _);
            filled += field.ExtinctionAt(new Vec3(east, north, floor + 60.0), 0.0) > 0.0 ? 1 : 0;
            Assert.Equal(0.0, field.ExtinctionAt(new Vec3(east, north, floor + 400.0), 0.0));
            Assert.Equal(0.0, field.ExtinctionAt(new Vec3(east, north, 60.0), 0.0));
        }

        Assert.InRange(filled, 25, 40);

        // An observer in the town sees neither a ridge nor the other end of the valley; above the fog both.
        Vec3 far = town + new Vec3(4_000.0, 0.0, 640.0);
        Assert.True(field.OpticalDepth(town + new Vec3(0.0, 0.0, 640.0), far, 0.0) > 5.0);
        Assert.Equal(0.0, field.OpticalDepth(town + new Vec3(0.0, 0.0, 1_200.0), far + new Vec3(0.0, 0.0, 600.0), 0.0));
    }

    [Fact]
    public void AtTheSeaNothingChanges()
    {
        CloudFieldModel with = Fog(0.6, Floors), without = Fog(0.6, null);
        Vec3 sea = Grid(50.0, -4.0);
        for (int i = 0; i < 200; i++)
        {
            var point = new Vec3(sea.X + i * 170.0, sea.Y + i * 90.0, 50.0);
            Assert.Equal(without.ExtinctionAt(point, 60.0), with.ExtinctionAt(point, 60.0));
        }
    }

    [Fact]
    public void AllQueriesAgreeAndDoNotAllocate()
    {
        CloudFieldModel field = Fog(0.7, Floors);
        Vec3 town = Grid(46.23, 7.36);
        Span<CloudColumnLayer> column = stackalloc CloudColumnLayer[CloudFieldModel.MaxColumnLayers];
        for (int i = 0; i < 400; i++)
        {
            double east = town.X + i % 20 * 900.0, north = town.Y + i / 20 * 900.0;
            int count = field.SampleColumn(east, north, 30.0, column);
            double middle = count > 0 ? 0.5 * (column[0].BaseM + column[0].TopM) : Floors.At(east, north, out _) + 60.0;
            Assert.Equal(count > 0, field.ExtinctionAt(new Vec3(east, north, middle), 30.0) > 0.0);
        }

        double sink = 0.0;
        Assert.Equal(0L, AllocationProbe.MinAllocatedBytes(
            () => sink += field.OpticalDepth(town, town + new Vec3(9_000.0, 500.0, 800.0), 30.0)));
    }

    [Fact]
    public void DamagedDataIsRefused() =>
        Assert.ThrowsAny<InvalidDataException>(() => ValleyFloorMap.Parse([1, 2, 3, 4]));
}
