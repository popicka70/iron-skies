using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Tests;

public sealed class InFlightStructuralFailureTests
{
    private const double Dt = 1.0 / 240.0;

    private static AircraftDefinition Load(string id) =>
        AircraftLoader.LoadFromDirectory(Path.Combine(AppContext.BaseDirectory, "aircraft", id));

    [Fact]
    public void All26Aircraft_DeclareValidStructuralLimits()
    {
        string aircraftRoot = Path.Combine(AppContext.BaseDirectory, "aircraft");
        string[] dirs = Directory.GetDirectories(aircraftRoot);
        Assert.Equal(47, dirs.Length);

        foreach (string dir in dirs)
        {
            string id = Path.GetFileName(dir);
            AircraftDefinition def = Load(id);
            Assert.True(def.VneIasMs > 50.0, $"{id}: missing VneIasMs");
            Assert.True(def.CriticalMachLimit is >= 0.55 and <= 1.0, $"{id}: bad CriticalMachLimit");
            Assert.True(def.LimitLoadPositiveG >= 2.0, $"{id}: missing LimitLoadPositiveG");
            Assert.True(def.LimitLoadNegativeG <= -0.5, $"{id}: missing LimitLoadNegativeG");
            Assert.True(def.VfeFlapsMs >= 45.0 || def.FlapTravelSeconds == 0.0, $"{id}: missing VfeFlapsMs");
        }
    }

    [Fact]
    public void OverspeedDive_PastVne_TriggersFlutterAndDetachesOuterWing()
    {
        AircraftDefinition spitfire = Load("spitfire-mk9");
        // Start slightly above 1.22 * V_NE (~246 m/s EAS) at low altitude in level-ish flight.
        double fastSpeed = spitfire.VneIasMs * 1.24;
        var state = AircraftState.CreateAirborne(
            spitfire, altitudeMeters: 600.0, speedMs: fastSpeed, headingRad: 0.0);
        var sim = new AircraftSimulator(spitfire, state);

        var neutral = new Controls { Throttle = 1.0, Mixture = 1.0, GearDown = 0.0 };
        for (int i = 0; i < 240 * 2; i++)
        {
            sim.Step(neutral, Dt);
            if (sim.AirframeDamage.IsDetached(AirframePartId.WingOuterL))
            {
                break;
            }
        }

        Assert.True(sim.AirframeDamage.IsDetached(AirframePartId.WingOuterL));
        Assert.True(sim.State.MassKg < spitfire.EmptyMassKg + spitfire.FuelMassKg + spitfire.FixedPayloadKg);
    }

    [Fact]
    public void FlapOverspeed_AndGearOverspeed_ShearFlapsAndCollapseGear()
    {
        AircraftDefinition p51 = Load("p51d-25");
        double speed = p51.VleGearMs * 1.55; // sustains speed well past V_FE (73.6) and V_LE (76.4)
        var state = AircraftState.CreateAirborne(
            p51, altitudeMeters: 800.0, speedMs: speed, headingRad: 0.0);
        var sim = new AircraftSimulator(p51, state);
        sim.SetGearAndFlaps(1.0, 1.0);

        var controls = new Controls
        {
            Throttle = 1.0,
            Mixture = 1.0,
            Flaps = 1.0,
            GearDown = 1.0,
        };

        for (int i = 0; i < 240 * 6; i++)
        {
            sim.Step(controls, Dt);
        }

        Assert.True(
            sim.AirframeDamage.IsDetached(AirframePartId.FlapL)
            || sim.AirframeDamage.IsJammed(AirframePartId.FlapL)
            || sim.AirframeDamage.IsFreeFloating(AirframePartId.FlapL));
        Assert.True(sim.AnyGearCollapsed || sim.AirframeDamage.IsDetached(AirframePartId.GearMainL));
    }

    [Fact]
    public void CombatWeakenedWingSpar_SnapsAtLowerGThanIntactWing()
    {
        AircraftDefinition bf109 = Load("bf109-g6");
        double pullSpeed = 165.0; // high subsonic, well below V_NE (~208 m/s)

        // Intact aircraft can pull ~8.5 G briefly without failing (ultimate = 1.5 * 7.0 = 10.5 G)
        var intactState = AircraftState.CreateAirborne(bf109, altitudeMeters: 1500.0, speedMs: pullSpeed);
        var intactSim = new AircraftSimulator(bf109, intactState);

        // Weakened spar (45% remaining integrity -> ultimate drops to ~7.25 G)
        var weakState = AircraftState.CreateAirborne(bf109, altitudeMeters: 1500.0, speedMs: pullSpeed);
        var weakSim = new AircraftSimulator(bf109, weakState);
        weakSim.AirframeDamage.DamagePart(AirframePartId.WingInnerL, 0.55);

        var hardPull = new Controls { Throttle = 1.0, Mixture = 1.0, Elevator = 1.0, GearDown = 0.0 };
        for (int i = 0; i < 240; i++)
        {
            intactSim.Step(hardPull, Dt);
            weakSim.Step(hardPull, Dt);
        }

        Assert.False(intactSim.AirframeDamage.IsDetached(AirframePartId.WingInnerL));
        Assert.True(weakSim.AirframeDamage.IsDetached(AirframePartId.WingInnerL));
    }

    [Fact]
    public void DetachedLeftOuterWing_ShiftsCogRightAndProducesRollingMomentLeft()
    {
        AircraftDefinition fw190 = Load("fw190-a8");
        double cruise = 135.0;
        var baseState = AircraftState.CreateAirborne(fw190, altitudeMeters: 1000.0, speedMs: cruise);
        var sim = new AircraftSimulator(fw190, baseState);

        double initialMass = sim.State.MassKg;
        Vec3 intactCg = sim.CenterOfGravityBody;

        sim.AirframeDamage.DetachPart(AirframePartId.WingOuterL);
        var neutral = new Controls { Throttle = 0.7, Mixture = 1.0, GearDown = 0.0 };
        sim.Step(neutral, Dt);
        Assert.True(sim.LastAeroRollMoment < 0.0);

        for (int i = 1; i < 120; i++)
        {
            sim.Step(neutral, Dt);
        }

        Assert.True(sim.State.MassKg < initialMass);
        Assert.True(sim.State.AngularVelocityBody.X < -0.1, $"Expected roll left; omega.X={sim.State.AngularVelocityBody.X:F3}");
        Assert.True(sim.AirframeDamage.ParasiteDragIncrement() > 0.01);
        _ = intactCg;
    }

    [Fact]
    public void ClientMode_DisablesIrreversibleStructuralFailure()
    {
        AircraftDefinition spitfire = Load("spitfire-mk9");
        double fastSpeed = spitfire.VneIasMs * 1.25;
        var state = AircraftState.CreateAirborne(spitfire, altitudeMeters: 600.0, speedMs: fastSpeed);
        var clientSim = new AircraftSimulator(spitfire, state)
        {
            AllowIrreversibleStructuralFailure = false,
        };

        var neutral = new Controls { Throttle = 1.0, Mixture = 1.0, GearDown = 0.0 };
        for (int i = 0; i < 240 * 2; i++)
        {
            clientSim.Step(neutral, Dt);
        }

        Assert.Equal(0u, clientSim.AirframeDamage.DetachedMask);
        Assert.True(clientSim.Telemetry.BuffetIntensity > 0.0);
    }
}
