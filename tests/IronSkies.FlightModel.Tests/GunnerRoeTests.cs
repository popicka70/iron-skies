using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Tests;

public sealed class GunnerRoeTests
{
    private const double Dt = 1.0 / 240.0;

    private static GunMountDefinition MakeMount(string name, string? crewMemberId, Vec3 crewPos) => new()
    {
        Name = name,
        PivotBody = Vec3.Zero,
        Gun = new WeaponDefinition
        {
            Name = ".50 M2",
            MuzzleVelocityMs = 870.0,
            RoundsPerMinute = 800.0,
            Ammo = 400,
            Damage = 4.0,
            DispersionRad = 0.002,
            ProjectileMassKg = 0.046,
        },
        GunCount = 1,
        AzimuthMinDeg = -180.0,
        AzimuthMaxDeg = 180.0,
        ElevationMinDeg = -60.0,
        ElevationMaxDeg = 85.0,
        TraverseRateDegPerSec = 120.0,
        ElevationRateDegPerSec = 120.0,
        Powered = true,
        CrewStationBody = crewPos,
        CrewMemberId = crewMemberId,
        Source = "ROE unit test",
    };

    private static DamageTarget TargetAt(double rangeM) => new()
    {
        Position = new Vec3(rangeM, 0.0, 0.0),
        Velocity = Vec3.Zero,
        Radius = 5.0,
        MaxHealth = 1000.0,
        Health = 1000.0,
    };

    [Fact]
    public void CycleRoeAndCycleRangeBand_StepThroughAllModesAndExactDistances()
    {
        Assert.Equal(350.0, GunnerSystem.GetRangeBandMeters(GunnerRangeBand.Close), 6);
        Assert.Equal(650.0, GunnerSystem.GetRangeBandMeters(GunnerRangeBand.Normal), 6);
        Assert.Equal(1000.0, GunnerSystem.GetRangeBandMeters(GunnerRangeBand.Long), 6);

        var gunner = new GunnerSystem(new[] { MakeMount("top", "eng", Vec3.Zero) }, 2001UL);
        Assert.Equal(GunnerRoe.FireAtWill, gunner.Roe);
        Assert.Equal(GunnerRoe.HoldFire, gunner.CycleRoe());
        Assert.Equal(GunnerRoe.FireAtWill, gunner.CycleRoe());

        gunner.SetRangeBand(GunnerRangeBand.Close);
        Assert.Equal(350.0, gunner.EffectiveRangeMeters, 6);
        Assert.Equal(GunnerRangeBand.Normal, gunner.CycleRangeBand());
        Assert.Equal(650.0, gunner.EffectiveRangeMeters, 6);
        Assert.Equal(GunnerRangeBand.Long, gunner.CycleRangeBand());
        Assert.Equal(1000.0, gunner.EffectiveRangeMeters, 6);
        Assert.Equal(GunnerRangeBand.Close, gunner.CycleRangeBand());
    }

    [Fact]
    public void HoldFire_BlocksAiGunnersWithoutBlockingPlayerManualTrigger()
    {
        var mounts = new[]
        {
            MakeMount("chin", "bombardier", new Vec3(4.0, 0.0, 0.0)),
            MakeMount("top", "engineer", new Vec3(0.0, 0.0, 0.0)),
        };
        var gunner = new GunnerSystem(mounts, 2002UL) { Skill = GunnerSkill.Veteran };
        gunner.AddTarget(TargetAt(300.0));
        gunner.SetRoe(GunnerRoe.HoldFire);
        gunner.TakeManualControl(0);
        gunner.SetManualAim(0, 0.0, 0.0, trigger: true);

        for (int i = 0; i < 240 * 3; i++)
        {
            gunner.Step(Quat.Identity, Vec3.Zero, Vec3.Zero, FlatGround.Instance, Dt);
        }

        Assert.True(gunner.MountAmmo(0) < 400, "Player manual mount must still fire during AI HoldFire.");
        Assert.Equal(400, gunner.MountAmmo(1)); // AI mount held fire

        // Switching ROE back to FireAtWill lets AI mount engage.
        gunner.SetRoe(GunnerRoe.FireAtWill);
        for (int i = 0; i < 240 * 3; i++)
        {
            gunner.Step(Quat.Identity, Vec3.Zero, Vec3.Zero, FlatGround.Instance, Dt);
        }

        Assert.True(gunner.MountAmmo(1) < 400, "AI mount must resume firing on FireAtWill.");
    }

    [Theory]
    [InlineData(GunnerRangeBand.Close, 500.0, false)]
    [InlineData(GunnerRangeBand.Normal, 500.0, true)]
    [InlineData(GunnerRangeBand.Normal, 800.0, false)]
    [InlineData(GunnerRangeBand.Long, 800.0, true)]
    [InlineData(GunnerRangeBand.Long, 1200.0, false)]
    public void RangeBand_GatesAiOpeningFireDistance(GunnerRangeBand band, double rangeM, bool expectFire)
    {
        var gunner = new GunnerSystem(new[] { MakeMount("top", "eng", Vec3.Zero) }, 2003UL)
        {
            Skill = GunnerSkill.Veteran,
        };
        gunner.SetRangeBand(band);
        gunner.AddTarget(TargetAt(rangeM));

        for (int i = 0; i < 240 * 4; i++)
        {
            gunner.Step(Quat.Identity, Vec3.Zero, Vec3.Zero, FlatGround.Instance, Dt);
        }

        bool fired = gunner.MountAmmo(0) < 400;
        Assert.Equal(expectFire, fired);
    }

    [Fact]
    public void DualRoleCrewMemberId_LinksCasualtiesAcrossMountsAndCrewManifest()
    {
        var mounts = new[]
        {
            MakeMount("chin", "bombardier", new Vec3(4.5, 0.0, 1.5)),
            MakeMount("cheek_r", "bombardier", new Vec3(4.1, 0.7, 1.0)),
            MakeMount("top", "flight_engineer", new Vec3(0.6, 0.0, -0.3)),
        };
        var gunner = new GunnerSystem(mounts, 2004UL);

        Assert.True(gunner.IsCrewMemberAlive("bombardier"));
        Assert.True(gunner.IsCrewMemberAlive("flight_engineer"));

        // Wounding near chin propagates wound to cheek_r (same CrewMemberId), not top.
        gunner.ApplyCrewHit(new Vec3(4.5, 0.0, 1.5), 40.0);
        Assert.Equal(GunnerState.Wounded, gunner.MountCrewState(0));
        Assert.Equal(GunnerState.Wounded, gunner.MountCrewState(1));
        Assert.Equal(GunnerState.Ok, gunner.MountCrewState(2));
        Assert.True(gunner.IsCrewMemberAlive("bombardier"));

        // Killing via KillCrewMember locks out every linked mount and CrewManifest station.
        Assert.True(gunner.KillCrewMember("bombardier"));
        Assert.False(gunner.IsCrewMemberAlive("bombardier"));
        Assert.True(gunner.IsCrewMemberAlive("flight_engineer"));
        Assert.Equal(GunnerState.Killed, gunner.MountCrewState(0));
        Assert.Equal(GunnerState.Killed, gunner.MountCrewState(1));
        Assert.Equal(GunnerState.Ok, gunner.MountCrewState(2));

        var bombing = new BombingSpec
        {
            Sight = BombsightKind.NordenM9,
            Station = new BombardierStationSpec { IsGlazedNose = true, Posture = "seated" },
        };
        CrewManifest manifest = CrewManifest.Build("b17g", bombing, mounts);
        ulong aliveMask = manifest.BuildCrewAliveMask(gunner);

        Assert.False(manifest.IsStationAvailable(manifest.FindStationIndex("bombardier"), aliveMask));
        Assert.False(manifest.IsStationAvailable(manifest.FindStationIndex("chin"), aliveMask));
        Assert.False(manifest.IsStationAvailable(manifest.FindStationIndex("cheek_r"), aliveMask));
        Assert.True(manifest.IsStationAvailable(manifest.FindStationIndex("top"), aliveMask));
        Assert.True(manifest.IsStationAvailable(manifest.FindStationIndex("pilot"), aliveMask));
    }
}
