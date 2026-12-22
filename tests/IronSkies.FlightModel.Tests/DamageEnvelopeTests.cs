using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Tests;

public sealed class DamageEnvelopeTests
{
    private const double Dt = 1.0 / 240.0;

    private static AircraftDefinition Load(string id) =>
        AircraftLoader.LoadFromDirectory(Path.Combine(AppContext.BaseDirectory, "aircraft", id));

    [Fact]
    public void JammedAndFreeFloatingSurfaces_ProduceExpectedMomentsAndIgnoreInput()
    {
        AircraftDefinition spitfire = Load("spitfire-mk9");
        var jammed = new AircraftSimulator(spitfire, AircraftState.CreateAirborne(spitfire, 1500.0, 130.0));
        jammed.AirframeDamage.JamPart(AirframePartId.AileronL, 0.8);
        jammed.Step(new Controls(Aileron: 0.0, Throttle: 0.7, GearDown: 0.0), Dt);
        Assert.True(jammed.LastAileronDeflection > 0.35);
        Assert.True(jammed.LastAeroRollMoment > 0.0);

        var freeRudder = new AircraftSimulator(spitfire, AircraftState.CreateAirborne(spitfire, 1500.0, 130.0));
        freeRudder.AirframeDamage.SetFreeFloating(AirframePartId.Rudder);
        freeRudder.Step(new Controls(Rudder: 1.0, Throttle: 0.7, GearDown: 0.0), Dt);
        Assert.True(DeterministicMath.Abs(freeRudder.LastRudderDeflection) < 0.12);
    }

    [Fact]
    public void DamagedWing_StallsEarlier_AddsDrag_AndDropsDamagedWing()
    {
        AircraftDefinition bf109 = Load("bf109-g6");
        double highAlphaSpeed = 65.0;
        var intactState = AircraftState.CreateAirborne(bf109, 1500.0, highAlphaSpeed);
        var damagedState = AircraftState.CreateAirborne(bf109, 1500.0, highAlphaSpeed);
        var intact = new AircraftSimulator(bf109, intactState);
        var damaged = new AircraftSimulator(bf109, damagedState);
        damaged.AirframeDamage.DamagePart(AirframePartId.WingInnerL, 0.50);
        damaged.AirframeDamage.DamagePart(AirframePartId.WingOuterL, 0.50);

        var pull = new Controls(Elevator: 0.85, Throttle: 0.5, GearDown: 0.0);
        for (int i = 0; i < 60; i++)
        {
            intact.Step(pull, Dt);
            damaged.Step(pull, Dt);
        }

        Assert.True(damaged.LastAeroRollMoment < -50.0, $"Expected roll drop toward damaged left wing, got {damaged.LastAeroRollMoment:F1}");
        Assert.True(damaged.Telemetry.SpeedMs < intact.Telemetry.SpeedMs, "Expected higher drag from damaged wing.");
        Assert.True(damaged.Telemetry.BuffetIntensity > 0.0, "Expected shudder buffet from surface damage.");
    }

    [Fact]
    public void DetachedPropeller_ZerosThrustAndWindmillDrag()
    {
        AircraftDefinition spitfire = Load("spitfire-mk9");
        var intact = new AircraftSimulator(spitfire, AircraftState.CreateAirborne(spitfire, 1500.0, 120.0));
        var noProp = new AircraftSimulator(spitfire, AircraftState.CreateAirborne(spitfire, 1500.0, 120.0));
        noProp.AirframeDamage.DetachPart(AirframePartId.Propeller0);

        var full = new Controls(Throttle: 1.0, Mixture: 1.0, GearDown: 0.0);
        intact.Step(full, Dt);
        noProp.Step(full, Dt);

        Assert.True(intact.Telemetry.ThrustN > 1000.0);
        Assert.Equal(0.0, noProp.Telemetry.ThrustN);
        Assert.Equal(0.0, noProp.LastEngineRollMoment);

        // Even with seized engine, detached propeller produces zero windmill drag.
        noProp.SetEngineFailed(0, true);
        var speedBefore = noProp.Telemetry.SpeedMs;
        noProp.Step(new Controls(Throttle: 0.0, GearDown: 0.0), Dt);
        Assert.Equal(0.0, noProp.Telemetry.ThrustN);
        Assert.True(noProp.Telemetry.SpeedMs > speedBefore - 0.5);
    }

    [Fact]
    public void EquipmentFailures_CoupleHydraulicsEngineControlsWeaponsAndFuelTransfer()
    {
        AircraftDefinition spitfire = Load("spitfire-mk9");
        var sim = new AircraftSimulator(spitfire, AircraftState.CreateAirborne(spitfire, 1500.0, 120.0));
        sim.SetGearAndFlaps(0.0, 0.0);
        sim.Step(new Controls(Throttle: 0.85, Radiator: 0.30, Flaps: 0.0, GearDown: 0.0), Dt);

        sim.AirframeDamage.FailEquipment(
            EquipmentFailureFlags.Hydraulics
            | EquipmentFailureFlags.EngineControls
            | EquipmentFailureFlags.GunsLeft
            | EquipmentFailureFlags.FuelTransfer);

        sim.Step(new Controls(Throttle: 0.0, Radiator: 1.0, Flaps: 1.0, GearDown: 1.0), Dt);
        Assert.Equal(0.0, sim.GearHydraulicsIntegrity);
        Assert.Equal(0.0, sim.FlapPosition);
        Assert.True(sim.ManifoldPressureInHg > 20.0, "EngineControls failure must keep throttle latched.");

        ulong disabled = sim.ComputeDisabledWeaponSlotsMask();
        Assert.NotEqual(0UL, disabled);

        // Fuel transfer failure starves engine once remaining fuel is in outboard wing tanks.
        sim.State.FuelKg = spitfire.FuelMassKg * 0.25;
        for (int i = 0; i < 240; i++)
        {
            sim.Step(new Controls(Throttle: 1.0, Mixture: 1.0, GearDown: 0.0), Dt);
        }
        Assert.Equal(0.0, sim.EnginePowerWatts);
    }

    [Fact]
    public void AircraftSimulatorStep_AllocatesZeroBytes_AcrossAllDamageStates()
    {
        AircraftDefinition spitfire = Load("spitfire-mk9");
        var state = AircraftState.CreateAirborne(spitfire, 1500.0, 130.0);
        var sim = new AircraftSimulator(spitfire, state);
        var ctrl = new Controls(Elevator: 0.05, Aileron: 0.05, Throttle: 0.8, Mixture: 1.0, GearDown: 0.0);

        for (int i = 0; i < 60; i++)
        {
            sim.Step(ctrl, Dt);
        }
        long intactAlloc = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 120; i++)
            {
                sim.Step(ctrl, Dt);
            }
        });
        Assert.Equal(0L, intactAlloc);

        var rng = new DeterministicRandom(55UL);
        sim.AirframeDamage.PunctureTank(0, 8.0, false, false, ref rng);
        sim.AirframeDamage.IgniteZone(0, 0.7);
        sim.AirframeDamage.IgniteEngine(0, 0.6);
        sim.AirframeDamage.JamPart(AirframePartId.AileronL, 0.4);
        sim.AirframeDamage.SetFreeFloating(AirframePartId.Rudder);
        sim.AirframeDamage.DetachPart(AirframePartId.WingOuterR);
        sim.AirframeDamage.FailEquipment(EquipmentFailureFlags.Hydraulics | EquipmentFailureFlags.GunsLeft);

        for (int i = 0; i < 60; i++)
        {
            sim.Step(ctrl, Dt);
        }
        long damagedAlloc = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 120; i++)
            {
                sim.Step(ctrl, Dt);
            }
        });
        Assert.Equal(0L, damagedAlloc);
    }
}
