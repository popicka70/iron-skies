using IronSkies.FlightModel.Aero;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Propulsion;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Optional propeller efficiency schedule <c>η(J)</c> (spec 0012): linear interpolation and
/// clamping, the smooth blend into the static-thrust cap at low speed, the absent-key path
/// (constant efficiency, byte-identical) and the per-engine (multi-engine) use.
/// </summary>
public sealed class PropellerEfficiencyTests
{
    private const double Dt = 1.0 / 240.0;
    private const double Hp = EnginePowerTable.WattsPerHorsepower;

    private static EngineDefinition Engine(
        double maxStaticThrustN, double maxRpm, double diameterM,
        PropellerEfficiencySchedule? schedule, double efficiency = 0.85)
    {
        return new EngineDefinition
        {
            Id = "test",
            PositionBody = Vec3.Zero,
            ThrustAxisBody = Vec3.UnitX,
            MaxStaticThrustN = maxStaticThrustN,
            MaxRpm = maxRpm,
            IdleRpm = 600.0,
            RpmLagSeconds = 1.0,
            PropellerDiameterM = diameterM,
            PropellerEfficiency = efficiency,
            PropellerEfficiencySchedule = schedule,
            EnginePower = new EnginePowerTable(new[] { 0.0, 10000.0 }, new[] { 1000.0, 1000.0 }),
            FuelBurnKgPerSecondAtFullThrottle = 0.05,
        };
    }

    private static EngineModel Stepped(EngineDefinition config)
    {
        var model = new EngineModel(config);
        model.Step(1.0, 0.85, 0.5, Isa.Sample(0.0), 1.0, 100.0);
        return model;
    }

    // --- interpolation ---------------------------------------------------------

    [Fact]
    public void EfficiencyAt_InterpolatesLinearlyAndClampsOutsideTheTable()
    {
        var s = new PropellerEfficiencySchedule(
            new[] { 0.0, 0.5, 1.0 }, new[] { 0.10, 0.60, 0.90 });

        Assert.Equal(0.10, s.EfficiencyAt(0.0), 1e-12);
        Assert.Equal(0.60, s.EfficiencyAt(0.5), 1e-12);
        Assert.Equal(0.90, s.EfficiencyAt(1.0), 1e-12);
        // Midpoint is the mean of the two nodes.
        Assert.Equal(0.35, s.EfficiencyAt(0.25), 1e-12);
        Assert.Equal(0.75, s.EfficiencyAt(0.75), 1e-12);
        // Clamped below the first and above the last node.
        Assert.Equal(0.10, s.EfficiencyAt(-1.0), 1e-12);
        Assert.Equal(0.90, s.EfficiencyAt(5.0), 1e-12);
    }

    [Fact]
    public void Schedule_RejectsNonIncreasingJAndEfficiencyOutsideUnitInterval()
    {
        Assert.Throws<ArgumentException>(() =>
            new PropellerEfficiencySchedule(new[] { 0.0, 0.5, 0.5 }, new[] { 0.1, 0.5, 0.7 }));
        Assert.Throws<ArgumentException>(() =>
            new PropellerEfficiencySchedule(new[] { 0.0, 0.5 }, new[] { 0.1, 1.5 }));
        Assert.Throws<ArgumentException>(() =>
            new PropellerEfficiencySchedule(new[] { 0.0, 0.5 }, new[] { 0.0, 0.5 }));
    }

    // --- smooth blend into the static cap --------------------------------------

    [Fact]
    public void Thrust_BlendsSmoothlyIntoTheStaticCapAtLowSpeed()
    {
        // 1000 hp, 3000 rpm, D = 2 m -> n = 50 rev/s, J = V/100. The schedule thrust is
        // below the 20 kN cap at the test speeds, so the cap only shapes the low-speed blend.
        var s = new PropellerEfficiencySchedule(
            new[] { 0.0, 0.5, 1.0, 2.0 }, new[] { 0.10, 0.60, 0.80, 0.80 });
        EngineModel model = Stepped(Engine(20000.0, 3000.0, 2.0, s));
        AtmosphereSample atm = Isa.Sample(0.0);

        // Below the blend band the static cap is used (constant).
        Assert.Equal(20000.0, model.ThrustN(5.0, atm), 1e-6);
        Assert.Equal(20000.0, model.ThrustN(10.0, atm), 1e-6);

        // Continuous at the low edge (10 m/s): no step.
        double lo = model.ThrustN(10.0 - 1e-4, atm);
        double hi = model.ThrustN(10.0 + 1e-4, atm);
        Assert.True(System.Math.Abs(hi - lo) < 1e-2, $"low-edge step {hi - lo}");

        // Continuous at the high edge (45 m/s): no step.
        lo = model.ThrustN(45.0 - 1e-4, atm);
        hi = model.ThrustN(45.0 + 1e-4, atm);
        Assert.True(System.Math.Abs(hi - lo) < 1e-2, $"high-edge step {hi - lo}");

        // Above the blend band the schedule thrust is used unblended: eta(0.5) = 0.60 at
        // V = 50 m/s (J = 0.5), T = 0.60 * 1000 hp / 50.
        double expected = 0.60 * 1000.0 * Hp / 50.0;
        Assert.Equal(expected, model.ThrustN(50.0, atm), 1e-6);
    }

    // --- absent key = constant efficiency --------------------------------------

    [Fact]
    public void AbsentSchedule_UsesTheConstantEfficiencyExactly()
    {
        // No schedule: ThrustN must equal clamp(eta*P/V, 0, Tstatic) bit-for-bit.
        EngineModel model = Stepped(Engine(20000.0, 3000.0, 2.0, schedule: null, efficiency: 0.85));
        AtmosphereSample atm = Isa.Sample(0.0);
        double power = 1000.0 * Hp;

        foreach (double v in new[] { 10.0, 30.0, 50.0, 90.0, 160.0 })
        {
            double expected = DeterministicMath.Clamp(0.85 * power / v, 0.0, 20000.0);
            Assert.Equal(expected, model.ThrustN(v, atm), 1e-9);
        }
    }

    [Fact]
    public void Schedule_ChangesThrustOnlyWhereEtaDiffersFromTheConstant()
    {
        // A schedule that is flat at the constant 0.85 everywhere gives the same thrust as
        // the absent-key path (the schedule is a pure generalisation of the constant).
        var flat = new PropellerEfficiencySchedule(
            new[] { 0.0, 1.0, 2.0 }, new[] { 0.85, 0.85, 0.85 });
        EngineModel withSchedule = Stepped(Engine(20000.0, 3000.0, 2.0, flat, 0.85));
        EngineModel noSchedule = Stepped(Engine(20000.0, 3000.0, 2.0, null, 0.85));
        AtmosphereSample atm = Isa.Sample(0.0);

        foreach (double v in new[] { 20.0, 50.0, 90.0, 160.0 })
        {
            Assert.Equal(noSchedule.ThrustN(v, atm), withSchedule.ThrustN(v, atm), 1e-9);
        }
    }

    // --- multi-engine ----------------------------------------------------------

    [Fact]
    public void MultiEngine_EachEngineUsesItsOwnSchedule()
    {
        // Two engines: the left has a schedule (eta 0.5 at the test J), the right keeps the
        // constant 0.85. The total thrust is the sum, each from its own schedule.
        var s = new PropellerEfficiencySchedule(
            new[] { 0.0, 1.0, 2.0 }, new[] { 0.50, 0.50, 0.50 });
        string json =
            """
            {
              "id": "twin-prop", "displayName": "Twin prop",
              "wingAreaM2": 22.5, "wingSpanM": 11.2, "meanChordM": 2,
              "emptyMassKg": 3000, "fuelMassKg": 400,
              "ixxKgM2": 1200, "iyyKgM2": 2200, "izzKgM2": 3200,
              "alphaStallDeg": 16, "stallBlendDeg": 3,
              "maxStaticThrustN": 20000, "enginePowerHp": [[0, 1000], [10000, 1000]],
              "propellerEfficiency": 0.85, "fuelBurnKgPerSecondAtFullThrottle": 0.05,
              "idleRpm": 600, "maxRpm": 3000, "rpmLagSeconds": 1,
              "maxManifoldPressureInHg": 44, "boostLimitSeconds": 300,
              "coolantMaxC": 135, "oilMaxC": 95,
              "propellerDiameterM": 2.0,
              "engines": [
                { "id": "left", "positionM": [0, -2, 0], "propellerDiameterM": 2.0,
                  "propellerEfficiencySchedule": [[0, 0.5], [1, 0.5], [2, 0.5]] },
                { "id": "right", "positionM": [0, 2, 0], "propellerDiameterM": 2.0 }
              ]
            }
            """;
        AircraftDefinition d = AircraftLoader.Parse(json);

        // The left engine has its own schedule; the right inherits the aircraft constant.
        Assert.NotNull(d.EngineUnits[0].PropellerEfficiencySchedule);
        Assert.Null(d.EngineUnits[1].PropellerEfficiencySchedule);

        var sim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 0.0, 100.0));
        sim.Step(new Controls(Throttle: 1.0, GearDown: 0.0, Mixture: 0.85), Dt);

        // Step both engine models the same way and compare the per-engine thrust at 90 m/s.
        var left = new EngineModel(d.EngineUnits[0]);
        var right = new EngineModel(d.EngineUnits[1]);
        left.Step(1.0, 0.85, 0.5, Isa.Sample(0.0), 1.0, 100.0);
        right.Step(1.0, 0.85, 0.5, Isa.Sample(0.0), 1.0, 100.0);
        AtmosphereSample atm = Isa.Sample(0.0);

        double expectedLeft = 0.50 * 1000.0 * Hp / 90.0;   // schedule eta 0.5
        double expectedRight = 0.85 * 1000.0 * Hp / 90.0;  // constant 0.85
        Assert.Equal(expectedLeft, left.ThrustN(90.0, atm), 1e-6);
        Assert.Equal(expectedRight, right.ThrustN(90.0, atm), 1e-6);
        Assert.True(left.ThrustN(90.0, atm) < right.ThrustN(90.0, atm));
    }

    [Fact]
    public void Schedule_DoesNotAllocatePerStep()
    {
        var s = new PropellerEfficiencySchedule(
            new[] { 0.0, 0.5, 1.0, 2.0 }, new[] { 0.10, 0.60, 0.80, 0.80 });
        EngineModel model = Stepped(Engine(20000.0, 3000.0, 2.0, s));
        AtmosphereSample atm = Isa.Sample(0.0);

        for (int i = 0; i < 1000; i++)
        {
            model.ThrustN(20.0 + i, atm);
        }

        long allocated = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 100_000; i++)
            {
                model.ThrustN(20.0 + (i % 200), atm);
            }
        });

        Assert.Equal(0, allocated);
    }
}