using System.Diagnostics;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;
using IronSkies.Game.World;
using Xunit.Abstractions;

namespace IronSkies.FlightModel.Tests;

public sealed class NetRelevanceSchedulerTests
{
    private readonly ITestOutputHelper _output;

    public NetRelevanceSchedulerTests(ITestOutputHelper output)
    {
        _output = output;
    }

    [Fact]
    public void AssignsExpectedTiersAndCadencesAcrossDistances()
    {
        var scheduler = new NetRelevanceScheduler();
        var candidates = new[]
        {
            new NetPeerRelevanceInput { PlayerId = 1, Position = Vec3.Zero },
            new NetPeerRelevanceInput { PlayerId = 2, Position = new Vec3(2_000, 0, 0) },  // Tier 0 (<= 3 km)
            new NetPeerRelevanceInput { PlayerId = 3, Position = new Vec3(5_500, 0, 0) },  // Tier 1 (3-8 km)
            new NetPeerRelevanceInput { PlayerId = 4, Position = new Vec3(12_000, 0, 0) }, // Tier 2 (8-15 km)
            new NetPeerRelevanceInput { PlayerId = 5, Position = new Vec3(16_000, 0, 0) }, // Outside (> 15 km)
        };
        Span<int> selected = stackalloc int[candidates.Length];

        // Burn past the 15-tick new-entry promotion window.
        for (uint t = 1; t <= 20; t++)
        {
            scheduler.SelectForRecipient(t, 0, candidates, selected);
        }

        Assert.Equal(NetRelevanceTier.Tier0, scheduler.GetPairTier(1, 2));
        Assert.Equal(NetRelevanceTier.Tier1, scheduler.GetPairTier(1, 3));
        Assert.Equal(NetRelevanceTier.Tier2, scheduler.GetPairTier(1, 4));
        Assert.Equal(NetRelevanceTier.Outside, scheduler.GetPairTier(1, 5));

        int c1 = 0, c2 = 0, c3 = 0, c4 = 0, c5 = 0;
        for (uint t = 21; t <= 50; t++)
        {
            int n = scheduler.SelectForRecipient(t, 0, candidates, selected);
            Assert.Equal(0, selected[0]); // Self is always index 0.
            for (int i = 0; i < n; i++)
            {
                switch (candidates[selected[i]].PlayerId)
                {
                    case 1: c1++; break;
                    case 2: c2++; break;
                    case 3: c3++; break;
                    case 4: c4++; break;
                    case 5: c5++; break;
                }
            }
        }

        Assert.Equal(30, c1); // Self: 30 Hz
        Assert.Equal(30, c2); // Tier 0: 30 Hz
        Assert.Equal(10, c3); // Tier 1: 10 Hz
        Assert.Equal(3, c4);  // Tier 2: 3 Hz
        Assert.Equal(0, c5);  // Outside: 0 Hz
    }

    [Fact]
    public void HysteresisPreventsBoundaryFlapping()
    {
        var scheduler = new NetRelevanceScheduler();
        var candidates = new NetPeerRelevanceInput[2];
        candidates[0] = new NetPeerRelevanceInput { PlayerId = 1, Position = Vec3.Zero };
        Span<int> selected = stackalloc int[2];

        // Enter Tier 0 at 2,900 m, then oscillate inside the 3,000-3,500 m hysteresis band.
        double[] tier0Walk = [2_900, 3_150, 3_050, 3_450, 3_100];
        for (uint t = 1; t <= tier0Walk.Length; t++)
        {
            candidates[1] = new NetPeerRelevanceInput { PlayerId = 2, Position = new Vec3(tier0Walk[t - 1], 0, 0) };
            scheduler.SelectForRecipient(t, 0, candidates, selected);
            Assert.Equal(NetRelevanceTier.Tier0, scheduler.GetPairTier(1, 2));
        }

        // Cross 3,500 m -> drops to Tier 1; moving back to 3,200 m stays Tier 1 until <= 3,000 m.
        candidates[1] = new NetPeerRelevanceInput { PlayerId = 2, Position = new Vec3(3_550, 0, 0) };
        scheduler.SelectForRecipient(10, 0, candidates, selected);
        Assert.Equal(NetRelevanceTier.Tier1, scheduler.GetPairTier(1, 2));

        candidates[1] = new NetPeerRelevanceInput { PlayerId = 2, Position = new Vec3(3_200, 0, 0) };
        scheduler.SelectForRecipient(11, 0, candidates, selected);
        Assert.Equal(NetRelevanceTier.Tier1, scheduler.GetPairTier(1, 2));

        // Same hysteresis at 8,000/8,500 m and 15,000/15,500 m.
        candidates[1] = new NetPeerRelevanceInput { PlayerId = 2, Position = new Vec3(8_400, 0, 0) };
        scheduler.SelectForRecipient(12, 0, candidates, selected);
        Assert.Equal(NetRelevanceTier.Tier1, scheduler.GetPairTier(1, 2));

        candidates[1] = new NetPeerRelevanceInput { PlayerId = 2, Position = new Vec3(8_600, 0, 0) };
        scheduler.SelectForRecipient(13, 0, candidates, selected);
        Assert.Equal(NetRelevanceTier.Tier2, scheduler.GetPairTier(1, 2));

        candidates[1] = new NetPeerRelevanceInput { PlayerId = 2, Position = new Vec3(15_400, 0, 0) };
        scheduler.SelectForRecipient(14, 0, candidates, selected);
        Assert.Equal(NetRelevanceTier.Tier2, scheduler.GetPairTier(1, 2));

        candidates[1] = new NetPeerRelevanceInput { PlayerId = 2, Position = new Vec3(15_600, 0, 0) };
        scheduler.SelectForRecipient(15, 0, candidates, selected);
        Assert.Equal(NetRelevanceTier.Outside, scheduler.GetPairTier(1, 2));

        // Re-entering at 15,200 m stays Outside until <= 15,000 m.
        candidates[1] = new NetPeerRelevanceInput { PlayerId = 2, Position = new Vec3(15_200, 0, 0) };
        scheduler.SelectForRecipient(16, 0, candidates, selected);
        Assert.Equal(NetRelevanceTier.Outside, scheduler.GetPairTier(1, 2));
    }

    [Fact]
    public void PriorityEventAndNewEntryPromoteImmediatelyTo30HzAndExpireCleanly()
    {
        var scheduler = new NetRelevanceScheduler();
        var candidates = new[]
        {
            new NetPeerRelevanceInput { PlayerId = 1, Position = Vec3.Zero },
            new NetPeerRelevanceInput { PlayerId = 2, Position = new Vec3(12_000, 0, 0) },
        };
        Span<int> selected = stackalloc int[2];

        // New entry at 12 km gets immediate send and 15-tick Tier 0 promotion.
        int entryCount = scheduler.SelectForRecipient(1, 0, candidates, selected);
        Assert.Equal(2, entryCount);
        Assert.True(scheduler.IsPairPromoted(1, 1, 2));
        for (uint t = 2; t <= 15; t++)
        {
            Assert.Equal(2, scheduler.SelectForRecipient(t, 0, candidates, selected));
        }
        Assert.False(scheduler.IsPairPromoted(16, 1, 2));

        // Run quietly until tick 40, then trigger weapon fire / damage / bomb release event.
        for (uint t = 16; t <= 40; t++)
        {
            scheduler.SelectForRecipient(t, 0, candidates, selected);
        }

        candidates[1] = new NetPeerRelevanceInput
        {
            PlayerId = 2,
            Position = new Vec3(12_000, 0, 0),
            PriorityEvent = true,
        };
        int fireTickCount = scheduler.SelectForRecipient(41, 0, candidates, selected);
        Assert.Equal(2, fireTickCount);
        Assert.True(scheduler.IsPairPromoted(41, 1, 2));

        // Clear event; promotion stays active for 30 ticks total (41..70) and expires at 71.
        candidates[1] = new NetPeerRelevanceInput
        {
            PlayerId = 2,
            Position = new Vec3(12_000, 0, 0),
            PriorityEvent = false,
        };
        for (uint t = 42; t <= 70; t++)
        {
            Assert.Equal(2, scheduler.SelectForRecipient(t, 0, candidates, selected));
        }

        scheduler.SelectForRecipient(71, 0, candidates, selected);
        Assert.False(scheduler.IsPairPromoted(71, 1, 2));

        // ResetPeer wipes promotion and hysteresis.
        scheduler.ResetPeer(2);
        Assert.Equal(NetRelevanceTier.Outside, scheduler.GetPairTier(1, 2));
        Assert.False(scheduler.IsPairPromoted(71, 1, 2));
    }

    [Fact]
    public void StaggeredRoundRobinSmoothsOutboundBurstsAcrossTicks()
    {
        var scheduler = new NetRelevanceScheduler();
        var candidates = new NetPeerRelevanceInput[64];
        candidates[0] = new NetPeerRelevanceInput { PlayerId = 1, Position = Vec3.Zero };
        for (int i = 1; i < 64; i++)
        {
            // 12 in Tier 0, 20 in Tier 1 (5 km), 31 in Tier 2 (11 km).
            double dist = i <= 12 ? 1_500.0 + i * 50.0 : i <= 32 ? 5_000.0 + i * 50.0 : 11_000.0 + i * 50.0;
            candidates[i] = new NetPeerRelevanceInput
            {
                PlayerId = (byte)(i + 1),
                Position = new Vec3(dist, 0, 0),
            };
        }

        Span<int> selected = stackalloc int[64];
        for (uint t = 1; t <= 20; t++)
        {
            scheduler.SelectForRecipient(t, 0, candidates, selected);
        }

        int minCount = int.MaxValue;
        int maxCount = 0;
        for (uint t = 21; t <= 50; t++)
        {
            int count = scheduler.SelectForRecipient(t, 0, candidates, selected);
            if (count < minCount) minCount = count;
            if (count > maxCount) maxCount = count;
        }

        // Expected mean = 1 (self) + 12 (T0) + 20/3 (6.67 T1) + 31/10 (3.1 T2) = ~22.8.
        // Without staggering it would swing from 13 to 64; with staggering it stays tightly bounded.
        Assert.InRange(minCount, 19, 25);
        Assert.InRange(maxCount, 21, 27);
    }

    [Fact]
    public void EnforcesTierCapsAndIsInvariantToCandidateOrdering()
    {
        var schedulerA = new NetRelevanceScheduler();
        var schedulerB = new NetRelevanceScheduler();
        var ordered = new NetPeerRelevanceInput[64];
        for (int i = 0; i < 64; i++)
        {
            // All 64 clustered within 2 km; distance increases monotonically with index.
            ordered[i] = new NetPeerRelevanceInput
            {
                PlayerId = (byte)(i + 1),
                Position = new Vec3(i * 30.0, 0, 0),
            };
        }

        var reversed = new NetPeerRelevanceInput[64];
        for (int i = 0; i < 64; i++)
        {
            reversed[i] = ordered[63 - i];
        }

        Span<int> selA = stackalloc int[64];
        Span<int> selB = stackalloc int[64];
        int countA = 0, countB = 0;
        for (uint t = 1; t <= 30; t++)
        {
            countA = schedulerA.SelectForRecipient(t, 0, ordered, selA);
            countB = schedulerB.SelectForRecipient(t, 63, reversed, selB);
        }

        Assert.Equal(schedulerA.Config.Tier0MaxPeers, schedulerA.LastTier0Count);
        Assert.Equal(schedulerA.Config.Tier1MaxPeers, schedulerA.LastTier1Count);
        Assert.Equal(63 - schedulerA.Config.Tier0MaxPeers - schedulerA.Config.Tier1MaxPeers,
            schedulerA.LastTier2Count);

        Assert.Equal(countA, countB);
        for (int i = 0; i < countA; i++)
        {
            Assert.Equal(ordered[selA[i]].PlayerId, reversed[selB[i]].PlayerId);
        }
    }

    [Fact]
    public void FlatAndGlobeEcefDistancesProduceIdenticalSelection()
    {
        var flatScheduler = new NetRelevanceScheduler();
        var globeScheduler = new NetRelevanceScheduler();

        // Normandy reference origin (49.2 N, -0.5 W) -> ECEF vs local tangent ENU.
        var originUtm = GlobeGeodesy.Project(GlobeGeodesy.Geodetic.FromDegrees(49.2, -0.5));
        var flatCandidates = new NetPeerRelevanceInput[16];
        var globeCandidates = new NetPeerRelevanceInput[16];

        for (int i = 0; i < 16; i++)
        {
            double east = (i - 8) * 1_100.0;
            double north = (i % 3) * 1_500.0;
            double alt = 1_500.0;
            flatCandidates[i] = new NetPeerRelevanceInput
            {
                PlayerId = (byte)(i + 1),
                Position = new Vec3(east, north, alt),
            };

            var geo = GlobeGeodesy.Unproject(originUtm.East + east, originUtm.North + north);
            Vec3 ecef = GlobeNetProtocol.QuantizePosition(
                GlobeGeodesy.ToEcef(new GlobeGeodesy.Geodetic(geo.Latitude, geo.Longitude, alt)));
            globeCandidates[i] = new NetPeerRelevanceInput
            {
                PlayerId = (byte)(i + 1),
                Position = ecef,
            };
        }

        Span<int> flatSel = stackalloc int[16];
        Span<int> globeSel = stackalloc int[16];
        for (uint t = 1; t <= 40; t++)
        {
            int fn = flatScheduler.SelectForRecipient(t, 8, flatCandidates, flatSel);
            int gn = globeScheduler.SelectForRecipient(t, 8, globeCandidates, globeSel);
            Assert.Equal(fn, gn);
            for (int k = 0; k < fn; k++)
            {
                Assert.Equal(flatSel[k], globeSel[k]);
            }
        }
    }

    [Fact]
    public void SelectForRecipient_DoesNotAllocate()
    {
        var scheduler = new NetRelevanceScheduler();
        var candidates = new NetPeerRelevanceInput[64];
        for (int i = 0; i < 64; i++)
        {
            candidates[i] = new NetPeerRelevanceInput
            {
                PlayerId = (byte)(i + 1),
                Position = new Vec3(i * 220.0, 0, 1500.0),
                PriorityEvent = i == 5,
            };
        }
        int[] selected = new int[64];

        // Warm JIT before measuring.
        for (uint t = 1; t <= 5; t++)
        {
            scheduler.SelectForRecipient(t, 0, candidates, selected);
        }

        uint tick = 10;
        long allocated = AllocationProbe.MinAllocatedBytes(() =>
        {
            scheduler.SelectForRecipient(tick++, 0, candidates, selected);
        });
        Assert.Equal(0L, allocated);
    }

    [Fact]
    public void AckedDeltaSnapshotsStayExactAcrossSkippedTicksAndDroppedPackets()
    {
        var scheduler = new NetRelevanceScheduler();
        var serverHistory = new Dictionary<uint, NetSnapshot>();
        var clientHistory = new Dictionary<uint, NetSnapshot>();
        uint lastAckTick = 0;
        int droppedDeltas = 0;

        const int playerCount = 32;
        var states = new NetPlayerState[playerCount];
        var inputs = new NetPeerRelevanceInput[playerCount];
        int[] selected = new int[playerCount];

        for (uint tick = 1; tick <= 120; tick++)
        {
            for (int i = 0; i < playerCount; i++)
            {
                double x = i * 450.0 + tick * 4.0;
                double y = (i % 5) * 400.0;
                var pos = new Vec3(x, y, 1500.0);
                states[i] = new NetPlayerState
                {
                    PlayerId = (byte)(i + 1),
                    AircraftType = (byte)(i % 2),
                    Health = 1000.0,
                    Position = pos,
                    Orientation = Quat.FromHeading(0.1 * (i % 4) + tick * 0.005),
                    Rpm = 2400.0,
                    Gear = 0.0,
                };
                inputs[i] = new NetPeerRelevanceInput
                {
                    PlayerId = (byte)(i + 1),
                    Position = pos,
                };
            }

            int n = scheduler.SelectForRecipient(tick, 0, inputs, selected);
            var included = new NetPlayerState[n];
            for (int k = 0; k < n; k++)
            {
                included[k] = states[selected[k]];
            }

            var snapshot = new NetSnapshot
            {
                Tick = tick,
                SelfId = 1,
                Anchor = states[0].Position,
                Players = included,
            };

            NetSnapshot? baseline = null;
            bool hasBaseline = lastAckTick != 0
                && tick % 30 != 0
                && serverHistory.TryGetValue(lastAckTick, out baseline);

            byte[] packet = hasBaseline
                ? NetProtocol.EncodeSnapshotDelta(snapshot, baseline!)
                : NetProtocol.EncodeSnapshot(snapshot);
            serverHistory[tick] = snapshot;

            // Simulate occasional packet loss (every 17th packet dropped in flight).
            if (tick % 17 == 0)
            {
                continue;
            }

            if (packet[0] == NetProtocol.TypeSnapshot)
            {
                Assert.True(NetProtocol.TryDecodeSnapshot(packet, out NetSnapshot decoded));
                clientHistory[decoded.Tick] = decoded;
                lastAckTick = decoded.Tick;
            }
            else
            {
                if (!NetProtocol.TryReadDeltaBaseline(packet, out uint baseTick)
                    || !clientHistory.TryGetValue(baseTick, out NetSnapshot? clientBaseline)
                    || !NetProtocol.TryDecodeSnapshotDelta(packet, clientBaseline, out NetSnapshot decoded))
                {
                    droppedDeltas++;
                }
                else
                {
                    clientHistory[decoded.Tick] = decoded;
                    lastAckTick = decoded.Tick;
                    Assert.Equal(snapshot.Players.Length, decoded.Players.Length);
                    Assert.Equal((byte)1, decoded.Players[0].PlayerId);
                }
            }
        }

        Assert.Equal(0, droppedDeltas);
    }

    [Theory]
    [InlineData(16, false)]
    [InlineData(64, false)]
    [InlineData(64, true)]
    public void SyntheticLoadBenchmark_Cuts64PlayerBandwidthBelow17KBps(int playerCount, bool globeEcef)
    {
        double flatKBps = MeasureArenaBandwidthKBps(playerCount, tiered: false, globeEcef: globeEcef,
            out double flatTickMs);
        double tieredKBps = MeasureArenaBandwidthKBps(playerCount, tiered: true, globeEcef: globeEcef,
            out double tieredTickMs);

        string mode = globeEcef ? "globe" : "flat";
        _output.WriteLine(
            $"[relevance-bench] players={playerCount} mode={mode} " +
            $"baseline={flatKBps:F2}KB/s/client ({flatTickMs:F3}ms/tick) " +
            $"tiered={tieredKBps:F2}KB/s/client ({tieredTickMs:F3}ms/tick)");

        if (playerCount == 64)
        {
            Assert.True(flatKBps > 20.0, $"Expected baseline >= 20 KB/s/client, got {flatKBps:F2}");
            Assert.True(tieredKBps < 17.0,
                $"Expected tiered 64-player bandwidth < 17.0 KB/s/client, got {tieredKBps:F2}");
        }
        else
        {
            Assert.True(tieredKBps <= flatKBps,
                $"Expected 16-player tiered ({tieredKBps:F2}) <= baseline ({flatKBps:F2})");
            Assert.True(tieredKBps < 10.0, $"Expected 16-player < 10 KB/s/client, got {tieredKBps:F2}");
        }
    }

    [Fact]
    public void DenseFurball64Players_StaysBelow17KBps()
    {
        // Mirrors net_load_test.sh: all 64 aircraft within 2.4 km turning in combat.
        double denseKBps = MeasureFurballBandwidthKBps(64, out double tickMs);
        _output.WriteLine($"[relevance-furball] players=64 tiered={denseKBps:F2}KB/s/client ({tickMs:F3}ms/tick)");
        Assert.True(denseKBps < 17.0, $"Expected dense furball < 17.0 KB/s/client, got {denseKBps:F2}");
    }

    [Fact]
    public void CombatPromotion64Players_StaysBelow17KBps()
    {
        // 64 players spread across 0-14 km with 4 Tier 1/2 peers firing/taking damage periodically.
        double combatKBps = MeasureArenaBandwidthKBps(64, tiered: true, globeEcef: false,
            out double tickMs, periodicCombatPromotions: true);
        _output.WriteLine($"[relevance-combat] players=64 tiered={combatKBps:F2}KB/s/client ({tickMs:F3}ms/tick)");
        Assert.True(combatKBps < 17.0, $"Expected combat-promoted 64p < 17.0 KB/s/client, got {combatKBps:F2}");
    }

    private static double MeasureArenaBandwidthKBps(
        int playerCount, bool tiered, bool globeEcef, out double avgTickMs,
        bool periodicCombatPromotions = false)
    {
        const int warmupTicks = 30;
        const int measureTicks = 120; // 4 seconds at 30 Hz
        var scheduler = new NetRelevanceScheduler();
        var histories = new Dictionary<uint, NetSnapshot>[playerCount];
        for (int i = 0; i < playerCount; i++)
        {
            histories[i] = new Dictionary<uint, NetSnapshot>(96);
        }

        var originUtm = GlobeGeodesy.Project(GlobeGeodesy.Geodetic.FromDegrees(49.2, -0.5));
        var states = new NetPlayerState[playerCount];
        var inputs = new NetPeerRelevanceInput[playerCount];
        int[] selected = new int[playerCount];
        var sw = new Stopwatch();
        long measuredBytes = 0;

        for (uint tick = 1; tick <= warmupTicks + measureTicks; tick++)
        {
            double time = tick / 30.0;
            for (int i = 0; i < playerCount; i++)
            {
                // Distribute players across dogfight (<=3 km), mid (3-8 km), and far (8-14 km) rings.
                double ring = i < 12 ? 1_200.0 + (i * 140.0)
                    : i < 32 ? 3_800.0 + ((i - 12) * 190.0)
                    : 8_600.0 + ((i - 32) * 180.0);
                double angle = i * DeterministicMath.TwoPi / playerCount + (120.0 / ring) * time;
                double east = ring * DeterministicMath.Sin(angle);
                double north = ring * DeterministicMath.Cos(angle);
                double alt = 1_500.0 + (i % 5) * 80.0;

                Vec3 pos = new(east, north, alt);
                if (globeEcef)
                {
                    var geo = GlobeGeodesy.Unproject(originUtm.East + east, originUtm.North + north);
                    pos = GlobeNetProtocol.QuantizePosition(
                        GlobeGeodesy.ToEcef(new GlobeGeodesy.Geodetic(geo.Latitude, geo.Longitude, alt)));
                }

                states[i] = new NetPlayerState
                {
                    PlayerId = (byte)(i + 1),
                    AircraftType = (byte)(i % 2),
                    Health = 1000.0,
                    Position = pos,
                    Orientation = Quat.FromHeading(angle + DeterministicMath.HalfPi),
                    Velocity = new Vec3(120.0 * DeterministicMath.Cos(angle), -120.0 * DeterministicMath.Sin(angle), 0.0),
                    Rpm = 2400.0,
                    Gear = 0.0,
                };
                inputs[i] = new NetPeerRelevanceInput
                {
                    PlayerId = (byte)(i + 1),
                    Position = pos,
                };
            }

            if (tick == warmupTicks + 1)
            {
                sw.Start();
            }

            for (int r = 0; r < playerCount; r++)
            {
                int n;
                if (tiered)
                {
                    n = scheduler.SelectForRecipient(tick, r, inputs, selected);
                }
                else
                {
                    n = 0;
                    for (int c = 0; c < playerCount; c++)
                    {
                        if (c == r || (inputs[c].Position - inputs[r].Position).Length <= 15_000.0)
                        {
                            selected[n++] = c;
                        }
                    }
                }

                var included = new NetPlayerState[n];
                for (int k = 0; k < n; k++)
                {
                    included[k] = states[selected[k]];
                }

                var snap = new NetSnapshot
                {
                    Tick = tick,
                    SelfId = states[r].PlayerId,
                    Anchor = states[r].Position,
                    Players = included,
                };

                uint ackTick = tick > 1 ? tick - 1 : 0;
                NetSnapshot? baseline = null;
                bool hasBaseline = ackTick != 0
                    && tick % 30 != 0
                    && histories[r].TryGetValue(ackTick, out baseline);
                byte[] pkt = globeEcef
                    ? GlobeNetProtocol.Encode(snap, hasBaseline ? baseline : null, [])
                    : hasBaseline
                    ? NetProtocol.EncodeSnapshotDelta(snap, baseline!)
                    : NetProtocol.EncodeSnapshot(snap);

                histories[r][tick] = snap;
                if (tick > 90)
                {
                    histories[r].Remove(tick - 90);
                }

                if (tick > warmupTicks)
                {
                    measuredBytes += pkt.Length;
                }
            }
        }

        sw.Stop();
        avgTickMs = sw.Elapsed.TotalMilliseconds / measureTicks;
        double seconds = measureTicks / 30.0;
        return measuredBytes / 1024.0 / seconds / playerCount;
    }

    private static double MeasureFurballBandwidthKBps(int playerCount, out double avgTickMs)
    {
        const int warmupTicks = 30;
        const int measureTicks = 120;
        var scheduler = new NetRelevanceScheduler();
        var histories = new Dictionary<uint, NetSnapshot>[playerCount];
        for (int i = 0; i < playerCount; i++)
        {
            histories[i] = new Dictionary<uint, NetSnapshot>(96);
        }

        var states = new NetPlayerState[playerCount];
        var inputs = new NetPeerRelevanceInput[playerCount];
        int[] selected = new int[playerCount];
        var sw = new Stopwatch();
        long measuredBytes = 0;

        for (uint tick = 1; tick <= warmupTicks + measureTicks; tick++)
        {
            double time = tick / 30.0;
            for (int i = 0; i < playerCount; i++)
            {
                double angle = i * DeterministicMath.TwoPi / playerCount + (120.0 / 1_200.0) * time;
                var pos = new Vec3(1_200.0 * DeterministicMath.Sin(angle), 1_200.0 * DeterministicMath.Cos(angle), 1500.0);
                states[i] = new NetPlayerState
                {
                    PlayerId = (byte)(i + 1),
                    AircraftType = (byte)(i % 2),
                    Health = 1000.0,
                    Position = pos,
                    Orientation = Quat.FromHeading(angle + DeterministicMath.HalfPi),
                    Velocity = new Vec3(120.0 * DeterministicMath.Cos(angle), -120.0 * DeterministicMath.Sin(angle), 0.0),
                    Rpm = 2400.0,
                    Gear = 0.0,
                };
                inputs[i] = new NetPeerRelevanceInput
                {
                    PlayerId = (byte)(i + 1),
                    Position = pos,
                };
            }

            if (tick == warmupTicks + 1)
            {
                sw.Start();
            }

            for (int r = 0; r < playerCount; r++)
            {
                int n = scheduler.SelectForRecipient(tick, r, inputs, selected);
                var included = new NetPlayerState[n];
                for (int k = 0; k < n; k++)
                {
                    included[k] = states[selected[k]];
                }

                var snap = new NetSnapshot
                {
                    Tick = tick,
                    SelfId = states[r].PlayerId,
                    Anchor = states[r].Position,
                    Players = included,
                };

                uint ackTick = tick > 1 ? tick - 1 : 0;
                NetSnapshot? baseline = null;
                bool hasBaseline = ackTick != 0
                    && tick % 30 != 0
                    && histories[r].TryGetValue(ackTick, out baseline);
                byte[] pkt = hasBaseline
                    ? NetProtocol.EncodeSnapshotDelta(snap, baseline!)
                    : NetProtocol.EncodeSnapshot(snap);

                histories[r][tick] = snap;
                if (tick > 90)
                {
                    histories[r].Remove(tick - 90);
                }

                if (tick > warmupTicks)
                {
                    measuredBytes += pkt.Length;
                }
            }
        }

        sw.Stop();
        avgTickMs = sw.Elapsed.TotalMilliseconds / measureTicks;
        double seconds = measureTicks / 30.0;
        return measuredBytes / 1024.0 / seconds / playerCount;
    }
}
