using IronSkies.Game.World;

namespace IronSkies.FlightModel.Tests;

public sealed class SkyAtmosphereModelTests
{
    [Theory]
    [InlineData(24.0f)]
    [InlineData(26.0f)]
    [InlineData(42.0f)]
    [InlineData(65.0f)]
    [InlineData(90.0f)]
    public void MiddayElevationsPreserveBaselineBitIdentically(float elevationDeg)
    {
        SkyAtmosphereState state = SkyAtmosphereModel.Evaluate(elevationDeg);
        Assert.Equal(0.0f, state.LowSunFactor);
        Assert.Equal(SkyAtmosphereModel.MiddayLightColor, state.DirectionalLightColor);
        Assert.Equal(SkyAtmosphereModel.MiddayLightEnergy, state.DirectionalLightEnergy);
        Assert.Equal(SkyAtmosphereModel.MiddaySunDisc, state.SunDiscColor);
        Assert.Equal(SkyAtmosphereModel.MiddaySkyTop, state.SkyTopColor);
        Assert.Equal(SkyAtmosphereModel.MiddaySkyHorizon, state.SkyHorizonColor);
        Assert.Equal(SkyAtmosphereModel.MiddaySkyHorizon, state.SkySolarHorizonColor);
        Assert.Equal(SkyAtmosphereModel.MiddaySkyHorizon, state.SkyAntiSolarHorizonColor);
        Assert.Equal(SkyAtmosphereModel.MiddayGroundBottom, state.GroundBottomColor);
        Assert.Equal(SkyAtmosphereModel.MiddayGroundHorizon, state.GroundHorizonColor);
        Assert.Equal(SkyAtmosphereModel.MiddayFogColor, state.FogLightColor);
        Assert.Equal(SkyAtmosphereModel.MiddayCloudTint, state.CloudTint);
    }

    [Fact]
    public void OpticalAirMassIncreasesMonotonicallyTowardHorizon()
    {
        float[] elevations = { 90f, 60f, 42f, 24f, 15f, 10f, 7.5f, 4.5f, 2.0f, 0.5f };
        float prev = 0.0f;
        foreach (float deg in elevations)
        {
            float m = SkyAtmosphereModel.OpticalAirMass(deg);
            Assert.True(m > prev, $"Air mass at {deg} deg ({m}) must exceed {prev}");
            prev = m;
        }

        Assert.InRange(SkyAtmosphereModel.OpticalAirMass(90f), 0.99f, 1.01f);
        Assert.InRange(SkyAtmosphereModel.OpticalAirMass(42f), 1.45f, 1.55f);
        Assert.InRange(SkyAtmosphereModel.OpticalAirMass(4.5f), 10.5f, 12.5f);
    }

    [Fact]
    public void LowSunWarmsHorizonSunAndLightMonotonicallyBelowTenDegrees()
    {
        SkyAtmosphereState midday = SkyAtmosphereModel.Evaluate(42.0f);
        SkyAtmosphereState golden = SkyAtmosphereModel.Evaluate(7.5f);
        SkyAtmosphereState dawn = SkyAtmosphereModel.Evaluate(4.5f);
        SkyAtmosphereState horizon = SkyAtmosphereModel.Evaluate(1.0f);

        // Low-sun blend ramps monotonically.
        Assert.True(midday.LowSunFactor == 0.0f);
        Assert.True(golden.LowSunFactor > 0.50f && golden.LowSunFactor < dawn.LowSunFactor);
        Assert.True(dawn.LowSunFactor > 0.70f && dawn.LowSunFactor < horizon.LowSunFactor);

        // Horizon and directional light shift warm (R > G > B) at golden hour and dawn.
        foreach (SkyAtmosphereState low in new[] { golden, dawn, horizon })
        {
            Assert.True(low.DirectionalLightColor.R > low.DirectionalLightColor.G);
            Assert.True(low.DirectionalLightColor.G > low.DirectionalLightColor.B);
            Assert.True(low.SkyHorizonColor.R > low.SkyHorizonColor.G);
            Assert.True(low.SkyHorizonColor.G > low.SkyHorizonColor.B);
            Assert.True(low.SkySolarHorizonColor.R >= low.SkyHorizonColor.R);
            Assert.True(low.SkySolarHorizonColor.B < low.SkyAntiSolarHorizonColor.B);
        }

        // Directional energy attenuates smoothly with longer atmospheric path.
        Assert.True(midday.DirectionalLightEnergy > golden.DirectionalLightEnergy);
        Assert.True(golden.DirectionalLightEnergy > dawn.DirectionalLightEnergy);
        Assert.True(dawn.DirectionalLightEnergy > horizon.DirectionalLightEnergy);
        Assert.True(horizon.DirectionalLightEnergy > 0.5f);

        // Zenith deepens relative to midday.
        Assert.True(dawn.SkyTopColor.B < midday.SkyTopColor.B);
    }

    [Fact]
    public void OutOfRangeElevationsClampCleanlyWithoutNaN()
    {
        SkyAtmosphereState veryLow = SkyAtmosphereModel.Evaluate(-5.0f);
        SkyAtmosphereState veryHigh = SkyAtmosphereModel.Evaluate(120.0f);
        Assert.True(float.IsFinite(veryLow.DirectionalLightEnergy) && veryLow.DirectionalLightEnergy > 0.0f);
        Assert.Equal(0.0f, veryHigh.LowSunFactor);
    }

    [Fact]
    public void NegativeElevationsTransitionThroughTwilightToMoonlitNight()
    {
        SkyAtmosphereState horizon = SkyAtmosphereModel.Evaluate(0.25f);
        SkyAtmosphereState civil = SkyAtmosphereModel.Evaluate(-1.5f);
        SkyAtmosphereState nautical = SkyAtmosphereModel.Evaluate(-4.0f);
        SkyAtmosphereState night = SkyAtmosphereModel.Evaluate(-10.0f);

        Assert.Equal(0.0f, horizon.NightFactor);
        Assert.True(civil.NightFactor > 0.0f && civil.NightFactor < nautical.NightFactor);
        Assert.True(nautical.NightFactor > 0.70f && nautical.NightFactor < night.NightFactor);
        Assert.Equal(1.0f, night.NightFactor);

        // Sky dims smoothly into dark blue night; moonlight is cooler (B > R) and softer than sun.
        Assert.True(horizon.SkyHorizonColor.R > nautical.SkyHorizonColor.R);
        Assert.True(nautical.SkyHorizonColor.B > nautical.SkyHorizonColor.R);
        Assert.True(night.DirectionalLightColor.B > night.DirectionalLightColor.R);
        Assert.InRange(nautical.DirectionalLightEnergy, 0.10f, 0.45f);
        Assert.InRange(night.DirectionalLightEnergy, 0.10f, 0.25f);

        // Directional light pitch stays above horizon across twilight/night for moonlight shadows.
        Assert.Equal(18.0f, SkyAtmosphereModel.DirectionalLightElevationDegrees(18.0f));
        Assert.True(SkyAtmosphereModel.DirectionalLightElevationDegrees(-4.0f) >= 15.0f);
        Assert.True(SkyAtmosphereModel.DirectionalLightElevationDegrees(-10.0f) >= 20.0f);
    }

    [Fact]
    public void SeaHorizonHazeRampsSmoothlyToOneBeforeTangentOrOuterEdge()
    {
        // At 550 m altitude, geometric tangent horizon is ~83.7 km (< 100 km outer cap).
        double tangent550 = SkyAtmosphereModel.HorizonTangentDistanceMeters(550.0);
        Assert.InRange(tangent550, 83_000.0, 84_500.0);

        Assert.Equal(0.0f, SkyAtmosphereModel.SeaHorizonHazeFactor(10_000.0, 550.0, 100_000.0));
        float mid = SkyAtmosphereModel.SeaHorizonHazeFactor(65_000.0, 550.0, 100_000.0);
        Assert.InRange(mid, 0.35f, 0.75f);
        Assert.Equal(1.0f, SkyAtmosphereModel.SeaHorizonHazeFactor(tangent550, 550.0, 100_000.0));

        // When weather outer range (30 km) is shorter than tangent (~83.7 km), haze finishes by outer.
        Assert.Equal(1.0f, SkyAtmosphereModel.SeaHorizonHazeFactor(29_500.0, 550.0, 30_000.0));

        // Monotonic with distance.
        float prev = 0.0f;
        for (double d = 0.0; d <= 90_000.0; d += 2_500.0)
        {
            float h = SkyAtmosphereModel.SeaHorizonHazeFactor(d, 550.0, 100_000.0);
            Assert.True(h >= prev - 1e-6f && h <= 1.0f);
            prev = h;
        }
    }

    [Fact]
    public void AmbientShadowFillIsCoolInDaylightAndModeratesForOvercastAndNight()
    {
        SkyAtmosphereState midday = SkyAtmosphereModel.Evaluate(42.0f);
        SkyAtmosphereState overcast = midday with { OvercastFactor = 1.0f };
        SkyAtmosphereState night = SkyAtmosphereModel.Evaluate(-10.0f);

        float middayEnergy = SkyAtmosphereModel.ComputeAmbientLightEnergy(in midday);
        float overcastEnergy = SkyAtmosphereModel.ComputeAmbientLightEnergy(in overcast);
        float nightEnergy = SkyAtmosphereModel.ComputeAmbientLightEnergy(in night);

        Assert.InRange(middayEnergy, 1.30f, 1.45f);
        Assert.True(overcastEnergy < middayEnergy && overcastEnergy >= 1.05f);
        Assert.Equal(1.00f, nightEnergy, 4);

        Rgb middayTint = SkyAtmosphereModel.ComputeAmbientLightColor(in midday);
        Assert.True(middayTint.B > middayTint.R);
        Assert.InRange(middayTint.B, 0.65f, 0.85f);
    }
}
