using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.Game;

namespace IronSkies.FlightModel.Tests;

public sealed class SpitfireCombatFxTests
{
    [Fact]
    public void Raf1944TracerBelting_FollowsHispano1In4AndBrowning1In5()
    {
        int cannonTracers = 0;
        int mgTracers = 0;
        for (int r = 0; r < 40; r++)
        {
            var c = SpitfireCombatFxModel.ClassifyTracer(slotIndex: 0, roundIndex: r);
            if (c.Kind == SpitfireCombatFxModel.TracerKind.Hispano20mm)
            {
                cannonTracers++;
                Assert.True(c.ThicknessM > 0.05f);
                Assert.True(c.TailSeconds > 0.02f);
            }
            else
            {
                Assert.Equal(SpitfireCombatFxModel.TracerKind.None, c.Kind);
            }

            var m = SpitfireCombatFxModel.ClassifyTracer(slotIndex: 2, roundIndex: r);
            if (m.Kind == SpitfireCombatFxModel.TracerKind.BrowningMg)
            {
                mgTracers++;
                Assert.True(m.ThicknessM > 0.03f && m.ThicknessM < 0.085f);
                Assert.True(m.CoreR > m.CoreB);
            }
            else
            {
                Assert.Equal(SpitfireCombatFxModel.TracerKind.None, m.Kind);
            }
        }

        Assert.Equal(10, cannonTracers); // 40 / 4 = 10
        Assert.Equal(8, mgTracers);      // 40 / 5 = 8
    }

    [Fact]
    public void SpitfireMk9DataMuzzlesAndChutes_AreMirrorSymmetricAndMatchCWingPorts()
    {
        AircraftDefinition def = AircraftLoader.LoadFromDirectory("aircraft/spitfire-mk9");
        Assert.Equal(4, def.Weapons.Length);

        Vec3 lCan = def.Weapons[0].MuzzleOffsetBody;
        Vec3 rCan = def.Weapons[1].MuzzleOffsetBody;
        Assert.Equal(-lCan.Y, rCan.Y, precision: 4);
        Assert.Equal(lCan.X, rCan.X, precision: 4);
        Assert.Equal(lCan.Z, rCan.Z, precision: 4);
        Assert.Equal(1.830, rCan.Y, precision: 3);

        // Outboard Browning slot declares both C-wing leading-edge visual ports in data.
        Vec3[]? lPorts = def.Weapons[2].VisualMuzzlesBody;
        Vec3[]? rPorts = def.Weapons[3].VisualMuzzlesBody;
        Assert.NotNull(lPorts);
        Assert.NotNull(rPorts);
        Assert.Equal(2, lPorts!.Length);
        Assert.Equal(2, rPorts!.Length);
        Assert.True(lPorts[1].Y < lPorts[0].Y);
        Assert.Equal(-lPorts[0].Y, rPorts[0].Y, precision: 4);
        Assert.Equal(-lPorts[1].Y, rPorts[1].Y, precision: 4);

        Assert.NotNull(def.Weapons[0].ChuteOffsetBody);
        Assert.NotNull(def.Weapons[1].ChuteOffsetBody);
        Vec3 lChute = def.Weapons[0].ChuteOffsetBody!.Value;
        Vec3 rChute = def.Weapons[1].ChuteOffsetBody!.Value;
        Assert.Equal(-lChute.Y, rChute.Y, precision: 4);
        Assert.True(lChute.Z > lCan.Z); // Body +Z is down: ejection chute is under the wing.
    }

    [Fact]
    public void HitPointProjection_ProjectsFuselageAndWingOntoMh434Surface()
    {
        // Wing hit on port side (body +Y = right, so port = -2.2 m).
        var wingHit = SpitfireCombatFxModel.ProjectHitPointToAirframe(bodyX: 1.2, bodyY: -2.2, bodyZ: -0.5);
        Assert.InRange(wingHit.PositionGodot.X, -2.5f, -1.9f);
        Assert.True(wingHit.NormalGodot.Y > 0.9f);
        AssertUnit(wingHit.NormalGodot);

        // Fuselage hit on starboard cowling (body +X = +2.8 forward, +Y = +0.4 right, +Z = -0.3 up).
        var cowlHit = SpitfireCombatFxModel.ProjectHitPointToAirframe(bodyX: 2.8, bodyY: 0.4, bodyZ: -0.3);
        Assert.InRange(cowlHit.PositionGodot.X, 0.25f, 0.45f);
        Assert.InRange(cowlHit.PositionGodot.Z, -3.1f, -2.5f);
        Assert.True(cowlHit.NormalGodot.X > 0.8f);
        AssertUnit(cowlHit.NormalGodot);
    }

    [Fact]
    public void DamagePlumes_ProgressFromCleanToGlycolOilAndFire()
    {
        var clean = SpitfireCombatFxModel.ComputeDamagePlumes(0.0, 1.0, 0.0, 0.0, 0.0, 82.0, false);
        Assert.Equal(0.0f, clean.GlycolIntensity);
        Assert.Equal(0.0f, clean.OilSmokeIntensity);
        Assert.Equal(0.0f, clean.EngineFireIntensity);

        // Moderate engine damage (0.30) -> glycol steam active, no oil smoke or fire yet.
        var glycolOnly = SpitfireCombatFxModel.ComputeDamagePlumes(0.30, 0.80, 0.0, 0.30, 0.0, 95.0, false);
        Assert.True(glycolOnly.GlycolIntensity > 0.25f);
        Assert.Equal(0.0f, glycolOnly.OilSmokeIntensity);
        Assert.Equal(0.0f, glycolOnly.EngineFireIntensity);

        // Heavy engine damage (0.65) -> both glycol and dark oil smoke, no fire yet.
        var heavy = SpitfireCombatFxModel.ComputeDamagePlumes(0.65, 0.50, 0.20, 0.70, 0.0, 118.0, false);
        Assert.True(heavy.GlycolIntensity > 0.8f);
        Assert.True(heavy.OilSmokeIntensity > 0.5f);
        Assert.Equal(0.0f, heavy.EngineFireIntensity);

        // Active fire + seized engine -> fire + heavy oil smoke.
        var burning = SpitfireCombatFxModel.ComputeDamagePlumes(0.99, 0.20, 0.80, 1.0, 0.75, 130.0, true);
        Assert.True(burning.EngineFireIntensity > 0.9f);
        Assert.True(burning.OilSmokeIntensity >= 0.85f);
        Assert.True(burning.EngineSeized);
    }

    [Fact]
    public void Condensation_OffBelowThresholdsAndActiveAtHighGAndAltitude()
    {
        // Level 1 g cruise at 500 m in calm clear air -> everything strictly off.
        double calmRh = SpitfireCombatFxModel.EstimateHumidityFromWeather(80.0, "calm");
        var level = SpitfireCombatFxModel.ComputeCondensation(500.0, 125.0, 1.0, 2600.0, 800_000.0, false, calmRh);
        Assert.Equal(0.0f, level.WingtipVortexIntensity);
        Assert.Equal(0.0f, level.ContrailIntensity);
        Assert.Equal(0.0f, level.PropTipVapourIntensity);

        // High-g 5.2 g turn at 800 m -> strong wingtip vortices, no contrails.
        var highG = SpitfireCombatFxModel.ComputeCondensation(800.0, 135.0, 5.2, 2800.0, 1_100_000.0, false, 0.72);
        Assert.True(highG.WingtipVortexIntensity > 0.65f);
        Assert.Equal(0.0f, highG.ContrailIntensity);

        // On ground even with high load -> vortices & contrails strictly off.
        var ground = SpitfireCombatFxModel.ComputeCondensation(20.0, 65.0, 4.5, 2800.0, 1_100_000.0, true, 0.90);
        Assert.Equal(0.0f, ground.WingtipVortexIntensity);
        Assert.Equal(0.0f, ground.ContrailIntensity);
        Assert.True(ground.PropTipVapourIntensity > 0.4f); // Humid high-RPM ground/takeoff tip vapour.

        // High altitude 8,800 m (~28,900 ft, ISA -42.2 C) with running Merlin -> contrails on, vortices off.
        var highAlt = SpitfireCombatFxModel.ComputeCondensation(8800.0, 130.0, 1.0, 2600.0, 500_000.0, false, calmRh);
        Assert.Equal(0.0f, highAlt.WingtipVortexIntensity);
        Assert.True(highAlt.ContrailIntensity > 0.9f);

        // Below Schmidt-Appleman threshold (7,000 m) -> contrails strictly off.
        var midAlt = SpitfireCombatFxModel.ComputeCondensation(7000.0, 130.0, 1.0, 2600.0, 500_000.0, false, calmRh);
        Assert.Equal(0.0f, midAlt.ContrailIntensity);

        // High altitude with engine off -> contrails strictly off.
        var deadHigh = SpitfireCombatFxModel.ComputeCondensation(9000.0, 120.0, 1.0, 0.0, 0.0, false, calmRh);
        Assert.Equal(0.0f, deadHigh.ContrailIntensity);
    }

    [Fact]
    public void GroundDetail_OleoWheelSpinAndPropPitchBehavePhysically()
    {
        // Oleo: airborne = droop (-0.075 m), static rest (0.214 m / 15 kN) = 0.0 m, hard hit = +compress, retracted = 0.0 m.
        Assert.Equal(SpitfireExteriorMotionModel.OleoAirborneDroopM,
            SpitfireExteriorMotionModel.ComputeOleoOffsetM(0.0, 0.0, 1.0), precision: 4);
        Assert.Equal(0.0f,
            SpitfireExteriorMotionModel.ComputeOleoOffsetM(
                SpitfireExteriorMotionModel.OleoStaticReferenceM,
                SpitfireExteriorMotionModel.OleoStaticReferenceLoadN, 1.0), precision: 4);
        float hardHit = SpitfireExteriorMotionModel.ComputeOleoOffsetM(0.36, 26_000.0, 1.0);
        Assert.InRange(hardHit, 0.07f, SpitfireExteriorMotionModel.OleoMaxCompressUpM + 0.001f);
        Assert.Equal(0.0f, SpitfireExteriorMotionModel.ComputeOleoOffsetM(0.0, 0.0, 0.5), precision: 4);

        // Wheel spin: rolling forward in Godot -Z gives negative X angular velocity.
        var wheel = default(SpitfireExteriorMotionModel.WheelSpinState);
        float angle1 = SpitfireExteriorMotionModel.StepWheelSpinRad(
            ref wheel, 0.1, forwardSpeedMs: 10.0, wheelInContact: true, brake: 0.0, gearPosition: 1.0,
            tyreRadiusM: SpitfireExteriorMotionModel.MainTyreRadiusM);
        Assert.True(wheel.AngularVelocityRadPerSec < -30.0f);
        Assert.True(angle1 < 0.0f);

        // Airborne spin-down reduces angular speed toward 0.
        float beforeSpinDown = System.Math.Abs(wheel.AngularVelocityRadPerSec);
        for (int i = 0; i < 30; i++)
        {
            SpitfireExteriorMotionModel.StepWheelSpinRad(
                ref wheel, 0.1, forwardSpeedMs: 60.0, wheelInContact: false, brake: 0.0, gearPosition: 1.0,
                tyreRadiusM: SpitfireExteriorMotionModel.MainTyreRadiusM);
        }
        Assert.True(System.Math.Abs(wheel.AngularVelocityRadPerSec) < beforeSpinDown * 0.5f);

        // Prop blade pitch: fine on ground (0 deg delta), coarser at high speed, feathered = +55 deg.
        Assert.Equal(0.0f, SpitfireExteriorMotionModel.ComputePropBladePitchDeltaDeg(0.0, 700.0, false), precision: 4);
        float cruisePitch = SpitfireExteriorMotionModel.ComputePropBladePitchDeltaDeg(140.0, 2600.0, false);
        Assert.InRange(cruisePitch, 10.0f, SpitfireExteriorMotionModel.PropMaxCoarseDeltaDeg);
        Assert.Equal(SpitfireExteriorMotionModel.PropFeatheredDeltaDeg,
            SpitfireExteriorMotionModel.ComputePropBladePitchDeltaDeg(100.0, 0.0, true), precision: 4);
    }

    [Fact]
    public void SimulatorTelemetry_RecordsWeaponSlotsHitPointsAndGearLoads()
    {
        AircraftDefinition def = AircraftLoader.LoadFromDirectory("aircraft/spitfire-mk9");
        var groundSim = new AircraftSimulator(def, AircraftState.CreateOnGround(def, 0.0));
        for (int i = 0; i < 240; i++)
        {
            groundSim.Step(new Controls(Throttle: 0.0, Brake: 1.0, GearDown: 1.0), 1.0 / 240.0);
        }

        Assert.Equal(3, groundSim.GearLegCount);
        Assert.True(groundSim.LastGearNormalLoadAt(0) > 5_000.0);
        Assert.True(groundSim.LastGearNormalLoadAt(1) > 5_000.0);
        Assert.True(groundSim.LastGearCompressionAt(0) > 0.05);

        // Firing telemetry: slots 0..3 increment FiredCount and tag Projectile.SlotIndex/RoundIndex.
        var airSim = new AircraftSimulator(def, AircraftState.CreateAirborne(def, 500.0, 120.0));
        Assert.Equal(4, airSim.Weapons.SlotCount);
        int initialAmmo0 = airSim.Weapons.SlotAmmo(0);
        airSim.Step(new Controls(Throttle: 0.8, Fire: true), 1.0 / 240.0);
        Assert.Equal(initialAmmo0 - 1, airSim.Weapons.SlotAmmo(0));
        Assert.Equal(1, airSim.Weapons.SlotFiredCount(0));
        Assert.True(airSim.Weapons.Projectiles.Count >= 4);
        Assert.Equal(0, airSim.Weapons.Projectiles[0].SlotIndex);
        Assert.Equal(0, airSim.Weapons.Projectiles[0].RoundIndex);

        // Hit point ring buffer populated by ApplyZoneDamage without allocation.
        var target = new DamageTarget { Position = new Vec3(0, 0, 500), Static = false };
        WeaponSystem.ApplyZoneDamage(target, new Vec3(2.0, 0.5, 500.2), 10.0);
        Assert.Equal(1, target.HitPointCount);
        Assert.Equal(1, target.HitPointTotal);
        Vec3 recorded = target.HitPointBody(0);
        Assert.Equal(2.0, recorded.X, precision: 4);
    }

    [Fact]
    public void CombatFxAndGroundDetailMappings_DoNotAllocate()
    {
        var wheel = default(SpitfireExteriorMotionModel.WheelSpinState);
        for (int i = 0; i < 1_000; i++)
        {
            _ = SpitfireCombatFxModel.ClassifyTracer(i & 3, i);
            _ = SpitfireCombatFxModel.ProjectHitPointToAirframe(1.5, -1.2, 0.1);
            _ = SpitfireCombatFxModel.ComputeDamagePlumes(0.4, 0.7, 0.1, 0.4, 0.1, 105.0, false);
            _ = SpitfireCombatFxModel.ComputeCondensation(8500.0, 130.0, 4.5, 2600.0, 700_000.0, false, 0.75);
            _ = SpitfireExteriorMotionModel.ComputeOleoOffsetM(0.22, 16_000.0, 1.0);
            _ = SpitfireExteriorMotionModel.StepWheelSpinRad(ref wheel, 1.0 / 60.0, 20.0, true, 0.0, 1.0, 0.3143f);
            _ = SpitfireExteriorMotionModel.ComputePropBladePitchDeltaDeg(120.0, 2400.0, false);
        }

        float sink = 0.0f;
        long allocated = AllocationProbe.MinAllocatedBytes(() =>
        {
            var probeWheel = wheel;
            sink = 0.0f;
            for (int i = 0; i < 10_000; i++)
            {
                var tr = SpitfireCombatFxModel.ClassifyTracer(i & 3, i);
                var hit = SpitfireCombatFxModel.ProjectHitPointToAirframe((i % 7) - 3.0, (i % 9) - 4.0, 0.1);
                var dmg = SpitfireCombatFxModel.ComputeDamagePlumes((i % 100) * 0.01, 0.8, 0.1, 0.4, 0.2, 100.0, false);
                var cnd = SpitfireCombatFxModel.ComputeCondensation(500.0 + (i % 9000), 120.0, 1.0 + (i % 6), 2500.0, 800_000.0, false, 0.7);
                float oleo = SpitfireExteriorMotionModel.ComputeOleoOffsetM(0.2 + (i % 10) * 0.01, 15_000.0, 1.0);
                float spin = SpitfireExteriorMotionModel.StepWheelSpinRad(ref probeWheel, 1.0 / 60.0, 25.0, (i & 1) == 0, 0.0, 1.0, 0.3143f);
                float pitch = SpitfireExteriorMotionModel.ComputePropBladePitchDeltaDeg(100.0, 2200.0, false);
                sink += tr.ThicknessM + hit.PositionGodot.X + dmg.GlycolIntensity + cnd.WingtipVortexIntensity + oleo + spin + pitch;
            }
        });
        Assert.True(float.IsFinite(sink));
        Assert.Equal(0, allocated);
    }

    private static void AssertUnit(SpitfireCombatFxModel.Vec3F v)
    {
        double len = System.Math.Sqrt(v.X * v.X + v.Y * v.Y + v.Z * v.Z);
        Assert.InRange(len, 0.999, 1.001);
    }
}
