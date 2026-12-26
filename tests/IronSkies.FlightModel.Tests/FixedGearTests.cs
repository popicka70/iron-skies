using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Spec 0027 Phase 1, Step 4: Per-leg <c>retractable</c> gear data (default <c>true</c>),
/// pinned gear position when no leg is retractable, Ju 52 fixed undercarriage, mixed
/// retractable/fixed configurations, absent-key bit-identity, and 0 B Step allocation.
/// </summary>
public sealed class FixedGearTests
{
    private const double Dt = 1.0 / 240.0;

    private static AircraftDefinition Load(string id) =>
        AircraftLoader.LoadFromDirectory(Path.Combine(AppContext.BaseDirectory, "aircraft", id));

    private static string MinimalJson(string extra) =>
        "{ \"id\": \"fixed-gear-test\", \"displayName\": \"Fixed Gear Test\", " +
        "\"wingAreaM2\": 22.5, \"wingSpanM\": 11.2, \"meanChordM\": 2.0, " +
        "\"emptyMassKg\": 3000, \"fuelMassKg\": 400, " +
        "\"ixxKgM2\": 1200, \"iyyKgM2\": 2200, \"izzKgM2\": 3200, " +
        "\"alphaStallDeg\": 16, \"stallBlendDeg\": 3, " +
        "\"maxStaticThrustN\": 8000, \"propellerEfficiency\": 0.85, " +
        "\"fuelBurnKgPerSecondAtFullThrottle\": 0.05, " +
        "\"idleRpm\": 600, \"maxRpm\": 2800, \"rpmLagSeconds\": 1, " +
        "\"maxManifoldPressureInHg\": 36, \"boostLimitSeconds\": 300, " +
        "\"coolantMaxC\": 135, \"oilMaxC\": 95" +
        (string.IsNullOrWhiteSpace(extra) ? "" : ", " + extra) + " }";

    [Fact]
    public void Ju52_Definition_HasAllFixedLegsAndNoRetractableGear()
    {
        AircraftDefinition ju52 = Load("ju52-3m");
        Assert.Equal(3, ju52.GearLegs.Length);
        Assert.All(ju52.GearLegs, leg => Assert.False(leg.Retractable));
        Assert.False(ju52.HasRetractableGear);
        Assert.Equal(0.0, ju52.GearTravelSeconds, 9);
    }

    [Fact]
    public void Ju87d_Definition_HasAllFixedLegsAndNoRetractableGear()
    {
        AircraftDefinition ju87d = Load("ju87d");
        Assert.Equal(3, ju87d.GearLegs.Length);
        Assert.All(ju87d.GearLegs, leg => Assert.False(leg.Retractable));
        Assert.False(ju87d.HasRetractableGear);
        Assert.Equal(0.0, ju87d.GearTravelSeconds, 9);
        Assert.Equal(0.0, ju87d.CdGear, 9);
    }

    [Fact]
    public void Po2_Definition_HasAllFixedLegsAndNoRetractableGear()
    {
        AircraftDefinition po2 = Load("po2");
        Assert.Equal(3, po2.GearLegs.Length);
        Assert.All(po2.GearLegs, leg => Assert.False(leg.Retractable));
        Assert.False(po2.HasRetractableGear);
        Assert.Equal(0.0, po2.GearTravelSeconds, 9);
        Assert.Equal(0.0, po2.CdGear, 9);
    }

    [Fact]
    public void Ju52_HoldingGearUpFor60Seconds_KeepsCoGHeightWithinOneMillimetre()
    {
        AircraftDefinition ju52 = Load("ju52-3m");
        var sim = new AircraftSimulator(
            ju52, AircraftState.CreateOnGround(ju52, 0.0), FlatGround.Instance);

        // Settle cleanly onto all three legs with brakes held.
        for (int i = 0; i < 4 * 240; i++)
        {
            sim.Step(new Controls(Throttle: 0.0, GearDown: 1.0, Brake: 1.0), Dt);
        }

        double settledCogZ = sim.State.Position.Z;
        Assert.True(settledCogZ > 2.0, $"Expected Ju 52 settled CoG above 2 m, got {settledCogZ:F3} m");
        Assert.True(sim.Telemetry.OnGround);

        // Hold "gear up" for 60 s (previously dropped CoG from 2.44 m to 0.00 m as gear crossed 0.95).
        double maxDriftM = 0.0;
        for (int i = 0; i < 60 * 240; i++)
        {
            sim.Step(new Controls(Throttle: 0.0, GearDown: 0.0, Brake: 1.0), Dt);
            double drift = DeterministicMath.Abs(sim.State.Position.Z - settledCogZ);
            if (drift > maxDriftM)
            {
                maxDriftM = drift;
            }
        }

        Assert.Equal(1.0, sim.GearPosition, 12);
        Assert.True(sim.Telemetry.OnGround);
        Assert.True(maxDriftM <= 0.001,
            $"Ju 52 CoG drifted {maxDriftM * 1000.0:F3} mm (> 1 mm) while holding gear up for 60 s");
        Assert.True(sim.LastGearNormalLoadAt(0) > 0.0);
        Assert.True(sim.LastGearNormalLoadAt(1) > 0.0);
        Assert.True(sim.LastGearNormalLoadAt(2) > 0.0);
    }

    [Fact]
    public void AllFixedGear_PinsGearPositionAtOne_KeepingDragAndCmGearConstant()
    {
        AircraftDefinition d = AircraftLoader.Parse(MinimalJson(
            "\"cdGear\": 0.025, \"cmGear\": -0.04, " +
            "\"gear\": [" +
            "{ \"contact\": [0.8, -0.85, 1.50], \"spring\": 70000, \"damping\": 22000, \"maxCompression\": 0.40, \"retractable\": false }," +
            "{ \"contact\": [0.8, 0.85, 1.50], \"spring\": 70000, \"damping\": 22000, \"maxCompression\": 0.40, \"retractable\": false }," +
            "{ \"contact\": [-4.9, 0.0, 0.41], \"spring\": 50000, \"damping\": 12000, \"maxCompression\": 0.45, \"braked\": false, \"steerable\": true, \"retractable\": false }" +
            "]"));

        Assert.False(d.HasRetractableGear);

        var simGearUp = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 1000.0, 80.0));
        var simGearDown = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 1000.0, 80.0));

        // Even explicit SetGearAndFlaps(0.0, ...) must leave fixed gear pinned at 1.0.
        simGearUp.SetGearAndFlaps(0.0, 0.0);
        Assert.Equal(1.0, simGearUp.GearPosition, 12);

        for (int i = 0; i < 15 * 240; i++)
        {
            simGearUp.Step(new Controls(Throttle: 0.6, GearDown: 0.0), Dt);
            simGearDown.Step(new Controls(Throttle: 0.6, GearDown: 1.0), Dt);
        }

        Assert.Equal(1.0, simGearUp.GearPosition, 12);
        Assert.Equal(1.0, simGearDown.GearPosition, 12);
        Assert.Equal(simGearDown.State.StateHash(), simGearUp.State.StateHash());
    }

    [Fact]
    public void MixedGear_FixedTailwheelStillCarriesLoadWhenRetractableMainsAreUp()
    {
        AircraftDefinition d = AircraftLoader.Parse(MinimalJson(
            "\"gearTravelSeconds\": 2.0, " +
            "\"gear\": [" +
            "{ \"contact\": [0.8, -0.85, 1.50], \"spring\": 70000, \"damping\": 22000, \"maxCompression\": 0.40, \"retractable\": true }," +
            "{ \"contact\": [0.8, 0.85, 1.50], \"spring\": 70000, \"damping\": 22000, \"maxCompression\": 0.40, \"retractable\": true }," +
            "{ \"contact\": [-4.9, 0.0, 0.41], \"spring\": 50000, \"damping\": 12000, \"maxCompression\": 0.45, \"braked\": false, \"steerable\": true, \"retractable\": false }" +
            "]"));

        Assert.True(d.HasRetractableGear);

        // Start airborne, retract gear fully to 0.0.
        var airSim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 500.0, 90.0));
        for (int i = 0; i < 3 * 240; i++)
        {
            airSim.Step(new Controls(Throttle: 0.6, GearDown: 0.0), Dt);
        }
        Assert.Equal(0.0, airSim.GearPosition, 9);

        // Place level just above ground with gear retracted (GearPosition == 0.0) so tailwheel
        // contact point (-4.9, 0, +0.41) dips 0.10 m into flat ground (z = 0.31 m).
        var groundState = new AircraftState
        {
            Position = new Vec3(0.0, 0.0, 0.31),
            VelocityEnu = new Vec3(0.0, 10.0, 0.0),
            Orientation = Quat.FromHeading(0.0),
            AngularVelocityBody = Vec3.Zero,
            MassKg = d.MassKg,
            FuelKg = d.FuelMassKg,
        };
        var sim = new AircraftSimulator(d, groundState, FlatGround.Instance);
        sim.SetGearAndFlaps(0.0, 0.0);

        sim.Step(new Controls(Throttle: 0.0, GearDown: 0.0), Dt);

        Assert.Equal(0.0, sim.GearPosition, 12);
        Assert.True(sim.Telemetry.OnGround, "Fixed tailwheel must still carry load at GearPosition = 0.");
        Assert.Equal(0.0, sim.LastGearNormalLoadAt(0));
        Assert.Equal(0.0, sim.LastGearNormalLoadAt(1));
        Assert.True(sim.LastGearNormalLoadAt(2) > 0.0,
            $"Expected fixed tailwheel normal load > 0, got {sim.LastGearNormalLoadAt(2):F1} N");
    }

    [Fact]
    public void AbsentRetractableKey_DefaultsToTrue_AndRemainsBitIdentical()
    {
        AircraftDefinition absent = AircraftLoader.Parse(MinimalJson(
            "\"gear\": [" +
            "{ \"contact\": [0.8, -0.85, 1.50], \"spring\": 70000, \"damping\": 22000, \"maxCompression\": 0.40 }," +
            "{ \"contact\": [0.8, 0.85, 1.50], \"spring\": 70000, \"damping\": 22000, \"maxCompression\": 0.40 }," +
            "{ \"contact\": [-4.9, 0.0, 0.41], \"spring\": 50000, \"damping\": 12000, \"maxCompression\": 0.45, \"rollingFriction\": 0.05, \"lateralFriction\": 0.50, \"braked\": false, \"steerable\": true }" +
            "]"));

        AircraftDefinition explicitTrue = AircraftLoader.Parse(MinimalJson(
            "\"gear\": [" +
            "{ \"contact\": [0.8, -0.85, 1.50], \"spring\": 70000, \"damping\": 22000, \"maxCompression\": 0.40, \"retractable\": true }," +
            "{ \"contact\": [0.8, 0.85, 1.50], \"spring\": 70000, \"damping\": 22000, \"maxCompression\": 0.40, \"retractable\": true }," +
            "{ \"contact\": [-4.9, 0.0, 0.41], \"spring\": 50000, \"damping\": 12000, \"maxCompression\": 0.45, \"rollingFriction\": 0.05, \"lateralFriction\": 0.50, \"braked\": false, \"steerable\": true, \"retractable\": true }" +
            "]"));

        Assert.All(absent.GearLegs, leg => Assert.True(leg.Retractable));
        Assert.True(absent.HasRetractableGear);
        Assert.Equal(12.0, absent.GearTravelSeconds, 12);

        static ulong RunGround(AircraftDefinition d)
        {
            var sim = new AircraftSimulator(d, AircraftState.CreateOnGround(d, 0.0, speedMs: 20.0), FlatGround.Instance);
            for (int i = 0; i < 480; i++)
            {
                sim.Step(new Controls(Throttle: 0.3, GearDown: 1.0, Brake: 0.2), Dt);
            }
            return sim.State.StateHash();
        }

        static ulong RunAirRetract(AircraftDefinition d)
        {
            var sim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 1000.0, 100.0), FlatGround.Instance);
            for (int i = 0; i < 15 * 240; i++)
            {
                sim.Step(new Controls(Throttle: 0.6, GearDown: 0.0), Dt);
            }
            return sim.State.StateHash();
        }

        Assert.Equal(RunGround(explicitTrue), RunGround(absent));
        Assert.Equal(RunAirRetract(explicitTrue), RunAirRetract(absent));
    }

    [Fact]
    public void FixedGear_Step_AllocatesZeroBytes()
    {
        AircraftDefinition ju52 = Load("ju52-3m");
        var controls = new Controls(Throttle: 0.0, GearDown: 0.0, Brake: 1.0);
        var sim = new AircraftSimulator(
            ju52, AircraftState.CreateOnGround(ju52, 0.0), FlatGround.Instance);

        for (int i = 0; i < 1_000; i++)
        {
            sim.Step(controls, Dt);
        }

        long allocated = AllocationProbe.MinAllocatedBytes(
            beforeAttempt: () => sim = new AircraftSimulator(
                ju52, AircraftState.CreateOnGround(ju52, 0.0), FlatGround.Instance),
            body: () =>
            {
                for (int i = 0; i < 2_000; i++)
                {
                    sim.Step(controls, Dt);
                }
            });

        Assert.Equal(0L, allocated);
    }
}
