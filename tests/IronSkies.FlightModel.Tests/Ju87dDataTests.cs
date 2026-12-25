using IronSkies.FlightModel.Aero;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.Game;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Data, performance, fixed-gear, dive-brake, weapon, rear-gunner, and Jericho Trumpet
/// dive-siren checks for the Junkers Ju 87 D-5 Stuka (Spec 0011 W3-07, Eastern Front 1943-44).
/// </summary>
public sealed class Ju87dDataTests
{
    private const double TestMassKg = 5850.0;
    private const double KmhPerMs = 3.6;

    private static string Dir() =>
        Path.Combine(AppContext.BaseDirectory, "aircraft", "ju87d");

    private static AircraftDefinition Load() =>
        AircraftLoader.LoadFromDirectory(Dir());

    [Fact]
    public void Definition_IsTheJu87D5WithJumo211JFixedGearAndTwinMg151Cannons()
    {
        AircraftDefinition d = Load();

        Assert.Equal("ju87d", d.Id);
        Assert.Equal(1, d.EngineCount);
        Assert.Equal(15.00, d.WingSpanM, 0.02);
        Assert.Equal(33.60, d.WingAreaM2, 0.05);
        Assert.Equal(4350.0, d.EmptyMassKg, 1.0);
        Assert.Equal(800.0, d.FuelMassKg, 1.0);
        Assert.Equal(5850.0, d.MassKg, 1.0);

        Assert.Equal(3, d.GearLegs.Length);
        Assert.All(d.GearLegs, leg => Assert.False(leg.Retractable));
        Assert.False(d.HasRetractableGear);
        Assert.Equal(0.0, d.GearTravelSeconds, 9);
        Assert.Equal(0.0, d.CdGear, 9);

        Assert.Equal(2, d.Weapons.Length);
        Assert.All(d.Weapons, w =>
        {
            Assert.Equal(500, w.Ammo);
            Assert.Equal(700.0, w.RoundsPerMinute, 1.0);
            Assert.Equal(795.0, w.MuzzleVelocityMs, 1.0);
            Assert.Equal("lw-mg151-mgeschoss", w.BeltId);
        });

        Assert.Equal(1210.0 * 745.7, d.EngineUnits[0].EnginePower!.PowerWattsAt(0.0), 500.0);
        Assert.Equal(1174.0 * 745.7, d.EngineUnits[0].EnginePower!.PowerWattsAt(4900.0), 500.0);
    }

    [Fact]
    public void MaxLevelSpeed_AtSeaLevel_IsWithinThreePercentOf355Kmh()
    {
        double speed = EquilibriumSpeed(Load(), 0.0) * KmhPerMs;
        Assert.InRange(speed, 355.0 * 0.97, 355.0 * 1.03);
    }

    [Fact]
    public void MaxLevelSpeed_At4100Metres_IsWithinThreePercentOf402Kmh()
    {
        double speed = EquilibriumSpeed(Load(), 4100.0) * KmhPerMs;
        Assert.InRange(speed, 402.0 * 0.97, 402.0 * 1.03);
    }

    [Fact]
    public void SeaLevelClimbRate_IsWithinHistoricalJu87D5Band()
    {
        AircraftDefinition d = Load();
        double weight = TestMassKg * Isa.Gravity;
        double power = d.EngineUnits[0].EnginePower!.PowerWattsAt(0.0) * d.EngineUnits[0].PropellerEfficiency;
        double cap = d.EngineUnits[0].MaxStaticThrustN;
        double rho = Isa.Sample(0.0).DensityKgM3;

        double bestClimbMs = 0.0;
        for (double v = 45.0; v <= 95.0; v += 1.0)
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

        Assert.InRange(bestClimbMs, 5.2, 7.5);
    }

    [Fact]
    public void CleanStall_At5850Kg_IsWithinFivePercentOf130Kmh()
    {
        AircraftDefinition d = Load();
        double rho = Isa.Sample(0.0).DensityKgM3;
        double clMax = 0.0;
        for (double a = 0.0; a <= 0.35; a += 0.002)
        {
            clMax = System.Math.Max(clMax, d.Table!.ClAt(a));
        }

        double stall = System.Math.Sqrt(2.0 * TestMassKg * Isa.Gravity / (rho * d.WingAreaM2 * clMax)) * KmhPerMs;
        Assert.InRange(stall, 130.0 * 0.95, 130.0 * 1.05);
    }

    [Fact]
    public void BombingLoadoutsAndRearGunner_MatchJu87D5CombatFit()
    {
        BombingSpec? bombing = BombingSpecLoader.LoadFromDirectory(Dir());
        Assert.NotNull(bombing);
        Assert.Equal(BombsightKind.ReflectorDive, bombing!.Sight);
        Assert.NotNull(bombing.DiveBrakes);
        Assert.True(bombing.DiveBrakes!.Cd0Increment >= 0.075);
        Assert.True(bombing.DiveBrakes.HasAutoPullout);
        Assert.Equal(4.5, bombing.DiveBrakes.PulloutG, 0.1);
        Assert.True(bombing.DiveBrakes.HasDiveSiren);

        LoadoutDefinition[] loadouts = LoadoutLoader.LoadFromDirectory(Dir());
        string[] presetIds = loadouts.Select(p => p.Name).ToArray();
        Assert.Contains("sc-500", presetIds);
        Assert.Contains("sc-1000", presetIds);
        Assert.Contains("sc-250+4x-sc50", presetIds);
        Assert.Contains("sc-500+4x-sc50", presetIds);

        GunMountDefinition[] gunners = GunnerLoader.LoadFromDirectory(Dir());
        Assert.Single(gunners);
        GunMountDefinition rear = gunners[0];
        Assert.Equal("rear", rear.Name);
        Assert.Equal(2, rear.GunCount);
        Assert.Equal(1000, rear.Gun.Ammo);
        Assert.Equal("lw-mg81-def", rear.Gun.BeltId);
        Assert.NotEmpty(rear.Occlusion);
    }

    [Fact]
    public void JerichoTrumpetDiveSiren_ActivatesAbove95MsAndLeavesSpitfireUnchanged()
    {
        AircraftDefinition d = Load();
        SpitfireAudioMath.FleetSoundscapeProfile profile = SpitfireAudioMath.BuildFleetProfile(d);
        Assert.True(profile.HasDiveSiren);

        var ground = SpitfireAudioMath.ComputeDiveSiren(120.0, 1.225, 0.0, onGround: true, enabled: profile.HasDiveSiren);
        Assert.Equal(0.0, ground.Gain, 9);

        var slow = SpitfireAudioMath.ComputeDiveSiren(80.0, 1.225, 0.0, onGround: false, enabled: profile.HasDiveSiren);
        Assert.Equal(0.0, slow.Gain, 9);

        var brakedSlow = SpitfireAudioMath.ComputeDiveSiren(80.0, 1.225, 1.0, onGround: false, enabled: profile.HasDiveSiren);
        Assert.True(brakedSlow.Gain > 0.0);

        var midDive = SpitfireAudioMath.ComputeDiveSiren(130.0, 1.225, 0.0, onGround: false, enabled: profile.HasDiveSiren);
        var steepDive = SpitfireAudioMath.ComputeDiveSiren(165.0, 1.225, 0.0, onGround: false, enabled: profile.HasDiveSiren);
        Assert.True(midDive.Gain > 0.45 && steepDive.Gain > midDive.Gain);
        Assert.InRange(midDive.FundamentalHz, 900.0, 1150.0);
        Assert.InRange(steepDive.FundamentalHz, 1350.0, 1650.0);
        Assert.True(steepDive.HarmonicMix > 0.4);

        // Spitfire showcase profile must not have HasDiveSiren enabled and stays strictly silent.
        Assert.False(SpitfireAudioMath.FleetSoundscapeProfile.SpitfireShowcase.HasDiveSiren);
        var spitfireSiren = SpitfireAudioMath.ComputeDiveSiren(165.0, 1.225, 1.0, onGround: false, enabled: SpitfireAudioMath.FleetSoundscapeProfile.SpitfireShowcase.HasDiveSiren);
        Assert.Equal(0.0, spitfireSiren.Gain, 9);
    }

    private static double SolveAlpha(AircraftDefinition d, double cl)
    {
        double aLo = -0.1, aHi = 0.3;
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
        double lo = 30.0, hi = 200.0;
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
