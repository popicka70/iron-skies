using System;
using IronSkies.Game;

namespace IronSkies.FlightModel.Tests;

public class FleetCockpitLifeAndFxTests
{
    private static readonly string[] All26Aircraft =
    {
        "a20g", "ar234-b2", "b17g", "b24j", "b25j", "b26b",
        "bf109-f2", "bf109-g6", "bf109-k4", "bf110-g4", "c47", "fw190-a8", "fw190-d9",
        "halifax-b3", "he111-h16", "hs129", "il2m3", "il4", "ju52-3m", "ju87d", "ju88-a4", "lancaster-b1", "me262-a1a",
        "hurricane-mk2b", "la5fn", "la7", "mosquito-fb6", "p38j", "p39q", "p47b", "p47d-25", "p51d-25", "pe2", "po2", "spitfire-mk14", "spitfire-mk2a", "spitfire-mk9",
        "tempest-v", "tu2", "typhoon-1b", "wellington-bx", "ho229-v3", "me163-b1a", "yak1", "yak3", "yak9", "i16",
        "fokker-dr1", "albatros-dva", "nieuport-17", "sopwith-triplane", "sopwith-camel",
    };

    [Fact]
    public void SpitfireMk9CockpitLifeIsBitIdenticalToOriginalModel()
    {
        SpitfireCockpitMotionModel.PilotLifeState origState = default;
        SpitfireCockpitMotionModel.PilotLifeState fleetState = default;

        for (int i = 0; i < 120; i++)
        {
            double rpm = 750.0 + i * 18.0;
            double g = 1.0 + System.Math.Sin(i * 0.1) * 3.5;
            double beta = System.Math.Cos(i * 0.07) * 0.08;

            var expected = SpitfireCockpitMotionModel.StepPilotLife(ref origState, 1.0 / 60.0, rpm, g, beta, true);
            var actual = FleetCockpitLifeModel.StepPilotLife(ref fleetState, "spitfire-mk9", 1.0 / 60.0, rpm, 3000.0, g, beta, true);

            Assert.Equal(expected, actual);
        }
    }

    [Fact]
    public void CockpitLifeClassesCalibrateAmplitudeAcrossAirframeTypes()
    {
        Assert.Equal(FleetCockpitLifeModel.CockpitLifeClass.SpitfireShowcase,
            FleetCockpitLifeModel.ResolveProfile("spitfire-mk9").AirframeClass);
        Assert.Equal(FleetCockpitLifeModel.CockpitLifeClass.SinglePistonFighter,
            FleetCockpitLifeModel.ResolveProfile("p51d-25").AirframeClass);
        Assert.Equal(FleetCockpitLifeModel.CockpitLifeClass.TwinPistonFighter,
            FleetCockpitLifeModel.ResolveProfile("p38j").AirframeClass);
        Assert.Equal(FleetCockpitLifeModel.CockpitLifeClass.HeavyMultiEngine,
            FleetCockpitLifeModel.ResolveProfile("b17g").AirframeClass);
        Assert.Equal(FleetCockpitLifeModel.CockpitLifeClass.HeavyMultiEngine,
            FleetCockpitLifeModel.ResolveProfile("ju52-3m").AirframeClass);
        Assert.Equal(FleetCockpitLifeModel.CockpitLifeClass.Turbojet,
            FleetCockpitLifeModel.ResolveProfile("me262-a1a").AirframeClass);
        Assert.Equal(FleetCockpitLifeModel.CockpitLifeClass.Turbojet,
            FleetCockpitLifeModel.ResolveProfile("ar234-b2").AirframeClass);

        double PeakPanelY(string id, double rpm, double maxRpm, int engines)
        {
            SpitfireCockpitMotionModel.PilotLifeState state = default;
            double peak = 0.0;
            for (int i = 0; i < 180; i++)
            {
                var o = FleetCockpitLifeModel.StepPilotLife(
                    ref state, id, 1.0 / 60.0, rpm, maxRpm, 1.0, 0.0, true, engines, engines);
                peak = System.Math.Max(peak, System.Math.Abs(o.PanelOffsetY));
            }
            return peak;
        }

        double fighterPeak = PeakPanelY("p51d-25", 2600.0, 3000.0, 1);
        double bomberPeak = PeakPanelY("lancaster-b1", 2300.0, 2850.0, 4);
        double jetPeak = PeakPanelY("me262-a1a", 8200.0, 8700.0, 2);

        // Single fighter > damped heavy bomber > smooth low-amplitude turbojet > 0.
        Assert.True(fighterPeak > bomberPeak && bomberPeak > jetPeak && jetPeak > 0.00005);
        // All vibrations stay strictly subtle (< 2 mm) so instruments remain razor-sharp.
        Assert.True(fighterPeak < 0.0020);
        Assert.True(bomberPeak < 0.0010);
        Assert.True(jetPeak < 0.0005);
    }

    [Fact]
    public void All26AircraftHaveZeroVibrationWhenEngineOffOrDisabled()
    {
        foreach (string id in All26Aircraft)
        {
            SpitfireCockpitMotionModel.PilotLifeState state = default;
            var off = FleetCockpitLifeModel.StepPilotLife(ref state, id, 1.0 / 60.0, 0.0, 3000.0, 1.0, 0.0, true, 0, 1);
            Assert.Equal(0.0f, off.PanelOffsetX);
            Assert.Equal(0.0f, off.PanelOffsetY);
            Assert.Equal(0.0f, off.PanelOffsetZ);
            Assert.Equal(0.0f, off.EyeOffsetX);
            Assert.Equal(0.0f, off.EyeOffsetY);
            Assert.Equal(0.0f, off.EyeOffsetZ);

            var disabled = FleetCockpitLifeModel.StepPilotLife(ref state, id, 1.0 / 60.0, 2600.0, 3000.0, 4.5, 0.1, false, 1, 1);
            Assert.Equal(SpitfireCockpitMotionModel.PilotLifeOffsets.Zero, disabled);
        }
    }

    [Fact]
    public void FleetTracerBeltingUsesRealWeaponMassWhilePreservingSpitfire()
    {
        // Spitfire preserves exact slot 0/1 Hispano (1-in-4) & slot 2/3 Browning (1-in-5).
        for (int slot = 0; slot < 4; slot++)
        {
            for (int r = 0; r < 20; r++)
            {
                Assert.Equal(
                    SpitfireCombatFxModel.ClassifyTracer(slot, r),
                    FleetCombatFxModel.ClassifyTracer("spitfire-mk9", slot, r, slot < 2 ? 0.13 : 0.046));
            }
        }

        // P-51D slot 0 is a .50 M2 (0.046 kg) -> MG belting (1-in-5), NOT cannon!
        Assert.Equal(SpitfireCombatFxModel.TracerKind.BrowningMg,
            FleetCombatFxModel.ClassifyTracer("p51d-25", 0, 0, 0.046).Kind);
        Assert.Equal(SpitfireCombatFxModel.TracerKind.None,
            FleetCombatFxModel.ClassifyTracer("p51d-25", 0, 4, 0.046).Kind);
        Assert.Equal(SpitfireCombatFxModel.TracerKind.BrowningMg,
            FleetCombatFxModel.ClassifyTracer("p51d-25", 0, 5, 0.046).Kind);

        // Me 262 slot 3 is a 30 mm MK 108 (0.33 kg) -> heavy cannon belting (1-in-4), thicker streak.
        var mk108 = FleetCombatFxModel.ClassifyTracer("me262-a1a", 3, 4, 0.33);
        Assert.Equal(SpitfireCombatFxModel.TracerKind.Hispano20mm, mk108.Kind);
        Assert.True(mk108.ThicknessM > 0.10f);
    }

    [Fact]
    public void ContrailEmittersClearFuselageForCenterlineAndOutboardEngines()
    {
        // Ju 52/3m: nose centreline engine clears tailplane; wing engines stay outboard.
        var ju52Bounds = new FleetCombatFxModel.AirframeFxBounds(-14.62f, 14.62f, -2.65f, 3.23f, -5.00f, 13.90f, 14.62f, 0.65f, 1.15f);
        var noseOrigin = FleetCombatFxModel.ComputeContrailOriginGodot(
            new SpitfireCombatFxModel.Vec3F(0.0f, 0.30f, -4.54f), in ju52Bounds, isJet: false, meanChordM: 3.78f);
        var portOrigin = FleetCombatFxModel.ComputeContrailOriginGodot(
            new SpitfireCombatFxModel.Vec3F(-3.95f, -0.66f, -3.02f), in ju52Bounds, isJet: false, meanChordM: 3.78f);
        var stbdOrigin = FleetCombatFxModel.ComputeContrailOriginGodot(
            new SpitfireCombatFxModel.Vec3F(3.95f, -0.66f, -3.02f), in ju52Bounds, isJet: false, meanChordM: 3.78f);

        Assert.True(noseOrigin.Z > 13.0f, $"Ju 52 centreline contrail must clear tailplane (Z={noseOrigin.Z})");
        Assert.Equal(-3.95f, portOrigin.X, precision: 3);
        Assert.Equal(3.95f, stbdOrigin.X, precision: 3);
        Assert.True(portOrigin.Z > 1.0f);

        // Me 262 twin jet nacelles emit aft of the Jumo 004 pods.
        var me262Bounds = new FleetCombatFxModel.AirframeFxBounds(-6.33f, 6.33f, -1.93f, 1.73f, -3.95f, 6.65f, 6.33f, -0.16f, 1.10f);
        var jetL = FleetCombatFxModel.ComputeContrailOriginGodot(
            new SpitfireCombatFxModel.Vec3F(-2.22f, -0.77f, -1.56f), in me262Bounds, isJet: true, meanChordM: 1.72f);
        Assert.Equal(-2.22f, jetL.X, precision: 3);
        Assert.InRange(jetL.Z, 2.0f, 2.6f);
    }

    [Fact]
    public void PropTipVapourWorksForLowRpmMultiEnginesAndSkipsJets()
    {
        // Jets always 0.
        Assert.Equal(0.0f, FleetCombatFxModel.ComputePropTipVapourIntensity(
            altitudeMeters: 100.0, speedMs: 60.0, engineRpm: 8500.0, engineMaxRpm: 8700.0,
            isJet: true, engineInactive: false, relativeHumidity: 0.95));

        // Ju 52/3m at humid takeoff (1950 / 2050 RPM) -> active!
        float ju52Vap = FleetCombatFxModel.ComputePropTipVapourIntensity(
            altitudeMeters: 50.0, speedMs: 42.0, engineRpm: 1950.0, engineMaxRpm: 2050.0,
            isJet: false, engineInactive: false, relativeHumidity: 0.92);
        Assert.InRange(ju52Vap, 0.5f, 1.0f);

        // Dry air -> strictly 0.
        Assert.Equal(0.0f, FleetCombatFxModel.ComputePropTipVapourIntensity(
            altitudeMeters: 50.0, speedMs: 42.0, engineRpm: 2800.0, engineMaxRpm: 3000.0,
            isJet: false, engineInactive: false, relativeHumidity: 0.55));
    }

    [Fact]
    public void HitProjectionScalesToHeavyBomberWingspan()
    {
        var b17Bounds = new FleetCombatFxModel.AirframeFxBounds(-15.81f, 15.81f, -3.75f, 3.74f, -6.18f, 16.54f, 15.81f, 0.39f, 1.56f);
        var outerWingHit = FleetCombatFxModel.ProjectHitPointToBounds(bodyX: -1.4, bodyY: 12.2, bodyZ: -0.9, in b17Bounds);
        Assert.InRange(outerWingHit.PositionGodot.X, 11.5f, 13.0f);
        Assert.True(MathF.Abs(outerWingHit.NormalGodot.Y) > 0.9f);
    }

    [Fact]
    public void FleetCockpitLifeAndCombatFxModelsAreAllocationFree()
    {
        SpitfireCockpitMotionModel.PilotLifeState state = default;
        var b17Bounds = new FleetCombatFxModel.AirframeFxBounds(-15.81f, 15.81f, -3.75f, 3.74f, -6.18f, 16.54f, 15.81f, 0.39f, 1.56f);
        var prop = new SpitfireCombatFxModel.Vec3F(-3.22f, -0.52f, -3.28f);

        // Warmup JIT.
        _ = FleetCockpitLifeModel.StepPilotLife(ref state, "b17g", 0.016, 2200.0, 2500.0, 1.5, 0.02, true, 4, 4);
        _ = FleetCockpitLifeModel.StepPilotLife(ref state, "me262-a1a", 0.016, 7800.0, 8700.0, 2.5, -0.01, true, 2, 2);
        _ = FleetCombatFxModel.ClassifyTracer("p51d-25", 0, 5, 0.046);
        _ = FleetCombatFxModel.ComputeContrailOriginGodot(prop, in b17Bounds, false, 4.17f);
        _ = FleetCombatFxModel.ComputePropTipVapourIntensity(120.0, 50.0, 2300.0, 2500.0, false, false, 0.90);
        _ = FleetCombatFxModel.ProjectHitPointToBounds(1.0, 10.0, -0.5, in b17Bounds);

        long before = GC.GetAllocatedBytesForCurrentThread();
        for (int i = 0; i < 200; i++)
        {
            _ = FleetCockpitLifeModel.StepPilotLife(ref state, "b17g", 0.016, 2200.0, 2500.0, 1.5, 0.02, true, 4, 4);
            _ = FleetCockpitLifeModel.StepPilotLife(ref state, "me262-a1a", 0.016, 7800.0, 8700.0, 2.5, -0.01, true, 2, 2);
            _ = FleetCombatFxModel.ClassifyTracer("p51d-25", i & 5, i, 0.046);
            _ = FleetCombatFxModel.ComputeContrailOriginGodot(prop, in b17Bounds, false, 4.17f);
            _ = FleetCombatFxModel.ComputePropTipVapourIntensity(120.0, 50.0, 2300.0, 2500.0, false, false, 0.90);
            _ = FleetCombatFxModel.ProjectHitPointToBounds(1.0, 10.0, -0.5, in b17Bounds);
        }
        long after = GC.GetAllocatedBytesForCurrentThread();
        Assert.Equal(0L, after - before);
    }
}
