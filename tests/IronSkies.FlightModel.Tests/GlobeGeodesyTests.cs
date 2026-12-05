using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Aircraft;
using IronSkies.Game.World;
using static IronSkies.Game.World.GlobeGeodesy;

public class GlobeGeodesyTests
{
    private static readonly GlobeDatum Datum = new(File.ReadAllBytes(
        Path.Combine(AppContext.BaseDirectory, "geodesy", "egm2008-europe.gz")));

    // PROJ: proj -V +proj=utm +zone=30 +ellps=WGS84 (display precision 0.01 m).
    [Theory]
    [InlineData(0, -3, 500000, 0, 0.99960000, 0, 0.006)]
    [InlineData(49.2, -0.5, 682114.66, 5452697.74, 1.00000743, 1.89300491, 0.006)]
    [InlineData(45.46, 9.19, 1452885.67, 5106850.15, 1.01078272, 8.75396901, 0.006)]
    [InlineData(44.43, 26.1, 2814207.80, 5349810.51, 1.06613371, 21.29681986, 0.006)]
    [InlineData(45, 35, 3479143.85, 5736953.88, 1.11056922, 28.93768471, 0.006)]
    // At the eastern end use PROJ's full coordinate precision (-f %.9f).
    [InlineData(44, 30, 3143300.815067666, 5432351.085580526, 1.08667913, 24.29451745, 0.00002)]
    [InlineData(44, 35, 3538576.395214580, 5628509.409483380, 1.11515324, 28.51031957, 0.00002)]
    [InlineData(34, 40, 4590063.208911613, 4730808.311881287, 1.21265833, 27.59130693, 0.00002)]
    [InlineData(44, 40, 3928362.223395874, 5860187.626017145, 1.14738824, 32.96324349, 0.00002)]
    [InlineData(62, 40, 2621259.582076925, 7627378.137525902, 1.05516299, 39.47150969, 0.00002)]
    public void UtmMatchesProj(double lat, double lon, double east, double north, double k, double gamma,
        double coordinateTolerance)
    {
        var p = Geodetic.FromDegrees(lat, lon);
        var u = GlobeGeodesy.Project(p);
        Assert.InRange(Math.Abs(u.East - east), 0, coordinateTolerance);
        Assert.InRange(Math.Abs(u.North - north), 0, coordinateTolerance);
        Assert.InRange(Math.Abs(u.Scale - k), 0, 1e-8);
        Assert.InRange(Math.Abs(u.Convergence / Degrees - gamma), 0, 2e-8);
        var recovered = Unproject(u.East, u.North);
        Assert.InRange((ToEcef(p) - ToEcef(recovered)).Length, 0, 1e-5);
        Assert.InRange((ToEcef(p) - ToEcef(Unproject(east, north))).Length, 0, 2 * coordinateTolerance);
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
    [InlineData(34, 40, 2000)]
    [InlineData(62, 40, 3000)]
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

    // PROJ cct +proj=vgridshift +grids=us_nga_egm08_25.tif +multiplier=1
    [Theory]
    [InlineData(49.22, -0.37, 47.003313)]
    [InlineData(55.7558, 37.6189, 14.538620)]
    [InlineData(25, -50, -26.218637)]
    [InlineData(72, 50, 2.466031)]
    [InlineData(25 - 1.0 / 24, -50 - 1.0 / 24, -26.473202)]
    [InlineData(72 + 1.0 / 24, 50 + 1.0 / 24, 2.443122)]
    public void GeoidMatchesProjAndUsesPositiveUndulationForEllipsoidalHeight(double lat, double lon, double expected)
    {
        var p = Geodetic.FromDegrees(lat, lon, 123);
        Assert.InRange(Math.Abs(Datum.ToEllipsoidal(p).Height - 123 - expected), 0, 0.0051);
        Assert.InRange(Math.Abs(Datum.OrthometricHeight(FromEcef(ToEcef(Datum.ToEllipsoidal(p)))) - 123), 0, 1e-5);
    }

    [Theory]
    [InlineData(0, 9.7803253359)]
    [InlineData(45, 9.8061977694)]
    [InlineData(90, 9.8321849379)]
    public void GravityMatchesWgs84Reference(double lat, double gravity)
    {
        Assert.Equal(gravity, GlobeDatum.NormalGravity(lat * Degrees, 0), 9);
        double drop = gravity - GlobeDatum.NormalGravity(lat * Degrees, 1000);
        Assert.InRange(drop, 0.00307, 0.00310);
        Assert.Equal(0, GlobeDatum.GeopotentialAltitude(lat * Degrees, 0, 47));
    }

    [Fact]
    public void CoriolisOpposesEarthRotationCrossEarthRelativeVelocity()
    {
        Assert.Equal(new Vec3(0, 0, 0), GlobeDatum.Coriolis(new Vec3(0, 0, 150)));
        Assert.Equal(-0.021876345, GlobeDatum.Coriolis(new Vec3(150, 0, 0)).Y, 13);
    }

    [Fact]
    public void ContactUsesCachedPatchAndKeepsGradeAndCrossfallAtTileEdge()
    {
        double east = 691506.364, north = 5455241.9;
        var source = new GradedSurface();
        var surface = new GlobeContactSurface(east, north, source, Datum);
        GroundContact before = surface.AtGrid(0.5, -0.000001);
        GroundContact again = surface.AtGrid(0.5, -0.000001);
        Assert.Equal(before, again);
        Assert.Equal(4, source.Queries);
        GroundContact after = surface.AtGrid(0.5, 0.000001);
        Assert.InRange((before.Point - after.Point).Length, 0.0000019, 0.0000021);
        var p = Unproject(east, north);
        Frame f = Tangent(p, Project(p).Convergence);
        Assert.InRange(f.ToLocalVector(before.Normal).X, -0.0201, -0.0199);
        Assert.InRange(f.ToLocalVector(before.Normal).Y, -0.0101, -0.0099);
        Assert.InRange(f.ToLocalVector(after.Normal).Y, -0.0151, -0.0149);
        Vec3 wheel = before.Point - before.Normal * 0.1;
        Assert.Equal(0.1, before.DepthAt(wheel), 8);
    }

    private sealed class GradedSurface : IGroundSurface
    {
        internal int Queries { get; private set; }

        public double HeightAt(double eastMeters, double northMeters)
        {
            Queries++;
            return 42 + 0.02 * eastMeters + (northMeters < 0 ? 0.01 : 0.015) * northMeters;
        }
    }
}
