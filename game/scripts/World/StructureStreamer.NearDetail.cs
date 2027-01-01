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
    private const double NearDetailExitHysteresis = 200.0;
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
    private readonly BoundedPool<List<RoofFurniturePlacement>> _furnitureListPool = new(8);

    [ThreadStatic]
    private static TerraceClusterWorkspace? t_clusterWorkspace;

    [ThreadStatic]
    private static List<ExtrudedRoofBuilder.RoofVertex>? t_extrudedRoofScratch;

    [ThreadStatic]
    private static ExtrudedRoofWorkspace? t_extrudedRoofWorkspace;

    private static List<ExtrudedRoofBuilder.RoofVertex> GetExtrudedRoofScratch() =>
        t_extrudedRoofScratch ??= new List<ExtrudedRoofBuilder.RoofVertex>(4096);

    private static ExtrudedRoofWorkspace GetExtrudedRoofWorkspace() =>
        t_extrudedRoofWorkspace ??= new ExtrudedRoofWorkspace();

    private double EffectiveNearDetailRadius =>
        _qualityDetailScale <= 0.55 || GpuBudgetDiagnostics.NoNearDetail ? 0.0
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
            _nearKitTriangles[i] = StructureKit.TriangleCount(_nearKit[i]);
        }

        _furnitureKit = StructureKit.BuildFurnitureAll();
        _furnitureKitTriangles = new int[_furnitureKit.Length];
        for (int i = 0; i < _furnitureKit.Length; i++)
        {
            _furnitureKitTriangles[i] = StructureKit.TriangleCount(_furnitureKit[i]);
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

    private List<RoofFurniturePlacement> RentFurnitureList(int capacity)
    {
        if (_furnitureListPool.TryRent(out List<RoofFurniturePlacement>? list) && list is not null)
        {
            if (list.Capacity < capacity)
            {
                list.Capacity = capacity;
            }
            return list;
        }

        return new List<RoofFurniturePlacement>(capacity);
    }

    private void ReturnFurnitureList(List<RoofFurniturePlacement> list)
    {
        list.Clear();
        _furnitureListPool.Return(list);
    }

    /// <summary>
    /// Runs on the background worker thread for 2 km cells: clusters multi-part siblings and
    /// terrace rows, and plans metric L0a rooftop furniture placements in parent-record order.
    /// </summary>
    private void PlanCellNearDetailOnWorker(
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

        furniture = RentFurnitureList(Math.Min(n * 2 + m, 16_384));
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

    private static Aabb ComputeMultiMeshAabb(float[] buffer, int count)
    {
        if (count <= 0 || buffer.Length < FloatsPerInstance)
        {
            return new Aabb(new Vector3(-1.0f, -1.0f, -1.0f), new Vector3(2.0f, 2.0f, 2.0f));
        }

        float minX = float.MaxValue, minY = float.MaxValue, minZ = float.MaxValue;
        float maxX = float.MinValue, maxY = float.MinValue, maxZ = float.MinValue;
        int limit = Math.Min(count, buffer.Length / FloatsPerInstance);
        for (int i = 0; i < limit; i++)
        {
            int o = i * FloatsPerInstance;
            float ox = buffer[o + 3];
            float oy = buffer[o + 7];
            float oz = buffer[o + 11];
            float ex = MathF.Abs(buffer[o + 0]) + MathF.Abs(buffer[o + 1]) + MathF.Abs(buffer[o + 2]);
            float ey = MathF.Abs(buffer[o + 4]) + MathF.Abs(buffer[o + 5]) + MathF.Abs(buffer[o + 6]);
            float ez = MathF.Abs(buffer[o + 8]) + MathF.Abs(buffer[o + 9]) + MathF.Abs(buffer[o + 10]);
            if (ex == 0.0f && ey == 0.0f && ez == 0.0f)
            {
                continue;
            }
            float x0 = ox - ex, x1 = ox + ex;
            float y0 = oy - ey, y1 = oy + ey;
            float z0 = oz - ez, z1 = oz + ez;
            if (x0 < minX) minX = x0;
            if (x1 > maxX) maxX = x1;
            if (y0 < minY) minY = y0;
            if (y1 > maxY) maxY = y1;
            if (z0 < minZ) minZ = z0;
            if (z1 > maxZ) maxZ = z1;
        }

        if (minX > maxX)
        {
            return new Aabb(new Vector3(-1.0f, -1.0f, -1.0f), new Vector3(2.0f, 2.0f, 2.0f));
        }

        // Pad generously so near/far kit mesh height differences (ridges/eaves) stay strictly inside CustomAabb,
        // preventing Godot Forward+ multimesh_set_mesh from triggering _multimesh_re_create_aabb -> RD::buffer_get_data().
        const float padXz = 8.0f;
        const float padY = 16.0f;
        return new Aabb(
            new Vector3(minX - padXz, minY - padY, minZ - padXz),
            new Vector3((maxX - minX) + padXz * 2.0f, (maxY - minY) + padY * 2.0f, (maxZ - minZ) + padXz * 2.0f));
    }

    private MultiMeshInstance3D CreateFurnitureLayerInstance(
        Node3D parentNode,
        int kind,
        int count,
        float[] buffer,
        PaletteSet palette,
        Vector4 furnFade,
        float furnRangeEnd)
    {
        Aabb furnAabb = ComputeMultiMeshAabb(buffer, count);
        var multiMesh = new MultiMesh
        {
            TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
            UseColors = true,
            UseCustomData = true,
            Mesh = _furnitureKit[kind],
            CustomAabb = furnAabb,
        };
        multiMesh.InstanceCount = count;
        multiMesh.Buffer = buffer;
        var instance = new MultiMeshInstance3D
        {
            Name = FurnitureNodeNames[kind],
            Layers = VisualLayer,
            Multimesh = multiMesh,
            CustomAabb = furnAabb,
            MaterialOverride = palette.FurnitureMaterial,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            GIMode = GeometryInstance3D.GIModeEnum.Disabled,
            VisibilityRangeEnd = furnRangeEnd,
            VisibilityRangeEndMargin = 120.0f,
            Visible = true,
        };
        instance.SetInstanceShaderParameter(ParamFade, furnFade);
        parentNode.AddChild(instance);
        return instance;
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
        // Only materialize GPU MultiMeshInstance3D layers when the cell starts inside L0a near
        // range (<= 1.6 km). Distant cells retain only CPU buffers and materialize lazily on entry,
        // keeping resident structGeoms and structTris tightly bounded.
        if (!startNear || job.FurnitureBuffers is null || job.FurnitureFilled is null || _furnitureKit.Length == 0)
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
                MultiMeshInstance3D instance = CreateFurnitureLayerInstance(
                    node, kind, count, job.FurnitureBuffers[kind]!, palette, furnFade, furnRangeEnd);
                job.FurnitureInstances![kind] = instance;
                job.Instances += count;
                job.GeometryInstances++;
                job.TrianglesInstanced += (long)count * _furnitureKitTriangles[kind];
                job.Bytes += (long)job.FurnitureBuffers[kind]!.Length * sizeof(float);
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

    private bool _nearDetailPending;

    /// <summary>
    /// Swaps 2 km cells between the detailed L0a near kit (+ lazily materialized rooftop furniture)
    /// inside 1.6 km and the lightweight L0b/L1 simple kit beyond 1.8 km without reallocating CPU buffers.
    /// </summary>
    private void UpdateNearDetail(bool immediate = false)
    {
        if (_nearKit.Length == 0)
        {
            _nearDetailPending = false;
            return;
        }

        if (!immediate)
        {
            _nearDetailPending = true;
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
            double dist = RectDistance(cx, cy, _cellSize);
            double threshold = resident.NearDetailActive ? radius + NearDetailExitHysteresis : radius;
            bool wantNear = radius > 1.0 && dist <= threshold;
            if (wantNear == resident.NearDetailActive)
            {
                continue;
            }

            resident.NearDetailActive = wantNear;
            ApplyResidentNearDetail(resident, wantNear, furnFade, furnRangeEnd);
        }

        _nearDetailPending = false;
    }

    /// <summary>
    /// Applies at most one 2 km cell L0a near-detail transition per frame inside the shared
    /// <see cref="StreamBudget"/> so flying low over dense cities never stalls a single frame
    /// swapping multiple MultiMesh + rooftop-furniture batches simultaneously.
    /// </summary>
    private bool StepNearDetail()
    {
        if (_nearKit.Length == 0)
        {
            _nearDetailPending = false;
            return false;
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
            double dist = RectDistance(cx, cy, _cellSize);
            double threshold = resident.NearDetailActive ? radius + NearDetailExitHysteresis : radius;
            bool wantNear = radius > 1.0 && dist <= threshold;
            if (wantNear == resident.NearDetailActive)
            {
                continue;
            }

            resident.NearDetailActive = wantNear;
            ApplyResidentNearDetail(resident, wantNear, furnFade, furnRangeEnd);
            return true;
        }

        _nearDetailPending = false;
        return false;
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
                    int targetTris = wantNear ? _nearKitTriangles[r] : _kitTriangles[r];
                    int otherTris = wantNear ? _kitTriangles[r] : _nearKitTriangles[r];
                    int triDelta = targetTris - otherTris;
                    for (int i = 0; i < list.Count; i++)
                    {
                        ResidentCellRoof entry = list[i];
                        MultiMeshInstance3D mmi = entry.Instance;
                        if (GodotObject.IsInstanceValid(mmi) && mmi.Multimesh is { } mm && !ReferenceEquals(mm.Mesh, targetMesh))
                        {
                            // Never mutate mm.Mesh on a buffer-backed MultiMesh in Godot 4 Forward+:
                            // MeshStorage::multimesh_set_mesh triggers RD::buffer_get_data() (a full
                            // 1-GPU-frame synchronous pipeline stall) even when CustomAabb is set.
                            // Rebuilding the MultiMesh from the retained CPU buffer is a one-way upload.
                            var replacement = new MultiMesh
                            {
                                TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
                                UseColors = true,
                                UseCustomData = true,
                                Mesh = targetMesh,
                                CustomAabb = entry.Bounds,
                            };
                            replacement.InstanceCount = entry.Count;
                            replacement.Buffer = entry.Buffer;
                            mmi.Multimesh = replacement;
                            mm.Dispose();

                            long d = (long)entry.Count * triDelta;
                            resident.TrianglesInstanced += d;
                            ResidentTrianglesInstanced += d;
                        }
                    }
                }
            }
        }

        if (resident.FurnitureBatches is not { } batches || _furnitureKit.Length == 0)
        {
            return;
        }

        for (int b = 0; b < batches.Count; b++)
        {
            ResidentFurnitureBatch fb = batches[b];
            for (int k = 0; k < BuildingRoofFurniturePlanner.KindCount; k++)
            {
                int count = fb.Counts[k];
                float[]? buf = fb.Buffers[k];
                if (count == 0 || buf is null)
                {
                    continue;
                }

                MultiMeshInstance3D? inst = fb.Instances[k];
                if (wantNear)
                {
                    if (inst is null || !GodotObject.IsInstanceValid(inst))
                    {
                        fb.Instances[k] = CreateFurnitureLayerInstance(
                            resident.Node, k, count, buf, fb.Palette, furnFade, furnRangeEnd);
                        long tris = (long)count * _furnitureKitTriangles[k];
                        long bytes = (long)buf.Length * sizeof(float);
                        resident.Instances += count;
                        ResidentInstances += count;
                        resident.GeometryInstances++;
                        ResidentGeometryInstances++;
                        resident.TrianglesInstanced += tris;
                        ResidentTrianglesInstanced += tris;
                        resident.Bytes += bytes;
                    }
                    else
                    {
                        inst.Visible = true;
                        inst.VisibilityRangeEnd = furnRangeEnd;
                        inst.SetInstanceShaderParameter(ParamFade, furnFade);
                    }
                }
                else if (inst is not null)
                {
                    if (GodotObject.IsInstanceValid(inst))
                    {
                        MeshRelease.ReleaseOwnedGeometry(inst);
                        inst.QueueFree();
                    }
                    fb.Instances[k] = null;
                    long tris = (long)count * _furnitureKitTriangles[k];
                    long bytes = (long)buf.Length * sizeof(float);
                    resident.Instances -= count;
                    ResidentInstances -= count;
                    resident.GeometryInstances--;
                    ResidentGeometryInstances--;
                    resident.TrianglesInstanced -= tris;
                    ResidentTrianglesInstanced -= tris;
                    resident.Bytes -= bytes;
                }
            }
        }
    }

    /// <summary>
    /// Hides any L0a rooftop furniture belonging to a destroyed building record (ADR-0043).
    /// Always clears the CPU buffer even when the cell is currently outside 1.6 km so lazy
    /// re-materialization never resurrects chimneys/dormers on destroyed buildings.
    /// </summary>
    private static void HideFurnitureForDestroyedRecord(
        CellGeometryBatch batch, int recordIndex, Span<bool> furnitureDirty)
    {
        if (batch.FurnitureBuffers is null || batch.FurnitureParentRecords is null)
        {
            return;
        }

        for (int k = 0; k < BuildingRoofFurniturePlanner.KindCount; k++)
        {
            float[]? buf = batch.FurnitureBuffers[k];
            int[]? parents = batch.FurnitureParentRecords[k];
            if (buf is null || parents is null)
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
                    furnitureDirty[k] = true;
                }
            }
        }
    }
}
