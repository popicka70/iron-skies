using System;
using System.Collections.Generic;
using System.IO;
using System.Text.Json;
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

        // Flat extruded industrial mesh should get OBB-aligned skylight monitors; pitched courtyard
        // mesh gets no monitors, and any rooftop chimneys must sit strictly on the solid wings (outside the 12..28 hole).
        var monitors = new List<RoofFurniturePlacement>();
        BuildingRoofFurniturePlanner.PlanForExtrudedMesh(10, industrial, in kit, monitors);
        Assert.Contains(monitors, m => m.Kind == RoofFurnitureKind.RoofMonitor && m.IsExtruded);
        monitors.Clear();
        BuildingRoofFurniturePlanner.PlanForExtrudedMesh(11, courtyard, in kit, monitors);
        Assert.DoesNotContain(monitors, m => m.Kind == RoofFurnitureKind.RoofMonitor);
        Assert.All(monitors, m =>
        {
            Assert.Equal(RoofFurnitureKind.Chimney, m.Kind);
            bool inHole = m.EastM > 12.0f && m.EastM < 28.0f && m.NorthM > 12.0f && m.NorthM < 28.0f;
            Assert.False(inHole, $"Chimney placed inside courtyard hole at ({m.EastM}, {m.NorthM})");
        });
    }

    [Fact]
    public void RoofEnricherUpgradesEuropeanResidentialFlatRoofsAndPreservesIndustrialAndNorthAfrica()
    {
        string kitsDir = Path.GetFullPath(
            Path.Combine(AppContext.BaseDirectory, "..", "..", "..", "..", "..",
                "game", "assets", "structures", "kits"));
        BuildingKitProfile central = BuildingKitProfile.ParseJson(File.ReadAllText(Path.Combine(kitsDir, "central_europe.json")));
        BuildingKitProfile paris = BuildingKitProfile.ParseJson(File.ReadAllText(Path.Combine(kitsDir, "paris_haussmann.json")));
        BuildingKitProfile northAfrica = BuildingKitProfile.ParseJson(File.ReadAllText(Path.Combine(kitsDir, "north_africa.json")));

        var records = new StructureCell.Record[60];
        for (int i = 0; i < 40; i++)
        {
            records[i] = new StructureCell.Record
            {
                Id = ((ulong)(1000 + i) << 3) | 0,
                East = i * 20.0f,
                North = 100.0f,
                Length = 16.0f,
                Width = 10.0f,
                Eave = 12.0f,
                Roof = StructureCell.Roof.Flat,
                Pitch = 0,
                Archetype = (byte)(i % 3), // house, townhouse, apartment
                Variant = (byte)(i % 8),
            };
        }
        // Two multi-part siblings sharing footprint ID (Id >> 3 == 9999)
        records[40] = new StructureCell.Record { Id = (9999UL << 3) | 0, Length = 14, Width = 9, Eave = 11, Roof = StructureCell.Roof.Flat, Archetype = 2 };
        records[41] = new StructureCell.Record { Id = (9999UL << 3) | 1, Length = 12, Width = 9, Eave = 11, Roof = StructureCell.Roof.Flat, Archetype = 2 };
        // Industrial, hangar, fort, shed must remain flat
        for (int i = 42; i < 60; i++)
        {
            byte arch = (i % 4) switch { 0 => (byte)15, 1 => (byte)16, 2 => (byte)14, _ => (byte)5 };
            records[i] = new StructureCell.Record { Id = ((ulong)(2000 + i) << 3), Length = 28, Width = 14, Eave = 8, Roof = StructureCell.Roof.Flat, Archetype = arch };
        }

        var centralCopy = (StructureCell.Record[])records.Clone();
        BuildingRoofEnricher.EnrichRecordRoofs(centralCopy, in central);
        int upgraded = 0;
        for (int i = 0; i < 40; i++)
        {
            if (centralCopy[i].Roof != StructureCell.Roof.Flat)
            {
                upgraded++;
                Assert.InRange(centralCopy[i].Pitch, 18, 56);
            }
        }
        Assert.True(upgraded >= 34, $"Expected >=34/40 European residential flats upgraded, got {upgraded}");
        Assert.Equal(centralCopy[40].Roof, centralCopy[41].Roof);
        Assert.Equal(centralCopy[40].Pitch, centralCopy[41].Pitch);
        for (int i = 42; i < 60; i++)
        {
            Assert.Equal(StructureCell.Roof.Flat, centralCopy[i].Roof);
        }

        var parisCopy = (StructureCell.Record[])records.Clone();
        BuildingRoofEnricher.EnrichRecordRoofs(parisCopy, in paris);
        int mansards = 0;
        for (int i = 0; i < 40; i++)
        {
            if (parisCopy[i].Roof == StructureCell.Roof.Mansard) mansards++;
        }
        Assert.True(mansards >= 18, $"Expected Paris mansard dominance, got {mansards}/40");

        var africaCopy = (StructureCell.Record[])records.Clone();
        BuildingRoofEnricher.EnrichRecordRoofs(africaCopy, in northAfrica);
        Assert.All(africaCopy, r => Assert.Equal(StructureCell.Roof.Flat, r.Roof));
    }

    [Fact]
    public void ExtrudedRoofBuilderPitchesFlatApartmentCourtyardsAndMicroEdgePolygons()
    {
        var kit = BuildingKitProfile.Default;
        kit.ExtrudedPitchedChance = 1.0f;

        // Apartment block tagged Roof.Flat (as offline build_structures.py emits) with a 0.4 m
        // stairwell micro-edge jog that previously failed edge-offset validation.
        var jogged = new StructureCell.Mesh
        {
            Id = 9055UL,
            Archetype = 2, // apartment
            Variant = 1,
            Roof = StructureCell.Roof.Flat,
            Eave = 15.0f,
            RingSizes = new[] { 8 },
            Points = new float[]
            {
                0, 0,  14, 0,  14, 0.4f,  14.4f, 0.4f,  14.4f, 0,  32, 0,  32, 14,  0, 14,
            },
            Triangles = new ushort[]
            {
                0, 1, 7,  1, 2, 7,  2, 3, 7,  3, 4, 7,  4, 5, 7,  5, 6, 7,
            },
        };

        var ws = new ExtrudedRoofWorkspace();
        var tris = new List<ExtrudedRoofBuilder.RoofVertex>();
        ExtrudedRoofBuilder.BuildResult res = ExtrudedRoofBuilder.BuildRoof(
            jogged, 0, 0, 16, 7, topY: 15.0f, bodyTop: 15.0f, in kit, tris, ws);

        Assert.True(res.UsedPitchedRoof);
        Assert.True(res.RidgeHeightM > 1.2f);
        Assert.True(res.TriangleCount >= 12);
        Assert.All(tris, v => Assert.True(float.IsFinite(v.X) && float.IsFinite(v.Y) && float.IsFinite(v.Z)));

        // Historic multi-courtyard civic palace tagged industrial (RingSizes.Length >= 2) gets pitched roof,
        // while single-ring industrial factory slab stays parapeted flat.
        var palace = new StructureCell.Mesh
        {
            Id = 9056UL,
            Archetype = 15, // industrial (historic multi-courtyard palace/ministry)
            Variant = 0,
            Roof = StructureCell.Roof.Flat,
            Eave = 14.0f,
            RingSizes = new[] { 4, 4 },
            Points = new float[]
            {
                0, 0, 40, 0, 40, 40, 0, 40,
                12, 12, 12, 28, 28, 28, 28, 12,
            },
            Triangles = new ushort[]
            {
                0, 1, 4, 1, 7, 4,
                1, 2, 7, 2, 6, 7,
                2, 3, 6, 3, 5, 6,
                3, 0, 5, 0, 4, 5,
            },
        };
        tris.Clear();
        ExtrudedRoofBuilder.BuildResult palaceRes = ExtrudedRoofBuilder.BuildRoof(
            palace, 0, 0, 20, 20, topY: 14.0f, bodyTop: 14.0f, in kit, tris, ws);
        Assert.True(palaceRes.UsedPitchedRoof);
        Assert.True(palaceRes.RidgeHeightM > 1.0f);
    }

    [Fact]
    public void PaletteResolverFixesFlatRoofsAndWallRoofCollisionsAcrossAll40Palettes()
    {
        string structDir = Path.GetFullPath(
            Path.Combine(AppContext.BaseDirectory, "..", "..", "..", "..", "..",
                "game", "assets", "structures"));
        string palettesDir = Path.Combine(structDir, "palettes");
        string bindingsPath = Path.Combine(structDir, "kits", "palette_bindings.json");
        using JsonDocument bindingsDoc = JsonDocument.Parse(File.ReadAllText(bindingsPath));
        JsonElement bindingsRoot = bindingsDoc.RootElement;

        string[] paletteFiles = Directory.GetFiles(palettesDir, "*.json");
        Assert.True(paletteFiles.Length >= 40, $"Expected >=40 palettes, found {paletteFiles.Length}");

        int remappedTotal = 0;
        foreach (string file in paletteFiles)
        {
            string name = Path.GetFileNameWithoutExtension(file);
            using JsonDocument palDoc = JsonDocument.Parse(File.ReadAllText(file));
            JsonElement root = palDoc.RootElement;
            float[][] walls = JsonSerializer.Deserialize<float[][]>(root.GetProperty("walls").GetRawText())!;
            float[][] roofs = JsonSerializer.Deserialize<float[][]>(root.GetProperty("roofs").GetRawText())!;

            bool isNorthAfrica = string.Equals(name, "northafrica", StringComparison.OrdinalIgnoreCase);
            int[] roofMats = new int[16];
            Array.Fill(roofMats, BuildingPaletteResolver.SliceSlate);
            if (bindingsRoot.TryGetProperty(name, out JsonElement bindElem)
                && bindElem.TryGetProperty("roofMaterials", out JsonElement rmElem))
            {
                int idx = 0;
                foreach (JsonElement item in rmElem.EnumerateArray())
                {
                    if (idx < 16) roofMats[idx++] = item.GetInt32();
                }
            }

            int[] flatIdx = BuildingPaletteResolver.ResolveFlatRoofIndices(roofs, roofMats, isNorthAfrica);
            int[] pitchedIdx = BuildingPaletteResolver.ResolvePitchedRoofIndices(roofs, roofMats, isNorthAfrica);
            Assert.NotEmpty(flatIdx);
            Assert.NotEmpty(pitchedIdx);
            if (!isNorthAfrica)
            {
                foreach (int pi in pitchedIdx)
                {
                    Assert.NotEqual(BuildingPaletteResolver.SliceTarGravel, roofMats[pi]);
                }
                foreach (int fi in flatIdx)
                {
                    int sl = roofMats[fi];
                    Assert.NotEqual(BuildingPaletteResolver.SliceClayTile, sl);
                    Assert.NotEqual(BuildingPaletteResolver.SliceBeavertail, sl);
                }

                // Bright European zinc roofs must calibrate down below chalk-white 0.45 sRGB luma.
                for (int ri = 0; ri < roofs.Length; ri++)
                {
                    if (roofMats[ri] == BuildingPaletteResolver.SliceZinc)
                    {
                        float chroma = MathF.Max(roofs[ri][0], MathF.Max(roofs[ri][1], roofs[ri][2]))
                            - MathF.Min(roofs[ri][0], MathF.Min(roofs[ri][1], roofs[ri][2]));
                        if (chroma < 0.10f)
                        {
                            var cal = BuildingPaletteResolver.CalibrateRoofSrgb(
                                roofs[ri][0], roofs[ri][1], roofs[ri][2], roofMats[ri], false);
                            float luma = 0.299f * cal.R + 0.587f * cal.G + 0.114f * cal.B;
                            Assert.True(luma <= 0.45f, $"{name} roof[{ri}] zinc luma too bright: {luma:0.000}");
                        }
                    }
                }
            }

            foreach (JsonProperty archProp in root.GetProperty("archetypes").EnumerateObject())
            {
                int[] rawW = JsonSerializer.Deserialize<int[]>(archProp.Value.GetProperty("walls").GetRawText())!;
                int[] rawR = JsonSerializer.Deserialize<int[]>(archProp.Value.GetProperty("roofs").GetRawText())!;
                BuildingPaletteResolver.BuildContrastedArchetypePairs(
                    archProp.Name, rawW, rawR, walls, roofs, roofMats, isNorthAfrica,
                    out int[] alignedW, out int[] alignedR);
                Assert.Equal(alignedW.Length, alignedR.Length);
                for (int v = 0; v < alignedR.Length; v++)
                {
                    if (alignedR[v] != rawR[v % rawR.Length]) remappedTotal++;
                }
            }
        }

        Assert.True(remappedTotal > 100, $"Expected >100 colliding wall/roof pairs resolved, got {remappedTotal}");
    }
}
