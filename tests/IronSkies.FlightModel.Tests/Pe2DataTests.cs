using IronSkies.FlightModel.Aero;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Data and multi-engine flight-envelope verification for the Petlyakov Pe-2FT
/// (2× Klimov VK-105PF liquid-cooled V-12 engines, dive brakes, internal bomb bay,
/// forward nose guns, and 4 defensive gunner mounts).
/// </summary>
public sealed class Pe2DataTests
{
    private const double Dt = 1.0 / 240.0;
    private const double TestMassKg = 7_700.0;
    private const double KmhPerMs = 3.6;

    private static string Dir() =>
        Path.Combine(AppContext.BaseDirectory, "aircraft", "pe2");

    private static AircraftDefinition Load() => AircraftLoader.LoadFromDirectory(Dir());

    [Fact]
    public void Definition_HasTwoKlimovVk105PfEnginesOnMeasuredNacelleAxes()
    {
        AircraftDefinition d = Load();

        Assert.Equal("pe2", d.Id);
        Assert.Equal("Petlyakov Pe-2FT", d.DisplayName);
        Assert.Equal(2, d.EngineCount);
        Assert.Equal("left", d.EngineUnits[0].Id);
        Assert.Equal("right", d.EngineUnits[1].Id);
        Assert.Equal(-2.28, d.EngineUnits[0].PositionBody.Y, 0.02);
        Assert.Equal(2.28, d.EngineUnits[1].PositionBody.Y, 0.02);
        Assert.Equal(3.355, d.EngineUnits[0].PositionBody.X, 0.02);
        Assert.Equal(EngineRotation.Clockwise, d.EngineUnits[0].Rotation);
        Assert.Equal(EngineRotation.Clockwise, d.EngineUnits[1].Rotation);
        Assert.Equal(17.16, d.WingSpanM, 0.05);
        Assert.Equal(40.5, d.WingAreaM2, 0.10);
        Assert.Equal(5870.0, d.EmptyMassKg, 1.0);
        Assert.Equal(1086.0, d.FuelMassKg, 1.0);
        Assert.Equal(7700.0, d.MassKg, 1.0);
        Assert.Equal(2, d.Weapons.Length);
    }

    [Fact]
    public void Pe2_HasHistoricalDiveBrakesBombBayLoadoutsAndGunners()
    {
        string dir = Dir();

        BombingSpec? spec = BombingSpecLoader.LoadFromDirectory(dir);
        Assert.NotNull(spec);
        Assert.NotNull(spec!.BombBay);
        Assert.True(spec.BombBay!.HasBay);
        Assert.Equal(BombBayStyle.Clamshell, spec.BombBay.Style);
        Assert.NotNull(spec.DiveBrakes);
        Assert.True(spec.DiveBrakes!.Cd0Increment >= 0.05);
        Assert.False(spec.DiveBrakes.HasAutoPullout);

        LoadoutDefinition[] loadouts = LoadoutLoader.LoadFromDirectory(dir);
        Assert.Contains(loadouts, l => l.Name == "4x-fab100");
        Assert.Contains(loadouts, l => l.Name == "4x-fab250sv");
        Assert.Contains(loadouts, l => l.Name == "2x-fab500sv+2x-fab100");

        GunMountDefinition[] mounts = GunnerLoader.LoadFromDirectory(dir);
        Assert.Equal(4, mounts.Length);
        Assert.Contains(mounts, m => m.Name == "dorsal" && m.Gun.BeltId == "vvs-ub-127");
        Assert.Contains(mounts, m => m.Name == "ventral" && m.Gun.BeltId == "vvs-ub-127");
        Assert.Contains(mounts, m => m.Name == "beam_left" && m.Gun.BeltId == "vvs-shkas");
        Assert.Contains(mounts, m => m.Name == "beam_right" && m.Gun.BeltId == "vvs-shkas");
    }

    [Fact]
    public void MaxLevelSpeed_AtSeaLevel_IsNear440Kmh()
    {
        double speed = EquilibriumSpeed(Load(), 0.0) * KmhPerMs;
        Assert.InRange(speed, 440.0 * 0.96, 440.0 * 1.06);
    }

    [Fact]
    public void MaxLevelSpeed_At5000Metres_IsWithinHistorical540To580KmhBand()
    {
        double speed = EquilibriumSpeed(Load(), 5000.0) * KmhPerMs;
        Assert.InRange(speed, 535.0, 585.0);
    }

    [Fact]
    public void ClimbRate_NominalRadiatorsOpen_MatchesHistoricalPe2FtEnvelope()
    {
        // Pe-2FT (2x VK-105PF, 7,700 kg): historical time-to-5,000 m is ~9.5-11.5 min
        // (~7.2-8.8 m/s average) at nominal 2,600 rpm climb rating (~85% combat power,
        // radiators open, climb advance-ratio prop efficiency ~0.73).
        AircraftDefinition d = Load();
        double slNominal = ClimbRate(d, 0.0, 75.0, powerFraction: 0.85, propEfficiency: 0.73, radiatorOpen: 1.0);
        double midNominal = ClimbRate(d, 3500.0, 88.0, powerFraction: 0.85, propEfficiency: 0.73, radiatorOpen: 1.0);
        double avgClimb = 0.5 * (slNominal + midNominal);
        Assert.InRange(avgClimb, 6.8, 9.2);
        Assert.InRange(midNominal, 6.5, 9.2);
    }

    [Fact]
    public void CleanStall_At7700Kg_IsWithinFivePercentOf160Kmh()
    {
        AircraftDefinition d = Load();
        double stall = StallSpeedKmh(d, MaxCl(d.Table!), TestMassKg);
        Assert.InRange(stall, 160.0 * 0.95, 160.0 * 1.05);
    }

    [Fact]
    public void OneEngineOut_HoldsLevelFlightWithBoundedHeadingDrift()
    {
        AircraftDefinition d = Load();
        var state = AircraftState.CreateAirborne(d, 2000.0, 115.0, 0.0);
        state.MassKg = TestMassKg;
        var sim = new AircraftSimulator(d, state);
        sim.SetGearAndFlaps(0.0, 0.0);
        sim.SetEngineFailed(1, true);
        sim.SetEngineFeathered(1, true);

        double trimElevator = 0.0;
        double trimAileron = 0.0;
        double trimRudder = 0.0;
        double hdgInt = 0.0;
        double maxAltitudeError = 0.0;
        for (int i = 0; i < 20 * 240; i++)
        {
            Quat q = sim.State.Orientation;
            Vec3 right = q.Rotate(Vec3.UnitY);
            Vec3 fwd = q.Rotate(Vec3.UnitX);
            double bank = System.Math.Asin(System.Math.Clamp(right.Z, -1.0, 1.0));
            double rollRate = sim.State.AngularVelocityBody.X;
            double yawRate = sim.State.AngularVelocityBody.Z;
            double hdgErr = System.Math.Atan2(fwd.X, fwd.Y);
            hdgInt = System.Math.Clamp(hdgInt + hdgErr * Dt, -0.5, 0.5);
            double vz = sim.State.VelocityEnu.Z;
            double altitudeError = sim.State.AltitudeMeters - 2000.0;
            trimElevator = System.Math.Clamp(-(altitudeError * 0.010 + vz * 0.080), -0.25, 0.25);
            trimAileron = System.Math.Clamp(-bank * 0.9 - rollRate * 0.5, -0.35, 0.35);
            // Positive TrimRudder yaws right (+hdgErr); negative TrimRudder yaws left (-hdgErr).
            trimRudder = System.Math.Clamp(-0.28 - hdgErr * 2.5 - hdgInt * 1.2 - yawRate * 1.2, -1.0, 0.35);
            sim.Step(new Controls(
                Throttle: 1.0, GearDown: 0.0, Mixture: 0.85,
                TrimElevator: trimElevator, TrimAileron: trimAileron,
                TrimRudder: trimRudder), Dt);
            maxAltitudeError = System.Math.Max(
                maxAltitudeError, System.Math.Abs(sim.State.AltitudeMeters - 2000.0));
        }

        Vec3 forward = sim.State.Orientation.Rotate(Vec3.UnitX);
        double headingDeg = System.Math.Atan2(forward.X, forward.Y) * 180.0 / System.Math.PI;

        Assert.True(sim.State.IsFinite);
        Assert.True(sim.EngineFeatheredAt(1));
        Assert.InRange(maxAltitudeError, 0.0, 30.0);
        Assert.InRange(headingDeg, -3.0, 3.0);
    }

    private static double EquilibriumSpeed(AircraftDefinition d, double altitudeMeters)
    {
        AtmosphereSample atm = Isa.Sample(altitudeMeters);
        double weight = TestMassKg * Isa.Gravity;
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

    private static double ClimbRate(
        AircraftDefinition d,
        double altitudeMeters,
        double speedMs,
        double powerFraction = 1.0,
        double? propEfficiency = null,
        double radiatorOpen = 0.0)
    {
        AtmosphereSample atm = Isa.Sample(altitudeMeters);
        double weight = TestMassKg * Isa.Gravity;
        double qbar = 0.5 * atm.DensityKgM3 * speedMs * speedMs;
        double cl = weight / (qbar * d.WingAreaM2);
        double alpha = AlphaForLift(d.Table!, cl);
        double cd = d.Table!.CdAt(alpha) + radiatorOpen * d.CdRadiator;
        double drag = qbar * d.WingAreaM2 * cd;
        double power = 0.0;
        foreach (EngineDefinition engine in d.EngineUnits)
        {
            double eta = propEfficiency ?? engine.PropellerEfficiency;
            power += (engine.EnginePower?.PowerWattsAt(altitudeMeters) ?? 0.0) * powerFraction * eta;
        }
        double thrust = DeterministicMath.Clamp(power / speedMs, 0.0, TotalStaticThrust(d));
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
