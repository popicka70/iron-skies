using IronSkies.FlightModel.Aero;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Math;
using IronSkies.Game;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Data, performance, liquid-cooled Mercedes D.IIIaü, brakeless gear + tail skid, twin
/// synchronized lMG 08/15 armament, and flutter-limited Vne checks for the Albatros D.Va
/// (Spec 0176 / ADR-0072).
/// </summary>
public sealed class AlbatrosDvaDataTests
{
    private const double TestMassKg = 937.0;
    private const double KmhPerMs = 3.6;

    private static string Dir() =>
        Path.Combine(AppContext.BaseDirectory, "aircraft", "albatros-dva");

    private static AircraftDefinition Load() =>
        AircraftLoader.LoadFromDirectory(Dir());

    [Fact]
    public void Definition_IsTheWw1AlbatrosDvaWithMercedesD3auLiquidCoolingBrakelessGearAndTwinLmg0815()
    {
        AircraftDefinition d = Load();

        Assert.Equal("albatros-dva", d.Id);
        Assert.Equal(AircraftEra.Ww1, d.Era);
        Assert.Equal(1, d.EngineCount);
        Assert.Equal(9.05, d.WingSpanM, 0.02);
        Assert.Equal(21.20, d.WingAreaM2, 0.05);
        Assert.Equal(687.0, d.EmptyMassKg, 1.0);
        Assert.Equal(74.0, d.FuelMassKg, 1.0);
        Assert.Equal(937.0, d.MassKg, 1.0);

        // Liquid-cooled 6-cyl inline Mercedes D.IIIaü (180 PS, 1400 RPM, unpressurized 35 kPa cap).
        EngineDefinition eng = d.EngineUnits[0];
        Assert.False(eng.IsRotary);
        Assert.Equal(CoolingType.Liquid, eng.CoolingType);
        Assert.Equal(PropGovernorType.FixedPitch, eng.PropGovernorType);
        Assert.Equal(175.0 * 745.7, eng.EnginePower!.PowerWattsAt(0.0), 400.0);
        Assert.Equal(180.0 * 745.7, eng.EnginePower!.PowerWattsAt(1000.0), 400.0);

        // Fixed brakeless main wheels + ash tail skid; zero wing flaps; flutter-limited Vne (240 km/h).
        Assert.Equal(3, d.GearLegs.Length);
        Assert.All(d.GearLegs, leg => Assert.False(leg.Retractable));
        Assert.False(d.HasRetractableGear);
        Assert.Equal(0.0, d.FlapTravelSeconds, 9);
        Assert.InRange(d.VneIasMs * KmhPerMs, 235.0, 245.0);
        Assert.Equal(2, d.GearLegs.Count(l => l.IsMainLeg && !l.Braked));
        Assert.Single(d.GearLegs, l => l.IsTailSkid);

        // Twin synchronized 7.92 mm Spandau lMG 08/15 (500 rpg, synchronized 500 rpm).
        Assert.Equal(2, d.Weapons.Length);
        Assert.All(d.Weapons, w =>
        {
            Assert.Equal("imperial-792-lmg0815", w.BeltId);
            Assert.Equal(500, w.Ammo);
        });
    }

    [Fact]
    public void MaxLevelSpeed_At1000Metres_IsWithinThreePercentOf186Kmh()
    {
        double speed = EquilibriumSpeed(Load(), 1000.0) * KmhPerMs;
        Assert.InRange(speed, 186.0 * 0.97, 186.0 * 1.03);
    }

    [Fact]
    public void MaxLevelSpeed_At3000Metres_IsWithinFourPercentOf173Kmh()
    {
        double speed = EquilibriumSpeed(Load(), 3000.0) * KmhPerMs;
        Assert.InRange(speed, 173.0 * 0.96, 173.0 * 1.04);
    }

    [Fact]
    public void SeaLevelClimbRate_IsWithinFivePercentOf4_2Ms()
    {
        AircraftDefinition d = Load();
        double weight = TestMassKg * Isa.Gravity;
        double power = d.EngineUnits[0].EnginePower!.PowerWattsAt(0.0) * d.EngineUnits[0].PropellerEfficiency;
        double cap = d.EngineUnits[0].MaxStaticThrustN;
        double rho = Isa.Sample(0.0).DensityKgM3;

        double bestClimbMs = 0.0;
        for (double v = 24.0; v <= 56.0; v += 0.5)
        {
            double qbar = 0.5 * rho * v * v;
            double cl = weight / (qbar * d.WingAreaM2);
            double alpha = SolveAlpha(d, cl);
            double drag = qbar * d.WingAreaM2 * (d.Table!.CdAt(alpha) + d.CdRadiator);
            double thrust = DeterministicMath.Clamp(power / v, 0.0, cap);
            double climbMs = (thrust - drag) * v / weight;
            if (climbMs > bestClimbMs)
            {
                bestClimbMs = climbMs;
            }
        }

        Assert.InRange(bestClimbMs, 4.2 * 0.95, 4.2 * 1.05);
    }

    [Fact]
    public void CleanStall_At937Kg_IsWithinFivePercentOf78Kmh()
    {
        AircraftDefinition d = Load();
        double rho = Isa.Sample(0.0).DensityKgM3;
        double clMax = 0.0;
        for (double a = 0.0; a <= 0.35; a += 0.002)
        {
            clMax = System.Math.Max(clMax, d.Table!.ClAt(a));
        }

        double stall = System.Math.Sqrt(2.0 * TestMassKg * Isa.Gravity / (rho * d.WingAreaM2 * clMax)) * KmhPerMs;
        Assert.InRange(stall, 78.0 * 0.95, 78.0 * 1.05);
    }

    [Fact]
    public void AirborneSpawnSpeed_StaysSafelyBelowVneWithoutStructuralFailure()
    {
        AircraftDefinition d = Load();
        double cleanStallSl = SingleMissionScenarioModel.ComputeFlappedStallSpeedMs(d, flaps: 0.0);
        foreach (double altM in new[] { 200.0, 1000.0, 2000.0, 3500.0 })
        {
            double tas = SingleMissionScenarioModel.ComputeAirborneSpawnSpeedMs(
                SingleMissionScenarioModel.Default, d, altM);
            double rho = DeterministicMath.Max(Isa.Sample(altM).DensityKgM3, 0.22);
            double tasScale = DeterministicMath.Sqrt(SingleMissionScenarioModel.SeaLevelAirDensityKgM3 / rho);
            Assert.True(tas > cleanStallSl * tasScale * 1.15);
            Assert.True(tas < d.VneIasMs * tasScale * 0.90);
        }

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
