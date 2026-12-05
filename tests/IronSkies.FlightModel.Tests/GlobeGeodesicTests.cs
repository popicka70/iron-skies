using IronSkies.Game.World;
using static IronSkies.Game.World.GlobeGeodesy;

namespace IronSkies.FlightModel.Tests;

public sealed class GlobeGeodesicTests
{
    // PROJ: geod +ellps=WGS84 -I -f %.13f -F %.9f
    // PROJ prints a back azimuth in column two; convert it to forward here.
    [Theory]
    [InlineData(49.223, -0.370, 45.46, 9.19, 116.4915725406964, -56.4666386792446, 833937.556504873)]
    [InlineData(49.2, -0.5, 44.43, 26.1, 94.5937776083079, -65.8298611597097, 2086205.688553550)]
    [InlineData(-41.32, 174.81, 40.96, -5.50, 161.0676699861602, -161.1748048767529, 19959679.267353822)]
    [InlineData(0, 0, 0, 179.75, 24.4899904119817, -24.4899904119817, 19998162.825456288)]
    [InlineData(10, 20, -10, -160, 0, 0, 20003931.458625447)]
    [InlineData(2, 10, -1.9999, -170.0001, 0.0095059786375, -0.0095059780620, 20003920.400139742)]
    [InlineData(89, 0, 89, 90, 45.0043635416695, -45.0043635416695, 157954.968632004)]
    [InlineData(49.223, -0.370, 49.22301, -0.3699, 81.3194679395450, -98.6804563347198, 7.368864057)]
    [InlineData(30, 0, -30, 179.75, 28.5719667859921, -28.5719667859921, 19998162.825456288)]
    [InlineData(-30, 0, 30, 179.75, 151.4280332140079, -151.4280332140079, 19998162.825456288)]
    [InlineData(0, 179.9999, 0, -179.9999, 90, -90, 22.263898159)]
    [InlineData(90, 18, 48, 9, -171, 0, 4683538.133823032)]
    [InlineData(89.9999, 125, 89.9998, 122, -174.0081965992127, 2.9918034007964, 11.199970658)]
    [InlineData(0.1, 0, -0.1, 179.9999, 0.0095018078202, -0.0095018078202, 20003931.457702395)]
    [InlineData(38.1, 0.1, 38.1000005, 0.100001, 57.6770010894352, -122.3229982935289, 0.103796628)]
    public void InverseAndDirectAgreeWithProj(
        double lat1, double lon1, double lat2, double lon2, double azi1, double back2, double metres)
    {
        Geodetic from = new(lat1 * Degrees, lon1 * Degrees, 1400);
        Geodetic to = new(lat2 * Degrees, lon2 * Degrees, 2000);
        var inverse = GlobeGeodesic.Inverse(from, to);
        Assert.InRange(inverse.Metres, metres - 0.001, metres + 0.001);
        Angle(azi1 * Degrees, inverse.InitialAzimuth);
        Angle((back2 + 180) * Degrees, inverse.FinalAzimuth);

        var direct = GlobeGeodesic.Direct(from, azi1 * Degrees, metres);
        Angle(to.Latitude, direct.Point.Latitude, 1e-10);
        Angle(to.Longitude, direct.Point.Longitude, 1e-10);
        Angle((back2 + 180) * Degrees, direct.FinalAzimuth);
        Assert.Equal(from.Height, direct.Point.Height);
    }

    [Fact]
    public void SameHorizontalPositionHasZeroDistance()
    {
        Geodetic from = new(0.5, System.Math.PI, 0), to = new(0.5, -System.Math.PI, 999);
        Assert.Equal(0, GlobeGeodesic.Inverse(from, to).Metres);
    }

    private static void Angle(double expected, double actual, double tolerance = 1e-9)
    {
        double error = GlobeGeodesic.Wrap(actual - expected);
        Assert.True(System.Math.Abs(error) <= tolerance, $"Expected {expected:R}, got {actual:R} (error {error:R})");
    }
}
