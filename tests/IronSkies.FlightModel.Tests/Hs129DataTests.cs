using IronSkies.FlightModel.Aero;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Data and multi-engine flight-envelope verification for the Henschel Hs 129 B-2 ("Panzerknacker"):
/// twin counter-rotating Gnome-Rhone 14M-4/5 14-cylinder radials, heavy armoured cockpit tub,
/// ventral 30 mm MK 103 + 2x 20 mm MG 151/20 + 2x 7.92 mm MG 17 nose armament, and fixed tailwheel.
/// </summary>
public sealed class Hs129DataTests
{
    private const double Dt = 1.0 / 240.0;
    private const double TestMassKg = 5_110.0;
    private const double KmhPerMs = 3.6;

    private static string Dir() =>
        Path.Combine(AppContext.BaseDirectory, "aircraft", "hs129");

    private static AircraftDefinition Load() => AircraftLoader.LoadFromDirectory(Dir());

    [Fact]
    public void Definition_HasCounterRotatingGnomeRhone14M_ArmamentAndFixedTailwheel()
    {
        AircraftDefinition d = Load();

        Assert.Equal("hs129", d.Id);
        Assert.Equal("Henschel Hs 129 B-2", d.DisplayName);
        Assert.Equal(2, d.EngineCount);
        Assert.Equal("left", d.EngineUnits[0].Id);
        Assert.Equal("right", d.EngineUnits[1].Id);
        Assert.Equal(-1.855, d.EngineUnits[0].PositionBody.Y, 0.02);
        Assert.Equal(1.855, d.EngineUnits[1].PositionBody.Y, 0.02);
        Assert.Equal(2.231, d.EngineUnits[0].PositionBody.X, 0.02);
        Assert.Equal(EngineRotation.Clockwise, d.EngineUnits[0].Rotation);
        Assert.Equal(EngineRotation.CounterClockwise, d.EngineUnits[1].Rotation);
        Assert.Equal(2.60, d.EngineUnits[0].PropellerDiameterM, 0.02);
        Assert.Equal(14.20, d.WingSpanM, 0.05);
        Assert.Equal(29.0, d.WingAreaM2, 0.10);
        Assert.Equal(4020.0, d.EmptyMassKg, 1.0);
        Assert.Equal(460.0, d.FuelMassKg, 1.0);
        Assert.Equal(5110.0, d.MassKg, 1.0);
        Assert.True(d.StructuralHealth >= 1900.0, $"Expected heavy armour health >= 1900, got {d.StructuralHealth}");

        // Retractable main gear + fixed visual tailwheel (GalleryShowcaseModel.HasFixedTailwheel)
        Assert.Equal(3, d.GearLegs.Length);
        Assert.True(d.GearLegs[0].Retractable);
        Assert.True(d.GearLegs[1].Retractable);
        Assert.True(d.HasRetractableGear);

        // 1x 30 mm MK 103 + 2x 20 mm MG 151/20 + 2x 7.92 mm MG 17
        Assert.Equal(5, d.Weapons.Length);
        Assert.Contains(d.Weapons, w => w.BeltId == "lw-mk103-heavy" && w.Ammo == 100);
        Assert.Equal(2, d.Weapons.Count(w => w.BeltId == "lw-mg151-mgeschoss" && w.Ammo == 250));
        Assert.Equal(2, d.Weapons.Count(w => w.BeltId == "lw-mg17-fighter" && w.Ammo == 1000));
        Assert.All(d.Weapons, w => Assert.False(w.Synchronized));
    }

    [Fact]
    public void Hs129_IsSingleSeatWithReflectorSightAndEasternFrontLoadouts()
    {
        string dir = Dir();

        BombingSpec? spec = BombingSpecLoader.LoadFromDirectory(dir);
        Assert.NotNull(spec);
        Assert.Equal(BombsightKind.ReflectorDive, spec!.Sight);
        Assert.Equal("revi-c12d", spec.SightVariantId);
        Assert.Null(spec.BombBay);
        Assert.Null(spec.DiveBrakes);

        LoadoutDefinition[] loadouts = LoadoutLoader.LoadFromDirectory(dir);
        Assert.Contains(loadouts, l => l.Name == "4x-sc50");
        Assert.Contains(loadouts, l => l.Name == "4x-sd50");
        Assert.Contains(loadouts, l => l.Name == "2x-ab250");

        // Single-seat: no defensive gunner mounts
        Assert.Empty(GunnerLoader.LoadFromDirectory(dir));
    }

    [Fact]
    public void MaxLevelSpeed_AtSeaLevel_IsWithinThreePercentOf340Kmh()
    {
        double speed = EquilibriumSpeed(Load(), 0.0) * KmhPerMs;
        Assert.InRange(speed, 340.0 * 0.97, 340.0 * 1.03);
    }

    [Fact]
    public void MaxLevelSpeed_At3830Metres_IsWithinThreePercentOf407Kmh()
    {
        double speed = EquilibriumSpeed(Load(), 3830.0) * KmhPerMs;
        Assert.InRange(speed, 407.0 * 0.97, 407.0 * 1.03);
    }

    [Fact]
    public void InitialClimbRate_AtSeaLevel_IsWithinFivePercentOf8_1Ms()
    {
        AircraftDefinition d = Load();
        double bestClimb = 0.0;
        for (double v = 48.0; v <= 85.0; v += 1.0)
        {
            double roc = ClimbRate(d, 0.0, v, powerFraction: 1.0, propEfficiency: 0.78, radiatorOpen: 0.5);
            bestClimb = System.Math.Max(bestClimb, roc);
        }

        Assert.InRange(bestClimb, 8.1 * 0.95, 8.1 * 1.05);
    }

    [Fact]
    public void CleanStall_At5110Kg_IsWithinFivePercentOf145Kmh()
    {
        AircraftDefinition d = Load();
        double stall = StallSpeedKmh(d, MaxCl(d.Table!), TestMassKg);
        Assert.InRange(stall, 145.0 * 0.95, 145.0 * 1.05);
    }

    [Fact]
    public void OneEngineOut_HoldsLevelFlightWithBoundedHeadingDrift()
    {
        AircraftDefinition d = Load();
        var state = AircraftState.CreateAirborne(d, 2000.0, 78.0, 0.0);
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
            trimElevator = System.Math.Clamp(-(altitudeError * 0.012 + vz * 0.090), -0.35, 0.35);
            // right.Z > 0 means banked left (roll right / +aileron to level wings).
            trimAileron = System.Math.Clamp(bank * 1.4 - rollRate * 0.6, -0.60, 0.60);
            // Positive TrimRudder yaws right (+hdgErr); negative TrimRudder yaws left (-hdgErr).
            trimRudder = System.Math.Clamp(-0.42 - hdgErr * 3.0 - hdgInt * 1.8 - yawRate * 1.2, -1.0, 0.35);
            sim.Step(new Controls(
                Throttle: 1.0, GearDown: 0.0, Mixture: 0.85,
                Rudder: System.Math.Clamp(-0.18 - hdgErr * 1.2 - yawRate * 0.5, -0.55, 0.20),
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
        double hi = 220.0;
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
