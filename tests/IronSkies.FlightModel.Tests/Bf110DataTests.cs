using IronSkies.FlightModel.Aero;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using Xunit.Abstractions;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Data checks for the two-engine Bf 110 G-4/R6. Targets are public G-4
/// performance anchors (see game/assets/aircraft/bf110-g4/validation.md); the aero
/// table is an engineering estimate, so these are regression bands around the
/// measured data-model result, not flight-test claims.
/// </summary>
public sealed class Bf110DataTests
{
    private readonly ITestOutputHelper _output;

    public Bf110DataTests(ITestOutputHelper output) => _output = output;

    private const double Dt = 1.0 / 240.0;
    private const double TestMassKg = 8_400.0;   // empty + fuel, shipped data set
    private const double ClimbMassKg = 9_390.0;  // published G-4 operational weight
    private const double KmhPerMs = 3.6;

    private static AircraftDefinition Load() =>
        AircraftLoader.LoadFromDirectory(
            Path.Combine(AppContext.BaseDirectory, "aircraft", "bf110-g4"));

    [Fact]
    public void Definition_HasTwoDb605EnginesOnTheNacelles()
    {
        AircraftDefinition d = Load();

        Assert.Equal(2, d.EngineCount);
        Assert.Equal("left", d.EngineUnits[0].Id);
        Assert.Equal("right", d.EngineUnits[1].Id);
        Assert.Equal(-2.42, d.EngineUnits[0].PositionBody.Y, 0.01);
        Assert.Equal(2.42, d.EngineUnits[1].PositionBody.Y, 0.01);
        Assert.Equal(3.10, d.EngineUnits[0].PositionBody.X, 0.01);
        Assert.Equal(EngineRotation.Clockwise, d.EngineUnits[0].Rotation);
        Assert.Equal(EngineRotation.Clockwise, d.EngineUnits[1].Rotation);
        Assert.Equal(16.27, d.WingSpanM, 0.01);
        Assert.Equal(38.4, d.WingAreaM2, 0.01);
        Assert.Equal(4, d.Weapons.Length);
        Assert.Equal(3, d.GearLegs.Length);
    }

    [Fact]
    public void RearGunner_LoadsTheMg81ZMount()
    {
        GunMountDefinition[] mounts = GunnerLoader.LoadFromDirectory(
            Path.Combine(AppContext.BaseDirectory, "aircraft", "bf110-g4"));

        GunMountDefinition rear = Assert.Single(mounts);
        Assert.Equal("rear", rear.Name);
        Assert.Equal(2, rear.GunCount);
        Assert.Equal("MG 81Z", rear.Gun.Name);
        // ADR-0057 / Spec 0106: 850 rounds per barrel (1,700 total across 2 barrels), GSL-K 81Z +-70 deg [110, 250].
        Assert.Equal(850, rear.Gun.Ammo);
        Assert.Equal(110.0, rear.AzimuthMinDeg, 0.1);
        Assert.Equal(250.0, rear.AzimuthMaxDeg, 0.1);
    }

    [Fact]
    public void MaxLevelSpeed_At7000Metres_IsWithinThreePercentOf525Kmh()
    {
        double speed = EquilibriumSpeed(Load(), TestMassKg, 7000.0) * KmhPerMs;
        Assert.InRange(speed, 525.0 * 0.97, 525.0 * 1.03);
    }

    [Fact]
    public void MaxLevelSpeed_AtSeaLevel_IsWithinThreePercentOf490Kmh()
    {
        double speed = EquilibriumSpeed(Load(), TestMassKg, 0.0) * KmhPerMs;
        Assert.InRange(speed, 490.0 * 0.97, 490.0 * 1.03);
    }

    [Fact]
    public void InitialClimb_IsWithinFivePercentOfElevenMetresPerSecond()
    {
        double climb = ClimbRate(Load(), ClimbMassKg, 0.0, 85.0);
        Assert.InRange(climb, 11.0 * 0.95, 11.0 * 1.05);
    }

    [Fact]
    public void ClimbAt3000Metres_IsWithinFivePercentOfNinePointFive()
    {
        double climb = ClimbRate(Load(), ClimbMassKg, 3000.0, 95.0);
        Assert.InRange(climb, 9.5 * 0.95, 9.5 * 1.05);
    }

    [Fact]
    public void ClimbAt6000Metres_IsWithinFivePercentOfSixMetresPerSecond()
    {
        double climb = ClimbRate(Load(), ClimbMassKg, 6000.0, 110.0);
        Assert.InRange(climb, 6.0 * 0.95, 6.0 * 1.05);
    }

    [Fact]
    public void CleanStall_At8400Kg_IsWithinFivePercentOf175Kmh()
    {
        AircraftDefinition d = Load();
        double stall = StallSpeedKmh(d, MaxCl(d.Table!), TestMassKg);
        Assert.InRange(stall, 175.0 * 0.95, 175.0 * 1.05);
    }

    [Fact]
    public void OneEngineOut_HoldsLevelFlightWithRudderTrim()
    {
        AircraftDefinition d = Load();
        var state = AircraftState.CreateAirborne(d, 2000.0, 95.0, 0.0);
        state.MassKg = TestMassKg;
        var sim = new AircraftSimulator(d, state);
        sim.SetGearAndFlaps(0.0, 0.0);
        sim.SetEngineFailed(1, true);
        sim.SetEngineFeathered(1, true);

        double trimElevator = 0.0;
        double trimAileron = 0.0;
        const double rudderTrim = -0.422;
        double maxAltitudeError = 0.0;
        for (int i = 0; i < 20 * 240; i++)
        {
            Quat q = sim.State.Orientation;
            Vec3 right = q.Rotate(Vec3.UnitY);
            double bank = System.Math.Asin(System.Math.Clamp(right.Z, -1.0, 1.0));
            double rollRate = sim.State.AngularVelocityBody.X;
            double vz = sim.State.VelocityEnu.Z;
            double altitudeError = sim.State.AltitudeMeters - 2000.0;
            trimElevator = System.Math.Clamp(-(altitudeError * 0.010 + vz * 0.080), -0.25, 0.25);
            trimAileron = System.Math.Clamp(-bank * 0.8 - rollRate * 0.5, -0.35, 0.35);
            sim.Step(new Controls(
                Throttle: 1.0, GearDown: 0.0, Mixture: 0.85,
                TrimElevator: trimElevator, TrimAileron: trimAileron,
                TrimRudder: rudderTrim), Dt);
            maxAltitudeError = System.Math.Max(
                maxAltitudeError, System.Math.Abs(sim.State.AltitudeMeters - 2000.0));
        }

        Vec3 forward = sim.State.Orientation.Rotate(Vec3.UnitX);
        double headingDeg = System.Math.Atan2(forward.X, forward.Y) * 180.0 / System.Math.PI;

        _output.WriteLine($"one-engine-out: heading {headingDeg:F2} deg, max altitude error {maxAltitudeError:F1} m");
        Assert.True(sim.State.IsFinite);
        Assert.True(sim.EngineFeatheredAt(1));
        Assert.InRange(maxAltitudeError, 0.0, 30.0);
        Assert.InRange(headingDeg, -3.0, 3.0);
    }

    private static double EquilibriumSpeed(AircraftDefinition d, double massKg,
        double altitudeMeters)
    {
        AtmosphereSample atm = Isa.Sample(altitudeMeters);
        double weight = massKg * Isa.Gravity;
        double power = TotalPowerWatts(d, altitudeMeters);
        double thrustCap = TotalStaticThrust(d);
        double lo = 30.0;
        double hi = 260.0;
        for (int i = 0; i < 100; i++)
        {
            double v = 0.5 * (lo + hi);
            double qbar = 0.5 * atm.DensityKgM3 * v * v;
            double cl = weight / (qbar * d.WingAreaM2);
            double alpha = AlphaForLift(d.Table!, cl);
            double drag = qbar * d.WingAreaM2 * d.Table!.CdAt(alpha);
            double thrust = DeterministicMath.Clamp(power / v, 0.0, thrustCap);
            if (thrust > drag)
            {
                lo = v;
            }
            else
            {
                hi = v;
            }
        }

        return 0.5 * (lo + hi);
    }

    private static double ClimbRate(AircraftDefinition d, double massKg,
        double altitudeMeters, double speedMs)
    {
        AtmosphereSample atm = Isa.Sample(altitudeMeters);
        double weight = massKg * Isa.Gravity;
        double qbar = 0.5 * atm.DensityKgM3 * speedMs * speedMs;
        double cl = weight / (qbar * d.WingAreaM2);
        double alpha = AlphaForLift(d.Table!, cl);
        double drag = qbar * d.WingAreaM2 * d.Table!.CdAt(alpha);
        double thrust = DeterministicMath.Clamp(
            TotalPowerWatts(d, altitudeMeters) / speedMs, 0.0, TotalStaticThrust(d));
        return (thrust - drag) * speedMs / weight;
    }

    private static double TotalPowerWatts(AircraftDefinition d, double altitudeMeters)
    {
        double power = 0.0;
        foreach (EngineDefinition engine in d.EngineUnits)
        {
            power += (engine.EnginePower?.PowerWattsAt(altitudeMeters) ?? 0.0)
                * engine.PropellerEfficiency;
        }

        return power;
    }

    private static double TotalStaticThrust(AircraftDefinition d)
    {
        double thrust = 0.0;
        foreach (EngineDefinition engine in d.EngineUnits)
        {
            thrust += engine.MaxStaticThrustN;
        }

        return thrust;
    }

    private static double StallSpeedKmh(AircraftDefinition d, double clMax, double massKg) =>
        DeterministicMath.Sqrt(
            2.0 * massKg * Isa.Gravity
            / (Isa.SeaLevelDensityKgM3 * d.WingAreaM2 * clMax)) * KmhPerMs;

    private static double MaxCl(AeroTable table)
    {
        double max = double.MinValue;
        for (double alpha = table.MinAlphaRad; alpha <= table.MaxAlphaRad; alpha += 0.001)
        {
            max = System.Math.Max(max, table.ClAt(alpha));
        }

        return max;
    }

    private static double AlphaForLift(AeroTable table, double cl)
    {
        double lo = -0.20;
        double hi = 0.28;
        for (int i = 0; i < 70; i++)
        {
            double mid = 0.5 * (lo + hi);
            if (table.ClAt(mid) < cl)
            {
                lo = mid;
            }
            else
            {
                hi = mid;
            }
        }

        return 0.5 * (lo + hi);
    }
}
