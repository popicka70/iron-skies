using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.Traffic;

namespace IronSkies.FlightModel.Tests;

public sealed class OnlineTrafficProxyMotionTests
{
    [Fact]
    public void FarAirProxy_GlidesSmoothlyAcrossFullTwoSecondIntervalAndDroppedPacket()
    {
        // Far ambient air proxies (15-45 km) update at 0.5 Hz (2.0 s interval); dropping one packet
        // produces a 4.0 s gap. The proxy must never stall at 1.5 s or lag 15 m behind target.
        const double speedMs = 90.0;
        const double headingRad = 1.1; // ENE
        double vx = DeterministicMath.Sin(headingRad) * speedMs;
        double vy = DeterministicMath.Cos(headingRad) * speedMs;

        double east = 0.0, north = 0.0, alt = 1400.0;
        double targetEast = 0.0, targetNorth = 0.0, targetAlt = 1400.0;
        double visualHeading = headingRad;
        double age = 0.0;

        const double frameDt = 1.0 / 120.0;
        double minSpeed = double.PositiveInfinity;
        double maxSpeed = 0.0;
        double maxTrackErr = 0.0;

        // Delta arrivals: t = 2.0 s, then drop t = 4.0 s, next arrives at t = 6.0 s (4.0 s gap!), then t = 8.0 s.
        double[] deltaTimes = [2.0, 6.0, 8.0];
        int nextDelta = 0;

        for (double t = 0.0; t < 8.5; t += frameDt)
        {
            if (nextDelta < deltaTimes.Length && t >= deltaTimes[nextDelta])
            {
                // Apply wire-quantized AirProxyDelta (1 m position, 1.4 deg heading, 2 m/s speed).
                double trueE = vx * t;
                double trueN = vy * t;
                targetEast = System.Math.Round(trueE);
                targetNorth = System.Math.Round(trueN);
                age = 0.0;
                nextDelta++;
            }

            double prevE = east;
            double prevN = north;
            OnlineTrafficProxyMotion.Step(
                TrafficDomain.Air,
                moving: true,
                speedMs,
                headingRad,
                frameDt,
                anchorEastM: 0.0,
                anchorNorthM: 0.0,
                ref age,
                ref targetEast,
                ref targetNorth,
                targetAlt,
                ref east,
                ref north,
                ref alt,
                ref visualHeading);

            double frameSpeed = DeterministicMath.Sqrt((east - prevE) * (east - prevE) + (north - prevN) * (north - prevN)) / frameDt;
            if (t <= 5.5) // Within full 3.5 s dead-reckoning window (including the 2.0 s FarAir interval + 1.5 s into drop)
            {
                if (frameSpeed < minSpeed) minSpeed = frameSpeed;
                if (frameSpeed > maxSpeed) maxSpeed = frameSpeed;
            }

            double err = DeterministicMath.Sqrt((east - vx * (t + frameDt)) * (east - vx * (t + frameDt))
                + (north - vy * (t + frameDt)) * (north - vy * (t + frameDt)));
            if (t <= 5.5 && err > maxTrackErr)
            {
                maxTrackErr = err;
            }
        }

        // Old OnlineTrafficMaxExtrapolationSec = 1.5 stalled to 0 m/s for 0.5 s every 2.0 s and lagged ~15 m!
        Assert.InRange(minSpeed, speedMs * 0.90, speedMs * 1.05);
        Assert.InRange(maxSpeed, speedMs * 0.95, speedMs * 1.15);
        Assert.True(maxTrackErr < 2.0, $"Steady-state tracking lag was {maxTrackErr:F2} m (expected < 2.0 m).");
    }

    [Fact]
    public void AirProxy_DeceleratesToCleanHaltAfterSilenceCeiling()
    {
        double east = 0.0, north = 0.0, alt = 1200.0;
        double targetEast = 0.0, targetNorth = 0.0;
        double visualHeading = 0.0;
        double age = 0.0;

        for (int i = 0; i < 600; i++) // 6.0 s with zero deltas
        {
            OnlineTrafficProxyMotion.Step(
                TrafficDomain.Air,
                moving: true,
                speedMs: 80.0,
                headingRad: 0.0,
                dt: 0.01,
                anchorEastM: 0.0,
                anchorNorthM: 0.0,
                ref age,
                ref targetEast,
                ref targetNorth,
                targetAltitudeM: 1200.0,
                ref east,
                ref north,
                ref alt,
                ref visualHeading);
        }

        double northAt6s = north;
        OnlineTrafficProxyMotion.Step(
            TrafficDomain.Air, true, 80.0, 0.0, 0.05, 0.0, 0.0,
            ref age, ref targetEast, ref targetNorth, 1200.0,
            ref east, ref north, ref alt, ref visualHeading);

        // Halted cleanly past AirMaxExtrapolationSeconds (4.5 s); total travel = 80 * (3.5 + 0.5 * 1.0) = 320 m.
        Assert.InRange(northAt6s, 315.0, 325.0);
        Assert.InRange(DeterministicMath.Abs(north - northAt6s), 0.0, 0.01);
    }

    [Fact]
    public void PreAckSpawnRepeat_DoesNotSnapCruisingProxy_WhileTurnaroundDoesSnap()
    {
        // Same heading, 20 m delta (0.25 s pre-ack repeat): converge smoothly without snapping.
        Assert.False(OnlineTrafficProxyMotion.ShouldSnapOnSpawnRepeat(
            currentEastM: 100.0, currentNorthM: 200.0, currentHeadingRad: 0.5,
            newEastM: 110.0, newNorthM: 217.0, newHeadingRad: 0.52));

        // Corridor turnaround (HeadingRev++ -> 180 deg flip): snap cleanly.
        Assert.True(OnlineTrafficProxyMotion.ShouldSnapOnSpawnRepeat(
            currentEastM: 100.0, currentNorthM: 200.0, currentHeadingRad: 0.5,
            newEastM: 100.0, newNorthM: 200.0, newHeadingRad: 0.5 + DeterministicMath.Pi));

        // Large jump (> 800 m): snap cleanly.
        Assert.True(OnlineTrafficProxyMotion.ShouldSnapOnSpawnRepeat(
            currentEastM: 0.0, currentNorthM: 0.0, currentHeadingRad: 0.5,
            newEastM: 900.0, newNorthM: 0.0, newHeadingRad: 0.5));
    }

    [Theory]
    [InlineData(TrafficDomain.Road, 11.0, 0.67)]
    [InlineData(TrafficDomain.Rail, 15.0, 0.67)]
    [InlineData(TrafficDomain.Sea, 8.0, 0.67)]
    public void SurfaceAndMaritimeProxies_AdvanceWithoutLagAcrossMidRangeUpdates(
        TrafficDomain domain, double speedMs, double updateIntervalSec)
    {
        const double headingRad = 0.4;
        double vx = DeterministicMath.Sin(headingRad) * speedMs;
        double vy = DeterministicMath.Cos(headingRad) * speedMs;
        double east = 0.0, north = 0.0, alt = 0.0;
        double anchorEast = 0.0, anchorNorth = 0.0;
        double targetEast = 0.0, targetNorth = 0.0;
        double visualHeading = headingRad;
        double age = 0.0;

        const double frameDt = 1.0 / 60.0;
        double nextUpdate = updateIntervalSec;
        double maxErr = 0.0;
        for (double t = 0.0; t < 3.0; t += frameDt)
        {
            if (t >= nextUpdate)
            {
                anchorEast = targetEast = vx * t;
                anchorNorth = targetNorth = vy * t;
                age = 0.0;
                nextUpdate += updateIntervalSec;
            }

            OnlineTrafficProxyMotion.Step(
                domain, true, speedMs, headingRad, frameDt,
                anchorEast, anchorNorth, ref age,
                ref targetEast, ref targetNorth, 0.0,
                ref east, ref north, ref alt, ref visualHeading);

            double err = DeterministicMath.Sqrt((east - vx * (t + frameDt)) * (east - vx * (t + frameDt))
                + (north - vy * (t + frameDt)) * (north - vy * (t + frameDt)));
            if (err > maxErr) maxErr = err;
        }

        Assert.True(maxErr < 0.25, $"Expected < 0.25 m tracking error for {domain}, got {maxErr:F3} m.");
    }

    [Fact]
    public void Step_AllocatesZeroBytes()
    {
        double east = 0.0, north = 0.0, alt = 1000.0;
        double targetEast = 5.0, targetNorth = 3.0;
        double visualHeading = 0.2;
        double age = 0.1;

        long allocated = AllocationProbe.MinAllocatedBytes(() =>
        {
            OnlineTrafficProxyMotion.Step(
                TrafficDomain.Air, true, 85.0, 0.25, 1.0 / 120.0, 0.0, 0.0,
                ref age, ref targetEast, ref targetNorth, 1000.0,
                ref east, ref north, ref alt, ref visualHeading);
        });

        Assert.Equal(0L, allocated);
    }
}
