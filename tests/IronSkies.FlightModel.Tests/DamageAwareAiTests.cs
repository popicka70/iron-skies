using IronSkies.FlightModel.Ai;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;
using Xunit.Abstractions;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Quantitative verification suite for Spec 0160 Step 5 (Damage-Aware AI):
/// thermal/leak survival (>= 2x baseline) across PursuitPilot, BomberPilot, and LearnedPilot;
/// multi-engine bomber fire drill (fuel cut, cowl closure, feather, finite extinguisher 2 -> 1);
/// Engine1..3 detection in TacticalIntentLayer; wounded G / flutter envelope caps;
/// bailout signaling; and 0 B/tick allocation (ADR-0068 Pillar 5).
/// </summary>
public sealed class DamageAwareAiTests
{
    private const double Dt = 1.0 / 240.0;
    private readonly ITestOutputHelper _output;

    public DamageAwareAiTests(ITestOutputHelper output) => _output = output;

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

    private static AircraftDefinition Load(string id) =>
        AircraftLoader.LoadFromDirectory(Path.Combine(AppContext.BaseDirectory, "aircraft", id));

    private static PolicyNetwork LoadFighterPolicy() =>
        PolicyNetwork.Load(Path.Combine(FindRepoRoot(), "game", "assets", "ai", "policies", "fighter_v1.ispn"));

    /// <summary>
    /// Measures seconds until engine 0 seizes under a radiator coolant breach when flying at
    /// full throttle (1.0) and nominal radiator (0.5) baseline vs an AI pilot callback.
    /// </summary>
    private static double MeasureRadiatorBreachSurvivalSeconds(
        AircraftDefinition def,
        double initialAltM,
        double initialSpeedMs,
        double leakRatePerSec,
        double maxSeconds,
        Func<AircraftSimulator, Controls> controller,
        out double meanThrottle,
        out double meanRadiator)
    {
        var sim = new AircraftSimulator(
            def,
            AircraftState.CreateAirborne(def, initialAltM, initialSpeedMs, 0.0, 0.0, 0.0),
            FlatGround.Instance,
            0x0160_A101UL);
        sim.SetGearAndFlaps(0.0, 0.0);

        // Warm engine to normal operating cruise temp for 10 s before sustaining combat hit.
        for (int i = 0; i < 240 * 10; i++)
        {
            Controls warm = new BomberPilot().Compute(sim.State, new Vec3(0.0, 50_000.0, initialAltM), Dt);
            sim.Step(warm with { Throttle = 0.85, Radiator = 0.5 }, Dt);
        }

        sim.AirframeDamage.DamageEngineCoolantSite(0, CoolantBreachType.Radiator, leakRatePerSec);

        int maxTicks = (int)(maxSeconds / Dt);
        double sumThrottle = 0.0;
        double sumRadiator = 0.0;
        int samples = 0;
        for (int tick = 1; tick <= maxTicks; tick++)
        {
            Controls c = controller(sim);
            sumThrottle += c.Throttle;
            sumRadiator += c.Radiator;
            samples++;
            sim.Step(c, Dt);

            if (sim.EngineFailedAt(0) || sim.Crashed)
            {
                meanThrottle = samples > 0 ? sumThrottle / samples : 0.0;
                meanRadiator = samples > 0 ? sumRadiator / samples : 0.0;
                return tick * Dt;
            }
        }

        meanThrottle = samples > 0 ? sumThrottle / samples : 0.0;
        meanRadiator = samples > 0 ? sumRadiator / samples : 0.0;
        return maxSeconds;
    }

    [Fact]
    public void DamagedPursuitBomberAndLearnedPilots_ThrottleBackOpenRadiator_AndSurviveAtLeast2xBaseline()
    {
        AircraftDefinition spit = Load("spitfire-mk9");
        AircraftDefinition lanc = Load("lancaster-b1");
        PolicyNetwork fighterPolicy = LoadFighterPolicy();
        const double leakRate = 0.0065;
        const double maxSec = 420.0;

        // 1. Full-throttle fighter baseline (Throttle = 1.0, Radiator = 0.5).
        var baselineNav = new BomberPilot();
        double baseFighterSec = MeasureRadiatorBreachSurvivalSeconds(
            spit, 2200.0, 118.0, leakRate, maxSec,
            sim => baselineNav.Compute(sim.State, new Vec3(0.0, 100_000.0, 2200.0), Dt) with
            {
                Throttle = 1.0,
                Radiator = 0.5,
            },
            out _, out _);
        Assert.InRange(baseFighterSec, 25.0, 200.0);

        // 2. Damage-aware PursuitPilot on Spitfire Mk IX.
        var pursuit = new PursuitPilot { HomeDirectionEnu = Vec3.UnitY };
        AircraftState bandit = AircraftState.CreateAirborne(spit, 2200.0, 115.0, 0.0, 0.0, 1500.0);
        double pursuitSec = MeasureRadiatorBreachSurvivalSeconds(
            spit, 2200.0, 118.0, leakRate, maxSec,
            sim => pursuit.Compute(sim, bandit, Dt),
            out double pursuitThr, out double pursuitRad);

        Assert.True(pursuit.RtbDamaged);
        Assert.InRange(pursuitThr, 0.35, 0.56);
        Assert.True(pursuitRad >= 0.99, $"Expected PursuitPilot radiator ~1.0, got {pursuitRad:F2}");
        Assert.True(pursuitSec >= baseFighterSec * 2.0,
            $"PursuitPilot survival {pursuitSec:F1}s must be >= 2x baseline {baseFighterSec:F1}s");

        // 3. Damage-aware LearnedPilot + TacticalIntentLayer on Spitfire Mk IX (preserves 40-dim ISPN layout).
        Assert.Equal(40, PolicyObservationBuilder.ObservationDim);
        var tactical = new TacticalIntentLayer(homeDirectionEnu: Vec3.UnitY);
        var learned = new LearnedPilot(
            fighterPolicy,
            new PilotPerception(PerceptionProfile.Average.ApplyCanopy(spit.Perception), seed: 0x0160_1001UL),
            tactical: tactical);
        double learnedSec = MeasureRadiatorBreachSurvivalSeconds(
            spit, 2200.0, 118.0, leakRate, maxSec,
            sim => learned.Compute(sim, bandit, Dt),
            out double learnedThr, out double learnedRad);

        Assert.Equal(TacticalIntent.RtbDamaged, learned.CurrentIntent);
        Assert.InRange(learnedThr, 0.35, 0.56);
        Assert.True(learnedRad >= 0.99, $"Expected LearnedPilot radiator ~1.0, got {learnedRad:F2}");
        Assert.True(learnedSec >= baseFighterSec * 2.0,
            $"LearnedPilot survival {learnedSec:F1}s must be >= 2x baseline {baseFighterSec:F1}s");

        // 4. Full-throttle bomber baseline vs damage-aware BomberPilot on Lancaster B.I (liquid-cooled Merlin).
        var bomberBaseNav = new BomberPilot();
        double baseBomberSec = MeasureRadiatorBreachSurvivalSeconds(
            lanc, 2500.0, 102.0, leakRate, maxSec,
            sim => bomberBaseNav.Compute(sim.State, new Vec3(0.0, 100_000.0, 2500.0), Dt) with
            {
                Throttle = 1.0,
                Radiator = 0.5,
            },
            out _, out _);
        Assert.InRange(baseBomberSec, 25.0, 200.0);

        var bomber = new BomberPilot { HomeDirectionEnu = Vec3.UnitY };
        double bomberSec = MeasureRadiatorBreachSurvivalSeconds(
            lanc, 2500.0, 102.0, leakRate, maxSec,
            sim => bomber.Compute(sim, new Vec3(0.0, 100_000.0, 2500.0), Dt),
            out double bomberThr, out double bomberRad);

        Assert.True(bomber.RtbDamaged);
        Assert.InRange(bomberThr, 0.35, 0.56);
        Assert.True(bomberRad >= 0.99, $"Expected BomberPilot radiator ~1.0, got {bomberRad:F2}");
        Assert.True(bomberSec >= baseBomberSec * 2.0,
            $"BomberPilot survival {bomberSec:F1}s must be >= 2x baseline {baseBomberSec:F1}s");

        _output.WriteLine(
            $"Radiator breach survival: fighter base={baseFighterSec:F1}s | Pursuit={pursuitSec:F1}s ({pursuitSec / baseFighterSec:F2}x, thr={pursuitThr:F2}, rad={pursuitRad:F2}) | " +
            $"Learned={learnedSec:F1}s ({learnedSec / baseFighterSec:F2}x, thr={learnedThr:F2}, rad={learnedRad:F2}) | " +
            $"Lancaster base={baseBomberSec:F1}s | Bomber={bomberSec:F1}s ({bomberSec / baseBomberSec:F2}x, thr={bomberThr:F2}, rad={bomberRad:F2})");
    }

    [Theory]
    [InlineData("b17g", 0)]
    [InlineData("b17g", 2)]
    [InlineData("lancaster-b1", 1)]
    [InlineData("lancaster-b1", 3)]
    public void MultiEngineBomberPilot_CutsFuelFeathersBurningNacelle_AndFiresFiniteExtinguisher(
        string aircraftId, int burningEngine)
    {
        AircraftDefinition def = Load(aircraftId);
        var sim = new AircraftSimulator(
            def,
            AircraftState.CreateAirborne(def, 2400.0, 105.0, 0.0, 0.0, 0.0),
            FlatGround.Instance,
            0x0160_B170UL + (ulong)burningEngine);
        sim.SetGearAndFlaps(0.0, 0.0);

        Assert.Equal((byte)2, sim.EngineExtinguisherChargesAt(burningEngine));
        sim.AirframeDamage.IgniteEngine(burningEngine, 0.88, FireClass.EngineOilFuel);

        var pilot = new BomberPilot { HomeDirectionEnu = Vec3.UnitY };
        var waypoint = new Vec3(0.0, 80_000.0, 2400.0);
        byte expectedBit = (byte)(1 << burningEngine);

        bool sawFuelCut = false;
        bool sawCowlClosed = false;
        bool sawExtinguishPulse = false;

        for (int tick = 0; tick < 240 * 8; tick++)
        {
            Controls c = pilot.Compute(sim, waypoint, Dt);
            if ((c.FuelShutoffMask & expectedBit) != 0) sawFuelCut = true;
            if (sim.AirframeDamage.EngineFireIntensity(burningEngine) > 0.05 && c.Radiator <= 0.01) sawCowlClosed = true;
            if ((c.EngineExtinguishMask & expectedBit) != 0) sawExtinguishPulse = true;
            sim.Step(c, Dt);
        }

        Assert.True(sawFuelCut, $"{aircraftId} eng {burningEngine}: expected FuelShutoffMask bit set");
        Assert.True(sawCowlClosed, $"{aircraftId} eng {burningEngine}: expected cowl/radiator closed during fire");
        Assert.True(sawExtinguishPulse, $"{aircraftId} eng {burningEngine}: expected EngineExtinguishMask pulse");
        Assert.True(sim.EngineFeatheredAt(burningEngine), $"{aircraftId} eng {burningEngine}: expected prop feathered");
        Assert.True((pilot.DesiredFeatherMask & expectedBit) != 0);
        Assert.Equal(0.0, sim.AirframeDamage.EngineFireIntensity(burningEngine));
        Assert.Equal(0.0, sim.Damage.Fire);
        Assert.Equal((byte)1, sim.EngineExtinguisherChargesAt(burningEngine)); // 2 -> 1, bottle #2 conserved!
        Assert.True(sim.State.IsFinite);
        Assert.False(sim.Crashed);

        // Surviving engines must stay un-feathered and fueled.
        for (int e = 0; e < sim.EngineCount; e++)
        {
            if (e != burningEngine)
            {
                Assert.False(sim.EngineFeatheredAt(e), $"{aircraftId} healthy eng {e} must stay unfeathered");
                Assert.False(sim.EngineFuelStarvedAt(e), $"{aircraftId} healthy eng {e} must stay fueled");
            }
        }
    }

    [Theory]
    [InlineData(1)]
    [InlineData(2)]
    [InlineData(3)]
    public void TacticalIntentLayer_DetectsDamageOnEngines1Through3_NotJustEngine0(int damagedEngine)
    {
        AircraftDefinition b17 = Load("b17g");
        var sim = new AircraftSimulator(
            b17,
            AircraftState.CreateAirborne(b17, 3000.0, 105.0, 0.0, 0.0, 0.0),
            FlatGround.Instance,
            0x0160_E000UL + (ulong)damagedEngine);
        sim.SetGearAndFlaps(0.0, 0.0);

        // Engine 0 stays 100% healthy; damage ONLY Engine 1, 2, or 3.
        Assert.Equal(1.0, sim.AirframeDamage.EngineIntegrityAt(0));
        AirframePartId engPart = (AirframePartId)((int)AirframePartId.Engine0 + damagedEngine);
        sim.AirframeDamage.DamagePart(engPart, 0.65);

        var layer = new TacticalIntentLayer(updateIntervalTicks: 240, homeDirectionEnu: Vec3.UnitX);
        var ahead = new PerceivedContact(true, true, new Vec3(0.0, 600.0, 0.0), Vec3.Zero, 0.0);

        bool overrideActive = layer.Update(sim, in ahead, Dt);
        Assert.True(overrideActive);
        Assert.Equal(TacticalIntent.RtbDamaged, layer.CurrentIntent);

        // PolicyObservationBuilder keeps exact 40-dim layout and reflects multi-engine minimum integrity in obs[15].
        double[] obs = new double[PolicyObservationBuilder.ObservationDim];
        PolicyObservationBuilder.WriteFromSimulator(obs, sim, null, 0.7, 100.0, new Vec3(0.0, 600.0, 0.0), Vec3.Zero);
        Assert.Equal(40, obs.Length);
        Assert.InRange(obs[15], 0.30, 0.40);
    }

    [Fact]
    public void WoundedFighter_RespectsReducedGAndFlutterCaps_WithoutTearingWingOff()
    {
        AircraftDefinition spit = Load("spitfire-mk9");
        PolicyNetwork fighterPolicy = LoadFighterPolicy();

        // 1. Reduced-G wing bending protection under hard break-turn demand.
        var simG = new AircraftSimulator(
            spit,
            AircraftState.CreateAirborne(spit, 3000.0, 155.0, 0.0, 0.0, 0.0),
            FlatGround.Instance,
            0x0160_6001UL);
        simG.SetGearAndFlaps(0.0, 0.0);
        simG.AirframeDamage.DamagePart(AirframePartId.WingInnerL, 0.55); // integrity 0.45 -> weakened n_ult,eff

        AiDamageAssessment assess = AiDamageResponse.Assess(simG);
        Assert.True(assess.SafePositiveG < spit.LimitLoadPositiveG * 0.65,
            $"Expected reduced safe G cap, got {assess.SafePositiveG:F2}g vs intact {spit.LimitLoadPositiveG:F2}g");

        // Place target 90 deg abeam at close range to provoke maximum-rate turn from LearnedPilot.
        var learned = new LearnedPilot(fighterPolicy, new PilotPerception(PerceptionProfile.Average, seed: 77UL));
        AircraftState abeamTarget = AircraftState.CreateAirborne(spit, 3000.0, 130.0, DeterministicMath.Pi * 0.5, 450.0, 100.0);
        double maxObservedG = 0.0;
        for (int tick = 0; tick < 240 * 8; tick++)
        {
            Controls c = learned.Compute(simG, abeamTarget, Dt);
            simG.Step(c, Dt);
            if (simG.Telemetry.LoadFactorG > maxObservedG)
            {
                maxObservedG = simG.Telemetry.LoadFactorG;
            }
        }
        Assert.False(simG.AirframeDamage.IsDetached(AirframePartId.WingInnerL),
            "Wounded fighter must not tear its own inner wing off during hard break turn.");
        Assert.False(simG.AirframeDamage.IsDetached(AirframePartId.WingOuterL),
            "Wounded fighter must not tear its own outer wing off during hard break turn.");
        Assert.True(maxObservedG < spit.LimitLoadPositiveG * 0.72,
            $"Peak G {maxObservedG:F2}g exceeded wounded structural envelope.");

        // 2. Flutter speed V_f protection: mass-balance damaged aileron cuts V_f nearly in half.
        // Compare unguarded PursuitPilot diving after a low target (tears aileron off) vs damage-aware PursuitPilot (keeps it attached).
        var simVfUnguarded = new AircraftSimulator(
            spit,
            AircraftState.CreateAirborne(spit, 3500.0, 120.0, 0.0, 0.0, 0.0),
            FlatGround.Instance,
            0x0160_6002UL);
        simVfUnguarded.SetGearAndFlaps(0.0, 0.0);
        simVfUnguarded.AirframeDamage.DamageMassBalance(AirframePartId.AileronL, 1.0);

        var simVf = new AircraftSimulator(
            spit,
            AircraftState.CreateAirborne(spit, 3500.0, 120.0, 0.0, 0.0, 0.0),
            FlatGround.Instance,
            0x0160_6002UL);
        simVf.SetGearAndFlaps(0.0, 0.0);
        simVf.AirframeDamage.DamageMassBalance(AirframePartId.AileronL, 1.0);
        double damagedVf = simVf.ComputeControlSurfaceFlutterSpeedMs(AirframePartId.AileronL);
        Assert.True(damagedVf < spit.VneIasMs * 0.60);

        var unguardedPursuit = new PursuitPilot();
        var pursuit = new PursuitPilot { HomeDirectionEnu = Vec3.UnitY };
        AircraftState lowTarget = AircraftState.CreateAirborne(spit, 1500.0, 140.0, 0.0, 0.0, 900.0);
        for (int tick = 0; tick < 240 * 8; tick++)
        {
            simVfUnguarded.Step(unguardedPursuit.Compute(simVfUnguarded.State, lowTarget, Dt), Dt);

            Controls c = pursuit.Compute(simVf, lowTarget, Dt);
            if (tick < 120)
            {
                // Above 0.85 * V_f, AI must chop throttle and avoid diving faster into flutter!
                Assert.True(c.Throttle <= 0.25, $"Expected throttle chop near V_f ({damagedVf:F1} m/s), got {c.Throttle:F2}");
            }
            simVf.Step(c, Dt);
        }
        Assert.True(simVfUnguarded.AirframeDamage.IsDetached(AirframePartId.AileronL),
            "Baseline unguarded dive after low target should exceed damaged V_f and tear off mass-balance-damaged aileron.");
        Assert.False(simVf.AirframeDamage.IsDetached(AirframePartId.AileronL),
            "Damage-aware fighter must slow below damaged V_f and keep aileron attached.");

        _output.WriteLine($"Wounded envelope: peakG={maxObservedG:F2}g (cap={assess.SafePositiveG:F2}g), damagedVf={damagedVf:F1} m/s");
    }

    [Fact]
    public void UnrecoverableDamage_SignalsBailout_AndSeveredElevatorUsesTrimTabBackup()
    {
        AircraftDefinition spit = Load("spitfire-mk9");

        // 1. Detached wing -> BailoutRequested on PursuitPilot, BomberPilot, LearnedPilot, TacticalIntentLayer.
        var simWingLost = new AircraftSimulator(spit, AircraftState.CreateAirborne(spit, 2500.0, 120.0));
        simWingLost.SetGearAndFlaps(0.0, 0.0);
        simWingLost.AirframeDamage.DetachPart(AirframePartId.WingInnerL);

        var pursuit = new PursuitPilot();
        var bomber = new BomberPilot();
        var tactical = new TacticalIntentLayer();
        var learned = new LearnedPilot(LoadFighterPolicy(), tactical: tactical);
        AircraftState target = AircraftState.CreateAirborne(spit, 2500.0, 120.0, 0.0, 0.0, 600.0);

        Controls cp = pursuit.Compute(simWingLost, target, Dt);
        Controls cb = bomber.Compute(simWingLost, new Vec3(0.0, 10_000.0, 2500.0), Dt);
        Controls cl = learned.Compute(simWingLost, target, Dt);

        Assert.True(pursuit.BailoutRequested);
        Assert.True(bomber.BailoutRequested);
        Assert.True(learned.BailoutRequested);
        Assert.True(tactical.BailoutRequested);
        Assert.Equal(0.0, cp.Throttle);
        Assert.Equal(0.0, cb.Throttle);
        Assert.Equal(0.0, cl.Throttle);
        Assert.False(cp.Fire);
        Assert.False(cl.Fire);

        // 2. Unextinguished cockpit breach (fire + CockpitSmoke, no bottle) -> BailoutRequested.
        var simCockpit = new AircraftSimulator(spit, AircraftState.CreateAirborne(spit, 2500.0, 120.0));
        simCockpit.SetGearAndFlaps(0.0, 0.0);
        simCockpit.AirframeDamage.IgniteZone(0, 0.80, FireClass.FuelTank);
        simCockpit.AirframeDamage.FailEquipment(EquipmentFailureFlags.CockpitSmoke);
        var pursuitCockpit = new PursuitPilot();
        Controls cc = pursuitCockpit.Compute(simCockpit, target, Dt);
        Assert.True(pursuitCockpit.BailoutRequested);
        Assert.Equal(0.0, cc.Throttle);

        // 3. Severed elevator linkage with surviving trim tab -> fly-by-tab routes pitch into TrimElevator.
        var simTab = new AircraftSimulator(spit, AircraftState.CreateAirborne(spit, 400.0, 115.0));
        simTab.SetGearAndFlaps(0.0, 0.0);
        simTab.AirframeDamage.SeverControlRun(ControlRunAxis.Elevator, bypassRedundancy: true);
        var pursuitTab = new PursuitPilot { HomeDirectionEnu = Vec3.UnitY };
        Controls cTab = pursuitTab.Compute(simTab, target, Dt);
        Assert.True(pursuitTab.RtbDamaged);
        Assert.True(System.Math.Abs(cTab.TrimElevator) > 0.05,
            $"Expected fly-by-tab TrimElevator actuation on severed elevator run, got {cTab.TrimElevator:F3}");
    }

    [Fact]
    public void DamagedAiPilots_AllocateZeroBytes_AndAreBitExactDeterministic()
    {
        AircraftDefinition b17 = Load("b17g");
        AircraftDefinition spit = Load("spitfire-mk9");
        PolicyNetwork fighterPolicy = LoadFighterPolicy();

        var simBomber = new AircraftSimulator(b17, AircraftState.CreateAirborne(b17, 2500.0, 105.0), FlatGround.Instance, 0x0160_0001UL);
        simBomber.SetGearAndFlaps(0.0, 0.0);
        simBomber.AirframeDamage.IgniteEngine(1, 0.70, FireClass.EngineOilFuel);
        simBomber.AirframeDamage.DamageEngineFluid(2, 0.0, 0.004);
        var bomber = new BomberPilot { HomeDirectionEnu = Vec3.UnitY };
        var wp = new Vec3(0.0, 50_000.0, 2500.0);

        var simFighter = new AircraftSimulator(spit, AircraftState.CreateAirborne(spit, 2500.0, 125.0), FlatGround.Instance, 0x0160_0002UL);
        simFighter.SetGearAndFlaps(0.0, 0.0);
        simFighter.AirframeDamage.DamageEngineCoolantSite(0, CoolantBreachType.Radiator, 0.005);
        simFighter.AirframeDamage.DamagePart(AirframePartId.WingInnerL, 0.40);
        var pursuit = new PursuitPilot(new PilotPerception(PerceptionProfile.Average, seed: 11UL)) { HomeDirectionEnu = Vec3.UnitX };
        var tactical = new TacticalIntentLayer(updateIntervalTicks: 10, homeDirectionEnu: Vec3.UnitX);
        var learned = new LearnedPilot(fighterPolicy, new PilotPerception(PerceptionProfile.Average, seed: 12UL), tactical: tactical);
        AircraftState target = AircraftState.CreateAirborne(spit, 2520.0, 120.0, 0.2, 200.0, 750.0);

        // Warmup JIT across all paths.
        bomber.Compute(simBomber, wp, Dt);
        pursuit.Compute(simFighter, target, Dt);
        learned.Compute(simFighter, target, Dt);

        long bomberAlloc = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 240; i++) bomber.Compute(simBomber, wp, Dt);
        });
        long pursuitAlloc = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 240; i++) pursuit.Compute(simFighter, target, Dt);
        });
        long learnedAlloc = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 240; i++) learned.Compute(simFighter, target, Dt);
        });

        Assert.Equal(0L, bomberAlloc);
        Assert.Equal(0L, pursuitAlloc);
        Assert.Equal(0L, learnedAlloc);

        // Bit-exact determinism check under active fire & leak damage.
        ulong RunDamagedDeterministic(ulong seed)
        {
            var sim = new AircraftSimulator(b17, AircraftState.CreateAirborne(b17, 2400.0, 105.0), FlatGround.Instance, seed);
            sim.SetGearAndFlaps(0.0, 0.0);
            sim.AirframeDamage.IgniteEngine(0, 0.85, FireClass.EngineOilFuel);
            sim.AirframeDamage.DamageEngineFluid(2, 0.0, 0.005);
            var p = new BomberPilot { HomeDirectionEnu = Vec3.UnitY };
            for (int tick = 0; tick < 240 * 3; tick++)
            {
                sim.Step(p.Compute(sim, wp, Dt), Dt);
            }
            return sim.State.StateHash();
        }

        Assert.Equal(RunDamagedDeterministic(0x0160_D370UL), RunDamagedDeterministic(0x0160_D370UL));
    }

    [Fact]
    public void LearnedPilotWithoutTacticalLayer_AndRadialOilLeak_SurviveAtLeast2xBaseline()
    {
        AircraftDefinition spit = Load("spitfire-mk9");
        AircraftDefinition fw190 = Load("fw190-a8");
        PolicyNetwork fighterPolicy = LoadFighterPolicy();
        const double maxSec = 360.0;

        // 1. Standalone LearnedPilot (tactical: null) still throttles back & opens radiator on radiator breach.
        var baseNav = new BomberPilot();
        double baseSpitSec = MeasureRadiatorBreachSurvivalSeconds(
            spit, 2200.0, 118.0, 0.0065, maxSec,
            sim => baseNav.Compute(sim.State, new Vec3(0.0, 100_000.0, 2200.0), Dt) with { Throttle = 1.0, Radiator = 0.5 },
            out _, out _);

        var standaloneLearned = new LearnedPilot(
            fighterPolicy,
            new PilotPerception(PerceptionProfile.Average.ApplyCanopy(spit.Perception), seed: 0x0160_2001UL),
            tactical: null);
        AircraftState bandit = AircraftState.CreateAirborne(spit, 2200.0, 115.0, 0.0, 0.0, 1200.0);
        double learnedStandaloneSec = MeasureRadiatorBreachSurvivalSeconds(
            spit, 2200.0, 118.0, 0.0065, maxSec,
            sim => standaloneLearned.Compute(sim, bandit, Dt),
            out double standaloneThr, out double standaloneRad);

        Assert.InRange(standaloneThr, 0.35, 0.56);
        Assert.True(standaloneRad >= 0.99);
        Assert.True(learnedStandaloneSec >= baseSpitSec * 2.0,
            $"Standalone LearnedPilot survival {learnedStandaloneSec:F1}s must be >= 2x baseline {baseSpitSec:F1}s");

        // 2. Single-engine fighter fire without bottles (Spitfire Mk IX): cuts fuel, closes cowl, applies sideslip, zero bottles spent.
        var simFire = new AircraftSimulator(spit, AircraftState.CreateAirborne(spit, 2500.0, 125.0), FlatGround.Instance, 0x0160_F100UL);
        simFire.SetGearAndFlaps(0.0, 0.0);
        Assert.Equal((byte)0, simFire.EngineExtinguisherChargesAt(0));
        simFire.AirframeDamage.IgniteEngine(0, 0.70, FireClass.PressurizedFuelLine);
        var pursuitFire = new PursuitPilot { HomeDirectionEnu = Vec3.UnitY };
        Controls cf = pursuitFire.Compute(simFire, bandit, Dt);
        Assert.True((cf.FuelShutoffMask & 0x01) != 0, "Expected fuel shutoff on burning single-engine fighter");
        Assert.Equal(0.0, cf.Throttle);
        Assert.Equal(0.0, cf.Radiator);
        Assert.Equal((byte)0, cf.EngineExtinguishMask);
        Assert.True(System.Math.Abs(cf.Rudder) > 0.25, $"Expected sideslip rudder deflection away from nose fire, got {cf.Rudder:F2}");

        // 3. Air-cooled radial (fw190-a8) with pressurized oil leak: PursuitPilot throttles back & opens cowl flaps.
        var simRadial = new AircraftSimulator(fw190, AircraftState.CreateAirborne(fw190, 2200.0, 125.0), FlatGround.Instance, 0x0160_A800UL);
        simRadial.SetGearAndFlaps(0.0, 0.0);
        simRadial.AirframeDamage.DamageEngineFluid(0, coolantLeakRate: 0.02, oilLeakRate: 0.008);
        Assert.Equal(0.0, simRadial.AirframeDamage.EngineCoolantLeakRateAt(0)); // radial has zero coolant
        var pursuitRadial = new PursuitPilot { HomeDirectionEnu = Vec3.UnitY };
        Controls cr = pursuitRadial.Compute(simRadial, bandit, Dt);
        Assert.True(pursuitRadial.RtbDamaged);
        Assert.InRange(cr.Throttle, 0.35, 0.55);
        Assert.Equal(1.0, cr.Radiator);

        _output.WriteLine(
            $"Standalone LearnedPilot survival: {learnedStandaloneSec:F1}s vs base {baseSpitSec:F1}s ({learnedStandaloneSec / baseSpitSec:F2}x, thr={standaloneThr:F2}, rad={standaloneRad:F2})");
    }
}
