using IronSkies.FlightModel;
using IronSkies.FlightModel.Aero;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.Game;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Data, performance, fixed-gear, dive-brake, weapon, rear-gunner, and zero-allocation
/// verification tests for the Aichi D3A1 Model 11 ("Val") carrier dive bomber (Spec 0195).
/// </summary>
public sealed class D3a1DataTests
{
    private const double TestMassKg = 3650.0;
    private const double KmhPerMs = 3.6;

    private static string Dir() =>
        Path.Combine(AppContext.BaseDirectory, "aircraft", "d3a1");

    private static AircraftDefinition Load() => AircraftLoader.LoadFromDirectory(Dir());

    [Fact]
    public void Definition_IsTheAichiD3a1Model11WithKinsei44FixedGearAndIjnArmament()
    {
        AircraftDefinition d = Load();

        Assert.Equal("d3a1", d.Id);
        Assert.Equal("Aichi D3A1 Model 11 Val", d.DisplayName);
        Assert.Equal(AircraftNationality.Japan, AircraftFactionResolver.ResolveNationality(d.Id));
        Assert.True(AircraftFactionResolver.IsAxisAircraft(d.Id));
        Assert.Equal(1, d.EngineCount);
        Assert.Equal(14.36, d.WingSpanM, 0.02);
        Assert.Equal(34.90, d.WingAreaM2, 0.05);
        Assert.Equal(2408.0, d.EmptyMassKg, 0.5);
        Assert.Equal(667.0, d.FuelMassKg, 0.5);
        Assert.Equal(3650.0, d.MassKg, 0.5);
        Assert.Equal(CoolingType.AirRadial, d.EngineUnits[0].CoolingType);
        Assert.Equal(0.70, d.PropellerGearRatio, 0.002);

        // Fixed spatted cantilever undercarriage + fixed tailwheel (Spec 0195 / ADR-0065).
        Assert.Equal(3, d.GearLegs.Length);
        Assert.All(d.GearLegs, leg => Assert.False(leg.Retractable));
        Assert.False(d.HasRetractableGear);
        Assert.Equal(0.0, d.GearTravelSeconds, 9);
        Assert.Equal(0.0, d.CdGear, 9);
        Assert.True(GalleryShowcaseModel.HasFixedTailwheel(d.Id));

        // Non-self-sealing early-war fuel tanks and zero fire extinguishers.
        Assert.NotNull(d.FuelTanks);
        Assert.All(d.FuelTanks!, t => Assert.False(t.SelfSealing));
        Assert.Equal(ExtinguisherType.None, d.ExtinguisherType);
        Assert.Equal(0, d.ExtinguisherCharges);

        // 2x 7.7 mm Type 97 synchronized upper-cowling MGs (500 rpg).
        Assert.Equal(2, d.Weapons.Length);
        Assert.All(d.Weapons, w =>
        {
            Assert.Equal("ijn-77-type97", w.BeltId);
            Assert.Equal(500, w.Ammo);
            Assert.True(w.Synchronized);
        });
    }

    [Fact]
    public void MaxLevelSpeed_At3000Metres_IsWithinThreePercentOf389Kmh()
    {
        double speed = EquilibriumSpeed(Load(), 3000.0) * KmhPerMs;
        Assert.InRange(speed, 389.0 * 0.97, 389.0 * 1.03);
    }

    [Fact]
    public void MaxLevelSpeed_AtSeaLevel_IsWithinThreePercentOf364Kmh()
    {
        double speed = EquilibriumSpeed(Load(), 0.0) * KmhPerMs;
        Assert.InRange(speed, 364.0 * 0.97, 364.0 * 1.03);
    }

    [Fact]
    public void InitialClimbRate_AtSeaLevel_IsWithinFivePercentOf7Point7Ms()
    {
        AircraftDefinition d = Load();
        double bestClimbMs = 0.0;
        for (double v = 45.0; v <= 90.0; v += 1.0)
        {
            double c = ClimbRate(d, 0.0, v);
            if (c > bestClimbMs) bestClimbMs = c;
        }
        Assert.InRange(bestClimbMs, 7.7 * 0.95, 7.7 * 1.05);
    }

    [Fact]
    public void CleanAndFlapStallSpeeds_At3650Kg_AreWithinFivePercentOfPublishedTargets()
    {
        AircraftDefinition d = Load();
        double rho = Isa.Sample(0.0).DensityKgM3;
        double clMax = 0.0;
        for (double a = 0.0; a <= 0.35; a += 0.002)
        {
            clMax = System.Math.Max(clMax, d.Table!.ClAt(a));
        }

        double cleanStall = System.Math.Sqrt(2.0 * TestMassKg * Isa.Gravity / (rho * d.WingAreaM2 * clMax)) * KmhPerMs;
        double flapStall = System.Math.Sqrt(2.0 * TestMassKg * Isa.Gravity / (rho * d.WingAreaM2 * (clMax + d.ClFlapsPerUnit))) * KmhPerMs;
        Assert.InRange(cleanStall, 112.0 * 0.95, 112.0 * 1.05);
        Assert.InRange(flapStall, 96.0 * 0.95, 96.0 * 1.05);
    }

    [Fact]
    public void BombingDiveBrakesLoadoutsCrewAndRearGunner_MatchHistoricalD3a1Fit()
    {
        AircraftDefinition d = Load();
        BombingSpec? bombing = BombingSpecLoader.LoadFromDirectory(Dir());
        Assert.NotNull(bombing);
        Assert.Equal(BombsightKind.ReflectorDive, bombing!.Sight);
        Assert.NotNull(bombing.DiveBrakes);
        Assert.True(bombing.DiveBrakes!.Cd0Increment >= 0.085);
        Assert.False(bombing.DiveBrakes.HasAutoPullout);
        Assert.False(bombing.DiveBrakes.HasDiveSiren);

        // Verify dive brakes hold 65 deg dive speed well below Vne (~440-450 km/h terminal).
        double rho2000 = Isa.Sample(2000.0).DensityKgM3;
        double cdDive = d.Cd0 + d.CdRadiator + bombing.DiveBrakes.Cd0Increment;
        double vTermKmh = System.Math.Sqrt(
            2.0 * TestMassKg * Isa.Gravity * System.Math.Sin(65.0 * System.Math.PI / 180.0)
            / (rho2000 * d.WingAreaM2 * cdDive)) * KmhPerMs;
        Assert.InRange(vTermKmh, 405.0, 475.0);

        LoadoutDefinition[] loadouts = LoadoutLoader.LoadFromDirectory(Dir());
        string[] presetIds = loadouts.Select(p => p.Name).ToArray();
        Assert.Contains("1x250kg+2x60kg", presetIds);
        Assert.Contains("1x250kg", presetIds);
        Assert.Contains("2x60kg", presetIds);

        GunMountDefinition[] gunners = GunnerLoader.LoadFromDirectory(Dir());
        Assert.Single(gunners);
        GunMountDefinition rear = gunners[0];
        Assert.Equal("rear", rear.Name);
        Assert.Equal(1, rear.GunCount);
        Assert.Equal(679, rear.Gun.Ammo);
        Assert.Equal("ijn-77-type92-flex", rear.Gun.BeltId);
        Assert.Equal(GunFeedKind.Drum, rear.FeedKind);
        Assert.Equal(97, rear.MagazineCapacity);
        Assert.True(rear.IsOpenSlipstream);
        Assert.NotEmpty(rear.Occlusion);

        CrewManifest manifest = CrewManifest.LoadFromDirectory(Dir(), d.Id, bombing, gunners);
        Assert.Equal(2, manifest.StationCount);
        Assert.Equal("pilot", manifest[0].Id);
        Assert.Equal("rear", manifest[1].Id);
        Assert.True(manifest[1].RequiresLeavingPilotSeat);
        Assert.True(manifest[1].IsOpenSlipstream);
    }

    [Fact]
    public void SimulatorStep_IsZeroAllocation_AndDiveBrakesDecelerateSteepDive()
    {
        AircraftDefinition d = Load();
        BombingSpec bombing = BombingSpecLoader.LoadFromDirectory(Dir())!;

        static AircraftState MakeDiveState(AircraftDefinition def)
        {
            AircraftState s = AircraftState.CreateAirborne(def, 2500.0, 120.0);
            Quat divePitch = Quat.FromAxisAngle(Vec3.UnitY, -50.0 * System.Math.PI / 180.0);
            s.Orientation = divePitch;
            s.VelocityEnu = divePitch.Rotate(new Vec3(120.0, 0.0, 0.0));
            return s;
        }
        var simNoBrakes = new AircraftSimulator(d, MakeDiveState(d), FlatGround.Instance, 0xD3A1_0001UL);
        simNoBrakes.ConfigureBombing(bombing);
        var simBrakes = new AircraftSimulator(d, MakeDiveState(d), FlatGround.Instance, 0xD3A1_0001UL);
        simBrakes.ConfigureBombing(bombing);
        simBrakes.DiveBrakes.SetDeployImmediate(1.0);

        Controls diveCtrl = new(0.0, 0.0, 0.0, 0.15, 0.0, 0.0, 0.0, 0.0, 0.0, 0.5, 0.85);
        for (int i = 0; i < 300; i++)
        {
            simNoBrakes.Step(diveCtrl, 1.0 / 60.0);
            simBrakes.Step(diveCtrl, 1.0 / 60.0);
        }
        double vBraked = simBrakes.State.VelocityEnu.Length;
        double vClean = simNoBrakes.State.VelocityEnu.Length;
        Assert.True(vBraked < vClean - 12.0,
            $"Dive brakes did not meaningfully slow steep dive: braked={vBraked:F1} vs clean={vClean:F1} m/s");

        // Zero-allocation invariant on hot step path.
        long alloc = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 60; i++)
            {
                simBrakes.Step(diveCtrl, 1.0 / 60.0);
            }
        });
        Assert.Equal(0L, alloc);
    }

    private static double EquilibriumSpeed(AircraftDefinition d, double altM)
    {
        AtmosphereSample atm = Isa.Sample(altM);
        double weight = TestMassKg * Isa.Gravity;
        double power = d.EngineUnits[0].EnginePower!.PowerWattsAt(altM) * d.EngineUnits[0].PropellerEfficiency;
        double cap = d.EngineUnits[0].MaxStaticThrustN;
        double lo = 30.0, hi = 190.0;
        for (int i = 0; i < 100; i++)
        {
            double v = 0.5 * (lo + hi);
            double qbar = 0.5 * atm.DensityKgM3 * v * v;
            double cl = weight / (qbar * d.WingAreaM2);
            double aLo = -0.1, aHi = 0.3;
            for (int j = 0; j < 60; j++)
            {
                double m = 0.5 * (aLo + aHi);
                if (d.Table!.ClAt(m) < cl) aLo = m; else aHi = m;
            }
            double drag = qbar * d.WingAreaM2 * (d.Table!.CdAt(0.5 * (aLo + aHi)) + d.CdRadiator);
            double thrust = DeterministicMath.Clamp(power / v, 0.0, cap);
            if (thrust > drag) lo = v; else hi = v;
        }
        return 0.5 * (lo + hi);
    }

    private static double ClimbRate(AircraftDefinition d, double altM, double speedMs)
    {
        AtmosphereSample atm = Isa.Sample(altM);
        double weight = TestMassKg * Isa.Gravity;
        double power = d.EngineUnits[0].EnginePower!.PowerWattsAt(altM) * d.EngineUnits[0].PropellerEfficiency;
        double cap = d.EngineUnits[0].MaxStaticThrustN;
        double qbar = 0.5 * atm.DensityKgM3 * speedMs * speedMs;
        double cl = weight / (qbar * d.WingAreaM2);
        double aLo = -0.1, aHi = 0.3;
        for (int j = 0; j < 60; j++)
        {
            double m = 0.5 * (aLo + aHi);
            if (d.Table!.ClAt(m) < cl) aLo = m; else aHi = m;
        }
        double drag = qbar * d.WingAreaM2 * (d.Table!.CdAt(0.5 * (aLo + aHi)) + d.CdRadiator);
        double thrust = DeterministicMath.Clamp(power / speedMs, 0.0, cap);
        return (thrust - drag) * speedMs / weight;
    }
}
