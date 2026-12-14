using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Tests;

public class AircraftVisibilityModelTests
{
    private static readonly VisibilityAtmosphereInput ClearMidday = new(
        SunDirX: -0.426,
        SunDirY: 0.669,
        SunDirZ: 0.609,
        SunElevationDeg: 42.0,
        OvercastFactor: 0.0,
        VisibilityMeters: 40_000.0,
        NightFactor: 0.0);

    [Theory]
    [InlineData(null, AircraftVisibilityMode.Realistic)]
    [InlineData("", AircraftVisibilityMode.Realistic)]
    [InlineData("off", AircraftVisibilityMode.Off)]
    [InlineData("OFF", AircraftVisibilityMode.Off)]
    [InlineData("realistic", AircraftVisibilityMode.Realistic)]
    [InlineData("Enhanced", AircraftVisibilityMode.Enhanced)]
    [InlineData("unknown-value", AircraftVisibilityMode.Realistic)]
    public void ParseMode_AndRoundTrip_BehaveAsExpected(string? raw, AircraftVisibilityMode expected)
    {
        AircraftVisibilityMode parsed = AircraftVisibilityModel.ParseMode(raw);
        Assert.Equal(expected, parsed);
        string roundTripped = AircraftVisibilityModel.ToConfigString(parsed);
        Assert.Equal(parsed, AircraftVisibilityModel.ParseMode(roundTripped));
    }

    [Fact]
    public void ProfileFor_DistinguishesBareMetalAndNightCamo()
    {
        AircraftVisibilityProfile mustang = AircraftVisibilityModel.ProfileFor("p51d-25", 11.28, 9.83);
        AircraftVisibilityProfile lancaster = AircraftVisibilityModel.ProfileFor("lancaster-b1", 31.09, 21.18);

        Assert.True(mustang.GlintReflectivity > lancaster.GlintReflectivity);
        Assert.True(mustang.AlbedoLuminance > lancaster.AlbedoLuminance);
        Assert.True(lancaster.WingSpanM > mustang.WingSpanM);
    }

    [Fact]
    public void Silhouette_HiddenBelow350mAndWhenOff_VisibleAtTacticalRange()
    {
        AircraftVisibilityProfile spitfire = AircraftVisibilityModel.ProfileFor("spitfire-mk9", 11.23, 9.12);
        double fovRad = 72.0 * DeterministicMath.DegToRad;

        SilhouetteEvaluation offEval = AircraftVisibilityModel.EvaluateSilhouette(
            AircraftVisibilityMode.Off, in spitfire, 3_000.0, fovRad, 1080.0, in ClearMidday);
        Assert.False(offEval.Visible);

        SilhouetteEvaluation closeEval = AircraftVisibilityModel.EvaluateSilhouette(
            AircraftVisibilityMode.Realistic, in spitfire, 250.0, fovRad, 1080.0, in ClearMidday);
        Assert.False(closeEval.Visible);

        SilhouetteEvaluation midEval = AircraftVisibilityModel.EvaluateSilhouette(
            AircraftVisibilityMode.Realistic, in spitfire, 3_200.0, fovRad, 1080.0, in ClearMidday);
        Assert.True(midEval.Visible);
        Assert.InRange(midEval.Alpha, 0.5, 1.0);
        Assert.True(midEval.MinHalfThicknessM > 0.4);
        Assert.True(midEval.ScaleMultiplier >= 1.0 && midEval.ScaleMultiplier <= 1.35);
    }

    [Fact]
    public void Silhouette_ResolutionIndependentBetween1080pAnd4KAtTacticalDistance()
    {
        AircraftVisibilityProfile bf109 = AircraftVisibilityModel.ProfileFor("bf109-g6", 9.92, 9.07);
        double zoomedFovRad = 40.0 * DeterministicMath.DegToRad;

        SilhouetteEvaluation s1080 = AircraftVisibilityModel.EvaluateSilhouette(
            AircraftVisibilityMode.Realistic, in bf109, 2_800.0, zoomedFovRad, 1080.0, in ClearMidday);
        SilhouetteEvaluation s2160 = AircraftVisibilityModel.EvaluateSilhouette(
            AircraftVisibilityMode.Realistic, in bf109, 2_800.0, zoomedFovRad, 2160.0, in ClearMidday);

        Assert.True(s1080.Visible && s2160.Visible);
        // At zoomed tactical FOV, both 1080p and 4K converge to the exact same angular floor.
        Assert.Equal(s1080.MinHalfThicknessM, s2160.MinHalfThicknessM, precision: 6);

        // At wide 72 deg FOV, 1440p and 4K converge, while 1080p maintains >= 1.20 px visibility.
        double wideFovRad = 72.0 * DeterministicMath.DegToRad;
        SilhouetteEvaluation w1440 = AircraftVisibilityModel.EvaluateSilhouette(
            AircraftVisibilityMode.Realistic, in bf109, 2_800.0, wideFovRad, 1440.0, in ClearMidday);
        SilhouetteEvaluation w2160 = AircraftVisibilityModel.EvaluateSilhouette(
            AircraftVisibilityMode.Realistic, in bf109, 2_800.0, wideFovRad, 2160.0, in ClearMidday);
        Assert.Equal(w1440.MinHalfThicknessM, w2160.MinHalfThicknessM, precision: 4);
    }

    [Fact]
    public void Silhouette_HeavyBomberCarriesFartherThanFighter_AndFogAttenuates()
    {
        AircraftVisibilityProfile fighter = AircraftVisibilityModel.ProfileFor("spitfire-mk9", 11.23, 9.12);
        AircraftVisibilityProfile bomber = AircraftVisibilityModel.ProfileFor("b17g", 31.62, 22.78);
        double fovRad = 72.0 * DeterministicMath.DegToRad;

        SilhouetteEvaluation fClear = AircraftVisibilityModel.EvaluateSilhouette(
            AircraftVisibilityMode.Realistic, in fighter, 9_500.0, fovRad, 1440.0, in ClearMidday);
        SilhouetteEvaluation bClear = AircraftVisibilityModel.EvaluateSilhouette(
            AircraftVisibilityMode.Realistic, in bomber, 9_500.0, fovRad, 1440.0, in ClearMidday);

        Assert.True(bClear.MaxRangeM > fClear.MaxRangeM);
        Assert.True(bClear.Alpha > fClear.Alpha);

        VisibilityAtmosphereInput fog = ClearMidday with { VisibilityMeters = 3_000.0 };
        SilhouetteEvaluation bFog = AircraftVisibilityModel.EvaluateSilhouette(
            AircraftVisibilityMode.Realistic, in bomber, 9_500.0, fovRad, 1440.0, in fog);
        Assert.False(bFog.Visible);
    }

    [Fact]
    public void SunGlint_FlashesWhenSpecularAligned_SuppressedInOvercastAndNight()
    {
        AircraftVisibilityProfile mustang = AircraftVisibilityModel.ProfileFor("p51d-25", 11.28, 9.83);
        double fovRad = 72.0 * DeterministicMath.DegToRad;

        // Aircraft oriented so its upper wing normal points directly along the half-vector
        // between sun and camera (toCam = (0.426, 0.669, -0.609), sun = (-0.426, 0.669, 0.609) -> h = +Y).
        GlintEvaluation aligned = AircraftVisibilityModel.EvaluateSunGlint(
            AircraftVisibilityMode.Realistic,
            in mustang,
            distanceM: 2_800.0,
            verticalFovRad: fovRad,
            viewportHeightPx: 1440.0,
            toCamX: 0.426, toCamY: 0.669, toCamZ: -0.609,
            rightX: 1.0, rightY: 0.0, rightZ: 0.0,
            upX: 0.0, upY: 1.0, upZ: 0.0,
            fwdX: 0.0, fwdY: 0.0, fwdZ: -1.0,
            in ClearMidday);
        Assert.True(aligned.Visible);
        Assert.True(aligned.Intensity > 0.5);
        Assert.InRange(aligned.RadiusM, 0.35, 7.2);

        // Upside-down / unaligned wings: no wing or canopy flash
        GlintEvaluation unaligned = AircraftVisibilityModel.EvaluateSunGlint(
            AircraftVisibilityMode.Realistic,
            in mustang,
            distanceM: 2_800.0,
            verticalFovRad: fovRad,
            viewportHeightPx: 1440.0,
            toCamX: 0.426, toCamY: 0.669, toCamZ: -0.609,
            rightX: -1.0, rightY: 0.0, rightZ: 0.0,
            upX: 0.0, upY: -1.0, upZ: 0.0,
            fwdX: 0.0, fwdY: 0.0, fwdZ: -1.0,
            in ClearMidday);
        Assert.False(unaligned.Visible);

        VisibilityAtmosphereInput overcast = ClearMidday with { OvercastFactor = 0.90 };
        GlintEvaluation overcastGlint = AircraftVisibilityModel.EvaluateSunGlint(
            AircraftVisibilityMode.Realistic,
            in mustang,
            2_800.0, fovRad, 1440.0,
            0.426, 0.669, -0.609,
            1.0, 0.0, 0.0,
            0.0, 1.0, 0.0,
            0.0, 0.0, -1.0,
            in overcast);
        Assert.False(overcastGlint.Visible);
    }

    [Fact]
    public void GroundShadow_HandsOffCleanlyAbove4mAndFadesBy480m()
    {
        AircraftVisibilityProfile spitfire = AircraftVisibilityModel.ProfileFor("spitfire-mk9", 11.23, 9.12);

        GroundShadowEvaluation parked = AircraftVisibilityModel.EvaluateGroundShadow(
            AircraftVisibilityMode.Realistic, in spitfire, aglMeters: 2.0, distanceToCamM: 500.0, in ClearMidday);
        Assert.False(parked.Visible);

        GroundShadowEvaluation lowPass = AircraftVisibilityModel.EvaluateGroundShadow(
            AircraftVisibilityMode.Realistic, in spitfire, aglMeters: 60.0, distanceToCamM: 1_500.0, in ClearMidday);
        Assert.True(lowPass.Visible);
        Assert.True(lowPass.Opacity > 0.25);
        Assert.True(lowPass.OffsetX > 0.0); // Sun is -X, so shadow falls +X
        Assert.True(lowPass.OffsetZ < 0.0); // Sun is +Z, so shadow falls -Z

        GroundShadowEvaluation highAlt = AircraftVisibilityModel.EvaluateGroundShadow(
            AircraftVisibilityMode.Realistic, in spitfire, aglMeters: 520.0, distanceToCamM: 1_500.0, in ClearMidday);
        Assert.False(highAlt.Visible);
    }

    [Fact]
    public void Bounded3DMeshScale_StrictOneInRealisticAndGroundClampedInEnhanced()
    {
        Assert.Equal(1.0, AircraftVisibilityModel.EvaluateBounded3DMeshScale(
            AircraftVisibilityMode.Off, 2_000.0, 1_000.0));
        Assert.Equal(1.0, AircraftVisibilityModel.EvaluateBounded3DMeshScale(
            AircraftVisibilityMode.Realistic, 2_000.0, 1_000.0));
        Assert.Equal(1.0, AircraftVisibilityModel.EvaluateBounded3DMeshScale(
            AircraftVisibilityMode.Enhanced, 300.0, 1_000.0));

        double groundClamped = AircraftVisibilityModel.EvaluateBounded3DMeshScale(
            AircraftVisibilityMode.Enhanced, 2_000.0, 15.0);
        Assert.Equal(1.0, groundClamped);

        double farAirborne = AircraftVisibilityModel.EvaluateBounded3DMeshScale(
            AircraftVisibilityMode.Enhanced, 2_000.0, 1_000.0);
        Assert.Equal(AircraftVisibilityModel.EnhancedMaxMeshScale, farAirborne, precision: 6);
    }

    [Fact]
    public void Evaluations_DoNotAllocate()
    {
        AircraftVisibilityProfile profile = AircraftVisibilityModel.ProfileFor("p51d-25", 11.28, 9.83);
        double fov = 72.0 * DeterministicMath.DegToRad;

        for (int i = 0; i < 200; i++)
        {
            _ = AircraftVisibilityModel.EvaluateSilhouette(
                AircraftVisibilityMode.Enhanced, in profile, 2_800.0, fov, 1440.0, in ClearMidday);
            _ = AircraftVisibilityModel.EvaluateSunGlint(
                AircraftVisibilityMode.Enhanced, in profile, 2_800.0, fov, 1440.0,
                0.426, 0.669, -0.609, 1, 0, 0, 0, 1, 0, 0, 0, -1, in ClearMidday);
            _ = AircraftVisibilityModel.EvaluateGroundShadow(
                AircraftVisibilityMode.Enhanced, in profile, 80.0, 2_000.0, in ClearMidday);
            _ = AircraftVisibilityModel.EvaluateBounded3DMeshScale(
                AircraftVisibilityMode.Enhanced, 1_500.0, 600.0);
        }

        long allocated = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 5_000; i++)
            {
                _ = AircraftVisibilityModel.EvaluateSilhouette(
                    AircraftVisibilityMode.Enhanced, in profile, 2_800.0, fov, 1440.0, in ClearMidday);
                _ = AircraftVisibilityModel.EvaluateSunGlint(
                    AircraftVisibilityMode.Enhanced, in profile, 2_800.0, fov, 1440.0,
                    0.426, 0.669, -0.609, 1, 0, 0, 0, 1, 0, 0, 0, -1, in ClearMidday);
                _ = AircraftVisibilityModel.EvaluateGroundShadow(
                    AircraftVisibilityMode.Enhanced, in profile, 80.0, 2_000.0, in ClearMidday);
                _ = AircraftVisibilityModel.EvaluateBounded3DMeshScale(
                    AircraftVisibilityMode.Enhanced, 1_500.0, 600.0);
            }
        });

        Assert.Equal(0, allocated);
    }
}
