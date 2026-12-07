using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;
using IronSkies.Game.World;
using static IronSkies.Game.World.GlobeGeodesy;

namespace IronSkies.FlightModel.Tests;

public class StructuresFlightPathTests
{
    private const double EuropeOriginEasting = 691506.364;
    private const double EuropeOriginNorthing = 5455241.9;

    private static readonly GlobeDatum Datum = new(File.ReadAllBytes(
        Path.Combine(AppContext.BaseDirectory, "geodesy", "egm2008-europe.gz")));

    [Fact]
    public void CreateRejectsDegenerateOrShortPaths()
    {
        Assert.Throws<ArgumentException>(() =>
            StructuresFlightPath.Create("single", [(0.0, 0.0)]));
        Assert.Throws<ArgumentException>(() =>
            StructuresFlightPath.Create("short", [(0.0, 0.0), (50.0, 0.0)]));
    }

    [Fact]
    public void SampleInterpolatesAcrossSegmentsAndClamps()
    {
        var path = StructuresFlightPath.Create(
            "dogleg",
            [(0.0, 0.0), (0.0, 1000.0), (1000.0, 1000.0)]);

        Assert.Equal(2000.0, path.Length, 9);

        var s0 = path.Sample(-50.0);
        Assert.Equal(0.0, s0.East, 9);
        Assert.Equal(0.0, s0.North, 9);
        Assert.Equal(0.0, s0.HeadingRad, 9);

        var s1 = path.Sample(500.0);
        Assert.Equal(0.0, s1.East, 9);
        Assert.Equal(500.0, s1.North, 9);
        Assert.Equal(0.0, s1.HeadingRad, 9);

        var s2 = path.Sample(1500.0);
        Assert.Equal(500.0, s2.East, 9);
        Assert.Equal(1000.0, s2.North, 9);
        Assert.Equal(DeterministicMath.HalfPi, s2.HeadingRad, 9);

        var sEnd = path.Sample(5000.0);
        Assert.Equal(1000.0, sEnd.East, 9);
        Assert.Equal(1000.0, sEnd.North, 9);
    }

    [Fact]
    public void StepFixedAglTracksTerrainSmoothlyAndClampsPitch()
    {
        var path = StructuresFlightPath.Create(
            "hill",
            [(0.0, 0.0), (16_000.0, 0.0)]);
        const double speed = 130.0;
        const double agl = 150.0;
        const double dt = 1.0 / 240.0;

        // Sharp 500 m cliff at east = 100 m tests upward smoothing and pitch clamp.
        double Ground(double east, double _) => east < 100.0 ? 20.0 : 520.0;

        var start = StructuresFlightPath.StartFixedAgl(path, speed, agl, Ground(0.0, 0.0));
        Assert.Equal(170.0, start.Altitude, 9);
        Assert.Equal(speed, start.VelocityEnu.Length, 9);

        double distance = 0.0;
        double altitude = start.Altitude;
        double maxPitchUp = 0.0;
        for (int i = 0; i < 2400; i++)
        {
            var step = StructuresFlightPath.StepFixedAgl(
                path, distance, altitude, speed, agl, dt, 1.0, Ground);
            distance = step.Distance;
            altitude = step.Altitude;

            Vec3 forward = step.Orientation.Rotate(Vec3.UnitX);
            double sinPitch = forward.Z;
            double pitch = DeterministicMath.Atan2(
                sinPitch,
                DeterministicMath.Sqrt(forward.X * forward.X + forward.Y * forward.Y));
            maxPitchUp = DeterministicMath.Max(maxPitchUp, pitch);

            Assert.InRange(step.VelocityEnu.Length, speed - 1e-9, speed + 1e-9);
            Assert.InRange(pitch, -StructuresFlightPath.MaxPitchRadians - 1e-9,
                StructuresFlightPath.MaxPitchRadians + 1e-9);
        }

        Assert.True(maxPitchUp > 0.139);
        // After ~10 s over the 520 m plateau, altitude converges to 520 + 150 = 670 m.
        Assert.InRange(altitude, 669.9, 670.1);
    }

    [Fact]
    public void GlobeScaleAndHeadingMatchEcefMotionAtAthens()
    {
        // Athens centre in local extended EPSG:32630 metres (~2,174 km east).
        var path = StructuresFlightPath.Create(
            "athens_pass",
            [(2_162_600.0, -888_200.0), (2_175_400.0, -897_800.0)]);
        const double speed = 130.0;
        const double agl = 150.0;
        const double dt = 1.0 / 240.0;
        const double groundMsl = 80.0;

        var start = StructuresFlightPath.StartFixedAgl(path, speed, agl, groundMsl);
        double distance = 0.0;
        double altitude = start.Altitude;
        Vec3 prevEcef = ToEcef(Datum.ToEllipsoidal(Unproject(
            EuropeOriginEasting + start.East,
            EuropeOriginNorthing + start.North,
            start.Altitude)));

        for (int i = 0; i < 240; i++)
        {
            var cur = path.Sample(distance);
            Utm utm = Project(Unproject(
                EuropeOriginEasting + cur.East,
                EuropeOriginNorthing + cur.North));

            var step = StructuresFlightPath.StepFixedAgl(
                path, distance, altitude, speed, agl, dt, utm.Scale, (_, _) => groundMsl);
            distance = step.Distance;
            altitude = step.Altitude;

            Geodetic ell = Datum.ToEllipsoidal(Unproject(
                EuropeOriginEasting + step.East,
                EuropeOriginNorthing + step.North,
                step.Altitude));
            Vec3 nextEcef = ToEcef(ell);
            Vec3 displacement = nextEcef - prevEcef;
            double physicalSpeed = displacement.Length / dt;
            Assert.InRange(physicalSpeed, speed - 0.05, speed + 0.05);

            // Grid heading in Tangent(ell, Project(ell).Convergence) aligns with ECEF displacement.
            Utm nextUtm = Project(ell);
            Frame gridFrame = Tangent(ell, nextUtm.Convergence);
            Vec3 expectedDir = gridFrame.ToEcefVector(step.Orientation.Rotate(Vec3.UnitX));
            double alignment = displacement.NormalizedOrZero().Dot(expectedDir.NormalizedOrZero());
            Assert.InRange(alignment, 0.99999, 1.000001);

            // Orthometric height round-trip stays locked at ground + AGL.
            double msl = Datum.OrthometricHeight(FromEcef(nextEcef));
            Assert.InRange(msl, groundMsl + agl - 1e-4, groundMsl + agl + 1e-4);

            prevEcef = nextEcef;
        }
    }
}
