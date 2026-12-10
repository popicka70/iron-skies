using System;
using IronSkies.Game.World;

namespace IronSkies.FlightModel.Tests;

public sealed class CloudShadowTests
{
    [Theory]
    [InlineData(0.0f, 42.0f)]
    [InlineData(0.02f, 42.0f)]
    [InlineData(0.05f, 42.0f)]
    [InlineData(-0.25f, 42.0f)]
    [InlineData(0.05f, 75.0f)]
    public void ClearSky_AtOrBelowThreshold_ReturnsStrictlyInactiveDefault(
        float coverage,
        float sunElevationDeg)
    {
        CloudShadowModel.CloudShadowParams p = CloudShadowModel.Compute(
            cloudCoverage: coverage,
            sunElevationDeg: sunElevationDeg,
            sunDirX: -0.426f,
            sunDirY: 0.669f,
            sunDirZ: 0.609f,
            windSpeedMs: 6.0f,
            windDirDeg: 240.0f,
            cloudBaseM: 1_500.0f,
            elapsedTimeSec: 120.0);

        Assert.Equal(default, p);
        Assert.False(p.Active);
        Assert.Equal(0.0f, p.Strength);
        Assert.Equal(0.0f, p.Coverage);
        Assert.Equal(0.0f, p.OffsetX);
        Assert.Equal(0.0f, p.OffsetZ);
    }

    [Theory]
    [InlineData(2.0f)]
    [InlineData(0.5f)]
    [InlineData(0.0f)]
    [InlineData(-6.0f)]
    [InlineData(-35.0f)]
    public void TwilightAndNight_AtOrBelowTwoDegrees_ReturnsStrictlyInactiveDefault(
        float sunElevationDeg)
    {
        CloudShadowModel.CloudShadowParams p = CloudShadowModel.Compute(
            cloudCoverage: 0.55f,
            sunElevationDeg: sunElevationDeg,
            sunDirX: -0.50f,
            sunDirY: 0.02f,
            sunDirZ: 0.86f,
            windSpeedMs: 8.0f,
            windDirDeg: 260.0f,
            cloudBaseM: 1_600.0f,
            elapsedTimeSec: 300.0);

        Assert.Equal(default, p);
        Assert.False(p.Active);
        Assert.Equal(0.0f, p.Strength);
    }

    [Fact]
    public void NonFiniteInputs_ReturnStrictlyInactiveDefault()
    {
        Assert.Equal(default, CloudShadowModel.Compute(
            float.NaN, 42.0f, -0.4f, 0.7f, 0.6f, 5.0f, 225.0f, 1_500.0f, 10.0));
        Assert.Equal(default, CloudShadowModel.Compute(
            0.5f, float.PositiveInfinity, -0.4f, 0.7f, 0.6f, 5.0f, 225.0f, 1_500.0f, 10.0));
        Assert.Equal(default, CloudShadowModel.Compute(
            0.5f, 42.0f, float.NaN, 0.7f, 0.6f, 5.0f, 225.0f, 1_500.0f, 10.0));
        Assert.Equal(default, CloudShadowModel.Compute(
            0.5f, 42.0f, -0.4f, 0.7f, float.NegativeInfinity, 5.0f, 225.0f, 1_500.0f, 10.0));
        Assert.Equal(default, CloudShadowModel.Compute(
            0.5f, 42.0f, -0.4f, 0.7f, 0.6f, float.NaN, 225.0f, 1_500.0f, 10.0));
        Assert.Equal(default, CloudShadowModel.Compute(
            0.5f, 42.0f, -0.4f, 0.7f, 0.6f, 5.0f, float.NaN, 1_500.0f, 10.0));
        Assert.Equal(default, CloudShadowModel.Compute(
            0.5f, 42.0f, -0.4f, 0.7f, 0.6f, 5.0f, 225.0f, float.PositiveInfinity, 10.0));
        Assert.Equal(default, CloudShadowModel.Compute(
            0.5f, 42.0f, -0.4f, 0.7f, 0.6f, 5.0f, 225.0f, 1_500.0f, double.NaN));
        Assert.Equal(default, CloudShadowModel.Compute(
            0.5f, 42.0f, -0.4f, 0.7f, 0.6f, 5.0f, 225.0f, 1_500.0f, 10.0, double.NaN, 0.0));
        Assert.Equal(default, CloudShadowModel.Compute(
            0.5f, 42.0f, -0.4f, 0.7f, 0.6f, 5.0f, 225.0f, 1_500.0f, 10.0, 0.0, double.PositiveInfinity));
    }

    [Fact]
    public void ScatteredBrokenCumulusPeaksAndSoftensTowardSolidOvercast()
    {
        CloudShadowModel.CloudShadowParams Evaluate(float cov) => CloudShadowModel.Compute(
            cloudCoverage: cov,
            sunElevationDeg: 42.0f,
            sunDirX: -0.426f,
            sunDirY: 0.669f,
            sunDirZ: 0.609f,
            windSpeedMs: 5.5f,
            windDirDeg: 225.0f,
            cloudBaseM: 1_600.0f,
            elapsedTimeSec: 45.0);

        var sparse = Evaluate(0.15f);
        var fair = Evaluate(0.28f);
        var scattered = Evaluate(0.45f);
        var broken = Evaluate(0.60f);
        var heavy = Evaluate(0.80f);
        var overcast = Evaluate(0.92f);
        var solidOvercast = Evaluate(1.00f);

        Assert.True(sparse.Active);
        Assert.True(fair.Active);
        Assert.True(scattered.Active);
        Assert.True(broken.Active);
        Assert.True(overcast.Active);
        Assert.True(solidOvercast.Active);

        // Monotonic rise from sparse into scattered/broken cumulus peak.
        Assert.True(sparse.Strength < fair.Strength);
        Assert.True(fair.Strength < scattered.Strength);
        Assert.InRange(scattered.Strength, 0.90f, 1.0f);
        Assert.InRange(broken.Strength, 0.90f, 1.0f);

        // Graceful softening toward solid overcast where direct sun contrast is suppressed.
        Assert.True(heavy.Strength < broken.Strength);
        Assert.True(overcast.Strength < heavy.Strength);
        Assert.True(overcast.Strength < scattered.Strength * 0.50f);
        Assert.True(solidOvercast.Strength <= overcast.Strength);
        Assert.True(solidOvercast.Strength > 0.10f);

        // Penumbra softens under overcast.
        Assert.True(overcast.Softness > scattered.Softness);
    }

    [Fact]
    public void WindDriftIsContinuousAndDirectional()
    {
        // Wind FROM West (270 deg) blows TOWARD East (+X, Z = 0).
        // Moving cloud pattern East means shader lookup offset moves in -X direction.
        var t0 = CloudShadowModel.Compute(
            0.50f, 42.0f, 0.0f, 1.0f, 0.0f, 10.0f, 270.0f, 1_500.0f, 0.0);
        var t10 = CloudShadowModel.Compute(
            0.50f, 42.0f, 0.0f, 1.0f, 0.0f, 10.0f, 270.0f, 1_500.0f, 10.0);
        var t20 = CloudShadowModel.Compute(
            0.50f, 42.0f, 0.0f, 1.0f, 0.0f, 10.0f, 270.0f, 1_500.0f, 20.0);

        Assert.Equal(0.0f, t0.WindDriftX, 3);
        Assert.Equal(0.0f, t0.WindDriftZ, 3);
        Assert.Equal(125.0f, t10.WindDriftX, 2); // 10 m/s * 1.25 * 10 s = 125 m East
        Assert.Equal(0.0f, t10.WindDriftZ, 2);
        Assert.Equal(250.0f, t20.WindDriftX, 2);

        // Continuity across WrapPeriodMeters boundary (819,200 m / 12.5 m/s = 65,536 s).
        double wrapSec = CloudShadowModel.WrapPeriodMeters / (10.0 * CloudShadowModel.CloudDriftSpeedFactor);
        var justBefore = CloudShadowModel.Compute(
            0.50f, 42.0f, 0.0f, 1.0f, 0.0f, 10.0f, 270.0f, 1_500.0f, wrapSec - 0.1);
        var justAfter = CloudShadowModel.Compute(
            0.50f, 42.0f, 0.0f, 1.0f, 0.0f, 10.0f, 270.0f, 1_500.0f, wrapSec + 0.1);

        // Shortest toroidal delta modulo WrapPeriodMeters should equal 0.2 s * 12.5 m/s = 2.5 m.
        double delta = justAfter.WindDriftX - justBefore.WindDriftX;
        if (delta < -CloudShadowModel.WrapPeriodMeters * 0.5)
        {
            delta += CloudShadowModel.WrapPeriodMeters;
        }
        Assert.InRange(delta, 2.4, 2.6);
    }

    [Fact]
    public void SunAngleProjectionShift_ScalesWithCloudBaseAndClampsSafelyAtLowSun()
    {
        // Sun in East (+X) at 45 deg, cloud base 1,500 m -> ~1,500 m projection shift in +X.
        var mid45 = CloudShadowModel.Compute(
            0.50f, 45.0f, 0.7071f, 0.7071f, 0.0f, 0.0f, 0.0f, 1_500.0f, 0.0);
        Assert.InRange(mid45.ProjectionShiftX, 1_495.0f, 1_505.0f);
        Assert.InRange(MathF.Abs(mid45.ProjectionShiftZ), 0.0f, 1e-3f);

        // Higher cloud deck shifts shadow farther along sun azimuth.
        var highBase = CloudShadowModel.Compute(
            0.50f, 45.0f, 0.7071f, 0.7071f, 0.0f, 0.0f, 0.0f, 3_000.0f, 0.0);
        Assert.True(highBase.ProjectionShiftX > mid45.ProjectionShiftX * 1.9f);

        // Very low sun (2.5 deg) with tall cloud base (5,000 m) stays strictly bounded by MaxProjectionShiftMeters.
        var grazing = CloudShadowModel.Compute(
            0.50f, 2.5f, 0.999f, 0.044f, 0.0f, 0.0f, 0.0f, 5_000.0f, 0.0);
        Assert.True(grazing.Active);
        float shiftMag = MathF.Sqrt(
            grazing.ProjectionShiftX * grazing.ProjectionShiftX
            + grazing.ProjectionShiftZ * grazing.ProjectionShiftZ);
        Assert.True(float.IsFinite(shiftMag));
        Assert.InRange(shiftMag, 1_000.0f, CloudShadowModel.MaxProjectionShiftMeters + 0.01f);

        // Grazing sun also fades strength smoothly compared to midday.
        Assert.True(grazing.Strength < mid45.Strength * 0.20f);
    }

    [Fact]
    public void RenderOriginRebase_PreservesWorldSampleCoordinateInvariance()
    {
        // A world point (east=15_000, north=9_000) has source_pos = (east - ox, -(north - oz)).
        // Adding (OffsetX, OffsetZ) must evaluate to the identical world coordinate (mod WrapPeriodMeters)
        // before and after a 4 km floating-origin rebase.
        var before = CloudShadowModel.Compute(
            0.52f, 38.0f, -0.42f, 0.62f, 0.66f, 7.5f, 250.0f, 1_800.0f, 90.0,
            renderOriginEastM: 0.0, renderOriginNorthM: 0.0);
        var after = CloudShadowModel.Compute(
            0.52f, 38.0f, -0.42f, 0.62f, 0.66f, 7.5f, 250.0f, 1_800.0f, 90.0,
            renderOriginEastM: 12_000.0, renderOriginNorthM: 8_000.0);

        double worldEast = 15_000.0;
        double worldNorth = 9_000.0;

        double sampleXBefore = (worldEast - 0.0 + before.OffsetX) % CloudShadowModel.WrapPeriodMeters;
        double sampleZBefore = (-(worldNorth - 0.0) + before.OffsetZ) % CloudShadowModel.WrapPeriodMeters;
        double sampleXAfter = (worldEast - 12_000.0 + after.OffsetX) % CloudShadowModel.WrapPeriodMeters;
        double sampleZAfter = (-(worldNorth - 8_000.0) + after.OffsetZ) % CloudShadowModel.WrapPeriodMeters;

        if (sampleXBefore < 0.0) sampleXBefore += CloudShadowModel.WrapPeriodMeters;
        if (sampleZBefore < 0.0) sampleZBefore += CloudShadowModel.WrapPeriodMeters;
        if (sampleXAfter < 0.0) sampleXAfter += CloudShadowModel.WrapPeriodMeters;
        if (sampleZAfter < 0.0) sampleZAfter += CloudShadowModel.WrapPeriodMeters;

        Assert.InRange(System.Math.Abs(sampleXAfter - sampleXBefore), 0.0, 0.05);
        Assert.InRange(System.Math.Abs(sampleZAfter - sampleZBefore), 0.0, 0.05);
    }

    [Fact]
    public void AllocationProbe_ComputeIsDeterministicAndZeroBytes()
    {
        CloudShadowModel.CloudShadowParams first = CloudShadowModel.Compute(
            0.54f, 36.5f, -0.426f, 0.669f, 0.609f, 8.2f, 248.0f, 1_750.0f, 412.75, 4_000.0, -8_000.0);
        CloudShadowModel.CloudShadowParams second = CloudShadowModel.Compute(
            0.54f, 36.5f, -0.426f, 0.669f, 0.609f, 8.2f, 248.0f, 1_750.0f, 412.75, 4_000.0, -8_000.0);
        Assert.Equal(first, second);

        // Warm up JIT across all branches before measuring thread allocations.
        float sink = 0.0f;
        for (int i = 0; i < 256; i++)
        {
            var active = CloudShadowModel.Compute(
                0.55f, 38.0f, -0.426f, 0.669f, 0.609f, 7.0f, 240.0f, 1_600.0f, i * 0.016, 4_000.0, 4_000.0);
            var clear = CloudShadowModel.Compute(
                0.0f, 42.0f, -0.426f, 0.669f, 0.609f, 2.5f, 225.0f, 0.0f, i * 0.016);
            var night = CloudShadowModel.Compute(
                0.60f, -8.0f, -0.426f, -0.14f, 0.609f, 6.0f, 240.0f, 1_600.0f, i * 0.016);
            sink += active.Strength + active.OffsetX + active.OffsetZ + clear.Strength + night.Strength;
        }

        long allocated = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 10_000; i++)
            {
                var active = CloudShadowModel.Compute(
                    0.50f, 40.0f, -0.426f, 0.669f, 0.609f, 9.0f, 255.0f, 1_800.0f, i * 0.016, 8_000.0, -4_000.0);
                var clear = CloudShadowModel.Compute(
                    0.02f, 42.0f, -0.426f, 0.669f, 0.609f, 2.5f, 225.0f, 0.0f, i * 0.016);
                var overcast = CloudShadowModel.Compute(
                    0.95f, 28.0f, -0.426f, 0.47f, 0.609f, 14.0f, 265.0f, 750.0f, i * 0.016);
                sink += active.Strength + active.OffsetX + active.OffsetZ
                    + clear.Strength + overcast.Strength + overcast.Softness;
            }
        });

        Assert.Equal(0L, allocated);
        Assert.True(float.IsFinite(sink));
    }
}
