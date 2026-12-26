using IronSkies.FlightModel.Aero;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Math;
using IronSkies.Game;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Data, performance, fixed-gear, unarmed-forward / rear ShKAS gunner, and FAB-50/100
/// night-bomber loadout checks for the Polikarpov Po-2 (U-2VS "Night Witches", Spec 0117).
/// </summary>
public sealed class Po2DataTests
{
    private const double TestMassKg = 1030.0;
    private const double KmhPerMs = 3.6;

    private static string Dir() =>
        Path.Combine(AppContext.BaseDirectory, "aircraft", "po2");

    private static AircraftDefinition Load() =>
        AircraftLoader.LoadFromDirectory(Dir());

    [Fact]
    public void Definition_IsThePo2U2VsBiplaneWithM11DFixedGearAndNoForwardFixedGuns()
    {
        AircraftDefinition d = Load();

        Assert.Equal("po2", d.Id);
        Assert.Equal(1, d.EngineCount);
        Assert.Equal(11.40, d.WingSpanM, 0.02);
        Assert.Equal(33.15, d.WingAreaM2, 0.05);
        Assert.Equal(770.0, d.EmptyMassKg, 1.0);
        Assert.Equal(90.0, d.FuelMassKg, 1.0);
        Assert.Equal(1030.0, d.MassKg, 1.0);

        // Fixed conventional undercarriage + wooden tail skid; zero gear drag increment and no wing flaps.
        Assert.Equal(3, d.GearLegs.Length);
        Assert.All(d.GearLegs, leg => Assert.False(leg.Retractable));
        Assert.False(d.HasRetractableGear);
        Assert.Equal(0.0, d.GearTravelSeconds, 9);
        Assert.Equal(0.0, d.CdGear, 9);
        Assert.Equal(0.0, d.FlapTravelSeconds, 9);

        // Unarmed forward (pilot drops FAB-50/100 bombs; rear observer operates flexible 7.62 mm ShKAS).
        Assert.Empty(d.Weapons);

        // Unsupercharged Shvetsov M-11D 5-cyl radial (115 hp SL).
        Assert.Equal(115.0 * 745.7, d.EngineUnits[0].EnginePower!.PowerWattsAt(0.0), 400.0);
    }

    [Fact]
    public void MaxLevelSpeed_AtSeaLevel_IsWithinThreePercentOf152Kmh()
    {
        double speed = EquilibriumSpeed(Load(), 0.0) * KmhPerMs;
        Assert.InRange(speed, 152.0 * 0.97, 152.0 * 1.03);
    }

    [Fact]
    public void MaxLevelSpeed_At2000Metres_IsWithinThreePercentOf140Kmh()
    {
        double speed = EquilibriumSpeed(Load(), 2000.0) * KmhPerMs;
        Assert.InRange(speed, 140.0 * 0.97, 140.0 * 1.03);
    }

    [Fact]
    public void SeaLevelClimbRate_IsWithinFivePercentOf2_9Ms()
    {
        AircraftDefinition d = Load();
        double weight = TestMassKg * Isa.Gravity;
        double power = d.EngineUnits[0].EnginePower!.PowerWattsAt(0.0) * d.EngineUnits[0].PropellerEfficiency;
        double cap = d.EngineUnits[0].MaxStaticThrustN;
        double rho = Isa.Sample(0.0).DensityKgM3;

        double bestClimbMs = 0.0;
        for (double v = 22.0; v <= 46.0; v += 0.5)
        {
            double qbar = 0.5 * rho * v * v;
            double cl = weight / (qbar * d.WingAreaM2);
            double alpha = SolveAlpha(d, cl);
            double drag = qbar * d.WingAreaM2 * (d.Table!.CdAt(alpha) + d.CdRadiator);
            double thrust = DeterministicMath.Clamp(power / v, 0.0, cap);
            double excessPower = (thrust - drag) * v;
            double climbMs = excessPower / weight;
            if (climbMs > bestClimbMs)
            {
                bestClimbMs = climbMs;
            }
        }

        Assert.InRange(bestClimbMs, 2.9 * 0.95, 2.9 * 1.05);
    }

    [Fact]
    public void CleanStall_At1030Kg_IsWithinFivePercentOf67Kmh()
    {
        AircraftDefinition d = Load();
        double rho = Isa.Sample(0.0).DensityKgM3;
        double clMax = 0.0;
        for (double a = 0.0; a <= 0.35; a += 0.002)
        {
            clMax = System.Math.Max(clMax, d.Table!.ClAt(a));
        }

        double stall = System.Math.Sqrt(2.0 * TestMassKg * Isa.Gravity / (rho * d.WingAreaM2 * clMax)) * KmhPerMs;
        Assert.InRange(stall, 67.0 * 0.95, 67.0 * 1.05);
    }

    [Fact]
    public void NightBomberLoadoutsAndRearShkasGunner_MatchU2VsCombatFit()
    {
        BombingSpec? bombing = BombingSpecLoader.LoadFromDirectory(Dir());
        Assert.NotNull(bombing);
        Assert.False(CrewManifest.HasDedicatedBombardierStation(bombing));

        LoadoutDefinition[] loadouts = LoadoutLoader.LoadFromDirectory(Dir());
        string[] presetIds = loadouts.Select(p => p.Name).ToArray();
        Assert.Contains("4x-fab50sv", presetIds);
        Assert.Contains("6x-fab50sv", presetIds);
        Assert.Contains("2x-fab100", presetIds);

        GunMountDefinition[] gunners = GunnerLoader.LoadFromDirectory(Dir());
        Assert.Single(gunners);
        GunMountDefinition rear = gunners[0];
        Assert.Equal("rear", rear.Name);
        Assert.Equal(1, rear.GunCount);
        Assert.Equal(500, rear.Gun.Ammo);
        Assert.Equal("vvs-shkas", rear.Gun.BeltId);
        Assert.Equal("crew_gunner", rear.CrewMemberId);
        Assert.NotEmpty(rear.Occlusion);
    }

    [Fact]
    public void AirborneSpawnSpeed_StaysSafelyBelowVneWithoutStructuralFailure()
    {
        AircraftDefinition d = AircraftLoader.LoadFromDirectory(Dir());
        double cleanStallSl = SingleMissionScenarioModel.ComputeFlappedStallSpeedMs(d, flaps: 0.0);
        double[] altitudes = { 200.0, 600.0, 1500.0, 2000.0, 2600.0, 3000.0, 5000.0 };
        SingleMissionScenarioId[] scenarios =
        {
            SingleMissionScenarioId.FreeFlight,
            SingleMissionScenarioId.FighterSweep,
            SingleMissionScenarioId.Strike,
            SingleMissionScenarioId.BomberIntercept,
        };

        foreach (SingleMissionScenarioId id in scenarios)
        {
            SingleMissionScenarioSpec scenario = SingleMissionScenarioModel.Get(id);
            foreach (double altM in altitudes)
            {
                double tas = SingleMissionScenarioModel.ComputeAirborneSpawnSpeedMs(scenario, d, altM);
                double rho = DeterministicMath.Max(Isa.Sample(altM).DensityKgM3, 0.22);
                double tasScale = DeterministicMath.Sqrt(SingleMissionScenarioModel.SeaLevelAirDensityKgM3 / rho);
                double stallTas = cleanStallSl * tasScale;
                double vneCapTas = d.VneIasMs * tasScale * 0.90;

                Assert.True(tas > stallTas * 1.15,
                    $"po2 {id} @ {altM:0}m: TAS {tas:F1} m/s too close to stall {stallTas:F1} m/s");
                Assert.True(tas < vneCapTas,
                    $"po2 {id} @ {altM:0}m: TAS {tas:F1} m/s exceeds 90% Vne TAS {vneCapTas:F1} m/s");
            }
        }

        // Verify 5 seconds of airborne start at 2000 m stays structurally intact (no overspeed wing rip).
        double spawnTas = SingleMissionScenarioModel.ComputeAirborneSpawnSpeedMs(
            SingleMissionScenarioModel.Default, d, 2000.0);
        var sim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 2000.0, spawnTas, 0.0));
        AirborneTrimResult trim = AirborneSpawnTrimmer.SolveAndSettle(
            sim, 0.0, spawnTas, 0.0, 0.0, 0.0, 0.85, 0.5);
        var ctrl = new Controls(
            Throttle: trim.Throttle,
            Elevator: 0.0,
            Aileron: 0.0,
            Rudder: 0.0,
            Flaps: 0.0,
            GearDown: 1.0,
            Radiator: 0.5,
            TrimElevator: trim.TrimElevator,
            TrimAileron: trim.TrimAileron,
            TrimRudder: trim.TrimRudder,
            Mixture: 0.85);
        for (int i = 0; i < 600; i++)
        {
            sim.Step(ctrl, 1.0 / 120.0);
            Assert.False(sim.AirframeDamage.IsDetached(AirframePartId.WingOuterL),
                $"Left outer wing detached at step {i} (V={sim.State.VelocityEnu.Length:F1} m/s)");
            Assert.False(sim.AirframeDamage.IsDetached(AirframePartId.WingOuterR),
                $"Right outer wing detached at step {i} (V={sim.State.VelocityEnu.Length:F1} m/s)");
            Assert.False(sim.AirframeDamage.IsDetached(AirframePartId.WingInnerL),
                $"Left inner wing detached at step {i} (V={sim.State.VelocityEnu.Length:F1} m/s)");
            Assert.False(sim.AirframeDamage.IsDetached(AirframePartId.WingInnerR),
                $"Right inner wing detached at step {i} (V={sim.State.VelocityEnu.Length:F1} m/s)");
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
