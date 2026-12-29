using IronSkies.FlightModel.Atmosphere;
using Xunit;

namespace IronSkies.FlightModel.Tests;

/// <summary>Spec 0075: physical checks of the calculated atmosphere and exposure.</summary>
public sealed class AtmosphereModelTests
{
    private static readonly AtmosphereMedium Clear = new(80.0, 1_000.0);

    private static double Sin(double deg) => System.Math.Sin(deg * System.Math.PI / 180.0);

    private static AtmosphereInputs Inputs(double sunDeg, double moonDeg = -20.0, double moon = 0.0,
        double height = 100.0, AtmosphereMedium? medium = null) => new(
        height, System.Math.Cos(sunDeg * System.Math.PI / 180.0), Sin(sunDeg), 0.0,
        -System.Math.Cos(moonDeg * System.Math.PI / 180.0), Sin(moonDeg), 0.0, moon, medium ?? Clear);

    private static AtmosphereFrame Frame(in AtmosphereInputs inputs)
    {
        var frame = new AtmosphereFrame();
        frame.Build(in inputs);
        return frame;
    }

    [Fact]
    public void SunGetsWeakerAndRedderTowardsTheHorizon()
    {
        var model = new AtmosphereModel();
        model.SetMedium(Clear);
        LinearRgb previous = model.Transmittance(0.0, 1.0);
        for (int deg = 85; deg >= 1; deg -= 2)
        {
            LinearRgb t = model.Transmittance(0.0, Sin(deg));
            Assert.True(t.G < previous.G, $"{deg} deg");
            Assert.True(t.B / t.R < previous.B / previous.R, $"{deg} deg");
            previous = t;
        }

        Assert.Equal(0.0, model.Transmittance(0.0, Sin(-3.0)).G);
        Assert.InRange(model.Transmittance(0.0, 1.0).G, 0.70, 0.85);
    }

    [Theory]
    [InlineData(2.0)]
    [InlineData(20.0)]
    [InlineData(80.0)]
    public void VisibilityKeepsItsMeaning(double km)
    {
        var model = new AtmosphereModel();
        model.SetMedium(new AtmosphereMedium(km, 2_500.0));
        model.Integrate(10.0, 0.0, 0.6, 0.0, km * 1000.0, 96, out _, out _, out LinearRgb through);
        Assert.InRange(through.G, 0.045, 0.055); // 5 % contrast at the reported visibility
    }

    [Theory]
    [InlineData(60.0)]
    [InlineData(20.0)]
    [InlineData(5.0)]
    public void ScatteredLightNeverExceedsWhatArrives(double sunDeg)
    {
        var model = new AtmosphereModel();
        model.SetMedium(Clear);
        var gas = new double[64 * 48 * 4];
        var haze = new double[64 * 48 * 4];
        var one = new LinearRgb(1.0, 1.0, 1.0);
        model.BuildSky(0.0, System.Math.Cos(sunDeg * System.Math.PI / 180.0), Sin(sunDeg), 0.0, one, 64, 48, gas, haze, false);
        double sum = 0.0;
        for (int y = 24; y < 48; y++)
        {
            double a = AtmosphereModel.RowSine((y - 0.5) / 47.0), b = AtmosphereModel.RowSine(System.Math.Min(1.0, (y + 0.5) / 47.0));
            for (int x = 0; x < 64; x++)
            {
                double mu = AtmosphereModel.RowSine(y / 47.0), az = 2.0 * System.Math.PI * (x + 0.5) / 64.0;
                double cos = mu * Sin(sunDeg) + System.Math.Sqrt(1.0 - mu * mu) * System.Math.Cos(az) * System.Math.Cos(sunDeg * System.Math.PI / 180.0);
                int o = (y * 64 + x) * 4;
                sum += (gas[o + 2] + haze[o + 2] * AtmosphereModel.MiePhase(cos)) * (b * b - a * a) / 64.0;
            }
        }

        double direct = model.Transmittance(0.0, Sin(sunDeg)).B * Sin(sunDeg);
        Assert.True(sum + direct < Sin(sunDeg), $"sky {sum} + sun {direct} against {Sin(sunDeg)}");
        Assert.True(sum > 0.1 * Sin(sunDeg));
    }

    [Fact]
    public void PhaseFunctionsKeepEnergy()
    {
        double mie = 0.0, rayleigh = 0.0;
        const int n = 20_000;
        for (int i = 0; i < n; i++)
        {
            double c = -1.0 + 2.0 * (i + 0.5) / n;
            mie += AtmosphereModel.MiePhase(c) / n;
            rayleigh += AtmosphereModel.RayleighPhase(c) / n;
        }

        Assert.Equal(1.0, mie, 3);
        Assert.Equal(1.0, rayleigh, 3);
    }

    [Fact]
    public void ZenithIsBluerThanTheHorizonAndDarkerWithHeight()
    {
        AtmosphereFrame low = Frame(Inputs(42.0)), high = Frame(Inputs(42.0, height: 10_000.0));
        Assert.True(low.Zenith.B / low.Zenith.R > 1.5 * low.Horizon.B / low.Horizon.R);
        Assert.True(high.Zenith.Luminance < 0.6 * low.Zenith.Luminance);
        Assert.True(high.Sun.Luminance > 1.1 * low.Sun.Luminance);
        Assert.True(high.LevelExtinction < 0.5 * low.LevelExtinction);
    }

    [Fact]
    public void DaylightIsNeutralAndHalfADayIsMonotonic()
    {
        AtmosphereFrame noon = Frame(Inputs(42.0));
        LinearRgb level = noon.Sun * Sin(42.0) + noon.SkyLight;
        Assert.InRange(level.R / level.G, 0.93, 1.07);
        Assert.InRange(level.B / level.G, 0.93, 1.07);
        Assert.InRange(noon.RelativeLight, 0.97, 1.03);
        Assert.InRange(noon.Sun.Max, 1.2, 1.6);

        double brightness = double.MaxValue;
        for (int deg = 60; deg >= -12; deg -= 2)
        {
            AtmosphereFrame f = Frame(Inputs(deg));
            double next = f.RelativeLight * f.Exposure;
            Assert.True(next < brightness, $"{deg} deg");
            brightness = next;
        }
    }

    [Fact]
    public void NightStaysDarkAndMoonlightHelps()
    {
        AtmosphereFrame noon = Frame(Inputs(42.0));
        AtmosphereFrame moon = Frame(Inputs(-25.0, moonDeg: 40.0, moon: 1.0));
        AtmosphereFrame stars = Frame(Inputs(-25.0));
        double day = noon.Ground.Luminance;
        Assert.InRange(moon.Ground.Luminance / day, 0.15, 0.25);
        Assert.InRange(stars.Ground.Luminance / day, 0.08, 0.20);
        Assert.True(moon.Ground.Luminance > 1.2 * stars.Ground.Luminance);
        Assert.True(stars.Zenith.Luminance > 0.0);
        // Late twilight has little colour left.
        AtmosphereFrame dusk = Frame(Inputs(-14.0));
        Assert.InRange(dusk.SolarHorizon.R / dusk.SolarHorizon.B, 0.3, 6.0);
    }

    [Fact]
    public void CloudLayerDimsHazeAndSunBelowIt()
    {
        var medium = Clear with { CloudBaseM = 1_500.0, CloudSunTransmission = 0.28 };
        AtmosphereFrame clear = Frame(Inputs(42.0)), grey = Frame(Inputs(42.0, medium: medium));
        Assert.True(grey.RelativeLight < 0.7 * clear.RelativeLight);
        Assert.True(grey.CloudCeiling.Luminance > grey.Zenith.Luminance);
        Assert.InRange(grey.CloudCeiling.B / grey.CloudCeiling.R, 0.9, 1.1);
    }

    [Fact]
    public void BuildingAFrameAllocatesNothing()
    {
        var frame = new AtmosphereFrame();
        AtmosphereInputs a = Inputs(30.0), b = Inputs(-10.0, 30.0, 0.8, 2_000.0, new AtmosphereMedium(20.0, 1_500.0));
        frame.Build(in a);
        frame.Build(in b);
        long before = GC.GetAllocatedBytesForCurrentThread();
        frame.Build(in a);
        frame.Build(in b);
        Assert.Equal(0, GC.GetAllocatedBytesForCurrentThread() - before);
    }

    [Fact]
    public void ExposureCorrectionIsLimitedAndSlow()
    {
        Assert.Equal(1.0, ExposureModel.BaseExposure(1.0), 9);
        Assert.Equal(1.0, ExposureModel.TargetStops(1e-6, 1.0), 9);
        Assert.Equal(-1.0, ExposureModel.TargetStops(1e6, 1.0), 9);
        double stops = 0.0;
        double factor = 1.0;
        for (int i = 0; i < 120; i++)
        {
            stops = ExposureModel.Adapt(stops, 1.0, 1.0 / 60.0);
            double next = ExposureModel.Factor(stops);
            Assert.InRange(next / factor, 1.0, 1.05); // spec limit: 5 % per frame
            factor = next;
        }

        Assert.InRange(stops, 0.8, 0.9);
    }

    [Fact]
    public void FineHazeSpectralSlopeIsCalibratedAndPreservesVisibility()
    {
        var clear = new AtmosphereModel();
        clear.SetMedium(new AtmosphereMedium(45.0, 1_000.0));
        LinearRgb h = clear.HazeExtinction;
        Assert.True(h.B > h.G && h.G > h.R);
        // Temperate maritime/continental aerosol slope (Angstrom ~0.6): avoids milky cyan-blue veil at 1-4 km.
        Assert.InRange(h.B / h.R, 1.20, 1.40);

        var fog = new AtmosphereModel();
        fog.SetMedium(new AtmosphereMedium(2.0, 1_000.0));
        Assert.Equal(fog.HazeExtinction.R, fog.HazeExtinction.G, 9);
        Assert.Equal(fog.HazeExtinction.B, fog.HazeExtinction.G, 9);
    }

    [Fact]
    public void DirectGasShareTracksCloudSunTransmissionMonotonically()
    {
        double clear = AtmosphereModel.DirectGasShare(1.0);
        double broken = AtmosphereModel.DirectGasShare(0.50);
        double overcast = AtmosphereModel.DirectGasShare(0.05);
        double dark = AtmosphereModel.DirectGasShare(0.0);

        Assert.Equal(AtmosphereModel.ClearGasDirectShare, clear, 9);
        Assert.True(clear > broken && broken > overcast && overcast > dark);
        Assert.Equal(0.0, dark, 9);
        Assert.InRange(overcast, 0.05, 0.12);
    }

    [Fact]
    public void MeterViewLuminanceUsesLogAverageSoBrightSkyDoesNotOverDarkenTerrain()
    {
        double[] weights = [1.10, 1.30, 1.10, 1.20, 1.50, 1.20, 0.60, 0.70, 0.60];
        double[] mixedSkyAndGround = [0.16, 0.16, 0.16, 0.45, 0.45, 0.45, 2.50, 3.00, 2.50];
        double[] allUniform = [0.26, 0.26, 0.26, 0.26, 0.26, 0.26, 0.26, 0.26, 0.26];
        double[] straightAtSun = [2.80, 3.00, 2.80, 3.00, 5.00, 3.00, 2.80, 3.00, 2.80];

        Assert.Equal(0.26, ExposureModel.MeterViewLuminance(allUniform, weights, 3.0), 9);

        double mixed = ExposureModel.MeterViewLuminance(mixedSkyAndGround, weights, 3.0);
        // Geometric weighting resists the 3 bright upper sky points (arithmetic mean would be ~1.09).
        Assert.InRange(mixed, 0.30, 0.55);
        double mixedStops = ExposureModel.TargetStops(mixed, 0.26);
        Assert.InRange(mixedStops, -0.60, -0.10);

        double glare = ExposureModel.MeterViewLuminance(straightAtSun, weights, 3.0);
        Assert.InRange(glare, 2.75, 3.00);
        Assert.True(ExposureModel.TargetStops(glare, 0.26) < -0.90);

        long alloc = AllocationProbe.MinAllocatedBytes(() =>
        {
            _ = ExposureModel.MeterViewLuminance(mixedSkyAndGround, weights, 3.0);
        });
        Assert.Equal(0L, alloc);
    }
}
