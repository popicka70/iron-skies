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

        // Tier 2 update (10 ticks = 0.3333 s, velocity = 120 m/s north).
        interp.PushSample(10, 1.0, s0);
        interp.PushSample(20, 1.3333333, s1);

        // Must NOT jump to target at 0.033s; must glide smoothly across the 0.333s interval.
        RemotePose early = interp.Evaluate(1.3333333 + 0.0333333);
        Assert.InRange(early.Position.Y, 2.0, 6.0);

        RemotePose mid = interp.Evaluate(1.3333333 + 0.17);
        Assert.InRange(mid.Position.Y, 15.0, 24.0);

        // Right at the end of the interval (0.3333s), reaches s1 cleanly.
        RemotePose atEnd = interp.Evaluate(1.3333333 + 0.3333333);
        Assert.InRange(atEnd.Position.Y, 39.5, 40.5);

        // 27 ms past expected arrival of s2: continues smoothly along velocity vector instead of freezing.
        RemotePose past = interp.Evaluate(1.3333333 + 0.36);
        Assert.InRange(past.Position.Y, 41.5, 44.5);
    }

    [Fact]
    public void PacketJitterAndBurstArrivals_NeverStallOrSurge()
    {
        var interp = new RemotePoseInterpolator();
        Vec3 trueVel = new(100.0, 65.0, 8.0);
        double trueSpeed = trueVel.Length;
        Quat heading = Quat.FromHeading(DeterministicMath.Atan2(trueVel.X, trueVel.Y));

        // Realistic WAN jitter pattern (ms) including stalls followed by 3-packet bursts in one frame.
        double[] jitterPatternSec =
        [
            0.002, 0.005, 0.032, 0.001, 0.002, 0.048, 0.015, 0.001, 0.001, 0.025,
            0.004, 0.060, 0.028, 0.000, 0.003, 0.018, 0.002, 0.040, 0.008, 0.001,
        ];

        // Build server packet arrival schedule at 30 Hz with 0.5 m wire quantization.
        const int totalTicks = 90;
        var arrivals = new (uint Tick, double ArriveAt, NetPlayerState State)[totalTicks];
        double lastArrive = 0.0;
        for (int i = 0; i < totalTicks; i++)
        {
            uint tick = (uint)(10 + i);
            double tServer = i / RemotePoseInterpolator.ServerTickRateHz;
            double arrive = tServer + jitterPatternSec[i % jitterPatternSec.Length];
            if (arrive < lastArrive)
            {
                arrive = lastArrive; // Burst in same frame after delayed packet.
            }
            lastArrive = arrive;

            arrivals[i] = (tick, arrive, new NetPlayerState
            {
                Position = GlobeNetProtocol.QuantizePosition(trueVel * tServer + new Vec3(0, 0, 1500)),
                Orientation = heading,
                Rpm = 2400,
            });
        }

        // Render at 160 FPS (6.25 ms/frame) across 2.8 s, pushing packets as they arrive.
        const double frameDt = 1.0 / 160.0;
        int nextPkt = 0;
        Vec3 prevPos = Vec3.Zero;
        bool hasPrev = false;
        double minFrameSpeed = double.PositiveInfinity;
        double maxFrameSpeed = 0.0;
        int stalledFrames = 0;
        int surgedFrames = 0;

        for (double now = 0.0; now <= 2.8; now += frameDt)
        {
            while (nextPkt < arrivals.Length && arrivals[nextPkt].ArriveAt <= now)
            {
                interp.PushSample(arrivals[nextPkt].Tick, arrivals[nextPkt].ArriveAt, arrivals[nextPkt].State);
                nextPkt++;
            }

            if (now < 0.30)
            {
                continue; // Let initial stream establish past first 2 samples.
            }

            RemotePose pose = interp.Evaluate(now);
            if (hasPrev)
            {
                double frameSpeed = (pose.Position - prevPos).Length / frameDt;
                if (frameSpeed < minFrameSpeed) minFrameSpeed = frameSpeed;
                if (frameSpeed > maxFrameSpeed) maxFrameSpeed = frameSpeed;
                if (frameSpeed < trueSpeed * 0.5) stalledFrames++;
                if (frameSpeed > trueSpeed * 1.5) surgedFrames++;
            }

            prevPos = pose.Position;
            hasPrev = true;
        }

        Assert.Equal(0, stalledFrames);
        Assert.Equal(0, surgedFrames);
        Assert.InRange(minFrameSpeed, trueSpeed * 0.75, trueSpeed * 1.05);
        Assert.InRange(maxFrameSpeed, trueSpeed * 0.95, trueSpeed * 1.25);
    }

    [Theory]
    [InlineData(1u, 3)]   // Tier 0 (30 Hz): drop 3 consecutive packets (133 ms gap)
    [InlineData(3u, 1)]   // Tier 1 (10 Hz): drop 1 packet (200 ms gap)
    [InlineData(10u, 1)]  // Tier 2 (3 Hz): drop 1 packet (667 ms gap)
    public void DroppedPacketsAtEveryRelevanceTier_GlideSmoothlyAlongVelocityVector(uint tickStep, int droppedPackets)
    {
        var interp = new RemotePoseInterpolator();
        Vec3 vel = new(0.0, 120.0, 0.0);
        Quat orient = Quat.FromHeading(0.0);

        const double frameDt = 1.0 / 120.0;
        int dropStartPacket = 6;
        int totalPackets = 16;

        int nextPacketIdx = 0;
        Vec3 prevPos = Vec3.Zero;
        bool hasPrev = false;
        int frozenFrames = 0;
        double maxBackwardStep = 0.0;
        double minForwardSpeed = double.PositiveInfinity;
        double maxForwardSpeed = 0.0;

        double totalTime = (totalPackets - 1) * tickStep / RemotePoseInterpolator.ServerTickRateHz;
        double warmTime = 2.5 * tickStep / RemotePoseInterpolator.ServerTickRateHz;

        for (double now = 0.0; now <= totalTime; now += frameDt)
        {
            while (nextPacketIdx < totalPackets)
            {
                uint tick = 30u + (uint)(nextPacketIdx * tickStep);
                double pktTime = (nextPacketIdx * tickStep) / RemotePoseInterpolator.ServerTickRateHz;
                if (pktTime > now)
                {
                    break;
                }

                bool isDropped = nextPacketIdx >= dropStartPacket && nextPacketIdx < dropStartPacket + droppedPackets;
                if (!isDropped)
                {
                    interp.PushSample(tick, pktTime, new NetPlayerState
                    {
                        Position = GlobeNetProtocol.QuantizePosition(vel * pktTime + new Vec3(0, 0, 1500)),
                        Orientation = orient,
                        Rpm = 2400,
                    });
                }

                nextPacketIdx++;
            }

            if (now < warmTime)
            {
                continue;
            }

            RemotePose pose = interp.Evaluate(now);
            if (hasPrev)
            {
                double dy = pose.Position.Y - prevPos.Y;
                if (dy < -maxBackwardStep)
                {
                    maxBackwardStep = -dy;
                }

                double speed = dy / frameDt;
                if (speed < 1.0)
                {
                    frozenFrames++;
                }

                if (speed < minForwardSpeed) minForwardSpeed = speed;
                if (speed > maxForwardSpeed) maxForwardSpeed = speed;
            }

            prevPos = pose.Position;
            hasPrev = true;
        }

        Assert.Equal(0, frozenFrames);
        Assert.True(maxBackwardStep <= 1e-6, $"Aircraft stepped backward by {maxBackwardStep:F4} m.");
        // Even at Tier 2 with a 667 ms packet drop (easing smoothly past 250 ms), motion never freezes
        // or surges uncontrollably.
        Assert.True(minForwardSpeed > (tickStep >= 10u ? 30.0 : 90.0),
            $"Min forward speed dropped to {minForwardSpeed:F2} m/s at tickStep={tickStep}.");
        Assert.True(maxForwardSpeed < 155.0,
            $"Max forward speed surged to {maxForwardSpeed:F2} m/s at tickStep={tickStep}.");
    }

    [Fact]
    public void QuantizedHalfMeterLattice_SmoothsSlowAndClimbingStairStepping()
    {
        var interp = new RemotePoseInterpolator();
        // Slow climb + angled cruise: Z advances only 0.167 m/tick (< 0.25 m delta threshold),
        // which raw linear interpolation turned into 0 m/s -> 15 m/s stair-steps!
        Vec3 trueVel = new(95.0, 6.0, 5.0);
        Vec3 lastSentPos = Vec3.Zero;

        const double frameDt = 1.0 / 120.0;
        int nextTick = 0;
        Vec3 prevPos = Vec3.Zero;
        bool hasPrev = false;
        double maxClimbSpeed = 0.0;
        double minClimbSpeed = double.PositiveInfinity;

        for (double now = 0.0; now <= 2.5; now += frameDt)
        {
            while (nextTick / RemotePoseInterpolator.ServerTickRateHz <= now)
            {
                double t = nextTick / RemotePoseInterpolator.ServerTickRateHz;
                Vec3 exact = trueVel * t + new Vec3(0, 0, 500.0);
                Vec3 quant = GlobeNetProtocol.QuantizePosition(exact);
                // Replicate NetProtocol's Near(0.25) delta omission per axis / overall.
                if (nextTick == 0
                    || DeterministicMath.Abs(quant.X - lastSentPos.X) > 0.25
                    || DeterministicMath.Abs(quant.Y - lastSentPos.Y) > 0.25
                    || DeterministicMath.Abs(quant.Z - lastSentPos.Z) > 0.25)
                {
                    lastSentPos = quant;
                }

                interp.PushSample((uint)(100 + nextTick), t, new NetPlayerState
                {
                    Position = lastSentPos,
                    Orientation = Quat.FromHeading(DeterministicMath.Atan2(trueVel.X, trueVel.Y)),
                });
                nextTick++;
            }

            if (now < 0.35 || now > 2.2)
            {
                continue;
            }

            RemotePose pose = interp.Evaluate(now);
            if (hasPrev)
            {
                double vz = (pose.Position.Z - prevPos.Z) / frameDt;
                if (vz > maxClimbSpeed) maxClimbSpeed = vz;
                if (vz < minClimbSpeed) minClimbSpeed = vz;
            }

            prevPos = pose.Position;
            hasPrev = true;
        }

        // Old linear interpolator had vz oscillating between 0 m/s and 15 m/s (3x true 5 m/s).
        Assert.InRange(minClimbSpeed, 2.0, 6.0);
        Assert.InRange(maxClimbSpeed, 4.0, 9.0);
    }

    [Fact]
    public void CurvedTurnExtrapolation_FollowsArcAndRemainsBoundedOnHardTurn()
    {
        // Part 1: Realistic 3.5G banked right turn at Tier 1 (10 Hz), then a 150 ms packet gap.
        var turnInterp = new RemotePoseInterpolator();
        const double speed = 130.0;
        const double omega = 0.28; // ~16 deg/s turn rate, radius ~464 m
        const double radius = speed / omega;

        for (int i = 0; i < 8; i++)
        {
            uint tick = (uint)(10 + i * 3);
            double t = (i * 3) / RemotePoseInterpolator.ServerTickRateHz;
            double theta = omega * t;
            Vec3 pos = new(radius * (1.0 - DeterministicMath.Cos(theta)), radius * DeterministicMath.Sin(theta), 1500.0);
            turnInterp.PushSample(tick, t, new NetPlayerState
            {
                Position = pos,
                Orientation = Quat.FromHeading(theta),
            });
        }

        // Evaluate 120 ms past the last packet's server time: curved extrapolation stays close to true arc.
        double lastArr = (7 * 3) / RemotePoseInterpolator.ServerTickRateHz;
        double evalLocal = lastArr + turnInterp.PlayoutDelaySeconds + 0.12;
        double trueT = lastArr + 0.12;
        double trueTheta = omega * trueT;
        Vec3 trueArcPos = new(
            radius * (1.0 - DeterministicMath.Cos(trueTheta)),
            radius * DeterministicMath.Sin(trueTheta),
            1500.0);
        RemotePose curved = turnInterp.Evaluate(evalLocal);
        Assert.True((curved.Position - trueArcPos).Length < 2.5,
            $"Curved extrapolation error {(curved.Position - trueArcPos).Length:F2} m exceeded 2.5 m.");

        // Part 2: Extreme 90-degree turn in 0.33 s followed by prolonged packet silence -> bounded & stops cleanly.
        var hardTurn = new RemotePoseInterpolator();
        var s0 = new NetPlayerState { Position = new Vec3(0, 0, 1500), Orientation = Quat.FromHeading(0.0) };
        var s1 = new NetPlayerState { Position = new Vec3(20, 30, 1500), Orientation = Quat.FromHeading(DeterministicMath.HalfPi) };
        hardTurn.PushSample(10, 1.0, s0);
        hardTurn.PushSample(20, 1.3333333, s1);

        RemotePose late2s = hardTurn.Evaluate(2.0);
        RemotePose late10s = hardTurn.Evaluate(10.0);

        // Must stop cleanly after the bounded dead-reckoning ceiling (identical at 2 s and 10 s),
        // and curve eastward (+X) instead of shooting sideways north (+Y).
        Assert.Equal(late2s.Position.X, late10s.Position.X, 1e-9);
        Assert.Equal(late2s.Position.Y, late10s.Position.Y, 1e-9);
        Assert.True(late2s.Position.X > s1.Position.X, "Expected eastward continuation along exit heading.");
        Assert.True(late2s.Position.Y - s1.Position.Y < 5.0,
            $"Hard turn overshot sideways north by {late2s.Position.Y - s1.Position.Y:F2} m.");
        Assert.True((late2s.Position - s1.Position).Length < 20.0,
            $"Hard turn extrapolation drifted {(late2s.Position - s1.Position).Length:F2} m.");
    }

    [Fact]
    public void GlobeEcefCoordinates_MaintainPrecisionAndSmoothVelocity()
    {
        var interp = new RemotePoseInterpolator();
        // Realistic European WGS84 ECEF (~6,371 km from Earth centre) flying tangentially at 150 m/s.
        Vec3 ecefOrigin = new(4_182_804.0, -35_210.5, 4_796_815.5);
        Vec3 ecefVel = new(-92.0, 118.0, 14.0);
        double trueSpeed = ecefVel.Length;
        Quat ecefOri = new Quat(0.45, 0.52, -0.48, 0.54).Normalized();

        const double frameDt = 1.0 / 160.0;
        int nextTick = 0;
        Vec3 prevPos = Vec3.Zero;
        bool hasPrev = false;
        int interpFrames = 0;
        double minSpeed = double.PositiveInfinity;
        double maxSpeed = 0.0;

        for (double now = 0.0; now <= 1.6; now += frameDt)
        {
            while (nextTick / RemotePoseInterpolator.ServerTickRateHz <= now)
            {
                double t = nextTick / RemotePoseInterpolator.ServerTickRateHz;
                interp.PushSample((uint)(50 + nextTick), t, new NetPlayerState
                {
                    Position = GlobeNetProtocol.QuantizePosition(ecefOrigin + ecefVel * t),
                    Orientation = ecefOri,
                    Rpm = 2600,
                });
                nextTick++;
            }

            if (now < 0.25)
            {
                continue;
            }

            if (interp.IsInterpolating(now))
            {
                interpFrames++;
            }

            RemotePose pose = interp.Evaluate(now);
            if (hasPrev)
            {
                double s = (pose.Position - prevPos).Length / frameDt;
                if (s < minSpeed) minSpeed = s;
                if (s > maxSpeed) maxSpeed = s;
            }

            prevPos = pose.Position;
            hasPrev = true;
        }

        Assert.True(interpFrames > 150, $"Expected >150 interpolated frames, got {interpFrames}.");
        Assert.InRange(minSpeed, trueSpeed * 0.90, trueSpeed * 1.05);
        Assert.InRange(maxSpeed, trueSpeed * 0.95, trueSpeed * 1.12);
    }

    [Fact]
    public void StationaryParkedAircraft_DoesNotDrift()
    {
        var interp = new RemotePoseInterpolator();
        Vec3 parked = new(1234.5, -5678.0, 42.5);
        Quat ori = Quat.FromHeading(0.8);

        for (int i = 0; i < 15; i++)
        {
            interp.PushSample((uint)(10 + i), i / RemotePoseInterpolator.ServerTickRateHz, new NetPlayerState
            {
                Position = parked,
                Orientation = ori,
                Rpm = 700,
                Gear = 1.0,
            });
        }

        RemotePose p1 = interp.Evaluate(0.40);
        RemotePose p2 = interp.Evaluate(1.20);
        Assert.Equal(parked.X, p1.Position.X, 1e-9);
        Assert.Equal(parked.Y, p1.Position.Y, 1e-9);
        Assert.Equal(parked.Z, p1.Position.Z, 1e-9);
        Assert.Equal(parked.X, p2.Position.X, 1e-9);
        Assert.Equal(parked.Y, p2.Position.Y, 1e-9);
        Assert.Equal(parked.Z, p2.Position.Z, 1e-9);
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
    public void TierTransitions_Tier2ToTier0AndBack_RemainContinuousWithoutStallsOrSurges()
    {
        var interp = new RemotePoseInterpolator();
        Vec3 vel = new(115.0, -35.0, 4.0);
        double trueSpeed = vel.Length;
        Quat ori = Quat.FromHeading(DeterministicMath.Atan2(vel.X, vel.Y));

        // Schedule: 3 Hz (0..2 s) -> 10 Hz (2..4 s) -> 30 Hz (4..6 s) -> 10 Hz (6..8 s) -> 3 Hz (8..10 s)
        var schedule = new System.Collections.Generic.List<(uint Tick, double Time)>();
        uint tick = 30;
        while (tick <= 330)
        {
            double t = (tick - 30) / RemotePoseInterpolator.ServerTickRateHz;
            schedule.Add((tick, t));
            uint step = t switch
            {
                < 2.0 => 10u,
                < 4.0 => 3u,
                < 6.0 => 1u,
                < 8.0 => 3u,
                _ => 10u,
            };
            tick += step;
        }

        const double frameDt = 1.0 / 120.0;
        int idx = 0;
        Vec3 prevPos = Vec3.Zero;
        bool hasPrev = false;
        double minSpeed = double.PositiveInfinity;
        double maxSpeed = 0.0;
        int stalledFrames = 0;

        for (double now = 0.0; now <= 9.8; now += frameDt)
        {
            while (idx < schedule.Count && schedule[idx].Time <= now)
            {
                (uint tk, double pktT) = schedule[idx++];
                interp.PushSample(tk, pktT, new NetPlayerState
                {
                    Position = GlobeNetProtocol.QuantizePosition(vel * pktT + new Vec3(0, 0, 1200)),
                    Orientation = ori,
                    Rpm = 2400,
                });
            }

            if (now < 0.70)
            {
                continue;
            }

            RemotePose pose = interp.Evaluate(now);
            if (hasPrev)
            {
                double s = (pose.Position - prevPos).Length / frameDt;
                if (s < minSpeed) minSpeed = s;
                if (s > maxSpeed) maxSpeed = s;
                if (s < trueSpeed * 0.5) stalledFrames++;
            }

            prevPos = pose.Position;
            hasPrev = true;
        }

        Assert.Equal(0, stalledFrames);
        Assert.InRange(minSpeed, trueSpeed * 0.75, trueSpeed * 1.05);
        Assert.InRange(maxSpeed, trueSpeed * 0.95, trueSpeed * 1.25);
    }

    [Theory]
    [InlineData(0.985)] // Server clock 1.5% slower than client monotonic clock
    [InlineData(1.015)] // Server clock 1.5% faster than client monotonic clock
    public void SustainedClockDrift_StaysSmoothWithoutStallingOrDiverging(double clientTimeScale)
    {
        var interp = new RemotePoseInterpolator();
        Vec3 vel = new(0.0, 120.0, 0.0);
        Quat ori = Quat.FromHeading(0.0);

        const double frameDt = 1.0 / 120.0;
        int nextTick = 0;
        Vec3 prevPos = Vec3.Zero;
        bool hasPrev = false;
        int stalledFrames = 0;
        double maxSpeed = 0.0;

        for (double now = 0.0; now <= 8.0; now += frameDt)
        {
            while ((nextTick / RemotePoseInterpolator.ServerTickRateHz) * clientTimeScale <= now)
            {
                double serverT = nextTick / RemotePoseInterpolator.ServerTickRateHz;
                double arriveLocal = serverT * clientTimeScale;
                interp.PushSample((uint)(20 + nextTick), arriveLocal, new NetPlayerState
                {
                    Position = GlobeNetProtocol.QuantizePosition(vel * serverT + new Vec3(0, 0, 1500)),
                    Orientation = ori,
                    Rpm = 2400,
                });
                nextTick++;
            }

            if (now < 0.35)
            {
                continue;
            }

            RemotePose pose = interp.Evaluate(now);
            if (hasPrev)
            {
                double s = (pose.Position - prevPos).Length / frameDt;
                if (s < 70.0) stalledFrames++;
                if (s > maxSpeed) maxSpeed = s;
            }

            prevPos = pose.Position;
            hasPrev = true;
        }

        Assert.Equal(0, stalledFrames);
        Assert.InRange(maxSpeed, 110.0, 145.0);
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
