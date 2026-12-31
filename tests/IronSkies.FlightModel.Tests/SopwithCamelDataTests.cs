using IronSkies.FlightModel.Aero;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Math;
using IronSkies.Game;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Data, performance, signature Clerget 9B CW rotary right-turn gyroscopic precession,
/// blip-switch ignition cut/catch, zero-allocation stepping, brakeless gear + tail skid,
/// and twin Constantinesco .303 Vickers Mk I checks for the Sopwith F.1 Camel
/// (Spec 0177 / ADR-0072).
/// </summary>
public sealed class SopwithCamelDataTests
{
    private const double TestMassKg = 660.0;
    private const double KmhPerMs = 3.6;

    private static string Dir() =>
        Path.Combine(AppContext.BaseDirectory, "aircraft", "sopwith-camel");

    private static AircraftDefinition Load() =>
        AircraftLoader.LoadFromDirectory(Dir());

    [Fact]
    public void Definition_IsTheWw1SopwithCamelWithClerget9BCompactInertiaBrakelessGearAndTwinVickers()
    {
        AircraftDefinition d = Load();

        Assert.Equal("sopwith-camel", d.Id);
        Assert.Equal(AircraftEra.Ww1, d.Era);
        Assert.Equal(1, d.EngineCount);
        Assert.Equal(8.53, d.WingSpanM, 0.02);
        Assert.Equal(21.46, d.WingAreaM2, 0.05);
        Assert.Equal(420.0, d.EmptyMassKg, 1.0);
        Assert.Equal(85.0, d.FuelMassKg, 1.0);
        Assert.Equal(660.0, d.MassKg, 1.0);
        Assert.Equal(73.6, d.VneIasMs, 0.1);

        // Concentrated forward mass & compact yaw/pitch inertia (authentic Camel precession bite).
        Assert.InRange(d.IyyKgM2, 550.0, 680.0);
        Assert.InRange(d.IzzKgM2, 950.0, 1150.0);

        // Clerget 9B 9-cylinder clockwise rotary (130 hp, 1250 rpm, 11.6 kg*m^2 rotor inertia).
        EngineDefinition eng = d.EngineUnits[0];
        Assert.True(eng.IsRotary);
        Assert.Equal(EngineRotation.Clockwise, eng.Rotation);
        Assert.Equal(CoolingType.AirRadial, eng.CoolingType);
        Assert.Equal(PropGovernorType.FixedPitch, eng.PropGovernorType);
        Assert.InRange(eng.PropellerInertiaKgM2, 10.5, 13.0);
        Assert.Equal(130.0 * 745.7, eng.EnginePower!.PowerWattsAt(0.0), 400.0);

        // Fixed brakeless main wheels + wooden ash tail skid; zero flaps.
        Assert.Equal(3, d.GearLegs.Length);
        Assert.All(d.GearLegs, leg => Assert.False(leg.Retractable));
        Assert.False(d.HasRetractableGear);
        Assert.Equal(0.0, d.FlapTravelSeconds, 9);
        Assert.Equal(2, d.GearLegs.Count(l => l.IsMainLeg && !l.Braked));
        Assert.Single(d.GearLegs, l => l.IsTailSkid);

        // Twin synchronized .303 Vickers Mk I (500 rpg, 650 rpm Constantinesco CC hydraulic gear).
        Assert.Equal(2, d.Weapons.Length);
        Assert.All(d.Weapons, w =>
        {
            Assert.Equal("entente-303-vickers-ww1", w.BeltId);
            Assert.Equal(500, w.Ammo);
            Assert.InRange(w.RoundsPerMinute, 620.0, 680.0);
        });
        Assert.Equal(AmmoPropellantType.Cordite, d.AmmoPropellantType);
    }

    [Fact]
    public void MaxLevelSpeed_AtSeaLevel_IsWithinThreePercentOf185Kmh()
    {
        double speed = EquilibriumSpeed(Load(), 0.0) * KmhPerMs;
        Assert.InRange(speed, 185.0 * 0.97, 185.0 * 1.03);
    }

    [Fact]
    public void MaxLevelSpeed_At4600Metres_IsWithinFourPercentOf166Kmh()
    {
        double speed = EquilibriumSpeed(Load(), 4600.0) * KmhPerMs;
        Assert.InRange(speed, 166.0 * 0.96, 166.0 * 1.04);
    }

    [Fact]
    public void SeaLevelClimbRate_IsWithinFivePercentOf5_5Ms()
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

        Assert.InRange(bestClimbMs, 5.5 * 0.95, 5.5 * 1.05);
    }

    [Fact]
    public void CleanStall_At660Kg_IsWithinFivePercentOf68Kmh()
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
    public void ClockwiseClerget9B_PullingPitchUpPrecessesNoseRightAndYawingRightPrecessesNoseDown()
    {
        // Authentic Sopwith Camel rigid-body gyroscopic coupling:
        // - Pulling pitch up (q > 0) with CW rotary (+Lp along +X) produces positive yaw rate (+r, RIGHT).
        // - Yawing right (r > 0) produces negative pitch rate (-q, NOSE DOWN) vs yawing left (+q, NOSE UP).
        AircraftDefinition d = Load();

        // 1. Pitch-up pull -> rightward gyroscopic yaw precession compared to neutral pull
        var simBase = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 1500.0, 44.0, 0.0));
        var simPull = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 1500.0, 44.0, 0.0));
        var baseCtrl = new Controls(Throttle: 1.0, Elevator: 0.0, Aileron: 0.0, Rudder: 0.0, Flaps: 0.0, GearDown: 1.0, Radiator: 0.5, Mixture: 1.0);
        for (int i = 0; i < 240; i++)
        {
            simBase.Step(baseCtrl, 1.0 / 120.0);
            simPull.Step(baseCtrl, 1.0 / 120.0);
        }

        var pullCtrl = baseCtrl with { Elevator = 0.65 };
        for (int i = 0; i < 48; i++)
        {
            simBase.Step(baseCtrl, 1.0 / 120.0);
            simPull.Step(pullCtrl, 1.0 / 120.0);
        }

        double deltaYawRateRight = simPull.State.AngularVelocityBody.Z - simBase.State.AngularVelocityBody.Z;
        Assert.True(deltaYawRateRight > 0.12,
            $"Expected strong CW rotary right-yaw precession on pitch pull (> 0.12 rad/s), got {deltaYawRateRight:F4} rad/s");

        // 2. Right rudder vs left rudder -> right yaw pitches nose DOWN, left yaw pitches nose UP
        var simRight = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 1500.0, 44.0, 0.0));
        var simLeft = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 1500.0, 44.0, 0.0));
        for (int i = 0; i < 240; i++)
        {
            simRight.Step(baseCtrl, 1.0 / 120.0);
            simLeft.Step(baseCtrl, 1.0 / 120.0);
        }
        var rightCtrl = baseCtrl with { Rudder = 0.70 };
        var leftCtrl = baseCtrl with { Rudder = -0.70 };
        for (int i = 0; i < 48; i++)
        {
            simRight.Step(rightCtrl, 1.0 / 120.0);
            simLeft.Step(leftCtrl, 1.0 / 120.0);
        }

        double pitchDiff = simLeft.State.AngularVelocityBody.Y - simRight.State.AngularVelocityBody.Y;
        Assert.True(pitchDiff > 0.15,
            $"Expected Camel left-rudder pitch-up vs right-rudder pitch-down precession (> 0.15 rad/s), got {pitchDiff:F4} rad/s");
    }

    [Fact]
    public void RotaryBlipSwitch_AndZeroAllocationStep_WorkCleanly()
    {
        AircraftDefinition d = Load();
        var sim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 1000.0, 44.0, 0.0));
        var powerCtrl = new Controls(Throttle: 1.0, Elevator: 0.0, Aileron: 0.0, Rudder: 0.0, Flaps: 0.0, GearDown: 1.0, Radiator: 0.5, Mixture: 1.0);
        for (int i = 0; i < 600; i++) sim.Step(powerCtrl, 1.0 / 120.0);

        double rpmFull = sim.EngineRpm;
        Assert.True(rpmFull > 1050.0);

        var blipCtrl = powerCtrl with { BlipSwitch = true };
        for (int i = 0; i < 120; i++) sim.Step(blipCtrl, 1.0 / 120.0);
        Assert.True(sim.EngineRpm < rpmFull - 60.0);
        Assert.True(sim.EngineRpm > 450.0);

        for (int i = 0; i < 360; i++) sim.Step(powerCtrl, 1.0 / 120.0);
        Assert.True(sim.EngineRpm > rpmFull - 60.0);

        long alloc = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 120; i++) sim.Step(powerCtrl, 1.0 / 120.0);
        });
        Assert.Equal(0L, alloc);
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
