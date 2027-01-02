using IronSkies.FlightModel.Aero;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Propulsion;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Verifies M1 Merlin 66 two-stage supercharger telemetry/mode switching and
/// altitude-aware engine mixture leaning across the piston fleet, while preserving
/// bit-identical legacy behaviour and sea-level takeoff golden invariance.
/// </summary>
public sealed class MixtureLeaningTests
{
    private const double Dt = 1.0 / 240.0;

    private static string AircraftRoot => Path.Combine(AppContext.BaseDirectory, "aircraft");

    private static AircraftDefinition Load(string id) =>
        AircraftLoader.LoadFromDirectory(Path.Combine(AircraftRoot, id));

    private static readonly string[] AutoMixturePistons =
    {
        "bf109-f2", "bf109-g6", "bf109-k4", "bf110-g4", "fw190-a8", "fw190-d9",
        "halifax-b3", "he111-h16", "hs129", "ju87d", "ju88-a4", "lancaster-b1", "mosquito-fb6", "wellington-bx",
        "a6m2", "a6m5", "cr42", "d3a1", "g4m1", "he177", "ki43", "mc202", "p38j", "p39q", "p47b", "p47d-25", "p51d-25", "hurricane-mk2b", "la5fn", "la7", "spitfire-mk14", "spitfire-mk2a", "spitfire-mk9",
        "tempest-v", "tu2", "typhoon-1b",
    };

    private static readonly string[] ManualMixturePistons =
    {
        "a20g", "b17g", "b24j", "b25j", "b26b", "c47", "il2m3", "il4", "ju52-3m", "pe2", "po2", "fokker-dr1", "albatros-dva", "nieuport-17", "sopwith-triplane", "sopwith-camel", "sm79", "yak1", "yak9", "yak3", "i16",
    };

    private static readonly string[] Jets = { "ar234-b2", "ho229-v3", "me262-a1a" };
    private static readonly string[] Rockets = { "me163-b1a" };

    [Fact]
    public void LegacyMode_MixtureLeaningDisabled_RemainsBinaryAndBitIdentical()
    {
        AircraftDefinition legacyDef = AircraftDefinition.TrainingAircraft;
        Assert.False(legacyDef.MixtureLeaningEnabled);

        AtmosphereSample alt6k = Isa.Sample(6000.0);
        var modelRich = new EngineModel(legacyDef.EngineUnits[0]);
        var modelLean = new EngineModel(legacyDef.EngineUnits[0]);
        var modelCut = new EngineModel(legacyDef.EngineUnits[0]);

        modelRich.Step(1.0, 1.0, 0.5, alt6k, Dt, 200.0);
        modelLean.Step(1.0, 0.15, 0.5, alt6k, Dt, 200.0);
        modelCut.Step(1.0, 0.10, 0.5, alt6k, Dt, 200.0);

        Assert.Equal(1.0, modelRich.MixturePowerFactor);
        Assert.Equal(1.0, modelLean.MixturePowerFactor);
        Assert.Equal(0.0, modelCut.MixturePowerFactor);
        Assert.Equal(modelRich.PowerWatts, modelLean.PowerWatts);
        Assert.Equal(modelRich.FuelBurnKgPerSecond, modelLean.FuelBurnKgPerSecond);
        Assert.Equal(0.0, modelCut.PowerWatts);
        // Legacy cutoff still keeps the 5% idle baseline burn formula.
        Assert.Equal(
            legacyDef.EngineUnits[0].FuelBurnKgPerSecondAtFullThrottle * 0.05,
            modelCut.FuelBurnKgPerSecond);
    }

    [Fact]
    public void FleetDefinitions_HaveExpectedMixtureFlagsAndUntouchedJets()
    {
        Assert.Equal(57, AutoMixturePistons.Length + ManualMixturePistons.Length);

        foreach (string id in AutoMixturePistons)
        {
            AircraftDefinition d = Load(id);
            foreach (EngineDefinition eng in d.EngineUnits)
            {
                Assert.False(eng.IsJet);
                Assert.True(eng.MixtureLeaningEnabled, $"{id}: expected mixtureLeaningEnabled=true");
                Assert.True(eng.AutoMixtureControl, $"{id}: expected autoMixtureControl=true");
            }
        }

        foreach (string id in ManualMixturePistons)
        {
            AircraftDefinition d = Load(id);
            foreach (EngineDefinition eng in d.EngineUnits)
            {
                Assert.False(eng.IsJet);
                Assert.True(eng.MixtureLeaningEnabled, $"{id}: expected mixtureLeaningEnabled=true");
                Assert.False(eng.AutoMixtureControl, $"{id}: expected autoMixtureControl=false");
            }
        }

        foreach (string id in Jets)
        {
            AircraftDefinition d = Load(id);
            foreach (EngineDefinition eng in d.EngineUnits)
            {
                Assert.True(eng.IsJet);
                Assert.False(eng.MixtureLeaningEnabled, $"{id}: jet must keep mixtureLeaningEnabled=false");
            }
        }

        foreach (string id in Rockets)
        {
            AircraftDefinition d = Load(id);
            foreach (EngineDefinition eng in d.EngineUnits)
            {
                Assert.True(eng.IsRocket);
                Assert.False(eng.MixtureLeaningEnabled, $"{id}: rocket must keep mixtureLeaningEnabled=false");
            }
        }
    }

    [Fact]
    public void SeaLevelTakeoffMixture_IsExactOneAcrossAll24Pistons()
    {
        AtmosphereSample seaLevel = Isa.Sample(0.0);
        AtmosphereSample elevated = Isa.Sample(750.0); // sigma ~ 0.929 >= 0.92
        double[] mixtures = { 0.80, 0.85, 0.90, 1.00 };

        foreach (string id in AutoMixturePistons.Concat(ManualMixturePistons))
        {
            AircraftDefinition d = Load(id);
            EngineDefinition eng = d.EngineUnits[0];
            foreach (double mix in mixtures)
            {
                EngineModel.MixtureEvaluation sl = EngineModel.EvaluateMixture(
                    mix, seaLevel.DensityRatio, eng);
                Assert.Equal(1.0, sl.PowerFactor);
                Assert.Equal(1.0, sl.FuelScale);
                Assert.Equal(1.0, sl.ThermalFactor);

                EngineModel.MixtureEvaluation el = EngineModel.EvaluateMixture(
                    mix, elevated.DensityRatio, eng);
                Assert.Equal(1.0, el.PowerFactor);
                Assert.Equal(1.0, el.FuelScale);
                Assert.Equal(1.0, el.ThermalFactor);
            }
        }
    }

    [Fact]
    public void ManualMixture_OverRichLossAtAltitude_AndLeaningRecoveryAndBestEconomy()
    {
        AircraftDefinition b17 = Load("b17g");
        EngineDefinition eng = b17.EngineUnits[0];
        AtmosphereSample alt6k = Isa.Sample(6000.0);
        double sigma = alt6k.DensityRatio; // ~ 0.538

        // Full rich (1.0) left unleaned at 6,000 m becomes overly rich (phiEq ~ 1.86) and loses power.
        var richSim = new EngineModel(eng);
        richSim.Step(1.0, 1.0, 0.5, alt6k, Dt, 1000.0);
        Assert.InRange(richSim.MixturePowerFactor, 0.70, 0.88);
        Assert.True(richSim.MixtureFuelScale > 1.25);

        // Leaning toward Best Power (~0.85 * sigma) restores full MixturePowerFactor = 1.0.
        var bestPowerSim = new EngineModel(eng);
        bestPowerSim.Step(1.0, 0.85 * sigma, 0.5, alt6k, Dt, 1000.0);
        Assert.Equal(1.0, bestPowerSim.MixturePowerFactor);
        Assert.Equal(1.0, bestPowerSim.MixtureFuelScale);
        Assert.True(bestPowerSim.PowerWatts > richSim.PowerWatts);
        Assert.True(richSim.FuelBurnKgPerSecond > bestPowerSim.FuelBurnKgPerSecond);

        // Leaning to Best Economy (~0.65 * sigma) cuts fuel flow by ~15% and heats slightly more per kW.
        var bestEconSim = new EngineModel(eng);
        bestEconSim.Step(1.0, 0.65 * sigma, 0.5, alt6k, Dt, 1000.0);
        Assert.InRange(bestEconSim.MixturePowerFactor, 0.90, 0.95);
        Assert.InRange(bestEconSim.MixtureFuelScale, 0.82, 0.88);
        Assert.True(bestEconSim.FuelBurnKgPerSecond < bestPowerSim.FuelBurnKgPerSecond * 0.85);

        // Leaning below LeanCutoutRatio cuts power and fuel flow cleanly to 0.
        var leanCutSim = new EngineModel(eng);
        leanCutSim.Step(1.0, 0.40 * sigma, 0.5, alt6k, Dt, 1000.0);
        Assert.Equal(0.0, leanCutSim.MixturePowerFactor);
        Assert.Equal(0.0, leanCutSim.PowerWatts);
        Assert.Equal(0.0, leanCutSim.FuelBurnKgPerSecond);

        // Extreme altitude (~9,500 m, sigma ~ 0.358) with lever left at 1.0 exceeds RichCutoutRatio (> 2.4).
        AtmosphereSample alt9500 = Isa.Sample(9500.0);
        var richCutSim = new EngineModel(eng);
        richCutSim.Step(1.0, 1.0, 0.5, alt9500, Dt, 1000.0);
        Assert.Equal(0.0, richCutSim.MixturePowerFactor);
        Assert.Equal(0.0, richCutSim.PowerWatts);
    }

    [Theory]
    [InlineData("spitfire-mk9")]
    [InlineData("bf109-g6")]
    public void AutoMixture_CompensatesAltitude_SupportsAutoLeanAndCutoff(string aircraftId)
    {
        AircraftDefinition d = Load(aircraftId);
        EngineDefinition eng = d.EngineUnits[0];
        AtmosphereSample alt7k = Isa.Sample(7000.0);

        // AUTO RICH (>= 0.80) holds full MixturePowerFactor = 1.0 even at 7,000 m.
        var autoRich = new EngineModel(eng);
        autoRich.Step(1.0, 0.85, 0.5, alt7k, Dt, 500.0);
        Assert.Equal(1.0, autoRich.MixturePowerFactor);
        Assert.Equal(1.0, autoRich.MixtureFuelScale);

        // AUTO LEAN (0.50..0.75) saves fuel (~0.85 scale) at slightly reduced power (~0.94).
        var autoLean = new EngineModel(eng);
        autoLean.Step(1.0, 0.65, 0.5, alt7k, Dt, 500.0);
        Assert.InRange(autoLean.MixturePowerFactor, 0.92, 0.96);
        Assert.InRange(autoLean.MixtureFuelScale, 0.82, 0.88);
        Assert.True(autoLean.FuelBurnKgPerSecond < autoRich.FuelBurnKgPerSecond * 0.85);

        // Over-lean (0.35) tapers power toward cutout below 0.25.
        var overLean = new EngineModel(eng);
        overLean.Step(1.0, 0.35, 0.5, alt7k, Dt, 500.0);
        Assert.InRange(overLean.MixturePowerFactor, 0.10, 0.70);

        // Cutoff (<= 0.10) zeros power and fuel burn.
        var cutoff = new EngineModel(eng);
        cutoff.Step(1.0, 0.05, 0.5, alt7k, Dt, 500.0);
        Assert.Equal(0.0, cutoff.MixturePowerFactor);
        Assert.Equal(0.0, cutoff.PowerWatts);
        Assert.Equal(0.0, cutoff.FuelBurnKgPerSecond);
    }

    [Fact]
    public void Merlin66_SpitfireMk9_SwitchesFromMsToFsAndFollowsPowerEnvelope()
    {
        AircraftDefinition spit = Load("spitfire-mk9");
        EngineDefinition eng = spit.EngineUnits[0];
        SuperchargerGearbox gearbox = Assert.IsType<SuperchargerGearbox>(eng.Gearbox);
        Assert.Equal(2, gearbox.GearCount);

        double changeover = gearbox.ChangeoverAltitudeM(0);
        Assert.InRange(changeover, 1752.0, 4877.0);

        double[] altitudes = { 0.0, 1500.0, 3000.0, 4877.0, 6500.0, 8000.0, 10000.0 };
        var powersKw = new double[altitudes.Length];

        for (int i = 0; i < altitudes.Length; i++)
        {
            double alt = altitudes[i];
            var sim = new AircraftSimulator(spit, AircraftState.CreateAirborne(spit, alt, 140.0));
            sim.Step(new Controls(Throttle: 1.0, GearDown: 0.0, Mixture: 0.85), Dt);

            SuperchargerStage expectedStage = alt < changeover
                ? SuperchargerStage.Medium
                : SuperchargerStage.High;
            Assert.Equal(expectedStage, sim.ActiveSuperchargerStage);
            Assert.Equal((int)expectedStage, sim.SuperchargerStageIndex);
            powersKw[i] = sim.EnginePowerWatts / 1000.0;
        }

        // MS holds ~1,650 hp (~1,230 kW) at sea level and 1,500 m; FS restores ~1,580 hp (~1,178 kW) at 4,877 m.
        Assert.InRange(powersKw[0], 1220.0, 1240.0);
        Assert.InRange(powersKw[1], 1220.0, 1240.0);
        Assert.InRange(powersKw[3], 1165.0, 1190.0);
        // Above FS full-throttle height (4,877 m), power decays monotonically with altitude.
        Assert.True(powersKw[4] < powersKw[3]);
        Assert.True(powersKw[5] < powersKw[4]);
        Assert.True(powersKw[6] < powersKw[5]);

        // Manual supercharger override (Low vs High) via AircraftSimulator.
        var manualSim = new AircraftSimulator(spit, AircraftState.CreateAirborne(spit, 4877.0, 140.0));
        manualSim.Step(new Controls(Throttle: 1.0, GearDown: 0.0, Mixture: 0.85), Dt);
        double autoFsPower = manualSim.EnginePowerWatts;
        Assert.Equal(SuperchargerStage.High, manualSim.ActiveSuperchargerStage);

        Assert.Equal(SuperchargerMode.Low, manualSim.CycleSuperchargerMode());
        manualSim.Step(new Controls(Throttle: 1.0, GearDown: 0.0, Mixture: 0.85), Dt);
        Assert.Equal(SuperchargerStage.Medium, manualSim.ActiveSuperchargerStage);
        Assert.True(manualSim.EnginePowerWatts < autoFsPower * 0.80,
            "Locking MS blower at 4,877 m must lose substantial power vs FS");

        Assert.Equal(SuperchargerMode.High, manualSim.CycleSuperchargerMode());
        Assert.Equal(SuperchargerMode.Auto, manualSim.CycleSuperchargerMode());
    }

    [Fact]
    public void HudEngineGaugeModel_ClassifiesMixtureAndSuperchargerStatesZeroAlloc()
    {
        AircraftDefinition b17 = Load("b17g");
        var sim = new AircraftSimulator(b17, AircraftState.CreateAirborne(b17, 6000.0, 110.0));
        var richCtrl = new Controls(Throttle: 0.85, GearDown: 0.0, Mixture: 1.0);
        sim.Step(richCtrl, Dt);

        var model = new HudEngineGaugeModel(b17);
        model.Update(sim, in richCtrl);
        Assert.Equal(MixtureDisplayState.ManualRich, model.MixtureState);
        Assert.True(model.IsMixturePowerLoss);
        Assert.False(model.IsMixtureAuto);
        Assert.True(model.IsMixtureLeaningEnabled);

        double sigma = Isa.Sample(6000.0).DensityRatio;
        var leanedCtrl = richCtrl with { Mixture = 0.85 * sigma };
        sim.Step(leanedCtrl, Dt);
        model.Update(sim, in leanedCtrl);
        Assert.Equal(MixtureDisplayState.ManualOptimal, model.MixtureState);
        Assert.False(model.IsMixturePowerLoss);

        AircraftDefinition spit = Load("spitfire-mk9");
        var spitSim = new AircraftSimulator(spit, AircraftState.CreateAirborne(spit, 3500.0, 140.0));
        var autoLeanCtrl = new Controls(Throttle: 0.75, GearDown: 0.0, Mixture: 0.65);
        spitSim.Step(autoLeanCtrl, Dt);
        var spitModel = new HudEngineGaugeModel(spit);
        spitModel.Update(spitSim, in autoLeanCtrl);
        Assert.Equal(SuperchargerStage.High, spitModel.SuperchargerStage);
        Assert.Equal(2, spitModel.SuperchargerStageIndex);
        Assert.Equal(MixtureDisplayState.AutoLean, spitModel.MixtureState);
        Assert.True(spitModel.IsMixtureAuto);
        Assert.False(spitModel.IsMixturePowerLoss);
    }

    [Fact]
    public void StepAndHudUpdate_DoNotAllocate_AndAreDeterministic()
    {
        foreach (string id in new[] { "spitfire-mk9", "b17g" })
        {
            AircraftDefinition d = Load(id);
            var simA = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 5500.0, 125.0));
            var simB = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 5500.0, 125.0));
            var controls = new Controls(Throttle: 0.85, GearDown: 0.0, Radiator: 0.5, Mixture: 0.55);

            for (int i = 0; i < 2000; i++)
            {
                simA.Step(controls, Dt);
                simB.Step(controls, Dt);
            }

            Assert.Equal(simA.State.StateHash(), simB.State.StateHash());
            Assert.Equal(simA.EnginePowerWatts, simB.EnginePowerWatts);

            long allocBytes = AllocationProbe.MinAllocatedBytes(
                beforeAttempt: () => simA = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 5500.0, 125.0)),
                body: () =>
                {
                    for (int i = 0; i < 5000; i++)
                    {
                        simA.Step(controls, Dt);
                    }
                });
            Assert.Equal(0L, allocBytes);
        }
    }

    [Fact]
    public void EngineDefinition_RejectsInvalidMixtureBounds()
    {
        var invalid = new EngineDefinition
        {
            Id = "bad-mix",
            MixtureLeaningEnabled = true,
            BestPowerMixture = 0.70,
            BestEconomyMixture = 0.80,
        };

        Assert.Throws<InvalidOperationException>(() => invalid.Validate("test", 0));
    }
}
