using IronSkies.FlightModel.Math;
using IronSkies.Game.World;
using static IronSkies.Game.World.GlobeGeodesy;

public class GlobeGeodesyTests
{
    // PROJ: proj -V +proj=utm +zone=30 +ellps=WGS84 (display precision 0.01 m).
    [Theory]
    [InlineData(0, -3, 500000, 0, 0.99960000, 0)]
    [InlineData(49.2, -0.5, 682114.66, 5452697.74, 1.00000743, 1.89300491)]
    [InlineData(45.46, 9.19, 1452885.67, 5106850.15, 1.01078272, 8.75396901)]
    [InlineData(44.43, 26.1, 2814207.80, 5349810.51, 1.06613371, 21.29681986)]
    [InlineData(45, 35, 3479143.85, 5736953.88, 1.11056922, 28.93768471)]
    public void UtmMatchesProj(double lat, double lon, double east, double north, double k, double gamma)
    {
        var p = Geodetic.FromDegrees(lat, lon);
        var u = GlobeGeodesy.Project(p);
        Assert.InRange(Math.Abs(u.East - east), 0, 0.006);
        Assert.InRange(Math.Abs(u.North - north), 0, 0.006);
        Assert.InRange(Math.Abs(u.Scale - k), 0, 1e-8);
        Assert.InRange(Math.Abs(u.Convergence / Degrees - gamma), 0, 2e-8);
        var recovered = Unproject(u.East, u.North);
        Assert.InRange((ToEcef(p) - ToEcef(recovered)).Length, 0, 1e-5);
    }

    [Theory]
    [InlineData(0, 0, 10, 6378147, 0, 0)]
    [InlineData(90, 0, 100, 0, 0, 6356852.314245)]
    [InlineData(-35, 180, 9000, -5237799.208599, 0, -3643029.097305)]
    [InlineData(45.46, 9.19, 1234, 4424630.147782, 715841.230030, 4524231.651563)]
    public void EcefAndEnuRoundTrip(double lat, double lon, double height, double x, double y, double z)
    {
        var point = Geodetic.FromDegrees(lat, lon, height);
        var ecef = ToEcef(point);
        Assert.InRange((ecef - new Vec3(x, y, z)).Length, 0, 1e-5);
        Assert.InRange((ToEcef(FromEcef(ecef)) - ecef).Length, 0, 1e-6);
        var frame = Tangent(point);
        Vec3 offset = new(123.4, -905.678, 53);
        Assert.InRange((frame.ToLocal(frame.ToEcef(offset)) - offset).Length, 0, 1e-8);
    }

    [Fact]
    public void TangentGridAxesHaveTheCorrectConvergenceSign()
    {
        var u = GlobeGeodesy.Project(Geodetic.FromDegrees(45.46, 9.19));
        var unit = Anchor(u.East, u.North);
        var exact = ToEcef(Unproject(u.East + 10, u.North + 20, 5));
        Assert.InRange((exact - unit.Place(10, 20, 5)).Length, 0, 0.0001);
    }

    [Theory]
    [InlineData(49.2, -0.5, -10)]
    [InlineData(45.46, 9.19, 8000)]
    [InlineData(52.4, 16.0, 500)]
    [InlineData(-35, -32, 1200)]
    public void GridSurfaceMatchesDirectProjectionAndConvergence(double latitude, double longitude, double height)
    {
        var point = Geodetic.FromDegrees(latitude, longitude, height);
        var grid = Project(point);
        var surface = GridSurface(grid.East, grid.North);
        var reference = Tangent(point, grid.Convergence);
        Assert.InRange((surface.Origin + surface.Up * height - reference.Origin).Length, 0, 1e-5);
        Assert.InRange((surface.East - reference.East).Length, 0, 1e-12);
        Assert.InRange((surface.North - reference.North).Length, 0, 1e-12);
    }
}
