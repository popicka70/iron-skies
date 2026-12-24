using System;
using System.IO;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;
using IronSkies.Game;

namespace IronSkies.FlightModel.Tests;

public sealed class MuzzleFlashVisualModelTests
{
    private static AircraftDefinition LoadAircraft(string id)
    {
        string dir = Path.Combine(AppContext.BaseDirectory, "aircraft", id);
        return AircraftLoader.LoadFromDirectory(dir);
    }

    [Fact]
    public void DeriveArchetype_MapsFleetAircraftToHistoricalArchetypesAtoG_WithZeroJsonEdits()
    {
        // A: Recessed wing/nose ports (P-51D, Hurricane Mk IIb, Tempest V, Me 262)
        AircraftDefinition p51 = LoadAircraft("p51d-25");
        Assert.All(p51.Weapons, w => Assert.Equal(MuzzleMountArchetype.RecessedWingPort, MuzzleFlashVisualModel.DeriveArchetype(w)));

        AircraftDefinition hurricane = LoadAircraft("hurricane-mk2b");
        Assert.Equal(12, hurricane.Weapons.Length);
        Assert.All(hurricane.Weapons, w => Assert.Equal(MuzzleMountArchetype.RecessedWingPort, MuzzleFlashVisualModel.DeriveArchetype(w)));

        AircraftDefinition tempest = LoadAircraft("tempest-v");
        Assert.All(tempest.Weapons, w => Assert.Equal(MuzzleMountArchetype.RecessedWingPort, MuzzleFlashVisualModel.DeriveArchetype(w)));

        AircraftDefinition me262 = LoadAircraft("me262-a1a");
        Assert.All(me262.Weapons, w => Assert.Equal(MuzzleMountArchetype.RecessedWingPort, MuzzleFlashVisualModel.DeriveArchetype(w, isJet: true)));

        // B: Protruding wing cannons (Spitfire Mk IX Hispanos, Typhoon Mk Ib, Fw 190 A-8 outer)
        AircraftDefinition spit9 = LoadAircraft("spitfire-mk9");
        Assert.Equal(MuzzleMountArchetype.ProtrudingWingCannon, MuzzleFlashVisualModel.DeriveArchetype(spit9.Weapons[0]));
        Assert.Equal(MuzzleMountArchetype.RecessedWingPort, MuzzleFlashVisualModel.DeriveArchetype(spit9.Weapons[2]));

        AircraftDefinition typhoon = LoadAircraft("typhoon-1b");
        Assert.All(typhoon.Weapons, w => Assert.Equal(MuzzleMountArchetype.ProtrudingWingCannon, MuzzleFlashVisualModel.DeriveArchetype(w)));

        // C & D: Synchronized cowl/root (C) and Prop-hub Motorkanone (D)
        AircraftDefinition bf109k4 = LoadAircraft("bf109-k4");
        Assert.Equal(MuzzleMountArchetype.PropHubMotorkanone, MuzzleFlashVisualModel.DeriveArchetype(bf109k4.Weapons[0]));
        Assert.Equal(MuzzleMountArchetype.SyncCowlOrWingRoot, MuzzleFlashVisualModel.DeriveArchetype(bf109k4.Weapons[1]));
        Assert.Equal(MuzzleMountArchetype.SyncCowlOrWingRoot, MuzzleFlashVisualModel.DeriveArchetype(bf109k4.Weapons[2]));

        AircraftDefinition fw190a8 = LoadAircraft("fw190-a8");
        Assert.Equal(MuzzleMountArchetype.SyncCowlOrWingRoot, MuzzleFlashVisualModel.DeriveArchetype(fw190a8.Weapons[0]));
        Assert.Equal(MuzzleMountArchetype.SyncCowlOrWingRoot, MuzzleFlashVisualModel.DeriveArchetype(fw190a8.Weapons[2]));
        Assert.Equal(MuzzleMountArchetype.ProtrudingWingCannon, MuzzleFlashVisualModel.DeriveArchetype(fw190a8.Weapons[4]));

        // E: Exposed nose / cheek battery (P-38J, Mosquito)
        AircraftDefinition p38 = LoadAircraft("p38j");
        Assert.All(p38.Weapons, w => Assert.Equal(MuzzleMountArchetype.ExposedNoseOrCheek, MuzzleFlashVisualModel.DeriveArchetype(w)));

        AircraftDefinition mosq = LoadAircraft("mosquito-fb6");
        Assert.All(mosq.Weapons, w => Assert.Equal(MuzzleMountArchetype.ExposedNoseOrCheek, MuzzleFlashVisualModel.DeriveArchetype(w)));

        // F: Defensive bomber turret
        Assert.Equal(MuzzleMountArchetype.BomberTurret, MuzzleFlashVisualModel.DeriveTurretArchetype());
        Assert.Equal(MuzzleMountArchetype.NightFlashHider, MuzzleFlashVisualModel.DeriveTurretArchetype("G"));

        // G: Night-fighter flash hiders (Bf 110 G-4 Glimmspur nose battery)
        AircraftDefinition bf110 = LoadAircraft("bf110-g4");
        Assert.All(bf110.Weapons, w => Assert.Equal(MuzzleMountArchetype.NightFlashHider, MuzzleFlashVisualModel.DeriveArchetype(w)));

        // Optional explicit MuzzleArchetype override takes precedence over auto-derivation.
        var explicitOverride = new WeaponDefinition
        {
            Name = "Override Test",
            MuzzleArchetype = "G",
        };
        Assert.Equal(MuzzleMountArchetype.NightFlashHider, MuzzleFlashVisualModel.DeriveArchetype(explicitOverride));
    }

    [Fact]
    public void SlipstreamTasQuenching_ReducesForwardReachMonotonically()
    {
        Assert.Equal(0.0f, MuzzleFlashVisualModel.ComputeSlipstreamFactor(0.0));
        Assert.Equal(1.0f, MuzzleFlashVisualModel.ComputeSlipstreamFactor(150.0), precision: 4);
        Assert.Equal(1.4f, MuzzleFlashVisualModel.ComputeSlipstreamFactor(300.0), precision: 4);

        float reach0 = MuzzleFlashVisualModel.ComputeForwardReachScale(0.0);
        float reach100 = MuzzleFlashVisualModel.ComputeForwardReachScale(100.0);
        float reach150 = MuzzleFlashVisualModel.ComputeForwardReachScale(150.0);
        float reach210 = MuzzleFlashVisualModel.ComputeForwardReachScale(210.0);

        Assert.Equal(1.0f, reach0, precision: 4);
        Assert.Equal(0.45f, reach150, precision: 4);
        Assert.True(reach0 > reach100 && reach100 > reach150 && reach150 > reach210);

        MuzzleFlashSample staticShot = MuzzleFlashVisualModel.EvaluateFlash(
            MuzzleMountArchetype.ProtrudingWingCannon, 20.0, tasMs: 0.0, sunElevationDeg: -8.0f, ageSeconds: 0.002f);
        MuzzleFlashSample cruiseShot = MuzzleFlashVisualModel.EvaluateFlash(
            MuzzleMountArchetype.ProtrudingWingCannon, 20.0, tasMs: 150.0, sunElevationDeg: -8.0f, ageSeconds: 0.002f);
        Assert.True(cruiseShot.Visible && staticShot.Visible);
        Assert.True(cruiseShot.ForwardLengthMeters < staticShot.ForwardLengthMeters * 0.65f);
    }

    [Fact]
    public void DaylightSuppression_CapsRecessedOpacityAt12Percent_DurationAt16ms_AndZeroOmniLight()
    {
        // Recessed wing ports (P-51D .50, Hurricane .303) in bright daylight (> +12 deg).
        foreach (double cal in new[] { 7.7, 12.7, 20.0, 30.0 })
        {
            float dur = MuzzleFlashVisualModel.ComputeDurationSeconds(cal, sunElevationDeg: 35.0f);
            Assert.True(dur <= 0.016001f, $"Daylight duration for {cal} mm was {dur} s (> 16 ms)");

            MuzzleFlashSample s0 = MuzzleFlashVisualModel.EvaluateFlash(
                MuzzleMountArchetype.RecessedWingPort, cal, tasMs: 140.0, sunElevationDeg: 35.0f, ageSeconds: 0.0f);
            Assert.True(s0.Visible);
            Assert.True(s0.Intensity <= 0.12f, $"Recessed daylight opacity for {cal} mm was {s0.Intensity} (> 12%)");

            // Steep convex decay (pow(norm, 2.0)): at half-life intensity <= 26% of peak.
            MuzzleFlashSample sHalf = MuzzleFlashVisualModel.EvaluateFlash(
                MuzzleMountArchetype.RecessedWingPort, cal, tasMs: 140.0, sunElevationDeg: 35.0f, ageSeconds: dur * 0.5f);
            Assert.True(sHalf.Intensity <= s0.Intensity * 0.27f);

            // Strictly off past daylight duration.
            MuzzleFlashSample sEnd = MuzzleFlashVisualModel.EvaluateFlash(
                MuzzleMountArchetype.RecessedWingPort, cal, tasMs: 140.0, sunElevationDeg: 35.0f, ageSeconds: dur);
            Assert.False(sEnd.Visible);

            // Zero daylight embers and zero daylight OmniLight3D energy.
            Assert.Equal(0, MuzzleFlashVisualModel.ComputeNightEmberCount(MuzzleMountArchetype.RecessedWingPort, cal, 35.0f));
            var light = CombatLightingModel.ComputeMuzzleFlashLight(35.0f, (float)cal, 1.0f, 1.0, s0.BounceLightScale);
            Assert.False(light.Active);
            Assert.Equal(0.0f, light.Energy);
        }

        // Prominent cordite smoke in daylight, attenuated to dim silhouette at night.
        CorditePuffSample dayPuff = MuzzleFlashVisualModel.EvaluateCorditePuff(
            MuzzleMountArchetype.RecessedWingPort, 12.7, tasMs: 140.0, sunElevationDeg: 35.0f);
        CorditePuffSample nightPuff = MuzzleFlashVisualModel.EvaluateCorditePuff(
            MuzzleMountArchetype.RecessedWingPort, 12.7, tasMs: 140.0, sunElevationDeg: -8.0f);
        Assert.True(dayPuff.Opacity > nightPuff.Opacity * 4.0f);
    }

    [Fact]
    public void NightRegime_CompactShearedFlashes_WarmBounceLight_Embers_AndFlashHiderMuting()
    {
        float dur77 = MuzzleFlashVisualModel.ComputeDurationSeconds(7.7, -8.0f);
        float dur30 = MuzzleFlashVisualModel.ComputeDurationSeconds(30.0, -8.0f);
        Assert.InRange(dur77, 0.020f, 0.032f);
        Assert.InRange(dur30, 0.020f, 0.032f);
        Assert.True(dur30 > dur77);

        // Exposed / turret / cowl mounts produce strong night flash + embers + bounce light.
        MuzzleFlashSample cowlNight = MuzzleFlashVisualModel.EvaluateFlash(
            MuzzleMountArchetype.SyncCowlOrWingRoot, 20.0, tasMs: 140.0, sunElevationDeg: -8.0f, ageSeconds: 0.002f);
        MuzzleFlashSample hiderNight = MuzzleFlashVisualModel.EvaluateFlash(
            MuzzleMountArchetype.NightFlashHider, 20.0, tasMs: 140.0, sunElevationDeg: -8.0f, ageSeconds: 0.002f);

        Assert.True(cowlNight.Visible && hiderNight.Visible);
        Assert.True(cowlNight.Intensity > 0.65f);
        Assert.InRange(hiderNight.Intensity, 0.15f, 0.36f);
        Assert.True(hiderNight.SuppressWhiteCore);
        Assert.False(cowlNight.SuppressWhiteCore);
        Assert.True(hiderNight.BounceLightScale <= 0.16f);

        var cowlLight = CombatLightingModel.ComputeMuzzleFlashLight(-8.0f, 20.0f, cowlNight.Intensity, 0.0, cowlNight.BounceLightScale);
        var hiderLight = CombatLightingModel.ComputeMuzzleFlashLight(-8.0f, 20.0f, hiderNight.Intensity, 0.0, hiderNight.BounceLightScale);
        Assert.True(cowlLight.Active && cowlLight.Energy > hiderLight.Energy * 8.0f);

        int embers = MuzzleFlashVisualModel.ComputeNightEmberCount(MuzzleMountArchetype.BomberTurret, 12.7, -8.0f);
        Assert.InRange(embers, 3, 8);
    }

    [Fact]
    public void SteadyStateEvaluation_AllocatesZeroBytes()
    {
        float sink = 0.0f;
        void Run()
        {
            for (int i = 0; i < 200; i++)
            {
                var arch = (MuzzleMountArchetype)(i % 7);
                double cal = (i & 3) switch { 0 => 7.7, 1 => 12.7, 2 => 20.0, _ => 30.0 };
                float elev = -10.0f + (i % 40);
                var flash = MuzzleFlashVisualModel.EvaluateFlash(arch, cal, 140.0, elev, 0.004f);
                var puff = MuzzleFlashVisualModel.EvaluateCorditePuff(arch, cal, 140.0, elev);
                int embers = MuzzleFlashVisualModel.ComputeNightEmberCount(arch, cal, elev);
                sink += flash.Intensity + flash.ForwardLengthMeters + puff.Opacity + embers;
            }
        }

        Run();
        long allocated = AllocationProbe.MinAllocatedBytes(Run);
        Assert.Equal(0L, allocated);
        Assert.True(float.IsFinite(sink));
    }
}
