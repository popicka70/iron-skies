using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Tests;

/// <summary>Measured hit volumes from <c>damage.json</c> (ADR-0017, spec 0121).</summary>
public sealed class AirframeHitVolumeDataTests
{
    private static AircraftDefinition Load(string id) =>
        AircraftLoader.LoadFromDirectory(Path.Combine(AppContext.BaseDirectory, "aircraft", id));

    // Points on the drawn skin of the Yak-1 LOD0 (body axes: x forward, y right, z down).
    [Theory]
    [InlineData(0.0, 1.6, 0.42, AirframePartId.WingInnerR)]
    [InlineData(0.0, -1.6, 0.42, AirframePartId.WingInnerL)]
    [InlineData(0.0, 3.6, 0.25, AirframePartId.WingOuterR)]
    [InlineData(-4.2, -0.9, -0.35, AirframePartId.TailplaneL)]
    public void Yak1_LevelShotThroughTheDrawnPanel_HitsThatPanel(double x, double y, double z, AirframePartId part)
    {
        AirframeDamageState state = Shoot(Load("yak1"), new Vec3(x, y, z), out bool hit);

        Assert.True(hit);
        Assert.True(state.GetIntegrity(part) < 1.0);
    }

    [Theory]
    [InlineData(1.6)]
    [InlineData(3.6)]
    public void Yak1_LevelShotAboveTheDrawnWing_Misses(double y)
    {
        Shoot(Load("yak1"), new Vec3(0.0, y, -0.05), out bool hit);

        Assert.False(hit);
    }

    [Fact]
    public void Yak1_MeasuredVolumesAreSymmetric()
    {
        DamagePartVolume[] volumes = AirframeHitboxLayout.FromDefinition(Load("yak1")).Volumes;
        foreach (DamagePartVolume left in volumes.Where(v => v.PartId.ToString().EndsWith('L')))
        {
            string twin = left.PartId.ToString()[..^1] + "R";
            DamagePartVolume right = volumes.Single(v => v.PartId.ToString() == twin);
            Assert.Equal(left.CenterBody.Y, -right.CenterBody.Y, 6);
            Assert.Equal(left.CenterBody.Z, right.CenterBody.Z, 6);
            Assert.Equal(left.HalfExtentsBody, right.HalfExtentsBody);
        }
    }

    [Fact]
    public void Override_ReplacesOnlyTheGivenValues()
    {
        string json = File.ReadAllText(Path.Combine(AppContext.BaseDirectory, "aircraft", "yak9", "aircraft.json"));
        DamagePartVolume before = Fin(AircraftLoader.Parse(json));
        DamagePartVolume after = Fin(AircraftLoader.Parse(json, null,
            """{"volumes":[{"partId":"Fin","center":[-4.0,0.0,-0.9]}]}"""));

        Assert.Equal(before with { CenterBody = new Vec3(-4.0, 0.0, -0.9) }, after);

        static DamagePartVolume Fin(AircraftDefinition d) =>
            AirframeHitboxLayout.FromDefinition(d).Volumes.Single(v => v.PartId == AirframePartId.Fin);
    }

    [Theory]
    [InlineData("""{"volumes":[{"partId":"Wing"}]}""")]
    [InlineData("""{"volumes":[{"partId":"Fin","center":[1.0,2.0]}]}""")]
    [InlineData("""{"volumes":[{"partId":"Fin","halfExtents":[1.0,0.0,1.0]}]}""")]
    public void BadOverride_IsRefused(string json) =>
        Assert.Throws<InvalidDataException>(() => AirframeHitboxLayout.ParseOverrides(json));

    private static AirframeDamageState Shoot(AircraftDefinition d, Vec3 target, out bool hit)
    {
        var state = new AirframeDamageState(d.EngineCount);
        var rng = new DeterministicRandom(5UL);
        var round = new Projectile
        {
            Velocity = new Vec3(-800.0, 0.0, 0.0),
            MuzzleSpeedMs = 800.0,
            Damage = 12.0,
            CaliberMm = 12.7,
            Kind = AmmunitionKind.Ball,
            PenetrationMmRha = 20.0,
        };
        // From ahead, level, long enough to cross the panel and stop short of the tail (or start behind the wing).
        double reach = target.X < -2.0 ? 0.8 : 2.0;
        hit = BallisticHitResolver.ResolveProjectileHit(
            target + new Vec3(reach, 0.0, 0.0), target - new Vec3(reach, 0.0, 0.0),
            round, Vec3.Zero, Quat.Identity, AirframeHitboxLayout.FromDefinition(d), state, ref rng, out _);
        return state;
    }
}
