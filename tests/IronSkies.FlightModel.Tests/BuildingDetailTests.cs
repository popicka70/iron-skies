using System;
using System.Collections.Generic;
using System.IO;
using IronSkies.FlightModel.World;
using Xunit;

namespace IronSkies.FlightModel.Tests;

public sealed class BuildingDetailTests
{
    [Fact]
    public void AllRegionalKitJsonFilesParseCleanly()
    {
        string kitsDir = Path.GetFullPath(
            Path.Combine(AppContext.BaseDirectory, "..", "..", "..", "..", "..",
                "game", "assets", "structures", "kits"));
        Assert.True(Directory.Exists(kitsDir), $"Expected kits dir at {kitsDir}");
        string[] files = Directory.GetFiles(kitsDir, "*.json");
        int kitCount = 0;
        foreach (string file in files)
        {
            if (string.Equals(Path.GetFileName(file), "palette_bindings.json", StringComparison.Ordinal))
            {
                continue;
            }
            kitCount++;
            BuildingKitProfile kit = BuildingKitProfile.ParseJson(File.ReadAllText(file));
            Assert.False(string.IsNullOrWhiteSpace(kit.Id));
            Assert.InRange(kit.EaveOverhangM, 0.05f, 0.70f);
            Assert.InRange(kit.ParapetHeightM, 0.15f, 1.20f);
            Assert.InRange(kit.ChimneyChance, 0.0f, 1.0f);
            Assert.InRange(kit.TerraceCoherence, 0.0f, 1.0f);
            Assert.InRange(kit.GlassReflectivity, 0.2f, 1.0f);
        }
        Assert.Equal(8, kitCount);
        Assert.True(File.Exists(Path.Combine(kitsDir, "palette_bindings.json")));
    }

    [Fact]
    public void TerraceClustererUnifiesMultipartSiblingsAndHarmonizesTerraceRows()
    {
        var kit = BuildingKitProfile.Default;
        kit.TerraceCoherence = 1.0f;

        // Records 0 & 1 share footprint ID (id >> 3 == 100); record 1 is larger so its variant (5) wins.
        // Records 2, 3, 4 form a touching Victorian terrace row along East.
        // Record 5 is detached 60 m away and must stay independent.
        StructureCell.Record[] records =
        {
            new() { Id = (100UL << 3) | 0, East = 100, North = 100, Yaw = 0, Length = 8, Width = 6, Eave = 8, Roof = StructureCell.Roof.Gable, Pitch = 35, Archetype = 1, Variant = 1 },
            new() { Id = (100UL << 3) | 1, East = 109, North = 103, Yaw = MathF.PI * 0.5f, Length = 14, Width = 8, Eave = 8, Roof = StructureCell.Roof.Gable, Pitch = 35, Archetype = 1, Variant = 5 },
            new() { Id = (200UL << 3) | 0, East = 200, North = 200, Yaw = 0, Length = 10, Width = 7, Eave = 8, Roof = StructureCell.Roof.Gable, Pitch = 38, Archetype = 1, Variant = 2 },
            new() { Id = (201UL << 3) | 0, East = 210.2f, North = 200.1f, Yaw = 0.02f, Length = 10, Width = 7, Eave = 8.2f, Roof = StructureCell.Roof.Gable, Pitch = 38, Archetype = 1, Variant = 6 },
            new() { Id = (202UL << 3) | 0, East = 220.4f, North = 200.0f, Yaw = 0.0f, Length = 12, Width = 7, Eave = 8.0f, Roof = StructureCell.Roof.Gable, Pitch = 38, Archetype = 1, Variant = 3 },
            new() { Id = (300UL << 3) | 0, East = 300, North = 300, Yaw = 0.5f, Length = 10, Width = 7, Eave = 8, Roof = StructureCell.Roof.Gable, Pitch = 38, Archetype = 1, Variant = 7 },
        };

        var ws = new TerraceClusterWorkspace();
        var info = new RecordClusterInfo[records.Length];
        TerraceClusterer.Analyze(records, in kit, ws, info);

        Assert.True(info[0].IsMultiPart);
        Assert.True(info[1].IsMultiPart);
        Assert.Equal((byte)5, info[0].CanonicalVariant);
        Assert.Equal((byte)5, info[1].CanonicalVariant);

        Assert.True(info[2].IsTerraceMember);
        Assert.True(info[3].IsTerraceMember);
        Assert.True(info[4].IsTerraceMember);
        Assert.True(info[2].HasRightNeighbor);
        Assert.True(info[3].HasLeftNeighbor && info[3].HasRightNeighbor);
        Assert.True(info[4].HasLeftNeighbor);
        Assert.Equal((byte)3, info[2].CanonicalVariant);
        Assert.Equal((byte)3, info[3].CanonicalVariant);
        Assert.Equal((byte)3, info[4].CanonicalVariant);

        Assert.False(info[5].IsTerraceMember);
        Assert.Equal((byte)7, info[5].CanonicalVariant);
    }

    [Fact]
    public void RoofFurniturePlannerEmitsDeterministicMetricSilhouettesAndSkipsSheds()
    {
        var kit = BuildingKitProfile.Default;
        kit.ChimneyChance = 1.0f;
        kit.DormerChance = 1.0f;
        kit.PartyWallChance = 1.0f;
        kit.MonitorChance = 1.0f;

        var mansard = new StructureCell.Record
        {
            Id = 5000UL, East = 500, North = 500, Yaw = 0.3f,
            Length = 22.0f, Width = 10.0f, Eave = 15.0f,
            Roof = StructureCell.Roof.Mansard, Pitch = 45, Archetype = 2, Variant = 1,
        };
        var cluster = new RecordClusterInfo
        {
            CanonicalVariant = 1,
            Flags = RecordClusterInfo.FlagTerraceMember | RecordClusterInfo.FlagRightNeighbor,
        };
        var list = new List<RoofFurniturePlacement>();
        BuildingRoofFurniturePlanner.PlanForRecord(0, in mansard, in cluster, in kit, list);

        Assert.Contains(list, f => f.Kind == RoofFurnitureKind.Chimney);
        Assert.Contains(list, f => f.Kind == RoofFurnitureKind.Dormer);
        Assert.Contains(list, f => f.Kind == RoofFurnitureKind.PartyWall);
        Assert.All(list, f =>
        {
            Assert.True(float.IsFinite(f.EastM) && float.IsFinite(f.NorthM));
            Assert.True(f.LengthM > 0.2f && f.WidthM > 0.2f && f.HeightM > 0.3f);
        });

        var industrial = new StructureCell.Record
        {
            Id = 6000UL, East = 600, North = 600, Yaw = 0.0f,
            Length = 42.0f, Width = 18.0f, Eave = 9.0f,
            Roof = StructureCell.Roof.Flat, Pitch = 0, Archetype = 15, Variant = 0,
        };
        list.Clear();
        BuildingRoofFurniturePlanner.PlanForRecord(1, in industrial, default, in kit, list);
        Assert.Contains(list, f => f.Kind == RoofFurnitureKind.RoofMonitor);
        Assert.DoesNotContain(list, f => f.Kind == RoofFurnitureKind.Chimney);

        var tinyShed = new StructureCell.Record
        {
            Id = 7000UL, East = 100, North = 100, Yaw = 0.0f,
            Length = 3.5f, Width = 3.0f, Eave = 2.4f,
            Roof = StructureCell.Roof.Shed, Pitch = 15, Archetype = 5, Variant = 0,
        };
        list.Clear();
        BuildingRoofFurniturePlanner.PlanForRecord(2, in tinyShed, default, in kit, list);
        Assert.Empty(list);
    }

    [Fact]
    public void ExtrudedRoofBuilderBuildsPitchedCourtyardRoofAndParapetedIndustrialRoof()
    {
        var kit = BuildingKitProfile.Default;
        kit.ExtrudedPitchedChance = 1.0f;

        // O-shaped historic courtyard block (outer 40x40 CCW, inner 16x16 CW courtyard).
        var courtyard = new StructureCell.Mesh
        {
            Id = 9001UL,
            Archetype = 2, // apartment
            Variant = 0,
            Roof = StructureCell.Roof.Gable,
            Eave = 14.0f,
            RingSizes = new[] { 4, 4 },
            Points = new float[]
            {
                0, 0, 40, 0, 40, 40, 0, 40,       // outer CCW
                12, 12, 12, 28, 28, 28, 28, 12,   // inner hole CW
            },
            Triangles = new ushort[]
            {
                0, 1, 4, 1, 7, 4,
                1, 2, 7, 2, 6, 7,
                2, 3, 6, 3, 5, 6,
                3, 0, 5, 0, 4, 5,
            },
        };

        var tris = new List<ExtrudedRoofBuilder.RoofVertex>();
        ExtrudedRoofBuilder.BuildResult pitched = ExtrudedRoofBuilder.BuildRoof(
            courtyard, 0, 0, 20, 20, topY: 14.0f, bodyTop: 14.0f, in kit, tris);

        Assert.True(pitched.UsedPitchedRoof);
        Assert.True(pitched.RidgeHeightM > 1.0f);
        Assert.True(pitched.TriangleCount >= 16);
        Assert.Contains(tris, v => v.IsRoofSurface && v.Y > 15.0f);
        Assert.All(tris, v => Assert.True(float.IsFinite(v.X) && float.IsFinite(v.Y) && float.IsFinite(v.Z)));

        // Industrial flat polygon -> must produce parapet wall + recessed roof deck.
        var industrial = new StructureCell.Mesh
        {
            Id = 9002UL,
            Archetype = 15, // industrial
            Variant = 0,
            Roof = StructureCell.Roof.Flat,
            Eave = 9.0f,
            RingSizes = new[] { 4 },
            Points = new float[] { 0, 0, 50, 0, 50, 25, 0, 25 },
            Triangles = new ushort[] { 0, 1, 2, 0, 2, 3 },
        };
        tris.Clear();
        ExtrudedRoofBuilder.BuildResult flat = ExtrudedRoofBuilder.BuildRoof(
            industrial, 0, 0, 25, 12.5, topY: 9.0f, bodyTop: 9.0f, in kit, tris);

        Assert.False(flat.UsedPitchedRoof);
        Assert.True(flat.TriangleCount >= 10);
        Assert.Contains(tris, v => !v.IsRoofSurface && v.Y > 9.3f); // parapet coping above eave
        Assert.Contains(tris, v => v.IsRoofSurface && v.Y <= 9.2f); // recessed flat deck

        // Flat extruded industrial mesh should get OBB-aligned skylight monitors; courtyard hole mesh should not.
        var monitors = new List<RoofFurniturePlacement>();
        BuildingRoofFurniturePlanner.PlanForExtrudedMesh(10, industrial, in kit, monitors);
        Assert.Contains(monitors, m => m.Kind == RoofFurnitureKind.RoofMonitor && m.IsExtruded);
        monitors.Clear();
        BuildingRoofFurniturePlanner.PlanForExtrudedMesh(11, courtyard, in kit, monitors);
        Assert.Empty(monitors);
    }
}
