using System;
using System.IO;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;
using IronSkies.Game.World;
using static IronSkies.Game.World.GlobeGeodesy;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Spec 0021 frame-aware wind and Dryden gust transformation in round-Earth mode:
/// true-north meteorological wind orientation vs UTM grid convergence, curved-earth
/// tangent frame drift alignment, body-relative gust axes, zero heap allocations
/// (<see cref="AllocationProbe"/>), and calm/flat byte-identity invariance.
/// </summary>
public sealed class GlobeWindTests
{
    private const double Dt = 1.0 / 240.0;

    private static readonly GlobeDatum Datum = new(File.ReadAllBytes(
        Path.Combine(AppContext.BaseDirectory, "geodesy", "egm2008-europe.gz")));

    private sealed class ConstantCurvedGround : ICurvedGroundSurface
    {
        private readonly double _heightMsl;

        public ConstantCurvedGround(double heightMsl = 0.0) => _heightMsl = heightMsl;

        public Frame IntegrationFrame { get; set; }

        public GroundContact ContactAt(Vec3 point)
        {
            Vec3 ecef = IntegrationFrame.ToEcef(point);
            Geodetic geo = FromEcef(ecef);
            Geodetic surfaceGeo = Datum.ToEllipsoidal(geo with { Height = _heightMsl });
            Vec3 surfaceEcef = ToEcef(surfaceGeo);
            var (s, c) = SinCos(geo.Latitude);
            var (sl, cl) = SinCos(geo.Longitude);
            Vec3 normalEcef = new(c * cl, c * sl, s);
            return new GroundContact(
                IntegrationFrame.ToLocal(surfaceEcef),
                IntegrationFrame.ToLocalVector(normalEcef));
        }

        public double HeightAt(double eastMeters, double northMeters) =>
            ContactAt(new Vec3(eastMeters, northMeters, 0.0)).Point.Z;
    }

    [Fact]
    public void TrueEnuToFrame_ZeroConvergence_PreservesVector()
    {
        Geodetic meridian = Geodetic.FromDegrees(49.0, -3.0, 1500.0);
        Utm utm = Project(meridian);
        Assert.InRange(DeterministicMath.Abs(utm.Convergence), 0.0, 1e-12);

        Frame localFrame = Tangent(meridian, utm.Convergence);
        var windTrue = new Vec3(12.5, -7.25, 0.0);
        Vec3 windLocal = GlobeWindMapping.TrueEnuToFrame(windTrue, meridian, localFrame);

        Assert.Equal(windTrue.X, windLocal.X, 12);
        Assert.Equal(windTrue.Y, windLocal.Y, 12);
        Assert.Equal(windTrue.Z, windLocal.Z, 12);
    }

    [Theory]
    [InlineData(49.223, -0.370)]   // Normandy (~+2.0 deg convergence)
    [InlineData(50.080, 14.420)]   // Prague (~+13.4 deg convergence)
    [InlineData(44.430, 26.100)]   // Bucharest (~+20.9 deg convergence)
    [InlineData(51.730, 36.190)]   // Kursk (~+32.0 deg convergence)
    public void TrueEnuToFrame_NonZeroConvergence_MatchesExplicitRotationAndEcefAlignment(
        double latDeg, double lonDeg)
    {
        Geodetic geo = Geodetic.FromDegrees(latDeg, lonDeg, 2000.0);
        Utm utm = Project(geo);
        Assert.True(DeterministicMath.Abs(utm.Convergence) > 0.01,
            $"expected non-zero convergence at ({latDeg}, {lonDeg})");

        Frame trueFrame = Tangent(geo, 0.0);
        Frame gridFrame = Tangent(geo, utm.Convergence);
        var preset = new WeatherPreset("test", 12.0, 240.0, 1.0 / 7.0, 300.0, 0.0, 100.0, 0.0);
        Vec3 windTrue = preset.WindAt(2000.0);

        Vec3 fromFrame = GlobeWindMapping.TrueEnuToFrame(windTrue, geo, gridFrame);
        Vec3 fromAngle = GlobeWindMapping.TrueEnuToGridEnu(windTrue, utm.Convergence);

        Assert.Equal(fromAngle.X, fromFrame.X, 11);
        Assert.Equal(fromAngle.Y, fromFrame.Y, 11);
        Assert.Equal(fromAngle.Z, fromFrame.Z, 11);

        // Transforming back to ECEF must reconstruct the exact true-ENU ECEF vector.
        Vec3 expectedEcef = trueFrame.ToEcefVector(windTrue);
        Vec3 actualEcef = gridFrame.ToEcefVector(fromFrame);
        Assert.InRange((actualEcef - expectedEcef).Length, 0.0, 1e-11);
    }

    [Fact]
    public void GlobeCrosswind_NonZeroLatLonAndConvergence_AlignsBodySideslipAndTrueDrift()
    {
        // Bucharest (~44.43 N, 26.10 E) has ~20.9 deg UTM grid convergence.
        // Fly due True North (0 deg T) in a meteorological wind FROM True West (270 deg T,
        // blowing toward True East). With frame-aware transformation, the aircraft experiences
        // pure port-side crosswind (zero spurious headwind/tailwind from grid convergence)
        // and drifts along True East over the curved Earth.
        Geodetic startGeo = Geodetic.FromDegrees(44.43, 26.10, 2000.0);
        Utm startUtm = Project(startGeo);
        Frame startTrueFrame = Tangent(startGeo, 0.0);
        Frame startGridFrame = Tangent(startGeo, startUtm.Convergence);

        AircraftDefinition def = AircraftDefinition.TrainingAircraft;
        var windFromWest = new WeatherPreset("w", 15.0, 270.0, 0.0, 300.0, 0.0, 100.0, 0.0);

        // Flat reference flying North (+Y) with +X East wind.
        AircraftState flatState = AircraftState.CreateAirborne(def, 2000.0, 120.0);
        var flatSim = new AircraftSimulator(def, flatState);
        flatSim.WindVelocityEnu = windFromWest.WindAt(2000.0);
        flatSim.Step(Controls.Neutral, Dt);

        // Globe aircraft flying True North in gridFrame.
        var curvedGround = new ConstantCurvedGround(0.0) { IntegrationFrame = startGridFrame };
        Vec3 startEcef = startGridFrame.Origin;
        Vec3 velEcef = startTrueFrame.ToEcefVector(new Vec3(0.0, 120.0, 0.0));
        Quat qTrueNorthInGrid = Quat.FromHeading(-startUtm.Convergence);
        Vec3 fwdEcef = startGridFrame.ToEcefVector(qTrueNorthInGrid.Rotate(Vec3.UnitX));
        Vec3 rightEcef = startGridFrame.ToEcefVector(qTrueNorthInGrid.Rotate(Vec3.UnitY));
        Vec3 downEcef = startGridFrame.ToEcefVector(qTrueNorthInGrid.Rotate(Vec3.UnitZ));

        AircraftState globeInit = AircraftState.CreateAirborne(def, 2000.0, 120.0);
        var globeSim = new AircraftSimulator(def, globeInit, curvedGround);

        // Compare tick 0 (same environment gravity = Isa.Gravity, no Coriolis to isolate wind axis).
        globeSim.ReframePose(Vec3.Zero, startGridFrame.ToLocalVector(velEcef), qTrueNorthInGrid);
        globeSim.WindVelocityEnu = GlobeWindMapping.TrueEnuToFrame(
            windFromWest.WindAt(2000.0), startGeo, startGridFrame);
        globeSim.Step(
            Controls.Neutral, Dt,
            new LocalFlightEnvironment(2000.0, new Vec3(0.0, 0.0, -Isa.Gravity), Vec3.Zero, Isa.Gravity));

        Assert.Equal(flatSim.Telemetry.BetaRad, globeSim.Telemetry.BetaRad, 11);
        Assert.Equal(flatSim.Telemetry.AlphaRad, globeSim.Telemetry.AlphaRad, 11);
        Assert.Equal(flatSim.Telemetry.SpeedMs, globeSim.Telemetry.SpeedMs, 11);

        // Contrast: without convergence transformation, wind would inject a ~5.3 m/s headwind error.
        Vec3 unrotatedWind = windFromWest.WindAt(2000.0);
        double unrotatedForwardError = DeterministicMath.Abs(
            qTrueNorthInGrid.InverseRotate(unrotatedWind).X);
        Assert.True(unrotatedForwardError > 4.0,
            $"expected large unrotated convergence error, got {unrotatedForwardError:F3}");

        // Integrate 2 seconds along the curved Earth while reframing and updating wind each tick.
        Vec3 posEcef = startGridFrame.ToEcef(globeSim.State.Position);
        velEcef = startGridFrame.ToEcefVector(globeSim.State.VelocityEnu);
        fwdEcef = startGridFrame.ToEcefVector(globeSim.State.Orientation.Rotate(Vec3.UnitX));
        rightEcef = startGridFrame.ToEcefVector(globeSim.State.Orientation.Rotate(Vec3.UnitY));
        downEcef = startGridFrame.ToEcefVector(globeSim.State.Orientation.Rotate(Vec3.UnitZ));

        for (int i = 1; i < 2 * 240; i++)
        {
            flatSim.Step(Controls.Neutral, Dt);

            Geodetic geo = FromEcef(posEcef);
            Utm utm = Project(geo);
            Frame frame = Tangent(geo, utm.Convergence) with { Origin = posEcef };
            curvedGround.IntegrationFrame = frame;

            Vec3 x = frame.ToLocalVector(fwdEcef);
            Vec3 y = frame.ToLocalVector(rightEcef);
            Vec3 z = frame.ToLocalVector(downEcef);
            Quat q = MatrixToQuat(x, y, z);
            globeSim.ReframePose(Vec3.Zero, frame.ToLocalVector(velEcef), q);

            double agl = -curvedGround.ContactAt(Vec3.Zero).DepthAt(Vec3.Zero);
            globeSim.WindVelocityEnu = GlobeWindMapping.TrueEnuToFrame(
                windFromWest.WindAt(agl), geo, frame);
            globeSim.Step(
                Controls.Neutral, Dt,
                new LocalFlightEnvironment(geo.Height, new Vec3(0.0, 0.0, -Isa.Gravity), Vec3.Zero, Isa.Gravity));

            posEcef = frame.ToEcef(globeSim.State.Position);
            velEcef = frame.ToEcefVector(globeSim.State.VelocityEnu);
            fwdEcef = frame.ToEcefVector(globeSim.State.Orientation.Rotate(Vec3.UnitX));
            rightEcef = frame.ToEcefVector(globeSim.State.Orientation.Rotate(Vec3.UnitY));
            downEcef = frame.ToEcefVector(globeSim.State.Orientation.Rotate(Vec3.UnitZ));
        }

        Vec3 deltaEcef = posEcef - startEcef;
        double trueEastDrift = deltaEcef.Dot(startTrueFrame.East);
        double trueNorthProgress = deltaEcef.Dot(startTrueFrame.North);
        // A sudden 15 m/s crosswind step drifts the ground track only through the sideslip side
        // force while the aircraft weathercocks (~2 m in 2 s for the trainer, tau = m / (rho V S |CYbeta| / 2)).
        Assert.True(trueEastDrift > 1.0, $"expected True East crosswind drift > 1 m, got {trueEastDrift:F3}");
        Assert.InRange(trueEastDrift, flatSim.State.Position.X - 0.5, flatSim.State.Position.X + 0.5);
        Assert.InRange(trueNorthProgress, flatSim.State.Position.Y - 0.5, flatSim.State.Position.Y + 0.5);
    }

    [Theory]
    [InlineData(true)]
    [InlineData(false)]
    public void GlobeDrydenGust_NonZeroConvergence_MatchesFlatBodyAxes(bool withMeanWind)
    {
        // At Kursk (51.73 N, 36.19 E, ~32 deg convergence), Dryden gusts must align with the
        // aircraft's true-world flight/wind axes so body-frame alpha/beta/airspeed match flat mode.
        Geodetic geo = Datum.ToEllipsoidal(Geodetic.FromDegrees(51.73, 36.19, 1500.0));
        Utm utm = Project(geo);
        Frame trueFrame = Tangent(geo, 0.0);
        Frame gridFrame = Tangent(geo, utm.Convergence);

        AircraftDefinition def = AircraftDefinition.TrainingAircraft;
        const ulong seed = 0xCAFEBABE12345678UL;
        Vec3 windTrue = withMeanWind ? new Vec3(10.0, -4.0, 0.0) : Vec3.Zero;

        var flatSim = new AircraftSimulator(def, AircraftState.CreateAirborne(def, 1500.0, 115.0), randomSeed: seed);
        flatSim.WindVelocityEnu = windTrue;
        flatSim.TurbulenceIntensity = 0.65;

        var curvedGround = new ConstantCurvedGround(0.0) { IntegrationFrame = gridFrame };
        AircraftState globeInit = AircraftState.CreateAirborne(def, 1500.0, 115.0);
        var globeSim = new AircraftSimulator(def, globeInit, curvedGround, randomSeed: seed);
        Quat qTrueNorthInGrid = Quat.FromHeading(-utm.Convergence);
        Vec3 velLocal = gridFrame.ToLocalVector(trueFrame.ToEcefVector(new Vec3(0.0, 115.0, 0.0)));
        globeSim.ReframePose(Vec3.Zero, velLocal, qTrueNorthInGrid);
        globeSim.WindVelocityEnu = GlobeWindMapping.TrueEnuToFrame(windTrue, geo, gridFrame);
        globeSim.TurbulenceIntensity = 0.65;

        var env = new LocalFlightEnvironment(1500.0, new Vec3(0.0, 0.0, -Isa.Gravity), Vec3.Zero, Isa.Gravity);
        flatSim.Step(Controls.Neutral, Dt);
        globeSim.Step(Controls.Neutral, Dt, env);

        Assert.Equal(flatSim.Telemetry.AlphaRad, globeSim.Telemetry.AlphaRad, 10);
        Assert.Equal(flatSim.Telemetry.BetaRad, globeSim.Telemetry.BetaRad, 10);
        Assert.Equal(flatSim.Telemetry.SpeedMs, globeSim.Telemetry.SpeedMs, 9);
    }

    [Fact]
    public void GlobeWindAndGust_StepDoesNotAllocate()
    {
        Geodetic geo = Geodetic.FromDegrees(44.43, 26.10, 1500.0);
        Utm utm = Project(geo);
        Frame frame = Tangent(geo, utm.Convergence);
        var curvedGround = new ConstantCurvedGround(0.0) { IntegrationFrame = frame };
        AircraftDefinition def = AircraftDefinition.TrainingAircraft;
        var sim = new AircraftSimulator(def, AircraftState.CreateAirborne(def, 1500.0, 120.0), curvedGround, randomSeed: 42);
        var windTrue = new Vec3(12.0, -5.0, 0.0);
        var env = new LocalFlightEnvironment(1500.0, new Vec3(0.0, 0.0, -Isa.Gravity), Vec3.Zero, Isa.Gravity);

        for (int i = 0; i < 200; i++)
        {
            sim.ReframePose(Vec3.Zero, new Vec3(0.0, 120.0, 0.0), Quat.Identity);
            sim.WindVelocityEnu = GlobeWindMapping.TrueEnuToFrame(windTrue, geo, frame);
            sim.TurbulenceIntensity = 0.6;
            sim.Step(Controls.Neutral, Dt, env);
        }

        long allocated = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 2_000; i++)
            {
                sim.ReframePose(Vec3.Zero, new Vec3(0.0, 120.0, 0.0), Quat.Identity);
                sim.WindVelocityEnu = GlobeWindMapping.TrueEnuToFrame(windTrue, geo, frame);
                sim.TurbulenceIntensity = 0.6;
                sim.Step(Controls.Neutral, Dt, env);
            }
        });

        Assert.Equal(0L, allocated);
    }

    [Fact]
    public void GlobeWind_CalmAndFlat_RemainsByteIdentical()
    {
        Geodetic geo = Geodetic.FromDegrees(44.43, 26.10, 2000.0);
        Frame frame = Tangent(geo, Project(geo).Convergence);
        Assert.Equal(Vec3.Zero, GlobeWindMapping.TrueEnuToFrame(Vec3.Zero, geo, frame));
        Assert.Equal(Vec3.Zero, GlobeWindMapping.TrueEnuToGridEnu(Vec3.Zero, 0.5));

        AircraftDefinition def = AircraftDefinition.TrainingAircraft;
        var baseline = new AircraftSimulator(def, AircraftState.CreateAirborne(def, 2000.0, 120.0));
        var calmGlobe = new AircraftSimulator(def, AircraftState.CreateAirborne(def, 2000.0, 120.0));
        var controls = new Controls(Elevator: 0.04, Aileron: 0.01, Throttle: 0.75);

        for (int i = 0; i < 480; i++)
        {
            baseline.Step(controls, Dt);
            calmGlobe.WindVelocityEnu = GlobeWindMapping.TrueEnuToFrame(Vec3.Zero, geo, frame);
            calmGlobe.TurbulenceIntensity = 0.0;
            calmGlobe.Step(controls, Dt);
        }

        Assert.Equal(baseline.State.StateHash(), calmGlobe.State.StateHash());
    }

    private static Quat MatrixToQuat(Vec3 x, Vec3 y, Vec3 z)
    {
        double trace = x.X + y.Y + z.Z;
        if (trace > 0)
        {
            double s = 2.0 * System.Math.Sqrt(1.0 + trace);
            return new Quat((y.Z - z.Y) / s, (z.X - x.Z) / s, (x.Y - y.X) / s, s / 4.0).Normalized();
        }
        if (x.X >= y.Y && x.X >= z.Z)
        {
            double s = 2.0 * System.Math.Sqrt(1.0 + x.X - y.Y - z.Z);
            return new Quat(s / 4.0, (x.Y + y.X) / s, (x.Z + z.X) / s, (y.Z - z.Y) / s).Normalized();
        }
        if (y.Y >= z.Z)
        {
            double s = 2.0 * System.Math.Sqrt(1.0 + y.Y - x.X - z.Z);
            return new Quat((x.Y + y.X) / s, s / 4.0, (y.Z + z.Y) / s, (z.X - x.Z) / s).Normalized();
        }
        else
        {
            double s = 2.0 * System.Math.Sqrt(1.0 + z.Z - x.X - y.Y);
            return new Quat((x.Z + z.X) / s, (y.Z + z.Y) / s, s / 4.0, (x.Y - y.X) / s).Normalized();
        }
    }
}
