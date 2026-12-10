using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Spec 0027 Phase 1, Step 3 (ADR-0017 G7): Confirms the legacy multiplayer health
/// overwrite bug on structure crash and verifies <see cref="ServerHealthLedger"/>
/// preserves in-step crash/canopy losses, triggers the 5 s respawn path, stays
/// bit-identical when in-step loss is zero, and allocates 0 B on the hot path.
/// </summary>
public sealed class ServerHealthLedgerTests
{
    private const double SimDt = 1.0 / 240.0;
    private const double ServerTickDt = 1.0 / 30.0;
    private const int SimStepsPerTick = 8;

    private static ObstacleIndex WallAhead() =>
        new(new[] { new ObstacleBox(0.0, 120.0, 0.0, 40.0, 10.0, 0.0, 80.0) }, 32.0);

    private static AircraftSimulator CreateAirborneFacingWall(AircraftDefinition d, IObstacleField obstacles)
    {
        AircraftState state = AircraftState.CreateAirborne(
            d, altitudeMeters: 30.0, speedMs: 120.0, headingRad: 0.0, eastMeters: 0.0, northMeters: 0.0);
        var sim = new AircraftSimulator(d, state, FlatGround.Instance, obstacles: obstacles);
        sim.SetGearAndFlaps(0.0, 0.0);
        return sim;
    }

    [Fact]
    public void LegacyComposition_OverwritesStructureCrashHealth_ConfirmingG7()
    {
        // Reproduces the pre-fix NetworkServer.ServerTick composition directly:
        // attacker damage = 0, burn = 0 -> Sim.Health is overwritten back to StructuralHealth
        // after MarkCrashed sets Health = 0 inside Step, so Destroyed becomes false.
        AircraftDefinition d = AircraftDefinition.TrainingAircraft;
        AircraftSimulator sim = CreateAirborneFacingWall(d, WallAhead());
        var controls = new Controls(Throttle: 0.7, GearDown: 0.0);

        double burnDamage = 0.0;
        bool crashedDuringLoop = false;
        for (int tick = 0; tick < 60 && !crashedDuringLoop; tick++)
        {
            for (int s = 0; s < SimStepsPerTick; s++)
            {
                sim.Step(controls, SimDt);
            }

            if (sim.Crashed)
            {
                crashedDuringLoop = true;
                Assert.Equal(0.0, sim.Health);
                Assert.True(sim.Destroyed);
            }

            // Legacy NetworkServer composition (attackerDamage = 0):
            burnDamage += sim.Damage.StructuralBurnPerSecond * ServerTickDt;
            sim.Health = DeterministicMath.Clamp(
                d.StructuralHealth - 0.0 - burnDamage, 0.0, d.StructuralHealth);
        }

        Assert.True(crashedDuringLoop, "Aircraft should have hit the obstacle box within 2 s.");
        Assert.True(sim.Crashed);
        // G7 confirmed: legacy formula restored nearly full health (~999.997 / 1000, losing
        // only one tick of post-crash fire burn) and cleared Destroyed.
        Assert.True(sim.Health > d.StructuralHealth * 0.99,
            $"Expected legacy composition to overwrite health back near {d.StructuralHealth}, got {sim.Health}");
        Assert.False(sim.Destroyed);
    }

    [Fact]
    public void ServerHealthLedger_StructureCrash_RemainsDestroyedAndRespawnsAfterFiveSeconds()
    {
        AircraftDefinition d = AircraftDefinition.TrainingAircraft;
        ObstacleIndex obstacles = WallAhead();
        AircraftSimulator sim = CreateAirborneFacingWall(d, obstacles);
        var ledger = new ServerHealthLedger();
        var controls = new Controls(Throttle: 0.7, GearDown: 0.0);

        double deadSeconds = 0.0;
        bool crashed = false;
        bool respawned = false;

        // Run up to 10 s of 30 Hz server ticks (300 ticks).
        for (int tick = 0; tick < 300; tick++)
        {
            for (int s = 0; s < SimStepsPerTick; s++)
            {
                double healthBeforeStep = sim.Health;
                sim.Step(controls, SimDt);
                ledger.RecordStepLoss(healthBeforeStep, sim.Health);
            }

            sim.Health = ledger.ComposeHealth(
                d.StructuralHealth,
                attackerDamage: 0.0,
                sim.Damage.StructuralBurnPerSecond,
                ServerTickDt);

            if (sim.Crashed)
            {
                crashed = true;
                Assert.Equal(0.0, sim.Health);
                Assert.True(sim.Destroyed);
            }

            if (sim.Destroyed)
            {
                deadSeconds += ServerTickDt;
                if (deadSeconds > 5.0)
                {
                    // Simulate NetworkServer.Respawn resetting the simulator and ledger.
                    sim = new AircraftSimulator(
                        d,
                        AircraftState.CreateAirborne(d, 1500.0, 120.0),
                        FlatGround.Instance,
                        obstacles: obstacles);
                    ledger.Reset();
                    deadSeconds = 0.0;
                    respawned = true;
                    break;
                }
            }
        }

        Assert.True(crashed, "Aircraft must crash into the obstacle box.");
        Assert.True(respawned, "Server-side structure crash must destroy aircraft and respawn after 5 s.");
        Assert.Equal(0.0, ledger.InStepLoss);
        Assert.Equal(0.0, ledger.BurnDamage);
        Assert.Equal(d.StructuralHealth, sim.Health);
        Assert.False(sim.Destroyed);
        Assert.False(sim.Crashed);
    }

    [Fact]
    public void ServerHealthLedger_ComposesAttackerBurnAndInStepLoss_WithoutDoubleCounting()
    {
        var ledger = new ServerHealthLedger();
        const double maxHealth = 1000.0;

        // Tick 1: attacker deals 200, in-step canopy skim removes 50, burn rate 12 HP/s over 1 s.
        double health = maxHealth;
        double afterSkim = health - 50.0;
        ledger.RecordStepLoss(health, afterSkim);
        health = ledger.ComposeHealth(maxHealth, attackerDamage: 200.0, structuralBurnPerSecond: 12.0, dt: 1.0);
        Assert.Equal(738.0, health, 9);
        Assert.Equal(50.0, ledger.InStepLoss, 9);
        Assert.Equal(12.0, ledger.BurnDamage, 9);

        // Tick 2: attacker total rises to 350, another 75 HP canopy skim, 1 s more burn (12 HP/s).
        double healthBeforeStep2 = health;
        double healthAfterStep2 = healthBeforeStep2 - 75.0;
        ledger.RecordStepLoss(healthBeforeStep2, healthAfterStep2);
        health = ledger.ComposeHealth(maxHealth, attackerDamage: 350.0, structuralBurnPerSecond: 12.0, dt: 1.0);
        Assert.Equal(501.0, health, 9);
        Assert.Equal(125.0, ledger.InStepLoss, 9);
        Assert.Equal(24.0, ledger.BurnDamage, 9);

        // Tick 3: fatal in-step crash drops remaining 501 -> 0.
        ledger.RecordStepLoss(health, 0.0);
        health = ledger.ComposeHealth(maxHealth, attackerDamage: 350.0, structuralBurnPerSecond: 12.0, dt: 1.0);
        Assert.Equal(0.0, health, 9);

        // Health increase (e.g. external clamp) never reduces InStepLoss.
        double lossBefore = ledger.InStepLoss;
        ledger.RecordStepLoss(100.0, 200.0);
        Assert.Equal(lossBefore, ledger.InStepLoss, 12);

        // Reset restores clean zero state.
        ledger.Reset();
        Assert.Equal(0.0, ledger.InStepLoss);
        Assert.Equal(0.0, ledger.BurnDamage);
        Assert.Equal(maxHealth, ledger.ComposeHealth(maxHealth, 0.0, 0.0, ServerTickDt));
    }

    [Fact]
    public void ServerHealthLedger_ZeroInStepLoss_IsBitIdenticalToLegacyFormula()
    {
        var ledger = new ServerHealthLedger();
        double legacyBurn = 0.0;
        const double structuralHealth = 1200.0;
        double[] attackerDamages = { 0.0, 37.5, 112.25, 480.125, 950.0, 1250.0 };
        double[] burnRates = { 0.0, 3.5, 12.0, 18.75, 12.0, 24.0 };

        for (int i = 0; i < attackerDamages.Length; i++)
        {
            // No in-step loss recorded (healthBefore == healthAfter).
            ledger.RecordStepLoss(800.0, 800.0);

            double actual = ledger.ComposeHealth(
                structuralHealth, attackerDamages[i], burnRates[i], ServerTickDt);

            legacyBurn += burnRates[i] * ServerTickDt;
            double legacy = DeterministicMath.Clamp(
                structuralHealth - attackerDamages[i] - legacyBurn, 0.0, structuralHealth);

            Assert.Equal(
                BitConverter.DoubleToInt64Bits(legacy),
                BitConverter.DoubleToInt64Bits(actual));
        }
    }

    [Fact]
    public void ServerHealthLedger_HotPath_AllocatesZeroBytes()
    {
        var ledger = new ServerHealthLedger();

        // Warm up JIT.
        for (int i = 0; i < 1_000; i++)
        {
            ledger.RecordStepLoss(1000.0, 999.5);
            _ = ledger.ComposeHealth(1000.0, 10.0, 12.0, ServerTickDt);
            ledger.Reset();
        }

        long allocated = AllocationProbe.MinAllocatedBytes(
            beforeAttempt: () => ledger.Reset(),
            body: () =>
            {
                for (int i = 0; i < 10_000; i++)
                {
                    ledger.RecordStepLoss(1000.0, 1000.0);
                    _ = ledger.ComposeHealth(1000.0, 25.0, 4.0, ServerTickDt);
                }
            });

        Assert.Equal(0L, allocated);
    }
}
