using System;
using IronSkies.FlightModel.Control;
using Xunit;

namespace IronSkies.FlightModel.Tests;

/// <summary>Spec 0038 L8: when Godot's delta smoothing may run (synthetic frame timelines).</summary>
public class FrameClockPolicyTests
{
    private const double Refresh = 159.98;

    [Fact]
    public void CandidatesAreWholeFpsCadencesWithFifoVsyncOnly()
    {
        Span<int> fps = stackalloc int[4];
        Assert.Equal(2, FrameClockPolicy.BuildCandidates(Refresh, 0, true, fps));
        Assert.Equal(160, fps[0]);
        Assert.Equal(80, fps[1]); // 53.33 is not a whole fps, 40 is below Godot's 50 fps estimator floor

        Assert.Equal(2, FrameClockPolicy.BuildCandidates(144.0, 0, true, fps));
        Assert.Equal(72, fps[1]);
        Assert.Equal(1, FrameClockPolicy.BuildCandidates(60.0, 0, true, fps));
        Assert.Equal(1, FrameClockPolicy.BuildCandidates(Refresh, 53, true, fps));
        Assert.Equal(53, fps[0]);
        Assert.Equal(1, FrameClockPolicy.BuildCandidates(Refresh, 160, true, fps));
        Assert.Equal(160, fps[0]);
        Assert.Equal(2, FrameClockPolicy.BuildCandidates(Refresh, 240, true, fps)); // VSync paces, not the cap
        Assert.Equal(1, FrameClockPolicy.BuildCandidates(0.0, 80, true, fps));      // refresh unknown, cap known
        Assert.Equal(0, FrameClockPolicy.BuildCandidates(0.0, 0, true, fps));
        Assert.Equal(0, FrameClockPolicy.BuildCandidates(Refresh, 0, false, fps));  // VSync off/adaptive/mailbox
        Assert.Equal(0, FrameClockPolicy.BuildCandidates(Refresh, 40, true, fps));
    }

    [Fact]
    public void HeldRefreshTurnsSmoothingOnAfterTwoWindowsAndKeepsIt()
    {
        var policy = Configured(0);
        var rng = new Random(1);
        int switches = 0;
        double onAtMs = double.NaN;
        double t = 0.0;
        // CPU-side intervals scatter around the refresh (p95 about +1 ms) while the mean holds it.
        for (int i = 0; i < 160 * 30; i++)
        {
            double jitter = (rng.NextDouble() - 0.5) * 2.0;
            double raw = 1000.0 / Refresh + (i % 2 == 0 ? jitter : -jitter);
            t += raw;
            if (policy.Push(raw, raw))
            {
                switches++;
                onAtMs = t;
            }
        }

        Assert.True(policy.Smoothing);
        Assert.Equal(1, switches);
        Assert.Equal(160, policy.CadenceFps);
        Assert.Equal(FrameClockReason.Held, policy.Reason);
        Assert.InRange(onAtMs, 2000.0, 3100.0);
    }

    [Fact]
    public void GpuBoundBetweenDivisorsNeverSmooths()
    {
        // Owner's case: Ultra at ~55.4 fps on 160 Hz, VSync on, no cap (16.1-20.8 ms frames).
        var policy = Configured(0);
        var rng = new Random(2);
        for (int i = 0; i < 55 * 60; i++)
        {
            double raw = 16.1 + rng.NextDouble() * 3.9;
            Assert.False(policy.Push(raw, raw));
        }

        Assert.False(policy.Smoothing);
    }

    [Fact]
    public void HeldCapSmoothsAndAStormThatBreaksItTurnsSmoothingOffInOneWindow()
    {
        var policy = Configured(53);
        var rng = new Random(3);
        Feed(policy, 1000.0 / 53, 1.0, 6000.0, rng);
        Assert.True(policy.Smoothing);
        Assert.Equal(53, policy.CadenceFps);

        // Storm: the GPU needs ~25 ms per frame, the 53 fps cap is no longer held.
        int switches = Feed(policy, 25.0, 2.0, 1100.0, rng);
        Assert.Equal(1, switches);
        Assert.False(policy.Smoothing);
        Assert.Equal(FrameClockReason.NotHeld, policy.Reason);
    }

    [Fact]
    public void SingleHitchDoesNotSwitch()
    {
        var policy = Configured(0);
        var rng = new Random(4);
        Feed(policy, 1000.0 / Refresh, 0.8, 4000.0, rng);
        Assert.True(policy.Smoothing);
        Assert.False(policy.Push(60.0, 60.0)); // OSM focus stall (H6)
        Assert.Equal(0, Feed(policy, 1000.0 / Refresh, 0.8, 5000.0, rng));
        Assert.True(policy.Smoothing);
    }

    [Fact]
    public void BorderlineWindowsCannotFlap()
    {
        // Every other window drifts 3.5 % off the cadence: one bad window is not enough to switch off.
        var policy = Configured(80);
        var rng = new Random(5);
        Feed(policy, 12.5, 0.5, 3500.0, rng);
        Assert.True(policy.Smoothing);
        int switches = 0;
        for (int w = 0; w < 30; w++)
        {
            switches += Feed(policy, w % 2 == 0 ? 12.5 * 1.035 : 12.5, 0.5, 1000.0, rng);
        }

        Assert.Equal(0, switches);
        Assert.True(policy.Smoothing);
    }

    [Fact]
    public void EngineClockDriftTripsTheGuardAndBacksOff()
    {
        // Godot's estimate can lock on a wrong whole fps (it never re-estimates once locked); the
        // smoothed engine clock then runs ahead of the wall clock. The guard turns smoothing off.
        var policy = Configured(0);
        double period = 1000.0 / Refresh;
        for (int i = 0; i < 600; i++)
        {
            policy.Push(period, period);
        }

        Assert.True(policy.Smoothing);
        bool tripped = false;
        double t = 0.0;
        for (int i = 0; i < 160 * 30 && !tripped; i++)
        {
            t += period;
            tripped = policy.Push(period, period * 1.01);
        }

        Assert.True(tripped);
        Assert.False(policy.Smoothing);
        Assert.Equal(FrameClockReason.ClockDrift, policy.Reason);
        // 25 ms of drift at 1 % after 2.5 s, confirmed at the next window end.
        Assert.InRange(t, 3000.0, 4600.0);
        Assert.True(System.Math.Abs(policy.ClockOffsetMs) <= 50.0);

        // Held windows do not turn it back on during the 10 s back-off; afterwards they do.
        for (int i = 0; i < (int)(9.0 * Refresh); i++)
        {
            policy.Push(period, period);
        }

        Assert.False(policy.Smoothing);
        for (int i = 0; i < (int)(3.0 * Refresh); i++)
        {
            policy.Push(period, period);
        }

        Assert.True(policy.Smoothing);
    }

    [Fact]
    public void RepeatedDriftTripsBackOffExponentially()
    {
        var policy = Configured(0);
        double period = 1000.0 / Refresh;
        var trips = new System.Collections.Generic.List<double>();
        double t = 0.0;
        for (int i = 0; i < (int)(200.0 * Refresh); i++)
        {
            t += period;
            if (policy.Push(period, period * 1.02) && policy.Reason == FrameClockReason.ClockDrift)
            {
                trips.Add(t);
            }
        }

        // 2 s to qualify + ~2.3 s to a confirmed 25 ms drift at 2 %, then 10, 20, 40, 80 s off.
        Assert.InRange(trips.Count, 4, 5);
        for (int i = 2; i < trips.Count; i++)
        {
            Assert.True(trips[i] - trips[i - 1] > 1.8 * (trips[i - 1] - trips[i - 2]) - 4000.0);
        }
    }

    [Fact]
    public void LongFrameSeenOneFrameApartByTheTwoClocksDoesNotTripTheGuard()
    {
        // A 60 ms stall inside the physics tick: the wall-clock interval and Godot's frame delta can
        // book it to neighbouring frames, so for one frame the clocks look 60 ms apart.
        var policy = Configured(0);
        double period = 1000.0 / Refresh;
        for (int i = 0; i < 600; i++)
        {
            policy.Push(period, period);
        }

        Assert.True(policy.Smoothing);
        int switches = 0;
        for (int k = 0; k < 20; k++)
        {
            for (int i = 0; i < 151; i++)
            {
                switches += policy.Push(period, period) ? 1 : 0;
            }

            switches += policy.Push(period + 60.0, period) ? 1 : 0;
            switches += policy.Push(period, period + 60.0) ? 1 : 0;
        }

        Assert.Equal(0, switches);
        Assert.True(policy.Smoothing);
    }

    [Fact]
    public void ConfigurationChangeTurnsSmoothingOffUntilReMeasured()
    {
        var policy = Configured(80);
        Feed(policy, 12.5, 0.3, 3000.0, new Random(6));
        Assert.True(policy.Smoothing);
        Assert.True(policy.Configure(Refresh, 53, true));
        Assert.False(policy.Smoothing);
        Assert.Equal(FrameClockReason.CadenceChanged, policy.Reason);
        Assert.False(policy.Configure(Refresh, 53, true)); // unchanged: no reset
        Feed(policy, 1000.0 / 53, 0.5, 3200.0, new Random(7));
        Assert.True(policy.Smoothing);
        Assert.Equal(53, policy.CadenceFps);

        policy.Configure(Refresh, 0, false); // VSync off: Godot smooths nothing
        Feed(policy, 1000.0 / Refresh, 0.3, 5000.0, new Random(8));
        Assert.False(policy.Smoothing);
        Assert.Equal(0, policy.CandidateCount);
    }

    [Fact]
    public void VariableRefreshBelowTheRefreshRateStaysOff()
    {
        // Fullscreen VRR, London Ultra: ~51.7 fps, frames 17-23 ms; no cadence to hold.
        var policy = Configured(0);
        Assert.Equal(0, Feed(policy, 19.3, 3.0, 60000.0, new Random(9)));
        Assert.False(policy.Smoothing);
    }

    private static FrameClockPolicy Configured(int capFps)
    {
        var policy = new FrameClockPolicy();
        policy.Configure(Refresh, capFps, true);
        return policy;
    }

    /// <summary>Feeds frames of <paramref name="meanMs"/> ± <paramref name="spreadMs"/> (mean preserved) for a duration.</summary>
    private static int Feed(FrameClockPolicy policy, double meanMs, double spreadMs, double durationMs, Random rng)
    {
        int switches = 0;
        double t = 0.0;
        for (int i = 0; t < durationMs; i++)
        {
            double jitter = (rng.NextDouble() - 0.5) * 2.0 * spreadMs;
            double raw = meanMs + (i % 2 == 0 ? jitter : -jitter);
            t += raw;
            if (policy.Push(raw, raw))
            {
                switches++;
            }
        }

        return switches;
    }
}
