using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Tests;

public sealed class GunnerKinematicsTests
{
    private const double Dt = 1.0 / 240.0;

    private static GunMountDefinition MakeMount(
        bool powered,
        bool openSlipstream = false,
        double traverse = 45.0,
        double elRate = 45.0,
        double? slewAccel = null,
        double[]? profileCam = null,
        double? startAz = 0.0,
        double? startEl = 0.0) => new()
    {
        Name = "test",
        PivotBody = Vec3.Zero,
        Gun = new WeaponDefinition
        {
            Name = ".50 M2",
            MuzzleVelocityMs = 870.0,
            RoundsPerMinute = 800.0,
            Ammo = 400,
            Damage = 4.0,
            DispersionRad = 0.003,
            ProjectileMassKg = 0.046,
        },
        GunCount = 2,
        AzimuthMinDeg = -180.0,
        AzimuthMaxDeg = 180.0,
        ElevationMinDeg = -10.0,
        ElevationMaxDeg = 85.0,
        TraverseRateDegPerSec = traverse,
        ElevationRateDegPerSec = elRate,
        Powered = powered,
        IsOpenSlipstream = openSlipstream,
        SlewAccelDegPerSec2 = slewAccel,
        ProfileCamMinElDeg = profileCam,
        StartAzimuthDeg = startAz,
        StartElevationDeg = startEl,
        CrewStationBody = Vec3.Zero,
        Source = "kinematics unit test",
    };

    [Fact]
    public void GunnerLoader_ParsesAllAdditiveSpec0095FieldsAndDefaultsSafely()
    {
        double[] cam = new double[36];
        cam[18] = 18.0;
        string camJson = string.Join(",", cam);
        string json = $$"""
        {
          "mounts": [
            {
              "name": "dorsal",
              "pivot": [-0.68, 0.0, -1.05],
              "gun": { "name": "MG 131", "muzzleVelocity": 750, "rpm": 900, "ammo": 1000, "damage": 4, "dispersion": 0.0038, "projectileMass": 0.034 },
              "count": 1,
              "azimuth": [-180, 180],
              "elevation": [0, 75],
              "traverse": 34,
              "elevationRate": 28,
              "powered": true,
              "computingSight": true,
              "crew": [-0.68, 0.0, -0.7],
              "crewMemberId": "crew_radio_op",
              "feedKind": "drum",
              "magazineCapacity": 75,
              "reserveMagazines": 4,
              "reloadDurationSec": 4.5,
              "sightKind": "ComputingGyro",
              "turretKit": "SperryA1A",
              "isOpenSlipstream": true,
              "startAzimuthDeg": 180.0,
              "startElevationDeg": 20.0,
              "profileCamMinElDeg": [{{camJson}}],
              "planformNormPos": [0.5, 0.42],
              "slewAccelDegPerSec2": 85.0,
              "source": "spec 0095 schema test"
            }
          ]
        }
        """;

        GunMountDefinition mount = Assert.Single(GunnerLoader.Parse(json));
        Assert.Equal("crew_radio_op", mount.CrewMemberId);
        Assert.Equal(GunFeedKind.Drum, mount.FeedKind);
        Assert.Equal(75, mount.MagazineCapacity);
        Assert.Equal(4, mount.ReserveMagazines);
        Assert.Equal(4.5, mount.ReloadDurationSec, 6);
        Assert.Equal(GunSightKind.ComputingGyro, mount.SightKind);
        Assert.Equal("SperryA1A", mount.TurretKit);
        Assert.True(mount.IsOpenSlipstream);
        Assert.Equal(180.0, mount.StartAzimuthDeg);
        Assert.Equal(20.0, mount.StartElevationDeg);
        Assert.NotNull(mount.ProfileCamMinElDeg);
        Assert.Equal(36, mount.ProfileCamMinElDeg!.Length);
        Assert.Equal(18.0, mount.ProfileCamMinElDeg[18], 6);
        Assert.Equal(new PlanformNormPos(0.5, 0.42), mount.PlanformNormPos);
        Assert.Equal(85.0, mount.SlewAccelDegPerSec2);
    }

    [Fact]
    public void GunnerLoader_RejectsInvalidProfileCamLengthAndNonPositiveSlewAccel()
    {
        const string badCam = """
        { "mounts": [{ "name": "a", "pivot": [0,0,0], "gun": {"name":"x","ammo":10,"damage":1}, "crew": [0,0,0], "profileCamMinElDeg": [0, 5, 10] }] }
        """;
        Assert.Throws<InvalidOperationException>(() => GunnerLoader.Parse(badCam));

        const string badAccel = """
        { "mounts": [{ "name": "a", "pivot": [0,0,0], "gun": {"name":"x","ammo":10,"damage":1}, "crew": [0,0,0], "slewAccelDegPerSec2": 0 }] }
        """;
        Assert.Throws<InvalidOperationException>(() => GunnerLoader.Parse(badAccel));
    }

    [Fact]
    public void PoweredTurret_AcceleratesSmoothlyAndStopsWithoutOvershoot()
    {
        // Powered turret with explicit 60 deg/s² accel, 45 deg/s max rate, slewing 0 -> 90 deg.
        GunMountDefinition def = MakeMount(powered: true, traverse: 45.0, elRate: 45.0, slewAccel: 60.0);
        var gunner = new GunnerSystem(new[] { def }, 101UL);
        gunner.TakeManualControl(0);
        gunner.SetManualAim(0, 90.0, 0.0, trigger: false);

        // After 0.25 s, inertial velocity should be ~15 deg/s (far below full 45 deg/s).
        for (int i = 0; i < 60; i++)
        {
            gunner.Step(Quat.Identity, Vec3.Zero, Vec3.Zero, FlatGround.Instance, Dt);
        }

        double velAtQuarterSec = gunner.MountAzimuthVelDegPerSec(0);
        Assert.InRange(velAtQuarterSec, 12.0, 18.0);

        // Complete the slew over 3.5 s and assert zero overshoot and clean stop at 90 deg.
        double maxSeenAz = 0.0;
        for (int i = 0; i < 240 * 4; i++)
        {
            gunner.Step(Quat.Identity, Vec3.Zero, Vec3.Zero, FlatGround.Instance, Dt);
            if (gunner.MountAzimuthDeg(0) > maxSeenAz)
            {
                maxSeenAz = gunner.MountAzimuthDeg(0);
            }
        }

        Assert.True(maxSeenAz <= 90.05, $"Powered turret overshot target: maxAz={maxSeenAz:F3}°");
        Assert.InRange(gunner.MountAzimuthDeg(0), 89.95, 90.05);
        Assert.InRange(gunner.MountAngularSpeedDegPerSec(0), 0.0, 0.1);
    }

    [Fact]
    public void FlexibleMount_SlipstreamDegradesBroadsideTraverseMoreThanStreamlinedOrEnclosed()
    {
        double MeasureSlewDeg(bool openSlipstream, double startAz, double targetAz, double qbarPa)
        {
            GunMountDefinition def = MakeMount(
                powered: false, openSlipstream: openSlipstream, traverse: 60.0, startAz: startAz);
            var gunner = new GunnerSystem(new[] { def }, 202UL);
            gunner.TakeManualControl(0);
            gunner.SetManualAim(0, targetAz, 0.0, trigger: false);
            for (int i = 0; i < 60; i++) // 0.25 s
            {
                gunner.Step(Quat.Identity, Vec3.Zero, Vec3.Zero, FlatGround.Instance, Dt, null, Vec3.Zero,
                    dynamicPressurePa: qbarPa, indicatedAirspeedMs: 0.0, loadFactorG: 1.0);
            }

            return DeterministicMath.Abs(gunner.MountAzimuthDeg(0) - startAz);
        }

        double openNoAir = MeasureSlewDeg(openSlipstream: true, startAz: 85.0, targetAz: 115.0, qbarPa: 0.0);
        double openBroadsideHighQ = MeasureSlewDeg(openSlipstream: true, startAz: 85.0, targetAz: 115.0, qbarPa: 12_000.0);
        double openStreamlinedHighQ = MeasureSlewDeg(openSlipstream: true, startAz: 0.0, targetAz: 30.0, qbarPa: 12_000.0);
        double enclosedBroadsideHighQ = MeasureSlewDeg(openSlipstream: false, startAz: 85.0, targetAz: 115.0, qbarPa: 12_000.0);

        Assert.True(openBroadsideHighQ < openNoAir * 0.6,
            $"Open slipstream broadside slew ({openBroadsideHighQ:F2}°) should drop strongly vs still air ({openNoAir:F2}°).");
        Assert.True(openBroadsideHighQ < openStreamlinedHighQ,
            $"Broadside ({openBroadsideHighQ:F2}°) must face higher slipstream drag than near-axial ({openStreamlinedHighQ:F2}°).");
        Assert.True(openBroadsideHighQ < enclosedBroadsideHighQ,
            $"Open slipstream ({openBroadsideHighQ:F2}°) must degrade more than enclosed ({enclosedBroadsideHighQ:F2}°).");
    }

    [Fact]
    public void FlexibleMount_LoadFactorSlowsAbove1_5GAndPinsAt3_5G_WhilePoweredContinues()
    {
        Assert.Equal(1.0, GunnerSystem.ComputeLoadFactorScale(powered: false, 1.0), 6);
        Assert.Equal(1.0, GunnerSystem.ComputeLoadFactorScale(powered: false, 1.5), 6);
        Assert.Equal(0.5, GunnerSystem.ComputeLoadFactorScale(powered: false, 2.5), 6);
        Assert.Equal(0.0, GunnerSystem.ComputeLoadFactorScale(powered: false, 3.5), 6);
        Assert.Equal(0.0, GunnerSystem.ComputeLoadFactorScale(powered: false, 5.0), 6);
        Assert.Equal(1.0, GunnerSystem.ComputeLoadFactorScale(powered: true, 3.5), 6);

        double MeasureSlewAtG(bool powered, double loadFactorG)
        {
            GunMountDefinition def = MakeMount(powered: powered, traverse: 60.0, startAz: 0.0);
            var gunner = new GunnerSystem(new[] { def }, 303UL);
            gunner.TakeManualControl(0);
            gunner.SetManualAim(0, 45.0, 0.0, trigger: false);
            for (int i = 0; i < 120; i++) // 0.5 s
            {
                gunner.Step(Quat.Identity, Vec3.Zero, Vec3.Zero, FlatGround.Instance, Dt, null, Vec3.Zero,
                    dynamicPressurePa: 0.0, indicatedAirspeedMs: 0.0, loadFactorG: loadFactorG);
            }

            return gunner.MountAzimuthDeg(0);
        }

        double flex1G = MeasureSlewAtG(powered: false, 1.0);
        double flex2_5G = MeasureSlewAtG(powered: false, 2.5);
        double flex3_6G = MeasureSlewAtG(powered: false, 3.6);
        double powered3_6G = MeasureSlewAtG(powered: true, 3.6);

        Assert.InRange(flex1G, 29.0, 31.0);
        Assert.InRange(flex2_5G, 14.0, 16.0);
        Assert.Equal(0.0, flex3_6G, 6);
        Assert.True(powered3_6G > 20.0, $"Powered turret should still slew at 3.6 G (moved {powered3_6G:F2}°).");
    }

    [Fact]
    public void ProfileCamMinElDeg_SmoothlyInterpolatesAndLiftsBarrelOverTailFin()
    {
        double[] cam = new double[36];
        cam[0] = 4.0;
        cam[17] = 10.0;
        cam[18] = 22.0; // dead aft over vertical fin
        cam[19] = 10.0;
        cam[35] = 8.0;

        GunMountDefinition def = MakeMount(
            powered: false, traverse: 120.0, elRate: 120.0, profileCam: cam, startAz: 160.0, startEl: 0.0);

        Assert.Equal(16.0, GunnerSystem.SampleProfileCamMinElDeg(def, 175.0), 6);
        Assert.Equal(22.0, GunnerSystem.SampleProfileCamMinElDeg(def, 180.0), 6);
        Assert.Equal(6.0, GunnerSystem.SampleProfileCamMinElDeg(def, -5.0), 6); // wrap 355 -> 0

        var gunner = new GunnerSystem(new[] { def }, 404UL);
        gunner.TakeManualControl(0);

        // Sweep from 160 deg straight through 180 deg to -160 deg (+200 deg) while commanding 0 deg elevation.
        gunner.SetManualAim(0, 180.0, 0.0, trigger: false);
        for (int i = 0; i < 120; i++)
        {
            gunner.Step(Quat.Identity, Vec3.Zero, Vec3.Zero, FlatGround.Instance, Dt);
            double minCam = GunnerSystem.SampleProfileCamMinElDeg(def, gunner.MountAzimuthDeg(0));
            Assert.True(
                gunner.MountElevationDeg(0) >= minCam - 1e-6,
                $"Barrel clipped profile cam at az={gunner.MountAzimuthDeg(0):F1}°: el={gunner.MountElevationDeg(0):F2}° < cam={minCam:F2}°.");
        }

        Assert.InRange(gunner.MountElevationDeg(0), 21.9, 22.1);

        // Continue past fin to -150 deg (+210 deg): barrel drops cleanly back to 0 deg.
        gunner.SetManualAim(0, -150.0, 0.0, trigger: false);
        for (int i = 0; i < 240; i++)
        {
            gunner.Step(Quat.Identity, Vec3.Zero, Vec3.Zero, FlatGround.Instance, Dt);
        }

        Assert.InRange(gunner.MountElevationDeg(0), -0.1, 0.1);
    }
}
