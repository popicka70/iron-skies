using IronSkies.FlightModel.Input;
using Xunit;

namespace IronSkies.FlightModel.Tests;

public sealed class GroundThrottleLatchTests
{
    private const double Dt = 1.0 / 240.0;
    private const double Rate = 0.35;

    [Fact]
    public void ArmedLatch_IgnoresUntouchedMidAxis_HoldsIdle()
    {
        var latch = new GroundThrottleLatch();
        latch.Arm();
        Assert.True(latch.IsActive);

        double throttle = 0.0;
        for (int i = 0; i < 240; i++)
        {
            throttle = latch.Resolve(throttle, axisAvailable: true, axisValue: 0.50, keyDelta: 0.0, Rate, Dt);
        }

        Assert.Equal(0.0, throttle);
        Assert.True(latch.IsActive);
    }

    [Fact]
    public void ArmedLatch_IgnoresJitterBelowThreshold_DisarmsOnMovement()
    {
        var latch = new GroundThrottleLatch();
        latch.Arm();

        double throttle = latch.Resolve(0.0, axisAvailable: true, axisValue: 0.50, keyDelta: 0.0, Rate, Dt);
        Assert.Equal(0.0, throttle);
        Assert.True(latch.IsActive);

        // Below 0.025 threshold: remains latched at idle.
        throttle = latch.Resolve(throttle, axisAvailable: true, axisValue: 0.524, keyDelta: 0.0, Rate, Dt);
        Assert.Equal(0.0, throttle);
        Assert.True(latch.IsActive);

        // At/above 0.025 threshold: disarms and tracks axis immediately.
        throttle = latch.Resolve(throttle, axisAvailable: true, axisValue: 0.526, keyDelta: 0.0, Rate, Dt);
        Assert.Equal(0.526, throttle, 12);
        Assert.False(latch.IsActive);

        // Subsequent samples follow axis freely even back to 0.50.
        throttle = latch.Resolve(throttle, axisAvailable: true, axisValue: 0.50, keyDelta: 0.0, Rate, Dt);
        Assert.Equal(0.50, throttle, 12);
    }

    [Fact]
    public void ArmedLatch_AllowsKeyboardThrottle_WithoutSnappingToUntouchedAxis()
    {
        var latch = new GroundThrottleLatch();
        latch.Arm();

        double throttle = latch.Resolve(0.0, axisAvailable: true, axisValue: 0.50, keyDelta: 0.0, Rate, Dt);
        Assert.Equal(0.0, throttle);

        // Hold W for 120 ticks while HOTAS lever stays untouched at 0.50.
        for (int i = 0; i < 120; i++)
        {
            throttle = latch.Resolve(throttle, axisAvailable: true, axisValue: 0.50, keyDelta: 1.0, Rate, Dt);
        }

        double expected = 120 * Rate * Dt;
        Assert.Equal(expected, throttle, 10);
        Assert.True(latch.IsActive);

        // Release W: must hold keyboard value rather than snapping to 0.50.
        throttle = latch.Resolve(throttle, axisAvailable: true, axisValue: 0.50, keyDelta: 0.0, Rate, Dt);
        Assert.Equal(expected, throttle, 10);
    }

    [Fact]
    public void ArmedLatch_DelayedHotasDiscovery_StillCapturesBaselineAndHoldsIdle()
    {
        var latch = new GroundThrottleLatch();
        latch.Arm();

        double throttle = latch.Resolve(0.0, axisAvailable: false, axisValue: 0.0, keyDelta: 0.0, Rate, Dt);
        Assert.Equal(0.0, throttle);
        Assert.True(latch.IsActive);

        // Device appears mid-travel on a later tick.
        throttle = latch.Resolve(throttle, axisAvailable: true, axisValue: 0.50, keyDelta: 0.0, Rate, Dt);
        Assert.Equal(0.0, throttle);
        Assert.True(latch.IsActive);

        throttle = latch.Resolve(throttle, axisAvailable: true, axisValue: 0.50, keyDelta: 0.0, Rate, Dt);
        Assert.Equal(0.0, throttle);
        Assert.True(latch.IsActive);
    }

    [Fact]
    public void DisarmedLatch_TracksAxisImmediately()
    {
        var latch = new GroundThrottleLatch();
        latch.Disarm();

        double throttle = latch.Resolve(0.75, axisAvailable: true, axisValue: 0.42, keyDelta: 0.0, Rate, Dt);
        Assert.Equal(0.42, throttle, 12);
        Assert.False(latch.IsActive);
    }

    [Fact]
    public void ArmedLatch_SanitizesNonFiniteAxisValues()
    {
        var latch = new GroundThrottleLatch();
        latch.Arm();

        double t1 = latch.Resolve(0.0, axisAvailable: true, axisValue: double.NaN, keyDelta: 0.0, Rate, Dt);
        Assert.Equal(0.0, t1);
        Assert.True(latch.IsActive);

        double t2 = latch.Resolve(t1, axisAvailable: true, axisValue: double.PositiveInfinity, keyDelta: 0.0, Rate, Dt);
        Assert.Equal(0.0, t2);
        Assert.True(latch.IsActive);

        double t3 = latch.Resolve(t2, axisAvailable: true, axisValue: 0.25, keyDelta: 0.0, Rate, Dt);
        Assert.Equal(0.25, t3, 12);
        Assert.False(latch.IsActive);
    }
}
