using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;
using Xunit.Abstractions;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Verification suite for Spec 0160 §1 / ADR-0068 Pillar 5 snapshot-safe reconciliation:
/// proves 50 consecutive predicted replay corrections during active coolant/oil/fuel leaks,
/// engine thermal wear, and multi-zone fire produce &lt; 0.5% cumulative drift vs authoritative
/// server with strict 0 B heap allocation.
/// </summary>
public sealed class ReconciliationDamageTests
{
    private const double Dt = 1.0 / 240.0;
    private readonly ITestOutputHelper _output;

    public ReconciliationDamageTests(ITestOutputHelper output) => _output = output;

    private static AircraftDefinition Load(string id) =>
        AircraftLoader.LoadFromDirectory(Path.Combine(AppContext.BaseDirectory, "aircraft", id));

    private static AircraftSimulator CreateDamagedSpitfire()
    {
        AircraftDefinition spit = Load("spitfire-mk9");
        var state = AircraftState.CreateAirborne(spit, 1500.0, 125.0);
        var sim = new AircraftSimulator(spit, state)
        {
            AllowIrreversibleStructuralFailure = false,
        };
        sim.SetGearAndFlaps(0.0, 0.0);

        // Induce simultaneous active coolant leak, oil leak, tank puncture, and engine fire.
        sim.AirframeDamage.DamageEngineCoolantSite(0, CoolantBreachType.Header, 0.055);
        sim.AirframeDamage.DamageEngineOilSite(0, pressurizedCooler: true, 0.045);
        var rng = new DeterministicRandom(0x0160_0202UL);
        sim.AirframeDamage.PunctureTank(0, 8.0, selfSealing: false, incendiary: false, ref rng);
        sim.AirframeDamage.IgniteEngine(0, 0.55, FireClass.EngineOilFuel);

        // Warm up 5 seconds so coolant/oil overheat and thermal wear are actively climbing.
        var cruise = new Controls(Throttle: 0.90, GearDown: 0.0, Radiator: 0.25, Mixture: 0.90);
        for (int i = 0; i < 240 * 5; i++)
        {
            sim.Step(cruise, Dt);
        }
        return sim;
    }

    [Fact]
    public void FiftyConsecutiveReconciliations_ProduceUnderHalfPercentDrift_AndPreventReplayDoubleStepping()
    {
        AircraftSimulator server = CreateDamagedSpitfire();
        AircraftSimulator protectedClient = CreateDamagedSpitfire();
        AircraftSimulator unprotectedClient = CreateDamagedSpitfire();

        var snapshot = new AirframeAndPropulsionSnapshot();
        var controls = new Controls(Throttle: 0.85, GearDown: 0.0, Radiator: 0.30, Mixture: 0.90);
        Controls replayControls = LocalReconciliationPolicy.StripCombatSideEffects(in controls);

        const int corrections = 50;
        const int forwardSubStepsPerTick = 8; // 1 server tick (1/30 s)
        const int replaySubStepsPerCorrection = 24; // 3 unacked input frames replayed on every correction

        for (int c = 0; c < corrections; c++)
        {
            for (int s = 0; s < forwardSubStepsPerTick; s++)
            {
                server.Step(controls, Dt);
                protectedClient.Step(controls, Dt);
                unprotectedClient.Step(controls, Dt);
            }

            // Protected client: snapshot/restore damage, thermal, wear, fire, and fuel around rewind replay.
            Vec3 authPos = server.State.Position;
            Vec3 authVel = server.State.VelocityEnu;
            Quat authOri = server.State.Orientation;
            Vec3 authOmega = server.State.AngularVelocityBody;

            snapshot.Capture(protectedClient);
            protectedClient.State.Position = authPos;
            protectedClient.State.VelocityEnu = authVel;
            protectedClient.State.Orientation = authOri;
            protectedClient.State.AngularVelocityBody = authOmega;
            for (int r = 0; r < replaySubStepsPerCorrection; r++)
            {
                protectedClient.Step(replayControls, Dt);
            }
            snapshot.Restore(protectedClient);

            // Restore kinematic pose back to server tick boundary for apples-to-apples comparison on next tick.
            protectedClient.State.Position = server.State.Position;
            protectedClient.State.VelocityEnu = server.State.VelocityEnu;
            protectedClient.State.Orientation = server.State.Orientation;
            protectedClient.State.AngularVelocityBody = server.State.AngularVelocityBody;

            // Unprotected control client: replays WITHOUT snapshot/restore (the pre-0160 bug).
            unprotectedClient.State.Position = authPos;
            unprotectedClient.State.VelocityEnu = authVel;
            unprotectedClient.State.Orientation = authOri;
            unprotectedClient.State.AngularVelocityBody = authOmega;
            for (int r = 0; r < replaySubStepsPerCorrection; r++)
            {
                unprotectedClient.Step(replayControls, Dt);
            }
        }

        double coolantDriftPct = DeterministicMath.Abs(protectedClient.AirframeDamage.EngineCoolantAt(0) - server.AirframeDamage.EngineCoolantAt(0)) * 100.0;
        double oilDriftPct = DeterministicMath.Abs(protectedClient.AirframeDamage.EngineOilAt(0) - server.AirframeDamage.EngineOilAt(0)) * 100.0;
        double wearDriftPct = DeterministicMath.Abs(protectedClient.EngineThermalWearAt(0) - server.EngineThermalWearAt(0)) * 100.0;
        double fuelDriftPct = DeterministicMath.Abs(protectedClient.State.FuelKg - server.State.FuelKg)
            / DeterministicMath.Max(1.0, server.Definition.FuelMassKg) * 100.0;
        double fireDriftPct = DeterministicMath.Abs(protectedClient.AirframeDamage.EngineFireIntensity(0) - server.AirframeDamage.EngineFireIntensity(0)) * 100.0;
        double sparTempDriftC = DeterministicMath.Abs(protectedClient.SparTemperatureC(0) - server.SparTemperatureC(0));

        double unprotectedCoolantDriftPct = DeterministicMath.Abs(unprotectedClient.AirframeDamage.EngineCoolantAt(0) - server.AirframeDamage.EngineCoolantAt(0)) * 100.0;
        double unprotectedOilDriftPct = DeterministicMath.Abs(unprotectedClient.AirframeDamage.EngineOilAt(0) - server.AirframeDamage.EngineOilAt(0)) * 100.0;

        _output.WriteLine(
            $"50 reconciliations (Spitfire Mk IX): protected drift coolant={coolantDriftPct:F6}% oil={oilDriftPct:F6}% " +
            $"wear={wearDriftPct:F6}% fuel={fuelDriftPct:F6}% fire={fireDriftPct:F6}% spar={sparTempDriftC:F4}C | " +
            $"unprotected drift coolant={unprotectedCoolantDriftPct:F1}% oil={unprotectedOilDriftPct:F1}%");

        // Control check: verify leaks/wear/fire were genuinely active and unprotected replay severely double-stepped.
        Assert.True(unprotectedCoolantDriftPct > 5.0 || unprotectedOilDriftPct > 5.0,
            "Unprotected replay should demonstrate substantial double-stepping drift.");

        // Spec 0160 quantitative gate: < 0.5% cumulative drift across all systems.
        Assert.True(coolantDriftPct < 0.5, $"Coolant drift {coolantDriftPct:F4}% >= 0.5%");
        Assert.True(oilDriftPct < 0.5, $"Oil drift {oilDriftPct:F4}% >= 0.5%");
        Assert.True(wearDriftPct < 0.5, $"Thermal wear drift {wearDriftPct:F4}% >= 0.5%");
        Assert.True(fuelDriftPct < 0.5, $"Fuel drift {fuelDriftPct:F4}% >= 0.5%");
        Assert.True(fireDriftPct < 0.5, $"Fire intensity drift {fireDriftPct:F4}% >= 0.5%");
        Assert.True(sparTempDriftC < 0.5, $"Spar temp drift {sparTempDriftC:F4} C >= 0.5 C");
    }

    [Fact]
    public void MultiEngineAndJetReconciliation_PreservesExtinguisherChargesAndJetThermalWear()
    {
        // Multi-engine B-17G: verify finite extinguisher bottle is NOT double-discharged on rewind replay.
        AircraftDefinition b17 = Load("b17g");
        var b17Server = new AircraftSimulator(b17, AircraftState.CreateAirborne(b17, 3000.0, 95.0))
        {
            AllowIrreversibleStructuralFailure = false,
        };
        var b17Client = new AircraftSimulator(b17, AircraftState.CreateAirborne(b17, 3000.0, 95.0))
        {
            AllowIrreversibleStructuralFailure = false,
        };
        b17Server.AirframeDamage.IgniteEngine(0, 0.70, FireClass.EngineOilFuel);
        b17Client.AirframeDamage.IgniteEngine(0, 0.70, FireClass.EngineOilFuel);

        var fireBottleCtrl = new Controls(Throttle: 0.70, GearDown: 0.0, EngineExtinguishMask: 0x01);
        Controls stripped = LocalReconciliationPolicy.StripCombatSideEffects(in fireBottleCtrl);
        Assert.Equal((byte)0, stripped.EngineExtinguishMask);
        Assert.False(stripped.Extinguish);

        // One real press uses 1 bottle (2 -> 1); 10 replays must keep charges == 1.
        b17Server.Step(fireBottleCtrl, Dt);
        b17Client.Step(fireBottleCtrl, Dt);
        Assert.Equal((byte)1, b17Server.EngineExtinguisherChargesAt(0));

        var snap = new AirframeAndPropulsionSnapshot();
        for (int i = 0; i < 10; i++)
        {
            snap.Capture(b17Client);
            for (int r = 0; r < 16; r++)
            {
                b17Client.Step(stripped, Dt);
            }
            snap.Restore(b17Client);
        }
        Assert.Equal((byte)1, b17Client.EngineExtinguisherChargesAt(0));

        // Jet Me 262: verify JetEngineModel EGT + Tinidur creep wear don't double-step.
        AircraftDefinition me262 = Load("me262-a1a");
        var jetServer = new AircraftSimulator(me262, AircraftState.CreateAirborne(me262, 2000.0, 175.0))
        {
            AllowIrreversibleStructuralFailure = false,
        };
        var jetClient = new AircraftSimulator(me262, AircraftState.CreateAirborne(me262, 2000.0, 175.0))
        {
            AllowIrreversibleStructuralFailure = false,
        };
        jetServer.AirframeDamage.DamageJetBlades(0, 0.35);
        jetClient.AirframeDamage.DamageJetBlades(0, 0.35);
        var jetCtrl = new Controls(Throttle: 0.95, GearDown: 0.0);

        for (int i = 0; i < 30; i++)
        {
            for (int s = 0; s < 8; s++)
            {
                jetServer.Step(jetCtrl, Dt);
                jetClient.Step(jetCtrl, Dt);
            }
            snap.Capture(jetClient);
            for (int r = 0; r < 16; r++)
            {
                jetClient.Step(LocalReconciliationPolicy.StripCombatSideEffects(in jetCtrl), Dt);
            }
            snap.Restore(jetClient);
            jetClient.State.Position = jetServer.State.Position;
            jetClient.State.VelocityEnu = jetServer.State.VelocityEnu;
            jetClient.State.Orientation = jetServer.State.Orientation;
            jetClient.State.AngularVelocityBody = jetServer.State.AngularVelocityBody;
        }

        double jetWearDriftPct = DeterministicMath.Abs(jetClient.EngineThermalWearAt(0) - jetServer.EngineThermalWearAt(0)) * 100.0;
        double jetEgtDriftC = DeterministicMath.Abs((jetClient.EngineExhaustGasTempAt(0) ?? 0.0) - (jetServer.EngineExhaustGasTempAt(0) ?? 0.0));
        Assert.True(jetWearDriftPct < 0.5, $"Jet wear drift {jetWearDriftPct:F4}% >= 0.5%");
        Assert.True(jetEgtDriftC < 1.0, $"Jet EGT drift {jetEgtDriftC:F2} C >= 1.0 C");
    }

    [Fact]
    public void AirframeAndPropulsionSnapshot_CaptureReplayRestore_AllocatesZeroBytes()
    {
        AircraftSimulator sim = CreateDamagedSpitfire();
        var snapshot = new AirframeAndPropulsionSnapshot();
        var replayControls = new Controls(Throttle: 0.80, GearDown: 0.0, Radiator: 0.40, Mixture: 0.90);

        long allocated = AllocationProbe.MinAllocatedBytes(() =>
        {
            snapshot.Capture(sim);
            for (int s = 0; s < 8; s++)
            {
                sim.Step(replayControls, Dt);
            }
            snapshot.Restore(sim);
        });

        Assert.Equal(0L, allocated);
    }

    [Fact]
    public void ReconciliationReplay_PreservesTurbulenceStreamActuatorsAndClearsAlphaDotAcrossReframePose()
    {
        AircraftDefinition p47 = Load("p47d-25");
        const ulong gustSeed = 0x51A7_BEEF_1234UL;
        var server = new AircraftSimulator(p47, AircraftState.CreateAirborne(p47, 1500.0, 130.0), randomSeed: gustSeed)
        {
            TurbulenceIntensity = 0.25,
            AllowIrreversibleStructuralFailure = false,
        };
        var client = new AircraftSimulator(p47, AircraftState.CreateAirborne(p47, 1500.0, 130.0), randomSeed: gustSeed)
        {
            TurbulenceIntensity = 0.25,
            AllowIrreversibleStructuralFailure = false,
        };

        var snap = new AirframeAndPropulsionSnapshot();
        var controls = new Controls(Throttle: 0.75, Flaps: 0.5, GearDown: 0.0, Mixture: 0.9);
        Controls replayControls = LocalReconciliationPolicy.StripCombatSideEffects(in controls);

        for (int i = 0; i < 20; i++)
        {
            for (int s = 0; s < 8; s++)
            {
                server.Step(controls, Dt);
                client.Step(controls, Dt);
            }

            // Capture cumulative non-kinematic state (including DrydenTurbulence, SimTime, Flaps/Gear,
            // LastThrust), replay 16 substeps from the same state, then restore and reset pose cleanly.
            Vec3 savedPos = client.State.Position;
            Vec3 savedVel = client.State.VelocityEnu;
            Quat savedOri = client.State.Orientation;
            Vec3 savedOmega = client.State.AngularVelocityBody;

            snap.Capture(client);
            for (int r = 0; r < 16; r++)
            {
                client.Step(replayControls, Dt);
            }
            snap.Restore(client);

            client.ReframePose(savedPos, savedVel, savedOri);
            client.State.AngularVelocityBody = savedOmega;
            client.ResetAlphaDotState();
            server.ResetAlphaDotState();
        }

        // Flap/gear actuators and gust RNG stream were not double-stepped across 20 replays.
        Assert.Equal(server.FlapPosition, client.FlapPosition, 12);
        Assert.Equal(server.GearPosition, client.GearPosition, 12);
        Assert.True((client.State.Position - server.State.Position).Length < 1e-9);
        Assert.True(LocalReconciliationPolicy.ComputeAngleRad(client.State.Orientation, server.State.Orientation) < 1e-9);

        // Verify ResetAlphaDotState prevents spurious CmAlphaDot pitch impulse across GlobeFlight ReframePose jumps.
        var withReset = new AircraftSimulator(p47, AircraftState.CreateAirborne(p47, 1500.0, 140.0));
        var withoutReset = new AircraftSimulator(p47, AircraftState.CreateAirborne(p47, 1500.0, 140.0));
        var steady = new Controls(Throttle: 0.75, GearDown: 0.0, Mixture: 0.9);
        for (int s = 0; s < 16; s++)
        {
            withReset.Step(steady, Dt);
            withoutReset.Step(steady, Dt);
        }

        // Pitch the aircraft body axis (+Y right) by 0.12 rad via ReframePose (as GlobeFlight.Step does).
        Quat jumpedOri = (withReset.State.Orientation * Quat.FromAxisAngle(Vec3.UnitY, 0.12)).Normalized();
        Vec3 jumpedPos = withReset.State.Position;
        Vec3 jumpedVel = withReset.State.VelocityEnu;
        withReset.ReframePose(jumpedPos, jumpedVel, jumpedOri);
        withReset.State.AngularVelocityBody = Vec3.Zero;
        withReset.ResetAlphaDotState();
        withoutReset.ReframePose(jumpedPos, jumpedVel, jumpedOri);
        withoutReset.State.AngularVelocityBody = Vec3.Zero;

        withReset.Step(steady, Dt);
        withoutReset.Step(steady, Dt);

        // Without ResetAlphaDotState, ReframePose masks the non-physical alpha jump so rawAlphaDot = dAlpha / dt
        // injects a spurious CmAlphaDot pitch-rate kick on the very first replayed substep.
        double pitchRateDelta = DeterministicMath.Abs(withoutReset.State.AngularVelocityBody.Y - withReset.State.AngularVelocityBody.Y);
        Assert.True(pitchRateDelta > 0.002,
            $"Expected ReframePose without ResetAlphaDotState to inject spurious CmAlphaDot impulse, got diff={pitchRateDelta:F6}.");
    }
}
