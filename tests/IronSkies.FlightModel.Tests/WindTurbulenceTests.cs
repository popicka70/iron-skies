using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Spec 0012 step 1: the aircraft flies through the air mass, so a wind field and the
/// Dryden gust change the aerodynamic angles and push the aircraft off its
/// ground track. Calm air must stay identical to the pre-spec behaviour.
/// </summary>
public class WindTurbulenceTests
{
    private const double Dt = 1.0 / 240.0;

    [Fact]
    public void Crosswind_ProducesSideslip()
    {
        AircraftDefinition d = AircraftDefinition.TrainingAircraft;
        var sim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 2000.0, 120.0));
        sim.WindVelocityEnu = new Vec3(10.0, 0.0, 0.0); // 10 m/s crosswind (aircraft flies north)

        sim.Step(Controls.Neutral, Dt);

        Assert.True(DeterministicMath.Abs(sim.Telemetry.BetaRad) > 1e-3,
            $"expected a sideslip from the crosswind, got beta={sim.Telemetry.BetaRad}");
    }

    [Fact]
    public void Crosswind_DriftsTheGroundTrack()
    {
        // An aircraft that has been flying in the air mass moves with it: identical airflow to the
        // calm case, and a ground track displaced downwind by exactly wind x time (2 s x 15 m/s).
        // (A sudden wind step on an aircraft that was not moving with the air is a pure sideslip
        // in the air-mass frame: it weathercocks into the relative wind and its ground track barely
        // moves, which the old -omega x v integration error used to exaggerate into a drift.)
        AircraftDefinition d = AircraftDefinition.TrainingAircraft;
        var wind = new Vec3(15.0, 0.0, 0.0);
        var calm = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 2000.0, 120.0));
        AircraftState windyState = AircraftState.CreateAirborne(d, 2000.0, 120.0);
        windyState.VelocityEnu += wind;
        var windy = new AircraftSimulator(d, windyState) { WindVelocityEnu = wind };

        for (int i = 0; i < 2 * 240; i++)
        {
            calm.Step(Controls.Neutral, Dt);
            windy.Step(Controls.Neutral, Dt);
        }

        double calmDrift = calm.State.Position.X;
        double windyDrift = windy.State.Position.X;
        Assert.Equal(calm.Telemetry.BetaRad, windy.Telemetry.BetaRad, 9);
        Assert.InRange(windyDrift - calmDrift, 29.9, 30.1);
    }

    [Fact]
    public void Turbulence_IsDeterministic()
    {
        static ulong Run()
        {
            var sim = new AircraftSimulator(
                AircraftDefinition.TrainingAircraft,
                AircraftState.CreateAirborne(AircraftDefinition.TrainingAircraft, 2000.0, 120.0));
            sim.TurbulenceIntensity = 0.6;
            for (int i = 0; i < 5 * 240; i++)
            {
                sim.Step(new Controls(Elevator: 0.05, Throttle: 0.7), Dt);
            }

            return sim.State.StateHash();
        }

        Assert.Equal(Run(), Run());
    }

    [Fact]
    public void Turbulence_ChangesTheStateVersusCalm()
    {
        static ulong Run(double intensity)
        {
            var sim = new AircraftSimulator(
                AircraftDefinition.TrainingAircraft,
                AircraftState.CreateAirborne(AircraftDefinition.TrainingAircraft, 2000.0, 120.0));
            sim.TurbulenceIntensity = intensity;
            for (int i = 0; i < 5 * 240; i++)
            {
                sim.Step(new Controls(Elevator: 0.05, Throttle: 0.7), Dt);
            }

            return sim.State.StateHash();
        }

        Assert.NotEqual(Run(0.0), Run(0.8));
    }

    [Fact]
    public void StillAir_ProducesNoSideslip()
    {
        AircraftDefinition d = AircraftDefinition.TrainingAircraft;
        var sim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 2000.0, 120.0));
        sim.Step(Controls.Neutral, Dt);
        Assert.Equal(0.0, sim.Telemetry.BetaRad, 6);
    }

    [Fact]
    public void DrydenSpectrum_MatchesAllThreeVelocitySpectraAt240Hz()
    {
        const int segment = 4096;
        const int segments = 256;
        const double height = 30.48; // 100 ft, different horizontal and vertical corner frequencies
        const double speed = 120.0;
        const double intensity = 2.0 / 3.0;
        int[] bins = [2, 6, 16, 48, 96];
        var power = new Vec3[bins.Length];
        var re = new Vec3[bins.Length];
        var im = new Vec3[bins.Length];
        var cosine = new double[segment, bins.Length];
        var sine = new double[segment, bins.Length];
        var filter = new DrydenTurbulence(0xF8785C);

        for (int n = 0; n < segment; n++)
        for (int k = 0; k < bins.Length; k++)
        {
            double phase = System.Math.Tau * bins[k] * n / segment;
            double window = 0.5 * (1.0 - System.Math.Cos(System.Math.Tau * n / segment));
            cosine[n, k] = window * System.Math.Cos(phase);
            sine[n, k] = window * System.Math.Sin(phase);
        }

        for (int i = 0; i < segment; i++)
            filter.Step(speed, height, intensity, Dt);
        for (int block = 0; block < segments; block++)
        {
            for (int n = 0; n < segment; n++)
            {
                Vec3 gust = filter.Step(speed, height, intensity, Dt);
                for (int k = 0; k < bins.Length; k++)
                {
                    re[k] += gust * cosine[n, k];
                    im[k] += gust * sine[n, k];
                }
            }
            for (int k = 0; k < bins.Length; k++)
            {
                var x = re[k];
                var y = im[k];
                power[k] += new Vec3(x.X * x.X + y.X * y.X,
                    x.Y * x.Y + y.Y * y.Y, x.Z * x.Z + y.Z * y.Z);
                re[k] = im[k] = Vec3.Zero;
            }
        }

        double factor = 0.177 + 0.000823 * 100;
        double tauW = height / speed;
        double tauU = tauW / System.Math.Pow(factor, 1.2);
        double sigmaW = 0.1 * 30 * 1852 / 3600;
        double sigmaU = sigmaW / System.Math.Pow(factor, 0.4);
        for (int k = 0; k < bins.Length; k++)
        {
            double omega = System.Math.Tau * bins[k] / (Dt * segment);
            Vec3 density = power[k] * (2.0 * Dt / (segments * segment * 0.375));
            CheckPsd(density.X, omega, tauU, sigmaU, transverse: false);
            CheckPsd(density.Y, omega, tauU, sigmaU, transverse: true);
            CheckPsd(density.Z, omega, tauW, sigmaW, transverse: true);
        }

        static void CheckPsd(double measured, double omega, double tau, double sigma, bool transverse)
        {
            double x2 = omega * tau * omega * tau;
            double shape = transverse ? (1 + 3 * x2) / ((1 + x2) * (1 + x2)) : 1 / (1 + x2);
            Assert.InRange(measured / (4 * tau * sigma * sigma * shape), 0.77, 1.23);
        }
    }

    [Fact]
    public void DrydenParameters_CrossBoundaryContinuouslyAndUseFreeAirSeverityCurves()
    {
        foreach (double height in new[] { 304.8, 609.6 })
        {
            var below = DrydenTurbulence.ParametersAt(height - 1e-5, 1.0);
            var above = DrydenTurbulence.ParametersAt(height + 1e-5, 1.0);
            Assert.InRange((above.Lengths - below.Lengths).Length, 0, 1e-4);
            Assert.InRange((above.Sigma - below.Sigma).Length, 0, 1e-5);
        }

        var light = DrydenTurbulence.ParametersAt(2286, 1.0 / 3);
        var moderate = DrydenTurbulence.ParametersAt(2286, 2.0 / 3);
        var severe = DrydenTurbulence.ParametersAt(2286, 1.0);
        Assert.Equal(533.4, severe.Lengths.X, 8);
        Assert.Equal(6.7 * 0.3048, light.Sigma.Z, 8);
        Assert.Equal(10.1 * 0.3048, moderate.Sigma.Z, 8);
        Assert.Equal(23.6 * 0.3048, severe.Sigma.Z, 8);
        Assert.True(DrydenTurbulence.ParametersAt(7620, 1.0).Sigma.Z < severe.Sigma.Z);
    }
}