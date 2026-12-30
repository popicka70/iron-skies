using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Propulsion;

namespace IronSkies.FlightModel.Tests;

public sealed class DelayedEngineAndFuelDamageTests
{
    private const double Dt = 1.0 / 240.0;

    private static AircraftDefinition Load(string id) =>
        AircraftLoader.LoadFromDirectory(Path.Combine(AppContext.BaseDirectory, "aircraft", id));

    [Fact]
    public void FuelLeak_DrainsOnceWithoutDoubleCounting_AndStopsAtZero()
    {
        AircraftDefinition spitfire = Load("spitfire-mk9");
        var state = AircraftState.CreateAirborne(spitfire, altitudeMeters: 1500.0, speedMs: 120.0);
        state.FuelKg = 10.0;
        state.MassKg = spitfire.ZeroFuelMassKg + state.FuelKg;
        var sim = new AircraftSimulator(spitfire, state);
        var rng = new DeterministicRandom(17UL);

        // Large 10 cm^2 puncture -> 1.2 kg/s leak. With throttle 0, almost all loss is the leak.
        sim.AirframeDamage.PunctureTank(0, holeAreaCm2: 10.0, selfSealing: false, incendiary: false, ref rng);
        double expectedLeakKgS = sim.AirframeDamage.EffectiveFuelLeakKgPerSecond(sim.State.FuelKg);
        Assert.InRange(expectedLeakKgS, 1.15, 1.25);

        var idle = new Controls(Throttle: 0.0, Mixture: 1.0, GearDown: 0.0);
        double fuelBefore = sim.State.FuelKg;
        for (int i = 0; i < 240; i++)
        {
            sim.Step(idle, Dt);
        }
        double lostInOneSecond = fuelBefore - sim.State.FuelKg;
        // Must drain ~1.2 kg/s (+ tiny idle burn), NOT ~2.4 kg/s from double-counting Damage.FuelLeakKgPerSecond.
        Assert.InRange(lostInOneSecond, 1.15, 1.45);

        for (int i = 0; i < 240 * 15; i++)
        {
            sim.Step(idle, Dt);
        }

        Assert.Equal(0.0, sim.State.FuelKg);
        Assert.Equal(0.0, sim.AirframeDamage.EffectiveFuelLeakKgPerSecond(sim.State.FuelKg));
        Assert.False(sim.AirframeDamage.IsTankActivelyLeaking(0, sim.State.FuelKg));
        Assert.Equal(0.0, sim.Damage.FuelLeakKgPerSecond);
        Assert.Equal(0.0, sim.EnginePowerWatts);
        Assert.Equal(0.0, sim.ManifoldPressureInHg);
        Assert.True(sim.EngineRpm < 50.0, $"Expected dry piston RPM -> 0, got {sim.EngineRpm:F1}");
    }

    [Fact]
    public void WingTankLeak_EmptiesSingleTankAndStarvesFuelZoneFire()
    {
        var state = new AirframeDamageState(1);
        state.SetFuelCapacityKg(300.0); // 90 kg in wing L (30%).
        var rng = new DeterministicRandom(21UL);

        state.PunctureTank(1, holeAreaCm2: 30.0, selfSealing: false, incendiary: false, ref rng);
        state.IgniteZone(1, 0.70);
        Assert.True(state.IsTankActivelyLeaking(1, 250.0));
        Assert.True((state.BurningMask & (1u << (8 + 1))) != 0u);
        Assert.True((state.BurningMask & (1u << 1)) != 0u);

        for (int i = 0; i < 240 * 30; i++)
        {
            state.TickSystems(Dt, extinguish: false, remainingFuelKg: 200.0);
        }

        Assert.Equal(0.0, state.TankFuelFraction(1));
        Assert.False(state.IsTankActivelyLeaking(1, 200.0));
        Assert.Equal(0.0, state.EffectiveFuelLeakKgPerSecond(200.0));
        Assert.Equal(0.0, state.ZoneFire(1));
        Assert.Equal(0u, state.BurningMask & ((1u << 1) | (1u << (8 + 1))));
    }

    [Fact]
    public void PistonEngine_LowFuelSputters_ThenStarvesCleanly()
    {
        AircraftDefinition spitfire = Load("spitfire-mk9");
        var engine = new EngineModel(spitfire.EngineUnits[0]);
        AtmosphereSample atm = Isa.Sample(1000.0);

        for (int i = 0; i < 240 * 4; i++)
        {
            engine.Step(1.0, 1.0, 0.5, atm, Dt, 50.0);
        }
        double healthyPower = engine.PowerWatts;
        Assert.False(engine.FuelStarved);
        Assert.InRange(engine.OilPressurePsi, 68.0, 82.0);

        double minSputterPower = double.MaxValue;
        double maxSputterPower = 0.0;
        for (int i = 0; i < 240 * 2; i++)
        {
            engine.Step(1.0, 1.0, 0.5, atm, Dt, 0.8);
            minSputterPower = System.Math.Min(minSputterPower, engine.PowerWatts);
            maxSputterPower = System.Math.Max(maxSputterPower, engine.PowerWatts);
        }
        Assert.True(minSputterPower < healthyPower * 0.90, "Expected low-fuel sputtering dip.");
        Assert.True(maxSputterPower > minSputterPower * 1.05, "Expected cyclic sputtering roughness.");

        for (int i = 0; i < 240 * 8; i++)
        {
            engine.Step(1.0, 1.0, 0.5, atm, Dt, 0.0);
        }
        Assert.True(engine.FuelStarved);
        Assert.Equal(0.0, engine.PowerWatts);
        Assert.Equal(0.0, engine.FuelBurnKgPerSecond);
        Assert.Equal(0.0, engine.ManifoldPressureInHg);
        Assert.True(engine.Rpm < 10.0, $"Expected RPM wound down near 0, got {engine.Rpm:F1}");
    }

    [Fact]
    public void JetEngine_DryTankProducesWindmillDrag_AndOilLossSeizesEngine()
    {
        AircraftDefinition me262 = Load("me262-a1a");
        var dryJet = new JetEngineModel(me262.EngineUnits[0]);
        AtmosphereSample atm = Isa.Sample(2000.0);

        for (int i = 0; i < 240 * 3; i++)
        {
            dryJet.Step(1.0, 1.0, 0.5, atm, Dt, 100.0);
        }
        Assert.True(dryJet.ThrustN(150.0, atm) > 0.0);
        Assert.False(dryJet.FuelStarved);
        Assert.InRange(dryJet.OilPressurePsi, 50.0, 82.0);

        dryJet.Step(1.0, 1.0, 0.5, atm, Dt, 0.0);
        Assert.True(dryJet.FuelStarved);
        Assert.True(dryJet.ThrustN(150.0, atm) < 0.0, "Dry jet must produce windmill drag, never positive thrust.");
        Assert.Equal(0.0, dryJet.FuelBurnKgPerSecond);

        var oilLeakJet = new JetEngineModel(me262.EngineUnits[0]) { OilLevel = 0.05 };
        for (int i = 0; i < 240 * 25; i++)
        {
            oilLeakJet.Step(1.0, 1.0, 0.5, atm, Dt, 200.0);
            if (oilLeakJet.SelfSeized)
            {
                break;
            }
        }
        Assert.True(oilLeakJet.ThermalWear > 0.99);
        Assert.True(oilLeakJet.SelfSeized);
        Assert.True(oilLeakJet.Seized);
        Assert.True(oilLeakJet.ThrustN(150.0, atm) < 0.0);
    }

    [Fact]
    public void PistonEngine_OverheatAndOilLoss_DegradeSputterSeize_AndThrottleBackSlowsWear()
    {
        AircraftDefinition spitfire = Load("spitfire-mk9");
        var fullPower = new EngineModel(spitfire.EngineUnits[0]) { CoolantLevel = 0.05, OilLevel = 0.25 };
        var nursed = new EngineModel(spitfire.EngineUnits[0]) { CoolantLevel = 0.05, OilLevel = 0.25 };
        AtmosphereSample atm = Isa.Sample(1000.0);

        double prevWear = 0.0;
        bool sawSputter = false;
        double lastPower = double.NaN;
        bool sawPowerRise = false;
        for (int i = 0; i < 240 * 30; i++)
        {
            fullPower.Step(1.0, 1.0, 0.5, atm, Dt, 200.0);
            nursed.Step(0.25, 1.0, 1.0, atm, Dt, 200.0);
            Assert.True(fullPower.ThermalWear >= prevWear);
            prevWear = fullPower.ThermalWear;
            if (fullPower.ThermalWear > 0.40 && !fullPower.SelfSeized)
            {
                if (!double.IsNaN(lastPower))
                {
                    if (fullPower.PowerWatts > lastPower + 100.0)
                    {
                        sawPowerRise = true;
                    }
                    if (fullPower.PowerWatts < lastPower - 100.0)
                    {
                        sawSputter = true;
                    }
                }
                lastPower = fullPower.PowerWatts;
            }
            if (fullPower.SelfSeized)
            {
                break;
            }
        }

        Assert.True(fullPower.ThermalWear > nursed.ThermalWear * 2.5,
            $"Full={fullPower.ThermalWear:F3} vs nursed={nursed.ThermalWear:F3}");
        Assert.True(sawSputter && sawPowerRise, "Expected deterministic wear misfire/sputter oscillations.");
        Assert.True(fullPower.OilPressurePsi < 20.0);

        for (int i = 0; i < 240 * 25 && !fullPower.SelfSeized; i++)
        {
            fullPower.Step(1.0, 1.0, 0.5, atm, Dt, 200.0);
        }
        Assert.True(fullPower.SelfSeized);
        Assert.Equal(0.0, fullPower.PowerWatts);

        // Air-cooled radial tolerates coolant loss far better than liquid-cooled inline.
        AircraftDefinition p47 = Load("p47d-25");
        var radial = new EngineModel(p47.EngineUnits[0]) { CoolantLevel = 0.0, OilLevel = 1.0 };
        for (int i = 0; i < 240 * 20; i++)
        {
            radial.Step(1.0, 1.0, 0.5, atm, Dt, 200.0);
        }
        Assert.False(radial.SelfSeized);
        Assert.Equal(0.0, radial.ThermalWear);
    }

    [Fact]
    public void PersistentFire_ProgressivelyFailsEquipment_AndSpreadsEngineFireToCenter()
    {
        var state = new AirframeDamageState(1);
        state.SetFuelCapacityKg(500.0);
        var rng = new DeterministicRandom(31UL);
        state.PunctureTank(0, 5.0, selfSealing: false, incendiary: false, ref rng);
        state.PunctureTank(1, 5.0, selfSealing: false, incendiary: false, ref rng);
        state.PunctureTank(2, 5.0, selfSealing: false, incendiary: false, ref rng);
        state.IgniteZone(0, 0.90);
        state.IgniteZone(1, 0.90);
        state.IgniteZone(2, 0.90);

        for (int i = 0; i < 240 * 18; i++)
        {
            state.TickSystems(Dt, extinguish: false, remainingFuelKg: 500.0);
        }

        Assert.True(state.IsEquipmentFailed(EquipmentFailureFlags.CockpitSmoke));
        Assert.True(state.IsEquipmentFailed(EquipmentFailureFlags.Electrical));
        Assert.True(state.IsEquipmentFailed(EquipmentFailureFlags.Radio));
        Assert.True(state.IsEquipmentFailed(EquipmentFailureFlags.Instruments));
        Assert.True(state.IsEquipmentFailed(EquipmentFailureFlags.Hydraulics));
        Assert.True(state.IsEquipmentFailed(EquipmentFailureFlags.ControlCables));
        Assert.True(state.IsEquipmentFailed(EquipmentFailureFlags.GunsLeft));
        Assert.True(state.IsEquipmentFailed(EquipmentFailureFlags.GunsRight));

        // Nose engine fire fails EngineControls quickly while the steel firewall holds 60-180 s before breaching into Zone 0 (Spec 0159).
        var engState = new AirframeDamageState(1);
        engState.IgniteEngine(0, 0.90);
        Assert.True(engState.EngineFireIntensity(0) >= 0.90);
        Assert.True((engState.BurningMask & (1u << 3)) != 0u);
        for (int i = 0; i < 240 * 10; i++)
        {
            engState.TickSystems(Dt, extinguish: false, remainingFuelKg: 500.0);
        }
        Assert.True(engState.IsEquipmentFailed(EquipmentFailureFlags.EngineControls));
        Assert.True(engState.FirewallIntegrityAt(0) > 0.0, "Steel firewall must still hold at 10 s.");
        Assert.Equal(0.0, engState.ZoneFire(0));

        double breachSeconds = -1.0;
        for (int step = 240 * 10; step < 240 * 185; step++)
        {
            engState.TickSystems(Dt, extinguish: false, remainingFuelKg: 500.0);
            if (breachSeconds < 0.0 && engState.FirewallIntegrityAt(0) <= 0.0)
            {
                breachSeconds = (step + 1) * Dt;
                break;
            }
        }
        Assert.InRange(breachSeconds, 60.0, 180.0);
        Assert.True((engState.ConsumeEvents() & AirframeDamageEventFlags.FirewallBreached) != 0);
        Assert.True(engState.IsEquipmentFailed(EquipmentFailureFlags.CockpitSmoke));
        Assert.True(engState.ZoneFire(0) > 0.0, "Expected unextinguished nose engine fire to spread to Zone 0 on firewall breach.");
    }
}
