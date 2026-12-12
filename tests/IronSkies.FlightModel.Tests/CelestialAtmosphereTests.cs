using System;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Math;
using IronSkies.Game.World;

namespace IronSkies.FlightModel.Tests;

public sealed class CelestialAtmosphereTests
{
    [Fact]
    public void EphemerisSolarAndLunarVectorsAreUnitLengthAcrossLatitudesAndHours()
    {
        double[] latitudes = { -45.0, 0.0, 35.0, 49.272798, 68.0 };
        double[] longitudes = { -120.0, -0.35754, 15.0, 140.0 };
        double[] hours = { 0.0, 4.5, 12.0, 19.8, 23.5 };
        int[] days = { 1, 80, 158, 172, 266, 355 };

        foreach (int day in days)
        {
            foreach (double lat in latitudes)
            {
                foreach (double lon in longitudes)
                {
                    foreach (double utc in hours)
                    {
                        CelestialBodyState s = CelestialEphemeris.Evaluate(utc, lat, lon, day);
                        double sunLen = System.Math.Sqrt(
                            s.SunDirX * s.SunDirX + s.SunDirY * s.SunDirY + s.SunDirZ * s.SunDirZ);
                        double moonLen = System.Math.Sqrt(
                            s.MoonDirX * s.MoonDirX + s.MoonDirY * s.MoonDirY + s.MoonDirZ * s.MoonDirZ);

                        Assert.InRange(sunLen, 0.999999, 1.000001);
                        Assert.InRange(moonLen, 0.999999, 1.000001);
                        Assert.InRange(s.SolarAzimuthDeg, 0.0, 360.0);
                        Assert.InRange(s.SolarElevationDeg, -90.0, 90.0);
                        Assert.InRange(s.LunarAzimuthDeg, 0.0, 360.0);
                        Assert.InRange(s.LunarElevationDeg, -90.0, 90.0);
                        Assert.InRange(s.LunarIllumination, 0.0, 1.0);
                    }
                }
            }
        }
    }

    [Fact]
    public void EphemerisSolsticeGeometryAndMoonPhaseTrackRealAstronomy()
    {
        // Summer solstice noon in Normandy (~49.3 N, ~0.4 W): high sun due South (~64 deg).
        CelestialBodyState noon = CelestialEphemeris.Evaluate(12.0, 49.272798, -0.357540, 172);
        Assert.Equal(TwilightStage.Day, noon.Twilight);
        Assert.InRange(noon.SolarElevationDeg, 62.0, 66.0);
        Assert.InRange(noon.SolarAzimuthDeg, 170.0, 190.0);
        Assert.True(noon.SunDirY > 0.85);
        Assert.True(noon.SunDirZ > 0.0); // +Z is South in Godot world space.

        // Winter solstice noon in Normandy: much lower sun (~17 deg).
        CelestialBodyState winterNoon = CelestialEphemeris.Evaluate(12.0, 49.272798, -0.357540, 355);
        Assert.True(winterNoon.SolarElevationDeg < 20.0);
        Assert.True(noon.SolarElevationDeg > winterNoon.SolarElevationDeg + 40.0);

        // June 6, 1944 (D-Day, day 158): full moon near opposition at night.
        CelestialBodyState ddayNight = CelestialEphemeris.Evaluate(23.5, 49.272798, -0.357540, 158);
        Assert.Equal(TwilightStage.AstronomicalTwilight, ddayNight.Twilight);
        Assert.True(ddayNight.SolarElevationDeg < -12.0);
        Assert.True(ddayNight.LunarElevationDeg > 15.0);
        Assert.InRange(ddayNight.LunarIllumination, 0.95, 1.0);

        // Civil / nautical twilight classification.
        Assert.Equal(TwilightStage.Day, CelestialEphemeris.ClassifyTwilight(0.1));
        Assert.Equal(TwilightStage.CivilTwilight, CelestialEphemeris.ClassifyTwilight(-3.0));
        Assert.Equal(TwilightStage.NauticalTwilight, CelestialEphemeris.ClassifyTwilight(-9.0));
        Assert.Equal(TwilightStage.AstronomicalTwilight, CelestialEphemeris.ClassifyTwilight(-15.0));
        Assert.Equal(TwilightStage.Night, CelestialEphemeris.ClassifyTwilight(-22.0));
    }

    [Fact]
    public void EphemerisIsDeterministicAndHandlesInvalidInputsSafely()
    {
        CelestialBodyState a = CelestialEphemeris.Evaluate(19.8, 46.5, 8.2, 158);
        CelestialBodyState b = CelestialEphemeris.Evaluate(19.8, 46.5, 8.2, 158);
        Assert.Equal(a, b);

        CelestialBodyState wrapped = CelestialEphemeris.Evaluate(43.8, 46.5, 368.2, 158 + 365);
        Assert.InRange(System.Math.Abs(a.SolarElevationDeg - wrapped.SolarElevationDeg), 0.0, 1e-9);
        Assert.InRange(System.Math.Abs(a.LunarIllumination - wrapped.LunarIllumination), 0.0, 1e-9);

        CelestialBodyState nanSafe = CelestialEphemeris.Evaluate(double.NaN, double.PositiveInfinity, double.NegativeInfinity, -10);
        Assert.True(double.IsFinite(nanSafe.SolarElevationDeg));
        Assert.True(double.IsFinite(nanSafe.LunarIllumination));
    }

    [Fact]
    public void MiddayDaylightInvarianceAndMoonlightHandoffHold()
    {
        // High-sun ephemeris state still preserves midday SkyAtmosphereModel baseline bit-identically.
        CelestialBodyState midday = CelestialEphemeris.Evaluate(12.0, 49.272798, -0.357540, 172);
        SkyAtmosphereState atmoMidday = SkyAtmosphereModel.Evaluate(in midday);
        SkyAtmosphereState baseline = SkyAtmosphereModel.Evaluate(SkyAtmosphereModel.DefaultMiddayElevationDeg);

        Assert.Equal(0.0f, atmoMidday.LowSunFactor);
        Assert.Equal(0.0f, atmoMidday.NightFactor);
        Assert.Equal(baseline.DirectionalLightColor, atmoMidday.DirectionalLightColor);
        Assert.Equal(baseline.DirectionalLightEnergy, atmoMidday.DirectionalLightEnergy);
        Assert.Equal(baseline.SkyTopColor, atmoMidday.SkyTopColor);
        Assert.Equal(baseline.SkyHorizonColor, atmoMidday.SkyHorizonColor);
        Assert.Equal(baseline.FogLightColor, atmoMidday.FogLightColor);

        // Night ephemeris state activates moonlight glow proportional to lunar illumination.
        CelestialBodyState fullMoonNight = CelestialEphemeris.Evaluate(23.5, 49.272798, -0.357540, 158);
        SkyAtmosphereState atmoNight = SkyAtmosphereModel.Evaluate(in fullMoonNight);
        Assert.Equal(1.0f, atmoNight.NightFactor);
        Assert.True(atmoNight.MoonGlowStrength > 0.90f);
        Assert.True(atmoNight.DirectionalLightColor.B > atmoNight.DirectionalLightColor.R);
    }

    [Fact]
    public void VolumetricAtmosphereClampsBoundsAndCouplesStormHazeAndGoldenHour()
    {
        VolumetricAtmosphereState disabled = VolumetricAtmosphereModel.Compute(
            42.0, 60.0, 2500.0, 0.0, 0.0, volumetricFogEnabled: false, sdfgiEnabled: false);
        Assert.False(disabled.VolumetricFogEnabled);
        Assert.False(disabled.SdfgiEnabled);
        Assert.Equal(0.0, disabled.VolumetricFogDensity);
        Assert.Equal(0.0, disabled.SdfgiEnergy);
        Assert.Equal(0.0, disabled.SdfgiBounceFeedback);

        VolumetricAtmosphereState clearMidday = VolumetricAtmosphereModel.Compute(
            42.0, 80.0, 2500.0, 0.0, 0.0, volumetricFogEnabled: true, sdfgiEnabled: true);
        VolumetricAtmosphereState goldenHour = VolumetricAtmosphereModel.Compute(
            4.5, 35.0, 2000.0, 0.05, 0.0, volumetricFogEnabled: true, sdfgiEnabled: true);
        VolumetricAtmosphereState storm = VolumetricAtmosphereModel.Compute(
            12.0, 3.0, 1000.0, 0.95, 0.85, volumetricFogEnabled: true, sdfgiEnabled: true);
        VolumetricAtmosphereState night = VolumetricAtmosphereModel.Compute(
            -14.0, 50.0, 2500.0, 0.0, 0.0, volumetricFogEnabled: true, sdfgiEnabled: true);

        // Clear daytime stays near minimum optical depth so distant terrain stays crisp.
        Assert.InRange(clearMidday.VolumetricFogDensity, VolumetricAtmosphereModel.MinFogDensity, 0.00003);
        Assert.True(clearMidday.VolumetricFogDensity * clearMidday.VolumetricFogLengthMeters < 0.05);

        // Golden hour increases warm forward anisotropy and albedo warmth.
        Assert.True(goldenHour.VolumetricFogAnisotropy > clearMidday.VolumetricFogAnisotropy);
        Assert.True(goldenHour.VolumetricFogAlbedoR > goldenHour.VolumetricFogAlbedoB);
        Assert.True(goldenHour.VolumetricFogDensity > clearMidday.VolumetricFogDensity);

        // Storm / low visibility raises scatter density within safe clamped upper bound.
        Assert.True(storm.VolumetricFogDensity > goldenHour.VolumetricFogDensity);
        Assert.InRange(storm.VolumetricFogDensity, VolumetricAtmosphereModel.MinFogDensity, VolumetricAtmosphereModel.MaxFogDensity);
        Assert.InRange(storm.VolumetricFogLengthMeters, VolumetricAtmosphereModel.MinFogLengthMeters, VolumetricAtmosphereModel.MaxFogLengthMeters);
        Assert.InRange(storm.VolumetricFogSkyAffect, 0.0, VolumetricAtmosphereModel.MaxSkyAffect);

        // Night shifts volumetric albedo cool blue and softens SDFGI bounce/energy.
        Assert.True(night.VolumetricFogAlbedoB > night.VolumetricFogAlbedoR);
        Assert.True(night.SdfgiEnergy < clearMidday.SdfgiEnergy);
        Assert.InRange(clearMidday.SdfgiBounceFeedback, VolumetricAtmosphereModel.MinSdfgiBounce, VolumetricAtmosphereModel.MaxSdfgiBounce);
        Assert.InRange(clearMidday.SdfgiEnergy, VolumetricAtmosphereModel.MinSdfgiEnergy, VolumetricAtmosphereModel.MaxSdfgiEnergy);

        // Extreme / non-finite inputs clamp cleanly.
        VolumetricAtmosphereState extreme = VolumetricAtmosphereModel.Compute(
            double.NaN, 0.001, 1.0, 5.0, 9.0, volumetricFogEnabled: true, sdfgiEnabled: true);
        Assert.InRange(extreme.VolumetricFogDensity, VolumetricAtmosphereModel.MinFogDensity, VolumetricAtmosphereModel.MaxFogDensity);
        Assert.InRange(extreme.VolumetricFogAnisotropy, -VolumetricAtmosphereModel.MaxAnisotropy, VolumetricAtmosphereModel.MaxAnisotropy);
    }

    [Fact]
    public void QualityPresetsGateVolumetricFogAndSdfgiAppropriately()
    {
        GraphicsQualityProfile low = GraphicsQualityModel.ProfileFor(GraphicsQualityPreset.Low);
        GraphicsQualityProfile med = GraphicsQualityModel.ProfileFor(GraphicsQualityPreset.Medium);
        GraphicsQualityProfile high = GraphicsQualityModel.ProfileFor(GraphicsQualityPreset.High);
        GraphicsQualityProfile ultra = GraphicsQualityModel.ProfileFor(GraphicsQualityPreset.Ultra);

        Assert.False(low.VolumetricFogEnabled);
        Assert.False(low.SdfgiEnabled);
        Assert.False(med.VolumetricFogEnabled);
        Assert.False(med.SdfgiEnabled);

        Assert.True(high.VolumetricFogEnabled);
        Assert.False(high.SdfgiEnabled);
        Assert.True(ultra.VolumetricFogEnabled);
        Assert.True(ultra.SdfgiEnabled);
        Assert.True(ultra.SdfgiCascades >= high.SdfgiCascades);
        Assert.True(ultra.VolumetricFogDetail >= high.VolumetricFogDetail);
    }

    [Fact]
    public void EphemerisAndVolumetricEvaluationsAllocateZeroBytes()
    {
        long ephemAlloc = AllocationProbe.MinAllocatedBytes(() =>
        {
            _ = CelestialEphemeris.Evaluate(21.25, 49.272798, -0.357540, 158);
            _ = CelestialEphemeris.DirectionFromAzimuthElevation(135.0, 12.5);
        });
        Assert.Equal(0L, ephemAlloc);

        long volAlloc = AllocationProbe.MinAllocatedBytes(() =>
        {
            _ = VolumetricAtmosphereModel.Compute(
                6.5, 18.0, 1800.0, 0.45, 0.20, volumetricFogEnabled: true, sdfgiEnabled: true);
        });
        Assert.Equal(0L, volAlloc);
    }
}
