using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Propulsion;

namespace IronSkies.FlightModel.Tests;

public sealed class TakeoffRatingTests
{
    private const double Dt = 1.0 / 240.0;
    private const double NormalPowerW = 745_699.871_582_2701;
    private const double TakeoffPowerW = 1_200_000.0;

    [Fact]
    public void FullThrottle_UsesTakeoffPowerRpmAndManifold()
    {
        var model = new EngineModel(RatedEngine());

        model.Step(1.0, 0.85, 0.5, Isa.Sample(0.0), 1.0, 100.0);

        Assert.Equal(TakeoffPowerW, model.PowerWatts, 1e-9);
        Assert.Equal(2_900.0, model.Rpm, 1e-9);
        Assert.Equal(52.0, model.ManifoldPressureInHg, 1e-9);
        Assert.Equal(1.0, model.TakeoffSeconds, 1e-9);
    }

    [Fact]
    public void PartialThrottle_UsesNormalCurveAndDoesNotConsumeTime()
    {
        var model = new EngineModel(RatedEngine());

        model.Step(0.5, 0.85, 0.5, Isa.Sample(0.0), 1.0, 100.0);

        Assert.Equal(0.5 * NormalPowerW, model.PowerWatts, 1e-6);
        Assert.Equal(0.0, model.TakeoffSeconds);
    }

    [Fact]
    public void AltitudeAtLimit_UsesNormalCurveAndDoesNotConsumeTime()
    {
        var model = new EngineModel(RatedEngine());

        model.Step(1.0, 0.85, 0.5, Isa.Sample(1_000.0), 1.0, 100.0);

        Assert.Equal(NormalPowerW, model.PowerWatts, 1e-6);
        Assert.Equal(0.0, model.TakeoffSeconds);
    }

    [Fact]
    public void ExpiredTimeLimit_FallsBackToNormalCurve()
    {
        var model = new EngineModel(RatedEngine());
        AtmosphereSample atmosphere = Isa.Sample(0.0);

        model.Step(1.0, 0.85, 0.5, atmosphere, 0.5, 100.0);
        Assert.Equal(TakeoffPowerW, model.PowerWatts, 1e-9);
        model.Step(1.0, 0.85, 0.5, atmosphere, 0.5, 100.0);
        Assert.Equal(TakeoffPowerW, model.PowerWatts, 1e-9);
        model.Step(1.0, 0.85, 0.5, atmosphere, 0.01, 100.0);

        Assert.Equal(NormalPowerW, model.PowerWatts, 1e-6);
        Assert.Equal(1.0, model.TakeoffSeconds, 1e-12);
    }

    [Fact]
    public void Loader_InheritsTopLevelRatingAndAllowsPerEngineOverride()
    {
        AircraftDefinition definition = AircraftLoader.Parse(
            """
            {
              "id": "rating-test", "displayName": "Rating test",
              "wingAreaM2": 22.5, "wingSpanM": 11.2, "meanChordM": 2,
              "emptyMassKg": 3000, "fuelMassKg": 400,
              "ixxKgM2": 1200, "iyyKgM2": 2200, "izzKgM2": 3200,
              "alphaStallDeg": 16, "stallBlendDeg": 3,
              "maxStaticThrustN": 8000, "enginePowerHp": [[0, 1000], [10000, 800]],
              "propellerEfficiency": 0.85, "fuelBurnKgPerSecondAtFullThrottle": 0.05,
              "idleRpm": 600, "maxRpm": 3000, "rpmLagSeconds": 1,
              "maxManifoldPressureInHg": 44, "boostLimitSeconds": 300,
              "coolantMaxC": 135, "oilMaxC": 95,
              "takeoffPowerW": 1200000, "takeoffRpm": 2900,
              "takeoffManifoldInHg": 52, "takeoffAltitudeLimitM": 1000,
              "takeoffTimeLimitS": 60,
              "engines": [
                { "id": "left", "positionM": [0, -2, 0] },
                {
                  "id": "right", "positionM": [0, 2, 0],
                  "takeoffPowerW": 1100000, "takeoffRpm": 2850
                }
              ]
            }
            """);
        var sim = new AircraftSimulator(
            definition, AircraftState.CreateAirborne(definition, 0.0, 0.0));

        sim.Step(new Controls(Throttle: 1.0, GearDown: 0.0, Mixture: 0.85), Dt);

        Assert.Equal(TakeoffPowerW, sim.EnginePowerWattsAt(0), 1e-9);
        Assert.Equal(1_100_000.0, sim.EnginePowerWattsAt(1), 1e-9);
        Assert.Equal(2_300_000.0, sim.TotalEnginePowerWatts, 1e-9);
        Assert.Equal(TakeoffPowerW, definition.EngineUnits[0].TakeoffPowerW);
        Assert.Equal(52.0, definition.EngineUnits[1].TakeoffManifoldPressureInHg);
    }

    [Fact]
    public void AbsentKeys_KeepTheSpitfireGoldenTrajectory()
    {
        string dir = Path.Combine(AppContext.BaseDirectory, "aircraft", "spitfire-mk9");
        var legacy = System.Text.Json.Nodes.JsonNode.Parse(
            File.ReadAllText(Path.Combine(dir, "aircraft.json")))!.AsObject();
        foreach (string key in new[] { "fuelTanks", "fixedPayloadKg", "propwashTailFactor",
            "criticalMach", "machTuckFactor", "buffetStrength", "wingDropStrength",
            "propellerGearRatio", "pFactorStrength", "slipstreamSwirlFactor",
            "slipstreamTorqueRecovery",
            "engineSideCantDeg", "engineDownThrustDeg", "finOffsetDeg",
            "wingWashInDiffDeg", "fixedAileronTabBias", "fixedRudderTabBias",
            "fixedElevatorTabBias",
            "clR", "clRPerCl", "cnP", "cnPPerCl", "cyR", "cyP",
            "cyRudderPerRad", "cmAlphaDot",
            "aileronStiffeningQPa", "elevatorStiffeningQPa", "rudderStiffeningQPa",
            "machControlRolloff", "superchargerGears", "propellerEfficiencySchedule",
            "buffetOnsetMarginDeg", "wingDropBias", "wingDropBetaScaleDeg",
            "stallAileronWashout", "stallElevatorWashout", "cnAlphaSpin",
            "cmFlapsPerUnit", "cmGear" })
            legacy.Remove(key);
        legacy["cnR"] = -0.15;
        legacy["fuelMassKg"] = 812.0;
        legacy["cdFlapsPerUnit"] = 0.03;
        AircraftDefinition definition = AircraftLoader.Parse(legacy.ToJsonString(),
            File.ReadAllText(Path.Combine(dir, "aero.csv")));
        var sim = new AircraftSimulator(
            definition, AircraftState.CreateAirborne(definition, 2_000.0, 130.0, 0.3));

        for (int i = 0; i < 10 * 240; i++)
        {
            double t = i * Dt;
            sim.Step(new Controls(
                Elevator: 0.10 * System.Math.Sin(t * 1.7),
                Aileron: 0.05 * System.Math.Cos(t * 0.9),
                Rudder: 0.02 * System.Math.Sin(t * 0.4),
                Throttle: 0.8,
                Flaps: 0.1 * System.Math.Sin(t * 0.2),
                Radiator: 0.5,
                Mixture: 0.85), Dt);
        }

        // Pin the pre-opt-in trajectory independently of the current shipped hash
        // (re-recorded for Spec 0133, flapped induced-drag & Oswald fix).
        Assert.Equal(0x6144D91D561AE1C1UL, sim.State.StateHash());
    }

    [Fact]
    public void RatedMultiEngineStep_DoesNotAllocate()
    {
        AircraftDefinition definition = AircraftLoader.Parse(
            """
            {
              "id": "rating-test", "displayName": "Rating test",
              "wingAreaM2": 22.5, "wingSpanM": 11.2, "meanChordM": 2,
              "emptyMassKg": 3000, "fuelMassKg": 400,
              "ixxKgM2": 1200, "iyyKgM2": 2200, "izzKgM2": 3200,
              "alphaStallDeg": 16, "stallBlendDeg": 3,
              "maxStaticThrustN": 8000, "enginePowerHp": [[0, 1000], [10000, 800]],
              "propellerEfficiency": 0.85, "fuelBurnKgPerSecondAtFullThrottle": 0.05,
              "idleRpm": 600, "maxRpm": 3000, "rpmLagSeconds": 1,
              "maxManifoldPressureInHg": 44, "boostLimitSeconds": 300,
              "coolantMaxC": 135, "oilMaxC": 95,
              "takeoffPowerW": 1200000, "takeoffAltitudeLimitM": 1000,
              "takeoffTimeLimitS": 60,
              "engines": [
                { "id": "left", "positionM": [0, -2, 0] },
                { "id": "right", "positionM": [0, 2, 0] }
              ]
            }
            """);
        var sim = new AircraftSimulator(
            definition, AircraftState.CreateAirborne(definition, 0.0, 100.0));
        var controls = new Controls(Throttle: 1.0, GearDown: 0.0, Mixture: 0.85);

        for (int i = 0; i < 5_000; i++)
        {
            sim.Step(controls, Dt);
        }

        long allocated = AllocationProbe.MinAllocatedBytes(
            beforeAttempt: () => sim = new AircraftSimulator(
                definition, AircraftState.CreateAirborne(definition, 0.0, 100.0)),
            body: () =>
            {
                for (int i = 0; i < 10_000; i++)
                {
                    sim.Step(controls, Dt);
                }
            });

        Assert.Equal(0, allocated);
    }

    private static EngineDefinition RatedEngine() => new()
    {
        Id = "rated",
        IdleRpm = 600.0,
        MaxRpm = 2_700.0,
        RpmLagSeconds = 0.0,
        MaxManifoldPressureInHg = 44.0,
        EnginePower = new IronSkies.FlightModel.Aero.EnginePowerTable(
            new[] { 0.0, 10_000.0 }, new[] { 1_000.0, 1_000.0 }),
        TakeoffPowerW = TakeoffPowerW,
        TakeoffRpm = 2_900.0,
        TakeoffManifoldPressureInHg = 52.0,
        TakeoffAltitudeLimitM = 1_000.0,
        TakeoffTimeLimitS = 1.0,
    };
}
