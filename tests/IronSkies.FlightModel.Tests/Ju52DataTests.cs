using IronSkies.FlightModel.Aero;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Propulsion;
using Xunit.Abstractions;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Data checks for the three-engine Ju 52/3m g4e/g7e. Targets are public Ju 52
/// performance anchors; the aero table is an engineering estimate (see
/// validation.md), so these are regression bands around the measured data-model
/// result.
/// </summary>
public sealed class Ju52DataTests(ITestOutputHelper output)
{
    private const double Dt = 1.0 / 240.0;
    private const double TestMassKg = 8_500.0;
    private const double KmhPerMs = 3.6;

    private static AircraftDefinition Load() =>
        AircraftLoader.LoadFromDirectory(
            Path.Combine(AppContext.BaseDirectory, "aircraft", "ju52-3m"));

    [Fact]
    public void Definition_HasThreeBmw132EnginesCentreLeftRight()
    {
        AircraftDefinition d = Load();

        Assert.Equal(3, d.EngineCount);
        Assert.Equal("centre", d.EngineUnits[0].Id);
        Assert.Equal("left", d.EngineUnits[1].Id);
        Assert.Equal("right", d.EngineUnits[2].Id);
        Assert.Equal(0.0, d.EngineUnits[0].PositionBody.Y, 0.01);
        Assert.Equal(-3.95, d.EngineUnits[1].PositionBody.Y, 0.01);
        Assert.Equal(3.95, d.EngineUnits[2].PositionBody.Y, 0.01);
        Assert.Equal(4.98, d.EngineUnits[0].PositionBody.X, 0.01);
        Assert.Equal(3.05, d.EngineUnits[1].PositionBody.X, 0.01);
        Assert.Equal(EngineRotation.Clockwise, d.EngineUnits[0].Rotation);
        Assert.Equal(EngineRotation.Clockwise, d.EngineUnits[1].Rotation);
        Assert.Equal(EngineRotation.Clockwise, d.EngineUnits[2].Rotation);
        // Outboard engines toed out about 6 deg (period installation) so a live
        // engine pulls away from a dead one: left -Y, right +Y.
        Assert.True(d.EngineUnits[1].ThrustAxisBody.Y < -0.10);
        Assert.True(d.EngineUnits[2].ThrustAxisBody.Y > 0.10);
    }

    [Fact]
    public void TakeoffPower_ProducesLessThanOneThirdWeightInStaticForwardThrust()
    {
        AircraftDefinition d = Load();
        AtmosphereSample atmosphere = Isa.Sample(0.0);
        double forwardThrust = 0.0;
        foreach (EngineDefinition engine in d.EngineUnits)
        {
            var model = new EngineModel(engine);
            model.Step(1.0, 0.85, 0.0, atmosphere, Dt, d.FuelMassKg);
            forwardThrust += model.ThrustN(0.0, atmosphere) * engine.ThrustAxisBody.X;
        }

        double thrustToWeight = forwardThrust / (TestMassKg * Isa.Gravity);
        output.WriteLine($"Static forward thrust: {forwardThrust:F0} N ({thrustToWeight:F3} of weight)");
        Assert.InRange(thrustToWeight, 0.25, 1.0 / 3.0);
    }

    [Fact]
    public void MaxLevelSpeed_AtSeaLevel_IsWithinThreePercentOf290Kmh()
    {
        double speed = EquilibriumSpeed(Load(), 0.0) * KmhPerMs;
        output.WriteLine($"Sea-level speed: {speed:F1} km/h");
        Assert.InRange(speed, 290.0 * 0.97, 290.0 * 1.03);
    }

    [Fact]
    public void MaxLevelSpeed_At900Metres_IsWithinThreePercentOf276Point8Kmh()
    {
        double speed = EquilibriumSpeed(Load(), 900.0) * KmhPerMs;
        output.WriteLine($"900 m speed: {speed:F1} km/h");
        Assert.InRange(speed, 276.8 * 0.97, 276.8 * 1.03);
    }

    [Fact]
    public void InitialClimb_At75MetresPerSecond_IsWithinFivePercentOf3Point3()
    {
        double climb = ClimbRate(Load(), 0.0, 75.0);
        output.WriteLine($"Climb: {climb:F3} m/s");
        Assert.InRange(climb, 3.30 * 0.95, 3.30 * 1.05);
    }

    [Fact]
    public void CleanStall_At8500Kg_IsInsideThePublished105To117KmhBand()
    {
        AircraftDefinition d = Load();
        double stall = StallSpeedKmh(d, MaxCl(d, 0.0), TestMassKg);
        output.WriteLine($"Clean stall: {stall:F1} km/h");
        Assert.InRange(stall, 105.0 * 0.95, 117.0 * 1.05);
    }

    [Fact]
    public void TakeoffFlapStall_At8500Kg_IsWithinFivePercentOf100Kmh()
    {
        AircraftDefinition d = Load();
        double stall = StallSpeedKmh(d, MaxCl(d, d.Takeoff.Flaps), TestMassKg);
        output.WriteLine($"Take-off flap stall: {stall:F1} km/h");
        Assert.InRange(stall, 95.0, 105.0);
        Assert.True(d.Takeoff.RotateSpeedMs * KmhPerMs > stall);
    }

    [Fact]
    public void OneEngineOut_RemainsFiniteWithBoundedDrift()
    {
        AircraftDefinition d = Load();
        var state = AircraftState.CreateAirborne(d, 1000.0, 70.0, 0.0);
        state.MassKg = TestMassKg;
        var sim = new AircraftSimulator(d, state);
        sim.SetGearAndFlaps(0.0, 0.0);
        sim.SetEngineFailed(1, true);
        sim.SetEngineFeathered(1, true);

        double trimElevator;
        double trimAileron;
        double maxAltitudeError = 0.0;
        for (int i = 0; i < 20 * 240; i++)
        {
            Quat q = sim.State.Orientation;
            Vec3 right = q.Rotate(Vec3.UnitY);
            double bank = System.Math.Asin(System.Math.Clamp(right.Z, -1.0, 1.0));
            double rollRate = sim.State.AngularVelocityBody.X;
            double vz = sim.State.VelocityEnu.Z;
            double altitudeError = sim.State.AltitudeMeters - 1000.0;
            Vec3 forwardNow = q.Rotate(Vec3.UnitX);
            double headingNow = System.Math.Atan2(forwardNow.X, forwardNow.Y);
            double yawRate = sim.State.AngularVelocityBody.Z;
            trimElevator = System.Math.Clamp(-(altitudeError * 0.005 + vz * 0.040), -0.25, 0.25);
            trimAileron = System.Math.Clamp(-bank * 0.6 - rollRate * 0.4, -0.35, 0.35);
            double rudder = System.Math.Clamp(-headingNow * 1.2 - yawRate * 0.4, -1.0, 1.0);
            sim.Step(new Controls(
                Throttle: 1.0, GearDown: 0.0, Mixture: 0.85, Rudder: rudder,
                TrimElevator: trimElevator, TrimAileron: trimAileron), Dt);
            maxAltitudeError = System.Math.Max(
                maxAltitudeError, System.Math.Abs(sim.State.AltitudeMeters - 1000.0));
        }

        Vec3 forward = sim.State.Orientation.Rotate(Vec3.UnitX);
        double headingDeg = System.Math.Atan2(forward.X, forward.Y) * 180.0 / System.Math.PI;

        Assert.True(sim.State.IsFinite);
        Assert.True(sim.EngineFeatheredAt(1));
        // One of three engines out at 8,500 kg: the aircraft should be able to
        // hold roughly level; the published single-engine ceiling is 3,000 m.
        Assert.InRange(maxAltitudeError, 0.0, 200.0);
        Assert.InRange(headingDeg, -15.0, 15.0);
    }

    private static double EquilibriumSpeed(AircraftDefinition d, double altitudeMeters)
    {
        AtmosphereSample atm = Isa.Sample(altitudeMeters);
        double weight = TestMassKg * Isa.Gravity;
        double power = TotalPowerWatts(d, altitudeMeters);
        double thrustCap = TotalStaticThrust(d);
        double lo = 30.0;
        double hi = 180.0;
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

    private static double ClimbRate(AircraftDefinition d, double altitudeMeters, double speedMs)
    {
        AtmosphereSample atm = Isa.Sample(altitudeMeters);
        double weight = TestMassKg * Isa.Gravity;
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

    private static double MaxCl(AircraftDefinition d, double flaps)
    {
        AeroTable table = d.Table!;
        double max = double.MinValue;
        for (double alpha = table.MinAlphaRad; alpha <= table.MaxAlphaRad; alpha += 0.001)
        {
            max = System.Math.Max(max, AeroModel.LiftCoefficient(d, alpha, 0.0, flaps));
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
