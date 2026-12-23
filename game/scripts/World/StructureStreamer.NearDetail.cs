using System;
using System.Buffers;
using System.Collections.Generic;
using Godot;
using FileAccess = Godot.FileAccess;
using IronSkies.FlightModel.World;

namespace IronSkies.Game.World;

/// <summary>
/// Two-tier L0a near-detail management (&lt;= 1.6 km), regional architectural kit loading,
/// worker-thread terrace clustering &amp; rooftop furniture placement, and destruction parity
/// (ADR-0043 / Spec 0078).
/// </summary>
public sealed partial class StructureStreamer : Node3D
{
    private const double NearDetailBaseRadius = 1600.0;
    private const float NearFurnitureFadeStart = 1200.0f;
    private const float NearFurnitureFadeEnd = 1600.0f;

    private static readonly string[] FurnitureNodeNames =
    {
        "NearChimneys", "NearDormers", "NearPartyWalls", "NearRoofMonitors",
    };

    private static readonly StringName ParamWallMaterials = new("wall_materials");
    private static readonly StringName ParamRoofMaterials = new("roof_materials");
    private static readonly StringName ParamKitFacadeParams = new("kit_facade_params");
    private static readonly StringName ParamKitFacadeParams2 = new("kit_facade_params2");

    private sealed class PaletteBinding
    {
        public string? Kit { get; set; }
        public int[]? WallMaterials { get; set; }
        public int[]? RoofMaterials { get; set; }
    }

    private readonly Dictionary<string, BuildingKitProfile> _kits = new(StringComparer.Ordinal);
    private Dictionary<string, PaletteBinding>? _paletteBindings;

    private PaletteBinding? GetPaletteBinding(string paletteName)
    {
        if (_paletteBindings is null)
        {
            const string path = "res://assets/structures/kits/palette_bindings.json";
            if (FileAccess.FileExists(path))
            {
                _paletteBindings = System.Text.Json.JsonSerializer.Deserialize<Dictionary<string, PaletteBinding>>(
                    FileAccess.GetFileAsString(path), Options) ?? new(StringComparer.OrdinalIgnoreCase);
            }
            else
            {
                _paletteBindings = new Dictionary<string, PaletteBinding>(StringComparer.OrdinalIgnoreCase);
            }
        }

        return _paletteBindings.TryGetValue(paletteName, out PaletteBinding? found) ? found : null;
    }
    private ArrayMesh[] _nearKit = Array.Empty<ArrayMesh>();
    private int[] _nearKitTriangles = Array.Empty<int>();
    private ArrayMesh[] _furnitureKit = Array.Empty<ArrayMesh>();
    private int[] _furnitureKitTriangles = Array.Empty<int>();

    [ThreadStatic]
    private static TerraceClusterWorkspace? t_clusterWorkspace;

    [ThreadStatic]
    private static List<ExtrudedRoofBuilder.RoofVertex>? t_extrudedRoofScratch;

    private static List<ExtrudedRoofBuilder.RoofVertex> GetExtrudedRoofScratch() =>
        t_extrudedRoofScratch ??= new List<ExtrudedRoofBuilder.RoofVertex>(512);

    private double EffectiveNearDetailRadius =>
        _qualityDetailScale <= 0.55 ? 0.0
        : _qualityDetailScale <= 0.80 ? 1000.0
        : NearDetailBaseRadius;

    private Vector4 CurrentFurnitureFade()
    {
        float end = (float)Math.Max(EffectiveNearDetailRadius, 400.0);
        float start = end * (NearFurnitureFadeStart / NearFurnitureFadeEnd);
        return new Vector4(-2.0f, -1.0f, start, end);
    }

    private void InitNearDetailKits()
    {
        _nearKit = StructureKit.BuildNearAll();
        _nearKitTriangles = new int[_nearKit.Length];
        for (int i = 0; i < _nearKit.Length; i++)
        {
            Godot.Collections.Array arrays = _nearKit[i].SurfaceGetArrays(0);
            _nearKitTriangles[i] = arrays[(int)Mesh.ArrayType.Vertex].AsVector3Array().Length / 3;
        }

        _furnitureKit = StructureKit.BuildFurnitureAll();
        _furnitureKitTriangles = new int[_furnitureKit.Length];
        for (int i = 0; i < _furnitureKit.Length; i++)
        {
            Godot.Collections.Array arrays = _furnitureKit[i].SurfaceGetArrays(0);
            _furnitureKitTriangles[i] = arrays[(int)Mesh.ArrayType.Vertex].AsVector3Array().Length / 3;
        }
    }

    private BuildingKitProfile LoadBuildingKit(string? kitName)
    {
        string key = string.IsNullOrWhiteSpace(kitName) ? "default" : kitName.Trim();
        if (_kits.TryGetValue(key, out BuildingKitProfile cached))
        {
            return cached;
        }

        BuildingKitProfile loaded = BuildingKitProfile.Default;
        if (key != "default")
        {
            string path = $"res://assets/structures/kits/{key}.json";
            if (FileAccess.FileExists(path))
            {
                loaded = BuildingKitProfile.ParseJson(FileAccess.GetFileAsString(path));
            }
            else
            {
                GD.PushWarning($"Structures: building kit '{path}' missing; using default");
            }
        }

        _kits[key] = loaded;
        return loaded;
    }

    private static int[] BuildMaterialIndexTable(int[]? source, int fallbackSlice)
    {
        var table = new int[16];
        for (int i = 0; i < table.Length; i++)
        {
            int slice = source is not null && i < source.Length ? source[i] : fallbackSlice;
            table[i] = Math.Clamp(slice, 0, StructTextureNames.Length - 1);
        }

        return table;
    }

    private static void ApplyKitAndMaterialUniforms(ShaderMaterial material, PaletteSet palette)
    {
        material.SetShaderParameter(ParamWallMaterials, palette.WallMaterialTable);
        material.SetShaderParameter(ParamRoofMaterials, palette.RoofMaterialTable);
        BuildingKitProfile kit = palette.Kit;
        material.SetShaderParameter(
            ParamKitFacadeParams,
            new Vector4(kit.GroundFloorHeightM, kit.ShopfrontChance, kit.CorniceStrength, kit.ShutterChance));
        material.SetShaderParameter(
            ParamKitFacadeParams2,
            new Vector4(kit.AtticWindowChance, kit.GlassReflectivity, kit.EaveOverhangM, 0.0f));
    }

    /// <summary>
    /// Runs on the background worker thread for 2 km cells: clusters multi-part siblings and
    /// terrace rows, and plans metric L0a rooftop furniture placements in parent-record order.
    /// </summary>
    private static void PlanCellNearDetailOnWorker(
        StructureCell.Data data,
        PaletteSet palette,
        bool[]? recordInWater,
        bool[]? meshInWater,
        out RecordClusterInfo[]? clusterInfo,
        out List<RoofFurniturePlacement>? furniture,
        out int[]? furnitureCounts)
    {
        int n = data.Records.Length;
        int m = data.Meshes.Length;
        if (n == 0 && m == 0)
        {
            clusterInfo = null;
            furniture = null;
            furnitureCounts = null;
            return;
        }

        BuildingKitProfile kit = palette.Kit;
        if (n > 0)
        {
            clusterInfo = ArrayPool<RecordClusterInfo>.Shared.Rent(n);
            t_clusterWorkspace ??= new TerraceClusterWorkspace();
            TerraceClusterer.Analyze(data.Records, in kit, t_clusterWorkspace, clusterInfo.AsSpan(0, n));
        }
        else
        {
            clusterInfo = null;
        }

        furniture = new List<RoofFurniturePlacement>(Math.Min(n * 2 + m, 16_384));
        furnitureCounts = new int[BuildingRoofFurniturePlanner.KindCount];
        for (int i = 0; i < n; i++)
        {
            if (recordInWater is not null && recordInWater[i])
            {
                continue;
            }

            int before = furniture.Count;
            BuildingRoofFurniturePlanner.PlanForRecord(i, in data.Records[i], in clusterInfo![i], in kit, furniture);
            for (int f = before; f < furniture.Count; f++)
            {
                furnitureCounts[(int)furniture[f].Kind]++;
            }
        }

        for (int mi = 0; mi < m; mi++)
        {
            if (meshInWater is not null && meshInWater[mi])
            {
                continue;
            }

            int before = furniture.Count;
            BuildingRoofFurniturePlanner.PlanForExtrudedMesh(n + mi, data.Meshes[mi], in kit, furniture);
            for (int f = before; f < furniture.Count; f++)
            {
                furnitureCounts[(int)furniture[f].Kind]++;
            }
        }
    }

    private void WriteFurnitureForRecord(
        Job job,
        int recordIndex,
        bool skipRecord,
        double originEast,
        double originNorth,
        double centreEast,
        double centreNorth,
        float eaveTopY,
        Color buildingColour,
        float scorchF)
    {
        List<RoofFurniturePlacement>? list = job.Decoded.Furniture;
        if (list is null || job.FurnitureCursor >= list.Count)
        {
            return;
        }

        while (job.FurnitureCursor < list.Count && list[job.FurnitureCursor].ParentIndex < recordIndex)
        {
            job.FurnitureCursor++;
        }

        while (job.FurnitureCursor < list.Count && list[job.FurnitureCursor].ParentIndex == recordIndex)
        {
            RoofFurniturePlacement item = list[job.FurnitureCursor++];
            int k = (int)item.Kind;
            if (job.FurnitureBuffers is null || job.FurnitureFilled is null)
            {
                continue;
            }

            float[]? buf = job.FurnitureBuffers[k];
            if (buf is null)
            {
                continue;
            }

            int slot = job.FurnitureFilled[k];
            int o = slot * FloatsPerInstance;
            if (o + FloatsPerInstance > buf.Length)
            {
                continue;
            }

            if (skipRecord)
            {
                Array.Clear(buf, o, FloatsPerInstance);
                if (job.FurnitureParentRecords?[k] is { } pMap && slot < pMap.Length)
                {
                    pMap[slot] = recordIndex;
                }
                job.FurnitureFilled[k] = slot + 1;
                continue;
            }

            float c = MathF.Cos(item.YawRad);
            float s = MathF.Sin(item.YawRad);
            var xAxis = new Vector3(c, 0.0f, -s) * item.LengthM;
            var yAxis = new Vector3(0.0f, item.HeightM, 0.0f);
            var zAxis = new Vector3(s, 0.0f, c) * item.WidthM;
            var origin = new Vector3(
                (float)(originEast + item.EastM - centreEast),
                eaveTopY + item.BaseAboveEaveM,
                (float)-(originNorth + item.NorthM - centreNorth));

            // Chimneys & party walls carry style=0 (no windows on chimney/firewall shafts);
            // dormers keep style=1 (small glazed pane); monitors keep style=4 (clerestory glazing).
            int furnStyle = item.Kind switch
            {
                RoofFurnitureKind.Dormer => 1,
                RoofFurnitureKind.RoofMonitor => 4,
                _ => 0,
            };
            float seed = (BuildingRoofFurniturePlanner.Hash01(item.SeedId, 13) * 255.0f) / 255.0f;
            Color col = new(buildingColour.R, buildingColour.G, furnStyle / 15.0f, seed);

            buf[o + 0] = xAxis.X; buf[o + 1] = yAxis.X; buf[o + 2] = zAxis.X; buf[o + 3] = origin.X;
            buf[o + 4] = xAxis.Y; buf[o + 5] = yAxis.Y; buf[o + 6] = zAxis.Y; buf[o + 7] = origin.Y;
            buf[o + 8] = xAxis.Z; buf[o + 9] = yAxis.Z; buf[o + 10] = zAxis.Z; buf[o + 11] = origin.Z;
            buf[o + 12] = col.R; buf[o + 13] = col.G; buf[o + 14] = col.B; buf[o + 15] = col.A;
            buf[o + 16] = 0.0f; buf[o + 17] = scorchF; buf[o + 18] = 0.0f; buf[o + 19] = 0.0f;

            if (job.FurnitureParentRecords?[k] is { } parents && slot < parents.Length)
            {
                parents[slot] = recordIndex;
            }

            job.FurnitureFilled[k] = slot + 1;
        }
    }

    private void QueueFurnitureCommits(
        Job job,
        Node3D node,
        PaletteSet palette,
        double centreEast,
        double centreNorth,
        float size,
        float fullHalfDiag,
        float agl,
        bool startNear)
    {
        if (job.FurnitureBuffers is null || job.FurnitureFilled is null || _furnitureKit.Length == 0)
        {
            return;
        }

        Vector4 furnFade = CurrentFurnitureFade();
        float furnRangeEnd = StructureStreamingMath.ComputeVisibilityRangeEnd(
            (float)Math.Max(EffectiveNearDetailRadius, 400.0), size, agl);

        for (int k = 0; k < BuildingRoofFurniturePlanner.KindCount; k++)
        {
            int kind = k;
            int count = job.FurnitureFilled[kind];
            if (count == 0 || job.FurnitureBuffers[kind] is null)
            {
                continue;
            }

            job.CommitSteps!.Add(() =>
            {
                var multiMesh = new MultiMesh
                {
                    TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
                    UseColors = true,
                    UseCustomData = true,
                    Mesh = _furnitureKit[kind],
                };
                multiMesh.InstanceCount = count;
                multiMesh.Buffer = job.FurnitureBuffers[kind]!;
                var instance = new MultiMeshInstance3D
                {
                    Name = FurnitureNodeNames[kind],
                    Layers = VisualLayer,
                    Multimesh = multiMesh,
                    MaterialOverride = palette.InstancedMaterial,
                    CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
                    GIMode = GeometryInstance3D.GIModeEnum.Disabled,
                    VisibilityRangeEnd = furnRangeEnd,
                    VisibilityRangeEndMargin = 120.0f,
                    Visible = startNear,
                };
                instance.SetInstanceShaderParameter("fade", furnFade);
                node.AddChild(instance);
                job.FurnitureInstances![kind] = instance;
                job.Instances += count;
                job.GeometryInstances++;
                job.TrianglesInstanced += (long)count * _furnitureKitTriangles[kind];
                job.Bytes += job.FurnitureBuffers[kind]!.Length * sizeof(float);
            });
        }
    }

    private bool IsCellInNearDetailRange(int cellX, int cellY)
    {
        double radius = EffectiveNearDetailRadius;
        if (radius <= 1.0 || double.IsNaN(_focusEast) || double.IsNaN(_focusNorth))
        {
            return false;
        }

        return RectDistance(cellX, cellY, _cellSize) <= radius;
    }

    /// <summary>
    /// Swaps 2 km cells between the detailed L0a near kit (+ rooftop furniture) inside 1.6 km
    /// and the lightweight L0b/L1 simple kit beyond 1.6 km without reallocating buffers.
    /// </summary>
    private void UpdateNearDetail()
    {
        if (_nearKit.Length == 0)
        {
            return;
        }

        double radius = EffectiveNearDetailRadius;
        Vector4 furnFade = CurrentFurnitureFade();
        float furnRangeEnd = StructureStreamingMath.ComputeVisibilityRangeEnd(
            (float)Math.Max(radius, 400.0), (float)_cellSize, _currentAgl);

        foreach (Resident resident in _resident.Values)
        {
            if (resident.Kind != Kind.Cell)
            {
                continue;
            }

            (int cx, int cy) = (
                (int)Math.Floor(resident.Centre.X / _cellSize),
                (int)Math.Floor(resident.Centre.Y / _cellSize));
            bool wantNear = radius > 1.0 && RectDistance(cx, cy, _cellSize) <= radius;
            if (wantNear == resident.NearDetailActive)
            {
                continue;
            }

            resident.NearDetailActive = wantNear;
            ApplyResidentNearDetail(resident, wantNear, furnFade, furnRangeEnd);
        }
    }

    private void ApplyResidentNearDetail(
        Resident resident, bool wantNear, Vector4 furnFade, float furnRangeEnd)
    {
        if (resident.CellRoofInstances is { } roofLists)
        {
            for (int r = 0; r < roofLists.Length; r++)
            {
                if (roofLists[r] is { } list)
                {
                    ArrayMesh targetMesh = wantNear ? _nearKit[r] : _kit[r];
                    for (int i = 0; i < list.Count; i++)
                    {
                        MultiMeshInstance3D mmi = list[i];
                        if (GodotObject.IsInstanceValid(mmi) && mmi.Multimesh is { } mm && !ReferenceEquals(mm.Mesh, targetMesh))
                        {
                            mm.Mesh = targetMesh;
                        }
                    }
                }
            }
        }

        if (resident.FurnitureInstances is { } furnLists)
        {
            for (int k = 0; k < furnLists.Length; k++)
            {
                if (furnLists[k] is { } list)
                {
                    for (int i = 0; i < list.Count; i++)
                    {
                        MultiMeshInstance3D mmi = list[i];
                        if (!GodotObject.IsInstanceValid(mmi))
                        {
                            continue;
                        }

                        mmi.Visible = wantNear;
                        if (wantNear)
                        {
                            mmi.VisibilityRangeEnd = furnRangeEnd;
                            mmi.SetInstanceShaderParameter("fade", furnFade);
                        }
                    }
                }
            }
        }
    }

    /// <summary>
    /// Hides any L0a rooftop furniture belonging to a destroyed building record (ADR-0043).
    /// </summary>
    private static void HideFurnitureForDestroyedRecord(CellGeometryBatch batch, int recordIndex)
    {
        if (batch.FurnitureInstances is null || batch.FurnitureBuffers is null || batch.FurnitureParentRecords is null)
        {
            return;
        }

        for (int k = 0; k < BuildingRoofFurniturePlanner.KindCount; k++)
        {
            MultiMeshInstance3D? inst = batch.FurnitureInstances[k];
            float[]? buf = batch.FurnitureBuffers[k];
            int[]? parents = batch.FurnitureParentRecords[k];
            if (inst is null || buf is null || parents is null || !GodotObject.IsInstanceValid(inst))
            {
                continue;
            }

            MultiMesh? mm = inst.Multimesh;
            if (mm is null)
            {
                continue;
            }

            // Parent indices are monotonically non-decreasing (planned in record order) -> binary search!
            int lo = 0, hi = parents.Length - 1, found = -1;
            while (lo <= hi)
            {
                int mid = lo + ((hi - lo) >> 1);
                int p = parents[mid];
                if (p < recordIndex)
                {
                    lo = mid + 1;
                }
                else if (p > recordIndex)
                {
                    hi = mid - 1;
                }
                else
                {
                    found = mid;
                    hi = mid - 1;
                }
            }

            if (found < 0)
            {
                continue;
            }

            for (int slot = found; slot < parents.Length && parents[slot] == recordIndex; slot++)
            {
                int o = slot * FloatsPerInstance;
                if (o + 12 <= buf.Length)
                {
                    Array.Clear(buf, o, 12);
                }
                mm.SetInstanceTransform(slot, ZeroTransform);
            }
        }
    }
}
