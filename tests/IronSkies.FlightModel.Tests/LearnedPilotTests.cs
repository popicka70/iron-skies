using System.Diagnostics;
using IronSkies.FlightModel.Ai;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;
using Xunit.Abstractions;

namespace IronSkies.FlightModel.Tests;

/// <summary>Wall-clock budgets need the CPU to themselves: runs after the parallel tests.</summary>
[CollectionDefinition("WallClock", DisableParallelization = true)]
public sealed class WallClockCollection;

[Collection("WallClock")]
public sealed class LearnedPilotTests
{
    private readonly ITestOutputHelper _output;

    public LearnedPilotTests(ITestOutputHelper output)
    {
        _output = output;
    }

    private static string FindRepoRoot()
    {
        for (var dir = new DirectoryInfo(AppContext.BaseDirectory); dir is not null; dir = dir.Parent)
        {
            if (File.Exists(Path.Combine(dir.FullName, "AGENTS.md")))
            {
                return dir.FullName;
            }
        }

        throw new DirectoryNotFoundException("Repository root not found above " + AppContext.BaseDirectory);
    }

    private static PolicyNetwork BuildSyntheticNetwork(ulong seed = 0x5011C17UL)
    {
        var rng = new DeterministicRandom(seed);
        double[] mean = new double[PolicyObservationBuilder.ObservationDim];
        double[] invStd = new double[PolicyObservationBuilder.ObservationDim];
        for (int i = 0; i < mean.Length; i++)
        {
            mean[i] = (rng.NextDouble() - 0.5) * 0.4;
            invStd[i] = 0.5 + rng.NextDouble() * 1.5;
        }

        PolicyLayer MakeLayer(int inDim, int outDim, PolicyActivation act)
        {
            double[] w = new double[outDim * inDim];
            double[] b = new double[outDim];
            for (int i = 0; i < w.Length; i++)
            {
                w[i] = (rng.NextDouble() - 0.5) * 0.6;
            }

            for (int i = 0; i < b.Length; i++)
            {
                b[i] = (rng.NextDouble() - 0.5) * 0.2;
            }

            return new PolicyLayer(inDim, outDim, act, w, b);
        }

        return new PolicyNetwork(
            PolicyObservationBuilder.ObservationDim,
            PolicyObservationBuilder.ActionDim,
            new[]
            {
                MakeLayer(PolicyObservationBuilder.ObservationDim, 48, PolicyActivation.Tanh),
                MakeLayer(48, 48, PolicyActivation.Tanh),
                MakeLayer(48, 5, PolicyActivation.Tanh),
            },
            mean,
            invStd,
            aircraftDataHash: 0x0036_0027UL);
    }

    [Fact]
    public void PolicyNetwork_BinaryRoundTrip_And_RejectsCorruption()
    {
        PolicyNetwork original = BuildSyntheticNetwork();
        byte[] bytes = original.ToBytes();
        PolicyNetwork decoded = PolicyNetwork.FromBytes(bytes);

        Assert.Equal(original.ObsDim, decoded.ObsDim);
        Assert.Equal(original.ActDim, decoded.ActDim);
        Assert.Equal(original.LayerCount, decoded.LayerCount);
        Assert.Equal(original.AircraftDataHash, decoded.AircraftDataHash);
        Assert.True(decoded.HasInputNormalization);

        double[] obs = new double[PolicyObservationBuilder.ObservationDim];
        for (int i = 0; i < obs.Length; i++)
        {
            obs[i] = (i - 16) * 0.07;
        }

        double[] a = new double[5];
        double[] b = new double[5];
        original.Evaluate(obs, a);
        decoded.Evaluate(obs, b);
        for (int i = 0; i < 5; i++)
        {
            Assert.Equal(BitConverter.DoubleToInt64Bits(a[i]), BitConverter.DoubleToInt64Bits(b[i]));
        }

        // Flipping a payload byte triggers FNV-1a checksum rejection.
        byte[] tampered = (byte[])bytes.Clone();
        tampered[40] ^= 0xFF;
        Assert.Throws<InvalidDataException>(() => PolicyNetwork.FromBytes(tampered));

        // Corrupt magic
        byte[] badMagic = (byte[])bytes.Clone();
        badMagic[0] = (byte)'X';
        Assert.Throws<InvalidDataException>(() => PolicyNetwork.FromBytes(badMagic));

        // Unsupported version
        byte[] badVer = (byte[])bytes.Clone();
        badVer[4] = 99;
        Assert.Throws<InvalidDataException>(() => PolicyNetwork.FromBytes(badVer));

        // Truncated buffer
        Assert.Throws<InvalidDataException>(() => PolicyNetwork.FromBytes(bytes.AsSpan(0, 20)));

        // Non-finite weight rejection
        Assert.Throws<InvalidDataException>(() =>
            new PolicyLayer(2, 1, PolicyActivation.Tanh, new[] { 0.1, double.NaN }, new[] { 0.0 }));
    }

    [Fact]
    public void PolicyNetwork_MatchesExactScalarReferenceVector()
    {
        int dim = PolicyObservationBuilder.ObservationDim;
        double[] mean = new double[dim];
        double[] invStd = new double[dim];
        for (int i = 0; i < dim; i++)
        {
            mean[i] = 0.05 * (i % 5);
            invStd[i] = 1.0 + 0.1 * (i % 3);
        }

        double[] w0 = new double[4 * dim];
        double[] b0 = new double[4];
        for (int r = 0; r < 4; r++)
        {
            b0[r] = 0.02 * (r - 1);
            for (int c = 0; c < dim; c++)
            {
                w0[r * dim + c] = 0.03 * ((r + c) % 7 - 3);
            }
        }

        double[] w1 = new double[5 * 4];
        double[] b1 = new double[5];
        for (int r = 0; r < 5; r++)
        {
            b1[r] = -0.04 * (r - 2);
            for (int c = 0; c < 4; c++)
            {
                w1[r * 4 + c] = 0.25 * ((r * 3 + c) % 5 - 2);
            }
        }

        var net = new PolicyNetwork(
            dim, 5,
            new[]
            {
                new PolicyLayer(dim, 4, PolicyActivation.Tanh, w0, b0),
                new PolicyLayer(4, 5, PolicyActivation.Tanh, w1, b1),
            },
            mean, invStd);

        double[] obs = new double[dim];
        for (int i = 0; i < dim; i++)
        {
            obs[i] = 0.15 * DeterministicMath.Sin(i * 0.4 + 0.1);
        }

        double[] actual = new double[5];
        net.Evaluate(obs, actual);

        // Reference calculation with DeterministicMath.Tanh
        double[] xNorm = new double[dim];
        for (int i = 0; i < dim; i++)
        {
            xNorm[i] = DeterministicMath.Clamp((obs[i] - mean[i]) * invStd[i], -10.0, 10.0);
        }

        double[] h0 = new double[4];
        for (int r = 0; r < 4; r++)
        {
            double s = b0[r];
            for (int c = 0; c < dim; c++)
            {
                s += w0[r * dim + c] * xNorm[c];
            }

            h0[r] = DeterministicMath.Tanh(s);
        }

        for (int r = 0; r < 5; r++)
        {
            double s = b1[r];
            for (int c = 0; c < 4; c++)
            {
                s += w1[r * 4 + c] * h0[c];
            }

            double expected = DeterministicMath.Tanh(s);
            Assert.InRange(System.Math.Abs(actual[r] - expected), 0.0, 1e-12);
        }
    }

    [Fact]
    public void PolicyNetwork_And_LearnedPilot_AllocateZeroBytes()
    {
        string aircraftDir = Path.Combine(AppContext.BaseDirectory, "aircraft", "spitfire-mk9");
        AircraftDefinition def = AircraftLoader.LoadFromDirectory(aircraftDir);
        PolicyNetwork net = BuildSyntheticNetwork();
        var perception = new PilotPerception(PerceptionProfile.Average, seed: 0x0036_A110C);
        var pilot = new LearnedPilot(net, perception, decisionIntervalTicks: 1);

        var sim = new AircraftSimulator(
            def,
            AircraftState.CreateAirborne(def, 2500.0, 130.0, 0.0, 0.0, 0.0),
            FlatGround.Instance,
            42UL);
        AircraftState target = AircraftState.CreateAirborne(def, 2550.0, 125.0, 0.2, 120.0, 650.0);

        double[] obs = new double[PolicyObservationBuilder.ObservationDim];
        double[] act = new double[5];
        for (int i = 0; i < obs.Length; i++)
        {
            obs[i] = 0.05 * i;
        }

        // Warmup JIT
        net.Evaluate(obs, act);
        pilot.Compute(sim, target, 1.0 / 60.0);
        pilot.Compute(sim.State, target, 1.0 / 60.0);

        long netAlloc = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 200; i++)
            {
                net.Evaluate(obs, act);
            }
        });
        Assert.Equal(0L, netAlloc);

        long simComputeAlloc = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 200; i++)
            {
                pilot.Compute(sim, target, 1.0 / 60.0);
            }
        });
        Assert.Equal(0L, simComputeAlloc);

        long stateComputeAlloc = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 200; i++)
            {
                pilot.Compute(sim.State, target, 1.0 / 60.0);
            }
        });
        Assert.Equal(0L, stateComputeAlloc);
    }

    [Fact]
    public void PolicyNetwork_DecisionLatencyWithin20MicrosecondBudget()
    {
        string policyPath = Path.Combine(FindRepoRoot(), "game", "assets", "ai", "policies", "fighter_v1.ispn");
        PolicyNetwork net = PolicyNetwork.Load(policyPath);
        double[] obs = new double[PolicyObservationBuilder.ObservationDim];
        double[] act = new double[5];
        for (int i = 0; i < obs.Length; i++)
        {
            obs[i] = (i - 20) * 0.04;
        }

        for (int i = 0; i < 1500; i++)
        {
            net.Evaluate(obs, act);
        }

        System.Threading.Thread.Sleep(15);
        for (int i = 0; i < 500; i++)
        {
            net.Evaluate(obs, act);
        }

        // Measure 15 sub-timeslice bursts of 200 evaluations and take min so transient OS preemption under parallel gates does not mask steady-state inference speed.
        const int bursts = 15;
        const int iterations = 200;
        double[] samplesUs = new double[bursts];
        for (int b = 0; b < bursts; b++)
        {
            var sw = Stopwatch.StartNew();
            for (int i = 0; i < iterations; i++)
            {
                net.Evaluate(obs, act);
            }

            sw.Stop();
            samplesUs[b] = sw.Elapsed.TotalMicroseconds / iterations;
        }

        Array.Sort(samplesUs);
        double minUsPerDecision = samplesUs[0];
        double medianUsPerDecision = samplesUs[bursts / 2];
        _output.WriteLine(
            $"PolicyNetwork.Evaluate (fighter_v1.ispn scalar double): min={minUsPerDecision:F2} us, median={medianUsPerDecision:F2} us");

        // Debug builds carry unoptimized JIT overhead; Release enforces the Spec 0036 <= 20 us budget.
#if !DEBUG
        Assert.True(minUsPerDecision < 20.0,
            $"Expected <= 20.0 us/decision in Release, measured min={minUsPerDecision:F2} us (median={medianUsPerDecision:F2} us).");
#else
        Assert.True(minUsPerDecision < 200.0,
            $"Unexpectedly slow Debug inference: min={minUsPerDecision:F2} us/decision.");
#endif
    }

    [Fact]
    public void LearnedPilot_IsBitExactDeterministicAcrossRuns()
    {
        AircraftDefinition def = AircraftLoader.LoadFromDirectory(
            Path.Combine(AppContext.BaseDirectory, "aircraft", "spitfire-mk9"));
        PolicyNetwork net = BuildSyntheticNetwork();

        ulong RunSequence(ulong seed)
        {
            var pilot = new LearnedPilot(net, new PilotPerception(PerceptionProfile.Average, seed));
            AircraftState s0 = AircraftState.CreateAirborne(def, 2600.0, 130.0, 0.0, 0.0, 0.0);
            AircraftState t0 = AircraftState.CreateAirborne(def, 2650.0, 125.0, 0.3, 180.0, 720.0);
            var sim = new AircraftSimulator(def, s0, FlatGround.Instance, seed);
            for (int tick = 0; tick < 300; tick++)
            {
                Controls c = pilot.Compute(sim, t0, 1.0 / 60.0);
                sim.Step(c, 1.0 / 60.0);
            }

            return sim.State.StateHash();
        }

        ulong h1 = RunSequence(0x0036_7777UL);
        ulong h2 = RunSequence(0x0036_7777UL);
        Assert.Equal(h1, h2);
    }

    [Fact]
    public void ShippedFighterV1Policy_LoadsWithinSizeBudget_And_FliesScenariosSafely()
    {
        string policyPath = Path.Combine(FindRepoRoot(), "game", "assets", "ai", "policies", "fighter_v1.ispn");
        Assert.True(File.Exists(policyPath), $"Expected trained policy at {policyPath}");

        long fileBytes = new FileInfo(policyPath).Length;
        Assert.InRange(fileBytes, 1024L, 2L * 1024L * 1024L);

        PolicyNetwork net = PolicyNetwork.Load(policyPath);
        Assert.Equal(PolicyObservationBuilder.ObservationDim, net.ObsDim);
        Assert.Equal(PolicyObservationBuilder.ActionDim, net.ActDim);

        AircraftDefinition def = AircraftLoader.LoadFromDirectory(
            Path.Combine(AppContext.BaseDirectory, "aircraft", "spitfire-mk9"));
        AircraftDefinition oppDef = AircraftLoader.LoadFromDirectory(
            Path.Combine(AppContext.BaseDirectory, "aircraft", "bf109-g6"));

        // Fly 10 simulated seconds (600 ticks at 60 Hz) in NeutralMerge, Pursuit, and DamagedFlight.
        (double east, double north, double oppHeading, bool damaged)[] cases =
        {
            (150.0, 1500.0, DeterministicMath.Pi, false),
            (60.0, 520.0, 0.1, false),
            (300.0, 1200.0, DeterministicMath.Pi * 0.75, true),
        };

        for (int idx = 0; idx < cases.Length; idx++)
        {
            var sim = new AircraftSimulator(
                def,
                AircraftState.CreateAirborne(def, 3000.0, 130.0, 0.0, 0.0, 0.0),
                FlatGround.Instance,
                0x0036_9000UL + (ulong)idx);
            if (cases[idx].damaged)
            {
                sim.AirframeDamage.DamagePart(AirframePartId.WingOuterL, 0.55);
                sim.Health = def.StructuralHealth * 0.70;
            }

            var opp = new AircraftSimulator(
                oppDef,
                AircraftState.CreateAirborne(
                    oppDef, 3020.0, 125.0, cases[idx].oppHeading, cases[idx].east, cases[idx].north),
                FlatGround.Instance,
                0x0036_9100UL + (ulong)idx);

            var pilot = new LearnedPilot(
                net,
                new PilotPerception(PerceptionProfile.Average.ApplyCanopy(def.Perception), 0x0036_9200UL + (ulong)idx));
            var oppPilot = new PursuitPilot();

            for (int tick = 0; tick < 600; tick++)
            {
                Controls c = pilot.Compute(sim, opp.State, 1.0 / 60.0);
                Assert.True(double.IsFinite(c.Elevator) && double.IsFinite(c.Aileron) && double.IsFinite(c.Throttle));
                sim.Step(c, 1.0 / 60.0);
                opp.Step(oppPilot.Compute(opp.State, sim.State, 1.0 / 60.0), 1.0 / 60.0);
                Assert.True(sim.State.IsFinite);
                Assert.False(sim.Crashed);
            }
        }
    }

    [Theory]
    [InlineData(AiPilotPersonality.Balanced, "fighter_v1.ispn")]
    [InlineData(AiPilotPersonality.TurnFighter, "fighter_turn.ispn")]
    [InlineData(AiPilotPersonality.BoomAndZoom, "fighter_bnz.ispn")]
    [InlineData(AiPilotPersonality.SurvivalFirst, "fighter_survivor.ispn")]
    public void AllShippedPersonalityPolicies_MeetBudget_ZeroAlloc_AndFlySafely(
        AiPilotPersonality personality,
        string expectedFilename)
    {
        Assert.Equal(expectedFilename, AiPilotProfile.DefaultPolicyFileName(personality));
        string policyPath = Path.Combine(FindRepoRoot(), "game", "assets", "ai", "policies", expectedFilename);
        Assert.True(File.Exists(policyPath), $"Expected personality policy at {policyPath}");

        long fileBytes = new FileInfo(policyPath).Length;
        Assert.InRange(fileBytes, 1024L, 2L * 1024L * 1024L);

        PolicyNetwork net = PolicyNetwork.Load(policyPath);
        Assert.Equal(PolicyObservationBuilder.ObservationDim, net.ObsDim);
        Assert.Equal(PolicyObservationBuilder.ActionDim, net.ActDim);

        double[] obs = new double[PolicyObservationBuilder.ObservationDim];
        double[] act = new double[PolicyObservationBuilder.ActionDim];
        for (int i = 0; i < obs.Length; i++)
        {
            obs[i] = (i - 20) * 0.03;
        }
        for (int i = 0; i < 1500; i++)
        {
            net.Evaluate(obs, act);
        }

        System.Threading.Thread.Sleep(15);
        for (int i = 0; i < 500; i++)
        {
            net.Evaluate(obs, act);
        }

        double[] samplesUs = new double[15];
        for (int b = 0; b < samplesUs.Length; b++)
        {
            var sw = Stopwatch.StartNew();
            for (int i = 0; i < 200; i++)
            {
                net.Evaluate(obs, act);
            }
            sw.Stop();
            samplesUs[b] = sw.Elapsed.TotalMicroseconds / 200.0;
        }
        Array.Sort(samplesUs);
        _output.WriteLine($"{expectedFilename} scalar latency: min={samplesUs[0]:F2} us, median={samplesUs[7]:F2} us");
#if !DEBUG
        Assert.True(samplesUs[0] < 20.0,
            $"{expectedFilename} exceeded 20 us Release budget: min={samplesUs[0]:F2} us");
#endif

        AircraftDefinition def = AircraftLoader.LoadFromDirectory(
            Path.Combine(AppContext.BaseDirectory, "aircraft", "spitfire-mk9"));
        AiPilotProfile profile = AiPilotProfile.Create(personality, AiSkillTier.Average, def.Perception);
        var pilot = new LearnedPilot(net, profile, new PilotPerception(profile.Perception, 0x0036_B001UL), noiseSeed: 0x0036_B002UL);
        var sim = new AircraftSimulator(
            def,
            AircraftState.CreateAirborne(def, 2800.0, 130.0, 0.0, 0.0, 0.0),
            FlatGround.Instance,
            0x0036_B003UL);
        AircraftState target = AircraftState.CreateAirborne(def, 2850.0, 125.0, DeterministicMath.Pi, 200.0, 1100.0);

        pilot.Compute(sim, target, 1.0 / 240.0);
        long alloc = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 240; i++)
            {
                Controls c = pilot.Compute(sim, target, 1.0 / 240.0);
                sim.Step(c, 1.0 / 240.0);
            }
        });
        Assert.Equal(0L, alloc);
        Assert.True(sim.State.IsFinite);
        Assert.False(sim.Crashed);
    }

    [Theory]
    [InlineData(AiSkillTier.Novice, 0.06)]
    [InlineData(AiSkillTier.Average, 0.025)]
    [InlineData(AiSkillTier.Veteran, 0.0)]
    public void AiPilotProfile_SkillTiers_AreDeterministic_AndZeroAlloc(
        AiSkillTier tier,
        double expectedNoiseSigma)
    {
        string policyPath = Path.Combine(FindRepoRoot(), "game", "assets", "ai", "policies", "fighter_v1.ispn");
        PolicyNetwork net = PolicyNetwork.Load(policyPath);
        AircraftDefinition def = AircraftLoader.LoadFromDirectory(
            Path.Combine(AppContext.BaseDirectory, "aircraft", "spitfire-mk9"));

        AiPilotProfile profile = AiPilotProfile.Create(AiPilotPersonality.Balanced, tier, def.Perception);
        Assert.Equal(expectedNoiseSigma, profile.ActionNoiseSigma, 6);
        Assert.Equal(AiPilotProfile.DefaultDecisionIntervalTicks, profile.DecisionIntervalTicks);

        ulong RunTier(ulong seed)
        {
            var pilot = new LearnedPilot(net, profile, new PilotPerception(profile.Perception, seed), noiseSeed: seed ^ 0x99UL);
            var sim = new AircraftSimulator(def, AircraftState.CreateAirborne(def, 2600.0, 130.0, 0.0, 0.0, 0.0), FlatGround.Instance, seed);
            AircraftState target = AircraftState.CreateAirborne(def, 2620.0, 128.0, 0.2, 80.0, 620.0);
            for (int tick = 0; tick < 240; tick++)
            {
                Controls c = pilot.Compute(sim, target, 1.0 / 240.0);
                sim.Step(c, 1.0 / 240.0);
            }
            return sim.State.StateHash();
        }

        Assert.Equal(RunTier(0x1234_5678UL), RunTier(0x1234_5678UL));
    }

    private sealed class SlopedGround : IGroundSurface
    {
        public double HeightAt(double eastMeters, double northMeters) =>
            200.0 + DeterministicMath.Max(0.0, northMeters * 0.15);
    }

    [Fact]
    public void PolicyObservationBuilder_EncodesEnvelopeTerrainAndPowerChannels_ZeroAlloc()
    {
        AircraftDefinition def = AircraftLoader.LoadFromDirectory(
            Path.Combine(AppContext.BaseDirectory, "aircraft", "spitfire-mk9"));
        var ground = new SlopedGround();
        var sim = new AircraftSimulator(
            def,
            AircraftState.CreateAirborne(def, 800.0, 180.0, 0.0, 0.0, 0.0),
            ground,
            0x0036_E001UL);
        sim.Step(new Controls(Throttle: 1.0, GearDown: 0.0, Mixture: 0.9), 1.0 / 240.0);

        var obs = new double[PolicyObservationBuilder.ObservationDim];
        var toTarget = new Vec3(0.0, 500.0, 20.0);
        var oppVel = new Vec3(0.0, 120.0, 0.0);

        PolicyObservationBuilder.WriteFromSimulator(obs, sim, null, 1.0, 100.0, toTarget, oppVel);
        long alloc = AllocationProbe.MinAllocatedBytes(() =>
            PolicyObservationBuilder.WriteFromSimulator(obs, sim, null, 1.0, 100.0, toTarget, oppVel));
        Assert.Equal(0L, alloc);

        Assert.InRange(obs[32], 0.25, 0.35);
        Assert.InRange(obs[33], 0.40, 0.55);
        Assert.InRange(obs[34], 0.70, 1.00);
        Assert.InRange(obs[35], 0.50, 0.80);
        Assert.InRange(obs[36], -0.2, 0.5);
        Assert.InRange(obs[37], 0.05, 0.8);
        Assert.InRange(obs[38], 1.0, 3.0);
        Assert.InRange(obs[39], 0.0, 1.5);
    }
}
