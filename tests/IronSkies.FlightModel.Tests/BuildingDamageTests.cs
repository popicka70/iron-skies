using System.Text.Json;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Spec 0022 D1.1: canonical whole-building identity, 1-byte <see cref="BuildingDamageFlags"/>,
/// and blast-only <c>destruction.json</c> schema/validation.
/// </summary>
public sealed class BuildingDamageTests
{
    private static DestructionConfig LoadRealConfig() =>
        DestructionConfigLoader.LoadFromDirectory(
            Path.Combine(AppContext.BaseDirectory, "structures"));

    // ------------------------------------------------------------------ StructureIdentity

    [Fact]
    public void CanonicalId_CollapsesOsmMultipartBoxesAndExtrudedMeshToOneId()
    {
        const ulong fpId = 0x0000_0012_3456_789AUL;
        ulong baseId = fpId << 3;
        byte mpFlags = StructureCell.FlagDestructible | StructureCell.FlagMultipart;
        byte extFlags = StructureCell.FlagDestructible | StructureCell.FlagExtruded;
        byte lmFlags = StructureCell.FlagDestructible | StructureCell.FlagLandmark;

        Assert.Equal(baseId, StructureIdentity.CanonicalId(baseId | 0UL, StructureCell.FlagDestructible));
        Assert.Equal(baseId, StructureIdentity.CanonicalId(baseId | 1UL, mpFlags));
        Assert.Equal(baseId, StructureIdentity.CanonicalId(baseId | 2UL, mpFlags));
        Assert.Equal(baseId, StructureIdentity.CanonicalId(baseId, extFlags));
        Assert.Equal(baseId, StructureIdentity.CanonicalId(baseId | 1UL, lmFlags));
        Assert.Equal(fpId, StructureIdentity.OsmFootprintId(baseId));
        Assert.False(StructureIdentity.IsProcedural(baseId));
        Assert.False(StructureIdentity.IsChurchTower(baseId));
    }

    [Fact]
    public void CanonicalId_PreservesGeneratedChurchTowerSeparatelyFromNave()
    {
        const ulong fpId = 987_654_321UL;
        ulong naveRaw = (fpId << 3) | 0UL;
        ulong navePart1 = (fpId << 3) | 1UL;
        ulong towerRaw = (fpId << 3) | 7UL;
        byte flags = StructureCell.FlagDestructible | StructureCell.FlagLandmark | StructureCell.FlagMultipart;

        ulong naveCanon = StructureIdentity.CanonicalId(naveRaw, flags);
        ulong navePart1Canon = StructureIdentity.CanonicalId(navePart1, flags);
        ulong towerCanon = StructureIdentity.CanonicalId(towerRaw, flags);

        Assert.Equal(naveCanon, navePart1Canon);
        Assert.Equal(towerRaw, towerCanon);
        Assert.NotEqual(naveCanon, towerCanon);
        Assert.True(StructureIdentity.IsChurchTower(towerCanon));
        Assert.False(StructureIdentity.IsChurchTower(naveCanon));
        Assert.Equal(fpId, StructureIdentity.OsmFootprintId(towerCanon));
    }

    [Fact]
    public void CanonicalId_PreservesProceduralFillUnchangedEvenWhenLowBitsAre7OrTopNibbleIsF()
    {
        // Procedural fill records set bit 63 = 1; ~1/8 have top nibble 0xF and ~1/8 have low 3 bits = 7.
        ulong procLow0 = StructureIdentity.ProceduralBit | 0x0123_4567_89AB_CDE0UL;
        ulong procLow3 = StructureIdentity.ProceduralBit | 0x0123_4567_89AB_CDE3UL;
        ulong procLow7TopF = 0xF876_5432_10FE_DCBFUL;
        byte procFlags = StructureCell.FlagProcedural | StructureCell.FlagDestructible;

        Assert.Equal(procLow0, StructureIdentity.CanonicalId(procLow0, procFlags));
        Assert.Equal(procLow3, StructureIdentity.CanonicalId(procLow3, procFlags));
        Assert.Equal(procLow7TopF, StructureIdentity.CanonicalId(procLow7TopF, procFlags));

        Assert.True(StructureIdentity.IsProcedural(procLow7TopF));
        Assert.False(StructureIdentity.IsChurchTower(procLow7TopF));
        // High 32 bits are 0xF876_5432 != 0xF000_0000, so not a landmark key either.
        Assert.False(StructureIdentity.IsLandmarkKey(procLow7TopF));
    }

    [Fact]
    public void CanonicalId_RecordAndMeshOverloadsMatchRawOverload()
    {
        var rec = new StructureCell.Record
        {
            Id = (42UL << 3) | 2UL,
            Flags = StructureCell.FlagDestructible | StructureCell.FlagMultipart,
        };
        var mesh = new StructureCell.Mesh
        {
            Id = 42UL << 3,
            Flags = StructureCell.FlagDestructible | StructureCell.FlagExtruded,
        };

        Assert.Equal(42UL << 3, StructureIdentity.CanonicalId(in rec));
        Assert.Equal(42UL << 3, StructureIdentity.CanonicalId(mesh));
    }

    [Fact]
    public void CompactOsmId_RoundTripsBuildingsAndTowersWithoutCollision()
    {
        ulong[] samples =
        {
            0UL,
            7UL,
            1UL << 3,
            (1UL << 3) | 7UL,
            0x0000_000F_FFFF_FFFFUL << 3,
            (0x0000_000F_FFFF_FFFFUL << 3) | 7UL,
        };

        var seen = new HashSet<ulong>();
        foreach (ulong cid in samples)
        {
            ulong compact = StructureIdentity.CompactOsmId(cid);
            Assert.True(seen.Add(compact), $"CompactOsmId collision for {cid:X16}");
            Assert.Equal(cid, StructureIdentity.ExpandOsmId(compact));
        }
    }

    [Fact]
    public void LandmarkKeyAndCellKeyHelpers_RoundTrip()
    {
        ulong lmKey = StructureIdentity.LandmarkKeyBase | 0xA1B2_C3D4UL;
        Assert.True(StructureIdentity.IsLandmarkKey(lmKey));
        Assert.False(StructureIdentity.IsLandmarkKey(0x0000_0000_A1B2_C3D4UL));

        (int x, int y)[] coords = { (0, 0), (7, 131), (94, -12), (-100, -250), (int.MinValue, int.MaxValue) };
        foreach ((int x, int y) in coords)
        {
            long packed = StructureIdentity.PackCellKey(x, y);
            StructureIdentity.UnpackCellKey(packed, out int ux, out int uy);
            Assert.Equal(x, ux);
            Assert.Equal(y, uy);
        }
    }

    // ------------------------------------------------------------------ BuildingDamageFlags

    [Fact]
    public void BuildingDamageFlags_PacksAndUnpacksAllFourTwoBitFieldsCleanly()
    {
        Assert.Equal((byte)0, BuildingDamageFlags.Intact.Raw);
        Assert.True(BuildingDamageFlags.Intact.IsDefault);
        Assert.False(BuildingDamageFlags.Intact.IsStructurallyCollapsed);

        for (byte s = 0; s < 4; s++)
        {
            for (byte f = 0; f < 4; f++)
            {
                for (byte b = 0; b < 4; b++)
                {
                    for (byte r = 0; r < 4; r++)
                    {
                        var flags = new BuildingDamageFlags((DamageStage)s, (FireState)f, b, r);
                        Assert.Equal((DamageStage)s, flags.Stage);
                        Assert.Equal((FireState)f, flags.Fire);
                        Assert.Equal(b, flags.BreachVariant);
                        Assert.Equal(r, flags.Reserved);

                        byte expectedRaw = (byte)(s | (f << 2) | (b << 4) | (r << 6));
                        Assert.Equal(expectedRaw, flags.Raw);
                        Assert.Equal(flags, BuildingDamageFlags.FromRaw(expectedRaw));
                        Assert.Equal(s >= (byte)DamageStage.Gutted, flags.IsStructurallyCollapsed);
                    }
                }
            }
        }
    }

    [Fact]
    public void BuildingDamageFlags_WithMutatorsPreserveOtherFieldsAndMaskOverflow()
    {
        var initial = new BuildingDamageFlags(DamageStage.Light, FireState.ActiveFire, 2, 1);
        BuildingDamageFlags updated = initial
            .WithStage(DamageStage.Rubble)
            .WithFire(FireState.BurnedOut)
            .WithBreachVariant(7)   // masked to 3
            .WithReserved(6);       // masked to 2

        Assert.Equal(DamageStage.Rubble, updated.Stage);
        Assert.Equal(FireState.BurnedOut, updated.Fire);
        Assert.Equal((byte)3, updated.BreachVariant);
        Assert.Equal((byte)2, updated.Reserved);
    }

    // ------------------------------------------------------------------ destruction.json

    [Fact]
    public void DestructionJson_LoadsAndCoversEveryArchetypeAndLandmarkKind()
    {
        DestructionConfig config = LoadRealConfig();

        Assert.Equal(90, config.LightThresholdPercent);
        Assert.Equal(60, config.GuttedThresholdPercent);
        Assert.Equal(15, config.RubbleThresholdPercent);
        Assert.Equal(180, config.ActiveFireSeconds);
        Assert.Equal(300, config.SmoulderingSeconds);

        for (int i = 0; i < StructureCell.Archetypes.Length; i++)
        {
            string name = StructureCell.Archetypes[i];
            Assert.True(config.TryGetHardness(name, out BuildingArchetypeHardness byName),
                $"Missing cell archetype '{name}'");
            Assert.Equal(byName, config.GetHardness((byte)i));
            Assert.True(byName.MaxHp >= 1);
            Assert.InRange(byName.FireChance, 0.0, 1.0);
            Assert.InRange(byName.RubbleHeightM, 1.0, 5.0);
        }

        foreach (string kind in DestructionConfig.RequiredLandmarkKinds)
        {
            Assert.True(config.TryGetHardness(kind, out BuildingArchetypeHardness lm),
                $"Missing landmark kind '{kind}'");
            Assert.True(lm.MaxHp >= 1);
            byte idx = DestructionConfig.ArchetypeIndexForName(kind);
            Assert.NotEqual(DestructionConfig.UnknownArchetypeIndex, idx);
            Assert.Equal(lm, config.GetHardness(idx));
        }

        Assert.True(DestructionConfig.IsBridgeOrDamKind("bridge_arch"));
        Assert.True(DestructionConfig.IsBridgeOrDamKind("bridge_bascule"));
        Assert.True(DestructionConfig.IsBridgeOrDamKind("dam"));
        Assert.False(DestructionConfig.IsBridgeOrDamKind("cathedral"));
        Assert.False(DestructionConfig.IsBridgeOrDamKind("pen"));
        Assert.False(DestructionConfig.IsDeferredStructureKind("bridge_arch"));

        // Ordering sanity: shed < house < townhouse < industrial < church < cathedral < fort < dam
        Assert.True(config.GetHardness("shed").MaxHp < config.GetHardness("house").MaxHp);
        Assert.True(config.GetHardness("house").MaxHp < config.GetHardness("townhouse").MaxHp);
        Assert.True(config.GetHardness("townhouse").MaxHp < config.GetHardness("industrial").MaxHp);
        Assert.True(config.GetHardness("industrial").MaxHp < config.GetHardness("church").MaxHp);
        Assert.True(config.GetHardness("church").MaxHp < config.GetHardness("cathedral").MaxHp);
        Assert.True(config.GetHardness("cathedral").MaxHp < config.GetHardness("fort").MaxHp);
        Assert.True(config.GetHardness("fort").MaxHp < config.GetHardness("dam").MaxHp);

        // Matches CreateDefault() so unit tests using CreateDefault() match shipping data.
        DestructionConfig builtIn = DestructionConfig.CreateDefault();
        for (int i = 0; i < StructureCell.Archetypes.Length; i++)
        {
            Assert.Equal(config.GetHardness((byte)i), builtIn.GetHardness((byte)i));
        }

        // Unknown index/name falls back cleanly to DefaultHardness.
        Assert.Equal(config.DefaultHardness, config.GetHardness(255));
        Assert.Equal(config.DefaultHardness, config.GetHardness("nonexistent_kind"));
    }

    [Fact]
    public void DestructionJson_RejectsCannonOrMgMultipliers()
    {
        // Owner decision 2026-12-07: bombs and rockets only; guns never damage buildings.
        string realJson = File.ReadAllText(
            Path.Combine(AppContext.BaseDirectory, "structures", "destruction.json"));
        Assert.DoesNotContain("cannonMultiplier", realJson, StringComparison.OrdinalIgnoreCase);
        Assert.DoesNotContain("mgMultiplier", realJson, StringComparison.OrdinalIgnoreCase);

        string poisoned = realJson.Replace(
            "\"rubbleHeightM\": 1.8,",
            "\"rubbleHeightM\": 1.8, \"cannonMultiplier\": 1.0,");
        Assert.Throws<InvalidDataException>(() => DestructionConfigLoader.Parse(poisoned));
    }

    [Fact]
    public void DestructionJson_ValidationRejectsBadVersionDuplicatesMissingAndOutOfRange()
    {
        string realJson = File.ReadAllText(
            Path.Combine(AppContext.BaseDirectory, "structures", "destruction.json"));

        Assert.Throws<InvalidDataException>(() => DestructionConfigLoader.Parse(""));
        Assert.Throws<InvalidDataException>(() => DestructionConfigLoader.Parse("{invalid"));
        Assert.Throws<InvalidDataException>(() =>
            DestructionConfigLoader.Parse(realJson.Replace("\"version\": 1", "\"version\": 2")));
        Assert.Throws<InvalidDataException>(() =>
            DestructionConfigLoader.Parse(realJson.Replace("\"maxHp\": 300", "\"maxHp\": 0")));
        Assert.Throws<InvalidDataException>(() =>
            DestructionConfigLoader.Parse(realJson.Replace("\"maxHp\": 300", "\"maxHp\": 70000")));
        Assert.Throws<InvalidDataException>(() =>
            DestructionConfigLoader.Parse(realJson.Replace("\"fireChance\": 0.55", "\"fireChance\": 1.5")));
        Assert.Throws<InvalidDataException>(() =>
            DestructionConfigLoader.Parse(realJson.Replace("\"rubbleHeightM\": 1.8", "\"rubbleHeightM\": 0.0")));
        Assert.Throws<InvalidDataException>(() =>
            DestructionConfigLoader.Parse(realJson.Replace("\"guttedPercent\": 60", "\"guttedPercent\": 95")));

        // Missing a required archetype fails loudly.
        Assert.Throws<InvalidDataException>(() =>
            DestructionConfigLoader.Parse(realJson.Replace("\"id\": \"shed\"", "\"id\": \"custom_extra\"")));

        // Duplicate archetype id fails loudly.
        Assert.Throws<InvalidDataException>(() =>
            DestructionConfigLoader.Parse(realJson.Replace("\"id\": \"barn\"", "\"id\": \"shed\"")));
    }

    [Fact]
    public void StageForHp_MatchesExactIntegerThresholds()
    {
        DestructionConfig config = DestructionConfig.CreateDefault();

        // maxHp = 1000: >900 Intact, 601..900 Light, 151..600 Gutted, 0..150 Rubble.
        Assert.Equal(DamageStage.Intact, config.StageForHp(1000, 1000));
        Assert.Equal(DamageStage.Intact, config.StageForHp(901, 1000));
        Assert.Equal(DamageStage.Light, config.StageForHp(900, 1000));
        Assert.Equal(DamageStage.Light, config.StageForHp(601, 1000));
        Assert.Equal(DamageStage.Gutted, config.StageForHp(600, 1000));
        Assert.Equal(DamageStage.Gutted, config.StageForHp(151, 1000));
        Assert.Equal(DamageStage.Rubble, config.StageForHp(150, 1000));
        Assert.Equal(DamageStage.Rubble, config.StageForHp(0, 1000));
    }
}
