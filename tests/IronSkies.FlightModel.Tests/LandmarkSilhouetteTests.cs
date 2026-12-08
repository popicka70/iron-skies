using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Tests;

public class LandmarkSilhouetteTests
{
    [Fact]
    public void ComputeScale_IsIdentityWithinCloseRangeAndSmoothlyRamps()
    {
        Assert.Equal((1.0f, 1.0f), LandmarkSilhouette.ComputeScale(1000.0f, 514.13f, 12.0f, 96.6f, 3.0f));
        Assert.Equal((1.0f, 1.0f), LandmarkSilhouette.ComputeScale(3500.0f, 514.13f, 12.0f, 96.6f, 3.0f));

        (float hMid, float vMid) = LandmarkSilhouette.ComputeScale(5500.0f, 514.13f, 12.0f, 96.6f, 3.0f);
        (float hFar, float vFar) = LandmarkSilhouette.ComputeScale(15000.0f, 514.13f, 12.0f, 96.6f, 3.0f);
        Assert.True(hMid >= 1.0f && hMid <= hFar);
        Assert.True(vMid >= 1.0f && vMid <= vFar);
    }

    [Fact]
    public void ComputeScale_CapsVerticalScaleByMaxScaleSoCastleDoesNotSwallowCathedral()
    {
        const float focal = 514.13f; // 720p @ 70 deg vertical FOV
        foreach (float distance in new[] { 10_000.0f, 15_000.0f, 20_000.0f })
        {
            (float castleH, float castleV) = LandmarkSilhouette.ComputeScale(
                distance, focal, 20.0f, 31.4f, 1.35f);
            (float vitusH, float vitusV) = LandmarkSilhouette.ComputeScale(
                distance, focal, 10.0f, 96.6f, 3.0f);

            Assert.InRange(castleH, 1.0f, 1.35f);
            Assert.InRange(castleV, 1.0f, 1.35f);
            Assert.InRange(vitusH, 1.0f, 3.0f);
            Assert.InRange(vitusV, 1.0f, 3.0f);

            float castleTop = 31.4f * castleV;
            float vitusTop = 96.6f * vitusV;
            Assert.True(vitusTop > castleTop * 3.0f,
                $"At {distance} m, St Vitus ({vitusTop:0.0} m) must tower well above Prague Castle ({castleTop:0.0} m).");
        }
    }

    [Fact]
    public void ComputeScale_ClampsOversizedMaxScaleAndRejectsInvalidInputs()
    {
        (float h, float v) = LandmarkSilhouette.ComputeScale(30_000.0f, 514.13f, 10.0f, 30.0f, 81.0f);
        Assert.Equal(LandmarkSilhouette.MaxHorizontalScale, h);
        Assert.Equal(LandmarkSilhouette.MaxVerticalScale, v);

        Assert.Equal((1.0f, 1.0f), LandmarkSilhouette.ComputeScale(float.NaN, 514.13f, 12.0f, 96.6f, 3.0f));
        Assert.Equal((1.0f, 1.0f), LandmarkSilhouette.ComputeScale(10_000.0f, 0.0f, 12.0f, 96.6f, 3.0f));
        Assert.Equal((1.0f, 1.0f), LandmarkSilhouette.ComputeScale(10_000.0f, 514.13f, 0.0f, 96.6f, 3.0f));
        Assert.Equal((1.0f, 1.0f), LandmarkSilhouette.ComputeScale(10_000.0f, 514.13f, 12.0f, -1.0f, 3.0f));
        Assert.Equal((1.0f, 1.0f), LandmarkSilhouette.ComputeScale(10_000.0f, 514.13f, 12.0f, 96.6f, 0.5f));
    }

    [Fact]
    public void ComputeFarContrastLinear_SeparatesDarkRoofsFromPaleStoneSafely()
    {
        // Dark slate/iron stays dark for sky/horizon silhouette contrast.
        (float sr, float sg, float sb) = LandmarkSilhouette.ComputeFarContrastLinear(0.061f, 0.075f, 0.081f);
        Assert.True(sr < 0.061f && sg < 0.075f && sb < 0.081f);

        // Weathered St Vitus masonry lifts cleanly without clipping.
        (float mr, float mg, float mb) = LandmarkSilhouette.ComputeFarContrastLinear(0.277f, 0.238f, 0.184f);
        Assert.True(mr > 0.277f && mg > 0.238f && mb > 0.184f);
        Assert.True(mr <= 0.90f && mg <= 0.90f && mb <= 0.90f);

        // Already-bright limewash stays unboosted so 3 km LOD handover does not blow out.
        (float wr, float wg, float wb) = LandmarkSilhouette.ComputeFarContrastLinear(0.640f, 0.572f, 0.441f);
        Assert.Equal(0.640f, wr, 3);
        Assert.Equal(0.572f, wg, 3);
        Assert.Equal(0.441f, wb, 3);

        // Invalid channels clamp safely.
        Assert.Equal((0.0f, 0.0f, 0.0f), LandmarkSilhouette.ComputeFarContrastLinear(float.NaN, 0.2f, 0.2f));
    }
}
