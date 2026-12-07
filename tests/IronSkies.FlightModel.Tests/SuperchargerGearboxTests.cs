using IronSkies.FlightModel.Aero;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Propulsion;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Two-speed / two-stage supercharger gearbox: the automatic gear change at the crossover,
/// the continuous power through the change, the single-curve (absent key) path and the
/// per-engine (multi-engine) sum. The data is the Griffon 65 (Spitfire XIV): 2,035 hp at
/// 7,000 ft (MS) and 1,820 hp at 25,000 ft (FS), the full-throttle heights the A&amp;AEE
/// level-speed trials support (max level speed 446 mph at 25,400 ft in FS).
/// </summary>
public sealed class SuperchargerGearboxTests
{
    private const double Dt = 1.0 / 240.0;
    private const double Hp = EnginePowerTable.WattsPerHorsepower;

    private static SuperchargerGear[] GriffonGears() => new[]
    {
        new SuperchargerGear
        {
            RatedPowerW = 2035.0 * Hp,
            FullThrottleHeightM = 2134.0,
            DecayExponent = 1.0,
        },
        new SuperchargerGear
        {
            RatedPowerW = 1820.0 * Hp,
            FullThrottleHeightM = 7620.0,
            DecayExponent = 1.0,
        },
    };

    private static double GearPower(SuperchargerGear gear, double altitudeMeters)
    {
        var box = new SuperchargerGearbox(new[] { gear });
        return box.PowerWattsAt(altitudeMeters, Isa.Sample(altitudeMeters).DensityRatio);
    }

    // --- gear switch altitude ---------------------------------------------------

    [Fact]
    public void GearSwitchHappensAtTheCrossoverBetweenTheTwoFullThrottleHeights()
    {
        var box = new SuperchargerGearbox(GriffonGears());

        double changeover = box.ChangeoverAltitudeM(0);

        // The MS gear has the higher rated power but the lower full-throttle height, so the
        // crossover (MS decayed to the FS rated power) is between the two full-throttle heights.
        Assert.InRange(changeover, 2134.0, 7620.0);
        Assert.InRange(changeover, 2500.0, 3500.0);

        // Below the changeover the lower (MS) gear gives more power; above it the FS gear does.
        double below = changeover - 500.0;
        double above = changeover + 500.0;
        Assert.True(GearPower(GriffonGears()[0], below) >= GearPower(GriffonGears()[1], below),
            "MS must win below the crossover");
        Assert.True(GearPower(GriffonGears()[1], above) >= GearPower(GriffonGears()[0], above),
            "FS must win above the crossover");
    }

    [Fact]
    public void BelowTheFirstChangeoverTheLowerGearIsUsed()
    {
        var box = new SuperchargerGearbox(GriffonGears());
        double c = box.ChangeoverAltitudeM(0);

        // At sea level the MS (lower) gear is the active one: the gearbox power equals it.
        double sigma0 = Isa.Sample(0.0).DensityRatio;
        Assert.Equal(GearPower(GriffonGears()[0], 0.0), box.PowerWattsAt(0.0, sigma0), 1e-6);
        Assert.True(c > 0.0);
    }

    [Fact]
    public void ExplicitChangeoverOverridesTheCrossover()
    {
        var gears = GriffonGears();
        gears[0] = new SuperchargerGear
        {
            RatedPowerW = 2035.0 * Hp,
            FullThrottleHeightM = 2134.0,
            DecayExponent = 1.0,
            ChangeoverAltitudeM = 4000.0,
        };
        var box = new SuperchargerGearbox(gears);

        Assert.Equal(4000.0, box.ChangeoverAltitudeM(0), 1e-9);
    }

    // --- power continuity rule --------------------------------------------------

    [Fact]
    public void PowerIsContinuousAcrossTheChangeover()
    {
        var box = new SuperchargerGearbox(GriffonGears());
        double c = box.ChangeoverAltitudeM(0);

        // The blend makes the full-throttle power continuous through the change: one metre
        // either side differs only by the local slope, not by a gear-sized step.
        double pBelow = box.PowerWattsAt(c - 1.0, Isa.Sample(c - 1.0).DensityRatio);
        double pAbove = box.PowerWattsAt(c + 1.0, Isa.Sample(c + 1.0).DensityRatio);
        double step = System.Math.Abs(pAbove - pBelow);
        Assert.True(step < 0.001 * pBelow,
            $"power must be continuous through the change (step {step} W, power {pBelow} W)");

        // Exactly at the changeover the power is the mean of the two gear powers (t = 0.5).
        double sigmaC = Isa.Sample(c).DensityRatio;
        double pAt = box.PowerWattsAt(c, sigmaC);
        double pLow = GearPower(GriffonGears()[0], c);
        double pHigh = GearPower(GriffonGears()[1], c);
        Assert.Equal(0.5 * (pLow + pHigh), pAt, 1e-6);
    }

    [Fact]
    public void EachGearHoldsRatedPowerToItsFullThrottleHeightThenDecays()
    {
        var gear = new SuperchargerGear
        {
            RatedPowerW = 1000.0 * Hp,
            FullThrottleHeightM = 3000.0,
            DecayExponent = 1.0,
        };
        var box = new SuperchargerGearbox(new[] { gear });

        // At and below the full-throttle height the rated power is held.
        Assert.Equal(1000.0 * Hp, box.PowerWattsAt(0.0, Isa.Sample(0.0).DensityRatio), 1e-6);
        Assert.Equal(1000.0 * Hp, box.PowerWattsAt(3000.0, Isa.Sample(3000.0).DensityRatio), 1e-6);

        // Above it the power decays as (σ/σ_FTH)^n.
        double sigma = Isa.Sample(6000.0).DensityRatio;
        double sigmaFth = Isa.Sample(3000.0).DensityRatio;
        double expected = 1000.0 * Hp * sigma / sigmaFth;
        Assert.Equal(expected, box.PowerWattsAt(6000.0, sigma), 1e-6);
    }

    [Fact]
    public void FullPowerCurveGearUsesTheTableDirectly()
    {
        var gear = new SuperchargerGear
        {
            RatedPowerW = 0.0,
            FullThrottleHeightM = 0.0,
            PowerTable = new EnginePowerTable(
                new[] { 0.0, 5000.0, 10000.0 }, new[] { 1500.0, 1200.0, 800.0 }),
        };
        var box = new SuperchargerGearbox(new[] { gear });

        Assert.Equal(1500.0 * Hp, box.PowerWattsAt(0.0, 1.0), 1e-6);
        Assert.Equal(1200.0 * Hp, box.PowerWattsAt(5000.0, 1.0), 1e-6);
        Assert.Equal(800.0 * Hp, box.PowerWattsAt(10000.0, 1.0), 1e-6);
    }

    // --- absent key = single curve ---------------------------------------------

    [Fact]
    public void AbsentGears_UsesTheSingleEnginePowerCurve()
    {
        // A definition with only enginePowerHp (no superchargerGears) has no gearbox, so the
        // EngineModel falls back to the single curve — the pre-spec path, byte-identical.
        AircraftDefinition d = AircraftLoader.Parse(
            """
            {
              "id": "single-curve", "displayName": "Single curve",
              "wingAreaM2": 22.5, "wingSpanM": 11.2, "meanChordM": 2,
              "emptyMassKg": 3000, "fuelMassKg": 400,
              "ixxKgM2": 1200, "iyyKgM2": 2200, "izzKgM2": 3200,
              "alphaStallDeg": 16, "stallBlendDeg": 3,
              "maxStaticThrustN": 8000, "enginePowerHp": [[0, 1000], [10000, 800]],
              "propellerEfficiency": 0.85, "fuelBurnKgPerSecondAtFullThrottle": 0.05,
              "idleRpm": 600, "maxRpm": 3000, "rpmLagSeconds": 1,
              "maxManifoldPressureInHg": 44, "boostLimitSeconds": 300,
              "coolantMaxC": 135, "oilMaxC": 95
            }
            """);

        Assert.Null(d.EngineUnits[0].Gearbox);
        var model = new EngineModel(d.EngineUnits[0]);
        model.Step(1.0, 0.85, 0.5, Isa.Sample(4000.0), 1.0, 100.0);

        // 1000 hp at 0 m, 800 hp at 10,000 m, linear in between: 920 hp at 4,000 m.
        double expected = (1000.0 + (800.0 - 1000.0) * 4000.0 / 10000.0) * Hp;
        Assert.Equal(expected, model.PowerWatts, 1e-6);
    }

    [Fact]
    public void PresentGears_OverrideTheSingleCurveInTheEngineModel()
    {
        // A definition with both enginePowerHp and superchargerGears: the gearbox wins.
        AircraftDefinition d = AircraftLoader.Parse(
            """
            {
              "id": "geared", "displayName": "Geared",
              "wingAreaM2": 22.5, "wingSpanM": 11.2, "meanChordM": 2,
              "emptyMassKg": 3000, "fuelMassKg": 400,
              "ixxKgM2": 1200, "iyyKgM2": 2200, "izzKgM2": 3200,
              "alphaStallDeg": 16, "stallBlendDeg": 3,
              "maxStaticThrustN": 8000, "enginePowerHp": [[0, 1000], [10000, 800]],
              "superchargerGears": [
                { "ratedPowerHp": 2000, "fullThrottleHeightM": 0, "decayExponent": 1 },
                { "ratedPowerHp": 1500, "fullThrottleHeightM": 8000, "decayExponent": 1 }
              ],
              "propellerEfficiency": 0.85, "fuelBurnKgPerSecondAtFullThrottle": 0.05,
              "idleRpm": 600, "maxRpm": 3000, "rpmLagSeconds": 1,
              "maxManifoldPressureInHg": 44, "boostLimitSeconds": 300,
              "coolantMaxC": 135, "oilMaxC": 95
            }
            """);

        Assert.NotNull(d.EngineUnits[0].Gearbox);
        var model = new EngineModel(d.EngineUnits[0]);
        model.Step(1.0, 0.85, 0.5, Isa.Sample(0.0), 1.0, 100.0);

        // At sea level the 2000 hp (lower) gear is used, not the 1000 hp single curve.
        Assert.Equal(2000.0 * Hp, model.PowerWatts, 1e-6);
    }

    // --- multi-engine -----------------------------------------------------------

    [Fact]
    public void MultiEngine_SumsTheGearboxPowerPerEngine()
    {
        string json =
            """
            {
              "id": "twin-geared", "displayName": "Twin geared",
              "wingAreaM2": 22.5, "wingSpanM": 11.2, "meanChordM": 2,
              "emptyMassKg": 3000, "fuelMassKg": 400,
              "ixxKgM2": 1200, "iyyKgM2": 2200, "izzKgM2": 3200,
              "alphaStallDeg": 16, "stallBlendDeg": 3,
              "maxStaticThrustN": 8000,
              "superchargerGears": [
                { "ratedPowerHp": 2000, "fullThrottleHeightM": 0, "decayExponent": 1 },
                { "ratedPowerHp": 1500, "fullThrottleHeightM": 8000, "decayExponent": 1 }
              ],
              "propellerEfficiency": 0.85, "fuelBurnKgPerSecondAtFullThrottle": 0.05,
              "idleRpm": 600, "maxRpm": 3000, "rpmLagSeconds": 1,
              "maxManifoldPressureInHg": 44, "boostLimitSeconds": 300,
              "coolantMaxC": 135, "oilMaxC": 95,
              "engines": [
                { "id": "left", "positionM": [0, -2, 0] },
                { "id": "right", "positionM": [0, 2, 0] }
              ]
            }
            """;
        AircraftDefinition d = AircraftLoader.Parse(json);
        var sim = new AircraftSimulator(
            d, AircraftState.CreateAirborne(d, 0.0, 100.0));

        sim.Step(new Controls(Throttle: 1.0, GearDown: 0.0, Mixture: 0.85), Dt);

        // Both engines at sea level use the 2000 hp lower gear.
        Assert.Equal(2000.0 * Hp, sim.EnginePowerWattsAt(0), 1e-6);
        Assert.Equal(2000.0 * Hp, sim.EnginePowerWattsAt(1), 1e-6);
        Assert.Equal(2.0 * 2000.0 * Hp, sim.TotalEnginePowerWatts, 1e-6);
    }

    [Fact]
    public void MultiEngine_PerEngineGearOverride()
    {
        string json =
            """
            {
              "id": "twin-mixed", "displayName": "Twin mixed",
              "wingAreaM2": 22.5, "wingSpanM": 11.2, "meanChordM": 2,
              "emptyMassKg": 3000, "fuelMassKg": 400,
              "ixxKgM2": 1200, "iyyKgM2": 2200, "izzKgM2": 3200,
              "alphaStallDeg": 16, "stallBlendDeg": 3,
              "maxStaticThrustN": 8000,
              "superchargerGears": [
                { "ratedPowerHp": 2000, "fullThrottleHeightM": 0, "decayExponent": 1 }
              ],
              "propellerEfficiency": 0.85, "fuelBurnKgPerSecondAtFullThrottle": 0.05,
              "idleRpm": 600, "maxRpm": 3000, "rpmLagSeconds": 1,
              "maxManifoldPressureInHg": 44, "boostLimitSeconds": 300,
              "coolantMaxC": 135, "oilMaxC": 95,
              "engines": [
                { "id": "left", "positionM": [0, -2, 0] },
                {
                  "id": "right", "positionM": [0, 2, 0],
                  "superchargerGears": [
                    { "ratedPowerHp": 1200, "fullThrottleHeightM": 0, "decayExponent": 1 }
                  ]
                }
              ]
            }
            """;
        AircraftDefinition d = AircraftLoader.Parse(json);
        var sim = new AircraftSimulator(
            d, AircraftState.CreateAirborne(d, 0.0, 100.0));

        sim.Step(new Controls(Throttle: 1.0, GearDown: 0.0, Mixture: 0.85), Dt);

        Assert.Equal(2000.0 * Hp, sim.EnginePowerWattsAt(0), 1e-6);
        Assert.Equal(1200.0 * Hp, sim.EnginePowerWattsAt(1), 1e-6);
    }

    // --- determinism / allocation ----------------------------------------------

    [Fact]
    public void GearboxPower_DoesNotAllocate()
    {
        var box = new SuperchargerGearbox(GriffonGears());
        double sigma = Isa.Sample(5000.0).DensityRatio;

        for (int i = 0; i < 1000; i++)
        {
            box.PowerWattsAt(1000.0 + i, sigma);
        }

        long allocated = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 100_000; i++)
            {
                box.PowerWattsAt(1000.0 + (i % 5000), sigma);
            }
        });

        Assert.Equal(0, allocated);
    }
}