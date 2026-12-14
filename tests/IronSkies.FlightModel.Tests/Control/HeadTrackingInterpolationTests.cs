using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Tests.Control;

/// <summary>
/// Spec 0038 L7: render-time sampling of the head-tracking packet stream. Every test builds a
/// synthetic packet timeline (rate, jitter, a lost packet, a pause) and "draws" frames at 160 Hz.
/// </summary>
public sealed class HeadTrackingInterpolationTests
{
    private const double FrameSeconds = 1.0 / 160.0;
    private const double SweepHz = 0.25;
    private const double SweepDeg = 20.0;
    private const double CentreYawDeg = 90.0;
    private const double RadToDeg = 180.0 / DeterministicMath.Pi;

    private static readonly CockpitHeadBox Box = CockpitHeadBox.TightFighter;

    private static double Sweep(double t) =>
        CentreYawDeg + SweepDeg * DeterministicMath.Sin(2.0 * DeterministicMath.Pi * SweepHz * t);

    private static double SweepRate(double t) =>
        SweepDeg * 2.0 * DeterministicMath.Pi * SweepHz * DeterministicMath.Cos(2.0 * DeterministicMath.Pi * SweepHz * t);

    private static HeadTrackingRawSample Packet(double arrival, double yawDeg) =>
        new(0.0, 0.0, 0.0, yawDeg, 0.0, 0.0, arrival);

    /// <summary>Deterministic uniform noise in [-1, 1].</summary>
    private sealed class Noise
    {
        private ulong _state = 0x9E3779B97F4A7C15UL;

        public double Next()
        {
            _state = _state * 6364136223846793005UL + 1442695040888963407UL;
            return ((_state >> 11) / (double)(1UL << 53)) * 2.0 - 1.0;
        }
    }

    /// <summary>
    /// Packets of a sweep sampled on the nominal clock and delivered a mean <paramref name="jitterSeconds"/>
    /// late with up to that much jitter either way, in arrival order (a tracker pipeline: capture is
    /// regular, processing and the socket are not).
    /// </summary>
    private static List<HeadTrackingRawSample> SweepPackets(double hz, double jitterSeconds, double seconds, int skipIndex = -1)
    {
        var packets = new List<HeadTrackingRawSample>();
        var noise = new Noise();
        double last = double.NegativeInfinity;
        int count = (int)(seconds * hz);
        for (int k = 0; k < count; k++)
        {
            double nominal = k / hz;
            double arrival = nominal + jitterSeconds + jitterSeconds * noise.Next();
            arrival = DeterministicMath.Max(arrival, last + 5e-5);
            last = arrival;
            if (k != skipIndex)
            {
                packets.Add(Packet(arrival, Sweep(nominal)));
            }
        }

        return packets;
    }

    /// <summary>Per-frame view yaw (degrees, the model's sign flipped back) from 1 s on.</summary>
    private static (List<double> Times, List<double> Yaw) DrawFrames(
        HeadTrackingModel model, List<HeadTrackingRawSample> packets, double fromSeconds, double toSeconds)
    {
        var times = new List<double>();
        var yaws = new List<double>();
        int next = 0;
        for (double now = fromSeconds; now < toSeconds; now += FrameSeconds)
        {
            while (next < packets.Count && packets[next].TimestampSeconds <= now)
            {
                model.UpdateSample(packets[next++]);
            }

            HeadTrackingPose pose = model.Evaluate(now, in Box, true, true);
            Assert.True(pose.IsActive);
            times.Add(now);
            yaws.Add(-pose.YawRad * RadToDeg);
        }

        return (times, yaws);
    }

    /// <summary>RMS of (step - ideal step) over the RMS of the ideal step; ideal = rate at the drawn time.</summary>
    private static (double ErrorShare, double ZeroStepShare) StepError(
        List<double> times, List<double> yaws, double latencySeconds)
    {
        double errSquares = 0.0;
        double idealSquares = 0.0;
        int zero = 0;
        int moving = 0;
        for (int i = 1; i < yaws.Count; i++)
        {
            double step = yaws[i] - yaws[i - 1];
            double rate = SweepRate(0.5 * (times[i] + times[i - 1]) - latencySeconds);
            double ideal = rate * (times[i] - times[i - 1]);
            errSquares += (step - ideal) * (step - ideal);
            idealSquares += ideal * ideal;
            if (DeterministicMath.Abs(ideal) > 0.002)
            {
                moving++;
                if (DeterministicMath.Abs(step) < 1e-4)
                {
                    zero++;
                }
            }
        }

        return (DeterministicMath.Sqrt(errSquares / idealSquares), zero / (double)moving);
    }

    [Fact]
    public void Latest_SixtyHertzFeedAtOneSixtyFps_RepeatsPoses()
    {
        var model = new HeadTrackingModel { Sampling = HeadTrackingSampling.Latest };
        List<HeadTrackingRawSample> packets = SweepPackets(60.0, 0.0, 6.0);

        (List<double> times, List<double> yaws) = DrawFrames(model, packets, 1.0, 5.0);
        (double error, double zeroSteps) = StepError(times, yaws, 0.0);

        Assert.InRange(zeroSteps, 0.5, 0.75);
        Assert.True(error > 0.9, $"error share {error:F2}");
    }

    [Fact]
    public void Interpolate_RegularSixtyHertzRamp_IsTheRampOnePacketIntervalLate()
    {
        const double rateDegPerSecond = 10.0;
        const double interval = 1.0 / 60.0;
        var model = new HeadTrackingModel { Sampling = HeadTrackingSampling.Interpolate };
        var packets = new List<HeadTrackingRawSample>();
        for (int k = 0; k < 400; k++)
        {
            packets.Add(Packet(k * interval, rateDegPerSecond * k * interval));
        }

        (List<double> times, List<double> yaws) = DrawFrames(model, packets, 1.0, 5.0);

        Assert.Equal(interval, model.PacketIntervalSeconds, 9);
        Assert.Equal(interval, model.RenderDelaySeconds, 9);
        for (int i = 0; i < times.Count; i++)
        {
            Assert.Equal(rateDegPerSecond * (times[i] - interval), yaws[i], 6);
            if (i > 0)
            {
                Assert.Equal(rateDegPerSecond * FrameSeconds, yaws[i] - yaws[i - 1], 6);
            }
        }
    }

    [Theory]
    [InlineData(30.0, 0.0)]
    [InlineData(60.0, 0.0)]
    [InlineData(120.0, 0.0)]
    [InlineData(250.0, 0.0)]
    [InlineData(30.0, 0.003)]
    [InlineData(60.0, 0.003)]
    [InlineData(120.0, 0.003)]
    [InlineData(250.0, 0.003)]
    public void Interpolate_Sweep_StepErrorIsAFractionOfTheLatestPacketError(double hz, double jitter)
    {
        List<HeadTrackingRawSample> packets = SweepPackets(hz, jitter, 12.0);

        var latest = new HeadTrackingModel { Sampling = HeadTrackingSampling.Latest };
        (List<double> lt, List<double> ly) = DrawFrames(latest, packets, 1.0, 10.0);
        (double latestError, _) = StepError(lt, ly, jitter);

        var interpolated = new HeadTrackingModel { Sampling = HeadTrackingSampling.Interpolate };
        (List<double> it, List<double> iy) = DrawFrames(interpolated, packets, 1.0, 10.0);
        (double error, double zeroSteps) = StepError(it, iy, jitter + interpolated.RenderDelaySeconds);

        Assert.True(error < 0.06, $"{hz} Hz jitter {jitter}: error share {error:F3}");
        Assert.True(error * 5.0 < latestError, $"{hz} Hz jitter {jitter}: {error:F3} against latest {latestError:F3}");
        Assert.True(zeroSteps < 0.01, $"{hz} Hz jitter {jitter}: {zeroSteps:P1} frames repeat the pose");
        Assert.InRange(interpolated.PacketIntervalSeconds, 0.97 / hz, 1.03 / hz);
    }

    [Fact]
    public void Interpolate_DelayIsOnePacketIntervalPlusTheJitterAllowance()
    {
        foreach (double hz in new[] { 30.0, 60.0, 120.0, 250.0 })
        {
            double interval = 1.0 / hz;

            var steady = new HeadTrackingModel { Sampling = HeadTrackingSampling.Interpolate };
            DrawFrames(steady, SweepPackets(hz, 0.0, 6.0), 1.0, 5.0);
            Assert.Equal(interval, steady.RenderDelaySeconds, 6);

            var jittery = new HeadTrackingModel { Sampling = HeadTrackingSampling.Interpolate };
            DrawFrames(jittery, SweepPackets(hz, 0.003, 6.0), 1.0, 5.0);
            Assert.InRange(jittery.RenderDelaySeconds, interval, 2.0 * interval);
            Assert.InRange(jittery.PacketIntervalSeconds, 0.97 * interval, 1.03 * interval);
            Assert.InRange(jittery.ArrivalJitterSeconds, 0.0005, 0.003);
        }
    }

    [Theory]
    [InlineData(30.0)]
    [InlineData(60.0)]
    [InlineData(120.0)]
    public void Interpolate_OneLostPacket_IsBridgedWithoutAGlitch(double hz)
    {
        const double rateDegPerSecond = 10.0;
        double interval = 1.0 / hz;
        var model = new HeadTrackingModel { Sampling = HeadTrackingSampling.Interpolate };
        var packets = new List<HeadTrackingRawSample>();
        for (int k = 0; k < (int)(6.0 * hz); k++)
        {
            if (k != (int)(2.0 * hz))
            {
                packets.Add(Packet(k * interval, rateDegPerSecond * k * interval));
            }
        }

        (List<double> times, List<double> yaws) = DrawFrames(model, packets, 1.0, 5.0);

        Assert.Equal(interval, model.PacketIntervalSeconds, 9);
        for (int i = 0; i < times.Count; i++)
        {
            // A ramp is interpolated and extrapolated exactly: the missing packet is invisible.
            Assert.Equal(rateDegPerSecond * (times[i] - interval), yaws[i], 6);
        }
    }

    [Fact]
    public void Interpolate_TrackerSwitchesToHalfTheRate_RelearnsTheInterval()
    {
        const double rateDegPerSecond = 10.0;
        var model = new HeadTrackingModel { Sampling = HeadTrackingSampling.Interpolate };
        var packets = new List<HeadTrackingRawSample>();
        double t = 0.0;
        for (; t < 2.0; t += 1.0 / 60.0)
        {
            packets.Add(Packet(t, rateDegPerSecond * t));
        }

        for (; t < 6.0; t += 1.0 / 30.0)
        {
            packets.Add(Packet(t, rateDegPerSecond * t));
        }

        var yaws = new List<double>();
        var times = new List<double>();
        int next = 0;
        for (double now = 1.0; now < 5.5; now += FrameSeconds)
        {
            while (next < packets.Count && packets[next].TimestampSeconds <= now)
            {
                model.UpdateSample(packets[next++]);
            }

            HeadTrackingPose pose = model.Evaluate(now, in Box, true, true);
            times.Add(now);
            yaws.Add(-pose.YawRad * RadToDeg);
        }

        Assert.Equal(1.0 / 30.0, model.PacketIntervalSeconds, 6);
        Assert.Equal(1.0 / 30.0, model.RenderDelaySeconds, 6);
        for (int i = 0; i < times.Count; i++)
        {
            if (times[i] > 3.5)
            {
                Assert.Equal(rateDegPerSecond * (times[i] - 1.0 / 30.0), yaws[i], 6);
            }
        }

        // Through the switch the ramp never goes backwards and jumps once, by less than the old render
        // delay (the timeline restarts at the newest packet: 16.7 ms of motion, 2.7 frames).
        int jumps = 0;
        for (int i = 1; i < yaws.Count; i++)
        {
            double step = yaws[i] - yaws[i - 1];
            Assert.InRange(step, -1e-9, rateDegPerSecond * FrameSeconds * 4.5);
            if (step > rateDegPerSecond * FrameSeconds * 1.5)
            {
                jumps++;
            }
        }

        Assert.True(jumps <= 1, $"{jumps} jumps");
    }

    [Fact]
    public void Interpolate_PauseAndResume_SnapsToTheNewPoseWithoutGliding()
    {
        const double interval = 1.0 / 60.0;
        var model = new HeadTrackingModel { Sampling = HeadTrackingSampling.Interpolate };
        var packets = new List<HeadTrackingRawSample>();
        for (int k = 0; k < 120; k++)
        {
            packets.Add(Packet(k * interval, 0.0));
        }

        for (int k = 0; k < 120; k++)
        {
            packets.Add(Packet(2.6 + k * interval, 40.0));
        }

        var yaws = new List<double>();
        int next = 0;
        for (double now = 1.0; now < 4.0; now += FrameSeconds)
        {
            while (next < packets.Count && packets[next].TimestampSeconds <= now)
            {
                model.UpdateSample(packets[next++]);
            }

            HeadTrackingPose pose = model.Evaluate(now, in Box, true, true);
            Assert.True(pose.IsActive);
            double yaw = -pose.YawRad * RadToDeg;
            if (now < 2.5)
            {
                // Silent but inside the timeout: holds the last pose.
                Assert.Equal(0.0, yaw, 9);
            }
            else if (now >= 2.6 + interval)
            {
                Assert.Equal(40.0, yaw, 9);
            }

            yaws.Add(yaw);
        }

        // Never a frame between the two poses.
        foreach (double yaw in yaws)
        {
            Assert.True(yaw < 1e-9 || yaw > 40.0 - 1e-9, $"glide frame at {yaw}");
        }
    }

    [Fact]
    public void Interpolate_Recenter_ZeroesTheHeadWhereItIsNow()
    {
        const double interval = 1.0 / 60.0;
        var model = new HeadTrackingModel { Sampling = HeadTrackingSampling.Interpolate };
        for (int k = 0; k < 60; k++)
        {
            model.UpdateSample(Packet(k * interval, 10.0));
        }

        model.Recenter();
        for (int k = 60; k < 120; k++)
        {
            model.UpdateSample(Packet(k * interval, 10.0 + 6.0));
        }

        // The head moved 6 degrees right after the recenter; a still head shows exactly 6.
        HeadTrackingPose pose = model.Evaluate(120 * interval + 0.5 * interval, in Box, true, true);
        Assert.Equal(-6.0 * DeterministicMath.DegToRad, pose.YawRad, 9);
    }

    [Fact]
    public void Interpolate_YawAcrossPlusMinus180_TakesTheShortWay()
    {
        var model = new HeadTrackingModel { Sampling = HeadTrackingSampling.Interpolate };
        const double interval = 1.0 / 60.0;
        model.UpdateSample(Packet(0.0, 178.0));
        model.UpdateSample(Packet(interval, 180.0));
        model.UpdateSample(Packet(2 * interval, -178.0));

        // Render time 1.5 intervals: halfway between 180 and -178, i.e. 181 (= -179), never ~1.
        double now = 1.5 * interval + model.RenderDelaySeconds;
        HeadTrackingPose pose = model.Evaluate(now, in Box, true, true);

        Assert.Equal(-CockpitLookModel.MaxYawRadians, pose.YawRad, 9);
    }

    [Fact]
    public void Interpolate_SixDof_InterpolatesTranslationPitchAndRollToo()
    {
        const double interval = 1.0 / 60.0;
        var model = new HeadTrackingModel { Sampling = HeadTrackingSampling.Interpolate };
        for (int k = 0; k < 30; k++)
        {
            double t = k * interval;
            model.UpdateSample(new HeadTrackingRawSample(
                1.0 * t, -0.5 * t, 1.5 * t, 0.0, 5.0 * t, 4.0 * t, t));
        }

        double now = 29 * interval + 0.4 * interval;
        double renderTime = now - interval;
        HeadTrackingPose pose = model.Evaluate(now, in Box, true, true);

        Assert.Equal(1.0 * renderTime * 0.01, pose.OffsetXM, 9);
        Assert.Equal(-0.5 * renderTime * 0.01, pose.OffsetYM, 9);
        Assert.Equal(1.5 * renderTime * 0.01, pose.OffsetZM, 9);
        Assert.Equal(5.0 * renderTime * DeterministicMath.DegToRad, pose.PitchRad, 9);
        Assert.Equal(-4.0 * renderTime * DeterministicMath.DegToRad * HeadTrackingModel.DefaultRollScale, pose.RollRad, 9);
    }

    [Fact]
    public void Interpolate_BackwardsTimestampOrLongSilence_RestartsTheTimeline()
    {
        const double interval = 1.0 / 60.0;
        var model = new HeadTrackingModel { Sampling = HeadTrackingSampling.Interpolate };
        for (int k = 0; k < 30; k++)
        {
            model.UpdateSample(Packet(10.0 + k * interval, 0.0));
        }

        Assert.True(model.PacketIntervalSeconds > 0.0);

        model.UpdateSample(Packet(1.0, 0.0));
        Assert.Equal(0.0, model.PacketIntervalSeconds);
        Assert.Equal(0.0, model.RenderDelaySeconds);

        model.Reset();
        Assert.False(model.HasSample);
        Assert.False(model.Evaluate(1.0, in Box, true, true).IsActive);
    }

    [Fact]
    public void Interpolate_HotPath_AllocatesZeroBytes()
    {
        List<HeadTrackingRawSample> packets = SweepPackets(60.0, 0.003, 12.0);
        var model = new HeadTrackingModel { Sampling = HeadTrackingSampling.Interpolate };
        int next = 0;
        double now = 1.0;
        for (; now < 3.0; now += FrameSeconds)
        {
            while (next < packets.Count && packets[next].TimestampSeconds <= now)
            {
                model.UpdateSample(packets[next++]);
            }

            _ = model.Evaluate(now, in Box, true, true);
        }

        long allocated = AllocationProbe.MinAllocatedBytes(() =>
        {
            double t = now;
            int i = next;
            for (int frame = 0; frame < 1000; frame++, t += FrameSeconds)
            {
                while (i < packets.Count && packets[i].TimestampSeconds <= t)
                {
                    model.UpdateSample(packets[i++]);
                }

                _ = model.Evaluate(t, in Box, true, true);
            }
        });

        Assert.Equal(0, allocated);
    }

    [Fact]
    public void SampleRing_DeliversEveryPacketOldestFirst_AndLatestWithoutConsuming()
    {
        var ring = new HeadTrackingSampleRing();
        var model = new HeadTrackingModel { Sampling = HeadTrackingSampling.Interpolate };
        Assert.False(ring.TryCopyLatest(out _));
        Assert.Equal(0, ring.DrainInto(model));

        for (int k = 0; k < 5; k++)
        {
            ring.Publish(Packet(k / 60.0, k));
        }

        Assert.True(ring.TryCopyLatest(out HeadTrackingRawSample latest));
        Assert.Equal(4.0, latest.YawDeg);
        Assert.Equal(5, ring.DrainInto(model));
        Assert.Equal(0, ring.DrainInto(model));
        Assert.True(ring.TryCopyLatest(out latest));
        Assert.Equal(4.0, latest.YawDeg);
        Assert.Equal(1.0 / 60.0, model.PacketIntervalSeconds, 9);

        ring.Publish(Packet(5 / 60.0, 5.0));
        Assert.Equal(1, ring.DrainInto(model));
        Assert.Equal(6, ring.Written);
    }

    [Fact]
    public void SampleRing_ConsumerThatFellBehind_KeepsTheNewestPacketsInOrder()
    {
        var ring = new HeadTrackingSampleRing();
        for (int k = 0; k < 1000; k++)
        {
            ring.Publish(Packet(k * 0.004, k));
        }

        Assert.True(ring.TryDequeue(out HeadTrackingRawSample first));
        Assert.Equal(1000 - HeadTrackingSampleRing.ResyncKeep, first.YawDeg);
        int more = 0;
        double previous = first.YawDeg;
        while (ring.TryDequeue(out HeadTrackingRawSample sample))
        {
            Assert.Equal(previous + 1.0, sample.YawDeg);
            previous = sample.YawDeg;
            more++;
        }

        Assert.Equal(HeadTrackingSampleRing.ResyncKeep - 1, more);
        Assert.Equal(999.0, previous);
    }

    [Fact]
    public void SampleRing_ProducerThread_NeverTearsOrReordersPackets()
    {
        var ring = new HeadTrackingSampleRing();
        const int total = 300_000;
        var producer = new Thread(() =>
        {
            for (int k = 1; k <= total; k++)
            {
                // Every field derives from k, so a torn copy shows as a mismatch.
                ring.Publish(new HeadTrackingRawSample(k, 2.0 * k, 3.0 * k, 4.0 * k, 5.0 * k, 6.0 * k, k * 1e-6));
                if ((k & 1023) == 0)
                {
                    Thread.Yield();
                }
            }
        });

        producer.Start();
        double last = 0.0;
        long delivered = 0;
        long deadline = Environment.TickCount64 + 60_000;
        while (last < total && Environment.TickCount64 < deadline)
        {
            if (ring.TryDequeue(out HeadTrackingRawSample sample))
            {
                Assert.Equal(2.0 * sample.XCm, sample.YCm);
                Assert.Equal(3.0 * sample.XCm, sample.ZCm);
                Assert.Equal(4.0 * sample.XCm, sample.YawDeg);
                Assert.Equal(5.0 * sample.XCm, sample.PitchDeg);
                Assert.Equal(6.0 * sample.XCm, sample.RollDeg);
                Assert.True(sample.XCm > last, $"{sample.XCm} after {last}");
                last = sample.XCm;
                delivered++;
            }
            else
            {
                Thread.Yield();
            }

            if ((delivered & 255) == 0 && ring.TryCopyLatest(out HeadTrackingRawSample latest))
            {
                Assert.Equal(2.0 * latest.XCm, latest.YCm);
                Assert.Equal(6.0 * latest.XCm, latest.RollDeg);
            }
        }

        producer.Join();
        Assert.Equal((double)total, last);
        Assert.True(delivered > 0);
    }
}
