using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Tests;

public sealed class HudEngineGaugeModelTests
{
    private const double Dt = 1.0 / 240.0;

    private static AircraftDefinition LoadAircraft(string id) =>
        AircraftLoader.LoadFromDirectory(
            Path.Combine(AppContext.BaseDirectory, "aircraft", id));

    private static Dictionary<string, StoreDefinition> LoadStoreCatalogue() =>
        StoreLoader.LoadFromDirectory(Path.Combine(AppContext.BaseDirectory, "stores"))
            .ToDictionary(s => s.Id);

    [Fact]
    public void NormalCruise_SpitfireMk9_ReportsNormalizedReadingsAndNormalBands()
    {
        AircraftDefinition def = LoadAircraft("spitfire-mk9");
        var sim = new AircraftSimulator(def, AircraftState.CreateAirborne(def, 2000.0, 120.0));
        sim.SetGearAndFlaps(0.0, 0.0);

        var controls = new Controls(
            Throttle: 0.72,
            Flaps: 0.0,
            GearDown: 0.0,
            Radiator: 0.65,
            Mixture: 0.85,
            TrimElevator: 0.12,
            TrimRudder: -0.05);

        for (int i = 0; i < 1200; i++)
        {
            sim.Step(controls, Dt);
        }

        var model = new HudEngineGaugeModel(def);
        model.Update(sim, in controls);

        Assert.Equal(1, model.EngineCount);
        Assert.False(model.HasJetEngines);
        Assert.False(model.IsWep);
        Assert.InRange(model.ThrottlePercent, 71.9, 72.1);
        Assert.InRange(model.PrimaryRpmFraction, 0.70, 0.90);
        Assert.Equal(GaugeBand.Normal, model.PrimaryRpmBand);
        Assert.Equal(GaugeBand.Normal, model.WorstThermalBand);
        Assert.False(model.IsOverheating);
        Assert.InRange(model.PrimaryManifoldInHg, 45.0, 56.0);
        Assert.InRange(model.PrimaryBoostPsi, 7.0, 14.0);
        Assert.InRange(model.PrimaryManifoldAta, 1.5, 2.0);
        Assert.Equal(SuperchargerStage.Medium, model.SuperchargerStage);
        Assert.Equal(FuelFeedSource.Main, model.FuelFeed);
        Assert.False(model.IsLowFuel);
        Assert.InRange(model.FuelRemainingPercent, 95.0, 100.0);
        Assert.InRange(model.RadiatorPercent, 64.9, 65.1);
        Assert.InRange(model.PropPitchPercent, 60.0, 85.0);
        Assert.InRange(model.MixturePercent, 84.9, 85.1);
        Assert.Equal(GearIndicatorState.Up, model.GearState);
        Assert.InRange(model.FlapsPercent, 0.0, 0.1);
        Assert.InRange(model.TrimElevator, 0.119, 0.121);
        Assert.Equal(0.0, model.TrimAileron, 9); // Spitfire has no aileron trim fitted
        Assert.InRange(model.TrimRudder, -0.051, -0.049);
        Assert.False(model.HasEngineAsymmetry);
        Assert.False(model.HasAnyWarning);
    }

    [Fact]
    public void WepAndClosedRadiator_TriggersWepFlagAndThermalOverheatWarning()
    {
        AircraftDefinition def = LoadAircraft("spitfire-mk9");
        var sim = new AircraftSimulator(def, AircraftState.CreateAirborne(def, 500.0, 140.0));
        sim.SetGearAndFlaps(0.0, 0.0);

        // Closed radiator + sustained full power drives coolant past CoolantMaxC (135°C).
        var heatControls = new Controls(
            Throttle: 1.0,
            Flaps: 0.0,
            GearDown: 0.0,
            Radiator: 0.0,
            Mixture: 1.0);

        for (int i = 0; i < 60 * 240; i++)
        {
            sim.Step(heatControls, Dt);
            if (sim.CoolantC >= def.CoolantMaxC + 2.0)
            {
                break;
            }
        }

        Assert.True(sim.CoolantC >= def.CoolantMaxC, $"expected coolant overheat, got {sim.CoolantC}");

        // Pass WEP throttle (> 1.0) into the gauge model.
        var wepControls = heatControls with { Throttle = 1.08 };
        var model = new HudEngineGaugeModel(def);
        model.Update(sim, in wepControls);

        Assert.True(model.IsWep);
        Assert.InRange(model.ThrottlePercent, 107.9, 108.1);
        Assert.Equal(GaugeBand.Danger, model.WorstCoolantBand);
        Assert.Equal(GaugeBand.Danger, model.WorstThermalBand);
        Assert.True(model.IsOverheating);
        Assert.Equal(GaugeBand.Danger, model.OverallBand);
        Assert.True(model.HasAnyWarning);
    }

    [Fact]
    public void SuperchargerStage_SwitchesFromMediumToHighAboveChangeoverAltitude()
    {
        AircraftDefinition def = LoadAircraft("spitfire-mk14");
        var controls = new Controls(Throttle: 0.85, GearDown: 0.0, Mixture: 0.85);
        var model = new HudEngineGaugeModel(def);

        var lowSim = new AircraftSimulator(def, AircraftState.CreateAirborne(def, 1000.0, 130.0));
        lowSim.Step(controls, Dt);
        model.Update(lowSim, in controls);
        Assert.Equal(SuperchargerStage.Medium, model.SuperchargerStage);

        var highSim = new AircraftSimulator(def, AircraftState.CreateAirborne(def, 7000.0, 150.0));
        highSim.Step(controls, Dt);
        model.Update(highSim, in controls);
        Assert.Equal(SuperchargerStage.High, model.SuperchargerStage);
    }

    [Fact]
    public void FuelAndDropTank_TracksDropTankFeedAndLowFuelWarningBelow15Percent()
    {
        AircraftDefinition def = LoadAircraft("p47d-25");
        var loadout = new LoadoutDefinition
        {
            Name = "drop-test",
            ReleaseMode = ReleaseMode.Single,
            Stations = new[]
            {
                new StoreStation
                {
                    StoreId = "tank-108us",
                    Count = 1,
                    PositionBody = new Vec3(0.2, 0.0, 1.35),
                },
            },
        };

        var sim = new AircraftSimulator(
            def,
            AircraftState.CreateAirborne(def, 2500.0, 130.0),
            loadout: loadout,
            storeCatalogue: LoadStoreCatalogue());

        var controls = new Controls(Throttle: 0.75, GearDown: 0.0, Mixture: 0.85);
        sim.Step(controls, Dt);

        var model = new HudEngineGaugeModel(def);
        model.Update(sim, in controls);

        Assert.True(model.IsFeedingDropTank);
        Assert.Equal(FuelFeedSource.DropTank, model.FuelFeed);
        Assert.True(model.DropTankFuelKg > 0.0);
        Assert.False(model.IsLowFuel);

        // Jettison drop tank and drain main tank below 15%.
        sim.Step(controls with { Jettison = true }, Dt);
        sim.State.FuelKg = def.FuelMassKg * 0.12;
        model.Update(sim, in controls);

        Assert.False(model.IsFeedingDropTank);
        Assert.Equal(FuelFeedSource.Main, model.FuelFeed);
        Assert.InRange(model.FuelRemainingPercent, 11.9, 12.1);
        Assert.True(model.IsLowFuel);
        Assert.Equal(GaugeBand.Danger, model.FuelBand);
        Assert.True(model.HasAnyWarning);
    }

    [Fact]
    public void MultiEngineBomber_DetectsAsymmetryAndFailedEngine()
    {
        AircraftDefinition def = LoadAircraft("b17g");
        var sim = new AircraftSimulator(def, AircraftState.CreateAirborne(def, 3000.0, 115.0));
        sim.SetGearAndFlaps(0.0, 0.0);

        var controls = new Controls(Throttle: 0.80, GearDown: 0.0, Mixture: 0.85);
        for (int i = 0; i < 240; i++)
        {
            sim.Step(controls, Dt);
        }

        var model = new HudEngineGaugeModel(def);
        model.Update(sim, in controls);
        Assert.Equal(4, model.EngineCount);
        Assert.False(model.HasEngineAsymmetry);
        Assert.Equal(0, model.FailedEngineCount);

        // Fail and feather engine #0 while engines 1..3 remain running.
        sim.SetEngineFailed(0, true);
        sim.SetEngineFeathered(0, true);
        for (int i = 0; i < 1200; i++)
        {
            sim.Step(controls, Dt);
        }

        model.Update(sim, in controls);

        Assert.Equal(1, model.FailedEngineCount);
        Assert.Equal(1, model.FeatheredEngineCount);
        Assert.True(model.HasEngineAsymmetry);
        Assert.True(model.GetEngine(0).Failed);
        Assert.True(model.GetEngine(0).Feathered);
        Assert.False(model.GetEngine(1).Failed);
        Assert.Equal(GaugeBand.Danger, model.GetEngine(0).RpmBand);
        Assert.Equal(GaugeBand.Danger, model.OverallBand);
        Assert.True(model.HasAnyWarning);
    }

    [Fact]
    public void TwinJet_Me262_ReportsEgtAndDetectsFlameout()
    {
        AircraftDefinition def = LoadAircraft("me262-a1a");
        var sim = new AircraftSimulator(def, AircraftState.CreateAirborne(def, 2000.0, 180.0));
        sim.SetGearAndFlaps(0.0, 0.0);

        // Start at idle, then slam throttle on engine 0 to provoke low-RPM compressor flame-out.
        var idle = new Controls(Throttle: 0.10, GearDown: 0.0, Mixture: 1.0);
        for (int i = 0; i < 240; i++)
        {
            sim.Step(idle, Dt);
        }

        var model = new HudEngineGaugeModel(def);
        model.Update(sim, in idle);
        Assert.Equal(2, model.EngineCount);
        Assert.True(model.HasJetEngines);
        Assert.Equal(SuperchargerStage.None, model.SuperchargerStage);
        Assert.InRange(model.MaxEgtC, 350.0, 500.0);
        Assert.Equal(0, model.FlamedOutEngineCount);

        // Slam engine 0 throttle from 0.1 to 1.0 in one step while RPM < 6000.
        sim.SetEngineThrottle(0, 1.0);
        sim.Step(idle, Dt);
        model.Update(sim, in idle);

        Assert.Equal(1, model.FlamedOutEngineCount);
        Assert.True(model.GetEngine(0).FlamedOut);
        Assert.False(model.GetEngine(1).FlamedOut);
        Assert.Equal(GaugeBand.Danger, model.GetEngine(0).ExhaustGasTempBand);
        Assert.True(model.HasEngineAsymmetry);
        Assert.True(model.HasAnyWarning);
    }

    [Fact]
    public void Update_DoesNotAllocate_AcrossSingleMultiAndJetAircraft()
    {
        string[] ids = { "spitfire-mk9", "b17g", "me262-a1a" };
        foreach (string id in ids)
        {
            AircraftDefinition def = LoadAircraft(id);
            var sim = new AircraftSimulator(def, AircraftState.CreateAirborne(def, 2000.0, 130.0));
            var controls = new Controls(Throttle: 0.80, GearDown: 0.0, Radiator: 0.5, Mixture: 0.85);
            sim.Step(controls, Dt);

            var model = new HudEngineGaugeModel(def);
            model.Update(sim, in controls); // warm up JIT

            long allocated = AllocationProbe.MinAllocatedBytes(() =>
            {
                for (int i = 0; i < 1000; i++)
                {
                    model.Update(sim, in controls);
                }
            });

            Assert.Equal(0L, allocated);
        }
    }

    [Fact]
    public void Update_IsDeterministicAcrossIndependentRuns()
    {
        AircraftDefinition def = LoadAircraft("mosquito-fb6");
        var simA = new AircraftSimulator(def, AircraftState.CreateAirborne(def, 4500.0, 135.0));
        var simB = new AircraftSimulator(def, AircraftState.CreateAirborne(def, 4500.0, 135.0));
        var controls = new Controls(Throttle: 0.90, GearDown: 0.0, Radiator: 0.4, Mixture: 0.85, TrimElevator: 0.08);

        for (int i = 0; i < 360; i++)
        {
            simA.Step(controls, Dt);
            simB.Step(controls, Dt);
        }

        var modelA = new HudEngineGaugeModel(def);
        var modelB = new HudEngineGaugeModel(def);
        modelA.Update(simA, in controls);
        modelB.Update(simB, in controls);

        Assert.Equal(modelA.PrimaryRpm, modelB.PrimaryRpm);
        Assert.Equal(modelA.PrimaryManifoldInHg, modelB.PrimaryManifoldInHg);
        Assert.Equal(modelA.MaxCoolantC, modelB.MaxCoolantC);
        Assert.Equal(modelA.MaxOilC, modelB.MaxOilC);
        Assert.Equal(modelA.FuelRemainingPercent, modelB.FuelRemainingPercent);
        Assert.Equal(modelA.SuperchargerStage, modelB.SuperchargerStage);
        Assert.Equal(modelA.OverallBand, modelB.OverallBand);
        for (int i = 0; i < modelA.EngineCount; i++)
        {
            Assert.Equal(modelA.GetEngine(i), modelB.GetEngine(i));
        }
    }
}
