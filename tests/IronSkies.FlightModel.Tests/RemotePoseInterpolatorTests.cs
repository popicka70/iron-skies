using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;

namespace IronSkies.FlightModel.Tests;

public sealed class RemotePoseInterpolatorTests
{
    [Fact]
    public void InterpolatesSmoothlyAcrossLowRate10HzAnd3HzUpdates()
    {
        var interp = new RemotePoseInterpolator();
        var s0 = new NetPlayerState
        {
            Position = new Vec3(0, 0, 1500),
            Orientation = Quat.FromHeading(0.0),
            Rpm = 2200,
        };
        var s1 = new NetPlayerState
        {
            Position = new Vec3(0, 40, 1500),
            Orientation = Quat.FromHeading(0.0),
            Rpm = 2300,
        };

        // Tier 2 update (10 ticks = 0.3333 s).
        interp.PushSample(10, 1.0, s0);
        interp.PushSample(20, 1.3333333, s1);

        // Must NOT jump to target at 0.033s (old global 30 Hz bug); must glide smoothly across ~0.333s.
        RemotePose early = interp.Evaluate(1.3333333 + 0.0333333);
        Assert.InRange(early.Position.Y, 2.0, 6.0);

        RemotePose mid = interp.Evaluate(1.3333333 + 0.17);
        Assert.InRange(mid.Position.Y, 15.0, 24.0);

        RemotePose end = interp.Evaluate(1.3333333 + 0.36);
        Assert.InRange(end.Position.Y, 39.0, 40.01);
    }

    [Fact]
    public void HardTurnNeverExtrapolatesSidewaysWhenPacketDelayed()
    {
        var interp = new RemotePoseInterpolator();
        // Aircraft flies north (+Y) then executes a hard 90-degree east turn (+X).
        var s0 = new NetPlayerState
        {
            Position = new Vec3(0, 0, 1500),
            Orientation = Quat.FromHeading(0.0),
        };
        var s1 = new NetPlayerState
        {
            Position = new Vec3(20, 30, 1500),
            Orientation = Quat.FromHeading(DeterministicMath.HalfPi),
        };

        interp.PushSample(10, 1.0, s0);
        interp.PushSample(20, 1.3333333, s1);

        // Evaluate 0.25s past expected arrival -> must clamp cleanly at s1, never overshoot.
        RemotePose late = interp.Evaluate(2.0);
        Assert.Equal(s1.Position.X, late.Position.X, 1e-9);
        Assert.Equal(s1.Position.Y, late.Position.Y, 1e-9);
        Assert.Equal(s1.Position.Z, late.Position.Z, 1e-9);
    }

    [Fact]
    public void MaintainsC0ContinuityOnEarlyPacketAndTierPromotion()
    {
        var interp = new RemotePoseInterpolator();
        interp.PushSample(10, 1.0, new NetPlayerState { Position = new Vec3(0, 0, 1000) });
        interp.PushSample(20, 1.3333333, new NetPlayerState { Position = new Vec3(0, 40, 1000) });

        // Midway through the Tier 2 segment (t = 1.50), peer promotes to Tier 0 at tick 25.
        double promoNow = 1.50;
        RemotePose beforePromo = interp.Evaluate(promoNow);
        interp.PushSample(25, promoNow, new NetPlayerState { Position = new Vec3(0, 60, 1000) });
        RemotePose afterPromo = interp.Evaluate(promoNow);

        Assert.Equal(beforePromo.Position.Y, afterPromo.Position.Y, 1e-9);
    }

    [Fact]
    public void SnapsOnLongGapOrRespawn()
    {
        var interp = new RemotePoseInterpolator();
        interp.PushSample(10, 1.0, new NetPlayerState { Position = new Vec3(0, 0, 1500) });

        // Re-enter after 3 seconds and 5 km jump -> snaps immediately instead of sliding across map.
        var respawned = new NetPlayerState { Position = new Vec3(5_000, 0, 1500) };
        interp.PushSample(100, 4.0, respawned);

        RemotePose pose = interp.Evaluate(4.0);
        Assert.Equal(5_000.0, pose.Position.X, 1e-9);
    }

    [Fact]
    public void PushAndEvaluate_DoNotAllocate()
    {
        var interp = new RemotePoseInterpolator();
        var stateA = new NetPlayerState { Position = new Vec3(10, 20, 1500), Orientation = Quat.Identity, Rpm = 2300 };
        var stateB = new NetPlayerState { Position = new Vec3(20, 40, 1500), Orientation = Quat.Identity, Rpm = 2310 };
        interp.PushSample(1, 0.0, stateA);
        interp.PushSample(2, 0.033, stateB);
        interp.Evaluate(0.05);

        uint tick = 3;
        double now = 0.066;
        long allocated = AllocationProbe.MinAllocatedBytes(() =>
        {
            interp.PushSample(tick++, now, stateA);
            _ = interp.Evaluate(now + 0.01);
            now += 0.033;
        });
        Assert.Equal(0L, allocated);
    }
}
