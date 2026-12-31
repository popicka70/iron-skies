using IronSkies.FlightModel.Aero;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Math;
using IronSkies.Game;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Data, performance, Clerget 9B rotary blip-switch, in-flight stabilizer trim, brakeless gear +
/// tail skid, and single synchronized .303 Vickers Mk I checks for the Sopwith Triplane
/// (Spec 0177 / ADR-0072).
/// </summary>
public sealed class SopwithTriplaneDataTests
{
    private const double TestMassKg = 698.0;
    private const double KmhPerMs = 3.6;

    private static string Dir() =>
        Path.Combine(AppContext.BaseDirectory, "aircraft", "sopwith-triplane");

    private static AircraftDefinition Load() =>
        AircraftLoader.LoadFromDirectory(Dir());

    [Fact]
    public void Definition_IsTheWw1SopwithTriplaneWithClerget9BTrimWheelBrakelessGearAndSingleVickers()
    {
        AircraftDefinition d = Load();

        Assert.Equal("sopwith-triplane", d.Id);
        Assert.Equal(AircraftEra.Ww1, d.Era);
        Assert.Equal(1, d.EngineCount);
        Assert.Equal(8.08, d.WingSpanM, 0.02);
        Assert.Equal(21.46, d.WingAreaM2, 0.05);
        Assert.Equal(500.0, d.EmptyMassKg, 1.0);
        Assert.Equal(66.0, d.FuelMassKg, 1.0);
        Assert.Equal(698.0, d.MassKg, 1.0);
        Assert.True(d.Trim.Elevator);
        Assert.Equal(69.4, d.VneIasMs, 0.1);

        // Clerget 9B 9-cylinder clockwise rotary (130 hp, 1250 rpm, 11.4 kg*m^2 rotor inertia).
        EngineDefinition eng = d.EngineUnits[0];
        Assert.True(eng.IsRotary);
        Assert.Equal(CoolingType.AirRadial, eng.CoolingType);
        Assert.Equal(PropGovernorType.FixedPitch, eng.PropGovernorType);
        Assert.InRange(eng.PropellerInertiaKgM2, 10.0, 13.0);
        Assert.Equal(130.0 * 745.7, eng.EnginePower!.PowerWattsAt(0.0), 400.0);

        // Fixed brakeless main wheels + wooden ash tail skid; zero flaps.
        Assert.Equal(3, d.GearLegs.Length);
        Assert.All(d.GearLegs, leg => Assert.False(leg.Retractable));
        Assert.False(d.HasRetractableGear);
        Assert.Equal(0.0, d.FlapTravelSeconds, 9);
        Assert.Equal(2, d.GearLegs.Count(l => l.IsMainLeg && !l.Braked));
        Assert.Single(d.GearLegs, l => l.IsTailSkid);

        // Single synchronized .303 Vickers Mk I (500 rds, 500 rpm Sopwith-Kauper gear).
        WeaponDefinition gun = Assert.Single(d.Weapons);
        Assert.Equal("entente-303-vickers-ww1", gun.BeltId);
        Assert.Equal(500, gun.Ammo);
        Assert.InRange(gun.RoundsPerMinute, 480.0, 520.0);
        Assert.Equal(AmmoPropellantType.Cordite, d.AmmoPropellantType);
    }

    [Fact]
    public void MaxLevelSpeed_At1500Metres_IsWithinThreePercentOf188Kmh()
    {
        double speed = EquilibriumSpeed(Load(), 1500.0) * KmhPerMs;
        Assert.InRange(speed, 188.0 * 0.97, 188.0 * 1.03);
    }

    [Fact]
    public void MaxLevelSpeed_At4600Metres_IsWithinFourPercentOf169Kmh()
    {
        double speed = EquilibriumSpeed(Load(), 4600.0) * KmhPerMs;
        Assert.InRange(speed, 169.0 * 0.96, 169.0 * 1.04);
    }

    [Fact]
    public void SeaLevelClimbRate_IsWithinFivePercentOf5_4Ms()
    {
        AircraftDefinition d = Load();
        double weight = TestMassKg * Isa.Gravity;
        double power = d.EngineUnits[0].EnginePower!.PowerWattsAt(0.0) * d.EngineUnits[0].PropellerEfficiency;
        double cap = d.EngineUnits[0].MaxStaticThrustN;
        double rho = Isa.Sample(0.0).DensityKgM3;

        double bestClimbMs = 0.0;
        for (double v = 22.0; v <= 58.0; v += 0.5)
        {
            double qbar = 0.5 * rho * v * v;
            double cl = weight / (qbar * d.WingAreaM2);
            double alpha = SolveAlpha(d, cl);
            double drag = qbar * d.WingAreaM2 * (d.Table!.CdAt(alpha) + d.CdRadiator);
            double thrust = DeterministicMath.Clamp(power / v, 0.0, cap);
            double climbMs = (thrust - drag) * v / weight;
            if (climbMs > bestClimbMs) bestClimbMs = climbMs;
        }

        Assert.InRange(bestClimbMs, 5.4 * 0.95, 5.4 * 1.05);
    }

    [Fact]
    public void CleanStall_At698Kg_IsWithinFivePercentOf68Kmh()
    {
        AircraftDefinition d = Load();
        double rho = Isa.Sample(0.0).DensityKgM3;
        double clMax = 0.0;
        for (double a = 0.0; a <= 0.35; a += 0.002)
        {
            clMax = System.Math.Max(clMax, d.Table!.ClAt(a));
        }

        double stall = System.Math.Sqrt(2.0 * TestMassKg * Isa.Gravity / (rho * d.WingAreaM2 * clMax)) * KmhPerMs;
        Assert.InRange(stall, 68.0 * 0.95, 68.0 * 1.05);
    }

    [Fact]
    public void AirborneSpawnSpeed_StaysSafelyBelowVneWithoutStructuralFailure()
    {
        AircraftDefinition d = Load();
        double spawnTas = SingleMissionScenarioModel.ComputeAirborneSpawnSpeedMs(
            SingleMissionScenarioModel.Default, d, 1500.0);
        var sim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 1500.0, spawnTas, 0.0));
        AirborneTrimResult trim = AirborneSpawnTrimmer.SolveAndSettle(
            sim, 0.0, spawnTas, 0.0, 0.0, 0.0, 0.85, 0.5);
        var ctrl = new Controls(
            Throttle: trim.Throttle, Elevator: 0.0, Aileron: 0.0, Rudder: 0.0,
            Flaps: 0.0, GearDown: 1.0, Radiator: 0.5,
            TrimElevator: trim.TrimElevator, TrimAileron: trim.TrimAileron, TrimRudder: trim.TrimRudder,
            Mixture: 0.85);
        for (int i = 0; i < 600; i++)
        {
            sim.Step(ctrl, 1.0 / 120.0);
            Assert.False(sim.AirframeDamage.IsDetached(AirframePartId.WingOuterL));
            Assert.False(sim.AirframeDamage.IsDetached(AirframePartId.WingOuterR));
        }
    }

    private static double SolveAlpha(AircraftDefinition d, double cl)
    {
        double aLo = -0.1, aHi = 0.35;
        for (int j = 0; j < 60; j++)
        {
            double m = 0.5 * (aLo + aHi);
            if (d.Table!.ClAt(m) < cl) aLo = m; else aHi = m;
        }
        return 0.5 * (aLo + aHi);
    }

    private static double EquilibriumSpeed(AircraftDefinition d, double altM)
    {
        AtmosphereSample atm = Isa.Sample(altM);
        double weight = TestMassKg * Isa.Gravity;
        double power = d.EngineUnits[0].EnginePower!.PowerWattsAt(altM) * d.EngineUnits[0].PropellerEfficiency;
        double cap = d.EngineUnits[0].MaxStaticThrustN;
        double lo = 18.0, hi = 90.0;
        for (int i = 0; i < 100; i++)
        {
            double v = 0.5 * (lo + hi);
            double qbar = 0.5 * atm.DensityKgM3 * v * v;
            double cl = weight / (qbar * d.WingAreaM2);
            double alpha = SolveAlpha(d, cl);
            double drag = qbar * d.WingAreaM2 * (d.Table!.CdAt(alpha) + d.CdRadiator);
            double thrust = DeterministicMath.Clamp(power / v, 0.0, cap);
            if (thrust > drag) lo = v; else hi = v;
        }
        return 0.5 * (lo + hi);
    }
}
