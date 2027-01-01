using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Tests;

/// <summary>Measured hit volumes from <c>damage.json</c> (ADR-0017, specs 0121 and 0122).</summary>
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

    // Points on the drawn skin of each LOD0, one type per layout: fighter, biplane, twin fins, twin booms, tailless.
    // None but the Me 163 fin lies inside the generic boxes.
    [Theory]
    [InlineData("bf109-g6", 0.75, 1.44, 0.26, AirframePartId.WingInnerR)]
    [InlineData("bf109-g6", -4.52, 1.14, -0.77, AirframePartId.TailplaneR)]
    [InlineData("p51d-25", 0.99, 1.55, 0.44, AirframePartId.WingInnerR)]
    [InlineData("p51d-25", 1.13, 4.23, 0.24, AirframePartId.WingOuterR)]
    [InlineData("p51d-25", -3.72, 0.89, -0.04, AirframePartId.TailplaneR)]
    [InlineData("po2", -0.07, 1.62, -1.21, AirframePartId.WingInnerR)]
    [InlineData("po2", 0.14, 4.28, -1.28, AirframePartId.WingOuterR)]
    [InlineData("po2", -4.56, 0.92, -0.30, AirframePartId.TailplaneR)]
    [InlineData("b24j", -0.32, 11.82, -1.29, AirframePartId.WingOuterR)]
    [InlineData("b24j", -9.76, 2.50, -0.83, AirframePartId.TailplaneR)]
    [InlineData("b24j", -9.84, -3.82, -1.26, AirframePartId.Fin)]
    [InlineData("b24j", -9.84, 3.82, -1.26, AirframePartId.Fin)]
    [InlineData("p38j", -0.45, 6.04, -0.55, AirframePartId.WingOuterR)]
    [InlineData("p38j", -6.97, 1.44, -0.45, AirframePartId.TailplaneR)]
    [InlineData("p38j", -7.04, -2.39, -1.28, AirframePartId.Fin)]
    [InlineData("me163-b1a", 0.49, 1.51, -0.23, AirframePartId.WingInnerR)]
    [InlineData("me163-b1a", -2.12, 0.07, -1.20, AirframePartId.Fin)]
    [InlineData("ho229-v3", -1.11, 6.27, 0.13, AirframePartId.WingOuterR)]
    [InlineData("tu2", -7.98, 1.27, -0.26, AirframePartId.TailplaneR)]
    [InlineData("tu2", -7.88, -2.51, -0.95, AirframePartId.Fin)]
    public void Fleet_LevelShotThroughTheDrawnPanel_HitsThatPanel(
        string id, double x, double y, double z, AirframePartId part)
    {
        AirframeDamageState state = Shoot(Load(id), new Vec3(x, y, z), out bool hit);

        Assert.True(hit);
        Assert.True(state.GetIntegrity(part) < 1.0);
    }

    [Theory]
    [InlineData("b24j", -9.8, 0.0, -1.6)] // over the fuselage, between the fins
    [InlineData("p38j", -4.5, 0.0, -0.3)] // between the booms
    [InlineData("po2", 0.0, 2.5, -0.3)]   // between the wings
    public void Fleet_ShotThroughTheGap_Misses(string id, double x, double y, double z)
    {
        Shoot(Load(id), new Vec3(x, y, z), out bool hit);

        Assert.False(hit);
    }

    public static TheoryData<string> Fleet()
    {
        var ids = new TheoryData<string>();
        foreach (string dir in Directory.GetDirectories(Path.Combine(AppContext.BaseDirectory, "aircraft")).Order())
        {
            if (File.Exists(Path.Combine(dir, "aircraft.json")))
            {
                ids.Add(Path.GetFileName(dir));
            }
        }

        return ids;
    }

    /// <summary>Same parts in the same order preserving spar/mass/lift/stability shares, valid Spec 0157 armor/HP, and L/R symmetry.</summary>
    [Theory]
    [MemberData(nameof(Fleet))]
    public void Fleet_MeasuredVolumesChangeOnlyPlaceAndSize(string id)
    {
        AircraftDefinition measured = Load(id);
        Assert.NotNull(measured.DamageVolumes);
        Assert.NotNull(measured.CableRedundancy);
        Assert.Equal(3, measured.CableRedundancy!.Length);
        DamagePartVolume[] after = AirframeHitboxLayout.FromDefinition(measured).Volumes;
        DamagePartVolume[] before = AirframeHitboxLayout.FromDefinition(Generic(id)).Volumes;

        Assert.Equal(before.Select(v => v.PartId), after.Select(v => v.PartId).Distinct());
        AirframePartId last = after[0].PartId;
        var seen = new HashSet<AirframePartId> { last };
        foreach (DamagePartVolume v in after)
        {
            Assert.True(v.PartId == last || seen.Add(v.PartId), $"{v.PartId}: pieces must stand next to each other");
            last = v.PartId;
            DamagePartVolume old = before.Single(b => b.PartId == v.PartId);
            bool validArmor = v.PartId == AirframePartId.Cockpit ? v.ArmorMmRha >= 0.0 : v.ArmorMmRha > 0.0;
            Assert.True(double.IsFinite(v.ArmorMmRha) && validArmor, $"{id}/{v.PartId}: invalid armor");
            Assert.True(double.IsFinite(v.StructuralHp) && v.StructuralHp > 0.0, $"{id}/{v.PartId}: invalid structuralHp");
            Assert.Equal(old, v with
            {
                CenterBody = old.CenterBody,
                HalfExtentsBody = old.HalfExtentsBody,
                ArmorMmRha = old.ArmorMmRha,
                StructuralHp = old.StructuralHp,
                SelfSealing = old.SelfSealing,
            });
        }

        foreach (IGrouping<AirframePartId, DamagePartVolume> left in after
            .Where(v => v.PartId.ToString().EndsWith('L')).GroupBy(v => v.PartId))
        {
            string twin = left.Key.ToString()[..^1] + "R";
            DamagePartVolume[] right = after.Where(v => v.PartId.ToString() == twin).ToArray();
            Assert.Equal(left.Count(), right.Length);
            foreach ((DamagePartVolume l, DamagePartVolume r) in left.Zip(right))
            {
                Assert.Equal(l.CenterBody.X, r.CenterBody.X, 6);
                Assert.Equal(l.CenterBody.Y, -r.CenterBody.Y, 6);
                Assert.Equal(l.CenterBody.Z, r.CenterBody.Z, 6);
                Assert.Equal(l.HalfExtentsBody, r.HalfExtentsBody);
                Assert.Equal(l.ArmorMmRha, r.ArmorMmRha, 6);
                Assert.Equal(l.StructuralHp, r.StructuralHp, 6);
                Assert.Equal(l.SelfSealing, r.SelfSealing);
            }
        }
    }

    [Theory]
    [InlineData("b24j", AirframePartId.Fin)]
    [InlineData("p38j", AirframePartId.WingOuterL)]
    public void LostPart_TakesTheSameMassAsBefore(string id, AirframePartId lost)
    {
        Assert.Equal(MassAfterLoss(Generic(id), lost), MassAfterLoss(Load(id), lost));

        static double MassAfterLoss(AircraftDefinition d, AirframePartId lost)
        {
            var mass = new AirframeMassProperties(d, AirframeHitboxLayout.FromDefinition(d));
            mass.SyncMask(AirframePartHierarchy.Mask(lost));
            return mass.DetachedMassKg;
        }
    }

    private const string TwoFins = """
        {"volumes":[{"partId":"Fin","center":[-4.0,2.0,-0.9],"halfExtents":[0.5,0.1,0.6]},
                    {"partId":"Fin","center":[-4.0,-2.0,-0.9],"halfExtents":[0.5,0.1,0.6]}]}
        """;

    // The arms of these types count from a centre of gravity up to 1.5 m behind the drawn wing.
    [Theory]
    [InlineData("p51d-25")]
    [InlineData("hurricane-mk2b")]
    [InlineData("yak3")]
    public void WingTanks_LieBetweenTheSparsOfTheDrawnWing(string id)
    {
        DamagePartVolume[] all = AirframeHitboxLayout.FromDefinition(Load(id)).Volumes;
        DamagePartVolume wing = all.First(v => v.PartId == AirframePartId.WingInnerR);
        DamagePartVolume tank = all.First(v => v.PartId == AirframePartId.FuelTankWingR);

        double fromTrailingEdge = (tank.CenterBody.X - (wing.CenterBody.X - wing.HalfExtentsBody.X)) / (2.0 * wing.HalfExtentsBody.X);
        Assert.InRange(fromTrailingEdge, 0.50, 0.75);
    }

    [Fact]
    public void RepeatedPart_IsOnePartWithTwoVolumes()
    {
        AircraftDefinition d = Generic("yak9", TwoFins);
        DamagePartVolume[] generic = AirframeHitboxLayout.FromDefinition(Generic("yak9")).Volumes;
        DamagePartVolume[] volumes = AirframeHitboxLayout.FromDefinition(d).Volumes;

        Assert.Equal(generic.Length + 1, volumes.Length);
        int first = Array.FindIndex(volumes, v => v.PartId == AirframePartId.Fin);
        Assert.Equal(AirframePartId.Fin, volumes[first + 1].PartId);
        Assert.True(Shoot(d, new Vec3(-4.0, 2.0, -0.9), out _).GetIntegrity(AirframePartId.Fin) < 1.0);
        Assert.True(Shoot(d, new Vec3(-4.0, -2.0, -0.9), out _).GetIntegrity(AirframePartId.Fin) < 1.0);
    }

    /// <summary>A round along the span crosses every piece of a panel, but it is one panel: one share of damage.</summary>
    [Theory]
    [InlineData(AmmunitionKind.Ball, 0.0)]
    [InlineData(AmmunitionKind.HighExplosive, 0.01)]
    public void RoundThroughBothVolumesOfAPart_DamagesItOnce(AmmunitionKind kind, double explosiveKg)
    {
        const string One = """{"volumes":[{"partId":"Fin","center":[-4.0,2.0,-0.9],"halfExtents":[0.5,0.1,0.6]}]}""";
        double once = Across(One), both = Across(TwoFins);

        Assert.True(once < 1.0);
        Assert.Equal(once, both);

        double Across(string damageJson)
        {
            AircraftDefinition d = Generic("yak9", damageJson);
            var state = new AirframeDamageState(1);
            var rng = new DeterministicRandom(5UL);
            var round = new Projectile
            {
                Velocity = new Vec3(0.0, -800.0, 0.0), MuzzleSpeedMs = 800.0, Damage = 8.0, CaliberMm = 20.0,
                Kind = kind, PenetrationMmRha = 40.0, ExplosiveMassKg = explosiveKg, BlastRadiusM = 6.0,
            };
            BallisticHitResolver.ResolveProjectileHit(
                new Vec3(-4.0, 3.0, -1.2), new Vec3(-4.0, -3.0, -1.2),
                round, Vec3.Zero, Quat.Identity, AirframeHitboxLayout.FromDefinition(d), state, ref rng, out _);
            return state.GetIntegrity(AirframePartId.Fin);
        }
    }

    [Fact]
    public void FurtherVolumeWithoutPlaceOrSize_IsRefused() =>
        Assert.Throws<InvalidDataException>(() => AirframeHitboxLayout.FromDefinition(
            Generic("yak9", """{"volumes":[{"partId":"Fin"},{"partId":"Fin","center":[-4.0,2.0,-0.9]}]}""")));

    private static AircraftDefinition Generic(string id, string? damageJson = null) => AircraftLoader.Parse(
        File.ReadAllText(Path.Combine(AppContext.BaseDirectory, "aircraft", id, "aircraft.json")), null, damageJson);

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
        foreach (IGrouping<AirframePartId, DamagePartVolume> leftGroup in volumes
                     .Where(v => v.PartId.ToString().EndsWith('L'))
                     .GroupBy(v => v.PartId))
        {
            string twin = leftGroup.Key.ToString()[..^1] + "R";
            DamagePartVolume[] lefts = leftGroup
                .OrderBy(v => System.Math.Abs(v.CenterBody.Y)).ThenBy(v => v.CenterBody.X).ThenBy(v => v.CenterBody.Z).ToArray();
            DamagePartVolume[] rights = volumes.Where(v => v.PartId.ToString() == twin)
                .OrderBy(v => System.Math.Abs(v.CenterBody.Y)).ThenBy(v => v.CenterBody.X).ThenBy(v => v.CenterBody.Z).ToArray();
            Assert.Equal(lefts.Length, rights.Length);
            for (int i = 0; i < lefts.Length; i++)
            {
                Assert.Equal(lefts[i].CenterBody.X, rights[i].CenterBody.X, 6);
                Assert.Equal(lefts[i].CenterBody.Y, -rights[i].CenterBody.Y, 6);
                Assert.Equal(lefts[i].CenterBody.Z, rights[i].CenterBody.Z, 6);
                Assert.Equal(lefts[i].HalfExtentsBody, rights[i].HalfExtentsBody);
            }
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
